# -*- coding: utf-8 -*-
r"""phase2e 阶段6 补充审计（只读，不修改阶段6原始成果）

重点核查：
  H1 「最大连续亏损 265 笔」是否严格按真实交易时间顺序计算
     —— 检查原脚本是否按收益排序后计算（若是则为假连续）
  H2 按真实时间顺序重算最大连续亏损
  H3 Top 5% 收益集中度的计算口径与评价对象
  H4 交易日 Cluster Bootstrap 的计算口径与评价对象
  H5 两种统计评价对象的区别澄清
"""
import os
import sys

WS = r'D:\DeepseekHarness\股票分析投资'
sys.path.insert(0, WS)
sys.path.insert(0, os.path.join(WS, '.pylibs'))
sys.path.insert(0, r'C:\Users\Phoenix\.pylibs')
import pandas as pd
import numpy as np

BT6 = os.path.join(WS, 'research', 'phase2e', 'backtest', 'phase6')
WF = os.path.join(WS, 'research', 'phase2e', 'backtest', 'phase2e_walkforward.py')

print('=' * 84)
print('阶段6 补充审计（只读）')
print('=' * 84)

# ============ H1: 原脚本计算方式核查 ============
print('\n[H1] 原脚本连续亏损计算方式核查')
src = open(WF, encoding='utf-8').read()

# 定位连续亏损计算段
seg_start = src.find('最大连续亏损')
seg = src[max(0, seg_start - 900):seg_start + 200]
print('  原脚本相关代码片段:')
for ln in seg.splitlines():
    if any(k in ln for k in ('sort_values', 'losses', 'mx =', 'cur =',
                             '最大连续亏损', 'r = tr')):
        print('    %s' % ln.rstrip())

# 判断 r 是否被排序
has_sort = 'sort_values(ascending=False)' in seg
sort_idx = seg.find('sort_values(ascending=False)')
loss_idx = seg.find('losses = (r < 0)')
print('\n  判定: r 先按收益降序排序 = %s' % has_sort)
print('  排序位置=%d, 连续亏损计算位置=%d' % (sort_idx, loss_idx))
print('  => %s' % ('⚠️ 连续亏损基于「按收益排序后」的序列，非时间顺序！'
                  if has_sort and sort_idx < loss_idx else '按时间顺序'))

# ============ 载入 OOS 数据 ============
o = pd.read_csv(os.path.join(BT6, 'phase6_oos_trades.csv'),
                encoding='utf-8-sig', dtype={'stock_code': str,
                                             'target_trade_date': str})
tr = o[o['exit_strategy'] == 'trailing'].copy()
tr['gross'] = pd.to_numeric(tr['gross'], errors='coerce')
tr = tr.dropna(subset=['gross'])
print('\n  OOS trailing 有效记录: %d' % len(tr))
print('  日期范围: %s ~ %s' % (tr['target_trade_date'].min(),
                                tr['target_trade_date'].max()))

# ============ H2: 按真实时间顺序重算 ============
print('\n[H2] 按真实交易时间顺序重算最大连续亏损')

# 排序键：交易日 -> 成交时间(signal_time) -> 股票代码
tr['sort_time'] = tr['target_trade_date'].astype(str) + ' ' + \
    tr['signal_time'].astype(str).fillna('00:00')
tr_sorted = tr.sort_values(['sort_time', 'stock_code']).reset_index(drop=True)

def max_consec(flags):
    mx = cur = 0
    start_best = end_best = start_cur = 0
    for i, v in enumerate(flags):
        if v:
            if cur == 0:
                start_cur = i
            cur += 1
            if cur > mx:
                mx = cur
                start_best, end_best = start_cur, i
        else:
            cur = 0
    return mx, start_best, end_best

flag_sorted = (tr_sorted['gross'] < 0).astype(int).values
mx_time, s0, e0 = max_consec(flag_sorted)
print('  ① 按 (交易日, 成交时间, 股票代码) 逐笔时间顺序:')
print('     最大连续亏损 = %d 笔' % mx_time)
if mx_time > 0:
    st, en = tr_sorted.iloc[s0], tr_sorted.iloc[e0]
    print('     区间: %s %s (%s) ~ %s %s (%s)'
          % (st['target_trade_date'], st['signal_time'], st['stock_code'],
             en['target_trade_date'], en['signal_time'], en['stock_code']))

# ② 按交易日起始顺序（同日内按 original index，模拟真实到达顺序）
tr_orig = tr.reset_index(drop=True)
tr_orig['sort_time'] = tr_orig['target_trade_date'].astype(str) + ' ' + \
    tr_orig['signal_time'].astype(str).fillna('00:00')
tr_orig = tr_orig.sort_values('sort_time', kind='stable').reset_index(drop=True)
mx2, s2, e2 = max_consec((tr_orig['gross'] < 0).astype(int).values)
print('  ② 按成交时间稳定排序（同刻保持原索引顺序）:')
print('     最大连续亏损 = %d 笔' % mx2)

# ③ 按模型分组内的时间顺序（每个模型独立）
print('  ③ 按模型分组，组内按时间顺序:')
for m, g in tr.groupby('model'):
    g = g.copy()
    g['sort_time'] = g['target_trade_date'].astype(str) + ' ' + \
        g['signal_time'].astype(str).fillna('00:00')
    g = g.sort_values('sort_time').reset_index(drop=True)
    mxm, _, _ = max_consec((g['gross'] < 0).astype(int).values)
    print('     %-12s 最大连续亏损 = %d 笔 (n=%d)' % (m, mxm, len(g)))

# ④ 按交易日层面：连续亏损「日」
print('  ④ 按交易日聚合（日为单位的连续亏损日数）:')
daily = tr.groupby('target_trade_date')['gross'].mean().sort_index()
flag_day = (daily < 0).astype(int).values
mxd, sd, ed = max_consec(flag_day)
print('     最大连续亏损交易日 = %d 天' % mxd)
if mxd > 0:
    print('     区间: %s ~ %s'
          % (daily.index[sd], daily.index[ed]))

# ⑤ 原脚本（收益排序后）的 265
tr_sorteddesc = tr.sort_values('gross', ascending=False).reset_index(drop=True)
mx3, _, _ = max_consec((tr_sorteddesc['gross'] < 0).astype(int).values)
n_loss = int((tr['gross'] < 0).sum())
print('\n  ⑤ 原脚本方式（按收益降序排序后）:')
print('     最大连续亏损 = %d 笔' % mx3)
print('     亏损总笔数   = %d 笔' % n_loss)
print('     => %s' % ('确认：265 等于亏损总笔数，是「按收益排序」造成的假连续'
                       if mx3 == n_loss else '与亏损总数不同'))

# ============ H3: Top5% 口径 ============
print('\n[H3] Top 5% 收益集中度口径')
g = tr['gross'].astype(float).values
sdesc = np.sort(g)[::-1]
tot = sdesc.sum()
for p in (0.01, 0.05, 0.10):
    k = max(1, int(round(len(g) * p)))
    print('  Top %.0f%% = %d 笔，收益和 %+.2f%%，占总收益 %.0f%%'
          % (100 * p, k, 100 * sdesc[:k].sum(),
             100 * sdesc[:k].sum() / tot if tot else 0))
print('  评价对象: 「单笔交易收益率」的分布（等权，每笔 1 单位）')
print('  不是: 账户净值贡献（未考虑仓位大小/资金占用/复利）')
print('  总收益 %.1f%% 是各笔收益率简单相加（百分比点），不是复利净值'
      % (100 * tot))

# ============ H4: Cluster Bootstrap 口径 ============
print('\n[H4] 交易日 Cluster Bootstrap 口径')
day_mean = tr.groupby('target_trade_date')['gross'].mean().dropna()
print('  每日先计算「当日所有 trailing 交易收益率的等权均值」')
print('  再对「日均值序列」做 2000 次有放回重抽样')
print('  有效交易日数: %d' % len(day_mean))
print('  日均值序列: 均值%+.2f%% 中位%+.2f%%'
      % (100 * day_mean.mean(), 100 * day_mean.median()))
rng = np.random.default_rng(20261211)
arr = day_mean.values
boot = np.array([arr[rng.integers(0, len(arr), len(arr))].mean()
                 for _ in range(2000)])
print('  Bootstrap 95%% CI: [%+.2f%%, %+.2f%%]'
      % (100 * np.percentile(boot, 2.5), 100 * np.percentile(boot, 97.5)))
print('  评价对象: 「日均单笔收益率」的不确定性')
print('  不是: 「账户总收益率」或「策略年化收益」')

# ============ H5: 两种统计评价对象对比 ============
print('\n[H5] 两种统计的评价对象对比')
print('''
  ┌────────────────────┬──────────────────────────┬──────────────────────────┐
  │ 统计               │ 评价对象                 │ 回答的问题               │
  ├────────────────────┼──────────────────────────┼──────────────────────────┤
  │ Top5% 集中度       │ 单笔交易收益率分布       │ 收益是否依赖少数大赢家   │
  │                    │ （等权，不考虑仓位）     │                          │
  ├────────────────────┼──────────────────────────┼──────────────────────────┤
  │ 日 Cluster CI      │ 每个交易日等权平均的     │ 日均单笔收益是否显著>0   │
  │                    │ 「单笔收益率」的均值     │                          │
  └────────────────────┴──────────────────────────┴──────────────────────────┘

  两者都不是「账户净值」口径。
  若要做账户级结论，需要额外引入：
    - 仓位大小（每笔投入金额）
    - 资金占用与并发交易上限
    - 复利与净值曲线
    - 5000 元账户约束
''')

# ============ 保存 ============
rows = [
    dict(metric='原脚本最大连续亏损(收益排序后)',
         value=mx3, note='假连续：等于亏损总笔数'),
    dict(metric='按时间顺序最大连续亏损(笔)',
         value=mx_time, note='严格按 交易日+成交时间+代码 排序'),
    dict(metric='按时间顺序最大连续亏损(日)',
         value=mxd, note='按交易日聚合'),
    dict(metric='亏损总笔数', value=n_loss, note=''),
    dict(metric='总笔数', value=len(tr), note=''),
    dict(metric='有效交易日数', value=len(day_mean), note=''),
]
out = pd.DataFrame(rows)
p = os.path.join(BT6, 'phase6_supplement_audit.csv')
out.to_csv(p, index=False, encoding='utf-8-sig')
print('\n  已保存: %s' % p)
