# -*- coding: utf-8 -*-
r"""phase2d 任务B + 任务C：买入延迟模拟 + 前5分钟最高价压力测试

严格遵守：
  * T0 = 消息送达后不加额外延迟，但仍等待下一根完整分钟K线
  * T30/T70 = 送达时间 + 延迟，再取其后第一根完整K线（不统一加一根）
  * 下一根K线开盘价 = 模拟参考成交价，不等于保证成交
  * 保留全部：未成交/不可验证/数据缺失
  * T+1：当日买入不得当日卖出
  * 同一K线内止盈止损先后未知 -> same_bar_order_unknown
  * 费率参数化，同时输出毛收益和净收益
"""
import os
import sys
import csv
import zipfile
import datetime

WS = r'D:\DeepseekHarness\股票分析投资'
sys.path.insert(0, WS)
sys.path.insert(0, os.path.join(WS, '.pylibs'))
sys.path.insert(0, r'C:\Users\Phoenix\.pylibs')
import pandas as pd

WH = r'E:\A股量化数据仓库\01_原始数据\百度网盘_2000-26.4'
WH_YEARLY = os.path.join(WH, r'A股_分时数据_沪深\1分钟_按年汇总')
PROD_MIN = r'E:\A股数据\1min_全市场'
LEDGER = os.path.join(WS, 'research', 'phase2d', 'history_ledger')
os.makedirs(LEDGER, exist_ok=True)

# ---------- 费率（假设，非真实账户费率）----------
FEES = dict(
    commission_rate=0.0001,   # 万1
    commission_min=5.0,       # 最低佣金(元)
    stamp_sell=0.001,         # 印花税(卖出)
    transfer_rate=0.00001,    # 过户费
    slippage=0.001,           # 滑点(单边)
)
FEE_NOTE = '假设费率，非真实账户费率'

DELAYS = [0, 30, 70, 90, 150, 300]   # 秒


# ============ 分钟/日线数据访问（带持久缓存）============
_zip_handles = {}
_year_members = {}
_daily_cache = {}
_min_cache = {}


def _get_zip(year):
    if year not in _zip_handles:
        p = os.path.join(WH_YEARLY, '%d_1min.zip' % year)
        if os.path.exists(p):
            _zip_handles[year] = zipfile.ZipFile(p)
            _year_members[year] = set(_zip_handles[year].namelist())
        else:
            _zip_handles[year] = None
            _year_members[year] = set()
    return _zip_handles[year]


def load_year_stock(code6, year):
    """一次性读取某股票整年分钟数据，返回 {d8: DataFrame}"""
    key = (code6, year)
    if key in _min_cache:
        return _min_cache[key]
    pref = ('sh' if code6.startswith('6') else 'sz') + code6
    out = {}
    if year >= 2026:
        p = os.path.join(PROD_MIN,
                         code6 + ('.SH' if code6.startswith('6') else '.SZ') + '.parquet')
        if os.path.exists(p):
            import pyarrow.parquet as pq
            raw = pq.read_table(p).to_pandas()
            raw['d8'] = raw['trade_time'].astype(str).str[:10].str.replace('-', '')
            raw['hour_min'] = raw['trade_time'].astype(str).str[11:16]
            for d8, g in raw.groupby('d8'):
                g = g.sort_values('hour_min').reset_index(drop=True)
                out[d8] = g[['hour_min', 'open', 'high', 'low', 'close', 'vol', 'amount']]
    else:
        z = _get_zip(year)
        if z is None:
            _min_cache[key] = out
            return out
        member = '%s_%d.csv' % (pref, year)
        if member not in _year_members.get(year, set()):
            _min_cache[key] = out
            return out
        raw = z.read(member).decode('utf-8-sig')
        rows = []
        for ln in raw.splitlines()[1:]:
            p2 = ln.split(',')
            if len(p2) < 10:
                continue
            t = p2[0].strip()
            try:
                if '/' in t:
                    dp, hp = t.split(' ')
                    d8 = dp.replace('/', '')
                else:
                    dp, hp = t.split(' ')
                    d8 = dp.replace('-', '')
                rows.append((d8, hp[:5], float(p2[3]), float(p2[5]),
                             float(p2[6]), float(p2[4]), float(p2[7]), float(p2[8])))
            except (ValueError, IndexError):
                continue
        df = pd.DataFrame(rows, columns=['d8', 'hour_min', 'open', 'high',
                                         'low', 'close', 'vol', 'amount'])
        for d8, g in df.groupby('d8'):
            out[d8] = g.sort_values('hour_min').reset_index(drop=True)
    _min_cache[key] = out
    return out


def get_bars(code6, d8s):
    """返回 {d8: DataFrame}，缺失的键不出现"""
    res = {}
    by_year = {}
    for d8 in d8s:
        by_year.setdefault(int(d8[:4]), []).append(d8)
    for y, ds in by_year.items():
        yr = load_year_stock(code6, y)
        for d8 in ds:
            if d8 in yr and len(yr[d8]):
                res[d8] = yr[d8]
    return res


def add_days(d8, n, cal_sorted, cal_idx):
    i = cal_idx.get(d8)
    if i is None:
        return None
    j = i + n
    return cal_sorted[j] if j < len(cal_sorted) else None


# ============ 成交模拟 ============
def hms_to_sec(hms):
    parts = hms.split(':')
    h = int(parts[0])
    m = int(parts[1])
    s = int(parts[2]) if len(parts) > 2 else 0
    return h * 3600 + m * 60 + s


def hm_to_sec(hm):
    h, m = hm.split(':')
    return int(h) * 3600 + int(m) * 60


def time_to_hm(sec):
    sec = int(sec)
    return '%02d:%02d' % (sec // 3600, (sec % 3600) // 60)


def simulate_fill(bars_df, arrival_sec, delay_sec):
    """返回 (fill_bar_idx, fill_hm, fill_price, state)

    规则：target = arrival + delay；取第一根 start_sec > target 的K线开盘价
    """
    target = arrival_sec + delay_sec
    hm_list = bars_df['hour_min'].tolist()
    for i, hm in enumerate(hm_list):
        if hm_to_sec(hm) > target:
            return i, hm, float(bars_df.iloc[i]['open']), 'simulated_fill'
    return None, None, None, 'no_bar_after'


# ============ 收益计算 ============
def fee_buy(amount):
    return max(amount * FEES['commission_rate'], FEES['commission_min']) + \
        amount * FEES['transfer_rate']


def fee_sell(amount):
    return max(amount * FEES['commission_rate'], FEES['commission_min']) + \
        amount * FEES['transfer_rate'] + amount * FEES['stamp_sell']


def pct(a, b):
    if a is None or b is None or b == 0:
        return None
    return a / b - 1


# ============ 主流程 ============
def main():
    print('=' * 86)
    print('任务B+C：延迟模拟 + 前5分钟压力测试')
    print('=' * 86)

    m = pd.read_csv(os.path.join(LEDGER, 'recommendation_market_mapping.csv'),
                    encoding='utf-8-sig', dtype=str)
    cal = pd.read_csv(os.path.join(LEDGER, 'trading_calendar.csv'),
                      encoding='utf-8-sig', dtype=str)['trade_date'].tolist()
    cal_sorted = sorted(cal)
    cal_idx = {d: i for i, d in enumerate(cal_sorted)}

    prim = m[(m['is_primary_trade'] == 'True') &
             (m['mapping_status'] == 'ok')].copy()
    print('  唯一交易样本: %d' % len(prim))

    b_rows = []
    c_rows = []

    for n, (_, r) in enumerate(prim.iterrows(), 1):
        code = r['stock_code']
        d8 = str(r['target_trade_date']).replace('-', '')
        # 关键：必须使用秒级到达时间，否则 T30/T70 无法区分
        if r['message_type'] == 'D_晚间_次日预告':
            arrival_hms = '09:25:00'
            ref_hm = '09:25'
        else:
            arrival_hms = str(r['message_hms'])   # 完整 HH:MM:SS
            ref_hm = arrival_hms[:5]
        if arrival_hms in ('nan', ''):
            arrival_hms = str(r['trade_reference_hm']) + ':00'
        arrival_sec = hms_to_sec(arrival_hms)
        prev_close = float(r['prev_close']) if r['prev_close'] not in ('', 'nan') else None
        limit_ratio = float(r['limit_ratio']) if r['limit_ratio'] not in ('', 'nan') else 0.10
        limit_price = None
        if prev_close:
            limit_price = round(prev_close * (1 + limit_ratio) + 1e-9, 2)

        # 需要 D0, D1, D3, D5 的日线
        d1 = add_days(d8, 1, cal_sorted, cal_idx)
        d3 = add_days(d8, 3, cal_sorted, cal_idx)
        d5 = add_days(d8, 5, cal_sorted, cal_idx)
        want = [x for x in [d8, d1, d3, d5] if x]
        bars = get_bars(code, want)

        if d8 not in bars:
            for dl in DELAYS:
                b_rows.append(dict(
                    message_id=r['message_id'], target_trade_date=d8,
                    stock_code=code, stock_name=r['stock_name'],
                    message_type=r['message_type'], delay_sec=dl,
                    fill_state='no_d0_minute_data', fill_hm='', fill_price='',
                    gross_d0='', gross_d1_open='', gross_d1_close='',
                    gross_d3='', gross_d5='', net_d1_close='',
                    note='D0分钟数据缺失',
                ))
            continue

        d0 = bars[d8]
        # ---- 任务B：延迟模拟 ----
        for dl in DELAYS:
            idx, fhm, fpx, state = simulate_fill(d0, arrival_sec, dl)
            row = dict(
                message_id=r['message_id'], target_trade_date=d8,
                stock_code=code, stock_name=r['stock_name'],
                message_type=r['message_type'], delay_sec=dl,
                arrival_time=r['available_time'],
                arrival_hms=arrival_hms,
                fill_state=state, fill_hm=fhm or '', fill_price='',
                open_930=float(d0.iloc[0]['open']),
                premium_vs_open='', premium_vs_open_pct='',
                wait_sec='', note='',
            )
            if state == 'simulated_fill':
                # 涨停无法验证
                if limit_price and fpx >= limit_price - 0.005:
                    row['fill_state'] = 'limit_up_unverifiable'
                    row['fill_price'] = fpx
                    row['note'] = '模拟价已触及涨停，无法验证能否成交'
                else:
                    row['fill_price'] = fpx
                    row['wait_sec'] = hm_to_sec(fhm) - arrival_sec
                    row['premium_vs_open'] = fpx - row['open_930']
                    row['premium_vs_open_pct'] = pct(fpx, row['open_930'])
                    # 收益
                    d0_close = float(d0.iloc[-1]['close'])
                    row['gross_d0'] = pct(d0_close, fpx)
                    if d1 and d1 in bars:
                        row['gross_d1_open'] = pct(float(bars[d1].iloc[0]['open']), fpx)
                        row['gross_d1_close'] = pct(float(bars[d1].iloc[-1]['close']), fpx)
                    if d3 and d3 in bars:
                        row['gross_d3'] = pct(float(bars[d3].iloc[-1]['close']), fpx)
                    if d5 and d5 in bars:
                        row['gross_d5'] = pct(float(bars[d5].iloc[-1]['close']), fpx)
                    # 净收益（以 D1 收盘卖出为例，1手=100股假设，用比例近似）
                    if row['gross_d1_close'] not in (None, ''):
                        g = row['gross_d1_close']
                        row['net_d1_close'] = (1 + g) * (1 - fee_buy(1.0)) * \
                            (1 - fee_sell(1.0)) - 1
            b_rows.append(row)

        # ---- 任务C：前5分钟压力测试 ----
        f5 = d0[d0['hour_min'].isin(['09:30', '09:31', '09:32', '09:33', '09:34'])]
        crow = dict(
            message_id=r['message_id'], target_trade_date=d8,
            stock_code=code, stock_name=r['stock_name'],
            message_type=r['message_type'],
            pattern=r['pattern'] if r['pattern'] != 'nan' else '',
            prev_close=prev_close or '', limit_ratio=limit_ratio,
            limit_price=limit_price or '',
            b0_open_930='', b1_max_high='', b1_high_hm='',
            b2_max_close='', b3_min_low='', b3_low_hm='', b4_retest_open='',
            b1_premium_vs_open='', b1_premium_vs_open_pct='',
            stress_state='', stress_note='',
        )
        if len(f5) == 5:
            b0 = float(f5.iloc[0]['open'])
            crow['b0_open_930'] = b0
            # B1: 前5分钟最高价
            hi_idx = f5['high'].astype(float).idxmax()
            b1 = float(f5.loc[hi_idx, 'high'])
            crow['b1_max_high'] = b1
            crow['b1_high_hm'] = f5.loc[hi_idx, 'hour_min']
            # B2: 前5分钟收盘价最高
            crow['b2_max_close'] = float(f5['close'].astype(float).max())
            # B3: 前5分钟最低价
            lo_idx = f5['low'].astype(float).idxmin()
            b3 = float(f5.loc[lo_idx, 'low'])
            crow['b3_min_low'] = b3
            crow['b3_low_hm'] = f5.loc[lo_idx, 'hour_min']
            # B4: B3 之后首次重新站回 B3 的下一根K线开盘价
            f5_pos = f5.index.tolist()
            lo_pos = f5_pos.index(lo_idx)
            b4 = None
            for k in range(lo_pos + 1, len(f5)):
                if float(f5.iloc[k]['close']) >= b3:
                    if k + 1 < len(f5):
                        b4 = float(f5.iloc[k + 1]['open'])
                    break
            crow['b4_retest_open'] = b4 if b4 is not None else ''
            crow['b1_premium_vs_open'] = b1 - b0
            crow['b1_premium_vs_open_pct'] = pct(b1, b0)
            crow['stress_state'] = 'ok'
        else:
            crow['stress_state'] = 'incomplete_first5min'
            crow['stress_note'] = '前5分钟不足5根'

        # ---- 以 B1 为基准的后续表现 ----
        if crow['stress_state'] == 'ok':
            b1 = float(crow['b1_max_high'])
            # D0 盘中（B1之后）
            after = d0[d0['hour_min'] > crow['b1_high_hm']]
            d0_close = float(d0.iloc[-1]['close'])
            crow['b1_d0_close_ret'] = pct(d0_close, b1)
            if len(after):
                crow['b1_d0_after_max_gain'] = pct(float(after['high'].astype(float).max()), b1)
                crow['b1_d0_after_max_loss'] = pct(float(after['low'].astype(float).min()), b1)
            else:
                crow['b1_d0_after_max_gain'] = ''
                crow['b1_d0_after_max_loss'] = ''
            # D1/D3/D5
            for tag, dd in [('d1', d1), ('d3', d3), ('d5', d5)]:
                if dd and dd in bars:
                    crow['b1_%s_open_ret' % tag] = pct(float(bars[dd].iloc[0]['open']), b1)
                    crow['b1_%s_close_ret' % tag] = pct(float(bars[dd].iloc[-1]['close']), b1)
                else:
                    crow['b1_%s_open_ret' % tag] = ''
                    crow['b1_%s_close_ret' % tag] = ''
            # MFE / MAE（D0 B1之后 ~ D5）
            highs, lows = [], []
            if len(after):
                highs.append(float(after['high'].astype(float).max()))
                lows.append(float(after['low'].astype(float).min()))
            for dd in [d1, d3, d5]:
                if dd and dd in bars:
                    highs.append(float(bars[dd]['high'].astype(float).max()))
                    lows.append(float(bars[dd]['low'].astype(float).min()))
            crow['b1_mfe'] = pct(max(highs), b1) if highs else ''
            crow['b1_mae'] = pct(min(lows), b1) if lows else ''
            # 是否触及涨停/跌停（B1之后）
            if limit_price:
                crow['b1_touch_limit'] = bool(max(highs) >= limit_price - 0.005) if highs else ''
                down_lim = round(prev_close * (1 - limit_ratio) + 1e-9, 2) if prev_close else None
                crow['b1_touch_down_limit'] = bool(min(lows) <= down_lim + 0.005) if (lows and down_lim) else ''
        c_rows.append(crow)

        if n % 50 == 0:
            print('  进度 %d/%d' % (n, len(prim)), flush=True)

    # ---------- 保存 ----------
    bdf = pd.DataFrame(b_rows)
    cdf = pd.DataFrame(c_rows)
    bdf.to_csv(os.path.join(LEDGER, 'execution_delay_simulation.csv'),
               index=False, encoding='utf-8-sig')
    cdf.to_csv(os.path.join(LEDGER, 'first_5min_stress_test.csv'),
               index=False, encoding='utf-8-sig')
    print('\n  execution_delay_simulation.csv: %d 行' % len(bdf))
    print('  first_5min_stress_test.csv:     %d 行' % len(cdf))

    # ---------- 任务B 汇总 ----------
    print('\n' + '=' * 86)
    print('任务B 汇总：按延迟')
    print('=' * 86)
    print('  %-6s %6s %8s %10s %10s %10s %10s %10s' %
          ('延迟', '样本', '成交', '溢价均值', 'D0均值', 'D1开均值', 'D1收均值', 'D5均值'))
    bsum = []
    for dl in DELAYS:
        g = bdf[bdf['delay_sec'] == dl]
        filled = g[g['fill_state'] == 'simulated_fill']
        n_fill = len(filled)
        if n_fill == 0:
            continue
        def mean(col):
            s = pd.to_numeric(filled[col], errors='coerce').dropna()
            return s.mean() if len(s) else float('nan')
        row = dict(delay_sec=dl, n_total=len(g), n_fill=n_fill,
                   n_no_bar=(g['fill_state'] == 'no_bar_after').sum(),
                   n_limit_unveri=(g['fill_state'] == 'limit_up_unverifiable').sum(),
                   premium_mean=mean('premium_vs_open_pct'),
                   d0_mean=mean('gross_d0'), d1o_mean=mean('gross_d1_open'),
                   d1c_mean=mean('gross_d1_close'), d5_mean=mean('gross_d5'))
        bsum.append(row)
        print('  %-6d %6d %8d %+9.3f%% %+9.2f%% %+9.2f%% %+9.2f%% %+9.2f%%' %
              (dl, len(g), n_fill, 100 * row['premium_mean'],
               100 * row['d0_mean'], 100 * row['d1o_mean'],
               100 * row['d1c_mean'], 100 * row['d5_mean']))
    pd.DataFrame(bsum).to_csv(os.path.join(LEDGER, 'execution_delay_summary.csv'),
                              index=False, encoding='utf-8-sig')

    # ---------- 任务C 汇总 ----------
    print('\n' + '=' * 86)
    print('任务C 汇总：B1（前5分钟最高价）压力测试')
    print('=' * 86)
    okc = cdf[cdf['stress_state'] == 'ok']
    print('  样本: %d / %d' % (len(okc), len(cdf)))
    for col, label in [('b1_premium_vs_open_pct', 'B1相对开盘溢价'),
                       ('b1_d0_close_ret', 'D0收盘收益'),
                       ('b1_d1_close_ret', 'D1收盘收益'),
                       ('b1_d3_close_ret', 'D3收盘收益'),
                       ('b1_d5_close_ret', 'D5收盘收益'),
                       ('b1_mfe', 'MFE'), ('b1_mae', 'MAE')]:
        s = pd.to_numeric(okc[col], errors='coerce').dropna()
        if not len(s):
            continue
        print('  %-16s n=%4d  均值%+8.2f%%  中位%+8.2f%%  胜率%6.1f%%'
              % (label, len(s), 100 * s.mean(), 100 * s.median(),
                 100 * (s > 0).mean()))

    # 按形态
    print('\n  按形态（B1 买入 D1 收盘收益）:')
    okc2 = okc.copy()
    okc2['d1c'] = pd.to_numeric(okc2['b1_d1_close_ret'], errors='coerce')
    okc2['d0c'] = pd.to_numeric(okc2['b1_d0_close_ret'], errors='coerce')
    ps = okc2.groupby('pattern').agg(
        n=('d1c', 'size'), d0_mean=('d0c', 'mean'),
        d1c_mean=('d1c', 'mean'), d1c_median=('d1c', 'median'),
        d1c_win=('d1c', lambda x: (x > 0).mean())).reset_index()
    for _, x in ps.iterrows():
        print('    %-22s n=%4d  D0%+8.2f%%  D1%+8.2f%%  中位%+8.2f%%  胜率%6.1f%%'
              % (x['pattern'], x['n'], 100 * x['d0_mean'],
                 100 * x['d1c_mean'], 100 * x['d1c_median'], 100 * x['d1c_win']))
    ps.to_csv(os.path.join(LEDGER, 'stress_test_by_pattern.csv'),
              index=False, encoding='utf-8-sig')

    print('\n完成')


if __name__ == '__main__':
    main()

