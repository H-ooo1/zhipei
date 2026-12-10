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
    """按偏好生成 10 题作答（键 "0".."9"，选项 1-5）——与线上接口完全同口径。"""
    import random
    base = max(1, min(5, pref))
    return {str(i): max(1, min(5, base + random.choice([-1, 0, 0, 1]))) for i in range(10)}


def score_of(answers: dict) -> int:
    # 复用线上评分公式：Σ(选项×2)——10 题满分 100（routes.submit_assessment 同款）
    return sum(v * 2 for v in answers.values())


def level_of(score: int) -> int:
    # 复用线上等级映射：score_to_level（每 10 分一档 C1-C10）
    return min(10, max(1, __import__("math").ceil(score / 10)))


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
        # 演示数据的买卖配对偏好：保守用户多买低风险，激进用户敢碰高波动（先按等级过滤，空则降级低风险池）
        candidates = [p for p in products
                      if abs(p.risk_level * 2 - 1 - level) <= 6]
        product = rng.choice(candidates or [p for p in products if p.risk_level <= 2] or products)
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

        # 线上费用模型：佣金（费率，下限5元）+ 过户费 0.001%（双边）
        broker_fee = max(round(amount * product.commission_rate, 2), 5.0)
        transfer_fee = round(amount * 0.00001, 2)
        commission = round(broker_fee + transfer_fee, 2)
        # 整手口径（与线上一致）：lots×100
        _lots = max(1, int(amount // (100 * product.latest_price)))
        quantity = float(_lots * 100)
        amount = round(_lots * 100 * product.latest_price, 2)
        if result.decision in ("allow", "warn"):
            db.add(Trade(order_id=order.id, user_id=user.id, product_id=product.id,
                         quantity=quantity, price=product.latest_price,
                         amount=amount, commission=commission))
            # 扣减账户余额（本金+费用）——与线上成交口径一致
            user.balance = round(user.balance - amount - commission, 2)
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
