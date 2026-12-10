# -*- coding: utf-8 -*-
"""阶段2 第五步：推荐形态分类与表现

形态定义（基于推荐日之前的数据，无未来函数）：
  A. 首板次日推荐   : D-1 涨停，D-2 未涨停
  B. 连板次日推荐   : D-1 和 D-2 都涨停（2连板+）
  C. 断板反包       : D-3~D-5 内有涨停，但 D-1 未涨停且下跌
  D. 大跌反包       : D-1 跌幅 >= 5%
  E. 平台/温和      : D-1 涨跌幅在 -5% ~ +9.5% 之间且非涨停
  F. 其他
"""
import os
import sys
import pandas as pd
import numpy as np

WS = r'D:\DeepseekHarness\股票分析投资'
sys.path.insert(0, WS)
sys.path.insert(0, os.path.join(WS, '.pylibs'))
sys.path.insert(0, r'C:\Users\Phoenix\.pylibs')

import pyarrow.parquet as pq

OUT = os.path.join(WS, 'research', 'output')


def read_pq(path, columns=None):
    return pq.read_table(path, columns=columns).to_pandas()


# 载入日线
d25 = read_pq(os.path.join(r'D:\A股历史日线', '2025.parquet'))
p26 = os.path.join(OUT, 'daily_2026_subset.parquet')
d26 = read_pq(p26) if os.path.exists(p26) else None
d_all = pd.concat([d25, d26], ignore_index=True) if d26 is not None else d25
d_all['code6'] = d_all['code'].astype(str).str[-6:]
d_all['d'] = d_all['date'].astype(str).str.replace('-', '', regex=False)

by_code = {}
for code, g in d_all.groupby('code6'):
    g = g.set_index('d').sort_index()
    g['prev_c'] = g['day_c'].shift(1)
    g['chg'] = g['day_c'] / g['prev_c'] - 1
    by_code[code] = g

df = pd.read_csv(os.path.join(OUT, 'recommendation_performance_dataset.csv'),
                 encoding='utf-8-sig',
                 dtype={'stock_code': str, 'recommendation_date': str})
df['date'] = df['recommendation_date'].astype(str)
df['stock_code'] = df['stock_code'].astype(str).str.zfill(6)
df = df[df['d0_close_pct'].notna()].copy()

# 补 can_buy（该文件未保存）
def _can_buy(row):
    if pd.isna(row['open_gap']) or pd.isna(row['limit_ratio']):
        return None
    return row['open_gap'] < row['limit_ratio'] - 0.005

df['can_buy'] = df.apply(_can_buy, axis=1)

# 计算形态特征
def classify(row):
    code = row['stock_code']
    rec_d = row['date'].replace('-', '')
    g = by_code.get(code)
    if g is None or rec_d not in g.index:
        return 'X. 无数据'
    idx = list(g.index)
    pos = idx.index(rec_d)
    if pos < 3:
        return 'X. 数据不足'
    lr = row['limit_ratio'] if pd.notna(row['limit_ratio']) else 0.10

    def chg(k):
        """D-k 涨跌幅"""
        i = pos - k
        if i < 1:
            return None
        return g.iloc[i]['chg']

    d1, d2, d3 = chg(1), chg(2), chg(3)
    if d1 is None:
        return 'X. 数据不足'

    lim = lr - 0.005   # 涨停判定容差

    if d1 >= lim:
        if d2 is not None and d2 >= lim:
            return 'B. 连板(2板+)次日'
        return 'A. 首板次日'
    if d1 <= -0.05:
        return 'D. 大跌反包(D-1≤-5%)'
    # 断板：D-2/D-3 有涨停但 D-1 未涨停
    if (d2 is not None and d2 >= lim) or (d3 is not None and d3 >= lim):
        return 'C. 断板后'
    return 'E. 平台/温和'


df['pattern'] = df.apply(classify, axis=1)

print('=' * 84)
print('推荐形态分布与表现')
print('=' * 84)
print('  %-20s %5s %10s %10s %8s %8s %10s' %
      ('形态', 'n', 'D0均值', 'D1均值', 'D0胜率', '涨停率', 'D5均值'))
for p in sorted(df['pattern'].unique()):
    g = df[df['pattern'] == p]
    if len(g) < 3:
        print('  %-20s %5d  (样本不足)' % (p, len(g)))
        continue
    d5 = g['d5_close_pct'].mean() if g['d5_close_pct'].notna().any() else float('nan')
    print('  %-20s %5d %+9.2f%% %+9.2f%% %7.1f%% %7.1f%% %+9.2f%%'
          % (p, len(g), 100 * g['d0_close_pct'].mean(),
             100 * g['d1_close_pct'].mean() if g['d1_close_pct'].notna().any() else 0,
             100 * (g['d0_close_pct'] > 0).mean(),
             100 * g['d0_touch_limit'].mean(), 100 * d5))

# 加入可买入过滤的形态表现
print('\n' + '=' * 84)
print('形态 × 可买入（开盘涨停排除）')
print('=' * 84)
tr = df[df['can_buy'] == True].copy()
tr = tr[tr['d1_open_pct'].notna()]
tr['intraday'] = (1 + tr['d0_close_pct']) / (1 + tr['open_gap']) - 1
tr['gross'] = (1 + tr['intraday']) * (1 + tr['d1_open_pct']) - 1
tr['net'] = (1 + tr['gross']) * (1 - 0.00011) * (1 - 0.00011 - 0.001) - 1

print('  %-20s %5s %10s %10s %8s %8s' %
      ('形态', 'n', '毛收益', '净收益', '胜率', 'D0涨停率'))
for p in sorted(tr['pattern'].unique()):
    g = tr[tr['pattern'] == p]
    if len(g) < 3:
        continue
    print('  %-20s %5d %+9.2f%% %+9.2f%% %7.1f%% %7.1f%%'
          % (p, len(g), 100 * g['gross'].mean(), 100 * g['net'].mean(),
             100 * (g['net'] > 0).mean(), 100 * g['d0_touch_limit'].mean()))

# 保存
p = os.path.join(OUT, 'pattern_analysis.csv')
keep = ['date', 'stock_code', 'stock_name', 'board', 'pattern',
        'prev_pct', 'auction_gap', 'open_gap', 'limit_ratio',
        'd0_high_pct', 'd0_low_pct', 'd0_close_pct', 'd0_touch_limit',
        'd0_seal_limit', 'd0_open_limit', 'd0_broke_limit',
        'd1_close_pct', 'd5_close_pct', 'can_buy']
df[keep].to_csv(p, index=False, encoding='utf-8-sig')
print('\n已保存: %s' % p)

print('\n形态分布:')
print(df['pattern'].value_counts().to_string())
