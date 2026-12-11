# -*- coding: utf-8 -*-
r"""C3 第一批独立审计 v2：修正 D4.3 检查逻辑

正确认知：
  前复权(forward) 以「最新价」为基准 -> 近期价格≈不复权，早期价格被缩放
  所以 2025-12 窗口内 forward≈none 是正确预期
  需额外验证：早期年份 forward 与 none 应显著不同
"""
import os
import sys
import io
import zipfile
import hashlib

STAGE = r'E:\A股量化数据仓库\03_标准化数据\staging\c3_batch1_daily'
BASE = r'E:\A股量化数据仓库\01_原始数据\百度网盘_2000-26.4'
sys.path.insert(0, r'D:\DeepseekHarness\股票分析投资')
sys.path.insert(0, r'D:\DeepseekHarness\股票分析投资\.pylibs')
sys.path.insert(0, r'C:\Users\Phoenix\.pylibs')
import pandas as pd

PASS, FAIL = [], []


def chk(no, name, ok, detail=''):
    ok = bool(ok)
    st = 'PASS' if ok else 'FAIL'
    (PASS if ok else FAIL).append((no, name, detail))
    print('  [%s] %-54s %s' % (st, name, detail))


def read_csv_member(zp, member):
    with zipfile.ZipFile(zp) as z:
        raw = z.read(member)
    for enc in ('utf-8-sig', 'gbk'):
        try:
            return pd.read_csv(io.BytesIO(raw), encoding=enc)
        except Exception:
            continue
    raise RuntimeError('decode')


def main():
    print('=' * 80)
    print('C3 第一批独立审计 v2（修正复权检查逻辑）')
    print('=' * 80)

    dn = pd.read_parquet(os.path.join(STAGE, 'daily_none.parquet'))
    dfw = pd.read_parquet(os.path.join(STAGE, 'daily_forward.parquet'))
    dbw = pd.read_parquet(os.path.join(STAGE, 'daily_backward.parquet'))
    d1d = pd.read_parquet(os.path.join(STAGE, 'daily_bdp1d.parquet'))
    dall = pd.read_parquet(os.path.join(STAGE, 'daily_bdpall_1995.parquet'))

    print('\n[D4] 复权口径语义验证（修正后）')

    # D4.3a: 近期窗口 forward ≈ none（正确预期）
    m = dn.merge(dfw, on=['code', 'trade_date'], suffixes=('_none', '_fwd'))
    if len(m):
        diff = (m['close_fwd'] / m['close_none'] - 1).abs()
        chk('D4.3a', '近期窗口 forward≈none（前复权基准=最新价）',
            float(diff.max()) < 0.01,
            '最大相对差 %.6f%%' % (100 * float(diff.max())))

    # D4.3b: backward vs none 应显著不同（后复权以早期为基准）
    mb = dn.merge(dbw, on=['code', 'trade_date'], suffixes=('_none', '_bwd'))
    if len(mb):
        r = (mb['close_bwd'] / mb['close_none'] - 1).abs()
        chk('D4.3b', '近期窗口 backward 与 none 有差异',
            float(r.max()) > 0.001,
            '最大相对差 %.4f%%' % (100 * float(r.max())))
        print('      样例（000001.SZ 2025-12-01）:')
        s = mb[(mb['code'] == '000001.SZ') &
               (mb['trade_date'] == '2025-12-01')]
        if len(s):
            print('        none=%.2f fwd=%.2f bwd=%.2f'
                  % (float(s['close_none'].iloc[0]),
                     float(m['close_fwd'].iloc[0])
                     if len(m) else float('nan'),
                     float(s['close_bwd'].iloc[0])))

    # D4.3c: 早期年份 forward 与 none 应显著不同（独立读原始 zip）
    print('\n      验证早期年份复权差异（独立读原始）：')
    Z_N = os.path.join(BASE, r'股票更新至4.30\每只股票一个文件\不复权.zip')
    Z_F = os.path.join(BASE, r'股票更新至4.30\每只股票一个文件\前复权.zip')
    with zipfile.ZipFile(Z_N) as z:
        memN = [n for n in z.namelist() if '000001' in n and n.endswith('.csv')][0]
    with zipfile.ZipFile(Z_F) as z:
        memF = [n for n in z.namelist() if '000001' in n and n.endswith('.csv')][0]
    n_df = read_csv_member(Z_N, memN)
    f_df = read_csv_member(Z_F, memF)
    for d0 in ['2000-01-04', '2010-01-04', '2025-12-01']:
        a = n_df[n_df['日期'].astype(str) == d0]
        b = f_df[f_df['日期'].astype(str) == d0]
        if len(a) and len(b):
            cn = float(a['收盘价'].iloc[0])
            cf = float(b['收盘价'].iloc[0])
            print('        %s: none=%.2f fwd=%.2f 比值=%.4f'
                  % (d0, cn, cf, cf / cn))
    # 2000 年比值应远小于 1
    a = n_df[n_df['日期'].astype(str) == '2000-01-04']
    b = f_df[f_df['日期'].astype(str) == '2000-01-04']
    if len(a) and len(b):
        r2000 = float(b['收盘价'].iloc[0]) / float(a['收盘价'].iloc[0])
        chk('D4.3c', '2000年 forward/none 显著 < 1（前复权缩放历史）',
            r2000 < 0.5, '比值=%.4f' % r2000)

    print('\n[D4.1/D4.2] 单位换算再确认')
    for lbl, d in [('BDP_Daily_All(手+千元->股+元)', dall),
                   ('BDP_Daily_None(股+元)', dn),
                   ('BDP_1d_price(股+元)', d1d)]:
        r = d.dropna(subset=['volume', 'amount', 'close']).iloc[0]
        ratio = (r['amount'] / r['volume']) / r['close']
        chk('D4.%s' % lbl[:10], '%s ratio≈1' % lbl, 0.95 < ratio < 1.05,
            'ratio=%.4f' % ratio)

    print('\n[D2] 复权口径分离再确认')
    for f, d in [('none', dn), ('forward', dfw), ('backward', dbw),
                 ('bdp1d', d1d), ('bdpall', dall)]:
        adjs = set(d['adjustment_type'].unique())
        chk('D2.%s' % f, '%s 单一口径' % f, len(adjs) == 1, str(sorted(adjs)))

    print('\n[D3] adj_factor')
    chk('D3.1', 'BDP_1d_price adj_factor 非空',
        d1d['adj_factor'].notna().all(),
        '非空 %d/%d' % (int(d1d['adj_factor'].notna().sum()), len(d1d)))
    for f, d in [('none', dn), ('forward', dfw), ('backward', dbw)]:
        chk('D3.%s' % f, '%s adj_factor=NULL（该源不提供因子）' % f,
            d['adj_factor'].isna().all(), 'ok')

    print('\n[D5] 独立重算 vs 原始')
    with zipfile.ZipFile(Z_N) as z:
        raw = z.read(memN)
    df = pd.read_csv(io.BytesIO(raw), encoding='utf-8-sig') \
        if True else None
    df['dt'] = pd.to_datetime(df['日期'].astype(str), errors='coerce')
    row = df[df['dt'] == pd.Timestamp('2025-12-01')]
    std = dn[(dn['code'] == '000001.SZ') & (dn['trade_date'] == '2025-12-01')]
    chk('D5.1', 'close 一致',
        abs(float(std['close'].iloc[0]) - float(row['收盘价'].iloc[0])) < 1e-9,
        '%.2f' % float(std['close'].iloc[0]))
    chk('D5.2', 'volume 一致',
        abs(float(std['volume'].iloc[0]) -
            float(row['成交量（股）'].iloc[0])) < 1e-6,
        '%.0f' % float(std['volume'].iloc[0]))

    print('\n[D6] 主键唯一')
    tot_dup = 0
    for f, d in [('none', dn), ('forward', dfw), ('backward', dbw),
                 ('bdp1d', d1d), ('bdpall', dall)]:
        dup = int(d.duplicated(subset=['code', 'trade_date']).sum())
        tot_dup += dup
    chk('D6.1', '全部文件无重复主键', tot_dup == 0, '%d 重复' % tot_dup)

    print('\n[D8] 安全')
    sv = pd.read_csv(
        r'D:\DeepseekHarness\股票分析投资\data_warehouse\00_metadata\migration\sha256_verification.csv',
        encoding='utf-8-sig')
    ok = bad = 0
    for _, r in sv.iterrows():
        tp = r['target']
        if not isinstance(tp, str) or not os.path.exists(tp):
            continue
        h = hashlib.sha256()
        with open(tp, 'rb') as fh:
            for bb in iter(lambda: fh.read(4 << 20), b''):
                h.update(bb)
        if h.hexdigest() == r['target_sha256']:
            ok += 1
        else:
            bad += 1
    chk('D8.1', '迁移 32 文件 SHA256 未变', bad == 0,
        '%d 一致 / %d 变化' % (ok, bad))

    print('\n' + '=' * 80)
    print('审计结果: PASS %d / FAIL %d' % (len(PASS), len(FAIL)))
    if FAIL:
        print('\n❌ 失败项:')
        for no, name, det in FAIL:
            print('  [%s] %s  %s' % (no, name, det))
    print('=' * 80)
    return 0 if not FAIL else 1


if __name__ == '__main__':
    sys.exit(main())
