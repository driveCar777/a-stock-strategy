<#
.SYNOPSIS
    A股量化数据仓库 - 迁移主脚本（分批 + 续传 + 排除清单）

.DESCRIPTION
    从 D:\BaiduNetdiskDownload\【8】A股... 复制到 E:\A股量化数据仓库\
    - 只复制，绝不移动/删除源文件
    - 禁用 /MIR /MOVE /PURGE
    - 支持中断续传
    - 逐批独立日志
    - 保护 E:\A股数据

.PARAMETER InitOnly
    只建目录结构，不复制

.PARAMETER Resume
    续传模式：跳过已完成批次

.PARAMETER Only
    只执行指定批次，如 -Only B07

.PARAMETER Force
    强制重跑（忽略已完成状态）

.EXAMPLE
    .\01_migrate.ps1 -InitOnly
    .\01_migrate.ps1 -Resume
    .\01_migrate.ps1 -Only B08
#>

[CmdletBinding()]
param(
    [switch]$InitOnly,
    [switch]$Resume,
    [string]$Only,
    [switch]$Force
)

$ErrorActionPreference = 'Stop'
$OutputEncoding = [System.Text.Encoding]::UTF8
[Console]::OutputEncoding = [System.Text.Encoding]::UTF8

# ============ 配置 ============
$SRC = 'D:\BaiduNetdiskDownload\【8】A股分钟+日频量价数据历史数据2000-26.4月【日更至今的店铺内也有】'
$DST = 'E:\A股量化数据仓库'
$DST_DATA = Join-Path $DST '01_原始数据\百度网盘_2000-26.4'
$LOG_DIR = Join-Path $DST '06_备份与校验\logs'
$STATE_FILE = Join-Path $DST '05_数据工具\state.json'

# 受保护目录（绝对不可写入）
$PROTECTED = @(
    'E:\A股数据',
    'D:\A股历史日线',
    'D:\A股历史日线2'
)

# 排除目录（不迁移，只记录）
$EXCLUDE_DIRS = @(
    '♥♥♥♥外卖首单全返，全平台大额优惠卷♥♥♥♥'
)

# 批次定义
$BATCHES = @(
    @{ Id='B01'; Dir='股票更新至4.30';            Desc='日线2026增量（3组复权）' },
    @{ Id='B02'; Dir='股票日线';                  Desc='日线2000-2025' },
    @{ Id='B03'; Dir='A股_分时数据_可转债';        Desc='可转债基础信息' },
    @{ Id='B04'; Dir='A股_分时数据_京市';          Desc='北交所分钟' },
    @{ Id='B05'; Dir='A股_分时数据_指数';          Desc='指数分钟' },
    @{ Id='B06'; Dir='A股_分时数据_复盘大师';      Desc='复盘大师变体' },
    @{ Id='B07'; Dir='A股分钟数据';                Desc='parquet分钟' },
    @{ Id='B08'; Dir='A股_分时数据_沪深';          Desc='沪深分钟（大盘）' }
)

# ============ 安全校验 ============
function Test-Safety {
    param([string]$Path, [string]$Label)

    $abs = [System.IO.Path]::GetFullPath($Path)
    foreach ($p in $PROTECTED) {
        $pabs = [System.IO.Path]::GetFullPath($p)
        if ($abs.StartsWith($pabs, [System.StringComparison]::OrdinalIgnoreCase)) {
            throw "❌ 安全拒绝：$Label 路径 '$abs' 落在受保护目录 '$pabs' 内"
        }
    }
    return $abs
}

function Assert-SourceReadOnly {
    # 确认源目录存在且可读
    if (-not (Test-Path -LiteralPath $SRC)) {
        throw "❌ 源目录不存在: $SRC"
    }
}

function Get-DirStats {
    param([string]$Path)
    if (-not (Test-Path -LiteralPath $Path)) {
        return @{ Files = 0; Bytes = 0 }
    }
    $m = Get-ChildItem -LiteralPath $Path -Recurse -File -Force -ErrorAction SilentlyContinue |
         Measure-Object -Property Length -Sum
    return @{ Files = [int]$m.Count; Bytes = [long]($m.Sum) }
}

function Read-State {
    if (Test-Path -LiteralPath $STATE_FILE) {
        try {
            return Get-Content -LiteralPath $STATE_FILE -Raw -Encoding UTF8 | ConvertFrom-Json
        } catch { }
    }
    return [pscustomobject]@{
        created   = (Get-Date).ToString('yyyy-MM-dd HH:mm:ss')
        source    = $SRC
        dest      = $DST
        batches   = [pscustomobject]@{}
    }
}

function Write-State {
    param($State)
    $dir = Split-Path -Parent $STATE_FILE
    if (-not (Test-Path -LiteralPath $dir)) { New-Item -ItemType Directory -Path $dir -Force | Out-Null }
    $State | ConvertTo-Json -Depth 10 | Set-Content -LiteralPath $STATE_FILE -Encoding UTF8
}

function Get-BatchStatus {
    param($State, [string]$Id)
    if ($State.batches.PSObject.Properties.Name -contains $Id) {
        return $State.batches.$Id
    }
    return $null
}

function Set-BatchStatus {
    param($State, [string]$Id, [string]$Status, [hashtable]$Extra = @{})
    $obj = [ordered]@{
        status   = $Status
        updated  = (Get-Date).ToString('yyyy-MM-dd HH:mm:ss')
    }
    foreach ($k in $Extra.Keys) { $obj[$k] = $Extra[$k] }
    if ($State.batches.PSObject.Properties.Name -contains $Id) {
        $State.batches.$Id = [pscustomobject]$obj
    } else {
        $State.batches | Add-Member -NotePropertyName $Id -NotePropertyValue ([pscustomobject]$obj)
    }
}

# ============ 初始化目录 ============
function Initialize-Warehouse {
    Write-Host "`n===== 建立目录结构 =====" -ForegroundColor Cyan

    $dirs = @(
        (Join-Path $DST '00_仓库说明'),
        $DST_DATA,
        (Join-Path $DST '02_数据资产清单'),
        (Join-Path $DST '05_数据工具'),
        (Join-Path $DST '06_备份与校验'),
        $LOG_DIR
    )
    foreach ($d in $dirs) {
        if (-not (Test-Path -LiteralPath $d)) {
            New-Item -ItemType Directory -Path $d -Force | Out-Null
            Write-Host "  [新建] $d" -ForegroundColor Green
        } else {
            Write-Host "  [已存在] $d" -ForegroundColor DarkGray
        }
    }

    # 排除清单
    $exclFile = Join-Path $DST '00_仓库说明\排除清单.md'
    if (-not (Test-Path -LiteralPath $exclFile)) {
        $lines = @(
            '# 排除清单',
            '',
            '生成时间：' + (Get-Date).ToString('yyyy-MM-dd HH:mm:ss'),
            '',
            '以下项目**未迁移**，仅记录。源文件保持原样。',
            '',
            '| 排除项 | 类型 | 原因 |',
            '|---|---|---|'
        )
        foreach ($e in $EXCLUDE_DIRS) {
            $lines += "| ``$e`` | 目录 | 广告图片/文档，非行情数据 |"
        }
        $lines | Set-Content -LiteralPath $exclFile -Encoding UTF8
        Write-Host "  [新建] $exclFile" -ForegroundColor Green
    }

    Write-Host "`n目录初始化完成。" -ForegroundColor Green
}

# ============ 复制单批次 ============
function Invoke-Batch {
    param($State, $Batch)

    $id = $Batch.Id
    $dirName = $Batch.Dir
    $srcPath = Join-Path $SRC $dirName
    $dstPath = Join-Path $DST_DATA $dirName
    $logFile = Join-Path $LOG_DIR ("{0}_{1}.log" -f $id, ($dirName -replace '[\\/:*?"<>|]', '_'))

    Write-Host ("`n===== {0}  {1}  ({2}) =====" -f $id, $dirName, $Batch.Desc) -ForegroundColor Cyan

    if (-not (Test-Path -LiteralPath $srcPath)) {
        Write-Host "  ⚠️ 源目录不存在，跳过: $srcPath" -ForegroundColor Yellow
        Set-BatchStatus $State $id 'skipped' @{ reason = '源目录不存在' }
        return
    }

    # 已存在则检查
    if ((Test-Path -LiteralPath $dstPath) -and -not $Force) {
        $s = Get-DirStats $srcPath
        $d = Get-DirStats $dstPath
        if ($s.Files -eq $d.Files -and $s.Bytes -eq $d.Bytes) {
            Write-Host ("  ✅ 已完成（{0} 文件 / {1:N2} GB），跳过" -f $d.Files, ($d.Bytes/1GB)) -ForegroundColor Green
            Set-BatchStatus $State $id 'done' @{ files = $d.Files; bytes = $d.Bytes; note = '此前已完成' }
            return
        }
        Write-Host ("  ⚠️ 目标已存在但数量不符（源 {0}/{1:N2}GB, 目标 {2}/{3:N2}GB），将续传补齐" -f `
            $s.Files, ($s.Bytes/1GB), $d.Files, ($d.Bytes/1GB)) -ForegroundColor Yellow
    }

    if (-not (Test-Path -LiteralPath $dstPath)) {
        New-Item -ItemType Directory -Path $dstPath -Force | Out-Null
    }

    Set-BatchStatus $State $id 'running' @{ started = (Get-Date).ToString('yyyy-MM-dd HH:mm:ss') }
    Write-State $State

    # robocopy 参数
    # /E        复制所有子目录
    # /COPY:DAT 复制数据/属性/时间戳
    # /DCOPY:DAT 目录时间戳
    # /R:2 /W:5 失败重试
    # /MT:8     8线程
    # /NP       不显示百分比
    # /XJ       跳过junction（防循环）
    # /XD       排除目录（广告）
    # 注意：绝不使用 /MIR /MOVE /PURGE
    $rcArgs = @(
        $srcPath, $dstPath,
        '/E', '/COPY:DAT', '/DCOPY:DAT',
        '/R:2', '/W:5', '/MT:8', '/NP', '/XJ',
        ('/LOG+:' + $logFile)
    )
    foreach ($ex in $EXCLUDE_DIRS) {
        $rcArgs += '/XD'
        $rcArgs += $ex
    }

    $t0 = Get-Date
    Write-Host "  开始复制…" -ForegroundColor Gray
    $proc = Start-Process -FilePath 'robocopy.exe' -ArgumentList $rcArgs -Wait -PassThru -NoNewWindow
    $rc = $proc.ExitCode
    $dur = ((Get-Date) - $t0).TotalMinutes

    # robocopy 返回码: 0=无变化 1=已复制 2=多余文件 3=1+2 7+=错误
    $isOk = ($rc -lt 8)

    $s = Get-DirStats $srcPath
    $d = Get-DirStats $dstPath

    if ($isOk) {
        Write-Host ("  ✅ 完成: robocopy={0}, {1} 文件 / {2:N2} GB, 耗时 {3:N1} 分钟" -f `
            $rc, $d.Files, ($d.Bytes/1GB), $dur) -ForegroundColor Green
        Set-BatchStatus $State $id 'done' @{
            files = $d.Files; bytes = $d.Bytes; robocopy = $rc
            minutes = [math]::Round($dur, 1)
        }
    } else {
        Write-Host ("  ❌ 失败: robocopy={0}（请查看日志 {1}）" -f $rc, $logFile) -ForegroundColor Red
        Set-BatchStatus $State $id 'failed' @{
            files = $d.Files; bytes = $d.Bytes; robocopy = $rc
            log = $logFile
        }
    }
    Write-State $State
}

# ============ 主流程 ============
Write-Host "=" * 78 -ForegroundColor Cyan
Write-Host "A股量化数据仓库 - 迁移脚本 v2" -ForegroundColor Cyan
Write-Host "=" * 78 -ForegroundColor Cyan

Assert-SourceReadOnly
$dstAbs = Test-Safety $DST '目标'
$srcAbs = Test-Safety $SRC '源'

Write-Host "`n源: $srcAbs"
Write-Host "目标: $dstAbs"

# E盘空间检查
$eDrive = Get-PSDrive -Name E -ErrorAction SilentlyContinue
if (-not $eDrive) { throw "❌ E盘不存在" }
Write-Host ("E盘剩余: {0:N1} GB" -f ($eDrive.Free/1GB))

$srcStats = Get-DirStats $SRC
Write-Host ("源数据: {0:N0} 文件 / {1:N2} GB" -f $srcStats.Files, ($srcStats.Bytes/1GB))

$needBytes = $srcStats.Bytes * 1.05
if ($eDrive.Free -lt $needBytes) {
    throw ("❌ E盘空间不足：需要 {0:N1} GB（含5%余量），剩余 {1:N1} GB" -f `
        ($needBytes/1GB), ($eDrive.Free/1GB))
}
Write-Host "✅ 空间充足" -ForegroundColor Green

Initialize-Warehouse

if ($InitOnly) {
    Write-Host "`n仅初始化模式，不复制。完成。" -ForegroundColor Yellow
    exit 0
}

$state = Read-State

Write-Host "`n===== 批次执行 =====" -ForegroundColor Cyan
foreach ($b in $BATCHES) {
    if ($Only -and $b.Id -ne $Only) { continue }

    $st = Get-BatchStatus $state $b.Id
    if ($Resume -and $st -and $st.status -eq 'done' -and -not $Force) {
        Write-Host ("`n[{0}] {1} - 已完成，跳过" -f $b.Id, $b.Dir) -ForegroundColor DarkGray
        continue
    }
    Invoke-Batch $state $b
}

Write-State $state

Write-Host "`n" + ("=" * 78) -ForegroundColor Cyan
Write-Host "批次状态汇总" -ForegroundColor Cyan
Write-Host ("=" * 78) -ForegroundColor Cyan
foreach ($b in $BATCHES) {
    $st = Get-BatchStatus $state $b.Id
    $status = if ($st) { $st.status } else { 'pending' }
    $color = switch ($status) {
        'done'    { 'Green' }
        'failed'  { 'Red' }
        'running' { 'Yellow' }
        default   { 'DarkGray' }
    }
    Write-Host ("  {0}  {1,-30} {2}" -f $b.Id, $b.Dir, $status) -ForegroundColor $color
}

Write-Host "`n下一步：" -ForegroundColor Yellow
Write-Host "  python 05_数据工具\03_verify_acceptance.py --level L1L2"
Write-Host "  （通过后再做全量 SHA256）"
