# Backend Tuần 8 – 12 (FastAPI · SQLAlchemy · RBAC · End-to-End)

Phần hoàn thiện Backend cho các tuần cuối (Tuần 8 đến Tuần 12) theo lộ trình 12 tuần của đề tài **AI Procurement Agent & Quản lý Tồn kho Quán Cà Phê**, đồng bộ 100% với Frontend Reflex (`docs/tuan8_12_frontend.md`).

---

## Tuần 8 · Workflow Phê duyệt Đề xuất Hoàn chỉnh (Human-in-the-loop)

File chính: `backend/app/api/v1/endpoints/proposals.py`, `backend/app/services/proposal_service.py`, `backend/app/schemas/proposal.py`.

- **`PUT /api/v1/proposals/{id}/details`** *(chỉ `QUAN_LY`)*:
  - Nhận body `{"details": [{"ma_chi_tiet": 12, "so_luong_de_xuat": 3}]}`.
  - Kiểm tra phiếu chưa chốt (`CHO_DUYET` hoặc `DA_SUA`), dòng chi tiết thuộc đúng phiếu, số lượng `>= 0` và tổng tiền sau chỉnh sửa `> 0`.
  - Lưu số lượng mới và tự động tính lại `tong_tien_du_kien`. Khi Quản lý duyệt (`APPROVE`), các đơn mua hàng (`DON_MUA_HANG`) sinh ra khớp 100% với số lượng đã chỉnh sửa.
- **Chốt vòng đời phiếu & Ràng buộc bất biến trong `POST /api/v1/proposals/{id}/action`** *(chỉ `QUAN_LY`)*:
  - Chặn `400` mọi thao tác (`APPROVE`, `REJECT`, `MODIFY`) hoặc sửa số lượng trên phiếu đã chốt (`DA_DUYET` hoặc `TU_CHOI`).
  - Bắt buộc ghi rõ lý do (`y_kien`) khi từ chối (`REJECT`) — tuân thủ Ràng buộc số 3 của đặc tả.
  - Hỗ trợ đầy đủ vòng đời `CHO_DUYET → DA_SUA → DA_DUYET / TU_CHOI`.
  - Lịch sử phê duyệt (`LICH_SU_DUYET`) bất biến (append-only, không có API sửa/xóa).
- **`GET /api/v1/proposals/history`**: Truy xuất trực tiếp Nhật ký phê duyệt bất biến (hỗ trợ lọc `proposal_id`, `hanh_dong`, `limit`).
- **`POST /api/v1/proposals`**: Tạo phiếu đề xuất thủ công ở trạng thái `CHO_DUYET`, tổng tiền do Backend tự tính từ đơn giá & số lượng.

---

## Tuần 9 · AI Procurement Agent (LLM + Function Calling Guardrails)

File chính: `backend/app/api/v1/endpoints/bo_sung.py`, `backend/app/services/dich_vu_ke_hoach_bo_sung.py`, `backend/app/schemas/bo_sung.py`.

- **Phân quyền chạy AI Agent**: `POST /api/v1/bo-sung/ai-agent/chay` và `POST /api/v1/proposals/generate-ai` áp dụng `require_roles("QUAN_LY")` (khớp `CAN_RUN_AGENT` ở Frontend; `ADMIN` và `NHAN_VIEN_KHO` bị chặn `403`).
- **Phạm vi đơn nguyên liệu (`ma_nguyen_lieu`)**: Khi chọn phân tích 1 nguyên liệu cụ thể (kể cả khi đang trên ROP), Agent chỉ phân tích đúng nguyên liệu đó thay vì rơi về 2 nguyên liệu khác.
- **`GET /api/v1/bo-sung/ai-agent/nhat-ky/{ma_nhat_ky}`**: Xem chi tiết một phiên chạy Agent kèm danh sách các bước gọi Tool đã giải mã (`danh_sach_tool_da_goi`).
- **Ràng buộc an toàn tuyệt đối**: Chỉ có 4 tool an toàn (`lay_danh_sach_canh_bao_ton_kho`, `lay_du_bao_nhu_cau`, `lay_bao_gia_nha_cung_cap`, `tao_phieu_de_xuat_mua`), tuyệt đối không có tool đặt hàng hay thanh toán; mọi phiếu tạo ra luôn ở trạng thái `CHO_DUYET`.

---

## Tuần 10 · Tích hợp End-to-End (Đơn mua hàng → Nhận hàng → Nhập kho → Dashboard)

File chính: `backend/app/api/v1/endpoints/proposals.py`, `backend/app/services/proposal_service.py`, `backend/app/services/dashboard_service.py`, `backend/app/seed/seed_data.py`.

- **`PATCH /api/v1/proposals/orders/{order_id}`** *(`QUAN_LY`, `NHAN_VIEN_KHO`)*:
  - Nhận body `{"trang_thai": "HOAN_THANH"}` (hợp lệ: `DA_GUI_NCC`, `DANG_GIAO`, `HOAN_THANH`, `HUY`).
  - Chặn quay ngược trạng thái từ đơn đã kết thúc (`HOAN_THANH` / `HUY`).
- **`GET /api/v1/proposals/orders/{order_id}`**: Chi tiết đơn mua hàng kèm danh sách dòng hàng từ phiếu gốc (cùng NCC) và số lô đã nhập kho (`DMH-xxxx-*`).
- **`POST /api/v1/proposals/orders/{order_id}/receive`** *(`QUAN_LY`, `NHAN_VIEN_KHO`)*:
  - Nhận hàng & nhập kho nguyên tử trong **1 giao dịch CSDL duy nhất**: tạo lô hàng `DMH-xxxx-NLy`, cộng tồn kho hiện tại, ghi giao dịch `NHAP`, cập nhật trạng thái đơn sang `HOAN_THANH` và chặn nhận trùng.
- **Lọc trạng thái đơn (`GET /api/v1/proposals/orders?trang_thai=...`)**: Hỗ trợ lọc cả `QUA_HAN` (đơn chưa nhận quá ngày giao dự kiến).
- **Dữ liệu mẫu & Dashboard Pipeline**: Tự động seed `DON_MUA_HANG` cho Phiếu #2 đã duyệt; bổ sung `don_cho_giao`, `don_qua_han`, `don_hoan_thanh` trong `GET /api/v1/dashboard/stats`.

---

## Tuần 11 · Bảo mật RBAC, Validation & Vận hành Hệ thống

File chính: `backend/app/api/deps.py`, `backend/app/services/auth_service.py`, `backend/app/api/v1/endpoints/auth.py`, `backend/app/services/inventory_service.py`, `backend/app/services/scheduler_service.py`, `backend/app/api/v1/endpoints/system.py`, `backend/app/main.py`.

- **Cải thiện xác thực JWT & Tài khoản**:
  - `get_current_user` luôn giải mã đúng người dùng khi có gửi Bearer token (ngay cả khi `AUTH_ENABLED=false`), tránh trả nhầm tài khoản mặc định.
  - Chặn đăng nhập đối với tài khoản đã bị khóa (`trang_thai=False`).
  - Bổ sung API quản lý tài khoản cho `ADMIN`: `GET /api/v1/auth/users` và `POST /api/v1/auth/users`.
- **Kiểm tra đầu vào & Phân quyền Kho**:
  - Áp dụng RBAC `QUAN_LY`, `NHAN_VIEN_KHO`, `ADMIN` cho `POST /inventory/batches` và `POST /inventory/transactions`.
  - Siết validation Pydantic & Service: chặn số lượng âm/0, đơn giá âm, sai loại giao dịch kho (`NHAP`, `XUAT_BAN`, `HAO_HUT`, `KIEM_KE`).
- **Tác vụ nền định kỳ & Kiểm tra Sức khỏe Hệ thống**:
  - `BackgroundSchedulerService` (bật bằng `SCHEDULER_ENABLED=true`): quét ROP định kỳ, dọn phiếu rỗng và ghi nhận thống kê cảnh báo.
  - Nâng cấp `GET /health` kiểm tra kết nối CSDL thật (`SELECT 1`).
  - Thêm `GET /api/v1/system/status` và `POST /api/v1/system/run-maintenance` (`QUAN_LY`, `ADMIN`).

---

## Tuần 12 · Kiểm thử Tự động (Pytest + Integration) & Backend CI

- **Bộ kiểm thử HTTP Pytest (`backend/tests/`) — 14 test cases cô lập CSDL**:
  - `tests/test_week8_proposals_workflow.py`: chỉnh sửa số lượng, tính lại tổng tiền, vòng đời `DA_SUA → DA_DUYET`, chặn duyệt lại phiếu đã chốt, bắt buộc lý do từ chối, audit log bất biến, RBAC.
  - `tests/test_week9_ai_agent.py`: xác minh 4 tools an toàn (không có tool đặt hàng/thanh toán), chạy Agent tạo phiếu `CHO_DUYET`, chế độ chỉ phân tích, phạm vi đơn nguyên liệu, nhật ký chi tiết, RBAC.
  - `tests/test_week10_orders_e2e.py`: kiểm thử toàn bộ luồng End-to-End (ROP → AI Agent → Sửa/Duyệt → Sinh đơn mua → Nhận hàng 2 bước & Nhận hàng nguyên tử → Tồn kho & Dashboard cập nhật).
  - `tests/test_week11_security_validation.py`: kiểm thử `/health`, `/system/status`, `/system/run-maintenance`, khóa tài khoản, quản lý user `ADMIN`, validation đầu vào và trừ lô FEFO.
- **Cập nhật `backend/test_api.py`**: mở rộng kiểm thử tự động bao phủ toàn bộ Tuần 1 – Tuần 12.
- **GitHub Actions Backend CI (`.github/workflows/backend-ci.yml`)**: tự động chạy kiểm tra cú pháp, `pytest -v tests` và `python test_api.py` trên mỗi push/PR vào `main` và `develop`.

---

## Đợt Bổ sung Hoàn thiện API & Vận hành Quán mới (Đồng bộ Frontend `docs/bo_sung_frontend_hao.md`)

File chính: `backend/app/models/store.py`, `backend/app/api/v1/endpoints/cua_hang.py`, `backend/app/api/v1/endpoints/ban_hang.py`, `backend/app/api/v1/endpoints/dinh_muc_bom.py`, `backend/app/api/v1/endpoints/du_bao_ai.py`, `backend/app/api/v1/endpoints/auth.py`, `backend/app/services/cua_hang_service.py`, `backend/app/services/dich_vu_ban_hang_chat.py`.

1. **`POST /api/v1/ban-hang/chat`** *(`QUAN_LY`, `NHAN_VIEN_KHO`, `ADMIN`)*:
   - Phân tích câu bán hàng tự nhiên tiếng Việt (hỗ trợ Gemini Cloud khi có `GEMINI_API_KEY` + bộ phân tích tiếng Việt nội bộ offline).
   - Duy trì ngữ cảnh nhiều lượt qua `interaction_id` (làm rõ món mơ hồ, bổ sung số ly, thêm món, hủy phiếu).
   - Trả về `phieu_xem_truoc` kèm bóc tách định mức BOM (`da_cap_nhat_kho=false`) — **tuyệt đối không tự trừ kho**.
2. **`PATCH /api/v1/dinh-muc-bom/thuc-don-bom/{ma_mon}/trang-thai`** *(`QUAN_LY`, `ADMIN`)*:
   - Ngừng bán (`trang_thai=false`) hoặc mở bán lại món trong thực đơn mà vẫn giữ nguyên công thức & lịch sử bán.
   - Khắc phục lỗi mất món tự thêm khi gọi `POST /dinh-muc-bom/thuc-don-bom`; chuẩn hóa idempotency cho `POST /dinh-muc-bom/hoa-don-pos` trả **`409 Conflict`** nếu trùng `ma_hoa_don_pos`.
3. **`GET /api/v1/cua-hang` & `PUT /api/v1/cua-hang`** *(`PUT`: `QUAN_LY`, `ADMIN`)*:
   - Lưu thông tin quán vào bảng `thong_tin_cua_hang` (hỗ trợ cả `ten_cua_hang` và bí danh `ten_quan`, `chi_nhanh`, `dia_chi`, `so_dien_thoai`, `gio_mo_cua`).
4. **`GET /api/v1/cua-hang/trang-thai-thiet-lap`**:
   - Trả về tiến độ 4 bước thiết lập (`co_thong_tin_quan`, `co_nguyen_lieu`, `co_thuc_don`, `co_nha_cung_cap_bao_gia`, `so_buoc_hoan_thanh`).
5. **`GET /api/v1/du-bao-ai/so-ly-uoc-luong` & `PUT /api/v1/du-bao-ai/so-ly-uoc-luong`** *(`PUT`: `QUAN_LY`, `ADMIN`)*:
   - Lưu số ly bán ước lượng mỗi ngày vào bảng `uoc_luong_ban_hang`, tự động quy đổi qua BOM để tính dự báo 7 ngày cho nguyên liệu mới chưa đủ 42 ngày dữ liệu.
   - Bổ sung `che_do_du_bao` (`ML` | `UOC_LUONG` | `KET_HOP`), `so_ngay_du_lieu`, `so_ngay_can` (`42`) vào kết quả dự báo (`/dashboard/forecast-summary` và `/du-bao-ai/du-bao-7-ngay`).
6. **`PATCH /api/v1/auth/users/{user_id}`** *(`ADMIN`)*:
   - Đổi vai trò (`vai_tro`), khóa/mở khóa tài khoản (`trang_thai`), cập nhật tên hoặc cấp lại mật khẩu; chặn tự khóa chính mình và chặn gỡ quyền `ADMIN` cuối cùng.
7. **Siết chặt Validation & RBAC CRUD**:
   - Kiểm tra khóa ngoại & giá trị dương cho `POST /suppliers/quotations`, `POST/PUT /suppliers`, bổ sung `DELETE /suppliers/{id}`, kiểm tra giá trị không âm & phân quyền cho `POST/PUT/DELETE /ingredients` và `POST /bo-sung/tao-de-xuat`.
   - Bộ kiểm thử bổ sung `backend/tests/test_bo_sung_backend_api.py` bao phủ toàn bộ các API và ràng buộc trên.
