# -*- coding: utf-8 -*-
"""Tushare 兼容数据服务 —— Token 权限审计与数据能力检查

用法：
    set TUSHARE_TOKEN=tk_live_xxx
    python audit.py                # 完整审计
    python audit.py --quick        # 只测核心接口

设计要点：
  * Token 只从环境变量读取，任何输出都脱敏
  * 走 no-SNI 直连（该服务域名 SNI 会被中断），协议与 Tushare SDK 一致
  * 空数据 → EMPTY，参数错误 → PARAM_ERROR，明确未购买 → NO_PERMISSION
  * 每次请求间隔 ≥ MIN_INTERVAL 秒，串行执行
"""
import os
import sys
import json
import time
import socket
import ssl
import http.client
import traceback
import datetime

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import config as C

# 复用工作区已有的 pandas（不安装/升级任何包）
_WS = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
for p in (os.path.join(_WS, '.pylibs'), _WS):
    if p not in sys.path:
        sys.path.insert(0, p)

# ---------------------------------------------------------------- 日志

class Log:
    def __init__(self, path):
        os.makedirs(os.path.dirname(path), exist_ok=True)
        self.f = open(path, 'a', encoding='utf-8')

    def __call__(self, msg):
        line = '[%s] %s' % (datetime.datetime.now().strftime('%Y-%m-%d %H:%M:%S'), msg)
        print(line, flush=True)
        self.f.write(line + '\n')
        self.f.flush()

    def close(self):
        self.f.close()


# ---------------------------------------------------------------- Token

def load_token():
    tok = os.environ.get(C.TOKEN_ENV, '').strip().strip('"').strip("'")
    if not tok:
        return None
    return tok


def mask(tok):
    if not tok:
        return '(空)'
    if len(tok) <= 12:
        return tok[:4] + '***'
    return tok[:8] + '***' + tok[-4:]


# ---------------------------------------------------------------- HTTP 客户端

class Conn(http.client.HTTPSConnection):
    """跳过 SNI 的 HTTPS（该域名带 SNI 会被对端断开）"""

    def __init__(self, timeout=60):
        super().__init__(C.API_HOST, C.API_PORT, timeout=timeout)

    def connect(self):
        sock = socket.create_connection((C.API_IP, self.port), self.timeout)
        ctx = ssl.create_default_context()
        ctx.check_hostname = False
        ctx.verify_mode = ssl.CERT_NONE
        self.sock = ctx.wrap_socket(sock, server_hostname=None)


_last = [0.0]


def api_call(token, api_name, params=None, fields=''):
    """返回 (ok, data, err_kind, err_msg)"""
    body = json.dumps({
        'api_name': api_name,
        'token': token,
        'params': params or {},
        'fields': fields or '',
    }).encode('utf-8')

    last_err = None
    for attempt in range(C.MAX_RETRIES + 1):
        gap = C.MIN_INTERVAL - (time.time() - _last[0])
        if gap > 0:
            time.sleep(gap)
        try:
            c = Conn(C.REQUEST_TIMEOUT)
            c.request('POST', '/', body=body, headers={'Content-Type': 'application/json'})
            r = c.getresponse()
            raw = r.read()
            c.close()
            _last[0] = time.time()
            js = json.loads(raw)
            if js.get('code') == 0:
                return True, js.get('data'), None, None
            msg = str(js.get('msg') or '')
            code = js.get('code')
            last_err = (code, msg)
            low = msg.lower()
            # 明确未购买 / 无权限 —— 立即返回，不重试
            if 'not purchased' in low or 'not allowed' in low and 'api' in low:
                return False, None, 'NO_PERMISSION', msg
            if 'invalid token' in low or 'token' in low and ('invalid' in low or 'expired' in low):
                return False, None, 'AUTH_ERROR', msg
            if '每分钟' in msg or '频繁' in msg or 'limit' in low:
                time.sleep(3 + attempt * 3)
                continue
            # 参数错误
            if '参数' in msg or 'parameter' in low or 'param' in low:
                return False, None, 'PARAM_ERROR', msg
            # 其他业务错误（如数据未同步、无数据）
            return False, None, 'BIZ_ERROR', msg
        except Exception as e:
            _last[0] = time.time()
            last_err = ('EXC', repr(e))
            time.sleep(1.5 + attempt)
    code, msg = last_err if last_err else ('?', '?')
    kind = 'NETWORK_ERROR' if code == 'EXC' else 'UNKNOWN_ERROR'
    return False, None, kind, str(msg)


# ---------------------------------------------------------------- 参数构造

def param_set(name):
    """给接口生成候选参数列表（按优先级），首个成功即采用"""
    code = C.PRIMARY_CODE
    td = C.TRADE_DATE
    hist_start = C.HIST_MINS_START
    sets = []

    # 单独权限接口，按文档参数
    if name == 'stk_auction':
        sets = [dict(ts_code=code, trade_date=td), dict(trade_date=td)]
    elif name in ('stk_auction_o', 'stk_auction_c'):
        sets = [dict(trade_date=td), dict(ts_code=code, trade_date=td)]
    elif name == 'rt_min':
        sets = [dict(ts_code=code, freq='1MIN')]
    elif name == 'stk_mins':
        sets = [dict(ts_code=code, freq='1min',
                     start_date=hist_start + ' 09:00:00',
                     end_date='%s-%s-%s 15:30:00' % (td[:4], td[4:6], td[6:])),
                dict(ts_code=code, freq='1min', start_date=hist_start, end_date=td)]
    elif name == 'rt_etf_min':
        sets = [dict(ts_code='510300.SH', freq='1MIN')]
    elif name == 'rt_etf_min_daily':
        sets = [dict(ts_code='510300.SH')]
    elif name in ('hk_daily', 'hk_adjfactor'):
        sets = [dict(ts_code='00700.HK', start_date='20260801', end_date='20260830')]
    elif name == 'news':
        sets = [dict(start_date='2026-08-30 09:00:00', end_date='2026-08-30 10:00:00', src='sina'),
                dict(start_date='2026-08-30', end_date='2026-08-31')]
    elif name in ('major_news', 'cctv_news'):
        sets = [dict(start_date='2026-08-30 09:00:00', end_date='2026-08-30 18:00:00'),
                dict(date='20260830')]
    # 基础套餐：按类猜测（多组候选，逐个尝试）
    elif name in ('stock_basic', 'hk_basic', 'us_basic', 'etf_basic', 'fund_basic',
                  'cb_basic', 'fut_basic', 'opt_basic', 'sge_basic', 'fx_obasic',
                  'index_basic', 'index_classify', 'fund_company'):
        sets = [dict(exchange='', list_status='L'), dict(), dict(list_status='L')]
    elif name in ('trade_cal', 'hk_tradecal', 'us_tradecal', 'fut_trade_cal'):
        sets = [dict(exchange='SSE', start_date='20261101', end_date=td),
                dict(start_date='20261101', end_date=td)]
    elif name in ('namechange', 'stk_managers', 'stk_rewards', 'stk_company',
                  'stock_company', 'stk_holdernumber', 'stk_holdertrade',
                  'pledge_stat', 'pledge_detail', 'repurchase', 'share_float',
                  'dividend', 'top10_holders', 'top10_floatholders', 'forecast',
                  'express', 'income', 'balancesheet', 'cashflow', 'fina_indicator',
                  'fina_audit', 'fina_mainbz', 'disclosure_date', 'stk_surv',
                  'report_rc', 'broker_recommend', 'stk_shock', 'stk_high_shock',
                  'stk_alert', 'idx_anns', 'stk_factor', 'stk_factor_pro',
                  'stk_nineturn', 'cyq_perf', 'cyq_chips', 'stk_ah_comparison',
                  'stk_weekly_monthly', 'stk_week_month_adj', 'daily_basic',
                  'adj_factor', 'daily', 'weekly', 'monthly', 'bak_daily', 'bak_basic',
                  'stk_limit', 'suspend_d', 'margin', 'margin_detail', 'margin_secs',
                  'block_trade', 'hk_hold', 'hsgt_top10', 'moneyflow',
                  'moneyflow_ths', 'moneyflow_dc', 'ccass_hold_detail',
                  'slb_len', 'top10_cb_holders', 'cb_share', 'fund_share',
                  'etf_share_size', 'fund_adj', 'fund_div', 'fund_portfolio',
                  'fund_factor_pro', 'etf_limit', 'etf_index'):
        sets = [dict(ts_code=code, start_date='20260801', end_date=td),
                dict(ts_code=code, trade_date=td),
                dict(ts_code=code)]
    elif name in ('moneyflow_hsgt', 'moneyflow_mkt_dc', 'moneyflow_cnt_ths',
                  'moneyflow_ind_ths', 'moneyflow_ind_dc', 'limit_list_ths',
                  'limit_list_d', 'limit_step', 'limit_cpt_list', 'top_list',
                  'top_inst', 'hm_list', 'hm_detail', 'kpl_list', 'kpl_concept_cons',
                  'dc_hot', 'ths_hot', 'daily_info', 'sz_daily_info', 'index_daily',
                  'index_weekly', 'index_monthly', 'index_dailybasic',
                  'index_weight', 'index_member_all', 'idx_factor_pro', 'sw_daily',
                  'ci_daily', 'ci_index_member', 'index_global', 'vix_index',
                  'mkt_idx_bmk', 'ths_index', 'ths_daily', 'ths_member',
                  'dc_index', 'dc_daily', 'dc_member', 'dc_concept',
                  'dc_concept_cons', 'tdx_index', 'tdx_daily', 'tdx_member',
                  'fund_daily', 'fund_nav', 'cb_daily', 'cb_issue', 'cb_call',
                  'cb_factor_pro', 'cb_rate', 'cb_rating', 'bond_blk',
                  'bond_blk_detail', 'repo_daily', 'bc_bestotcqt', 'bc_otcqt',
                  'fut_daily', 'fut_daily_adj', 'fut_holding', 'fut_wsr',
                  'fut_settle', 'fut_index_daily', 'fut_mapping',
                  'fut_weekly_detail', 'fut_weekly_monthly', 'ft_limit',
                  'opt_daily', 'sge_daily', 'fx_daily', 'stock_st', 'st',
                  'stock_hsgt', 'new_share', 'bse_mapping', 'eco_cal',
                  'cn_schedule', 'cn_gdp', 'cn_cpi', 'cn_ppi', 'cn_m', 'sf_month',
                  'cn_pmi', 'shibor', 'shibor_quote', 'shibor_lpr', 'libor',
                  'hibor', 'wz_index', 'gz_index', 'us_tycr', 'us_trycr',
                  'us_tbr', 'us_tltr', 'us_trltr', 'fund_manager'):
        sets = [dict(trade_date=td), dict(start_date='20261101', end_date=td), dict()]
    else:
        sets = [dict(ts_code=code, trade_date=td),
                dict(trade_date=td),
                dict(ts_code=code, start_date='20260801', end_date=td),
                dict()]
    return sets


# ---------------------------------------------------------------- 单接口测试

def test_interface(token, name, category, log):
    t0 = datetime.datetime.now()
    params_used = None
    row_count = 0
    columns = []
    status = 'UNKNOWN_ERROR'
    err_type = ''
    err_msg = ''
    conclusion = ''

    for params in param_set(name):
        ok, data, ekind, emsg = api_call(token, name, params)
        if ok:
            params_used = params
            items = (data or {}).get('items') or []
            columns = (data or {}).get('fields') or []
            row_count = len(items)
            if row_count > 0:
                status, conclusion = 'PASS', '调用成功且有数据'
            else:
                status, conclusion = 'EMPTY', '调用成功但返回 0 行'
            break
        # 未购买 / 鉴权失败：不再换参数重试
        if ekind in ('NO_PERMISSION', 'AUTH_ERROR', 'NETWORK_ERROR'):
            params_used = params
            status = ekind
            err_type = ekind
            err_msg = str(emsg)[:300]
            conclusion = {'NO_PERMISSION': '接口未购买',
                          'AUTH_ERROR': 'Token 鉴权失败',
                          'NETWORK_ERROR': '网络/连接异常'}[ekind]
            break
        # 参数错误：记录下来，继续尝试下一组参数
        params_used = params
        err_type = ekind or 'UNKNOWN_ERROR'
        err_msg = str(emsg)[:300]

    if status == 'UNKNOWN_ERROR' and err_type:
        if err_type == 'PARAM_ERROR':
            status, conclusion = 'PARAM_ERROR', '所有候选参数均被拒绝'
        elif err_type == 'BIZ_ERROR':
            msg = (err_msg or '').lower()
            if any(k in err_msg for k in ('数据正在同步', '不可读取', '不可用',
                                          '暂无符合', '稍后重试', '未开盘', '无数据',
                                          'no data', 'not available')):
                status, conclusion = 'EMPTY', '接口有权限，但当前时点无数据'
            else:
                status, conclusion = 'UNKNOWN_ERROR', '业务错误：' + err_msg[:80]
        else:
            status = err_type

    rec = dict(
        interface_name=name,
        category=category,
        permission_type='单独购买' if name in C.PURCHASABLE else '基础套餐',
        status=status,
        test_time=t0.strftime('%Y-%m-%d %H:%M:%S'),
        duration_ms=int((datetime.datetime.now() - t0).total_seconds() * 1000),
        test_params=json.dumps(params_used or {}, ensure_ascii=False),
        row_count=row_count,
        columns=','.join(columns[:12]),
        error_type=err_type,
        error_message=err_msg,
        conclusion=conclusion,
    )
    log('%-28s %-14s %-8s rows=%-5d %s' % (name, category[:12], status, row_count, conclusion))
    return rec


# ---------------------------------------------------------------- 主流程

def main():
    os.makedirs(C.RESULTS_DIR, exist_ok=True)
    os.makedirs(C.LOGS_DIR, exist_ok=True)
    log = Log(os.path.join(C.LOGS_DIR, 'audit.log'))
    quick = '--quick' in sys.argv

    log('=' * 70)
    log('Tushare 兼容服务 Token 权限审计  开始')
    log('=' * 70)

    token = load_token()
    if not token:
        msg = ('未检测到环境变量 %s。\n\n'
               '请在 PowerShell 中执行：\n'
               '    [Environment]::SetEnvironmentVariable("TUSHARE_TOKEN", "你的完整Token", "User")\n'
               '然后重新打开终端，或在当前窗口执行：\n'
               '    $env:TUSHARE_TOKEN = "你的完整Token"\n'
               '再运行：python audit.py') % C.TOKEN_ENV
        log('缺少 Token，终止。')
        print('\n' + msg)
        return 2

    log('Token 已载入：%s（已脱敏）' % mask(token))

    # ---- 第一阶段：Token 状态 ----
    log('--- 第一阶段：Token 状态 ---')
    ok, data, ekind, emsg = api_call(token, 'token_status', {})
    if not ok:
        log('token_status 查询失败：%s %s' % (ekind, emsg))
        print('\nToken 状态查询失败，终止审计。错误：%s' % emsg)
        return 3

    fields = data.get('fields') or []
    items = data.get('items') or []
    status_dict = dict(zip(fields, items[0])) if items else {}
    safe = {k: (mask(str(v)) if 'token' in k.lower() else v) for k, v in status_dict.items()}
    with open(os.path.join(C.RESULTS_DIR, 'token_status.json'), 'w', encoding='utf-8') as f:
        json.dump(safe, f, ensure_ascii=False, indent=2)

    log('状态=%s 产品=%s 有效期=%s 剩余=%s'
        % (safe.get('status'), safe.get('product_code'),
           safe.get('duration_code'), safe.get('remaining_text')))
    print('\n=== Token 状态 ===')
    for k, v in safe.items():
        print('  %-20s %s' % (k, v))

    st = str(safe.get('status') or '')
    if st == 'pending_activation':
        print('\nToken 尚未激活，停止接口测试。')
        log('Token 未激活，终止')
        return 4
    if st in ('expired', 'revoked'):
        print('\nToken 已%s，停止接口测试。' % ('过期' if st == 'expired' else '吊销'))
        log('Token %s，终止' % st)
        return 5

    # ---- 第二阶段：接口审计 ----
    log('--- 第二阶段：接口权限审计 ---')
    targets = []
    for cat, names in C.BASE_INTERFACES.items():
        for n in names:
            targets.append((n, cat))
    for n, cat in C.PURCHASABLE.items():
        if n not in [t[0] for t in targets]:
            targets.append((n, cat))

    if quick:
        core = ['daily', 'adj_factor', 'daily_basic', 'stk_limit', 'stock_basic',
                'trade_cal', 'stk_mins', 'rt_min', 'stk_auction', 'stk_auction_o',
                'stk_auction_c', 'moneyflow', 'cyq_chips', 'top_list']
        targets = [(n, c) for n, c in targets if n in core]

    log('待测接口 %d 个，预计耗时 %.0f 分钟' % (len(targets), len(targets) * 1.2 / 60))

    results = []
    auth_fail = 0
    for i, (name, cat) in enumerate(targets, 1):
        rec = test_interface(token, name, cat, log)
        results.append(rec)
        if rec['status'] == 'AUTH_ERROR':
            auth_fail += 1
            if auth_fail >= 3:
                log('连续鉴权失败，提前终止')
                break
        time.sleep(0.2)

    # ---- 报告 ----
    log('--- 生成报告 ---')
    with open(os.path.join(C.RESULTS_DIR, 'interface_audit.json'), 'w', encoding='utf-8') as f:
        json.dump(results, f, ensure_ascii=False, indent=2)

    import pandas as pd
    df = pd.DataFrame(results)
    csv_cols = ['interface_name', 'category', 'permission_type', 'status', 'test_time',
                'test_params', 'row_count', 'columns', 'error_type', 'error_message',
                'conclusion']
    df[csv_cols].to_csv(os.path.join(C.RESULTS_DIR, 'interface_audit.csv'),
                        index=False, encoding='utf-8-sig')

    # 统计
    cnt = df['status'].value_counts().to_dict()
    total = len(df)

    lines = []
    lines.append('# Tushare 兼容服务 · Token 权限审计报告\n')
    lines.append('审计时间：%s\n' % datetime.datetime.now().strftime('%Y-%m-%d %H:%M:%S'))
    lines.append('## 一、Token 状态\n')
    for k, v in safe.items():
        lines.append('- **%s**：%s' % (k, v))
    lines.append('')
    lines.append('## 二、测试统计\n')
    lines.append('| 状态 | 数量 |\n|---|---|')
    lines.append('| 测试接口总数 | %d |' % total)
    for s in ['PASS', 'EMPTY', 'NO_PERMISSION', 'PARAM_ERROR', 'AUTH_ERROR',
              'NETWORK_ERROR', 'UNKNOWN_ERROR']:
        lines.append('| %s | %d |' % (s, cnt.get(s, 0)))
    lines.append('')

    lines.append('## 三、各类别权限情况\n')
    lines.append('| 类别 | 测试数 | PASS | EMPTY | NO_PERMISSION | 其他 |')
    lines.append('|---|---|---|---|---|---|')
    for cat, g in df.groupby('category'):
        vc = g['status'].value_counts()
        other = len(g) - sum(vc.get(k, 0) for k in ('PASS', 'EMPTY', 'NO_PERMISSION'))
        lines.append('| %s | %d | %d | %d | %d | %d |'
                     % (cat, len(g), vc.get('PASS', 0), vc.get('EMPTY', 0),
                        vc.get('NO_PERMISSION', 0), other))
    lines.append('')

    passed = df[df.status == 'PASS']['interface_name'].tolist()
    lines.append('## 四、可正常使用的接口（%d 个）\n' % len(passed))
    lines.append(', '.join('`%s`' % x for x in passed) if passed else '（无）')
    lines.append('')

    empty = df[df.status == 'EMPTY']['interface_name'].tolist()
    lines.append('## 五、有权限但当前无数据（%d 个）\n' % len(empty))
    lines.append(', '.join('`%s`' % x for x in empty) if empty else '（无）')
    lines.append('')

    noperm = df[df.status == 'NO_PERMISSION']['interface_name'].tolist()
    lines.append('## 六、无权限接口（%d 个）\n' % len(noperm))
    lines.append(', '.join('`%s`' % x for x in noperm[:120]) if noperm else '（无）')
    if len(noperm) > 120:
        lines.append('\n（另有 %d 个，见 CSV）' % (len(noperm) - 120))
    lines.append('')

    lines.append('## 七、需要进一步核实\n')
    unk = df[df.status.isin(['UNKNOWN_ERROR', 'PARAM_ERROR', 'NETWORK_ERROR'])]
    if len(unk):
        lines.append('| 接口 | 状态 | 说明 |\n|---|---|---|')
        for _, r in unk.iterrows():
            lines.append('| %s | %s | %s |' % (r['interface_name'], r['status'],
                                               str(r['error_message'])[:80]))
    else:
        lines.append('（无）')
    lines.append('')

    with open(os.path.join(C.RESULTS_DIR, 'audit_summary.md'), 'w', encoding='utf-8') as f:
        f.write('\n'.join(lines))

    failed = df[df.status != 'PASS'][['interface_name', 'category', 'status', 'error_message']]
    fl = ['# 非 PASS 接口明细\n', '共 %d 个\n' % len(failed)]
    fl.append('| 接口 | 类别 | 状态 | 错误 |\n|---|---|---|---|')
    for _, r in failed.iterrows():
        fl.append('| %s | %s | %s | %s |' % (r['interface_name'], r['category'],
                                             r['status'], str(r['error_message'])[:100]))
    with open(os.path.join(C.RESULTS_DIR, 'failed_interfaces.md'), 'w', encoding='utf-8') as f:
        f.write('\n'.join(fl))

    log('报告已生成到 %s' % C.RESULTS_DIR)
    print('\n=== 审计完成 ===')
    for s in ['PASS', 'EMPTY', 'NO_PERMISSION', 'PARAM_ERROR', 'AUTH_ERROR',
              'NETWORK_ERROR', 'UNKNOWN_ERROR']:
        print('  %-16s %d' % (s, cnt.get(s, 0)))
    log.close()
    return 0


if __name__ == '__main__':
    # 测试基准日：最近一个已结束的交易日
    C.TRADE_DATE = '20261208'
    C.PRICE_DATE = '20261208'
    sys.exit(main())
