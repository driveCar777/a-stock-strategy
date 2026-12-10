# -*- coding: utf-8 -*-
"""DeepSeek Key 规范化验证（任务3）

验证：
  1. 环境变量优先级
  2. 注册表兜底
  3. 新进程可读
  4. 旧变量名兼容
  5. API 连通性
全程不输出 Key 内容。
"""
import os
import sys
import subprocess
import json
import time
import urllib.request
import urllib.error

WS = r'D:\DeepseekHarness\股票分析投资'
PY = r'C:\Users\Phoenix\.dsh\dsh-runtimes\dsh-primary-runtime\dependencies\python\python.exe'
sys.path.insert(0, WS)

from advisor_decision import config as C

PASS, FAIL = [], []
def check(name, cond, detail=''):
    (PASS if cond else FAIL).append(name)
    print('  [%s] %-50s %s' % ('PASS' if cond else 'FAIL', name, detail))

print('=' * 80)
print('DeepSeek Key 规范化验证')
print('=' * 80)

# ---------- 1. 读取位置 ----------
print('\n[1] 代码中读取 Key 的位置（静态扫描）')
import glob, re
locations = []
for pat in ['*.py', 'advisor_decision/*.py', 'deploy/*.py', 'tests/*.py']:
    for f in glob.glob(os.path.join(WS, pat)):
        try:
            t = open(f, encoding='utf-8', errors='ignore').read()
        except Exception:
            continue
        if re.search(r'DEEPSEEK_API_KEY|DeepseekAPI|get_deepseek_key', t):
            locations.append(os.path.relpath(f, WS))
for l in sorted(set(locations)):
    print('    %s' % l)
check('读取位置已集中到 config.py', 'advisor_decision\\config.py' in locations or
      'advisor_decision/config.py' in locations)

# ---------- 2. 优先级 ----------
print('\n[2] 环境变量优先级')
print('    当前来源: %s' % C.get_deepseek_key_source())
check('能读到 Key', bool(C.get_deepseek_key()))
check('来源可识别', C.get_deepseek_key_source() is not None,
      str(C.get_deepseek_key_source()))

# 模拟设置标准名
if not os.environ.get('DEEPSEEK_API_KEY'):
    cur = C.get_deepseek_key()
    if cur:
        os.environ['DEEPSEEK_API_KEY'] = cur
        src = C.get_deepseek_key_source()
        check('设置 DEEPSEEK_API_KEY 后优先使用它', src == 'DEEPSEEK_API_KEY', str(src))
        del os.environ['DEEPSEEK_API_KEY']
    else:
        check('设置 DEEPSEEK_API_KEY 后优先使用它', False, '当前无可用 Key')

# ---------- 3. 注册表兜底 ----------
print('\n[3] 注册表兜底（模拟进程无环境变量）')
saved = {k: os.environ.pop(k) for k in C.DEEPSEEK_KEY_NAMES if k in os.environ}
C._REGISTRY_CACHE['done'] = False
try:
    k = C.get_deepseek_key()
    src = C.get_deepseek_key_source()
    print('    来源: %s' % src)
    check('无环境变量时注册表可兜底', bool(k))
    check('来源标注为 registry', (src or '').endswith('(registry)'), str(src))
finally:
    for k2, v in saved.items():
        os.environ[k2] = v
    C._REGISTRY_CACHE['done'] = False

# ---------- 4. 新进程可读 ----------
print('\n[4] 新进程继承验证')
code = '''
import sys
sys.path.insert(0, r"%s")
from advisor_decision import config as C
k = C.get_deepseek_key()
print("HAS=", bool(k))
print("LEN=", len(k))
print("SRC=", C.get_deepseek_key_source())
''' % WS
env2 = {k: v for k, v in os.environ.items() if k not in C.DEEPSEEK_KEY_NAMES}
r = subprocess.run([PY, '-c', code], capture_output=True, text=True, env=env2, timeout=60)
out = r.stdout.strip()
print('    子进程输出: %s' % out.replace('\n', ' | '))
check('新进程（无环境变量）仍能读到', 'HAS= True' in out, out.replace('\n', ' '))
check('新进程来源=registry', 'registry' in out)

# ---------- 5. 旧变量名兼容 ----------
print('\n[5] 旧变量名兼容')
saved2 = {k: os.environ.pop(k) for k in C.DEEPSEEK_KEY_NAMES if k in os.environ}
C._REGISTRY_CACHE['done'] = False
try:
    rk = C.get_deepseek_key()
    if rk:
        os.environ['DeepseekAPI'] = rk
        got = C.get_deepseek_key()
        check('仅设 DeepseekAPI 时能读到', bool(got))
        check('DeepseekAPI 来源正确', C.get_deepseek_key_source() == 'DeepseekAPI',
              str(C.get_deepseek_key_source()))
finally:
    for k2, v in saved2.items():
        os.environ[k2] = v
    C._REGISTRY_CACHE['done'] = False

# ---------- 6. API 连通性 ----------
print('\n[6] DeepSeek API 连通性')
key = C.get_deepseek_key()
if not key:
    check('API 连通性', False, '无 Key')
else:
    url = C.DEEPSEEK_BASE_URL.rstrip('/') + '/chat/completions'
    body = json.dumps({'model': C.DEEPSEEK_MODEL,
                       'messages': [{'role': 'user', 'content': '回复两个字：通过'}],
                       'max_tokens': 10, 'temperature': 0}).encode()
    req = urllib.request.Request(url, data=body, method='POST', headers={
        'Content-Type': 'application/json', 'Authorization': 'Bearer ' + key})
    t0 = time.time()
    try:
        with urllib.request.urlopen(req, timeout=30) as resp:
            ms = int((time.time() - t0) * 1000)
            js = json.loads(resp.read().decode('utf-8', 'ignore'))
            print('    HTTP %s  模型=%s  耗时=%dms' % (resp.status, js.get('model'), ms))
            check('API 返回 200', resp.status == 200)
            check('返回模型名', bool(js.get('model')), js.get('model'))
            check('耗时 < 5s', ms < 5000, '%dms' % ms)
    except urllib.error.HTTPError as e:
        check('API 返回 200', False, 'HTTP %s' % e.code)
    except Exception as e:
        check('API 返回 200', False, repr(e)[:60])

# ---------- 7. 安全 ----------
print('\n[7] 安全验证')
check('代码中无硬编码 Key', 'sk-' not in open(
    os.path.join(WS, 'advisor_decision', 'config.py'), encoding='utf-8').read())
check('config.py 不打印 Key', 'print(' not in open(
    os.path.join(WS, 'advisor_decision', 'config.py'), encoding='utf-8').read())

print('\n' + '=' * 80)
print('PASS %d / FAIL %d' % (len(PASS), len(FAIL)))
if FAIL:
    print('失败:', FAIL)
print('=' * 80)
sys.exit(0 if not FAIL else 1)
