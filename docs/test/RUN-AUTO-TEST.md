# Chạy kiểm thử và xuất báo cáo tự động

Mở PowerShell 7 tại thư mục gốc `DATA-CLEANING-AND-ANALYSIS-`.

## Chuẩn bị lần đầu

Chạy các lệnh sau để cài phụ thuộc cho Python 3.12 và Node.js 22.12 trở lên. Nếu đã có `backend/.venv`, có thể bỏ qua lệnh tạo môi trường ảo.

```powershell
python -m venv backend/.venv
.\backend\.venv\Scripts\python.exe -m pip install -r backend/requirements.txt
npm.cmd --prefix frontend ci
```

## Chạy kiểm thử

```powershell
pwsh -NoProfile -ExecutionPolicy Bypass -File .\scripts\run-tests.ps1
```

Lệnh chạy unit test backend, unit test frontend và build frontend. Để chạy thêm kiểm thử tích hợp, mở Docker Desktop và chuẩn bị `.env` theo `.env.example` với khóa JWT dành cho môi trường phát triển. Lệnh sau khởi động Docker Compose và để các dịch vụ tiếp tục chạy sau khi kiểm thử xong.

```powershell
pwsh -NoProfile -ExecutionPolicy Bypass -File .\scripts\run-tests.ps1 -IncludeIntegration
```

## Xem báo cáo

Mỗi lần chạy tạo một file Excel `.xlsx` và một file HTML cùng tên có dấu thời gian trong [test_auto_report](test_auto_report/). Script in đường dẫn báo cáo khi kết thúc, kể cả khi một bước kiểm thử thất bại.

- **Tổng hợp** hiển thị trạng thái, số ca đạt, lỗi, bỏ qua, thời lượng và mã thoát của mỗi bước.
- **Chi tiết ca test** liệt kê các ca đã chạy và kết quả. Thời lượng từng ca chỉ xuất hiện khi trình chạy test cung cấp số liệu.
- **Nhật ký** lưu đầu ra theo dòng để tra nguyên nhân khi gặp lỗi.

Mở file `.xlsx` trong Excel để lọc theo bộ kiểm thử hoặc trạng thái. Script xuất Excel bằng thư viện chuẩn Python, không cần cài thêm gói để tạo báo cáo.

- `PASS` nghĩa là bước chạy thành công.
- `PARTIAL` nghĩa là bước chạy thành công và có ca bị bỏ qua.
- `FAIL` nghĩa là bước gặp lỗi. Script trả mã thoát 1 nếu có bước thất bại.
- `NOT RUN` nghĩa là chưa chọn test tích hợp hoặc Docker Compose chưa khởi động được.
