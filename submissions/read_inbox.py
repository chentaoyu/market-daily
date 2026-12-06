"""Read the Market Daily inbox with the administrator account saved on this Mac."""
import argparse
from contextlib import contextmanager
from http.cookiejar import CookieJar
import json
from pathlib import Path
import re
import sys
from urllib.error import HTTPError, URLError
from urllib.parse import urlencode
from urllib.request import HTTPRedirectHandler, HTTPCookieProcessor, Request, build_opener

ORIGIN = "https://stock.taomars.com"
CREDENTIALS = Path.home() / "Library/Application Support/Market Daily/Submission Inbox/admin-credentials.json"
RECEIPT = re.compile(r"(?:MD-)?[0-9a-f]{24}", re.IGNORECASE)


class InboxError(Exception):
    pass


class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


@contextmanager
def admin_session(origin, credentials):
    try:
        login = json.loads(credentials.expanduser().read_text(encoding="utf-8"))
        username, password = login["账号"], login["密码"]
        if not isinstance(username, str) or not isinstance(password, str) or not username or not password:
            raise ValueError
    except (OSError, KeyError, ValueError, TypeError):
        raise InboxError(f"无法读取本机管理员凭据文件 {credentials}") from None

    opener = build_opener(NoRedirect(), HTTPCookieProcessor(CookieJar()))

    def call(route, fields=None, *, redirect=False):
        method = "POST" if fields is not None else "GET"
        data = urlencode(fields).encode() if fields is not None else None
        request = Request(origin + route, data=data, headers={"Accept": "application/json"}, method=method)
        try:
            response = opener.open(request, timeout=15)
        except HTTPError as error:
            with error:
                if redirect and error.code == 303 and error.headers.get("Location") == "/admin":
                    return
                raise InboxError(f"{method} {route} 返回 HTTP {error.code}") from None
        except (URLError, OSError):
            raise InboxError(f"无法连接投稿后台 {origin}") from None
        with response:
            if redirect or response.headers.get_content_type() != "application/json":
                raise InboxError(f"{route} 返回的格式有误")
            try:
                return json.load(response)
            except (ValueError, OSError):
                raise InboxError(f"{route} 返回的 JSON 无法读取") from None

    def csrf():
        reply = call("/admin/api/session")
        if not isinstance(reply, dict) or not isinstance(reply.get("csrf"), str):
            raise InboxError("无法建立后台会话")
        return reply["csrf"]

    def post(route):
        return call(route, {"csrf": csrf()})

    call("/admin/login", {"csrf": csrf(), "username": username, "password": password}, redirect=True)
    try:
        yield call, post
    finally:
        try:
            call("/admin/logout", {"csrf": csrf()}, redirect=True)
        except InboxError as error:
            print(f"退出后台会话失败。{error}", file=sys.stderr)


def read_inbox(origin, credentials, path):
    with admin_session(origin, credentials) as (get, _):
        return get(path)


def main():
    parser = argparse.ArgumentParser(description="从投稿后台读取稿件 JSON。")
    parser.add_argument("--origin", default=ORIGIN, help="后台地址。仅支持正式站和本机测试地址")
    parser.add_argument("--credentials", type=Path, help="指定本机凭据文件")
    commands = parser.add_subparsers(dest="command", required=True)
    listing = commands.add_parser("list", help="列出投稿")
    listing.add_argument("--page", default=1, type=int)
    detail = commands.add_parser("show", help="读取一篇稿件")
    detail.add_argument("receipt")
    args = parser.parse_args()

    if args.origin != ORIGIN and not (
        re.fullmatch(r"http://127\.0\.0\.1:[1-9][0-9]{0,4}", args.origin) and args.credentials
    ):
        parser.error("本机测试地址必须为 http://127.0.0.1:端口，并指定测试凭据文件")
    path = "/admin/api/submissions"
    if args.command == "list":
        if args.page < 1:
            parser.error("页码须大于或等于 1")
        path += "?" + urlencode({"page": args.page})
    else:
        if not RECEIPT.fullmatch(args.receipt):
            parser.error("投稿编号格式应为 MD- 加 24 个十六进制字符")
        path += "/" + args.receipt

    try:
        result = read_inbox(args.origin, args.credentials or CREDENTIALS, path)
    except InboxError as error:
        parser.exit(1, f"{error}\n")
    print(json.dumps(result, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
