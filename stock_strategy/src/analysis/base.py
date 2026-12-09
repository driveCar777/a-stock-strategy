# -*- coding: utf-8 -*-
"""分析基础：数据加载、A 股交易时段感知的重采样、枢轴点、统计工具

核心原则：
  * 原始数据只读
  * 所有指标只使用当前及之前的数据（无未来函数）
  * 枢轴点"确认"需要右侧 N 根，未确认的不能使用
"""
import os
import sys
import math
from collections import defaultdict

_HERE = os.path.dirname(os.path.abspath(__file__))
_ROOT = os.path.dirname(os.path.dirname(_HERE))
if _ROOT not in sys.path:
    sys.path.insert(0, _ROOT)

from config import settings as C

ALGO_VERSION = 'stage2-v1.0'

# ---- 交易时段（分钟数，便于计算）----
AM_OPEN = 9 * 60 + 30      # 570  09:30
AM_CLOSE = 11 * 60 + 30    # 690  11:30
PM_OPEN = 13 * 60          # 780  13:00（下午首根 1min 为 13:01）
PM_CLOSE = 15 * 60         # 900  15:00

PERIOD_MIN = {'1min': 1, '5min': 5, '15min': 15, '30min': 30, '60min': 60,
              'D': 240, 'W': 240 * 5}


def hhmm_to_min(s):
    """'09:30:00' -> 570"""
    return int(s[0:2]) * 60 + int(s[3:5])


def min_to_hhmm(m):
    return '%02d:%02d' % (m // 60, m % 60)


def load_bars(dao, ts_code, freq):
    """从数据库读取 K 线（升序）。返回 list[dict]"""
    if freq in ('1min', '5min', '15min', '30min', '60min'):
        return dao.get_minute(ts_code, freq, ascending=True)
    if freq == 'D':
        return dao.get_daily(ts_code)
    if freq == 'W':
        return resample_daily_to_weekly(dao.get_daily(ts_code))
    raise ValueError('unknown freq %s' % freq)


# ---------------------------------------------------------------- 重采样

def _bucket_end(t_min, period, session_open):
    """会话内按周期对齐的收盘分钟"""
    if t_min <= session_open:
        return session_open
    k = math.ceil((t_min - session_open) / period)
    return session_open + k * period


def resample_minute(bars_1min, period):
    """1min -> 更高周期，严格按 A 股交易时段切分

    规则（与官方 API 一致，已实测）：
      * 09:30 单独成一根（开盘集合竞价）
      * 上午 09:31~11:30 按 09:30 + k*period 对齐收盘
      * 下午 13:01~15:00 按 13:00 + k*period 对齐收盘
      * 午休 11:31~13:00 不参与
    """
    if not bars_1min:
        return []
    out = []
    by_day = defaultdict(list)
    for b in bars_1min:
        by_day[b['trade_date']].append(b)

    for d in sorted(by_day):
        lst = sorted(by_day[d], key=lambda x: x['trade_time'])
        buckets = defaultdict(list)
        for b in lst:
            t = hhmm_to_min(b['trade_time'][11:])
            if AM_OPEN <= t <= AM_CLOSE:
                bkt = _bucket_end(t, period, AM_OPEN)
            elif PM_OPEN < t <= PM_CLOSE:
                bkt = _bucket_end(t, period, PM_OPEN)
            else:
                continue          # 午休/越界丢弃
            buckets[bkt].append(b)
        for bkt in sorted(buckets):
            grp = sorted(buckets[bkt], key=lambda x: x['trade_time'])
            out.append(_merge_group(grp, d, min_to_hhmm(bkt), period))
    return out


def _merge_group(grp, trade_date, end_hm, period):
    first, last = grp[0], grp[-1]
    return dict(
        ts_code=first['ts_code'], freq='%dmin' % period, trade_date=trade_date,
        trade_time='%s %s:00' % (trade_date, end_hm),
        open=first['open'],
        high=max((x['high'] for x in grp if x['high'] is not None), default=None),
        low=min((x['low'] for x in grp if x['low'] is not None), default=None),
        close=last['close'],
        vol=sum((x['vol'] or 0) for x in grp),
        amount=sum((x['amount'] or 0) for x in grp),
        bar_count=len(grp),
    )


def resample_daily_to_weekly(daily):
    """日线 -> 周线：按自然周聚合（周一~周五）"""
    import datetime as dt
    if not daily:
        return []
    by_week = defaultdict(list)
    for d in daily:
        y, m, dd = map(int, d['trade_date'].split('-'))
        iso = dt.date(y, m, dd).isocalendar()
        by_week[(iso[0], iso[1])].append(d)
    out = []
    for (yw) in sorted(by_week):
        grp = sorted(by_week[yw], key=lambda x: x['trade_date'])
        f, l = grp[0], grp[-1]
        out.append(dict(ts_code=f['ts_code'], freq='W', trade_date=l['trade_date'],
                        trade_time=l['trade_date'] + ' 15:00:00',
                        open=f['open'], high=max(x['high'] for x in grp),
                        low=min(x['low'] for x in grp), close=l['close'],
                        vol=sum(x['vol'] for x in grp),
                        amount=sum(x['amount'] for x in grp),
                        bar_count=len(grp)))
    return out


def build_all_freqs(dao, ts_code):
    """从 1min 构建全部周期（优先复用库内已有，缺失则重采样）"""
    one = dao.get_minute(ts_code, '1min', ascending=True)
    out = {'1min': one, 'D': dao.get_daily(ts_code)}
    out['W'] = resample_daily_to_weekly(out['D'])
    for p in (5, 15, 30, 60):
        out['%dmin' % p] = resample_minute(one, p)
    return out


# ---------------------------------------------------------------- 枢轴点（无未来函数）

def find_pivots(bars, left=2, right=2, key='high'):
    """找出已确认的枢轴高/低点

    返回 [(index, price, confirm_index)]，其中 confirm_index = index + right。
    规则：bar[i].high 严格大于左右各 left/right 根的高点 -> 枢轴高。
    **只有 confirm_index 及其之后才能使用该枢轴点**。
    """
    n = len(bars)
    piv = []
    for i in range(left, n - right):
        v = bars[i][key]
        if v is None:
            continue
        ok = True
        for j in range(i - left, i):
            if bars[j][key] is not None and bars[j][key] >= v:
                ok = False
                break
        if not ok:
            continue
        for j in range(i + 1, i + right + 1):
            if bars[j][key] is not None and bars[j][key] >= v:
                ok = False
                break
        if ok:
            piv.append((i, v, i + right))
    return piv


def usable_pivots(pivots, at_index):
    """在 at_index 时刻可用的枢轴点（已确认且不是未来）"""
    return [(i, v) for (i, v, c) in pivots if c <= at_index]


# ---------------------------------------------------------------- 统计工具

def mean(xs):
    xs = [x for x in xs if x is not None]
    return sum(xs) / len(xs) if xs else None


def stdev(xs):
    xs = [x for x in xs if x is not None]
    if len(xs) < 2:
        return None
    m = sum(xs) / len(xs)
    return math.sqrt(sum((x - m) ** 2 for x in xs) / (len(xs) - 1))


def pct(a, b):
    """(b/a - 1)"""
    if a is None or b is None or a == 0:
        return None
    return b / a - 1


def linear_slope(ys):
    """最小二乘斜率（单位：值/根）"""
    ys = [y for y in ys if y is not None]
    n = len(ys)
    if n < 2:
        return None
    xm = (n - 1) / 2
    ym = sum(ys) / n
    num = sum((i - xm) * (ys[i] - ym) for i in range(n))
    den = sum((i - xm) ** 2 for i in range(n))
    return num / den if den else None


def meta(ts_code, freq, params):
    """计算结果元信息"""
    import datetime
    return dict(ts_code=ts_code, freq=freq, calc_time=datetime.datetime.now().strftime('%Y-%m-%d %H:%M:%S'),
                params=params, algo_version=ALGO_VERSION)


def session_of(hm):
    """'09:35' -> 'AM' / 'PM' / 'LUNCH'"""
    t = hhmm_to_min(hm)
    if AM_OPEN <= t <= AM_CLOSE:
        return 'AM'
    if PM_OPEN < t <= PM_CLOSE:
        return 'PM'
    return 'LUNCH'
