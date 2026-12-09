# -*- coding: utf-8 -*-
"""干净的事件驱动回测引擎

设计要点：
  1. 持仓用 buy_idx 记录，卖出按交易日索引推进，不会漏
  2. 卖不掉（停牌/跌停）累计 stuck，超过 max_stuck 天按最后已知收盘强平，保证释放
  3. 同一代码不会重复买入（防止资金泄漏）
  4. 结束时核对：期末现金 = 初始资金 + Σ盈亏
"""
import pandas as pd, numpy as np

CAP = 20000.0
MIN_COMM = 5.0


def run_bt(df, score_col, top=2, buy_col='c0935', sell_col='c1030',
           cap=CAP, per_cap=0.10, allow_overflow=True, overflow_cap=0.20,
           min_comm=MIN_COMM, max_stuck=20, ascending=False):
    df = df[df[score_col].notna()]
    dates = sorted(df['date'].unique())
    grouped = {d: g.set_index('code') for d, g in
               df.groupby('date', sort=False) if True}
    grouped = {d: g[~g.index.duplicated()] for d, g in grouped.items()}

    cash = cap
    pos = {}
    trades = []
    last_px = {}

    for i, d in enumerate(dates):
        day = grouped.get(d)
        if day is None:
            continue

        # ---------- 卖 ----------
        for c in list(pos):
            o = pos[c]
            if o['bi'] >= i:
                continue
            px = np.nan
            r = None
            if c in day.index:
                r = day.loc[c]
                last_px[c] = float(r['day_c'])
                p = float(r[sell_col])
                if np.isfinite(p) and p > float(r['limit_down']) + 1e-9:
                    px = p
            if not np.isfinite(px):
                o['stuck'] += 1
                if o['stuck'] <= max_stuck:
                    continue
                px = last_px.get(c, o['px'])      # 强制平仓，释放仓位
            amt = o['sh'] * px
            fee = max(min_comm, amt * 1e-4) + amt * 1e-5 + amt * 5e-4
            cash += amt - fee
            trades.append(dict(buy_date=o['b'], sell_date=d, code=c, sh=o['sh'],
                               buy_px=o['px'], sell_px=px, out=o['out'],
                               pnl=(amt - fee) - o['out'],
                               ret=((amt - fee) - o['out']) / o['out'],
                               hold=i - o['bi'], forced=int(o['stuck'] > max_stuck)))
            del pos[c]

        # ---------- 买 ----------
        n = len(pos)
        if n >= top:
            continue
        cand = day[(day[buy_col] < day['limit_up'] - 1e-9)]
        if len(cand) == 0:
            continue
        cand = cand.sort_values(score_col, ascending=ascending)
        for c, r in cand.iterrows():
            if n >= top:
                break
            if c in pos:
                continue
            px = float(r[buy_col])
            if not np.isfinite(px) or px <= 0:
                continue
            sh = int((cap * per_cap) // (px * 100)) * 100
            if sh == 0 and allow_overflow and px * 100 <= cap * overflow_cap + 1e-9:
                sh = 100
            if sh <= 0:
                continue
            amt = sh * px
            out = amt + max(min_comm, amt * 1e-4) + amt * 1e-5
            if out > cash:
                continue
            cash -= out
            pos[c] = dict(bi=i, b=d, sh=sh, out=out, px=px, stuck=0)
            last_px[c] = px
            n += 1

    # ---------- 期末全部平仓 ----------
    if pos:
        last = dates[-1]
        day = grouped.get(last)
        for c in list(pos):
            o = pos[c]
            px = last_px.get(c, o['px'])
            amt = o['sh'] * px
            fee = max(min_comm, amt * 1e-4) + amt * 1e-5 + amt * 5e-4
            cash += amt - fee
            trades.append(dict(buy_date=o['b'], sell_date=last, code=c, sh=o['sh'],
                               buy_px=o['px'], sell_px=px, out=o['out'],
                               pnl=(amt - fee) - o['out'],
                               ret=((amt - fee) - o['out']) / o['out'],
                               hold=len(dates) - 1 - o['bi'], forced=1))

    t = pd.DataFrame(trades)
    # 资金核对
    if len(t):
        chk = cap + t.pnl.sum()
        if abs(chk - cash) > 1.0:
            print('  ⚠ 资金核对不一致: %.2f vs %.2f' % (chk, cash))
    return t, cash


def report(tag, t, cash, cap=CAP):
    if len(t) == 0:
        print('%-32s 无交易' % tag); return None
    t = t.copy(); t['y'] = t.buy_date.str[:4]
    win = (t.ret > 0).mean()
    print('%-32s %5d笔 期末%7.0f 总%+7.1f%% 均笔%+6.2f%% 胜率%5.1f%% 强平%d'
          % (tag, len(t), cash, 100*(cash/cap-1), 100*t.ret.mean(), 100*win, t.forced.sum()))
    by_n = t.groupby('y').size()
    by_r = t.groupby('y').ret.mean()
    print('    ' + '  '.join('%s:%d笔/%+.2f%%' % (y, by_n[y], 100*by_r[y]) for y in by_n.index))
    return t
