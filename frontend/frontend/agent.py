"""Tuần 9 · AI Procurement Agent (LLM + Tool Calling).

Hàm thuần Python (không phụ thuộc Reflex) để chuẩn hóa dữ liệu từ các API:
- POST /bo-sung/ai-agent/chay       -> kết quả một lần chạy Agent
- GET  /bo-sung/ai-agent/kien-truc  -> kiến trúc đa mô hình (3 tầng AI, 4 tool an toàn)
- GET  /bo-sung/ai-agent/nhat-ky    -> nhật ký các lần chạy

Khi Backend chưa bật hoặc chưa có endpoint, giao diện dùng dữ liệu mẫu bên dưới
(luôn có nhãn "Dữ liệu mẫu" để không nhầm với số thật).
"""

from __future__ import annotations

import json
import os
import typing
from datetime import datetime

Row = dict[str, typing.Any]

RUN_PATH = "/bo-sung/ai-agent/chay"
ARCH_PATH = "/bo-sung/ai-agent/kien-truc"
LOG_PATH = "/bo-sung/ai-agent/nhat-ky"

# Đặt AGENT_FORCE_MOCK=true để demo giao diện khi không có Backend
FORCE_MOCK = os.getenv("AGENT_FORCE_MOCK", "false").strip().lower() in ("1", "true", "yes", "on")

DEFAULT_PROMPT = (
    "Quét toàn bộ tồn kho, đối chiếu dự báo nhu cầu 7 ngày của mô hình ML, kiểm tra điểm đặt hàng lại (ROP), "
    "lô hàng sắp hết hạn (FEFO), xếp hạng nhà cung cấp bằng MCDM và lập phiếu đề xuất mua hàng chờ duyệt."
)

PROMPT_PRESETS = [
    ("Quét toàn bộ kho", DEFAULT_PROMPT),
    ("Chỉ nguyên liệu sắp hết", "Chỉ xét các nguyên liệu đang dưới điểm đặt hàng lại (ROP), giải thích lý do chọn nhà cung cấp cho từng món."),
    ("Ưu tiên giao nhanh", "Lập đề xuất cho nguyên liệu dưới ROP, ưu tiên nhà cung cấp có thời gian giao ngắn vì cuối tuần bán chạy."),
    ("Chỉ phân tích, không tạo phiếu", "Phân tích tình hình tồn kho và dự báo 7 ngày, nêu rủi ro thiếu hàng nhưng không tạo phiếu đề xuất."),
]

# Mô tả 4 tool an toàn (khớp mục 7 của bản kế hoạch). Không có tool đặt hàng / thanh toán.
TOOL_INFO: dict[str, tuple[str, str]] = {
    "lay_danh_sach_canh_bao_ton_kho": ("Đọc cảnh báo tồn kho", "Nguyên liệu dưới ROP / tồn an toàn"),
    "lay_du_bao_nhu_cau": ("Đọc dự báo 7 ngày", "Kết quả mô hình ML cho từng nguyên liệu"),
    "lay_bao_gia_nha_cung_cap": ("Đọc báo giá NCC", "Giá, MOQ, lead time, điểm MCDM"),
    "tao_phieu_de_xuat_mua": ("Tạo phiếu CHỜ DUYỆT", "Chỉ ghi phiếu, không gửi đơn cho NCC"),
}


def _f(v: typing.Any) -> float:
    try:
        return float(v or 0)
    except (TypeError, ValueError):
        return 0.0


def _fmt_money(v: typing.Any) -> str:
    s = f"{round(_f(v)):,.0f}".replace(",", ".")
    return s + " ₫"


def _fmt_dt(v: typing.Any) -> str:
    if not v:
        return "—"
    try:
        return datetime.fromisoformat(str(v).replace("Z", "")).strftime("%d/%m/%Y · %H:%M")
    except ValueError:
        return str(v)


def _fmt_secs(v: typing.Any) -> str:
    x = _f(v)
    return (f"{x:.1f}".replace(".", ",") + " giây") if x < 60 else f"{int(x // 60)} phút {int(x % 60)} giây"


def proposal_code_from(pid: typing.Any, when: typing.Any = None) -> str:
    """Mã phiếu hiển thị giống trang Đề xuất: DX-ddmm-005."""
    try:
        n = int(pid or 0)
    except (TypeError, ValueError):
        n = 0
    if not n:
        return ""
    prefix = "0000"
    if when:
        try:
            prefix = datetime.fromisoformat(str(when).replace("Z", "")).strftime("%d%m")
        except ValueError:
            pass
    return f"DX-{prefix}-{n:03d}"


def _params_text(params: typing.Any) -> str:
    if not params:
        return "(không tham số)"
    if isinstance(params, str):
        return params
    try:
        return json.dumps(params, ensure_ascii=False)
    except (TypeError, ValueError):
        return str(params)


def mode_label(mode: str, cloud: bool) -> tuple[str, str]:
    """(nhãn, tone) cho chế độ chạy của Agent."""
    if cloud:
        return "LLM trên cloud (Gemini)", "success"
    m = str(mode or "").upper()
    if "LOCAL" in m or "HYBRID" in m or not m:
        return "Điều phối cục bộ (chưa có API key)", "info"
    return m, "neutral"


def normalize_step(s: Row) -> Row:
    name = str(s.get("ten_tool", "") or "")
    title, desc = TOOL_INFO.get(name, (name or "Bước suy luận", ""))
    return {
        "buoc": int(_f(s.get("buoc"))),
        "tool": name or "—",
        "title": title,
        "desc": desc,
        "model": str(s.get("mo_hinh_con", "") or "—"),
        "params": _params_text(s.get("tham_so")),
        "summary": str(s.get("tom_tat_ket_qua", "") or ""),
        "is_write": name == "tao_phieu_de_xuat_mua",
    }


def normalize_result(data: Row) -> Row:
    """Kết quả POST /ai-agent/chay -> dict phẳng cho giao diện."""
    steps = [normalize_step(s) for s in (data.get("danh_sach_tool_da_goi") or [])]
    steps.sort(key=lambda s: s["buoc"])
    cloud = bool(data.get("da_ket_noi_gemini_cloud"))
    label, tone = mode_label(str(data.get("che_do_agent", "")), cloud)
    pid = int(_f(data.get("ma_phieu_de_xuat")))
    models = data.get("cac_mo_hinh_ket_hop") or []
    if isinstance(models, str):
        models = [m.strip() for m in models.split(",") if m.strip()]
    return {
        "log_id": int(_f(data.get("ma_nhat_ky"))),
        "time": _fmt_dt(data.get("thoi_gian")),
        "mode_label": label,
        "mode_tone": tone,
        "llm": str(data.get("mo_hinh_llm", "") or "—"),
        "models": [str(m) for m in models],
        "n_steps": int(_f(data.get("so_buoc_suy_luan"))) or len(steps),
        "steps": steps,
        "proposal_id": pid,
        "proposal_code": proposal_code_from(pid, data.get("thoi_gian")),
        "total_fmt": _fmt_money(data.get("tong_tien_de_xuat")),
        "n_items": int(_f(data.get("so_mat_hang_de_xuat"))),
        "answer": str(data.get("phan_hoi_agent", "") or ""),
        "duration": _fmt_secs(data.get("thoi_gian_xu_ly_giay")),
    }


def normalize_log(r: Row) -> Row:
    pid = int(_f(r.get("ma_phieu_de_xuat")))
    req = str(r.get("yeu_cau_dau_vao", "") or "")
    answer = str(r.get("phan_hoi_agent", "") or "")
    return {
        "id": int(_f(r.get("ma_nhat_ky"))),
        "time": _fmt_dt(r.get("thoi_gian")),
        "time_raw": str(r.get("thoi_gian") or ""),
        "request": req if len(req) <= 90 else req[:87] + "…",
        "llm": str(r.get("mo_hinh_llm", "") or "—"),
        "mode": str(r.get("che_do_agent", "") or "—"),
        "n_steps": int(_f(r.get("so_buoc_suy_luan"))),
        "proposal_id": pid,
        "proposal_code": proposal_code_from(pid, r.get("thoi_gian")) or "—",
        "answer": answer,
        "duration": _fmt_secs(r.get("thoi_gian_xu_ly_giay")),
    }


STATUS_TEXT = {
    "ACTIVE": "Đang hoạt động",
    "GEMINI_CLOUD_READY": "Sẵn sàng (Gemini cloud)",
    "HYBRID_LOCAL_ORCHESTRATOR_ACTIVE": "Chạy cục bộ",
}


def normalize_arch(a: Row) -> Row:
    layers = []
    for m in a.get("cac_mo_hinh_ket_hop") or []:
        status = str(m.get("trang_thai_hoat_dong", "") or "")
        ok = any(k in status.upper() for k in ("ACTIVE", "READY", "HOẠT", "SẴN SÀNG", "ĐANG", "CHẠY"))
        layers.append({
            "layer": str(m.get("tang_kien_truc", "") or ""),
            "name": str(m.get("ten_mo_hinh", "") or ""),
            "kind": str(m.get("loai_mo_hinh", "") or ""),
            "role": str(m.get("vai_tro_trong_he_thong", "") or ""),
            "io": f"{m.get('dau_vao', '')} → {m.get('dau_ra', '')}",
            "status": STATUS_TEXT.get(status.upper(), status or "—"),
            "tone": "success" if ok else "neutral",
        })
    tools = []
    for t in a.get("danh_sach_4_tools_an_toan") or []:
        raw = str(t)
        name = raw.split("(")[0].strip().lstrip("0123456789. ").strip()
        title, desc = TOOL_INFO.get(name, (name, ""))
        if "->" in raw:
            desc = raw.split("->", 1)[1].strip()
        tools.append({"name": name, "title": title, "desc": desc})
    return {
        "name": str(a.get("ten_kien_truc", "") or "Hybrid Multi-Model AI Agent"),
        "overview": str(a.get("mo_ta_tong_quan", "") or ""),
        "has_key": bool(a.get("da_cau_hinh_gemini_api_key")),
        "model_default": str(a.get("mo_hinh_agent_mac_dinh", "") or "—"),
        "model_deep": str(a.get("mo_hinh_suy_luan_sau", "") or "—"),
        "hitl": str(a.get("cam_ket_human_in_the_loop", "") or ""),
        "layers": layers,
        "tools": tools,
    }


# ==========================================
# DỮ LIỆU MẪU (khi Backend chưa sẵn sàng)
# ==========================================

MOCK_ARCH: Row = {
    "ten_kien_truc": "Hybrid Multi-Model AI Procurement Agent",
    "mo_ta_tong_quan": "Ba tầng: mô hình chuỗi thời gian dự báo nhu cầu, quy tắc ROP/MCDM tính số lượng và chọn NCC, LLM điều phối tool và giải thích lý do.",
    "da_cau_hinh_gemini_api_key": False,
    "mo_hinh_agent_mac_dinh": "gemini-3.8-flash",
    "mo_hinh_suy_luan_sau": "gemini-4-argon",
    "danh_sach_4_tools_an_toan": list(TOOL_INFO.keys()),
    "cam_ket_human_in_the_loop": "Agent chỉ tạo phiếu ở trạng thái CHỜ DUYỆT. Không có tool đặt hàng hay thanh toán.",
    "cac_mo_hinh_ket_hop": [
        {"tang_kien_truc": "Tầng 1 · Dự báo", "ten_mo_hinh": "Ensemble_HW_Ridge", "loai_mo_hinh": "Time-series ML", "vai_tro_trong_he_thong": "Dự báo nhu cầu 7 ngày", "dau_vao": "Tiêu hao 12 tháng", "dau_ra": "Nhu cầu T+1..T+7", "trang_thai_hoat_dong": "Đang hoạt động"},
        {"tang_kien_truc": "Tầng 2 · Quy tắc", "ten_mo_hinh": "ROP + Safety Stock + MCDM", "loai_mo_hinh": "Thuật toán nghiệp vụ", "vai_tro_trong_he_thong": "Tính số lượng cần đặt, chọn NCC", "dau_vao": "Tồn kho, dự báo, báo giá", "dau_ra": "Số lượng, NCC tối ưu", "trang_thai_hoat_dong": "Đang hoạt động"},
        {"tang_kien_truc": "Tầng 3 · Điều phối", "ten_mo_hinh": "Gemini Function Calling", "loai_mo_hinh": "LLM + Tool Calling", "vai_tro_trong_he_thong": "Gọi tool, tổng hợp và giải thích", "dau_vao": "Yêu cầu của quản lý", "dau_ra": "Phiếu chờ duyệt + lời giải thích", "trang_thai_hoat_dong": "Chạy cục bộ (chưa có API key)"},
    ],
}

MOCK_RESULT: Row = {
    "ma_nhat_ky": 0,
    "thoi_gian": "2026-11-30T09:00:00",
    "che_do_agent": "HYBRID_LOCAL_ORCHESTRATOR",
    "mo_hinh_llm": "gemini-3.8-flash",
    "da_ket_noi_gemini_cloud": False,
    "cac_mo_hinh_ket_hop": ["Ensemble_HW_Ridge", "ROP + MCDM", "Gemini Function Calling"],
    "so_buoc_suy_luan": 4,
    "danh_sach_tool_da_goi": [
        {"buoc": 1, "ten_tool": "lay_danh_sach_canh_bao_ton_kho", "mo_hinh_con": "ROP + Safety Stock", "tham_so": {}, "tom_tat_ket_qua": "3 nguyên liệu dưới ROP: Sữa tươi, Hạt Robusta, Ly nhựa 500ml."},
        {"buoc": 2, "ten_tool": "lay_du_bao_nhu_cau", "mo_hinh_con": "Ensemble_HW_Ridge", "tham_so": {"ma_nguyen_lieu": 2}, "tom_tat_ket_qua": "Nhu cầu 7 ngày: 84 lít, đỉnh vào Thứ Bảy."},
        {"buoc": 3, "ten_tool": "lay_bao_gia_nha_cung_cap", "mo_hinh_con": "MCDM", "tham_so": {"ma_nguyen_lieu": 2}, "tom_tat_ket_qua": "Vinamilk Phân phối Q.1 điểm 0,91, giao 1 ngày."},
        {"buoc": 4, "ten_tool": "tao_phieu_de_xuat_mua", "mo_hinh_con": "Gemini Function Calling", "tham_so": {"so_mat_hang": 3}, "tom_tat_ket_qua": "Đã tạo phiếu CHỜ DUYỆT gồm 3 mặt hàng."},
    ],
    "ma_phieu_de_xuat": 0,
    "tong_tien_de_xuat": 8_450_000,
    "so_mat_hang_de_xuat": 3,
    "phan_hoi_agent": "Đây là dữ liệu mẫu. Khi Backend chạy, Agent sẽ trả lời bằng số liệu thật và tạo phiếu chờ Quản lý duyệt.",
    "thoi_gian_xu_ly_giay": 2.4,
}
