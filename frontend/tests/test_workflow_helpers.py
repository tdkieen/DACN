"""Tuần 12 · Kiểm thử tự động các hàm xử lý dữ liệu của Frontend (không cần bật Backend).

Chạy:  cd frontend && python -m pytest -q tests
"""

from datetime import datetime, timedelta

from frontend import agent as ag
from frontend import orders as od
from frontend.permissions import CAN_APPROVE, CAN_RECEIVE, CAN_RUN_AGENT, PAGE_ACCESS


# ---------- Tuần 8 + 10: đơn mua hàng ----------

PROPOSALS = [{
    "ma_phieu_de_xuat": 7,
    "ngay_tao": "2026-11-30T09:00:00",
    "details": [
        {"ma_nguyen_lieu": 1, "ten_nguyen_lieu": "Robusta", "don_vi_tinh": "kg", "ma_nha_cung_cap": 2, "so_luong_de_xuat": 10, "don_gia_du_kien": 150000},
        {"ma_nguyen_lieu": 3, "ten_nguyen_lieu": "Sữa tươi", "don_vi_tinh": "hộp", "ma_nha_cung_cap": 5, "so_luong_de_xuat": 24, "don_gia_du_kien": 33000},
    ],
}]


def test_order_code_and_batch_ref():
    assert od.order_code(3) == "DMH-0003"
    assert od.batch_ref(3, 12) == "DMH-0003-NL12"


def test_received_ids_from_batch_refs():
    batches = [{"ma_lo_nha_cung_cap": "DMH-0003-NL12"}, {"ma_lo_nha_cung_cap": "LOT-A"}, {"ma_lo_nha_cung_cap": None}, {"ma_lo_nha_cung_cap": "DMH-xx"}]
    assert od.received_order_ids(batches) == {3}


def test_order_lines_only_same_supplier():
    lines = od.order_lines({"ma_phieu_de_xuat": 7, "ma_nha_cung_cap": 5}, PROPOSALS)
    assert [l["ten"] for l in lines] == ["Sữa tươi"]
    assert lines[0]["total_fmt"] == "792.000 ₫"


def test_status_overdue_received_and_cancelled():
    now = datetime(2026, 12, 5)
    late = {"ma_don_mua": 1, "trang_thai": "DA_GUI_NCC", "ngay_giao_du_kien": "2026-12-01T00:00:00"}
    assert od.status_key(late, set(), now) == "QUA_HAN"
    assert od.status_key(late, {1}, now) == "HOAN_THANH"
    assert od.status_key({**late, "trang_thai": "HUY"}, {1}, now) == "HUY"
    future = {**late, "ngay_giao_du_kien": (now + timedelta(days=2)).isoformat()}
    assert od.status_key(future, set(), now) == "DA_GUI_NCC"


def test_enrich_order_links_proposal():
    row = od.enrich_order({"ma_don_mua": 2, "ma_phieu_de_xuat": 7, "ma_nha_cung_cap": 2, "tong_tien": 1500000}, PROPOSALS, set())
    assert row["proposal_code"] == "DX-3011-007"
    assert row["can_receive"] is True
    assert od.matches_filter(row, "CHO_GIAO")


def test_receive_payloads_validation():
    lines = od.order_lines({"ma_phieu_de_xuat": 7, "ma_nha_cung_cap": 2}, PROPOSALS)
    payloads, errors = od.receive_payloads(2, lines, {"1": "9,5"}, {"1": "2027-01-31"})
    assert errors == []
    assert payloads[0]["so_luong_nhap"] == 9.5
    assert payloads[0]["ma_lo_nha_cung_cap"] == "DMH-0002-NL1"
    assert payloads[0]["han_su_dung"] == "2027-01-31"

    _, errors = od.receive_payloads(2, lines, {"1": "abc"}, {})
    assert errors and "không hợp lệ" in errors[0]
    _, errors = od.receive_payloads(2, lines, {"1": "-1"}, {})
    assert errors and "âm" in errors[0]
    _, errors = od.receive_payloads(2, lines, {"1": "0"}, {})
    assert errors and "Chưa có mặt hàng" in errors[0]
    _, errors = od.receive_payloads(2, lines, {"1": "1"}, {"1": "31/01/2027"})
    assert errors and "YYYY-MM-DD" in errors[0]


# ---------- Tuần 9: AI Agent ----------

def test_normalize_result_sorts_steps_and_flags_write_tool():
    data = {
        "ma_nhat_ky": 4, "thoi_gian": "2026-11-30T10:00:00", "che_do_agent": "HYBRID_MULTI_MODEL_ORCHESTRATOR",
        "mo_hinh_llm": "gemini-3.8-flash", "da_ket_noi_gemini_cloud": False, "cac_mo_hinh_ket_hop": ["A", "B"],
        "so_buoc_suy_luan": 2,
        "danh_sach_tool_da_goi": [
            {"buoc": 2, "ten_tool": "tao_phieu_de_xuat_mua", "mo_hinh_con": "x", "tham_so": {"n": 1}, "tom_tat_ket_qua": "ok"},
            {"buoc": 1, "ten_tool": "lay_du_bao_nhu_cau", "mo_hinh_con": "y", "tham_so": {}, "tom_tat_ket_qua": "ok"},
        ],
        "ma_phieu_de_xuat": 9, "tong_tien_de_xuat": 1250000, "so_mat_hang_de_xuat": 2, "phan_hoi_agent": "xong", "thoi_gian_xu_ly_giay": 1.25,
    }
    r = ag.normalize_result(data)
    assert [s["buoc"] for s in r["steps"]] == [1, 2]
    assert r["steps"][1]["is_write"] is True
    assert r["proposal_code"] == "DX-3011-009"
    assert r["total_fmt"] == "1.250.000 ₫"
    assert r["mode_tone"] == "info"
    assert ag.normalize_result({**data, "da_ket_noi_gemini_cloud": True})["mode_tone"] == "success"


def test_normalize_arch_parses_numbered_tools():
    a = ag.normalize_arch({"danh_sach_4_tools_an_toan": ["1. lay_du_bao_nhu_cau(ma_nguyen_lieu) -> Đọc dự báo"], "cac_mo_hinh_ket_hop": [{"trang_thai_hoat_dong": "ACTIVE"}]})
    assert a["tools"][0]["name"] == "lay_du_bao_nhu_cau"
    assert a["tools"][0]["desc"] == "Đọc dự báo"
    assert a["layers"][0]["status"] == "Đang hoạt động"


def test_mock_data_is_well_formed():
    assert ag.normalize_result(ag.MOCK_RESULT)["steps"]
    assert ag.normalize_arch(ag.MOCK_ARCH)["tools"]
    assert od.MOCK_ORDERS and od.MOCK_PROPOSALS


def test_no_ordering_tool_exposed_to_agent():
    """Ràng buộc bắt buộc: Agent không có tool đặt hàng / thanh toán."""
    for name in ag.TOOL_INFO:
        assert "dat_hang" not in name and "thanh_toan" not in name


# ---------- Phân quyền ----------

def test_permissions_for_new_pages():
    assert PAGE_ACCESS["/orders"] == {"QUAN_LY", "NHAN_VIEN_KHO", "ADMIN"}
    assert "NHAN_VIEN_KHO" not in PAGE_ACCESS["/ai-agent"]
    assert CAN_APPROVE == {"QUAN_LY"}
    assert "ADMIN" not in CAN_RECEIVE and "NHAN_VIEN_KHO" in CAN_RECEIVE
    assert CAN_RUN_AGENT == {"QUAN_LY"}


# ---------- Từ điển thuật ngữ tooltip ----------

def test_glossary_covers_required_terms_with_examples():
    from frontend import glossary as gl

    required_keys = {
        "rop", "safety_stock", "ton_toi_da", "mcdm", "moq",
        "lead_time", "fefo", "gia_von", "uoc_luong", "che_do_ket_hop", "bom", "pos",
    }
    assert required_keys.issubset(gl.GLOSSARY.keys())
    for key in required_keys:
        lbl, desc = gl.GLOSSARY[key]
        assert lbl.strip(), f"Thiếu nhãn hiển thị cho {key}"
        assert desc.strip(), f"Thiếu câu giải thích cho {key}"
        assert "Ví dụ:" in desc, f"Giải thích cho {key} cần kèm ví dụ cụ thể"

