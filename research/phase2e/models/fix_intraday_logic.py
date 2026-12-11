# -*- coding: utf-8 -*-
"""修正盘中模型逻辑问题

问题1（M5）：state=buy_zone 时价格可能高于 buy_zone_high，状态与区间矛盾
问题2（M3/M4）：缺少「相对昨收仍偏高」保护，可能给出追高区间

修正方式：
  M5: 严格判断 px 是否落在 [bz_low, bz_high] 内
  M3/M4: 新增先验风险保护 MAX_ABOVE_PREV（当前价相对昨收涨幅上限）
"""
import os

WS = r'D:\DeepseekHarness\股票分析投资'
M = os.path.join(WS, 'research', 'phase2e', 'models')


def patch_m5():
    p = os.path.join(M, 'phase2e_model_breakout_retest.py')
    s = open(p, encoding='utf-8').read()

    # 1. 新增参数
    s = s.replace(
        "FAR_ABOVE = 0.030       # 现价高于 level 3% 以上 -> 无回踩，wait",
        "FAR_ABOVE = 0.030       # 现价高于 level 3% 以上 -> 无回踩，wait\nMAX_ABOVE_PREV = 0.050  # 现价相对昨收涨幅上限（先验风险保护）")

    # 2. merge prev_close
    s = s.replace(
        "df = it.merge(pm[key + ['stock_name', 'high20']], on=key, how='left')",
        "df = it.merge(pm[key + ['stock_name', 'high20', 'prev_close']], on=key, how='left')")
    s = s.replace(
        "              'bars_used', 'high20']:",
        "              'bars_used', 'high20', 'prev_close']:")

    # 3. 替换状态判断块
    old = """        # 已远离突破位（无回踩机会）
        gap = px / level - 1
        if gap > FAR_ABOVE:
            push(r, S_WAIT, '现价高于突破位 %.2f%%，无回踩机会'
                 % (100 * gap),
                 data_quality='ok', note='gap=%.4f' % gap)
            continue

        bz_low = level * (1 - BZ_LOW)
        bz_high = level * (1 + BZ_HIGH)
        chase = level * (1 + CHASE_UP)
        risk = level * (1 - RISK_TOL)
        t_low = hi * (1 - T_TOL)
        t_high = hi * (1 + T_UP)

        push(r, S_BUY, '已突破 %.2f，回踩至 %.2f%% 附近'
             % (level, 100 * gap),
             bz_low=bz_low, bz_high=bz_high, pref=level, chase=chase,
             risk=risk, tz_low=t_low, tz_high=t_high,
             data_quality='ok',
             note='level=%.3f px=%.3f hi=%.3f gap=%.4f'
                  % (level, px, hi, gap))"""

    new = """        # 已远离突破位（无回踩机会）
        gap = px / level - 1
        if gap > FAR_ABOVE:
            push(r, S_WAIT, '现价高于突破位 %.2f%%，无回踩机会'
                 % (100 * gap),
                 data_quality='ok', note='gap=%.4f' % gap)
            continue

        bz_low = level * (1 - BZ_LOW)
        bz_high = level * (1 + BZ_HIGH)

        # 严格判断价格是否落在区间内（修正：原版可能 price > bz_high 仍判 buy_zone）
        if px > bz_high:
            push(r, S_WAIT, '现价 %.2f 高于买入区间上沿 %.2f，不追'
                 % (px, bz_high),
                 data_quality='ok',
                 note='level=%.3f px=%.3f gap=%.4f' % (level, px, gap))
            continue
        if px < bz_low:
            push(r, S_WAIT, '现价 %.2f 低于买入区间下沿 %.2f，等回踩确认'
                 % (px, bz_low),
                 data_quality='ok',
                 note='level=%.3f px=%.3f gap=%.4f' % (level, px, gap))
            continue

        # 相对昨收仍偏高 -> 不追
        pc = r.get('prev_close')
        if pc is not None and not (isinstance(pc, float) and pc != pc) and pc > 0:
            up = px / pc - 1
            if up > MAX_ABOVE_PREV:
                push(r, S_WAIT, '现价相对昨收仍高 %.2f%%（上限 %.0f%%），不追'
                     % (100 * up, 100 * MAX_ABOVE_PREV),
                     data_quality='ok', note='up_vs_prev=%.4f' % up)
                continue

        chase = level * (1 + CHASE_UP)
        risk = level * (1 - RISK_TOL)
        t_low = hi * (1 - T_TOL)
        t_high = hi * (1 + T_UP)

        push(r, S_BUY, '已突破 %.2f，回踩至区间 [%.2f, %.2f]'
             % (level, bz_low, bz_high),
             bz_low=bz_low, bz_high=bz_high, pref=level, chase=chase,
             risk=risk, tz_low=t_low, tz_high=t_high,
             data_quality='ok',
             note='level=%.3f px=%.3f hi=%.3f gap=%.4f'
                  % (level, px, hi, gap))"""
    n = s.count(old)
    s = s.replace(old, new)
    open(p, 'w', encoding='utf-8').write(s)
    print('M5 修正: %d 处' % n)


def patch_m3():
    p = os.path.join(M, 'phase2e_model_vwap.py')
    s = open(p, encoding='utf-8').read()
    s = s.replace(
        "MIN_BARS = 3            # 至少 3 根已完成K线才有意义",
        "MIN_BARS = 3            # 至少 3 根已完成K线才有意义\nMAX_ABOVE_PREV = 0.050  # 现价相对昨收涨幅上限（先验风险保护）")
    old = """        # 已触发，但未见回升确认
        if recover < RECOVER_MIN:"""
    new = """        # 相对昨收仍偏高 -> 不追
        pc = r.get('prev_close')
        if pc is not None and not (isinstance(pc, float) and pc != pc) and pc > 0:
            up = px / pc - 1
            if up > MAX_ABOVE_PREV:
                push(r, S_WAIT, '现价相对昨收仍高 %.2f%%（上限 %.0f%%），不追'
                     % (100 * up, 100 * MAX_ABOVE_PREV),
                     data_quality='ok', note='up_vs_prev=%.4f' % up)
                continue

        # 已触发，但未见回升确认
        if recover < RECOVER_MIN:"""
    n = s.count(old)
    s = s.replace(old, new)
    open(p, 'w', encoding='utf-8').write(s)
    print('M3 修正: %d 处' % n)


def patch_m4():
    p = os.path.join(M, 'phase2e_model_opening_pullback.py')
    s = open(p, encoding='utf-8').read()
    s = s.replace(
        "MIN_BARS = 3",
        "MIN_BARS = 3\nMAX_ABOVE_PREV = 0.050  # 现价相对昨收涨幅上限（先验风险保护）")
    s = s.replace(
        "df = it.merge(pm[key + ['stock_name']], on=key, how='left')",
        "df = it.merge(pm[key + ['stock_name', 'prev_close']], on=key, how='left')")
    s = s.replace(
        "    for c in ('last_price', 'day_high_so_far', 'day_low_so_far', 'bars_used'):",
        "    for c in ('last_price', 'day_high_so_far', 'day_low_so_far',\n              'bars_used', 'prev_close'):")
    old = """        if recover < RECOVER_MIN:"""
    new = """        # 相对昨收仍偏高 -> 不追
        pc = r.get('prev_close')
        if pc is not None and not (isinstance(pc, float) and pc != pc) and pc > 0:
            up = px / pc - 1
            if up > MAX_ABOVE_PREV:
                push(r, S_WAIT, '现价相对昨收仍高 %.2f%%（上限 %.0f%%），不追'
                     % (100 * up, 100 * MAX_ABOVE_PREV),
                     data_quality='ok', note='up_vs_prev=%.4f' % up)
                continue

        if recover < RECOVER_MIN:"""
    n = s.count(old)
    s = s.replace(old, new)
    open(p, 'w', encoding='utf-8').write(s)
    print('M4 修正: %d 处' % n)


if __name__ == '__main__':
    patch_m5()
    patch_m3()
    patch_m4()
