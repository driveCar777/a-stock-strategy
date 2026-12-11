# -*- coding: utf-8 -*-
r"""BDP_Daily_All 复权口径专项验证（只读）

方法：
  1. 与 BDP_Daily_None 比较重叠日期（多年份）
  2. 选发生过除权除息的股票，检查除权日前后价格
  3. 比较 OHLC / volume / amount

未充分证据前保持 unknown。
"""
import os
import sys
import io
import zipfile
import json

BASE = r'E:\A股量化数据仓库\01_原始数据\百度网盘_2000-26.4'
OUT = r'E:\A股量化数据仓库\06_备份与校验\stage_c\c3_batch4_adjcheck'
os.makedirs(OUT, exist_ok=True)
sys.path.insert(0, r'D:\DeepseekHarness\股票分析投资')
sys.path.insert(0, r'D:\DeepseekHarness\股票分析投资\.pylibs')
sys.path.insert(0, r'C:\Users\Phoenix\.pylibs')
import pandas as pd
import numpy as np

Z_ALL = os.path.join(BASE, r'股票日线\股票全量数据.zip')
Z_NONE = os.path.join(BASE, r'股票更新至4.30\每只股票一个文件\不复权.zip')
Z_FWD = os.path.join(BASE, r'股票更新至4.30\每只股票一个文件\前复权.zip')

# 选取历史上多次除权的股票 + 不同行业
STOCKS = ['000001', '600000', '000002', '600519', '002594', '300750']
YEARS = [2005, 2010, 2015, 2020, 2025]


def rd(zp, member):
    with zipfile.ZipFile(zp) as z:
        raw = z.read(member)
    for enc in ('utf-8-sig', 'gbk'):
        try:
            return pd.read_csv(io.BytesIO(raw), encoding=enc)
        except Exception:
            continue
    raise RuntimeError('decode')


def find(zp, code6):
    with zipfile.ZipFile(zp) as z:
        for n in z.namelist():
            if not n.endswith('/') and code6 in n and n.endswith('.csv'):
                return n
    return None


def main():
    print('=' * 80)
    print('BDP_Daily_All 复权口径专项验证（只读）')
    print('=' * 80)

    results = []
    detail = []

    for code in STOCKS:
        m_all = find(Z_ALL, code)
        m_none = find(Z_NONE, code)
        if m_all is None or m_none is None:
            print('  %s: 成员缺失 (all=%s none=%s)'
                  % (code, bool(m_all), bool(m_none)))
            continue
        a = rd(Z_ALL, m_all)
        n = rd(Z_NONE, m_none)
        a['dt'] = pd.to_datetime(a['交易日'].astype(str), format='%Y%m%d',
                                 errors='coerce')
        n['dt'] = pd.to_datetime(n['日期'].astype(str), errors='coerce')
        a = a.dropna(subset=['dt']).set_index('dt')
        n = n.dropna(subset=['dt']).set_index('dt')

        for yr in YEARS:
            sa = a[a.index.year == yr]
            sn = n[n.index.year == yr]
            common = sa.index.intersection(sn.index)
            if not len(common):
                continue
            ca = pd.to_numeric(sa.loc[common, '收盘价'], errors='coerce')
            cn = pd.to_numeric(sn.loc[common, '收盘价'], errors='coerce')
            ok = ca.notna() & cn.notna() & (cn != 0)
            if not ok.any():
                continue
            ratio = (ca[ok] / cn[ok])
            med = float(ratio.median())
            # 成交量（折股后）与成交额比较
            va = pd.to_numeric(sa.loc[common, '成交量（手）'], errors='coerce') * 100
            vn = pd.to_numeric(sn.loc[common, '成交量（股）'], errors='coerce')
            aa = pd.to_numeric(sa.loc[common, '成交额（千元）'], errors='coerce') * 1000
            an = pd.to_numeric(sn.loc[common, '成交额（元）'], errors='coerce')
            vok = va.notna() & vn.notna() & (vn != 0)
            aok = aa.notna() & an.notna() & (an != 0)
            vratio = float((va[vok] / vn[vok]).median()) if vok.any() else None
            aratio = float((aa[aok] / an[aok]).median()) if aok.any() else None
            results.append(dict(
                code=code, year=yr, n_common=len(common),
                close_ratio_median=round(med, 6),
                vol_ratio_median=round(vratio, 6) if vratio else None,
                amt_ratio_median=round(aratio, 8) if aratio else None,
                close_identical=bool(abs(med - 1) < 1e-4),
            ))

    rdf = pd.DataFrame(results)
    print('\n  [1] 与 BDP_Daily_None 重叠日期比较（收盘价比值）')
    print(rdf.to_string(index=False))

    print('\n  [2] 汇总判定')
    if len(rdf):
        n_id = int(rdf['close_identical'].sum())
        print('    可比组数: %d' % len(rdf))
        print('    收盘价完全一致(比值=1): %d 组' % n_id)
        print('    收盘价不一致: %d 组' % (len(rdf) - n_id))
        vr = rdf['vol_ratio_median'].dropna()
        if len(vr):
            print('    成交量比值(折股后) 中位: %.6f  (≈1 说明成交量未复权)'
                  % float(vr.median()))
        if n_id < len(rdf):
            print('    ⚠️ 存在不一致 -> BDP_Daily_All 价格可能被复权')
        else:
            print('    -> 所有可比年份收盘价一致，但不足以直接认定 none')

    # [3] 选除权股票检查除权日前后
    print('\n  [3] 除权日前后价格检查（000001 平安银行 历史除权）')
    a = rd(Z_ALL, find(Z_ALL, '000001'))
    n = rd(Z_NONE, find(Z_NONE, '000001'))
    a['dt'] = pd.to_datetime(a['交易日'].astype(str), format='%Y%m%d',
                             errors='coerce')
    n['dt'] = pd.to_datetime(n['日期'].astype(str), errors='coerce')
    # 找 不复权数据中 前收 != 昨收 的除权日
    n2 = n.dropna(subset=['dt']).sort_values('dt').reset_index(drop=True)
    n2['pc'] = pd.to_numeric(n2['前收盘价'], errors='coerce')
    n2['c_prev'] = pd.to_numeric(n2['收盘价'], errors='coerce').shift(1)
    ex = n2[(n2['pc'].notna()) & (n2['c_prev'].notna()) &
            ((n2['pc'] - n2['c_prev']).abs() > 0.01)]
    ex = ex[ex['dt'].dt.year.isin([2015, 2020, 2024, 2025])]
    print('    不复权数据中检测到 %d 个除权/跳空日（近10年）' % len(ex))
    for _, r in ex.head(6).iterrows():
        d0 = r['dt']
        # 在同日 BDP_All 中查
        row_a = a[a['dt'] == d0]
        if not len(row_a):
            continue
        ca = float(pd.to_numeric(row_a['收盘价'], errors='coerce').iloc[0])
        cn = float(r['收盘价'])
        # 前一日
        prev = n2[n2['dt'] < d0].tail(1)
        pa = a[a['dt'] == prev['dt'].iloc[0]] if len(prev) else pd.DataFrame()
        if not len(pa):
            continue
        ca_prev = float(pd.to_numeric(pa['收盘价'], errors='coerce').iloc[0])
        cn_prev = float(prev['收盘价'].iloc[0])
        detail.append(dict(
            date=str(d0)[:10],
            all_prev=ca_prev, all_curr=ca,
            none_prev=cn_prev, none_curr=cn,
            all_jump=round(ca / ca_prev - 1, 6),
            none_jump=round(cn / cn_prev - 1, 6),
            identical=bool(abs(ca - cn) < 1e-6),
        ))
    if detail:
        ddf = pd.DataFrame(detail)
        print(ddf.to_string(index=False))
        ddf.to_csv(os.path.join(OUT, 'exdiv_detail.csv'),
                   index=False, encoding='utf-8-sig')

    rdf.to_csv(os.path.join(OUT, 'bdp_daily_all_adjcheck.csv'),
               index=False, encoding='utf-8-sig')

    # 结论
    print('\n' + '=' * 80)
    print('结论')
    print('=' * 80)
    all_identical = bool(len(rdf) and rdf['close_identical'].all()) if len(rdf) else False
    if all_identical and detail and all(d['identical'] for d in detail):
        concl = ('所有可比年份及除权日前后价格均与不复权一致 -> '
                 '倾向 none，但仍需更多股票样本，暂保持 unknown')
    elif not all_identical:
        concl = '存在价格差异 -> BDP_Daily_All 价格被复权，adjustment_type 不可为 none'
    else:
        concl = '证据不足 -> 保持 unknown'
    print('  %s' % concl)
    with open(os.path.join(OUT, 'conclusion.json'), 'w',
              encoding='utf-8') as f:
        json.dump(dict(
            adjustment_type='unknown',
            evidence_rows=len(rdf),
            all_close_identical=all_identical,
            exdiv_checked=len(detail),
            conclusion=concl,
            note='未获充分证据前保持 unknown（用户要求4）'),
            f, ensure_ascii=False, indent=1)
    print('\n  已写 c3_batch4_adjcheck/ 交付物')


if __name__ == '__main__':
    main()
