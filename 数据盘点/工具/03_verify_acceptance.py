# -*- coding: utf-8 -*-
"""迁移验收脚本（L1/L2/L3 三级校验 + 自动判定 PASS/FAIL）

用法：
  # 1. 迁移前捕获基线
  python 03_verify_acceptance.py --capture-baseline
  # 2. L1+L2 快速校验（复制后立即跑）
  python 03_verify_acceptance.py --level L1L2
  # 3. 全量校验（SHA256 算完后）
  python 03_verify_acceptance.py --level ALL

退出码：0=全部通过  1=存在失败项
"""
import os
import sys
import csv
import json
import hashlib
import argparse
import datetime

# ============ 配置 ============
SRC = r'D:\BaiduNetdiskDownload\【8】A股分钟+日频量价数据历史数据2000-26.4月【日更至今的店铺内也有】'
WAREHOUSE = r'E:\A股量化数据仓库'
DST = os.path.join(WAREHOUSE, '01_原始数据', '百度网盘_2000-26.4')
EVIDENCE = os.path.join(WAREHOUSE, '06_备份与校验')
BASELINE = os.path.join(EVIDENCE, 'baseline.json')

PROTECTED = [
    (r'E:\A股数据', '生产行情数据'),
    (r'D:\A股历史日线', '生产日线'),
    (r'D:\A股历史日线2', '生产日线2'),
]

EXCLUDE_DIRS = [
    '♥♥♥♥外卖首单全返，全平台大额优惠卷♥♥♥♥',
]

# 预期迁移的顶层目录
EXPECTED_DIRS = [
    '股票更新至4.30', '股票日线', 'A股_分时数据_可转债',
    'A股_分时数据_京市', 'A股_分时数据_指数',
    'A股_分时数据_复盘大师', 'A股分钟数据', 'A股_分时数据_沪深',
]

results = []   # (编号, 检查项, PASS/FAIL/WARN, 详情)


def add(no, name, ok, detail=''):
    st = 'PASS' if ok is True else ('FAIL' if ok is False else 'WARN')
    results.append((no, name, st, detail))
    color = '\033[92m' if st == 'PASS' else ('\033[91m' if st == 'FAIL' else '\033[93m')
    print('  [%s] %-44s %s' % (st, name, detail))


def is_excluded(rel):
    return any(p in rel.split(os.sep) for p in EXCLUDE_DIRS)


def walk_stats(root, with_hash=False):
    """返回 {relpath: (size, sha256_or_None)}"""
    out = {}
    if not os.path.isdir(root):
        return out
    for cur, dirs, fs in os.walk(root):
        for f in fs:
            p = os.path.join(cur, f)
            rel = os.path.relpath(p, root)
            if is_excluded(rel):
                continue
            try:
                sz = os.path.getsize(p)
            except Exception:
                continue
            h = None
            if with_hash:
                try:
                    hh = hashlib.sha256()
                    with open(p, 'rb') as fh:
                        for b in iter(lambda: fh.read(4 * 1024 * 1024), b''):
                            hh.update(b)
                    h = hh.hexdigest()
                except Exception:
                    h = 'ERROR'
            out[rel] = (sz, h)
    return out


def capture_baseline():
    print('=' * 80)
    print('捕获迁移前基线')
    print('=' * 80)
    os.makedirs(EVIDENCE, exist_ok=True)
    base = dict(captured=(datetime.datetime.now().strftime('%Y-%m-%d %H:%M:%S')),
                source=SRC, dest=DST, protected={}, source_stats={})
    s = walk_stats(SRC, with_hash=False)
    base['source_stats'] = dict(files=len(s), bytes=sum(x[0] for x in s.values()))
    print('  源: %d 文件 / %.2f GB'
          % (len(s), base['source_stats']['bytes'] / 1024**3))
    for p, label in PROTECTED:
        ps = walk_stats(p, with_hash=False)
        base['protected'][p] = dict(label=label, files=len(ps),
                                    bytes=sum(x[0] for x in ps.values()))
        print('  保护 %-22s %d 文件 / %.2f GB'
              % (p, len(ps), base['protected'][p]['bytes'] / 1024**3))
    with open(BASELINE, 'w', encoding='utf-8') as f:
        json.dump(base, f, ensure_ascii=False, indent=2)
    print('\n✅ 基线已保存: %s' % BASELINE)


def load_baseline():
    if not os.path.exists(BASELINE):
        return None
    with open(BASELINE, encoding='utf-8') as f:
        return json.load(f)


def load_hash_csv(path):
    out = {}
    if not os.path.exists(path):
        return out
    with open(path, encoding='utf-8-sig') as f:
        for r in csv.DictReader(f):
            if r.get('sha256') and r.get('status', 'OK').startswith('OK'):
                out[r['relative_path']] = r['sha256']
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--capture-baseline', action='store_true')
    ap.add_argument('--level', default='L1L2', choices=['L1L2', 'ALL'])
    args = ap.parse_args()

    if args.capture_baseline:
        capture_baseline()
        return 0

    print('=' * 80)
    print('迁移验收检查  级别: %s' % args.level)
    print('=' * 80)
    base = load_baseline()
    if base is None:
        print('❌ 未找到基线文件，请先执行 --capture-baseline')
        return 1
    print('  基线时间: %s' % base['captured'])

    # ---------- 1. 源数据未被修改 ----------
    print('\n[1] 源数据完整性')
    s_now = walk_stats(SRC, with_hash=False)
    s_files = len(s_now)
    s_bytes = sum(x[0] for x in s_now.values())
    b_files = base['source_stats']['files']
    b_bytes = base['source_stats']['bytes']
    add(1, 'D盘源文件数未变', s_files == b_files,
        '%d -> %d' % (b_files, s_files))
    add(2, 'D盘源总字节未变', s_bytes == b_bytes,
        '%d -> %d' % (b_bytes, s_bytes))

    # ---------- 2. 保护目录未变 ----------
    print('\n[2] 受保护目录未变')
    for i, (p, label) in enumerate(PROTECTED, 3):
        ps = walk_stats(p, with_hash=False)
        now = dict(files=len(ps), bytes=sum(x[0] for x in ps.values()))
        old = base['protected'].get(p, {})
        ok = (now['files'] == old.get('files') and now['bytes'] == old.get('bytes'))
        add(i, '%s (%s)' % (label, p), ok,
            '%d->%d 文件' % (old.get('files', -1), now['files']))

    # ---------- 3. 目录结构 ----------
    print('\n[3] 目标目录结构')
    miss = [d for d in EXPECTED_DIRS
            if not os.path.isdir(os.path.join(DST, d))]
    add(6, '8 个数据子目录已建立', len(miss) == 0,
        ('缺失: %s' % miss) if miss else '全部存在')

    # ---------- 4. L1 文件数 ----------
    print('\n[4] L1 文件数量')
    d_now = walk_stats(DST, with_hash=False)
    d_files = len(d_now)
    # 注意：walk_stats 已排除广告文件，s_files 就是应迁移数
    excl_files = 0
    for cur, dirs, fs in os.walk(SRC):
        for f in fs:
            p = os.path.join(cur, f)
            if is_excluded(os.path.relpath(p, SRC)):
                excl_files += 1
    expect_files = s_files
    add(7, '目标文件数 = 源(排除后)', d_files == expect_files,
        '目标 %d, 预期 %d (源 %d - 排除 %d)'
        % (d_files, expect_files, s_files, excl_files))

    # ---------- 5. L2 字节数 ----------
    print('\n[5] L2 总字节数')
    d_bytes = sum(x[0] for x in d_now.values())
    excl_bytes = 0
    for cur, dirs, fs in os.walk(SRC):
        for f in fs:
            p = os.path.join(cur, f)
            if is_excluded(os.path.relpath(p, SRC)):
                excl_bytes += os.path.getsize(p)
    expect_bytes = s_bytes
    add(8, '目标总字节 = 源(排除后)', d_bytes == expect_bytes,
        '%.2f GB vs %.2f GB (差 %d 字节)'
        % (d_bytes / 1024**3, expect_bytes / 1024**3, expect_bytes - d_bytes))

    # ---------- 6. 逐文件大小 ----------
    print('\n[6] 逐文件大小对比')
    s_map = {k: v[0] for k, v in s_now.items() if not is_excluded(k)}
    d_map = {k: v[0] for k, v in d_now.items()}
    missing = [k for k in s_map if k not in d_map]
    extra = [k for k in d_map if k not in s_map]
    size_diff = [k for k in s_map if k in d_map and s_map[k] != d_map[k]]
    add(9, '无缺失文件', len(missing) == 0,
        ('缺失 %d: %s' % (len(missing), missing[:3])) if missing else '0')
    add(10, '无多余文件', len(extra) == 0,
        ('多余 %d: %s' % (len(extra), extra[:3])) if extra else '0')
    add(11, '无大小不一致文件', len(size_diff) == 0,
        ('不一致 %d: %s' % (len(size_diff), size_diff[:3])) if size_diff else '0')

    # ---------- 7. L3 SHA256 ----------
    if args.level == 'ALL':
        print('\n[7] L3 SHA256 全量校验')
        hs = load_hash_csv(os.path.join(EVIDENCE, 'SHA256_源.csv'))
        ht = load_hash_csv(os.path.join(EVIDENCE, 'SHA256_目标.csv'))
        add(12, '源 SHA256 已计算', len(hs) > 0, '%d 文件' % len(hs))
        add(13, '目标 SHA256 已计算', len(ht) > 0, '%d 文件' % len(ht))
        if hs and ht:
            h_missing = [k for k in hs if k not in ht]
            h_mismatch = [k for k in hs if k in ht and hs[k] != ht[k]]
            add(14, 'SHA256 无缺失', len(h_missing) == 0,
                ('缺失 %d' % len(h_missing)) if h_missing else '0')
            add(15, 'SHA256 全部一致', len(h_mismatch) == 0,
                ('不一致 %d: %s' % (len(h_mismatch), h_mismatch[:3]))
                if h_mismatch else '全部一致')
            # 写对比结果
            cmp_path = os.path.join(EVIDENCE, 'SHA256对比结果.csv')
            with open(cmp_path, 'w', newline='', encoding='utf-8-sig') as f:
                w = csv.writer(f)
                w.writerow(['relative_path', '源sha256', '目标sha256', '结果'])
                for k in sorted(set(hs) | set(ht)):
                    a, b = hs.get(k, ''), ht.get(k, '')
                    r = 'OK' if (a and a == b) else ('缺失目标' if not b else ('缺失源' if not a else '不一致'))
                    w.writerow([k, a, b, r])
        else:
            add(14, 'SHA256 无缺失', False, '尚未计算')
            add(15, 'SHA256 全部一致', False, '尚未计算')
    else:
        print('\n[7] L3 SHA256 — 跳过（当前 L1L2 模式）')

    # ---------- 8. 证据文件 ----------
    print('\n[8] 证据文件')
    for i, fn in enumerate(['logs', 'baseline.json'], 16):
        p = os.path.join(EVIDENCE, fn)
        add(i, '存在 %s' % fn, os.path.exists(p))
    readme = os.path.join(WAREHOUSE, '00_仓库说明', 'README.md')
    add(18, 'README.md 存在', os.path.exists(readme))

    # ---------- 汇总 ----------
    print('\n' + '=' * 80)
    n_pass = sum(1 for r in results if r[2] == 'PASS')
    n_fail = sum(1 for r in results if r[2] == 'FAIL')
    n_warn = sum(1 for r in results if r[2] == 'WARN')
    print('结果: PASS %d / FAIL %d / WARN %d' % (n_pass, n_fail, n_warn))
    if n_fail:
        print('\n❌ 失败项:')
        for r in results:
            if r[2] == 'FAIL':
                print('  [%d] %s  %s' % (r[0], r[1], r[3]))
    verdict = '✅ 验收通过' if n_fail == 0 else '❌ 验收不通过'
    print('\n判定: %s' % verdict)
    print('=' * 80)

    # 写报告
    rpt = os.path.join(EVIDENCE, '迁移校验报告.md')
    os.makedirs(EVIDENCE, exist_ok=True)
    lines = ['# 迁移校验报告', '',
             '生成时间：%s' % datetime.datetime.now().strftime('%Y-%m-%d %H:%M:%S'),
             '校验级别：%s' % args.level, '',
             '## 判定', '', '**%s**' % verdict, '',
             'PASS %d / FAIL %d / WARN %d' % (n_pass, n_fail, n_warn), '',
             '## 明细', '',
             '| # | 检查项 | 结果 | 详情 |', '|---|---|---|---|']
    for no, name, st, detail in results:
        lines.append('| %d | %s | %s | %s |' % (no, name, st, detail))
    lines += ['', '## 数据规模', '',
              '| 项 | 值 |', '|---|---|',
              '| 源文件数 | %d |' % s_files,
              '| 源字节 | %.2f GB |' % (s_bytes / 1024**3),
              '| 排除文件数 | %d |' % excl_files,
              '| 目标文件数 | %d |' % d_files,
              '| 目标字节 | %.2f GB |' % (d_bytes / 1024**3)]
    with open(rpt, 'w', encoding='utf-8') as f:
        f.write('\n'.join(lines))
    print('报告: %s' % rpt)

    return 0 if n_fail == 0 else 1


if __name__ == '__main__':
    sys.exit(main())
