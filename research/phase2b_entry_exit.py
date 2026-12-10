# -*- coding: utf-8 -*-
"""阶段2第二步 任务2/3：买卖时点对比 + 形态统一验证

策略（全部扣费，同一批样本）：
  S1. D0开盘买 -> D0收盘卖（**T+0，A股不可行，仅作参考**）
  S2. D0开盘买 -> D1开盘卖
  S3. D0开盘买 -> D1收盘卖
  S4. D0回落企稳买 -> D1开盘卖（仅 2026 有分钟数据）
  S5. D0冲板前买 -> D1开盘卖（仅 2026 有分钟数据）

S4/S5 严格按分钟时间顺序，不使用未来数据。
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

COMM, STAMP, TRANS, SLIP = 0.0001, 0.001, 0.00001, 0.001


def read_pq(path, columns=None):
    return pq.read_table(path, columns=columns).to_pandas()


def fee_buy():
    return COMM + TRANS + SLIP


def fee_sell():
    return COMM + TRANS + STAMP + SLIP


# ---------- 载入数据 ----------
# pattern_analysis.csv 有形态；recommendation_performance_dataset.csv 有正确的 d1_open_pct
pat = pd.read_csv(os.path.join(OUT, 'pattern_analysis.csv'),
                  encoding='utf-8-sig', dtype={'stock_code': str})
perf = pd.read_csv(os.path.join(OUT, 'recommendation_performance_dataset.csv'),
                   encoding='utf-8-sig',
                   dtype={'stock_code': str, 'recommendation_date': str})
perf['date'] = perf['recommendation_date'].astype(str)
perf['stock_code'] = perf['stock_code'].astype(str).str.zfill(6)
perf = perf[['date', 'stock_code', 'prev_close', 'd1_open_pct', 'd1_close_pct',
             'd0_close_pct', 'open_gap', 'limit_ratio', 'd0_touch_limit', 'd0_high_pct', 'd0_low_pct']]
df = pat.merge(perf, on=['date', 'stock_code'], how='left', suffixes=('', '_p'))
# 无冲突列：prev_close, d1_open_pct（来自 perf，无后缀）
# 冲突列：右表值带 _p 后缀，用右表（perf，权威）
df['d1_close_pct'] = df['d1_close_pct_p']
df['d0_close_pct'] = df['d0_close_pct_p']
df['open_gap'] = df['open_gap_p']
df['limit_ratio'] = df['limit_ratio_p']
df['d0_touch_limit'] = df['d0_touch_limit_p']
df = df[df['d1_close_pct'].notna()].copy()
df = df[df['can_buy'] == True].copy()
print('可交易样本: %d / %d 天' % (len(df), df['date'].nunique()))
print('  d1_open_pct 覆盖: %d' % df['d1_open_pct'].notna().sum())

# 日线索引（用于取 D1 开盘）
d25 = read_pq(os.path.join(r'D:\A股历史日线', '2025.parquet'))
p26 = os.path.join(OUT, 'daily_2026_subset.parquet')
d26 = read_pq(p26) if os.path.exists(p26) else None
d_all = pd.concat([d25, d26], ignore_index=True) if d26 is not None else d25
d_all['code6'] = d_all['code'].astype(str).str[-6:]
d_all['d'] = d_all['date'].astype(str).str.replace('-', '', regex=False)
by_code = {c: g.set_index('d').sort_index() for c, g in d_all.groupby('code6')}

print('=' * 86)
print('任务2：买卖时点对比')
print('=' * 86)


def gross_s1(r):
    """D0 开盘 -> D0 收盘"""
    return (1 + r['d0_close_pct']) / (1 + r['open_gap']) - 1


def gross_s2(r):
    """D0 开盘 -> D1 开盘"""
    intraday = (1 + r['d0_close_pct']) / (1 + r['open_gap']) - 1
    return (1 + intraday) * (1 + r['d1_open_pct']) - 1 if pd.notna(r.get('d1_open_pct')) else None


def gross_s3(r):
    """D0 开盘 -> D1 收盘"""
    intraday = (1 + r['d0_close_pct']) / (1 + r['open_gap']) - 1
    return (1 + intraday) * (1 + r['d1_close_pct']) - 1


# 补 d1_open_price（用于分钟策略的卖出价）
def get_d1_open(code, rec_date):
    g = by_code.get(code)
    if g is None:
        return None
    d = rec_date.replace('-', '')
    idx = list(g.index)
    if d not in idx:
        return None
    pos = idx.index(d)
    if pos + 1 >= len(g):
        return None
    o = g.iloc[pos + 1]['o930']
    return float(o) if pd.notna(o) else None


df['d1_open_price'] = df.apply(lambda r: get_d1_open(r['stock_code'], r['date']), axis=1)

for tag, fn in [('S1', gross_s1), ('S2', gross_s2), ('S3', gross_s3)]:
    df['gross_' + tag] = df.apply(fn, axis=1)
    df['net_' + tag] = df['gross_' + tag].apply(
        lambda g: (1 + g) * (1 - fee_buy()) * (1 - fee_sell()) - 1 if pd.notna(g) else None)


def show(strategy, col):
    s = df[col].dropna()
    if not len(s):
        print('  %-28s 无数据' % strategy)
        return None
    daily = df.dropna(subset=[col]).groupby('date')[col].mean()
    cum = (1 + daily).cumprod()
    print('  %-28s n=%4d  逐笔均值%+7.2f%%  中位%+7.2f%%  胜率%6.1f%%  '
          '日等权累计%+8.2f%%  最大回撤%7.2f%%'
          % (strategy, len(s), 100 * s.mean(), 100 * s.median(),
             100 * (s > 0).mean(), 100 * (cum.iloc[-1] - 1),
             100 * (cum / cum.cummax() - 1).min()))
    return dict(strategy=strategy, n=len(s), mean=float(s.mean()),
                median=float(s.median()), win=float((s > 0).mean()),
                daily_compound=float(cum.iloc[-1] - 1),
                max_dd=float((cum / cum.cummax() - 1).min()))


res = []
res.append(show('S1. D0开->D0收（T+0，不可行）', 'net_S1'))
res.append(show('S2. D0开->D1开', 'net_S2'))
res.append(show('S3. D0开->D1收', 'net_S3'))

# ---------- S4/S5：分钟级（仅 2026）----------
print('\n' + '=' * 86)
print('S4/S5：分钟级买卖点（仅 2026 有分钟数据）')
print('=' * 86)

df26 = df[df['date'].astype(str).str.startswith('2026')].copy()
print('2026 可交易样本: %d / %d 天' % (len(df26), df26['date'].nunique()))


def load_minutes(code, date):
    p = os.path.join(MIN_DIR, code + ('.SH' if code.startswith('6') else '.SZ') + '.parquet')
    if not os.path.exists(p):
        return None
    d = read_pq(p)
    d['dd'] = d['trade_time'].astype(str).str[:10].str.replace('-', '')
    return d[d['dd'] == date.replace('-', '')].sort_values('trade_time').reset_index(drop=True)


def s4_pullback_buy(minutes):
    """回落企稳买入：开盘后下跌 >=1% 且连续3分钟不创新低，买在该分钟收盘价"""
    if minutes is None or len(minutes) < 10:
        return None
    o = float(minutes.iloc[0]['open'])
    lows = minutes['low'].values
    closes = minutes['close'].values
    # 从第 2 分钟开始找
    dropped = False
    for i in range(1, len(minutes)):
        if lows[i] <= o * 0.99:
            dropped = True
        if dropped and i >= 3:
            # 连续 3 分钟不创新低
            if lows[i] >= lows[i - 1] and lows[i - 1] >= lows[i - 2] and lows[i - 2] >= lows[i - 3]:
                return float(closes[i]), i
    return None


def s5_prelimit_buy(minutes, limit_ratio):
    """冲板前买入：涨幅达到涨停的 90% 时买（如 10% 涨停，涨 9% 时买）"""
    if minutes is None or len(minutes) < 5:
        return None
    o = float(minutes.iloc[0]['open'])
    thr = limit_ratio * 0.90
    for i in range(1, len(minutes)):
        px = float(minutes.iloc[i]['close'])
        if px / o - 1 >= thr:
            return px, i
    return None


s4_res = []
s5_res = []
s4_fail = s5_fail = 0
for _, r in df26.iterrows():
    m = load_minutes(r['stock_code'], r['date'])
    if m is None or len(m) < 10:
        s4_fail += 1
        s5_fail += 1
        continue
    # S4
    b = s4_pullback_buy(m)
    if b is None:
        s4_fail += 1
    else:
        buy_px, idx = b
        # D1 开盘卖
        d1o = r['d1_open_price']
        if pd.notna(d1o):
            g = d1o / buy_px - 1
            s4_res.append(dict(date=r['date'], code=r['stock_code'], pattern=r['pattern'],
                               buy_px=buy_px, sell_px=d1o, idx=idx,
                               gross=g, net=(1 + g) * (1 - fee_buy()) * (1 - fee_sell()) - 1))
    # S5
    b = s5_prelimit_buy(m, r['limit_ratio'])
    if b is None:
        s5_fail += 1
    else:
        buy_px, idx = b
        d1o = r['d1_open_price']
        if pd.notna(d1o):
            g = d1o / buy_px - 1
            s5_res.append(dict(date=r['date'], code=r['stock_code'], pattern=r['pattern'],
                               buy_px=buy_px, sell_px=d1o, idx=idx,
                               gross=g, net=(1 + g) * (1 - fee_buy()) * (1 - fee_sell()) - 1))

for label, rows, fail in [('S4. 回落企稳买->D1开卖', s4_res, s4_fail),
                          ('S5. 冲板前买->D1开卖', s5_res, s5_fail)]:
    if not rows:
        print('  %-28s 无成交' % label)
        continue
    d = pd.DataFrame(rows)
    daily = d.groupby('date')['net'].mean()
    cum = (1 + daily).cumprod()
    print('  %-28s 成交%3d 未成交%3d  均值%+7.2f%%  中位%+7.2f%%  胜率%6.1f%%  日等权累计%+8.2f%%'
          % (label, len(d), fail, 100 * d['net'].mean(), 100 * d['net'].median(),
             100 * (d['net'] > 0).mean(), 100 * (cum.iloc[-1] - 1)))
    res.append(dict(strategy=label, n=len(d), mean=float(d['net'].mean()),
                    median=float(d['net'].median()), win=float((d['net'] > 0).mean()),
                    daily_compound=float(cum.iloc[-1] - 1), max_dd=float('nan')))

pd.DataFrame([r for r in res if r]).to_csv(os.path.join(OUT, 'entry_exit_comparison.csv'),
                                           index=False, encoding='utf-8-sig')

# ---------- 任务3：形态统一验证（用 S2 和 S3）----------
print('\n' + '=' * 86)
print('任务3：形态统一验证（同一规则：D0开盘买）')
print('=' * 86)
for sell, col in [('D1开盘卖', 'net_S2'), ('D1收盘卖', 'net_S3')]:
    print('\n  卖出方式: %s' % sell)
    print('  %-22s %5s %10s %10s %8s %10s %10s' %
          ('形态', 'n', '均值', '中位', '胜率', '最大有利', '最大不利'))
    for p in sorted(df['pattern'].unique()):
        g = df[df['pattern'] == p]
        s = g[col].dropna()
        if len(s) < 3:
            continue
        # 最大有利/不利（用 D0 到 D1 的高低点）
        mf = (g['d0_high_pct'] + 1).mean()
        print('  %-22s %5d %+9.2f%% %+9.2f%% %7.1f%% %+9.2f%% %+9.2f%%'
              % (p, len(s), 100 * s.mean(), 100 * s.median(),
                 100 * (s > 0).mean(),
                 100 * g['d0_high_pct'].mean(), 100 * g['d0_low_pct'].mean()))

df.to_csv(os.path.join(OUT, 'entry_exit_detail.csv'), index=False, encoding='utf-8-sig')
print('\n已保存 entry_exit_comparison.csv / entry_exit_detail.csv')
