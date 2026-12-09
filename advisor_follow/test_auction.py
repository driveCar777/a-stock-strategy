# -*- coding: utf-8 -*-
"""竞价数据能否改善选票"""
import sys, warnings
warnings.filterwarnings('ignore')
sys.path.insert(0, r'D:\DeepseekHarness\股票分析投资\.pylibs')
sys.path.insert(0, r'D:\DeepseekHarness\股票分析投资')
import pandas as pd, numpy as np
import validate_rule as V

p = pd.concat([V.load_2025(), V.load_2026()], ignore_index=True).dropna(subset=['prev_close', 'o', 'nxt'])
p = p[(p.prev_close > 0) & (p.o > 0)]
p['ret'] = p.nxt / p.o - 1

a = pd.read_parquet(r'E:\A股数据\auction_open\2025.parquet')
a['code'] = a.ts_code.str[:6]
a['date'] = a.trade_date.astype(str)
a['date'] = a.date.str[:4] + '-' + a.date.str[4:6] + '-' + a.date.str[6:8]
a = a.sort_values(['code', 'date']).reset_index(drop=True)
g = a.groupby('code')
a['av5'] = g['vol'].transform(lambda s: s.shift(1).rolling(5, min_periods=3).mean())
a['aa5'] = g['amount'].transform(lambda s: s.shift(1).rolling(5, min_periods=3).mean())
a['avr'] = a['vol'] / a['av5']
a['ashare'] = a['amount'] / a['aa5']
a['auc_px'] = a['close']

pc = pd.read_parquet(r'D:\A股历史日线2\2025.parquet')
pc['code'] = pc['code'].astype(str).str.lower().str.replace('sz', '', regex=False).str.replace('sh', '', regex=False)
pc['date'] = pc['date'].astype(str)
pc = pc.sort_values(['code','date']).reset_index(drop=True)
pc['prev_close'] = pc.groupby('code')['day_c'].shift(1)
pcm = pc.set_index(['date', 'code'])['prev_close'].to_dict()
a['pc'] = [pcm.get((d, c), np.nan) for d, c in zip(a.date, a.code)]
a['auc_gap'] = a['auc_px'] / a['pc'] - 1

recs = pd.read_csv(r'D:\DeepseekHarness\股票分析投资\wechat_recs.csv', encoding='utf-8-sig')
rows = []
for _, r in recs.iterrows():
    for c in str(r['codes']).split():
        rows.append((r['date'], c))
kk = pd.DataFrame(rows, columns=['date', 'code']).drop_duplicates()
d = kk.merge(p, on=['date', 'code'])
d = d.merge(a[['date', 'code', 'avr', 'ashare', 'auc_gap', 'vol', 'amount']], on=['date', 'code'], how='left')
d['gap'] = d.o/d.prev_close - 1
d['ret'] = d.nxt/d.o - 1
d = d[d.gap <= 0.09]
print('推荐票 %d 笔，有竞价数据 %d 笔\n' % (len(d), d.avr.notna().sum()))

print('=== 竞价量比分组 ===')
d['vb'] = pd.cut(d.avr, [0, 0.5, 1, 2, 4, 100], labels=['<0.5', '0.5-1', '1-2', '2-4', '>4'])
print(d.groupby('vb', observed=True).apply(lambda x: pd.Series({
    'n': len(x), '毛收益%': round(100 * x.ret.mean(), 2), '胜率%': round(100 * (x.ret > 0).mean(), 1)})).to_string())

print('\n=== 竞价金额占比分组 ===')
d['ab'] = pd.cut(d.ashare, [0, 0.5, 1, 2, 4, 100], labels=['<0.5', '0.5-1', '1-2', '2-4', '>4'])
print(d.groupby('ab', observed=True).apply(lambda x: pd.Series({
    'n': len(x), '毛收益%': round(100 * x.ret.mean(), 2), '胜率%': round(100 * (x.ret > 0).mean(), 1)})).to_string())

print('\n=== 跳空规则 × 竞价量比 ===')
sub = d[d.avr.notna()].copy()
for name, m in [('跳空≤1%', sub.gap <= 0.01),
                ('跳空5~9%', (sub.gap >= 0.05) & (sub.gap < 0.09)),
                ('跳空1~5%', (sub.gap > 0.01) & (sub.gap < 0.05))]:
    s = sub[m]
    if len(s) < 5:
        continue
    hi = s[s.avr >= 1]
    lo = s[s.avr < 1]
    print('  %-10s 全部 %3d笔 %+.2f%% | 量比≥1 %3d笔 %+.2f%% | 量比<1 %3d笔 %+.2f%%'
          % (name, len(s), 100 * s.ret.mean(),
             len(hi), 100 * hi.ret.mean() if len(hi) else 0,
             len(lo), 100 * lo.ret.mean() if len(lo) else 0))

print('\n=== 竞价涨幅(独立于开盘跳空) ===')
d['ag'] = pd.cut(d.auc_gap, [-1, -0.01, 0, 0.02, 0.05, 0.09, 1],
                 labels=['低开', '0~2%', '2~5%', '5~9%', '>9%', 'X']) if False else None
d['ag'] = pd.cut(d.auc_gap, [-1, -0.01, 0.02, 0.05, 0.09, 1], labels=['≤-1%', '-1~2%', '2~5%', '5~9%', '>9%'])
print(d.groupby('ag', observed=True).apply(lambda x: pd.Series({
    'n': len(x), '毛收益%': round(100 * x.ret.mean(), 2), '胜率%': round(100 * (x.ret > 0).mean(), 1)})).to_string())
