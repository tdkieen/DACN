"""Schemas cho Cải thiện số 7: Nhập / xuất Excel."""

from typing import Any, Dict, List

from pydantic import BaseModel


class LoiDongExcelOut(BaseModel):
    dong: int  # Số dòng đúng như trong Excel (dòng tiêu đề là dòng 1 của bảng)
    cot: str = ""
    noi_dung: str


class KetQuaNhapExcelOut(BaseModel):
    loai: str
    ten_file: str = ""
    xem_truoc: bool = True
    da_ghi: bool = False
    tong_dong: int = 0
    so_dong_hop_le: int = 0
    so_dong_loi: int = 0
    so_them_moi: int = 0
    so_cap_nhat: int = 0
    so_bo_qua: int = 0
    cot_nhan_dien: List[str] = []
    loi: List[LoiDongExcelOut] = []
    dong_mau: List[Dict[str, Any]] = []
    thong_bao: str = ""
