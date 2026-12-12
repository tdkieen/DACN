"""
Kiểm thử toàn diện đợt bổ sung hoàn thiện Backend API:
- GET/PUT /api/v1/cua-hang & GET /api/v1/cua-hang/trang-thai-thiet-lap
- POST /api/v1/dinh-muc-bom/thuc-don-bom (bảo toàn món tự thêm), PATCH .../trang-thai, POS 409 Conflict
- POST /api/v1/ban-hang/chat (xem trước, đa lượt theo interaction_id, không tự trừ kho)
- PATCH /api/v1/auth/users/{id} (đổi vai trò, khóa/mở khóa, chống tự khóa & bảo vệ ADMIN cuối cùng)
- GET/PUT /api/v1/du-bao-ai/so-ly-uoc-luong & chế độ dự báo ML / UOC_LUONG / KET_HOP (x/42 ngày)
- Siết chặt validation & RBAC cho Nguyên liệu & Nhà cung cấp / Báo giá
"""

from __future__ import annotations

from app.models.store import ThongTinCuaHang


def test_cua_hang_and_setup_status(client, test_db_session_factory, manager_headers, warehouse_headers, admin_headers):
    # 1. Đọc thông tin quán mặc định sau seed
    res = client.get("/api/v1/cua-hang")
    assert res.status_code == 200
    data = res.json()
    assert data["ten_cua_hang"] == data["ten_quan"]
    assert data["da_cau_hinh"] is True

    # 2. Tiến độ thiết lập quán demo đủ 4/4
    setup = client.get("/api/v1/cua-hang/trang-thai-thiet-lap").json()
    assert setup["co_thong_tin_quan"] is True
    assert setup["co_nguyen_lieu"] is True
    assert setup["co_thuc_don"] is True
    assert setup["co_nha_cung_cap_bao_gia"] is True
    assert setup["so_buoc_hoan_thanh"] == 4
    assert setup["hoan_tat"] is True

    # 3. NHAN_VIEN_KHO bị chặn 403 khi sửa thông tin quán
    assert client.put(
        "/api/v1/cua-hang",
        json={"ten_cua_hang": "Quán Trái Phép"},
        headers=warehouse_headers,
    ).status_code == 403

    # 4. QUAN_LY cập nhật bằng `ten_cua_hang`, ADMIN cập nhật bằng bí danh `ten_quan`
    upd1 = client.put(
        "/api/v1/cua-hang",
        json={"ten_cua_hang": "Cà phê Mộc", "chi_nhanh": "Quận 1", "dia_chi": "12 Nguyễn Huệ"},
        headers=manager_headers,
    )
    assert upd1.status_code == 200
    assert upd1.json()["ten_cua_hang"] == "Cà phê Mộc"
    assert upd1.json()["ten_quan"] == "Cà phê Mộc"
    assert upd1.json()["chi_nhanh"] == "Quận 1"

    upd2 = client.put(
        "/api/v1/cua-hang",
        json={"ten_quan": "Cà phê Sài Gòn", "so_dien_thoai": "0909123456", "gio_mo_cua": "07:00 - 21:30"},
        headers=admin_headers,
    )
    assert upd2.status_code == 200
    assert upd2.json()["ten_cua_hang"] == "Cà phê Sài Gòn"
    assert upd2.json()["so_dien_thoai"] == "0909123456"
    assert upd2.json()["gio_mo_cua"] == "07:00 - 21:30"

    # Tên quán trống -> 400
    assert client.put("/api/v1/cua-hang", json={"ten_cua_hang": "   "}, headers=manager_headers).status_code == 400

    # 5. Mô phỏng quán chưa cấu hình thông tin -> co_thong_tin_quan = False (3/4)
    db = test_db_session_factory()
    try:
        db.query(ThongTinCuaHang).delete()
        db.commit()
    finally:
        db.close()

    setup_after = client.get("/api/v1/cua-hang/trang-thai-thiet-lap").json()
    assert setup_after["co_thong_tin_quan"] is False
    assert setup_after["so_buoc_hoan_thanh"] == 3
    assert setup_after["hoan_tat"] is False


def test_menu_crud_persistence_and_toggle_status(client, manager_headers, warehouse_headers):
    before_menu = client.get("/api/v1/dinh-muc-bom/thuc-don-bom").json()
    assert len(before_menu) == 12

    # NHAN_VIEN_KHO không được thêm/sửa thực đơn hoặc ngừng bán món
    new_drink = {
        "ten_mon": "Cà phê Muối Huế",
        "danh_muc": "Cà phê truyền thống",
        "don_gia_ban": 42000,
        "cong_thuc_bom": [
            {"ma_nguyen_lieu": 1, "so_luong_tieu_hao": 0.02},
            {"ma_nguyen_lieu": 4, "so_luong_tieu_hao": 0.03},
            {"ma_nguyen_lieu": 14, "so_luong_tieu_hao": 1.0},
        ],
    }
    assert client.post("/api/v1/dinh-muc-bom/thuc-don-bom", json=new_drink, headers=warehouse_headers).status_code == 403

    # QUAN_LY thêm món mới -> phải được lưu vĩnh viễn, KHÔNG bị reset về 12 món
    created = client.post("/api/v1/dinh-muc-bom/thuc-don-bom", json=new_drink, headers=manager_headers)
    assert created.status_code == 200
    item = created.json()
    new_id = item["ma_mon"]
    assert item["ten_mon"] == "Cà phê Muối Huế"
    assert len(item["cong_thuc_bom"]) == 3
    assert item["gia_von_nguyen_lieu"] > 0

    after_menu = client.get("/api/v1/dinh-muc-bom/thuc-don-bom").json()
    assert len(after_menu) == 13
    assert any(m["ma_mon"] == new_id and m["ten_mon"] == "Cà phê Muối Huế" for m in after_menu)

    # Validation: trùng nguyên liệu hoặc nguyên liệu không tồn tại -> 400
    dup_drink = {**new_drink, "cong_thuc_bom": [
        {"ma_nguyen_lieu": 1, "so_luong_tieu_hao": 0.02},
        {"ma_nguyen_lieu": 1, "so_luong_tieu_hao": 0.01},
    ]}
    assert client.post("/api/v1/dinh-muc-bom/thuc-don-bom", json=dup_drink, headers=manager_headers).status_code == 400
    bad_ing = {**new_drink, "cong_thuc_bom": [{"ma_nguyen_lieu": 9999, "so_luong_tieu_hao": 0.1}]}
    assert client.post("/api/v1/dinh-muc-bom/thuc-don-bom", json=bad_ing, headers=manager_headers).status_code == 400

    # Ngừng bán / mở bán lại qua PATCH .../trang-thai
    assert client.patch(
        f"/api/v1/dinh-muc-bom/thuc-don-bom/{new_id}/trang-thai",
        json={"trang_thai": False},
        headers=warehouse_headers,
    ).status_code == 403

    stop_res = client.patch(
        f"/api/v1/dinh-muc-bom/thuc-don-bom/{new_id}/trang-thai",
        json={"trang_thai": False},
        headers=manager_headers,
    )
    assert stop_res.status_code == 200
    assert stop_res.json()["trang_thai"] is False

    reopen_res = client.patch(
        f"/api/v1/dinh-muc-bom/thuc-don-bom/{new_id}/trang-thai",
        json={"trang_thai": True},
        headers=manager_headers,
    )
    assert reopen_res.status_code == 200
    assert reopen_res.json()["trang_thai"] is True

    # Món không tồn tại -> 404
    assert client.patch(
        "/api/v1/dinh-muc-bom/thuc-don-bom/99999/trang-thai",
        json={"trang_thai": False},
        headers=manager_headers,
    ).status_code == 404


def test_pos_invoice_idempotency_409_and_discontinued_guard(client, manager_headers, warehouse_headers):
    # Ngừng bán món #12 -> không được ghi hóa đơn POS cho món đang ngừng bán
    assert client.patch(
        "/api/v1/dinh-muc-bom/thuc-don-bom/12/trang-thai",
        json={"trang_thai": False},
        headers=manager_headers,
    ).status_code == 200
    assert client.post(
        "/api/v1/dinh-muc-bom/hoa-don-pos",
        json={"ma_hoa_don_pos": "BH-STOPPED-01", "ca_ban": "SANG", "danh_sach_mon_ban": [{"ma_mon": 12, "so_luong_ly": 5}]},
        headers=warehouse_headers,
    ).status_code == 400

    # Ghi hóa đơn POS hợp lệ (NHAN_VIEN_KHO được phép) -> trừ kho đúng 1 lần
    stock_before = client.get("/api/v1/ingredients/1").json()["ton_kho_hien_tai"]
    payload = {
        "ma_hoa_don_pos": "BH-20261211-090000-SANG",
        "ca_ban": "SANG",
        "danh_sach_mon_ban": [{"ma_mon": 1, "so_luong_ly": 20}],  # 20 * 0.025kg = 0.5kg Robusta
    }
    first = client.post("/api/v1/dinh-muc-bom/hoa-don-pos", json=payload, headers=warehouse_headers)
    assert first.status_code == 201
    stock_after_first = client.get("/api/v1/ingredients/1").json()["ton_kho_hien_tai"]
    assert round(stock_before - stock_after_first, 3) == 0.5

    # Gửi lại đúng mã hóa đơn -> trả 409 Conflict và KHÔNG trừ kho thêm
    dup = client.post("/api/v1/dinh-muc-bom/hoa-don-pos", json=payload, headers=warehouse_headers)
    assert dup.status_code == 409
    stock_after_dup = client.get("/api/v1/ingredients/1").json()["ton_kho_hien_tai"]
    assert stock_after_dup == stock_after_first

    # Ca bán sai -> 400, chưa đăng nhập -> 401
    assert client.post(
        "/api/v1/dinh-muc-bom/hoa-don-pos",
        json={"ma_hoa_don_pos": "BH-BAD-CA", "ca_ban": "KHUYA", "danh_sach_mon_ban": [{"ma_mon": 1, "so_luong_ly": 1}]},
        headers=warehouse_headers,
    ).status_code == 400
    assert client.post("/api/v1/dinh-muc-bom/hoa-don-pos", json=payload).status_code == 401


def test_sales_chatbox_preview_multiturn_and_zero_inventory_write(client, manager_headers, warehouse_headers):
    # Chưa đăng nhập -> 401
    assert client.post("/api/v1/ban-hang/chat", json={"tin_nhan": "30 bạc xỉu"}).status_code == 401

    stock_before = client.get("/api/v1/ingredients/1").json()["ton_kho_hien_tai"]
    pos_before = len(client.get("/api/v1/dinh-muc-bom/lich-su-pos", params={"gioi_han": 100}).json())

    # Lượt 1: tách món + ca sáng + mô phỏng BOM (KHÔNG ghi kho)
    r1 = client.post(
        "/api/v1/ban-hang/chat",
        json={"tin_nhan": "ca sáng bán 30 bạc xỉu, 12 đen đá", "interaction_id": None},
        headers=warehouse_headers,
    )
    assert r1.status_code == 200
    d1 = r1.json()
    iid = d1["interaction_id"]
    assert iid
    phieu1 = d1["phieu_xem_truoc"]
    assert phieu1 is not None
    assert phieu1["da_cap_nhat_kho"] is False
    assert phieu1["tong_so_ly_ban"] == 42.0
    assert len(phieu1["danh_sach_mon_ban"]) == 2
    assert len(phieu1["items"]) == 2
    assert len(phieu1["danh_sach_nguyen_lieu_tieu_hao"]) > 0

    # Ràng buộc tuyệt đối: chatbox KHÔNG làm thay đổi tồn kho hay lịch sử POS
    assert client.get("/api/v1/ingredients/1").json()["ton_kho_hien_tai"] == stock_before
    assert len(client.get("/api/v1/dinh-muc-bom/lich-su-pos", params={"gioi_han": 100}).json()) == pos_before

    # Lượt 2 (cùng interaction_id): thêm món ca chiều -> gộp vào phiếu xem trước
    r2 = client.post(
        "/api/v1/ban-hang/chat",
        json={"tin_nhan": "thêm chiều bán 8 trà đào", "interaction_id": iid},
        headers=warehouse_headers,
    )
    assert r2.status_code == 200
    phieu2 = r2.json()["phieu_xem_truoc"]
    assert phieu2["tong_so_ly_ban"] == 50.0
    assert {x["ca_ban"] for x in phieu2["danh_sach_mon_ban"]} == {"SANG", "CHIEU"}

    # Lượt 3: món mơ hồ ("15 cà phê sữa") -> PHẢI hỏi lại, KHÔNG tự đoán
    r3 = client.post(
        "/api/v1/ban-hang/chat",
        json={"tin_nhan": "tối bán 15 cà phê sữa", "interaction_id": None},
        headers=warehouse_headers,
    )
    assert r3.status_code == 200
    d3 = r3.json()
    assert d3["phieu_xem_truoc"] is None
    assert d3["cau_hoi"] is not None and "là món nào" in d3["cau_hoi"]

    # Lượt 4: trả lời làm rõ "cà phê sữa đá" theo đúng interaction_id của lượt 3 -> lập phiếu ngay
    r4 = client.post(
        "/api/v1/ban-hang/chat",
        json={"tin_nhan": "cà phê sữa đá", "interaction_id": d3["interaction_id"]},
        headers=warehouse_headers,
    )
    assert r4.status_code == 200
    d4 = r4.json()
    assert d4["cau_hoi"] is None
    assert d4["phieu_xem_truoc"]["tong_so_ly_ban"] == 15.0
    assert d4["phieu_xem_truoc"]["danh_sach_mon_ban"][0]["ma_mon"] == 2
    assert d4["phieu_xem_truoc"]["danh_sach_mon_ban"][0]["ca_ban"] == "TOI"

    # Tên món đứng trước số ly ("bạc xỉu 5 ly, đen đá 3")
    r5 = client.post(
        "/api/v1/ban-hang/chat",
        json={"tin_nhan": "bạc xỉu 5 ly, đen đá 3"},
        headers=warehouse_headers,
    )
    assert r5.status_code == 200
    assert r5.json()["phieu_xem_truoc"]["tong_so_ly_ban"] == 8.0

    # Món không có trong thực đơn ("20 sinh tố bơ") -> hỏi lại, không đoán
    r6 = client.post(
        "/api/v1/ban-hang/chat",
        json={"tin_nhan": "20 sinh tố bơ"},
        headers=warehouse_headers,
    )
    assert r6.status_code == 200
    assert r6.json()["phieu_xem_truoc"] is None
    assert r6.json()["cau_hoi"] is not None

    # Hủy phiếu xem trước
    r_reset = client.post(
        "/api/v1/ban-hang/chat",
        json={"tin_nhan": "hủy phiếu", "interaction_id": iid},
        headers=warehouse_headers,
    )
    assert r_reset.status_code == 200
    assert r_reset.json()["phieu_xem_truoc"] is None

    # Món đã ngừng bán -> báo đang ngừng bán, không lập phiếu
    client.patch("/api/v1/dinh-muc-bom/thuc-don-bom/12/trang-thai", json={"trang_thai": False}, headers=manager_headers)
    r_stopped = client.post(
        "/api/v1/ban-hang/chat",
        json={"tin_nhan": "5 cacao socola"},
        headers=warehouse_headers,
    )
    assert r_stopped.status_code == 200
    assert r_stopped.json()["phieu_xem_truoc"] is None
    assert "ngừng bán" in (r_stopped.json()["cau_hoi"] or "").lower()


def test_admin_patch_user_roles_lock_and_guardrails(client, admin_headers, manager_headers, warehouse_headers):
    users = client.get("/api/v1/auth/users", headers=admin_headers).json()
    admin_u = next(u for u in users if u["email"] == "admin@coffee.vn")
    kho_u = next(u for u in users if u["email"] == "kho@coffee.vn")

    # Chỉ ADMIN mới được gọi PATCH /auth/users/{id}
    assert client.patch(
        f"/api/v1/auth/users/{kho_u['ma_nguoi_dung']}",
        json={"vai_tro": "QUAN_LY"},
        headers=manager_headers,
    ).status_code == 403
    assert client.patch(
        f"/api/v1/auth/users/{kho_u['ma_nguoi_dung']}",
        json={"trang_thai": False},
        headers=warehouse_headers,
    ).status_code == 403

    # Không tìm thấy -> 404; vai trò sai -> 400
    assert client.patch("/api/v1/auth/users/9999", json={"vai_tro": "QUAN_LY"}, headers=admin_headers).status_code == 404
    assert client.patch(
        f"/api/v1/auth/users/{kho_u['ma_nguoi_dung']}",
        json={"vai_tro": "SUPER_HACKER"},
        headers=admin_headers,
    ).status_code == 400

    # Đổi vai trò thành công
    r_role = client.patch(
        f"/api/v1/auth/users/{kho_u['ma_nguoi_dung']}",
        json={"vai_tro": "QUAN_LY"},
        headers=admin_headers,
    )
    assert r_role.status_code == 200
    assert r_role.json()["vai_tro"] == "QUAN_LY"

    # Khóa tài khoản -> không đăng nhập được (401); mở khóa -> đăng nhập lại bình thường
    assert client.patch(
        f"/api/v1/auth/users/{kho_u['ma_nguoi_dung']}",
        json={"trang_thai": False},
        headers=admin_headers,
    ).status_code == 200
    assert client.post("/api/v1/auth/login", json={"email": "kho@coffee.vn", "mat_khau": "admin123"}).status_code == 401

    assert client.patch(
        f"/api/v1/auth/users/{kho_u['ma_nguoi_dung']}",
        json={"trang_thai": True, "vai_tro": "NHAN_VIEN_KHO"},
        headers=admin_headers,
    ).status_code == 200
    assert client.post("/api/v1/auth/login", json={"email": "kho@coffee.vn", "mat_khau": "admin123"}).status_code == 200

    # Bảo vệ: ADMIN không thể tự khóa mình hoặc hạ quyền ADMIN duy nhất còn lại
    assert client.patch(
        f"/api/v1/auth/users/{admin_u['ma_nguoi_dung']}",
        json={"trang_thai": False},
        headers=admin_headers,
    ).status_code == 400
    assert client.patch(
        f"/api/v1/auth/users/{admin_u['ma_nguoi_dung']}",
        json={"vai_tro": "QUAN_LY"},
        headers=admin_headers,
    ).status_code == 400


def test_cold_start_sales_estimates_and_forecast_modes(client, manager_headers, warehouse_headers):
    # 1. Các nguyên liệu seeded (365 ngày) phải trả che_do_du_bao="ML", so_ngay_du_lieu >= 42, so_ngay_can=42
    fc_list = client.get("/api/v1/dashboard/forecast-summary").json()
    assert len(fc_list) == 15
    assert all(x["che_do_du_bao"] == "ML" and x["so_ngay_du_lieu"] >= 42 and x["so_ngay_can"] == 42 for x in fc_list)

    ai_list = client.get("/api/v1/du-bao-ai/du-bao-7-ngay").json()
    assert all(x["che_do_du_bao"] == "ML" and x["so_ngay_du_lieu"] >= 42 and x["so_ngay_can"] == 42 for x in ai_list)

    # 2. Tạo nguyên liệu mới (#16 - 0 ngày dữ liệu) và món mới dùng 0.1kg/ly
    new_ing = client.post(
        "/api/v1/ingredients",
        json={
            "ten_nguyen_lieu": "Sữa yến mạch Oatside 1L",
            "danh_muc": "Sữa & Kem",
            "don_vi_tinh": "kg",
            "muc_ton_an_toan": 5.0,
            "muc_ton_toi_da": 40.0,
            "ton_kho_hien_tai": 10.0,
        },
        headers=manager_headers,
    )
    assert new_ing.status_code == 201
    new_ing_id = new_ing.json()["ma_nguyen_lieu"]

    new_mon = client.post(
        "/api/v1/dinh-muc-bom/thuc-don-bom",
        json={
            "ten_mon": "Latte Yến Mạch",
            "danh_muc": "Cà phê máy",
            "don_gia_ban": 55000,
            "cong_thuc_bom": [{"ma_nguyen_lieu": new_ing_id, "so_luong_tieu_hao": 0.1}],
        },
        headers=manager_headers,
    )
    assert new_mon.status_code == 200
    new_mon_id = new_mon.json()["ma_mon"]

    # 3. Lưu số ly ước lượng: NHAN_VIEN_KHO bị chặn 403; QUAN_LY lưu 20 ly/ngày (= 2.0 kg/ngày -> ~14 kg/tuần)
    est_payload = {"danh_sach": [{"ma_mon": new_mon_id, "so_ly_moi_ngay": 20.0}]}
    assert client.put("/api/v1/du-bao-ai/so-ly-uoc-luong", json=est_payload, headers=warehouse_headers).status_code == 403

    saved = client.put("/api/v1/du-bao-ai/so-ly-uoc-luong", json=est_payload, headers=manager_headers)
    assert saved.status_code == 200
    assert saved.json()["tong_so_ly_moi_ngay"] == 20.0
    assert saved.json()["so_nguyen_lieu_da_cap_nhat"] >= 1

    fetched = client.get("/api/v1/du-bao-ai/so-ly-uoc-luong").json()
    assert any(x["ma_mon"] == new_mon_id and x["so_ly_moi_ngay"] == 20.0 for x in fetched["danh_sach"])

    # Dự báo của nguyên liệu mới #16 ở chế độ UOC_LUONG (0/42 ngày), tổng 7 ngày xấp xỉ 14 kg
    fc_after_est = client.get("/api/v1/dashboard/forecast-summary").json()
    oat_fc = next(x for x in fc_after_est if x["ma_nguyen_lieu"] == new_ing_id)
    assert oat_fc["che_do_du_bao"] == "UOC_LUONG"
    assert oat_fc["so_ngay_du_lieu"] == 0
    assert oat_fc["so_ngay_can"] == 42
    assert oat_fc["phuong_phap"] == "UocLuong_BOM"
    assert 13.0 <= oat_fc["tong_nhu_cau_7ngay"] <= 15.0

    # 4. Ghi nhận 1 hóa đơn bán hàng thật cho Latte Yến Mạch -> nguyên liệu #16 tự chuyển sang chế độ KET_HOP (1/42 ngày)
    pos_res = client.post(
        "/api/v1/dinh-muc-bom/hoa-don-pos",
        json={
            "ma_hoa_don_pos": "BH-OAT-DAY1",
            "ca_ban": "SANG",
            "danh_sach_mon_ban": [{"ma_mon": new_mon_id, "so_luong_ly": 15}],
        },
        headers=warehouse_headers,
    )
    assert pos_res.status_code == 201

    fc_after_pos = client.get("/api/v1/dashboard/forecast-summary").json()
    oat_hybrid = next(x for x in fc_after_pos if x["ma_nguyen_lieu"] == new_ing_id)
    assert oat_hybrid["che_do_du_bao"] == "KET_HOP"
    assert oat_hybrid["so_ngay_du_lieu"] == 1
    assert oat_hybrid["so_ngay_can"] == 42


def test_crud_validation_and_supplier_quotation_guards(client, manager_headers, warehouse_headers):
    # Nguyên liệu âm -> 400
    assert client.post(
        "/api/v1/ingredients",
        json={"ten_nguyen_lieu": "Đường cát", "don_vi_tinh": "kg", "ton_kho_hien_tai": -5},
        headers=warehouse_headers,
    ).status_code == 400

    # Báo giá cho NCC hoặc nguyên liệu không tồn tại -> 404; đơn giá <= 0 -> 400
    assert client.post(
        "/api/v1/suppliers/quotations",
        json={"ma_nha_cung_cap": 9999, "ma_nguyen_lieu": 1, "don_gia": 100000, "so_luong_dat_toi_thieu": 1, "thoi_gian_giao_hang": 2},
        headers=manager_headers,
    ).status_code == 404
    assert client.post(
        "/api/v1/suppliers/quotations",
        json={"ma_nha_cung_cap": 1, "ma_nguyen_lieu": 1, "don_gia": 0, "so_luong_dat_toi_thieu": 1, "thoi_gian_giao_hang": 2},
        headers=manager_headers,
    ).status_code == 400

    # Tạo NCC điểm uy tín ngoài [1, 5] -> 400
    assert client.post(
        "/api/v1/suppliers",
        json={"ten_nha_cung_cap": "NCC Lỗi Điểm", "diem_uy_tin": 9.0, "diem_chat_luong": 4.5},
        headers=manager_headers,
    ).status_code == 400

    # Tạo NCC hợp lệ rồi xóa mềm: NHAN_VIEN_KHO bị chặn 403, QUAN_LY xóa thành công
    sup = client.post(
        "/api/v1/suppliers",
        json={"ten_nha_cung_cap": "NCC Thử Nghiệm", "thoi_gian_giao_du_kien": 2, "diem_uy_tin": 4.6, "diem_chat_luong": 4.7},
        headers=manager_headers,
    )
    assert sup.status_code == 201
    sid = sup.json()["ma_nha_cung_cap"]

    assert client.delete(f"/api/v1/suppliers/{sid}", headers=warehouse_headers).status_code == 403
    assert client.delete(f"/api/v1/suppliers/{sid}", headers=manager_headers).status_code == 200
    active_ids = {s["ma_nha_cung_cap"] for s in client.get("/api/v1/suppliers").json()}
    assert sid not in active_ids


def test_part2_inventory_initial_batch_reconcile_soft_delete_and_cold_start(
    client, manager_headers, warehouse_headers
):
    from datetime import date, timedelta

    # 1. Validation: tồn tối đa < lượng dự phòng -> 400
    bad_max = client.post(
        "/api/v1/ingredients",
        json={
            "ten_nguyen_lieu": "Bột kem béo lỗi",
            "danh_muc": "Bột & Topping",
            "don_vi_tinh": "kg",
            "muc_ton_an_toan": 20.0,
            "muc_ton_toi_da": 10.0,
            "ton_kho_hien_tai": 5.0,
        },
        headers=manager_headers,
    )
    assert bad_max.status_code == 400

    # 2. Tạo nguyên liệu mới có tồn đầu kỳ & HSD -> tạo lô đầu kỳ + giao dịch NHAP + KHÔNG bịa nhu cầu
    init_exp = (date.today() + timedelta(days=3)).isoformat()  # Cũng sắp hết hạn để kiểm tra alerts sau khi ngừng dùng
    created = client.post(
        "/api/v1/ingredients",
        json={
            "ten_nguyen_lieu": "Sữa hạnh nhân Barista",
            "danh_muc": "Sữa & Kem",
            "don_vi_tinh": "kg",
            "muc_ton_an_toan": 5.0,
            "muc_ton_toi_da": 40.0,
            "ton_kho_hien_tai": 12.5,
            "han_su_dung_ban_dau": init_exp,
            "don_gia_nhap_ban_dau": 75000,
        },
        headers=manager_headers,
    )
    assert created.status_code == 201
    ing = created.json()
    iid = ing["ma_nguyen_lieu"]
    assert ing["nhu_cau_du_bao_7ngay"] == 0.0
    assert ing["diem_dat_hang_lai_rop"] == 5.0
    assert ing["tinh_trang"] == "AN_TOAN"

    # Kiểm tra lô đầu kỳ + đơn vị tính
    batches = client.get("/api/v1/inventory/batches", params={"ingredient_id": iid, "chi_con_ton": "true"}).json()
    assert len(batches) == 1
    assert batches[0]["ma_lo_nha_cung_cap"].startswith("TON-DAU-")
    assert batches[0]["so_luong_nhap"] == 12.5
    assert batches[0]["so_luong_con_lai"] == 12.5
    assert batches[0]["han_su_dung"] == init_exp
    assert batches[0]["don_vi_tinh"] == "kg"
    assert batches[0]["canh_bao_het_han"] is True

    # Kiểm tra giao dịch NHAP đầu kỳ
    txs = client.get("/api/v1/inventory/transactions", params={"ingredient_id": iid}).json()
    assert any(t["loai_giao_dich"] == "NHAP" and t["so_luong"] == 12.5 for t in txs)

    # Kiểm tra forecast-summary không bịa nhu cầu ảo cho nguyên liệu mới chưa có lịch sử & chưa có ước lượng BOM
    fc_list = client.get("/api/v1/dashboard/forecast-summary").json()
    new_fc = next(x for x in fc_list if x["ma_nguyen_lieu"] == iid)
    assert new_fc["tong_nhu_cau_7ngay"] == 0.0
    assert new_fc["phuong_phap"] == "Chưa có dữ liệu"
    assert all(p["do_tin_cay"] == 0.0 and p["so_luong"] == 0.0 for p in new_fc["du_lieu_7ngay"])

    # 3. Kiểm kê về 0 -> tồn kho = 0, lô hàng đồng bộ về 0, chi_con_ton=true loại bỏ lô hết hàng
    kk_zero = client.post(
        "/api/v1/inventory/transactions",
        json={
            "ma_nguyen_lieu": iid,
            "loai_giao_dich": "KIEM_KE",
            "so_luong": 0.0,
            "ghi_chu": "Hết hàng cuối ca",
        },
        headers=warehouse_headers,
    )
    assert kk_zero.status_code == 201
    assert "12.5 → 0 kg" in (kk_zero.json()["ghi_chu"] or "")
    assert client.get(f"/api/v1/ingredients/{iid}").json()["ton_kho_hien_tai"] == 0.0
    assert client.get("/api/v1/inventory/batches", params={"ingredient_id": iid, "chi_con_ton": "true"}).json() == []
    all_batches = client.get("/api/v1/inventory/batches", params={"ingredient_id": iid, "chi_con_ton": "false"}).json()
    assert len(all_batches) == 1 and all_batches[0]["so_luong_con_lai"] == 0.0

    # Kiểm kê tăng lên 8.0 -> tạo lô điều chỉnh mới để tổng lô khớp 8.0
    kk_up = client.post(
        "/api/v1/inventory/transactions",
        json={"ma_nguyen_lieu": iid, "loai_giao_dich": "KIEM_KE", "so_luong": 8.0},
        headers=warehouse_headers,
    )
    assert kk_up.status_code == 201
    active_after_up = client.get("/api/v1/inventory/batches", params={"ingredient_id": iid, "chi_con_ton": "true"}).json()
    assert round(sum(b["so_luong_con_lai"] for b in active_after_up), 3) == 8.0

    # 4. PUT /ingredients validation + đồng bộ lô khi sửa tồn trực tiếp
    assert client.put(
        f"/api/v1/ingredients/{iid}",
        json={"muc_ton_an_toan": 50.0, "muc_ton_toi_da": 30.0},
        headers=manager_headers,
    ).status_code == 400

    upd = client.put(
        f"/api/v1/ingredients/{iid}",
        json={"ton_kho_hien_tai": 5.5},
        headers=manager_headers,
    )
    assert upd.status_code == 200
    active_after_put = client.get("/api/v1/inventory/batches", params={"ingredient_id": iid, "chi_con_ton": "true"}).json()
    assert round(sum(b["so_luong_con_lai"] for b in active_after_put), 3) == 5.5

    # Thêm 1 lô sắp hết hạn để kiểm tra dashboard alerts khi ngừng dùng
    client.post(
        "/api/v1/inventory/batches",
        json={
            "ma_nguyen_lieu": iid,
            "ma_lo_nha_cung_cap": "LOT-EXP-CHECK",
            "so_luong_nhap": 2.0,
            "han_su_dung": init_exp,
            "don_gia_nhap": 75000,
        },
        headers=warehouse_headers,
    )

    # 5. Gắn nguyên liệu vào 1 món đang bán -> DELETE báo số món đang dùng, ẩn khỏi kho/lô/cảnh báo, PATCH khôi phục lại
    mon = client.post(
        "/api/v1/dinh-muc-bom/thuc-don-bom",
        json={
            "ten_mon": "Latte Hạnh Nhân",
            "danh_muc": "Cà phê máy",
            "don_gia_ban": 59000,
            "cong_thuc_bom": [{"ma_nguyen_lieu": iid, "so_luong_tieu_hao": 0.15}],
        },
        headers=manager_headers,
    )
    assert mon.status_code == 200

    del_res = client.delete(f"/api/v1/ingredients/{iid}", headers=manager_headers)
    assert del_res.status_code == 200
    assert del_res.json()["so_mon_dang_dung"] == 1

    active_ings = client.get("/api/v1/ingredients").json()
    assert all(x["ma_nguyen_lieu"] != iid for x in active_ings)

    all_ings = client.get("/api/v1/ingredients", params={"bao_gom_ngung_dung": "true"}).json()
    inactive_ing = next(x for x in all_ings if x["ma_nguyen_lieu"] == iid)
    assert inactive_ing["trang_thai"] is False

    # Lô & cảnh báo hết hạn phải ẩn nguyên liệu đã ngừng dùng
    assert client.get("/api/v1/inventory/batches", params={"ingredient_id": iid}).json() == []
    alerts = client.get("/api/v1/dashboard/alerts").json()
    assert all(a.get("ma_nguyen_lieu") != iid for a in alerts)

    # Khôi phục nguyên liệu qua PATCH /ingredients/{id}/trang-thai
    restored = client.patch(
        f"/api/v1/ingredients/{iid}/trang-thai",
        json={"trang_thai": True},
        headers=manager_headers,
    )
    assert restored.status_code == 200
    assert restored.json()["trang_thai"] is True
    assert any(x["ma_nguyen_lieu"] == iid for x in client.get("/api/v1/ingredients").json())
    assert len(client.get("/api/v1/inventory/batches", params={"ingredient_id": iid, "chi_con_ton": "true"}).json()) >= 1


def test_part3_bom_cost_active_supplier_batch_fallback_and_precision(
    client, test_db_session_factory, manager_headers
):
    from app.models.ingredient import Ingredient
    from app.models.recipe import MenuItem, RecipeBOM
    from app.services.dich_vu_dinh_muc_bom import khoi_tao_thuc_don_va_dinh_muc_bom

    # 1. Tạo nguyên liệu mới chỉ có đơn giá lô nhập đầu kỳ (120.000đ/kg), chưa có báo giá NCC
    ing_res = client.post(
        "/api/v1/ingredients",
        json={
            "ten_nguyen_lieu": "Bột quế Ceylon",
            "danh_muc": "Bột & Topping",
            "don_vi_tinh": "kg",
            "muc_ton_an_toan": 0.5,
            "muc_ton_toi_da": 5.0,
            "ton_kho_hien_tai": 1.0,
            "don_gia_nhap_ban_dau": 120000,
        },
        headers=manager_headers,
    )
    assert ing_res.status_code == 201
    iid = ing_res.json()["ma_nguyen_lieu"]

    # 2. Tạo món dùng định lượng siêu nhỏ 0.003 kg (3g) -> giữ đủ độ chính xác và tính giá vốn từ giá nhập lô (360đ)
    mon_res = client.post(
        "/api/v1/dinh-muc-bom/thuc-don-bom",
        json={
            "ten_mon": "Latte Quế Mật Ong",
            "danh_muc": "Cà phê máy",
            "don_gia_ban": 55000,
            "cong_thuc_bom": [{"ma_nguyen_lieu": iid, "so_luong_tieu_hao": 0.003}],
        },
        headers=manager_headers,
    )
    assert mon_res.status_code == 200
    mon = mon_res.json()
    mid = mon["ma_mon"]
    assert mon["cong_thuc_bom"][0]["so_luong_tieu_hao"] == 0.003
    assert mon["gia_von_nguyen_lieu"] == 360.0

    # 3. Thêm NCC + báo giá rẻ hơn (100.000đ/kg) -> giá vốn ưu tiên báo giá NCC đang hoạt động (300đ)
    sup = client.post(
        "/api/v1/suppliers",
        json={"ten_nha_cung_cap": "NCC Gia Vị Quán", "thoi_gian_giao_du_kien": 2, "diem_uy_tin": 4.5, "diem_chat_luong": 4.5},
        headers=manager_headers,
    ).json()
    sid = sup["ma_nha_cung_cap"]
    assert client.post(
        "/api/v1/suppliers/quotations",
        json={"ma_nha_cung_cap": sid, "ma_nguyen_lieu": iid, "don_gia": 100000, "so_luong_dat_toi_thieu": 1, "thoi_gian_giao_hang": 2},
        headers=manager_headers,
    ).status_code in (200, 201)
    menu_now = client.get("/api/v1/dinh-muc-bom/thuc-don-bom").json()
    m_now = next(m for m in menu_now if m["ma_mon"] == mid)
    assert m_now["gia_von_nguyen_lieu"] == 300.0

    # 4. Ngừng hợp tác NCC đó -> báo giá của NCC ngừng dùng bị loại bỏ, quay lại giá lô 360đ
    assert client.delete(f"/api/v1/suppliers/{sid}", headers=manager_headers).status_code == 200
    menu_after_del = client.get("/api/v1/dinh-muc-bom/thuc-don-bom").json()
    m_after = next(m for m in menu_after_del if m["ma_mon"] == mid)
    assert m_after["gia_von_nguyen_lieu"] == 360.0

    # 5. Mô phỏng 1 ly -> không làm tròn 0.003 kg thành 0
    sim = client.post(
        "/api/v1/dinh-muc-bom/mo-phong-bom",
        json={"danh_sach_mon_ban": [{"ma_mon": mid, "so_luong_ly": 1}], "cap_nhat_xuat_kho": False},
    )
    assert sim.status_code == 200
    used_item = sim.json()["danh_sach_nguyen_lieu_tieu_hao"][0]
    assert used_item["tong_luong_tieu_hao"] == 0.003

    # 6. CSDL quán sạch (thiếu nguyên liệu mẫu #15) -> khoi_tao_thuc_don_va_dinh_muc_bom KHÔNG tự bơm 12 món demo vỡ khóa ngoại
    db = test_db_session_factory()
    try:
        db.query(RecipeBOM).delete()
        db.query(MenuItem).delete()
        db.query(Ingredient).filter(Ingredient.ma_nguyen_lieu == 15).delete()
        db.commit()
        khoi_tao_thuc_don_va_dinh_muc_bom(db)
        assert db.query(MenuItem).count() == 0
    finally:
        db.close()


def test_part4_incoming_stock_quotation_delete_and_no_fake_ensemble(
    client, manager_headers, warehouse_headers
):
    # 1. Nguyên liệu mới chưa có dữ liệu bán -> kế hoạch ROP không bịa Ensemble_HW_Ridge (90%)
    ing_res = client.post(
        "/api/v1/ingredients",
        json={
            "ten_nguyen_lieu": "Trà hoa cúc khô",
            "danh_muc": "Trà",
            "don_vi_tinh": "kg",
            "muc_ton_an_toan": 4.0,
            "muc_ton_toi_da": 20.0,
            "ton_kho_hien_tai": 10.0,
        },
        headers=manager_headers,
    )
    assert ing_res.status_code == 201
    iid = ing_res.json()["ma_nguyen_lieu"]

    plan = client.get("/api/v1/bo-sung/ke-hoach").json()
    p_new = next(x for x in plan if x["ma_nguyen_lieu"] == iid)
    assert p_new["mo_hinh_du_bao"] == "Chưa có dữ liệu"
    assert p_new["do_tin_cay_du_bao_pct"] == 0.0
    assert p_new["nhu_cau_du_bao_7ngay"] == 0.0
    assert p_new["can_dat_hang"] is False

    # 2. Thêm rồi xóa báo giá (DELETE /suppliers/quotations/{sid}/{iid})
    assert client.post(
        "/api/v1/suppliers/quotations",
        json={"ma_nha_cung_cap": 1, "ma_nguyen_lieu": iid, "don_gia": 210000, "so_luong_dat_toi_thieu": 2, "thoi_gian_giao_hang": 2},
        headers=warehouse_headers,
    ).status_code in (200, 201)
    assert client.delete(f"/api/v1/suppliers/quotations/1/{iid}", headers=warehouse_headers).status_code == 200
    assert client.delete(f"/api/v1/suppliers/quotations/1/{iid}", headers=warehouse_headers).status_code == 404

    # 3. Hàng đang về (hang_dang_ve): duyệt phiếu #1 (có NL #1 Robusta) -> NL #1 có hang_dang_ve > 0 & giảm nhu cầu đặt trùng
    p1 = client.get("/api/v1/proposals/1").json()
    robusta_line = next(d for d in p1["details"] if d["ma_nguyen_lieu"] == 1)
    ordered_qty = robusta_line["so_luong_de_xuat"]

    assert client.post(
        "/api/v1/proposals/1/action",
        json={"hanh_dong": "APPROVE", "y_kien": "Duyệt để kiểm tra hàng đang về"},
        headers=manager_headers,
    ).status_code == 200

    ing1 = client.get("/api/v1/ingredients/1").json()
    assert ing1["hang_dang_ve"] >= ordered_qty

    plan_after = client.get("/api/v1/bo-sung/ke-hoach").json()
    p_ing1 = next(x for x in plan_after if x["ma_nguyen_lieu"] == 1)
    assert p_ing1["hang_dang_ve"] >= ordered_qty


def test_part5_proposal_supplier_switch_no_fake_ai_and_dashboard_pulse(
    client, test_db_session_factory, manager_headers
):
    from app.models.ingredient import Ingredient

    # 1. Nguyên liệu thiếu nhưng KHÔNG có báo giá NCC -> tao-de-xuat trả 400 (không bịa NCC #1 / 50.000đ)
    unquoted = client.post(
        "/api/v1/ingredients",
        json={
            "ten_nguyen_lieu": "Mứt vải đóng hộp mới",
            "danh_muc": "Bột & Topping",
            "don_vi_tinh": "hộp",
            "muc_ton_an_toan": 10.0,
            "muc_ton_toi_da": 40.0,
            "ton_kho_hien_tai": 1.0,
        },
        headers=manager_headers,
    ).json()
    unquoted_id = unquoted["ma_nguyen_lieu"]

    bad_single = client.post(
        "/api/v1/bo-sung/tao-de-xuat",
        json={"ma_nguyen_lieu": unquoted_id, "so_luong": 10},
        headers=manager_headers,
    )
    assert bad_single.status_code == 400

    # 2. Đổi NCC trực tiếp trên dòng phiếu đề xuất (PUT /proposals/{pid}/details) -> tự đổi đơn giá & tổng tiền
    p1 = client.get("/api/v1/proposals/1").json()
    d0 = p1["details"][0]
    ing_id = d0["ma_nguyen_lieu"]
    orig_sup = d0["ma_nha_cung_cap"]
    cmp = client.get(f"/api/v1/suppliers/compare/{ing_id}").json()["danh_sach_so_sanh"]
    alt = next((x for x in cmp if x["ma_nha_cung_cap"] != orig_sup), None)
    assert alt is not None

    sw = client.put(
        "/api/v1/proposals/1/details",
        json={
            "details": [{
                "ma_chi_tiet": d0["ma_chi_tiet"],
                "so_luong_de_xuat": d0["so_luong_de_xuat"],
                "ma_nha_cung_cap": alt["ma_nha_cung_cap"],
            }]
        },
        headers=manager_headers,
    )
    assert sw.status_code == 200
    updated_d0 = next(x for x in sw.json()["details"] if x["ma_chi_tiet"] == d0["ma_chi_tiet"])
    assert updated_d0["ma_nha_cung_cap"] == alt["ma_nha_cung_cap"]
    assert updated_d0["don_gia_du_kien"] == alt["don_gia"]

    # Đổi sang NCC chưa có báo giá cho NL này -> 400
    no_quote_sup = client.post(
        "/api/v1/suppliers",
        json={"ten_nha_cung_cap": "NCC Trống Báo Giá", "thoi_gian_giao_du_kien": 2, "diem_uy_tin": 4.0, "diem_chat_luong": 4.0},
        headers=manager_headers,
    ).json()
    assert client.put(
        "/api/v1/proposals/1/details",
        json={
            "details": [{
                "ma_chi_tiet": d0["ma_chi_tiet"],
                "so_luong_de_xuat": d0["so_luong_de_xuat"],
                "ma_nha_cung_cap": no_quote_sup["ma_nha_cung_cap"],
            }]
        },
        headers=manager_headers,
    ).status_code == 400

    # 3. Đơn mua hàng có sẵn sdt_nha_cung_cap và Dashboard stats có các chỉ số vận hành hằng ngày
    orders = client.get("/api/v1/proposals/orders").json()
    assert len(orders) >= 1 and "sdt_nha_cung_cap" in orders[0]

    stats = client.get("/api/v1/dashboard/stats").json()
    assert "doanh_thu_hom_nay" in stats
    assert "so_ly_hom_nay" in stats
    assert "lo_sap_het_han" in stats
    assert stats["tong_gia_tri_ton_kho"] > 0

    # 4. Khi toàn bộ kho đều đủ hàng -> POST /proposals/generate-ai trả 400 thay vì bịa phiếu mua ảo
    db = test_db_session_factory()
    try:
        for ing in db.query(Ingredient).filter(Ingredient.trang_thai == True).all():
            ing.ton_kho_hien_tai = max(float(ing.muc_ton_toi_da or 500.0), 5000.0)
        db.commit()
    finally:
        db.close()

    no_need = client.post("/api/v1/proposals/generate-ai", headers=manager_headers)
    assert no_need.status_code == 400



