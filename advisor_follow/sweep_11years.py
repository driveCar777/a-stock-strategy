# -*- coding: utf-8 -*-
"""11 年全市场参数遍历：2015-2025，竞价量比 × 跳空

逐年加载、累加统计，避免内存爆掉。
"""
import sys, os, warnings
warnings.filterwarnings('ignore')
sys.path.insert(0, r'D:\DeepseekHarness\股票分析投资\.pylibs')
import pandas as pd, numpy as np

VALID = ('000', '001', '002', '003', '600', '601', '603', '605')
YEARS = list(range(2015, 2026))
VRT = [0.5, 1.0, 1.5, 2.0, 3.0, 99.0]
GAPT = [-0.03, -0.01, 0.0, 0.01, 0.02, 0.05, 99.0]


def year_data(y):
    p = pd.read_parquet(r'D:\A股历史日线\%d.parquet' % y)
    p['code'] = p['code'].astype(str).str.lower().str.replace('sz', '', regex=False).str.replace('sh', '', regex=False)
    p = p[p['code'].str[:3].isin(VALID)]
    p['date'] = p['date'].astype(str)
    p = p.sort_values(['code', 'date']).reset_index(drop=True)
    g = p.groupby('code')
    p['prev_close'] = g['day_c'].shift(1)
    p['nxt'] = g['c1030'].shift(-1)
    p['vol5'] = g['vol'].transform(lambda s: s.shift(1).rolling(5, min_periods=3).mean())
    p = p.dropna(subset=['prev_close', 'o930', 'nxt', 'vol5'])
    p = p[(p.prev_close > 0) & (p.o930 > 0) & (p.vol5 > 0)]
    p['gap'] = p.o930 / p.prev_close - 1
    p['ret'] = p.nxt / p.o930 - 1
    a = pd.read_parquet(r'E:\A股数据\auction_open\%d.parquet' % y)
    a['code'] = a.ts_code.str[:6]
    a['date'] = a.trade_date.astype(str)
    a['date'] = a.date.str[:4] + '-' + a.date.str[4:6] + '-' + a.date.str[6:8]
    a = a[['date', 'code', 'vol', 'high', 'low', 'close']]
    d = p[['date', 'code', 'gap', 'ret', 'vol5']].merge(a, on=['date', 'code'], how='inner')
    d['vr'] = d.vol / d.vol5
    return d


if __name__ == '__main__':
    cells = {}   # (vi, gi) -> [n, sum_ret, sum_win]
    yearly = {}  # y -> (n, sum_ret, cells dict)
    base = {}
    for y in YEARS:
        f1 = r'D:\A股历史日线\%d.parquet' % y
        f2 = r'E:\A股数据\auction_open\%d.parquet' % y
        if not (os.path.exists(f1) and os.path.exists(f2)):
            print('%d 缺数据' % y, flush=True); continue
        d = year_data(y)
        base[y] = (len(d), d.ret.mean(), (d.ret > 0).mean())
        yc = {}
        for vi, vt in enumerate(VRT):
            m1 = d.vr < vt
            for gi, gt in enumerate(GAPT):
                s = d[m1 & (d.gap <= gt)]
                if len(s) == 0:
                    continue
                key = (vi, gi)
                cur = cells.get(key, [0, 0.0, 0])
                cur[0] += len(s); cur[1] += s.ret.sum(); cur[2] += (s.ret > 0).sum()
                cells[key] = cur
                yc[key] = [len(s), s.ret.sum()]
        yearly[y] = yc
        print('%d: %7d 行  基准 %+.3f%%' % (y, len(d), 100 * d.ret.mean()), flush=True)
        del d

    tot_n = sum(v[0] for v in base.values())
    tot_r = sum(v[0] * v[1] for v in base.values())
    print('\n合计 %d 行，总基准 %+.3f%%\n' % (tot_n, 100 * tot_r / tot_n))

    print('=== 全 11 年合并：量比阈值 × 跳空阈值（均笔毛收益 / 笔数）===')
    print('%-10s' % '', end='')
    for gt in GAPT:
        print('%-16s' % ('跳空≤%+.0f%%' % (100 * gt) if gt < 90 else '不限跳空'), end='')
    print()
    for vi, vt in enumerate(VRT):
        print('量比<%-5.2f' % vt if vt < 90 else '不限量比 ', end='')
        for gi, gt in enumerate(GAPT):
            c = cells.get((vi, gi))
            if not c or c[0] < 5000:
                print('%-16s' % ('不足%d' % (c[0] if c else 0)), end='')
            else:
                print('%-16s' % ('%+.3f%%/%dk' % (100 * c[1] / c[0], c[0] // 1000)), end='')
        print()

    print('\n=== 最佳组合的逐年稳定性 ===')
    ranked = [(k, v[1] / v[0], v[0]) for k, v in cells.items() if v[0] >= 50000]
    ranked.sort(key=lambda x: -x[1])
    print('%-10s %-12s %8s %9s %8s  %s' % ('量比<', '跳空≤', '笔数', '均笔', '胜率', '各年'))
    for (vi, gi), mean, n in ranked[:10]:
        ys = []
        for y in YEARS:
            c = yearly.get(y, {}).get((vi, gi))
            ys.append('%+.2f' % (100 * c[1] / c[0]) if c and c[0] >= 500 else ' -- ')
        print('%-10.2f %-12s %8d %+8.3f%% %7.1f%%  %s'
              % (VRT[vi], ('≤%+.0f%%' % (100 * GAPT[gi])) if GAPT[gi] < 90 else '不限',
                 n, 100 * mean,
                 100 * cells[(vi, gi)][2] / n, ' '.join(ys)))
