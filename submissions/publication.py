"""Publish administrator-approved submissions through the existing archive publisher."""
import hashlib
import json
import subprocess
import sys
from urllib.parse import urlencode

from submissions.publication_keys import publication_target
from submissions.read_inbox import CREDENTIALS, ORIGIN, InboxError, admin_session


def approved_submissions(origin=ORIGIN, credentials=CREDENTIALS):
    submissions = []
    cursor = None
    with admin_session(origin, credentials) as (get, _):
        while True:
            path = "/admin/api/publications"
            if cursor:
                path += "?" + urlencode({"after": cursor})
            response = get(path)
            submissions.extend(response["submissions"])
            following = response["next"]
            if following is None:
                return submissions
            if cursor and following <= cursor:
                raise InboxError("发布队列页码异常")
            cursor = following


def archive_approved(records, archive, save, public_document, render_article, thumbnail, page_root, published_at):
    complete = True
    for row in records:
        receipt = row["receipt"]
        try:
            path, report_id = publication_target(receipt)
            author, article = row["author"], row["article"]
            title = article["headline"].strip()
            item = {
                "id": report_id, "kind": "article", "author": author,
                "author_id": "inbox-" + hashlib.sha256(author.encode()).hexdigest()[:16],
                "title": title, "headline": title, "path": path, "url": "reports/" + path,
                "date": article["date"], "time": article["session"],
                "published_at": archive.get(report_id, {}).get("published_at", published_at),
                "layout": article.get("layout", "feature"),
            }
            page = render_article(article, author, registered_author=False)
            image = thumbnail(item, page_root / path, page, b"inbox")
            if image is None:
                complete = False
                continue
            jpeg = image.read_bytes()
            if not jpeg.startswith(b"\xff\xd8"):
                raise ValueError("缩略图格式有误")
            image_path = "thumbnails/" + report_id + ".jpg"
            item["thumbnail"] = image_path + "?v=" + hashlib.sha256(jpeg).hexdigest()[:12]
            save(image_path, jpeg)
            save(item["url"], public_document(page.encode(), report_id))
            archive[report_id] = item
        except (OSError, ValueError, KeyError, TypeError) as error:
            print(f"匿名投稿 {receipt} 发布待重试（{type(error).__name__}）", file=sys.stderr)
            complete = False
    return complete


def confirm_publications(repo, records, fetch, fetch_mirror, verify, *, origin=ORIGIN, credentials=CREDENTIALS):
    if not records:
        return
    local = {item["id"]: item for item in json.loads((repo / "reports.json").read_bytes())}
    candidates = []
    for row in records:
        _, report_id = publication_target(row["receipt"])
        if report_id in local:
            candidates.append((row["receipt"], local[report_id]))
    if not candidates:
        return

    for fetch_site in (fetch, fetch_mirror):
        online = {item["id"]: item for item in json.loads(fetch_site("reports.json"))}
        home = fetch_site("")
        confirmed = []
        for receipt, item in candidates:
            if online.get(item["id"]) != item:
                continue
            try:
                if verify(repo, item, home, fetch_site):
                    confirmed.append((receipt, item))
            except (OSError, ValueError, KeyError, subprocess.SubprocessError):
                continue
        candidates = confirmed
        if not candidates:
            return
    with admin_session(origin, credentials) as (_, post):
        for receipt, _ in candidates:
            post(f"/admin/api/publications/{receipt}/complete")
            print(f"匿名投稿 {receipt} 已上架")
