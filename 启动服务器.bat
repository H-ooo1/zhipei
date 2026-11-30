@echo off
chcp 65001 >nul
title 适投 RiskFit - 启动器

echo ============================================
echo   适投 RiskFit 服务器启动器
echo ============================================
echo.

REM 后端：fintech conda 环境的 python 直接跑 uvicorn（端口 8000）
echo [1/2] 启动后端 (端口 8000)...
cd /d "%~dp0backend"
start "RiskFit-Backend" cmd /k "C:\Users\huhan\.conda\envs\fintech\python.exe -m uvicorn app.main:app --port 8000"

REM 前端：npm dev（端口 5173）
echo [2/2] 启动前端 (端口 5173)...
cd /d "%~dp0frontend"
start "RiskFit-Frontend" cmd /k "npm run dev"

REM 等服务就绪后自动打开浏览器
echo 等待服务就绪（约 10 秒）...
timeout /t 10 /nobreak >nul
start http://localhost:5173

echo.
echo ============================================
echo   启动完成！
echo   前端: http://localhost:5173
echo   后端: http://127.0.0.1:8000/api/health
echo.
echo   两个黑色窗口是服务进程，最小化即可
echo   （关闭它们 = 停止服务器）
echo ============================================
pause
