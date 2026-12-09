# -*- coding: utf-8 -*-
"""检查 API 各周期的 K 线切分约定，用于对齐本地重采样"""
import sys
import os
import sqlite3

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
from config import settings as C

con = sqlite3.connect(C.DB_PATH)

for freq in ['5min', '15min', '30min', '60min']:
    rows = [r[0] for r in con.execute(
        "select trade_time from minute_bars where ts_code='601398.SH' and freq=? "
        "and trade_date='2026-12-08' order by trade_time", (freq,))]
    print('%s 共 %d 根:' % (freq, len(rows)))
    print('   ', ' '.join(x[11:16] for x in rows))

print()
rows = [r[0] for r in con.execute(
    "select trade_time from minute_bars where ts_code='601398.SH' and freq='1min' "
    "and trade_date='2026-12-08' order by trade_time")]
print('1min 共 %d 根' % len(rows))
print('  前6:', [x[11:16] for x in rows[:6]])
print('  后6:', [x[11:16] for x in rows[-6:]])
print('  午休前后:', [x[11:16] for x in rows if '11:25' <= x[11:16] <= '13:05'])
con.close()
