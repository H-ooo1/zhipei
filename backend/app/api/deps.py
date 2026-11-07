"""认证依赖：从 Authorization: Bearer <token> 解出当前用户。"""

from fastapi import Depends, HTTPException
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.security import decode_token
from app.models import User

_scheme = HTTPBearer(auto_error=False)


def get_current_user(
    cred: HTTPAuthorizationCredentials | None = Depends(_scheme),
    db: Session = Depends(get_db),
) -> User:
    if cred is None:
        raise HTTPException(401, "未登录，请先登录")
    user_id = decode_token(cred.credentials)
    if user_id is None:
        raise HTTPException(401, "登录已过期，请重新登录")
    user = db.get(User, user_id)
    if not user:
        raise HTTPException(401, "用户不存在")
    return user
