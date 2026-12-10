# -*- coding: utf-8 -*-
"""核实 5：A 与 D 在 09:30-09:35 逐根对齐

输出 A_vs_D_bar_alignment.csv
"""
import os
import io
import sys
import csv
import zipfile
import tempfile

sys.path.insert(0, r'C:/Users/<USER>\.pylibs')
sys.path.insert(0, r'D:\DeepseekHarness\股票分析投资\.pylibs')
import pandas as pd

BASE = (r'D:\BaiduNetdiskDownload\【8】A股分钟+日频量价数据历史数据2000-26.4月'
        r'【日更至今的店铺内也有】')
Z_A = os.path.join(BASE, 'A股_分时数据_沪深', '1分钟_按年汇总')
Z_D = os.path.join(BASE, 'A股分钟数据', '1m_price_zip')
OUT = r'D:\DeepseekHarness\股票分析投资\reports\audit\A_vs_D_bar_alignment.csv'


def read_A(year, code_entry, day_tag):
    out = []
    with zipfile.ZipFile(os.path.join(Z_A, '%s_1min.zip' % year)) as z:
        with z.open(code_entry) as f:
            txt = io.TextIOWrapper(f, encoding='utf-8-sig', errors='ignore')
            for i, line in enumerate(txt):
                if i == 0:
                    continue
                p = line.rstrip('\n').split(',')
                if len(p) < 9:
                    continue
                n = p[0].replace('/', '').replace('-', '').replace(':', '').replace(' ', '')
                if n.startswith(day_tag):
                    out.append(dict(time=p[0][11:16], open=float(p[3]), close=float(p[4]),
                                    high=float(p[5]), low=float(p[6]),
                                    vol_hand=float(p[7]), amount=float(p[8])))
    return out


def read_D(year, day_tag, code_full):
    with zipfile.ZipFile(os.path.join(Z_D, '%s.zip' % year)) as z:
        names = [n for n in z.namelist() if n.startswith(day_tag)]
        data = z.read(names[0])
    tf = os.path.join(tempfile.gettempdir(), 'align.parquet')
    open(tf, 'wb').write(data)
    df = pd.read_parquet(tf)
    os.remove(tf)
    sub = df[df['code'] == code_full].reset_index(drop=True)
    return [dict(time=str(r['trade_time'])[11:16], open=r['open'], close=r['close'],
                 high=r['high'], low=r['low'], vol_share=r['vol'], amount=r['amount'])
            for _, r in sub.iterrows()]


rows = []
for day, year, code_csv, code_full in [
    ('2025-01-02', '2025', 'sz000001', '000001.SZ'),
    ('2023-06-15', '2023', 'sz000001', '000001.SZ'),
]:
    tag = day.replace('-', '')
    A = read_A(year, '%s_%s.csv' % (code_csv, year), tag)
    D = read_D(year, tag, code_full)
    print('=' * 92)
    print('%s %s  A=%d根  D=%d根' % (day, code_full, len(A), len(D)))
    print('=' * 92)
    print('%-6s | %-38s | %-40s' % ('时间', 'A  O/H/L/C  vol手  amount', 'D  O/H/L/C  vol股  amount'))
    for i in range(min(8, len(A), len(D))):
        a, d = A[i], D[i]
        print('%-6s | %.2f/%.2f/%.2f/%.2f %7.0f %12.0f | %.2f/%.2f/%.2f/%.2f %9.0f %12.0f'
              % (a['time'], a['open'], a['high'], a['low'], a['close'], a['vol_hand'], a['amount'],
                 d['open'], d['high'], d['low'], d['close'], d['vol_share'], d['amount']))
        rows.append(dict(
            date=day, code=code_full, time=a['time'],
            A_open=a['open'], A_high=a['high'], A_low=a['low'], A_close=a['close'],
            A_vol_hand=a['vol_hand'], A_amount=a['amount'],
            D_open=d['open'], D_high=d['high'], D_low=d['low'], D_close=d['close'],
            D_vol_share=d['vol_share'], D_amount=d['amount'],
            vol_ratio=(d['vol_share'] / (a['vol_hand'] * 100)) if a['vol_hand'] else None,
            amount_diff=d['amount'] - a['amount'],
            ohlc_same=(abs(a['open'] - d['open']) < 1e-9 and abs(a['high'] - d['high']) < 1e-9
                       and abs(a['low'] - d['low']) < 1e-9 and abs(a['close'] - d['close']) < 1e-9),
        ))

    # 找第一根 OHLC 完全一致的 bar
    print('\n逐根 OHLC 是否一致:')
    same = [i for i in range(min(len(A), len(D)))
            if abs(A[i]['open'] - D[i]['open']) < 1e-9 and abs(A[i]['high'] - D[i]['high']) < 1e-9
            and abs(A[i]['low'] - D[i]['low']) < 1e-9 and abs(A[i]['close'] - D[i]['close']) < 1e-9]
    print('  OHLC 完全一致的位置: 前10个 = %s' % same[:10])
    print('  一致根数 %d / %d' % (len(same), min(len(A), len(D))))

    # 累计量额对齐
    cumA = sum(x['vol_hand'] for x in A) * 100
    cumD = sum(x['vol_share'] for x in D)
    print('\n  全天累计量: A=%.0f 股  D=%.0f 股  比值=%.6f' % (cumA, cumD, cumD / cumA if cumA else 0))
    print('  全天累计额: A=%.0f  D=%.0f  差=%.0f' % (sum(x['amount'] for x in A),
                                                   sum(x['amount'] for x in D),
                                                   sum(x['amount'] for x in D) - sum(x['amount'] for x in A)))
    print()

os.makedirs(os.path.dirname(OUT), exist_ok=True)
with open(OUT, 'w', newline='', encoding='utf-8-sig') as f:
    w = csv.DictWriter(f, fieldnames=list(rows[0].keys()))
    w.writeheader()
    w.writerows(rows)
print('已生成 %s（%d 行）' % (OUT, len(rows)))
