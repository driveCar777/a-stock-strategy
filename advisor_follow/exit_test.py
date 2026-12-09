# -*- coding: utf-8 -*-
"""对比卖出规则：固定时点 vs 止盈止损 vs 多日持有

数据：109 只投顾池，2020-2026
买入：信号日 09:35
"""
import sys, os, warnings
warnings.filterwarnings('ignore')
sys.path.insert(0, r'D:\DeepseekHarness\股票分析投资')
sys.path.insert(0, r'D:\DeepseekHarness\股票分析投资\.pylibs')
import pandas as pd, numpy as np
from pool_2020_now import hist_pool, add_feat, POOL

CAP = 20000.0
MIN_COMM = 5.0


def load_all():
    h = add_feat(hist_pool(2020, 2025))
    p2 = pd.read_parquet(r'D:\DeepseekHarness\股票分析投资\panel2.parquet')
    p2['date'] = p2['date'].astype(str)
    p2 = p2[p2.code.isin(POOL)][['code', 'date', 'day_c', 'day_h', 'day_l', 'c0935', 'c1030',
                                 'c1500', 'o930', 'prev_close', 'limit_up', 'limit_down']]
    p = pd.concat([h, p2], ignore_index=True).sort_values(['code', 'date']).reset_index(drop=True)
    for c in ['dd20', 'mom5']:
        p[c + '_z'] = p.groupby('date')[c].transform(
            lambda s: (s - s.mean()) / s.std() if s.std() else 0.0)
    p['s'] = -0.9 * p['dd20_z'] - 0.6 * p['mom5_z']
    return p


def sim(p, top=2, hold=1, tp=None, sl=None, max_hold=5, cap=CAP, per_cap=0.10):
    dates = sorted(p['date'].unique())
    idx = p.set_index(['date', 'code'])
    # 预取每只票的日期序列，便于向后找第 k 天
    by_code = {c: g.set_index('date') for c, g in p.groupby('code')}
    dpos = {d: i for i, d in enumerate(dates)}
    grouped = {d: g for d, g in p.groupby('date', sort=False)}
    cash = cap; pos = {}; tr = []
    for i, d in enumerate(dates):
        # ---- 卖出检查 ----
        for c in list(pos):
            o = pos[c]
            k = i - o['bi']
            if k < 1: continue
            g = by_code.get(c)
            if g is None or d not in g.index: continue
            r = g.loc[d]
            bpx = o['px']; sh = o['sh']; out = o['out']
            px = None; reason = ''
            lo = float(r['day_l']); hi = float(r['day_h'])
            ld = float(r['limit_down'])
            if sl is not None and lo <= bpx * (1 - sl) + 1e-9:
                if bpx * (1 - sl) > ld + 1e-9:
                    px = bpx * (1 - sl); reason = 'sl'
            if px is None and tp is not None and hi >= bpx * (1 + tp) - 1e-9:
                px = bpx * (1 + tp); reason = 'tp'
            if px is None and k >= hold:
                px = float(r['c1030']); reason = 'time'
                if px <= ld + 1e-9: px = None      # 跌停卖不出
            if px is None and k >= max_hold:
                px = float(r['c1500']); reason = 'max'
            if px is None or not np.isfinite(px): continue
            amt = sh * px
            fee = max(MIN_COMM, amt*1e-4) + amt*1e-5 + amt*5e-4
            cash += amt - fee
            tr.append(dict(buy_date=o['b'], sell_date=d, code=c, pnl=(amt-fee)-out,
                           ret=((amt-fee)-out)/out, hold=k, reason=reason))
            del pos[c]
        # ---- 买入 ----
        day = grouped.get(d)
        if day is None or len(day) == 0: continue
        cand = day[(day.c0935 < day.limit_up - 1e-9)].sort_values('s', ascending=False)
        n = len(pos)
        for _, r in cand.iterrows():
            if n >= top: break
            c = r['code']
            if c in pos: continue
            px = float(r['c0935'])
            if not np.isfinite(px) or px <= 0: continue
            sh = int((cap*per_cap)//(px*100))*100
            if sh == 0 and px*100 <= cap*0.20+1e-9: sh = 100
            if sh <= 0: continue
            amt = sh*px; out = amt + max(MIN_COMM, amt*1e-4) + amt*1e-5
            if out > cash: continue
            cash -= out
            pos[c] = dict(bi=i, b=d, sh=sh, out=out, px=px); n += 1
    return pd.DataFrame(tr), cash


def rep(tag, t, cash):
    if len(t) == 0:
        print('%-30s 无交易' % tag); return
    print('%-30s %5d笔 期末%7.0f 总%+7.1f%% 均笔%+6.2f%% 平均持有%.1f天'
          % (tag, len(t), cash, 100*(cash/CAP-1), 100*t.ret.mean(), t.hold.mean()))


if __name__ == '__main__':
    p = load_all()
    print('池 %d 只，%d 天（%s ~ %s）\n' % (p.code.nunique(), p.date.nunique(), p.date.min(), p.date.max()))
    rep('A 次日10:30 固定卖（现行）', *sim(p, hold=1))
    rep('B 持有2天', *sim(p, hold=2))
    rep('C 持有3天', *sim(p, hold=3))
    rep('D 持有5天', *sim(p, hold=5))
    rep('E 止盈+5%/止损-3%/最多5天', *sim(p, hold=99, tp=0.05, sl=0.03, max_hold=5))
    rep('F 止盈+8%/止损-5%/最多5天', *sim(p, hold=99, tp=0.08, sl=0.05, max_hold=5))
    rep('G 止盈+10%/止损-5%/最多10天', *sim(p, hold=99, tp=0.10, sl=0.05, max_hold=10))
    rep('H 只止损-5%/最多5天', *sim(p, hold=99, sl=0.05, max_hold=5))
    rep('I 只止盈+8%/最多5天', *sim(p, hold=99, tp=0.08, max_hold=5))
