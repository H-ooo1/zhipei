"""量化指标服务：AKShare 真实行情 → 风险画像指标。

- 拉取日收盘价，计算年化收益、年化波动、最大回撤、夏普比率
- 内存缓存 1 小时，避免高频请求行情源
- AKShare 拉取失败（断网/接口变动/限流）自动降级为模拟随机游走，
  并在返回中如实标注 data_source（降级原则：网络故障不阻塞业务）
"""

import math
from datetime import datetime, timedelta

TRADING_DAYS = 244  # A股年交易日
RISK_FREE = 0.02  # 无风险利率（夏普计算用）
CACHE_TTL_SECONDS = 3600
HISTORY_DAYS = 365  # 拉一年日线

_cache: dict[str, tuple[datetime, list[float]]] = {}


def _fetch_akshare(code: str, product_type: str) -> list[float] | None:
    """拉真实日线收盘价；任何异常返回 None（由调用方降级）。"""
    try:
        import akshare as ak

        end = datetime.now().strftime("%Y%m%d")
        start = (datetime.now() - timedelta(days=HISTORY_DAYS)).strftime("%Y%m%d")
        if product_type == "stock":
            df = ak.stock_zh_a_hist(symbol=code, period="daily",
                                    start_date=start, end_date=end, adjust="qfq")
        else:  # ETF / 基金
            df = ak.fund_etf_hist_em(symbol=code, period="daily",
                                     start_date=start, end_date=end, adjust="qfq")
        closes = df["收盘"].astype(float).tolist()
        return closes if len(closes) >= 60 else None  # 数据太少不算指标
    except Exception:
        return None


def _synthetic_walk(code: str, days: int = 244) -> list[float]:
    """降级用：以产品代码为种子的确定性随机游走（同一代码每次结果一致）。"""
    import random

    rng = random.Random(f"zhipei-{code}")
    price, closes = 100.0, []
    for _ in range(days):
        price *= math.exp(rng.gauss(0.0002, 0.015))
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
        closes = _synthetic_walk(code)
        source = "offline_sim（行情源不可用，降级为模拟行情）"
    _cache[code] = (now, closes)
    return closes, source


def compute_indicators(closes: list[float]) -> dict:
    """由日收盘价序列计算核心量化指标。"""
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
    }


def product_risk_profile(code: str, product_type: str) -> dict:
    closes, source = _get_closes(code, product_type)
    indicators = compute_indicators(closes)
    # 走势迷你图数据：均匀降采样到 ≤60 个点，供前端画折线
    step = max(1, len(closes) // 60)
    spark = [round(c, 2) for c in closes[::step]][-60:]
    return {"data_source": source, "spark": spark, **indicators}
