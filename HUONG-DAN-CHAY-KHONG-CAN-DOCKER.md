# Hướng dẫn chạy hệ thống Data Cleaner + Mzith-Agent (Không cần Docker)

Tài liệu này hướng dẫn chạy trực tiếp toàn bộ hệ thống trên **Windows (PowerShell)** mà không cần cài hay bật Docker Desktop.

---

## 1. Yêu cầu môi trường trên máy

- **Python 3.11+** (khuyến nghị 3.12)
- **Node.js 20+** (kèm `npm`)
- **PostgreSQL** cài trực tiếp trên Windows (mặc định cổng `5432`)

> **Tạo database PostgreSQL lần đầu** (mở pgAdmin hoặc `psql`):
> ```sql
> CREATE USER data_cleaning WITH PASSWORD '123';
> CREATE DATABASE "DATA_CLEANING" OWNER data_cleaning;
> ```

---

## 2. Chạy Backend Data Cleaner (Cổng `8000`)

Mở **PowerShell #1** tại thư mục `DATA-CLEANING-AND-ANALYSIS-`:

```powershell
# 1. Tạo file .env nếu chưa có
if (-not (Test-Path '.env')) { Copy-Item .env.example .env }
```

Mở file `.env` và kiểm tra:
- `JWT_SECRET_KEY`: đặt một chuỗi bí mật bất kỳ (ví dụ `my-local-secret-key-2026`).
- `DATABASE_URL`: trỏ về cổng PostgreSQL trên máy bạn (thường là `5432`):
  ```env
  DATABASE_URL=postgresql+psycopg://data_cleaning:123@127.0.0.1:5432/DATA_CLEANING
  ```

Sau đó cài thư viện và chạy Backend:

```powershell
cd backend
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
uvicorn app.main:app --reload --host 127.0.0.1 --port 8000
```

- Kiểm tra API: http://127.0.0.1:8000/api/health
- Kiểm tra kết nối DB: http://127.0.0.1:8000/api/health/ready
- Swagger UI: http://127.0.0.1:8000/docs

---

## 3. Chạy Frontend Data Cleaner (Cổng `5173`)

Mở **PowerShell #2** tại thư mục `DATA-CLEANING-AND-ANALYSIS-`:

```powershell
npm --prefix frontend ci
npm --prefix frontend run dev
```

Mở trình duyệt theo địa chỉ Vite in ra (mặc định http://127.0.0.1:5173).

---

## 4. Chạy Trợ lý AI `Mzith-Agent` (Cổng `8001`)

Mở **PowerShell #3** tại thư mục `Mzith-Agent` (repo `data-agent`):

```powershell
if (-not (Test-Path '.env')) { Copy-Item .env.example .env }
```

Mở file `.env` trong `Mzith-Agent` và điền:
```env
GEMINI_API_KEY=dien-api-key-gemini-cua-ban
GEMINI_MODEL=gemini-2.5-flash
DATA_CLEANER_API_URL=http://127.0.0.1:8000/api
CORS_ORIGINS=http://127.0.0.1:5173,http://localhost:5173,http://127.0.0.1:5174,http://localhost:5174
```

Sau đó cài thư viện và chạy AI Agent:

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
uvicorn app.main:app --reload --host 127.0.0.1 --port 8001
```

- Kiểm tra AI Agent: http://127.0.0.1:8001/api/health
- Swagger AI Agent: http://127.0.0.1:8001/docs

---

## 5. Xử lý nhanh lỗi thường gặp

| Lỗi | Cách xử lý |
| --- | --- |
| `Không thể kết nối tới Mzith-Agent (cổng 8001)` | Đảm bảo PowerShell #3 đang chạy `uvicorn app.main:app --port 8001`. |
| Lỗi CORS khi Vite chạy ở cổng `5174` | Thêm `http://127.0.0.1:5174` vào `CORS_ORIGINS` trong `.env` của cả Backend và `Mzith-Agent`, rồi khởi động lại. |
| `Thiếu GEMINI_API_KEY` | Điền key thật vào `Mzith-Agent/.env` và khởi động lại `uvicorn`. |
| `Database is not reachable` | Kiểm tra dịch vụ PostgreSQL trên Windows đang bật và cổng (`5432` hay `5433`) khớp với `DATABASE_URL` trong `.env`. |
