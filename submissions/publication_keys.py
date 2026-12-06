"""Stable archive paths for approved inbox articles."""
import hashlib
import re

RECEIPT = re.compile(r"[0-9a-f]{24}")


def publication_target(receipt):
    key = receipt.lower().removeprefix("md-")
    if not RECEIPT.fullmatch(key):
        raise ValueError("投稿编号格式有误")
    slug = hashlib.sha256(("inbox:" + key).encode()).hexdigest()[:24]
    path = f"articles/inbox/{slug}.html"
    report = "report-" + hashlib.sha256(path.encode()).hexdigest()[:24]
    return path, report
