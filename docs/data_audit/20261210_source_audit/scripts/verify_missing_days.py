# -*- coding: utf-8 -*-
"""核实 4：4 个缺失交易日到底谁有谁没有"""
import os
import io
import sys
import zipfile

sys.path.insert(0, r'C:/Users/<USER>\.pylibs')
sys.path.insert(0, r'D:\DeepseekHarness\股票分析投资\.pylibs')
import pandas as pd

BASE = (r'D:\BaiduNetdiskDownload\【8】A股分钟+日频量价数据历史数据2000-26.4月'
        r'【日更至今的店铺内也有】')
Z_A = os.path.join(BASE, 'A股_分时数据_沪深', '1分钟_按年汇总')
Z_B = os.path.join(BASE, 'A股_分时数据_沪深', '1分钟_按月归档')
Z_D = os.path.join(BASE, 'A股分钟数据', '1m_price_zip')

MISSING = ['20030730', '20030731', '20041223', '20061106']

print('=' * 88)
print('4) 四个缺失交易日的三方核查')
print('=' * 88)

# 1) 日线是否有
for y in ['2003', '2004', '2006']:
    p = os.path.join(r'D:\A股历史日线', '%s.parquet' % y)
    if not os.path.exists(p):
        continue
    df = pd.read_parquet(p, columns=['date', 'code'])
    s = df['date'].astype(str).str.replace('-', '', regex=False)
    days = set(s.unique())
    print('\n日线 %s 年: 共 %d 个交易日' % (y, len(days)))
    for d in MISSING:
        if d.startswith(y):
            print('  %s 存在于日线: %s' % (d, d in days))
            if d in days:
                cnt = int((s == d).sum())
                print('    该日股票数: %d' % cnt)

# 2) A 年包：多抽样看是否有该日期
print('\n' + '-' * 88)
for d in MISSING:
    yr = d[:4]
    zp = os.path.join(Z_A, '%s_1min.zip' % yr)
    if not os.path.exists(zp):
        print('%s A 年包不存在' % d)
        continue
    with zipfile.ZipFile(zp) as z:
        names = [n for n in z.namelist() if n.endswith('.csv')]
        # 抽 60 个不同前缀的股票
        sample = names[::max(1, len(names) // 60)][:60]
        hit = 0
        prefix = '%s/%s/%s' % (d[:4], d[4:6], d[6:8])
        for nm in sample:
            try:
                with z.open(nm) as f:
                    txt = io.TextIOWrapper(f, encoding='utf-8-sig', errors='ignore')
                    for i, line in enumerate(txt):
                        if i == 0:
                            continue
                        if line.startswith(prefix):
                            hit += 1
                            break
            except Exception:
                continue
    print('%s  A年包股票 %d，抽样 %d，命中该日 %d' % (d, len(names), len(sample), hit))

# 3) B 的月目录是否存在该日包
print('\n' + '-' * 88)
for d in MISSING:
    md = os.path.join(Z_B, '%s-%s' % (d[:4], d[4:6]))
    zp = os.path.join(md, '%s_1min.zip' % d)
    print('%s  B 月目录存在=%s  日包存在=%s'
          % (d, os.path.isdir(md), os.path.exists(zp)))

# 4) D 是否有该日
print('\n' + '-' * 88)
for d in MISSING:
    zp = os.path.join(Z_D, '%s.zip' % d[:4])
    if not os.path.exists(zp):
        print('%s  D 年包不存在（D 只覆盖 2010+）' % d)
        continue
    with zipfile.ZipFile(zp) as z:
        has = any(n.startswith(d) for n in z.namelist())
    print('%s  D 年包内有该日: %s' % (d, has))
