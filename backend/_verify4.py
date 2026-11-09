"""预热完成后复测搜索速度。用完即删。"""
import time

import httpx

from app.core.database import SessionLocal
from app.core.security import create_token
from app.models import User

db = SessionLocal()
u = db.query(User).filter(User.username == "hu00").first()
db.close()

c = httpx.Client(base_url="http://127.0.0.1:8000", trust_env=False, timeout=60,
                 headers={"Authorization": "Bearer " + create_token(u.id)})

for kw in ("宁德", "茅台", "银行"):
    t0 = time.time()
    r = c.get("/api/products", params={"search": kw, "limit": 60})
    t1 = time.time()
    d = r.json()
    print(f"搜'{kw}': {len(d)}条 | {t1-t0:.2f}s | 首条价格 {d[0]['latest_price'] if d else '—'}")
