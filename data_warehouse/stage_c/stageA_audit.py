# -*- coding: utf-8 -*-
r"""阶段A 审计：数据库结构 + GUI入口 + API能力（只读）"""
import os
import sys
import re
import json
import glob

ROOT = r'D:\DeepseekHarness\股票分析投资'
os.chdir(ROOT)

print('=' * 80)
print('阶段A 审计')
print('=' * 80)

# ================= 1. 数据库 =================
print('\n[1] stock_strategy/data/stock.db')
db = os.path.join(ROOT, 'stock_strategy', 'data', 'stock.db')
import sqlite3
con = sqlite3.connect(db)
cur = con.cursor()
cur.execute("SELECT name FROM sqlite_master WHERE type='table' ORDER BY name")
tabs = [r[0] for r in cur.fetchall()]
print('  表数: %d' % len(tabs))
info = {}
for t in tabs:
    try:
        cur.execute('SELECT COUNT(*) FROM "%s"' % t)
        n = cur.fetchone()[0]
    except Exception:
        n = -1
    cur.execute('PRAGMA table_info("%s")' % t)
    cols = [r[1] for r in cur.fetchall()]
    info[t] = dict(rows=n, cols=cols)
    print('  %-26s %8d 行  %2d 列' % (t, n, len(cols)))
    print('      %s' % ', '.join(cols))
con.close()

# ================= 2. GUI 桌面快捷方式 =================
print('\n[2] 桌面快捷方式目标')
desk = os.path.join(os.environ.get('USERPROFILE', ''), 'Desktop')
for lnk in glob.glob(os.path.join(desk, '*.lnk')):
    if re.search(r'股|投顾|量化|助手', os.path.basename(lnk)):
        print('  %s' % os.path.basename(lnk))
        try:
            import subprocess
            ps = ('$s=New-Object -ComObject WScript.Shell;'
                  '$l=$s.CreateShortcut("%s");'
                  'Write-Output $l.TargetPath;Write-Output $l.Arguments;'
                  'Write-Output $l.WorkingDirectory' % lnk)
            r = subprocess.run(['powershell', '-NoProfile', '-Command', ps],
                               capture_output=True, text=True, timeout=20)
            for ln in r.stdout.strip().splitlines():
                if ln.strip():
                    print('      %s' % ln.strip())
        except Exception as e:
            print('      读取失败: %s' % e)

# ================= 3. apiclient =================
print('\n[3] apiclient.py 能力')
s = open(os.path.join(ROOT, 'apiclient.py'), encoding='utf-8',
         errors='replace').read()
print('  行数: %d' % len(s.splitlines()))
for m in re.finditer(r'def (\w+)\(', s):
    print('    def %s' % m.group(1))
# 找 API 接口名
apis = sorted(set(re.findall(r"call\(\s*['\"](\w+)['\"]", s)))
print('  call() 接口: %s' % apis)

# ================= 4. 现有投顾相关脚本 =================
print('\n[4] 投顾相关脚本（根目录）')
for f in ['wechat_gui.py', 'wechat_pick.py', 'wechat_auto.py',
          'live.py', 'stock_app.py', 'check_advisor_today.py',
          'check_wechat_today.py', 'archive_recs.py', 'recs.py',
          'wechat_recs.py', 'clipboard_watch.py']:
    p = os.path.join(ROOT, f)
    if os.path.exists(p):
        t = open(p, encoding='utf-8', errors='replace').read()
        print('  %-26s %5d 行  %6.1f KB' % (f, len(t.splitlines()),
                                            len(t.encode()) / 1024))

# ================= 5. 推荐数据结构 =================
print('\n[5] 现有推荐数据文件')
for pat in ['wechat_recs.csv', 'wechat_archive.csv',
            'wechat_seen.json', 'wechat_trades.csv',
            'wechat_trades_5k.csv']:
    p = os.path.join(ROOT, pat)
    if os.path.exists(p):
        print('  %-22s %8.1f KB' % (pat, os.path.getsize(p) / 1024))
        try:
            import csv
            with open(p, encoding='utf-8-sig', errors='replace') as f:
                rd = csv.reader(f)
                hdr = next(rd, None)
                n = sum(1 for _ in rd)
            if hdr:
                print('      表头: %s' % ','.join(hdr[:12]))
                print('      行数: %d' % n)
        except Exception as e:
            print('      读取失败: %s' % e)

# ================= 6. advisor_data / advisor_decision =================
print('\n[6] advisor_data / advisor_decision 目录')
for d in ['advisor_data', 'advisor_decision', 'advisor_follow']:
    p = os.path.join(ROOT, d)
    if os.path.isdir(p):
        fs = os.listdir(p)
        print('  [DIR] %-18s %d 项' % (d, len(fs)))
        for x in fs[:10]:
            xp = os.path.join(p, x)
            if os.path.isdir(xp):
                print('        [DIR] %s' % x)
            else:
                print('        %-30s %8.1f KB'
                      % (x, os.path.getsize(xp) / 1024))

# ================= 7. 数据更新相关脚本 =================
print('\n[7] 数据更新相关脚本')
for f in ['fetch_all_1min.py', 'fetch_auction_detail.py',
          'fetch_auction_oc.py', 'fetch_missing.py', 'fill_all.py',
          'extract_hist.py', 'extract_minute2.py', 'apiclient.py']:
    p = os.path.join(ROOT, f)
    if os.path.exists(p):
        t = open(p, encoding='utf-8', errors='replace').read()
        print('  %-26s %5d 行' % (f, len(t.splitlines())))

# ================= 8. 输出审计 JSON =================
out = dict(
    db_tables=info,
    apis=apis,
)
p = os.path.join(ROOT, 'data_warehouse', 'stage_c', 'stageA_audit.json')
os.makedirs(os.path.dirname(p), exist_ok=True)
with open(p, 'w', encoding='utf-8') as f:
    json.dump(out, f, ensure_ascii=False, indent=1, default=str)
print('\n已写 %s' % p)
