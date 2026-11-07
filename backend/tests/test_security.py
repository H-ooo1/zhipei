"""评分映射与安全模块单元测试（边界值）。"""

import pytest

from app.api.routes import score_to_level
from app.core.security import create_token, decode_token, hash_password, verify_password


@pytest.mark.parametrize(
    "score, expected_level",
    [
        (0, 1), (20, 1), (40, 1),      # TC-10 C1 下界
        (41, 2), (60, 2),              # TC-11 C2 边界
        (61, 3), (75, 3),              # TC-12 C3 边界
        (76, 4), (90, 4),              # TC-13 C4 边界
        (91, 5), (100, 5),             # TC-14 C5 上界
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
