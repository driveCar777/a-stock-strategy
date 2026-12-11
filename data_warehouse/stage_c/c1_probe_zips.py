# -*- coding: utf-8 -*-
r"""C1：百度网盘日线 ZIP 低负载探测

只读 ZIP 中央目录 + 少量成员头部，不解压全量。
"""
import os
import sys
import zipfile
import json

OUT = r'E:\A股量化数据仓库\06_备份与校验\stage_c\c1_audit'
os.makedirs(OUT, exist_ok=True)

BASE = r'E:\A股量化数据仓库\01_原始数据\百度网盘_2000-26.4'
ZIPS = [
    ('BDP_Daily_All', os.path.join(BASE, r'股票日线\股票全量数据.zip')),
    ('BDP_Daily_None', os.path.join(BASE, r'股票更新至4.30\每只股票一个文件\不复权.zip')),
    ('BDP_Daily_Fwd', os.path.join(BASE, r'股票更新至4.30\每只股票一个文件\前复权.zip')),
    ('BDP_Daily_Bwd', os.path.join(BASE, r'股票更新至4.30\每只股票一个文件\后复权.zip')),
    ('BDP_1d_price', os.path.join(BASE, r'A股分钟数据\1d_price.zip')),
]


def peek_zip(label, path, max_members=5):
    print('\n' + '=' * 78)
    print('[%s]' % label)
    print('  %s' % path)
    if not os.path.exists(path):
        print('  ❌ 文件不存在')
        return None
    size = os.path.getsize(path)
    print('  大小: %.1f MB' % (size / 1024**2))
    info = dict(label=label, path=path, size_bytes=size)
    try:
        with zipfile.ZipFile(path) as z:
            names = z.namelist()
            info['entries'] = len(names)
            print('  成员数: %d' % len(names))
            print('  前 %d 个成员:' % min(max_members, len(names)))
            for n in names[:max_members]:
                try:
                    zi = z.getinfo(n)
                    print('    %-52s %8.2f MB' % (n[-52:], zi.file_size / 1024**2))
                except Exception:
                    print('    %s' % n)
            # 读第一个可读成员头部
            for n in names:
                if n.endswith('/') or z.getinfo(n).file_size == 0:
                    continue
                try:
                    with z.open(n) as f:
                        head = f.read(2048)
                    for enc in ('utf-8-sig', 'utf-8', 'gbk', 'gb18030'):
                        try:
                            txt = head.decode(enc)
                            break
                        except UnicodeDecodeError:
                            continue
                    lines = txt.splitlines()[:3]
                    print('  样例成员: %s' % n)
                    for ln in lines:
                        print('    %s' % ln[:150])
                    info['sample_member'] = n
                    info['sample_header'] = lines[:2]
                except Exception as e:
                    print('  ⚠️ 读取样例失败: %s' % str(e)[:80])
                break
    except Exception as e:
        print('  ❌ 打开失败: %s' % str(e)[:120])
        info['error'] = str(e)[:200]
    return info


def main():
    print('=' * 78)
    print('C1：百度网盘日线 ZIP 探测（只读，不解压）')
    print('=' * 78)
    results = []
    for label, path in ZIPS:
        r = peek_zip(label, path)
        if r:
            results.append(r)
    p = os.path.join(OUT, 'zip_probe.json')
    with open(p, 'w', encoding='utf-8') as f:
        json.dump(results, f, ensure_ascii=False, indent=1,
                  default=lambda o: str(o))
    print('\n已保存: %s' % p)


if __name__ == '__main__':
    main()
