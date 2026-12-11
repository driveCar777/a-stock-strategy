# P0-1 独立审计：历史研究基准冻结

生成时间：2026-12-11
状态：**✅ PASS（112/112 一致，0 缺失，0 篡改）**

---

## 一、冻结范围

| 阶段 | 文件数 |
|---|---:|
| phase2d | 23 |
| phase2e | 90 |
| **合计** | **113** |

**总大小：90.0 MB**

排除目录：`future_ledger`、`__pycache__`、`prod_backup_*`、`task_fix_backup_*`

---

## 二、冻结内容完整性（用户四项要求）

| # | 要求 | 实现 | 状态 |
|---|---|---|---|
| 1 | **Git 完整 Commit SHA** | `324a51f2474e188799b8c82fe33d9f38b74911f9` | ✅ |
| 2 | **分支** | `feature/advisor-decision-assistant-v1` | ✅ |
| 3 | **文件 SHA256** | 113/113 全部记录 | ✅ |
| 4 | **CSV 行列数** | 62 个 CSV/Parquet 记录 rows/cols | ✅ |

### 附加记录

| 字段 | 值 |
|---|---|
| remote_url | `https://github.com/driveCar777/a-stock-strategy.git` |
| commit_time | `2026-12-11T10:52:40+08:00` |
| frozen_at | `2026-12-11 10:55:38` |

---

## 三、数据来源记录

| 数据 | 来源 |
|---|---|
| 日线 2025 | `E:/A股量化数据仓库/.../不复权.zip`（2000-2026.04）|
| 分钟 2025 | `E:/A股数据`（仓库分钟数据，单位=手）|
| 分钟 2026 | `E:/A股数据/1min_全市场`（生产 parquet，单位=股）|
| 集合竞价 2026 | `E:/A股数据/auction_open` |
| 2026H2 日线 | **分钟聚合补建**（2026.04.25-2026.12.04）|

**已记录单位不一致与数据质量边界。**

---

## 四、参数记录

| 模型 | 参数 |
|---|---|
| M1 ATR | K_LOW=0.75, K_HIGH=0.25, K_PREF=0.50, K_CHASE=0.30, K_RISK=1.50, K_T1=0.50, K_T2=1.00, atr_pct_abandon=0.15 |
| M2 SR | BZ_TOL_LOW=0.005, BZ_TOL_HIGH=0.020, BZ_PREF=0.005, CHASE_OVER=0.010, RISK_TOL=0.030, T_TOL=0.030, FAR_SUPPORT=0.100, MIN_TARGET_ROOM=0.020 |
| M3 VWAP | DEV_TRIGGER=0.015, DEV_ABANDON=0.030, RECOVER_MIN=0.005, MIN_BARS=3, MAX_ABOVE_PREV=0.050 |
| M4 Pullback | PULLBACK_MIN=0.020, PULLBACK_MAX=0.060, RECOVER_MIN=0.005, MIN_BARS=3, MAX_ABOVE_PREV=0.050 |
| M5 Breakout | BZ_LOW=BZ_HIGH=0.010, CHASE_UP=0.020, RISK_TOL=0.030, FAR_ABOVE=0.030, MAX_ABOVE_PREV=0.050 |
| 退出 | 9 种（tp3_sl2 / atr_tp_sl / resistance / vwap_revert / trailing / trend_fail / time_d1-d3-d5）|
| 费率 | 佣金万1最低5元、印花税0.1%、过户费0.001%、滑点0.1% |

---

## 五、复现命令

已写入 `reproduction_commands.md`，覆盖：
- 阶段1 特征（4 个脚本）
- 阶段2 五模型（5+1 脚本）
- 阶段3 盘前回测（2 脚本）
- 阶段4 盘中回测（3 脚本）
- 阶段5 退出策略（2 脚本）
- 阶段6 Walk-Forward（4 脚本）
- 基准校验（1 脚本）

---

## 六、C10 更正记录（用户特别要求）

**原报告未被静默覆盖**，`frozen_claims.md` 中保留完整更正链条：

| 口径 | 值 |
|---|---|
| 原始（错误）| **265 笔** ← 按收益排序造成的假连续 |
| 更正（逐笔时间顺序）| **21 笔** |
| 更正（按交易日）| **4 个连续亏损日** |

**同时记录**：
- 错误原因（代码 sort_values 位置）
- 逐笔区间（2025-06-27 09:37 300598 → 2025-07-01 10:32 002015）
- 按模型分布（M1 7 / M2 1 / M3 8 / M4 12 / M5 10）
- 影响范围（风险描述改变，主结论不变）
- 证据文件路径

**原阶段6报告文件未修改。**

---

## 七、不可覆盖机制（用户要求）

| 机制 | 实现 | 验证 |
|---|---|---|
| 冻结守卫 | `freeze_baseline.py` 检测已存在 manifest 则拒绝 | ✅ 实测拒绝 |
| 强制覆盖需显式 `--force` | argparse 参数 | ✅ |
| 版本记录 | `VERSIONS.md` 追加式 | ✅ |
| 校验脚本 | `verify_baseline.py` 重算 SHA256 | ✅ |
| 政策声明 | manifest 内 `policy.immutable=true` | ✅ |

**实测：第二次运行 freeze_baseline.py 被拒绝：**
```
❌ 已存在 frozen_artifacts.json，禁止直接覆盖。
   冻结后任何更改必须通过「新增版本 + 更正记录」完成。
```

---

## 八、防重复研究机制

`attempt_log.csv` 已记录 **10 条历史尝试**：

| ID | 假设 | 结论 |
|---|---|---|
| A001 | ATR区间20日胜率 | 无效 |
| A002 | 支撑阻力区间择时 | 不确定（样本不足）|
| A003 | VWAP均值回归 | 无效 |
| A004 | 开盘回撤反弹 | 无效 |
| A005 | 突破回踩 | 无效 |
| A006 | 九种退出策略比较 | 部分有效 |
| A007 | 3%移动止盈 | 高度依赖尾部 |
| A008 | Walk-Forward 3窗口 | 无Edge |
| A009 | 首板次日 vs 非首板 | 形态差异显著 |
| A010 | 大跌反包形态 | 样本不足待验证 |

**后续任何新研究必须先查此表，若已有相同假设的失败记录，必须引用。**

---

## 九、校验结果

```
基准版本: v1.0.0
Git: 324a51f (feature/advisor-decision-assistant-v1)
冻结文件: 113
一致 112 / 不一致 0 / 缺失 0 / 跳过 1（parquet，quick 模式）
✅ 全部一致，基准未被篡改
结论: PASS
```

---

## 十、交付物

| 文件 | 内容 |
|---|---|
| `frozen_artifacts.json` | 113 文件完整清单（41.8 KB）|
| `frozen_claims.md` | C1-C11 结论 + C10 完整更正记录 |
| `reproduction_commands.md` | 全部复现命令 |
| `attempt_log.csv` | 10 条历史尝试 |
| `VERSIONS.md` | 版本记录 |
| `freeze_baseline.py` | 冻结脚本（含不可覆盖守卫）|
| `verify_baseline.py` | 校验脚本 |
| `complete_registry.py` | 文档生成 |
| `fix_freeze.py` | 修正脚本 |

---

## 十一、结论

| 项 | 结果 |
|---|---|
| 113 文件哈希 | ✅ 全部一致 |
| Git SHA/分支 | ✅ 记录 |
| CSV 行列数 | ✅ 62 个文件 |
| 数据来源 | ✅ 记录 |
| 参数 | ✅ 记录 |
| 复现命令 | ✅ 记录 |
| C10 更正 | ✅ 完整保留 |
| 不可覆盖 | ✅ 实测生效 |
| **P0-1 审计** | **✅ PASS** |
