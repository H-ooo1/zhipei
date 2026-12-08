"""A股全池同步服务：AKShare 拉全市场股票列表 → 写入 products 表。

- 全量股票 ~5400 只，product_type='stock'，curated=0（精选池之外）
- 风险定档规则（教育用途的简化规则，答辩可讲）：
    主板（60/00 开头）→ R4
    创业板（30 开头）、科创板（688/689）、北交所（8/4 开头）→ R5
    名称含 ST → R5（风险警示）
- 幂等：已存在 code 跳过（不覆盖精选池的手工定价）
"""

import logging

logger = logging.getLogger(__name__)


def _risk_level_of(code: str, name: str) -> int:
    if "ST" in name.upper() or "退" in name:
        return 5
    if code.startswith(("688", "689", "30")) or code.startswith(("8", "4")):
        return 5
    return 4


def fetch_all_stocks() -> list[dict] | None:
    """拉取全市场 A 股实时列表（代码/名称/最新价）；失败返回 None。"""
    try:
        import akshare as ak

        df = ak.stock_zh_a_spot_em()
        rows = []
        for _, r in df.iterrows():
            code = str(r["代码"])
            name = str(r["名称"]).replace(" ", "").replace("　", "")  # 源头清洗：名称去空格（防御"金 螳 螂"类脏数据）
            price = float(r["最新价"]) if r["最新价"] == r["最新价"] else None  # NaN 过滤
            if price is None or price <= 0:
                continue
            rows.append({"code": code, "name": name, "price": price})
        return rows if rows else None
    except Exception as exc:
        logger.warning("A股全池拉取失败: %s", exc)
        return None


def sync_stocks(db) -> dict:
    """同步全市场股票到 products 表（幂等）。返回统计。"""
    from app.models import Product

    rows = fetch_all_stocks()
    if rows is None:
        return {"ok": False, "message": "行情源不可用，稍后再试"}

    existing = {c for (c,) in db.query(Product.code).all()}
    to_add = []
    for r in rows:
        if r["code"] in existing:
            continue
        to_add.append(Product(
            code=r["code"], name=r["name"], product_type="stock",
            risk_level=_risk_level_of(r["code"], r["name"]),
            commission_rate=0.0003, management_fee_rate=0,
            latest_price=r["price"], curated=0,
        ))
        existing.add(r["code"])
        if len(to_add) >= 200:  # 分批防内存/超长事务
            db.add_all(to_add)
            db.commit()
            to_add = []
    if to_add:
        db.add_all(to_add)
    db.commit()
    total = db.query(Product).count()
    return {"ok": True, "total": total}
