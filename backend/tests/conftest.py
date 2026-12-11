"""pytest 公共夹具：独立测试库 zhipei_test，不污染演示数据。"""

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, text
from sqlalchemy.orm import sessionmaker

from app.core.config import get_settings
from app.core.database import Base, get_db
from app.main import app


def _test_db_url() -> str:
    return get_settings().database_url.replace("/zhipei?", "/zhipei_test?")


@pytest.fixture(autouse=True)
def _no_external_sources(monkeypatch):
    """测试禁用全部外部行情源（离线降级），套件脱离网络依赖、秒级完成。"""
    from app.services import quant

    monkeypatch.setattr(quant, "tx_kline_bars", lambda *a, **k: None)
    monkeypatch.setattr(quant, "tx_quotes", lambda *a, **k: {})
    monkeypatch.setattr(quant, "tx_stock_minutes", lambda *a, **k: None)
    monkeypatch.setattr(quant, "sina_daily_kline", lambda *a, **k: None)
    monkeypatch.setattr(quant, "sina_minutes", lambda *a, **k: None)
    monkeypatch.setattr(quant, "sina_sectors", lambda *a, **k: {"available": False, "all": []})
    monkeypatch.setattr(quant, "_kline_db_read", lambda *a, **k: None)
    monkeypatch.setattr(quant, "_kline_db_upsert", lambda *a, **k: None)
    monkeypatch.setattr(quant, "_kline_daily", lambda *a, **k: None)
    monkeypatch.setattr(quant, "_kline_minute", lambda *a, **k: None)
    monkeypatch.setattr(quant, "bs_daily_kline", lambda *a, **k: None)
    monkeypatch.setattr(quant, "sync_kline_increments", lambda *a, **k: -1)
    monkeypatch.setattr(quant, "start_price_refresher", lambda *a, **k: None)


@pytest.fixture(autouse=True)
def _no_llm(monkeypatch):
    """测试中禁用大模型调用（走离线模板降级），套件提速且不消耗额度。"""
    from app.core.config import get_settings

    monkeypatch.setenv("LLM_API_KEY", "")
    get_settings.cache_clear()
    yield
    get_settings.cache_clear()


@pytest.fixture(scope="session")
def test_engine():
    url = _test_db_url()
    # 建库（root 有权限）
    admin_url = url.rsplit("/", 1)[0]
    admin = create_engine(admin_url, isolation_level="AUTOCOMMIT")
    with admin.connect() as conn:
        conn.execute(text("CREATE DATABASE IF NOT EXISTS zhipei_test CHARACTER SET utf8mb4"))
    admin.dispose()

    engine = create_engine(url, pool_pre_ping=True)
    Base.metadata.drop_all(engine)
    Base.metadata.create_all(engine)

    # 全局切库：startup 迁移、后台任务、以及在 client fixture 外新建的 TestClient，
    # 都必须在测试库上执行——否则会像历史事故那样把测试账号写进主库 zhipei。
    import app.core.database as _dbmod
    _orig_engine, _orig_session = _dbmod.engine, _dbmod.SessionLocal
    _dbmod.engine = engine
    _dbmod.SessionLocal = sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)
    try:
        from app.services import quant as _quant
        if hasattr(_quant, "SessionLocal"):  # quant 顶部是 from-import 绑定，需一并替换
            _quant.SessionLocal = _dbmod.SessionLocal
    except Exception:
        pass
    try:
        yield engine
    finally:
        _dbmod.engine, _dbmod.SessionLocal = _orig_engine, _orig_session
        engine.dispose()


@pytest.fixture
def db_session(test_engine):
    TestingSession = sessionmaker(bind=test_engine, expire_on_commit=False)
    session = TestingSession()
    yield session
    session.rollback()
    session.close()


@pytest.fixture
def client(db_session):
    def override_get_db():
        yield db_session

    app.dependency_overrides[get_db] = override_get_db
    with TestClient(app) as c:
        yield c
    app.dependency_overrides.clear()


@pytest.fixture
def user_token(client):
    """注册一个普通用户并返回 (token, headers)。"""
    import uuid

    username = f"u{uuid.uuid4().hex[:8]}"
    resp = client.post("/api/auth/register", json={"username": username, "password": "test123456"})
    assert resp.status_code == 200
    token = resp.json()["token"]
    return token, {"Authorization": f"Bearer {token}"}


@pytest.fixture
def seed_products(db_session):
    from app.models import Product

    rows = [
        Product(code="T1", name="测试货币基金", product_type="money_fund", risk_level=1,
                commission_rate=0, management_fee_rate=0.002, latest_price=100, curated=1),
        Product(code="T3", name="测试混合基金", product_type="fund", risk_level=3,
                commission_rate=0.0003, management_fee_rate=0.005, latest_price=2, curated=1),
        Product(code="T5", name="测试高波动股票", product_type="stock", risk_level=5,
                commission_rate=0.0003, management_fee_rate=0, latest_price=50, curated=1),
    ]
    # 幂等：已存在则复用（db_session 提交后的数据跨用例保留）
    result = {}
    for p in rows:
        existing = db_session.query(Product).filter(Product.code == p.code).first()
        if existing:
            result[existing.risk_level] = existing.id
        else:
            db_session.add(p)
            db_session.flush()
            result[p.risk_level] = p.id
    db_session.commit()
    return result
