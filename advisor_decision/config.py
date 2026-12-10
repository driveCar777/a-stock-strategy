# -*- coding: utf-8 -*-
"""配置读取：环境变量优先，不硬编码任何密钥"""
import os

BASE = r'D:\DeepseekHarness\股票分析投资'

# ---------- 路径 ----------
DATA_DIR = os.environ.get('ADVISOR_DATA_DIR', os.path.join(BASE, 'advisor_data'))
DB_PATH = os.environ.get('ADVISOR_DB_PATH', os.path.join(DATA_DIR, 'advisor.db'))
LOG_DIR = os.path.join(DATA_DIR, 'logs')

# ---------- 密钥（只读环境变量）----------
# 标准名称：DEEPSEEK_API_KEY
# 兼容名称：DeepseekAPI（用户实际配置的名称，Windows 环境变量名不区分大小写，
#           但两者是不同名字，因此按优先级依次尝试）
DEEPSEEK_KEY_NAMES = ('DEEPSEEK_API_KEY', 'DeepseekAPI', 'DEEPSEEK_KEY')


def get_deepseek_key():
    """DeepSeek API Key，只从环境变量读取（多个候选名，取第一个非空）"""
    for name in DEEPSEEK_KEY_NAMES:
        v = os.environ.get(name, '').strip()
        if v:
            return v
    return ''


def get_deepseek_key_source():
    """返回实际使用的环境变量名（用于诊断，不返回值）"""
    for name in DEEPSEEK_KEY_NAMES:
        if os.environ.get(name, '').strip():
            return name
    return None


def has_deepseek():
    return bool(get_deepseek_key())


def mask(key):
    if not key:
        return '(未配置)'
    if len(key) <= 12:
        return '***'
    return key[:4] + '*' * (len(key) - 8) + key[-4:]


# ---------- DeepSeek API 参数 ----------
DEEPSEEK_BASE_URL = os.environ.get('DEEPSEEK_BASE_URL', 'https://api.deepseek.com')
DEEPSEEK_MODEL = os.environ.get('DEEPSEEK_MODEL', 'deepseek-chat')
DEEPSEEK_TIMEOUT = int(os.environ.get('DEEPSEEK_TIMEOUT', '30'))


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
