"""Hàm xử lý dữ liệu cho Cải thiện số 4 (độ chính xác dự báo) và số 7 (nhập / xuất Excel).

Tách riêng khỏi State để kiểm thử được mà không cần bật Backend (xem tests/test_insights.py).
"""

from __future__ import annotations

import re
import typing
from urllib.parse import unquote

Row = dict[str, typing.Any]

ACCURACY_PATH = "/du-bao-ai/do-chinh-xac"
EXCEL_EXPORT_PATH = "/excel/xuat/{loai}"
EXCEL_TEMPLATE_PATH = "/excel/mau/{loai}"
EXCEL_IMPORT_PATH = "/excel/nhap/{loai}"
XLSX_MIME = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"

EXPORT_OPTIONS = [
    ("tong-hop", "Báo cáo tổng hợp (tất cả sheet)"),
    ("ton-kho", "Tồn kho & điểm đặt hàng"),
    ("lo-hang", "Lô hàng & hạn sử dụng"),
    ("ke-hoach-bo-sung", "Kế hoạch bổ sung"),
    ("don-mua-hang", "Đơn mua hàng"),
    ("ban-hang", "Lịch sử bán hàng"),
    ("do-chinh-xac", "Độ chính xác dự báo"),
]
IMPORT_KINDS = {
    "nguyen-lieu": "Nguyên liệu & tồn kho",
    "ban-hang": "Lịch sử bán hàng",
}
IMPORT_HINTS = {
    "nguyen-lieu": "Cần cột Tên nguyên liệu, Đơn vị tính; có thể thêm Tồn kho hiện tại, Tồn an toàn, Tồn tối đa. "
    "Trùng tên thì cập nhật, chưa có thì thêm mới. File Tồn kho vừa xuất cũng nhập lại được.",
    "ban-hang": "Cần cột Ngày bán, Tên món, Số ly; có thể thêm Ca bán, Đơn giá. "
    "Dùng để đưa số bán cũ vào cho AI học, không trừ tồn kho hiện tại.",
}
SOURCE_LABELS = {
    "THUC_TE": "So với số bán thật",
    "KIEM_DINH_LUI": "Kiểm định lùi",
    "CHUA_DU_DU_LIEU": "Chưa đủ dữ liệu",
}
GRADE_TONES = {"Rất tốt": "success", "Tốt": "primary", "Chấp nhận được": "warning", "Chưa đạt": "danger"}


def _f(v: typing.Any) -> float:
    try:
        return float(v or 0)
    except (TypeError, ValueError):
        return 0.0


def vn_num(v: typing.Any, decimals: int = 1) -> str:
    """6.09 -> '6,1'; 1250.5 -> '1.250,5'."""
    s = f"{round(_f(v), decimals):,.{decimals}f}"
    if decimals:
        s = s.rstrip("0").rstrip(".")
    return s.replace(",", "_").replace(".", ",").replace("_", ".")


def grade_tone(grade: str) -> str:
    return GRADE_TONES.get(grade or "", "neutral")


def short_date(iso: typing.Any) -> str:
    s = str(iso or "")[:10]
    if len(s) == 10 and s[4] == "-":
        return f"{s[8:10]}/{s[5:7]}"
    return s


def normalize_accuracy(d: Row | None) -> Row:
    """Chuẩn hóa phản hồi GET /du-bao-ai/do-chinh-xac thành các chuỗi hiển thị sẵn."""
    d = d or {}
    source = str(d.get("nguon") or "CHUA_DU_DU_LIEU")
    has_data = source != "CHUA_DU_DU_LIEU" and bool(d.get("theo_nguyen_lieu"))
    mape = _f(d.get("mape_tb"))
    old = _f(d.get("mape_cach_cu_tb"))
    gain = _f(d.get("muc_giam_sai_so_pct"))
    grade = str(d.get("xep_loai") or "")
    period = ""
    if d.get("tu_ngay") and d.get("den_ngay"):
        period = f"{short_date(d['tu_ngay'])} – {short_date(d['den_ngay'])}"
    rows = []
    for r in d.get("theo_nguyen_lieu") or []:
        m = _f(r.get("mape"))
        rows.append(
            {
                "id": str(r.get("ma_nguyen_lieu", "")),
                "ten": str(r.get("ten_nguyen_lieu", "")),
                "don_vi": str(r.get("don_vi_tinh", "")),
                "mo_hinh": str(r.get("phuong_phap", "")),
                "mape": m,
                "mape_fmt": vn_num(m) + "%",
                "cu_fmt": vn_num(r.get("mape_cach_cu")) + "%",
                "chinh_xac_fmt": vn_num(r.get("do_chinh_xac_pct")) + "%",
                "bar": max(0.0, min(100.0, _f(r.get("do_chinh_xac_pct")))),
                "xep_loai": str(r.get("xep_loai", "")),
                "tone": grade_tone(str(r.get("xep_loai", ""))),
                "nhan_xet": str(r.get("nhan_xet", "")),
                "tong_tt": vn_num(r.get("tong_thuc_te"), 2) + " " + str(r.get("don_vi_tinh", "")),
                "tong_db": vn_num(r.get("tong_du_bao"), 2) + " " + str(r.get("don_vi_tinh", "")),
            }
        )
    daily = [
        {
            "t": str(p.get("nhan_ngay") or short_date(p.get("ngay"))),
            "ai": round(_f(p.get("mape_ai")), 1),
            "cu": round(_f(p.get("mape_cach_cu")), 1),
        }
        for p in d.get("theo_ngay") or []
    ]
    detail = [
        {
            "t": str(p.get("nhan_ngay") or short_date(p.get("ngay"))),
            "thuc_te": round(_f(p.get("thuc_te")), 3),
            "ai": round(_f(p.get("du_bao_ai")), 3),
            "cu": round(_f(p.get("du_bao_cach_cu")), 3),
        }
        for p in d.get("chi_tiet") or []
    ]
    return {
        "has_data": has_data,
        "source": source,
        "source_label": SOURCE_LABELS.get(source, source),
        "source_note": str(d.get("nguon_mo_ta") or ""),
        "period": period,
        "days": int(_f(d.get("so_ngay_doi_chieu"))),
        "accuracy_fmt": vn_num(d.get("do_chinh_xac_pct")) + "%" if has_data else "—",
        "mape_fmt": vn_num(mape) + "%" if has_data else "—",
        "old_fmt": vn_num(old) + "%" if has_data else "—",
        "gain_fmt": (vn_num(gain) + "%") if has_data and gain > 0 else "—",
        "ai_better": has_data and gain > 0,
        "grade": grade or "—",
        "tone": grade_tone(grade),
        "summary": str(d.get("tom_tat") or d.get("nguon_mo_ta") or ""),
        "detail_id": str(d.get("ma_nguyen_lieu_chi_tiet") or ""),
        "rows": rows,
        "daily": daily,
        "detail": detail,
    }


def normalize_import_result(d: Row | None) -> Row:
    """Chuẩn hóa phản hồi POST /excel/nhap/{loai}."""
    d = d or {}
    errors = [
        {
            "dong": str(e.get("dong", "")),
            "cot": str(e.get("cot") or "—"),
            "noi_dung": str(e.get("noi_dung", "")),
        }
        for e in (d.get("loi") or [])[:100]
    ]
    preview = []
    for r in d.get("dong_mau") or []:
        if "ngay" in r:
            info = f"{r.get('ngay')} · {r.get('ca')} · {vn_num(r.get('so_ly'), 2)} ly · {vn_num(r.get('thanh_tien'), 0)} ₫"
        else:
            info = (
                f"Tồn {vn_num(r.get('ton'), 3)} {r.get('don_vi', '')} · an toàn {vn_num(r.get('an_toan'), 3)}"
                f" · tối đa {vn_num(r.get('toi_da'), 3)}"
            )
        action = str(r.get("hanh_dong", ""))
        preview.append(
            {
                "dong": str(r.get("dong", "")),
                "hanh_dong": action,
                "tone": "success" if action == "Thêm mới" else ("primary" if action == "Cập nhật" else "neutral"),
                "ten": str(r.get("ten", "")),
                "info": info,
            }
        )
    n_err = int(_f(d.get("so_dong_loi")))
    return {
        "ok": n_err == 0,
        "saved": bool(d.get("da_ghi")),
        "message": str(d.get("thong_bao") or ""),
        "total": int(_f(d.get("tong_dong"))),
        "valid": int(_f(d.get("so_dong_hop_le"))),
        "errors_count": n_err,
        "added": int(_f(d.get("so_them_moi"))),
        "updated": int(_f(d.get("so_cap_nhat"))),
        "skipped": int(_f(d.get("so_bo_qua"))),
        "columns": ", ".join(d.get("cot_nhan_dien") or []),
        "can_confirm": n_err == 0 and not d.get("da_ghi") and (_f(d.get("so_them_moi")) + _f(d.get("so_cap_nhat"))) > 0,
        "errors": errors,
        "preview": preview,
    }


def filename_from_disposition(header: str | None, default: str) -> str:
    """Đọc tên file từ header Content-Disposition (hỗ trợ filename*=UTF-8'')."""
    h = header or ""
    m = re.search(r"filename\*=UTF-8''([^;]+)", h, flags=re.I)
    if m:
        return unquote(m.group(1).strip().strip('"'))
    m = re.search(r'filename="?([^";]+)"?', h, flags=re.I)
    return m.group(1).strip() if m else default


def api_error_detail(res: typing.Any) -> str:
    try:
        detail = res.json().get("detail")
        if isinstance(detail, list):
            detail = "; ".join(str(x.get("msg", x)) for x in detail)
        return str(detail or res.text)[:300]
    except Exception:  # noqa: BLE001
        return str(getattr(res, "text", ""))[:300]
