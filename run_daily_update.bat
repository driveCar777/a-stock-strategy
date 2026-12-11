@echo off
chcp 936 >nul
REM Daily market data update (run after market close)
setlocal
set ROOT=D:\DeepseekHarness\股票分析投资
set PY=C:\Users\Phoenix\.dsh\dsh-runtimes\dsh-primary-runtime\dependencies\python\python.exe
cd /d "%ROOT%"
set PYTHONIOENCODING=utf-8
if not exist "%ROOT%\runtime" mkdir "%ROOT%\runtime"
echo [%date% %time%] START daily update>>"%ROOT%\runtime\daily_update.log"
"%PY%" -X utf8 -m daily_data_updater all --lookback 30 --download>>"%ROOT%\runtime\daily_update.log" 2>&1
set RC=%ERRORLEVEL%
echo [%date% %time%] END rc=%RC%>>"%ROOT%\runtime\daily_update.log"
exit /b %RC%
