"""自选列表 + 风险画像按需加载接口。

设计：画像计算（逐只拉历史行情）只对「自选的 + 明确查看的」标的触发，
全 A 股 5590 只不可能也不应该全量预计算。
"""

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app.api.deps import get_current_user
from app.core.database import get_db
from app.models import AuditLog, Product, Trade, User, WatchlistItem, risk_label
from datetime import datetime as _dt_now

from app.services import quant

router = APIRouter(prefix="/api/watchlist", tags=["自选"])


@router.get("", summary="我的自选列表")
def my_watchlist(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    rows = (db.query(WatchlistItem, Product)
            .join(Product, WatchlistItem.product_id == Product.id)
            .filter(WatchlistItem.user_id == user.id)
            .order_by(WatchlistItem.id.desc())
            .all())
    return [
        {
            "item_id": w.id,
            "group": w.group or "默认",
            "product_id": p.id,
            "code": p.code,
            "name": p.name,
            "product_type": p.product_type,
            "risk_level": p.risk_level,
            "risk_label": risk_label(p.risk_level),
            "latest_price": p.latest_price,
            "curated": bool(p.curated),
        }
        for w, p in rows
    ]


@router.post("/{product_id}", summary="加入自选")
def add(product_id: int, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    if not db.get(Product, product_id):
        raise HTTPException(404, "产品不存在")
    exists = (db.query(WatchlistItem)
              .filter(WatchlistItem.user_id == user.id, WatchlistItem.product_id == product_id)
              .first())
    if exists:
        return {"added": False, "message": "已在自选中"}
    db.add(WatchlistItem(user_id=user.id, product_id=product_id))
    db.add(AuditLog(user_id=user.id, action="watchlist_add", detail={"product_id": product_id}))
    db.commit()
    return {"added": True}


@router.delete("/{product_id}", summary="移出自选")
def remove(product_id: int, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    item = (db.query(WatchlistItem)
            .filter(WatchlistItem.user_id == user.id, WatchlistItem.product_id == product_id)
            .first())
    if not item:
        raise HTTPException(404, "不在自选中")
    db.delete(item)
    db.add(AuditLog(user_id=user.id, action="watchlist_remove", detail={"product_id": product_id}))
    db.commit()
    return {"removed": True}


quant_router = APIRouter(prefix="/api/quant", tags=["风险画像"])


def _profile_payload(p: Product) -> dict:
    profile = quant.product_risk_profile(p.code, p.product_type)
    return {
        "product_id": p.id,
        "code": p.code,
        "name": p.name,
        "risk_label": risk_label(p.risk_level),
        "latest_price": p.latest_price,
        **profile,
    }


@quant_router.get("/profile/{product_id}", summary="单只标的风险画像（按需计算）")
def single_profile(product_id: int, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    p = db.get(Product, product_id)
    if not p:
        raise HTTPException(404, "产品不存在")
    return _profile_payload(p)


@quant_router.get("/kline/{product_id}", summary="K线数据（日K近3年/周K/月K/分时，OHLCV）")
def kline(product_id: int, period: str = "daily", adjust: str = "qfq",
          user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    if period not in ("daily", "weekly", "monthly", "minute"):
        raise HTTPException(400, "period 仅支持 daily / weekly / monthly / minute")
    p = db.get(Product, product_id)
    if not p:
        raise HTTPException(404, "产品不存在")
    if adjust not in ("qfq", "none"):
        raise HTTPException(400, 'adjust 仅支持 qfq / none')
    data = quant.get_kline(p.code, p.product_type, period, adjust=adjust)
    # 数据时刻语义：收盘后/周末/盘前 → 最近收盘时刻；盘中 → 当前分钟
    _phase = quant._market_now()
    data["as_of"] = (_dt_now().strftime("%Y-%m-%d %H:%M") if _phase["phase"] == "trading"
                     else _phase["last_trading_day"] + " 15:00（收盘）")
    # 叠加当前用户在该标的的历史成交（K线买卖标记）
    trades = (db.query(Trade)
              .filter(Trade.user_id == user.id, Trade.product_id == product_id)
              .order_by(Trade.traded_at)
              .all())
    data["my_trades"] = [{
        "date": (t.traded_at.date().isoformat() if t.traded_at else ""),
        "direction": t.direction, "price": t.price, "quantity": t.quantity,
        "note": t.note,
    } for t in trades]
    return data


@quant_router.get("/realtime/{product_id}", summary="实时行情快照（最新价/涨跌幅/量比/换手率/成交额）")
def realtime(product_id: int, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    p = db.get(Product, product_id)
    if not p:
        raise HTTPException(404, "产品不存在")
    quote = quant.realtime_quote(p.code, p.product_type)
    if quote is None:
        return {"available": False,
                "message": "实时快照暂不可用（非交易时段或行情源异常），可参考K线图"}
    return {"available": True, "code": p.code, "name": p.name, **quote}


@quant_router.get("/depth/{product_id}", summary="五档盘口（买一~买五/卖一~卖五）")
def depth(product_id: int, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    p = db.get(Product, product_id)
    if not p:
        raise HTTPException(404, "产品不存在")
    return quant.bid_ask_depth(p.code)


@quant_router.get("/fundflow/{product_id}", summary="资金流向（主力/超大单/大单/中单/小单净流入）")
def fundflow(product_id: int, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    p = db.get(Product, product_id)
    if not p:
        raise HTTPException(404, "产品不存在")
    return quant.stock_fund_flow(p.code)


@quant_router.get("/market-tabs", summary="行情页聚合（大盘状态/指数/涨跌家数/成交额/资金流/板块/个股榜）")
def market_tabs(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    data = quant.market_tabs()
    # 板块页签的资金流 TOP20 也在这里返回（monitor 内部有独立缓存）
    data["monitor"] = quant.monitor_data()
    # 个股榜补充 product_id，支持前端点击跳转标的详情
    code_to_id = {c: i for i, c in db.query(Product.id, Product.code).all()}
    for row in data["stock_rank"]["gainers"] + data["stock_rank"]["losers"]:
        row["pid"] = code_to_id.get(row["code"])
    return data


@quant_router.get("/hot-stocks", summary="热门股实时榜（腾讯源，50只活跃股）")
def hot_stocks(user: User = Depends(get_current_user)):
    return quant.hot_stocks_realtime()


@quant_router.get("/monitor", summary="盯盘大屏（三大指数分时/领涨板块分时/行业资金流）")
def monitor(user: User = Depends(get_current_user)):
    return quant.monitor_data()


@quant_router.get("/watchlist-quotes", summary="自选标的实时行情表")
def watchlist_quotes(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    return quant.watchlist_realtime_quotes(db, user.id)


@quant_router.get("/market-overview", summary="市场概览（大盘指数/板块涨跌榜/板块资金流）")
def market_overview(user: User = Depends(get_current_user)):
    """收盘后走三级缓存（内存→当日文件→源，零外呼秒开）；盘中三路并行实时拉取。"""
    from datetime import datetime as _dt

    # 收盘后/周末/盘前显示最近收盘时刻（数据冻结语义），盘中显示当前分钟
    _phase = quant._market_now()
    if _phase["phase"] == "trading":
        as_of = _dt.now().strftime("%Y-%m-%d %H:%M")
        import concurrent.futures
        with concurrent.futures.ThreadPoolExecutor(max_workers=3) as pool:
            f_idx = pool.submit(quant.market_indices)
            f_sec = pool.submit(quant.board_sectors)
            f_flow = pool.submit(quant.sector_fund_flow_rank)
        return {
            "as_of": as_of,
            "indices": {**f_idx.result(), "as_of": as_of},
            "sectors": {**f_sec.result(), "as_of": as_of},
            "sector_flow": {**f_flow.result(), "as_of": as_of},
        }
    # 收盘冻结：复用三级缓存（indices/boards 来自 market_tabs 文件缓存；板块资金流来自 monitor 文件缓存）
    as_of = _phase["last_trading_day"] + " 15:00（收盘）"
    tabs = quant.market_tabs()
    mon = quant.monitor_data()
    return {
        "as_of": as_of,
        "indices": {**(tabs.get("indices") or {}), "as_of": as_of},
        "sectors": {**(tabs.get("boards") or {}), "as_of": as_of},
        "sector_flow": {**(mon.get("sector_flow") or {}), "as_of": as_of},
    }


class BatchIn(BaseModel):
    ids: list[int] = Field(max_length=30, description="标的 id 列表，单次最多 30 只")


@quant_router.post("/profiles", summary="批量风险画像（自选池，单次最多 30 只）")
def batch_profiles(body: BatchIn, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    products = db.query(Product).filter(Product.id.in_(body.ids)).all()
    by_id = {p.id: p for p in products}
    return [_profile_payload(by_id[i]) for i in body.ids if i in by_id]
