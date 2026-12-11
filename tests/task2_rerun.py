# -*- coding: utf-8 -*-
r"""任务2 重跑（稳健版）：补齐剩余推荐股票日线缺口

改进：
  * 每只股票单独 try + 超时保护
  * 跳过已完成（resume）
  * 更小分块（20天）避免 8000 行封顶导致重试
  * 进度实时打印 + 落盘
  * 失败不阻塞后续
"""
import os
import sys
import json
import time
import sqlite3
import datetime
import signal

ROOT = r'D:\DeepseekHarness\股票分析投资'
os.chdir(ROOT)
for _p in (ROOT, os.path.join(ROOT, '.pylibs'), r'C:\Users\Phoenix\.pylibs'):
    if _p not in sys.path:
        sys.path.insert(0, _p)
import pandas as pd
import apiclient as ac

DB = r'stock_strategy\data\stock.db'
CHUNK = 20


class TO(Exception):
    pass


def _alarm(sig, frm):
    raise TO('timeout')


try:
    signal.signal(signal.SIGALRM, _alarm)
    HAS_ALARM = True
except Exception:
    HAS_ALARM = False


def chunks(s, e, n=CHUNK):
    a = datetime.date.fromisoformat(s)
    b = datetime.date.fromisoformat(e)
    out = []
    cur = a
    while cur <= b:
        nxt = min(cur + datetime.timedelta(days=n - 1), b)
        out.append((cur.isoformat(), nxt.isoformat()))
        cur = nxt + datetime.timedelta(days=1)
    return out


def fetch_agg(code, start, end):
    frames = []
    for (a, b) in chunks(start, end):
        try:
            r = ac.call('stk_mins', {
                'ts_code': code, 'freq': '1min',
                'start_date': a + ' 09:00:00',
                'end_date': b + ' 15:30:00'}, retries=2)
            it = r.get('items') or []
            if it:
                frames.append(pd.DataFrame(it, columns=r['fields']))
        except Exception:
            continue
    if not frames:
        return pd.DataFrame()
    df = pd.concat(frames, ignore_index=True).drop_duplicates(
        subset=['trade_time']).sort_values('trade_time')
    df['trade_time'] = pd.to_datetime(df['trade_time'].astype(str))
    df['d'] = df['trade_time'].dt.strftime('%Y-%m-%d')
    rows = []
    for day, g in df.groupby('d'):
        g = g.sort_values('trade_time')
        rows.append(dict(
            trade_date=day, open=float(g.iloc[0]['open']),
            high=float(g['high'].max()), low=float(g['low'].min()),
            close=float(g.iloc[-1]['close']),
            vol=float(g['vol'].sum()), amount=float(g['amount'].sum()),
            bar_count=len(g)))
    return pd.DataFrame(rows)


def main():
    print('=' * 78)
    print('任务2 重跑：补齐剩余推荐股票日线（稳健版）')
    print('=' * 78)
    c = sqlite3.connect(DB, timeout=60)
    c.row_factory = sqlite3.Row
    rows = c.execute("""SELECT ts_code FROM backfill_queue
        WHERE priority='P0' AND data_type='daily'
          AND status='source_unavailable'""").fetchall()
    codes = [r['ts_code'] for r in rows]
    print('  待补: %d 只' % len(codes))

    cal = sorted(set(str(r[0]) for r in c.execute(
        'SELECT DISTINCT trade_date FROM daily_bars')))
    print('  日历: %d 日 %s ~ %s' % (len(cal), cal[0], cal[-1]))

    ok = fail = 0
    ins_total = 0
    done = []
    t0 = time.time()
    for i, code in enumerate(codes, 1):
        try:
            if HAS_ALARM:
                signal.alarm(180)   # 单股3分钟上限
            have = set(x[0] for x in c.execute(
                'SELECT trade_date FROM daily_bars WHERE ts_code=?', (code,)))
            want = [d for d in cal if d not in have]
            if not want:
                c.execute("""UPDATE backfill_queue SET status='completed'
                    WHERE ts_code=? AND data_type='daily'""", (code,))
                c.commit()
                ok += 1
                continue
            dd = fetch_agg(code, want[0], want[-1])
            if not len(dd):
                c.execute("""UPDATE backfill_queue SET last_error='api_no_data',
                    attempts=attempts+1 WHERE ts_code=? AND data_type='daily'""",
                    (code,))
                c.commit()
                fail += 1
                continue
            new = dd[~dd['trade_date'].isin(have)]
            for _, r in new.iterrows():
                c.execute("""INSERT OR IGNORE INTO daily_bars(ts_code,
                    trade_date,open,high,low,close,vol,amount,source,
                    adj_type,bar_count,created_at)
                    VALUES (?,?,?,?,?,?,?,?,?,?,?,datetime('now','localtime'))""",
                    (code, r['trade_date'], r['open'], r['high'], r['low'],
                     r['close'], r['vol'], r['amount'],
                     'derived_from_api_mins', 'none', int(r['bar_count'])))
            c.execute("""UPDATE backfill_queue SET status='completed',
                attempts=attempts+1, last_try_at=datetime('now','localtime')
                WHERE ts_code=? AND data_type='daily'""", (code,))
            c.commit()
            ok += 1
            ins_total += len(new)
            done.append(dict(code=code, days=len(dd), inserted=len(new)))
        except TO:
            fail += 1
            print('    [%d/%d] %s 超时跳过' % (i, len(codes), code))
        except Exception as e:
            fail += 1
            print('    [%d/%d] %s 失败 %s' % (i, len(codes), code,
                                              str(e)[:60]))
        finally:
            if HAS_ALARM:
                signal.alarm(0)
        if i % 5 == 0 or i == len(codes):
            print('  [%d/%d] ok=%d fail=%d 新增=%d 耗时%.0fs'
                  % (i, len(codes), ok, fail, ins_total, time.time() - t0))
        time.sleep(0.36)

    r = c.execute("""SELECT source,COUNT(*),COUNT(DISTINCT ts_code)
        FROM daily_bars GROUP BY source""").fetchall()
    print('\n  daily_bars 来源:')
    for x in r:
        print('    %-28s %7d 行 %4d 股' % (x[0], x[1], x[2]))
    tot = c.execute('SELECT COUNT(DISTINCT ts_code) FROM daily_bars').fetchone()[0]
    cu = c.execute("""SELECT COUNT(*) FROM backfill_queue
        WHERE priority='P0' AND data_type='daily'
          AND status='source_unavailable'""").fetchone()[0]
    print('\n  daily 覆盖: %d 股 ; 仍 unavailable: %d' % (tot, cu))
    c.close()
    json.dump(dict(ok=ok, fail=fail, inserted=ins_total, done=done,
                   elapsed=round(time.time() - t0, 1), still_unavail=cu),
              open('runtime/task2_rerun.json', 'w', encoding='utf-8'),
              ensure_ascii=False, indent=1, default=str)
    print('\n已写 runtime/task2_rerun.json')


if __name__ == '__main__':
    main()
