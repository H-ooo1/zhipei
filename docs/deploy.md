# 部署指南（在线演示，任务书 +3 分项）

## 架构

```
浏览器 → frontend(nginx:80) → /api 反代 → backend(uvicorn:8000) → mysql:3306
```

## 前置条件

- 一台云服务器（阿里云/腾讯云学生机，2C4G 即可），已安装 Docker + Docker Compose
- 代码已推送到服务器（`git clone` 或 scp）

## 步骤

1. **准备环境变量**（项目根目录建 `.env.deploy`，不入库）：

```
MYSQL_ROOT_PASSWORD=改成随机密码
SECRET_KEY=python -c "import secrets; print(secrets.token_hex(32))" 的输出
LLM_API_KEY=你的智谱Key
LLM_BASE_URL=https://open.bigmodel.cn/api/paas/v4
LLM_MODEL=glm-5.3-flash
```

2. **一键启动**：

```bash
docker compose up -d --build
```

MySQL 容器首次启动会自动执行 `db/init.sql` 建库建表插种子数据。

3. **验证**：

```bash
curl http://服务器IP/api/health        # {"status":"ok",...}
浏览器打开 http://服务器IP/             # 前端页面
```

4. **初始化复核员**（注册一个演示账号后）：

```bash
docker exec -it zhipei-backend python -c "
from app.core.database import SessionLocal
from app.models import User
db = SessionLocal()
u = db.query(User).filter(User.username == '复核员用户名').first()
u.is_reviewer = 1
db.commit()
print('OK', u.username)
"
```

5. **更新上线**：

```bash
git pull && docker compose up -d --build
```

6. **数据重置**（评审前还原演示状态）：

```bash
docker exec -it zhipei-backend python ../db/reset_demo.py
# 或复制脚本进容器后执行
```

## 提交说明模板（写进作品提交）

> 在线演示地址：http://服务器IP/（测试账号：demo / ****，复核员账号：****）
> 部署方式：Docker Compose（MySQL 8.4 + FastAPI + Nginx），代码仓库：https://github.com/xxxx/zhipei

## 注意事项

- 服务器安全组放行 80 端口；**不要放行 3306/8000**
- `.env.deploy` 不入库（已加 .gitignore）
- AKShare 拉行情需服务器可出网；失败会自动降级为模拟行情，不影响演示
- 免费额度的大模型 Key 有速率限制，演示前确认余额
- 教师评审用的是真实域名/IP，建议绑定一个域名（可选）
