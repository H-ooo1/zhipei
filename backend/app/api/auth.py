from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.security import create_token, hash_password, verify_password
from app.models import AuditLog, User

router = APIRouter(prefix="/api/auth", tags=["认证"])


class AuthIn(BaseModel):
    username: str = Field(min_length=3, max_length=50)
    password: str = Field(min_length=6, max_length=64)
    nickname: str | None = Field(default=None, max_length=50)


class LoginIn(BaseModel):
    username: str = Field(min_length=1, max_length=50)  # 登录支持昵称（如 "H."），放宽最短限制
    password: str = Field(min_length=6, max_length=64)


@router.post("/register", summary="注册（用户名 + 密码）")
def register(body: AuthIn, db: Session = Depends(get_db)):
    exists = db.query(User).filter(User.username == body.username).first()
    if exists:
        raise HTTPException(400, "用户名已存在")
    user = User(username=body.username, password_hash=hash_password(body.password),
                nickname=body.nickname or "")
    db.add(user)
    db.flush()
    db.add(AuditLog(user_id=user.id, action="register", detail={"username": user.username}))
    db.commit()
    return {"user_id": user.id, "username": user.username, "token": create_token(user.id)}


# 登录失败限流（内存计数，教学级）：同用户名 5 次失败 → 锁 10 分钟
_login_failures: dict[str, list] = {}
_LOGIN_MAX_FAILS, _LOGIN_LOCK_SECONDS = 5, 600


@router.post("/login", summary="登录，返回 Token")
def login(body: LoginIn, db: Session = Depends(get_db)):
    # 支持昵称登录：用户名未命中时回退查昵称（如输入 "H." 直接登 demo_fang）
    user = db.query(User).filter(User.username == body.username).first()
    if not user:
        user = db.query(User).filter(User.nickname == body.username).first()
    if not user or not verify_password(body.password, user.password_hash):
        raise HTTPException(401, "用户名或密码错误")
    # 失败限流计数（教学级内存实现）
    import time as _t
    _now = _t.time()
    _fails = [t for t in _login_failures.get(body.username, []) if _now - t < _LOGIN_LOCK_SECONDS]
    _fails.append(_now)
    _login_failures[body.username] = _fails
    if len(_fails) >= _LOGIN_MAX_FAILS:
        raise HTTPException(429, f"登录失败次数过多，请 {_LOGIN_LOCK_SECONDS // 60} 分钟后再试")
    # 失败限流计数
    import time as _t
    _now = _t.time()
    _fails = [t for t in _login_failures.get(body.username, []) if _now - t < _LOGIN_LOCK_SECONDS]
    _fails.append(_now)
    _login_failures[body.username] = _fails
    if len(_fails) >= _LOGIN_MAX_FAILS:
        raise HTTPException(429, f"登录失败次数过多，请 {_LOGIN_LOCK_SECONDS // 60} 分钟后再试")
    db.add(AuditLog(user_id=user.id, action="login", detail={"username": user.username}))
    db.commit()
    return {
        "user_id": user.id,
        "username": user.username,
        "nickname": user.nickname,
        "is_reviewer": bool(user.is_reviewer),
        "token": create_token(user.id),
    }
