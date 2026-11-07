# 智配 · 投资者风险适配与模拟交易系统

金融科技课程设计大作业 | 参考赛道：工行杯方向 8「财富管理服务——风险适配与投资者教育模拟系统」

**业务主轴**：风险测评 → 适配性检查（规则引擎）→ 拦截/警示/放行 → AI 个性化解释 → 留痕 → 人工复核。
模拟交易是适配规则的试验场，量化分析为增强项。

## 技术栈

- 后端：Python 3.12 + FastAPI + SQLAlchemy + MySQL 8
- 前端：Vue 3 + Vite（用户端小程序后续基于同一套 API）
- AI：大模型 API（DeepSeek 兼容接口）生成个性化适配说明；规则引擎负责决策，AI 不参与拦截判定

## 目录结构

```
zhipei/
├── backend/          # FastAPI 后端
│   ├── app/
│   │   ├── core/     # 配置、数据库连接
│   │   ├── api/      # 路由
│   │   ├── services/ # 适配规则引擎（业务主轴）
│   │   └── models.py # ORM 模型
│   ├── requirements.txt
│   └── .env.example
├── db/
│   └── init.sql      # 建库脚本 + 初始化数据
└── frontend/         # Vue 3 前端
```

## 环境搭建（首次）

```bash
# 1. Python 环境
conda create -n fintech python=3.12 -y
conda activate fintech

# 2. 后端依赖
cd backend
pip install -r requirements.txt

# 3. 配置
cp .env.example .env   # 填入 MySQL root 密码和大模型 API Key

# 4. 数据库初始化（在项目根目录执行，输入 root 密码）
mysql -u root -p < db/init.sql

# 5. 启动后端
uvicorn app.main:app --reload --port 8000
# 文档地址: http://localhost:8000/docs

# 6. 前端（新开终端）
cd frontend
npm install
npm run dev
# 地址: http://localhost:5173
```

## 团队信息

- 成员：（待填）

## 第三方来源与许可

- 行情数据：[AKShare](https://github.com/akfamily/akshare)（MIT License），公开历史行情，仅用于模拟盘
- 数据库：MySQL Community Server（GPL）
- 本作品不接入真实资金交易，仅使用模拟数据
