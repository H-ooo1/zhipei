"""Web 管理端接口：人工复核队列 + 适配快照审计（仅复核员可访问）。"""

from datetime import datetime

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app.api.deps import get_current_user
from app.core.config import ACCOUNT_INITIAL_CASH
from app.core.database import get_db
from app.models import AdaptationCheck, AuditLog, Order, Product, ReviewTask, RiskAssessment, User, risk_label

router = APIRouter(prefix="/api/admin", tags=["管理端"])


def require_reviewer(user: User = Depends(get_current_user)) -> User:
    if not user.is_reviewer:
        raise HTTPException(403, "需要复核员权限")
    return user


@router.get("/review-queue", summary="待人工复核队列")
def review_queue(reviewer: User = Depends(require_reviewer), db: Session = Depends(get_db)):
    rows = (
        db.query(ReviewTask, AdaptationCheck, User, Order, Product)
        .join(AdaptationCheck, ReviewTask.adaptation_check_id == AdaptationCheck.id)
        .join(User, AdaptationCheck.user_id == User.id)
        .join(Order, AdaptationCheck.order_id == Order.id)
        .join(Product, Order.product_id == Product.id)
        .filter(ReviewTask.status == "pending")
        .order_by(ReviewTask.id.desc())
        .all()
    )
    return [
        {
            "task_id": task.id,
            "check_id": check.id,  # 适配记录 id（与 /checks、adaptation-check 响应同口径，便于精确对单）
            "order_id": order.id,  # 关联订单 id
            "created_at": check.created_at.isoformat() if check.created_at else None,
            "username": user.username,
            "product": f"{product.code} {product.name}",
            "user_risk": risk_label(check.user_risk_level),
            "product_risk": risk_label(check.product_risk_level),
            "decision": check.decision,
            "rule_id": check.rule_id,
            "reason": check.reason_text,
            "ai_explanation": check.ai_explanation,
            "ai_source": check.ai_source,
        }
        for task, check, user, order, product in rows
    ]


@router.get("/checks", summary="适配快照审计查询（最近 50 条）")
def list_checks(reviewer: User = Depends(require_reviewer), db: Session = Depends(get_db)):
    rows = (
        db.query(AdaptationCheck, User, Order)
        .join(User, AdaptationCheck.user_id == User.id)
        .join(Order, AdaptationCheck.order_id == Order.id)
        .order_by(AdaptationCheck.id.desc())
        .limit(50)
        .all()
    )
    results = []
    for check, user, order in rows:
        product = db.get(Product, order.product_id)
        task = (
            db.query(ReviewTask)
            .filter(ReviewTask.adaptation_check_id == check.id)
            .first()
        )
        results.append({
            "check_id": check.id,
            "created_at": check.created_at.isoformat() if check.created_at else None,
            "username": user.username,
            "product": f"{product.code} {product.name}" if product else "未知",
            "user_risk": risk_label(check.user_risk_level),
            "product_risk": risk_label(check.product_risk_level),
            "decision": check.decision,
            "rule_id": check.rule_id,
            "reason": check.reason_text,
            "ai_explanation": check.ai_explanation,
            "ai_source": check.ai_source,
            "order_status": order.status,
            "review_status": task.status if task else None,
        })
    return results


class ReviewDecision(BaseModel):
    decision: str = Field(pattern="^(approved|rejected)$", description="approved=放行 / rejected=维持拦截")
    note: str = Field(default="", max_length=500, description="复核意见")


@router.post("/review-tasks/{task_id}/decision", summary="人工复核处置")
def decide(
    task_id: int,
    body: ReviewDecision,
    reviewer: User = Depends(require_reviewer),
    db: Session = Depends(get_db),
):
    task = db.get(ReviewTask, task_id)
    if not task:
        raise HTTPException(404, "复核任务不存在")
    if task.status != "pending":
        raise HTTPException(400, "该任务已处置，不能重复操作")

    task.status = body.decision
    task.reviewer_id = reviewer.id
    task.reviewer_note = body.note
    task.reviewed_at = datetime.now()

    check = db.get(AdaptationCheck, task.adaptation_check_id)
    order = db.get(Order, check.order_id) if check else None
    product = db.get(Product, order.product_id) if order else None

    if body.decision == "approved":
        from app.models import Position, Trade
        if order:
            # 放行即成交：与买入侧完全一致的四件套口径
            # （①状态filled ②实时价live_price ③User行锁后扣款 ④整手lots×100）
            from app.services import quant as _quant
            from app.core.config import settings as _settings
            trade_price = _quant.live_price(product.code, product.product_type, product.latest_price)
            # 整手换算：按金额可买手数（与买入 lots×100 同口径）
            amount = round(order.amount, 2)
            _lots = max(1, int(amount // (100 * trade_price)))
            amount = round(_lots * 100 * trade_price, 2)
            broker_fee = max(round(amount * product.commission_rate, 2), _settings.BROKER_FEE_MIN)
            transfer_fee = round(amount * _settings.TRANSFER_FEE_RATE, 2)
            commission = round(broker_fee + transfer_fee, 2)
            quantity = float(_lots * 100)
            realized = 0.0
            buyer = (db.query(User).filter(User.id == order.user_id)
                     .with_for_update().first())  # User行锁（与买入侧同款，并发余额保护）
            # 余额校验（对齐买入侧：不足 → rejected + 审计，不建成交/持仓——防止白拿持仓）
            if buyer and buyer.balance < amount + commission - 1e-6:
                order.status = "rejected"
                db.add(AuditLog(user_id=reviewer.id, action="review_rejected_no_funds",
                                detail={"order_id": order.id, "amount": amount,
                                        "commission": commission, "balance": buyer.balance}))
                db.commit()
                return {"task_id": task.id, "status": task.status, "order_status": "rejected",
                        "message": f"放行失败：账户余额不足（需 {amount + commission:.2f} 元，可用 {buyer.balance:.2f} 元）"}
            if buyer:
                buyer.balance = round(buyer.balance - amount - commission, 2)
            db.add(Trade(order_id=order.id, user_id=order.user_id, product_id=product.id,
                         direction="buy", quantity=quantity, price=trade_price,
                         amount=amount, commission=commission, realized_pnl=realized))
            order.status = "filled"  # 成交后状态（与买入侧一致，订单历史口径统一）
            pos = (db.query(Position)
                   .filter(Position.user_id == order.user_id, Position.product_id == product.id)
                   .with_for_update().first())
            if not pos:
                from datetime import datetime as _dt
                db.add(Position(user_id=order.user_id, product_id=product.id,
                                quantity=quantity, principal=amount,
                                commission_paid=commission, first_bought_at=_dt.now()))
            else:
                pos.quantity = round(pos.quantity + quantity, 4)
                pos.principal = round(pos.principal + amount, 2)
                pos.commission_paid = round(pos.commission_paid + commission, 2)
    elif order:
        order.status = "rejected"  # 维持拦截留痕，不成交

    db.add(AuditLog(user_id=reviewer.id, action="review",
                    detail={"task_id": task.id, "decision": body.decision, "note": body.note,
                            "order_filled": body.decision == "approved" and order is not None}))
    db.commit()
    return {"task_id": task.id, "status": task.status, "reviewed_at": task.reviewed_at.isoformat(),
            "order_status": order.status if order else None}


@router.post("/sync-stocks", summary="同步全 A 股股票池（5000+，幂等，行情源不可用时失败）")
def sync_stocks_endpoint(reviewer: User = Depends(require_reviewer), db: Session = Depends(get_db)):
    from app.services.stock_pool import sync_stocks

    return sync_stocks(db)


@router.get("/class-overview", summary="教师班级总览（全班收益/适配匹配率/拦截统计，匿名化）")
def class_overview(reviewer: User = Depends(require_reviewer), db: Session = Depends(get_db)):
    from app.models import AdaptationCheck, Position, Product, Trade
    from sqlalchemy import func

    users = db.query(User).filter(User.is_reviewer == 0).order_by(User.id).limit(200).all()
    # 只统计有行为数据的学员（有测评或有订单）：过滤压测/脚本批量注册的空账号，防止班级总览被撑爆
    if users:
        _cand_ids = [u.id for u in users]
        _active = {x[0] for x in db.query(RiskAssessment.user_id)
                   .filter(RiskAssessment.user_id.in_(_cand_ids)).distinct()}
        _active |= {x[0] for x in db.query(Order.user_id)
                    .filter(Order.user_id.in_(_cand_ids)).distinct()}
        users = [u for u in users if u.id in _active]
    _uids = [u.id for u in users]
    # 批量预取（消除每学生 5 次查询的 N+1：40 人班从 200 查 → 4 查）
    _all_positions = (db.query(Position, Product)
                      .join(Product, Position.product_id == Product.id)
                      .filter(Position.user_id.in_(_uids), Position.quantity > 1e-9).all())
    _pos_by_user: dict[int, list] = {}
    for p, prod in _all_positions:
        _pos_by_user.setdefault(p.user_id, []).append((p, prod))
    _assess_by_user = {}
    for ra in (db.query(RiskAssessment).filter(RiskAssessment.user_id.in_(_uids))
               .order_by(RiskAssessment.assessed_at.desc()).all()):
        _assess_by_user.setdefault(ra.user_id, ra)  # 首条即最新（倒序）
    _check_count = dict(db.query(AdaptationCheck.user_id, func.count(AdaptationCheck.id))
                        .filter(AdaptationCheck.user_id.in_(_uids))
                        .group_by(AdaptationCheck.user_id).all())
    _block_count = dict(db.query(AdaptationCheck.user_id, func.count(AdaptationCheck.id))
                        .filter(AdaptationCheck.user_id.in_(_uids), AdaptationCheck.decision == "block")
                        .group_by(AdaptationCheck.user_id).all())
    _trade_count = dict(db.query(Trade.user_id, func.count(Trade.id))
                        .filter(Trade.user_id.in_(_uids))
                        .group_by(Trade.user_id).all())
    students = []
    for u in users:
        positions = _pos_by_user.get(u.id, [])
        market_value = sum(p.quantity * (prod.latest_price or 0) for p, prod in positions)
        total = (getattr(u, "balance", 1000000.0) or 0) + market_value
        pnl = round(total - ACCOUNT_INITIAL_CASH, 2)
        pnl_pct = round(pnl / ACCOUNT_INITIAL_CASH * 100, 2)
        checks = _check_count.get(u.id, 0)
        blocks = _block_count.get(u.id, 0)
        trades_n = _trade_count.get(u.id, 0)
        students.append({
            "user": f"学员{u.id:03d}",  # 匿名化
            "level": _assess_by_user[u.id].risk_level if u.id in _assess_by_user else None,
            "total_assets": round(total, 2), "pnl": pnl, "pnl_pct": pnl_pct,
            "holdings": len(positions), "trades": trades_n,
            "checks": checks, "blocks": blocks,
            "match_rate": round((checks - blocks) / checks * 100, 1) if checks else None,
        })
    students.sort(key=lambda x: x["pnl_pct"], reverse=True)
    return {"available": True, "students": students,
            "summary": {
                "count": len(students),
                "avg_pnl_pct": round(sum(x["pnl_pct"] for x in students) / len(students), 2) if students else 0,
                "total_checks": sum(x["checks"] for x in students),
                "total_blocks": sum(x["blocks"] for x in students),
            }}


@router.post("/sync-kline-history", summary="启动全池K线历史落库（后台线程，约1.5~2小时，限速+断点续传）")
def start_sync(reviewer: User = Depends(require_reviewer), db: Session = Depends(get_db)):
    from app.services.quant import sync_kline_history

    before = db.query(Product).count()
    sync_kline_history(db)
    return {"ok": True, "message": f"全池落库已启动（{before} 只标的），限速执行约 1.5~2 小时"}


@router.post("/sync-kline-stop", summary="中止全池落库（几秒内停下，断点续传可重启）")
def stop_sync(reviewer: User = Depends(require_reviewer)):
    from app.services.quant import stop_kline_sync

    stop_kline_sync()
    return {"ok": True, "message": "已发出中止请求，落库将在几秒内停下"}


@router.get("/sync-kline-progress", summary="全池落库进度查询")
def sync_progress(reviewer: User = Depends(require_reviewer)):
    from app.services.quant import sync_kline_progress

    return sync_kline_progress()


@router.get("/sources/health", summary="数据源熔断状态（性能可观测）")
def sources_health(reviewer: User = Depends(require_reviewer)):
    from app.services.quant import BREAKER

    return {"available": True, "sources": BREAKER.snapshot(),
            "note": "open=true 表示该源熔断中（请求被跳过，0等待直降级）"}


@router.get("/audit-logs", summary="审计日志查询（最近 100 条，全部用户关键动作）")
def audit_logs(reviewer: User = Depends(require_reviewer), db: Session = Depends(get_db)):
    rows = (
        db.query(AuditLog, User)
        .join(User, AuditLog.user_id == User.id)
        .order_by(AuditLog.id.desc())
        .limit(100)
        .all()
    )
    return [
        {
            "log_id": log.id,
            "created_at": log.created_at.isoformat() if log.created_at else None,
            "username": user.username,
            "action": log.action,
            "detail": log.detail,
        }
        for log, user in rows
    ]
