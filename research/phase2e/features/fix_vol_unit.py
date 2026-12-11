# -*- coding: utf-8 -*-
"""修正成交量单位不一致问题

发现：
  2025 及以前（仓库年度包 CSV）：成交量单位 = 手（1手=100股）
  2026（生产 parquet）        ：成交量单位 = 股

影响：
  - VWAP = amount / vol 在 2025 需 /100
  - 日线补建的 vol 在 2026 不应 ×100
"""
import os
import sys

WS = r'D:\DeepseekHarness\股票分析投资'


def patch_features():
    p = os.path.join(WS, 'research', 'phase2e', 'features', 'phase2e_features.py')
    s = open(p, encoding='utf-8').read()

    old = """            cum_vol = float(av['vol'].astype(float).sum())      # 手
            cum_amt = float(av['amount'].astype(float).sum())   # 元
            vwap = (cum_amt / (cum_vol * 100)) if cum_vol > 0 else None"""
    new = """            cum_vol_raw = float(av['vol'].astype(float).sum())
            cum_amt = float(av['amount'].astype(float).sum())   # 元
            # 成交量单位不一致（已审计确认）：
            #   2025 及以前（仓库年度包 CSV）= 手（1手=100股）
            #   2026（生产 parquet）        = 股
            cum_vol = cum_vol_raw * 100 if year <= 2025 else cum_vol_raw
            vwap = (cum_amt / cum_vol) if cum_vol > 0 else None"""
    n = s.count(old)
    s = s.replace(old, new)
    # 记录单位
    old2 = "                cum_vol=cum_vol,"
    new2 = "                cum_vol=cum_vol,\n                vol_unit=('手' if year <= 2025 else '股'),"
    n2 = s.count(old2)
    s = s.replace(old2, new2)
    open(p, 'w', encoding='utf-8').write(s)
    print('features.py: VWAP 单位修正 %d 处, vol_unit 字段 %d 处' % (n, n2))


def patch_supplement():
    p = os.path.join(WS, 'research', 'phase2e', 'features',
                     'phase2e_daily_supplement.py')
    s = open(p, encoding='utf-8').read()
    old = """            vol_hand = float(bars['vol'].astype(float).sum())   # 手
            amt = float(bars['amount'].astype(float).sum())      # 元
            rec.append(dict(code=c, date=d8, open=o, high=hi, low=lo, close=cl,
                            vol=vol_hand * 100, amount=amt))     # vol 统一为 股"""
    new = """            # 2026 生产 parquet 的 vol 单位已是「股」（已审计确认），不再 ×100
            vol_shares = float(bars['vol'].astype(float).sum())
            amt = float(bars['amount'].astype(float).sum())      # 元
            rec.append(dict(code=c, date=d8, open=o, high=hi, low=lo, close=cl,
                            vol=vol_shares, amount=amt))"""
    n = s.count(old)
    s = s.replace(old, new)
    open(p, 'w', encoding='utf-8').write(s)
    print('daily_supplement.py: 成交量单位修正 %d 处' % n)


if __name__ == '__main__':
    patch_features()
    patch_supplement()
