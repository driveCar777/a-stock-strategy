# -*- coding: utf-8 -*-
r"""核实 derived_daily 真实来源 + 12-08 数据来历

疑点：1min_全市场 最后日期为 2026-12-04，但 daily_bars 显示到 2026-12-08
"""
import os
import sys
import sqlite3
import json

ROOT = r'D:\DeepseekHarness\股票分析投资'
os.chdir(ROOT)
sys.path.insert(0, ROOT)
sys.path.insert(0, os.path.join(ROOT, '.pylibs'))
sys.path.insert(0, r'C:\Users\Phoenix\.pylibs')
import pandas as pd

DB = r'stock_strategy\data\stock.db'
MIN = r'E:\A股数据\1min_全市场'

print('=' * 78)
print('核实 derived_daily 来源 + 12-08 数据来历')
print('=' * 78)

c = sqlite3.connect(DB, timeout=60)

# ---------- 1. daily_bars 按 source 分组 ----------
print('\n[1] daily_bars 按 source 分组')
rows = c.execute("""SELECT source, adj_type, COUNT(*) n,
    COUNT(DISTINCT ts_code) codes, MIN(trade_date), MAX(trade_date)
    FROM daily_bars GROUP BY source, adj_type""").fetchall()
for r in rows:
    print('  source=%-26s adj=%-8s %6d 行 %4d 股  %s ~ %s'
          % (r[0], r[1], r[2], r[3], r[4], r[5]))

# ---------- 2. 12-08 数据明细 ----------
print('\n[2] trade_date=2026-12-08 的 daily_bars 明细')
rows = c.execute("""SELECT source, COUNT(*) n, COUNT(DISTINCT ts_code) codes
    FROM daily_bars WHERE trade_date='2026-12-08' GROUP BY source""").fetchall()
for r in rows:
    print('  source=%-26s %d 行 %d 股' % (r[0], r[1], r[2]))

# ---------- 3. 检查 derived 数据最大日期 ----------
print('\n[3] derived_1min 的日期分布（末尾10个）')
rows = c.execute("""SELECT trade_date, COUNT(*) n FROM daily_bars
    WHERE source='derived_1min' GROUP BY trade_date
    ORDER BY trade_date DESC LIMIT 12""").fetchall()
for r in rows:
    print('    %s  %d 股' % (r[0], r[1]))

# ---------- 4. 检查 1min 源真实最后日期 ----------
print('\n[4] 1min_全市场 源真实日期范围')
files = [f for f in os.listdir(MIN) if f.endswith('.parquet')]
print('  文件数: %d' % len(files))
# 抽查 5 只
import random
random.seed(42)
sample = random.sample(files, min(5, len(files)))
for f in sample:
    df = pd.read_parquet(os.path.join(MIN, f), columns=['trade_time'])
    ds = pd.to_datetime(df['trade_time'].astype(str)).dt.strftime('%Y-%m-%d')
    print('    %-14s %s ~ %s  %d 行'
          % (f.replace('.parquet', ''), ds.min(), ds.max(), len(df)))

# ---------- 5. 对比 derived 与 1min 的日期集合 ----------
print('\n[5] derived_1min 日期 vs 1min源日期 一致性')
code = '000333.SZ'
d_der = sorted(x[0] for x in c.execute(
    "SELECT DISTINCT trade_date FROM daily_bars WHERE ts_code=? AND source='derived_1min'",
    (code,)))
p = os.path.join(MIN, code + '.parquet')
if os.path.exists(p):
    df = pd.read_parquet(p, columns=['trade_time'])
    ds = pd.to_datetime(df['trade_time'].astype(str)).dt.strftime('%Y-%m-%d')
    d_src = sorted(set(ds))
    print('  %s: derived %d 日, 源 %d 日'
          % (code, len(d_der), len(d_src)))
    print('  derived 范围: %s ~ %s' % (d_der[0], d_der[-1]))
    print('  source  范围: %s ~ %s' % (d_src[0], d_src[-1]))
    extra = set(d_der) - set(d_src)
    miss = set(d_src) - set(d_der)
    print('  derived多出: %s' % (sorted(extra)[:10] if extra else '无'))
    print('  derived缺少: %s' % (sorted(miss)[:10] if miss else '无'))

# ---------- 6. 检查是否有重复/多来源覆盖同一天 ----------
print('\n[6] 同一 (ts_code, trade_date) 是否有多来源')
rows = c.execute("""SELECT ts_code, trade_date, COUNT(*) n,
    GROUP_CONCAT(source) srcs
    FROM daily_bars GROUP BY ts_code, trade_date
    HAVING n > 1 LIMIT 10""").fetchall()
if rows:
    print('  ⚠️ 发现重复:')
    for r in rows:
        print('    %s %s n=%d srcs=%s' % (r[0], r[1], r[2], r[3]))
else:
    print('  ✅ 无重复 (ts_code, trade_date)')

# ---------- 7. 检查 2026-12-05~12-08 数据来源 ----------
print('\n[7] 2026-12-05 ~ 2026-12-08 各来源')
for d in ['2026-12-05', '2026-12-08']:
    rows = c.execute("""SELECT source, COUNT(*) FROM daily_bars
        WHERE trade_date=? GROUP BY source""", (d,)).fetchall()
    print('  %s: %s' % (d, rows if rows else '无数据'))

# ---------- 8. 检查 1min 源是否含 12-05/12-08 ----------
print('\n[8] 1min 源是否含 12-05 / 12-08')
p = os.path.join(MIN, '000001.SZ.parquet')
if os.path.exists(p):
    df = pd.read_parquet(p, columns=['trade_time'])
    ds = pd.to_datetime(df['trade_time'].astype(str)).dt.strftime('%Y-%m-%d')
    for d in ['2026-12-04', '2026-12-05', '2026-12-08']:
        n = int((ds == d).sum())
        print('    %s: %d 根' % (d, n))

c.close()
