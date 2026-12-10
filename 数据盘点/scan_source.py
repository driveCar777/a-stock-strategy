# -*- coding: utf-8 -*-
"""A股历史行情数据仓库：源数据完整盘点（只读）

不修改任何源文件。
输出：
  数据盘点/source_inventory.csv
  数据盘点/source_inventory_summary.md
"""
import os
import sys
import csv
import json
import zipfile
import datetime
from collections import defaultdict, Counter

SRC = r'D:\BaiduNetdiskDownload\【8】A股分钟+日频量价数据历史数据2000-26.4月【日更至今的店铺内也有】'
WS = r'D:\DeepseekHarness\股票分析投资'
OUT = os.path.join(WS, '数据盘点')
os.makedirs(OUT, exist_ok=True)

# ---------- 分类规则 ----------
EXT_CATEGORY = {
    '.csv': 'CSV文本', '.txt': 'TXT文本', '.tsv': 'TSV文本',
    '.xlsx': 'Excel', '.xls': 'Excel',
    '.parquet': 'Parquet', '.feather': 'Feather',
    '.db': '数据库', '.sqlite': '数据库', '.sqlite3': '数据库', '.duckdb': '数据库',
    '.h5': 'HDF5', '.hdf5': 'HDF5',
    '.zip': '压缩包', '.rar': '压缩包', '.7z': '压缩包', '.tar': '压缩包', '.gz': '压缩包',
    '.docx': '文档', '.doc': '文档', '.pdf': '文档', '.md': '文档',
    '.png': '图片', '.jpg': '图片', '.jpeg': '图片', '.gif': '图片',
    '.exe': '程序', '.bat': '程序', '.msi': '程序',
    '.json': 'JSON', '.pkl': 'Pickle', '.npy': 'Numpy',
}

# 路径关键词 -> 数据类型
PATH_RULES = [
    ('1分钟_前复权', '分钟K线-前复权'),
    ('1分钟', '分钟K线-1分钟'),
    ('5分钟', '分钟K线-5分钟'),
    ('15分钟', '分钟K线-15分钟'),
    ('30分钟', '分钟K线-30分钟'),
    ('60分钟', '分钟K线-60分钟'),
    ('日线', '日线'),
    ('分时', '分时数据'),
    ('指数', '指数数据'),
    ('京市', '北交所数据'),
    ('可转债', '可转债数据'),
    ('每只股票一个文件', '单股票文件'),
    ('1m_price', '分钟价格'),
    ('5m_price', '5分钟价格'),
    ('1d_price', '日线价格'),
]


def classify_type(relpath, fname, ext):
    low = (relpath + '/' + fname).replace('\\', '/')
    for kw, t in PATH_RULES:
        if kw in low:
            return t
    return EXT_CATEGORY.get(ext, '其他')


def rel(p):
    return os.path.relpath(p, SRC)


print('=' * 84)
print('扫描源目录（只读）')
print('=' * 84)
print('源: %s' % SRC)
print('开始: %s' % datetime.datetime.now().strftime('%H:%M:%S'))

rows = []
dir_stats = defaultdict(lambda: dict(n=0, size=0))
ext_stats = Counter()
ext_size = defaultdict(int)
type_stats = Counter()
type_size = defaultdict(int)
zip_list = []

total = 0
total_size = 0
errors = []

for root, dirs, files in os.walk(SRC):
    for f in files:
        p = os.path.join(root, f)
        try:
            st = os.stat(p)
        except Exception as e:
            errors.append((p, str(e)))
            continue
        r = rel(p)
        ext = os.path.splitext(f)[1].lower()
        size = st.st_size
        total += 1
        total_size += size
        # 顶层目录
        top = r.split(os.sep)[0] if os.sep in r else '(根目录)'
        dir_stats[top]['n'] += 1
        dir_stats[top]['size'] += size
        ext_stats[ext] += 1
        ext_size[ext] += size
        typ = classify_type(r, f, ext)
        type_stats[typ] += 1
        type_size[typ] += size
        rows.append(dict(
            relative_path=r,
            file_name=f,
            ext=ext,
            size_bytes=size,
            size_mb=round(size / 1024 / 1024, 3),
            mtime=datetime.datetime.fromtimestamp(st.st_mtime).strftime('%Y-%m-%d %H:%M:%S'),
            top_dir=top,
            data_type=typ,
            ext_category=EXT_CATEGORY.get(ext, '其他'),
        ))
        if ext in ('.zip', '.rar', '.7z'):
            zip_list.append((r, size))
    if total % 3000 < len(files):
        print('  进度: %d 文件 %s' % (total, datetime.datetime.now().strftime('%H:%M:%S')))

print('\n扫描完成: %d 文件, %.2f GB, 错误 %d'
      % (total, total_size / 1024**3, len(errors)))

# ---------- 保存 CSV ----------
csv_path = os.path.join(OUT, 'source_inventory.csv')
with open(csv_path, 'w', newline='', encoding='utf-8-sig') as fh:
    w = csv.DictWriter(fh, fieldnames=list(rows[0].keys()))
    w.writeheader()
    w.writerows(rows)
print('已保存: %s (%.1f MB)' % (csv_path, os.path.getsize(csv_path) / 1024 / 1024))

# ---------- 压缩包内部清单（抽样）----------
print('\n读取压缩包内容（不解释）…')
zip_info = []
for r, size in zip_list:
    p = os.path.join(SRC, r)
    if not zipfile.is_zipfile(p):
        zip_info.append(dict(zip=r, size_mb=round(size / 1024**2, 1),
                             readable=False, note='非标准zip'))
        continue
    try:
        with zipfile.ZipFile(p) as z:
            names = z.namelist()
            info = z.infolist()
            tot = sum(i.file_size for i in info)
            zip_info.append(dict(zip=r, size_mb=round(size / 1024**2, 1),
                                 readable=True, entries=len(names),
                                 uncompressed_mb=round(tot / 1024**2, 1),
                                 sample=names[:5]))
    except Exception as e:
        zip_info.append(dict(zip=r, size_mb=round(size / 1024**2, 1),
                             readable=False, note=str(e)[:60]))

with open(os.path.join(OUT, 'zip_contents.csv'), 'w', newline='', encoding='utf-8-sig') as fh:
    w = csv.DictWriter(fh, fieldnames=['zip', 'size_mb', 'readable', 'entries',
                                       'uncompressed_mb', 'sample', 'note'])
    w.writeheader()
    for z in zip_info:
        w.writerow({k: z.get(k, '') for k in w.fieldnames})
print('  压缩包 %d 个，已记录内部清单' % len(zip_info))

# ---------- 生成汇总 ----------
lines = []
lines.append('# A股历史行情数据 源数据盘点\n')
lines.append('盘点时间：%s\n' % datetime.datetime.now().strftime('%Y-%m-%d %H:%M:%S'))
lines.append('## 一、总览\n')
lines.append('| 项 | 值 |')
lines.append('|---|---|')
lines.append('| 源目录 | `%s` |' % SRC)
lines.append('| 文件总数 | **%s** |' % format(total, ','))
lines.append('| 总大小 | **%.2f GB** |' % (total_size / 1024**3))
lines.append('| 顶层目录数 | %d |' % len(dir_stats))
lines.append('| 读取错误 | %d |' % len(errors))
lines.append('')
lines.append('## 二、顶层目录分布\n')
lines.append('| 目录 | 文件数 | 大小(GB) | 占比 |')
lines.append('|---|---:|---:|---:|')
for d, s in sorted(dir_stats.items(), key=lambda x: -x[1]['size']):
    lines.append('| %s | %s | %.2f | %.1f%% |'
                 % (d, format(s['n'], ','), s['size'] / 1024**3,
                    100 * s['size'] / total_size if total_size else 0))
lines.append('')
lines.append('## 三、扩展名分布\n')
lines.append('| 扩展名 | 文件数 | 大小(GB) | 类别 |')
lines.append('|---|---:|---:|---|')
for e, n in ext_stats.most_common():
    lines.append('| %s | %s | %.2f | %s |'
                 % (e or '(无)', format(n, ','), ext_size[e] / 1024**3,
                    EXT_CATEGORY.get(e, '其他')))
lines.append('')
lines.append('## 四、数据类型分布\n')
lines.append('| 数据类型 | 文件数 | 大小(GB) |')
lines.append('|---|---:|---:|')
for t, n in type_stats.most_common():
    lines.append('| %s | %s | %.2f |' % (t, format(n, ','), type_size[t] / 1024**3))
lines.append('')
lines.append('## 五、压缩包清单\n')
lines.append('| 压缩包 | 大小(MB) | 可读 | 条目数 | 解压后(MB) |')
lines.append('|---|---:|---|---:|---:|')
for z in zip_info:
    lines.append('| %s | %.1f | %s | %s | %s |'
                 % (z['zip'], z['size_mb'], '✅' if z.get('readable') else '❌',
                    z.get('entries', '-'), z.get('uncompressed_mb', '-')))
lines.append('')
if errors:
    lines.append('## 六、读取错误\n')
    for p, e in errors[:20]:
        lines.append('- `%s`: %s' % (rel(p), e))
    lines.append('')

open(os.path.join(OUT, 'source_inventory_summary.md'), 'w', encoding='utf-8').write('\n'.join(lines))
print('已保存: source_inventory_summary.md')

# 控制台摘要
print('\n' + '=' * 84)
print('摘要')
print('=' * 84)
print('顶层目录:')
for d, s in sorted(dir_stats.items(), key=lambda x: -x[1]['size']):
    print('  %-44s %6s 文件  %8.2f GB' % (d[:42], format(s['n'], ','), s['size'] / 1024**3))
print('\n数据类型:')
for t, n in type_stats.most_common(12):
    print('  %-24s %6s 文件  %8.2f GB' % (t, format(n, ','), type_size[t] / 1024**3))
