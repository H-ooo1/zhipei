"""适配性检查规则引擎（业务主轴）。

设计原则：拦截/警示决策由确定性规则给出，可解释、可测试；
AI 只负责在规则结果之上生成个性化解释文案，不参与决策。
"""

from dataclasses import dataclass


@dataclass
class RuleResult:
    decision: str  # allow / warn / block
    rule_id: str
    reason_text: str


# 用户风险等级(1-5) 与 产品风险等级(1-5) 的判定矩阵
#   产品等级 <= 用户等级            → 允许（适配）
#   产品等级 == 用户等级 + 1        → 警示（超一级，提示后可继续）
#   产品等级 >= 用户等级 + 2        → 拦截（超两级，转人工复核通道留痕）


def check_adaptation(user_risk_level: int, product_risk_level: int) -> RuleResult:
    gap = product_risk_level - user_risk_level

    if gap <= 0:
        return RuleResult(
            decision="allow",
            rule_id="R-MATCH-01",
            reason_text=(
                f"您的风险承受能力等级为 C{user_risk_level}，"
                f"目标产品风险等级为 R{product_risk_level}，"
                f"产品风险不高于您的承受能力，符合适当性匹配要求。"
            ),
        )
    if gap == 1:
        return RuleResult(
            decision="warn",
            rule_id="R-OVER-01",
            reason_text=(
                f"您的风险承受能力等级为 C{user_risk_level}，"
                f"目标产品风险等级为 R{product_risk_level}，"
                f"超出您的承受能力一级。请确认已充分了解产品风险后谨慎参与，"
                f"该笔操作将记录留痕。"
            ),
        )
    return RuleResult(
        decision="block",
        rule_id="R-OVER-02",
        reason_text=(
            f"您的风险承受能力等级为 C{user_risk_level}，"
            f"目标产品风险等级为 R{product_risk_level}，"
            f"超出您的承受能力两级及以上。根据适当性管理规定，"
            f"本笔交易被拦截；如坚持购买，请提交人工复核申请。"
        ),
    )
