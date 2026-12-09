# -*- coding: utf-8 -*-
"""自动扫描选股：不需要任何输入，直接从全市场筛

打分与回测一致（无未来函数）：
  score = -1.0*z(量比) - 0.9*z(距20日高) - 0.6*z(5日涨幅)
三个因子都只用「基准日收盘及更早」的数据。
"""
import sys, os, warnings
warnings.filterwarnings('ignore')
sys.path.insert(0, r'D:\DeepseekHarness\股票分析投资')
sys.path.insert(0, r'D:\DeepseekHarness\股票分析投资\.pylibs')
import pandas as pd, numpy as np

WS = r'D:\DeepseekHarness\股票分析投资'
PANEL_FULL = os.path.join(WS, 'panel_full.parquet')
PANEL_POOL = os.path.join(WS, 'panel2.parquet')
MAIN_PREFIX = ('000', '001', '002', '003', '600', '601', '603', '605')


def load_daily(pool_only=False):
    path = PANEL_POOL if pool_only else (PANEL_FULL if os.path.exists(PANEL_FULL) else PANEL_POOL)
    p = pd.read_parquet(path)
    p['date'] = p['date'].astype(str)
    return p, os.path.basename(path)


def scan(top=15, pool_only=False, min_score=-99):
    """按三因子打分返回候选（尚未查实时行情）"""
    p, src = load_daily(pool_only)
    p = p.sort_values(['code', 'date']).reset_index(drop=True)
    g = p.groupby('code', sort=False)
    # 现算三个因子（只用基准日及更早的数据）
    if 'v0945' in p:
        p['_v5'] = g['v0945'].transform(lambda s: s.shift(1).rolling(5, min_periods=3).mean())
        p['_vr'] = (p['v0945'] / p['_v5']).replace([np.inf, -np.inf], np.nan)
    else:
        p['_vr'] = np.nan
    p['_h20'] = g['day_h'].transform(lambda s: s.shift(1).rolling(20, min_periods=10).max())
    p['_dd'] = p['prev_close'] / p['_h20'] - 1
    p['_m5'] = p['prev_close'] / g['day_c'].shift(6) - 1

    last = p['date'].max()
    d = p[p['date'] == last].copy()
    d = d[d['code'].str[:3].isin(MAIN_PREFIX)]
    if 'name' in d.columns:
        d = d[~d['name'].astype(str).str.upper().str.contains('ST')]
    for c in ['_vr', '_dd', '_m5']:
        sd = d[c].std()
        d['z' + c] = (d[c] - d[c].mean()) / sd if sd and sd > 0 else 0.0
    d['score'] = -1.0 * d['z_vr'] - 0.9 * d['z_dd'] - 0.6 * d['z_m5']
    d = d[d['score'] > min_score].sort_values('score', ascending=False).head(top)
    d = d.rename(columns={'_vr': 'vr', '_dd': 'dd20', '_m5': 'mom5'})
    cols = [c for c in ['code', 'name', 'date', 'day_c', 'prev_close', 'score',
                        'vr', 'dd20', 'mom5', 'limit_up'] if c in d.columns]
    d = d.loc[:, ~d.columns.duplicated()][cols]
    return d.reset_index(drop=True), src, last


def check_live(codes, cap=20000.0, per_cap=0.10):
    """查实时行情，判定能否买入"""
    import live
    out = []
    for c in codes:
        try:
            s = live.latest(c)
            if not s:
                continue
            px = s['price']
            lu = round(s['pre_close'] * (1 + live.limit_pct(c)), 2)
            row = dict(code=c, name=s.get('name'), price=px, pre_close=s['pre_close'],
                       chg=px / s['pre_close'] - 1 if s['pre_close'] else np.nan,
                       limit_up=lu, at_limit_up=px >= lu - 1e-9)
            if row['at_limit_up']:
                row['ok'], row['why'] = False, '已涨停，买不进'
            elif px * 100 > cap * 0.20 + 1e-9:
                row['ok'], row['why'] = False, '一手超过 20% 仓位'
            else:
                sh = int((cap * per_cap) // (px * 100)) * 100
                if sh == 0 and px * 100 <= cap * 0.20 + 1e-9:
                    sh = 100
                row['ok'], row['why'], row['shares'] = True, '', sh
            out.append(row)
        except Exception:
            continue
    return out
