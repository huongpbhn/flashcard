# Flashcard từ vựng (TOEIC 2000 từ)

Ứng dụng học từ vựng bằng thẻ flashcard, chạy hoàn toàn trên trình duyệt, không cần cài đặt hay máy chủ.

## Tính năng
- Danh sách có sẵn **TOEIC 2000 từ** (TSL 1.246 từ + NGSL 754 từ chọn lọc) có nghĩa tiếng Việt.
- **Nhập danh sách từ từ file CSV**, có thể nhập nhiều danh sách và chọn danh sách muốn học.
- Đánh dấu **★ Chưa thuộc** hoặc **✓ Đã thuộc**; lọc để chỉ ôn các từ chưa thuộc, chưa học hoặc đã thuộc.
- **Kết quả học lưu vào database** (IndexedDB của trình duyệt): tiến độ từng danh sách và thống kê theo ngày.
- Chia bộ 100 từ, tìm kiếm, xáo trộn, đảo mặt trước thẻ (từ gốc hoặc nghĩa), đọc to từ tiếng Anh.
- Xuất danh sách ra CSV, sao lưu/khôi phục toàn bộ dữ liệu bằng file JSON.

## Cách chạy
Mở file `index.html` bằng Chrome, Edge hoặc Firefox. Hoặc bật GitHub Pages (Settings → Pages → Branch `main`, thư mục `/ (root)`) để dùng trên điện thoại.

## Định dạng file CSV
File UTF-8, dòng đầu là tiêu đề, chỉ cột **Từ** là bắt buộc. Dấu phân cách có thể là dấu phẩy, chấm phẩy hoặc tab.

| Cột | Tên tiêu đề nhận diện |
|---|---|
| Từ | Từ, Word |
| Nghĩa | Nghĩa, Meaning, Nghĩa tiếng Việt |
| Loại từ | Loại từ, POS (n, v, adj, adv hoặc chữ tự do) |
| Định nghĩa | Định nghĩa, Definition |
| Ví dụ | Ví dụ, Example |
| Nguồn | Nguồn, Source |

Nếu file không có dòng tiêu đề: cột 1 là từ, cột 2 là nghĩa, cột 3 là định nghĩa hoặc ví dụ. Xem `data/mau_danh_sach_tu.csv`. File `data/toeic_2000_tu_vung.csv` là toàn bộ danh sách có sẵn, có thể nhập lại để chỉnh sửa.

## Dữ liệu và giấy phép
Danh sách từ dựa trên TOEIC Service List 1.2 và New General Service List 1.2 (Browne, Culligan & Phillips, newgeneralservicelist.org), giấy phép [CC BY-SA 4.0](https://creativecommons.org/licenses/by-sa/4.0/). Nghĩa tiếng Việt và loại từ do Claude soạn thêm; định nghĩa tiếng Anh lấy từ danh sách gốc. Bản phái sinh này giữ nguyên giấy phép CC BY-SA 4.0.

## Lưu ý về dữ liệu học
Database nằm trong trình duyệt đang dùng. Xóa dữ liệu duyệt web sẽ mất kết quả học, vì vậy hãy dùng nút **Lưu file sao lưu** định kỳ.
