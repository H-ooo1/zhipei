# 行情/大模型均为国内源：启动前清掉系统代理，避免本机代理故障拖垮 AKShare（东财）请求
import logging
import logging.handlers
import os

for _k in ("HTTP_PROXY", "HTTPS_PROXY", "http_proxy", "https_proxy", "ALL_PROXY", "all_proxy"):
    os.environ.pop(_k, None)

# AKShare 走 requests：全局伪装浏览器 UA + 东财 Referer，降低被风控概率
# 局限声明：此 patch 是全局的（AKShare 内部自建 Session 无法精准定位）。
# setdefault 语义保证不覆盖调用方已设置的 headers，对其他 requests 依赖影响仅为"补默认 UA"，可接受。
# 教学原型取舍；生产化建议改为行情客户端内统一 UA（见技术文档架构路线）。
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
from starlette.middleware.gzip import GZipMiddleware

from app.api.auth import router as auth_router
from app.api.admin import router as admin_router
from app.api.model_routes import router as model_router
from app.api.watchlist import quant_router, router as watchlist_router
from app.api.ai_routes import router as ai_router
from app.api.routes import router
from app.core.config import get_settings

settings = get_settings()

os.makedirs("logs", exist_ok=True)
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s %(levelname)s %(name)s: %(message)s",
    handlers=[logging.StreamHandler(),
              logging.handlers.RotatingFileHandler("logs/app.log", maxBytes=5 * 1024 * 1024,
                                                   backupCount=3, encoding="utf-8", delay=True)],
)
logger = logging.getLogger("zhipei.startup")



app = FastAPI(title=settings.app_name)

@app.exception_handler(Exception)
async def unhandled_exception_handler(request, exc):
    """未预期异常统一兜底：记完整日志（含路径），返回统一错误结构，不泄露堆栈给客户端。"""
    logger.exception("未处理异常 %s %s: %s", request.method, request.url.path, exc)
    from fastapi.responses import JSONResponse
    return JSONResponse(status_code=500, content={
        "code": "internal_error", "message": "服务内部错误，请稍后重试",
        "detail": str(exc)[:120], "path": request.url.path})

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
                    logger.info(f"A股全池同步: {result}")
            finally:
                db.close()
        except Exception as exc:  # 同步失败不影响启动
            logger.info(f"A股全池同步跳过: {exc}")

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
                logger.info(f"价格刷新 {updated} 条 | 精选池日K预热 {len(curated)} 只")
            finally:
                db.close()
            market_tabs()  # 行情页聚合预热（并行拉取）
            logger.info("行情页聚合预热完成")
        except Exception as exc:
            logger.info(f"预热跳过: {exc}")

    threading.Thread(target=worker, daemon=True).start()


@app.on_event("startup")
def on_startup():
    _migrate_columns()
    _migrate_money_to_double()
    _ensure_stock_pool()
    _warmup_ai_readings()
    from app.services.quant import start_price_refresher

    start_price_refresher()


@app.get("/api/health", summary="健康检查（含数据库探活）")
def health():
    _db_ok = True
    try:
        from sqlalchemy import text
        from app.core.database import engine
        with engine.connect() as _conn:
            _conn.execute(text("SELECT 1"))
    except Exception:
        _db_ok = False
    if not _db_ok:
        from fastapi.responses import JSONResponse
        return JSONResponse(status_code=503, content={"status": "degraded", "database": False})
    return {"status": "ok", "database": True, "app": settings.app_name}



def _warmup_ai_readings():
    """精选池 AI 分析后台预热：启动后逐只生成（每只间隔2秒），用户点谁都是秒回。"""

    def worker():
        import time as _t
        _t.sleep(30)  # 等服务完全就绪
        try:
            from app.core.database import SessionLocal
            from app.models import Product
            from app.core.security import create_token
            import httpx
            db = SessionLocal()
            try:
                # 预热池 = 精选池 ∪ 热门股TOP50（用户最可能点到的全覆盖）
                from app.services.quant import HOT_CODES
                ids = [row[0] for row in db.query(Product.id)
                       .filter(Product.code.in_(HOT_CODES) | (Product.curated == 1),
                               Product.product_type == "stock")
                       .order_by(Product.curated.desc(), Product.risk_level).all()]
            finally:
                db.close()
            if not ids:
                return
            # 用系统身份调用内部接口（复用缓存逻辑）
            from app.core.config import get_settings
            from app.models import User
            db = SessionLocal()
            try:
                admin = db.query(User).filter(User.is_reviewer == 1).first() or db.query(User).first()
            finally:
                db.close()
            token = create_token(admin.id)
            cl = httpx.Client(base_url="http://127.0.0.1:8000", trust_env=False, timeout=90,
                              headers={"Authorization": f"Bearer {token}"})
            done = 0
            for pid in ids:
                try:
                    if cl.get("/api/health").status_code != 200:
                        break  # 服务死了停止预热
                    r = cl.get(f"/api/ai/kline-reading/{pid}")
                    if r.status_code == 200 and r.json().get("source") == "ai":
                        done += 1
                    _t.sleep(2)  # 节奏控制
                except Exception:
                    continue
            logger.info(f"AI预热完成 {done}/{len(ids)} 只（用户点开秒回）")
        except Exception as exc:
            logger.info(f"AI预热跳过: {exc}")

    import threading
    threading.Thread(target=worker, daemon=True).start()

def _migrate_money_to_double() -> None:
    """金额/价格列 FLOAT → DOUBLE（幂等）。

    MySQL FLOAT 是单精度 4 字节，100 万量级下最小分辨率约 0.06 元：
    5.05 元佣金会被存成 5.0 元，费用揭示和盈亏核算都会漂。改为 DOUBLE 后精确到分。
    """
    from sqlalchemy import text

    from app.core.database import engine

    specs = [
        ("users", "balance"),
        ("products", "latest_price"),
        ("orders", "amount"),
        ("trades", "price"), ("trades", "amount"),
        ("trades", "commission"), ("trades", "realized_pnl"),
        ("positions", "principal"), ("positions", "commission_paid"),
        ("positions", "realized_pnl"),
        ("price_alerts", "target_price"),
    ]
    try:
        with engine.begin() as conn:
            rows = conn.execute(text(
                "SELECT TABLE_NAME, COLUMN_NAME, IS_NULLABLE FROM information_schema.COLUMNS "
                "WHERE TABLE_SCHEMA = DATABASE() AND DATA_TYPE = 'float'"
            )).fetchall()
            floats = {(r[0], r[1]): r[2] for r in rows}
            migrated = 0
            for tbl, col in specs:
                if (tbl, col) not in floats:
                    continue
                null_sql = "NULL" if floats[(tbl, col)] == "YES" else "NOT NULL"
                conn.execute(text(f"ALTER TABLE `{tbl}` MODIFY COLUMN `{col}` DOUBLE {null_sql}"))
                migrated += 1
            if migrated:
                logger.info(f"金额精度迁移完成：{migrated} 列 FLOAT → DOUBLE")
    except Exception as exc:
        logger.warning(f"金额精度迁移跳过: {exc}")


def _migrate_columns() -> None:
    """轻量迁移：watchlist_items.group 列 + price_alerts 表（幂等，不阻塞启动）。"""
    import logging

    from sqlalchemy import inspect, text

    from app.core.database import engine

    logger = logging.getLogger(__name__)
    try:
        insp = inspect(engine)
        cols = {c["name"] for c in insp.get_columns("watchlist_items")}
        if "group" not in cols:
            with engine.begin() as conn:
                conn.execute(text("ALTER TABLE watchlist_items ADD COLUMN `group` VARCHAR(20) DEFAULT '默认'"))
            logger.info("迁移: watchlist_items.group 已添加")
        if "price_alerts" not in insp.get_table_names():
            with engine.begin() as conn:
                conn.execute(text("""
                    CREATE TABLE price_alerts (
                        id BIGINT PRIMARY KEY AUTO_INCREMENT,
                        user_id BIGINT NOT NULL,
                        product_id BIGINT NOT NULL,
                        direction VARCHAR(10) NOT NULL,
                        target_price FLOAT NOT NULL,
                        active BOOLEAN DEFAULT 1,
                        triggered_at DATETIME NULL,
                        created_at DATETIME DEFAULT CURRENT_TIMESTAMP
                    )
                """))
            logger.info("迁移: price_alerts 表已创建")
        tcols = {c["name"] for c in insp.get_columns("trades")}
        if "note" not in tcols:
            with engine.begin() as conn:
                conn.execute(text("ALTER TABLE trades ADD COLUMN note VARCHAR(200) NULL"))
            logger.info("迁移: trades.note 已添加（交易备注）")
        cols = {c["name"] for c in insp.get_columns("users")}
        if "balance" not in cols:
            with engine.begin() as conn:
                conn.execute(text("ALTER TABLE users ADD COLUMN balance DOUBLE DEFAULT 1000000"))
            logger.info("迁移: users.balance 已添加（初始100万）")
        if "kline_daily" not in insp.get_table_names():
            with engine.begin() as conn:
                conn.execute(text("""
                    CREATE TABLE kline_daily (
                        code VARCHAR(20) NOT NULL,
                        date DATE NOT NULL,
                        open DECIMAL(18,4), high DECIMAL(18,4), low DECIMAL(18,4), close DECIMAL(18,4),
                        volume DECIMAL(20,2),
                        PRIMARY KEY (code, date)
                    )
                """))
            logger.info("迁移: kline_daily 表已创建（K线历史落库，避免重复请求）")
    except Exception as exc:
        logger.warning("轻量迁移跳过: %s", exc)
