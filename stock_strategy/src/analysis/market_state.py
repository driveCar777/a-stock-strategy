# -*- coding: utf-8 -*-
"""市场状态识别

六种状态 + 判定依据（不允许只给标签）：
  uptrend          上涨
  downtrend        下跌
  range_low_vol    低波动震荡（横盘）
  range_high_vol   高波动震荡
  transition       趋势转换
"""
import os
import sys

_HERE = os.path.dirname(os.path.abspath(__file__))
_ROOT = os.path.dirname(os.path.dirname(_HERE))
if _ROOT not in sys.path:
    sys.path.insert(0, _ROOT)

from src.analysis import base as B

DEFAULT = dict(
    trend_slope_up=0.02,      # MA20 斜率阈值（%/根）
    trend_slope_dn=-0.02,
    vol_high=1.2,             # ATR 占价格 %，> 即高波动
    vol_low=0.4,
)


def classify(trend, vol, vp=None, params=None):
    """综合趋势/波动/量价给出状态与依据"""
    p = dict(DEFAULT)
    if params:
        p.update(params)
    ev = []
    t = (trend or {}).get('trend')
    s20 = ((trend or {}).get('ma_slope_pct_per_bar') or {}).get(20)
    atr_pct = (vol or {}).get('atr_pct')
    vlevel = (vol or {}).get('volatility_level')
    switch = (trend or {}).get('trend_switch_recent')

    # 1) 趋势转换优先
    if switch:
        return dict(state='transition', label='趋势转换', evidence=ev + [
            '检测到 MA5/MA20 关系在最近 %s 根内翻转' % (trend or {}).get('trend_duration_bars')])

    # 2) 趋势
    if t == 'up' and s20 is not None and s20 > p['trend_slope_up']:
        ev.append('MA20 斜率 %.4f%%/根 > %.2f，方向向上' % (s20, p['trend_slope_up']))
        if (trend or {}).get('deviation', {}).get(20) is not None:
            ev.append('收盘相对 MA20 偏离 %+.2f%%'
                      % (100 * trend['deviation'][20]))
        return dict(state='uptrend', label='上涨', evidence=ev)

    if t == 'down' and s20 is not None and s20 < p['trend_slope_dn']:
        ev.append('MA20 斜率 %.4f%%/根 < %.2f，方向向下' % (s20, p['trend_slope_dn']))
        if (trend or {}).get('deviation', {}).get(20) is not None:
            ev.append('收盘相对 MA20 偏离 %+.2f%%'
                      % (100 * trend['deviation'][20]))
        return dict(state='downtrend', label='下跌', evidence=ev)

    # 3) 震荡：用波动水平区分
    ev.append('趋势不明确（方向=%s，MA20 斜率=%s）'
              % (t, ('%.4f' % s20) if s20 is not None else '不可用'))
    if atr_pct is not None:
        ev.append('ATR 占价格 %.3f%%（高波动阈值 %.1f%%，低波动阈值 %.1f%%）'
                  % (atr_pct, p['vol_high'], p['vol_low']))
    if vlevel == 'high' or (atr_pct is not None and atr_pct > p['vol_high']):
        return dict(state='range_high_vol', label='高波动震荡', evidence=ev)
    if vlevel == 'low' or (atr_pct is not None and atr_pct < p['vol_low']):
        return dict(state='range_low_vol', label='低波动震荡', evidence=ev)

    # 兜底：按偏离幅度
    dev = (trend or {}).get('deviation', {}).get(20)
    if dev is not None and abs(dev) > 0.02:
        ev.append('偏离 MA20 %.2f%%，但斜率未达趋势阈值，暂判震荡' % (100 * dev))
    return dict(state='range_low_vol', label='低波动震荡', evidence=ev)


def analyze(trend, vol, vp=None, params=None):
    r = classify(trend, vol, vp, params)
    import datetime
    r['meta'] = B.meta('', 'market_state', params or {})
    r['calc_time'] = datetime.datetime.now().strftime('%Y-%m-%d %H:%M:%S')
    return r
