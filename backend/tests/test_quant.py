"""量化模块测试（TC-36 ~ TC-37），不触网。"""

import math

from tests.test_api import _register


def test_tc36_compute_indicators_shape(client, user_token):
    """TC-36 单元：指标计算逻辑（单调上涨序列 → 正收益、低回撤、夏普为正）。"""
    from app.services.quant import compute_indicators

    closes = [100 * (1.002 ** i) * (1 + (i % 3 - 1) * 0.001) for i in range(244)]  # 上涨+微波动
    ind = compute_indicators(closes)
    assert ind["annual_return"] > 0
    assert ind["max_drawdown"] < 0.01, "单调上涨序列回撤应接近0"
    assert ind["sharpe"] > 0
    assert 0 < ind["annual_vol"] < 0.5

    # 下跌序列 → 负收益
    closes_down = [100 * (0.998 ** i) * (1 + (i % 2) * 0.001) for i in range(244)]
    ind_down = compute_indicators(closes_down)
    assert ind_down["annual_return"] < 0
    assert not any(math.isnan(v) for v in ind_down.values() if isinstance(v, float))


def test_tc37_quant_overview_fallback(client, user_token, seed_products, monkeypatch, db_session):
    """TC-37 降级：行情源不可用时接口仍返回完整画像，并如实标注模拟数据。"""
    from app.services import quant as quant_service

    monkeypatch.setattr(quant_service, "_fetch_akshare", lambda code, t: None)
    monkeypatch.setattr(quant_service, "_cache", {})

    _, headers = user_token
    resp = client.get("/api/quant/overview", headers=headers)
    assert resp.status_code == 200
    items = resp.json()
    assert len(items) >= 3
    first = items[0]
    assert first["data_source"].startswith("offline_sim")
    assert {"annual_return", "annual_vol", "max_drawdown", "sharpe"} <= set(first)
