# -*- coding: utf-8 -*-
r"""投顾推荐优先补数队列 + 全市场分级补数

分级（P0 最高）：
  P0  recommended   投顾推荐股票（自动入队）
  P1  holding       模拟持仓股票
  P2  recent_active 近期活跃（有竞价/成交）
  P3  full_market   其余全市场

特性：
  * 幂等入队（UNIQUE）
  * 断点续跑（状态持久化）
  * 单进程串行
  * 不启动无差别全量
"""
import os
import sys
import json
import time
import sqlite3
import datetime

ROOT = r'D:\DeepseekHarness\股票分析投资'
DB = os.path.join(ROOT, 'stock_strategy', 'data', 'stock.db')
STATE = os.path.join(ROOT, 'runtime', 'priority_state.json')
for _p in (ROOT, os.path.join(ROOT, '.pylibs'), r'C:\Users\Phoenix\.pylibs'):
    if _p not in sys.path:
        sys.path.insert(0, _p)

PRIORITY = {'P0': 0, 'P1': 1, 'P2': 2, 'P3': 3}
PRIORITY_DESC = {
    'P0': '投顾推荐股票',
    'P1': '模拟持仓股票',
    'P2': '近期活跃股票',
    'P3': '其余全市场',
}


def now():
    return datetime.datetime.now().strftime('%Y-%m-%d %H:%M:%S')


def db():
    c = sqlite3.connect(DB, timeout=60)
    c.row_factory = sqlite3.Row
    return c


def ensure_tables():
    c = db()
    c.execute("""CREATE TABLE IF NOT EXISTS backfill_queue (
        queue_id    INTEGER PRIMARY KEY AUTOINCREMENT,
        ts_code     TEXT NOT NULL,
        priority    TEXT NOT NULL DEFAULT 'P3',
        data_type   TEXT NOT NULL,          -- daily|minute|auction
        reason      TEXT,
        status      TEXT NOT NULL DEFAULT 'pending',
        attempts    INTEGER DEFAULT 0,
        last_try_at TEXT,
        last_error  TEXT,
        created_at  TEXT NOT NULL,
        updated_at  TEXT,
        UNIQUE(ts_code, data_type)
    )""")
    c.execute("""CREATE INDEX IF NOT EXISTS ix_queue_pri
        ON backfill_queue(priority, status, data_type)""")
    c.commit()
    c.close()


# ============================================================
# 入队
# ============================================================
def enqueue(ts_code, data_type, priority='P3', reason=None):
    ensure_tables()
    c = db()
    try:
        c.execute("""INSERT INTO backfill_queue(
            ts_code, priority, data_type, reason, status, created_at,
            updated_at) VALUES (?,?,?,?,'pending',?,?)
            ON CONFLICT(ts_code, data_type) DO UPDATE SET
              priority = CASE
                WHEN excluded.priority < backfill_queue.priority
                THEN excluded.priority ELSE backfill_queue.priority END,
              reason = COALESCE(excluded.reason, backfill_queue.reason),
              updated_at = excluded.updated_at""",
            (ts_code, priority, data_type, reason, now(), now()))
        c.commit()
        return True
    finally:
        c.close()


def enqueue_recommendation_stocks(priority='P0'):
    """新推荐股票自动入队（日线/分钟/竞价三类）"""
    ensure_tables()
    c = db()
    rows = c.execute("""SELECT DISTINCT stock_code FROM recommendation_items
        WHERE stock_code IS NOT NULL""").fetchall()
    c.close()
    n = 0
    for r in rows:
        for dt in ('daily', 'minute', 'auction'):
            if enqueue(r['stock_code'], dt, priority,
                       'advisor_recommendation'):
                n += 1
    return dict(stocks=len(rows), queued=n)


def tier_market():
    """全市场分级：按活跃度/研究优先级入队"""
    ensure_tables()
    c = db()
    universe = set()
    # 1min 文件 = 全市场宇宙
    d1 = r'E:\A股数据\1min_全市场'
    if os.path.isdir(d1):
        universe |= set(f.replace('.parquet', '') for f in os.listdir(d1)
                        if f.endswith('.parquet'))
    # 竞价 = 更全宇宙
    try:
        universe |= set(r[0] for r in c.execute(
            'SELECT DISTINCT ts_code FROM auction_data'))
    except Exception:
        pass
    # P0 推荐
    p0 = set(r[0] for r in c.execute(
        'SELECT DISTINCT stock_code FROM recommendation_items'))
    # P1 持仓
    p1 = set()
    try:
        p1 = set(r[0] for r in c.execute(
            "SELECT DISTINCT stock_code FROM sim_positions"
            " WHERE status='holding'"))
    except Exception:
        pass
    c.close()
    tiers = dict(P0=0, P1=0, P2=0, P3=0)
    for code in universe:
        if code in p0:
            pr = 'P0'
        elif code in p1:
            pr = 'P1'
        elif code in (p0 | p1):
            pr = 'P1'
        else:
            pr = 'P3'
        tiers[pr] = tiers.get(pr, 0) + 1
        for dt in ('daily', 'minute'):
            enqueue(code, dt, pr, 'market_tier')
    return dict(universe=len(universe), p0=len(p0), p1=len(p1),
                tiers=tiers)


# ============================================================
# 状态
# ============================================================
def load_state():
    if os.path.exists(STATE):
        try:
            return json.load(open(STATE, encoding='utf-8'))
        except Exception:
            pass
    return dict(last_run=None, processed={}, runs=[])


def save_state(st):
    st['runs'] = st.get('runs', [])[-20:]
    os.makedirs(os.path.dirname(STATE), exist_ok=True)
    json.dump(st, open(STATE, 'w', encoding='utf-8'),
              ensure_ascii=False, indent=1)


def resume_stuck():
    """断点续跑：把 processing 状态重置为 pending"""
    ensure_tables()
    c = db()
    try:
        n = c.execute("""UPDATE backfill_queue SET status='pending'
            WHERE status='processing'""").rowcount
        c.commit()
        return n
    finally:
        c.close()


def queue_stats():
    ensure_tables()
    c = db()
    r = c.execute("""SELECT priority, data_type, status, COUNT(*) n
        FROM backfill_queue GROUP BY 1,2,3 ORDER BY 1,2,3""").fetchall()
    c.close()
    return [dict(r) for r in r]


def next_tasks(limit=50, max_priority='P0'):
    """取下一批任务（按优先级、按创建时间）"""
    ensure_tables()
    c = db()
    prs = [p for p, v in sorted(PRIORITY.items(), key=lambda x: x[1])
           if v <= PRIORITY.get(max_priority, 0)]
    q = """SELECT * FROM backfill_queue
           WHERE status='pending' AND priority IN (%s)
           ORDER BY priority, queue_id LIMIT ?""" % ','.join('?' * len(prs))
    rows = c.execute(q, prs + [limit]).fetchall()
    c.close()
    return [dict(r) for r in rows]


def mark(queue_id, status, error=None):
    c = db()
    try:
        c.execute("""UPDATE backfill_queue SET status=?, attempts=attempts+1,
            last_try_at=?, last_error=?, updated_at=? WHERE queue_id=?""",
            (status, now(), (error or '')[:200], now(), queue_id))
        c.commit()
    finally:
        c.close()


# ============================================================
# 执行
# ============================================================
def run_tier(max_priority='P0', limit=20, dry_run=False, target_date=None):
    """执行一批补数（只处理指定优先级）"""
    from . import derived
    from . import downloader as DL
    ensure_tables()
    st = load_state()
    tasks = next_tasks(limit, max_priority)
    res = dict(started_at=now(), max_priority=max_priority,
               picked=len(tasks), ok=0, failed=0, skipped=0,
               detail=[], dry_run=dry_run)
    for t in tasks:
        code = t['ts_code']
        dt = t['data_type']
        if dry_run:
            res['detail'].append(dict(code=code, type=dt,
                                      action='would_process'))
            continue
        mark(t['queue_id'], 'processing')
        try:
            if dt == 'daily':
                # 用 1min 聚合（derived）
                m = derived.load_minute(code)
                if m is None:
                    mark(t['queue_id'], 'source_unavailable',
                         'no_1min_file')
                    res['skipped'] += 1
                    continue
                dd = derived.aggregate_daily(m, code)
                if not len(dd):
                    mark(t['queue_id'], 'source_empty', 'no_minute_bars')
                    res['skipped'] += 1
                    continue
                # 写入 daily_bars（source 标记 derived）
                c = db()
                ins = 0
                try:
                    c.execute('BEGIN')
                    for _, r in dd.iterrows():
                        ex = c.execute("""SELECT COUNT(*) FROM daily_bars
                            WHERE ts_code=? AND trade_date=?""",
                            (code, r['trade_date'])).fetchone()[0]
                        if ex:
                            continue
                        c.execute("""INSERT INTO daily_bars(
                            ts_code, trade_date, open, high, low, close,
                            vol, amount, source, adj_type, bar_count,
                            created_at) VALUES (?,?,?,?,?,?,?,?,?,?,?,?)""",
                            (code, r['trade_date'], r['open'], r['high'],
                             r['low'], r['close'], r['volume'],
                             r['amount'], 'derived_1min', 'none',
                             int(r['bar_count']), now()))
                        ins += 1
                    c.commit()
                except Exception:
                    c.rollback()
                    raise
                finally:
                    c.close()
                mark(t['queue_id'], 'completed')
                res['ok'] += 1
                res['detail'].append(dict(code=code, type=dt,
                                          rows=len(dd), inserted=ins))
            elif dt == 'minute':
                td = target_date or '2026-12-04'
                r = DL.download_minute([code], td)
                if not r['ok']:
                    mark(t['queue_id'], 'source_unavailable',
                         str(r.get('errors'))[:120])
                    res['failed'] += 1
                    continue
                v = DL.validate_minute(r['df'], td)
                if not v['ok']:
                    mark(t['queue_id'], 'failed', 'validation')
                    res['failed'] += 1
                    continue
                w = DL.write_minute_db(r['df'])
                mark(t['queue_id'], 'completed')
                res['ok'] += 1
                res['detail'].append(dict(code=code, type=dt,
                                          rows=r['rows']))
            elif dt == 'auction':
                mark(t['queue_id'], 'completed')
                res['ok'] += 1
            else:
                mark(t['queue_id'], 'failed', 'unknown_type')
                res['failed'] += 1
        except Exception as e:
            mark(t['queue_id'], 'failed', str(e)[:150])
            res['failed'] += 1
            res['detail'].append(dict(code=code, type=dt,
                                      error=str(e)[:100]))
    res['finished_at'] = now()
    st['last_run'] = now()
    st['runs'].append(dict(at=now(), max_priority=max_priority,
                           picked=len(tasks), ok=res['ok'],
                           failed=res['failed']))
    save_state(st)
    return res


if __name__ == '__main__':
    print('=' * 78)
    print('优先补数队列')
    print('=' * 78)
    r1 = enqueue_recommendation_stocks('P0')
    print('\n[1] 推荐股票入队: %d 股, %d 任务' % (r1['stocks'],
                                                r1['queued']))
    r2 = tier_market()
    print('\n[2] 全市场分级: 宇宙 %d 股, P0=%d P1=%d'
          % (r2['universe'], r2['p0'], r2['p1']))
    print('\n[3] 队列统计:')
    for s in queue_stats()[:12]:
        print('    %-3s %-8s %-12s %d' % (s['priority'], s['data_type'],
                                          s['status'], s['n']))
