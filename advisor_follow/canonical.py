# -*- coding: utf-8 -*-
"""唯一标准回测表 —— 之后所有讨论只用这一份

口径固定：
  样本 = wechat_recs.csv 全部推荐（2025 + 2026 所有投顾）
  买入 = 当日开盘价（o930）
  卖出 = 次一交易日 10:30（t1030 / c1030）
  剔除 = 开盘涨停（买不进）
  成本 = 0.25%/轮（5000 本金口径）
不做任何筛选、不做任何加权，就是原始分布。
"""
import sys, os, warnings
warnings.filterwarnings('ignore')
sys.path.insert(0, r'D:\DeepseekHarness\股票分析投资\.pylibs')
import pandas as pd, numpy as np

VALID = ('000', '001', '002', '003', '600', '601', '603', '605')
COST = 0.0025


def load_all():
    """统一加载 2025 + 2026，字段口径一致：date, code, prev_close, o, nxt, r1, d_high"""
    parts = []
    # 2025
    p = pd.read_parquet(r'D:\A股历史日线2\2025.parquet')
    p['code'] = p['code'].astype(str).str.lower().str.replace('sz', '', regex=False).str.replace('sh', '', regex=False)
    p = p[p['code'].str[:3].isin(VALID)]
    p = p[~p['name'].astype(str).str.upper().str.contains('ST')]
    p['date'] = p['date'].astype(str)
    p = p.sort_values(['code', 'date']).reset_index(drop=True)
    g = p.groupby('code')
    p['prev_close'] = g['day_c'].shift(1)
    p['nxt'] = g['t1030'].shift(-1)
    p['o'] = p['o930']
    parts.append(p[['date', 'code', 'prev_close', 'o', 'nxt', 'day_c', 'day_h']])
    # 2026
    q = pd.read_parquet(r'D:\DeepseekHarness\股票分析投资\panel_full.parquet')
    q['code'] = q['code'].astype(str).str.upper().str.replace('.SZ', '', regex=False).str.replace('.SH', '', regex=False).str.lower()
    q['date'] = q['date'].astype(str)
    q = q[q.code.str[:3].isin(VALID)]
    q = q.sort_values(['code', 'date']).reset_index(drop=True)
    g2 = q.groupby('code')
    if 'prev_close' not in q:
        q['prev_close'] = g2['day_c'].shift(1)
    q['nxt'] = g2['c1030'].shift(-1)
    q['o'] = q['o930']
    parts.append(q[['date', 'code', 'prev_close', 'o', 'nxt', 'day_c', 'day_h']])

    d = pd.concat(parts, ignore_index=True).sort_values(['code', 'date']).reset_index(drop=True)
    g3 = d.groupby('code')
    d['r1'] = g3['day_c'].pct_change().shift(1)
    d['h20'] = g3['day_h'].transform(lambda s: s.shift(1).rolling(20, min_periods=10).max())
    d['d_high'] = d['prev_close'] / d['h20'] - 1
    d = d.dropna(subset=['prev_close', 'o', 'nxt', 'r1'])
    d = d[(d.prev_close > 0) & (d.o > 0)]
    d['gap'] = d.o / d.prev_close - 1
    d['fwd'] = d.nxt / d.o - 1
    d['lim_up_open'] = d.o >= d.prev_close * 1.099 - 1e-9
    return d


if __name__ == '__main__':
    p = load_all()
    recs = pd.read_csv(r'D:\DeepseekHarness\股票分析投资\wechat_recs.csv', encoding='utf-8-sig')
    recs['sender'] = recs['sender'].fillna('未知')
    rows = [(r['date'], c, r['sender']) for _, r in recs.iterrows() for c in str(r['codes']).split()]
    kk = pd.DataFrame(rows, columns=['date', 'code', 'sender']).drop_duplicates()
    kk['code'] = kk.code.astype(str).str.lower()
    d = kk.merge(p, on=['date', 'code'], how='inner')
    n_all = len(d)
    d = d[~d.lim_up_open]
    print('推荐总共 %d 个股票-日，剔除开盘涨停 %d 个，可交易 %d 个\n'
          % (n_all, n_all - len(d), len(d)))
    print('日期范围 %s ~ %s\n' % (d.date.min(), d.date.max()))

    d['gb'] = pd.cut(d.gap, [-0.30, -0.03, 0.0, 0.05, 0.09, 0.30],
                     labels=['低开<-3%', '低开-3~0%', '0~5%', '5~9%', '>9%'])
    print('=' * 96)
    print('【标准表 1】全部投顾合计')
    print('=' * 96)
    t = d.groupby('gb', observed=True).fwd.agg(['size', 'mean'])
    t['净收益'] = t['mean'] - COST
    t['胜率'] = d.groupby('gb', observed=True).fwd.apply(lambda s: (s > 0).mean())
    print((t.assign(mean=lambda x: 100 * x['mean'], 净收益=lambda x: 100 * x['净收益'], 胜率=lambda x: 100 * x['胜率'])
           .round(2).rename(columns={'size': '笔数', 'mean': '毛收益%'})).to_string())
    print('  合计 %d 笔  毛 %+.2f%%  净 %+.2f%%  胜率 %.1f%%'
          % (len(d), 100 * d.fwd.mean(), 100 * (d.fwd.mean() - COST), 100 * (d.fwd > 0).mean()))

    print()
    print('=' * 96)
    print('【标准表 2】按投顾 × 跳空分档（毛收益% / 笔数）')
    print('=' * 96)
    piv = d.pivot_table(index='sender', columns='gb', values='fwd', aggfunc=['mean', 'size'], observed=True)
    senders = sorted(d.sender.unique())
    print('%-24s %-14s %-14s %-14s %-14s %-14s' % ('投顾', '低开<-3%', '低开-3~0%', '0~5%', '5~9%', '>9%'))
    for s in senders:
        cells = []
        for b in ['低开<-3%', '低开-3~0%', '0~5%', '5~9%', '>9%']:
            try:
                m = piv[('mean', b)][s]
                n = piv[('size', b)][s]
                cells.append('%+.2f%%(%d)' % (100 * m, n) if pd.notna(m) else '—')
            except Exception:
                cells.append('—')
        print('%-24s %-14s %-14s %-14s %-14s %-14s' % (s[:22], *cells))

    print()
    print('=' * 96)
    print('【标准表 3】各投顾合计')
    print('=' * 96)
    for s in senders:
        x = d[d.sender == s]
        print('%-24s %3d笔  毛 %+7.3f%%  净 %+7.3f%%  胜率 %.1f%%'
              % (s[:22], len(x), 100 * x.fwd.mean(), 100 * (x.fwd.mean() - COST), 100 * (x.fwd > 0).mean()))

    d.to_csv(r'D:\DeepseekHarness\股票分析投资\canonical_trades.csv', index=False, encoding='utf-8-sig')
    print('\n已保存逐笔明细: canonical_trades.csv')
