"""
Kiểm thử Cải thiện số 4 (độ chính xác dự báo so với thực tế) và số 7 (nhập / xuất Excel).
"""

from __future__ import annotations

import io
from datetime import date, timedelta

from openpyxl import Workbook, load_workbook

from app.models.forecast import LichSuDuBao
from app.models.ingredient import Ingredient
from app.models.recipe import LichSuBanHang, TieuHaoNguyenLieuNgay

XLSX = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"


def _xlsx(rows: list[list]) -> bytes:
    wb = Workbook()
    ws = wb.active
    for r in rows:
        ws.append(r)
    buf = io.BytesIO()
    wb.save(buf)
    return buf.getvalue()


def _upload(client, headers, loai, content: bytes, xem_truoc=True, filename="du_lieu.xlsx"):
    return client.post(
        f"/api/v1/excel/nhap/{loai}",
        params={"xem_truoc": str(xem_truoc).lower()},
        files={"file": (filename, content, XLSX)},
        headers=headers,
    )


# ==============================================================================
# CẢI THIỆN SỐ 4: ĐỘ CHÍNH XÁC DỰ BÁO
# ==============================================================================

def test_huan_luyen_luu_lich_su_du_bao(test_db_session_factory):
    db = test_db_session_factory()
    try:
        rows = db.query(LichSuDuBao).all()
        assert rows, "Huấn luyện lúc seed phải lưu vết bản dự báo vào lich_su_du_bao"
        assert all(r.ngay_du_bao > r.ngay_lap for r in rows)
    finally:
        db.close()


def test_do_chinh_xac_kiem_dinh_lui_khi_chua_du_lich_su(client):
    res = client.get("/api/v1/du-bao-ai/do-chinh-xac", params={"so_ngay": 28})
    assert res.status_code == 200
    d = res.json()
    assert d["nguon"] == "KIEM_DINH_LUI"
    assert d["so_nguyen_lieu"] == 15
    assert d["so_ngay_doi_chieu"] == 28
    assert 0 < d["mape_tb"] < 50
    assert d["do_chinh_xac_pct"] == round(100 - d["mape_tb"], 1)
    # Mô hình AI phải tốt hơn cách tự tính trung bình 7 ngày kiểu Excel
    assert d["mape_tb"] < d["mape_cach_cu_tb"]
    assert d["muc_giam_sai_so_pct"] > 0
    assert d["xep_loai"] in {"Rất tốt", "Tốt", "Chấp nhận được", "Chưa đạt"}
    assert len(d["theo_ngay"]) == 28
    assert d["chi_tiet"] and d["ma_nguyen_lieu_chi_tiet"] == d["theo_nguyen_lieu"][0]["ma_nguyen_lieu"]
    mapes = [r["mape"] for r in d["theo_nguyen_lieu"]]
    assert mapes == sorted(mapes, reverse=True)


def test_do_chinh_xac_dung_ban_du_bao_da_luu_va_tinh_dung_mape(client, test_db_session_factory):
    db = test_db_session_factory()
    try:
        den = (
            db.query(TieuHaoNguyenLieuNgay.ngay)
            .filter(TieuHaoNguyenLieuNgay.ngay < date.today())
            .order_by(TieuHaoNguyenLieuNgay.ngay.desc())
            .first()[0]
        )
        ma_nl = 1
        thuc_te = {
            r.ngay: r.so_luong_tieu_hao
            for r in db.query(TieuHaoNguyenLieuNgay).filter(
                TieuHaoNguyenLieuNgay.ma_nguyen_lieu == ma_nl,
                TieuHaoNguyenLieuNgay.ngay > den - timedelta(days=10),
                TieuHaoNguyenLieuNgay.ngay <= den,
            )
        }
        # Giả lập 10 ngày trước hệ thống đã dự báo cao hơn thực tế đúng 10%
        for d, v in thuc_te.items():
            db.add(LichSuDuBao(ma_nguyen_lieu=ma_nl, ngay_du_bao=d, ngay_lap=d - timedelta(days=1),
                               so_luong_du_bao=v * 1.1, phuong_phap="Ensemble_HW_Ridge"))
        db.commit()
    finally:
        db.close()

    res = client.get("/api/v1/du-bao-ai/do-chinh-xac", params={"so_ngay": 10, "ma_nguyen_lieu": ma_nl})
    assert res.status_code == 200
    d = res.json()
    assert d["nguon"] == "THUC_TE"
    nl = next(r for r in d["theo_nguyen_lieu"] if r["ma_nguyen_lieu"] == ma_nl)
    assert abs(nl["mape"] - 10.0) < 0.05
    assert abs(nl["do_lech_pct"] - 10.0) < 0.2
    assert "cao hơn" in nl["nhan_xet"]
    assert d["ma_nguyen_lieu_chi_tiet"] == ma_nl
    assert len(d["chi_tiet"]) == len(thuc_te)

    # Có thể ép xem kết quả kiểm định lùi
    res2 = client.get("/api/v1/du-bao-ai/do-chinh-xac", params={"so_ngay": 10, "nguon": "KIEM_DINH_LUI"})
    assert res2.json()["nguon"] == "KIEM_DINH_LUI"


def test_do_chinh_xac_khong_co_du_lieu(client, test_db_session_factory):
    db = test_db_session_factory()
    try:
        db.query(TieuHaoNguyenLieuNgay).delete()
        db.commit()
    finally:
        db.close()
    d = client.get("/api/v1/du-bao-ai/do-chinh-xac").json()
    assert d["nguon"] == "CHUA_DU_DU_LIEU"
    assert d["theo_nguyen_lieu"] == []


# ==============================================================================
# CẢI THIỆN SỐ 7: XUẤT EXCEL
# ==============================================================================

def test_xuat_excel_can_dang_nhap(client):
    assert client.get("/api/v1/excel/xuat/ton-kho").status_code == 401


def test_xuat_excel_ton_kho_va_tong_hop(client, warehouse_headers):
    res = client.get("/api/v1/excel/xuat/ton-kho", headers=warehouse_headers)
    assert res.status_code == 200
    assert res.headers["content-type"].startswith(XLSX)
    assert "ton_kho_" in res.headers["content-disposition"]
    ws = load_workbook(io.BytesIO(res.content)).active
    assert ws["A1"].value.startswith("BÁO CÁO TỒN KHO")
    assert ws["B4"].value == "Tên nguyên liệu"
    assert ws.max_row == 4 + 15

    res = client.get("/api/v1/excel/xuat/tong-hop", headers=warehouse_headers)
    assert res.status_code == 200
    wb = load_workbook(io.BytesIO(res.content))
    assert wb.sheetnames == ["Tồn kho", "Lô hàng", "Kế hoạch bổ sung", "Đơn mua hàng", "Bán hàng", "Độ chính xác dự báo"]

    assert client.get("/api/v1/excel/xuat/khong-co", headers=warehouse_headers).status_code == 400


def test_xuat_excel_ban_hang_loc_theo_ngay(client, manager_headers):
    hom_qua = date.today() - timedelta(days=1)
    res = client.get(
        "/api/v1/excel/xuat/ban-hang",
        params={"tu_ngay": hom_qua.isoformat(), "den_ngay": hom_qua.isoformat()},
        headers=manager_headers,
    )
    assert res.status_code == 200
    ws = load_workbook(io.BytesIO(res.content)).active
    ngay = {ws.cell(row=r, column=1).value.date() for r in range(5, ws.max_row + 1)}
    assert ngay == {hom_qua}


def test_tai_file_mau(client, manager_headers):
    for loai in ("nguyen-lieu", "ban-hang"):
        res = client.get(f"/api/v1/excel/mau/{loai}", headers=manager_headers)
        assert res.status_code == 200
        wb = load_workbook(io.BytesIO(res.content))
        assert "Huong dan" in wb.sheetnames


# ==============================================================================
# CẢI THIỆN SỐ 7: NHẬP EXCEL
# ==============================================================================

def test_nhap_nguyen_lieu_xem_truoc_roi_ghi(client, warehouse_headers, test_db_session_factory):
    content = _xlsx([
        ["Ten nguyen lieu", "Danh muc", "DVT", "Ton kho hien tai", "Ton an toan", "Ton toi da", "Don gia nhap"],
        ["Đường cát trắng Biên Hòa", "Nguyên liệu khô", "kg", "20,5", 5, 50, 22000],
        ["hạt cà phê robusta buôn ma thuột", None, None, 99, None, None, None],
    ])
    res = _upload(client, warehouse_headers, "nguyen-lieu", content, xem_truoc=True)
    assert res.status_code == 200, res.text
    d = res.json()
    assert d["loi"] == [] and not d["da_ghi"]
    assert (d["so_them_moi"], d["so_cap_nhat"]) == (1, 1)

    db = test_db_session_factory()
    try:
        assert db.query(Ingredient).filter(Ingredient.ten_nguyen_lieu.like("Đường cát%")).count() == 0
    finally:
        db.close()

    d = _upload(client, warehouse_headers, "nguyen-lieu", content, xem_truoc=False).json()
    assert d["da_ghi"] is True
    db = test_db_session_factory()
    try:
        moi = db.query(Ingredient).filter(Ingredient.ten_nguyen_lieu == "Đường cát trắng Biên Hòa").one()
        assert moi.ton_kho_hien_tai == 20.5 and moi.don_vi_tinh == "kg"
        cu = db.query(Ingredient).filter(Ingredient.ten_nguyen_lieu.like("Hạt cà phê Robusta%")).one()
        assert cu.ton_kho_hien_tai == 99
    finally:
        db.close()


def test_nhap_nguyen_lieu_co_loi_thi_khong_ghi_dong_nao(client, warehouse_headers, test_db_session_factory):
    content = _xlsx([
        ["Tên nguyên liệu", "Đơn vị tính", "Tồn kho hiện tại", "Tồn an toàn", "Tồn tối đa"],
        ["Bột vani mới", "kg", 3, 1, 10],
        ["Nguyên liệu thiếu đơn vị", None, 3, 1, 10],
        ["Bột vani mới", "kg", "abc", 1, 10],
        ["Kem béo", "hộp", 3, 10, 5],
    ])
    d = _upload(client, warehouse_headers, "nguyen-lieu", content, xem_truoc=False).json()
    assert d["da_ghi"] is False
    assert d["so_dong_loi"] == 3
    dong_loi = {e["dong"] for e in d["loi"]}
    assert dong_loi == {3, 4, 5}
    db = test_db_session_factory()
    try:
        assert db.query(Ingredient).filter(Ingredient.ten_nguyen_lieu == "Bột vani mới").count() == 0
    finally:
        db.close()


def test_nhap_lai_file_ton_kho_vua_xuat(client, manager_headers):
    """File xuất từ hệ thống (có 3 dòng tiêu đề báo cáo) phải nhập lại được: không đổi gì thì bỏ qua hết."""
    xuat = client.get("/api/v1/excel/xuat/ton-kho", headers=manager_headers).content
    d = _upload(client, manager_headers, "nguyen-lieu", xuat, xem_truoc=True).json()
    assert d["loi"] == []
    assert d["tong_dong"] == 15
    assert d["so_bo_qua"] == 15 and d["so_them_moi"] == 0


def test_nhap_file_sai_dinh_dang(client, manager_headers):
    res = _upload(client, manager_headers, "nguyen-lieu", b"hello", filename="a.txt")
    assert res.status_code == 400
    res = _upload(client, manager_headers, "nguyen-lieu", _xlsx([["Cột lạ"], ["x"]]))
    assert res.status_code == 400
    assert "tiêu đề" in res.json()["detail"]


def test_nhap_lich_su_ban_hang_csv(client, manager_headers, test_db_session_factory):
    ngay = date.today() - timedelta(days=400)
    db = test_db_session_factory()
    try:
        ton_truoc = {i.ma_nguyen_lieu: i.ton_kho_hien_tai for i in db.query(Ingredient).all()}
        from app.models.recipe import MenuItem
        mon = db.query(MenuItem).order_by(MenuItem.ma_mon).first()
    finally:
        db.close()

    csv_text = (
        "Ngày bán;Ca bán;Tên món;Số ly\n"
        f"{ngay.strftime('%d/%m/%Y')};Sáng;{mon.ten_mon.upper()};30\n"
        f"{ngay.strftime('%d/%m/%Y')};Tối;{mon.ten_mon};12\n"
    ).encode("utf-8-sig")
    d = _upload(client, manager_headers, "ban-hang", csv_text, xem_truoc=False, filename="ban.csv").json()
    assert d["loi"] == [], d
    assert d["da_ghi"] and d["so_them_moi"] == 2

    db = test_db_session_factory()
    try:
        rows = db.query(LichSuBanHang).filter(LichSuBanHang.ngay_ban == ngay).all()
        assert sum(r.so_luong_ly for r in rows) == 42
        assert db.query(TieuHaoNguyenLieuNgay).filter(TieuHaoNguyenLieuNgay.ngay == ngay).count() > 0
        # Nhập lịch sử cũ không được trừ tồn kho hiện tại
        assert {i.ma_nguyen_lieu: i.ton_kho_hien_tai for i in db.query(Ingredient).all()} == ton_truoc
    finally:
        db.close()

    # Nhập lại cùng file: bỏ qua, không ghi trùng
    d2 = _upload(client, manager_headers, "ban-hang", csv_text, xem_truoc=False, filename="ban.csv").json()
    assert d2["so_bo_qua"] == 2 and d2["so_them_moi"] == 0


def test_nhap_ban_hang_bao_loi_tung_dong_va_phan_quyen(client, manager_headers, warehouse_headers):
    tuong_lai = date.today() + timedelta(days=3)
    content = _xlsx([
        ["Ngày bán", "Ca bán", "Tên món", "Số ly"],
        [tuong_lai, "Sáng", "Bạc xỉu", 5],
        [date.today(), "Khuya", "Món không có", 0],
    ])
    d = _upload(client, manager_headers, "ban-hang", content).json()
    assert d["so_dong_loi"] == 2
    cot = {(e["dong"], e["cot"]) for e in d["loi"]}
    assert (2, "Ngày bán") in cot and (3, "Ca bán") in cot and (3, "Tên món") in cot and (3, "Số ly") in cot

    assert _upload(client, warehouse_headers, "ban-hang", content).status_code == 403
