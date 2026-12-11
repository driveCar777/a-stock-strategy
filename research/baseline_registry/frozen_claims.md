# 历史核心结论（冻结）

**规则：本文件结论不可改写。更正必须通过新增 C 编号 + 更正记录。**

冻结版本：v1.0.0  
Git commit：`324a51f`  
分支：`feature/advisor-decision-assistant-v1`  
冻结时间：2026-12-11 10:55:38

| 编号 | 结论 | 阶段 | 出处 | 状态 |
|---|---|---|---|---|
| C1 | 520 交易样本 ≠ 520 独立观测（分布在 98 个交易日） | 阶段1 | phase2e_features_report.md | 冻结 |
| C2 | 成交量单位不一致：2025 仓库 CSV=手(×100股)，2026 生产 parquet=股 | 阶段1 | phase2e_features_report.md §5.1 | 冻结 |
| C3 | 2026H2 日线为分钟聚合（仓库日线止于 2026-04-24），静态字段为代理 | 阶段1 | phase2e_features_report.md §5.2 | 冻结 |
| C4 | M1 ATR 区间触及率 36.0%（187/519），未触及时距上沿 3.43% | 阶段3 | phase2e_backtest_premarket_report.md §2.1 | 冻结 |
| C5 | M1 三情景 D1 中位全负：-1.39% / -0.59% / -0.35%，胜率 42-47% | 阶段3 | phase2e_backtest_premarket_report.md §2.3 | 冻结 |
| C6 | 首板次日在 M1/M3/M4/M5 全负：-1.21% / -0.59% / -0.88% / -1.56% | 阶段3+4 | 两份 backtest 报告 | 冻结 |
| C7 | 大跌反包在 M1/M3/M4 为正（+5.63%~+7.3%），但样本仅 11-21 | 阶段3+4 | 两份 backtest 报告 | 冻结 |
| C8 | VWAP 09:30 分钟量仅完整竞价量的 75.5%（中位），仅 35% 完全一致 | 阶段4 | phase2e_backtest_intraday_report.md §一 | 冻结 |
| C9 | trailing 去除 Top5% 后均值塌陷（+1.52%→+0.26%，去 Top10% 转负） | 阶段5+6 | phase2e_walkforward_report.md §八 | 冻结 |
| C10 | 【已更正】最长连续亏损：按交易时间顺序 21 笔；按交易日 4 个连续亏损日。原报告「265 笔」为错误统计 | 阶段6补 | phase2e_stage6_supplement_audit.md §一 | 已更正 |
| C11 | 无任何「入场模型×退出策略」组合达到「可靠 Edge」标准 | 阶段6 | phase2e_walkforward_report.md §十三 | 冻结 |

---

## C10 完整更正记录（不静默覆盖原报告）

### 原始（错误）表述

> 阶段6 报告 §八：**最大连续亏损笔数 265 / 397（66.8%）**

### 错误原因

`phase2e_walkforward.py` 中：

```python
r = tr['gross'].astype(float).dropna().sort_values(ascending=False)  # 按收益降序
losses = (r < 0).astype(int).values  # 在排序后序列上数连续
```

所有负收益被排到末尾，连续长度 = 亏损总笔数（265）。

### 更正结果

| 口径 | 最大连续亏损 |
|---|---:|
| 原报告（收益排序后）| **265 笔（错误）** |
| 按 (交易日, 成交时间, 股票代码) 顺序 | **21 笔** |
| 按交易日聚合 | **4 个连续亏损日** |

逐笔区间：2025-06-27 09:37（300598）→ 2025-07-01 10:32（002015），跨 3 个交易日。

按模型：M1 7 / M2 1 / M3 8 / M4 12 / M5 10。

### 影响

- 尾部依赖结论：不改变
- 「无可靠 Edge」结论：不改变
- **风险描述：显著改变**（21 笔 ≠ 265 笔）

### 证据文件

- `research/phase2e/validation/phase2e_audit_stage6_supplement.py`
- `research/phase2e/backtest/phase6/phase6_supplement_audit.csv`
- `research/phase2e/reports/phase2e_stage6_supplement_audit.md`

**原阶段6 报告文件未被修改，保留原样。**
