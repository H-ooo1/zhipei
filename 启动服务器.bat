@echo off
title RiskFit Server Launcher
echo ============================================
echo   RiskFit Server Starting...
echo ============================================
echo [1/2] Backend (port 8000)...
cd /d "C:\Users\huhan\WorkBuddy\2026-11-07-14-48-24\zhipei\backend"
start "RiskFit-Backend" cmd /k "C:\Users\huhan\.conda\envs\fintech\python.exe -m uvicorn app.main:app --port 8000"
echo [2/2] Frontend (port 5173)...
cd /d "C:\Users\huhan\WorkBuddy\2026-11-07-14-48-24\zhipei\frontend"
start "RiskFit-Frontend" cmd /k "npm run dev"
echo Waiting 10s for services...
timeout /t 10 /nobreak >nul
start http://localhost:5173
echo.
echo Done! Frontend: http://localhost:5173
echo Minimize the two black windows (closing them = stop server)
echo ============================================
pause
