# DACN – AI Procurement Agent & Quản Lý Tồn Kho Quán Cà Phê

> **Đồ án Chuyên ngành – Khoa Công nghệ Thông tin – Trường Đại học Công nghệ TP.HCM (HUTECH)**  
> **Giảng viên hướng dẫn:** ThS. Trịnh Công Nhựt  
> **Lớp:** 23DTHD1  

### Thành viên nhóm thực hiện:
| STT | Họ và tên | MSSV | Vai trò chính |
| :---: | :--- | :---: | :--- |
| 1 | **Ngô Kế Nhật Trường** | `2380602390` | **AI & Data Engineer** (Dự báo nhu cầu, Thuật toán MCDM, LLM Agent, Định mức BOM) |
| 2 | **Tăng Duy Kiên** | `2380601131` | **Backend & Database Architect** (FastAPI, SQLAlchemy, PostgreSQL, Docker, Phân quyền RBAC) |
| 3 | **Trần Anh Hào** | `2380600595` | **Frontend Engineer** (Reflex Python Framework, UI/UX Dashboard, Recharts) |

---

## 1. GIỚI THIỆU DỰ ÁN & GIÁ TRỊ CỐT LÕI

Hệ thống giải quyết bài toán sống còn trong quản lý vận hành chuỗi F&B (Quán cà phê): **Cân bằng giữa việc KHÔNG ĐƯỢC THIẾU HÀNG** (làm gián đoạn phục vụ khách) và **KHÔNG ĐƯỢC TỒN DƯ QUÁ MỨC** (tránh hư hỏng hạn dùng ngắn của sữa, trái cây và chống đọng vốn lưu động).

```
[POS Bán hàng] ──> [Định mức BOM] ──> [Tồn kho thực tế] ──> [Dự báo 7 ngày (Prophet/XGBoost)]
                                                                     │
[Quản lý duyệt (Human-in-the-loop)] <── [AI Procurement Agent] <──────┴── [MCDM So sánh NCC]
```

### 4 Nghiệp vụ cốt lõi:
1. **Bóc tách định mức BOM (Bill of Materials):** Quy đổi tự động từ số ly đồ uống bán ra thành lượng gram/ml/đơn vị nguyên liệu tiêu hao thực tế.
2. **Dự báo nhu cầu 7 ngày tới (AI Forecasting):** Sử dụng các mô hình chuỗi thời gian phân tích mùa vụ, thời tiết, sự kiện cuối tuần để dự báo chính xác nhu cầu 7 ngày kế tiếp.
3. **Cảnh báo tồn kho & Điểm đặt hàng lại (ROP):**  
   $$\text{ROP} = \text{Lead Time Demand} + \text{Safety Stock}$$
   Tự động phát hiện cảnh báo **ĐỎ** (Nguy cơ thiếu hàng), **VÀNG** (Tồn dư đọng vốn / Sắp hết hạn) và **XANH** (An toàn).
4. **Trợ lý mua hàng thông minh (AI Procurement Agent):**  
   Tự động so sánh các Nhà cung cấp dựa trên Đơn giá, Thời gian giao hàng (Lead time), Số lượng đặt tối thiểu (MOQ) và Độ uy tín (Thuật toán MCDM). AI Agent lập luận rõ lý do đề xuất để **Quản lý cửa hàng phê duyệt (Human-in-the-loop)**.

---

## 2. KIẾN TRÚC CÔNG NGHỆ (FULL-STACK PYTHON)

Toàn bộ hệ thống được xây dựng trên hệ sinh thái **Python hiện đại**, giúp đồng nhất mã nguồn giữa AI, Backend và Frontend:

* **Backend RESTful API:** [FastAPI](https://fastapi.tiangolo.com/) (Python 3.12), Pydantic v2, SQLAlchemy 2.0 ORM.
* **Frontend Web App:** [Reflex](https://reflex.dev/) (Python Full-stack) – Viết 100% bằng Python nhưng biên dịch ngầm ra React, TailwindCSS, Radix Themes và Recharts.
* **Cơ sở dữ liệu:** PostgreSQL 16 (Môi trường Docker/Production) & SQLite (Môi trường Local Dev tiện lợi).
* **AI & Machine Learning:** Pandas, NumPy, Scikit-learn, Prophet, XGBoost, LangChain / Function Calling.
* **Hạ tầng & Đóng gói:** Docker, Docker Compose, GitHub Actions CI tự động kiểm tra cú pháp và build.

---

## 3. CẤU TRÚC THƯ MỤC DỰ ÁN

```text
DACN/
├── .github/workflows/          # CI/CD Workflows (Backend & Frontend CI)
├── backend/                    # FASTAPI BACKEND (Python 3.12)
│   ├── alembic/                # Quản lý phiên bản Migration cơ sở dữ liệu
│   ├── app/
│   │   ├── api/v1/endpoints/   # Các Router API (dashboard, ingredients, suppliers, dinh_muc_bom, du_bao_ai, bo_sung...)
│   │   ├── core/               # Cấu hình Settings, Database Engine, JWT Security, Phân quyền RBAC
│   │   ├── models/             # Khai báo SQLAlchemy Models (16 bảng: Kho, BOM, Dự báo ML, Nhật ký AI Agent)
│   │   ├── schemas/            # Pydantic v2 Schemas (Validation Request/Response)
│   │   ├── seed/               # Kịch bản sinh dữ liệu mẫu thực tế 12 tháng
│   │   ├── services/           # Nghiệp vụ: Định mức BOM, 5 Mô hình ML Dự báo, ROP/Safety Stock, MCDM, Hybrid AI Agent
│   │   └── main.py             # Entrypoint FastAPI, CORS Middleware
│   ├── du_lieu/                # Dữ liệu mẫu POS, dự báo AI Tuần 6 và kế hoạch bổ sung ROP Tuần 7
│   ├── Dockerfile              # Dockerfile chạy Backend FastAPI
│   ├── requirements.txt        # Thư viện phụ thuộc Backend
│   ├── chay_quy_trinh_bom.py   # Kịch bản bóc tách định mức BOM và làm sạch dữ liệu POS (Tuần 5)
│   ├── chay_huan_luyen_du_bao.py # Kịch bản huấn luyện, so sánh 5 mô hình & dự báo 7 ngày AI (Tuần 6)
│   ├── chay_ke_hoach_bo_sung_tuan7.py # Kịch bản tính ROP, MCDM & chạy Hybrid Multi-Model AI Agent (Tuần 7)
│   ├── chay_kiem_dinh_ai_tuan8_12.py # Kịch bản kiểm định AI Agent, độ nhạy MCDM & tự làm mới ML (Tuần 8-12)
│   ├── ket_noi_postgres.py     # Tiện ích kiểm tra và đồng bộ PostgreSQL
│   └── test_api.py             # Bộ test tự động kiểm thử 100% các endpoint
├── frontend/                   # REFLEX FRONTEND (Python 3.12)
│   ├── frontend/
│   │   ├── components/         # UI Components: Sidebar, Header, KPI StatCard
│   │   ├── pages/              # Các trang: Dashboard, Inventory, Forecast, Suppliers, Proposals, Login
│   │   ├── permissions.py      # Phân quyền giao diện theo vai trò (QUAN_LY, NHAN_VIEN_KHO, ADMIN)
│   │   ├── state.py            # Quản lý State tập trung, kết nối API qua HTTPX
│   │   └── frontend.py         # Entrypoint Reflex App, Theme & Route Registry
│   ├── Dockerfile              # Dockerfile chạy Frontend Reflex
│   ├── requirements.txt        # Thư viện phụ thuộc Frontend
│   └── rxconfig.py             # Cấu hình cổng Frontend (3000) & Event Backend (8001)
├── docs/                       # Báo cáo tiến độ và tài liệu kiến trúc hệ thống
├── database_seed.sql           # File SQL dữ liệu khởi tạo nạp trực tiếp vào Postgres
├── docker-compose.yml          # Đóng gói PostgreSQL, pgAdmin, Backend, Frontend
└── README.md                   # Hướng dẫn kỹ thuật và vận hành hệ thống
```

---

## 4. HƯỚNG DẪN CÀI ĐẶT & CHẠY HỆ THỐNG

### Cách 1: Chạy trọn gói bằng Docker Compose (Khuyên dùng)
Yêu cầu máy tính đã cài đặt [Docker Desktop](https://www.docker.com/).

```bash
# 1. Khởi động toàn bộ dịch vụ (PostgreSQL, pgAdmin, Backend, Frontend)
docker compose up --build
```

Sau khi các container khởi động hoàn tất:
* **Giao diện Dashboard (Frontend Reflex):** [http://localhost:3000](http://localhost:3000)
* **Tài liệu Swagger API (FastAPI Backend):** [http://localhost:8000/docs](http://localhost:8000/docs)
* **Trình quản lý CSDL pgAdmin 4:** [http://localhost:5050](http://localhost:5050)
  * *Email:* `admin@coffee.vn`
  * *Mật khẩu:* `admin`

---

### Cách 2: Chạy cục bộ từng phần (Local Development)

#### Bước 1: Khởi chạy Backend (FastAPI) & Quy trình BOM
```bash
cd backend

# Cài đặt thư viện
pip install -r requirements.txt

# Nạp dữ liệu mẫu vào cơ sở dữ liệu
python app/seed/seed_data.py

# Chạy riêng quy trình làm sạch bán hàng & bóc tách định mức BOM (Tuần 5)
python chay_quy_trinh_bom.py

# Chạy riêng quy trình huấn luyện, so sánh 5 mô hình & dự báo 7 ngày AI (Tuần 6)
python chay_huan_luyen_du_bao.py

# Kiểm thử tự động toàn bộ API, Quy trình dữ liệu & Mô hình Dự báo AI
python test_api.py

# Chạy server FastAPI
uvicorn app.main:app --reload --host 0.0.0.0 --port 8000
```
> Backend API và tài liệu tương tác sẵn sàng tại: [http://localhost:8000/docs](http://localhost:8000/docs)

#### Bước 2: Khởi chạy Frontend (Reflex Python)
Mở một cửa sổ Terminal mới:
```bash
cd frontend

# Cài đặt thư viện frontend
pip install -r requirements.txt

# Khởi chạy ứng dụng Reflex
reflex run
```
> Truy cập giao diện ứng dụng tại: [http://localhost:3000](http://localhost:3000)

---

## 5. DANH SÁCH CÁC API ENDPOINTS CHÍNH

Hệ thống cung cấp đầy đủ RESTful API theo chuẩn OpenAPI 3.0:

| Nhóm chức năng | Phương thức | Endpoint | Mô tả chi tiết |
| :--- | :---: | :--- | :--- |
| **Tổng quan** | `GET` | `/api/v1/dashboard/stats` | Thống kê số lượng nguyên liệu, thiếu ROP, tồn dư, phiếu chờ duyệt |
| | `GET` | `/api/v1/dashboard/alerts` | Danh sách cảnh báo đỏ (thiếu), vàng (tồn dư / hạn dùng) |
| | `GET` | `/api/v1/dashboard/trends` | Dữ liệu tiêu thụ và chi phí BOM quy đổi 12 tháng |
| | `GET` | `/api/v1/dashboard/forecast-summary` | Tóm tắt đường cong dự báo 7 ngày tới theo nguyên liệu |
| **Định mức BOM** | `GET` / `POST` | `/api/v1/dinh-muc-bom/thuc-don-bom` | Danh sách món & lưu món kèm công thức định mức BOM |
| | `PATCH` | `/api/v1/dinh-muc-bom/thuc-don-bom/{id}/trang-thai` | Ngừng bán / mở bán lại món trong thực đơn |
| | `POST` | `/api/v1/dinh-muc-bom/mo-phong-bom` | Mô phỏng quy đổi số ly bán thành lượng nguyên liệu tiêu hao |
| | `POST` | `/api/v1/dinh-muc-bom/hoa-don-pos` | Ghi nhận hóa đơn bán hàng POS, trừ kho FEFO (trả `409` nếu trùng mã phiếu) |
| **Bán hàng Chatbox** | `POST` | `/api/v1/ban-hang/chat` | Chatbox lập phiếu bán hàng xem trước nhiều lượt (không tự trừ kho) |
| **Dự báo AI (Tuần 6)** | `POST` | `/api/v1/du-bao-ai/huan-luyen` | Huấn luyện & so sánh 5 mô hình (Baseline vs ML), cập nhật dự báo 7 ngày 15 nguyên liệu |
| | `GET` | `/api/v1/du-bao-ai/tong-quan` | Báo cáo tổng quan lần huấn luyện, bảng xếp hạng mô hình & dự báo 7 ngày |
| | `GET` | `/api/v1/du-bao-ai/so-sanh-mo-hinh` | Bảng đối sánh MAE / RMSE / MAPE / R² giữa các mô hình Baseline và ML |
| | `GET` | `/api/v1/du-bao-ai/nguyen-lieu/{id}` | Chẩn đoán chuỗi thời gian, Actual vs Predicted trên tập Test & dự báo 7 ngày |
| | `GET` / `PUT` | `/api/v1/du-bao-ai/so-ly-uoc-luong` | Lưu số ly bán ước lượng mỗi ngày cho quán mới (< 42 ngày dữ liệu) |
| **Thông tin quán** | `GET` / `PUT` | `/api/v1/cua-hang` | Đọc & cập nhật thông tin quán cà phê (tên quán, chi nhánh, địa chỉ) |
| | `GET` | `/api/v1/cua-hang/trang-thai-thiet-lap` | Kiểm tra tiến độ 4 bước thiết lập quán lần đầu |
| **Kế hoạch Bổ sung & Hybrid AI Agent (Tuần 7)** | `GET` | `/api/v1/bo-sung/ke-hoach` | Kế hoạch bổ sung ROP, Safety Stock, số lượng cần đặt (MOQ) & NCC tối ưu MCDM |
| | `POST` | `/api/v1/bo-sung/tao-de-xuat` | Tạo phiếu đề xuất mua (`CHO_DUYET`) cho 1 nguyên liệu từ bảng ROP |
| | `POST` | `/api/v1/bo-sung/ai-agent/chay` | Thực thi **Hybrid Multi-Model AI Agent** (Time-Series ML + ROP/MCDM + Gemini 4 Tools) |
| | `GET` | `/api/v1/bo-sung/ai-agent/kien-truc` | Thông số Kiến trúc Kết hợp Đa Mô hình (3 tầng AI & 4 Tools an toàn) |
| | `GET` | `/api/v1/bo-sung/ai-agent/nhat-ky` | Nhật ký suy luận và các bước gọi Tool (Function Calling) của AI Agent |
| **Tồn kho** | `GET` | `/api/v1/ingredients` | Danh sách nguyên liệu kèm trạng thái tính toán ROP tự động |
| | `GET` | `/api/v1/ingredients/{id}` | Chi tiết nguyên liệu, lịch sử nhập lô và dự báo chuỗi thời gian |
| | `GET` | `/api/v1/inventory/batches` | Danh sách các lô hàng kèm cảnh báo hạn sử dụng |
| | `POST` | `/api/v1/inventory/transactions` | Ghi nhận giao dịch xuất / nhập / hao hụt / kiểm kê kho |
| **Nhà cung cấp**| `GET` | `/api/v1/suppliers` | Danh sách nhà cung cấp kèm báo giá chi tiết |
| | `GET` | `/api/v1/suppliers/compare/{id}` | **Thuật toán MCDM** xếp hạng nhà cung cấp tối ưu cho nguyên liệu |
| **AI Đề xuất & Duyệt (Tuần 8)** | `GET` | `/api/v1/proposals` | Danh sách phiếu đề xuất mua hàng do AI Agent tự động lập |
| | `POST` | `/api/v1/proposals` | Tạo phiếu đề xuất thủ công (luôn ở trạng thái `CHO_DUYET`) |
| | `PUT` | `/api/v1/proposals/{id}/details` | Điều chỉnh số lượng các dòng nguyên liệu và tự tính lại `tong_tien_du_kien` |
| | `POST` | `/api/v1/proposals/{id}/action` | **Human-in-the-loop:** Quản lý Phê duyệt / Từ chối (bắt buộc lý do) / Điều chỉnh |
| | `GET` | `/api/v1/proposals/history` | Lịch sử phê duyệt bất biến (Audit Log) |
| **Đơn mua hàng E2E (Tuần 10)** | `GET` | `/api/v1/proposals/orders` | Danh sách đơn mua hàng (`DON_MUA_HANG`), hỗ trợ lọc `trang_thai` / `QUA_HAN` |
| | `GET` | `/api/v1/proposals/orders/{id}` | Chi tiết đơn mua hàng kèm dòng nguyên liệu và số lô đã nhập kho |
| | `PATCH` | `/api/v1/proposals/orders/{id}` | Cập nhật trạng thái đơn mua hàng (`DA_GUI_NCC`, `DANG_GIAO`, `HOAN_THANH`, `HUY`) |
| | `POST` | `/api/v1/proposals/orders/{id}/receive` | Nhận hàng & nhập kho nguyên tử (tạo lô `DMH-xxxx-NLy`, cộng tồn kho, chốt `HOAN_THANH`) |
| **Xác thực & Quản trị** | `POST` | `/api/v1/auth/login` | Đăng nhập hệ thống, cấp mã JWT Access Token |
| | `GET` | `/api/v1/auth/me` | Lấy thông tin tài khoản và vai trò người dùng hiện tại |
| | `GET` / `POST` / `PATCH` | `/api/v1/auth/users` | Quản lý tài khoản người dùng: danh sách, tạo mới, đổi vai trò & khóa/mở khóa (chỉ `ADMIN`) |
| **Hệ thống (Tuần 11)** | `GET` | `/health` & `/api/v1/system/status` | Kiểm tra sức khỏe CSDL, bảo mật RBAC, AI Agent & tác vụ nền |
| | `POST` | `/api/v1/system/run-maintenance` | Kích hoạt thủ công lượt quét ROP & bảo trì dữ liệu định kỳ |

---

## 6. TÀI KHOẢN ĐĂNG NHẬP THỬ NGHIỆM

Hệ thống đã chuẩn bị sẵn các tài khoản phân quyền mẫu:

| Email đăng nhập | Mật khẩu | Vai trò phân quyền | Phạm vi quyền hạn |
| :--- | :---: | :--- | :--- |
| `quanly@coffee.vn` | `admin123` | **Quản lý cửa hàng (QUAN_LY)** | Toàn quyền xem Dashboard, Duyệt/Từ chối đề xuất mua hàng của AI |
| `kho@coffee.vn` | `admin123` | **Nhân viên kho (NHAN_VIEN_KHO)** | Theo dõi tồn kho thực tế, nhập lô hàng mới, ghi nhận hao hụt |
| `admin@coffee.vn` | `admin123` | **Quản trị hệ thống (ADMIN)** | Quản lý người dùng, thiết lập định mức công thức BOM và cấu hình |

---

## 7. KIỂM THỬ HỆ THỐNG (AUTOMATED TEST SUITE)

Hệ thống tích hợp sẵn kịch bản kiểm thử toàn diện kiểm tra tính đúng đắn của toàn bộ logic nghiệp vụ (ROP, MCDM, Duyệt đề xuất, Seed Data, Định mức BOM):

```bash
# Chạy kịch bản kiểm định & xuất báo cáo thực nghiệm AI - Dữ liệu (Tuần 8 - 12)
python backend/chay_kiem_dinh_ai_tuan8_12.py

# Chạy bộ kiểm thử Pytest (Tuần 8 - 12: Workflow duyệt, AI Agent, Đơn mua E2E, RBAC, AI & Data)
cd backend && python -m pytest -v tests

# Chạy kịch bản kiểm thử tích hợp toàn bộ API & AI (Tuần 1 - 12)
python backend/test_api.py

# Chạy bộ kiểm thử Frontend (Tuần 12)
cd frontend && python -m pytest -q tests
```

Kết quả kỳ vọng: **100% các endpoint và business logic đều đạt chuẩn PASS.**
