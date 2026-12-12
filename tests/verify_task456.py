# -*- coding: utf-8 -*-
r"""任务4/5/6 联合验证
4. 12-11 缺口核查 + 定时任务能否自动补齐
5. 12-08 后日线真实来源与标签
6. 2只缺失股票 + 2个失败日期明确记录
"""
import os
import sys
import json
import sqlite3
import datetime
import subprocess

ROOT = r'D:\DeepseekHarness\股票分析投资'
os.chdir(ROOT)
for _p in (ROOT, os.path.join(ROOT, '.pylibs'), r'C:\Users\Phoenix\.pylibs'):
    if _p not in sys.path:
        sys.path.insert(0, _p)

DB = r'stock_strategy\data\stock.db'
OUT = r'runtime'
res = {}

print('=' * 78)
print('任务4/5/6 联合验证')
print('=' * 78)

c = sqlite3.connect(DB, timeout=60)
c.row_factory = sqlite3.Row

# ============ 任务4：12-11 缺口 ============
print('\n【任务4】2026-12-11 缺口核查')
# 1. 交易日历核实
CAL = r'E:\A股量化数据仓库\00_metadata\coverage_calendar.csv'
cal_days = set()
if os.path.exists(CAL):
    import csv
    with open(CAL, encoding='utf-8-sig') as f:
        for r in csv.DictReader(f):
            d = (r.get('trade_date') or r.get('date') or '')[:10]
            if d:
                cal_days.add(d)
print('  coverage_calendar 天数: %d, 最后: %s'
      % (len(cal_days), max(cal_days) if cal_days else '-'))
for d in ('2026-12-08', '2026-12-09', '2026-12-10', '2026-12-11',
          '2026-12-12', '2026-12-13', '2026-12-14'):
    wd = datetime.date.fromisoformat(d).strftime('%A')
    print('    %s %-9s 在日历: %-5s' % (d, wd, d in cal_days))

# 2. 各表 12-08 后数据
print('\n  各表 12-08 后数据:')
for t in ('daily_bars', 'minute_bars', 'auction_data'):
    rows = c.execute("""SELECT trade_date, COUNT(*) n,
        COUNT(DISTINCT ts_code) s FROM %s
        WHERE trade_date > '2026-12-08' GROUP BY trade_date
        ORDER BY trade_date""" % t).fetchall()
    print('    %-14s: %s' % (t, [(r['trade_date'], r['s'])
                                  for r in rows] or '无'))

# 3. API 能否取 12-11
print('\n  API 能否取 2026-12-11:')
import apiclient as ac
for api, params in [('stk_mins', {'ts_code': '000001.SZ', 'freq': '1min',
                                  'start_date': '2026-12-11 09:00:00',
                                  'end_date': '2026-12-11 15:30:00'}),
                    ('stk_auction_o', {'trade_date': '20261211'})]:
    try:
        r = ac.call(api, params, retries=1)
        it = r.get('items') or []
        print('    %-16s %d 条 %s' % (api, len(it),
                                      '✅ 可取' if it else '⚠️ 空'))
    except Exception as e:
        print('    %-16s ❌ %s' % (api, str(e)[:70]))

c.close()

# ============ 任务5：12-08 后日线来源 ============
print('\n【任务5】12-08 后日线真实来源')
c = sqlite3.connect(DB, timeout=60)
c.row_factory = sqlite3.Row
rows = c.execute("""SELECT trade_date, source, COUNT(*) n,
    COUNT(DISTINCT ts_code) s FROM daily_bars
    WHERE trade_date >= '2026-12-05' GROUP BY trade_date, source
    ORDER BY trade_date""").fetchall()
if rows:
    print('  %-12s %-24s %5s %5s' % ('日期', '来源', '行', '股'))
    for r in rows:
        print('  %-12s %-24s %5d %5d'
              % (r['trade_date'], r['source'], r['n'], r['s']))
else:
    print('  无 12-05 之后数据')

# 检查 12-08 的具体记录
print('\n  2026-12-08 日线明细:')
rows = c.execute("""SELECT ts_code, open, high, low, close, vol, amount,
    source, bar_count FROM daily_bars WHERE trade_date='2026-12-08'""").fetchall()
for r in rows:
    print('    %-12s O=%.2f H=%.2f L=%.2f C=%.2f vol=%.0f src=%-22s bars=%s'
          % (r['ts_code'], r['open'], r['high'], r['low'], r['close'],
             r['vol'], r['source'], r['bar_count']))

# 用 API 独立核对
print('\n  用 stk_mins 核对 2026-12-08:')
try:
    import pandas as pd
    r = ac.call('stk_mins', {'ts_code': '000001.SZ', 'freq': '1min',
                             'start_date': '2026-12-08 09:00:00',
                             'end_date': '2026-12-08 15:30:00'}, retries=1)
    it = r.get('items') or []
    if it:
        df = pd.DataFrame(it, columns=r['fields'])
        df = df.sort_values('trade_time')
        api = dict(open=float(df.iloc[0]['open']),
                   high=float(df['high'].max()),
                   low=float(df['low'].min()),
                   close=float(df.iloc[-1]['close']),
                   vol=float(df['vol'].sum()), bars=len(df))
        db = c.execute("""SELECT * FROM daily_bars
            WHERE ts_code='000001.SZ' AND trade_date='2026-12-08'""").fetchone()
        if db:
            print('    API: O=%.2f H=%.2f L=%.2f C=%.2f vol=%.0f bars=%d'
                  % (api['open'], api['high'], api['low'], api['close'],
                     api['vol'], api['bars']))
            print('    DB : O=%.2f H=%.2f L=%.2f C=%.2f vol=%.0f bars=%s src=%s'
                  % (db['open'], db['high'], db['low'], db['close'],
                     db['vol'], db['bar_count'], db['source']))
            diffs = [abs(db['open'] - api['open']),
                     abs(db['high'] - api['high']),
                     abs(db['low'] - api['low']),
                     abs(db['close'] - api['close'])]
            print('    价格最大差: %.9f %s'
                  % (max(diffs), '✅ 一致' if max(diffs) < 1e-6 else '❌'))
            res['d1208_verify'] = dict(api=api,
                                       price_max_diff=max(diffs))
except Exception as e:
    print('    核对失败: %s' % str(e)[:80])

# ============ 任务6：失败项明确记录 ============
print('\n【任务6】失败项明确记录')
rows = c.execute("""SELECT ts_code, data_type, priority, status,
    attempts, last_error, last_try_at FROM backfill_queue
    WHERE status IN ('source_unavailable','failed','source_empty')
    ORDER BY ts_code""").fetchall()
print('  失败任务数: %d' % len(rows))
for r in rows:
    print('    %-12s %-8s %-3s %-20s attempts=%d err=%s'
          % (r['ts_code'], r['data_type'], r['priority'], r['status'],
             r['attempts'], (r['last_error'] or '')[:40]))
res['failed_tasks'] = [dict(r) for r in rows]

# 2个竞价失败日期
fixp = os.path.join(OUT, 'task3_result.json')
if os.path.exists(fixp):
    t3 = json.load(open(fixp, encoding='utf-8'))
    print('\n  任务3竞价失败日期:')
    # 从缺口反推
    rec_dates = [x[0] for x in c.execute(
        'SELECT DISTINCT recommendation_date FROM recommendations')]
    have = set(x[0] for x in c.execute(
        'SELECT DISTINCT trade_date FROM auction_data'))
    miss = [d for d in rec_dates if d not in have]
    print('    仍缺竞价日期的推荐日: %s' % (miss or '无'))
    res['auction_missing_rec_dates'] = miss

c.close()
json.dump(res, open(os.path.join(OUT, 'task456_verify.json'), 'w',
                    encoding='utf-8'), ensure_ascii=False, indent=1,
          default=str)
print('\n已写 runtime/task456_verify.json')
