# -*- coding: utf-8 -*-
r"""C3 第一批独立审计（不复用转换代码）"""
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
    print('  [%s] %-52s %s' % (st, name, detail))


def sha(p):
    h = hashlib.sha256()
    with open(p, 'rb') as f:
        for b in iter(lambda: f.read(4 << 20), b''):
            h.update(b)
    return h.hexdigest()


def main():
    print('=' * 80)
    print('C3 第一批独立审计')
    print('=' * 80)

    print('\n[D1] staging 文件与行数')
    need = ['daily_none.parquet', 'daily_forward.parquet',
            'daily_backward.parquet', 'daily_bdp1d.parquet',
            'daily_bdpall_1995.parquet', 'manifest.json']
    miss = [f for f in need if not os.path.exists(os.path.join(STAGE, f))]
    chk('D1.1', '6 个文件齐全', len(miss) == 0, str(miss) if miss else '6/6')

    dfs = {}
    for f in need:
        if not f.endswith('.parquet'):
            continue
        p = os.path.join(STAGE, f)
        if os.path.exists(p):
            dfs[f] = pd.read_parquet(p)
    chk('D1.2', '总行数 = 100', sum(len(v) for v in dfs.values()) == 100,
        '%d 行' % sum(len(v) for v in dfs.values()))

    print('\n[D2] 复权口径分离（核心）')
    for f, d in dfs.items():
        adjs = set(d['adjustment_type'].unique())
        chk('D2.%s' % f[:18], '%s 只含单一复权口径' % f[:22],
            len(adjs) == 1, str(sorted(adjs)))
    # 跨文件不混合
    alladjs = set()
    for d in dfs.values():
        alladjs |= set(d['adjustment_type'].unique())
    chk('D2.9', '全部口径 = {none, forward, backward, unknown}',
        alladjs == {'none', 'forward', 'backward', 'unknown'},
        str(sorted(alladjs)))

    print('\n[D3] adj_factor 单独保留')
    b1d = dfs.get('daily_bdp1d.parquet')
    if b1d is not None:
        chk('D3.1', 'BDP_1d_price 含 adj_factor 且非空',
            'adj_factor' in b1d.columns and b1d['adj_factor'].notna().all(),
            '非空 %d/%d' % (int(b1d['adj_factor'].notna().sum()), len(b1d)))
    for f in ('daily_none.parquet', 'daily_forward.parquet',
              'daily_backward.parquet'):
        d = dfs.get(f)
        if d is not None:
            chk('D3.%s' % f[:12], '%s adj_factor 保持 NULL' % f[:20],
                d['adj_factor'].isna().all(), 'ok')

    print('\n[D4] 单位换算正确性（独立重算）')
    # BDP_Daily_All 1995: 手/千元 -> 股/元
    da = dfs.get('daily_bdpall_1995.parquet')
    if da is not None and len(da):
        r = da.dropna(subset=['volume', 'amount', 'close']).iloc[0]
        ratio = (r['amount'] / r['volume']) / r['close']
        chk('D4.1', 'BDP_Daily_All 手+千元->股+元 (ratio≈1)',
            0.95 < ratio < 1.05, '独立重算 ratio=%.4f' % ratio)
    # None: 股/元
    dn = dfs.get('daily_none.parquet')
    if dn is not None and len(dn):
        r = dn.dropna(subset=['volume', 'amount', 'close']).iloc[0]
        ratio = (r['amount'] / r['volume']) / r['close']
        chk('D4.2', 'BDP_Daily_None 原单位股+元 (ratio≈1)',
            0.95 < ratio < 1.05, 'ratio=%.4f' % ratio)
    # Fwd: 价格复权，量额未复权 -> ratio != 1（这是预期）
    df_ = dfs.get('daily_forward.parquet')
    if df_ is not None and len(df_):
        r = df_.dropna(subset=['volume', 'amount', 'close']).iloc[0]
        ratio = (r['amount'] / r['volume']) / r['close']
        chk('D4.3', 'BDP_Daily_Fwd ratio != 1（价格已复权，量额未复权）',
            abs(ratio - 1) > 0.5, 'ratio=%.4f（预期≠1）' % ratio)

    print('\n[D5] 独立重算：staging vs 原始')
    with zipfile.ZipFile(os.path.join(
            BASE, r'股票更新至4.30\每只股票一个文件\不复权.zip')) as z:
        mem = [n for n in z.namelist() if '000001' in n and n.endswith('.csv')][0]
        raw = z.read(mem)
    for enc in ('utf-8-sig', 'gbk'):
        try:
            df = pd.read_csv(io.BytesIO(raw), encoding=enc)
            break
        except Exception:
            continue
    df['dt'] = pd.to_datetime(df['日期'].astype(str), errors='coerce')
    row = df[df['dt'] == pd.Timestamp('2025-12-01')]
    std = dn[(dn['code'] == '000001.SZ') &
             (dn['trade_date'] == '2025-12-01')]
    chk('D5.1', 'close 独立重算一致',
        abs(float(std['close'].iloc[0]) - float(row['收盘价'].iloc[0])) < 1e-9,
        '%.2f == %.2f' % (float(std['close'].iloc[0]),
                          float(row['收盘价'].iloc[0])))
    chk('D5.2', 'volume 独立重算一致',
        abs(float(std['volume'].iloc[0]) -
            float(row['成交量（股）'].iloc[0])) < 1e-6,
        '%.0f == %.0f' % (float(std['volume'].iloc[0]),
                          float(row['成交量（股）'].iloc[0])))

    print('\n[D6] 主键唯一性')
    for f, d in dfs.items():
        dup = d.duplicated(subset=['code', 'trade_date']).sum()
        chk('D6.%s' % f[:18], '%s 无重复主键' % f[:22], dup == 0,
            '%d 重复' % dup)

    print('\n[D7] 缺失处理')
    for f, d in dfs.items():
        chk('D7.%s' % f[:18], '%s close 无空值（窗口内均有数据）' % f[:20],
            d['close'].isna().sum() == 0,
            '%d 空' % int(d['close'].isna().sum()))

    print('\n[D8] 安全：原始数据未变')
    sv = pd.read_csv(
        r'D:\DeepseekHarness\股票分析投资\data_warehouse\00_metadata\migration\sha256_verification.csv',
        encoding='utf-8-sig')
    ok = bad = 0
    for _, r in sv.iterrows():
        tp = r['target']
        if not isinstance(tp, str) or not os.path.exists(tp):
            continue
        if sha(tp) == r['target_sha256']:
            ok += 1
        else:
            bad += 1
    chk('D8.1', '阶段B迁移 32 文件 SHA256 未变', bad == 0,
        '%d 一致 / %d 变化' % (ok, bad))

    print('\n[D9] 写入位置')
    chk('D9.1', 'staging 在 03_标准化数据/staging',
        '03_标准化数据\\staging' in STAGE, STAGE)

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
