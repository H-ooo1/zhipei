"""量化指标服务：AKShare 真实行情 → 风险画像指标。

- 拉取日收盘价，计算年化收益、年化波动、最大回撤、夏普比率
- 内存缓存 1 小时，避免高频请求行情源
- AKShare 拉取失败（断网/接口变动/限流）自动降级为模拟随机游走，
  并在返回中如实标注 data_source（降级原则：网络故障不阻塞业务）
"""

import json
import logging
import math
import random
import threading
from pathlib import Path
import os
import time
from datetime import datetime, timedelta
from app.core.database import SessionLocal

TRADING_DAYS = 244  # A股年交易日
RISK_FREE = 0.02  # 无风险利率（夏普计算用）
CACHE_TTL_SECONDS = 3600
HISTORY_DAYS = 365  # 拉一年日线

logger = logging.getLogger(__name__)

_cache: dict[str, tuple[datetime, list[float]]] = {}


def _fetch_akshare(code: str, product_type: str) -> list[float] | None:
    """拉真实日线收盘价；任何异常返回 None（由调用方降级）。"""
    if not BREAKER.can_use("em_kline"):
        return None
    try:
        import akshare as ak

        end = datetime.now().strftime("%Y%m%d")
        start = (datetime.now() - timedelta(days=HISTORY_DAYS)).strftime("%Y%m%d")
        if product_type == "stock":
            RATE.wait()  # 全局限速
            df = ak.stock_zh_a_hist(symbol=code, period="daily",
                                    start_date=start, end_date=end, adjust="qfq")
        else:  # ETF / 基金
            RATE.wait()  # 全局限速
            df = ak.fund_etf_hist_em(symbol=code, period="daily",
                                     start_date=start, end_date=end, adjust="qfq")
        closes = df["收盘"].astype(float).tolist()
        return closes if len(closes) >= 60 else None  # 数据太少不算指标
    except Exception:
        return None


def _synthetic_walk(code: str, days: int = 244, product_type: str | None = None) -> list[float]:
    """降级用：以产品代码为种子的确定性随机游走（同一代码每次结果一致）。

    波动/漂移按品类区分：货基极低波、债基低波、股票/ETF 标准波——降级态风险画像不至于严重失真。
    模拟数据，不代表真实走势。
    """
    import random

    _type = (product_type or "").lower()
    if "money" in _type:
        drift, vol = 0.00002, 0.0003   # 货基：极低波
    elif "bond" in _type:
        drift, vol = 0.00008, 0.003    # 债基：低波
    else:
        drift, vol = 0.0002, 0.015     # 股票/ETF/混合：标准波
    rng = random.Random(f"zhipei-{code}")
    price, closes = 100.0, []
    for _ in range(days):
        price *= math.exp(rng.gauss(drift, vol))
        closes.append(round(price, 4))
    return closes


def _get_closes(code: str, product_type: str) -> tuple[list[float], str]:
    now = datetime.now()
    hit = _cache.get(code)
    if hit and (now - hit[0]).total_seconds() < CACHE_TTL_SECONDS:
        return hit[1], "cache"

    closes = _fetch_akshare(code, product_type)
    source = "akshare（东方财富真实行情）"
    if closes is None:
        closes = _synthetic_walk(code, product_type=product_type)
        source = "offline_sim（行情源不可用，降级为模拟行情）"
    _cache[code] = (now, closes)
    return closes, source


def compute_indicators(closes: list[float]) -> dict:
    """由日收盘价序列计算核心量化指标。序列不足 2 根时返回全零（防除零）。"""
    if len(closes) < 2 or closes[0] == 0:
        return {"annual_return": 0.0, "annual_vol": 0.0, "max_drawdown": 0.0, "sharpe": 0.0,
                "usable": False}  # 键与正常返回对齐（usable 标记不可用）
    returns = [closes[i] / closes[i - 1] - 1 for i in range(1, len(closes))]
    total_return = closes[-1] / closes[0] - 1
    years = len(closes) / TRADING_DAYS
    annual_return = (1 + total_return) ** (1 / years) - 1 if years > 0 else 0.0

    mean_r = sum(returns) / len(returns)
    variance = sum((r - mean_r) ** 2 for r in returns) / (len(returns) - 1)
    annual_vol = math.sqrt(max(variance, 0)) * math.sqrt(TRADING_DAYS)

    peak, max_drawdown = closes[0], 0.0
    for price in closes:
        peak = max(peak, price)
        max_drawdown = max(max_drawdown, 1 - price / peak)

    sharpe = (annual_return - RISK_FREE) / annual_vol if annual_vol > 1e-9 else 0.0
    return {
        "annual_return": round(annual_return, 4),
        "annual_vol": round(annual_vol, 4),
        "max_drawdown": round(max_drawdown, 4),
        "sharpe": round(sharpe, 2),
        "usable": True,
        "low_sample": len(closes) < 60,  # 样本不足60根：年化口径被放大，指标仅供参考
    }


def product_risk_profile(code: str, product_type: str) -> dict:
    closes, source = _get_closes(code, product_type)
    indicators = compute_indicators(closes)
    # 走势迷你图数据：均匀降采样到 ≤60 个点，供前端画折线
    step = max(1, len(closes) // 60)
    spark = [round(c, 2) for c in closes[::step]][-60:]
    return {"data_source": source, "spark": spark, **indicators}


# ==================== K线与实时行情（东财源） ====================

KLINE_TTL = 1800         # 日K缓存 30 分钟（日K当天内不变，可长缓存）
MINUTE_TTL = 60          # 分时缓存 1 分钟
SPOT_TTL = 60            # 实时快照缓存 1 分钟（轮询折中）


# ==================== 数据源熔断器（Circuit Breaker） ====================

class RateLimiter:
    """全局外部请求限速（防封核心）：
    1. 随机抖动：间隔在基准的 ±40% 随机浮动（固定间隔的机器节奏是风控最易识别的特征）；
    2. 自适应退避：任一源被拒 → 全局基准间隔 ×1.6（上限5s，示弱存活）；
       连续 20 次成功 → 基准 ×0.85 缓慢回落（下限 0.5s）。"""

    _base = 0.8   # 基准间隔
    _cur = 0.8    # 当前自适应间隔
    _last = 0.0
    _ok_streak = 0
    _lock = threading.Lock()

    @classmethod
    def wait(cls):
        import os
        import random

        if os.environ.get('PYTEST_CURRENT_TEST'):
            return  # 测试环境跳过限速
        import time as _t

        with cls._lock:
            now = _t.monotonic()
            gap = random.uniform(cls._cur * 0.6, cls._cur * 1.4)  # ±40% 随机抖动
            wait_s = cls._last + gap - now
            if wait_s > 0:
                _t.sleep(wait_s)
            cls._last = _t.monotonic()

    @classmethod
    def penalize(cls):
        """源被拒时调用：拉长全局基准（指数退避）。"""
        with cls._lock:
            cls._cur = min(5.0, cls._cur * 1.6)
            cls._ok_streak = 0
            logger.info("限速自适应：基准间隔拉长至 %.2fs（源被拒，示弱存活）", cls._cur)

    @classmethod
    def reward(cls):
        """连续成功时调用：缓慢回落。"""
        with cls._lock:
            cls._ok_streak += 1
            if cls._ok_streak >= 20 and cls._cur > cls._base:
                cls._cur = max(cls._base, cls._cur * 0.85)
                cls._ok_streak = 0


RATE = RateLimiter()


class SourceBreaker:
    """统一数据源熔断：连续失败≥2次 → OPEN 跳过该源（0等待）；
    冷却到期放行一次试探，成功复位、失败冷却翻倍（30s→60s→…→3600s 封顶）。"""

    COOLDOWN_STEPS = [30, 60, 300, 900, 3600]

    def __init__(self):
        self._state: dict[str, dict] = {}
        self._lock = threading.Lock()  # 熔断状态并发保护（与 RateLimiter._lock 同思路）

    def can_use(self, source: str) -> bool:
        with self._lock:
            return self._can_use_locked(source)

    def _can_use_locked(self, source: str) -> bool:
        st = self._state.get(source)
        if not st:
            return True
        if st["open_until"] and datetime.now() < st["open_until"]:
            return False
        return True

    def record_ok(self, source: str) -> None:
        with self._lock:
            self._record_ok_locked(source)

    def _record_ok_locked(self, source: str) -> None:
        self._state.pop(source, None)
        RATE.reward()  # 成功 → 连续成功计数（基准间隔缓慢回落）

    def record_fail(self, source: str) -> None:
        with self._lock:
            self._record_fail_locked(source)

    def _record_fail_locked(self, source: str) -> None:
        RATE.penalize()  # 被拒 → 全局基准间隔拉长（示弱存活）
        st = self._state.setdefault(source, {"fails": 0, "open_until": None, "step": 0, "last_err": None})
        st["fails"] += 1
        if st["fails"] >= 2:  # 连续失败2次 → 熔断
            step = min(st["step"], len(self.COOLDOWN_STEPS) - 1)
            st["open_until"] = datetime.now() + timedelta(seconds=self.COOLDOWN_STEPS[step])
            st["step"] += 1
            logger.warning("数据源[%s]熔断开启，冷却 %ss（连续失败 %s 次）", source, self.COOLDOWN_STEPS[step], st["fails"])

    def snapshot(self) -> dict:
        now = datetime.now()
        out = {}
        for src, st in self._state.items():
            remain = int((st["open_until"] - now).total_seconds()) if st["open_until"] and now < st["open_until"] else 0
            out[src] = {"open": remain > 0, "cooldown_left": remain, "fails": st["fails"]}
        return out


BREAKER = SourceBreaker()

_kline_cache: dict[tuple, tuple[datetime, list[dict]]] = {}
_spot_cache: dict[str, tuple[datetime, dict[str, dict]]] = {}
_spot_refreshing: set[str] = set()
_spot_fail_until: dict[str, datetime] = {}  # 拉取失败后的冷却期（期间快速回落静态价，不阻塞请求）


def _kline_daily(code: str, product_type: str) -> list[dict] | None:
    if not BREAKER.can_use("em_kline"):
        return None
    try:
        import akshare as ak

        end = datetime.now().strftime("%Y%m%d")
        start = (datetime.now() - timedelta(days=1100)).strftime("%Y%m%d")  # 约3年，支持回看
        if product_type == "stock":
            RATE.wait()  # 全局限速
            df = ak.stock_zh_a_hist(symbol=code, period="daily",
                                    start_date=start, end_date=end, adjust="qfq")
        else:
            RATE.wait()  # 全局限速
            df = ak.fund_etf_hist_em(symbol=code, period="daily",
                                     start_date=start, end_date=end, adjust="qfq")
        bars = [
            {"date": str(r["日期"]), "open": float(r["开盘"]), "close": float(r["收盘"]),
             "low": float(r["最低"]), "high": float(r["最高"]), "volume": float(r["成交量"])}
            for _, r in df.iterrows()
        ]
        return bars[-800:] if len(bars) >= 10 else None
    except Exception as exc:
        BREAKER.record_fail("em_kline")
        logger.warning("日K拉取失败 %s: %s", code, exc)
        logger.warning("日K拉取失败 %s: %s", code, exc)
        return None


def _kline_minute(code: str, product_type: str) -> list[dict] | None:
    try:
        import akshare as ak

        if product_type == "stock":
            RATE.wait()  # 全局限速
            df = ak.stock_zh_a_hist_min_em(symbol=code, period="1", adjust="")
        else:
            RATE.wait()  # 全局限速
            df = ak.fund_etf_hist_min_em(symbol=code, period="1", adjust="")
        rows = [
            {"date": str(r["时间"])[-5:] if "时间" in r else str(r.iloc[0])[-5:],
             "close": float(r["收盘"]), "open": float(r["开盘"]),
             "low": float(r["最低"]), "high": float(r["最高"]), "volume": float(r["成交量"])}
            for _, r in df.iterrows()
        ]
        return rows[-240:] if len(rows) >= 10 else None
    except Exception as exc:
        logger.warning("分时拉取失败 %s: %s", code, exc)
        return None


def _synthetic_kline(code: str, n: int = 120, kind: str = "day") -> list[dict]:
    """模拟K线兜底。kind=day 生成递推真实日期（YYYY-MM-DD）；kind=minute 生成 HH:MM。"""
    import random
    import datetime as _dt

    rnd = random.Random(hash(code) & 0xFFFF)
    base = rnd.uniform(8, 60)
    out = []
    price = base

    now = _dt.datetime.now()
    if kind == "day":
        # 从 n 个交易日前开始（跳过周末）
        dates = []
        d = now.date()
        while len(dates) < n:
            if d.weekday() < 5:
                dates.append(d.isoformat())
            d -= _dt.timedelta(days=1)
        dates.reverse()
        for i in range(n):
            o = price
            price = max(0.5, price * (1 + rnd.uniform(-0.045, 0.05)))
            c = price
            h = max(o, c) * (1 + rnd.uniform(0, 0.012))
            low = min(o, c) * (1 - rnd.uniform(0, 0.012))
            out.append({"date": dates[i], "open": round(o, 3), "close": round(c, 3),
                        "high": round(h, 3), "low": round(low, 3), "volume": rnd.randint(8000, 90000)})
        return out

    for i in range(n):
        minutes = 570 + i  # 09:30 起
        t = f"{minutes // 60:02d}:{minutes % 60:02d}"
        o = price
        price = max(0.5, price * (1 + rnd.uniform(-0.006, 0.006)))
        out.append({"date": t, "open": round(o, 3), "close": round(price, 3),
                    "high": round(max(o, price) * 1.001, 3), "low": round(min(o, price) * 0.999, 3),
                    "volume": rnd.randint(100, 900)})
    return out


def _resample_kline(bars: list[dict], kind: str) -> list[dict]:
    """日K聚合为周K/月K（开=首日开，收=末日收，高/低取极值，量累加）。先按日期升序排序再分组（防上游乱序）。"""
    bars = sorted(bars, key=lambda b: b["date"])
    groups: dict[str, dict] = {}
    order: list[str] = []
    for b in bars:
        d = datetime.strptime(b["date"], "%Y-%m-%d")
        if kind == "weekly":
            iso = d.isocalendar()
            key = f"{iso[0]}-W{iso[1]:02d}"
        else:
            key = b["date"][:7]
        if key not in groups:
            groups[key] = {"date": b["date"], "open": b["open"], "close": b["close"],
                           "high": b["high"], "low": b["low"], "volume": 0.0}
            order.append(key)
        g = groups[key]
        g["close"] = b["close"]
        g["high"] = max(g["high"], b["high"])
        g["low"] = min(g["low"], b["low"])
        g["volume"] += b["volume"]
        g["date"] = b["date"]  # 组内最后一个交易日
    return [groups[k] for k in order]


def _kline_db_read(code: str) -> list[dict] | None:
    """从 MySQL 读取已落库的日K历史。"""
    try:
        from sqlalchemy import text

        from app.core.database import engine

        with engine.connect() as conn:
            rows = conn.execute(text(
                "SELECT date, open, high, low, close, volume FROM kline_daily "
                "WHERE code = :c ORDER BY date"), {"c": code}).fetchall()
        if not rows:
            return None
        return [{"date": str(r[0]), "open": float(r[1]), "high": float(r[2]),
                 "low": float(r[3]), "close": float(r[4]), "volume": float(r[5])}
                for r in rows]
    except Exception as exc:
        logger.warning("K线库读取失败 %s: %s", code, exc)
        return None


def _kline_db_upsert(code: str, bars: list[dict]) -> None:
    """K线落库（INSERT ... ON DUPLICATE KEY UPDATE 幂等）。"""
    if not bars:
        return
    try:
        from sqlalchemy import text

        from app.core.database import engine

        params = [{"c": code, "d": b["date"], "o": b["open"], "h": b["high"],
                   "l": b["low"], "cl": b["close"], "v": b["volume"]} for b in bars]
        _sql = ("INSERT INTO kline_daily (code, date, open, high, low, close, volume) "
                "VALUES (:c, :d, :o, :h, :l, :cl, :v) "
                "ON DUPLICATE KEY UPDATE open=VALUES(open), high=VALUES(high), "
                "low=VALUES(low), close=VALUES(close), volume=VALUES(volume)")
        with engine.begin() as conn:
            for i in range(0, len(params), 200):  # 分批写入（防参数包过大）
                conn.execute(text(_sql), params[i:i + 200])
    except Exception as exc:
        logger.warning("K线落库失败 %s: %s", code, exc)


def _market_now() -> dict:
    """当前市场状态：开盘前/盘中/收盘后/周末。"""
    now = datetime.now()
    weekday = now.weekday() < 5
    minutes = now.hour * 60 + now.minute
    if not weekday:
        return {"phase": "weekend", "last_trading_day": _last_trading_day(now)}
    if minutes < 9 * 60 + 30:
        return {"phase": "pre", "last_trading_day": _last_trading_day(now)}
    if 9 * 60 + 30 <= minutes <= 15 * 60:
        return {"phase": "trading", "last_trading_day": now.date().isoformat()}
    return {"phase": "closed", "last_trading_day": now.date().isoformat()}


def _cache_ttl(base: int) -> int:
    """按市场相位返回缓存TTL：盘中用基础TTL；收盘后/周末/盘前 → 到下一个交易日开盘。
    效果：收盘后所有行情数据（快照/指数/板块/热门股）整天冻结，零外部请求。"""
    phase = _market_now()["phase"]
    if phase == "trading":
        return base
    now = datetime.now()
    d = now
    for _ in range(9):
        candidate = d.replace(hour=9, minute=30, second=0, microsecond=0)
        if d.weekday() < 5 and candidate > now:
            return max(base, int((candidate - now).total_seconds()))
        d += timedelta(days=1)
        candidate = d.replace(hour=9, minute=30, second=0, microsecond=0)
        if d.weekday() < 5:
            return max(base, int((candidate - now).total_seconds()))
    return base


def _last_trading_day(now) -> str:
    d = now.date()
    if d.weekday() < 5 and now.hour * 60 + now.minute >= 15 * 60:
        return d.isoformat()
    d -= timedelta(days=1)
    while d.weekday() >= 5:
        d -= timedelta(days=1)
    return d.isoformat()


def get_kline(code: str, product_type: str, period: str = "daily", adjust: str = "qfq") -> dict:
    """K线数据（缓存 + 多源降级）。

    adjust: qfq=前复权（默认） / none=不复权。daily/weekly/monthly 适用。
    """
    now = datetime.now()
    key = (code, period, adjust)
    ttl = MINUTE_TTL if period == "minute" else KLINE_TTL
    hit = _kline_cache.get(key)
    if hit and (now - hit[0]).total_seconds() < ttl:
        return {"bars": hit[1], "data_source": "cache",
                "as_of": (hit[1][-1]["date"] if hit[1] else now.date().isoformat())}

    if period == "minute":
        # 分时源链：腾讯盘中分时 → 新浪1分钟（收盘后可用）→ 东财 → 模拟
        bars = tx_stock_minutes(code)
        if bars:
            source = "tencent（腾讯财经真实分时）"
        else:
            bars = sina_minutes(code)
            if bars:
                source = "sina（新浪财经真实1分钟线）"
            else:
                bars = _kline_minute(code, product_type)
                source = "akshare（东方财富真实行情）"
        if bars is None:
            bars = _synthetic_kline(code, 240, kind="minute")
            source = "offline_sim（行情源不可用，降级为模拟K线）"
        _kline_cache[key] = (now, bars)
        return {"bars": bars, "data_source": source,
        "as_of": (bars[-1]["date"] if bars else now.date().isoformat())}

    # ---- daily / weekly / monthly ----
    # 0) 本地落库优先：收盘后/周末数据冻结，库里有最新交易日 → 0 外部请求
    mk = _market_now()
    db_bars = _kline_db_read(code)
    if db_bars and db_bars[-1]["date"] >= mk["last_trading_day"]:
        bars = db_bars if period == "daily" else _resample_kline(db_bars, period)
        src = "local（本地落库，零外部请求）" if period == "daily" else "local（本地日K聚合）"
        _kline_cache[key] = (now, bars)
        return {"bars": bars, "data_source": src,
        "as_of": (bars[-1]["date"] if bars else now.date().isoformat())}

    # 1) 腾讯直接拉对应周期
    tx_map = {"daily": ("day", 700), "weekly": ("week", 260), "monthly": ("month", 100)}
    kt, cnt = tx_map[period]
    tx_bars = tx_kline_bars(code, kt, cnt, adjust=adjust if adjust in ("qfq",) else "qfq")
    if tx_bars:
        _kline_db_upsert(code, tx_bars)  # 落库：下次 0 请求
        _kline_cache[key] = (now, tx_bars)
        return {"bars": tx_bars, "data_source": "tencent（腾讯财经真实行情）",
        "as_of": (bars[-1]["date"] if bars else now.date().isoformat())}

    # 2) 新浪日K（daily 直接用；weekly/monthly 由新浪日K聚合）
    sd = sina_daily_kline(code)
    if sd:
        _kline_db_upsert(code, sd)
        _kline_cache[(code, "daily")] = (now, sd)
        bars = sd if period == "daily" else _resample_kline(sd, period)
        src = "sina（新浪财经真实日K）"
        if period != "daily":
            src = "sina（新浪日K聚合）"
        _kline_cache[key] = (now, bars)
        return {"bars": bars, "data_source": src,
        "as_of": (bars[-1]["date"] if bars else now.date().isoformat())}

    # 3) 东财日K（weekly/monthly 由日K聚合）
    daily = _kline_daily(code, product_type)
    if daily:
        _kline_db_upsert(code, daily)
        _kline_cache[(code, "daily")] = (now, daily)
        bars = daily if period == "daily" else _resample_kline(daily, period)
        _kline_cache[key] = (now, bars)
        return {"bars": bars, "data_source": "akshare（东方财富真实行情）",
        "as_of": (bars[-1]["date"] if bars else now.date().isoformat())}

    # 4) Baostock（官方协议接口，合法调用永不被封——保底）
    bs_bars = bs_daily_kline(code)
    if bs_bars:
        _kline_db_upsert(code, bs_bars)
        _kline_cache[(code, "daily")] = (now, bs_bars)
        bars = bs_bars if period == "daily" else _resample_kline(bs_bars, period)
        src = "baostock（官方协议真实日K）"
        if period != "daily":
            src = "baostock（官方日K聚合）"
        _kline_cache[key] = (now, bars)
        return {"bars": bars, "data_source": src,
        "as_of": (bars[-1]["date"] if bars else now.date().isoformat())}

    # 5) 本地库有过历史（哪怕不是最新）→ 用旧库数据顶上，好过模拟
    if db_bars:
        bars = db_bars if period == "daily" else _resample_kline(db_bars, period)
        _kline_cache[key] = (now, bars)
        stale = f"（数据截至 {db_bars[-1]['date']}，源恢复后自动更新）"
        return {"bars": bars, "data_source": f"local（本地落库）{stale}",
                "as_of": (bars[-1]["date"] if bars else now.date().isoformat())}

    # 5) 最终兜底：模拟（不写缓存——源恢复后自动切回真实数据）
    bars = _synthetic_kline(code, 120)
    if period != "daily":
        bars = _resample_kline(bars, period)
    return {"bars": bars, "data_source": "offline_sim（行情源不可用，降级为模拟K线）",
        "as_of": (bars[-1]["date"] if bars else now.date().isoformat())}


def _pull_spot(product_type: str) -> dict[str, dict] | None:
    """拉全市场快照（东财），返回 {code: quote}；失败返回 None。"""
    try:
        import akshare as ak

        RATE.wait()  # 全局限速
        RATE.wait()  # 全局限速
        df = ak.stock_zh_a_spot_em() if product_type == "stock" else ak.fund_etf_spot_em()
        data = {}
        for _, r in df.iterrows():
            code = str(r.get("代码"))
            data[code] = {
                "name": str(r.get("名称")),
                "price": _f(r.get("最新价")),
                "change_pct": _f(r.get("涨跌幅")),
                "volume": _f(r.get("成交量")),
                "amount": _f(r.get("成交额")),
                "high": _f(r.get("最高")),
                "low": _f(r.get("最低")),
                "open": _f(r.get("今开")),
                "turnover_rate": _f(r.get("换手率")),
                "volume_ratio": _f(r.get("量比")),
            }
        return data or None
    except Exception as exc:
        logger.warning("实时快照拉取失败(%s): %s", product_type, exc)
        return None


def _refresh_spot_async(product_type: str) -> None:
    """后台静默刷新快照缓存（stale-while-revalidate），同类型去重。"""
    import threading

    if product_type in _spot_refreshing:
        return
    _spot_refreshing.add(product_type)

    def worker():
        try:
            data = _pull_spot(product_type)
            if data:
                _spot_cache[product_type] = (datetime.now(), data)
        finally:
            _spot_refreshing.discard(product_type)

    threading.Thread(target=worker, daemon=True).start()


def _fetch_spot(product_type: str) -> dict[str, dict] | None:
    """全市场实时快照：未过期返回缓存；过期返回旧值并后台刷新（stale-while-revalidate，
    绝不让用户在线等待行情源）；冷启动无缓存时才同步拉取一次（启动预热已兜底）。"""
    now = datetime.now()
    hit = _spot_cache.get(product_type)
    if hit:
        age = (now - hit[0]).total_seconds()
        if age < SPOT_TTL:
            return hit[1]
        _refresh_spot_async(product_type)  # 过期：立即返回旧值，后台刷新
        return hit[1]

    # 冷启动无缓存：若 60 秒内刚失败过（如行情源风控），直接回落，不让请求等
    fail_until = _spot_fail_until.get(product_type)
    if fail_until and now < fail_until:
        return None
    data = _pull_spot(product_type)
    if data:
        _spot_cache[product_type] = (now, data)
        _spot_fail_until.pop(product_type, None)
        return data
    _spot_fail_until[product_type] = now + timedelta(seconds=60)
    return None


def _f(v):
    try:
        f = float(v)
        return f if f == f else None  # NaN
    except (TypeError, ValueError):
        return None


def realtime_quote(code: str, product_type: str) -> dict | None:
    """单只标的实时快照（量比/换手率/成交额等）：腾讯优先，东财兜底。"""
    tx = tx_quote_one(code)
    if tx:
        return tx
    spot = _fetch_spot(product_type)
    if spot is None or code not in spot:
        return None
    return spot[code]


# ==================== 五档盘口 / 大盘指数 / 板块 / 资金流向 ====================

INDEX_TTL = 60
SECTOR_TTL = 60
FLOW_TTL = 60
DEPTH_TTL = 15

_index_cache: dict[str, tuple[datetime, list[dict]]] = {}
_sector_cache: dict[str, tuple[datetime, list[dict]]] = {}
_sector_fail_until: dict[str, datetime] = {}  # 东财板块/资金流失败冷却（1小时内直接走备用源/快照）
_flow_cache: dict[str, tuple[datetime, dict]] = {}
_depth_cache: dict[str, tuple[datetime, dict]] = {}


def market_indices() -> dict:
    """大盘指数：腾讯优先，东财兜底。"""
    tx = tx_indices_realtime()
    if tx:
        return {"available": True, "indices": tx}
    now = datetime.now()
    hit = _index_cache.get("main")
    if hit and (now - hit[0]).total_seconds() < INDEX_TTL:
        return {"available": True, "indices": hit[1]}
    try:
        import akshare as ak

        RATE.wait()  # 全局限速
        df = ak.stock_zh_index_spot_em(symbol="沪深重要指数")
        want = {"上证指数", "深证成指", "创业板指", "科创50", "沪深300", "中证500"}
        indices = []
        for _, r in df.iterrows():
            if r["名称"] in want:
                indices.append({
                    "name": str(r["名称"]),
                    "price": _f(r.get("最新价")),
                    "change_pct": _f(r.get("涨跌幅")),
                })
        if not indices:
            raise ValueError("指数数据为空")
        _index_cache["main"] = (now, indices)
        return {"available": True, "indices": indices}
    except Exception as exc:
        logger.warning("大盘指数拉取失败: %s", exc)
        return {"available": False, "indices": [], "message": "行情源不可用"}


def _stale_sector_fallback() -> dict:
    """板块陈旧兜底：双源都失败时用最后一份成功缓存（东财/新浪键都查）。"""
    stale = _sector_cache.get("industry") or _sector_cache.get("sina_industry")
    if stale:
        rows = stale[1]
        _gainers = sorted(rows, key=lambda r: r["change_pct"], reverse=True)[:20]
        _losers = sorted(rows, key=lambda r: r["change_pct"])[:20]
        return {"available": True, "top_gainers": _gainers, "top_losers": _losers,
                "all": rows, "source": "sina", "stale_since": stale[0].isoformat(),
                "message": f"实时源暂不可用，展示最近一次数据（{stale[0].strftime('%m-%d %H:%M')}）"}
    return {"available": False, "top_gainers": [], "top_losers": [], "all": [],
            "message": "板块数据源暂不可用（东财风控中）"}


def board_sectors() -> dict:
    """行业板块涨跌幅榜：东财优先（1小时冷却），失败切新浪行业板块。"""
    now = datetime.now()
    if now < _sector_fail_until.get("industry", datetime.min):
        sina = sina_sectors()
        if sina["available"]:
            rows = sina["all"]
            _gainers = sorted(rows, key=lambda r: r["change_pct"], reverse=True)[:20]
            _losers = sorted(rows, key=lambda r: r["change_pct"])[:20]
            return {"available": True, "top_gainers": _gainers, "top_losers": _losers,
                    "all": rows, "source": "sina"}
        return _stale_sector_fallback()
    hit = _sector_cache.get("industry")
    if hit and (now - hit[0]).total_seconds() < _cache_ttl(SECTOR_TTL):
        return {"available": True, **hit[1]}
    try:
        import akshare as ak

        RATE.wait()  # 全局限速
        df = ak.stock_board_industry_name_em()
        rows = [{"name": str(r["板块名称"]), "change_pct": _f(r.get("涨跌幅"))}
                for _, r in df.iterrows() if r.get("涨跌幅") == r.get("涨跌幅")]
        rows.sort(key=lambda x: x["change_pct"], reverse=True)
        payload = {"top_gainers": rows[:20], "top_losers": rows[-20:][::-1], "all": rows}
        _sector_cache["industry"] = (now, payload)
        return {"available": True, **payload}
    except Exception as exc:
        logger.warning("东财板块拉取失败，切新浪: %s", exc)
        _sector_fail_until["industry"] = now + timedelta(minutes=60)
        sina = sina_sectors()
        if sina["available"]:
            rows = sina["all"]
            _gainers = sorted(rows, key=lambda r: r["change_pct"], reverse=True)[:20]
            _losers = sorted(rows, key=lambda r: r["change_pct"])[:20]
            return {"available": True, "top_gainers": _gainers, "top_losers": _losers,
                    "all": rows, "source": "sina"}
        return _stale_sector_fallback()


def _flow_market(code: str) -> str:
    return "sh" if code.startswith(("6", "9")) else ("bj" if code.startswith(("8", "4")) else "sz")


def stock_fund_flow(code: str) -> dict:
    """个股资金流向：主力/超大单/大单/中单/小单 净流入（元）。"""
    now = datetime.now()
    hit = _flow_cache.get(code)
    if hit and (now - hit[0]).total_seconds() < FLOW_TTL:
        return {"available": True, **hit[1]}
    try:
        import akshare as ak

        RATE.wait()  # 全局限速
        df = ak.stock_individual_fund_flow(stock=code, market=_flow_market(code))
        latest = df.iloc[-1]
        payload = {
            "date": str(latest.get("日期")),
            "main_net": _f(latest.get("主力净流入-净额")),
            "main_pct": _f(latest.get("主力净流入-净占比")),
            "super_net": _f(latest.get("超大单净流入-净额")),
            "large_net": _f(latest.get("大单净流入-净额")),
            "mid_net": _f(latest.get("中单净流入-净额")),
            "small_net": _f(latest.get("小单净流入-净额")),
        }
        _flow_cache[code] = (now, payload)
        return {"available": True, **payload}
    except Exception as exc:
        logger.warning("资金流向拉取失败 %s: %s", code, exc)
        return {"available": False, "message": "该标的资金流向暂不可用（ETF或数据源异常）"}


SECTOR_FLOW_SNAPSHOT = Path(__file__).resolve().parents[2] / "data" / "sector_flow_snapshot.json"


def _save_flow_snapshot(payload: dict) -> None:
    """把最近一次成功的资金流数据持久化到本地（封禁期间展示最近快照）。"""
    try:
        SECTOR_FLOW_SNAPSHOT.parent.mkdir(parents=True, exist_ok=True)
        SECTOR_FLOW_SNAPSHOT.write_text(
            json.dumps({"saved_at": datetime.now().isoformat(timespec="seconds"),
                        "data_date": payload.get("date"), **payload}, ensure_ascii=False),
            encoding="utf-8")
    except Exception as exc:
        logger.warning("资金流快照写入失败: %s", exc)


def _load_flow_snapshot() -> dict | None:
    try:
        if SECTOR_FLOW_SNAPSHOT.exists():
            d = json.loads(SECTOR_FLOW_SNAPSHOT.read_text(encoding="utf-8"))
            d["snapshot"] = True
            d["as_of"] = d.get("data_date") or d.get("saved_at", "")[:10]
            return d
    except Exception as exc:
        logger.warning("资金流快照读取失败: %s", exc)
    return None


def sector_fund_flow_rank() -> dict:
    """行业板块资金流向排名：东财优先（1小时冷却），失败回落本地最近快照。"""
    now = datetime.now()
    if now < _sector_fail_until.get("flow", datetime.min):
        snap = _load_flow_snapshot()
        if snap:
            return {"available": True, **snap}
        return {"available": False, "top_inflow": [], "top_outflow": [], "message": "行情源不可用"}
    hit = _sector_cache.get("flow")
    if hit and (now - hit[0]).total_seconds() < _cache_ttl(SECTOR_TTL):
        return {"available": True, **hit[1]}
    try:
        import akshare as ak

        RATE.wait()  # 全局限速
        df = ak.stock_sector_fund_flow_rank(indicator="今日", sector_type="行业资金流")
        rows = [{"name": str(r["名称"]), "main_net": _f(r.get("今日主力净流入-净额")),
                 "main_pct": _f(r.get("今日主力净流入最大股"))}
                for _, r in df.iterrows()]
        rows = [r for r in rows if r["main_net"] is not None
                and abs(r["main_net"]) <= 2e11]  # 脏数据过滤：单板块|净流入|>2000亿必为源异常（与同花顺分支同标准）
        rows.sort(key=lambda x: x["main_net"], reverse=True)
        payload = {"top_inflow": rows[:20], "top_outflow": rows[-20:][::-1]}
        _sector_cache["flow"] = (now, payload)
        _save_flow_snapshot(payload)
        return {"available": True, **payload}
    except Exception as exc:
        logger.warning("东财板块资金流失败，尝试同花顺: %s", exc)
        # 第二源：同花顺（独立数据源，主力净流入口径略有差异但方向一致）
        ths = _ths_sector_flow()
        if ths:
            payload = {"top_inflow": ths[:20], "top_outflow": ths[-20:][::-1]}
            _sector_cache["flow"] = (now, payload)
            _save_flow_snapshot(payload)
            return {"available": True, "source": "ths", **payload}
        _sector_fail_until["flow"] = now + timedelta(minutes=60)
        snap = _load_flow_snapshot()
        if snap:
            return {"available": True, **snap}
        return {"available": False, "top_inflow": [], "top_outflow": [], "message": "行情源不可用"}


def _ths_sector_flow() -> list[dict] | None:
    """同花顺行业资金流（净额单位=元，与东财口径一致，无需换算）。"""
    if not BREAKER.can_use("ths_flow"):
        return None
    try:
        import akshare as ak

        RATE.wait()  # 全局限速（拟人化节奏）
        df = ak.stock_fund_flow_industry(symbol="即时")
        rows = []
        for _, r in df.iterrows():
            net = _f(r.get("净额"))  # 单位=亿（实测半导体 63.97 亿）
            name = str(r.get("行业", "")).strip()
            if net is None or not name:
                continue
            if abs(net) > 2000:  # 脏数据过滤：单板块日主力净流入极值≈几百亿，超2000亿必为源异常
                logger.warning("同花顺资金流脏数据剔除: %s 净额=%s亿", name, net)
                continue
            rows.append({"name": name, "main_net": round(net * 1e8, 0),  # 亿 → 元（与东财口径一致）
                         "main_pct": _f(r.get("行业-涨跌幅"))})
        if len(rows) < 10:
            BREAKER.record_fail("ths_flow")
            return None
        rows.sort(key=lambda x: x["main_net"], reverse=True)
        BREAKER.record_ok("ths_flow")
        return rows
    except Exception as exc:
        BREAKER.record_fail("ths_flow")
        logger.warning("同花顺资金流拉取失败: %s", exc)
        return None


def bid_ask_depth(code: str) -> dict:
    """五档盘口：买一~买五 / 卖一~卖五 价格与数量。"""
    now = datetime.now()
    hit = _depth_cache.get(code)
    if hit and (now - hit[0]).total_seconds() < DEPTH_TTL:
        return {"available": True, **hit[1]}
    try:
        import akshare as ak

        RATE.wait()  # 全局限速
        df = ak.stock_bid_ask_em(symbol=code)
        kv = {str(r["item"]): r["value"] for _, r in df.iterrows()}
        depth = {
            "bids": [{"level": i, "price": _f(kv.get(f"buy_{i}")), "volume": _f(kv.get(f"buy_{i}_vol"))} for i in range(1, 6)],
            "asks": [{"level": i, "price": _f(kv.get(f"sell_{i}")), "volume": _f(kv.get(f"sell_{i}_vol"))} for i in range(1, 6)],
        }
        _depth_cache[code] = (now, depth)
        return {"available": True, **depth}
    except Exception as exc:
        logger.warning("五档盘口拉取失败 %s: %s", code, exc)
        return {"available": False, "message": "盘口暂不可用（非交易时段或数据源异常）"}


# ==================== 行情页（大盘/板块/个股三页签） ====================

_tabs_cache: dict[str, tuple[datetime, dict]] = {}


def market_status() -> dict:
    """A股交易状态：交易中 / 已收盘 / 盘前 / 休市（周末）。"""
    now = datetime.now()
    names = ["星期一", "星期二", "星期三", "星期四", "星期五", "星期六", "星期日"]
    wd = now.weekday()
    minutes = now.hour * 60 + now.minute
    if wd >= 5:
        label = "休市"
    elif (9 * 60 + 30 <= minutes <= 11 * 60 + 30) or (13 * 60 <= minutes <= 15 * 60):
        label = "交易中"
    elif minutes < 9 * 60 + 30:
        label = "盘前"
    else:
        label = "已收盘"
    return {"label": label, "date": f"{now:%Y-%m-%d} {names[wd]}"}


def advance_decline_stats() -> dict | None:
    """涨跌家数 + 今日成交额（来自全市场快照）。"""
    spot = _fetch_spot("stock")
    if not spot:
        return None
    up = sum(1 for v in spot.values() if (v.get("change_pct") or 0) > 0)
    down = sum(1 for v in spot.values() if (v.get("change_pct") or 0) < 0)
    amount = sum(v.get("amount") or 0 for v in spot.values())
    return {"up": up, "down": down, "flat": len(spot) - up - down,
            "total_amount": round(amount, 0)}


def market_fund_flow_today() -> dict | None:
    """大盘主力资金净流入（今日与上一交易日）。"""
    try:
        import akshare as ak

        RATE.wait()  # 全局限速
        df = ak.stock_market_fund_flow()
        latest = df.iloc[-1]
        prev = df.iloc[-2] if len(df) >= 2 else None
        col = next((c for c in df.columns if "主力净流入" in c and "净额" in c), None)
        if col is None:
            return None
        today = _f(latest[col])
        yesterday = _f(prev[col]) if prev is not None else None
        return {"today": today, "yesterday": yesterday,
                "date": str(latest.get("日期"))}
    except Exception as exc:
        logger.warning("大盘资金流拉取失败: %s", exc)
        return None


def stock_rank() -> dict:
    """个股涨跌幅榜（来自全市场快照，零额外请求）。"""
    spot = _fetch_spot("stock")
    if not spot:
        return {"gainers": [], "losers": []}
    rows = [{"code": c, "name": v.get("name") or "", "price": v.get("price"),
             "change_pct": v.get("change_pct") or 0}
            for c, v in spot.items() if v.get("price")]
    rows.sort(key=lambda x: x["change_pct"], reverse=True)
    return {"gainers": rows[:15], "losers": rows[-15:][::-1]}


def live_prices(codes: list[str], fallbacks: dict[str, float]) -> dict[str, float]:
    """批量实时价：一次腾讯批量请求（N+1 消除），收盘后直接库内价，失败回落库内价。"""
    codes = [c for c in codes if c]
    if not codes:
        return {}
    if _market_now()["phase"] != "trading":
        return {c: fallbacks.get(c, 0.0) for c in codes}
    q = tx_quotes(codes)
    out = {}
    for c in codes:
        out[c] = (q.get(c) or {}).get("price") or fallbacks.get(c, 0.0)
    return out


def live_price(code: str, product_type: str, fallback: float) -> float:
    """实时价：盘中走腾讯批量报价；收盘后/周末直接用库内收盘价（0 外部请求）。"""
    if _market_now()["phase"] != "trading":
        return fallback
    q = tx_quote_one(code)
    if q and q.get("price"):
        return q["price"]
    spot = _fetch_spot(product_type)
    if spot and code in spot and spot[code].get("price"):
        return spot[code]["price"]
    return fallback


def active_watch_codes(db) -> list[str]:
    """盘中需要实时价的标的：精选池 + 有持仓/自选/成交记录的标的（收缩刷新范围，防风控）。"""
    from app.models import Position, Trade, WatchlistItem, Product

    codes = set()
    for (c,) in db.query(Product.code).filter(Product.curated == 1).all():
        codes.add(c)
    for (c,) in (db.query(Product.code).join(Position, Position.product_id == Product.id)
                 .filter(Position.quantity > 0).all()):
        codes.add(c)
    for (c,) in (db.query(Product.code).join(WatchlistItem, WatchlistItem.product_id == Product.id).all()):
        codes.add(c)
    for (c,) in (db.query(Product.code).join(Trade, Trade.product_id == Product.id)
                 .limit(200).all()):
        codes.add(c)
    return list(codes)


def update_product_prices(db, full_pool: bool = False) -> int:
    """实时价刷新（腾讯批量优先）。默认只刷活跃标的（精选+持仓+自选+交易）；full_pool=True 时全池（收盘同步用）。"""
    from sqlalchemy import text as _text

    from app.models import Product

    updated = 0
    if full_pool:
        all_codes = [c for (c,) in db.query(Product.code).all()]
    else:
        all_codes = active_watch_codes(db)
    if not all_codes:
        return 0
    tx = tx_quotes(all_codes)
    if tx:
        params = [{"c": c, "p": v["price"]} for c, v in tx.items() if v.get("price")]
        if params:
            db.execute(_text("UPDATE products SET latest_price = :p WHERE code = :c"), params)
            updated += len(params)

    spot = _fetch_spot("stock")
    if spot:
        params = [{"c": c, "p": v["price"]} for c, v in spot.items() if v.get("price")]
        if params:
            db.execute(_text("UPDATE products SET latest_price = :p WHERE code = :c"), params)
            updated += len(params)
    etf_spot = _fetch_spot("fund")
    if etf_spot:
        codes = [c for (c,) in db.query(Product.code).filter(Product.curated == 1).all()]
        params = [{"c": c, "p": etf_spot[c]["price"]} for c in codes
                  if c in etf_spot and etf_spot[c].get("price")]
        if params:
            db.execute(_text("UPDATE products SET latest_price = :p WHERE code = :c"), params)
            updated += len(params)
    db.commit()
    return updated


def board_concepts() -> dict:
    """概念板块涨跌幅全量：东财优先（1小时冷却），失败切新浪概念。"""
    now = datetime.now()
    if now < _sector_fail_until.get("concept", datetime.min):
        sina_c = sina_sectors("concept")
        if sina_c["available"]:
            return {"available": True, "all": sina_c["all"], "source": "sina"}
        return {"available": False, "all": [], "message": "概念板块数据不可用（东财风控中）"}
    hit = _sector_cache.get("concept")
    if hit and (now - hit[0]).total_seconds() < _cache_ttl(SECTOR_TTL):
        return {"available": True, "all": hit[1]}
    try:
        import akshare as ak

        RATE.wait()  # 全局限速
        df = ak.stock_board_concept_name_em()
        rows = [{"name": str(r["板块名称"]), "change_pct": _f(r.get("涨跌幅"))}
                for _, r in df.iterrows() if r.get("涨跌幅") == r.get("涨跌幅")]
        rows.sort(key=lambda x: x["change_pct"], reverse=True)
        _sector_cache["concept"] = (now, rows)
        return {"available": True, "all": rows}
    except Exception as exc:
        logger.warning("东财概念拉取失败，切新浪: %s", exc)
        _sector_fail_until["concept"] = now + timedelta(minutes=60)
        sina_c = sina_sectors("concept")
        if sina_c["available"]:
            return {"available": True, "all": sina_c["all"], "source": "sina"}
        return {"available": False, "all": [], "message": "概念板块数据不可用（东财风控中）"}


_MONITOR_FILE = os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))), "data", "monitor_cache.json")  # backend/data/
_TABS_FILE = os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))), "data", "market_tabs_cache.json")  # backend/data/


def _tabs_file_load(today: str) -> dict | None:
    """读当日文件缓存（收盘冻结：重启后零外呼秒开）。"""
    try:
        import json
        if os.path.exists(_TABS_FILE):
            with open(_TABS_FILE, encoding="utf-8") as _f:
                blob = json.load(_f)
            if blob.get("date") == today:
                return blob.get("payload")
    except Exception:
        pass  # 文件损坏→当作无缓存，重新拉源（预期降级）
    return None


def _tabs_file_save(today: str, payload: dict) -> None:
    try:
        import json
        os.makedirs(os.path.dirname(_TABS_FILE), exist_ok=True)
        with open(_TABS_FILE, "w", encoding="utf-8") as _f:
            json.dump({"date": today, "payload": payload}, _f,
                      ensure_ascii=False, default=str)  # default=str: datetime等对象序列化兜底
    except Exception:
        pass  # 写失败不影响主流程（下次重写）


def market_tabs() -> dict:
    """行情页聚合数据：内存缓存 → 当日文件缓存（收盘冻结零外呼）→ 多源并行拉取。"""
    now = datetime.now()
    hit = _tabs_cache.get("tabs")
    if hit and (now - hit[0]).total_seconds() < hit[2]:
        return hit[1]
    # 收盘/周末/盘前：读当日文件缓存（重启后也秒开、零外呼）
    _phase = _market_now()
    if _phase["phase"] != "trading":
        _fp = _tabs_file_load(_phase["last_trading_day"])
        if _fp:
            _tabs_cache["tabs"] = (now, _fp, 3600)
            return _fp

    from concurrent.futures import ThreadPoolExecutor

    with ThreadPoolExecutor(max_workers=5) as pool:
        f_idx = pool.submit(market_indices)
        f_ad = pool.submit(advance_decline_stats)
        f_fund = pool.submit(market_fund_flow_today)
        f_sector = pool.submit(board_sectors)
        f_concept = pool.submit(board_concepts)
        f_rank = pool.submit(stock_rank)
        indices = f_idx.result()
        ad = f_ad.result()
        fund = f_fund.result()
        sectors = f_sector.result()
        concepts = f_concept.result()
        rank = f_rank.result()

    payload = {
        "status": market_status(),
        "indices": indices,
        "advance_decline": ad,
        "fund_flow": fund,
        "boards": sectors,
        "concepts": concepts,
        "stock_rank": rank,
    }
    # 质量分级缓存：关键块齐全 → 收盘冻结TTL；残缺 → 短缓存60s（避免坏payload冻结一整天）
    ok = (payload.get("indices", {}).get("available")
          and payload.get("boards", {}).get("available")
          and payload.get("concepts", {}).get("available"))
    if ok and _phase["phase"] != "trading":
        _tabs_file_save(_phase["last_trading_day"], payload)  # 收盘数据落文件：重启零外呼
    if not ok:
        # 源不可用（封禁/超时）→ stale-while-error：用最近一次文件缓存兜底，永远有数据秒回
        import glob as _glob
        try:
            if os.path.exists(_TABS_FILE):
                import json as _json
                with open(_TABS_FILE, encoding="utf-8") as _f:
                    blob = _json.load(_f)
                if blob.get("payload"):
                    _tabs_cache["tabs"] = (now, blob["payload"], 60)
                    return blob["payload"]
        except Exception:
            pass  # 兜底文件也损坏 → 返回本次残缺payload（前端有各自的空态处理）
    _tabs_cache["tabs"] = (now, payload, _cache_ttl(SPOT_TTL) if ok else SPOT_TTL)
    return payload


# ==================== 盯盘大屏（多图同列） ====================

_monitor_cache: dict[str, tuple[datetime, dict]] = {}
INDEX_SYMBOLS = [("上证指数", "sh000001"), ("深证成指", "sz399001"), ("创业板指", "sz399006")]


def index_minute(name: str, symbol: str) -> dict | None:
    """指数当日分时：腾讯分钟接口优先，东财兜底。"""
    tx = tx_index_minutes(symbol)
    if tx:
        return {"name": name, "points": tx}
    try:
        import akshare as ak

        RATE.wait()  # 全局限速
        df = ak.stock_zh_index_hist_min_em(symbol=symbol, period="1")
        points = [{"t": str(r["时间"])[-5:], "close": float(r["收盘"])}
                  for _, r in df.iterrows()]
        return {"name": name, "points": points[-240:]} if len(points) >= 10 else None
    except Exception as exc:
        logger.warning("指数分时拉取失败 %s: %s", name, exc)
        return None


def board_minute(name: str) -> dict | None:
    """行业板块当日分时。"""
    try:
        import akshare as ak

        RATE.wait()  # 全局限速
        df = ak.stock_board_industry_hist_min_em(symbol=name, period="1")
        points = [{"t": str(r["时间"])[-5:], "close": float(r["收盘"])}
                  for _, r in df.iterrows()]
        return {"name": name, "points": points[-240:]} if len(points) >= 10 else None
    except Exception as exc:
        logger.warning("板块分时拉取失败 %s: %s", name, exc)
        return None


def monitor_data() -> dict:
    """盯盘大屏聚合：三大指数分时 + 领涨板块分时×2 + 行业资金流排名（缓存 60 秒）。"""
    now = datetime.now()
    hit = _monitor_cache.get("monitor")
    if hit and (now - hit[0]).total_seconds() < _cache_ttl(SPOT_TTL):
        return hit[1]
    # 收盘/周末/盘前：读当日文件缓存（重启零外呼）
    _phase = _market_now()
    if _phase["phase"] != "trading":
        try:
            import json as _mj
            if os.path.exists(_MONITOR_FILE):
                blob = _mj.load(open(_MONITOR_FILE, encoding="utf-8"))
                if blob.get("date") == _phase["last_trading_day"]:
                    _monitor_cache["monitor"] = (now, blob["payload"], 3600)
                    return blob["payload"]
        except Exception:
            pass  # 文件损坏→重新拉源（预期降级）

    from concurrent.futures import ThreadPoolExecutor

    with ThreadPoolExecutor(max_workers=6) as pool:
        f_idx = [pool.submit(index_minute, n, s) for n, s in INDEX_SYMBOLS]
        top_sectors = [s["name"] for s in board_sectors().get("top_gainers", [])[:2]]
        f_board = [pool.submit(board_minute, n) for n in top_sectors]
        f_flow = pool.submit(sector_fund_flow_rank)

    index_minutes = [r.result() for r in f_idx if r.result()]
    board_minutes = [r.result() for r in f_board if r.result()]
    payload = {
        "index_minutes": index_minutes,
        "board_minutes": board_minutes,
        "sector_flow": f_flow.result(),
    }
    _monitor_cache["monitor"] = (now, payload)
    # 收盘冻结落文件：重启零外呼
    _phase = _market_now()
    if _phase["phase"] != "trading":
        try:
            import json as _mj
            os.makedirs(os.path.dirname(_MONITOR_FILE), exist_ok=True)
            _mj.dump({"date": _phase["last_trading_day"], "payload": payload},
                     open(_MONITOR_FILE, "w", encoding="utf-8"), ensure_ascii=False, default=str)
        except Exception:
            pass  # 写失败不影响主流程
    return payload


def watchlist_realtime_quotes(db, user_id: int) -> list[dict]:
    """自选标的实时行情（来自全市场快照缓存，零额外请求）。"""
    from app.models import Product, WatchlistItem

    rows = (db.query(WatchlistItem, Product)
            .join(Product, WatchlistItem.product_id == Product.id)
            .filter(WatchlistItem.user_id == user_id)
            .all())
    # 收盘后零外呼：直接用库内收盘价（数据冻结语义）；盘中才拉实时
    if _market_now()["phase"] != "trading":
        return [{
            "product_id": p.id, "code": p.code, "name": p.name,
            "risk_label": risk_label(p.risk_level),
            "price": p.latest_price, "change_pct": None,
            "high": None, "low": None, "open": None,
            "volume_ratio": None, "turnover_rate": None, "amount": None,
        } for _, p in rows]
    tx = tx_quotes([p.code for _, p in rows]) or {}
    spot_stock = _fetch_spot("stock") or {}
    spot_fund = _fetch_spot("fund") or {}
    out = []
    for _, p in rows:
        q = tx.get(p.code)
        if q is None:
            spot = spot_stock if p.product_type == "stock" else spot_fund
            q = spot.get(p.code)
        out.append({
            "product_id": p.id,
            "code": p.code,
            "name": p.name,
            "risk_label": risk_label(p.risk_level),
            "price": q.get("price") if q else p.latest_price,
            "change_pct": q.get("change_pct") if q else None,
            "high": q.get("high") if q else None,
            "low": q.get("low") if q else None,
            "open": q.get("open") if q else None,
            "volume_ratio": q.get("volume_ratio") if q else None,
            "turnover_rate": q.get("turnover_rate") if q else None,
            "amount": q.get("amount") if q else None,
        })
    return out


# 缓存：财报 24h / 新闻 30min（进程内）
_fund_cache = {}
_news_cache = {}


def fundamental_snapshot(code: str) -> dict:
    """季度盈利能力快照（Baostock 官方接口）：ROE / 净利润 / 营收增速。24h 缓存。"""
    now = time.time()
    hit = _fund_cache.get(code)
    if hit and now - hit[0] < 86400:
        return hit[1]
    out = {"available": False}
    try:
        import baostock as _bs
        lg = _bs.login()
        if lg and getattr(lg, "error_code", "1") == "0":
            bs = _bs
            import datetime as _dt
            q = _dt.date.today()
            y = q.year
            quarter = (q.month - 1) // 3 or 4
            if (q.month - 1) // 3 == 0:
                y, quarter = y - 1, 4
            # 季报披露滞后：当前季无数据往前回退最多 3 季
            for back in range(3):
                yy, qq = (y, quarter - back) if quarter - back > 0 else (y - 1, quarter - back + 4)
                rs = bs.query_profit_data(code=code, year=yy, quarter=qq)
                row = rs.get_row_data() if rs.next() else None
                if row:
                    out = {"available": True, "year": yy, "quarter": qq,
                           "roe": row[4] if len(row) > 4 else "",
                           "net_profit": row[3] if len(row) > 3 else "",
                           "eps": row[5] if len(row) > 5 else ""}
                    break
    except Exception as exc:
        out = {"available": False, "err": str(exc)[:60]}
    try:
        _bs.logout()
    except Exception:
        pass
    _fund_cache[code] = (now, out)
    return out


def news_snapshot(code: str, limit: int = 5) -> list:
    """个股近期新闻（东方财富 akshare）。30min 缓存，失败静默返回空。"""
    now = time.time()
    hit = _news_cache.get(code)
    if hit and now - hit[0] < 1800:
        return hit[1]
    items = []
    try:
        import akshare as ak
        df = ak.stock_news_em(symbol=code)
        for _, r in df.head(limit).iterrows():
            items.append({"title": str(r.get("新闻标题", ""))[:60],
                          "time": str(r.get("发布时间", ""))[:16],
                          "src": str(r.get("文章来源", ""))})
    except Exception:
        items = []
    _news_cache[code] = (now, items)
    return items


def volume_metrics(bars: list) -> dict:
    """量比（今日量/近5日均量）与量能趋势。"""
    out = {"volume_ratio": None, "trend": "unknown", "recent_vols": []}
    try:
        vols = [b.get("volume") or 0 for b in bars[-10:]]
        if len(vols) >= 6:
            today = vols[-1]
            # 今日量=0（日K未落/停牌）→ 量比 None 并诚实标注，不硬算
            base5 = sum(vols[-6:-1]) / 5
            if base5 > 0 and today > 0:
                out["volume_ratio"] = round(today / base5, 2)
            out["recent_vols"] = vols[-5:]
            if today == 0:
                out["trend"] = "今日无成交数据（停牌或数据未更新）"
            elif all(vols[-i] >= vols[-i - 1] for i in range(2, 5)):
                out["trend"] = "放量递增"
            elif all(vols[-i] <= vols[-i - 1] for i in range(2, 5)):
                out["trend"] = "缩量递减"
            else:
                out["trend"] = "量能波动"
    except Exception:
        pass
    return out


def start_price_refresher() -> None:
    """交易时段内每 30 分钟把全池价格刷新一遍（daemon 线程）。

    保证 live_price 的回落价（库内静态价）始终足够新鲜：
    交易时段 = 实时快照价；spot 短暂不可用 = 最近一次刷新价；
    收盘后 spot 快照的"最新价"即收盘价。三层语义全部覆盖。
    """
    import threading
    import time as _time

    def wait_for_network(max_wait=600):
        """开机无网时静默等待（探测腾讯/百度连通，5秒一次，最多10分钟）——网络通了才开始工作。"""
        import urllib.request as _u

        for _ in range(max_wait // 5):
            for probe in ("https://hq.sinajs.cn", "https://www.baidu.com"):
                try:
                    _u.urlopen(probe, timeout=3)
                    return True
                except Exception:
                    continue
            _time.sleep(5)
        return False  # 超时也继续跑（源链有自己的熔断兜底）

    def worker():
        from app.core.database import SessionLocal

        # 开机无网场景：等到网络可用再开始（避免第一轮全失败的无效熔断）
        try:
            if not wait_for_network():
                logger.warning("启动等待网络超时（10分钟），仍进入正常循环（源链熔断兜底）")
            else:
                logger.info("网络就绪，价格刷新线程开始工作")
        except Exception:
            pass

        while True:
            try:
                now = datetime.now()
                weekday = now.weekday() < 5
                minutes = now.hour * 60 + now.minute
                if weekday and 9 * 60 + 10 <= minutes <= 15 * 60 + 10:
                    db = SessionLocal()
                    try:
                        n = update_product_prices(db)  # 仅活跃标的（精选+持仓+自选+交易），1 批请求
                        logger.info("交易时段价格刷新: %s 条", n)
                    finally:
                        db.close()
                elif (weekday and minutes >= 15 * 60 + 30) or not weekday:
                    # 收盘增量：全池当日日K落库（每天只跑一次，幂等；周末补周五）
                    db = SessionLocal()
                    try:
                        n = sync_kline_increments(db)
                        if n and n > 0:
                            logger.info("收盘K线增量同步: %s 只", n)
                    finally:
                        db.close()
            except Exception as exc:
                logger.warning("价格刷新线程异常: %s", exc)
            _time.sleep(1800)  # 30 分钟

    threading.Thread(target=worker, daemon=True).start()


# ==================== 腾讯财经备用源（摆脱东财单点依赖） ====================

def _tx_prefix(code: str) -> str:
    if code.startswith(("5", "6", "9")):
        return "sh"
    if code.startswith(("8", "4")):
        return "bj"
    return "sz"


def tx_quotes(codes: list[str]) -> dict[str, dict]:
    """腾讯批量实时报价（qt.gtimg.cn，一次最多约 60 只）。"""
    import requests

    out: dict[str, dict] = {}
    codes = [c for c in codes if c]
    for i in range(0, len(codes), 60):
        batch = codes[i:i + 60]
        q = ",".join(_tx_prefix(c) + c for c in batch)
        RATE.wait()
        try:
            resp = requests.get(f"http://qt.gtimg.cn/q={q}", timeout=10)
            text = resp.content.decode("gbk", errors="replace")
            for line in text.strip().split(";"):
                line = line.strip()
                if '="' not in line or line.startswith("v_s_"):
                    continue
                var, payload = line.split('="', 1)
                f = payload.rstrip('"').split("~")
                if len(f) < 35:
                    continue
                code = var.replace("v_", "")[2:]
                price, prev = _f(f[3]), _f(f[4])
                out[code] = {
                    "name": f[1],
                    "price": price,
                    "prev_close": prev,
                    "open": _f(f[5]),
                    "change_pct": _f(f[32]),
                    "high": _f(f[33]) if len(f) > 33 else None,
                    "low": _f(f[34]) if len(f) > 34 else None,
                    "amount": (_f(f[37]) or 0) * 1e4 if len(f) > 37 else None,
                    "turnover_rate": _f(f[38]) if len(f) > 38 else None,
                    "volume_ratio": _f(f[49]) if len(f) > 49 else None,
                }
        except Exception as exc:
            logger.warning("腾讯批量报价失败: %s", exc)
    return out


def tx_quote_one(code: str) -> dict | None:
    return tx_quotes([code]).get(code)


def tx_kline_bars(code: str, ktype: str = "day", count: int = 700, adjust: str = "qfq") -> list[dict] | None:
    """腾讯 K线（web.ifzq.gtimg.cn，day/week/month，前复权）。"""
    import requests

    sym = _tx_prefix(code) + code
    if not BREAKER.can_use("tencent_kline"):
        return None
    try:
        import time as _time

        RATE.wait()
        d = {}
        for attempt in range(2):  # 腾讯偶发空响应，重试一次
            r = requests.get(
                f"https://web.ifzq.gtimg.cn/appstock/app/fqkline/get?param={sym},{ktype},,,{count},{adjust}",
                timeout=15,
            )
            try:
                d = r.json().get("data", {}).get(sym, {})
                if isinstance(d, dict) and (d.get(f"qfq{ktype}") or d.get(ktype)):
                    break
            except Exception:
                d = {}
            _time.sleep(0.6)
        arr = (d.get(f"qfq{ktype}") if adjust == "qfq" else d.get(ktype)) or d.get(ktype) or []
        bars = [{"date": row[0], "open": float(row[1]), "close": float(row[2]),
                 "high": float(row[3]), "low": float(row[4]), "volume": float(row[5])}
                for row in arr if len(row) >= 6]
        if len(bars) >= 10:
            BREAKER.record_ok("tencent_kline")
        return bars if len(bars) >= 10 else None
    except Exception as exc:
        BREAKER.record_fail("tencent_kline")
        logger.warning("腾讯K线拉取失败 %s: %s", code, exc)
        logger.warning("腾讯K线拉取失败 %s: %s", code, exc)
        return None


def tx_index_minutes(symbol: str) -> list[dict] | None:
    """腾讯指数/板块当日分时（minute/queryPro）。symbol 如 sh000001。"""
    import requests

    try:
        RATE.wait()  # 全局限速
        r = requests.get(f"https://web.ifzq.gtimg.cn/appstock/app/minute/queryPro?code={symbol}", timeout=15)
        node = r.json().get("data", {}).get(symbol, {})
        if not isinstance(node, dict):
            return None
        rows = node.get("minute", {}).get("data") or []
        points = [{"t": f"{row[0][:2]}:{row[0][2:]}",
                   "close": float(row[1]) if len(row) > 1 else None}
                  for row in rows if row]
        points = [p for p in points if p["close"] is not None]
        return points if len(points) >= 10 else None
    except Exception as exc:
        logger.warning("腾讯分时拉取失败 %s: %s", symbol, exc)
        return None


def sina_minutes(code: str, n: int = 240) -> list[dict] | None:
    """新浪 1 分钟线（收盘后仍可取当日全天），取最近 n 根转分钟 bars。"""
    import akshare as ak

    if not BREAKER.can_use("sina_minute"):
        return None
    try:
        RATE.wait()
        df = ak.stock_zh_a_minute(period="1", symbol=_tx_prefix(code) + code, adjust="")
        rows = {}
        for _, r in df.iterrows():
            t = str(r["day"])[-8:-3]  # "HH:MM:SS" -> "HH:MM"
            rows[t] = {"date": t, "open": float(r["open"]), "close": float(r["close"]),
                       "high": float(r["high"]), "low": float(r["low"]),
                       "volume": float(r["volume"] or 0)}  # 同一分钟保留最后一行（去重）
        ordered = [rows[k] for k in sorted(rows)][-n:]
        if len(ordered) >= 10:
            BREAKER.record_ok("sina_minute")
        return ordered if len(ordered) >= 10 else None
    except Exception as exc:
        BREAKER.record_fail("sina_minute")
        logger.warning("新浪分钟拉取失败 %s: %s", code, exc)
        return None


_bs_session = {"logged": False}


def _bs_login():
    """Baostock 全局会话（惰性登录，失败自动重登）。"""
    import baostock as bs

    if not _bs_session["logged"]:
        lg = bs.login()
        _bs_session["logged"] = lg.error_code == "0"
    return _bs_session["logged"]


def bs_daily_kline(code: str, days: int = 1100) -> list[dict] | None:
    """Baostock 日K（前复权，官方协议接口——合法调用，不存在封禁）。"""
    if not BREAKER.can_use("baostock"):
        return None
    import baostock as bs

    import datetime as _dt

    try:
        if not _bs_login():
            return None
        start = (_dt.datetime.now() - _dt.timedelta(days=days)).strftime("%Y-%m-%d")
        end = _dt.datetime.now().strftime("%Y-%m-%d")
        if "." in code:
            sym = code  # 已是 sh.600519
        elif not code.isdigit() and len(code) >= 8:
            sym = code[:2] + "." + code[2:]  # sh000001 → sh.000001
        else:
            sym = _tx_prefix(code) + "." + code  # 600519 → sh.600519
        rs = bs.query_history_k_data_plus(sym, "date,open,high,low,close,volume",
                                          start_date=start, end_date=end, adjustflag="2")
        rows = []
        while rs.error_code == "0" and rs.next():
            d = rs.get_row_data()
            if len(d) >= 6 and d[0]:
                try:
                    rows.append({"date": d[0], "open": float(d[1]), "high": float(d[2]),
                                 "low": float(d[3]), "close": float(d[4]),
                                 "volume": float(d[5] or 0)})
                except (ValueError, TypeError):
                    continue
        if len(rows) >= 10:
            BREAKER.record_ok("baostock")
            return rows
        BREAKER.record_fail("baostock")
        return None
    except Exception as exc:
        _bs_session["logged"] = False  # 会话失效，下次重登
        BREAKER.record_fail("baostock")
        logger.warning("Baostock日K拉取失败 %s: %s", code, exc)
        return None


def sina_daily_kline(code: str, days: int = 1100) -> list[dict] | None:
    """新浪日K（前复权，约3年，收盘后可用；腾讯WAF风控时的备用源）。"""
    import akshare as ak
    import datetime as _dt

    start = (_dt.datetime.now() - _dt.timedelta(days=days)).strftime("%Y%m%d")
    end = _dt.datetime.now().strftime("%Y%m%d")
    if not BREAKER.can_use("sina_daily"):
        return None
    try:
        RATE.wait()
        df = ak.stock_zh_a_daily(symbol=_tx_prefix(code) + code, start_date=start,
                                 end_date=end, adjust="qfq")
        bars = [{"date": str(r["date"])[:10], "open": float(r["open"]), "close": float(r["close"]),
                 "high": float(r["high"]), "low": float(r["low"]), "volume": float(r["volume"])}
                for _, r in df.iterrows()]
        if len(bars) >= 10:
            BREAKER.record_ok("sina_daily")
        return bars if len(bars) >= 10 else None
    except Exception as exc:
        BREAKER.record_fail("sina_daily")
        logger.warning("新浪日K拉取失败 %s: %s", code, exc)
        return None


def tx_stock_minutes(code: str) -> list[dict] | None:
    """腾讯个股当日分时（minute/queryPro）→ 分钟K线 bars。"""
    import requests

    sym = _tx_prefix(code) + code
    RATE.wait()
    try:
        r = requests.get(f"https://web.ifzq.gtimg.cn/appstock/app/minute/queryPro?code={sym}", timeout=15)
        node = r.json().get("data", {}).get(sym, {})
        if not isinstance(node, dict):
            return None
        rows = node.get("minute", {}).get("data") or []
        bars = []
        for row in rows:
            if not row or len(row) < 2:
                continue
            hhmm = str(row[0])
            t = f"{hhmm[:2]}:{hhmm[2:]}" if len(hhmm) >= 4 else hhmm
            p = float(row[1])
            v = float(row[2]) if len(row) > 2 else 0.0
            bars.append({"date": t, "open": p, "close": p, "high": p, "low": p, "volume": v})
        return bars if len(bars) >= 10 else None
    except Exception as exc:
        logger.warning("腾讯个股分时拉取失败 %s: %s", code, exc)
        return None


def tx_indices_realtime() -> list[dict]:
    """腾讯指数实时（s_ 简版）：上证/深证/创业板/科创50/沪深300/中证500。"""
    import requests

    pairs = [("上证指数", "s_sh000001"), ("深证成指", "s_sz399001"), ("创业板指", "s_sz399006"),
             ("科创50", "s_sh000688"), ("沪深300", "s_sh000300"), ("中证500", "s_sh000905")]
    out = []
    try:
        q = ",".join(s for _, s in pairs)
        RATE.wait()  # 全局限速
        resp = requests.get(f"http://qt.gtimg.cn/q={q}", timeout=10)
        text = resp.content.decode("gbk", errors="replace")
        by_sym = {}
        for line in text.strip().split(";"):
            line = line.strip()
            if '="' not in line:
                continue
            var, payload = line.split('="', 1)
            by_sym[var.replace("v_", "")] = payload.rstrip('"').split("~")
        for name, sym in pairs:
            f = by_sym.get(sym)
            if f and len(f) > 5:
                out.append({"name": name, "price": _f(f[3]), "change_pct": _f(f[5]),
                            "sym": sym[2:]})  # sh000001 形式，供指数K线拉取
    except Exception as exc:
        logger.warning("腾讯指数拉取失败: %s", exc)
    return out


SINA_SECTOR_INDICATOR = {"industry": "新浪行业", "concept": "概念"}


def sina_sectors(kind: str = "industry") -> dict:
    """新浪板块实时（东财板块风控时的备用源）：kind = industry / concept。"""
    now = datetime.now()
    cache_key = f"sina_{kind}"
    hit = _sector_cache.get(cache_key)
    if hit and (now - hit[0]).total_seconds() < _cache_ttl(SECTOR_TTL):
        return {"available": True, "all": hit[1], "source": "sina"}
    breaker_key = f"sina_sector_{kind}"
    if not BREAKER.can_use(breaker_key):
        return {"available": False, "all": [], "message": "板块数据源熔断中"}
    try:
        import akshare as ak

        RATE.wait()  # 全局限速
        df = ak.stock_sector_spot(indicator=SINA_SECTOR_INDICATOR[kind])
        rows = []
        for _, r in df.iterrows():
            raw = str(r.get("涨跌幅", "")).replace("%", "").strip()
            pct = _f(raw)
            name = str(r.get("板块", "")).strip()
            if name and pct is not None:
                rows.append({"name": name, "change_pct": pct})
        rows.sort(key=lambda x: x["change_pct"], reverse=True)
        if len(rows) < 5:
            raise ValueError("新浪板块数据过少")
        BREAKER.record_ok(breaker_key)
        _sector_cache[cache_key] = (now, rows)
        return {"available": True, "all": rows, "source": "sina"}
    except Exception as exc:
        BREAKER.record_fail(breaker_key)
        logger.warning("新浪板块(%s)拉取失败: %s", kind, exc)
        return {"available": False, "all": [], "message": "板块数据源暂不可用"}


SINA_SECTOR_INDICATOR = {"industry": "新浪行业", "concept": "概念"}


def sina_sectors(kind: str = "industry") -> dict:
    """新浪板块实时（东财板块风控时的备用源）：kind = industry / concept。"""
    now = datetime.now()
    cache_key = f"sina_{kind}"
    hit = _sector_cache.get(cache_key)
    if hit and (now - hit[0]).total_seconds() < _cache_ttl(SECTOR_TTL):
        return {"available": True, "all": hit[1], "source": "sina"}
    breaker_key = f"sina_sector_{kind}"
    if not BREAKER.can_use(breaker_key):
        return {"available": False, "all": [], "message": "板块数据源熔断中"}
    try:
        import akshare as ak

        RATE.wait()  # 全局限速
        df = ak.stock_sector_spot(indicator=SINA_SECTOR_INDICATOR[kind])
        rows = []
        for _, r in df.iterrows():
            raw = str(r.get("涨跌幅", "")).replace("%", "").strip()
            pct = _f(raw)
            name = str(r.get("板块", "")).strip()
            if name and pct is not None:
                rows.append({"name": name, "change_pct": pct})
        rows.sort(key=lambda x: x["change_pct"], reverse=True)
        if len(rows) < 5:
            raise ValueError("新浪板块数据过少")
        BREAKER.record_ok(breaker_key)
        _sector_cache[cache_key] = (now, rows)
        return {"available": True, "all": rows, "source": "sina"}
    except Exception as exc:
        BREAKER.record_fail(breaker_key)
        logger.warning("新浪板块(%s)拉取失败: %s", kind, exc)
        return {"available": False, "all": [], "message": "板块数据源暂不可用"}


# ==================== 热门股实时榜（腾讯源，东财风控期替代个股榜） ====================

HOT_CODES = [
    "600519", "000858", "300750", "002594", "600036", "601318", "688981", "600111",
    "600900", "000333", "000651", "601012", "300059", "600030", "600031", "600276",
    "603259", "002714", "603288", "600887", "601398", "601939", "601857", "600028",
    "000002", "600048", "000725", "002415", "002241", "603501", "300782", "601899",
    "603993", "002460", "002466", "300124", "002008", "601138", "002049", "688012",
    "688126", "601766", "601668", "601888", "600585", "601633", "600104", "000625",
    "601127", "002747",
]

_hot_cache: dict[str, tuple[datetime, list[dict]]] = {}


def hot_stocks_realtime() -> dict:
    """热门股实时行情（腾讯批量，50 只成交活跃股）。缓存 60 秒；收盘零外呼走库内。"""
    now = datetime.now()
    _phase = _market_now()
    _as_of = (now.strftime("%Y-%m-%d %H:%M") if _phase["phase"] == "trading"
              else _phase["last_trading_day"] + " 15:00（收盘）")
    hit = _hot_cache.get("hot")
    if hit and (now - hit[0]).total_seconds() < _cache_ttl(SPOT_TTL):
        return {"available": True, "source": "tencent", "as_of": _as_of, "rows": hit[1]}
    # 收盘后零外呼：库内价 + 日K最后两根回填涨跌幅/OHLC（数据完整展示）
    if _market_now()["phase"] != "trading":
        try:
            from sqlalchemy import text as _t
            from app.models import Product
            db = SessionLocal()
            try:
                # 每只热门股最后两根日K：算涨跌幅 + 回填 OHLC
                last2 = {}
                for code in HOT_CODES:
                    rr = db.execute(_t(
                        "SELECT date, open, high, low, close, volume FROM kline_daily "
                        "WHERE code=:c ORDER BY date DESC LIMIT 2"), {"c": code}).fetchall()
                    if len(rr) >= 2:
                        last2[code] = rr
                ps = (db.query(Product)
                      .filter(Product.code.in_(HOT_CODES))
                      .all())
                pmap = {p.code: p for p in ps}
                rows = []
                for code in HOT_CODES:
                    p = pmap.get(code)
                    if not p:
                        continue
                    rr = last2.get(code)
                    if rr and len(rr) >= 2:
                        # kline_daily 列序: (date, open, high, low, close, volume)
                        prev_close = float(rr[1][4])
                        close = float(rr[0][4])
                        vol = float(rr[0][5]) if rr[0][5] is not None else 0.0
                        chg = round((close - prev_close) / prev_close * 100, 2) if prev_close else None
                        rows.append({"code": code, "name": p.name, "price": close,
                                     "change_pct": chg, "high": float(rr[0][2]), "low": float(rr[0][3]),
                                     "open": float(rr[0][1]), "turnover_rate": None,
                                     "amount": round(vol * 100 * close, 0) if vol else None})  # volume单位=手, ×100股=成交额
                    elif p.latest_price:
                        rows.append({"code": code, "name": p.name, "price": p.latest_price,
                                     "change_pct": None, "high": None, "low": None,
                                     "turnover_rate": None, "amount": None})
                return {"available": bool(rows), "source": "snapshot", "as_of": _as_of, "rows": rows}
            finally:
                db.close()
        except Exception:
            pass
    q = tx_quotes(HOT_CODES)
    rows = []
    for code in HOT_CODES:
        v = q.get(code)
        if v and v.get("price"):
            rows.append({
                "code": code, "name": v["name"], "price": v["price"],
                "change_pct": v.get("change_pct") or 0,
                "high": v.get("high"), "low": v.get("low"),
                "amount": v.get("amount"),
                "turnover_rate": v.get("turnover_rate"),
                "volume_ratio": v.get("volume_ratio"),
            })
    rows.sort(key=lambda x: x["change_pct"], reverse=True)
    if not rows:
        return {"available": False, "source": "tencent", "rows": [], "message": "热门股行情暂不可用"}
    _hot_cache["hot"] = (now, rows)
    return {"available": True, "source": "tencent", "as_of": _as_of, "rows": rows}


# ==================== 全池落库 & 收盘增量 ====================

_kline_sync_state = {"running": False, "done": 0, "total": 0, "failed": [], "started_at": None,
                     "finished_at": None, "stop": False}


def stop_kline_sync() -> None:
    """请求中止全池落库（worker 在每只标的间检查，最多几秒内停下）。"""
    _kline_sync_state["stop"] = True


def sync_kline_history(db) -> None:
    """全池日K落库（后台线程跑：限速+断点续传，每只先查库、缺才拉源）。"""
    global _kline_sync_state
    if _kline_sync_state["running"]:
        return
    _kline_sync_state = {"running": True, "done": 0, "total": 0, "failed": [],
                         "started_at": datetime.now().isoformat(), "finished_at": None, "stop": False}

    def worker():
        from app.models import Product

        db2 = SessionLocal()
        try:
            products = db2.query(Product.code, Product.product_type).all()
            _kline_sync_state["total"] = len(products)
            for code, ptype in products:
                if _kline_sync_state["stop"]:
                    break
                if code.startswith(("92", "43", "83", "87")):
                    _kline_sync_state["done"] += 1  # 北交所标的：数据源生态不支持，跳过不计失败
                    continue
                try:
                    # 已有今日收盘数据 → 跳过（断点续传）
                    existing = _kline_db_read(code)
                    last = existing[-1]["date"] if existing else ""
                    if last >= datetime.now().date().isoformat():
                        _kline_sync_state["done"] += 1
                        continue
                    k = get_kline(code, ptype, "daily")
                    if k["bars"] and "sim" not in k["data_source"]:
                        _kline_sync_state["done"] += 1
                    else:
                        _kline_sync_state["failed"].append(code)
                except Exception:
                    _kline_sync_state["failed"].append(code)

            _kline_sync_state["finished_at"] = datetime.now().isoformat()
            _kline_sync_state["running"] = False
            logger.info("全池K线落库完成: %s/%s，失败 %s", _kline_sync_state["done"],
                        _kline_sync_state["total"], len(_kline_sync_state["failed"]))
        finally:
            db2.close()

    threading.Thread(target=worker, daemon=True).start()


def sync_kline_progress() -> dict:
    return dict(_kline_sync_state)


_kline_daily_synced: dict[str, str] = {}  # {date: iso} 收盘增量同步状态


def sync_kline_increments(db) -> int:
    """收盘增量（轻量）：活跃标的走 get_kline 完整OHLC；其余全池用腾讯批量价落当日单根。
    每天只跑一次，幂等。总请求 ≈ 活跃1批 + 全池(5590/60≈94批)。"""
    import os

    if os.environ.get("PYTEST_CURRENT_TEST"):
        return -1  # 测试环境跳过
    from app.models import Product

    today = datetime.now().date().isoformat()
    if _kline_daily_synced.get(today):
        return -1  # 今天已同步

    products = db.query(Product.code, Product.product_type).all()
    all_codes = [c for c, _ in products]
    active = set(active_watch_codes(db))

    n = 0
    # a) 活跃标的：完整 OHLC（每只一次源链）
    for code in active:
        ptype = next((pt for c, pt in products if c == code), "stock")
        try:
            k = get_kline(code, ptype, "daily")
            if k["bars"] and "sim" not in k["data_source"]:
                n += 1
        except Exception:
            continue

    # b) 其余全池：腾讯批量价 → 当日单根落库（close=实时收盘价）
    rest = [c for c in all_codes if c not in active]
    quotes = tx_quotes(rest)
    rows = []
    for code, v in quotes.items():
        if not v.get("price"):
            continue
        d = today
        rows.append({"c": code, "d": d, "p": v["price"]})
    if rows:
        try:
            from sqlalchemy import text as _text

            from app.core.database import engine

            with engine.begin() as conn:
                conn.execute(_text(
                    "INSERT INTO kline_daily (code, date, open, high, low, close, volume) "
                    "VALUES (:c, :d, :p, :p, :p, :p, 0) "
                    "ON DUPLICATE KEY UPDATE close=:p"), rows)
                n += len(rows)
        except Exception as exc:
            logger.warning("全池增量落库失败: %s", exc)

    _kline_daily_synced[today] = f"{datetime.now().isoformat()} 同步{n}/{len(all_codes)}"
    logger.info("收盘增量同步: %s/%s", n, len(all_codes))
    return n
