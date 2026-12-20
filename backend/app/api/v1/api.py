from fastapi import APIRouter
from app.api.v1.endpoints import (
    ingredients, suppliers, inventory, dashboard, proposals, auth, dinh_muc_bom, du_bao_ai, bo_sung, system, cua_hang, ban_hang, excel
)

api_router = APIRouter()

api_router.include_router(dashboard.router, prefix="/dashboard", tags=["Tổng Quan & Thống Kê"])
api_router.include_router(ingredients.router, prefix="/ingredients", tags=["Nguyên Liệu"])
api_router.include_router(suppliers.router, prefix="/suppliers", tags=["Nhà Cung Cấp & Báo Giá"])
api_router.include_router(inventory.router, prefix="/inventory", tags=["Kho & Lô Hàng"])
api_router.include_router(proposals.router, prefix="/proposals", tags=["Đề Xuất Mua Hàng & Đơn Mua (Tuần 8-10)"])
api_router.include_router(dinh_muc_bom.router, prefix="/dinh-muc-bom", tags=["Định Mức BOM & Làm Sạch Dữ Liệu (Tuần 5)"])
api_router.include_router(ban_hang.router, prefix="/ban-hang", tags=["Bán Hàng & Chatbox POS"])
api_router.include_router(du_bao_ai.router, prefix="/du-bao-ai", tags=["Dự Báo Nhu Cầu AI & Đánh Giá Mô Hình (Tuần 6)"])
api_router.include_router(bo_sung.router, prefix="/bo-sung", tags=["Kế Hoạch Bổ Sung ROP & AI Agent (Tuần 7 & 9)"])
api_router.include_router(cua_hang.router, prefix="/cua-hang", tags=["Thông Tin Quán & Thiết Lập Lần Đầu"])
api_router.include_router(auth.router, prefix="/auth", tags=["Xác Thực & Phân Quyền RBAC"])
api_router.include_router(system.router, prefix="/system", tags=["Hệ Thống & Tác Vụ Nền (Tuần 11)"])
api_router.include_router(excel.router, prefix="/excel", tags=["Nhập / Xuất Excel"])
