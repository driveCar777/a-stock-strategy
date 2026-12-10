# -*- coding: utf-8 -*-
"""阶段2第三步：价格驱动型买入策略引擎

三类策略（严格按分钟时间顺序，无未来函数）：
  A. VWAP 均值回归
  B. 突破回踩
  C. 强势延续

+ 基准：旧策略 D0 开盘买入

T+1 严格：D0 买入不能 D0 卖出，最早 D1。
"""
import os
import sys
import pandas as pd
import numpy as np
from collections import defaultdict

WS = r'D:\DeepseekHarness\股票分析投资'
sys.path.insert(0, WS)
sys.path.insert(0, os.path.join(WS, '.pylibs'))
sys.path.insert(0, r'C:\Users\Phoenix\.pylibs')

import pyarrow.parquet as pq

OUT = os.path.join(WS, 'research', 'output')
MIN_DIR = r'E:\A股数据\1min_全市场'

COMM, STAMP, TRANS, SLIP = 0.0001, 0.001, 0.00001, 0.001
COMM_MIN = 5.0


def read_pq(path, columns=None):
    return pq.read_table(path, columns=columns).to_pandas()


def fee_buy_ratio():
    return COMM + TRANS + SLIP


def fee_sell_ratio():
    return COMM + TRANS + STAMP + SLIP


# ---------- 载入 ----------
pat = pd.read_csv(os.path.join(OUT, 'pattern_analysis.csv'),
                  encoding='utf-8-sig', dtype={'stock_code': str})
perf = pd.read_csv(os.path.join(OUT, 'recommendation_performance_dataset.csv'),
                   encoding='utf-8-sig',
                   dtype={'stock_code': str, 'recommendation_date': str})
perf['date'] = perf['recommendation_date'].astype(str)
perf['stock_code'] = perf['stock_code'].astype(str).str.zfill(6)
perf = perf[['date', 'stock_code', 'prev_close', 'limit_ratio', 'open_gap']]
df = pat.merge(perf, on=['date', 'stock_code'], how='left', suffixes=('', '_p'))
df['stock_code'] = df['stock_code'].astype(str).str.zfill(6)
df = df[df['can_buy'] == True].copy()
df26 = df[df['date'].astype(str).str.startswith('2026')].copy()
print('2026 可交易推荐: %d / %d 天' % (len(df26), df26['date'].nunique()))

# 日线（用于 ATR、前高、次日卖出价）
d25 = read_pq(os.path.join(r'D:\A股历史日线', '2025.parquet'))
p26 = os.path.join(OUT, 'daily_2026_subset.parquet')
d26 = read_pq(p26) if os.path.exists(p26) else None
d_all = pd.concat([d25, d26], ignore_index=True) if d26 is not None else d25
d_all['code6'] = d_all['code'].astype(str).str[-6:]
d_all['d'] = d_all['date'].astype(str).str.replace('-', '', regex=False)
by_code = {c: g.set_index('d').sort_index() for c, g in d_all.groupby('code6')}
trading_days = sorted(d_all['d'].unique())

MIN_CACHE = {}


def load_minutes(code):
    if code in MIN_CACHE:
        return MIN_CACHE[code]
    p = os.path.join(MIN_DIR, code + ('.SH' if code.startswith('6') else '.SZ') + '.parquet')
    if not os.path.exists(p):
        MIN_CACHE[code] = None
        return None
    d = read_pq(p)
    d['d'] = d['trade_time'].astype(str).str[:10].str.replace('-', '')
    d['hm'] = d['trade_time'].astype(str).str[11:16]
    MIN_CACHE[code] = d
    return d


def day_minutes(code, date):
    d = load_minutes(code)
    if d is None:
        return None
    m = d[d['d'] == date.replace('-', '')]
    return m.sort_values('hm').reset_index(drop=True) if len(m) else None


# ---------- 技术指标 ----------
def calc_vwap(m):
    """累计 VWAP 序列"""
    vol = m['vol'].cumsum()
    amt = m['amount'].cumsum()
    return (amt / vol.replace(0, np.nan)).fillna(m['close'])


def calc_atr_pct(code, date, n=14):
    g = by_code.get(code)
    if g is None:
        return 0.03
    d = date.replace('-', '')
    idx = list(g.index)
    if d not in idx:
        return 0.03
    pos = idx.index(d)
    if pos < n:
        return 0.03
    seg = g.iloc[pos - n:pos]
    trs = []
    for i in range(1, len(seg)):
        h, l, pc = seg.iloc[i]['day_h'], seg.iloc[i]['day_l'], seg.iloc[i - 1]['day_c']
        trs.append(max(h - l, abs(h - pc), abs(l - pc)))
    if not trs:
        return 0.03
    atr = np.mean(trs)
    c = seg.iloc[-1]['day_c']
    return atr / c if c else 0.03


def prev_high(code, date, days=20):
    g = by_code.get(code)
    if g is None:
        return None
    d = date.replace('-', '')
    idx = list(g.index)
    if d not in idx:
        return None
    pos = idx.index(d)
    if pos < 5:
        return None
    seg = g.iloc[max(0, pos - days):pos]
    return float(seg['day_h'].max()) if len(seg) else None


# ================= 策略实现 =================
# 每个策略返回 (buy_idx, buy_px, reason) 或 None

def strat_A_vwap_reversion(m, prev_close, atr_pct, **kw):
    """VWAP 均值回归：价格跌到 VWAP 下方一定幅度后，重新站回 VWAP 时买入"""
    if m is None or len(m) < 30:
        return None
    dev_thr = kw.get('dev', 0.015)      # 负偏离阈值 1.5%
    confirm_window = kw.get('confirm', 3)  # 连续确认根数
    stop_pct = kw.get('stop', 0.02)     # 风险失效：跌破当日低点再 -2%

    vwap = calc_vwap(m)
    closes = m['close'].values
    lows = m['low'].values

    below = False
    low_since = None
    for i in range(5, len(m)):
        dev = closes[i] / vwap.iloc[i] - 1
        if dev <= -dev_thr:
            below = True
            low_since = lows[i] if low_since is None else min(low_since, lows[i])
        if below and low_since is not None:
            # 风险失效：跌破低点 -2%
            if closes[i] < low_since * (1 - stop_pct):
                return None
            # 确认：连续 confirm_window 根在 VWAP 上方
            if i >= confirm_window:
                ok = all(closes[j] >= vwap.iloc[j] for j in range(i - confirm_window + 1, i + 1))
                if ok:
                    return (i, closes[i], 'vwap_reclaim')
    return None


def strat_B_breakout_retest(m, prev_close, atr_pct, ph, **kw):
    """突破回踩：突破前高后回踩不破，重新走强时买入"""
    if m is None or len(m) < 30 or ph is None:
        return None
    vol_thr = kw.get('vol_thr', 1.5)
    break_tol = kw.get('break_tol', 0.003)

    closes = m['close'].values
    highs = m['high'].values
    lows = m['low'].values
    vols = m['vol'].values
    avg_vol = pd.Series(vols).rolling(20).mean().values

    broke = False
    break_i = None
    for i in range(20, len(m)):
        if not broke:
            if highs[i] >= ph and (avg_vol[i] is None or np.isnan(avg_vol[i]) or vols[i] >= vol_thr * avg_vol[i]):
                broke = True
                break_i = i
        else:
            # 回踩：跌回前高附近但不破
            if lows[i] <= ph * (1 + break_tol):
                # 确认：之后重新站上前高
                if i + 2 < len(m) and closes[i + 1] > ph and closes[i + 2] > ph:
                    return (i + 2, closes[i + 2], 'breakout_retest')
    return None


def strat_C_momentum(m, prev_close, atr_pct, limit_ratio, **kw):
    """强势延续：开盘后持续走强、放量、不追高"""
    if m is None or len(m) < 30:
        return None
    min_gain = kw.get('min_gain', 0.02)
    max_gain = kw.get('max_gain', 0.07)
    vol_thr = kw.get('vol_thr', 1.2)

    closes = m['close'].values
    vols = m['vol'].values
    avg_vol = pd.Series(vols).rolling(15).mean().values
    opens = m['open'].values

    for i in range(15, len(m)):
        gain = closes[i] / prev_close - 1
        if not (min_gain <= gain <= max_gain):
            continue
        # 放量
        if np.isnan(avg_vol[i]) or avg_vol[i] == 0:
            continue
        if vols[i] < vol_thr * avg_vol[i]:
            continue
        # 分时结构：最近 5 根价格重心上移
        if i < 5:
            continue
        if closes[i] > np.mean(closes[i - 5:i]) and closes[i] > opens[i]:
            return (i, closes[i], 'momentum')
    return None


def strat_OLD_open(m, prev_close, atr_pct, **kw):
    """旧策略：开盘买入"""
    if m is None or len(m) == 0:
        return None
    return (0, float(m.iloc[0]['open']), 'open')


# ================= 退出模拟 =================
def simulate_exit(code, buy_date, buy_px, m_days, exit_rule, **kw):
    """T+1 退出模拟

    m_days: {date: minutes_df} 覆盖 buy_date 及之后若干天
    返回 dict(sell_date, sell_px, reason, gross, net) 或 None
    """
    if not m_days:
        return None
    dates = sorted(m_days.keys())
    buy_d = buy_date.replace('-', '')

    tp = kw.get('tp', 0.05)
    sl = kw.get('sl', 0.03)
    max_hold = kw.get('max_hold', 5)

    for k, d in enumerate(dates):
        m = m_days[d]
        if m is None or len(m) == 0:
            continue
        if d <= buy_d:
            continue      # T+1：当天不能卖
        # 逐分钟检查
        for i in range(len(m)):
            hi, lo, cl = m.iloc[i]['high'], m.iloc[i]['low'], m.iloc[i]['close']
            # 止盈 / 止损（同一根内无法判定先后，标记不确定）
            hit_tp = hi >= buy_px * (1 + tp)
            hit_sl = lo <= buy_px * (1 - sl)
            if hit_tp and hit_sl:
                return dict(sell_date=d, sell_px=buy_px * (1 + sl), reason='同根内TP+SL(按SL保守)',
                            ambiguous=True)
            if hit_tp:
                return dict(sell_date=d, sell_px=buy_px * (1 + tp), reason='止盈', ambiguous=False)
            if hit_sl:
                return dict(sell_date=d, sell_px=buy_px * (1 - sl), reason='止损', ambiguous=False)
        # 到期
        held = sum(1 for x in dates if x <= d and x > buy_d)
        if held >= max_hold:
            return dict(sell_date=d, sell_px=float(m.iloc[-1]['close']),
                        reason='到期', ambiguous=False)
    # 最后一天收盘
    last = dates[-1]
    m = m_days[last]
    return dict(sell_date=last, sell_px=float(m.iloc[-1]['close']),
                reason='数据结束', ambiguous=False)


print('\n' + '=' * 86)
print('价格驱动策略回测（2026 样本）')
print('=' * 86)

STRATEGIES = {
    'OLD_开盘买': (strat_OLD_open, {}),
    'A_VWAP回归': (strat_A_vwap_reversion, dict(dev=0.015, confirm=3, stop=0.02)),
    'B_突破回踩': (strat_B_breakout_retest, dict(vol_thr=1.5, break_tol=0.003)),
    'C_强势延续': (strat_C_momentum, dict(min_gain=0.02, max_gain=0.07, vol_thr=1.2)),
}

results = []
trades_all = []

for sname, (fn, kw) in STRATEGIES.items():
    n_trigger = n_no = n_ok = 0
    for _, r in df26.iterrows():
        code = r['stock_code']
        date = r['date']
        d = date.replace('-', '')
        pc = r['prev_close']
        if pd.isna(pc):
            continue
        m0 = day_minutes(code, date)
        if m0 is None:
            n_no += 1
            continue
        atr_pct = calc_atr_pct(code, date)
        ph = prev_high(code, date)
        lr = r['limit_ratio'] if pd.notna(r['limit_ratio']) else 0.10

        if sname == 'B_突破回踩':
            sig = fn(m0, pc, atr_pct, ph, **kw)
        elif sname == 'C_强势延续':
            sig = fn(m0, pc, atr_pct, lr, **kw)
        else:
            sig = fn(m0, pc, atr_pct, **kw)

        if sig is None:
            n_no += 1
            continue
        n_trigger += 1
        bi, bpx, reason = sig
        if bi >= len(m0) - 1:
            n_no += 1
            continue
        # 次日及之后分钟
        m_days = {}
        g = by_code.get(code)
        if g is None or d not in list(g.index):
            n_no += 1
            continue
        idx = list(g.index)
        pos = idx.index(d)
        for k in range(1, 6):
            if pos + k >= len(idx):
                break
            dd = idx[pos + k]
            mm = day_minutes(code, dd)
            if mm is not None:
                m_days[dd] = mm
        if not m_days:
            n_no += 1
            continue
        ex = simulate_exit(code, date, bpx, m_days, 'fixed', tp=0.05, sl=0.03, max_hold=5)
        if ex is None:
            n_no += 1
            continue
        n_ok += 1
        sell_px = ex['sell_px']
        gross = sell_px / bpx - 1
        net = (1 + gross) * (1 - fee_buy_ratio()) * (1 - fee_sell_ratio()) - 1
        trades_all.append(dict(strategy=sname, date=date, code=code,
                               pattern=r['pattern'], buy_px=bpx, sell_px=sell_px,
                               buy_idx=bi, sell_date=ex['sell_date'],
                               reason=ex['reason'], ambiguous=ex['ambiguous'],
                               gross=gross, net=net))
    print('\n%s: 触发 %d, 成交 %d, 未触发/无数据 %d' % (sname, n_trigger, n_ok, n_no))

td = pd.DataFrame(trades_all)
if len(td):
    print('\n' + '=' * 86)
    print('策略汇总')
    print('=' * 86)
    print('  %-16s %5s %10s %10s %8s %10s %10s' %
          ('策略', 'n', '均值', '中位', '胜率', '最大盈利', '最大亏损'))
    for s, g in td.groupby('strategy'):
        print('  %-16s %5d %+9.2f%% %+9.2f%% %7.1f%% %+9.2f%% %+9.2f%%'
              % (s, len(g), 100 * g['net'].mean(), 100 * g['net'].median(),
                 100 * (g['net'] > 0).mean(),
                 100 * g['net'].max(), 100 * g['net'].min()))

    td.to_csv(os.path.join(OUT, 'price_strategy_trades.csv'),
              index=False, encoding='utf-8-sig')
    # 汇总
    summ = td.groupby('strategy').agg(
        n=('net', 'size'), mean=('net', 'mean'), median=('net', 'median'),
        win=('net', lambda x: (x > 0).mean()),
        max_gain=('net', 'max'), max_loss=('net', 'min'),
        ambiguous=('ambiguous', 'sum')).reset_index()
    summ.to_csv(os.path.join(OUT, 'price_strategy_summary.csv'),
                index=False, encoding='utf-8-sig')
    print('\n已保存 price_strategy_trades.csv / price_strategy_summary.csv')
else:
    print('无成交记录')
