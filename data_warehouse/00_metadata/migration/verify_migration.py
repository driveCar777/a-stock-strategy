# -*- coding: utf-8 -*-
r"""阶段B：迁移校验（源 D 盘 vs 目标 E 盘）

逐文件核对：相对路径、文件大小、SHA256
顺序读取，低负载（单文件串行，不并发）
"""
import os
import sys
import json
import hashlib
import datetime

OUT = r'D:\DeepseekHarness\股票分析投资\data_warehouse\00_metadata\migration'
os.makedirs(OUT, exist_ok=True)

PAIRS = [
    (r'D:\A股历史日线', r'E:\A股量化数据仓库\01_raw\D盘历史日线',
     'DS_MIGRATED_DAILY'),
    (r'D:\A股历史日线2', r'E:\A股量化数据仓库\01_raw\D盘历史日线2',
     'DS_MIGRATED_DAILY2'),
]


def sha256_file(p):
    h = hashlib.sha256()
    with open(p, 'rb') as f:
        while True:
            b = f.read(4 << 20)   # 4MB 块，降低随机读
            if not b:
                break
            h.update(b)
    return h.hexdigest()


def main():
    print('=' * 78)
    print('阶段B 迁移校验：逐文件 SHA256')
    print('=' * 78)

    all_rows = []
    summary = []
    for src, dst, dsid in PAIRS:
        print('\n【%s】' % dsid)
        print('  源: %s' % src)
        print('  目标: %s' % dst)
        sfiles = {}
        for dp, dn, fn in os.walk(src):
            for f in fn:
                full = os.path.join(dp, f)
                rel = os.path.relpath(full, src)
                sfiles[rel] = full
        tfiles = {}
        for dp, dn, fn in os.walk(dst):
            for f in fn:
                full = os.path.join(dp, f)
                rel = os.path.relpath(full, dst)
                tfiles[rel] = full

        print('  源文件 %d / 目标文件 %d' % (len(sfiles), len(tfiles)))
        missing_t = sorted(set(sfiles) - set(tfiles))
        extra_t = sorted(set(tfiles) - set(sfiles))
        if missing_t:
            print('  ❌ 目标缺失 %d: %s' % (len(missing_t), missing_t))
        if extra_t:
            print('  ❌ 目标多余 %d: %s' % (len(extra_t), extra_t))

        ok = 0
        bad_size = 0
        bad_hash = 0
        for i, rel in enumerate(sorted(sfiles), 1):
            sp = sfiles[rel]
            tp = tfiles.get(rel)
            row = dict(dataset_id=dsid, rel_path=rel,
                       source=sp, target=tp,
                       source_size=os.path.getsize(sp),
                       target_size=os.path.getsize(tp) if tp else None)
            if tp is None:
                row.update(status='target_missing', sha_match=None)
                all_rows.append(row)
                continue
            if row['source_size'] != row['target_size']:
                bad_size += 1
                row.update(status='size_mismatch', sha_match=False)
                all_rows.append(row)
                continue
            sh = sha256_file(sp)
            th = sha256_file(tp)
            row['source_sha256'] = sh
            row['target_sha256'] = th
            if sh == th:
                ok += 1
                row.update(status='ok', sha_match=True)
            else:
                bad_hash += 1
                row.update(status='sha_mismatch', sha_match=False)
            all_rows.append(row)
            print('    [%2d/%2d] %-18s %8.2f MB  %s'
                  % (i, len(sfiles), rel, row['source_size'] / 1024**2,
                     'OK' if sh == th else 'MISMATCH'))

        n_src = len(sfiles)
        n_tgt = len(tfiles)
        ssum = sum(os.path.getsize(p) for p in sfiles.values())
        tsum = sum(os.path.getsize(p) for p in tfiles.values())
        summary.append(dict(
            dataset_id=dsid, source=src, target=dst,
            source_files=n_src, target_files=n_tgt,
            files_match=(n_src == n_tgt),
            source_bytes=ssum, target_bytes=tsum,
            bytes_match=(ssum == tsum),
            sha_ok=ok, sha_bad=bad_hash, size_bad=bad_size,
            missing_target=len(missing_t), extra_target=len(extra_t),
            verdict=('PASS' if (n_src == n_tgt and ssum == tsum and
                                bad_hash == 0 and bad_size == 0 and
                                len(missing_t) == 0 and len(extra_t) == 0)
                     else 'FAIL')))
        print('  小计: SHA一致 %d / 不一致 %d / 大小不一致 %d'
              % (ok, bad_hash, bad_size))
        print('  结论: %s' % summary[-1]['verdict'])

    # 输出
    import csv
    p = os.path.join(OUT, 'sha256_verification.csv')
    keys = ['dataset_id', 'rel_path', 'source', 'target', 'source_size',
            'target_size', 'source_sha256', 'target_sha256', 'status',
            'sha_match']
    with open(p, 'w', encoding='utf-8-sig', newline='') as f:
        w = csv.DictWriter(f, fieldnames=keys, extrasaction='ignore')
        w.writeheader()
        for r in all_rows:
            w.writerow(r)
    print('\n  SHA256 明细: %s' % p)

    p2 = os.path.join(OUT, 'migration_summary.json')
    with open(p2, 'w', encoding='utf-8') as f:
        json.dump(dict(
            verified_at=datetime.datetime.now().strftime('%Y-%m-%d %H:%M:%S'),
            method='逐文件 4MB 块 SHA256，单文件串行，低负载',
            results=summary), f, ensure_ascii=False, indent=1)
    print('  汇总: %s' % p2)

    print('\n' + '=' * 78)
    print('校验总结')
    print('=' * 78)
    for s in summary:
        print('  %-20s 源%d/目标%d 文件  %s  SHA %d/%d  %s'
              % (s['dataset_id'], s['source_files'], s['target_files'],
                 '一致' if s['files_match'] else '不一致',
                 s['sha_ok'], s['sha_ok'] + s['sha_bad'], s['verdict']))

    overall = all(s['verdict'] == 'PASS' for s in summary)
    print('\n  总体: %s' % ('✅ PASS' if overall else '❌ FAIL'))
    return 0 if overall else 1


if __name__ == '__main__':
    sys.exit(main())
