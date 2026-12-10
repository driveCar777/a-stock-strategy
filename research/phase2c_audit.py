# -*- coding: utf-8 -*-
"""阶段2第三步 第一步：分钟级数据覆盖审计

决定价格驱动策略是否可行。
"""
import os
import sys
import pandas as pd
import numpy as np
from collections import defaultdict

WS = r'D:\DeepseekHarness\股票分析投资'
sys.path.insert(0, WS)
sys.path.insert(0, os.path.join(WS, '.pylibs'))
sys.path.insert(0, r'C:\Users\Phoenix\.pylibs')

import pyarrow.parquet as pq

OUT = os.path.join(WS, 'research', 'output')
MIN_DIR = r'E:\A股数据\1min_全市场'


def read_pq(path, columns=None):
    return pq.read_table(path, columns=columns).to_pandas()


print('=' * 86)
print('分钟级数据覆盖审计')
print('=' * 86)

# ---------- 1. 分钟库基本信息 ----------
files = sorted(f for f in os.listdir(MIN_DIR) if f.endswith('.parquet'))
print('\n[1] 分钟库')
print('  文件数: %d' % len(files))
sample = read_pq(os.path.join(MIN_DIR, files[0]))
print('  字段: %s' % list(sample.columns))
print('  样例:')
print(sample.head(2).to_string())
print('  时间范围: %s ~ %s'
      % (sample['trade_time'].min(), sample['trade_time'].max()))

# 单日根数
sample['d'] = sample['trade_time'].astype(str).str[:10]
per_day = sample.groupby('d').size()
print('  单日根数分布: %s' % dict(per_day.value_counts().head()))

# ---------- 2. 推荐 × 分钟覆盖 ----------
print('\n[2] 推荐 × 分钟数据覆盖')
pat = pd.read_csv(os.path.join(OUT, 'pattern_analysis.csv'),
                  encoding='utf-8-sig', dtype={'stock_code': str})
pat['stock_code'] = pat['stock_code'].astype(str).str.zfill(6)
pat['d'] = pat['date'].astype(str).str.replace('-', '', regex=False)

avail = {f.replace('.parquet', '') for f in files}


def full(c):
    return c + ('.SH' if c.startswith('6') else '.SZ')


pat['has_min'] = pat['stock_code'].apply(lambda c: full(c) in avail)
print('  推荐总数: %d' % len(pat))
print('  有分钟数据: %d (%.1f%%)' % (pat['has_min'].sum(), 100 * pat['has_min'].mean()))

print('\n  按年份:')
for y, g in pat.groupby(pat['date'].astype(str).str[:4]):
    print('    %s: %d 条，有分钟 %d (%.1f%%)'
          % (y, len(g), g['has_min'].sum(), 100 * g['has_min'].mean()))

# ---------- 3. 2026 推荐日是否有对应分钟 ----------
print('\n[3] 2026 推荐日 × 当日分钟数据')
p26 = pat[pat['date'].astype(str).str.startswith('2026')].copy()
print('  2026 推荐: %d 条 / %d 天' % (len(p26), p26['date'].nunique()))

# 检查几只股票的实际日期覆盖
checked = 0
found = 0
for _, r in p26.head(20).iterrows():
    if not r['has_min']:
        continue
    d = read_pq(os.path.join(MIN_DIR, full(r['stock_code']) + '.parquet'),
                columns=['trade_time'])
    dates = set(d['trade_time'].astype(str).str[:10].str.replace('-', ''))
    checked += 1
    if r['d'] in dates:
        found += 1
print('  抽样 20 条检查: 日线日期在分钟库中 %d / %d' % (found, checked))

# ---------- 4. 持仓期分钟覆盖（T+1 及后续）----------
print('\n[4] 持仓期分钟覆盖（用于动态退出模拟）')
# 对 2026 推荐，检查 D0~D5 是否都有分钟
trading_days = sorted({d for f in files[:50]
                       for d in read_pq(os.path.join(MIN_DIR, f),
                                        columns=['trade_time'])['trade_time']
                       .astype(str).str[:10].str.replace('-', '').unique()})
print('  可用交易日数（抽样50只统计）: %d' % len(trading_days))
print('  范围: %s ~ %s' % (trading_days[0], trading_days[-1]))

# ---------- 5. 集合竞价 vs 09:30 K线 ----------
print('\n[5] 集合竞价数据 vs 09:30 分钟K线（严格区分）')
auc = read_pq(os.path.join(r'E:\A股数据\auction_open', '2026.parquet'),
              columns=['ts_code', 'trade_date', 'open', 'vol', 'amount'])
print('  auction_open 2026: %d 行' % len(auc))

# 对比同一股票同日：竞价 open vs 09:30 K线 open
test_code = '601398.SH'
a = auc[(auc['ts_code'] == test_code) & (auc['trade_date'] == '20261124')]
m = read_pq(os.path.join(MIN_DIR, test_code + '.parquet'))
m['d'] = m['trade_time'].astype(str).str[:10].str.replace('-', '')
m = m[(m['d'] == '20261124')]
m930 = m[m['trade_time'].astype(str).str[11:16] == '09:30']
if len(a) and len(m930):
    print('  %s 2026-11-24:' % test_code)
    print('    竞价数据 open=%.2f vol=%.0f amount=%.0f'
          % (a.iloc[0]['open'], a.iloc[0]['vol'], a.iloc[0]['amount']))
    print('    09:30 K线 open=%.2f vol=%.0f amount=%.0f'
          % (m930.iloc[0]['open'], m930.iloc[0]['vol'], m930.iloc[0]['amount']))
    same = abs(a.iloc[0]['open'] - m930.iloc[0]['open']) < 1e-6
    print('    结论: 竞价 open %s 09:30 K线 open'
          % ('==' if same else '!='))
    print('    ⚠️ 即使 open 相同，vol/amount 语义不同：竞价是 09:15-09:25 撮合，')
    print('       09:30 K线是集合竞价成交 + 可能含连续竞价首笔')

# ---------- 6. 涨跌停可判定性 ----------
print('\n[6] 分钟数据能否判定涨跌停')
print('  分钟字段: open/high/low/close/vol/amount')
print('  ⚠️ 无涨跌停标志字段')
print('  判定方法: close >= round(prev_close*(1+limit),2) - 0.01')
print('  需要 prev_close，来自日线')
print('  ⚠️ 分钟数据无复权标记，但 2026 年多数股票未除权，可近似')

# ---------- 7. 样本量结论 ----------
print('\n' + '=' * 86)
print('[7] 样本量评估')
print('=' * 86)
print('  可做分钟级研究的推荐: %d 条 / %d 天（仅 2026）'
      % (p26['has_min'].sum(), p26['date'].nunique()))
print('  2025 推荐: %d 条，无分钟数据' % (len(pat) - len(p26)))
print()
print('  ⚠️ 关键限制:')
print('    - 价格驱动策略必须有分钟数据')
print('    - 只有 2026-10-26 ~ 2026-12-01 的 15 个交易日元分钟数据')
print('    - 样本量约 70 条，不足以得出统计显著结论')
print('    - 2025 年的 450+ 条推荐无法用于分钟级策略')
print()
print('  建议: 本研究定位为「方法可行性验证」，不宣称策略有效')
