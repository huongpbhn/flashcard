"""Flashcard từ vựng: máy chủ nhỏ để đồng bộ kết quả học với database Neon (Postgres) trên Vercel.

- GET  /            trả về giao diện (index.html)
- GET  /api/health  trạng thái máy chủ và database (không cần mật khẩu)
- POST /api/sync    đồng bộ hai chiều: nhận thay đổi của thiết bị, trả về thay đổi mới trên database
                    (cần header X-App-Password khớp biến môi trường APP_PASSWORD)

Biến môi trường:
  DATABASE_URL (hoặc POSTGRES_URL…)  chuỗi kết nối Neon. Không có thì chạy trên máy bằng SQLite (file local.db).
  APP_PASSWORD                       mật khẩu đồng bộ. Chưa đặt thì /api/sync từ chối.

Quy tắc gộp dữ liệu: bản ghi nào có thời điểm sửa mới hơn thì thắng (last-write-wins).
Câu lệnh SQL viết theo phần chung của SQLite và Postgres; ký hiệu tham số ? được đổi thành %s khi dùng Postgres.
"""
import hmac
import json
import os
import sqlite3
import tempfile
import threading
import time
from urllib.parse import parse_qsl, urlencode, urlsplit, urlunsplit

from flask import Flask, Response, jsonify, request

BASE = os.path.dirname(os.path.abspath(__file__))
app = Flask(__name__)
app.config["MAX_CONTENT_LENGTH"] = 4 * 1024 * 1024        # giới hạn body của Vercel khoảng 4,5 MB

CLOUD_ENV_KEYS = ("DATABASE_URL", "POSTGRES_URL", "POSTGRES_URL_NON_POOLING", "DATABASE_URL_UNPOOLED")
_LIBPQ_PARAMS = {"sslmode", "connect_timeout", "channel_binding", "application_name", "options",
                 "sslrootcert", "target_session_attrs"}

MAX_LISTS, MAX_CARDS, MAX_PROGRESS, MAX_DAYS, MAX_TEXT = 100, 10000, 60000, 20000, 400

SCHEMA = [
    """CREATE TABLE IF NOT EXISTS fc_lists (
        id TEXT PRIMARY KEY, name TEXT NOT NULL, cards TEXT NOT NULL, created BIGINT NOT NULL DEFAULT 0,
        u BIGINT NOT NULL DEFAULT 0, deleted INTEGER NOT NULL DEFAULT 0, srv_at BIGINT NOT NULL DEFAULT 0)""",
    """CREATE TABLE IF NOT EXISTS fc_progress (
        list_id TEXT NOT NULL, w TEXT NOT NULL, state TEXT NOT NULL DEFAULT '', reviews INTEGER NOT NULL DEFAULT 0,
        last_at BIGINT NOT NULL DEFAULT 0, srv_at BIGINT NOT NULL DEFAULT 0, PRIMARY KEY (list_id, w))""",
    """CREATE TABLE IF NOT EXISTS fc_days (
        id TEXT PRIMARY KEY, day TEXT NOT NULL, list_id TEXT NOT NULL, known INTEGER NOT NULL DEFAULT 0,
        star INTEGER NOT NULL DEFAULT 0, u BIGINT NOT NULL DEFAULT 0, srv_at BIGINT NOT NULL DEFAULT 0)""",
    "CREATE INDEX IF NOT EXISTS fc_lists_srv ON fc_lists (srv_at)",
    "CREATE INDEX IF NOT EXISTS fc_progress_srv ON fc_progress (srv_at)",
    "CREATE INDEX IF NOT EXISTS fc_days_srv ON fc_days (srv_at)",
]


# ---------------------------------------------------------------- kết nối
def _is_pg_url(v: str) -> bool:
    return (v or "").strip().lower().startswith(("postgres://", "postgresql://"))


def cloud_url():
    """Chuỗi kết nối Postgres từ biến môi trường (bỏ tham số libpq không hiểu), hoặc None."""
    key = next((k for k in CLOUD_ENV_KEYS if _is_pg_url(os.environ.get(k, ""))), None)
    if not key:       # Vercel cho đặt tiền tố riêng khi gắn Neon, ví dụ STORAGE_DATABASE_URL
        cands = sorted(k for k, v in os.environ.items() if _is_pg_url(v))
        cands.sort(key=lambda k: any(x in k.upper() for x in ("UNPOOLED", "NON_POOLING")))
        key = cands[0] if cands else None
    if not key:
        return None
    p = urlsplit(os.environ[key].strip())
    keep = [(k, v) for k, v in parse_qsl(p.query) if k in _LIBPQ_PARAMS]
    return urlunsplit((p.scheme, p.netloc, p.path, urlencode(keep), ""))


class NoDatabase(Exception):
    pass


class DB:
    def __init__(self):
        url = cloud_url()
        if url:
            import psycopg                                   # chỉ cần khi dùng Neon
            self.raw, self.pg = psycopg.connect(url, connect_timeout=10), True
        elif os.environ.get("VERCEL"):
            raise NoDatabase("Chưa có biến môi trường DATABASE_URL trên Vercel.")
        else:
            path = os.environ.get("FC_DB_PATH") or os.path.join(BASE, "local.db")
            self.raw, self.pg = sqlite3.connect(path), False

    def _sql(self, sql):
        return sql.replace("?", "%s") if self.pg else sql

    def execute(self, sql, params=()):
        cur = self.raw.cursor()
        cur.execute(self._sql(sql), tuple(params))
        return cur

    def many(self, sql, rows):
        if rows:
            cur = self.raw.cursor()
            cur.executemany(self._sql(sql), rows)

    def rows(self, sql, params=()):
        cur = self.execute(sql, params)
        out = cur.fetchall()
        cur.close()
        return out

    def commit(self):
        self.raw.commit()

    def close(self):
        try:
            self.raw.close()
        except Exception:
            pass

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        if exc[0]:
            try:
                self.raw.rollback()
            except Exception:
                pass
        self.close()


_schema_ready = {}
_schema_lock = threading.Lock()


def ensure_schema(db: DB):
    key = cloud_url() or os.environ.get("FC_DB_PATH") or "sqlite"
    if _schema_ready.get(key):
        return
    with _schema_lock:
        for stmt in SCHEMA:
            db.execute(stmt)
        db.commit()
        _schema_ready[key] = True


# ---------------------------------------------------------------- tiện ích
def now_ms() -> int:
    return int(time.time() * 1000)


def check_auth():
    """None nếu hợp lệ, ngược lại là Response lỗi."""
    pw = os.environ.get("APP_PASSWORD", "")
    if not pw:
        return jsonify(ok=False, code="no_password", message="Chưa đặt biến môi trường APP_PASSWORD trên máy chủ."), 503
    given = request.headers.get("X-App-Password", "")
    if not hmac.compare_digest(given.encode(), pw.encode()):
        time.sleep(0.4)                                        # làm chậm việc dò mật khẩu
        return jsonify(ok=False, code="bad_password", message="Sai mật khẩu."), 401
    return None


def _s(v, n=MAX_TEXT) -> str:
    return str(v if v is not None else "")[:n]


def _i(v, default=0) -> int:
    try:
        return int(v)
    except (TypeError, ValueError):
        return default


def clean_cards(cards):
    out = []
    for c in (cards or [])[:MAX_CARDS]:
        if isinstance(c, dict) and _s(c.get("w")).strip():
            out.append({k: _s(c.get(k)) for k in ("w", "p", "vi", "en", "ex", "s")})
    return out


# ---------------------------------------------------------------- giao diện
@app.get("/")
def index():
    with open(os.path.join(BASE, "index.html"), "rb") as f:
        return Response(f.read(), mimetype="text/html; charset=utf-8", headers={"Cache-Control": "no-cache"})


@app.get("/healthz")
@app.get("/api/health")
def health():
    info = {"ok": True, "auth_configured": bool(os.environ.get("APP_PASSWORD")),
            "backend": "postgres" if cloud_url() else "sqlite", "db": False}
    try:
        with DB() as db:
            ensure_schema(db)
            db.rows("SELECT 1")
            info["db"] = True
    except NoDatabase as exc:
        info["error"] = str(exc)
    except Exception as exc:  # noqa: BLE001
        info["error"] = f"Không kết nối được database ({type(exc).__name__})."
    return jsonify(info)


# ---------------------------------------------------------------- đồng bộ
@app.post("/api/sync")
def sync():
    bad = check_auth()
    if bad:
        return bad
    d = request.get_json(silent=True)
    if not isinstance(d, dict):
        return jsonify(ok=False, message="Dữ liệu gửi lên không hợp lệ."), 400
    lists, tombs = (d.get("lists") or [])[:MAX_LISTS], (d.get("tombs") or [])[:MAX_LISTS]
    progress, days = (d.get("progress") or [])[:MAX_PROGRESS], (d.get("days") or [])[:MAX_DAYS]
    since = max(0, _i(d.get("since")))
    now = now_ms()
    try:
        with DB() as db:
            ensure_schema(db)
            # 1) xóa danh sách (tombstone): xóa luôn tiến độ và kết quả ngày của danh sách đó
            for t in tombs:
                if not isinstance(t, dict) or not _s(t.get("id")):
                    continue
                lid, u = _s(t["id"], 64), _i(t.get("u"), now)
                db.execute("INSERT INTO fc_lists (id, name, cards, created, u, deleted, srv_at) VALUES (?, '', '[]', 0, ?, 1, ?) "
                           "ON CONFLICT (id) DO UPDATE SET deleted = 1, cards = '[]', u = excluded.u, srv_at = excluded.srv_at "
                           "WHERE fc_lists.u < excluded.u", (lid, u, now))
                db.execute("DELETE FROM fc_progress WHERE list_id = ?", (lid,))
                db.execute("DELETE FROM fc_days WHERE list_id = ?", (lid,))
            deleted = {r[0] for r in db.rows("SELECT id FROM fc_lists WHERE deleted = 1")}

            # 2) danh sách từ
            for l in lists:
                if not isinstance(l, dict) or not _s(l.get("id")) or _s(l["id"], 64) in deleted:
                    continue
                cards = clean_cards(l.get("cards"))
                db.execute("INSERT INTO fc_lists (id, name, cards, created, u, deleted, srv_at) VALUES (?, ?, ?, ?, ?, 0, ?) "
                           "ON CONFLICT (id) DO UPDATE SET name = excluded.name, cards = excluded.cards, u = excluded.u, "
                           "srv_at = excluded.srv_at WHERE fc_lists.deleted = 0 AND fc_lists.u < excluded.u",
                           (_s(l["id"], 64), _s(l.get("name"), 120) or "Danh sách", json.dumps(cards, ensure_ascii=False),
                            _i(l.get("created")), _i(l.get("u"), now), now))

            # 3) tiến độ từng từ
            prog_rows = [(_s(p["list_id"], 64), _s(p["w"], 200), p.get("state") if p.get("state") in ("star", "known") else "",
                          max(0, _i(p.get("reviews"))), _i(p.get("last_at"), now), now)
                         for p in progress if isinstance(p, dict) and _s(p.get("list_id")) and _s(p.get("w"))
                         and _s(p["list_id"], 64) not in deleted]
            db.many("INSERT INTO fc_progress (list_id, w, state, reviews, last_at, srv_at) VALUES (?, ?, ?, ?, ?, ?) "
                    "ON CONFLICT (list_id, w) DO UPDATE SET state = excluded.state, reviews = excluded.reviews, "
                    "last_at = excluded.last_at, srv_at = excluded.srv_at WHERE fc_progress.last_at < excluded.last_at", prog_rows)

            # 4) kết quả theo ngày (mỗi thiết bị một dòng)
            day_rows = [(_s(x["id"], 120), _s(x.get("date"), 10), _s(x.get("list_id"), 64), max(0, _i(x.get("known"))),
                         max(0, _i(x.get("star"))), _i(x.get("u"), now), now)
                        for x in days if isinstance(x, dict) and _s(x.get("id")) and _s(x.get("list_id")) and _s(x.get("date"))
                        and _s(x["list_id"], 64) not in deleted]
            db.many("INSERT INTO fc_days (id, day, list_id, known, star, u, srv_at) VALUES (?, ?, ?, ?, ?, ?, ?) "
                    "ON CONFLICT (id) DO UPDATE SET known = excluded.known, star = excluded.star, u = excluded.u, "
                    "srv_at = excluded.srv_at WHERE fc_days.u < excluded.u", day_rows)
            db.commit()

            # 5) trả về những gì đã đổi trên database kể từ lần đồng bộ trước
            out_lists = [{"id": r[0], "name": r[1], "cards": json.loads(r[2] or "[]"), "created": r[3], "u": r[4], "deleted": bool(r[5])}
                         for r in db.rows("SELECT id, name, cards, created, u, deleted FROM fc_lists WHERE srv_at > ?", (since,))]
            out_prog = [{"list_id": r[0], "w": r[1], "state": r[2], "reviews": r[3], "last_at": r[4]}
                        for r in db.rows("SELECT list_id, w, state, reviews, last_at FROM fc_progress WHERE srv_at > ?", (since,))]
            out_days = [{"id": r[0], "date": r[1], "list_id": r[2], "known": r[3], "star": r[4], "u": r[5]}
                        for r in db.rows("SELECT id, day, list_id, known, star, u FROM fc_days WHERE srv_at > ?", (since,))]
    except NoDatabase as exc:
        return jsonify(ok=False, code="no_db", message=str(exc)), 503
    except Exception as exc:  # noqa: BLE001
        return jsonify(ok=False, code="db_error", message=f"Lỗi database ({type(exc).__name__}). Kiểm tra DATABASE_URL."), 500
    return jsonify(ok=True, now=now, lists=out_lists, progress=out_prog, days=out_days)


if __name__ == "__main__":
    port = int(os.environ.get("PORT", "5000"))
    print(f"Mở http://127.0.0.1:{port}  (đặt APP_PASSWORD để bật đồng bộ)")
    app.run(host="127.0.0.1", port=port, debug=False, threaded=True)
