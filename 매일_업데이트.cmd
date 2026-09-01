@echo off
chcp 65001 >nul
cd /d C:\Users\SAMSUNG\2trading
C:\Users\SAMSUNG\miniconda3\envs\trading\python.exe daily_one_click.py
echo.
if errorlevel 1 (echo 업데이트 실패 - 위 오류를 확인하세요.) else (echo 업데이트와 GitHub Pages 발행 완료. & start "" "https://yunseo326.github.io/breakout-report/reports/best5-daily-dashboard.html")
pause
