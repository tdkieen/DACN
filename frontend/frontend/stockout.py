"""Dự đoán ngày hết hàng & kế hoạch chuẩn bị trước N ngày (mặc định 5 ngày).

Gọi API Backend:
    GET {API_BASE}/bo-sung/du-bao-het-hang?so_ngay_chuan_bi=5

Khi Backend chưa có endpoint (404), tự tính dự phòng cục bộ từ /ingredients,
/dashboard/forecast-summary và /suppliers theo đúng công thức để giao diện luôn chạy ổn định.
"""

from __future__ import annotations

import math
import os
import typing
from datetime import date, datetime, timedelta

from frontend import glossary as gl
from frontend import replenishment as rp

Row = dict[str, typing.Any]

STOCKOUT_PATH = os.getenv("STOCKOUT_PATH", "/bo-sung/du-bao-het-hang")
DEFAULT_PREP_DAYS = 5
PREP_DAY_OPTIONS = [3, 5, 7, 10]

WEEKDAY_FULL = ["Thứ Hai", "Thứ Ba", "Thứ Tư", "Thứ Năm", "Thứ Sáu", "Thứ Bảy", "Chủ Nhật"]

URGENCY_PRIORITY = {
    "DA_HET": 0,
    "KHAN_CAP": 1,
    "CAN_CHUAN_BI": 2,
    "SAP_CHUAN_BI": 3,
    "AN_TOAN": 4,
    "CHUA_CO_DU_LIEU": 5,
}

STEP_STATUS_LABELS: dict[str, tuple[str, str]] = {
    "QUA_HAN": ("Đã qua mốc · Làm ngay", "danger"),
    "THUC_HIEN_NGAY": ("Thực hiện hôm nay", "warning"),
    "SAP_TOI": ("Sắp tới", "info"),
    "DU_KIEN": ("Dự kiến", "neutral"),
}


def _f(v: typing.Any) -> float:
    try:
        return float(v or 0)
    except (TypeError, ValueError):
        return 0.0


def _vn(v: typing.Any, decimals: int = 2) -> str:
    x = round(_f(v), decimals)
    s = f"{x:,.{decimals}f}"
    if decimals:
        s = s.rstrip("0").rstrip(".")
    return s.replace(",", "_").replace(".", ",").replace("_", ".")


def _money(v: typing.Any) -> str:
    return _vn(round(_f(v)), 0) + " ₫"


def _parse_date(val: typing.Any) -> date | None:
    if isinstance(val, datetime):
        return val.date()
    if isinstance(val, date):
        return val
    if not val:
        return None
    try:
        return date.fromisoformat(str(val)[:10])
    except ValueError:
        return None


def _fmt_date(d: date | None) -> str:
    return d.strftime("%d/%m/%Y") if d else "—"


def _fmt_date_short(d: date | None) -> str:
    return d.strftime("%d/%m") if d else "—"


def _fmt_date_weekday(d: date | None) -> str:
    if not d:
        return "Chưa dự đoán được"
    return f"{WEEKDAY_FULL[d.weekday()]}, {d.strftime('%d/%m/%Y')}"


def _short_name(name: str) -> str:
    words = str(name or "").split()
    return " ".join(words[:4]) if len(words) > 4 else str(name or "")


def urgency_meta(code: str, prep_days: int = DEFAULT_PREP_DAYS) -> tuple[str, str]:
    mapping = {
        "DA_HET": ("Đã hết hàng", "danger"),
        "KHAN_CAP": ("Khẩn cấp", "danger"),
        "CAN_CHUAN_BI": (f"Chuẩn bị ngay (≤ {prep_days} ngày)", "warning"),
        "SAP_CHUAN_BI": ("Sắp tới mốc chuẩn bị", "info"),
        "AN_TOAN": ("An toàn", "success"),
        "CHUA_CO_DU_LIEU": ("Chưa có dữ liệu", "neutral"),
    }
    return mapping.get(code, ("An toàn", "neutral"))


# ==========================================
# DỮ LIỆU MẪU (DEMO KHI OFFLINE)
# ==========================================

def build_mock_stockout(prep_days: int = DEFAULT_PREP_DAYS, today: date | None = None) -> Row:
    base = today or date.today()

    def _d(offset: int) -> str:
        return (base + timedelta(days=offset)).isoformat()

    items: list[Row] = [
        {
            "ma_nguyen_lieu": 3,
            "ten_nguyen_lieu": "Sữa tươi tiệt trùng Barista 1L",
            "danh_muc": "Sữa & Kem",
            "don_vi_tinh": "hộp",
            "ton_kho_hien_tai": 18,
            "hang_dang_ve": 0,
            "ngay_hang_ve_du_kien": None,
            "so_luong_dang_cho_duyet": 0,
            "nhu_cau_tb_ngay": 28.5,
            "nhu_cau_du_bao_7ngay": 199,
            "mo_hinh_du_bao": "HoltWinters_Seasonal",
            "do_tin_cay_du_bao_pct": 94.2,
            "thoi_gian_giao_hang": 1,
            "muc_ton_an_toan": 25,
            "diem_dat_hang_lai_rop": 53.5,
            "so_ngay_con_lai_ton_kho": 0.6,
            "ngay_het_hang_ton_kho": _d(1),
            "so_ngay_con_lai": 0.6,
            "ngay_du_kien_het_hang": _d(1),
            "so_ngay_chuan_bi_truoc": prep_days,
            "ngay_bat_dau_chuan_bi": _d(1 - prep_days),
            "ngay_han_chot_dat_hang": _d(0),
            "so_ngay_den_moc_chuan_bi": 1 - prep_days,
            "trong_cua_so_chuan_bi": True,
            "muc_do_khan_cap": "KHAN_CAP",
            "so_luong_de_xuat_chuan_bi": 206,
            "da_lam_tron_moq": False,
            "thanh_tien_du_kien": 6798000,
            "nha_cung_cap_chon": {
                "ma_nha_cung_cap": 2,
                "ten_nha_cung_cap": "Đại lý Phân phối Sữa Horeca Sài Gòn",
                "don_gia": 33000,
                "thoi_gian_giao_hang": 1,
                "so_luong_dat_toi_thieu": 12,
                "diem_tong_hop_mcdm": 98.5,
            },
            "mon_bi_anh_huong": ["Bạc Xỉu", "Latte Nóng/Đá", "Cappuccino", "Matcha Latte"],
            "canh_bao_lo_sap_het_han": None,
            "canh_bao_trung_don": None,
            "tom_tat_huong_chuan_bi": f"Quá mốc chuẩn bị {prep_days} ngày (chỉ còn ~0,6 ngày). Chốt đặt ngay 206 hộp từ Đại lý Phân phối Sữa Horeca Sài Gòn hôm nay.",
            "cac_buoc_chuan_bi": [
                {"moc_ngay": _d(1 - prep_days), "moc_truoc_het_ngay": prep_days, "nhan_moc": f"Trước {prep_days} ngày · {_fmt_date_short(base + timedelta(days=1 - prep_days))}", "tieu_de": "Kiểm tra tồn khẩn & rà soát nguồn nhập ngay", "chi_tiet": "Tồn kho chỉ còn 18 hộp trong khi tốc độ dùng TB 28,5 hộp/ngày.", "trang_thai": "QUA_HAN"},
                {"moc_ngay": _d(0), "moc_truoc_het_ngay": 1, "nhan_moc": f"Hạn chót đặt · {_fmt_date_short(base)}", "tieu_de": "Chốt gửi đơn cho NCC (giao 1 ngày)", "chi_tiet": "Gửi đơn 206 hộp cho Đại lý Phân phối Sữa Horeca Sài Gòn ngay hôm nay.", "trang_thai": "THUC_HIEN_NGAY"},
            ],
            "du_lieu_ton_du_kien_ngay": [
                {"ngay": _d(0), "nhan_ngay": "Hôm nay", "tieu_hao_du_kien": 0, "hang_ve_du_kien": 0, "ton_cuoi_ngay": 18, "diem_rop": 53.5},
                {"ngay": _d(1), "nhan_ngay": _fmt_date_short(base + timedelta(days=1)), "tieu_hao_du_kien": 28.5, "hang_ve_du_kien": 0, "ton_cuoi_ngay": 0, "diem_rop": 53.5},
            ],
        },
        {
            "ma_nguyen_lieu": 1,
            "ten_nguyen_lieu": "Hạt cà phê Robusta Buôn Ma Thuột",
            "danh_muc": "Cà phê",
            "don_vi_tinh": "kg",
            "ton_kho_hien_tai": 21.0,
            "hang_dang_ve": 0,
            "ngay_hang_ve_du_kien": None,
            "so_luong_dang_cho_duyet": 0,
            "nhu_cau_tb_ngay": 5.2,
            "nhu_cau_du_bao_7ngay": 36.4,
            "mo_hinh_du_bao": "HoltWinters_Seasonal",
            "do_tin_cay_du_bao_pct": 93.5,
            "thoi_gian_giao_hang": 2,
            "muc_ton_an_toan": 15.0,
            "diem_dat_hang_lai_rop": 25.4,
            "so_ngay_con_lai_ton_kho": 4.0,
            "ngay_het_hang_ton_kho": _d(4),
            "so_ngay_con_lai": 4.0,
            "ngay_du_kien_het_hang": _d(4),
            "so_ngay_chuan_bi_truoc": prep_days,
            "ngay_bat_dau_chuan_bi": _d(4 - prep_days),
            "ngay_han_chot_dat_hang": _d(2),
            "so_ngay_den_moc_chuan_bi": 4 - prep_days,
            "trong_cua_so_chuan_bi": True,
            "muc_do_khan_cap": "CAN_CHUAN_BI",
            "so_luong_de_xuat_chuan_bi": 31.0,
            "da_lam_tron_moq": False,
            "thanh_tien_du_kien": 4495000,
            "nha_cung_cap_chon": {
                "ma_nha_cung_cap": 1,
                "ten_nha_cung_cap": "Công ty Cà phê Nguyên Chất Đắk Lắk",
                "don_gia": 145000,
                "thoi_gian_giao_hang": 2,
                "so_luong_dat_toi_thieu": 10,
                "diem_tong_hop_mcdm": 95.3,
            },
            "mon_bi_anh_huong": ["Cà phê Đen Đá", "Cà phê Sữa Đá", "Bạc Xỉu"],
            "canh_bao_lo_sap_het_han": None,
            "canh_bao_trung_don": None,
            "tom_tat_huong_chuan_bi": f"Đang trong mốc chuẩn bị {prep_days} ngày (hết dự kiến {_fmt_date_short(base + timedelta(days=4))}). Lập phiếu 31 kg và gửi đơn chậm nhất {_fmt_date_short(base + timedelta(days=2))}.",
            "cac_buoc_chuan_bi": [
                {"moc_ngay": _d(4 - prep_days), "moc_truoc_het_ngay": prep_days, "nhan_moc": f"Trước {prep_days} ngày · {_fmt_date_short(base + timedelta(days=4 - prep_days))}", "tieu_de": "Kiểm kê tồn thực tế & rà soát nguồn cung", "chi_tiet": "Kiểm tra tồn thực tế 21 kg và đối chiếu dự báo 7 ngày tới (36,4 kg).", "trang_thai": "QUA_HAN" if 4 - prep_days < 0 else "THUC_HIEN_NGAY"},
                {"moc_ngay": _d(2), "moc_truoc_het_ngay": 2, "nhan_moc": f"Hạn chót đặt · {_fmt_date_short(base + timedelta(days=2))}", "tieu_de": "Hạn chót gửi đơn cho NCC (giao 2 ngày)", "chi_tiet": "Chậm nhất ngày hạn chót gửi đơn 31 kg cho Công ty Cà phê Nguyên Chất Đắk Lắk.", "trang_thai": "SAP_TOI"},
            ],
            "du_lieu_ton_du_kien_ngay": [
                {"ngay": _d(i), "nhan_ngay": "Hôm nay" if i == 0 else _fmt_date_short(base + timedelta(days=i)), "tieu_hao_du_kien": 0 if i == 0 else 5.2, "hang_ve_du_kien": 0, "ton_cuoi_ngay": max(0.0, round(21.0 - 5.2 * i, 1)), "diem_rop": 25.4}
                for i in range(5)
            ],
        },
    ]

    return {
        "ngay_tinh_toan": base.isoformat(),
        "so_ngay_chuan_bi_truoc": prep_days,
        "tong_san_pham_theo_doi": len(items),
        "so_khan_cap": 1,
        "so_can_chuan_bi_5_ngay": 1,
        "so_tong_can_hanh_dong": 2,
        "so_sap_toi_moc": 0,
        "so_an_toan": 0,
        "so_chua_co_du_lieu": 0,
        "tong_ngan_sach_chuan_bi": 11293000,
        "danh_sach": items,
    }


# ==========================================
# TÍNH DỰ PHÒNG KHI BACKEND CHƯA CÓ ENDPOINT
# ==========================================

def build_fallback(
    ingredients: list[Row],
    forecast_summary: list[Row],
    suppliers: list[Row],
    prep_days: int = DEFAULT_PREP_DAYS,
    today: date | None = None,
) -> Row:
    """Tính tạm lịch dự đoán hết hàng & hướng chuẩn bị N ngày nếu Backend chưa có /bo-sung/du-bao-het-hang."""
    base = today or date.today()
    prep = max(1, min(int(prep_days or DEFAULT_PREP_DAYS), 30))
    fc_map = {int(_f(f.get("ma_nguyen_lieu"))): f for f in (forecast_summary or [])}
    items: list[Row] = []

    for ing in (ingredients or []):
        if not ing.get("trang_thai", True):
            continue
        iid = int(_f(ing.get("ma_nguyen_lieu")))
        unit = str(ing.get("don_vi_tinh", ""))
        ton = _f(ing.get("ton_kho_hien_tai"))
        inc = _f(ing.get("hang_dang_ve"))
        ss = _f(ing.get("muc_ton_an_toan"))
        rop = _f(ing.get("diem_dat_hang_lai_rop"))
        fc = fc_map.get(iid) or {}
        tong_7n = _f(fc.get("tong_nhu_cau_7ngay") or ing.get("nhu_cau_du_bao_7ngay"))
        avg = _f(fc.get("trung_binh_ngay")) or (tong_7n / 7.0 if tong_7n > 0 else 0.0)
        model = str(fc.get("phuong_phap") or ("Chưa có dữ liệu" if avg <= 0 else "Dự báo 7 ngày"))

        ranked = rp._rank_suppliers(iid, suppliers or [])
        best = ranked[0] if ranked else None
        lead = int(best["thoi_gian_giao_hang"]) if best else 2
        moq = _f(best["so_luong_dat_toi_thieu"]) if best else 1.0

        if avg <= 0:
            days_left = None
            ngay_het = None
            ngay_cb = None
            han_chot = None
            den_moc = None
            muc_do = "CHUA_CO_DU_LIEU"
            chart: list[Row] = []
            steps: list[Row] = [
                {
                    "moc_ngay": base.isoformat(),
                    "moc_truoc_het_ngay": prep,
                    "nhan_moc": "Thiết lập ban đầu",
                    "tieu_de": "Bổ sung dữ liệu tiêu thụ",
                    "chi_tiet": "Gắn nguyên liệu vào công thức Thực đơn hoặc nhập Số ly ước lượng mỗi ngày.",
                    "trang_thai": "THUC_HIEN_NGAY",
                }
            ]
            summary_txt = "Chưa có dữ liệu tiêu thụ để dự đoán ngày hết. Hãy nhập số ly ước lượng hoặc công thức món."
            qty_prep = 0.0
        else:
            eff_stock = ton + inc
            days_left_ton = round(max(0.0, ton / avg), 1)
            days_left = round(max(0.0, eff_stock / avg), 1) if ton > 0 else 0.0
            ngay_het = base if days_left <= 0 else base + timedelta(days=min(max(1, math.ceil(days_left)), 3650))
            ngay_het_ton = base if days_left_ton <= 0 else base + timedelta(days=min(max(1, math.ceil(days_left_ton)), 3650))
            ngay_cb = ngay_het - timedelta(days=prep)
            han_chot = ngay_het - timedelta(days=lead)
            den_moc = (ngay_cb - base).days

            if ton <= 0:
                muc_do = "DA_HET"
            elif days_left <= max(lead, 2):
                muc_do = "KHAN_CAP"
            elif days_left <= prep:
                muc_do = "CAN_CHUAN_BI"
            elif days_left <= prep + 5:
                muc_do = "SAP_CHUAN_BI"
            else:
                muc_do = "AN_TOAN"

            qty_raw = _f(ing.get("so_luong_can_bo_sung"))
            if qty_raw <= 0:
                qty_raw = max(tong_7n, ss, moq, 1.0)
            if moq > 0 and qty_raw < moq:
                qty_raw = moq
            qty_prep = float(math.ceil(qty_raw)) if unit.strip().lower() in rp.DISCRETE_UNITS else round(qty_raw, 2)

            def _st(d_obj: date) -> str:
                df = (d_obj - base).days
                return "QUA_HAN" if df < 0 else ("THUC_HIEN_NGAY" if df == 0 else ("SAP_TOI" if df <= 2 else "DU_KIEN"))

            ncc_lbl = best["ten_nha_cung_cap"] if best else "nhà cung cấp (chưa có báo giá)"
            steps = [
                {
                    "moc_ngay": ngay_cb.isoformat(),
                    "moc_truoc_het_ngay": prep,
                    "nhan_moc": f"Trước {prep} ngày · {_fmt_date_short(ngay_cb)}",
                    "tieu_de": "Kiểm kê tồn thực tế & rà soát nguồn cung",
                    "chi_tiet": f"Kiểm tra tồn {_vn(ton)} {unit}, dự báo 7 ngày tới dùng {_vn(tong_7n)} {unit}.",
                    "trang_thai": _st(ngay_cb),
                },
                {
                    "moc_ngay": han_chot.isoformat(),
                    "moc_truoc_het_ngay": lead,
                    "nhan_moc": f"Hạn chót đặt · {_fmt_date_short(han_chot)}",
                    "tieu_de": f"Chốt đơn đặt {_vn(qty_prep)} {unit} (giao {lead} ngày)",
                    "chi_tiet": f"Gửi đơn cho {ncc_lbl} chậm nhất ngày {_fmt_date(han_chot)} để kịp trước {_fmt_date(ngay_het)}.",
                    "trang_thai": _st(han_chot),
                },
            ]
            summary_txt = (
                f"Dự đoán hết ngày {_fmt_date_short(ngay_het)} (còn ~{_vn(days_left, 1)} ngày). "
                f"Chuẩn bị trước {prep} ngày từ {_fmt_date_short(ngay_cb)}, đặt {_vn(qty_prep)} {unit} chậm nhất {_fmt_date_short(han_chot)}."
            )
            chart = [
                {
                    "ngay": (base + timedelta(days=i)).isoformat(),
                    "nhan_ngay": "Hôm nay" if i == 0 else _fmt_date_short(base + timedelta(days=i)),
                    "tieu_hao_du_kien": 0.0 if i == 0 else round(avg, 2),
                    "hang_ve_du_kien": 0.0,
                    "ton_cuoi_ngay": round(max(0.0, eff_stock - avg * i), 2),
                    "diem_rop": round(rop, 2),
                }
                for i in range(min(10, max(3, math.ceil(days_left) + 2)))
            ]
            items.append({
                "ma_nguyen_lieu": iid,
                "ten_nguyen_lieu": str(ing.get("ten_nguyen_lieu", "")),
                "danh_muc": str(ing.get("danh_muc") or ""),
                "don_vi_tinh": unit,
                "ton_kho_hien_tai": ton,
                "hang_dang_ve": inc,
                "ngay_hang_ve_du_kien": None,
                "so_luong_dang_cho_duyet": 0.0,
                "nhu_cau_tb_ngay": round(avg, 2),
                "nhu_cau_du_bao_7ngay": round(tong_7n, 2),
                "mo_hinh_du_bao": model,
                "do_tin_cay_du_bao_pct": 85.0,
                "thoi_gian_giao_hang": lead,
                "muc_ton_an_toan": ss,
                "diem_dat_hang_lai_rop": rop,
                "so_ngay_con_lai_ton_kho": days_left_ton,
                "ngay_het_hang_ton_kho": ngay_het_ton.isoformat(),
                "so_ngay_con_lai": days_left,
                "ngay_du_kien_het_hang": ngay_het.isoformat(),
                "so_ngay_chuan_bi_truoc": prep,
                "ngay_bat_dau_chuan_bi": ngay_cb.isoformat(),
                "ngay_han_chot_dat_hang": han_chot.isoformat(),
                "so_ngay_den_moc_chuan_bi": den_moc,
                "trong_cua_so_chuan_bi": muc_do in ("DA_HET", "KHAN_CAP", "CAN_CHUAN_BI"),
                "muc_do_khan_cap": muc_do,
                "so_luong_de_xuat_chuan_bi": qty_prep,
                "da_lam_tron_moq": bool(best and qty_prep == moq),
                "thanh_tien_du_kien": round(qty_prep * best["don_gia"]) if best else 0.0,
                "nha_cung_cap_chon": best,
                "mon_bi_anh_huong": [],
                "canh_bao_lo_sap_het_han": None,
                "canh_bao_trung_don": None,
                "tom_tat_huong_chuan_bi": summary_txt,
                "cac_buoc_chuan_bi": steps,
                "du_lieu_ton_du_kien_ngay": chart,
            })
            continue

        items.append({
            "ma_nguyen_lieu": iid,
            "ten_nguyen_lieu": str(ing.get("ten_nguyen_lieu", "")),
            "danh_muc": str(ing.get("danh_muc") or ""),
            "don_vi_tinh": unit,
            "ton_kho_hien_tai": ton,
            "hang_dang_ve": inc,
            "ngay_hang_ve_du_kien": None,
            "so_luong_dang_cho_duyet": 0.0,
            "nhu_cau_tb_ngay": 0.0,
            "nhu_cau_du_bao_7ngay": 0.0,
            "mo_hinh_du_bao": model,
            "do_tin_cay_du_bao_pct": 0.0,
            "thoi_gian_giao_hang": lead,
            "muc_ton_an_toan": ss,
            "diem_dat_hang_lai_rop": rop,
            "so_ngay_con_lai_ton_kho": None,
            "ngay_het_hang_ton_kho": None,
            "so_ngay_con_lai": None,
            "ngay_du_kien_het_hang": None,
            "so_ngay_chuan_bi_truoc": prep,
            "ngay_bat_dau_chuan_bi": None,
            "ngay_han_chot_dat_hang": None,
            "so_ngay_den_moc_chuan_bi": None,
            "trong_cua_so_chuan_bi": False,
            "muc_do_khan_cap": muc_do,
            "so_luong_de_xuat_chuan_bi": 0.0,
            "da_lam_tron_moq": False,
            "thanh_tien_du_kien": 0.0,
            "nha_cung_cap_chon": best,
            "mon_bi_anh_huong": [],
            "canh_bao_lo_sap_het_han": None,
            "canh_bao_trung_don": None,
            "tom_tat_huong_chuan_bi": summary_txt,
            "cac_buoc_chuan_bi": steps,
            "du_lieu_ton_du_kien_ngay": chart,
        })

    items.sort(key=lambda x: (URGENCY_PRIORITY.get(x["muc_do_khan_cap"], 9), _f(x.get("so_ngay_con_lai")) if x.get("so_ngay_con_lai") is not None else 99999.0))
    so_kc = sum(1 for x in items if x["muc_do_khan_cap"] in ("DA_HET", "KHAN_CAP"))
    so_cb = sum(1 for x in items if x["muc_do_khan_cap"] == "CAN_CHUAN_BI")
    so_sap = sum(1 for x in items if x["muc_do_khan_cap"] == "SAP_CHUAN_BI")
    so_at = sum(1 for x in items if x["muc_do_khan_cap"] == "AN_TOAN")
    so_cdl = sum(1 for x in items if x["muc_do_khan_cap"] == "CHUA_CO_DU_LIEU")
    budget = round(sum(_f(x.get("thanh_tien_du_kien")) for x in items if x.get("trong_cua_so_chuan_bi")))
    return {
        "ngay_tinh_toan": base.isoformat(),
        "so_ngay_chuan_bi_truoc": prep,
        "tong_san_pham_theo_doi": len(items),
        "so_khan_cap": so_kc,
        "so_can_chuan_bi_5_ngay": so_cb,
        "so_tong_can_hanh_dong": so_kc + so_cb,
        "so_sap_toi_moc": so_sap,
        "so_an_toan": so_at,
        "so_chua_co_du_lieu": so_cdl,
        "tong_ngan_sach_chuan_bi": budget,
        "danh_sach": items,
    }


# ==========================================
# CHUẨN HÓA & ĐỊNH DẠNG CHO GIAO DIỆN REFLEX
# ==========================================

def normalize_response(payload: typing.Any, prep_days: int = DEFAULT_PREP_DAYS) -> Row:
    if not isinstance(payload, dict):
        return {
            "ngay_tinh_toan": date.today().isoformat(),
            "so_ngay_chuan_bi_truoc": prep_days,
            "tong_san_pham_theo_doi": 0,
            "so_khan_cap": 0,
            "so_can_chuan_bi_5_ngay": 0,
            "so_tong_can_hanh_dong": 0,
            "so_sap_toi_moc": 0,
            "so_an_toan": 0,
            "so_chua_co_du_lieu": 0,
            "tong_ngan_sach_chuan_bi": 0.0,
            "danh_sach": [],
        }
    items = [x for x in (payload.get("danh_sach") or []) if isinstance(x, dict)]
    return {
        "ngay_tinh_toan": str(payload.get("ngay_tinh_toan") or date.today().isoformat()),
        "so_ngay_chuan_bi_truoc": int(_f(payload.get("so_ngay_chuan_bi_truoc")) or prep_days),
        "tong_san_pham_theo_doi": int(_f(payload.get("tong_san_pham_theo_doi")) or len(items)),
        "so_khan_cap": int(_f(payload.get("so_khan_cap"))),
        "so_can_chuan_bi_5_ngay": int(_f(payload.get("so_can_chuan_bi_5_ngay"))),
        "so_tong_can_hanh_dong": int(_f(payload.get("so_tong_can_hanh_dong"))),
        "so_sap_toi_moc": int(_f(payload.get("so_sap_toi_moc"))),
        "so_an_toan": int(_f(payload.get("so_an_toan"))),
        "so_chua_co_du_lieu": int(_f(payload.get("so_chua_co_du_lieu"))),
        "tong_ngan_sach_chuan_bi": _f(payload.get("tong_ngan_sach_chuan_bi")),
        "danh_sach": items,
    }


def display_item(item: Row, prep_days: int = DEFAULT_PREP_DAYS) -> Row:
    """Định dạng toàn bộ nhãn tiếng Việt để Reflex render mượt (không nối chuỗi trên Var)."""
    unit = str(item.get("don_vi_tinh") or "")
    prep = int(_f(item.get("so_ngay_chuan_bi_truoc")) or prep_days)
    ton = _f(item.get("ton_kho_hien_tai"))
    inc = _f(item.get("hang_dang_ve"))
    avg = _f(item.get("nhu_cau_tb_ngay"))
    demand_7d = _f(item.get("nhu_cau_du_bao_7ngay"))
    rop = _f(item.get("diem_dat_hang_lai_rop"))
    ss = _f(item.get("muc_ton_an_toan"))
    lead = int(_f(item.get("thoi_gian_giao_hang")) or 2)
    qty_prep = _f(item.get("so_luong_de_xuat_chuan_bi"))
    cost = _f(item.get("thanh_tien_du_kien"))

    ngay_het = _parse_date(item.get("ngay_du_kien_het_hang"))
    ngay_het_ton = _parse_date(item.get("ngay_het_hang_ton_kho"))
    ngay_cb = _parse_date(item.get("ngay_bat_dau_chuan_bi"))
    han_chot = _parse_date(item.get("ngay_han_chot_dat_hang"))
    ngay_ve = _parse_date(item.get("ngay_hang_ve_du_kien"))

    days_raw = item.get("so_ngay_con_lai")
    has_days = days_raw is not None
    days_val = _f(days_raw) if has_days else 99999.0

    muc_do = str(item.get("muc_do_khan_cap") or "AN_TOAN")
    status_label, tone = urgency_meta(muc_do, prep)

    if not has_days:
        con_lai_fmt = "Chưa có dữ liệu"
    elif days_val <= 0:
        con_lai_fmt = "Đã hết hàng"
    elif days_val < 1:
        con_lai_fmt = f"Còn ~{_vn(days_val, 1)} ngày (hết trong ngày)"
    elif days_val > 365:
        con_lai_fmt = "Còn > 365 ngày"
    else:
        con_lai_fmt = f"Còn ~{_vn(days_val, 1)} ngày"

    den_moc_raw = item.get("so_ngay_den_moc_chuan_bi")
    if den_moc_raw is None or not ngay_cb:
        moc_sub = "Chưa xác định"
    else:
        dm = int(den_moc_raw)
        if dm < 0:
            moc_sub = f"Đã qua mốc {abs(dm)} ngày"
        elif dm == 0:
            moc_sub = "Hôm nay là mốc chuẩn bị"
        else:
            moc_sub = f"Còn {dm} ngày tới mốc"

    ton_rieng_note = ""
    if inc > 0 and ngay_het_ton and ngay_het and ngay_het != ngay_het_ton:
        eta_s = f" (về {_fmt_date_short(ngay_ve)})" if ngay_ve else ""
        ton_rieng_note = f"Tồn kho đủ tới {_fmt_date_short(ngay_het_ton)} · +{_vn(inc)} {unit} đang về{eta_s}"
    elif inc > 0:
        eta_s = f", dự kiến về {_fmt_date_short(ngay_ve)}" if ngay_ve else ""
        ton_rieng_note = f"+{_vn(inc)} {unit} đang giao{eta_s}"

    ncc = item.get("nha_cung_cap_chon") or {}
    has_ncc = bool(ncc and ncc.get("ten_nha_cung_cap"))
    menus = [str(m) for m in (item.get("mon_bi_anh_huong") or []) if m]
    if menus:
        preview = ", ".join(menus[:3]) + (f" +{len(menus) - 3}" if len(menus) > 3 else "")
        affected_label = f"Ảnh hưởng {len(menus)} món: {preview}"
    else:
        affected_label = ""

    steps_fmt: list[Row] = []
    for idx, st in enumerate(item.get("cac_buoc_chuan_bi") or [], start=1):
        st_code = str(st.get("trang_thai") or "DU_KIEN")
        st_lbl, st_tone = STEP_STATUS_LABELS.get(st_code, ("Dự kiến", "neutral"))
        steps_fmt.append({
            "num": str(idx),
            "nhan_moc": str(st.get("nhan_moc") or ""),
            "tieu_de": gl.plain(str(st.get("tieu_de") or "")),
            "chi_tiet": gl.plain(str(st.get("chi_tiet") or "")),
            "status_label": st_lbl,
            "tone": st_tone,
            "urgent": st_code in ("QUA_HAN", "THUC_HIEN_NGAY"),
        })

    chart_fmt: list[Row] = []
    for pt in (item.get("du_lieu_ton_du_kien_ngay") or []):
        chart_fmt.append({
            "ngay": str(pt.get("nhan_ngay") or ""),
            "ton": round(_f(pt.get("ton_cuoi_ngay")), 2),
            "rop": round(_f(pt.get("diem_rop")), 2),
            "tieu_hao": round(_f(pt.get("tieu_hao_du_kien")), 2),
            "hang_ve": round(_f(pt.get("hang_ve_du_kien")), 2),
        })

    # Thanh tiến độ mức độ an toàn so với cửa sổ (prep + 5 ngày)
    window_cap = max(float(prep + 5), 10.0)
    bar_pct = "0%" if not has_days else f"{min(max(days_val / window_cap, 0.04 if days_val > 0 else 0.0), 1.0) * 100:.0f}%"

    return {
        "id": int(_f(item.get("ma_nguyen_lieu"))),
        "ten": str(item.get("ten_nguyen_lieu") or ""),
        "ten_ngan": _short_name(str(item.get("ten_nguyen_lieu") or "")),
        "danh_muc": str(item.get("danh_muc") or "Khác"),
        "unit": unit,
        "ton_fmt": f"{_vn(ton)} {unit}".strip(),
        "incoming_fmt": f"+{_vn(inc)} {unit}" if inc > 0 else "",
        "incoming_badge": f"+{_vn(inc)} {unit} về" if inc > 0 else "",
        "has_incoming": inc > 0,
        "ton_rieng_note": ton_rieng_note,
        "avg_fmt": f"{_vn(avg)} {unit}/ngày" if avg > 0 else "Chưa có",
        "avg_line": f"Dùng TB {_vn(avg)} {unit}/ngày" if avg > 0 else "Chưa có dữ liệu dùng/ngày",
        "meta_line": f"{str(item.get('danh_muc') or 'Khác')} · Dùng TB {f'{_vn(avg)} {unit}/ngày' if avg > 0 else 'chưa có'}",
        "demand_7d_fmt": f"{_vn(demand_7d)} {unit}" if demand_7d > 0 else "—",
        "demand_7d_line": f"7 ngày tới: {_vn(demand_7d)} {unit}" if demand_7d > 0 else "7 ngày tới: —",
        "model": str(item.get("mo_hinh_du_bao") or "—"),
        "lead_fmt": f"{lead} ngày",
        "rop_fmt": f"{_vn(rop)} {unit}",
        "ss_fmt": f"{_vn(ss)} {unit}",
        "has_date": ngay_het is not None,
        "days_left_raw": days_val,
        "ngay_het_raw": ngay_het.isoformat() if ngay_het else "",
        "ngay_het_fmt": _fmt_date(ngay_het) if ngay_het else "Chưa có dữ liệu",
        "ngay_het_ngan": _fmt_date_short(ngay_het) if ngay_het else "—",
        "ngay_het_thu": _fmt_date_weekday(ngay_het),
        "con_lai_fmt": con_lai_fmt,
        "ngay_chuan_bi_fmt": _fmt_date(ngay_cb) if ngay_cb else "—",
        "ngay_chuan_bi_ngan": _fmt_date_short(ngay_cb) if ngay_cb else "—",
        "moc_chuan_bi_sub": moc_sub,
        "han_chot_fmt": _fmt_date(han_chot) if han_chot else "—",
        "prep_days": prep,
        "muc_do": muc_do,
        "priority": URGENCY_PRIORITY.get(muc_do, 9),
        "status_label": status_label,
        "tone": tone,
        "in_window": bool(item.get("trong_cua_so_chuan_bi")),
        "qty_raw": qty_prep,
        "qty_fmt": f"{_vn(qty_prep)} {unit}" if qty_prep > 0 else "—",
        "cost_raw": cost,
        "cost_fmt": _money(cost) if cost > 0 else "—",
        "has_ncc": has_ncc,
        "ncc_id": int(_f(ncc.get("ma_nha_cung_cap"))) if has_ncc else 0,
        "ncc_name": str(ncc.get("ten_nha_cung_cap") or "Chưa có báo giá"),
        "ncc_price_fmt": f"{_money(ncc.get('don_gia'))}/{unit}" if has_ncc else "—",
        "ncc_score_fmt": f"{_vn(ncc.get('diem_tong_hop_mcdm'), 1)}/100" if has_ncc else "—",
        "can_create_proposal": bool(has_ncc and qty_prep > 0 and muc_do != "CHUA_CO_DU_LIEU"),
        "show_add_quote": bool((not has_ncc) and (ngay_het is not None)),
        "affected_label": affected_label,
        "has_affected": bool(affected_label),
        "fefo_warning": gl.plain(str(item.get("canh_bao_lo_sap_het_han") or "")),
        "has_fefo": bool(item.get("canh_bao_lo_sap_het_han")),
        "order_warning": gl.plain(str(item.get("canh_bao_trung_don") or "")),
        "has_order_warning": bool(item.get("canh_bao_trung_don")),
        "summary_guide": gl.plain(str(item.get("tom_tat_huong_chuan_bi") or "")),
        "steps": steps_fmt,
        "chart_data": chart_fmt,
        "has_chart": len(chart_fmt) > 1,
        "bar_pct": bar_pct,
    }
