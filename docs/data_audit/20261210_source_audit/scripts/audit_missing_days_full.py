# -*- coding: utf-8 -*-
"""4 个缺失交易日：A 年度 ZIP 全部股票文件扫描（不抽样）

方法：
  对每个目标日期，遍历 A 年度 ZIP 内全部 .csv
  逐行读取，按日期排序特性提前终止（读到日期 > 目标即停）
  统计：文件总数 / 读取成功数 / 含目标日期数 / 该日股票代码

输出：missing_days_full_scan.csv
"""
import os
import io
import sys
import csv
import zipfile

BASE = (r'D:\BaiduNetdiskDownload\【8】A股分钟+日频量价数据历史数据2000-26.4月'
        r'【日更至今的店铺内也有】')
Z_A = os.path.join(BASE, 'A股_分时数据_沪深', '1分钟_按年汇总')
Z_B = os.path.join(BASE, 'A股_分时数据_沪深', '1分钟_按月归档')
OUT_DIR = r'D:\DeepseekHarness\股票分析投资\docs\data_audit\20261210_source_audit\reports'

TARGETS = ['20030730', '20030731', '20041223', '20061106']
DAILY = r'D:\A股历史日线'

sys.path.insert(0, r'C:/Users/<USER>\.pylibs')
sys.path.insert(0, r'D:\DeepseekHarness\股票分析投资\.pylibs')
import pandas as pd

rows = []
for tag in TARGETS:
    year = tag[:4]
    zp = os.path.join(Z_A, '%s_1min.zip' % year)
    if not os.path.exists(zp):
        print('%s A年包不存在' % tag)
        continue
    target_fmt = '%s-%s-%s' % (tag[:4], tag[4:6], tag[6:8])

    with zipfile.ZipFile(zp) as z:
        names = sorted(n for n in z.namelist() if n.endswith('.csv'))
        total = len(names)
        read_ok = 0
        with_date = 0
        codes = []
        read_fail = 0
        for k, nm in enumerate(names):
            try:
                with z.open(nm) as f:
                    txt = io.TextIOWrapper(f, encoding='utf-8-sig', errors='ignore')
                    header = next(txt, None)
                    found = False
                    prev_d = ''
                    for line in txt:
                        d = line[:10]
                        if d == target_fmt:
                            found = True
                            break
                        # 日期已超过目标，提前终止
                        if d > target_fmt and d[:4] == year:
                            break
                        prev_d = d
                read_ok += 1
                if found:
                    with_date += 1
                    codes.append(nm.replace('.csv', ''))
            except Exception:
                read_fail += 1
            if (k + 1) % 200 == 0:
                print('  %s 进度 %d/%d' % (tag, k + 1, total), flush=True)

    # B 日包
    md = os.path.join(Z_B, '%s-%s' % (tag[:4], tag[4:6]))
    b_zip = os.path.join(md, '%s_1min.zip' % tag)
    b_exists = os.path.exists(b_zip)

    # 日线
    daily_cnt = None
    dp = os.path.join(DAILY, '%s.parquet' % year)
    if os.path.exists(dp):
        df = pd.read_parquet(dp, columns=['date'])
        s = df['date'].astype(str).str.replace('-', '', regex=False)
        daily_cnt = int((s == tag).sum())

    rows.append(dict(date=tag, A_zip=os.path.basename(zp), A_files=total,
                     A_read_ok=read_ok, A_read_fail=read_fail,
                     A_with_date=with_date, B_day_zip_exists=b_exists,
                     daily_stock_count=daily_cnt,
                     sample_codes=','.join(codes[:5])))
    print('%s  A文件%4d 读成功%4d 失败%2d 含该日%4d | B日包存在=%s | 日线股票数=%s'
          % (tag, total, read_ok, read_fail, with_date, b_exists, daily_cnt))

p = os.path.join(OUT_DIR, 'missing_days_full_scan.csv')
with open(p, 'w', newline='', encoding='utf-8-sig') as f:
    w = csv.DictWriter(f, fieldnames=list(rows[0].keys()))
    w.writeheader()
    w.writerows(rows)
print('\n已生成 missing_days_full_scan.csv（%d 行）' % len(rows))
