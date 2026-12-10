# -*- coding: utf-8 -*-
"""阶段2 第二步：建立推荐股票表现数据集

每条推荐 = 一条记录，关联未来 D0/D1/D2/D3/D5 行情表现。

数据来源（严格区分）：
  推荐 : wechat_recs.csv（转发聊天记录提取，真实）
  日线 : D:\A股历史日线（2000-2025）+ 2026 从分钟聚合
  竞价 : E:\A股数据\auction_oc（真实竞价，含 stk_auction_o/c）
  分钟 : E:\A股数据\1min_全市场（2026）

禁止：未来函数。特征只能用 T-1/竞价/开盘；表现才用未来。
"""
import os
import sys
import datetime
from collections import defaultdict

WS = r'D:\DeepseekHarness\股票分析投资'
sys.path.insert(0, WS)
sys.path.insert(0, os.path.join(WS, '.pylibs'))
sys.path.insert(0, r'C:\Users\Phoenix\.pylibs')

import pandas as pd
import pyarrow.parquet as pq
import numpy as np

OUT = os.path.join(WS, 'research', 'output')
os.makedirs(OUT, exist_ok=True)


def read_pq(path, columns=None):
    return pq.read_table(path, columns=columns).to_pandas()


# ---------- 涨跌幅限制 ----------
def limit_ratio(code, name=''):
    c = str(code).zfill(6)
    if 'ST' in str(name).upper():
        return 0.05
    if c.startswith(('300', '301', '688')):
        return 0.20
    if c.startswith(('8', '4')):
        return 0.30
    return 0.10


def limit_price(prev_close, ratio):
    """涨停价：四舍五入到分"""
    if prev_close is None or prev_close <= 0:
        return None
    return round(prev_close * (1 + ratio) + 1e-9, 2)


def down_price(prev_close, ratio):
    if prev_close is None or prev_close <= 0:
        return None
    return round(prev_close * (1 - ratio) + 1e-9, 2)


def board(code):
    c = str(code).zfill(6)
    if c.startswith(('600', '601', '603', '605')):
        return '沪主板'
    if c.startswith(('000', '001', '002', '003')):
        return '深主板'
    if c.startswith(('300', '301')):
        return '创业板'
    if c.startswith('688'):
        return '科创板'
    if c.startswith(('8', '4')):
        return '北交所'
    return '其他'


print('=' * 84)
print('建立推荐表现数据集')
print('=' * 84)

# ============ 1. 读推荐 ============
recs = pd.read_csv(os.path.join(WS, 'wechat_recs.csv'), encoding='utf-8-sig')
recs['date'] = recs['date'].astype(str)
rows = []
for _, r in recs.iterrows():
    codes = str(r['codes']).split()
    names = str(r['names']).split() if str(r['names']) != 'nan' else []
    for i, c in enumerate(codes):
        if not (c.isdigit() and len(c) == 6):
            continue
        rows.append(dict(
            recommendation_date=r['date'],
            recommendation_time=str(r['send_time'])[11:19],
            send_time=str(r['send_time']),
            adviser_sender=r['sender'],
            adviser_raw=r['advisor'],
            stock_code=c,
            stock_name=(names[i] if i < len(names) else ''),
            board=board(c),
            msg_idx=i,
        ))
rec = pd.DataFrame(rows)
print('推荐记录（股票级）: %d 条' % len(rec))
print('  日期: %s ~ %s' % (rec['recommendation_date'].min(),
                           rec['recommendation_date'].max()))

# ============ 2. 读日线（2025 + 2026）============
print('\n读取日线 …')
d25 = read_pq(os.path.join(r'D:\A股历史日线', '2025.parquet'))
print('  2025: %d 行' % len(d25))
p26 = os.path.join(WS, 'research', 'output', 'daily_2026_subset.parquet')
d26 = read_pq(p26) if os.path.exists(p26) else None
if d26 is not None:
    print('  2026: %d 行（仅推荐涉及股票）' % len(d26))
else:
    print('  ⚠️ 2026 日线未生成，2026 记录将跳过')

d_all = pd.concat([d25, d26], ignore_index=True) if d26 is not None else d25
d_all['code6'] = d_all['code'].astype(str).str[-6:]
d_all['d'] = d_all['date'].astype(str).str.replace('-', '', regex=False)
by_code = {}
for code, g in d_all.groupby('code6'):
    by_code[code] = g.set_index('d').sort_index()
print('  索引股票数: %d' % len(by_code))

# ============ 3. 读集合竞价（真实竞价）============
print('\n读取 2025-2026 集合竞价 …')
auc_open = {}
for y in ['2025', '2026']:
    p = os.path.join(r'E:\A股数据\auction_open', '%s.parquet' % y)
    if not os.path.exists(p):
        continue
    d = read_pq(p)
    d['d'] = d['trade_date'].astype(str)
    d['code6'] = d['ts_code'].astype(str).str[:6]
    auc_open[y] = d
    print('  %s: %d 行' % (y, len(d)))

# ============ 4. 计算表现 ============
print('\n计算每条推荐的行情表现 …')

results = []
skipped = defaultdict(int)

for _, r in rec.iterrows():
    code = r['stock_code']
    rec_d = r['recommendation_date'].replace('-', '')
    year = rec_d[:4]

    rec_out = dict(
        recommendation_date=r['recommendation_date'],
        recommendation_time=r['recommendation_time'],
        send_time=r['send_time'],
        adviser_sender=r['adviser_sender'],
        adviser_raw=r['adviser_raw'],
        stock_code=code, stock_name=r['stock_name'], board=r['board'],
        data_quality_status='',
        # 特征（决策时点可用）
        prev_close=None, prev_pct=None,
        auction_gap=None, auction_vol=None, auction_amount=None,
        open_gap=None, open_px=None,
        # 表现（未来）
        d0_high_pct=None, d0_low_pct=None, d0_close_pct=None,
        d0_touch_limit=None, d0_seal_limit=None, d0_open_limit=None,
        d0_broke_limit=None,
        d1_open_pct=None, d1_high_pct=None, d1_low_pct=None, d1_close_pct=None,
        d2_close_pct=None, d3_close_pct=None, d5_close_pct=None,
        d1to5_max_gain=None, d1to5_max_loss=None,
        limit_ratio=None, limit_price=None,
    )

    if code not in by_code:
        rec_out['data_quality_status'] = 'no_daily_data'
        skipped['no_daily_data'] += 1
        results.append(rec_out)
        continue

    g = by_code[code]
    if rec_d not in g.index:
        rec_out['data_quality_status'] = 'rec_date_not_trading'
        skipped['rec_date_not_trading'] += 1
        results.append(rec_out)
        continue

    # 找 T-1 和 T
    idx = list(g.index)
    pos = idx.index(rec_d)
    if pos == 0:
        rec_out['data_quality_status'] = 'no_prev_day'
        skipped['no_prev_day'] += 1
        results.append(rec_out)
        continue

    prev = g.iloc[pos - 1]
    cur = g.iloc[pos]
    rec_out['prev_close'] = float(prev['day_c'])
    # 前一日涨跌幅：需要 T-2
    if pos >= 2:
        rec_out['prev_pct'] = float(prev['day_c']) / float(g.iloc[pos - 2]['day_c']) - 1

    pc = float(prev['day_c'])
    lr = limit_ratio(code, r['stock_name'])
    rec_out['limit_ratio'] = lr
    lp = limit_price(pc, lr)
    dp = down_price(pc, lr)
    rec_out['limit_price'] = lp

    # ---- 竞价（真实竞价数据）----
    ay = auc_open.get(year)
    if ay is not None:
        sub = ay[(ay['code6'] == code) & (ay['d'] == rec_d)]
        if len(sub):
            a = sub.iloc[0]
            rec_out['auction_gap'] = float(a['open']) / pc - 1 if pc else None
            rec_out['auction_vol'] = float(a['vol']) if pd.notna(a.get('vol')) else None
            rec_out['auction_amount'] = float(a['amount']) if pd.notna(a.get('amount')) else None

    # ---- 开盘 ----
    o = float(cur['o930']) if pd.notna(cur['o930']) else None
    if o is None:
        o = float(cur['day_c'])   # 兜底：用收盘代替（标记）
        rec_out['data_quality_status'] = 'open_from_close'
    rec_out['open_px'] = o
    rec_out['open_gap'] = o / pc - 1 if (o and pc) else None

    # ---- D0 表现 ----
    hi = float(cur['day_h'])
    lo = float(cur['day_l'])
    cl = float(cur['day_c'])
    rec_out['d0_high_pct'] = hi / pc - 1
    rec_out['d0_low_pct'] = lo / pc - 1
    rec_out['d0_close_pct'] = cl / pc - 1
    tol = 0.001
    rec_out['d0_touch_limit'] = bool(hi >= lp - tol) if lp else None
    rec_out['d0_seal_limit'] = bool(cl >= lp - tol) if lp else None
    rec_out['d0_open_limit'] = bool(o >= lp - tol) if (lp and o) else None
    # 炸板：触及涨停但收盘未封
    if rec_out['d0_touch_limit'] and not rec_out['d0_seal_limit']:
        rec_out['d0_broke_limit'] = True
    elif rec_out['d0_touch_limit']:
        rec_out['d0_broke_limit'] = False
    else:
        rec_out['d0_broke_limit'] = None

    # ---- 后续日 ----
    def at(k):
        return g.iloc[pos + k] if pos + k < len(g) else None

    for k, tag in [(1, 'd1'), (2, 'd2'), (3, 'd3'), (5, 'd5')]:
        nxt = at(k)
        if nxt is None:
            continue
        if k == 1:
            rec_out['d1_open_pct'] = float(nxt['o930']) / cl - 1 if pd.notna(nxt['o930']) else None
            rec_out['d1_high_pct'] = float(nxt['day_h']) / cl - 1
            rec_out['d1_low_pct'] = float(nxt['day_l']) / cl - 1
            rec_out['d1_close_pct'] = float(nxt['day_c']) / cl - 1
        rec_out['%s_close_pct' % tag] = float(nxt['day_c']) / cl - 1

    # D+1~D+5 最大有利/不利
    mg, ml = [], []
    for k in range(1, 6):
        nxt = at(k)
        if nxt is None:
            continue
        mg.append(float(nxt['day_h']) / cl - 1)
        ml.append(float(nxt['day_l']) / cl - 1)
    if mg:
        rec_out['d1to5_max_gain'] = max(mg)
        rec_out['d1to5_max_loss'] = min(ml)

    results.append(rec_out)

df = pd.DataFrame(results)
print('  生成记录: %d' % len(df))
print('  数据质量:')
for k, v in df['data_quality_status'].value_counts().items():
    print('    %-24s %d' % (k if k else '(正常)', v))
print('  跳过原因: %s' % dict(skipped))

p = os.path.join(OUT, 'recommendation_performance_dataset.csv')
df.to_csv(p, index=False, encoding='utf-8-sig')
print('\n已保存: %s' % p)

# 快速统计
valid = df[df['d0_close_pct'].notna()]
print('\n' + '=' * 84)
print('初步统计（有效记录 %d 条）' % len(valid))
print('=' * 84)
print('  D0 收盘涨跌幅: 均值 %+.2f%%  中位数 %+.2f%%  胜率 %.1f%%'
      % (100 * valid['d0_close_pct'].mean(), 100 * valid['d0_close_pct'].median(),
         100 * (valid['d0_close_pct'] > 0).mean()))
print('  D0 最高涨幅  : 均值 %+.2f%%' % (100 * valid['d0_high_pct'].mean()))
print('  D0 最低跌幅  : 均值 %+.2f%%' % (100 * valid['d0_low_pct'].mean()))
print('  D0 触及涨停  : %d / %d (%.1f%%)'
      % (valid['d0_touch_limit'].sum(), len(valid),
         100 * valid['d0_touch_limit'].sum() / len(valid)))
print('  D0 涨停收盘  : %d (%.1f%%)'
      % (valid['d0_seal_limit'].sum(), 100 * valid['d0_seal_limit'].sum() / len(valid)))
print('  D0 一字涨停  : %d (%.1f%%)'
      % (valid['d0_open_limit'].sum(), 100 * valid['d0_open_limit'].sum() / len(valid)))
print('  D0 炸板      : %d' % (valid['d0_broke_limit'] == True).sum())
if valid['d1_close_pct'].notna().sum():
    v1 = valid[valid['d1_close_pct'].notna()]
    print('  D1 收盘涨跌幅: 均值 %+.2f%%  胜率 %.1f%%'
          % (100 * v1['d1_close_pct'].mean(), 100 * (v1['d1_close_pct'] > 0).mean()))
