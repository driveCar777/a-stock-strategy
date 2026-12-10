# -*- coding: utf-8 -*-
"""配置读取：环境变量优先，不硬编码任何密钥"""
import os

BASE = r'D:\DeepseekHarness\股票分析投资'

# ---------- 路径 ----------
DATA_DIR = os.environ.get('ADVISOR_DATA_DIR', os.path.join(BASE, 'advisor_data'))
DB_PATH = os.environ.get('ADVISOR_DB_PATH', os.path.join(DATA_DIR, 'advisor.db'))
LOG_DIR = os.path.join(DATA_DIR, 'logs')

# ---------- 密钥（只读环境变量）----------
def get_deepseek_key():
    """DeepSeek API Key，只从环境变量读取"""
    return os.environ.get('DEEPSEEK_API_KEY', '').strip()


def has_deepseek():
    return bool(get_deepseek_key())


def mask(key):
    if not key:
        return '(未配置)'
    if len(key) <= 12:
        return '***'
    return key[:4] + '*' * (len(key) - 8) + key[-4:]


def get_moect_keys_path():
    return os.environ.get(
        'MOECT_KEYS',
        os.path.join(os.environ.get('LOCALAPPDATA', ''),
                     'Moect', 'archives', '233041016a72dac4', 'keys.json'))


def get_tushare_token_file():
    return os.environ.get('TUSHARE_TOKEN_FILE', r'E:\A股数据\20261206\卡号.txt')


def get_serverchan_key():
    return os.environ.get('SERVERCHAN_KEY', '').strip()


# ---------- 消息分类参数 ----------
RECO_WINDOW_START = '09:00'
RECO_WINDOW_END = '09:45'

# ---------- 运行模式 ----------
def is_test_mode():
    return os.environ.get('ADVISOR_MODE', 'prod').lower() == 'test'


def ensure_dirs():
    os.makedirs(DATA_DIR, exist_ok=True)
    os.makedirs(LOG_DIR, exist_ok=True)
