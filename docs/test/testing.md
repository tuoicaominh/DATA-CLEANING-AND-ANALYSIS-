# Kiểm thử Data Cleaner

## Unit test

Backend dùng Python `unittest` và thay phiên làm việc với cơ sở dữ liệu bằng mock. Bộ test bao gồm xác thực, kiểm tra yêu cầu API, đọc và ghi dữ liệu, làm sạch, xử lý lỗi của tác vụ, thống kê và báo cáo chất lượng. Chạy trong PowerShell từ thư mục `backend` với môi trường Python đã cài phụ thuộc trong `requirements.txt`.

```powershell
$env:JWT_SECRET_KEY = 'local-unit-test-key-at-least-32-bytes'
python -m unittest discover -s tests/unit -v
```

Ca đọc và ghi XLSX cần `openpyxl`. Khóa JWT trong ví dụ chỉ dùng trong phiên chạy test.

Frontend dùng trình chạy test tích hợp của Node.js, giả lập `fetch` và render một số component React bằng Vite. Chạy từ thư mục gốc dự án với Node.js 22.12 trở lên.

```powershell
npm --prefix frontend ci
npm --prefix frontend test
```

## Kiểm thử tích hợp backend

Từ thư mục gốc dự án, chuẩn bị `.env` theo [hướng dẫn khởi động](../README.md#chạy-trên-windows) và chạy trên môi trường phát triển.

```powershell
docker compose up --build -d
docker compose exec api python -m unittest -v tests.test_change_password
docker compose exec api python -m unittest -v tests.test_file_api
```

- [test_change_password.py](../backend/tests/test_change_password.py) kiểm tra đổi mật khẩu, đăng nhập lại và từ chối yêu cầu không hợp lệ.
- [test_file_api.py](../backend/tests/test_file_api.py) kiểm tra tải tệp, quyền sở hữu, gửi lại yêu cầu và xóa.

## Kiểm tra luồng trên giao diện

1. Đăng nhập, tải một CSV hợp lệ rồi tải lại cùng nội dung với tên khác. Giao diện báo tệp đã tồn tại.
2. Chạy làm sạch, mở **Tệp đã làm sạch** và tải tệp kết quả.
3. Mở **Phân tích**, kiểm tra báo cáo chất lượng, thống kê từng cột và chọn hai cột để tạo biểu đồ. Bấm một điểm hoặc thanh để xem chi tiết.
4. Mở **Bản ghi đáng ngờ**, kiểm tra phân trang và tải Excel nếu có phát hiện. Xóa tệp kết quả và kiểm tra tệp nguồn còn trong **Làm sạch tệp**.

Chạy `npm --prefix frontend run build` từ thư mục gốc sau khi cài phụ thuộc bằng `npm --prefix frontend ci`.
