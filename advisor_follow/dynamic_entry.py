# -*- coding: utf-8 -*-
"""动态买入规则：消息到达那一刻看盘面状态再决定

对每条推荐：
  - 发送时间 T（可能是盘前，也可能盘中）
  - 到达时可得的价格 = T+1 分钟的价
  - 当时盘面状态：跳空幅度 gap、相对开盘位置 p
  - 目标：次日 10:30 的收益
"""
import sys, warnings
warnings.filterwarnings('ignore')
sys.path.insert(0, r'D:\DeepseekHarness\股票分析投资\.pylibs')
import pandas as pd, numpy as np

VALID = ('000','001','002','003','600','601','603','605')
MIN = ['t0930','t0931','t0932','t0933','t0934','t0935','t0936','t0937','t0938','t0939',
       't0940','t0941','t0942','t0943','t0944','t0945','t1000','t1030']
LBL = ['09:30','09:31','09:32','09:33','09:34','09:35','09:36','09:37','09:38','09:39',
       '09:40','09:41','09:42','09:43','09:44','09:45','10:00','10:30']
HMIN = [570,571,572,573,574,575,576,577,578,579,580,581,582,583,584,585,600,630]


def arrivals(send_hm):
    """返回满足「发送+1分钟后」的第一个分钟索引"""
    hh, mm = map(int, send_hm.split(':'))
    t = hh*60 + mm + 1
    for i, m in enumerate(HMIN):
        if m >= t:
            return i
    return len(HMIN)-1


def build():
    p = pd.read_parquet(r'D:\A股历史日线2\2025.parquet')
    p['code'] = p['code'].astype(str).str.lower().str.replace('sz','',regex=False).str.replace('sh','',regex=False)
    p = p[p['code'].str[:3].isin(VALID)]
    p = p[~p['name'].astype(str).str.upper().str.contains('ST')]
    p['date'] = p['date'].astype(str)
    p = p.sort_values(['code','date']).reset_index(drop=True)
    g = p.groupby('code')
    p['prev_close'] = g['day_c'].shift(1)
    p['nxt'] = g['t1030'].shift(-1)
    idx = p.set_index(['date','code'])
    recs = pd.read_csv(r'D:\DeepseekHarness\股票分析投资\wechat_recs.csv', encoding='utf-8-sig')
    recs['send_time'] = pd.to_datetime(recs['send_time'])
    recs = recs[recs.date.between('2025-02-14','2025-12-31')]
    rows = []
    for _, r in recs.iterrows():
        hm = r['send_time'].strftime('%H:%M')
        ai = arrivals(hm)
        for code in str(r['codes']).split():
            try:
                row = idx.loc[(r['date'], code)]
            except KeyError:
                continue
            if isinstance(row, pd.DataFrame): row = row.iloc[0]
            pc = row['prev_close']; o = row.get('o930')
            if not np.isfinite(pc) or not np.isfinite(o) or o <= 0:
                continue
            vals = np.array([row.get(c, np.nan) for c in MIN], dtype=float)
            if ai >= len(vals) or not np.isfinite(vals[ai]):
                continue
            rows.append(dict(date=r['date'], code=code, send=hm, ai=ai,
                             buy_lbl=LBL[ai], buy=vals[ai], gap=o/pc-1,
                             p=vals[ai]/o-1, nxt=row['nxt']))
    d = pd.DataFrame(rows)
    d['ret'] = d.nxt/d.buy - 1
    return d.dropna(subset=['ret'])


if __name__ == '__main__':
    d = build()
    print('样本 %d\n' % len(d))

    d['sb'] = pd.cut(d.ai, [-1, 0, 5, 11, 18], labels=['盘前(买开盘)','09:31-09:35','09:36-09:41','09:42以后'])
    print('=== 消息到达时间 × 收益 ===')
    print(d.groupby('sb', observed=True).agg(n=('ret','size'), 均笔=('ret','mean'),
          胜率=('ret', lambda s: 100*(s>0).mean())).assign(均笔=lambda x:(100*x.均笔).round(3), 胜率=lambda x:x.胜率.round(1)).to_string())

    print('\n=== 条件矩阵：跳空幅度 × 到达时相对开盘位置 → 次日10:30毛收益 ===')
    d['gb'] = pd.cut(d.gap, [-0.3, 0.01, 0.03, 0.05, 0.09, 0.3],
                     labels=['≤1%','1-3%','3-5%','5-9%','>9%'])
    d['pb'] = pd.cut(d.p, [-0.3, -0.02, 0, 0.02, 0.05, 0.3],
                     labels=['跌破开盘2%+','-2~0%','0~2%','2~5%','>5%'])
    piv = d.pivot_table(index='gb', columns='pb', values='ret', aggfunc=['size','mean'], observed=True)
    print('\n样本数:')
    print(piv['size'].fillna(0).astype(int).to_string())
    print('\n均笔毛收益(%):')
    print((piv['mean']*100).round(2).to_string())

    print('\n=== 候选规则检验（只用到达时信息）===')
    rules = {
        'A 全部买': lambda x: pd.Series(True, index=x.index),
        'B 只买跳空≤1%': lambda x: x.gap <= 0.01,
        'C 只买跳空>5%': lambda x: x.gap > 0.05,
        'D 跳空≤1% 或 >5%': lambda x: (x.gap <= 0.01) | (x.gap > 0.05),
        'E D + 到达时不追高(低于开盘3%内)': lambda x: ((x.gap <= 0.01) | (x.gap > 0.05)) & (x.p <= 0.03),
        'F 只买到达时跌破开盘': lambda x: x.p <= 0,
        'G 跳空>3% 且 到达时跌破开盘': lambda x: (x.gap > 0.03) & (x.p <= 0),
    }
    for name, fn in rules.items():
        m = fn(d)
        s = d[m]
        if len(s) < 5:
            print('  %-34s 样本不足' % name); continue
        print('  %-34s %4d笔  毛 %+.3f%%  净(0.25%%) %+.3f%%  胜率 %.1f%%'
              % (name, len(s), 100*s.ret.mean(), 100*s.ret.mean()-0.25, 100*(s.ret>0).mean()))
