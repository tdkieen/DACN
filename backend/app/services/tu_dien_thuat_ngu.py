"""
Từ điển giải thích thuật ngữ quản lý kho quán cà phê (đồng bộ với `frontend/frontend/glossary.py`).
Phụ trách: Ngô Kế Nhật Trường – AI & Data

Mỗi thuật ngữ gồm:
- `khoa`: mã chuẩn dùng cho tooltip ⓘ trên giao diện và tra cứu API.
- `thuat_ngu_goc`: thuật ngữ chuyên ngành (ROP, Safety Stock, MCDM, MOQ, Lead time, FEFO...).
- `nhan_hien_thi`: cách gọi tiếng Việt thân thiện cho chủ quán & nhân viên.
- `giai_thich`: 1 câu giải thích ngắn dễ hiểu kèm `Ví dụ:` thực tế quán cà phê.
- `tu_dong_nghia`: các từ khóa để Chatbox AI & bộ tìm kiếm nhận diện chính xác câu hỏi.
"""

from __future__ import annotations

import re
import unicodedata
from typing import Any, Dict, List, Optional


def _norm(text: str) -> str:
    s = unicodedata.normalize("NFD", str(text or "")).replace("đ", "d").replace("Đ", "D")
    s = "".join(ch for ch in s if unicodedata.category(ch) != "Mn").lower()
    s = re.sub(r"[^a-z0-9\s]", " ", s)
    return re.sub(r"\s+", " ", s).strip()


TU_DIEN_THUAT_NGU: List[Dict[str, Any]] = [
    {
        "khoa": "mape",
        "thuat_ngu_goc": "MAPE (Mean Absolute Percentage Error)",
        "nhan_hien_thi": "Sai số dự báo",
        "giai_thich": (
            "Trung bình mỗi ngày dự báo lệch bao nhiêu phần trăm so với lượng quán dùng thật; độ chính xác = 100% trừ sai số. "
            "Ví dụ: dự báo 10 kg nhưng thực tế dùng 9 kg là lệch 11%. Dưới 10% là rất tốt, 10–20% là tốt."
        ),
        "tu_dong_nghia": ["mape", "sai so du bao", "do chinh xac du bao", "du bao dung khong"],
    },
    {
        "khoa": "rop",
        "thuat_ngu_goc": "ROP (Reorder Point)",
        "nhan_hien_thi": "Mức cần đặt thêm",
        "giai_thich": (
            "Ngưỡng tồn kho báo hiệu cần đặt hàng ngay để hàng về kịp trước khi hết, tính bằng lượng dùng mỗi ngày nhân thời gian giao cộng lượng dự phòng. "
            "Ví dụ: mỗi ngày dùng 2 kg cà phê, nhà cung cấp giao trong 3 ngày, giữ dự phòng 2 kg → tồn xuống 8 kg là cần đặt thêm."
        ),
        "tu_dong_nghia": ["rop", "reorder point", "muc can dat them", "diem dat hang lai", "dat hang lai"],
    },
    {
        "khoa": "safety_stock",
        "thuat_ngu_goc": "Safety Stock",
        "nhan_hien_thi": "Lượng dự phòng",
        "giai_thich": (
            "Lượng nguyên liệu giữ thêm trong kho để quán không bị thiếu hàng khi khách đông đột xuất hoặc nhà cung cấp giao trễ. "
            "Ví dụ: dự kiến 3 ngày dùng 6 kg cà phê nhưng vẫn giữ thêm 2 kg dự phòng cho cuối tuần bán chạy."
        ),
        "tu_dong_nghia": ["safety stock", "ton an toan", "luong du phong", "du phong", "muc ton an toan"],
    },
    {
        "khoa": "ton_toi_da",
        "thuat_ngu_goc": "Max Stock",
        "nhan_hien_thi": "Tồn tối đa",
        "giai_thich": (
            "Mức tồn kho cao nhất nên giữ cho một nguyên liệu nhằm tránh đọng vốn và hạn chế hàng quá hạn bỏ đi. "
            "Ví dụ: sữa tươi chỉ nên giữ tối đa 30 hộp (đủ dùng khoảng 5–6 ngày) thay vì nhập 100 hộp dễ bị hết hạn."
        ),
        "tu_dong_nghia": ["max stock", "ton toi da", "muc ton toi da", "ton tran"],
    },
    {
        "khoa": "mcdm",
        "thuat_ngu_goc": "MCDM",
        "nhan_hien_thi": "Điểm tổng hợp",
        "giai_thich": (
            "Điểm từ 0 đến 100 chấm tự động cho mỗi nhà cung cấp dựa trên giá (40%), thời gian giao (30%), chất lượng (15%) và uy tín (15%) — điểm càng cao càng nên chọn. "
            "Ví dụ: NCC A đạt 87 điểm, NCC B đạt 79 điểm → hệ thống ưu tiên gợi ý NCC A."
        ),
        "tu_dong_nghia": ["mcdm", "diem tong hop", "cham diem ncc", "diem mcdm", "xep hang nha cung cap"],
    },
    {
        "khoa": "moq",
        "thuat_ngu_goc": "MOQ (Minimum Order Quantity)",
        "nhan_hien_thi": "Mua tối thiểu",
        "giai_thich": (
            "Số lượng ít nhất nhà cung cấp yêu cầu cho mỗi lần đặt hàng; nếu quán cần ít hơn, hệ thống tự làm tròn lên mức này. "
            "Ví dụ: kho chỉ cần thêm 4 hộp sữa nhưng mua tối thiểu là 6 hộp thì phiếu đề xuất sẽ đặt 6 hộp."
        ),
        "tu_dong_nghia": ["moq", "mua toi thieu", "dat toi thieu", "so luong dat toi thieu", "minimum order"],
    },
    {
        "khoa": "lead_time",
        "thuat_ngu_goc": "Lead Time",
        "nhan_hien_thi": "Thời gian giao",
        "giai_thich": (
            "Số ngày tính từ lúc gửi đơn đặt hàng đến khi nguyên liệu được giao tới quán. "
            "Ví dụ: đặt hàng sáng thứ Hai, thứ Tư hàng về kho → thời gian giao là 2 ngày."
        ),
        "tu_dong_nghia": ["lead time", "leadtime", "thoi gian giao", "thoi gian giao hang", "so ngay giao"],
    },
    {
        "khoa": "fefo",
        "thuat_ngu_goc": "FEFO (First Expired, First Out)",
        "nhan_hien_thi": "Hết hạn trước, dùng trước",
        "giai_thich": (
            "Khi xuất kho bán hàng, hệ thống tự động trừ lô có hạn sử dụng gần nhất trước để tránh bỏ hàng quá hạn. "
            "Ví dụ: kho còn lô sữa hạn 15/12 và lô hạn 25/12 → hệ thống tự trừ lô 15/12 trước."
        ),
        "tu_dong_nghia": ["fefo", "het han truoc", "het han truoc dung truoc", "first expired"],
    },
    {
        "khoa": "gia_von",
        "thuat_ngu_goc": "COGS / Giá vốn",
        "nhan_hien_thi": "Giá vốn mỗi ly",
        "giai_thich": (
            "Tổng tiền nguyên liệu cần để pha một ly đồ uống theo công thức, giúp quán biết lãi gộp từng món. "
            "Ví dụ: 20 g cà phê + 30 ml sữa đặc + 1 ly nhựa hết khoảng 8.500 ₫, bán 35.000 ₫ sẽ lãi gộp 26.500 ₫."
        ),
        "tu_dong_nghia": ["gia von", "gia von moi ly", "cogs", "chi phi pha che"],
    },
    {
        "khoa": "uoc_luong",
        "thuat_ngu_goc": "Cold-Start Forecast",
        "nhan_hien_thi": "Dự báo ước lượng",
        "giai_thich": (
            "Khi quán mới mở chưa đủ 42 ngày bán hàng, hệ thống nhân số ly ước tính mỗi ngày bạn nhập với công thức, rồi tự chuyển sang mô hình AI khi đủ dữ liệu. "
            "Ví dụ: ước tính bán 30 ly bạc xỉu/ngày (20 g cà phê/ly) → dự báo tạm cần 0,6 kg cà phê/ngày."
        ),
        "tu_dong_nghia": ["uoc luong", "du bao uoc luong", "cold start", "quan moi", "42 ngay"],
    },
    {
        "khoa": "che_do_ket_hop",
        "thuat_ngu_goc": "Hybrid Cold-Start",
        "nhan_hien_thi": "Dự báo kết hợp",
        "giai_thich": (
            "Khi quán đã có từ 1 đến 41 ngày bán hàng thật, hệ thống pha trộn dần giữa số bán thực tế và số ước lượng ban đầu cho tới khi đủ 42 ngày để chạy mô hình AI. "
            "Ví dụ: sau 21 ngày bán thật, hệ thống lấy 50% theo thực tế và 50% theo ước lượng ban đầu."
        ),
        "tu_dong_nghia": ["ket hop", "du bao ket hop", "che do ket hop"],
    },
    {
        "khoa": "bom",
        "thuat_ngu_goc": "BOM (Bill of Materials)",
        "nhan_hien_thi": "Công thức pha chế",
        "giai_thich": (
            "Bảng định lượng nguyên liệu cần để pha đúng 1 ly đồ uống, giúp hệ thống tự động trừ kho chính xác khi bán hàng. "
            "Ví dụ: 1 ly Bạc Xỉu gồm 20 g cà phê, 40 ml sữa đặc, 60 ml sữa tươi và 1 ly nhựa."
        ),
        "tu_dong_nghia": ["bom", "dinh muc", "dinh muc bom", "cong thuc pha che", "bill of materials"],
    },
    {
        "khoa": "pos",
        "thuat_ngu_goc": "POS (Point of Sale)",
        "nhan_hien_thi": "Phiếu bán hàng",
        "giai_thich": (
            "Bản ghi số ly đã bán theo từng ca (sáng, chiều, tối) để tính doanh thu và trừ nguyên liệu khỏi kho theo công thức. "
            "Ví dụ: ca sáng bán 30 bạc xỉu, 12 đen đá → bấm Xác nhận để ghi 1 phiếu và trừ kho đúng 1 lần."
        ),
        "tu_dong_nghia": ["pos", "hoa don pos", "phieu ban hang"],
    },
    {
        "khoa": "du_bao_het_hang",
        "thuat_ngu_goc": "Stockout Date Prediction",
        "nhan_hien_thi": "Ngày dự đoán hết hàng",
        "giai_thich": (
            "Ngày tồn kho dự kiến chạm mức 0 dựa trên tồn hiện tại, hàng đang giao đúng hạn và tốc độ tiêu thụ dự báo từng ngày của mô hình AI. "
            "Ví dụ: kho còn 12 kg cà phê, dự báo dùng 4,5–5 kg/ngày → dự đoán sẽ hết vào 3 ngày tới."
        ),
        "tu_dong_nghia": ["ngay het hang", "du bao het hang", "het hang", "stockout", "bao gio het"],
    },
    {
        "khoa": "moc_chuan_bi",
        "thuat_ngu_goc": "5-Day Preparation Window",
        "nhan_hien_thi": "Mốc chuẩn bị trước 5 ngày",
        "giai_thich": (
            "Thời điểm lùi lại 5 ngày trước ngày dự đoán hết hàng để chủ quán kiểm kê, lập duyệt phiếu đề xuất và gửi đơn kịp thời gian giao của nhà cung cấp. "
            "Ví dụ: dự đoán hết ngày 20/12 → cần bắt đầu chuẩn bị từ ngày 15/12."
        ),
        "tu_dong_nghia": ["chuan bi 5 ngay", "moc chuan bi", "huong chuan bi", "truoc 5 ngay"],
    },
]

_BY_KEY: Dict[str, Dict[str, Any]] = {item["khoa"]: item for item in TU_DIEN_THUAT_NGU}


def lay_toan_bo_thuat_ngu() -> List[Dict[str, str]]:
    """Trả về toàn bộ danh sách thuật ngữ cho API / tooltip / tài liệu."""
    return [
        {
            "khoa": item["khoa"],
            "thuat_ngu_goc": item["thuat_ngu_goc"],
            "nhan_hien_thi": item["nhan_hien_thi"],
            "giai_thich": item["giai_thich"],
        }
        for item in TU_DIEN_THUAT_NGU
    ]


def tra_cuu_thuat_ngu(tu_khoa: Optional[str] = None) -> List[Dict[str, str]]:
    """Tìm một hoặc nhiều thuật ngữ khớp từ khóa tự nhiên (VD: 'ROP là gì', 'lượng dự phòng', 'FEFO và MOQ')."""
    if not tu_khoa or not str(tu_khoa).strip():
        return lay_toan_bo_thuat_ngu()

    q = _norm(tu_khoa)
    if not q:
        return lay_toan_bo_thuat_ngu()

    if q in _BY_KEY:
        item = _BY_KEY[q]
        return [
            {
                "khoa": item["khoa"],
                "thuat_ngu_goc": item["thuat_ngu_goc"],
                "nhan_hien_thi": item["nhan_hien_thi"],
                "giai_thich": item["giai_thich"],
            }
        ]

    matched: List[Dict[str, str]] = []
    padded_q = f" {q} "
    for item in TU_DIEN_THUAT_NGU:
        candidates = [item["khoa"], _norm(item["nhan_hien_thi"]), _norm(item["thuat_ngu_goc"])] + [
            _norm(s) for s in item["tu_dong_nghia"]
        ]
        hit = False
        for c in candidates:
            if not c:
                continue
            if len(c) <= 4:
                if f" {c} " in padded_q:
                    hit = True
                    break
            else:
                if c in q or (len(q) >= 4 and q in c):
                    hit = True
                    break
        if hit:
            matched.append(
                {
                    "khoa": item["khoa"],
                    "thuat_ngu_goc": item["thuat_ngu_goc"],
                    "nhan_hien_thi": item["nhan_hien_thi"],
                    "giai_thich": item["giai_thich"],
                }
            )
    return matched
