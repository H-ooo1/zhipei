# 行情/大模型均为国内源：启动前清掉系统代理，避免本机代理故障拖垮 AKShare（东财）请求
import os

for _k in ("HTTP_PROXY", "HTTPS_PROXY", "http_proxy", "https_proxy", "ALL_PROXY", "all_proxy"):
    os.environ.pop(_k, None)

# AKShare 走 requests：全局伪装浏览器 UA + 东财 Referer，降低被风控概率
import requests as _requests

_orig_session_request = _requests.Session.request


def _patched_session_request(self, method, url, **kwargs):
    headers = kwargs.pop("headers", None) or {}
    headers.setdefault(
        "User-Agent",
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
        "(KHTML, like Gecko) Chrome/126.0.0.0 Safari/537.36",
    )
    if "eastmoney" in url:
        headers.setdefault("Referer", "https://quote.eastmoney.com/")
    return _orig_session_request(self, method, url, headers=headers, **kwargs)


_requests.Session.request = _patched_session_request

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.api.auth import router as auth_router
from app.api.admin import router as admin_router
from app.api.model_routes import router as model_router
from app.api.watchlist import quant_router, router as watchlist_router
from app.api.ai_routes import router as ai_router
from app.api.routes import router
from app.core.config import get_settings

settings = get_settings()

app = FastAPI(title=settings.app_name)

# 前端开发端口跨域
app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:5173"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(auth_router)
app.include_router(admin_router)
app.include_router(model_router)
app.include_router(watchlist_router)
app.include_router(quant_router)
app.include_router(ai_router)
app.include_router(router)


# 启动时后台线程检查 A 股全池：标的过少则自动同步；并预热精选池日K（用户打开详情时秒开）
def _ensure_stock_pool():
    import threading

    def worker():
        try:
            from app.core.database import SessionLocal
            from app.models import Product
            from app.services.stock_pool import sync_stocks

            db = SessionLocal()
            try:
                stock_count = db.query(Product).filter(Product.product_type == "stock").count()
                if stock_count < 1000:
                    result = sync_stocks(db)
                    print(f"[启动] A股全池同步: {result}")
            finally:
                db.close()
        except Exception as exc:  # 同步失败不影响启动
            print(f"[启动] A股全池同步跳过: {exc}")

        # 预热：精选池日K缓存 + 全池价格刷新为实时价 + 行情页聚合首载
        try:
            from app.core.database import SessionLocal
            from app.models import Product
            from app.services.quant import get_kline, market_tabs, update_product_prices

            db = SessionLocal()
            try:
                updated = update_product_prices(db)
                curated = (db.query(Product)
                           .filter(Product.curated == 1)
                           .order_by(Product.risk_level)
                           .all())
                for p in curated:
                    get_kline(p.code, p.product_type, "daily")
                print(f"[启动] 价格刷新 {updated} 条 | 精选池日K预热 {len(curated)} 只")
            finally:
                db.close()
            market_tabs()  # 行情页聚合预热（并行拉取）
            print("[启动] 行情页聚合预热完成")
        except Exception as exc:
            print(f"[启动] 预热跳过: {exc}")

    threading.Thread(target=worker, daemon=True).start()


@app.on_event("startup")
def on_startup():
    _migrate_columns()
    _ensure_stock_pool()
    from app.services.quant import start_price_refresher

    start_price_refresher()


@app.get("/api/health", summary="健康检查")
def health():
    return {"status": "ok", "app": settings.app_name}

import sqlite3

def _migrate_columns() -> None:
    """轻量迁移：SQLite ALTER TABLE ADD COLUMN（幂等）。内存库/非文件库跳过。"""
    from app.core.config import get_settings

    db_url = get_settings().database_url
    if ":memory:" in db_url or not db_url.startswith("sqlite"):
        return
    db_path = db_url.replace("sqlite:///", "")
    try:
        conn = sqlite3.connect(db_path)
    except Exception:
        return
    try:
        cols = {row[1] for row in conn.execute("PRAGMA table_info(watchlist_items)")}
        if "group" not in cols:
            conn.execute("ALTER TABLE watchlist_items ADD COLUMN `group` VARCHAR(20) DEFAULT '默认'")
        cols = {row[1] for row in conn.execute("PRAGMA table_info(price_alerts)")}
        if not cols:
            conn.execute("""
                CREATE TABLE IF NOT EXISTS price_alerts (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    user_id INTEGER NOT NULL,
                    product_id INTEGER NOT NULL,
                    direction VARCHAR(10) NOT NULL,
                    target_price REAL NOT NULL,
                    active BOOLEAN DEFAULT 1,
                    triggered_at DATETIME,
                    created_at DATETIME DEFAULT CURRENT_TIMESTAMP
                )
            """)
        conn.commit()
    finally:
        conn.close()
