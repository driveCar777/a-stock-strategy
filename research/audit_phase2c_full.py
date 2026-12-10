# -*- coding: utf-8 -*-
"""阶段2第三步 独立审计：完整复现 + 缺陷量化

不修改原脚本。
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


# ================= 载入 =================
recs = pd.read_csv(os.path.join(WS, 'wechat_recs.csv'), encoding='utf-8-sig')
recs['date'] = recs['date'].astype(str)
recs['hm'] = recs['send_time'].astype(str).str[11:16]
recs['hms'] = recs['send_time'].astype(str).str[11:19]

# 消息时间映射（同一消息的多只股票共享同一时间）
msg = {}
for _, r in recs.iterrows():
    for c in str(r['codes']).split():
        if c.isdigit() and len(c) == 6:
            msg[(r['date'], c)] = (r['hms'], r['send_time'])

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
df26 = df[df['date'].astype(str).str.startswith('2026')].copy().reset_index(drop=True)
df26['msg_hms'] = df26.apply(lambda r: msg.get((r['date'], r['stock_code']), (None, None))[0], axis=1)

print('=' * 88)
print('A. 样本独立性')
print('=' * 88)
print('  推荐记录数: %d' % len(df26))
print('  唯一股票:   %d' % df26['stock_code'].nunique())
print('  唯一交易日: %d' % df26['date'].nunique())
dup = df26.groupby('stock_code').size()
print('  重复股票数: %d' % (dup > 1).sum())
if (dup > 1).any():
    print('    重复列表: %s' % dict(dup[dup > 1]))
per_day = df26.groupby('date').size()
print('  每日推荐数: 均值 %.1f  最大 %d' % (per_day.mean(), per_day.max()))
print('  → 同一交易日的多只股票高度相关（同市场环境）')

print('\n' + '=' * 88)
print('B. 推荐到达时间 vs 可成交性（关键缺陷）')
print('=' * 88)
# 分钟数据可用时间：09:30 第一根
def can_buy_open(hms):
    """能否以 09:30 开盘价（集合竞价结果）成交"""
    if hms is None:
        return None
    if hms <= '09:30:00':
        return True     # 恰好在开盘瞬间
    return False

df26['can_use_open'] = df26['msg_hms'].apply(can_buy_open)
print('  能以 09:30 开盘价成交: %d / %d (%.1f%%)'
      % (df26['can_use_open'].sum(), len(df26), 100 * df26['can_use_open'].mean()))
print('  不能: %d' % (len(df26) - df26['can_use_open'].sum()))
print()
print('  ⚠️ 集合竞价 09:25 结束，09:30 的开盘价即竞价结果')
print('     OLD 策略假设「09:30 开盘价买入」，但对 %d 条样本不可达'
      % (len(df26) - df26['can_use_open'].sum()))

# 第一条可用成交价：消息到达后第一根完整分钟的收盘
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


def first_buyable(m, hms):
    """消息到达后，第一个可成交的分钟 open（保守：用下一分钟 open）"""
    if m is None or hms is None:
        return None
    hhmm = hms[:5]
    # 找到消息所在分钟
    idx = None
    for i in range(len(m)):
        if m.iloc[i]['hm'] >= hhmm:
            idx = i
            break
    if idx is None:
        return None
    # 该分钟可能已过部分，保守用下一分钟 open
    j = idx + 1 if idx + 1 < len(m) else idx
    return float(m.iloc[j]['open']), j


rows = []
for _, r in df26.iterrows():
    m = day_min(r['stock_code'], r['date'])
    if m is None:
        rows.append(dict(code=r['stock_code'], date=r['date'], ok=False,
                         reason='无分钟数据'))
        continue
    fb = first_buyable(m, r['msg_hms'])
    if fb is None:
        rows.append(dict(code=r['stock_code'], date=r['date'], ok=False,
                         reason='无法定位消息时间'))
        continue
    px, idx = fb
    open_px = float(m.iloc[0]['open'])
    rows.append(dict(code=r['stock_code'], date=r['date'], ok=True,
                     msg_hms=r['msg_hms'],
                     open_px=open_px, buyable_px=px, buy_idx=idx,
                     diff=px / open_px - 1))
cd = pd.DataFrame(rows)
ok = cd[cd['ok'] == True]
print('\n  真实可成交价 vs 开盘价:')
print('    可计算样本: %d' % len(ok))
print('    可成交价平均比开盘价变化: %+.3f%%' % (100 * ok['diff'].mean()))
print('    变高比例: %.1f%%' % (100 * (ok['diff'] > 0).mean()))
print('    平均延迟分钟数: %.1f' % ok['buy_idx'].mean())
cd.to_csv(os.path.join(OUT, 'audit_buyable_price.csv'), index=False, encoding='utf-8-sig')

# ================= C. 未来函数验证 =================
print('\n' + '=' * 88)
print('C. 策略买入价未来函数验证')
print('=' * 88)


def calc_vwap(m):
    vol = m['vol'].cumsum()
    amt = m['amount'].cumsum()
    return (amt / vol.replace(0, np.nan)).fillna(m['close'])


def strat_A_sig(m):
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
                if all(closes[j] >= vwap.iloc[j] for j in range(i - 2, i + 1)):
                    return i
    return None


pair = []
for _, r in df26.iterrows():
    m = day_min(r['stock_code'], r['date'])
    if m is None:
        continue
    i = strat_A_sig(m)
    if i is None or i + 1 >= len(m):
        continue
    pair.append(dict(code=r['stock_code'], date=r['date'],
                     orig_px=float(m.iloc[i]['close']),
                     fixed_px=float(m.iloc[i + 1]['open'])))
if pair:
    pp = pd.DataFrame(pair)
    pp['diff'] = pp['fixed_px'] / pp['orig_px'] - 1
    print('  策略A 信号数: %d' % len(pp))
    print('  原版买价 = 第i根 close（未来函数）')
    print('  修正买价 = 第i+1根 open')
    print('  修正后买价变化: 均值 %+.4f%%  中位 %+.4f%%'
          % (100 * pp['diff'].mean(), 100 * pp['diff'].median()))
    print('  变差(买价更高)比例: %.1f%%' % (100 * (pp['diff'] > 0).mean()))
    pp.to_csv(os.path.join(OUT, 'audit_lookahead_A.csv'), index=False, encoding='utf-8-sig')

# ================= D. 账户模拟复现 =================
print('\n' + '=' * 88)
print('D. 账户模拟复现（原版 vs 市值计价）')
print('=' * 88)

t = pd.read_csv(os.path.join(OUT, 'price_strategy_trades.csv'),
                encoding='utf-8-sig', dtype={'code': str})
t['code'] = t['code'].astype(str).str.zfill(6)
t['buy_day'] = t['date'].astype(str).str.replace('-', '')
t['sell_day'] = t['sell_date'].astype(str).str.replace('-', '')

# T+1 校验
bad_t1 = t[t['sell_day'] <= t['buy_day']]
print('  T+1 违规（卖出日<=买入日）: %d' % len(bad_t1))

# 同日重复买同一股票
dup_same_day = t.groupby(['strategy', 'buy_day', 'code']).size()
print('  同日重复买入同一股票: %d 组' % (dup_same_day > 1).sum())

d25 = read_pq(os.path.join(r'D:\A股历史日线', '2025.parquet'))
p26f = os.path.join(OUT, 'daily_2026_subset.parquet')
d26 = read_pq(p26f) if os.path.exists(p26f) else None
d_all = pd.concat([d25, d26], ignore_index=True) if d26 is not None else d25
d_all['code6'] = d_all['code'].astype(str).str[-6:]
d_all['d'] = d_all['date'].astype(str).str.replace('-', '', regex=False)
close_px = {(r['code6'], r['d']): r['day_c'] for _, r in d_all.iterrows()}
all_days = sorted(d_all['d'].unique())

INIT = 5000.0
COMM_RATE, COMM_MIN, STAMP, TRANS, SLIP = 0.0001, 5.0, 0.001, 0.00001, 0.001


def bfee(a):
    return max(a * COMM_RATE, COMM_MIN) + a * TRANS


def sfee(a):
    return max(a * COMM_RATE, COMM_MIN) + a * TRANS + a * STAMP


def run_account(sub, mark='cost'):
    by_buy = {d: g for d, g in sub.groupby('buy_day')}
    sell_days = set(sub['sell_day'])
    days = sorted(set(by_buy.keys()) | sell_days)
    cash = INIT
    pos = []
    trades = []
    eq = []
    # 用完整交易日历mark
    calendar = [d for d in all_days if days and days[0] <= d <= days[-1]]
    for d in calendar:
        keep = []
        for p in pos:
            if p['sell_day'] == d:
                gross = p['shares'] * p['sell_px'] * (1 - SLIP)
                net = gross - sfee(gross)
                cash += net
                trades.append(dict(code=p['code'], pnl=net - p['cost']))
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
                fee = bfee(amt)
                if amt + fee > cash:
                    lots -= 1
                    if lots <= 0:
                        continue
                    sh = lots * 100
                    amt = sh * px
                    fee = bfee(amt)
                cash -= (amt + fee)
                pos.append(dict(code=r['code'], shares=sh, buy_px=px,
                                cost=amt + fee, sell_day=r['sell_day'],
                                sell_px=r['sell_px']))
        if mark == 'cost':
            mv = sum(p['cost'] for p in pos)
        else:
            mv = sum(p['shares'] * close_px.get((p['code'], d), p['buy_px']) for p in pos)
        eq.append(dict(day=d, equity=cash + mv))
    return pd.DataFrame(eq), pd.DataFrame(trades)


print('\n  %-16s %10s %10s %10s %10s %6s' %
      ('策略', '期末原', '期末修正', '回撤原', '回撤修正', '交易'))
for s, g in t.groupby('strategy'):
    e1, tr1 = run_account(g, 'cost')
    e2, tr2 = run_account(g, 'market')
    f1 = e1['equity'].iloc[-1]
    f2 = e2['equity'].iloc[-1]
    dd1 = (e1['equity'] / e1['equity'].cummax() - 1).min()
    dd2 = (e2['equity'] / e2['equity'].cummax() - 1).min()
    print('  %-16s %10.2f %10.2f %9.2f%% %9.2f%% %6d'
          % (s, f1, f2, 100 * dd1, 100 * dd2, len(tr1)))

print('\n  原报告数字（对比）:')
orig = pd.read_csv(os.path.join(OUT, 'price_strategy_account.csv'), encoding='utf-8-sig')
print(orig.to_string(index=False))
