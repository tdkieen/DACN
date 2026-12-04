"""Tuần 10 · Kiểm thử tích hợp End-to-End: ROP -> AI Agent -> Sửa/Duyệt -> Đơn mua hàng -> Nhận hàng -> Tồn kho tăng."""

from __future__ import annotations

from datetime import date, timedelta


def test_full_end_to_end_procurement_loop(client, manager_headers, warehouse_headers):
    # 1. Kiểm tra kế hoạch bổ sung ROP có nguyên liệu đang thiếu
    rop_res = client.get("/api/v1/bo-sung/ke-hoach", params={"chi_lay_can_dat": True})
    assert rop_res.status_code == 200
    need_items = rop_res.json()
    assert len(need_items) >= 2
    target_ing_id = need_items[0]["ma_nguyen_lieu"]
    stock_before = client.get(f"/api/v1/ingredients/{target_ing_id}").json()["ton_kho_hien_tai"]

    # 2. Quản lý chạy AI Agent lập phiếu đề xuất CHO_DUYET
    agent_res = client.post(
        "/api/v1/bo-sung/ai-agent/chay",
        json={
            "yeu_cau": "Lập phiếu đề xuất bổ sung nguyên liệu thiếu dưới ROP.",
            "ma_nguyen_lieu": target_ing_id,
            "tao_phieu_de_xuat": True,
        },
        headers=manager_headers,
    )
    assert agent_res.status_code == 200
    pid = agent_res.json()["ma_phieu_de_xuat"]
    assert pid is not None

    # 3. Quản lý điều chỉnh số lượng -> MODIFY -> APPROVE
    prop = client.get(f"/api/v1/proposals/{pid}").json()
    detail = prop["details"][0]
    edited_qty = 25.0
    edit_res = client.put(
        f"/api/v1/proposals/{pid}/details",
        json={"details": [{"ma_chi_tiet": detail["ma_chi_tiet"], "so_luong_de_xuat": edited_qty}]},
        headers=manager_headers,
    )
    assert edit_res.status_code == 200
    assert edit_res.json()["tong_tien_du_kien"] == round(edited_qty * detail["don_gia_du_kien"], 2)

    assert client.post(
        f"/api/v1/proposals/{pid}/action",
        json={"hanh_dong": "MODIFY", "y_kien": "Chỉnh lên 25 cho đủ cuối tuần."},
        headers=manager_headers,
    ).status_code == 200

    approve_res = client.post(
        f"/api/v1/proposals/{pid}/action",
        json={"hanh_dong": "APPROVE", "y_kien": "Duyệt gửi nhà cung cấp."},
        headers=manager_headers,
    )
    assert approve_res.status_code == 200
    assert approve_res.json()["trang_thai"] == "DA_DUYET"

    # 4. Kiểm tra đơn mua hàng sinh ra khớp số tiền đã sửa
    orders = client.get(f"/api/v1/proposals/{pid}/orders").json()
    assert len(orders) == 1
    order = orders[0]
    oid = order["ma_don_mua"]
    assert order["trang_thai"] == "DA_GUI_NCC"
    assert order["tong_tien"] == round(edited_qty * detail["don_gia_du_kien"], 2)

    # 5. Nhân viên kho nhận hàng (luồng 2 bước giống Frontend: POST /inventory/batches + PATCH /proposals/orders/{id})
    exp_date = (date.today() + timedelta(days=90)).isoformat()
    batch_code = f"DMH-{oid:04d}-NL{target_ing_id}"
    batch_res = client.post(
        "/api/v1/inventory/batches",
        json={
            "ma_nguyen_lieu": target_ing_id,
            "ma_lo_nha_cung_cap": batch_code,
            "so_luong_nhap": edited_qty,
            "so_luong_con_lai": edited_qty,
            "han_su_dung": exp_date,
            "don_gia_nhap": detail["don_gia_du_kien"],
        },
        headers=warehouse_headers,
    )
    assert batch_res.status_code == 201

    patch_res = client.patch(
        f"/api/v1/proposals/orders/{oid}",
        json={"trang_thai": "HOAN_THANH"},
        headers=warehouse_headers,
    )
    assert patch_res.status_code == 200
    assert patch_res.json()["trang_thai"] == "HOAN_THANH"

    # 6. Tồn kho thực tế tăng đúng bằng số lượng đã nhận và Dashboard cập nhật đơn hoàn thành
    stock_after = client.get(f"/api/v1/ingredients/{target_ing_id}").json()["ton_kho_hien_tai"]
    assert round(stock_after - stock_before, 3) == edited_qty

    order_detail = client.get(f"/api/v1/proposals/orders/{oid}").json()
    assert order_detail["da_nhap_kho"] is True
    assert order_detail["so_lo_da_nhap"] == 1

    stats = client.get("/api/v1/dashboard/stats").json()
    assert stats["don_hoan_thanh"] >= 1


def test_atomic_order_receive_and_terminal_status_guards(client, warehouse_headers, admin_headers):
    # Đơn mua hàng seeded từ Phiếu #2 (NCC 4: Ly nhựa + Ống hút)
    orders = client.get("/api/v1/proposals/orders", params={"trang_thai": "DA_GUI_NCC"}).json()
    assert len(orders) >= 1
    oid = orders[0]["ma_don_mua"]

    # ADMIN không được nhận hàng hay đổi trạng thái đơn
    assert client.patch(
        f"/api/v1/proposals/orders/{oid}",
        json={"trang_thai": "HOAN_THANH"},
        headers=admin_headers,
    ).status_code == 403
    assert client.post(f"/api/v1/proposals/orders/{oid}/receive", headers=admin_headers).status_code == 403

    # Nhân viên kho nhận hàng nguyên tử trong 1 request
    detail_before = client.get(f"/api/v1/proposals/orders/{oid}").json()
    first_ing_id = detail_before["chi_tiet_don_hang"][0]["ma_nguyen_lieu"]
    first_qty = detail_before["chi_tiet_don_hang"][0]["so_luong_de_xuat"]
    stock_before = client.get(f"/api/v1/ingredients/{first_ing_id}").json()["ton_kho_hien_tai"]

    rec_res = client.post(
        f"/api/v1/proposals/orders/{oid}/receive",
        json={"ghi_chu": "Kiểm đếm đủ số lượng theo hóa đơn giao hàng"},
        headers=warehouse_headers,
    )
    assert rec_res.status_code == 200
    received = rec_res.json()
    assert received["trang_thai"] == "HOAN_THANH"
    assert received["da_nhap_kho"] is True
    assert received["so_lo_da_nhap"] == len(detail_before["chi_tiet_don_hang"])

    stock_after = client.get(f"/api/v1/ingredients/{first_ing_id}").json()["ton_kho_hien_tai"]
    assert round(stock_after - stock_before, 3) == first_qty

    # Không cho nhận hàng trùng lần 2 hoặc quay ngược trạng thái từ HOAN_THANH -> DA_GUI_NCC
    assert client.post(f"/api/v1/proposals/orders/{oid}/receive", headers=warehouse_headers).status_code == 400
    assert client.patch(
        f"/api/v1/proposals/orders/{oid}",
        json={"trang_thai": "DA_GUI_NCC"},
        headers=warehouse_headers,
    ).status_code == 400
