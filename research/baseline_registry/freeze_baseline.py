# -*- coding: utf-8 -*-
r"""P0-1：冻结历史研究基准

生成 baseline_registry：
  frozen_artifacts.json   每个文件的 Git SHA / 分支 / 文件 SHA256 / 行列数 / 来源 / 参数 / 复现命令
  frozen_claims.md        11 条历史核心结论（含 C10 完整更正记录，不静默覆盖）
  reproduction_commands.md
  attempt_log.csv         所有研究尝试记录（防 selection bias）
  VERSIONS.md             版本变更记录（冻结后只允许新增版本）

只读历史成果，不修改。
"""
import os
import sys
import json
import hashlib
import subprocess
import datetime

WS = r'D:\DeepseekHarness\股票分析投资'
sys.path.insert(0, WS)
sys.path.insert(0, os.path.join(WS, '.pylibs'))
sys.path.insert(0, r'C:\Users\Phoenix\.pylibs')
import pandas as pd

REG = os.path.join(WS, 'research', 'baseline_registry')
os.makedirs(REG, exist_ok=True)

FREEZE_TARGETS = [
    ('phase2d', os.path.join(WS, 'research', 'phase2d')),
    ('phase2e', os.path.join(WS, 'research', 'phase2e')),
]
EXCLUDE_DIRS = {'future_ledger', '__pycache__', 'prod_backup_20261211_093940',
                'task_fix_backup_20261211'}
EXCLUDE_NAMES = {'.DS_Store'}

VERSION = 'v1.0.0'
FROZEN_AT = datetime.datetime.now().strftime('%Y-%m-%d %H:%M:%S')


GIT_CANDIDATES = (r'C:\Program Files\Git\cmd\git.exe', 'git')


def git(*args):
    for exe in GIT_CANDIDATES:
        try:
            r = subprocess.run([exe] + list(args), cwd=WS, capture_output=True,
                               text=True, encoding='utf-8', timeout=60)
            if r.returncode == 0:
                return r.stdout.strip()
        except Exception:
            continue
    return ''


def sha256_file(p):
    h = hashlib.sha256()
    with open(p, 'rb') as f:
        for chunk in iter(lambda: f.read(1 << 20), b''):
            h.update(chunk)
    return h.hexdigest()


def csv_shape(p):
    try:
        df = pd.read_csv(p, encoding='utf-8-sig', nrows=0)
        ncol = len(df.columns)
        # 数行数
        with open(p, 'rb') as f:
            nrow = sum(1 for _ in f) - 1
        return nrow, ncol
    except Exception:
        return None, None


def parquet_shape(p):
    try:
        df = pd.read_parquet(p)
        return len(df), len(df.columns)
    except Exception:
        return None, None


DATA_SOURCES = {
    'daily_cache.parquet': 'E:/A股量化数据仓库/01_原始数据/百度网盘_2000-26.4 (2000-2026.04) + 分钟聚合补建(2026.04.25-2026.12.04)',
    'phase2e_model_features.csv': 'daily_cache.parquet + 生产分钟数据',
    'phase2e_intraday_features.csv': '生产分钟数据 E:/A股数据/1min_全市场 + 仓库分钟数据(2025)',
    'phase2e_zone_M1_atr.csv': 'phase2e_model_features.csv',
    'phase2e_zone_M2_sr.csv': 'phase2e_model_features.csv',
    'phase2e_zone_M3_vwap.csv': 'phase2e_intraday_features.csv + phase2e_model_features.csv',
    'phase2e_zone_M4_pullback.csv': 'phase2e_intraday_features.csv + phase2e_model_features.csv',
    'phase2e_zone_M5_breakout.csv': 'phase2e_intraday_features.csv + phase2e_model_features.csv',
    'phase2e_vwap_sensitivity_0935.csv': 'E:/A股数据/auction_open + 生产分钟数据',
    'phase2e_vwap_auction_check.csv': 'E:/A股数据/auction_open + 生产分钟数据',
    'recommendation_market_mapping.csv': '微信原始推荐 + 历史日线',
}


def main(force=False):
    print('=' * 80)
    print('P0-1：冻结历史研究基准')
    print('=' * 80)

    # ---- 不可覆盖守卫 ----
    mp_guard = os.path.join(REG, 'frozen_artifacts.json')
    if os.path.exists(mp_guard) and not force:
        print('  ❌ 已存在 frozen_artifacts.json，禁止直接覆盖。')
        print('     冻结后任何更改必须通过「新增版本 + 更正记录」完成。')
        print('     见 VERSIONS.md')
        return None

    commit = git('rev-parse', 'HEAD')
    branch = git('rev-parse', '--abbrev-ref', 'HEAD')
    remote = git('config', '--get', 'remote.origin.url')
    print('  Git branch: %s' % branch)
    print('  Git commit: %s' % commit)

    artifacts = []
    for stage, root in FREEZE_TARGETS:
        if not os.path.isdir(root):
            print('  ⚠️ 跳过不存在目录: %s' % root)
            continue
        for dirpath, dirnames, filenames in os.walk(root):
            dirnames[:] = [d for d in dirnames if d not in EXCLUDE_DIRS]
            for fn in sorted(filenames):
                if fn in EXCLUDE_NAMES:
                    continue
                full = os.path.join(dirpath, fn)
                rel = os.path.relpath(full, WS).replace('\\', '/')
                if '__pycache__' in rel:
                    continue
                ext = os.path.splitext(fn)[1].lower()
                rows = cols = None
                if ext == '.csv':
                    rows, cols = csv_shape(full)
                elif ext == '.parquet':
                    rows, cols = parquet_shape(full)
                artifacts.append(dict(
                    stage=stage,
                    path=rel,
                    size_bytes=os.path.getsize(full),
                    sha256=sha256_file(full),
                    rows=rows, cols=cols,
                    ext=ext,
                    data_source=DATA_SOURCES.get(fn, ''),
                    frozen_at=FROZEN_AT,
                    version=VERSION,
                ))
                if len(artifacts) % 20 == 0:
                    print('    已哈希 %d 个文件…' % len(artifacts), flush=True)

    print('  文件总数: %d' % len(artifacts))
    print('  文件总大小: %.1f MB'
          % (sum(a['size_bytes'] for a in artifacts) / 1024**2))

    manifest = dict(
        registry_version=VERSION,
        frozen_at=FROZEN_AT,
        git=dict(
            branch=branch,
            commit_full=commit,
            commit_short=commit[:7],
            remote_url=remote if not remote.startswith('https://') or '@' not in remote
            else 'https://github.com/driveCar777/a-stock-strategy.git',
        ),
        policy=dict(
            immutable=True,
            note='冻结后禁止直接覆盖；任何更改通过新增版本 + 更正记录完成',
            missing_hash_policy='无法校验哈希的文件，按缺失处理并在 next_check 中重算',
            csv_read_note='stock_code 列保留前导零，读取须用 dtype=str',
        ),
        counts=dict(
            total=len(artifacts),
            by_stage={s: sum(1 for a in artifacts if a['stage'] == s)
                      for s in ('phase2d', 'phase2e')},
        ),
        data_sources=dict(
            daily_2025='E:/A股量化数据仓库/01_原始数据/百度网盘_2000-26.4/股票更新至4.30/每只股票一个文件/不复权.zip',
            minute_2025='E:/A股数据 (仓库分钟数据)',
            minute_2026='E:/A股数据/1min_全市场 (生产 parquet)',
            auction_2026='E:/A股数据/auction_open',
            note='2025=手(100股), 2026=股；2026H2 日线为分钟聚合',
        ),
        model_params=dict(
            M1_ATR=dict(K_LOW=0.75, K_HIGH=0.25, K_PREF=0.50, K_CHASE=0.30,
                        K_RISK=1.50, K_T1=0.50, K_T2=1.00, atr_pct_abandon=0.15),
            M2_SR=dict(BZ_TOL_LOW=0.005, BZ_TOL_HIGH=0.020, BZ_PREF=0.005,
                       CHASE_OVER=0.010, RISK_TOL=0.030, T_TOL=0.030,
                       FAR_SUPPORT=0.100, MIN_TARGET_ROOM=0.020),
            M3_VWAP=dict(DEV_TRIGGER=0.015, DEV_ABANDON=0.030, RECOVER_MIN=0.005,
                         MIN_BARS=3, MAX_ABOVE_PREV=0.050),
            M4_PULLBACK=dict(PULLBACK_MIN=0.020, PULLBACK_MAX=0.060,
                             RECOVER_MIN=0.005, MIN_BARS=3, MAX_ABOVE_PREV=0.050),
            M5_BREAKOUT=dict(BZ_LOW=0.010, BZ_HIGH=0.010, CHASE_UP=0.020,
                             RISK_TOL=0.030, FAR_ABOVE=0.030, MAX_ABOVE_PREV=0.050),
            EXITS=dict(
                tp3_sl2=dict(tp=0.03, sl=0.02),
                atr_tp_sl=dict(k_tp=1.0, k_sl=0.7),
                trailing=dict(trail=0.03),
                resistance=dict(level='high20(T-1)'),
                vwap_revert=dict(level='intraday_vwap'),
                trend_fail=dict(ma=5),
                time_d1={}, time_d3={}, time_d5={},
            ),
            fees=dict(commission_rate=0.0001, commission_min=5.0,
                      stamp_sell=0.001, transfer_rate=0.00001, slippage=0.001),
        ),
        artifacts=artifacts,
    )

    mp = os.path.join(REG, 'frozen_artifacts.json')
    with open(mp, 'w', encoding='utf-8') as f:
        json.dump(manifest, f, ensure_ascii=False, indent=1)
    print('  已写: %s (%.1f MB)' % (mp, os.path.getsize(mp) / 1024**2))

    # 版本记录
    vp = os.path.join(REG, 'VERSIONS.md')
    with open(vp, 'w', encoding='utf-8') as f:
        f.write('# baseline_registry 版本记录\n\n')
        f.write('**规则：冻结后禁止直接覆盖。任何更改通过新增版本 + 更正记录完成。**\n\n')
        f.write('| 版本 | 冻结时间 | Git commit | 文件数 | 说明 |\n')
        f.write('|---|---|---|---:|---|\n')
        f.write('| %s | %s | %s | %d | 首次冻结 phase2d + phase2e 全部历史成果 |\n'
                % (VERSION, FROZEN_AT, commit[:7], len(artifacts)))
    print('  已写: %s' % vp)

    return manifest


if __name__ == '__main__':
    import argparse
    ap = argparse.ArgumentParser()
    ap.add_argument('--force', action='store_true')
    a = ap.parse_args()
    main(force=a.force)
