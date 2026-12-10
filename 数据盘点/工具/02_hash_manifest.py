# -*- coding: utf-8 -*-
"""全量 SHA256 清单计算（可中断续算）

用法：
  # 计算源
  python 02_hash_manifest.py --side source
  # 计算目标
  python 02_hash_manifest.py --side target
  # 指定自定义路径
  python 02_hash_manifest.py --root "D:\\xxx" --out "out.csv"

特性：
  * 全量计算，不抽样
  * 每 200 文件落盘，中断可续算
  * 已算过的文件自动跳过
  * 记录失败文件及原因
  * 保护 E:\\A股数据（只读，不写入）
"""
import os
import sys
import csv
import hashlib
import argparse
import time
import datetime

# ============ 配置 ============
SRC = r'D:\BaiduNetdiskDownload\【8】A股分钟+日频量价数据历史数据2000-26.4月【日更至今的店铺内也有】'
WAREHOUSE = r'E:\A股量化数据仓库'
DST = os.path.join(WAREHOUSE, '01_原始数据', '百度网盘_2000-26.4')
EVIDENCE = os.path.join(WAREHOUSE, '06_备份与校验')

# 受保护目录（禁止写入）
PROTECTED = [
    r'E:\A股数据',
    r'D:\A股历史日线',
    r'D:\A股历史日线2',
]

# 排除目录（不参与迁移和校验）
EXCLUDE_DIRS = [
    '♥♥♥♥外卖首单全返，全平台大额优惠卷♥♥♥♥',
]

CHUNK = 4 * 1024 * 1024      # 4 MB 读取块
FLUSH_EVERY = 200            # 每 200 文件落盘


def check_protected(path, label):
    abs_p = os.path.abspath(path)
    for p in PROTECTED:
        if abs_p.lower().startswith(os.path.abspath(p).lower()):
            raise SystemExit('❌ 安全拒绝：%s 路径 %s 落在受保护目录 %s 内'
                             % (label, abs_p, p))
    return abs_p


def sha256_file(path):
    h = hashlib.sha256()
    with open(path, 'rb') as f:
        while True:
            b = f.read(CHUNK)
            if not b:
                break
            h.update(b)
    return h.hexdigest()


def is_excluded(relpath):
    parts = relpath.split(os.sep)
    for p in parts:
        if p in EXCLUDE_DIRS:
            return True
    return False


def load_done(out_csv):
    done = {}
    if not os.path.exists(out_csv):
        return done
    try:
        with open(out_csv, encoding='utf-8-sig') as f:
            for r in csv.DictReader(f):
                if r.get('sha256') and r['sha256'] not in ('', 'ERROR'):
                    done[r['relative_path']] = r['sha256']
    except Exception:
        pass
    return done


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--side', choices=['source', 'target'], default=None)
    ap.add_argument('--root', default=None)
    ap.add_argument('--out', default=None)
    args = ap.parse_args()

    if args.root:
        root = args.root
        out_csv = args.out or os.path.join(EVIDENCE, 'SHA256_custom.csv')
    elif args.side == 'source':
        root = SRC
        out_csv = os.path.join(EVIDENCE, 'SHA256_源.csv')
    elif args.side == 'target':
        root = DST
        out_csv = os.path.join(EVIDENCE, 'SHA256_目标.csv')
    else:
        print('❌ 必须指定 --side 或 --root')
        sys.exit(1)

    root = check_protected(root, '扫描根')
    if not os.path.isdir(root):
        print('❌ 目录不存在: %s' % root)
        sys.exit(1)

    os.makedirs(os.path.dirname(out_csv), exist_ok=True)

    print('=' * 80)
    print('全量 SHA256 计算')
    print('=' * 80)
    print('  根目录: %s' % root)
    print('  输出:   %s' % out_csv)

    # 收集文件
    print('\n收集文件列表…')
    files = []
    for cur, dirs, fs in os.walk(root):
        for f in fs:
            p = os.path.join(cur, f)
            rel = os.path.relpath(p, root)
            if is_excluded(rel):
                continue
            try:
                st = os.stat(p)
            except Exception:
                continue
            files.append((rel, p, st.st_size))
    total_bytes = sum(x[2] for x in files)
    print('  待计算: %d 文件 / %.2f GB' % (len(files), total_bytes / 1024**3))

    # 续算：读已有结果
    done = load_done(out_csv)
    todo = [x for x in files if x[0] not in done]
    print('  已有结果: %d' % len(done))
    print('  待计算:   %d' % len(todo))

    if not todo:
        print('\n✅ 全部已完成，无需计算')
        return

    # 打开输出（追加模式，保留已有）
    write_header = not os.path.exists(out_csv) or os.path.getsize(out_csv) == 0
    fh = open(out_csv, 'a', newline='', encoding='utf-8-sig')
    w = csv.writer(fh)
    if write_header:
        w.writerow(['relative_path', 'size_bytes', 'sha256', 'mtime', 'status'])

    # 合并已有行（首次写入时，append 模式已包含）

    t0 = time.time()
    done_bytes = 0
    n_ok = 0
    n_err = 0
    errors = []

    try:
        for i, (rel, p, size) in enumerate(todo):
            try:
                h = sha256_file(p)
                mt = datetime.datetime.fromtimestamp(
                    os.stat(p).st_mtime).strftime('%Y-%m-%d %H:%M:%S')
                w.writerow([rel, size, h, mt, 'OK'])
                n_ok += 1
                done_bytes += size
            except Exception as e:
                w.writerow([rel, size, '', '', 'ERROR:%s' % str(e)[:80]])
                n_err += 1
                errors.append((rel, str(e)[:80]))

            if (i + 1) % FLUSH_EVERY == 0:
                fh.flush()
                os.fsync(fh.fileno())
                el = time.time() - t0
                speed = done_bytes / el / 1024**2 if el > 0 else 0
                pct = 100.0 * (i + 1) / len(todo)
                eta = (len(todo) - i - 1) * el / (i + 1) / 60 if el > 0 else 0
                print('  进度 %d/%d (%.1f%%)  %.2f GB  %.0f MB/s  剩余约 %.1f 分钟'
                      % (i + 1, len(todo), pct, done_bytes / 1024**3,
                         speed, eta), flush=True)
    finally:
        fh.flush()
        os.fsync(fh.fileno())
        fh.close()

    el = time.time() - t0
    print('\n' + '=' * 80)
    print('完成: 成功 %d, 失败 %d, 耗时 %.1f 分钟' % (n_ok, n_err, el / 60))
    if errors:
        print('失败文件:')
        for r, e in errors[:20]:
            print('  %s: %s' % (r, e))
    print('输出: %s' % out_csv)


if __name__ == '__main__':
    main()
