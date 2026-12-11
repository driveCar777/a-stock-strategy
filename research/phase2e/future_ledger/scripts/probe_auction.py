# -*- coding: utf-8 -*-
"""深挖 auction 系列数据与可用更新渠道"""
import os
import sys

WS = r'D:\DeepseekHarness\股票分析投资'
sys.path.insert(0, WS)
sys.path.insert(0, os.path.join(WS, '.pylibs'))
sys.path.insert(0, r'C:\Users\Phoenix\.pylibs')
import pandas as pd

BASE = r'E:\A股数据'


def show(path, name):
    try:
        df = pd.read_parquet(path)
    except Exception as e:
        print('  %s: 读取失败 %s' % (name, e))
        return
    print('\n[%s]' % name)
    print('  行数: %d' % len(df))
    print('  列: %s' % list(df.columns))
    for c in ('trade_date', 'datetime', 'dt', 'date'):
        if c in df.columns:
            ds = df[c].astype(str).str[:10].str.replace('-', '')
            print('  日期范围: %s ~ %s' % (ds.min(), ds.max()))
            if ds.max() >= '20261201':
                recent = sorted(set(ds[ds >= '20261201']))
                print('  12月交易日: %s' % recent)
            break
    print('  样例:')
    print(df.head(2).to_string())


show(os.path.join(BASE, 'auction_detail', '2026.parquet'), 'auction_detail 2026')
show(os.path.join(BASE, 'auction_open', '2026.parquet'), 'auction_open 2026')
show(os.path.join(BASE, 'auction_oc', '2026.parquet'), 'auction_oc 2026')

# 检查 002111 在 auction_detail 中
print('\n' + '=' * 70)
print('002111 / 六只推荐股 在 auction_detail')
print('=' * 70)
df = pd.read_parquet(os.path.join(BASE, 'auction_detail', '2026.parquet'))
tsc = [c for c in df.columns if 'code' in c.lower() or 'symbol' in c.lower()]
print('  代码列: %s' % tsc)
if tsc:
    codec = tsc[0]
    df['_c6'] = df[codec].astype(str).str[:6]
    for c in ['002111', '300353', '603496', '603583', '002086', '002268', '002272']:
        sub = df[df['_c6'] == c]
        if len(sub):
            dc = [x for x in ('trade_date', 'datetime', 'dt', 'date') if x in df.columns][0]
            ds = sub[dc].astype(str).str[:10].str.replace('-', '')
            print('  %s: %d 行, %s ~ %s' % (c, len(sub), ds.min(), ds.max()))
        else:
            print('  %s: 不在 auction_detail' % c)

# 生产脚本中的数据更新工具
print('\n' + '=' * 70)
print('生产脚本中的数据更新工具')
print('=' * 70)
sd = os.path.join(WS, 'stock_strategy', 'scripts')
if os.path.isdir(sd):
    for f in sorted(os.listdir(sd)):
        if any(k in f.lower() for k in ('update', 'fetch', 'download', 'data', 'sync', 'import')):
            print('  %s' % f)
