from datetime import datetime

from sqlalchemy import UniqueConstraint, Boolean, Date, BigInteger, DateTime, Double, Enum, Float, Integer, JSON, String, Text, func
from sqlalchemy.orm import Mapped, mapped_column

from app.core.database import Base

# 风险等级统一用 1-5 整数：
# 1=保守型R1 2=稳健型R2 3=平衡型R3 4=成长型R4 5=激进型R5
RISK_LEVELS = ("R1", "R2", "R3", "R4", "R5")

# 用户 10 级细分等级的类型描述（C1-C10）
USER_LEVEL_TYPES = ("极保守", "保守", "偏稳健", "稳健", "稳中求进",
                    "平衡", "偏成长", "成长", "偏激进", "激进")


def risk_label(level: int) -> str:
    return RISK_LEVELS[level - 1] if 1 <= level <= 5 else "未知"


def user_level_label(level: int) -> str:
    """用户细分等级标签，如 C7·偏成长。"""
    if 1 <= level <= 10:
        return f"C{level}·{USER_LEVEL_TYPES[level - 1]}"
    return f"C{level}"


class User(Base):
    __tablename__ = "users"

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    username: Mapped[str] = mapped_column(String(50), unique=True, index=True)
    password_hash: Mapped[str] = mapped_column(String(128))
    nickname: Mapped[str] = mapped_column(String(50), default="")
    is_reviewer: Mapped[int] = mapped_column(Integer, default=0)  # 1=管理端复核人员
    balance: Mapped[float] = mapped_column(Double, default=1000000.0)  # 模拟账户现金（初始100万）
    created_at: Mapped[datetime] = mapped_column(DateTime, server_default=func.now())


class RiskAssessment(Base):
    """风险测评记录（问卷提交 → 等级结果，全量留痕）"""

    __tablename__ = "risk_assessments"

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    user_id: Mapped[int] = mapped_column(BigInteger, index=True)
    answers: Mapped[dict] = mapped_column(JSON)  # 问卷原始作答
    score: Mapped[int] = mapped_column(Integer)  # 测评得分
    risk_level: Mapped[int] = mapped_column(Integer)  # 1-5
    source: Mapped[str] = mapped_column(String(20), default="questionnaire")  # questionnaire / behavior
    assessed_at: Mapped[datetime] = mapped_column(DateTime, server_default=func.now())


class Product(Base):
    """可交易标的（模拟盘）"""

    __tablename__ = "products"

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    code: Mapped[str] = mapped_column(String(20), unique=True)  # 如 000001 / 510300
    name: Mapped[str] = mapped_column(String(100))
    product_type: Mapped[str] = mapped_column(String(20))  # stock / fund / bond_fund / money_fund / commodity
    risk_level: Mapped[int] = mapped_column(Integer)  # 1-5
    commission_rate: Mapped[float] = mapped_column(Float, default=0.0003)  # 佣金费率
    management_fee_rate: Mapped[float] = mapped_column(Float, default=0.0)  # 年化管理费
    latest_price: Mapped[float] = mapped_column(Double, default=1.0)
    curated: Mapped[int] = mapped_column(Integer, default=0)  # 1=精选池（默认展示/量化画像），0=A股全池
    updated_at: Mapped[datetime] = mapped_column(DateTime, server_default=func.now(), onupdate=func.now())


class Order(Base):
    """模拟交易订单"""

    __tablename__ = "orders"

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    user_id: Mapped[int] = mapped_column(BigInteger, index=True)
    product_id: Mapped[int] = mapped_column(BigInteger, index=True)
    direction: Mapped[str] = mapped_column(Enum("buy", "sell"))
    amount: Mapped[float] = mapped_column(Double)  # 申报金额
    status: Mapped[str] = mapped_column(
        Enum("blocked", "pending_review", "accepted", "rejected", "filled"),
        default="accepted",
        index=True,
    )  # blocked=适配拦截 pending_review=待人工复核
    created_at: Mapped[datetime] = mapped_column(DateTime, server_default=func.now())


class AdaptationCheck(Base):
    """适配性检查快照（业务主轴留痕表：下单瞬间的完整判定证据）"""

    __tablename__ = "adaptation_checks"

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    user_id: Mapped[int] = mapped_column(BigInteger, index=True)
    order_id: Mapped[int] = mapped_column(BigInteger, index=True)
    user_risk_level: Mapped[int] = mapped_column(Integer)  # 用户当时风险等级
    product_risk_level: Mapped[int] = mapped_column(Integer)  # 产品当时风险等级
    decision: Mapped[str] = mapped_column(Enum("allow", "warn", "block"), index=True)
    rule_id: Mapped[str] = mapped_column(String(30))  # 命中规则编号，如 R-MATCH-01
    reason_text: Mapped[str] = mapped_column(Text)  # 规则引擎给出的判定依据
    ai_explanation: Mapped[str] = mapped_column(Text, default="")  # AI 生成的个性化说明（可为空=降级）
    ai_source: Mapped[str] = mapped_column(String(20), default="none")  # llm / offline_template / none
    created_at: Mapped[datetime] = mapped_column(DateTime, server_default=func.now())


class Trade(Base):
    """成交记录（模拟盘买入成交，含费用揭示字段）"""

    __tablename__ = "trades"

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    order_id: Mapped[int] = mapped_column(BigInteger, index=True)
    user_id: Mapped[int] = mapped_column(BigInteger, index=True)
    product_id: Mapped[int] = mapped_column(BigInteger, index=True)
    direction: Mapped[str] = mapped_column(String(10), default="buy")  # buy / sell
    quantity: Mapped[float] = mapped_column(Float)  # 成交份额
    price: Mapped[float] = mapped_column(Double)  # 成交单价
    amount: Mapped[float] = mapped_column(Double)  # 本金（不含费，卖出时为卖出市值）
    commission: Mapped[float] = mapped_column(Double)  # 本次佣金
    realized_pnl: Mapped[float] = mapped_column(Double, default=0.0)  # 卖出实现的盈亏（含卖出佣金）
    note: Mapped[str | None] = mapped_column(String(200), nullable=True)  # 交易备注（决策日志）
    traded_at: Mapped[datetime] = mapped_column(DateTime, server_default=func.now())


class Position(Base):
    """持仓（费用揭示核心表：本金/佣金/份额分开记，前端算含费与不含费盈亏对比）"""

    __tablename__ = "positions"

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    user_id: Mapped[int] = mapped_column(BigInteger, index=True)
    product_id: Mapped[int] = mapped_column(BigInteger, index=True)
    quantity: Mapped[float] = mapped_column(Float, default=0)  # 累计份额
    principal: Mapped[float] = mapped_column(Double, default=0)  # 累计本金（不含佣金）
    commission_paid: Mapped[float] = mapped_column(Double, default=0)  # 累计佣金
    realized_pnl: Mapped[float] = mapped_column(Double, default=0)  # 累计已实现盈亏（含卖出佣金）
    first_bought_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)  # 首次买入时间（管理费按持有天数计提）
    updated_at: Mapped[datetime] = mapped_column(DateTime, server_default=func.now(), onupdate=func.now())


    __table_args__ = (UniqueConstraint("user_id", "product_id", name="uk_pos_user_product"),)

class ReviewTask(Base):
    """人工复核任务（管理端处理队列）"""

    __tablename__ = "review_tasks"

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    adaptation_check_id: Mapped[int] = mapped_column(BigInteger, index=True)
    status: Mapped[str] = mapped_column(
        Enum("pending", "approved", "rejected"), default="pending", index=True
    )
    reviewer_id: Mapped[int] = mapped_column(BigInteger, default=0)
    reviewer_note: Mapped[str] = mapped_column(String(500), default="")
    reviewed_at: Mapped[datetime] = mapped_column(DateTime, nullable=True)


class WatchlistItem(Base):
    """自选列表（用户 ↔ 标的，风险画像按自选/搜索按需加载）"""

    __tablename__ = "watchlist_items"

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    user_id: Mapped[int] = mapped_column(BigInteger, index=True)
    product_id: Mapped[int] = mapped_column(BigInteger, index=True)
    group: Mapped[str] = mapped_column(String(20), default="默认")  # 分组：默认/稳健/激进/观察
    created_at: Mapped[datetime] = mapped_column(DateTime, server_default=func.now())


    __table_args__ = (UniqueConstraint("user_id", "product_id", name="uk_wl_user_product"),)

class PriceAlert(Base):
    """价格预警（自选标的目标价提醒）"""

    __tablename__ = "price_alerts"

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    user_id: Mapped[int] = mapped_column(BigInteger, index=True)
    product_id: Mapped[int] = mapped_column(BigInteger, index=True)
    direction: Mapped[str] = mapped_column(Enum("above", "below"))  # above=涨破目标 / below=跌破目标
    target_price: Mapped[float] = mapped_column(Double)
    active: Mapped[bool] = mapped_column(Boolean, default=True)
    triggered_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, server_default=func.now())


    __table_args__ = (UniqueConstraint("user_id", "product_id", name="uk_alert_user_product"),)

class AuditLog(Base):
    """审计日志"""

    __tablename__ = "audit_logs"

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    user_id: Mapped[int] = mapped_column(BigInteger, index=True)
    action: Mapped[str] = mapped_column(String(50))  # login / submit_assessment / place_order / review ...
    detail: Mapped[dict] = mapped_column(JSON, default=dict)
    created_at: Mapped[datetime] = mapped_column(DateTime, server_default=func.now())


class KlineDaily(Base):
    """日K历史缓存（复合主键 code+date，与 init.sql/迁移一致）"""
    __tablename__ = "kline_daily"
    code: Mapped[str] = mapped_column(String(20), primary_key=True)
    date: Mapped[str] = mapped_column(Date, primary_key=True)
    open: Mapped[float | None] = mapped_column(Float)
    high: Mapped[float | None] = mapped_column(Float)
    low: Mapped[float | None] = mapped_column(Float)
    close: Mapped[float | None] = mapped_column(Float)
    volume: Mapped[float | None] = mapped_column(Float)