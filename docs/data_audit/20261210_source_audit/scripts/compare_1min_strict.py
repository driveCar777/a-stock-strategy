# -*- coding: utf-8 -*-
"""四套 1 分钟数据严格逐条对比（流式读 zip，不落盘）

对比项：时间戳、OHLC、成交量（单位）、成交额、复权口径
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

# CSV 列：时间,代码,名称,开盘价,收盘价,最高价,最低价,成交量,成交额,涨幅,振幅
C_TIME, C_CODE, C_NAME, C_OPEN, C_CLOSE, C_HIGH, C_LOW, C_VOL, C_AMT = range(9)


def read_annual(year_zip, stock_entry, day_tag):
    """从按年汇总/前复权读某日数据。CSV 是整年一个股票文件，需逐行过滤。"""
    p = os.path.join(year_zip, year_zip.split(os.sep)[-1] if False else os.path.basename(year_zip))
    if not os.path.exists(p):
        p = year_zip
    out = []
    with zipfile.ZipFile(p) as z:
        try:
            with z.open(stock_entry) as f:
                txt = io.TextIOWrapper(f, encoding='utf-8-sig', errors='ignore')
                for line in txt:
                    parts = line.rstrip('\n').split(',')
                    if len(parts) < 9:
                        continue
                    t = parts[C_TIME]
                    norm = t.replace('/', '').replace('-', '').replace(':', '').replace(' ', '')
                    if norm.startswith(day_tag):
                        out.append(dict(
                            time=t, code=parts[C_CODE], open=float(parts[C_OPEN]),
                            close=float(parts[C_CLOSE]), high=float(parts[C_HIGH]),
                            low=float(parts[C_LOW]), vol=float(parts[C_VOL]),
                            amount=float(parts[C_AMT])))
        except KeyError:
            return None
    return out


def read_monthly(month_dir, day_zip_name, stock_entry):
    p = os.path.join(month_dir, day_zip_name)
    if not os.path.exists(p):
        return None
    with zipfile.ZipFile(p) as z:
        with z.open(stock_entry) as f:
            txt = io.TextIOWrapper(f, encoding='utf-8-sig', errors='ignore')
            out = []
            for i, line in enumerate(txt):
                if i == 0:
                    continue          # 跳过表头
                parts = line.rstrip('\n').split(',')
                if len(parts) < 9:
                    continue
                out.append(dict(
                    time=parts[C_TIME], code=parts[C_CODE], open=float(parts[C_OPEN]),
                    close=float(parts[C_CLOSE]), high=float(parts[C_HIGH]),
                    low=float(parts[C_LOW]), vol=float(parts[C_VOL]),
                    amount=float(parts[C_AMT])))
            return out


def read_parquet_day(year_zip_path, day):
    with zipfile.ZipFile(year_zip_path) as z:
        names = [i.filename for i in z.infolist() if i.filename.startswith(day)]
        if not names:
            return None
        data = z.read(names[0])
    tmp = os.path.join(tempfile.gettempdir(), 'cmp_%s.parquet' % day)
    open(tmp, 'wb').write(data)
    try:
        df = pd.read_parquet(tmp)
    finally:
        os.remove(tmp)
    return df


def norm_code(c):
    c = str(c).lower().replace('.', '')
    if c.startswith(('sh', 'sz', 'bj')):
        return c
    if len(c) == 6:
        return ('sh' if c[0] == '6' else 'sz') + c
    return c


def compare_day(day, day_tag):
    print('\n' + '=' * 92)
    print('对比日期 %s' % day)
    print('=' * 92)
    year = day[:4]
    month = day[:7] if '-' in day else '%s-%s' % (day[:4], day[4:6])
    day_tag = day.replace('-', '')

    # 目标股票：选一个确定的
    code_csv = 'sz000001'
    entry_annual = 'sz000001_%s.csv' % year
    entry_month = 'sz000001.csv'

    A = read_annual(os.path.join(Z_ANNUAL, '%s_1min.zip' % year), entry_annual, day_tag)
    C = read_annual(os.path.join(Z_QFA, '%s_1min.zip' % year), entry_annual, day_tag)
    B = read_monthly(os.path.join(Z_MONTH, month), '%s_1min.zip' % day_tag, entry_month)
    Ddf = read_parquet_day(os.path.join(Z_PQ, '%s.zip' % year), day_tag)

    print('\n各套读取结果:')
    print('  A 按年汇总  : %s' % ('%d 行' % len(A) if A is not None else '无'))
    print('  B 按月归档  : %s' % ('%d 行' % len(B) if B is not None else '无'))
    print('  C 前复权    : %s' % ('%d 行' % len(C) if C is not None else '无'))
    if Ddf is not None:
        dsub = Ddf[Ddf['code'].astype(str).map(norm_code) == code_csv]
        print('  D Parquet   : %d 行（全市场 %d 行）' % (len(dsub), len(Ddf)))
    else:
        dsub = None
        print('  D Parquet   : 无')

    # 单位核实
    def unit_check(rows, label):
        if not rows:
            return
        r = rows[0]
        implied = r['amount'] / r['vol'] if r['vol'] else 0
        print('    %-10s 首行 vol=%.0f amount=%.0f  amount/vol=%.4f  (价=%.2f)  推断单位=%s'
              % (label, r['vol'], r['amount'], implied, r['open'],
                 '手' if abs(implied / r['open'] - 100) < 10 else ('股' if abs(implied / r['open'] - 1) < 0.1 else '?')))

    print('\n单位核实:')
    unit_check(A, 'A')
    unit_check(B, 'B')
    unit_check(C, 'C')
    if dsub is not None and len(dsub):
        r = dsub.iloc[0]
        implied = r['amount'] / r['vol'] if r['vol'] else 0
        print('    %-10s 首行 vol=%.0f amount=%.0f  amount/vol=%.4f  (价=%.2f)  推断单位=%s'
              % ('D', r['vol'], r['amount'], implied, r['open'],
                 '手' if abs(implied / r['open'] - 100) < 10 else ('股' if abs(implied / r['open'] - 1) < 0.1 else '?')))

    # OHLC 逐条对比（A vs B vs D）
    print('\n逐条对比（前 5 行 OHLC）:')
    print('  %-18s %-30s %-30s' % ('时间', 'A 按年汇总(O/H/L/C)', 'D Parquet(O/H/L/C)'))
    n = 0
    for i in range(min(len(A or []), len(dsub) if dsub is not None else 0)):
        ra = A[i]
        rd = dsub.iloc[i]
        print('  %-18s %-30s %-30s' % (
            ra['time'],
            '%.2f/%.2f/%.2f/%.2f' % (ra['open'], ra['high'], ra['low'], ra['close']),
            '%.2f/%.2f/%.2f/%.2f' % (rd['open'], rd['high'], rd['low'], rd['close'])))
        n += 1
        if n >= 5:
            break

    # 数值统计对比
    print('\n数值一致性统计:')
    for label, other in [('B vs A', B), ('C vs A', C)]:
        if not A or not other:
            print('  %-10s 缺数据' % label)
            continue
        m = min(len(A), len(other))
        diffs_ohlc = 0
        diffs_vol = 0
        for i in range(m):
            a, o = A[i], other[i]
            if any(abs(a[k] - o[k]) > 1e-6 for k in ('open', 'high', 'low', 'close')):
                diffs_ohlc += 1
            if abs(a['vol'] - o['vol']) > 1e-6:
                diffs_vol += 1
        print('  %-10s 对齐 %d 行，OHLC 差异 %d，成交量差异 %d' % (label, m, diffs_ohlc, diffs_vol))
        if diffs_ohlc:
            for i in range(m):
                a, o = A[i], other[i]
                if any(abs(a[k] - o[k]) > 1e-6 for k in ('open', 'high', 'low', 'close')):
                    print('     首个 OHLC 差异 %s: A=%s C=%s'
                          % (a['time'], [a[k] for k in ('open','high','low','close')],
                             [o[k] for k in ('open','high','low','close')]))
                    break

    if A and dsub is not None and len(dsub):
        m = min(len(A), len(dsub))
        diffs = 0
        for i in range(m):
            ra = A[i]
            rd = dsub.iloc[i]
            if any(abs(ra[k] - rd[k]) > 1e-6 for k in ('open', 'high', 'low', 'close')):
                diffs += 1
        print('  %-10s 对齐 %d 行，OHLC 差异 %d' % ('D vs A', m, diffs))


for day, tag in [('2025-01-02', '20250102'), ('2023-06-15', '20230615'), ('2018-03-05', '20180305')]:
    try:
        compare_day(day, tag)
    except Exception as e:
        print('\n%s 对比失败: %s' % (day, str(e)[:120]))
