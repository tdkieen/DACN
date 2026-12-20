"""Kiểm thử hàm xử lý dữ liệu cho Cải thiện số 4 (độ chính xác dự báo) và số 7 (nhập / xuất Excel).

Chạy:  cd frontend && python -m pytest -q tests
"""

from frontend import glossary as gl
from frontend import insights as ins

ACCURACY_API = {
    "nguon": "KIEM_DINH_LUI",
    "nguon_mo_ta": "Kiểm định lùi",
    "tu_ngay": "2026-11-22",
    "den_ngay": "2026-12-19",
    "so_ngay_doi_chieu": 28,
    "so_nguyen_lieu": 2,
    "mape_tb": 6.09,
    "mape_cach_cu_tb": 16.64,
    "do_chinh_xac_pct": 93.9,
    "muc_giam_sai_so_pct": 63.4,
    "xep_loai": "Rất tốt",
    "tom_tat": "AI lệch 6,1%",
    "theo_ngay": [{"ngay": "2026-12-18", "nhan_ngay": "T6 18/12", "mape_ai": 5.55, "mape_cach_cu": 15.0}],
    "theo_nguyen_lieu": [
        {"ma_nguyen_lieu": 7, "ten_nguyen_lieu": "Siro Dâu", "don_vi_tinh": "chai", "phuong_phap": "HoltWinters_Seasonal",
         "mape": 8.4, "mape_cach_cu": 17.57, "do_chinh_xac_pct": 91.6, "xep_loai": "Rất tốt", "nhan_xet": "Sát thực tế",
         "tong_thuc_te": 40.5, "tong_du_bao": 41.25},
    ],
    "ma_nguyen_lieu_chi_tiet": 7,
    "chi_tiet": [{"ngay": "2026-12-18", "nhan_ngay": "T6 18/12", "thuc_te": 2.12, "du_bao_ai": 2.3121, "du_bao_cach_cu": 1.77}],
}


def test_vn_num():
    assert ins.vn_num(6.09) == "6,1"
    assert ins.vn_num(1250.5, 1) == "1.250,5"
    assert ins.vn_num(None) == "0"


def test_normalize_accuracy_full():
    a = ins.normalize_accuracy(ACCURACY_API)
    assert a["has_data"] is True
    assert a["accuracy_fmt"] == "93,9%"
    assert a["mape_fmt"] == "6,1%" and a["old_fmt"] == "16,6%" and a["gain_fmt"] == "63,4%"
    assert a["ai_better"] is True
    assert a["tone"] == "success"
    assert a["period"] == "22/11 – 19/12"
    assert a["source_label"] == "Kiểm định lùi"
    assert a["detail_id"] == "7"
    row = a["rows"][0]
    assert row["mape_fmt"] == "8,4%" and row["bar"] == 91.6 and row["tong_tt"] == "40,5 chai"
    assert a["daily"][0]["t"] == "T6 18/12" and a["daily"][0]["cu"] == 15.0
    assert a["detail"][0]["ai"] == 2.312


def test_normalize_accuracy_empty():
    a = ins.normalize_accuracy({"nguon": "CHUA_DU_DU_LIEU", "nguon_mo_ta": "Chưa có đủ số bán"})
    assert a["has_data"] is False
    assert a["accuracy_fmt"] == "—" and a["gain_fmt"] == "—"
    assert a["rows"] == [] and a["summary"] == "Chưa có đủ số bán"
    assert ins.normalize_accuracy(None)["source"] == "CHUA_DU_DU_LIEU"


def test_grade_tone():
    assert ins.grade_tone("Tốt") == "primary"
    assert ins.grade_tone("Chưa đạt") == "danger"
    assert ins.grade_tone("?") == "neutral"


def test_normalize_import_result_ok_and_error():
    ok = ins.normalize_import_result({
        "tong_dong": 2, "so_dong_hop_le": 2, "so_dong_loi": 0, "so_them_moi": 1, "so_cap_nhat": 1,
        "da_ghi": False, "thong_bao": "File hợp lệ", "cot_nhan_dien": ["Tên nguyên liệu", "Đơn vị tính"],
        "dong_mau": [
            {"dong": 2, "hanh_dong": "Thêm mới", "ten": "Đường", "don_vi": "kg", "ton": 20.5, "an_toan": 5, "toi_da": 50},
            {"dong": 3, "hanh_dong": "Thêm mới", "ngay": "18/12/2026", "ca": "Sáng", "ten": "Bạc xỉu", "so_ly": 30, "thanh_tien": 870000},
        ],
    })
    assert ok["ok"] and ok["can_confirm"] and not ok["saved"]
    assert ok["columns"] == "Tên nguyên liệu, Đơn vị tính"
    assert ok["preview"][0]["info"].startswith("Tồn 20,5 kg")
    assert ok["preview"][1]["info"] == "18/12/2026 · Sáng · 30 ly · 870.000 ₫"
    assert ok["preview"][0]["tone"] == "success"

    bad = ins.normalize_import_result({
        "so_dong_loi": 1, "so_them_moi": 1, "loi": [{"dong": 4, "cot": "Số ly", "noi_dung": "Số ly phải lớn hơn 0"}],
    })
    assert not bad["ok"] and not bad["can_confirm"]
    assert bad["errors"] == [{"dong": "4", "cot": "Số ly", "noi_dung": "Số ly phải lớn hơn 0"}]

    saved = ins.normalize_import_result({"so_them_moi": 2, "da_ghi": True})
    assert saved["saved"] and not saved["can_confirm"]


def test_filename_from_disposition():
    assert ins.filename_from_disposition("attachment; filename*=UTF-8''ton_kho_20261220.xlsx", "x.xlsx") == "ton_kho_20261220.xlsx"
    assert ins.filename_from_disposition('attachment; filename="bao_cao.xlsx"', "x.xlsx") == "bao_cao.xlsx"
    assert ins.filename_from_disposition(None, "x.xlsx") == "x.xlsx"


def test_glossary_has_mape():
    assert gl.label("mape") == "Sai số dự báo"
    assert "MAPE" in gl.explain("mape")
