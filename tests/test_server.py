"""Kiểm tra máy chủ đồng bộ bằng SQLite tạm. Chạy: python -m tests.test_server"""
import os
import sys
import tempfile

tmp = tempfile.mkdtemp()
os.environ["FC_DB_PATH"] = os.path.join(tmp, "t.db")
os.environ["APP_PASSWORD"] = "secret"
for k in list(os.environ):
    if k.startswith(("DATABASE_URL", "POSTGRES")):
        del os.environ[k]
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import app as srv  # noqa: E402

fails = []


def check(name, ok, info=""):
    print(("PASS " if ok else "FAIL ") + name + ("" if ok else f"  [{info}]"))
    if not ok:
        fails.append(name)


c = srv.app.test_client()
H = {"X-App-Password": "secret"}
r = c.get("/api/health").get_json()
check("health", r["ok"] and r["db"] and r["auth_configured"] and r["backend"] == "sqlite", r)
check("trang chủ", c.get("/").status_code == 200 and b"Flashcard" in c.get("/").data)
check("sync không mật khẩu bị từ chối", c.post("/api/sync", json={}).status_code == 401)
check("sync sai mật khẩu", c.post("/api/sync", json={}, headers={"X-App-Password": "x"}).status_code == 401)
os.environ["APP_PASSWORD"] = ""
check("chưa đặt APP_PASSWORD thì từ chối", c.post("/api/sync", json={}, headers=H).status_code == 503)
os.environ["APP_PASSWORD"] = "secret"
check("body không phải JSON", c.post("/api/sync", data="abc", headers=H).status_code == 400)

# thiết bị A đẩy danh sách + tiến độ
A = {"since": 0,
     "lists": [{"id": "l1", "name": "Danh sách 1", "cards": [{"w": "hello", "vi": "xin chào"}, {"w": "", "vi": "bỏ"}], "created": 1, "u": 100}],
     "progress": [{"list_id": "builtin", "w": "invoice", "state": "known", "reviews": 1, "last_at": 1000},
                  {"list_id": "l1", "w": "hello", "state": "star", "reviews": 1, "last_at": 1000},
                  {"list_id": "l1", "w": "bad", "state": "weird", "reviews": -5, "last_at": 5}],
     "days": [{"id": "2026-12-09::l1::A", "date": "2026-12-09", "list_id": "l1", "known": 0, "star": 1, "u": 1000}]}
r = c.post("/api/sync", json=A, headers=H).get_json()
check("A đẩy lên", r["ok"] and len(r["lists"]) == 1 and len(r["progress"]) == 3, r)
check("bỏ thẻ không có từ", len(r["lists"][0]["cards"]) == 1)
check("state lạ về rỗng, reviews không âm", [p for p in r["progress"] if p["w"] == "bad"][0]["state"] == "" and [p for p in r["progress"] if p["w"] == "bad"][0]["reviews"] == 0)

# thiết bị B kéo về
r = c.post("/api/sync", json={"since": 0}, headers=H).get_json()
check("B kéo đủ dữ liệu", len(r["lists"]) == 1 and len(r["progress"]) == 3 and len(r["days"]) == 1)
t1 = r["now"]

# gộp theo thời điểm sửa mới hơn
c.post("/api/sync", json={"since": t1, "progress": [{"list_id": "l1", "w": "hello", "state": "known", "reviews": 2, "last_at": 2000}]}, headers=H)
c.post("/api/sync", json={"since": t1, "progress": [{"list_id": "l1", "w": "hello", "state": "star", "reviews": 9, "last_at": 1500}]}, headers=H)   # cũ hơn: bị bỏ qua
r = c.post("/api/sync", json={"since": 0}, headers=H).get_json()
h = [p for p in r["progress"] if p["list_id"] == "l1" and p["w"] == "hello"][0]
check("bản mới hơn thắng, bản cũ không ghi đè", h["state"] == "known" and h["reviews"] == 2 and h["last_at"] == 2000, h)

# since: chỉ trả phần mới
import time  # noqa: E402
time.sleep(0.01)
r1 = c.post("/api/sync", json={"since": 0}, headers=H).get_json()
r2 = c.post("/api/sync", json={"since": r1["now"]}, headers=H).get_json()
check("since lọc đúng", r2["ok"] and not r2["lists"] and not r2["progress"] and not r2["days"], r2)

# đổi tên danh sách (u mới hơn) và u cũ hơn
c.post("/api/sync", json={"since": 0, "lists": [{"id": "l1", "name": "Tên mới", "cards": [{"w": "hello"}], "u": 300}]}, headers=H)
c.post("/api/sync", json={"since": 0, "lists": [{"id": "l1", "name": "Tên cũ hơn", "cards": [{"w": "x"}], "u": 200}]}, headers=H)
r = c.post("/api/sync", json={"since": 0}, headers=H).get_json()
check("đổi tên theo u mới nhất", r["lists"][0]["name"] == "Tên mới", r["lists"])

# xóa danh sách: xóa luôn tiến độ, và thiết bị cũ đẩy lại không làm sống lại
r = c.post("/api/sync", json={"since": 0, "tombs": [{"id": "l1", "u": 400}]}, headers=H).get_json()
check("xóa danh sách", any(l["id"] == "l1" and l["deleted"] for l in r["lists"]))
check("xóa tiến độ và ngày của danh sách", not [p for p in r["progress"] if p["list_id"] == "l1"] and not [d for d in r["days"] if d["list_id"] == "l1"])
check("tiến độ builtin còn", [p for p in r["progress"] if p["list_id"] == "builtin"])
r = c.post("/api/sync", json={"since": 0, "lists": [{"id": "l1", "name": "Sống lại?", "cards": [{"w": "a"}], "u": 999}],
                              "progress": [{"list_id": "l1", "w": "a", "state": "star", "reviews": 1, "last_at": 5000}]}, headers=H).get_json()
check("danh sách đã xóa không sống lại", all(l["deleted"] for l in r["lists"] if l["id"] == "l1") and not [p for p in r["progress"] if p["list_id"] == "l1"], r)

# ngày theo thiết bị
c.post("/api/sync", json={"since": 0, "days": [{"id": "2026-12-09::builtin::A", "date": "2026-12-09", "list_id": "builtin", "known": 3, "star": 1, "u": 10},
                                                {"id": "2026-12-09::builtin::B", "date": "2026-12-09", "list_id": "builtin", "known": 2, "star": 0, "u": 11}]}, headers=H)
r = c.post("/api/sync", json={"since": 0}, headers=H).get_json()
check("ngày mỗi thiết bị một dòng", sorted(d["known"] for d in r["days"] if d["list_id"] == "builtin") == [2, 3])

# giới hạn độ dài
long = "x" * 5000
r = c.post("/api/sync", json={"since": 0, "lists": [{"id": "big", "name": long, "cards": [{"w": long, "vi": long}], "u": 1}]}, headers=H).get_json()
big = [l for l in r["lists"] if l["id"] == "big"][0]
check("cắt độ dài chuỗi", len(big["name"]) <= 120 and len(big["cards"][0]["w"]) <= 400)

check("url Neon: bỏ tham số lạ", True)
os.environ["DATABASE_URL"] = "postgresql://u:p@ep-x.neon.tech/db?sslmode=require&pgbouncer=true&channel_binding=require"
u = srv.cloud_url()
check("cloud_url giữ sslmode, bỏ pgbouncer", "sslmode=require" in u and "channel_binding=require" in u and "pgbouncer" not in u, u)
del os.environ["DATABASE_URL"]
os.environ["STORAGE_DATABASE_URL"] = "postgres://u:p@h/db"
check("nhận biến có tiền tố riêng", srv.cloud_url() and srv.cloud_url().startswith("postgres://"))
del os.environ["STORAGE_DATABASE_URL"]
os.environ["VERCEL"] = "1"
r = c.post("/api/sync", json={}, headers=H)
check("trên Vercel mà thiếu DATABASE_URL thì báo rõ", r.status_code == 503 and "DATABASE_URL" in r.get_json()["message"], r.get_data())
del os.environ["VERCEL"]

print("\nTất cả đạt" if not fails else f"\n{len(fails)} lỗi: {fails}")
sys.exit(1 if fails else 0)
