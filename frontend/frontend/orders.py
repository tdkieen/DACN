"""Tuần 8 + 10 · Đơn mua hàng (DON_MUA_HANG) và nhận hàng nhập kho.

Luồng End-to-End: ROP phát hiện thiếu -> AI lập phiếu CHỜ DUYỆT -> Quản lý duyệt
-> Backend tự sinh đơn mua theo từng NCC -> Nhân viên kho nhận hàng -> nhập lô, cộng tồn kho.

API đang dùng:
- GET  /proposals/orders              danh sách đơn mua
- GET  /proposals                     để lấy dòng hàng (chi tiết) của từng đơn
- GET  /inventory/batches             để biết đơn nào đã nhập kho (mã lô bắt đầu bằng DMH-xxxx)
- POST /inventory/batches             nhập lô khi nhận hàng (Backend tự cộng tồn kho, ghi giao dịch NHAP)
- PATCH /proposals/orders/{id}        (đề xuất cho Backend) cập nhật trạng thái đơn; nếu chưa có thì bỏ qua

Hàm ở đây là Python thuần để dễ kiểm thử.
"""

from __future__ import annotations

import os
import typing
from datetime import date, datetime, timedelta

Row = dict[str, typing.Any]

ORDERS_PATH = "/proposals/orders"
ORDER_STATUS_PATH = "/proposals/orders/{id}"
ORDER_RECEIVE_PATH = "/proposals/orders/{id}/receive"
BATCH_PATH = "/inventory/batches"

FORCE_MOCK = os.getenv("ORDERS_FORCE_MOCK", "false").strip().lower() in ("1", "true", "yes", "on")

# Trạng thái hiển thị của đơn (tính ở giao diện, ưu tiên trạng thái nhận hàng thực tế trong kho)
ORDER_STATUS = {
    "DA_GUI_NCC": ("Chờ giao", "info"),
    "DANG_GIAO": ("Đang giao", "info"),
    "QUA_HAN": ("Trễ hẹn giao", "danger"),
    "HOAN_THANH": ("Đã nhập kho", "success"),
    "HUY": ("Đã hủy", "neutral"),
}

FILTERS = [("ALL", "Tất cả"), ("CHO_GIAO", "Chờ giao"), ("QUA_HAN", "Trễ hẹn"), ("HOAN_THANH", "Đã nhập kho"), ("HUY", "Đã hủy")]


def _f(v: typing.Any) -> float:
    try:
        return float(v or 0)
    except (TypeError, ValueError):
        return 0.0


def _parse_dt(v: typing.Any) -> datetime | None:
    if not v:
        return None
    try:
        return datetime.fromisoformat(str(v).replace("Z", "")).replace(tzinfo=None)
    except ValueError:
        try:
            return datetime.combine(date.fromisoformat(str(v)[:10]), datetime.min.time())
        except ValueError:
            return None


def _money(v: typing.Any) -> str:
    return f"{round(_f(v)):,.0f}".replace(",", ".") + " ₫"


def _num(v: typing.Any) -> str:
    x = round(_f(v), 2)
    s = f"{x:,.2f}".rstrip("0").rstrip(".")
    return s.replace(",", "_").replace(".", ",").replace("_", ".")


def order_code(order_id: typing.Any) -> str:
    return f"DMH-{int(_f(order_id)):04d}"


def batch_ref(order_id: typing.Any, ingredient_id: typing.Any) -> str:
    """Mã lô ghi vào kho khi nhận hàng, dùng để truy vết ngược về đơn mua."""
    return f"{order_code(order_id)}-NL{int(_f(ingredient_id))}"


def received_order_ids(batches: list[Row]) -> set[int]:
    """Đơn nào đã có lô nhập kho mang mã DMH-xxxx thì coi là đã nhận hàng."""
    ids: set[int] = set()
    for b in batches or []:
        ref = str(b.get("ma_lo_nha_cung_cap") or "")
        if ref.startswith("DMH-"):
            part = ref[4:].split("-")[0]
            if part.isdigit():
                ids.add(int(part))
    return ids


def order_lines(order: Row, proposals: list[Row]) -> list[Row]:
    """Các dòng hàng của đơn = dòng của phiếu gốc có cùng nhà cung cấp."""
    pid = int(_f(order.get("ma_phieu_de_xuat")))
    sid = int(_f(order.get("ma_nha_cung_cap")))
    lines: list[Row] = []
    for p in proposals or []:
        if int(_f(p.get("ma_phieu_de_xuat"))) != pid:
            continue
        for d in p.get("details") or []:
            if int(_f(d.get("ma_nha_cung_cap"))) != sid:
                continue
            unit = str(d.get("don_vi_tinh") or "")
            qty = _f(d.get("so_luong_de_xuat"))
            price = _f(d.get("don_gia_du_kien"))
            lines.append({
                "ing_id": int(_f(d.get("ma_nguyen_lieu"))),
                "ten": str(d.get("ten_nguyen_lieu") or ""),
                "unit": unit,
                "qty": qty,
                "qty_fmt": _num(qty) + " " + unit,
                "price": price,
                "price_fmt": _money(price),
                "total_fmt": _money(qty * price),
            })
    return lines


def status_key(order: Row, received: set[int], now: datetime | None = None) -> str:
    oid = int(_f(order.get("ma_don_mua")))
    raw = str(order.get("trang_thai") or "DA_GUI_NCC")
    if raw == "HUY":
        return "HUY"
    if oid in received or raw == "HOAN_THANH":
        return "HOAN_THANH"
    due = _parse_dt(order.get("ngay_giao_du_kien"))
    now = now or datetime.now()
    if due and due.date() < now.date():
        return "QUA_HAN"
    return raw if raw in ORDER_STATUS else "DA_GUI_NCC"


def enrich_order(order: Row, proposals: list[Row], received: set[int], now: datetime | None = None) -> Row:
    key = status_key(order, received, now)
    label, tone = ORDER_STATUS[key]
    pid = int(_f(order.get("ma_phieu_de_xuat")))
    created = _parse_dt(order.get("ngay_tao"))
    due = _parse_dt(order.get("ngay_giao_du_kien"))
    lines = order_lines(order, proposals)
    proposal_code = ""
    if pid:
        p = next((x for x in proposals or [] if int(_f(x.get("ma_phieu_de_xuat"))) == pid), None)
        pdt = _parse_dt(p.get("ngay_tao")) if p else None
        proposal_code = f"DX-{pdt.strftime('%d%m') if pdt else '0000'}-{pid:03d}"
    names = [l["ten"] for l in lines]
    return {
        "id": int(_f(order.get("ma_don_mua"))),
        "code": order_code(order.get("ma_don_mua")),
        "proposal_id": pid,
        "proposal_code": proposal_code or "—",
        "supplier_id": int(_f(order.get("ma_nha_cung_cap"))),
        "supplier": str(order.get("ten_nha_cung_cap") or f"NCC #{int(_f(order.get('ma_nha_cung_cap')))}"),
        "supplier_phone": str(order.get("sdt_nha_cung_cap") or ""),
        "created": created.strftime("%d/%m/%Y") if created else "—",
        "created_raw": str(order.get("ngay_tao") or ""),
        "due": due.strftime("%d/%m/%Y") if due else "—",
        "total": _f(order.get("tong_tien")),
        "total_fmt": _money(order.get("tong_tien")),
        "status": key,
        "status_label": label,
        "tone": tone,
        "can_receive": key in ("DA_GUI_NCC", "DANG_GIAO", "QUA_HAN"),
        "can_mark_shipping": key == "DA_GUI_NCC",
        "can_cancel": key in ("DA_GUI_NCC", "DANG_GIAO", "QUA_HAN"),
        "n_lines": len(lines),
        "items": (", ".join(names[:2]) + (f" +{len(names) - 2}" if len(names) > 2 else "")) or "—",
        "lines": lines,
    }


def build_order_message(order: Row, store_name: str = "Quán cà phê", store_phone: str = "", store_address: str = "") -> str:
    """Tạo tin nhắn đặt hàng tiếng Việt rõ ràng để chủ quán sao chép gửi Zalo / SMS cho NCC."""
    header = f"ĐƠN ĐẶT HÀNG {order.get('code', '')} — {store_name}"
    contact_parts = [p for p in [store_address, f"SĐT: {store_phone}" if store_phone else ""] if p]
    lines_txt = [
        f"- {l.get('ten', '')}: {l.get('qty_fmt', '')} (Đơn giá: {l.get('price_fmt', '')})"
        for l in (order.get("lines") or [])
    ]
    body = [
        header,
        f"Kính gửi: {order.get('supplier', '')}",
        *(["Địa chỉ nhận: " + " · ".join(contact_parts)] if contact_parts else []),
        f"Dự kiến giao: {order.get('due', '—')}",
        "Chi tiết đặt hàng:",
        *(lines_txt or ["- (Xem chi tiết theo phiếu đính kèm)"]),
        f"Tổng dự kiến: {order.get('total_fmt', '')}",
        "Nhờ anh/chị xác nhận đơn giúp quán nhé. Cảm ơn nhiều!",
    ]
    return "\n".join(body)


def _parse_receive_number(raw: typing.Any) -> float:
    """Chuyển chuỗi số lượng nhận hàng: '9,5' -> 9.5, '9.5' -> 9.5, '1.000' -> 1000.0."""
    s = str(raw or "").strip().replace(" ", "")
    if "." in s and "," in s:
        s = s.replace(".", "").replace(",", ".") if s.rfind(",") > s.rfind(".") else s.replace(",", "")
    elif "," in s:
        s = s.replace(",", ".")
    elif "." in s:
        parts = s.split(".")
        if len(parts) > 2 or (len(parts) == 2 and len(parts[1]) == 3 and parts[0].isdigit() and int(parts[0]) >= 1):
            s = s.replace(".", "")
    return float(s)


def matches_filter(row: Row, flt: str) -> bool:
    if flt == "ALL":
        return True
    if flt == "CHO_GIAO":
        return row["status"] in ("DA_GUI_NCC", "DANG_GIAO")
    return row["status"] == flt


def receive_payloads(
    order_id: int,
    lines: list[Row],
    qty_inputs: dict[str, str],
    expiry_inputs: dict[str, str],
    check_expired: bool = False,
) -> tuple[list[Row], list[str]]:
    """Tạo body nhận hàng cho từng dòng. Trả về (payloads, lỗi)."""
    payloads: list[Row] = []
    errors: list[str] = []
    today_iso = date.today().isoformat()
    for l in lines:
        key = str(l["ing_id"])
        raw = qty_inputs.get(key, _num(l["qty"]))
        try:
            qty = _parse_receive_number(raw)
        except ValueError:
            errors.append(f"Số lượng nhận của {l['ten']} không hợp lệ.")
            continue
        if qty < 0:
            errors.append(f"Số lượng nhận của {l['ten']} không được âm.")
            continue
        if qty == 0:
            continue  # NCC giao thiếu hẳn mặt hàng này
        exp = str(expiry_inputs.get(key, "") or "").strip()
        if exp:
            try:
                date.fromisoformat(exp)
            except ValueError:
                errors.append(f"Hạn sử dụng của {l['ten']} phải có dạng YYYY-MM-DD.")
                continue
            if check_expired and exp < today_iso:
                errors.append(f"Hạn sử dụng của {l['ten']} ({exp}) đã quá hạn. Kiểm tra lại bao bì trước khi nhập kho.")
                continue
        payloads.append({
            "ma_nguyen_lieu": l["ing_id"],
            "ma_lo_nha_cung_cap": batch_ref(order_id, l["ing_id"]),
            "so_luong_nhap": qty,
            "so_luong_con_lai": qty,
            "han_su_dung": exp or None,
            "don_gia_nhap": l["price"],
        })
    if not payloads and not errors:
        errors.append("Chưa có mặt hàng nào được nhận (tất cả số lượng bằng 0).")
    return payloads, errors


# ==========================================
# DỮ LIỆU MẪU
# ==========================================

def _mock() -> tuple[list[Row], list[Row]]:
    today = datetime.now().replace(microsecond=0)
    proposals = [{
        "ma_phieu_de_xuat": 1,
        "ngay_tao": (today - timedelta(days=3)).isoformat(),
        "details": [
            {"ma_nguyen_lieu": 2, "ten_nguyen_lieu": "Sữa tươi tiệt trùng", "don_vi_tinh": "lít", "ma_nha_cung_cap": 1, "so_luong_de_xuat": 40, "don_gia_du_kien": 32000},
            {"ma_nguyen_lieu": 5, "ten_nguyen_lieu": "Kem béo Rich's", "don_vi_tinh": "hộp", "ma_nha_cung_cap": 1, "so_luong_de_xuat": 12, "don_gia_du_kien": 65000},
            {"ma_nguyen_lieu": 1, "ten_nguyen_lieu": "Hạt cà phê Robusta", "don_vi_tinh": "kg", "ma_nha_cung_cap": 2, "so_luong_de_xuat": 10, "don_gia_du_kien": 180000},
        ],
    }]
    orders = [
        {"ma_don_mua": 1, "ma_phieu_de_xuat": 1, "ma_nha_cung_cap": 1, "ten_nha_cung_cap": "Vinamilk Phân phối Q.1", "ngay_tao": (today - timedelta(days=3)).isoformat(), "tong_tien": 2_060_000, "trang_thai": "DA_GUI_NCC", "ngay_giao_du_kien": (today - timedelta(days=1)).isoformat()},
        {"ma_don_mua": 2, "ma_phieu_de_xuat": 1, "ma_nha_cung_cap": 2, "ten_nha_cung_cap": "Cà phê Cầu Đất Farm", "ngay_tao": (today - timedelta(days=3)).isoformat(), "tong_tien": 1_800_000, "trang_thai": "DA_GUI_NCC", "ngay_giao_du_kien": (today + timedelta(days=1)).isoformat()},
    ]
    return orders, proposals


MOCK_ORDERS, MOCK_PROPOSALS = _mock()
