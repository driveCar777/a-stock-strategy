# -*- coding: utf-8 -*-
r"""任务2：补齐 55 只推荐股票日线缺口

方法：stk_mins 分块拉取分钟（8000行上限≈33交易日/次）-> 聚合日线 -> 入库
来源标记：derived_from_api_mins（区别于本地 derived_1min）
"""
import os
import sys
import json
import time
import sqlite3
import datetime

ROOT = r'D:\DeepseekHarness\股票分析投资'
os.chdir(ROOT)
for _p in (ROOT, os.path.join(ROOT, '.pylibs'), r'C:\Users\Phoenix\.pylibs'):
    if _p not in sys.path:
        sys.path.insert(0, _p)
import pandas as pd
import apiclient as ac

DB = r'stock_strategy\data\stock.db'
OUT = r'runtime'
os.makedirs(OUT, exist_ok=True)
CHUNK_DAYS = 30      # 每块自然日数（<=33交易日，避免8000行封顶）
MAX_ROWS = 8000


def get_calendar():
    """从已有分钟/日线数据推交易日历"""
    c = sqlite3.connect(DB, timeout=60)
    days = set()
    for t, col in [('daily_bars', 'trade_date'), ('minute_bars', 'trade_date')]:
        try:
            days |= set(str(r[0]) for r in c.execute(
                'SELECT DISTINCT %s FROM %s' % (col, t)))
        except Exception:
            pass
    c.close()
    return sorted(days)


def months_between(start, end):
    """生成按 CHUNK_DAYS 切的区间"""
    s = datetime.date.fromisoformat(start)
    e = datetime.date.fromisoformat(end)
    out = []
    cur = s
    while cur <= e:
        nxt = min(cur + datetime.timedelta(days=CHUNK_DAYS - 1), e)
        out.append((cur.isoformat(), nxt.isoformat()))
        cur = nxt + datetime.timedelta(days=1)
    return out


def fetch_minutes_chunked(code, start, end):
    """分块拉取分钟，返回 DataFrame"""
    frames = []
    for (a, b) in months_between(start, end):
        try:
            r = ac.call('stk_mins', {
                'ts_code': code, 'freq': '1min',
                'start_date': a + ' 09:00:00',
                'end_date': b + ' 15:30:00'})
            items = r.get('items') or []
            if items:
                frames.append(pd.DataFrame(items, columns=r['fields']))
        except Exception as e:
            return None, str(e)[:100]
    if not frames:
        return pd.DataFrame(), None
    df = pd.concat(frames, ignore_index=True)
    df = df.drop_duplicates(subset=['trade_time']).sort_values('trade_time')
    return df, None


def aggregate(df, code):
    if df is None or not len(df):
        return pd.DataFrame()
    d = df.copy()
    d['trade_time'] = pd.to_datetime(d['trade_time'].astype(str))
    d['d'] = d['trade_time'].dt.strftime('%Y-%m-%d')
    rows = []
    for day, g in d.groupby('d'):
        g = g.sort_values('trade_time')
        rows.append(dict(
            trade_date=day, ts_code=code,
            open=float(g.iloc[0]['open']),
            high=float(g['high'].max()),
            low=float(g['low'].min()),
            close=float(g.iloc[-1]['close']),
            vol=float(g['vol'].sum()),
            amount=float(g['amount'].sum()),
            bar_count=len(g)))
    return pd.DataFrame(rows)


def main():
    print('=' * 78)
    print('任务2：补齐 55 只推荐股票日线缺口')
    print('=' * 78)

    c = sqlite3.connect(DB, timeout=60)
    c.row_factory = sqlite3.Row
    # 找出 source_unavailable 的推荐股票
    rows = c.execute("""SELECT ts_code FROM backfill_queue
        WHERE priority='P0' AND data_type='daily'
          AND status='source_unavailable'""").fetchall()
    codes = [r['ts_code'] for r in rows]
    print('  待补股票: %d 只' % len(codes))

    cal = get_calendar()
    print('  交易日历: %d 日 (%s ~ %s)' % (len(cal), cal[0], cal[-1]))

    ok = fail = 0
    total_days = 0
    ins = 0
    detail = []
    t0 = time.time()
    for i, code in enumerate(codes, 1):
        have = set(r[0] for r in c.execute(
            'SELECT trade_date FROM daily_bars WHERE ts_code=?', (code,)))
        want = [d for d in cal if d not in have]
        if not want:
            ok += 1
            continue
        start, end = want[0], want[-1]
        df, err = fetch_minutes_chunked(code, start, end)
        if err or df is None or not len(df):
            fail += 1
            detail.append(dict(code=code, error=err or 'no_data'))
            c.execute("""UPDATE backfill_queue SET last_error=?,
                attempts=attempts+1 WHERE ts_code=? AND data_type='daily'""",
                ((err or 'api_no_data')[:150], code))
            c.commit()
            continue
        dd = aggregate(df, code)
        new = dd[~dd['trade_date'].isin(have)]
        for _, r in new.iterrows():
            c.execute("""INSERT OR IGNORE INTO daily_bars(ts_code,trade_date,
                open,high,low,close,vol,amount,source,adj_type,bar_count,
                created_at) VALUES (?,?,?,?,?,?,?,?,?,?,?,
                datetime('now','localtime'))""",
                (code, r['trade_date'], r['open'], r['high'], r['low'],
                 r['close'], r['vol'], r['amount'], 'derived_from_api_mins',
                 'none', int(r['bar_count'])))
        c.execute("""UPDATE backfill_queue SET status='completed',
            attempts=attempts+1, last_try_at=datetime('now','localtime')
            WHERE ts_code=? AND data_type='daily'""", (code,))
        c.commit()
        ok += 1
        total_days += len(dd)
        ins += len(new)
        if len(detail) < 8:
            detail.append(dict(code=code, minutes=len(df), days=len(dd),
                               inserted=len(new)))
        if i % 10 == 0:
            print('  进度 %d/%d ok=%d fail=%d 新增行=%d 耗时%.0fs'
                  % (i, len(codes), ok, fail, ins, time.time() - t0))
        time.sleep(0.36)

    print('\n' + '=' * 78)
    print('任务2 结果')
    print('=' * 78)
    print('  股票: ok=%d fail=%d' % (ok, fail))
    print('  生成日线 %d 行, 新增 %d 行' % (total_days, ins))
    print('  耗时 %.1f 秒' % (time.time() - t0))
    print('  样例: %s' % detail[:5])

    r = c.execute("""SELECT source, COUNT(*), COUNT(DISTINCT ts_code)
        FROM daily_bars GROUP BY source""").fetchall()
    print('\n  daily_bars 来源:')
    for x in r:
        print('    %-26s %6d 行  %4d 股' % (x[0], x[1], x[2]))
    tot = c.execute('SELECT COUNT(DISTINCT ts_code) FROM daily_bars').fetchone()[0]
    print('  总覆盖股票: %d' % tot)
    c.close()

    json.dump(dict(ok=ok, fail=fail, generated=total_days, inserted=ins,
                   detail=detail,
                   elapsed=round(time.time() - t0, 1)),
              open(os.path.join(OUT, 'task2_55stocks.json'), 'w',
                   encoding='utf-8'), ensure_ascii=False, indent=1,
              default=str)


if __name__ == '__main__':
    main()
