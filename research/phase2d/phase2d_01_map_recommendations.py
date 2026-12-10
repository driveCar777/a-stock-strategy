# -*- coding: utf-8 -*-
r"""phase2d 任务A：推荐消息 × 历史行情逐条匹配

严格遵守：
  * 只读，不修改任何原始数据
  * 不使用消息送达前的价格
  * 缺失行情不填充、不推测
  * 逐条保留，不删除任何记录

输出：
  research/phase2d/history_ledger/recommendation_market_mapping.csv  （逐条）
  research/phase2d/history_ledger/minute_data_coverage.csv            （覆盖明细）
  research/phase2d/history_ledger/trading_calendar.csv                （交易日历）
"""
import os
import sys
import csv
import zipfile
import datetime
from collections import defaultdict

WS = r'D:\DeepseekHarness\股票分析投资'
sys.path.insert(0, WS)
sys.path.insert(0, os.path.join(WS, '.pylibs'))
sys.path.insert(0, r'C:\Users\Phoenix\.pylibs')

import pandas as pd

WH = r'E:\A股量化数据仓库\01_原始数据\百度网盘_2000-26.4'
WH_YEARLY = os.path.join(WH, r'A股_分时数据_沪深\1分钟_按年汇总')
WH_MONTHLY = os.path.join(WH, r'A股_分时数据_沪深\1分钟_按月归档')
PROD_MIN = r'E:\A股数据\1min_全市场'
OUT_DIR = os.path.join(WS, 'research', 'phase2d', 'history_ledger')
os.makedirs(OUT_DIR, exist_ok=True)

# ---------- 交易费用（参数化，非真实账户费率）----------
FEES = dict(
    commission_rate=0.0001,     # 万1（假设）
    commission_min=5.0,         # 最低佣金（元）
    stamp_sell=0.001,           # 印花税（卖出）
    transfer_rate=0.00001,      # 过户费
    slippage=0.001,             # 滑点（单边假设）
)
FEE_NOTE = '假设费率，非真实账户费率，仅供参考'


# ============ 交易日历 ============
def build_calendar():
    """从分钟数据实际存在的日期构建交易日历（权威来源）"""
    days = set()
    # 1. 仓库按月归档
    if os.path.isdir(WH_MONTHLY):
        for m in os.listdir(WH_MONTHLY):
            mp = os.path.join(WH_MONTHLY, m)
            if not os.path.isdir(mp):
                continue
            for f in os.listdir(mp):
                if f.endswith('_1min.zip'):
                    days.add(f[:8])
    # 2. 生产分钟库
    if os.path.isdir(PROD_MIN):
        fs = [f for f in os.listdir(PROD_MIN) if f.endswith('.parquet')]
        if '000001.SZ.parquet' in fs:
            import pyarrow.parquet as pq
            d = pq.read_table(os.path.join(PROD_MIN, '000001.SZ.parquet'),
                              columns=['trade_time']).to_pandas()
            days |= set(d['trade_time'].astype(str).str[:10].str.replace('-', ''))
    return sorted(days)


# ============ 分钟数据访问 ============
_zip_cache = {}
_yearly_names = {}


def _yearly_zip(year):
    if year not in _zip_cache:
        p = os.path.join(WH_YEARLY, '%d_1min.zip' % year)
        _zip_cache[year] = p if os.path.exists(p) else None
        if _zip_cache[year]:
            with zipfile.ZipFile(p) as z:
                _yearly_names[year] = set(z.namelist())
        else:
            _yearly_names[year] = set()
    return _zip_cache[year]


STD_COLS = ['hour_min', 'open', 'high', 'low', 'close', 'vol', 'amount']


def load_minute(code6, trade_date):
    """返回标准化分钟 DataFrame（按时间升序）或 (None, 原因)"""
    d8 = trade_date.replace('-', '')
    year = int(d8[:4])
    src = None
    df = None

    # --- 2026: 优先生产 parquet ---
    if year >= 2026:
        p = os.path.join(PROD_MIN,
                         code6 + ('.SH' if code6.startswith('6') else '.SZ') + '.parquet')
        if not os.path.exists(p):
            return None, 'no_prod_parquet', None
        import pyarrow.parquet as pq
        raw = pq.read_table(p).to_pandas()
        raw['d8'] = raw['trade_time'].astype(str).str[:10].str.replace('-', '')
        sub = raw[raw['d8'] == d8].copy()
        if not len(sub):
            return None, 'date_not_in_prod', None
        sub['hour_min'] = sub['trade_time'].astype(str).str[11:16]
        sub = sub.sort_values('hour_min').reset_index(drop=True)
        df = sub[STD_COLS].copy()
        src = 'prod_1min_全市场'

    # --- 2025 及以前: 仓库年度包 ---
    else:
        zp = _yearly_zip(year)
        if zp is None:
            # 回退：按月归档
            mp = os.path.join(WH_MONTHLY, '%s-%s' % (d8[:4], d8[4:6]))
            dayzip = os.path.join(mp, '%s_1min.zip' % d8)
            if not os.path.exists(dayzip):
                return None, 'no_monthly_zip', None
            pref = ('sh' if code6.startswith('6') else 'sz') + code6
            member = pref + '.csv'
            with zipfile.ZipFile(dayzip) as z:
                if member not in z.namelist():
                    return None, 'code_not_in_monthly', None
                raw = z.read(member)
            df = _parse_csv(raw, 'monthly')
            src = 'wh_monthly'
        else:
            pref = ('sh' if code6.startswith('6') else 'sz') + code6
            member = '%s_%d.csv' % (pref, year)
            if member not in _yearly_names.get(year, set()):
                return None, 'code_not_in_yearly', None
            with zipfile.ZipFile(zp) as z:
                raw = z.read(member)
            df = _parse_csv(raw, 'yearly')
            if df is None:
                return None, 'parse_fail', None
            df = df[df['d8'] == d8].copy()
            if not len(df):
                return None, 'date_not_in_yearly', None
            df = df.sort_values('hour_min').reset_index(drop=True)
            df = df[STD_COLS]
            src = 'wh_yearly_2025'

    if df is None or not len(df):
        return None, 'empty', None
    return df, 'ok', src


def _parse_csv(raw, fmt):
    """解析两种格式的 CSV"""
    try:
        txt = raw.decode('utf-8-sig')
    except UnicodeDecodeError:
        try:
            txt = raw.decode('gbk')
        except UnicodeDecodeError:
            return None
    lines = txt.splitlines()
    if len(lines) < 2:
        return None
    header = lines[0]
    rows = []
    for ln in lines[1:]:
        parts = ln.split(',')
        if len(parts) < 10:
            continue
        t = parts[0].strip()
        # 统一提取 日期 和 时分
        if '/' in t:
            # 2025/10/09 09:30
            dt_part, hm_part = t.split(' ')
            d8 = dt_part.replace('/', '')
            hour_min = hm_part[:5]
        else:
            # 2025-10-27 09:30:00
            dt_part, hm_part = t.split(' ')
            d8 = dt_part.replace('-', '')
            hour_min = hm_part[:5]
        try:
            rows.append(dict(
                d8=d8, hour_min=hour_min,
                open=float(parts[3]), close=float(parts[4]),
                high=float(parts[5]), low=float(parts[6]),
                vol=float(parts[7]), amount=float(parts[8]),
            ))
        except (ValueError, IndexError):
            continue
    return pd.DataFrame(rows) if rows else None


# ============ 时间分类与交易日映射 ============
def classify_time(hms):
    if hms < '09:25:00':
        return 'A_盘前_0925前'
    if hms < '09:30:00':
        return 'B_盘前_0925_0930'
    if hms < '15:00:00':
        return 'C_盘中_0930后'
    return 'D_晚间_次日预告'


def resolve_target_date(msg_date, hms, cal_set, cal_sorted):
    """返回 (target_date, rule)"""
    d8 = msg_date.replace('-', '')
    tc = classify_time(hms)
    if tc in ('A_盘前_0925前', 'B_盘前_0925_0930', 'C_盘中_0930后'):
        if d8 in cal_set:
            return d8, 'same_day'
        nxt = next_trading_day(d8, cal_sorted)
        return nxt, 'non_trading_day_to_next'
    else:  # 晚间预告
        return next_trading_day(d8, cal_sorted), 'evening_to_next'


def iso(d8):
    return '%s-%s-%s' % (d8[:4], d8[4:6], d8[6:8])


def next_trading_day(d8, cal_sorted):
    for c in cal_sorted:
        if c > d8:
            return c
    return None


def main():
    print('=' * 84)
    print('任务A：推荐消息 × 行情逐条匹配')
    print('=' * 84)

    # ---------- 交易日历 ----------
    print('\n[1] 构建交易日历')
    cal = build_calendar()
    cal_set = set(cal)
    print('  交易日: %d 天 (%s ~ %s)' % (len(cal), cal[0], cal[-1]))
    with open(os.path.join(OUT_DIR, 'trading_calendar.csv'), 'w', newline='',
              encoding='utf-8-sig') as f:
        w = csv.writer(f)
        w.writerow(['trade_date'])
        for d in cal:
            w.writerow([d])

    # ---------- 推荐记录 ----------
    print('\n[2] 加载推荐记录')
    recs = pd.read_csv(os.path.join(WS, 'wechat_recs.csv'), encoding='utf-8-sig')
    recs['date'] = recs['date'].astype(str)
    recs['send_time'] = recs['send_time'].astype(str)
    recs['hms'] = recs['send_time'].str[11:19]
    recs['msg_type'] = recs['hms'].apply(classify_time)
    print('  消息: %d, 日期: %d' % (len(recs), recs['date'].nunique()))

    # ---------- 辅助：prev_close / limit_ratio / pattern ----------
    print('\n[3] 加载辅助字段')
    perf_path = os.path.join(WS, 'research', 'output',
                             'recommendation_performance_dataset.csv')
    perf_map = {}
    if os.path.exists(perf_path):
        pf = pd.read_csv(perf_path, encoding='utf-8-sig',
                         dtype={'stock_code': str, 'recommendation_date': str})
        for _, r in pf.iterrows():
            perf_map[(r['recommendation_date'], str(r['stock_code']).zfill(6))] = r
        print('  recommendation_performance_dataset: %d 条' % len(pf))
    pat_path = os.path.join(WS, 'research', 'output', 'pattern_analysis.csv')
    pat_map = {}
    if os.path.exists(pat_path):
        pt = pd.read_csv(pat_path, encoding='utf-8-sig', dtype={'stock_code': str})
        for _, r in pt.iterrows():
            pat_map[(r['date'], str(r['stock_code']).zfill(6))] = r['pattern']
        print('  pattern_analysis: %d 条' % len(pt))

    # ---------- 逐条匹配 ----------
    print('\n[4] 逐条匹配（%d 股票级记录）' % recs['n'].sum())
    out = []
    n = 0
    for _, r in recs.iterrows():
        codes = str(r['codes']).split()
        names = str(r['names']).split() if str(r['names']) != 'nan' else []
        target, rule = resolve_target_date(r['date'], r['hms'], cal_set, cal)
        for i, c in enumerate(codes):
            if not (c.isdigit() and len(c) == 6):
                continue
            n += 1
            nm = names[i] if i < len(names) else ''
            rec = dict(
                message_id='m_%s_%s' % (r['date'], r['hms'].replace(':', '')),
                message_time=r['send_time'],
                message_date=r['date'],
                message_hms=r['hms'],
                message_type=r['msg_type'],
                sender=r['sender'],
                advisor=r['advisor'],
                stock_code=c,
                stock_name=nm,
                target_trade_date=(iso(target) if target else ''),
                target_date_rule=rule,
                available_time=r['send_time'],
                # 行情字段（待填）
                minute_data_available=False,
                minute_source='',
                minute_bars=0,
                open_930='',
                first_bar_after_msg='',
                first_5min_complete=False,
                first_5min_bars=0,
                prev_close='',
                limit_ratio='',
                limit_price='',
                pattern='',
                mapping_status='pending',
                exclusion_reason='',
                dup_name_conflict='False',
                dup_name_list='',
                is_primary_trade='',
                dedup_group_size='',
                dedup_note='',
            )
            # 辅助字段
            k = (r['date'], c)
            if k in perf_map:
                pr = perf_map[k]
                rec['prev_close'] = pr['prev_close']
                rec['limit_ratio'] = pr['limit_ratio']
                rec['limit_price'] = pr['limit_price']
            rec['pattern'] = pat_map.get(k, '')

            # 分钟数据
            if target is None:
                rec['mapping_status'] = 'target_date_out_of_range'
                rec['exclusion_reason'] = ('目标交易日在已知交易日历之外'
                                           '（日历止于 %s）' % cal[-1])
                out.append(rec)
                continue
            df, why, src = load_minute(c, target)
            if df is None:
                # 区分：代码在库中不存在(疑似代码错误) vs 有该股但缺该日
                if why in ('code_not_in_yearly', 'code_not_in_monthly', 'no_prod_parquet'):
                    rec['mapping_status'] = 'code_not_found'
                    rec['exclusion_reason'] = ('代码在分钟库中不存在(%s)，'
                                               '疑似原始消息代码笔误，需人工核查' % why)
                else:
                    rec['mapping_status'] = 'no_minute_data'
                    rec['exclusion_reason'] = why
                out.append(rec)
                continue
            rec['minute_data_available'] = True
            rec['minute_source'] = src
            rec['minute_bars'] = len(df)
            rec['open_930'] = float(df.iloc[0]['open'])
            # 成交参考时间：
            #   同日消息 -> 消息送达时间
            #   晚间预告 -> 目标交易日 09:25（集合竞价结束，消息此时已可用）
            if rule == 'evening_to_next':
                ref_hm = '09:25'
                rec['available_time'] = '%s 09:25:00（次日预告，目标日开盘前已可用）' % target
            else:
                ref_hm = r['hms'][:5]
                rec['available_time'] = r['send_time']
            rec['trade_reference_hm'] = ref_hm
            later = df[df['hour_min'] > ref_hm]
            if len(later):
                rec['first_bar_after_msg'] = later.iloc[0]['hour_min']
            else:
                rec['first_bar_after_msg'] = ''
            # 前5分钟（09:30~09:34）
            f5 = df[df['hour_min'].isin(['09:30', '09:31', '09:32', '09:33', '09:34'])]
            rec['first_5min_bars'] = len(f5)
            rec['first_5min_complete'] = (len(f5) == 5)
            rec['mapping_status'] = 'ok'
            out.append(rec)
            if n % 100 == 0:
                print('  进度: %d' % n, flush=True)

    mdf = pd.DataFrame(out)
    print('\n  生成记录: %d' % len(mdf))

    # ---------- 同消息内 代码重复但名称不同 -> 源数据笔误标记 ----------
    print('\n[5] 同消息内重复代码检测')
    conflict_n = 0
    for mid, g in mdf.groupby('message_id'):
        vc = g['stock_code'].value_counts()
        for code, cnt in vc.items():
            if cnt <= 1:
                continue
            sub = g[g['stock_code'] == code]
            names = sorted(set(str(x) for x in sub['stock_name'] if str(x) != 'nan'))
            if len(names) > 1:
                idx = mdf[(mdf['message_id'] == mid) & (mdf['stock_code'] == code)].index
                mdf.loc[idx, 'dup_name_conflict'] = 'True'
                mdf.loc[idx, 'dup_name_list'] = '|'.join(names)
                conflict_n += len(idx)
    print('  代码重复且名称冲突: %d 条（源数据笔误，需人工核查）' % conflict_n)

    # ---------- 交易级去重 ----------
    print('\n[6] 交易级去重（股票 × 目标交易日）')
    ok_mask = mdf['mapping_status'] == 'ok'
    mdf.loc[~ok_mask, 'is_primary_trade'] = 'False'
    mdf.loc[~ok_mask, 'dedup_group_size'] = '1'
    mdf.loc[~ok_mask, 'dedup_note'] = '非有效记录，不参与交易统计'

    prim_idx = []
    for (d8, code), g in mdf[ok_mask].groupby(['target_trade_date', 'stock_code']):
        n = len(g)
        # 保留 available_time 最早的一条（最早可用机会）
        g2 = g.sort_values(['message_time', 'message_id'])
        first = g2.index[0]
        prim_idx.append(first)
        mdf.loc[g.index, 'dedup_group_size'] = str(n)
        if n > 1:
            mdf.loc[g.index, 'dedup_note'] = ('同日重复推荐 %d 次，保留最早可用者' % n)
        else:
            mdf.loc[g.index, 'dedup_note'] = '唯一'
    mdf['is_primary_trade'] = 'False'
    mdf.loc[prim_idx, 'is_primary_trade'] = 'True'
    print('  有效记录 %d -> 唯一交易 %d' % (int(ok_mask.sum()), len(prim_idx)))
    print('  重复组: %d' % int((mdf.loc[ok_mask, 'dedup_group_size']
                              .astype(float) > 1).groupby(
        mdf.loc[ok_mask, 'target_trade_date']).any().sum()) if ok_mask.any() else 0)

    # ---------- 保存 ----------
    p = os.path.join(OUT_DIR, 'recommendation_market_mapping.csv')
    mdf.to_csv(p, index=False, encoding='utf-8-sig')
    print('  已保存: %s' % p)

    # ---------- 覆盖明细 ----------
    cov = mdf.groupby(['message_type', 'mapping_status']).size().reset_index(name='count')
    cov.to_csv(os.path.join(OUT_DIR, 'minute_data_coverage.csv'),
               index=False, encoding='utf-8-sig')

    # ---------- 汇总 ----------
    summ = []
    def add(level, item, val, note=''):
        summ.append(dict(level=level, item=item, value=val, note=note))

    add('消息级', '推荐消息总数', len(recs))
    add('消息级', '唯一日期', recs['date'].nunique())
    add('股票级', '股票级记录数', len(mdf))
    add('股票级', '唯一股票', mdf['stock_code'].nunique())
    add('股票级', '唯一目标交易日', mdf['target_trade_date'].nunique())
    for k, v in mdf['message_type'].value_counts().sort_index().items():
        add('股票级', '时间分类:' + k, v)
    for k, v in mdf['mapping_status'].value_counts().sort_index().items():
        add('股票级', '匹配状态:' + k, v)
    add('股票级', '有分钟数据', int(mdf['minute_data_available'].sum()))
    add('股票级', '前5分钟完整', int(mdf['first_5min_complete'].sum()))
    # 消息级统计（按 message_id 聚合后计数，避免一条消息多股票被重复计算）
    msg_avail = mdf.groupby('message_id')['minute_data_available'].any()
    add('消息级', '有分钟数据的消息', int(msg_avail.sum()))
    add('消息级', '无分钟数据的消息', int((~msg_avail).sum()))

    sdf = pd.DataFrame(summ)
    sdf.to_csv(os.path.join(OUT_DIR, 'recommendation_mapping_summary.csv'),
               index=False, encoding='utf-8-sig')

    print('\n' + '=' * 84)
    print('匹配汇总')
    print('=' * 84)
    print(sdf.to_string(index=False))

    print('\n按时间分类 × 匹配状态:')
    print(pd.crosstab(mdf['message_type'], mdf['mapping_status']).to_string())

    print('\n目标交易日规则分布:')
    print(mdf['target_date_rule'].value_counts().to_string())


if __name__ == '__main__':
    main()




