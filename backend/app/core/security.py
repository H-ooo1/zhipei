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
    return jwt.encode(payload, _get_secret(), algorithm="HS256")


def decode_token(token: str) -> int | None:
    try:
        payload = jwt.decode(token, _get_secret(), algorithms=["HS256"])
        return int(payload["sub"])
    except (jwt.PyJWTError, KeyError, ValueError):
        return None


# 签发与校验必须用同一密钥：优先 .env 的 SECRET_KEY；
# 未配置时退化为「进程内固定」的随机密钥（重启即全员掉线，演示可接受）
_fallback_secret = ""


def _get_secret() -> str:
    global _fallback_secret
    configured = get_settings().secret_key
    if configured:
        return configured
    if not _fallback_secret:
        _fallback_secret = os.urandom(32).hex()
    return _fallback_secret
