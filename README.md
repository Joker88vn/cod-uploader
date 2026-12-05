# COD Uploader

App Windows tự động đăng video lên YouTube (qua API hoặc qua YouTube Studio) cho các kênh **Phương Nhi Bolero** và **COD Rock Ballad** (thêm kênh khác trong cấu hình).

## Cách hoạt động
```
G:\My Drive\05_CA NHAN\Am nhac\_COD_Upload\
  PhuongNhiBolero\   ten-bai.mp4 + ten-bai.json (+ ten-bai.jpg)
  CODRockBallad\     ...
```
App kiểm tra mỗi 20 giây → tải lên YouTube → chuyển file vào `_done\` kèm `ten-bai.result.json` (link video). Lỗi thì vào `_failed\` kèm lý do. Mọi kết quả ghi thêm vào `_COD_Upload\_status.json`.

## Cài đặt (làm 1 lần)
1. Vào https://console.cloud.google.com → tạo project **COD Uploader**.
2. **APIs & Services → Library** → tìm **YouTube Data API v3** → **Enable**.
3. **Google Auth Platform → Branding**: tên app *COD Uploader*, email của anh → Save.
   **Audience**: User type **External** → bấm **Publish app** (chuyển sang *In production*, để đăng nhập không hết hạn sau 7 ngày).
4. **Clients → Create client** → loại **Desktop app** → Create → **Download JSON**.
5. Mở `COD-Uploader.exe` → **Chọn client_secret.json** → chọn file vừa tải.
6. Bấm **Kết nối** cho từng kênh → đăng nhập Google → chọn **đúng kênh** → nếu Google báo *“Google hasn’t verified this app”* bấm **Advanced → Go to COD Uploader** → Allow.
7. Tick **Chạy cùng Windows** để app luôn chạy.

## Cấu hình kênh
Nút **Sửa cấu hình kênh** mở `%APPDATA%\COD Uploader\config.json`: tag mặc định, đoạn chân mô tả, chế độ hiển thị, playlist, khai báo AI… cho từng kênh. Thêm kênh mới: copy một khối trong `"channels"`, đổi khoá (tên thư mục), `name`, `channel_id`.

## File .json của mỗi video
```json
{
  "title": "HAI MÙA NOEL – Phương Nhi Bolero | Sáng tác: Đài Phương Trang",
  "description": "Mô tả…",
  "tags": ["hai mùa noel", "đài phương trang"],
  "thumbnail": "ten-bai.jpg",
  "privacy": "public",
  "publish_at": "2026-12-24T19:00:00+07:00",
  "playlist_id": ""
}
```
Chỉ `title` là bắt buộc. `publish_at` để hẹn giờ.

## Chế độ đăng qua YouTube Studio (v1.1)
Kênh có `"method": "studio"` (mặc định: COD Rock Ballad) được đăng bằng cách app tự thao tác trên YouTube Studio trong một cửa sổ Chrome riêng (hồ sơ `%APPDATA%\COD Uploader\studio_chrome`).
Lần đầu: bấm **Kết nối** ở dòng kênh đó → đăng nhập tài khoản có quyền với kênh → đóng cửa sổ Chrome đó.

Từ v1.3: hỗ trợ hẹn giờ (`publish_at`) và tự khai báo bước "Mức độ phù hợp để chạy quảng cáo" (kênh bật kiếm tiền). Trong .json có thể đặt `"video"` là đường dẫn tuyệt đối tới file video ở thư mục khác — app sẽ không di chuyển file đó.
