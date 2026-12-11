"""
API Endpoints Hệ thống & Vận hành (Tuần 11):
- `GET  /api/v1/system/status`: Kiểm tra sức khỏe CSDL, cấu hình bảo mật, AI Gemini & tác vụ nền
- `POST /api/v1/system/run-maintenance`: Kích hoạt thủ công lượt quét ROP & bảo trì dữ liệu
"""

from fastapi import APIRouter, Depends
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
from app.services.scheduler_service import scheduler_service

router = APIRouter()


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
