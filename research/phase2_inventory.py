# -*- coding: utf-8 -*-
"""阶段2 第一步：数据资产盘点

盘点推荐记录 + 行情数据覆盖，不假设、不编造。
输出：recommendation_data_inventory.md
"""
import os
import sys
import csv
import datetime
from collections import Counter, defaultdict

WS = r'D:\DeepseekHarness\股票分析投资'
sys.path.insert(0, WS)
sys.path.insert(0, os.path.join(WS, '.pylibs'))
import pandas as pd

OUT = os.path.join(WS, 'docs', 'advisor_decision_system')
os.makedirs(OUT, exist_ok=True)

print('=' * 82)
print('阶段2 数据资产盘点')
print('=' * 82)

# ============ A. 推荐记录 ============
print('\n[A] 推荐记录盘点')
recs = pd.read_csv(os.path.join(WS, 'wechat_recs.csv'), encoding='utf-8-sig')
recs['date'] = recs['date'].astype(str)

# 展开到股票级
stocks = []
for _, r in recs.iterrows():
    codes = str(r['codes']).split()
    names = str(r['names']).split()
    for i, c in enumerate(codes):
        nm = names[i] if i < len(names) else ''
        stocks.append(dict(send_time=r['send_time'], date=r['date'],
                           sender=r['sender'], advisor=r['advisor'],
                           title=r['title'], code=c, name=nm, msg_idx=i))
sdf = pd.DataFrame(stocks)

print('  推荐消息数      : %d' % len(recs))
print('  股票级记录数    : %d' % len(sdf))
print('  唯一股票数      : %d' % sdf['code'].nunique())
print('  唯一交易日      : %d' % sdf['date'].nunique())
print('  日期范围        : %s ~ %s' % (sdf['date'].min(), sdf['date'].max()))
print('  每股每日推荐数  : 平均 %.1f  最小 %d  最大 %d'
      % (len(sdf) / sdf['date'].nunique(),
         recs['n'].min(), recs['n'].max()))

print('\n  按发送人:')
for k, v in sdf['sender'].value_counts().items():
    print('    %-20s %d 条 (%.1f%%)' % (k, v, 100 * v / len(sdf)))

print('\n  按投顾编号:')
for k, v in sdf['advisor'].value_counts().items():
    print('    %-28s %d 条' % (k, v))

print('\n  ⚠️ 投顾编号解析异常（含"证书编号"/"执业编号"）:')
bad_adv = sdf[sdf['advisor'].str.contains('证书编号|执业编号', na=False)]
print('    %d 条，样例:' % len(bad_adv))
for x in bad_adv['advisor'].unique()[:3]:
    print('      %s' % x)

# 重复推荐
print('\n  重复推荐检查:')
dup_day = sdf.groupby(['date', 'code']).size()
print('    同一日同一股票重复推荐: %d 组' % (dup_day > 1).sum())
dup_all = sdf.groupby('code').size()
print('    同一股票被多次推荐: %d 只' % (dup_all > 1).sum())
print('    被推荐次数 Top5:')
for c, n in dup_all.sort_values(ascending=False).head(5).items():
    print('      %s: %d 次' % (c, n))

# 发送时间分布
print('\n  发送时间分布:')
hours = Counter(str(t)[11:13] for t in sdf['send_time'])
for h in sorted(hours):
    print('    %s 点: %d 条' % (h, hours[h]))

# 每日推荐数分布
per_day = sdf.groupby('date').size()
print('\n  每日推荐股票数分布:')
for n, cnt in sorted(Counter(per_day.values).items()):
    print('    %d 只/天: %d 天' % (n, cnt))

# ============ B. 行情数据覆盖 ============
print('\n' + '=' * 82)
print('[B] 行情数据覆盖')
print('=' * 82)

# B1. 历史日线
print('\n[B1] D:\\A股历史日线')
daily_dir = r'D:\A股历史日线'
daily_years = []
if os.path.isdir(daily_dir):
    for f in sorted(os.listdir(daily_dir)):
        if f.endswith('.parquet'):
            daily_years.append(f.replace('.parquet', ''))
    print('  文件数: %d (%s ~ %s)' % (len(daily_years), daily_years[0], daily_years[-1]))
    cols = pd.read_parquet(os.path.join(daily_dir, daily_years[-1] + '.parquet'),
                           columns=['date', 'code']).columns
    print('  列: %s' % list(cols))
    # 抽样看列
    sample = pd.read_parquet(os.path.join(daily_dir, daily_years[-1] + '.parquet'))
    print('  实际列: %s' % list(sample.columns))

# B2. 2026 分钟数据
print('\n[B2] E:\\A股数据\\1min_全市场')
min_dir = r'E:\A股数据\1min_全市场'
if os.path.isdir(min_dir):
    files = [f for f in os.listdir(min_dir) if f.endswith('.parquet')]
    print('  文件数: %d（每文件一只股票）' % len(files))
    s = pd.read_parquet(os.path.join(min_dir, files[0]))
    print('  列: %s' % list(s.columns))
    print('  时间范围: %s ~ %s' % (s['trade_time'].min(), s['trade_time'].max()))

# B3. 集合竞价
print('\n[B3] 集合竞价数据')
for name, path in [('auction_oc', r'E:\A股数据\auction_oc'),
                   ('auction_open', r'E:\A股数据\auction_open')]:
    if os.path.isdir(path):
        fs = [f for f in os.listdir(path) if f.endswith('.parquet')]
        print('  %s: %d 个文件' % (name, len(fs)))
        if fs:
            d = pd.read_parquet(os.path.join(path, fs[0]))
            print('    列: %s' % list(d.columns))

# ============ C. 交叉检查：推荐日期是否有行情 ============
print('\n' + '=' * 82)
print('[C] 推荐日期 × 行情覆盖 交叉检查')
print('=' * 82)

rec_dates = sorted(sdf['date'].unique())
print('  推荐日期 %d 个，范围 %s ~ %s' % (len(rec_dates), rec_dates[0], rec_dates[-1]))
y2025 = [d for d in rec_dates if d.startswith('2025')]
y2026 = [d for d in rec_dates if d.startswith('2026')]
print('    2025 年: %d 天' % len(y2025))
print('    2026 年: %d 天' % len(y2026))

# 日线覆盖
if os.path.isdir(daily_dir):
    df25 = pd.read_parquet(os.path.join(daily_dir, '2025.parquet'))
    dates25 = set(df25['date'].astype(str).str.replace('-', '', regex=False))
    hit25 = sum(1 for d in y2025 if d.replace('-', '') in dates25)
    print('  2025 推荐日 有日线: %d / %d' % (hit25, len(y2025)))

    if os.path.exists(os.path.join(daily_dir, '2026.parquet')):
        print('  2026.parquet 存在')
    else:
        print('  ⚠️ 无 2026.parquet（历史日线只到 2025）')

# 2026 分钟覆盖
if os.path.isdir(min_dir):
    sample_file = os.path.join(min_dir, '000001.SZ.parquet')
    if os.path.exists(sample_file):
        d = pd.read_parquet(sample_file, columns=['trade_time'])
        dates26 = set(d['trade_time'].astype(str).str[:10].str.replace('-', ''))
        hit26 = sum(1 for x in y2026 if x.replace('-', '') in dates26)
        print('  2026 推荐日 有分钟数据: %d / %d' % (hit26, len(y2026)))

# 推荐股票是否在 1min_全市场 中
if os.path.isdir(min_dir):
    avail = {f.replace('.parquet', '') for f in os.listdir(min_dir) if f.endswith('.parquet')}
    codes = set(sdf['code'].astype(str).str.zfill(6))
    def full(c):
        return c + ('.SH' if c.startswith('6') else '.SZ')
    miss = [c for c in codes if full(c) not in avail]
    print('  推荐股票在分钟库中: %d / %d' % (len(codes) - len(miss), len(codes)))
    if miss:
        print('    ⚠️ 缺失 %d 只: %s' % (len(miss), miss[:10]))

# 代码格式检查
print('\n  代码格式检查:')
bad_codes = [c for c in sdf['code'].astype(str) if not c.isdigit() or len(c) != 6]
print('    非6位数字代码: %d 个 %s' % (len(bad_codes), bad_codes[:5]))
# 检查前导零丢失
zero_lost = [c for c in sdf['code'].astype(str) if len(c) == 6 and c[0] in '09' and c.startswith('0') == False]
print('    可能丢失前导零: %d 个 %s' % (len(zero_lost), zero_lost[:5]))

# 保存盘点
p = os.path.join(OUT, 'recommendation_performance_dataset_raw.csv')
sdf.to_csv(p, index=False, encoding='utf-8-sig')
print('\n已保存原始展开数据: %s（%d 行）' % (p, len(sdf)))

print('\n' + '=' * 82)
print('盘点完成')
print('=' * 82)
