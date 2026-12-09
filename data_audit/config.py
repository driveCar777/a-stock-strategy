# -*- coding: utf-8 -*-
"""审计项目配置

Token 只从环境变量 TUSHARE_TOKEN 读取，绝不硬编码、绝不写入日志。
"""
import os

# ---- 服务地址（官方域名走 SNI 会断连，客户端内部直连 IP 并跳过 SNI）----
API_HOST = 'quantdata888.duckdns.org'
API_IP = '38.76.160.225'
API_PORT = 443

# ---- Token ----
TOKEN_ENV = 'TUSHARE_TOKEN'

# ---- 速率控制 ----
MIN_INTERVAL = 0.5      # 每次请求最小间隔（秒），文档建议 ≤200 次/分钟
REQUEST_TIMEOUT = 60
MAX_RETRIES = 2

# ---- 测试样本 ----
PRIMARY_CODE = '601398.SH'       # 工商银行（文档示例，流动性好）
FALLBACK_CODES = ['000001.SZ', '600000.SH', '000002.SZ']
HIST_MINS_START = '2026-01-05'   # 历史分钟仅支持 2026 年及以后

# ---- 目录 ----
BASE_DIR = os.path.dirname(os.path.abspath(__file__))
RESULTS_DIR = os.path.join(BASE_DIR, 'results')
LOGS_DIR = os.path.join(BASE_DIR, 'logs')

# ---- 单独购买权限（文档第三节）----
PURCHASABLE = {
    'stk_auction': '集合竞价',
    'stk_auction_o': '集合竞价',
    'stk_auction_c': '集合竞价',
    'rt_min': '实时分钟',
    'rt_etf_min': 'ETF实时分钟',
    'rt_etf_min_daily': 'ETF实时分钟',
    'stk_mins': '历史分钟',
    'hk_daily': '港股日线',
    'hk_adjfactor': '港股日线',
    'news': '新闻资讯',
    'major_news': '新闻资讯',
    'cctv_news': '新闻资讯',
}

# ---- 基础套餐 189 个接口（按文档第六节）----
BASE_INTERFACES = {
    '股票资料与交易日历': [
        'stock_basic', 'trade_cal', 'namechange', 'new_share', 'stock_company',
        'stk_managers', 'stk_rewards', 'bak_basic', 'bse_mapping', 'stock_st',
        'st', 'stock_hsgt', 'hk_basic', 'hk_tradecal', 'us_basic', 'us_tradecal',
    ],
    '行情因子与市场统计': [
        'daily', 'weekly', 'monthly', 'stk_weekly_monthly', 'stk_week_month_adj',
        'adj_factor', 'daily_basic', 'bak_daily', 'stk_limit', 'suspend_d',
        'daily_info', 'sz_daily_info', 'stk_factor', 'stk_factor_pro',
        'stk_nineturn', 'cyq_perf', 'cyq_chips', 'stk_ah_comparison',
    ],
    '指数与行业': [
        'index_basic', 'index_daily', 'index_weekly', 'index_monthly',
        'index_dailybasic', 'index_weight', 'index_classify', 'index_member_all',
        'idx_factor_pro', 'idx_anns', 'sw_daily', 'ci_daily', 'ci_index_member',
        'index_global', 'vix_index', 'mkt_idx_bmk',
    ],
    '财务报表与业绩': [
        'income', 'income_vip', 'balancesheet', 'balancesheet_vip', 'cashflow',
        'cashflow_vip', 'forecast', 'forecast_vip', 'express', 'express_vip',
        'dividend', 'fina_indicator', 'fina_indicator_vip', 'fina_audit',
        'fina_mainbz', 'fina_mainbz_vip', 'disclosure_date',
    ],
    '股东交易与融资融券': [
        'top10_holders', 'top10_floatholders', 'pledge_stat', 'pledge_detail',
        'repurchase', 'share_float', 'block_trade', 'stk_holdernumber',
        'stk_holdertrade', 'margin', 'margin_detail', 'margin_secs', 'slb_len',
        'hk_hold', 'ccass_hold_detail', 'hsgt_top10',
    ],
    '资金流向': [
        'moneyflow', 'moneyflow_ths', 'moneyflow_dc', 'moneyflow_cnt_ths',
        'moneyflow_ind_ths', 'moneyflow_ind_dc', 'moneyflow_mkt_dc',
        'moneyflow_hsgt',
    ],
    '板块题材与热榜': [
        'ths_index', 'ths_daily', 'ths_member', 'ths_hot', 'dc_index',
        'dc_daily', 'dc_member', 'dc_concept', 'dc_concept_cons', 'dc_hot',
        'tdx_index', 'tdx_daily', 'tdx_member', 'kpl_list', 'kpl_concept_cons',
    ],
    '龙虎榜涨跌停与市场动向': [
        'top_list', 'top_inst', 'hm_list', 'hm_detail', 'limit_list_ths',
        'limit_list_d', 'limit_step', 'limit_cpt_list', 'stk_shock',
        'stk_high_shock', 'stk_alert', 'report_rc', 'broker_recommend', 'stk_surv',
    ],
    '基金与ETF': [
        'fund_basic', 'fund_company', 'fund_manager', 'fund_daily', 'fund_adj',
        'fund_nav', 'fund_div', 'fund_portfolio', 'fund_factor_pro', 'fund_share',
        'etf_basic', 'etf_index', 'etf_share_size', 'etf_limit', 'etf_sh_cons',
        'etf_sz_cons',
    ],
    '期货期权贵金属外汇': [
        'fut_basic', 'fut_trade_cal', 'fut_daily', 'fut_daily_adj', 'fut_holding',
        'fut_wsr', 'fut_settle', 'fut_index_daily', 'fut_mapping',
        'fut_weekly_detail', 'fut_weekly_monthly', 'ft_limit', 'opt_basic',
        'opt_daily', 'sge_basic', 'sge_daily', 'fx_obasic', 'fx_daily',
    ],
    '债券与可转债': [
        'cb_basic', 'cb_daily', 'cb_issue', 'cb_call', 'cb_factor_pro',
        'cb_rate', 'cb_rating', 'cb_share', 'top10_cb_holders', 'bc_bestotcqt',
        'bc_otcqt', 'bond_blk', 'bond_blk_detail', 'repo_daily',
    ],
    '宏观经济与利率': [
        'eco_cal', 'cn_schedule', 'cn_gdp', 'cn_cpi', 'cn_ppi', 'cn_m',
        'sf_month', 'cn_pmi', 'shibor', 'shibor_quote', 'shibor_lpr', 'libor',
        'hibor', 'wz_index', 'gz_index', 'us_tycr', 'us_trycr', 'us_tbr',
        'us_tltr', 'us_trltr',
    ],
    '已停用': ['stk_account_old'],
}
