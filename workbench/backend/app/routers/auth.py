"""认证路由：登录、当前用户。"""

from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel
from sqlalchemy.orm import Session

from .. import errors
from ..auth import create_session, get_current_user, verify_password
from ..db import get_db
from ..models import User
from ..schemas import UserOut

router = APIRouter(tags=["auth"])


class LoginIn(BaseModel):
    username: str
    password: str


@router.post("/auth/login")
def login(body: LoginIn, db: Session = Depends(get_db)) -> dict:
    user = db.query(User).filter(User.username == body.username).first()
    if user is None or not verify_password(body.password, user.password_hash):
        raise HTTPException(
            status.HTTP_401_UNAUTHORIZED,
            detail=errors.err(errors.AUTH_INVALID_CREDENTIALS, "用户名或密码错误"),
        )
    token = create_session(db, user)
    return {"user": UserOut.model_validate(user), "token": token}


@router.get("/me")
def me(user: User = Depends(get_current_user)) -> UserOut:
    return UserOut.model_validate(user)
