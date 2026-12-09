# -*- coding: utf-8 -*-
"""逐日模拟：跟随投顾推荐，按 D 策略实际交易"""
import sys, os, warnings
warnings.filterwarnings('ignore')
sys.path.insert(0, r'D:\DeepseekHarness\股票分析投资')
sys.path.insert(0, r'D:\DeepseekHarness\股票分析投资\.pylibs')
import pandas as pd, numpy as np
import engine as E, strategies, recs as R

p = E.load_panel()
feat = E.build_features(p)
W = dict(vr=-1.0, dd20=-0.9, mom5=-0.6)
feat = E.add_score(feat, W)
recs = E.load_recs()
last = max(feat['date'])
rb = recs[(recs['date'] < last) & (recs['date'] >= '2026-10-26')].copy()

prm = dict(strategies.REASONABLE)
tr, eq = E.simulate(feat, rb, prm)
tr = tr.sort_values('buy_date').reset_index(drop=True)

idx = feat.set_index(['date', 'code'])
CAP = 20000.0
cash = CAP
print('策略：D 高效率（单票10%%、一手超限放宽20%%、每日最多2只、评分>%.1f、次日10:30卖）' % prm['min_score'])
print('=' * 118)
print('%-11s %-8s %-7s %6s %6s %7s %8s %8s %9s %8s'
      % ('买入日', '代码', '名称', '买价', '股数', '金额', '占仓', '卖价', '盈亏', '累计'))
print('-' * 118)

by_date = {}
for _, r in tr.iterrows():
    by_date.setdefault(r['buy_date'], []).append(r)

for d in sorted(rb['date'].unique()):
    gave = rb[rb['date'] == d]
    daytr = by_date.get(d, [])
    bought = {x['code'] for x in daytr}
    buys_ok = 0
    for r in daytr:
        amt = r['cost']
        cash += r['pnl']
        print('%-11s %-8s %-7s %6.2f %6d %7.0f %7.1f%% %8.2f %+8.0f %9.0f'
              % (d, r['code'], str(r['name'])[:5], r['buy_px'], int(r['shares']), amt,
                 100*amt/CAP, r['sell_px'], r['pnl'], cash))
        buys_ok += 1
    skipped = []
    for _, r in gave.iterrows():
        if r['code'] in bought:
            continue
        try:
            a = idx.loc[(d, r['code'])]
        except KeyError:
            skipped.append(r['name'] + '(无数据)'); continue
        if not np.isfinite(a['o0945']) or a['o0945'] >= a['limit_up'] - 1e-9:
            skipped.append(r['name'] + '(涨停)')
        elif float(a['score']) < prm['min_score']:
            skipped.append(r['name'] + '(分低%.1f)' % a['score'])
        else:
            skipped.append(r['name'] + '(未入选)')
    if buys_ok == 0:
        print('%-11s %-8s —— 空仓  %s' % (d, '', ' / '.join(skipped)))
    elif skipped:
        print('%-11s %-8s 未买：%s' % ('', '', ' / '.join(skipped)))

print('=' * 118)
print('24 个推荐日，成交 %d 笔，期末 %.0f 元，总收益 %+.2f%%，胜率 %.1f%%，最大回撤 %.2f%%'
      % (len(tr), cash, 100*(cash/CAP-1), 100*(tr.pnl > 0).mean(),
         100*((eq.equity/eq.equity.cummax()-1).min())))
print('前 3 笔贡献 %.0f 元，占总盈亏 %.0f%%'
      % (tr.nlargest(3, 'pnl').pnl.sum(), 100*tr.nlargest(3, 'pnl').pnl.sum()/tr.pnl.sum()))
