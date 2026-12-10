# -*- coding: utf-8 -*-
"""配置来源审计（只检查存在性，脱敏输出）"""
import os
import re

WS = r'D:\DeepseekHarness\股票分析投资'
PATTERNS = re.compile(r'(TOKEN_FILE|SENDKEY\s*=|KEYS\s*=|HOST\s*=|IP\s*=|API_|_KEY\s*=|MODEL\s*=)')
MASK = re.compile(r"['\"][^'\"]{10,}['\"]")

print('=== 硬编码配置位置（值已脱敏）===')
for f in ['apiclient.py', 'live.py', 'wechat_pick.py', 'wechat_auto.py', 'wechat_gui.py', 'stock_app.py']:
    p = os.path.join(WS, f)
    if not os.path.exists(p):
        continue
    try:
        t = open(p, encoding='utf-8', errors='ignore').read()
    except Exception:
        continue
    for i, line in enumerate(t.splitlines(), 1):
        if PATTERNS.search(line) and '=' in line:
            s = MASK.sub('***', line.strip())
            print('  %-18s L%-4d %s' % (f, i, s[:95]))

print('\n=== 关键文件/目录存在性 ===')
items = [
    ('Token 文件', r'E:\A股数据\20261206\卡号.txt'),
    ('Moect keys', os.path.join(os.environ.get('LOCALAPPDATA', ''), 'Moect', 'archives', '233041016a72dac4', 'keys.json')),
    ('E盘数据根', r'E:\A股数据'),
    ('历史日线', r'D:\A股历史日线'),
    ('1min_全市场', r'E:\A股数据\1min_全市场'),
    ('auction_oc', r'E:\A股数据\auction_oc'),
    ('auction_open', r'E:\A股数据\auction_open'),
    ('stock.db(SQLite)', os.path.join(WS, 'stock_strategy', 'data', 'stock.db')),
    ('wechat_recs.csv', os.path.join(WS, 'wechat_recs.csv')),
    ('wechat_archive.csv', os.path.join(WS, 'wechat_archive.csv')),
    ('canonical_trades.csv', os.path.join(WS, 'canonical_trades.csv')),
    ('parse_warnings.log', os.path.join(WS, 'parse_warnings.log')),
    ('wechat_auto.log', os.path.join(WS, 'wechat_auto.log')),
]
for name, p in items:
    exists = os.path.exists(p)
    extra = ''
    if exists and os.path.isfile(p):
        extra = '  %.1f KB' % (os.path.getsize(p) / 1024)
    elif exists and os.path.isdir(p):
        try:
            n = sum(1 for _, _, fs in os.walk(p) for _ in fs)
            extra = '  %d 文件' % n
        except Exception:
            pass
    print('  %-18s %-58s %s%s' % (name, p[:56], '✅' if exists else '❌', extra))

print('\n=== 环境变量（只看是否设置）===')
for v in ['DEEPSEEK_API_KEY', 'DEEPSEEK_KEY', 'OPENAI_API_KEY', 'TUSHARE_TOKEN', 'SERVERCHAN_KEY']:
    val = os.environ.get(v, '')
    print('  %-20s %s' % (v, ('✅ 已设置（长度 %d）' % len(val)) if val else '❌ 未设置'))

print('\n=== 现有数据库/持久化情况 ===')
print('  项目根目录 .db 文件:',
      [f for f in os.listdir(WS) if f.endswith(('.db', '.sqlite'))] or '无')
print('  stock_strategy/data:', os.listdir(os.path.join(WS, 'stock_strategy', 'data'))
      if os.path.isdir(os.path.join(WS, 'stock_strategy', 'data')) else '无')
