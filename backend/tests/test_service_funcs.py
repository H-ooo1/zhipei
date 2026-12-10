"""服务层纯函数单测（审计补充：降级/定档/缺答）。"""
import pytest
from app.services.quant import compute_indicators
from app.services.stock_pool import _risk_level_of


def test_compute_indicators_short_series():
    """序列 <2 根 → 全零 + usable=False（除零防护）。"""
    r1 = compute_indicators([10.0])
    assert r1.get("usable") is False
    assert r1["annual_return"] == 0.0
    r0 = compute_indicators([])
    assert r0.get("usable") is False


def test_compute_indicators_normal():
    """正常序列 → 指标可用且有限。"""
    r = compute_indicators([10.0, 11.0, 12.0, 11.5, 12.5])
    assert r.get("usable") is True
    assert r["annual_vol"] > 0 and 0 < r["max_drawdown"] < 1
    assert 0 < r["annual_vol"] < 5


def test_stock_pool_risk_levels():
    """板块定档规则：主板 R4，创业板/科创板/北交/ST R5。"""
    assert _risk_level_of("600000", "浦发银行") == 4      # 沪主板
    assert _risk_level_of("000001", "平安银行") == 4      # 深主板
    assert _risk_level_of("300750", "宁德时代") == 5      # 创业板
    assert _risk_level_of("688981", "中芯国际") == 5      # 科创板
    assert _risk_level_of("600537", "*ST亿晶") == 5       # ST


def test_risk_model_missing_answers():
    """缺答案 → 取中间值（模型可用时预测不崩，不可用时 None）。"""
    from app.services.risk_model import predict_level
    r = predict_level({}, trade_count=0, over_risk_count=0)
    assert r is None or 1 <= r <= 5
