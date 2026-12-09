# -*- coding: utf-8 -*-
"""调试趋势判定中间值"""
import sys
import os

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

from src.database.dao import Dao
from src.analysis import base as B
from src.analysis import trend as T

dao = Dao()
for code in ['601398.SH', '300750.SZ']:
    print('=' * 70)
    print(code)
    for freq in ['D', '60min']:
        bars = B.load_bars(dao, code, freq)
        r = T.analyze(bars)
        print('\n[%s] n=%d' % (freq, len(bars)))
        print('  close   =', bars[-1]['close'])
        print('  ma      =', r['ma'])
        print('  ma_avail=', r['ma_available'])
        print('  slope   =', r['ma_slope_pct_per_bar'])
        print('  dev     =', r['deviation'])
        print('  trend   =', r['trend'])
        print('  dur     =', r['trend_duration_bars'])
        print('  switch  =', r['trend_switch_recent'])
        # 打印最后几根的 MA5/MA20 关系
        closes = [b['close'] for b in bars]
        m5 = T.ma_series(closes, 5)
        m20 = T.ma_series(closes, 20)
        print('  最近 8 根 MA5 vs MA20:')
        for i in range(max(0, len(bars) - 8), len(bars)):
            if m5[i] is None or m20[i] is None:
                print('    %d: NA' % i)
            else:
                print('    %d: MA5=%.4f MA20=%.4f rel=%d' % (i, m5[i], m20[i], 1 if m5[i] > m20[i] else -1))
        print('  证据:')
        for e in r['evidence']:
            print('    -', e)
dao.close()
