@echo off
chcp 65001 >nul
cd /d %~dp0

if not exist web\dist\index.html (
  echo 前端未构建,先执行: cd web ^&^& npm run build
  pause
  exit /b 1
)
call .venv\Scripts\activate.bat

echo [1/2] PyInstaller 打包
pyinstaller --noconfirm --clean packaging\PixelGenerator.spec || goto :fail

echo [2/2] 生成便携 zip
if exist dist\PixelGenerator-portable.zip del /f dist\PixelGenerator-portable.zip
tar -a -c -C dist -f dist\PixelGenerator-portable.zip PixelGenerator || goto :fail

echo 完成: dist\PixelGenerator\ 与 dist\PixelGenerator-portable.zip
pause
exit /b 0

:fail
echo.
echo 构建失败,请把上方报错截图反馈
pause
exit /b 1
