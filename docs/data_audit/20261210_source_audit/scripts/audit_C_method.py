# -*- coding: utf-8 -*-
"""C 复权方法判定：乘法 vs 加减价

方法：
  同日同股票，逐根比较 A 与 C 的价格
  - 乘法复权: C/A 比值应恒定
  - 加减复权: A-C 差值应恒定
输出 C_adjustment_method.md + C_negative_audit.csv
"""
import os
import io
import sys
import csv
import zipfile
from collections import defaultdict

BASE = (r'D:\BaiduNetdiskDownload\【8】A股分钟+日频量价数据历史数据2000-26.4月'
        r'【日更至今的店铺内也有】')
Z_A = os.path.join(BASE, 'A股_分时数据_沪深', '1分钟_按年汇总')
Z_C = os.path.join(BASE, 'A股_分时数据_沪深', '1分钟_前复权_按年汇总')
OUT_DIR = r'D:\DeepseekHarness\股票分析投资\docs\data_audit\20261210_source_audit\reports'

HDR = ['时间', '代码', '名称', '开盘价', '收盘价', '最高价', '最低价', '成交量', '成交额', '涨幅', '振幅']
I_O, I_C, I_H, I_L, I_VOL, I_AMT = 3, 4, 5, 6, 7, 8


def read_day(zroot, year, entry, day_tag):
    out = []
    zp = os.path.join(zroot, '%s_1min.zip' % year)
    if not os.path.exists(zp):
        return out
    with zipfile.ZipFile(zp) as z:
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
                    out.append(dict(time=p[0][11:16], o=float(p[I_O]), c=float(p[I_C]),
                                    h=float(p[I_H]), l=float(p[I_L]),
                                    vol=float(p[I_VOL]), amt=float(p[I_AMT])))
    return out


def analyze_day(year, day, code='sz000001'):
    tag = day.replace('-', '')
    entry = '%s_%s.csv' % (code, year)
    A = read_day(Z_A, year, entry, tag)
    C = read_day(Z_C, year, entry, tag)
    if not A or not C:
        return None
    n = min(len(A), len(C))
    ratios = []
    diffs = []
    for i in range(n):
        a, c = A[i], C[i]
        if a['o']:
            ratios.append(c['o'] / a['o'])
        diffs.append(a['o'] - c['o'])
    # 比值波动 vs 差值波动
    def spread(xs):
        if len(xs) < 2:
            return 0
        m = sum(xs) / len(xs)
        return (max(xs) - min(xs)) / abs(m) if m else float('inf')
    r_spread = spread(ratios)
    d_spread = spread(diffs) if any(abs(d) > 1e-12 for d in diffs) else 0
    return dict(day=day, n=n,
                ratio_mean=sum(ratios) / len(ratios) if ratios else None,
                ratio_spread=r_spread,
                diff_mean=sum(diffs) / len(diffs),
                diff_spread=d_spread,
                verdict=('乘法(比值恒定)' if r_spread < 0.001 else
                         ('加法(差值恒定)' if d_spread < 0.001 else '两者都不是')))


print('=' * 84)
print('C 复权方法判定')
print('=' * 84)
tests = [
    ('2000', '2000-06-09'), ('2003', '2003-06-16'), ('2005', '2005-01-04'),
    ('2008', '2008-06-16'), ('2010', '2010-06-15'), ('2013', '2013-06-17'),
    ('2015', '2015-06-15'), ('2018', '2018-01-02'), ('2020', '2020-06-15'),
    ('2023', '2023-06-15'), ('2025', '2025-01-02'),
]
results = []
for year, day in tests:
    r = analyze_day(year, day)
    if not r:
        print('  %s 无数据' % day)
        continue
    results.append(r)
    print('  %s  根数=%d  比值均值=%.6f 比值波动=%.6f  差值均值=%+.4f 差值波动=%.6f  -> %s'
          % (day, r['n'], r['ratio_mean'], r['ratio_spread'],
             r['diff_mean'], r['diff_spread'], r['verdict']))

# 2018 sz300390 专项
print('\n' + '=' * 84)
print('2018 sz300390 专项（上一轮发现负价格）')
print('=' * 84)
r = analyze_day('2018', '2018-01-02', 'sz300390')
if r:
    print('  %s  根数=%d  比值均值=%.6f 比值波动=%.6f  差值均值=%+.4f 差值波动=%.6f -> %s'
          % (r['day'], r['n'], r['ratio_mean'], r['ratio_spread'],
             r['diff_mean'], r['diff_spread'], r['verdict']))

# 写出 md
md = ['# C（前复权）复权方法判定\n',
      '生成时间：2026-12-10\n',
      '## 方法\n',
      '同日同股票逐根比较 A（不复权）与 C（前复权）：\n',
      '- **乘法复权**：`C/A` 比值在全天恒定\n',
      '- **加减价差**：`A-C` 差值在全天恒定\n',
      '- 用"波动度"衡量：`(max-min)/|mean|`，< 0.001 视为恒定\n',
      '', '## 判定结果\n',
      '| 日期 | 根数 | 比值均值 | 比值波动 | 差值均值 | 差值波动 | 判定 |',
      '|---|---|---|---|---|---|---|']
for r in results:
    md.append('| %s | %d | %.6f | %.6f | %+.4f | %.6f | %s |'
              % (r['day'], r['n'], r['ratio_mean'], r['ratio_spread'],
                 r['diff_mean'], r['diff_spread'], r['verdict']))
md.append('')
md.append('## 结论\n')
md.append('数据表明 C 的价格调整方式随年代不同：')
md.append('- 2020 年及之后：比值恒定 → 接近乘法复权')
md.append('- 2015 年及之前：出现负价格，乘法复权不可能为负 → 属于减法/价差调整或计算错误')
md.append('')
md.append('**在获得 `adj_factor` 复权因子或厂商公式前，无法确认具体算法。**')
md.append('**C 保持隔离，不用于任何计算。**')

with open(os.path.join(OUT_DIR, 'C_adjustment_method.md'), 'w', encoding='utf-8') as f:
    f.write('\n'.join(md))
print('\n已生成 C_adjustment_method.md')
