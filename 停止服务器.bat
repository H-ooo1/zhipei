@echo off
title RiskFit Server Stopper
echo ============================================
echo   RiskFit Server Stopping...
echo ============================================
echo [1/2] Backend (port 8000)...
for /f "tokens=5" %%a in ('netstat -ano ^| findstr :8000 ^| findstr LISTENING') do taskkill /F /PID %%a >nul 2>&1
echo [2/2] Frontend (port 5173)...
for /f "tokens=5" %%a in ('netstat -ano ^| findstr :5173 ^| findstr LISTENING') do taskkill /F /PID %%a >nul 2>&1
echo.
echo Stopped. You can also close the two black windows.
echo ============================================
pause
