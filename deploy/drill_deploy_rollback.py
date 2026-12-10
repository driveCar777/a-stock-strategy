# -*- coding: utf-8 -*-
"""部署/回滚演练（沙箱，不碰生产）

流程：
  1. 建沙箱，模拟生产运行时文件 + 一个本地独有文件
  2. backup -> 校验
  3. deploy --dry-run
  4. deploy 实际部署 -> SHA256 校验
  5. 验证本地独有文件未被删除
  6. rollback -> 再次校验
  7. 验证回滚后与原始一致
"""
import os
import sys
import json
import shutil
import hashlib
import subprocess

WS = r'D:\DeepseekHarness\股票分析投资'
PY = r'C:\Users\Phoenix\.dsh\dsh-runtimes\dsh-primary-runtime\dependencies\python\python.exe'
SANDBOX = r'D:\DeepseekHarness\_deploy_drill'
VERS = r'D:\DeepseekHarness\_deploy_drill_versions'

RUNTIME = ['wechat_gui.py', 'wechat_auto.py', 'wechat_pick.py', 'live.py',
           'apiclient.py', 'archive_recs.py', 'clipboard_watch.py', 'stock_app.py',
           'engine.py', 'scan.py', 'recs.py', 'strategies.py', 'backtest_lib.py']

# 模拟"本地独有文件"——部署绝不应删除
LOCAL_ONLY = ['backtest_lib.py', 'advisor_decision/db.py']


def sha(p):
    h = hashlib.sha256()
    with open(p, 'rb') as f:
        for c in iter(lambda: f.read(65536), b''):
            h.update(c)
    return h.hexdigest()


def run(args, env=None):
    e = os.environ.copy()
    e.update(env or {})
    r = subprocess.run([PY, os.path.join(WS, 'deploy', 'deploy.py')] + args,
                       capture_output=True, text=True, encoding='utf-8', errors='ignore', env=e)
    return r.returncode, r.stdout + r.stderr


PASS, FAIL = [], []
def check(name, cond, detail=''):
    (PASS if cond else FAIL).append(name)
    print('  [%s] %-46s %s' % ('PASS' if cond else 'FAIL', name, detail))


print('=' * 78)
print('部署/回滚演练（沙箱）')
print('=' * 78)

# ---------- 0. 建沙箱 ----------
print('\n[0] 建立沙箱')
for d in [SANDBOX, VERS]:
    if os.path.exists(d):
        shutil.rmtree(d)
os.makedirs(SANDBOX, exist_ok=True)
os.makedirs(os.path.join(SANDBOX, 'deploy', 'manifests'), exist_ok=True)
os.makedirs(os.path.join(SANDBOX, 'advisor_decision'), exist_ok=True)

for f in RUNTIME:
    src = os.path.join(WS, f)
    if os.path.exists(src):
        shutil.copy2(src, os.path.join(SANDBOX, f))
# 本地独有文件（模拟）
shutil.copy2(os.path.join(WS, 'backtest_lib.py'),
             os.path.join(SANDBOX, 'backtest_lib.py'))
shutil.copy2(os.path.join(WS, 'advisor_decision', 'db.py'),
             os.path.join(SANDBOX, 'advisor_decision', 'db.py'))
os.makedirs(os.path.join(SANDBOX, 'data'), exist_ok=True)
open(os.path.join(SANDBOX, 'data', 'stock.db'), 'w').write('fake db')

original = {}
for root, _, fs in os.walk(SANDBOX):
    for fn in fs:
        p = os.path.join(root, fn)
        rel = os.path.relpath(p, SANDBOX)
        if rel.startswith('deploy'):
            continue
        original[rel] = sha(p)
print('  沙箱文件 %d 个' % len(original))
check('沙箱建立', len(original) >= 14, str(len(original)))

env = dict(DEPLOY_ROOT=SANDBOX, DEPLOY_VERSIONS=VERS,
           DEPLOY_REPO=WS, DEPLOY_DRILL='1')

# ---------- 1. backup ----------
print('\n[1] backup')
code, out = run(['backup', '--tag', 'drill_base'], env)
print('  ' + '\n  '.join(out.strip().splitlines()[-4:]))
check('backup 成功', code == 0)
check('备份目录生成', os.path.isdir(os.path.join(VERS, 'drill_base')))

# ---------- 2. verify ----------
print('\n[2] verify')
code, out = run(['verify', '--tag', 'drill_base'], env)
print('  ' + out.strip().splitlines()[-1])
check('verify 一致', code == 0 and '异常 0' in out)

# ---------- 3. dry-run ----------
print('\n[3] deploy --dry-run')
code, out = run(['deploy', '--commit', 'HEAD', '--tag', 'drill_new',
                 '--baseline', 'drill_base', '--dry-run'], env)
check('dry-run 成功', code == 0)
check('dry-run 未写入', 'DRY-RUN' in out)
unchanged = all(sha(os.path.join(SANDBOX, k)) == v for k, v in original.items()
                if k not in ('data/stock.db',))
check('dry-run 后文件未变', unchanged)

# ---------- 4. 实际部署 ----------
print('\n[4] deploy 实际部署')
code, out = run(['deploy', '--commit', 'HEAD', '--tag', 'drill_new',
                 '--baseline', 'drill_base'], env)
print('  ' + '\n  '.join(out.strip().splitlines()[-5:]))
check('deploy 成功', code == 0)

# ---------- 5. 验证本地独有文件未被删除 ----------
print('\n[5] 验证本地独有文件未被删除')
for f in LOCAL_ONLY:
    check('%s 仍存在' % f, os.path.exists(os.path.join(SANDBOX, f)))
check('data/stock.db 未被删', os.path.exists(os.path.join(SANDBOX, 'data', 'stock.db')))
after = [os.path.relpath(os.path.join(r, fn), SANDBOX)
         for r, _, fs in os.walk(SANDBOX) for fn in fs]
check('文件总数未减少', len(after) >= len(original), '%d -> %d' % (len(original), len(after)))

# ---------- 6. rollback ----------
print('\n[6] rollback')
code, out = run(['rollback', '--to', 'drill_base'], env)
print('  ' + '\n  '.join(out.strip().splitlines()[-4:]))
check('rollback 成功', code == 0)

# ---------- 7. 回滚后校验 ----------
print('\n[7] 回滚后校验')
code, out = run(['verify', '--tag', 'drill_base'], env)
print('  ' + out.strip().splitlines()[-1])
check('回滚后 verify 一致', code == 0 and '异常 0' in out)

mismatch = [k for k, v in original.items()
            if not k.startswith('deploy') and k != 'data/stock.db'
            and sha(os.path.join(SANDBOX, k)) != v]
check('回滚后内容与原始一致', len(mismatch) == 0, str(mismatch[:3]))

print('\n' + '=' * 78)
print('PASS %d / FAIL %d' % (len(PASS), len(FAIL)))
if FAIL:
    print('失败:', FAIL)
print('=' * 78)
print('\n沙箱保留在: %s（可手工检查）' % SANDBOX)
sys.exit(0 if not FAIL else 1)
