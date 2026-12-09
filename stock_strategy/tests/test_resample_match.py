# -*- coding: utf-8 -*-
"""验证本地重采样与官方 API 是否完全一致"""
import sys
import os

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

from src.database.dao import Dao
from src.analysis import base as B

dao = Dao()
code = '601398.SH'
one = dao.get_minute(code, '1min', ascending=True)
day = '2026-12-08'
one_day = [b for b in one if b['trade_date'] == day]

print('验证日: %s，1min 共 %d 根' % (day, len(one_day)))
print()
for p, label in [(5, '5min'), (15, '15min'), (30, '30min'), (60, '60min')]:
    mine = B.resample_minute(one_day, p)
    api = dao.get_minute(code, label, ascending=True)
    api_day = [b for b in api if b['trade_date'] == day]
    same_len = len(mine) == len(api_day)
    same_time = [x['trade_time'][11:16] for x in mine] == [x['trade_time'][11:16] for x in api_day]
    diffs = []
    if same_time:
        for a, b in zip(mine, api_day):
            for f in ('open', 'high', 'low', 'close'):
                if a[f] is None or b[f] is None:
                    continue
                if abs(a[f] - b[f]) > 1e-6:
                    diffs.append('%s %s %.4f vs %.4f' % (a['trade_time'][11:16], f, a[f], b[f]))
            for f in ('vol', 'amount'):
                if a[f] is None or b[f] is None:
                    continue
                if abs(a[f] - b[f]) > 1e-3:
                    diffs.append('%s %s %.1f vs %.1f' % (a['trade_time'][11:16], f, a[f], b[f]))
    print('%s  根数: 本地%2d / API%2d  时间序列一致=%s  数值差异=%d'
          % (label, len(mine), len(api_day), same_time, len(diffs)))
    if diffs:
        for d in diffs[:5]:
            print('      ', d)
    # 打印时间点对照
    if not same_time:
        print('      本地:', ' '.join(x['trade_time'][11:16] for x in mine))
        print('      API :', ' '.join(x['trade_time'][11:16] for x in api_day))
dao.close()
