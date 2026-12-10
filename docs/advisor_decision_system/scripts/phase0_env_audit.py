# -*- coding: utf-8 -*-
"""阶段0 环境审计：快捷方式 / 定时任务 / 运行进程 / 目录结构

只读。不输出任何 Token/密钥/用户名敏感内容。
"""
import os
import sys
import glob
import subprocess
import datetime

ROOT = r'D:\DeepseekHarness\股票分析投资'
REPORT = []
def P(s=''):
    print(s)
    REPORT.append(s)

P('=' * 84)
P('阶段0 环境审计  %s' % datetime.datetime.now().strftime('%Y-%m-%d %H:%M:%S'))
P('=' * 84)

# ---------- 1. 桌面/开始菜单快捷方式 ----------
P('\n[1] Windows 快捷方式（.lnk）')
lnk_dirs = [
    os.path.join(os.environ.get('USERPROFILE', ''), 'Desktop'),
    os.path.join(os.environ.get('PUBLIC', 'C:\\Users\\Public'), 'Desktop'),
    os.path.join(os.environ.get('APPDATA', ''), 'Microsoft', 'Windows', 'Start Menu', 'Programs'),
    os.path.join(os.environ.get('PROGRAMDATA', 'C:\\ProgramData'), 'Microsoft', 'Windows', 'Start Menu', 'Programs'),
]
lnks = []
for d in lnk_dirs:
    if d and os.path.isdir(d):
        for f in glob.glob(os.path.join(d, '**', '*.lnk'), recursive=True):
            lnks.append(f)
P('  找到 %d 个快捷方式' % len(lnks))
try:
    import pythoncom
    from win32com.client import Dispatch
    has_win32 = True
except Exception:
    has_win32 = False
P('  pywin32 可用: %s' % has_win32)

def resolve_lnk(path):
    if not has_win32:
        return None, None
    try:
        import pythoncom
        from win32com.client import Dispatch
        shell = Dispatch('WScript.Shell')
        sc = shell.CreateShortCut(path)
        return sc.Targetpath, sc.Arguments
    except Exception:
        return None, None

related = []
for l in lnks:
    tgt, args = resolve_lnk(l)
    name = os.path.basename(l)
    blob = ((tgt or '') + ' ' + (args or '') + ' ' + name).lower()
    if any(k in blob for k in ['跟单', 'wechat', 'stock', '投顾', '股票', 'gu', '.py', 'python']):
        related.append((name, tgt, args))
if related:
    for n, t, a in related:
        P('  ★ %-30s -> %s %s' % (n[:30], t, (a or '')[:60]))
else:
    P('  未发现明显相关快捷方式' + ('（pywin32 不可用，无法解析目标）' if not has_win32 else ''))

# ---------- 2. 定时任务 ----------
P('\n[2] Windows 任务计划程序')
try:
    out = subprocess.run(['schtasks', '/Query', '/FO', 'CSV', '/V'],
                         capture_output=True, text=True, encoding='gbk', errors='ignore', timeout=90)
    lines = out.stdout.splitlines()
    if lines:
        import csv as _csv
        reader = _csv.DictReader(lines)
        for row in reader:
            task = row.get('TaskName', '') or row.get('任务名', '')
            if any(k in task for k in ['微信', '跟单', '股票', '投顾', 'wechat']):
                P('  ★ 任务: %s' % task)
                for k in ['Status', 'Last Run Time', 'Last Result', 'Next Run Time', 'Task To Run', 'Start In']:
                    v = row.get(k) or row.get({'Status': '状态', 'Last Run Time': '上次运行时间',
                                               'Last Result': '上次结果', 'Next Run Time': '下次运行时间',
                                               'Task To Run': '要运行的任务', 'Start In': '起始于'}.get(k, ''), '')
                    if v:
                        P('      %-16s %s' % (k, v))
except Exception as e:
    P('  schtasks 失败: %s' % e)

# ---------- 3. 运行中的进程 ----------
P('\n[3] 运行中的 Python / 相关进程')
try:
    out = subprocess.run(['wmic', 'process', 'where', "name like '%python%'",
                          'get', 'ProcessId,CreationDate,CommandLine', '/format:list'],
                         capture_output=True, text=True, encoding='utf-8', errors='ignore', timeout=60)
    blocks = [b for b in out.stdout.split('\n\n') if b.strip()]
    n = 0
    for b in blocks:
        cmd = ''
        pid = ''
        for line in b.splitlines():
            if line.startswith('CommandLine='):
                cmd = line[12:]
            elif line.startswith('ProcessId='):
                pid = line[10:]
        if cmd:
            n += 1
            P('  PID %-7s %s' % (pid, cmd[:110]))
    if n == 0:
        P('  当前无 Python 进程在运行')
except Exception as e:
    P('  查询失败: %s' % e)

# ---------- 4. 实际运行目录 ----------
P('\n[4] 实际运行目录 D:\\DeepseekHarness\\股票分析投资')
if os.path.isdir(ROOT):
    files = [f for f in os.listdir(ROOT) if os.path.isfile(os.path.join(ROOT, f))]
    dirs = [d for d in os.listdir(ROOT) if os.path.isdir(os.path.join(ROOT, d))]
    P('  文件 %d 个，目录 %d 个' % (len(files), len(dirs)))
    P('\n  Python 文件按修改时间排序（最近 30 个）:')
    pys = []
    for f in files:
        if f.endswith('.py'):
            p = os.path.join(ROOT, f)
            pys.append((os.path.getmtime(p), f, os.path.getsize(p)))
    for mt, f, sz in sorted(pys, reverse=True)[:30]:
        P('    %s  %7.1f KB  %s' % (datetime.datetime.fromtimestamp(mt).strftime('%m-%d %H:%M'), sz / 1024, f))
    P('\n  非 Python 关键文件:')
    for f in sorted(files):
        if not f.endswith('.py') and os.path.getsize(os.path.join(ROOT, f)) < 5 * 1024 * 1024:
            ext = os.path.splitext(f)[1].lower()
            if ext in ('.db', '.json', '.csv', '.log', '.txt', '.bat', '.cmd', '.ps1', '.vbs'):
                p = os.path.join(ROOT, f)
                P('    %-42s %8.1f KB  %s' % (f, os.path.getsize(p) / 1024,
                                              datetime.datetime.fromtimestamp(os.path.getmtime(p)).strftime('%m-%d %H:%M')))
    P('\n  子目录:')
    for d in sorted(dirs):
        p = os.path.join(ROOT, d)
        cnt = sum(1 for _ in glob.iglob(os.path.join(p, '**', '*'), recursive=True) if os.path.isfile(_))
        P('    %-30s %d 个文件' % (d, cnt))
else:
    P('  目录不存在')

with open(os.path.join(ROOT, 'phase0_env_audit.txt'), 'w', encoding='utf-8') as f:
    f.write('\n'.join(REPORT))
P('\n已保存 phase0_env_audit.txt')
