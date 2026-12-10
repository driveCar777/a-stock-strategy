# -*- coding: utf-8 -*-
"""从 2026 分钟数据聚合日线，供研究使用

输出：research/output/daily_2026.parquet
字段与 D:\\A股历史日线 对齐：date, day_c, day_h, day_l, o930, c1500, vol, amount, code, name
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
import pyarrow as pa

MIN_DIR = r'E:\A股数据\1min_全市场'
OUT_DIR = os.path.join(WS, 'research', 'output')
os.makedirs(OUT_DIR, exist_ok=True)
OUT = os.path.join(OUT_DIR, 'daily_2026.parquet')

print('=' * 76)
print('2026 日线聚合（从分钟）')
print('=' * 76)

files = sorted(f for f in os.listdir(MIN_DIR) if f.endswith('.parquet'))
print('分钟文件: %d' % len(files))

rows = []
for i, f in enumerate(files):
    p = os.path.join(MIN_DIR, f)
    try:
        d = pq.read_table(p).to_pandas()
    except Exception as e:
        print('  跳过 %s: %s' % (f, e))
        continue
    if not len(d):
        continue
    d['d'] = d['trade_time'].astype(str).str[:10]
    d['hm'] = d['trade_time'].astype(str).str[11:16]
    code = f.replace('.parquet', '')

    for day, g in d.groupby('d'):
        g = g.sort_values('hm')
        o930 = g[g['hm'] == '09:30']
        c1500 = g[g['hm'] == '15:00']
        rows.append(dict(
            date=day,
            code=code,
            day_c=float(g.iloc[-1]['close']),
            day_h=float(g['high'].max()),
            day_l=float(g['low'].min()),
            o930=float(o930.iloc[0]['open']) if len(o930) else None,
            c1500=float(c1500.iloc[0]['close']) if len(c1500) else None,
            vol=float(g['vol'].sum()),
            amount=float(g['amount'].sum()),
            name='',   # 分钟数据无名称，后续从别处补
        ))
    if (i + 1) % 500 == 0:
        print('  进度 %d/%d' % (i + 1, len(files)), flush=True)

df = pd.DataFrame(rows)
print('聚合完成: %d 行, %d 只股票, %d 个交易日'
      % (len(df), df['code'].nunique(), df['date'].nunique()))
print('  日期范围: %s ~ %s' % (df['date'].min(), df['date'].max()))

# 补股票名称（从 2025 日线取）
try:
    d25 = pq.read_table(os.path.join(r'D:\A股历史日线', '2025.parquet'),
                        columns=['code', 'name']).to_pandas()
    d25['code6'] = d25['code'].astype(str).str[-6:]
    nm = d25.drop_duplicates('code6').set_index('code6')['name'].to_dict()
    df['name'] = df['code'].apply(lambda c: nm.get(str(c)[:6], ''))
    print('  已补名称: %d / %d' % (df['name'].astype(str).str.len() > 0, len(df)))
    known = (df['name'].astype(str).str.len() > 0).sum()
    print('  有名称: %d (%.1f%%)' % (known, 100 * known / len(df)))
except Exception as e:
    print('  名称补全失败: %s' % e)

df.to_parquet(OUT, index=False)
print('\n已保存: %s (%.1f MB)' % (OUT, os.path.getsize(OUT) / 1024 / 1024))
print('  列: %s' % list(df.columns))
