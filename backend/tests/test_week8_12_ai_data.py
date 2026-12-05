"""
Tuần 8 – 12 · Bộ kiểm thử tự động chuyên sâu cho phần AI & Dữ liệu (Ngô Kế Nhật Trường – 2380602390):
- Tuần 8: Guardrails chống phiếu rỗng, lọc trùng dòng, chống ảo giác đơn giá/số lượng trong Tool 4.
- Tuần 9: AI Agent theo 4 preset Frontend (ưu tiên giao nhanh, chỉ phân tích, phạm vi 1 NL),
          lập luận trung thực khi Tồn > ROP, mô phỏng Gemini Cloud Function Calling đa lượt & fallback.
- Tuần 10: Vòng khép kín E2E AI -> Duyệt -> Cảnh báo đơn đang giao -> Nhận hàng tăng tồn -> Gỡ cờ ROP.
- Tuần 11: Tự kiểm tra & làm mới độ tươi dự báo ML trong Scheduler + Phân tích độ nhạy trọng số MCDM.
- Tuần 12: Cổng kiểm định chất lượng mô hình ML (5 mô hình × 15 nguyên liệu, 95% CI, Baseline vs ML).
"""

from __future__ import annotations

from datetime import timedelta
from types import SimpleNamespace

from app.core.config import settings
from app.models.forecast import DemandForecast
from app.models.proposal import PurchaseProposal
from app.services.dich_vu_du_bao_ai import kiem_tra_va_lam_moi_du_bao_ai
from app.services.dich_vu_ke_hoach_bo_sung import (
    _thuc_thi_mot_tool,
    tool_lay_danh_sach_canh_bao_ton_kho,
    tool_tao_phieu_de_xuat_mua,
)
from app.services.supplier_service import phan_tich_do_nhay_mcdm


def test_week8_ai_proposal_guardrails_dedup_and_no_empty_commit(client, test_db_session_factory, manager_headers):
    db = test_db_session_factory()
    try:
        before_count = db.query(PurchaseProposal).count()

        # 1. Truyền dữ liệu không hợp lệ (số âm, NaN, nguyên liệu không tồn tại) -> KHÔNG tạo phiếu rỗng
        bad_res = tool_tao_phieu_de_xuat_mua(
            db,
            ly_do_tong_quan="Test guardrail đầu vào lỗi",
            danh_sach_mat_hang=[
                {"ma_nguyen_lieu": 1, "ma_nha_cung_cap": 1, "so_luong_de_xuat": -10, "ly_do_de_xuat": "Âm"},
                {"ma_nguyen_lieu": 2, "ma_nha_cung_cap": 1, "so_luong_de_xuat": float("nan"), "ly_do_de_xuat": "NaN"},
                {"ma_nguyen_lieu": 9999, "ma_nha_cung_cap": 1, "so_luong_de_xuat": 5, "ly_do_de_xuat": "Không tồn tại"},
            ],
        )
        assert "loi" in bad_res
        assert db.query(PurchaseProposal).count() == before_count

        # 2. Truyền trùng mã nguyên liệu #1 hai lần + cố tình chèn giá ảo -> lọc trùng & tính giá từ CSDL
        ok_res = tool_tao_phieu_de_xuat_mua(
            db,
            ly_do_tong_quan="Test lọc trùng và chống ảo giác giá",
            danh_sach_mat_hang=[
                {"ma_nguyen_lieu": 1, "ma_nha_cung_cap": 1, "so_luong_de_xuat": 10, "don_gia_du_kien": 1, "ly_do_de_xuat": "Dòng 1"},
                {"ma_nguyen_lieu": 1, "ma_nha_cung_cap": 1, "so_luong_de_xuat": 99, "ly_do_de_xuat": "Dòng trùng"},
            ],
        )
        assert ok_res["trang_thai"] == "CHO_DUYET"
        assert ok_res["so_mat_hang"] == 1
        assert ok_res["tong_tien_du_kien"] > 100000  # Không dùng giá ảo 1đ
        pid = ok_res["ma_phieu_de_xuat"]
    finally:
        db.close()

    # 3. Xác nhận phiếu AI tạo ra tương thích đầy đủ với workflow Tuần 8 (sửa số lượng -> duyệt -> sinh đơn)
    prop = client.get(f"/api/v1/proposals/{pid}").json()
    assert len(prop["details"]) == 1
    d = prop["details"][0]
    edit_res = client.put(
        f"/api/v1/proposals/{pid}/details",
        json={"details": [{"ma_chi_tiet": d["ma_chi_tiet"], "so_luong_de_xuat": 12.0}]},
        headers=manager_headers,
    )
    assert edit_res.status_code == 200
    assert edit_res.json()["tong_tien_du_kien"] == round(12.0 * d["don_gia_du_kien"], 2)


def test_week9_agent_presets_truthful_rop_wording_and_priority_mode(client, test_db_session_factory, manager_headers):
    # 1. Preset "Ưu tiên giao nhanh" phải kích hoạt chiến lược MCDM UU_TIEN_GIAO_NHANH
    fast_res = client.post(
        "/api/v1/bo-sung/ai-agent/chay",
        json={
            "yeu_cau": "Lập đề xuất cho nguyên liệu dưới ROP, ưu tiên nhà cung cấp có thời gian giao ngắn vì cuối tuần bán chạy.",
            "tao_phieu_de_xuat": False,
        },
        headers=manager_headers,
    )
    assert fast_res.status_code == 200
    fast_data = fast_res.json()
    mcdm_steps = [s for s in fast_data["danh_sach_tool_da_goi"] if s["ten_tool"] == "lay_bao_gia_nha_cung_cap"]
    assert len(mcdm_steps) >= 1
    assert all("UU_TIEN_GIAO_NHANH" in s["mo_hinh_con"] for s in mcdm_steps)
    assert "Ưu tiên giao nhanh" in fast_data["phan_hoi_agent"]

    # 2. Phân tích riêng nguyên liệu #4 (đang trên ROP an toàn) -> KHÔNG được viết sai "≤ ROP"
    safe_res = client.post(
        "/api/v1/bo-sung/ai-agent/chay",
        json={
            "yeu_cau": "Phân tích tình hình tồn kho nguyên liệu #4, không tạo phiếu đề xuất.",
            "ma_nguyen_lieu": 4,
            "tao_phieu_de_xuat": False,
        },
        headers=manager_headers,
    )
    assert safe_res.status_code == 200
    safe_data = safe_res.json()
    assert safe_data["ma_phieu_de_xuat"] is None
    assert "≤ ROP" not in safe_data["phan_hoi_agent"]
    assert "> ROP" in safe_data["phan_hoi_agent"]

    # 3. Guardrail chặn mọi tool ngoài danh sách 4 tools an toàn
    db = test_db_session_factory()
    try:
        for bad_tool in ("dat_hang_ncc", "thanh_toan_don_hang", "xoa_lich_su_duyet"):
            res_dict, _, _ = _thuc_thi_mot_tool(
                db=db,
                ten_tool=bad_tool,
                tham_so={},
                cho_phep_tao_phieu=True,
                mo_hinh_llm="gemini-3.8-flash",
                created_proposal_holder={},
            )
            assert "loi" in res_dict
    finally:
        db.close()


def test_week9_mocked_gemini_cloud_multiturn_and_fallback(client, manager_headers, monkeypatch):
    # Mô phỏng gọi REST Interactions API của Gemini qua 4 lượt Function Calling liên tiếp
    import builtins
    import app.services.dich_vu_ke_hoach_bo_sung as svc

    real_import = builtins.__import__

    def fake_import(name, *args, **kwargs):
        if name == "google" or str(name).startswith("google."):
            raise ImportError("mock no sdk to test REST path deterministically")
        return real_import(name, *args, **kwargs)

    turn_responses = [
        {
            "id": "int-1",
            "steps": [{"type": "function_call", "id": "c1", "name": "lay_danh_sach_canh_bao_ton_kho", "arguments": {"chi_lay_can_dat": True}}],
        },
        {
            "id": "int-2",
            "steps": [{"type": "function_call", "id": "c2", "name": "lay_du_bao_nhu_cau", "arguments": {"ma_nguyen_lieu": 1}}],
        },
        {
            "id": "int-3",
            "steps": [{"type": "function_call", "id": "c3", "name": "lay_bao_gia_nha_cung_cap", "arguments": {"ma_nguyen_lieu": 1}}],
        },
        {
            "id": "int-4",
            "steps": [
                {
                    "type": "function_call",
                    "id": "c4",
                    "name": "tao_phieu_de_xuat_mua",
                    "arguments": {
                        "ly_do_tong_quan": "Gemini Cloud đề xuất nhập Robusta dựa trên dự báo 7 ngày và MCDM.",
                        "danh_sach_mat_hang": [
                            {
                                "ma_nguyen_lieu": 1,
                                "ma_nha_cung_cap": 1,
                                "so_luong_de_xuat": 35.0,
                                "ly_do_de_xuat": "Tồn dưới ROP, chọn Vinbar điểm MCDM cao nhất.",
                            }
                        ],
                    },
                }
            ],
        },
        {
            "id": "int-5",
            "steps": [
                {
                    "type": "model_output",
                    "content": [{"type": "text", "text": "Đã hoàn tất phân tích 4 bước và lập phiếu chờ duyệt cho Hạt cà phê Robusta."}],
                }
            ],
        },
    ]
    call_idx = {"n": 0}

    def fake_post(url, headers=None, json=None, timeout=15):
        idx = min(call_idx["n"], len(turn_responses) - 1)
        call_idx["n"] += 1
        return SimpleNamespace(status_code=200, json=lambda: turn_responses[idx])

    monkeypatch.setenv("GEMINI_API_KEY", "test-mock-gemini-key")
    monkeypatch.setattr(builtins, "__import__", fake_import)
    monkeypatch.setattr(svc.requests, "post", fake_post)

    res = client.post(
        "/api/v1/bo-sung/ai-agent/chay",
        json={
            "yeu_cau": "Phân tích và lập phiếu bổ sung cho Robusta (#1).",
            "ma_nguyen_lieu": 1,
            "tao_phieu_de_xuat": True,
        },
        headers=manager_headers,
    )
    assert res.status_code == 200
    data = res.json()
    assert data["che_do_agent"] == "GEMINI_CLOUD_FUNCTION_CALLING"
    assert data["da_ket_noi_gemini_cloud"] is True
    assert data["so_buoc_suy_luan"] == 4
    assert data["ma_phieu_de_xuat"] is not None
    # Tool 1 trong Cloud mode vẫn lọc đúng phạm vi 1 nguyên liệu (#1)
    assert "1 nguyên liệu trong phạm vi" in data["danh_sach_tool_da_goi"][0]["tom_tat_ket_qua"]

    # Kiểm thử fallback mượt mà khi Gemini Cloud gặp lỗi mạng/503 -> KHÔNG lỗi 500
    def failing_post(url, headers=None, json=None, timeout=15):
        raise RuntimeError("Simulated Gemini Cloud timeout")

    monkeypatch.setattr(svc.requests, "post", failing_post)
    fallback_res = client.post(
        "/api/v1/bo-sung/ai-agent/chay",
        json={"yeu_cau": "Quét kho khi mất mạng Gemini.", "tao_phieu_de_xuat": False},
        headers=manager_headers,
    )
    assert fallback_res.status_code == 200
    fb = fallback_res.json()
    assert fb["che_do_agent"] == "HYBRID_MULTI_MODEL_ORCHESTRATOR"
    assert fb["da_ket_noi_gemini_cloud"] is False


def test_week10_post_receive_rop_clears_and_pending_order_awareness(
    client, test_db_session_factory, manager_headers, warehouse_headers
):
    # 1. Lấy nguyên liệu đang thiếu dưới ROP (#1 Robusta)
    need_before = client.get("/api/v1/bo-sung/ke-hoach", params={"chi_lay_can_dat": True}).json()
    target = need_before[0]
    ing_id = target["ma_nguyen_lieu"]

    # 2. Chạy AI Agent tạo phiếu -> Duyệt -> Sinh đơn đang giao (DA_GUI_NCC)
    agent_res = client.post(
        "/api/v1/bo-sung/ai-agent/chay",
        json={"yeu_cau": "Lập phiếu bổ sung cho mặt hàng thiếu.", "ma_nguyen_lieu": ing_id, "tao_phieu_de_xuat": True},
        headers=manager_headers,
    ).json()
    pid = agent_res["ma_phieu_de_xuat"]

    assert client.post(
        f"/api/v1/proposals/{pid}/action",
        json={"hanh_dong": "APPROVE", "y_kien": "Duyệt để kiểm thử đơn đang giao."},
        headers=manager_headers,
    ).status_code == 200

    # 3. Khi đơn đang giao (chưa nhận kho), Tool 1 phải cảnh báo có hàng đang về (`so_luong_dang_giao_ncc > 0`)
    db = test_db_session_factory()
    try:
        cb = tool_lay_danh_sach_canh_bao_ton_kho(db, chi_lay_can_dat=True, ma_nguyen_lieu_loc=ing_id)
        item_cb = cb["danh_sach_nguyen_lieu"][0]
        assert item_cb["so_luong_dang_giao_ncc"] > 0
        assert item_cb["canh_bao_trung_don"] is not None
    finally:
        db.close()

    # 4. Kho nhận hàng nguyên tử -> tồn kho tăng vượt ROP -> kế hoạch bổ sung tự gỡ cờ `can_dat_hang`
    orders = client.get(f"/api/v1/proposals/{pid}/orders").json()
    assert len(orders) == 1
    assert client.post(
        f"/api/v1/proposals/orders/{orders[0]['ma_don_mua']}/receive",
        json={"ghi_chu": "Đã nhập kho đầy đủ"},
        headers=warehouse_headers,
    ).status_code == 200

    need_after = client.get("/api/v1/bo-sung/ke-hoach", params={"chi_lay_can_dat": True}).json()
    need_ids_after = {x["ma_nguyen_lieu"] for x in need_after}
    assert ing_id not in need_ids_after


def test_week11_forecast_freshness_auto_refresh_and_mcdm_sensitivity(
    client, test_db_session_factory, manager_headers
):
    # 1. Mô phỏng dữ liệu dự báo ML bị quá hạn (dời toàn bộ ngày dự báo lùi 30 ngày)
    db = test_db_session_factory()
    try:
        for row in db.query(DemandForecast).all():
            row.ngay_du_bao = row.ngay_du_bao - timedelta(days=30)
        db.commit()

        stale = kiem_tra_va_lam_moi_du_bao_ai(db, tu_dong_huan_luyen_lai=False)
        assert stale["can_lam_moi"] is True
        assert stale["so_nguyen_lieu_du_bao_tuoi"] == 0
    finally:
        db.close()

    # 2. Kích hoạt tác vụ bảo trì Tuần 11 -> tự động làm mới dự báo ML cho 15/15 nguyên liệu
    maint_res = client.post("/api/v1/system/run-maintenance", headers=manager_headers)
    assert maint_res.status_code == 200
    summary = maint_res.json()["summary"]
    assert summary["du_bao_ai_da_lam_moi"] is True
    assert summary["du_bao_ai_tuoi"] == 15

    # Dashboard không rơi về "Ước tính tạm" sau khi làm mới
    dash_fc = client.get("/api/v1/dashboard/forecast-summary").json()
    assert len(dash_fc) > 0
    assert all(not item["la_du_lieu_uoc_tinh"] for item in dash_fc)

    # 3. Kiểm định phân tích độ nhạy trọng số MCDM (3 kịch bản × 15 nguyên liệu)
    db = test_db_session_factory()
    try:
        sens_rows = phan_tich_do_nhay_mcdm(db)
        assert len(sens_rows) == 15
        for r in sens_rows:
            assert 0 < r["diem_can_bang"] <= 100
            assert 0 < r["diem_uu_tien_gia"] <= 100
            assert 0 < r["diem_uu_tien_giao_nhanh"] <= 100
    finally:
        db.close()


def test_week12_ml_forecast_quality_gate_all_15_ingredients(client):
    overview = client.get("/api/v1/du-bao-ai/tong-quan")
    assert overview.status_code == 200
    ov = overview.json()

    run = ov["lan_huan_luyen"]
    assert run["so_nguyen_lieu"] == 15
    assert run["ml_mape_tb"] < 10.0
    assert run["ml_mape_tb"] < run["baseline_mape_tb"]
    assert run["muc_giam_sai_so_mape_pct"] >= 50.0
    assert len(ov["bang_xep_hang_mo_hinh"]) == 5

    # Kiểm tra toàn bộ 15 nguyên liệu × 7 ngày có khoảng tin cậy 95% hợp lệ
    forecasts = client.get("/api/v1/du-bao-ai/du-bao-7-ngay").json()
    assert len(forecasts) == 15
    for item in forecasts:
        assert len(item["du_bao_chi_tiet"]) == 7
        for pt in item["du_bao_chi_tiet"]:
            assert 0 <= pt["can_duoi_95"] <= pt["so_luong_du_bao"] <= pt["can_tren_95"]
