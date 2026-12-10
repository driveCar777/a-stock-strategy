# -*- coding: utf-8 -*-
"""独立审计：修正 OLD 策略的买入价（真实可成交价）+ 统一口径重跑四策略

核心修正：
  1. OLD 不再用 09:30 开盘价，改用「消息到达后第一个可成交分钟 open」
  2. 所有策略买入价统一为「信号确认后下一根 open」
  3. 账户权益用市值计价
  4. 退出统一为固定 5%/3%，T+1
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
MIN_DIR = r'E:\A股数据\1min_全市场'


def read_pq(p, columns=None):
    return pq.read_table(p, columns=columns).to_pandas()


recs = pd.read_csv(os.path.join(WS, 'wechat_recs.csv'), encoding='utf-8-sig')
recs['date'] = recs['date'].astype(str)
recs['hms'] = recs['send_time'].astype(str).str[11:19]
msg = {}
for _, r in recs.iterrows():
    for c in str(r['codes']).split():
        if c.isdigit() and len(c) == 6:
            msg[(r['date'], c)] = r['hms']

pat = pd.read_csv(os.path.join(OUT, 'pattern_analysis.csv'),
                  encoding='utf-8-sig', dtype={'stock_code': str})
perf = pd.read_csv(os.path.join(OUT, 'recommendation_performance_dataset.csv'),
                   encoding='utf-8-sig',
                   dtype={'stock_code': str, 'recommendation_date': str})
perf['date'] = perf['recommendation_date'].astype(str)
perf['stock_code'] = perf['stock_code'].astype(str).str.zfill(6)
perf = perf[['date', 'stock_code', 'prev_close', 'limit_ratio']]
df = pat.merge(perf, on=['date', 'stock_code'], how='left')
df['stock_code'] = df['stock_code'].astype(str).str.zfill(6)
df = df[df['can_buy'] == True].copy()
d26 = df[df['date'].astype(str).str.startswith('2026')].copy().reset_index(drop=True)
d26['msg_hms'] = d26.apply(lambda r: msg.get((r['date'], r['stock_code'])), axis=1)

MIN_CACHE = {}


def load_min(code):
    if code in MIN_CACHE:
        return MIN_CACHE[code]
    p = os.path.join(MIN_DIR, code + ('.SH' if code.startswith('6') else '.SZ') + '.parquet')
    if not os.path.exists(p):
        MIN_CACHE[code] = None
        return None
    d = read_pq(p)
    d['d'] = d['trade_time'].astype(str).str[:10].str.replace('-', '')
    d['hm'] = d['trade_time'].astype(str).str[11:16]
    MIN_CACHE[code] = d
    return d


def day_min(code, date):
    d = load_min(code)
    if d is None:
        return None
    m = d[d['d'] == date.replace('-', '')]
    return m.sort_values('hm').reset_index(drop=True) if len(m) else None


d25 = read_pq(os.path.join(r'D:\A股历史日线', '2025.parquet'))
p26f = os.path.join(OUT, 'daily_2026_subset.parquet')
d26d = read_pq(p26f) if os.path.exists(p26f) else None
d_all = pd.concat([d25, d26d], ignore_index=True) if d26d is not None else d25
d_all['code6'] = d_all['code'].astype(str).str[-6:]
d_all['d'] = d_all['date'].astype(str).str.replace('-', '', regex=False)
by_code = {c: g.set_index('d').sort_index() for c, g in d_all.groupby('code6')}

COMM, STAMP, TRANS, SLIP = 0.0001, 0.001, 0.00001, 0.001
fee_b = COMM + TRANS + SLIP
fee_s = COMM + TRANS + STAMP + SLIP


def calc_vwap(m):
    v = m['vol'].cumsum()
    a = m['amount'].cumsum()
    return (a / v.replace(0, np.nan)).fillna(m['close'])


def sig_A(m):
    if m is None or len(m) < 30:
        return None
    vw = calc_vwap(m)
    cl = m['close'].values
    lo = m['low'].values
    below, low_since = False, None
    for i in range(5, len(m)):
        if cl[i] / vw.iloc[i] - 1 <= -0.015:
            below = True
            low_since = lo[i] if low_since is None else min(low_since, lo[i])
        if below and low_since is not None:
            if cl[i] < low_since * 0.98:
                return None
            if i >= 3 and all(cl[j] >= vw.iloc[j] for j in range(i - 2, i + 1)):
                return i
    return None


def sig_B(m, ph):
    if m is None or len(m) < 30 or ph is None:
        return None
    cl = m['close'].values
    hi = m['high'].values
    lo = m['low'].values
    vol = m['vol'].values
    av = pd.Series(vol).rolling(20).mean().values
    broke = False
    for i in range(20, len(m)):
        if not broke:
            if hi[i] >= ph and (np.isnan(av[i]) or vol[i] >= 1.5 * av[i]):
                broke = True
        else:
            if lo[i] <= ph * 1.003:
                if i + 2 < len(m) and cl[i + 1] > ph and cl[i + 2] > ph:
                    return i + 2
    return None


def sig_C(m, pc):
    if m is None or len(m) < 30:
        return None
    cl = m['close'].values
    op = m['open'].values
    vol = m['vol'].values
    av = pd.Series(vol).rolling(15).mean().values
    for i in range(15, len(m)):
        g = cl[i] / pc - 1
        if not (0.02 <= g <= 0.07):
            continue
        if np.isnan(av[i]) or av[i] == 0 or vol[i] < 1.2 * av[i]:
            continue
        if i >= 5 and cl[i] > np.mean(cl[i - 5:i]) and cl[i] > op[i]:
            return i
    return None


def prev_high(code, date, days=20):
    g = by_code.get(code)
    if g is None:
        return None
    d = date.replace('-', '')
    idx = list(g.index)
    if d not in idx:
        return None
    pos = idx.index(d)
    if pos < 5:
        return None
    return float(g.iloc[max(0, pos - days):pos]['day_h'].max())


def first_buyable_idx(m, hms):
    """消息到达后第一个可成交分钟索引（保守 +1）"""
    if m is None or hms is None:
        return None
    hhmm = hms[:5]
    for i in range(len(m)):
        if m.iloc[i]['hm'] >= hhmm:
            return min(i + 1, len(m) - 1)
    return None


def simulate(code, date, buy_idx, m, tp=0.05, sl=0.03, max_hold=5):
    """T+1 退出：D1 起逐日 high/low 判定（日线级别，已是保守）"""
    g = by_code.get(code)
    if g is None:
        return None
    d = date.replace('-', '')
    idx = list(g.index)
    if d not in idx:
        return None
    pos = idx.index(d)
    bpx = float(m.iloc[buy_idx]['open'])
    for k in range(1, max_hold + 1):
        if pos + k >= len(idx):
            break
        row = g.iloc[pos + k]
        hit_tp = row['day_h'] >= bpx * (1 + tp)
        hit_sl = row['day_l'] <= bpx * (1 - sl)
        if hit_tp and hit_sl:
            return bpx * (1 - sl), idx[pos + k], bpx, True
        if hit_tp:
            return bpx * (1 + tp), idx[pos + k], bpx, False
        if hit_sl:
            return bpx * (1 - sl), idx[pos + k], bpx, False
    last = min(pos + max_hold, len(idx) - 1)
    return float(g.iloc[last]['day_c']), idx[last], bpx, False


print('=' * 88)
print('统一口径重跑四策略（修正买入价）')
print('=' * 88)
print('  修正点:')
print('    1. OLD 用「消息后第一个可成交分钟 open」而非 09:30 开盘价')
print('    2. A/B/C 用「信号后下一根 open」而非信号根 close')
print('    3. 统一 TP=5% / SL=3% / 最长5日 / T+1')
print()

STRATS = ['OLD_消息后买入', 'A_VWAP回归', 'B_突破回踩', 'C_强势延续']
recs_out = []
for sname in STRATS:
    n_sig = n_trade = 0
    for _, r in d26.iterrows():
        code, date = r['stock_code'], r['date']
        m = day_min(code, date)
        if m is None or len(m) < 30:
            continue
        if sname == 'OLD_消息后买入':
            bi = first_buyable_idx(m, r['msg_hms'])
        elif sname == 'A_VWAP回归':
            i = sig_A(m)
            bi = i + 1 if i is not None and i + 1 < len(m) else None
        elif sname == 'B_突破回踩':
            i = sig_B(m, prev_high(code, date))
            bi = i + 1 if i is not None and i + 1 < len(m) else None
        else:
            i = sig_C(m, r['prev_close'])
            bi = i + 1 if i is not None and i + 1 < len(m) else None
        if bi is None:
            continue
        n_sig += 1
        res = simulate(code, date, bi, m)
        if res is None:
            continue
        sell_px, sell_day, bpx, ambig = res
        gross = sell_px / bpx - 1
        net = (1 + gross) * (1 - fee_b) * (1 - fee_s) - 1
        n_trade += 1
        recs_out.append(dict(strategy=sname, date=date, code=code,
                             buy_day=date.replace('-', ''), sell_day=sell_day,
                             buy_px=bpx, sell_px=sell_px, net=net, ambiguous=ambig))
    print('  %-18s 信号 %2d  成交 %2d' % (sname, n_sig, n_trade))

td = pd.DataFrame(recs_out)
print('\n  逐笔收益:')
print('  %-18s %5s %10s %10s %8s' % ('策略', 'n', '均值', '中位', '胜率'))
for s, g in td.groupby('strategy'):
    print('  %-18s %5d %+9.2f%% %+9.2f%% %7.1f%%'
          % (s, len(g), 100 * g['net'].mean(), 100 * g['net'].median(),
             100 * (g['net'] > 0).mean()))

td.to_csv(os.path.join(OUT, 'audit_corrected_strategies.csv'),
          index=False, encoding='utf-8-sig')

# ---------------- 账户模拟（市值计价） ----------------
print('\n' + '=' * 88)
print('账户模拟（修正后，市值计价）')
print('=' * 88)
close_px = {(r['code6'], r['d']): r['day_c'] for _, r in d_all.iterrows()}
all_days = sorted(d_all['d'].unique())
INIT, COMM_MIN = 5000.0, 5.0


def bfee(a):
    return max(a * 0.0001, COMM_MIN) + a * 0.00001


def sfee(a):
    return max(a * 0.0001, COMM_MIN) + a * 0.00001 + a * 0.001


def run_acct(sub):
    by_buy = {d: g for d, g in sub.groupby('buy_day')}
    days = sorted(set(by_buy) | set(sub['sell_day']))
    if not days:
        return None
    cal = [d for d in all_days if days[0] <= d <= days[-1]]
    cash, pos, trades, eq = INIT, [], [], []
    for d in cal:
        keep = []
        for p in pos:
            if p['sell_day'] == d:
                gr = p['sh'] * p['sell_px'] * (1 - SLIP)
                cash += gr - sfee(gr)
                trades.append(dict(pnl=(gr - sfee(gr)) - p['cost']))
            else:
                keep.append(p)
        pos = keep
        for _, r in (by_buy.get(d).iterrows() if d in by_buy else []):
            if len(pos) >= 2:
                break
            px = r['buy_px'] * (1 + SLIP)
            budget = cash / max(1, 2 - len(pos))
            lots = int(budget // (px * 100))
            if lots <= 0:
                continue
            sh = lots * 100
            amt = sh * px
            fee = bfee(amt)
            if amt + fee > cash:
                lots -= 1
                if lots <= 0:
                    continue
                sh = lots * 100
                amt = sh * px
                fee = bfee(amt)
            cash -= amt + fee
            pos.append(dict(code=r['code'], sh=sh, cost=amt + fee,
                            sell_day=r['sell_day'], sell_px=r['sell_px']))
        mv = sum(p['sh'] * close_px.get((p['code'], d), p['cost'] / p['sh']) for p in pos)
        eq.append(dict(day=d, equity=cash + mv))
    e = pd.DataFrame(eq)
    tr = pd.DataFrame(trades)
    return dict(final=e['equity'].iloc[-1], ret=e['equity'].iloc[-1] / INIT - 1,
                dd=(e['equity'] / e['equity'].cummax() - 1).min(),
                n=len(tr), win=(tr['pnl'] > 0).mean() if len(tr) else 0)


print('  %-18s %10s %10s %10s %6s %8s' % ('策略', '期末', '收益', '回撤', '交易', '胜率'))
summary = []
for s, g in td.groupby('strategy'):
    r = run_acct(g)
    if r:
        summary.append(dict(strategy=s, **r))
        print('  %-18s %10.2f %+9.2f%% %9.2f%% %6d %7.1f%%'
              % (s, r['final'], 100 * r['ret'], 100 * r['dd'], r['n'], 100 * r['win']))

pd.DataFrame(summary).to_csv(os.path.join(OUT, 'audit_corrected_account.csv'),
                             index=False, encoding='utf-8-sig')
print('\n已保存 audit_corrected_strategies.csv / audit_corrected_account.csv')
