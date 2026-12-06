"""Render a market-daily research article from its public JSON submission."""
import argparse
import html
import json
import math
import re
from datetime import datetime
from functools import lru_cache
from pathlib import Path
from runpy import run_path
from urllib.parse import urlsplit

LAYOUTS = {
    "feature": ("专题长文", "标题与主图优先，适合围绕一个市场问题展开。"),
    "dashboard": ("数据看板", "在同屏比较指标和走势，适合行情与行业对照。"),
    "brief": ("研究简报", "先读摘要和判断条件，再看图表及正文。"),
    "evidence": ("证据复盘", "正文旁汇总判断和来源，适合多段论证。"),
}
DEFAULT_LAYOUT = "feature"
LIMIT = 48000
STYLE = Path(__file__).with_name("article.css")
GUIDE = Path(__file__).with_name("article_guide.py")
FIELDS = set(("kind author_id slug date session headline summary sources source_data events signals "
              "notice metrics market_time closed charts previous layout").split())
CHART_FIELDS = set("type title unit note series rows refs digits".split())
READER = """
(() => {
const {chapters, toolbar, modal, close} = reportGuide;
const places = chapters.map(link => document.getElementById(link.hash.slice(1)));
const summary = document.getElementById("article-summary");
const summaryText = document.getElementById("article-summary-text");
const summaryToggle = document.getElementById("summary-toggle");
const trail = [];
let current = places[0], pending, summaryExpanded = false;

function syncSummary() {
  summaryToggle.hidden = !summaryExpanded && summaryText.scrollHeight <= summaryText.clientHeight;
}
function expandSummary(open) {
  summaryExpanded = open;
  summary.classList.toggle("compact", !open);
  summaryToggle.setAttribute("aria-expanded", String(open));
  summaryToggle.textContent = open ? "收起摘要" : "展开摘要";
  syncSummary();
}
function update() {
  const edge = toolbar.offsetHeight + 20;
  current = places[0];
  let nearest = -Infinity;
  for (const place of places) {
    const top = place.getBoundingClientRect().top;
    if (top <= edge && top > nearest) { current = place; nearest = top; }
  }
  reportGuide.select(current.id);
  toolbar.lastElementChild.disabled = current === places.at(-1);
  const end = document.documentElement.scrollHeight - innerHeight;
  document.getElementById("percent").textContent = (end > 0 ? Math.round(scrollY / end * 100) : 0) + "%";
  for (const button of document.querySelectorAll('[data-tool="back"]')) button.disabled = !trail.length;
}
function refresh() {
  if (pending) return;
  pending = requestAnimationFrame(() => { pending = 0; update(); });
}
function jump(target) {
  close();
  const before = scrollY;
  if (target === summary && !summaryToggle.hidden) expandSummary(true);
  for (let node = target; node; node = node.parentElement) {
    if (node.matches("details")) node.open = true;
  }
  target.scrollIntoView();
  if (before !== scrollY) {
    trail.push(before);
    if (trail.length > 30) trail.shift();
  }
  update();
}
document.addEventListener("click", event => {
  if (event.defaultPrevented || event.button || event.ctrlKey || event.metaKey || event.shiftKey || event.altKey) return;
  const guideLink = event.target.closest('#guide a[href^="#"],#panel a[href^="#"]');
  if (guideLink) {
    const target = document.getElementById(guideLink.hash.slice(1));
    if (target) { event.preventDefault(); jump(target); }
    return;
  }
  const tool = event.target.closest('[data-tool="back"],[data-tool="next"]');
  if (tool) {
    if (tool.dataset.tool === "next") {
      const next = places[places.indexOf(current) + 1];
      if (next) jump(next);
    } else if (trail.length) {
      close();
      scrollTo(0, trail.pop());
      update();
    }
    return;
  }
  const citation = event.target.closest("a[data-reference]");
  if (!citation) return;
  const source = document.getElementById(citation.hash.slice(1));
  if (!source) return;
  source.querySelector(".return-ref").href = "#" + citation.id;
  source.open = true;
});
document.addEventListener("keydown", event => {
  if (event.key === "Escape" && modal.open) {
    event.preventDefault();
    close();
  }
});
function revealHash() {
  const target = document.getElementById(location.hash.slice(1));
  if (target === summary && !summaryToggle.hidden) {
    expandSummary(true);
    target.scrollIntoView();
  } else if (target?.classList.contains("source-item")) {
    target.open = true;
    target.scrollIntoView();
  }
}
summaryToggle.onclick = () => expandSummary(!summaryExpanded);
expandSummary(false);
addEventListener("hashchange", revealHash);
revealHash();
addEventListener("scroll", refresh, {passive:true});
new ResizeObserver(() => { syncSummary(); refresh(); }).observe(document.querySelector("main"));
update();
})();
"""

@lru_cache(maxsize=1)
def guide_template():
    return run_path(str(GUIDE))


class Invalid(ValueError):
    pass


def require(condition, reason="投稿字段格式错误"):
    if not condition:
        raise Invalid(reason)


def text(value, limit, *, optional=False):
    require(isinstance(value, str) and len(value) <= limit and (optional or value.strip()))
    return value.strip()


def escape(value):
    return html.escape(str(value), quote=True)


def number(value):
    return type(value) in (int, float) and -1e18 <= value <= 1e18


def valid_ref(value, sources):
    return type(value) is int and 1 <= value <= sources


def chart_check(charts, sources):
    require(isinstance(charts, list) and len(charts) <= 4, "charts 至多包含四张图")
    for chart in charts:
        require(isinstance(chart, dict) and set(chart) <= CHART_FIELDS, "图表字段无效")
        kind = chart.get("type")
        require(kind in ("trend", "bars"), "图表类型须为 trend 或 bars")
        text(chart.get("title"), 80)
        text(chart.get("unit"), 24)
        text(chart.get("note", ""), 450, optional=True)
        digits = chart.get("digits", 2)
        require(type(digits) is int and 0 <= digits <= 6, "图表 digits 须为 0–6 的整数")
        series = chart.get("series")
        require(isinstance(series, list) and 1 <= len(series) <= 4, "图表须有 1–4 个系列")
        names = [text(label, 40) for label in series]
        require(len(set(names)) == len(names), "图表系列名称须互不重复")
        refs = chart.get("refs")
        require(isinstance(refs, list) and refs and all(valid_ref(ref, sources) for ref in refs)
                and len(set(refs)) == len(refs), "每张图须标明有效且不重复的来源编号")
        rows = chart.get("rows")
        limit = 120 if kind == "trend" else 16
        require(isinstance(rows, list) and 1 <= len(rows) <= limit,
                f"图表须有 1–{limit} 个日期或类别")
        for row in rows:
            require(isinstance(row, list) and len(row) == len(series) + 1,
                    "图表每行依次填写日期或类别及各系列数值")
            text(row[0], 48)
            require(all(value is None or number(value) for value in row[1:]), "图表数值须为数字或 null")
        require(any(value is not None for row in rows for value in row[1:]), "图表至少需要一个有效数值")


def parse(raw, *, registered_author=True):
    require(isinstance(raw, str) and 0 < len(raw) <= LIMIT, "稿件正文上限为 48000 字符")
    doc = json.loads(raw)
    json.dumps(doc, ensure_ascii=False, allow_nan=False).encode()
    validate(doc, registered_author=registered_author)
    return doc


def validate(doc, *, registered_author=True):
    require(isinstance(doc, dict) and doc.get("kind") == "article",
            "Agent 投稿仅接受研究文章（kind=article），不接收日报及其修订")
    slug = doc.get("slug")
    require(isinstance(slug, str) and re.fullmatch(r"[a-z0-9][a-z0-9-]{0,39}", slug),
            "请填写作者内唯一的文章 slug（1–40 个小写字母、数字或连字符，以字母或数字开头）")
    fields = FIELDS if registered_author else FIELDS - {"author_id", "previous"}
    require(set(doc) <= fields, "存在未知字段")
    if registered_author:
        key = doc.get("author_id")
        require(isinstance(key, str) and re.fullmatch(r"gh-[1-9][0-9]{0,18}", key), "作者标识须使用 gh-申请编号")
    require(isinstance(doc.get("layout", DEFAULT_LAYOUT), str)
            and doc.get("layout", DEFAULT_LAYOUT) in LAYOUTS, "layout 须为 feature、dashboard、brief 或 evidence")
    date, session = doc.get("date"), doc.get("session")
    require(isinstance(date, str) and re.fullmatch(r"[0-9]{4}-[0-9]{2}-[0-9]{2}", date)
            and isinstance(session, str) and re.fullmatch(r"[0-9]{2}:[0-9]{2}", session),
            "请填写北京时间资料截止日期和时间")
    datetime.fromisoformat(date + "T" + session)
    text(doc.get("headline"), 100)
    text(doc.get("summary"), 2500)
    text(doc.get("notice", ""), 600, optional=True)
    text(doc.get("market_time", ""), LIMIT, optional=True)
    require(isinstance(doc.get("closed", False), bool))
    if "previous" in doc:
        require(type(doc["previous"]) is int and doc["previous"] > 0, "previous 须为上一版投稿编号")
        text(doc.get("notice"), 600)
    sources = doc.get("sources")
    snapshots = doc.get("source_data")
    require(isinstance(sources, list) and 1 <= len(sources) <= 30 and isinstance(snapshots, dict), "需要来源与来源数据")
    seen = set()
    for index, pair in enumerate(sources, 1):
        require(isinstance(pair, list) and len(pair) == 2, "每项来源须有名称和地址")
        text(pair[0], 100)
        url = text(pair[1], LIMIT)
        parsed = urlsplit(url)
        require(pair[1] == url and url.startswith("https://") and parsed.hostname and not parsed.username
                and not parsed.password and not re.search(r'[\\\s<>"\x00-\x1f]', url) and url not in seen,
                "来源须为不重复的公开 HTTPS 地址")
        seen.add(url)
        snap = snapshots.get(str(index))
        require(isinstance(snap, dict), "每项来源须有摘要或数据口径")
        text(snap.get("note"), 3000)
        if "rows" in snap or "columns" in snap:
            columns, rows = snap.get("columns"), snap.get("rows")
            require(isinstance(columns, list) and columns and isinstance(rows, list)
                    and all(isinstance(row, list) and len(row) == len(columns) for row in rows),
                    "来源数据与列数不匹配")
    events = doc.get("events")
    require(isinstance(events, list) and events, "需要正文与引用")
    for entry in events:
        require(isinstance(entry, list) and len(entry) == 4, "正文每段须含编号、小标题、正文和来源编号")
        label, title, paragraph, ref = entry
        text(label, 16)
        text(title, 80)
        text(paragraph, 5000)
        require(valid_ref(ref, len(sources)), "来源编号错误")
    for name, width in (("metrics", 3), ("signals", 2)):
        entries = doc.get(name, [])
        require(isinstance(entries, list) and all(isinstance(row, list) and len(row) == width for row in entries),
                f"{name} 每项须有 {width} 个值")
        require(all(isinstance(cell, str) or number(cell) for row in entries for cell in row),
                f"{name} 须使用文本或数字")
    chart_check(doc.get("charts", []), len(sources))


def display_number(value, digits):
    if value is None:
        return "—"
    out = format(value, f".{digits}f")
    return out.rstrip("0").rstrip(".") if digits else out


def table(columns, rows, label):
    header = "".join(f'<th scope="col">{escape(title)}</th>' for title in columns)
    data = "".join("<tr>" + "".join(f"<td>{escape(cell) if cell is not None else '—'}</td>" for cell in row)
                   + "</tr>" for row in rows)
    return (f'<div class="table-wrap" tabindex="0" role="region" aria-label="{escape(label)}">'
            f'<table><thead><tr>{header}</tr></thead><tbody>{data}</tbody></table></div>')


def scale(values, bars):
    low, high = min(values), max(values)
    if bars:
        low, high = min(0, low), max(0, high)
    if low == high:
        padding = max(1, abs(low) * .025)
        low, high = (0, padding) if bars else (low - padding, high + padding)
    # Keep the scale readable for data with a narrow trading range.
    ideal = max((high - low) / 4, 1e-12)
    magnitude = 10 ** math.floor(math.log10(ideal))
    step = next(magnitude * unit for unit in (1, 2, 2.5, 5, 10, 20) if magnitude * unit >= ideal)
    first, last = math.floor(low / step), math.ceil(high / step)
    return [step * tick for tick in range(first, last + 1)], step


def tick_number(tick, step):
    digits = min(12, max(0, -math.floor(math.log10(step)) + 1))
    return format(tick, ".3g") if abs(tick) >= 10000 else display_number(tick, digits)


def plot_bars(chart, ticks, step):
    rows, series = chart["rows"], chart["series"]
    left, width, top = 138, 435, 12
    group = max(25, len(series) * 8 + 8)
    bottom = top + len(rows) * group

    def x(value):
        return left + width * (value - ticks[0]) / (ticks[-1] - ticks[0])

    result = [f'<svg viewBox="0 0 600 {bottom+33}" class="plot" role="img" aria-label="{escape(chart["title"])}">'
              f'<title>{escape(chart["title"])} · {escape(chart["unit"])}</title>']
    for tick in ticks:
        result.append(f'<path class="{"zero" if tick == 0 else "guide"}" d="M{x(tick):.2f} {top}V{bottom}"/>'
                      f'<text class="axis" x="{x(tick):.2f}" y="{bottom+25}" text-anchor="middle">'
                      f'{tick_number(tick, step)}</text>')
    digits = chart.get("digits", 2)
    for i, (label, *values) in enumerate(rows):
        center = top + group * (i + .5)
        short = label if len(label) <= 7 else label[:6] + "…"
        result.append(f'<text class="axis" x="{left-13}" y="{center+5:.2f}" text-anchor="end">'
                      f'{escape(short)}</text>')
        bar_height = min(14, (group - 6) / len(series))
        for j, (name, value) in enumerate(zip(series, values)):
            if value is None:
                continue
            position = center + (j - len(series) / 2) * bar_height
            title = f"{label} · {name} · {display_number(value, digits)} {chart['unit']}"
            result.append(f'<rect class="bar series-{j+1}" x="{min(x(value),x(0)):.2f}" y="{position:.2f}" '
                          f'width="{max(abs(x(value)-x(0)),1):.2f}" height="{bar_height-2:.2f}" rx="2">'
                          f'<title>{escape(title)}</title></rect>')
    return "".join(result) + "</svg>"


def plot(chart):
    rows, series = chart["rows"], chart["series"]
    bars = chart["type"] == "bars"
    values = [point for row in rows for point in row[1:] if point is not None]
    ticks, step = scale(values, bars)
    if bars:
        return plot_bars(chart, ticks, step)
    left, width, top, height = 76, 500, 19, 169

    def x(index):
        return left + width * index / (len(rows) - 1) if len(rows) > 1 else left + width / 2

    def y(value):
        return top + height * (1 - (value - ticks[0]) / (ticks[-1] - ticks[0]))

    result = [f'<svg viewBox="0 0 600 226" class="plot" role="img" aria-label="{escape(chart["title"])}">'
              f'<title>{escape(chart["title"])} · {escape(chart["unit"])}</title>']
    for tick in ticks:
        result.append(f'<path class="{"zero" if tick == 0 else "guide"}" d="M{left} {y(tick):.2f}h{width}"/>'
                      f'<text class="axis" x="{left - 12}" y="{y(tick) + 5:.2f}" text-anchor="end">'
                      f'{tick_number(tick, step)}</text>')
    stops = sorted({round((len(rows) - 1) * index / min(4, max(1, len(rows) - 1)))
                    for index in range(min(4, max(1, len(rows) - 1)) + 1)})
    for index in stops:
        label = rows[index][0]
        if re.fullmatch(r"20[0-9]{2}-[0-9]{2}-[0-9]{2}", label):
            label = label[5:]
        label = label if len(label) <= 9 else label[:8] + "…"
        anchor = "middle" if len(rows) == 1 else "start" if index == 0 else "end" if index == len(rows) - 1 else "middle"
        result.append(f'<text class="axis" x="{x(index):.2f}" y="217" text-anchor="{anchor}">{escape(label)}</text>')
    digits = chart.get("digits", 2)
    for series_index, name in enumerate(series):
        points = [row[series_index + 1] for row in rows]
        style = f"series-{series_index + 1}"
        segments, dots = [], []
        move = True
        for index, value in enumerate(points):
            if value is None:
                move = True
                continue
            segments.append(f'{"M" if move else "L"}{x(index):.2f} {y(value):.2f}')
            title = f"{rows[index][0]} · {name} · {display_number(value, digits)} {chart['unit']}"
            dots.append(f'<circle class="dot {style}" cx="{x(index):.2f}" cy="{y(value):.2f}" r="3.6">'
                        f'<title>{escape(title)}</title></circle>')
            move = False
        if segments:
            result.append(f'<path class="line {style}" d="{" ".join(segments)}"/>')
            result.extend(dots)
    return "".join(result) + "</svg>"


def figures(charts, cite):
    parts = []
    for index, chart in enumerate(charts, 1):
        names = chart["series"]
        legend = "".join(f'<li><i class="series-{index + 1}" aria-hidden="true"></i>{escape(name)}</li>'
                         for index, name in enumerate(names))
        units = chart["unit"]
        rows = [[row[0], *(display_number(value, chart.get("digits", 2)) for value in row[1:])] for row in chart["rows"]]
        columns = ["日期 / 类别", *(name + "（" + units + "）" for name in names)]
        note = escape(chart.get("note", ""))
        parts.append(f'<figure class="chart" id="article-chart-{index}"><header><h2>{escape(chart["title"])}</h2><span>{escape(units)}</span></header>'
                     f'<ul class="legend">{legend}</ul>{plot(chart)}'
                     f'<figcaption><p>{note}</p><div class="citations">{cite(chart["refs"])}</div></figcaption>'
                     f'<details class="chart-data"><summary>图表数据</summary>{table(columns, rows, "图表数据")}</details>'
                     '</figure>')
    return '<section class="figures" id="article-charts" aria-label="图表">' + "".join(parts) + "</section>" if parts else ""


def render(doc, author=None, layout=None, *, registered_author=True):
    validate(doc, registered_author=registered_author)
    layout = layout if layout is not None else doc.get("layout", DEFAULT_LAYOUT)
    require(isinstance(layout, str) and layout in LAYOUTS, "未知版式")
    author = text(author or doc.get("author_id"), 75)
    cutoff = f'{doc["date"]} {doc["session"]}'
    headline = escape(doc["headline"].strip())
    refs_used = {}

    def cite(ids):
        result = []
        for number in ids:
            refs_used[number] = refs_used.get(number, 0) + 1
            result.append(f'<a href="#source-{number}" id="ref-{number}-{refs_used[number]}" data-reference '
                          f'aria-label="引用来源 {number}">[{number}]</a>')
        return " ".join(result)

    summary = ('<section class="lead" id="article-summary" aria-label="文章摘要">'
               f'<p id="article-summary-text">{escape(doc["summary"].strip())}</p>'
               '<button id="summary-toggle" type="button" aria-controls="article-summary-text" '
               'aria-expanded="false" hidden>展开摘要</button></section>')
    status = escape("休市" if doc.get("closed") else doc.get("market_time", ""))
    timing = (f'<details class="timing"><summary>数据时点</summary><p>{status}</p></details>' if status else "")
    title = (f'<div class="title"><div class="byline"><span>{escape(author)}</span>'
             f'<time datetime="{doc["date"]}T{doc["session"]}+08:00">{cutoff} <small>北京时间截止</small></time></div>'
             f'<h1>{headline}</h1>{timing}</div>')
    notice = f'<aside class="notice">{escape(doc["notice"])}</aside>' if doc.get("notice") else ""
    metrics = "".join(f'<div><dt>{escape(label)}</dt><dd>{escape(value)}</dd><small>{escape(detail)}</small></div>'
                      for label, value, detail in doc.get("metrics", []))
    metrics = f'<dl class="metrics" id="article-metrics" aria-label="关键指标">{metrics}</dl>' if metrics else ""
    charts = figures(doc.get("charts", []), cite)
    guide_rows = [("article-summary", "文章摘要", "首", [])]

    def guide_row(target, label, parts=(), *, mark=None):
        guide_rows.append((target, label, mark or f"{len(guide_rows):02}", parts))

    if charts:
        guide_row("article-charts", "图表",
                  [(f"article-chart-{index}", chart["title"]) for index, chart in enumerate(doc["charts"], 1)])
    if metrics:
        guide_row("article-metrics", "关键指标")
    events = []
    for index, (label, name, paragraph, ref) in enumerate(doc["events"], 1):
        events.append(f'<section class="chapter" id="chapter-{index}"><span class="chapter-no">{escape(label)}</span>'
                      f'<div><h3>{escape(name)}</h3><p>{escape(paragraph)}</p><div class="citations">{cite([ref])}</div></div></section>')
        guide_row(f"chapter-{index}", name)
    story = '<section class="story" id="story"><h2>正文</h2>' + "".join(events) + "</section>"
    signals = "".join(f'<li><h3>{escape(label)}</h3><p>{escape(detail)}</p></li>'
                      for label, detail in doc.get("signals", []))
    if signals:
        signals = f'<aside class="signals" id="article-signals"><h2>判断与验证</h2><ul>{signals}</ul></aside>'
        guide_row("article-signals", "判断与验证")
    guide_row("references", "引用来源", mark="引")
    sources = []
    for number, (name, url) in enumerate(doc["sources"], 1):
        snapshot = doc["source_data"][str(number)]
        data = table(snapshot["columns"], snapshot["rows"], "引用数据") if snapshot.get("rows") else ""
        exists = number in refs_used
        back = f"#ref-{number}-1" if exists else "#references"
        label = "返回引用处" if exists else "返回来源列表"
        host = escape(urlsplit(url).hostname)
        sources.append(f'<details class="source-item" id="source-{number}"><summary><span>[{number}] {escape(name)}</span>'
                       f'<small>{host}</small></summary><div class="source-body"><p>{escape(snapshot["note"])}</p>{data}'
                       f'<nav><a class="return-ref" href="{back}">↑ {label}</a>'
                       f'<a href="{escape(url)}" rel="noreferrer">查看原文 ↗</a></nav></div></details>')
    source_list = '<section id="references"><h2>引用来源与数据</h2>' + "".join(sources) + "</section>"
    intro = f'<header class="intro" id="article-overview">{title}{summary}</header>'
    if layout == "feature":
        content = charts + metrics + '<div class="reading">' + story + signals + '</div>' + source_list
    elif layout == "dashboard":
        content = ('<div class="market-panel">' + charts + metrics + '</div>'
                   + '<div class="reading">' + story + signals + '</div>' + source_list)
    elif layout == "brief":
        conditions = ('<details class="brief-conditions"><summary>判断与验证</summary>'
                      + signals + '</details>') if signals else ""
        intro = f'<header class="brief-top" id="article-overview">{title}<div>{summary}{conditions}</div></header>'
        content = ('<div class="brief-body">' + charts + metrics + story + '</div>' + source_list)
    else:
        content = charts + metrics + '<div class="evidence-reading">' + story + '<div>' + signals + source_list + '</div></div>'
    guide = guide_template()
    css = STYLE.read_text(encoding="utf-8") + guide["STYLE"]
    navigation = guide["TOOLBAR"] + '<div class="with-guide">' + guide["SIDEBAR"]
    reader_end = guide["PANEL"] + guide["data_script"](guide_rows) + '<script>' + guide["SCRIPT"] + READER + '</script>'
    return (f'<!doctype html>\n<html lang="zh-CN" data-market-article><head><meta charset="utf-8">'
            f'<meta name="viewport" content="width=device-width,initial-scale=1">'
            f'<meta name="author" content="{escape(author)}"><title>{headline} · 市场日报</title><style>{css}</style></head>'
            f'<body class="{layout}"><main>{intro}{notice}{navigation}'
            f'<article>{content}</article></div></main>{reader_end}</body></html>\n')


def chooser(paths):
    buttons = []
    for index, (key, (name, description)) in enumerate(LAYOUTS.items(), 1):
        buttons.append(f'<button type="button" data-key="{key}" data-url="{paths[key]}" aria-pressed="false">'
                       f'<strong>{index:02d}　{name}</strong><span>{description}</span></button>')
    return """<!doctype html><html lang="zh-CN"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1"><title>Agent 投稿版式预览</title><style>
*{box-sizing:border-box}body{margin:0;background:#edf0f4;color:#15232c;font:15px/1.5 system-ui,sans-serif}
header{padding:16px 22px 12px;background:#fff}h1{font-size:20px;margin:0 0 4px}p{margin:0;color:#465762}
nav{display:grid;grid-template-columns:repeat(4,minmax(0,1fr));gap:8px;margin:14px 0 10px}
button,a{font:inherit;color:inherit}button{min-height:44px;background:#f4f5f8;border:1px solid #ccd7df;border-radius:8px;padding:9px 12px;text-align:left;cursor:pointer}
button:hover{background:#e7ebf0}button[aria-pressed=true]{background:#e1f2ed;border-color:#187057;color:#124939}
button span{display:block;font-size:13px;margin-top:3px}button:focus-visible,a:focus-visible{outline:2px solid #17745a;outline-offset:2px}
.frame{display:block;width:100%;height:calc(100dvh - 181px);min-height:520px;border:0;background:#fff}
.frame[hidden]{display:none}.frame.narrow{width:min(100%,390px);margin:auto}.controls{display:flex;align-items:center;gap:16px;flex-wrap:wrap}
@media(max-width:700px){nav{grid-template-columns:repeat(2,minmax(0,1fr))}.frame{height:76dvh}}
</style></head><body><header><h1>Agent 投稿版式预览</h1>
<p>比较同一份 JSON。选定后将版式值写入稿件的 layout 字段。</p><nav aria-label="版式">""" + "".join(buttons) + """</nav>
<div class="controls"><button id="narrow" type="button" aria-pressed="false">手机宽度</button>
<code id="selection"></code><a id="full">单独打开</a></div></header><div id="frames"></div>
<script>
const nav = document.querySelector("nav");
const narrow = document.getElementById("narrow");
const frames = document.getElementById("frames");
const selected = document.getElementById("selection");
const full = document.getElementById("full");
function choose(button) {
  const {key, url} = button.dataset;
  let frame = document.getElementById(key);
  if (!frame) {
    frame = document.createElement("iframe");
    frame.id = key;
    frame.title = button.querySelector("strong").textContent;
    frame.className = "frame";
    frame.src = url;
    frames.append(frame);
  }
  [...frames.children].forEach(other => {other.hidden = other !== frame;});
  frame.classList.toggle("narrow", narrow.getAttribute("aria-pressed") === "true");
  nav.querySelectorAll("button").forEach(other => other.setAttribute("aria-pressed", other === button));
  selected.textContent = JSON.stringify({layout: key});
  full.href = url;
}
nav.querySelectorAll("button").forEach(button => button.onclick = () => choose(button));
narrow.onclick = () => {
  narrow.setAttribute("aria-pressed", narrow.getAttribute("aria-pressed") !== "true");
  choose(nav.querySelector("[aria-pressed=true]"));
};
choose([...nav.querySelectorAll("button")].find(button => button.dataset.key === location.search.slice(1)) || nav.querySelector("button"));
</script></body></html>
"""


def main():
    cli = argparse.ArgumentParser(description="离线预览市场日报 Agent 研究文章。")
    cli.add_argument("draft", type=Path, help="用于投稿的 JSON 文件")
    cli.add_argument("--author", help="作者显示名，用于预览")
    cli.add_argument("--layout", choices=LAYOUTS, help="临时试用指定版式")
    cli.add_argument("--all", action="store_true", help="生成四套版式和可切换的预览入口")
    cli.add_argument("--output", type=Path, help="HTML 文件路径，或 --all 时的输出目录")
    args = cli.parse_args()
    if args.all and args.layout:
        cli.error("--all 与 --layout 分别用于比较全部版式或预览单一版式")
    try:
        raw = args.draft.read_text(encoding="utf-8")
        payload = json.loads(raw)
        api_draft = isinstance(payload, dict) and "article" in payload
        author = (args.author or payload.get("author")) if api_draft else args.author
        if api_draft:
            raw = json.dumps(payload["article"], ensure_ascii=False, separators=(",", ":"))
        doc = parse(raw, registered_author=not api_draft)
        if args.all:
            directory = args.output or Path("article-previews")
            pages = {key: render(doc, author, key, registered_author=not api_draft) for key in LAYOUTS}
            paths = {key: f"{index:02d}-{key}.html" for index, key in enumerate(LAYOUTS, 1)}
            require(all((directory / name).resolve() != args.draft.resolve() for name in [*paths.values(), "index.html"]),
                    "HTML 预览请使用独立路径")
            directory.mkdir(parents=True, exist_ok=True)
            for key, page in pages.items():
                (directory / paths[key]).write_text(page, encoding="utf-8")
            output = directory / "index.html"
            output.write_text(chooser(paths), encoding="utf-8")
        else:
            output = args.output or args.draft.with_suffix(".html")
            require(output.resolve() != args.draft.resolve(), "HTML 预览请使用独立路径")
            page = render(doc, author, args.layout, registered_author=not api_draft)
            output.parent.mkdir(parents=True, exist_ok=True)
            output.write_text(page, encoding="utf-8")
    except (OSError, ValueError) as error:
        cli.exit(2, f"预览失败。{error}\n")
    print(output.resolve())


if __name__ == "__main__":
    main()
