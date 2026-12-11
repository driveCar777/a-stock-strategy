# -*- coding: utf-8 -*-
r"""日线数据来源盘点（只读）

盘点：
  1. 本地文件源（BDP_*、warehouse）
  2. 已有 API 接口
  3. 分钟线聚合为日线的可行性（derived）
"""
import os
import sys
import json
import zipfile
import datetime

ROOT = r'D:\DeepseekHarness\股票分析投资'
sys.path.insert(0, ROOT)
sys.path.insert(0, os.path.join(ROOT, '.pylibs'))
sys.path.insert(0, r'C:\Users\Phoenix\.pylibs')

OUT = os.path.join(ROOT, 'runtime')
os.makedirs(OUT, exist_ok=True)

print('=' * 78)
print('日线数据来源盘点')
print('=' * 78)
res = {}

# ---------- 1. 本地文件源 ----------
print('\n[1] 本地文件源')
BASE = r'E:\A股量化数据仓库\01_原始数据\百度网盘_2000-26.4'
sources = [
    ('BDP_Daily_All', os.path.join(BASE, r'股票日线\股票全量数据.zip'),
     '1991-04-03', '2025-12-31'),
    ('BDP_Daily_None', os.path.join(BASE, r'股票更新至4.30\每只股票一个文件\不复权.zip'),
     '2000-01-04', '2026-04-24'),
    ('BDP_Daily_Fwd', os.path.join(BASE, r'股票更新至4.30\每只股票一个文件\前复权.zip'),
     '2000-01-04', '2026-04-24'),
    ('BDP_Daily_Bwd', os.path.join(BASE, r'股票更新至4.30\每只股票一个文件\后复权.zip'),
     '2000-01-04', '2026-04-24'),
    ('BDP_1d_price', os.path.join(BASE, r'A股分钟数据\1d_price.zip'),
     '2010-01-04', '2026-03-13'),
]
file_cov = []
for nm, p, dmin, dmax in sources:
    ex = os.path.exists(p)
    sz = round(os.path.getsize(p) / 1024**2, 1) if ex else 0
    print('  %-16s %s  %8.1f MB  %s ~ %s'
          % (nm, '✅' if ex else '❌', sz, dmin, dmax))
    file_cov.append(dict(name=nm, exists=ex, size_mb=sz,
                         min=dmin, max=dmax))
res['file_sources'] = file_cov

# 最新覆盖
latest_file = max(c['max'] for c in file_cov if c['exists'])
print('\n  文件源最新日线日期: %s' % latest_file)

# ---------- 2. 分钟线可用性 ----------
print('\n[2] 分钟线可用性（可用于聚合日线）')
d1 = r'E:\A股数据\1min_全市场'
if os.path.isdir(d1):
    files = [f for f in os.listdir(d1) if f.endswith('.parquet')]
    print('  1min_全市场: %d 只股票' % len(files))
    # 抽查最新日期
    import pandas as pd
    sample = files[0]
    df = pd.read_parquet(os.path.join(d1, sample),
                         columns=['trade_time'])
    ds = pd.to_datetime(df['trade_time'].astype(str)).dt.strftime('%Y-%m-%d')
    print('  样例 %s: %s ~ %s, %d 行'
          % (sample, ds.min(), ds.max(), len(df)))
    res['minute_available'] = dict(stocks=len(files),
                                   sample_min=ds.min(),
                                   sample_max=ds.max())
    print('  -> 分钟线可聚合为日线（derived_daily）')

# ---------- 3. API 接口 ----------
print('\n[3] API 接口（已实测）')
api_status = dict(
    stk_mins='✅ 可用（分钟线，可聚合日线）',
    stk_auction='✅ 可用',
    stk_auction_o='✅ 可用',
    daily='❌ api not purchased',
    stk_daily='❌ api not purchased',
    daily_bar='❌ api not purchased',
    pro_bar='❌ api not purchased',
    stk_daily_bar='❌ api not purchased',
)
for k, v in api_status.items():
    print('  %-16s %s' % (k, v))
res['api_status'] = api_status

# ---------- 4. 方案比较 ----------
print('\n' + '=' * 78)
print('日线来源方案比较')
print('=' * 78)
plans = [
    dict(id='A', name='BDP_Daily_None 文件源',
         coverage='2000-01-04 ~ 2026-04-24',
         gap='2026-04-25 ~ 至今（约 7.5 个月）',
         cost='0', quality='官方复权口径明确',
         verdict='可用但缺 2026-04-25 以后'),
    dict(id='B', name='分钟线聚合 derived_daily',
         coverage='2026-06-01 ~ 2026-12-04（1min_全市场实际范围）',
         gap='2026-12-05 ~ 至今',
         cost='0（本地已有，仅需计算）',
         quality='derived：由241根分钟聚合，非官方日线；需标记 derived',
         verdict='✅ 推荐：可补齐 2026-06~12-04'),
    dict(id='C', name='stk_mins API 拉取后聚合',
         coverage='可按日期范围拉任意历史',
         gap='受 API 限流，3850股×N日',
         cost='高（1.2s/次）',
         quality='derived',
         verdict='仅用于缺口补数，不做全量'),
    dict(id='D', name='购买日线 API 权限',
         coverage='若支持则最完整',
         gap='—',
         cost='需付费',
         quality='官方口径',
         verdict='仅在 A/B/C 不足时考虑'),
]
for p in plans:
    print('\n  [%s] %s' % (p['id'], p['name']))
    for k in ('coverage', 'gap', 'cost', 'quality', 'verdict'):
        print('      %-8s %s' % (k, p[k]))
res['plans'] = plans

# ---------- 5. 结论 ----------
print('\n' + '=' * 78)
print('结论')
print('=' * 78)
print('  1. 本地文件源日线最新到 2026-04-24（BDP_Daily_None）')
print('  2. 1min_全市场 覆盖 2026-06-01 ~ 2026-12-04，可聚合为日线')
print('  3. 日线 API 全部无权限')
print('  => 用方案B（分钟聚合 derived_daily）补齐 2026-06~12-04')
print('  => 2026-04-25~05-31 与 2026-12-05 起：需分钟 API 拉取后聚合')
print('  => 购买日线权限非当前必要，可用 derived 方案替代')

p = os.path.join(OUT, 'daily_source_inventory.json')
json.dump(res, open(p, 'w', encoding='utf-8'), ensure_ascii=False, indent=1)
print('\n已写 %s' % p)
