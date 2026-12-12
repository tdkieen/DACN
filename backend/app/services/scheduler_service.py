"""
Tuần 11: Dịch vụ Tác vụ Nền (Background Jobs) & Kiểm tra Sức khỏe Hệ thống.
- Quét ROP định kỳ, thống kê cảnh báo thiếu hàng / sắp hết hạn FEFO và dọn phiếu đề xuất rỗng.
- Tuân thủ tuyệt đối ràng buộc Human-in-the-loop: KHÔNG tự đặt hàng, KHÔNG tự gửi đơn NCC.
"""

from __future__ import annotations

import threading
from datetime import date, datetime
from typing import Any, Dict, Optional

from sqlalchemy.orm import Session

from app.core.config import settings
from app.core.database import SessionLocal
from app.services.dashboard_service import get_active_alerts, get_dashboard_stats
from app.services.dich_vu_du_bao_ai import kiem_tra_va_lam_moi_du_bao_ai
from app.services.dich_vu_sinh_du_lieu_ngay import sinh_du_lieu_ban_hang_hang_ngay
from app.services.proposal_service import cleanup_empty_proposals


class BackgroundSchedulerService:
    """Bộ lập lịch nền gọn nhẹ bằng daemon thread (không cần phụ thuộc bên thứ ba)."""

    def __init__(self) -> None:
        self._stop_event = threading.Event()
        self._thread: Optional[threading.Thread] = None
        self.running: bool = False
        self.last_run_at: Optional[datetime] = None
        self.last_summary: Optional[Dict[str, Any]] = None
        self.run_count: int = 0

    def run_maintenance_once(self, db: Session) -> Dict[str, Any]:
        """Thực thi một lượt bảo trì, tùy chọn sinh dữ liệu bán hàng hằng ngày, làm mới dự báo ML & quét ROP."""
        cleanup_empty_proposals(db)

        daily_sim_result: Optional[Dict[str, Any]] = None
        if settings.DAILY_DATA_SIMULATION_ENABLED and datetime.now().hour >= settings.DAILY_DATA_SIMULATION_HOUR:
            try:
                daily_sim_result = sinh_du_lieu_ban_hang_hang_ngay(
                    db,
                    ngay=date.today(),
                    bo_qua_neu_da_co=True,
                    lam_moi_du_bao=False,
                )
            except Exception as e:
                daily_sim_result = {"da_sinh_moi": False, "loi": str(e)}

        forecast_health = kiem_tra_va_lam_moi_du_bao_ai(db, tu_dong_huan_luyen_lai=True)
        stats = get_dashboard_stats(db)
        alerts = get_active_alerts(db)

        expiry_alerts = sum(1 for a in alerts if a.loai_canh_bao == "SAP_HET_HAN")
        summary: Dict[str, Any] = {
            "thoi_gian_chay": datetime.now().isoformat(),
            "tong_nguyen_lieu": stats.tong_nguyen_lieu_dang_dung,
            "nguy_co_thieu_hang": stats.nguy_co_thieu_hang,
            "nguy_co_ton_du": stats.nguy_co_ton_du,
            "lo_sap_het_han": expiry_alerts,
            "phieu_cho_duyet": stats.phieu_cho_duyet,
            "don_cho_giao": stats.don_cho_giao,
            "don_qua_han": stats.don_qua_han,
            "don_hoan_thanh": stats.don_hoan_thanh,
            "du_bao_ai_tuoi": forecast_health["so_nguyen_lieu_du_bao_tuoi"],
            "du_bao_ai_da_lam_moi": forecast_health["da_lam_moi"],
            "ngay_du_bao_moi_nhat": forecast_health["ngay_du_bao_moi_nhat"],
            "sinh_du_lieu_ngay": daily_sim_result,
        }
        self.last_run_at = datetime.now()
        self.last_summary = summary
        self.run_count += 1
        return summary

    def _loop(self) -> None:
        interval_sec = max(60, int(settings.SCHEDULER_INTERVAL_MINUTES) * 60)
        while not self._stop_event.is_set():
            db = SessionLocal()
            try:
                self.run_maintenance_once(db)
            except Exception as e:
                print(f"[SCHEDULER] Loi khi chay tac vu nen dinh ky: {e}")
            finally:
                db.close()
            self._stop_event.wait(interval_sec)
        self.running = False

    def start(self) -> None:
        if not settings.SCHEDULER_ENABLED or self.running:
            return
        self._stop_event.clear()
        self.running = True
        self._thread = threading.Thread(target=self._loop, daemon=True, name="rop-maintenance-scheduler")
        self._thread.start()

    def stop(self) -> None:
        self._stop_event.set()
        self.running = False

    def get_status(self) -> Dict[str, Any]:
        return {
            "enabled": settings.SCHEDULER_ENABLED,
            "running": self.running,
            "interval_minutes": settings.SCHEDULER_INTERVAL_MINUTES,
            "run_count": self.run_count,
            "last_run_at": self.last_run_at.isoformat() if self.last_run_at else None,
            "last_summary": self.last_summary,
        }


scheduler_service = BackgroundSchedulerService()
