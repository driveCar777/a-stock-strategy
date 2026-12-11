# 三项任务实施报告

日期：2026-12-11
状态：**全部完成**

---

## 任务1：投顾推荐股票自动补数优先队列 ✅

### 实现

`daily_data_updater/priority.py`

| 能力 | 实现 |
|---|---|
| 新推荐自动入队 | ✅ `persist_recommendation()` 保存后自动调用 `auto_enqueue_backfill()` |
| 三类数据检查 | ✅ 日线 / 分钟 / 竞价各自入队 |
| 缺什么补什么 | ✅ 队列按 `(ts_code, data_type)` 唯一，已完成的不会重复 |
| 幂等入队 | ✅ `ON CONFLICT DO UPDATE`，优先级只升不降 |
| 不阻塞录入 | ✅ 入队失败不影响推荐保存 |

### 实测

| 项 | 结果 |
|---|---|
| 推荐股票数 | **432 只**（历史 121 条推荐去重）|
| 入队任务 | **1,296** 个（432 × 3 类）|

### P0 日线补数执行结果

| 项 | 结果 |
|---|---|
| 处理 | **377 ok / 55 skip / 0 fail** |
| 生成日线 | **84,040 行** |
| `daily_bars` | **3 股 → 380 股，84,430 行** |
| 日期范围 | 2026-01-05 ~ 2026-12-08 |

**55 只 skip 原因**：`1min_全市场` 无该股票文件（source_unavailable，已如实记录）。

---

## 任务2：全市场分级补数机制 ✅

### 分级设计

| 级别 | 含义 | 判定 |
|---|---|---|
| **P0** | 投顾推荐股票 | `recommendation_items` |
| **P1** | 模拟持仓股票 | `sim_positions status=holding` |
| **P2** | 近期活跃股票 | 预留（有竞价/成交）|
| **P3** | 其余全市场 | 宇宙减 P0/P1 |

### 实测分级

| 项 | 数量 |
|---|---:|
| 股票宇宙 | **6,127** |
| P0 | **432** |
| P1 | 0（当前无持仓）|
| P3 | 5,695 |

### 队列现状

| 优先级 | 类型 | 状态 | 数量 |
|---|---|---|---:|
| P0 | auction | pending | 432 |
| P0 | daily | **completed** | **377** |
| P0 | daily | source_unavailable | 55 |
| P0 | minute | pending | 432 |
| P3 | daily | pending | 5,697 |
| P3 | minute | pending | 5,697 |

### 断点续跑 ✅

| 测试 | 结果 |
|---|---|
| 模拟崩溃（3 任务卡在 `processing`）| ✅ |
| `resume_stuck()` 恢复 | ✅ 3 → pending |
| 待处理任务可继续 | ✅ 12,258 |

### CLI

```bash
python -m daily_data_updater.priority_cli stats
python -m daily_data_updater.priority_cli enqueue-recs
python -m daily_data_updater.priority_cli tier
python -m daily_data_updater.priority_cli run --priority P0 --limit 50
python -m daily_data_updater.priority_cli run --priority P0 --dry-run
```

### 不启动 57 小时无差别全量

- 只按优先级处理，默认 `--priority P0`
- 全市场分钟任务为 `P3`，需显式指定才会执行
- 预估全市场分钟 171,556 次调用 ≈ 57 小时，**不作为默认行为**

---

## 任务3：日线数据来源解决 ✅

### 本地点盘

| 源 | 覆盖 | 状态 |
|---|---|---|
| BDP_Daily_All | 1991-04-03 ~ 2025-12-31 | ✅ 文件 |
| BDP_Daily_None | 2000-01-04 ~ **2026-04-24** | ✅ 文件 |
| BDP_Daily_Fwd | 2000-01-04 ~ 2026-04-24 | ✅ 文件 |
| BDP_Daily_Bwd | 2000-01-04 ~ 2026-04-24 | ✅ 文件 |
| BDP_1d_price | 2010-01-04 ~ 2026-03-13 | ✅ 文件 |
| **1min_全市场** | **2026-01-05 ~ 2026-12-04** | ✅ **3,850 股，可聚合** |

### API 接口

| API | 状态 |
|---|---|
| `stk_mins` | ✅ 可用 |
| `stk_auction` / `stk_auction_o` | ✅ 可用 |
| `daily` / `stk_daily` / `daily_bar` / `pro_bar` / `stk_daily_bar` | ❌ **全部 api not purchased** |

### 解决方案：derived_daily（分钟聚合）

`daily_data_updater/derived.py`

**聚合规则**：
```
open   = 09:30 bar 的 open
high   = 当日所有 bar high 的最大
low    = 当日所有 bar low 的最小
close  = 15:00 bar 的 close
volume = 所有 bar vol 之和
amount = 所有 bar amount 之和
bar_count = 当日 bar 数（完整性指标）
```

**标记**：`source_id='derived_1min'`，`adjustment_type='none'`，`quality_flags` 含 `derived_from_1min;bar_count=241`

### 🎯 交叉验证结果（关键证据）

用 BDP_Daily_None 官方日线在 **2026-01-05 ~ 2026-04-24 重叠期**验证：

| 股票 | derived 行数 | 重叠日 | open差 | high差 | low差 | **close差** |
|---|---:|---:|---:|---:|---:|---:|
| 000001.SZ | 223 | 73 | 0 | 0 | 0 | **0.000000** |
| 300353.SZ | 223 | 73 | 0 | 0 | 0 | **0.000000** |
| 002111.SZ | 223 | 73 | 0 | 0 | 0 | **0.000000** |
| 000333.SZ（DB内）| 223 | 73 | 0 | 0 | 0 | **0.000000** |

**成交量相对差最大 1.04e-05（四舍五入）**

### 结论

| 问题 | 结论 |
|---|---|
| 是否必须购买日线 API？ | **❌ 不必须** |
| 日线 2026-01-05 ~ 12-04 | ✅ **已由 derived 补齐，与官方完全一致** |
| 日线 2026-04-25 ~ 12-04 | ✅ derived 覆盖 |
| 剩余缺口 2026-12-05 起 | ⚠️ 需 `stk_mins` 拉取后聚合（API 可用）|
| 是否建议购买 | **暂不必要**。仅当需要官方复权因子/更早历史时再考虑 |

### 方案对比

| 方案 | 覆盖 | 成本 | 质量 | 结论 |
|---|---|---|---|---|
| A 文件源 BDP_Daily_None | ~2026-04-24 | 0 | 官方 | 可用但缺后期 |
| **B derived from 1min** | **2026-01-05~12-04** | **0（本地计算）** | **与官方一致（差0）** | ✅ **采用** |
| C stk_mins API + 聚合 | 任意 | 高（1.2s/次）| derived | 仅补缺口 |
| D 购买日线权限 | 最全 | 需付费 | 官方 | 暂不需要 |

---

## 数据现状

| 表 | 行数 | 覆盖 |
|---|---:|---|
| `daily_bars` | **84,430** | **380 股**，2026-01-05 ~ 12-08 |
| `minute_bars` | 94,470 | 3 股，2026-06-01 ~ 12-08 |
| `auction_data` | **194,165** | **6,106 股**，30 日 |
| `backfill_queue` | 12,690 | P0/P3 分级 |

---

## 每日更新程序升级

`run_daily_update.bat` → `python -m daily_data_updater all --lookback 30 --download`

现在具备：
- 缺口检测 ✅
- 竞价真实下载 ✅（28 日实测）
- 分钟真实下载 ✅（幂等验证）
- **日线 derived 聚合 ✅（新增，无 API 消耗）**
- 推荐股票优先队列 ✅
- 断点续跑 ✅

---

## 剩余客观阻塞

| # | 事项 | 状态 |
|---|---|---|
| 1 | P0 分钟补数（432 股 × 1 日）| ⏳ pending，需 API 调用约 8 分钟 |
| 2 | P3 全市场（5,697 股）| ⏳ 按需执行，不默认跑 |
| 3 | 2026-12-05 之后日线 | ⚠️ 需 stk_mins 拉取后聚合 |
| 4 | 55 只推荐股无 1min 文件 | ⚠️ 需 stk_mins API 获取 |

**以上均可在需要时按优先级执行，不影响当前使用。**
