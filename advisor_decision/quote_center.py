# -*- coding: utf-8 -*-
"""行情中心 v2：真实时间戳 + 严谨新鲜度判定

修正 v1 的核心错误：
  v1 用 latency_ms（请求耗时）判断 freshness_status='fresh'
  → 这是**错误**的：请求快 ≠ 行情新

真相（2026-12-10 实测）：
  腾讯接口 f[30] = '20261210131108' 就是行情时间戳
  原 live._tencent() 没有解析它，导致 quote_timestamp 恒为 None

v2 设计：
  1. 自己解析腾讯全部字段（含 f[30] 时间戳）
  2. 有真实时间戳 → 按 age 判定 fresh/stale/expired
  3. 无真实时间戳 → age_unverifiable（**绝不算 fresh**）
  4. 只有 fresh 才允许进入买入决策
"""
import os
import sys
import re
import time
import socket
import urllib.request
import datetime

_HERE = os.path.dirname(os.path.abspath(__file__))
if os.path.dirname(_HERE) not in sys.path:
    sys.path.insert(0, os.path.dirname(_HERE))

# 新鲜度阈值（按行情年龄，秒）
AGE_FRESH = 60          # <= 60s 新鲜
AGE_STALE = 300         # 60-300s 过期但仍可参考
                        # > 300s 失效

# 状态
ST_FRESH = 'fresh'
ST_STALE = 'stale'
ST_EXPIRED = 'expired'
ST_UNVERIFIABLE = 'age_unverifiable'   # 新增：无时间戳，无法验证年龄
ST_INVALID = 'invalid'
ST_UNAVAILABLE = 'unavailable'
ST_ERROR = 'error'

# 只有这些状态可以进入买入决策
TRADABLE_STATES = {ST_FRESH}

TENCENT_URL = 'https://qt.gtimg.cn/q='
UA = 'Mozilla/5.0 (Windows NT 10.0; Win64; x64)'


def _now():
    return datetime.datetime.now()


def _num(s):
    try:
        return float(s)
    except (TypeError, ValueError):
        return None


def _parse_tencent_time(s):
    """'20261210131108' -> datetime；非法返回 None"""
    s = (s or '').strip()
    if len(s) != 14 or not s.isdigit():
        return None
    try:
        return datetime.datetime.strptime(s, '%Y%m%d%H%M%S')
    except ValueError:
        return None


def _fetch_tencent(code, timeout=8):
    """直连腾讯，解析全部可用字段（含 f[30] 时间戳）"""
    cu = code.upper()
    if cu.endswith('.SZ'):
        sym = 'sz' + cu[:-3].lower()
    elif cu.endswith('.SH'):
        sym = 'sh' + cu[:-3].lower()
    elif cu.endswith('.BJ'):
        sym = 'bj' + cu[:-3].lower()
    else:
        return None, '代码后缀非法（需 .SH/.SZ/.BJ）'

    url = TENCENT_URL + sym
    req = urllib.request.Request(url, headers={'User-Agent': UA,
                                               'Referer': 'https://qt.gtimg.cn/'})
    try:
        raw = urllib.request.urlopen(req, timeout=timeout).read().decode('gbk', 'ignore')
    except (socket.timeout, TimeoutError):
        return None, '腾讯接口超时'
    except Exception as e:
        return None, '腾讯接口异常: %r' % (e,)

    line = raw.strip().split(';')[0]
    f = line.split('~')
    if len(f) < 40:
        return None, '腾讯返回字段不足（%d）' % len(f)

    quote_dt = _parse_tencent_time(f[30] if len(f) > 30 else '')

    return dict(
        name=f[1],
        price=_num(f[3]),
        pre_close=_num(f[4]),
        open=_num(f[5]),
        vol=_num(f[6]),
        quote_dt=quote_dt,
        quote_raw=(f[30] if len(f) > 30 else ''),
        high=_num(f[33]),
        low=_num(f[34]),
        amount=_num(f[37]),
        source='tencent',
    ), None


def _fetch_via_live(code):
    """兜底：走原 live.latest（无时间戳）"""
    try:
        import live
        q = live.latest(code)
        if not q:
            return None, 'live.latest 返回空'
        return dict(
            name=q.get('name'), price=q.get('price'), pre_close=q.get('pre_close'),
            open=q.get('open'), vol=q.get('vol'), amount=q.get('amount'),
            high=q.get('high'), low=q.get('low'),
            quote_dt=None, quote_raw='', source='live(no-ts)'), None
    except Exception as e:
        return None, 'live.latest 异常: %r' % (e,)


def quote(code, source='auto', timeout=8):
    """获取行情 + 完整可信度元数据

    返回 dict：
      ok            —— 是否拿到数据（不代表可用于交易）
      tradable      —— 是否可用于买入决策（仅 fresh）
      freshness_status
      quote_timestamp / quote_timestamp_raw / age_seconds
      received_at / latency_ms / source / error_reason
    """
    recv = _now()
    out = dict(
        ok=False, tradable=False, code=code,
        name=None, price=None, pre_close=None, open=None, high=None, low=None,
        vol=None, amount=None,
        source='-', 
        quote_timestamp=None, quote_timestamp_raw='', age_seconds=None,
        received_at=recv.strftime('%Y-%m-%d %H:%M:%S'),
        latency_ms=None,
        freshness_status=ST_UNVERIFIABLE,
        error_reason=None,
        source_latency_ms=None,
    )

    t0 = time.time()
    data = None
    err = None
    if source in ('auto', 'tencent'):
        data, err = _fetch_tencent(code, timeout)
    if data is None and source in ('auto', 'live'):
        data, err2 = _fetch_via_live(code)
        if data is None:
            err = (err + ' / ' if err else '') + (err2 or '')
    out['latency_ms'] = int((time.time() - t0) * 1000)

    if data is None:
        out['freshness_status'] = ST_UNAVAILABLE
        out['error_reason'] = err or '无可用行情源'
        return out

    # 填值
    for k in ('name', 'price', 'pre_close', 'open', 'high', 'low', 'vol', 'amount'):
        out[k] = data.get(k)
    out['source'] = data.get('source') or source
    out['quote_raw'] = data.get('quote_raw', '')

    # 时间戳
    qdt = data.get('quote_dt')
    if qdt is not None:
        out['quote_timestamp'] = qdt.strftime('%Y-%m-%d %H:%M:%S')
        out['quote_timestamp_raw'] = data.get('quote_raw', '')
        out['age_seconds'] = int((_now() - qdt).total_seconds())

    # 有效性
    if out['price'] is None or out['pre_close'] is None:
        out['freshness_status'] = ST_INVALID
        out['error_reason'] = '关键字段缺失（price/pre_close）'
        return out
    if out['price'] <= 0 or out['pre_close'] <= 0:
        out['freshness_status'] = ST_INVALID
        out['error_reason'] = '价格非正数'
        return out

    out['ok'] = True

    # ---- 新鲜度：必须基于真实时间戳 ----
    if qdt is None:
        # 无时间戳 → 无法验证年龄，绝不算 fresh
        out['freshness_status'] = ST_UNVERIFIABLE
        out['error_reason'] = ('行情源未提供时间戳，无法验证行情年龄；'
                               'latency=%dms 仅代表请求耗时，不代表行情新鲜' % out['latency_ms'])
        return out

    age = out['age_seconds']
    if age < -60:
        # 时间戳在未来（超过 1 分钟）→ 可疑
        out['freshness_status'] = ST_INVALID
        out['error_reason'] = '行情时间戳在未来（age=%ds），本机时钟可能不准' % age
        return out
    if age <= AGE_FRESH:
        out['freshness_status'] = ST_FRESH
        out['tradable'] = True
    elif age <= AGE_STALE:
        out['freshness_status'] = ST_STALE
        out['error_reason'] = '行情年龄 %ds 超过 %ds' % (age, AGE_FRESH)
    else:
        out['freshness_status'] = ST_EXPIRED
        out['error_reason'] = '行情年龄 %ds 超过 %ds，已失效' % (age, AGE_STALE)
    return out


def is_usable(rec):
    """是否可用于**买入决策**（必须 fresh 且 tradable）"""
    return bool(rec and rec.get('ok') and rec.get('tradable')
                and rec.get('freshness_status') == ST_FRESH)


def format_line(rec):
    if not rec:
        return '无数据'
    if not rec.get('ok'):
        return '%s [%s] %s' % (rec.get('code'), rec.get('freshness_status'),
                               rec.get('error_reason'))
    ts = rec.get('quote_timestamp') or '(源未提供)'
    return ('%s %.2f 昨收%.2f 开%.2f | 源=%s 报价时间=%s 年龄=%s 延迟=%dms 状态=%s%s'
            % (rec['code'], rec['price'], rec['pre_close'], rec['open'] or 0,
               rec['source'], ts,
               ('%ds' % rec['age_seconds']) if rec.get('age_seconds') is not None else '-',
               rec['latency_ms'], rec['freshness_status'],
               ('  ⚠️ ' + rec['error_reason']) if rec.get('error_reason') else ''))
