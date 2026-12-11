# -*- coding: utf-8 -*-
r"""查漏补缺：通过 API 补全推荐股缺失的分钟行情

不修改两个原始行情仓库：
  * 数据写入 research/phase2e/future_ledger/_data_cache/
  * 只读调用外部 API

补全范围：7 只股票 × 2026-12-01 ~ 2026-12-11
"""
import os
import sys
import time
import json

WS = r'D:\DeepseekHarness\股票分析投资'
sys.path.insert(0, WS)
sys.path.insert(0, os.path.join(WS, '.pylibs'))
import pandas as pd

CACHE = os.path.join(WS, 'research', 'phase2e', 'future_ledger', '_data_cache')
os.makedirs(CACHE, exist_ok=True)

STOCKS = {
    '300353.SZ': '东土科技',
    '603496.SH': '恒为科技',
    '603583.SH': '捷昌驱动',
    '002086.SZ': '东方海洋',
    '002268.SZ': '电科网安',
    '002272.SZ': '川润股份',
    '002111.SZ': '新推荐(12-11)',
}

DATES = ['2026-12-01', '2026-12-02', '2026-12-03', '2026-12-04',
         '2026-12-05', '2026-12-07', '2026-12-08', '2026-12-09',
         '2026-12-10', '2026-12-11']


def main():
    import apiclient as ac

    print('=' * 76)
    print('查漏补缺：补全推荐股分钟行情')
    print('=' * 76)
    print('  目标目录: %s' % CACHE)

    # 已有的本地缓存（1min_推荐票）作为对照
    print('\n  步骤1：先扫描本地已有数据')
    local_dir = r'E:\A股数据\1min_推荐票'
    local_max = {}
    for code in STOCKS:
        p = os.path.join(local_dir, code + '.parquet')
        if os.path.exists(p):
            d = pd.read_parquet(p)
            col = 'trade_time' if 'trade_time' in d.columns else 'datetime'
            ds = pd.to_datetime(d[col]).dt.strftime('%Y%m%d')
            local_max[code] = ds.max()
            print('    %-13s 本地到 %s' % (code, local_max[code]))
        else:
            print('    %-13s 本地无文件' % code)

    print('\n  步骤2：调用 API 补全 12-01 ~ 12-11')
    manifest = []
    for code, name in STOCKS.items():
        print('\n  【%s %s】' % (code, name))
        frames = []
        for date in DATES:
            out_p = os.path.join(CACHE, '%s_%s.parquet'
                                 % (code.replace('.', '_'), date.replace('-', '')))
            if os.path.exists(out_p):
                d = pd.read_parquet(out_p)
                frames.append(d)
                print('    %s: 已有缓存 %d 行' % (date, len(d)))
                continue
            try:
                raw = ac.call('stk_mins', {
                    'ts_code': code, 'freq': '1min',
                    'start_date': date + ' 09:00:00',
                    'end_date': date + ' 15:30:00'})
                df = ac.to_df(raw)
            except Exception as e:
                print('    %s: 失败 %s' % (date, str(e)[:70]))
                manifest.append(dict(code=code, date=date, status='error',
                                     msg=str(e)[:200]))
                continue
            if df is None or len(df) == 0:
                print('    %s: 无数据（非交易日或未同步）' % date)
                manifest.append(dict(code=code, date=date, status='empty'))
                continue
            df['trade_time'] = pd.to_datetime(df['trade_time'])
            for c in ('open', 'high', 'low', 'close', 'vol', 'amount'):
                if c in df.columns:
                    df[c] = pd.to_numeric(df[c], errors='coerce')
            cols = [c for c in ['ts_code', 'trade_time', 'open', 'high',
                                'low', 'close', 'vol', 'amount']
                    if c in df.columns]
            df = df[cols]
            df.to_parquet(out_p, index=False)
            frames.append(df)
            manifest.append(dict(code=code, date=date, status='ok',
                                 rows=len(df)))
            print('    %s: 拉取 %d 行 -> 已缓存' % (date, len(df)))
        if frames:
            allf = pd.concat(frames, ignore_index=True).sort_values('trade_time')
            allf.to_parquet(os.path.join(CACHE, '%s_ALL.parquet'
                                         % code.replace('.', '_')),
                            index=False)

    # manifest
    mp = os.path.join(CACHE, '_fetch_manifest.json')
    with open(mp, 'w', encoding='utf-8') as f:
        json.dump(dict(
            fetched_at='2026-12-11T13:30:00+08:00',
            source='quantdata888 API (stk_mins 1min)',
            note='只读调用外部API，数据写入本目录，不修改原始行情仓库',
            stocks=STOCKS, dates=DATES, results=manifest), f,
            ensure_ascii=False, indent=1)
    print('\n  manifest: %s' % mp)

    # 汇总
    print('\n' + '=' * 76)
    print('补全结果汇总')
    print('=' * 76)
    ok = [m for m in manifest if m['status'] == 'ok']
    emp = [m for m in manifest if m['status'] == 'empty']
    err = [m for m in manifest if m['status'] == 'error']
    print('  成功拉取: %d 组' % len(ok))
    print('  无数据  : %d 组' % len(emp))
    print('  错误    : %d 组' % len(err))
    if emp:
        print('\n  无数据的（股票, 日期）:')
        for m in emp:
            print('    %s %s' % (m['code'], m['date']))
    if err:
        print('\n  错误的:')
        for m in err:
            print('    %s %s %s' % (m['code'], m['date'], m['msg'][:60]))

    # 每只股票的交易日覆盖
    print('\n  每只股票已覆盖的交易日:')
    for code in STOCKS:
        allp = os.path.join(CACHE, '%s_ALL.parquet' % code.replace('.', '_'))
        if not os.path.exists(allp):
            print('    %-13s 无数据' % code)
            continue
        d = pd.read_parquet(allp)
        ds = sorted(set(pd.to_datetime(d['trade_time']).dt.strftime('%Y%m%d')))
        print('    %-13s %d 天: %s' % (code, len(ds), ds))


if __name__ == '__main__':
    main()
