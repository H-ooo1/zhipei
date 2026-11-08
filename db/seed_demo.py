"""演示数据生成：一键造出"有血有肉"的评审演示数据。

生成内容：6 个演示用户（密码均为 demo123456，其中一人复核员）、
每人风险测评、跨等级的模拟订单（含放行/警示/拦截三种判定）、
成交与持仓、拦截自动复核任务、审计日志。

用法（项目根目录）：python db/seed_demo.py   # 幂等：已存在的用户跳过
"""

import random
import sys
from datetime import datetime, timedelta
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent / "backend"))

from sqlalchemy import select  # noqa: E402

from app.core.database import SessionLocal  # noqa: E402
from app.core.security import hash_password  # noqa: E402
from app.models import (  # noqa: E402
    AdaptationCheck, AuditLog, Order, Position, Product, ReviewTask,
    RiskAssessment, Trade, User,
)
from app.services.rule_engine import check_adaptation  # noqa: E402

DEMO_USERS = [
    # (username, nickname, is_reviewer, 问卷偏好 1-5, 交易风格)
    ("demo_chen", "陈同学（保守型）", 0, 1, "cautious"),
    ("demo_liu", "刘同学（稳健型）", 0, 2, "steady"),
    ("demo_wang", "王同学（平衡型）", 0, 3, "balanced"),
    ("demo_zhao", "赵同学（成长型）", 0, 4, "growth"),
    ("demo_sun", "孙同学（激进型）", 0, 5, "aggressive"),
    ("demo_fang", "方老师（复核员）", 1, 3, "balanced"),
]

PASSWORD = "demo123456"
AMOUNTS = [500, 1000, 2000, 3000, 5000]


def make_answers(pref: int) -> dict:
    """按偏好生成十题作答（0-4 索引），带轻微抖动。"""
    base = pref - 1
    return {str(i): max(0, min(4, base + random.choice([-1, 0, 0, 1]))) for i in range(10)}


def score_of(answers: dict) -> int:
    return sum(v * 10 for v in answers.values())  # 与线上公式一致：总分 10-100


def level_of(score: int) -> int:
    import math

    return min(10, max(1, math.ceil(score / 10)))


def seed_user(db, username, nickname, is_reviewer, pref, style):
    if db.execute(select(User).where(User.username == username)).scalar_one_or_none():
        print(f"  跳过（已存在）: {username}")
        return None
    user = User(username=username, password_hash=hash_password(PASSWORD),
                nickname=nickname, is_reviewer=is_reviewer)
    db.add(user)
    db.flush()

    answers = make_answers(pref)
    score = score_of(answers)
    level = level_of(score)
    db.add(RiskAssessment(user_id=user.id, answers=answers, score=score,
                          risk_level=level, source="questionnaire"))

    products = db.execute(select(Product)).scalars().all()
    rng = random.Random(username)

        for _ in range(rng.randint(3, 6)):
            product = rng.choice(products)
            # 演示数据的买卖配对偏好：保守用户多买低风险，激进用户敢碰高波动
            candidates = [p for p in products
                          if abs(p.risk_level * 2 - 1 - level) <= 6]
            product = rng.choice(candidates or products)
        amount = rng.choice(AMOUNTS)
        result = check_adaptation(level, product.risk_level)

        if result.decision == "block":
            status = "pending_review"
        else:
            status = "filled"

        order = Order(user_id=user.id, product_id=product.id, direction="buy",
                      amount=amount, status=status)
        db.add(order)
        db.flush()

        commission = round(amount * product.commission_rate, 2)
        quantity = round(amount / product.latest_price, 4)
        if result.decision in ("allow", "warn"):
            db.add(Trade(order_id=order.id, user_id=user.id, product_id=product.id,
                         quantity=quantity, price=product.latest_price,
                         amount=amount, commission=commission))
            position = db.execute(
                select(Position).where(Position.user_id == user.id,
                                       Position.product_id == product.id)
            ).scalar_one_or_none()
            if position is None:
                db.add(Position(user_id=user.id, product_id=product.id,
                                quantity=quantity, principal=amount,
                                commission_paid=commission))
            else:
                position.quantity += quantity
                position.principal = round(position.principal + amount, 2)
                position.commission_paid = round(position.commission_paid + commission, 2)

        check = AdaptationCheck(
            user_id=user.id, order_id=order.id,
            user_risk_level=level, product_risk_level=product.risk_level,
            decision=result.decision, rule_id=result.rule_id,
            reason_text=result.reason_text,
            ai_explanation="", ai_source="offline_template",  # 种子数据走离线模板，不烧额度
        )
        db.add(check)
        db.flush()

        if result.decision == "block":
            db.add(ReviewTask(adaptation_check_id=check.id, status="pending"))

        db.add(AuditLog(user_id=user.id, action="place_order",
                        detail={"product": product.code, "amount": amount,
                                "decision": result.decision, "rule": result.rule_id}))

    print(f"  生成: {username}（{nickname}, C{level}）")
    return user


def main():
    random.seed(2026)
    db = SessionLocal()
    try:
        print("生成演示数据（幂等，可重复执行）：")
        for row in DEMO_USERS:
            seed_user(db, *row)
        # 更新时间错开一点，审计表看起来更自然
        db.execute(select(Order).limit(1))  # 触发连接有效性
        db.commit()
        stats = {}
        for name, col in [("订单", Order), ("成交", Trade), ("快照", AdaptationCheck),
                          ("复核任务", ReviewTask), ("审计", AuditLog)]:
            stats[name] = db.query(col).count()
        print("完成。当前总量:", "，".join(f"{k} {v} 条" for k, v in stats.items()))
        print(f"演示账号密码均为 {PASSWORD}；复核员：demo_fang")
    finally:
        db.close()


if __name__ == "__main__":
    main()
