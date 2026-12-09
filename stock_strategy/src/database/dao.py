# -*- coding: utf-8 -*-
"""SQLite DAO：建表、写入、查询、日志"""
import os
import sys
import json
import sqlite3
import datetime

_HERE = os.path.dirname(os.path.abspath(__file__))
_ROOT = os.path.dirname(os.path.dirname(_HERE))
if _ROOT not in sys.path:
    sys.path.insert(0, _ROOT)
from config import settings as C


def _now():
    return datetime.datetime.now().strftime('%Y-%m-%d %H:%M:%S')


class Dao:
    def __init__(self, db_path=None):
        self.db_path = db_path or C.DB_PATH
        os.makedirs(os.path.dirname(self.db_path), exist_ok=True)
        self.conn = sqlite3.connect(self.db_path)
        self.conn.row_factory = sqlite3.Row
        self._init_schema()

    def _init_schema(self):
        with open(C.SCHEMA_PATH, encoding='utf-8') as f:
            self.conn.executescript(f.read())
        self.conn.commit()

    # ---------------- stock_basic ----------------
    def upsert_stock(self, ts_code, symbol, name, exchange, board, list_date=None,
                     source='manual'):
        self.conn.execute(
            'INSERT INTO stock_basic (ts_code,symbol,name,exchange,board,list_date,source,updated_at) '
            'VALUES (?,?,?,?,?,?,?,?) ON CONFLICT(ts_code) DO UPDATE SET '
            'name=excluded.name, board=excluded.board, updated_at=excluded.updated_at',
            (ts_code, symbol, name, exchange, board, list_date, source, _now()))
        self.conn.commit()

    # ---------------- minute_bars ----------------
    def insert_minute_bars(self, rows):
        """rows: list of dict；按主键去重，重复不覆盖（保留首次）"""
        if not rows:
            return 0
        before = self.conn.total_changes
        self.conn.executemany(
            'INSERT OR IGNORE INTO minute_bars '
            '(ts_code,freq,trade_time,trade_date,open,high,low,close,vol,amount,source,fetched_at) '
            'VALUES (:ts_code,:freq,:trade_time,:trade_date,:open,:high,:low,:close,:vol,:amount,:source,:fetched_at)',
            rows)
        self.conn.commit()
        return self.conn.total_changes - before

    def count_minute(self, ts_code=None, freq=None):
        sql = 'SELECT COUNT(*) FROM minute_bars WHERE 1=1'
        args = []
        if ts_code:
            sql += ' AND ts_code=?'; args.append(ts_code)
        if freq:
            sql += ' AND freq=?'; args.append(freq)
        return self.conn.execute(sql, args).fetchone()[0]

    def get_minute(self, ts_code, freq, start=None, end=None, ascending=True):
        sql = 'SELECT * FROM minute_bars WHERE ts_code=? AND freq=?'
        args = [ts_code, freq]
        if start:
            sql += ' AND trade_time>=?'; args.append(start)
        if end:
            sql += ' AND trade_time<=?'; args.append(end)
        sql += ' ORDER BY trade_time ' + ('ASC' if ascending else 'DESC')
        return [dict(r) for r in self.conn.execute(sql, args).fetchall()]

    def get_minute_dates(self, ts_code, freq):
        q = ('SELECT trade_date, COUNT(*) c FROM minute_bars WHERE ts_code=? AND freq=? '
             'GROUP BY trade_date ORDER BY trade_date')
        return [(r['trade_date'], r['c']) for r in self.conn.execute(q, (ts_code, freq)).fetchall()]

    # ---------------- daily_bars ----------------
    def upsert_daily(self, rows):
        if not rows:
            return 0
        before = self.conn.total_changes
        self.conn.executemany(
            'INSERT INTO daily_bars (ts_code,trade_date,open,high,low,close,vol,amount,'
            'source,adj_type,bar_count,created_at) VALUES '
            '(:ts_code,:trade_date,:open,:high,:low,:close,:vol,:amount,:source,:adj_type,:bar_count,:created_at) '
            'ON CONFLICT(ts_code,trade_date) DO UPDATE SET '
            'open=excluded.open, high=excluded.high, low=excluded.low, close=excluded.close, '
            'vol=excluded.vol, amount=excluded.amount, source=excluded.source, '
            'adj_type=excluded.adj_type, bar_count=excluded.bar_count, created_at=excluded.created_at',
            rows)
        self.conn.commit()
        return self.conn.total_changes - before

    def get_daily(self, ts_code, start=None, end=None):
        sql = 'SELECT * FROM daily_bars WHERE ts_code=?'
        args = [ts_code]
        if start:
            sql += ' AND trade_date>=?'; args.append(start)
        if end:
            sql += ' AND trade_date<=?'; args.append(end)
        sql += ' ORDER BY trade_date ASC'
        return [dict(r) for r in self.conn.execute(sql, args).fetchall()]

    # ---------------- auction ----------------
    def insert_auction(self, rows):
        if not rows:
            return 0
        before = self.conn.total_changes
        self.conn.executemany(
            'INSERT OR IGNORE INTO auction_data (ts_code,trade_date,auction_type,open,high,low,close,'
            'vol,amount,vwap,pre_close,turnover_rate,volume_ratio,float_share,source,fetched_at) VALUES '
            '(:ts_code,:trade_date,:auction_type,:open,:high,:low,:close,:vol,:amount,:vwap,'
            ':pre_close,:turnover_rate,:volume_ratio,:float_share,:source,:fetched_at)', rows)
        self.conn.commit()
        return self.conn.total_changes - before

    def get_auction(self, trade_date=None, ts_code=None):
        sql = 'SELECT * FROM auction_data WHERE 1=1'
        args = []
        if trade_date:
            sql += ' AND trade_date=?'; args.append(trade_date)
        if ts_code:
            sql += ' AND ts_code=?'; args.append(ts_code)
        return [dict(r) for r in self.conn.execute(sql, args).fetchall()]

    # ---------------- realtime ----------------
    def insert_snapshot(self, rows):
        if not rows:
            return 0
        before = self.conn.total_changes
        self.conn.executemany(
            'INSERT INTO realtime_snapshots (ts_code,snapshot_at,kind,trade_time,name,pre_close,'
            'open,high,low,close,vol,amount,raw_json) VALUES '
            '(:ts_code,:snapshot_at,:kind,:trade_time,:name,:pre_close,:open,:high,:low,:close,'
            ':vol,:amount,:raw_json)', rows)
        self.conn.commit()
        return self.conn.total_changes - before

    # ---------------- log & issues ----------------
    def insert_sync_log(self, run_id, api, ts_code, params, ok, rows, code, message,
                        duration_ms, at):
        self.conn.execute(
            'INSERT INTO data_sync_log (run_id,api,ts_code,params,started_at,finished_at,ok,rows,'
            'code,message,duration_ms) VALUES (?,?,?,?,?,?,?,?,?,?,?)',
            (run_id, api, ts_code, params, at, _now(), ok, rows, code, message, duration_ms))
        self.conn.commit()

    def insert_issue(self, run_id, ts_code, trade_date, freq, issue_type, severity, detail):
        self.conn.execute(
            'INSERT INTO data_issues (run_id,ts_code,trade_date,freq,issue_type,severity,detail,created_at) '
            'VALUES (?,?,?,?,?,?,?,?)',
            (run_id, ts_code, trade_date, freq, issue_type, severity, detail, _now()))
        self.conn.commit()

    def get_issues(self, run_id=None):
        if run_id:
            q = 'SELECT * FROM data_issues WHERE run_id=? ORDER BY id'
            return [dict(r) for r in self.conn.execute(q, (run_id,)).fetchall()]
        return [dict(r) for r in self.conn.execute('SELECT * FROM data_issues ORDER BY id').fetchall()]

    def stats(self):
        out = {}
        for t in ['stock_basic', 'minute_bars', 'daily_bars', 'auction_data',
                  'realtime_snapshots', 'data_sync_log', 'data_issues']:
            out[t] = self.conn.execute('SELECT COUNT(*) FROM %s' % t).fetchone()[0]
        return out

    def close(self):
        self.conn.close()
