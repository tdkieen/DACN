"""
API Endpoints Hệ thống & Vận hành (Tuần 11):
- `GET  /api/v1/system/status`: Kiểm tra sức khỏe CSDL, cấu hình bảo mật, AI Gemini & tác vụ nền
- `POST /api/v1/system/run-maintenance`: Kích hoạt thủ công lượt quét ROP & bảo trì dữ liệu
"""

from datetime import date
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel
from sqlalchemy import text
from sqlalchemy.orm import Session

from app.api.deps import require_roles
from app.core.config import settings
from app.core.database import get_db
from app.models.ingredient import Ingredient
from app.models.proposal import NhatKyAiAgent, PurchaseOrder, PurchaseProposal
from app.models.recipe import MenuItem
from app.models.supplier import Supplier
from app.models.user import User
from app.services.cua_hang_service import lay_trang_thai_thiet_lap
from app.services.dich_vu_sinh_du_lieu_ngay import (
    lay_trang_thai_sinh_du_lieu,
    sinh_du_lieu_ban_hang_7_ngay_tu_chu_nhat,
    sinh_du_lieu_ban_hang_hang_ngay,
)
from app.services.scheduler_service import scheduler_service
from app.services.tu_dien_thuat_ngu import tra_cuu_thuat_ngu

router = APIRouter()


class YeuCauSinhDuLieuNgay(BaseModel):
    ngay: Optional[date] = None
    bo_qua_neu_da_co: bool = True
    lam_moi_du_bao: bool = True


@router.get("/status", summary="Trạng thái sức khỏe tổng thể của hệ thống Backend (Tuần 11)")
def read_system_status(db: Session = Depends(get_db)):
    db_ok = True
    dialect = "unknown"
    try:
        db.execute(text("SELECT 1"))
        if db.bind is not None:
            dialect = db.bind.dialect.name
    except Exception:
        db_ok = False

    counts = {}
    setup_status = None
    if db_ok:
        counts = {
            "nguyen_lieu": db.query(Ingredient).filter(Ingredient.trang_thai == True).count(),
            "mon_an": db.query(MenuItem).filter(MenuItem.trang_thai == True).count(),
            "nha_cung_cap": db.query(Supplier).filter(Supplier.trang_thai == True).count(),
            "phieu_de_xuat": db.query(PurchaseProposal).count(),
            "don_mua_hang": db.query(PurchaseOrder).count(),
            "nhat_ky_ai_agent": db.query(NhatKyAiAgent).count(),
            "nguoi_dung": db.query(User).count(),
        }
        setup_status = lay_trang_thai_thiet_lap(db).model_dump()

    return {
        "project": settings.PROJECT_NAME,
        "version": "2.0.0",
        "status": "healthy" if db_ok else "degraded",
        "database": {"connected": db_ok, "dialect": dialect},
        "security": {
            "auth_enabled": settings.AUTH_ENABLED,
            "rbac_roles": ["QUAN_LY", "NHAN_VIEN_KHO", "ADMIN"],
        },
        "ai_agent": {
            "gemini_cloud_configured": bool(settings.GEMINI_API_KEY),
            "default_model": settings.GEMINI_AGENT_MODEL,
            "reasoning_model": settings.GEMINI_REASONING_MODEL,
            "human_in_the_loop": True,
        },
        "scheduler": scheduler_service.get_status(),
        "daily_simulation": lay_trang_thai_sinh_du_lieu(db) if db_ok else None,
        "setup": setup_status,
        "counts": counts,
    }


@router.post("/run-maintenance", summary="Kích hoạt lượt quét ROP & bảo trì dữ liệu định kỳ (QUAN_LY / ADMIN)")
def trigger_maintenance(
    db: Session = Depends(get_db),
    current_user: User = Depends(require_roles("QUAN_LY", "ADMIN")),
):
    summary = scheduler_service.run_maintenance_once(db)
    return {"status": "completed", "summary": summary}


@router.get("/trang-thai-sinh-du-lieu", summary="Xem trạng thái tự động sinh dữ liệu bán hàng hằng ngày")
def read_daily_simulation_status(db: Session = Depends(get_db)):
    return lay_trang_thai_sinh_du_lieu(db)


@router.post(
    "/sinh-du-lieu-ngay",
    summary="Sinh 1 ngày dữ liệu bán hàng mô phỏng (3 ca, tự trừ kho FEFO & cập nhật dự báo; chống ghi trùng)",
)
def trigger_daily_sales_simulation(
    yeu_cau: Optional[YeuCauSinhDuLieuNgay] = None,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_roles("QUAN_LY", "ADMIN")),
):
    body = yeu_cau or YeuCauSinhDuLieuNgay()
    try:
        return sinh_du_lieu_ban_hang_hang_ngay(
            db=db,
            ngay=body.ngay,
            bo_qua_neu_da_co=body.bo_qua_neu_da_co,
            lam_moi_du_bao=body.lam_moi_du_bao,
        )
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))


@router.post(
    "/sinh-du-lieu-7-ngay-tu-chu-nhat",
    summary="Sinh bù đủ 7 ngày dữ liệu bán hàng liên tiếp tính từ Chủ nhật (CN → T7, chống ghi trùng)",
)
def trigger_weekly_sales_simulation_from_sunday(
    yeu_cau: Optional[YeuCauSinhDuLieuNgay] = None,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_roles("QUAN_LY", "ADMIN")),
):
    body = yeu_cau or YeuCauSinhDuLieuNgay()
    try:
        return sinh_du_lieu_ban_hang_7_ngay_tu_chu_nhat(
            db=db,
            ngay_tham_chieu=body.ngay,
            bo_qua_neu_da_co=body.bo_qua_neu_da_co,
            lam_moi_du_bao=body.lam_moi_du_bao,
        )
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))


@router.get("/thuat-ngu", summary="Từ điển giải thích thuật ngữ quản lý kho kèm ví dụ thực tế (dùng cho Tooltip & Chatbox AI)")
def read_glossary_terms(
    tu_khoa: Optional[str] = Query(None, description="Lọc theo từ khóa hoặc mã thuật ngữ (VD: rop, fefo, moq, mcdm)"),
):
    return tra_cuu_thuat_ngu(tu_khoa)
