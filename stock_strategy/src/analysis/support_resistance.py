# -*- coding: utf-8 -*-
"""支撑压力分析

方法：
  1. 用已确认枢轴点（high -> 压力，low -> 支撑）
  2. 价格区域聚类：相邻枢轴价差 <= tol(%) 归为同一区域
  3. 统计每个区域的：触及次数、触及后反弹/回落幅度、最近触及距今根数、被突破次数

重要：**历史支撑压力只描述过去，不构成未来买卖信号。**
"""
import os
import sys

_HERE = os.path.dirname(os.path.abspath(__file__))
_ROOT = os.path.dirname(os.path.dirname(_HERE))
if _ROOT not in sys.path:
    sys.path.insert(0, _ROOT)

from src.analysis import base as B

DEFAULT = dict(pivot_left=2, pivot_right=2, cluster_tol=0.006,
               max_zones=6, lookback_bars=500)


def cluster_prices(points, tol):
    """points: [(index, price, kind)]，按价格排序后聚类"""
    if not points:
        return []
    pts = sorted(points, key=lambda x: x[1])
    clusters = []
    cur = [pts[0]]
    for p in pts[1:]:
        if abs(p[1] - cur[-1][1]) / cur[-1][1] <= tol:
            cur.append(p)
        else:
            clusters.append(cur)
            cur = [p]
    clusters.append(cur)
    return clusters


def analyze(bars, params=None):
    p = dict(DEFAULT)
    if params:
        p.update(params)
    n = len(bars)
    result = dict(meta=B.meta(bars[0]['ts_code'] if bars else '', 'support_resistance', p),
                  n=n)
    if n < 10:
        result['error'] = '数据不足'
        return result

    start = max(0, n - p['lookback_bars'])
    sub = bars[start:]
    last = n - 1
    last_close = bars[-1]['close']

    ph = B.find_pivots(sub, p['pivot_left'], p['pivot_right'], 'high')
    pl = B.find_pivots(sub, p['pivot_left'], p['pivot_right'], 'low')

    # 使用全部已确认枢轴（sub 内索引 -> 全局索引）
    pts = []
    for i, v, c in ph:
        pts.append((start + i, v, 'resistance'))
    for i, v, c in pl:
        pts.append((start + i, v, 'support'))

    zones = []
    for cl in cluster_prices(pts, p['cluster_tol']):
        prices = [x[1] for x in cl]
        idxs = [x[0] for x in cl]
        kinds = [x[2] for x in cl]
        lo, hi = min(prices), max(prices)
        # 触及后表现：以该点为基准，向前 5 根后的变化
        after = []
        for i in idxs:
            k = i + 5
            if k < n and bars[i][('high' if kinds[0] == 'resistance' else 'low')]:
                base = prices[idxs.index(i)]
                after.append(bars[k]['close'] / base - 1)
        # 被突破次数：闭合价穿越区域
        breaks = 0
        for i in range(idxs[0] + 1, n):
            c0 = bars[i - 1]['close']
            c1 = bars[i]['close']
            if c0 is None or c1 is None:
                continue
            if (c0 < lo and c1 > hi) or (c0 > hi and c1 < lo):
                breaks += 1
        zones.append(dict(
            low=round(lo, 4), high=round(hi, 4),
            center=round((lo + hi) / 2, 4),
            touches=len(cl),
            kinds=sorted(set(kinds)),
            last_touch_index=max(idxs),
            last_touch_bars_ago=last - max(idxs),
            after_touch_avg=round(B.mean(after), 5) if after else None,
            break_count=breaks,
            distance_pct=round((last_close - (lo + hi) / 2) / ((lo + hi) / 2), 5),
            relation=('below_price' if (lo + hi) / 2 < last_close else 'above_price'),
        ))

    # 按触及次数排序，取前 N
    zones.sort(key=lambda z: (-z['touches'], z['last_touch_bars_ago']))
    zones = zones[:p['max_zones']]

    result['zones'] = zones
    result['current_price'] = last_close

    # 最近的有效区域
    supports = [z for z in zones if z['center'] < last_close]
    resistances = [z for z in zones if z['center'] >= last_close]
    result['nearest_support'] = max(supports, key=lambda z: z['center']) if supports else None
    result['nearest_resistance'] = min(resistances, key=lambda z: z['center']) if resistances else None

    ev = []
    ev.append('使用枢轴参数 left=%d right=%d，聚类容差 %.2f%%，样本 %d 根'
              % (p['pivot_left'], p['pivot_right'], 100 * p['cluster_tol'], n))
    ev.append('识别出 %d 个价格区域（按触及次数排序取前 %d）' % (len(zones), p['max_zones']))
    if result['nearest_support']:
        z = result['nearest_support']
        ev.append('最近支撑 %.4f~%.4f（触及 %d 次，距今 %d 根，距现价 %+.2f%%）'
                  % (z['low'], z['high'], z['touches'], z['last_touch_bars_ago'],
                     100 * z['distance_pct']))
    if result['nearest_resistance']:
        z = result['nearest_resistance']
        ev.append('最近压力 %.4f~%.4f（触及 %d 次，距今 %d 根，距现价 %+.2f%%）'
                  % (z['low'], z['high'], z['touches'], z['last_touch_bars_ago'],
                     100 * z['distance_pct']))
    ev.append('注意：以上仅为历史统计描述，不代表未来价格行为。')
    result['evidence'] = ev
    return result
