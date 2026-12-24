@echo off
chcp 65001 >nul
cd /d %~dp0
if not exist web\dist\index.html (
  echo 前端未构建,先执行: cd web ^&^& npm run build
  pause
  exit /b 1
)
call .venv\Scripts\activate.bat
python -m server.desktop
pause
