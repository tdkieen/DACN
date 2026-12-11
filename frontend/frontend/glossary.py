"""Từ điển thuật ngữ dễ hiểu cho người không quen quản lý kho.

Nhãn hiển thị (cột 1) thay cho thuật ngữ gốc trên giao diện; câu giải thích (cột 2) hiện trong tooltip ⓘ.
Nội dung giải thích là bản nháp để giao diện chạy được; Trường (AI & Data) sẽ viết bản chính thức,
khi đó chỉ cần sửa chuỗi trong GLOSSARY, không phải đụng tới các trang.
"""

from __future__ import annotations

from datetime import date, timedelta

# khóa: (nhãn hiển thị, giải thích ngắn kèm ví dụ)
GLOSSARY: dict[str, tuple[str, str]] = {
    "rop": (
        "Mức cần đặt thêm",
        "Khi tồn kho xuống bằng hoặc dưới mức này thì nên đặt hàng ngay, để hàng về kịp trước khi hết. "
        "Ví dụ: mỗi ngày dùng 2 kg, nhà cung cấp giao sau 3 ngày, dự phòng 2 kg → mức cần đặt thêm = 2 × 3 + 2 = 8 kg.",
    ),
    "safety_stock": (
        "Lượng dự phòng",
        "Lượng hàng giữ thêm để không bị hết khi bán chạy bất ngờ hoặc nhà cung cấp giao trễ. "
        "Ví dụ: giữ thêm 2 kg cà phê dù dự báo chỉ cần 6 kg.",
    ),
    "mcdm": (
        "Điểm tổng hợp",
        "Điểm 0 đến 100 chấm cho mỗi nhà cung cấp, gộp giá (40%), thời gian giao (30%), chất lượng (15%) và uy tín (15%). "
        "Điểm càng cao càng nên chọn.",
    ),
    "moq": (
        "Mua tối thiểu",
        "Số lượng ít nhất nhà cung cấp chịu bán trong một lần đặt. "
        "Ví dụ: cần 3 hộp nhưng mua tối thiểu là 6 hộp thì phải đặt 6 hộp.",
    ),
    "lead_time": (
        "Thời gian giao",
        "Số ngày từ lúc đặt hàng tới lúc hàng về quán. Ví dụ: đặt thứ Hai, giao thứ Năm → 3 ngày.",
    ),
    "fefo": (
        "Hết hạn trước, dùng trước",
        "Khi xuất kho, lô có hạn sử dụng gần nhất được trừ trước để không bị bỏ hàng hết hạn. "
        "Ví dụ: còn 2 lô sữa hạn 10/12 và 20/12 thì dùng lô 10/12 trước.",
    ),
    "gia_von": (
        "Giá vốn mỗi ly",
        "Tổng tiền nguyên liệu để pha một ly theo công thức. Ví dụ: 18 g cà phê + 30 ml sữa đặc ≈ 7.500 ₫.",
    ),
    "uoc_luong": (
        "Dự báo ước lượng",
        "Quán chưa đủ 42 ngày bán hàng nên hệ thống dùng số ly ước tính mỗi ngày do bạn nhập nhân với công thức. "
        "Đủ dữ liệu, hệ thống tự chuyển sang mô hình học máy.",
    ),
}


_PLAIN = [
    ("Điểm tổng hợp MCDM", "Điểm tổng hợp"),
    ("Điểm MCDM", "Điểm tổng hợp"),
    ("điểm MCDM", "điểm tổng hợp"),
    ("MCDM", "điểm tổng hợp"),
    ("Safety Stock", "lượng dự phòng"),
    ("safety stock", "lượng dự phòng"),
    ("Lead time", "Thời gian giao"),
    ("lead time", "thời gian giao"),
    ("điểm đặt hàng lại (ROP)", "mức cần đặt thêm"),
    ("Sắp chạm ROP", "Sắp tới mức cần đặt"),
    ("dưới ROP", "dưới mức cần đặt thêm"),
    ("ROP", "mức cần đặt thêm"),
    ("MOQ", "mua tối thiểu"),
    ("FEFO", "hết hạn trước dùng trước"),
]


def plain(text: str) -> str:
    """Đổi thuật ngữ trong câu chữ do Backend/AI sinh ra sang cách nói dễ hiểu."""
    s = str(text or "")
    for a, b in _PLAIN:
        s = s.replace(a, b)
    return s


def label(key: str) -> str:
    return GLOSSARY.get(key, (key, ""))[0]


def explain(key: str) -> str:
    return GLOSSARY.get(key, ("", ""))[1]


# Hạn sử dụng gợi ý theo danh mục nguyên liệu (số ngày kể từ hôm nay).
# Kiên sẽ dùng cùng bảng này ở backend khi người dùng bỏ trống ô hạn sử dụng.
DEFAULT_SHELF_LIFE_DAYS: dict[str, int] = {
    "cà phê": 180,
    "sữa & kem": 10,
    "sữa": 10,
    "siro & xốt": 365,
    "bột & topping": 180,
    "trà": 365,
    "bao bì": 730,
    "trái cây": 5,
}
DEFAULT_SHELF_LIFE_FALLBACK = 30


def shelf_life_days(category: str | None) -> int:
    key = str(category or "").strip().lower()
    if key in DEFAULT_SHELF_LIFE_DAYS:
        return DEFAULT_SHELF_LIFE_DAYS[key]
    for k, v in DEFAULT_SHELF_LIFE_DAYS.items():
        if k in key or key and key in k:
            return v
    return DEFAULT_SHELF_LIFE_FALLBACK


def suggest_expiry(category: str | None, today: date | None = None) -> str:
    """Ngày hết hạn gợi ý dạng YYYY-MM-DD (đúng định dạng của ô <input type=date>)."""
    base = today or date.today()
    return (base + timedelta(days=shelf_life_days(category))).isoformat()
