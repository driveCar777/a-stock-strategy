# -*- coding: utf-8 -*-
"""投顾审计回测引擎

规则：
  资金 2 万；单票仓位上限 10%，若 1 手必然超 10% 则放宽到 20%；
  收到推荐后 9:45 第一个可成交价买入；目标持有 N 个交易日，最长 5 日；
  涨停买不进、跌停卖不出；佣金万1（最低 5 元）、卖出印花税 0.05%、过户费 0.001%。
"""

import sys, os, warnings
warnings.filterwarnings('ignore')
sys.path.insert(0, r'D:\DeepseekHarness\股票分析投资\.pylibs')
sys.path.insert(0, r'D:\DeepseekHarness\股票分析投资')

import pandas as pd, numpy as np

CAPITAL = 20000.0
COMM_RATE = 0.0001
MIN_COMM = 5.0
STAMP = 0.0005
TRANSFER = 0.00001

PANEL = r'D:\DeepseekHarness\股票分析投资\panel.parquet'

def load_panel():
    p = pd.read_parquet(PANEL)
    p['date'] = p['date'].astype(str)
    return p

def load_recs():
    import recs
    rows = [dict(date=d, code=recs.ts_code(c6), name=n) for d, c6, n in recs.flat()]
    df = pd.DataFrame(rows)
    df['rank_in_list'] = df.groupby('date').cumcount() + 1
    return df

# ---------------- 特征（严格只用当日 09:45 及之前的信息） ----------------
def build_features(p):
    p = p.sort_values(['code', 'date']).reset_index(drop=True)
    gb = p.groupby('code', sort=False)
    p['pc'] = p['prev_close']
    p['atr'] = (p['day_h'] - p['day_l']) / p['pc']
    p['h20max'] = gb['day_h'].transform(lambda s: s.shift(1).rolling(20, min_periods=10).max())
    p['v5'] = gb['v0945'].transform(lambda s: s.shift(1).rolling(5, min_periods=3).mean())
    p['amp5'] = gb['atr'].transform(lambda s: s.shift(1).rolling(5, min_periods=3).mean())
    p['c5'] = gb['day_c'].transform(lambda s: s.shift(6))
    p['c20'] = gb['day_c'].transform(lambda s: s.shift(21))

    p['gap930'] = p['o930'] / p['pc'] - 1
    p['gap945'] = p['o0945'] / p['pc'] - 1
    p['intra'] = p['o0945'] / p['c0930'] - 1
    p['mom5'] = p['pc'] / p['c5'] - 1
    p['mom20'] = p['pc'] / p['c20'] - 1
    p['vr'] = p['v0945'] / p['v5']
    p['dd20'] = p['pc'] / p['h20max'] - 1
    return p

def add_score(feat, w):
    """按 z-score 加权合成打分"""
    z = pd.DataFrame(index=feat.index)
    for c in w:
        s = feat[c].astype(float)
        sd = s.std()
        z[c] = (s - s.mean()) / sd if sd and sd > 0 else 0.0
    feat = feat.copy()
    feat['score'] = sum(z[c] * w[c] for c in w)
    return feat

# ---------------- 成交判定 ----------------
SELL_COL = {'open': 'o930', '0945': 'o0945', '1030': 'c1030', 'close': 'c1500'}

def can_buy(r):
    return np.isfinite(r['o0945']) and r['o0945'] < r['limit_up'] - 1e-9

def sell_price(r, when):
    px = r[SELL_COL[when]]
    if not np.isfinite(px):
        return None
    if px <= r['limit_down'] + 1e-9:
        return None
    return float(px)

def buy_fee(amt, min_comm):
    return max(min_comm, amt * COMM_RATE)

def sell_fee(amt, min_comm):
    return max(min_comm, amt * COMM_RATE) + amt * STAMP + amt * TRANSFER

# ---------------- 主循环 ----------------
def simulate(feat, recs, params):
    cap = params.get('capital', CAPITAL)
    per_cap = params['per_stock']
    total_cap = params['total_pos']
    max_n = params['max_stocks']
    target_hold = params['target_hold']
    sell_when = params['sell_time']
    select = params.get('select', 'order')
    min_comm = params.get('min_commission', MIN_COMM)
    allow_overflow = params.get('allow_overflow', True)
    min_score = params.get('min_score', -1e9)

    start = params.get('start_date')
    if start:
        feat = feat[feat['date'] >= start]
        recs = recs[recs['date'] >= start]

    dates = sorted(feat['date'].unique())
    dpos = {d: i for i, d in enumerate(dates)}
    idx = feat.set_index(['date', 'code'])
    rec_by_date = {d: g for d, g in recs.groupby('date')}
    sell_first = sell_when in ('open', '0945')

    cash = cap
    pos = {}
    trades = []
    equity = []

    def row(d, c):
        try:
            return idx.loc[(d, c)]
        except KeyError:
            return None

    def do_sells(d):
        nonlocal cash
        for c in list(pos):
            p = pos[c]
            held = dpos[d] - dpos[p['buy_date']]
            if held < target_hold:
                continue
            r = row(d, c)
            if r is None:
                p['blocked'] += 1; continue
            px = sell_price(r, sell_when)
            if px is None:
                p['blocked'] += 1; continue
            amt = p['shares'] * px
            fee = sell_fee(amt, min_comm)
            cash += amt - fee
            pnl = (amt - fee) - p['cost_out']
            trades.append(dict(code=c, name=p['name'], buy_date=p['buy_date'], buy_px=p['buy_px'],
                               shares=p['shares'], cost=p['cost_in'], sell_date=d, sell_px=px,
                               fee_buy=p['fee_buy'], fee_sell=fee, pnl=pnl,
                               pnl_pct=pnl / p['cost_out'], hold_days=held,
                               blocked_days=p['blocked'],
                               exit_reason='target' if held == target_hold else 'blocked_delay'))
            del pos[c]

    def do_buys(d):
        nonlocal cash
        if d not in rec_by_date:
            return
        rows = []
        for _, rec in rec_by_date[d].iterrows():
            r = row(d, rec['code'])
            if r is None or not can_buy(r):
                continue
            if select == 'score' and float(r['score']) < min_score:
                continue
            rows.append((rec, r))
        if not rows:
            return
        if select == 'score':
            rows.sort(key=lambda x: -float(x[1]['score']))
        else:
            rows.sort(key=lambda x: x[0]['rank_in_list'])

        deployed = sum(p['cost_out'] for p in pos.values())
        n = 0
        for rec, r in rows:
            if n >= max_n:
                break
            price = float(r['o0945'])
            shares = int((cap * per_cap) // (price * 100)) * 100
            if shares == 0 and allow_overflow and price * 100 <= cap * 0.20 + 1e-9:
                shares = 100
            if shares <= 0:
                continue
            while shares > 0:
                amt = shares * price
                out = amt + buy_fee(amt, min_comm)
                if out <= cash + 1e-9 and deployed + out <= cap * total_cap + 1e-9:
                    break
                shares -= 100
            if shares <= 0:
                continue
            fee = buy_fee(amt, min_comm)
            out = amt + fee
            cash -= out
            deployed += out
            pos[rec['code']] = dict(name=rec['name'], shares=shares, buy_date=d, buy_px=price,
                                    cost_in=amt, cost_out=out, fee_buy=fee, blocked=0)
            n += 1

    for d in dates:
        if sell_first:
            do_sells(d); do_buys(d)
        else:
            do_buys(d); do_sells(d)
        mv = 0.0
        for c, p in pos.items():
            r = row(d, c)
            mv += p['shares'] * (float(r['day_c']) if r is not None else p['buy_px'])
        equity.append(dict(date=d, cash=cash, mv=mv, equity=cash + mv, n_pos=len(pos)))

    d = dates[-1]
    for c in list(pos):
        p = pos[c]
        r = row(d, c)
        px = float(r['day_c']) if r is not None else p['buy_px']
        amt = p['shares'] * px
        fee = sell_fee(amt, min_comm)
        cash += amt - fee
        trades.append(dict(code=c, name=p['name'], buy_date=p['buy_date'], buy_px=p['buy_px'],
                           shares=p['shares'], cost=p['cost_in'], sell_date=d, sell_px=px,
                           fee_buy=p['fee_buy'], fee_sell=fee,
                           pnl=(amt - fee) - p['cost_out'], pnl_pct=((amt - fee) - p['cost_out']) / p['cost_out'],
                           hold_days=dpos[d] - dpos[p['buy_date']], blocked_days=p['blocked'],
                           exit_reason='end_of_data'))
        del pos[c]
    if equity:
        equity[-1]['cash'] = cash
        equity[-1]['equity'] = cash
    return pd.DataFrame(trades), pd.DataFrame(equity)

def metrics(trades, equity, cap=CAPITAL):
    if len(trades) == 0:
        return dict(n=0, total_ret=0.0, win_rate=0.0, avg_pnl=0.0, avg_ret=0.0,
                    maxdd=0.0, pf=0.0, avg_hold=0.0, final=cap)
    eq = equity['equity'].values.astype(float)
    peak = np.maximum.accumulate(eq)
    dd = float((eq / peak - 1).min())
    wins = trades[trades.pnl > 0]
    losses = trades[trades.pnl <= 0]
    ls = abs(losses.pnl.sum())
    pf = float(wins.pnl.sum() / ls) if ls > 0 else float('inf')
    return dict(n=len(trades), total_ret=float(eq[-1] / cap - 1),
                win_rate=float(len(wins) / len(trades)), avg_pnl=float(trades.pnl.mean()),
                avg_ret=float(trades.pnl_pct.mean()), maxdd=dd, pf=pf,
                avg_hold=float(trades.hold_days.mean()), final=float(eq[-1]))

