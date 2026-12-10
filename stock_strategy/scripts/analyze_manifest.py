# -*- coding: utf-8 -*-
"""第二阶段：分析数据清单，识别重叠与完整性

只读 reports/audit/file_manifest.csv，不改任何数据文件。
"""
import os
import csv
import zipfile
from collections import defaultdict, Counter

ROOT = r'D:\DeepseekHarness\股票分析投资'
OUT = os.path.join(ROOT, 'reports', 'audit')
MANIFEST = os.path.join(OUT, 'file_manifest.csv')


def human(n):
    for u in ['B', 'KB', 'MB', 'GB', 'TB']:
        if n < 1024:
            return '%.1f%s' % (n, u)
        n /= 1024
    return '%.1fPB' % n


def main():
    rows = list(csv.DictReader(open(MANIFEST, encoding='utf-8-sig')))
    print('清单 %d 行' % len(rows))

    # ---- 按二级目录分组 ----
    def key2(r):
        parts = r['rel_path'].split(os.sep)
        # rel_path 形如 【8】A股.../A股_分时数据_沪深/1分钟_按年汇总/2000_1min.zip
        if len(parts) >= 3:
            return os.sep.join(parts[1:3])
        return os.sep.join(parts[:2])

    groups = defaultdict(lambda: [0, 0, Counter()])
    for r in rows:
        k = key2(r)
        g = groups[k]
        g[0] += 1
        g[1] += int(r['size'])
        g[2][os.path.splitext(r['name'])[1].lower() or '(none)'] += 1

    print('\n' + '=' * 96)
    print('按二级目录分组（按大小排序）')
    print('=' * 96)
    print('%-62s %7s %10s' % ('目录', '文件数', '大小'))
    for k, v in sorted(groups.items(), key=lambda x: -x[1][1]):
        print('%-62s %7d %10s' % (k[:60], v[0], human(v[1])))

    # ---- 分钟数据集专项 ----
    print('\n' + '=' * 96)
    print('分钟数据集完整性')
    print('=' * 96)

    DATASETS = {
        '沪深·1分钟_按年汇总': 'A股_分时数据_沪深\\1分钟_按年汇总',
        '沪深·1分钟_前复权_按年汇总': 'A股_分时数据_沪深\\1分钟_前复权_按年汇总',
        '沪深·5分钟_按年汇总': 'A股_分时数据_沪深\\5分钟_按年汇总',
        '沪深·15分钟_按年汇总': 'A股_分时数据_沪深\\15分钟_按年汇总',
        '沪深·30分钟_按年汇总': 'A股_分时数据_沪深\\30分钟_按年汇总',
        '沪深·60分钟_按年汇总': 'A股_分时数据_沪深\\60分钟_按年汇总',
        '分钟数据·1m_price_zip': 'A股分钟数据\\1m_price_zip',
        '分钟数据·5m_price_zip': 'A股分钟数据\\5m_price_zip',
        '复盘大师·1分钟_沪深': 'A股_分时数据_复盘大师\\1分钟_沪深_按年汇总',
    }
    YEARS = [str(y) for y in range(2000, 2027)]
    coverage = {}
    for label, sub in DATASETS.items():
        files = [r for r in rows if sub.replace('\\', os.sep) in r['rel_path'].replace('/', os.sep)]
        years = set()
        for r in files:
            nm = r['name']
            for y in YEARS:
                if y in nm:
                    years.add(y)
        coverage[label] = dict(n=len(files), size=sum(int(r['size']) for r in files),
                               years=sorted(years))
        miss = [y for y in YEARS if y not in years]
        print('\n%-30s %3d 个文件  %8s' % (label, len(files), human(coverage[label]['size'])))
        print('   有: %s' % (','.join(sorted(years)) if years else '无'))
        print('   缺: %s' % (','.join(miss) if miss else '无'))

    # ---- 重叠分析 ----
    print('\n' + '=' * 96)
    print('数据重叠分析（同一周期多套数据）')
    print('=' * 96)
    by_period = defaultdict(list)
    for label, c in coverage.items():
        if '1分钟' in label or '1m_price' in label:
            by_period['1分钟'].append(label)
        elif '5分钟' in label or '5m_price' in label:
            by_period['5分钟'].append(label)
        elif '15分钟' in label:
            by_period['15分钟'].append(label)
        elif '30分钟' in label:
            by_period['30分钟'].append(label)
        elif '60分钟' in label:
            by_period['60分钟'].append(label)
    for period, labels in by_period.items():
        print('\n【%s】共 %d 套数据:' % (period, len(labels)))
        for l in labels:
            c = coverage[l]
            print('  %-30s %3d 文件 %8s  年份 %s' % (l, c['n'], human(c['size']),
                                                    ','.join(c['years'][:2]) + '~' + c['years'][-1] if c['years'] else '-'))


if __name__ == '__main__':
    main()
