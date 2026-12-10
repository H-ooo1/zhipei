"""问AI接口：投资教育问答（需登录，提问留痕审计）。"""

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app.api.deps import get_current_user
from app.core.database import get_db
import json
import logging
import threading
import time
import os

from app.core.config import get_settings, ACCOUNT_INITIAL_CASH

from app.models import AuditLog, Position, Product, RiskAssessment, User
from app.services import llm_service, quant

logger = logging.getLogger("ai")

_reading_cache = {}
_persist_lock = threading.Lock()  # 文件持久化互斥（防并发写交错）
_READING_FILE = os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))), "data", "ai_reading_cache.json")


def _reading_file_load():
    """启动时从文件恢复 AI 分析缓存（重启不丢，收盘当天有效）。"""
    try:
        with open(_READING_FILE, encoding="utf-8") as _f:
            blob = json.load(_f)
        if blob.get("date") == time.strftime("%Y-%m-%d"):
            for pid, item in (blob.get("items") or {}).items():
                _ttl = 16 * 3600 if item.get("source") == "ai" else 10 * 60
                _reading_cache[int(pid)] = (time.time(), item, _ttl)
    except Exception:
        pass  # 文件损坏→空缓存重新生成（预期降级）


def _reading_file_save():
    """内存缓存落盘（当天分析结果，收盘冻结语义）。"""
    with _persist_lock:
      try:
        items = {str(pid): v[1] for pid, v in _reading_cache.items()}
        os.makedirs(os.path.dirname(_READING_FILE), exist_ok=True)
        with open(_READING_FILE, "w", encoding="utf-8") as _f:
            json.dump({"date": time.strftime("%Y-%m-%d"), "items": items},
                      _f, ensure_ascii=False)
      except Exception as exc:
        logger.warning("AI 缓存落盘失败(降级): %s: %s", type(exc).__name__, exc)

_reading_file_load()

logger = logging.getLogger("ai_routes")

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
import os

_CACHE_DIR = os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))), "data")
_CACHE_FILE = os.path.join(_CACHE_DIR, "ai_report_cache.json")


def _load_cache():
    """重启后从文件恢复月报/日报缓存（内存级缓存的持久化补充）。"""
    global _monthly_cache, _daily_cache
    try:
        if os.path.exists(_CACHE_FILE):
            with open(_CACHE_FILE, encoding="utf-8") as _f:
                blob = json.load(_f)
                _monthly_cache = blob.get("monthly", {})
                _daily_cache = blob.get("daily", {})
    except Exception as exc:
        logger.warning("AI 缓存读取失败(降级): %s: %s", type(exc).__name__, exc)


def _save_cache():
    try:
        os.makedirs(_CACHE_DIR, exist_ok=True)
        with open(_CACHE_FILE, "w", encoding="utf-8") as _f:
            json.dump({"monthly": _monthly_cache, "daily": _daily_cache},
                      _f, ensure_ascii=False)
    except Exception as exc:
        logger.warning("AI 缓存读取失败(降级): %s: %s", type(exc).__name__, exc)


_monthly_cache: dict[str, tuple] = {}
_CACHE_MAX_ITEMS = 500  # 内存缓存条数上限（防长期运行膨胀）
_daily_cache: dict[str, tuple] = {}
_load_cache()


@router.get("/monthly-report", summary="AI 持仓月报（本月交易/持仓/费用聚合 + LLM 分析）")
def monthly_report(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    import datetime as _dt

    now = _dt.datetime.now()
    month_key = now.strftime("%Y-%m")
    cache_key = f"{user.id}:{month_key}"  # 月报是个人数据，缓存必须按用户隔离（防多账号串数据）
    if cache_key in _monthly_cache:
        return {"available": True, "month": month_key, "report": _monthly_cache[cache_key][0],
                "source": _monthly_cache[cache_key][1], "cached": True}

    from app.models import Trade, Position, Product

    trades = (db.query(Trade, Product)
              .join(Product, Trade.product_id == Product.id)
              .filter(Trade.user_id == user.id)
              .all())
    month_trades = [t for t, _ in trades if t.traded_at and t.traded_at.strftime("%Y-%m") == month_key]
    buys = [t for t in month_trades if t.direction == "buy"]
    sells = [t for t in month_trades if t.direction == "sell"]
    fees = sum(t.commission for t in month_trades)
    positions_rows = (db.query(Position, Product)
                      .join(Product, Position.product_id == Product.id)
                      .filter(Position.user_id == user.id).all())
    positions = [p for p, _ in positions_rows]
    latest = (db.query(RiskAssessment).filter(RiskAssessment.user_id == user.id)
              .order_by(RiskAssessment.assessed_at.desc()).first())
    market_value = sum((prod.latest_price or 0) * p.quantity for p, prod in positions_rows)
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
    # 容量淘汰：超上限删最旧的一半（月报键含 user_id，天然按用户隔离）
    if len(_monthly_cache) >= _CACHE_MAX_ITEMS:
        for k in sorted(_monthly_cache)[: _CACHE_MAX_ITEMS // 2]:
            _monthly_cache.pop(k, None)
    _monthly_cache[cache_key] = (report, source)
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


# ==================== AI 辅助网络 ====================

_REVIEW_CACHE_FILE = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "data", "sell_review_cache.json")


def _load_review_cache() -> dict:
    try:
        if os.path.exists(_REVIEW_CACHE_FILE):
            with open(_REVIEW_CACHE_FILE, encoding="utf-8") as _f:
                return json.load(_f)
    except Exception as exc:
        logger.warning("AI 缓存读取失败(降级): %s: %s", type(exc).__name__, exc)
    return {}


def _save_review_cache(cache: dict) -> None:
    try:
        os.makedirs(os.path.dirname(_REVIEW_CACHE_FILE), exist_ok=True)
        with open(_REVIEW_CACHE_FILE, "w", encoding="utf-8") as _f:
            json.dump(cache, _f, ensure_ascii=False)
    except Exception as exc:
        logger.warning("AI 缓存读取失败(降级): %s: %s", type(exc).__name__, exc)


@router.get("/sell-review/{trade_id}", summary="卖出决策 AI 复盘（按成交记录懒生成+缓存）")
def sell_review(trade_id: int, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    from app.models import Order, Product, Trade
    from app.services import quant
    from app.services.llm_service import sell_review_text

    t = db.get(Trade, trade_id)
    if not t or t.user_id != user.id or t.direction != "sell":
        raise HTTPException(404, "卖出记录不存在")

    cache = _load_review_cache()
    key = f"sell_{trade_id}"
    if key in cache:
        return {"available": True, "trade_id": trade_id, "review": cache[key]["text"], "source": cache[key]["source"]}

    buy = (db.query(Trade)
           .join(Order, Trade.order_id == Order.id)
           .filter(Trade.user_id == user.id, Trade.product_id == t.product_id,
                   Trade.direction == "buy", Trade.traded_at <= t.traded_at)
           .order_by(Trade.traded_at.desc())
           .first())
    product = db.get(Product, t.product_id)
    if not product:
        raise HTTPException(404, "标的不存在（可能已被移除），无法生成复盘")
    hold_days = ((t.traded_at - buy.traded_at).days if buy and buy.traded_at and t.traded_at else 0) or 1
    buy_price = buy.price if buy else t.price
    _has_buy = buy is not None
    ret_pct = round((t.price - buy_price) / buy_price * 100, 2) if buy_price else 0

    # 持有期价格区间 + 同期沪深300（本地落库）
    bars = quant._kline_db_read(product.code) or []
    period = [b for b in bars if buy and buy.traded_at and b["date"] >= buy.traded_at.date().isoformat()] if buy else bars
    if not period:
        period = bars[-30:]
    high = max((b["high"] for b in period), default=t.price)
    low = min((b["low"] for b in period), default=t.price)
    pct = round((t.price - low) / (high - low) * 100, 1) if high > low else 50.0
    pct = max(0.0, min(100.0, pct))  # 夹到0-100（防止数据口径偏差时越界）
    # 基准 = 同期沪深300指数（个股自身高低点不是大盘基准）；取不到/无历史买入则标注缺失
    _bench_bars = quant._kline_db_read("000300") or [] if _has_buy else []
    bench_start = next((b["close"] for b in _bench_bars if b["date"] >= (buy.traded_at.date().isoformat() if buy else "")), None)
    bench_end = next((b["close"] for b in reversed(_bench_bars) if b["date"] <= t.traded_at.date().isoformat()), None)
    bench_pct = round((bench_end - bench_start) / bench_start * 100, 2) if bench_start and bench_end else None

    ctx = {"name": product.name, "code": product.code, "buy_price": buy_price, "sell_price": t.price,
           "hold_days": hold_days, "return_pct": ret_pct, "bench_pct": bench_pct,
           "price_percentile": pct, "period_high": high, "period_low": low, "note": t.note,
           "no_buy_history": not _has_buy}
    text, source = sell_review_text(ctx)
    cache[key] = {"text": text, "source": source}
    _save_review_cache(cache)
    return {"available": True, "trade_id": trade_id, "review": text, "source": source,
            "ctx": {"hold_days": hold_days, "return_pct": ret_pct, "bench_pct": bench_pct, "price_percentile": pct}}


@router.post("/portfolio-diagnosis", summary="AI 持仓体检（集中度/适配/胜率视角）")
def portfolio_diagnosis(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    from app.models import Position, Product, Trade
    from app.services import quant
    from app.services.llm_service import portfolio_diagnosis_text

    positions = (db.query(Position, Product)
                 .join(Product, Position.product_id == Product.id)
                 .filter(Position.user_id == user.id, Position.quantity > 1e-9).all())
    user_row = user
    cash = getattr(user_row, "balance", ACCOUNT_INITIAL_CASH)
    market_value = sum(p.quantity * (prod.latest_price or p.principal / max(p.quantity, 1e-9)) for p, prod in positions)
    weights = [(p.quantity * (prod.latest_price or 0)) / market_value * 100 for p, prod in positions] if market_value else []
    sells = db.query(Trade).filter(Trade.user_id == user.id, Trade.direction == "sell").all()
    closed = len(sells)
    wins = sum(1 for t in sells if (t.realized_pnl or 0) > 0)
    _ra = (db.query(RiskAssessment).filter(RiskAssessment.user_id == user.id)
           .order_by(RiskAssessment.assessed_at.desc()).first())
    _latest_level = _ra.risk_level if _ra else 0  # 最近一次测评等级（等级随时间变化，max会失真）
    unfit = sum(1 for p, prod in positions
                if _latest_level and prod.risk_level and
                prod.risk_level * 2 - 1 - _latest_level >= 2)
    total_pnl = round(sum((t.realized_pnl or 0) for t in sells) +
                      sum(p.quantity * (prod.latest_price or 0) - p.principal for p, prod in positions), 2)
    ctx = {"count": len(positions),
           "market_value": round(market_value, 2),
           "cash": round(cash, 2),
           "cash_pct": round(cash / (cash + market_value) * 100, 1) if cash + market_value else 0,
           "max_top": (max(positions, key=lambda x: x[0].quantity * (x[1].latest_price or 0))[1].name if positions else "-"),
           "max_weight": round(max(weights), 1) if weights else 0,
           "unfit": unfit,
           "total_pnl": total_pnl,
           "win_rate": round(wins / closed * 100, 1) if closed else 0,
           "closed": closed}
    text, source = portfolio_diagnosis_text(ctx)
    return {"available": True, "diagnosis": text, "source": source, "ctx": ctx}


@router.post("/watchlist-analysis", summary="AI 自选组合分析")
def watchlist_analysis(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    from app.models import Product, WatchlistItem
    from app.services.llm_service import watchlist_analysis_text

    rows = (db.query(WatchlistItem, Product)
            .join(Product, WatchlistItem.product_id == Product.id)
            .filter(WatchlistItem.user_id == user.id).all())
    briefs = [f"{prod.name}(R{prod.risk_level}，今日{prod.latest_price})" for _, prod in rows]
    # 口径修正：latest_price 平均是"平均现价"，不是涨跌幅——字段名对齐含义
    avg_price = sum(prod.latest_price for _, prod in rows) / len(rows) if rows else 0
    ctx = {"count": len(rows), "items_brief": briefs, "avg_price": round(avg_price, 2)}
    text, source = watchlist_analysis_text(ctx)
    return {"available": True, "analysis": text, "source": source, "ctx": {"count": len(rows)}}


@router.get("/kline-reading/{product_id}", summary="AI K线走势解读（本地落库数据）")
def kline_reading(product_id: int, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    from app.models import Product
    from app.services import quant
    from app.services.llm_service import kline_reading_text

    product = db.get(Product, product_id)
    if not product:
        raise HTTPException(404, "产品不存在")
    _t_req = time.time()
    # 缓存命中：收盘后同标的当日分析直接复用（LLM 16s → <5ms）
    _hit = _reading_cache.get(product_id)
    if _hit and time.time() - _hit[0] < _hit[2]:
        return _hit[1]
    bars = quant._kline_db_read(product.code) or []
    last30 = bars[-30:]
    if len(last30) < 5:
        return {"available": False, "message": "本地数据不足，等待全池落库"}
    closes = [b["close"] for b in last30]
    high = max(b["high"] for b in last30)
    low = min(b["low"] for b in last30)
    last = closes[-1]
    pos = round((last - low) / (high - low) * 100, 1) if high > low else 50
    cum = round((last - closes[0]) / closes[0] * 100, 2)
    avg_vol = sum(b["volume"] for b in last30) / len(last30)
    vol_vs = round(last30[-1]["volume"] / avg_vol * 100, 0) if avg_vol else 100
    vol_m = quant.volume_metrics(bars)
    # 财报/新闻与LLM前采集并行化（原串行7s+ → 并行max(5,2)≈5s）
    from concurrent.futures import ThreadPoolExecutor
    with ThreadPoolExecutor(max_workers=2) as _pool:
        _f_fund = _pool.submit(quant.fundamental_snapshot, product.code)
        _f_news = _pool.submit(quant.news_snapshot, product.code)
    fund = _f_fund.result(timeout=8)
    news = _f_news.result(timeout=8)
    ctx = {"name": product.name, "code": product.code, "range_low": low, "range_high": high,
           "last": last, "pos_pct": pos, "cum_chg": cum, "vol_vs": f"{vol_vs}%",
           "volume_ratio": vol_m.get("volume_ratio"), "vol_trend": vol_m.get("trend"),
           "fund": fund, "news_titles": " | ".join(n["title"] for n in news) or "（暂无近期新闻）",
           "closes_brief": ",".join(f"{v:.2f}" for v in closes[-10:])}
    text, source = kline_reading_text(ctx)
    result = {"available": True, "reading": text, "source": source, "ctx": ctx,
              "volume": vol_m, "fundamental": fund, "news": news}
    # 结果缓存：收盘后数据冻结→缓存16小时；盘中10分钟
    _phase = quant._market_now()
    # AI 结果缓存到收盘；离线结果只缓存10分钟（AI恢复后重试可得真结果）
    _ttl = 10 * 60 if (source != "ai" or _phase["phase"] == "trading") else 16 * 3600
    _reading_cache[product_id] = (time.time(), result, _ttl)
    _reading_file_save()  # 持久化（重启后秒回）
    logger.info("kline-reading %s(%s): %s", product.code, source, round(time.time() - _t_req, 1))
    return result
