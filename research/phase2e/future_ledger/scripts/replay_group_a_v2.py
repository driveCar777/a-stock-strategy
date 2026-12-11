# -*- coding: utf-8 -*-
r"""P3 更新版 A 组回放：12:00 送达 -> 13:00 可执行（Case A）

规则：
  1. 消息 12:00 送达（午间休市），首次可执行 13:00
  2. 只用 13:00 之后已完成的分钟K线
  3. 禁止使用 12:00 之前的价格作为成交依据
  4. 信号K线收盘价不用于成交 -> 用下一根开盘
  5. T+1
  6. 三情景：区间下沿 / 中点 / 上沿
"""
import os
import sys
import json

WS = r'D:\DeepseekHarness\股票分析投资'
sys.path.insert(0, WS)
sys.path.insert(0, os.path.join(WS, '.pylibs'))
sys.path.insert(0, r'C:\Users\Phoenix\.pylibs')
import pandas as pd

FL = os.path.join(WS, 'research', 'phase2e', 'future_ledger')
CACHE = os.path.join(FL, '_data_cache')

RECS = [
    dict(idx=1, code='300353', name='东土科技', date='2026-12-01',
         lo=15.25, hi=15.87, tp=17.12, sl=14.47),
    dict(idx=2, code='603496', name='恒为科技', date='2026-12-02',
         lo=20.78, hi=21.62, tp=23.32, sl=19.72),
    dict(idx=3, code='603583', name='捷昌驱动', date='2026-12-03',
         lo=28.88, hi=30.06, tp=32.42, sl=27.41),
    dict(idx=4, code='002086', name='东方海洋', date='2026-12-04',
         lo=4.46, hi=4.64, tp=5.01, sl=4.23),
    dict(idx=5, code='002268', name='电科网安', date='2026-12-07',
         lo=17.66, hi=18.38, tp=19.82, sl=16.76),
    dict(idx=6, code='002272', name='川润股份', date='2026-12-08',
         lo=12.97, hi=13.49, tp=14.55, sl=12.30),
]


def sec_of(hm):
    h, m = str(hm).split(':')
    return int(h) * 3600 + int(m) * 60


def load_day(code, date):
    """从补全缓存加载某日分钟数据"""
    p = os.path.join(CACHE, '%s_%s.parquet'
                     % (code.replace('.', '_'), date.replace('-', '')))
    if not os.path.exists(p):
        return None
    d = pd.read_parquet(p)
    d['trade_time'] = pd.to_datetime(d['trade_time'])
    d['hm'] = d['trade_time'].dt.strftime('%H:%M')
    return d.sort_values('hm').reset_index(drop=True)


def get_days(code):
    """返回该股在缓存中所有交易日"""
    prefix = code.replace('.', '_') + '_2026'
    ds = set()
    for f in os.listdir(CACHE):
        if f.startswith(prefix) and f.endswith('.parquet'):
            ds.add(f.split('_')[-1].replace('.parquet', ''))
    return sorted(ds)


def main():
    print('=' * 80)
    print('A 组回放 v2：12:00 送达 -> 13:00 可执行')
    print('=' * 80)
    print('  规则: 只用 13:00 后已完成K线; 信号K线收盘价不用于成交')
    print('  T+1; 三情景(下沿/中点/上沿); 成交标记 unverified')
    print()

    results = []
    for r in RECS:
        code = r['code'] + ('.SH' if r['code'].startswith('6') else '.SZ')
        d8 = r['date'].replace('-', '')
        out = dict(
            recommendation_instance_id='RI_2026_%02d' % r['idx'],
            stock_code=code, stock_name=r['name'],
            selection_date=r['date'],
            delivery_time='12:00',
            first_executable_time='13:00',
            buy_zone_low=r['lo'], buy_zone_high=r['hi'],
            take_profit=r['tp'], stop_loss=r['sl'],
        )
        bars = load_day(code, d8)
        if bars is None:
            out.update(status='no_data_on_selection_date')
            results.append(out)
            continue

        # 选股日全天概况
        out['day_open'] = float(bars.iloc[0]['open'])
        out['day_high'] = float(bars['high'].max())
        out['day_low'] = float(bars['low'].min())
        out['day_close'] = float(bars.iloc[-1]['close'])
        # 12:00 前（不可用）与 13:00 后（可用）
        pre = bars[bars['hm'] <= '11:30']
        post = bars[(bars['hm'] >= '13:01')].reset_index(drop=True)

        out['pre_1200_high'] = float(pre['high'].max()) if len(pre) else None
        out['pre_1200_low'] = float(pre['low'].min()) if len(pre) else None
        out['post_1300_bars'] = len(post)
        if not len(post):
            out.update(status='no_afternoon_bars')
            results.append(out)
            continue

        lo, hi = r['lo'], r['hi']
        # 13:00 后首次进入区间
        ent = None
        for i in range(len(post)):
            if float(post.iloc[i]['low']) <= hi and float(post.iloc[i]['high']) >= lo:
                ent = i
                break
        out['zone_touched_same_day'] = ent is not None

        if ent is None:
            out['status'] = 'zone_not_touched_same_day'
            out['post_1300_low'] = float(post['low'].min())
            out['post_1300_min_vs_zone_high'] = float(post['low'].min()) / hi - 1
            results.append(out)
            continue

        out['first_entry_time'] = post.iloc[ent]['hm']
        # 三情景
        scen = {}
        for tag, px in (('low', lo), ('mid', (lo + hi) / 2), ('high', hi)):
            ti = None
            for j in range(ent, len(post)):
                if float(post.iloc[j]['low']) <= px:
                    ti = j
                    break
            if ti is None:
                scen[tag] = dict(touched=False, fill_status='not_touched')
                continue
            if ti + 1 >= len(post):
                scen[tag] = dict(touched=True, fill_status='no_next_bar',
                                 touch_time=post.iloc[ti]['hm'])
                continue
            fill_px = float(post.iloc[ti + 1]['open'])
            scen[tag] = dict(
                touched=True, touch_time=post.iloc[ti]['hm'],
                fill_time=post.iloc[ti + 1]['hm'],
                fill_px=fill_px,
                fill_status='simulated_fill_candidate',
                fill_verified='unverified')
        out['scenarios'] = scen
        out['status'] = 'zone_touched_same_day'

        # 后续交易日表现（用于止盈/止损/持有期）
        days = get_days(code)
        later = [x for x in days if x > d8]
        out['later_trading_days_available'] = later[:6]
        perf = {}
        for tag, s in scen.items():
            if s.get('fill_status') != 'simulated_fill_candidate':
                continue
            fpx = s['fill_px']
            seq = []
            # 当日剩余
            fi = None
            for j in range(len(post)):
                if post.iloc[j]['hm'] == s['fill_time']:
                    fi = j
                    break
            if fi is not None:
                for j in range(fi, len(post)):
                    seq.append(('D0', post.iloc[j]['hm'],
                                float(post.iloc[j]['high']),
                                float(post.iloc[j]['low']),
                                float(post.iloc[j]['close'])))
            for d in later[:6]:
                db = load_day(code, d)
                if db is None:
                    continue
                seq.append(('D+', d, float(db['high'].max()),
                            float(db['low'].min()), float(db.iloc[-1]['close'])))
            hit_tp = next((x[0] + ' ' + x[1] for x in seq
                           if x[2] >= r['tp']), None)
            hit_sl = next((x[0] + ' ' + x[1] for x in seq
                           if x[3] <= r['sl']), None)
            perf[tag] = dict(
                fill_px=fpx,
                first_tp_time=hit_tp, first_sl_time=hit_sl,
                last_close=(seq[-1][4] if seq else None),
                ret_to_last_close=((seq[-1][4] / fpx - 1) if seq else None),
                mfe=max((x[2] / fpx - 1) for x in seq) if seq else None,
                mae=min((x[3] / fpx - 1) for x in seq) if seq else None,
            )
        out['performance'] = perf
        results.append(out)

    # 输出
    p = os.path.join(FL, 'analysis_records', 'A_advisor_raw',
                     'batch1_replay_v2.json')
    with open(p, 'w', encoding='utf-8') as f:
        json.dump(dict(
            group='A', group_label='投顾原始价格执行',
            policy='delivery_1200 -> first_executable_1300 (Case A)',
            generated_at='2026-12-11T13:30:00+08:00',
            data_source='API补全缓存 _data_cache',
            results=results), f, ensure_ascii=False, indent=1)
    print('  已写: %s' % p)

    # 打印
    print('\n  %-4s %-9s %-12s %-12s %-14s %s' %
          ('#', '名称', '入选日', '13:00后首入', '状态', '说明'))
    for x in results:
        print('  %-4s %-9s %-12s %-12s %-14s %s' % (
            x['recommendation_instance_id'][-2:], x['stock_name'],
            x['selection_date'], x.get('first_entry_time', '-'),
            x['status'],
            ('未触及, 距上沿%.2f%%' % (100 * x['post_1300_min_vs_zone_high']))
            if x['status'] == 'zone_not_touched_same_day' else ''))

    print('\n  ⚠️ 所有成交 simulated_fill_candidate + unverified')


if __name__ == '__main__':
    main()
