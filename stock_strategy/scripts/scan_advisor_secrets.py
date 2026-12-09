# -*- coding: utf-8 -*-
"""扫描投顾项目源码中的敏感信息（提交前必须做）"""
import os
import re

ROOT = r'D:\DeepseekHarness\股票分析投资'
FILES = [
    'wechat_recs.py', 'wechat_pick.py', 'wechat_auto.py', 'wechat_gui.py',
    'clipboard_watch.py', 'archive_recs.py', 'live.py', 'apiclient.py',
    'scan.py', 'stock_app.py', 'recs.py', 'engine.py', 'strategies.py',
    'canonical.py', 'bt_newrule.py', 'wechat_backtest.py', 'wechat_bt_5k.py',
    'validate_rule.py', 'dynamic_entry.py', 'analyze_intraday.py',
    'analyze_t10.py', 'sweep_auction.py', 'sweep_11years.py',
    'test_morning.py', 'test_auction.py', 'bt_clean.py', 'daily_sim.py',
    'advisor_exit.py', 'audit_5k.py', 'exit_test.py', 'exit_5k.py',
    'compare_doubao.py',
]

PATTERNS = {
    'Server酱 SendKey': re.compile(r'SCT[0-9A-Za-z]{10,}'),
    'GitHub Token': re.compile(r'(ghp_|github_pat_)[0-9A-Za-z_]{20,}'),
    'Tushare Token': re.compile(r'tk_live_[0-9A-Za-z]{10,}'),
    '硬编码 token 变量': re.compile(r'(?i)(token|sendkey|apikey|secret)\s*=\s*[\'"][^\'"]{16,}[\'"]'),
    'Win 用户路径': re.compile(r'C:\\\\?Users\\\\?[A-Za-z]+'),
}

hits = []
for f in FILES:
    p = os.path.join(ROOT, f)
    if not os.path.exists(p):
        continue
    txt = open(p, encoding='utf-8', errors='ignore').read()
    for name, pat in PATTERNS.items():
        for m in pat.finditer(txt):
            s = m.group(0)
            line_no = txt[:m.start()].count('\n') + 1
            hits.append((f, line_no, name, s[:24] + '…' if len(s) > 24 else s))

print('扫描文件 %d 个' % len([f for f in FILES if os.path.exists(os.path.join(ROOT, f))]))
print()
if not hits:
    print('✅ 未发现敏感信息')
else:
    print('⚠️ 发现 %d 处敏感信息：' % len(hits))
    for f, ln, name, s in hits:
        print('  %-24s L%-5d [%s] %s' % (f, ln, name, s))
