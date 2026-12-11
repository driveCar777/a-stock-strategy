# -*- coding: utf-8 -*-
"""从 v3 生成 v4：涨跌停判定改为「订单价格 vs 涨跌停价」

不依赖任何 bar 的 OHLC，彻底消除未完成K线风险。
"""
import os
import shutil

ACC = r'D:\DeepseekHarness\股票分析投资\research\account_sim'
src = os.path.join(ACC, 'account_engine_v3.py')
dst = os.path.join(ACC, 'account_engine_v4.py')

s = open(src, encoding='utf-8').read()

# 替换 buy_check
old_buy = s[s.find('    def buy_check'):s.find('    def sell_check')]
new_buy = '''    def buy_check(code, d, ot, px):
        """只按「订单价格 vs 涨停价」判定，不使用任何 bar 的 OHLC

        理由：订单发生在某根K线的 open 时，该K线尚未走完，
              其 high/low/close 属于未来数据。
        """
        b = bar.get((code, d))
        if b is None:
            rng = code_range.get(code)
            if rng is None or d < rng[0] or d > rng[1]:
                return 'no_data_coverage', '数据覆盖边界', True
            return 'suspended', '当日无日线', False
        pc = float(b['prev_close']) if b['prev_close'] not in (None, '') else None
        if not pc or pc <= 0:
            return 'ok', '', False
        is_st = str(b.get('is_st', '')).strip() == '是'
        up = round(pc * (1 + limit_ratio(code, is_st)) + 1e-9, 2)
        if px >= up - 0.01:
            # 订单价已在涨停价：成交与否无法用1分钟K线证明
            return 'limit_up_unverified', '订单价处于涨停价，无盘口无法验证', True
        return 'ok', '', False

'''
s = s.replace(old_buy, new_buy)

# 替换 sell_check
old_sell = s[s.find('    def sell_check'):s.find('    summary = []')]
new_sell = '''    def sell_check(code, d, px):
        """只按「卖出价 vs 跌停价」判定，不使用任何 bar 的 OHLC"""
        b = bar.get((code, d))
        if b is None:
            rng = code_range.get(code)
            if rng is None or d < rng[0] or d > rng[1]:
                return 'no_data_coverage', '退出时点无日线', True
            return 'suspended', '当日无日线', False
        pc = float(b['prev_close']) if b['prev_close'] not in (None, '') else None
        if not pc or pc <= 0:
            return 'ok', '', False
        is_st = str(b.get('is_st', '')).strip() == '是'
        dn = round(pc * (1 - limit_ratio(code, is_st)) + 1e-9, 2)
        if px <= dn + 0.01:
            return 'limit_down_unverified', '卖出价处于跌停价，无盘口无法验证', True
        return 'ok', '', False

'''
s = s.replace(old_sell, new_sell)

# 调用点：sell_check 需要传价格
s = s.replace("st, rs, unv = sell_check(code, d8)",
              "st, rs, unv = sell_check(code, d8, p['target_price'])")
# 阻塞状态名更新
s = s.replace("if st in ('no_data_coverage', 'suspended',\n                          'confirmed_limit_down_sealed'):",
              "if st in ('no_data_coverage', 'suspended',\n                          'limit_down_unverified'):")
s = s.replace("blk_limit_down=blk_get(a, 'confirmed_limit_down_sealed'),",
              "blk_limit_down=blk_get(a, 'limit_down_unverified'),")
s = s.replace("('blk_limit_down', '一字跌停(确认无法卖)'),",
              "('blk_limit_down', '跌停价无法验证'),")

# 文件头
s = s.replace('P1：账户引擎 v3 —— 按订单时间判定涨跌停（修正未来函数）',
              'P1：账户引擎 v4 —— 纯价格判定涨跌停（消除未完成K线风险）')
s = s.replace("print('P1：账户引擎 v3（按订单时间判定涨跌停）')",
              "print('P1：账户引擎 v4（纯价格判定，不依赖 bar OHLC）')")
s = s.replace('account_summary_v3.csv', 'account_summary_v4.csv')
s = s.replace('account_daily_v3.csv', 'account_daily_v4.csv')
s = s.replace('account_ledger_v3.csv', 'account_ledger_v4.csv')
s = s.replace('account_summary_v3.csv / account_daily_v3.csv / account_ledger_v3.csv',
              'account_summary_v4.csv / account_daily_v4.csv / account_ledger_v4.csv')

open(dst, 'w', encoding='utf-8').write(s)
print('已生成 account_engine_v4.py')
print('  检查 buy_check 是否还引用 bar OHLC:',
      "mb['low']" in s or "mb['open']" in s)
print('  检查 sell_check 是否还引用 bar OHLC:',
      "mn['low']" in s)
