"""Shared market-daily article guide. Both renderers supply only guide rows."""

import json


TOOLBAR = (
    '<div id="mobileTools"><button type="button" data-tool="guide" aria-haspopup="dialog" '
    'aria-expanded="false">论证导读</button><button type="button" data-tool="back" disabled>↶ 原处</button>'
    '<button type="button" data-tool="next" aria-label="下一章">↓</button></div>'
)
SIDEBAR = (
    '<aside id="side"><nav id="guide" aria-label="论证导读">'
    '<div><b>论证导读</b><button type="button" data-tool="all" aria-haspopup="dialog" '
    'aria-expanded="false">全篇</button></div><div id="rail"></div>'
    '<div><button type="button" data-tool="back" disabled>↶ 返回原处</button><span id="percent"></span></div>'
    '</nav></aside>'
)
PANEL = (
    '<dialog id="panel" aria-labelledby="panelTitle"><div><b id="panelTitle" tabindex="-1" autofocus></b>'
    '<button type="button" aria-label="关闭">×</button></div><div id="box"></div></dialog>'
)


def data_script(rows):
    payload = json.dumps(rows, ensure_ascii=False, allow_nan=False, separators=(",", ":"))
    return '<script id="article-guide-data" type="application/json">' + payload.replace("<", r"\u003c") + '</script>'


SCRIPT = """
const reportGuide = (() => {
  const el = id => document.getElementById(id);
  const nav = el('guide'), rail = el('rail'), side = el('side');
  const modal = el('panel'), box = el('box'), heading = el('panelTitle');
  const toolbar = el('mobileTools');
  const rows = JSON.parse(el('article-guide-data').textContent);
  const create = (tag, name, value) => {
    const node = document.createElement(tag);
    if (name) node.className = name;
    if (value) node.textContent = value;
    return node;
  };
  const link = (id, label, mark) => {
    const anchor = create('a', mark ? 'chapterLink' : '', label);
    anchor.href = '#' + id;
    if (mark) anchor.prepend(create('small', '', mark));
    return anchor;
  };
  rail.replaceChildren();
  for (const [id, label, mark, parts] of rows) {
    if (!el(id)) continue;
    const group = create('div'), row = create('div', 'navrow');
    row.append(link(id, label, mark));
    group.append(row);
    if (parts.length) {
      const branch = create('div', 'subnav');
      branch.id = 'sub-' + id;
      branch.hidden = true;
      for (const [target, name] of parts) if (el(target)) branch.append(link(target, name));
      if (branch.children.length) {
        const toggle = create('button');
        toggle.type = 'button';
        toggle.setAttribute('aria-controls', branch.id);
        toggle.setAttribute('aria-expanded', 'false');
        toggle.setAttribute('aria-label', label + '的小节');
        const icon = create('i', '', '›');
        icon.setAttribute('aria-hidden', 'true');
        toggle.append(icon);
        row.append(toggle);
        group.append(branch);
      }
    }
    rail.append(group);
  }

  const links = [...rail.querySelectorAll('a')];
  const chapters = [...rail.querySelectorAll('.chapterLink')];
  const toggles = [...rail.querySelectorAll('[aria-controls]')];
  let active, part, branch, trigger;

  function reveal(row) {
    if (!rail.offsetHeight || !row) return;
    const r = row.getBoundingClientRect(), b = rail.getBoundingClientRect();
    if (r.top < b.top) rail.scrollTop += r.top - b.top;
    else if (r.bottom > b.bottom) rail.scrollTop += Math.min(r.top - b.top, r.bottom - b.bottom);
  }
  function expand(id) {
    branch = id;
    for (const toggle of toggles) {
      const target = el(toggle.getAttribute('aria-controls'));
      const open = target.id === 'sub-' + id;
      toggle.setAttribute('aria-expanded', String(open));
      target.hidden = !open;
    }
  }
  function select(id, target = id, force = false) {
    if (force || active !== id) expand(id);
    if (force || active !== id || part !== target) {
      active = id;
      part = target;
      for (const anchor of links) {
        anchor.setAttribute('aria-current', String(anchor.hash === '#' + id || anchor.hash === '#' + target));
      }
      const match = rows.find(row => row[0] === id);
      if (match) toolbar.firstElementChild.textContent = '导读 · ' + match[1];
      if (!modal.open) reveal(links.find(anchor => anchor.hash === '#' + target));
    }
  }
  function show(button, title, contents, isGuide = false) {
    modal.classList.toggle('guide-drawer', isGuide);
    trigger = button;
    document.documentElement.style.setProperty('--gutter', innerWidth > document.documentElement.clientWidth ? 'stable' : 'auto');
    heading.textContent = title;
    box.replaceChildren(contents);
    box.scrollTop = 0;
    if (!modal.open) modal.showModal();
    button.setAttribute('aria-expanded', 'true');
    if (contents === nav) reveal(links.find(anchor => anchor.hash === '#' + part));
  }
  function close() {
    if (!modal.open) return;
    modal.close();
    if (box.contains(nav)) side.append(nav);
    box.replaceChildren();
    trigger.setAttribute('aria-expanded', 'false');
    trigger.focus({preventScroll:true});
  }
  nav.addEventListener('click', event => {
    const button = event.target.closest('button[aria-controls]');
    if (!button) return;
    const id = button.getAttribute('aria-controls').slice(4);
    expand(id === branch ? null : id);
    reveal(button.parentElement.parentElement);
  });
  document.addEventListener('click', event => {
    if (event.defaultPrevented) return;
    const button = event.target.closest('[data-tool="guide"],[data-tool="all"]');
    if (!button) return;
    if (button.dataset.tool === 'guide') {
      show(button, '论证导读', nav, true);
    } else {
      const all = create('div');
      all.append(...chapters.map(anchor => anchor.cloneNode(true)));
      show(button, '全篇章节', all, true);
    }
  });
  modal.addEventListener('cancel', event => { event.preventDefault(); close(); });
  modal.addEventListener('click', event => {
    if (event.target === modal || event.target === modal.querySelector('button[aria-label="关闭"]')) close();
  });
  document.documentElement.classList.add('guide-ready');
  return {modal, toolbar, chapters, select, show, close};
})();
"""


STYLE = """
[hidden]{display:none!important}
:is(#guide,#panel,#mobileTools) button{font:inherit;color:inherit;background:none;border:0;padding:0;cursor:pointer}
:is(#guide,#panel,#mobileTools) button:disabled{cursor:default;color:var(--muted)}
:is(#guide,#panel) a{text-decoration:none}
:is(#guide,#panel,#mobileTools) :is(a,button):focus{outline:none}
:is(#guide,#panel,#mobileTools) :is(a,button):focus-visible{text-decoration:underline;text-underline-offset:.18em}
html:not(.guide-ready) #side{display:none}
#side{position:sticky;top:24px}
#guide{display:flex;flex-direction:column;max-height:calc(100dvh - 46px);font-size:14px}
#guide>div:first-child,#guide>div:last-child{border-top:2px solid var(--ink);display:flex;align-items:center;justify-content:space-between;gap:4px;flex:none;padding:7px 0;color:var(--muted);font-size:13px}
#guide>div:last-child{border-top:1px solid var(--rule);margin-top:8px}
#guide>div:first-child b{font:bold 18px var(--serif);color:var(--ink)}
#guide>div>button{min-height:32px;font-weight:640}
#rail{overflow:auto;scrollbar-width:thin}
.navrow{display:flex;border-bottom:1px solid var(--guide-divider,#e7e4dc)}
.navrow:has([aria-expanded=true]){border-color:transparent}
.chapterLink{display:flex;align-items:center;flex:1;gap:8px;min-width:0;min-height:41px;padding:6px 7px;color:var(--ink);font-weight:580;font-size:14px;overflow-wrap:anywhere}
.chapterLink small{min-width:22px;text-align:center;color:var(--muted);font-weight:520}
#guide .chapterLink{padding-inline:0}
#guide .chapterLink small{order:1;margin-left:auto;flex:none}
#guide .chapterLink:only-child{padding-right:38px}
.navrow button{width:38px;flex:none}
.navrow i{display:inline-block;font:700 19px system-ui;color:var(--muted);transition:transform .17s}
.navrow [aria-expanded=true] i{transform:rotate(90deg)}
.subnav{border-left:1px solid var(--rule);margin:2px 0 8px 16px;padding-left:22px;animation:branch .18s ease-out}
.subnav a{display:flex;align-items:center;min-height:33px;color:var(--muted);font-size:13px;position:relative}
.subnav a:before{content:"";position:absolute;left:-22px;width:9px;border-top:1px solid var(--rule)}
#guide [aria-current=true],#panel [aria-current=true],#guide [aria-current=true] small{color:var(--red,var(--accent));font-weight:740}
.subnav a[aria-current=true]:before{width:16px;border-top:2px solid var(--red,var(--accent))}
@media(hover:hover){#rail :is(button,a):hover,#panel .chapterLink:hover{background:var(--guide-hover,#eeeae1);text-decoration:none}}
@keyframes branch{from{opacity:.4}}
html:has(#panel[open]){overflow:hidden;scrollbar-gutter:var(--gutter,auto)}
#panel{background:var(--paper);border:1px solid var(--rule);color:var(--ink);padding:0;width:min(420px,94vw);max-height:92dvh;border-radius:12px;box-shadow:0 18px 58px #17283a33}
#panel::backdrop{background:#182d4066}
#panel[open]{animation:branch .16s ease-out}
#panel>div:first-child{display:flex;align-items:center;justify-content:space-between;padding:5px 16px;background:var(--guide-heading,#efede5)}
#panel>div:first-child button{font-size:24px;width:38px;min-height:37px}
#panel:has(.art){width:96vw}
#box{max-height:calc(92dvh - 50px);padding:15px 18px;overflow:auto}
#box:has(.art){padding:0}
#box #guide{max-height:calc(92dvh - 88px)}
#box #guide>div:first-child{display:none}

#panel.guide-drawer{
  inset:0 auto 0 0;
  margin:0;
  width:min(360px,calc(100vw - 44px));
  height:100dvh;
  max-width:none;
  max-height:none;
  border-width:0 1px 0 0;
  border-radius:0;
  overflow:hidden;
  box-shadow:10px 0 38px #17283a26;
}
#panel.guide-drawer[open]{
  display:flex;
  flex-direction:column;
  animation:guide-in .24s cubic-bezier(.22,.61,.36,1);
}
@keyframes guide-in{from{transform:translateX(-100%)}}
#panel.guide-drawer>div:first-child{
  flex:none;
  padding-block-start:max(5px,env(safe-area-inset-top));
  padding-inline-start:max(16px,env(safe-area-inset-left));
}
#panel.guide-drawer>div:first-child button{width:44px;min-height:44px}
#panel.guide-drawer #box{
  display:flex;
  flex-direction:column;
  flex:1;
  min-height:0;
  max-height:none;
  padding-block-end:max(15px,env(safe-area-inset-bottom));
  padding-inline-start:max(18px,env(safe-area-inset-left));
  overscroll-behavior:contain;
}
#panel.guide-drawer #guide{flex:1;min-height:0;max-height:none}
#panel.guide-drawer #rail{flex:1;overscroll-behavior:contain}
#box :is(p,.stamp){font-size:15px;margin:5px 0 13px}
#mobileTools{display:none}
@media(max-width:790px){
 .guide-ready #side{display:none}
 .guide-ready #mobileTools{display:flex;position:sticky;top:0;z-index:12;background:var(--paper);box-shadow:0 3px 12px #12233211;border-bottom:1px solid var(--rule);padding:0 var(--inset,0px);gap:12px}
 #mobileTools button{min-height:43px;font-size:14px;font-weight:670}
 #mobileTools button:first-child{flex:1;min-width:0;white-space:nowrap;overflow:hidden;text-overflow:ellipsis;text-align:left}
 #mobileTools button:last-child{font-size:22px;padding:0 5px}
 #guide .subnav a{min-height:37px}
}
@media(prefers-reduced-motion:reduce){#panel[open],#panel.guide-drawer[open],.subnav{animation:none}.navrow i{transition:none}}
@media print{#side,#panel,#mobileTools{display:none!important}}
"""
