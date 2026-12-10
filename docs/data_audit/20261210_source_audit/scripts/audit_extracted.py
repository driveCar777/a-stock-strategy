# -*- coding: utf-8 -*-
"""审计已解压数据（parquet/csv），分批输出，单文件异常不中断

产出：
  reports/audit/extracted_coverage.csv
  reports/audit/extracted_issues.csv
"""
import os
import sys
import csv
import glob
import traceback

ROOT = r'D:\DeepseekHarness\股票分析投资'
OUT = os.path.join(ROOT, 'reports', 'audit')
sys.path.insert(0, r'C:/Users/<USER>\.pylibs')
sys.path.insert(0, r'D:\DeepseekHarness\股票分析投资\.pylibs')

import pandas as pd

TARGETS = [
    (r'E:\A股数据\1min_全市场', '1min_全市场'),
    (r'E:\A股数据\1min_推荐票', '1min_推荐票'),
    (r'E:\A股数据\auction_oc', 'auction_oc'),
    (r'E:\A股数据\auction_open', 'auction_open'),
    (r'E:\A股数据\auction_detail', 'auction_detail'),
    (r'D:\A股历史日线', '历史日线'),
    (r'D:\A股历史日线2', '历史日线2'),
]

rows = []
issues = []

for path, label in TARGETS:
    if not os.path.isdir(path):
        continue
    files = sorted(glob.glob(os.path.join(path, '*.parquet')))
    print('\n【%s】%d 个 parquet' % (label, len(files)))
    n_ok = n_bad = 0
    for i, f in enumerate(files):
        try:
            df = pd.read_parquet(f)
            cols = list(df.columns)
            nrows = len(df)
            # 时间列
            tcol = None
            for c in ('trade_time', 'trade_date', 'datetime', 'time', 'date'):
                if c in cols:
                    tcol = c
                    break
            tmin = tmax = None
            if tcol:
                s = df[tcol].astype(str)
                tmin, tmax = s.min(), s.max()
            # 代码列
            ccol = None
            for c in ('ts_code', 'code', 'symbol'):
                if c in cols:
                    ccol = c
                    break
            ncodes = df[ccol].nunique() if ccol else None
            # 主键重复
            dup = 0
            if tcol and ccol:
                dup = int(df.duplicated(subset=[ccol, tcol]).sum())
            # OHLC 合法性
            bad_ohlc = 0
            if all(c in cols for c in ('open', 'high', 'low', 'close')):
                m = ((df['low'] > df[['open', 'close']].min(axis=1)) |
                     (df['high'] < df[['open', 'close']].max(axis=1)) |
                     (df['low'] > df['high']))
                bad_ohlc = int(m.sum())
            # 空值/负量
            nulls = int(df[['open', 'high', 'low', 'close']].isna().sum().sum()) \
                if all(c in cols for c in ('open', 'high', 'low', 'close')) else 0
            neg_vol = int((df['vol'] < 0).sum()) if 'vol' in cols else 0
            rows.append(dict(dataset=label, file=os.path.basename(f), rows=nrows,
                             cols='|'.join(cols[:12]), n_codes=ncodes,
                             t_min=tmin, t_max=tmax, dup=dup,
                             bad_ohlc=bad_ohlc, nulls=nulls, neg_vol=neg_vol,
                             error=''))
            n_ok += 1
            if dup or bad_ohlc or nulls or neg_vol:
                issues.append((label, os.path.basename(f), dup, bad_ohlc, nulls, neg_vol))
        except Exception as e:
            rows.append(dict(dataset=label, file=os.path.basename(f), rows=-1,
                             cols='', n_codes=None, t_min=None, t_max=None,
                             dup=-1, bad_ohlc=-1, nulls=-1, neg_vol=-1,
                             error=str(e)[:80]))
            n_bad += 1
        if (i + 1) % 1000 == 0:
            print('  已处理 %d / %d' % (i + 1, len(files)), flush=True)
    print('  成功 %d，失败 %d' % (n_ok, n_bad))

# 输出
p1 = os.path.join(OUT, 'extracted_coverage.csv')
with open(p1, 'w', newline='', encoding='utf-8-sig') as f:
    w = csv.DictWriter(f, fieldnames=list(rows[0].keys()) if rows else ['dataset'])
    w.writeheader()
    w.writerows(rows)
print('\n已生成: %s（%d 行）' % (p1, len(rows)))

p2 = os.path.join(OUT, 'extracted_issues.csv')
with open(p2, 'w', newline='', encoding='utf-8-sig') as f:
    w = csv.writer(f)
    w.writerow(['dataset', 'file', 'dup', 'bad_ohlc', 'nulls', 'neg_vol'])
    w.writerows(issues)
print('已生成: %s（%d 个异常文件）' % (p2, len(issues)))
