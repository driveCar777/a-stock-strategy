# -*- coding: utf-8 -*-
r"""真实 API 小样本测试（不输出 token）

测试：token_status / stk_mins / stk_auction / stk_auction_o / 日线接口探测
"""
import os
import sys
import json
import time
import datetime

ROOT = r'D:\DeepseekHarness\股票分析投资'
sys.path.insert(0, ROOT)
import apiclient as ac

OUT = os.path.join(ROOT, 'runtime')
os.makedirs(OUT, exist_ok=True)
result = {}


def safe(label, fn):
    t0 = time.time()
    try:
        r = fn()
        print('  [OK]   %-28s %.1fs' % (label, time.time() - t0))
        return r
    except PermissionError as e:
        print('  [PERM] %-28s %s' % (label, str(e)[:90]))
        return {'__error__': 'permission: %s' % str(e)[:120],
                '__type__': 'permission'}
    except Exception as e:
        print('  [ERR]  %-28s %s' % (label, str(e)[:90]))
        return {'__error__': str(e)[:150], '__type__': 'error'}


print('=' * 78)
print('真实 API 小样本测试')
print('=' * 78)

# ---------- 1. token_status ----------
print('\n[1] token_status（权限与到期）')
ts = safe('token_status', lambda: ac.call('token_status'))
if isinstance(ts, dict) and ts.get('fields'):
    row = dict(zip(ts['fields'], ts['items'][0])) if ts.get('items') else {}
    # 脱敏输出
    for k, v in row.items():
        print('    %-16s %s' % (k, str(v)[:60]))
    result['token_status'] = {k: str(v)[:80] for k, v in row.items()}
else:
    result['token_status'] = ts

# ---------- 2. stk_mins 分钟线 ----------
print('\n[2] stk_mins（分钟线，历史日期）')
CODE = '000001.SZ'
DAY = '2026-12-04'   # DB 有数据的日子（可交叉核对）
DAY2 = '2026-10-28'  # auction 缺口日
ms = safe('stk_mins 000001 2026-12-04',
          lambda: ac.call('stk_mins', {
              'ts_code': CODE, 'freq': '1min',
              'start_date': DAY + ' 09:00:00',
              'end_date': DAY + ' 15:30:00'}))
if isinstance(ms, dict) and ms.get('fields'):
    print('    fields: %s' % ms['fields'])
    print('    items:  %d 条' % len(ms.get('items') or []))
    if ms.get('items'):
        print('    首条: %s' % (ms['items'][0],))
        print('    末条: %s' % (ms['items'][-1],))
    result['stk_mins'] = dict(fields=ms['fields'],
                              n=len(ms.get('items') or []),
                              sample=(ms.get('items') or [None])[0])
else:
    result['stk_mins'] = ms

# ---------- 3. stk_mins 历史补数能力 ----------
print('\n[3] stk_mins 历史补数（2026-10-28）')
ms2 = safe('stk_mins 000001 2026-10-28',
           lambda: ac.call('stk_mins', {
               'ts_code': CODE, 'freq': '1min',
               'start_date': DAY2 + ' 09:00:00',
               'end_date': DAY2 + ' 15:30:00'}))
if isinstance(ms2, dict) and ms2.get('fields'):
    print('    items: %d 条' % len(ms2.get('items') or []))
    result['stk_mins_hist'] = dict(n=len(ms2.get('items') or []),
                                   ok=True)
else:
    result['stk_mins_hist'] = ms2

# ---------- 4. stk_auction ----------
print('\n[4] stk_auction（竞价明细）')
au = safe('stk_auction 2026-12-08',
          lambda: ac.call('stk_auction', {'trade_date': '20261208'}))
if isinstance(au, dict) and au.get('fields'):
    print('    fields: %s' % au['fields'])
    print('    items:  %d 条' % len(au.get('items') or []))
    result['stk_auction'] = dict(fields=au['fields'],
                                 n=len(au.get('items') or []))
else:
    result['stk_auction'] = au

# ---------- 5. stk_auction_o ----------
print('\n[5] stk_auction_o（竞价开收盘）')
ao = safe('stk_auction_o 2026-12-04',
          lambda: ac.call('stk_auction_o', {'trade_date': '20261204'}))
if isinstance(ao, dict) and ao.get('fields'):
    print('    fields: %s' % ao['fields'])
    print('    items:  %d 条' % len(ao.get('items') or []))
    result['stk_auction_o'] = dict(fields=ao['fields'],
                                   n=len(ao.get('items') or []))
else:
    result['stk_auction_o'] = ao

# ---------- 6. 日线接口探测 ----------
print('\n[6] 日线接口探测（尝试验证是否存在）')
daily_candidates = [
    ('daily', {'ts_code': CODE, 'start_date': '20261201',
               'end_date': '20261204'}),
    ('stk_daily', {'ts_code': CODE, 'start_date': '20261201',
                   'end_date': '20261204'}),
    ('daily_bar', {'ts_code': CODE, 'start_date': '20261201',
                   'end_date': '20261204'}),
    ('stk_daily_bar', {'ts_code': CODE, 'start_date': '20261201',
                       'end_date': '20261204'}),
    ('pro_bar', {'ts_code': CODE, 'freq': 'D',
                 'start_date': '20261201', 'end_date': '20261204'}),
]
daily_found = {}
for name, params in daily_candidates:
    try:
        r = ac.call(name, params, retries=1)
        ok = isinstance(r, dict) and r.get('fields')
        print('    %-16s %s' % (name, '✅ 存在 fields=%s n=%d'
                                % (r.get('fields'), len(r.get('items') or []))
                                if ok else '⚠️ 返回无 fields: %s'
                                % str(r)[:60]))
        daily_found[name] = dict(ok=bool(ok),
                                 fields=r.get('fields') if ok else None,
                                 n=len(r.get('items') or []) if ok else 0)
    except Exception as e:
        print('    %-16s ❌ %s' % (name, str(e)[:80]))
        daily_found[name] = dict(ok=False, error=str(e)[:100])
result['daily_probe'] = daily_found

# ---------- 7. 限流与空数据处理验证 ----------
print('\n[7] 空数据/无效代码处理')
empty = safe('stk_mins 无效代码',
             lambda: ac.call('stk_mins', {
                 'ts_code': '999999.SZ', 'freq': '1min',
                 'start_date': '20261204 09:00:00',
                 'end_date': '20261204 15:30:00'}))
result['empty_handling'] = dict(
    returned=('fields' in empty) if isinstance(empty, dict) else False,
    n=len((empty.get('items') or [])) if isinstance(empty, dict) else -1,
    error=empty.get('__error__') if isinstance(empty, dict) else None)

# ---------- 8. 连发3次测限流 ----------
print('\n[8] 连续请求限流测试（3次）')
t0 = time.time()
for i in range(3):
    try:
        ac.call('rt_k', {'ts_code': CODE}, retries=1)
        print('    第%d次 OK  %.2fs' % (i + 1, time.time() - t0))
    except Exception as e:
        print('    第%d次 失败 %s' % (i + 1, str(e)[:60]))
result['rate_limit_3calls_sec'] = round(time.time() - t0, 2)

p = os.path.join(OUT, 'api_real_probe.json')
json.dump(result, open(p, 'w', encoding='utf-8'),
          ensure_ascii=False, indent=1)
print('\n已写 %s' % p)
