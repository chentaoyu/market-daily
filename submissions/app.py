"""Private submission inbox for Market Daily."""
from datetime import datetime, timedelta, timezone
import hashlib
import hmac
import json
import os
from pathlib import Path
import re
import secrets
import sqlite3
import time
from urllib.parse import urlsplit

from flask import Flask, abort, g, jsonify, redirect, render_template, request, send_from_directory, session, url_for
from werkzeug.exceptions import HTTPException

from submissions.publication_keys import RECEIPT, publication_target
from tools.render_article import LIMIT, Invalid, validate

ROOT = Path(__file__).resolve().parent
PAGE_SIZE = 30
LOGIN_LIFETIME = 8 * 3600
BEIJING = timezone(timedelta(hours=8))
REQUEST_KEY = re.compile(r"[0-9a-f]{32}")
EMAIL = re.compile(r"[^@\s]+@[^@\s.]+(?:\.[^@\s.]+)+")
STATUS_LABELS = {"pending": "待审核", "approved": "待上架", "published": "已上架", "rejected": "已拒绝"}
PUBLICATION_PAGE = 10


def credential_digest(username, password, salt):
    return hashlib.pbkdf2_hmac("sha256", (username + "\0" + password).encode(), salt, 600_000)


def digest(value):
    return hashlib.sha256(value.encode()).hexdigest()


def public_receipt(receipt):
    return "MD-" + receipt.upper()


def create_app():
    origin = os.environ.get("MARKET_SUBMISSIONS_ORIGIN", "https://stock.taomars.com").rstrip("/")
    state = Path(os.environ.get("MARKET_SUBMISSIONS_DATA", "/var/lib/market-submissions"))
    config = Path(os.environ.get("MARKET_SUBMISSIONS_AUTH", "/etc/market-submissions/auth.json"))
    auth = json.loads(config.read_text())
    salt = bytes.fromhex(auth["salt"])
    verifier = bytes.fromhex(auth["verifier"])
    secret = bytes.fromhex(auth["signing_key"])
    if len(salt) < 16 or len(verifier) != 32 or len(secret) < 32:
        raise ValueError("Invalid submission admin verifier or signing key")
    state.mkdir(mode=0o700, parents=True, exist_ok=True)
    database = state / "inbox.sqlite3"

    app = Flask(__name__, static_folder=None)
    app.config.update(
        SECRET_KEY=secret,
        TRUSTED_HOSTS=[urlsplit(origin).hostname],
        SESSION_COOKIE_NAME="market_admin",
        SESSION_COOKIE_PATH="/admin",
        SESSION_COOKIE_SECURE=origin.startswith("https://"),
        SESSION_COOKIE_HTTPONLY=True,
        SESSION_COOKIE_SAMESITE="Strict",
        SESSION_REFRESH_EACH_REQUEST=False,
        PERMANENT_SESSION_LIFETIME=timedelta(seconds=LOGIN_LIFETIME),
        MAX_CONTENT_LENGTH=512 * 1024,
        MAX_FORM_MEMORY_SIZE=512 * 1024,
        MAX_FORM_PARTS=12,
    )
    app.add_template_global(STATUS_LABELS, "status_labels")

    def connect():
        db = sqlite3.connect(database, timeout=5)
        db.row_factory = sqlite3.Row
        db.execute("PRAGMA foreign_keys=ON")
        return db

    db = connect()
    try:
        db.executescript("""
            PRAGMA journal_mode=WAL;
            CREATE TABLE IF NOT EXISTS submissions (
                id TEXT PRIMARY KEY,
                received INTEGER NOT NULL,
                title TEXT NOT NULL,
                author TEXT NOT NULL,
                email TEXT NOT NULL,
                body TEXT NOT NULL
            );
            CREATE INDEX IF NOT EXISTS newest_submissions ON submissions(received DESC, id DESC);
            CREATE TABLE IF NOT EXISTS submission_requests (
                request_key TEXT PRIMARY KEY,
                receipt TEXT NOT NULL UNIQUE REFERENCES submissions(id),
                payload_digest TEXT NOT NULL
            );
            CREATE TABLE IF NOT EXISTS submission_reviews (
                receipt TEXT PRIMARY KEY REFERENCES submissions(id),
                status TEXT NOT NULL CHECK (status IN ('approved', 'published', 'rejected')),
                reviewed INTEGER NOT NULL,
                reason TEXT NOT NULL,
                published INTEGER,
                CHECK ((status = 'published') = (published IS NOT NULL))
            );
            CREATE INDEX IF NOT EXISTS review_queue ON submission_reviews(status, receipt);
            CREATE VIEW IF NOT EXISTS inbox_entries AS
                SELECT submissions.*, submission_requests.receipt IS NOT NULL AS structured,
                       COALESCE(submission_reviews.status, 'pending') AS status,
                       submission_reviews.reviewed, submission_reviews.reason, submission_reviews.published
                FROM submissions
                LEFT JOIN submission_requests ON submissions.id = submission_requests.receipt
                LEFT JOIN submission_reviews ON submissions.id = submission_reviews.receipt;
            CREATE TABLE IF NOT EXISTS admin_sessions (
                token TEXT PRIMARY KEY,
                expires INTEGER NOT NULL
            );
            CREATE TABLE IF NOT EXISTS limits (
                scope TEXT NOT NULL,
                identity TEXT NOT NULL,
                expires INTEGER NOT NULL,
                attempts INTEGER NOT NULL,
                PRIMARY KEY (scope, identity)
            );
        """)
    finally:
        db.close()

    def inbox_db():
        if "db" not in g:
            g.db = connect()
        return g.db

    @app.teardown_appcontext
    def close_db(_error):
        db = g.pop("db", None)
        if db is not None:
            db.close()

    @app.before_request
    def check_post():
        if request.method == "POST":
            if request.headers.get("Origin", origin) != origin:
                abort(403)
            media_type = "application/json" if request.endpoint == "submit" else "application/x-www-form-urlencoded"
            if request.mimetype != media_type:
                abort(415)

    @app.errorhandler(HTTPException)
    def api_error(error):
        if request.path == "/api/submissions" or request.path.startswith("/admin/api/"):
            response = error.get_response()
            response.set_data(app.json.dumps({"error": error.name}))
            response.mimetype = "application/json"
            return response
        return error

    @app.after_request
    def private_response(response):
        response.headers["Cache-Control"] = "no-store"
        response.headers["Content-Security-Policy"] = (
            "default-src 'self'; frame-ancestors 'none'; base-uri 'none'; "
            "object-src 'none'; form-action 'self'"
        )
        response.headers["X-Content-Type-Options"] = "nosniff"
        response.headers["Referrer-Policy"] = "same-origin"
        response.headers["X-Robots-Tag"] = "noindex, nofollow"
        return response

    def attempt_identity():
        address = request.remote_addr or ""
        if address in ("127.0.0.1", "::1"):
            address = request.headers.get("X-Real-IP", address)
        return hmac.new(secret, address.encode(), hashlib.sha256).hexdigest()

    def reserve_attempt(db, scope, key, maximum, seconds):
        now = int(time.time())
        db.execute("DELETE FROM limits WHERE expires <= ?", (now,))
        return db.execute(
            """INSERT INTO limits VALUES (?, ?, ?, 1)
               ON CONFLICT(scope, identity) DO UPDATE SET attempts = attempts + 1
               WHERE attempts < ?""",
            (scope, key, now + seconds, maximum),
        ).rowcount == 1

    @app.template_filter("beijing_time")
    def beijing_time(value):
        return datetime.fromtimestamp(value, BEIJING).strftime("%Y.%m.%d %H:%M")

    @app.get("/admin/assets/<path:filename>")
    def assets(filename):
        return send_from_directory(ROOT / "assets", filename)

    @app.get("/submit")
    def previous_submission_entry():
        return redirect("/#join")

    @app.post("/api/submissions")
    def submit():
        # A new key identifies a new submission. Retries reuse the same key and payload.
        key = request.headers.get("Idempotency-Key", "")
        if not REQUEST_KEY.fullmatch(key):
            return jsonify(error="Idempotency-Key 须为 32 个小写十六进制字符。"), 400
        try:
            payload = request.get_json(silent=True)
        except RecursionError:
            return jsonify(error="稿件 JSON 嵌套过深。"), 400
        if (
            not isinstance(payload, dict) or set(payload) - {"author", "email", "consent", "article"}
            or payload.get("consent") is not True
        ):
            return jsonify(error="请提供署名、稿件与作者的明确发表授权。"), 400
        author, email = payload.get("author"), payload.get("email", "")
        if not isinstance(author, str) or not 1 <= len(author.strip()) <= 20:
            return jsonify(error="署名须为 1–20 个字符。"), 400
        if not isinstance(email, str) or len(email) > 254 or (email and not EMAIL.fullmatch(email.strip())):
            return jsonify(error="联系邮箱格式有误。"), 400
        author, email = author.strip(), email.strip()
        article = payload.get("article")
        try:
            body = json.dumps(article, ensure_ascii=False, allow_nan=False, sort_keys=True, separators=(",", ":"))
            if len(body) > LIMIT:
                return jsonify(error="稿件正文上限为 48000 字符。"), 400
            validate(article, registered_author=False)
            cutoff = datetime.fromisoformat(article["date"] + "T" + article["session"]).replace(tzinfo=BEIJING)
            payload_digest = digest(json.dumps([author, email, body], ensure_ascii=False))
        except Invalid as error:
            return jsonify(error=str(error)), 400
        except (ValueError, RecursionError):
            return jsonify(error="请检查稿件的 JSON 文本、数值和资料截止时间。"), 400
        if cutoff > datetime.now(BEIJING):
            return jsonify(error="北京时间资料截止时间须早于或等于投稿时间。"), 400

        db = inbox_db()
        request_key = digest(key)
        with db:
            db.execute("BEGIN IMMEDIATE")
            existing = db.execute(
                "SELECT receipt, payload_digest FROM submission_requests WHERE request_key = ?", (request_key,),
            ).fetchone()
            if existing:
                if not hmac.compare_digest(existing["payload_digest"], payload_digest):
                    return jsonify(error="该 Idempotency-Key 已用于另一份稿件。"), 409
                return jsonify(receipt=public_receipt(existing["receipt"]), status="received")
            if not reserve_attempt(db, "submit", attempt_identity(), 12, 3600):
                return jsonify(error="提交较频繁，请稍后使用原 Idempotency-Key 重试。"), 429, {"Retry-After": "3600"}
            receipt = secrets.token_hex(12)
            db.execute(
                """INSERT INTO submissions (id, received, title, author, email, body)
                   VALUES (?, ?, ?, ?, ?, ?)""",
                (receipt, int(time.time()), article["headline"].strip(), author, email, body),
            )
            db.execute("INSERT INTO submission_requests VALUES (?, ?, ?)", (request_key, receipt, payload_digest))
        return jsonify(receipt=public_receipt(receipt), status="received"), 201

    def csrf_token():
        if "csrf" not in session:
            session["csrf"] = secrets.token_urlsafe(24)
        return session["csrf"]

    def check_csrf():
        expected = session.get("csrf")
        supplied = request.form.get("csrf", "")
        if not expected or not hmac.compare_digest(expected.encode(), supplied.encode()):
            abort(403)

    def authenticated():
        token = session.get("admin")
        return bool(token and inbox_db().execute(
            "SELECT 1 FROM admin_sessions WHERE token = ? AND expires > ?",
            (digest(token), int(time.time())),
        ).fetchone())

    def login_form(error=None):
        return render_template("login.html", csrf=csrf_token(), error=error)

    def list_submissions():
        db = inbox_db()
        total = db.execute("SELECT COUNT(*) FROM submissions").fetchone()[0]
        last = max(1, (total + PAGE_SIZE - 1) // PAGE_SIZE)
        page = max(1, min(last, request.args.get("page", 1, type=int)))
        rows = db.execute(
            """SELECT id, received, title, author, status, reviewed, published FROM inbox_entries
               ORDER BY received DESC, id DESC LIMIT ? OFFSET ?""",
            (PAGE_SIZE, (page - 1) * PAGE_SIZE),
        ).fetchall()
        return rows, total, page, last

    @app.get("/admin", strict_slashes=False)
    def admin():
        if not authenticated():
            return login_form()
        rows, total, page, last = list_submissions()
        return render_template("admin.html", rows=rows, total=total, page=page, last=last, csrf=csrf_token())

    @app.post("/admin/login")
    def login():
        check_csrf()
        db = inbox_db()
        identity = attempt_identity()
        with db:
            db.execute("BEGIN IMMEDIATE")
            if not reserve_attempt(db, "login", identity, 8, 900):
                return login_form("登录尝试较频繁，请稍后再试。"), 429
            expires = db.execute("SELECT expires FROM limits WHERE scope = 'login' AND identity = ?",
                                 (identity,)).fetchone()["expires"]
        username, password = request.form.get("username", ""), request.form.get("password", "")
        if (
            not 1 <= len(username) <= 96 or not 1 <= len(password) <= 256
            or "\0" in username or "\0" in password
            or not hmac.compare_digest(credential_digest(username, password, salt), verifier)
        ):
            return login_form("账号或密码有误。"), 401

        token = secrets.token_urlsafe(32)
        now = int(time.time())
        with db:
            db.execute(
                """UPDATE limits SET attempts = attempts - 1
                   WHERE scope = 'login' AND identity = ? AND expires = ? AND attempts > 0""",
                (identity, expires),
            )
            db.execute("DELETE FROM admin_sessions WHERE expires <= ?", (now,))
            if session.get("admin"):
                db.execute("DELETE FROM admin_sessions WHERE token = ?", (digest(session["admin"]),))
            db.execute("INSERT INTO admin_sessions VALUES (?, ?)", (digest(token), now + LOGIN_LIFETIME))
        session.clear()
        session.permanent = True
        session["admin"] = token
        return redirect(url_for("admin"), code=303)

    @app.post("/admin/logout")
    def logout():
        check_csrf()
        if session.get("admin"):
            db = inbox_db()
            with db:
                db.execute("DELETE FROM admin_sessions WHERE token = ?", (digest(session["admin"]),))
        session.clear()
        return redirect(url_for("admin"), code=303)

    def find_submission(receipt):
        value = receipt.lower().removeprefix("md-")
        if not RECEIPT.fullmatch(value):
            abort(404)
        row = inbox_db().execute("SELECT * FROM inbox_entries WHERE id = ?", (value,)).fetchone()
        if row is None:
            abort(404)
        return row

    def published_url(receipt):
        return origin + "/?report=" + publication_target(receipt)[1]

    def submission_page(row, error=None):
        article = json.loads(row["body"]) if row["structured"] else None
        return render_template(
            "detail.html", row=row, article=article, receipt=public_receipt(row["id"]), csrf=csrf_token(), error=error,
            article_json=json.dumps(article, ensure_ascii=False, indent=2) if article else None,
            published_url=published_url(row["id"]) if row["status"] == "published" else None,
        )

    @app.get("/admin/submissions/<receipt>")
    def detail(receipt):
        if not authenticated():
            return redirect(url_for("admin"), code=303)
        return submission_page(find_submission(receipt))

    @app.post("/admin/submissions/<receipt>/review")
    def review(receipt):
        if not authenticated():
            abort(401)
        check_csrf()
        decision = request.form.get("decision")
        reason = request.form.get("reason", "").strip() if decision == "rejected" else ""
        if decision not in ("approved", "rejected") or len(reason) > 600:
            abort(400)
        db = inbox_db()
        with db:
            db.execute("BEGIN IMMEDIATE")
            row = find_submission(receipt)
            if row["status"] == decision or (decision == "approved" and row["status"] == "published"):
                return redirect(url_for("detail", receipt=row["id"]), code=303)
            if row["status"] != "pending":
                return submission_page(row, "这篇稿件已经审核，请查看当前状态。"), 409
            if decision == "approved" and not row["structured"]:
                return submission_page(row, "此稿需整理成结构化稿件后重新提交。"), 409
            db.execute(
                "INSERT INTO submission_reviews (receipt, status, reviewed, reason) VALUES (?, ?, ?, ?)",
                (row["id"], decision, int(time.time()), reason),
            )
        return redirect(url_for("detail", receipt=row["id"]), code=303)

    def summary(row):
        result = {
            "receipt": public_receipt(row["id"]),
            "received_at": datetime.fromtimestamp(row["received"], BEIJING).isoformat(),
            "title": row["title"],
            "author": row["author"],
            "status": row["status"],
        }
        if row["reviewed"] is not None:
            result["reviewed_at"] = datetime.fromtimestamp(row["reviewed"], BEIJING).isoformat()
        if row["status"] == "published":
            result["published_at"] = datetime.fromtimestamp(row["published"], BEIJING).isoformat()
            result["published_url"] = published_url(row["id"])
        return result

    @app.get("/admin/api/session")
    def api_session():
        return jsonify(csrf=csrf_token())

    @app.get("/admin/api/submissions")
    def api_list():
        if not authenticated():
            abort(401)
        rows, total, page, last = list_submissions()
        return jsonify(submissions=[summary(row) for row in rows], total=total, page=page, pages=last)

    @app.get("/admin/api/submissions/<receipt>")
    def api_detail(receipt):
        if not authenticated():
            abort(401)
        row = find_submission(receipt)
        result = summary(row)
        if row["email"]:
            result["email"] = row["email"]
        if row["reason"]:
            result["review_reason"] = row["reason"]
        if row["structured"]:
            result["article"] = json.loads(row["body"])
        else:
            result["body"] = row["body"]
        return jsonify(result)

    @app.get("/admin/api/publications")
    def publications():
        if not authenticated():
            abort(401)
        after = request.args.get("after", "")
        if after and not RECEIPT.fullmatch(after):
            abort(400)
        rows = inbox_db().execute(
            """SELECT submissions.id, author, body, reviewed FROM submission_reviews
               JOIN submissions ON submissions.id = submission_reviews.receipt
               WHERE status = 'approved' AND receipt > ? ORDER BY receipt LIMIT ?""",
            (after, PUBLICATION_PAGE + 1),
        ).fetchall()
        batch = rows[:PUBLICATION_PAGE]
        return jsonify(
            submissions=[
                {
                    "receipt": public_receipt(row["id"]), "author": row["author"], "article": json.loads(row["body"]),
                    "reviewed_at": datetime.fromtimestamp(row["reviewed"], BEIJING).isoformat(),
                }
                for row in batch
            ],
            next=batch[-1]["id"] if len(rows) > PUBLICATION_PAGE else None,
        )

    @app.post("/admin/api/publications/<receipt>/complete")
    def complete_publication(receipt):
        if not authenticated():
            abort(401)
        check_csrf()
        db = inbox_db()
        with db:
            db.execute("BEGIN IMMEDIATE")
            row = find_submission(receipt)
            if row["status"] == "approved":
                db.execute("UPDATE submission_reviews SET status = 'published', published = ? WHERE receipt = ?",
                           (int(time.time()), row["id"]))
            elif row["status"] != "published":
                abort(409)
        return jsonify(status="published", published_url=published_url(row["id"]))

    return app


if __name__ == "__main__":
    from waitress import serve

    serve(
        create_app(),
        host="127.0.0.1",
        port=int(os.environ.get("MARKET_SUBMISSIONS_PORT", "8787")),
        threads=4,
        max_request_body_size=512 * 1024,
    )
