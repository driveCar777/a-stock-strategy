# -*- coding: utf-8 -*-
"""抽样读取各类数据，确认字段结构与覆盖范围（只读）"""
import os
import zipfile
import io
import csv
import datetime

SRC = r'D:\BaiduNetdiskDownload\【8】A股分钟+日频量价数据历史数据2000-26.4月【日更至今的店铺内也有】'
OUT = r'D:\DeepseekHarness\股票分析投资\数据盘点'


def peek_csv_in_zip(zpath, member, n=3, encodings=('utf-8', 'gbk', 'gb18030')):
    with zipfile.ZipFile(zpath) as z:
        raw = z.read(member)
    for enc in encodings:
        try:
            txt = raw.decode(enc)
            lines = txt.splitlines()
            return enc, lines[:n], len(lines)
        except UnicodeDecodeError:
            continue
    return None, [], 0


def show(title, zpath, member_contains=''):
    print('=' * 80)
    print(title)
    print('  zip: %s' % os.path.basename(zpath))
    if not os.path.exists(zpath):
        print('  ❌ 不存在')
        return
    with zipfile.ZipFile(zpath) as z:
        names = z.namelist()
    cand = [n for n in names if member_contains in n] if member_contains else names
    if not cand:
        cand = names
    m = cand[0]
    print('  成员: %s (%d/%d)' % (m, 1, len(names)))
    enc, lines, total = peek_csv_in_zip(zpath, m)
    print('  编码: %s  行数: %d' % (enc, total))
    for l in lines:
        print('    %s' % l[:110])


print('#' * 80)
print('# 1. 沪深 1分钟_按年汇总')
show('沪深 1分钟 2025', os.path.join(SRC, r'A股_分时数据_沪深\1分钟_按年汇总\2025_1min.zip'))

print('\n' + '#' * 80)
print('# 2. 前复权 1分钟')
show('前复权 2025', os.path.join(SRC, r'A股_分时数据_沪深\1分钟_前复权_按年汇总\2025_1min.zip'))

print('\n' + '#' * 80)
print('# 3. 复盘大师 1分钟_沪深')
show('复盘大师 2025', os.path.join(SRC, r'A股_分时数据_复盘大师\1分钟_沪深_按年汇总\2025_1min.zip'))

print('\n' + '#' * 80)
print('# 4. 5分钟_按年汇总')
show('5分钟 2025', os.path.join(SRC, r'A股_分时数据_沪深\5分钟_按年汇总\2025_5min.zip'))

print('\n' + '#' * 80)
print('# 5. 日线 股票全量数据.zip')
zp = os.path.join(SRC, r'股票日线\股票全量数据.zip')
with zipfile.ZipFile(zp) as z:
    ns = z.namelist()
csvs = [n for n in ns if n.endswith('.csv')]
print('  条目: %d, CSV: %d' % (len(ns), len(csvs)))
m = csvs[0]
print('  成员: %s' % m)
try:
    with zipfile.ZipFile(zp) as z:
        raw = z.read(m)
    for enc in ('utf-8-sig', 'utf-8', 'gbk', 'gb18030'):
        try:
            txt = raw.decode(enc)
            print('  编码: %s  行数: %d' % (enc, len(txt.splitlines())))
            for l in txt.splitlines()[:4]:
                print('    %s' % l[:110])
            break
        except UnicodeDecodeError:
            continue
except Exception as e:
    print('  ❌', e)

print('\n' + '#' * 80)
print('# 6. parquet 分钟数据 (1m_price_zip)')
zp = os.path.join(SRC, r'A股分钟数据\1m_price_zip\2025.zip')
if os.path.exists(zp):
    with zipfile.ZipFile(zp) as z:
        ns = z.namelist()
    print('  内部条目: %d' % len(ns))
    print('  前5个: %s' % ns[:5])
else:
    print('  2025.zip 不存在')
    d = os.path.join(SRC, r'A股分钟数据\1m_price_zip')
    print('  实际: %s' % sorted(os.listdir(d)))

print('\n' + '#' * 80)
print('# 7. 按月归档结构')
p = os.path.join(SRC, r'A股_分时数据_沪深\1分钟_按月归档')
months = sorted(os.listdir(p))
print('  月份数: %d (%s ~ %s)' % (len(months), months[0], months[-1]))
m0 = os.path.join(p, months[-1])
print('  最新月 %s 内容:' % months[-1])
for f in sorted(os.listdir(m0))[:5]:
    fp = os.path.join(m0, f)
    print('    %s (%.1f MB)' % (f, os.path.getsize(fp) / 1e6))

print('\n' + '#' * 80)
print('# 8. 股票更新至4.30')
p = os.path.join(SRC, r'股票更新至4.30\每只股票一个文件')
for f in sorted(os.listdir(p)):
    print('  %s (%.2f GB)' % (f, os.path.getsize(os.path.join(p, f)) / 1e9))

print('\n' + '#' * 80)
print('# 9. 可转债 / 指数列表')
for f in ['A股_分时数据_可转债\\可转债基础信息列表.csv',
          'A股_分时数据_指数\\指数列表_沪深京.csv']:
    fp = os.path.join(SRC, f)
    if not os.path.exists(fp):
        print('  ❌ %s' % f)
        continue
    print('  %s (%.1f MB)' % (f, os.path.getsize(fp) / 1e6))
    for enc in ('utf-8-sig', 'gbk', 'gb18030'):
        try:
            with open(fp, encoding=enc) as fh:
                lines = [next(fh) for _ in range(3)]
            print('    编码 %s' % enc)
            for l in lines:
                print('      %s' % l.strip()[:100])
            break
        except Exception:
            continue
