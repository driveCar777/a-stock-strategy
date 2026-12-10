# -*- coding: utf-8 -*-
"""行情中心：在 live.py 基础上补齐元数据与新鲜度判断

新增字段：
  source, quote_timestamp, received_at, latency_ms,
  freshness_status, error_reason

原则：
  * 不使用旧报价作为当前有效行情
  * 任何失败都返回明确 error_reason，不静默
"""
import os
import sys
import time
import datetime

_HERE = os.path.dirname(os.path.abspath(__file__))
if os.path.dirname(_HERE) not in sys.path:
    sys.path.insert(0, os.path.dirname(_HERE))

# 新鲜度阈值（秒）
FRESH_MAX = 60        # 60 秒内视为新鲜
STALE_MAX = 300       # 60-300 秒视为过期但仍可参考
# > 300 秒视为失效


def _now():
    return datetime.datetime.now()


def quote(code, source='auto', timeout=5):
    """获取行情并附带完整元数据

    返回 dict，字段：
      ok, code, price, pre_close, open, high, low, vol, amount
      source, quote_timestamp, received_at, latency_ms,
      freshness_status, error_reason
    """
    received_at = _now()
    out = dict(ok=False, code=code, price=None, pre_close=None, open=None,
               high=None, low=None, vol=None, amount=None,
               source=source, quote_timestamp=None,
               received_at=received_at.strftime('%Y-%m-%d %H:%M:%S'),
               latency_ms=None, freshness_status='unknown', error_reason=None)

    t0 = time.time()
    try:
        import live
    except Exception as e:
        out['error_reason'] = 'import live 失败: %r' % e
        out['freshness_status'] = 'error'
        return out

    try:
        q = live.latest(code)
    except Exception as e:
        out['latency_ms'] = int((time.time() - t0) * 1000)
        out['error_reason'] = 'live.latest 异常: %r' % e
        out['freshness_status'] = 'error'
        return out

    out['latency_ms'] = int((time.time() - t0) * 1000)

    if not q:
        out['error_reason'] = '行情源返回空（可能停牌/代码错误/接口失败）'
        out['freshness_status'] = 'unavailable'
        return out

    # 填充字段
    out['price'] = q.get('price')
    out['pre_close'] = q.get('pre_close')
    out['open'] = q.get('open')
    out['high'] = q.get('high')
    out['low'] = q.get('low')
    out['vol'] = q.get('vol')
    out['amount'] = q.get('amount')
    out['source'] = q.get('source') or source

    # 报价时间戳：腾讯接口不带明确时间戳，用本机接收时间（明确标注）
    qt = q.get('quote_timestamp') or q.get('min_time')
    if qt:
        out['quote_timestamp'] = str(qt)
    else:
        out['quote_timestamp'] = None      # 明确表示"接口未提供"

    # 有效性检查
    if out['price'] is None or out['pre_close'] is None:
        out['error_reason'] = '关键字段缺失（price/pre_close）'
        out['freshness_status'] = 'invalid'
        return out
    if out['price'] <= 0 or out['pre_close'] <= 0:
        out['error_reason'] = '价格非正数'
        out['freshness_status'] = 'invalid'
        return out

    # 新鲜度：无交易所时间戳时，用延迟衡量
    if out['latency_ms'] is not None:
        if out['latency_ms'] < FRESH_MAX * 1000:
            out['freshness_status'] = 'fresh'
        elif out['latency_ms'] < STALE_MAX * 1000:
            out['freshness_status'] = 'stale'
        else:
            out['freshness_status'] = 'expired'
            out['error_reason'] = '请求延迟 %d ms 超过阈值' % out['latency_ms']
            return out

    out['ok'] = True
    return out


def is_usable(rec):
    """是否可用于买入判断"""
    return bool(rec and rec.get('ok') and rec.get('freshness_status') == 'fresh')


def format_line(rec):
    if not rec:
        return '无数据'
    if not rec.get('ok'):
        return '%s [%s] %s' % (rec.get('code'), rec.get('freshness_status'),
                               rec.get('error_reason'))
    ts = rec.get('quote_timestamp') or '(接口未提供)'
    return ('%s %.2f 昨收%.2f 开%.2f 源=%s 延迟%dms 新鲜度=%s 报价时间=%s'
            % (rec['code'], rec['price'], rec['pre_close'], rec['open'] or 0,
               rec['source'], rec['latency_ms'], rec['freshness_status'], ts))
