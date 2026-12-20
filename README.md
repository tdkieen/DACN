# DACN – AI Procurement Agent & Quản Lý Tồn Kho Quán Cà Phê

> **Đồ án Chuyên ngành – Khoa Công nghệ Thông tin – Trường Đại học Công nghệ TP.HCM (HUTECH)**  
> **Giảng viên hướng dẫn:** ThS. Trịnh Công Nhựt  
> **Lớp:** 23DTHD1  

### Thành viên nhóm thực hiện:
| STT | Họ và tên | MSSV | Vai trò chính |
| :---: | :--- | :---: | :--- |
| 1 | **Ngô Kế Nhật Trường** | `2380602390` | **AI & Data Engineer** (Dự báo nhu cầu, MCDM, AI Agent Gemini, Định mức BOM) |
| 2 | **Tăng Duy Kiên** | `2380601131` | **Backend & Database** (FastAPI, SQLAlchemy, PostgreSQL, Docker, Phân quyền RBAC) |
| 3 | **Trần Anh Hào** | `2380600595` | **Frontend** (Reflex Python, UI/UX, Dashboard, Nhập/Xuất Excel) |

---

## 1. GIỚI THIỆU DỰ ÁN

Hệ thống giúp quán cà phê giải bài toán: **không để thiếu hàng** (gián đoạn bán) nhưng cũng **không tồn dư** (sữa, trái cây hư, đọng vốn).
Thay vì tự theo dõi trên Excel, hệ thống tự trừ kho khi bán, dự báo nhu cầu 7 ngày, báo khi nào cần đặt hàng, chọn nhà cung cấp và lập sẵn phiếu đề xuất để quản lý duyệt.

```
[Bán hàng (Chatbox / Nhập nhanh / Nhập Excel)] ─> [Định mức BOM] ─> [Tồn kho FEFO] ─> [Dự báo 7 ngày (Holt-Winters / Fourier Ridge / Ensemble)]
                                                                                        │
[Quản lý duyệt (Human-in-the-loop)] <── [AI Procurement Agent (Gemini + 4 Tools)] <──── [ROP + Tồn an toàn + MCDM chọn NCC]
        │
        └─> [Đơn mua hàng] ─> [Nhận hàng, nhập lô] ─> [Tồn kho & Dashboard cập nhật]  ─> [Đo độ chính xác dự báo so với thực tế]
```

### Các nghiệp vụ chính
1. **Bán hàng & định mức BOM:** ghi số ly bán theo ca (chatbox gõ tự nhiên, bảng nhập nhanh hoặc nhập file Excel). Hệ thống quy đổi ra lượng nguyên liệu và tự trừ kho theo lô hết hạn trước (FEFO).
2. **Dự báo nhu cầu 7 ngày:** so sánh 5 mô hình (2 mô hình cơ sở Baseline_MA7, Seasonal_Naive và 3 mô hình học máy Holt-Winters, Fourier Ridge, Ensemble), tự chọn mô hình tốt nhất cho từng nguyên liệu. Quán mới chưa đủ 42 ngày dữ liệu thì dùng số ly ước lượng.
3. **Điểm đặt hàng lại (ROP) & ngày hết hàng:** `ROP = nhu cầu trong thời gian giao + tồn an toàn`. Cảnh báo **ĐỎ** (thiếu), **VÀNG** (tồn dư / sắp hết hạn), **XANH** (an toàn), dự đoán ngày hết hàng và hướng chuẩn bị trước 5 ngày.
4. **Chọn nhà cung cấp (MCDM):** chấm điểm theo Giá 40%, Thời gian giao 30%, Chất lượng 15%, Uy tín 15%, có làm tròn theo số lượng mua tối thiểu (MOQ).
5. **AI Procurement Agent:** Gemini Function Calling với 4 tool an toàn, giải thích lý do đề xuất; không có API key thì chạy bộ điều phối cục bộ. Agent chỉ lập phiếu **CHỜ DUYỆT**.
6. **Duyệt đề xuất → Đơn mua hàng → Nhận hàng:** quản lý sửa số lượng, duyệt hoặc từ chối (bắt buộc lý do), hệ thống tách đơn theo nhà cung cấp, nhận hàng thì nhập lô và cộng tồn kho. Lịch sử duyệt không sửa được.
7. **Đo độ chính xác dự báo (MAPE):** so dự báo AI với số bán thực tế ngay trên Tổng quan, đồng thời so với cách tính trung bình 7 ngày kiểu Excel.
8. **Nhập / Xuất Excel:** xuất báo cáo .xlsx định dạng sẵn; nhập danh mục nguyên liệu, tồn kho và lịch sử bán hàng cũ từ Excel/CSV, có bước xem trước và báo lỗi theo từng dòng.

### Vì sao không dùng Excel?
| Việc cần làm | Làm bằng Excel | Làm bằng hệ thống |
| :--- | :--- | :--- |
| Trừ kho khi bán | Tự gõ từng nguyên liệu | Tự trừ theo công thức BOM và lô FEFO |
| Biết khi nào cần đặt hàng | Tự lọc, tự tính | Cảnh báo ROP, dự đoán ngày hết hàng |
| Dự báo nhu cầu | Thường lấy trung bình 7 ngày | Mô hình AI, sai số thấp hơn và **đo được trên Dashboard** |
| Chọn nhà cung cấp | So sánh bằng mắt | Chấm điểm MCDM có giải thích |
| Đặt hàng | Gõ lại phiếu, gửi tay | Agent lập phiếu, quản lý duyệt một bấm, tự sinh đơn theo NCC |
| Nhiều người cùng làm | Dễ ghi đè file | Phân quyền 3 vai trò, lịch sử duyệt bất biến |
| Dữ liệu cũ | — | Nhập thẳng file Excel cũ, xuất lại Excel khi cần |

---

## 2. CÔNG NGHỆ (FULL-STACK PYTHON)

* **Backend:** FastAPI (Python 3.12), Pydantic v2, SQLAlchemy 2.0 (`<2.1`), JWT + RBAC, openpyxl (Excel).
* **Frontend:** Reflex (viết bằng Python, biên dịch ra React + Radix UI + Recharts).
* **Cơ sở dữ liệu:** PostgreSQL 16 (Docker) hoặc SQLite (tự dùng khi chưa bật PostgreSQL).
* **AI & dữ liệu:** các mô hình chuỗi thời gian tự cài đặt bằng Python thuần (Holt-Winters, hồi quy Ridge với đặc trưng Fourier, Ensemble), MCDM, Google Gemini Function Calling.
* **Hạ tầng:** Docker Compose (PostgreSQL, pgAdmin, Backend, Frontend), GitHub Actions chạy kiểm thử Backend và Frontend.

---

## 3. CẤU TRÚC THƯ MỤC

```text
DACN/
├── .github/workflows/              # CI Backend & Frontend
├── backend/                        # FASTAPI BACKEND
│   ├── app/
│   │   ├── api/v1/endpoints/       # Router: dashboard, ingredients, inventory, suppliers, proposals, dinh_muc_bom,
│   │   │                           #         ban_hang, du_bao_ai, bo_sung, cua_hang, auth, system, excel
│   │   ├── core/                   # Cấu hình, kết nối CSDL, JWT, đồng bộ PostgreSQL
│   │   ├── models/                 # 23 bảng SQLAlchemy (kho, BOM, bán hàng, dự báo, lịch sử dự báo, đề xuất, đơn mua...)
│   │   ├── schemas/                # Pydantic v2
│   │   ├── seed/                   # Sinh dữ liệu mẫu 12 tháng
│   │   └── services/               # Nghiệp vụ: BOM, dự báo AI, độ chính xác dự báo, ROP/MCDM/Agent,
│   │                               #            đề xuất & đơn mua, chatbox bán hàng, nhập/xuất Excel, tác vụ nền
│   ├── du_lieu/                    # Dữ liệu và báo cáo sinh ra từ các kịch bản tuần 5–12
│   ├── tests/                      # Pytest (workflow duyệt, Agent, đơn mua E2E, RBAC, AI, độ chính xác, Excel)
│   ├── chay_quy_trinh_bom.py       # Tuần 5: làm sạch dữ liệu POS & bóc tách BOM
│   ├── chay_huan_luyen_du_bao.py   # Tuần 6: huấn luyện & so sánh 5 mô hình dự báo
│   ├── chay_ke_hoach_bo_sung_tuan7.py  # Tuần 7: ROP, MCDM & AI Agent
│   ├── chay_kiem_dinh_ai_tuan8_12.py   # Tuần 8–12: kiểm định AI & dữ liệu
│   ├── chay_danh_gia_chatbox.py    # Đánh giá chatbox bán hàng
│   ├── test_api.py                 # Kiểm thử tích hợp toàn bộ API
│   └── requirements.txt
├── frontend/                       # REFLEX FRONTEND
│   ├── frontend/
│   │   ├── components/             # header, sidebar, ui, stat_card, rop, stockout, insights (độ chính xác + Excel)
│   │   ├── pages/                  # login, dashboard, inventory, forecast, suppliers, proposals, proposal_detail,
│   │   │                           # history, purchase_orders, ai_agent, sales, menu, settings
│   │   ├── state.py                # State chính, gọi API bằng httpx kèm JWT
│   │   ├── state_workflow.py       # Trợ lý AI & Đơn mua hàng
│   │   ├── state_setup.py          # Thực đơn, Bán hàng, Cài đặt
│   │   ├── state_insights.py       # Độ chính xác dự báo & Nhập/Xuất Excel
│   │   ├── permissions.py          # Phân quyền giao diện theo vai trò
│   │   └── frontend.py             # Khai báo app & route
│   ├── tests/                      # Pytest cho các hàm xử lý dữ liệu giao diện
│   └── rxconfig.py                 # Cổng 3000 (giao diện) và 8001 (Reflex backend)
├── docs/                           # Báo cáo tiến độ từng tuần
├── database_seed.sql               # SQL khởi tạo cho PostgreSQL
├── docker-compose.yml
└── README.md
```

---

## 4. CÀI ĐẶT & CHẠY

### Cách 1: Docker Compose (khuyên dùng)
```bash
docker compose up --build
```
* Giao diện: [http://localhost:3000](http://localhost:3000)
* Swagger API: [http://localhost:8000/docs](http://localhost:8000/docs)
* pgAdmin 4: [http://localhost:5050](http://localhost:5050) (`admin@coffee.vn` / `admin`)

### Cách 2: Chạy từng phần
**Bước 1 – Backend**
```bash
cd backend
pip install -r requirements.txt
copy .env.example .env        # Linux/macOS: cp .env.example .env, rồi sửa DATABASE_URL nếu cần
uvicorn app.main:app --reload --host 0.0.0.0 --port 8000
```
Lần chạy đầu Backend tự tạo bảng, nạp dữ liệu mẫu 12 tháng và huấn luyện mô hình dự báo. Chưa bật PostgreSQL thì tự dùng SQLite (`backend/coffee_inventory.db`).

**Bước 2 – Frontend** (cửa sổ terminal khác)
```bash
cd frontend
pip install -r requirements.txt
reflex run
```
Mở [http://localhost:3000](http://localhost:3000).

Biến môi trường thường dùng (`backend/.env`): `AUTH_ENABLED` (bật đăng nhập), `GEMINI_API_KEY` (để trống thì Agent chạy cục bộ), `SCHEDULER_ENABLED` và `DAILY_DATA_SIMULATION_ENABLED` (tự sinh số bán mỗi ngày để demo).

---

## 5. CÁC TRANG GIAO DIỆN

| Trang | Đường dẫn | Vai trò | Nội dung |
| :--- | :--- | :--- | :--- |
| Tổng quan | `/dashboard` | Quản lý, Quản trị | KPI, doanh thu hôm nay, quy trình mua hàng, **độ chính xác dự báo**, dự đoán hết hàng, **xuất báo cáo Excel** |
| Bán hàng | `/ban-hang` | Cả 3 | Chatbox lập phiếu bán, nhập nhanh, **nhập lịch sử bán từ Excel**, xuất Excel |
| Quản lý kho | `/inventory` | Cả 3 | Nguyên liệu, mức cần đặt, dự đoán hết hàng, lô hàng, giao dịch kho, **nhập/xuất Excel** |
| Thực đơn | `/menu` | Quản lý, Quản trị | Món và công thức BOM |
| Dự báo nhu cầu | `/forecast` | Quản lý, Quản trị | Dự báo 7 ngày, ngày hết hàng, **bảng độ chính xác từng nguyên liệu** |
| Nhà cung cấp | `/suppliers` | Cả 3 | Báo giá, so sánh MCDM |
| Trợ lý AI | `/ai-agent` | Quản lý, Quản trị | Chạy Agent, xem các bước gọi tool và nhật ký |
| Đề xuất mua hàng | `/proposals` | Quản lý, Quản trị | Danh sách, sửa số lượng, duyệt / từ chối |
| Đơn mua hàng | `/orders` | Cả 3 | Theo dõi đơn, nhận hàng nhập kho |
| Lịch sử duyệt | `/history` | Quản lý, Quản trị | Nhật ký duyệt bất biến |
| Cài đặt | `/settings` | Quản lý, Quản trị | Thông tin quán, tài khoản nhân viên, thiết lập lần đầu |

---

## 6. API CHÍNH

Đầy đủ tại Swagger `/docs`. Tóm tắt:

| Nhóm | Phương thức | Endpoint | Mô tả |
| :--- | :---: | :--- | :--- |
| **Tổng quan** | `GET` | `/api/v1/dashboard/overview` | Toàn bộ dữ liệu trang Tổng quan (`/stats`, `/alerts`, `/trends`, `/forecast-summary` lấy riêng từng phần) |
| **Nguyên liệu & kho** | `GET` / `POST` | `/api/v1/ingredients` | Danh sách kèm trạng thái ROP; thêm nguyên liệu |
| | `GET` / `PUT` / `DELETE` | `/api/v1/ingredients/{id}` | Chi tiết, sửa, xóa; `PATCH .../trang-thai` ngừng / dùng lại |
| | `GET` | `/api/v1/ingredients/goi-y-ton-kho` | Gợi ý tồn an toàn, tồn tối đa cho nguyên liệu mới |
| | `GET` / `POST` | `/api/v1/inventory/batches`, `/api/v1/inventory/transactions` | Lô hàng (hạn dùng) và giao dịch nhập / xuất / hao hụt / kiểm kê |
| **Nhà cung cấp** | `GET` / `POST` / `PUT` / `DELETE` | `/api/v1/suppliers`, `/api/v1/suppliers/quotations` | Nhà cung cấp và báo giá |
| | `GET` | `/api/v1/suppliers/compare/{id}` | Xếp hạng nhà cung cấp bằng MCDM |
| **Định mức BOM & bán hàng** | `GET` / `POST` | `/api/v1/dinh-muc-bom/thuc-don-bom` | Thực đơn kèm công thức BOM |
| | `POST` | `/api/v1/dinh-muc-bom/hoa-don-pos` | Ghi hóa đơn bán, trừ kho FEFO (`409` nếu trùng mã phiếu) |
| | `GET` | `/api/v1/dinh-muc-bom/lich-su-pos` | Lịch sử bán hàng |
| | `POST` | `/api/v1/ban-hang/chat` | Chatbox lập phiếu bán (xem trước, chưa trừ kho) |
| **Dự báo AI** | `POST` | `/api/v1/du-bao-ai/huan-luyen` | Huấn luyện & so sánh 5 mô hình, cập nhật dự báo 7 ngày |
| | `GET` | `/api/v1/du-bao-ai/tong-quan`, `/so-sanh-mo-hinh`, `/du-bao-7-ngay`, `/nguyen-lieu/{id}` | Báo cáo huấn luyện, bảng so sánh MAE/RMSE/MAPE, dự báo và chẩn đoán từng nguyên liệu |
| | `GET` | **`/api/v1/du-bao-ai/do-chinh-xac`** | **Độ chính xác dự báo so với số bán thực tế** (`so_ngay`, `ma_nguyen_lieu`, `nguon`) |
| | `GET` / `PUT` | `/api/v1/du-bao-ai/so-ly-uoc-luong` | Số ly ước lượng cho quán mới (< 42 ngày dữ liệu) |
| **Kế hoạch bổ sung & Agent** | `GET` | `/api/v1/bo-sung/ke-hoach`, `/api/v1/bo-sung/du-bao-het-hang` | ROP, tồn an toàn, số lượng cần đặt, NCC tối ưu, ngày hết hàng |
| | `POST` | `/api/v1/bo-sung/tao-de-xuat` | Lập phiếu `CHO_DUYET` cho 1 nguyên liệu |
| | `POST` / `GET` | `/api/v1/bo-sung/ai-agent/chay`, `/kien-truc`, `/nhat-ky` | Chạy AI Agent, kiến trúc, nhật ký suy luận |
| **Đề xuất & đơn mua** | `GET` / `POST` | `/api/v1/proposals` | Danh sách / tạo phiếu thủ công; `POST /generate-ai` để AI lập phiếu |
| | `PUT` | `/api/v1/proposals/{id}/details` | Sửa số lượng, tự tính lại tổng tiền |
| | `POST` | `/api/v1/proposals/{id}/action` | Duyệt / Từ chối (bắt buộc lý do) / Điều chỉnh |
| | `GET` | `/api/v1/proposals/history` | Lịch sử duyệt bất biến |
| | `GET` / `PATCH` | `/api/v1/proposals/orders`, `/api/v1/proposals/orders/{id}` | Đơn mua hàng và cập nhật trạng thái |
| | `POST` | `/api/v1/proposals/orders/{id}/receive` | Nhận hàng, tạo lô `DMH-xxxx-NLy`, cộng tồn kho |
| **Nhập / Xuất Excel** | `GET` | **`/api/v1/excel/xuat/{loai}`** | Xuất .xlsx: `ton-kho`, `lo-hang`, `ke-hoach-bo-sung`, `don-mua-hang`, `ban-hang`, `do-chinh-xac`, `tong-hop` |
| | `GET` | **`/api/v1/excel/mau/{loai}`** | File mẫu để nhập: `nguyen-lieu`, `ban-hang` |
| | `POST` | **`/api/v1/excel/nhap/{loai}?xem_truoc=true`** | Nhập .xlsx / .csv; `xem_truoc=false` để ghi. Còn dòng lỗi thì không ghi dòng nào |
| **Thông tin quán** | `GET` / `PUT` | `/api/v1/cua-hang` | Tên quán, chi nhánh, địa chỉ; `/trang-thai-thiet-lap` tiến độ thiết lập |
| **Tài khoản** | `POST` | `/api/v1/auth/login` | Đăng nhập, nhận JWT; `GET /me`, `POST /change-password` |
| | `GET` / `POST` / `PATCH` | `/api/v1/auth/users` | Quản lý tài khoản (chỉ `ADMIN`) |
| **Hệ thống** | `GET` | `/health`, `/api/v1/system/status` | Sức khỏe CSDL, RBAC, Agent, tác vụ nền |
| | `POST` | `/api/v1/system/run-maintenance`, `/sinh-du-lieu-ngay` | Quét ROP, làm mới dự báo; sinh số bán mô phỏng 1 ngày |
| | `GET` | `/api/v1/system/thuat-ngu` | Từ điển thuật ngữ dễ hiểu (ROP, tồn an toàn, MAPE...) |

### Đo độ chính xác dự báo hoạt động thế nào?
* Mỗi lần lập dự báo, hệ thống lưu lại vào bảng `lich_su_du_bao` (bảng `du_bao_nhu_cau` chỉ giữ 7 ngày tới nên bị thay mới mỗi lần).
* Sau khi có số bán thật, hệ thống ghép "hôm trước dự báo bao nhiêu" với "thực tế dùng bao nhiêu" và tính **MAPE**. Đồng thời tính sai số của cách **lấy trung bình 7 ngày gần nhất** (cách người dùng hay làm trên Excel) để so sánh.
* Khi chưa lưu đủ 7 ngày dự báo (hệ thống mới chạy), hệ thống **kiểm định lùi**: dùng đúng mô hình và tham số đã chọn, đứng ở từng mốc trong quá khứ dự báo 7 ngày kế tiếp, chỉ dùng dữ liệu trước mốc đó. Giao diện ghi rõ đang dùng nguồn nào.
* Xếp loại theo Lewis (1982): dưới 10% Rất tốt, 10–20% Tốt, 20–50% Chấp nhận được, trên 50% Chưa đạt.

---

## 7. TÀI KHOẢN DÙNG THỬ

| Email | Mật khẩu | Vai trò | Quyền chính |
| :--- | :---: | :--- | :--- |
| `quanly@coffee.vn` | `admin123` | **Quản lý cửa hàng (QUAN_LY)** | Xem mọi trang, chạy AI Agent, duyệt / từ chối đề xuất, nhập Excel |
| `kho@coffee.vn` | `admin123` | **Nhân viên kho (NHAN_VIEN_KHO)** | Kho, nhà cung cấp, bán hàng, nhận hàng, nhập Excel nguyên liệu |
| `admin@coffee.vn` | `admin123` | **Quản trị hệ thống (ADMIN)** | Quản lý tài khoản, thực đơn BOM, cấu hình |

---

## 8. KIỂM THỬ

```bash
# Backend: workflow duyệt, AI Agent, đơn mua E2E, RBAC, AI & dữ liệu, độ chính xác dự báo, nhập/xuất Excel
cd backend && python -m pytest -q tests

# Kiểm thử tích hợp toàn bộ API
python backend/test_api.py

# Kịch bản kiểm định AI & dữ liệu (xuất báo cáo vào backend/du_lieu/)
python backend/chay_kiem_dinh_ai_tuan8_12.py

# Frontend: các hàm xử lý dữ liệu giao diện
cd frontend && python -m pytest -q tests
```

Lưu ý: chạy test Backend sẽ ghi lại các file báo cáo trong `backend/du_lieu/`. Nếu không muốn commit các file đó, chạy `git checkout -- backend/du_lieu` sau khi test.
