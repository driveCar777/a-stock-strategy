# 阶段2：五种价格区间模型 —— 计算说明与测试报告

生成时间：2026-12-11
状态：**✅ 测试通过（PASS 62 / FAIL 0）**
模型版本：`phase2e-m1`
说明：**本阶段只验证计算逻辑与输出正确性。未根据历史收益调参，未宣布任何模型优劣。**

---

## 一、模型分类与隔离

| 类别 | 模型 | 预测时间 | 数据截止 |
|---|---|---|---|
| **盘前** | M1 ATR波动区间 | T 日 09:28 | **T-1 收盘** |
| **盘前** | M2 支撑阻力区间 | T 日 09:28 | **T-1 收盘** |
| **盘中** | M3 VWAP均值回归 | 09:35/09:40/09:45/10:00 | **预测时点**（只用已完成K线）|
| **盘中** | M4 开盘回撤反弹 | 同上 | 同上 |
| **盘中** | M5 突破回踩 | 同上 | 同上 |

**两类严格隔离：盘前模型不读取任何 T 日数据；盘中模型不读取未完成K线。**

---

## 二、统一输出字段（21 列）

| # | 字段 | 含义 |
|---|---|---|
| 1 | buy_zone_low | 合理买入区间下限 |
| 2 | buy_zone_high | 合理买入区间上限 |
| 3 | preferred_entry | 优先关注买价 |
| 4 | max_chase_price | 最高可接受追价 |
| 5 | risk_invalid_price | 风险失效参考价 |
| 6 | target_zone_low | 预期止盈区间下限 |
| 7 | target_zone_high | 预期止盈区间上限 |
| 8 | model_state | 模型状态 |
| 9 | predict_time | 预测时间 |
| 10 | data_cutoff_time | 数据截止时间 |
| 11 | params_json | 使用的参数（JSON）|
| 12 | data_quality | 数据质量状态 |
| + | model_name / model_version | 模型标识 |
| + | message_id / stock_code / stock_name / target_trade_date | 关联键 |
| + | state_reason | 状态原因 |
| + | data_cutoff_kind | 截止类型 |
| + | note | 备注 |

---

## 三、五种模型计算说明

### M1：ATR 波动区间（盘前）

**适用条件**：09:28 收到推荐，ATR 可计算

**输入字段**：`prev_close`, `atr14`, `atr14_pct`（均来自 T-1 及以前）

**计算公式**：
```
anchor = prev_close
buy_zone_low   = anchor - 0.75 × ATR14
buy_zone_high  = anchor - 0.25 × ATR14
preferred      = anchor - 0.50 × ATR14
max_chase      = anchor + 0.30 × ATR14
risk_invalid   = anchor - 1.50 × ATR14
target_low     = anchor + 0.50 × ATR14
target_high    = anchor + 1.00 × ATR14
```

**参数**：`K_LOW=0.75, K_HIGH=0.25, K_PREF=0.50, K_CHASE=0.30, K_RISK=1.50, K_T1=0.50, K_T2=1.00, atr_pct_abandon=0.15`

**状态规则**：
- `abandon`：`atr14_pct > 15%`（波动超出可交易范围）
- `insufficient_data`：缺 ATR / prev_close
- `buy_zone`：其余（区间已生成，待盘中验证）

**状态分布**：buy_zone 519 / abandon 1

**⚠️ 说明**：M1 的 `buy_zone` 语义为「**区间已生成**」，不代表价格已在区间内（盘前无法知道开盘价）。

---

### M2：支撑阻力区间（盘前）

**输入字段**：`prev_close`, `low5/10/20`, `high5/10/20`（均来自 T-1 及以前）

**计算公式**：
```
support    = max{ low5, low10, low20 中 < prev_close 的最大者 }，无则 low20
resistance = min{ high5, high10, high20 中 > prev_close 的最小者 }，无则 high20

buy_zone_low   = support × 0.995
buy_zone_high  = min(support × 1.020, prev_close)     ← 不高于昨收
preferred      = clamp(support × 1.005, bz_low, bz_high)
max_chase      = bz_high × 1.010
risk_invalid   = support × 0.970
target_low     = resistance × 0.970
target_high    = resistance
```

**参数**：`BZ_TOL_LOW=0.005, BZ_TOL_HIGH=0.020, BZ_PREF=0.005, CHASE_OVER=0.010, RISK_TOL=0.030, T_TOL=0.030, FAR_SUPPORT=0.100, MIN_TARGET_ROOM=0.020`

**状态规则**：
| 条件 | 状态 | 原因 |
|---|---|---|
| `prev_close < low20` | `abandon` | 跌破20日低点，支撑失效 |
| `prev_close > high20` | `wait` | 突破20日高点，无近端支撑 |
| `prev_close/support - 1 > 10%` | `wait` | **支撑距现价过远，区间不可达** |
| `resistance/prev_close - 1 < 2%` | `wait` | **上方无交易空间** |
| 其余 | `buy_zone` | 支撑附近 |

**状态分布**：buy_zone 132 / wait 388

**说明**：388 条 `wait` 中，绝大多数是「支撑太远」或「上方空间不足」——**没有强行生成区间**。

---

### M3：VWAP 均值回归（盘中）

**输入字段**（只用已完成K线）：
`vwap`, `last_price`, `day_low_so_far`, `day_high_so_far`, `bars_used`, `prev_close`

**计算公式**：
```
vwap    = cum_amount / cum_vol   （cum_vol 已统一为「股」，阶段1已审计）
dev     = last_price / vwap - 1
recover = last_price / day_low_so_far - 1

buy_zone_low   = last_price × 0.995
buy_zone_high  = min(last_price × 1.005, vwap)    ← 不高于VWAP
preferred      = last_price
max_chase      = vwap                              ← 不追到VWAP之上
risk_invalid   = day_low_so_far × 0.980
target_low     = vwap × 0.995
target_high    = vwap × 1.020
```

**参数**：`DEV_TRIGGER=0.015, DEV_ABANDON=0.030, RECOVER_MIN=0.005, MIN_BARS=3, MAX_ABOVE_PREV=0.050, BZ_LOW=BZ_HIGH=0.005, RISK_TOL=0.020, T_TOL=0.005, T_UP=0.020`

**状态规则**：
| 条件 | 状态 |
|---|---|
| `bars_used < 3` 或字段缺失 | `insufficient_data` |
| `dev > 0`（价格高于VWAP）| `wait`（非回归场景）|
| `dev <= -3%` | `abandon`（过弱）|
| `dev > -1.5%`（偏离不足）| `wait` |
| `recover < 0.5%`（贴近日内低点）| `wait`（未确认）|
| `px/prev_close - 1 > 5%` | `wait`（相对昨收仍偏高）|
| 其余 | `buy_zone` |

**状态分布**：buy_zone 138 / wait 1863 / abandon 79

---

### M4：开盘回撤与反弹（盘中）

**输入字段**：`last_price`, `day_high_so_far`, `day_low_so_far`, `bars_used`, `prev_close`

**计算公式**：
```
pullback = 1 - last_price / day_high_so_far
recover  = last_price / day_low_so_far - 1

buy_zone_low   = last_price × 0.995
buy_zone_high  = last_price × 1.005
preferred      = last_price
max_chase      = day_high_so_far × 0.990
risk_invalid   = day_low_so_far × 0.990
target_low     = day_high_so_far × 0.995
target_high    = day_high_so_far × 1.020
```

**参数**：`PULLBACK_MIN=0.020, PULLBACK_MAX=0.060, RECOVER_MIN=0.005, MIN_BARS=3, MAX_ABOVE_PREV=0.050, BZ_LOW=BZ_HIGH=0.005, CHASE_FROM_HIGH=0.010, RISK_TOL=0.010, T_TOL=0.005, T_UP=0.020`

**状态规则**：
| 条件 | 状态 |
|---|---|
| `pullback < 2%` | `wait`（回撤不足）|
| `pullback > 6%` | `abandon`（走坏）|
| `recover < 0.5%` | `wait`（贴近低点未确认）|
| `px/prev_close - 1 > 5%` | `wait`（相对昨收仍偏高）|
| 其余 | `buy_zone` |

**状态分布**：buy_zone 511 / wait 1469 / abandon 100

---

### M5：突破与回踩（盘中）

**输入字段**：`last_price`, `day_high_so_far`, `high20`（T-1 及以前）, `prev_close`

**计算公式**：
```
level = high20（T-1 及以前的20日最高）

buy_zone_low   = level × 0.990
buy_zone_high  = level × 1.010
preferred      = level
max_chase      = level × 1.020
risk_invalid   = level × 0.970
target_low     = day_high_so_far × 0.995
target_high    = day_high_so_far × 1.030
```

**参数**：`BZ_LOW=BZ_HIGH=0.010, CHASE_UP=0.020, RISK_TOL=0.030, FAR_ABOVE=0.030, MAX_ABOVE_PREV=0.050, MIN_BARS=3, T_TOL=0.005, T_UP=0.030`

**状态规则**：
| 条件 | 状态 |
|---|---|
| `day_high <= level` | `wait`（未突破）|
| `px < level×0.97` | `abandon`（假突破）|
| `px > level×1.03` | `wait`（已远离，无回踩）|
| **`px > bz_high`** | **`wait`（价格高于区间，不追）** |
| **`px < bz_low`** | **`wait`（低于区间，等确认）** |
| `px/prev_close - 1 > 5%` | `wait`（相对昨收仍偏高）|
| 其余 | `buy_zone`（价格确实在区间内）|

**状态分布**：buy_zone 182 / wait 1856 / abandon 42

---

## 四、输出样例

### M1 ATR（buy_zone）
```
300071 20250214 区间[7.37, 7.71] 优先7.54 追价8.08 失效6.86 目标[8.22, 8.56]
601789 20250214 区间[5.31, 5.42] 优先5.36 追价5.54 失效5.14 目标[5.58, 5.69]
```

### M2 支撑阻力（buy_zone）
```
002725 区间[12.00, 12.30] 优先12.12 追价12.42 失效11.70 目标[13.04, 13.44]
       support=12.06 resistance=13.44 dist=4.8% up=6.3%
605289 区间[25.05, 25.68] 优先25.31 追价25.94 失效24.43 目标[27.34, 28.18]
       support=25.18 resistance=28.18 dist=3.7% up=7.9%
```

### M3 VWAP（buy_zone）
```
601789 20250214@09:35 区间[5.55, 5.61] 追价5.74 失效5.40 目标[5.71, 5.86]
       dev=-0.028 recover=0.0127 vwap=5.743
601789 20250214@10:00 区间[5.38, 5.44] 追价5.57 失效5.14 目标[5.54, 5.68]
       dev=-0.029 recover=0.0305 vwap=5.572
```

### M4 开盘回撤（buy_zone）
```
300071 20250214@09:40 区间[8.33, 8.41] 追价8.54 失效8.04 目标[8.59, 8.80]
       pb=0.0301 rec=0.0308 hi=8.630 lo=8.120
```

### M5 突破回踩（buy_zone）
```
000811 20250214@09:35 区间[13.54, 13.82] 追价13.95 失效13.27 目标[13.63,14.11]
       level=13.680 px=13.640 hi=13.700 gap=-0.0029
002436 20250214@09:40 区间[13.55, 13.83] 追价13.96 失效13.28 目标[13.94,14.43]
       level=13.690 px=13.610 hi=14.010 gap=-0.0058
```

---

## 五、状态分布汇总

| 模型 | 总行 | buy_zone | wait | abandon | 不足 | 覆盖率 |
|---|---:|---:|---:|---:|---:|---:|
| M1_atr | 520 | 519 | 0 | 1 | 0 | 99.8% |
| M2_sr | 520 | 132 | 388 | 0 | 0 | 25.4% |
| M3_vwap | 2080 | 138 | 1863 | 79 | 0 | 6.6% |
| M4_pullback | 2080 | 511 | 1469 | 100 | 0 | 24.6% |
| M5_breakout | 2080 | 182 | 1856 | 42 | 0 | 8.8% |

**说明**：
- M1 的 99.8% 是因为 ATR 区间总能数学计算出来（语义为「区间已生成」）
- 盘中模型 buy_zone 率 6.6%~24.6%，**没有强行给每条样本区间**
- M2 的 388 条 wait 主要是「支撑太远」或「上方空间不足」

---

## 六、测试结果（PASS 62 / FAIL 0）

| 编号 | 检查项 | 结果 |
|---|---|---|
| T1 | 5 个模型均含全部 21 个统一字段 | ✅ 5/5 |
| T2 | 区间内部一致性（bz_low≤bz_high、risk<bz_low、chase≥bz_high、tz_low≤tz_high、preferred在区间内）| ✅ 25/25 |
| T3 | 盘前模型 predict_time=09:28、cutoff<T、cutoff=T-1 | ✅ 6/6 |
| T4 | 盘中模型 cutoff=predict_time、行数=特征表 | ✅ 6/6 |
| T5 | ATR14 独立重算一致 | ✅ 30/30 |
| T6 | VWAP 落在日内高低区间、量级正确、vol_unit 存在 | ✅ 3/3 |
| T7 | high20 只用 T-1 及以前 | ✅ 30/30 |
| T8 | buy_zone 行区间字段无空值；非 buy_zone 行不给区间 | ✅ 10/10 |
| T9 | 模型代码零引用 is_st/industry/float_mv | ✅ |
| T10 | vol_ratio 缺失保持 NaN（空 73 / 零 0）| ✅ |
| T11 | last_bar 严格早于 predict_time | ✅ 3/3 |

### 关键验证

**T9**：`is_st` / `industry` / `float_mv` 在五个模型代码中**零引用**——2026H2 的静态代理字段未作为硬性过滤条件（符合你的要求）。

**T10**：`vol_ratio` 缺失 73 条**保持 NaN**，零值 0 条——未擅自填充。

**T11**：盘中模型所有 `last_bar` 严格早于 `predict_time`——不存在用未完成K线。

---

## 七、开发过程中发现并修正的 3 个逻辑问题

| # | 问题 | 修正 |
|---|---|---|
| 1 | **M2 支撑距现价 19-37%，区间不可达却仍判 buy_zone** | 新增 `FAR_SUPPORT=10%` 和 `MIN_TARGET_ROOM=2%` 守卫 → 388 条改判 wait |
| 2 | **M5 state=buy_zone 时价格高于区间上沿**（如 5.58 > 5.52）| 严格判断 `bz_low <= px <= bz_high` |
| 3 | **M3/M4 缺少「相对昨收仍偏高」保护**，可能给出追高区间 | 新增 `MAX_ABOVE_PREV=5%` 先验风险保护 |
| 4 | **M2 的 max_chase 可能低于 bz_high**（当昨收接近支撑）| 改为 `bz_high × 1.01`，并 clamp preferred 到区间内 |

---

## 八、本阶段明确未做

| 项 | 说明 |
|---|---|
| ❌ 参数优化 | 全部参数为先验默认值，冻结 |
| ❌ 模型融合 | 五种独立输出，未加权 |
| ❌ 收益回测 | 留到阶段3+ |
| ❌ 优劣判定 | **未宣布哪种模型更好** |
| ❌ 使用 2026H2 静态代理做过滤 | 零引用 |
| ❌ 填充 vol_ratio | 保持 NaN |

---

## 九、已知限制

| # | 限制 |
|---|---|
| 1 | 参数为先验设定，未经验证最优 |
| 2 | 盘前模型的 `buy_zone` 只表示「区间已生成」，不代表价格会进入 |
| 3 | 盘中模型依赖分钟K线，无法识别 K 线内价格顺序 |
| 4 | 涨停/跌停能否成交不可验证（无盘口数据）|
| 5 | 520 样本非独立（98 天）|

---

## 十、交付物

| 文件 | 内容 |
|---|---|
| `outputs/phase2e_zone_M1_atr.csv` | 520 行 |
| `outputs/phase2e_zone_M2_sr.csv` | 520 行 |
| `outputs/phase2e_zone_M3_vwap.csv` | 2,080 行 |
| `outputs/phase2e_zone_M4_pullback.csv` | 2,080 行 |
| `outputs/phase2e_zone_M5_breakout.csv` | 2,080 行 |
| `models/phase2e_models_common.py` | 统一字段与工具 |
| `models/phase2e_model_*.py` | 5 个模型实现 |
| `tests/test_phase2e_models.py` | 测试套件 |
| `reports/phase2e_models_report.md` | 本文件 |

---

## 十一、下一阶段准入条件

| 条件 | 状态 |
|---|---|
| 五种模型独立实现 | ✅ |
| 统一输出字段 | ✅ |
| 时间边界验证 | ✅ |
| 状态纪律（不强行给区间）| ✅ |
| 测试全部通过 | ✅ 62/62 |
| **用户确认** | ⏳ 待确认 |

**确认后进入阶段3：盘前模型回测（ATR / 支撑阻力）。**
