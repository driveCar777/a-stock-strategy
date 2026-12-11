# -*- coding: utf-8 -*-
"""全面探测所有行情数据源的最新覆盖日期（查漏补缺第一步）"""
import os
import sys

WS = r'D:\DeepseekHarness\股票分析投资'
sys.path.insert(0, WS)
sys.path.insert(0, os.path.join(WS, '.pylibs'))
sys.path.insert(0, r'C:\Users\Phoenix\.pylibs')
import pandas as pd

BASE = r'E:\A股数据'


def probe_parquet(path):
    try:
        df = pd.read_parquet(path)
        cols = list(df.columns)
        for c in ('trade_date', 'datetime', 'dt', 'date', 'trade_time'):
            if c in cols:
                ds = df[c].astype(str).str[:10].str.replace('-', '')
                return len(df), ds.min(), ds.max(), cols
        return len(df), None, None, cols
    except Exception as e:
        return None, None, None, str(e)


print('=' * 80)
print('数据源最新覆盖日期探测')
print('=' * 80)

# 1. 1min_全市场 抽样
print('\n[1] E:/A股数据/1min_全市场')
probe_dir = os.path.join(BASE, '1min_全市场')
files = sorted([f for f in os.listdir(probe_dir) if f.endswith('.parquet')])
print('  文件数: %d' % len(files))
mx = 0
for f in files[::700]:
    n, dmin, dmax, cols = probe_parquet(os.path.join(probe_dir, f))
    print('  %-18s 行%-7s 日期 %s ~ %s' % (f, n, dmin, dmax))
    if dmax:
        mx = max(mx, int(dmax))
print('  => 抽样最大日期: %s' % mx)

# 2. 1min_推荐票
print('\n[2] E:/A股数据/1min_推荐票')
rdir = os.path.join(BASE, '1min_推荐票')
rf = sorted([f for f in os.listdir(rdir) if f.endswith('.parquet')])
print('  文件数: %d' % len(rf))
allmax = 0
for f in rf[:3] + rf[-3:]:
    n, dmin, dmax, cols = probe_parquet(os.path.join(rdir, f))
    print('  %-18s 行%-7s 日期 %s ~ %s' % (f, n, dmin, dmax))
    if dmax:
        allmax = max(allmax, int(dmax))
print('  => 抽样最大日期: %s' % allmax)

# 3. 检查 002111 是否在推荐票里
print('\n[3] 002111 是否在 1min_推荐票')
names = [f for f in rf if f.startswith('002111')]
print('  匹配文件: %s' % (names if names else '无'))

# 4. 六只推荐股是否在推荐票里
print('\n[4] 六只推荐股是否在 1min_推荐票')
for c in ['300353', '603496', '603583', '002086', '002268', '002272']:
    hit = [f for f in rf if f.startswith(c)]
    print('  %s: %s' % (c, '有' if hit else '无'))

# 5. auction 系列
print('\n[5] auction 系列')
for d in ['auction_open', 'auction_oc', 'auction_detail']:
    p = os.path.join(BASE, d)
    if not os.path.isdir(p):
        print('  %s: 目录不存在' % d)
        continue
    fs = sorted(os.listdir(p))
    print('  %s: %d 文件 -> %s' % (d, len(fs), fs[:12]))
    f0 = os.path.join(p, fs[0])
    if fs[0].endswith('.parquet'):
        n, dmin, dmax, cols = probe_parquet(f0)
        print('     样例 %s: 行%s 日期 %s ~ %s' % (fs[0], n, dmin, dmax))

# 6. _备份_20261207
print('\n[6] _备份_20261207')
b = os.path.join(BASE, '_备份_20261207')
if os.path.isdir(b):
    items = os.listdir(b)
    print('  内容: %s' % items[:10])
else:
    print('  不存在')

# 7. 仓库日线最新
print('\n[7] 仓库日线')
WH = r'E:\A股量化数据仓库\01_原始数据\百度网盘_2000-26.4'
if os.path.isdir(WH):
    for d in os.listdir(WH)[:8]:
        print('  %s' % d)
