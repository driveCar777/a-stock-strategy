# -*- coding: utf-8 -*-
"""竞价策略参数遍历：量比阈值 × 跳空阈值，并做 2025/2026 双年稳定性检验"""
import sys, warnings
warnings.filterwarnings('ignore')
sys.path.insert(0, r'D:\DeepseekHarness\股票分析投资\.pylibs')
sys.path.insert(0, r'D:\DeepseekHarness\股票分析投资')
import pandas as pd, numpy as np
import validate_rule as V


def build():
    p = pd.concat([V.load_2025(), V.load_2026()], ignore_index=True).dropna(subset=['prev_close', 'o', 'nxt'])
    p = p[(p.prev_close > 0) & (p.o > 0)]
    p['gap'] = p.o / p.prev_close - 1
    p['ret'] = p.nxt / p.o - 1
    a = pd.read_parquet(r'E:\A股数据\auction_open\2025.parquet')
    a['code'] = a.ts_code.str[:6]
    a['date'] = a.trade_date.astype(str)
    a['date'] = a.date.str[:4] + '-' + a.date.str[4:6] + '-' + a.date.str[6:8]
    a = a.sort_values(['code', 'date']).reset_index(drop=True)
    g = a.groupby('code')
    a['av5'] = g['vol'].transform(lambda s: s.shift(1).rolling(5, min_periods=3).mean())
    a['avr'] = a['vol'] / a['av5']
    recs = pd.read_csv(r'D:\DeepseekHarness\股票分析投资\wechat_recs.csv', encoding='utf-8-sig')
    rows = []
    for _, r in recs.iterrows():
        for c in str(r['codes']).split():
            rows.append((r['date'], c))
    kk = pd.DataFrame(rows, columns=['date', 'code']).drop_duplicates()
    d = kk.merge(p, on=['date', 'code']).merge(a[['date', 'code', 'avr']], on=['date', 'code'], how='left')
    d = d[d.gap <= 0.09].dropna(subset=['avr'])
    d['y'] = d.date.str[:4]
    return d


if __name__ == '__main__':
    d = build()
    print('样本 %d 笔（2025: %d, 2026: %d）\n' % (len(d), (d.y == '2025').sum(), (d.y == '2026').sum()))

    VR = [0.5, 0.75, 1.0, 1.5, 2.0, 99]
    GAP = [-0.03, -0.01, 0.0, 0.01, 0.02]
    print('=== 参数矩阵：量比阈值 × 跳空阈值 → 均笔毛收益 / 笔数 / 胜率 ===')
    print('%-10s' % '', end='')
    for gt in GAP:
        print('%-20s' % ('跳空≤%+.0f%%' % (100 * gt)), end='')
    print()
    for vt in VR:
        print('量比<%-5.2f' % vt if vt < 99 else '不限量比 ', end='')
        for gt in GAP:
            s = d[(d.avr < vt) & (d.gap <= gt)]
            if len(s) < 8:
                print('%-20s' % '样本不足', end='')
            else:
                print('%-20s' % ('%+.2f%% /%d/%2.0f%%' % (100 * s.ret.mean(), len(s), 100 * (s.ret > 0).mean())), end='')
        print()

    print('\n=== 最优组合的年度稳定性 ===')
    combos = []
    for vt in VR:
        for gt in GAP:
            s = d[(d.avr < vt) & (d.gap <= gt)]
            if len(s) >= 20:
                combos.append((vt, gt, len(s), s.ret.mean(), (s.ret > 0).mean()))
    combos.sort(key=lambda x: -x[3])
    print('%-8s %-10s %6s %10s %8s %10s %10s' % ('量比<', '跳空≤', '笔数', '均笔', '胜率', '2025均笔', '2026均笔'))
    for vt, gt, n, mean, win in combos[:8]:
        s = d[(d.avr < vt) & (d.gap <= gt)]
        a = s[s.y == '2025'].ret.mean()
        b = s[s.y == '2026'].ret.mean()
        print('%-8.2f %-10.3f %6d %+9.2f%% %7.1f%% %+9.2f%% %+9.2f%%'
              % (vt, gt, n, 100 * mean, 100 * win,
                 100 * a if np.isfinite(a) else float('nan'),
                 100 * b if np.isfinite(b) else float('nan')))

    print('\n=== 基准对照 ===')
    print('  全部推荐票          %4d笔 %+.2f%% 胜率%.1f%%' % (len(d), 100 * d.ret.mean(), 100 * (d.ret > 0).mean()))
    s = d[d.gap > 0.05]
    print('  仅跳空>5%%          %4d笔 %+.2f%% 胜率%.1f%%' % (len(s), 100 * s.ret.mean(), 100 * (s.ret > 0).mean()))
    s = d[(d.avr < 1) & (d.gap <= 0.01)]
    print('  量比<1 且 跳空≤1%%   %4d笔 %+.2f%% 胜率%.1f%%' % (len(s), 100 * s.ret.mean(), 100 * (s.ret > 0).mean()))
