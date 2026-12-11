"""Bảng phân quyền giao diện theo vai trò (khớp 3 tài khoản mẫu trong README)."""

import os

# Bật/tắt đăng nhập + phân quyền ở giao diện. Mặc định BẬT. Tắt để demo nhanh: AUTH_ENABLED=false
AUTH_ENABLED = os.getenv("AUTH_ENABLED", "true").strip().lower() in ("1", "true", "yes", "on")

ROLE_LABELS = {
    "QUAN_LY": "Quản lý cửa hàng",
    "NHAN_VIEN_KHO": "Nhân viên kho",
    "ADMIN": "Quản trị hệ thống",
}

ROLE_SHORT = {
    "QUAN_LY": "Quản lý",
    "NHAN_VIEN_KHO": "Nhân viên kho",
    "ADMIN": "Quản trị",
}

# Vai trò nào được mở trang nào (khóa là route pattern, kể cả route động)
PAGE_ACCESS = {
    "/": {"QUAN_LY", "ADMIN"},
    "/dashboard": {"QUAN_LY", "ADMIN"},
    "/inventory": {"QUAN_LY", "NHAN_VIEN_KHO", "ADMIN"},
    "/forecast": {"QUAN_LY", "ADMIN"},
    "/suppliers": {"QUAN_LY", "NHAN_VIEN_KHO", "ADMIN"},
    "/proposals": {"QUAN_LY", "ADMIN"},
    "/proposals/[ma_phieu]": {"QUAN_LY", "ADMIN"},
    "/history": {"QUAN_LY", "ADMIN"},
    "/orders": {"QUAN_LY", "NHAN_VIEN_KHO", "ADMIN"},   # Tuần 8 + 10: đơn mua hàng, nhận hàng
    "/ai-agent": {"QUAN_LY", "ADMIN"},                  # Tuần 9: AI Procurement Agent
    "/menu": {"QUAN_LY", "ADMIN"},                      # Thực đơn & công thức (BOM)
    "/ban-hang": {"QUAN_LY", "NHAN_VIEN_KHO", "ADMIN"},  # Bán hàng: chatbox + nhập nhanh
    "/settings": {"QUAN_LY", "ADMIN"},                  # Cài đặt: thông tin quán, tài khoản nhân viên
}

# Trang đầu tiên sau khi đăng nhập
HOME_PAGE = {
    "QUAN_LY": "/dashboard",
    "ADMIN": "/dashboard",
    "NHAN_VIEN_KHO": "/inventory",
}

# Chỉ các vai trò này được Phê duyệt / Từ chối phiếu đề xuất mua hàng
CAN_APPROVE = {"QUAN_LY"}

# Ai được bấm "Nhận hàng" (nhập lô vào kho từ đơn mua)
CAN_RECEIVE = {"QUAN_LY", "NHAN_VIEN_KHO"}

# Ai được chạy AI Agent (Agent có thể tạo phiếu CHỜ DUYỆT). Quản trị chỉ xem kiến trúc và nhật ký.
CAN_RUN_AGENT = {"QUAN_LY"}
