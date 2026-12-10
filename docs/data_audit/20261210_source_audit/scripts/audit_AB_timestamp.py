# -*- coding: utf-8 -*-
"""A/B 时间戳匹配审计（修正版）

修正点：
  旧方法：按数组下标比较（隐含假设两边行数、顺序完全一致）
  新方法：先读完整时间戳 -> 查重复 -> 按时间戳匹配 -> 统计 A独有/B独有/共同

输出：
  A_vs_B_timestamp_audit.csv   （每个日期一行汇总）
  A_vs_B_timestamp_summary.csv （每日期每时间点的匹配明细）
  A_vs_B_match_detail.csv      （每个时间点的逐条对比）
"""
import os
import io
import sys
import csv
import zipfile
from collections import Counter

BASE = (r'D:\BaiduNetdiskDownload\【8】A股分钟+日频量价数据历史数据2000-26.4月'
        r'【日更至今的店铺内也有】')
Z_A = os.path.join(BASE, 'A股_分时数据_沪深', '1分钟_按年汇总')
Z_B = os.path.join(BASE, 'A股_分时数据_沪深', '1分钟_按月归档')
OUT_DIR = r'D:\DeepseekHarness\股票分析投资\docs\data_audit\20261210_source_audit\reports'

SAMPLES = [('2015', '2015-06-15'), ('2018', '2018-03-05'),
           ('2023', '2023-06-15'), ('2025', '2025-01-02')]
STOCK = 'sz000001'


def read_ts(zpath, entry, day_tag):
    """返回 {时间戳: 行数据}"""
    out = []
    with zipfile.ZipFile(zpath) as z:
        with z.open(entry) as f:
            txt = io.TextIOWrapper(f, encoding='utf-8-sig', errors='ignore')
            for i, line in enumerate(txt):
                if i == 0:
                    continue
                p = line.rstrip('\n').split(',')
                if len(p) < 9:
                    continue
                n = p[0].replace('/', '').replace('-', '').replace(':', '').replace(' ', '')
                if not n.startswith(day_tag):
                    continue
                ts = n[8:12]      # HHMM
                out.append(dict(ts=ts, raw=p[0], o=float(p[3]), c=float(p[4]),
                                h=float(p[5]), l=float(p[6]),
                                vol=float(p[7]), amt=float(p[8])))
    return out


rows_audit = []
rows_summary = []
rows_detail = []

for year, day in SAMPLES:
    tag = day.replace('-', '')
    mon = day[:7]
    entry_a = '%s_%s.csv' % (STOCK, year)
    za = os.path.join(Z_A, '%s_1min.zip' % year)
    zb = os.path.join(Z_B, mon, '%s_1min.zip' % tag)

    A = read_ts(za, entry_a, tag) if os.path.exists(za) else []
    B = read_ts(zb, '%s.csv' % STOCK, tag) if os.path.exists(zb) else []

    # 重复检查
    ca = Counter(x['ts'] for x in A)
    cb = Counter(x['ts'] for x in B)
    dup_a = sum(1 for v in ca.values() if v > 1)
    dup_b = sum(1 for v in cb.values() if v > 1)

    # 时间戳集合
    sa, sb = set(ca), set(cb)
    only_a = sorted(sa - sb)
    only_b = sorted(sb - sa)
    common = sorted(sa & sb)

    # 顺序检查
    order_a = [x['ts'] for x in A] == sorted(x['ts'] for x in A)
    order_b = [x['ts'] for x in B] == sorted(x['ts'] for x in B)

    # 按时间戳匹配比较
    ma = {x['ts']: x for x in A}
    mb = {x['ts']: x for x in B}
    d_ohlc = d_vol = d_amt = 0
    first_diff = None
    for ts in common:
        a, b = ma[ts], mb[ts]
        if a['o'] != b['o'] or a['h'] != b['h'] or a['l'] != b['l'] or a['c'] != b['c']:
            d_ohlc += 1
            if first_diff is None:
                first_diff = '%s A=%.2f/%.2f/%.2f/%.2f B=%.2f/%.2f/%.2f/%.2f' % (
                    ts, a['o'], a['h'], a['l'], a['c'], b['o'], b['h'], b['l'], b['c'])
        if a['vol'] != b['vol']:
            d_vol += 1
        if a['amt'] != b['amt']:
            d_amt += 1
        rows_detail.append(dict(date=day, ts=ts, A_o=a['o'], A_h=a['h'], A_l=a['l'], A_c=a['c'],
                                A_vol=a['vol'], A_amt=a['amt'],
                                B_o=b['o'], B_h=b['h'], B_l=b['l'], B_c=b['c'],
                                B_vol=b['vol'], B_amt=b['amt'],
                                ohlc_same=(a['o'] == b['o'] and a['h'] == b['h']
                                           and a['l'] == b['l'] and a['c'] == b['c'])))

    rows_audit.append(dict(
        date=day, stock=STOCK,
        A_rows=len(A), B_rows=len(B),
        A_unique_ts=len(sa), B_unique_ts=len(sb),
        A_dup_ts=dup_a, B_dup_ts=dup_b,
        A_sorted=order_a, B_sorted=order_b,
        only_in_A=len(only_a), only_in_B=len(only_b), common=len(common),
        common_ohlc_diff=d_ohlc, common_vol_diff=d_vol, common_amt_diff=d_amt,
        first_diff=first_diff or '',
    ))
    for ts in only_a:
        rows_summary.append(dict(date=day, ts=ts, side='only_A', ohlc_same='', note=''))
    for ts in only_b:
        rows_summary.append(dict(date=day, ts=ts, side='only_B', ohlc_same='', note=''))
    for ts in common:
        a, b = ma[ts], mb[ts]
        rows_summary.append(dict(date=day, ts=ts, side='common',
                                 ohlc_same=(a['o'] == b['o'] and a['h'] == b['h']
                                            and a['l'] == b['l'] and a['c'] == b['c']),
                                 note=''))

    print('%s A=%3d行 B=%3d行 | A独有%2d B独有%2d 共同%3d | 重复A%d/B%d | 共同中OHLC差%d 量差%d 额差%d | 排序A=%s B=%s'
          % (day, len(A), len(B), len(only_a), len(only_b), len(common),
             dup_a, dup_b, d_ohlc, d_vol, d_amt, order_a, order_b))


p1 = os.path.join(OUT_DIR, 'A_vs_B_timestamp_audit.csv')
with open(p1, 'w', newline='', encoding='utf-8-sig') as f:
    w = csv.DictWriter(f, fieldnames=list(rows_audit[0].keys()))
    w.writeheader()
    w.writerows(rows_audit)
print('\n已生成 A_vs_B_timestamp_audit.csv（%d 行）' % len(rows_audit))

p2 = os.path.join(OUT_DIR, 'A_vs_B_timestamp_summary.csv')
with open(p2, 'w', newline='', encoding='utf-8-sig') as f:
    w = csv.DictWriter(f, fieldnames=['date', 'ts', 'side', 'ohlc_same', 'note'])
    w.writeheader()
    w.writerows(rows_summary)
print('已生成 A_vs_B_timestamp_summary.csv（%d 行）' % len(rows_summary))

p3 = os.path.join(OUT_DIR, 'A_vs_B_match_detail.csv')
with open(p3, 'w', newline='', encoding='utf-8-sig') as f:
    w = csv.DictWriter(f, fieldnames=list(rows_detail[0].keys()))
    w.writeheader()
    w.writerows(rows_detail)
print('已生成 A_vs_B_match_detail.csv（%d 行）' % len(rows_detail))
