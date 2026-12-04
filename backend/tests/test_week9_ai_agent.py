"""Tuần 9 · Kiểm thử Hybrid Multi-Model AI Procurement Agent, 4 Tools an toàn & Guardrail Human-in-the-loop."""

from __future__ import annotations

FORBIDDEN_TOOL_KEYWORDS = ("dat_hang", "thanh_toan", "gui_don", "purchase_order", "pay")


def test_agent_architecture_has_only_4_safe_tools(client):
    res = client.get("/api/v1/bo-sung/ai-agent/kien-truc")
    assert res.status_code == 200
    arch = res.json()
    tools = arch["danh_sach_4_tools_an_toan"]
    assert len(tools) == 4
    joined = " ".join(tools).lower()
    for bad in FORBIDDEN_TOOL_KEYWORDS:
        assert bad not in joined, f"Phát hiện tool vi phạm ràng buộc an toàn: {bad}"
    assert "cho_duyet" in arch["cam_ket_human_in_the_loop"].lower()


def test_run_agent_creates_pending_proposal_never_orders(client, manager_headers):
    orders_before = len(client.get("/api/v1/proposals/orders").json())

    res = client.post(
        "/api/v1/bo-sung/ai-agent/chay",
        json={
            "yeu_cau": "Quét toàn bộ kho, đối chiếu dự báo 7 ngày và lập phiếu đề xuất chờ duyệt.",
            "tao_phieu_de_xuat": True,
            "su_dung_mo_hinh_suy_luan_sau": False,
        },
        headers=manager_headers,
    )
    assert res.status_code == 200
    data = res.json()
    assert data["so_buoc_suy_luan"] >= 4
    assert data["ma_phieu_de_xuat"] is not None
    assert data["tong_tien_de_xuat"] > 0

    called = {s["ten_tool"] for s in data["danh_sach_tool_da_goi"]}
    assert {
        "lay_danh_sach_canh_bao_ton_kho",
        "lay_du_bao_nhu_cau",
        "lay_bao_gia_nha_cung_cap",
        "tao_phieu_de_xuat_mua",
    }.issubset(called)

    # Phiếu tạo ra PHẢI ở trạng thái CHO_DUYET và KHÔNG sinh bất kỳ đơn mua hàng nào
    prop = client.get(f"/api/v1/proposals/{data['ma_phieu_de_xuat']}").json()
    assert prop["trang_thai"] == "CHO_DUYET"
    orders_after = len(client.get("/api/v1/proposals/orders").json())
    assert orders_after == orders_before

    # Kiểm tra nhật ký chi tiết của phiên chạy Agent
    log_detail = client.get(f"/api/v1/bo-sung/ai-agent/nhat-ky/{data['ma_nhat_ky']}")
    assert log_detail.status_code == 200
    assert len(log_detail.json()["danh_sach_tool_da_goi"]) == len(data["danh_sach_tool_da_goi"])


def test_run_agent_analysis_only_and_single_ingredient_scope(client, manager_headers):
    # Chế độ chỉ phân tích (tao_phieu_de_xuat=False) cho riêng nguyên liệu #4 (đang trên ROP)
    res = client.post(
        "/api/v1/bo-sung/ai-agent/chay",
        json={
            "yeu_cau": "Phân tích riêng nguyên liệu #4 nhưng không tạo phiếu đề xuất.",
            "ma_nguyen_lieu": 4,
            "tao_phieu_de_xuat": False,
        },
        headers=manager_headers,
    )
    assert res.status_code == 200
    data = res.json()
    assert data["ma_phieu_de_xuat"] is None
    forecast_steps = [s for s in data["danh_sach_tool_da_goi"] if s["ten_tool"] == "lay_du_bao_nhu_cau"]
    assert len(forecast_steps) == 1
    assert forecast_steps[0]["tham_so"]["ma_nguyen_lieu"] == 4


def test_run_agent_rbac_restricted_to_manager(client, warehouse_headers, admin_headers):
    payload = {"yeu_cau": "Kiểm tra phân quyền chạy AI Agent.", "tao_phieu_de_xuat": False}
    for headers in (warehouse_headers, admin_headers):
        assert client.post("/api/v1/bo-sung/ai-agent/chay", json=payload, headers=headers).status_code == 403
        assert client.post("/api/v1/proposals/generate-ai", headers=headers).status_code == 403
