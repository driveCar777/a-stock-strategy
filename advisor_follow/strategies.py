# -*- coding: utf-8 -*-
"""三套参数

A 合理参数   合规 + 宁缺勿滥（评分≤0 不买），回测 19 笔 +6.45%
B 合规满仓   合规 + 每天买前 2 只（不设门槛），回测 44 笔 +8.71%
C 最高收益   单票 20%，突破 10% 上限，回测 44 笔 +13.94%（仅对照，不建议实盘）
"""

REASONABLE = dict(
    name='A 合理参数',
    per_stock=0.10, allow_overflow=True,   # 单票 10%，一手超限时放宽到 20%
    max_stocks=2,
    total_pos=0.5,
    target_hold=1,
    sell_time='1030',
    select='score',
    min_score=0.0,
    min_rprev=0.05,                         # 评分≤0 不买
    min_commission=5.0,
    start_date='2026-10-26',
)

COMPLIANT = dict(
    name='B 合规满仓',
    per_stock=0.10, allow_overflow=True,
    max_stocks=2,
    total_pos=1.0,
    target_hold=1,
    sell_time='1030',
    select='score',
    min_score=-1e9,                        # 不设门槛，每天买评分前 2
    min_commission=5.0,
    start_date='2026-10-26',
)

MAXRET = dict(
    name='C 最高收益参数',
    per_stock=0.20, allow_overflow=True,   # 突破 10% 上限
    max_stocks=2,
    total_pos=1.0,
    target_hold=1,
    sell_time='1030',
    select='score',
    min_score=-1e9,
    min_commission=5.0,
    start_date='2026-10-26',
)

ALL = {'reasonable': REASONABLE, 'compliant': COMPLIANT, 'maxret': MAXRET}

# 高效率版：把评分门槛从 0 放宽到 -1，出手更勤、资金占用更高，回撤几乎不变
EFFICIENT = dict(
    name='D 高效率',
    per_stock=0.10, allow_overflow=True,
    max_stocks=2,
    total_pos=1.0,
    target_hold=1,
    sell_time='1030',
    select='score',
    min_score=-1.0,
    min_rprev=0.05,
    min_commission=5.0,
    start_date='2026-10-26',
)
ALL['efficient'] = EFFICIENT
