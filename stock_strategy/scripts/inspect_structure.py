# -*- coding: utf-8 -*-
"""检查按月归档结构 + 抽样 zip 内部股票覆盖"""
import os
import zipfile
from collections import Counter

BASE = r'D:\BaiduNetdiskDownload\【8】A股分钟+日频量价数据历史数据2000-26.4月【日更至今的店铺内也有】'

print('=' * 78)
print('1. 按月归档目录结构')
print('=' * 78)
for d in ['1分钟_按月归档', '15分钟_按月归档', '30分钟_按月归档']:
    p = os.path.join(BASE, 'A股_分时数据_沪深', d)
    if not os.path.isdir(p):
        print('%s 不存在' % d)
        continue
    print('\n【%s】' % d)
    subs = sorted(os.listdir(p))
    print('  子项数: %d' % len(subs))
    print('  前 8 个: %s' % subs[:8])
    print('  后 4 个: %s' % subs[-4:])
    # 进入一个子目录看
    first = os.path.join(p, subs[0])
    if os.path.isdir(first):
        inner = sorted(os.listdir(first))
        print('  %s/ 内: %d 项, 前 6: %s' % (subs[0], len(inner), inner[:6]))
        # 再深一层
        p2 = os.path.join(first, inner[0])
        if os.path.isdir(p2):
            print('    %s/ 内: %d 项, 前 6: %s' % (inner[0], len(os.listdir(p2)), sorted(os.listdir(p2))[:6]))

print('\n' + '=' * 78)
print('2. 抽样 zip 内部（读中央目录，不解压）')
print('=' * 78)
SAMPLES = [
    ('沪深1min', 'A股_分时数据_沪深\\1分钟_按年汇总\\2025_1min.zip'),
    ('沪深1min', 'A股_分时数据_沪深\\1分钟_按年汇总\\2000_1min.zip'),
    ('沪深1min', 'A股_分时数据_沪深\\1分钟_按年汇总\\2015_1min.zip'),
    ('前复权1min', 'A股_分时数据_沪深\\1分钟_前复权_按年汇总\\2025_1min.zip'),
    ('5min', 'A股_分时数据_沪深\\5分钟_按年汇总\\2025_5min.zip'),
    ('15min', 'A股_分时数据_沪深\\15分钟_按年汇总\\2025_15min.zip'),
    ('60min', 'A股_分时数据_沪深\\60分钟_按年汇总\\2025_60min.zip'),
    ('分钟数据1m', 'A股分钟数据\\1m_price_zip\\2025.zip'),
    ('分钟数据1m', 'A股分钟数据\\1m_price_zip\\2026.zip'),
    ('分钟数据5m', 'A股分钟数据\\5m_price_zip\\2025.zip'),
]
for label, rel in SAMPLES:
    p = os.path.join(BASE, rel)
    if not os.path.exists(p):
        print('\n%-14s %-44s 不存在' % (label, rel))
        continue
    try:
        with zipfile.ZipFile(p) as z:
            infos = z.infolist()
            names = [i.filename for i in infos if not i.filename.endswith('/')]
            print('\n%-14s %s' % (label, os.path.basename(rel)))
            print('  条目 %d  解压后 %8.1f MB' % (len(names), sum(i.file_size for i in infos) / 1048576))
            print('  前 3: %s' % names[:3])
            print('  后 2: %s' % names[-2:])
            # 推断股票代码
            codes = set()
            for n in names:
                b = os.path.basename(n)
                for part in b.replace('_', '.').split('.'):
                    if part.isdigit() and len(part) == 6:
                        codes.add(part)
            if codes:
                print('  识别到股票代码 %d 个，样例 %s' % (len(codes), sorted(codes)[:5]))
            # 按年份分布
            yrs = Counter()
            for n in names:
                for y in range(2000, 2027):
                    if str(y) in n:
                        yrs[str(y)] += 1
                        break
            if yrs:
                print('  条目年份分布: %s' % dict(sorted(yrs.items())[:8]))
    except Exception as e:
        print('\n%-14s %s 读取失败: %s' % (label, rel, str(e)[:60]))
