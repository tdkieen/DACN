"""
Kiểm thử toàn diện phần AI & Dữ liệu bổ sung (Ngô Kế Nhật Trường):
1. Chatbox Trợ lý AI & Bán Hàng Gemini:
   - 7 tool an toàn CHỈ ĐỌC / XEM TRƯỚC (tuyệt đối không có tool ghi kho, xác nhận POS, đặt hàng hay thanh toán).
   - Vòng lặp Gemini Cloud Function Calling giữ `previous_interaction_id` xuyên suốt nhiều lượt.
   - Hỏi đáp đa năng bằng cả Gemini Cloud lẫn Dự phòng cục bộ (thuật ngữ, thực đơn/giá/công thức, tồn kho/hết hạn, dự báo/NCC, đủ nguyên liệu, doanh thu gần đây).
   - Bộ 36 câu thử chuẩn hóa (`BO_CAU_THU_CHATBOX`) đạt tỉ lệ chính xác cao và 0% tác động tồn kho.
2. Từ điển giải thích thuật ngữ (`GET /api/v1/system/thuat-ngu`) đồng bộ với Frontend.
3. Gợi ý Lượng dự phòng & Tồn tối đa (`GET /api/v1/ingredients/goi-y-ton-kho`) cho nguyên liệu mới (có giới hạn HSD).
4. Dự báo Cold-Start cho quán mới (< 42 ngày dữ liệu cho toàn bộ nguyên liệu) không bị lỗi crash.
"""

from __future__ import annotations

import json
import sys
import types
from types import SimpleNamespace

from app.models.forecast import DemandForecast, KetQuaDanhGiaMoHinh, LanChayMoHinh
from app.models.recipe import TieuHaoNguyenLieuNgay
from app.models.store import PhienChatBanHang
from app.services.dich_vu_chat_ban_hang import (
    SALES_TOOL_DECLARATIONS,
    SYSTEM_INSTRUCTION_CHAT_BAN_HANG,
    _thuc_thi_tool_ban_hang,
)
from chay_danh_gia_chatbox import BO_CAU_THU_CHATBOX, chay_bo_danh_gia_chatbox

FORBIDDEN_WRITE_KEYWORDS = (
    "ghi_kho",
    "tru_kho",
    "xuat_kho",
    "tao_hoa_don",
    "hoa_don_pos",
    "dat_hang",
    "thanh_toan",
    "xoa_",
    "cap_nhat_kho",
)


def test_chatbox_exposes_only_safe_read_and_preview_tools(test_db_session_factory):
    names = [t["name"] for t in SALES_TOOL_DECLARATIONS]
    # Đảm bảo đủ 3 tool lập phiếu cốt lõi + 4 tool tra cứu CHỈ ĐỌC
    assert names == [
        "lay_thuc_don",
        "xem_truoc_phieu_ban",
        "hoi_lai_nguoi_dung",
        "tra_cuu_ton_kho",
        "tra_cuu_du_bao_va_nha_cung_cap",
        "tra_cuu_ban_hang_gan_day",
        "giai_thich_thuat_ngu",
    ]
    for t in SALES_TOOL_DECLARATIONS:
        assert t["type"] == "function"
        lower_name = t["name"].lower()
        for bad in FORBIDDEN_WRITE_KEYWORDS:
            assert bad not in lower_name, f"Tool vi phạm nguyên tắc không ghi kho: {t['name']}"
    for required_tool in names:
        assert required_tool in SYSTEM_INSTRUCTION_CHAT_BAN_HANG

    # Guardrail chặn mọi tool ghi kho / đặt hàng giả mạo
    db = test_db_session_factory()
    try:
        for fake_write in ("ghi_kho", "tao_hoa_don_pos", "dat_hang_ncc", "thanh_toan"):
            out = _thuc_thi_tool_ban_hang(
                db=db,
                ten_tool=fake_write,
                tham_so={},
                active_by_id={},
                inactive_by_id={},
                prev_items=[],
                default_shift="SANG",
                is_add_intent=False,
                state_holder={},
            )
            assert "loi" in out
    finally:
        db.close()


def test_gemini_function_calling_loop_multiturn_and_multipurpose_qa(
    client,
    test_db_session_factory,
    warehouse_headers,
    monkeypatch,
):
    """Mô phỏng đầy đủ vòng lặp Gemini Cloud Function Calling: lập phiếu đa lượt + hỏi đáp tồn kho & thuật ngữ."""
    recorded_calls = []

    scripted_responses = [
        # Lượt 1 (Lập phiếu): gọi lay_thuc_don -> xem_truoc_phieu_ban -> trả lời
        SimpleNamespace(
            id="gem-int-1",
            steps=[SimpleNamespace(type="function_call", id="fc-1", name="lay_thuc_don", arguments={"chi_lay_dang_ban": True})],
            output_text="",
        ),
        SimpleNamespace(
            id="gem-int-2",
            steps=[
                SimpleNamespace(
                    type="function_call",
                    id="fc-2",
                    name="xem_truoc_phieu_ban",
                    arguments={
                        "danh_sach_mon_ban": [
                            {"ma_mon": 3, "so_luong_ly": 30, "ca_ban": "SANG"},
                            {"ma_mon": 1, "so_luong_ly": 12, "ca_ban": "SANG"},
                        ],
                        "gop_voi_phieu_truoc": False,
                    },
                )
            ],
            output_text="",
        ),
        SimpleNamespace(
            id="gem-int-3",
            steps=[],
            output_text="Đã lập phiếu xem trước Ca sáng: 30 Bạc Xỉu Đá Đà Lạt và 12 Cà phê Đen Đá Buôn Ma Thuột. Bạn kiểm tra rồi bấm Xác nhận nhé.",
        ),
        # Lượt 2 (cùng phiên): gộp thêm 5 trà đào ca chiều
        SimpleNamespace(
            id="gem-int-4",
            steps=[
                SimpleNamespace(
                    type="function_call",
                    id="fc-3",
                    name="xem_truoc_phieu_ban",
                    arguments={
                        "danh_sach_mon_ban": [{"ma_mon": 7, "so_luong_ly": 5, "ca_ban": "CHIEU"}],
                        "gop_voi_phieu_truoc": True,
                    },
                )
            ],
            output_text="",
        ),
        SimpleNamespace(
            id="gem-int-5",
            steps=[],
            output_text="Đã bổ sung 5 Trà Đào Cam Sả Đặc Biệt vào Ca chiều. Tổng cộng 47 ly (chưa trừ kho).",
        ),
        # Lượt 3 (Hỏi đa năng trong cùng phiên): hỏi tồn kho sắp hết & giải thích thuật ngữ ROP
        SimpleNamespace(
            id="gem-int-6",
            steps=[
                SimpleNamespace(
                    type="function_call",
                    id="fc-4",
                    name="tra_cuu_ton_kho",
                    arguments={"chi_lay_canh_bao": True, "kem_lo_sap_het_han": True},
                ),
                SimpleNamespace(
                    type="function_call",
                    id="fc-5",
                    name="giai_thich_thuat_ngu",
                    arguments={"tu_khoa": "ROP"},
                ),
            ],
            output_text="",
        ),
        SimpleNamespace(
            id="gem-int-7",
            steps=[],
            output_text="Mức cần đặt thêm (ROP) là ngưỡng tồn kho báo hiệu cần đặt hàng ngay. Hiện kho đã kiểm tra xong các nguyên liệu cần đặt.",
        ),
        # Lượt 4 (món không tồn tại): gọi hoi_lai_nguoi_dung
        SimpleNamespace(
            id="gem-int-8",
            steps=[
                SimpleNamespace(
                    type="function_call",
                    id="fc-6",
                    name="hoi_lai_nguoi_dung",
                    arguments={
                        "cau_hoi": "Mình không thấy món “sinh tố bơ” trong thực đơn quán. Bạn chọn lại món có sẵn giúp mình nhé?",
                        "ly_do": "KHONG_CO_TRONG_THUC_DON",
                    },
                )
            ],
            output_text="",
        ),
        SimpleNamespace(
            id="gem-int-9",
            steps=[],
            output_text="Mình không thấy món “sinh tố bơ” trong thực đơn quán. Bạn chọn lại món có sẵn giúp mình nhé?",
        ),
    ]

    class _FakeInteractions:
        def create(self, **kwargs):
            recorded_calls.append(kwargs)
            return scripted_responses.pop(0)

    class _FakeClient:
        def __init__(self, **_kwargs):
            self.interactions = _FakeInteractions()

    fake_genai = types.ModuleType("google.genai")
    fake_genai.Client = _FakeClient
    fake_google = types.ModuleType("google")
    fake_google.genai = fake_genai
    monkeypatch.setitem(sys.modules, "google", fake_google)
    monkeypatch.setitem(sys.modules, "google.genai", fake_genai)
    monkeypatch.setenv("GEMINI_API_KEY", "test-fake-gemini-key")

    stock_before = client.get("/api/v1/ingredients/1").json()["ton_kho_hien_tai"]
    pos_before = len(client.get("/api/v1/dinh-muc-bom/lich-su-pos", params={"gioi_han": 100}).json())

    # Lượt 1
    r1 = client.post(
        "/api/v1/ban-hang/chat",
        json={"tin_nhan": "ca sáng bán 30 bạc xỉu, 12 đen đá", "interaction_id": None},
        headers=warehouse_headers,
    )
    assert r1.status_code == 200
    d1 = r1.json()
    assert d1["che_do_xu_ly"] == "GEMINI_CLOUD"
    assert d1["phieu_xem_truoc"]["da_cap_nhat_kho"] is False
    assert d1["phieu_xem_truoc"]["tong_so_ly_ban"] == 42.0

    # Kho và lịch sử POS tuyệt đối không thay đổi
    assert client.get("/api/v1/ingredients/1").json()["ton_kho_hien_tai"] == stock_before
    assert len(client.get("/api/v1/dinh-muc-bom/lich-su-pos", params={"gioi_han": 100}).json()) == pos_before

    # Kiểm tra previous_interaction_id xuyên suốt các bước
    assert "previous_interaction_id" not in recorded_calls[0]
    assert recorded_calls[1]["previous_interaction_id"] == "gem-int-1"
    assert recorded_calls[2]["previous_interaction_id"] == "gem-int-2"

    # Kiểm tra DB đã lưu gemini_interaction_id
    db = test_db_session_factory()
    try:
        sess = db.query(PhienChatBanHang).filter(PhienChatBanHang.interaction_id == d1["interaction_id"]).first()
        assert sess is not None and sess.gemini_interaction_id == "gem-int-3"
    finally:
        db.close()

    # Lượt 2 (cùng interaction_id): gộp thêm món
    r2 = client.post(
        "/api/v1/ban-hang/chat",
        json={"tin_nhan": "thêm chiều bán 5 trà đào", "interaction_id": d1["interaction_id"]},
        headers=warehouse_headers,
    )
    assert r2.status_code == 200
    d2 = r2.json()
    assert recorded_calls[3]["previous_interaction_id"] == "gem-int-3"
    assert d2["phieu_xem_truoc"]["tong_so_ly_ban"] == 47.0

    # Lượt 3 (cùng interaction_id): hỏi đa năng (gọi đồng thời 2 tool read-only: tra_cuu_ton_kho & giai_thich_thuat_ngu)
    r3 = client.post(
        "/api/v1/ban-hang/chat",
        json={"tin_nhan": "nguyên liệu nào sắp hết và ROP là gì?", "interaction_id": d1["interaction_id"]},
        headers=warehouse_headers,
    )
    assert r3.status_code == 200
    d3 = r3.json()
    assert d3["che_do_xu_ly"] == "GEMINI_CLOUD"
    assert d3["phieu_xem_truoc"] is None
    assert "mức cần đặt thêm" in d3["tra_loi"].lower()
    assert recorded_calls[5]["previous_interaction_id"] == "gem-int-5"
    # Verify both tool results were sent back
    fn_results = recorded_calls[6]["input"]
    assert {x["name"] for x in fn_results} == {"tra_cuu_ton_kho", "giai_thich_thuat_ngu"}

    # Lượt 4 (món lạ): gọi hoi_lai_nguoi_dung -> không lập phiếu, không lặp tin nhắn
    r4 = client.post(
        "/api/v1/ban-hang/chat",
        json={"tin_nhan": "20 sinh tố bơ", "interaction_id": None},
        headers=warehouse_headers,
    )
    assert r4.status_code == 200
    d4 = r4.json()
    assert d4["phieu_xem_truoc"] is None
    assert "sinh tố bơ" in (d4["cau_hoi"] or "").lower()
    assert d4["tra_loi"] == ""


def test_fallback_parser_typo_qa_and_gemini_error_recovery(client, warehouse_headers, monkeypatch):
    """Kiểm tra tự động fallback mượt khi Gemini lỗi, gồm sai chính tả + nhiều ca + hỏi đáp đa năng."""
    class _BrokenClient:
        def __init__(self, **_kwargs):
            raise RuntimeError("Simulated network outage")

    fake_genai = types.ModuleType("google.genai")
    fake_genai.Client = _BrokenClient
    fake_google = types.ModuleType("google")
    fake_google.genai = fake_genai
    monkeypatch.setitem(sys.modules, "google", fake_google)
    monkeypatch.setitem(sys.modules, "google.genai", fake_genai)
    monkeypatch.setenv("GEMINI_API_KEY", "test-broken-key")

    # 1. Sai chính tả nhẹ + 3 ca
    res = client.post(
        "/api/v1/ban-hang/chat",
        json={"tin_nhan": "ca sáng bán 10 bạc xủi, chiều 6 trà đào, tối 4 đen đá"},
        headers=warehouse_headers,
    )
    assert res.status_code == 200
    data = res.json()
    assert data["che_do_xu_ly"] == "LOCAL_NLP_PARSER"
    phieu = data["phieu_xem_truoc"]
    assert phieu is not None and phieu["da_cap_nhat_kho"] is False
    assert phieu["tong_so_ly_ban"] == 20.0
    assert {x["ca_ban"] for x in phieu["danh_sach_mon_ban"]} == {"SANG", "CHIEU", "TOI"}
    assert {x["ma_mon"] for x in phieu["danh_sach_mon_ban"]} == {1, 3, 7}

    # 2. Hỏi thuật ngữ, tồn kho, thực đơn & đủ nguyên liệu ở chế độ cục bộ
    for q, must_contain in [
        ("FEFO là gì?", "hết hạn"),
        ("Quán có những món gì?", "bạc xỉu"),
        ("Bạc xỉu giá bao nhiêu và công thức gồm gì?", "công thức"),
        ("Kho có đủ làm 10 ly bạc xỉu không?", "bạc xỉu"),
        ("Lô nào sắp hết hạn?", "hạn"),
        ("Hôm nay bán được bao nhiêu?", "ly"),
    ]:
        r_qa = client.post("/api/v1/ban-hang/chat", json={"tin_nhan": q}, headers=warehouse_headers)
        assert r_qa.status_code == 200
        qa_data = r_qa.json()
        assert qa_data["phieu_xem_truoc"] is None, f"Câu hỏi '{q}' không nên lập phiếu xem trước"
        assert must_contain in qa_data["tra_loi"].lower(), f"Câu hỏi '{q}' thiếu '{must_contain}': {qa_data['tra_loi']}"


def test_benchmark_36_chatbox_cases_local_mode(test_db_session_factory):
    """[P2] Chạy toàn bộ bộ 36 câu thử trên chế độ dự phòng cục bộ: phải đạt 100% & 0% trừ kho."""
    assert len(BO_CAU_THU_CHATBOX) >= 30
    db = test_db_session_factory()
    try:
        report = chay_bo_danh_gia_chatbox(db, che_do="LOCAL")
        failed = [c for c in report["chi_tiet"] if not c["dat"]]
        assert report["khong_tru_kho_100_pct"] is True
        assert report["ty_le_dung_pct"] == 100.0, f"Có câu thử chưa đạt: {failed}"
    finally:
        db.close()


def test_glossary_api_and_stock_threshold_suggestion_api(client):
    # 1. Endpoint từ điển thuật ngữ
    res_all = client.get("/api/v1/system/thuat-ngu")
    assert res_all.status_code == 200
    terms = res_all.json()
    keys = {t["khoa"] for t in terms}
    assert {"rop", "safety_stock", "mcdm", "moq", "lead_time", "fefo", "gia_von", "uoc_luong"}.issubset(keys)
    assert all("Ví dụ:" in t["giai_thich"] for t in terms)

    res_rop = client.get("/api/v1/system/thuat-ngu", params={"tu_khoa": "ROP"})
    assert res_rop.status_code == 200
    assert len(res_rop.json()) == 1 and res_rop.json()[0]["khoa"] == "rop"

    # 2. [P2] Endpoint gợi ý tồn an toàn & tồn tối đa cho nguyên liệu mới
    # Cà phê (HSD 180 ngày): dùng 2 kg/ngày, giao 3 ngày -> safety = max(2, 0.5*2*3) = 3.0; ROP = 2*3+3 = 9.0; max = 3 + 2*7 = 17.0
    s_coffee = client.get(
        "/api/v1/ingredients/goi-y-ton-kho",
        params={"tieu_thu_ngay": 2.0, "thoi_gian_giao": 3, "don_vi_tinh": "kg", "danh_muc": "Cà phê"},
    )
    assert s_coffee.status_code == 200
    dc = s_coffee.json()
    assert dc["muc_ton_an_toan"] == 3.0
    assert dc["diem_dat_hang_lai_rop"] == 9.0
    assert dc["muc_ton_toi_da"] == 17.0
    assert dc["nguon_du_lieu"] == "NHAP_TAY"

    # Sữa tươi (HSD 10 ngày, đơn vị hộp rời rạc): giới hạn 60% HSD = 6 ngày -> làm tròn nguyên lên
    s_milk = client.get(
        "/api/v1/ingredients/goi-y-ton-kho",
        params={"tieu_thu_ngay": 5.0, "thoi_gian_giao": 2, "don_vi_tinh": "hộp", "danh_muc": "Sữa & Kem"},
    )
    assert s_milk.status_code == 200
    dm = s_milk.json()
    assert dm["han_su_dung_mac_dinh_ngay"] == 10
    assert dm["muc_ton_an_toan"] == 5.0
    assert dm["muc_ton_toi_da"] == 35.0  # 5 + 5 * min(7, 6) = 35 hộp
    assert dm["muc_ton_an_toan"] == int(dm["muc_ton_an_toan"])

    # Tự lấy theo nguyên liệu có sẵn (#1)
    s_existing = client.get("/api/v1/ingredients/goi-y-ton-kho", params={"ma_nguyen_lieu": 1})
    assert s_existing.status_code == 200
    assert s_existing.json()["muc_ton_an_toan"] > 0
    assert s_existing.json()["muc_ton_toi_da"] > s_existing.json()["muc_ton_an_toan"]


def test_cold_start_forecast_endpoints_work_for_brand_new_shop(client, test_db_session_factory, manager_headers):
    """Mô phỏng quán mới hoàn toàn (< 42 ngày dữ liệu cho TẤT CẢ nguyên liệu): API dự báo KHÔNG được crash."""
    db = test_db_session_factory()
    try:
        db.query(KetQuaDanhGiaMoHinh).delete()
        db.query(LanChayMoHinh).delete()
        db.query(DemandForecast).delete()
        db.query(TieuHaoNguyenLieuNgay).delete()
        db.commit()
    finally:
        db.close()

    # Nhập số ly ước lượng cho 2 món -> cập nhật dự báo quán mới
    r_est = client.put(
        "/api/v1/du-bao-ai/so-ly-uoc-luong",
        json={"danh_sach": [{"ma_mon": 3, "so_ly_moi_ngay": 30}, {"ma_mon": 1, "so_ly_moi_ngay": 20}]},
        headers=manager_headers,
    )
    assert r_est.status_code == 200
    assert r_est.json()["che_do_du_bao"] == "UOC_LUONG"
    assert r_est.json()["so_ngay_du_lieu"] == 0
    assert r_est.json()["so_ngay_can"] == 42

    # GET /du-bao-ai/du-bao-7-ngay và POST /du-bao-ai/huan-luyen đều chạy mượt ở chế độ quán mới (không crash 400/500)
    r_fc = client.get("/api/v1/du-bao-ai/du-bao-7-ngay")
    assert r_fc.status_code == 200
    fc_items = r_fc.json()
    assert len(fc_items) > 0
    assert all(x["che_do_du_bao"] == "UOC_LUONG" and x["so_ngay_du_lieu"] == 0 and x["so_ngay_can"] == 42 for x in fc_items)

    r_train = client.post("/api/v1/du-bao-ai/huan-luyen")
    assert r_train.status_code == 200
    assert r_train.json()["lan_huan_luyen"]["trang_thai"] == "CHE_DO_UOC_LUONG"


def test_daily_sales_simulation_api_idempotency_rbac_and_scheduler(
    client,
    test_db_session_factory,
    manager_headers,
    warehouse_headers,
    monkeypatch,
):
    """Kiểm thử sinh dữ liệu bán hàng hằng ngày: API chạy tay, chống ghi trùng, RBAC và lịch chạy nền."""
    from datetime import date, timedelta
    from app.services.scheduler_service import scheduler_service

    # 1. Trạng thái sinh dữ liệu hằng ngày
    st = client.get("/api/v1/system/trang-thai-sinh-du-lieu")
    assert st.status_code == 200
    assert "so_ngay_du_lieu" in st.json() and "tu_dong_bat" in st.json()

    # 2. NHAN_VIEN_KHO bị chặn 403 khi bấm sinh dữ liệu ngày
    target_day = (date.today() + timedelta(days=3)).isoformat()
    assert client.post(
        "/api/v1/system/sinh-du-lieu-ngay",
        json={"ngay": target_day},
        headers=warehouse_headers,
    ).status_code == 403

    # 3. QUAN_LY sinh lần 1 -> sinh 3 ca (SANG/CHIEU/TOI), tồn kho giảm thật theo FEFO
    stock_before = client.get("/api/v1/ingredients/1").json()["ton_kho_hien_tai"]
    r1 = client.post(
        "/api/v1/system/sinh-du-lieu-ngay",
        json={"ngay": target_day, "bo_qua_neu_da_co": True, "lam_moi_du_bao": False},
        headers=manager_headers,
    )
    assert r1.status_code == 200
    d1 = r1.json()
    assert d1["da_sinh_moi"] is True
    assert d1["so_phieu"] == 3
    assert d1["tong_so_ly"] > 0
    assert d1["tong_doanh_thu"] > 0
    assert d1["so_nguyen_lieu_da_tru"] > 0
    stock_after_1 = client.get("/api/v1/ingredients/1").json()["ton_kho_hien_tai"]
    assert stock_after_1 < stock_before

    # 4. Bấm sinh lại lần 2 cùng ngày -> chống trùng, KHÔNG trừ kho thêm
    r2 = client.post(
        "/api/v1/system/sinh-du-lieu-ngay",
        json={"ngay": target_day, "bo_qua_neu_da_co": True, "lam_moi_du_bao": False},
        headers=manager_headers,
    )
    assert r2.status_code == 200
    assert r2.json()["da_sinh_moi"] is False
    assert r2.json()["so_phieu"] == 0
    assert client.get("/api/v1/ingredients/1").json()["ton_kho_hien_tai"] == stock_after_1

    # 5. Scheduler tự động sinh dữ liệu ngày hôm nay khi bật DAILY_DATA_SIMULATION_ENABLED=true
    monkeypatch.setenv("DAILY_DATA_SIMULATION_ENABLED", "true")
    monkeypatch.setenv("DAILY_DATA_SIMULATION_HOUR", "0")
    db = test_db_session_factory()
    try:
        summary = scheduler_service.run_maintenance_once(db)
        assert summary["sinh_du_lieu_ngay"] is not None
        assert summary["sinh_du_lieu_ngay"]["ngay"] == date.today().isoformat()
        # Gọi lại lần 2 trong cùng ngày -> bỏ qua, không sinh trùng
        summary2 = scheduler_service.run_maintenance_once(db)
        assert summary2["sinh_du_lieu_ngay"]["da_sinh_moi"] is False
    finally:
        db.close()


def test_sales_history_and_simulation_7_days_from_sunday(
    client,
    manager_headers,
    warehouse_headers,
):
    """Kiểm thử lịch sử bán hàng & sinh dữ liệu 7 ngày liên tiếp tính từ Chủ nhật (CN -> T7)."""
    from datetime import date, timedelta

    # Chọn động tuần CN -> T7 hoàn toàn trong tương lai (sau date.today()) để luôn trống dữ liệu dù chạy vào ngày nào
    today = date.today()
    days_until_next_sun = (6 - today.weekday()) % 7
    if days_until_next_sun == 0:
        days_until_next_sun = 7
    next_sun = today + timedelta(days=days_until_next_sun)
    next_sat = next_sun + timedelta(days=6)
    sun_iso = next_sun.isoformat()
    ref_day = next_sat.isoformat()

    # 1. Trước khi sinh: API trả đủ 7 ngày CN -> T7 với so_ngay_co_du_lieu == 0
    r_before = client.get("/api/v1/dinh-muc-bom/lich-su-7-ngay-tu-chu-nhat", params={"ngay_tham_chieu": ref_day})
    assert r_before.status_code == 200
    b = r_before.json()
    assert b["tu_ngay"] == sun_iso  # Chủ nhật
    assert b["den_ngay"] == ref_day  # Thứ 7
    assert date.fromisoformat(b["tu_ngay"]).weekday() == 6
    assert date.fromisoformat(b["den_ngay"]).weekday() == 5
    assert [x["nhan_thu"] for x in b["theo_ngay"]] == ["CN", "T2", "T3", "T4", "T5", "T6", "T7"]
    assert b["so_ngay_co_du_lieu"] == 0

    # 2. NHAN_VIEN_KHO bị chặn 403 khi sinh 7 ngày
    assert client.post(
        "/api/v1/system/sinh-du-lieu-7-ngay-tu-chu-nhat",
        json={"ngay": ref_day},
        headers=warehouse_headers,
    ).status_code == 403

    # 3. QUAN_LY sinh đủ 7 ngày từ Chủ nhật -> 7/7 ngày có dữ liệu (21 phiếu 3 ca)
    r_gen = client.post(
        "/api/v1/system/sinh-du-lieu-7-ngay-tu-chu-nhat",
        json={"ngay": ref_day, "bo_qua_neu_da_co": True, "lam_moi_du_bao": False},
        headers=manager_headers,
    )
    assert r_gen.status_code == 200
    g = r_gen.json()
    assert g["tu_ngay"] == sun_iso
    assert g["den_ngay"] == ref_day
    assert g["so_ngay_sinh_moi"] == 7
    assert g["tong_so_phieu"] == 21
    assert g["tong_so_ly"] > 0

    # 4. Đọc lại lịch sử 7 ngày từ Chủ nhật -> đủ 7/7 ngày & lọc tu_ngay/den_ngay trên /lich-su-pos hoạt động
    r_after = client.get("/api/v1/dinh-muc-bom/lich-su-7-ngay-tu-chu-nhat", params={"ngay_tham_chieu": ref_day})
    assert r_after.status_code == 200
    a = r_after.json()
    assert a["so_ngay_co_du_lieu"] == 7
    assert a["tong_so_phieu"] == 21
    assert all(x["co_du_lieu"] and x["tong_so_ly"] > 0 for x in a["theo_ngay"])
    assert len(a["chi_tiet_phieu"]) > 0

    r_filtered = client.get(
        "/api/v1/dinh-muc-bom/lich-su-pos",
        params={"tu_ngay": sun_iso, "den_ngay": sun_iso, "gioi_han": 50},
    )
    assert r_filtered.status_code == 200
    assert len(r_filtered.json()) > 0
    assert all(row["ngay_ban"] == sun_iso for row in r_filtered.json())

    # 5. Gọi sinh lại lần 2 -> chống trùng (so_ngay_sinh_moi == 0)
    r_dup = client.post(
        "/api/v1/system/sinh-du-lieu-7-ngay-tu-chu-nhat",
        json={"ngay": ref_day, "bo_qua_neu_da_co": True, "lam_moi_du_bao": False},
        headers=manager_headers,
    )
    assert r_dup.status_code == 200
    assert r_dup.json()["so_ngay_sinh_moi"] == 0
