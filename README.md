# 适投 · 投资者风险适配与模拟交易系统

金融科技课程设计大作业 | 参考赛道：工行杯方向 8「财富管理服务——风险适配与投资者教育模拟系统」

**业务主轴**：风险测评 → 适配性检查（规则引擎）→ 拦截/警示/放行 → AI 个性化解释 → 留痕 → 人工复核。
模拟交易是适配规则的试验场，量化分析为增强项。

## 技术栈

- 后端：Python 3.12 + FastAPI + SQLAlchemy + MySQL 8
- 前端：Vue 3 + Vite（用户端小程序后续基于同一套 API）
- AI：智谱 glm-4-flash（免费额度）生成个性化适配说明；规则引擎负责决策，AI 不参与拦截判定
- 分类模型：仓库不含模型二进制（model.pkl 被 gitignore）——clone 后先运行 `python ml/train.py` 重新生成（500 模拟样本，约 10 秒）

## 目录结构

```
zhipei/
├── backend/          # FastAPI 后端
│   ├── app/
│   │   ├── core/     # 配置、数据库、安全（PBKDF2 + JWT）
│   │   ├── api/      # 路由（认证/业务/管理端/模型）
│   │   ├── services/ # 规则引擎★ / AI解释 / 分类模型 / 量化画像
│   │   └── models.py # ORM 模型（12 张表）
│   ├── ml/           # 风险分类模型（训练脚本 + 产物）
│   ├── tests/        # pytest 测试套件（67 条，独立 zhipei_test 库）
│   ├── requirements.txt
│   └── .env.example
├── db/
│   ├── init.sql      # 建库脚本 + 初始化数据
│   ├── reset_demo.py # 演示数据一键重置（保留账号与标的池）
│   └── seed_demo.py  # 演示数据一键生成（6 个画像用户，可重复执行）
├── docs/
│   ├── diagrams/     # 四类图：上下文图 / 架构图 / ER图 / 时序图（SVG）
│   ├── test-cases.md # 测试用例清单（43 条 + 缺陷记录）
│   └── demo-script.md# 演示视频分镜脚本（5-8 分钟）
└── frontend/         # Vue 3 前端（用户端 + 管理端）
```

## 当前功能清单

- 用户认证（注册/登录，JWT，RBAC 复核员）
- 风险测评（问卷计分 + 随机森林模型预测，500 样本，准确率 57.6%，含错分方向分析）
- 适配性检查主轴：放行 / 超一级警示 / 超两级拦截转人工复核，全程快照留痕
- AI 个性化解释（智谱 GLM，不可用时降级离线模板并标注来源）
- 模拟交易（买入+卖出平仓，实现盈亏）与费用揭示（佣金，含费/不含费盈亏对比）
- 资产总览仪表盘（市值/浮动盈亏/已实现盈亏/累计佣金）
- 审计日志（注册/登录/测评/买卖/复核全动作留痕，管理端可查）
- 持仓页 + 产品风险画像（AKShare 真实行情：年化/波动/回撤/夏普 + 走势迷你图，降级模拟行情）
- Web 管理端：人工复核队列、处置留痕、审计回放
- 测试：pytest 67 条（规则矩阵/边界值/安全/异常路径/费用恒等式/复核成交闭环），`cd backend && python -m pytest tests/ -v`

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

- 成员与分工：【待填：姓名（负责模块）】，1—3 人；技术文档 §12.4 有分工表模板
- 演示账号：`demo_hu`（复核员）、`demo_chen/liu/wang/zhao/sun/fang`，密码均 `demo123456`
- 演示数据：`python db/seed_demo.py` 一键生成；`python db/reset_demo.py` 一键重置

## 技术文档与演示材料

- 技术文档：`docs/技术文档（大作业）.pdf`（22 页；DOCX 源文件同目录，含 4 张设计图 + 10 张界面截图）
- 演示脚本：`docs/demo-script.md`（5—8 分钟分镜，含异常/风险场景）
- 测试用例：`docs/test-cases.md`；调研记录：`docs/survey.md`
- 部署说明：`docs/deploy.md`；现场演示账号与重置脚本见上

## 已知问题

- 金额列历史上为 MySQL FLOAT（单精度），已通过启动迁移自动升级为 DOUBLE，旧库首次启动会自愈
- AI 依赖外部服务，模型限流时自动降级为规则模板，界面标注来源，可点重试
- 行情依赖 AKShare，网络不可用时降级为模拟行情（界面已标注）
- 风险分类模型为 500 条模拟样本训练，准确率 57.6%，仅作教学演示，不构成投资建议
- 前端为桌面优先布局，未做移动端窄屏适配

## 第三方来源与许可

- 行情数据：[AKShare](https://github.com/akfamily/akshare)（MIT License），公开历史行情，仅用于模拟盘
- 数据库：MySQL Community Server（GPL）
- 本作品不接入真实资金交易，仅使用模拟数据
