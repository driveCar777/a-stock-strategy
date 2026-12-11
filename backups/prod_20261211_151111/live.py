# -*- coding: utf-8 -*-
"""实时打分：拉当前分钟行情 + 近月分钟历史，复算回测同口径特征"""
import sys, os, json, datetime
sys.path.insert(0, r'D:\DeepseekHarness\股票分析投资')
sys.path.insert(0, r'D:\DeepseekHarness\股票分析投资\.pylibs')
import apiclient as ac
import pandas as pd, numpy as np

WS = r'D:\DeepseekHarness\股票分析投资'
PROF = json.load(open(os.path.join(WS, 'volprofile.json')))
W = dict(vr=-1.0, dd20=-0.9, mom5=-0.6)   # 与回测一致

def limit_pct(code):
    n = code[:3]
    if n in ('300', '301', '688'):
        return 0.20
    return 0.10

def _num(x):
    try:
        return float(x)
    except Exception:
        return np.nan

# ---------- 实时快照 ----------
def _tencent(code):
    """腾讯免费实时行情（开盘即有效）"""
    import urllib.request
    cu = code.upper()
    if cu.endswith('.SZ'):
        sym = 'sz' + cu[:-3].lower()
    elif cu.endswith('.SH'):
        sym = 'sh' + cu[:-3].lower()
    else:
        return None
    try:
        url = 'https://qt.gtimg.cn/q=' + sym
        req = urllib.request.Request(url, headers={'User-Agent': 'Mozilla/5.0',
                                                   'Referer': 'https://qt.gtimg.cn/'})
        txt = urllib.request.urlopen(req, timeout=8).read().decode('gbk', 'ignore')
        line = txt.strip().split(';')[0]
        f = line.split('~')
        if len(f) < 40:
            return None
        return dict(name=f[1], pre_close=_num(f[4]), price=_num(f[3]),
                    vol=_num(f[6]), amount=_num(f[37]), high=_num(f[33]),
                    low=_num(f[34]), open=_num(f[5]), min_time=None)
    except Exception:
        return None


def latest(code):
    """返回 dict(name, pre_close, price, vol, amount, high, low, open) 或 None

    数据源：优先腾讯免费实时接口（开盘即有效），失败才回退付费 rt_k
    """
    out = _tencent(code)
    if out and out.get('price') and out['price'] > 0 and out.get('pre_close'):
        return out
    try:
        k = ac.call('rt_k', {'ts_code': code})
        row = dict(zip(k['fields'], k['items'][0]))
    except Exception as e:
        return None
    out = dict(name=row.get('name'), pre_close=_num(row.get('pre_close')),
               price=_num(row.get('close')), vol=_num(row.get('vol')),
               amount=_num(row.get('amount')), high=_num(row.get('high')),
               low=_num(row.get('low')), open=_num(row.get('open')))
    try:
        m = ac.call('rt_min', {'ts_code': code, 'freq': '1MIN'})
        mr = dict(zip(m['fields'], m['items'][0]))
        out['min_time'] = mr.get('time')
        out['min_close'] = _num(mr.get('close'))
        if np.isfinite(out['min_close']) and out['min_close'] > 0:
            out['price'] = out['min_close']
    except Exception:
        out['min_time'] = None
    return out

# ---------- 近月分钟历史 ----------
def recent_daily(code, back_days=70):
    end = datetime.date.today()
    start = end - datetime.timedelta(days=back_days)
    d = ac.call('stk_mins', {'ts_code': code, 'freq': '1min',
                             'start_date': start.strftime('%Y-%m-%d') + ' 09:00:00',
                             'end_date': end.strftime('%Y-%m-%d') + ' 15:30:00'})
    df = ac.to_df(d)
    if len(df) == 0:
        return pd.DataFrame()
    df['trade_time'] = pd.to_datetime(df['trade_time'])
    df['date'] = df.trade_time.dt.strftime('%Y-%m-%d')
    df['hm'] = df.trade_time.dt.strftime('%H:%M')
    for c in ['open', 'high', 'low', 'close', 'vol', 'amount']:
        df[c] = pd.to_numeric(df[c], errors='coerce')
    g = df.groupby('date')
    day = g.agg(day_o=('open', 'first'), day_c=('close', 'last'),
                day_h=('high', 'max'), day_l=('low', 'min'), vol=('vol', 'sum'))
    day['v0945'] = df[df.hm <= '09:45'].groupby('date')['vol'].sum().reindex(day.index)
    return day.sort_index()

# ---------- 特征与打分 ----------
def vol_at(hm):
    """给定时刻的累计成交量占全天比例；取已知的最近一个时点"""
    ks = sorted(PROF.keys())
    prev = [k for k in ks if k <= hm]
    return PROF[prev[-1]] if prev else None

def features(code, snap, hist):
    """hist: 日线（不含今天）"""
    pc = snap['pre_close']
    out = dict(code=code, name=snap['name'], price=snap['price'], pre_close=pc)
    if not np.isfinite(pc) or pc <= 0 or not np.isfinite(snap['price']):
        return None
    # 量比：把当前累计量折算到 09:45 口径
    now_hm = (snap.get('min_time') or '')[11:16]
    frac = vol_at(now_hm) if now_hm else None
    v945_now = snap['vol'] * (PROF['09:45'] / frac) if frac and frac > 0 else np.nan
    v5 = hist['v0945'].tail(5).mean() if len(hist) >= 3 else np.nan
    out['vr'] = v945_now / v5 if v5 and v5 > 0 else np.nan
    out['v945_now'] = v945_now
    out['v5'] = v5
    out['r_prev'] = hist['day_c'].iloc[-1] / hist['day_c'].iloc[-2] - 1 if len(hist) >= 2 else np.nan
    lim = 0.195 if code[:3] in ('300', '301', '688') else 0.095
    out['lim_up_prev'] = 1.0 if (out['r_prev'] == out['r_prev'] and out['r_prev'] >= lim) else 0.0
    out['mom20'] = pc / hist['day_c'].iloc[-21] - 1 if len(hist) >= 21 else np.nan
    out['dd20'] = pc / hist['day_h'].tail(20).max() - 1 if len(hist) >= 10 else np.nan
    out['mom5'] = pc / hist['day_c'].iloc[-6] - 1 if len(hist) >= 6 else np.nan
    out['gap'] = snap.get('open', np.nan) / pc - 1 if np.isfinite(snap.get('open', np.nan)) else np.nan
    out['price_vs_pc'] = snap['price'] / pc - 1
    out['limit_up'] = round(pc * (1 + limit_pct(code)), 2)
    out['limit_down'] = round(pc * (1 - limit_pct(code)), 2)
    out['at_limit_up'] = snap['price'] >= out['limit_up'] - 1e-9
    return out

def zscore(x, mu, sd):
    return (x - mu) / sd if sd and sd > 0 else 0.0

def score_rows(rows, ref):
    """原始因子打分：量比 / 距20日高 / 5日涨幅 的 z-score 加权"""
    for r in rows:
        s = 0.0
        for c, w in W.items():
            mu, sd = ref[c]
            v = r.get(c)
            if v is None or not np.isfinite(v):
                continue
            s += w * zscore(v, mu, sd)
        r["score"] = s
    return rows

def ref_stats(panel_feat):
    ref = {}
    for c in W:
        s = panel_feat[c].astype(float)
        ref[c] = (float(s.mean()), float(s.std()))
    return ref

# ---------- 仓位 ----------
def plan(code_price, cap, per_cap=0.10, allow_overflow=True, total_deployed=0.0,
         total_cap=0.5, cash=None):
    price = code_price
    shares = int((cap * per_cap) // (price * 100)) * 100
    if shares == 0 and allow_overflow and price * 100 <= cap * 0.20 + 1e-9:
        shares = 100
    if shares <= 0:
        return 0, '一手即超过 20% 仓位上限'
    while shares > 0:
        amt = shares * price
        if amt <= (cash if cash is not None else cap) and total_deployed + amt <= cap * total_cap + 1e-9:
            break
        shares -= 100
    if shares <= 0:
        return 0, '剩余资金/总仓位不足'
    return shares, '需 %.0f 元 (%.1f%% 仓位)' % (shares * price, 100 * shares * price / cap)

