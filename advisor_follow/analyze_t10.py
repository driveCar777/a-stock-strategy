# -*- coding: utf-8 -*-
"""投顾推荐票的 T-1~T-10 日线特征分析

目的：找出"涨了又跌还涨停"这类票的前期特征
"""
import sys, os, warnings
warnings.filterwarnings('ignore')
sys.path.insert(0, r'D:\DeepseekHarness\股票分析投资\.pylibs')
import pandas as pd, numpy as np

VALID = ('000', '001', '002', '003', '600', '601', '603', '605')


def build_features():
    p = pd.read_parquet(r'D:\A股历史日线2\2025.parquet')
    p['code'] = p['code'].astype(str).str.lower().str.replace('sz', '', regex=False).str.replace('sh', '', regex=False)
    p = p[p['code'].str[:3].isin(VALID)]
    p = p[~p['name'].astype(str).str.upper().str.contains('ST')]
    p['date'] = p['date'].astype(str)
    p = p.sort_values(['code', 'date']).reset_index(drop=True)
    g = p.groupby('code')
    # 前期特征（全部用 T-1 及更早）
    p['prev_close'] = g['day_c'].shift(1)
    p['r1'] = g['day_c'].pct_change().shift(1)
    p['r5'] = p['prev_close'] / g['day_c'].shift(6) - 1
    p['r10'] = p['prev_close'] / g['day_c'].shift(11) - 1
    p['vol5'] = g['vol'].transform(lambda s: s.shift(1).rolling(5, min_periods=3).mean())
    p['vr'] = g['vol'].shift(1) / p['vol5']
    p['amp'] = (p['day_h'] - p['day_l']) / p['day_c']
    p['amp5'] = g['amp'].transform(lambda s: s.shift(1).rolling(5, min_periods=3).mean())
    p['h20'] = g['day_h'].transform(lambda s: s.shift(1).rolling(20, min_periods=10).max())
    p['l20'] = g['day_l'].transform(lambda s: s.shift(1).rolling(20, min_periods=10).min())
    p['d_high'] = p['prev_close'] / p['h20'] - 1
    p['d_low'] = p['prev_close'] / p['l20'] - 1
    # 近10日涨停次数 / 上涨天数
    up = (g['day_c'].pct_change() > 0).astype(float)
    p['up_days10'] = up.transform(lambda s: s.shift(1).rolling(10, min_periods=5).sum())
    lim = (g['day_c'].pct_change() > 0.095).astype(float)
    p['lim10'] = lim.transform(lambda s: s.shift(1).rolling(10, min_periods=5).sum())
    # 结果
    p['nxt'] = g['t1030'].shift(-1)
    p['fwd'] = p['nxt'] / p['o930'] - 1
    p['day_ret'] = p['day_c'] / p['o930'] - 1
    # 当天是否涨停收盘
    p['day_limit'] = p['day_c'] >= p['prev_close'] * 1.099 - 1e-9
    return p


if __name__ == '__main__':
    p = build_features()
    recs = pd.read_csv(r'D:\DeepseekHarness\股票分析投资\wechat_recs.csv', encoding='utf-8-sig')
    rows = []
    for _, r in recs.iterrows():
        for c in str(r['codes']).split():
            rows.append((r['date'], c))
    kk = pd.DataFrame(rows, columns=['date', 'code']).drop_duplicates()
    d = kk.merge(p, on=['date', 'code'], how='inner')
    d = d.dropna(subset=['gap' if 'gap' in d else 'r1', 'fwd', 'prev_close', 'o930'])
    d['gap'] = d['o930'] / d['prev_close'] - 1
    print('投顾票可分析 %d 笔\n' % len(d))

    print('=== 当天结局分布 ===')
    print('  涨停收盘 %d 笔 (%.0f%%)' % (d.day_limit.sum(), 100 * d.day_limit.mean()))
    print('  当天涨幅>0 %d 笔   <0 %d 笔' % ((d.day_ret > 0).sum(), (d.day_ret < 0).sum()))
    print()

    feats = ['r1', 'r5', 'r10', 'vr', 'amp5', 'd_high', 'd_low', 'up_days10', 'lim10']
    print('=== 特征分三组对比（当天涨停 vs 当天收跌）===')
    print('%-12s %12s %12s %12s' % ('特征', '涨停组', '收跌组', '差异'))
    for f in feats:
        a = d[d.day_limit][f].mean()
        b = d[d.day_ret < -0.02][f].mean()
        if np.isfinite(a) and np.isfinite(b):
            print('%-12s %+11.4f %+11.4f %+11.4f' % (f, a, b, a - b))

    print('\n=== 各特征与次日收益的相关性 ===')
    for f in feats:
        x = d.dropna(subset=[f, 'fwd'])
        if len(x) < 50:
            continue
        c = np.corrcoef(x[f], x['fwd'])[0, 1]
        print('  %-12s 相关系数 %+.4f' % (f, c))

    print('\n=== 按特征分档看次日收益 ===')
    for f in ['r1', 'r5', 'vr', 'd_high', 'amp5', 'lim10']:
        x = d.dropna(subset=[f, 'fwd']).copy()
        if len(x) < 60:
            continue
        try:
            x['b'] = pd.qcut(x[f], 4, labels=False, duplicates='drop')
        except Exception:
            continue
        t = x.groupby('b').fwd.agg(['size', 'mean'])
        print('  %-10s ' % f + '  '.join('%d档%+.2f%%(%d)' % (i + 1, 100 * v, t['size'][i])
                                         for i, v in t['mean'].items()))
