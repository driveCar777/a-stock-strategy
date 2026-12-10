# -*- coding: utf-8 -*-
"""数据盘点补充：核查 3 个问题
  1. 非早盘 19 条是什么
  2. 2026 日线如何补
  3. 55 只缺失股票是什么板块
  4. 集合竞价数据覆盖
"""
import os
import sys
from collections import Counter

WS = r'D:\DeepseekHarness\股票分析投资'
sys.path.insert(0, WS)
sys.path.insert(0, os.path.join(WS, '.pylibs'))
sys.path.insert(0, r'C:\Users\Phoenix\.pylibs')

import pandas as pd
import pyarrow.parquet as pq


def read_pq(path, columns=None):
    """用 pyarrow 直接读，规避 pandas 扩展类型注册冲突"""
    t = pq.read_table(path, columns=columns)
    return t.to_pandas()

recs = pd.read_csv(os.path.join(WS, 'wechat_recs.csv'), encoding='utf-8-sig')
recs['date'] = recs['date'].astype(str)
recs['hh'] = recs['send_time'].astype(str).str[11:16]

print('=' * 80)
print('1) 非早盘推荐记录')
print('=' * 80)
out_of_window = recs[(recs['hh'] < '09:00') | (recs['hh'] > '09:45')]
print('  非 09:00-09:45 的记录: %d 条' % len(out_of_window))
for _, r in out_of_window.iterrows():
    print('    %s  %s  %-16s n=%d  codes=%s'
          % (r['send_time'], str(r['sender'])[:12], str(r['advisor'])[:16],
             r['n'], str(r['codes'])[:40]))
print()
print('  时间分布:')
for k, v in Counter(recs['hh']).most_common():
    mark = '' if '09:00' <= k <= '09:45' else '  ← 窗外'
    print('    %s: %d 条%s' % (k, v, mark))

print('\n' + '=' * 80)
print('2) 2026 日线来源')
print('=' * 80)
# 检查 D:\A股历史日线2
d2 = r'D:\A股历史日线2'
if os.path.isdir(d2):
    fs = sorted(f for f in os.listdir(d2) if f.endswith('.parquet'))
    print('  D:\\A股历史日线2: %s' % fs)
    d = read_pq(os.path.join(d2, fs[-1]))
    print('    列: %s' % list(d.columns))
    print('    日期范围: %s ~ %s' % (d['date'].min(), d['date'].max()))
    print('    行数: %d' % len(d))
else:
    print('  不存在')

print('\n  结论: 2026 年日线需要从 E:\\A股数据\\1min_全市场 聚合')

print('\n' + '=' * 80)
print('3) 55 只缺失股票的板块分布')
print('=' * 80)
min_dir = r'E:\A股数据\1min_全市场'
avail = {f.replace('.parquet', '') for f in os.listdir(min_dir) if f.endswith('.parquet')}
codes = sorted(set(recs['codes'].astype(str).str.split().explode().tolist()))
codes = [c for c in codes if c and c.isdigit()]


def full(c):
    return c + ('.SH' if c.startswith('6') else '.SZ')


miss = [c for c in codes if full(c) not in avail]
print('  推荐股票总数: %d' % len(codes))
print('  分钟库已有: %d' % (len(codes) - len(miss)))
print('  缺失: %d' % len(miss))


def board(c):
    if c.startswith(('600', '601', '603', '605')):
        return '沪主板'
    if c.startswith(('000', '001', '002', '003')):
        return '深主板'
    if c.startswith(('300', '301')):
        return '创业板'
    if c.startswith('688'):
        return '科创板'
    if c.startswith(('8', '4')):
        return '北交所'
    return '其他'


print('\n  缺失股票板块分布:')
for b, n in Counter(board(c) for c in miss).most_common():
    print('    %-8s %d 只' % (b, n))
print('\n  全部推荐股票板块分布:')
for b, n in Counter(board(c) for c in codes).most_common():
    print('    %-8s %d 只' % (b, n))

print('\n' + '=' * 80)
print('4) 集合竞价数据覆盖（真实竞价，非09:30分钟K线）')
print('=' * 80)
for name in ['auction_oc', 'auction_open']:
    p = os.path.join(r'E:\A股数据', name)
    if not os.path.isdir(p):
        continue
    fs = sorted(f for f in os.listdir(p) if f.endswith('.parquet'))
    print('\n  %s: %d 个文件 %s' % (name, len(fs), fs))
    for f in fs[-3:]:
        d = read_pq(os.path.join(p, f))
        print('    %s: %d 行, 日期 %s ~ %s, 股票 %d'
              % (f, len(d), d['trade_date'].min(), d['trade_date'].max(),
                 d['ts_code'].nunique()))
        if 'src' in d.columns:
            print('      src: %s' % dict(d['src'].value_counts()))

print('\n' + '=' * 80)
print('5) 2026 分钟数据实际覆盖股票数')
print('=' * 80)
print('  文件数: %d' % len(avail))
print('  样例: %s' % sorted(avail)[:5])
# 检查是否只含主板
boards = Counter(board(f.split('.')[0]) for f in avail)
print('  覆盖板块分布:')
for b, n in boards.most_common():
    print('    %-8s %d 只' % (b, n))
