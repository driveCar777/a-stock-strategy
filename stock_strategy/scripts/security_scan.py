# -*- coding: utf-8 -*-
"""提交前安全检查：扫描仓库内是否含 Token 或敏感信息"""
import os
import re

ROOT = r'D:\DeepseekHarness\股票分析投资'
TOKEN_FILE = r'E:\A股数据\20261206\卡号.txt'

tok = ''
if os.path.exists(TOKEN_FILE):
    tok = open(TOKEN_FILE, 'rb').read().decode('utf-8-sig', 'ignore').strip().splitlines()[0].strip()

# 要扫描的目录
TARGETS = ['stock_strategy', 'data_audit']
SKIP_DIRS = {'__pycache__', '.git', 'data', 'raw', '.pylibs', '_moect', 'build', 'snapshot', '.tmp'}

patterns = {
    '完整 Token': re.compile(re.escape(tok)) if tok else None,
    'tk_live_ 前缀': re.compile(r'tk_live_[A-Za-z0-9_]{10,}'),
    '32位以上hex密钥': re.compile(r'\b[0-9a-f]{40,}\b'),
    '密码/密钥关键词': re.compile(r'(?i)(password|passwd|secret|api_key|apikey|access_key)\s*[=:]\s*[\'"][^\'"]{8,}'),
}

hits = []
scanned = 0
for t in TARGETS:
    base = os.path.join(ROOT, t)
    if not os.path.isdir(base):
        continue
    for dirpath, dirnames, filenames in os.walk(base):
        dirnames[:] = [d for d in dirnames if d not in SKIP_DIRS]
        for fn in filenames:
            if fn.endswith(('.pyc', '.pyo', '.db', '.parquet', '.png', '.jpg')):
                continue
            p = os.path.join(dirpath, fn)
            try:
                txt = open(p, encoding='utf-8', errors='ignore').read()
            except Exception:
                continue
            scanned += 1
            for name, pat in patterns.items():
                if pat is None:
                    continue
                for m in pat.finditer(txt):
                    s = m.group(0)
                    hits.append((os.path.relpath(p, ROOT), name, s[:20] + '...' if len(s) > 20 else s))

print('扫描文件: %d' % scanned)
print('Token 文件存在: %s（长度 %d）' % (os.path.exists(TOKEN_FILE), len(tok)))
print()
if not hits:
    print('✅ 未发现 Token 或敏感信息泄露')
else:
    print('⚠️ 发现 %d 处可疑命中:' % len(hits))
    for f, name, s in hits[:40]:
        print('  %-52s [%s] %s' % (f, name, s))
