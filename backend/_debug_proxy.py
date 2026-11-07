"""走 vite 代理复现浏览器链路。用完即删。"""
import httpx

from app.core.database import SessionLocal
from app.core.security import create_token
from app.models import User

db = SessionLocal()
user = db.query(User).filter(User.username == "hu00").first()
db.close()
token = create_token(user.id)

payload = {"answers": {"0": 3, "1": 2, "2": 4, "3": 4, "4": 4}, "score": 60}

for base, label in [("http://127.0.0.1:8000", "直连后端"), ("http://127.0.0.1:5173", "走vite代理")]:
    client = httpx.Client(base_url=base, trust_env=False, timeout=15)
    r = client.post("/api/assessment", json=payload,
                    headers={"Authorization": f"Bearer {token}"})
    print(f"[{label}] {r.status_code}", "" if r.status_code == 200 else r.json())
    client.close()
