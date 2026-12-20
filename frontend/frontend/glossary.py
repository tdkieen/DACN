"""Từ điển thuật ngữ dễ hiểu cho người không quen quản lý kho.

Nhãn hiển thị (cột 1) thay cho thuật ngữ gốc trên giao diện; câu giải thích (cột 2) hiện trong tooltip ⓘ.
Nội dung giải thích chính thức (Ngô Kế Nhật Trường – AI & Data): mỗi thuật ngữ gồm 1 câu ngắn dễ hiểu kèm ví dụ thực tế quán cà phê.
Đồng bộ với `backend/app/services/tu_dien_thuat_ngu.py` để giao diện và Chatbox AI giải thích nhất quán.
"""

from __future__ import annotations

from datetime import date, timedelta

# khóa: (nhãn hiển thị, giải thích ngắn kèm ví dụ)
GLOSSARY: dict[str, tuple[str, str]] = {
    "mape": (
        "Sai số dự báo",
        "Trung bình mỗi ngày dự báo lệch bao nhiêu phần trăm so với lượng quán dùng thật (MAPE); độ chính xác = 100% trừ sai số. "
        "Ví dụ: dự báo 10 kg nhưng thực tế dùng 9 kg là lệch 11%. Dưới 10% là rất tốt, 10–20% là tốt.",
    ),
    "rop": (
        "Mức cần đặt thêm",
        "Ngưỡng tồn kho báo hiệu cần đặt hàng ngay để hàng về kịp trước khi hết, tính bằng lượng dùng mỗi ngày nhân thời gian giao cộng lượng dự phòng. "
        "Ví dụ: mỗi ngày dùng 2 kg cà phê, nhà cung cấp giao trong 3 ngày, giữ dự phòng 2 kg → tồn xuống 8 kg là cần đặt thêm.",
    ),
    "safety_stock": (
        "Lượng dự phòng",
        "Lượng nguyên liệu giữ thêm trong kho để quán không bị thiếu hàng khi khách đông đột xuất hoặc nhà cung cấp giao trễ. "
        "Ví dụ: dự kiến 3 ngày dùng 6 kg cà phê nhưng vẫn giữ thêm 2 kg dự phòng cho cuối tuần bán chạy.",
    ),
    "ton_toi_da": (
        "Tồn tối đa",
        "Mức tồn kho cao nhất nên giữ cho một nguyên liệu nhằm tránh đọng vốn và hạn chế hàng quá hạn bỏ đi. "
        "Ví dụ: sữa tươi chỉ nên giữ tối đa 30 hộp (đủ dùng khoảng 5–6 ngày) thay vì nhập 100 hộp dễ bị hết hạn.",
    ),
    "mcdm": (
        "Điểm tổng hợp",
        "Điểm từ 0 đến 100 chấm tự động cho mỗi nhà cung cấp dựa trên giá (40%), thời gian giao (30%), chất lượng (15%) và uy tín (15%) — điểm càng cao càng nên chọn. "
        "Ví dụ: NCC A đạt 87 điểm, NCC B đạt 79 điểm → hệ thống ưu tiên gợi ý NCC A.",
    ),
    "moq": (
        "Mua tối thiểu",
        "Số lượng ít nhất nhà cung cấp yêu cầu cho mỗi lần đặt hàng; nếu quán cần ít hơn, hệ thống tự làm tròn lên mức này. "
        "Ví dụ: kho chỉ cần thêm 4 hộp sữa nhưng mua tối thiểu là 6 hộp thì phiếu đề xuất sẽ đặt 6 hộp.",
    ),
    "lead_time": (
        "Thời gian giao",
        "Số ngày tính từ lúc gửi đơn đặt hàng đến khi nguyên liệu được giao tới quán. "
        "Ví dụ: đặt hàng sáng thứ Hai, thứ Tư hàng về kho → thời gian giao là 2 ngày.",
    ),
    "fefo": (
        "Hết hạn trước, dùng trước",
        "Khi xuất kho bán hàng, hệ thống tự động trừ lô có hạn sử dụng gần nhất trước để tránh bỏ hàng quá hạn. "
        "Ví dụ: kho còn lô sữa hạn 15/12 và lô hạn 25/12 → hệ thống tự trừ lô 15/12 trước.",
    ),
    "gia_von": (
        "Giá vốn mỗi ly",
        "Tổng tiền nguyên liệu cần để pha một ly đồ uống theo công thức, giúp quán biết lãi gộp từng món. "
        "Ví dụ: 20 g cà phê + 30 ml sữa đặc + 1 ly nhựa hết khoảng 8.500 ₫, bán 35.000 ₫ sẽ lãi gộp 26.500 ₫.",
    ),
    "uoc_luong": (
        "Dự báo ước lượng",
        "Khi quán mới mở chưa đủ 42 ngày bán hàng, hệ thống nhân số ly ước tính mỗi ngày bạn nhập với công thức, rồi tự chuyển sang mô hình AI khi đủ dữ liệu. "
        "Ví dụ: ước tính bán 30 ly bạc xỉu/ngày (20 g cà phê/ly) → dự báo tạm cần 0,6 kg cà phê/ngày.",
    ),
    "che_do_ket_hop": (
        "Dự báo kết hợp",
        "Khi quán đã có từ 1 đến 41 ngày bán hàng thật, hệ thống pha trộn dần giữa số bán thực tế và số ước lượng ban đầu cho tới khi đủ 42 ngày để chạy mô hình AI. "
        "Ví dụ: sau 21 ngày bán thật, hệ thống lấy 50% theo thực tế và 50% theo ước lượng ban đầu.",
    ),
    "bom": (
        "Công thức pha chế",
        "Bảng định lượng nguyên liệu cần để pha đúng 1 ly đồ uống, giúp hệ thống tự động trừ kho chính xác khi bán hàng. "
        "Ví dụ: 1 ly Bạc Xỉu gồm 20 g cà phê, 40 ml sữa đặc, 60 ml sữa tươi và 1 ly nhựa.",
    ),
    "pos": (
        "Phiếu bán hàng",
        "Bản ghi số ly đã bán theo từng ca (sáng, chiều, tối) để tính doanh thu và trừ nguyên liệu khỏi kho theo công thức. "
        "Ví dụ: ca sáng bán 30 bạc xỉu, 12 đen đá → bấm Xác nhận để ghi 1 phiếu và trừ kho đúng 1 lần.",
    ),
    "du_bao_het_hang": (
        "Ngày dự đoán hết hàng",
        "Ngày tồn kho dự kiến chạm mức 0 dựa trên tồn hiện tại, hàng đang giao đúng hạn và tốc độ tiêu thụ dự báo từng ngày của mô hình AI. "
        "Ví dụ: kho còn 12 kg cà phê, dự báo dùng 4,5–5 kg/ngày → dự đoán sẽ hết vào 3 ngày tới.",
    ),
    "moc_chuan_bi": (
        "Mốc chuẩn bị trước 5 ngày",
        "Thời điểm lùi lại 5 ngày trước ngày dự đoán hết hàng để chủ quán kiểm kê, lập duyệt phiếu đề xuất và gửi đơn kịp thời gian giao của nhà cung cấp. "
        "Ví dụ: dự đoán hết ngày 20/12 → cần bắt đầu chuẩn bị từ ngày 15/12.",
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
    ("Điểm ROP", "Mức cần đặt thêm"),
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
