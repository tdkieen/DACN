from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.core.config import settings
from app.core.database import engine, Base, SessionLocal
from app.core.dong_bo_postgres import chuyen_du_lieu_sqlite_sang_postgres, dong_bo_bang_chu_hoa_pgadmin
from app.api.v1.api import api_router
from app.seed.seed_data import seed_database

import threading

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

app = FastAPI(
    title=settings.PROJECT_NAME,
    description="""
    ## Hệ thống AI Procurement Agent & Quản lý tồn kho Quán cà phê
    Đồ án Chuyên ngành Khoa CNTT - Đại học HUTECH
    
    ### Tính năng chính (Đến Tuần 7):
    * **Quản lý tồn kho & Điểm đặt hàng lại (ROP):** Cảnh báo ĐỎ (Nguy cơ thiếu), VÀNG (Tồn dư), XANH (An toàn).
    * **Quản lý Nhà cung cấp & Bảng báo giá đa tiêu chuẩn:** So sánh giá, lead time, MOQ, điểm chất lượng.
    * **Thuật toán MCDM:** Đánh giá xếp hạng Nhà cung cấp tối ưu.
    * **Quản lý Lô hàng & Cảnh báo hạn sử dụng:** Theo dõi chi tiết HSD từng lô (FEFO).
    * **Quy trình làm sạch dữ liệu & Bóc tách định mức BOM (Tuần 5):** Thu thập, làm sạch dữ liệu bán hàng POS 12 tháng (khử trùng lặp, xử lý khuyết thiếu, lọc ngoại lai bằng khoảng tứ phân vị IQR), bóc tách 12 món thành 15 nguyên liệu, sinh chuỗi thời gian tiêu hao (`tieu_hao_hom_truoc`, `tieu_hao_7_ngay_truoc`, `trung_binh_truot_7_ngay`).
    * **Mô hình Dự báo Nhu cầu Chuỗi thời gian AI (Tuần 6):** Huấn luyện & đối sánh 5 mô hình (Baseline MA7, Seasonal Naive, Holt-Winters Mùa vụ, Fourier Ridge ML, Ensemble) trên tập Train/Validation/Test tách theo thời gian, đánh giá MAE/RMSE/MAPE/R² & Bootstrap 95% CI, sinh dự báo 7 ngày tới cho 15/15 nguyên liệu.
    * **Kế hoạch Bổ sung Tồn kho & Hybrid Multi-Model AI Agent (Tuần 7):** Tối ưu Dynamic ROP & Safety Stock (95% CI), MCDM Supplier Scoring, Lot-Sizing MOQ & Đơn vị rời rạc, Kiểm tra lô hàng FEFO, Bộ điều phối AI Agent Google Gemini với 4 Tools Function Calling an toàn và lưu nhật ký suy luận.
    * **Thống kê & Dự báo Dashboard:** Thẻ chỉ số tổng quan, biểu đồ xu hướng 12 tháng, dự báo 7 ngày.
    * **Phiếu đề xuất mua hàng AI (Human-in-the-loop):** Phê duyệt / Từ chối / Sửa đề xuất & Tự động sinh Đơn mua hàng (DON_MUA_HANG) khi duyệt.
    """,
    version="1.0.0"
)

# Cấu hình CORS cho Next.js Frontend
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],  # Hỗ trợ linh hoạt cho localhost:3000 và các IP nội bộ
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Đăng ký Router API V1
app.include_router(api_router, prefix=settings.API_V1_STR)

@app.get("/", tags=["Hệ thống"])
def root():
    return {
        "project": settings.PROJECT_NAME,
        "status": "online",
        "docs_url": "/docs",
        "redoc_url": "/redoc",
        "api_v1": settings.API_V1_STR
    }

@app.get("/health", tags=["Hệ thống"])
def health_check():
    return {"status": "healthy"}
