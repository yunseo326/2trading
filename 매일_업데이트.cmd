@echo off
chcp 65001 >nul
setlocal
cd /d "%~dp0"
set "TRADING_PYTHON=C:\Users\SAMSUNG\miniconda3\envs\trading\python.exe"

if not exist "%TRADING_PYTHON%" (
  echo Python executable not found: %TRADING_PYTHON%
  goto :failed
)

echo Starting the ATR-based Best5 daily dashboard update.
"%TRADING_PYTHON%" daily_one_click.py
set "UPDATE_EXIT=%ERRORLEVEL%"
echo.
if not "%UPDATE_EXIT%"=="0" goto :failed

echo Update and GitHub Pages publishing completed successfully.
start "" "https://yunseo326.github.io/breakout-report/reports/best5-daily-dashboard.html"
goto :end

:failed
echo Update failed. Review the error output above.

:end
pause
endlocal
