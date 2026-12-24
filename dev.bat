@echo off
chcp 65001 >nul
cd /d %~dp0
start "backend" cmd /k ".venv\Scripts\activate && uvicorn server.main:app --reload --host 127.0.0.1 --port 8000"
start "frontend" cmd /k "cd web && npm run dev"
