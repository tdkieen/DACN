"""
Dịch vụ Chatbox Bán Hàng (/api/v1/ban-hang/chat):
- Phân tích câu tiếng Việt tự nhiên (VD: "ca sáng bán 30 bạc xỉu, 12 đen đá") thành phiếu xem trước kèm bóc tách BOM.
- Hỗ trợ hội thoại nhiều lượt theo `interaction_id` (làm rõ món mơ hồ, bổ sung số ly, thêm món vào phiếu đang xem, hủy phiếu).
- Hỗ trợ Google Gemini Cloud (khi cấu hình `GEMINI_API_KEY`) với fallback tức thì sang bộ phân tích ngôn ngữ tiếng Việt nội bộ.
- NGUYÊN TẮC BẤT BIẾN (Human-in-the-loop): TUYỆT ĐỐI KHÔNG tự trừ kho, KHÔNG tự ghi bảng `lich_su_ban_hang` hay `giao_dich_kho`.
"""

from __future__ import annotations

import difflib
import json
import re
import unicodedata
import uuid
from datetime import datetime
from typing import Any, Dict, List, Optional, Tuple

import requests
from sqlalchemy.orm import Session

from app.core.config import settings
from app.models.recipe import MenuItem
from app.models.store import PhienChatBanHang
from app.schemas.ban_hang import (
    MonBanXemTruocOut,
    PhanHoiChatBanHangOut,
    PhieuXemTruocBanHangOut,
    YeuCauChatBanHang,
)
from app.schemas.dinh_muc_bom import MonBanDauVao, YeuCauMoPhongBom
from app.services.dich_vu_dinh_muc_bom import (
    khoi_tao_thuc_don_va_dinh_muc_bom,
    mo_phong_boc_tach_bom,
)

SHIFT_LABELS = {"SANG": "Ca sáng", "CHIEU": "Ca chiều", "TOI": "Ca tối"}
_SHIFT_WORDS = {"sang": "SANG", "trua": "CHIEU", "chieu": "CHIEU", "toi": "TOI", "dem": "TOI"}
_SHIFT_RE = re.compile(r"\b(?:ca|buoi)?\s*(sang|trua|chieu|toi|dem)\b")
_UNIT_WORDS = {"ly", "coc", "phan", "cai", "chai"}
_QTY_FIRST_RE = re.compile(r"(-?\d+(?:[.,]\d+)?)\s*(?:(?:ly|coc|phan|cai|chai|x)\b)?\s+([a-z][a-z ]*)")
_NAME_FIRST_RE = re.compile(r"^([a-z][a-z ]*?)\s*[:\-]?\s*(-?\d+(?:[.,]\d+)?)\s*(?:ly|coc|phan|cai|chai)?$")
_NUMBER_ONLY_RE = re.compile(r"^\s*(-?\d+(?:[.,]\d+)?)\s*(?:ly|coc|phan|cai|chai)?\s*$")
_LEADING_STOP_WORDS = {
    "ban", "duoc", "da", "het", "khoang", "tong", "cong", "voi", "them", "nua",
    "hom", "nay", "va", "la", "mon", "cho", "minh", "em", "anh", "chi", "ghi", "phieu",
}
# Lưu ý: KHÔNG đưa "da" (đá) vào từ thừa cuối câu để tránh cắt nhầm "cà phê sữa đá", "đen đá", "bạc xỉu đá"!
_TRAILING_STOP_WORDS = {
    "ban", "duoc", "het", "khoang", "tong", "cong", "voi", "them", "nua",
    "hom", "nay", "va", "la", "mon", "cho", "minh", "em", "anh", "chi", "ghi", "phieu",
}
_ADD_KEYWORDS = ("them", "bo sung", "cong them")
_RESET_KEYWORDS = ("huy phieu", "xoa phieu", "lam lai", "reset", "huy bo")


def _normalize(text: str) -> str:
    s = unicodedata.normalize("NFD", str(text or "")).replace("đ", "d").replace("Đ", "D")
    s = "".join(ch for ch in s if unicodedata.category(ch) != "Mn").lower()
    s = re.sub(r"[^a-z0-9.,;:\-\s]", " ", s)
    return re.sub(r"\s+", " ", s).strip()


def _shift_now(now: Optional[datetime] = None) -> str:
    h = (now or datetime.now()).hour
    return "SANG" if h < 12 else ("CHIEU" if h < 18 else "TOI")


def _fmt_num(val: float) -> str:
    x = round(float(val or 0.0), 2)
    return str(int(x)) if x == int(x) else str(x).replace(".", ",")


def _clean_name(raw: str) -> str:
    words = [w for w in raw.strip(" :-.,;").split() if w]
    # Bỏ cụm ca bán ở cuối ("bac xiu ca sang" -> "bac xiu") mà không cắt nhầm chữ "cà" trong "cà phê"
    while words:
        if words[-1] in _SHIFT_WORDS:
            words.pop()
            if words and words[-1] in ("ca", "buoi"):
                words.pop()
        elif words[-1] in _TRAILING_STOP_WORDS:
            words.pop()
        else:
            break
    # Bỏ cụm ca bán hoặc từ thừa ở đầu ("ca sang ban 30 ..." -> ...) nhưng giữ nguyên "cà phê ..."
    while words:
        if len(words) >= 2 and words[0] in ("ca", "buoi") and words[1] in _SHIFT_WORDS:
            words = words[2:]
        elif words[0] in _SHIFT_WORDS or words[0] in _LEADING_STOP_WORDS:
            words.pop(0)
        else:
            break
    if "va" in words:
        words = words[: words.index("va")]
    return " ".join(words)


def _match_menu_item(
    name: str,
    active_menu: List[MenuItem],
    inactive_menu: List[MenuItem],
) -> Tuple[Optional[MenuItem], List[MenuItem], Optional[MenuItem]]:
    """
    So khớp tên món với thực đơn đang bán.
    Trả về: (mon_khop_chac_chan, danh_sach_goi_y_mo_ho, mon_da_ngung_ban).
    Nguyên tắc: không chắc chắn thì KHÔNG tự đoán.
    """
    key = _normalize(name)
    if not key:
        return None, [], None

    active_table = {_normalize(m.ten_mon): m for m in active_menu}
    if key in active_table:
        return active_table[key], [], None

    contains = [m for k, m in active_table.items() if key in k or k in key]
    if len(contains) == 1:
        return contains[0], [], None

    # So khớp theo tập từ khóa (VD: "ca phe den" trong "ca phe den da buon ma thuot")
    key_tokens = set(key.split())
    if len(key_tokens) >= 2 and not contains:
        token_hits = [m for k, m in active_table.items() if key_tokens.issubset(set(k.split()))]
        if len(token_hits) == 1:
            return token_hits[0], [], None
        if len(token_hits) > 1:
            contains = token_hits

    close = difflib.get_close_matches(key, list(active_table.keys()), n=3, cutoff=0.62)
    if len(close) == 1 and not contains:
        return active_table[close[0]], [], None
    if close and difflib.SequenceMatcher(None, key, close[0]).ratio() >= 0.85 and len(contains) <= 1:
        return active_table[close[0]], [], None

    candidates = contains or [active_table[c] for c in close]
    if candidates:
        return None, candidates[:3], None

    # Kiểm tra xem có phải món đã ngừng bán hay không
    inactive_table = {_normalize(m.ten_mon): m for m in inactive_menu}
    if key in inactive_table:
        return None, [], inactive_table[key]
    inactive_contains = [m for k, m in inactive_table.items() if key in k or k in key]
    if len(inactive_contains) == 1:
        return None, [], inactive_contains[0]

    return None, [], None


def _parse_sales_local(
    text: str,
    active_menu: List[MenuItem],
    inactive_menu: List[MenuItem],
    now: Optional[datetime] = None,
) -> Dict[str, Any]:
    """Bộ phân tích câu bán hàng tiếng Việt cục bộ (chính xác, không tự đoán món lạ)."""
    norm = _normalize(text)
    items: List[Dict[str, Any]] = []
    questions: List[str] = []
    pending: Optional[Dict[str, Any]] = None

    if not norm:
        return {
            "items": [],
            "questions": ["Bạn bán những món nào, mỗi món bao nhiêu ly?"],
            "pending": None,
        }

    # Tìm tất cả mốc ca bán trong câu gốc
    shifts = [(m.start(), _SHIFT_WORDS[m.group(1)]) for m in _SHIFT_RE.finditer(norm)]
    current_shift = shifts[0][1] if shifts else _shift_now(now)

    def _register_entry(raw_name: str, qty: float, ca: str) -> None:
        nonlocal pending
        name = _clean_name(raw_name)
        if not name:
            return
        if qty <= 0:
            questions.append(f"Số ly của “{name}” phải lớn hơn 0, bạn kiểm tra lại giúp mình nhé.")
            return
        found, cands, stopped = _match_menu_item(name, active_menu, inactive_menu)
        if found:
            items.append({
                "ma_mon": found.ma_mon,
                "ten_mon": found.ten_mon,
                "so_luong_ly": round(qty, 2),
                "ca_ban": ca,
            })
        elif stopped:
            questions.append(
                f"Món “{stopped.ten_mon}” hiện đang ngừng bán. Bạn mở bán lại ở trang Thực đơn nếu muốn ghi nhận nhé."
            )
        elif cands:
            opts = ", ".join(f"“{c.ten_mon}”" for c in cands)
            questions.append(f"“{name}” là món nào: {opts}?")
            if pending is None:
                pending = {
                    "type": "disambiguate",
                    "raw_name": name,
                    "so_luong_ly": round(qty, 2),
                    "ca_ban": ca,
                    "candidate_ids": [c.ma_mon for c in cands],
                }
        else:
            questions.append(
                f"Mình không thấy món “{name}” trong thực đơn đang bán. Bạn gõ lại đúng tên món, hoặc thêm món ở trang Thực đơn nhé."
            )

    # Tách các mệnh đề theo dấu phẩy / chấm phẩy / xuống dòng
    segments = [seg.strip() for seg in re.split(r"[,;\n]+", norm) if seg.strip()]
    for seg in segments:
        seg_shifts = [(m.start(), _SHIFT_WORDS[m.group(1)]) for m in _SHIFT_RE.finditer(seg)]
        if seg_shifts:
            seg_default_shift = seg_shifts[0][1]
            current_shift = seg_shifts[-1][1]
        else:
            seg_default_shift = current_shift

        def shift_at(pos: int) -> str:
            before = [s for p, s in seg_shifts if p <= pos]
            return before[-1] if before else seg_default_shift

        # Ưu tiên kiểm tra mẫu "<tên món> [:] <số> [đơn vị]" (VD: "bạc xỉu 5 ly", "đen đá 3")
        seg_no_shift = _SHIFT_RE.sub(" ", seg).strip()
        sub_parts = [sub.strip() for sub in re.split(r"\bva\b", seg_no_shift) if sub.strip()]
        if sub_parts and all(_NAME_FIRST_RE.match(sub) for sub in sub_parts):
            for sub in sub_parts:
                nf = _NAME_FIRST_RE.match(sub)
                if nf:
                    qty = float(nf.group(2).replace(",", "."))
                    _register_entry(nf.group(1), qty, seg_default_shift)
            continue

        # Thử tách theo mẫu "<số> [đơn vị] <tên món>" (hỗ trợ nhiều cặp trong cùng đoạn)
        qty_matches = [
            m for m in _QTY_FIRST_RE.finditer(seg)
            if _clean_name(m.group(2)) and _clean_name(m.group(2)) not in _UNIT_WORDS
        ]
        if qty_matches:
            used_spans = []
            for m in qty_matches:
                qty = float(m.group(1).replace(",", "."))
                raw_name = m.group(2)
                used_spans.append(m.span())
                _register_entry(raw_name, qty, shift_at(m.start()))

            # Kiểm tra phần chữ còn dư (VD: nhắc tên món nhưng thiếu số ly)
            rest = seg
            for a, b in reversed(used_spans):
                rest = rest[:a] + " , " + rest[b:]
            for chunk in re.split(r"[,;.]|\bva\b", rest):
                name_only = _clean_name(_SHIFT_RE.sub(" ", chunk).strip())
                if len(name_only) < 3:
                    continue
                found, _, _ = _match_menu_item(name_only, active_menu, inactive_menu)
                if found:
                    questions.append(f"Bạn bán bao nhiêu ly “{found.ten_mon}”?")
                    if pending is None:
                        pending = {
                            "type": "missing_qty",
                            "ma_mon": found.ma_mon,
                            "ten_mon": found.ten_mon,
                            "ca_ban": seg_default_shift,
                        }
            continue

        # Xử lý hỗn hợp hoặc câu chỉ có tên món mà thiếu số ly
        for sub_clean in sub_parts:
            nf = _NAME_FIRST_RE.match(sub_clean)
            if nf:
                qty = float(nf.group(2).replace(",", "."))
                _register_entry(nf.group(1), qty, seg_default_shift)
                continue
            name_only = _clean_name(sub_clean)
            if len(name_only) >= 3:
                found, cands, stopped = _match_menu_item(name_only, active_menu, inactive_menu)
                if found:
                    questions.append(f"Bạn bán bao nhiêu ly “{found.ten_mon}”?")
                    if pending is None:
                        pending = {
                            "type": "missing_qty",
                            "ma_mon": found.ma_mon,
                            "ten_mon": found.ten_mon,
                            "ca_ban": seg_default_shift,
                        }
                elif stopped:
                    questions.append(
                        f"Món “{stopped.ten_mon}” hiện đang ngừng bán. Bạn mở bán lại ở trang Thực đơn nếu muốn ghi nhận nhé."
                    )
                elif cands:
                    opts = ", ".join(f"“{c.ten_mon}”" for c in cands)
                    questions.append(f"“{name_only}” là món nào ({opts}) và bán bao nhiêu ly?")

    if not items and not questions:
        questions.append("Mình chưa thấy số ly nào trong câu. Bạn gõ theo mẫu: “ca sáng bán 30 bạc xỉu, 12 đen đá”.")

    return {"items": items, "questions": questions, "pending": pending}


def _try_parse_with_gemini(
    text: str,
    active_menu: List[MenuItem],
    previous_items: List[Dict[str, Any]],
    gemini_prev_id: Optional[str],
) -> Optional[Tuple[Dict[str, Any], Optional[str]]]:
    """
    Thử phân tích tin nhắn bán hàng bằng Google Gemini (nếu đã cấu hình `GEMINI_API_KEY`).
    Luôn kiểm tra chặt `ma_mon` hợp lệ trong thực đơn đang bán; trả None nếu không có key hoặc gặp lỗi để fallback mượt.
    """
    api_key = settings.GEMINI_API_KEY
    if not api_key:
        return None

    menu_catalog = [
        {"ma_mon": m.ma_mon, "ten_mon": m.ten_mon, "don_gia_ban": m.don_gia_ban}
        for m in active_menu
    ]
    system_prompt = (
        "Bạn là trợ lý nhập phiếu bán hàng cho quán cà phê. "
        "CHỈ được trích xuất các món có trong danh sách thực đơn cung cấp và KHÔNG tự đoán nếu tên món mơ hồ hoặc không tồn tại. "
        "KHÔNG trừ kho, chỉ lập dữ liệu xem trước.\n"
        "Trả về DUY NHẤT một đối tượng JSON hợp lệ (không bọc markdown) theo cấu trúc:\n"
        '{"items": [{"ma_mon": <int>, "so_luong_ly": <float>, "ca_ban": "SANG"|"CHIEU"|"TOI"}], '
        '"cau_hoi": <string hoặc null>, "merge_previous": <bool>, "tra_loi": <string ngắn gọn tiếng Việt>}'
    )
    user_payload = json.dumps(
        {
            "tin_nhan": text,
            "ca_mac_dinh": _shift_now(),
            "thuc_don_dang_ban": menu_catalog,
            "phieu_hien_tai": previous_items,
        },
        ensure_ascii=False,
    )

    raw_text = ""
    new_gemini_id: Optional[str] = None
    model = settings.GEMINI_AGENT_MODEL

    try:
        from google import genai  # type: ignore

        is_vertex_key = api_key.startswith("AQ.")
        client = genai.Client(
            api_key=api_key,
            vertexai=True if is_vertex_key else None,
            http_options={"timeout": 6000, "retry_options": {"attempts": 1}},
        )
        kwargs: Dict[str, Any] = {
            "model": model,
            "system_instruction": system_prompt,
            "input": user_payload,
            "timeout": 6.0,
        }
        if gemini_prev_id:
            kwargs["previous_interaction_id"] = gemini_prev_id
        interaction = client.interactions.create(**kwargs)
        raw_text = getattr(interaction, "output_text", None) or ""
        new_gemini_id = getattr(interaction, "id", None)
    except Exception:
        try:
            url = "https://generativelanguage.googleapis.com/v1beta/interactions"
            headers = {"x-goog-api-key": api_key, "Content-Type": "application/json"}
            payload: Dict[str, Any] = {
                "model": model,
                "system_instruction": system_prompt,
                "input": user_payload,
            }
            if gemini_prev_id:
                payload["previous_interaction_id"] = gemini_prev_id
            resp = requests.post(url, headers=headers, json=payload, timeout=10)
            if resp.status_code != 200:
                return None
            data = resp.json()
            new_gemini_id = data.get("id")
            parts = []
            for s in data.get("steps") or data.get("outputs") or []:
                if s.get("type") == "model_output":
                    for c in s.get("content") or []:
                        if c.get("type") == "text" and c.get("text"):
                            parts.append(c["text"])
                elif s.get("type") == "text" and s.get("text"):
                    parts.append(s["text"])
            raw_text = "\n".join(parts).strip()
        except Exception:
            return None

    if not raw_text:
        return None

    # Bóc JSON sạch nếu model lỡ bọc trong ```json ... ```
    cleaned = raw_text.strip()
    if cleaned.startswith("```"):
        cleaned = re.sub(r"^```(?:json)?\s*", "", cleaned)
        cleaned = re.sub(r"\s*```$", "", cleaned)

    try:
        parsed = json.loads(cleaned)
    except Exception:
        return None
    if not isinstance(parsed, dict):
        return None

    active_by_id = {m.ma_mon: m for m in active_menu}
    valid_items: List[Dict[str, Any]] = []
    for x in parsed.get("items") or []:
        if not isinstance(x, dict):
            continue
        try:
            mid = int(x.get("ma_mon"))
            qty = float(x.get("so_luong_ly") or x.get("so_ly") or 0)
        except (TypeError, ValueError):
            continue
        if mid not in active_by_id or qty <= 0:
            continue
        ca = str(x.get("ca_ban") or x.get("ca") or _shift_now()).strip().upper()
        if ca not in SHIFT_LABELS:
            ca = _shift_now()
        valid_items.append({
            "ma_mon": mid,
            "ten_mon": active_by_id[mid].ten_mon,
            "so_luong_ly": round(qty, 2),
            "ca_ban": ca,
        })

    return (
        {
            "items": valid_items,
            "cau_hoi": str(parsed.get("cau_hoi")).strip() if parsed.get("cau_hoi") else None,
            "tra_loi": str(parsed.get("tra_loi") or "").strip(),
            "merge_previous": bool(parsed.get("merge_previous", False)),
        },
        new_gemini_id,
    )


def _merge_items(existing: List[Dict[str, Any]], incoming: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    merged: Dict[Tuple[int, str], float] = {}
    for it in existing + incoming:
        mid = int(it["ma_mon"])
        ca = str(it.get("ca_ban") or it.get("ca") or "SANG").upper()
        qty = float(it.get("so_luong_ly") or it.get("so_ly") or 0.0)
        if mid > 0 and qty > 0:
            merged[(mid, ca)] = round(merged.get((mid, ca), 0.0) + qty, 2)
    return [
        {"ma_mon": mid, "so_luong_ly": qty, "ca_ban": ca}
        for (mid, ca), qty in merged.items()
    ]


def _xay_dung_phieu_xem_truoc(
    db: Session,
    items: List[Dict[str, Any]],
    active_by_id: Dict[int, MenuItem],
) -> Optional[PhieuXemTruocBanHangOut]:
    """Lập phiếu xem trước kèm mô phỏng BOM (KHÔNG trừ kho: cap_nhat_xuat_kho=False)."""
    merged = _merge_items([], items)
    if not merged:
        return None

    # Gom tổng theo ma_mon để chạy mô phỏng BOM (không trừ kho)
    totals_by_mon: Dict[int, float] = {}
    for it in merged:
        mid = it["ma_mon"]
        if mid not in active_by_id:
            continue
        totals_by_mon[mid] = round(totals_by_mon.get(mid, 0.0) + it["so_luong_ly"], 2)

    if not totals_by_mon:
        return None

    sim = mo_phong_boc_tach_bom(
        db,
        YeuCauMoPhongBom(
            danh_sach_mon_ban=[
                MonBanDauVao(ma_mon=mid, so_luong_ly=qty) for mid, qty in totals_by_mon.items()
            ],
            cap_nhat_xuat_kho=False,
        ),
    )

    shift_order = {"SANG": 0, "CHIEU": 1, "TOI": 2}
    lines: List[MonBanXemTruocOut] = []
    for it in merged:
        mon = active_by_id.get(it["ma_mon"])
        if not mon:
            continue
        qty = round(float(it["so_luong_ly"]), 2)
        ca = it["ca_ban"]
        lines.append(
            MonBanXemTruocOut(
                ma_mon=mon.ma_mon,
                ten_mon=mon.ten_mon,
                so_luong_ly=qty,
                so_ly=qty,
                ca_ban=ca,
                ca=ca,
                don_gia_ban=mon.don_gia_ban,
                thanh_tien=round(qty * mon.don_gia_ban, 2),
            )
        )
    lines.sort(key=lambda r: (shift_order.get(r.ca_ban, 9), r.ten_mon))

    primary_shift = lines[0].ca_ban if lines else _shift_now()
    return PhieuXemTruocBanHangOut(
        ca_ban=primary_shift,
        danh_sach_mon_ban=lines,
        items=lines,
        tong_so_ly_ban=sim.tong_so_ly_ban,
        tong_doanh_thu_du_kien=sim.tong_doanh_thu_du_kien,
        tong_chi_phi_nguyen_lieu=sim.tong_chi_phi_nguyen_lieu,
        loi_nhuan_gop_du_kien=sim.loi_nhuan_gop_du_kien,
        da_cap_nhat_kho=False,
        danh_sach_nguyen_lieu_tieu_hao=sim.danh_sach_nguyen_lieu_tieu_hao,
    )


def _tom_tat_phieu_text(lines: List[MonBanXemTruocOut]) -> str:
    groups: Dict[str, List[str]] = {}
    for ln in lines:
        groups.setdefault(ln.ca_ban, []).append(f"{_fmt_num(ln.so_luong_ly)} {ln.ten_mon}")
    summary = "; ".join(f"{SHIFT_LABELS.get(k, k)}: {', '.join(v)}" for k, v in groups.items())
    return (
        f"Mình hiểu là **{summary}**. "
        "Phiếu xem trước đã sẵn sàng ở bên cạnh (chưa trừ kho) — bạn kiểm tra rồi bấm **Xác nhận** nhé."
    )


def xu_ly_chat_ban_hang(db: Session, yeu_cau: YeuCauChatBanHang) -> PhanHoiChatBanHangOut:
    """Xử lý tin nhắn chatbox bán hàng, duy trì ngữ cảnh `interaction_id` và tuyệt đối không ghi kho."""
    khoi_tao_thuc_don_va_dinh_muc_bom(db)

    all_menu = db.query(MenuItem).order_by(MenuItem.ma_mon.asc()).all()
    active_menu = [m for m in all_menu if m.trang_thai]
    inactive_menu = [m for m in all_menu if not m.trang_thai]
    active_by_id = {m.ma_mon: m for m in active_menu}

    # Tạo hoặc tải phiên hội thoại
    interaction_id = (yeu_cau.interaction_id or "").strip() or f"chat-{uuid.uuid4().hex[:12]}"
    session_obj = (
        db.query(PhienChatBanHang)
        .filter(PhienChatBanHang.interaction_id == interaction_id)
        .first()
    )
    if not session_obj:
        session_obj = PhienChatBanHang(interaction_id=interaction_id)
        db.add(session_obj)
        db.flush()

    prev_items: List[Dict[str, Any]] = []
    if session_obj.du_lieu_phieu_json:
        try:
            prev_items = json.loads(session_obj.du_lieu_phieu_json) or []
        except Exception:
            prev_items = []

    pending_state: Optional[Dict[str, Any]] = None
    if session_obj.trang_thai_hoi_json:
        try:
            pending_state = json.loads(session_obj.trang_thai_hoi_json)
        except Exception:
            pending_state = None

    if not active_menu:
        db.commit()
        return PhanHoiChatBanHangOut(
            tra_loi="Quán chưa có món nào đang bán trong thực đơn. Vào trang **Thực đơn** để thêm món và công thức trước nhé.",
            phieu_xem_truoc=None,
            cau_hoi=None,
            interaction_id=interaction_id,
            che_do_xu_ly="LOCAL_NLP_PARSER",
        )

    norm_msg = _normalize(yeu_cau.tin_nhan)

    # 1. Xử lý yêu cầu hủy / làm mới phiếu đang xem trước
    if any(kw in norm_msg for kw in _RESET_KEYWORDS):
        session_obj.du_lieu_phieu_json = None
        session_obj.trang_thai_hoi_json = None
        session_obj.ngay_cap_nhat = datetime.now()
        db.commit()
        return PhanHoiChatBanHangOut(
            tra_loi="Đã xóa phiếu xem trước hiện tại. Bạn gõ lại số ly bán theo mẫu “ca sáng bán 30 bạc xỉu, 12 đen đá” nhé.",
            phieu_xem_truoc=None,
            cau_hoi=None,
            interaction_id=interaction_id,
            che_do_xu_ly="LOCAL_NLP_PARSER",
        )

    # 2. Nếu có câu hỏi đang chờ làm rõ ở lượt trước, thử giải đáp trực tiếp
    if pending_state:
        resolved_items: List[Dict[str, Any]] = []
        if pending_state.get("type") == "missing_qty":
            m_num = _NUMBER_ONLY_RE.match(norm_msg)
            if m_num:
                qty = float(m_num.group(1).replace(",", "."))
                mid = int(pending_state.get("ma_mon", 0))
                if qty > 0 and mid in active_by_id:
                    resolved_items.append({
                        "ma_mon": mid,
                        "ten_mon": active_by_id[mid].ten_mon,
                        "so_luong_ly": round(qty, 2),
                        "ca_ban": str(pending_state.get("ca_ban") or _shift_now()),
                    })
                elif qty <= 0:
                    return PhanHoiChatBanHangOut(
                        tra_loi="",
                        phieu_xem_truoc=_xay_dung_phieu_xem_truoc(db, prev_items, active_by_id),
                        cau_hoi="Số ly phải lớn hơn 0, bạn nhập lại giúp mình nhé.",
                        interaction_id=interaction_id,
                        che_do_xu_ly="LOCAL_NLP_PARSER",
                    )
        elif pending_state.get("type") == "disambiguate":
            cand_ids = set(pending_state.get("candidate_ids") or [])
            cand_menus = [m for m in active_menu if m.ma_mon in cand_ids]
            cleaned_ans = _clean_name(norm_msg)
            found, _, _ = _match_menu_item(cleaned_ans, cand_menus or active_menu, [])
            if found:
                resolved_items.append({
                    "ma_mon": found.ma_mon,
                    "ten_mon": found.ten_mon,
                    "so_luong_ly": float(pending_state.get("so_luong_ly") or 1),
                    "ca_ban": str(pending_state.get("ca_ban") or _shift_now()),
                })

        if resolved_items:
            combined = _merge_items(prev_items, resolved_items)
            phieu = _xay_dung_phieu_xem_truoc(db, combined, active_by_id)
            session_obj.du_lieu_phieu_json = json.dumps(combined, ensure_ascii=False)
            session_obj.trang_thai_hoi_json = None
            session_obj.ngay_cap_nhat = datetime.now()
            db.commit()
            return PhanHoiChatBanHangOut(
                tra_loi=_tom_tat_phieu_text(phieu.danh_sach_mon_ban) if phieu else "",
                phieu_xem_truoc=phieu,
                cau_hoi=None,
                interaction_id=interaction_id,
                che_do_xu_ly="LOCAL_NLP_PARSER",
            )

    # 3. Thử gọi Gemini Cloud trước (nếu có GEMINI_API_KEY)
    is_add_intent = any(kw in norm_msg for kw in _ADD_KEYWORDS) and bool(prev_items)
    gemini_out = _try_parse_with_gemini(
        text=yeu_cau.tin_nhan,
        active_menu=active_menu,
        previous_items=prev_items,
        gemini_prev_id=session_obj.gemini_interaction_id,
    )
    if gemini_out is not None:
        g_data, new_gid = gemini_out
        if new_gid:
            session_obj.gemini_interaction_id = new_gid
        g_items = g_data.get("items") or []
        final_items = _merge_items(prev_items, g_items) if (g_data.get("merge_previous") or is_add_intent) else g_items
        phieu = _xay_dung_phieu_xem_truoc(db, final_items, active_by_id) if final_items else None
        session_obj.du_lieu_phieu_json = json.dumps(final_items, ensure_ascii=False) if final_items else session_obj.du_lieu_phieu_json
        session_obj.trang_thai_hoi_json = None
        session_obj.ngay_cap_nhat = datetime.now()
        db.commit()
        tra_loi = g_data.get("tra_loi") or (_tom_tat_phieu_text(phieu.danh_sach_mon_ban) if phieu else "")
        return PhanHoiChatBanHangOut(
            tra_loi=tra_loi,
            phieu_xem_truoc=phieu,
            cau_hoi=g_data.get("cau_hoi"),
            interaction_id=interaction_id,
            che_do_xu_ly="GEMINI_CLOUD",
        )

    # 4. Bộ phân tích ngôn ngữ tiếng Việt cục bộ (luôn sẵn sàng 100% offline/CI)
    parsed = _parse_sales_local(yeu_cau.tin_nhan, active_menu, inactive_menu)
    new_items = parsed["items"]
    questions = parsed["questions"]
    new_pending = parsed["pending"]

    final_items = _merge_items(prev_items, new_items) if is_add_intent else new_items
    phieu = _xay_dung_phieu_xem_truoc(db, final_items, active_by_id) if final_items else None

    if final_items:
        session_obj.du_lieu_phieu_json = json.dumps(final_items, ensure_ascii=False)
    session_obj.trang_thai_hoi_json = json.dumps(new_pending, ensure_ascii=False) if new_pending else None
    session_obj.ngay_cap_nhat = datetime.now()
    db.commit()

    tra_loi = _tom_tat_phieu_text(phieu.danh_sach_mon_ban) if phieu else ""
    cau_hoi = " ".join(questions).strip() if questions else None

    return PhanHoiChatBanHangOut(
        tra_loi=tra_loi,
        phieu_xem_truoc=phieu,
        cau_hoi=cau_hoi,
        interaction_id=interaction_id,
        che_do_xu_ly="LOCAL_NLP_PARSER",
    )
