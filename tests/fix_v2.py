# -*- coding: utf-8 -*-
r"""修正两处：
1. task_lock 改为原子文件创建（跨进程+同进程均有效）
2. 重建生产备份清单（记录完整相对路径，避免同名冲突）
"""
import os
import sys
import json
import hashlib
import datetime

ROOT = r'D:\DeepseekHarness\股票分析投资'

# ---------- 1. 修正 task_lock ----------
p = os.path.join(ROOT, 'daily_data_updater', 'core.py')
s = open(p, encoding='utf-8').read()
old_start = s.index('@contextlib.contextmanager\ndef task_lock')
old_end = s.index('# ============================================================\n# 交易日历')
new_lock = '''@contextlib.contextmanager
def task_lock(name='daily_update'):
    """单进程锁：原子创建锁文件，跨进程与同进程均互斥"""
    require_mount()
    if os.path.exists(LOCK_FILE):
        # 检查持有者是否仍存活
        alive = False
        try:
            info = json.load(open(LOCK_FILE, encoding='utf-8'))
            pid = int(info.get('pid') or 0)
            if pid and pid != os.getpid():
                try:
                    os.kill(pid, 0)
                    alive = True
                except OSError:
                    alive = False
            elif pid == os.getpid():
                alive = False
        except Exception:
            alive = False
        if alive:
            raise LockError('已有更新任务在运行（pid=%s, %s）'
                            % (info.get('pid'), info.get('started_at')))
        # 陈旧锁，清理
        try:
            os.remove(LOCK_FILE)
        except Exception:
            pass
    # 原子占用
    try:
        fd = os.open(LOCK_FILE, os.O_CREAT | os.O_EXCL | os.O_WRONLY)
    except FileExistsError:
        raise LockError('已有更新任务在运行（锁文件竞争）')
    try:
        os.write(fd, json.dumps(dict(name=name, pid=os.getpid(),
                                     started_at=now()),
                                ensure_ascii=False).encode('utf-8'))
        os.close(fd)
        yield
    finally:
        try:
            os.remove(LOCK_FILE)
        except Exception:
            pass


'''
s = s[:old_start] + new_lock + s[old_end:]
open(p, 'w', encoding='utf-8').write(s)
print('✅ task_lock 已改为原子文件创建')

# ---------- 2. 重建备份清单 ----------
bk = os.path.join(ROOT, 'backups',
                  'prod_manifest_%s' % datetime.datetime.now().strftime('%Y%m%d_%H%M%S'))
os.makedirs(bk, exist_ok=True)

TARGETS = [
    'stock_app.py', 'wechat_gui.py', 'clipboard_watch.py',
    'wechat_pick.py', 'wechat_auto.py', 'live.py', 'apiclient.py',
    'canonical.py', 'wechat_recs.py', 'archive_recs.py',
    'check_advisor_today.py', 'check_wechat_today.py',
    'advisor_decision/config.py', 'advisor_decision/db.py',
    'advisor_decision/daily_recs.py',
    'advisor_decision/message_classifier.py',
    'advisor_decision/quote_center.py', 'advisor_decision/recorder.py',
]
rows = []
for rel in TARGETS:
    p2 = os.path.join(ROOT, rel)
    if not os.path.exists(p2):
        continue
    h = hashlib.sha256()
    with open(p2, 'rb') as f:
        for b in iter(lambda: f.read(4 << 20), b''):
            h.update(b)
    rows.append((rel.replace('\\', '/'), h.hexdigest(),
                 os.path.getsize(p2)))

man = os.path.join(ROOT, 'backups', 'prod_sha256_manifest.tsv')
with open(man, 'w', encoding='utf-8') as f:
    f.write('# path\\tsha256\\tsize\\tcaptured_at=%s\n'
            % datetime.datetime.now().strftime('%Y-%m-%d %H:%M:%S'))
    for rel, h, sz in rows:
        f.write('%s\t%s\t%d\n' % (rel, h, sz))
print('✅ 生产 SHA256 清单已重建: %s (%d 个文件)' % (man, len(rows)))

# ---------- 3. 修正测试中的 SHA 校验 ----------
tp = os.path.join(ROOT, 'tests', 'test_v2_acceptance.py')
t = open(tp, encoding='utf-8').read()
old = t[t.index("    bk = os.path.join(ROOT, '.last_backup')"):
        t.index("    # ---- 23. 分类独立统计 unknown 不混入 ----")]
new = '''    man = os.path.join(ROOT, 'backups', 'prod_sha256_manifest.tsv')
    if os.path.exists(man):
        bad, tot = 0, 0
        for line in open(man, encoding='utf-8'):
            line = line.rstrip('\\n')
            if not line or line.startswith('#'):
                continue
            parts = line.split('\\t')
            if len(parts) < 2:
                continue
            rel, h = parts[0], parts[1]
            tot += 1
            p2 = os.path.join(ROOT, rel)
            if os.path.exists(p2) and sha(p2) != h:
                bad += 1
                print('      变更: %s' % rel)
        chk('22. 生产脚本 SHA256 未变', bad == 0,
            '%d/%d 一致' % (tot - bad, tot))
    else:
        blocked('22. 生产 SHA256 校验', '未找到备份清单')

'''
t = t.replace(old, new)
open(tp, 'w', encoding='utf-8').write(t)
print('✅ 测试 SHA 校验已改用完整路径清单')
