# -*- coding: utf-8 -*-
"""按投顾实际发送时间 +1 分钟买入，回测历史推荐

数据：D:\A股历史日线2\2025.parquet（全市场，含 09:30-09:45 每分钟）
买入：发送时间 + 1 分钟那一分钟的收盘价
卖出：次一交易日 10:30
"""
import sys, re, os, datetime, warnings
warnings.filterwarnings('ignore')
sys.path.insert(0, r'D:\DeepseekHarness\股票分析投资\.pylibs')
import pandas as pd, numpy as np

CAP = 20000.0
PER = 0.10
MIN_COMM = 5.0
VALID = ('000', '001', '002', '003', '600', '601', '603', '605')


def load_panel():
    p = pd.read_parquet(r'D:\A股历史日线2\2025.parquet')
    p['code'] = p['code'].astype(str).str.lower().str.replace('sz', '', regex=False).str.replace('sh', '', regex=False)
    p = p[p['code'].str[:3].isin(VALID)]
    p = p[~p['name'].astype(str).str.upper().str.contains('ST')]
    p['date'] = p['date'].astype(str)
    p = p.sort_values(['code', 'date']).reset_index(drop=True)
    p['prev_close'] = p.groupby('code')['day_c'].shift(1)
    return p


def price_at(p_idx, send_hm):
    """发送时间+1分钟后，取那一分钟的收盘价"""
    hh, mm = map(int, send_hm.split(':'))
    total = hh * 60 + mm + 1
    h2, m2 = divmod(total, 60)
    if h2 == 9 and m2 < 30:
        return p_idx.get('o930'), '09:30开盘'
    if h2 < 9 or (h2 == 9 and m2 < 30):
        return p_idx.get('o930'), '09:30开盘'
    if h2 == 11 and m2 > 30:
        m2 = 30; h2 = 11
    if 11 < h2 < 13:
        return p_idx.get('t1130'), '11:30'
    if h2 == 13 and m2 < 1:
        return p_idx.get('t1130'), '11:30'
    key = 't%02d%02d' % (h2, m2)
    if key in p_idx and pd.notna(p_idx.get(key)):
        return p_idx[key], '%02d:%02d' % (h2, m2)
    # 落在数据缺口：退到最近的已知点
    order = ['t0930','t0931','t0932','t0933','t0934','t0935','t0936','t0937','t0938','t0939',
             't0940','t0941','t0942','t0943','t0944','t0945','t1000','t1030','t1100','t1130',
             't1330','t1400','t1430','t1457','t1500']
    for k in order:
        if pd.notna(p_idx.get(k)):
            return p_idx[k], k
    return None, None


def main():
    recs = pd.read_csv(r'D:\DeepseekHarness\股票分析投资\wechat_recs.csv', encoding='utf-8-sig')
    recs['send_time'] = pd.to_datetime(recs['send_time'])
    recs['date'] = recs['date'].astype(str)
    recs = recs[recs.date.between('2025-02-14', '2025-12-31')]
    p = load_panel()
    dates = sorted(p.date.unique())
    dpos = {d: i for i, d in enumerate(dates)}
    idx = {(r.date, r.code): r for r in p.itertuples()}
    by_code = {c: g.set_index('date') for c, g in p.groupby('code')}

    trades = []
    for _, r in recs.iterrows():
        d = r['date']
        if d not in dpos:
            continue
        hm = r['send_time'].strftime('%H:%M')
        for code in str(r['codes']).split():
            row = idx.get((d, code))
            if row is None or not np.isfinite(row.prev_close):
                continue
            buy_px, used = price_at(row._asdict(), hm)
            if not buy_px or buy_px <= 0:
                continue
            # 涨停买不进
            if buy_px >= row.prev_close * 1.099 - 1e-9:
                continue
            # 次一交易日 10:30
            g = by_code.get(code)
            if g is None:
                continue
            j = dpos[d] + 1
            sell_px = None
            for k in range(j, min(j + 5, len(dates))):
                nd = dates[k]
                if nd in g.index:
                    v = g.loc[nd]['t1030']
                    if pd.notna(v):
                        sell_px = float(v)
                        break
            if sell_px is None:
                continue
            amt = CAP * PER
            sh = int(amt // (buy_px * 100)) * 100
            if sh == 0:
                continue
            cost = sh * buy_px
            buy_fee = max(MIN_COMM, cost * 1e-4) + cost * 1e-5
            sell_amt = sh * sell_px
            sell_fee = max(MIN_COMM, sell_amt * 1e-4) + sell_amt * 1e-5 + sell_amt * 5e-4
            pnl = sell_amt - sell_fee - cost - buy_fee
            trades.append(dict(date=d, hm=hm, buy_hm=used, code=code, buy_px=buy_px,
                               sell_px=sell_px, cost=cost + buy_fee, pnl=pnl,
                               ret=pnl / (cost + buy_fee)))
    t = pd.DataFrame(trades)
    if len(t) == 0:
        print('无交易'); return
    t['y'] = t.date.str[:7]
    print('按发送时间+1分钟买入，次一交易日 10:30 卖出')
    print('=' * 78)
    print('交易 %d 笔，覆盖 %d 天' % (len(t), t.date.nunique()))
    print('平均每笔 %+.3f%%   胜率 %.1f%%   中位 %+.3f%%'
          % (100 * t.ret.mean(), 100 * (t.ret > 0).mean(), 100 * t.ret.median()))
    print('\n按月:')
    m = t.groupby('y').ret.agg(['size', 'mean'])
    for k, v in m.iterrows():
        print('  %s  %3d笔  均笔 %+.3f%%' % (k, v['size'], 100 * v['mean']))
    print('\n按买入时刻:')
    for k, v in t.groupby('buy_hm').ret.agg(['size', 'mean']).iterrows():
        print('  %-8s %3d笔  均笔 %+.3f%%' % (k, v['size'], 100 * v['mean']))
    print('\n按发送时刻:')
    for k, v in t.groupby('hm').ret.agg(['size', 'mean']).iterrows():
        print('  %s  %3d笔  均笔 %+.3f%%' % (k, v['size'], 100 * v['mean']))
    t.to_csv(r'D:\DeepseekHarness\股票分析投资\wechat_trades.csv', index=False, encoding='utf-8-sig')


if __name__ == '__main__':
    main()
