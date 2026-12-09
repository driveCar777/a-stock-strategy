# -*- coding: utf-8 -*-
"""项目配置

Token 只从环境变量 TUSHARE_TOKEN 读取，绝不硬编码、不写日志、不入库。
"""
import os

# ---------------- 服务地址 ----------------
API_HOST = 'quantdata888.duckdns.org'
API_IP = '38.76.160.225'
API_PORT = 443

# ---------------- Token ----------------
TOKEN_ENV = 'TUSHARE_TOKEN'

# ---------------- 请求控制 ----------------
MIN_INTERVAL = 0.5          # 秒/请求（文档：≤200 次/分钟）
REQUEST_TIMEOUT = 60
MAX_RETRIES = 3
MINUTE_PAGE_SIZE = 8000     # stk_mins 单次上限
MAX_PAGES = 50              # 防死循环

# ---------------- 路径 ----------------
BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DATA_DIR = os.path.join(BASE_DIR, 'data')
RAW_DIR = os.path.join(DATA_DIR, 'raw')          # 原始响应留存，不覆盖
DB_PATH = os.path.join(DATA_DIR, 'stock.db')
REPORT_DIR = os.path.join(BASE_DIR, 'reports')
SCHEMA_PATH = os.path.join(BASE_DIR, 'database', 'schema.sql')

# ---------------- 测试股票 ----------------
TEST_STOCKS = [
    ('601398.SH', '工商银行'),
    ('000001.SZ', '平安银行'),
    ('300750.SZ', '宁德时代'),
]

# ---------------- 历史范围 ----------------
HIST_START = '2026-01-01'      # stk_mins 仅支持 2026 年起
FREQS = ['1min', '5min', '15min', '30min', '60min']

# ---------------- 交易时段（用于缺失检测）----------------
SESSIONS = [('09:30', '11:30'), ('13:01', '15:00')]
# 1min 应有多少根：上午 121 根（09:30-11:30）+ 下午 120 根（13:01-15:00）= 241
EXPECTED_1MIN_PER_DAY = 241

# ---------------- 字段规范 ----------------
MINUTE_FIELDS = ['ts_code', 'trade_time', 'open', 'close', 'high', 'low', 'vol', 'amount']
AUCTION_FIELDS = ['ts_code', 'trade_date', 'close', 'open', 'high', 'low', 'vol', 'amount', 'vwap']
RTK_FIELDS = ['ts_code', 'name', 'pre_close', 'high', 'open', 'low', 'close', 'vol', 'amount']

# 价格/成交量异常阈值
PRICE_MIN = 0.01
VOL_MAX_SINGLE_MIN = 1e10     # 单分钟成交量上限（异常检测）


def get_token():
    """从环境变量读取 Token，缺失时返回 None"""
    t = os.environ.get(TOKEN_ENV, '').strip().strip('"').strip("'")
    return t or None


def mask_token(t):
    if not t:
        return '(空)'
    return t[:8] + '***' + t[-4:] if len(t) > 14 else t[:3] + '***'
