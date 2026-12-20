"""
Cải thiện số 7: Nhập / xuất Excel.

Mục tiêu: hệ thống thay thế được file Excel mà không bắt người dùng bỏ thói quen.
- Xuất: tồn kho, lô hàng & hạn dùng, kế hoạch bổ sung, đơn mua hàng, lịch sử bán, độ chính xác dự báo,
  hoặc 1 file báo cáo tổng hợp nhiều sheet (.xlsx, có định dạng sẵn để in / gửi cho quản lý).
- Nhập: danh mục nguyên liệu & tồn kho, lịch sử bán hàng cũ (để AI có dữ liệu học ngay từ đầu).
  Luôn kiểm tra trước (xem trước) và báo lỗi theo từng dòng. File còn lỗi thì không ghi dòng nào.
- Tên cột được nhận diện linh hoạt (có dấu / không dấu, hoa / thường), nên file Excel cũ của quán
  hoặc chính file vừa xuất ra từ hệ thống đều nhập lại được.
"""

from __future__ import annotations

import csv
import io
import math
import re
import unicodedata
from collections import OrderedDict, defaultdict
from datetime import date, datetime
from typing import Any, Callable, Dict, List, Optional, Tuple

from openpyxl import Workbook, load_workbook
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
from openpyxl.utils import get_column_letter
from openpyxl.worksheet.datavalidation import DataValidation
from sqlalchemy.orm import Session

from app.models.ingredient import Ingredient
from app.models.recipe import LichSuBanHang, MenuItem, TieuHaoNguyenLieuNgay
from app.models.store import ThongTinCuaHang
from app.schemas.dinh_muc_bom import MonBanDauVao, YeuCauMoPhongBom
from app.schemas.excel import KetQuaNhapExcelOut, LoiDongExcelOut
from app.schemas.ingredient import IngredientCreate, IngredientUpdate

KICH_THUOC_TOI_DA = 5 * 1024 * 1024  # 5 MB
SO_DONG_TOI_DA = 20000
MIME_XLSX = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"

LOAI_XUAT = OrderedDict(
    [
        ("ton-kho", "Tồn kho & điểm đặt hàng"),
        ("lo-hang", "Lô hàng & hạn sử dụng"),
        ("ke-hoach-bo-sung", "Kế hoạch bổ sung"),
        ("don-mua-hang", "Đơn mua hàng"),
        ("ban-hang", "Lịch sử bán hàng"),
        ("do-chinh-xac", "Độ chính xác dự báo"),
        ("tong-hop", "Báo cáo tổng hợp"),
    ]
)
LOAI_NHAP = OrderedDict([("nguyen-lieu", "Nguyên liệu & tồn kho"), ("ban-hang", "Lịch sử bán hàng")])

TINH_TRANG_VN = {
    "NGUY_CO_THIEU": "Thiếu hàng",
    "CHAM_NGUONG": "Chạm ngưỡng",
    "TON_DU": "Tồn dư",
    "AN_TOAN": "Đủ hàng",
}
TRANG_THAI_DON_VN = {
    "DA_GUI_NCC": "Đã gửi NCC",
    "DANG_GIAO": "Đang giao",
    "HOAN_THANH": "Đã nhập kho",
    "HUY": "Đã hủy",
}
CA_VN = {"SANG": "Sáng", "CHIEU": "Chiều", "TOI": "Tối"}

# ------------------------------------------------------------------------------
# ĐỊNH DẠNG FILE XUẤT
# ------------------------------------------------------------------------------

MAU_CHINH = "0F2A1D"
MAU_NEN_TIEU_DE = "E8F1DA"
VIEN = Side(style="thin", color="D5DBD0")
FMT_SO = "#,##0.##"
FMT_TIEN = '#,##0 "₫"'
FMT_PCT = '0.0"%"'
FMT_NGAY = "dd/mm/yyyy"


def _ten_quan(db: Session) -> str:
    q = db.query(ThongTinCuaHang).first()
    if not q:
        return "Quán cà phê"
    return f"{q.ten_cua_hang} · {q.chi_nhanh}" if q.chi_nhanh else (q.ten_cua_hang or "Quán cà phê")


def _ghi_sheet(
    ws,
    tieu_de: str,
    ten_quan: str,
    cot: List[Tuple[str, str, int]],
    dong: List[List[Any]],
    ghi_chu: str = "",
) -> None:
    """Ghi 1 bảng có tiêu đề, dòng thông tin, header tô màu, cố định dòng tiêu đề và bật bộ lọc.

    `cot` = [(tên cột, kiểu định dạng: text|so|tien|pct|ngay, độ rộng)].
    """
    ws["A1"] = tieu_de
    ws["A1"].font = Font(bold=True, size=14, color=MAU_CHINH)
    ws["A2"] = f"{ten_quan} · Xuất lúc {datetime.now().strftime('%H:%M %d/%m/%Y')}"
    ws["A2"].font = Font(italic=True, size=10, color="6B7280")
    if ghi_chu:
        ws["A3"] = ghi_chu
        ws["A3"].font = Font(size=10, color="374151")

    hang_tieu_de = 4
    for j, (ten, _, rong) in enumerate(cot, start=1):
        c = ws.cell(row=hang_tieu_de, column=j, value=ten)
        c.font = Font(bold=True, color=MAU_CHINH)
        c.fill = PatternFill("solid", fgColor=MAU_NEN_TIEU_DE)
        c.alignment = Alignment(vertical="center", wrap_text=True)
        c.border = Border(top=VIEN, bottom=VIEN, left=VIEN, right=VIEN)
        ws.column_dimensions[get_column_letter(j)].width = rong
    ws.row_dimensions[hang_tieu_de].height = 30

    dinh_dang = {"so": FMT_SO, "tien": FMT_TIEN, "pct": FMT_PCT, "ngay": FMT_NGAY}
    for i, row in enumerate(dong, start=hang_tieu_de + 1):
        for j, val in enumerate(row, start=1):
            c = ws.cell(row=i, column=j, value=val)
            kieu = cot[j - 1][1]
            if kieu in dinh_dang and val is not None and val != "":
                c.number_format = dinh_dang[kieu]
            c.border = Border(bottom=VIEN)

    ws.freeze_panes = ws.cell(row=hang_tieu_de + 1, column=1)
    if dong:
        ws.auto_filter.ref = f"A{hang_tieu_de}:{get_column_letter(len(cot))}{hang_tieu_de + len(dong)}"


def _dl_ton_kho(db: Session):
    from app.services.inventory_service import get_ingredients

    cot = [
        ("Mã NL", "text", 8),
        ("Tên nguyên liệu", "text", 34),
        ("Danh mục", "text", 16),
        ("Đơn vị tính", "text", 11),
        ("Tồn kho hiện tại", "so", 14),
        ("Tồn an toàn", "so", 12),
        ("Tồn tối đa", "so", 12),
        ("Điểm đặt hàng (ROP)", "so", 14),
        ("Nhu cầu 7 ngày tới", "so", 14),
        ("Hàng đang về", "so", 12),
        ("Cần đặt thêm", "so", 12),
        ("Tình trạng", "text", 14),
        ("Ghi chú", "text", 44),
    ]
    dong = [
        [
            i.ma_nguyen_lieu,
            i.ten_nguyen_lieu,
            i.danh_muc or "",
            i.don_vi_tinh,
            round(i.ton_kho_hien_tai, 3),
            round(i.muc_ton_an_toan, 3),
            round(i.muc_ton_toi_da, 3),
            round(i.diem_dat_hang_lai_rop, 3),
            round(i.nhu_cau_du_bao_7ngay, 3),
            round(i.hang_dang_ve, 3),
            round(i.so_luong_can_bo_sung, 3),
            TINH_TRANG_VN.get(i.tinh_trang, i.tinh_trang),
            i.thong_bao_canh_bao or "",
        ]
        for i in get_ingredients(db)
    ]
    ghi_chu = "Có thể sửa cột Tồn kho / Tồn an toàn / Tồn tối đa rồi nhập lại file này ở trang Kho > Nhập Excel."
    return "Tồn kho", "BÁO CÁO TỒN KHO & ĐIỂM ĐẶT HÀNG", cot, dong, ghi_chu


def _dl_lo_hang(db: Session):
    from app.services.inventory_service import get_batches

    cot = [
        ("Mã lô", "text", 18),
        ("Nguyên liệu", "text", 34),
        ("Đơn vị", "text", 10),
        ("SL nhập", "so", 11),
        ("SL còn lại", "so", 11),
        ("Đơn giá nhập", "tien", 14),
        ("Ngày nhập", "ngay", 12),
        ("Hạn sử dụng", "ngay", 12),
        ("Còn (ngày)", "so", 10),
        ("Cảnh báo", "text", 16),
    ]
    dong = [
        [
            b.ma_lo_nha_cung_cap or f"LO-{b.ma_lo_hang}",
            b.ten_nguyen_lieu or "",
            b.don_vi_tinh or "",
            round(b.so_luong_nhap, 3),
            round(b.so_luong_con_lai, 3),
            round(b.don_gia_nhap or 0),
            b.ngay_nhap_kho.date() if b.ngay_nhap_kho else None,
            b.han_su_dung,
            b.so_ngay_con_han,
            "Sắp / đã hết hạn" if b.canh_bao_het_han else "",
        ]
        for b in get_batches(db, chi_con_ton=True)
    ]
    return "Lô hàng", "LÔ HÀNG CÒN TỒN & HẠN SỬ DỤNG (FEFO)", cot, dong, ""


def _dl_ke_hoach(db: Session):
    from app.services.dich_vu_ke_hoach_bo_sung import xay_dung_ke_hoach_bo_sung

    cot = [
        ("Nguyên liệu", "text", 34),
        ("Đơn vị", "text", 10),
        ("Tồn hiện tại", "so", 12),
        ("Nhu cầu TB/ngày", "so", 13),
        ("Tồn an toàn", "so", 12),
        ("ROP", "so", 10),
        ("Cần đặt", "so", 10),
        ("Nhà cung cấp chọn", "text", 28),
        ("Thành tiền dự kiến", "tien", 16),
        ("Dự kiến hết hàng", "ngay", 14),
        ("Mức khẩn cấp", "text", 14),
        ("Lý do chọn NCC", "text", 60),
    ]
    dong = []
    for k in xay_dung_ke_hoach_bo_sung(db):
        ncc = k.nha_cung_cap_chon
        dong.append(
            [
                k.ten_nguyen_lieu,
                k.don_vi_tinh,
                k.ton_kho_hien_tai,
                k.nhu_cau_tb_ngay,
                k.muc_ton_an_toan,
                k.diem_dat_hang_lai_rop,
                k.so_luong_can_dat,
                getattr(ncc, "ten_nha_cung_cap", "") if ncc else "",
                round(k.thanh_tien_du_kien or 0),
                k.ngay_du_kien_het_hang,
                k.muc_do_khan_cap or "",
                k.ly_do_chon_ncc,
            ]
        )
    return "Kế hoạch bổ sung", "KẾ HOẠCH BỔ SUNG (ROP + TỒN AN TOÀN + NCC TỐI ƯU)", cot, dong, ""


def _dl_don_mua(db: Session):
    from app.services.proposal_service import get_purchase_orders

    cot = [
        ("Mã đơn", "text", 10),
        ("Từ phiếu đề xuất", "text", 14),
        ("Nhà cung cấp", "text", 30),
        ("SĐT", "text", 14),
        ("Ngày tạo", "ngay", 12),
        ("Giao dự kiến", "ngay", 12),
        ("Tổng tiền", "tien", 16),
        ("Trạng thái", "text", 14),
    ]
    dong = [
        [
            f"DMH-{o.ma_don_mua:04d}",
            f"#{o.ma_phieu_de_xuat}" if o.ma_phieu_de_xuat else "",
            o.ten_nha_cung_cap or "",
            o.sdt_nha_cung_cap or "",
            o.ngay_tao.date() if o.ngay_tao else None,
            o.ngay_giao_du_kien.date() if o.ngay_giao_du_kien else None,
            round(o.tong_tien or 0),
            TRANG_THAI_DON_VN.get(o.trang_thai, o.trang_thai),
        ]
        for o in get_purchase_orders(db)
    ]
    return "Đơn mua hàng", "DANH SÁCH ĐƠN MUA HÀNG", cot, dong, ""


def _dl_ban_hang(db: Session, tu_ngay: Optional[date], den_ngay: Optional[date]):
    q = db.query(LichSuBanHang, MenuItem).join(MenuItem, MenuItem.ma_mon == LichSuBanHang.ma_mon)
    if tu_ngay:
        q = q.filter(LichSuBanHang.ngay_ban >= tu_ngay)
    if den_ngay:
        q = q.filter(LichSuBanHang.ngay_ban <= den_ngay)
    rows = q.order_by(LichSuBanHang.ngay_ban.desc(), LichSuBanHang.ma_ban_hang.desc()).limit(SO_DONG_TOI_DA).all()
    cot = [
        ("Ngày bán", "ngay", 12),
        ("Ca bán", "text", 8),
        ("Tên món", "text", 28),
        ("Số ly", "so", 8),
        ("Đơn giá", "tien", 12),
        ("Thành tiền", "tien", 14),
        ("Mã hóa đơn", "text", 24),
    ]
    dong = [
        [r.ngay_ban, CA_VN.get(r.ca_ban, r.ca_ban), m.ten_mon, r.so_luong_ly, round(r.don_gia_ban), round(r.thanh_tien), r.ma_hoa_don_pos]
        for r, m in rows
    ]
    khoang = ""
    if tu_ngay or den_ngay:
        khoang = f"Từ {tu_ngay.strftime('%d/%m/%Y') if tu_ngay else '…'} đến {den_ngay.strftime('%d/%m/%Y') if den_ngay else '…'}"
    return "Bán hàng", "LỊCH SỬ BÁN HÀNG", cot, dong, khoang


def _dl_do_chinh_xac(db: Session):
    from app.services.dich_vu_do_chinh_xac_du_bao import tinh_do_chinh_xac_du_bao

    bc = tinh_do_chinh_xac_du_bao(db)
    cot = [
        ("Nguyên liệu", "text", 34),
        ("Đơn vị", "text", 10),
        ("Mô hình", "text", 22),
        ("Số ngày", "so", 9),
        ("Tổng thực tế", "so", 13),
        ("Tổng dự báo AI", "so", 13),
        ("Sai số AI (MAPE)", "pct", 13),
        ("Sai số cách TB 7 ngày", "pct", 15),
        ("Độ chính xác AI", "pct", 13),
        ("Xếp loại", "text", 14),
        ("Nhận xét", "text", 40),
    ]
    dong = [
        [r.ten_nguyen_lieu, r.don_vi_tinh, r.phuong_phap, r.so_ngay_doi_chieu, r.tong_thuc_te, r.tong_du_bao,
         r.mape, r.mape_cach_cu, r.do_chinh_xac_pct, r.xep_loai, r.nhan_xet]
        for r in bc.theo_nguyen_lieu
    ]
    return "Độ chính xác dự báo", "ĐỘ CHÍNH XÁC DỰ BÁO SO VỚI THỰC TẾ", cot, dong, bc.tom_tat or bc.nguon_mo_ta


def xuat_excel(
    db: Session,
    loai: str,
    tu_ngay: Optional[date] = None,
    den_ngay: Optional[date] = None,
) -> Tuple[bytes, str]:
    """Trả về (nội dung .xlsx, tên file gợi ý)."""
    if loai not in LOAI_XUAT:
        raise ValueError(f"Loại báo cáo không hợp lệ. Chọn một trong: {', '.join(LOAI_XUAT)}")
    nguon: Dict[str, Callable[[], tuple]] = {
        "ton-kho": lambda: _dl_ton_kho(db),
        "lo-hang": lambda: _dl_lo_hang(db),
        "ke-hoach-bo-sung": lambda: _dl_ke_hoach(db),
        "don-mua-hang": lambda: _dl_don_mua(db),
        "ban-hang": lambda: _dl_ban_hang(db, tu_ngay, den_ngay),
        "do-chinh-xac": lambda: _dl_do_chinh_xac(db),
    }
    ds = list(nguon.keys()) if loai == "tong-hop" else [loai]
    ten_quan = _ten_quan(db)
    wb = Workbook()
    wb.remove(wb.active)
    for key in ds:
        ten_sheet, tieu_de, cot, dong, ghi_chu = nguon[key]()
        ws = wb.create_sheet(ten_sheet[:31])
        _ghi_sheet(ws, tieu_de, ten_quan, cot, dong, ghi_chu)
    buf = io.BytesIO()
    wb.save(buf)
    ten_file = f"{loai.replace('-', '_')}_{date.today().strftime('%Y%m%d')}.xlsx"
    return buf.getvalue(), ten_file


# ------------------------------------------------------------------------------
# FILE MẪU ĐỂ NHẬP
# ------------------------------------------------------------------------------

COT_NHAP_NGUYEN_LIEU = [
    ("Tên nguyên liệu", True, "Bắt buộc. Trùng tên với nguyên liệu đã có thì cập nhật, chưa có thì thêm mới."),
    ("Danh mục", False, "VD: Cà phê, Sữa & Kem, Siro, Trà, Bao bì"),
    ("Đơn vị tính", True, "Bắt buộc khi thêm mới. VD: kg, lít, hộp, chai, cái"),
    ("Tồn kho hiện tại", False, "Số không âm. Để trống nếu không muốn đổi tồn kho."),
    ("Tồn an toàn", False, "Số không âm (lượng dự phòng)."),
    ("Tồn tối đa", False, "Số không âm, phải >= Tồn an toàn."),
    ("Đơn giá nhập", False, "Chỉ dùng khi thêm mới để tạo lô tồn đầu kỳ."),
    ("Hạn sử dụng", False, "dd/mm/yyyy. Chỉ dùng khi thêm mới."),
]
COT_NHAP_BAN_HANG = [
    ("Ngày bán", True, "Bắt buộc. dd/mm/yyyy, không được ở tương lai."),
    ("Ca bán", False, "Sáng / Chiều / Tối. Để trống = Sáng."),
    ("Tên món", True, "Bắt buộc, đúng tên món trong Thực đơn (không phân biệt hoa thường, có dấu hay không)."),
    ("Số ly", True, "Bắt buộc, lớn hơn 0."),
    ("Đơn giá", False, "Để trống = giá bán hiện tại trong Thực đơn."),
]


def tao_file_mau(db: Session, loai: str) -> Tuple[bytes, str]:
    if loai not in LOAI_NHAP:
        raise ValueError(f"Loại file mẫu không hợp lệ. Chọn một trong: {', '.join(LOAI_NHAP)}")
    wb = Workbook()
    ws = wb.active
    ws.title = "Du lieu"
    cot = COT_NHAP_NGUYEN_LIEU if loai == "nguyen-lieu" else COT_NHAP_BAN_HANG
    for j, (ten, bat_buoc, _) in enumerate(cot, start=1):
        c = ws.cell(row=1, column=j, value=ten + (" *" if bat_buoc else ""))
        c.font = Font(bold=True, color=MAU_CHINH)
        c.fill = PatternFill("solid", fgColor=MAU_NEN_TIEU_DE)
        ws.column_dimensions[get_column_letter(j)].width = 24 if j in (1, 3) else 16
    ws.freeze_panes = "A2"

    if loai == "nguyen-lieu":
        mau = [
            ["Hạt cà phê Robusta Buôn Ma Thuột", "Cà phê", "kg", 12.5, 5, 40, None, None],
            ["Đường cát trắng Biên Hòa", "Nguyên liệu khô", "kg", 20, 5, 50, 22000, None],
        ]
    else:
        mon = db.query(MenuItem).order_by(MenuItem.ma_mon).limit(2).all()
        ten1 = mon[0].ten_mon if mon else "Cà phê sữa đá"
        ten2 = mon[1].ten_mon if len(mon) > 1 else "Bạc xỉu"
        hom_qua = date.today().toordinal() - 1
        mau = [
            [date.fromordinal(hom_qua), "Sáng", ten1, 25, None],
            [date.fromordinal(hom_qua), "Chiều", ten2, 18, None],
        ]
        dv = DataValidation(type="list", formula1='"Sáng,Chiều,Tối"', allow_blank=True)
        ws.add_data_validation(dv)
        dv.add("B2:B5000")
    for i, row in enumerate(mau, start=2):
        for j, val in enumerate(row, start=1):
            c = ws.cell(row=i, column=j, value=val)
            if isinstance(val, date):
                c.number_format = FMT_NGAY

    hd = wb.create_sheet("Huong dan")
    hd["A1"] = f"HƯỚNG DẪN NHẬP: {LOAI_NHAP[loai].upper()}"
    hd["A1"].font = Font(bold=True, size=13, color=MAU_CHINH)
    hd["A2"] = "Điền từ dòng 2 của sheet 'Du lieu'. Cột có dấu * là bắt buộc. Xóa 2 dòng ví dụ trước khi nhập."
    hd["A3"] = "Hệ thống kiểm tra toàn bộ file trước; nếu còn dòng lỗi thì không ghi dòng nào và chỉ rõ dòng/cột cần sửa."
    for i, (ten, bat_buoc, mo_ta) in enumerate(cot, start=5):
        hd.cell(row=i, column=1, value=ten).font = Font(bold=True)
        hd.cell(row=i, column=2, value="Bắt buộc" if bat_buoc else "Không bắt buộc")
        hd.cell(row=i, column=3, value=mo_ta)
    hd.column_dimensions["A"].width = 22
    hd.column_dimensions["B"].width = 16
    hd.column_dimensions["C"].width = 90

    if loai == "ban-hang":
        tm = wb.create_sheet("Thuc don")
        tm.append(["Mã món", "Tên món", "Giá bán", "Đang bán"])
        for m in db.query(MenuItem).order_by(MenuItem.ma_mon).all():
            tm.append([m.ma_mon, m.ten_mon, m.don_gia_ban, "Có" if m.trang_thai else "Ngừng"])
        tm.column_dimensions["B"].width = 30
        for c in tm[1]:
            c.font = Font(bold=True)

    buf = io.BytesIO()
    wb.save(buf)
    return buf.getvalue(), f"mau_nhap_{loai.replace('-', '_')}.xlsx"


# ------------------------------------------------------------------------------
# ĐỌC FILE NHẬP
# ------------------------------------------------------------------------------

def _chuan_hoa(text: Any) -> str:
    """'Tồn kho hiện tại *' -> 'tonkhohientai'."""
    s = unicodedata.normalize("NFD", str(text or "")).replace("đ", "d").replace("Đ", "D")
    s = "".join(ch for ch in s if unicodedata.category(ch) != "Mn").lower()
    return re.sub(r"[^a-z0-9]", "", s)


BI_DANH_NGUYEN_LIEU = {
    "ma": ["manl", "manguyenlieu", "id"],
    "ten": ["tennguyenlieu", "nguyenlieu", "ten", "tenhang", "mathang"],
    "danh_muc": ["danhmuc", "nhom", "loai"],
    "don_vi": ["donvitinh", "donvi", "dvt"],
    "ton": ["tonkhohientai", "tonhientai", "tonkho", "soluongton", "ton"],
    "an_toan": ["tonantoan", "muctonantoan", "safetystock", "duphong"],
    "toi_da": ["tontoida", "muctontoida", "maxstock"],
    "don_gia": ["dongianhap", "dongia", "gianhap"],
    "hsd": ["hansudung", "hsd", "hethan"],
}
BI_DANH_BAN_HANG = {
    "ngay": ["ngayban", "ngay", "date"],
    "ca": ["caban", "ca"],
    "ma_mon": ["mamon"],
    "ten_mon": ["tenmon", "mon", "sanpham", "douong"],
    "so_ly": ["soly", "soluong", "soluongly", "sl"],
    "don_gia": ["dongia", "giaban", "gia"],
}
BAT_BUOC = {"nguyen-lieu": [["ten"]], "ban-hang": [["ngay"], ["ten_mon", "ma_mon"], ["so_ly"]]}
NHAN_COT = {
    "ma": "Mã NL", "ten": "Tên nguyên liệu", "danh_muc": "Danh mục", "don_vi": "Đơn vị tính",
    "ton": "Tồn kho hiện tại", "an_toan": "Tồn an toàn", "toi_da": "Tồn tối đa", "don_gia": "Đơn giá",
    "hsd": "Hạn sử dụng", "ngay": "Ngày bán", "ca": "Ca bán", "ma_mon": "Mã món", "ten_mon": "Tên món", "so_ly": "Số ly",
}


def _doc_bang(noi_dung: bytes, ten_file: str) -> List[List[Any]]:
    ten = (ten_file or "").lower()
    if ten.endswith(".csv"):
        text = noi_dung.decode("utf-8-sig", errors="replace")
        try:
            dialect = csv.Sniffer().sniff(text[:2048], delimiters=",;\t")
        except csv.Error:
            dialect = csv.excel
        return [row for row in csv.reader(io.StringIO(text), dialect)]
    if not ten.endswith((".xlsx", ".xlsm")):
        raise ValueError("Chỉ nhận file Excel .xlsx hoặc .csv (file .xls cũ hãy mở bằng Excel rồi Lưu thành .xlsx).")
    try:
        wb = load_workbook(io.BytesIO(noi_dung), read_only=True, data_only=True)
    except Exception as e:  # noqa: BLE001
        raise ValueError(f"Không đọc được file Excel: {e}") from e
    ws = wb.worksheets[0]
    rows = [list(r) for r in ws.iter_rows(values_only=True)]
    wb.close()
    return rows


def _tim_tieu_de(rows: List[List[Any]], bi_danh: Dict[str, List[str]], bat_buoc: List[List[str]]):
    """Dò trong 15 dòng đầu để tìm dòng tiêu đề (file xuất từ hệ thống có 3 dòng tiêu đề báo cáo phía trên)."""
    for idx, row in enumerate(rows[:15]):
        map_cot: Dict[str, int] = {}
        for j, val in enumerate(row):
            key = _chuan_hoa(val)
            if not key:
                continue
            for truong, ds in bi_danh.items():
                if truong not in map_cot and key in ds:
                    map_cot[truong] = j
                    break
        if all(any(t in map_cot for t in nhom) for nhom in bat_buoc):
            return idx, map_cot
    return None, {}


def _so(val: Any) -> Optional[float]:
    if val is None or (isinstance(val, str) and not val.strip()):
        return None
    if isinstance(val, bool):
        raise ValueError("không phải số")
    if isinstance(val, (int, float)):
        f = float(val)
    else:
        s = str(val).strip().replace(" ", "").replace("₫", "").replace("đ", "")
        if "," in s and "." in s:
            s = s.replace(".", "").replace(",", ".")
        elif "," in s:
            s = s.replace(",", ".")
        try:
            f = float(s)
        except ValueError as e:
            raise ValueError("không phải số") from e
    if not math.isfinite(f):
        raise ValueError("không phải số")
    return f


def _ngay(val: Any) -> Optional[date]:
    if val is None or (isinstance(val, str) and not val.strip()):
        return None
    if isinstance(val, datetime):
        return val.date()
    if isinstance(val, date):
        return val
    s = str(val).strip()[:10]
    for fmt in ("%d/%m/%Y", "%Y-%m-%d", "%d-%m-%Y", "%d.%m.%Y", "%d/%m/%y"):
        try:
            return datetime.strptime(s, fmt).date()
        except ValueError:
            continue
    raise ValueError("ngày không đúng dạng dd/mm/yyyy")


def _chu(val: Any) -> str:
    if val is None:
        return ""
    if isinstance(val, float) and val.is_integer():
        val = int(val)
    return str(val).strip()


def _lay(row: List[Any], map_cot: Dict[str, int], truong: str) -> Any:
    j = map_cot.get(truong)
    return row[j] if j is not None and j < len(row) else None


def _chuan_bi(noi_dung: bytes, ten_file: str, loai: str):
    if not noi_dung:
        raise ValueError("File rỗng.")
    if len(noi_dung) > KICH_THUOC_TOI_DA:
        raise ValueError("File quá lớn (tối đa 5 MB).")
    rows = _doc_bang(noi_dung, ten_file)
    bi_danh = BI_DANH_NGUYEN_LIEU if loai == "nguyen-lieu" else BI_DANH_BAN_HANG
    idx, map_cot = _tim_tieu_de(rows, bi_danh, BAT_BUOC[loai])
    if idx is None:
        can = " | ".join(" hoặc ".join(NHAN_COT[t] for t in nhom) for nhom in BAT_BUOC[loai])
        raise ValueError(f"Không tìm thấy dòng tiêu đề. File cần có các cột: {can}. Tải file mẫu để xem cách điền.")
    du_lieu = []
    for k, row in enumerate(rows[idx + 1:], start=idx + 2):
        if row is None or all(v is None or (isinstance(v, str) and not v.strip()) for v in row):
            continue
        du_lieu.append((k, list(row)))
    if len(du_lieu) > SO_DONG_TOI_DA:
        raise ValueError(f"File có quá nhiều dòng (tối đa {SO_DONG_TOI_DA}).")
    return du_lieu, map_cot


# ------------------------------------------------------------------------------
# NHẬP NGUYÊN LIỆU
# ------------------------------------------------------------------------------

def _nhap_nguyen_lieu(db: Session, du_lieu, map_cot, xem_truoc: bool, kq: KetQuaNhapExcelOut) -> None:
    from app.services.inventory_service import create_ingredient, update_ingredient

    tat_ca = db.query(Ingredient).all()
    theo_ten = {_chuan_hoa(i.ten_nguyen_lieu): i for i in tat_ca}
    theo_ma = {i.ma_nguyen_lieu: i for i in tat_ca}
    da_gap: Dict[str, int] = {}
    ke_hoach: List[Tuple[str, Optional[Ingredient], Dict[str, Any]]] = []

    for dong, row in du_lieu:
        loi_dong: List[LoiDongExcelOut] = []
        ten = _chu(_lay(row, map_cot, "ten"))
        if not ten:
            loi_dong.append(LoiDongExcelOut(dong=dong, cot="Tên nguyên liệu", noi_dung="Thiếu tên nguyên liệu"))
        so: Dict[str, Optional[float]] = {}
        for truong in ("ton", "an_toan", "toi_da", "don_gia"):
            try:
                v = _so(_lay(row, map_cot, truong))
                if v is not None and v < 0:
                    raise ValueError("không được âm")
                so[truong] = v
            except ValueError as e:
                loi_dong.append(LoiDongExcelOut(dong=dong, cot=NHAN_COT[truong], noi_dung=f"Giá trị '{_lay(row, map_cot, truong)}' {e}"))
        try:
            hsd = _ngay(_lay(row, map_cot, "hsd"))
        except ValueError as e:
            hsd = None
            loi_dong.append(LoiDongExcelOut(dong=dong, cot="Hạn sử dụng", noi_dung=str(e)))

        hien_co = None
        ma_raw = _lay(row, map_cot, "ma")
        try:
            ma = int(_so(ma_raw)) if _so(ma_raw) is not None else None
        except (ValueError, TypeError):
            ma = None
        if ma is not None and ma in theo_ma:
            hien_co = theo_ma[ma]
        elif ten:
            hien_co = theo_ten.get(_chuan_hoa(ten))

        khoa = _chuan_hoa(ten)
        if khoa and khoa in da_gap:
            loi_dong.append(LoiDongExcelOut(dong=dong, cot="Tên nguyên liệu", noi_dung=f"Trùng với dòng {da_gap[khoa]}"))
        elif khoa:
            da_gap[khoa] = dong

        don_vi = _chu(_lay(row, map_cot, "don_vi"))
        if hien_co is None and ten and not don_vi:
            loi_dong.append(LoiDongExcelOut(dong=dong, cot="Đơn vị tính", noi_dung="Nguyên liệu mới cần có đơn vị tính"))

        an_toan = so.get("an_toan") if so.get("an_toan") is not None else (hien_co.muc_ton_an_toan if hien_co else 10.0)
        toi_da = so.get("toi_da") if so.get("toi_da") is not None else (hien_co.muc_ton_toi_da if hien_co else 100.0)
        if an_toan is not None and toi_da is not None and toi_da > 0 and toi_da < an_toan:
            loi_dong.append(LoiDongExcelOut(dong=dong, cot="Tồn tối đa", noi_dung="Tồn tối đa phải lớn hơn hoặc bằng tồn an toàn"))

        if loi_dong:
            kq.loi.extend(loi_dong)
            kq.so_dong_loi += 1
            continue

        payload: Dict[str, Any] = {"ten_nguyen_lieu": ten}
        danh_muc = _chu(_lay(row, map_cot, "danh_muc"))
        if danh_muc:
            payload["danh_muc"] = danh_muc
        if don_vi:
            payload["don_vi_tinh"] = don_vi
        for truong, key in (("ton", "ton_kho_hien_tai"), ("an_toan", "muc_ton_an_toan"), ("toi_da", "muc_ton_toi_da")):
            if so.get(truong) is not None:
                payload[key] = round(float(so[truong]), 3)

        hanh_dong = "Cập nhật" if hien_co else "Thêm mới"
        if hien_co is not None:
            thay_doi = {k: v for k, v in payload.items() if getattr(hien_co, k, None) != v}
            if not thay_doi:
                hanh_dong = "Không đổi"
            payload = thay_doi
        else:
            payload["don_gia_nhap_ban_dau"] = float(so.get("don_gia") or 0.0)
            payload["han_su_dung_ban_dau"] = hsd
        ke_hoach.append((hanh_dong, hien_co, payload))
        kq.so_dong_hop_le += 1
        if len(kq.dong_mau) < 20:
            kq.dong_mau.append(
                {
                    "dong": dong,
                    "hanh_dong": hanh_dong,
                    "ten": ten,
                    "don_vi": don_vi or (hien_co.don_vi_tinh if hien_co else ""),
                    "ton": so.get("ton") if so.get("ton") is not None else (hien_co.ton_kho_hien_tai if hien_co else 0),
                    "an_toan": an_toan,
                    "toi_da": toi_da,
                }
            )

    kq.so_them_moi = sum(1 for h, *_ in ke_hoach if h == "Thêm mới")
    kq.so_cap_nhat = sum(1 for h, *_ in ke_hoach if h == "Cập nhật")
    kq.so_bo_qua = sum(1 for h, *_ in ke_hoach if h == "Không đổi")
    if xem_truoc or kq.loi:
        return
    for hanh_dong, hien_co, payload in ke_hoach:
        if hanh_dong == "Thêm mới":
            create_ingredient(db, IngredientCreate(**payload))
        elif hanh_dong == "Cập nhật":
            update_ingredient(db, hien_co.ma_nguyen_lieu, IngredientUpdate(**payload))
    kq.da_ghi = True


# ------------------------------------------------------------------------------
# NHẬP LỊCH SỬ BÁN HÀNG
# ------------------------------------------------------------------------------

def _ca(val: Any) -> str:
    key = _chuan_hoa(val)
    if not key or key in ("sang", "s"):
        return "SANG"
    if key in ("chieu", "c", "trua"):
        return "CHIEU"
    if key in ("toi", "t", "dem"):
        return "TOI"
    raise ValueError("ca bán phải là Sáng, Chiều hoặc Tối")


def _cong_tieu_hao(db: Session, ngay: date, danh_sach_mon: List[MonBanDauVao]) -> None:
    """Bóc tách BOM (không trừ kho hiện tại) và cộng dồn vào chuỗi thời gian tiêu hao để AI học."""
    from app.services.dich_vu_dinh_muc_bom import HE_SO_MUA_VU_THANG, mo_phong_boc_tach_bom

    kq_bom = mo_phong_boc_tach_bom(
        db, YeuCauMoPhongBom(danh_sach_mon_ban=danh_sach_mon, cap_nhat_xuat_kho=False), auto_commit=False
    )
    tong_ly = int(round(kq_bom.tong_so_ly_ban))
    for nl in kq_bom.danh_sach_nguyen_lieu_tieu_hao:
        row = (
            db.query(TieuHaoNguyenLieuNgay)
            .filter(TieuHaoNguyenLieuNgay.ngay == ngay, TieuHaoNguyenLieuNgay.ma_nguyen_lieu == nl.ma_nguyen_lieu)
            .first()
        )
        if row:
            row.so_luong_tieu_hao = round(row.so_luong_tieu_hao + nl.tong_luong_tieu_hao, 3)
            row.so_ly_lien_quan = int(row.so_ly_lien_quan or 0) + tong_ly
        else:
            db.add(
                TieuHaoNguyenLieuNgay(
                    ngay=ngay,
                    ma_nguyen_lieu=nl.ma_nguyen_lieu,
                    so_luong_tieu_hao=nl.tong_luong_tieu_hao,
                    so_ly_lien_quan=tong_ly,
                    thu_trong_tuan=ngay.weekday(),
                    la_cuoi_tuan=ngay.weekday() >= 5,
                    he_so_mua_vu=HE_SO_MUA_VU_THANG.get(ngay.month, 1.0),
                    tieu_hao_hom_truoc=nl.tong_luong_tieu_hao,
                    tieu_hao_7_ngay_truoc=nl.tong_luong_tieu_hao,
                    trung_binh_truot_7_ngay=nl.tong_luong_tieu_hao,
                    do_lech_chuan_7_ngay=0.0,
                )
            )


def _nhap_ban_hang(db: Session, du_lieu, map_cot, xem_truoc: bool, kq: KetQuaNhapExcelOut) -> None:
    from app.services.dich_vu_dinh_muc_bom import khoi_tao_thuc_don_va_dinh_muc_bom

    khoi_tao_thuc_don_va_dinh_muc_bom(db)
    menu = db.query(MenuItem).all()
    theo_ten = {_chuan_hoa(m.ten_mon): m for m in menu}
    theo_ma = {m.ma_mon: m for m in menu}
    hom_nay = date.today()
    nhom: Dict[Tuple[date, str], List[Tuple[int, MenuItem, float, float]]] = defaultdict(list)

    for dong, row in du_lieu:
        loi_dong: List[LoiDongExcelOut] = []
        try:
            ngay = _ngay(_lay(row, map_cot, "ngay"))
            if ngay is None:
                raise ValueError("thiếu ngày bán")
            if ngay > hom_nay:
                raise ValueError("ngày bán ở tương lai")
        except ValueError as e:
            ngay = None
            loi_dong.append(LoiDongExcelOut(dong=dong, cot="Ngày bán", noi_dung=str(e)))
        try:
            ca = _ca(_lay(row, map_cot, "ca"))
        except ValueError as e:
            ca = "SANG"
            loi_dong.append(LoiDongExcelOut(dong=dong, cot="Ca bán", noi_dung=str(e)))

        mon = None
        ma_raw = _lay(row, map_cot, "ma_mon")
        try:
            ma = _so(ma_raw)
            if ma is not None:
                mon = theo_ma.get(int(ma))
        except ValueError:
            pass
        ten = _chu(_lay(row, map_cot, "ten_mon"))
        if mon is None and ten:
            mon = theo_ten.get(_chuan_hoa(ten))
        if mon is None:
            loi_dong.append(
                LoiDongExcelOut(dong=dong, cot="Tên món", noi_dung=f"Không có món '{ten or ma_raw}' trong Thực đơn")
            )
        try:
            so_ly = _so(_lay(row, map_cot, "so_ly"))
            if so_ly is None or so_ly <= 0:
                raise ValueError("phải lớn hơn 0")
        except ValueError as e:
            so_ly = None
            loi_dong.append(LoiDongExcelOut(dong=dong, cot="Số ly", noi_dung=f"Số ly {e}"))
        try:
            don_gia = _so(_lay(row, map_cot, "don_gia"))
            if don_gia is not None and don_gia < 0:
                raise ValueError("không được âm")
        except ValueError as e:
            don_gia = None
            loi_dong.append(LoiDongExcelOut(dong=dong, cot="Đơn giá", noi_dung=f"Đơn giá {e}"))

        if loi_dong:
            kq.loi.extend(loi_dong)
            kq.so_dong_loi += 1
            continue
        gia = float(don_gia) if don_gia is not None else float(mon.don_gia_ban)
        nhom[(ngay, ca)].append((dong, mon, float(so_ly), gia))
        kq.so_dong_hop_le += 1

    ma_da_co = {
        r[0]
        for r in db.query(LichSuBanHang.ma_hoa_don_pos)
        .filter(LichSuBanHang.ma_hoa_don_pos.like("EXCEL-%"))
        .distinct()
        .all()
    }
    ghi: List[Tuple[str, date, str, List[Tuple[int, MenuItem, float, float]]]] = []
    for (ngay, ca), items in sorted(nhom.items()):
        ma_hd = f"EXCEL-{ngay.strftime('%Y%m%d')}-{ca}"
        if ma_hd in ma_da_co:
            kq.so_bo_qua += len(items)
            hanh_dong = "Bỏ qua (đã nhập)"
        else:
            ghi.append((ma_hd, ngay, ca, items))
            kq.so_them_moi += len(items)
            hanh_dong = "Thêm mới"
        for dong, mon, so_ly, gia in items:
            if len(kq.dong_mau) < 20:
                kq.dong_mau.append(
                    {
                        "dong": dong,
                        "hanh_dong": hanh_dong,
                        "ngay": ngay.strftime("%d/%m/%Y"),
                        "ca": CA_VN[ca],
                        "ten": mon.ten_mon,
                        "so_ly": so_ly,
                        "thanh_tien": round(so_ly * gia),
                    }
                )
    kq.dong_mau.sort(key=lambda d: d["dong"])

    if xem_truoc or kq.loi:
        return
    for ma_hd, ngay, ca, items in ghi:
        gop: Dict[int, float] = defaultdict(float)
        for _, mon, so_ly, gia in items:
            db.add(
                LichSuBanHang(
                    ma_hoa_don_pos=ma_hd,
                    ngay_ban=ngay,
                    ca_ban=ca,
                    ma_mon=mon.ma_mon,
                    so_luong_ly=so_ly,
                    don_gia_ban=gia,
                    thanh_tien=round(so_ly * gia, 2),
                    da_boc_tach_bom=True,
                )
            )
            gop[mon.ma_mon] += so_ly
        _cong_tieu_hao(db, ngay, [MonBanDauVao(ma_mon=k, so_luong_ly=v) for k, v in gop.items()])
    db.commit()
    kq.da_ghi = True
    try:
        from app.services.dich_vu_du_bao_ai import cap_nhat_du_bao_uoc_luong_cho_nguyen_lieu_moi

        cap_nhat_du_bao_uoc_luong_cho_nguyen_lieu_moi(db)
    except Exception:  # noqa: BLE001
        pass


def nhap_excel(db: Session, loai: str, noi_dung: bytes, ten_file: str, xem_truoc: bool = True) -> KetQuaNhapExcelOut:
    if loai not in LOAI_NHAP:
        raise ValueError(f"Loại dữ liệu nhập không hợp lệ. Chọn một trong: {', '.join(LOAI_NHAP)}")
    du_lieu, map_cot = _chuan_bi(noi_dung, ten_file, loai)
    kq = KetQuaNhapExcelOut(
        loai=loai,
        ten_file=ten_file or "",
        xem_truoc=xem_truoc,
        tong_dong=len(du_lieu),
        cot_nhan_dien=[NHAN_COT[k] for k in map_cot.keys() if k in NHAN_COT],
    )
    if not du_lieu:
        kq.thong_bao = "File không có dòng dữ liệu nào dưới dòng tiêu đề."
        return kq
    if loai == "nguyen-lieu":
        _nhap_nguyen_lieu(db, du_lieu, map_cot, xem_truoc, kq)
    else:
        _nhap_ban_hang(db, du_lieu, map_cot, xem_truoc, kq)

    if kq.loi:
        kq.thong_bao = (
            f"Có {kq.so_dong_loi} dòng lỗi trên {kq.tong_dong} dòng. Chưa ghi dòng nào, hãy sửa trong Excel rồi tải lại."
        )
    elif xem_truoc:
        kq.thong_bao = (
            f"File hợp lệ: {kq.so_them_moi} dòng thêm mới, {kq.so_cap_nhat} dòng cập nhật, {kq.so_bo_qua} dòng bỏ qua. "
            "Bấm Xác nhận nhập để ghi vào hệ thống."
        )
    else:
        kq.thong_bao = (
            f"Đã nhập xong: {kq.so_them_moi} dòng thêm mới, {kq.so_cap_nhat} dòng cập nhật, {kq.so_bo_qua} dòng bỏ qua."
        )
        if loai == "ban-hang" and kq.so_them_moi:
            kq.thong_bao += " Vào trang Dự báo bấm Cập nhật mô hình để AI học thêm dữ liệu mới."
    return kq
