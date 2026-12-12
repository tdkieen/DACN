"""
Dịch vụ Tự động Sinh Dữ liệu Bán hàng Mô phỏng Hằng ngày (`dich_vu_sinh_du_lieu_ngay.py`)
Phụ trách: Ngô Kế Nhật Trường – AI & Data

Mục đích:
- Giả lập máy POS tự động đổ đơn bán 3 ca (Sáng / Chiều / Tối) mỗi ngày vào hệ thống.
- Chống ghi trùng tuyệt đối (idempotent): mỗi ngày sinh mã cố định `AUTO-POS-YYYYMMDD-{CA}`,
  nếu ngày đó đã có dữ liệu bán hàng thì bỏ qua, không trừ kho hai lần.
- Đi trọn luồng nghiệp vụ thật (`ghi_nhan_hoa_don_pos_va_tru_kho`):
  1. Lưu chi tiết hóa đơn vào `lich_su_ban_hang`.
  2. Bóc tách công thức (BOM) và trừ tồn kho + trừ lô hàng theo nguyên tắc FEFO.
  3. Cộng dồn vào bảng `tieu_hao_nguyen_lieu_ngay` (nuôi dữ liệu tiến tới 42 ngày cho ML).
  4. Tự động làm mới dự báo 7 ngày (`UOC_LUONG` -> `KET_HOP` -> `ML`).
"""

from __future__ import annotations

import random
from datetime import date, datetime, timedelta
from typing import Any, Dict, List, Optional

from sqlalchemy import func
from sqlalchemy.orm import Session

from app.core.config import settings
from app.models.recipe import LichSuBanHang, MenuItem, TieuHaoNguyenLieuNgay
from app.models.store import UocLuongBanHang
from app.schemas.dinh_muc_bom import MonBanDauVao, YeuCauTaoHoaDonPos
from app.services.dich_vu_dinh_muc_bom import (
    DANH_SACH_THUC_DON_CHUAN,
    HE_SO_MUA_VU_THANG,
    HE_SO_THU_TRONG_TUAN,
    DuplicatePosInvoiceError,
    ghi_nhan_hoa_don_pos_va_tru_kho,
    khoi_tao_thuc_don_va_dinh_muc_bom,
    tinh_khoang_7_ngay_tu_chu_nhat,
)
from app.services.dich_vu_du_bao_ai import (
    SO_NGAY_CAN_ML,
    _tong_hop_so_ngay_toan_quan,
    cap_nhat_du_bao_uoc_luong_cho_nguyen_lieu_moi,
    kiem_tra_va_lam_moi_du_bao_ai,
)

TY_LE_CA_BAN = (
    ("SANG", 0.42),
    ("CHIEU", 0.36),
    ("TOI", 0.22),
)


def _ma_hoa_don_tu_dong(ngay: date, ca_ban: str) -> str:
    return f"AUTO-POS-{ngay.strftime('%Y%m%d')}-{ca_ban}"


def _da_sinh_du_lieu_ngay(db: Session, ngay: date, kiem_tra_moi_hoa_don: bool = True) -> bool:
    """Kiểm tra ngày `ngay` đã có dữ liệu bán hàng tự động (hoặc bất kỳ hóa đơn nào) chưa."""
    prefix = f"AUTO-POS-{ngay.strftime('%Y%m%d')}-"
    auto_exists = (
        db.query(LichSuBanHang.ma_ban_hang)
        .filter(LichSuBanHang.ma_hoa_don_pos.like(f"{prefix}%"))
        .first()
    )
    if auto_exists is not None:
        return True
    if kiem_tra_moi_hoa_don:
        any_exists = (
            db.query(LichSuBanHang.ma_ban_hang)
            .filter(LichSuBanHang.ngay_ban == ngay)
            .first()
        )
        return any_exists is not None
    return False


def sinh_du_lieu_ban_hang_hang_ngay(
    db: Session,
    ngay: Optional[date] = None,
    bo_qua_neu_da_co: bool = True,
    lam_moi_du_bao: bool = True,
) -> Dict[str, Any]:
    """
    Sinh 1 ngày dữ liệu bán hàng mô phỏng (3 ca Sáng/Chiều/Tối), tự bóc tách BOM,
    trừ kho FEFO, cộng dồn chuỗi thời gian tiêu hao và cập nhật dự báo 7 ngày.
    """
    khoi_tao_thuc_don_va_dinh_muc_bom(db)
    target_date = ngay or date.today()

    if _da_sinh_du_lieu_ngay(db, target_date, kiem_tra_moi_hoa_don=bo_qua_neu_da_co):
        so_ngay, che_do = _tong_hop_so_ngay_toan_quan(db)
        return {
            "ngay": target_date.isoformat(),
            "da_sinh_moi": False,
            "so_phieu": 0,
            "tong_so_ly": 0.0,
            "tong_doanh_thu": 0.0,
            "so_nguyen_lieu_da_tru": 0,
            "so_ngay_du_lieu": so_ngay,
            "so_ngay_can": SO_NGAY_CAN_ML,
            "che_do_du_bao": che_do,
            "thong_bao": f"Ngày {target_date.strftime('%d/%m/%Y')} đã có dữ liệu bán hàng nên bỏ qua (chống ghi trùng).",
        }

    active_menu = (
        db.query(MenuItem)
        .filter(MenuItem.trang_thai == True)
        .order_by(MenuItem.ma_mon.asc())
        .all()
    )
    if not active_menu:
        raise ValueError("Quán chưa có món đang bán trong thực đơn nên chưa thể sinh dữ liệu bán hàng.")

    # Nền số ly mỗi ngày: ưu tiên bảng ước lượng của quán mới -> thực đơn chuẩn 12 món -> mặc định 15 ly/ngày
    est_map = {
        e.ma_mon: float(e.so_ly_moi_ngay)
        for e in db.query(UocLuongBanHang).filter(UocLuongBanHang.so_ly_moi_ngay > 0).all()
    }
    seed_base_map = {int(m["ma_mon"]): float(m.get("so_ly_co_ban", 20)) for m in DANH_SACH_THUC_DON_CHUAN}

    rng = random.Random(int(target_date.strftime("%Y%m%d")))
    dow_factor = HE_SO_THU_TRONG_TUAN.get(target_date.weekday(), 1.0)
    month_factor = HE_SO_MUA_VU_THANG.get(target_date.month, 1.0)

    # Phân bổ số ly từng món theo 3 ca (SANG / CHIEU / TOI)
    items_by_shift: Dict[str, List[MonBanDauVao]] = {"SANG": [], "CHIEU": [], "TOI": []}
    for mon in active_menu:
        base_cups = est_map.get(mon.ma_mon) or seed_base_map.get(mon.ma_mon) or 15.0
        daily_noise = rng.uniform(0.85, 1.15)
        daily_total = max(3, int(round(base_cups * dow_factor * month_factor * daily_noise)))

        remaining = daily_total
        for idx, (ca, ratio) in enumerate(TY_LE_CA_BAN):
            if idx == len(TY_LE_CA_BAN) - 1:
                qty = remaining
            else:
                shift_noise = rng.uniform(0.85, 1.15)
                qty = max(1, min(remaining - (len(TY_LE_CA_BAN) - 1 - idx), int(round(daily_total * ratio * shift_noise))))
                remaining -= qty
            if qty > 0:
                items_by_shift[ca].append(MonBanDauVao(ma_mon=mon.ma_mon, so_luong_ly=float(qty)))

    so_phieu = 0
    tong_so_ly = 0.0
    tong_doanh_thu = 0.0
    nl_da_tru = set()

    for ca, _ in TY_LE_CA_BAN:
        ds_mon = items_by_shift[ca]
        if not ds_mon:
            continue
        ma_hd = _ma_hoa_don_tu_dong(target_date, ca)
        try:
            kq = ghi_nhan_hoa_don_pos_va_tru_kho(
                db,
                YeuCauTaoHoaDonPos(
                    ma_hoa_don_pos=ma_hd,
                    ngay_ban=target_date,
                    ca_ban=ca,
                    danh_sach_mon_ban=ds_mon,
                ),
            )
            so_phieu += 1
            tong_so_ly += float(kq.tong_so_ly_ban or 0.0)
            tong_doanh_thu += float(kq.tong_doanh_thu_du_kien or 0.0)
            for nl in kq.danh_sach_nguyen_lieu_tieu_hao:
                nl_da_tru.add(nl.ma_nguyen_lieu)
        except DuplicatePosInvoiceError:
            continue

    so_ngay, che_do = _tong_hop_so_ngay_toan_quan(db)
    if lam_moi_du_bao and so_phieu > 0:
        try:
            if so_ngay >= SO_NGAY_CAN_ML:
                kiem_tra_va_lam_moi_du_bao_ai(db, tu_dong_huan_luyen_lai=True)
            else:
                cap_nhat_du_bao_uoc_luong_cho_nguyen_lieu_moi(db)
        except Exception:
            pass

    return {
        "ngay": target_date.isoformat(),
        "da_sinh_moi": so_phieu > 0,
        "so_phieu": so_phieu,
        "tong_so_ly": round(tong_so_ly, 2),
        "tong_doanh_thu": round(tong_doanh_thu, 0),
        "so_nguyen_lieu_da_tru": len(nl_da_tru),
        "so_ngay_du_lieu": so_ngay,
        "so_ngay_can": SO_NGAY_CAN_ML,
        "che_do_du_bao": che_do,
        "thong_bao": (
            f"Đã sinh dữ liệu ngày {target_date.strftime('%d/%m/%Y')}: {so_phieu} phiếu (3 ca), "
            f"{int(round(tong_so_ly))} ly, doanh thu {int(round(tong_doanh_thu)):,} ₫, "
            f"đã trừ kho {len(nl_da_tru)} nguyên liệu theo FEFO."
        ).replace(",", "."),
    }


def sinh_du_lieu_ban_hang_7_ngay_tu_chu_nhat(
    db: Session,
    ngay_tham_chieu: Optional[date] = None,
    bo_qua_neu_da_co: bool = True,
    lam_moi_du_bao: bool = True,
) -> Dict[str, Any]:
    """
    Sinh bù đầy đủ 7 ngày dữ liệu bán hàng liên tiếp tính từ Chủ nhật (CN -> T7).
    Ngày nào đã có dữ liệu sẽ tự động bỏ qua để không ghi trùng và không trừ kho hai lần.
    """
    tu_ngay, den_ngay = tinh_khoang_7_ngay_tu_chu_nhat(ngay_tham_chieu)
    ket_qua_tung_ngay: List[Dict[str, Any]] = []
    so_ngay_sinh_moi = 0
    tong_phieu = 0
    tong_ly = 0.0
    tong_doanh_thu = 0.0

    for offset in range(7):
        cur_day = tu_ngay + timedelta(days=offset)
        kq = sinh_du_lieu_ban_hang_hang_ngay(
            db=db,
            ngay=cur_day,
            bo_qua_neu_da_co=bo_qua_neu_da_co,
            lam_moi_du_bao=False,
        )
        ket_qua_tung_ngay.append(kq)
        if kq["da_sinh_moi"]:
            so_ngay_sinh_moi += 1
            tong_phieu += int(kq["so_phieu"])
            tong_ly += float(kq["tong_so_ly"])
            tong_doanh_thu += float(kq["tong_doanh_thu"])

    so_ngay, che_do = _tong_hop_so_ngay_toan_quan(db)
    if lam_moi_du_bao and so_ngay_sinh_moi > 0:
        try:
            if so_ngay >= SO_NGAY_CAN_ML:
                kiem_tra_va_lam_moi_du_bao_ai(db, tu_dong_huan_luyen_lai=True)
            else:
                cap_nhat_du_bao_uoc_luong_cho_nguyen_lieu_moi(db)
        except Exception:
            pass

    if so_ngay_sinh_moi > 0:
        msg = (
            f"Đã sinh bù {so_ngay_sinh_moi}/7 ngày (CN {tu_ngay.strftime('%d/%m')} → T7 {den_ngay.strftime('%d/%m')}): "
            f"{tong_phieu} phiếu, {int(round(tong_ly))} ly, doanh thu {int(round(tong_doanh_thu)):,} ₫."
        ).replace(",", ".")
    else:
        msg = f"Cả 7 ngày từ CN {tu_ngay.strftime('%d/%m')} đến T7 {den_ngay.strftime('%d/%m')} đã có đủ dữ liệu bán hàng."

    return {
        "tu_ngay": tu_ngay.isoformat(),
        "den_ngay": den_ngay.isoformat(),
        "so_ngay_sinh_moi": so_ngay_sinh_moi,
        "tong_so_phieu": tong_phieu,
        "tong_so_ly": round(tong_ly, 2),
        "tong_doanh_thu": round(tong_doanh_thu, 0),
        "so_ngay_du_lieu": so_ngay,
        "so_ngay_can": SO_NGAY_CAN_ML,
        "che_do_du_bao": che_do,
        "chi_tiet_tung_ngay": ket_qua_tung_ngay,
        "thong_bao": msg,
    }


def lay_trang_thai_sinh_du_lieu(db: Session) -> Dict[str, Any]:
    """Lấy trạng thái cấu hình tự động sinh dữ liệu hằng ngày và ngày dữ liệu mới nhất."""
    today = date.today()
    latest_pos_date = db.query(func.max(LichSuBanHang.ngay_ban)).scalar()
    latest_ts_date = db.query(func.max(TieuHaoNguyenLieuNgay.ngay)).scalar()
    so_ngay, che_do = _tong_hop_so_ngay_toan_quan(db)

    return {
        "tu_dong_bat": settings.DAILY_DATA_SIMULATION_ENABLED,
        "gio_chay_hang_ngay": settings.DAILY_DATA_SIMULATION_HOUR,
        "scheduler_bat": settings.SCHEDULER_ENABLED,
        "da_co_du_lieu_hom_nay": _da_sinh_du_lieu_ngay(db, today, kiem_tra_moi_hoa_don=True),
        "ngay_ban_gan_nhat": latest_pos_date.isoformat() if latest_pos_date else None,
        "ngay_tieu_hao_gan_nhat": latest_ts_date.isoformat() if latest_ts_date else None,
        "so_ngay_du_lieu": so_ngay,
        "so_ngay_can": SO_NGAY_CAN_ML,
        "che_do_du_bao": che_do,
        "hom_nay": today.isoformat(),
    }
