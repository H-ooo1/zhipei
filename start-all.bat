@echo off
REM ===== 直面项目服务一键启动（后端8000 + 前端5173） =====
cd /d "C:/Users/huhan/WorkBuddy/2026-11-07-14-48-24/zhipei/backend"
start "zhipie-backend" /min "C:/Users/huhan/.conda/envs/fintech/python.exe" -m uvicorn app.main:app --port 8000

cd /d "C:/Users/huhan/WorkBuddy/2026-11-07-14-48-24/zhipei/frontend"
start "zhipie-frontend" /min "C:/Users/huhan/.workbuddy/binaries/node/versions/22.23.4-6/node.exe" node_modules/vite/bin/vite.js --port 5173

echo 服务已启动（后端8000 / 前端5173）
