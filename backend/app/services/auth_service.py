from sqlalchemy.orm import Session
from typing import List, Optional

from app.models.user import User
from app.core.security import verify_password, hash_password, create_access_token
from app.schemas.user import UserLogin, Token, UserOut, UserCreate

VALID_ROLES = {"QUAN_LY", "NHAN_VIEN_KHO", "ADMIN"}


def authenticate_user(db: Session, credentials: UserLogin) -> Optional[User]:
    user = db.query(User).filter(User.email == credentials.email).first()
    if not user or not user.trang_thai:
        return None
    if not verify_password(credentials.mat_khau, user.mat_khau_hash):
        return None
    return user


def create_user(db: Session, data: UserCreate) -> User:
    role = (data.vai_tro or "").strip().upper()
    if role not in VALID_ROLES:
        raise ValueError(f"Vai trò không hợp lệ. Phải thuộc: {', '.join(sorted(VALID_ROLES))}")
    if len((data.mat_khau or "").strip()) < 6:
        raise ValueError("Mật khẩu phải có ít nhất 6 ký tự")
    existing = db.query(User).filter(User.email == data.email.strip()).first()
    if existing:
        raise ValueError("Email này đã được đăng ký trong hệ thống")

    hashed = hash_password(data.mat_khau)
    user = User(
        ten_nguoi_dung=data.ten_nguoi_dung.strip(),
        email=data.email.strip(),
        mat_khau_hash=hashed,
        vai_tro=role,
        trang_thai=data.trang_thai,
    )
    db.add(user)
    db.commit()
    db.refresh(user)
    return user


def list_users(db: Session) -> List[UserOut]:
    users = db.query(User).order_by(User.ma_nguoi_dung.asc()).all()
    return [UserOut.model_validate(u) for u in users]


def login_and_generate_token(db: Session, credentials: UserLogin) -> Optional[Token]:
    user = authenticate_user(db, credentials)
    if not user:
        return None
    token_str = create_access_token(subject=user.email, role=user.vai_tro)
    return Token(
        access_token=token_str,
        token_type="bearer",
        user=UserOut.model_validate(user)
    )
