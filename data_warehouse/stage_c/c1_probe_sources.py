# -*- coding: utf-8 -*-
r"""C1：1d_price.zip 与三源对照探测（低负载）

只读少量成员，不做全量解压。
"""
import os
import sys
import io
import json
import zipfile

OUT = r'E:\A股量化数据仓库\06_备份与校验\stage_c\c1_audit'
os.makedirs(OUT, exist_ok=True)
BASE = r'E:\A股量化数据仓库\01_原始数据\百度网盘_2000-26.4'

sys.path.insert(0, r'D:\DeepseekHarness\股票分析投资')
sys.path.insert(0, r'D:\DeepseekHarness\股票分析投资\.pylibs')
sys.path.insert(0, r'C:\Users\Phoenix\.pylibs')
import pandas as pd

Z1D = os.path.join(BASE, r'A股分钟数据\1d_price.zip')


def probe_1d():
    print('=' * 76)
    print('[1] 1d_price.zip 结构探测')
    print('=' * 76)
    with zipfile.ZipFile(Z1D) as z:
        names = [n for n in z.namelist() if n.lower().endswith('.parquet')]
        print('  parquet 成员: %d' % len(names))
        ds = sorted(os.path.basename(n)[:8] for n in names)
        print('  日期范围: %s ~ %s' % (ds[0], ds[-1]))
        # 抽样读 3 个成员
        samples = [names[0], names[len(names) // 2], names[-1]]
        for n in samples:
            raw = z.read(n)
            df = pd.read_parquet(io.BytesIO(raw))
            print('\n  成员: %s  (%d 行, %d 列)' % (n, len(df), len(df.columns)))
            print('  列: %s' % list(df.columns))
            print('  样例:')
            print(df.head(2).to_string())
    return dict(entries=len(names), start=ds[0], end=ds[-1])


def read_bdp_member(zpath, member, nrows=None):
    with zipfile.ZipFile(zpath) as z:
        raw = z.read(member)
    for enc in ('utf-8-sig', 'utf-8', 'gbk', 'gb18030'):
        try:
            return pd.read_csv(io.BytesIO(raw), encoding=enc, nrows=nrows)
        except Exception:
            continue
    raise RuntimeError('decode failed')


def main():
    info = probe_1d()

    print('\n' + '=' * 76)
    print('[2] 百度网盘三版日线日期覆盖（抽样 000001）')
    print('=' * 76)
    Z_NONE = os.path.join(BASE, r'股票更新至4.30\每只股票一个文件\不复权.zip')
    Z_FWD = os.path.join(BASE, r'股票更新至4.30\每只股票一个文件\前复权.zip')
    Z_BWD = os.path.join(BASE, r'股票更新至4.30\每只股票一个文件\后复权.zip')
    Z_ALL = os.path.join(BASE, r'股票日线\股票全量数据.zip')

    covers = {}
    for label, zp, member in [
        ('BDP_Daily_None', Z_NONE, '不复权/000001_金玥数据.csv'),
        ('BDP_Daily_Fwd', Z_FWD, '前复权/000001_金玥数据.csv'),
        ('BDP_Daily_Bwd', Z_BWD, '后复权/000001_金玥数据.csv'),
    ]:
        try:
            df = read_bdp_member(zp, member)
            dc = '日期' if '日期' in df.columns else df.columns[0]
            ds = pd.to_datetime(df[dc].astype(str), errors='coerce')
            covers[label] = dict(rows=len(df), start=str(ds.min())[:10],
                                 end=str(ds.max())[:10],
                                 cols=len(df.columns))
            print('  %-18s %6d 行  %s ~ %s  %d 列'
                  % (label, len(df), str(ds.min())[:10],
                     str(ds.max())[:10], len(df.columns)))
        except Exception as e:
            print('  %-18s 失败 %s' % (label, str(e)[:70]))

    # 股票全量数据.zip 成员名是 mojibake，需按 code 匹配
    print('\n  BDP_Daily_All（股票全量数据.zip）:')
    try:
        with zipfile.ZipFile(Z_ALL) as z:
            cands = [n for n in z.namelist()
                     if n.lower().endswith('.csv') and '000001' in n]
        if cands:
            df = read_bdp_member(Z_ALL, cands[0])
            dc = '交易日' if '交易日' in df.columns else df.columns[0]
            ds = pd.to_datetime(df[dc].astype(str), errors='coerce')
            covers['BDP_Daily_All'] = dict(
                rows=len(df), start=str(ds.min())[:10],
                end=str(ds.max())[:10], cols=len(df.columns))
            print('    成员: %s' % cands[0][-40:])
            print('    %6d 行  %s ~ %s  %d 列'
                  % (len(df), str(ds.min())[:10], str(ds.max())[:10],
                     len(df.columns)))
            print('    列: %s' % list(df.columns)[:15])
        else:
            print('    ⚠️ 未找到 000001 成员')
    except Exception as e:
        print('    失败: %s' % str(e)[:80])

    print('\n' + '=' * 76)
    print('[3] SRC012 / SRC013 抽样')
    print('=' * 76)
    for label, p in [
        ('SRC012', r'E:\A股量化数据仓库\01_raw\D盘历史日线\2025.parquet'),
        ('SRC013', r'E:\A股量化数据仓库\01_raw\D盘历史日线2\2025.parquet'),
    ]:
        df = pd.read_parquet(p)
        print('  %-8s %8d 行  %d 列' % (label, len(df), len(df.columns)))
        print('    列: %s' % list(df.columns))
        sub = df[df['code'].astype(str).str.contains('000001', na=False)].head(2)
        if len(sub):
            print('    000001 样例:')
            print(sub.to_string())
        covers[label] = dict(rows=len(df), cols=len(df.columns))

    p = os.path.join(OUT, 'source_sample_probe.json')
    with open(p, 'w', encoding='utf-8') as f:
        json.dump(dict(zip_1d=info, coverage=covers), f,
                  ensure_ascii=False, indent=1, default=str)
    print('\n已保存: %s' % p)


if __name__ == '__main__':
    main()
