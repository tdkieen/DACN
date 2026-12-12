import math
from sqlalchemy.orm import Session
from typing import Any, Dict, List, Optional
from datetime import datetime

from app.models.supplier import Supplier, SupplierQuotation
from app.models.ingredient import Ingredient
from app.schemas.supplier import (
    SupplierCreate, SupplierUpdate, SupplierOut, SupplierQuotationCreate,
    SupplierQuotationOut, SupplierCompareResult, SupplierMCDMScore
)

MCDM_WEIGHT_PROFILES: Dict[str, Dict[str, float]] = {
    "CAN_BANG": {"gia": 0.40, "lead_time": 0.30, "chat_luong": 0.15, "uy_tin": 0.15},
    "UU_TIEN_GIA": {"gia": 0.60, "lead_time": 0.15, "chat_luong": 0.15, "uy_tin": 0.10},
    "UU_TIEN_GIAO_NHANH": {"gia": 0.20, "lead_time": 0.55, "chat_luong": 0.15, "uy_tin": 0.10},
}

def get_suppliers(db: Session, search: Optional[str] = None) -> List[SupplierOut]:
    query = db.query(Supplier).filter(Supplier.trang_thai == True)
    if search:
        query = query.filter(Supplier.ten_nha_cung_cap.ilike(f"%{search}%"))

    suppliers = query.order_by(Supplier.ma_nha_cung_cap.asc()).all()
    results = []
    for s in suppliers:
        quotation_outs = []
        for q in s.quotations:
            q_out = SupplierQuotationOut(
                ma_nha_cung_cap=q.ma_nha_cung_cap,
                ma_nguyen_lieu=q.ma_nguyen_lieu,
                don_gia=q.don_gia,
                so_luong_dat_toi_thieu=q.so_luong_dat_toi_thieu,
                thoi_gian_giao_hang=q.thoi_gian_giao_hang,
                ngay_cap_nhat_gia=q.ngay_cap_nhat_gia,
                ten_nha_cung_cap=s.ten_nha_cung_cap,
                ten_nguyen_lieu=q.ingredient.ten_nguyen_lieu if q.ingredient else None
            )
            quotation_outs.append(q_out)

        s_out = SupplierOut(
            ma_nha_cung_cap=s.ma_nha_cung_cap,
            ten_nha_cung_cap=s.ten_nha_cung_cap,
            nguoi_lien_he=s.nguoi_lien_he,
            email=s.email,
            sdt=s.sdt,
            dia_chi=s.dia_chi,
            thoi_gian_giao_du_kien=s.thoi_gian_giao_du_kien,
            diem_uy_tin=s.diem_uy_tin,
            diem_chat_luong=s.diem_chat_luong,
            trang_thai=s.trang_thai,
            ngay_tao=s.ngay_tao,
            quotations=quotation_outs
        )
        results.append(s_out)
    return results

def get_supplier_by_id(db: Session, supplier_id: int) -> Optional[SupplierOut]:
    s = db.query(Supplier).filter(Supplier.ma_nha_cung_cap == supplier_id).first()
    if not s:
        return None

    quotation_outs = []
    for q in s.quotations:
        quotation_outs.append(
            SupplierQuotationOut(
                ma_nha_cung_cap=q.ma_nha_cung_cap,
                ma_nguyen_lieu=q.ma_nguyen_lieu,
                don_gia=q.don_gia,
                so_luong_dat_toi_thieu=q.so_luong_dat_toi_thieu,
                thoi_gian_giao_hang=q.thoi_gian_giao_hang,
                ngay_cap_nhat_gia=q.ngay_cap_nhat_gia,
                ten_nha_cung_cap=s.ten_nha_cung_cap,
                ten_nguyen_lieu=q.ingredient.ten_nguyen_lieu if q.ingredient else None
            )
        )

    return SupplierOut(
        ma_nha_cung_cap=s.ma_nha_cung_cap,
        ten_nha_cung_cap=s.ten_nha_cung_cap,
        nguoi_lien_he=s.nguoi_lien_he,
        email=s.email,
        sdt=s.sdt,
        dia_chi=s.dia_chi,
        thoi_gian_giao_du_kien=s.thoi_gian_giao_du_kien,
        diem_uy_tin=s.diem_uy_tin,
        diem_chat_luong=s.diem_chat_luong,
        trang_thai=s.trang_thai,
        ngay_tao=s.ngay_tao,
        quotations=quotation_outs
    )

def create_supplier(db: Session, data: SupplierCreate) -> Supplier:
    ten = (data.ten_nha_cung_cap or "").strip()
    if not ten:
        raise ValueError("Tên nhà cung cấp không được để trống")
    if data.thoi_gian_giao_du_kien < 1:
        raise ValueError("Thời gian giao dự kiến phải từ 1 ngày trở lên")
    if not (1.0 <= float(data.diem_uy_tin) <= 5.0):
        raise ValueError("Điểm uy tín phải nằm trong khoảng 1 đến 5")
    if not (1.0 <= float(data.diem_chat_luong) <= 5.0):
        raise ValueError("Điểm chất lượng phải nằm trong khoảng 1 đến 5")

    payload = data.model_dump()
    payload["ten_nha_cung_cap"] = ten
    s = Supplier(**payload)
    db.add(s)
    db.commit()
    db.refresh(s)
    return s

def update_supplier(db: Session, supplier_id: int, data: SupplierUpdate) -> Optional[Supplier]:
    s = db.query(Supplier).filter(Supplier.ma_nha_cung_cap == supplier_id).first()
    if not s:
        return None
    updates = data.model_dump(exclude_unset=True)
    if "ten_nha_cung_cap" in updates and updates["ten_nha_cung_cap"] is not None:
        ten = str(updates["ten_nha_cung_cap"]).strip()
        if not ten:
            raise ValueError("Tên nhà cung cấp không được để trống")
        updates["ten_nha_cung_cap"] = ten
    if "thoi_gian_giao_du_kien" in updates and updates["thoi_gian_giao_du_kien"] is not None:
        if int(updates["thoi_gian_giao_du_kien"]) < 1:
            raise ValueError("Thời gian giao dự kiến phải từ 1 ngày trở lên")
    if "diem_uy_tin" in updates and updates["diem_uy_tin"] is not None:
        if not (1.0 <= float(updates["diem_uy_tin"]) <= 5.0):
            raise ValueError("Điểm uy tín phải nằm trong khoảng 1 đến 5")
    if "diem_chat_luong" in updates and updates["diem_chat_luong"] is not None:
        if not (1.0 <= float(updates["diem_chat_luong"]) <= 5.0):
            raise ValueError("Điểm chất lượng phải nằm trong khoảng 1 đến 5")

    for k, v in updates.items():
        setattr(s, k, v)
    db.commit()
    db.refresh(s)
    return s

def delete_supplier(db: Session, supplier_id: int) -> bool:
    s = db.query(Supplier).filter(Supplier.ma_nha_cung_cap == supplier_id).first()
    if not s:
        return False
    s.trang_thai = False
    db.commit()
    return True

def create_or_update_quotation(db: Session, data: SupplierQuotationCreate) -> SupplierQuotation:
    if not math.isfinite(data.don_gia) or data.don_gia <= 0:
        raise ValueError("Đơn giá báo giá phải lớn hơn 0")
    if not math.isfinite(data.so_luong_dat_toi_thieu) or data.so_luong_dat_toi_thieu <= 0:
        raise ValueError("Số lượng đặt tối thiểu (MOQ) phải lớn hơn 0")
    if data.thoi_gian_giao_hang < 1:
        raise ValueError("Thời gian giao hàng phải từ 1 ngày trở lên")

    sup = db.query(Supplier).filter(Supplier.ma_nha_cung_cap == data.ma_nha_cung_cap).first()
    if not sup:
        raise LookupError(f"Không tìm thấy nhà cung cấp #{data.ma_nha_cung_cap}")
    ing = db.query(Ingredient).filter(Ingredient.ma_nguyen_lieu == data.ma_nguyen_lieu).first()
    if not ing:
        raise LookupError(f"Không tìm thấy nguyên liệu #{data.ma_nguyen_lieu}")

    quotation = db.query(SupplierQuotation).filter(
        SupplierQuotation.ma_nha_cung_cap == data.ma_nha_cung_cap,
        SupplierQuotation.ma_nguyen_lieu == data.ma_nguyen_lieu
    ).first()

    if quotation:
        quotation.don_gia = round(float(data.don_gia), 2)
        quotation.so_luong_dat_toi_thieu = round(float(data.so_luong_dat_toi_thieu), 3)
        quotation.thoi_gian_giao_hang = int(data.thoi_gian_giao_hang)
        quotation.ngay_cap_nhat_gia = datetime.now()
    else:
        quotation = SupplierQuotation(
            ma_nha_cung_cap=data.ma_nha_cung_cap,
            ma_nguyen_lieu=data.ma_nguyen_lieu,
            don_gia=round(float(data.don_gia), 2),
            so_luong_dat_toi_thieu=round(float(data.so_luong_dat_toi_thieu), 3),
            thoi_gian_giao_hang=int(data.thoi_gian_giao_hang),
        )
        db.add(quotation)

    db.commit()
    db.refresh(quotation)
    return quotation


def delete_quotation(db: Session, supplier_id: int, ingredient_id: int) -> bool:
    quotation = db.query(SupplierQuotation).filter(
        SupplierQuotation.ma_nha_cung_cap == supplier_id,
        SupplierQuotation.ma_nguyen_lieu == ingredient_id,
    ).first()
    if not quotation:
        return False
    db.delete(quotation)
    db.commit()
    return True

def evaluate_suppliers_mcdm(
    db: Session,
    ingredient_id: int,
    weights: Optional[Dict[str, float]] = None,
) -> SupplierCompareResult:
    """
    Thuật toán Đánh giá Nhà cung cấp đa tiêu chuẩn (MCDM) theo Mục 6.3 Đặc tả:
    Score(k) = w_gia * (Gia_min / Gia_k)
             + w_lead * (LeadTime_min / LeadTime_k)
             + w_chat_luong * (ChatLuong_k / 5.0)
             + w_uy_tin * (UyTin_k / Max_UyTin)
    Mặc định: w_gia=0.40, w_lead=0.30, w_chat_luong=0.15, w_uy_tin=0.15 (CAN_BANG).
    """
    ingredient = db.query(Ingredient).filter(Ingredient.ma_nguyen_lieu == ingredient_id).first()
    if not ingredient:
        raise ValueError("Nguyên liệu không tồn tại")

    quotations = db.query(SupplierQuotation).join(Supplier).filter(
        SupplierQuotation.ma_nguyen_lieu == ingredient_id,
        Supplier.trang_thai == True
    ).all()

    if not quotations:
        return SupplierCompareResult(
            ma_nguyen_lieu=ingredient.ma_nguyen_lieu,
            ten_nguyen_lieu=ingredient.ten_nguyen_lieu,
            nha_cung_cap_toi_uu=None,
            danh_sach_so_sanh=[]
        )

    w = dict(MCDM_WEIGHT_PROFILES["CAN_BANG"])
    if weights:
        for k in ("gia", "lead_time", "chat_luong", "uy_tin"):
            if k in weights and weights[k] is not None:
                w[k] = max(0.0, float(weights[k]))
    w_sum = sum(w.values())
    if w_sum <= 0:
        w = dict(MCDM_WEIGHT_PROFILES["CAN_BANG"])
        w_sum = 1.0
    w = {k: v / w_sum for k, v in w.items()}

    min_price = min(q.don_gia for q in quotations)
    min_lead_time = min(q.thoi_gian_giao_hang for q in quotations)

    scored_list = []
    for q in quotations:
        s = q.supplier
        # Điểm giá (Càng thấp càng tốt, chuẩn hóa tỷ lệ Giá_min / Giá_k)
        price_score = min_price / q.don_gia if q.don_gia > 0 else 0
        # Điểm Lead time (Càng nhanh càng tốt, chuẩn hóa tỷ lệ LeadTime_min / LeadTime_k)
        lead_time_score = min_lead_time / q.thoi_gian_giao_hang if q.thoi_gian_giao_hang > 0 else 0
        # Điểm chất lượng (thang 5)
        quality_score = min(max(s.diem_chat_luong / 5.0, 0.0), 1.0)
        # Điểm uy tín (chuẩn hóa thang 5 hoặc thang 100)
        reputation_base = 5.0 if s.diem_uy_tin <= 5.0 else 100.0
        reputation_score = min(max(s.diem_uy_tin / reputation_base, 0.0), 1.0)

        # Tính tổng điểm MCDM theo bộ trọng số đã chuẩn hóa
        total_score = (
            w["gia"] * price_score +
            w["lead_time"] * lead_time_score +
            w["chat_luong"] * quality_score +
            w["uy_tin"] * reputation_score
        )

        scored_list.append({
            "ma_nha_cung_cap": s.ma_nha_cung_cap,
            "ten_nha_cung_cap": s.ten_nha_cung_cap,
            "don_gia": q.don_gia,
            "thoi_gian_giao_hang": q.thoi_gian_giao_hang,
            "so_luong_dat_toi_thieu": q.so_luong_dat_toi_thieu,
            "diem_chat_luong": s.diem_chat_luong,
            "diem_uy_tin": s.diem_uy_tin,
            "diem_tong_hop_mcdm": round(total_score * 100, 2)  # Quy đổi về thang điểm 100 để trực quan
        })

    # Sắp xếp giảm dần theo điểm tổng hợp MCDM (nếu bằng điểm ưu tiên giao nhanh hơn rồi giá rẻ hơn)
    scored_list.sort(
        key=lambda x: (-x["diem_tong_hop_mcdm"], x["thoi_gian_giao_hang"], x["don_gia"])
    )

    result_items = []
    for rank, item in enumerate(scored_list, start=1):
        is_recommended = (rank == 1)
        score_obj = SupplierMCDMScore(
            ma_nha_cung_cap=item["ma_nha_cung_cap"],
            ten_nha_cung_cap=item["ten_nha_cung_cap"],
            don_gia=item["don_gia"],
            thoi_gian_giao_hang=item["thoi_gian_giao_hang"],
            so_luong_dat_toi_thieu=item["so_luong_dat_toi_thieu"],
            diem_chat_luong=item["diem_chat_luong"],
            diem_uy_tin=item["diem_uy_tin"],
            diem_tong_hop_mcdm=item["diem_tong_hop_mcdm"],
            xep_hang=rank,
            de_xuat=is_recommended
        )
        result_items.append(score_obj)

    return SupplierCompareResult(
        ma_nguyen_lieu=ingredient.ma_nguyen_lieu,
        ten_nguyen_lieu=ingredient.ten_nguyen_lieu,
        nha_cung_cap_toi_uu=result_items[0] if result_items else None,
        danh_sach_so_sanh=result_items
    )


def phan_tich_do_nhay_mcdm(db: Session) -> List[Dict[str, Any]]:
    """
    Tuần 11: Phân tích độ nhạy (Sensitivity Analysis) của thuật toán MCDM trên toàn bộ nguyên liệu
    qua 3 bộ trọng số: CAN_BANG (40/30/15/15), UU_TIEN_GIA (60/15/15/10), UU_TIEN_GIAO_NHANH (20/55/15/10).
    """
    ingredients = (
        db.query(Ingredient)
        .filter(Ingredient.trang_thai == True)
        .order_by(Ingredient.ma_nguyen_lieu.asc())
        .all()
    )
    rows: List[Dict[str, Any]] = []
    for ing in ingredients:
        ket_qua_tung_profile: Dict[str, Any] = {}
        so_ncc = 0
        for profile_name, profile_weights in MCDM_WEIGHT_PROFILES.items():
            res = evaluate_suppliers_mcdm(db, ing.ma_nguyen_lieu, weights=profile_weights)
            so_ncc = max(so_ncc, len(res.danh_sach_so_sanh))
            best = res.nha_cung_cap_toi_uu
            ket_qua_tung_profile[profile_name] = {
                "ma_nha_cung_cap": best.ma_nha_cung_cap if best else None,
                "ten_nha_cung_cap": best.ten_nha_cung_cap if best else "N/A",
                "diem_mcdm": best.diem_tong_hop_mcdm if best else 0.0,
                "don_gia": best.don_gia if best else 0.0,
                "lead_time": best.thoi_gian_giao_hang if best else 0,
            }

        winner_ids = {
            v["ma_nha_cung_cap"]
            for v in ket_qua_tung_profile.values()
            if v["ma_nha_cung_cap"] is not None
        }
        rows.append(
            {
                "ma_nguyen_lieu": ing.ma_nguyen_lieu,
                "ten_nguyen_lieu": ing.ten_nguyen_lieu,
                "so_nha_cung_cap_bao_gia": so_ncc,
                "ncc_can_bang": ket_qua_tung_profile["CAN_BANG"]["ten_nha_cung_cap"],
                "diem_can_bang": ket_qua_tung_profile["CAN_BANG"]["diem_mcdm"],
                "ncc_uu_tien_gia": ket_qua_tung_profile["UU_TIEN_GIA"]["ten_nha_cung_cap"],
                "diem_uu_tien_gia": ket_qua_tung_profile["UU_TIEN_GIA"]["diem_mcdm"],
                "ncc_uu_tien_giao_nhanh": ket_qua_tung_profile["UU_TIEN_GIAO_NHANH"]["ten_nha_cung_cap"],
                "diem_uu_tien_giao_nhanh": ket_qua_tung_profile["UU_TIEN_GIAO_NHANH"]["diem_mcdm"],
                "nhay_cam_trong_so": len(winner_ids) > 1,
            }
        )
    return rows
