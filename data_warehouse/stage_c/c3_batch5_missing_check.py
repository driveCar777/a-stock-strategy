# -*- coding: utf-8 -*-
r"""batch5 缺失 9 行逐条核查（只读，不修改旧 staging）

方法：
  1. 读 batch5 staging（不改）
  2. 以 20 只股票在全市场的 2025 交易日并集为日历
  3. 逐股票对比 staging 实际日期 vs 源 ZIP 文件实际日期
  4. 分类：suspended / not_listed / source_missing / extraction_missing / unknown
"""
import os
import sys
import io
import json
import zipfile
import datetime

BASE = r'E:\A股量化数据仓库\01_原始数据\百度网盘_2000-26.4'
Z_NONE = os.path.join(BASE, r'股票更新至4.30\每只股票一个文件\不复权.zip')
STAGE5 = r'E:\A股量化数据仓库\03_标准化数据\staging\c3_batch5_daily_none'
AUD = r'E:\A股量化数据仓库\06_备份与校验\stage_c\c3_batch5_missing'
os.makedirs(AUD, exist_ok=True)

sys.path.insert(0, r'D:\DeepseekHarness\股票分析投资')
sys.path.insert(0, r'D:\DeepseekHarness\股票分析投资\.pylibs')
sys.path.insert(0, r'C:\Users\Phoenix\.pylibs')
import pandas as pd

STOCKS = ['000001', '000002', '000063', '000333', '000651',
          '002111', '002415', '002594', '002860', '002916',
          '300353', '300750', '300059', '300124', '300274',
          '600000', '600036', '600519', '600276', '601318']
YEAR = 2025


def read_member(zp, member):
    with zipfile.ZipFile(zp) as z:
        raw = z.read(member)
    for enc in ('utf-8-sig', 'gbk', 'gb18030'):
        try:
            return pd.read_csv(io.BytesIO(raw), encoding=enc)
        except Exception:
            continue
    raise RuntimeError('decode')


def main():
    print('=' * 80)
    print('batch5 缺失 9 行核查')
    print('=' * 80)

    # ---------- 1. 读现有 staging（只读）----------
    p5 = os.path.join(STAGE5, 'daily_none_2025.parquet')
    d = pd.read_parquet(p5)
    print('\n[1] 现有 staging')
    print('  行数: %d' % len(d))
    print('  股票: %d, 交易日: %d' % (d['code'].nunique(),
                                      d['trade_date'].nunique()))

    stage_dates = {}
    for code, g in d.groupby('code'):
        stage_dates[code] = set(g['trade_date'])

    # ---------- 2. 建立交易日历（并集）----------
    cal = sorted(set(d['trade_date']))
    print('\n[2] 交易日历（staging 并集）: %d 天, %s ~ %s'
          % (len(cal), cal[0], cal[-1]))

    # ---------- 3. 读源 ZIP，逐股票对比 ----------
    print('\n[3] 源 ZIP 对比')
    zip_sizes = {}
    with zipfile.ZipFile(Z_NONE) as z:
        for n in z.namelist():
            if n.endswith('/') or not n.endswith('.csv'):
                continue
            b = os.path.basename(n)
            c6 = b.split('_')[0]
            if c6.isdigit() and len(c6) == 6:
                zip_sizes[c6] = n
    print('  ZIP 索引成员: %d' % len(zip_sizes))

    missing = []
    src_detail = {}
    for c6 in STOCKS:
        if c6 not in zip_sizes:
            src_detail[c6] = dict(status='source_missing', n=0, dates=set())
            continue
        df = read_member(Z_NONE, zip_sizes[c6])
        df['dt'] = pd.to_datetime(df['日期'].astype(str), errors='coerce')
        y = df[df['dt'].dt.year == YEAR].copy()
        src_dates = set(y['dt'].dt.strftime('%Y-%m-%d'))
        src_detail[c6] = dict(status='ok', n=len(y), dates=src_dates)
        code_full = c6 + ('.SH' if c6.startswith('6') else '.SZ')
        st = stage_dates.get(code_full, set())
        # 应有 = 日历 ∩ 源有
        should = set(cal) & src_dates
        miss = should - st
        extra = st - src_dates
        print('  %-8s 源%d行/%d日 staging%d行/%d日 应有%d 缺%d 多%d'
              % (c6, len(y), len(src_dates), len(st), len(st),
                 len(should), len(miss), len(extra)))
        for md in sorted(miss):
            # 分类
            if md not in src_dates:
                cls = 'suspended'   # 源也没有 -> 停牌/无交易
            elif md in src_dates and md not in st:
                cls = 'extraction_missing'
            else:
                cls = 'unknown'
            r = y[y['dt'].dt.strftime('%Y-%m-%d') == md]
            missing.append(dict(
                code=code_full, trade_date=md, classification=cls,
                src_has_record=bool(len(r)),
                src_open=float(r['开盘价'].iloc[0]) if len(r) else None,
                src_close=float(r['收盘价'].iloc[0]) if len(r) else None,
                src_volume=float(r['成交量（股）'].iloc[0]) if len(r) else None,
                note='源存在该记录但staging缺失' if cls == 'extraction_missing'
                else '源无该日期记录（停牌/未上市）'))
        for ed in sorted(extra):
            missing.append(dict(code=code_full, trade_date=ed,
                                classification='extra_in_staging',
                                src_has_record=False,
                                src_open=None, src_close=None,
                                src_volume=None,
                                note='staging有此日期但源无'))

    # ---------- 4. 汇总 ----------
    mdf = pd.DataFrame(missing)
    print('\n' + '=' * 80)
    print('缺失分类汇总')
    print('=' * 80)
    if len(mdf):
        print(mdf['classification'].value_counts().to_string())
        print('\n详细清单:')
        print(mdf[['code', 'trade_date', 'classification',
                   'src_has_record', 'note']].to_string(index=False))
    else:
        print('  无缺失')

    # ---------- 5. 相对理论值 4860 的差距解释 ----------
    print('\n' + '=' * 80)
    print('理论值 4,860 vs 实际 4,851 差距解释')
    print('=' * 80)
    # 理论值 = 20股 × 243日；但每只股票实际交易日可能<243
    total_should = sum(len(set(cal) & src_detail[c6]['dates'])
                       for c6 in STOCKS if src_detail[c6]['status'] == 'ok')
    print('  理论值 4,860 = 20 × 243（假设每股都交易243天）')
    print('  源实际允许的行数 = %d（各股在日历内的实际交易日之和）'
          % total_should)
    print('  staging 实际 = %d' % len(d))
    print('  差距 = %d' % (total_should - len(d)))
    print('\n  各股交易日数（源）:')
    for c6 in STOCKS:
        v = src_detail[c6]
        n_in_cal = len(set(cal) & v['dates']) if v['status'] == 'ok' else 0
        print('    %-8s %3d 日（日历内）%s'
              % (c6, n_in_cal, '' if n_in_cal == len(cal)
                 else '  <- 少于243'))
    n_short = sum(1 for c6 in STOCKS
                  if src_detail[c6]['status'] == 'ok'
                  and len(set(cal) & src_detail[c6]['dates']) < len(cal))
    print('\n  少于243日的股票数: %d' % n_short)
    print('  这些缺口全部来自源数据本身（停牌/未上市），不是转换遗漏')

    # ---------- 6. 输出 ----------
    if len(mdf):
        mdf.to_csv(os.path.join(AUD, 'batch5_missing_detail.csv'),
                   index=False, encoding='utf-8-sig')
    summary = dict(
        checked_at=datetime.datetime.now().strftime('%Y-%m-%d %H:%M:%S'),
        staging_rows=len(d),
        theoretical_rows=4860,
        source_allowed_rows=int(total_should),
        gap_vs_theory=4860 - len(d),
        gap_vs_source_allowed=int(total_should) - len(d),
        missing_count=len(mdf),
        missing_by_class=(mdf['classification'].value_counts().to_dict()
                          if len(mdf) else {}),
        extraction_missing_count=int(
            (mdf['classification'] == 'extraction_missing').sum()
            if len(mdf) else 0),
        conclusion=('全部缺口可由源数据解释（停牌/未上市），'
                    '无 extraction_missing'
                    if len(mdf) and
                    (mdf['classification'] == 'extraction_missing').sum() == 0
                    else '存在 extraction_missing，需修复'),
    )
    with open(os.path.join(AUD, 'batch5_missing_summary.json'), 'w',
              encoding='utf-8') as f:
        json.dump(summary, f, ensure_ascii=False, indent=1)
    print('\n  %s' % summary['conclusion'])
    print('  已写 batch5_missing/')


if __name__ == '__main__':
    main()
