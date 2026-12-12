from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from app.api.deps import require_roles
from app.core.database import get_db
from app.models.user import User
from app.schemas.ban_hang import PhanHoiChatBanHangOut, YeuCauChatBanHang
from app.services.dich_vu_chat_ban_hang import xu_ly_chat_ban_hang

router = APIRouter()


@router.post(
    "/chat",
    response_model=PhanHoiChatBanHangOut,
    summary="Chatbox lập phiếu bán hàng xem trước (KHÔNG tự trừ kho; hỗ trợ hội thoại nhiều lượt)",
)
def chat_lap_phieu_ban_hang(
    yeu_cau: YeuCauChatBanHang,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_roles("QUAN_LY", "NHAN_VIEN_KHO", "ADMIN")),
):
    try:
        return xu_ly_chat_ban_hang(db=db, yeu_cau=yeu_cau)
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))
