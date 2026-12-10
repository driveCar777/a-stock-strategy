# -*- coding: utf-8 -*-
"""第一阶段：全量数据文件普查（只读元信息）

产出：
  reports/audit/file_manifest.csv
  reports/audit/zip_contents.csv

原则：
  * 只读，不修改、不解压、不删除任何文件
  * zip 只读中央目录（zipfile.infolist），不读内容
  * 单个文件异常不影响整体
"""
import os
import sys
import csv
import zipfile
import datetime

ROOT = r'D:\DeepseekHarness\股票分析投资'
OUT = os.path.join(ROOT, 'reports', 'audit')
os.makedirs(OUT, exist_ok=True)

DATA_ROOTS = [
    r'D:\BaiduNetdiskDownload\【8】A股分钟+日频量价数据历史数据2000-26.4月【日更至今的店铺内也有】',
    r'E:\A股数据',
    r'D:\A股历史日线',
    r'D:\A股历史日线2',
]

SKIP_DIR_NAMES = {'GTA6', '__pycache__', '$RECYCLE.BIN', 'System Volume Information'}


def human(n):
    for u in ['B', 'KB', 'MB', 'GB', 'TB']:
        if n < 1024:
            return '%.1f%s' % (n, u)
        n /= 1024
    return '%.1fPB' % n


def walk_files(root):
    """生成器：遍历所有文件，跳过指定目录"""
    for dirpath, dirnames, filenames in os.walk(root):
        dirnames[:] = [d for d in dirnames if d not in SKIP_DIR_NAMES]
        for fn in filenames:
            yield os.path.join(dirpath, fn)


def main():
    manifest = []
    zipinfo = []
    total_size = 0
    ext_stat = {}

    for root in DATA_ROOTS:
        if not os.path.isdir(root):
            print('跳过不存在的目录: %s' % root)
            continue
        print('扫描 %s …' % root, flush=True)
        n = 0
        for p in walk_files(root):
            try:
                st = os.stat(p)
            except OSError:
                continue
            n += 1
            total_size += st.st_size
            ext = os.path.splitext(p)[1].lower() or '(none)'
            e = ext_stat.setdefault(ext, [0, 0])
            e[0] += 1
            e[1] += st.st_size

            rel = os.path.relpath(p, os.path.dirname(root))
            row = dict(path=p, rel_path=rel, root=os.path.basename(root),
                       name=os.path.basename(p), ext=ext, size=st.st_size,
                       mtime=datetime.datetime.fromtimestamp(st.st_mtime).strftime('%Y-%m-%d %H:%M:%S'),
                       entries='', uncompressed='', first_entry='', last_entry='', note='')
            # zip 中央目录
            if ext == '.zip':
                try:
                    with zipfile.ZipFile(p) as z:
                        infos = z.infolist()
                        row['entries'] = len(infos)
                        row['uncompressed'] = sum(i.file_size for i in infos)
                        names = [i.filename for i in infos]
                        if names:
                            row['first_entry'] = names[0]
                            row['last_entry'] = names[-1]
                        for i, nm in zip(infos[:5], names[:5]):
                            zipinfo.append(dict(zip_path=p, entry=nm, size=i.file_size,
                                                date_time='%04d-%02d-%02d' % i.date_time[:3]))
                except Exception as e:
                    row['note'] = 'ZIP_ERR: %s' % str(e)[:60]
            elif ext in ('.rar', '.rpf', '.xvd'):
                row['note'] = '需专用工具，未读内部'
            manifest.append(row)
            if n % 2000 == 0:
                print('  %s 已扫描 %d 个文件' % (os.path.basename(root), n), flush=True)

    # 写 manifest
    mpath = os.path.join(OUT, 'file_manifest.csv')
    cols = ['path', 'rel_path', 'root', 'name', 'ext', 'size', 'mtime',
            'entries', 'uncompressed', 'first_entry', 'last_entry', 'note']
    with open(mpath, 'w', newline='', encoding='utf-8-sig') as f:
        w = csv.DictWriter(f, fieldnames=cols)
        w.writeheader()
        w.writerows(manifest)

    zpath = os.path.join(OUT, 'zip_contents_sample.csv')
    with open(zpath, 'w', newline='', encoding='utf-8-sig') as f:
        w = csv.DictWriter(f, fieldnames=['zip_path', 'entry', 'size', 'date_time'])
        w.writeheader()
        w.writerows(zipinfo)

    # 控制台汇总
    print('\n' + '=' * 78)
    print('普查完成')
    print('=' * 78)
    print('文件总数: %d' % len(manifest))
    print('总大小  : %s' % human(total_size))
    print('\n按扩展名:')
    for k, v in sorted(ext_stat.items(), key=lambda x: -x[1][1])[:15]:
        print('  %-12s %7d 个  %10s' % (k, v[0], human(v[1])))
    print('\n按根目录:')
    roots = {}
    for r in manifest:
        x = roots.setdefault(r['root'], [0, 0])
        x[0] += 1
        x[1] += r['size']
    for k, v in sorted(roots.items(), key=lambda x: -x[1][1]):
        print('  %-56s %6d 个  %10s' % (k[:54], v[0], human(v[1])))
    print('\n已生成: %s' % mpath)
    print('已生成: %s' % zpath)


if __name__ == '__main__':
    main()
