"""卖出平仓 / 资产总览 / 审计日志测试（TC-38 ~ TC-40）。"""

from app.core.security import decode_token

from tests.test_api import _assess, _register


def test_tc38_sell_reduces_position_and_records_realized_pnl(client, user_token, seed_products, db_session):
    """TC-38 闭环：买入后卖出 → 持仓减少、实现盈亏落库、卖出佣金计入。"""
    from app.models import Product, Trade

    _, headers = user_token
    _assess(client, headers, 0, answers={k: 5 for k in ("q1", "q2", "q3", "q4", "q5")})  # C5
    product = db_session.get(Product, seed_products[3])
    client.post("/api/adaptation-check", headers=headers,
                json={"product_id": product.id, "lots": 10})

    positions = client.get("/api/positions", headers=headers).json()
    pos = next(p for p in positions if p["product_id"] == product.id)
    qty = pos["quantity"]

    sell_shares = 500  # 卖500股（持仓1000股的一半）
    resp = client.post("/api/orders/sell", headers=headers,
                       json={"product_id": product.id, "shares": sell_shares})
    assert resp.status_code == 200
    data = resp.json()
    _sa = data["sell_amount"]
    sell_commission = round(max(round(_sa * product.commission_rate, 2), 5.0) + round(_sa * 0.0005, 2) + round(_sa * 0.00001, 2), 2)
    assert abs(data["commission"] - sell_commission) < 0.01

    positions_after = client.get("/api/positions", headers=headers).json()
    pos_after = next(p for p in positions_after if p["product_id"] == product.id)
    assert pos_after["quantity"] < qty, "卖出后持仓应减少"

    sell_trade = db_session.query(Trade).filter(Trade.direction == "sell").first()
    assert sell_trade is not None
    assert sell_trade.realized_pnl == data["realized_pnl"]
    # 实现盈亏 = (卖出价 - 均价) × 股数 - 卖出佣金（卖出价与买入价均为实时价，与库内 latest_price 一致）
    expected = round((product.latest_price - pos["principal"] / qty) * sell_shares - sell_commission, 2)
    assert abs(sell_trade.realized_pnl - expected) < 0.02


def test_tc39_portfolio_summary_fields(client, user_token, seed_products):
    """TC-39 正常：总览接口字段齐全，总盈亏 = 浮动 + 已实现 − 全部费用。"""
    _, headers = user_token
    _assess(client, headers, 0, answers={k: 5 for k in ("q1", "q2", "q3", "q4", "q5")})  # C5
    client.post("/api/adaptation-check", headers=headers,
                json={"product_id": seed_products[3], "lots": 10})

    resp = client.get("/api/portfolio/summary", headers=headers)
    assert resp.status_code == 200
    s = resp.json()
    for key in ("total_market_value", "total_principal", "total_commission",
                "unrealized_pnl", "unrealized_pnl_in_fee", "realized_pnl", "total_pnl"):
        assert key in s
    assert abs(s["total_pnl"] - (s["unrealized_pnl_in_fee"] + s["realized_pnl"])) < 0.02


def test_tc40_audit_logs_written_and_protected(client, user_token, seed_products, db_session):
    """TC-40 审计：关键动作写入日志；普通用户查审计接口 403。"""
    from app.models import AuditLog

    token, headers = user_token
    user_id = decode_token(token)
    _assess(client, headers, 0, answers={k: 5 for k in ("q1", "q2", "q3", "q4", "q5")})  # C5
    client.post("/api/adaptation-check", headers=headers,
                json={"product_id": seed_products[3], "lots": 5})
    client.post("/api/orders/sell", headers=headers,
                json={"product_id": seed_products[3], "shares": 100})

    actions = {a for (a,) in db_session.query(AuditLog.action)
               .filter(AuditLog.user_id == user_id).all()}
    assert {"register", "submit_assessment", "place_order", "sell"} <= actions

    assert client.get("/api/admin/audit-logs", headers=headers).status_code == 403
