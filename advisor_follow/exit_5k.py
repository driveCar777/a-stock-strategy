# -*- coding: utf-8 -*-
"""5000 元全仓版：对比固定卖出 vs 延长持有 vs 止盈"""
import sys, warnings
warnings.filterwarnings('ignore')
sys.path.insert(0, r'D:\DeepseekHarness\股票分析投资')
sys.path.insert(0, r'D:\DeepseekHarness\股票分析投资\.pylibs')
import pandas as pd, numpy as np
import engine as E

CAP = 5000.0
MIN_COMM = 5.0

p = E.load_panel()
feat = E.build_features(p)
feat = E.add_score(feat, dict(vr=-1.0, dd20=-0.9, mom5=-0.6))
recs = E.load_recs(); last = max(feat['date'])
rb = set(recs[(recs['date'] < last) & (recs['date'] >= '2026-10-26')]['date'])

dates = sorted(feat['date'].unique())
grouped = {d: g.set_index('code') for d, g in feat.groupby('date', sort=False)}
grouped = {d: g[~g.index.duplicated()] for d, g in grouped.items()}
dpos = {d: i for i, d in enumerate(dates)}


def sim(hold=1, tp=None, max_hold=5, buy='o0945', cap=CAP, max_stuck=10):
    cash = cap; pos = {}; tr = []; last_px = {}
    for i, d in enumerate(dates):
        day = grouped[d]
        # 卖
        for c in list(pos):
            o = pos[c]
            k = i - o['bi']
            if k < 1: continue
            r = day.loc[c] if c in day.index else None
            if r is None:
                o['stuck'] += 1
                if o['stuck'] > max_stuck:
                    px = last_px.get(c, o['px'])
                    amt = o['sh']*px; fee = max(MIN_COMM, amt*1e-4)+amt*1e-5+amt*5e-4
                    cash += amt-fee
                    tr.append(dict(buy_date=o['b'], sell_date=d, code=c, pnl=(amt-fee)-o['out'],
                                   ret=((amt-fee)-o['out'])/o['out'], hold=k, why='force'))
                    del pos[c]
                continue
            last_px[c] = float(r['day_c'])
            lo, hi = float(r['day_l']), float(r['day_h'])
            ld = float(r['limit_down'])
            px = None; why = ''
            if tp is not None and hi >= o['px']*(1+tp) - 1e-9:
                px = o['px']*(1+tp); why = 'tp'
            if px is None and k >= hold:
                c1 = float(r['c1030'])
                if c1 > ld + 1e-9:
                    px = c1; why = 'time'
            if px is None and k >= max_hold:
                px = float(r['day_c']); why = 'max'
            if px is None:
                o['stuck'] += 1
                continue
            amt = o['sh']*px; fee = max(MIN_COMM, amt*1e-4)+amt*1e-5+amt*5e-4
            cash += amt-fee
            tr.append(dict(buy_date=o['b'], sell_date=d, code=c, pnl=(amt-fee)-o['out'],
                           ret=((amt-fee)-o['out'])/o['out'], hold=k, why=why))
            del pos[c]
        # 买（只在投顾推荐日）
        if d not in rb or pos: continue
        cand = day[(day[buy] < day.limit_up - 1e-9) & day['score'].notna()]
        if len(cand) == 0: continue
        cand = cand.sort_values('score', ascending=False)
        for c, r in cand.iterrows():
            px = float(r[buy])
            if not np.isfinite(px) or px <= 0: continue
            sh = int(cap // (px*100))*100
            if sh <= 0: continue
            amt = sh*px; out = amt + max(MIN_COMM, amt*1e-4) + amt*1e-5
            if out > cash: continue
            cash -= out
            pos[c] = dict(bi=i, b=d, sh=sh, out=out, px=px, stuck=0); last_px[c] = px
            break
    return pd.DataFrame(tr), cash


print('投顾 24 个推荐日 · 5000 元 · 全仓 1 只 · 买入 09:45')
print('%-30s %4s %9s %9s %8s %7s' % ('卖出规则', '笔数', '期末', '总收益', '均笔', '平均持有'))
for tag, kw in [
    ('A 次日10:30（现行）', dict(hold=1)),
    ('B 持有2天', dict(hold=2)),
    ('C 持有3天', dict(hold=3)),
    ('D 持有5天', dict(hold=5)),
    ('E 持有10天', dict(hold=10, max_hold=10)),
    ('F 止盈+8%，最多5天', dict(hold=5, tp=0.08)),
    ('G 止盈+15%，最多5天', dict(hold=5, tp=0.15)),
]:
    t, c = sim(**kw)
    if len(t) == 0:
        print('%-30s 无交易' % tag); continue
    print('%-30s %4d %9.0f %+8.2f%% %+7.2f%% %6.1f天'
          % (tag, len(t), c, 100*(c/CAP-1), 100*t.ret.mean(), t.hold.mean()))
