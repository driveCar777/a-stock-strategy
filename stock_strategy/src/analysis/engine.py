# -*- coding: utf-8 -*-
"""分析引擎：编排各模块，产出多周期分析结果"""
import os
import sys
import datetime

_HERE = os.path.dirname(os.path.abspath(__file__))
_ROOT = os.path.dirname(os.path.dirname(_HERE))
if _ROOT not in sys.path:
    sys.path.insert(0, _ROOT)

from src.analysis import base as B
from src.analysis import trend as T
from src.analysis import volatility as V
from src.analysis import support_resistance as SR
from src.analysis import volume_price as VP
from src.analysis import time_pattern as TP
from src.analysis import market_state as MS

FREQS = ['1min', '5min', '15min', '30min', '60min', 'D', 'W']


def analyze_one_freq(bars, freq, daily=None, one_min=None):
    """单周期全指标"""
    if not bars:
        return dict(freq=freq, error='无数据')
    out = dict(freq=freq, n=len(bars),
               first_time=bars[0].get('trade_time'),
               last_time=bars[-1].get('trade_time'))
    out['trend'] = T.analyze(bars)
    out['volatility'] = V.analyze(bars, daily=daily, one_min=one_min)
    out['support_resistance'] = SR.analyze(bars)
    out['volume_price'] = VP.analyze(bars, one_min=None)   # 分钟级量价在 1min 单独算
    out['market_state'] = MS.analyze(out['trend'], out['volatility'], out['volume_price'])
    return out


def analyze_stock(dao, ts_code, include_weekly=True):
    """单股多周期分析"""
    freqs = B.build_all_freqs(dao, ts_code)
    daily = freqs.get('D') or []
    one = freqs.get('1min') or []

    result = dict(ts_code=ts_code,
                  calc_time=datetime.datetime.now().strftime('%Y-%m-%d %H:%M:%S'),
                  algo_version=B.ALGO_VERSION,
                  data_coverage=dict(
                      one_min_bars=len(one),
                      daily_days=len(daily),
                      first_date=daily[0]['trade_date'] if daily else None,
                      last_date=daily[-1]['trade_date'] if daily else None,
                  ),
                  freqs={})

    for f in FREQS:
        if f == 'W' and not include_weekly:
            continue
        bars = freqs.get(f) or []
        if not bars:
            result['freqs'][f] = dict(freq=f, error='无数据')
            continue
        result['freqs'][f] = analyze_one_freq(
            bars, f,
            daily=daily if f in ('D',) else None,
            one_min=one if f in ('1min',) else None)

    # 1min 专门做量价时段特征 + 时间规律
    if one:
        result['volume_price_1min'] = VP.analyze(one, one_min=one)
        result['time_pattern'] = TP.analyze(one)
    return result
