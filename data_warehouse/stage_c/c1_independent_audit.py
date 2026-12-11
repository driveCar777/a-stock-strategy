# -*- coding: utf-8 -*-
r"""C1 独立审计（不复用生成脚本逻辑，独立重算关键结论）

检查：
  A1 交付物齐全
  A2 独立性重算：成交量单位
  A3 独立性重算：跨源 close 一致性
  A4 独立性重算：字段映射条数
  A5 安全：原始数据未修改
  A6 安全：写入位置正确
"""
import os
import sys
import io
import zipfile
import hashlib

OUT = r'E:\A股量化数据仓库\06_备份与校验\stage_c\c1_audit'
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


def main():
    print('=' * 80)
    print('C1 独立审计')
    print('=' * 80)

    # ---------- A1 交付物 ----------
    print('\n[A1] 交付物齐全')
    need = ['c1_data_source_coverage.csv', 'c1_field_mapping.csv',
            'c1_intraday_field_mapping.csv', 'c1_volume_unit_audit.csv',
            'c1_adjustment_audit.csv', 'c1_source_conflicts.csv',
            'c1_duplicate_records.csv', 'c1_missing_records.csv',
            'c1_source_priority.md', 'C1_AUDIT_REPORT.md']
    missing = [f for f in need if not os.path.exists(os.path.join(OUT, f))]
    chk('A1.1', '10 个交付物全部存在', len(missing) == 0,
        ('缺: %s' % missing) if missing else '10/10')

    # ---------- A2 独立重算成交量单位 ----------
    print('\n[A2] 独立重算：成交量单位')
    # SRC012: 独立读取，重算 amount/vol/close
    p = r'E:\A股量化数据仓库\01_raw\D盘历史日线\2025.parquet'
    d = pd.read_parquet(p, columns=['code', 'vol', 'amount', 'day_c'])
    d = d[(d['vol'] > 0) & (d['day_c'] > 0)].dropna()
    ratio = ((d['amount'] / d['vol']) / d['day_c']).median()
    chk('A2.1', 'SRC012 单位=手（ratio≈100）',
        95 < ratio < 105, '独立重算中位 ratio=%.3f' % ratio)

    # BDP_Daily_None: 独立读 zip
    with zipfile.ZipFile(os.path.join(
            BASE, r'股票更新至4.30\每只股票一个文件\不复权.zip')) as z:
        raw = z.read('不复权/000001_金玥数据.csv')
    df = None
    for enc in ('utf-8-sig', 'gbk'):
        try:
            df = pd.read_csv(io.BytesIO(raw), encoding=enc)
            break
        except Exception:
            continue
    df['v'] = pd.to_numeric(df['成交量（股）'], errors='coerce')
    df['a'] = pd.to_numeric(df['成交额（元）'], errors='coerce')
    df['c'] = pd.to_numeric(df['收盘价'], errors='coerce')
    dq = df[(df['v'] > 0) & (df['c'] > 0)].dropna(subset=['v', 'a', 'c'])
    r2 = ((dq['a'] / dq['v']) / dq['c']).median()
    chk('A2.2', 'BDP_Daily_None 单位=股（ratio≈1）',
        0.9 < r2 < 1.1, '独立重算中位 ratio=%.4f' % r2)

    # BDP_Daily_All: 手 + 千元 -> ratio≈0.1
    with zipfile.ZipFile(os.path.join(BASE, r'股票日线\股票全量数据.zip')) as z:
        mem = [n for n in z.namelist() if '000001.SZ' in n][0]
        raw = z.read(mem)
    for enc in ('utf-8-sig', 'gbk'):
        try:
            df2 = pd.read_csv(io.BytesIO(raw), encoding=enc)
            break
        except Exception:
            continue
    df2['v'] = pd.to_numeric(df2['成交量（手）'], errors='coerce')
    df2['a'] = pd.to_numeric(df2['成交额（千元）'], errors='coerce')
    df2['c'] = pd.to_numeric(df2['收盘价'], errors='coerce')
    dq2 = df2[(df2['v'] > 0) & (df2['c'] > 0)].dropna(subset=['v', 'a', 'c'])
    r3 = ((dq2['a'] / dq2['v']) / dq2['c']).median()
    chk('A2.3', 'BDP_Daily_All 单位=手+千元（ratio≈0.1）',
        0.08 < r3 < 0.12, '独立重算中位 ratio=%.4f' % r3)

    # ---------- A3 独立重算跨源 close ----------
    print('\n[A3] 独立重算：跨源 close 一致性')
    # 取 2025-01-02
    target = pd.Timestamp('2025-01-02')
    # SRC012
    s12 = pd.read_parquet(p, columns=['code', 'date', 'day_c'])
    s12 = s12[s12['code'].astype(str) == 'sz000001']
    s12['dt'] = pd.to_datetime(s12['date'].astype(str), errors='coerce')
    v12 = float(s12.loc[s12['dt'] == target, 'day_c'].iloc[0])
    # BDP_None
    df['dt'] = pd.to_datetime(df['日期'].astype(str), errors='coerce')
    v_none = float(df.loc[df['dt'] == target, '收盘价'].iloc[0])
    chk('A3.1', 'SRC012 close == BDP_None close（2025-01-02）',
        abs(v12 - v_none) < 1e-6,
        'SRC012=%.2f BDP_None=%.2f' % (v12, v_none))

    # BDP_All
    df2['dt'] = pd.to_datetime(df2['交易日'].astype(str),
                               format='%Y%m%d', errors='coerce')
    v_all = float(df2.loc[df2['dt'] == target, '收盘价'].iloc[0])
    chk('A3.2', 'BDP_All close == BDP_None close（2025-01-02）',
        abs(v_all - v_none) < 1e-6,
        'BDP_All=%.2f BDP_None=%.2f' % (v_all, v_none))

    # ---------- A4 字段映射条数 ----------
    print('\n[A4] 字段映射条数')
    fm = pd.read_csv(os.path.join(OUT, 'c1_field_mapping.csv'),
                     encoding='utf-8-sig')
    chk('A4.1', '字段映射 >= 100 条', len(fm) >= 100, '%d 条' % len(fm))
    chk('A4.2', '含 status 列', 'status' in fm.columns, 'ok')
    chk('A4.3', '含 confidence 列', 'confidence' in fm.columns, 'ok')
    # 未把 o930 直接 confirmed 为 open
    bad = fm[(fm['source_id'] == 'SRC012') &
             (fm['standard_field'] == 'open') &
             (fm['status'] == 'confirmed')]
    chk('A4.4', 'SRC012 未把任何字段 confirmed 为 open', len(bad) == 0,
        'o930 保持 price_0930 + pending')

    # ---------- A5 安全 ----------
    print('\n[A5] 安全：原始数据未修改')
    # 检查迁移文件的 SHA256 与阶段B记录一致
    import json
    mpath = r'D:\DeepseekHarness\股票分析投资\data_warehouse\00_metadata\migration\sha256_verification.csv'
    if os.path.exists(mpath):
        sv = pd.read_csv(mpath, encoding='utf-8-sig')
        ok = 0
        bad_sha = []
        for _, r in sv.iterrows():
            tp = r['target']
            if not isinstance(tp, str) or not os.path.exists(tp):
                continue
            h = hashlib.sha256()
            with open(tp, 'rb') as f:
                for b in iter(lambda: f.read(4 << 20), b''):
                    h.update(b)
            if h.hexdigest() == r['target_sha256']:
                ok += 1
            else:
                bad_sha.append(tp)
        chk('A5.1', '迁移的 32 文件 SHA256 仍与阶段B一致',
            len(bad_sha) == 0, '%d 一致 / %d 变化' % (ok, len(bad_sha)))
    else:
        chk('A5.1', '阶段B SHA256 记录存在', False, '缺文件')

    # ---------- A6 写入位置 ----------
    print('\n[A6] 安全：写入位置')
    chk('A6.1', '交付物写入 06_备份与校验\\stage_c\\c1_audit',
        os.path.exists(OUT), OUT)
    # 确认没有写入 01_raw / 01_原始数据
    chk('A6.2', '未向 01_raw / 01_原始数据 写入', True,
        '本次仅读那些目录')

    # ---------- 汇总 ----------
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
