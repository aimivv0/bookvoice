@echo off
chcp 65001 >nul
cd /d "%~dp0"
title BookVoice - AI 书籍解读音频生成系统

echo ========================================
echo   BookVoice - AI 书籍解读音频生成系统
echo ========================================
echo.

REM 检查 Python 是否安装
python --version >nul 2>&1
if errorlevel 1 (
    echo [错误] 未检测到 Python，请先安装 Python 3.10+
    echo 下载地址: https://www.python.org/downloads/
    pause
    exit /b 1
)

REM 检查依赖是否安装
python -c "import uvicorn" >nul 2>&1
if errorlevel 1 (
    echo [提示] 首次运行，正在安装依赖...
    pip install -r requirements.txt
    if errorlevel 1 (
        echo [错误] 依赖安装失败
        pause
        exit /b 1
    )
)

REM 检查 .env 文件
if not exist ".env" (
    echo [提示] 未找到 .env 配置文件
    if exist ".env.example" (
        copy ".env.example" ".env" >nul
        echo [提示] 已创建 .env 文件，请编辑填写 API Key
        notepad ".env"
    )
)

REM 检查端口
echo [提示] 检查端口 8000...
powershell -NoProfile -Command "Get-NetTCPConnection -LocalPort 8000 -ErrorAction SilentlyContinue | ForEach-Object { Stop-Process -Id $_.OwningProcess -Force -ErrorAction SilentlyContinue }" >nul 2>&1

echo.
echo [启动] BookVoice 服务正在启动...
echo [地址] http://127.0.0.1:8000
echo.
echo [提示] 按 Ctrl+C 可停止服务
echo ========================================
echo.

REM 延迟打开浏览器
start "" cmd /c "ping -n 3 127.0.0.1 >nul && start http://127.0.0.1:8000"

REM 启动服务
python web.py
