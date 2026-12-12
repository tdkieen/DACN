import math
from sqlalchemy.orm import Session
from sqlalchemy import func, desc
from typing import List, Optional, Tuple
from datetime import date, datetime, timedelta

DISCRETE_UNITS = {"chai", "hộp", "lon", "cái", "túi", "gói", "chiếc", "ly", "thùng"}

from app.models.ingredient import Ingredient
from app.models.inventory import Batch, InventoryTransaction
from app.models.forecast import DemandForecast
from app.models.supplier import SupplierQuotation
from app.schemas.ingredient import (
    IngredientCreate, IngredientUpdate, IngredientStatusOut, IngredientDetailOut,
    IngredientThresholdSuggestionOut, BatchSimpleOut, ForecastSimpleOut
)

# Hạn sử dụng mặc định (ngày) theo danh mục nguyên liệu — đồng bộ với frontend/glossary.py
DEFAULT_SHELF_LIFE_DAYS = {
    "cà phê": 180,
    "sữa & kem": 10,
    "sữa": 10,
    "siro & xốt": 365,
    "bột & topping": 180,
    "trà": 365,
    "bao bì": 730,
    "trái cây": 5,
}
DEFAULT_DAILY_USAGE_BY_CATEGORY = {
    "cà phê": 1.5,
    "sữa & kem": 6.0,
    "sữa": 6.0,
    "siro & xốt": 0.5,
    "bột & topping": 0.8,
    "trà": 0.6,
    "bao bì": 120.0,
    "trái cây": 2.0,
}


def _shelf_life_days_for_category(category: Optional[str]) -> int:
    key = str(category or "").strip().lower()
    if key in DEFAULT_SHELF_LIFE_DAYS:
        return DEFAULT_SHELF_LIFE_DAYS[key]
    for k, v in DEFAULT_SHELF_LIFE_DAYS.items():
        if k in key or (key and key in k):
            return v
    return 30


def _default_daily_usage_for_category(category: Optional[str], don_vi_tinh: str) -> float:
    unit = (don_vi_tinh or "").strip().lower()
    if unit in ("cái", "chiếc", "ly"):
        return 120.0
    key = str(category or "").strip().lower()
    if key in DEFAULT_DAILY_USAGE_BY_CATEGORY:
        return DEFAULT_DAILY_USAGE_BY_CATEGORY[key]
    for k, v in DEFAULT_DAILY_USAGE_BY_CATEGORY.items():
        if k in key or (key and key in k):
            return v
    return 2.0


def goi_y_nguong_ton_kho(
    db: Session,
    tieu_thu_ngay: Optional[float] = None,
    thoi_gian_giao: Optional[int] = None,
    don_vi_tinh: Optional[str] = None,
    danh_muc: Optional[str] = None,
    ma_nguyen_lieu: Optional[int] = None,
) -> IngredientThresholdSuggestionOut:
    """
    [P2] Gợi ý Lượng dự phòng (Safety Stock), Tồn tối đa (Max Stock) và Mức cần đặt thêm (ROP)
    cho nguyên liệu mới hoặc đang chỉnh sửa.

    Công thức thống nhất:
    - Lượng dự phòng (Safety Stock) = max(d × 1,  0.5 × d × L)
      (đệm tối thiểu 1 ngày sử dụng và 50% nhu cầu trong thời gian giao hàng để chịu biến động cuối tuần/giao trễ).
    - Mức cần đặt thêm (ROP) = d × L + Safety Stock.
    - Tồn tối đa (Max Stock) = max(2 × Safety Stock, Safety Stock + d × min(max(7, 2 × L), max(3, floor(0.6 × HSD))))
      (không vượt quá 60% hạn sử dụng mặc định của nhóm nguyên liệu để tránh bỏ hàng quá hạn).
    """
    ing: Optional[Ingredient] = None
    if ma_nguyen_lieu is not None:
        ing = db.query(Ingredient).filter(Ingredient.ma_nguyen_lieu == ma_nguyen_lieu).first()

    unit = (don_vi_tinh or (ing.don_vi_tinh if ing else None) or "kg").strip()
    cat = (danh_muc or (ing.danh_muc if ing else None) or "").strip()
    shelf_days = _shelf_life_days_for_category(cat)

    # 1. Xác định thời gian giao hàng (lead time)
    lead_time = int(thoi_gian_giao) if (thoi_gian_giao is not None and thoi_gian_giao > 0) else 0
    if lead_time <= 0 and ing is not None:
        from app.services.supplier_service import evaluate_suppliers_mcdm
        mcdm_res = evaluate_suppliers_mcdm(db, ing.ma_nguyen_lieu)
        if mcdm_res.nha_cung_cap_toi_uu:
            lead_time = max(1, int(mcdm_res.nha_cung_cap_toi_uu.thoi_gian_giao_hang))
    if lead_time <= 0:
        lead_time = 2

    # 2. Xác định lượng tiêu thụ ước lượng mỗi ngày
    nguon = "NHAP_TAY"
    daily_usage = 0.0
    if tieu_thu_ngay is not None:
        if not math.isfinite(tieu_thu_ngay) or tieu_thu_ngay <= 0:
            raise ValueError("Lượng tiêu thụ ước lượng mỗi ngày phải lớn hơn 0")
        daily_usage = float(tieu_thu_ngay)
    elif ing is not None:
        from app.services.dich_vu_du_bao_ai import tinh_uoc_luong_tieu_hao_ngay_tu_bom
        bom_est = tinh_uoc_luong_tieu_hao_ngay_tu_bom(db).get(ing.ma_nguyen_lieu, 0.0)
        if bom_est > 0:
            daily_usage = bom_est
            nguon = "UOC_LUONG_BOM"
        else:
            today = date.today()
            fcs = (
                db.query(DemandForecast)
                .filter(DemandForecast.ma_nguyen_lieu == ing.ma_nguyen_lieu, DemandForecast.ngay_du_bao >= today)
                .order_by(DemandForecast.ngay_du_bao.asc())
                .limit(7)
                .all()
            )
            if fcs:
                daily_usage = sum(float(f.so_luong_du_bao or 0.0) for f in fcs) / len(fcs)
                nguon = "DU_BAO_AI"

    if daily_usage <= 0:
        daily_usage = _default_daily_usage_for_category(cat, unit)
        nguon = "MAC_DINH_DANH_MUC"

    # 3. Tính Lượng dự phòng, ROP và Tồn tối đa có xét giới hạn hạn sử dụng
    raw_safety = max(daily_usage * 1.0, 0.5 * daily_usage * lead_time)
    raw_rop = (daily_usage * lead_time) + raw_safety
    cycle_days = max(7, 2 * lead_time)
    hsd_cap_days = max(3, int(shelf_days * 0.6))
    cover_days = min(cycle_days, hsd_cap_days)
    raw_max = max(raw_safety * 2.0, raw_safety + daily_usage * cover_days)

    is_discrete = unit.lower() in DISCRETE_UNITS
    if is_discrete:
        safety_val = float(math.ceil(raw_safety))
        rop_val = float(math.ceil(raw_rop))
        max_val = float(max(math.ceil(raw_max), int(safety_val) + 1))
    else:
        safety_val = round(raw_safety, 2)
        rop_val = round(raw_rop, 2)
        max_val = round(max(raw_max, safety_val * 2.0), 2)

    cong_thuc = (
        "Lượng dự phòng = max(d × 1, 0,5 × d × L); "
        "Mức cần đặt thêm = d × L + Lượng dự phòng; "
        f"Tồn tối đa = Lượng dự phòng + d × {cover_days} ngày (giới hạn ≤ 60% HSD {shelf_days} ngày)"
    )
    giai_thich = (
        f"Với mức dùng khoảng {round(daily_usage, 2)} {unit}/ngày và thời gian giao {lead_time} ngày "
        f"(HSD mặc định {shelf_days} ngày): nên giữ dự phòng {safety_val} {unit}, "
        f"đặt thêm khi tồn xuống {rop_val} {unit}, và giữ tối đa {max_val} {unit}."
    )

    return IngredientThresholdSuggestionOut(
        muc_ton_an_toan=safety_val,
        muc_ton_toi_da=max_val,
        diem_dat_hang_lai_rop=rop_val,
        tieu_thu_ngay_su_dung=round(daily_usage, 3),
        thoi_gian_giao_su_dung=lead_time,
        han_su_dung_mac_dinh_ngay=shelf_days,
        don_vi_tinh=unit,
        nguon_du_lieu=nguon,
        cong_thuc=cong_thuc,
        giai_thich=giai_thich,
    )
from app.schemas.inventory import (
    BatchCreate, BatchOut, InventoryTransactionCreate, InventoryTransactionOut
)


def get_incoming_stock_map(db: Session) -> dict[int, float]:
    """Tổng số lượng hàng đang trên đường về theo từng nguyên liệu (từ các đơn mua hàng DA_GUI_NCC / DANG_GIAO)."""
    from app.models.proposal import ProposalDetail, PurchaseOrder

    active_orders = (
        db.query(PurchaseOrder)
        .filter(PurchaseOrder.trang_thai.in_(["DA_GUI_NCC", "DANG_GIAO"]))
        .all()
    )
    incoming: dict[int, float] = {}
    for o in active_orders:
        if o.ma_phieu_de_xuat is None:
            continue
        lines = (
            db.query(ProposalDetail)
            .filter(
                ProposalDetail.ma_phieu_de_xuat == o.ma_phieu_de_xuat,
                ProposalDetail.ma_nha_cung_cap == o.ma_nha_cung_cap,
                ProposalDetail.so_luong_de_xuat > 0,
            )
            .all()
        )
        for d in lines:
            incoming[d.ma_nguyen_lieu] = round(
                incoming.get(d.ma_nguyen_lieu, 0.0) + float(d.so_luong_de_xuat or 0.0), 3
            )
    return incoming


def compute_ingredient_metrics(
    db: Session,
    ingredient: Ingredient,
    incoming_qty: float = 0.0,
) -> Tuple[str, float, float, float, Optional[str]]:
    """
    Tính toán ROP và đánh giá tình trạng kho (có xét hàng đang trên đường về):
    - ROP = (Nhu cầu dự báo TB ngày * Lead Time NCC) + Mức tồn an toàn
    - Vị thế tồn kho = Tồn hiện tại + Hàng đang về
    - Cảnh báo ĐỎ (NGUY_CO_THIEU): Vị thế tồn kho <= ROP
    - Cảnh báo VÀNG (TON_DU): Tồn hiện tại > Max Stock hoặc Tồn / Nhu cầu 7 ngày > 3
    - AN TOÀN (AN_TOAN): Nằm trong khoảng an toàn
    """
    today = date.today()
    forecasts = db.query(DemandForecast).filter(
        DemandForecast.ma_nguyen_lieu == ingredient.ma_nguyen_lieu,
        DemandForecast.ngay_du_bao >= today
    ).order_by(DemandForecast.ngay_du_bao.asc()).limit(7).all()

    if forecasts:
        nhu_cau_tb_ngay = sum(float(f.so_luong_du_bao or 0.0) for f in forecasts) / len(forecasts)
        tong_du_bao_7ngay = nhu_cau_tb_ngay * 7.0
    else:
        latest_forecasts = (
            db.query(DemandForecast)
            .filter(DemandForecast.ma_nguyen_lieu == ingredient.ma_nguyen_lieu)
            .order_by(DemandForecast.ngay_du_bao.desc())
            .limit(7)
            .all()
        )
        if latest_forecasts:
            nhu_cau_tb_ngay = sum(float(f.so_luong_du_bao or 0.0) for f in latest_forecasts) / len(latest_forecasts)
            tong_du_bao_7ngay = nhu_cau_tb_ngay * 7.0
        else:
            # Nguyên liệu mới chưa có lịch sử dự báo: ưu tiên số ly ước lượng quy đổi BOM, không bịa số tiêu thụ ảo
            from app.services.dich_vu_du_bao_ai import tinh_uoc_luong_tieu_hao_ngay_tu_bom
            bom_est = tinh_uoc_luong_tieu_hao_ngay_tu_bom(db).get(ingredient.ma_nguyen_lieu, 0.0)
            nhu_cau_tb_ngay = float(bom_est) if bom_est > 0 else 0.0
            tong_du_bao_7ngay = nhu_cau_tb_ngay * 7.0

    # Chọn báo giá từ Nhà cung cấp tối ưu theo MCDM (hoặc báo giá đầu tiên nếu chưa có)
    from app.services.supplier_service import evaluate_suppliers_mcdm
    mcdm_res = evaluate_suppliers_mcdm(db, ingredient.ma_nguyen_lieu)
    best_sup = mcdm_res.nha_cung_cap_toi_uu
    lead_time = int(best_sup.thoi_gian_giao_hang) if best_sup else 2
    moq = float(best_sup.so_luong_dat_toi_thieu) if best_sup else 1.0

    rop = round((nhu_cau_tb_ngay * lead_time) + ingredient.muc_ton_an_toan, 2)
    incoming = round(max(0.0, float(incoming_qty or 0.0)), 3)
    effective_stock = round(float(ingredient.ton_kho_hien_tai or 0.0) + incoming, 3)

    can_bo_sung = 0.0
    thong_bao = None

    if effective_stock <= rop:
        tinh_trang = "NGUY_CO_THIEU"
        theo_du_bao_7n = tong_du_bao_7ngay + ingredient.muc_ton_an_toan - effective_stock
        theo_rop = rop * 1.5 - effective_stock
        raw_replenish = max(theo_du_bao_7n, theo_rop, moq, 1.0)
        unit_norm = (ingredient.don_vi_tinh or "").strip().lower()
        if unit_norm in DISCRETE_UNITS:
            can_bo_sung = float(math.ceil(raw_replenish))
        else:
            can_bo_sung = round(raw_replenish, 2)
        extra = f" (đã trừ {incoming:g} {ingredient.don_vi_tinh} đang giao)" if incoming > 0 else ""
        thong_bao = f"Tồn kho ({ingredient.ton_kho_hien_tai} {ingredient.don_vi_tinh}) ≤ Điểm ROP ({rop} {ingredient.don_vi_tinh}){extra}. Cần đặt thêm!"
    elif (ingredient.muc_ton_toi_da > 0 and ingredient.ton_kho_hien_tai > ingredient.muc_ton_toi_da) or (tong_du_bao_7ngay > 0 and (ingredient.ton_kho_hien_tai / tong_du_bao_7ngay) > 3.0):
        tinh_trang = "TON_DU"
        thong_bao = f"Tồn kho ({ingredient.ton_kho_hien_tai} {ingredient.don_vi_tinh}) vượt mức trần hoặc vượt 3 lần nhu cầu tuần. Nguy cơ đọng vốn/hết hạn!"
    else:
        tinh_trang = "AN_TOAN"
        if ingredient.ton_kho_hien_tai <= rop and incoming > 0:
            thong_bao = f"Tồn tại kho ({ingredient.ton_kho_hien_tai} {ingredient.don_vi_tinh}) ≤ ROP nhưng đã có {incoming:g} {ingredient.don_vi_tinh} đang trên đường giao."

    return tinh_trang, round(tong_du_bao_7ngay, 2), rop, can_bo_sung, thong_bao


def get_ingredients(
    db: Session,
    search: Optional[str] = None,
    danh_muc: Optional[str] = None,
    tinh_trang: Optional[str] = None,
    bao_gom_ngung_dung: bool = False,
) -> List[IngredientStatusOut]:
    query = db.query(Ingredient)
    if not bao_gom_ngung_dung:
        query = query.filter(Ingredient.trang_thai == True)

    if search:
        query = query.filter(Ingredient.ten_nguyen_lieu.ilike(f"%{search}%"))
    if danh_muc:
        query = query.filter(Ingredient.danh_muc == danh_muc)

    ingredients = query.order_by(Ingredient.ma_nguyen_lieu.asc()).all()
    incoming_map = get_incoming_stock_map(db)
    results = []

    for ing in ingredients:
        inc = incoming_map.get(ing.ma_nguyen_lieu, 0.0)
        status, demand_7d, rop, replenish, alert = compute_ingredient_metrics(db, ing, incoming_qty=inc)
        if tinh_trang and status != tinh_trang:
            continue

        item = IngredientStatusOut(
            ma_nguyen_lieu=ing.ma_nguyen_lieu,
            ten_nguyen_lieu=ing.ten_nguyen_lieu,
            danh_muc=ing.danh_muc,
            don_vi_tinh=ing.don_vi_tinh,
            muc_ton_an_toan=ing.muc_ton_an_toan,
            muc_ton_toi_da=ing.muc_ton_toi_da,
            ton_kho_hien_tai=ing.ton_kho_hien_tai,
            trang_thai=ing.trang_thai,
            ngay_tao=ing.ngay_tao,
            ngay_cap_nhat=ing.ngay_cap_nhat,
            tinh_trang=status,
            nhu_cau_du_bao_7ngay=demand_7d,
            diem_dat_hang_lai_rop=rop,
            so_luong_can_bo_sung=replenish,
            hang_dang_ve=inc,
            thong_bao_canh_bao=alert
        )
        results.append(item)

    return results


def get_ingredient_detail(db: Session, ingredient_id: int) -> Optional[IngredientDetailOut]:
    ing = db.query(Ingredient).filter(Ingredient.ma_nguyen_lieu == ingredient_id).first()
    if not ing:
        return None

    inc = get_incoming_stock_map(db).get(ing.ma_nguyen_lieu, 0.0)
    status, demand_7d, rop, replenish, alert = compute_ingredient_metrics(db, ing, incoming_qty=inc)

    batches = db.query(Batch).filter(
        Batch.ma_nguyen_lieu == ingredient_id,
        Batch.so_luong_con_lai > 0
    ).order_by(Batch.han_su_dung.asc().nullslast()).all()

    today = date.today()
    forecasts = db.query(DemandForecast).filter(
        DemandForecast.ma_nguyen_lieu == ingredient_id,
        DemandForecast.ngay_du_bao >= today
    ).order_by(DemandForecast.ngay_du_bao.asc()).limit(7).all()

    return IngredientDetailOut(
        ma_nguyen_lieu=ing.ma_nguyen_lieu,
        ten_nguyen_lieu=ing.ten_nguyen_lieu,
        danh_muc=ing.danh_muc,
        don_vi_tinh=ing.don_vi_tinh,
        muc_ton_an_toan=ing.muc_ton_an_toan,
        muc_ton_toi_da=ing.muc_ton_toi_da,
        ton_kho_hien_tai=ing.ton_kho_hien_tai,
        trang_thai=ing.trang_thai,
        ngay_tao=ing.ngay_tao,
        ngay_cap_nhat=ing.ngay_cap_nhat,
        tinh_trang=status,
        nhu_cau_du_bao_7ngay=demand_7d,
        diem_dat_hang_lai_rop=rop,
        so_luong_can_bo_sung=replenish,
        hang_dang_ve=inc,
        thong_bao_canh_bao=alert,
        batches=[BatchSimpleOut.model_validate(b) for b in batches],
        forecasts=[ForecastSimpleOut.model_validate(f) for f in forecasts]
    )


def create_ingredient(db: Session, data: IngredientCreate) -> Ingredient:
    ten = (data.ten_nguyen_lieu or "").strip()
    don_vi = (data.don_vi_tinh or "").strip()
    if not ten:
        raise ValueError("Tên nguyên liệu không được để trống")
    if not don_vi:
        raise ValueError("Đơn vị tính không được để trống")
    for field_name, val in (
        ("Mức tồn an toàn", data.muc_ton_an_toan),
        ("Mức tồn tối đa", data.muc_ton_toi_da),
        ("Tồn kho hiện tại", data.ton_kho_hien_tai),
    ):
        if not math.isfinite(val) or val < 0:
            raise ValueError(f"{field_name} phải là số không âm")
    if data.muc_ton_toi_da > 0 and data.muc_ton_toi_da < data.muc_ton_an_toan:
        raise ValueError("Tồn tối đa phải lớn hơn hoặc bằng lượng dự phòng (tồn an toàn)")
    if not math.isfinite(data.don_gia_nhap_ban_dau) or data.don_gia_nhap_ban_dau < 0:
        raise ValueError("Đơn giá nhập ban đầu không được âm")

    payload = data.model_dump(exclude={"han_su_dung_ban_dau", "don_gia_nhap_ban_dau"})
    payload["ten_nguyen_lieu"] = ten
    payload["don_vi_tinh"] = don_vi
    payload["danh_muc"] = (data.danh_muc or "").strip() or None
    payload["ton_kho_hien_tai"] = round(float(data.ton_kho_hien_tai), 3)
    ing = Ingredient(**payload)
    db.add(ing)
    db.flush()

    # Nếu nguyên liệu mới có tồn kho ban đầu > 0: tạo ngay lô đầu kỳ (theo dõi HSD/FEFO) và ghi giao dịch NHAP
    if ing.ton_kho_hien_tai > 0:
        exp_date = data.han_su_dung_ban_dau or (
            date.today() + timedelta(days=_shelf_life_days_for_category(ing.danh_muc))
        )
        lot_code = f"TON-DAU-{ing.ma_nguyen_lieu:02d}"
        db.add(
            Batch(
                ma_nguyen_lieu=ing.ma_nguyen_lieu,
                ma_lo_nha_cung_cap=lot_code,
                so_luong_nhap=ing.ton_kho_hien_tai,
                so_luong_con_lai=ing.ton_kho_hien_tai,
                han_su_dung=exp_date,
                don_gia_nhap=round(float(data.don_gia_nhap_ban_dau or 0.0), 2),
            )
        )
        db.add(
            InventoryTransaction(
                ma_nguyen_lieu=ing.ma_nguyen_lieu,
                loai_giao_dich="NHAP",
                so_luong=ing.ton_kho_hien_tai,
                ma_tham_chieu=lot_code,
                ghi_chu="Tồn kho khởi tạo ban đầu khi thêm nguyên liệu",
            )
        )

    db.commit()
    db.refresh(ing)
    return ing


def update_ingredient(db: Session, ingredient_id: int, data: IngredientUpdate) -> Optional[Ingredient]:
    ing = db.query(Ingredient).filter(Ingredient.ma_nguyen_lieu == ingredient_id).first()
    if not ing:
        return None
    updates = data.model_dump(exclude_unset=True)
    if "ten_nguyen_lieu" in updates and updates["ten_nguyen_lieu"] is not None:
        ten = str(updates["ten_nguyen_lieu"]).strip()
        if not ten:
            raise ValueError("Tên nguyên liệu không được để trống")
        updates["ten_nguyen_lieu"] = ten
    if "don_vi_tinh" in updates and updates["don_vi_tinh"] is not None:
        don_vi = str(updates["don_vi_tinh"]).strip()
        if not don_vi:
            raise ValueError("Đơn vị tính không được để trống")
        updates["don_vi_tinh"] = don_vi
    for key, label in (
        ("muc_ton_an_toan", "Mức tồn an toàn"),
        ("muc_ton_toi_da", "Mức tồn tối đa"),
        ("ton_kho_hien_tai", "Tồn kho hiện tại"),
    ):
        if key in updates and updates[key] is not None:
            val = float(updates[key])
            if not math.isfinite(val) or val < 0:
                raise ValueError(f"{label} phải là số không âm")

    final_safety = float(updates.get("muc_ton_an_toan", ing.muc_ton_an_toan))
    final_max = float(updates.get("muc_ton_toi_da", ing.muc_ton_toi_da))
    if final_max > 0 and final_max < final_safety:
        raise ValueError("Tồn tối đa phải lớn hơn hoặc bằng lượng dự phòng (tồn an toàn)")

    old_stock = round(float(ing.ton_kho_hien_tai or 0.0), 3)
    for k, v in updates.items():
        setattr(ing, k, v)
    new_stock = round(float(ing.ton_kho_hien_tai or 0.0), 3)
    if "ton_kho_hien_tai" in updates and abs(new_stock - old_stock) > 1e-6:
        sync_batches_to_stock(db, ing, new_stock, ref_prefix="DIEU-CHINH")

    db.commit()
    db.refresh(ing)
    return ing


def set_ingredient_status(db: Session, ingredient_id: int, trang_thai: bool) -> Optional[Ingredient]:
    ing = db.query(Ingredient).filter(Ingredient.ma_nguyen_lieu == ingredient_id).first()
    if not ing:
        return None
    ing.trang_thai = bool(trang_thai)
    db.commit()
    db.refresh(ing)
    return ing


def count_active_recipes_using_ingredient(db: Session, ingredient_id: int) -> int:
    from app.models.recipe import MenuItem, RecipeBOM

    return (
        db.query(RecipeBOM.ma_mon)
        .join(MenuItem, MenuItem.ma_mon == RecipeBOM.ma_mon)
        .filter(RecipeBOM.ma_nguyen_lieu == ingredient_id, MenuItem.trang_thai == True)
        .distinct()
        .count()
    )


def delete_ingredient(db: Session, ingredient_id: int) -> bool:
    return set_ingredient_status(db, ingredient_id, False) is not None


# --- BATCHES (FEFO) & TRANSACTIONS ---

def sync_batches_to_stock(
    db: Session,
    ingredient: Ingredient,
    target_qty: float,
    ref_prefix: str = "KIEM-KE",
) -> None:
    """Đồng bộ tổng `so_luong_con_lai` của các lô hàng khớp với tồn kho thực tế sau kiểm kê/điều chỉnh."""
    target = round(max(0.0, float(target_qty)), 3)
    active_batches = (
        db.query(Batch)
        .filter(Batch.ma_nguyen_lieu == ingredient.ma_nguyen_lieu, Batch.so_luong_con_lai > 0)
        .order_by(Batch.han_su_dung.asc().nullslast(), Batch.ngay_nhap_kho.asc())
        .all()
    )
    batch_total = round(sum(float(b.so_luong_con_lai or 0.0) for b in active_batches), 3)
    diff = round(target - batch_total, 3)

    if abs(diff) <= 1e-6:
        return
    if diff < 0:
        deduct_batches_fefo(db, ingredient.ma_nguyen_lieu, abs(diff))
    else:
        if active_batches:
            newest = active_batches[-1]
            newest.so_luong_con_lai = round(float(newest.so_luong_con_lai or 0.0) + diff, 3)
            if newest.so_luong_con_lai > float(newest.so_luong_nhap or 0.0):
                newest.so_luong_nhap = newest.so_luong_con_lai
        else:
            exp_date = date.today() + timedelta(days=_shelf_life_days_for_category(ingredient.danh_muc))
            db.add(
                Batch(
                    ma_nguyen_lieu=ingredient.ma_nguyen_lieu,
                    ma_lo_nha_cung_cap=f"{ref_prefix}-{datetime.now():%Y%m%d%H%M}",
                    so_luong_nhap=diff,
                    so_luong_con_lai=diff,
                    han_su_dung=exp_date,
                    don_gia_nhap=0.0,
                )
            )

def deduct_batches_fefo(db: Session, ingredient_id: int, qty_to_deduct: float) -> None:
    """
    Trừ tồn kho trên các lô hàng theo nguyên tắc FEFO (First-Expired, First-Out):
    Lô hàng nào có hạn sử dụng gần nhất sẽ được ưu tiên xuất dùng trước.
    """
    if qty_to_deduct <= 0:
        return

    active_batches = db.query(Batch).filter(
        Batch.ma_nguyen_lieu == ingredient_id,
        Batch.so_luong_con_lai > 0
    ).order_by(Batch.han_su_dung.asc().nullslast(), Batch.ngay_nhap_kho.asc()).all()

    remaining = qty_to_deduct
    for b in active_batches:
        if remaining <= 0:
            break
        deduct = min(b.so_luong_con_lai, remaining)
        b.so_luong_con_lai = round(max(0.0, b.so_luong_con_lai - deduct), 3)
        remaining = round(remaining - deduct, 3)


def get_batches(
    db: Session,
    ingredient_id: Optional[int] = None,
    canh_bao_het_han_chi_dinh: bool = False,
    chi_con_ton: bool = False,
) -> List[BatchOut]:
    query = db.query(Batch).join(Ingredient).filter(Ingredient.trang_thai == True)
    if ingredient_id:
        query = query.filter(Batch.ma_nguyen_lieu == ingredient_id)
    if chi_con_ton:
        query = query.filter(Batch.so_luong_con_lai > 0)

    batches = query.order_by(Batch.han_su_dung.asc().nullslast()).all()
    today = date.today()
    results = []

    for b in batches:
        so_ngay_con = None
        is_warning = False
        if b.han_su_dung:
            delta = (b.han_su_dung - today).days
            so_ngay_con = delta
            if delta <= 7 and b.so_luong_con_lai > 0:
                is_warning = True

        if canh_bao_het_han_chi_dinh and not is_warning:
            continue

        item = BatchOut(
            ma_lo_hang=b.ma_lo_hang,
            ma_nguyen_lieu=b.ma_nguyen_lieu,
            ma_lo_nha_cung_cap=b.ma_lo_nha_cung_cap,
            so_luong_nhap=b.so_luong_nhap,
            so_luong_con_lai=b.so_luong_con_lai,
            ngay_nhap_kho=b.ngay_nhap_kho,
            han_su_dung=b.han_su_dung,
            don_gia_nhap=b.don_gia_nhap,
            ten_nguyen_lieu=b.ingredient.ten_nguyen_lieu if b.ingredient else None,
            don_vi_tinh=b.ingredient.don_vi_tinh if b.ingredient else None,
            so_ngay_con_han=so_ngay_con,
            canh_bao_het_han=is_warning
        )
        results.append(item)

    return results


def create_batch(db: Session, data: BatchCreate) -> BatchOut:
    """Nhập lô hàng mới vào kho, tự động cộng tồn kho nguyên liệu và ghi giao dịch NHAP."""
    if not math.isfinite(data.so_luong_nhap) or data.so_luong_nhap <= 0:
        raise ValueError("Số lượng nhập lô phải lớn hơn 0")
    if not math.isfinite(data.don_gia_nhap) or data.don_gia_nhap < 0:
        raise ValueError("Đơn giá nhập không được âm")

    ing = db.query(Ingredient).filter(Ingredient.ma_nguyen_lieu == data.ma_nguyen_lieu).first()
    if not ing:
        raise ValueError("Nguyên liệu không tồn tại")

    qty_remaining = data.so_luong_con_lai if data.so_luong_con_lai > 0 else data.so_luong_nhap
    batch = Batch(
        ma_nguyen_lieu=data.ma_nguyen_lieu,
        ma_lo_nha_cung_cap=data.ma_lo_nha_cung_cap,
        so_luong_nhap=round(float(data.so_luong_nhap), 3),
        so_luong_con_lai=round(float(qty_remaining), 3),
        han_su_dung=data.han_su_dung,
        don_gia_nhap=round(float(data.don_gia_nhap), 2),
    )
    db.add(batch)

    ing.ton_kho_hien_tai = round(ing.ton_kho_hien_tai + batch.so_luong_con_lai, 3)
    tx = InventoryTransaction(
        ma_nguyen_lieu=data.ma_nguyen_lieu,
        loai_giao_dich="NHAP",
        so_luong=batch.so_luong_con_lai,
        ma_tham_chieu=data.ma_lo_nha_cung_cap or "PNK-BATCH",
        ghi_chu=f"Nhập lô hàng mới ({data.ma_lo_nha_cung_cap or 'N/A'})",
    )
    db.add(tx)
    db.commit()
    db.refresh(batch)

    today = date.today()
    so_ngay_con = (batch.han_su_dung - today).days if batch.han_su_dung else None
    is_warning = bool(so_ngay_con is not None and so_ngay_con <= 7 and batch.so_luong_con_lai > 0)

    return BatchOut(
        ma_lo_hang=batch.ma_lo_hang,
        ma_nguyen_lieu=batch.ma_nguyen_lieu,
        ma_lo_nha_cung_cap=batch.ma_lo_nha_cung_cap,
        so_luong_nhap=batch.so_luong_nhap,
        so_luong_con_lai=batch.so_luong_con_lai,
        ngay_nhap_kho=batch.ngay_nhap_kho,
        han_su_dung=batch.han_su_dung,
        don_gia_nhap=batch.don_gia_nhap,
        ten_nguyen_lieu=ing.ten_nguyen_lieu,
        don_vi_tinh=ing.don_vi_tinh,
        so_ngay_con_han=so_ngay_con,
        canh_bao_het_han=is_warning,
    )


def get_inventory_transactions(
    db: Session,
    ingredient_id: Optional[int] = None,
    loai_giao_dich: Optional[str] = None,
    limit: int = 50
) -> List[InventoryTransactionOut]:
    query = db.query(InventoryTransaction).join(Ingredient)
    if ingredient_id:
        query = query.filter(InventoryTransaction.ma_nguyen_lieu == ingredient_id)
    if loai_giao_dich:
        query = query.filter(InventoryTransaction.loai_giao_dich == loai_giao_dich)

    txs = query.order_by(desc(InventoryTransaction.ngay_giao_dich)).limit(limit).all()
    results = []
    for t in txs:
        results.append(
            InventoryTransactionOut(
                ma_giao_dich=t.ma_giao_dich,
                ma_nguyen_lieu=t.ma_nguyen_lieu,
                loai_giao_dich=t.loai_giao_dich,
                so_luong=t.so_luong,
                ngay_giao_dich=t.ngay_giao_dich,
                ma_tham_chieu=t.ma_tham_chieu,
                ghi_chu=t.ghi_chu,
                ten_nguyen_lieu=t.ingredient.ten_nguyen_lieu if t.ingredient else None,
                don_vi_tinh=t.ingredient.don_vi_tinh if t.ingredient else None
            )
        )
    return results


VALID_TX_TYPES = {"NHAP", "XUAT_BAN", "HAO_HUT", "KIEM_KE"}


def record_transaction(db: Session, data: InventoryTransactionCreate) -> InventoryTransactionOut:
    tx_type = (data.loai_giao_dich or "").strip().upper()
    if tx_type not in VALID_TX_TYPES:
        raise ValueError(f"Loại giao dịch không hợp lệ. Phải thuộc: {', '.join(sorted(VALID_TX_TYPES))}")
    if not math.isfinite(data.so_luong) or data.so_luong < 0:
        raise ValueError("Số lượng giao dịch không được âm")
    if tx_type != "KIEM_KE" and data.so_luong <= 0:
        raise ValueError(f"Số lượng cho giao dịch {tx_type} phải lớn hơn 0")

    ing = db.query(Ingredient).filter(Ingredient.ma_nguyen_lieu == data.ma_nguyen_lieu).first()
    if not ing:
        raise ValueError("Nguyên liệu không tồn tại")

    tx_note = data.ghi_chu
    if tx_type == "NHAP":
        ing.ton_kho_hien_tai = round(ing.ton_kho_hien_tai + data.so_luong, 3)
        exp_date = date.today() + timedelta(days=_shelf_life_days_for_category(ing.danh_muc))
        db.add(
            Batch(
                ma_nguyen_lieu=data.ma_nguyen_lieu,
                ma_lo_nha_cung_cap=data.ma_tham_chieu or f"PNK-{datetime.now():%Y%m%d%H%M%S}",
                so_luong_nhap=round(float(data.so_luong), 3),
                so_luong_con_lai=round(float(data.so_luong), 3),
                han_su_dung=exp_date,
                don_gia_nhap=0.0,
            )
        )
    elif tx_type in ["XUAT_BAN", "HAO_HUT"]:
        ing.ton_kho_hien_tai = round(max(0.0, ing.ton_kho_hien_tai - data.so_luong), 3)
        deduct_batches_fefo(db, data.ma_nguyen_lieu, data.so_luong)
    elif tx_type == "KIEM_KE":
        old_stock = round(float(ing.ton_kho_hien_tai or 0.0), 3)
        new_stock = round(float(data.so_luong), 3)
        ing.ton_kho_hien_tai = new_stock
        sync_batches_to_stock(db, ing, new_stock, ref_prefix="KIEM-KE")
        delta_note = f"Điều chỉnh tồn từ {old_stock:g} → {new_stock:g} {ing.don_vi_tinh}"
        tx_note = f"{data.ghi_chu.strip()} ({delta_note})"[:255] if (data.ghi_chu and data.ghi_chu.strip()) else delta_note

    tx_payload = data.model_dump()
    tx_payload["loai_giao_dich"] = tx_type
    tx_payload["ghi_chu"] = tx_note
    tx = InventoryTransaction(**tx_payload)
    db.add(tx)
    db.commit()
    db.refresh(tx)

    return InventoryTransactionOut(
        ma_giao_dich=tx.ma_giao_dich,
        ma_nguyen_lieu=tx.ma_nguyen_lieu,
        loai_giao_dich=tx.loai_giao_dich,
        so_luong=tx.so_luong,
        ngay_giao_dich=tx.ngay_giao_dich,
        ma_tham_chieu=tx.ma_tham_chieu,
        ghi_chu=tx.ghi_chu,
        ten_nguyen_lieu=ing.ten_nguyen_lieu,
        don_vi_tinh=ing.don_vi_tinh
    )
