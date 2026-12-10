# -*- coding: utf-8 -*-
"""只为「2026 年推荐涉及的股票」从分钟数据聚合日线

高效版：不做全市场，只处理推荐涉及的约 90 只股票。
输出：research/output/daily_2026_subset.parquet
"""
import os
import sys
from collections import defaultdict

WS = r'D:\DeepseekHarness\股票分析投资'
sys.path.insert(0, WS)
sys.path.insert(0, os.path.join(WS, '.pylibs'))
sys.path.insert(0, r'C:\Users\Phoenix\.pylibs')

import pandas as pd
import pyarrow.parquet as pq

MIN_DIR = r'E:\A股数据\1min_全市场'
OUT = os.path.join(WS, 'research', 'output', 'daily_2026_subset.parquet')
os.makedirs(os.path.dirname(OUT), exist_ok=True)

# 找出 2026 推荐涉及的股票 + 其前后交易日需要的相邻股票（同上）
recs = pd.read_csv(os.path.join(WS, 'wechat_recs.csv'), encoding='utf-8-sig')
recs['date'] = recs['date'].astype(str)
recs26 = recs[recs['date'].str.startswith('2026')]
codes = set()
for c in recs26['codes']:
    for x in str(c).split():
        if x.isdigit() and len(x) == 6:
            codes.add(x)
print('2026 推荐涉及股票: %d 只' % len(codes))

files = []
for c in sorted(codes):
    suffix = '.SH' if c.startswith('6') else '.SZ'
    f = c + suffix
    if os.path.exists(os.path.join(MIN_DIR, f + '.parquet')):
        files.append(f)
print('分钟库中有数据: %d / %d' % (len(files), len(codes)))
missing = [c for c in sorted(codes)
           if not os.path.exists(os.path.join(MIN_DIR,
               c + ('.SH' if c.startswith('6') else '.SZ') + '.parquet'))]
if missing:
    print('缺失: %s' % missing)

rows = []
for i, f in enumerate(files):
    p = os.path.join(MIN_DIR, f + '.parquet')
    try:
        d = pq.read_table(p).to_pandas()
    except Exception as e:
        print('  跳过 %s: %s' % (f, e))
        continue
    if not len(d):
        continue
    d['d'] = d['trade_time'].astype(str).str[:10]
    d['hm'] = d['trade_time'].astype(str).str[11:16]
    code = f.split('.')[0]

    for day, g in d.groupby('d'):
        g = g.sort_values('hm')
        o930 = g[g['hm'] == '09:30']
        rows.append(dict(
            date=day, code=code,
            day_c=float(g.iloc[-1]['close']),
            day_h=float(g['high'].max()),
            day_l=float(g['low'].min()),
            o930=float(o930.iloc[0]['open']) if len(o930) else None,
            c1500=float(g.iloc[-1]['close']),
            vol=float(g['vol'].sum()),
            amount=float(g['amount'].sum()),
            name='',
        ))
    if (i + 1) % 20 == 0:
        print('  进度 %d/%d' % (i + 1, len(files)), flush=True)

df = pd.DataFrame(rows)
print('聚合完成: %d 行, %d 只股票, %d 个交易日'
      % (len(df), df['code'].nunique() if len(df) else 0,
         df['date'].nunique() if len(df) else 0))

# 补名称
try:
    d25 = pq.read_table(os.path.join(r'D:\A股历史日线', '2025.parquet'),
                        columns=['code', 'name']).to_pandas()
    d25['code6'] = d25['code'].astype(str).str[-6:]
    nm = d25.drop_duplicates('code6').set_index('code6')['name'].to_dict()
    df['name'] = df['code'].apply(lambda c: nm.get(str(c)[:6], ''))
except Exception as e:
    print('  名称补全失败: %s' % e)

df.to_parquet(OUT, index=False)
print('已保存: %s (%.1f MB)' % (OUT, os.path.getsize(OUT) / 1024 / 1024))
