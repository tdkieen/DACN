from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.orm import Session
from typing import List, Optional

from app.api.deps import require_roles
from app.core.database import get_db
from app.models.user import User
from app.schemas.du_bao_ai import (
    BaoCaoTongQuanDuBaoAIOut,
    ChiTietDuBaoNguyenLieuOut,
    DuBao7NgayNguyenLieuOut,
    KetQuaSoSanhMoHinhOut,
    LanChayMoHinhOut,
    PhanHoiSoLyUocLuongOut,
    YeuCauCapNhatSoLyUocLuong,
)
from app.services.dich_vu_du_bao_ai import (
    cap_nhat_so_ly_uoc_luong,
    chay_huan_luyen_va_du_bao_ai,
    lay_bang_so_sanh_mo_hinh,
    lay_chi_tiet_du_bao_nguyen_lieu,
    lay_du_bao_7_ngay_tat_ca,
    lay_lich_su_huan_luyen,
    lay_so_ly_uoc_luong,
    lay_tong_quan_du_bao_ai,
)

from app.schemas.do_chinh_xac import DoChinhXacDuBaoOut
from app.services.dich_vu_do_chinh_xac_du_bao import tinh_do_chinh_xac_du_bao

router = APIRouter()


@router.get(
    "/do-chinh-xac",
    response_model=DoChinhXacDuBaoOut,
    summary="Độ chính xác dự báo: so dự báo AI với số bán thực tế (MAPE) và với cách tính trung bình 7 ngày kiểu Excel",
)
def doc_do_chinh_xac_du_bao(
    so_ngay: int = Query(28, ge=7, le=90, description="Số ngày gần nhất cần đối chiếu"),
    ma_nguyen_lieu: Optional[int] = Query(None, ge=1, description="Nguyên liệu cần xem chi tiết từng ngày"),
    nguon: Optional[str] = Query(
        None, pattern="^(THUC_TE|KIEM_DINH_LUI)$",
        description="Để trống: tự chọn. THUC_TE = bản dự báo đã lưu, KIEM_DINH_LUI = kiểm định lùi",
    ),
    db: Session = Depends(get_db),
):
    return tinh_do_chinh_xac_du_bao(db, so_ngay=so_ngay, ma_nguyen_lieu=ma_nguyen_lieu, nguon=nguon)


@router.post(
    "/huan-luyen",
    response_model=BaoCaoTongQuanDuBaoAIOut,
    summary="Kích hoạt huấn luyện & so sánh 5 mô hình dự báo (Baseline vs ML) và cập nhật dự báo 7 ngày cho 15 nguyên liệu",
)
def kich_hoat_huan_luyen_mo_hinh(
    chan_troi_du_bao: int = Query(7, ge=3, le=14, description="Số ngày tương lai cần dự báo (mặc định 7 ngày)"),
    db: Session = Depends(get_db),
):
    try:
        return chay_huan_luyen_va_du_bao_ai(db, chan_troi_du_bao=chan_troi_du_bao)
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))


@router.get(
    "/tong-quan",
    response_model=BaoCaoTongQuanDuBaoAIOut,
    summary="Báo cáo tổng quan lần huấn luyện gần nhất, bảng xếp hạng mô hình và dự báo 7 ngày 15 nguyên liệu",
)
def doc_tong_quan_du_bao_ai(db: Session = Depends(get_db)):
    return lay_tong_quan_du_bao_ai(db)


@router.get(
    "/so-sanh-mo-hinh",
    response_model=List[KetQuaSoSanhMoHinhOut],
    summary="Bảng so sánh chi tiết MAE / RMSE / MAPE / R2 giữa các mô hình Baseline và ML",
)
def doc_bang_so_sanh_mo_hinh(
    ma_nguyen_lieu: Optional[int] = Query(None, description="Lọc theo mã nguyên liệu cụ thể"),
    chi_lay_tot_nhat: bool = Query(False, description="Chỉ lấy mô hình thắng cuộc của từng nguyên liệu"),
    db: Session = Depends(get_db),
):
    return lay_bang_so_sanh_mo_hinh(
        db,
        ma_nguyen_lieu=ma_nguyen_lieu,
        chi_lay_tot_nhat=chi_lay_tot_nhat,
    )


@router.get(
    "/du-bao-7-ngay",
    response_model=List[DuBao7NgayNguyenLieuOut],
    summary="Danh sách dự báo nhu cầu 7 ngày tới (kèm khoảng tin cậy 95%) cho toàn bộ 15 nguyên liệu",
)
def doc_du_bao_7_ngay_tat_ca(
    danh_muc: Optional[str] = Query(None, description="Lọc theo danh mục nguyên liệu"),
    db: Session = Depends(get_db),
):
    return lay_du_bao_7_ngay_tat_ca(db, danh_muc=danh_muc)


@router.get(
    "/nguyen-lieu/{ma_nguyen_lieu}",
    response_model=ChiTietDuBaoNguyenLieuOut,
    summary="Phân tích chuyên sâu 1 nguyên liệu: chẩn đoán chuỗi thời gian, Actual vs Predicted trên tập Test & dự báo 7 ngày",
)
def doc_chi_tiet_du_bao_nguyen_lieu(
    ma_nguyen_lieu: int,
    db: Session = Depends(get_db),
):
    try:
        return lay_chi_tiet_du_bao_nguyen_lieu(db, ma_nguyen_lieu=ma_nguyen_lieu)
    except ValueError as e:
        raise HTTPException(status_code=404, detail=str(e))


@router.get(
    "/lich-su-huan-luyen",
    response_model=List[LanChayMoHinhOut],
    summary="Lịch sử các lần huấn luyện & đánh giá mô hình dự báo (LAN_CHAY_MO_HINH)",
)
def doc_lich_su_huan_luyen(
    gioi_han: int = Query(20, ge=1, le=100),
    db: Session = Depends(get_db),
):
    return lay_lich_su_huan_luyen(db, gioi_han=gioi_han)


@router.get(
    "/so-ly-uoc-luong",
    response_model=PhanHoiSoLyUocLuongOut,
    summary="Lấy số ly ước lượng mỗi ngày theo món (dùng cho quán mới chưa đủ 42 ngày dữ liệu)",
)
def doc_so_ly_uoc_luong(db: Session = Depends(get_db)):
    return lay_so_ly_uoc_luong(db)


@router.put(
    "/so-ly-uoc-luong",
    response_model=PhanHoiSoLyUocLuongOut,
    summary="Lưu số ly ước lượng mỗi ngày theo món và tự động cập nhật dự báo nguyên liệu mới (QUAN_LY / ADMIN)",
)
def luu_so_ly_uoc_luong(
    du_lieu: YeuCauCapNhatSoLyUocLuong,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_roles("QUAN_LY", "ADMIN")),
):
    try:
        return cap_nhat_so_ly_uoc_luong(db, du_lieu)
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))
