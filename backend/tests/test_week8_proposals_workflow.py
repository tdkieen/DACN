"""Tuần 8 · Kiểm thử workflow lập, điều chỉnh số lượng, phê duyệt/từ chối phiếu đề xuất & lịch sử bất biến."""

from __future__ import annotations


def test_edit_proposal_details_and_approve_uses_updated_quantities(client, manager_headers):
    # Lấy phiếu #1 đang CHO_DUYET
    res = client.get("/api/v1/proposals/1")
    assert res.status_code == 200
    before = res.json()
    assert before["trang_thai"] == "CHO_DUYET"
    first_line = before["details"][0]
    original_total = before["tong_tien_du_kien"]

    # Chỉnh sửa số lượng dòng đầu tiên thành 5
    new_qty = 5.0
    edit_res = client.put(
        "/api/v1/proposals/1/details",
        json={"details": [{"ma_chi_tiet": first_line["ma_chi_tiet"], "so_luong_de_xuat": new_qty}]},
        headers=manager_headers,
    )
    assert edit_res.status_code == 200
    edited = edit_res.json()
    updated_first = next(d for d in edited["details"] if d["ma_chi_tiet"] == first_line["ma_chi_tiet"])
    assert updated_first["so_luong_de_xuat"] == new_qty
    expected_total = round(sum(d["so_luong_de_xuat"] * d["don_gia_du_kien"] for d in edited["details"]), 2)
    assert edited["tong_tien_du_kien"] == expected_total
    assert edited["tong_tien_du_kien"] != original_total

    # Gửi điều chỉnh MODIFY -> trạng thái DA_SUA
    mod_res = client.post(
        "/api/v1/proposals/1/action",
        json={"hanh_dong": "MODIFY", "y_kien": "Giảm số lượng dòng đầu còn 5 theo kiểm kê thực tế."},
        headers=manager_headers,
    )
    assert mod_res.status_code == 200
    assert mod_res.json()["trang_thai"] == "DA_SUA"

    # Phiếu DA_SUA vẫn duyệt được -> sinh đơn mua theo đúng số lượng ĐÃ SỬA
    app_res = client.post(
        "/api/v1/proposals/1/action",
        json={"hanh_dong": "APPROVE", "y_kien": "Xác nhận duyệt sau khi điều chỉnh."},
        headers=manager_headers,
    )
    assert app_res.status_code == 200
    approved = app_res.json()
    assert approved["trang_thai"] == "DA_DUYET"
    assert approved["tong_tien_du_kien"] == expected_total

    # Kiểm tra tổng tiền các đơn mua sinh ra khớp chính xác với tổng tiền đã chỉnh sửa
    orders_res = client.get("/api/v1/proposals/1/orders")
    assert orders_res.status_code == 200
    orders = orders_res.json()
    assert len(orders) == 2  # NCC 1 (Robusta + Arabica) và NCC 2 (Sữa tươi)
    assert round(sum(o["tong_tien"] for o in orders), 2) == expected_total


def test_finalized_proposal_cannot_be_acted_on_or_edited(client, manager_headers):
    # Duyệt phiếu #1
    res = client.post(
        "/api/v1/proposals/1/action",
        json={"hanh_dong": "APPROVE", "y_kien": "Duyệt chốt phiếu."},
        headers=manager_headers,
    )
    assert res.status_code == 200
    first_detail_id = res.json()["details"][0]["ma_chi_tiet"]

    # Thử duyệt lại / từ chối lại / sửa lại phiếu đã chốt -> đều bị chặn 400
    for action in ("APPROVE", "REJECT", "MODIFY"):
        r = client.post(
            "/api/v1/proposals/1/action",
            json={"hanh_dong": action, "y_kien": "Thử thay đổi phiếu đã chốt"},
            headers=manager_headers,
        )
        assert r.status_code == 400

    # Thử sửa số lượng phiếu đã chốt -> bị chặn 400
    edit_res = client.put(
        "/api/v1/proposals/1/details",
        json={"details": [{"ma_chi_tiet": first_detail_id, "so_luong_de_xuat": 99}]},
        headers=manager_headers,
    )
    assert edit_res.status_code == 400


def test_reject_requires_reason_and_generates_no_orders(client, manager_headers):
    # Từ chối không lý do -> bị chặn 400 (Ràng buộc 3)
    bad_res = client.post(
        "/api/v1/proposals/1/action",
        json={"hanh_dong": "REJECT", "y_kien": "   "},
        headers=manager_headers,
    )
    assert bad_res.status_code == 400

    # Từ chối có lý do -> thành công, trạng thái TU_CHOI, không sinh đơn mua
    ok_res = client.post(
        "/api/v1/proposals/1/action",
        json={"hanh_dong": "REJECT", "y_kien": "Tồn kho thực tế còn đủ dùng thêm 3 ngày."},
        headers=manager_headers,
    )
    assert ok_res.status_code == 200
    assert ok_res.json()["trang_thai"] == "TU_CHOI"

    orders_res = client.get("/api/v1/proposals/1/orders")
    assert orders_res.status_code == 200
    assert orders_res.json() == []


def test_manual_proposal_creation_and_immutable_history(client, manager_headers):
    create_res = client.post(
        "/api/v1/proposals",
        json={
            "ly_do_tong_quan": "Đề xuất nhập bổ sung cà phê đột xuất cho sự kiện.",
            "details": [
                {
                    "ma_nguyen_lieu": 1,
                    "ma_nha_cung_cap": 1,
                    "so_luong_de_xuat": 10,
                    "don_gia_du_kien": 145000,
                    "ly_do_de_xuat": "Phục vụ hội thảo cuối tuần",
                }
            ],
        },
        headers=manager_headers,
    )
    assert create_res.status_code == 201
    created = create_res.json()
    assert created["trang_thai"] == "CHO_DUYET"
    assert created["tong_tien_du_kien"] == 1450000.0

    # Audit log chỉ đọc, không có endpoint xóa
    hist_res = client.get("/api/v1/proposals/history")
    assert hist_res.status_code == 200
    assert len(hist_res.json()) >= 1
    assert client.delete("/api/v1/proposals/history").status_code == 405


def test_proposal_action_and_edit_rbac(client, warehouse_headers, admin_headers):
    prop = client.get("/api/v1/proposals/1").json()
    detail_id = prop["details"][0]["ma_chi_tiet"]

    for headers in (warehouse_headers, admin_headers):
        r_edit = client.put(
            "/api/v1/proposals/1/details",
            json={"details": [{"ma_chi_tiet": detail_id, "so_luong_de_xuat": 10}]},
            headers=headers,
        )
        assert r_edit.status_code == 403

        r_act = client.post(
            "/api/v1/proposals/1/action",
            json={"hanh_dong": "APPROVE", "y_kien": "Không có quyền"},
            headers=headers,
        )
        assert r_act.status_code == 403
