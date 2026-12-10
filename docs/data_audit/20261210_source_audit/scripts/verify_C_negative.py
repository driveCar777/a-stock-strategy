# -*- coding: utf-8 -*-
"""核实 2 补充：C（前复权）负价格/零价格出现范围"""
import os
import io
import sys
import zipfile

sys.path.insert(0, r'C:/Users/<USER>\.pylibs')
sys.path.insert(0, r'D:\DeepseekHarness\股票分析投资\.pylibs')

BASE = (r'D:\BaiduNetdiskDownload\【8】A股分钟+日频量价数据历史数据2000-26.4月'
        r'【日更至今的店铺内也有】')
Z_C = os.path.join(BASE, 'A股_分时数据_沪深', '1分钟_前复权_按年汇总')
Z_A = os.path.join(BASE, 'A股_分时数据_沪深', '1分钟_按年汇总')

print('=' * 88)
print('C（前复权）负价格/零价格扫描')
print('=' * 88)


def scan_year(year, zroot, max_stocks=200):
    zp = os.path.join(zroot, '%s_1min.zip' % year)
    if not os.path.exists(zp):
        return None
    with zipfile.ZipFile(zp) as z:
        names = [n for n in z.namelist() if n.endswith('.csv')]
        sample = names[::max(1, len(names) // max_stocks)][:max_stocks]
        neg = zero = total = bad_stocks = 0
        bad_samples = []
        for nm in sample:
            n_neg = n_zero = 0
            try:
                with z.open(nm) as f:
                    txt = io.TextIOWrapper(f, encoding='utf-8-sig', errors='ignore')
                    for i, line in enumerate(txt):
                        if i == 0:
                            continue
                        p = line.rstrip('\n').split(',')
                        if len(p) < 9:
                            continue
                        total += 1
                        try:
                            vals = [float(p[3]), float(p[4]), float(p[5]), float(p[6])]
                        except ValueError:
                            continue
                        if any(v < 0 for v in vals):
                            n_neg += 1
                        if any(v == 0 for v in vals):
                            n_zero += 1
            except Exception:
                continue
            if n_neg or n_zero:
                bad_stocks += 1
                if len(bad_samples) < 3:
                    bad_samples.append((nm, n_neg, n_zero))
            neg += n_neg
            zero += n_zero
    return dict(year=year, files=len(names), sampled=len(sample), rows=total,
                neg_rows=neg, zero_rows=zero, bad_stocks=bad_stocks,
                samples=bad_samples)


for y in ['2000', '2003', '2005', '2008', '2010', '2013', '2015', '2018', '2020', '2023', '2025']:
    r = scan_year(y, Z_C, max_stocks=150)
    if not r:
        print('%s 无 C 年包' % y)
        continue
    print('\nC %s: 文件 %d，抽样 %d，行 %d' % (r['year'], r['files'], r['sampled'], r['rows']))
    print('  负价格行: %d   零价格行: %d   有问题的股票文件: %d' %
          (r['neg_rows'], r['zero_rows'], r['bad_stocks']))
    for nm, nn, nz in r['samples']:
        print('    样例 %s: 负价 %d, 零价 %d' % (nm, nn, nz))

# 对照：A 同一批年份是否有负价格
print('\n' + '=' * 88)
print('对照 A（不复权）')
print('=' * 88)
for y in ['2000', '2005', '2010', '2025']:
    r = scan_year(y, Z_A, max_stocks=100)
    if not r:
        continue
    print('A %s: 行 %d  负价 %d  零价 %d' % (r['year'], r['rows'], r['neg_rows'], r['zero_rows']))
