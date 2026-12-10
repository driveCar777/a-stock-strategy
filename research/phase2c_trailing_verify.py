# -*- coding: utf-8 -*-
"""用分钟数据严格验证移动止盈（避免日线高低点顺序问题）"""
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


def read_pq(path, columns=None):
    return pq.read_table(path, columns=columns).to_pandas()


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
df26 = df[df['date'].astype(str).str.startswith('2026')].copy()

# 日线索引（取交易日）
d25 = read_pq(os.path.join(r'D:\A股历史日线', '2025.parquet'))
p26f = os.path.join(OUT, 'daily_2026_subset.parquet')
d26 = read_pq(p26f) if os.path.exists(p26f) else None
d_all = pd.concat([d25, d26], ignore_index=True) if d26 is not None else d25
d_all['code6'] = d_all['code'].astype(str).str[-6:]
d_all['d'] = d_all['date'].astype(str).str.replace('-', '', regex=False)
by_code = {c: g.set_index('d').sort_index() for c, g in d_all.groupby('code6')}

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


COMM, STAMP, TRANS, SLIP = 0.0001, 0.001, 0.00001, 0.001
fee_b = COMM + TRANS + SLIP
fee_s = COMM + TRANS + STAMP + SLIP


def sim_trailing_minute(code, buy_date, buy_px, trail, max_hold=5):
    """移动止盈：逐分钟更新水位，回撤 trail 即卖（严格时间顺序）"""
    g = by_code.get(code)
    if g is None:
        return None, None
    d = buy_date.replace('-', '')
    idx = list(g.index)
    if d not in idx:
        return None, None
    pos = idx.index(d)
    hi_water = buy_px
    for k in range(1, max_hold + 1):
        if pos + k >= len(idx):
            break
        dd = idx[pos + k]
        m = day_minutes(code, dd)
        if m is None:
            continue
        for i in range(len(m)):
            hi = float(m.iloc[i]['high'])
            lo = float(m.iloc[i]['low'])
            # 先更新水位（用本分钟 high）
            hi_water = max(hi_water, hi)
            # 再检查回撤（用本分钟 low）
            # 同一分钟内 high 和 low 的先后无法判定 → 保守处理
            if lo <= hi_water * (1 - trail):
                # 保守：假设先到 low（即回撤触发）
                return hi_water * (1 - trail), 'trailing'
    last = min(pos + max_hold, len(idx) - 1)
    return float(g.iloc[last]['day_c']), 'hold_end'


print('=' * 84)
print('移动止盈：分钟级严格验证')
print('=' * 84)
print('⚠️ 同一分钟内 high/low 先后无法判定 → 保守假设先触发回撤')
print()

for trail in [0.02, 0.03, 0.04, 0.05]:
    rets = []
    reasons = {'trailing': 0, 'hold_end': 0}
    for _, r in df26.iterrows():
        m0 = day_minutes(r['stock_code'], r['date'])
        if m0 is None or len(m0) == 0:
            continue
        bpx = float(m0.iloc[0]['open'])
        sp, why = sim_trailing_minute(r['stock_code'], r['date'], bpx, trail)
        if sp is None:
            continue
        reasons[why] += 1
        gross = sp / bpx - 1
        net = (1 + gross) * (1 - fee_b) * (1 - fee_s) - 1
        rets.append(net)
    if not rets:
        continue
    s = pd.Series(rets)
    print('  回撤%2d%%: n=%d  均值%+7.2f%%  中位%+7.2f%%  胜率%5.1f%%  (触发%d/持有到期%d)'
          % (100 * trail, len(s), 100 * s.mean(), 100 * s.median(),
             100 * (s > 0).mean(), reasons['trailing'], reasons['hold_end']))

print()
print('对比：日线高低点版本（不可靠，仅供参考）')
# 日线版本
for trail in [0.03]:
    rets = []
    for _, r in df26.iterrows():
        m0 = day_minutes(r['stock_code'], r['date'])
        if m0 is None or len(m0) == 0:
            continue
        bpx = float(m0.iloc[0]['open'])
        g = by_code.get(r['stock_code'])
        d = r['date'].replace('-', '')
        if g is None or d not in list(g.index):
            continue
        idx = list(g.index)
        pos = idx.index(d)
        hi_water = bpx
        exit_px = None
        for k in range(1, 6):
            if pos + k >= len(idx):
                break
            row = g.iloc[pos + k]
            hi_water = max(hi_water, row['day_h'])
            if row['day_l'] <= hi_water * (1 - trail):
                exit_px = hi_water * (1 - trail)
                break
        if exit_px is None:
            exit_px = float(g.iloc[min(pos + 5, len(idx) - 1)]['day_c'])
        gross = exit_px / bpx - 1
        rets.append((1 + gross) * (1 - fee_b) * (1 - fee_s) - 1)
    s = pd.Series(rets)
    print('  回撤3%%（日线版）: n=%d 均值%+7.2f%% 中位%+7.2f%% 胜率%5.1f%%'
          % (len(s), 100 * s.mean(), 100 * s.median(), 100 * (s > 0).mean()))
    print()
    print('  ⚠️ 日线版使用当日 high 更新水位、low 触发，无法判定先后')
    print('     分钟版严格按分钟顺序，结果更可信')
