from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.orm import Session
from typing import List, Optional

from app.api.deps import require_roles
from app.core.database import get_db
from app.models.user import User
from app.schemas.ingredient import (
    IngredientCreate, IngredientUpdate, IngredientStatusOut, IngredientDetailOut,
    IngredientThresholdSuggestionOut, IngredientStatusToggle
)
from app.services.inventory_service import (
    get_ingredients, get_ingredient_detail, create_ingredient, update_ingredient, delete_ingredient,
    set_ingredient_status, count_active_recipes_using_ingredient, goi_y_nguong_ton_kho
)

router = APIRouter()

@router.get("", response_model=List[IngredientStatusOut], summary="Lấy danh sách nguyên liệu và trạng thái tồn kho")
def read_ingredients(
    search: Optional[str] = Query(None, description="Tìm theo tên nguyên liệu"),
    danh_muc: Optional[str] = Query(None, description="Lọc theo danh mục (Cà phê, Sữa, Siro...)"),
    tinh_trang: Optional[str] = Query(None, description="Lọc theo tình trạng: NGUY_CO_THIEU, TON_DU, AN_TOAN"),
    db: Session = Depends(get_db),
    bao_gom_ngung_dung: bool = Query(False, description="True để hiển thị cả nguyên liệu đã ngừng sử dụng"),
):
    return get_ingredients(
        db,
        search=search,
        danh_muc=danh_muc,
        tinh_trang=tinh_trang,
        bao_gom_ngung_dung=bao_gom_ngung_dung if isinstance(bao_gom_ngung_dung, bool) else False,
    )


@router.get(
    "/goi-y-ton-kho",
    response_model=IngredientThresholdSuggestionOut,
    summary="Gợi ý lượng dự phòng (tồn an toàn) và tồn tối đa cho nguyên liệu mới",
)
def suggest_ingredient_thresholds(
    tieu_thu_ngay: Optional[float] = Query(None, gt=0, description="Lượng tiêu thụ ước lượng mỗi ngày (> 0)"),
    thoi_gian_giao: Optional[int] = Query(None, ge=1, le=60, description="Thời gian giao hàng của NCC (ngày)"),
    don_vi_tinh: Optional[str] = Query(None, description="Đơn vị tính (kg, hộp, chai, cái...)"),
    danh_muc: Optional[str] = Query(None, description="Danh mục nguyên liệu (Cà phê, Sữa & Kem, Trà...)"),
    ma_nguyen_lieu: Optional[int] = Query(None, ge=1, description="Mã nguyên liệu (nếu muốn lấy dự báo/NCC sẵn có)"),
    db: Session = Depends(get_db),
):
    try:
        return goi_y_nguong_ton_kho(
            db=db,
            tieu_thu_ngay=tieu_thu_ngay,
            thoi_gian_giao=thoi_gian_giao,
            don_vi_tinh=don_vi_tinh,
            danh_muc=danh_muc,
            ma_nguyen_lieu=ma_nguyen_lieu,
        )
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))

@router.get("/{ingredient_id}", response_model=IngredientDetailOut, summary="Xem chi tiết nguyên liệu, lô hàng & dự báo 7 ngày")
def read_ingredient_detail(
    ingredient_id: int,
    db: Session = Depends(get_db)
):
    detail = get_ingredient_detail(db, ingredient_id=ingredient_id)
    if not detail:
        raise HTTPException(status_code=404, detail="Không tìm thấy nguyên liệu")
    return detail

@router.post("", response_model=IngredientStatusOut, status_code=201, summary="Tạo mới nguyên liệu")
def add_ingredient(
    data: IngredientCreate,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_roles("QUAN_LY", "NHAN_VIEN_KHO", "ADMIN")),
):
    try:
        created = create_ingredient(db, data)
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))
    # Trả về kèm tính toán trạng thái
    detail = get_ingredient_detail(db, created.ma_nguyen_lieu)
    return detail

@router.put("/{ingredient_id}", response_model=IngredientStatusOut, summary="Cập nhật thông tin nguyên liệu")
def edit_ingredient(
    ingredient_id: int,
    data: IngredientUpdate,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_roles("QUAN_LY", "NHAN_VIEN_KHO", "ADMIN")),
):
    try:
        updated = update_ingredient(db, ingredient_id, data)
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))
    if not updated:
        raise HTTPException(status_code=404, detail="Không tìm thấy nguyên liệu để cập nhật")
    return get_ingredient_detail(db, ingredient_id)

@router.patch("/{ingredient_id}/trang-thai", response_model=IngredientStatusOut, summary="Ngừng sử dụng hoặc khôi phục lại nguyên liệu")
def toggle_ingredient_status(
    ingredient_id: int,
    data: IngredientStatusToggle,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_roles("QUAN_LY", "NHAN_VIEN_KHO", "ADMIN")),
):
    updated = set_ingredient_status(db, ingredient_id, data.trang_thai)
    if not updated:
        raise HTTPException(status_code=404, detail="Không tìm thấy nguyên liệu")
    return get_ingredient_detail(db, ingredient_id)


@router.delete("/{ingredient_id}", summary="Xóa (ngừng sử dụng) nguyên liệu")
def remove_ingredient(
    ingredient_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_roles("QUAN_LY", "NHAN_VIEN_KHO", "ADMIN")),
):
    used_in_menus = count_active_recipes_using_ingredient(db, ingredient_id)
    success = delete_ingredient(db, ingredient_id)
    if not success:
        raise HTTPException(status_code=404, detail="Không tìm thấy nguyên liệu để xóa")
    msg = "Đã ngừng sử dụng nguyên liệu thành công"
    if used_in_menus > 0:
        msg += f". Lưu ý: nguyên liệu này vẫn nằm trong công thức của {used_in_menus} món đang bán."
    return {"message": msg, "so_mon_dang_dung": used_in_menus}
