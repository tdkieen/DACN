# Đợt bổ sung – phần Frontend (Hào)

Tài liệu ngắn cho Kiên (Backend) và Trường (AI & Dữ liệu): giao diện đã làm gì, gọi API nào,
và API nào **chưa có** (giao diện đang chạy chế độ dự phòng, không lỗi).

Nguyên tắc giữ nguyên: AI chỉ đề xuất / xem trước, **không tự ghi kho**. Người dùng bấm “Xác nhận” mới ghi.

## Trang mới

| Route | Ai vào được | Mô tả |
|---|---|---|
| `/menu` | Quản lý, Quản trị | Thực đơn & công thức (BOM): thêm/sửa món, giá vốn tự tính, tạm ngưng bán |
| `/ban-hang` | Quản lý, Kho, Quản trị | Chatbox nhập số ly bán theo ca + bảng nhập nhanh, xem trước nguyên liệu trừ kho, Xác nhận / Sửa |
| `/settings` | Quản lý, Quản trị | Thông tin quán (tên hiện ở sidebar), tài khoản nhân viên |

Dashboard có thêm thanh tiến độ thiết lập (4 bước) và trình hướng dẫn cho quán mới.
Trang Dự báo có thêm nhãn chế độ dự báo, tiến độ dữ liệu (x/42 ngày) và form số ly ước lượng.

## API đã có, giao diện đang dùng

- `GET/POST /dinh-muc-bom/thuc-don-bom` – danh sách & lưu món + định mức
- `POST /dinh-muc-bom/mo-phong-bom` với `cap_nhat_xuat_kho=false` – xem trước nguyên liệu trừ kho
- `POST /dinh-muc-bom/hoa-don-pos` – ghi bán hàng khi bấm Xác nhận (mã hóa đơn cố định `<mã xem trước>-<ca>`, 409 = đã ghi rồi)
- `GET /dinh-muc-bom/lich-su-pos` – bảng “Đã ghi gần đây”
- `POST /inventory/batches` – nhập hàng có hạn sử dụng (tạo lô + cộng tồn)
- `PUT /suppliers/{id}`, `POST /suppliers/quotations` – sửa NCC và thêm báo giá
- `GET /auth/users` – danh sách nhân viên (chỉ ADMIN)

## API giao diện đang chờ (Kiên)

Khi backend trả 404/405/501, giao diện tự chuyển sang chế độ dự phòng và báo bằng toast.

1. `POST /ban-hang/chat`
   - vào: `{ "tin_nhan": str, "interaction_id": str | null }`
   - ra: `{ "tra_loi": str, "phieu_xem_truoc": { "items": [{ma_mon, ten_mon, so_ly, ca}] } | null, "cau_hoi": str | null, "interaction_id": str }`
   - Dự phòng: bộ tách câu `frontend/sales_parser.py` (không AI) + `mo-phong-bom`.
2. `PATCH /dinh-muc-bom/thuc-don-bom/{ma_mon}/trang-thai` – `{ "trang_thai": bool }`
3. `GET/PUT /cua-hang` – `{ ten_quan, chi_nhanh, dia_chi, so_dien_thoai, gio_mo_cua }` (dự phòng: LocalStorage)
4. `GET /cua-hang/trang-thai-thiet-lap` – `{ co_thong_tin_quan, co_nguyen_lieu, co_thuc_don, co_nha_cung_cap_bao_gia }` (dự phòng: frontend tự suy ra)
5. `GET/PUT /du-bao-ai/so-ly-uoc-luong` – `{ "danh_sach": [{ ma_mon, so_ly_moi_ngay }] }`
6. `PATCH /auth/users/{id}` – `{ "vai_tro": ... }` hoặc `{ "trang_thai": ... }`
7. Kết quả dự báo nên có thêm: `che_do_du_bao` (`ML` | `UOC_LUONG` | `KET_HOP`), `so_ngay_du_lieu`, `so_ngay_can` (mặc định 42).

## Phần của Trường

- Câu chữ giải thích thuật ngữ trong `frontend/frontend/glossary.py` (ROP, tồn an toàn, MCDM, MOQ, thời gian giao, FEFO, giá vốn, ước lượng) đang là bản nháp – sửa trực tiếp trong `GLOSSARY`.
- Hạn dùng mặc định theo nhóm nguyên liệu: `DEFAULT_SHELF_LIFE_DAYS` trong cùng file.

## Kiểm thử

`frontend/tests/e2e_smoke.js` đã thêm các bước: Thực đơn, Bán hàng (chat → Xác nhận → kiểm tra không ghi trùng),
Cài đặt, sửa NCC, Dự báo, và phân quyền tài khoản kho.
