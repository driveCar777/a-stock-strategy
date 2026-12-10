# -*- coding: utf-8 -*-
"""DeepSeek API 最小连通性测试

只输出：环境变量存在性、请求成功与否、HTTP 状态、模型名、耗时、失败原因。
严禁输出 Key 内容。
"""
import os
import sys
import json
import time
import urllib.request
import urllib.error

WS = r'D:\DeepseekHarness\股票分析投资'
sys.path.insert(0, WS)

from advisor_decision import config as C

print('=' * 70)
print('DeepSeek API 连通性测试')
print('=' * 70)

# 1) 环境变量
print('\n[1] 环境变量')
key = C.get_deepseek_key()
src = C.get_deepseek_key_source()
print('  是否配置    : %s' % ('✅ 是' if key else '❌ 否'))
print('  变量名      : %s' % (src or '-'))
print('  Key 脱敏    : %s' % C.mask(key))
print('  Key 长度    : %d' % len(key))
print('  Base URL    : %s' % C.DEEPSEEK_BASE_URL)
print('  模型        : %s' % C.DEEPSEEK_MODEL)

if not key:
    print('\n❌ 未配置 Key，跳过连通性测试')
    sys.exit(1)

# 2) 连通性
print('\n[2] HTTP 请求（/chat/completions）')
url = C.DEEPSEEK_BASE_URL.rstrip('/') + '/chat/completions'
body = json.dumps({
    'model': C.DEEPSEEK_MODEL,
    'messages': [{'role': 'user', 'content': '只回复两个字：连通'}],
    'max_tokens': 10,
    'temperature': 0,
}).encode('utf-8')

req = urllib.request.Request(url, data=body, method='POST', headers={
    'Content-Type': 'application/json',
    'Authorization': 'Bearer ' + key,
})

t0 = time.time()
try:
    with urllib.request.urlopen(req, timeout=C.DEEPSEEK_TIMEOUT) as r:
        ms = int((time.time() - t0) * 1000)
        raw = r.read().decode('utf-8', 'ignore')
        js = json.loads(raw)
        print('  请求结果    : ✅ 成功')
        print('  HTTP 状态   : %s' % r.status)
        print('  耗时        : %d ms' % ms)
        print('  返回模型    : %s' % js.get('model', '-'))
        usage = js.get('usage') or {}
        print('  token 用量  : prompt=%s completion=%s total=%s'
              % (usage.get('prompt_tokens'), usage.get('completion_tokens'),
                 usage.get('total_tokens')))
        content = ((js.get('choices') or [{}])[0].get('message') or {}).get('content', '')
        print('  回复内容    : %s' % repr(content[:60]))
except urllib.error.HTTPError as e:
    ms = int((time.time() - t0) * 1000)
    err_body = ''
    try:
        err_body = e.read().decode('utf-8', 'ignore')[:300]
    except Exception:
        pass
    print('  请求结果    : ❌ 失败')
    print('  HTTP 状态   : %s' % e.code)
    print('  耗时        : %d ms' % ms)
    print('  失败原因    : %s' % err_body)
    sys.exit(2)
except Exception as e:
    ms = int((time.time() - t0) * 1000)
    print('  请求结果    : ❌ 异常')
    print('  耗时        : %d ms' % ms)
    print('  失败原因    : %r' % (e,))
    sys.exit(3)

print('\n✅ 连通性验证通过（本阶段不做新闻评分/AI决策）')
