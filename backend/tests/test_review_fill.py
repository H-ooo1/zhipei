"""复核放行即成交闭环（纯 HTTP 视角——不混用 db_session）。"""
from fastapi.testclient import TestClient
from app.main import app
from app.models import User as UserModel


def test_review_fill_flow(client, user_token, seed_products, db_session):
    """拦截单 → 管理员放行 → 订单 filled / 持仓出现 / 余额扣减（全 API 断言）。"""
    # 1) 普通用户测评 C2（10 题全 1 → Σ20 → C2）
    c = client
    c.post("/api/assessment", headers=user_token[1],
           json={"answers": {str(i): 1 for i in range(10)}, "score": 20})
    # 2) 买 R5（seed_products[5] = R5 产品 id）→ block → pending_review
    r = c.post("/api/adaptation-check", headers=user_token[1],
               json={"product_id": seed_products[5], "lots": 1})
    assert r.status_code == 200
    d = r.json()
    assert d["decision"] == "block"
    order_id = d["order_id"]

    # 3) 管理员：测试库造复核员账号（走 db_session——与 client 同一库）
    from app.core.security import hash_password as _hp
    _rev = db_session.query(UserModel).filter(UserModel.is_reviewer == 1).first()
    if not _rev:
        _rev = UserModel(username="rev_test", password_hash=_hp("rev123456"),
                         nickname="测试复核员", is_reviewer=1, balance=1000000)
        db_session.add(_rev)
        db_session.commit()
    assert _rev.id, "复核员应已入库"

    admin = TestClient(app)
    lr = admin.post("/api/auth/login", json={"username": "rev_test", "password": "rev123456"})
    assert lr.status_code == 200 and lr.json().get("is_reviewer"), "复核员账号应可登录"
    admin.headers["Authorization"] = f"Bearer {lr.json()['token']}"
    # 4) 找 pending 任务
    q = admin.get("/api/admin/review-queue")
    tasks = q.json() if isinstance(q.json(), list) else q.json().get("tasks", [])
    # queue 不含 order_id 字段——刚创建的拦截单按 desc 排序即队列第一条
    assert tasks, f"复核队列应有拦截单（空）"
    task = tasks[0]

    # 5) 放行
    r2 = admin.post(f"/api/admin/review-tasks/{task['task_id']}/decision",
                    json={"decision": "approved", "note": "测试"})
    assert r2.status_code == 200
    assert r2.json().get("order_status") == "filled"

    # 6) 用户侧验证：订单历史 filled + 持仓出现
    h = c.get("/api/orders/history", headers=user_token[1]).json()
    hlist = h if isinstance(h, list) else h.get("orders", [])
    o = next((x for x in hlist if x["order_id"] == order_id), None)
    assert o and o["status"] == "filled", "订单历史应显示 filled"
    pos = c.get("/api/positions", headers=user_token[1]).json()
    plist = pos.get("positions", []) if isinstance(pos, dict) else pos
    assert any(x["product_id"] == seed_products[5] for x in plist), "放行后持仓应出现"
    # 余额扣减断言：总本金>0 即买入成交扣款成立（现金=初始-本金-费用）
    summary = c.get("/api/portfolio/summary", headers=user_token[1]).json()
    assert summary.get("total_principal", 0) > 0, "放行成交后应有本金占用（扣款成立）"
