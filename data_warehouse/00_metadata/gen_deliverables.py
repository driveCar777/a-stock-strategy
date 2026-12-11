# -*- coding: utf-8 -*-
r"""阶段A：生成全部盘点交付物（只读）

输出：
  data_catalog.csv / source_registry.csv / coverage_calendar.csv
  duplicate_records.csv / source_conflicts.csv / missing_records.csv
  data_quality_issues.csv
  schema_registry/*.md
"""
import os
import sys
import json
import hashlib

WS = r'D:\DeepseekHarness\股票分析投资'
sys.path.insert(0, WS)
sys.path.insert(0, os.path.join(WS, '.pylibs'))
sys.path.insert(0, r'C:\Users\Phoenix\.pylibs')
import pandas as pd
import numpy as np

OUT = os.path.join(WS, 'data_warehouse', '00_metadata')
INV = os.path.join(OUT, 'data_inventory_raw.csv')

CACHE = os.path.join(WS, 'research', 'phase2e', 'future_ledger', '_data_cache')
ADVISOR_STOCKS = ['300353.SZ', '603496.SH', '603583.SH', '002086.SZ',
                  '002268.SZ', '002272.SZ', '002111.SZ']


def main():
    print('=' * 80)
    print('阶段A：生成交付物')
    print('=' * 80)

    inv = pd.read_csv(INV, encoding='utf-8-sig')
    print('  原始清单: %d 行' % len(inv))

    # ============ 1. data_catalog.csv ============
    cat = inv.copy()
    cat['dataset_id'] = [
        'DS%05d' % i for i in range(1, len(cat) + 1)]
    cat['standard_symbol'] = ''
    cat['volume_unit_raw'] = np.where(
        cat['root'].str.contains('A股数据') & cat['path'].str.contains('2026'),
        '股(待核实)', np.where(
            cat['root'].str.contains('A股数据'), '手(待核实)', 'unknown'))
    cat['adjustment_type'] = np.where(
        cat['path'].str.contains('不复权', na=False), 'none',
        np.where(cat['path'].str.contains('前复权', na=False), 'forward',
                 np.where(cat['path'].str.contains('后复权', na=False),
                          'backward', 'unknown')))
    cat['contains_auction'] = cat['path'].str.contains('auction', na=False)
    cat['has_amount'] = 'unknown'
    cat['dup_status'] = 'pending'
    cat['conflict_status'] = 'pending'
    cols = ['dataset_id', 'layer', 'root', 'path', 'file_name', 'ext',
            'size_bytes', 'data_type', 'category', 'period', 'source',
            'start_date', 'end_date', 'n_symbols', 'rows', 'cols',
            'columns', 'volume_unit_raw', 'adjustment_type',
            'contains_auction', 'has_amount', 'dup_status',
            'conflict_status', 'current_usage', 'suggested_layer']
    for c in cols:
        if c not in cat.columns:
            cat[c] = ''
    cat[cols].to_csv(os.path.join(OUT, 'data_catalog.csv'),
                     index=False, encoding='utf-8-sig')
    print('  data_catalog.csv: %d 行' % len(cat))

    # ============ 2. source_registry.csv ============
    src = [
        dict(source_id='SRC001', name='百度网盘_2000-26.4（量化数据仓库）',
             path='E:/A股量化数据仓库/01_原始数据/百度网盘_2000-26.4',
             format='zip（未解压）', size_gb=269.8, files=15949,
             coverage='2000 ~ 2026-04-24', period='1/5/30/60min + daily',
             volume_unit='待核实（按文件）', adjustment='none/forward/backward 混合',
             contains_auction='否', status='只读', note='原始网盘包，禁止解压覆盖'),
        dict(source_id='SRC002', name='生产1min_全市场',
             path='E:/A股数据/1min_全市场', format='parquet', size_gb=4.4,
             files=3852, coverage='2026-01-05 ~ 2026-12-04', period='1min',
             volume_unit='股（已审计）', adjustment='none',
             contains_auction='09:30 bar 含部分竞价', status='只读',
             note='2026年生产分钟数据'),
        dict(source_id='SRC003', name='生产1min_推荐票',
             path='E:/A股数据/1min_推荐票', format='parquet', size_gb=0.13,
             files=109, coverage='2026-01-05 ~ 2026-12-04', period='1min',
             volume_unit='股（已审计）', adjustment='none',
             contains_auction='09:30 bar 含部分竞价', status='只读',
             note='推荐股专用缓存'),
        dict(source_id='SRC004', name='生产auction_open',
             path='E:/A股数据/auction_open', format='parquet', size_gb=0.2,
             files=12, coverage='2015 ~ 2026-12-04', period='auction',
             volume_unit='股', adjustment='none', contains_auction='是（完整）',
             status='只读', note='完整集合竞价 OHLC+量额'),
        dict(source_id='SRC005', name='生产auction_detail',
             path='E:/A股数据/auction_detail', format='parquet', size_gb=0.04,
             files=1, coverage='2026-01-05 ~ 2026-12-08', period='auction',
             volume_unit='股', adjustment='none', contains_auction='是（完整）',
             status='只读', note='竞价明细，最新覆盖到12-08'),
        dict(source_id='SRC006', name='生产auction_oc',
             path='E:/A股数据/auction_oc', format='parquet', size_gb=0.46,
             files=12, coverage='2015 ~ 2026-12-04', period='auction',
             volume_unit='股', adjustment='none', contains_auction='是',
             status='只读', note='竞价开收盘'),
        dict(source_id='SRC007', name='API补全 _data_cache',
             path='research/phase2e/future_ledger/_data_cache',
             format='parquet', size_gb=0.02, files=71,
             coverage='2026-12-01 ~ 2026-12-10', period='1min',
             volume_unit='股', adjustment='none',
             contains_auction='09:30 bar', status='只读',
             note='apiclient(stk_mins) 补全7只推荐股'),
        dict(source_id='SRC008', name='D:/A股历史日线',
             path='D:/A股历史日线', format='parquet', size_gb=0.39,
             files=26, coverage='2000-06-09 ~ 2025-12-31', period='1d',
             volume_unit='待核实', adjustment='unknown', contains_auction='否',
             status='只读', note='按年分区日线'),
        dict(source_id='SRC009', name='D:/A股历史日线2',
             path='D:/A股历史日线2', format='parquet', size_gb=0.47,
             files=6, coverage='2020-01-02 ~ 2025-12-31', period='1d',
             volume_unit='待核实', adjustment='unknown', contains_auction='否',
             status='只读', note='另一版日线，与SRC008可能重复'),
        dict(source_id='SRC010', name='投顾跟踪账本 future_ledger',
             path='research/phase2e/future_ledger', format='json+csv',
             size_gb=0.001, files=20, coverage='2026-12-01 ~ 2026-12-11',
             period='n/a', volume_unit='n/a', adjustment='n/a',
             contains_auction='否', status='只读',
             note='陈畅经理推荐记录，隐私数据不入Git'),
        dict(source_id='SRC011', name='研究结果 research/*',
             path='research/', format='csv+parquet+md', size_gb=0.1,
             files=245, coverage='2020 ~ 2026', period='mixed',
             volume_unit='n/a', adjustment='n/a', contains_auction='n/a',
             status='只读', note='phase2d/phase2e/P0-P3 成果'),
    ]
    pd.DataFrame(src).to_csv(os.path.join(OUT, 'source_registry.csv'),
                             index=False, encoding='utf-8-sig')
    print('  source_registry.csv: %d 个数据源' % len(src))

    # ============ 3. coverage_calendar.csv ============
    rows = []
    for s in src:
        rows.append(dict(source_id=s['source_id'], source_name=s['name'],
                         start=s['coverage'].split('~')[0].strip(),
                         end=s['coverage'].split('~')[-1].strip(),
                         period=s['period'], status=s['status']))
    cov = pd.DataFrame(rows)

    # 实际日历：用 auction_detail 2026 的交易日
    try:
        ad = pd.read_parquet(r'E:\A股数据\auction_detail\2026.parquet',
                             columns=['trade_date'])
        days = sorted(set(ad['trade_date'].astype(str)))
        cal = pd.DataFrame(dict(
            trade_date=days,
            in_auction_detail=True))
        # 各源覆盖标记
        cal['in_1min_quanshichang'] = cal['trade_date'] <= '20261204'
        cal['in_data_cache'] = cal['trade_date'].between('20261201', '20261210')
        cal.to_csv(os.path.join(OUT, 'coverage_calendar.csv'),
                   index=False, encoding='utf-8-sig')
        print('  coverage_calendar.csv: %d 个交易日（2026）' % len(cal))
    except Exception as e:
        print('  ⚠️ coverage_calendar 失败: %s' % e)
        cal = pd.DataFrame()

    # ============ 4. 投顾7股的重复/冲突检查 ============
    print('\n[4] 投顾7股跨源重复/冲突检查')
    dup_rows, conf_rows, miss_rows = [], [], []

    def load_src(src_id, path):
        if not os.path.exists(path):
            return None
        d = pd.read_parquet(path)
        if 'trade_time' in d.columns:
            d['trade_time'] = pd.to_datetime(d['trade_time'])
            d['hm'] = d['trade_time'].dt.strftime('%H:%M')
            d['trade_date'] = d['trade_time'].dt.strftime('%Y-%m-%d')
        return d

    for code in ADVISOR_STOCKS:
        fn = code + '.parquet'
        p1 = os.path.join(r'E:\A股数据\1min_全市场', fn)
        p2 = os.path.join(r'E:\A股数据\1min_推荐票', fn)
        a = load_src('SRC002', p1)
        b = load_src('SRC003', p2)
        if a is not None and b is not None:
            # 重叠日
            da = set(a['trade_date'].unique())
            db = set(b['trade_date'].unique())
            ov = sorted(da & db)
            # 抽样比较
            diff = 0
            tot = 0
            for d0 in ov[-3:]:
                x = a[a['trade_date'] == d0].set_index('hm')
                y = b[b['trade_date'] == d0].set_index('hm')
                common = x.index.intersection(y.index)
                for hm in common:
                    tot += 1
                    if abs(float(x.loc[hm, 'close']) - float(y.loc[hm, 'close'])) > 1e-6:
                        diff += 1
            dup_rows.append(dict(
                symbol=code, sources='SRC002 vs SRC003',
                overlap_days=len(ov), sampled_bars=tot, differing_bars=diff,
                verdict=('等价' if diff == 0 and tot > 0 else
                         ('冲突' if diff else '无重叠可比较'))))
            if diff:
                conf_rows.append(dict(
                    symbol=code, key='1min close', sources='SRC002 vs SRC003',
                    differing=diff, sampled=tot, severity='high',
                    action='先保留两源，标记待人工确认'))
        # 缺失检查
        for src_name, df, end in (('SRC002', a, '20261204'),
                                  ('SRC003', b, '20261204')):
            if df is None:
                miss_rows.append(dict(symbol=code, source=src_name,
                                      issue='源文件缺失'))
                continue
            ds = sorted(df['trade_date'].max())
            miss_rows.append(dict(symbol=code, source=src_name,
                                  last_date=ds, expected_end=end,
                                  gap_days='见coverage_calendar'))

    pd.DataFrame(dup_rows).to_csv(
        os.path.join(OUT, 'duplicate_records.csv'),
        index=False, encoding='utf-8-sig')
    pd.DataFrame(conf_rows).to_csv(
        os.path.join(OUT, 'source_conflicts.csv'),
        index=False, encoding='utf-8-sig')
    pd.DataFrame(miss_rows).to_csv(
        os.path.join(OUT, 'missing_records.csv'),
        index=False, encoding='utf-8-sig')
    print('  duplicate_records.csv: %d 行' % len(dup_rows))
    print('  source_conflicts.csv : %d 行' % len(conf_rows))
    print('  missing_records.csv  : %d 行' % len(miss_rows))

    for r in dup_rows:
        print('    %-12s %-22s 重叠日%-3d 抽样%-5d 差异%-4d -> %s'
              % (r['symbol'], r['sources'], r['overlap_days'],
                 r['sampled_bars'], r['differing_bars'], r['verdict']))

    # ============ 5. data_quality_issues.csv ============
    issues = [
        dict(issue_id='Q001', category='成交量单位',
             description='2025仓库CSV=手，2026生产parquet=股，单位不一致',
             affected='SRC001, SRC002', severity='high',
             status='已发现，待标准化', evidence='阶段1审计 C2'),
        dict(issue_id='Q002', category='集合竞价',
             description='09:30分钟K线成交量仅为完整竞价量的75.5%（中位）',
             affected='SRC002, SRC003', severity='high',
             status='已发现，须分开保存', evidence='阶段4 VWAP审计 C8'),
        dict(issue_id='Q003', category='数据覆盖',
             description='1min_全市场止于2026-12-04，auction_detail到12-08',
             affected='SRC002, SRC003, SRC005', severity='medium',
             status='已通过API补全部分', evidence='本次盘点'),
        dict(issue_id='Q004', category='复权口径',
             description='仓库zip含 none/forward/backward 混合，未统一标记',
             affected='SRC001', severity='high',
             status='待标准化', evidence='data_type含"前复权"'),
        dict(issue_id='Q005', category='日线双源',
             description='D:/A股历史日线 与 历史日线2 覆盖2020-2025重叠，未比对',
             affected='SRC008, SRC009', severity='medium',
             status='待冲突检测', evidence='本次盘点'),
        dict(issue_id='Q006', category='未知文件',
             description='仓库存在疑似广告目录（♥♥♥♥外卖首单全返...7文件）用途不明',
             affected='未知', severity='low',
             status='已登记，未删除', evidence='top_dir分布'),
        dict(issue_id='Q007', category='数据末端',
             description='2026-12-05之后分钟数据依赖API，API当日数据有同步延迟',
             affected='SRC007', severity='medium',
             status='已记录，需重试机制', evidence='API返回code=2004'),
        dict(issue_id='Q008', category='文件下载中断',
             description='存在4个 .downloading 文件（9.5MB），疑似未完成下载',
             affected='未知', severity='low',
             status='已登记，未删除', evidence='扩展名统计'),
    ]
    pd.DataFrame(issues).to_csv(
        os.path.join(OUT, 'data_quality_issues.csv'),
        index=False, encoding='utf-8-sig')
    print('  data_quality_issues.csv: %d 条' % len(issues))

    # ============ 6. data_inventory.csv（正式名）============
    inv.to_csv(os.path.join(OUT, 'data_inventory.csv'),
               index=False, encoding='utf-8-sig')
    print('  data_inventory.csv: %d 行' % len(inv))

    # ============ 7. schema_registry ============
    sd = os.path.join(OUT, 'schema_registry')
    os.makedirs(sd, exist_ok=True)
    with open(os.path.join(sd, 'daily_schema.md'), 'w', encoding='utf-8') as f:
        f.write('# 标准日线 Schema\n\n')
        f.write('| 字段 | 类型 | 必填 | 说明 |\n|---|---|---|---|\n')
        for fld, ty, req, desc in [
            ('symbol', 'string', 'Y', '标准代码 000001.SZ'),
            ('trade_date', 'date', 'Y', 'YYYY-MM-DD'),
            ('open', 'float', 'Y', '不复权开盘'),
            ('high', 'float', 'Y', ''),
            ('low', 'float', 'Y', ''),
            ('close', 'float', 'Y', ''),
            ('volume', 'float', 'Y', '成交量，标准单位=股'),
            ('amount', 'float', 'N', '成交额，元'),
            ('pre_close', 'float', 'N', '前收'),
            ('change_pct', 'float', 'N', '涨跌幅'),
            ('source', 'string', 'Y', '来源ID'),
            ('adjustment_type', 'enum', 'Y', 'none/forward/backward'),
            ('volume_unit', 'enum', 'Y', 'shares/lots'),
            ('data_status', 'enum', 'Y', '见状态定义'),
            ('ingest_time', 'datetime', 'Y', '入库时间'),
        ]:
            f.write('| %s | %s | %s | %s |\n' % (fld, ty, req, desc))
    with open(os.path.join(sd, 'minute_schema.md'), 'w', encoding='utf-8') as f:
        f.write('# 标准分钟线 Schema\n\n')
        f.write('| 字段 | 类型 | 必填 | 说明 |\n|---|---|---|---|\n')
        for fld, ty, req, desc in [
            ('symbol', 'string', 'Y', ''),
            ('trade_date', 'date', 'Y', ''),
            ('bar_time', 'string', 'Y', 'K线结束标签 HH:MM'),
            ('open', 'float', 'Y', ''),
            ('high', 'float', 'Y', ''),
            ('low', 'float', 'Y', ''),
            ('close', 'float', 'Y', ''),
            ('volume', 'float', 'Y', '股'),
            ('amount', 'float', 'N', '元'),
            ('source', 'string', 'Y', ''),
            ('adjustment_type', 'enum', 'Y', ''),
            ('volume_unit', 'enum', 'Y', ''),
            ('data_status', 'enum', 'Y', ''),
            ('ingest_time', 'datetime', 'Y', ''),
        ]:
            f.write('| %s | %s | %s | %s |\n' % (fld, ty, req, desc))
    with open(os.path.join(sd, 'auction_schema.md'), 'w', encoding='utf-8') as f:
        f.write('# 标准集合竞价 Schema（独立，不并入分钟线）\n\n')
        f.write('**硬规则**：\n\n')
        f.write('1. 竞价与09:30分钟K线必须分别保存\n')
        f.write('2. 不得用09:30分钟成交量替代完整竞价量\n')
        f.write('3. 不得假设09:30所有字段等于竞价字段\n\n')
        f.write('| 字段 | 类型 | 必填 | 说明 |\n|---|---|---|---|\n')
        for fld, ty, req, desc in [
            ('symbol', 'string', 'Y', ''),
            ('trade_date', 'date', 'Y', ''),
            ('auction_time', 'string', 'Y', '通常 09:25'),
            ('auction_open', 'float', 'Y', '竞价成交价'),
            ('auction_volume', 'float', 'N', '完整竞价量（股）'),
            ('auction_amount', 'float', 'N', '完整竞价额（元）'),
            ('source', 'string', 'Y', ''),
            ('data_status', 'enum', 'Y', ''),
        ]:
            f.write('| %s | %s | %s | %s |\n' % (fld, ty, req, desc))
    with open(os.path.join(sd, 'data_status.md'), 'w', encoding='utf-8') as f:
        f.write('# data_status 状态定义\n\n')
        f.write('| 状态 | 含义 |\n|---|---|\n')
        for k, v in [
            ('normal', '正常数据'),
            ('missing', '缺失数据'),
            ('suspended', '确认停牌'),
            ('out_of_coverage', '超出数据覆盖范围'),
            ('api_failed', '接口获取失败'),
            ('pending', '数据尚未同步'),
            ('invalid', '数据异常'),
            ('unverified', '无法验证'),
        ]:
            f.write('| %s | %s |\n' % (k, v))
        f.write('\n**硬规则：没有数据 ≠ 停牌。**\n')
    print('  schema_registry/: 4 个 Schema 文档')

    print('\n' + '=' * 80)
    print('交付物生成完成')
    print('=' * 80)
    for f in sorted(os.listdir(OUT)):
        p = os.path.join(OUT, f)
        if os.path.isfile(p):
            print('  %-28s %8.1f KB' % (f, os.path.getsize(p) / 1024))
        else:
            print('  %-28s <dir>' % f)


if __name__ == '__main__':
    main()
