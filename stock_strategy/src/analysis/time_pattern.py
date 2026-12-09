# -*- coding: utf-8 -*-
"""时间规律分析

按 A 股交易时段统计（午休 11:31-13:00 不计入任何时段，也不计入时间间隔）：
  * 平均振幅
  * 成交额
  * 上涨/下跌频率
  * 局部反转次数
  * 波动持续时间

统计粒度：把每个交易时段再细分为若干子时段（如 09:30-10:00 / 10:00-10:30 ...）
"""
import os
import sys
from collections import defaultdict

_HERE = os.path.dirname(os.path.abspath(__file__))
_ROOT = os.path.dirname(os.path.dirname(_HERE))
if _ROOT not in sys.path:
    sys.path.insert(0, _ROOT)

from src.analysis import base as B

# 子时段划分（分钟）
SUB_SESSIONS = [
    ('09:30-10:00', 570, 600),
    ('10:00-10:30', 600, 630),
    ('10:30-11:00', 630, 660),
    ('11:00-11:30', 660, 690),
    ('13:00-13:30', 780, 810),
    ('13:30-14:00', 810, 840),
    ('14:00-14:30', 840, 870),
    ('14:30-15:00', 870, 900),
]


def analyze(one_min, params=None):
    p = dict(params or {})
    result = dict(meta=B.meta(one_min[0]['ts_code'] if one_min else '', 'time_pattern', p),
                  n=len(one_min))
    if not one_min:
        result['error'] = '无分钟数据'
        return result

    by_day = defaultdict(list)
    for b in one_min:
        by_day[b['trade_date']].append(b)

    stats = defaultdict(list)
    for d, lst in by_day.items():
        lst.sort(key=lambda x: x['trade_time'])
        for name, a, b_ in SUB_SESSIONS:
            seg = [x for x in lst if a <= B.hhmm_to_min(x['trade_time'][11:]) < b_]
            if len(seg) < 2:
                continue
            o = seg[0]['open']
            hi = max(x['high'] for x in seg)
            lo = min(x['low'] for x in seg)
            c = seg[-1]['close']
            up = sum(1 for x in seg if x['close'] >= x['open'])
            dn = sum(1 for x in seg if x['close'] < x['open'])
            # 局部反转：方向翻转次数
            rev = 0
            prev = None
            for x in seg:
                cur = 1 if x['close'] >= x['open'] else -1
                if prev is not None and cur != prev:
                    rev += 1
                prev = cur
            stats[name].append(dict(
                amp=(hi - lo) / o if o else None,
                amount=sum(x['amount'] or 0 for x in seg),
                vol=sum(x['vol'] or 0 for x in seg),
                up=up, dn=dn, ret=(c / o - 1) if o else None, rev=rev,
                bars=len(seg),
            ))

    rows = []
    for name, _a, _b in SUB_SESSIONS:
        vals = stats.get(name, [])
        if not vals:
            rows.append(dict(session=name, days=0))
            continue
        rows.append(dict(
            session=name,
            days=len(vals),
            avg_amp=round(B.mean([v['amp'] for v in vals]), 5),
            avg_amount=round(B.mean([v['amount'] for v in vals]), 1),
            avg_vol=round(B.mean([v['vol'] for v in vals]), 1),
            up_ratio=round(B.mean([v['up'] / max(1, v['up'] + v['dn']) for v in vals]), 4),
            avg_ret=round(B.mean([v['ret'] for v in vals]), 5),
            avg_reversals=round(B.mean([v['rev'] for v in vals]), 2),
            avg_bars=round(B.mean([v['bars'] for v in vals]), 1),
        ))

    result['sessions'] = rows

    # 汇总上午/下午
    def agg(prefixes):
        sub = [r for r in rows if r['session'].startswith(tuple(prefixes)) and r['days']]
        if not sub:
            return None
        return dict(
            avg_amp=round(B.mean([r['avg_amp'] for r in sub]), 5),
            avg_amount=round(B.mean([r['avg_amount'] for r in sub]), 1),
            up_ratio=round(B.mean([r['up_ratio'] for r in sub]), 4),
            avg_reversals=round(B.mean([r['avg_reversals'] for r in sub]), 2),
        )
    result['am'] = agg(['09', '10', '11'])
    result['pm'] = agg(['13', '14'])

    ev = []
    valid = [r for r in rows if r['days']]
    if valid:
        hi_amp = max(valid, key=lambda r: r['avg_amp'] or 0)
        hi_amt = max(valid, key=lambda r: r['avg_amount'] or 0)
        ev.append('振幅最大时段：%s（%.3f%%）' % (hi_amp['session'], 100 * hi_amp['avg_amp']))
        ev.append('成交额最大时段：%s（%.0f 元）' % (hi_amt['session'], hi_amt['avg_amount']))
    if result['am'] and result['pm']:
        ev.append('上午平均振幅 %.3f%% vs 下午 %.3f%%'
                  % (100 * result['am']['avg_amp'], 100 * result['pm']['avg_amp']))
        ev.append('上午上涨占比 %.1f%% vs 下午 %.1f%%'
                  % (100 * result['am']['up_ratio'], 100 * result['pm']['up_ratio']))
    ev.append('午休 11:31-13:00 已排除，不参与任何统计与间隔计算')
    result['evidence'] = ev
    return result
