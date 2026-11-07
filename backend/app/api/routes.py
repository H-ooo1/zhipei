from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app.api.deps import get_current_user
from app.core.database import get_db
from app.models import AdaptationCheck, Order, Product, ReviewTask, RiskAssessment, User, risk_label
from app.services import llm_service
from app.services.rule_engine import check_adaptation

router = APIRouter()


@router.get("/api/products", summary="可交易标的列表（模拟盘）")
def list_products(db: Session = Depends(get_db)):
    products = db.query(Product).order_by(Product.risk_level, Product.code).all()
    return [
        {
            "id": p.id,
            "code": p.code,
            "name": p.name,
            "product_type": p.product_type,
            "risk_level": p.risk_level,
            "risk_label": risk_label(p.risk_level),
            "commission_rate": p.commission_rate,
            "management_fee_rate": p.management_fee_rate,
            "latest_price": p.latest_price,
        }
        for p in products
    ]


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
    answers: dict = Field(description="问卷原始作答，如 {'q1': 3, 'q2': 5}")
    score: int = Field(ge=0, le=100, description="前端计分或后端复算的总分")


@router.post("/api/assessment", summary="提交风险测评（需登录），落库并返回等级")
def submit_assessment(
    body: AssessmentIn,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    level = score_to_level(body.score)
    rec = RiskAssessment(
        user_id=user.id,
        answers=body.answers,
        score=body.score,
        risk_level=level,
        source="questionnaire",
    )
    db.add(rec)
    db.commit()
    return {"assessment_id": rec.id, "risk_level": level, "risk_label": risk_label(level)}


class AdaptationIn(BaseModel):
    product_id: int
    amount: float = Field(gt=0, description="模拟买入金额")


@router.post("/api/adaptation-check", summary="下单前适配性检查（主流程接口，需登录）")
def adaptation_check(
    body: AdaptationIn,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    product = db.get(Product, body.product_id)
    if not product:
        raise HTTPException(404, "产品不存在")

    # 取该用户最近一次有效测评等级（含行为特征修正后的结果）
    latest = (
        db.query(RiskAssessment)
        .filter(RiskAssessment.user_id == user.id)
        .order_by(RiskAssessment.assessed_at.desc())
        .first()
    )
    if not latest:
        raise HTTPException(400, "您尚未完成风险测评，请先完成问卷")

    result = check_adaptation(latest.risk_level, product.risk_level)

    order = Order(user_id=user.id, product_id=product.id, direction="buy",
                  amount=body.amount,
                  status="accepted" if result.decision == "allow" else
                         ("pending_review" if result.decision == "block" else "accepted"))
    db.add(order)
    db.flush()

    # AI 个性化解释（增强项）：引用测评依据与行为特征；失败自动降级离线模板
    over_risk_attempts = (
        db.query(AdaptationCheck)
        .filter(
            AdaptationCheck.user_id == user.id,
            AdaptationCheck.decision != "allow",
        )
        .count()
    )
    explanation, ai_source = llm_service.generate_explanation({
        "user_risk_level": latest.risk_level,
        "score": latest.score,
        "answers": latest.answers,
        "over_risk_attempts": over_risk_attempts,
        "product_name": product.name,
        "product_code": product.code,
        "product_risk_level": product.risk_level,
        "decision": result.decision,
        "rule_id": result.rule_id,
    })

    check = AdaptationCheck(
        user_id=user.id,
        order_id=order.id,
        user_risk_level=latest.risk_level,
        product_risk_level=product.risk_level,
        decision=result.decision,
        rule_id=result.rule_id,
        reason_text=result.reason_text,
        ai_explanation=explanation,
        ai_source=ai_source,
    )
    db.add(check)
    db.flush()

    # 超两级拦截 → 自动生成人工复核任务（完整闭环：拦截→复核→处置）
    if result.decision == "block":
        db.add(ReviewTask(adaptation_check_id=check.id, status="pending"))
    db.commit()
    return {
        "order_id": order.id,
        "check_id": check.id,
        "decision": result.decision,
        "rule_id": result.rule_id,
        "reason": result.reason_text,
        "ai_explanation": explanation,
        "ai_source": ai_source,
        "user_risk": risk_label(latest.risk_level),
        "product_risk": risk_label(product.risk_level),
    }
