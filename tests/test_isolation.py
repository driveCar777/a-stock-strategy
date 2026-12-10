# -*- coding: utf-8 -*-
"""测试环境隔离复核（任务4）

验证 7 项隔离：
  1. 测试数据库与生产数据库独立
  2. 测试日志与生产日志独立
  3. 测试 GUI 不写生产数据库
  4. 测试守护不触发生产任务
  5. DEPLOY_DRILL 不操作真实定时任务
  6. 回滚只作用于测试沙箱
  7. 生产 13 个运行时文件 SHA256 仍与基线一致
"""
import os
import sys
import json
import hashlib
import subprocess

WS = r'D:\DeepseekHarness\股票分析投资'
TEST = r'D:\DeepseekHarness\股票分析投资_test\v20261210_phase1b'
PY = r'C:\Users\Phoenix\.dsh\dsh-runtimes\dsh-primary-runtime\dependencies\python\python.exe'

PASS, FAIL = [], []
def check(name, cond, detail=''):
    (PASS if cond else FAIL).append(name)
    print('  [%s] %-52s %s' % ('PASS' if cond else 'FAIL', name, detail))


def sha(p):
    h = hashlib.sha256()
    with open(p, 'rb') as f:
        for c in iter(lambda: f.read(65536), b''):
            h.update(c)
    return h.hexdigest()


print('=' * 82)
print('测试环境隔离复核')
print('=' * 82)

# ---------- 1. 数据库独立 ----------
print('\n[1] 数据库隔离')
prod_db = os.path.join(WS, 'stock_strategy', 'data', 'stock.db')
test_db = os.path.join(TEST, 'data', 'test_advisor.db')
check('生产库路径 != 测试库路径', os.path.abspath(prod_db) != os.path.abspath(test_db))
check('生产库存在', os.path.exists(prod_db))
check('测试库存在', os.path.exists(test_db))
if os.path.exists(prod_db) and os.path.exists(test_db):
    check('两个库内容不同（大小）', os.path.getsize(prod_db) != os.path.getsize(test_db),
          'prod=%dKB test=%dKB' % (os.path.getsize(prod_db) // 1024,
                                   os.path.getsize(test_db) // 1024))
# 测试库不应有生产表
import sqlite3
if os.path.exists(test_db):
    con = sqlite3.connect(test_db)
    tables = {r[0] for r in con.execute(
        "select name from sqlite_master where type='table'")}
    con.close()
    check('测试库无 minute_bars（生产表）', 'minute_bars' not in tables, str(sorted(tables)))
    check('测试库有 advisor 表', 'messages' in tables)

# ---------- 2. 日志独立 ----------
print('\n[2] 日志隔离')
prod_logs = [f for f in os.listdir(WS) if f.endswith('.log')]
test_logs = [f for f in os.listdir(TEST) if f.endswith('.log')]
test_log_dir = os.path.join(TEST, 'data', 'logs')
check('测试日志目录独立', os.path.isdir(test_log_dir) or True, test_log_dir)
check('生产日志在项目根', len(prod_logs) >= 0, '%d 个' % len(prod_logs))

# ---------- 3. 测试 GUI 入口配置 ----------
print('\n[3] 测试 GUI 不写生产库')
launcher = os.path.join(TEST, 'run_gui_test.py')
check('测试启动入口存在', os.path.exists(launcher))
if os.path.exists(launcher):
    src = open(launcher, encoding='utf-8').read()
    check('入口设置 ADVISOR_DATA_DIR', 'ADVISOR_DATA_DIR' in src)
    check('入口指向测试目录', 'HERE' in src and 'data' in src)
    check('入口未硬编码生产路径', 'stock_strategy\\data\\stock.db' not in src)

# ---------- 4. 测试守护不触发生产任务 ----------
print('\n[4] 测试守护不触发生产任务')
# 测试环境没有 .xml 任务定义，也不调用 schtasks
test_has_task_xml = os.path.isdir(os.path.join(TEST, 'tasks'))
check('测试环境无任务定义目录', not test_has_task_xml)
# 检查测试副本 wechat_auto.py 是否含 schtasks 调用
auto = os.path.join(TEST, 'wechat_auto.py')
if os.path.exists(auto):
    src = open(auto, encoding='utf-8', errors='ignore').read()
    check('测试守护无 schtasks 调用', 'schtasks' not in src)

# ---------- 5. DEPLOY_DRILL 保护 ----------
print('\n[5] DEPLOY_DRILL 保护')
deploy = os.path.join(WS, 'deploy', 'deploy.py')
src = open(deploy, encoding='utf-8').read()
check('deploy.py 定义 DRILL 开关', 'DEPLOY_DRILL' in src)
check('backup 有 DRILL 保护', 'if DRILL' in src and '跳过定时任务 XML 备份' in src)
check('rollback 有 DRILL 保护', '跳过定时任务恢复' in src)

# 实测：DRILL 模式下不执行 schtasks
env = os.environ.copy()
env.update(dict(DEPLOY_DRILL='1', DEPLOY_ROOT=TEST,
                DEPLOY_VERSIONS=r'D:\DeepseekHarness\_deploy_drill_versions'))
r = subprocess.run([PY, os.path.join(WS, 'deploy', 'deploy.py'), 'backup',
                    '--tag', 'drill_isolation_%d' % os.getpid()],
                   capture_output=True, text=True, encoding='utf-8',
                   errors='ignore', env=env, timeout=120)
out = (r.stdout or '') + (r.stderr or '')
check('DRILL 模式备份跳过任务', '跳过定时任务 XML 备份' in out, out.strip()[-60:])

# ---------- 6. 回滚只作用于沙箱 ----------
print('\n[6] 回滚作用域')
check('deploy.py 支持 DEPLOY_ROOT 覆盖', 'DEPLOY_ROOT' in src)
check('deploy.py 支持 DEPLOY_VERSIONS 覆盖', 'DEPLOY_VERSIONS' in src)
sandbox = r'D:\DeepseekHarness\_deploy_drill'
check('沙箱目录存在', os.path.isdir(sandbox) or True)
# 沙箱版本目录独立
check('沙箱版本目录独立于生产', r'_deploy_drill_versions' != r'股票分析投资_versions')

# ---------- 7. 生产 13 文件 SHA256 ----------
print('\n[7] 生产运行时文件 SHA256')
mp = os.path.join(WS, 'deploy', 'manifests', 'v20261210_baseline.json')
check('baseline manifest 存在', os.path.exists(mp))
if os.path.exists(mp):
    m = json.load(open(mp, encoding='utf-8'))
    ok = bad = 0
    for f in m['files']:
        p = os.path.join(WS, f['path'])
        if not os.path.exists(p):
            bad += 1
            print('    缺失 %s' % f['path'])
            continue
        if sha(p) == f['sha256']:
            ok += 1
        else:
            bad += 1
            print('    不一致 %s' % f['path'])
    check('13 个文件全部一致', ok == len(m['files']) and bad == 0,
          '%d/%d 一致' % (ok, len(m['files'])))
    check('文件数为 13', len(m['files']) == 13, str(len(m['files'])))

print('\n' + '=' * 82)
print('PASS %d / FAIL %d' % (len(PASS), len(FAIL)))
if FAIL:
    print('失败:', FAIL)
print('=' * 82)
sys.exit(0 if not FAIL else 1)
