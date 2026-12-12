# -*- coding: utf-8 -*-
r"""定位非A股来自哪个 auction_type / 哪一天"""
import os
import sys
import sqlite3
import re
from collections import Counter

ROOT = r'D:\DeepseekHarness\股票分析投资'
os.chdir(ROOT)
DB = r'stock_strategy\data\stock.db'

A_PREFIX = {
    'SH': ('600', '601', '603', '605', '688', '689'),
    'SZ': ('000', '001', '002', '003', '300', '301'),
    'BJ': ('430', '830', '831', '832', '833', '834', '835', '836',
           '837', '838', '839', '870', '871', '872', '873', '874',
           '875', '876', '877', '878', '879', '920'),
}


def is_a(code):
    m = re.match(r'^(\d{6})\.(SH|SZ|BJ)$', str(code))
    if not m:
        return False
    return any(m.group(1).startswith(p) for p in A_PREFIX[m.group(2)])


c = sqlite3.connect(DB, timeout=60)
c.row_factory = sqlite3.Row

print('=' * 78)
print('定位非A股来源')
print('=' * 78)

print('\n[1] 按 auction_type × source 分类')
rows = c.execute("""SELECT auction_type, source, COUNT(*) n,
    COUNT(DISTINCT ts_code) codes, COUNT(DISTINCT trade_date) days
    FROM auction_data GROUP BY auction_type, source
    ORDER BY n DESC""").fetchall()
for r in rows:
    print('  type=%-16s src=%-18s %8d 行 %6d 股 %3d 日'
          % (r['auction_type'], r['source'] or '-', r['n'], r['codes'],
             r['days']))

print('\n[2] 每个 auction_type 的 A股/非A股 构成')
for r in rows:
    tp, src = r['auction_type'], r['source']
    cs = [x[0] for x in c.execute(
        'SELECT DISTINCT ts_code FROM auction_data WHERE auction_type=? AND source IS ?',
        (tp, src))]
    a = sum(1 for x in cs if is_a(x))
    print('  type=%-16s src=%-18s 总%6d  A股%5d  非A股%6d'
          % (tp, src or '-', len(cs), a, len(cs) - a))

print('\n[3] 各交易日 distinct 代码数（找异常日）')
rows = c.execute("""SELECT trade_date, COUNT(DISTINCT ts_code) codes,
    COUNT(*) n FROM auction_data GROUP BY trade_date
    ORDER BY codes DESC LIMIT 5""").fetchall()
print('  代码数最多的5天:')
for r in rows:
    print('    %s  %d 股  %d 行' % (r['trade_date'], r['codes'], r['n']))
rows2 = c.execute("""SELECT trade_date, COUNT(DISTINCT ts_code) codes
    FROM auction_data GROUP BY trade_date ORDER BY codes ASC LIMIT 5""").fetchall()
print('  代码数最少的5天:')
for r in rows2:
    print('    %s  %d 股' % (r['trade_date'], r['codes']))

print('\n[4] 2026-12-08 当天构成')
rows = c.execute("""SELECT auction_type, source, COUNT(*) n,
    COUNT(DISTINCT ts_code) codes FROM auction_data
    WHERE trade_date='2026-12-08' GROUP BY auction_type, source""").fetchall()
for r in rows:
    tp, src = r['auction_type'], r['source']
    cs = [x[0] for x in c.execute(
        """SELECT DISTINCT ts_code FROM auction_data
           WHERE trade_date='2026-12-08' AND auction_type=? AND source IS ?""",
        (tp, src))]
    a = sum(1 for x in cs if is_a(x))
    print('  type=%-16s src=%-18s %6d 行 %6d 股 (A股%d 非A股%d)'
          % (tp, src or '-', r['n'], r['codes'], a, len(cs) - a))

print('\n[5] 我下载的日子（stk_auction 来源）构成')
rows = c.execute("""SELECT trade_date, COUNT(DISTINCT ts_code) codes
    FROM auction_data WHERE source='stk_auction'
    GROUP BY trade_date ORDER BY trade_date LIMIT 8""").fetchall()
for r in rows:
    cs = [x[0] for x in c.execute(
        """SELECT DISTINCT ts_code FROM auction_data
           WHERE trade_date=? AND source='stk_auction'""",
        (r['trade_date'],))]
    a = sum(1 for x in cs if is_a(x))
    print('    %s  %d 股 (A股%d 非A股%d)'
          % (r['trade_date'], len(cs), a, len(cs) - a))

print('\n[6] 结论数据')
# 严格 A 股全集
all_a = set(x for x in [r[0] for r in c.execute(
    'SELECT DISTINCT ts_code FROM auction_data')] if is_a(x))
print('  auction_data 中 A 股: %d' % len(all_a))
# 1min 清单
MIN = r'E:\A股数据\1min_全市场'
u1 = set(f.replace('.parquet', '') for f in os.listdir(MIN)
         if f.endswith('.parquet')) if os.path.isdir(MIN) else set()
print('  1min_全市场: %d' % len(u1))
print('  并集(A股宇宙): %d' % len(all_a | u1))
# 每日 A 股代码数
print('\n  每日 A 股代码数（近5日）:')
for r in c.execute("""SELECT trade_date, COUNT(DISTINCT ts_code) n
    FROM auction_data GROUP BY trade_date
    ORDER BY trade_date DESC LIMIT 5""").fetchall():
    cs = [x[0] for x in c.execute(
        'SELECT DISTINCT ts_code FROM auction_data WHERE trade_date=?',
        (r['trade_date'],))]
    a = sum(1 for x in cs if is_a(x))
    print('    %s  %d 股 (A股%d)' % (r['trade_date'], len(cs), a))

c.close()
