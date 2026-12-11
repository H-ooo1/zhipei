from functools import lru_cache
from pydantic_settings import BaseSettings


class Settings(BaseSettings):
    """配置：优先读环境变量，其次读 backend/.env"""

    app_name: str = "智配·投资者风险适配与模拟交易系统"
    # 业务费率常量（全局唯一口径，调费率只改这里）
    BROKER_FEE_MIN: float = 5.0        # 单笔佣金下限（元）
    TRANSFER_FEE_RATE: float = 0.00001  # 过户费率（双边，0.001%）
    STAMP_TAX_RATE: float = 0.0005      # 印花税率（仅卖出，0.05%）

    database_url: str = "mysql+pymysql://root:@localhost:3306/zhipei?charset=utf8mb4"
    llm_api_key: str = ""
    llm_base_url: str = "https://open.bigmodel.cn/api/paas/v4"
    llm_model: str = "glm-4-flash"  # 与 .env 保持一致；glm-4-flash 为非思考型免费档，稳定可用（glm-4.7-flash 高峰期常 429 且思考占配额）
    secret_key: str = ""  # JWT 签名密钥；空值时 security.py 自动用进程内随机密钥兜底（重启需重新登录）

    class Config:
        env_file = ".env"
        env_file_encoding = "utf-8"


@lru_cache
def get_settings() -> Settings:
    return Settings()
ACCOUNT_INITIAL_CASH = 1000000.0  # 模拟账户初始资金（全局唯一口径）


settings = Settings()
