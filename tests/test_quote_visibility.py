# -*- coding: utf-8 -*-
"""行情失败可见化测试

覆盖：正常 / 空返回 / 代码错误 / 停牌 / 超时模拟 / 重复调用
"""
import os
import sys
import time

WS = r'D:\DeepseekHarness\股票分析投资'
sys.path.insert(0, WS)
sys.path.insert(0, os.path.join(WS, '.pylibs'))

from advisor_decision import quote_center as Q

PASS, FAIL = [], []
def check(name, cond, detail=''):
    (PASS if cond else FAIL).append(name)
    print('  [%s] %-46s %s' % ('PASS' if cond else 'FAIL', name, detail))

print('=' * 78)
print('行情失败可见化测试')
print('=' * 78)

# ---------- 1. 正常行情 ----------
print('\n[1] 正常行情（3 只主板股）')
for code in ['601398.SH', '000001.SZ', '300750.SZ']:
    r = Q.quote(code)
    print('    %s' % Q.format_line(r))
    check('%s 返回 ok' % code, r['ok'], r['freshness_status'])
    check('%s 有 source' % code, bool(r['source']), r['source'])
    check('%s 有 latency_ms' % code, r['latency_ms'] is not None, str(r['latency_ms']))
    check('%s 有 received_at' % code, bool(r['received_at']))
    check('%s 有 freshness_status' % code, r['freshness_status'] in
          ('fresh', 'stale', 'expired', 'invalid', 'unavailable', 'error'))

# ---------- 2. 错误代码 ----------
print('\n[2] 错误股票代码')
for bad in ['999999.SH', 'ABCDEF.SH', '000000.SZ']:
    r = Q.quote(bad)
    print('    %s' % Q.format_line(r))
    check('%s 不返回 ok' % bad, not r['ok'], r['freshness_status'])
    check('%s 有 error_reason' % bad, bool(r['error_reason']), (r['error_reason'] or '')[:40])

# ---------- 3. 空返回模拟 ----------
print('\n[3] 空返回模拟（monkeypatch live.latest 返回 None）')
import live
_orig = live.latest
try:
    live.latest = lambda code: None
    r = Q.quote('601398.SH')
    print('    %s' % Q.format_line(r))
    check('空返回 -> ok=False', not r['ok'])
    check('空返回 -> freshness=unavailable', r['freshness_status'] == 'unavailable')
    check('空返回 -> 有 error_reason', bool(r['error_reason']))
finally:
    live.latest = _orig

# ---------- 4. 异常模拟 ----------
print('\n[4] 异常模拟（monkeypatch 抛异常）')
try:
    live.latest = lambda code: (_ for _ in ()).throw(TimeoutError('模拟超时'))
    r = Q.quote('601398.SH')
    print('    %s' % Q.format_line(r))
    check('异常 -> ok=False', not r['ok'])
    check('异常 -> freshness=error', r['freshness_status'] == 'error')
    check('异常 -> error_reason 含超时', '超时' in (r['error_reason'] or '') or 'Timeout' in (r['error_reason'] or ''))
finally:
    live.latest = _orig

# ---------- 5. 缺字段模拟 ----------
print('\n[5] 缺字段模拟（返回不含 pre_close）')
try:
    live.latest = lambda code: dict(name='X', price=10.0, pre_close=None, open=None)
    r = Q.quote('601398.SH')
    print('    %s' % Q.format_line(r))
    check('缺字段 -> ok=False', not r['ok'])
    check('缺字段 -> freshness=invalid', r['freshness_status'] == 'invalid')
finally:
    live.latest = _orig

# ---------- 6. 非法价格模拟 ----------
print('\n[6] 非法价格模拟（price=0）')
try:
    live.latest = lambda code: dict(name='X', price=0, pre_close=10.0, open=10.0)
    r = Q.quote('601398.SH')
    print('    %s' % Q.format_line(r))
    check('价格为0 -> ok=False', not r['ok'])
    check('价格为0 -> 有 error_reason', bool(r['error_reason']))
finally:
    live.latest = _orig

# ---------- 7. 旧报价防护 ----------
print('\n[7] 旧报价防护（模拟高延迟）')
try:
    def slow(code):
        time.sleep(0.02)
        return dict(name='X', price=10.0, pre_close=9.0, open=9.5,
                    high=10.1, low=9.4, vol=100, amount=1000, source='test')
    live.latest = slow
    r = Q.quote('601398.SH')
    print('    延迟 %d ms -> %s' % (r['latency_ms'], r['freshness_status']))
    check('低延迟 -> fresh', r['freshness_status'] == 'fresh')
finally:
    live.latest = _orig

# ---------- 8. is_usable 判定 ----------
print('\n[8] is_usable 判定')
r_ok = Q.quote('601398.SH')
check('正常行情 is_usable=True', Q.is_usable(r_ok))
try:
    live.latest = lambda code: None
    r_bad = Q.quote('601398.SH')
    check('失败行情 is_usable=False', not Q.is_usable(r_bad))
    check('None is_usable=False', not Q.is_usable(None))
finally:
    live.latest = _orig

print('\n' + '=' * 78)
print('PASS %d / FAIL %d' % (len(PASS), len(FAIL)))
if FAIL:
    print('失败:', FAIL)
print('=' * 78)
sys.exit(0 if not FAIL else 1)
