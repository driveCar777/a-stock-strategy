# -*- coding: utf-8 -*-
"""部署工具：备份 / 部署 / 回滚 / 校验

用法：
    python deploy.py backup  --tag v20261210_baseline
    python deploy.py verify  --tag v20261210_baseline
    python deploy.py deploy  --commit <sha> --tag v20261210_phase1 [--dry-run]
    python deploy.py rollback --to v20261210_baseline

安全边界：
    * 只处理 manifest 中列出的文件
    * 部署前必须存在对应备份
    * 每个文件写入后校验 SHA256
    * 不触碰数据目录、数据库、日志
"""
import os
import sys
import json
import shutil
import hashlib
import argparse
import subprocess
import datetime

PROD = os.environ.get('DEPLOY_ROOT', r'D:\DeepseekHarness\股票分析投资')
VERSIONS = os.environ.get('DEPLOY_VERSIONS', r'D:\DeepseekHarness\股票分析投资_versions')
DEPLOY_DIR = os.path.join(PROD, 'deploy')
MANIFEST_DIR = os.path.join(DEPLOY_DIR, 'manifests')

# git 仓库根（沙箱演练时 PROD 不是仓库，需单独指定）
REPO_ROOT = os.environ.get('DEPLOY_REPO', r'D:\DeepseekHarness\股票分析投资')
# 演练模式：跳过一切系统级操作（定时任务）
DRILL = os.environ.get('DEPLOY_DRILL', '').lower() in ('1', 'true', 'yes')

# 运行时闭包（13 个文件）—— 部署只管理这些 + manifest 中新增的模块
RUNTIME_FILES = [
    'wechat_gui.py', 'wechat_auto.py', 'wechat_pick.py', 'live.py',
    'apiclient.py', 'archive_recs.py', 'clipboard_watch.py', 'stock_app.py',
    'engine.py', 'scan.py', 'recs.py', 'strategies.py', 'backtest_lib.py',
]

# 绝对不碰的路径前缀（生产数据）
PROTECTED = [
    'stock_strategy/data', 'E:', 'D:\\A股历史日线',
    '.pylibs', '.git', '__pycache__',
]


def sha256(path):
    h = hashlib.sha256()
    with open(path, 'rb') as f:
        for c in iter(lambda: f.read(65536), b''):
            h.update(c)
    return h.hexdigest()


def log(msg):
    print(msg)


def is_protected(rel):
    for p in PROTECTED:
        if rel.startswith(p):
            return True
    return False


# ---------------- backup ----------------
def cmd_backup(args):
    tag = args.tag
    dst = os.path.join(VERSIONS, tag)
    if os.path.exists(dst):
        log('❌ 备份目录已存在，拒绝覆盖: %s' % dst)
        return 2
    os.makedirs(dst, exist_ok=True)
    os.makedirs(MANIFEST_DIR, exist_ok=True)

    files = []
    for f in RUNTIME_FILES:
        src = os.path.join(PROD, f)
        if not os.path.exists(src):
            log('  ⚠️ 缺失: %s' % f)
            continue
        h = sha256(src)
        shutil.copy2(src, os.path.join(dst, f))
        files.append(dict(path=f, sha256=h, size=os.path.getsize(src)))
        log('  ✓ %-22s %s' % (f, h[:16]))

    # 定时任务 XML 备份（演练模式跳过，避免碰真实系统）
    if DRILL:
        log('  [DRILL] 跳过定时任务 XML 备份')
    else:
        xml_dir = os.path.join(dst, 'tasks')
        os.makedirs(xml_dir, exist_ok=True)
        for task in ['微信推荐归档', '微信跟单守护', '微信密钥刷新']:
            try:
                r = subprocess.run(['schtasks', '/Query', '/TN', task, '/XML'],
                                   capture_output=True, timeout=60)
                if r.returncode == 0:
                    p = os.path.join(xml_dir, task + '.xml')
                    open(p, 'wb').write(r.stdout)
                    log('  ✓ 任务XML %s' % task)
            except Exception as e:
                log('  ⚠️ 任务XML %s 失败: %s' % (task, e))

    manifest = dict(tag=tag, created_at=datetime.datetime.now().isoformat(),
                    source='prod', files=files)
    mp = os.path.join(MANIFEST_DIR, '%s.json' % tag)
    json.dump(manifest, open(mp, 'w', encoding='utf-8'), ensure_ascii=False, indent=2)
    log('\n✅ 备份完成: %s（%d 个文件）' % (dst, len(files)))
    log('   manifest: %s' % mp)
    return 0


# ---------------- verify ----------------
def cmd_verify(args):
    mp = os.path.join(MANIFEST_DIR, '%s.json' % args.tag)
    if not os.path.exists(mp):
        log('❌ manifest 不存在: %s' % mp)
        return 2
    m = json.load(open(mp, encoding='utf-8'))
    ok = bad = 0
    for f in m['files']:
        p = os.path.join(PROD, f['path'])
        if not os.path.exists(p):
            log('  ❌ 缺失 %s' % f['path'])
            bad += 1
            continue
        h = sha256(p)
        if h == f['sha256']:
            ok += 1
        else:
            log('  ⚠️ 不一致 %-22s 期望 %s 实际 %s' % (f['path'], f['sha256'][:12], h[:12]))
            bad += 1
    log('\n校验结果: 一致 %d，异常 %d' % (ok, bad))
    return 0 if bad == 0 else 1


# ---------------- deploy ----------------
def cmd_deploy(args):
    base = json.load(open(os.path.join(MANIFEST_DIR, '%s.json' % args.baseline), encoding='utf-8'))
    base_map = {f['path']: f['sha256'] for f in base['files']}

    # 从 git 导出到临时目录
    tmp = os.path.join(VERSIONS, '_staging_%s' % args.tag)
    if os.path.exists(tmp):
        shutil.rmtree(tmp)
    os.makedirs(tmp, exist_ok=True)
    log('从 git 导出 commit %s …' % args.commit[:8])
    r = subprocess.run(['git', 'archive', args.commit, '-o',
                        os.path.join(tmp, 'src.tar')], cwd=REPO_ROOT,
                       capture_output=True, timeout=300)
    if r.returncode != 0:
        log('❌ git archive 失败: %s' % r.stderr.decode('utf-8', 'ignore')[:200])
        return 2
    import tarfile
    with tarfile.open(os.path.join(tmp, 'src.tar')) as tf:
        tf.extractall(tmp)

    # 计划：运行时文件取 advisor_follow/ 下的同名文件；新增模块取 advisor_decision/
    plan = []
    for f in RUNTIME_FILES:
        src = os.path.join(tmp, 'advisor_follow', f)
        if os.path.exists(src):
            plan.append(dict(path=f, src=src, action='replace',
                             old_sha=base_map.get(f), new_sha=sha256(src)))
    # 新增模块目录
    newmod = os.path.join(tmp, 'advisor_decision')
    if os.path.isdir(newmod):
        for root, _, fs in os.walk(newmod):
            for fn in fs:
                if fn.endswith('.py'):
                    sp = os.path.join(root, fn)
                    rel = os.path.relpath(sp, tmp)
                    tgt = os.path.join(PROD, rel)
                    plan.append(dict(path=rel, src=sp,
                                     action='create' if not os.path.exists(tgt) else 'replace',
                                     old_sha=sha256(tgt) if os.path.exists(tgt) else None,
                                     new_sha=sha256(sp)))

    log('\n部署计划（%d 个文件）:' % len(plan))
    for p in plan:
        log('  %-8s %-34s %s' % (p['action'], p['path'],
                                 (p['old_sha'] or '-')[:12] + ' -> ' + p['new_sha'][:12]))
    if args.dry_run:
        log('\n[DRY-RUN] 未实际写入')
        return 0

    # 执行
    changed = 0
    for p in plan:
        if is_protected(p['path']):
            log('  ⛔ 受保护路径，跳过: %s' % p['path'])
            continue
        tgt = os.path.join(PROD, p['path'])
        os.makedirs(os.path.dirname(tgt) or PROD, exist_ok=True)
        shutil.copy2(p['src'], tgt)
        if sha256(tgt) != p['new_sha']:
            log('  ❌ 写入校验失败: %s' % p['path'])
            return 3
        changed += 1
        log('  ✓ %s' % p['path'])

    m = dict(tag=args.tag, created_at=datetime.datetime.now().isoformat(),
             git_commit=args.commit, baseline=args.baseline,
             files=[dict(path=p['path'], sha256=p['new_sha'],
                         old_sha=p['old_sha'], action=p['action']) for p in plan])
    json.dump(m, open(os.path.join(MANIFEST_DIR, '%s.json' % args.tag), 'w', encoding='utf-8'),
              ensure_ascii=False, indent=2)
    log('\n✅ 部署完成：%d 个文件' % changed)
    log('   回滚命令: python deploy.py rollback --to %s' % args.baseline)
    shutil.rmtree(tmp, ignore_errors=True)
    return 0


# ---------------- rollback ----------------
def cmd_rollback(args):
    tag = args.to
    src_dir = os.path.join(VERSIONS, tag)
    mp = os.path.join(MANIFEST_DIR, '%s.json' % tag)
    if not os.path.exists(mp):
        log('❌ 备份 manifest 不存在: %s' % mp)
        return 2
    m = json.load(open(mp, encoding='utf-8'))
    restored = 0
    for f in m['files']:
        src = os.path.join(src_dir, f['path'])
        if not os.path.exists(src):
            log('  ⚠️ 备份缺失: %s' % f['path'])
            continue
        tgt = os.path.join(PROD, f['path'])
        shutil.copy2(src, tgt)
        if sha256(tgt) != f['sha256']:
            log('  ❌ 恢复校验失败: %s' % f['path'])
            return 3
        restored += 1
        log('  ✓ 恢复 %s' % f['path'])

    # 恢复定时任务 XML
    xml_dir = os.path.join(src_dir, 'tasks')
    if DRILL:
        log('  [DRILL] 跳过定时任务恢复（不操作真实系统）')
    elif os.path.isdir(xml_dir):
        for fn in os.listdir(xml_dir):
            if fn.endswith('.xml'):
                task = fn[:-4]
                p = os.path.join(xml_dir, fn)
                r = subprocess.run(['schtasks', '/Create', '/TN', task,
                                    '/XML', p, '/F'], capture_output=True, timeout=60)
                log('  %s 任务恢复 %s' % ('✓' if r.returncode == 0 else '❌', task))

    log('\n✅ 回滚完成：%d 个文件' % restored)
    return 0


def main():
    ap = argparse.ArgumentParser()
    sub = ap.add_subparsers(dest='cmd', required=True)

    p = sub.add_parser('backup'); p.add_argument('--tag', required=True)
    p = sub.add_parser('verify'); p.add_argument('--tag', required=True)
    p = sub.add_parser('deploy')
    p.add_argument('--commit', required=True)
    p.add_argument('--tag', required=True)
    p.add_argument('--baseline', default='v20261210_baseline')
    p.add_argument('--dry-run', action='store_true')
    p = sub.add_parser('rollback'); p.add_argument('--to', required=True)

    args = ap.parse_args()
    {'backup': cmd_backup, 'verify': cmd_verify,
     'deploy': cmd_deploy, 'rollback': cmd_rollback}[args.cmd](args)


if __name__ == '__main__':
    sys.exit(main())
