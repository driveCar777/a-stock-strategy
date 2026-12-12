# -*- coding: utf-8 -*-
r"""量化 API 截断影响 + 计算正确的 A 股覆盖率分母"""
import os
import sys
import json
import sqlite3
import re
from collections import Counter

ROOT = r'D:\DeepseekHarness\股票分析投资'
os.chdir(ROOT)
DB = r'stock_strategy\data\stock.db'
OUT = r'runtime'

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
print('API 截断量化 + 正确分母计算')
print('=' * 78)

# ---------- 1. 每日代码数分布 ----------
print('\n[1] 每日代码数分布（detail/stk_auction）')
rows = c.execute("""SELECT trade_date, COUNT(DISTINCT ts_code) n
    FROM auction_data WHERE auction_type='detail' AND source='stk_auction'
    GROUP BY trade_date ORDER BY n DESC""").fetchall()
ns = [r['n'] for r in rows]
print('  天数: %d' % len(ns))
print('  最小 %d / 中位 %d / 最大 %d' % (min(ns), sorted(ns)[len(ns)//2], max(ns)))
# 截断判定：恰好 8000
trunc = [r for r in rows if r['n'] >= 8000]
print('  ⚠️ 恰好8000(疑截断)的天数: %d' % len(trunc))
if trunc:
    print('    日期: %s' % [r['trade_date'] for r in trunc][:15])

# ---------- 2. 每日 A 股数 ----------
print('\n[2] 每日 A 股代码数')
a_counts = []
for r in rows:
    cs = [x[0] for x in c.execute(
        """SELECT DISTINCT ts_code FROM auction_data
           WHERE auction_data.trade_date=? AND auction_type='detail'
             AND source='stk_auction'""", (r['trade_date'],))]
    a = sum(1 for x in cs if is_a(x))
    a_counts.append(dict(day=r['trade_date'], total=len(cs), a=a,
                         truncated=(r['n'] >= 8000)))
print('  A股数 最小 %d / 中位 %d / 最大 %d'
      % (min(x['a'] for x in a_counts),
         sorted(x['a'] for x in a_counts)[len(a_counts)//2],
         max(x['a'] for x in a_counts)))

# ---------- 3. 正确的分母定义 ----------
print('\n[3] 正确的覆盖率分母（三种口径）')
# 口径A: 全市场 A 股历史并集
all_a = set(x[0] for x in c.execute(
    'SELECT DISTINCT ts_code FROM auction_data') if is_a(x))
# 口径B: 最新交易日的 A 股数
last_day = c.execute("""SELECT MAX(trade_date) FROM auction_data
    WHERE auction_type='detail'""").fetchone()[0]
last_codes = set(x[0] for x in c.execute(
    """SELECT DISTINCT ts_code FROM auction_data
       WHERE trade_date=? AND auction_type='detail'""", (last_day,)))
last_a = set(x for x in last_codes if is_a(x))
# 口径C: 推荐股票集合
rec_a = set(x[0] for x in c.execute(
    'SELECT DISTINCT stock_code FROM recommendation_items')
    if is_a(x[0]))
# 口径D: 推荐股票-日期组合
rec_pairs = set((r[0], r[1]) for r in c.execute(
    """SELECT DISTINCT i.stock_code, r.recommendation_date
       FROM recommendation_items i
       JOIN recommendations r ON r.recommendation_id=i.recommendation_id"""))

print('  口径A 全市场A股历史并集: %d' % len(all_a))
print('  口径B 最新日(%s)A股: %d' % (last_day, len(last_a)))
print('  口径C 推荐股票集合(A股): %d' % len(rec_a))
print('  口径D 推荐股票-日期组合: %d' % len(rec_pairs))

# ---------- 4. 修正后的覆盖率 ----------
print('\n[4] 修正后的覆盖率（按口径B 最新日A股为分母）')
U = len(last_a)
for t in ('daily_bars', 'minute_bars'):
    cs = set(x[0] for x in c.execute(
        'SELECT DISTINCT ts_code FROM %s' % t))
    a = set(x for x in cs if is_a(x))
    print('  %-14s %5d / %d = %.2f%%'
          % (t, len(a), U, 100.0 * len(a) / U))
# 竞价：最新日覆盖
au_last = set(x[0] for x in c.execute(
    """SELECT DISTINCT ts_code FROM auction_data
       WHERE trade_date=? AND auction_type='detail'""", (last_day,)))
print('  %-14s %5d / %d = %.2f%%'
      % ('auction_data', len(au_last & last_a), U,
         100.0 * len(au_last & last_a) / U))

# ---------- 5. 推荐股票覆盖率（口径C）----------
print('\n[5] 推荐股票覆盖率（口径C, 分母=%d）' % len(rec_a))
for t in ('daily_bars', 'minute_bars', 'auction_data'):
    cs = set(x[0] for x in c.execute(
        'SELECT DISTINCT ts_code FROM %s' % t))
    cov = rec_a & cs
    print('  %-14s %3d / %d = %.1f%%  缺%d'
          % (t, len(cov), len(rec_a), 100.0 * len(cov) / len(rec_a),
             len(rec_a - cs)))

# ---------- 6. 推荐股票-日期组合覆盖率（口径D）----------
print('\n[6] 推荐股票-日期组合覆盖率（口径D, 分母=%d）' % len(rec_pairs))
min_have = set((x[0], x[1]) for x in c.execute(
    'SELECT DISTINCT ts_code, trade_date FROM minute_bars'))
au_have = set((x[0], x[1]) for x in c.execute(
    'SELECT DISTINCT ts_code, trade_date FROM auction_data'))
d_have = set((x[0], x[1]) for x in c.execute(
    'SELECT DISTINCT ts_code, trade_date FROM daily_bars'))
for nm, have in [('daily', d_have), ('minute', min_have),
                 ('auction', au_have)]:
    cov = rec_pairs & have
    print('  %-10s %3d / %d = %.1f%%'
          % (nm, len(cov), len(rec_pairs),
             100.0 * len(cov) / len(rec_pairs)))

# ---------- 7. 2026-12-11 与交易日历 ----------
print('\n[7] 2026-12-11 缺口核查')
cal = sorted(set(x[0] for x in c.execute(
    'SELECT DISTINCT trade_date FROM daily_bars')))
print('  日线日历最后: %s' % cal[-1])
print('  2026-12-11 是否在日历: %s' % ('2026-12-11' in cal))
# 从 coverage_calendar 读
CAL = r'E:\A股量化数据仓库\00_metadata\coverage_calendar.csv'
if os.path.exists(CAL):
    import csv
    days = []
    with open(CAL, encoding='utf-8-sig') as f:
        for r in csv.DictReader(f):
            d = (r.get('trade_date') or r.get('date') or '')[:10]
            if d:
                days.append(d)
    print('  coverage_calendar 最后: %s' % (max(days) if days else '-'))
    print('  2026-12-11 是否交易日: %s'
          % ('2026-12-11' in days))
    print('  2026-12-10/11/12 在日历: %s'
          % [(x, x in days) for x in ('2026-12-10', '2026-12-11',
                                        '2026-12-12')])

c.close()

res = dict(
    last_day=last_day,
    truncated_days=[r['trade_date'] for r in trunc],
    a_counts=a_counts[:5] + a_counts[-5:],
    universe_A=len(all_a),
    universe_last_day_A=len(last_a),
    rec_stocks_A=len(rec_a),
    rec_pairs=len(rec_pairs),
    coverage_by_universe={
        t: round(100.0 * len(set(x[0] for x in c.execute(
            'SELECT DISTINCT ts_code FROM %s' % t) if True) & last_a)
        / len(last_a), 2) for t in ('daily_bars',)}
)
json.dump(res, open(os.path.join(OUT, 'corrected_universe.json'), 'w',
                    encoding='utf-8'), ensure_ascii=False, indent=1,
          default=str)
print('\n已写 runtime/corrected_universe.json')
