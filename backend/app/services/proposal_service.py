import math
from collections import defaultdict
from sqlalchemy.orm import Session
from typing import List, Optional
from datetime import datetime, timedelta

from app.models.proposal import PurchaseProposal, ProposalDetail, ApprovalHistory, PurchaseOrder
from app.models.ingredient import Ingredient
from app.models.inventory import Batch, InventoryTransaction
from app.models.supplier import Supplier, SupplierQuotation
from app.schemas.proposal import (
    PurchaseProposalCreate, PurchaseProposalOut, ProposalDetailOut,
    ProposalDetailsUpdateRequest, ApprovalHistoryOut, ProposalActionRequest,
    PurchaseOrderOut, PurchaseOrderDetailOut, PurchaseOrderStatusUpdate,
    PurchaseOrderReceiveRequest,
)
from app.services.inventory_service import compute_ingredient_metrics, get_incoming_stock_map
from app.services.supplier_service import evaluate_suppliers_mcdm

FINALIZED_PROPOSAL_STATUSES = {"DA_DUYET", "TU_CHOI"}
VALID_ORDER_STATUSES = {"DA_GUI_NCC", "DANG_GIAO", "HOAN_THANH", "HUY"}
TERMINAL_ORDER_STATUSES = {"HOAN_THANH", "HUY"}


def _serialize_detail(d: ProposalDetail) -> ProposalDetailOut:
    return ProposalDetailOut(
        ma_chi_tiet=d.ma_chi_tiet,
        ma_phieu_de_xuat=d.ma_phieu_de_xuat,
        ma_nguyen_lieu=d.ma_nguyen_lieu,
        ma_nha_cung_cap=d.ma_nha_cung_cap,
        so_luong_de_xuat=d.so_luong_de_xuat,
        don_gia_du_kien=d.don_gia_du_kien,
        so_luong_du_doan_7ngay=d.so_luong_du_doan_7ngay,
        ly_do_de_xuat=d.ly_do_de_xuat,
        ten_nguyen_lieu=d.ingredient.ten_nguyen_lieu if d.ingredient else None,
        don_vi_tinh=d.ingredient.don_vi_tinh if d.ingredient else None,
        ten_nha_cung_cap=d.supplier.ten_nha_cung_cap if d.supplier else None,
        thanh_tien=round(d.so_luong_de_xuat * d.don_gia_du_kien, 2),
    )


def _serialize_proposal(p: PurchaseProposal) -> PurchaseProposalOut:
    detail_outs = [_serialize_detail(d) for d in p.details]
    history_outs = [
        ApprovalHistoryOut(
            ma_lich_su=h.ma_lich_su,
            ma_phieu_de_xuat=h.ma_phieu_de_xuat,
            nguoi_duyet=h.nguoi_duyet,
            hanh_dong=h.hanh_dong,
            y_kien=h.y_kien,
            thoi_gian_duyet=h.thoi_gian_duyet,
        )
        for h in p.approval_history
    ]
    return PurchaseProposalOut(
        ma_phieu_de_xuat=p.ma_phieu_de_xuat,
        ngay_tao=p.ngay_tao,
        tong_tien_du_kien=p.tong_tien_du_kien,
        trang_thai=p.trang_thai,
        ly_do_tong_quan=p.ly_do_tong_quan,
        nguoi_tao=p.nguoi_tao,
        details=detail_outs,
        approval_history=history_outs,
    )


def cleanup_empty_proposals(db: Session) -> None:
    """Dọn dẹp các phiếu đề xuất rỗng (không có chi tiết mặt hàng hoặc tổng tiền <= 0)."""
    all_proposals = db.query(PurchaseProposal).all()
    deleted_any = False
    for p in all_proposals:
        if len(p.details) == 0 or (p.tong_tien_du_kien or 0) <= 0:
            db.delete(p)
            deleted_any = True
    if deleted_any:
        db.commit()


def get_proposals(
    db: Session,
    status_filter: Optional[str] = None
) -> List[PurchaseProposalOut]:
    cleanup_empty_proposals(db)
    query = db.query(PurchaseProposal)
    if status_filter:
        query = query.filter(PurchaseProposal.trang_thai == status_filter)

    proposals = query.order_by(PurchaseProposal.ma_phieu_de_xuat.desc()).all()
    return [_serialize_proposal(p) for p in proposals]


def get_proposal_by_id(db: Session, proposal_id: int) -> Optional[PurchaseProposalOut]:
    p = db.query(PurchaseProposal).filter(PurchaseProposal.ma_phieu_de_xuat == proposal_id).first()
    if not p:
        return None
    return _serialize_proposal(p)


def create_manual_proposal(
    db: Session,
    data: PurchaseProposalCreate,
    creator_name: Optional[str] = None,
) -> PurchaseProposalOut:
    """Tạo phiếu đề xuất mua hàng thủ công (luôn ở trạng thái CHO_DUYET, tổng tiền do code tính)."""
    if not data.details:
        raise ValueError("Phiếu đề xuất phải có ít nhất một mặt hàng")

    proposal = PurchaseProposal(
        ngay_tao=datetime.now(),
        tong_tien_du_kien=0.0,
        trang_thai="CHO_DUYET",
        ly_do_tong_quan=data.ly_do_tong_quan or "Phiếu đề xuất mua hàng tạo thủ công chờ quản lý phê duyệt.",
        nguoi_tao=(data.nguoi_tao or creator_name or "Quản lý cửa hàng")[:50],
    )
    db.add(proposal)
    db.flush()

    total_amount = 0.0
    for item in data.details:
        if not math.isfinite(item.so_luong_de_xuat) or item.so_luong_de_xuat <= 0:
            raise ValueError("Số lượng đề xuất phải lớn hơn 0")
        if not math.isfinite(item.don_gia_du_kien) or item.don_gia_du_kien < 0:
            raise ValueError("Đơn giá dự kiến không hợp lệ")

        ing = db.query(Ingredient).filter(Ingredient.ma_nguyen_lieu == item.ma_nguyen_lieu).first()
        if not ing:
            raise ValueError(f"Không tìm thấy nguyên liệu #{item.ma_nguyen_lieu}")
        sup = db.query(Supplier).filter(Supplier.ma_nha_cung_cap == item.ma_nha_cung_cap).first()
        if not sup:
            raise ValueError(f"Không tìm thấy nhà cung cấp #{item.ma_nha_cung_cap}")

        qty = round(float(item.so_luong_de_xuat), 2)
        price = round(float(item.don_gia_du_kien), 2)
        total_amount += round(qty * price, 2)

        db.add(ProposalDetail(
            ma_phieu_de_xuat=proposal.ma_phieu_de_xuat,
            ma_nguyen_lieu=item.ma_nguyen_lieu,
            ma_nha_cung_cap=item.ma_nha_cung_cap,
            so_luong_de_xuat=qty,
            don_gia_du_kien=price,
            so_luong_du_doan_7ngay=float(item.so_luong_du_doan_7ngay or 0.0),
            ly_do_de_xuat=item.ly_do_de_xuat,
        ))

    if total_amount <= 0:
        raise ValueError("Tổng tiền dự kiến của phiếu đề xuất phải lớn hơn 0")

    proposal.tong_tien_du_kien = round(total_amount, 2)
    db.commit()
    return get_proposal_by_id(db, proposal.ma_phieu_de_xuat)


def update_proposal_details(
    db: Session,
    proposal_id: int,
    update_data: ProposalDetailsUpdateRequest,
) -> PurchaseProposalOut:
    """
    Cập nhật số lượng đề xuất và/hoặc đổi nhà cung cấp cho từng dòng của phiếu đề xuất và tính lại `tong_tien_du_kien`.
    Chỉ cho phép chỉnh sửa khi phiếu đang ở trạng thái CHO_DUYET hoặc DA_SUA.
    """
    p = db.query(PurchaseProposal).filter(PurchaseProposal.ma_phieu_de_xuat == proposal_id).first()
    if not p:
        raise LookupError("Không tìm thấy phiếu đề xuất")

    if p.trang_thai in FINALIZED_PROPOSAL_STATUSES:
        raise ValueError(
            f"Phiếu đề xuất #{proposal_id} đã ở trạng thái {p.trang_thai}, không thể chỉnh sửa số lượng"
        )

    detail_map = {d.ma_chi_tiet: d for d in p.details}
    pending_updates = {}

    for item in update_data.details:
        if item.ma_chi_tiet not in detail_map:
            raise ValueError(
                f"Chi tiết #{item.ma_chi_tiet} không thuộc phiếu đề xuất #{proposal_id}"
            )
        qty = float(item.so_luong_de_xuat)
        if not math.isfinite(qty) or qty < 0:
            raise ValueError("Số lượng đề xuất phải là số hợp lệ lớn hơn hoặc bằng 0")
        d_orig = detail_map[item.ma_chi_tiet]
        new_sup_id = d_orig.ma_nha_cung_cap
        new_price = float(d_orig.don_gia_du_kien)
        if item.ma_nha_cung_cap is not None and int(item.ma_nha_cung_cap) != d_orig.ma_nha_cung_cap:
            sup = db.query(Supplier).filter(
                Supplier.ma_nha_cung_cap == int(item.ma_nha_cung_cap),
                Supplier.trang_thai == True,
            ).first()
            if not sup:
                raise ValueError(f"Nhà cung cấp #{item.ma_nha_cung_cap} không tồn tại hoặc đã ngừng hợp tác")
            quot = db.query(SupplierQuotation).filter(
                SupplierQuotation.ma_nha_cung_cap == sup.ma_nha_cung_cap,
                SupplierQuotation.ma_nguyen_lieu == d_orig.ma_nguyen_lieu,
            ).first()
            if not quot or float(quot.don_gia or 0) <= 0:
                raise ValueError(
                    f"Nhà cung cấp '{sup.ten_nha_cung_cap}' chưa có báo giá cho nguyên liệu #{d_orig.ma_nguyen_lieu}"
                )
            new_sup_id = sup.ma_nha_cung_cap
            new_price = round(float(quot.don_gia), 2)
        pending_updates[item.ma_chi_tiet] = (round(qty, 2), new_sup_id, new_price)

    # Kiểm tra trước tổng tiền sau chỉnh sửa để tránh phiếu có tổng tiền = 0
    projected_total = 0.0
    for d in p.details:
        if d.ma_chi_tiet in pending_updates:
            new_qty, _, new_price = pending_updates[d.ma_chi_tiet]
        else:
            new_qty, new_price = d.so_luong_de_xuat, d.don_gia_du_kien
        projected_total += round(new_qty * new_price, 2)

    if projected_total <= 0:
        raise ValueError("Tổng tiền dự kiến sau điều chỉnh phải lớn hơn 0 (ít nhất một mặt hàng có số lượng > 0)")

    for detail_id, (new_qty, new_sup_id, new_price) in pending_updates.items():
        d_target = detail_map[detail_id]
        d_target.so_luong_de_xuat = new_qty
        d_target.ma_nha_cung_cap = new_sup_id
        d_target.don_gia_du_kien = new_price

    p.tong_tien_du_kien = round(projected_total, 2)
    db.commit()
    return get_proposal_by_id(db, proposal_id)


def handle_proposal_action(
    db: Session,
    proposal_id: int,
    action_data: ProposalActionRequest
) -> PurchaseProposalOut:
    p = db.query(PurchaseProposal).filter(PurchaseProposal.ma_phieu_de_xuat == proposal_id).first()
    if not p:
        raise LookupError("Phiếu đề xuất không tồn tại")

    # Ràng buộc Tuần 8: Không cho duyệt / sửa / từ chối lại phiếu đã chốt (DA_DUYET hoặc TU_CHOI)
    if p.trang_thai in FINALIZED_PROPOSAL_STATUSES:
        raise ValueError(
            f"Phiếu đề xuất #{proposal_id} đã được chốt ở trạng thái {p.trang_thai}, không thể thay đổi quyết định"
        )

    action = (action_data.hanh_dong or "").strip().upper()
    reason = (action_data.y_kien or "").strip()

    if action == "APPROVE":
        # Tính lại tổng tiền dựa trên số lượng hiện tại (đã phản ánh các chỉnh sửa từ PUT /details)
        supplier_items = defaultdict(list)
        recalculated_total = 0.0
        for d in p.details:
            if d.so_luong_de_xuat > 0:
                supplier_items[d.ma_nha_cung_cap].append(d)
                recalculated_total += round(d.so_luong_de_xuat * d.don_gia_du_kien, 2)

        if not supplier_items or recalculated_total <= 0:
            raise ValueError("Không thể phê duyệt phiếu không có mặt hàng nào có số lượng > 0")

        p.tong_tien_du_kien = round(recalculated_total, 2)
        p.trang_thai = "DA_DUYET"

        # Tự động sinh Đơn mua hàng (DON_MUA_HANG / PurchaseOrder) theo từng NCC
        for sup_id, items in supplier_items.items():
            sup_total = round(sum(d.so_luong_de_xuat * d.don_gia_du_kien for d in items), 2)
            existing_po = db.query(PurchaseOrder).filter(
                PurchaseOrder.ma_phieu_de_xuat == proposal_id,
                PurchaseOrder.ma_nha_cung_cap == sup_id,
            ).first()
            if not existing_po:
                quotations = db.query(SupplierQuotation).filter(
                    SupplierQuotation.ma_nha_cung_cap == sup_id,
                    SupplierQuotation.ma_nguyen_lieu.in_([d.ma_nguyen_lieu for d in items]),
                ).all()
                max_lead = max([q.thoi_gian_giao_hang for q in quotations], default=2)
                est_delivery = datetime.now() + timedelta(days=max_lead)

                po = PurchaseOrder(
                    ma_phieu_de_xuat=proposal_id,
                    ma_nha_cung_cap=sup_id,
                    tong_tien=sup_total,
                    trang_thai="DA_GUI_NCC",
                    ngay_giao_du_kien=est_delivery,
                )
                db.add(po)
        if not reason:
            reason = "Đồng ý phê duyệt theo số lượng đề xuất."
    elif action == "REJECT":
        # Ràng buộc số 3: Từ chối bắt buộc có lý do rõ ràng để lưu lịch sử bất biến
        if not reason:
            raise ValueError("Từ chối phiếu đề xuất bắt buộc phải ghi rõ lý do (y_kien)")
        p.trang_thai = "TU_CHOI"
    elif action == "MODIFY":
        p.trang_thai = "DA_SUA"
        if not reason:
            reason = "Yêu cầu điều chỉnh số lượng đề xuất."
    else:
        raise ValueError("Hành động không hợp lệ: phải là APPROVE, REJECT hoặc MODIFY")

    history = ApprovalHistory(
        ma_phieu_de_xuat=proposal_id,
        nguoi_duyet=action_data.nguoi_duyet,
        hanh_dong=action,
        y_kien=reason,
        thoi_gian_duyet=datetime.now()
    )
    db.add(history)
    db.commit()

    return get_proposal_by_id(db, proposal_id)


def get_approval_history(
    db: Session,
    proposal_id: Optional[int] = None,
    hanh_dong: Optional[str] = None,
    limit: int = 100,
) -> List[ApprovalHistoryOut]:
    """Lấy lịch sử phê duyệt bất biến (Audit Log - chỉ đọc, không sửa/xóa)."""
    query = db.query(ApprovalHistory)
    if proposal_id is not None:
        query = query.filter(ApprovalHistory.ma_phieu_de_xuat == proposal_id)
    if hanh_dong:
        query = query.filter(ApprovalHistory.hanh_dong == hanh_dong.strip().upper())

    logs = query.order_by(ApprovalHistory.thoi_gian_duyet.desc(), ApprovalHistory.ma_lich_su.desc()).limit(limit).all()
    return [
        ApprovalHistoryOut(
            ma_lich_su=h.ma_lich_su,
            ma_phieu_de_xuat=h.ma_phieu_de_xuat,
            nguoi_duyet=h.nguoi_duyet,
            hanh_dong=h.hanh_dong,
            y_kien=h.y_kien,
            thoi_gian_duyet=h.thoi_gian_duyet,
        )
        for h in logs
    ]


def _serialize_purchase_order(o: PurchaseOrder) -> PurchaseOrderOut:
    return PurchaseOrderOut(
        ma_don_mua=o.ma_don_mua,
        ma_phieu_de_xuat=o.ma_phieu_de_xuat,
        ma_nha_cung_cap=o.ma_nha_cung_cap,
        ten_nha_cung_cap=o.supplier.ten_nha_cung_cap if o.supplier else None,
        sdt_nha_cung_cap=o.supplier.sdt if o.supplier else None,
        ngay_tao=o.ngay_tao,
        tong_tien=o.tong_tien,
        trang_thai=o.trang_thai,
        ngay_giao_du_kien=o.ngay_giao_du_kien,
    )


def get_purchase_orders(
    db: Session,
    proposal_id: Optional[int] = None,
    supplier_id: Optional[int] = None,
    trang_thai: Optional[str] = None,
) -> List[PurchaseOrderOut]:
    """Lấy danh sách Đơn mua hàng (DON_MUA_HANG) đã sinh từ các phiếu đề xuất được duyệt."""
    query = db.query(PurchaseOrder)
    if proposal_id is not None:
        query = query.filter(PurchaseOrder.ma_phieu_de_xuat == proposal_id)
    if supplier_id is not None:
        query = query.filter(PurchaseOrder.ma_nha_cung_cap == supplier_id)

    orders = query.order_by(PurchaseOrder.ma_don_mua.desc()).all()
    now_date = datetime.now().date()
    status_filter = trang_thai.strip().upper() if trang_thai else None

    results = []
    for o in orders:
        if status_filter:
            if status_filter == "QUA_HAN":
                is_overdue = (
                    o.trang_thai in ("DA_GUI_NCC", "DANG_GIAO")
                    and o.ngay_giao_du_kien is not None
                    and o.ngay_giao_du_kien.date() < now_date
                )
                if not is_overdue:
                    continue
            elif o.trang_thai != status_filter:
                continue
        results.append(_serialize_purchase_order(o))
    return results


def get_purchase_order_detail(db: Session, order_id: int) -> Optional[PurchaseOrderDetailOut]:
    """Chi tiết 1 đơn mua hàng kèm dòng nguyên liệu của NCC đó và số lô đã nhập kho."""
    o = db.query(PurchaseOrder).filter(PurchaseOrder.ma_don_mua == order_id).first()
    if not o:
        return None

    lines: List[ProposalDetailOut] = []
    if o.ma_phieu_de_xuat is not None:
        details = db.query(ProposalDetail).filter(
            ProposalDetail.ma_phieu_de_xuat == o.ma_phieu_de_xuat,
            ProposalDetail.ma_nha_cung_cap == o.ma_nha_cung_cap,
            ProposalDetail.so_luong_de_xuat > 0,
        ).all()
        lines = [_serialize_detail(d) for d in details]

    batch_prefix = f"DMH-{o.ma_don_mua:04d}-"
    received_batches = db.query(Batch).filter(
        Batch.ma_lo_nha_cung_cap.like(f"{batch_prefix}%")
    ).count()

    return PurchaseOrderDetailOut(
        ma_don_mua=o.ma_don_mua,
        ma_phieu_de_xuat=o.ma_phieu_de_xuat,
        ma_nha_cung_cap=o.ma_nha_cung_cap,
        ten_nha_cung_cap=o.supplier.ten_nha_cung_cap if o.supplier else None,
        sdt_nha_cung_cap=o.supplier.sdt if o.supplier else None,
        ngay_tao=o.ngay_tao,
        tong_tien=o.tong_tien,
        trang_thai=o.trang_thai,
        ngay_giao_du_kien=o.ngay_giao_du_kien,
        chi_tiet_don_hang=lines,
        so_lo_da_nhap=received_batches,
        da_nhap_kho=(o.trang_thai == "HOAN_THANH" or received_batches > 0),
    )


def update_purchase_order_status(
    db: Session,
    order_id: int,
    status_data: PurchaseOrderStatusUpdate,
) -> PurchaseOrderOut:
    """Tuần 10: Cập nhật trạng thái Đơn mua hàng (PATCH /api/v1/proposals/orders/{id})."""
    o = db.query(PurchaseOrder).filter(PurchaseOrder.ma_don_mua == order_id).first()
    if not o:
        raise LookupError("Không tìm thấy đơn mua hàng")

    new_status = (status_data.trang_thai or "").strip().upper()
    if new_status not in VALID_ORDER_STATUSES:
        raise ValueError(
            f"Trạng thái đơn mua hàng không hợp lệ. Phải thuộc: {', '.join(sorted(VALID_ORDER_STATUSES))}"
        )

    if o.trang_thai in TERMINAL_ORDER_STATUSES and new_status != o.trang_thai:
        raise ValueError(
            f"Đơn mua hàng #{order_id} đã ở trạng thái kết thúc ({o.trang_thai}), không thể chuyển sang {new_status}"
        )

    o.trang_thai = new_status
    db.commit()
    db.refresh(o)
    return _serialize_purchase_order(o)


def receive_purchase_order(
    db: Session,
    order_id: int,
    receive_data: Optional[PurchaseOrderReceiveRequest] = None,
) -> PurchaseOrderDetailOut:
    """
    Tuần 10: Nhận hàng & Nhập kho nguyên tử cho một Đơn mua hàng (End-to-End).
    - Tạo lô hàng (LO_HANG) với mã lô `DMH-xxxx-NLy`
    - Cộng tồn kho hiện tại của từng nguyên liệu
    - Ghi giao dịch kho `NHAP`
    - Chuyển trạng thái đơn sang `HOAN_THANH`
    Tất cả thực hiện trong 1 transaction duy nhất.
    """
    o = db.query(PurchaseOrder).filter(PurchaseOrder.ma_don_mua == order_id).first()
    if not o:
        raise LookupError("Không tìm thấy đơn mua hàng")

    if o.trang_thai == "HOAN_THANH":
        raise ValueError(f"Đơn mua hàng #{order_id} đã được nhập kho hoàn tất trước đó")
    if o.trang_thai == "HUY":
        raise ValueError(f"Đơn mua hàng #{order_id} đã bị hủy, không thể nhận hàng")

    # Lấy danh sách dòng hàng gốc từ phiếu đề xuất (cùng NCC)
    ordered_lines: List[ProposalDetail] = []
    if o.ma_phieu_de_xuat is not None:
        ordered_lines = db.query(ProposalDetail).filter(
            ProposalDetail.ma_phieu_de_xuat == o.ma_phieu_de_xuat,
            ProposalDetail.ma_nha_cung_cap == o.ma_nha_cung_cap,
            ProposalDetail.so_luong_de_xuat > 0,
        ).all()
    ordered_by_ing = {d.ma_nguyen_lieu: d for d in ordered_lines}

    items_to_receive = []
    if receive_data and receive_data.items:
        for req_item in receive_data.items:
            if not math.isfinite(req_item.so_luong_thuc_nhan) or req_item.so_luong_thuc_nhan < 0:
                raise ValueError("Số lượng thực nhận không được âm")
            if req_item.so_luong_thuc_nhan == 0:
                continue
            ref_line = ordered_by_ing.get(req_item.ma_nguyen_lieu)
            unit_price = (
                float(req_item.don_gia_nhap)
                if req_item.don_gia_nhap is not None
                else (float(ref_line.don_gia_du_kien) if ref_line else 0.0)
            )
            items_to_receive.append({
                "ma_nguyen_lieu": req_item.ma_nguyen_lieu,
                "so_luong": round(float(req_item.so_luong_thuc_nhan), 3),
                "han_su_dung": req_item.han_su_dung,
                "don_gia_nhap": round(unit_price, 2),
            })
    else:
        for d in ordered_lines:
            items_to_receive.append({
                "ma_nguyen_lieu": d.ma_nguyen_lieu,
                "so_luong": round(float(d.so_luong_de_xuat), 3),
                "han_su_dung": None,
                "don_gia_nhap": round(float(d.don_gia_du_kien), 2),
            })

    if not items_to_receive:
        raise ValueError("Không có mặt hàng hợp lệ nào để nhận hàng nhập kho")

    note_suffix = f" - {receive_data.ghi_chu.strip()}" if (receive_data and receive_data.ghi_chu) else ""
    actual_total = 0.0

    for item in items_to_receive:
        ing = db.query(Ingredient).filter(Ingredient.ma_nguyen_lieu == item["ma_nguyen_lieu"]).first()
        if not ing:
            raise ValueError(f"Không tìm thấy nguyên liệu #{item['ma_nguyen_lieu']}")

        batch_code = f"DMH-{o.ma_don_mua:04d}-NL{ing.ma_nguyen_lieu}"
        batch = Batch(
            ma_nguyen_lieu=ing.ma_nguyen_lieu,
            ma_lo_nha_cung_cap=batch_code,
            so_luong_nhap=item["so_luong"],
            so_luong_con_lai=item["so_luong"],
            han_su_dung=item["han_su_dung"],
            don_gia_nhap=item["don_gia_nhap"],
        )
        db.add(batch)

        ing.ton_kho_hien_tai = round(float(ing.ton_kho_hien_tai or 0.0) + item["so_luong"], 3)
        tx = InventoryTransaction(
            ma_nguyen_lieu=ing.ma_nguyen_lieu,
            loai_giao_dich="NHAP",
            so_luong=item["so_luong"],
            ma_tham_chieu=batch_code,
            ghi_chu=f"Nhận hàng đơn DMH-{o.ma_don_mua:04d}{note_suffix}"[:255],
        )
        db.add(tx)
        actual_total += round(item["so_luong"] * item["don_gia_nhap"], 2)

    o.trang_thai = "HOAN_THANH"
    if actual_total > 0:
        o.tong_tien = round(actual_total, 2)

    db.commit()
    return get_purchase_order_detail(db, order_id)


def generate_ai_proposal(db: Session) -> PurchaseProposalOut:
    """
    AI Procurement Agent (Kiến trúc Kết hợp Đa Mô hình - Hybrid Multi-Model AI Tuần 7):
    Kết hợp các mô hình dự báo chuỗi thời gian ML (Ensemble_HW_Ridge / HoltWinters / Fourier_Ridge),
    công thức tối ưu tồn kho (Dynamic ROP & Safety Stock), kiểm tra lô hàng FEFO,
    thuật toán đa tiêu chí MCDM và bộ điều phối Gemini Function Calling (4 Tools)
    để tự động sinh Phiếu đề xuất mua hàng ở trạng thái CHO_DUYET.
    """
    from app.services.dich_vu_ke_hoach_bo_sung import chay_ai_procurement_agent

    ket_qua_agent = chay_ai_procurement_agent(db=db)
    if ket_qua_agent.ma_phieu_de_xuat:
        phieu = get_proposal_by_id(db, ket_qua_agent.ma_phieu_de_xuat)
        if phieu:
            return phieu
    cleanup_empty_proposals(db)

    ingredients = db.query(Ingredient).filter(Ingredient.trang_thai == True).all()
    incoming_map = get_incoming_stock_map(db)
    depleted_items = []

    for ing in ingredients:
        inc = incoming_map.get(ing.ma_nguyen_lieu, 0.0)
        tinh_trang, nhu_cau_7ngay, rop, can_bo_sung, thong_bao = compute_ingredient_metrics(db, ing, incoming_qty=inc)
        if tinh_trang == "NGUY_CO_THIEU" and can_bo_sung > 0:
            depleted_items.append((ing, nhu_cau_7ngay, rop, can_bo_sung))

    # Không tự bịa đề xuất mua khi toàn bộ kho đang đủ hàng (có xét hàng đang giao)
    if not depleted_items:
        raise ValueError("Tất cả nguyên liệu hiện đều đủ hàng (hoặc đã có đơn đang giao), chưa cần tạo phiếu đề xuất mua mới.")

    quoted_candidates = []
    unquoted_names = []
    for ing, nhu_cau_7ngay, rop, can_bo_sung in depleted_items:
        mcdm_res = evaluate_suppliers_mcdm(db, ing.ma_nguyen_lieu)
        best_supplier = mcdm_res.nha_cung_cap_toi_uu

        quotation = None
        if best_supplier:
            quotation = db.query(SupplierQuotation).join(Supplier).filter(
                Supplier.trang_thai == True,
                SupplierQuotation.ma_nguyen_lieu == ing.ma_nguyen_lieu,
                SupplierQuotation.ma_nha_cung_cap == best_supplier.ma_nha_cung_cap,
            ).first()

        if not quotation:
            quotation = db.query(SupplierQuotation).join(Supplier).filter(
                Supplier.trang_thai == True,
                SupplierQuotation.ma_nguyen_lieu == ing.ma_nguyen_lieu,
            ).first()

        if not quotation:
            unquoted_names.append(ing.ten_nguyen_lieu)
            continue
        quoted_candidates.append((ing, nhu_cau_7ngay, rop, can_bo_sung, best_supplier, quotation))

    if not quoted_candidates:
        sample = ", ".join(unquoted_names[:3])
        raise ValueError(
            f"Các nguyên liệu thiếu hàng ({sample}) chưa có báo giá nhà cung cấp. "
            "Hãy thêm báo giá ở trang Nhà cung cấp trước khi lập đề xuất."
        )

    now = datetime.now()
    note_skip = f" (Bỏ qua {len(unquoted_names)} mặt hàng chưa có báo giá NCC)." if unquoted_names else ""
    proposal = PurchaseProposal(
        ngay_tao=now,
        tong_tien_du_kien=0.0,
        trang_thai="CHO_DUYET",
        ly_do_tong_quan=(
            f"AI Procurement Agent đã quét toàn bộ {len(ingredients)} nguyên vật liệu và phát hiện "
            f"{len(quoted_candidates)} mặt hàng chạm ngưỡng cảnh báo tồn kho (ROP). "
            f"Hệ thống đã tính nhu cầu 7 ngày tới, đối chiếu báo giá các nhà cung cấp "
            f"bằng giải thuật MCDM và chọn đối tác tối ưu nhất.{note_skip}"
        ),
        nguoi_tao="AI Procurement Agent (MCDM & ROP Engine)"
    )
    db.add(proposal)
    db.flush()

    total_amount = 0.0
    for ing, nhu_cau_7ngay, rop, can_bo_sung, best_supplier, quotation in quoted_candidates:
        supplier_id = quotation.ma_nha_cung_cap
        unit_price = float(quotation.don_gia)
        moq = float(quotation.so_luong_dat_toi_thieu or 1.0)
        lead_time = int(quotation.thoi_gian_giao_hang or 2)

        raw_qty = max(can_bo_sung, moq, 1.0)
        order_qty = round(math.ceil(raw_qty / moq) * moq, 1) if moq > 0 else round(raw_qty, 1)
        subtotal = round(order_qty * unit_price, 2)
        total_amount += subtotal

        supplier_name = best_supplier.ten_nha_cung_cap if best_supplier else (quotation.supplier.ten_nha_cung_cap if quotation.supplier else f"NCC #{supplier_id}")
        score_val = best_supplier.diem_tong_hop_mcdm if best_supplier else 85.0

        detail = ProposalDetail(
            ma_phieu_de_xuat=proposal.ma_phieu_de_xuat,
            ma_nguyen_lieu=ing.ma_nguyen_lieu,
            ma_nha_cung_cap=supplier_id,
            so_luong_de_xuat=order_qty,
            don_gia_du_kien=unit_price,
            so_luong_du_doan_7ngay=nhu_cau_7ngay,
            ly_do_de_xuat=(
                f"Tồn kho còn {ing.ton_kho_hien_tai} {ing.don_vi_tinh} ≤ ROP {rop} {ing.don_vi_tinh}. "
                f"Nhu cầu 7 ngày tới là {nhu_cau_7ngay} {ing.don_vi_tinh}. "
                f"Chọn '{supplier_name}' đạt điểm MCDM cao nhất ({score_val}/100), "
                f"Lead time {lead_time} ngày, đơn giá {unit_price:,.0f}đ. "
                f"Số lượng đặt {order_qty} {ing.don_vi_tinh} đã làm tròn theo MOQ ({moq} {ing.don_vi_tinh})."
            )
        )
        db.add(detail)

    proposal.tong_tien_du_kien = round(total_amount, 2)
    db.commit()
    db.refresh(proposal)
    return get_proposal_by_id(db, proposal.ma_phieu_de_xuat)
