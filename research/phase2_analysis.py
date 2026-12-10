# -*- coding: utf-8 -*-
"""阶段2 第三步：推荐股票历史表现分析（2025 数据）

基于已生成的 recommendation_performance_dataset.csv。
先分析 2025 年有效样本，2026 待日线补建后追加。
"""
import os
import sys
import numpy as np
import pandas as pd

WS = r'D:\DeepseekHarness\股票分析投资'
OUT = os.path.join(WS, 'research', 'output')
os.makedirs(OUT, exist_ok=True)

df = pd.read_csv(os.path.join(OUT, 'recommendation_performance_dataset.csv'),
                 encoding='utf-8-sig')
df['date'] = df['recommendation_date'].astype(str)

print('=' * 84)
print('推荐股票历史表现分析')
print('=' * 84)
print('总记录: %d' % len(df))

# 有效 = d0_close_pct 非空
valid = df[df['d0_close_pct'].notna()].copy()
print('有效记录: %d' % len(valid))
print('数据质量分布:')
for k, v in df['data_quality_status'].fillna('正常').value_counts().items():
    print('  %-24s %d' % (k, v))

# 按年份
valid['year'] = valid['date'].str[:4]
print('\n按年份:')
for y, g in valid.groupby('year'):
    print('  %s: %d 条' % (y, len(g)))

# ============ 1. 整体表现 ============
print('\n' + '=' * 84)
print('1) 整体表现（推荐日 D0 及后续）')
print('=' * 84)


def stat(s, name, pct=True):
    s = s.dropna()
    if not len(s):
        return
    m = 100 * s.mean() if pct else s.mean()
    med = 100 * s.median() if pct else s.median()
    win = 100 * (s > 0).mean()
    print('  %-22s n=%4d  均值%+8.2f%%  中位%+8.2f%%  胜率%6.1f%%  最大%+8.2f%%  最小%+8.2f%%'
          % (name, len(s), m, med, win, 100 * s.max() if pct else s.max(),
             100 * s.min() if pct else s.min()))


stat(valid['d0_high_pct'], 'D0 最高涨幅')
stat(valid['d0_low_pct'], 'D0 最低跌幅')
stat(valid['d0_close_pct'], 'D0 收盘涨跌幅')
stat(valid['d1_close_pct'], 'D1 收盘涨跌幅')
stat(valid['d2_close_pct'], 'D2 收盘涨跌幅')
stat(valid['d3_close_pct'], 'D3 收盘涨跌幅')
stat(valid['d5_close_pct'], 'D5 收盘涨跌幅')
stat(valid['d1to5_max_gain'], 'D1-D5 最大有利')
stat(valid['d1to5_max_loss'], 'D1-D5 最大不利')

print('\n  涨停相关:')
n = len(valid)
tl = valid['d0_touch_limit'].sum()
sl = valid['d0_seal_limit'].sum()
ol = valid['d0_open_limit'].sum()
bl = (valid['d0_broke_limit'] == True).sum()
print('    触及涨停  : %3d (%.1f%%)' % (tl, 100 * tl / n))
print('    涨停收盘  : %3d (%.1f%%)' % (sl, 100 * sl / n))
print('    一字涨停  : %3d (%.1f%%)' % (ol, 100 * ol / n))
print('    炸板      : %3d (%.1f%%)' % (bl, 100 * bl / n))
print('    封板率    : %.1f%%（涨停收盘/触及涨停）' % (100 * sl / tl if tl else 0))

# ============ 2. 按板块 ============
print('\n' + '=' * 84)
print('2) 按板块分组')
print('=' * 84)
print('  %-10s %5s %10s %10s %10s %8s %8s' %
      ('板块', 'n', 'D0均值', 'D0中位', 'D1均值', 'D0胜率', '涨停率'))
for b, g in valid.groupby('board'):
    print('  %-10s %5d %+9.2f%% %+9.2f%% %+9.2f%% %7.1f%% %7.1f%%'
          % (b, len(g), 100 * g['d0_close_pct'].mean(),
             100 * g['d0_close_pct'].median(),
             100 * g['d1_close_pct'].mean() if g['d1_close_pct'].notna().any() else 0,
             100 * (g['d0_close_pct'] > 0).mean(),
             100 * g['d0_touch_limit'].mean()))

# ============ 3. 按竞价涨幅分档 ============
print('\n' + '=' * 84)
print('3) 按集合竞价涨幅分档（真实竞价数据）')
print('=' * 84)
v2 = valid[valid['auction_gap'].notna()].copy()
print('  有竞价数据: %d / %d' % (len(v2), len(valid)))


def gap_bucket(g):
    if pd.isna(g):
        return None
    if g <= -0.03:
        return 'A. 竞价≤-3%'
    if g < 0:
        return 'B. 竞价-3%~0'
    if g < 0.03:
        return 'C. 竞价0~3%'
    if g < 0.07:
        return 'D. 竞价3~7%'
    if g < 0.095:
        return 'E. 竞价7~9.5%'
    return 'F. 竞价≥9.5%'


v2['gap_bucket'] = v2['auction_gap'].apply(gap_bucket)
print('  %-16s %5s %10s %10s %8s %8s %8s' %
      ('竞价分档', 'n', 'D0均值', 'D1均值', 'D0胜率', '涨停率', '炸板率'))
for b in sorted(v2['gap_bucket'].dropna().unique()):
    g = v2[v2['gap_bucket'] == b]
    if len(g) < 3:
        print('  %-16s %5d  (样本不足)' % (b, len(g)))
        continue
    broke = (g['d0_broke_limit'] == True).mean() if g['d0_broke_limit'].notna().any() else 0
    print('  %-16s %5d %+9.2f%% %+9.2f%% %7.1f%% %7.1f%% %7.1f%%'
          % (b, len(g), 100 * g['d0_close_pct'].mean(),
             100 * g['d1_close_pct'].mean() if g['d1_close_pct'].notna().any() else 0,
             100 * (g['d0_close_pct'] > 0).mean(),
             100 * g['d0_touch_limit'].mean(), 100 * broke))

# ============ 4. 按开盘涨幅分档 ============
print('\n' + '=' * 84)
print('4) 按开盘涨幅分档')
print('=' * 84)
v3 = valid[valid['open_gap'].notna()].copy()


def og_bucket(g):
    if g <= -0.03:
        return 'A. 低开≤-3%'
    if g < 0:
        return 'B. 低开-3~0'
    if g < 0.03:
        return 'C. 0~3%'
    if g < 0.07:
        return 'D. 3~7%'
    if g < 0.095:
        return 'E. 7~9.5%'
    return 'F. ≥9.5%'


v3['og_bucket'] = v3['open_gap'].apply(og_bucket)
print('  %-14s %5s %10s %10s %8s %8s' %
      ('开盘分档', 'n', 'D0均值', 'D1均值', 'D0胜率', '涨停率'))
for b in sorted(v3['og_bucket'].unique()):
    g = v3[v3['og_bucket'] == b]
    if len(g) < 3:
        print('  %-14s %5d  (样本不足)' % (b, len(g)))
        continue
    print('  %-14s %5d %+9.2f%% %+9.2f%% %7.1f%% %7.1f%%'
          % (b, len(g), 100 * g['d0_close_pct'].mean(),
             100 * g['d1_close_pct'].mean() if g['d1_close_pct'].notna().any() else 0,
             100 * (g['d0_close_pct'] > 0).mean(),
             100 * g['d0_touch_limit'].mean()))

# ============ 5. 按前一日涨跌幅分档（形态线索）============
print('\n' + '=' * 84)
print('5) 按推荐前一日涨跌幅分档')
print('=' * 84)
v4 = valid[valid['prev_pct'].notna()].copy()


def pv_bucket(g):
    if g <= -0.05:
        return 'A. 昨日≤-5%'
    if g < 0:
        return 'B. 昨日-5~0'
    if g < 0.03:
        return 'C. 昨日0~3%'
    if g < 0.07:
        return 'D. 昨日3~7%'
    if g < 0.095:
        return 'E. 昨日7~9.5%'
    return 'F. 昨日涨停≥9.5%'


v4['pv_bucket'] = v4['prev_pct'].apply(pv_bucket)
print('  %-16s %5s %10s %10s %8s %8s' %
      ('昨日分档', 'n', 'D0均值', 'D1均值', 'D0胜率', '涨停率'))
for b in sorted(v4['pv_bucket'].unique()):
    g = v4[v4['pv_bucket'] == b]
    if len(g) < 3:
        print('  %-16s %5d  (样本不足)' % (b, len(g)))
        continue
    print('  %-16s %5d %+9.2f%% %+9.2f%% %7.1f%% %7.1f%%'
          % (b, len(g), 100 * g['d0_close_pct'].mean(),
             100 * g['d1_close_pct'].mean() if g['d1_close_pct'].notna().any() else 0,
             100 * (g['d0_close_pct'] > 0).mean(),
             100 * g['d0_touch_limit'].mean()))

# ============ 6. 按投顾 ============
print('\n' + '=' * 84)
print('6) 按发送人（销售）')
print('=' * 84)
print('  %-20s %5s %10s %10s %8s %8s' %
      ('发送人', 'n', 'D0均值', 'D1均值', 'D0胜率', '涨停率'))
for s, g in valid.groupby('adviser_sender'):
    print('  %-20s %5d %+9.2f%% %+9.2f%% %7.1f%% %7.1f%%'
          % (str(s)[:18], len(g), 100 * g['d0_close_pct'].mean(),
             100 * g['d1_close_pct'].mean() if g['d1_close_pct'].notna().any() else 0,
             100 * (g['d0_close_pct'] > 0).mean(),
             100 * g['d0_touch_limit'].mean()))

# ============ 7. 按年份 ============
print('\n' + '=' * 84)
print('7) 按年份')
print('=' * 84)
for y, g in valid.groupby('year'):
    print('  %s: n=%d  D0均值%+.2f%%  D1均值%+.2f%%  D0胜率%.1f%%  涨停率%.1f%%'
          % (y, len(g), 100 * g['d0_close_pct'].mean(),
             100 * g['d1_close_pct'].mean() if g['d1_close_pct'].notna().any() else 0,
             100 * (g['d0_close_pct'] > 0).mean(),
             100 * g['d0_touch_limit'].mean()))

# 保存
p = os.path.join(OUT, 'analysis_base_2025.csv')
valid.to_csv(p, index=False, encoding='utf-8-sig')
print('\n已保存分析用数据: %s' % p)
