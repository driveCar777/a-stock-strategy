# -*- coding: utf-8 -*-
"""新规则复利回测：5000 本金，低开优先 + 昨日跌加分

买入：开盘价（消息盘前到）或到达价
卖出：次一交易日 10:30
"""
import sys, warnings
warnings.filterwarnings('ignore')
sys.path.insert(0, r'D:\DeepseekHarness\股票分析投资\.pylibs')
sys.path.insert(0, r'D:\DeepseekHarness\股票分析投资')
import pandas as pd, numpy as np
import analyze_t10 as T

CAP0 = 5000.0
MIN_COMM = 5.0
VALID = ('000', '001', '002', '003', '600', '601', '603', '605')


def build():
    p = T.build_features()
    recs = pd.read_csv(r'D:\DeepseekHarness\股票分析投资\wechat_recs.csv', encoding='utf-8-sig')
    rows = [(r['date'], c) for _, r in recs.iterrows() for c in str(r['codes']).split()]
    kk = pd.DataFrame(rows, columns=['date', 'code']).drop_duplicates()
    d = kk.merge(p, on=['date', 'code'], how='inner')
    d = d.dropna(subset=['prev_close', 'o930', 'nxt', 'r1', 'd_high'])
    d['gap'] = d.o930 / d.prev_close - 1
    d = d[(d.prev_close > 0) & (d.o930 > 0)]
    # 剔除开盘涨停（买不进）
    d = d[d.o930 < d.prev_close * 1.099 - 1e-9]
    return d


def grade(gap, r1, dhigh):
    """A+ 最优 / A 可买 / 放弃"""
    if gap is None:
        return 0
    if gap <= -0.03 or gap >= 0.10:
        return 0
    if -0.03 < gap <= 0.0:
        if r1 < 0 and dhigh < -0.05:
            return 2          # A+
        return 1              # A
    if 0.05 <= gap <= 0.09:
        return 1              # A（高开档）
    return 0                  # 0~5% 及 >9% 放弃


def run(d, mode='A+优先', cap0=CAP0, top=1):
    d = d.copy()
    d['g'] = [grade(g, r, h) for g, r, h in zip(d.gap, d.r1, d.d_high)]
    d = d[d.g > 0]
    equity = cap0
    trades = []
    for day, grp in d.groupby('date'):
        if mode == 'A+优先':
            grp = grp.sort_values('g', ascending=False)
        else:
            grp = grp.sort_values('gap')
        picked = grp.head(top)
        per = equity / max(1, len(picked))
        for _, r in picked.iterrows():
            px = r['o930']
            sh = int(per // (px * 100)) * 100
            if sh <= 0:
                continue
            cost = sh * px
            bfee = max(MIN_COMM, cost * 1e-4) + cost * 1e-5
            if cost + bfee > equity:
                continue
            samt = sh * r['nxt']
            sfee = max(MIN_COMM, samt * 1e-4) + samt * 1e-5 + samt * 5e-4
            pnl = samt - sfee - cost - bfee
            equity += pnl
            trades.append(dict(date=day, code=r['code'], g=r['g'], gap=r['gap'],
                               buy=px, sell=r['nxt'], pnl=pnl, ret=pnl / (cost + bfee),
                               eq=equity))
    t = pd.DataFrame(trades)
    return t, cap0, equity


if __name__ == '__main__':
    d = build()
    print('可交易候选 %d 个股票-日，%d 天\n' % (len(d), d.date.nunique()))
    for mode, top, lab in [('A+优先', 1, 'A+优先 · 每天1只全仓'),
                           ('A+优先', 2, 'A+优先 · 每天2只各半'),
                           ('按跳空', 1, '纯跳空 · 每天1只全仓')]:
        t, c0, c1 = run(d, mode, CAP0, top)
        if len(t) == 0:
            print('%-24s 无交易' % lab); continue
        eq = t["eq"].values
        peak = np.maximum.accumulate(np.concatenate([[c0], eq]))
        dd = ((np.concatenate([[c0], eq]) - peak) / peak).min()
        t['m'] = t.date.str[:7]
        
        print('%-24s %3d笔  期末 %6.0f  总收益 %+8.2f%%  胜率 %.1f%%  最大回撤 %.1f%%'
              % (lab, len(t), c1, 100 * (c1 / c0 - 1), 100 * (t.ret > 0).mean(), 100 * dd))
    print()
    t, c0, c1 = run(d, 'A+优先', CAP0, 1)
    t['m'] = t.date.str[:7]
    print('=== A+优先 · 每天1只 逐月资金 ===')
    prev = c0
    for m, g in t.groupby('m'):
        end = g['eq'].iloc[-1]
        print('  %s  %2d笔  期末 %6.0f  %+.2f%%' % (m, len(g), end, 100 * (end / prev - 1)))
        prev = end
