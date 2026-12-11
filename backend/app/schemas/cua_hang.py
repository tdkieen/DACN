from datetime import datetime
from typing import Dict, Optional

from pydantic import BaseModel, ConfigDict, Field


class CuaHangUpdate(BaseModel):
    """Payload cập nhật thông tin quán (hỗ trợ cả `ten_cua_hang` và bí danh `ten_quan`)."""

    ten_cua_hang: Optional[str] = Field(None, max_length=150)
    ten_quan: Optional[str] = Field(None, max_length=150)
    chi_nhanh: Optional[str] = Field(None, max_length=150)
    dia_chi: Optional[str] = Field(None, max_length=255)
    so_dien_thoai: Optional[str] = Field(None, max_length=30)
    gio_mo_cua: Optional[str] = Field(None, max_length=100)


class CuaHangOut(BaseModel):
    ma_cua_hang: int = 1
    ten_cua_hang: str
    ten_quan: str
    chi_nhanh: str = ""
    dia_chi: str = ""
    so_dien_thoai: str = ""
    gio_mo_cua: str = ""
    da_cau_hinh: bool = False
    ngay_cap_nhat: Optional[datetime] = None

    model_config = ConfigDict(from_attributes=True)


class TrangThaiThietLapOut(BaseModel):
    co_thong_tin_quan: bool
    co_nguyen_lieu: bool
    co_thuc_don: bool
    co_nha_cung_cap_bao_gia: bool
    so_buoc_hoan_thanh: int
    tong_so_buoc: int = 4
    hoan_tat: bool
    chi_tiet: Dict[str, int] = {}
