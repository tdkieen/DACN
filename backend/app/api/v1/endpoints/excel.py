"""Cải thiện số 7: API nhập / xuất Excel."""

from datetime import date
from typing import Optional
from urllib.parse import quote

from fastapi import APIRouter, Depends, File, HTTPException, Query, UploadFile
from fastapi.responses import Response
from sqlalchemy.orm import Session

from app.api.deps import get_current_user, require_roles
from app.core.database import get_db
from app.models.user import User
from app.schemas.excel import KetQuaNhapExcelOut
from app.services.dich_vu_excel import KICH_THUOC_TOI_DA, LOAI_NHAP, LOAI_XUAT, MIME_XLSX, nhap_excel, tao_file_mau, xuat_excel

router = APIRouter()


def _tra_file(noi_dung: bytes, ten_file: str) -> Response:
    return Response(
        content=noi_dung,
        media_type=MIME_XLSX,
        headers={"Content-Disposition": f"attachment; filename*=UTF-8''{quote(ten_file)}"},
    )


@router.get("/loai", summary="Danh sách loại báo cáo xuất và loại dữ liệu nhập được hỗ trợ")
def doc_cac_loai_excel():
    return {
        "xuat": [{"ma": k, "ten": v} for k, v in LOAI_XUAT.items()],
        "nhap": [{"ma": k, "ten": v} for k, v in LOAI_NHAP.items()],
    }


@router.get("/xuat/{loai}", summary="Xuất báo cáo ra file Excel (.xlsx) đã định dạng sẵn")
def xuat_bao_cao_excel(
    loai: str,
    tu_ngay: Optional[date] = Query(None, description="Chỉ dùng cho loại ban-hang"),
    den_ngay: Optional[date] = Query(None, description="Chỉ dùng cho loại ban-hang"),
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    try:
        noi_dung, ten_file = xuat_excel(db, loai, tu_ngay=tu_ngay, den_ngay=den_ngay)
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))
    return _tra_file(noi_dung, ten_file)


@router.get("/mau/{loai}", summary="Tải file Excel mẫu để điền dữ liệu nhập")
def tai_file_mau(
    loai: str,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    try:
        noi_dung, ten_file = tao_file_mau(db, loai)
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))
    return _tra_file(noi_dung, ten_file)


@router.post(
    "/nhap/{loai}",
    response_model=KetQuaNhapExcelOut,
    summary="Nhập dữ liệu từ Excel/CSV (xem_truoc=true chỉ kiểm tra, false để ghi; file còn lỗi thì không ghi dòng nào)",
)
async def nhap_du_lieu_excel(
    loai: str,
    file: UploadFile = File(..., description="File .xlsx hoặc .csv"),
    xem_truoc: bool = Query(True, description="True: chỉ kiểm tra và xem trước, chưa ghi"),
    db: Session = Depends(get_db),
    current_user: User = Depends(require_roles("QUAN_LY", "NHAN_VIEN_KHO", "ADMIN")),
):
    if loai == "ban-hang" and current_user.vai_tro == "NHAN_VIEN_KHO":
        raise HTTPException(status_code=403, detail="Chỉ Quản lý hoặc Quản trị được nhập lịch sử bán hàng")
    noi_dung = await file.read(KICH_THUOC_TOI_DA + 1)
    try:
        return nhap_excel(db, loai, noi_dung, file.filename or "", xem_truoc=xem_truoc)
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))
