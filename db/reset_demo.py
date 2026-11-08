"""演示数据重置：清空交易/测评/复核痕迹，保留账号与标的池。

用途：答辩/评审前一键还原干净演示状态。
用法：python db/reset_demo.py（在项目根目录执行；--keep-users 保留账号，默认保留）
可选参数 --keep-users 同时清空注册账号（仅保留标的池）。
"""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent / "backend"))

from sqlalchemy import text

from app.core.database import SessionLocal

TABLES_IN_ORDER = [
    "audit_logs",
    "review_tasks",
    "adaptation_checks",
    "trades",
    "positions",
    "orders",
    "risk_assessments",
]


def reset(keep_users: bool = True) -> None:
    db = SessionLocal()
    try:
        for table in TABLES_IN_ORDER:
            db.execute(text(f"TRUNCATE TABLE {table}"))
        if not keep_users:
            db.execute(text("TRUNCATE TABLE users"))
        db.commit()
        print("已重置:", ", ".join(TABLES_IN_ORDER), "(users 保留)" if keep_users else "(users 已清空)")
        print("标的池与费率数据未动。")
    finally:
        db.close()


if __name__ == "__main__":
    reset(keep_users="--keep-users" not in sys.argv)
