"""规则引擎单元测试：适配判定矩阵（正常/边界全覆盖）。"""

import pytest

from app.services.rule_engine import check_adaptation


@pytest.mark.parametrize(
    "user_level, product_level, expected_decision, expected_rule",
    [
        (3, 3, "allow", "R-MATCH-01"),   # TC-01 恰好匹配
        (5, 1, "allow", "R-MATCH-01"),   # TC-02 用户等级远高于产品
        (4, 3, "allow", "R-MATCH-01"),   # TC-03 高一级用户买低风险产品
        (2, 3, "warn", "R-OVER-01"),     # TC-04 超一级 → 警示
        (1, 2, "warn", "R-OVER-01"),     # TC-05 最低等级用户超一级 → 警示
        (1, 3, "block", "R-OVER-02"),    # TC-06 超两级 → 拦截
        (1, 5, "block", "R-OVER-02"),    # TC-07 超四级 → 拦截
        (2, 5, "block", "R-OVER-02"),    # TC-08 超三级 → 拦截
    ],
)
def test_rule_matrix(user_level, product_level, expected_decision, expected_rule):
    result = check_adaptation(user_level, product_level)
    assert result.decision == expected_decision
    assert result.rule_id == expected_rule
    # 每条结果必须带可解释的判定依据（业务主轴要求）
    assert result.reason_text
    assert "C" in result.reason_text and "R" in result.reason_text


def test_rule_reason_mentions_levels():
    """TC-09 判定依据引用了具体等级（可解释性）。"""
    result = check_adaptation(1, 5)
    assert "C1" in result.reason_text and "R5" in result.reason_text
