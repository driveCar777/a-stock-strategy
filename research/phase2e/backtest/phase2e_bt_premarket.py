# -*- coding: utf-8 -*-
r"""phase2e 阶段3：盘前模型 M1/M2 区间回测

严格区分：
  1. 区间生成（zone_generated）        —— 不等于买入信号
  2. 盘中进入区间（entered_zone）      —— 从 09:31 连续竞价开始
  3. 触及优先价（preferred_touched）
  4. 超过最高追价（max_chase_exceeded）—— 只是价格上限，不是信号
  5. 模拟成交候选（simulated_fill）    —— 下一根K线开盘价，非保证成交

09:30 集合竞价：
  - 单独记录竞价价格与区间关系（auction_in_zone）
  - 不把竞价结果当作连续竞价成交
  - 连续竞价触及从 09:31 开始扫描

成交口径：
  * 信号在第 i 根K线结束后才可知
  * 模拟成交价 = 第 i+1 根K线开盘价（不使用第 i 根收盘价）
  * 价格触及 != 真实成交

T+1：
  * D0 触及止盈/止损只记录触发，不视为当日卖出
  * 实际退出从 D1 开始模拟
"""
import os
import sys
import json

WS = r'D:\DeepseekHarness\股票分析投资'
sys.path.insert(0, WS)
sys.path.insert(0, os.path.join(WS, '.pylibs'))
sys.path.insert(0, r'C:\Users\Phoenix\.pylibs')
sys.path.insert(0, os.path.join(WS, 'research', 'phase2d'))
import pandas as pd
import numpy as np

from phase2d_02_execution_delay import load_year_stock

OUT = os.path.join(WS, 'research', 'phase2e', 'outputs')
LEDGER = os.path.join(WS, 'research', 'phase2d', 'history_ledger')
BT = os.path.join(WS, 'research', 'phase2e', 'backtest')
os.makedirs(BT, exist_ok=True)

MODELS = {
    'M1_atr': 'phase2e_zone_M1_atr.csv',
    'M2_sr': 'phase2e_zone_M2_sr.csv',
}

# 交易费用（参数化，假设费率，非真实账户费率）
FEES = dict(commission_rate=0.0001, commission_min=5.0,
            stamp_sell=0.001, transfer_rate=0.00001,
            slippage=0.001)
FEE_NOTE = '假设费率，非真实账户费率'


def sec_of(hm):
    h, m = hm.split(':')
    return int(h) * 3600 + int(m) * 60


def fee_buy(amount):
    return max(amount * FEES['commission_rate'], FEES['commission_min']) + \
        amount * FEES['transfer_rate']


def fee_sell(amount):
    return max(amount * FEES['commission_rate'], FEES['commission_min']) + \
        amount * FEES['transfer_rate'] + amount * FEES['stamp_sell']


def pct(a, b):
    if a is None or b is None or b == 0:
        return None
    try:
        return a / b - 1
    except ZeroDivisionError:
        return None


def main():
    print('=' * 84)
    print('阶段3：盘前模型 M1/M2 区间回测')
    print('=' * 84)

    d = pd.read_parquet(os.path.join(OUT, 'daily_cache.parquet'))
    d['date'] = d['date'].astype(str)
    d = d.sort_values(['code', 'date'])
    by_code = {c: g.reset_index(drop=True) for c, g in d.groupby('code')}
    cal = sorted(d['date'].unique())
    cal_idx = {x: i for i, x in enumerate(cal)}
    print('  日线缓存: %d 只 / %d 交易日' % (len(by_code), len(cal)))

    for model, fn in MODELS.items():
        print('\n' + '=' * 84)
        print('模型: %s' % model)
        print('=' * 84)
        z = pd.read_csv(os.path.join(OUT, fn), encoding='utf-8-sig', dtype={
            'message_id': str, 'stock_code': str, 'target_trade_date': str})
        # 合并形态标签（来自阶段1特征表）
        pf = pd.read_csv(os.path.join(OUT, 'phase2e_model_features.csv'),
                         encoding='utf-8-sig', dtype={
                             'message_id': str, 'stock_code': str,
                             'target_trade_date': str})
        z = z.merge(pf[['message_id', 'stock_code', 'target_trade_date',
                        'pattern']],
                    on=['message_id', 'stock_code', 'target_trade_date'],
                    how='left', suffixes=('', '_pf'))
        if 'pattern_pf' in z.columns:
            z['pattern'] = z['pattern_pf']
        print('  输入区间记录: %d' % len(z))
        rows = run_model(model, z, by_code, cal, cal_idx)
        df = pd.DataFrame(rows)
        p = os.path.join(BT, 'phase2e_bt_trades_%s.csv' % model)
        df.to_csv(p, index=False, encoding='utf-8-sig')
        print('  输出: %s (%d 行 × %d 列)' % (p, len(df), len(df.columns)))

        # 汇总
        summ = summarize(df, model)
        sp = os.path.join(BT, 'phase2e_bt_summary_%s.csv' % model)
        summ.to_csv(sp, index=False, encoding='utf-8-sig')
        print('\n  汇总:')
        for _, x in summ.iterrows():
            print('    %-30s %s' % (x['metric'], x['value']))

        # 按形态
        bp = by_pattern(df, model)
        bp.to_csv(os.path.join(BT, 'phase2e_bt_by_pattern_%s.csv' % model),
                  index=False, encoding='utf-8-sig')
        # 按交易日
        bd = by_day(df, model)
        bd.to_csv(os.path.join(BT, 'phase2e_bt_by_day_%s.csv' % model),
                  index=False, encoding='utf-8-sig')
        print('  按形态: %d 组, 按交易日: %d 天' % (len(bp), len(bd)))


def run_model(model, z, by_code, cal, cal_idx):
    rows = []
    n = 0
    for _, r in z.iterrows():
        n += 1
        if n % 100 == 0:
            print('    进度 %d/%d' % (n, len(z)), flush=True)
        rows.append(backtest_one(r, model, by_code, cal, cal_idx))
    return rows


def backtest_one(r, model, by_code, cal, cal_idx):
    code = str(r['stock_code']).zfill(6)
    d8 = str(r['target_trade_date']).replace('-', '')
    out = dict(
        model_name=model,
        message_id=r['message_id'],
        stock_code=code,
        stock_name=r['stock_name'],
        target_trade_date=d8,
        pattern=r.get('pattern', ''),
        message_type=r.get('message_type', ''),
        model_state=r['model_state'],
        state_reason=r['state_reason'],
        data_quality_2026h2=('minute_agg' if d8 > '20260424' else 'warehouse'),
        zone_generated=(r['model_state'] == 'buy_zone'),
        bz_low=r.get('buy_zone_low'), bz_high=r.get('buy_zone_high'),
        preferred=r.get('preferred_entry'),
        max_chase=r.get('max_chase_price'),
        risk_invalid=r.get('risk_invalid_price'),
        tz_low=r.get('target_zone_low'), tz_high=r.get('target_zone_high'),
    )
    # 非 buy_zone：保留记录但不回测
    if not out['zone_generated']:
        out['note'] = 'no_zone:%s' % r['model_state']
        return out

    for c in ('bz_low', 'bz_high', 'preferred', 'max_chase',
              'risk_invalid', 'tz_low', 'tz_high'):
        out[c] = float(out[c]) if pd.notna(out[c]) else None
    if any(out[c] is None for c in ('bz_low', 'bz_high', 'preferred', 'max_chase')):
        out['note'] = 'zone_field_missing'
        return out
    if out['bz_low'] > out['bz_high']:
        out['note'] = 'zone_invalid'
        return out

    out['zone_width'] = out['bz_high'] - out['bz_low']
    out['zone_width_pct'] = out['zone_width'] / out['bz_high'] if out['bz_high'] else None

    # ---------- D0 分钟 ----------
    yr = load_year_stock(code, int(d8[:4]))
    bars = yr.get(d8)
    if bars is None or len(bars) == 0:
        out['note'] = 'no_d0_minute'
        return out
    bars = bars.copy()
    bars['hm'] = bars['hour_min'].astype(str)
    bars['sec'] = bars['hm'].apply(sec_of)
    # 分离竞价与连续竞价
    auction = bars[bars['hm'] == '09:30']
    cont = bars[bars['hm'] > '09:30'].reset_index(drop=True)

    if len(auction):
        out['auction_price'] = float(auction.iloc[0]['open'])
        ap = out['auction_price']
        out['auction_in_zone'] = bool(out['bz_low'] <= ap <= out['bz_high'])
        out['auction_vs_bz_low'] = pct(ap, out['bz_low'])
        out['auction_vs_bz_high'] = pct(ap, out['bz_high'])
    else:
        out['auction_price'] = None
        out['auction_in_zone'] = None

    if len(cont) == 0:
        out['note'] = 'no_continuous_bars'
        return out

    out['open_930'] = float(auction.iloc[0]['open']) if len(auction) else float(cont.iloc[0]['open'])
    out['cont_bars'] = len(cont)

    # ---------- 连续竞价：首次进入区间（自 09:31 起）----------
    bz_lo, bz_hi = out['bz_low'], out['bz_high']
    entry_i = None
    for i in range(len(cont)):
        lo = float(cont.iloc[i]['low'])
        hi = float(cont.iloc[i]['high'])
        # 价格区间与买入区间有重叠
        if lo <= bz_hi and hi >= bz_lo:
            entry_i = i
            break
    out['entered_zone'] = entry_i is not None
    if entry_i is None:
        out['note'] = 'zone_not_touched'
        # 记录未触及时的最小价格（用于分析差多远）
        out['d0_min_low'] = float(cont['low'].astype(float).min())
        out['d0_min_vs_bz_high'] = pct(out['d0_min_low'], bz_hi)
        return fill_returns(out, None, None, cont, code, d8, by_code, cal, cal_idx)

    out['entry_bar'] = cont.iloc[entry_i]['hm']
    out['bars_to_entry'] = entry_i + 1
    out['entry_index'] = entry_i

    # 开盘到首次触及之间的最大涨跌
    pre = cont.iloc[:entry_i + 1]
    out['pre_entry_max_high'] = float(pre['high'].astype(float).max())
    out['pre_entry_min_low'] = float(pre['low'].astype(float).min())
    out['max_up_to_entry'] = pct(out['pre_entry_max_high'], out['open_930'])
    out['max_down_to_entry'] = pct(out['pre_entry_min_low'], out['open_930'])

    # 触及各级价格
    after = cont.iloc[entry_i:]
    min_after = float(after['low'].astype(float).min())
    out['min_price_after_entry'] = min_after
    out['preferred_touched'] = bool(min_after <= out['preferred']) \
        if out['preferred'] is not None else None
    out['bz_low_touched'] = bool(min_after <= bz_lo)
    out['max_chase_exceeded'] = bool(float(pre['high'].astype(float).max()) > out['max_chase'])

    # 进入区间后继续下跌/反弹
    entry_bar_close = float(cont.iloc[entry_i]['close'])
    out['entry_bar_close'] = entry_bar_close
    out['post_entry_down'] = bool(min_after < entry_bar_close)
    # 反弹：触及后最高价 vs 触及价
    post = cont.iloc[entry_i:]
    out['post_entry_max_high'] = float(post['high'].astype(float).max())
    out['post_entry_rebound'] = pct(out['post_entry_max_high'], min_after)

    # ---------- 三个模拟买入情景 ----------
    # 情景价 -> 是否触及 -> 模拟成交价（触及后下一根K线开盘）
    scen = {}
    for tag, px in (('low', bz_lo), ('pref', out['preferred']), ('high', bz_hi)):
        if px is None:
            scen[tag] = dict(touched=False, fill_state='no_price')
            continue
        # 找第一次 low <= px 的K线（从 entry_i 开始）
        ti = None
        for j in range(entry_i, len(cont)):
            if float(cont.iloc[j]['low']) <= px:
                ti = j
                break
        if ti is None:
            scen[tag] = dict(touched=False, fill_state='not_touched')
            continue
        touch_hm = cont.iloc[ti]['hm']
        if ti + 1 >= len(cont):
            scen[tag] = dict(touched=True, touch_time=touch_hm,
                             fill_state='no_next_bar',
                             limit_fill_px=px)
            continue
        fill_px = float(cont.iloc[ti + 1]['open'])
        scen[tag] = dict(
            touched=True, touch_time=touch_hm,
            fill_state='simulated_fill_candidate',
            limit_fill_px=px,          # 理论挂单价（未验证）
            fill_px=fill_px,           # 下一根开盘（模拟参考成交）
            fill_time=cont.iloc[ti + 1]['hm'],
            fill_bar_index=ti + 1,
            unverified=True,           # 无盘口，无法验证真实成交
        )
    out['_scen'] = scen
    return fill_returns(out, entry_i, cont, cont, code, d8, by_code, cal, cal_idx)


def fill_returns(out, entry_i, cont, cont2, code, d8, by_code, cal, cal_idx):
    """计算收益（从模拟成交价出发）+ D1/D3/D5"""
    # 日线
    g = by_code.get(code)
    ti = cal_idx.get(d8)
    d_bars = {}
    if g is not None and ti is not None:
        idx = {x: i for i, x in enumerate(g['date'])}
        for k in (0, 1, 3, 5):
            j = ti + k
            if j < len(cal):
                dd = cal[j]
                ii = idx.get(dd)
                if ii is not None:
                    d_bars[k] = g.iloc[ii]
    out['_daily'] = d_bars

    scen = out.get('_scen') or {}
    for tag, s in scen.items():
        if s.get('fill_state') != 'simulated_fill_candidate':
            out['fill_state_%s' % tag] = s.get('fill_state', 'not_touched')
            continue
        fpx = s['fill_px']
        try:
            fi = s['fill_bar_index']
        except KeyError:
            fi = None
        out['fill_state_%s' % tag] = 'simulated_fill_candidate'
        out['fill_px_%s' % tag] = fpx
        out['fill_time_%s' % tag] = s['fill_time']
        out['touch_time_%s' % tag] = s['touch_time']
        out['limit_px_%s' % tag] = s['limit_fill_px']
        out['unverified_%s' % tag] = True

        # 30/60 分钟后
        if cont is not None and fi is not None:
            base_sec = sec_of(cont.iloc[fi]['hm'])
            for mins in (30, 60):
                target = base_sec + mins * 60
                cand = cont[cont['sec'] <= target]
                if len(cand):
                    out['ret_%dm_%s' % (mins, tag)] = pct(
                        float(cand.iloc[-1]['close']), fpx)
        # D0 收盘
        if 0 in d_bars:
            out['ret_d0_%s' % tag] = pct(float(d_bars[0]['close']), fpx)
        if 1 in d_bars:
            out['ret_d1_open_%s' % tag] = pct(float(d_bars[1]['open']), fpx)
            out['ret_d1_close_%s' % tag] = pct(float(d_bars[1]['close']), fpx)
        if 3 in d_bars:
            out['ret_d3_%s' % tag] = pct(float(d_bars[3]['close']), fpx)
        if 5 in d_bars:
            out['ret_d5_%s' % tag] = pct(float(d_bars[5]['close']), fpx)
        # MFE/MAE（D0 成交后至 D5）
        highs, lows = [], []
        if cont is not None and fi is not None:
            rest = cont.iloc[fi:]
            if len(rest):
                highs.append(float(rest['high'].astype(float).max()))
                lows.append(float(rest['low'].astype(float).min()))
        for k in (1, 3, 5):
            if k in d_bars:
                highs.append(float(d_bars[k]['high']))
                lows.append(float(d_bars[k]['low']))
        if highs:
            out['mfe_%s' % tag] = pct(max(highs), fpx)
            out['mae_%s' % tag] = pct(min(lows), fpx)
        # 净收益（D1 收盘卖，按比例扣费）
        g1 = out.get('ret_d1_close_%s' % tag)
        if g1 is not None:
            out['net_d1_close_%s' % tag] = (
                (1 + g1) * (1 - fee_buy(1.0)) * (1 - fee_sell(1.0)) - 1)

    out.pop('_scen', None)
    out.pop('_daily', None)
    return out


def summarize(df, model):
    rows = []

    def add(metric, value, note=''):
        rows.append(dict(model=model, metric=metric, value=value, note=note))

    total = len(df)
    gen = df['zone_generated'].sum()
    add('总记录数', total)
    add('区间生成数', int(gen))
    add('区间生成率', '%.1f%%' % (100 * gen / total))

    b = df[df['zone_generated'] == True].copy()
    nb = len(b)
    add('回测区间数', nb)

    if nb:
        ent = b['entered_zone'].fillna(False).sum()
        add('盘中进入区间数', int(ent))
        add('区间触及率', '%.1f%%' % (100 * ent / nb))
        add('未触及数', int(nb - ent))
        add('未触及时最小价距上沿均值',
            '%.2f%%' % (100 * pd.to_numeric(
                b.loc[b['entered_zone'] == False, 'd0_min_vs_bz_high'],
                errors='coerce').mean())
            if (b['entered_zone'] == False).any() else 'n/a')

        # 竞价
        auc_in = b['auction_in_zone'].sum()
        add('09:30竞价落在区间内数', int(auc_in),
            '单独统计，不计作成交')
        add('09:30竞价区间内比例', '%.1f%%' % (100 * auc_in / nb))

        # 优先价 / 追价
        pt = b['preferred_touched'].fillna(False).sum()
        add('触及优先关注价数', int(pt))
        add('优先价触及率', '%.1f%%' % (100 * pt / nb))
        mc = b['max_chase_exceeded'].fillna(False).sum()
        add('超过最高追价数', int(mc), '仅价格上限，非信号')

        # 区间宽度
        w = pd.to_numeric(b['zone_width_pct'], errors='coerce').dropna()
        add('区间宽度占股价均值', '%.2f%%' % (100 * w.mean()))
        add('区间宽度占股价中位', '%.2f%%' % (100 * w.median()))

        # 首次进入时间
        et = b.loc[b['entered_zone'] == True, 'entry_bar'].dropna()
        if len(et):
            add('首次进入区间时间(中位)', str(sorted(et)[len(et) // 2]))
            add('首次进入区间时间(最早)', str(sorted(et)[0]))
            add('首次进入区间时间(最晚)', str(sorted(et)[-1]))

        # 进入后表现
        add('进入后继续下跌比例',
            '%.1f%%' % (100 * b.loc[b['entered_zone'] == True,
                                   'post_entry_down'].fillna(False).mean())
            if (b['entered_zone'] == True).any() else 'n/a')
        rb = pd.to_numeric(b['post_entry_rebound'], errors='coerce').dropna()
        if len(rb):
            add('进入后反弹均值', '%.2f%%' % (100 * rb.mean()))

        # 三个情景收益
        for tag, label in (('low', '区间下沿'), ('pref', '优先价'), ('high', '区间上沿')):
            col = 'ret_d1_close_%s' % tag
            if col not in b.columns:
                continue
            s = pd.to_numeric(b[col], errors='coerce').dropna()
            filled = b['fill_state_%s' % tag] == 'simulated_fill_candidate'
            add('%s-模拟成交候选数' % label, int(filled.sum()),
                '非真实成交')
            if len(s):
                add('%s-D1收盘均值' % label, '%.2f%%' % (100 * s.mean()))
                add('%s-D1收盘中位' % label, '%.2f%%' % (100 * s.median()))
                add('%s-D1收盘胜率' % label, '%.1f%%' % (100 * (s > 0).mean()))
            for tag2, label2 in (('ret_30m', '30分钟'), ('ret_60m', '60分钟'),
                                 ('ret_d0', 'D0收盘'), ('ret_d3', 'D3'),
                                 ('ret_d5', 'D5'), ('mfe', 'MFE'), ('mae', 'MAE')):
                c2 = '%s_%s' % (tag2, tag)
                if c2 in b.columns:
                    s2 = pd.to_numeric(b[c2], errors='coerce').dropna()
                    if len(s2):
                        add('%s-%s均值' % (label, label2),
                            '%.2f%%' % (100 * s2.mean()))

        # 样本口径
        add('交易样本数', len(b))
        add('唯一股票数', b['stock_code'].nunique())
        add('交易日数', b['target_trade_date'].nunique())
        # 分年（交易/股票/日 + D1收益）
        for y, gg in b.groupby(b['target_trade_date'].str[:4]):
            add('%s年-交易/股票/日' % y,
                '%d/%d/%d' % (len(gg), gg['stock_code'].nunique(),
                              gg['target_trade_date'].nunique()))
            for tag, lb in (('low', '下沿'), ('pref', '优先'), ('high', '上沿')):
                c2 = 'ret_d1_close_%s' % tag
                if c2 in gg.columns:
                    s2 = pd.to_numeric(gg[c2], errors='coerce').dropna()
                    if len(s2):
                        add('%s年-%s-D1均值(n=%d)' % (y, lb, len(s2)),
                            '%.2f%%' % (100 * s2.mean()),
                            '胜率%.0f%%' % (100 * (s2 > 0).mean()))
        # 数据来源分年（2026H2 为分钟聚合日线）
        add('数据来源标记',
            '2025=warehouse日线; 2026H2=分钟聚合日线(质量边界)')
    return pd.DataFrame(rows)


def by_pattern(df, model):
    b = df[df['zone_generated'] == True].copy()
    rows = []
    for p, g in b.groupby(b['pattern'].fillna('')):
        d = dict(model=model, pattern=p, n=len(g),
                 n_stock=g['stock_code'].nunique(),
                 n_day=g['target_trade_date'].nunique(),
                 entered=float(g['entered_zone'].fillna(False).mean()))
        for tag in ('low', 'pref', 'high'):
            c = 'ret_d1_close_%s' % tag
            if c in g.columns:
                s = pd.to_numeric(g[c], errors='coerce').dropna()
                d['%s_n' % tag] = len(s)
                d['%s_mean' % tag] = float(s.mean()) if len(s) else None
                d['%s_win' % tag] = float((s > 0).mean()) if len(s) else None
        rows.append(d)
    return pd.DataFrame(rows)


def by_day(df, model):
    b = df[df['zone_generated'] == True].copy()
    rows = []
    for d8, g in b.groupby('target_trade_date'):
        d = dict(model=model, target_trade_date=d8, n=len(g),
                 n_stock=g['stock_code'].nunique(),
                 entered=float(g['entered_zone'].fillna(False).mean()))
        for tag in ('low', 'pref', 'high'):
            c = 'ret_d1_close_%s' % tag
            if c in g.columns:
                s = pd.to_numeric(g[c], errors='coerce').dropna()
                d['%s_mean' % tag] = float(s.mean()) if len(s) else None
        rows.append(d)
    return pd.DataFrame(rows)


if __name__ == '__main__':
    main()

