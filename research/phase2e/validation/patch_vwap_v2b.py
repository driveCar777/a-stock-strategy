# -*- coding: utf-8 -*-
"""给 VWAP 审计脚本追加 V2b（第三种口径 C）"""
p = r'D:\DeepseekHarness\股票分析投资\research\phase2e\validation\phase2e_vwap_auction_audit.py'
s = open(p, encoding='utf-8').read()

anchor = "    # ---------- V3: 对模型状态的影响 ----------"
assert anchor in s, '锚点未找到'

v2b = '''    # ---------- V2b: VWAP_C（用 auction_open 完整竞价量）----------
    print('\\n[V2b] 第三种口径 C：09:30 用 auction_open 完整量 + 09:31+ 用分钟')
    vwapC = []
    for _, r in t35.iterrows():
        code = str(r['stock_code']).zfill(6)
        d8 = str(r['target_trade_date']).replace('-', '')
        year = int(d8[:4])
        yr = load_year_stock(code, year)
        bars = yr.get(d8)
        if bars is None:
            vwapC.append(None)
            continue
        bars = bars.copy()
        bars['hm'] = bars['hour_min'].astype(str)
        cont = bars[(bars['hm'] > '09:30') & (bars['hm'] < '09:35')]
        ad = auc_cache.get(year)
        row = None
        if ad is not None:
            sub = ad[(ad['code6'] == code) & (ad['trade_date'] == d8)]
            if len(sub):
                row = sub.iloc[0]
        if row is None or not len(cont):
            vwapC.append(None)
            continue
        mult = 100 if year <= 2025 else 1
        vol = float(row['vol']) + float(cont['vol'].astype(float).sum()) * mult
        amt = float(row['amount']) + float(cont['amount'].astype(float).sum())
        vwapC.append(amt / vol if vol > 0 else None)
    t35['vwap_C'] = pd.to_numeric(pd.Series(vwapC), errors='coerce')
    t35['dev_C'] = t35['last_price'] / t35['vwap_C'] - 1
    t35['C_vs_A_pct'] = t35['vwap_C'] / t35['vwap_A'] - 1

    vc = t35.dropna(subset=['vwap_A', 'vwap_C', 'dev_A', 'dev_C'])
    print('  C(正确量) vs A(冻结): VWAP差异 均值%+.4f%% 中位%+.4f%% p5%+.4f%% p95%+.4f%%'
          % (100 * vc['C_vs_A_pct'].mean(), 100 * vc['C_vs_A_pct'].median(),
             100 * vc['C_vs_A_pct'].quantile(.05),
             100 * vc['C_vs_A_pct'].quantile(.95)))
    dshift = (vc['dev_C'] - vc['dev_A']).abs()
    print('  |dev_C - dev_A| 均值 %.4f%% 中位 %.4f%% 最大 %.4f%%'
          % (100 * dshift.mean(), 100 * dshift.median(), 100 * dshift.max()))

'''

s = s.replace(anchor, v2b + anchor)

# V3 里补 state_C
old2 = """    v['state_A'] = v['dev_A'].apply(state_of)
    v['state_B'] = v['dev_B'].apply(state_of)"""
new2 = """    v['state_A'] = v['dev_A'].apply(state_of)
    v['state_B'] = v['dev_B'].apply(state_of)
    t35['state_C'] = t35['dev_C'].apply(state_of)
    vc2 = t35.dropna(subset=['dev_A', 'dev_C'])
    chg_c = (vc2['dev_A'].apply(state_of) != vc2['dev_C'].apply(state_of)).sum()
    print('  C口径状态改变: %d / %d (%.1f%%)'
          % (chg_c, len(vc2), 100 * chg_c / len(vc2)))"""
s = s.replace(old2, new2)

open(p, 'w', encoding='utf-8').write(s)
print('V2b 已插入, state_C 已补')
