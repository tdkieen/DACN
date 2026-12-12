"""Bộ tách câu bán hàng dự phòng (chạy ngay trên giao diện, không cần AI).

Dùng khi Backend chưa có POST /ban-hang/chat hoặc không gọi được Gemini.
Nguyên tắc: tách "số + tên món", so khớp gần đúng với thực đơn; tên nào không chắc chắn thì HỎI LẠI, không tự đoán.

    >>> menu = [{"ma_mon": 1, "ten_mon": "Bạc xỉu"}, {"ma_mon": 2, "ten_mon": "Cà phê đen đá"}]
    >>> r = parse_sales_text("ca sáng bán 30 bạc xỉu, 12 đen đá", menu)
    >>> [(i["ma_mon"], i["so_ly"], i["ca"]) for i in r["items"]]
    [(1, 30.0, 'SANG'), (2, 12.0, 'SANG')]
"""

from __future__ import annotations

import difflib
import re
import unicodedata
from datetime import datetime

SHIFT_LABELS = {"SANG": "Ca sáng", "CHIEU": "Ca chiều", "TOI": "Ca tối"}
_SHIFT_WORDS = {"sang": "SANG", "trua": "CHIEU", "chieu": "CHIEU", "toi": "TOI", "dem": "TOI"}
_SHIFT_RE = re.compile(r"\b(?:ca|buoi)?\s*(sang|trua|chieu|toi|dem)\b")
# số (có thể có phần thập phân) + đơn vị tùy chọn + tên món (chữ và khoảng trắng)
_ITEM_RE = re.compile(r"(\d+(?:[.,]\d+)?)\s*(?:ly|coc|phan|cai|chai|x)?\s+([a-z][a-z ]*)")
_LEADING_STOP_WORDS = {"ban", "duoc", "da", "het", "khoang", "tong", "cong", "voi", "them", "nua", "hom", "nay", "va"}
# Không bỏ "da" (đá) ở cuối tên món để giữ nguyên "cà phê đen đá", "cà phê sữa đá", "bạc xỉu đá"
_TRAILING_STOP_WORDS = {"ban", "duoc", "het", "khoang", "tong", "cong", "voi", "them", "nua", "hom", "nay", "va"}


def normalize(text: str) -> str:
    """Bỏ dấu, chữ thường, gom khoảng trắng: 'Cà phê Đen đá' -> 'ca phe den da'."""
    s = unicodedata.normalize("NFD", str(text or "")).replace("đ", "d").replace("Đ", "D")
    s = "".join(ch for ch in s if unicodedata.category(ch) != "Mn").lower()
    s = re.sub(r"[^a-z0-9.,;\s]", " ", s)
    return re.sub(r"\s+", " ", s).strip()


def shift_now(now: datetime | None = None) -> str:
    h = (now or datetime.now()).hour
    return "SANG" if h < 12 else ("CHIEU" if h < 18 else "TOI")


def _clean_name(raw: str) -> str:
    words = [w for w in raw.split() if w]
    # bỏ từ thừa ở đầu và cuối ("ban 30 bac xiu ca sang" -> "bac xiu")
    while words and (words[-1] in _TRAILING_STOP_WORDS or words[-1] in _SHIFT_WORDS or words[-1] in ("ca", "buoi")):
        words.pop()
    while words and words[0] in _LEADING_STOP_WORDS:
        words.pop(0)
    # cắt ở từ nối "va"
    if "va" in words:
        words = words[: words.index("va")]
    return " ".join(words)


def match_menu(name: str, menu: list[dict]) -> tuple[dict | None, list[dict]]:
    """Trả (món khớp chắc chắn, danh sách món gần giống để hỏi lại)."""
    key = normalize(name)
    if not key:
        return None, []
    table = {normalize(m.get("ten_mon", "")): m for m in menu}
    if key in table:
        return table[key], []
    # tên gõ tắt nằm trọn trong đúng một tên món ("den da" ⊂ "ca phe den da")
    contains = [m for k, m in table.items() if key in k or k in key]
    if len(contains) == 1:
        return contains[0], []
    close = difflib.get_close_matches(key, list(table.keys()), n=3, cutoff=0.6)
    if len(close) == 1 and not contains:
        return table[close[0]], []
    if close and difflib.SequenceMatcher(None, key, close[0]).ratio() >= 0.85 and len(contains) <= 1:
        return table[close[0]], []
    candidates = contains or [table[c] for c in close]
    return None, candidates[:3]


def parse_sales_text(text: str, menu: list[dict], now: datetime | None = None) -> dict:
    """Tách câu thành các dòng bán hàng.

    Trả về {"items": [{ma_mon, ten_mon, so_ly, ca}], "questions": [str], "unknown": [str]}.
    """
    n = normalize(text)
    items: list[dict] = []
    questions: list[str] = []
    unknown: list[str] = []
    if not n:
        return {"items": [], "questions": ["Bạn bán những món nào, mỗi món bao nhiêu ly?"], "unknown": []}

    shifts = [(m.start(), _SHIFT_WORDS[m.group(1)]) for m in _SHIFT_RE.finditer(n)]
    default_shift = shifts[0][1] if shifts else shift_now(now)

    def shift_at(pos: int) -> str:
        before = [s for p, s in shifts if p <= pos]
        return before[-1] if before else default_shift

    used_spans: list[tuple[int, int]] = []
    for m in _ITEM_RE.finditer(n):
        qty = float(m.group(1).replace(",", "."))
        name = _clean_name(m.group(2))
        used_spans.append(m.span())
        if not name:
            continue
        if qty <= 0:
            questions.append(f"Số ly của “{name}” phải lớn hơn 0, bạn kiểm tra lại giúp mình nhé.")
            continue
        found, cands = match_menu(name, menu)
        if found:
            items.append({
                "ma_mon": int(found.get("ma_mon")),
                "ten_mon": str(found.get("ten_mon", "")),
                "so_ly": qty,
                "ca": shift_at(m.start()),
            })
        elif cands:
            opts = ", ".join(f"“{c.get('ten_mon')}”" for c in cands)
            questions.append(f"“{name}” là món nào: {opts}?")
            unknown.append(name)
        else:
            questions.append(f"Mình không thấy món “{name}” trong thực đơn. Bạn gõ lại đúng tên món, hoặc thêm món ở trang Thực đơn nhé.")
            unknown.append(name)

    # Phần còn lại có chữ mà không có số: có thể là tên món thiếu số lượng
    rest = n
    for a, b in reversed(used_spans):
        rest = rest[:a] + " , " + rest[b:]
    for chunk in re.split(r"[,;.]|\bva\b", rest):
        name = _clean_name(_SHIFT_RE.sub(" ", chunk).strip())
        if len(name) < 3:
            continue
        found, _ = match_menu(name, menu)
        if found:
            questions.append(f"Bạn bán bao nhiêu ly “{found.get('ten_mon')}”?")

    if not items and not questions:
        questions.append("Mình chưa thấy số ly nào trong câu. Bạn gõ theo mẫu: “ca sáng bán 30 bạc xỉu, 12 đen đá”.")
    return {"items": items, "questions": questions, "unknown": unknown}
