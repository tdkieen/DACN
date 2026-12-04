# Frontend Tuần 8 – 12 (Reflex) · Trần Anh Hào

Phần giao diện cho các tuần còn lại theo lộ trình 12 tuần trong `AI_PROCUREMENT_AGENT_PROJECT_SPEC.md`.
Giữ nguyên theme Figma (`frontend/theme.py`), bố cục sidebar + top bar, phân quyền 3 vai trò và cơ chế JWT hiện có.

## Tuần 8 · Lập, quản lý và phê duyệt đề xuất (workflow duyệt)

Trang **Chi tiết đề xuất** (`/proposals/[ma_phieu]`):
- **Sửa số lượng thật sự**: bấm "Chỉnh sửa số lượng" để mở ô nhập cho từng dòng, thành tiền và tổng tiền tính lại ngay, dòng đã đổi được tô màu và ghi "Gốc: …".
- **Hộp xác nhận** trước khi Duyệt / Từ chối / Gửi điều chỉnh (nói rõ sẽ tạo bao nhiêu đơn mua, tổng tiền, và quyết định không xóa được).
- **Từ chối bắt buộc có lý do** (ràng buộc số 3 của đặc tả). Điều chỉnh cần ít nhất một số lượng đổi hoặc một lý do.
- Phiếu **Đã sửa** vẫn được duyệt lại (đúng vòng đời `Chờ duyệt → Cần sửa → Đã duyệt / Từ chối`).
- Thanh vòng đời 4 bước: AI phân tích → Quản lý thẩm định → Tạo đơn mua → Nhận hàng & nhập kho.
- Sau khi duyệt: thẻ **Đơn mua hàng đã tạo** liệt kê đơn theo từng nhà cung cấp (`GET /proposals/{id}/orders`).

## Tuần 9 · AI Procurement Agent (LLM + Tool Calling)

Trang mới **Trợ lý AI** (`/ai-agent`, Quản lý chạy được, Quản trị chỉ xem):
- Ô yêu cầu cho Agent + 4 yêu cầu mẫu, chọn phạm vi nguyên liệu, bật/tắt "cho phép tạo phiếu", "mô hình suy luận sâu".
- Kết quả: chế độ chạy (Gemini cloud hay điều phối cục bộ), mô hình LLM, số bước, thời gian, **dòng thời gian từng lần gọi tool** (tên tool, mô hình con, tham số, tóm tắt kết quả), lời giải thích của Agent, nút mở phiếu vừa tạo.
- Bảng **Kiến trúc đa mô hình** (3 tầng) và **4 tool an toàn**, nhấn mạnh không có tool đặt hàng / thanh toán.
- **Nhật ký AI Agent**: mọi lần chạy, bấm một dòng để xem phản hồi.
- API: `POST /bo-sung/ai-agent/chay`, `GET /bo-sung/ai-agent/kien-truc`, `GET /bo-sung/ai-agent/nhat-ky`.

## Tuần 10 · Tích hợp End-to-End

Trang mới **Đơn mua hàng** (`/orders`, cả 3 vai trò xem; Quản lý và Nhân viên kho được nhận hàng):
- Danh sách đơn (`GET /proposals/orders`), lọc Chờ giao / Trễ hẹn / Đã nhập kho, tìm theo mã đơn, NCC, mặt hàng, link về phiếu gốc.
- **Nhận hàng**: nhập số lượng thực nhận và hạn sử dụng từng dòng, mỗi dòng gọi `POST /inventory/batches` với mã lô `DMH-xxxx-NLy`. Backend tự cộng tồn kho và ghi giao dịch Nhập kho, nên ROP/dashboard cập nhật ngay.
- Trạng thái "Đã nhập kho" suy ra từ mã lô trong kho, nên không cần thêm bảng mới.
- **Tổng quan** có thêm thẻ "Quy trình mua hàng hôm nay": Thiếu hàng → Chờ duyệt → Đơn chờ giao → Trễ hẹn → Đã nhập kho.

Luồng demo đầy đủ: ROP thiếu hàng → Trợ lý AI lập phiếu → Quản lý sửa/duyệt → đơn gửi NCC → Nhân viên kho nhận hàng → tồn kho tăng.

## Tuần 11 · Tối ưu giao diện

- Menu thêm "Trợ lý AI" và "Đơn mua hàng" (ẩn theo vai trò), khoảng cách menu gọn lại để đủ 8 mục.
- Mọi trang mới đều có 4 trạng thái: đang tải, lỗi (nút Thử lại), rỗng, có dữ liệu, cộng nút "Xem dữ liệu mẫu" khi mất Backend (luôn gắn nhãn "Dữ liệu mẫu").
- Bảng cuộn ngang trên điện thoại, lưới tự xuống dòng, đã kiểm tra ở 390px.
- Sửa lỗi nhỏ: gán trùng `proposal_search`.

## Tuần 12 · Kiểm thử

- `frontend/tests/test_workflow_helpers.py`: 11 bài pytest cho xử lý đơn mua, nhận hàng (kiểm tra số âm, chữ, ngày sai), chuẩn hóa kết quả Agent, phân quyền và ràng buộc "Agent không có tool đặt hàng". Chạy: `cd frontend && python -m pytest -q tests`. Đã thêm vào Frontend CI.
- `frontend/tests/e2e_smoke.js`: kịch bản Playwright chạy cả luồng End-to-End ở trên và chụp màn hình từng bước.

## Cần Backend (Kiên) bổ sung

Frontend đã xử lý khi các API này chưa có, nhưng nên làm để số liệu khớp hoàn toàn:

1. `PUT /api/v1/proposals/{id}/details` body `{"details": [{"ma_chi_tiet": 12, "so_luong_de_xuat": 3}]}`: lưu số lượng mới và tính lại `tong_tien_du_kien`. Hiện chưa có nên Frontend ghi thay đổi vào ý kiến của hành động MODIFY, và **khi duyệt, đơn mua vẫn tính theo số lượng cũ**.
2. `PATCH /api/v1/proposals/orders/{id}` body `{"trang_thai": "HOAN_THANH"}`: lưu trạng thái đơn. Hiện Frontend suy ra từ mã lô `DMH-xxxx`.
3. (Tùy chọn) Chặn `POST /proposals/{id}/action` khi phiếu đã `DA_DUYET` hoặc `TU_CHOI`, để không duyệt lại phiếu đã chốt từ API.
