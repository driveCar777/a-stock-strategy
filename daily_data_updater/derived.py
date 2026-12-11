# -*- coding: utf-8 -*-
r"""derived_daily：由分钟线聚合日线（方案B）

严格：
  * 只用真实分钟数据聚合，不补造
  * 明确标记 source='derived_1min'，adjustment_type='none'
  * 停牌/无分钟数据的日子不生成行
  * 用 BDP_Daily_None 重叠期交叉验证精度
"""
import os
import sys
import io
import zipfile
import datetime

ROOT = r'D:\DeepseekHarness\股票分析投资'
for _p in (ROOT, os.path.join(ROOT, '.pylibs'), r'C:\Users\Phoenix\.pylibs'):
    if _p not in sys.path:
        sys.path.insert(0, _p)
import pandas as pd

MIN_DIR = r'E:\A股数据\1min_全市场'
BDP_NONE = r'E:\A股量化数据仓库\01_原始数据\百度网盘_2000-26.4\股票更新至4.30\每只股票一个文件\不复权.zip'


def load_minute(code):
    p = os.path.join(MIN_DIR, '%s.parquet' % code)
    if not os.path.exists(p):
        return None
    return pd.read_parquet(p)


def aggregate_daily(df, code):
    """241根分钟 -> 日线 OHLCV

    规则：
      open  = 09:30 bar 的 open
      high  = 当日所有 bar high 的最大
      low   = 当日所有 bar low 的最小
      close = 15:00 bar 的 close
      volume= 所有 bar vol 之和
      amount= 所有 bar amount 之和
      bar_count = 当日 bar 数（完整性指标）
    """
    if df is None or not len(df):
        return pd.DataFrame()
    d = df.copy()
    d['trade_time'] = pd.to_datetime(d['trade_time'].astype(str))
    d['trade_date'] = d['trade_time'].dt.strftime('%Y-%m-%d')
    d['hm'] = d['trade_time'].dt.strftime('%H:%M')
    rows = []
    for day, g in d.groupby('trade_date'):
        g = g.sort_values('hm')
        first = g.iloc[0]
        last = g.iloc[-1]
        rows.append(dict(
            trade_date=day, code=code, name=None,
            open=float(first['open']),
            high=float(g['high'].max()),
            low=float(g['low'].min()),
            close=float(last['close']),
            pre_close=None,
            volume=float(g['vol'].sum()),
            amount=float(g['amount'].sum()),
            adj_factor=None,
            adjustment_type='none',
            source_id='derived_1min',
            source_file='1min_全市场/%s.parquet' % code,
            data_status='normal',
            quality_flags='derived_from_1min;bar_count=%d' % len(g),
            bar_count=len(g),
            first_bar=first['hm'], last_bar=last['hm']))
    return pd.DataFrame(rows)


def read_bdp_none(code6):
    """读 BDP_Daily_None 复权口径为 none 的官方日线（校验用）"""
    with zipfile.ZipFile(BDP_NONE) as z:
        cand = [n for n in z.namelist()
                if os.path.basename(n).startswith(code6)
                and n.endswith('.csv')]
        if not cand:
            return None
        raw = z.read(cand[0])
    for enc in ('utf-8-sig', 'gbk'):
        try:
            df = pd.read_csv(io.BytesIO(raw), encoding=enc)
            break
        except Exception:
            continue
    df['trade_date'] = pd.to_datetime(df['日期'].astype(str),
                                      errors='coerce').dt.strftime('%Y-%m-%d')
    return df


def validate_against_official(derived, code6):
    """用官方日线校验 derived 的精度（重叠期）"""
    off = read_bdp_none(code6)
    if off is None or derived is None or not len(derived):
        return dict(ok=False, error='no_data')
    off = off.set_index('trade_date')
    checks = []
    detail = []
    for _, r in derived.iterrows():
        d = r['trade_date']
        if d not in off.index:
            continue
        o = off.loc[d]
        if isinstance(o, pd.DataFrame):
            o = o.iloc[0]
        try:
            rec = dict(trade_date=d,
                       close_diff=abs(float(r['close']) - float(o['收盘价'])),
                       open_diff=abs(float(r['open']) - float(o['开盘价'])),
                       high_diff=abs(float(r['high']) - float(o['最高价'])),
                       low_diff=abs(float(r['low']) - float(o['最低价'])),
                       vol_rel=(abs(float(r['volume']) /
                                    float(o['成交量（股）']) - 1)
                                if float(o['成交量（股）']) else None),
                       bars=int(r['bar_count']))
            detail.append(rec)
        except Exception:
            continue
    if not detail:
        return dict(ok=False, error='no_overlap')
    df = pd.DataFrame(detail)
    res = dict(ok=True, n=len(df),
               close_max=float(df['close_diff'].max()),
               open_max=float(df['open_diff'].max()),
               high_max=float(df['high_diff'].max()),
               low_max=float(df['low_diff'].max()),
               vol_rel_max=float(df['vol_rel'].max())
               if df['vol_rel'].notna().any() else None,
               bars_min=int(df['bars'].min()),
               bars_max=int(df['bars'].max()),
               price_match=bool(float(df['close_diff'].max()) < 1e-6),
               detail=detail[:5])
    return res


if __name__ == '__main__':
    print('=' * 78)
    print('derived_daily：分钟聚合 + 官方日线交叉验证')
    print('=' * 78)
    for code6 in ['000001', '300353', '002111']:
        code = code6 + ('.SH' if code6.startswith('6') else '.SZ')
        m = load_minute(code)
        if m is None:
            print('\n  %s: 无分钟数据' % code)
            continue
        dd = aggregate_daily(m, code)
        print('\n  %s: 分钟 %d 行 -> 日线 %d 行 (%s ~ %s)'
              % (code, len(m), len(dd),
                 dd['trade_date'].min() if len(dd) else '-',
                 dd['trade_date'].max() if len(dd) else '-'))
        v = validate_against_official(dd, code6)
        if v['ok']:
            print('    交叉验证 n=%d  bar数=%d~%d'
                  % (v['n'], v['bars_min'], v['bars_max']))
            print('    close最大差 %.6f  open最大差 %.6f'
                  % (v['close_max'], v['open_max']))
            print('    high最大差  %.6f  low最大差  %.6f'
                  % (v['high_max'], v['low_max']))
            print('    volume最大相对差 %.3e' % (v['vol_rel_max'] or 0))
            print('    价格完全一致: %s'
                  % ('✅ 是' if v['price_match'] else '❌ 否'))
        else:
            print('    验证失败: %s' % v.get('error'))
