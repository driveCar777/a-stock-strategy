# -*- coding: utf-8 -*-
"""测开盘 30 分钟结构因子（2025 单年先验证方向）"""
import sys, warnings
warnings.filterwarnings('ignore')
sys.path.insert(0, r'D:\DeepseekHarness\股票分析投资\.pylibs')
import pandas as pd, numpy as np

D = r'D:\A股历史日线2'
MIN = ['t0930','t0931','t0932','t0933','t0934','t0935','t0936','t0937','t0938',
       't0939','t0940','t0941','t0942','t0943','t0944','t0945']

p = pd.read_parquet(D + r'\2025.parquet')
p['code'] = p['code'].astype(str).str.lower().str.replace('sz','',regex=False).str.replace('sh','',regex=False).str.replace('bj','',regex=False)
p = p.sort_values(['code', 'date']).reset_index(drop=True)
p = p[p.code.str[:3].isin(['000','001','002','003','600','601','603','605'])]
p = p[~p.name.astype(str).str.upper().str.contains('ST')].reset_index(drop=True)
g = p.groupby('code', sort=False)
p['prev_close'] = g['day_c'].shift(1)
p['nxt1030'] = g['t1030'].shift(-1)

# 三个假设
p['gap'] = p['o930'] / p['prev_close'] - 1                      # 高开幅度
hi = p[MIN].max(axis=1)
p['pullback'] = (hi - p['t0945']) / p['prev_close']             # 开盘15分钟内回落
p['r0945'] = p['t0945'] / p['prev_close'] - 1                   # 到09:45涨幅
p['v5'] = g['v0945'].transform(lambda s: s.shift(1).rolling(5, min_periods=3).mean())
p['vr'] = (p['v0945'] / p['v5']).replace([np.inf, -np.inf], np.nan)
p['slope'] = (p['t1000'] - p['t0945']) / p['prev_close']        # 09:45->10:00
p['fwd1'] = p['nxt1030'] / p['t0945'] - 1                        # 09:45买 次日10:30卖
p['fwd5'] = g['t1030'].shift(-5) / p['t0945'] - 1                # 持有5天

d = p.dropna(subset=['fwd1', 'prev_close'])
print('样本 %d 行，%d 只，%d 天\n' % (len(d), d.code.nunique(), d['date'].nunique()))

def q5(col, fwd='fwd1', label=''):
    x = d.dropna(subset=[col, fwd]).copy()
    if len(x) < 5000:
        print('%-22s 样本不足' % label); return
    x['b'] = pd.qcut(x[col], 5, labels=False, duplicates='drop')
    t = x.groupby('b')[fwd].agg(['size', 'mean', 'median'])
    base = x[fwd].mean()
    s = '  '.join('%d档 %+.2f%%' % (i + 1, 100*v) for i, v in t['mean'].items())
    print('%-22s %s   (基准 %+.2f%%)' % (label, s, 100*base))

print('=== 次日 10:30 卖出（09:45 买入）===')
q5('gap', label='高开幅度')
q5('pullback', label='开盘回落幅度')
q5('r0945', label='09:45涨幅')
q5('vr', label='09:45量比')
q5('slope', label='09:45->10:00斜率')
print()
print('=== 持有 5 天 ===')
q5('gap', 'fwd5', '高开幅度')
q5('pullback', 'fwd5', '开盘回落幅度')
q5('r0945', 'fwd5', '09:45涨幅')
q5('vr', 'fwd5', '09:45量比')
q5('slope', 'fwd5', '09:45->10:00斜率')

print('\n=== 组合：高开 + 回落 ===')
d2 = d.dropna(subset=['gap', 'pullback']).copy()
d2['combo'] = d2['gap'] - d2['pullback']
q5c = d2.dropna(subset=['combo'])
q5c['b'] = pd.qcut(q5c['combo'], 5, labels=False, duplicates='drop')
print(q5c.groupby('b').fwd1.agg(['size', 'mean']).assign(mean=lambda x: (100*x['mean']).round(3)).to_string())
