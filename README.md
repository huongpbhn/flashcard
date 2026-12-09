# Flashcard TOEIC 2000 từ (đồng bộ Neon + Vercel)

- `index.html`: ứng dụng (2000 từ TOEIC có sẵn, nhập CSV, nhiều danh sách, đánh dấu sao, lịch sử).
- `app.py`: máy chủ Flask (Vercel Python) – API `/api/sync` lưu tiến độ vào Postgres (Neon).
- Dữ liệu luôn lưu ở trình duyệt (IndexedDB); khi có máy chủ + mật khẩu thì tự đồng bộ giữa các thiết bị
  (bản ghi sửa sau cùng thắng).

## Triển khai lên Vercel
1. Tạo database trên Neon (hoặc Vercel → Storage → Neon). Lấy chuỗi kết nối `DATABASE_URL`.
2. Đẩy repo lên GitHub, Vercel → Add New Project → chọn repo (framework: Other).
3. Settings → Environment Variables: `DATABASE_URL` = chuỗi Neon, `APP_PASSWORD` = mật khẩu tự đặt. Redeploy.
4. Mở trang, nhập `APP_PASSWORD` ở khung "Đồng bộ" trên mỗi thiết bị.
Bảng tự tạo ở lần gọi đầu tiên.

## Chạy thử máy tính
```
pip install -r requirements.txt
set APP_PASSWORD=secret   (PowerShell: $env:APP_PASSWORD="secret")
python app.py             # dùng SQLite local.db nếu không có DATABASE_URL
```
Kiểm thử máy chủ: `python -m tests.test_server`

## Giấy phép dữ liệu
Từ vựng dựa trên TSL/NGSL (Browne, Culligan & Phillips), CC BY-SA 4.0; bản phái sinh giữ CC BY-SA 4.0.
