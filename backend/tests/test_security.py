"""评分映射与安全模块单元测试（边界值）。"""

import pytest

from app.api.routes import score_to_level
from app.core.security import create_token, decode_token, hash_password, verify_password


@pytest.mark.parametrize(
    "score, expected_level",
    [
        (0, 1), (10, 1),              # TC-16 C1（含 0 分钳制）
        (11, 2), (20, 2),             # TC-17 C2 边界
        (55, 6),                      # TC-18 中段抽查
        (91, 10), (100, 10),          # TC-19 C10 上界
    ],
)
def test_score_to_level_boundaries(score, expected_level):
    assert score_to_level(score) == expected_level


def test_password_hash_roundtrip():
    """TC-15 密码哈希可验证、明文不等、盐随机。"""
    h1 = hash_password("abc12345")
    h2 = hash_password("abc12345")
    assert h1 != h2, "同密码两次哈希应不同（随机盐）"
    assert "abc12345" not in h1
    assert verify_password("abc12345", h1)
    assert not verify_password("wrong-password", h1)


def test_token_roundtrip_and_tamper():
    """TC-16 Token 签发/解析一致，篡改后拒绝。"""
    token = create_token(42)
    assert decode_token(token) == 42
    assert decode_token(token + "x") is None
    assert decode_token("not-a-token") is None
