# -*- coding: utf-8 -*-
p = r'D:\DeepseekHarness\股票分析投资\daily_data_updater\downloader.py'
s = open(p, encoding='utf-8').read()
anchor = "os.makedirs(STAGING, exist_ok=True)"
add = """os.makedirs(STAGING, exist_ok=True)

# 确保 pyarrow 可用（项目依赖在 .pylibs）
for _p in (os.path.join(ROOT, '.pylibs'), r'C:\\Users\\Phoenix\\.pylibs'):
    if os.path.isdir(_p) and _p not in sys.path:
        sys.path.insert(0, _p)"""
if '.pylibs' in s:
    print('已存在，跳过')
else:
    assert anchor in s
    s = s.replace(anchor, add, 1)
    open(p, 'w', encoding='utf-8').write(s)
    print('已加 pylibs 路径')

# 验证
import subprocess, sys
r = subprocess.run([sys.executable, '-c',
                    'import sys; sys.path.insert(0, r"D:\\DeepseekHarness\\股票分析投资\\.pylibs");'
                    'import pyarrow; print("pyarrow", pyarrow.__version__)'],
                   capture_output=True, text=True)
print(r.stdout.strip() or r.stderr.strip()[:200])
