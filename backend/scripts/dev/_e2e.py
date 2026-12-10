"""功能完整性 E2E：真实用户操作流全走一遍。"""
import httpx, random, time
from datetime import datetime, timedelta
from app.core.database import SessionLocal
from app.core.security import create_token
from app.models import User, Product
BASE = "http://127.0.0.1:8000"
c = httpx.Client(base_url=BASE, trust_env=False, timeout=120)
P = []
def step(name, ok, detail=""):
    P.append(ok)
    print(f"{'✓' if ok else '✗'} {name}" + (f" | {detail}" if detail else ""))

# ===== ① 注册 → 登录（含昵称） =====
uname = f"e2e_{random.randint(1000,9999)}"
r = c.post("/api/auth/register", json={"username": uname, "password": "e2e123456", "nickname": "E2E学员"})
step("注册(带昵称)", r.status_code == 200)
r = c.post("/api/auth/login", json={"username": "E2E学员", "password": "e2e123456"})
step("昵称登录", r.status_code == 200)
tok = r.json()["token"]
H = {"Authorization": "Bearer " + tok}

# ===== ② 风险测评 =====
r = c.post("/api/assessment", headers=H, json={"answers": {"q1": 2, "q2": 1, "q3": 3}, "score": 75})
step("风险测评", r.status_code == 200 and r.json().get("risk_level"), f"等级 C{r.json().get('risk_level')}")
r = c.get("/api/assessment/history", headers=H)
step("测评历史", r.status_code == 200 and len(r.json().get("points", [])) >= 1)

# ===== ③ 适配检查（放行/拦截两路径） =====
db = SessionLocal()
p_low = db.query(Product).filter(Product.product_type == "stock", Product.risk_level == 4).first()
p_high = db.query(Product).filter(Product.risk_level == 5, Product.product_type == "stock").first()
db.close()
r = c.post("/api/adaptation-check", headers=H, json={"product_id": p_low.id, "lots": 1, "note": "E2E测试买入备注"})
j = r.json()
step("适配放行(C8买R4)", r.status_code == 200 and j.get("decision") == "allow", f"{j.get('decision')} {j.get('rule_id')}")
step("适配含AI解释", bool(j.get("ai_explanation")), f"source={j.get('ai_source')}")
step("下单返回订单", bool(j.get("order_id")))
if p_high:
    r = c.post("/api/adaptation-check", headers=H, json={"product_id": p_high.id, "lots": 1, "risk_acked": True})
    step("超风险拦截/警示", r.status_code == 200 and r.json().get("decision") in ("warn", "block"), r.json().get("decision"))

# ===== ④ 持仓 → 收益曲线 → 交易记录 =====
r = c.get("/api/positions", headers=H)
step("持仓列表", r.status_code == 200 and r.json())
r = c.get("/api/portfolio/summary", headers=H)
step("账户摘要", r.status_code == 200)
r = c.get("/api/portfolio/curve", headers=H)
step("收益曲线+基准线", r.status_code == 200 and r.json().get("as_of"))
r = c.get("/api/orders/history", headers=H)
hist = r.json()
step("交易记录含备注", any(x.get("note") for x in hist), f"{len(hist)}条")
step("交易记录含trade_id", hist and hist[0].get("trade_id") is not None)

# ===== ⑤ 自选 + 预警 =====
r = c.post(f"/api/watchlist/{p_low.id}", headers=H)
step("加入自选", r.status_code == 200)
r = c.get("/api/watchlist", headers=H)
step("自选列表", any(x["product_id"] == p_low.id for x in r.json()))
r = c.post("/api/price-alerts", headers=H, json={"product_id": p_low.id, "direction": "above", "target_price": 1.0})
step("创建预警", r.status_code == 200)
r = c.get("/api/quant/monitor", headers=H)
step("预警监控", r.status_code == 200)

# ===== ⑥ AI 全家（4 个辅助点） =====
r = c.get(f"/api/ai/sell-review/1", headers=H)
step("卖出复盘接口", r.status_code in (200, 404), f"{r.status_code}")
r = c.post("/api/ai/portfolio-diagnosis", headers=H)
step("AI持仓诊断", r.status_code == 200 and r.json().get("source") in ("ai", "offline"))
r = c.post("/api/ai/watchlist-analysis", headers=H)
step("AI自选分析", r.status_code == 200)
r = c.get(f"/api/ai/kline-reading/{p_low.id}", headers=H)
step("AI K线解读", r.status_code == 200)
r = c.post("/api/ai/ask", headers=H, json={"question": "什么是止损"})
step("AI问答", r.status_code == 200)

# ===== ⑦ K线四周期 + 实时 =====
for period in ("daily", "minute"):
    r = c.get(f"/api/quant/kline/{p_low.id}", headers=H, params={"period": period})
    step(f"K线{period}", r.status_code == 200 and r.json().get("as_of"))
r = c.get("/api/quant/market-overview", headers=H)
step("市场概览含as_of", r.status_code == 200 and r.json().get("as_of"))

# ===== ⑧ 管理端全链 =====
db = SessionLocal()
admin = next(x for x in db.query(User).all() if x.username == "demo_hu")
db.close()
HA = {"Authorization": "Bearer " + create_token(admin.id)}
for name, path in (("复核队列", "/api/admin/review-queue"), ("审计记录", "/api/admin/checks"),
                   ("班级总览", "/api/admin/class-overview"), ("源健康", "/api/admin/sources/health")):
    r = c.get(BASE + path, headers=HA)
    step(f"管理端{name}", r.status_code == 200)

# ===== 清理 =====
db = SessionLocal()
from sqlalchemy import text as _t
uid = next(x.id for x in db.query(User).all() if x.username == uname)
for tb in ("trades", "positions", "orders", "risk_assessments", "audit_logs", "adaptation_checks", "watchlist_items", "price_alerts"):
    db.execute(_t(f"DELETE FROM {tb} WHERE user_id=:u"), {"u": uid})
db.commit()
db.query(User).filter(User.id == uid).delete()
db.commit()
db.close()
print(f"\n{'='*50}")
print(f"功能完整性 E2E: {sum(P)}/{len(P)} 通过 | 失败项: {len([x for x in P if not x])}")
