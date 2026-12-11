# -*- coding: utf-8 -*-
r"""扫描所有脚本中真实使用的 API 接口名与参数（只读）"""
import os
import re
import json

ROOT = r'D:\DeepseekHarness\股票分析投资'
os.chdir(ROOT)

print('=' * 78)
print('真实 API 调用扫描')
print('=' * 78)

pat = re.compile(r'''\.call\(\s*['"]([A-Za-z_0-9]+)['"]''')
pat2 = re.compile(r'''(?:api_name|api)\s*[:=]\s*['"]([A-Za-z_0-9]+)['"]''')
found = {}
files = [f for f in os.listdir('.') if f.endswith('.py')]
files += [os.path.join('advisor_follow', f) for f in
          os.listdir('advisor_follow') if f.endswith('.py')] \
    if os.path.isdir('advisor_follow') else []

for fn in files:
    try:
        s = open(fn, encoding='utf-8', errors='replace').read()
    except Exception:
        continue
    for m in pat.finditer(s):
        found.setdefault(m.group(1), set()).add(fn)
    for m in pat2.finditer(s):
        found.setdefault(m.group(1), set()).add(fn)

print('\n[1] 发现的 API 名（%d 个）' % len(found))
for k in sorted(found):
    print('  %-30s <- %s' % (k, ', '.join(sorted(found[k])[:4])))

# 2. 逐脚本提取 call 上下文
print('\n[2] call() 调用上下文')
n = 0
for fn in sorted(set(files)):
    try:
        lines = open(fn, encoding='utf-8', errors='replace').read().splitlines()
    except Exception:
        continue
    for i, ln in enumerate(lines):
        if '.call(' in ln and 'def ' not in ln:
            ctx = '\n'.join(x.rstrip() for x in lines[i:i + 4])
            print('  --- %s:%d' % (fn, i + 1))
            for x in ctx.splitlines():
                print('      %s' % x[:110])
            n += 1
            if n >= 18:
                break
    if n >= 18:
        break

# 3. 参数关键字
print('\n[3] 参数关键字统计')
kw = {}
for fn in files:
    try:
        s = open(fn, encoding='utf-8', errors='replace').read()
    except Exception:
        continue
    for m in re.finditer(r"'(ts_code|trade_date|start_date|end_date|freq|"
                         r"adj|start_time|end_time|code|limit|offset)'\s*:",
                         s):
        kw[m.group(1)] = kw.get(m.group(1), 0) + 1
for k in sorted(kw, key=lambda x: -kw[x]):
    print('  %-14s %d 次' % (k, kw[k]))

json.dump({k: sorted(v) for k, v in found.items()},
          open(os.path.join(ROOT, 'runtime', 'api_scan.json'), 'w',
               encoding='utf-8'), ensure_ascii=False, indent=1)
print('\n已写 runtime/api_scan.json')
