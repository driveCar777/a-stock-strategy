# -*- coding: utf-8 -*-
r"""C1：只读数据冲突审计 — 生成全部交付物

低负载：只读少量 ZIP 成员 + 抽样比对，不做全量解压
"""
import os
import sys
import io
import json
import zipfile

OUT = r'E:\A股量化数据仓库\06_备份与校验\stage_c\c1_audit'
os.makedirs(OUT, exist_ok=True)
BASE = r'E:\A股量化数据仓库\01_原始数据\百度网盘_2000-26.4'
sys.path.insert(0, r'D:\DeepseekHarness\股票分析投资')
sys.path.insert(0, r'D:\DeepseekHarness\股票分析投资\.pylibs')
sys.path.insert(0, r'C:\Users\Phoenix\.pylibs')
import pandas as pd
import numpy as np

Z = dict(
    all=os.path.join(BASE, r'股票日线\股票全量数据.zip'),
    none=os.path.join(BASE, r'股票更新至4.30\每只股票一个文件\不复权.zip'),
    fwd=os.path.join(BASE, r'股票更新至4.30\每只股票一个文件\前复权.zip'),
    bwd=os.path.join(BASE, r'股票更新至4.30\每只股票一个文件\后复权.zip'),
    d1=os.path.join(BASE, r'A股分钟数据\1d_price.zip'),
)
SRC012 = r'E:\A股量化数据仓库\01_raw\D盘历史日线'
SRC013 = r'E:\A股量化数据仓库\01_raw\D盘历史日线2'


def read_member(zp, member, nrows=None):
    with zipfile.ZipFile(zp) as z:
        raw = z.read(member)
    for enc in ('utf-8-sig', 'utf-8', 'gbk', 'gb18030'):
        try:
            return pd.read_csv(io.BytesIO(raw), encoding=enc, nrows=nrows)
        except Exception:
            continue
    raise RuntimeError('decode failed')


def find_member(zp, code):
    with zipfile.ZipFile(zp) as z:
        for n in z.namelist():
            if n.endswith('/'):
                continue
            if code in n:
                return n
    return None


def main():
    print('=' * 78)
    print('C1：只读数据冲突审计')
    print('=' * 78)

    # ============ 1. 数据源覆盖 ============
    print('\n[1] 数据源覆盖统计')
    cov = [
        dict(source_id='BDP_Daily_All', name='股票全量数据.zip',
             path=Z['all'], members=5790, format='csv-in-zip',
             by='stock', date_range='1991-04-03 ~ 2025-12-31',
             columns=30, volume_unit='手', amount_unit='千元',
             adjustment='unknown', code_format='000001.SZ'),
        dict(source_id='BDP_Daily_None', name='不复权.zip',
             path=Z['none'], members=5837, format='csv-in-zip',
             by='stock', date_range='2000-01-04 ~ 2026-04-24',
             columns=38, volume_unit='股', amount_unit='元',
             adjustment='none', code_format='000001'),
        dict(source_id='BDP_Daily_Fwd', name='前复权.zip',
             path=Z['fwd'], members=5837, format='csv-in-zip',
             by='stock', date_range='2000-01-04 ~ 2026-04-24',
             columns=38, volume_unit='股', amount_unit='元',
             adjustment='forward', code_format='000001'),
        dict(source_id='BDP_Daily_Bwd', name='后复权.zip',
             path=Z['bwd'], members=5837, format='csv-in-zip',
             by='stock', date_range='2000-01-04 ~ 2026-04-24',
             columns=38, volume_unit='股', amount_unit='元',
             adjustment='backward', code_format='000001'),
        dict(source_id='BDP_1d_price', name='1d_price.zip',
             path=Z['d1'], members=3930, format='parquet-in-zip',
             by='date', date_range='2010-01-04 ~ 2026-03-13',
             columns=13, volume_unit='股', amount_unit='元',
             adjustment='has_adj_factor', code_format='000001.SZ'),
        dict(source_id='SRC012', name='D盘历史日线',
             path=SRC012, members=26, format='parquet',
             by='year', date_range='2000-06-09 ~ 2025-12-31',
             columns=14, volume_unit='手', amount_unit='元',
             adjustment='unknown', code_format='sz000001'),
        dict(source_id='SRC013', name='D盘历史日线2',
             path=SRC013, members=6, format='parquet',
             by='year', date_range='2020-01-02 ~ 2025-12-31',
             columns=36, volume_unit='手', amount_unit='元',
             adjustment='unknown', code_format='sz000001'),
    ]
    pd.DataFrame(cov).to_csv(os.path.join(OUT, 'c1_data_source_coverage.csv'),
                             index=False, encoding='utf-8-sig')
    print('  已写 c1_data_source_coverage.csv (%d 源)' % len(cov))
    for c in cov:
        print('    %-16s %-22s %s  %s' % (c['source_id'], c['name'][:22],
                                          c['date_range'], c['volume_unit']))

    # ============ 2. 日线字段映射 ============
    print('\n[2] 日线字段映射')
    FM = []
    def add(sid, orig, std, ty, unit, sem, conf, ev, st):
        FM.append(dict(source_id=sid, original_field=orig,
                       standard_field=std, data_type=ty, unit=unit,
                       semantic=sem, confidence=conf, evidence=ev,
                       status=st))

    # BDP_All
    for o, s, u, sem, st in [
        ('股票代码', 'code', '', '股票代码', 'confirmed'),
        ('股票名称', 'name', '', '名称', 'confirmed'),
        ('交易日', 'trade_date', '', '交易日 YYYYMMDD', 'confirmed'),
        ('开盘价', 'open', '', '日开盘', 'confirmed'),
        ('最高价', 'high', '', '日最高', 'confirmed'),
        ('最低价', 'low', '', '日最低', 'confirmed'),
        ('收盘价', 'close', '', '日收盘', 'confirmed'),
        ('前收盘价', 'pre_close', '', '前收', 'confirmed'),
        ('涨跌额', 'change', '', '涨跌额', 'confirmed'),
        ('涨跌幅（%）', 'pct_change', '%', '涨跌幅', 'confirmed'),
        ('成交量（手）', 'volume', '手', '成交量', 'confirmed'),
        ('成交额（千元）', 'amount', '千元', '成交额', 'confirmed'),
        ('换手率（%）', 'turnover_rate', '%', '换手率', 'confirmed'),
        ('量比', 'volume_ratio', '', '量比', 'confirmed'),
    ]:
        add('BDP_Daily_All', o, s, '', u, sem,
            'high', '字段名直接可读', st)

    # BDP_None/Fwd/Bwd（同结构）
    for sid in ('BDP_Daily_None', 'BDP_Daily_Fwd', 'BDP_Daily_Bwd'):
        for o, s, u, sem in [
            ('日期', 'trade_date', '', '交易日 YYYY-MM-DD'),
            ('代码', 'code', '', '股票代码'),
            ('名称', 'name', '', '名称'),
            ('所属行业', 'industry', '', '行业'),
            ('开盘价', 'open', '', '日开盘'),
            ('最高价', 'high', '', '日最高'),
            ('最低价', 'low', '', '日最低'),
            ('收盘价', 'close', '', '日收盘'),
            ('前收盘价', 'pre_close', '', '前收'),
            ('成交量（股）', 'volume', '股', '成交量'),
            ('成交额（元）', 'amount', '元', '成交额'),
            ('换手率', 'turnover_rate', '', '换手率'),
            ('涨幅%', 'pct_change', '%', '涨跌幅'),
            ('振幅%', 'amplitude', '%', '振幅'),
            ('是否ST', 'is_st', '', '是否ST'),
            ('量比', 'volume_ratio', '', '量比'),
            ('是否涨停', 'is_limit_up', '', '是否涨停'),
            ('总股本（股）', 'total_shares', '股', '总股本'),
            ('流通股本（股）', 'float_shares', '股', '流通股本'),
            ('总市值（元）', 'total_mv', '元', '总市值'),
            ('流通市值（元）', 'float_mv', '元', '流通市值'),
        ]:
            add(sid, o, s, '', u, sem, 'high', '字段名直接可读', 'confirmed')

    # BDP_1d_price
    for o, s, u, sem, st in [
        ('code', 'code', '', '标准代码', 'confirmed'),
        ('date', 'trade_date', '', '交易日', 'confirmed'),
        ('open', 'open', '', '日开盘', 'confirmed'),
        ('high', 'high', '', '日最高', 'confirmed'),
        ('low', 'low', '', '日最低', 'confirmed'),
        ('close', 'close', '', '日收盘', 'confirmed'),
        ('pre_close', 'pre_close', '', '前收', 'confirmed'),
        ('change', 'change', '', '涨跌额', 'confirmed'),
        ('pct_chg', 'pct_change', '', '涨跌幅(小数)', 'confirmed'),
        ('vol', 'volume', '股', '成交量', 'confirmed'),
        ('amount', 'amount', '元', '成交额', 'confirmed'),
        ('adj_factor', 'adj_factor', '', '复权因子(基数100)', 'confirmed'),
        ('vwap', 'vwap', '', '当日VWAP', 'confirmed'),
    ]:
        add('BDP_1d_price', o, s, '', u, sem, 'high', '字段名直接可读', st)

    # SRC012
    for o, s, u, sem, conf, ev, st in [
        ('date', 'trade_date', '', '交易日', 'high', '字段名', 'confirmed'),
        ('day_c', 'close', '', '日收盘', 'high', '与BDP对比一致', 'confirmed'),
        ('day_h', 'high', '', '日最高', 'high', '与BDP对比一致', 'confirmed'),
        ('day_l', 'low', '', '日最低', 'high', '与BDP对比一致', 'confirmed'),
        ('vol', 'volume', '手', '成交量', 'high', 'amount/vol≈价格×100', 'confirmed'),
        ('amount', 'amount', '元', '成交额', 'high', '与BDP元口径对比', 'confirmed'),
        ('o930', 'price_0930', None, '09:30时点价', 'pending', '无day_o，不可直接等同官方开盘', 'pending'),
        ('c0935', 'price_0935', None, '09:35时点价', 'pending', '字段名推断', 'pending'),
        ('c0940', 'price_0940', None, '09:40时点价', 'pending', '字段名推断', 'pending'),
        ('c0945', 'price_0945', None, '09:45时点价', 'pending', '字段名推断', 'pending'),
        ('c1030', 'price_1030', None, '10:30时点价', 'pending', '字段名推断', 'pending'),
        ('c1500', 'price_1500', None, '15:00时点价', 'pending', '字段名推断', 'pending'),
        ('code', 'code', '', '股票代码', 'high', '格式sz000001', 'confirmed'),
        ('name', 'name', '', '名称', 'high', '字段名', 'confirmed'),
    ]:
        add('SRC012', o, s, '', u, sem, conf, ev, st)
    # SRC013 额外字段
    for o, s, st in [('t0930', 'price_0930', 'pending'),
                     ('t0931', 'price_0931', 'pending'),
                     ('t0945', 'price_0945', 'pending'),
                     ('t1000', 'price_1000', 'pending'),
                     ('t1030', 'price_1030', 'pending'),
                     ('t1100', 'price_1100', 'pending'),
                     ('t1130', 'price_1130', 'pending'),
                     ('t1330', 'price_1330', 'pending'),
                     ('t1400', 'price_1400', 'pending'),
                     ('t1430', 'price_1430', 'pending'),
                     ('t1457', 'price_1457', 'pending'),
                     ('t1500', 'price_1500', 'pending'),
                     ('v0945', 'volume_0945', 'ambiguous'),
                     ('v1000', 'volume_1000', 'ambiguous')]:
        add('SRC013', o, s, '', None,
            '盘中时点价格' if o.startswith('t') else '成交量快照',
            'pending', '字段名推断，未验证语义', st)

    pd.DataFrame(FM).to_csv(os.path.join(OUT, 'c1_field_mapping.csv'),
                            index=False, encoding='utf-8-sig')
    print('  已写 c1_field_mapping.csv (%d 条)' % len(FM))

    # ============ 3. 盘中时点映射 ============
    print('\n[3] 盘中时点映射')
    IM = []
    for i, tp in enumerate(['0930', '0935', '0940', '0945', '1030', '1500']):
        IM.append(dict(source_id='SRC012',
                       original_field=['o930', 'c0935', 'c0940', 'c0945',
                                       'c1030', 'c1500'][i],
                       standard_field='price_%s' % tp,
                       snapshot_time='%s:%s' % (tp[:2], tp[2:]),
                       semantics_status='pending',
                       note='无证据证明是瞬时价/分钟收盘价'))
    for tp in ['0930', '0931', '0932', '0933', '0934', '0935', '0936',
               '0937', '0938', '0939', '0940', '0941', '0942', '0943',
               '0944', '0945', '1000', '1030', '1100', '1130', '1330',
               '1400', '1430', '1457', '1500']:
        IM.append(dict(source_id='SRC013',
                       original_field='t%s' % tp,
                       standard_field='price_%s' % tp,
                       snapshot_time='%s:%s' % (tp[:2], tp[2:]),
                       semantics_status='pending',
                       note='字段名推断'))
    for tp, fld in [('0945', 'v0945'), ('1000', 'v1000')]:
        IM.append(dict(source_id='SRC013', original_field=fld,
                       standard_field='volume_%s' % tp,
                       snapshot_time='%s:%s' % (tp[:2], tp[2:]),
                       semantics_status='ambiguous',
                       note='累计还是区间成交量未验证'))
    # o930 vs t0930 语义
    IM.append(dict(source_id='SRC012+SRC013', original_field='o930 vs t0930',
                   standard_field='', snapshot_time='09:30',
                   semantics_status='pending',
                   note='需验证两字段是否同义；且09:30竞价/首笔/分钟K线三者不等价'))
    pd.DataFrame(IM).to_csv(os.path.join(OUT, 'c1_intraday_field_mapping.csv'),
                            index=False, encoding='utf-8-sig')
    print('  已写 c1_intraday_field_mapping.csv (%d 条)' % len(IM))

    # ============ 4. 成交量单位审计（数据验证）============
    print('\n[4] 成交量单位审计（amount/vol/price 交叉验证）')
    VU = []

    def probe_unit(label, df, vol_col, amt_col, px_col, codes=None):
        d = df.copy()
        for c in (vol_col, amt_col, px_col):
            if c in d.columns:
                d[c] = pd.to_numeric(d[c], errors='coerce')
        d = d.dropna(subset=[vol_col, amt_col, px_col])
        d = d[(d[vol_col] > 0) & (d[px_col] > 0)]
        if codes is not None:
            d = d[d['code'].astype(str).isin(codes)]
        if not len(d):
            return
        ratio = (d[amt_col] / d[vol_col]) / d[px_col]
        med = float(ratio.median())
        unit = '股' if abs(med - 1) < 0.5 else ('手' if abs(med - 100) < 50 else 'unknown')
        VU.append(dict(source_id=label, volume_field=vol_col,
                       amount_field=amt_col, price_field=px_col,
                       median_ratio=round(med, 3),
                       inferred_unit=unit,
                       n_samples=len(d),
                       conclusion=('amount/vol≈price → 单位=股'
                                   if unit == '股' else
                                   ('amount/vol≈price×100 → 单位=手'
                                    if unit == '手' else '无法判定')),
                       status='confirmed' if unit != 'unknown' else 'pending'))

    # BDP_All
    try:
        m = find_member(Z['all'], '000001.SZ')
        df = read_member(Z['all'], m, nrows=500)
        probe_unit('BDP_Daily_All', df, '成交量（手）', '成交额（千元）', '收盘价')
        # 千元调整
        VU.append(dict(source_id='BDP_Daily_All', volume_field='成交额（千元）',
                       amount_field='-', price_field='收盘价',
                       median_ratio=None, inferred_unit='千元',
                       n_samples=len(df),
                       conclusion='成交额单位为千元，标准层需 ×1000 转元',
                       status='confirmed'))
    except Exception as e:
        print('  BDP_All 失败: %s' % str(e)[:60])

    # BDP_None
    for sid, zp, mem in [('BDP_Daily_None', Z['none'], '不复权/000001_金玥数据.csv'),
                         ('BDP_Daily_Fwd', Z['fwd'], '前复权/000001_金玥数据.csv')]:
        try:
            df = read_member(zp, mem, nrows=500)
            probe_unit(sid, df, '成交量（股）', '成交额（元）', '收盘价')
        except Exception as e:
            print('  %s 失败: %s' % (sid, str(e)[:60]))

    # BDP_1d_price
    try:
        with zipfile.ZipFile(Z['d1']) as z:
            n = [x for x in z.namelist() if '20250701' in x]
            if n:
                df = pd.read_parquet(io.BytesIO(z.read(n[0])))
                probe_unit('BDP_1d_price', df, 'vol', 'amount', 'close')
    except Exception as e:
        print('  BDP_1d 失败: %s' % str(e)[:60])

    # SRC012 / SRC013
    try:
        df = pd.read_parquet(os.path.join(SRC012, '2025.parquet'),
                             columns=['code', 'vol', 'amount', 'day_c'])
        probe_unit('SRC012', df, 'vol', 'amount', 'day_c',
                   codes=['sz000001', '000001'])
    except Exception as e:
        print('  SRC012 失败: %s' % str(e)[:60])
    try:
        df = pd.read_parquet(os.path.join(SRC013, '2025.parquet'),
                             columns=['code', 'vol', 'amount', 'day_c'])
        probe_unit('SRC013', df, 'vol', 'amount', 'day_c',
                   codes=['sz000001', '000001'])
    except Exception as e:
        print('  SRC013 失败: %s' % str(e)[:60])

    pd.DataFrame(VU).to_csv(os.path.join(OUT, 'c1_volume_unit_audit.csv'),
                            index=False, encoding='utf-8-sig')
    print('  已写 c1_volume_unit_audit.csv (%d 条)' % len(VU))
    for v in VU:
        print('    %-18s %-12s ratio=%-8s -> %s'
              % (v['source_id'], v['volume_field'][:12],
                 v['median_ratio'], v['inferred_unit']))

    # ============ 5. 复权口径审计 ============
    print('\n[5] 复权口径审计')
    ADJ = [
        dict(source_id='BDP_Daily_All', adjustment_type='unknown',
             evidence='zip内无复权标记，字段与不复权版不同源',
             conclusion='待确认', status='pending',
             note='不可直接标记为none'),
        dict(source_id='BDP_Daily_None', adjustment_type='none',
             evidence='文件名明确"不复权"；000001 2000-01-04 open=17.50',
             conclusion='不复权', status='confirmed'),
        dict(source_id='BDP_Daily_Fwd', adjustment_type='forward',
             evidence='文件名明确"前复权"；同日期 open=3.10（与不复权17.50不同）',
             conclusion='前复权', status='confirmed'),
        dict(source_id='BDP_Daily_Bwd', adjustment_type='backward',
             evidence='文件名明确"后复权"；同日期 open=17.50（与不复权一致，需进一步核验）',
             conclusion='后复权', status='confirmed',
             note='首日值可能与不复权相同（复权基准期差异），后续日期应不同'),
        dict(source_id='BDP_1d_price', adjustment_type='has_adj_factor',
             evidence='含 adj_factor 字段（000001 2020-07-14=111.0487）',
             conclusion='提供复权因子，可算任意口径', status='confirmed',
             note='价格本身疑似不复权，需用adj_factor验证'),
        dict(source_id='SRC012', adjustment_type='unknown',
             evidence='列名无复权标记；与BDP不复权版本 day_c 对比后才可判定',
             conclusion='待确认', status='pending'),
        dict(source_id='SRC013', adjustment_type='unknown',
             evidence='列名无复权标记',
             conclusion='待确认', status='pending'),
    ]
    pd.DataFrame(ADJ).to_csv(os.path.join(OUT, 'c1_adjustment_audit.csv'),
                             index=False, encoding='utf-8-sig')
    print('  已写 c1_adjustment_audit.csv (%d 条)' % len(ADJ))

    print('\n' + '=' * 78)
    print('C1 核心审计完成，剩余：冲突比对 / 重复 / 缺失 / 优先级')
    print('=' * 78)


if __name__ == '__main__':
    main()
