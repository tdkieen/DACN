"""Tuần 11 · Kiểm thử Bảo mật JWT/RBAC, Kiểm tra đầu vào (Validation), FEFO và Sức khỏe hệ thống."""

from __future__ import annotations

from app.models.user import User


def test_health_and_system_status_and_maintenance(client, manager_headers, warehouse_headers, admin_headers):
    health = client.get("/health")
    assert health.status_code == 200
    assert health.json()["status"] == "healthy"
    assert health.json()["database"] == "connected"

    status_res = client.get("/api/v1/system/status")
    assert status_res.status_code == 200
    body = status_res.json()
    assert body["status"] == "healthy"
    assert body["counts"]["nguyen_lieu"] == 15
    assert body["ai_agent"]["human_in_the_loop"] is True

    # Chạy bảo trì thủ công: NHAN_VIEN_KHO bị chặn 403, QUAN_LY và ADMIN được phép
    assert client.post("/api/v1/system/run-maintenance", headers=warehouse_headers).status_code == 403
    m_res = client.post("/api/v1/system/run-maintenance", headers=manager_headers)
    assert m_res.status_code == 200
    assert m_res.json()["status"] == "completed"
    assert client.post("/api/v1/system/run-maintenance", headers=admin_headers).status_code == 200


def test_auth_security_and_admin_user_management(client, test_db_session_factory, admin_headers, manager_headers):
    # Không có token hoặc token sai -> 401
    assert client.get("/api/v1/auth/me").status_code == 401
    assert client.get("/api/v1/auth/me", headers={"Authorization": "Bearer invalid.token.here"}).status_code == 401

    # Sai mật khẩu -> 401
    assert client.post("/api/v1/auth/login", json={"email": "quanly@coffee.vn", "mat_khau": "wrong"}).status_code == 401

    # Quản lý người dùng chỉ dành cho ADMIN
    assert client.get("/api/v1/auth/users", headers=manager_headers).status_code == 403
    users_res = client.get("/api/v1/auth/users", headers=admin_headers)
    assert users_res.status_code == 200
    assert len(users_res.json()) == 3

    # ADMIN tạo tài khoản mới thành công, trùng email bị chặn 400
    new_user = {
        "ten_nguoi_dung": "Nhân Viên Kho Ca Tối",
        "email": "khotoi@coffee.vn",
        "mat_khau": "secret123",
        "vai_tro": "NHAN_VIEN_KHO",
        "trang_thai": True,
    }
    created = client.post("/api/v1/auth/users", json=new_user, headers=admin_headers)
    assert created.status_code == 201
    assert client.post("/api/v1/auth/users", json=new_user, headers=admin_headers).status_code == 400

    # Tài khoản bị khóa (trang_thai=False) không được phép đăng nhập
    db = test_db_session_factory()
    try:
        u = db.query(User).filter(User.email == "khotoi@coffee.vn").first()
        u.trang_thai = False
        db.commit()
    finally:
        db.close()

    assert client.post("/api/v1/auth/login", json={"email": "khotoi@coffee.vn", "mat_khau": "secret123"}).status_code == 401


def test_input_validation_and_fefo_deduction(client, manager_headers, warehouse_headers):
    # Nhập lô số lượng <= 0 -> 422
    assert client.post(
        "/api/v1/inventory/batches",
        json={"ma_nguyen_lieu": 1, "so_luong_nhap": 0, "so_luong_con_lai": 0, "don_gia_nhap": 100000},
        headers=warehouse_headers,
    ).status_code == 422

    # Giao dịch kho sai loại -> 400
    assert client.post(
        "/api/v1/inventory/transactions",
        json={"ma_nguyen_lieu": 1, "loai_giao_dich": "INVALID", "so_luong": 2},
        headers=warehouse_headers,
    ).status_code == 400

    # Cập nhật trạng thái đơn mua không hợp lệ -> 400
    orders = client.get("/api/v1/proposals/orders").json()
    assert client.patch(
        f"/api/v1/proposals/orders/{orders[0]['ma_don_mua']}",
        json={"trang_thai": "KHONG_TON_TAI"},
        headers=manager_headers,
    ).status_code == 400

    # Kiểm tra FEFO trên nguyên liệu #5 (Sữa Đà Lạt Milk có lô DLM-EXP-NEAR còn 6 chai hết hạn trước lô DLM-FRESH)
    batches_before = client.get("/api/v1/inventory/batches", params={"ingredient_id": 5}).json()
    near_before = next(b for b in batches_before if b["ma_lo_nha_cung_cap"] == "DLM-EXP-NEAR")
    fresh_before = next(b for b in batches_before if b["ma_lo_nha_cung_cap"] == "DLM-FRESH")

    tx_res = client.post(
        "/api/v1/inventory/transactions",
        json={"ma_nguyen_lieu": 5, "loai_giao_dich": "XUAT_BAN", "so_luong": 4.0, "ghi_chu": "Test FEFO"},
        headers=warehouse_headers,
    )
    assert tx_res.status_code == 201

    batches_after = client.get("/api/v1/inventory/batches", params={"ingredient_id": 5}).json()
    near_after = next(b for b in batches_after if b["ma_lo_nha_cung_cap"] == "DLM-EXP-NEAR")
    fresh_after = next(b for b in batches_after if b["ma_lo_nha_cung_cap"] == "DLM-FRESH")
    assert near_after["so_luong_con_lai"] == near_before["so_luong_con_lai"] - 4.0
    assert fresh_after["so_luong_con_lai"] == fresh_before["so_luong_con_lai"]


def test_change_own_password_and_case_insensitive_login(client, manager_headers, admin_headers):
    # Đăng nhập không phân biệt hoa/thường ở email
    res_upper = client.post("/api/v1/auth/login", json={"email": "  QuanLy@Coffee.VN ", "mat_khau": "admin123"})
    assert res_upper.status_code == 200

    # Tạo tài khoản trùng email khác chữ hoa/thường hoặc email sai định dạng -> 400
    assert client.post(
        "/api/v1/auth/users",
        json={"ten_nguoi_dung": "Trùng", "email": "QUANLY@coffee.vn", "mat_khau": "secret123", "vai_tro": "NHAN_VIEN_KHO"},
        headers=admin_headers,
    ).status_code == 400
    assert client.post(
        "/api/v1/auth/users",
        json={"ten_nguoi_dung": "Email Sai", "email": "khong-co-a-cong", "mat_khau": "secret123", "vai_tro": "NHAN_VIEN_KHO"},
        headers=admin_headers,
    ).status_code == 400

    # Tự đổi mật khẩu: chưa đăng nhập -> 401; sai mật khẩu cũ -> 400; mật khẩu mới quá ngắn -> 400
    assert client.post("/api/v1/auth/change-password", json={"mat_khau_cu": "admin123", "mat_khau_moi": "newpass123"}).status_code == 401
    assert client.post(
        "/api/v1/auth/change-password",
        json={"mat_khau_cu": "sai_roi", "mat_khau_moi": "newpass123"},
        headers=manager_headers,
    ).status_code == 400
    assert client.post(
        "/api/v1/auth/change-password",
        json={"mat_khau_cu": "admin123", "mat_khau_moi": "123"},
        headers=manager_headers,
    ).status_code == 400

    # Đổi mật khẩu thành công -> mật khẩu cũ hết hiệu lực, mật khẩu mới đăng nhập được
    ok = client.post(
        "/api/v1/auth/change-password",
        json={"mat_khau_cu": "admin123", "mat_khau_moi": "matkhau_moi_2026"},
        headers=manager_headers,
    )
    assert ok.status_code == 200
    assert client.post("/api/v1/auth/login", json={"email": "quanly@coffee.vn", "mat_khau": "admin123"}).status_code == 401
    assert client.post("/api/v1/auth/login", json={"email": "quanly@coffee.vn", "mat_khau": "matkhau_moi_2026"}).status_code == 200
