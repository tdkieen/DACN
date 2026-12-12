from sqlalchemy import func
from sqlalchemy.orm import Session
from typing import List, Optional

from app.models.user import User
from app.core.security import verify_password, hash_password, create_access_token
from app.schemas.user import UserLogin, Token, UserOut, UserCreate, UserUpdate

VALID_ROLES = {"QUAN_LY", "NHAN_VIEN_KHO", "ADMIN"}


def _normalize_email(email: str) -> str:
    return (email or "").strip().lower()


def authenticate_user(db: Session, credentials: UserLogin) -> Optional[User]:
    email_norm = _normalize_email(credentials.email)
    if not email_norm:
        return None
    user = db.query(User).filter(func.lower(User.email) == email_norm).first()
    if not user or not user.trang_thai:
        return None
    if not verify_password(credentials.mat_khau, user.mat_khau_hash):
        return None
    return user


def create_user(db: Session, data: UserCreate) -> User:
    ten = (data.ten_nguoi_dung or "").strip()
    if not ten:
        raise ValueError("Họ tên nhân viên không được để trống")
    email_norm = _normalize_email(data.email)
    if "@" not in email_norm or "." not in email_norm.split("@", 1)[-1]:
        raise ValueError("Email không đúng định dạng (VD: nhanvien@quancafe.vn)")
    role = (data.vai_tro or "").strip().upper()
    if role not in VALID_ROLES:
        raise ValueError(f"Vai trò không hợp lệ. Phải thuộc: {', '.join(sorted(VALID_ROLES))}")
    if len((data.mat_khau or "").strip()) < 6:
        raise ValueError("Mật khẩu phải có ít nhất 6 ký tự")
    existing = db.query(User).filter(func.lower(User.email) == email_norm).first()
    if existing:
        raise ValueError("Email này đã được đăng ký trong hệ thống")

    hashed = hash_password(data.mat_khau)
    user = User(
        ten_nguoi_dung=ten,
        email=email_norm,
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


def update_user(
    db: Session,
    user_id: int,
    data: UserUpdate,
    actor: Optional[User] = None,
) -> User:
    user = db.query(User).filter(User.ma_nguoi_dung == user_id).first()
    if not user:
        raise LookupError(f"Không tìm thấy tài khoản #{user_id}")

    payload = data.model_dump(exclude_unset=True)
    if not payload:
        raise ValueError("Cần cung cấp ít nhất một trường để cập nhật (vai_tro, trang_thai, ten_nguoi_dung hoặc mat_khau)")

    new_role = user.vai_tro
    if "vai_tro" in payload and payload["vai_tro"] is not None:
        role = str(payload["vai_tro"]).strip().upper()
        if role not in VALID_ROLES:
            raise ValueError(f"Vai trò không hợp lệ. Phải thuộc: {', '.join(sorted(VALID_ROLES))}")
        new_role = role

    new_status = user.trang_thai
    if "trang_thai" in payload and payload["trang_thai"] is not None:
        new_status = bool(payload["trang_thai"])

    # Không cho ADMIN tự khóa tài khoản đang đăng nhập của chính mình
    if actor is not None and actor.ma_nguoi_dung == user.ma_nguoi_dung and new_status is False:
        raise ValueError("Không thể tự khóa tài khoản đang đăng nhập của chính bạn")

    # Đảm bảo hệ thống luôn còn ít nhất 1 tài khoản ADMIN đang hoạt động
    losing_admin = (
        user.vai_tro == "ADMIN"
        and user.trang_thai
        and (new_role != "ADMIN" or not new_status)
    )
    if losing_admin:
        other_active_admins = (
            db.query(User)
            .filter(
                User.vai_tro == "ADMIN",
                User.trang_thai.is_(True),
                User.ma_nguoi_dung != user.ma_nguoi_dung,
            )
            .count()
        )
        if other_active_admins == 0:
            raise ValueError("Hệ thống phải có ít nhất một tài khoản Quản trị (ADMIN) đang hoạt động")

    if "ten_nguoi_dung" in payload and payload["ten_nguoi_dung"] is not None:
        ten = str(payload["ten_nguoi_dung"]).strip()
        if not ten:
            raise ValueError("Tên người dùng không được để trống")
        user.ten_nguoi_dung = ten

    if "mat_khau" in payload and payload["mat_khau"] is not None:
        pw = str(payload["mat_khau"]).strip()
        if len(pw) < 6:
            raise ValueError("Mật khẩu mới phải có ít nhất 6 ký tự")
        user.mat_khau_hash = hash_password(pw)

    user.vai_tro = new_role
    user.trang_thai = new_status
    db.commit()
    db.refresh(user)
    return user


def change_own_password(db: Session, user: User, old_password: str, new_password: str) -> User:
    if not user or not user.ma_nguoi_dung:
        raise ValueError("Không xác định được tài khoản đang đăng nhập")
    db_user = db.query(User).filter(User.ma_nguoi_dung == user.ma_nguoi_dung).first()
    if not db_user:
        raise LookupError("Không tìm thấy tài khoản")
    if not verify_password(old_password or "", db_user.mat_khau_hash):
        raise ValueError("Mật khẩu hiện tại không chính xác")
    pw = (new_password or "").strip()
    if len(pw) < 6:
        raise ValueError("Mật khẩu mới phải có ít nhất 6 ký tự")
    if pw == (old_password or "").strip():
        raise ValueError("Mật khẩu mới phải khác mật khẩu hiện tại")
    db_user.mat_khau_hash = hash_password(pw)
    db.commit()
    db.refresh(db_user)
    return db_user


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
