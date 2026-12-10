# -*- coding: utf-8 -*-
"""C 负价格审计（基于表头验证的列映射，记录完整样本清单）

样本规则：每年 ZIP 内所有 .csv 按名称排序后，等间距取 50 个
输出：C_negative_audit.csv（每年一行）+ C_negative_samples.csv（样本清单）
"""
import os
import io
import sys
import csv
import zipfile

BASE = (r'D:\BaiduNetdiskDownload\【8】A股分钟+日频量价数据历史数据2000-26.4月'
        r'【日更至今的店铺内也有】')
Z_C = os.path.join(BASE, 'A股_分时数据_沪深', '1分钟_前复权_按年汇总')
OUT_DIR = r'D:\DeepseekHarness\股票分析投资\docs\data_audit\20261210_source_audit\reports'

SAMPLES_PER_YEAR = 50


def scan_year(year):
    zp = os.path.join(Z_C, '%s_1min.zip' % year)
    if not os.path.exists(zp):
        return None, []
    with zipfile.ZipFile(zp) as z:
        names = sorted(n for n in z.namelist() if n.endswith('.csv'))
        if not names:
            return None, []
        step = max(1, len(names) // SAMPLES_PER_YEAR)
        sample = names[::step][:SAMPLES_PER_YEAR]

        # 表头验证
        with z.open(sample[0]) as f:
            txt = io.TextIOWrapper(f, encoding='utf-8-sig', errors='ignore')
            hdr = next(txt).rstrip('\n').split(',')
        need = ['开盘价', '收盘价', '最高价', '最低价', '成交量', '成交额']
        if not all(k in hdr for k in need):
            return dict(year=year, error='表头不匹配: ' + '|'.join(hdr)), []
        i_o, i_c = hdr.index('开盘价'), hdr.index('收盘价')
        i_h, i_l = hdr.index('最高价'), hdr.index('最低价')
        i_v, i_a = hdr.index('成交量'), hdr.index('成交额')

        stat = dict(year=year, zip_files=len(names), sampled=len(sample),
                    rows=0, neg_open=0, neg_close=0, neg_high=0, neg_low=0,
                    neg_any=0, zero_any=0, bad_stocks=0, error='')
        samples = []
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
                        try:
                            o = float(p[i_o]); c = float(p[i_c])
                            h = float(p[i_h]); l = float(p[i_l])
                        except ValueError:
                            continue
                        stat['rows'] += 1
                        negs = 0
                        if o < 0:
                            stat['neg_open'] += 1; negs += 1
                        if c < 0:
                            stat['neg_close'] += 1; negs += 1
                        if h < 0:
                            stat['neg_high'] += 1; negs += 1
                        if l < 0:
                            stat['neg_low'] += 1; negs += 1
                        if negs:
                            stat['neg_any'] += 1
                            n_neg += 1
                        if o == 0 or c == 0 or h == 0 or l == 0:
                            stat['zero_any'] += 1
                            n_zero += 1
            except Exception:
                continue
            if n_neg or n_zero:
                stat['bad_stocks'] += 1
                if n_neg:
                    samples.append((nm, n_neg, n_zero))
        return stat, samples


rows = []
sample_rows = []
print('=' * 90)
print('C 负价格审计（表头验证 + 记录样本清单）')
print('=' * 90)
for y in [str(x) for x in range(2000, 2026)]:
    st, samples = scan_year(y)
    if not st:
        print('%s 无数据' % y)
        continue
    if st.get('error'):
        print('%s %s' % (y, st['error']))
        continue
    rows.append(st)
    print('%s 文件%5d 抽样%3d 行%9d  负价行%8d  零价行%7d  异常股票%3d'
          % (y, st['zip_files'], st['sampled'], st['rows'], st['neg_any'],
             st['zero_any'], st['bad_stocks']))
    for nm, nn, nz in samples[:5]:
        sample_rows.append(dict(year=y, file=nm, neg_rows=nn, zero_rows=nz))

p1 = os.path.join(OUT_DIR, 'C_negative_audit.csv')
with open(p1, 'w', newline='', encoding='utf-8-sig') as f:
    w = csv.DictWriter(f, fieldnames=list(rows[0].keys()))
    w.writeheader()
    w.writerows(rows)
print('\n已生成 C_negative_audit.csv（%d 行）' % len(rows))

p2 = os.path.join(OUT_DIR, 'C_negative_samples.csv')
with open(p2, 'w', newline='', encoding='utf-8-sig') as f:
    w = csv.DictWriter(f, fieldnames=['year', 'file', 'neg_rows', 'zero_rows'])
    w.writeheader()
    w.writerows(sample_rows)
print('已生成 C_negative_samples.csv（%d 行，仅列异常股票样例）' % len(sample_rows))
