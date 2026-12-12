# -*- coding: utf-8 -*-
r"""查清 auction_data 21,451 只证券代码的组成

疑点：A股约5,400只，auction_data 却有21,451只 -> 含指数/ETF/可转债/基金等
"""
import os
import sys
import json
import sqlite3
import re
from collections import Counter

ROOT = r'D:\DeepseekHarness\股票分析投资'
os.chdir(ROOT)
sys.path.insert(0, ROOT)
sys.path.insert(0, os.path.join(ROOT, '.pylibs'))
sys.path.insert(0, r'C:\Users\Phoenix\.pylibs')

DB = r'stock_strategy\data\stock.db'
OUT = r'runtime'
os.makedirs(OUT, exist_ok=True)

print('=' * 78)
print('查清 auction_data 证券代码组成')
print('=' * 78)

c = sqlite3.connect(DB, timeout=60)
codes = [r[0] for r in c.execute(
    'SELECT DISTINCT ts_code FROM auction_data')]
print('\n[1] 总数: %d' % len(codes))


def classify(code):
    """按A股代码规则分类"""
    code = str(code).strip()
    m = re.match(r'^(\d{6})\.(SH|SZ|BJ)$', code)
    if not m:
        return 'INVALID_FORMAT'
    d, ex = m.group(1), m.group(2)
    # 北交所
    if ex == 'BJ':
        return 'BJ_A'
    # 上交所
    if ex == 'SH':
        if d.startswith('60'):
            return 'SH_A_主板'
        if d.startswith('68'):
            return 'SH_A_科创板'
        if d.startswith(('00', '88', '99')):
            return 'SH_INDEX'
        if d.startswith('51'):
            return 'SH_ETF_51'
        if d.startswith(('50', '52')):
            return 'SH_ETF_50x'
        if d.startswith('58'):
            return 'SH_ETF_科创'
        if d.startswith(('11', '12', '13')):
            return 'SH_BOND_可转债'
        if d.startswith(('20', '18')):
            return 'SH_其他'
        if d.startswith('5'):
            return 'SH_基金'
        return 'SH_其他_%s' % d[:2]
    # 深交所
    if ex == 'SZ':
        if d.startswith(('000', '001', '002', '003')):
            return 'SZ_A_主板中小'
        if d.startswith(('300', '301')):
            return 'SZ_A_创业板'
        if d.startswith('399'):
            return 'SZ_INDEX'
        if d.startswith(('159', '16')):
            return 'SZ_ETF_LOF'
        if d.startswith(('12', '15')):
            return 'SZ_BOND_可转债'
        if d.startswith('0'):
            return 'SZ_A_其他0'
        if d.startswith('3'):
            return 'SZ_其他3'
        return 'SZ_其他_%s' % d[:2]
    return 'UNKNOWN'


cnt = Counter(classify(x) for x in codes)
print('\n[2] 按代码规则分类:')
for k, v in sorted(cnt.items(), key=lambda x: -x[1]):
    print('    %-22s %6d' % (k, v))

# ---------- 3. 严格 A 股定义 ----------
A_PREFIX = {
    'SH': ('600', '601', '603', '605', '688', '689'),
    'SZ': ('000', '001', '002', '003', '300', '301'),
    'BJ': ('430', '830', '831', '832', '833', '834', '835', '836',
           '837', '838', '839', '870', '871', '872', '873', '874',
           '875', '876', '877', '878', '879', '920'),
}


def is_a_share(code):
    m = re.match(r'^(\d{6})\.(SH|SZ|BJ)$', str(code))
    if not m:
        return False
    d, ex = m.group(1), m.group(2)
    return any(d.startswith(p) for p in A_PREFIX[ex])


a_codes = set(x for x in codes if is_a_share(x))
non_a = set(codes) - a_codes
print('\n[3] 严格 A 股过滤:')
print('    A股: %d' % len(a_codes))
print('    非A股: %d' % len(non_a))

print('\n[4] 非A股样本（前30）:')
for x in sorted(non_a)[:30]:
    print('    %-14s %s' % (x, classify(x)))

# ---------- 5. 与原有 6,127 只清单对比 ----------
print('\n[5] 与 1min_全市场 清单对比')
MIN = r'E:\A股数据\1min_全市场'
univ_1min = set()
if os.path.isdir(MIN):
    univ_1min = set(f.replace('.parquet', '') for f in os.listdir(MIN)
                    if f.endswith('.parquet'))
print('    1min_全市场: %d 只' % len(univ_1min))

# 原 6127 宇宙 = 1min ∪ 竞价（修复前）
print('\n[6] 关键对比:')
print('    auction_data 全部代码      : %d' % len(codes))
print('    其中严格A股               : %d' % len(a_codes))
print('    1min_全市场清单           : %d' % len(univ_1min))
inter = a_codes & univ_1min
print('    A股 ∩ 1min清单            : %d' % len(inter))
print('    A股 - 1min清单(竞价多出)   : %d' % len(a_codes - univ_1min))
print('    1min清单 - A股(1min多出)   : %d' % len(univ_1min - a_codes))
print('\n    修复后应使用的 A 股宇宙: %d' % len(a_codes | univ_1min))

# ---------- 7. daily/minute 覆盖的代码是否都是A股 ----------
print('\n[7] 其他表是否含非A股')
for t in ('daily_bars', 'minute_bars'):
    cs = set(r[0] for r in c.execute(
        'SELECT DISTINCT ts_code FROM %s' % t))
    bad = [x for x in cs if not is_a_share(x)]
    print('    %-14s %5d 只, 非A股 %d 只 %s'
          % (t, len(cs), len(bad), sorted(bad)[:5]))

# ---------- 8. 每天证券数变化 ----------
print('\n[8] 每日证券数（前5/后5）')
rows = c.execute("""SELECT trade_date, COUNT(*) FROM auction_data
    GROUP BY trade_date ORDER BY trade_date""").fetchall()
print('    日期数: %d' % len(rows))
for r in rows[:5]:
    print('      %s %d' % r)
print('      ...')
for r in rows[-5:]:
    print('      %s %d' % r)

c.close()

res = dict(
    total=len(codes),
    by_rule=dict(cnt),
    a_share=len(a_codes),
    non_a_share=len(non_a),
    univ_1min=len(univ_1min),
    inter=len(inter),
    a_not_in_1min=len(a_codes - univ_1min),
    univ_not_a=len(univ_1min - a_codes),
    unified_universe=len(a_codes | univ_1min),
)
json.dump(res, open(os.path.join(OUT, 'code_composition.json'), 'w',
                    encoding='utf-8'), ensure_ascii=False, indent=1)
print('\n已写 runtime/code_composition.json')
