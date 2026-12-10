"""AI辅助四接口冒烟测试。"""
import httpx, random
from app.core.database import SessionLocal
from app.core.security import create_token
from app.models import User, Product, Position, Trade, Order
BASE = "http://127.0.0.1:8000"
c = httpx.Client(base_url=BASE, trust_env=False, timeout=180)
tuser = f"aitest_{random.randint(1000,9999)}"
c.post("/api/auth/register", json={"username": tuser, "password": "probe123456"})
tok = c.post("/api/auth/login", json={"username": tuser, "password": "probe123456"}).json()["token"]
H = {"Authorization": "Bearer " + tok}
c.post("/api/assessment", headers=H, json={"answers": {"q1": 3}, "score": 80})

db = SessionLocal()
p = next(x for x in db.query(Product).filter(Product.curated == 1, Product.product_type == "stock").all())
u = next(x for x in db.query(User).all() if x.username == tuser)
# 直接构造持仓+买卖记录（不走交易流程，省时）
o1 = Order(user_id=u.id, product_id=p.id, direction="buy", amount=5513, status="filled")
db.add(o1); db.flush()
t_buy = Trade(order_id=o1.id, user_id=u.id, product_id=p.id, direction="buy",
              quantity=100, price=55.13, amount=5513, commission=1.65,
              traded_at=__import__('datetime').datetime(2026, 11, 10, 10, 0))
db.add(t_buy)
o2 = Order(user_id=u.id, product_id=p.id, direction="sell", amount=5523, status="filled")
db.add(o2); db.flush()
t_sell = Trade(order_id=o2.id, user_id=u.id, product_id=p.id, direction="sell",
               quantity=100, price=55.23, amount=5523, commission=1.66,
               realized_pnl=8.0, note="目标价到了",
               traded_at=__import__('datetime').datetime(2026, 12, 1, 14, 0))
db.add(t_sell)
db.add(Position(user_id=u.id, product_id=p.id, quantity=0, principal=0, commission_paid=3.31))
db.commit()
tid = t_sell.id
db.close()

print("1) 卖出复盘:")
r = c.get(f"/api/ai/sell-review/{tid}", headers=H).json()
print("   source:", r.get("source"), "|", r.get("review", r.get("message", ""))[:100])
print("   ctx:", r.get("ctx"))

print("2) 持仓诊断:")
r = c.post("/api/ai/portfolio-diagnosis", headers=H).json()
print("   source:", r.get("source"), "|", r.get("diagnosis", "")[:100])
print("   ctx:", r.get("ctx"))

print("3) 自选分析:")
r = c.post("/api/ai/watchlist-analysis", headers=H).json()
print("   source:", r.get("source"), "|", r.get("analysis", "")[:100])

print("4) K线解读:")
r = c.get(f"/api/ai/kline-reading/{p.id}", headers=H).json()
print("   source:", r.get("source"), "|", r.get("reading", r.get("message", ""))[:100])

# 清理
db = SessionLocal()
for t in ("ai_feedback", "review_tasks", "adaptation_checks", "trades", "positions", "orders", "audit_logs", "risk_assessments"):
    try:
        db.query(__import__('app.models', fromlist=[t]).__getattribute__(t)).filter_by(user_id=u.id).delete()
    except Exception:
        pass
db.commit()
db.close()
c2 = httpx.Client(base_url=BASE, trust_env=False, timeout=30)
print("测试用户清理:", c2.post("/api/auth/login", json={"username": tuser, "password": "probe123456"}).status_code)
