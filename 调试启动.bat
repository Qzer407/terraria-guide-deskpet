@echo off
chcp 65001 >nul
cd /d "%~dp0"
echo 正在启动李信桌宠（调试模式，关掉本窗口即结束程序）...
python main.py
echo.
echo 程序已退出，按任意键关闭窗口。
pause >nul
