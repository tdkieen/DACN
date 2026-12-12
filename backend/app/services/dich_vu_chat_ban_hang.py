"""
Dịch vụ Chatbox Trợ lý AI Đa Năng & Lập Phiếu Bán Hàng Gemini (`dich_vu_chat_ban_hang.py`)
Phụ trách: Ngô Kế Nhật Trường – AI & Data

Kiến trúc 2 chế độ tự động chuyển đổi (Gemini Cloud Function Calling + Trợ lý cục bộ dự phòng):
1. Chế độ Google Gemini Cloud (`GEMINI_CLOUD` – khi có `GEMINI_API_KEY`):
   - Sử dụng Gemini Interactions API (`google-genai` SDK >= 2.30.1 hoặc REST `v1beta/interactions`),
     tái sử dụng mẫu vòng lặp Function Calling từ `_goi_gemini_cloud_function_calling` trong
     `dich_vu_ke_hoach_bo_sung.py`.
   - Duy trì `previous_interaction_id` xuyên suốt các bước gọi tool và nhiều lượt hội thoại.
   - 7 tool an toàn 100% CHỈ ĐỌC / XEM TRƯỚC (TUYỆT ĐỐI KHÔNG có tool ghi kho, ghi POS, đặt hàng hay thanh toán):
     (1) `lay_thuc_don`: lấy thực đơn đang bán, món ngừng bán, giá bán, kèm tùy chọn công thức pha chế & giá vốn.
     (2) `xem_truoc_phieu_ban`: gọi `mo_phong_boc_tach_bom(..., cap_nhat_xuat_kho=False)` để lập phiếu xem trước.
     (3) `hoi_lai_nguoi_dung`: hỏi lại khi tên món mơ hồ, không có trong thực đơn, ngừng bán hoặc thiếu số ly.
     (4) `tra_cuu_ton_kho`: tra cứu tồn kho hiện tại, mức cần đặt thêm, cảnh báo thiếu/dư và lô hàng sắp hết hạn.
     (5) `tra_cuu_du_bao_va_nha_cung_cap`: tra cứu dự báo nhu cầu 7 ngày (ML/Ước lượng/Kết hợp) và nhà cung cấp gợi ý.
     (6) `tra_cuu_ban_hang_gan_day`: xem thống kê số ly, doanh thu và món bán chạy gần đây.
     (7) `giai_thich_thuat_ngu`: tra cứu giải thích chuẩn kèm ví dụ thực tế cho các thuật ngữ quản lý kho.
2. Chế độ Dự phòng cục bộ (`LOCAL_NLP_PARSER` – khi tắt `GEMINI_API_KEY` hoặc mất kết nối):
   - Hỗ trợ đầy đủ cả lập phiếu bán hàng (regex + `difflib.get_close_matches` + nhận diện ca sáng/chiều/tối +
     hỏi lại khi mơ hồ/không khớp) lẫn hỏi đáp đa năng (thuật ngữ, thực đơn/giá/công thức, tồn kho/hết hạn,
     dự báo/nhà cung cấp, doanh thu gần đây, kiểm tra đủ nguyên liệu pha chế).

NGUYÊN TẮC BẤT BIẾN (Human-in-the-loop):
- AI chỉ tra cứu và lập PHIẾU XEM TRƯỚC (`da_cap_nhat_kho=False`). Kho chỉ bị trừ khi người dùng bấm Xác nhận.
"""

from __future__ import annotations

import difflib
import json
import math
import re
import unicodedata
import uuid
from collections import defaultdict
from datetime import date, datetime, timedelta
from typing import Any, Dict, List, Optional, Tuple

import requests
from sqlalchemy.orm import Session

from app.core.config import settings
from app.models.ingredient import Ingredient
from app.models.inventory import Batch
from app.models.recipe import LichSuBanHang, MenuItem, RecipeBOM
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
    lay_thuc_don_kem_dinh_muc_bom,
    mo_phong_boc_tach_bom,
)
from app.services.tu_dien_thuat_ngu import lay_toan_bo_thuat_ngu, tra_cuu_thuat_ngu

# ==============================================================================
# 1. HẰNG SỐ, SYSTEM PROMPT & KHAI BÁO CÁC TOOL AN TOÀN (CHỈ ĐỌC / XEM TRƯỚC)
# ==============================================================================

SHIFT_LABELS = {"SANG": "Ca sáng", "CHIEU": "Ca chiều", "TOI": "Ca tối"}
_SHIFT_WORDS = {"sang": "SANG", "trua": "CHIEU", "chieu": "CHIEU", "toi": "TOI", "dem": "TOI"}
_SHIFT_RE = re.compile(r"\b(?:ca|buoi)?\s*(sang|trua|chieu|toi|dem)\b")
_UNIT_WORDS = {"ly", "coc", "phan", "cai", "chai"}
_QTY_FIRST_RE = re.compile(r"(-?\d+(?:[.,]\d+)?)\s*(?:(?:ly|coc|phan|cai|chai|x)\b)?\s+((?:(?!\bva\b)[a-z])(?:(?!\bva\b)[a-z ])*)")
_NAME_FIRST_RE = re.compile(r"^([a-z][a-z ]*?)\s*[:\-]?\s*(-?\d+(?:[.,]\d+)?)\s*(?:ly|coc|phan|cai|chai)?$")
_NUMBER_ONLY_RE = re.compile(r"^\s*(-?\d+(?:[.,]\d+)?)\s*(?:ly|coc|phan|cai|chai)?\s*$")
_FEASIBILITY_RE = re.compile(
    r"(?:co\s+)?du\s+(?:nguyen lieu\s+)?(?:de\s+)?(?:lam|pha|ban)\s+(\d+(?:[.,]\d+)?)\s*(?:ly|coc|phan)?\s+([a-z][a-z\s]+)"
)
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

SYSTEM_INSTRUCTION_CHAT_BAN_HANG = (
    "Bạn là **Trợ lý AI Gemini** thông minh, tự nhiên và hiểu biết rộng (tương tự Gemini / ChatGPT), "
    "được tích hợp trực tiếp vào hệ thống quản lý quán cà phê.\n\n"
    "Khả năng của bạn:\n"
    "1. **Trò chuyện & giải đáp MỌI chủ đề tự do**: Bạn có thể trả lời bất kỳ câu hỏi nào của người dùng — "
    "từ kiến thức tổng quát, đời sống, công thức pha chế, sáng tạo đồ uống mới, viết bài/caption quảng cáo, "
    "tư vấn kinh doanh F&B, toán học, lập trình, dịch thuật, kể chuyện, cho tới trò chuyện hằng ngày. "
    "Hãy trả lời tự nhiên, thông minh, linh hoạt bằng tiếng Việt — KHÔNG trả lời máy móc hay gò bó theo khuôn mẫu cứng.\n"
    "2. **Tra cứu dữ liệu thật của quán bằng các tool CHỈ ĐỌC** (chỉ gọi tool khi người dùng hỏi về dữ liệu thực tế của quán):\n"
    "   - `lay_thuc_don`: xem thực đơn đang bán, món ngừng bán, giá bán; đặt `kem_cong_thuc=true` khi cần công thức pha chế, giá vốn & lãi gộp.\n"
    "   - `tra_cuu_ton_kho`: kiểm tra tồn kho hiện tại, nguyên liệu sắp hết / dưới mức cần đặt thêm, lượng dự phòng và lô sắp hết hạn.\n"
    "   - `tra_cuu_du_bao_va_nha_cung_cap`: xem dự báo nhu cầu 7 ngày (ML / Ước lượng / Kết hợp, tiến độ x/42 ngày) và nhà cung cấp gợi ý.\n"
    "   - `tra_cuu_ban_hang_gan_day`: xem doanh thu, số ly, phiếu bán hàng gần đây và món bán chạy.\n"
    "   - `giai_thich_thuat_ngu`: tra cứu câu giải thích chuẩn kèm ví dụ cho các thuật ngữ quản lý kho trong hệ thống.\n"
    "3. **Lập phiếu bán hàng XEM TRƯỚC** (chỉ gọi khi người dùng muốn ghi nhận số ly đã bán):\n"
    "   - Gọi `lay_thuc_don` để đối chiếu đúng `ma_mon`, rồi gọi `xem_truoc_phieu_ban` (CHỈ xem trước, KHÔNG trừ kho). "
    "Nếu người dùng muốn thêm/bổ sung món vào phiếu đang xem thì đặt `gop_voi_phieu_truoc=true`.\n"
    "   - BẮT BUỘC gọi `hoi_lai_nguoi_dung` khi người dùng ghi phiếu bán hàng mà gặp: món không có trong thực đơn, "
    "tên món mơ hồ khớp >= 2 món, món đã ngừng bán, hoặc thiếu/sai số ly (<= 0). Không tự đoán món.\n\n"
    "Nguyên tắc an toàn:\n"
    "- KHÔNG bao giờ bịa số liệu tồn kho, doanh thu hay mã món của quán — khi hỏi dữ liệu của quán thì luôn gọi tool để lấy số thật.\n"
    "- TUYỆT ĐỐI KHÔNG trừ kho, không tự xác nhận hóa đơn, không đặt hàng hay thanh toán. Sau khi lập phiếu xem trước, nhắc người dùng kiểm tra rồi bấm **Xác nhận**.\n"
    "- Nhận diện ca bán: sáng -> `SANG`, trưa/chiều -> `CHIEU`, tối/đêm -> `TOI`; nếu không nêu ca thì dùng ca mặc định trong ngữ cảnh phiên.\n"
    "- Khi nói về quản lý kho, ưu tiên ngôn ngữ dễ hiểu ('mức cần đặt thêm', 'lượng dự phòng', 'mua tối thiểu', 'điểm tổng hợp', 'hết hạn trước dùng trước')."
)

SALES_TOOL_DECLARATIONS: List[Dict[str, Any]] = [
    {
        "type": "function",
        "name": "lay_thuc_don",
        "description": (
            "Lấy danh sách các món đồ uống hiện có trong thực đơn của quán (mã món, tên món, danh mục, giá bán), "
            "danh sách món đã ngừng bán, và tùy chọn kèm công thức pha chế & giá vốn mỗi ly."
        ),
        "parameters": {
            "type": "object",
            "properties": {
                "chi_lay_dang_ban": {
                    "type": "boolean",
                    "description": "True để ưu tiên danh sách món đang bán (vẫn kèm tên các món ngừng bán để cảnh báo).",
                },
                "kem_cong_thuc": {
                    "type": "boolean",
                    "description": "True khi người dùng hỏi về công thức pha chế, định lượng nguyên liệu, giá vốn hoặc lãi gộp mỗi ly.",
                },
            },
            "required": [],
        },
    },
    {
        "type": "function",
        "name": "xem_truoc_phieu_ban",
        "description": (
            "Lập phiếu bán hàng XEM TRƯỚC và mô phỏng lượng nguyên liệu sẽ bị trừ theo công thức "
            "(cap_nhat_xuat_kho=False, TUYỆT ĐỐI KHÔNG trừ kho). "
            "Chỉ gọi với các mã món hợp lệ đang bán và số lượng ly > 0."
        ),
        "parameters": {
            "type": "object",
            "properties": {
                "danh_sach_mon_ban": {
                    "type": "array",
                    "description": "Danh sách các dòng món bán đã đối chiếu chính xác với thực đơn.",
                    "items": {
                        "type": "object",
                        "properties": {
                            "ma_mon": {
                                "type": "integer",
                                "description": "Mã món chính xác lấy từ tool lay_thuc_don.",
                            },
                            "so_luong_ly": {
                                "type": "number",
                                "description": "Số ly đã bán (phải lớn hơn 0).",
                            },
                            "ca_ban": {
                                "type": "string",
                                "enum": ["SANG", "CHIEU", "TOI"],
                                "description": "Ca bán: SANG (sáng), CHIEU (trưa/chiều), TOI (tối/đêm).",
                            },
                        },
                        "required": ["ma_mon", "so_luong_ly", "ca_ban"],
                    },
                },
                "gop_voi_phieu_truoc": {
                    "type": "boolean",
                    "description": "True nếu người dùng muốn thêm/bổ sung món vào phiếu xem trước của lượt trước.",
                },
            },
            "required": ["danh_sach_mon_ban"],
        },
    },
    {
        "type": "function",
        "name": "hoi_lai_nguoi_dung",
        "description": (
            "Hỏi lại người dùng để làm rõ khi ghi phiếu bán hàng gặp món không có trong thực đơn, tên món mơ hồ khớp nhiều món, "
            "món đã ngừng bán, thiếu số lượng ly hoặc số lượng không hợp lệ. Không tự đoán."
        ),
        "parameters": {
            "type": "object",
            "properties": {
                "cau_hoi": {
                    "type": "string",
                    "description": "Câu hỏi ngắn gọn, lịch sự bằng tiếng Việt để người dùng xác nhận hoặc bổ sung.",
                },
                "ly_do": {
                    "type": "string",
                    "enum": [
                        "KHONG_CO_TRONG_THUC_DON",
                        "TEN_MON_MO_HO",
                        "THIEU_SO_LUONG",
                        "SO_LUONG_KHONG_HOP_LE",
                        "MON_NGUNG_BAN",
                        "KHAC",
                    ],
                    "description": "Lý do cần hỏi lại người dùng.",
                },
                "goi_y_mon": {
                    "type": "array",
                    "items": {"type": "string"},
                    "description": "Danh sách tên món gần giống trong thực đơn (nếu tên món bị mơ hồ).",
                },
            },
            "required": ["cau_hoi"],
        },
    },
    {
        "type": "function",
        "name": "tra_cuu_ton_kho",
        "description": (
            "Tra cứu CHỈ ĐỌC tình hình tồn kho nguyên liệu hiện tại, nguyên liệu sắp hết (dưới mức cần đặt thêm), "
            "lượng dự phòng, tồn dư và các lô hàng sắp hết hạn / quá hạn theo nguyên tắc hết hạn trước dùng trước."
        ),
        "parameters": {
            "type": "object",
            "properties": {
                "tu_khoa": {
                    "type": "string",
                    "description": "Tên nguyên liệu hoặc danh mục cần tìm (bỏ trống để xem tổng quan toàn kho).",
                },
                "chi_lay_canh_bao": {
                    "type": "boolean",
                    "description": "True để chỉ lọc các nguyên liệu đang thiếu hàng hoặc tồn dư.",
                },
                "kem_lo_sap_het_han": {
                    "type": "boolean",
                    "description": "True để kèm danh sách lô hàng sắp hết hạn (<= 7 ngày) hoặc đã quá hạn.",
                },
            },
            "required": [],
        },
    },
    {
        "type": "function",
        "name": "tra_cuu_du_bao_va_nha_cung_cap",
        "description": (
            "Tra cứu CHỈ ĐỌC dự báo nhu cầu 7 ngày tới (kèm chế độ ML / Ước lượng / Kết hợp và tiến độ dữ liệu x/42 ngày) "
            "cùng nhà cung cấp gợi ý tốt nhất theo điểm tổng hợp (giá, thời gian giao, mua tối thiểu)."
        ),
        "parameters": {
            "type": "object",
            "properties": {
                "tu_khoa_nguyen_lieu": {
                    "type": "string",
                    "description": "Tên nguyên liệu cần xem dự báo và so sánh nhà cung cấp (bỏ trống để xem tổng quan).",
                },
            },
            "required": [],
        },
    },
    {
        "type": "function",
        "name": "tra_cuu_ban_hang_gan_day",
        "description": (
            "Tra cứu CHỈ ĐỌC lịch sử bán hàng gần đây: số phiếu, tổng số ly, doanh thu hôm nay và các món bán chạy."
        ),
        "parameters": {
            "type": "object",
            "properties": {
                "gioi_han": {
                    "type": "integer",
                    "description": "Số dòng giao dịch bán hàng gần nhất cần thống kê (mặc định 50, tối đa 200).",
                },
            },
            "required": [],
        },
    },
    {
        "type": "function",
        "name": "giai_thich_thuat_ngu",
        "description": (
            "Tra cứu CHỈ ĐỌC giải thích ngắn gọn bằng tiếng Việt kèm ví dụ thực tế cho các thuật ngữ quản lý kho "
            "(ROP / mức cần đặt thêm, Safety Stock / lượng dự phòng, MCDM / điểm tổng hợp, MOQ / mua tối thiểu, "
            "Lead time / thời gian giao, FEFO, giá vốn, dự báo quán mới, công thức pha chế)."
        ),
        "parameters": {
            "type": "object",
            "properties": {
                "tu_khoa": {
                    "type": "string",
                    "description": "Thuật ngữ người dùng đang hỏi (VD: 'ROP', 'FEFO', 'MOQ', 'lượng dự phòng'). Bỏ trống để xem tất cả.",
                },
            },
            "required": [],
        },
    },
]


# ==============================================================================
# 2. HÀM TIỆN ÍCH CHUẨN HÓA VĂN BẢN & XÂY DỰNG PHIẾU XEM TRƯỚC
# ==============================================================================

def _normalize(text: str) -> str:
    s = unicodedata.normalize("NFD", str(text or "")).replace("đ", "d").replace("Đ", "D")
    s = "".join(ch for ch in s if unicodedata.category(ch) != "Mn").lower()
    s = re.sub(r"[^a-z0-9.,;:\-\s?]", " ", s)
    return re.sub(r"\s+", " ", s).strip()


def _normalize_plain(text: str) -> str:
    return _normalize(text).replace("?", " ").strip()


def _shift_now(now: Optional[datetime] = None) -> str:
    h = (now or datetime.now()).hour
    return "SANG" if h < 12 else ("CHIEU" if h < 18 else "TOI")


def _fmt_num(val: float) -> str:
    x = round(float(val or 0.0), 2)
    return str(int(x)) if x == int(x) else str(x).replace(".", ",")


def _fmt_money(val: float) -> str:
    x = round(float(val or 0.0))
    return f"{x:,.0f}".replace(",", ".") + " ₫"


def _clean_name(raw: str) -> str:
    words = [w for w in raw.strip(" :-.,;?").split() if w]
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


def _merge_items(existing: List[Dict[str, Any]], incoming: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    merged: Dict[Tuple[int, str], float] = {}
    for it in existing + incoming:
        mid = int(it["ma_mon"])
        ca = str(it.get("ca_ban") or it.get("ca") or "SANG").upper()
        if ca not in SHIFT_LABELS:
            ca = "SANG"
        qty = float(it.get("so_luong_ly") or it.get("so_ly") or 0.0)
        if mid > 0 and math.isfinite(qty) and qty > 0:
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
    """Lập phiếu xem trước kèm mô phỏng BOM (TUYỆT ĐỐI KHÔNG trừ kho: cap_nhat_xuat_kho=False)."""
    merged = _merge_items([], items)
    if not merged:
        return None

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


# ==============================================================================
# 3. CÀI ĐẶT 7 TOOL AN TOÀN (CHỈ ĐỌC / XEM TRƯỚC) CHO GEMINI FUNCTION CALLING
# ==============================================================================

def tool_lay_thuc_don(
    db: Session,
    chi_lay_dang_ban: bool = True,
    kem_cong_thuc: bool = False,
) -> Dict[str, Any]:
    """Tool 1: Lấy thực đơn đang bán, món ngừng bán, giá bán (và công thức + giá vốn nếu cần)."""
    if kem_cong_thuc:
        full_menu = lay_thuc_don_kem_dinh_muc_bom(db)
        dang_ban = [
            {
                "ma_mon": m.ma_mon,
                "ten_mon": m.ten_mon,
                "danh_muc": m.danh_muc or "",
                "don_gia_ban": float(m.don_gia_ban or 0.0),
                "gia_von_moi_ly": float(m.gia_von_nguyen_lieu or 0.0),
                "ty_suat_lai_gop_pct": float(m.ty_suat_loi_nhuan_gop or 0.0),
                "cong_thuc": [
                    {
                        "ten_nguyen_lieu": r.ten_nguyen_lieu,
                        "dinh_luong": r.so_luong_tieu_hao,
                        "don_vi_tinh": r.don_vi_tinh,
                    }
                    for r in m.cong_thuc_bom
                ],
            }
            for m in full_menu
            if m.trang_thai
        ]
        ngung_ban = [
            {"ma_mon": m.ma_mon, "ten_mon": m.ten_mon}
            for m in full_menu
            if not m.trang_thai
        ]
        result: Dict[str, Any] = {
            "tong_so_mon_dang_ban": len(dang_ban),
            "thuc_don_dang_ban": dang_ban,
            "mon_dang_ngung_ban": ngung_ban,
        }
        if not chi_lay_dang_ban:
            result["tong_so_mon"] = len(full_menu)
        return result

    all_menu = db.query(MenuItem).order_by(MenuItem.ma_mon.asc()).all()
    dang_ban = [
        {
            "ma_mon": m.ma_mon,
            "ten_mon": m.ten_mon,
            "danh_muc": m.danh_muc or "",
            "don_gia_ban": float(m.don_gia_ban or 0.0),
        }
        for m in all_menu
        if m.trang_thai
    ]
    ngung_ban = [
        {"ma_mon": m.ma_mon, "ten_mon": m.ten_mon}
        for m in all_menu
        if not m.trang_thai
    ]
    result = {
        "tong_so_mon_dang_ban": len(dang_ban),
        "thuc_don_dang_ban": dang_ban,
        "mon_dang_ngung_ban": ngung_ban,
    }
    if not chi_lay_dang_ban:
        result["tong_so_mon"] = len(all_menu)
    return result


def tool_xem_truoc_phieu_ban(
    db: Session,
    danh_sach_mon_ban: List[Dict[str, Any]],
    active_by_id: Dict[int, MenuItem],
    inactive_by_id: Dict[int, MenuItem],
    prev_items: List[Dict[str, Any]],
    gop_voi_phieu_truoc: bool,
    default_shift: str,
    state_holder: Dict[str, Any],
) -> Dict[str, Any]:
    """
    Tool 2: Mô phỏng phiếu bán hàng (gọi `mo_phong_boc_tach_bom` với `cap_nhat_xuat_kho=False`).
    Guardrails: chỉ chấp nhận `ma_mon` đang bán và `so_luong_ly > 0`; không bao giờ trừ kho.
    """
    if not isinstance(danh_sach_mon_ban, list) or not danh_sach_mon_ban:
        return {"loi": "Danh sách món bán đang rỗng. Hãy gọi hoi_lai_nguoi_dung để hỏi lại món và số ly."}

    valid_items: List[Dict[str, Any]] = []
    discontinued_names: List[str] = []
    invalid_entries: List[str] = []

    for row in danh_sach_mon_ban:
        if not isinstance(row, dict):
            continue
        try:
            mid = int(row.get("ma_mon"))
            qty = float(row.get("so_luong_ly") if row.get("so_luong_ly") is not None else (row.get("so_ly") or 0))
        except (TypeError, ValueError):
            invalid_entries.append(str(row))
            continue

        if mid in inactive_by_id:
            discontinued_names.append(inactive_by_id[mid].ten_mon)
            continue
        if mid not in active_by_id:
            invalid_entries.append(f"ma_mon={mid} không có trong thực đơn đang bán")
            continue
        if not math.isfinite(qty) or qty <= 0:
            invalid_entries.append(f"{active_by_id[mid].ten_mon}: số ly phải lớn hơn 0")
            continue

        ca = str(row.get("ca_ban") or row.get("ca") or default_shift).strip().upper()
        if ca not in SHIFT_LABELS:
            ca = default_shift
        valid_items.append({
            "ma_mon": mid,
            "ten_mon": active_by_id[mid].ten_mon,
            "so_luong_ly": round(qty, 2),
            "ca_ban": ca,
        })

    if not valid_items:
        return {
            "loi": "Không có dòng món hợp lệ nào để lập phiếu xem trước.",
            "mon_ngung_ban": discontinued_names,
            "chi_tiet_loi": invalid_entries,
        }

    final_items = _merge_items(prev_items, valid_items) if gop_voi_phieu_truoc else _merge_items([], valid_items)
    phieu = _xay_dung_phieu_xem_truoc(db, final_items, active_by_id)
    if phieu is None:
        return {"loi": "Không thể mô phỏng bóc tách công thức cho danh sách món đã chọn."}

    state_holder["phieu_xem_truoc"] = phieu
    state_holder["items"] = final_items

    thieu_kho = [
        {
            "ten_nguyen_lieu": nl.ten_nguyen_lieu,
            "don_vi_tinh": nl.don_vi_tinh,
            "tong_luong_tieu_hao": nl.tong_luong_tieu_hao,
            "ton_kho_hien_tai": nl.ton_kho_hien_tai,
            "ton_kho_sau_tieu_hao": nl.ton_kho_sau_tieu_hao,
        }
        for nl in phieu.danh_sach_nguyen_lieu_tieu_hao
        if not nl.du_ton_kho_dap_ung or nl.ton_kho_sau_tieu_hao < 0
    ]

    return {
        "trang_thai": "DA_LAP_PHIEU_XEM_TRUOC",
        "da_cap_nhat_kho": False,
        "tong_so_ly_ban": phieu.tong_so_ly_ban,
        "tong_doanh_thu_du_kien": phieu.tong_doanh_thu_du_kien,
        "tong_chi_phi_nguyen_lieu": phieu.tong_chi_phi_nguyen_lieu,
        "loi_nhuan_gop_du_kien": phieu.loi_nhuan_gop_du_kien,
        "danh_sach_mon_ban": [
            {
                "ma_mon": ln.ma_mon,
                "ten_mon": ln.ten_mon,
                "so_luong_ly": ln.so_luong_ly,
                "ca_ban": ln.ca_ban,
                "thanh_tien": ln.thanh_tien,
            }
            for ln in phieu.danh_sach_mon_ban
        ],
        "so_nguyen_lieu_se_tru": len(phieu.danh_sach_nguyen_lieu_tieu_hao),
        "canh_bao_thieu_kho": thieu_kho,
        "mon_ngung_ban_bi_bo_qua": discontinued_names,
        "chi_tiet_bi_bo_qua": invalid_entries,
    }


def tool_hoi_lai_nguoi_dung(
    cau_hoi: str,
    ly_do: Optional[str],
    goi_y_mon: Optional[List[str]],
    state_holder: Dict[str, Any],
) -> Dict[str, Any]:
    """Tool 3: Ghi nhận câu hỏi làm rõ trả về cho người dùng (không tự đoán)."""
    q = str(cau_hoi or "").strip()
    if not q:
        q = "Bạn vui lòng nêu rõ tên món trong thực đơn và số ly đã bán giúp mình nhé."

    existing_qs: List[str] = state_holder.setdefault("cau_hoi_list", [])
    if q not in existing_qs:
        existing_qs.append(q)
    state_holder["cau_hoi"] = " ".join(existing_qs).strip()

    return {
        "trang_thai": "DA_GHI_NHAN_CAU_HOI",
        "cau_hoi": q,
        "ly_do": ly_do or "KHAC",
        "goi_y_mon": goi_y_mon or [],
    }


def tool_tra_cuu_ton_kho(
    db: Session,
    tu_khoa: Optional[str] = None,
    chi_lay_canh_bao: bool = False,
    kem_lo_sap_het_han: bool = True,
) -> Dict[str, Any]:
    """Tool 4 (CHỈ ĐỌC): Tra cứu tồn kho hiện tại, mức cần đặt thêm, cảnh báo thiếu/dư & lô sắp hết hạn."""
    from app.services.inventory_service import get_ingredients

    all_items = get_ingredients(db)
    kw = _normalize_plain(tu_khoa or "")

    filtered = all_items
    if kw:
        kw_tokens = [w for w in kw.split() if len(w) >= 2]
        filtered = [
            it for it in all_items
            if kw in _normalize_plain(it.ten_nguyen_lieu)
            or kw in _normalize_plain(it.danh_muc or "")
            or (kw_tokens and all(tok in _normalize_plain(f"{it.ten_nguyen_lieu} {it.danh_muc or ''}") for tok in kw_tokens))
        ]
    if chi_lay_canh_bao:
        filtered = [it for it in filtered if it.tinh_trang in ("NGUY_CO_THIEU", "TON_DU")]

    status_labels = {
        "NGUY_CO_THIEU": "Thiếu hàng (cần đặt thêm)",
        "TON_DU": "Tồn dư",
        "AN_TOAN": "Đủ hàng",
    }

    rows = [
        {
            "ma_nguyen_lieu": it.ma_nguyen_lieu,
            "ten_nguyen_lieu": it.ten_nguyen_lieu,
            "danh_muc": it.danh_muc or "",
            "don_vi_tinh": it.don_vi_tinh,
            "ton_kho_hien_tai": round(float(it.ton_kho_hien_tai), 2),
            "luong_du_phong": round(float(it.muc_ton_an_toan), 2),
            "ton_toi_da": round(float(it.muc_ton_toi_da), 2),
            "muc_can_dat_them": round(float(it.diem_dat_hang_lai_rop), 2),
            "nhu_cau_du_bao_7_ngay": round(float(it.nhu_cau_du_bao_7ngay), 2),
            "so_luong_goi_y_dat": round(float(it.so_luong_can_bo_sung), 2),
            "tinh_trang": it.tinh_trang,
            "tinh_trang_hien_thi": status_labels.get(it.tinh_trang, it.tinh_trang),
        }
        for it in filtered[:20]
    ]

    lo_sap_het_han: List[Dict[str, Any]] = []
    if kem_lo_sap_het_han:
        today = date.today()
        batches = (
            db.query(Batch)
            .join(Ingredient)
            .filter(
                Batch.so_luong_con_lai > 0,
                Batch.han_su_dung != None,  # noqa: E711
                Batch.han_su_dung <= today + timedelta(days=7),
            )
            .order_by(Batch.han_su_dung.asc())
            .all()
        )
        for b in batches:
            if kw and kw not in _normalize_plain(b.ingredient.ten_nguyen_lieu):
                continue
            so_ngay = (b.han_su_dung - today).days
            lo_sap_het_han.append({
                "ten_nguyen_lieu": b.ingredient.ten_nguyen_lieu,
                "ma_lo": b.ma_lo_nha_cung_cap or f"LH-{b.ma_lo_hang:04d}",
                "so_luong_con_lai": round(float(b.so_luong_con_lai), 2),
                "don_vi_tinh": b.ingredient.don_vi_tinh,
                "han_su_dung": b.han_su_dung.isoformat(),
                "so_ngay_con_lai": so_ngay,
                "trang_thai": "Đã quá hạn" if so_ngay < 0 else ("Hết hạn hôm nay" if so_ngay == 0 else f"Còn {so_ngay} ngày"),
            })

    return {
        "tong_nguyen_lieu_toan_kho": len(all_items),
        "so_nguyen_lieu_thieu_hang": sum(1 for x in all_items if x.tinh_trang == "NGUY_CO_THIEU"),
        "so_nguyen_lieu_ton_du": sum(1 for x in all_items if x.tinh_trang == "TON_DU"),
        "danh_sach_ton_kho": rows,
        "lo_sap_het_han_hoac_qua_han": lo_sap_het_han[:10],
    }


def tool_tra_cuu_du_bao_va_nha_cung_cap(
    db: Session,
    tu_khoa_nguyen_lieu: Optional[str] = None,
) -> Dict[str, Any]:
    """Tool 5 (CHỈ ĐỌC): Tra cứu dự báo 7 ngày tới (kèm chế độ ML/Ước lượng/Kết hợp) và nhà cung cấp gợi ý."""
    from app.services.dashboard_service import get_forecast_summary_7_days
    from app.services.supplier_service import evaluate_suppliers_mcdm

    fc_list = get_forecast_summary_7_days(db)
    kw = _normalize_plain(tu_khoa_nguyen_lieu or "")

    matched = fc_list
    if kw:
        kw_tokens = [w for w in kw.split() if len(w) >= 2]
        matched = [
            f for f in fc_list
            if kw in _normalize_plain(f.ten_nguyen_lieu)
            or (kw_tokens and all(tok in _normalize_plain(f.ten_nguyen_lieu) for tok in kw_tokens))
        ]

    mode_labels = {
        "ML": "Mô hình AI (đủ dữ liệu)",
        "KET_HOP": "Kết hợp ước lượng & số bán thật",
        "UOC_LUONG": "Ước lượng theo số ly quán mới",
    }

    items: List[Dict[str, Any]] = []
    for fc in matched[:8]:
        mcdm = evaluate_suppliers_mcdm(db, fc.ma_nguyen_lieu)
        top_ncc = None
        if mcdm.nha_cung_cap_toi_uu:
            b = mcdm.nha_cung_cap_toi_uu
            top_ncc = {
                "ten_nha_cung_cap": b.ten_nha_cung_cap,
                "don_gia": float(b.don_gia),
                "thoi_gian_giao_ngay": int(b.thoi_gian_giao_hang),
                "mua_toi_thieu": float(b.so_luong_dat_toi_thieu),
                "diem_tong_hop": float(b.diem_tong_hop_mcdm),
            }
        items.append({
            "ma_nguyen_lieu": fc.ma_nguyen_lieu,
            "ten_nguyen_lieu": fc.ten_nguyen_lieu,
            "don_vi_tinh": fc.don_vi_tinh,
            "tong_du_bao_7_ngay": round(float(fc.tong_nhu_cau_7ngay), 2),
            "trung_binh_moi_ngay": round(float(fc.tong_nhu_cau_7ngay) / 7.0, 2),
            "che_do_du_bao": fc.che_do_du_bao,
            "che_do_hien_thi": mode_labels.get(fc.che_do_du_bao, fc.che_do_du_bao),
            "tien_do_du_lieu": f"{fc.so_ngay_du_lieu}/{fc.so_ngay_can} ngày",
            "nha_cung_cap_goi_y": top_ncc,
            "so_nha_cung_cap_bao_gia": len(mcdm.danh_sach_so_sanh),
        })

    return {
        "tong_so_nguyen_lieu_khop": len(matched),
        "du_bao_va_nha_cung_cap": items,
    }


def tool_tra_cuu_ban_hang_gan_day(
    db: Session,
    gioi_han: int = 50,
) -> Dict[str, Any]:
    """Tool 6 (CHỈ ĐỌC): Thống kê các phiếu bán hàng gần đây / hôm nay."""
    limit = max(1, min(int(gioi_han or 50), 200))
    rows = (
        db.query(LichSuBanHang)
        .order_by(LichSuBanHang.ngay_ban.desc(), LichSuBanHang.ma_ban_hang.desc())
        .limit(limit)
        .all()
    )
    if not rows:
        return {
            "co_du_lieu": False,
            "thong_bao": "Chưa có phiếu bán hàng nào được ghi nhận.",
        }

    menu_map = {m.ma_mon: m.ten_mon for m in db.query(MenuItem).all()}
    today = date.today()
    today_rows = [r for r in rows if r.ngay_ban == today]
    latest_date = rows[0].ngay_ban
    latest_day_rows = [r for r in rows if r.ngay_ban == latest_date]

    def _summarize(subset: List[LichSuBanHang]) -> Dict[str, Any]:
        by_mon: Dict[str, float] = defaultdict(float)
        invoices = set()
        total_cups = 0.0
        total_rev = 0.0
        for r in subset:
            invoices.add(r.ma_hoa_don_pos)
            total_cups += float(r.so_luong_ly or 0.0)
            total_rev += float(r.thanh_tien or 0.0)
            by_mon[menu_map.get(r.ma_mon, f"Món #{r.ma_mon}")] += float(r.so_luong_ly or 0.0)
        top = sorted(by_mon.items(), key=lambda kv: kv[1], reverse=True)[:5]
        return {
            "so_phieu": len(invoices),
            "tong_so_ly": round(total_cups, 2),
            "tong_doanh_thu": round(total_rev, 0),
            "mon_ban_chay": [{"ten_mon": k, "so_ly": round(v, 2)} for k, v in top],
        }

    from app.services.dich_vu_dinh_muc_bom import lay_lich_su_ban_hang_7_ngay_tu_chu_nhat
    tuan_cn = lay_lich_su_ban_hang_7_ngay_tu_chu_nhat(db, gioi_han_chi_tiet=20)

    return {
        "co_du_lieu": True,
        "ngay_ban_moi_nhat": latest_date.isoformat(),
        "hom_nay": _summarize(today_rows) if today_rows else None,
        "ngay_gan_nhat": _summarize(latest_day_rows),
        "tong_hop_gan_day": _summarize(rows),
        "tuan_7_ngay_tu_chu_nhat": {
            "tu_ngay": tuan_cn["tu_ngay"],
            "den_ngay": tuan_cn["den_ngay"],
            "so_ngay_co_du_lieu": tuan_cn["so_ngay_co_du_lieu"],
            "tong_so_phieu": tuan_cn["tong_so_phieu"],
            "tong_so_ly": tuan_cn["tong_so_ly"],
            "tong_doanh_thu": tuan_cn["tong_doanh_thu"],
            "theo_ngay": tuan_cn["theo_ngay"],
        },
    }


def tool_giai_thich_thuat_ngu(tu_khoa: Optional[str] = None) -> Dict[str, Any]:
    """Tool 7 (CHỈ ĐỌC): Tra cứu từ điển giải thích thuật ngữ quản lý kho kèm ví dụ."""
    found = tra_cuu_thuat_ngu(tu_khoa)
    return {
        "so_ket_qua": len(found),
        "thuat_ngu": found,
        "tat_ca_thuat_ngu_ho_tro": [t["nhan_hien_thi"] for t in lay_toan_bo_thuat_ngu()],
    }


def _thuc_thi_tool_ban_hang(
    db: Session,
    ten_tool: str,
    tham_so: Dict[str, Any],
    active_by_id: Dict[int, MenuItem],
    inactive_by_id: Dict[int, MenuItem],
    prev_items: List[Dict[str, Any]],
    default_shift: str,
    is_add_intent: bool,
    state_holder: Dict[str, Any],
) -> Dict[str, Any]:
    """Điều phối thực thi 1 trong 7 tool CHỈ ĐỌC / XEM TRƯỚC an toàn của Chatbox."""
    state_holder.setdefault("tools_called", []).append(ten_tool)

    if ten_tool == "lay_thuc_don":
        chi_lay = bool(tham_so.get("chi_lay_dang_ban", True))
        kem_ct = bool(tham_so.get("kem_cong_thuc", False))
        return tool_lay_thuc_don(db, chi_lay_dang_ban=chi_lay, kem_cong_thuc=kem_ct)

    if ten_tool == "xem_truoc_phieu_ban":
        ds_mon = tham_so.get("danh_sach_mon_ban") or []
        gop = bool(tham_so.get("gop_voi_phieu_truoc", False)) or (is_add_intent and bool(prev_items))
        return tool_xem_truoc_phieu_ban(
            db=db,
            danh_sach_mon_ban=ds_mon,
            active_by_id=active_by_id,
            inactive_by_id=inactive_by_id,
            prev_items=prev_items,
            gop_voi_phieu_truoc=gop,
            default_shift=default_shift,
            state_holder=state_holder,
        )

    if ten_tool == "hoi_lai_nguoi_dung":
        return tool_hoi_lai_nguoi_dung(
            cau_hoi=str(tham_so.get("cau_hoi") or ""),
            ly_do=tham_so.get("ly_do"),
            goi_y_mon=tham_so.get("goi_y_mon") if isinstance(tham_so.get("goi_y_mon"), list) else None,
            state_holder=state_holder,
        )

    if ten_tool == "tra_cuu_ton_kho":
        return tool_tra_cuu_ton_kho(
            db=db,
            tu_khoa=tham_so.get("tu_khoa"),
            chi_lay_canh_bao=bool(tham_so.get("chi_lay_canh_bao", False)),
            kem_lo_sap_het_han=bool(tham_so.get("kem_lo_sap_het_han", True)),
        )

    if ten_tool == "tra_cuu_du_bao_va_nha_cung_cap":
        return tool_tra_cuu_du_bao_va_nha_cung_cap(
            db=db,
            tu_khoa_nguyen_lieu=tham_so.get("tu_khoa_nguyen_lieu"),
        )

    if ten_tool == "tra_cuu_ban_hang_gan_day":
        return tool_tra_cuu_ban_hang_gan_day(
            db=db,
            gioi_han=int(tham_so.get("gioi_han") or 50),
        )

    if ten_tool == "giai_thich_thuat_ngu":
        return tool_giai_thich_thuat_ngu(tu_khoa=tham_so.get("tu_khoa"))

    return {"loi": f"Tool không được phép hoặc không tồn tại: {ten_tool}"}


# ==============================================================================
# 4. VÒNG LẶP GEMINI CLOUD FUNCTION CALLING (GIỮ previous_interaction_id)
# ==============================================================================

def _build_gemini_system_instruction(
    default_shift: str,
    prev_items: List[Dict[str, Any]],
    active_by_id: Dict[int, MenuItem],
) -> str:
    """Bổ sung ngữ cảnh phiên (ngày giờ, ca mặc định, phiếu đang xem trước) vào system instruction để input người dùng hoàn toàn tự nhiên."""
    now_str = datetime.now().strftime("%d/%m/%Y %H:%M")
    ctx = [
        f"\n\nNgữ cảnh phiên hiện tại:",
        f"- Thời gian hiện tại: {now_str}",
        f"- Ca bán mặc định theo giờ hiện tại: {default_shift} ({SHIFT_LABELS.get(default_shift, default_shift)})",
    ]
    if prev_items:
        summary = [
            {
                "ma_mon": it["ma_mon"],
                "ten_mon": active_by_id[it["ma_mon"]].ten_mon if it["ma_mon"] in active_by_id else f"Món #{it['ma_mon']}",
                "so_luong_ly": it.get("so_luong_ly") or it.get("so_ly"),
                "ca_ban": it.get("ca_ban") or it.get("ca") or default_shift,
            }
            for it in prev_items
        ]
        ctx.append(f"- Phiếu xem trước hiện có trong phiên: {json.dumps(summary, ensure_ascii=False)}")
    else:
        ctx.append("- Phiếu xem trước hiện có trong phiên: chưa có.")
    return SYSTEM_INSTRUCTION_CHAT_BAN_HANG + "\n".join(ctx)


def _extract_rest_output_text(data: Dict[str, Any]) -> str:
    parts: List[str] = []
    for step in data.get("steps") or data.get("outputs") or []:
        if step.get("type") == "model_output":
            for c in step.get("content") or []:
                if c.get("type") == "text" and c.get("text"):
                    parts.append(str(c["text"]))
        elif step.get("type") == "text" and step.get("text"):
            parts.append(str(step["text"]))
    return "\n".join(parts).strip()


def _chay_vong_lap_generate_content(
    client: Any,
    model: str,
    sys_instruction: str,
    tin_nhan: str,
    chat_history: List[Dict[str, str]],
    db: Session,
    active_by_id: Dict[int, MenuItem],
    inactive_by_id: Dict[int, MenuItem],
    prev_items: List[Dict[str, Any]],
    default_shift: str,
    is_add_intent: bool,
    state_holder: Dict[str, Any],
) -> Optional[str]:
    """
    Chạy vòng lặp Function Calling bằng `client.models.generate_content` (nhanh ~0.4–2s với `gemini-3.5-flash-lite`),
    giữ lịch sử hội thoại nhiều lượt (`chat_history`) và trả lời tự do mọi chủ đề.
    """
    from google.genai import types as genai_types  # type: ignore

    fn_decls = [
        genai_types.FunctionDeclaration(
            name=t["name"],
            description=t["description"],
            parameters_json_schema=t["parameters"],
        )
        for t in SALES_TOOL_DECLARATIONS
    ]
    tool_obj = genai_types.Tool(function_declarations=fn_decls)
    config = genai_types.GenerateContentConfig(
        system_instruction=sys_instruction,
        tools=[tool_obj],
    )

    contents: List[Any] = []
    for msg in (chat_history or [])[-20:]:
        role = "model" if msg.get("role") == "model" else "user"
        txt = str(msg.get("text") or "").strip()
        if txt:
            contents.append(genai_types.Content(role=role, parts=[genai_types.Part.from_text(text=txt)]))
    contents.append(genai_types.Content(role="user", parts=[genai_types.Part.from_text(text=tin_nhan.strip())]))

    response = client.models.generate_content(model=model, contents=contents, config=config)

    for _ in range(6):
        fcalls = getattr(response, "function_calls", None) or []
        if not fcalls:
            break

        # Lưu lại model turn chứa function_call
        cands = getattr(response, "candidates", None) or []
        if cands and getattr(cands[0], "content", None) is not None:
            contents.append(cands[0].content)

        fn_response_parts: List[Any] = []
        for fc in fcalls:
            fname = getattr(fc, "name", "") or ""
            raw_args = getattr(fc, "args", None) or {}
            fargs = dict(raw_args) if isinstance(raw_args, dict) else {}
            res_dict = _thuc_thi_tool_ban_hang(
                db=db,
                ten_tool=fname,
                tham_so=fargs,
                active_by_id=active_by_id,
                inactive_by_id=inactive_by_id,
                prev_items=prev_items,
                default_shift=default_shift,
                is_add_intent=is_add_intent,
                state_holder=state_holder,
            )
            fn_response_parts.append(
                genai_types.Part.from_function_response(
                    name=fname,
                    response=res_dict,
                )
            )

        contents.append(genai_types.Content(role="user", parts=fn_response_parts))
        response = client.models.generate_content(model=model, contents=contents, config=config)

    return (getattr(response, "text", None) or "").strip()


def _goi_gemini_cloud_chat_ban_hang(
    db: Session,
    tin_nhan: str,
    active_by_id: Dict[int, MenuItem],
    inactive_by_id: Dict[int, MenuItem],
    prev_items: List[Dict[str, Any]],
    gemini_prev_id: Optional[str],
    default_shift: str,
    is_add_intent: bool,
    chat_history: Optional[List[Dict[str, str]]] = None,
) -> Optional[Tuple[Dict[str, Any], Optional[str]]]:
    """
    Gọi Google Gemini Cloud AI (model mặc định `gemini-3.5-flash-lite` phản hồi nhanh ~1–3s,
    hỗ trợ trò chuyện tự do mọi chủ đề + 7 tool CHỈ ĐỌC / XEM TRƯỚC an toàn).

    Chiến lược kết nối linh hoạt (không bao giờ rơi oan về code cứng khi có `GEMINI_API_KEY` hợp lệ):
    1. Nếu SDK `google-genai` hỗ trợ `client.models.generate_content`: chạy ngay với lịch sử hội thoại
       đa lượt (`chat_history`) và Function Calling 7 tool (nhanh ~0.4–2s, cực ổn định).
       Nếu `client` là mock/custom Interactions hoặc bật `GEMINI_USE_INTERACTIONS=true`, dùng
       `client.interactions.create(..., previous_interaction_id=...)` làm đường ưu tiên.
    2. Dự phòng chéo giữa `generate_content` <-> `interactions.create` <-> REST `v1beta/interactions`.
    3. Chỉ trả về `None` (chuyển sang `LOCAL_NLP_PARSER`) khi không có `GEMINI_API_KEY` hoặc mất mạng hoàn toàn.
    """
    api_key = settings.GEMINI_API_KEY
    if not api_key:
        return None

    model = settings.GEMINI_CHAT_MODEL or settings.GEMINI_AGENT_MODEL
    sys_instruction = _build_gemini_system_instruction(
        default_shift=default_shift,
        prev_items=prev_items,
        active_by_id=active_by_id,
    )
    user_input = tin_nhan.strip()
    state_holder: Dict[str, Any] = {}
    has_genai_sdk = False

    def _try_interactions_sdk(client: Any, target_model: str) -> Optional[Tuple[Dict[str, Any], Optional[str]]]:
        local_state: Dict[str, Any] = {}
        create_kwargs: Dict[str, Any] = {
            "model": target_model,
            "system_instruction": sys_instruction,
            "input": user_input,
            "tools": SALES_TOOL_DECLARATIONS,
            "timeout": 18.0,
        }
        if gemini_prev_id:
            create_kwargs["previous_interaction_id"] = gemini_prev_id

        try:
            interaction = client.interactions.create(**create_kwargs)
        except Exception:
            if not gemini_prev_id:
                raise
            create_kwargs.pop("previous_interaction_id", None)
            interaction = client.interactions.create(**create_kwargs)

        latest_gid: Optional[str] = getattr(interaction, "id", None)

        for _ in range(6):
            steps = getattr(interaction, "steps", None) or getattr(interaction, "outputs", None) or []
            fc_steps = [s for s in steps if getattr(s, "type", "") == "function_call"]
            if not fc_steps:
                break

            function_results_input: List[Dict[str, Any]] = []
            for fc in fc_steps:
                fname = getattr(fc, "name", "")
                fargs = getattr(fc, "arguments", {}) or {}
                if isinstance(fargs, str):
                    try:
                        fargs = json.loads(fargs)
                    except Exception:
                        fargs = {}

                res_dict = _thuc_thi_tool_ban_hang(
                    db=db,
                    ten_tool=fname,
                    tham_so=fargs,
                    active_by_id=active_by_id,
                    inactive_by_id=inactive_by_id,
                    prev_items=prev_items,
                    default_shift=default_shift,
                    is_add_intent=is_add_intent,
                    state_holder=local_state,
                )
                function_results_input.append(
                    {
                        "type": "function_result",
                        "name": fname,
                        "call_id": getattr(fc, "id", ""),
                        "result": [{"type": "text", "text": json.dumps(res_dict, ensure_ascii=False)}],
                    }
                )

            interaction = client.interactions.create(
                model=target_model,
                system_instruction=sys_instruction,
                input=function_results_input,
                tools=SALES_TOOL_DECLARATIONS,
                previous_interaction_id=interaction.id,
                timeout=18.0,
            )
            latest_gid = getattr(interaction, "id", None) or latest_gid

        final_text = (getattr(interaction, "output_text", None) or "").strip()
        if local_state.get("phieu_xem_truoc") or local_state.get("cau_hoi") or final_text:
            local_state["tra_loi"] = final_text
            return local_state, latest_gid
        return None

    # Ưu tiên 1: SDK chính thức `google-genai`
    try:
        from google import genai  # type: ignore

        has_genai_sdk = True
        use_vertex = settings.GEMINI_USE_VERTEXAI
        client = genai.Client(
            api_key=api_key,
            vertexai=True if use_vertex else None,
            http_options={"timeout": 20000, "retry_options": {"attempts": 1}},
        )

        has_models_api = hasattr(client, "models") and hasattr(client.models, "generate_content")
        has_interactions_api = hasattr(client, "interactions") and hasattr(client.interactions, "create")

        # Nếu có `client.models.generate_content` (SDK thật): ưu tiên gọi `generate_content` trước vì nhanh (~0.4–2s) & ổn định;
        # nếu lỗi thì tự thử tiếp `interactions.create`. Nếu là client chỉ có `interactions` (VD: unit test), chạy `interactions` trực tiếp.
        if has_models_api:
            for cand_model in dict.fromkeys([model, settings.GEMINI_AGENT_MODEL]):
                try:
                    state_holder = {}
                    final_text = _chay_vong_lap_generate_content(
                        client=client,
                        model=cand_model,
                        sys_instruction=sys_instruction,
                        tin_nhan=user_input,
                        chat_history=chat_history or [],
                        db=db,
                        active_by_id=active_by_id,
                        inactive_by_id=inactive_by_id,
                        prev_items=prev_items,
                        default_shift=default_shift,
                        is_add_intent=is_add_intent,
                        state_holder=state_holder,
                    )
                    if state_holder.get("phieu_xem_truoc") or state_holder.get("cau_hoi") or final_text:
                        state_holder["tra_loi"] = final_text or ""
                        return state_holder, gemini_prev_id
                except Exception:
                    continue

        if has_interactions_api:
            try:
                inter_res = _try_interactions_sdk(client, model)
                if inter_res is not None:
                    return inter_res
            except Exception:
                pass

        return None
    except Exception:
        if has_genai_sdk:
            return None

    # Ưu tiên 2: Gọi trực tiếp REST v1beta/interactions nếu máy chưa cài gói `google-genai`
    try:
        url = "https://generativelanguage.googleapis.com/v1beta/interactions"
        headers = {
            "x-goog-api-key": api_key,
            "Content-Type": "application/json",
        }
        payload: Dict[str, Any] = {
            "model": model,
            "system_instruction": sys_instruction,
            "input": user_input,
            "tools": SALES_TOOL_DECLARATIONS,
        }
        if gemini_prev_id:
            payload["previous_interaction_id"] = gemini_prev_id

        resp = requests.post(url, headers=headers, json=payload, timeout=18)
        if resp.status_code != 200 and gemini_prev_id:
            payload.pop("previous_interaction_id", None)
            resp = requests.post(url, headers=headers, json=payload, timeout=18)
        if resp.status_code != 200:
            return None

        data = resp.json()
        latest_gid = data.get("id")

        for _ in range(6):
            steps = data.get("steps") or data.get("outputs") or []
            fc_steps = [s for s in steps if s.get("type") == "function_call"]
            if not fc_steps:
                break

            fn_results: List[Dict[str, Any]] = []
            for fc in fc_steps:
                fname = fc.get("name", "")
                fargs = fc.get("arguments") or {}
                if isinstance(fargs, str):
                    try:
                        fargs = json.loads(fargs)
                    except Exception:
                        fargs = {}

                res_dict = _thuc_thi_tool_ban_hang(
                    db=db,
                    ten_tool=fname,
                    tham_so=fargs,
                    active_by_id=active_by_id,
                    inactive_by_id=inactive_by_id,
                    prev_items=prev_items,
                    default_shift=default_shift,
                    is_add_intent=is_add_intent,
                    state_holder=state_holder,
                )
                fn_results.append(
                    {
                        "type": "function_result",
                        "name": fname,
                        "call_id": fc.get("id", ""),
                        "result": [{"type": "text", "text": json.dumps(res_dict, ensure_ascii=False)}],
                    }
                )

            next_payload: Dict[str, Any] = {
                "model": model,
                "system_instruction": sys_instruction,
                "input": fn_results,
                "tools": SALES_TOOL_DECLARATIONS,
                "previous_interaction_id": data.get("id"),
            }
            resp = requests.post(url, headers=headers, json=next_payload, timeout=18)
            if resp.status_code != 200:
                break
            data = resp.json()
            latest_gid = data.get("id") or latest_gid

        final_text = _extract_rest_output_text(data)
        if state_holder.get("phieu_xem_truoc") or state_holder.get("cau_hoi") or final_text:
            state_holder["tra_loi"] = final_text
            return state_holder, latest_gid
        return None
    except Exception:
        return None


# ==============================================================================
# 5. BỘ HỎI ĐÁP ĐA NĂNG CỤC BỘ (KHI KHÔNG CÓ GEMINI_API_KEY)
# ==============================================================================

def _find_mentioned_menu(
    norm_q: str,
    active_menu: List[MenuItem],
) -> Optional[MenuItem]:
    """Tìm món được nhắc trong câu hỏi (VD: 'bạc xỉu giá bao nhiêu?', 'công thức pha trà đào')."""
    best_mon: Optional[MenuItem] = None
    best_score = 0
    q_tokens = set(norm_q.split())
    for m in active_menu:
        mk = _normalize_plain(m.ten_mon)
        if mk and mk in norm_q:
            return m
        # Thử cụm 2-3 từ đặc trưng (VD: "bac xiu", "tra dao", "den da", "sua da")
        m_words = [w for w in mk.split() if w not in ("ca", "phe", "da", "dac", "biet", "sai", "gon", "da", "lat")]
        overlap = sum(1 for w in m_words if len(w) >= 2 and w in q_tokens)
        if overlap >= 2 and overlap > best_score:
            best_score = overlap
            best_mon = m
    if best_mon:
        return best_mon
    # Fallback nhẹ theo cụm 2 từ liên tiếp trong tên món
    for m in active_menu:
        words = _normalize_plain(m.ten_mon).split()
        for i in range(len(words) - 1):
            pair = f"{words[i]} {words[i + 1]}"
            if pair not in ("ca phe",) and pair in norm_q:
                return m
    return None


def _find_mentioned_ingredient_kw(norm_q: str, db: Session) -> Optional[str]:
    """Tìm tên nguyên liệu được nhắc đến trong câu hỏi tồn kho / dự báo / NCC."""
    ings = db.query(Ingredient).filter(Ingredient.trang_thai == True).all()
    q_tokens = set(norm_q.split())
    best_name: Optional[str] = None
    best_overlap = 0
    for ing in ings:
        ik = _normalize_plain(ing.ten_nguyen_lieu)
        if ik and ik in norm_q:
            return ing.ten_nguyen_lieu
        i_words = [w for w in ik.split() if len(w) >= 2]
        # Kiểm tra cụm 2 từ liên tiếp
        for j in range(len(i_words) - 1):
            pair = f"{i_words[j]} {i_words[j + 1]}"
            if pair in norm_q:
                return ing.ten_nguyen_lieu
        overlap = sum(1 for w in i_words if w in q_tokens)
        if overlap >= 2 and overlap > best_overlap:
            best_overlap = overlap
            best_name = ing.ten_nguyen_lieu
    if best_name:
        return best_name
    for short_kw in ("sua tuoi", "sua dac", "ca phe", "robusta", "arabica", "tra dao", "tra o long", "matcha", "cacao", "siro", "duong", "ly nhua", "ong hut"):
        if short_kw in norm_q:
            return short_kw
    return None


def _tra_loi_hoi_dap_cuc_bo(
    db: Session,
    tin_nhan: str,
    active_menu: List[MenuItem],
    inactive_menu: List[MenuItem],
) -> Optional[str]:
    """
    Trả lời các câu hỏi đa năng ngay tại bộ dự phòng cục bộ (khi không có GEMINI_API_KEY).
    Trả về chuỗi trả lời nếu đây là câu hỏi/tra cứu/chào hỏi; trả về `None` để chuyển sang bộ tách phiếu bán hàng.
    """
    norm_raw = _normalize(tin_nhan)
    norm_q = _normalize_plain(tin_nhan)
    if not norm_q:
        return None

    # 0. Kiểm tra khả năng pha chế ("kho có đủ làm 50 ly bạc xỉu không?")
    m_feas = _FEASIBILITY_RE.search(norm_q)
    if m_feas:
        qty = float(m_feas.group(1).replace(",", "."))
        raw_drink = re.sub(r"\b(khong|ko|k|duoc khong|nhi|vay|a|ha)\b", " ", m_feas.group(2)).strip()
        found, cands, stopped = _match_menu_item(_clean_name(raw_drink), active_menu, inactive_menu)
        if found and qty > 0:
            sim = mo_phong_boc_tach_bom(
                db,
                YeuCauMoPhongBom(
                    danh_sach_mon_ban=[MonBanDauVao(ma_mon=found.ma_mon, so_luong_ly=qty)],
                    cap_nhat_xuat_kho=False,
                ),
            )
            short = [nl for nl in sim.danh_sach_nguyen_lieu_tieu_hao if not nl.du_ton_kho_dap_ung]
            if not short:
                return (
                    f"**Kho ĐỦ nguyên liệu** để pha **{_fmt_num(qty)} ly {found.ten_mon}** "
                    f"(doanh thu dự kiến {_fmt_money(sim.tong_doanh_thu_du_kien)}, chưa trừ kho). "
                    f"Nếu bạn muốn lập phiếu bán hàng cho số ly này, hãy gõ: *“bán {_fmt_num(qty)} {found.ten_mon}”*."
                )
            thieu_str = ", ".join(
                f"**{nl.ten_nguyen_lieu}** (cần {_fmt_num(nl.tong_luong_tieu_hao)} {nl.don_vi_tinh}, kho chỉ còn {_fmt_num(nl.ton_kho_hien_tai)} {nl.don_vi_tinh})"
                for nl in short[:4]
            )
            return f"**Kho KHÔNG ĐỦ** nguyên liệu để pha **{_fmt_num(qty)} ly {found.ten_mon}**. Đang thiếu: {thieu_str}."
        if cands:
            opts = ", ".join(f"“{c.ten_mon}”" for c in cands)
            return f"Bạn muốn kiểm tra đủ nguyên liệu cho món nào trong các món sau: {opts}?"
        if stopped:
            return f"Món “{stopped.ten_mon}” hiện đang ngừng bán."

    # 1. Hỏi giải thích thuật ngữ quản lý kho (ROP, Safety Stock, MCDM, MOQ, Lead time, FEFO, giá vốn, BOM...)
    has_term_ask = any(
        kw in norm_q
        for kw in ("la gi", "nghia la", "giai thich", "thuat ngu", "hieu sao", "tinh nhu the nao", "cong thuc rop")
    )
    term_hits = tra_cuu_thuat_ngu(norm_q)
    # Tránh bắt nhầm câu nhập phiếu bán hàng có số ly rõ ràng
    looks_like_sales_entry = bool(_QTY_FIRST_RE.search(norm_q)) and not any(
        kw in norm_q for kw in ("du bao", "7 ngay", "42 ngay", "la gi", "giai thich", "bao nhieu", "con bao nhieu", "het han")
    )
    if not looks_like_sales_entry and (has_term_ask or (term_hits and len(norm_q.split()) <= 5)):
        if term_hits:
            blocks = [
                f"- **{t['nhan_hien_thi']}** ({t['thuat_ngu_goc']}): {t['giai_thich']}"
                for t in term_hits[:4]
            ]
            return "Mình giải thích ngắn gọn như sau:\n" + "\n".join(blocks)
        if "thuat ngu" in norm_q:
            all_terms = lay_toan_bo_thuat_ngu()
            blocks = [f"- **{t['nhan_hien_thi']}** ({t['thuat_ngu_goc']}): {t['giai_thich']}" for t in all_terms[:6]]
            return "Các thuật ngữ chính trong hệ thống:\n" + "\n".join(blocks)

    # 2. Chào hỏi / hướng dẫn khả năng của Chatbox
    if (
        norm_q in ("chao", "xin chao", "hello", "hi", "alo", "hey", "help", "huong dan")
        or any(kw in norm_q for kw in ("lam duoc gi", "giup duoc gi", "co the hoi", "huong dan su dung", "ban la ai"))
    ):
        return (
            "Chào bạn! Mình là **Trợ lý AI của quán** — bạn có thể nhắn với mình nhiều việc:\n"
            "- **Lập phiếu bán hàng xem trước** (chưa trừ kho): *“ca sáng bán 30 bạc xỉu, 12 đen đá”*.\n"
            "- **Hỏi thực đơn, giá bán & công thức**: *“quán có những món gì?”*, *“bạc xỉu giá bao nhiêu?”*, *“công thức pha trà đào?”*.\n"
            "- **Kiểm tra tồn kho & hạn sử dụng**: *“nguyên liệu nào sắp hết hàng?”*, *“sữa tươi còn bao nhiêu?”*, *“lô nào sắp hết hạn?”*.\n"
            "- **Xem dự báo & nhà cung cấp**: *“dự báo 7 ngày tới cần bao nhiêu cà phê?”*, *“nhà cung cấp nào bán cà phê tốt nhất?”*.\n"
            "- **Giải thích thuật ngữ**: *“ROP là gì?”*, *“FEFO là gì?”*, *“MOQ và điểm tổng hợp là gì?”*."
        )

    # 3. Hỏi tồn kho / nguyên liệu sắp hết / lô sắp hết hạn
    if any(
        kw in norm_q
        for kw in (
            "ton kho", "trong kho", "con bao nhieu", "sap het", "thieu hang",
            "can dat them", "can mua", "het han", "hsd", "lo hang", "qua han",
        )
    ):
        ask_expiry = bool(re.search(r"\b(?:het han|hsd|qua han|lo hang|lo nao)\b", norm_q))
        ask_low = bool(re.search(r"\b(?:sap het|thieu hang|can dat|can mua|duoi muc|het hang)\b", norm_q)) and not ask_expiry
        ing_kw = _find_mentioned_ingredient_kw(norm_q, db)
        inv_data = tool_tra_cuu_ton_kho(
            db,
            tu_khoa=ing_kw if not (ask_low and not ing_kw) else None,
            chi_lay_canh_bao=ask_low and not ing_kw,
            kem_lo_sap_het_han=True,
        )
        if ask_expiry:
            batches = inv_data["lo_sap_het_han_hoac_qua_han"]
            if not batches:
                return "Hiện tại **không có lô hàng nào sắp hết hạn** trong 7 ngày tới. Kho đang an toàn về hạn sử dụng."
            lines = [
                f"- **{b['ten_nguyen_lieu']}** (Lô `{b['ma_lo']}`): còn **{_fmt_num(b['so_luong_con_lai'])} {b['don_vi_tinh']}**, HSD {b['han_su_dung']} ({b['trang_thai']})."
                for b in batches[:6]
            ]
            return "Các lô hàng cần ưu tiên dùng trước (theo nguyên tắc hết hạn trước, dùng trước):\n" + "\n".join(lines)

        rows = inv_data["danh_sach_ton_kho"]
        if ing_kw and rows:
            lines = [
                f"- **{r['ten_nguyen_lieu']}**: hiện còn **{_fmt_num(r['ton_kho_hien_tai'])} {r['don_vi_tinh']}** "
                f"(lượng dự phòng {_fmt_num(r['luong_du_phong'])}, mức cần đặt thêm {_fmt_num(r['muc_can_dat_them'])}) — **{r['tinh_trang_hien_thi']}**."
                for r in rows[:5]
            ]
            return "Tình trạng tồn kho hiện tại:\n" + "\n".join(lines)

        if ask_low:
            low_rows = [r for r in rows if r["tinh_trang"] == "NGUY_CO_THIEU"]
            if not low_rows:
                return "Hiện chưa có nguyên liệu nào dưới mức cần đặt thêm — kho đang đủ hàng."
            lines = [
                f"- **{r['ten_nguyen_lieu']}**: còn {_fmt_num(r['ton_kho_hien_tai'])}/{_fmt_num(r['muc_can_dat_them'])} {r['don_vi_tinh']} "
                f"(gợi ý đặt thêm **{_fmt_num(r['so_luong_goi_y_dat'])} {r['don_vi_tinh']}**)."
                for r in low_rows[:8]
            ]
            return f"Có **{len(low_rows)} nguyên liệu** đang dưới mức cần đặt thêm:\n" + "\n".join(lines)

        return (
            f"Tổng quan kho hiện có **{inv_data['tong_nguyen_lieu_toan_kho']} nguyên liệu**: "
            f"**{inv_data['so_nguyen_lieu_thieu_hang']}** đang thiếu hàng cần đặt thêm, "
            f"**{inv_data['so_nguyen_lieu_ton_du']}** tồn dư, "
            f"và **{len(inv_data['lo_sap_het_han_hoac_qua_han'])}** lô sắp hết hạn/quá hạn."
        )

    # 4. Hỏi dự báo nhu cầu 7 ngày hoặc so sánh nhà cung cấp / báo giá
    if any(
        kw in norm_q
        for kw in ("du bao", "nhu cau", "7 ngay", "nha cung cap", "ncc", "bao gia", "mua o dau", "re nhat", "tot nhat")
    ):
        ing_kw = _find_mentioned_ingredient_kw(norm_q, db)
        fc_data = tool_tra_cuu_du_bao_va_nha_cung_cap(db, tu_khoa_nguyen_lieu=ing_kw)
        items = fc_data["du_bao_va_nha_cung_cap"]
        if not items:
            return "Mình chưa thấy dữ liệu dự báo phù hợp. Bạn có thể xem chi tiết ở trang **Dự báo** hoặc **Nhà cung cấp** nhé."
        lines = []
        for it in items[:5]:
            ncc = it["nha_cung_cap_goi_y"]
            ncc_txt = (
                f" | NCC gợi ý: **{ncc['ten_nha_cung_cap']}** ({_fmt_money(ncc['don_gia'])}, giao {ncc['thoi_gian_giao_ngay']} ngày, điểm tổng hợp {ncc['diem_tong_hop']}/100)"
                if ncc
                else " | Chưa có báo giá NCC"
            )
            lines.append(
                f"- **{it['ten_nguyen_lieu']}**: dự báo 7 ngày **{_fmt_num(it['tong_du_bao_7_ngay'])} {it['don_vi_tinh']}** "
                f"(~{_fmt_num(it['trung_binh_moi_ngay'])}/ngày · {it['che_do_hien_thi']}, dữ liệu {it['tien_do_du_lieu']}){ncc_txt}."
            )
        return "Thông tin dự báo nhu cầu 7 ngày và nhà cung cấp gợi ý:\n" + "\n".join(lines)

    # 5. Hỏi thực đơn / giá bán / công thức pha chế / giá vốn
    if any(
        kw in norm_q
        for kw in (
            "thuc don", "menu", "co mon gi", "co nhung mon", "nhung mon nao", "danh sach mon",
            "gia bao nhieu", "bao nhieu tien", "gia ban", "cong thuc", "pha che", "gom nguyen lieu", "gia von", "lai gop",
        )
    ):
        mon = _find_mentioned_menu(norm_q, active_menu)
        ask_recipe = any(kw in norm_q for kw in ("cong thuc", "pha che", "nguyen lieu", "gia von", "lai gop", "gom gi"))
        menu_info = tool_lay_thuc_don(db, chi_lay_dang_ban=True, kem_cong_thuc=True)
        dang_ban = menu_info["thuc_don_dang_ban"]
        if mon:
            detail = next((m for m in dang_ban if m["ma_mon"] == mon.ma_mon), None)
            if detail:
                ct_txt = ", ".join(
                    f"{_fmt_num(c['dinh_luong'])} {c['don_vi_tinh']} {c['ten_nguyen_lieu']}"
                    for c in detail.get("cong_thuc", [])
                )
                reply = (
                    f"**{detail['ten_mon']}** ({detail['danh_muc']}) có giá bán **{_fmt_money(detail['don_gia_ban'])}**, "
                    f"giá vốn ước tính **{_fmt_money(detail['gia_von_moi_ly'])}** (lãi gộp **{_fmt_num(detail['ty_suat_lai_gop_pct'])}%**)."
                )
                if ask_recipe and ct_txt:
                    reply += f"\nCông thức 1 ly: {ct_txt}."
                return reply
        lines = [
            f"- **{m['ten_mon']}**: {_fmt_money(m['don_gia_ban'])} (giá vốn {_fmt_money(m['gia_von_moi_ly'])})"
            for m in dang_ban[:12]
        ]
        extra = f"\n*(Món đang ngừng bán: {', '.join(x['ten_mon'] for x in menu_info['mon_dang_ngung_ban'])})*" if menu_info["mon_dang_ngung_ban"] else ""
        return f"Thực đơn hiện có **{len(dang_ban)} món đang bán**:\n" + "\n".join(lines) + extra

    # 6. Hỏi bán hàng / doanh thu gần đây
    if any(
        kw in norm_q
        for kw in ("doanh thu", "ban duoc bao nhieu", "hom nay ban", "lich su ban", "phieu gan day", "ban chay")
    ) and not _QTY_FIRST_RE.search(norm_q):
        sales_info = tool_tra_cuu_ban_hang_gan_day(db)
        if not sales_info.get("co_du_lieu"):
            return "Quán chưa có phiếu bán hàng nào được ghi nhận. Bạn có thể gõ số ly đã bán ở đây để lập phiếu xem trước nhé!"
        target = sales_info.get("hom_nay") or sales_info.get("ngay_gan_nhat")
        label_day = "hôm nay" if sales_info.get("hom_nay") else f"ngày gần nhất ({sales_info['ngay_ban_moi_nhat']})"
        top_txt = ", ".join(f"**{x['ten_mon']}** ({_fmt_num(x['so_ly'])} ly)" for x in target["mon_ban_chay"][:4])
        return (
            f"Thống kê bán hàng **{label_day}**: **{target['so_phieu']} phiếu**, "
            f"tổng **{_fmt_num(target['tong_so_ly'])} ly**, doanh thu **{_fmt_money(target['tong_doanh_thu'])}**."
            + (f"\nMón bán nhiều nhất: {top_txt}." if top_txt else "")
        )

    # Nếu câu có dấu hỏi "?" và không có số lượng bán hàng rõ ràng -> kiểm tra có phải hỏi ngoài phạm vi
    if "?" in norm_raw and not _QTY_FIRST_RE.search(norm_q) and not _NAME_FIRST_RE.match(norm_q):
        # Kiểm tra xem có nhắc tên món nhưng thiếu số lượng không (nếu có thì để sales parser xử lý)
        cleaned = _clean_name(norm_q)
        found, _, _ = _match_menu_item(cleaned, active_menu, inactive_menu)
        if not found:
            return (
                "Mình đang chạy ở **chế độ dự phòng cục bộ** (chưa bật `GEMINI_API_KEY`) nên chỉ trả lời được các câu hỏi về "
                "**thực đơn/giá/công thức, tồn kho/lô hết hạn, dự báo 7 ngày, nhà cung cấp, doanh thu gần đây, thuật ngữ quản lý kho** "
                "và **lập phiếu bán hàng**. Bạn hãy thử hỏi cụ thể hơn hoặc bật `GEMINI_API_KEY` để trò chuyện tự do với Gemini nhé!"
            )

    return None


# ==============================================================================
# 6. BỘ TÁCH CÂU BÁN HÀNG DỰ PHÒNG KHI KHÔNG CÓ GEMINI_API_KEY (REGEX + DIFFLIB)
# ==============================================================================

def _match_menu_item(
    name: str,
    active_menu: List[MenuItem],
    inactive_menu: List[MenuItem],
) -> Tuple[Optional[MenuItem], List[MenuItem], Optional[MenuItem]]:
    """
    So khớp tên món với thực đơn đang bán.
    Trả về: `(mon_khop_chac_chan, danh_sach_goi_y_mo_ho, mon_da_ngung_ban)`.
    Nguyên tắc: không chắc chắn thì KHÔNG tự đoán.
    """
    key = _normalize_plain(name)
    if not key:
        return None, [], None

    active_table = {_normalize_plain(m.ten_mon): m for m in active_menu}
    if key in active_table:
        return active_table[key], [], None

    contains = [m for k, m in active_table.items() if key in k or k in key]
    if len(contains) == 1:
        return contains[0], [], None

    # So khớp theo tập từ khóa (VD: "ca phe den" trong "ca phe den da buon ma thuot")
    key_tokens = key.split()
    key_token_set = set(key_tokens)
    if len(key_token_set) >= 2 and not contains:
        token_hits = [m for k, m in active_table.items() if key_token_set.issubset(set(k.split()))]
        if len(token_hits) == 1:
            return token_hits[0], [], None
        if len(token_hits) > 1:
            contains = token_hits

    # So khớp gần đúng toàn tên món bằng difflib.get_close_matches
    close = difflib.get_close_matches(key, list(active_table.keys()), n=3, cutoff=0.62)
    if len(close) == 1 and not contains:
        return active_table[close[0]], [], None
    if close and difflib.SequenceMatcher(None, key, close[0]).ratio() >= 0.85 and len(contains) <= 1:
        return active_table[close[0]], [], None

    # So khớp gần đúng theo cụm từ cùng độ dài (bắt lỗi gõ nhầm nhẹ tên gọi tắt như "bac xui" -> "bac xiu")
    if not contains and len(key) >= 4:
        n_words = len(key_tokens)
        window_to_menus: Dict[str, List[MenuItem]] = {}
        for full_k, mon in active_table.items():
            words = full_k.split()
            if len(words) < n_words:
                continue
            for i in range(len(words) - n_words + 1):
                win = " ".join(words[i : i + n_words])
                lst = window_to_menus.setdefault(win, [])
                if mon not in lst:
                    lst.append(mon)

        win_matches = difflib.get_close_matches(key, list(window_to_menus.keys()), n=3, cutoff=0.78)
        if win_matches:
            matched_menus: List[MenuItem] = []
            for wm in win_matches:
                for mon in window_to_menus[wm]:
                    if mon not in matched_menus:
                        matched_menus.append(mon)
            if len(matched_menus) == 1:
                return matched_menus[0], [], None
            return None, matched_menus[:3], None

    candidates = contains or [active_table[c] for c in close]
    if candidates:
        return None, candidates[:3], None

    # Kiểm tra xem có phải món đã ngừng bán hay không
    inactive_table = {_normalize_plain(m.ten_mon): m for m in inactive_menu}
    if key in inactive_table:
        return None, [], inactive_table[key]
    inactive_contains = [m for k, m in inactive_table.items() if key in k or k in key]
    if len(inactive_contains) == 1:
        return None, [], inactive_contains[0]
    inactive_close = difflib.get_close_matches(key, list(inactive_table.keys()), n=1, cutoff=0.72)
    if inactive_close:
        return None, [], inactive_table[inactive_close[0]]

    return None, [], None


def _parse_sales_local(
    text: str,
    active_menu: List[MenuItem],
    inactive_menu: List[MenuItem],
    now: Optional[datetime] = None,
) -> Dict[str, Any]:
    """Bộ phân tích câu bán hàng tiếng Việt dự phòng (regex + difflib, không tự đoán món lạ)."""
    norm = _normalize_plain(text)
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
        questions.append("Mình chưa thấy số ly nào trong câu. Bạn gõ theo mẫu: “ca sáng bán 30 bạc xỉu, 12 đen đá”, hoặc hỏi mình về thực đơn, tồn kho, thuật ngữ nhé.")

    return {"items": items, "questions": questions, "pending": pending}


# ==============================================================================
# 7. ĐIỂM VÀO CHÍNH CỦA DỊCH VỤ CHATBOX TRỢ LÝ & BÁN HÀNG
# ==============================================================================

def xu_ly_chat_ban_hang(db: Session, yeu_cau: YeuCauChatBanHang) -> PhanHoiChatBanHangOut:
    """
    Xử lý tin nhắn chatbox (lập phiếu bán hàng xem trước + hỏi đáp đa năng), duy trì ngữ cảnh
    `interaction_id` (và `previous_interaction_id` của Gemini khi chạy Cloud) và TUYỆT ĐỐI KHÔNG ghi kho.
    """
    khoi_tao_thuc_don_va_dinh_muc_bom(db)

    all_menu = db.query(MenuItem).order_by(MenuItem.ma_mon.asc()).all()
    active_menu = [m for m in all_menu if m.trang_thai]
    inactive_menu = [m for m in all_menu if not m.trang_thai]
    active_by_id = {m.ma_mon: m for m in active_menu}
    inactive_by_id = {m.ma_mon: m for m in inactive_menu}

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
    chat_history: List[Dict[str, str]] = []
    if session_obj.trang_thai_hoi_json:
        try:
            raw_state = json.loads(session_obj.trang_thai_hoi_json)
            if isinstance(raw_state, dict):
                if "history" in raw_state or "pending" in raw_state:
                    pending_state = raw_state.get("pending")
                    chat_history = list(raw_state.get("history") or [])
                elif "type" in raw_state:
                    pending_state = raw_state
        except Exception:
            pending_state = None
            chat_history = []

    def _save_session_state(new_pending: Optional[Dict[str, Any]], bot_reply: str) -> None:
        updated_hist = list(chat_history)
        updated_hist.append({"role": "user", "text": yeu_cau.tin_nhan.strip()})
        if bot_reply.strip():
            updated_hist.append({"role": "model", "text": bot_reply.strip()})
        updated_hist = updated_hist[-20:]
        session_obj.trang_thai_hoi_json = json.dumps(
            {"pending": new_pending, "history": updated_hist},
            ensure_ascii=False,
        )

    norm_msg = _normalize_plain(yeu_cau.tin_nhan)

    # 1. Xử lý yêu cầu hủy / làm mới phiếu đang xem trước
    if any(kw in norm_msg for kw in _RESET_KEYWORDS):
        session_obj.du_lieu_phieu_json = None
        session_obj.trang_thai_hoi_json = None
        session_obj.gemini_interaction_id = None
        session_obj.ngay_cap_nhat = datetime.now()
        db.commit()
        return PhanHoiChatBanHangOut(
            tra_loi="Đã xóa phiếu xem trước hiện tại. Bạn có thể gõ lại số ly bán hoặc hỏi mình bất cứ điều gì nhé!",
            phieu_xem_truoc=None,
            cau_hoi=None,
            interaction_id=interaction_id,
            che_do_xu_ly="LOCAL_NLP_PARSER",
        )

    # 2. Nếu KHÔNG dùng Gemini (chế độ offline) và có câu hỏi cục bộ đang chờ làm rõ, giải đáp trực tiếp
    if pending_state and not settings.GEMINI_API_KEY:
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
            reply_txt = _tom_tat_phieu_text(phieu.danh_sach_mon_ban) if phieu else ""
            session_obj.du_lieu_phieu_json = json.dumps(combined, ensure_ascii=False)
            _save_session_state(None, reply_txt)
            session_obj.ngay_cap_nhat = datetime.now()
            db.commit()
            return PhanHoiChatBanHangOut(
                tra_loi=reply_txt,
                phieu_xem_truoc=phieu,
                cau_hoi=None,
                interaction_id=interaction_id,
                che_do_xu_ly="LOCAL_NLP_PARSER",
            )

    # 3. Gọi Google Gemini Cloud AI (chat tự do mọi chủ đề + 7 tool CHỈ ĐỌC / XEM TRƯỚC an toàn)
    default_shift = _shift_now()
    is_add_intent = any(kw in norm_msg for kw in _ADD_KEYWORDS) and bool(prev_items)
    gemini_out = _goi_gemini_cloud_chat_ban_hang(
        db=db,
        tin_nhan=yeu_cau.tin_nhan,
        active_by_id=active_by_id,
        inactive_by_id=inactive_by_id,
        prev_items=prev_items,
        gemini_prev_id=session_obj.gemini_interaction_id,
        default_shift=default_shift,
        is_add_intent=is_add_intent,
        chat_history=chat_history,
    )
    if gemini_out is not None:
        g_state, new_gid = gemini_out
        if new_gid:
            session_obj.gemini_interaction_id = new_gid

        phieu: Optional[PhieuXemTruocBanHangOut] = g_state.get("phieu_xem_truoc")
        final_items: List[Dict[str, Any]] = g_state.get("items") or []
        cau_hoi: Optional[str] = g_state.get("cau_hoi")
        raw_reply: str = (g_state.get("tra_loi") or "").strip()

        if final_items:
            session_obj.du_lieu_phieu_json = json.dumps(final_items, ensure_ascii=False)

        # Tránh lặp câu hỏi giống hệt nhau ở cả `tra_loi` lẫn `cau_hoi` khi hiển thị trên giao diện
        if phieu is not None:
            tra_loi = raw_reply or _tom_tat_phieu_text(phieu.danh_sach_mon_ban)
        elif cau_hoi:
            tra_loi = "" if (not raw_reply or _normalize_plain(raw_reply) == _normalize_plain(cau_hoi)) else raw_reply
        else:
            tra_loi = raw_reply

        _save_session_state(None, tra_loi or (cau_hoi or ""))
        session_obj.ngay_cap_nhat = datetime.now()
        db.commit()

        return PhanHoiChatBanHangOut(
            tra_loi=tra_loi,
            phieu_xem_truoc=phieu,
            cau_hoi=cau_hoi,
            interaction_id=interaction_id,
            che_do_xu_ly="GEMINI_CLOUD",
        )

    # 4. Hỏi đáp đa năng cục bộ (chỉ dùng khi tắt GEMINI_API_KEY hoặc mất kết nối mạng)
    local_qa = _tra_loi_hoi_dap_cuc_bo(db, yeu_cau.tin_nhan, active_menu, inactive_menu)
    if local_qa is not None:
        _save_session_state(None, local_qa)
        session_obj.ngay_cap_nhat = datetime.now()
        db.commit()
        return PhanHoiChatBanHangOut(
            tra_loi=local_qa,
            phieu_xem_truoc=None,
            cau_hoi=None,
            interaction_id=interaction_id,
            che_do_xu_ly="LOCAL_NLP_PARSER",
        )

    if not active_menu:
        db.commit()
        return PhanHoiChatBanHangOut(
            tra_loi="Quán chưa có món nào đang bán trong thực đơn. Vào trang **Thực đơn** để thêm món và công thức trước nhé.",
            phieu_xem_truoc=None,
            cau_hoi=None,
            interaction_id=interaction_id,
            che_do_xu_ly="LOCAL_NLP_PARSER",
        )

    # 5. Bộ tách câu bán hàng dự phòng cục bộ (regex + difflib, luôn sẵn sàng 100% khi tắt GEMINI_API_KEY)
    parsed = _parse_sales_local(yeu_cau.tin_nhan, active_menu, inactive_menu)
    new_items = parsed["items"]
    questions = parsed["questions"]
    new_pending = parsed["pending"]

    final_items = _merge_items(prev_items, new_items) if is_add_intent else new_items
    phieu = _xay_dung_phieu_xem_truoc(db, final_items, active_by_id) if final_items else None

    tra_loi = _tom_tat_phieu_text(phieu.danh_sach_mon_ban) if phieu else ""
    cau_hoi = " ".join(questions).strip() if questions else None

    if final_items:
        session_obj.du_lieu_phieu_json = json.dumps(final_items, ensure_ascii=False)
    _save_session_state(new_pending, tra_loi or (cau_hoi or ""))
    session_obj.ngay_cap_nhat = datetime.now()
    db.commit()

    return PhanHoiChatBanHangOut(
        tra_loi=tra_loi,
        phieu_xem_truoc=phieu,
        cau_hoi=cau_hoi,
        interaction_id=interaction_id,
        che_do_xu_ly="LOCAL_NLP_PARSER",
    )
