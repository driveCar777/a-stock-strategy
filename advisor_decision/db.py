# -*- coding: utf-8 -*-
"""SQLite 基础层：建表 / 版本迁移 / 备份 / 恢复

设计：
  * schema_version 表记录版本
  * 迁移幂等（IF NOT EXISTS / 版本号判断）
  * 每次迁移前自动备份
  * 不依赖现有 stock.db，独立文件 advisor.db
"""
import os
import sys
import sqlite3
import shutil
import datetime

_HERE = os.path.dirname(os.path.abspath(__file__))
if os.path.dirname(_HERE) not in sys.path:
    sys.path.insert(0, os.path.dirname(_HERE))

from advisor_decision import config as C

SCHEMA_VERSION = 1

# ---------------- 表定义 ----------------
SCHEMA_V1 = """
CREATE TABLE IF NOT EXISTS schema_version (
    version     INTEGER PRIMARY KEY,
    applied_at  TEXT NOT NULL,
    description TEXT
);

-- 投顾推荐原始消息（一条消息一行）
CREATE TABLE IF NOT EXISTS messages (
    id              INTEGER PRIMARY KEY AUTOINCREMENT,
    msg_time        TEXT NOT NULL,            -- 微信消息时间
    captured_at     TEXT NOT NULL,            -- 系统捕获时间
    adviser_name    TEXT,                     -- 销售微信昵称
    adviser_license TEXT,                     -- 投顾从业编号（可空）
    msg_type        TEXT NOT NULL,            -- recommendation/recap/forward_history/unknown
    type_confidence TEXT,
    needs_review    INTEGER DEFAULT 0,
    classify_reason TEXT,
    raw_text        TEXT,
    raw_hash        TEXT,                     -- 去重用
    source          TEXT DEFAULT 'wechat',
    UNIQUE(msg_time, raw_hash)
);
CREATE INDEX IF NOT EXISTS idx_msg_time ON messages(msg_time);
CREATE INDEX IF NOT EXISTS idx_msg_type ON messages(msg_type);

-- 推荐股票明细（一条消息 N 只股票）
CREATE TABLE IF NOT EXISTS recommendation_stocks (
    id               INTEGER PRIMARY KEY AUTOINCREMENT,
    message_id       INTEGER NOT NULL,
    stock_code       TEXT NOT NULL,
    stock_name       TEXT,
    seq              INTEGER,                 -- 消息内顺序
    trade_eligible   INTEGER DEFAULT 0,       -- 1=进入决策，0=仅记录
    FOREIGN KEY(message_id) REFERENCES messages(id)
);
CREATE UNIQUE INDEX IF NOT EXISTS idx_rec_msg_code
    ON recommendation_stocks(message_id, stock_code);
CREATE INDEX IF NOT EXISTS idx_rec_code ON recommendation_stocks(stock_code);

-- 处理状态（每只股票每天一条）
CREATE TABLE IF NOT EXISTS processing_status (
    id            INTEGER PRIMARY KEY AUTOINCREMENT,
    trade_date    TEXT NOT NULL,
    stock_code    TEXT NOT NULL,
    stage         TEXT NOT NULL,   -- parse/quote/auction/analysis/decision/push
    status        TEXT NOT NULL,   -- ok/failed/skipped/unavailable
    reason        TEXT,
    detail        TEXT,
    updated_at    TEXT NOT NULL,
    UNIQUE(trade_date, stock_code, stage)
);
CREATE INDEX IF NOT EXISTS idx_status_date ON processing_status(trade_date);

-- 错误日志（所有不静默的失败）
CREATE TABLE IF NOT EXISTS error_log (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    created_at  TEXT NOT NULL,
    module      TEXT,
    stage       TEXT,
    stock_code  TEXT,
    error_type  TEXT,
    message     TEXT,
    traceback   TEXT
);
CREATE INDEX IF NOT EXISTS idx_err_time ON error_log(created_at);

-- 分析记录（阶段1 先建表，阶段4 填充）
CREATE TABLE IF NOT EXISTS analysis_records (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    trade_date  TEXT NOT NULL,
    stock_code  TEXT NOT NULL,
    analysis_type TEXT,
    payload     TEXT,          -- JSON
    created_at  TEXT NOT NULL
);
"""


class Db:
    def __init__(self, path=None):
        self.path = path or C.DB_PATH
        C.ensure_dirs()
        os.makedirs(os.path.dirname(self.path) or '.', exist_ok=True)
        self.conn = sqlite3.connect(self.path)
        self.conn.row_factory = sqlite3.Row
        self.conn.execute('PRAGMA journal_mode=WAL')
        self.conn.execute('PRAGMA foreign_keys=ON')
        self.migrate()

    # ---------- 版本 ----------
    def current_version(self):
        try:
            row = self.conn.execute(
                'SELECT MAX(version) FROM schema_version').fetchone()
            return row[0] or 0
        except sqlite3.OperationalError:
            return 0

    def backup(self, suffix='migrate'):
        if not os.path.exists(self.path):
            return None
        ts = datetime.datetime.now().strftime('%Y%m%d_%H%M%S')
        dst = '%s.bak.%s.%s' % (self.path, suffix, ts)
        shutil.copy2(self.path, dst)
        return dst

    def migrate(self):
        cur = self.current_version()
        if cur >= SCHEMA_VERSION:
            return cur
        bak = self.backup('migrate_v%d' % (cur + 1))
        try:
            self.conn.executescript(SCHEMA_V1)
            self.conn.execute(
                'INSERT OR REPLACE INTO schema_version(version, applied_at, description) '
                'VALUES (?,?,?)',
                (SCHEMA_VERSION, datetime.datetime.now().isoformat(), 'phase1 initial schema'))
            self.conn.commit()
            return SCHEMA_VERSION
        except Exception as e:
            self.conn.rollback()
            if bak and os.path.exists(bak):
                self.conn.close()
                shutil.copy2(bak, self.path)
            raise

    # ---------- 通用 ----------
    def execute(self, sql, args=()):
        cur = self.conn.execute(sql, args)
        self.conn.commit()
        return cur

    def query(self, sql, args=()):
        return [dict(r) for r in self.conn.execute(sql, args).fetchall()]

    def close(self):
        self.conn.close()

    # ---------- 便捷 ----------
    def stats(self):
        out = {}
        for t in ['messages', 'recommendation_stocks', 'processing_status',
                  'error_log', 'analysis_records']:
            try:
                out[t] = self.conn.execute('SELECT COUNT(*) FROM %s' % t).fetchone()[0]
            except sqlite3.OperationalError:
                out[t] = -1
        out['schema_version'] = self.current_version()
        return out
