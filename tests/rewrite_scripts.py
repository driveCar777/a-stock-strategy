# -*- coding: utf-8 -*-
r"""重写脚本（修正编码：.bat=GBK+CRLF, .ps1=UTF-8 BOM+CRLF）"""
import os

ROOT = r'D:\DeepseekHarness\股票分析投资'

BAT = '''@echo off
chcp 936 >nul
REM Daily market data update (run after market close)
setlocal
set ROOT=D:\\DeepseekHarness\\股票分析投资
set PY=C:\\Users\\Phoenix\\.dsh\\dsh-runtimes\\dsh-primary-runtime\\dependencies\\python\\python.exe
cd /d "%ROOT%"
set PYTHONIOENCODING=utf-8
if not exist "%ROOT%\\runtime" mkdir "%ROOT%\\runtime"
echo [%date% %time%] START daily update>>"%ROOT%\\runtime\\daily_update.log"
"%PY%" -X utf8 -m daily_data_updater all --lookback 30>>"%ROOT%\\runtime\\daily_update.log" 2>&1
set RC=%ERRORLEVEL%
echo [%date% %time%] END rc=%RC%>>"%ROOT%\\runtime\\daily_update.log"
exit /b %RC%
'''
p = os.path.join(ROOT, 'run_daily_update.bat')
with open(p, 'w', encoding='gbk', newline='\r\n') as f:
    f.write(BAT)
print('✅ run_daily_update.bat (GBK, CRLF) size=%d' % os.path.getsize(p))

PS1 = '''# Install / check / remove daily data update scheduled task
param(
    [ValidateSet('install','check','remove','run')]
    [string]$Action = 'check',
    [string]$Time = '16:30'
)

$ErrorActionPreference = 'Stop'
$Root = 'D:\\DeepseekHarness\\股票分析投资'
$TaskName = 'AStockDailyDataUpdate'
$Bat = Join-Path $Root 'run_daily_update.bat'
$LogDir = Join-Path $Root 'runtime'
if (-not (Test-Path $LogDir)) {
    New-Item -ItemType Directory -Force -Path $LogDir | Out-Null
}

function Show-Status {
    $t = Get-ScheduledTask -TaskName $TaskName -ErrorAction SilentlyContinue
    if ($t) {
        $i = Get-ScheduledTaskInfo -TaskName $TaskName -ErrorAction SilentlyContinue
        Write-Host "[OK] Task registered: $TaskName"
        Write-Host ("   State={0} LastRun={1} Result={2} NextRun={3}" -f $t.State, $i.LastRunTime, $i.LastTaskResult, $i.NextRunTime)
    } else {
        Write-Host "[--] Task NOT registered: $TaskName"
    }
}

switch ($Action) {
    'check' {
        Show-Status
        if (Test-Path $Bat) { Write-Host "[OK] launcher exists" } else { Write-Host "[!!] launcher missing" }
    }
    'install' {
        if (-not (Test-Path $Bat)) { Write-Host "[!!] launcher missing"; exit 1 }
        $trigger = New-ScheduledTaskTrigger -Weekly -DaysOfWeek Monday,Tuesday,Wednesday,Thursday,Friday -At $Time
        $arg = '/c "' + $Bat + '"'
        $action = New-ScheduledTaskAction -Execute 'cmd.exe' -Argument $arg -WorkingDirectory $Root
        $settings = New-ScheduledTaskSettingsSet -AllowStartIfOnBatteries -DontStopIfGoingOnBatteries -StartWhenAvailable -MultipleInstances IgnoreNew -ExecutionTimeLimit (New-TimeSpan -Hours 2)
        try {
            Register-ScheduledTask -TaskName $TaskName -Trigger $trigger -Action $action -Settings $settings -Force -Description 'A-share daily data update' | Out-Null
            Write-Host "[OK] Registered: $TaskName (weekdays $Time)"
        } catch {
            Write-Host ("[!!] Register failed: {0}" -f $_.Exception.Message)
            Write-Host "   Add manually: cmd.exe /c `"$Bat`"  start in $Root"
            exit 2
        }
        Show-Status
    }
    'remove' {
        try {
            Unregister-ScheduledTask -TaskName $TaskName -Confirm:$false -ErrorAction Stop
            Write-Host "[OK] removed"
        } catch {
            Write-Host ("[--] {0}" -f $_.Exception.Message)
        }
    }
    'run' {
        if (-not (Test-Path $Bat)) { Write-Host "[!!] launcher missing"; exit 1 }
        Write-Host "[>>] Running..."
        & cmd.exe /c $Bat
        Write-Host "exit=$LASTEXITCODE"
    }
}
'''
p2 = os.path.join(ROOT, 'install_daily_task.ps1')
with open(p2, 'w', encoding='utf-8-sig', newline='\r\n') as f:
    f.write(PS1)
print('✅ install_daily_task.ps1 (UTF-8 BOM, CRLF) size=%d' % os.path.getsize(p2))
