# -*- coding: utf-8 -*-
r"""生产数据库扩展 v2：三类推荐 + 时序链 + 修正审计 + 模拟账户 + 新闻

设计原则：
  * 增量扩展现有 stock_strategy/data/stock.db，不另建库
  * 幂等：可重复运行
  * 保留 source_file / source_row 追溯
  * 历史无证据字段保持 NULL / unknown，不猜测
"""
import os
import sys
import sqlite3
import datetime

ROOT = r'D:\DeepseekHarness\股票分析投资'
DB = os.path.join(ROOT, 'stock_strategy', 'data', 'stock.db')

SCHEMA_VERSION = 'v2_20261211'


def now():
    return datetime.datetime.now().strftime('%Y-%m-%d %H:%M:%S')


# ============================================================
# DDL
# ============================================================
DDL = {
    'schema_meta': """
        CREATE TABLE IF NOT EXISTS schema_meta (
            key         TEXT PRIMARY KEY,
            value       TEXT,
            updated_at  TEXT
        )""",

    # ---------- 三类推荐 ----------
    'recommendations': """
        CREATE TABLE IF NOT EXISTS recommendations (
            recommendation_id   TEXT PRIMARY KEY,
            recommendation_type TEXT NOT NULL CHECK (recommendation_type IN
                ('free','quantitative','guidance','unknown')),
            recommendation_date TEXT NOT NULL,
            raw_message         TEXT,
            message_source      TEXT,
            message_hash        TEXT,
            advisor_name        TEXT,
            recommendation_time TEXT,
            capture_time        TEXT,
            open_time           TEXT,
            decision_time       TEXT,
            simulated_entry_time TEXT,
            created_at          TEXT NOT NULL,
            updated_at          TEXT,
            parse_status        TEXT DEFAULT 'parsed',
            parse_confidence    REAL,
            correction_status   TEXT DEFAULT 'none',
            source_file         TEXT,
            source_row          INTEGER,
            note                TEXT,
            status              TEXT DEFAULT 'active'
        )""",
    'idx_rec_hash': """
        CREATE UNIQUE INDEX IF NOT EXISTS ux_rec_hash
        ON recommendations(message_hash)
        WHERE message_hash IS NOT NULL""",
    'idx_rec_date': """
        CREATE INDEX IF NOT EXISTS ix_rec_date
        ON recommendations(recommendation_date)""",
    'idx_rec_type_date': """
        CREATE INDEX IF NOT EXISTS ix_rec_type_date
        ON recommendations(recommendation_type, recommendation_date)""",

    'recommendation_items': """
        CREATE TABLE IF NOT EXISTS recommendation_items (
            item_id             INTEGER PRIMARY KEY AUTOINCREMENT,
            recommendation_id   TEXT NOT NULL,
            stock_code          TEXT NOT NULL,
            stock_name          TEXT,
            recommendation_type TEXT NOT NULL,
            original_order      INTEGER,
            parsed_text         TEXT,
            parse_status        TEXT DEFAULT 'parsed',
            created_at          TEXT NOT NULL,
            UNIQUE(recommendation_id, stock_code)
        )""",
    'idx_items_code': """
        CREATE INDEX IF NOT EXISTS ix_items_code
        ON recommendation_items(stock_code)""",
    'idx_items_type': """
        CREATE INDEX IF NOT EXISTS ix_items_type
        ON recommendation_items(recommendation_type)""",

    'recommendation_events': """
        CREATE TABLE IF NOT EXISTS recommendation_events (
            event_id            INTEGER PRIMARY KEY AUTOINCREMENT,
            recommendation_id   TEXT NOT NULL,
            stock_code          TEXT,
            event_type          TEXT NOT NULL,
            event_time          TEXT NOT NULL,
            event_source        TEXT,
            payload_json        TEXT,
            created_at          TEXT NOT NULL
        )""",
    'idx_events_rec': """
        CREATE INDEX IF NOT EXISTS ix_events_rec
        ON recommendation_events(recommendation_id)""",
    'idx_events_type': """
        CREATE INDEX IF NOT EXISTS ix_events_type
        ON recommendation_events(event_type, event_time)""",

    'correction_audit': """
        CREATE TABLE IF NOT EXISTS correction_audit (
            correction_id   INTEGER PRIMARY KEY AUTOINCREMENT,
            target_table    TEXT NOT NULL,
            target_key      TEXT NOT NULL,
            field_name      TEXT,
            old_value       TEXT,
            new_value       TEXT,
            reason          TEXT,
            operator_source TEXT,
            corrected_at    TEXT NOT NULL
        )""",

    # ---------- 行情参考 ----------
    'trade_references': """
        CREATE TABLE IF NOT EXISTS trade_references (
            reference_id        INTEGER PRIMARY KEY AUTOINCREMENT,
            recommendation_id   TEXT,
            stock_code          TEXT NOT NULL,
            trade_date          TEXT NOT NULL,
            reference_time      TEXT NOT NULL,
            quote_time          TEXT,
            quote_source        TEXT,
            current_price       REAL,
            watch_low           REAL,
            watch_high          REAL,
            buy_trigger         TEXT,
            take_profit         REAL,
            stop_loss           REAL,
            invalid_condition   TEXT,
            expected_hold_days  INTEGER,
            risk_note           TEXT,
            basis_json          TEXT,
            news_score          REAL,
            data_sufficient     INTEGER DEFAULT 1,
            insufficient_reason TEXT,
            status              TEXT DEFAULT 'active',
            created_at          TEXT NOT NULL
        )""",
    'idx_tref_code_date': """
        CREATE INDEX IF NOT EXISTS ix_tref_code_date
        ON trade_references(stock_code, trade_date)""",

    # ---------- 模拟账户 ----------
    'sim_accounts': """
        CREATE TABLE IF NOT EXISTS sim_accounts (
            account_id      INTEGER PRIMARY KEY AUTOINCREMENT,
            account_name    TEXT NOT NULL UNIQUE,
            initial_cash    REAL NOT NULL DEFAULT 5000.0,
            cash            REAL NOT NULL DEFAULT 5000.0,
            frozen_cash     REAL DEFAULT 0.0,
            realized_pnl    REAL DEFAULT 0.0,
            created_at      TEXT NOT NULL,
            updated_at      TEXT
        )""",
    'sim_account_changes': """
        CREATE TABLE IF NOT EXISTS sim_account_changes (
            change_id       INTEGER PRIMARY KEY AUTOINCREMENT,
            account_id      INTEGER NOT NULL,
            field_name      TEXT NOT NULL,
            old_value       REAL,
            new_value       REAL,
            reason          TEXT,
            operator_source TEXT,
            changed_at      TEXT NOT NULL
        )""",
    'sim_orders': """
        CREATE TABLE IF NOT EXISTS sim_orders (
            order_id            INTEGER PRIMARY KEY AUTOINCREMENT,
            account_id          INTEGER NOT NULL,
            recommendation_id   TEXT,
            stock_code          TEXT NOT NULL,
            side                TEXT NOT NULL CHECK (side IN ('buy','sell')),
            trade_date          TEXT NOT NULL,
            signal_time         TEXT,
            order_time          TEXT NOT NULL,
            price               REAL,
            quantity            INTEGER,
            amount              REAL,
            fee                 REAL DEFAULT 0.0,
            status              TEXT NOT NULL DEFAULT 'pending',
            fill_time           TEXT,
            fill_price          REAL,
            fill_reason         TEXT,
            reject_reason       TEXT,
            created_at          TEXT NOT NULL
        )""",
    'idx_orders_acct': """
        CREATE INDEX IF NOT EXISTS ix_orders_acct
        ON sim_orders(account_id, trade_date)""",
    'sim_positions': """
        CREATE TABLE IF NOT EXISTS sim_positions (
            position_id         INTEGER PRIMARY KEY AUTOINCREMENT,
            account_id          INTEGER NOT NULL,
            stock_code          TEXT NOT NULL,
            stock_name          TEXT,
            quantity            INTEGER NOT NULL DEFAULT 0,
            avail_quantity      INTEGER NOT NULL DEFAULT 0,
            cost_price          REAL,
            open_date           TEXT,
            open_time           TEXT,
            recommendation_id   TEXT,
            recommendation_type TEXT,
            take_profit         REAL,
            stop_loss           REAL,
            news_score          REAL,
            status              TEXT DEFAULT 'holding',
            closed_at           TEXT,
            updated_at          TEXT,
            UNIQUE(account_id, stock_code, status)
        )""",
    'sim_trades': """
        CREATE TABLE IF NOT EXISTS sim_trades (
            trade_id            INTEGER PRIMARY KEY AUTOINCREMENT,
            account_id          INTEGER NOT NULL,
            order_id            INTEGER,
            stock_code          TEXT NOT NULL,
            stock_name          TEXT,
            side                TEXT NOT NULL,
            trade_date          TEXT NOT NULL,
            trade_time          TEXT,
            price               REAL NOT NULL,
            quantity            INTEGER NOT NULL,
            amount              REAL NOT NULL,
            fee                 REAL DEFAULT 0.0,
            recommendation_id   TEXT,
            recommendation_type TEXT,
            news_score          REAL,
            created_at          TEXT NOT NULL
        )""",
    'idx_trades_acct': """
        CREATE INDEX IF NOT EXISTS ix_trades_acct
        ON sim_trades(account_id, trade_date)""",

    # ---------- 新闻 ----------
    'news_articles': """
        CREATE TABLE IF NOT EXISTS news_articles (
            news_id         INTEGER PRIMARY KEY AUTOINCREMENT,
            stock_code      TEXT,
            title           TEXT NOT NULL,
            source          TEXT,
            publish_time    TEXT,
            event_time      TEXT,
            url             TEXT,
            summary         TEXT,
            fetched_at      TEXT NOT NULL,
            content_hash    TEXT,
            is_duplicate    INTEGER DEFAULT 0,
            dup_of          INTEGER,
            is_expired      INTEGER DEFAULT 0
        )""",
    'idx_news_code': """
        CREATE INDEX IF NOT EXISTS ix_news_code
        ON news_articles(stock_code, publish_time)""",
    'idx_news_hash': """
        CREATE UNIQUE INDEX IF NOT EXISTS ux_news_hash
        ON news_articles(content_hash)
        WHERE content_hash IS NOT NULL""",

    'news_scores': """
        CREATE TABLE IF NOT EXISTS news_scores (
            score_id        INTEGER PRIMARY KEY AUTOINCREMENT,
            stock_code      TEXT NOT NULL,
            trade_date      TEXT NOT NULL,
            news_ids        TEXT,
            relevance       REAL,
            direction       TEXT,
            direction_strength REAL,
            credibility     REAL,
            timeliness      REAL,
            overall_score   REAL,
            verdict         TEXT,
            reasoning       TEXT,
            uncertainties   TEXT,
            risk_note       TEXT,
            model_name      TEXT,
            prompt_version  TEXT,
            scoring_time    TEXT NOT NULL,
            created_at      TEXT NOT NULL,
            is_latest       INTEGER DEFAULT 1
        )""",
    'idx_scores_code': """
        CREATE INDEX IF NOT EXISTS ix_scores_code
        ON news_scores(stock_code, trade_date)""",
}


def migrate(verbose=True):
    """幂等迁移：创建所有表/索引。返回变更摘要。"""
    con = sqlite3.connect(DB, timeout=30)
    cur = con.cursor()
    cur.execute("PRAGMA journal_mode=WAL")
    cur.execute("PRAGMA foreign_keys=ON")
    before = set(r[0] for r in cur.execute(
        "SELECT name FROM sqlite_master WHERE type IN ('table','index')"))
    results = []
    for name, ddl in DDL.items():
        try:
            cur.execute(ddl)
            results.append((name, 'ok'))
        except Exception as e:
            results.append((name, 'ERR: %s' % e))
    con.commit()
    after = set(r[0] for r in cur.execute(
        "SELECT name FROM sqlite_master WHERE type IN ('table','index')"))
    created = sorted(after - before)
    # schema_meta
    cur.execute("INSERT OR REPLACE INTO schema_meta VALUES (?,?,?)",
                ('schema_version', SCHEMA_VERSION, now()))
    con.commit()
    # 默认模拟账户
    cur.execute("SELECT COUNT(*) FROM sim_accounts")
    if cur.fetchone()[0] == 0:
        cur.execute(
            "INSERT INTO sim_accounts(account_name,initial_cash,cash,"
            "realized_pnl,created_at,updated_at) VALUES (?,?,?,?,?,?)",
            ('main_sim', 5000.0, 5000.0, 0.0, now(), now()))
        con.commit()
        results.append(('default_account:main_sim', 'created'))
    con.close()
    if verbose:
        print('  新建对象: %d' % len(created))
        for x in created:
            print('    + %s' % x)
        errs = [r for r in results if r[1].startswith('ERR')]
        if errs:
            print('  ❌ 错误:')
            for n, e in errs:
                print('    %s: %s' % (n, e))
    return dict(created=created, results=results,
                errors=[r for r in results if r[1].startswith('ERR')])


def verify():
    """验证表结构与行数"""
    con = sqlite3.connect(DB, timeout=30)
    cur = con.cursor()
    cur.execute("SELECT name FROM sqlite_master WHERE type='table' ORDER BY name")
    tabs = [r[0] for r in cur.fetchall()]
    print('\n  表清单 (%d):' % len(tabs))
    for t in tabs:
        cur.execute('SELECT COUNT(*) FROM "%s"' % t)
        n = cur.fetchone()[0]
        cur.execute('PRAGMA table_info("%s")' % t)
        cols = [r[1] for r in cur.fetchall()]
        print('    %-24s %7d 行  %2d 列' % (t, n, len(cols)))
    con.close()
    return tabs


if __name__ == '__main__':
    print('=' * 78)
    print('生产数据库扩展 v2')
    print('=' * 78)
    print('  DB: %s' % DB)
    r = migrate()
    verify()
    print('\n  迁移结果: %s' % ('PASS' if not r['errors'] else 'FAIL'))
    sys.exit(0 if not r['errors'] else 1)
