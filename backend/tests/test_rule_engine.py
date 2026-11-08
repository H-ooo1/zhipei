"""规则引擎单元测试：适配判定矩阵（10 级细分标尺 × 产品 5 档折算）。

标尺：用户 C1-C10；产品 R1-R5 折算有效门槛 E=R×2−1（R1→1 … R5→9）。
"""

import pytest

from app.services.rule_engine import check_adaptation, product_effective_level


def test_product_scale_mapping():
    """TC-01 产品 5 档折算映射正确。"""
    assert [product_effective_level(i) for i in (1, 2, 3, 4, 5)] == [1, 3, 5, 7, 9]


@pytest.mark.parametrize(
    "user_level, product_level, expected_decision, expected_rule",
    [
        (10, 5, "allow", "R-MATCH-01"),  # TC-02 满级用户买最高风险
        (9, 5, "allow", "R-MATCH-01"),   # TC-03 恰好达到 R5 门槛（细分边界）
        (8, 5, "warn", "R-OVER-01"),     # TC-04 差一级门槛 → 警示
        (7, 5, "block", "R-OVER-02"),    # TC-05 差两级门槛 → 拦截
        (1, 1, "allow", "R-MATCH-01"),   # TC-06 最低等级买最低风险
        (3, 1, "allow", "R-MATCH-01"),   # TC-07 高于产品档 → 永远放行
        (10, 1, "allow", "R-MATCH-01"),  # TC-08 极端：满级买货基
        (4, 3, "warn", "R-OVER-01"),     # TC-09 C4 买 R3（门槛5）→ 警示
        (3, 3, "block", "R-OVER-02"),    # TC-10 C3 买 R3（门槛5）→ 拦截
        (2, 3, "block", "R-OVER-02"),    # TC-11 C2 买 R3 → 拦截
        (4, 2, "allow", "R-MATCH-01"),   # TC-12 C4 买 R2（门槛3）→ 放行
        (1, 2, "block", "R-OVER-02"),    # TC-13 C1 买 R2（门槛3）→ 拦截
        (1, 3, "block", "R-OVER-02"),    # TC-14 C1 买 R3（门槛5）→ 拦截
    ],
)
def test_rule_matrix(user_level, product_level, expected_decision, expected_rule):
    result = check_adaptation(user_level, product_level)
    assert result.decision == expected_decision
    assert result.rule_id == expected_rule
    # 每条结果必须带可解释的判定依据（业务主轴要求）
    assert result.reason_text
    assert f"C{user_level}" in result.reason_text


def test_rule_reason_mentions_levels():
    """TC-15 判定依据引用具体等级与产品标签（可解释性）。"""
    result = check_adaptation(3, 5, product_label="R5")
    assert "C3" in result.reason_text and "R5" in result.reason_text
