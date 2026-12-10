# -*- coding: utf-8 -*-
"""核实 7：5min 数据的单位与时间切分"""
import os
import io
import sys
import zipfile

sys.path.insert(0, r'C:/Users/<USER>\.pylibs')
sys.path.insert(0, r'D:\DeepseekHarness\股票分析投资\.pylibs')

BASE = (r'D:\BaiduNetdiskDownload\【8】A股分钟+日频量价数据历史数据2000-26.4月'
        r'【日更至今的店铺内也有】')
Z5A = os.path.join(BASE, 'A股_分时数据_沪深', '5分钟_按年汇总')
Z5D = os.path.join(BASE, 'A股分钟数据', '5m_price_zip')

print('=' * 88)
print('5min 数据单位与时间切分核验')
print('=' * 88)

# A 的 5min（2025_5min.zip）
print('\n【A 5min 2025_5min.zip】')
with zipfile.ZipFile(os.path.join(Z5A, '2025_5min.zip')) as z:
    names = [n for n in z.namelist() if n.endswith('.csv')]
    print('  条目 %d，样例 %s' % (len(names), names[:3]))
    # 读 sz000001
    with z.open('sz000001.csv') as f:
        txt = io.TextIOWrapper(f, encoding='utf-8-sig', errors='ignore')
        lines = [next(txt) for _ in range(400)]
    hdr = lines[0].strip().split(',')
    print('  表头: %s' % hdr)
    day = '2025/01/02'
    dayrows = [l.strip().split(',') for l in lines[1:] if l.startswith(day)]
    print('  2025-01-02 行数: %d' % len(dayrows))
    for r in dayrows[:6]:
        print('    %s  O=%s C=%s H=%s L=%s vol=%s amount=%s' % (r[0], r[3], r[4], r[5], r[6], r[7], r[8]))
    print('  时间点: %s' % [r[0][11:] for r in dayrows[:10]])
    print('  末 3 根: %s' % [r[0][11:] for r in dayrows[-3:]])
    if dayrows:
        r0 = dayrows[0]
        vol = float(r0[7]); amt = float(r0[8]); op = float(r0[3])
        print('  单位推断: amount/vol=%.2f, 价格=%.2f -> %s'
              % (amt / vol if vol else 0, op,
                 '手' if vol and abs((amt / vol) / op - 100) < 10 else '股'))

# D 的 5min
print('\n【D 5min 2025.zip】')
import pandas as pd
import tempfile
with zipfile.ZipFile(os.path.join(Z5D, '2025.zip')) as z:
    names = [n for n in z.namelist()]
    print('  条目 %d，样例 %s' % (len(names), names[:3]))
    d = z.read([n for n in names if n.startswith('20250102')][0])
tf = os.path.join(tempfile.gettempdir(), 'd5.parquet')
open(tf, 'wb').write(d)
df = pd.read_parquet(tf)
os.remove(tf)
print('  列: %s' % list(df.columns))
sub = df[df['code'] == '000001.SZ']
print('  000001.SZ 行数: %d' % len(sub))
print(sub.head(6).to_string())
print('  时间点: %s' % [str(t)[11:16] for t in sub['trade_time'].head(10)])
