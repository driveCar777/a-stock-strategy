-- A 股单股策略追踪系统 · 数据底座
-- SQLite 3

PRAGMA journal_mode = WAL;
PRAGMA synchronous = NORMAL;

-- 股票基础资料（先手工维护，后续有 stock_basic 权限再同步）
CREATE TABLE IF NOT EXISTS stock_basic (
    ts_code     TEXT PRIMARY KEY,
    symbol      TEXT,
    name        TEXT,
    exchange    TEXT,
    board       TEXT,           -- main / gem / star / bse
    list_date   TEXT,
    source      TEXT DEFAULT 'manual',
    updated_at  TEXT
);

-- 分钟 K 线
CREATE TABLE IF NOT EXISTS minute_bars (
    ts_code     TEXT NOT NULL,
    freq        TEXT NOT NULL,          -- 1min/5min/15min/30min/60min
    trade_time  TEXT NOT NULL,          -- 'YYYY-MM-DD HH:MM:SS'
    trade_date  TEXT NOT NULL,          -- 'YYYY-MM-DD'
    open        REAL,
    high        REAL,
    low         REAL,
    close       REAL,
    vol         REAL,
    amount      REAL,
    source      TEXT DEFAULT 'stk_mins',
    fetched_at  TEXT,
    PRIMARY KEY (ts_code, freq, trade_time)
);
CREATE INDEX IF NOT EXISTS idx_min_code_date ON minute_bars (ts_code, freq, trade_date);
CREATE INDEX IF NOT EXISTS idx_min_date ON minute_bars (trade_date);

-- 日线（由分钟聚合，或无权限时用本地数据导入）
CREATE TABLE IF NOT EXISTS daily_bars (
    ts_code     TEXT NOT NULL,
    trade_date  TEXT NOT NULL,
    open        REAL,
    high        REAL,
    low         REAL,
    close       REAL,
    vol         REAL,
    amount      REAL,
    source      TEXT NOT NULL,          -- aggregated_from_1min / local_import / rt_k_snapshot
    adj_type    TEXT DEFAULT 'none',    -- none / qfq / hfq
    bar_count   INTEGER,                -- 聚合时用到的分钟根数
    created_at  TEXT,
    PRIMARY KEY (ts_code, trade_date)
);
CREATE INDEX IF NOT EXISTS idx_daily_date ON daily_bars (trade_date);

-- 集合竞价
CREATE TABLE IF NOT EXISTS auction_data (
    ts_code     TEXT NOT NULL,
    trade_date  TEXT NOT NULL,
    auction_type TEXT NOT NULL,         -- stk_auction / stk_auction_o / stk_auction_c
    open        REAL,
    high        REAL,
    low         REAL,
    close       REAL,
    vol         REAL,
    amount      REAL,
    vwap        REAL,
    pre_close   REAL,
    turnover_rate REAL,
    volume_ratio  REAL,
    float_share   REAL,
    source      TEXT,
    fetched_at  TEXT,
    PRIMARY KEY (ts_code, trade_date, auction_type)
);
CREATE INDEX IF NOT EXISTS idx_auction_date ON auction_data (trade_date);

-- 实时快照（rt_k / rt_min），每次采集追加，不覆盖
CREATE TABLE IF NOT EXISTS realtime_snapshots (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    ts_code     TEXT NOT NULL,
    snapshot_at TEXT NOT NULL,          -- 采集时刻
    kind        TEXT NOT NULL,          -- rt_k / rt_min
    trade_time  TEXT,                   -- rt_min 的分钟时间或 rt_k 的日期
    name        TEXT,
    pre_close   REAL,
    open        REAL,
    high        REAL,
    low         REAL,
    close       REAL,
    vol         REAL,
    amount      REAL,
    raw_json    TEXT
);
CREATE INDEX IF NOT EXISTS idx_rt_code_time ON realtime_snapshots (ts_code, snapshot_at);

-- 采集日志
CREATE TABLE IF NOT EXISTS data_sync_log (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    run_id      TEXT,
    api         TEXT NOT NULL,
    ts_code     TEXT,
    params      TEXT,
    started_at  TEXT,
    finished_at TEXT,
    ok          INTEGER,
    rows        INTEGER,
    code        INTEGER,
    message     TEXT,
    duration_ms INTEGER
);
CREATE INDEX IF NOT EXISTS idx_log_run ON data_sync_log (run_id);

-- 数据质量问题（异常不丢弃，记录在此）
CREATE TABLE IF NOT EXISTS data_issues (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    run_id      TEXT,
    ts_code     TEXT,
    trade_date  TEXT,
    freq        TEXT,
    issue_type  TEXT,       -- missing_minutes / duplicate / ohlc_invalid / price_outlier / order_desc / session_missing
    severity    TEXT,       -- warn / error
    detail      TEXT,
    created_at  TEXT
);
CREATE INDEX IF NOT EXISTS idx_issue_run ON data_issues (run_id);
