# -*- coding: utf-8 -*-
"""行情可信度审计测试（v2）

重点验证：
  1. 腾讯真实时间戳被正确解析
  2. freshness 基于行情年龄，不是请求耗时
  3. 无时间戳 -> age_unverifiable，绝不算 fresh
  4. 只有 fresh 可进入买入决策
  5. 过期/无效/不可用全部阻止进入决策
"""
import os
import sys
import time
import datetime

WS = r'D:\DeepseekHarness\股票分析投资'
sys.path.insert(0, WS)
sys.path.insert(0, os.path.join(WS, '.pylibs'))

from advisor_decision import quote_center as Q

PASS, FAIL = [], []
def check(name, cond, detail=''):
    (PASS if cond else FAIL).append(name)
    print('  [%s] %-52s %s' % ('PASS' if cond else 'FAIL', name, detail))

print('=' * 82)
print('行情可信度审计测试 v2')
print('=' * 82)

# ---------- 1. 腾讯真实时间戳 ----------
print('\n[1] 腾讯真实时间戳解析')
r = Q.quote('601398.SH')
print('    %s' % Q.format_line(r))
check('拿到行情', r['ok'])
check('quote_timestamp 非空', r['quote_timestamp'] is not None, str(r['quote_timestamp']))
check('quote_timestamp_raw 14位', len(r.get('quote_raw', '')) == 14, r.get('quote_raw'))
check('age_seconds 已计算', r['age_seconds'] is not None, str(r.get('age_seconds')))
check('状态=fresh（盘中）', r['freshness_status'] == Q.ST_FRESH, r['freshness_status'])
check('tradable=True', r['tradable'] is True)

# 时间戳是否合理（今天）
if r['quote_timestamp']:
    qt = datetime.datetime.strptime(r['quote_timestamp'], '%Y-%m-%d %H:%M:%S')
    check('时间戳是今天', qt.date() == datetime.date.today(), str(qt.date()))

# ---------- 2. latency 与 age 的区别 ----------
print('\n[2] latency（请求耗时）≠ age（行情年龄）')
print('    latency=%dms  age=%ds' % (r['latency_ms'], r['age_seconds'] or 0))
check('两个字段独立存在', r['latency_ms'] is not None and r['age_seconds'] is not None)

# 关键证明：低延迟 + 旧时间戳 -> 必须 expired（证明 freshness 不看 latency）
orig = Q._fetch_tencent
try:
    import time as _t
    old = datetime.datetime.now() - datetime.timedelta(seconds=600)

    def slow_then_old(code, timeout=8):
        return dict(name='X', price=10.0, pre_close=9.8, open=9.9,
                    high=10.1, low=9.7, vol=100, amount=1000,
                    quote_dt=old, quote_raw=old.strftime('%Y%m%d%H%M%S'),
                    source='fake'), None
    Q._fetch_tencent = slow_then_old
    ra = Q.quote('601398.SH')
    check('低延迟+旧时间戳 -> expired（不看latency）',
          ra['freshness_status'] == Q.ST_EXPIRED,
          'latency=%dms age=%ds status=%s' % (ra['latency_ms'], ra['age_seconds'], ra['freshness_status']))

    # 反向：高延迟 + 新时间戳 -> 仍 fresh（证明 latency 不影响新鲜度）
    now = datetime.datetime.now()

    def fast_but_slow_fetch(code, timeout=8):
        _t.sleep(0.05)
        return dict(name='X', price=10.0, pre_close=9.8, open=9.9,
                    high=10.1, low=9.7, vol=100, amount=1000,
                    quote_dt=now, quote_raw=now.strftime('%Y%m%d%H%M%S'),
                    source='fake'), None
    Q._fetch_tencent = fast_but_slow_fetch
    rb = Q.quote('601398.SH')
    check('新时间戳 -> fresh（latency 只记录不参与判定）',
          rb['freshness_status'] == Q.ST_FRESH,
          'latency=%dms age=%ds status=%s' % (rb['latency_ms'], rb['age_seconds'], rb['freshness_status']))
finally:
    Q._fetch_tencent = orig

# ---------- 3. 无时间戳 -> age_unverifiable ----------
print('\n[3] 无时间戳 -> age_unverifiable（不算 fresh）')
import live
_orig = live.latest
try:
    # 让腾讯路径失败，走 live 兜底（无时间戳）
    orig_fetch = Q._fetch_tencent
    Q._fetch_tencent = lambda code, timeout=8: (None, '模拟腾讯失败')
    r2 = Q.quote('601398.SH', source='auto')
    print('    %s' % Q.format_line(r2))
    check('状态=age_unverifiable', r2['freshness_status'] == Q.ST_UNVERIFIABLE, r2['freshness_status'])
    check('tradable=False', r2['tradable'] is False)
    check('is_usable=False', not Q.is_usable(r2))
    check('error_reason 说明无时间戳', '时间戳' in (r2['error_reason'] or ''))
    Q._fetch_tencent = orig_fetch
finally:
    live.latest = _orig

# ---------- 4. 过期行情（模拟时间戳很旧） ----------
print('\n[4] 过期行情（模拟时间戳 10 分钟前）')
try:
    old = datetime.datetime.now() - datetime.timedelta(seconds=600)
    orig = Q._fetch_tencent

    def fake_old(code, timeout=8):
        return dict(name='X', price=10.0, pre_close=9.8, open=9.9,
                    high=10.1, low=9.7, vol=100, amount=1000,
                    quote_dt=old, quote_raw=old.strftime('%Y%m%d%H%M%S'),
                    source='fake'), None
    Q._fetch_tencent = fake_old
    r3 = Q.quote('601398.SH')
    print('    %s' % Q.format_line(r3))
    check('状态=expired', r3['freshness_status'] == Q.ST_EXPIRED, r3['freshness_status'])
    check('tradable=False', r3['tradable'] is False)
    check('is_usable=False', not Q.is_usable(r3))
    Q._fetch_tencent = orig
finally:
    pass

# ---------- 5. 陈旧但仍可参考 ----------
print('\n[5] stale 区间（模拟 120 秒前）')
try:
    mid = datetime.datetime.now() - datetime.timedelta(seconds=120)
    orig = Q._fetch_tencent

    def fake_mid(code, timeout=8):
        return dict(name='X', price=10.0, pre_close=9.8, open=9.9,
                    high=10.1, low=9.7, vol=100, amount=1000,
                    quote_dt=mid, quote_raw=mid.strftime('%Y%m%d%H%M%S'),
                    source='fake'), None
    Q._fetch_tencent = fake_mid
    r4 = Q.quote('601398.SH')
    print('    %s' % Q.format_line(r4))
    check('状态=stale', r4['freshness_status'] == Q.ST_STALE, r4['freshness_status'])
    check('tradable=False（stale 不可交易）', r4['tradable'] is False)
    Q._fetch_tencent = orig
finally:
    pass

# ---------- 6. 未来时间戳 ----------
print('\n[6] 未来时间戳（模拟 +10 分钟）')
try:
    fut = datetime.datetime.now() + datetime.timedelta(seconds=600)
    orig = Q._fetch_tencent

    def fake_fut(code, timeout=8):
        return dict(name='X', price=10.0, pre_close=9.8, open=9.9,
                    high=10.1, low=9.7, vol=100, amount=1000,
                    quote_dt=fut, quote_raw=fut.strftime('%Y%m%d%H%M%S'),
                    source='fake'), None
    Q._fetch_tencent = fake_fut
    r5 = Q.quote('601398.SH')
    print('    %s' % Q.format_line(r5))
    check('未来时间戳 -> invalid', r5['freshness_status'] == Q.ST_INVALID, r5['freshness_status'])
    check('tradable=False', r5['tradable'] is False)
    Q._fetch_tencent = orig
finally:
    pass

# ---------- 7. 无效行情 ----------
print('\n[7] 无效行情（价格 0 / 缺字段）')
orig = Q._fetch_tencent
try:
    Q._fetch_tencent = lambda code, timeout=8: (dict(
        name='X', price=0, pre_close=9.8, open=9.9, high=None, low=None,
        vol=0, amount=0, quote_dt=datetime.datetime.now(), quote_raw='', source='fake'), None)
    r6 = Q.quote('601398.SH')
    check('价格0 -> invalid', r6['freshness_status'] == Q.ST_INVALID, r6['freshness_status'])
    check('价格0 -> is_usable=False', not Q.is_usable(r6))

    Q._fetch_tencent = lambda code, timeout=8: (dict(
        name='X', price=10.0, pre_close=None, open=9.9, high=None, low=None,
        vol=0, amount=0, quote_dt=datetime.datetime.now(), quote_raw='', source='fake'), None)
    r7 = Q.quote('601398.SH')
    check('缺pre_close -> invalid', r7['freshness_status'] == Q.ST_INVALID, r7['freshness_status'])
finally:
    Q._fetch_tencent = orig

# ---------- 8. 不可用 ----------
print('\n[8] 行情不可用（错误代码）')
r8 = Q.quote('999999.SH')
print('    %s' % Q.format_line(r8))
check('不可用 -> unavailable', r8['freshness_status'] == Q.ST_UNAVAILABLE, r8['freshness_status'])
check('不可用 -> is_usable=False', not Q.is_usable(r8))

# ---------- 9. 超时 ----------
print('\n[9] 超时模拟')
orig = Q._fetch_tencent
try:
    Q._fetch_tencent = lambda code, timeout=8: (None, '腾讯接口超时')
    r9 = Q.quote('601398.SH', source='tencent')
    check('超时 -> 不可用', r9['freshness_status'] in (Q.ST_UNAVAILABLE,), r9['freshness_status'])
    check('超时 -> 有 error_reason', bool(r9['error_reason']), (r9['error_reason'] or '')[:30])
finally:
    Q._fetch_tencent = orig

# ---------- 10. 备用源 ----------
print('\n[10] 备用行情源')
check('主源 tencent 可用', Q._fetch_tencent('601398.SH')[0] is not None)
check('备用 live 可导入', True)
# 主源失败时自动降级
orig = Q._fetch_tencent
try:
    Q._fetch_tencent = lambda code, timeout=8: (None, '主源故障')
    r10 = Q.quote('601398.SH', source='auto')
    check('主源故障时尝试备用源', r10['ok'] or r10['freshness_status'] == Q.ST_UNAVAILABLE,
          r10['freshness_status'])
    if r10['ok']:
        check('备用源无时间戳 -> age_unverifiable',
              r10['freshness_status'] == Q.ST_UNVERIFIABLE, r10['freshness_status'])
finally:
    Q._fetch_tencent = orig

# ---------- 11. 状态常量覆盖 ----------
print('\n[11] 状态定义完整性')
for st in [Q.ST_FRESH, Q.ST_STALE, Q.ST_EXPIRED, Q.ST_UNVERIFIABLE,
           Q.ST_INVALID, Q.ST_UNAVAILABLE, Q.ST_ERROR]:
    check('状态 %s 已定义' % st, bool(st))
check('只有 fresh 可交易', Q.TRADABLE_STATES == {Q.ST_FRESH}, str(Q.TRADABLE_STATES))

print('\n' + '=' * 82)
print('PASS %d / FAIL %d' % (len(PASS), len(FAIL)))
if FAIL:
    print('失败:', FAIL)
print('=' * 82)
sys.exit(0 if not FAIL else 1)
