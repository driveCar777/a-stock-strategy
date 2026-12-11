# -*- coding: utf-8 -*-
r"""基准校验：逐文件重算 SHA256，与 frozen_artifacts.json 比对

用法：
  python verify_baseline.py            # 全量校验
  python verify_baseline.py --quick    # 只校验 CSV/JSON/MD（跳过 parquet）
  python verify_baseline.py --json     # 输出 JSON 结果
"""
import os
import sys
import json
import hashlib
import argparse

WS = r'D:\DeepseekHarness\股票分析投资'
REG = os.path.join(WS, 'research', 'baseline_registry')
MANIFEST = os.path.join(REG, 'frozen_artifacts.json')


def sha256_file(p):
    h = hashlib.sha256()
    with open(p, 'rb') as f:
        for chunk in iter(lambda: f.read(1 << 20), b''):
            h.update(chunk)
    return h.hexdigest()


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--quick', action='store_true')
    ap.add_argument('--json', action='store_true')
    a = ap.parse_args()

    m = json.load(open(MANIFEST, encoding='utf-8'))
    arts = m['artifacts']
    print('基准版本: %s' % m['registry_version'])
    print('Git: %s (%s)' % (m['git']['commit_short'], m['git']['branch']))
    print('冻结文件: %d' % len(arts))
    print('=' * 76)

    ok = missing = mismatch = skipped = 0
    bad = []
    for x in arts:
        p = os.path.join(WS, x['path'].replace('/', os.sep))
        if a.quick and x['ext'] == '.parquet':
            skipped += 1
            continue
        if not os.path.exists(p):
            missing += 1
            bad.append(('MISSING', x['path'], '', ''))
            continue
        h = sha256_file(p)
        if h != x['sha256']:
            mismatch += 1
            bad.append(('MISMATCH', x['path'], x['sha256'][:12], h[:12]))
        else:
            ok += 1

    print('一致 %d / 不一致 %d / 缺失 %d / 跳过 %d'
          % (ok, mismatch, missing, skipped))
    if bad:
        print('\n异常明细:')
        for st, path, exp, got in bad:
            print('  [%s] %s  期望%s 实际%s' % (st, path, exp, got))
    else:
        print('\n✅ 全部一致，基准未被篡改')

    print('=' * 76)
    print('结论: %s' % ('PASS' if not bad else 'FAIL'))

    if a.json:
        print(json.dumps(dict(ok=ok, mismatch=mismatch, missing=missing,
                              skipped=skipped, bad=bad), ensure_ascii=False))
    return 0 if not bad else 1


if __name__ == '__main__':
    sys.exit(main())
