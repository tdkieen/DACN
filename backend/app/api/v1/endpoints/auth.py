from typing import List
from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session

from app.api.deps import get_current_user, require_roles
from app.core.database import get_db
from app.models.user import User
from app.schemas.user import ChangePasswordRequest, Token, UserCreate, UserLogin, UserOut, UserUpdate
from app.services.auth_service import (
    change_own_password,
    create_user,
    list_users,
    login_and_generate_token,
    update_user,
)

router = APIRouter()


@router.post("/login", response_model=Token, summary="Đăng nhập nhận JWT Token")
def login(credentials: UserLogin, db: Session = Depends(get_db)):
    token = login_and_generate_token(db, credentials)
    if not token:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Email hoặc mật khẩu không chính xác (hoặc tài khoản đã bị khóa)"
        )
    return token


@router.get("/me", response_model=UserOut, summary="Thông tin người dùng hiện tại (theo JWT)")
def get_me(current_user: User = Depends(get_current_user)):
    return UserOut.model_validate(current_user)


@router.post("/change-password", summary="Người dùng đang đăng nhập tự đổi mật khẩu của chính mình")
def change_password(
    data: ChangePasswordRequest,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    try:
        change_own_password(db, current_user, data.mat_khau_cu, data.mat_khau_moi)
        return {"message": "Đã đổi mật khẩu thành công"}
    except LookupError as e:
        raise HTTPException(status_code=404, detail=str(e))
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))


@router.get("/users", response_model=List[UserOut], summary="Danh sách tài khoản người dùng (chỉ ADMIN)")
def read_users(
    db: Session = Depends(get_db),
    current_user: User = Depends(require_roles("ADMIN")),
):
    return list_users(db)


@router.post("/users", response_model=UserOut, status_code=201, summary="Tạo tài khoản người dùng mới (chỉ ADMIN)")
def register_user(
    data: UserCreate,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_roles("ADMIN")),
):
    try:
        user = create_user(db, data)
        return UserOut.model_validate(user)
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))


@router.patch("/users/{user_id}", response_model=UserOut, summary="Đổi vai trò, khóa/mở khóa hoặc cập nhật tài khoản (chỉ ADMIN)")
def patch_user(
    user_id: int,
    data: UserUpdate,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_roles("ADMIN")),
):
    actor = current_user if isinstance(current_user, User) else None
    try:
        user = update_user(db, user_id=user_id, data=data, actor=actor)
        return UserOut.model_validate(user)
    except LookupError as e:
        raise HTTPException(status_code=404, detail=str(e))
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))
