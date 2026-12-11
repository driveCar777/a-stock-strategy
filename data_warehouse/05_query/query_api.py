# -*- coding: utf-8 -*-
r"""C2-4：统一查询接口 + DuckDB 验证 + 一致性核对

接口：
  get_daily(code, start, end, adjustment_type)
  get_intraday_snapshots(code, trade_date)
  get_data_status(code, trade_date)
E盘未连接时抛错，禁止静默回退。
"""
import os
import sys
import glob

PILOT = r'E:\A股量化数据仓库\03_标准化数据\stage_c_pilot'
sys.path.insert(0, r'D:\DeepseekHarness\股票分析投资')
sys.path.insert(0, r'D:\DeepseekHarness\股票分析投资\.pylibs')
sys.path.insert(0, r'C:\Users\Phoenix\.pylibs')
import pandas as pd


class DataAccessError(Exception):
    pass


class MountError(DataAccessError):
    pass


def _require_mount():
    if not os.path.exists('E:\\'):
        raise MountError('E盘未连接，禁止静默回退到D盘或其他位置')
    if not os.path.exists(PILOT):
        raise DataAccessError('标准化试点目录不存在: %s' % PILOT)


def _daily_path(year=2025):
    return os.path.join(PILOT, 'daily', 'trade_year=%d' % year,
                        'pilot_daily.parquet')


def _snap_path(year=2025):
    return os.path.join(PILOT, 'intraday_snapshot', 'trade_year=%d' % year,
                        'pilot_intraday.parquet')


def get_daily(code, start_date, end_date, adjustment_type=None,
              source_id=None, include_out_of_coverage=True):
    """日线查询

    返回 dict(data=DataFrame, meta={...})
    """
    _require_mount()
    p = _daily_path(int(start_date[:4]))
    if not os.path.exists(p):
        raise DataAccessError('无该年份标准化日线: %s' % p)
    df = pd.read_parquet(p)
    m = (df['code'] == code) & \
        (df['trade_date'] >= start_date) & (df['trade_date'] <= end_date)
    if adjustment_type is not None:
        m &= (df['adjustment_type'] == adjustment_type)
    if source_id is not None:
        m &= (df['source_id'] == source_id)
    if not include_out_of_coverage:
        m &= (df['data_status'] != 'out_of_coverage')
    out = df[m].copy()
    return dict(
        data=out,
        meta=dict(
            code=code, start=start_date, end=end_date,
            rows=len(out),
            sources=sorted(out['source_id'].unique().tolist()),
            adjustments=sorted(out['adjustment_type'].unique().tolist()),
            status=sorted(out['data_status'].unique().tolist()),
            coverage=dict(
                normal=int((out['data_status'] == 'normal').sum()),
                out_of_coverage=int((out['data_status'] == 'out_of_coverage').sum()),
            ),
            volume_unit='股', amount_unit='元',
            warning=('含 out_of_coverage 行，价格字段为 NULL'
                     if (out['data_status'] == 'out_of_coverage').any()
                     else ''),
        ))


def get_intraday_snapshots(code, trade_date, source_id=None,
                           semantic_only=False):
    _require_mount()
    p = _snap_path(int(trade_date[:4]))
    if not os.path.exists(p):
        raise DataAccessError('无该年份标准化快照: %s' % p)
    df = pd.read_parquet(p)
    m = (df['code'] == code) & (df['trade_date'] == trade_date)
    if source_id is not None:
        m &= (df['source_id'] == source_id)
    if semantic_only:
        m &= (df['semantic_status'] != 'pending')
    out = df[m].copy()
    return dict(data=out, meta=dict(
        code=code, trade_date=trade_date, rows=len(out),
        sources=sorted(out['source_id'].unique().tolist()),
        semantic_status=sorted(out['semantic_status'].unique().tolist()),
        columns_note='长表: field_name/field_value，未确认语义的保持pending'))


def get_data_status(code, trade_date):
    _require_mount()
    p = _daily_path(int(trade_date[:4]))
    if os.path.exists(p):
        df = pd.read_parquet(p)
    else:
        df = pd.DataFrame(columns=['code', 'trade_date', 'source_id',
                                   'data_status', 'quality_flags'])
    out = []
    for sid in ('BDP_Daily_None', 'BDP_1d_price', 'SRC012', 'SRC013'):
        sub = df[(df['code'] == code) & (df['trade_date'] == trade_date) &
                 (df['source_id'] == sid)]
        out.append(dict(source_id=sid,
                        data_status=(sub['data_status'].iloc[0]
                                     if len(sub) else 'missing'),
                        quality_flags=(sub['quality_flags'].iloc[0]
                                       if len(sub) else '')))
    return dict(code=code, trade_date=trade_date, sources=out)


def duckdb_check():
    """DuckDB 验证（若可用）"""
    try:
        import duckdb
    except Exception as e:
        print('  ⚠️ duckdb 不可用: %s' % str(e)[:60])
        return None
    con = duckdb.connect()
    p1 = _daily_path(2025).replace('\\', '/')
    p2 = _snap_path(2025).replace('\\', '/')
    print('\n[DuckDB] 直接查询 parquet')
    r = con.execute("""
        SELECT source_id, adjustment_type, data_status, COUNT(*) n
        FROM read_parquet('%s')
        GROUP BY 1,2,3 ORDER BY 1,2,3
    """ % p1).fetchdf()
    print(r.to_string(index=False))
    r2 = con.execute("""
        SELECT field_name, semantic_status, COUNT(*) n
        FROM read_parquet('%s')
        GROUP BY 1,2 ORDER BY 1,2 LIMIT 12
    """ % p2).fetchdf()
    print('\n  快照语义分布:')
    print(r2.to_string(index=False))
    # 缺失检查
    r3 = con.execute("""
        SELECT source_id,
               SUM(CASE WHEN close IS NULL THEN 1 ELSE 0 END) null_close,
               SUM(CASE WHEN volume IS NULL THEN 1 ELSE 0 END) null_vol,
               COUNT(*) n
        FROM read_parquet('%s') GROUP BY 1 ORDER BY 1
    """ % p1).fetchdf()
    print('\n  缺失值统计:')
    print(r3.to_string(index=False))
    con.close()
    return True


def main():
    print('=' * 80)
    print('C2-4：统一查询接口 + DuckDB 验证')
    print('=' * 80)

    print('\n[1] E盘挂载检查')
    try:
        _require_mount()
        print('  ✅ E盘已连接，标准化目录存在')
    except MountError as e:
        print('  ❌ %s' % e)
        return 1

    print('\n[2] get_daily 测试')
    r = get_daily('300353.SZ', '2025-12-01', '2025-12-10',
                  source_id='BDP_Daily_None')
    print('  行数 %d  源 %s  复权 %s' % (r['meta']['rows'],
                                        r['meta']['sources'],
                                        r['meta']['adjustments']))
    print(r['data'][['trade_date', 'code', 'open', 'close', 'volume',
                     'amount', 'data_status']].to_string(index=False))

    print('\n[3] 多源对比（同股同日）')
    r2 = get_daily('000001.SZ', '2025-12-01', '2025-12-01')
    print(r2['data'][['source_id', 'trade_date', 'open', 'close',
                      'volume', 'amount', 'adjustment_type',
                      'data_status']].to_string(index=False))

    print('\n[4] get_intraday_snapshots 测试')
    r3 = get_intraday_snapshots('000001.SZ', '2025-12-01',
                                semantic_only=True)
    print('  语义已确认字段 %d 条' % r3['meta']['rows'])
    print(r3['data'][['field_name', 'field_value', 'source_id',
                      'semantic_status']].head(12).to_string(index=False))

    print('\n[5] get_data_status 测试')
    st = get_data_status('000001.SZ', '2025-12-01')
    for s in st['sources']:
        print('  %-16s %s' % (s['source_id'], s['data_status']))
    print('\n  2026-12-01（无覆盖）:')
    st2 = get_data_status('000001.SZ', '2026-12-01')
    for s in st2['sources']:
        print('  %-16s %s' % (s['source_id'], s['data_status']))

    print('\n[6] 复权口径过滤测试')
    r4 = get_daily('000001.SZ', '2025-12-01', '2025-12-10',
                   adjustment_type='none')
    print('  adjustment_type=none: %d 行, 源=%s'
          % (r4['meta']['rows'], r4['meta']['sources']))
    r5 = get_daily('000001.SZ', '2025-12-01', '2025-12-10',
                   adjustment_type='unknown')
    print('  adjustment_type=unknown: %d 行, 源=%s'
          % (r5['meta']['rows'], r5['meta']['sources']))

    duckdb_check()

    print('\n' + '=' * 80)
    print('接口测试完成')
    print('=' * 80)
    return 0


if __name__ == '__main__':
    sys.exit(main())
