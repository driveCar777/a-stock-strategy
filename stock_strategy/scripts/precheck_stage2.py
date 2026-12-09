# -*- coding: utf-8 -*-
"""第二阶段开发前检查：确认第一阶段数据可靠"""
import sys
import os
import sqlite3

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
from config import settings as C

con = sqlite3.connect(C.DB_PATH)
con.row_factory = sqlite3.Row

print('=== 1. 数据库表 ===')
for r in con.execute("select name from sqlite_master where type='table' and name not like 'sqlite_%'"):
    n = con.execute('select count(*) from "%s"' % r[0]).fetchone()[0]
    print('  %-22s %8d 行' % (r[0], n))

print('\n=== 2. 分钟数据覆盖 ===')
for r in con.execute('select ts_code,freq,count(*) c,min(trade_date) a,max(trade_date) b,'
                     'count(distinct trade_date) d from minute_bars '
                     'group by ts_code,freq order by ts_code,freq'):
    print('  %-11s %-6s %6d根  %3d天  %s ~ %s'
          % (r['ts_code'], r['freq'], r['c'], r['d'], r['a'], r['b']))

print('\n=== 3. 每日根数分布（1min）===')
q = ("select ts_code, case when c=241 then '241' when c<241 then '<241' else '>241' end k, "
     "count(*) n from (select ts_code,trade_date,count(*) c from minute_bars "
     "where freq='1min' group by ts_code,trade_date) group by ts_code,k")
for r in con.execute(q):
    print('  %-11s %-6s %d 天' % (r['ts_code'], r['k'], r['n']))

print('\n=== 4. 重复时间戳 ===')
q = ("select ts_code,count(*) c from (select ts_code,trade_time,count(*) n from minute_bars "
     "where freq='1min' group by ts_code,trade_time having n>1) group by ts_code")
rows = list(con.execute(q))
if not rows:
    print('  无重复')
else:
    for r in rows:
        print('  %s 重复 %d' % (r['ts_code'], r['c']))

print('\n=== 5. 单位核实（2026-12-08 09:30 首根）===')
for r in con.execute("select ts_code,trade_time,close,vol,amount from minute_bars "
                     "where freq='1min' and trade_date='2026-12-08' and trade_time like '%09:30%' "
                     "order by ts_code"):
    vwap = (r['amount'] / r['vol']) if r['vol'] else 0
    print('  %-11s %s 收%8.2f  vol=%12.0f  amount=%15.0f  额/量=%8.4f'
          % (r['ts_code'], r['trade_time'][11:], r['close'], r['vol'], r['amount'], vwap))

print('\n=== 6. 时间顺序检查（应为升序）===')
for code in ['601398.SH', '000001.SZ', '300750.SZ']:
    rows = con.execute('select trade_time from minute_bars where ts_code=? and freq=? '
                       'order by trade_time asc', (code, '1min')).fetchall()
    ts = [r[0] for r in rows]
    asc_ok = all(ts[i] <= ts[i + 1] for i in range(len(ts) - 1))
    print('  %-11s %d 根  升序=%s  首=%s 末=%s'
          % (code, len(ts), asc_ok, ts[0][11:] if ts else '-', ts[-1][11:] if ts else '-'))

print('\n=== 7. 交易时段分布检查 ===')
for code in ['601398.SH']:
    q = ("select substr(trade_time,12,5) hm, count(*) c from minute_bars "
         "where ts_code=? and freq='1min' and trade_date='2026-12-08' group by hm order by hm")
    rows = list(con.execute(q, (code,)))
    in_lunch = [r['hm'] for r in rows if '11:31' <= r['hm'] <= '13:00']
    print('  %s 当日 %d 个分钟点，午休时段出现 %d 个' % (code, len(rows), len(in_lunch)))
    print('    首 %s  末 %s' % (rows[0]['hm'], rows[-1]['hm']))

print('\n=== 8. 日线聚合表 ===')
for r in con.execute('select ts_code, count(*) n, min(trade_date) a, max(trade_date) b, '
                     'group_concat(distinct source) s from daily_bars group by ts_code'):
    print('  %-11s %3d 天  %s ~ %s  来源=%s' % (r['ts_code'], r['n'], r['a'], r['b'], r['s']))

print('\n=== 9. 数据质量问题 ===')
print('  data_issues:', con.execute('select count(*) from data_issues').fetchone()[0])

print('\n=== 10. OHLC 合理性抽样 ===')
q = ("select ts_code, count(*) bad from minute_bars where freq='1min' and ("
     "low > min(open,close) or high < max(open,close) or low > high or open<=0 or close<=0"
     ") group by ts_code")
rows = list(con.execute(q))
if not rows:
    print('  全部合理')
else:
    for r in rows:
        print('  %s 异常 %d 根' % (r['ts_code'], r['bad']))
con.close()
