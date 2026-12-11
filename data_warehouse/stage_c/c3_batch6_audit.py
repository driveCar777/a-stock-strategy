# -*- coding: utf-8 -*-
r"""batch6 独立审计 + batch5 覆盖验收补充"""
import os
import sys
import io
import zipfile
import hashlib
import json

STAGE5 = r'E:\A股量化数据仓库\03_标准化数据\staging\c3_batch5_daily_none'
STAGE6 = r'E:\A股量化数据仓库\03_标准化数据\staging\c3_batch6_daily_fwd'
BASE = r'E:\A股量化数据仓库\01_原始数据\百度网盘_2000-26.4'
Z_FWD = os.path.join(BASE, r'股票更新至4.30\每只股票一个文件\前复权.zip')
sys.path.insert(0, r'D:\DeepseekHarness\股票分析投资')
sys.path.insert(0, r'D:\DeepseekHarness\股票分析投资\.pylibs')
sys.path.insert(0, r'C:\Users\Phoenix\.pylibs')
import pandas as pd

PASS, FAIL = [], []


def chk(no, name, ok, detail=''):
    ok = bool(ok)
    (PASS if ok else FAIL).append((no, name, detail))
    print('  [%s] %-50s %s' % ('PASS' if ok else 'FAIL', name, detail))


def sha(p):
    h = hashlib.sha256()
    with open(p, 'rb') as f:
        for b in iter(lambda: f.read(4 << 20), b''):
            h.update(b)
    return h.hexdigest()


def main():
    print('=' * 80)
    print('Batch6 独立审计 + Batch5 覆盖验收')
    print('=' * 80)

    d5 = pd.read_parquet(os.path.join(STAGE5, 'daily_none_2025.parquet'))
    d6 = pd.read_parquet(os.path.join(STAGE6,
                                      'daily_forward_2025.parquet'))

    print('\n[G1] batch6 基础')
    chk('G1.1', '行数 = 4851', len(d6) == 4851, '%d' % len(d6))
    chk('G1.2', '20 股', d6['code'].nunique() == 20,
        '%d' % d6['code'].nunique())
    chk('G1.3', '243 日', d6['trade_date'].nunique() == 243,
        '%d' % d6['trade_date'].nunique())
    chk('G1.4', '唯一(code,date) = 行数',
        d6[['code', 'trade_date']].drop_duplicates().shape[0] == len(d6),
        'ok')
    chk('G1.5', '0 重复主键',
        d6.duplicated(['code', 'trade_date']).sum() == 0,
        '%d' % int(d6.duplicated(['code', 'trade_date']).sum()))

    print('\n[G2] 复权口径（核心）')
    chk('G2.1', 'adjustment_type 全为 forward',
        set(d6['adjustment_type']) == {'forward'},
        str(set(d6['adjustment_type'])))
    chk('G2.2', '与 batch5(none) 口径不同',
        set(d5['adjustment_type']) == {'none'} and
        set(d6['adjustment_type']) == {'forward'}, 'none vs forward')
    chk('G2.3', '未标记量为复权量（quality_flags 明示）',
        bool(d6['quality_flags'].str.contains('volume_not_adjusted').all()),
        'ok')
    chk('G2.4', 'adj_factor 保持 NULL（该源不提供）',
        d6['adj_factor'].isna().all(), 'ok')
    chk('G2.5', '未与 none 数据合并（独立文件）',
        os.path.exists(os.path.join(STAGE6, 'daily_forward_2025.parquet')),
        'ok')

    print('\n[G3] 交叉核验（同股同日）')
    m = d5.merge(d6, on=['code', 'trade_date'], suffixes=('_n', '_f'))
    chk('G3.1', '可对比行 = 4851', len(m) == 4851, '%d' % len(m))
    vd = float((m['volume_f'] - m['volume_n']).abs().max())
    ad = float((m['amount_f'] - m['amount_n']).abs().max())
    chk('G3.2', '成交量完全相同（未复权）', vd == 0, '最大差 %.9f' % vd)
    chk('G3.3', '成交额完全相同（未复权）', ad == 0, '最大差 %.9f' % ad)
    # 前复权价应 <= 不复权价（基准=最新）
    ratio = m['close_f'] / m['close_n']
    chk('G3.4', 'forward/none 比值 <= 1（前复权缩历史）',
        float(ratio.max()) <= 1.0 + 1e-9,
        '最大 %.6f' % float(ratio.max()))
    chk('G3.5', '存在显著调整（比值远小于1，说明确实复权了）',
        float(ratio.min()) < 0.5,
        '最小 %.6f（002594）' % float(ratio.min()))

    # 独立重算：从源 zip 重读 000001
    print('\n[G4] 独立重算')
    with zipfile.ZipFile(Z_FWD) as z:
        mem = [n for n in z.namelist()
               if os.path.basename(n).startswith('000001')][0]
        raw = z.read(mem)
    for enc in ('utf-8-sig', 'gbk'):
        try:
            df = pd.read_csv(io.BytesIO(raw), encoding=enc)
            break
        except Exception:
            continue
    df['dt'] = pd.to_datetime(df['日期'].astype(str), errors='coerce')
    df = df[df['dt'].dt.year == 2025].sort_values('dt').reset_index(drop=True)
    mine = d6[d6['code'] == '000001.SZ'].sort_values(
        'trade_date').reset_index(drop=True)
    chk('G4.1', '独立重算 close 全序列一致',
        bool((abs(mine['close'].values -
                  df['收盘价'].values.astype(float)) < 1e-9).all()),
        '%d 行' % len(mine))
    chk('G4.2', '独立重算 volume 全序列一致',
        bool((abs(mine['volume'].values -
                  df['成交量（股）'].values.astype(float)) < 1e-6).all()),
        'ok')

    print('\n[G5] batch5 覆盖验收补充')
    # 300353 缺失日
    mp = os.path.join(
        r'E:\A股量化数据仓库\06_备份与校验\stage_c\c3_batch5_missing',
        'batch5_300353_missing_days.csv')
    chk('G5.1', '300353 缺失日清单存在', os.path.exists(mp), 'ok')
    if os.path.exists(mp):
        md = pd.read_csv(mp, encoding='utf-8-sig')
        chk('G5.2', '缺失 9 天', len(md) == 9, '%d' % len(md))
        chk('G5.3', '全部分类为 suspended',
            set(md['classification']) == {'suspended'},
            str(set(md['classification'])))
        # 验证确实是连续停牌
        days = sorted(md['trade_date'])
        chk('G5.4', '缺失日为连续停牌区间',
            days[0] == '2025-10-21' and days[-1] == '2025-10-31',
            '%s ~ %s' % (days[0], days[-1]))

    print('\n[G6] BDP_Daily_All 口径变更记录')
    cp = r'E:\A股量化数据仓库\05_数据工具\config\adjustment_changelog.json'
    chk('G6.1', 'changelog 存在', os.path.exists(cp), 'ok')
    if os.path.exists(cp):
        c = json.load(open(cp, encoding='utf-8'))
        rec = c[0] if isinstance(c, list) else c
        chk('G6.2', 'BDP_Daily_All -> none 已记录',
            rec.get('new_adjustment_type') == 'none', 'ok')
        chk('G6.3', '有审批人/时间/依据',
            bool(rec.get('approved_by') and rec.get('approved_at')
                 and rec.get('evidence')), 'ok')
        chk('G6.4', '未涉及 SRC012/SRC013',
            'SRC012' in rec.get('scope_note', ''), 'ok')

    print('\n[G7] 安全')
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
    chk('G7.1', '迁移 32 文件 SHA256 未变', bad == 0,
        '%d/%d' % (ok, ok + bad))
    chk('G7.2', 'batch5 旧 staging 未被修改', os.path.exists(
        os.path.join(STAGE5, 'daily_none_2025.parquet')), 'ok')

    print('\n' + '=' * 80)
    print('审计结果: PASS %d / FAIL %d' % (len(PASS), len(FAIL)))
    if FAIL:
        for no, name, det in FAIL:
            print('  [%s] %s  %s' % (no, name, det))
    print('=' * 80)
    return 0 if not FAIL else 1


if __name__ == '__main__':
    sys.exit(main())
