# -*- coding: utf-8 -*-
"""第三阶段：完整性审计 + 容量可行性

产出：
  reports/audit/dataset_inventory.csv
  reports/audit/audit_summary.md
"""
import os
import csv
from collections import defaultdict

ROOT = r'D:\DeepseekHarness\股票分析投资'
OUT = os.path.join(ROOT, 'reports', 'audit')
MANIFEST = os.path.join(OUT, 'file_manifest.csv')


def human(n):
    for u in ['B', 'KB', 'MB', 'GB', 'TB']:
        if n < 1024:
            return '%.1f %s' % (n, u)
        n /= 1024
    return '%.1f PB' % n


def main():
    rows = list(csv.DictReader(open(MANIFEST, encoding='utf-8-sig')))

    # ---- 数据集清单 ----
    groups = defaultdict(lambda: dict(n=0, size=0, raw=0, entries=0, zips=0, years=set()))

    for r in rows:
        parts = r['rel_path'].replace('/', os.sep).split(os.sep)
        key = os.sep.join(parts[1:3]) if len(parts) >= 3 else os.sep.join(parts)
        g = groups[key]
        g['n'] += 1
        g['size'] += int(r['size'])
        if r['ext'] == '.zip':
            g['zips'] += 1
            if r['uncompressed']:
                g['raw'] += int(r['uncompressed'])
            if r['entries']:
                g['entries'] += int(r['entries'])
        # 年份
        for y in range(2000, 2027):
            if str(y) in r['name']:
                g['years'].add(str(y))
                break

    print('=' * 100)
    print('数据集清单（%d 个目录）' % len(groups))
    print('=' * 100)
    print('%-58s %6s %10s %10s' % ('数据集', '文件', '压缩后', '解压后'))
    tot_zip = tot_raw = 0
    for k, v in sorted(groups.items(), key=lambda x: -x[1]['size']):
        if v['size'] < 10 * 1024 * 1024:
            continue
        tot_zip += v['size']
        tot_raw += v['raw']
        print('%-58s %6d %10s %10s' % (k[:56], v['n'], human(v['size']), human(v['raw'])))
    print('-' * 100)
    print('%-58s %6s %10s %10s' % ('合计', '', human(tot_zip), human(tot_raw)))

    # ---- 磁盘空间 ----
    print('\n' + '=' * 100)
    print('容量可行性')
    print('=' * 100)
    import shutil
    for drv in ['C:', 'D:', 'E:']:
        try:
            t, u, f = shutil.disk_usage(drv + '\\')
            print('  %s  总 %8s  已用 %8s  可用 %8s' % (drv, human(t), human(u), human(f)))
        except Exception:
            pass
    print('\n  全部 zip 解压后预计需要: %s' % human(tot_raw))

    # ---- 写 dataset_inventory.csv ----
    inv = os.path.join(OUT, 'dataset_inventory.csv')
    with open(inv, 'w', newline='', encoding='utf-8-sig') as f:
        w = csv.writer(f)
        w.writerow(['dataset', 'files', 'compressed_bytes', 'uncompressed_bytes', 'zip_count', 'zip_entries', 'years'])
        for k, v in sorted(groups.items(), key=lambda x: -x[1]['size']):
            w.writerow([k, v['n'], v['size'], v['raw'], v['zips'], v['entries'],
                        ','.join(sorted(v['years']))])
    print('\n已生成: %s' % inv)


if __name__ == '__main__':
    main()
