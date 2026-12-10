# -*- coding: utf-8 -*-
"""核实 2/4/5/6/7：C复权、B缺失日、A/D差异分布、241根定义、5min覆盖"""
import os
import io
import sys
import csv
import zipfile
import tempfile
from collections import Counter, defaultdict

sys.path.insert(0, r'C:/Users/<USER>\.pylibs')
sys.path.insert(0, r'D:\DeepseekHarness\股票分析投资\.pylibs')
import pandas as pd

BASE = (r'D:\BaiduNetdiskDownload\【8】A股分钟+日频量价数据历史数据2000-26.4月'
        r'【日更至今的店铺内也有】')
Z_A = os.path.join(BASE, 'A股_分时数据_沪深', '1分钟_按年汇总')
Z_C = os.path.join(BASE, 'A股_分时数据_沪深', '1分钟_前复权_按年汇总')
Z_B = os.path.join(BASE, 'A股_分时数据_沪深', '1分钟_按月归档')
Z_D = os.path.join(BASE, 'A股分钟数据', '1m_price_zip')
OUT = r'D:\DeepseekHarness\股票分析投资\reports\audit'


def read_zip_csv(zpath, entry, day_tag=None):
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
                if day_tag and not n.startswith(day_tag):
                    continue
                out.append(dict(time=p[0], open=float(p[3]), close=float(p[4]),
                                high=float(p[5]), low=float(p[6]),
                                vol=float(p[7]), amount=float(p[8])))
    return out


# ============ 5) A vs D 差异分布 ============
print('=' * 88)
print('5) A vs D 差异分布（2025-01-02, 000001.SZ）')
print('=' * 88)
A = read_zip_csv(os.path.join(Z_A, '2025_1min.zip'), 'sz000001_2025.csv', '20250102')
with zipfile.ZipFile(os.path.join(Z_D, '2025.zip')) as z:
    data = z.read([n for n in z.namelist() if n.startswith('20250102')][0])
tf = os.path.join(tempfile.gettempdir(), 'd.parquet')
open(tf, 'wb').write(data)
Ddf = pd.read_parquet(tf)
os.remove(tf)
D = Ddf[Ddf['code'] == '000001.SZ'].reset_index(drop=True)

diffs = {'open': [], 'high': [], 'low': [], 'close': []}
for i in range(min(len(A), len(D))):
    for f in diffs:
        diffs[f].append(abs(A[i][f] - float(D.iloc[i][f])))
for f, v in diffs.items():
    print('  %-6s 平均差 %.6f  最大差 %.4f  差异>0.001的根数 %d/%d'
          % (f, sum(v) / len(v), max(v), sum(1 for x in v if x > 1e-3), len(v)))

# 09:30 那根的特殊性
print('\n  09:30 那根:')
print('    A: O=%.2f H=%.2f L=%.2f C=%.2f  (OHLC全平=%s)'
      % (A[0]['open'], A[0]['high'], A[0]['low'], A[0]['close'],
         A[0]['open'] == A[0]['high'] == A[0]['low'] == A[0]['close']))
r0 = D.iloc[0]
print('    D: O=%.2f H=%.2f L=%.2f C=%.2f  (OHLC全平=%s)'
      % (r0['open'], r0['high'], r0['low'], r0['close'],
         r0['open'] == r0['high'] == r0['low'] == r0['close']))
print('    A 09:30 vol=%.0f手  D 09:30 vol=%.0f股' % (A[0]['vol'], r0['vol']))
n_flat_A = sum(1 for x in A if x['open'] == x['high'] == x['low'] == x['close'])
n_flat_D = int(((D['open'] == D['high']) & (D['high'] == D['low']) & (D['low'] == D['close'])).sum())
print('    A 中 OHLC 全平的根数: %d ；D 中: %d' % (n_flat_A, n_flat_D))

# ============ 2) C 复权比例 ============
print('\n' + '=' * 88)
print('2) C 复权比例检验（A/C 价格比随时间变化）')
print('=' * 88)
rows_c = []
for year, day in [('2000', '2000-06-09'), ('2005', '2005-06-15'), ('2010', '2010-06-15'),
                  ('2015', '2015-06-15'), ('2018', '2018-03-05'), ('2020', '2020-06-15'),
                  ('2023', '2023-06-15'), ('2025', '2025-01-02')]:
    tag = day.replace('-', '')
    yr = day[:4]
    entry = 'sz000001_%s.csv' % yr
    try:
        a = read_zip_csv(os.path.join(Z_A, '%s_1min.zip' % yr), entry, tag)
        c = read_zip_csv(os.path.join(Z_C, '%s_1min.zip' % yr), entry, tag)
    except Exception as e:
        print('  %s 读取失败: %s' % (day, str(e)[:50]))
        continue
    if not a or not c:
        print('  %s 无数据' % day)
        continue
    ratio = c[0]['open'] / a[0]['open'] if a[0]['open'] else None
    same_vol = a[0]['vol'] == c[0]['vol']
    same_amt = a[0]['amount'] == c[0]['amount']
    rows_c.append(dict(date=day, A_open=a[0]['open'], C_open=c[0]['open'],
                       ratio=ratio, vol_same=same_vol, amount_same=same_amt))
    print('  %s  A开=%8.2f  C开=%8.2f  比值=%.6f  量相同=%s  额相同=%s'
          % (day, a[0]['open'], c[0]['open'], ratio, same_vol, same_amt))

with open(os.path.join(OUT, 'A_vs_C_sample_diff.csv'), 'w', newline='', encoding='utf-8-sig') as f:
    w = csv.DictWriter(f, fieldnames=list(rows_c[0].keys()))
    w.writeheader()
    w.writerows(rows_c)
print('\n  已生成 A_vs_C_sample_diff.csv')

# ============ 4) B 缺失的 4 个交易日 ============
print('\n' + '=' * 88)
print('4) B 缺失的 4 个交易日：A 是否有数据、覆盖多少股票')
print('=' * 88)
MISSING = ['20030730', '20030731', '20041223', '20061106']
rows_b = []
for d in MISSING:
    yr = d[:4]
    zp = os.path.join(Z_A, '%s_1min.zip' % yr)
    if not os.path.exists(zp):
        print('  %s  A 的 %s 年 zip 不存在' % (d, yr))
        continue
    with zipfile.ZipFile(zp) as z:
        names = [n for n in z.namelist() if n.endswith('.csv')]
        # 抽样 20 个股票文件，看是否包含该日期
        sample = names[:20]
        hit = 0
        total_rows = 0
        for nm in sample:
            try:
                with z.open(nm) as f:
                    txt = io.TextIOWrapper(f, encoding='utf-8-sig', errors='ignore')
                    for i, line in enumerate(txt):
                        if i == 0:
                            continue
                        if line.startswith(d[:4] + '/' + d[4:6] + '/' + d[6:8]):
                            hit += 1
                            total_rows += 1
                            break
            except Exception:
                continue
        print('  %s  A 年包股票数=%d  抽样 %d 只，含该日数据 %d 只' % (d, len(names), len(sample), hit))
        rows_b.append(dict(date=d, year=yr, A_stock_files=len(names),
                           sampled=len(sample), sampled_with_date=hit))
    # B 是否真的没有该日
    month_dir = os.path.join(Z_B, '%s-%s' % (d[:4], d[4:6]))
    exists = os.path.exists(os.path.join(month_dir, '%s_1min.zip' % d))
    print('    B 的日包存在: %s' % exists)

with open(os.path.join(OUT, 'B_missing_days_check.csv'), 'w', newline='', encoding='utf-8-sig') as f:
    w = csv.DictWriter(f, fieldnames=list(rows_b[0].keys()))
    w.writeheader()
    w.writerows(rows_b)
print('\n  已生成 B_missing_days_check.csv')

# ============ 6) 241 根的时间定义 ============
print('\n' + '=' * 88)
print('6) 241 根分钟 K 线的时间定义')
print('=' * 88)
times = [x['time'][11:16] for x in A]
print('  首 5 根: %s' % times[:5])
print('  11:30 前后: %s' % [t for t in times if '11:2' in t or '11:30' in t or '13:0' in t])
print('  末 5 根: %s' % times[-5:])
am = [t for t in times if t <= '11:30']
pm = [t for t in times if t >= '13:01']
print('  上午(09:30-11:30): %d 根' % len(am))
print('  下午(13:01-15:00): %d 根' % len(pm))
print('  合计: %d 根' % (len(am) + len(pm)))
print('  是否含 11:31-13:00 的午休 K 线: %s'
      % ('是' if any('11:31' <= t <= '13:00' for t in times) else '否'))

# ============ 7) 5min 覆盖 ============
print('\n' + '=' * 88)
print('7) 5min 数据覆盖核验')
print('=' * 88)
Z5A = os.path.join(BASE, 'A股_分时数据_沪深', '5分钟_按年汇总')
Z5D = os.path.join(BASE, 'A股分钟数据', '5m_price_zip')
rows5 = []
for y in range(2000, 2027):
    fA = [n for n in os.listdir(Z5A) if str(y) in n] if os.path.isdir(Z5A) else []
    fD = [n for n in os.listdir(Z5D) if n.startswith(str(y))] if os.path.isdir(Z5D) else []
    # 2000_2005 合并包
    if y <= 2005:
        fA = [n for n in os.listdir(Z5A) if '2000_2005' in n]
    rows5.append(dict(year=y, source_A=','.join(fA) or '', source_D=','.join(fD) or '',
                      covered=('A' if fA else '') + ('D' if fD else '') or 'NONE'))
    print('  %d  A=%-22s D=%-14s 覆盖=%s'
          % (y, rows5[-1]['source_A'][:22] or '-', rows5[-1]['source_D'] or '-',
             rows5[-1]['covered']))

with open(os.path.join(OUT, '5min_coverage_audit.csv'), 'w', newline='', encoding='utf-8-sig') as f:
    w = csv.DictWriter(f, fieldnames=['year', 'source_A', 'source_D', 'covered'])
    w.writeheader()
    w.writerows(rows5)
print('\n  已生成 5min_coverage_audit.csv')
