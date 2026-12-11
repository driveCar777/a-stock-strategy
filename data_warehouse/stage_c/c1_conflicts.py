# -*- coding: utf-8 -*-
r"""C1：跨源冲突 / 重复 / 缺失比对（低负载，抽样）

比对对象：000001（平安银行）在 2025-01-02 等日期
只比较语义相同的字段
"""
import os
import sys
import io
import zipfile

OUT = r'E:\A股量化数据仓库\06_备份与校验\stage_c\c1_audit'
BASE = r'E:\A股量化数据仓库\01_原始数据\百度网盘_2000-26.4'
sys.path.insert(0, r'D:\DeepseekHarness\股票分析投资')
sys.path.insert(0, r'D:\DeepseekHarness\股票分析投资\.pylibs')
sys.path.insert(0, r'C:\Users\Phoenix\.pylibs')
import pandas as pd
import numpy as np

Z = dict(
    all=os.path.join(BASE, r'股票日线\股票全量数据.zip'),
    none=os.path.join(BASE, r'股票更新至4.30\每只股票一个文件\不复权.zip'),
    d1=os.path.join(BASE, r'A股分钟数据\1d_price.zip'),
)
SRC012 = r'E:\A股量化数据仓库\01_raw\D盘历史日线'

DATES = ['2025-01-02', '2025-01-03', '2023-06-15', '2020-07-14']


def rd(zp, member, nrows=None):
    with zipfile.ZipFile(zp) as z:
        raw = z.read(member)
    for enc in ('utf-8-sig', 'utf-8', 'gbk', 'gb18030'):
        try:
            return pd.read_csv(io.BytesIO(raw), encoding=enc, nrows=nrows)
        except Exception:
            continue
    raise RuntimeError('decode')


def find(zp, code):
    with zipfile.ZipFile(zp) as z:
        for n in z.namelist():
            if not n.endswith('/') and code in n:
                return n


def main():
    print('=' * 78)
    print('C1：跨源冲突比对')
    print('=' * 78)

    # ---- 加载各源 000001 ----
    src = {}
    # BDP_All
    try:
        df = rd(Z['all'], find(Z['all'], '000001.SZ'))
        df['trade_date'] = pd.to_datetime(df['交易日'].astype(str),
                                          format='%Y%m%d', errors='coerce')
        df = df.set_index('trade_date')
        src['BDP_Daily_All'] = df
        print('  BDP_Daily_All: %d 行' % len(df))
    except Exception as e:
        print('  BDP_All 失败 %s' % str(e)[:60])
    # BDP_None
    try:
        df = rd(Z['none'], '不复权/000001_金玥数据.csv')
        df['trade_date'] = pd.to_datetime(df['日期'].astype(str), errors='coerce')
        df = df.set_index('trade_date')
        src['BDP_Daily_None'] = df
        print('  BDP_Daily_None: %d 行' % len(df))
    except Exception as e:
        print('  BDP_None 失败 %s' % str(e)[:60])
    # SRC012
    try:
        frames = []
        for y in (2020, 2023, 2025):
            p = os.path.join(SRC012, '%d.parquet' % y)
            if os.path.exists(p):
                d = pd.read_parquet(p)
                d = d[d['code'].astype(str).isin(['sz000001', '000001'])]
                frames.append(d)
        if frames:
            df = pd.concat(frames)
            df['trade_date'] = pd.to_datetime(df['date'].astype(str),
                                              errors='coerce')
            df = df.set_index('trade_date')
            src['SRC012'] = df
            print('  SRC012: %d 行' % len(df))
    except Exception as e:
        print('  SRC012 失败 %s' % str(e)[:60])

    # ---- 逐日期逐字段比对 ----
    rows = []
    std_fields = ['open', 'high', 'low', 'close', 'volume', 'amount']

    def get_val(sid, d, field):
        if sid not in src:
            return None
        df = src[sid]
        if d not in df.index:
            return None
        r = df.loc[d]
        if isinstance(r, pd.DataFrame):
            r = r.iloc[0]
        try:
            if sid == 'BDP_Daily_All':
                m = {'open': '开盘价', 'high': '最高价', 'low': '最低价',
                     'close': '收盘价', 'volume': '成交量（手）',
                     'amount': '成交额（千元）'}
                v = float(r[m[field]])
                if field == 'volume':
                    v *= 100          # 手 -> 股
                if field == 'amount':
                    v *= 1000         # 千元 -> 元
                return v
            if sid == 'BDP_Daily_None':
                m = {'open': '开盘价', 'high': '最高价', 'low': '最低价',
                     'close': '收盘价', 'volume': '成交量（股）',
                     'amount': '成交额（元）'}
                return float(r[m[field]])
            if sid == 'SRC012':
                m = {'open': None, 'high': 'day_h', 'low': 'day_l',
                     'close': 'day_c', 'volume': 'vol', 'amount': 'amount'}
                if field == 'open':
                    return None    # SRC012 无 day_o
                v = float(r[m[field]])
                if field == 'volume':
                    v *= 100          # 手 -> 股
                return v
        except Exception:
            return None

    print('\n  比对明细（已统一为 元/股）:')
    print('  %-12s %-8s %-14s %-16s %-16s %-10s %s'
          % ('日期', '字段', 'BDP_All', 'BDP_None', 'SRC012', '最大相对差', '结论'))
    for d in DATES:
        ts = pd.Timestamp(d)
        for f in std_fields:
            vs = {}
            for sid in ('BDP_Daily_All', 'BDP_Daily_None', 'SRC012'):
                vs[sid] = get_val(sid, ts, f)
            avail = {k: v for k, v in vs.items() if v is not None}
            if len(avail) < 2:
                rows.append(dict(code='000001.SZ', trade_date=d, field=f,
                                 source_a=list(avail)[0] if avail else '',
                                 value_a=list(avail.values())[0] if avail else None,
                                 source_b='', value_b=None,
                                 absolute_diff=None, relative_diff=None,
                                 conflict_type='insufficient_sources',
                                 conclusion='可比源不足', evidence=''))
                continue
            vals = list(avail.values())
            mx = max(vals)
            mn = min(vals)
            rel = (mx - mn) / mx if mx else 0
            ctype = ('identical' if rel < 1e-9 else
                     ('precision' if rel < 1e-4 else 'material'))
            concl = ('完全一致' if ctype == 'identical' else
                     ('精度差异' if ctype == 'precision' else '存在实质差异'))
            a = list(avail.items())[0]
            b = list(avail.items())[-1]
            rows.append(dict(code='000001.SZ', trade_date=d, field=f,
                             source_a=a[0], value_a=a[1],
                             source_b=b[0], value_b=b[1],
                             absolute_diff=abs(a[1] - b[1]),
                             relative_diff=rel,
                             conflict_type=ctype,
                             conclusion=concl,
                             evidence='已统一单位后比较'))
            print('  %-12s %-8s %-14s %-16s %-16s %-10.6f %s'
                  % (d, f,
                     ('%.4f' % vs['BDP_Daily_All']) if vs['BDP_Daily_All'] else '-',
                     ('%.4f' % vs['BDP_Daily_None']) if vs['BDP_Daily_None'] else '-',
                     ('%.4f' % vs['SRC012']) if vs['SRC012'] else '-',
                     rel, concl))

    pd.DataFrame(rows).to_csv(os.path.join(OUT, 'c1_source_conflicts.csv'),
                              index=False, encoding='utf-8-sig')
    print('\n  已写 c1_source_conflicts.csv (%d 条)' % len(rows))
    n_mat = sum(1 for r in rows if r['conflict_type'] == 'material')
    n_id = sum(1 for r in rows if r['conflict_type'] == 'identical')
    print('  完全一致 %d / 精度差异 %d / 实质差异 %d / 源不足 %d'
          % (n_id,
             sum(1 for r in rows if r['conflict_type'] == 'precision'),
             n_mat,
             sum(1 for r in rows if r['conflict_type'] == 'insufficient_sources')))

    # ---- 重复识别 ----
    print('\n' + '=' * 78)
    print('C1：重复数据识别')
    print('=' * 78)
    dup = []
    # A 文件级：SRC012 vs SRC013 年月重叠文件
    import hashlib
    def sha(p):
        h = hashlib.sha256()
        with open(p, 'rb') as f:
            for b in iter(lambda: f.read(4 << 20), b''):
                h.update(b)
        return h.hexdigest()
    for y in (2020, 2021, 2022, 2023, 2024, 2025):
        p12 = os.path.join(SRC012, '%d.parquet' % y)
        p13 = os.path.join(r'E:\A股量化数据仓库\01_raw\D盘历史日线2',
                           '%d.parquet' % y)
        if os.path.exists(p12) and os.path.exists(p13):
            h12, h13 = sha(p12), sha(p13)
            same = h12 == h13
            dup.append(dict(
                dup_type='file_level', key='%d.parquet' % y,
                source_a='SRC012', source_b='SRC013',
                sha_a=h12[:16], sha_b=h13[:16],
                identical=same,
                conclusion='文件级完全重复' if same else
                '文件不同（SRC013含更多列，属业务重复非文件重复）',
                action='记录，不删除'))
            print('  %d.parquet: SHA %s' % (y, '相同' if same else '不同'))
    pd.DataFrame(dup).to_csv(os.path.join(OUT, 'c1_duplicate_records.csv'),
                             index=False, encoding='utf-8-sig')
    print('  已写 c1_duplicate_records.csv (%d 条)' % len(dup))

    # ---- 缺失识别 ----
    print('\n' + '=' * 78)
    print('C1：缺失识别')
    print('=' * 78)
    miss = []
    # SRC012 缺 day_o / pre_close
    for sid, missing in [
        ('SRC012', 'day_o(日开盘), pre_close(前收), pct_change(涨跌幅), adj_factor(复权因子)'),
        ('SRC013', 'day_o(日开盘), pre_close(前收), pct_change(涨跌幅), adj_factor(复权因子)'),
        ('BDP_Daily_All', 'adj_factor(复权因子), vwap'),
        ('BDP_Daily_None', 'adj_factor(复权因子), vwap'),
    ]:
        miss.append(dict(source_id=sid, missing_fields=missing,
                         can_fill_by_alias=False,
                         action='保持NULL，不得补造'))
        print('  %-16s 缺: %s' % (sid, missing[:50]))
    # 日期覆盖缺口
    for sid, start, end in [('BDP_Daily_All', '1991-04-03', '2025-12-31'),
                            ('SRC012', '2000-06-09', '2025-12-31'),
                            ('SRC013', '2020-01-02', '2025-12-31'),
                            ('BDP_1d_price', '2010-01-04', '2026-03-13')]:
        miss.append(dict(source_id=sid,
                         missing_fields='%s ~ %s 之外无覆盖' % (start, end),
                         can_fill_by_alias=False,
                         action='标记out_of_coverage，不得伪造'))
    pd.DataFrame(miss).to_csv(os.path.join(OUT, 'c1_missing_records.csv'),
                              index=False, encoding='utf-8-sig')
    print('  已写 c1_missing_records.csv (%d 条)' % len(miss))


if __name__ == '__main__':
    main()
