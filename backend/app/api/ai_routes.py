"""问AI接口：投资教育问答（需登录，提问留痕审计）。"""

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app.api.deps import get_current_user
from app.core.database import get_db
from app.models import AuditLog, RiskAssessment, User
from app.services import llm_service, quant

router = APIRouter(prefix="/api/ai", tags=["AI问答"])


class AskIn(BaseModel):
    question: str = Field(min_length=2, max_length=200)


@router.post("/ask", summary="问AI（投资教育问答，回答结合用户风险等级）")
def ask(body: AskIn, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    latest = (
        db.query(RiskAssessment)
        .filter(RiskAssessment.user_id == user.id)
        .order_by(RiskAssessment.assessed_at.desc())
        .first()
    )
    level = latest.risk_level if latest else None
    answer, source = llm_service.ask_ai(body.question.strip(), level)

    db.add(AuditLog(user_id=user.id, action="ai_ask",
                    detail={"question": body.question[:200], "source": source}))
    db.commit()

    return {
        "answer": answer,
        "source": source,  # ai = 大模型生成 / offline = 降级文案
        "user_level": level,
    }


# ==================== AI 月报 / 日报 ====================

import json
import os

_CACHE_DIR = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "data")
_CACHE_FILE = os.path.join(_CACHE_DIR, "ai_report_cache.json")


def _load_cache():
    """重启后从文件恢复月报/日报缓存（内存级缓存的持久化补充）。"""
    global _monthly_cache, _daily_cache
    try:
        if os.path.exists(_CACHE_FILE):
            blob = json.load(open(_CACHE_FILE, encoding="utf-8"))
            _monthly_cache = blob.get("monthly", {})
            _daily_cache = blob.get("daily", {})
    except Exception:
        pass


def _save_cache():
    try:
        os.makedirs(_CACHE_DIR, exist_ok=True)
        json.dump({"monthly": _monthly_cache, "daily": _daily_cache},
                  open(_CACHE_FILE, "w", encoding="utf-8"), ensure_ascii=False)
    except Exception:
        pass


_monthly_cache: dict[str, tuple] = {}
_daily_cache: dict[str, tuple] = {}
_load_cache()


@router.get("/monthly-report", summary="AI 持仓月报（本月交易/持仓/费用聚合 + LLM 分析）")
def monthly_report(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    import datetime as _dt

    now = _dt.datetime.now()
    month_key = now.strftime("%Y-%m")
    if month_key in _monthly_cache:
        return {"available": True, "month": month_key, "report": _monthly_cache[month_key][0],
                "source": _monthly_cache[month_key][1], "cached": True}

    from app.models import Trade, Position, Product

    trades = (db.query(Trade, Product)
              .join(Product, Trade.product_id == Product.id)
              .filter(Trade.user_id == user.id)
              .all())
    month_trades = [t for t, _ in trades if t.created_at and t.created_at.strftime("%Y-%m") == month_key]
    buys = [t for t in month_trades if t.direction == "buy"]
    sells = [t for t in month_trades if t.direction == "sell"]
    fees = sum(t.commission for t in month_trades)
    positions = db.query(Position).filter(Position.user_id == user.id).all()
    latest = (db.query(RiskAssessment).filter(RiskAssessment.user_id == user.id)
              .order_by(RiskAssessment.assessed_at.desc()).first())
    market_value = sum((p.latest_price or 0) * p.quantity for p in positions)
    balance = getattr(user, "balance", 1000000.0)

    ctx = {
        "月末可用现金": round(balance, 2),
        "持仓市值(最新价)": round(market_value, 2),
        "账户总资产": round(balance + market_value, 2),
        "本月买入笔数": len(buys),
        "本月卖出笔数": len(sells),
        "本月买入金额": round(sum(t.amount for t in buys), 2),
        "本月卖出金额": round(sum(t.amount for t in sells), 2),
        "本月佣金合计": round(fees, 2),
        "当前持仓笔数": len(positions),
        "风险等级": f"C{latest.risk_level}" if latest else "未测评",
    }
    if not month_trades and not positions:
        return {"available": False, "message": "本月暂无交易与持仓数据，无法生成月报"}

    report, source = llm_service.generate_monthly_report(ctx)
    _monthly_cache[month_key] = (report, source)
    _save_cache()
    return {"available": True, "month": month_key, "report": report, "source": source,
            "cached": False, "ctx": ctx}


@router.get("/daily-report", summary="市场日报（指数/板块/热门股汇总 + AI 日评）")
def daily_report(user: User = Depends(get_current_user)):
    import datetime as _dt

    today = _dt.date.today().isoformat()
    if today in _daily_cache:
        return {"available": True, "date": today, **_daily_cache[today], "cached": True}

    tabs = quant.market_tabs()
    market_ctx: dict = {}
    idx = tabs.get("indices", {})
    if idx.get("available"):
        market_ctx["指数收盘"] = "；".join(f"{i['name']} {i['price']}（{i['change_pct']:+}%）"
                                       for i in idx["indices"][:3])
    b = tabs.get("boards", {})
    if b.get("available"):
        gainers = b.get("top_gainers", [])[:3]
        losers = b.get("top_losers", [])[:3]
        market_ctx["领涨板块"] = "、".join(f"{x['name']}({x['change_pct']:+.2f}%)" for x in gainers)
        if losers:
            market_ctx["领跌板块"] = "、".join(f"{x['name']}({x['change_pct']:+.2f}%)" for x in losers)
    hot = quant.hot_stocks_realtime()
    if hot.get("available"):
        rows = hot["rows"][:5]
        market_ctx["热门股"] = "；".join(f"{r['name']} {r['price']}（{r['change_pct']:+}%）" for r in rows)

    if not market_ctx:
        return {"available": False, "message": "市场数据源暂不可用，日报稍后再试"}

    comment, source = llm_service.generate_daily_comment(market_ctx)
    payload = {"market_ctx": market_ctx, "comment": comment, "source": source}
    _daily_cache[today] = payload
    _save_cache()
    return {"available": True, "date": today, **payload, "cached": False}
