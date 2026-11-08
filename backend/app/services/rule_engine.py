"""适配性检查规则引擎（业务主轴）。

设计原则：拦截/警示决策由确定性规则给出，可解释、可测试；
AI 只负责在规则结果之上生成个性化解释文案，不参与决策。

风险标尺：用户等级为 10 级细分（C1 最保守 ~ C10 最激进）；
产品仍为 5 档（R1-R5），判定时折算到 10 级标尺：有效等级 E = 产品档位×2−1。
折算后语义与原 5 档矩阵完全一致（R5 在细分标尺上占据 C9-C10 的门槛）。
"""

from dataclasses import dataclass


@dataclass
class RuleResult:
    decision: str  # allow / warn / block
    rule_id: str
    reason_text: str


def product_effective_level(product_risk_level: int) -> int:
    """产品 5 档 → 用户 10 级标尺上的有效等级门槛（R1→1, R2→3, R3→5, R4→7, R5→9）。"""
    return product_risk_level * 2 - 1


def check_adaptation(user_risk_level: int, product_risk_level: int,
                     product_label: str | None = None) -> RuleResult:
    """判定。product_risk_level 传产品的 5 档等级（内部自动折算）；
    product_label 为展示用的产品等级标签（如 "R5"），缺省按档位生成。"""
    eff = product_effective_level(product_risk_level)
    label = product_label or f"R{product_risk_level}"
    gap = eff - user_risk_level

    if gap <= 0:
        return RuleResult(
            decision="allow",
            rule_id="R-MATCH-01",
            reason_text=(
                f"您的风险承受能力等级为 C{user_risk_level}，"
                f"目标产品风险等级为 {label}，"
                f"产品风险不高于您的承受能力，符合适当性匹配要求。"
            ),
        )
    if gap == 1:
        return RuleResult(
            decision="warn",
            rule_id="R-OVER-01",
            reason_text=(
                f"您的风险承受能力等级为 C{user_risk_level}，"
                f"目标产品风险等级为 {label}，"
                f"略微超出您的承受能力。请确认已充分了解产品风险后谨慎参与，"
                f"该笔操作将记录留痕。"
            ),
        )
    return RuleResult(
        decision="block",
        rule_id="R-OVER-02",
        reason_text=(
            f"您的风险承受能力等级为 C{user_risk_level}，"
            f"目标产品风险等级为 {label}，"
            f"明显超出您的承受能力。根据适当性管理规定，"
            f"本笔交易被拦截；如坚持购买，请提交人工复核申请。"
        ),
    )
