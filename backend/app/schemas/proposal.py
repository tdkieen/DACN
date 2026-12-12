from pydantic import BaseModel, ConfigDict, Field
from typing import Optional, List
from datetime import datetime, date

class ProposalDetailBase(BaseModel):
    ma_nguyen_lieu: int
    ma_nha_cung_cap: int
    so_luong_de_xuat: float
    don_gia_du_kien: float
    so_luong_du_doan_7ngay: float = 0.0
    ly_do_de_xuat: Optional[str] = None

class ProposalDetailCreate(ProposalDetailBase):
    pass

class ProposalDetailQtyItem(BaseModel):
    """Một dòng điều chỉnh số lượng và/hoặc nhà cung cấp trong phiếu đề xuất."""
    ma_chi_tiet: int
    so_luong_de_xuat: float = Field(..., ge=0, description="Số lượng đề xuất mới (>= 0)")
    ma_nha_cung_cap: Optional[int] = Field(None, description="Đổi nhà cung cấp (tùy chọn, tự cập nhật đơn giá theo báo giá)")

class ProposalDetailsUpdateRequest(BaseModel):
    """Body cho PUT /api/v1/proposals/{id}/details."""
    details: List[ProposalDetailQtyItem] = Field(..., min_length=1)

class ProposalDetailOut(ProposalDetailBase):
    ma_chi_tiet: int
    ma_phieu_de_xuat: int
    ten_nguyen_lieu: Optional[str] = None
    don_vi_tinh: Optional[str] = None
    ten_nha_cung_cap: Optional[str] = None
    thanh_tien: float = 0.0

    model_config = ConfigDict(from_attributes=True)

class ApprovalHistoryBase(BaseModel):
    nguoi_duyet: str
    hanh_dong: str  # 'APPROVE', 'REJECT', 'MODIFY'
    y_kien: Optional[str] = None

class ApprovalHistoryCreate(ApprovalHistoryBase):
    pass

class ApprovalHistoryOut(ApprovalHistoryBase):
    ma_lich_su: int
    ma_phieu_de_xuat: int
    thoi_gian_duyet: Optional[datetime] = None

    model_config = ConfigDict(from_attributes=True)

class PurchaseProposalBase(BaseModel):
    tong_tien_du_kien: float = 0.0
    ly_do_tong_quan: Optional[str] = None

class PurchaseProposalCreate(PurchaseProposalBase):
    nguoi_tao: Optional[str] = None
    details: List[ProposalDetailCreate] = Field(..., min_length=1)

class PurchaseProposalOut(PurchaseProposalBase):
    ma_phieu_de_xuat: int
    ngay_tao: Optional[datetime] = None
    trang_thai: str  # 'CHO_DUYET', 'DA_DUYET', 'TU_CHOI', 'DA_SUA'
    nguoi_tao: str
    details: List[ProposalDetailOut] = []
    approval_history: List[ApprovalHistoryOut] = []

    model_config = ConfigDict(from_attributes=True)

class ProposalActionRequest(BaseModel):
    hanh_dong: str  # 'APPROVE', 'REJECT', 'MODIFY'
    nguoi_duyet: str = "Quản lý cửa hàng"
    y_kien: Optional[str] = None

class PurchaseOrderOut(BaseModel):
    ma_don_mua: int
    ma_phieu_de_xuat: Optional[int] = None
    ma_nha_cung_cap: int
    ten_nha_cung_cap: Optional[str] = None
    sdt_nha_cung_cap: Optional[str] = None
    ngay_tao: Optional[datetime] = None
    tong_tien: float
    trang_thai: str = "DA_GUI_NCC"
    ngay_giao_du_kien: Optional[datetime] = None

    model_config = ConfigDict(from_attributes=True)

class PurchaseOrderStatusUpdate(BaseModel):
    """Body cho PATCH /api/v1/proposals/orders/{id} (Tuần 10)."""
    trang_thai: str  # 'DA_GUI_NCC', 'DANG_GIAO', 'HOAN_THANH', 'HUY'

class PurchaseOrderReceiveItem(BaseModel):
    """Một dòng thực nhận khi nhập kho nguyên liệu từ đơn mua hàng."""
    ma_nguyen_lieu: int
    so_luong_thuc_nhan: float = Field(..., ge=0)
    han_su_dung: Optional[date] = None
    don_gia_nhap: Optional[float] = Field(None, ge=0)

class PurchaseOrderReceiveRequest(BaseModel):
    """Body cho POST /api/v1/proposals/orders/{id}/receive (nhận hàng & nhập kho giao dịch nguyên tử)."""
    items: Optional[List[PurchaseOrderReceiveItem]] = None
    ghi_chu: Optional[str] = None

class PurchaseOrderDetailOut(PurchaseOrderOut):
    """Chi tiết đơn mua hàng kèm các dòng nguyên liệu và các lô hàng đã nhập kho liên kết."""
    chi_tiet_don_hang: List[ProposalDetailOut] = []
    so_lo_da_nhap: int = 0
    da_nhap_kho: bool = False
