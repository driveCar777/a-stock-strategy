# -*- coding: utf-8 -*-
"""分析投顾推荐票的盘中路径：高开多少？什么时候回落？哪里是最佳买点？"""
import sys, warnings
warnings.filterwarnings('ignore')
sys.path.insert(0, r'D:\DeepseekHarness\股票分析投资\.pylibs')
import pandas as pd, numpy as np

VALID = ('000','001','002','003','600','601','603','605')
MIN_ORDER = ['t0930','t0931','t0932','t0933','t0934','t0935','t0936','t0937','t0938','t0939',
             't0940','t0941','t0942','t0943','t0944','t0945','t1000','t1030']
LBL = ['09:30','09:31','09:32','09:33','09:34','09:35','09:36','09:37','09:38','09:39',
       '09:40','09:41','09:42','09:43','09:44','09:45','10:00','10:30']


def load():
    p = pd.read_parquet(r'D:\A股历史日线2\2025.parquet')
    p['code'] = p['code'].astype(str).str.lower().str.replace('sz','',regex=False).str.replace('sh','',regex=False)
    p = p[p['code'].str[:3].isin(VALID)]
    p = p[~p['name'].astype(str).str.upper().str.contains('ST')]
    p['date'] = p['date'].astype(str)
    p = p.sort_values(['code','date']).reset_index(drop=True)
    g = p.groupby('code')
    p['prev_close'] = g['day_c'].shift(1)
    p['nxt1030'] = g['t1030'].shift(-1)
    return p


if __name__ == '__main__':
    p = load()
    recs = pd.read_csv(r'D:\DeepseekHarness\股票分析投资\wechat_recs.csv', encoding='utf-8-sig')
    recs['send_time'] = pd.to_datetime(recs['send_time'])
    recs = recs[recs.date.between('2025-02-14','2025-12-31')]
    idx = p.set_index(['date','code'])

    rows = []
    for _, r in recs.iterrows():
        d = r['date']
        for code in str(r['codes']).split():
            try:
                row = idx.loc[(d, code)]
            except KeyError:
                continue
            if isinstance(row, pd.DataFrame): row = row.iloc[0]
            pc = row['prev_close']
            if not np.isfinite(pc):
                continue
            o = row.get('o930')
            if not np.isfinite(o):
                continue
            px = np.array([row.get(c, np.nan) for c in MIN_ORDER], dtype=float)
            if not np.isfinite(px).any():
                continue
            path = px / o - 1                       # 相对开盘价的涨跌
            rows.append(dict(date=d, code=code, send=r['send_time'], pc=pc, o=o,
                             gap=o/pc - 1, nxt=row['nxt1030'],
                             **{'p%d' % i: v for i, v in enumerate(path)}))
    df = pd.DataFrame(rows)
    print('样本 %d 个股票-日\n' % len(df))

    # 1) 高开分布
    print('=== 1. 开盘跳空分布 ===')
    bins = [-0.2, -0.03, -0.01, 0, 0.01, 0.03, 0.05, 0.09, 0.2]
    df['gapbin'] = pd.cut(df.gap, bins)
    g = df.groupby('gapbin', observed=True).agg(n=('code','size'), gap=('gap','mean'))
    g['占比'] = (100*g.n/len(df)).round(1)
    g['gap'] = (100*g.gap).round(2)
    print(g.to_string())
    print('\n高开>3%% 占比 %.1f%%，高开>5%% 占比 %.1f%%\n'
          % (100*(df.gap>0.03).mean(), 100*(df.gap>0.05).mean()))

    # 2) 开盘后价格路径（相对开盘）
    print('=== 2. 开盘后每分钟相对开盘价的平均涨跌 ===')
    for i, lab in enumerate(LBL):
        col = 'p%d' % i
        v = df[col].dropna()
        print('  %s  %+.3f%%  (低于开盘的比例 %.0f%%)'
              % (lab, 100*v.mean(), 100*(v < 0).mean()))

    # 3) 当天最低点出现在什么时候
    print('\n=== 3. 最低点出现在哪一分钟 ===')
    lows = df[['p%d'%i for i in range(len(LBL))]]
    df['low_min_idx'] = lows.idxmin(axis=1).str[1:].astype(int)
    df['low_pct'] = lows.min(axis=1)
    vc = df.low_min_idx.value_counts().sort_index()
    for i, c in vc.items():
        print('  %s  %3d 次 (%.1f%%)' % (LBL[i], c, 100*c/len(df)))

    # 4) 因果买入规则：等待从开盘回落 X% 才买
    print('\n=== 4. 买入规则对比（全部因果，不使用未来数据）===')
    def eval_rule(name, entry_price_fn):
        ok = entry_price_fn(df)
        r = df.nxt_1030 = df['nxt']
        ret1 = df.nxt / ok - 1
        m = ret1.notna() & ok.notna()
        print('  %-28s %4d笔  次日10:30 %+.3f%%  胜率 %.1f%%'
              % (name, m.sum(), 100*ret1[m].mean(), 100*(ret1[m] > 0).mean()))

    df['nxt'] = df['nxt']
    eval_rule('开盘买（基准）', lambda x: x.o)
    for i, lab in enumerate(LBL):
        eval_rule('%s 买' % lab, lambda x, i=i: x['p%d'%i]*x.o)

    # 回落型：开盘后首次跌破 -X% 就买，否则不买
    print()
    for X in [0.01, 0.02, 0.03, 0.04]:
        buy = pd.Series(np.nan, index=df.index)
        for i in range(len(LBL)):
            hit = df['p%d'%i] <= -X
            buy = buy.where(buy.notna(), np.where(hit, df['p%d'%i]*df.o, np.nan))
        ret = df.nxt / buy - 1
        m = ret.notna() & buy.notna()
        print('  %-28s %4d笔  次日10:30 %+.3f%%  胜率 %.1f%%'
              % ('回落%d%%才买' % (X*100), m.sum(), 100*ret[m].mean(), 100*(ret[m] > 0).mean()))

    # 5) 高开幅度分组后的表现
    print('\n=== 5. 按高开幅度分组，各固定时点买入的次日收益 ===')
    for lab, col in [('开盘买','p0'), ('09:35买','p5'), ('09:45买','p15'), ('10:30买','p17')]:
        g = df.groupby('gapbin', observed=True).apply(
            lambda x: pd.Series({'n': len(x),
                                 'ret': 100*(x.nxt/(x[col]*x.o)-1).mean()}))
        print('  %s: %s' % (lab, '  '.join('%s→%+.2f%%(n%d)' % (str(k), v['ret'], v['n'])
                                            for k, v in g.iterrows())))
