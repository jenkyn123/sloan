@echo off
chcp 65001 >nul
title 课拍智记
cd /d "%~dp0"

if not exist ".venv\Scripts\python.exe" (
    echo [1/3] 首次运行，正在创建虚拟环境...
    python -m venv .venv
    if errorlevel 1 (
        echo [x] 未找到 Python，请先安装 Python 3.10+ 并勾选 Add to PATH
        pause
        exit /b 1
    )
    echo [2/3] 正在安装依赖，约需 1-2 分钟...
    ".venv\Scripts\python.exe" -m pip install -q --upgrade pip
    ".venv\Scripts\python.exe" -m pip install -q -r requirements.txt
)

echo [3/3] 启动服务...
".venv\Scripts\python.exe" run.py --host 0.0.0.0
pause
