-- ============================================================
-- 智配·投资者风险适配与模拟交易系统 - 数据库初始化脚本
-- 用法: mysql -u root -p < db/init.sql
-- ============================================================

CREATE DATABASE IF NOT EXISTS zhipei DEFAULT CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci;
USE zhipei;

SET NAMES utf8mb4;

-- 用户表
CREATE TABLE IF NOT EXISTS users (
  id            BIGINT AUTO_INCREMENT PRIMARY KEY,
  username      VARCHAR(50) NOT NULL UNIQUE,
  password_hash VARCHAR(128) NOT NULL,
  nickname      VARCHAR(50) NOT NULL DEFAULT '',
  is_reviewer   INT NOT NULL DEFAULT 0 COMMENT '1=管理端复核人员',
  balance       DECIMAL(18,2) NOT NULL DEFAULT 1000000 COMMENT '可用资金（模拟初始100万）',
  created_at    DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP
) ENGINE=InnoDB;

-- 风险测评记录（全量留痕）
CREATE TABLE IF NOT EXISTS risk_assessments (
  id          BIGINT AUTO_INCREMENT PRIMARY KEY,
  user_id     BIGINT NOT NULL,
  answers     JSON COMMENT '问卷原始作答',
  score       INT NOT NULL,
  risk_level  INT NOT NULL COMMENT '产品风险档 R1-R5（用户等级为 C1-C10 十级细分）',
  source      VARCHAR(20) NOT NULL DEFAULT 'questionnaire' COMMENT 'questionnaire/behavior',
  assessed_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
  INDEX idx_ra_user (user_id)
) ENGINE=InnoDB;

-- 可交易标的（模拟盘）
CREATE TABLE IF NOT EXISTS products (
  id                  BIGINT AUTO_INCREMENT PRIMARY KEY,
  code                VARCHAR(20) NOT NULL UNIQUE,
  name                VARCHAR(100) NOT NULL,
  product_type        VARCHAR(20) NOT NULL COMMENT 'stock/fund/bond_fund/money_fund',
  risk_level          INT NOT NULL COMMENT '1-5',
  commission_rate     DOUBLE NOT NULL DEFAULT 0.0003 COMMENT '佣金费率',
  management_fee_rate DOUBLE NOT NULL DEFAULT 0 COMMENT '年化管理费',
  latest_price        DOUBLE NOT NULL DEFAULT 1.0,
  updated_at          DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP
) ENGINE=InnoDB;

-- 模拟交易订单
CREATE TABLE IF NOT EXISTS orders (
  id         BIGINT AUTO_INCREMENT PRIMARY KEY,
  user_id    BIGINT NOT NULL,
  product_id BIGINT NOT NULL,
  direction  ENUM('buy','sell') NOT NULL,
  amount     DOUBLE NOT NULL,
  status     ENUM('blocked','pending_review','accepted','rejected','filled') NOT NULL DEFAULT 'accepted',
  created_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
  INDEX idx_o_user (user_id),
  INDEX idx_o_status (status)
) ENGINE=InnoDB;

-- 适配性检查快照（业务主轴留痕表）
CREATE TABLE IF NOT EXISTS adaptation_checks (
  id                 BIGINT AUTO_INCREMENT PRIMARY KEY,
  user_id            BIGINT NOT NULL,
  order_id           BIGINT NOT NULL,
  user_risk_level    INT NOT NULL,
  product_risk_level INT NOT NULL,
  decision           ENUM('allow','warn','block') NOT NULL,
  rule_id            VARCHAR(30) NOT NULL COMMENT '命中规则编号',
  reason_text        TEXT COMMENT '规则引擎判定依据',
  ai_explanation     TEXT COMMENT 'AI 个性化说明（空=降级）',
  ai_source          VARCHAR(20) NOT NULL DEFAULT 'none' COMMENT 'llm/offline_template/none',
  created_at         DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
  INDEX idx_ac_user (user_id),
  INDEX idx_ac_order (order_id),
  INDEX idx_ac_decision (decision)
) ENGINE=InnoDB;

-- 成交记录（含费用揭示字段）
CREATE TABLE IF NOT EXISTS trades (
  id         BIGINT AUTO_INCREMENT PRIMARY KEY,
  order_id   BIGINT NOT NULL,
  user_id    BIGINT NOT NULL,
  product_id BIGINT NOT NULL,
  quantity   DOUBLE NOT NULL COMMENT '成交份额',
  price      DOUBLE NOT NULL COMMENT '成交单价',
  amount     DOUBLE NOT NULL COMMENT '本金(不含费用)',
  note         VARCHAR(200) NULL COMMENT '交易备注',
  commission DOUBLE NOT NULL COMMENT '本次佣金',
  traded_at  DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
  INDEX idx_t_user (user_id),
  INDEX idx_t_order (order_id)
) ENGINE=InnoDB;

-- positions 防重（同用户同标的一行）：init.sql 阶段用独立索引名


-- 持仓（费用揭示核心表）
CREATE TABLE IF NOT EXISTS positions (
  id             BIGINT AUTO_INCREMENT PRIMARY KEY,
  user_id        BIGINT NOT NULL,
  product_id     BIGINT NOT NULL,
  quantity       DOUBLE NOT NULL DEFAULT 0 COMMENT '累计份额',
  principal      DOUBLE NOT NULL DEFAULT 0 COMMENT '累计本金(不含佣金)',
  commission_paid DOUBLE NOT NULL DEFAULT 0 COMMENT '累计佣金',
  first_bought_at DATETIME NULL COMMENT '首次买入时间(管理费按持有天数计提)',
  updated_at     DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
  INDEX idx_p_user (user_id),
  UNIQUE KEY uk_user_product (user_id, product_id)
) ENGINE=InnoDB;

-- 人工复核任务
CREATE TABLE IF NOT EXISTS review_tasks (
  id                  BIGINT AUTO_INCREMENT PRIMARY KEY,
  adaptation_check_id BIGINT NOT NULL,
  status              ENUM('pending','approved','rejected') NOT NULL DEFAULT 'pending',
  reviewer_id         BIGINT NOT NULL DEFAULT 0,
  reviewer_note       VARCHAR(500) NOT NULL DEFAULT '',
  reviewed_at         DATETIME NULL,
  INDEX idx_rt_status (status)
) ENGINE=InnoDB;

-- 审计日志
CREATE TABLE IF NOT EXISTS audit_logs (
  id         BIGINT AUTO_INCREMENT PRIMARY KEY,
  user_id    BIGINT NOT NULL,
  action     VARCHAR(50) NOT NULL,
  detail     JSON,
  created_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
  INDEX idx_al_user (user_id)
) ENGINE=InnoDB;

-- ============================================================
-- 初始化数据：演示账号 + 标的池
-- ============================================================

-- 演示账号（密码 demo123456，pbkdf2 真实哈希——与注册接口同算法）
INSERT INTO users (username, password_hash, nickname, is_reviewer, balance) VALUES
('demo_user',  'pbkdf2$100000$aaf638fb0d38db797566dd4ccf072a9c$7f2b6d1a5caa67c076acd3ec2c9bed06c22ac9488c10a8770ebad73df7013334', '演示用户', 0, 1000000)
ON DUPLICATE KEY UPDATE nickname=VALUES(nickname);

-- 标的池：货基/债基/宽基/行业/黄金/海外/股票 全品类 22 只
INSERT INTO products (code, name, product_type, risk_level, commission_rate, management_fee_rate, latest_price) VALUES
  ('511990', '华宝添益货币ETF', 'money_fund', 1, 0,       0.0028, 100.03),
  ('511880', '银华日利货币ETF', 'money_fund', 1, 0,       0.0028, 100.42),
  ('511010', '国债ETF',         'bond_fund', 2, 0.0001,  0.0015, 105.30),
  ('511260', '十年国债ETF',     'bond_fund', 2, 0.0001,  0.0015, 116.60),
  ('510300', '沪深300ETF',      'fund',      3, 0.0003,  0.005,  3.95),
  ('510500', '中证500ETF',      'fund',      3, 0.0003,  0.005,  6.15),
  ('518880', '黄金ETF',         'commodity', 3, 0.0005,  0.006,  6.88),
  ('159915', '创业板ETF',       'fund',      4, 0.0003,  0.005,  2.35),
  ('588000', '科创50ETF',       'fund',      4, 0.0003,  0.005,  1.08),
  ('512010', '医药ETF',         'fund',      4, 0.0003,  0.005,  0.52),
  ('515790', '光伏ETF',         'fund',      4, 0.0003,  0.005,  1.28),
  ('512480', '半导体ETF',       'fund',      4, 0.0003,  0.005,  2.01),
  ('512690', '酒ETF',           'fund',      4, 0.0003,  0.005,  0.88),
  ('512880', '证券ETF',         'fund',      4, 0.0003,  0.005,  1.05),
  ('513100', '纳指ETF',         'fund',      4, 0.0005,  0.008,  1.68),
  ('601318', '中国平安',        'stock',     4, 0.0003,  0,      48.60),
  ('000001', '平安银行',        'stock',     4, 0.0003,  0,      11.55),
  ('600519', '贵州茅台',        'stock',     5, 0.0003,  0,      1480.00),
  ('000858', '五粮液',          'stock',     5, 0.0003,  0,      126.80),
  ('300750', '宁德时代',        'stock',     5, 0.0003,  0,      196.40),
  ('688981', '中芯国际',        'stock',     5, 0.0003,  0,      88.50)
ON DUPLICATE KEY UPDATE name = VALUES(name);

-- 自选列表（风险画像按自选/搜索按需加载）
CREATE TABLE IF NOT EXISTS watchlist_items (
  id         BIGINT AUTO_INCREMENT PRIMARY KEY,
  user_id    BIGINT NOT NULL,
  product_id BIGINT NOT NULL,
  `group`    VARCHAR(20) NOT NULL DEFAULT '默认' COMMENT '分组：默认/稳健/激进/观察',
  created_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
  INDEX idx_w_user (user_id),
  UNIQUE KEY uk_user_product (user_id, product_id)
) ENGINE=InnoDB;


-- 价格预警（ORM: models.py PriceAlert）
CREATE TABLE IF NOT EXISTS price_alerts (
  id           BIGINT AUTO_INCREMENT PRIMARY KEY,
  user_id      BIGINT NOT NULL,
  product_id   BIGINT NOT NULL,
  direction    VARCHAR(10) NOT NULL COMMENT 'above=涨破 / below=跌破',
  target_price DECIMAL(18,4) NOT NULL,
  active       TINYINT NOT NULL DEFAULT 1 COMMENT '1=监控中 / 0=已触发',
  triggered_at DATETIME NULL COMMENT '首次触发时间（留痕）',
  created_at   DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
  INDEX idx_alert_user (user_id),
  UNIQUE KEY uk_alert_user_product (user_id, product_id)
) ENGINE=InnoDB;

-- 日K历史缓存（ORM: models.py KlineDaily）
CREATE TABLE IF NOT EXISTS kline_daily (
  id         BIGINT AUTO_INCREMENT PRIMARY KEY,
  code       VARCHAR(20) NOT NULL,
  date       DATE NOT NULL,
  open       DECIMAL(18,4),
  high       DECIMAL(18,4),
  low        DECIMAL(18,4),
  close      DECIMAL(18,4),
  volume     DECIMAL(20,2),
  INDEX idx_k_code (code, date),
  UNIQUE KEY uk_code_date (code, date)
) ENGINE=InnoDB;
