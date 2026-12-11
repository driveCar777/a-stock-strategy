# -*- coding: utf-8 -*-
r"""真实增量下载实现：分钟线 + 竞价（日线无API权限）

集成进 daily_data_updater：
  * download_minute(code, start, end)  -> staging parquet
  * download_auction(trade_date, kind) -> staging parquet
  * 校验 -> 事务写入 DB
  * 幂等（主键 upsert）
"""
import os
import sys
import json
import time
import sqlite3
import datetime

ROOT = r'D:\DeepseekHarness\股票分析投资'
sys.path.insert(0, ROOT)
DB = os.path.join(ROOT, 'stock_strategy', 'data', 'stock.db')
STAGING = r'E:\A股量化数据仓库\03_标准化数据\staging\daily_updater'
os.makedirs(STAGING, exist_ok=True)

# 确保 pyarrow 可用（项目依赖在 .pylibs）
for _p in (os.path.join(ROOT, '.pylibs'), r'C:\Users\Phoenix\.pylibs'):
    if os.path.isdir(_p) and _p not in sys.path:
        sys.path.insert(0, _p)


def now():
    return datetime.datetime.now().strftime('%Y-%m-%d %H:%M:%S')


def _api():
    import apiclient as ac
    return ac


# ============================================================
# 分钟线
# ============================================================
def download_minute(codes, trade_date, freq='1min'):
    """下载指定股票指定日分钟线 -> staging

    返回 dict(ok, rows, staging_path, errors)
    """
    ac = _api()
    d8 = trade_date.replace('-', '')
    all_rows = []
    errors = []
    for code in codes:
        try:
            r = ac.call('stk_mins', {
                'ts_code': code, 'freq': freq,
                'start_date': trade_date + ' 09:00:00',
                'end_date': trade_date + ' 15:30:00'})
            if not isinstance(r, dict) or not r.get('fields'):
                errors.append('%s: empty_response' % code)
                continue
            fields = r['fields']
            items = r.get('items') or []
            if not items:
                errors.append('%s: no_items' % code)
                continue
            for it in items:
                row = dict(zip(fields, it))
                tt = str(row.get('trade_time'))
                all_rows.append(dict(
                    ts_code=row.get('ts_code'), freq='1min',
                    trade_time=tt, trade_date=tt[:10],
                    open=row.get('open'), high=row.get('high'),
                    low=row.get('low'), close=row.get('close'),
                    vol=row.get('vol'), amount=row.get('amount'),
                    source='api_stk_mins', fetched_at=now()))
        except PermissionError as e:
            errors.append('%s: permission %s' % (code, str(e)[:60]))
        except Exception as e:
            errors.append('%s: %s' % (code, str(e)[:80]))
    if not all_rows:
        return dict(ok=False, rows=0, errors=errors, staging_path=None)
    import pandas as pd
    df = pd.DataFrame(all_rows).sort_values(
        ['ts_code', 'trade_time']).reset_index(drop=True)
    p = os.path.join(STAGING, 'minute_%s_%s.parquet'
                     % (d8, str(int(time.time()))))
    df.to_parquet(p, index=False)
    return dict(ok=True, rows=len(df), staging_path=p, errors=errors,
                codes=len(codes), df=df)


def validate_minute(df, trade_date):
    """独立校验：241根/股、主键唯一、OHLC关系、时间范围"""
    checks = []
    def ck(n, ok, det=''):
        checks.append(dict(check=n, result='PASS' if ok else 'FAIL',
                           detail=det))
    EXPECT = 241
    cnt = df.groupby('ts_code').size()
    ck('每股票241根', bool((cnt == EXPECT).all()),
       'min=%d max=%d' % (cnt.min(), cnt.max()) if len(cnt) else 'n/a')
    ck('主键唯一', df.duplicated(['ts_code', 'trade_time']).sum() == 0,
       'dup=%d' % int(df.duplicated(['ts_code', 'trade_time']).sum()))
    ck('OHLC关系', bool((df['high'] >= df[['open', 'close']].max(axis=1) - 1e-9).all()
                        and (df['low'] <= df[['open', 'close']].min(axis=1) + 1e-9).all()))
    hm = df['trade_time'].str[11:16]
    ck('时间范围09:30~15:00', hm.min() == '09:30' and hm.max() == '15:00',
       '%s~%s' % (hm.min(), hm.max()))
    ck('日期一致', bool((df['trade_date'] == trade_date).all()))
    ck('价格为正', bool((df['close'] > 0).all()))
    ck('成交量非负', bool((df['vol'] >= 0).all()))
    nf = sum(1 for x in checks if x['result'] == 'FAIL')
    return dict(checks=checks, pass_n=len(checks) - nf, fail_n=nf,
                ok=nf == 0)


def write_minute_db(df):
    """事务写入 minute_bars（幂等 upsert）"""
    c = sqlite3.connect(DB, timeout=60)
    n_new = n_upd = 0
    try:
        c.execute('BEGIN')
        for _, r in df.iterrows():
            cur = c.execute("""SELECT COUNT(*) FROM minute_bars
                WHERE ts_code=? AND freq=? AND trade_time=?""",
                (r['ts_code'], '1min', r['trade_time'])).fetchone()[0]
            c.execute("""INSERT OR REPLACE INTO minute_bars(
                ts_code, freq, trade_time, trade_date, open, high, low,
                close, vol, amount, source, fetched_at)
                VALUES (?,?,?,?,?,?,?,?,?,?,?,?)""", (
                r['ts_code'], '1min', r['trade_time'], r['trade_date'],
                r['open'], r['high'], r['low'], r['close'], r['vol'],
                r['amount'], r['source'], r['fetched_at']))
            if cur:
                n_upd += 1
            else:
                n_new += 1
        c.commit()
    except Exception:
        c.rollback()
        raise
    finally:
        c.close()
    return dict(inserted=n_new, replaced=n_upd)


# ============================================================
# 竞价
# ============================================================
AUCTION_SPECS = {
    'detail': dict(api='stk_auction', table='auction_data',
                   auction_type='detail',
                   fields=['ts_code', 'trade_date', 'vol', 'price', 'amount',
                           'pre_close', 'turnover_rate', 'volume_ratio',
                           'float_share']),
    'open': dict(api='stk_auction_o', table='auction_data',
                 auction_type='oc',
                 fields=['ts_code', 'trade_date', 'close', 'open', 'high',
                         'low', 'vol', 'amount', 'vwap']),
}


def download_auction(trade_date, kind='detail'):
    """下载全部竞价数据 -> staging"""
    ac = _api()
    spec = AUCTION_SPECS[kind]
    d8 = trade_date.replace('-', '')
    try:
        r = ac.call(spec['api'], {'trade_date': d8})
    except PermissionError as e:
        return dict(ok=False, rows=0, error='permission: %s' % str(e)[:80])
    except Exception as e:
        return dict(ok=False, rows=0, error=str(e)[:120])
    if not isinstance(r, dict) or not r.get('fields'):
        return dict(ok=False, rows=0, error='empty_response')
    fields = r['fields']
    items = r.get('items') or []
    if not items:
        return dict(ok=False, rows=0, error='no_items')
    import pandas as pd
    df = pd.DataFrame(items, columns=fields)
    df['source'] = spec['api']
    df['fetched_at'] = now()
    p = os.path.join(STAGING, 'auction_%s_%s_%s.parquet'
                     % (kind, d8, str(int(time.time()))))
    df.to_parquet(p, index=False)
    return dict(ok=True, rows=len(df), staging_path=p, df=df,
                fields=fields)


def write_auction_db(df, kind='detail'):
    """事务写入 auction_data（幂等）"""
    spec = AUCTION_SPECS[kind]
    c = sqlite3.connect(DB, timeout=60)
    n_new = n_upd = 0
    try:
        c.execute('BEGIN')
        for _, r in df.iterrows():
            d = str(r.get('trade_date'))
            if len(d) == 8:
                d = '%s-%s-%s' % (d[:4], d[4:6], d[6:])
            exists = c.execute("""SELECT COUNT(*) FROM auction_data
                WHERE ts_code=? AND trade_date=? AND auction_type=?""",
                (r['ts_code'], d, spec['auction_type'])).fetchone()[0]
            c.execute("""INSERT OR REPLACE INTO auction_data(
                ts_code, trade_date, auction_type, open, high, low, close,
                vol, amount, vwap, pre_close, turnover_rate, volume_ratio,
                float_share, source, fetched_at)
                VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)""", (
                r['ts_code'], d, spec['auction_type'],
                r.get('open'), r.get('high'), r.get('low'), r.get('close'),
                r.get('vol'), r.get('amount'), r.get('vwap'),
                r.get('pre_close'), r.get('turnover_rate'),
                r.get('volume_ratio'), r.get('float_share'),
                spec['api'], now()))
            if exists:
                n_upd += 1
            else:
                n_new += 1
        c.commit()
    except Exception:
        c.rollback()
        raise
    finally:
        c.close()
    return dict(inserted=n_new, replaced=n_upd)


if __name__ == '__main__':
    print('模块：真实增量下载（分钟线 + 竞价）')
    print('日线：无 API 权限（daily/stk_daily/pro_bar 均 api not purchased）')


def classify_auction_nulls(df):
    """区分空价格的真实原因（停牌/无竞价），不当作错误"""
    import pandas as pd
    n = len(df)
    if 'price' in df.columns:
        null_px = df['price'].isna()
    else:
        null_px = pd.Series([False] * n, index=df.index)
    if 'vol' in df.columns:
        zero_vol = (pd.to_numeric(df['vol'], errors='coerce').fillna(0) == 0)
    else:
        zero_vol = pd.Series([False] * n, index=df.index)
    suspended = int((null_px & zero_vol).sum())
    invalid = int((null_px & ~zero_vol).sum())
    return dict(total=n, null_price=int(null_px.sum()),
                suspended_like=suspended, invalid=invalid,
                valid=int((~null_px).sum()),
                note='空价格+零量=疑似停牌/无竞价（保持NULL不补造）；'
                     '空价格但有量=异常需复核')
