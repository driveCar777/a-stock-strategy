# -*- coding: utf-8 -*-
r"""C3-4 第一批：BDP_Daily_None 小批量 staging

批次：20 只股票 × 2025 全年
低负载：串行读取 zip 内成员，不全量解压
"""
import os
import sys
import io
import time
import json
import zipfile
import datetime

BASE = r'E:\A股量化数据仓库\01_原始数据\百度网盘_2000-26.4'
Z_NONE = os.path.join(BASE, r'股票更新至4.30\每只股票一个文件\不复权.zip')
STAGE = r'E:\A股量化数据仓库\03_标准化数据\staging\c3_batch5_daily_none'
AUD = r'E:\A股量化数据仓库\06_备份与校验\stage_c\c3_batch5'
os.makedirs(STAGE, exist_ok=True)
os.makedirs(AUD, exist_ok=True)

sys.path.insert(0, r'D:\DeepseekHarness\股票分析投资')
sys.path.insert(0, r'D:\DeepseekHarness\股票分析投资\.pylibs')
sys.path.insert(0, r'C:\Users\Phoenix\.pylibs')
import pandas as pd

# 20 只股票：沪/深、不同板块、含试点3只
STOCKS = [
    '000001', '000002', '000063', '000333', '000651',   # 深主板
    '002111', '002415', '002594', '002860', '002916',   # 深中小
    '300353', '300750', '300059', '300124', '300274',   # 创业板
    '600000', '600036', '600519', '600276', '601318',   # 沪主板
]
YEAR = 2025


def read_member(zp, member):
    with zipfile.ZipFile(zp) as z:
        raw = z.read(member)
    for enc in ('utf-8-sig', 'gbk', 'gb18030'):
        try:
            return pd.read_csv(io.BytesIO(raw), encoding=enc)
        except Exception:
            continue
    raise RuntimeError('decode failed: %s' % member)


def build_index(zp):
    """建立 code -> member 索引（只读中央目录）"""
    idx = {}
    with zipfile.ZipFile(zp) as z:
        for n in z.namelist():
            if n.endswith('/') or not n.endswith('.csv'):
                continue
            base = os.path.basename(n)
            c6 = base.split('_')[0]
            if c6.isdigit() and len(c6) == 6:
                idx[c6] = n
    return idx


def main():
    t0 = time.time()
    print('=' * 80)
    print('C3-4 第一批：BDP_Daily_None staging')
    print('=' * 80)
    print('  股票: %d 只  年份: %d' % (len(STOCKS), YEAR))

    # ---------- 1. 索引（低负载，只读中央目录）----------
    print('\n[1] 建立成员索引（只读 zip 中央目录）')
    t_idx = time.time()
    idx = build_index(Z_NONE)
    print('  索引完成: %d 个成员, 耗时 %.1f 秒'
          % (len(idx), time.time() - t_idx))

    hit = [c for c in STOCKS if c in idx]
    miss = [c for c in STOCKS if c not in idx]
    print('  命中: %d / %d' % (len(hit), len(STOCKS)))
    if miss:
        print('  ⚠️ 缺失: %s' % miss)

    # ---------- 2. 转换 ----------
    print('\n[2] 转换（串行读取）')
    rows = []
    file_stats = []
    for i, c6 in enumerate(hit, 1):
        mem = idx[c6]
        t1 = time.time()
        df = read_member(Z_NONE, mem)
        df['dt'] = pd.to_datetime(df['日期'].astype(str), errors='coerce')
        sub = df[df['dt'].dt.year == YEAR]
        n_out = 0
        for _, r in sub.iterrows():
            rows.append(dict(
                trade_date=r['dt'].strftime('%Y-%m-%d'),
                code=c6 + ('.SH' if c6.startswith('6') else '.SZ'),
                name=str(r['名称']),
                open=float(r['开盘价']), high=float(r['最高价']),
                low=float(r['最低价']), close=float(r['收盘价']),
                pre_close=float(r['前收盘价'])
                if pd.notna(r['前收盘价']) else None,
                volume=float(r['成交量（股）']),
                amount=float(r['成交额（元）']),
                adj_factor=None,
                adjustment_type='none',
                source_id='BDP_Daily_None',
                source_file=mem,
                data_status='normal',
                quality_flags=''))
            n_out += 1
        file_stats.append(dict(
            code=c6, member=mem, src_rows=len(df), out_rows=n_out,
            sec=round(time.time() - t1, 3)))
        if i % 5 == 0:
            print('    进度 %d/%d  已输出 %d 行  耗时 %.1f 秒'
                  % (i, len(hit), len(rows), time.time() - t0))

    out = pd.DataFrame(rows)
    if len(out):
        out = out.sort_values(['trade_date', 'code']).reset_index(drop=True)
    p = os.path.join(STAGE, 'daily_none_2025.parquet')
    t_w = time.time()
    out.to_parquet(p, index=False)
    write_sec = time.time() - t_w
    print('\n  输出: %s (%d 行)' % (p, len(out)))

    # ---------- 3. 统计与校验 ----------
    print('\n[3] 统计')
    print('  行数: %d' % len(out))
    print('  股票数: %d' % out['code'].nunique())
    print('  交易日数: %d' % out['trade_date'].nunique())
    print('  理论值 20股 × ~243日 = ~4,860')
    print('  唯一(code,trade_date): %d'
          % out[['code', 'trade_date']].drop_duplicates().shape[0])
    dup = int(out.duplicated(['code', 'trade_date']).sum())
    print('  重复主键: %d' % dup)
    print('  空 close: %d' % int(out['close'].isna().sum()))
    print('  各股票行数分布:')
    cnt = out.groupby('code').size()
    print('    最小 %d / 中位 %d / 最大 %d'
          % (cnt.min(), int(cnt.median()), cnt.max()))

    # ---------- 4. manifest ----------
    elapsed = time.time() - t0
    man = dict(
        batch='c3_batch5_daily_none',
        created_at=datetime.datetime.now().strftime('%Y-%m-%d %H:%M:%S'),
        source='BDP_Daily_None（不复权.zip）',
        source_zip=Z_NONE,
        source_zip_size_mb=round(os.path.getsize(Z_NONE) / 1024**2, 1),
        stocks_requested=STOCKS,
        stocks_hit=hit,
        stocks_missed=miss,
        year=YEAR,
        rows=len(out),
        n_stock=int(out['code'].nunique()),
        n_day=int(out['trade_date'].nunique()),
        expected_rows_approx=4860,
        duplicate_keys=dup,
        null_close=int(out['close'].isna().sum()),
        volume_unit='股',
        amount_unit='元',
        volume_conversion='none（源即股）',
        adjustment_type='none',
        primary_key=['code', 'trade_date'],
        traceability=['source_id', 'source_file', 'trade_date', 'code'],
        missing_policy='缺失保持NULL，不补造',
        load_stats=dict(
            total_sec=round(elapsed, 1),
            index_sec=round(t_idx - t0, 1) if False else None,
            write_sec=round(write_sec, 2),
            members_read=len(hit),
            zip_fully_extracted=False,
            concurrency=1,
        ),
        per_file=file_stats,
        governance_rules_applied=[
            '原始数据只读，不物理删除',
            '保留 source_id/source_file/trade_date 追溯信息',
            '缺失保持NULL，不补造',
            '单一复权口径（none），不与其他口径混合',
            '明确主键 (code, trade_date)，非整行去重',
        ],
    )
    mp = os.path.join(STAGE, 'manifest.json')
    with open(mp, 'w', encoding='utf-8') as f:
        json.dump(man, f, ensure_ascii=False, indent=1)
    print('\n  总耗时: %.1f 秒' % elapsed)
    print('  manifest: %s' % mp)

    pd.DataFrame(file_stats).to_csv(
        os.path.join(AUD, 'c3_batch5_per_file_stats.csv'),
        index=False, encoding='utf-8-sig')
    out.to_csv(os.path.join(AUD, 'c3_batch5_sample.csv'),
               index=False, encoding='utf-8-sig')
    print('  审计副本已写 c3_batch5/')


if __name__ == '__main__':
    main()
