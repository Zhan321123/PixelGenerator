@echo off
chcp 65001 >nul
setlocal
set CUDA_TAG=cu124
cd /d %~dp0

echo [1/3] 创建虚拟环境
if not exist .venv python -m venv .venv || goto :fail
call .venv\Scripts\activate.bat || goto :fail

echo [2/3] 安装 PyTorch (%CUDA_TAG%) 与后端依赖
python -m pip install --upgrade pip || goto :fail
pip install torch --index-url https://download.pytorch.org/whl/%CUDA_TAG% || goto :fail
pip install -r requirements.txt -r requirements-dev.txt || goto :fail

echo [3/3] 安装前端依赖
cd web && call npm install || goto :fail
cd ..

echo 完成
pause
exit /b 0

:fail
echo.
echo 安装失败,请把上方报错截图反馈
pause
exit /b 1
