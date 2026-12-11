# -*- coding: utf-8 -*-
r"""phase2e 阶段2：五种价格区间模型独立测试

测试重点（用户要求）：
  T1 统一输出字段完整性
  T2 区间内部一致性约束
  T3 盘前模型时间边界（只用 T-1）
  T4 盘中模型时间边界（只用已完成K线）
  T5 ATR 计算正确性（独立重算）
  T6 VWAP 单位正确性
  T7 支撑阻力时间边界（不使用 T 日）
  T8 状态纪律（不得强行生成区间）
  T9 2026H2 静态代理字段未被用作硬过滤
  T10 vol_ratio 未被填 0
  T11 盘中信号与成交时间的先后关系（last_bar < predict_time）
"""
import os
import sys

WS = r'D:\DeepseekHarness\股票分析投资'
sys.path.insert(0, WS)
sys.path.insert(0, os.path.join(WS, '.pylibs'))
sys.path.insert(0, r'C:\Users\Phoenix\.pylibs')
sys.path.insert(0, os.path.join(WS, 'research', 'phase2e', 'models'))
sys.path.insert(0, os.path.join(WS, 'research', 'phase2d'))
import pandas as pd
import numpy as np

OUT = os.path.join(WS, 'research', 'phase2e', 'outputs')
FEAT = os.path.join(OUT, 'phase2e_model_features.csv')
INTRA = os.path.join(OUT, 'phase2e_intraday_features.csv')

from phase2e_models_common import OUTPUT_COLS

PASS, FAIL = [], []


def chk(no, name, ok, detail=''):
    st = 'PASS' if ok else 'FAIL'
    (PASS if ok else FAIL).append((no, name, detail))
    print('  [%s] %-50s %s' % (st, name, detail))


MODELS = {
    'M1_atr': 'phase2e_zone_M1_atr.csv',
    'M2_sr': 'phase2e_zone_M2_sr.csv',
    'M3_vwap': 'phase2e_zone_M3_vwap.csv',
    'M4_pullback': 'phase2e_zone_M4_pullback.csv',
    'M5_breakout': 'phase2e_zone_M5_breakout.csv',
}
PREMARKET = ['M1_atr', 'M2_sr']
INTRADAY = ['M3_vwap', 'M4_pullback', 'M5_breakout']


def load(name):
    p = os.path.join(OUT, MODELS[name])
    return pd.read_csv(p, encoding='utf-8-sig', dtype={
        'message_id': str, 'stock_code': str, 'target_trade_date': str,
        'predict_time': str, 'data_cutoff_time': str})


def main():
    print('=' * 84)
    print('阶段2：五种模型独立测试')
    print('=' * 84)

    data = {k: load(k) for k in MODELS}

    # ---------- T1 输出字段完整性 ----------
    print('\n[T1] 统一输出字段')
    for k, df in data.items():
        miss = [c for c in OUTPUT_COLS if c not in df.columns]
        chk('T1.%s' % k, '%s 含全部 %d 个统一字段' % (k, len(OUTPUT_COLS)),
            len(miss) == 0, ('缺 %s' % miss) if miss else '完整')

    # ---------- T2 区间内部一致性 ----------
    print('\n[T2] 区间内部一致性（仅 buy_zone 行）')
    for k, df in data.items():
        b = df[df['model_state'] == 'buy_zone'].copy()
        if not len(b):
            chk('T2.%s' % k, '%s 无 buy_zone 行' % k, True, 'skip')
            continue
        for c in ('buy_zone_low', 'buy_zone_high', 'risk_invalid_price',
                  'max_chase_price', 'target_zone_low', 'target_zone_high',
                  'preferred_entry'):
            b[c] = pd.to_numeric(b[c], errors='coerce')
        ok1 = (b['buy_zone_low'] <= b['buy_zone_high']).all()
        ok2 = (b['risk_invalid_price'] < b['buy_zone_low']).all()
        ok3 = (b['max_chase_price'] >= b['buy_zone_high']).all()
        ok4 = (b['target_zone_low'] <= b['target_zone_high']).all()
        ok5 = ((b['preferred_entry'] >= b['buy_zone_low']) &
               (b['preferred_entry'] <= b['buy_zone_high'])).all()
        chk('T2.%s.1' % k, '%s bz_low <= bz_high' % k, bool(ok1))
        chk('T2.%s.2' % k, '%s risk < bz_low' % k, bool(ok2),
            '' if ok2 else '%d 违规' % int((b['risk_invalid_price'] >= b['buy_zone_low']).sum()))
        chk('T2.%s.3' % k, '%s chase >= bz_high' % k, bool(ok3))
        chk('T2.%s.4' % k, '%s tz_low <= tz_high' % k, bool(ok4))
        chk('T2.%s.5' % k, '%s preferred 在区间内' % k, bool(ok5),
            '' if ok5 else '违规 %d' % int(((b['preferred_entry'] < b['buy_zone_low']) |
                                          (b['preferred_entry'] > b['buy_zone_high'])).sum()))

    # ---------- T3 盘前时间边界 ----------
    print('\n[T3] 盘前模型时间边界')
    f = pd.read_csv(FEAT, encoding='utf-8-sig', dtype=str)
    for c in ('prev_close', 'preferred_entry'):
        pass
    for k in PREMARKET:
        df = data[k]
        ok_pred = df['predict_time'].astype(str).str.contains('09:28').all()
        chk('T3.%s.1' % k, '%s predict_time 全为 09:28' % k, bool(ok_pred))
        # cutoff 必须严格早于 target_trade_date
        cut = df['data_cutoff_time'].astype(str).str.replace('-', '')
        tgt = df['target_trade_date'].astype(str).str.replace('-', '')
        ok_cut = (cut < tgt).all()
        chk('T3.%s.2' % k, '%s cutoff < target_date' % k, bool(ok_cut),
            '' if ok_cut else '%d 违规' % int((cut >= tgt).sum()))
        # cutoff 必须等于 T-1（用特征表核对）
        m = df[['message_id', 'stock_code', 'target_trade_date',
                'data_cutoff_time']].merge(
            f[['message_id', 'stock_code', 'target_trade_date',
               'data_cutoff_date']],
            on=['message_id', 'stock_code', 'target_trade_date'], how='left')
        same = (m['data_cutoff_time'].astype(str).str.replace('-', '') ==
                m['data_cutoff_date'].astype(str).str.replace('-', ''))
        chk('T3.%s.3' % k, '%s cutoff 与特征表一致' % k, bool(same.all()),
            '不一致 %d' % int((~same).sum()))

    # ---------- T4/T11 盘中间边界 ----------
    print('\n[T4/T11] 盘中模型时间边界')
    it = pd.read_csv(INTRA, encoding='utf-8-sig', dtype=str)
    for k in INTRADAY:
        df = data[k]
        ok_eq = (df['predict_time'].astype(str) ==
                 df['data_cutoff_time'].astype(str)).all()
        chk('T4.%s.1' % k, '%s cutoff == predict_time' % k, bool(ok_eq))
        # 通过 (message_id, stock_code, date, predict_time) 关联特征，核对 last_bar < predict_time
        m = df[['message_id', 'stock_code', 'target_trade_date',
                'predict_time']].merge(
            it[['message_id', 'stock_code', 'target_trade_date',
                'predict_time', 'last_bar', 'bars_used']],
            on=['message_id', 'stock_code', 'target_trade_date', 'predict_time'],
            how='left')
        mm = m[m['last_bar'].notna() & (m['last_bar'] != '')]
        ok_lb = (mm['last_bar'].astype(str) < mm['predict_time'].astype(str)).all()
        chk('T11.%s' % k, '%s last_bar < predict_time' % k, bool(ok_lb),
            '' if ok_lb else '%d 违规' % int((mm['last_bar'].astype(str) >=
                                             mm['predict_time'].astype(str)).sum()))
        # 行数应与特征表一致
        chk('T4.%s.2' % k, '%s 行数 = 特征表盘中行数' % k,
            len(df) == len(it), '%d vs %d' % (len(df), len(it)))

    # ---------- T5 ATR 正确性 ----------
    print('\n[T5] ATR 计算正确性')
    d = pd.read_parquet(os.path.join(OUT, 'daily_cache.parquet'))
    d['date'] = d['date'].astype(str)
    by_code = {c: g.sort_values('date') for c, g in d.groupby('code')}
    f2 = pd.read_csv(FEAT, encoding='utf-8-sig', dtype={
        'stock_code': str, 'target_trade_date': str})
    f2['atr14'] = pd.to_numeric(f2['atr14'], errors='coerce')
    f2['prediction_time_x'] = f2['prediction_time']
    bad = 0
    checked = 0
    for _, r in f2.sample(min(30, len(f2)), random_state=11).iterrows():
        g = by_code.get(r['stock_code'])
        if g is None:
            continue
        cutoff = str(r['data_cutoff_date']).replace('-', '')
        gh = g[g['date'] <= cutoff]
        if len(gh) < 15:
            continue
        seg = gh.iloc[-15:]
        trs = []
        for i in range(1, len(seg)):
            h = float(seg.iloc[i]['high'])
            l = float(seg.iloc[i]['low'])
            pc = float(seg.iloc[i - 1]['close'])
            trs.append(max(h - l, abs(h - pc), abs(l - pc)))
        exp = np.mean(trs)
        if abs(exp - r['atr14']) > 1e-6:
            bad += 1
        checked += 1
    chk('T5.1', 'ATR14 独立重算一致', bad == 0,
        '核对 %d 条，不一致 %d' % (checked, bad))

    # ---------- T6 VWAP 单位 ----------
    print('\n[T6] VWAP 单位正确性')
    ok = it[it['state'] == 'ok'].copy()
    for c in ('vwap', 'last_price', 'day_high_so_far', 'day_low_so_far'):
        ok[c] = pd.to_numeric(ok[c], errors='coerce')
    inrange = (ok['vwap'] >= ok['day_low_so_far'] * 0.999) & \
              (ok['vwap'] <= ok['day_high_so_far'] * 1.001)
    chk('T6.1', 'VWAP 落在日内高低区间', bool(inrange.all()),
        '违规 %d' % int((~inrange).sum()))
    # VWAP 与 last_price 量级应相近（同一量纲）
    ratio = (ok['vwap'] / ok['last_price']).dropna()
    chk('T6.2', 'VWAP/last_price 量级接近（0.5~2.0）',
        bool(((ratio > 0.5) & (ratio < 2.0)).all()),
        '范围 %.3f~%.3f' % (ratio.min(), ratio.max()))
    chk('T6.3', 'vol_unit 字段存在', 'vol_unit' in it.columns,
        str(set(it['vol_unit'].dropna().unique())))

    # ---------- T7 支撑阻力时间边界 ----------
    print('\n[T7] 支撑阻力时间边界')
    bad_sr = 0
    checked_sr = 0
    f2['high20'] = pd.to_numeric(f2['high20'], errors='coerce')
    for _, r in f2.sample(min(30, len(f2)), random_state=13).iterrows():
        g = by_code.get(r['stock_code'])
        if g is None:
            continue
        cutoff = str(r['data_cutoff_date']).replace('-', '')
        gh = g[g['date'] <= cutoff]
        if len(gh) < 20:
            continue
        exp = float(gh.iloc[-20:]['high'].max())
        if abs(exp - r['high20']) > 1e-6:
            bad_sr += 1
        checked_sr += 1
    chk('T7.1', 'high20 只用 T-1 及以前', bad_sr == 0,
        '核对 %d 条，不一致 %d' % (checked_sr, bad_sr))

    # ---------- T8 状态纪律 ----------
    print('\n[T8] 状态纪律')
    for k, df in data.items():
        b = df[df['model_state'] == 'buy_zone']
        if not len(b):
            chk('T8.%s' % k, '%s 无 buy_zone' % k, True, 'skip')
            continue
        for c in ('buy_zone_low', 'buy_zone_high', 'preferred_entry',
                  'max_chase_price', 'risk_invalid_price',
                  'target_zone_low', 'target_zone_high'):
            b[c] = pd.to_numeric(b[c], errors='coerce')
        hasnull = b[['buy_zone_low', 'buy_zone_high', 'risk_invalid_price',
                     'target_zone_low', 'target_zone_high']].isna().any(axis=1)
        chk('T8.%s' % k, '%s buy_zone 行区间字段无空值' % k,
            not bool(hasnull.any()), '空值 %d' % int(hasnull.sum()))
    # 非 buy_zone 行不应有完整区间
    for k, df in data.items():
        nb = df[df['model_state'] != 'buy_zone']
        if not len(nb):
            continue
        allnull = nb[['buy_zone_low', 'buy_zone_high']].isna().all(axis=1)
        chk('T8.%s.2' % k, '%s 非buy_zone行不给区间' % k, bool(allnull.all()),
            '仍有区间 %d' % int((~allnull).sum()))

    # ---------- T9 静态代理字段未被硬过滤 ----------
    print('\n[T9] 2026H2 静态代理字段未用作硬过滤')
    model_dir = os.path.join(WS, 'research', 'phase2e', 'models')
    hits = []
    for fn in os.listdir(model_dir):
        if not fn.startswith('phase2e_model_') or not fn.endswith('.py'):
            continue
        if 'common' in fn:
            continue
        src = open(os.path.join(model_dir, fn), encoding='utf-8').read()
        for kw in ('is_st', 'industry', 'float_mv'):
            if kw in src:
                hits.append((fn, kw))
    chk('T9.1', '模型代码未使用 is_st/industry/float_mv', len(hits) == 0,
        str(hits) if hits else '零引用')

    # ---------- T10 vol_ratio 未填 0 ----------
    print('\n[T10] vol_ratio 未被填 0')
    vr = pd.to_numeric(f2['prev_vol_ratio'], errors='coerce') \
        if 'prev_vol_ratio' in f2.columns else None
    f3 = pd.read_csv(FEAT, encoding='utf-8-sig', dtype=str)
    vr = pd.to_numeric(f3['prev_vol_ratio'], errors='coerce')
    chk('T10.1', 'vol_ratio 缺失保持 NaN（未填0）',
        int(vr.isna().sum()) > 0 and int((vr == 0).sum()) == 0,
        '空 %d / 零 %d' % (int(vr.isna().sum()), int((vr == 0).sum())))

    # ---------- 汇总 ----------
    print('\n' + '=' * 84)
    print('测试结果: PASS %d / FAIL %d' % (len(PASS), len(FAIL)))
    if FAIL:
        print('\n❌ 失败项:')
        for no, name, d2 in FAIL:
            print('  [%s] %s  %s' % (no, name, d2))
    print('=' * 84)
    return 0 if not FAIL else 1


if __name__ == '__main__':
    sys.exit(main())
