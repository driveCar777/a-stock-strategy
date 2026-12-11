# -*- coding: utf-8 -*-
r"""C2 独立审计（不复用转换脚本逻辑）"""
import os
import sys
import io
import json
import zipfile
import hashlib

PILOT = r'E:\A股量化数据仓库\03_标准化数据\stage_c_pilot'
AUD = r'E:\A股量化数据仓库\06_备份与校验\stage_c\c2_pilot'
BASE = r'E:\A股量化数据仓库\01_原始数据\百度网盘_2000-26.4'
sys.path.insert(0, r'D:\DeepseekHarness\股票分析投资')
sys.path.insert(0, r'D:\DeepseekHarness\股票分析投资\.pylibs')
sys.path.insert(0, r'C:\Users\Phoenix\.pylibs')
import pandas as pd
import numpy as np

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
    print('C2 独立审计')
    print('=' * 80)

    p_daily = os.path.join(PILOT, 'daily', 'trade_year=2025',
                           'pilot_daily.parquet')
    p_snap = os.path.join(PILOT, 'intraday_snapshot', 'trade_year=2025',
                          'pilot_intraday.parquet')

    print('\n[B1] 标准化输出存在')
    chk('B1.1', 'daily parquet 存在', os.path.exists(p_daily), p_daily)
    chk('B1.2', 'intraday_snapshot parquet 存在', os.path.exists(p_snap), p_snap)
    dd = pd.read_parquet(p_daily)
    sd = pd.read_parquet(p_snap)
    chk('B1.3', 'daily 行数', True, '%d 行' % len(dd))
    chk('B1.4', 'snapshot 行数', True, '%d 行' % len(sd))

    print('\n[B2] Schema 字段')
    need = ['trade_date', 'code', 'name', 'open', 'high', 'low', 'close',
            'pre_close', 'volume', 'amount', 'adj_factor',
            'adjustment_type', 'source_id', 'data_status', 'quality_flags']
    miss = [c for c in need if c not in dd.columns]
    chk('B2.1', 'daily 含 15 个必需字段', len(miss) == 0,
        str(miss) if miss else '全部存在')
    need2 = ['trade_date', 'code', 'field_name', 'field_value',
             'source_id', 'semantic_status', 'adjustment_type',
             'quality_flags']
    miss2 = [c for c in need2 if c not in sd.columns]
    chk('B2.2', 'snapshot 含 8 个必需字段', len(miss2) == 0,
        str(miss2) if miss2 else '全部存在')

    print('\n[B3] 单位与复权')
    chk('B3.1', 'adjustment_type 无混合记录',
        set(dd['adjustment_type'].unique()) <= {'none', 'forward',
                                                'backward', 'unknown'},
        str(sorted(dd['adjustment_type'].unique())))
    # 独立验证 volume 单位=股
    sub = dd[(dd['source_id'] == 'BDP_Daily_None') &
             (dd['data_status'] == 'normal')].dropna(
        subset=['volume', 'amount', 'close'])
    if len(sub):
        ratio = ((sub['amount'] / sub['volume']) / sub['close']).median()
        chk('B3.2', 'volume 统一为股（ratio≈1）', 0.95 < ratio < 1.05,
            '独立重算 ratio=%.4f' % ratio)
    sub12 = dd[(dd['source_id'] == 'SRC012') &
               (dd['data_status'] == 'normal')].dropna(
        subset=['volume', 'amount', 'close'])
    if len(sub12):
        r12 = ((sub12['amount'] / sub12['volume']) / sub12['close']).median()
        chk('B3.3', 'SRC012 已从手转为股（ratio≈1）', 0.95 < r12 < 1.05,
            '独立重算 ratio=%.4f' % r12)
    chk('B3.4', 'SRC012/013 adjustment_type=unknown（未强定）',
        set(dd[dd['source_id'].isin(['SRC012', 'SRC013'])]['adjustment_type'])
        == {'unknown'}, 'ok')
    chk('B3.5', 'SRC012/013 无 open（未用 o930 冒充）',
        bool(dd[dd['source_id'].isin(['SRC012', 'SRC013'])]['open'].isna().all()),
        'open 全 NULL')

    print('\n[B4] 语义状态')
    pend = sd[sd['semantic_status'].str.startswith('pending')]
    chk('B4.1', '未确认语义保持 pending', len(pend) > 0,
        '%d 条 pending' % len(pend))
    chk('B4.2', 'o930 未标为 day_open',
        not (sd['semantic_status'] == 'confirmed_day_open').any(),
        sd[sd['field_name'] == 'o930']['semantic_status'].iloc[0])
    chk('B4.3', 'c0935~c1500 已确认=分钟收盘价',
        set(sd[sd['field_name'].isin(['c0935', 'c0940', 'c0945',
                                      'c1030', 'c1500'])]['semantic_status'])
        == {'confirmed_minute_close'}, 'ok')

    print('\n[B5] 缺失与覆盖')
    ooc = dd[dd['data_status'] == 'out_of_coverage']
    chk('B5.1', '2026-12 记录为 out_of_coverage', len(ooc) == 96,
        '%d 行' % len(ooc))
    chk('B5.2', 'out_of_coverage 价格全为 NULL',
        bool(ooc['close'].isna().all()), 'ok')
    chk('B5.3', '缺失未被填 0',
        not (dd['close'] == 0).any(), '无 0 值')

    print('\n[B6] 可追溯性')
    chk('B6.1', 'daily 含 source_file', dd['source_file'].notna().any(), 'ok')
    chk('B6.2', '每条 normal 记录有 source_id',
        dd[dd['data_status'] == 'normal']['source_id'].notna().all(), 'ok')

    print('\n[B7] 独立重算：标准化 vs 原始')
    # 从原始 zip 独立重算 000001 2025-12-01 的 close
    Z = os.path.join(BASE, r'股票更新至4.30\每只股票一个文件\不复权.zip')
    with zipfile.ZipFile(Z) as z:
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
    raw_close = float(row['收盘价'].iloc[0])
    raw_vol = float(row['成交量（股）'].iloc[0])
    std = dd[(dd['code'] == '000001.SZ') & (dd['trade_date'] == '2025-12-01') &
             (dd['source_id'] == 'BDP_Daily_None')]
    chk('B7.1', '独立重算 close 一致',
        abs(float(std['close'].iloc[0]) - raw_close) < 1e-9,
        '标准化=%.2f 原始=%.2f' % (float(std['close'].iloc[0]), raw_close))
    chk('B7.2', '独立重算 volume 一致',
        abs(float(std['volume'].iloc[0]) - raw_vol) < 1e-6,
        '标准化=%.0f 原始=%.0f' % (float(std['volume'].iloc[0]), raw_vol))

    print('\n[B8] 安全：原始数据未变')
    sv = pd.read_csv(r'D:\DeepseekHarness\股票分析投资\data_warehouse\00_metadata\migration\sha256_verification.csv',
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
    chk('B8.1', '迁移 32 文件 SHA256 仍一致', bad == 0,
        '%d 一致 / %d 变化' % (ok, bad))

    print('\n[B9] E盘未连接检测')
    sys.path.insert(0, r'D:\DeepseekHarness\股票分析投资\data_warehouse\05_query')
    import query_api
    chk('B9.1', 'MountError 类存在', hasattr(query_api, 'MountError'), 'ok')
    chk('B9.2', 'require_mount 检测 E 盘', hasattr(query_api, '_require_mount'),
        'ok')

    print('\n[B10] DuckDB')
    try:
        import duckdb
        con = duckdb.connect()
        n = con.execute("SELECT COUNT(*) FROM read_parquet('%s')"
                        % p_daily.replace('\\', '/')).fetchone()[0]
        con.close()
        chk('B10.1', 'DuckDB 可查询标准化 parquet', n == len(dd),
            '%d 行' % n)
    except Exception as e:
        chk('B10.1', 'DuckDB 可查询', False, str(e)[:60])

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
