"""密码哈希与 Token 签发（标准库 PBKDF2 + PyJWT，无额外重量级依赖）。"""

import hashlib
import hmac
import os
from datetime import datetime, timedelta, timezone

import jwt

from app.core.config import get_settings

PWD_ITERATIONS = 100_000
TOKEN_EXPIRE_DAYS = 7


def hash_password(plain: str) -> str:
    salt = os.urandom(16)
    digest = hashlib.pbkdf2_hmac("sha256", plain.encode(), salt, PWD_ITERATIONS)
    return f"pbkdf2${PWD_ITERATIONS}${salt.hex()}${digest.hex()}"


def verify_password(plain: str, stored: str) -> bool:
    try:
        _, iters, salt_hex, digest_hex = stored.split("$")
        digest = hashlib.pbkdf2_hmac(
            "sha256", plain.encode(), bytes.fromhex(salt_hex), int(iters)
        )
        return hmac.compare_digest(digest.hex(), digest_hex)
    except (ValueError, AttributeError):
        return False


def create_token(user_id: int) -> str:
    payload = {
        "sub": str(user_id),
        "exp": datetime.now(timezone.utc) + timedelta(days=TOKEN_EXPIRE_DAYS),
    }
    # SECRET 未配置时从进程随机生成（重启后所有 Token 失效，课程演示可接受；
    # 生产部署应在 .env 配置 SECRET_KEY）
    secret = get_settings().secret_key or os.urandom(32).hex()
    return jwt.encode(payload, secret, algorithm="HS256")


def decode_token(token: str) -> int | None:
    try:
        secret = get_settings().secret_key or os.urandom(32).hex()
        payload = jwt.decode(token, secret, algorithms=["HS256"])
        return int(payload["sub"])
    except (jwt.PyJWTError, KeyError, ValueError):
        return None
