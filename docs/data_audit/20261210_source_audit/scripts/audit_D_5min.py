# -*- coding: utf-8 -*-
"""D 的 5min 时间语义核验

方法：
  1. 读 D 的 1min 与 5min 同日同股票
  2. 用 1min 按两种候选规则聚合成 5min
     规则A: 09:30 独立 + 09:31-09:35 -> 09:35
     规则B: 09:30-09:34 -> 09:35（无独立竞价根）
  3. 对比哪种与 D 实际 5min 完全吻合
  4. 全天量额与日线对账

输出：D_5min_semantics.csv + D_5min_vs_1min_detail.csv
"""
import os
import sys
import csv
import zipfile
import tempfile

sys.path.insert(0, r'C:/Users/<USER>\.pylibs')
sys.path.insert(0, r'D:\DeepseekHarness\股票分析投资\.pylibs')
import pandas as pd

BASE = (r'D:\BaiduNetdiskDownload\【8】A股分钟+日频量价数据历史数据2000-26.4月'
        r'【日更至今的店铺内也有】')
Z_D1 = os.path.join(BASE, 'A股分钟数据', '1m_price_zip')
Z_D5 = os.path.join(BASE, 'A股分钟数据', '5m_price_zip')
OUT_DIR = r'D:\DeepseekHarness\股票分析投资\docs\data_audit\20261210_source_audit\reports'
STOCK = '000001.SZ'


def load_day(zp_root, year, day_tag):
    zp = os.path.join(zp_root, '%s.zip' % year)
    with zipfile.ZipFile(zp) as z:
        names = [n for n in z.namelist() if n.startswith(day_tag)]
        if not names:
            return None
        data = z.read(names[0])
    tf = os.path.join(tempfile.gettempdir(), 'x_%s.parquet' % day_tag)
    open(tf, 'wb').write(data)
    df = pd.read_parquet(tf)
    os.remove(tf)
    return df[df['code'] == STOCK].reset_index(drop=True)


def agg_5min(df1, rule):
    """按规则聚合 1min -> 5min，返回 {time: dict}"""
    out = {}
    rows = [(str(r['trade_time'])[11:16], r) for _, r in df1.iterrows()]
    for hm, r in rows:
        h, m = int(hm[:2]), int(hm[3:5])
        t = h * 60 + m
        if t == 570:      # 09:30 独立
            key = '09:30'
        elif 570 < t <= 690:
            k = -(-(t - 570) // 5)
            key = '%02d:%02d' % divmod(570 + k * 5, 60)
        elif 780 < t <= 900:
            k = -(-(t - 780) // 5)
            key = '%02d:%02d' % divmod(780 + k * 5, 60)
        else:
            continue
        if rule == 'B' and t == 570:
            key = '09:35'
        out.setdefault(key, []).append(r)
    res = {}
    for k, grp in out.items():
        res[k] = dict(
            open=grp[0]['open'], high=max(x['high'] for x in grp),
            low=min(x['low'] for x in grp), close=grp[-1]['close'],
            vol=sum(x['vol'] for x in grp), amount=sum(x['amount'] for x in grp),
            n=len(grp))
    return res


for year, day in [('2025', '2025-01-02'), ('2023', '2023-06-15')]:
    tag = day.replace('-', '')
    d1 = load_day(Z_D1, year, tag)
    d5 = load_day(Z_D5, year, tag)
    if d1 is None or d5 is None:
        print('%s 缺数据' % day)
        continue
    print('=' * 82)
    print('%s  %s  1min=%d 根  5min=%d 根' % (day, STOCK, len(d1), len(d5)))
    print('=' * 82)

    actual = {str(r['trade_time'])[11:16]: r for _, r in d5.iterrows()}
    print('  5min 时间点: %s ... %s' % (sorted(actual)[:5], sorted(actual)[-3:]))

    rA = agg_5min(d1, 'A')
    rB = agg_5min(d1, 'B')
    for label, res in [('规则A(09:30独立)', rA), ('规则B(09:30并入09:35)', rB)]:
        common = set(res) & set(actual)
        match = 0
        for k in common:
            a = res[k]
            b = actual[k]
            if (abs(a['open'] - b['open']) < 1e-9 and abs(a['high'] - b['high']) < 1e-9
                    and abs(a['low'] - b['low']) < 1e-9 and abs(a['close'] - b['close']) < 1e-9
                    and abs(a['vol'] - b['vol']) < 1e-6 and abs(a['amount'] - b['amount']) < 1e-3):
                match += 1
        print('  %s: 共同时间点 %d，完全吻合 %d (%.1f%%)'
              % (label, len(common), match, 100 * match / len(common) if common else 0))

    # 首根对比
    print('\n  09:30 首根:')
    print('    D 1min: O=%.2f H=%.2f L=%.2f C=%.2f vol=%.0f amt=%.0f'
          % (d1.iloc[0]['open'], d1.iloc[0]['high'], d1.iloc[0]['low'],
             d1.iloc[0]['close'], d1.iloc[0]['vol'], d1.iloc[0]['amount']))
    r0 = actual.get('09:30')
    if r0 is not None:
        print('    D 5min: O=%.2f H=%.2f L=%.2f C=%.2f vol=%.0f amt=%.0f'
              % (r0['open'], r0['high'], r0['low'], r0['close'], r0['vol'], r0['amount']))
        print('    -> 09:30 是否等于 1min 竞价根: %s'
              % (abs(d1.iloc[0]['vol'] - r0['vol']) < 1e-6
                 and abs(d1.iloc[0]['amount'] - r0['amount']) < 1e-3))
    # 09:35 根组成
    print('\n  09:35 根:')
    r35 = actual.get('09:35')
    if r35 is not None:
        seg = [(str(r['trade_time'])[11:16], r['vol'], r['amount']) for _, r in d1.iterrows()
               if '09:31' <= str(r['trade_time'])[11:16] <= '09:35']
        print('    D 5min 09:35: vol=%.0f amt=%.0f' % (r35['vol'], r35['amount']))
        print('    1min 09:31-09:35 合计: vol=%.0f amt=%.0f'
              % (sum(x[1] for x in seg), sum(x[2] for x in seg)))
        print('    -> 是否等于 09:31-09:35 之和: %s'
              % (abs(r35['vol'] - sum(x[1] for x in seg)) < 1e-6))

    # 午休前后
    print('\n  午休前后 5min 时间点:')
    tk = sorted(actual)
    around = [t for t in tk if '11:2' in t or '11:30' in t or '13:0' in t]
    print('    %s' % around)

    # 全天对账
    print('\n  全天对账:')
    print('    1min 合计: vol=%.0f amt=%.0f' % (d1['vol'].sum(), d1['amount'].sum()))
    print('    5min 合计: vol=%.0f amt=%.0f' % (d5['vol'].sum(), d5['amount'].sum()))
    print('    差异: vol=%.0f amt=%.0f'
          % (d5['vol'].sum() - d1['vol'].sum(), d5['amount'].sum() - d1['amount'].sum()))
    print()
