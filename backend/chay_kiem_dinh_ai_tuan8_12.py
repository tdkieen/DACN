"""
Kịch bản Kiểm định & Đánh giá Toàn diện AI & Dữ liệu (Tuần 8 – Tuần 12)
Phụ trách: Ngô Kế Nhật Trường – MSSV: 2380602390 (AI & Data Engineer)

Chạy độc lập trên một bản sao CSDL SQLite tạm (không ảnh hưởng dữ liệu vận hành thật) để:
1. Kiểm định hiệu năng 5 mô hình dự báo nhu cầu 7 ngày (Baseline vs ML) trên 15/15 nguyên liệu.
2. Phân tích độ nhạy trọng số thuật toán chọn Nhà cung cấp MCDM trên 3 chiến lược:
   - CAN_BANG (40% Giá / 30% Lead time / 15% Chất lượng / 15% Uy tín)
   - UU_TIEN_GIA (60% / 15% / 15% / 10%)
   - UU_TIEN_GIAO_NHANH (20% / 55% / 15% / 10%)
3. Kiểm định 5 kịch bản vận hành của Hybrid Multi-Model AI Procurement Agent & vòng khép kín End-to-End:
   - Quét toàn bộ kho & lập phiếu CHO_DUYET
   - Chiến lược Ưu tiên giao nhanh cuối tuần (MCDM UU_TIEN_GIAO_NHANH)
   - Chỉ phân tích nguyên liệu an toàn (#4) -> xác nhận lập luận trung thực Tồn > ROP
   - Duyệt phiếu -> Cảnh báo đơn đang giao -> Nhận hàng nguyên tử -> Tự gỡ cảnh báo ROP
   - Kiểm tra độ tươi dự báo ML & tự động làm mới trong Scheduler Tuần 11
4. Xuất hiện vật kết quả thực nghiệm (JSON & CSV) vào `backend/du_lieu/kiem_dinh_ai_tuan8_12/`
   để phục vụ báo cáo `docs/tuan8_12_ai_va_du_lieu.md` và demo bảo vệ đồ án.
"""

from __future__ import annotations

import csv
import json
import os
import shutil
import sys
import tempfile
from datetime import datetime, timedelta
from pathlib import Path

os.environ["GEMINI_API_KEY"] = ""  # Chạy kiểm định tái lập 100% cục bộ (không phụ thuộc mạng ngoài)
os.environ["SCHEDULER_ENABLED"] = "false"

BACKEND_DIR = Path(__file__).resolve().parent
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

if hasattr(sys.stdout, "reconfigure"):
    try:
        sys.stdout.reconfigure(encoding="utf-8")
    except Exception:
        pass

from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from app.core.database import Base
from app.models.forecast import DemandForecast
from app.schemas.bo_sung import YeuCauChayAiAgent
from app.schemas.proposal import ProposalActionRequest
from app.seed.seed_data import seed_database
from app.services.dich_vu_du_bao_ai import (
    kiem_tra_va_lam_moi_du_bao_ai,
    lay_tong_quan_du_bao_ai,
)
from app.services.dich_vu_ke_hoach_bo_sung import (
    chay_ai_procurement_agent,
    tool_lay_danh_sach_canh_bao_ton_kho,
    tool_tao_phieu_de_xuat_mua,
    xay_dung_ke_hoach_bo_sung,
)
from app.services.proposal_service import (
    get_purchase_orders,
    handle_proposal_action,
    receive_purchase_order,
)
from app.services.scheduler_service import scheduler_service
from app.services.supplier_service import phan_tich_do_nhay_mcdm

OUT_DIR = BACKEND_DIR / "du_lieu" / "kiem_dinh_ai_tuan8_12"
OUT_JSON = OUT_DIR / "bao_cao_kiem_dinh_ai_tuan8_12.json"
OUT_MCDM_CSV = OUT_DIR / "phan_tich_do_nhay_mcdm_tuan11.csv"


def main() -> None:
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    tmp_dir = Path(tempfile.mkdtemp(prefix="dacn_audit_ai_"))
    db_path = tmp_dir / "audit_ai.db"
    engine = create_engine(f"sqlite:///{db_path.as_posix()}", connect_args={"check_same_thread": False})
    SessionAudit = sessionmaker(autocommit=False, autoflush=False, bind=engine)

    try:
        Base.metadata.create_all(bind=engine)
        db = SessionAudit()
        try:
            print("=== [1/5] KHỞI TẠO DỮ LIỆU MẪU, BOM 12 THÁNG & HUẤN LUYỆN 5 MÔ HÌNH ML ===")
            seed_database(db)

            # 1. Tổng hợp kết quả ML (Tuần 6 & 12)
            ov = lay_tong_quan_du_bao_ai(db)
            run = ov.lan_huan_luyen
            ml_summary = {
                "so_nguyen_lieu": run.so_nguyen_lieu,
                "baseline_mape_tb": run.baseline_mape_tb,
                "ml_mape_tb": run.ml_mape_tb,
                "muc_giam_sai_so_mape_pct": run.muc_giam_sai_so_mape_pct,
                "baseline_mae_tb": run.baseline_mae_tb,
                "ml_mae_tb": run.ml_mae_tb,
                "mo_hinh_tot_nhat_pho_bien": run.mo_hinh_tot_nhat_pho_bien,
                "thoi_gian_huan_luyen_giay": run.thoi_gian_xu_ly_giay,
                "bang_xep_hang_5_mo_hinh": [m.model_dump() for m in ov.bang_xep_hang_mo_hinh],
            }
            print(
                f"  -> ML MAPE={run.ml_mape_tb}% vs Baseline_MA7={run.baseline_mape_tb}% "
                f"(-{run.muc_giam_sai_so_mape_pct}%), thắng nhiều nhất: {run.mo_hinh_tot_nhat_pho_bien}"
            )

            # 2. Phân tích độ nhạy trọng số MCDM (Tuần 11)
            print("=== [2/5] PHÂN TÍCH ĐỘ NHẠY TRỌNG SỐ MCDM (3 CHIẾN LƯỢC × 15 NGUYÊN LIỆU) ===")
            mcdm_rows = phan_tich_do_nhay_mcdm(db)
            with open(OUT_MCDM_CSV, "w", encoding="utf-8-sig", newline="") as f:
                writer = csv.DictWriter(f, fieldnames=list(mcdm_rows[0].keys()))
                writer.writeheader()
                writer.writerows(mcdm_rows)
            nhay_cam_cnt = sum(1 for r in mcdm_rows if r["nhay_cam_trong_so"])
            da_ncc_cnt = sum(1 for r in mcdm_rows if r["so_nha_cung_cap_bao_gia"] > 1)
            print(
                f"  -> {len(mcdm_rows)} nguyên liệu ({da_ncc_cnt} mặt hàng có >=2 NCC báo giá), "
                f"{nhay_cam_cnt} mặt hàng thay đổi NCC tối ưu khi đổi trọng số chiến lược."
            )

            # 3. Kiểm định 4 kịch bản AI Agent & Guardrails (Tuần 8 & 9)
            print("=== [3/5] KIỂM ĐỊNH HYBRID AI PROCUREMENT AGENT (4 KỊCH BẢN + GUARDRAILS) ===")
            # Kịch bản A: Guardrail chống đầu vào lỗi
            guardrail_bad = tool_tao_phieu_de_xuat_mua(
                db,
                ly_do_tong_quan="Kiểm thử guardrail số âm",
                danh_sach_mat_hang=[{"ma_nguyen_lieu": 1, "ma_nha_cung_cap": 1, "so_luong_de_xuat": -5, "ly_do_de_xuat": "Lỗi"}],
            )
            # Kịch bản B: Quét toàn kho & tạo phiếu CHO_DUYET
            kb_toan_kho = chay_ai_procurement_agent(
                db,
                YeuCauChayAiAgent(
                    yeu_cau="Quét toàn bộ tồn kho, đối chiếu dự báo 7 ngày ML, ROP, FEFO, MCDM và lập phiếu chờ duyệt.",
                    tao_phieu_de_xuat=True,
                ),
            )
            # Kịch bản C: Ưu tiên giao nhanh cuối tuần
            kb_giao_nhanh = chay_ai_procurement_agent(
                db,
                YeuCauChayAiAgent(
                    yeu_cau="Lập đề xuất cho nguyên liệu dưới ROP, ưu tiên nhà cung cấp có thời gian giao ngắn vì cuối tuần bán chạy.",
                    tao_phieu_de_xuat=False,
                ),
            )
            # Kịch bản D: Phân tích nguyên liệu an toàn #4 (không tạo phiếu)
            kb_an_toan = chay_ai_procurement_agent(
                db,
                YeuCauChayAiAgent(
                    yeu_cau="Phân tích nguyên liệu #4, không tạo phiếu đề xuất.",
                    ma_nguyen_lieu=4,
                    tao_phieu_de_xuat=False,
                ),
            )
            print(
                f"  -> Quét toàn kho: {kb_toan_kho.so_buoc_suy_luan} bước, Phiếu #{kb_toan_kho.ma_phieu_de_xuat}, "
                f"{kb_toan_kho.so_mat_hang_de_xuat} mặt hàng, tổng {kb_toan_kho.tong_tien_de_xuat:,.0f}đ"
            )
            print(
                f"  -> Ưu tiên giao nhanh: {kb_giao_nhanh.so_buoc_suy_luan} bước ({kb_giao_nhanh.thoi_gian_xu_ly_giay}s)"
            )
            print(
                f"  -> Phân tích NL #4 (an toàn): không tạo phiếu ({kb_an_toan.ma_phieu_de_xuat is None}), "
                f"lập luận trung thực (> ROP): {'> ROP' in kb_an_toan.phan_hoi_agent and '≤ ROP' not in kb_an_toan.phan_hoi_agent}"
            )

            # 4. Kiểm định vòng khép kín E2E (Tuần 10): Duyệt phiếu AI -> Cảnh báo đơn đang giao -> Nhận hàng -> Gỡ ROP
            print("=== [4/5] KIỂM ĐỊNH VÒNG KHÉP KÍN END-TO-END (DUYỆT -> ĐANG GIAO -> NHẬN HÀNG -> ROP) ===")
            rop_before = xay_dung_ke_hoach_bo_sung(db, chi_lay_can_dat=True)
            approved = handle_proposal_action(
                db,
                kb_toan_kho.ma_phieu_de_xuat,
                ProposalActionRequest(hanh_dong="APPROVE", y_kien="Phê duyệt kiểm định E2E Tuần 10"),
            )
            orders = get_purchase_orders(db, proposal_id=approved.ma_phieu_de_xuat)
            first_ing_id = approved.details[0].ma_nguyen_lieu
            cb_in_transit = tool_lay_danh_sach_canh_bao_ton_kho(
                db, chi_lay_can_dat=True, ma_nguyen_lieu_loc=first_ing_id
            )["danh_sach_nguyen_lieu"][0]

            for o in orders:
                receive_purchase_order(db, o.ma_don_mua)

            rop_after = xay_dung_ke_hoach_bo_sung(db, chi_lay_can_dat=True)
            print(
                f"  -> Số mặt hàng dưới ROP trước nhận hàng: {len(rop_before)} -> sau nhận hàng: {len(rop_after)} "
                f"(Cảnh báo đơn đang giao phát hiện: {cb_in_transit['canh_bao_trung_don']})"
            )

            # 5. Kiểm định độ tươi dự báo ML & tự làm mới trong Scheduler (Tuần 11)
            print("=== [5/5] KIỂM ĐỊNH TỰ ĐỘNG LÀM MỚI DỰ BÁO ML TRONG SCHEDULER (TUẦN 11) ===")
            for f_row in db.query(DemandForecast).all():
                f_row.ngay_du_bao = f_row.ngay_du_bao - timedelta(days=30)
            db.commit()
            stale_check = kiem_tra_va_lam_moi_du_bao_ai(db, tu_dong_huan_luyen_lai=False)
            maint_summary = scheduler_service.run_maintenance_once(db)
            print(
                f"  -> Trước bảo trì: {stale_check['so_nguyen_lieu_du_bao_tuoi']}/15 NL tươi -> "
                f"Sau Scheduler: {maint_summary['du_bao_ai_tuoi']}/15 NL tươi (da_lam_moi={maint_summary['du_bao_ai_da_lam_moi']})"
            )

            report = {
                "thoi_gian_kiem_dinh": datetime.now().isoformat(),
                "nguoi_thuc_hien": "Ngô Kế Nhật Trường (2380602390) - AI & Data Engineer",
                "tuan_6_12_mo_hinh_ml": ml_summary,
                "tuan_11_do_nhay_mcdm": {
                    "tong_nguyen_lieu": len(mcdm_rows),
                    "so_nguyen_lieu_da_ncc": da_ncc_cnt,
                    "so_nguyen_lieu_nhay_cam_trong_so": nhay_cam_cnt,
                    "chi_tiet": mcdm_rows,
                },
                "tuan_8_9_ai_agent_va_guardrails": {
                    "guardrail_chan_dau_vao_loi": "loi" in guardrail_bad,
                    "kich_ban_toan_kho": {
                        "che_do": kb_toan_kho.che_do_agent,
                        "so_buoc": kb_toan_kho.so_buoc_suy_luan,
                        "ma_phieu": kb_toan_kho.ma_phieu_de_xuat,
                        "so_mat_hang": kb_toan_kho.so_mat_hang_de_xuat,
                        "tong_tien_du_kien": kb_toan_kho.tong_tien_de_xuat,
                        "thoi_gian_giay": kb_toan_kho.thoi_gian_xu_ly_giay,
                    },
                    "kich_ban_uu_tien_giao_nhanh": {
                        "so_buoc": kb_giao_nhanh.so_buoc_suy_luan,
                        "da_kich_hoat_uu_tien_giao_nhanh": any(
                            "UU_TIEN_GIAO_NHANH" in s.mo_hinh_con for s in kb_giao_nhanh.danh_sach_tool_da_goi
                        ),
                        "thoi_gian_giay": kb_giao_nhanh.thoi_gian_xu_ly_giay,
                    },
                    "kich_ban_nl_an_toan_4": {
                        "khong_tao_phieu": kb_an_toan.ma_phieu_de_xuat is None,
                        "lap_luan_trung_thuc_tren_rop": (
                            "> ROP" in kb_an_toan.phan_hoi_agent and "≤ ROP" not in kb_an_toan.phan_hoi_agent
                        ),
                    },
                },
                "tuan_10_vong_khep_kin_e2e": {
                    "so_nl_duoi_rop_truoc_nhan_hang": len(rop_before),
                    "so_don_mua_sinh_ra": len(orders),
                    "phat_hien_hang_dang_giao_truoc_nhan": cb_in_transit["so_luong_dang_giao_ncc"],
                    "canh_bao_trung_don": cb_in_transit["canh_bao_trung_don"],
                    "so_nl_duoi_rop_sau_nhan_hang": len(rop_after),
                },
                "tuan_11_tu_dong_lam_moi_du_bao": {
                    "so_nl_tuoi_truoc_bao_tri": stale_check["so_nguyen_lieu_du_bao_tuoi"],
                    "so_nl_tuoi_sau_bao_tri": maint_summary["du_bao_ai_tuoi"],
                    "da_tu_dong_huan_luyen_lai": maint_summary["du_bao_ai_da_lam_moi"],
                    "ngay_du_bao_moi_nhat": maint_summary["ngay_du_bao_moi_nhat"],
                },
            }

            with open(OUT_JSON, "w", encoding="utf-8") as f:
                json.dump(report, f, ensure_ascii=False, indent=2)

            print(f"\n[DONE] Đã xuất báo cáo kiểm định AI & Dữ liệu tại:\n  - {OUT_JSON}\n  - {OUT_MCDM_CSV}")
        finally:
            db.close()
    finally:
        engine.dispose()
        shutil.rmtree(tmp_dir, ignore_errors=True)


if __name__ == "__main__":
    main()
