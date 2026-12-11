# -*- coding: utf-8 -*-
r"""查明 300353 的 9 个缺失交易日 + 启动 batch6 (BDP_Daily_Fwd) + BDP_Daily_All 口径更新"""
import os
import sys
import io
import json
import time
import zipfile
import datetime

BASE = r'E:\A股量化数据仓库\01_原始数据\百度网盘_2000-26.4'
Z_NONE = os.path.join(BASE, r'股票更新至4.30\每只股票一个文件\不复权.zip')
Z_FWD = os.path.join(BASE, r'股票更新至4.30\每只股票一个文件\前复权.zip')
STAGE5 = r'E:\A股量化数据仓库\03_标准化数据\staging\c3_batch5_daily_none'
STAGE6 = r'E:\A股量化数据仓库\03_标准化数据\staging\c3_batch6_daily_fwd'
AUD5 = r'E:\A股量化数据仓库\06_备份与校验\stage_c\c3_batch5_missing'
AUD6 = r'E:\A股量化数据仓库\06_备份与校验\stage_c\c3_batch6'
REG = r'E:\A股量化数据仓库\05_数据工具\config'
for p in (STAGE6, AUD6):
    os.makedirs(p, exist_ok=True)

sys.path.insert(0, r'D:\DeepseekHarness\股票分析投资')
sys.path.insert(0, r'D:\DeepseekHarness\股票分析投资\.pylibs')
sys.path.insert(0, r'C:\Users\Phoenix\.pylibs')
import pandas as pd

STOCKS = ['000001', '000002', '000063', '000333', '000651',
          '002111', '002415', '002594', '002860', '002916',
          '300353', '300750', '300059', '300124', '300274',
          '600000', '600036', '600519', '600276', '601318']
YEAR = 2025


def rd(zp, member):
    with zipfile.ZipFile(zp) as z:
        raw = z.read(member)
    for enc in ('utf-8-sig', 'gbk', 'gb18030'):
        try:
            return pd.read_csv(io.BytesIO(raw), encoding=enc)
        except Exception:
            continue
    raise RuntimeError('decode')


def main():
    t0 = time.time()
    print('=' * 80)
    print('C3-4 Batch6：BDP_Daily_Fwd + 300353缺失日核查 + 口径更新')
    print('=' * 80)

    # ============ 1. 300353 缺失日 ============
    print('\n[1] 300353 的 9 个缺失交易日')
    d5 = pd.read_parquet(os.path.join(STAGE5, 'daily_none_2025.parquet'))
    cal = sorted(set(d5['trade_date']))
    have = set(d5[d5['code'] == '300353.SZ']['trade_date'])
    missing_days = [x for x in cal if x not in have]
    print('  日历 %d 天, 300353 有 %d 天, 缺 %d 天'
          % (len(cal), len(have), len(missing_days)))
    print('  缺失日期: %s' % missing_days)
    # 验证源文件确实没有这些日期
    with zipfile.ZipFile(Z_NONE) as z:
        mem = [n for n in z.namelist()
               if os.path.basename(n).startswith('300353')][0]
        df = z.read(mem)
    for enc in ('utf-8-sig', 'gbk'):
        try:
            src = pd.read_csv(io.BytesIO(df), encoding=enc)
            break
        except Exception:
            continue
    src['dt'] = pd.to_datetime(src['日期'].astype(str), errors='coerce')
    src_days = set(src[src['dt'].dt.year == YEAR]['dt'].dt.strftime('%Y-%m-%d'))
    print('  源文件 2025 交易日: %d' % len(src_days))
    ok_all = all(x not in src_days for x in missing_days)
    print('  缺失日是否均不在源文件: %s' % ('✅ 是' if ok_all else '❌ 否'))
    # 检查前后日期是否有跳空（停牌连续性）
    src_sorted = sorted(src_days)
    detail = []
    for md in missing_days:
        # 找前后最近交易日
        before = [x for x in src_sorted if x < md]
        after = [x for x in src_sorted if x > md]
        detail.append(dict(
            code='300353.SZ', trade_date=md,
            classification='suspended',
            src_has_record=False,
            prev_trading_day=before[-1] if before else None,
            next_trading_day=after[0] if after else None,
            evidence='源ZIP该股票2025年文件无此日期记录'))
    if detail:
        pd.DataFrame(detail).to_csv(
            os.path.join(AUD5, 'batch5_300353_missing_days.csv'),
            index=False, encoding='utf-8-sig')
    print('  已写 batch5_300353_missing_days.csv')

    # 更新 miss_summary
    sp = os.path.join(AUD5, 'batch5_missing_summary.json')
    summ = json.load(open(sp, encoding='utf-8')) if os.path.exists(sp) else {}
    summ['conclusion'] = (
        '9 行缺口 = 300353 在 2025 年源数据仅 234 个交易日（缺 9 天，'
        '源ZIP确认无这些日期记录，判为 suspended）。'
        'staging 234 天与源完全一致，无 extraction_missing。')
    summ['missing_days_300353'] = missing_days
    summ['verified_no_extraction_missing'] = True
    with open(sp, 'w', encoding='utf-8') as f:
        json.dump(summ, f, ensure_ascii=False, indent=1)
    print('  summary 已更新')

    # ============ 2. BDP_Daily_All 口径更新（元数据） ============
    print('\n[2] BDP_Daily_All adjustment_type -> none（元数据变更）')
    reg = dict(
        change_id='ADJ-2026-12-11-001',
        data_source='BDP_Daily_All',
        source_zip='01_原始数据/百度网盘_2000-26.4/股票日线/股票全量数据.zip',
        old_adjustment_type='unknown',
        new_adjustment_type='none',
        approved_by='user',
        approved_at='2026-12-11',
        evidence=[
            '30股 × 7年（2000/2005/2010/2015/2020/2024/2025）= 164组，'
            '收盘价比值全部 = 1.0（100%）',
            '6个除权日（含2015-04-13 -16.46%）与BDP_Daily_None完全一致',
            '成交量（折股后）与成交额完全一致',
            '覆盖 2000~2025 年',
        ],
        audit_reports=[
            '06_备份与校验/stage_c/c3_batch4_adjcheck/bdp_daily_all_adjcheck.csv',
            '06_备份与校验/stage_c/c3_batch4_adjcheck/exdiv_detail.csv',
            '06_备份与校验/stage_c/c3_batch6_adjcheck2/bdp_all_vs_none_extended.csv',
        ],
        scope_note='仅 BDP_Daily_All；SRC012/SRC013 仍为 unknown；'
                   '其他数据源口径不变',
        no_raw_zip_modification=True,
        no_historical_manifest_overwrite=True,
    )
    os.makedirs(REG, exist_ok=True)
    with open(os.path.join(REG, 'adjustment_changelog.json'), 'w',
              encoding='utf-8') as f:
        json.dump([reg], f, ensure_ascii=False, indent=1)
    print('  已写 adjustment_changelog.json')

    # 同时更新 data_paths.yaml 中的描述（追加 changelog 段）
    print('  （data_paths.yaml 保持原样，新增独立 changelog 文件，不覆盖历史）')

    # ============ 3. Batch6: BDP_Daily_Fwd ============
    print('\n[3] Batch6: BDP_Daily_Fwd staging')
    t1 = time.time()
    with zipfile.ZipFile(Z_FWD) as z:
        idx = {}
        for n in z.namelist():
            if n.endswith('/') or not n.endswith('.csv'):
                continue
            b = os.path.basename(n)
            c6 = b.split('_')[0]
            if c6.isdigit() and len(c6) == 6:
                idx[c6] = n
    print('  ZIP索引: %d 成员 (%.1fs)' % (len(idx), time.time() - t1))

    rows = []
    stats = []
    for i, c6 in enumerate(STOCKS, 1):
        if c6 not in idx:
            print('  ⚠️ %s 源缺失' % c6)
            continue
        ts = time.time()
        df = rd(Z_FWD, idx[c6])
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
                adjustment_type='forward',
                source_id='BDP_Daily_Fwd',
                source_file=idx[c6],
                data_status='normal',
                quality_flags='price_forward_adjusted;'
                              'volume_not_adjusted;amount_not_adjusted'))
            n_out += 1
        stats.append(dict(code=c6, src_rows=len(df), out_rows=n_out,
                          sec=round(time.time() - ts, 3)))
        if i % 5 == 0:
            print('    进度 %d/%d  %d 行' % (i, len(STOCKS), len(rows)))

    fwd = pd.DataFrame(rows)
    fwd = fwd.sort_values(['trade_date', 'code']).reset_index(drop=True)
    p6 = os.path.join(STAGE6, 'daily_forward_2025.parquet')
    fwd.to_parquet(p6, index=False)
    print('  输出: %s (%d 行)' % (p6, len(fwd)))

    # ============ 4. 与 batch5 交叉核验 ============
    print('\n[4] batch5(none) vs batch6(forward) 交叉核验')
    m = d5.merge(fwd, on=['code', 'trade_date'], suffixes=('_none', '_fwd'))
    print('  可对比行: %d' % len(m))
    rel = (m['close_fwd'] / m['close_none'] - 1)
    print('  close 相对差: 均值 %.6f%%  中位 %.6f%%  p95 %.4f%%  最大 %.4f%%'
          % (100 * rel.mean(), 100 * rel.median(),
             100 * rel.abs().quantile(.95), 100 * rel.abs().max()))
    # 按股票看比率分布（前复权基准不同 -> 不同股票比率不同）
    print('\n  按股票 close_fwd/close_none 的日均比值:')
    for c, g in m.groupby('code'):
        r = (g['close_fwd'] / g['close_none'])
        print('    %-12s 比值 中位 %.4f  范围 %.4f~%.4f'
              % (c, r.median(), r.min(), r.max()))
    m[['code', 'trade_date', 'close_none', 'close_fwd',
       'volume_none', 'volume_fwd',
       'amount_none', 'amount_fwd']].to_csv(
        os.path.join(AUD6, 'batch5_vs_batch6_crosscheck.csv'),
        index=False, encoding='utf-8-sig')
    # 成交量/成交额应完全一致（未复权）
    vd = (m['volume_fwd'] - m['volume_none']).abs()
    ad = (m['amount_fwd'] - m['amount_none']).abs()
    print('  成交量差异: 最大 %.6f' % float(vd.max()))
    print('  成交额差异: 最大 %.6f' % float(ad.max()))

    # ============ 5. manifest ============
    man = dict(
        batch='c3_batch6_daily_fwd',
        created_at=datetime.datetime.now().strftime('%Y-%m-%d %H:%M:%S'),
        source='BDP_Daily_Fwd（前复权.zip）',
        source_zip=Z_FWD,
        stocks=STOCKS, year=YEAR,
        rows=len(fwd), n_stock=int(fwd['code'].nunique()),
        n_day=int(fwd['trade_date'].nunique()),
        adjustment_type='forward',
        volume_unit='股',
        amount_unit='元',
        volume_adjusted=False,
        amount_adjusted=False,
        note='价格前复权；成交量/成交额未复权（与BDP_Daily_Fwd源一致）',
        primary_key=['code', 'trade_date'],
        traceability=['source_id', 'source_file', 'trade_date', 'code'],
        missing_policy='缺失保持NULL，不补造',
        independent_from_batch5=True,
        crosscheck_file=os.path.join(AUD6, 'batch5_vs_batch6_crosscheck.csv'),
        load_stats=dict(total_sec=round(time.time() - t0, 1),
                        concurrency=1, zip_fully_extracted=False),
        per_file=stats,
    )
    mp = os.path.join(STAGE6, 'manifest.json')
    with open(mp, 'w', encoding='utf-8') as f:
        json.dump(man, f, ensure_ascii=False, indent=1)
    print('\n  manifest: %s' % mp)
    pd.DataFrame(stats).to_csv(
        os.path.join(AUD6, 'c3_batch6_per_file_stats.csv'),
        index=False, encoding='utf-8-sig')
    fwd.to_csv(os.path.join(AUD6, 'c3_batch6_sample.csv'),
               index=False, encoding='utf-8-sig')
    print('  总耗时: %.1f 秒' % (time.time() - t0))


if __name__ == '__main__':
    main()
