from datetime import datetime

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field, model_validator
from sqlalchemy.orm import Session
from sqlalchemy import func

from app.api.deps import get_current_user
from app.core.config import ACCOUNT_INITIAL_CASH, settings
from app.core.database import get_db
from app.models import (AdaptationCheck, AuditLog, Order, Position, PriceAlert, Product, WatchlistItem,
                        ReviewTask, RiskAssessment, Trade, User, risk_label, user_level_label)
from app.services import llm_service, quant
from app.services import risk_model
from app.services.rule_engine import check_adaptation

router = APIRouter()


@router.get("/api/products", summary="标的列表（默认精选池；传 search 可搜全 A 股 5000+）")
def list_products(search: str = "", type: str = "", limit: int = 60,  # limit 上限 200 钳制
                  db: Session = Depends(get_db)):
    limit = min(max(limit, 1), 200)  # 上限钳制（防一次拉全池 5000+）
    q = db.query(Product)
    if search.strip():
        kw = search.strip()
        # 名称匹配用去空格比对（防御源数据名称带空格如"金 螳 螂"）
        q = q.filter(Product.code.contains(kw)
                     | (func.replace(func.replace(Product.name, " ", ""), "　", "").contains(kw)))
    else:
        q = q.filter(Product.curated == 1)
    if type:
        q = q.filter(Product.product_type == type)
    items = (q.order_by(Product.curated.desc(), Product.risk_level, Product.code)
             .limit(max(1, min(limit, 200)))
             .all())
    # 收盘后：直接用库内收盘价（零外呼，响应<50ms）；盘中才批量拉实时价
    if quant._market_now()["phase"] == "trading":
        quotes = quant.tx_quotes([p.code for p in items])
    else:
        quotes = {}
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
            "latest_price": (quotes.get(p.code) or {}).get("price") or p.latest_price,
            "curated": bool(p.curated),
        }
        for p in items
    ]


def _audit_detail(detail: dict, cap: int = 800) -> dict:
    """审计 detail JSON 限大小：超长字段截断（防大对象入库膨胀）。"""
    import json as _json
    raw = _json.dumps(detail, ensure_ascii=False, default=str)
    if len(raw) <= cap:
        return detail
    return {"truncated": True, "preview": raw[:cap]}


def score_to_level(score: int) -> int:
    """10 级细分：得分 10-100 → C1-C10（每 10 分一档）。"""
    import math

    return min(10, max(1, math.ceil(score / 10)))


class AssessmentIn(BaseModel):
    answers: dict[str, int] = Field(description="问卷原始作答，如 {'q1': 3, 'q2': 5}（每题选项 1-5）")
    score: int | None = Field(default=None, ge=0, le=100, description="(已废弃)前端计分——服务端复算为准")

    @model_validator(mode="after")
    def _check_answers(self):
        # 问卷固定 10 题，键为数字索引 "0".."9"（与前端 Assessment.vue 完全一致）
        if len(self.answers) != 10:
            raise ValueError(f"问卷固定 10 题，实际提交 {len(self.answers)} 题")
        if not all(k.isdigit() and 0 <= int(k) <= 9 for k in self.answers):
            raise ValueError("题目键名必须为 0-9")
        for q, v in self.answers.items():
            if not (1 <= int(v) <= 5):
                raise ValueError(f"选项越界：{q}={v}（合法范围 1-5）")
        return self


@router.get("/api/assessment/history", summary="测评历史轨迹（等级随时间变化）")
def assessment_history(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    recs = (db.query(RiskAssessment)
            .filter(RiskAssessment.user_id == user.id)
            .order_by(RiskAssessment.assessed_at)
            .all())
    return {"available": True, "points": [{
        "date": (r.assessed_at.date().isoformat() if r.assessed_at else ""),
        "level": r.risk_level,
        "score": r.score,
        "label": f"C{r.risk_level}",  # 用户等级为10级制，直接C标尺展示
    } for r in recs]}


@router.post("/api/assessment", summary="提交风险测评（需登录），落库并返回等级")
def submit_assessment(
    body: AssessmentIn,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    # 当日冷却：同一天重复提交 → 拒绝（防反复答题把等级刷高再买高风险产品的套利）
    import datetime as _dt
    _day_start = _dt.datetime.combine(_dt.date.today(), _dt.time.min)
    _today_last = (db.query(RiskAssessment)
                   .filter(RiskAssessment.user_id == user.id, RiskAssessment.assessed_at >= _day_start)
                   .order_by(RiskAssessment.assessed_at.desc()).first())
    if _today_last:
        raise HTTPException(429, "今日已完成风险测评，等级以最近一次为准。测评等级提升需时间沉淀，请明日再来")
    # 服务端复算总分（对齐前端公式 Σ(选项×2)，10题满分100 → C1-C10 全可达）——前端传值不再可信
    _recomputed = sum(body.answers.values()) * 2
    level = score_to_level(_recomputed)
    rec = RiskAssessment(
        user_id=user.id,
        answers=body.answers,
        score=_recomputed,
        risk_level=level,
        source="questionnaire",
    )
    db.add(rec)
    db.flush()
    # 模型印证（可选增强）：行为特征用真实统计（交易次数/超风险尝试次数），最终采用口径 = 问卷等级
    _trade_count = (db.query(Trade).filter(Trade.user_id == user.id).count())
    _over_risk = (db.query(AdaptationCheck)
                  .filter(AdaptationCheck.user_id == user.id, AdaptationCheck.decision != "allow")
                  .count())
    _model_level = risk_model.predict_level(body.answers, _trade_count, _over_risk)
    db.add(AuditLog(user_id=user.id, action="submit_assessment",
                    detail={"score": _recomputed, "risk_level": level,
                            "model_level": _model_level,
                            "trade_count": _trade_count, "over_risk_count": _over_risk,
                            "adopted": "questionnaire"}))
    db.commit()
    return {"assessment_id": rec.id, "risk_level": level,
            "risk_label": user_level_label(level)}


class AdaptationIn(BaseModel):
    product_id: int
    lots: int = Field(ge=1, le=500, description="买入手数（1手=100股，A股整手交易）")
    risk_acked: bool = Field(default=False, description="警示单：已确认理解超风险后果")
    note: str | None = Field(default=None, max_length=200, description="交易备注（决策日志）")


@router.post("/api/adaptation-check", summary="下单前适配性检查（主流程接口，需登录）")
def adaptation_check(
    body: AdaptationIn,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    product = db.get(Product, body.product_id)
    if not product:
        raise HTTPException(404, "产品不存在")

    # A股整手交易：1手=100股，下单金额按实时价折算
    trade_price0 = quant.live_price(product.code, product.product_type, product.latest_price)
    body_amount = round(body.lots * 100 * trade_price0, 2)
    body_shares = body.lots * 100

    # 取该用户最近一次有效测评等级（含行为特征修正后的结果）
    latest = (
        db.query(RiskAssessment)
        .filter(RiskAssessment.user_id == user.id)
        .order_by(RiskAssessment.assessed_at.desc())
        .first()
    )
    if not latest:
        raise HTTPException(400, "您尚未完成风险测评，请先完成问卷")

    # 判定：产品 5 档折算到用户 10 级标尺（R5 → 有效门槛 C9），细分等级语义不变
    result = check_adaptation(latest.risk_level, product.risk_level,
                              product_label=risk_label(product.risk_level))

    # 警示单未勾选确认 → 先拒绝再落库（避免无效订单/快照/审计进入会话）
    if result.decision == "warn" and not body.risk_acked:
        raise HTTPException(400, "本产品超出您的风险承受等级一级，请先勾选「已理解超风险后果」再提交")

    order = Order(user_id=user.id, product_id=product.id, direction="buy",
                  amount=body_amount,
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

    db.add(AuditLog(user_id=user.id, action="place_order",
                    detail={"product": product.code, "amount": body_amount, "lots": body.lots, "risk_acked": body.risk_acked,
                            "decision": result.decision, "rule_id": result.rule_id}))
    db.flush()

    # 放行/警示的订单立即成交（模拟盘），计算佣金并更新持仓（费用揭示）
    commission = 0.0
    quantity = 0.0
    broker_fee = transfer_fee = stamp_tax = 0.0
    if result.decision in ("allow", "warn"):
        trade_price = quant.live_price(product.code, product.product_type, product.latest_price)
        # A股真实费用模型：佣金（费率，最低5元）+ 过户费 0.001%（双边）
        broker_fee = max(round(body_amount * product.commission_rate, 2), settings.BROKER_FEE_MIN)
        transfer_fee = round(body_amount * settings.TRANSFER_FEE_RATE, 2)
        commission = round(broker_fee + transfer_fee, 2)  # Trade.commission = 交易总成本
        # 行级锁重查用户（并发下单防余额重复扣减——与卖出侧同款保护）
        user_locked = (db.query(User).filter(User.id == user.id).with_for_update().first())
        # 资金校验：现金余额须覆盖 本金+全部费用（不足 → 拒单，教育点：仓位管理）
        total_cost = round(body_amount + commission, 2)
        _bal = (user_locked.balance if user_locked else getattr(user, "balance", ACCOUNT_INITIAL_CASH))
        if _bal < total_cost - 1e-6:  # 浮点容差（避免账面刚好够判不足）
            order.status = "rejected"
            db.add(AuditLog(user_id=user.id, action="place_order",
                            detail={"rejected_by": "insufficient_balance",
                                    "need": total_cost, "balance": user.balance,
                                    "product_id": product.id, "amount": body_amount, "lots": body.lots}))
            db.commit()
            raise HTTPException(400, f"现金余额不足：需 {total_cost:.2f} 元（含佣金），可用 {user.balance:.2f} 元")
        (user_locked or user).balance = round((user_locked or user).balance - total_cost, 2)
        order.status = "filled"
        quantity = body_shares
        db.add(Trade(order_id=order.id, user_id=user.id, product_id=product.id,
                     direction="buy", quantity=quantity, price=trade_price,
                     amount=body_amount, commission=commission, note=body.note))

        position = (db.query(Position)
                    .filter(Position.user_id == user.id, Position.product_id == product.id)
                    .first())
        if position is None:
            position = Position(user_id=user.id, product_id=product.id,
                                quantity=quantity, principal=body_amount,
                                commission_paid=commission,
                                first_bought_at=datetime.now())
            db.add(position)
        else:
            if position.first_bought_at is None:
                position.first_bought_at = datetime.now()
            position.quantity = round(position.quantity + quantity, 4)
            position.principal = round(position.principal + body_amount, 2)
            position.commission_paid = round(position.commission_paid + commission, 2)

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
        "user_risk": user_level_label(latest.risk_level),
        "product_risk": risk_label(product.risk_level),
        # 费用揭示：本次成交的费用明细（教育点：交易有成本）
        "commission": commission,
        "fee_detail": {"broker_fee": broker_fee, "transfer_fee": transfer_fee, "stamp_tax": 0.0},
        "quantity": quantity,
        "amount": body_amount, "lots": body.lots, "risk_acked": body.risk_acked,
    }


def _management_fee(position, product) -> float:
    """管理费按持有天数计提：本金 × 年化管理费率 × 持有天数 / 244。"""
    if not position.first_bought_at or product.management_fee_rate <= 0:
        return 0.0
    days = max(0, (datetime.now() - position.first_bought_at).days)
    return round(position.principal * product.management_fee_rate * days / 244, 2)


def _fit_status(user_level, product_risk):
    """持仓适配状态：与 rule_engine 同一口径——产品档位折算到 10 级标尺 E=档×2−1。

    直减口径（R4−C5=−1→allow）会与引擎的折算口径（E7−C5=2→block）矛盾。
    """
    from app.services.rule_engine import product_effective_level
    if user_level is None or product_risk is None:
        return "unknown"
    diff = product_effective_level(product_risk) - user_level
    if diff >= 2:
        return "block"
    if diff == 1:
        return "warn"
    return "ok"


@router.get("/api/adaptation/stats", summary="我的适配中心（等级+今日检查/拦截/警示/放行统计）")
def adaptation_stats(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    latest = (db.query(RiskAssessment)
              .filter(RiskAssessment.user_id == user.id)
              .order_by(RiskAssessment.assessed_at.desc())
              .first())
    level = latest.risk_level if latest else None
    today = datetime.now().date()
    checks = (db.query(AdaptationCheck)
              .filter(AdaptationCheck.user_id == user.id,
                      AdaptationCheck.created_at >= datetime.combine(today, datetime.min.time()))
              .all())
    return {
        "balance": round(getattr(user, "balance", ACCOUNT_INITIAL_CASH), 2),
        "user_level": level,
        "today_checks": len(checks),
        "block": sum(1 for c in checks if c.decision == "block"),
        "warn": sum(1 for c in checks if c.decision == "warn"),
        "allow": sum(1 for c in checks if c.decision == "allow"),
        "assessed_at": latest.assessed_at.strftime("%Y-%m-%d") if latest else None,
    }


class AlertIn(BaseModel):
    product_id: int
    direction: str = Field(pattern="^(above|below)$", description="above=涨破目标 / below=跌破目标")
    target_price: float = Field(gt=0)


@router.get("/api/alerts", summary="我的价格预警（含触发状态）")
def list_alerts(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    alerts = (db.query(PriceAlert, Product)
              .join(Product, PriceAlert.product_id == Product.id)
              .filter(PriceAlert.user_id == user.id)
              .order_by(PriceAlert.id.desc())
              .all())
    out = []
    alert_prices = quant.live_prices([p.code for _, p in alerts],
                                     {p.code: p.latest_price for _, p in alerts})
    _changed = False
    for a, p in alerts:
        price = alert_prices.get(p.code)
        if not price or price <= 0:
            # 停牌/无有效报价（含降级价缺失）→ 不参与触发判断，标注行情暂缺
            out.append({
                "id": a.id, "code": p.code, "name": p.name,
                "direction": a.direction, "target_price": a.target_price,
                "current_price": None, "hit": False, "active": a.active,
                "triggered_at": a.triggered_at.strftime("%m-%d %H:%M") if a.triggered_at else None,
                "quote_status": "unavailable",
            })
            continue
        hit = (a.direction == "above" and price >= a.target_price) or \
              (a.direction == "below" and price <= a.target_price)
        # 首次触发 → 回写留痕（触发时间+置inactive+审计），价格回落不会"假装没触发过"
        if hit and a.active:
            from app.models import AuditLog
            a.triggered_at = datetime.now()
            a.active = False
            db.add(AuditLog(user_id=a.user_id, action="alert_triggered",
                            detail={"product_id": a.product_id, "direction": a.direction,
                                    "target_price": a.target_price, "price": price}))
            _changed = True
        out.append({
            "id": a.id, "code": p.code, "name": p.name,
            "direction": a.direction, "target_price": a.target_price,
            "current_price": price, "hit": hit and a.active,
            "active": a.active,
            "triggered_at": a.triggered_at.strftime("%m-%d %H:%M") if a.triggered_at else None,
        })
    if _changed:
        db.commit()
    return out


@router.post("/api/alerts", summary="添加价格预警")
def add_alert(body: AlertIn, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    a = PriceAlert(user_id=user.id, product_id=body.product_id,
                   direction=body.direction, target_price=body.target_price)
    db.add(a)
    db.flush()
    db.add(AuditLog(user_id=user.id, action="alert_created",
                    detail={"product_id": body.product_id, "direction": body.direction,
                            "target_price": body.target_price}))
    db.commit()
    return {"ok": True, "id": a.id}


@router.delete("/api/alerts/{alert_id}", summary="删除价格预警")
def del_alert(alert_id: int, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    a = db.get(PriceAlert, alert_id)
    if not a or a.user_id != user.id:
        raise HTTPException(404, "预警不存在")
    db.delete(a)
    db.add(AuditLog(user_id=user.id, action="alert_deleted",
                    detail={"alert_id": alert_id, "product_id": a.product_id}))
    db.commit()
    return {"ok": True}


class GroupIn(BaseModel):
    group: str = Field(pattern="^(默认|稳健|激进|观察)$")


@router.put("/api/watchlist/{item_id}/group", summary="设置自选分组（默认/稳健/激进/观察）")
def set_group(item_id: int, body: GroupIn, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    item = db.get(WatchlistItem, item_id)
    if not item or item.user_id != user.id:
        raise HTTPException(404, "自选不存在")
    item.group = body.group
    db.commit()
    db.add(AuditLog(user_id=user.id, action="watchlist_group_change",
                    detail={"item_id": item_id, "group": body.group}))
    db.commit()
    return {"ok": True}


class FeedbackIn(BaseModel):
    check_id: int = Field(gt=0)
    vote: int = Field(ge=-1, le=1, description="+1 有帮助 / -1 没帮助")


@router.post("/api/adaptation/feedback", summary="AI 解释质量反馈（效果可评价：点赞/点踩留痕）")
def ai_feedback(body: FeedbackIn, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    check = db.get(AdaptationCheck, body.check_id)
    if not check or check.user_id != user.id:
        raise HTTPException(404, "适配检查记录不存在")
    db.add(AuditLog(user_id=user.id, action="ai_feedback",
                    detail={"check_id": body.check_id, "vote": body.vote,
                            "ai_source": check.ai_source, "decision": check.decision}))
    db.commit()
    return {"ok": True}


@router.get("/api/orders/history", summary="交易记录（订单+成交明细，含被拦截单，留痕完整可查）")
def order_history(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    orders = (db.query(Order, Product)
              .join(Product, Order.product_id == Product.id)
              .filter(Order.user_id == user.id)
              .order_by(Order.id.desc())
              .limit(200)
              .all())
    trades = {t.order_id: t for t in db.query(Trade).filter(Trade.user_id == user.id).order_by(Trade.id.desc()).limit(500)}  # 上限防全量进内存
    checks = {c.order_id: c for c in db.query(AdaptationCheck).filter(AdaptationCheck.user_id == user.id).order_by(AdaptationCheck.id.desc()).limit(500)}  # 与trades同款上限
    out = []
    for o, p in orders:
        t = trades.get(o.id)
        ck = checks.get(o.id)
        out.append({
            "order_id": o.id,
            "trade_id": (trades.get(o.id).id if o.id in trades else None),
            "time": o.created_at.strftime("%m-%d %H:%M") if o.created_at else "—",
            "code": p.code, "name": p.name,
            "direction": o.direction,
            "lots": round(o.amount / max(p.latest_price, 0.01) / 100) if o.direction == "buy" else None,
            "status": o.status,
            "decision": ck.decision if ck else None,
            "rule_id": ck.rule_id if ck else None,
            "price": t.price if t else None,
            "quantity": t.quantity if t else None,
            "amount": t.amount if t else o.amount,
            "commission": t.commission if t else 0,
            "note": t.note if t else None,
            "realized_pnl": t.realized_pnl if t else None,
            "ai_source": ck.ai_source if ck else None,
        })
    return out


@router.get("/api/portfolio/curve", summary="收益曲线（按成交回放+日K收盘价回算历史账户净值）")
def portfolio_curve(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    trades = (db.query(Trade, Product)
              .join(Product, Trade.product_id == Product.id)
              .filter(Trade.user_id == user.id)
              .order_by(Trade.id.asc())
              .all())
    if not trades:
        return {"available": False, "points": []}

    # 每只产品的持仓量按成交重放；产品日K收盘价用于回算历史市值
    import datetime as _dt

    by_product: dict[int, list] = {}
    for t, p in trades:
        by_product.setdefault(p.id, []).append(t)

    # x 轴：全部产品日K日期并集（限制在首笔成交之后）
    first_day = min(t.traded_at.date() for t, _ in trades) if trades[0][0].traded_at else None
    calendars: dict[int, dict[str, float]] = {}
    all_days: set[str] = set()
    for pid, ts in by_product.items():
        product = next(p for tt, p in trades if p.id == pid)
        k = quant.get_kline(product.code, product.product_type, "daily")
        if not k["bars"]:
            continue
        cal = {b["date"]: b["close"] for b in k["bars"]}
        calendars[pid] = cal
        all_days |= set(cal.keys())
    if not all_days:
        return {"available": False, "points": []}
    days = sorted(d for d in all_days if (not first_day or _dt.date.fromisoformat(d) >= first_day))

    points = []
    INITIAL_CASH = ACCOUNT_INITIAL_CASH
    for d in days:
        holdings_value = 0.0
        cash = INITIAL_CASH  # 现金按真实流水回放：初始100万 - 买入(本金+佣金) + 卖出(市值-佣金)
        for pid, ts in by_product.items():
            cal = calendars.get(pid, {})
            qty = 0.0
            for t in ts:
                tdate = t.traded_at.date().isoformat() if t.traded_at else ""
                if tdate <= d and t.direction == "buy":
                    qty += t.quantity
                    cash -= (t.amount + (t.commission or 0))
                elif tdate <= d and t.direction == "sell":
                    qty -= t.quantity
                    cash += (t.amount - (t.commission or 0))
            if qty > 1e-9 and d in cal:
                holdings_value += qty * cal[d]
        net = cash + holdings_value  # 账户总资产 = 现金 + 持仓市值
        pnl = round(net - INITIAL_CASH, 2)
        points.append({"date": d, "net_invest": round(INITIAL_CASH, 2),
                       "value": round(net, 2), "pnl": pnl, "cash": round(cash, 2)})
    # 沪深300基准线：同期指数归一化（初始=100），数据来自本地落库
    bench = []
    try:
        bench_bars = None
        for bench_code in ("000300", "sh000300"):
            cand = quant._kline_db_read(bench_code)
            if cand:
                bench_bars = cand
                break
        if not bench_bars:  # 指数不在产品池，落库不会覆盖 → 按需拉取并落库（Baostock 官方协议支持指数）
            bs_bars = quant.bs_daily_kline("sh000300")
            if bs_bars:
                quant._kline_db_upsert("000300", bs_bars)
                bench_bars = bs_bars
        if bench_bars:
            by_date = {b["date"]: b["close"] for b in bench_bars}
            base = next((by_date[d] for d in [p["date"] for p in points] if d in by_date), None)
            if base:
                for p in points:
                    if p["date"] in by_date:
                        bench.append({"date": p["date"],
                                      "index": round(by_date[p["date"]] / base * 100, 2)})
            if len(bench) >= 2:
                bench[0]["index"] = 100.0
    except Exception:
        pass  # 基准指数数据缺失/解析失败 → 降级为只画收益曲线（预期行为）
    return {"available": True, "initial_cash": INITIAL_CASH, "benchmark": bench, "points": points,
            "as_of": quant._market_now()["last_trading_day"]}


@router.get("/api/positions", summary="我的持仓（费用揭示：佣金+管理费，含费/不含费盈亏对比）")
def my_positions(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    positions = (
        db.query(Position, Product)
        .join(Product, Position.product_id == Product.id)
        .filter(Position.user_id == user.id)
        .all()
    )
    latest = (db.query(RiskAssessment)
              .filter(RiskAssessment.user_id == user.id)
              .order_by(RiskAssessment.assessed_at.desc())
              .first())
    user_level = latest.risk_level if latest else None

    result = []
    for pos, product in positions:
        price = quant.live_price(product.code, product.product_type, product.latest_price)
        market_value = round(pos.quantity * price, 2)
        principal = round(pos.principal, 2)
        commission = round(pos.commission_paid, 2)
        management = _management_fee(pos, product)
        total_fee = round(commission + management, 2)
        result.append({
            "position_id": pos.id,
            "product_id": pos.product_id,
            "code": product.code,
            "name": product.name,
            "risk_label": risk_label(product.risk_level),
            "product_risk_level": product.risk_level,
            "fit_status": _fit_status(user_level, product.risk_level),
            "quantity": pos.quantity,
            "principal": principal,               # 累计本金（不含费用）
            "commission_paid": commission,        # 累计佣金
            "management_fee": management,         # 累计管理费（按持有天数计提）
            "total_fee": total_fee,               # 总费用 = 佣金 + 管理费
            "latest_price": price,
            "market_value": market_value,         # 当前市值
            "pnl_ex_fee": round(market_value - principal, 2),                  # 不含费盈亏
            "pnl_in_fee": round(market_value - principal - total_fee, 2),      # 含费盈亏（佣金+管理费）
        })
    return result


class SellIn(BaseModel):
    product_id: int
    shares: int = Field(ge=100, description="卖出股数（A股整手规则，1手=100股）")
    note: str | None = Field(default=None, max_length=200, description="卖出备注")

    @model_validator(mode="after")
    def _strip_note(self):
        if self.note is not None:
            self.note = self.note.strip() or None
        return self

    @model_validator(mode="after")
    def _check_round_lot(self):
        if self.shares % 100 != 0:
            raise ValueError("卖出股数必须为 100 的整倍数（整手规则）")
        return self


@router.post("/api/orders/sell", summary="卖出平仓（降低风险敞口，无需适配检查）")
def sell(body: SellIn, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    """卖出是降低风险敞口的方向，不属于"新风险引入"，故不触发适配检查；
    佣金照收——费用揭示的教育点之一：买卖双边都有成本。"""
    product = db.get(Product, body.product_id)
    if not product:
        raise HTTPException(404, "产品不存在")

    position = (db.query(Position)
                .filter(Position.user_id == user.id, Position.product_id == product.id)
                .with_for_update()  # 行级锁：并发卖出防同持仓双扣
                .first())
    if not position or position.quantity < body.shares - 1e-9:
        raise HTTPException(400, "持仓股数不足")

    qty = body.shares
    sell_price = quant.live_price(product.code, product.product_type, product.latest_price)
    sell_amount = round(qty * sell_price, 2)
    # A股真实费用模型：佣金（最低5元）+ 印花税 0.05%（仅卖出）+ 过户费 0.001%
    broker_fee = max(round(sell_amount * product.commission_rate, 2), settings.BROKER_FEE_MIN)
    stamp_tax = round(sell_amount * settings.STAMP_TAX_RATE, 2)
    transfer_fee = round(sell_amount * settings.TRANSFER_FEE_RATE, 2)
    commission = round(broker_fee + stamp_tax + transfer_fee, 2)  # 交易总成本
    avg_cost = position.principal / position.quantity if position.quantity > 1e-9 else 0.0
    # 卖出份额对应的当期管理费清算（按卖出占比计提，剩余份额继续正常计提——不重复）
    mgmt_fee_portion = 0.0
    if position.first_bought_at and product.management_fee_rate > 0:
        hold_days = max(0, (datetime.now() - position.first_bought_at).days)
        sold_principal = avg_cost * qty
        mgmt_fee_portion = round(sold_principal * product.management_fee_rate * hold_days / 244, 2)
    realized = round((sell_price - avg_cost) * qty - commission - mgmt_fee_portion, 2)

    order = Order(user_id=user.id, product_id=product.id, direction="sell",
                  amount=sell_amount, status="filled")
    db.add(order)
    db.flush()

    db.add(Trade(order_id=order.id, user_id=user.id, product_id=product.id,
                 direction="sell", quantity=qty, price=sell_price,
                 amount=sell_amount, commission=commission, realized_pnl=realized, note=body.note))

    position.quantity = round(position.quantity - qty, 4)
    position.principal = round(avg_cost * position.quantity, 2)
    # 卖出佣金只记 Trade 成交记录（orders/history 可查），不回填持仓——
    # 回填会把已实现费用算进剩余持仓的 total_fee，导致含费盈亏被高估（审计意见④）
    position.realized_pnl = round(position.realized_pnl + realized, 2)
    # 全部卖出 → 删除持仓记录（避免 0 股残留行）
    if position.quantity <= 0.01:  # 浮点残值（<1股）直接清零删除，避免零股残留参与汇总
        db.delete(position)
    # 余额行级锁重查（并发双卖防超扣）
    user_locked = (db.query(User).filter(User.id == user.id).with_for_update().first())
    # 卖出回款入账：卖出市值 - 卖出佣金（盈亏已含在市值里）
    if hasattr(user, "balance"):
        (user_locked or user).balance = round((user_locked or user).balance + sell_amount - commission, 2)

    db.add(AuditLog(user_id=user.id, action="sell",
                    detail={"product": product.code, "quantity": qty,
                            "realized_pnl": realized}))
    db.commit()
    return {
        "balance": round(getattr(user, "balance", ACCOUNT_INITIAL_CASH), 2),
        "order_id": order.id,
        "product": f"{product.code} {product.name}",
        "quantity": qty,
        "sell_amount": sell_amount,
        "commission": commission,
        "realized_pnl": realized,
        "net_amount": round(sell_amount - commission, 2),
        "fee_detail": {"broker_fee": broker_fee, "stamp_tax": stamp_tax, "transfer_fee": transfer_fee},
        "message": f"已卖出 {qty} 份，实现盈亏 ¥{realized}（费用 ¥{commission}：佣金+印花税+过户费，已从回款扣除）",
    }


@router.get("/api/portfolio/summary", summary="资产总览仪表盘")
def portfolio_summary(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    rows = (db.query(Position, Product)
            .join(Product, Position.product_id == Product.id)
            .filter(Position.user_id == user.id)
            .all())
    prices = quant.live_prices([prod.code for _, prod in rows],
                               {prod.code: prod.latest_price for _, prod in rows})
    total_market = sum(round(p.quantity * prices.get(prod.code, prod.latest_price), 2)
                       for p, prod in rows)
    total_principal = sum(round(p.principal, 2) for p, _ in rows)
    total_commission = sum(round(p.commission_paid, 2) for p, _ in rows)
    total_management = sum(_management_fee(p, prod) for p, prod in rows)
    total_realized = sum(round(p.realized_pnl, 2) for p, _ in rows)
    total_fee = round(total_commission + total_management, 2)
    return {
        "as_of": quant._market_now()["last_trading_day"],
        "position_count": len(rows),
        "total_market_value": round(total_market, 2),
        "total_principal": round(total_principal, 2),
        "total_commission": round(total_commission, 2),
        "total_management_fee": round(total_management, 2),
        "total_fee": total_fee,
        "unrealized_pnl": round(total_market - total_principal, 2),                      # 浮动盈亏(不含费)
        "unrealized_pnl_in_fee": round(total_market - total_principal - total_fee, 2),   # 扣佣金+管理费
        "realized_pnl": round(total_realized, 2),
        "total_pnl": round(total_market - total_principal - total_fee + total_realized, 2),
    }


@router.get("/api/assessment/latest", summary="当前用户最近一次测评结果（无则返回 null）")
def latest_assessment(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    latest = (
        db.query(RiskAssessment)
        .filter(RiskAssessment.user_id == user.id)
        .order_by(RiskAssessment.assessed_at.desc())
        .first()
    )
    if not latest:
        return {"assessed": False}
    return {
        "assessed": True,
        "risk_level": latest.risk_level,
        "risk_label": user_level_label(latest.risk_level),
        "score": latest.score,
        "assessed_at": latest.assessed_at.strftime("%Y-%m-%d") if latest.assessed_at else None,
    }


@router.get("/api/products/by-id/{product_id}", summary="按 id 查询单个标的")
def product_by_id(product_id: int, db: Session = Depends(get_db)):
    p = db.get(Product, product_id)
    if not p:
        raise HTTPException(404, "产品不存在")
    return {
        "id": p.id, "code": p.code, "name": p.name,
        "product_type": p.product_type, "risk_level": p.risk_level,
        "risk_label": risk_label(p.risk_level),
        "commission_rate": p.commission_rate, "latest_price": quant.live_price(p.code, p.product_type, p.latest_price),
        "curated": bool(p.curated),
    }
