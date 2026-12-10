# -*- coding: utf-8 -*-
"""阶段2第三步：TP/SL 敏感性 + 日内价格区间统计"""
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
DOCS = os.path.join(WS, 'docs', 'advisor_decision_system')


def read_pq(path, columns=None):
    return pq.read_table(path, columns=columns).to_pandas()


# 载入 2026 推荐
pat = pd.read_csv(os.path.join(OUT, 'pattern_analysis.csv'),
                  encoding='utf-8-sig', dtype={'stock_code': str})
perf = pd.read_csv(os.path.join(OUT, 'recommendation_performance_dataset.csv'),
                   encoding='utf-8-sig',
                   dtype={'stock_code': str, 'recommendation_date': str})
perf['date'] = perf['recommendation_date'].astype(str)
perf['stock_code'] = perf['stock_code'].astype(str).str.zfill(6)
perf = perf[['date', 'stock_code', 'prev_close']]
df = pat.merge(perf, on=['date', 'stock_code'], how='left')
df['stock_code'] = df['stock_code'].astype(str).str.zfill(6)
df = df[df['can_buy'] == True].copy()
df26 = df[df['date'].astype(str).str.startswith('2026')].copy()
print('2026 可交易样本: %d' % len(df26))

MIN_CACHE = {}


def load_minutes(code):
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


def day_minutes(code, date):
    d = load_minutes(code)
    if d is None:
        return None
    m = d[d['d'] == date.replace('-', '')]
    return m.sort_values('hm').reset_index(drop=True) if len(m) else None


# ---------- 1. 日内价格区间统计 ----------
print('\n' + '=' * 80)
print('1) 日内价格区间统计（2026 推荐股）')
print('=' * 80)
rows = []
for _, r in df26.iterrows():
    m = day_minutes(r['stock_code'], r['date'])
    if m is None or len(m) < 100:
        continue
    pc = r['prev_close']
    if pd.isna(pc):
        continue
    o = float(m.iloc[0]['open'])
    hi = float(m['high'].max())
    lo = float(m['low'].min())
    cl = float(m.iloc[-1]['close'])
    # 开盘后的高点/低点（用于"开盘后能否达到X%"）
    after = m.iloc[1:]
    rows.append(dict(
        code=r['stock_code'], date=r['date'],
        open_gap=o / pc - 1,
        day_high_pct=hi / pc - 1,
        day_low_pct=lo / pc - 1,
        day_close_pct=cl / pc - 1,
        # 相对开盘价的波动
        up_from_open=hi / o - 1,
        down_from_open=lo / o - 1,
        # 是否触及开盘后 +2%/+3%/+5%
        touch_2pct=bool(after['high'].max() >= o * 1.02) if len(after) else False,
        touch_3pct=bool(after['high'].max() >= o * 1.03) if len(after) else False,
        touch_5pct=bool(after['high'].max() >= o * 1.05) if len(after) else False,
        # 是否先跌后涨
        broke_1pct=bool(after['low'].min() <= o * 0.99) if len(after) else False,
    ))

rd = pd.DataFrame(rows)
print('样本: %d' % len(rd))
if len(rd):
    print('\n  相对开盘价的日内波动:')
    print('    最大上涨 均值 %+.2f%%  中位 %+.2f%%'
          % (100 * rd['up_from_open'].mean(), 100 * rd['up_from_open'].median()))
    print('    最大下跌 均值 %+.2f%%  中位 %+.2f%%'
          % (100 * rd['down_from_open'].mean(), 100 * rd['down_from_open'].median()))
    print('\n  开盘后触及概率:')
    for c, label in [('touch_2pct', '涨2%'), ('touch_3pct', '涨3%'), ('touch_5pct', '涨5%')]:
        print('    %s: %.1f%% (%d/%d)' % (label, 100 * rd[c].mean(), rd[c].sum(), len(rd)))
    print('    先跌破开盘-1%%: %.1f%%' % (100 * rd['broke_1pct'].mean()))
    rd.to_csv(os.path.join(OUT, 'intraday_range_stats.csv'),
              index=False, encoding='utf-8-sig')

# ---------- 2. TP/SL 敏感性 ----------
print('\n' + '=' * 80)
print('2) 止盈止损敏感性（基准策略：D0 开盘买）')
print('=' * 80)

d25 = read_pq(os.path.join(r'D:\A股历史日线', '2025.parquet'))
p26f = os.path.join(OUT, 'daily_2026_subset.parquet')
d26 = read_pq(p26f) if os.path.exists(p26f) else None
d_all = pd.concat([d25, d26], ignore_index=True) if d26 is not None else d25
d_all['code6'] = d_all['code'].astype(str).str[-6:]
d_all['d'] = d_all['date'].astype(str).str.replace('-', '', regex=False)
by_code = {c: g.set_index('d').sort_index() for c, g in d_all.groupby('code6')}


def sim_tpsl(code, buy_date, buy_px, tp, sl, max_hold=5):
    g = by_code.get(code)
    if g is None:
        return None
    d = buy_date.replace('-', '')
    idx = list(g.index)
    if d not in idx:
        return None
    pos = idx.index(d)
    for k in range(1, max_hold + 1):
        if pos + k >= len(idx):
            break
        row = g.iloc[pos + k]
        hi, lo = row['day_h'], row['day_l']
        hit_tp = hi >= buy_px * (1 + tp)
        hit_sl = lo <= buy_px * (1 - sl)
        if hit_tp and hit_sl:
            return buy_px * (1 - sl)      # 保守：按止损
        if hit_tp:
            return buy_px * (1 + tp)
        if hit_sl:
            return buy_px * (1 - sl)
    # 到期
    last = min(pos + max_hold, len(idx) - 1)
    return float(g.iloc[last]['day_c'])


COMM, STAMP, TRANS, SLIP = 0.0001, 0.001, 0.00001, 0.001
fee_b = COMM + TRANS + SLIP
fee_s = COMM + TRANS + STAMP + SLIP

print('  %-14s %5s %10s %10s %8s' % ('TP/SL', 'n', '均值', '中位', '胜率'))
for tp, sl in [(0.03, 0.02), (0.05, 0.03), (0.07, 0.04), (0.08, 0.05),
               (0.10, 0.05), (0.05, 0.05), (0.03, 0.03)]:
    rets = []
    for _, r in df26.iterrows():
        m = day_minutes(r['stock_code'], r['date'])
        if m is None or len(m) == 0:
            continue
        bpx = float(m.iloc[0]['open'])
        sp = sim_tpsl(r['stock_code'], r['date'], bpx, tp, sl)
        if sp is None:
            continue
        gross = sp / bpx - 1
        net = (1 + gross) * (1 - fee_b) * (1 - fee_s) - 1
        rets.append(net)
    if not rets:
        continue
    s = pd.Series(rets)
    print('  %-14s %5d %+9.2f%% %+9.2f%% %7.1f%%'
          % ('%d%%/%d%%' % (100 * tp, 100 * sl), len(s),
             100 * s.mean(), 100 * s.median(), 100 * (s > 0).mean()))

# ---------- 3. 动态退出：移动止盈 ----------
print('\n' + '=' * 80)
print('3) 退出方式对比（D0 开盘买）')
print('=' * 80)


def sim_exit_mode(code, buy_date, buy_px, mode, max_hold=5):
    g = by_code.get(code)
    if g is None:
        return None
    d = buy_date.replace('-', '')
    idx = list(g.index)
    if d not in idx:
        return None
    pos = idx.index(d)
    peak = buy_px
    if mode == 'fixed_5_3':
        return sim_tpsl(code, buy_date, buy_px, 0.05, 0.03, max_hold)
    if mode == 'd1_open':
        if pos + 1 < len(idx):
            return float(g.iloc[pos + 1]['o930'])
        return float(g.iloc[min(pos + max_hold, len(idx) - 1)]['day_c'])
    if mode == 'trailing_3':
        # 移动止盈：从最高点回撤 3%
        hi_water = buy_px
        for k in range(1, max_hold + 1):
            if pos + k >= len(idx):
                break
            row = g.iloc[pos + k]
            hi_water = max(hi_water, row['day_h'])
            if row['day_l'] <= hi_water * 0.97:
                return hi_water * 0.97
        return float(g.iloc[min(pos + max_hold, len(idx) - 1)]['day_c'])
    if mode == 'hold5':
        last = min(pos + max_hold, len(idx) - 1)
        return float(g.iloc[last]['day_c'])
    return None


print('  %-16s %5s %10s %10s %8s' % ('退出方式', 'n', '均值', '中位', '胜率'))
for mode, label in [('d1_open', 'D1开盘'),
                    ('fixed_5_3', '固定5%/3%'),
                    ('trailing_3', '移动止盈3%'),
                    ('hold5', '持有5日')]:
    rets = []
    for _, r in df26.iterrows():
        m = day_minutes(r['stock_code'], r['date'])
        if m is None or len(m) == 0:
            continue
        bpx = float(m.iloc[0]['open'])
        sp = sim_exit_mode(r['stock_code'], r['date'], bpx, mode)
        if sp is None:
            continue
        gross = sp / bpx - 1
        net = (1 + gross) * (1 - fee_b) * (1 - fee_s) - 1
        rets.append(net)
    if not rets:
        continue
    s = pd.Series(rets)
    print('  %-16s %5d %+9.2f%% %+9.2f%% %7.1f%%'
          % (label, len(s), 100 * s.mean(), 100 * s.median(), 100 * (s > 0).mean()))

print('\n完成')
