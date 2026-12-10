"""演示数据重置：清空交易/测评/复核痕迹，保留账号与标的池。

用途：答辩/评审前一键还原干净演示状态。
用法：python db/reset_demo.py（在项目根目录执行；--keep-users 保留账号，默认保留）
可选参数 --keep-users 同时清空注册账号（仅保留标的池）。
"""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent / "backend"))

from sqlalchemy import text

import os

from app.core.database import SessionLocal

TABLES_IN_ORDER = [
    "audit_logs",
    "review_tasks",
    "adaptation_checks",
    "trades",
    "positions",
    "orders",
    "price_alerts",
    "watchlist_items",
    "risk_assessments",
]

_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))  # db/ → 项目根
AI_CACHE_FILES = [
    os.path.join(_ROOT, "backend", "data", "ai_reading_cache.json"),
    os.path.join(_ROOT, "backend", "data", "ai_report_cache.json"),
    os.path.join(_ROOT, "backend", "data", "sell_review_cache.json"),
    os.path.join(_ROOT, "backend", "data", "ai_kline_cache.json"),
    os.path.join(_ROOT, "backend", "data", "market_tabs_cache.json"),
    os.path.join(_ROOT, "backend", "data", "sector_flow_snapshot.json"),
    os.path.join(_ROOT, "backend", "data", "monitor_cache.json"),
]


def reset(keep_users: bool = True) -> None:
    db = SessionLocal()
    try:
        for table in TABLES_IN_ORDER:
            db.execute(text(f"TRUNCATE TABLE {table}"))
        if not keep_users:
            db.execute(text("TRUNCATE TABLE users"))
        db.commit()
        # AI/行情缓存文件一并清理（干净演示状态：不留旧结论）——按清单+通配兜底
        import glob as _glob
        import os as _os
        _cleared = set()
        for f in AI_CACHE_FILES:
            if _os.path.exists(f):
                _os.remove(f)
                _cleared.add(f)
        for f in _glob.glob(os.path.join(_ROOT, "backend", "data", "*.json")):
            if f not in _cleared and _os.path.basename(f) != "products_meta.json":
                _os.remove(f)
                _cleared.add(f)
        if _cleared:
            print(f"已清理缓存文件 {len(_cleared)} 个")
        print("已重置:", ", ".join(TABLES_IN_ORDER), "(users 保留)" if keep_users else "(users 已清空)")
        print("标的池与费率数据未动。")
    finally:
        db.close()


if __name__ == "__main__":
    reset(keep_users="--keep-users" not in sys.argv)
