# -*- coding: utf-8 -*-
"""A/D 时间戳对齐审计（取代 verify_offset.py 的相邻价格法）

方法：
  1. 读取 A、D 全部 241 根，保留原始时间戳
  2. 检查时间戳集合、顺序、重复、缺失
  3. 按时间戳匹配，比较 OHLC / 成交量 / 成交额
  4. 独立验证时间偏移：测试 shift = -3..+3 根，看累计量额与窗口聚合是否改善
  5. 区分：价格差异 / 时间标签差异 / 成交区间差异

输出：
  A_vs_D_timestamp_audit.csv
  A_vs_D_bar_detail.csv（每日期完整 241 行）
  A_vs_D_timestamp_summary.csv
  D_offset_validation.csv
"""
import os
import io
import sys
import csv
import zipfile
import tempfile
from collections import Counter

sys.path.insert(0, r'C:/Users/<USER>\.pylibs')
sys.path.insert(0, r'D:\DeepseekHarness\股票分析投资\.pylibs')
import pandas as pd

BASE = (r'D:\BaiduNetdiskDownload\【8】A股分钟+日频量价数据历史数据2000-26.4月'
        r'【日更至今的店铺内也有】')
Z_A = os.path.join(BASE, 'A股_分时数据_沪深', '1分钟_按年汇总')
Z_D = os.path.join(BASE, 'A股分钟数据', '1m_price_zip')
OUT_DIR = r'D:\DeepseekHarness\股票分析投资\docs\data_audit\20261210_source_audit\reports'

SAMPLES = [('2025', '2025-01-02'), ('2023', '2023-06-15')]
STOCK_CSV = 'sz000001'
STOCK_D = '000001.SZ'


def read_A(year, day_tag):
    out = []
    zp = os.path.join(Z_A, '%s_1min.zip' % year)
    with zipfile.ZipFile(zp) as z:
        with z.open('%s_%s.csv' % (STOCK_CSV, year)) as f:
            txt = io.TextIOWrapper(f, encoding='utf-8-sig', errors='ignore')
            for i, line in enumerate(txt):
                if i == 0:
                    continue
                p = line.rstrip('\n').split(',')
                if len(p) < 9:
                    continue
                n = p[0].replace('/', '').replace('-', '').replace(':', '').replace(' ', '')
                if n.startswith(day_tag):
                    out.append(dict(ts=n[8:12], o=float(p[3]), h=float(p[5]),
                                    l=float(p[6]), c=float(p[4]),
                                    vol=float(p[7]) * 100, amt=float(p[8])))  # 手->股
    return out


def read_D(year, day_tag):
    zp = os.path.join(Z_D, '%s.zip' % year)
    with zipfile.ZipFile(zp) as z:
        names = [n for n in z.namelist() if n.startswith(day_tag)]
        data = z.read(names[0])
    tf = os.path.join(tempfile.gettempdir(), 'ad.parquet')
    open(tf, 'wb').write(data)
    df = pd.read_parquet(tf)
    os.remove(tf)
    sub = df[df['code'] == STOCK_D].reset_index(drop=True)
    out = []
    for _, r in sub.iterrows():
        t = str(r['trade_time'])
        out.append(dict(ts=t[11:13] + t[14:16], o=r['open'], h=r['high'],
                        l=r['low'], c=r['close'], vol=r['vol'], amt=r['amount']))
    return out


rows_audit, rows_detail, rows_summary, rows_offset = [], [], [], []

for year, day in SAMPLES:
    tag = day.replace('-', '')
    A = read_A(year, tag)
    D = read_D(year, tag)

    ca = Counter(x['ts'] for x in A)
    cd = Counter(x['ts'] for x in D)
    sa, sd = set(ca), set(cd)
    only_a = sorted(sa - sd)
    only_d = sorted(sd - sa)
    common = sorted(sa & sd)

    order_a = [x['ts'] for x in A] == sorted(x['ts'] for x in A)
    order_d = [x['ts'] for x in D] == sorted(x['ts'] for x in D)

    ma = {x['ts']: x for x in A}
    md = {x['ts']: x for x in D}

    # 价格 vs 时间标签 vs 成交区间
    d_price_o = d_price_c = d_vol = d_amt = 0
    for ts in common:
        a, d = ma[ts], md[ts]
        if a['o'] != d['o']:
            d_price_o += 1
        if a['c'] != d['c']:
            d_price_c += 1
        if a['vol'] != d['vol']:
            d_vol += 1
        if a['amt'] != d['amt']:
            d_amt += 1
        rows_detail.append(dict(
            date=day, ts=ts,
            A_o=a['o'], A_h=a['h'], A_l=a['l'], A_c=a['c'], A_vol=a['vol'], A_amt=a['amt'],
            D_o=d['o'], D_h=d['h'], D_l=d['l'], D_c=d['c'], D_vol=d['vol'], D_amt=d['amt'],
            o_same=(a['o'] == d['o']), c_same=(a['c'] == d['c']),
            ohlc_same=(a['o'] == d['o'] and a['h'] == d['h'] and a['l'] == d['l'] and a['c'] == d['c']),
            vol_diff=d['vol'] - a['vol'], amt_diff=d['amt'] - a['amt']))

    for ts in only_a:
        rows_summary.append(dict(date=day, ts=ts, side='only_A'))
    for ts in only_d:
        rows_summary.append(dict(date=day, ts=ts, side='only_D'))
    for ts in common:
        rows_summary.append(dict(date=day, ts=ts, side='common'))

    # 偏移独立验证：shift -3..+3
    best = None
    for shift in range(-3, 4):
        pairs = []
        for i in range(len(A)):
            j = i + shift
            if 0 <= j < len(D):
                pairs.append((A[i]['vol'], D[j]['vol'], A[i]['amt'], D[j]['amt']))
        if not pairs:
            continue
        vol_err = sum(abs(x[0] - x[1]) for x in pairs) / len(pairs)
        amt_err = sum(abs(x[2] - x[3]) for x in pairs) / len(pairs)
        exact_vol = sum(1 for x in pairs if x[0] == x[1]) / len(pairs)
        rows_offset.append(dict(date=day, shift=shift, pairs=len(pairs),
                                mean_vol_abserr=round(vol_err, 1),
                                mean_amt_abserr=round(amt_err, 1),
                                vol_exact_ratio=round(exact_vol, 4)))
        if best is None or vol_err < best[1]:
            best = (shift, vol_err)

    # 累计量额（shift=0，时间戳匹配）
    cum_a_vol = sum(ma[t]['vol'] for t in common)
    cum_d_vol = sum(md[t]['vol'] for t in common)
    cum_a_amt = sum(ma[t]['amt'] for t in common)
    cum_d_amt = sum(md[t]['amt'] for t in common)

    rows_audit.append(dict(
        date=day, stock=STOCK_D,
        A_rows=len(A), D_rows=len(D),
        A_unique=len(sa), D_unique=len(sd),
        A_dup=sum(1 for v in ca.values() if v > 1),
        D_dup=sum(1 for v in cd.values() if v > 1),
        A_sorted=order_a, D_sorted=order_d,
        only_A=len(only_a), only_D=len(only_d), common=len(common),
        price_open_diff=d_price_o, price_close_diff=d_price_c,
        vol_diff_bars=d_vol, amt_diff_bars=d_amt,
        ohlc_all_same=int(d_price_o == 0 and d_price_c == 0),
        cum_vol_A=cum_a_vol, cum_vol_D=cum_d_vol,
        cum_vol_ratio=round(cum_d_vol / cum_a_vol, 8) if cum_a_vol else None,
        cum_amt_A=cum_a_amt, cum_amt_D=cum_d_amt,
        cum_amt_abserr=cum_d_amt - cum_a_amt,
        best_shift=best[0] if best else None,
    ))

    print('%s A=%d D=%d | 独有A%d 独有D%d 共同%d | 重复A%d/D%d | 价格差O:%d C:%d | 量差%d 额差%d | 最佳偏移=%s'
          % (day, len(A), len(D), len(only_a), len(only_d), len(common),
             rows_audit[-1]['A_dup'], rows_audit[-1]['D_dup'],
             d_price_o, d_price_c, d_vol, d_amt, best[0] if best else '?'))

for p, data in [('A_vs_D_timestamp_audit.csv', rows_audit),
                ('A_vs_D_bar_detail.csv', rows_detail),
                ('A_vs_D_timestamp_summary.csv', rows_summary),
                ('D_offset_validation.csv', rows_offset)]:
    fp = os.path.join(OUT_DIR, p)
    with open(fp, 'w', newline='', encoding='utf-8-sig') as f:
        w = csv.DictWriter(f, fieldnames=list(data[0].keys()))
        w.writeheader()
        w.writerows(data)
    print('已生成 %s（%d 行）' % (p, len(data)))

print('\n偏移验证明细：')
for r in rows_offset:
    print('  %s shift=%+d 配对%3d 平均量差%10.1f 平均额差%10.1f 量完全相等比例%6.2f%%'
          % (r['date'], r['shift'], r['pairs'], r['mean_vol_abserr'],
             r['mean_amt_abserr'], 100 * r['vol_exact_ratio']))
