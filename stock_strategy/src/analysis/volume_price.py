# -*- coding: utf-8 -*-
"""量价分析

口径：
  VWAP(累计)   = Σ(amount) / Σ(vol)，从当日首根累计（单位：元/股）
  相对成交量    = 当前根成交量 / 过去 N 根同周期均量
  成交额变化率  = 当前根成交额 / 上一根成交额 - 1
  上涨放量      = 上涨根的成交量均值 / 下跌根的成交量均值
  价量背离      = 价格新高但成交量未新高（或反之），用最近 M 根判断
"""
import os
import sys
from collections import defaultdict

_HERE = os.path.dirname(os.path.abspath(__file__))
_ROOT = os.path.dirname(os.path.dirname(_HERE))
if _ROOT not in sys.path:
    sys.path.insert(0, _ROOT)

from src.analysis import base as B

DEFAULT = dict(rel_vol_win=20, divergence_win=20, session_stats=True)


def day_vwap(bars):
    """按日计算累计 VWAP 序列，返回与 bars 等长的 list"""
    out = [None] * len(bars)
    acc_v = 0.0
    acc_a = 0.0
    cur_day = None
    for i, b in enumerate(bars):
        if b['trade_date'] != cur_day:
            cur_day = b['trade_date']
            acc_v = acc_a = 0.0
        acc_v += b['vol'] or 0
        acc_a += b['amount'] or 0
        out[i] = (acc_a / acc_v) if acc_v else None
    return out


def relative_volume(bars, win):
    out = [None] * len(bars)
    vols = [b['vol'] or 0 for b in bars]
    for i in range(len(bars)):
        if i < win:
            continue
        base = sum(vols[i - win:i]) / win
        out[i] = (vols[i] / base) if base else None
    return out


def session_volume_stats(one_min):
    """按上午/下午统计量价特征"""
    by_day = defaultdict(list)
    for b in one_min:
        by_day[b['trade_date']].append(b)
    acc = defaultdict(list)
    for d, lst in by_day.items():
        lst.sort(key=lambda x: x['trade_time'])
        for ses in ('AM', 'PM'):
            seg = [x for x in lst if B.session_of(x['trade_time'][11:]) == ses]
            if len(seg) < 2:
                continue
            up = [x for x in seg if x['close'] >= x['open']]
            dn = [x for x in seg if x['close'] < x['open']]
            acc[ses].append(dict(
                vol=sum(x['vol'] or 0 for x in seg),
                amount=sum(x['amount'] or 0 for x in seg),
                up_cnt=len(up), dn_cnt=len(dn),
                up_vol=B.mean([x['vol'] for x in up]) or 0,
                dn_vol=B.mean([x['vol'] for x in dn]) or 0,
            ))
    out = {}
    for ses, vals in acc.items():
        out[ses] = dict(
            n=len(vals),
            avg_vol=B.mean([v['vol'] for v in vals]),
            avg_amount=B.mean([v['amount'] for v in vals]),
            up_ratio=B.mean([v['up_cnt'] / max(1, v['up_cnt'] + v['dn_cnt']) for v in vals]),
            up_vol_avg=B.mean([v['up_vol'] for v in vals]),
            dn_vol_avg=B.mean([v['dn_vol'] for v in vals]),
        )
    return out


def analyze(bars, one_min=None, params=None):
    p = dict(DEFAULT)
    if params:
        p.update(params)
    n = len(bars)
    result = dict(meta=B.meta(bars[0]['ts_code'] if bars else '', 'volume_price', p), n=n)
    if n < 5:
        result['error'] = '数据不足'
        return result

    # VWAP
    vw = day_vwap(bars)
    last = n - 1
    result['vwap_current_day'] = round(vw[last], 4) if vw[last] else None
    result['close_vs_vwap'] = (round(bars[last]['close'] / vw[last] - 1, 5)
                               if vw[last] else None)

    # 相对成交量
    rv = relative_volume(bars, p['rel_vol_win'])
    result['rel_volume_last'] = round(rv[last], 4) if rv[last] is not None else None

    # 成交额变化率：跳过成交额为 0 的根（如 14:59 收盘集合竞价空档）
    nz = [b for b in bars if (b['amount'] or 0) > 0]
    if len(nz) >= 2 and nz[-2]['amount']:
        result['amount_change_pct'] = round(
            (nz[-1]['amount'] or 0) / nz[-2]['amount'] - 1, 5)
        result['amount_change_note'] = '已跳过成交额为 0 的根（共 %d 根）' % (len(bars) - len(nz))
    else:
        result['amount_change_note'] = '无有效成交额对比'

    # 上涨/下跌成交量
    ups = [b for b in bars if b['close'] >= b['open']]
    dns = [b for b in bars if b['close'] < b['open']]
    uv = B.mean([b['vol'] for b in ups])
    dv = B.mean([b['vol'] for b in dns])
    result['up_vol_avg'] = round(uv, 1) if uv else None
    result['dn_vol_avg'] = round(dv, 1) if dv else None
    result['up_dn_vol_ratio'] = round(uv / dv, 3) if (uv and dv) else None

    # 价量背离：最近 win 根
    w = min(p['divergence_win'], n)
    seg = bars[-w:]
    highs = [b['high'] for b in seg]
    vols = [b['vol'] or 0 for b in seg]
    div = 'none'
    if len(seg) >= 5:
        price_new_high = highs[-1] >= max(highs[:-1]) if len(highs) > 1 else False
        vol_new_high = vols[-1] >= max(vols[:-1]) if len(vols) > 1 else False
        if price_new_high and not vol_new_high:
            div = 'bearish'          # 价新高量未新高
        elif (not price_new_high) and vols[-1] > 1.5 * (B.mean(vols[:-1]) or 0):
            div = 'bullish_vol_spike'  # 放量但价未新高
    result['divergence'] = div

    # 时段特征
    if one_min and p['session_stats']:
        result['session'] = session_volume_stats(one_min)

    ev = []
    if result['close_vs_vwap'] is not None:
        ev.append('收盘 %.4f vs 当日 VWAP %.4f，偏离 %+.2f%%'
                  % (bars[last]['close'], result['vwap_current_day'],
                     100 * result['close_vs_vwap']))
    if result['rel_volume_last'] is not None:
        ev.append('相对成交量 %.2f（%d 根均量基准，>1.5 放量，<0.7 缩量）'
                  % (result['rel_volume_last'], p['rel_vol_win']))
    if result['up_dn_vol_ratio'] is not None:
        ev.append('上涨根均量 / 下跌根均量 = %.2f（>1 上涨放量）'
                  % result['up_dn_vol_ratio'])
    if div != 'none':
        ev.append('价量背离：%s（最近 %d 根）'
                  % ({'bearish': '价格新高但成交量未新高',
                      'bullish_vol_spike': '放量但价格未新高'}[div], w))
    else:
        ev.append('最近 %d 根未检测到明显价量背离' % w)
    result['evidence'] = ev
    return result
