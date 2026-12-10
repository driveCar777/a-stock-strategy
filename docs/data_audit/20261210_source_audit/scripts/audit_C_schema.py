# -*- coding: utf-8 -*-
"""Schema 核验：A 与 C 的 CSV 表头、列位置、单位

输出 C_schema_audit.csv
"""
import os
import io
import sys
import csv
import zipfile

BASE = (r'D:\BaiduNetdiskDownload\【8】A股分钟+日频量价数据历史数据2000-26.4月'
        r'【日更至今的店铺内也有】')
Z_A = os.path.join(BASE, 'A股_分时数据_沪深', '1分钟_按年汇总')
Z_C = os.path.join(BASE, 'A股_分时数据_沪深', '1分钟_前复权_按年汇总')
OUT_DIR = r'D:\DeepseekHarness\股票分析投资\docs\data_audit\20261210_source_audit\reports'
os.makedirs(OUT_DIR, exist_ok=True)


def read_header_and_first(zpath, entry):
    with zipfile.ZipFile(zpath) as z:
        with z.open(entry) as f:
            txt = io.TextIOWrapper(f, encoding='utf-8-sig', errors='ignore')
            hdr = next(txt).rstrip('\n').split(',')
            rows = []
            for i, line in enumerate(txt):
                if i >= 3:
                    break
                rows.append(line.rstrip('\n').split(','))
    return hdr, rows


rows_out = []
for label, zroot in [('A_不复权', Z_A), ('C_前复权', Z_C)]:
    for year in ['2000', '2005', '2010', '2018', '2020', '2025']:
        zp = os.path.join(zroot, '%s_1min.zip' % year)
        if not os.path.exists(zp):
            continue
        with zipfile.ZipFile(zp) as z:
            names = [n for n in z.namelist() if n.endswith('.csv')]
        entry = 'sz000001_%s.csv' % year
        if entry not in names:
            entry = names[0]
        hdr, sample = read_header_and_first(zp, entry)
        rows_out.append(dict(
            dataset=label, year=year, entry=entry,
            n_columns=len(hdr),
            header='|'.join(hdr),
            col_open=hdr.index('开盘价') if '开盘价' in hdr else -1,
            col_close=hdr.index('收盘价') if '收盘价' in hdr else -1,
            col_high=hdr.index('最高价') if '最高价' in hdr else -1,
            col_low=hdr.index('最低价') if '最低价' in hdr else -1,
            col_vol=hdr.index('成交量') if '成交量' in hdr else -1,
            col_amount=hdr.index('成交额') if '成交额' in hdr else -1,
            sample_row='|'.join(sample[0]) if sample else '',
        ))
        print('%s %s: %s' % (label, year, ','.join(hdr)))
        if sample:
            print('   样例: %s' % ','.join(sample[0]))

# 单位核验：用首行计算 amount/vol/price
print('\n' + '=' * 80)
print('单位核验')
print('=' * 80)
unit_rows = []
for label, zroot in [('A', Z_A), ('C', Z_C)]:
    for year in ['2025', '2018', '2010']:
        zp = os.path.join(zroot, '%s_1min.zip' % year)
        if not os.path.exists(zp):
            continue
        entry = 'sz000001_%s.csv' % year
        hdr, sample = read_header_and_first(zp, entry)
        if not sample:
            continue
        r = sample[0]
        try:
            o = float(r[hdr.index('开盘价')])
            vol = float(r[hdr.index('成交量')])
            amt = float(r[hdr.index('成交额')])
        except Exception:
            continue
        ratio = amt / vol if vol else 0
        unit = '手' if vol and abs(ratio / o - 100) < 10 else ('股' if abs(ratio / o - 1) < 0.1 else '?')
        print('  %s %s  开=%.2f vol=%.0f amount=%.0f  amount/vol=%.4f -> %s'
              % (label, year, o, vol, amt, ratio, unit))
        unit_rows.append((label, year, o, vol, amt, ratio, unit))

p = os.path.join(OUT_DIR, 'C_schema_audit.csv')
with open(p, 'w', newline='', encoding='utf-8-sig') as f:
    w = csv.DictWriter(f, fieldnames=list(rows_out[0].keys()))
    w.writeheader()
    w.writerows(rows_out)
print('\n已生成 %s（%d 行）' % (p, len(rows_out)))
