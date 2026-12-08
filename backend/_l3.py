import httpx
from app.core.database import SessionLocal
from app.core.security import create_token
from app.models import User
c = httpx.Client(base_url="http://127.0.0.1:8000", trust_env=False, timeout=60)
db = SessionLocal()
u = next(x for x in db.query(User).all() if x.username == "demo_hu")
db.close()
c.headers["Authorization"] = "Bearer " + create_token(u.id)
