# -*- coding: utf-8 -*-
"""检查六只新推荐股票的行情数据可用性"""
import os
import sys

WS = r'D:\DeepseekHarness\股票分析投资'
sys.path.insert(0, WS)
sys.path.insert(0, os.path.join(WS, '.pylibs'))
sys.path.insert(0, r'C:\Users\Phoenix\.pylibs')
sys.path.insert(0, os.path.join(WS, 'research', 'phase2d'))
import pandas as pd
from phase2d_02_execution_delay import load_year_stock

CODES = {
    '300353': ('东土科技', '2026-12-01'),
    '603496': ('恒为科技', '2026-12-02'),
    '603583': ('捷昌驱动', '2026-12-03'),
    '002086': ('东方海洋', '2026-12-04'),
    '002268': ('电科网安', '2026-12-07'),
    '002272': ('川润股份', '2026-12-08'),
}

print('=' * 76)
print('六只股票行情数据可用性')
print('=' * 76)

cache = {}
for code, (name, rec_date) in CODES.items():
    print('\n%s %s  入选日期 %s' % (code, name, rec_date))
    for y in (2025, 2026):
        try:
            yr = load_year_stock(code, y)
        except Exception as e:
            print('  %d: 读取异常 %s' % (y, e))
            continue
        if not yr:
            print('  %d: 无数据' % y)
            continue
        ds = sorted(yr.keys())
        cache[(code, y)] = yr
        dec = [d for d in ds if d.startswith('202612')]
        print('  %d: %d 个交易日, %s ~ %s' % (y, len(ds), ds[0], ds[-1]))
        if dec:
            print('       12月: %s' % dec)

print('\n' + '=' * 76)
print('入选日期当日数据')
print('=' * 76)
for code, (name, rec_date) in CODES.items():
    d8 = rec_date.replace('-', '')
    yr = cache.get((code, 2026))
    if yr is None:
        print('  %s %s: 2026无分钟数据' % (code, name))
        continue
    bars = yr.get(d8)
    if bars is None:
        avail = [d for d in sorted(yr.keys()) if d >= '20261125']
        print('  %s %s %s: 当日无数据；11-25后可用: %s'
              % (code, name, rec_date, avail[-5:] if avail else '无'))
        continue
    b = bars.sort_values('hour_min')
    print('  %s %s %s: %d 根K线, 首 %s, 末 %s'
          % (code, name, rec_date, len(b),
             b.iloc[0]['hour_min'], b.iloc[-1]['hour_min']))

print('\n' + '=' * 76)
print('全市场分钟数据最大日期')
print('=' * 76)
mx = None
for (code, y), yr in list(cache.items())[:3]:
    for d in sorted(yr.keys()):
        if y == 2026:
            mx = max(mx or d, d)
print('  六只股票中 2026 最大日期: %s' % mx)
