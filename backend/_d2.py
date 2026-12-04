import traceback
from app.core.database import SessionLocal
from app.models import User, Trade, Product
db = SessionLocal()
u = next(x for x in db.query(User).all() if x.username == "e2e_3009")
ts = db.query(Trade, Product).join(Product, Trade.product_id == Product.id).filter(Trade.user_id == u.id).all()
print(f"e2e_3009 trades={len(ts)}")
db.close()
from app.api.routes import portfolio_curve
user = SessionLocal().query(User).filter(User.id == u.id).first()
db2 = SessionLocal()
try:
    r = portfolio_curve(user=user, db=db2)
    print("curve:", {k: (len(v) if isinstance(v, list) else v) for k, v in r.items() if k != "points"})
except Exception:
    traceback.print_exc()
finally:
    db2.close()
