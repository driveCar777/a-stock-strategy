# -*- coding: utf-8 -*-
"""5000 本金 + 复利 + 逐笔诊断

买入：发送时间+1分钟  卖出：次一交易日10:30
仓位：按当时总资金分配，每天最多买 n 只
"""
import sys, os, warnings
warnings.filterwarnings('ignore')
sys.path.insert(0, r'D:\DeepseekHarness\股票分析投资\.pylibs')
import pandas as pd, numpy as np

CAP0 = 5000.0
MIN_COMM = 5.0
VALID = ('000', '001', '002', '003', '600', '601', '603', '605')
ORDER = ['t0930','t0931','t0932','t0933','t0934','t0935','t0936','t0937','t0938','t0939',
         't0940','t0941','t0942','t0943','t0944','t0945','t1000','t1030','t1100','t1130',
         't1330','t1400','t1430','t1457','t1500']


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
    p['nxt_ld'] = (p['prev_close'] * 0.9).round(2)
    return p


def buy_price(row, hm):
    hh, mm = map(int, hm.split(':'))
    t = hh*60 + mm + 1
    h2, m2 = divmod(t, 60)
    if h2*60+m2 <= 9*60+30:
        v = row.get('o930'); return (v, '09:30') if pd.notna(v) else (None, None)
    key = 't%02d%02d' % (h2, m2)
    if key in row and pd.notna(row[key]):
        return row[key], '%02d:%02d' % (h2, m2)
    for k in ORDER:
        if pd.notna(row.get(k)) and k == key:
            return row[k], 'rough'
    # 落到缺口：取发送后第一个可用分钟点
    for k in ORDER:
        kh, km = int(k[1:3]), int(k[3:5])
        if (kh*60+km) >= (h2*60+m2) and pd.notna(row.get(k)):
            return row[k], '%02d:%02d' % (kh, km)
    return None, None


def run(cap0=CAP0, npos=1, alloc=1.0):
    p = load()
    dates = sorted(p.date.unique())
    dpos = {d: i for i, d in enumerate(dates)}
    recs = pd.read_csv(r'D:\DeepseekHarness\股票分析投资\wechat_recs.csv', encoding='utf-8-sig')
    recs['send_time'] = pd.to_datetime(recs['send_time'])
    recs = recs[recs.date.between('2025-02-14','2025-12-31')]
    by_code = {c: g.set_index('date') for c, g in p.groupby('code')}

    equity = cap0
    trades = []
    for d in sorted(recs.date.unique()):
        if d not in dpos:
            continue
        gi = dpos[d]
        day = recs[recs.date == d]
        cands = []
        for _, r in day.iterrows():
            hm = r['send_time'].strftime('%H:%M')
            for code in str(r['codes']).split():
                g = by_code.get(code)
                if g is None or d not in g.index:
                    continue
                row = g.loc[d]
                if not np.isfinite(row['prev_close']):
                    continue
                px, hmu = buy_price(row, hm)
                if not px or px <= 0:
                    continue
                if px >= row['prev_close']*1.099 - 1e-9:      # 涨停买不进
                    continue
                # 卖出
                sell = None; sdate = None
                for k in range(gi+1, min(gi+6, len(dates))):
                    nd = dates[k]
                    if nd in g.index and pd.notna(g.loc[nd]['t1030']):
                        sell = float(g.loc[nd]['t1030']); sdate = nd; break
                if sell is None:
                    continue
                cands.append((r['send_time'], code, hm, hmu, px, sell, sdate))
        cands.sort()
        slots = min(npos - 0, len(cands))
        if slots <= 0:
            continue
        per = equity * alloc / npos
        for st, code, hm, hmu, px, sell, sdate in cands[:slots]:
            sh = int(per // (px*100))*100
            if sh <= 0:
                continue
            cost = sh*px
            bfee = max(MIN_COMM, cost*1e-4) + cost*1e-5
            if cost + bfee > equity:
                continue
            samt = sh*sell
            sfee = max(MIN_COMM, samt*1e-4) + samt*1e-5 + samt*5e-4
            pnl = samt - sfee - cost - bfee
            equity += pnl
            trades.append(dict(date=d, hm=hm, buy_hm=hmu, code=code, sh=sh,
                               buy_px=px, sell_px=sell, sdate=sdate,
                               pnl=pnl, ret=pnl/(cost+bfee), eq_after=equity))
    return pd.DataFrame(trades), cap0, equity


if __name__ == '__main__':
    print('5000 本金，复利，按实际发送时间+1分钟买入，次日10:30卖')
    print('='*86)
    print('%-22s %4s %8s %9s %8s %8s %8s' % ('配置','笔数','均笔','总收益','胜率','期末','最大回撤'))
    for npos, alloc, lab in [(1,1.0,'全仓1只'),(2,1.0,'2只各半'),(2,0.8,'2只各40%')]:
        t, c0, c1 = run(CAP0, npos, alloc)
        if len(t)==0:
            print('%-22s 无交易'%lab); continue
        eq = t.eq_after.cummax()
        dd = ((t.eq_after - eq)/eq).min()
        print('%-22s %4d %+7.2f%% %+8.2f%% %7.1f%% %8.0f %7.1f%%'
              % (lab, len(t), 100*t.ret.mean(), 100*(c1/c0-1), 100*(t.ret>0).mean(), c1, 100*dd))
    print()
    t, c0, c1 = run(CAP0, 1, 1.0)
    t['有赚'] = t.pnl > 0
    print('全仓1只 逐笔（后 15 笔）:')
    print(t.tail(15)[['date','hm','buy_hm','code','buy_px','sell_px','pnl','eq_after']].to_string(index=False))
    print()
    print('亏损最大的 8 笔:')
    print(t.nsmallest(8,'pnl')[['date','hm','buy_hm','code','buy_px','sell_px','pnl','ret']].to_string(index=False))
    print()
    print('盈利最大的 8 笔:')
    print(t.nlargest(8,'pnl')[['date','hm','buy_hm','code','buy_px','sell_px','pnl','ret']].to_string(index=False))
    t.to_csv(r'D:\DeepseekHarness\股票分析投资\wechat_trades_5k.csv', index=False, encoding='utf-8-sig')
