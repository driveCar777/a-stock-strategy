# -*- coding: utf-8 -*-
"""趋势分析

口径：
  MA(N)      = 最近 N 根收盘均值，包含当前根（收盘后才可用）
  MA 斜率    = 最近 slope_win 根 MA 的最小二乘斜率，归一化为「每根涨跌百分比」
  偏离率     = (close - MA) / MA
  局部高低点 = 已确认枢轴点（右侧 right 根确认后才可用，无未来函数）
  趋势持续时间 = 当前趋势方向连续成立的根数
"""
import os
import sys

_HERE = os.path.dirname(os.path.abspath(__file__))
_ROOT = os.path.dirname(os.path.dirname(_HERE))
if _ROOT not in sys.path:
    sys.path.insert(0, _ROOT)

from src.analysis import base as B

DEFAULT = dict(ma_periods=(5, 10, 20, 60), slope_win=5, pivot_left=2, pivot_right=2)


def ma_series(closes, n):
    """返回与 closes 等长的 MA 序列，前 n-1 个为 None（不做前向填充）"""
    out = [None] * len(closes)
    s = 0.0
    for i, c in enumerate(closes):
        s += c
        if i >= n:
            s -= closes[i - n]
        if i >= n - 1:
            out[i] = s / n
    return out


def analyze(bars, params=None):
    p = dict(DEFAULT)
    if params:
        p.update(params)
    closes = [b['close'] for b in bars]
    n = len(closes)
    result = dict(meta=B.meta(bars[0]['ts_code'] if bars else '', 'trend', p), n=n)
    if n < 2:
        result['error'] = '数据不足'
        return result

    # ---- MA ----
    mas = {}
    for period in p['ma_periods']:
        mas[period] = ma_series(closes, period)
    last = n - 1
    result['close'] = closes[last]
    result['ma'] = {k: (round(v[last], 4) if v[last] is not None else None)
                    for k, v in mas.items()}
    result['ma_available'] = {k: (v[last] is not None) for k, v in mas.items()}

    # ---- 斜率（只在 MA 有值区段计算）----
    slopes = {}
    for period, arr in mas.items():
        vals = [x for x in arr if x is not None]
        if len(vals) < p['slope_win'] + 1:
            slopes[period] = None
            continue
        seg = vals[-(p['slope_win'] + 1):]
        raw = B.linear_slope(seg)
        base = seg[-1]
        slopes[period] = (raw / base * 100) if (raw is not None and base) else None
    result['ma_slope_pct_per_bar'] = {k: (round(v, 5) if v is not None else None)
                                      for k, v in slopes.items()}

    # ---- 偏离率 ----
    dev = {}
    for period, arr in mas.items():
        m = arr[last]
        dev[period] = B.pct(m, closes[last]) if m else None
    result['deviation'] = {k: (round(v, 5) if v is not None else None) for k, v in dev.items()}

    # ---- 局部高低点（已确认枢轴，无未来函数）----
    ph = B.find_pivots(bars, p['pivot_left'], p['pivot_right'], 'high')
    pl = B.find_pivots(bars, p['pivot_left'], p['pivot_right'], 'low')
    result['pivots_high'] = [dict(index=i, price=round(v, 4), confirm_index=c)
                             for i, v, c in ph[-10:]]
    result['pivots_low'] = [dict(index=i, price=round(v, 4), confirm_index=c)
                            for i, v, c in pl[-10:]]
    result['pivot_high_last_usable'] = (
        max((v for i, v in B.usable_pivots(ph, last)), default=None))
    result['pivot_low_last_usable'] = (
        min((v for i, v in B.usable_pivots(pl, last)), default=None))

    # ---- 趋势判定 + 依据 ----
    ev = []
    long_ma = result['ma'].get(60) or result['ma'].get(20)
    if long_ma:
        pos = closes[last] / long_ma - 1
        ev.append('收盘 %.4f 相对 MA%d %.4f，偏离 %+.2f%%'
                  % (closes[last], 60 if result['ma'].get(60) else 20, long_ma, 100 * pos))
    s20 = slopes.get(20) or slopes.get(10)
    if s20 is not None:
        ev.append('MA20 斜率 %.5f%%/根（>0.02 上行，<-0.02 下行，其余走平）' % s20)
    if result['pivot_high_last_usable'] and result['pivot_low_last_usable']:
        ev.append('最近可用枢轴高 %.4f / 低 %.4f'
                  % (result['pivot_high_last_usable'], result['pivot_low_last_usable']))

    # 方向：用 MA20 斜率 + 收盘位置
    direction = 'sideways'
    score = 0
    if s20 is not None:
        if s20 > 0.02:
            score += 1
        elif s20 < -0.02:
            score -= 1
    if long_ma:
        if closes[last] > long_ma:
            score += 1
        else:
            score -= 1
    if result['ma'].get(5) and result['ma'].get(20):
        if result['ma'][5] > result['ma'][20]:
            score += 1
        else:
            score -= 1
    if score >= 2:
        direction = 'up'
    elif score <= -2:
        direction = 'down'
    ev.append('综合得分 %d（MA5 vs MA20、收盘 vs 长期均线、MA20 斜率各计 ±1）' % score)

    # 趋势持续根数 + 是否发生转换
    # 从末尾往前数，MA5 与 MA20 保持同向的连续根数；
    # 只有「真的遇到相反关系」才算转换（数据耗尽不算）
    dur = 0
    switch = False
    if result['ma_available'].get(5) and result['ma_available'].get(20):
        m5, m20 = mas[5], mas[20]
        i = last
        cur_rel = None
        while i >= 0 and m5[i] is not None and m20[i] is not None:
            rel = 1 if m5[i] > m20[i] else -1
            if cur_rel is None:
                cur_rel = rel
            elif rel != cur_rel:
                switch = True
                break
            dur += 1
            i -= 1
    result['trend_duration_bars'] = dur
    result['ma_cross_bars_ago'] = dur if switch else None
    # 只有交叉发生在最近 switch_win 根内，才算「趋势转换」
    switch_win = p.get('switch_win', 3)
    result['trend_switch_recent'] = bool(switch and dur <= switch_win)
    if switch:
        if dur <= switch_win:
            ev.append('最近 %d 根 MA5/MA20 关系与前一段相反，判定为趋势转换' % dur)
        else:
            ev.append('MA5/MA20 在 %d 根前发生交叉（超过 %d 根阈值，不算刚转换）'
                      % (dur, switch_win))

    result['trend'] = direction
    result['evidence'] = ev
    return result
