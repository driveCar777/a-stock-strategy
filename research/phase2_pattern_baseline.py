# -*- coding: utf-8 -*-
"""阶段2 第五步补充：形态基准对照

对照：
  A. 全部买入
  B. 排除首板次日（只买 连板/断板/反包/平台）
  C. 只买 连板2板+ 和 大跌反包
  D. 只买 首板次日（反向验证）
"""
import os
import sys
import numpy as np
import pandas as pd

WS = r'D:\DeepseekHarness\股票分析投资'
OUT = os.path.join(WS, 'research', 'output')

df = pd.read_csv(os.path.join(OUT, 'pattern_analysis.csv'),
                 encoding='utf-8-sig', dtype={'stock_code': str})
df = df[df['d1_close_pct'].notna()].copy()

# 重新计算交易收益
COMM = 0.0001
STAMP = 0.001
TRANS = 0.00001
SLIP = 0.001


def net_ret(row):
    if pd.isna(row['open_gap']) or pd.isna(row['d0_close_pct']):
        return None
    # D1 开盘 = D0收盘 * (1 + d1_close_pct) 近似不行，用 d1_close_pct 没开盘
    # 这里用 D1 收盘卖（更保守的另一种假设），避免缺失 D1 开盘
    intraday = (1 + row['d0_close_pct']) / (1 + row['open_gap']) - 1
    d1 = row['d1_close_pct']
    gross = (1 + intraday) * (1 + d1) - 1
    return (1 + gross) * (1 - COMM - TRANS - SLIP) * (1 - COMM - TRANS - STAMP - SLIP) - 1


df['net_d1close'] = df.apply(net_ret, axis=1)
df = df[df['net_d1close'].notna()].copy()
df = df[df['can_buy'] == True].copy()

print('=' * 80)
print('形态基准对照（买入 D0 开盘，卖出 D1 收盘）')
print('=' * 80)
print('样本池: %d 笔 / %d 天' % (len(df), df['date'].nunique()))


def stat(sub, label):
    daily = sub.groupby('date')['net_d1close'].mean()
    cum = (1 + daily).cumprod()
    dd = (cum / cum.cummax() - 1).min()
    return dict(label=label, n_trades=len(sub), n_days=len(daily),
                mean_ret=daily.mean(), median_ret=daily.median(),
                win_rate=(daily > 0).mean(),
                total_ret=cum.iloc[-1] - 1 if len(cum) else 0,
                max_dd=dd)


res = []
res.append(stat(df, 'A. 全部买入'))
res.append(stat(df[df['pattern'] != 'A. 首板次日'], 'B. 排除首板'))
res.append(stat(df[df['pattern'].isin(['B. 连板(2板+)次日', 'D. 大跌反包(D-1≤-5%)'])],
                'C. 只买连板+反包'))
res.append(stat(df[df['pattern'] == 'A. 首板次日'], 'D. 只买首板（反向）'))
res.append(stat(df[df['pattern'] == 'E. 平台/温和'], 'E. 只买平台温和'))

print('\n  %-22s %6s %6s %10s %10s %8s %10s %10s' %
      ('方案', '笔数', '天数', '日均', '中位', '日胜率', '累计', '最大回撤'))
for r in res:
    print('  %-22s %6d %6d %+9.2f%% %+9.2f%% %7.1f%% %+9.2f%% %9.2f%%'
          % (r['label'], r['n_trades'], r['n_days'],
             100 * r['mean_ret'], 100 * r['median_ret'],
             100 * r['win_rate'], 100 * r['total_ret'], 100 * r['max_dd']))

# 逐笔
print('\n  逐笔净收益:')
for r in res:
    pass
print('  %-22s %8s %8s %8s' % ('方案', '均值', '中位', '胜率'))
for label, sub in [
    ('A. 全部', df),
    ('B. 排除首板', df[df['pattern'] != 'A. 首板次日']),
    ('C. 连板+反包', df[df['pattern'].isin(['B. 连板(2板+)次日', 'D. 大跌反包(D-1≤-5%)'])]),
    ('D. 只首板', df[df['pattern'] == 'A. 首板次日']),
    ('E. 平台温和', df[df['pattern'] == 'E. 平台/温和']),
]:
    s = sub['net_d1close']
    print('  %-22s %+7.2f%% %+7.2f%% %7.1f%%'
          % (label, 100 * s.mean(), 100 * s.median(), 100 * (s > 0).mean()))

pd.DataFrame(res).to_csv(os.path.join(OUT, 'pattern_baseline.csv'),
                         index=False, encoding='utf-8-sig')
print('\n已保存 pattern_baseline.csv')
