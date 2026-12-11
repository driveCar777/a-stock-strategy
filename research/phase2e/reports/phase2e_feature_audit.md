# 阶段1 特征正确性审计

生成时间：2026-12-11 09:49:40

**结果：PASS 24 / FAIL 0 / WARN 0**

| 编号 | 检查项 | 结果 | 详情 |
|---|---|---|---|
| A1.1 | data_cutoff_date 严格早于 target_trade_date | PASS | 520 条全部合规 |
| A1.2 | data_cutoff_date == T-1 交易日 | PASS | 抽查 200 条全部正确 |
| A2.1 | atr14 独立重算一致 | PASS | 核对 40 条，不一致 0 |
| A2.2 | high20 独立重算一致 | PASS | 核对 40 条，不一致 0 |
| A2.3 | hv20 独立重算一致 | PASS | 核对 40 条，不一致 0 |
| A2.4 | 含T日重算结果不同（证明未用T日） | PASS | 9/20 条不同 |
| A3.1 | last_bar 严格早于 predict_time | PASS | 全部合规 |
| A3.2 | bars_used == 已完成K线根数 | PASS | 抽查 30 条全部一致 |
| A4.1 | atr14_pct 全部为正 | PASS | 范围 1.07% ~ 16.24% |
| A4.2 | atr14_pct < 20%（异常值检查） | PASS | 最大 16.24% |
| A6.1 | high20 >= low20 | PASS | 0 违规 |
| A6.2 | high20 >= prev_close 或 差距合理 | PASS | high20 >= prev_close 占比 100.0% |
| A6.3 | high10 <= high20 | PASS | 0 违规 |
| A7.1 | VWAP 落在日内高低点区间内 | PASS | 100.00% 合规 |
| A7.2 | VWAP 为正 | PASS | 最小 1.95 |
| A7.3 | dev_from_vwap 在合理区间（±30%） | PASS | 最大偏离 8.34% |
| A8.1 | 样本口径：交易/股票/日 | PASS | 交易 520 / 唯一股票 423 / 交易日 98 |
| A8.2 | 每日样本数分布 | PASS | 均值 5.3，中位 5，最小 2，最大 10 |
| A9.atr14_pct | atr14_pct 无空值 | PASS | 0/520 空 |
| A9.hv20 | hv20 无空值 | PASS | 0/520 空 |
| A9.high20 | high20 无空值 | PASS | 0/520 空 |
| A9.low20 | low20 无空值 | PASS | 0/520 空 |
| A9.ma20 | ma20 无空值 | PASS | 0/520 空 |
| A9.prev_close | prev_close 无空值 | PASS | 0/520 空 |
