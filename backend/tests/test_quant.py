"""风险画像按需加载 + 自选列表测试（TC-36 ~ TC-40），不触网。"""

import pytest

from tests.test_api import _register


def test_tc36_compute_indicators_shape(client, user_token):
    """TC-36 单元：指标计算逻辑（上涨序列→正收益、低回撤、夏普为正）。"""
    from app.services.quant import compute_indicators

    closes = [100 * (1.002 ** i) * (1 + (i % 3 - 1) * 0.001) for i in range(244)]
    ind = compute_indicators(closes)
    assert ind["annual_return"] > 0
    assert ind["max_drawdown"] < 0.01, "单调上涨序列回撤应接近0"
    assert ind["sharpe"] > 0
    assert 0 < ind["annual_vol"] < 0.5

    closes_down = [100 * (0.998 ** i) * (1 + (i % 2) * 0.001) for i in range(244)]
    ind_down = compute_indicators(closes_down)
    assert ind_down["annual_return"] < 0
    assert not any(isinstance(v, float) and v != v for v in ind_down.values())


def test_tc37_profile_fallback(client, user_token, seed_products, monkeypatch):
    """TC-37 降级：行情源不可用时单品画像仍返回，如实标注模拟数据。"""
    from app.services import quant as quant_service

    monkeypatch.setattr(quant_service, "_fetch_akshare", lambda code, t: None)
    monkeypatch.setattr(quant_service, "_cache", {})

    _, headers = user_token
    resp = client.get(f"/api/quant/profile/{seed_products[3]}", headers=headers)
    assert resp.status_code == 200
    data = resp.json()
    assert data["data_source"].startswith("offline_sim")
    assert {"annual_return", "annual_vol", "max_drawdown", "sharpe"} <= set(data)
    assert len(data["spark"]) <= 60


def test_tc38_watchlist_add_list_remove(client, user_token, seed_products):
    """TC-38 自选闭环：加入 → 列表可见 → 移出 → 列表为空；重复加入幂等。"""
    _, headers = user_token
    pid = seed_products[3]

    assert client.post(f"/api/watchlist/{pid}", headers=headers).status_code == 200
    assert client.post(f"/api/watchlist/{pid}", headers=headers).json()["added"] is False

    items = client.get("/api/watchlist", headers=headers).json()
    assert [i["product_id"] for i in items] == [pid]

    assert client.delete(f"/api/watchlist/{pid}", headers=headers).status_code == 200
    assert client.get("/api/watchlist", headers=headers).json() == []


def test_tc39_watchlist_isolated_and_validated(client, user_token, seed_products):
    """TC-39 异常：自选按用户隔离；不存在的产品 404。"""
    _, h1 = user_token
    _, h2, _ = _register(client)
    pid = seed_products[1]

    client.post(f"/api/watchlist/{pid}", headers=h1)
    assert client.get("/api/watchlist", headers=h2).json() == [], "用户间自选隔离"

    assert client.post("/api/watchlist/999999", headers=h1).status_code == 404


def test_tc40_batch_profiles(client, user_token, seed_products, monkeypatch):
    """TC-40 批量：自选池画像一次拉取（降级路径）。"""
    from app.services import quant as quant_service

    monkeypatch.setattr(quant_service, "_fetch_akshare", lambda code, t: None)
    monkeypatch.setattr(quant_service, "_cache", {})

    _, headers = user_token
    ids = [seed_products[1], seed_products[3], seed_products[5]]
    resp = client.post("/api/quant/profiles", headers=headers, json={"ids": ids})
    assert resp.status_code == 200
    data = resp.json()
    assert len(data) == 3
    for item in data:
        assert item["data_source"].startswith("offline_sim")
