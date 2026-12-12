from contextlib import asynccontextmanager
import threading

from fastapi import Depends, FastAPI
from fastapi.middleware.cors import CORSMiddleware
from sqlalchemy import text
from sqlalchemy.orm import Session

from app.core.config import settings
from app.core.database import engine, Base, SessionLocal, get_db
from app.core.dong_bo_postgres import chuyen_du_lieu_sqlite_sang_postgres, dong_bo_bang_chu_hoa_pgadmin
import app.models  # noqa: F401 - đảm bảo toàn bộ bảng SQLAlchemy được nạp trước create_all
from app.api.v1.api import api_router
from app.seed.seed_data import seed_database
from app.services.scheduler_service import scheduler_service

# Khởi tạo bảng cơ sở dữ liệu nếu chưa tồn tại
Base.metadata.create_all(bind=engine)

# Tự động nạp dữ liệu mẫu (đóng session ngay lập tức để không giữ lock khi đồng bộ PostgreSQL)
db = SessionLocal()
try:
    seed_database(db)
except Exception as e:
    print(f"[WARN] Luu y khi khoi tao seed data: {e}")
finally:
    db.close()


def _dong_bo_nen_khi_khoi_dong() -> None:
    if engine.dialect.name == "postgresql":
        try:
            chuyen_du_lieu_sqlite_sang_postgres(engine)
            dong_bo_bang_chu_hoa_pgadmin(engine)
        except Exception as e:
            print(f"[WARN] Luu y khi dong bo nen PostgreSQL: {e}")


if engine.dialect.name == "postgresql":
    threading.Thread(target=_dong_bo_nen_khi_khoi_dong, daemon=True).start()


@asynccontextmanager
async def lifespan(_app: FastAPI):
    scheduler_service.start()
    try:
        yield
    finally:
        scheduler_service.stop()


app = FastAPI(
    title=settings.PROJECT_NAME,
    description="""
    ## Hệ thống AI Procurement Agent & Quản lý tồn kho Quán cà phê
    Đồ án Chuyên ngành Khoa CNTT - Đại học HUTECH

    ### Tính năng hoàn thiện (Tuần 1 – Tuần 12):
    * **Quản lý tồn kho, Lô hàng FEFO & Điểm đặt hàng lại (ROP):** Cảnh báo ĐỎ (Nguy cơ thiếu), VÀNG (Tồn dư), XANH (An toàn), xuất kho tự động trừ lô hết hạn sớm nhất.
    * **Nhà cung cấp & Giải thuật MCDM:** Xếp hạng NCC đa tiêu chí (Giá 40%, Lead Time 30%, Chất lượng 15%, Uy tín 15%).
    * **Quy trình làm sạch dữ liệu & Định mức BOM (Tuần 5):** Làm sạch dữ liệu bán hàng POS 12 tháng (IQR, khử trùng lặp), bóc tách 12 món thành 15 nguyên liệu.
    * **Mô hình Dự báo Nhu cầu Chuỗi thời gian AI (Tuần 6):** Đối sánh 5 mô hình Baseline vs ML (Ensemble_HW_Ridge, Holt-Winters, Fourier Ridge), dự báo 7 ngày tới kèm 95% CI.
    * **Kế hoạch Bổ sung ROP & Hybrid Multi-Model AI Agent (Tuần 7 & 9):** Dynamic ROP, Lot-Sizing MOQ, Gemini Function Calling 4 Tools an toàn, nhật ký suy luận chi tiết.
    * **Workflow Phê duyệt Human-in-the-loop (Tuần 8):** Điều chỉnh số lượng trực tiếp (`PUT /proposals/{id}/details`), tính lại tổng tiền, chốt trạng thái không sửa lại, bắt buộc lý do từ chối, lịch sử duyệt bất biến.
    * **Tích hợp End-to-End Đơn mua hàng & Nhập kho (Tuần 10):** Tự động sinh `DON_MUA_HANG` theo từng NCC, cập nhật trạng thái (`PATCH /proposals/orders/{id}`), nhận hàng & nhập kho nguyên tử (`POST /proposals/orders/{id}/receive`), cập nhật tồn kho & Dashboard tức thì.
    * **Bảo mật RBAC, Vận hành & Kiểm thử tự động (Tuần 11 – 12):** JWT + phân quyền 3 vai trò (`QUAN_LY`, `NHAN_VIEN_KHO`, `ADMIN`), quản lý tài khoản (`GET/POST/PATCH /auth/users`), tác vụ nền định kỳ, kiểm tra sức khỏe `/health` & `/api/v1/system/status`.
    * **Vận hành Quán mới & Bán hàng Chatbox:** Thông tin quán & tiến độ thiết lập 4 bước (`/cua-hang`, `/cua-hang/trang-thai-thiet-lap`), Thực đơn & ngừng bán món (`PATCH /dinh-muc-bom/thuc-don-bom/{id}/trang-thai`), Chatbox bán hàng xem trước không tự trừ kho (`POST /ban-hang/chat`), chống ghi trùng hóa đơn POS (`409 Conflict`), số ly ước lượng & chế độ dự báo quán mới (`GET/PUT /du-bao-ai/so-ly-uoc-luong`, `ML` / `UOC_LUONG` / `KET_HOP`).
    """,
    version="2.0.0",
    lifespan=lifespan,
)

# Cấu hình CORS cho Frontend (tôn trọng BACKEND_CORS_ORIGINS, không dùng wildcard kèm credentials)
_cors_origins = settings.CORS_ORIGINS or ["http://localhost:3000", "http://127.0.0.1:3000"]
app.add_middleware(
    CORSMiddleware,
    allow_origins=_cors_origins,
    allow_credentials=("*" not in _cors_origins),
    allow_methods=["*"],
    allow_headers=["*"],
)

# Đăng ký Router API V1
app.include_router(api_router, prefix=settings.API_V1_STR)


@app.get("/", tags=["Hệ thống"])
def root():
    return {
        "project": settings.PROJECT_NAME,
        "version": "2.0.0",
        "status": "online",
        "docs_url": "/docs",
        "redoc_url": "/redoc",
        "api_v1": settings.API_V1_STR,
    }


@app.get("/health", tags=["Hệ thống"])
def health_check(db: Session = Depends(get_db)):
    try:
        db.execute(text("SELECT 1"))
        dialect = db.bind.dialect.name if db.bind is not None else "unknown"
        return {"status": "healthy", "database": "connected", "dialect": dialect, "version": "2.0.0"}
    except Exception as e:
        return {"status": "degraded", "database": f"error: {e}", "version": "2.0.0"}
