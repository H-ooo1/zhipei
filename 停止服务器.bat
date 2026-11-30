@echo off
chcp 65001 >nul
title 适投 RiskFit - 停止器

echo ============================================
echo   适投 RiskFit 服务器停止器
echo ============================================
echo.

REM 按端口精确查找进程并结束（不影响其他 python/node 程序）
echo [1/2] 停止后端 (端口 8000)...
for /f "tokens=5" %%a in ('netstat -ano ^| findstr :8000 ^| findstr LISTENING') do taskkill /F /PID %%a >nul 2>&1

echo [2/2] 停止前端 (端口 5173)...
for /f "tokens=5" %%a in ('netstat -ano ^| findstr :5173 ^| findstr LISTENING') do taskkill /F /PID %%a >nul 2>&1

echo.
echo ============================================
echo   已停止。两个服务窗口也可手动关闭。
echo ============================================
pause
