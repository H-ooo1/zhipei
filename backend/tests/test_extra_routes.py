"""AI 路由/自选/预警/管理端 异常路径测试（审计补充）。"""
import pytest
from fastapi.testclient import TestClient


@pytest.fixture
def client():
    from app.main import app
    return TestClient(app)


@pytest.fixture
def user_a(client):
    """注册并登录用户A。"""
    import time
    name = f"t_{int(time.time()*1000)%100000}"
    client.post("/api/auth/register", json={"username": name, "password": "test123456"})
    r = client.post("/api/auth/login", json={"username": name, "password": "test123456"})
    client.headers["Authorization"] = f"Bearer {r.json()['token']}"
    return client


def test_watchlist_duplicate_add(user_a):
    """重复加入自选 → 409/400 拦截或幂等成功（不允许 500）。"""
    r1 = user_a.post("/api/watchlist/1")
    assert r1.status_code in (200, 201, 409, 400)
    r2 = user_a.post("/api/watchlist/1")
    assert r2.status_code in (200, 201, 409, 400)  # 任何一次都不应 500


def test_alert_target_price_validation(user_a):
    """预警目标价：负数/零 → 422 拦截。"""
    assert user_a.post("/api/alerts", json={"product_id": 1, "direction": "above", "target_price": -5}).status_code == 422
    assert user_a.post("/api/alerts", json={"product_id": 1, "direction": "above", "target_price": 0}).status_code == 422


def test_alert_direction_validation(user_a):
    """预警方向：非法枚举 → 422。"""
    assert user_a.post("/api/alerts", json={"product_id": 1, "direction": "sideways", "target_price": 10}).status_code == 422


def test_nonexistent_product_404(user_a):
    """不存在的标的（id=99999999）→ 404 而非 500。"""
    r = user_a.post("/api/watchlist/99999999")
    assert r.status_code in (404, 400)


def test_ai_routes_require_auth(client):
    """AI 接口未登录 → 401（越权拦截）。"""
    for path, method in (("/api/ai/kline-reading/1", "get"), ("/api/ai/monthly-report", "get"),
                         ("/api/ai/watchlist-analysis", "post"), ("/api/ai/daily-report", "get")):
        r = getattr(client, method)(path)
        assert r.status_code == 401, f"{path} 未登录应 401，实际 {r.status_code}"


def test_admin_route_requires_reviewer(user_a):
    """普通用户访问管理端接口 → 403/401 拦截。"""
    r = user_a.get("/api/admin/class-overview")
    assert r.status_code in (403, 401)


def test_health_open():
    """健康检查开放访问。"""
    import httpx
    r = httpx.get("http://127.0.0.1:8000/api/health", trust_env=False, timeout=8)
    assert r.status_code == 200
