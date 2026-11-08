"""费用揭示测试：佣金计算与含费/不含费盈亏（TC-32 ~ TC-33）。"""

from tests.test_api import _assess, _register


def test_tc32_buy_creates_trade_and_position_with_commission(client, user_token, seed_products, db_session):
    """TC-32 正常：买入成交后生成含佣金的成交记录与持仓。"""
    from app.models import Position, Product, Trade

    _, headers = user_token
    _assess(client, headers, 80)  # C4
    product = db_session.get(Product, seed_products[3])
    amount = 1000.0
    resp = client.post("/api/adaptation-check", headers=headers,
                       json={"product_id": product.id, "amount": amount})
    assert resp.status_code == 200
    data = resp.json()

    expected_commission = round(amount * product.commission_rate, 2)
    expected_qty = round(amount / product.latest_price, 4)
    assert data["commission"] == expected_commission
    assert data["quantity"] == expected_qty

    trade = (db_session.query(Trade).filter(Trade.order_id == data["order_id"]).first())
    assert trade is not None
    assert trade.commission == expected_commission

    position = (db_session.query(Position)
                .filter(Position.user_id == trade.user_id,
                        Position.product_id == product.id)
                .first())
    assert position is not None
    assert position.principal == amount
    assert position.commission_paid == expected_commission


def test_tc33_positions_fee_disclosure(client, user_token, seed_products):
    """TC-33 费用揭示：持仓接口返回不含费/含费盈亏两列，含费 = 不含费 - 佣金。"""
    _, headers = user_token
    _assess(client, headers, 80)
    product_id = seed_products[3]
    resp = client.post("/api/adaptation-check", headers=headers,
                       json={"product_id": product_id, "amount": 2000})
    assert resp.status_code == 200

    resp = client.get("/api/positions", headers=headers)
    assert resp.status_code == 200
    positions = resp.json()
    assert positions, "买入后应有持仓"
    p = next(x for x in positions if x["position_id"] and x["code"])  # 任取一条本用户的持仓
    assert abs(p["pnl_ex_fee"] - p["pnl_in_fee"] - p["total_fee"]) < 0.01, \
        "含费盈亏应 = 不含费盈亏 - 总费用（佣金+管理费）"
    assert p["commission_paid"] >= 0
    assert p["management_fee"] >= 0


def test_management_fee_accrues_by_holding_days(client, user_token, seed_products, db_session):
    """补充：管理费按持有天数计提——回填100天持有期后，费=本金×年化费率×100/244。"""
    from datetime import datetime, timedelta

    from app.core.security import decode_token
    from app.models import Position, Product

    token, headers = user_token
    user_id = decode_token(token)
    _assess(client, headers, 80)
    product = db_session.get(Product, seed_products[3])  # T3 管理费率 0.005
    client.post("/api/adaptation-check", headers=headers,
                json={"product_id": product.id, "amount": 1000})

    pos = (db_session.query(Position)
           .filter(Position.user_id == user_id, Position.product_id == product.id)
           .first())
    pos.first_bought_at = datetime.now() - timedelta(days=100)
    db_session.commit()

    resp = client.get("/api/positions", headers=headers)
    p = next(x for x in resp.json() if x["product_id"] == product.id)
    expected = round(1000 * product.management_fee_rate * 100 / 244, 2)
    assert abs(p["management_fee"] - expected) < 0.02, "管理费应按持有天数计提"
    assert p["management_fee"] > 0
