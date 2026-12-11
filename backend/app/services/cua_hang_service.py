from datetime import datetime
from sqlalchemy.orm import Session

from app.models.ingredient import Ingredient
from app.models.recipe import MenuItem, RecipeBOM
from app.models.store import ThongTinCuaHang
from app.models.supplier import Supplier, SupplierQuotation
from app.schemas.cua_hang import CuaHangOut, CuaHangUpdate, TrangThaiThietLapOut


def _serialize_cua_hang(store: ThongTinCuaHang) -> CuaHangOut:
    ten = (store.ten_cua_hang or "Cà phê").strip()
    return CuaHangOut(
        ma_cua_hang=store.ma_cua_hang,
        ten_cua_hang=ten,
        ten_quan=ten,
        chi_nhanh=store.chi_nhanh or "",
        dia_chi=store.dia_chi or "",
        so_dien_thoai=store.so_dien_thoai or "",
        gio_mo_cua=store.gio_mo_cua or "",
        da_cau_hinh=bool(store.da_cau_hinh),
        ngay_cap_nhat=store.ngay_cap_nhat,
    )


def lay_thong_tin_cua_hang(db: Session) -> CuaHangOut:
    store = db.query(ThongTinCuaHang).order_by(ThongTinCuaHang.ma_cua_hang.asc()).first()
    if not store:
        return CuaHangOut(
            ma_cua_hang=1,
            ten_cua_hang="Cà phê",
            ten_quan="Cà phê",
            chi_nhanh="Chi nhánh 01",
            dia_chi="",
            so_dien_thoai="",
            gio_mo_cua="",
            da_cau_hinh=False,
            ngay_cap_nhat=None,
        )
    return _serialize_cua_hang(store)


def cap_nhat_thong_tin_cua_hang(db: Session, du_lieu: CuaHangUpdate) -> CuaHangOut:
    raw_name = du_lieu.ten_cua_hang if du_lieu.ten_cua_hang is not None else du_lieu.ten_quan
    ten_moi = (raw_name or "").strip()
    if not ten_moi:
        raise ValueError("Tên quán không được để trống")

    store = db.query(ThongTinCuaHang).order_by(ThongTinCuaHang.ma_cua_hang.asc()).first()
    if not store:
        store = ThongTinCuaHang(
            ten_cua_hang=ten_moi,
            chi_nhanh=(du_lieu.chi_nhanh or "").strip(),
            dia_chi=(du_lieu.dia_chi or "").strip(),
            so_dien_thoai=(du_lieu.so_dien_thoai or "").strip(),
            gio_mo_cua=(du_lieu.gio_mo_cua or "").strip(),
            da_cau_hinh=True,
            ngay_cap_nhat=datetime.now(),
        )
        db.add(store)
    else:
        store.ten_cua_hang = ten_moi
        if du_lieu.chi_nhanh is not None:
            store.chi_nhanh = du_lieu.chi_nhanh.strip()
        if du_lieu.dia_chi is not None:
            store.dia_chi = du_lieu.dia_chi.strip()
        if du_lieu.so_dien_thoai is not None:
            store.so_dien_thoai = du_lieu.so_dien_thoai.strip()
        if du_lieu.gio_mo_cua is not None:
            store.gio_mo_cua = du_lieu.gio_mo_cua.strip()
        store.da_cau_hinh = True
        store.ngay_cap_nhat = datetime.now()

    db.commit()
    db.refresh(store)
    return _serialize_cua_hang(store)


def lay_trang_thai_thiet_lap(db: Session) -> TrangThaiThietLapOut:
    store = db.query(ThongTinCuaHang).order_by(ThongTinCuaHang.ma_cua_hang.asc()).first()
    co_thong_tin_quan = bool(store and store.da_cau_hinh and (store.ten_cua_hang or "").strip())

    so_nguyen_lieu = db.query(Ingredient).filter(Ingredient.trang_thai == True).count()
    co_nguyen_lieu = so_nguyen_lieu > 0

    so_mon_co_bom = (
        db.query(MenuItem.ma_mon)
        .join(RecipeBOM, RecipeBOM.ma_mon == MenuItem.ma_mon)
        .filter(MenuItem.trang_thai == True)
        .distinct()
        .count()
    )
    co_thuc_don = so_mon_co_bom > 0

    so_ncc_co_bao_gia = (
        db.query(Supplier.ma_nha_cung_cap)
        .join(SupplierQuotation, SupplierQuotation.ma_nha_cung_cap == Supplier.ma_nha_cung_cap)
        .filter(Supplier.trang_thai == True)
        .distinct()
        .count()
    )
    co_nha_cung_cap_bao_gia = so_ncc_co_bao_gia > 0

    so_buoc = sum(
        int(flag)
        for flag in (co_thong_tin_quan, co_nguyen_lieu, co_thuc_don, co_nha_cung_cap_bao_gia)
    )

    return TrangThaiThietLapOut(
        co_thong_tin_quan=co_thong_tin_quan,
        co_nguyen_lieu=co_nguyen_lieu,
        co_thuc_don=co_thuc_don,
        co_nha_cung_cap_bao_gia=co_nha_cung_cap_bao_gia,
        so_buoc_hoan_thanh=so_buoc,
        tong_so_buoc=4,
        hoan_tat=(so_buoc == 4),
        chi_tiet={
            "so_nguyen_lieu_dang_dung": so_nguyen_lieu,
            "so_mon_co_cong_thuc_bom": so_mon_co_bom,
            "so_nha_cung_cap_co_bao_gia": so_ncc_co_bao_gia,
        },
    )
