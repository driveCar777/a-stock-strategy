# -*- coding: utf-8 -*-
"""生成 A_vs_B_sample_diff.csv（A 按年汇总 vs B 按月归档 逐日对比）"""
import os
import io
import sys
import csv
import zipfile

BASE = (r'D:\BaiduNetdiskDownload\【8】A股分钟+日频量价数据历史数据2000-26.4月'
        r'【日更至今的店铺内也有】')
Z_A = os.path.join(BASE, 'A股_分时数据_沪深', '1分钟_按年汇总')
Z_B = os.path.join(BASE, 'A股_分时数据_沪深', '1分钟_按月归档')
OUT = r'D:\DeepseekHarness\股票分析投资\reports\audit\A_vs_B_sample_diff.csv'


def read(zpath, entry, day_tag):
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
                if n.startswith(day_tag):
                    out.append(p)
    return out


rows = []
for day in ['2025-01-02', '2023-06-15', '2018-03-05', '2015-06-15', '2010-06-15']:
    tag = day.replace('-', '')
    yr = day[:4]
    mon = day[:7]
    try:
        A = read(os.path.join(Z_A, '%s_1min.zip' % yr), 'sz000001_%s.csv' % yr, tag)
    except Exception as e:
        A = []
    bz = os.path.join(Z_B, mon, '%s_1min.zip' % tag)
    B = []
    if os.path.exists(bz):
        B = read(bz, 'sz000001.csv', tag)

    n = min(len(A), len(B))
    d_ohlc = d_vol = d_amt = 0
    for i in range(n):
        a, b = A[i], B[i]
        if any(a[k] != b[k] for k in (3, 4, 5, 6)):
            d_ohlc += 1
        if a[7] != b[7]:
            d_vol += 1
        if a[8] != b[8]:
            d_amt += 1
    rows.append(dict(date=day, stock='sz000001', A_rows=len(A), B_rows=len(B),
                     aligned=n, ohlc_diff=d_ohlc, vol_diff=d_vol, amount_diff=d_amt,
                     identical=(n > 0 and d_ohlc == 0 and d_vol == 0 and d_amt == 0)))
    print('%-12s A=%3d B=%3d 对齐%3d  OHLC差%d  量差%d  额差%d  => %s'
          % (day, len(A), len(B), n, d_ohlc, d_vol, d_amt,
             '完全一致' if rows[-1]['identical'] else '有差异'))

with open(OUT, 'w', newline='', encoding='utf-8-sig') as f:
    w = csv.DictWriter(f, fieldnames=list(rows[0].keys()))
    w.writeheader()
    w.writerows(rows)
print('\n已生成 %s' % OUT)
