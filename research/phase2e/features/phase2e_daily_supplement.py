# -*- coding: utf-8 -*-
r"""phase2e 阶段1：补建 2026 下半年日线（从分钟聚合）

背景：仓库日线止于 2026-04-24，但推荐样本延至 2026-12-01。
      2026-04-25 ~ 2026-12-04 的日线必须从分钟数据聚合。

限制（必须在报告中声明）：
  - is_st / industry / float_mv：从 2026-04-24 最后一条日线前向填充（静态代理）
  - is_limit_up：由涨幅 + 涨跌停比例推导
  - turnover：由 流通股本 = float_mv/收盘价 推导
  - vol_ratio：无法可靠计算，置空
"""
import os
import sys

WS = r'D:\DeepseekHarness\股票分析投资'
sys.path.insert(0, WS)
sys.path.insert(0, os.path.join(WS, '.pylibs'))
sys.path.insert(0, r'C:\Users\Phoenix\.pylibs')
sys.path.insert(0, os.path.join(WS, 'research', 'phase2d'))
import pandas as pd
import numpy as np

from phase2d_02_execution_delay import load_year_stock

OUT = os.path.join(WS, 'research', 'phase2e', 'outputs')
DAILY = os.path.join(OUT, 'daily_cache.parquet')
LEDGER = os.path.join(WS, 'research', 'phase2d', 'history_ledger')

WAREHOUSE_END = '20260424'
SUPP_START = '20260425'


def limit_ratio_of(code, is_st):
    c = str(code).zfill(6)
    if is_st:
        return 0.05
    if c.startswith(('300', '301', '688')):
        return 0.20
    if c.startswith(('8', '4')):
        return 0.30
    return 0.10


def main():
    print('=' * 80)
    print('补建 2026 下半年日线')
    print('=' * 80)

    m = pd.read_csv(os.path.join(LEDGER, 'recommendation_market_mapping.csv'),
                    encoding='utf-8-sig', dtype=str)
    prim = m[(m['is_primary_trade'] == 'True') & (m['mapping_status'] == 'ok')]
    d8s = prim['target_trade_date'].str.replace('-', '')
    need = prim[d8s > WAREHOUSE_END]
    codes = sorted(set(need['stock_code']))
    print('  需要补建: %d 条 / %d 只股票' % (len(need), len(codes)))

    d = pd.read_parquet(DAILY)
    d['date'] = d['date'].astype(str)
    # 每只股票最后一条仓库日线（用于静态字段代理）
    last_known = {}
    for c, g in d[d['date'] <= WAREHOUSE_END].groupby('code'):
        last_known[c] = g.sort_values('date').iloc[-1]

    rows = []
    miss = []
    for i, c in enumerate(codes):
        yr = load_year_stock(c, 2026)
        if not yr:
            miss.append(c)
            continue
        # 合并全部日期
        rec = []
        for d8, bars in yr.items():
            if d8 <= WAREHOUSE_END or d8 > '20261231':
                continue
            bars = bars.sort_values('hour_min')
            o = float(bars.iloc[0]['open'])
            cl = float(bars.iloc[-1]['close'])
            hi = float(bars['high'].astype(float).max())
            lo = float(bars['low'].astype(float).min())
            # 2026 生产 parquet 的 vol 单位已是「股」（已审计确认），不再 ×100
            vol_shares = float(bars['vol'].astype(float).sum())
            amt = float(bars['amount'].astype(float).sum())      # 元
            rec.append(dict(code=c, date=d8, open=o, high=hi, low=lo, close=cl,
                            vol=vol_shares, amount=amt))
        if not rec:
            miss.append(c)
            continue
        df = pd.DataFrame(rec).sort_values('date').reset_index(drop=True)
        df['prev_close'] = df['close'].shift(1)
        lk = last_known.get(c)
        is_st = bool(lk is not None and str(lk['is_st']).strip() == '是')
        ind = lk['industry'] if lk is not None else ''
        fmv = float(lk['float_mv']) if (lk is not None and lk['float_mv']) else None
        float_shares = (fmv / lk['close']) if (fmv and lk['close']) else None
        lr = limit_ratio_of(c, is_st)

        for _, x in df.iterrows():
            pc = x['prev_close']
            if pc is None or pd.isna(pc):
                # 首日：用仓库最后收盘
                pc = lk['close'] if lk is not None else None
            pct = (x['close'] / pc - 1) if pc else None
            lim_px = round(pc * (1 + lr) + 1e-9, 2) if pc else None
            rows.append(dict(
                code=c, date=x['date'],
                open=x['open'], high=x['high'], low=x['low'], close=x['close'],
                prev_close=pc,
                vol=x['vol'], amount=x['amount'],
                is_st='是' if is_st else '否',
                vol_ratio=None,
                is_limit_up='是' if (lim_px and x['close'] >= lim_px - 0.01) else '否',
                industry=ind,
                turnover=(x['vol'] / float_shares * 100) if float_shares else None,
                pct=pct * 100 if pct is not None else None,
                amp=((x['high'] - x['low']) / pc * 100) if pc else None,
                pct3=None, pct6=None, pct10=None, pct25=None,
                float_mv=fmv,
                ma5=None, ma10=None, ma20=None,
                source='minute_agg',
            ))
        if (i + 1) % 20 == 0:
            print('  进度 %d/%d' % (i + 1, len(codes)), flush=True)

    if miss:
        print('  分钟数据缺失: %s' % miss)

    sup = pd.DataFrame(rows)
    print('  补建行数: %d' % len(sup))
    if len(sup):
        print('  日期范围: %s ~ %s' % (sup['date'].min(), sup['date'].max()))
        # 计算派生 pctN 和 MA
        out = []
        for c, g in sup.groupby('code'):
            g = g.sort_values('date').reset_index(drop=True)
            cl = g['close'].astype(float)
            for i in range(len(g)):
                r = g.iloc[i].to_dict()
                for N in (3, 6, 10, 25):
                    if i >= N:
                        r['pct%d' % N] = (cl[i] / cl[i - N] - 1) * 100
                for N in (5, 10, 20):
                    if i >= N - 1:
                        r['ma%d' % N] = float(cl[i - N + 1:i + 1].mean())
                out.append(r)
        sup = pd.DataFrame(out)

    # 合并
    d['source'] = 'warehouse_daily'
    merged = pd.concat([d, sup], ignore_index=True)
    merged = merged.drop_duplicates(subset=['code', 'date'], keep='first')
    merged = merged.sort_values(['code', 'date']).reset_index(drop=True)
    merged.to_parquet(DAILY, index=False)
    print('  合并后: %d 行 / %d 只 / %s~%s'
          % (len(merged), merged['code'].nunique(),
             merged['date'].min(), merged['date'].max()))
    print('  已保存: %s (%.1f MB)' % (DAILY, os.path.getsize(DAILY) / 1024**2))


if __name__ == '__main__':
    main()
