# -*- coding: utf-8 -*-
"""数据位置普查：只读元信息，不读内容，不修改任何文件"""
import os
import sys
from collections import defaultdict

ROOTS = [
    r'D:\BaiduNetdiskDownload',
    r'E:\A股数据',
    r'D:\A股历史日线',
    r'D:\A股历史日线2',
]

SKIP_EXT_CHECK = {'.tmp', '.part', '.downloading', '.crdownload'}


def dir_size(path, max_depth=3, cur=0):
    """返回 (总字节, 文件数, 各类扩展名统计)"""
    total = 0
    cnt = 0
    ext = defaultdict(lambda: [0, 0])
    try:
        with os.scandir(path) as it:
            for e in it:
                try:
                    if e.is_file(follow_symlinks=False):
                        s = e.stat().st_size
                        total += s
                        cnt += 1
                        x = os.path.splitext(e.name)[1].lower() or '(无扩展名)'
                        ext[x][0] += 1
                        ext[x][1] += s
                    elif e.is_dir(follow_symlinks=False) and cur < max_depth:
                        st, c, ex = dir_size(e.path, max_depth, cur + 1)
                        total += st
                        cnt += c
                        for k, v in ex.items():
                            ext[k][0] += v[0]
                            ext[k][1] += v[1]
                except (PermissionError, OSError):
                    continue
    except (PermissionError, OSError):
        pass
    return total, cnt, ext


def human(n):
    for u in ['B', 'KB', 'MB', 'GB', 'TB']:
        if n < 1024:
            return '%.1f %s' % (n, u)
        n /= 1024
    return '%.1f PB' % n


for root in ROOTS:
    if not os.path.isdir(root):
        print('【%s】不存在\n' % root)
        continue
    print('=' * 78)
    print('【%s】' % root)
    print('=' * 78)
    total, cnt, ext = dir_size(root, max_depth=6)
    print('  总计: %s  %d 个文件' % (human(total), cnt))
    print('\n  按扩展名:')
    for k, v in sorted(ext.items(), key=lambda x: -x[1][1])[:15]:
        print('    %-14s %8d 个  %10s' % (k, v[0], human(v[1])))
    print('\n  一级子目录:')
    try:
        with os.scandir(root) as it:
            subs = []
            for e in it:
                if e.is_dir(follow_symlinks=False):
                    st, c, _ = dir_size(e.path, max_depth=5)
                    subs.append((e.name, st, c))
            for name, st, c in sorted(subs, key=lambda x: -x[1])[:25]:
                print('    %-52s %10s  %6d 文件' % (name[:50], human(st), c))
    except Exception as ex:
        print('    列目录失败:', ex)
    print()
