"""Schemas cho Cải thiện số 4: Đo độ chính xác dự báo so với số bán thực tế (MAPE)."""

from datetime import date
from typing import List, Optional

from pydantic import BaseModel


class DiemDoChinhXacTheoNgayOut(BaseModel):
    """Sai số trung bình của tất cả nguyên liệu trong 1 ngày (để vẽ biểu đồ xu hướng)."""

    ngay: date
    nhan_ngay: str
    so_nguyen_lieu: int
    mape_ai: float
    mape_cach_cu: float
    do_chinh_xac_ai: float


class DoChinhXacNguyenLieuOut(BaseModel):
    """Kết quả đối chiếu dự báo và thực tế của 1 nguyên liệu trong khoảng thời gian xem."""

    ma_nguyen_lieu: int
    ten_nguyen_lieu: str
    don_vi_tinh: str
    phuong_phap: str
    so_ngay_doi_chieu: int
    tong_thuc_te: float
    tong_du_bao: float
    mae: float
    mape: float
    mape_cach_cu: float
    do_chinh_xac_pct: float
    do_lech_pct: float  # > 0: dự báo cao hơn thực tế, < 0: dự báo thấp hơn thực tế
    nhan_xet: str
    xep_loai: str


class DiemDoiChieuChiTietOut(BaseModel):
    """1 ngày đối chiếu của 1 nguyên liệu: thực tế, AI dự báo và cách cũ (trung bình 7 ngày)."""

    ngay: date
    nhan_ngay: str
    thuc_te: float
    du_bao_ai: float
    du_bao_cach_cu: float
    sai_so_pct: float


class DoChinhXacDuBaoOut(BaseModel):
    """Báo cáo độ chính xác dự báo: AI so với số bán thực tế và so với cách tính trung bình 7 ngày (kiểu Excel)."""

    nguon: str  # THUC_TE | KIEM_DINH_LUI | CHUA_DU_DU_LIEU
    nguon_mo_ta: str
    tu_ngay: Optional[date] = None
    den_ngay: Optional[date] = None
    so_ngay_doi_chieu: int = 0
    so_nguyen_lieu: int = 0
    mape_tb: float = 0.0
    mape_cach_cu_tb: float = 0.0
    do_chinh_xac_pct: float = 0.0
    muc_giam_sai_so_pct: float = 0.0
    xep_loai: str = ""
    tom_tat: str = ""
    theo_ngay: List[DiemDoChinhXacTheoNgayOut] = []
    theo_nguyen_lieu: List[DoChinhXacNguyenLieuOut] = []
    ma_nguyen_lieu_chi_tiet: Optional[int] = None
    chi_tiet: List[DiemDoiChieuChiTietOut] = []
