# -*- coding: utf-8 -*-
"""专项核实：2018 sz300390 负价格"""
import os
import io
import sys
import zipfile

BASE = (r'D:\BaiduNetdiskDownload\【8】A股分钟+日频量价数据历史数据2000-26.4月'
        r'【日更至今的店铺内也有】')
Z_C = os.path.join(BASE, 'A股_分时数据_沪深', '1分钟_前复权_按年汇总')
Z_A = os.path.join(BASE, 'A股_分时数据_沪深', '1分钟_按年汇总')

ENTRY = 'sz300390_2018.csv'
for label, zroot in [('C 前复权', Z_C), ('A 不复权', Z_A)]:
    zp = os.path.join(zroot, '2018_1min.zip')
    print('=' * 70)
    print('%s  2018  %s' % (label, ENTRY))
    print('=' * 70)
    with zipfile.ZipFile(zp) as z:
        names = z.namelist()
        if ENTRY not in names:
            print('  文件不存在')
            continue
        with z.open(ENTRY) as f:
            txt = io.TextIOWrapper(f, encoding='utf-8-sig', errors='ignore')
            hdr = next(txt).rstrip().split(',')
            print('  表头: %s' % ','.join(hdr))
            i_o = hdr.index('开盘价'); i_c = hdr.index('收盘价')
            i_h = hdr.index('最高价'); i_l = hdr.index('最低价')
            n_rows = n_neg = 0
            neg_dates = {}
            first_neg = None
            products = set()
            for line in txt:
                p = line.rstrip('\n').split(',')
                if len(p) < 9:
                    continue
                n_rows += 1
                try:
                    vals = [float(p[i_o]), float(p[i_c]), float(p[i_h]), float(p[i_l])]
                except ValueError:
                    continue
                if any(v < 0 for v in vals):
                    n_neg += 1
                    d = p[0][:10]
                    neg_dates[d] = neg_dates.get(d, 0) + 1
                    if first_neg is None:
                        first_neg = (p[0], vals)
            print('  总行数: %d' % n_rows)
            print('  负价格行: %d (%.2f%%)' % (n_neg, 100 * n_neg / n_rows if n_rows else 0))
            print('  涉及交易日: %d 天' % len(neg_dates))
            if neg_dates:
                ds = sorted(neg_dates)
                print('  日期范围: %s ~ %s' % (ds[0], ds[-1]))
                print('  每日负价行数样例: %s' % {d: neg_dates[d] for d in ds[:5]})
            if first_neg:
                print('  首个负价记录: %s  OHLC=%s' % (first_neg[0], first_neg[1]))
    print()
