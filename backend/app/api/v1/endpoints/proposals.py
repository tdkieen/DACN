from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.orm import Session
from typing import List, Optional

from app.api.deps import require_roles
from app.core.database import get_db
from app.models.user import User
from app.schemas.proposal import (
    ApprovalHistoryOut,
    ProposalActionRequest,
    ProposalDetailsUpdateRequest,
    PurchaseOrderDetailOut,
    PurchaseOrderOut,
    PurchaseOrderReceiveRequest,
    PurchaseOrderStatusUpdate,
    PurchaseProposalCreate,
    PurchaseProposalOut,
)
from app.services.proposal_service import (
    create_manual_proposal,
    generate_ai_proposal,
    get_approval_history,
    get_proposal_by_id,
    get_proposals,
    get_purchase_order_detail,
    get_purchase_orders,
    handle_proposal_action,
    receive_purchase_order,
    update_proposal_details,
    update_purchase_order_status,
)

router = APIRouter()


@router.get("", response_model=List[PurchaseProposalOut], summary="Danh sách đề xuất mua hàng do AI tạo")
def read_proposals(
    trang_thai: Optional[str] = Query(None, description="Lọc trạng thái: CHO_DUYET, DA_DUYET, TU_CHOI, DA_SUA"),
    db: Session = Depends(get_db)
):
    return get_proposals(db, status_filter=trang_thai)


@router.post("", response_model=PurchaseProposalOut, status_code=201, summary="Tạo phiếu đề xuất mua hàng thủ công (trạng thái CHO_DUYET)")
def create_proposal(
    data: PurchaseProposalCreate,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_roles("QUAN_LY", "NHAN_VIEN_KHO", "ADMIN")),
):
    creator_name = current_user.ten_nguoi_dung if isinstance(current_user, User) else None
    try:
        return create_manual_proposal(db, data=data, creator_name=creator_name)
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))


@router.post("/generate-ai", response_model=PurchaseProposalOut, summary="Kích hoạt AI quét kho và lập đề xuất mua hàng tự động")
def trigger_ai_proposal(
    db: Session = Depends(get_db),
    current_user: User = Depends(require_roles("QUAN_LY")),
):
    try:
        return generate_ai_proposal(db)
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Lỗi khi AI lập đề xuất: {str(e)}")


@router.get("/history", response_model=List[ApprovalHistoryOut], summary="Lịch sử phê duyệt bất biến (Audit Log)")
def read_approval_history(
    proposal_id: Optional[int] = Query(None, description="Lọc theo mã phiếu đề xuất"),
    hanh_dong: Optional[str] = Query(None, description="Lọc hành động: APPROVE, REJECT, MODIFY"),
    limit: int = Query(100, ge=1, le=500),
    db: Session = Depends(get_db),
):
    return get_approval_history(db, proposal_id=proposal_id, hanh_dong=hanh_dong, limit=limit)


@router.get("/orders", response_model=List[PurchaseOrderOut], summary="Danh sách đơn mua hàng (DON_MUA_HANG) đã sinh từ các đề xuất đã duyệt")
def read_purchase_orders(
    proposal_id: Optional[int] = Query(None, description="Lọc theo mã phiếu đề xuất"),
    supplier_id: Optional[int] = Query(None, description="Lọc theo mã nhà cung cấp"),
    trang_thai: Optional[str] = Query(None, description="Lọc trạng thái: DA_GUI_NCC, DANG_GIAO, HOAN_THANH, HUY, QUA_HAN"),
    db: Session = Depends(get_db),
):
    return get_purchase_orders(db, proposal_id=proposal_id, supplier_id=supplier_id, trang_thai=trang_thai)


@router.get("/orders/{order_id}", response_model=PurchaseOrderDetailOut, summary="Chi tiết đơn mua hàng kèm dòng nguyên liệu và trạng thái nhập kho")
def read_purchase_order_detail(
    order_id: int,
    db: Session = Depends(get_db),
):
    order = get_purchase_order_detail(db, order_id=order_id)
    if not order:
        raise HTTPException(status_code=404, detail="Không tìm thấy đơn mua hàng")
    return order


@router.patch("/orders/{order_id}", response_model=PurchaseOrderOut, summary="Cập nhật trạng thái đơn mua hàng (Tuần 10)")
def patch_purchase_order_status(
    order_id: int,
    data: PurchaseOrderStatusUpdate,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_roles("QUAN_LY", "NHAN_VIEN_KHO")),
):
    try:
        return update_purchase_order_status(db, order_id=order_id, status_data=data)
    except LookupError as e:
        raise HTTPException(status_code=404, detail=str(e))
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))


@router.post("/orders/{order_id}/receive", response_model=PurchaseOrderDetailOut, summary="Nhận hàng & nhập kho nguyên tử cho đơn mua hàng (Tuần 10 E2E)")
def receive_order_to_inventory(
    order_id: int,
    data: Optional[PurchaseOrderReceiveRequest] = None,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_roles("QUAN_LY", "NHAN_VIEN_KHO")),
):
    try:
        return receive_purchase_order(db, order_id=order_id, receive_data=data)
    except LookupError as e:
        raise HTTPException(status_code=404, detail=str(e))
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))


@router.get("/{proposal_id}", response_model=PurchaseProposalOut, summary="Chi tiết phiếu đề xuất mua hàng")
def read_proposal_detail(
    proposal_id: int,
    db: Session = Depends(get_db)
):
    proposal = get_proposal_by_id(db, proposal_id=proposal_id)
    if not proposal:
        raise HTTPException(status_code=404, detail="Không tìm thấy phiếu đề xuất")
    return proposal


@router.put("/{proposal_id}/details", response_model=PurchaseProposalOut, summary="Điều chỉnh số lượng các dòng nguyên liệu của phiếu đề xuất (Tuần 8)")
def edit_proposal_details(
    proposal_id: int,
    data: ProposalDetailsUpdateRequest,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_roles("QUAN_LY")),
):
    try:
        return update_proposal_details(db, proposal_id=proposal_id, update_data=data)
    except LookupError as e:
        raise HTTPException(status_code=404, detail=str(e))
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))


@router.post("/{proposal_id}/action", response_model=PurchaseProposalOut, summary="Phê duyệt, Từ chối hoặc Sửa đề xuất (Human-in-the-loop)")
def action_proposal(
    proposal_id: int,
    data: ProposalActionRequest,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_roles("QUAN_LY")),
):
    if isinstance(current_user, User):
        data.nguoi_duyet = current_user.ten_nguoi_dung  # ghi đúng tên người đang đăng nhập
    try:
        return handle_proposal_action(db, proposal_id=proposal_id, action_data=data)
    except LookupError as e:
        raise HTTPException(status_code=404, detail=str(e))
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))


@router.get("/{proposal_id}/orders", response_model=List[PurchaseOrderOut], summary="Danh sách đơn mua hàng sinh ra từ một phiếu đề xuất")
def read_proposal_orders(
    proposal_id: int,
    db: Session = Depends(get_db)
):
    return get_purchase_orders(db, proposal_id=proposal_id)
