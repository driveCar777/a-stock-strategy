# -*- coding: utf-8 -*-
"""波动分析

口径：
  TR        = max(high-low, |high-prev_close|, |low-prev_close|)
  ATR(N)    = TR 的 N 根简单均值
  日内振幅  = (high-low)/prev_close（日线用；分钟级用当日高低点对比当日首根开盘）
  历史平均振幅 = 最近 N 日振幅均值
  局部反弹/回撤 = 从已确认枢轴低点/高点起的价格变化
  不同时段波动 = 上午/下午分别统计
"""
import os
import sys
from collections import defaultdict

_HERE = os.path.dirname(os.path.abspath(__file__))
_ROOT = os.path.dirname(os.path.dirname(_HERE))
if _ROOT not in sys.path:
    sys.path.insert(0, _ROOT)

from src.analysis import base as B

DEFAULT = dict(atr_period=14, amp_hist=20, pivot_left=2, pivot_right=2)


def true_range(bars):
    out = []
    for i, b in enumerate(bars):
        if i == 0:
            out.append(b['high'] - b['low'])
            continue
        pc = bars[i - 1]['close']
        tr = max(b['high'] - b['low'],
                 abs(b['high'] - pc) if pc is not None else 0,
                 abs(b['low'] - pc) if pc is not None else 0)
        out.append(tr)
    return out


def atr_series(bars, n):
    tr = true_range(bars)
    out = [None] * len(tr)
    s = 0.0
    for i, v in enumerate(tr):
        s += v
        if i >= n:
            s -= tr[i - n]
        if i >= n - 1:
            out[i] = s / n
    return out


def daily_amplitudes(daily):
    """日线振幅 = (high-low)/前一日收盘"""
    out = []
    for i, d in enumerate(daily):
        if i == 0 or not daily[i - 1]['close']:
            out.append(None)
        else:
            out.append((d['high'] - d['low']) / daily[i - 1]['close'])
    return out


def session_volatility(one_min_bars):
    """按上午/下午统计波动特征（午休不计入）"""
    by_day = defaultdict(list)
    for b in one_min_bars:
        by_day[b['trade_date']].append(b)
    acc = defaultdict(list)
    for d, lst in by_day.items():
        lst.sort(key=lambda x: x['trade_time'])
        for ses in ('AM', 'PM'):
            seg = [x for x in lst if B.session_of(x['trade_time'][11:]) == ses]
            if len(seg) < 2:
                continue
            o, c = seg[0]['open'], seg[-1]['close']
            hi = max(x['high'] for x in seg)
            lo = min(x['low'] for x in seg)
            if o:
                acc[ses].append(dict(ret=c / o - 1, amp=(hi - lo) / o))
    out = {}
    for ses, vals in acc.items():
        out[ses] = dict(n=len(vals),
                        avg_ret=round(B.mean([v['ret'] for v in vals]), 5),
                        avg_amp=round(B.mean([v['amp'] for v in vals]), 5))
    return out


def analyze(bars, daily=None, one_min=None, params=None):
    p = dict(DEFAULT)
    if params:
        p.update(params)
    result = dict(meta=B.meta(bars[0]['ts_code'] if bars else '', 'volatility', p),
                  n=len(bars))
    if len(bars) < 3:
        result['error'] = '数据不足'
        return result

    # ATR
    atr = atr_series(bars, p['atr_period'])
    last_close = bars[-1]['close']
    result['atr'] = round(atr[-1], 5) if atr[-1] is not None else None
    result['atr_pct'] = round(atr[-1] / last_close * 100, 4) if (atr[-1] and last_close) else None

    # 当前周期振幅
    result['bar_amplitude_avg'] = round(
        B.mean([(b['high'] - b['low']) / b['close'] for b in bars if b['close']]), 5)

    # 日线振幅
    if daily:
        amps = [a for a in daily_amplitudes(daily) if a is not None]
        if amps:
            result['daily_amplitude_last'] = round(amps[-1], 5)
            result['daily_amplitude_avg_hist'] = round(
                B.mean(amps[-p['amp_hist']:]), 5)
            result['daily_amplitude_n'] = len(amps)

    # 局部反弹/回撤（已确认枢轴，无未来函数）
    ph = B.find_pivots(bars, p['pivot_left'], p['pivot_right'], 'high')
    pl = B.find_pivots(bars, p['pivot_left'], p['pivot_right'], 'low')
    diffs = []
    for i, v in B.usable_pivots(pl, len(bars) - 1):
        diffs.append(('bounce_from_low', i, v, last_close / v - 1 if v else None))
    for i, v in B.usable_pivots(ph, len(bars) - 1):
        diffs.append(('drawdown_from_high', i, v, last_close / v - 1 if v else None))
    result['recent_bounce'] = None
    result['recent_drawdown'] = None
    bl = [(i, v) for i, v in B.usable_pivots(pl, len(bars) - 1)]
    bh = [(i, v) for i, v in B.usable_pivots(ph, len(bars) - 1)]
    if bl:
        i, v = bl[-1]
        result['recent_bounce'] = dict(from_index=i, from_price=round(v, 4),
                                       change=round(last_close / v - 1, 5),
                                       bars_since=len(bars) - 1 - i)
    if bh:
        i, v = bh[-1]
        result['recent_drawdown'] = dict(from_index=i, from_price=round(v, 4),
                                         change=round(last_close / v - 1, 5),
                                         bars_since=len(bars) - 1 - i)

    # 波动持续时间：ATR 高于其历史中位数的连续根数
    atr_vals = [x for x in atr if x is not None]
    dur = 0
    if len(atr_vals) > 10:
        med = sorted(atr_vals)[len(atr_vals) // 2]
        i = len(atr) - 1
        while i >= 0 and atr[i] is not None and atr[i] > med:
            dur += 1
            i -= 1
    result['high_vol_duration_bars'] = dur

    # 时段特征（需要 1min）
    if one_min:
        result['session'] = session_volatility(one_min)

    # 判定
    ev = []
    if result['atr_pct'] is not None:
        ev.append('ATR%d = %.5f，占收盘价 %.3f%%' % (p['atr_period'], result['atr'], result['atr_pct']))
    if result.get('daily_amplitude_last') is not None:
        ev.append('最近交易日振幅 %.2f%%，近 %d 日均值 %.2f%%'
                  % (100 * result['daily_amplitude_last'],
                     result.get('daily_amplitude_n', 0),
                     100 * result['daily_amplitude_avg_hist']))
    if result['recent_bounce']:
        ev.append('距最近枢轴低点 %.4f 已 %d 根，变动 %+.2f%%'
                  % (result['recent_bounce']['from_price'],
                     result['recent_bounce']['bars_since'],
                     100 * result['recent_bounce']['change']))
    if result['recent_drawdown']:
        ev.append('距最近枢轴高点 %.4f 已 %d 根，变动 %+.2f%%'
                  % (result['recent_drawdown']['from_price'],
                     result['recent_drawdown']['bars_since'],
                     100 * result['recent_drawdown']['change']))
    level = 'normal'
    if result['atr_pct'] is not None:
        if result['atr_pct'] > 1.2:
            level = 'high'
        elif result['atr_pct'] < 0.4:
            level = 'low'
        ev.append('ATR 占比 %.3f%% -> 波动%s（>1.2 高，<0.4 低）'
                  % (result['atr_pct'], {'high': '偏高', 'low': '偏低', 'normal': '正常'}[level]))
    result['volatility_level'] = level
    result['evidence'] = ev
    return result
