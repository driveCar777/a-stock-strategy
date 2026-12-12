# -*- coding: utf-8 -*-
r"""任务4 执行：修复空交易日历 + 验证定时任务自动补 12-11

步骤：
  1. 检查 coverage_calendar.csv 为空的原因
  2. 生成正确的 2026 交易日历
  3. 运行定时任务脚本（run_daily_update.bat）
  4. 验证 12-11 是否被自动补齐
"""
import os
import sys
import json
import csv
import sqlite3
import datetime
import subprocess

ROOT = r'D:\DeepseekHarness\股票分析投资'
os.chdir(ROOT)
for _p in (ROOT, os.path.join(ROOT, '.pylibs'), r'C:\Users\Phoenix\.pylibs'):
    if _p not in sys.path:
        sys.path.insert(0, _p)

DB = r'stock_strategy\data\stock.db'
CAL = r'E:\A股量化数据仓库\00_metadata\coverage_calendar.csv'

print('=' * 78)
print('任务4：修复交易日历 + 验证定时任务补 12-11')
print('=' * 78)

# ---------- 1. 检查日历文件 ----------
print('\n[1] 检查 coverage_calendar.csv')
print('  存在: %s' % os.path.exists(CAL))
if os.path.exists(CAL):
    with open(CAL, encoding='utf-8-sig', errors='replace') as f:
        head = f.read(400)
    print('  前400字符: %r' % head[:400])

# ---------- 2. 从 API/DB 生成交易日历 ----------
print('\n[2] 生成正确的 2026 交易日历')
import apiclient as ac
c = sqlite3.connect(DB, timeout=60)

# 方法：用 stk_auction_o 逐日探测 2026 全年（每年约250天，太慢）
# 更快：从已有数据 + 已知交易日规则推断
# 用 DB 中已有的交易日 + API 单股分钟数据探测
cal_days = set()

# 从各表收集
for t in ('auction_data', 'daily_bars', 'minute_bars'):
    try:
        cal_days |= set(str(x[0]) for x in c.execute(
            'SELECT DISTINCT trade_date FROM %s' % t))
    except Exception:
        pass
print('  DB 已有交易日: %d (%s ~ %s)'
      % (len(cal_days), min(cal_days) if cal_days else '-',
         max(cal_days) if cal_days else '-'))

# 用 API 探测 2026-12 的交易日（近期）
print('\n  用 stk_mins 探测 2026-12-01 ~ 12-15 交易日:')
import pandas as pd
try:
    r = ac.call('stk_mins', {'ts_code': '000001.SZ', 'freq': '1min',
                             'start_date': '2026-12-01 09:00:00',
                             'end_date': '2026-12-15 15:30:00'}, retries=2)
    it = r.get('items') or []
    if it:
        df = pd.DataFrame(it, columns=r['fields'])
        ds = pd.to_datetime(df['trade_time'].astype(str)).dt.strftime('%Y-%m-%d')
        got = sorted(set(ds))
        print('    API 返回交易日: %s' % got)
        cal_days |= set(got)
except Exception as e:
    print('    探测失败: %s' % str(e)[:80])

# ---------- 3. 重写交易日历 ----------
print('\n[3] 重写交易日历')
os.makedirs(os.path.dirname(CAL), exist_ok=True)
days_sorted = sorted(d for d in cal_days if d and len(d) == 10)
with open(CAL, 'w', encoding='utf-8-sig', newline='') as f:
    w = csv.writer(f)
    w.writerow(['trade_date', 'is_trading_day', 'source'])
    for d in days_sorted:
        w.writerow([d, '1', 'rebuilt_from_db_plus_api'])
print('  写入 %d 个交易日 (%s ~ %s)'
      % (len(days_sorted), days_sorted[0], days_sorted[-1]))

# ---------- 4. 运行定时任务 ----------
print('\n[4] 运行定时任务（run_daily_update.bat）')
r = subprocess.run(['cmd', '/c', 'run_daily_update.bat'], cwd=ROOT,
                   capture_output=True, text=True, encoding='gbk',
                   errors='replace', timeout=900)
print('  退出码: %d' % r.returncode)

# ---------- 5. 验证 12-11 ----------
print('\n[5] 验证 2026-12-11 数据')
c = sqlite3.connect(DB, timeout=60)
c.row_factory = sqlite3.Row
for t in ('daily_bars', 'minute_bars', 'auction_data'):
    try:
        rows = c.execute("""SELECT COUNT(*) n, COUNT(DISTINCT ts_code) s
            FROM %s WHERE trade_date='2026-12-11'""" % t).fetchone()
        print('  %-14s %d 行 / %d 股 %s'
              % (t, rows['n'], rows['s'],
                 '✅ 有数据' if rows['n'] else '⚠️ 无数据'))
    except Exception as e:
        print('  %-14s 查询失败 %s' % (t, str(e)[:50]))

# 检查缺口任务状态
try:
    rows = c.execute("""SELECT data_type, status FROM data_gap_tasks
        WHERE trade_date='2026-12-11'""").fetchall()
    print('\n  缺口任务状态: %s'
          % ([(r['data_type'], r['status']) for r in rows] or '无记录'))
except Exception:
    pass

# 最新数据日期
print('\n  各表最新日期:')
for t in ('daily_bars', 'minute_bars', 'auction_data'):
    try:
        d = c.execute('SELECT MAX(trade_date) FROM %s' % t).fetchone()[0]
        print('    %-14s %s' % (t, d))
    except Exception:
        pass

c.close()

# 6. 日志
print('\n[6] 更新日志最后 8 行:')
log = os.path.join(ROOT, 'runtime', 'daily_update.log')
if os.path.exists(log):
    try:
        lines = open(log, encoding='gbk', errors='replace').read().splitlines()
        for ln in lines[-8:]:
            print('    %s' % ln[:110])
    except Exception as e:
        print('    读取失败: %s' % e)
