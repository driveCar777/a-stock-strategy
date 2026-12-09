# -*- coding: utf-8 -*-
"""数据标准化与日线聚合

规范化要点：
  * 股票代码统一为 6位数字.交易所
  * 时间统一为 'YYYY-MM-DD HH:MM:SS'
  * 分钟数据统一升序
  * 去重（同一 ts_code/freq/trade_time 只保留一条）
  * 检测缺失分钟、午休、非交易时段
  * 日线聚合：open=首根open, high=max, low=min, close=末根close, vol/amount=求和
  * 不擅自复权，adj_type 固定 'none'
"""
import os
import sys
import datetime
from collections import defaultdict

_HERE = os.path.dirname(os.path.abspath(__file__))
_ROOT = os.path.dirname(os.path.dirname(_HERE))
if _ROOT not in sys.path:
    sys.path.insert(0, _ROOT)
from config import settings as C

EXCHANGE_SUFFIX = {
    '6': 'SH', '5': 'SH', '9': 'SH',
    '0': 'SZ', '3': 'SZ', '1': 'SZ', '2': 'SZ',
    '4': 'BJ', '8': 'BJ',
}


def normalize_code(code):
    """任意格式 -> '000001.SZ' 形式；无法识别返回 None"""
    if code is None:
        return None
    s = str(code).strip().upper().replace('_', '.')
    if '.' in s:
        a, b = s.split('.', 1)
        if b in ('SH', 'SZ', 'BJ'):
            return '%06d.%s' % (int(a), b) if a.isdigit() else s
        if a in ('SH', 'SZ', 'BJ') and b.isdigit():
            return '%06d.%s' % (int(b), a)
        return s
    low = s.lower()
    if low.startswith(('sh', 'sz', 'bj')):
        return normalize_code(low[2:] + '.' + low[:2])
    if s.isdigit() and len(s) == 6:
        return '%s.%s' % (s, EXCHANGE_SUFFIX.get(s[0], 'SZ'))
    return s


def board_of(ts_code):
    c = ts_code.split('.')[0]
    if c.startswith(('600', '601', '603', '605')):
        return 'main_sh'
    if c.startswith(('000', '001', '002', '003')):
        return 'main_sz'
    if c.startswith(('300', '301')):
        return 'gem'
    if c.startswith('688'):
        return 'star'
    if c.startswith(('8', '4', '9')):
        return 'bse'
    return 'unknown'


def norm_time(t):
    """'2026-12-08 09:30:00' / '20261208093000' 等 -> 标准格式"""
    if t is None:
        return None
    s = str(t).strip()
    if len(s) == 14 and s.isdigit():
        return '%s-%s-%s %s:%s:%s' % (s[:4], s[4:6], s[6:8], s[8:10], s[10:12], s[12:14])
    if len(s) == 12 and s.isdigit():
        return '%s-%s-%s %s:%s:00' % (s[:4], s[4:6], s[6:8], s[8:10], s[10:12])
    if len(s) == 16:
        return s + ':00'
    if len(s) == 10:
        return s + ' 00:00:00'
    return s


def in_session(dt):
    """判断时间是否在 A 股交易时段内"""
    hm = dt[11:16]
    for a, b in C.SESSIONS:
        if a <= hm <= b:
            return True
    return False


def minute_rows_from_api(data, ts_code, freq, source='stk_mins'):
    """把 API 返回的 minute data 转成规范行（升序、去重）"""
    flds = data.get('fields') or []
    items = data.get('items') or []
    if not flds or not items:
        return []
    idx = {f: i for i, f in enumerate(flds)}
    now = datetime.datetime.now().strftime('%Y-%m-%d %H:%M:%S')
    seen = {}
    for it in items:
        try:
            tt = norm_time(it[idx['trade_time']])
            dt = datetime.datetime.strptime(tt, '%Y-%m-%d %H:%M:%S')
        except Exception:
            continue
        r = dict(ts_code=ts_code, freq=freq, trade_time=tt,
                 trade_date=tt[:10],
                 open=_f(it, idx, 'open'), high=_f(it, idx, 'high'),
                 low=_f(it, idx, 'low'), close=_f(it, idx, 'close'),
                 vol=_f(it, idx, 'vol'), amount=_f(it, idx, 'amount'),
                 source=source, fetched_at=now)
        seen[(ts_code, freq, tt)] = r
    return sorted(seen.values(), key=lambda x: x['trade_time'])


def _f(it, idx, name):
    i = idx.get(name)
    if i is None or i >= len(it):
        return None
    v = it[i]
    try:
        return float(v)
    except (TypeError, ValueError):
        return None


def check_minute_rows(rows, freq='1min'):
    """返回问题列表 [(trade_date, issue_type, severity, detail)]"""
    issues = []
    by_date = defaultdict(list)
    for r in rows:
        by_date[r['trade_date']].append(r)

    for d, lst in sorted(by_date.items()):
        lst.sort(key=lambda x: x['trade_time'])
        # 重复
        seen = set()
        for r in lst:
            if r['trade_time'] in seen:
                issues.append((d, 'duplicate_timestamp', 'error', r['trade_time']))
            seen.add(r['trade_time'])
        # 非交易时段
        outside = [r['trade_time'] for r in lst if not in_session(r['trade_time'])]
        if outside:
            issues.append((d, 'outside_session', 'warn',
                           '%d 根落在交易时段外，如 %s' % (len(outside), outside[0])))
        # 上午/下午覆盖
        has_am = any(r['trade_time'][11:16] <= '11:30' for r in lst)
        has_pm = any(r['trade_time'][11:16] >= '13:00' for r in lst)
        if not has_am:
            issues.append((d, 'missing_session_am', 'error', '缺少上午数据'))
        if not has_pm:
            issues.append((d, 'missing_session_pm', 'error', '缺少下午数据'))
        # 数量
        if freq == '1min':
            n = len(lst)
            if n != C.EXPECTED_1MIN_PER_DAY:
                issues.append((d, 'minute_count', 'warn',
                               '1min 实际 %d 根，期望 %d 根' % (n, C.EXPECTED_1MIN_PER_DAY)))
        # OHLC 合理性
        for r in lst:
            o, h, l, c = r['open'], r['high'], r['low'], r['close']
            if None in (o, h, l, c):
                issues.append((d, 'ohlc_null', 'error', r['trade_time']))
                continue
            if not (l <= min(o, c) <= max(o, c) <= h):
                issues.append((d, 'ohlc_invalid', 'error',
                               '%s O=%.2f H=%.2f L=%.2f C=%.2f' % (r['trade_time'], o, h, l, c)))
            if min(o, h, l, c) <= C.PRICE_MIN:
                issues.append((d, 'price_outlier', 'warn',
                               '%s 价格异常低 %.4f' % (r['trade_time'], min(o, h, l, c))))
            if r['vol'] is not None and (r['vol'] < 0 or r['vol'] > C.VOL_MAX_SINGLE_MIN):
                issues.append((d, 'vol_outlier', 'warn',
                               '%s 成交量异常 %s' % (r['trade_time'], r['vol'])))
    return issues


def aggregate_daily(rows):
    """分钟 -> 日线（升序输入）"""
    by_date = defaultdict(list)
    for r in rows:
        by_date[r['trade_date']].append(r)
    out = []
    now = datetime.datetime.now().strftime('%Y-%m-%d %H:%M:%S')
    for d, lst in sorted(by_date.items()):
        lst.sort(key=lambda x: x['trade_time'])
        first, last = lst[0], lst[-1]
        hi = max((r['high'] for r in lst if r['high'] is not None), default=None)
        lo = min((r['low'] for r in lst if r['low'] is not None), default=None)
        vol = sum((r['vol'] or 0) for r in lst)
        amt = sum((r['amount'] or 0) for r in lst)
        out.append(dict(ts_code=first['ts_code'], trade_date=d,
                        open=first['open'], high=hi, low=lo, close=last['close'],
                        vol=vol, amount=amt,
                        source='aggregated_from_1min', adj_type='none',
                        bar_count=len(lst), created_at=now))
    return out
