"""复核放行即成交闭环 + 余额不足拒单（纯 HTTP 视角，断言落到数据库真相）。"""
import uuid

from fastapi.testclient import TestClient

from app.main import app
from app.models import (
    AuditLog as AuditLogModel,
    Position as PositionModel,
    Trade as TradeModel,
    User as UserModel,
)


def _new_user(client):
    """注册一个独立普通用户，返回 (username, headers)。"""
    username = f"u{uuid.uuid4().hex[:8]}"
    r = client.post("/api/auth/register", json={"username": username, "password": "test123456"})
    assert r.status_code == 200, f"注册应成功: {r.text[:200]}"
    return username, {"Authorization": f"Bearer {r.json()['token']}"}


def _ensure_reviewer(db_session):
    """测试库造/取一个复核员账号（幂等）。"""
    from app.core.security import hash_password as _hp

    rev = db_session.query(UserModel).filter(UserModel.is_reviewer == 1).first()
    if not rev:
        rev = UserModel(username="rev_test", password_hash=_hp("rev123456"),
                        nickname="测试复核员", is_reviewer=1, balance=1000000)
        db_session.add(rev)
        db_session.commit()
    assert rev.id, "复核员应已入库"
    return rev


def _reviewer_client(db_session):
    """已登录的复核员 TestClient（复用 client fixture 的 db 覆盖）。"""
    _ensure_reviewer(db_session)
    admin = TestClient(app)
    lr = admin.post("/api/auth/login", json={"username": "rev_test", "password": "rev123456"})
    assert lr.status_code == 200 and lr.json().get("is_reviewer"), "复核员账号应可登录"
    admin.headers["Authorization"] = f"Bearer {lr.json()['token']}"
    return admin


def _blocked_order(client, headers, seed_products):
    """造一张 block 拦截单，返回 adaptation-check 响应体（含 order_id / check_id）。"""
    client.post("/api/assessment", headers=headers,
                json={"answers": {str(i): 1 for i in range(10)}, "score": 20})
    r = client.post("/api/adaptation-check", headers=headers,
                    json={"product_id": seed_products[5], "lots": 1})
    assert r.status_code == 200, f"下单应成功，实际 {r.status_code}: {r.text[:200]}"
    d = r.json()
    assert d["decision"] == "block", f"C2 买 R5 应拦截，实际 {d['decision']}"
    return d


def _find_task(admin, check_id):
    """按 check_id 精确匹配队列任务，不依赖排序位置（测试库跨用例保留数据）。"""
    q = admin.get("/api/admin/review-queue")
    tasks = q.json() if isinstance(q.json(), list) else q.json().get("tasks", [])
    task = next((t for t in tasks if t.get("check_id") == check_id), None)
    assert task, f"复核队列应包含 check_id={check_id} 的拦截单"
    return task


def _balance(db_session, username):
    """单列标量读余额：值拷贝，不受请求内对象改值/identity map 影响。"""
    return float(db_session.query(UserModel.balance)
                 .filter(UserModel.username == username).scalar())


def test_review_fill_flow(client, seed_products, db_session):
    """拦截单 → 复核放行 → 订单 filled / 建仓 / 现金按「成交额+费用」精确扣减。"""
    username, headers = _new_user(client)
    d = _blocked_order(client, headers, seed_products)
    order_id, check_id = d["order_id"], d["check_id"]
    bal_before = _balance(db_session, username)

    admin = _reviewer_client(db_session)
    task = _find_task(admin, check_id)

    r2 = admin.post(f"/api/admin/review-tasks/{task['task_id']}/decision",
                    json={"decision": "approved", "note": "测试"})
    assert r2.status_code == 200
    assert r2.json().get("order_status") == "filled"

    # 订单历史：filled + 关联成交明细
    h = client.get("/api/orders/history", headers=headers).json()
    hlist = h if isinstance(h, list) else h.get("orders", [])
    o = next((x for x in hlist if x["order_id"] == order_id), None)
    assert o and o["status"] == "filled", "订单历史应显示 filled"
    assert o["trade_id"], "成交单应关联 Trade 记录"

    # 持仓出现
    pos = client.get("/api/positions", headers=headers).json()
    plist = pos.get("positions", []) if isinstance(pos, dict) else pos
    assert any(x["product_id"] == seed_products[5] for x in plist), "放行后持仓应出现"

    # 真正的「扣款成立」：现金减少额 == 成交额 + 费用（不是看 total_principal）
    # 金额列已从 MySQL FLOAT 迁移到 DOUBLE，可以精确到分。
    expected_cost = round(float(o["amount"]) + float(o["commission"]), 2)
    bal_after = _balance(db_session, username)
    actual_cost = round(bal_before - bal_after, 2)
    assert abs(actual_cost - expected_cost) < 0.01, (
        f"现金应扣 {expected_cost} 元，实际扣 {actual_cost} 元")


def test_review_approve_rejected_when_insufficient_balance(client, seed_products, db_session):
    """复核放行但买家余额不足 → 拒单：不成交、不建仓、不扣款、留审计。"""
    username, headers = _new_user(client)
    d = _blocked_order(client, headers, seed_products)
    order_id, check_id = d["order_id"], d["check_id"]

    # 余额压到 1 元（远低于 1 手成交额）
    buyer = db_session.query(UserModel).filter(UserModel.username == username).first()
    assert buyer, "买家应存在"
    buyer.balance = 1.0
    db_session.commit()

    admin = _reviewer_client(db_session)
    task = _find_task(admin, check_id)

    r2 = admin.post(f"/api/admin/review-tasks/{task['task_id']}/decision",
                    json={"decision": "approved", "note": "测试余额不足"})
    assert r2.status_code == 200
    assert r2.json().get("order_status") == "rejected", "余额不足应拒单，不能成交"
    assert "余额不足" in (r2.json().get("message") or ""), "应返回余额不足提示"

    # 不生成成交记录
    assert db_session.query(TradeModel).filter(
        TradeModel.order_id == order_id).count() == 0, "拒单不应生成 Trade"
    # 不建持仓（防止零成本白拿持仓）
    assert db_session.query(PositionModel).filter(
        PositionModel.user_id == buyer.id,
        PositionModel.product_id == seed_products[5]).count() == 0, "拒单不应建仓"
    # 余额原封不动
    assert abs(_balance(db_session, username) - 1.0) < 1e-6, "拒单不应扣款"
    # 审计留痕
    assert db_session.query(AuditLogModel).filter(
        AuditLogModel.action == "review_rejected_no_funds").count() >= 1, "应写拒单审计"
