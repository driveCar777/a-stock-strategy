# -*- coding: utf-8 -*-
"""核实 1：重新读取 trading_calendar.csv，核对实际记录数与日期范围"""
import csv
import datetime
from collections import Counter, defaultdict

P = r'D:\DeepseekHarness\股票分析投资\reports\audit\trading_calendar.csv'
rows = list(csv.DictReader(open(P, encoding='utf-8-sig')))

dates = [r['trade_date'] for r in rows]
uniq = sorted(set(dates))

print('=' * 70)
print('trading_calendar.csv 核实')
print('=' * 70)
print('记录数      : %d' % len(rows))
print('去重后      : %d' % len(uniq))
print('重复记录    : %d' % (len(dates) - len(uniq)))
print('最小日期    : %s' % uniq[0])
print('最大日期    : %s' % uniq[-1])
print('日期跨度    : %d 天（自然日）' % (
    (datetime.datetime.strptime(uniq[-1], '%Y%m%d') -
     datetime.datetime.strptime(uniq[0], '%Y%m%d')).days))

# 按年
by_year = defaultdict(list)
for d in uniq:
    by_year[d[:4]].append(d)
print('\n按年份:')
for y in sorted(by_year):
    print('  %s: %3d 天  (%s ~ %s)' % (y, len(by_year[y]), by_year[y][0], by_year[y][-1]))

# 2026 年明细
print('\n2026 年全部日期:')
d26 = by_year.get('2026', [])
print('  共 %d 天' % len(d26))
for i in range(0, len(d26), 10):
    print('   ', ' '.join(d26[i:i + 10]))

# 按月
print('\n2026 年按月:')
by_month = Counter(d[:6] for d in d26)
for m in sorted(by_month):
    print('   %s: %d 天' % (m, by_month[m]))

# 来源分布
print('\n2026 年各日期来源:')
src_2026 = Counter()
for r in rows:
    if r['trade_date'].startswith('2026'):
        src_2026[r['sources']] += 1
for k, v in src_2026.most_common():
    print('   %-30s %d 天' % (k, v))

# 检查是否有晚于 2026-12-04 的日期
late = [d for d in uniq if d > '20261204']
print('\n晚于 2026-12-04 的日期: %d 个' % len(late))
if late:
    print('  ', late[:20])
