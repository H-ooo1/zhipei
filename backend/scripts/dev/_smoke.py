"""全接口动态冒烟：覆盖全部路由端点（含新增功能）。"""
import httpx, random, json
from app.core.database import SessionLocal
from app.core.security import create_token
from app.models import User, Product, Trade, Order, Position
BASE = "http://127.0.0.1:8000"
c = httpx.Client(base_url=BASE, trust_env=False, timeout=180)
results = []

def check(name, ok, detail=""):
    results.append((name, ok))
    print(f"{'✓' if ok else '✗'} {name}" + (f" | {detail}" if detail else ""))

# 临时账号
tuser = f"smoke_{random.randint(1000,9999)}"
c.post("/api/auth/register", json={"username": tuser, "password": "probe123456"})
tok = c.post("/api/auth/login", json={"username": tuser, "password": "probe123456"}).json()["token"]
H = {"Authorization": "Bearer " + tok}
c.post("/api/assessment", headers=H, json={"answers": {"q1": 3}, "score": 80})
db = SessionLocal()
p = db.query(Product).filter(Product.curated == 1, Product.product_type == "stock").first()
u = next(x for x in db.query(User).all() if x.username == tuser)
o = Order(user_id=u.id, product_id=p.id, direction="buy", amount=5513, status="filled")
db.add(o); db.flush()
db.add(Trade(order_id=o.id, user_id=u.id, product_id=p.id, direction="buy", quantity=100,
             price=55.13, amount=5513, commission=1.65, traded_at=__import__('datetime').datetime(2026, 11, 10, 10, 0),
             note="测试备注"))
db.add(Position(user_id=u.id, product_id=p.id, quantity=100, principal=5513, commission_paid=1.65))
db.commit()
pid = p.id
db.close()

# ===== 全端点扫描 =====
checks = [
    ("GET /api/health", lambda: c.get("/api/health")),
    ("GET /api/products", lambda: c.get("/api/products", headers=H)),
    ("GET /api/products 搜索", lambda: c.get("/api/products", headers=H, params={"search": "600519"})),
    ("GET /api/products/by-id", lambda: c.get(f"/api/products/by-id/{pid}", headers=H)),
    ("GET /api/assessment/latest", lambda: c.get("/api/assessment/latest", headers=H)),
    ("GET /api/assessment/history", lambda: c.get("/api/assessment/history", headers=H)),
    ("POST /api/adaptation-check", lambda: c.post("/api/adaptation-check", headers=H, json={"product_id": pid, "lots": 1})),
    ("GET /api/positions", lambda: c.get("/api/positions", headers=H)),
    ("GET /api/portfolio/summary", lambda: c.get("/api/portfolio/summary", headers=H)),
    ("GET /api/portfolio/curve", lambda: c.get("/api/portfolio/curve", headers=H)),
    ("GET /api/orders/history", lambda: c.get("/api/orders/history", headers=H)),
    ("GET /api/quant/market-overview", lambda: c.get("/api/quant/market-overview", headers=H)),
    ("GET /api/quant/market-tabs", lambda: c.get("/api/quant/market-tabs", headers=H)),
    ("GET /api/quant/hot-stocks", lambda: c.get("/api/quant/hot-stocks", headers=H)),
    ("GET /api/quant/monitor", lambda: c.get("/api/quant/monitor", headers=H)),
    ("GET /api/quant/realtime/{pid}", lambda: c.get(f"/api/quant/realtime/{pid}", headers=H)),
    ("GET /api/quant/kline daily+my_trades", lambda: c.get(f"/api/quant/kline/{pid}", headers=H, params={"period": "daily"})),
    ("GET /api/quant/kline minute", lambda: c.get(f"/api/quant/kline/{pid}", headers=H, params={"period": "minute"})),
    ("GET /api/quant/kline weekly", lambda: c.get(f"/api/quant/kline/{pid}", headers=H, params={"period": "weekly"})),
    ("GET /api/quant/kline monthly", lambda: c.get(f"/api/quant/kline/{pid}", headers=H, params={"period": "monthly"})),
    ("GET /api/quant/kline 不复权", lambda: c.get(f"/api/quant/kline/{pid}", headers=H, params={"period": "daily", "adjust": "none"})),
    ("GET /api/quant/depth", lambda: c.get(f"/api/quant/depth/{pid}", headers=H)),
    ("GET /api/quant/fundflow", lambda: c.get(f"/api/quant/fundflow/{pid}", headers=H)),
    ("GET /api/quant/profile", lambda: c.get(f"/api/quant/profile/{pid}", headers=H)),
    ("POST /api/quant/profiles", lambda: c.post("/api/quant/profiles", headers=H, json={"ids": [pid]})),
    ("GET /api/watchlist", lambda: c.get("/api/watchlist", headers=H)),
    ("GET /api/quant/watchlist-quotes", lambda: c.get("/api/quant/watchlist-quotes", headers=H)),
    ("POST /api/ai/ask", lambda: c.post("/api/ai/ask", headers=H, json={"question": "什么是止损"})),
    ("GET /api/ai/daily-report", lambda: c.get("/api/ai/daily-report", headers=H)),
    ("GET /api/ai/monthly-report", lambda: c.get("/api/ai/monthly-report", headers=H)),
    ("GET /api/ai/sell-review/{tid}", lambda: c.get("/api/ai/sell-review/1", headers=H)),
    ("POST /api/ai/portfolio-diagnosis", lambda: c.post("/api/ai/portfolio-diagnosis", headers=H)),
    ("POST /api/ai/watchlist-analysis", lambda: c.post("/api/ai/watchlist-analysis", headers=H)),
    ("GET /api/ai/kline-reading/{pid}", lambda: c.get(f"/api/ai/kline-reading/{pid}", headers=H)),
    ("GET /api/model/metrics", lambda: c.get("/api/model/metrics", headers=H)),
    ("GET /api/quant/watchlist-quotes 空自选", lambda: c.get("/api/quant/watchlist-quotes", headers=H)),
]
for name, fn in checks:
    try:
        r = fn()
        ok = r.status_code == 200
        check(name, ok, f"{r.status_code} {r.text[:50]}" if not ok else "")
    except Exception as e:
        check(name, False, f"{type(e).__name__}: {str(e)[:60]}")

# K线 my_trades 字段验证
r = c.get(f"/api/quant/kline/{pid}", headers=H, params={"period": "daily"}).json()
check("my_trades含备注", isinstance(r.get("my_trades"), list) and r["my_trades"][0].get("note") == "测试备注")

# history 的 note/trade_id
h = c.get("/api/orders/history", headers=H).json()
row = next((x for x in h if x.get("note")), None)
check("history含note", row is not None)
check("history含trade_id", h[0].get("trade_id") is not None if h else False)

# 管理端
db = SessionLocal()
admin = next(x for x in db.query(User).all() if x.is_reviewer)
db.close()
HA = {"Authorization": "Bearer " + create_token(admin.id)}
for name, path in [("admin/review-queue", "/api/admin/review-queue"),
                   ("admin/checks", "/api/admin/checks"),
                   ("admin/audit-logs", "/api/admin/audit-logs"),
                   ("admin/class-overview", "/api/admin/class-overview"),
                   ("admin/sources/health", "/api/admin/sources/health"),
                   ("admin/sync-kline-progress", "/api/admin/sync-kline-progress")]:
    r = c.get(path, headers=HA)
    check(name, r.status_code == 200, f"{r.status_code}" if r.status_code != 200 else "")

passed = sum(1 for _, ok in results if ok)
print(f"\n{'='*46}")
print(f"动态冒烟: {passed}/{len(results)} 通过 | 失败: {[n for n, ok in results if not ok]}")

# 清理
db = SessionLocal()
from sqlalchemy import text as _t
for t in ("trades", "positions", "orders", "risk_assessments", "audit_logs", "adaptation_checks", "watchlist_items", "price_alerts"):
    db.execute(_t(f"DELETE FROM {t} WHERE user_id=:u"), {"u": u.id})
db.commit()
db.query(User).filter(User.id == u.id).delete()
db.commit()
db.close()
print("清理完成")
