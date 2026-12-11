from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from app.api.deps import require_roles
from app.core.database import get_db
from app.models.user import User
from app.schemas.cua_hang import CuaHangOut, CuaHangUpdate, TrangThaiThietLapOut
from app.services.cua_hang_service import (
    cap_nhat_thong_tin_cua_hang,
    lay_thong_tin_cua_hang,
    lay_trang_thai_thiet_lap,
)

router = APIRouter()


@router.get("", response_model=CuaHangOut, summary="Lấy thông tin quán cà phê hiện tại")
def doc_thong_tin_cua_hang(db: Session = Depends(get_db)):
    return lay_thong_tin_cua_hang(db)


@router.put("", response_model=CuaHangOut, summary="Cập nhật thông tin quán cà phê (QUAN_LY / ADMIN)")
def sua_thong_tin_cua_hang(
    du_lieu: CuaHangUpdate,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_roles("QUAN_LY", "ADMIN")),
):
    try:
        return cap_nhat_thong_tin_cua_hang(db, du_lieu)
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))


@router.get(
    "/trang-thai-thiet-lap",
    response_model=TrangThaiThietLapOut,
    summary="Kiểm tra tiến độ 4 bước thiết lập quán lần đầu (Thông tin quán, Nguyên liệu, Thực đơn BOM, NCC & Báo giá)",
)
def doc_trang_thai_thiet_lap(db: Session = Depends(get_db)):
    return lay_trang_thai_thiet_lap(db)
