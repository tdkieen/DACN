"""
Kiểm thử toàn diện tính năng Dự đoán ngày hết hàng & Hướng chuẩn bị trước N ngày (mặc định 5 ngày):
- GET /api/v1/bo-sung/du-bao-het-hang (mặc định 5 ngày, tùy chỉnh 3/7/10 ngày, lọc danh mục & chỉ lấy cần chuẩn bị)
- Mô phỏng tồn kho cạn theo ngày, phân loại đủ 6 trạng thái (DA_HET, KHAN_CAP, CAN_CHUAN_BI, SAP_CHUAN_BI, AN_TOAN, CHUA_CO_DU_LIEU)
- Ảnh hưởng của đơn đang giao đúng hạn vs đơn trễ hẹn, phiếu đang chờ duyệt và danh sách món bị ảnh hưởng (BOM)
- Đồng bộ ngày dự đoán hết hàng vào GET /api/v1/bo-sung/ke-hoach, AI Agent Tool 1 và Từ điển thuật ngữ
- Luồng lập phiếu đề xuất CHO_DUYET từ kế hoạch chuẩn bị 5 ngày
"""

from __future__ import annotations

from datetime import date, datetime, timedelta

from app.models.ingredient import Ingredient
from app.models.proposal import PurchaseOrder
from app.services.tu_dien_thuat_ngu import tra_cuu_thuat_ngu


def test_du_bao_het_hang_default_5_days_and_structure(client):
    res = client.get("/api/v1/bo-sung/du-bao-het-hang")
    assert res.status_code == 200
    data = res.json()

    assert data["so_ngay_chuan_bi_truoc"] == 5
    assert data["tong_san_pham_theo_doi"] == 15
    assert len(data["danh_sach"]) == 15
    assert data["so_tong_can_hanh_dong"] == data["so_khan_cap"] + data["so_can_chuan_bi_5_ngay"]
    assert (
        data["so_khan_cap"]
        + data["so_can_chuan_bi_5_ngay"]
        + data["so_sap_toi_moc"]
        + data["so_an_toan"]
        + data["so_chua_co_du_lieu"]
        == data["tong_san_pham_theo_doi"]
    )

    today = date.today()
    priority = {
        "DA_HET": 0,
        "KHAN_CAP": 1,
        "CAN_CHUAN_BI": 2,
        "SAP_CHUAN_BI": 3,
        "AN_TOAN": 4,
        "CHUA_CO_DU_LIEU": 5,
    }
    prev_rank = (-1, -1.0)

    for item in data["danh_sach"]:
        assert item["so_ngay_chuan_bi_truoc"] == 5
        assert item["ngay_du_kien_het_hang"] is not None
        assert item["ngay_bat_dau_chuan_bi"] is not None
        assert item["ngay_han_chot_dat_hang"] is not None
        assert item["so_ngay_con_lai"] is not None and item["so_ngay_con_lai"] >= 0

        d_het = date.fromisoformat(item["ngay_du_kien_het_hang"])
        d_cb = date.fromisoformat(item["ngay_bat_dau_chuan_bi"])
        d_hc = date.fromisoformat(item["ngay_han_chot_dat_hang"])
        assert (d_het - d_cb).days == 5
        assert (d_het - d_hc).days == item["thoi_gian_giao_hang"]
        assert item["so_ngay_den_moc_chuan_bi"] == (d_cb - today).days

        # Phải có hướng chuẩn bị rõ ràng & 4 bước lộ trình trước 5 ngày
        assert item["tom_tat_huong_chuan_bi"].strip()
        assert len(item["cac_buoc_chuan_bi"]) == 4
        assert item["cac_buoc_chuan_bi"][0]["moc_truoc_het_ngay"] == 5

        # Đường cong tồn kho dự kiến theo ngày bắt đầu từ hôm nay
        assert len(item["du_lieu_ton_du_kien_ngay"]) >= 2
        assert item["du_lieu_ton_du_kien_ngay"][0]["nhan_ngay"] == "Hôm nay"

        # Thứ tự sắp xếp theo mức độ khẩn cấp tăng dần (ưu tiên cao lên đầu)
        rank = (priority[item["muc_do_khan_cap"]], float(item["so_ngay_con_lai"]))
        assert rank >= prev_rank
        prev_rank = rank

    # Robusta (#1) phải gắn với các món cà phê trong thực đơn BOM
    robusta = next(x for x in data["danh_sach"] if x["ma_nguyen_lieu"] == 1)
    assert len(robusta["mon_bi_anh_huong"]) >= 2

    # /bo-sung/ke-hoach cũng được bổ sung trường dự đoán ngày hết hàng & mốc chuẩn bị
    rop_plan = client.get("/api/v1/bo-sung/ke-hoach").json()
    robusta_rop = next(x for x in rop_plan if x["ma_nguyen_lieu"] == 1)
    assert robusta_rop["ngay_du_kien_het_hang"] == robusta["ngay_du_kien_het_hang"]
    assert robusta_rop["ngay_bat_dau_chuan_bi"] == robusta["ngay_bat_dau_chuan_bi"]
    assert robusta_rop["so_ngay_con_lai"] == robusta["so_ngay_con_lai"]


def test_du_bao_het_hang_all_urgency_states_custom_days_and_filters(
    client, test_db_session_factory, manager_headers
):
    # Thiết lập tồn kho cụ thể để kiểm tra đủ 6 trạng thái:
    # NL #1 (Robusta ~5.2 kg/ngày, lead 1 ngày): tồn = 0 -> DA_HET
    # NL #2 (Arabica ~2.3 kg/ngày, lead 1 ngày): tồn = 3.0 -> KHAN_CAP (~1.3 ngày)
    # NL #6 (Siro Đào ~3.2 chai/ngày, lead 2 ngày): tồn = 13.0 -> CAN_CHUAN_BI (~4 ngày)
    # NL #7 (Siro Dâu ~2.0 chai/ngày, lead 2 ngày): tồn = 14.0 -> SAP_CHUAN_BI (~7 ngày) ở mốc 5 ngày, CAN_CHUAN_BI ở mốc 10 ngày
    # NL #12 (Trà Đen ~1.2 kg/ngày): tồn = 30.0 -> AN_TOAN (~25 ngày)
    db = test_db_session_factory()
    try:
        for mid, qty in [(1, 0.0), (2, 3.0), (6, 13.0), (7, 14.0), (12, 30.0)]:
            ing = db.query(Ingredient).filter(Ingredient.ma_nguyen_lieu == mid).first()
            assert ing is not None
            ing.ton_kho_hien_tai = qty
        db.commit()
    finally:
        db.close()

    # Thêm 1 nguyên liệu mới hoàn toàn chưa có dữ liệu tiêu thụ -> CHUA_CO_DU_LIEU
    new_res = client.post(
        "/api/v1/ingredients",
        json={
            "ten_nguyen_lieu": "Bột quế dự phòng",
            "danh_muc": "Bột & Topping",
            "don_vi_tinh": "kg",
            "muc_ton_an_toan": 2.0,
            "muc_ton_toi_da": 15.0,
            "ton_kho_hien_tai": 5.0,
        },
        headers=manager_headers,
    )
    assert new_res.status_code == 201
    new_id = new_res.json()["ma_nguyen_lieu"]

    data5 = client.get("/api/v1/bo-sung/du-bao-het-hang", params={"so_ngay_chuan_bi": 5}).json()
    by_id5 = {x["ma_nguyen_lieu"]: x for x in data5["danh_sach"]}

    assert by_id5[1]["muc_do_khan_cap"] == "DA_HET"
    assert by_id5[1]["so_ngay_con_lai"] == 0.0
    assert by_id5[1]["ngay_du_kien_het_hang"] == date.today().isoformat()
    assert by_id5[1]["trong_cua_so_chuan_bi"] is True

    assert by_id5[2]["muc_do_khan_cap"] == "KHAN_CAP"
    assert by_id5[2]["trong_cua_so_chuan_bi"] is True

    assert by_id5[6]["muc_do_khan_cap"] == "CAN_CHUAN_BI"
    assert by_id5[6]["trong_cua_so_chuan_bi"] is True

    assert by_id5[7]["muc_do_khan_cap"] == "SAP_CHUAN_BI"
    assert by_id5[7]["trong_cua_so_chuan_bi"] is False

    assert by_id5[12]["muc_do_khan_cap"] == "AN_TOAN"
    assert by_id5[12]["trong_cua_so_chuan_bi"] is False

    assert by_id5[new_id]["muc_do_khan_cap"] == "CHUA_CO_DU_LIEU"
    assert by_id5[new_id]["ngay_du_kien_het_hang"] is None
    assert by_id5[new_id]["trong_cua_so_chuan_bi"] is False
    assert len(by_id5[new_id]["cac_buoc_chuan_bi"]) >= 1

    # Khi đổi cửa sổ chuẩn bị lên 10 ngày -> NL #7 (~7 ngày còn lại) phải chuyển sang CAN_CHUAN_BI
    data10 = client.get("/api/v1/bo-sung/du-bao-het-hang", params={"so_ngay_chuan_bi": 10}).json()
    by_id10 = {x["ma_nguyen_lieu"]: x for x in data10["danh_sach"]}
    assert data10["so_ngay_chuan_bi_truoc"] == 10
    assert by_id10[7]["muc_do_khan_cap"] == "CAN_CHUAN_BI"
    assert by_id10[7]["trong_cua_so_chuan_bi"] is True
    assert (
        date.fromisoformat(by_id10[7]["ngay_du_kien_het_hang"])
        - date.fromisoformat(by_id10[7]["ngay_bat_dau_chuan_bi"])
    ).days == 10

    # Lọc chi_lay_can_chuan_bi=true chỉ trả về mặt hàng trong cửa sổ chuẩn bị
    only_action = client.get(
        "/api/v1/bo-sung/du-bao-het-hang",
        params={"so_ngay_chuan_bi": 5, "chi_lay_can_chuan_bi": "true"},
    ).json()
    assert len(only_action["danh_sach"]) > 0
    assert all(x["trong_cua_so_chuan_bi"] is True for x in only_action["danh_sach"])

    # Lọc theo danh_muc
    coffee_only = client.get(
        "/api/v1/bo-sung/du-bao-het-hang",
        params={"danh_muc": "Cà phê"},
    ).json()
    assert len(coffee_only["danh_sach"]) == 2
    assert all(x["danh_muc"] == "Cà phê" for x in coffee_only["danh_sach"])


def test_du_bao_het_hang_incoming_order_on_time_vs_overdue(
    client, test_db_session_factory, manager_headers
):
    # Duyệt phiếu #1 (chứa NL #1 Robusta) -> tạo PurchaseOrder DA_GUI_NCC có ngày giao dự kiến trong tương lai
    before = {x["ma_nguyen_lieu"]: x for x in client.get("/api/v1/bo-sung/du-bao-het-hang").json()["danh_sach"]}
    rob_before = before[1]
    assert rob_before["so_luong_dang_cho_duyet"] > 0

    approve_res = client.post(
        "/api/v1/proposals/1/action",
        json={"hanh_dong": "APPROVE", "y_kien": "Duyệt để kiểm thử hàng đang về"},
        headers=manager_headers,
    )
    assert approve_res.status_code == 200

    # Đảm bảo đơn vừa tạo giao trong 1 ngày tới (trước khi tồn 12kg Robusta cạn ~2.3 ngày)
    db = test_db_session_factory()
    try:
        orders = (
            db.query(PurchaseOrder)
            .filter(PurchaseOrder.ma_phieu_de_xuat == 1)
            .all()
        )
        assert len(orders) >= 1
        for o in orders:
            o.ngay_giao_du_kien = datetime.now() + timedelta(days=1)
        db.commit()
    finally:
        db.close()

    after_on_time = {x["ma_nguyen_lieu"]: x for x in client.get("/api/v1/bo-sung/du-bao-het-hang").json()["danh_sach"]}
    rob_on_time = after_on_time[1]
    assert rob_on_time["hang_dang_ve"] > 0
    assert rob_on_time["ngay_du_kien_het_hang"] > rob_on_time["ngay_het_hang_ton_kho"]
    assert rob_on_time["so_ngay_con_lai"] > rob_on_time["so_ngay_con_lai_ton_kho"]
    assert rob_on_time["canh_bao_trung_don"] is not None

    # Chuyển đơn sang quá hạn giao (-2 ngày) -> KHÔNG được tự cộng ảo vào ngày hết hàng và phải cảnh báo trễ hẹn
    db = test_db_session_factory()
    try:
        for o in db.query(PurchaseOrder).filter(PurchaseOrder.ma_phieu_de_xuat == 1).all():
            o.ngay_giao_du_kien = datetime.now() - timedelta(days=2)
        db.commit()
    finally:
        db.close()

    after_overdue = {x["ma_nguyen_lieu"]: x for x in client.get("/api/v1/bo-sung/du-bao-het-hang").json()["danh_sach"]}
    rob_overdue = after_overdue[1]
    assert rob_overdue["ngay_du_kien_het_hang"] == rob_overdue["ngay_het_hang_ton_kho"]
    assert "trễ hẹn" in (rob_overdue["canh_bao_trung_don"] or "").lower()


def test_du_bao_het_hang_create_proposal_and_glossary(client, manager_headers):
    res = client.get("/api/v1/bo-sung/du-bao-het-hang").json()
    target = next(x for x in res["danh_sach"] if x["nha_cung_cap_chon"] and x["so_luong_de_xuat_chuan_bi"] > 0)

    prop = client.post(
        "/api/v1/bo-sung/tao-de-xuat",
        json={
            "ma_nguyen_lieu": target["ma_nguyen_lieu"],
            "so_luong": target["so_luong_de_xuat_chuan_bi"],
            "ma_nha_cung_cap": target["nha_cung_cap_chon"]["ma_nha_cung_cap"],
            "ghi_chu_them": f"Chuẩn bị trước 5 ngày (dự đoán hết {target['ngay_du_kien_het_hang']})",
        },
        headers=manager_headers,
    )
    assert prop.status_code == 200
    body = prop.json()
    assert body["trang_thai"] == "CHO_DUYET"
    assert "Chuẩn bị trước 5 ngày" in (body["details"][0]["ly_do_de_xuat"] or "")

    # Kiểm tra từ điển thuật ngữ đã có giải thích 2 khái niệm mới
    assert len(tra_cuu_thuat_ngu("du_bao_het_hang")) == 1
    assert len(tra_cuu_thuat_ngu("moc_chuan_bi")) == 1
