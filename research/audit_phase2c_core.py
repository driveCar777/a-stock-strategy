# -*- coding: utf-8 -*-
"""阶段2第三步 独立审计：任务1+2 核心缺陷验证

不修改原脚本，独立计算并对比。
"""
import os
import sys
import pandas as pd
import numpy as np
import json

WS = r'D:\DeepseekHarness\股票分析投资'
sys.path.insert(0, WS)
sys.path.insert(0, os.path.join(WS, '.pylibs'))
sys.path.insert(0, r'C:\Users\Phoenix\.pylibs')
import pyarrow.parquet as pq

OUT = os.path.join(WS, 'research', 'output')
DOCS = os.path.join(WS, 'docs', 'advisor_decision_system')
MIN_DIR = r'E:\A股数据\1min_全市场'


def read_pq(p, columns=None):
    return pq.read_table(p, columns=columns).to_pandas()


# ---------- 载入推荐 ----------
recs = pd.read_csv(os.path.join(WS, 'wechat_recs.csv'), encoding='utf-8-sig')
recs['date'] = recs['date'].astype(str)
recs['hm'] = recs['send_time'].astype(str).str[11:16]

pat = pd.read_csv(os.path.join(OUT, 'pattern_analysis.csv'),
                  encoding='utf-8-sig', dtype={'stock_code': str})
perf = pd.read_csv(os.path.join(OUT, 'recommendation_performance_dataset.csv'),
                   encoding='utf-8-sig',
                   dtype={'stock_code': str, 'recommendation_date': str})
perf['date'] = perf['recommendation_date'].astype(str)
perf['stock_code'] = perf['stock_code'].astype(str).str.zfill(6)
perf = perf[['date', 'stock_code', 'prev_close', 'limit_ratio', 'open_gap']]
df = pat.merge(perf, on=['date', 'stock_code'], how='left')
df['stock_code'] = df['stock_code'].astype(str).str.zfill(6)
df = df[df['can_buy'] == True].copy()
df26 = df[df['date'].astype(str).str.startswith('2026')].copy()

print('=' * 88)
print('任务1前置：推荐消息到达时间 vs 09:30 开盘价可否成交')
print('=' * 88)

# 关联回推荐消息时间
msg_time = {}
for _, r in recs.iterrows():
    for c in str(r['codes']).split():
        if c.isdigit() and len(c) == 6:
            msg_time[(r['date'], c)] = r['hm']

df26['msg_hm'] = df26.apply(
    lambda r: msg_time.get((r['date'], r['stock_code']), None), axis=1)
print('  2026 样本: %d' % len(df26))
print('  能关联到消息时间: %d' % df26['msg_hm'].notna().sum())
print()
print('  消息到达时间分布:')
vc = df26['msg_hm'].value_counts().sort_index()
for hm, n in vc.items():
    flag = '  ← 晚于09:25，无法参与集合竞价' if hm and hm > '09:25' else ''
    print('    %s: %3d%s' % (hm, n, flag))

late = df26[df26['msg_hm'].apply(lambda x: bool(x) and x > '09:25')]
print()
print('  ⚠️ 晚于 09:25 的推荐: %d / %d (%.1f%%)' %
      (len(late), len(df26), 100 * len(late) / len(df26)))
print('  这些推荐【不可能】以 09:30 开盘价成交（集合竞价 09:25 已结束）')

# 保存
df26[['date', 'stock_code', 'msg_hm', 'open_gap']].to_csv(
    os.path.join(OUT, 'audit_msg_time.csv'), index=False, encoding='utf-8-sig')

# ---------- 任务2：未来函数验证 ----------
print('\n' + '=' * 88)
print('任务2：策略买入价是否存在未来函数')
print('=' * 88)
print('''
原代码：
  A: return (i, closes[i])        <- 用第 i 根收盘价判定，又用该收盘价买入
  B: return (i+2, closes[i+2])    <- 同上
  C: return (i, closes[i])        <- 同上

问题：第 i 根 K 线的 close 只有在该分钟结束时才知道。
      用同根 close 成交 = 未来函数。
      正确做法：信号在第 i 根收盘确认，买入在第 i+1 根 open。
''')

# 量化影响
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


# 复现策略 A（原版 vs 修正版）
def calc_vwap(m):
    vol = m['vol'].cumsum()
    amt = m['amount'].cumsum()
    return (amt / vol.replace(0, np.nan)).fillna(m['close'])


def strat_A_orig(m):
    if m is None or len(m) < 30:
        return None
    vwap = calc_vwap(m)
    closes = m['close'].values
    lows = m['low'].values
    below = False
    low_since = None
    for i in range(5, len(m)):
        dev = closes[i] / vwap.iloc[i] - 1
        if dev <= -0.015:
            below = True
            low_since = lows[i] if low_since is None else min(low_since, lows[i])
        if below and low_since is not None:
            if closes[i] < low_since * (1 - 0.02):
                return None
            if i >= 3:
                ok = all(closes[j] >= vwap.iloc[j] for j in range(i - 2, i + 1))
                if ok:
                    return (i, closes[i])
    return None


def strat_A_fixed(m):
    """信号在第 i 根收盘确认 -> 第 i+1 根 open 买入"""
    r = strat_A_orig(m)
    if r is None:
        return None
    i, _ = r
    if i + 1 >= len(m):
        return None
    return (i, float(m.iloc[i + 1]['open']))


pairs = []
for _, r in df26.iterrows():
    m = day_min(r['stock_code'], r['date'])
    if m is None or len(m) < 30:
        continue
    a = strat_A_orig(m)
    b = strat_A_fixed(m)
    if a and b:
        pairs.append(dict(code=r['stock_code'], date=r['date'],
                          orig_px=a[1], fixed_px=b[1],
                          diff=b[1] / a[1] - 1))
if pairs:
    p = pd.DataFrame(pairs)
    print('  策略A 可对比样本: %d' % len(p))
    print('  原版买价（第i根close）均值: %.3f' % p['orig_px'].mean())
    print('  修正买价（第i+1根open）均值: %.3f' % p['fixed_px'].mean())
    print('  修正后买价平均变化: %+.3f%%' % (100 * p['diff'].mean()))
    print('  买价变高（更差）的比例: %.1f%%' % (100 * (p['diff'] > 0).mean()))
    p.to_csv(os.path.join(OUT, 'audit_lookahead_A.csv'), index=False, encoding='utf-8-sig')

# ---------- 任务1：账户权益计算错误 ----------
print('\n' + '=' * 88)
print('任务1：账户模拟权益计算错误')
print('=' * 88)
print('''
原代码 (phase2c_account.py L105):
    mv = sum(p['cost'] for p in positions)
    equity.append(cash + mv)

问题：用【成本】当【市值】，完全忽略持仓期间的浮盈浮亏。
后果：
  - 权益曲线在持仓期间是平的（只有买卖时才跳变）
  - 最大回撤被显著低估
  - 无法反映真实账户风险
''')

# 用实际市值重算
t = pd.read_csv(os.path.join(OUT, 'price_strategy_trades.csv'),
                encoding='utf-8-sig', dtype={'code': str})
t['code'] = t['code'].astype(str).str.zfill(6)
t['buy_day'] = t['date'].astype(str).str.replace('-', '')
t['sell_day'] = t['sell_date'].astype(str).str.replace('-', '')

# 日线收盘价
d25 = read_pq(os.path.join(r'D:\A股历史日线', '2025.parquet'))
p26f = os.path.join(OUT, 'daily_2026_subset.parquet')
d26 = read_pq(p26f) if os.path.exists(p26f) else None
d_all = pd.concat([d25, d26], ignore_index=True) if d26 is not None else d25
d_all['code6'] = d_all['code'].astype(str).str[-6:]
d_all['d'] = d_all['date'].astype(str).str.replace('-', '', regex=False)
close_px = {(r['code6'], r['d']): r['day_c'] for _, r in d_all.iterrows()}

INIT = 5000.0
COMM_RATE, COMM_MIN, STAMP, TRANS, SLIP = 0.0001, 5.0, 0.001, 0.00001, 0.001


def buy_fee(a):
    return max(a * COMM_RATE, COMM_MIN) + a * TRANS


def sell_fee(a):
    return max(a * COMM_RATE, COMM_MIN) + a * TRANS + a * STAMP


def run_account(sub, mark_mode):
    """mark_mode: 'cost' (原版) 或 'market' (修正)"""
    by_buy = {d: g for d, g in sub.groupby('buy_day')}
    all_days = sorted(set(by_buy.keys()) | set(sub['sell_day']))
    cash = INIT
    pos = []
    trades = []
    eq = []
    for d in all_days:
        keep = []
        for p in pos:
            if p['sell_day'] == d:
                gross = p['shares'] * p['sell_px'] * (1 - SLIP)
                net = gross - sell_fee(gross)
                cash += net
                trades.append(dict(code=p['code'], buy_day=p['buy_day'],
                                   sell_day=d, pnl=net - p['cost']))
            else:
                keep.append(p)
        pos = keep
        if d in by_buy:
            for _, r in by_buy[d].iterrows():
                if len(pos) >= 2:
                    break
                px = r['buy_px'] * (1 + SLIP)
                budget = cash / max(1, 2 - len(pos))
                lots = int(budget // (px * 100))
                if lots <= 0:
                    continue
                sh = lots * 100
                amt = sh * px
                fee = buy_fee(amt)
                if amt + fee > cash:
                    lots -= 1
                    if lots <= 0:
                        continue
                    sh = lots * 100
                    amt = sh * px
                    fee = buy_fee(amt)
                cash -= (amt + fee)
                pos.append(dict(code=r['code'], shares=sh, buy_day=d,
                                buy_px=px, cost=amt + fee,
                                sell_day=r['sell_day'], sell_px=r['sell_px']))
        if mark_mode == 'cost':
            mv = sum(p['cost'] for p in pos)
        else:
            mv = sum(p['shares'] * close_px.get((p['code'], d), p['buy_px'])
                     for p in pos)
        eq.append(dict(day=d, equity=cash + mv))
    return eq, trades


print('\n  对比：成本计价 vs 市值计价')
print('  %-16s %12s %12s %10s %10s' %
      ('策略', '期末(原)', '期末(修正)', '回撤(原)', '回撤(修正)'))
for s, g in t.groupby('strategy'):
    eq1, tr1 = run_account(g, 'cost')
    eq2, tr2 = run_account(g, 'market')
    e1 = pd.DataFrame(eq1)
    e2 = pd.DataFrame(eq2)
    f1 = e1['equity'].iloc[-1] if len(e1) else INIT
    f2 = e2['equity'].iloc[-1] if len(e2) else INIT
    dd1 = (e1['equity'] / e1['equity'].cummax() - 1).min() if len(e1) else 0
    dd2 = (e2['equity'] / e2['equity'].cummax() - 1).min() if len(e2) else 0
    print('  %-16s %12.2f %12.2f %9.2f%% %9.2f%%'
          % (s, f1, f2, 100 * dd1, 100 * dd2))

print('\n  ⚠️ 注意：本复现也只按买卖日mark，仍不完整（缺中间日市值）')
print('     但已能说明成本计价会低估回撤')
