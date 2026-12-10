# -*- coding: utf-8 -*-
"""四套数据与日线对账：确定哪套是准的

方法：同一股票同一天，比较各套的"当日总成交量/总成交额"是否等于日线
"""
import os
import io
import sys
import zipfile
import tempfile

sys.path.insert(0, r'C:/Users/<USER>\.pylibs')
sys.path.insert(0, r'D:\DeepseekHarness\股票分析投资\.pylibs')
import pandas as pd

BASE = (r'D:\BaiduNetdiskDownload\【8】A股分钟+日频量价数据历史数据2000-26.4月'
        r'【日更至今的店铺内也有】')
Z_ANNUAL = os.path.join(BASE, 'A股_分时数据_沪深', '1分钟_按年汇总')
Z_QFA = os.path.join(BASE, 'A股_分时数据_沪深', '1分钟_前复权_按年汇总')
Z_MONTH = os.path.join(BASE, 'A股_分时数据_沪深', '1分钟_按月归档')
Z_PQ = os.path.join(BASE, 'A股分钟数据', '1m_price_zip')


def read_annual(zpath, entry, day_tag):
    out = []
    with zipfile.ZipFile(zpath) as z:
        with z.open(entry) as f:
            txt = io.TextIOWrapper(f, encoding='utf-8-sig', errors='ignore')
            for i, line in enumerate(txt):
                if i == 0:
                    continue
                p = line.rstrip('\n').split(',')
                if len(p) < 9:
                    continue
                norm = p[0].replace('/', '').replace('-', '').replace(':', '').replace(' ', '')
                if norm.startswith(day_tag):
                    out.append(p)
    return out


def read_parquet_day(path, day):
    with zipfile.ZipFile(path) as z:
        names = [i.filename for i in z.infolist() if i.filename.startswith(day)]
        if not names:
            return None
        data = z.read(names[0])
    tmp = os.path.join(tempfile.gettempdir(), 'x_%s.parquet' % day)
    open(tmp, 'wb').write(data)
    try:
        return pd.read_parquet(tmp)
    finally:
        os.remove(tmp)


print('=' * 90)
print('对账：分钟汇总 vs 日线')
print('=' * 90)

daily = pd.read_parquet(r'D:\A股历史日线\2025.parquet')
for day, tag, code_daily in [('2025-01-02', '20250102', 'sz000001'),
                             ('2023-06-15', '20230615', 'sz000001')]:
    print('\n' + '-' * 90)
    print('日期 %s  股票 sz000001' % day)
    print('-' * 90)
    year = day[:4]
    month = day[:7]

    # 日线基准
    drow = daily[(daily['date'] == day) & (daily['code'] == code_daily)]
    if len(drow):
        d = drow.iloc[0]
        print('日线基准: vol=%d 股  amount=%d 元  day_h=%.2f day_l=%.2f day_c=%.2f'
              % (d['vol'], d['amount'], d['day_h'], d['day_l'], d['day_c']))
    else:
        print('日线无该股票该日数据')
        d = None

    # A 按年汇总
    A = read_annual(os.path.join(Z_ANNUAL, '%s_1min.zip' % year),
                    'sz000001_%s.csv' % year, tag)
    if A:
        av = sum(float(r[7]) for r in A)      # 手
        aa = sum(float(r[8]) for r in A)
        print('A 按年汇总: %3d 行  vol=%.0f 手(=%.0f 股)  amount=%.0f'
              % (len(A), av, av * 100, aa))
        if d is not None:
            print('   vol 与日线比: %.4f    amount 与日线比: %.4f'
                  % (av * 100 / d['vol'], aa / d['amount']))
        hi = max(float(r[4]) for r in A)
        lo = min(float(r[5]) for r in A)
        print('   day_high=%.2f day_low=%.2f' % (hi, lo))

    # B 按月归档
    bz = os.path.join(Z_MONTH, month, '%s_1min.zip' % tag)
    if os.path.exists(bz):
        B = read_annual(bz, 'sz000001.csv', tag)
        if B:
            bv = sum(float(r[7]) for r in B)
            ba = sum(float(r[8]) for r in B)
            print('B 按月归档: %3d 行  vol=%.0f 手(=%.0f 股)  amount=%.0f'
                  % (len(B), bv, bv * 100, ba))
            print('   与A对比: vol差=%d 行 amount差=%d 行'
                  % (sum(1 for a, b in zip(A, B) if a[7] != b[7]),
                     sum(1 for a, b in zip(A, B) if a[8] != b[8])))

    # C 前复权
    C = read_annual(os.path.join(Z_QFA, '%s_1min.zip' % year),
                    'sz000001_%s.csv' % year, tag)
    if C:
        cv = sum(float(r[7]) for r in C)
        ca = sum(float(r[8]) for r in C)
        print('C 前复权  : %3d 行  vol=%.0f 手  amount=%.0f' % (len(C), cv, ca))

    # D parquet
    D = read_parquet_day(os.path.join(Z_PQ, '%s.zip' % year), tag)
    if D is not None:
        sub = D[D['code'] == '000001.SZ']
        if len(sub):
            dv = sub['vol'].sum()
            da = sub['amount'].sum()
            print('D parquet : %3d 行  vol=%.0f 股  amount=%.0f' % (len(sub), dv, da))
            if d is not None:
                print('   vol 与日线比: %.4f    amount 与日线比: %.4f'
                      % (dv / d['vol'], da / d['amount']))
            print('   day_high=%.2f day_low=%.2f' % (sub['high'].max(), sub['low'].min()))
        else:
            print('D parquet : 无 000001.SZ（code 样例 %s）' % D['code'].unique()[:3])
