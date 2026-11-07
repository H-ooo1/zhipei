from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.models import AdaptationCheck, Order, Product, RiskAssessment, User, risk_label
from app.services.rule_engine import check_adaptation

router = APIRouter()

QUESTIONNAIRE_WEIGHTS = {
    # 五道题各 20 分：1-5 选项对应 20/40/60/80/100 中的该档
    # score → 等级：<=40 C1, <=60 C2, <=75 C3, <=90 C4, 其余 C5
}


def score_to_level(score: int) -> int:
    if score <= 40:
        return 1
    if score <= 60:
        return 2
    if score <= 75:
        return 3
    if score <= 90:
        return 4
    return 5


class AssessmentIn(BaseModel):
    user_id: int
    answers: dict = Field(description="问卷原始作答，如 {'q1': 3, 'q2': 5}")
    score: int = Field(ge=0, le=100, description="前端计分或后端复算的总分")


@router.post("/api/assessment", summary="提交风险测评，落库并返回等级")
def submit_assessment(body: AssessmentIn, db: Session = Depends(get_db)):
    if not db.get(User, body.user_id):
        raise HTTPException(404, "用户不存在")
    level = score_to_level(body.score)
    rec = RiskAssessment(
        user_id=body.user_id,
        answers=body.answers,
        score=body.score,
        risk_level=level,
        source="questionnaire",
    )
    db.add(rec)
    db.commit()
    return {"assessment_id": rec.id, "risk_level": level, "risk_label": risk_label(level)}


class AdaptationIn(BaseModel):
    user_id: int
    product_id: int
    amount: float = Field(gt=0, description="模拟买入金额")


@router.post("/api/adaptation-check", summary="下单前适配性检查（主流程接口）")
def adaptation_check(body: AdaptationIn, db: Session = Depends(get_db)):
    product = db.get(Product, body.product_id)
    if not product:
        raise HTTPException(404, "产品不存在")

    # 取该用户最近一次有效测评等级（含行为特征修正后的结果）
    latest = (
        db.query(RiskAssessment)
        .filter(RiskAssessment.user_id == body.user_id)
        .order_by(RiskAssessment.assessed_at.desc())
        .first()
    )
    if not latest:
        raise HTTPException(400, "该用户尚未完成风险测评，请先完成问卷")

    result = check_adaptation(latest.risk_level, product.risk_level)

    order = Order(user_id=body.user_id, product_id=product.id, direction="buy",
                  amount=body.amount,
                  status="accepted" if result.decision == "allow" else
                         ("pending_review" if result.decision == "block" else "accepted"))
    db.add(order)
    db.flush()

    check = AdaptationCheck(
        user_id=body.user_id,
        order_id=order.id,
        user_risk_level=latest.risk_level,
        product_risk_level=product.risk_level,
        decision=result.decision,
        rule_id=result.rule_id,
        reason_text=result.reason_text,
        ai_explanation="",  # TODO: 调 LLM 生成个性化说明；超时/失败留空并记 ai_source=none（降级方案）
        ai_source="none",
    )
    db.add(check)
    db.commit()
    return {
        "order_id": order.id,
        "check_id": check.id,
        "decision": result.decision,
        "rule_id": result.rule_id,
        "reason": result.reason_text,
        "user_risk": risk_label(latest.risk_level),
        "product_risk": risk_label(product.risk_level),
    }
