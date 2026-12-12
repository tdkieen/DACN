"""
Module tương thích ngược chuyển tiếp tới `dich_vu_chat_ban_hang.py`
(Dịch vụ Chatbox Trợ lý AI & Bán Hàng Gemini đa năng + Bộ dự phòng cục bộ).
"""

from app.services.dich_vu_chat_ban_hang import (  # noqa: F401
    SALES_TOOL_DECLARATIONS,
    SHIFT_LABELS,
    SYSTEM_INSTRUCTION_CHAT_BAN_HANG,
    _goi_gemini_cloud_chat_ban_hang,
    _match_menu_item,
    _merge_items,
    _normalize,
    _parse_sales_local,
    _thuc_thi_tool_ban_hang,
    _tra_loi_hoi_dap_cuc_bo,
    _xay_dung_phieu_xem_truoc,
    tool_giai_thich_thuat_ngu,
    tool_hoi_lai_nguoi_dung,
    tool_lay_thuc_don,
    tool_tra_cuu_ban_hang_gan_day,
    tool_tra_cuu_du_bao_va_nha_cung_cap,
    tool_tra_cuu_ton_kho,
    tool_xem_truoc_phieu_ban,
    xu_ly_chat_ban_hang,
)
