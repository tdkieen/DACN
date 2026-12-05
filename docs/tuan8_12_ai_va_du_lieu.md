# AI & Dữ Liệu Tuần 8 – 12 (Hybrid AI Agent · MCDM · Tự Làm Mới ML · Kiểm Định)

**Người thực hiện:** Ngô Kế Nhật Trường – MSSV: `2380602390` *(Phụ trách Dữ liệu & Trí tuệ nhân tạo – AI & Data Engineer)*  
**Đề tài:** Hệ thống Quản lý tồn kho và Đề xuất mua hàng thông minh cho Quán cà phê (**AI Procurement Agent**)  
**Giảng viên hướng dẫn:** ThS. Trịnh Công Nhựt  

Tài liệu tổng hợp phần hoàn thiện **AI & Dữ liệu** cho các tuần cuối (**Tuần 8 đến Tuần 12**) theo đúng lộ trình 12 tuần, đồng bộ 100% với phần Backend ([`docs/tuan8_12_backend.md`](file:///c:/Users/truon/OneDrive/Máy tính/DACN/docs/tuan8_12_backend.md)) và Frontend ([`docs/tuan8_12_frontend.md`](file:///c:/Users/truon/OneDrive/Máy tính/DACN/docs/tuan8_12_frontend.md)).

---

## Tuần 8 · Chuẩn hóa Guardrails Đầu ra AI cho Quy trình Phê duyệt (Human-in-the-loop)

File chính: [`backend/app/services/dich_vu_ke_hoach_bo_sung.py`](file:///c:/Users/truon/OneDrive/Máy tính/DACN/backend/app/services/dich_vu_ke_hoach_bo_sung.py).

- **Chống ảo giác số học & bảo toàn tính toàn vẹn trong Tool 4 (`tool_tao_phieu_de_xuat_mua`):**
  - Mọi đơn giá (`don_gia_du_kien`) và tổng tiền dự kiến (`tong_tien_du_kien`) luôn được truy xuất từ báo giá thực tế trong CSDL (`cc_nguyen_lieu`) và do code Python tính toán — bỏ qua hoàn toàn mọi giá trị giá ảo do LLM sinh ra.
  - Tự động **lọc trùng `ma_nguyen_lieu`** trong cùng một phiếu đề xuất, chặn số lượng âm / `NaN` / vô cực và `rollback` ngay nếu không có dòng hợp lệ nào (tuyệt đối không sinh phiếu rỗng `0đ`).
  - Khóa cứng trạng thái khởi tạo là `CHO_DUYET`, tương thích 100% với quy trình chỉnh sửa số lượng (`PUT /api/v1/proposals/{id}/details`) và phê duyệt tách đơn mua hàng theo từng nhà cung cấp của Tuần 8.
- **Nhận diện đơn đang xử lý (`_kiem_tra_don_dang_cho_va_phieu_cho_duyet`):**
  - Tool 1 (`lay_danh_sach_canh_bao_ton_kho`) tự động đối chiếu các phiếu `CHO_DUYET`/`DA_SUA` và đơn mua hàng `DA_GUI_NCC`/`DANG_GIAO`, đính kèm cảnh báo `canh_bao_trung_don` vào lập luận từng mặt hàng để quản lý tránh phê duyệt đặt trùng.

---

## Tuần 9 · Hoàn thiện AI Procurement Agent (Gemini Function Calling & 4 Presets Frontend)

File chính: [`backend/app/services/dich_vu_ke_hoach_bo_sung.py`](file:///c:/Users/truon/OneDrive/Máy tính/DACN/backend/app/services/dich_vu_ke_hoach_bo_sung.py), [`backend/app/services/supplier_service.py`](file:///c:/Users/truon/OneDrive/Máy tính/DACN/backend/app/services/supplier_service.py), [`backend/app/core/config.py`](file:///c:/Users/truon/OneDrive/Máy tính/DACN/backend/app/core/config.py).

- **Đồng bộ 4 chế độ yêu cầu mẫu (Presets) từ trang Trợ lý AI (`/ai-agent`):**
  - Bổ sung bộ nhận diện chiến lược MCDM từ ngôn ngữ tự nhiên (`_phat_hien_chien_luoc_mcdm`):
    - **Cân bằng (`CAN_BANG`):** `40% Giá · 30% Giao hàng · 15% Chất lượng · 15% Uy tín`
    - **Ưu tiên giao nhanh (`UU_TIEN_GIAO_NHANH`):** `20% Giá · 55% Giao hàng · 15% Chất lượng · 10% Uy tín` *(khớp preset "Ưu tiên giao nhanh vì cuối tuần bán chạy")*
    - **Ưu tiên tối ưu giá (`UU_TIEN_GIA`):** `60% Giá · 15% Giao hàng · 15% Chất lượng · 10% Uy tín`
- **Khắc phục lỗi lập luận khi nguyên liệu đang trên ngưỡng ROP:**
  - Khi người dùng chạy phân tích riêng cho nguyên liệu đang an toàn (ví dụ NL `#4` có `Tồn > ROP`), Agent diễn giải trung thực `Tồn > ROP (đang trên ngưỡng an toàn)` thay vì in nhầm `≤ ROP`.
- **Nâng cấp vòng lặp Gemini Cloud Function Calling & cơ chế Fallback:**
  - Truyền xuyên suốt bộ lọc `ma_nguyen_lieu_loc` và chiến lược `che_do_mcdm` vào `_thuc_thi_mot_tool` cho cả chế độ **Gemini Cloud** lẫn **Local Orchestrator**.
  - Nâng số lượt vòng lặp Function Calling của `google-genai` SDK từ `3` lên `6` lượt (đủ cho chuỗi `Tool 1 → Tool 2 → Tool 3 → Tool 4 → Tổng hợp`) và tự động chuyển mượt sang `HYBRID_MULTI_MODEL_ORCHESTRATOR` khi mất mạng / lỗi API / chưa cấu hình `GEMINI_API_KEY`.
  - Sửa lỗi nạp `.env` trong [`config.py`](file:///c:/Users/truon/OneDrive/Máy tính/DACN/backend/app/core/config.py) để tôn trọng biến môi trường `GEMINI_API_KEY=""` khi chạy kiểm thử cô lập / chế độ offline.

---

## Tuần 10 · Kiểm định Vòng Khép Kín End-to-End Dữ liệu Kho – AI Agent

Kiểm định trực tiếp chu trình vận hành khép kín trên CSDL thực tế trong [`backend/chay_kiem_dinh_ai_tuan8_12.py`](file:///c:/Users/truon/OneDrive/Máy tính/DACN/backend/chay_kiem_dinh_ai_tuan8_12.py):

1. **Quét ROP & chạy AI Agent:** Phát hiện **6/15 nguyên liệu** dưới ngưỡng ROP, Agent thực thi **14 bước gọi Tool** (`0.136 giây`) và tạo Phiếu đề xuất `#3` ở trạng thái `CHO_DUYET` với tổng giá trị **22,416,360 ₫**.
2. **Phê duyệt & cảnh báo hàng đang giao:** Sau khi Quản lý phê duyệt (`APPROVE`), hệ thống sinh **3 Đơn mua hàng (`DON_MUA_HANG`)** theo từng NCC. Khi quét lại Tool 1 trước lúc nhận kho, Agent tự động phát hiện lượng hàng đang về (`Lưu ý đơn đang xử lý: đang có 40 kg chờ duyệt; đang giao 38,35 kg (DMH-0002)`).
3. **Nhận hàng nguyên tử & tự gỡ cảnh báo ROP:** Sau khi Nhân viên kho nhận đủ 3 đơn hàng (`receive_purchase_order`), tồn kho tăng vượt ngưỡng ROP và số nguyên liệu cần đặt hàng giảm từ **6 xuống 0** ngay lập tức.

---

## Tuần 11 · Tự Làm Mới Độ Tươi Dự Báo ML & Phân Tích Độ Nhạy MCDM

File chính: [`backend/app/services/dich_vu_du_bao_ai.py`](file:///c:/Users/truon/OneDrive/Máy tính/DACN/backend/app/services/dich_vu_du_bao_ai.py), [`backend/app/services/scheduler_service.py`](file:///c:/Users/truon/OneDrive/Máy tính/DACN/backend/app/services/scheduler_service.py), [`backend/app/services/supplier_service.py`](file:///c:/Users/truon/OneDrive/Máy tính/DACN/backend/app/services/supplier_service.py).

- **Cơ chế tự kiểm tra & làm mới độ tươi dự báo ML (`kiem_tra_va_lam_moi_du_bao_ai`):**
  - Tích hợp trực tiếp vào `BackgroundSchedulerService.run_maintenance_once(db)` (`POST /api/v1/system/run-maintenance` và lịch chạy nền).
  - Khi tất cả 15 nguyên liệu còn đủ 7 ngày dự báo tương lai, tác vụ chỉ mất ~1ms để xác nhận; khi phát hiện dự báo bị quá hạn (mô phỏng dời lùi 30 ngày: `0/15 NL tươi`), Scheduler tự động huấn luyện lại 5 mô hình ML và khôi phục **15/15 nguyên liệu tươi** (`da_lam_moi=True`), đảm bảo Dashboard & công thức ROP **không bao giờ** rơi về `"Ước tính tạm"`.
- **Phân tích độ nhạy trọng số MCDM (`phan_tich_do_nhay_mcdm`):**
  - Đánh giá toàn bộ **15/15 nguyên liệu** (trong đó 4 mặt hàng trọng điểm có $\ge 2$ nhà cung cấp cạnh tranh) trên 3 bộ trọng số (`CAN_BANG`, `UU_TIEN_GIA`, `UU_TIEN_GIAO_NHANH`), xuất kết quả tại [`phan_tich_do_nhay_mcdm_tuan11.csv`](file:///c:/Users/truon/OneDrive/Máy tính/DACN/backend/du_lieu/kiem_dinh_ai_tuan8_12/phan_tich_do_nhay_mcdm_tuan11.csv):

| Nguyên liệu cạnh tranh ($\ge 2$ NCC) | Cân bằng (40/30/15/15) | Ưu tiên Giá (60/15/15/10) | Ưu tiên Giao nhanh (20/55/15/10) | Độ ổn định nghiệm |
| :--- | :---: | :---: | :---: | :---: |
| Hạt cà phê Robusta Buôn Ma Thuột | Vinbar (`95.32`) | Vinbar (`94.43`) | Vinbar (`97.01`) | Ổn định |
| Hạt cà phê Arabica Cầu Đất | Vinbar (`95.04`) | Vinbar (`94.01`) | Vinbar (`96.87`) | Ổn định |
| Sữa tươi tiệt trùng Barista 1L | Horeca Sài Gòn (`98.50`) | Horeca Sài Gòn (`98.80`) | Horeca Sài Gòn (`98.80`) | Ổn định |
| Bột Cacao Nguyên Chất Đắk Lắk | Vinbar (`94.47`) | Vinbar (`93.16`) | Vinbar (`96.59`) | Ổn định |

> **Nhận xét:** `0/15` nguyên liệu bị đảo ngược nhà cung cấp tối ưu giữa 3 kịch bản trọng số, chứng minh lựa chọn nhà cung cấp của thuật toán MCDM đạt độ vững (robustness) cao và đồng thời phản ánh rõ mức chênh điểm khi chuyển sang chế độ ưu tiên tốc độ giao hàng cuối tuần (điểm Vinbar tăng từ `95.32` lên `97.01` nhờ lợi thế giao hàng 1 ngày).

---

## Tuần 12 · Kiểm Định Tổng Hợp Hiệu Năng AI & Bộ Kiểm Thử Tự Động

### 1. Kết quả đối sánh 5 mô hình dự báo (Holdout Test 45 ngày, Rolling-Origin 7 ngày)
Trích xuất từ lần kiểm định chuẩn hóa tại [`bao_cao_kiem_dinh_ai_tuan8_12.json`](file:///c:/Users/truon/OneDrive/Máy tính/DACN/backend/du_lieu/kiem_dinh_ai_tuan8_12/bao_cao_kiem_dinh_ai_tuan8_12.json) *(thời gian huấn luyện toàn bộ 15 nguyên liệu: **3.408 giây**)*:

| Hạng | Tên mô hình | Nhóm | Test MAPE (%) | 95% Bootstrap CI | Test MAE | Test RMSE | Test $R^2$ | MAPE Ngày thường | MAPE Cuối tuần | Giảm sai số vs Baseline | Số NL thắng |
| :-: | :--- | :-: | :-: | :-: | :-: | :-: | :-: | :-: | :-: | :-: | :-: |
| **1** | **`Ensemble_HW_Ridge`** | **ML** | **5.94%** | **[5.34%, 6.53%]** | **3.6092** | **5.0908** | **0.8478** | **5.98%** | **5.87%** | **-60.51%** | **10 / 15** |
| **2** | `Fourier_Ridge_ML` | ML | 6.02% | [5.55%, 6.59%] | 3.8697 | 5.1803 | 0.8503 | 6.00% | 6.07% | -60.00% | 0 / 15 |
| **3** | `HoltWinters_Seasonal` | ML | 6.15% | [5.50%, 6.81%] | 3.7145 | 5.1942 | 0.8354 | 6.23% | 5.95% | -59.13% | 5 / 15 |
| **4** | `Seasonal_Naive_7D` | Baseline | 7.43% | [6.60%, 8.26%] | 4.3900 | 6.0501 | 0.7591 | 7.50% | 7.27% | -50.60% | 0 / 15 |
| **5** | `Baseline_MA7` | Baseline | 15.05% | [14.66%, 15.46%] | 12.7174 | 15.7827 | 0.0415 | 11.83% | 22.97% | 0.00% | 0 / 15 |

* **Tổng hợp toàn hệ thống (tự chọn mô hình tốt nhất theo Validation từng nguyên liệu):** Test MAPE trung bình giảm từ **15.05%** (`Baseline_MA7`) xuống **5.99%** (**giảm 60.20% sai số**), MAE giảm từ **12.7174** xuống **3.6113**; sai số cuối tuần giảm mạnh từ **22.97%** xuống **5.87%**.

### 2. Bộ kiểm thử tự động AI & Dữ liệu ([`backend/tests/test_week8_12_ai_data.py`](file:///c:/Users/truon/OneDrive/Máy tính/DACN/backend/tests/test_week8_12_ai_data.py))
Bổ sung **6 bộ test tự động chuyên sâu** nâng tổng số test Backend Pytest lên **20 test cases** (cộng thêm `backend/test_api.py` và 11 test Frontend):
1. `test_week8_ai_proposal_guardrails_dedup_and_no_empty_commit`: kiểm định chống phiếu rỗng `0đ`, lọc trùng dòng, chống ảo giác đơn giá và tương thích sửa số lượng Tuần 8.
2. `test_week9_agent_presets_truthful_rop_wording_and_priority_mode`: kiểm định chiến lược `UU_TIEN_GIAO_NHANH`, lập luận trung thực `> ROP` khi kho an toàn, và chặn tool ngoài danh sách 4 tools an toàn.
3. `test_week9_mocked_gemini_cloud_multiturn_and_fallback`: mô phỏng vòng lặp **4 lượt Function Calling** qua Gemini Interactions API, lọc phạm vi 1 nguyên liệu trên Cloud và kiểm định fallback mượt khi mất mạng.
4. `test_week10_post_receive_rop_clears_and_pending_order_awareness`: kiểm định cảnh báo hàng đang giao (`so_luong_dang_giao_ncc`) trước nhận hàng và tự động gỡ cảnh báo ROP sau khi nhận hàng nhập kho.
5. `test_week11_forecast_freshness_auto_refresh_and_mcdm_sensitivity`: kiểm định Scheduler tự huấn luyện lại dự báo ML khi quá hạn (Dashboard 0 `"Ước tính tạm"`) và độ nhạy trọng số MCDM.
6. `test_week12_ml_forecast_quality_gate_all_15_ingredients`: kiểm định cổng chất lượng ML 5 mô hình × 15 nguyên liệu và ràng buộc khoảng tin cậy 95% (`0 <= can_duoi_95 <= du_bao <= can_tren_95`).

### 3. Lệnh chạy kiểm định & tái lập thực nghiệm
```bash
# 1. Chạy kịch bản kiểm định & xuất số liệu thực nghiệm AI Tuần 8 - 12 (JSON + CSV)
python backend/chay_kiem_dinh_ai_tuan8_12.py

# 2. Chạy toàn bộ 20 bài kiểm thử Pytest Backend (bao gồm 6 bài AI & Dữ liệu Tuần 8 - 12)
cd backend && python -m pytest -v tests

# 3. Chạy kiểm thử tích hợp toàn bộ API Tuần 1 - 12
python backend/test_api.py

# 4. Chạy toàn bộ 11 bài kiểm thử Frontend
cd frontend && python -m pytest -q tests
```
