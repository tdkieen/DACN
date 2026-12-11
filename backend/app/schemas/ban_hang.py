from typing import List, Optional

from pydantic import BaseModel, Field

from app.schemas.dinh_muc_bom import NguyenLieuTieuHaoOut


class MonBanXemTruocOut(BaseModel):
    ma_mon: int
    ten_mon: str
    so_luong_ly: float
    so_ly: float
    ca_ban: str
    ca: str
    don_gia_ban: float
    thanh_tien: float


class PhieuXemTruocBanHangOut(BaseModel):
    """Phiếu xem trước lập bởi Chatbox bán hàng (KHÔNG tự ghi kho; chờ người dùng bấm Xác nhận)."""

    ca_ban: str = "SANG"
    danh_sach_mon_ban: List[MonBanXemTruocOut] = []
    items: List[MonBanXemTruocOut] = []
    tong_so_ly_ban: float = 0.0
    tong_doanh_thu_du_kien: float = 0.0
    tong_chi_phi_nguyen_lieu: float = 0.0
    loi_nhuan_gop_du_kien: float = 0.0
    da_cap_nhat_kho: bool = False
    danh_sach_nguyen_lieu_tieu_hao: List[NguyenLieuTieuHaoOut] = []


class YeuCauChatBanHang(BaseModel):
    tin_nhan: str = Field(..., min_length=1, max_length=1000, description="Tin nhắn mô tả số ly bán theo ca")
    interaction_id: Optional[str] = Field(None, description="Mã phiên hội thoại để hỏi đáp nhiều lượt")


class PhanHoiChatBanHangOut(BaseModel):
    tra_loi: str
    phieu_xem_truoc: Optional[PhieuXemTruocBanHangOut] = None
    cau_hoi: Optional[str] = None
    interaction_id: str
    che_do_xu_ly: str = "LOCAL_NLP_PARSER"
