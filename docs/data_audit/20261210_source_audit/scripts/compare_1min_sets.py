# -*- coding: utf-8 -*-
"""第二阶段：四套 1 分钟数据逐条对比

四套：
  A. 沪深·按年汇总      2025_1min.zip  -> sz000001_2025.csv
  B. 沪深·按月归档      2025-01/20250102_1min.zip -> ?
  C. 沪深·前复权        2025_1min.zip  -> sh600000_2025.csv
  D. 分钟数据·Parquet   2025.zip -> 20250102.parquet

方法：从 zip 直接流式读取指定条目，不落盘、不解压。
"""
import os
import io
import csv
import zipfile
import random

BASE = (r'D:\BaiduNetdiskDownload\【8】A股分钟+日频量价数据历史数据2000-26.4月'
        r'【日更至今的店铺内也有】')

Z_ANNUAL = os.path.join(BASE, 'A股_分时数据_沪深', '1分钟_按年汇总')
Z_QFA = os.path.join(BASE, 'A股_分时数据_沪深', '1分钟_前复权_按年汇总')
Z_MONTH = os.path.join(BASE, 'A股_分时数据_沪深', '1分钟_按月归档')
Z_PARQUET = os.path.join(BASE, 'A股分钟数据', '1m_price_zip')


def show_entries(zpath, n=5):
    if not os.path.exists(zpath):
        return []
    with zipfile.ZipFile(zpath) as z:
        names = [i.filename for i in z.infolist() if not i.filename.endswith('/')]
    print('  %s' % os.path.basename(zpath))
    print('    条目 %d，样例: %s' % (len(names), names[:n]))
    return names


def read_csv_entry(zpath, entry, max_lines=None):
    """从 zip 读一个 csv 条目，返回表头和前几行"""
    with zipfile.ZipFile(zpath) as z:
        try:
            with z.open(entry) as f:
                txt = io.TextIOWrapper(f, encoding='utf-8', errors='ignore')
                rows = []
                for i, line in enumerate(txt):
                    if max_lines and i >= max_lines:
                        break
                    rows.append(line.rstrip('\n').split(','))
                return rows
        except KeyError:
            return None


print('=' * 90)
print('一、各数据集条目命名规则')
print('=' * 90)
for label, p in [('按年汇总', os.path.join(Z_ANNUAL, '2025_1min.zip')),
                 ('前复权', os.path.join(Z_QFA, '2025_1min.zip')),
                 ('分钟数据parquet', os.path.join(Z_PARQUET, '2025.zip'))]:
    print('\n【%s】' % label)
    show_entries(p, 4)

# 按月归档：找一个月份看条目
print('\n【按月归档】')
for m in ['2025-01', '2025-06', '2024-12']:
    md = os.path.join(Z_MONTH, m)
    if os.path.isdir(md):
        fs = sorted(os.listdir(md))
        print('  %s: %d 个文件, 样例 %s' % (m, len(fs), fs[:3]))
        if fs:
            sample_day_zip = os.path.join(md, fs[1])
            with zipfile.ZipFile(sample_day_zip) as z:
                names = [i.filename for i in z.infolist()][:4]
            print('    %s 内条目: %s' % (fs[1], names))
        break

print('\n' + '=' * 90)
print('二、同一股票同一天，四套数据逐条对比')
print('=' * 90)

# 用 2025-01-02（2025 年首个交易日）sz000001 平安银行
TEST_DAY = '20250102'
TEST_STOCK = 'sz000001'

# A. 按年汇总
ra = read_csv_entry(os.path.join(Z_ANNUAL, '2025_1min.zip'),
                    'sz000001_2025.csv', max_lines=400)
if ra:
    print('\n【A 按年汇总】表头: %s' % ra[0])
    # 筛选目标日期
    a_rows = [r for r in ra if TEST_DAY in r[0]] if ra else []
    print('  2025-01-02 前 3 行: %s' % (a_rows[:3] if a_rows else '本次读取范围内无该日'))

# 按月归档
md = os.path.join(Z_MONTH, '2025-01')
if os.path.isdir(md):
    dz = os.path.join(md, '%s_1min.zip' % TEST_DAY)
    if os.path.exists(dz):
        with zipfile.ZipFile(dz) as z:
            names = [i.filename for i in z.infolist() if not i.filename.endswith('/')]
        print('\n【B 按月归档】%s 内共 %d 条目' % (os.path.basename(dz), len(names)))
        target = [n for n in names if TEST_STOCK in n]
        print('  匹配 %s 的条目: %s' % (TEST_STOCK, target[:3]))
        if target:
            rb = read_csv_entry(dz, target[0], max_lines=6)
            print('  表头: %s' % rb[0])
            print('  前 3 行: %s' % rb[1:4])

# D. parquet
pz = os.path.join(Z_PARQUET, '2025.zip')
if os.path.exists(pz):
    with zipfile.ZipFile(pz) as z:
        names = [i.filename for i in z.infolist() if not i.filename.endswith('/')]
    tgt = [n for n in names if TEST_DAY in n]
    print('\n【D 分钟数据 parquet】匹配 %s 的条目: %s' % (TEST_DAY, tgt[:2]))
    if tgt:
        with zipfile.ZipFile(pz) as z:
            import tempfile
            data = z.read(tgt[0])
        tmp = os.path.join(tempfile.gettempdir(), 'sample_20250102.parquet')
        open(tmp, 'wb').write(data)
        import sys
        sys.path.insert(0, r'C:/Users/<USER>\.pylibs')
        sys.path.insert(0, r'D:\DeepseekHarness\股票分析投资\.pylibs')
        import pandas as pd
        df = pd.read_parquet(tmp)
        print('  列: %s  行: %d' % (list(df.columns), len(df)))
        sub = df[df['ts_code'].astype(str).str.contains('000001')]
        print('  sz000001 前 3 行:')
        print(sub.head(3).to_string() if len(sub) else df.head(3).to_string())
        os.remove(tmp)
