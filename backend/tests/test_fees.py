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
    assert abs(p["pnl_ex_fee"] - p["pnl_in_fee"] - p["commission_paid"]) < 0.01, \
        "含费盈亏应 = 不含费盈亏 - 累计佣金"
    assert p["commission_paid"] >= 0
