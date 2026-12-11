from sqlalchemy import Boolean, Column, DateTime, Float, ForeignKey, Integer, String, Text
from sqlalchemy.orm import relationship
from sqlalchemy.sql import func

from app.core.database import Base


class ThongTinCuaHang(Base):
    """Bảng lưu thông tin quán cà phê (tên quán, chi nhánh, địa chỉ, giờ mở cửa)."""

    __tablename__ = "thong_tin_cua_hang"

    ma_cua_hang = Column(Integer, primary_key=True, index=True, autoincrement=True)
    ten_cua_hang = Column(String(150), nullable=False, default="Cà phê")
    chi_nhanh = Column(String(150), nullable=True, default="")
    dia_chi = Column(String(255), nullable=True, default="")
    so_dien_thoai = Column(String(30), nullable=True, default="")
    gio_mo_cua = Column(String(100), nullable=True, default="")
    da_cau_hinh = Column(Boolean, nullable=False, default=False)
    ngay_cap_nhat = Column(DateTime(timezone=True), server_default=func.now(), onupdate=func.now())


class UocLuongBanHang(Base):
    """Bảng lưu số ly ước lượng bán mỗi ngày cho từng món (dùng cho quán mới chưa đủ 42 ngày dữ liệu)."""

    __tablename__ = "uoc_luong_ban_hang"

    ma_uoc_luong = Column(Integer, primary_key=True, index=True, autoincrement=True)
    ma_mon = Column(Integer, ForeignKey("menu_items.ma_mon"), nullable=False, unique=True, index=True)
    so_ly_moi_ngay = Column(Float, nullable=False, default=0.0)
    ngay_cap_nhat = Column(DateTime(timezone=True), server_default=func.now(), onupdate=func.now())

    menu_item = relationship("MenuItem")


class PhienChatBanHang(Base):
    """Bảng lưu ngữ cảnh hội thoại nhiều lượt của Chatbox bán hàng (/ban-hang/chat)."""

    __tablename__ = "phien_chat_ban_hang"

    ma_phien = Column(Integer, primary_key=True, index=True, autoincrement=True)
    interaction_id = Column(String(80), nullable=False, unique=True, index=True)
    gemini_interaction_id = Column(String(120), nullable=True)
    du_lieu_phieu_json = Column(Text, nullable=True)
    trang_thai_hoi_json = Column(Text, nullable=True)
    ngay_tao = Column(DateTime(timezone=True), server_default=func.now())
    ngay_cap_nhat = Column(DateTime(timezone=True), server_default=func.now(), onupdate=func.now())
