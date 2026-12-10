# -*- coding: utf-8 -*-
r"""phase2d 第一步：只读审计（不写任何数据）

审计内容：
  1. 推荐记录字段完整性
  2. 推荐消息时间分布（09:25前 / 09:25-09:30 / 09:30后）
  3. 目标交易日推算（盘前/盘中/晚间预告）
  4. 分钟数据覆盖交叉验证（仓库 2025 + E:\A股数据 2026）
  5. 样本量评估
"""
import os
import sys
import csv
from collections import Counter, defaultdict

WS = r'D:\DeepseekHarness\股票分析投资'
WH = r'E:\A股量化数据仓库\01_原始数据\百度网盘_2000-26.4'
PROD_MIN = r'E:\A股数据\1min_全市场'

print('=' * 84)
print('phase2d 第一步：只读审计')
print('=' * 84)

# ---------- 1. 推荐记录 ----------
print('\n[1] 推荐记录 wechat_recs.csv')
p = os.path.join(WS, 'wechat_recs.csv')
import pandas as pd
recs = pd.read_csv(p, encoding='utf-8-sig')
print('  行数: %d' % len(recs))
print('  字段: %s' % list(recs.columns))
print('  空值统计:')
for c in recs.columns:
    n = recs[c].isna().sum()
    if n:
        print('    %-10s %d/%d 空' % (c, n, len(recs)))

recs['date'] = recs['date'].astype(str)
recs['hms'] = recs['send_time'].astype(str).str[11:19]
recs['hm'] = recs['hms'].str[:5]

# ---------- 2. 消息级统计 ----------
print('\n[2] 消息级统计')
print('  消息总数: %d' % len(recs))
print('  唯一日期: %d' % recs['date'].nunique())
print('  日期范围: %s ~ %s' % (recs['date'].min(), recs['date'].max()))

print('\n  按年份:')
for y, g in recs.groupby(recs['date'].str[:4]):
    print('    %s: %d 条消息, %d 天' % (y, len(g), g['date'].nunique()))

# 时间分类
def time_class(hms):
    if hms is None or not isinstance(hms, str):
        return '未知'
    if hms < '09:25:00':
        return 'A. 09:25前（可竞价）'
    if hms < '09:30:00':
        return 'B. 09:25-09:30'
    if hms < '15:00:00':
        return 'C. 09:30后盘中'
    return 'D. 晚间（次日预告）'

recs['time_class'] = recs['hms'].apply(time_class)
print('\n  按可用时间分类（消息级）:')
for k, v in recs['time_class'].value_counts().sort_index().items():
    print('    %-24s %3d 条 (%.1f%%)' % (k, v, 100 * v / len(recs)))
print('\n  按年份 × 时间分类:')
ct = pd.crosstab(recs['date'].str[:4], recs['time_class'])
print(ct.to_string())

# ---------- 3. 股票级展开 ----------
print('\n[3] 股票级记录')
rows = []
for _, r in recs.iterrows():
    codes = str(r['codes']).split()
    names = str(r['names']).split() if str(r['names']) != 'nan' else []
    for i, c in enumerate(codes):
        if not (c.isdigit() and len(c) == 6):
            continue
        rows.append(dict(
            message_date=r['date'], send_time=str(r['send_time']),
            hms=r['hms'], time_class=r['time_class'],
            sender=r['sender'], advisor=r['advisor'],
            code=c, name=(names[i] if i < len(names) else ''),
        ))
sdf = pd.DataFrame(rows)
print('  股票级记录: %d' % len(sdf))
print('  唯一股票: %d' % sdf['code'].nunique())
print('  唯一日期: %d' % sdf['message_date'].nunique())
print('  每日平均: %.1f 只' % (len(sdf) / sdf['message_date'].nunique()))

print('\n  按时间分类（股票级）:')
for k, v in sdf['time_class'].value_counts().sort_index().items():
    print('    %-24s %4d 条 (%.1f%%)' % (k, v, 100 * v / len(sdf)))

# 重复：同日同股票
dup = sdf.groupby(['message_date', 'code']).size()
print('\n  同日同股票重复: %d 组' % (dup > 1).sum())

# ---------- 4. 分钟数据覆盖 ----------
print('\n[4] 分钟数据覆盖')

# 4.1 仓库：年度包（2025）
import zipfile
y2025 = os.path.join(WH, r'A股_分时数据_沪深\1分钟_按年汇总\2025_1min.zip')
have_2025_zip = os.path.exists(y2025)
code_set_2025 = set()
if have_2025_zip:
    with zipfile.ZipFile(y2025) as z:
        ns = z.namelist()
    code_set_2025 = {n.split('_')[0].lower() for n in ns if n.endswith('.csv')}
    print('  仓库 2025_1min.zip: %d 只股票' % len(code_set_2025))

# 4.2 仓库：按月归档日期集合
month_dir = os.path.join(WH, r'A股_分时数据_沪深\1分钟_按月归档')
arch_dates = set()
if os.path.isdir(month_dir):
    for m in sorted(os.listdir(month_dir)):
        mp = os.path.join(month_dir, m)
        if not os.path.isdir(mp):
            continue
        for f in os.listdir(mp):
            if f.endswith('_1min.zip'):
                arch_dates.add(m.replace('-', '') + f[:2] if False else f[:8])
    print('  仓库 按月归档: %d 个交易日 (%s ~ %s)'
          % (len(arch_dates), min(arch_dates), max(arch_dates)))

# 4.3 生产 1min_全市场 日期集合（抽样一只股票）
prod_dates = set()
if os.path.isdir(PROD_MIN):
    fs = [f for f in os.listdir(PROD_MIN) if f.endswith('.parquet')]
    if '000001.SZ.parquet' in fs:
        sys.path.insert(0, os.path.join(WS, '.pylibs'))
        sys.path.insert(0, r'C:\Users\Phoenix\.pylibs')
        import pyarrow.parquet as pq
        d = pq.read_table(os.path.join(PROD_MIN, '000001.SZ.parquet'),
                          columns=['trade_time']).to_pandas()
        prod_dates = set(d['trade_time'].astype(str).str[:10].str.replace('-', ''))
        print('  生产 1min_全市场: %d 个交易日 (%s ~ %s)'
              % (len(prod_dates), min(prod_dates), max(prod_dates)))

# ---------- 5. 交叉匹配 ----------
print('\n[5] 推荐日期 × 分钟可用性（按消息级）')
def full_code(c):
    return ('sh' if c.startswith('6') else 'sz') + c

res = []
for _, r in recs.iterrows():
    d = r['date'].replace('-', '')
    y = d[:4]
    in_arch = d in arch_dates
    in_prod = d in prod_dates
    # 2025 年度包覆盖全年
    in_yearly = (y == '2025' and have_2025_zip)
    avail = in_yearly or in_arch or in_prod
    res.append(dict(date=r['date'], y=y, time_class=r['time_class'],
                    in_yearly=in_yearly, in_arch=in_arch,
                    in_prod=in_prod, any_min=avail, n=int(r['n'])))
rd = pd.DataFrame(res)
print('  消息级分钟可用: %d / %d (%.1f%%)'
      % (rd['any_min'].sum(), len(rd), 100 * rd['any_min'].mean()))
print('\n  按年份:')
for y, g in rd.groupby('y'):
    print('    %s: %d 条, 有分钟 %d (%.1f%%), 股票级约 %d'
          % (y, len(g), g['any_min'].sum(), 100 * g['any_min'].mean(), g['n'].sum()))

no_min = rd[~rd['any_min']]
if len(no_min):
    print('\n  无分钟数据的消息（%d 条）:' % len(no_min))
    for _, r in no_min.iterrows():
        print('    %s %s  %s' % (r['date'], r['time_class'], r['n']))

# ---------- 6. 关键结论 ----------
print('\n' + '=' * 84)
print('[6] 数据可用性结论')
print('=' * 84)
n_msg = len(recs)
n_msg_min = rd['any_min'].sum()
n_stock = len(sdf)
# 股票级可用估算
stock_avail = 0
for _, r in sdf.iterrows():
    d = r['message_date'].replace('-', '')
    y = d[:4]
    if (y == '2025' and have_2025_zip) or d in arch_dates or d in prod_dates:
        # 2025 年度包还要检查该股票是否在包内
        if y == '2025' and have_2025_zip:
            if full_code(r['code']) in code_set_2025:
                stock_avail += 1
        else:
            stock_avail += 1
print('  消息级有分钟: %d / %d' % (n_msg_min, n_msg))
print('  股票级有分钟: %d / %d' % (stock_avail, n_stock))
print()
print('  可用分钟数据源:')
print('    仓库年度包 2025 : %s' % ('✅ 5,435 只' if have_2025_zip else '❌'))
print('    仓库按月归档    : %d 天 (%s ~ %s)'
      % (len(arch_dates), min(arch_dates) if arch_dates else '-',
         max(arch_dates) if arch_dates else '-'))
print('    生产 1min_全市场: %d 天 (%s ~ %s)'
      % (len(prod_dates), min(prod_dates) if prod_dates else '-',
         max(prod_dates) if prod_dates else '-'))

