# -*- coding: utf-8 -*-
"""阶段2 样本外验证：按年份拆分形态信号

检验「排除首板」的信号是否在 2026 年（样本外）依然成立。
"""
import os
import sys
import pandas as pd
import numpy as np

WS = r'D:\DeepseekHarness\股票分析投资'
OUT = os.path.join(WS, 'research', 'output')

df = pd.read_csv(os.path.join(OUT, 'pattern_analysis.csv'),
                 encoding='utf-8-sig', dtype={'stock_code': str})
df = df[df['d1_close_pct'].notna()].copy()
df['year'] = df['date'].astype(str).str[:4]

COMM, STAMP, TRANS, SLIP = 0.0001, 0.001, 0.00001, 0.001


def net(row):
    if pd.isna(row['open_gap']) or pd.isna(row['d0_close_pct']):
        return None
    intraday = (1 + row['d0_close_pct']) / (1 + row['open_gap']) - 1
    gross = (1 + intraday) * (1 + row['d1_close_pct']) - 1
    return (1 + gross) * (1 - COMM - TRANS - SLIP) * (1 - COMM - TRANS - STAMP - SLIP) - 1


df['net'] = df.apply(net, axis=1)
df = df[(df['net'].notna()) & (df['can_buy'] == True)].copy()

print('=' * 82)
print('样本外验证：按年份拆分')
print('=' * 82)

for y in sorted(df['year'].unique()):
    g = df[df['year'] == y]
    print('\n【%s】%d 笔 / %d 天  %s ~ %s'
          % (y, len(g), g['date'].nunique(), g['date'].min(), g['date'].max()))
    print('  %-22s %6s %10s %10s %8s' % ('方案', '笔数', '逐笔均值', '逐笔中位', '胜率'))
    for label, sub in [
        ('全部买入', g),
        ('排除首板', g[g['pattern'] != 'A. 首板次日']),
        ('只买连板+反包', g[g['pattern'].isin(['B. 连板(2板+)次日', 'D. 大跌反包(D-1≤-5%)'])]),
        ('只买首板', g[g['pattern'] == 'A. 首板次日']),
    ]:
        if len(sub) < 5:
            print('  %-22s %6d  (样本不足)' % (label, len(sub)))
            continue
        s = sub['net']
        print('  %-22s %6d %+9.2f%% %+9.2f%% %7.1f%%'
              % (label, len(sub), 100 * s.mean(), 100 * s.median(),
                 100 * (s > 0).mean()))

# 形态在各年的一致性
print('\n' + '=' * 82)
print('各形态逐年净收益（观察稳定性）')
print('=' * 82)
print('  %-22s %12s %12s %12s' % ('形态', '2025', '2026', '合计'))
for p in sorted(df['pattern'].unique()):
    vals = []
    for y in ['2025', '2026']:
        g = df[(df['pattern'] == p) & (df['year'] == y)]
        vals.append('%+8.2f%%(n=%d)' % (100 * g['net'].mean(), len(g))
                    if len(g) >= 3 else '样本不足')
    g_all = df[df['pattern'] == p]
    vals.append('%+8.2f%%(n=%d)' % (100 * g_all['net'].mean(), len(g_all)))
    print('  %-22s %12s %12s %12s' % (p, vals[0], vals[1], vals[2]))

# 逐日累计曲线（全部 vs 排除首板）
print('\n' + '=' * 82)
print('累计收益对比（按日等权）')
print('=' * 82)
for label, sub in [('全部买入', df), ('排除首板', df[df['pattern'] != 'A. 首板次日'])]:
    daily = sub.groupby('date')['net'].mean().sort_index()
    cum = (1 + daily).cumprod()
    print('  %-12s 天数%3d  累计%+9.2f%%  最大回撤%7.2f%%  日胜率%.1f%%'
          % (label, len(daily), 100 * (cum.iloc[-1] - 1),
             100 * (cum / cum.cummax() - 1).min(), 100 * (daily > 0).mean()))

print('\n⚠️ 注意：2026 年样本仅 %d 笔 / %d 天，样本外检验能力有限'
      % ((df['year'] == '2026').sum(), df[df['year'] == '2026']['date'].nunique()))
