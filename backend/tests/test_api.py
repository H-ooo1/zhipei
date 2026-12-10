"""API 集成测试：认证、测评、适配检查主流程（正常/边界/异常）。"""

import uuid


def _register(client, password="test123456"):
    username = f"t{uuid.uuid4().hex[:10]}"
    resp = client.post("/api/auth/register", json={"username": username, "password": password})
    assert resp.status_code == 200
    data = resp.json()
    return data["token"], {"Authorization": f"Bearer {data['token']}"}, data["user_id"]


def _assess(client, headers, score, answers=None):
    """score 已废弃（服务端复算 Σ(选项×2)，10题满分100）。answers 控制等级：全4→C8，全5→C10，全2→C4。"""
    if answers is None:
        answers = {str(i): 4 for i in range(10)}
    return client.post("/api/assessment", headers=headers,
                       json={"answers": answers, "score": score})


# ---------- 认证 ----------

def test_tc17_register_duplicate_username(client):
    """TC-17 异常：重复用户名注册被拒。"""
    username = f"d{uuid.uuid4().hex[:8]}"
    body = {"username": username, "password": "test123456"}
    assert client.post("/api/auth/register", json=body).status_code == 200
    assert client.post("/api/auth/register", json=body).status_code == 400


def test_tc18_register_weak_password(client):
    """TC-18 异常：密码过短被拒（422）。"""
    resp = client.post("/api/auth/register", json={"username": f"w{uuid.uuid4().hex[:6]}", "password": "123"})
    assert resp.status_code == 422


def test_tc19_login_wrong_password(client):
    """TC-19 异常：错误密码登录返回 401。"""
    token, headers, _ = _register(client)
    username_body = {"username": f"x{uuid.uuid4().hex[:8]}", "password": "no-such-user"}
    assert client.post("/api/auth/login", json=username_body).status_code == 401


def test_tc20_protected_endpoint_without_token(client):
    """TC-20 异常：未登录访问受保护接口返回 401。"""
    assert client.post("/api/adaptation-check", json={"product_id": 1, "lots": 1}).status_code == 401


def test_tc21_tampered_token_rejected(client):
    """TC-21 异常：伪造 Token 返回 401。"""
    resp = client.post("/api/assessment", json={"answers": {}, "score": 50},
                       headers={"Authorization": "Bearer forged.token.value"})
    assert resp.status_code == 401


# ---------- 测评 ----------

def test_tc22_assessment_score_out_of_range(client, user_token):
    """TC-22 异常：score 超出 0-100 返回 422（曾在线上真实发生）。"""
    _, headers = user_token
    for bad in (-1, 101, 400):
        resp = _assess(client, headers, bad)
        assert resp.status_code == 422, f"score={bad} 应被拒绝"


def test_tc23_assessment_success(client, user_token):
    """TC-23 正常：合法测评落库并返回细分等级 C8。"""
    _, headers = user_token
    resp = _assess(client, headers, 80)
    assert resp.status_code == 200
    assert resp.json()["risk_level"] == 8  # 复算 10题全4：Σ(4×2)×10=80 → C8
    assert resp.json()["risk_label"].startswith("C8")


# ---------- 适配检查主流程 ----------

def test_tc24_adaptation_without_assessment(client, user_token, seed_products):
    """TC-24 异常：未测评用户下单被业务拒绝（400 而非误放行）。"""
    _, headers = user_token
    resp = client.post("/api/adaptation-check", headers=headers,
                       json={"product_id": seed_products[1], "lots": 10, "risk_acked": True})
    assert resp.status_code == 400
    assert "测评" in resp.json()["detail"]


def test_tc25_adaptation_allow_path(client, user_token, seed_products):
    """TC-25 正常：C4 用户买 R3 产品 → 放行，订单与快照落库。"""
    _, headers = user_token
    _assess(client, headers, 0, answers={str(i): 5 for i in range(10)})  # C10
    resp = client.post("/api/adaptation-check", headers=headers,
                       json={"product_id": seed_products[3], "lots": 10})
    assert resp.status_code == 200
    data = resp.json()
    assert data["decision"] == "allow"
    assert data["order_id"] > 0 and data["check_id"] > 0
    assert data["ai_source"] in ("llm", "offline_template")


def test_tc26_adaptation_warn_path(client, user_token, seed_products):
    """TC-26 边界：C4 用户买 R3 产品（门槛 C5）→ 差一级警示，留痕。"""
    _, headers = user_token
    _assess(client, headers, 0, answers={str(i): 2 for i in range(10)})  # C4
    resp = client.post("/api/adaptation-check", headers=headers,
                       json={"product_id": seed_products[3], "lots": 10})
    assert resp.status_code == 400, "未确认风险时应拒绝"
    resp = client.post("/api/adaptation-check", headers=headers,
                       json={"product_id": seed_products[3], "lots": 10, "risk_acked": True})
    assert resp.status_code == 200
    assert resp.json()["decision"] == "warn"


def test_tc27_adaptation_block_creates_review_task(client, user_token, seed_products, db_session):
    """TC-27 边界：C1 用户买 R5 产品 → 拦截 + 待复核订单 + 自动生成复核任务。"""
    from app.models import Order, ReviewTask

    _, headers = user_token
    _assess(client, headers, 0, answers={str(i): 1 for i in range(10)})  # C2 → R5 block
    resp = client.post("/api/adaptation-check", headers=headers,
                       json={"product_id": seed_products[5], "lots": 10})
    assert resp.status_code == 200
    data = resp.json()
    assert data["decision"] == "block"

    order = db_session.get(Order, data["order_id"])
    assert order.status == "pending_review"
    task = (db_session.query(ReviewTask)
            .filter(ReviewTask.adaptation_check_id == data["check_id"])
            .first())
    assert task is not None and task.status == "pending"


def test_tc28_adaptation_invalid_amount(client, user_token, seed_products):
    """TC-28 异常：金额为 0 或负数返回 422。"""
    _, headers = user_token
    _assess(client, headers, 80)
    for bad_lots in (0, -100):
        resp = client.post("/api/adaptation-check", headers=headers,
                           json={"product_id": seed_products[3], "lots": bad_lots})
        assert resp.status_code == 422


def test_tc29_adaptation_nonexistent_product(client, user_token):
    """TC-29 异常：不存在的产品返回 404。"""
    _, headers = user_token
    _assess(client, headers, 80)
    resp = client.post("/api/adaptation-check", headers=headers,
                       json={"product_id": 999999, "lots": 1})
    assert resp.status_code == 404


# ---------- 管理端权限 ----------

def test_tc30_admin_forbidden_for_normal_user(client, user_token):
    """TC-30 异常：普通用户访问管理端返回 403。"""
    _, headers = user_token
    assert client.get("/api/admin/review-queue", headers=headers).status_code == 403
    assert client.get("/api/admin/checks", headers=headers).status_code == 403


def test_tc31_products_list_public(client, seed_products):
    """TC-31 正常：标的列表无需登录可查（含风险等级与费率字段）。"""
    resp = client.get("/api/products")
    assert resp.status_code == 200
    items = resp.json()
    assert len(items) >= 3
    assert {"risk_label", "commission_rate", "management_fee_rate"} <= set(items[0])
