# -*- coding: utf-8 -*-
"""统计各类数据的年度覆盖与股票数（只读，读zip目录不解释）"""
import os
import zipfile
import csv
import re

SRC = r'D:\BaiduNetdiskDownload\【8】A股分钟+日频量价数据历史数据2000-26.4月【日更至今的店铺内也有】'
OUT = r'D:\DeepseekHarness\股票分析投资\数据盘点'

rows = []


def scan_year_zips(dirpath, label, ext='.csv'):
    p = os.path.join(SRC, dirpath)
    if not os.path.isdir(p):
        return
    for f in sorted(os.listdir(p)):
        if not f.endswith('.zip'):
            continue
        zp = os.path.join(p, f)
        try:
            with zipfile.ZipFile(zp) as z:
                ns = z.namelist()
            stocks = [n for n in ns if n.lower().endswith(ext)]
            rows.append(dict(
                category=label, file=f,
                size_gb=round(os.path.getsize(zp) / 1e9, 3),
                entries=len(ns), stock_files=len(stocks),
                sample=stocks[0] if stocks else ''))
        except Exception as e:
            rows.append(dict(category=label, file=f, size_gb=round(os.path.getsize(zp) / 1e9, 3),
                             entries=-1, stock_files=-1, sample=str(e)[:40]))


print('扫描年度 zip 覆盖…')
scan_year_zips(r'A股_分时数据_沪深\1分钟_按年汇总', '沪深1分钟')
scan_year_zips(r'A股_分时数据_沪深\1分钟_前复权_按年汇总', '沪深1分钟前复权')
scan_year_zips(r'A股_分时数据_沪深\5分钟_按年汇总', '沪深5分钟')
scan_year_zips(r'A股_分时数据_沪深\15分钟_按年汇总', '沪深15分钟')
scan_year_zips(r'A股_分时数据_沪深\30分钟_按年汇总', '沪深30分钟')
scan_year_zips(r'A股_分时数据_沪深\60分钟_按年汇总', '沪深60分钟')
scan_year_zips(r'A股_分时数据_复盘大师\1分钟_沪深_按年汇总', '复盘大师1分钟沪深', ext='.txt')
scan_year_zips(r'A股_分时数据_复盘大师\1分钟_指数_按年汇总', '复盘大师1分钟指数', ext='.txt')
scan_year_zips(r'A股_分时数据_复盘大师\1分钟_京市_按年汇总', '复盘大师1分钟京市', ext='.txt')
scan_year_zips(r'A股_分时数据_京市\1分钟_按年汇总', '京市1分钟')
scan_year_zips(r'A股_分时数据_京市\5分钟_按年汇总', '京市5分钟')
scan_year_zips(r'A股_分时数据_京市\15分钟_按年汇总', '京市15分钟')
scan_year_zips(r'A股_分时数据_京市\30分钟_按年汇总', '京市30分钟')
scan_year_zips(r'A股_分时数据_京市\60分钟_按年汇总', '京市60分钟')
scan_year_zips(r'A股_分时数据_指数\1分钟_按年汇总', '指数1分钟')
scan_year_zips(r'A股_分时数据_指数\5分钟_按年汇总', '指数5分钟')
scan_year_zips(r'A股_分时数据_指数\15分钟_按年汇总', '指数15分钟')
scan_year_zips(r'A股_分时数据_指数\30分钟_按年汇总', '指数30分钟')
scan_year_zips(r'A股_分时数据_指数\60分钟_按年汇总', '指数60分钟')

with open(os.path.join(OUT, 'coverage_by_year.csv'), 'w', newline='', encoding='utf-8-sig') as fh:
    w = csv.DictWriter(fh, fieldnames=['category', 'file', 'size_gb', 'entries',
                                       'stock_files', 'sample'])
    w.writeheader()
    w.writerows(rows)

print('\n' + '=' * 84)
print('年度覆盖汇总')
print('=' * 84)
from collections import defaultdict
by_cat = defaultdict(list)
for r in rows:
    by_cat[r['category']].append(r)

for cat, lst in by_cat.items():
    years = [re.search(r'(\d{4})', r['file']) for r in lst]
    yrs = [m.group(1) for m in years if m]
    total_gb = sum(r['size_gb'] for r in lst)
    maxstock = max((r['stock_files'] for r in lst if r['stock_files'] > 0), default=0)
    print('%-24s %2d zip  %7.2f GB  年份 %s~%s  最大股票数 %d'
          % (cat, len(lst), total_gb, min(yrs) if yrs else '?',
             max(yrs) if yrs else '?', maxstock))
    if cat in ('沪深1分钟', '沪深深5分钟'.replace('深深', '深'), '沪深5分钟'):
        for r in lst:
            print('    %-24s %6d 股票  %.2f GB' % (r['file'], r['stock_files'], r['size_gb']))

# 按月归档统计
print('\n' + '=' * 84)
print('按月归档覆盖')
print('=' * 84)
p = os.path.join(SRC, r'A股_分时数据_沪深\1分钟_按月归档')
months = sorted(os.listdir(p))
print('  月份数: %d' % len(months))
print('  范围: %s ~ %s' % (months[0], months[-1]))
# 统计每年月数
from collections import Counter
yc = Counter(m[:4] for m in months)
for y in sorted(yc):
    print('    %s: %d 个月' % (y, yc[y]))
# 2025/2026 详情
for y in ['2025', '2026']:
    ms = [m for m in months if m.startswith(y)]
    if not ms:
        continue
    print('  %s 月份: %s' % (y, ms))
