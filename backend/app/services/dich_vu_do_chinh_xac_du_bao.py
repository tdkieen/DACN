"""
Cải thiện số 4: Đo độ chính xác dự báo so với số bán thực tế (MAPE) ngay trên Dashboard.

Ý tưởng: chứng minh bằng số liệu rằng dự báo AI có ích hơn cách tính tay trên Excel.
- "Thực tế" lấy từ bảng `tieu_hao_nguyen_lieu_ngay` (số bán POS đã bóc tách định mức BOM).
- "Dự báo AI" lấy từ bảng `lich_su_du_bao` (bản dự báo đã lập TRƯỚC ngày đó, không nhìn trước số liệu).
- "Cách cũ" là trung bình 7 ngày gần nhất, đúng kiểu người dùng hay tự tính bằng hàm AVERAGE trên Excel.

Hai nguồn đối chiếu:
1. THUC_TE: đủ >= 7 ngày có bản dự báo đã lưu và có số bán thật -> so sánh trực tiếp.
2. KIEM_DINH_LUI (backtest): hệ thống mới chạy, chưa đủ lịch sử dự báo -> dùng đúng mô hình và tham số
   đã chọn ở lần huấn luyện gần nhất, giả lập "đứng ở mỗi mốc 7 ngày trong quá khứ và dự báo 7 ngày kế tiếp"
   (rolling-origin, chỉ dùng dữ liệu trước mốc). Kết quả này được ghi rõ nguồn trên giao diện.

Công thức: MAPE = trung bình |thực tế - dự báo| / thực tế x 100% (bỏ qua ngày thực tế = 0).
Thang xếp loại theo Lewis (1982): < 10% Rất tốt, 10-20% Tốt, 20-50% Chấp nhận được, > 50% Chưa đạt.
"""

from __future__ import annotations

import json
from collections import defaultdict
from datetime import date, timedelta
from typing import Callable, Dict, List, Optional, Tuple

from sqlalchemy import func
from sqlalchemy.orm import Session

from app.models.forecast import KetQuaDanhGiaMoHinh, LanChayMoHinh, LichSuDuBao
from app.models.ingredient import Ingredient
from app.models.recipe import TieuHaoNguyenLieuNgay
from app.schemas.do_chinh_xac import (
    DiemDoChinhXacTheoNgayOut,
    DiemDoiChieuChiTietOut,
    DoChinhXacDuBaoOut,
    DoChinhXacNguyenLieuOut,
)
from app.services.dich_vu_du_bao_ai import (
    SO_NGAY_CAN_ML,
    _chay_danh_gia_rolling_7_ngay,
    _chuan_hoa_chuoi_nguyen_lieu,
    _du_bao_baseline_ma7,
    _du_bao_holt_winters_seasonal,
    _huan_luyen_va_du_bao_fourier_ridge,
)

SO_NGAY_TOI_THIEU_THUC_TE = 7
NHAN_THU = ["T2", "T3", "T4", "T5", "T6", "T7", "CN"]
THAM_SO_HW_MAC_DINH = {"alpha": 0.20, "beta": 0.03, "gamma": 0.25, "phi": 0.90}

NGUON_MO_TA = {
    "THUC_TE": "So bản dự báo hệ thống đã lập trước đó với số bán thực tế của từng ngày.",
    "KIEM_DINH_LUI": (
        "Hệ thống chưa lưu đủ 7 ngày dự báo nên đang kiểm định lùi: dùng đúng mô hình đã chọn, "
        "đứng ở từng mốc trong quá khứ dự báo 7 ngày kế tiếp rồi so với số bán thật."
    ),
    "CHUA_DU_DU_LIEU": "Chưa có đủ số bán thực tế để đánh giá. Hãy nhập bán hàng vài ngày rồi xem lại.",
}


def _xep_loai(mape: float) -> str:
    if mape < 10:
        return "Rất tốt"
    if mape < 20:
        return "Tốt"
    if mape < 50:
        return "Chấp nhận được"
    return "Chưa đạt"


def _ape(thuc_te: float, du_bao: float) -> Optional[float]:
    if thuc_te <= 1e-6:
        return None
    return abs(thuc_te - du_bao) / thuc_te * 100.0


def _tb(values: List[float]) -> float:
    return sum(values) / len(values) if values else 0.0


def _nhan_ngay(d: date) -> str:
    return f"{NHAN_THU[d.weekday()]} {d.strftime('%d/%m')}"


def _nhan_xet_do_lech(do_lech_pct: float) -> str:
    if abs(do_lech_pct) <= 5:
        return "Sát thực tế"
    if do_lech_pct > 0:
        return f"Dự báo cao hơn thực tế {abs(do_lech_pct):.0f}% (dễ mua dư)".replace(".", ",")
    return f"Dự báo thấp hơn thực tế {abs(do_lech_pct):.0f}% (dễ thiếu hàng)".replace(".", ",")


def _tham_so_mo_hinh_tot_nhat(db: Session) -> Dict[int, Tuple[str, Dict]]:
    """Đọc mô hình thắng cuộc và tham số tối ưu của từng nguyên liệu ở lần huấn luyện gần nhất."""
    lan_moi_nhat = db.query(func.max(LanChayMoHinh.ma_lan_huan_luyen)).scalar()
    if not lan_moi_nhat:
        return {}
    rows = (
        db.query(KetQuaDanhGiaMoHinh)
        .filter(
            KetQuaDanhGiaMoHinh.ma_lan_huan_luyen == lan_moi_nhat,
            KetQuaDanhGiaMoHinh.la_mo_hinh_tot_nhat == True,  # noqa: E712
        )
        .all()
    )
    ket_qua: Dict[int, Tuple[str, Dict]] = {}
    for r in rows:
        try:
            params = json.loads(r.tham_so_toi_uu or "{}")
        except (TypeError, ValueError):
            params = {}
        ket_qua[r.ma_nguyen_lieu] = (r.ten_mo_hinh, params)
    return ket_qua


def _tao_ham_du_bao(ten_mo_hinh: str, params: Dict) -> Callable:
    """Dựng lại hàm dự báo đúng như mô hình đã chọn (không tinh chỉnh lại để tránh nhìn trước dữ liệu)."""
    hw = params.get("hw") if ten_mo_hinh == "Ensemble_HW_Ridge" else params
    hw = {k: float((hw or {}).get(k, v)) for k, v in THAM_SO_HW_MAC_DINH.items()}
    lam = float(params.get("ridge_lambda", params.get("l2_lambda", 5.0)) or 5.0)
    w = float(params.get("weight_hw", 0.5) or 0.5)

    def du_bao_hw(hd, hv, h):
        return _du_bao_holt_winters_seasonal(hv, h, **hw)

    def du_bao_ridge(hd, hv, h):
        return _huan_luyen_va_du_bao_fourier_ridge(hd, hv, h, l2_lambda=lam)

    if ten_mo_hinh == "Fourier_Ridge_ML":
        return du_bao_ridge
    if ten_mo_hinh == "Ensemble_HW_Ridge":
        return lambda hd, hv, h: [w * a + (1.0 - w) * b for a, b in zip(du_bao_hw(hd, hv, h), du_bao_ridge(hd, hv, h))]
    return du_bao_hw


def _doi_chieu_thuc_te(
    db: Session,
    chuoi: Dict[int, Tuple[List[date], List[float]]],
    tu_ngay: date,
    den_ngay: date,
) -> Dict[int, List[Tuple[date, float, float, float, str]]]:
    """Ghép bản dự báo đã lưu (lập trước ngày được dự báo) với số bán thật. Trả về (ngày, thực tế, AI, cách cũ, phương pháp)."""
    rows = (
        db.query(LichSuDuBao)
        .filter(
            LichSuDuBao.ngay_du_bao >= tu_ngay,
            LichSuDuBao.ngay_du_bao <= den_ngay,
            LichSuDuBao.ngay_lap < LichSuDuBao.ngay_du_bao,
            LichSuDuBao.ma_nguyen_lieu.in_(list(chuoi.keys())),
        )
        .all()
    )
    moi_nhat: Dict[Tuple[int, date], LichSuDuBao] = {}
    for r in rows:
        key = (r.ma_nguyen_lieu, r.ngay_du_bao)
        if key not in moi_nhat or r.ngay_lap > moi_nhat[key].ngay_lap:
            moi_nhat[key] = r

    ket_qua: Dict[int, List[Tuple[date, float, float, float, str]]] = defaultdict(list)
    for (ma_nl, ngay), r in sorted(moi_nhat.items(), key=lambda kv: (kv[0][0], kv[0][1])):
        dates, values = chuoi[ma_nl]
        idx_map = {d: i for i, d in enumerate(dates)}
        if ngay not in idx_map:
            continue
        thuc_te = values[idx_map[ngay]]
        # Cách cũ: trung bình 7 ngày có số liệu ngay trước ngày lập dự báo (cùng lượng thông tin với AI)
        lich_su = [v for d, v in zip(dates, values) if d < r.ngay_lap][-7:]
        if not lich_su:
            continue
        cach_cu = _du_bao_baseline_ma7(lich_su, 1)[0]
        ket_qua[ma_nl].append((ngay, thuc_te, float(r.so_luong_du_bao), cach_cu, r.phuong_phap or ""))
    return ket_qua


def _kiem_dinh_lui(
    db: Session,
    chuoi: Dict[int, Tuple[List[date], List[float]]],
    tu_ngay: date,
    den_ngay: date,
) -> Dict[int, List[Tuple[date, float, float, float, str]]]:
    """Backtest rolling-origin 7 ngày trên khoảng [tu_ngay, den_ngay] bằng đúng mô hình đã chọn."""
    mo_hinh = _tham_so_mo_hinh_tot_nhat(db)
    ket_qua: Dict[int, List[Tuple[date, float, float, float, str]]] = {}
    for ma_nl, (dates, values) in chuoi.items():
        if not dates:
            continue
        idx_map = {d: i for i, d in enumerate(dates)}
        start_idx = idx_map.get(tu_ngay)
        end_idx = idx_map.get(den_ngay)
        if start_idx is None or end_idx is None or start_idx < SO_NGAY_CAN_ML:
            continue
        ten, params = mo_hinh.get(ma_nl, ("HoltWinters_Seasonal", {}))
        fn = _tao_ham_du_bao(ten, params)
        d_eval, y, preds, _ = _chay_danh_gia_rolling_7_ngay(dates, values, start_idx, end_idx + 1, fn)
        _, _, base, _ = _chay_danh_gia_rolling_7_ngay(
            dates, values, start_idx, end_idx + 1, lambda hd, hv, h: _du_bao_baseline_ma7(hv, h)
        )
        ket_qua[ma_nl] = [(d, yt, max(0.0, p), b, ten) for d, yt, p, b in zip(d_eval, y, preds, base)]
    return ket_qua


def tinh_do_chinh_xac_du_bao(
    db: Session,
    so_ngay: int = 28,
    ma_nguyen_lieu: Optional[int] = None,
    nguon: Optional[str] = None,
) -> DoChinhXacDuBaoOut:
    """
    Tính độ chính xác dự báo trong `so_ngay` ngày gần nhất đã có số bán.
    `nguon` để trống: tự chọn THUC_TE nếu đủ dữ liệu, ngược lại KIEM_DINH_LUI.
    """
    so_ngay = max(7, min(int(so_ngay or 28), 90))
    hom_nay = date.today()
    den_ngay = db.query(func.max(TieuHaoNguyenLieuNgay.ngay)).filter(TieuHaoNguyenLieuNgay.ngay < hom_nay).scalar()
    if not den_ngay:
        return DoChinhXacDuBaoOut(nguon="CHUA_DU_DU_LIEU", nguon_mo_ta=NGUON_MO_TA["CHUA_DU_DU_LIEU"])
    tu_ngay = den_ngay - timedelta(days=so_ngay - 1)

    ingredients = {
        i.ma_nguyen_lieu: i
        for i in db.query(Ingredient).filter(Ingredient.trang_thai == True).all()  # noqa: E712
    }
    records = (
        db.query(TieuHaoNguyenLieuNgay)
        .filter(
            TieuHaoNguyenLieuNgay.ma_nguyen_lieu.in_(list(ingredients.keys())),
            TieuHaoNguyenLieuNgay.ngay <= den_ngay,
        )
        .all()
    )
    theo_nl: Dict[int, List[TieuHaoNguyenLieuNgay]] = defaultdict(list)
    for r in records:
        theo_nl[r.ma_nguyen_lieu].append(r)
    chuoi: Dict[int, Tuple[List[date], List[float]]] = {}
    for ma_nl, rs in theo_nl.items():
        dates, values, _ = _chuan_hoa_chuoi_nguyen_lieu(rs)
        if dates:
            chuoi[ma_nl] = (dates, values)

    du_lieu: Dict[int, List[Tuple[date, float, float, float, str]]] = {}
    nguon_dung = "CHUA_DU_DU_LIEU"
    if nguon in (None, "", "THUC_TE"):
        thuc_te = _doi_chieu_thuc_te(db, chuoi, tu_ngay, den_ngay)
        so_ngay_co = len({d for pts in thuc_te.values() for d, *_ in pts})
        if so_ngay_co >= SO_NGAY_TOI_THIEU_THUC_TE or (nguon == "THUC_TE" and thuc_te):
            du_lieu, nguon_dung = thuc_te, "THUC_TE"
    if nguon_dung == "CHUA_DU_DU_LIEU" and nguon in (None, "", "KIEM_DINH_LUI"):
        backtest = _kiem_dinh_lui(db, chuoi, tu_ngay, den_ngay)
        if backtest:
            du_lieu, nguon_dung = backtest, "KIEM_DINH_LUI"

    if not du_lieu:
        return DoChinhXacDuBaoOut(
            nguon="CHUA_DU_DU_LIEU",
            nguon_mo_ta=NGUON_MO_TA["CHUA_DU_DU_LIEU"],
            tu_ngay=tu_ngay,
            den_ngay=den_ngay,
        )

    theo_nguyen_lieu: List[DoChinhXacNguyenLieuOut] = []
    ape_theo_ngay: Dict[date, Tuple[List[float], List[float]]] = defaultdict(lambda: ([], []))
    for ma_nl, pts in du_lieu.items():
        ing = ingredients.get(ma_nl)
        if not ing or not pts:
            continue
        ape_ai, ape_cu = [], []
        for d, yt, p, b, _ in pts:
            a1, a2 = _ape(yt, p), _ape(yt, b)
            if a1 is None or a2 is None:
                continue
            ape_ai.append(a1)
            ape_cu.append(a2)
            ape_theo_ngay[d][0].append(a1)
            ape_theo_ngay[d][1].append(a2)
        if not ape_ai:
            continue
        tong_tt = sum(yt for _, yt, *_ in pts)
        tong_db = sum(p for _, _, p, *_ in pts)
        mape = _tb(ape_ai)
        do_lech = (tong_db - tong_tt) / tong_tt * 100.0 if tong_tt > 1e-6 else 0.0
        theo_nguyen_lieu.append(
            DoChinhXacNguyenLieuOut(
                ma_nguyen_lieu=ma_nl,
                ten_nguyen_lieu=ing.ten_nguyen_lieu,
                don_vi_tinh=ing.don_vi_tinh,
                phuong_phap=pts[-1][4] or "",
                so_ngay_doi_chieu=len(ape_ai),
                tong_thuc_te=round(tong_tt, 3),
                tong_du_bao=round(tong_db, 3),
                mae=round(_tb([abs(yt - p) for _, yt, p, *_ in pts]), 3),
                mape=round(mape, 2),
                mape_cach_cu=round(_tb(ape_cu), 2),
                do_chinh_xac_pct=round(max(0.0, 100.0 - mape), 1),
                do_lech_pct=round(do_lech, 1),
                nhan_xet=_nhan_xet_do_lech(do_lech),
                xep_loai=_xep_loai(mape),
            )
        )

    if not theo_nguyen_lieu:
        return DoChinhXacDuBaoOut(
            nguon="CHUA_DU_DU_LIEU",
            nguon_mo_ta=NGUON_MO_TA["CHUA_DU_DU_LIEU"],
            tu_ngay=tu_ngay,
            den_ngay=den_ngay,
        )

    theo_nguyen_lieu.sort(key=lambda r: r.mape, reverse=True)
    theo_ngay = [
        DiemDoChinhXacTheoNgayOut(
            ngay=d,
            nhan_ngay=_nhan_ngay(d),
            so_nguyen_lieu=len(ai),
            mape_ai=round(_tb(ai), 2),
            mape_cach_cu=round(_tb(cu), 2),
            do_chinh_xac_ai=round(max(0.0, 100.0 - _tb(ai)), 1),
        )
        for d, (ai, cu) in sorted(ape_theo_ngay.items())
    ]

    mape_tb = _tb([r.mape for r in theo_nguyen_lieu])
    mape_cu_tb = _tb([r.mape_cach_cu for r in theo_nguyen_lieu])
    muc_giam = (mape_cu_tb - mape_tb) / mape_cu_tb * 100.0 if mape_cu_tb > 1e-6 else 0.0
    so_ngay_doi_chieu = len(theo_ngay)

    def vn(x: float) -> str:
        return f"{x:.1f}".replace(".", ",")

    tom_tat = (
        f"Trong {so_ngay_doi_chieu} ngày gần nhất, dự báo AI lệch trung bình {vn(mape_tb)}% so với số bán thực tế "
        f"(chính xác {vn(max(0.0, 100 - mape_tb))}%, xếp loại {_xep_loai(mape_tb).lower()}). "
    )
    if muc_giam > 0:
        tom_tat += (
            f"Nếu tự tính trung bình 7 ngày như trên Excel thì lệch {vn(mape_cu_tb)}%, "
            f"tức AI giảm được {vn(muc_giam)}% sai số."
        )
    else:
        tom_tat += (
            f"Cách tính trung bình 7 ngày kiểu Excel lệch {vn(mape_cu_tb)}%, nên cần huấn luyện lại mô hình với dữ liệu mới."
        )

    chi_tiet: List[DiemDoiChieuChiTietOut] = []
    ma_chi_tiet = ma_nguyen_lieu if ma_nguyen_lieu in du_lieu else (theo_nguyen_lieu[0].ma_nguyen_lieu if ma_nguyen_lieu is None else None)
    if ma_chi_tiet is not None:
        for d, yt, p, b, _ in du_lieu[ma_chi_tiet]:
            a = _ape(yt, p)
            chi_tiet.append(
                DiemDoiChieuChiTietOut(
                    ngay=d,
                    nhan_ngay=_nhan_ngay(d),
                    thuc_te=round(yt, 3),
                    du_bao_ai=round(p, 3),
                    du_bao_cach_cu=round(b, 3),
                    sai_so_pct=round(a, 1) if a is not None else 0.0,
                )
            )

    return DoChinhXacDuBaoOut(
        nguon=nguon_dung,
        nguon_mo_ta=NGUON_MO_TA[nguon_dung],
        tu_ngay=theo_ngay[0].ngay if theo_ngay else tu_ngay,
        den_ngay=theo_ngay[-1].ngay if theo_ngay else den_ngay,
        so_ngay_doi_chieu=so_ngay_doi_chieu,
        so_nguyen_lieu=len(theo_nguyen_lieu),
        mape_tb=round(mape_tb, 2),
        mape_cach_cu_tb=round(mape_cu_tb, 2),
        do_chinh_xac_pct=round(max(0.0, 100.0 - mape_tb), 1),
        muc_giam_sai_so_pct=round(muc_giam, 1),
        xep_loai=_xep_loai(mape_tb),
        tom_tat=tom_tat,
        theo_ngay=theo_ngay,
        theo_nguyen_lieu=theo_nguyen_lieu,
        ma_nguyen_lieu_chi_tiet=ma_chi_tiet,
        chi_tiet=chi_tiet,
    )
