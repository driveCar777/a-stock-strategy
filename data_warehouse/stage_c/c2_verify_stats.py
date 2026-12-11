# -*- coding: utf-8 -*-
r"""C2 验收统计口径复核（只读，不改数据）

核验：
  1. 日线试点 192 行的真实构成
  2. 719 样本的真实统计定义
"""
import os
import sys

PILOT = r'E:\A股量化数据仓库\03_标准化数据\stage_c_pilot'
sys.path.insert(0, r'D:\DeepseekHarness\股票分析投资')
sys.path.insert(0, r'D:\DeepseekHarness\股票分析投资\.pylibs')
sys.path.insert(0, r'C:\Users\Phoenix\.pylibs')
import pandas as pd

print('=' * 80)
print('C2 验收统计口径复核（只读）')
print('=' * 80)

# ============================================================
# 1. 日线试点
# ============================================================
print('\n' + '=' * 80)
print('[1] 日线试点 parquet 精确核验')
print('=' * 80)
p = os.path.join(PILOT, 'daily', 'trade_year=2025', 'pilot_daily.parquet')
dd = pd.read_parquet(p)
print('  文件: %s' % p)
print('  总行数: %d' % len(dd))
print('  列数: %d' % len(dd.columns))

print('\n  --- 按 source_id × data_status ---')
ct = dd.groupby(['source_id', 'data_status']).size().reset_index(name='n')
print(ct.to_string(index=False))

print('\n  --- 全局唯一性 ---')
print('  唯一 trade_date: %d 个' % dd['trade_date'].nunique())
print('  唯一 code: %d 个' % dd['code'].nunique())
print('  唯一 (trade_date, code) 组合: %d 个'
      % dd[['trade_date', 'code']].drop_duplicates().shape[0])

print('\n  --- normal 状态（2025-12 试点区）---')
n = dd[dd['data_status'] == 'normal']
print('  行数: %d' % len(n))
print('  唯一 trade_date: %d -> %s' % (n['trade_date'].nunique(),
                                       sorted(n['trade_date'].unique())))
print('  唯一 code: %d -> %s' % (n['code'].nunique(),
                                 sorted(n['code'].unique())))
print('  唯一 (trade_date, code): %d'
      % n[['trade_date', 'code']].drop_duplicates().shape[0])
print('  理论值 8日 x 3股 = 24')
print('  每个 source 的 normal 行数:')
for sid, g in n.groupby('source_id'):
    print('    %-16s %d 行, 唯一(date,code)=%d'
          % (sid, len(g),
             g[['trade_date', 'code']].drop_duplicates().shape[0]))

print('\n  --- out_of_coverage 状态（2026-12 区间）---')
o = dd[dd['data_status'] == 'out_of_coverage']
print('  行数: %d' % len(o))
print('  唯一 trade_date: %d -> %s' % (o['trade_date'].nunique(),
                                       sorted(o['trade_date'].unique())))
print('  唯一 code: %d' % o['code'].nunique())
print('  唯一 (trade_date, code): %d'
      % o[['trade_date', 'code']].drop_duplicates().shape[0])
print('  理论值 8日 x 3股 x 4源 = 96')

print('\n  --- 重复记录检查 ---')
# 完全重复行
dup_full = dd.duplicated().sum()
print('  完全重复行: %d' % dup_full)
# 主键重复（source_id + trade_date + code）
dup_key = dd.duplicated(subset=['source_id', 'trade_date', 'code']).sum()
print('  主键重复 (source_id, trade_date, code): %d' % dup_key)

print('\n  --- 是否存在报告未说明的维度 ---')
for c in dd.columns:
    u = dd[c].nunique(dropna=True)
    print('    %-18s 唯一值 %d' % (c, u))

# ============================================================
# 2. 719 样本定义
# ============================================================
print('\n' + '=' * 80)
print('[2] 719 样本的真实统计定义')
print('=' * 80)
s12 = pd.read_parquet(r'E:\A股量化数据仓库\01_raw\D盘历史日线\2025.parquet',
                      columns=['date', 'code'])
s12['d'] = pd.to_datetime(s12['date'].astype(str),
                          errors='coerce').dt.strftime('%Y%m%d')
print('  SRC012 2025 文件总行数: %d' % len(s12))
print('  SRC012 2025 唯一交易日: %d' % s12['d'].nunique())
print('  SRC012 2025 唯一股票: %d' % s12['code'].nunique())

targets = ['sz300353', 'sz002111', 'sz000001']
sub = s12[s12['code'].astype(str).isin(targets)]
print('\n  三只目标股票在 SRC012 2025 中的观测:')
for c, g in sub.groupby('code'):
    print('    %-12s %d 个股票-交易日观测, 覆盖 %d 个交易日'
          % (c, len(g), g['d'].nunique()))
print('  合计股票-交易日观测: %d' % len(sub))
print('  合计唯一交易日: %d' % sub['d'].nunique())
print('  合计唯一股票: %d' % sub['code'].nunique())

# 语义验证实际样本
print('\n  语义验证脚本实际统计口径:')
sem = pd.read_csv(
    r'E:\A股量化数据仓库\06_备份与校验\stage_c\c2_pilot\c2_semantic_verify_extended.csv',
    encoding='utf-8-sig')
print(sem.to_string(index=False))

print('\n' + '=' * 80)
print('复核结论')
print('=' * 80)
print('  日线 192 行 = normal %d + out_of_coverage %d'
      % (len(n), len(o)))
print('  每个源 48 行 = normal 24 (8日x3股) + out_of_coverage 24 (8日x3股)')
print('  -> 报告记载「每个数据源48行」正确，但未拆分说明 24+24')
print()
print('  719 样本 = 股票-交易日观测数（不是交易日数）')
print('  2025 年交易日数 = %d' % sub['d'].nunique())
print('  -> 报告「3股 x 2025全年719个交易日」表述错误')
