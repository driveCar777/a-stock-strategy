# -*- coding: utf-8 -*-
"""验证 A 与 D 是否存在时间边界错位"""
import os
import io
import sys
import zipfile
import tempfile

sys.path.insert(0, r'C:/Users/<USER>\.pylibs')
sys.path.insert(0, r'D:\DeepseekHarness\股票分析投资\.pylibs')
import pandas as pd

BASE = (r'D:\BaiduNetdiskDownload\【8】A股分钟+日频量价数据历史数据2000-26.4月'
        r'【日更至今的店铺内也有】')

A = []
with zipfile.ZipFile(os.path.join(BASE, 'A股_分时数据_沪深', '1分钟_按年汇总', '2025_1min.zip')) as z:
    with z.open('sz000001_2025.csv') as f:
        t = io.TextIOWrapper(f, encoding='utf-8-sig', errors='ignore')
        for i, line in enumerate(t):
            if i == 0:
                continue
            p = line.rstrip().split(',')
            if len(p) < 9:
                continue
            n = p[0].replace('/', '').replace('-', '').replace(':', '').replace(' ', '')
            if n.startswith('20250102'):
                A.append(dict(t=p[0][11:16], o=float(p[3]), c=float(p[4]),
                              h=float(p[5]), l=float(p[6])))

with zipfile.ZipFile(os.path.join(BASE, 'A股分钟数据', '1m_price_zip', '2025.zip')) as z:
    d = z.read([n for n in z.namelist() if n.startswith('20250102')][0])
tf = os.path.join(tempfile.gettempdir(), 'd.parquet')
open(tf, 'wb').write(d)
D = pd.read_parquet(tf)
os.remove(tf)
D = D[D['code'] == '000001.SZ'].reset_index(drop=True)
Dl = [dict(t=str(r['trade_time'])[11:16], o=r['open'], c=r['close'],
           h=r['high'], l=r['low']) for _, r in D.iterrows()]

n = min(len(A), len(Dl))
print('A=%d 根, D=%d 根' % (len(A), len(Dl)))
print()
print('假设1: A[i].open == D[i-1].close')
same = sum(1 for i in range(1, n) if abs(A[i]['o'] - Dl[i - 1]['c']) < 1e-9)
print('  成立 %d / %d (%.1f%%)' % (same, n - 1, 100 * same / (n - 1)))
print()
print('假设2: D[i].open == A[i-1].close')
same2 = sum(1 for i in range(1, n) if abs(Dl[i]['o'] - A[i - 1]['c']) < 1e-9)
print('  成立 %d / %d (%.1f%%)' % (same2, n - 1, 100 * same2 / (n - 1)))
print()
print('前 6 根对照:')
print('  %-6s %-24s %-24s' % ('时间', 'A (o/c)', 'D (o/c)'))
for i in range(6):
    print('  %-6s o=%.2f c=%.2f          o=%.2f c=%.2f'
          % (A[i]['t'], A[i]['o'], A[i]['c'], Dl[i]['o'], Dl[i]['c']))
print()
print('验证: A[i].open 是否等于 A[i-1].close (A 内部连续性)')
cont = sum(1 for i in range(1, n) if abs(A[i]['o'] - A[i - 1]['c']) < 1e-9)
print('  A 内部连续: %d / %d (%.1f%%)' % (cont, n - 1, 100 * cont / (n - 1)))
contD = sum(1 for i in range(1, n) if abs(Dl[i]['o'] - Dl[i - 1]['c']) < 1e-9)
print('  D 内部连续: %d / %d (%.1f%%)' % (contD, n - 1, 100 * contD / (n - 1)))
