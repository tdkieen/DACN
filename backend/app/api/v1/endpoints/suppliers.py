from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.orm import Session
from typing import List, Optional

from app.api.deps import require_roles
from app.core.database import get_db
from app.models.user import User
from app.schemas.supplier import (
    SupplierCreate, SupplierUpdate, SupplierOut,
    SupplierQuotationCreate, SupplierQuotationOut,
    SupplierCompareResult
)
from app.services.supplier_service import (
    get_suppliers, get_supplier_by_id, create_supplier, update_supplier, delete_supplier,
    create_or_update_quotation, delete_quotation, evaluate_suppliers_mcdm
)

router = APIRouter()

@router.get("", response_model=List[SupplierOut], summary="Lấy danh sách nhà cung cấp kèm báo giá")
def read_suppliers(
    search: Optional[str] = Query(None, description="Tìm theo tên nhà cung cấp"),
    db: Session = Depends(get_db)
):
    return get_suppliers(db, search=search)

@router.get("/compare/{ingredient_id}", response_model=SupplierCompareResult, summary="Đánh giá & Xếp hạng Nhà cung cấp tối ưu (MCDM)")
def compare_suppliers(
    ingredient_id: int,
    db: Session = Depends(get_db)
):
    try:
        return evaluate_suppliers_mcdm(db, ingredient_id=ingredient_id)
    except ValueError as e:
        raise HTTPException(status_code=404, detail=str(e))

@router.get("/{supplier_id}", response_model=SupplierOut, summary="Xem chi tiết nhà cung cấp")
def read_supplier(
    supplier_id: int,
    db: Session = Depends(get_db)
):
    supplier = get_supplier_by_id(db, supplier_id=supplier_id)
    if not supplier:
        raise HTTPException(status_code=404, detail="Không tìm thấy nhà cung cấp")
    return supplier

@router.post("", response_model=SupplierOut, status_code=201, summary="Tạo mới nhà cung cấp")
def add_supplier(
    data: SupplierCreate,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_roles("QUAN_LY", "NHAN_VIEN_KHO", "ADMIN")),
):
    try:
        s = create_supplier(db, data)
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))
    return get_supplier_by_id(db, s.ma_nha_cung_cap)

@router.put("/{supplier_id}", response_model=SupplierOut, summary="Cập nhật thông tin nhà cung cấp")
def edit_supplier(
    supplier_id: int,
    data: SupplierUpdate,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_roles("QUAN_LY", "NHAN_VIEN_KHO", "ADMIN")),
):
    try:
        updated = update_supplier(db, supplier_id, data)
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))
    if not updated:
        raise HTTPException(status_code=404, detail="Không tìm thấy nhà cung cấp để cập nhật")
    return get_supplier_by_id(db, supplier_id)

@router.delete("/{supplier_id}", summary="Ngừng hợp tác (xóa mềm) nhà cung cấp (QUAN_LY / ADMIN)")
def remove_supplier(
    supplier_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_roles("QUAN_LY", "ADMIN")),
):
    success = delete_supplier(db, supplier_id)
    if not success:
        raise HTTPException(status_code=404, detail="Không tìm thấy nhà cung cấp")
    return {"message": "Đã ngừng hợp tác với nhà cung cấp thành công"}

@router.post("/quotations", response_model=SupplierQuotationOut, summary="Cập nhật hoặc thêm báo giá nguyên liệu cho NCC")
def set_quotation(
    data: SupplierQuotationCreate,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_roles("QUAN_LY", "NHAN_VIEN_KHO", "ADMIN")),
):
    try:
        q = create_or_update_quotation(db, data)
    except LookupError as e:
        raise HTTPException(status_code=404, detail=str(e))
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))
    return SupplierQuotationOut(
        ma_nha_cung_cap=q.ma_nha_cung_cap,
        ma_nguyen_lieu=q.ma_nguyen_lieu,
        don_gia=q.don_gia,
        so_luong_dat_toi_thieu=q.so_luong_dat_toi_thieu,
        thoi_gian_giao_hang=q.thoi_gian_giao_hang,
        ngay_cap_nhat_gia=q.ngay_cap_nhat_gia,
        ten_nha_cung_cap=q.supplier.ten_nha_cung_cap if q.supplier else None,
        ten_nguyen_lieu=q.ingredient.ten_nguyen_lieu if q.ingredient else None
    )


@router.delete("/quotations/{supplier_id}/{ingredient_id}", summary="Xóa báo giá của nhà cung cấp cho nguyên liệu")
def remove_quotation(
    supplier_id: int,
    ingredient_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_roles("QUAN_LY", "NHAN_VIEN_KHO", "ADMIN")),
):
    if not delete_quotation(db, supplier_id=supplier_id, ingredient_id=ingredient_id):
        raise HTTPException(status_code=404, detail="Không tìm thấy báo giá để xóa")
    return {"message": "Đã xóa báo giá thành công"}
