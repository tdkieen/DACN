"""
Fixtures dùng chung cho bộ kiểm thử tự động Backend (Tuần 12).
- Tạo một CSDL SQLite mẫu (đã seed + chạy BOM Tuần 5 + huấn luyện ML Tuần 6) đúng 1 lần mỗi phiên pytest.
- Mỗi hàm test nhận một bản sao CSDL cô lập riêng (nhanh ~5ms/test, không ảnh hưởng dữ liệu thật).
- Bật AUTH_ENABLED=True và tắt GEMINI_API_KEY để kiểm thử chặt chẽ RBAC (401/403) và Hybrid Agent offline.
"""

from __future__ import annotations

import os
import shutil
import sys
import tempfile
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

BACKEND_DIR = Path(__file__).resolve().parent.parent
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

# Cấu hình môi trường test cô lập trước khi import app (không động vào CSDL dev/prod)
_IMPORT_TMP_DIR = Path(tempfile.mkdtemp(prefix="dacn_pytest_init_"))
os.environ["DATABASE_URL"] = f"sqlite:///{(_IMPORT_TMP_DIR / 'init.db').as_posix()}"
os.environ["AUTH_ENABLED"] = "true"
os.environ["SCHEDULER_ENABLED"] = "false"
os.environ["GEMINI_API_KEY"] = ""

from app.core.config import settings  # noqa: E402
from app.core.database import Base, engine as _app_engine, get_db  # noqa: E402
from app.main import app  # noqa: E402
from app.seed.seed_data import seed_database  # noqa: E402


@pytest.fixture(scope="session")
def seeded_db_template(tmp_path_factory) -> Path:
    """Tái sử dụng CSDL SQLite mẫu đã seed sẵn khi khởi tạo app để toàn bộ bộ test chạy siêu nhanh."""
    db_path = tmp_path_factory.mktemp("db_template") / "template.db"
    _app_engine.dispose()
    shutil.copy2(_IMPORT_TMP_DIR / "init.db", db_path)
    try:
        shutil.rmtree(_IMPORT_TMP_DIR, ignore_errors=True)
    except Exception:
        pass
    return db_path


@pytest.fixture()
def test_db_session_factory(seeded_db_template: Path, tmp_path: Path, monkeypatch):
    """Mỗi test nhận 1 file SQLite độc lập sao chép từ template."""
    monkeypatch.setattr(settings, "AUTH_ENABLED", True)
    monkeypatch.setenv("GEMINI_API_KEY", "")

    db_copy = tmp_path / "test_case.db"
    shutil.copy2(seeded_db_template, db_copy)

    engine = create_engine(f"sqlite:///{db_copy.as_posix()}", connect_args={"check_same_thread": False})
    TestingSessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)
    try:
        yield TestingSessionLocal
    finally:
        engine.dispose()


@pytest.fixture()
def client(test_db_session_factory):
    """FastAPI TestClient gắn với CSDL cô lập của từng test."""
    def override_get_db():
        db = test_db_session_factory()
        try:
            yield db
        finally:
            db.close()

    app.dependency_overrides[get_db] = override_get_db
    try:
        with TestClient(app) as c:
            yield c
    finally:
        app.dependency_overrides.clear()


@pytest.fixture()
def login_as(client: TestClient):
    """Helper đăng nhập nhanh và trả về Authorization header."""
    def _login(email: str, password: str = "admin123") -> dict[str, str]:
        res = client.post("/api/v1/auth/login", json={"email": email, "mat_khau": password})
        assert res.status_code == 200, f"Login thất bại cho {email}: {res.text}"
        token = res.json()["access_token"]
        return {"Authorization": f"Bearer {token}"}

    return _login


@pytest.fixture()
def manager_headers(login_as) -> dict[str, str]:
    return login_as("quanly@coffee.vn")


@pytest.fixture()
def warehouse_headers(login_as) -> dict[str, str]:
    return login_as("kho@coffee.vn")


@pytest.fixture()
def admin_headers(login_as) -> dict[str, str]:
    return login_as("admin@coffee.vn")
