# -*- coding: utf-8 -*-
"""验证规则：跳空>5% 才买 —— 跨 2025-2026 全样本"""
import sys, os, warnings
warnings.filterwarnings('ignore')
sys.path.insert(0, r'D:\DeepseekHarness\股票分析投资\.pylibs')
import pandas as pd, numpy as np

VALID = ('000','001','002','003','600','601','603','605')
WS = r'D:\DeepseekHarness\股票分析投资'


def norm(c):
    c = str(c).upper().strip()
    c = c.replace('.SZ','').replace('.SH','').replace('.BJ','')
    c = c.lower()
    for p in ('sz','sh','bj'):
        if c.startswith(p):
            c = c[2:]
    return c


def load_2025():
    p = pd.read_parquet(r'D:\A股历史日线2\2025.parquet')
    p['code'] = p['code'].map(norm)
    p = p[p['code'].str[:3].isin(VALID)]
    p = p[~p['name'].astype(str).str.upper().str.contains('ST')]
    p['date'] = p['date'].astype(str)
    p = p.sort_values(['code','date']).reset_index(drop=True)
    p['prev_close'] = p.groupby('code')['day_c'].shift(1)
    p['nxt'] = p.groupby('code')['t1030'].shift(-1)
    p['o'] = p['o930']
    return p[['date','code','prev_close','o','nxt']]


def load_2026():
    f = os.path.join(WS, 'panel_full.parquet')
    p = pd.read_parquet(f)
    p['code'] = p['code'].map(norm)
    p['date'] = p['date'].astype(str)
    p = p[p['code'].str[:3].isin(VALID)]
    if 'name' in p:
        p = p[~p['name'].astype(str).str.upper().str.contains('ST')]
    p = p.sort_values(['code','date']).reset_index(drop=True)
    g = p.groupby('code')
    if 'prev_close' not in p:
        p['prev_close'] = g['day_c'].shift(1)
    p['nxt'] = g['c1030'].shift(-1)
    p['o'] = p['o930']
    return p[['date','code','prev_close','o','nxt']]


if __name__ == '__main__':
    parts = []
    try:
        a = load_2025(); parts.append(a); print('2025:', len(a), '行')
    except Exception as e:
        print('2025 失败', e)
    try:
        b = load_2026(); parts.append(b); print('2026:', len(b), '行')
    except Exception as e:
        print('2026 失败', e)
    p = pd.concat(parts, ignore_index=True)
    p = p.dropna(subset=['prev_close','o','nxt'])
    p = p[(p.prev_close > 0) & (p.o > 0)]
    p['gap'] = p.o/p.prev_close - 1
    p['ret'] = p.nxt/p.o - 1
    print('合计可算样本 %d，日期 %s ~ %s\n' % (len(p), p.date.min(), p.date.max()))

    recs = pd.read_csv(os.path.join(WS, 'wechat_recs.csv'), encoding='utf-8-sig')
    recs['date'] = recs.date.astype(str)
    codes = set(p.code)
    rows = []
    for _, r in recs.iterrows():
        for c in str(r['codes']).split():
            if c in codes:
                rows.append((r['date'], c))
    kk = pd.DataFrame(rows, columns=['date','code']).drop_duplicates()
    d = kk.merge(p, on=['date','code'], how='inner')
    print('推荐票可回测 %d 个股票-日\n' % len(d))

    print('=== 规则检验：跳空>5% 才买，次日10:30卖 ===')
    for name, m in [('全部买', d.gap.notna()),
                    ('只买跳空>5%', d.gap > 0.05),
                    ('只买跳空>3%', d.gap > 0.03),
                    ('跳空≤1%', d.gap <= 0.01),
                    ('跳空1~5%(应放弃)', (d.gap > 0.01) & (d.gap <= 0.05))]:
        s = d[m]
        if len(s) < 5:
            print('  %-22s 样本不足' % name); continue
        print('  %-22s %5d笔  毛 %+.3f%%  净 %+.3f%%  胜率 %.1f%%'
              % (name, len(s), 100*s.ret.mean(), 100*s.ret.mean()-0.25, 100*(s.ret>0).mean()))

    print('\n=== 分年 ===')
    d['y'] = d.date.str[:4]
    for y in sorted(d.y.unique()):
        s = d[(d.y == y) & (d.gap > 0.05)]
        a = d[d.y == y]
        if len(s) < 3:
            print('  %s  跳空>5%%: %d笔 样本不足；全部: %d笔 毛 %+.3f%%' % (y, len(s), len(a), 100*a.ret.mean())); continue
        print('  %s  跳空>5%%: %4d笔 毛 %+.3f%% 净 %+.3f%% 胜率 %.1f%%  |  全部: %4d笔 毛 %+.3f%%'
              % (y, len(s), 100*s.ret.mean(), 100*s.ret.mean()-0.25, 100*(s.ret>0).mean(),
                 len(a), 100*a.ret.mean()))

    print('\n=== 跳空分档（推荐票） ===')
    d['gb'] = pd.cut(d.gap, [-0.3,0,0.01,0.03,0.05,0.09,0.3])
    r = d.groupby('gb', observed=True).apply(lambda x: pd.Series({
        'n': len(x), '毛收益%': round(100*x.ret.mean(),2), '胜率%': round(100*(x.ret>0).mean(),1)}))
    print(r.to_string())
