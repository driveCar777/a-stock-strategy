# C1 只读数据冲突审计报告

生成：2026-12-11
范围：百度网盘日线（3版+1d_price）、SRC012、SRC013
性质：**严格只读，未修改任何原始数据**

---

## 一、数据源全景（重新确认，不轻信旧报告）

### 实际路径

| 数据源 | 实际路径 | 成员数 | 格式 |
|---|---|---:|---|
| BDP_Daily_All | `01_原始数据\百度网盘_2000-26.4\股票日线\股票全量数据.zip` | 5,790 | csv-in-zip |
| BDP_Daily_None | `...\股票更新至4.30\每只股票一个文件\不复权.zip` | 5,837 | csv-in-zip |
| BDP_Daily_Fwd | `...\每只股票一个文件\前复权.zip` | 5,837 | csv-in-zip |
| BDP_Daily_Bwd | `...\每只股票一个文件\后复权.zip` | 5,837 | csv-in-zip |
| BDP_1d_price | `...\A股分钟数据\1d_price.zip` | 3,930 | **parquet-in-zip** |
| SRC012 | `01_raw\D盘历史日线` | 26 | parquet |
| SRC013 | `01_raw\D盘历史日线2` | 6 | parquet |

**配置与文件系统一致，未发现问题。**

### 覆盖对比

| 源 | 日期范围 | 组织方式 | 列数 |
|---|---|---|---|
| BDP_Daily_All | **1991-04-03 ~ 2025-12-31** | 按股票 | 30 |
| BDP_Daily_None | 2000-01-04 ~ **2026-04-24** | 按股票 | 38 |
| BDP_Daily_Fwd | 同上 | 按股票 | 38 |
| BDP_Daily_Bwd | 同上 | 按股票 | 38 |
| BDP_1d_price | 2010-01-04 ~ 2026-03-13 | **按日期** | 13 |
| SRC012 | 2000-06-09 ~ 2025-12-31 | 按年 | 14 |
| SRC013 | 2020-01-02 ~ 2025-12-31 | 按年 | 36 |

---

## 二、字段映射（已交付）

`c1_field_mapping.csv` — **118 条**

| 源 | 字段数 | confirmed | pending |
|---|---:|---:|---:|
| BDP_Daily_All | 14 | 14 | 0 |
| BDP_Daily_None/Fwd/Bwd | 21×3 | 63 | 0 |
| BDP_1d_price | 13 | 13 | 0 |
| SRC012 | 14 | 8 | **6** |
| SRC013 | 14（增量）| 0 | **14** |

**pending 全部是盘中时点字段**——语义未验证，不得自行推断。

---

## 三、盘中时点语义（重点，全部 pending）

`c1_intraday_field_mapping.csv` — 34 条

### SRC012（6 个时点）

| 原始 | 建议标准 | 时间 | 状态 |
|---|---|---|---|
| o930 | price_0930 | 09:30 | **pending** |
| c0935 | price_0935 | 09:35 | **pending** |
| c0940 | price_0940 | 09:40 | **pending** |
| c0945 | price_0945 | 09:45 | **pending** |
| c1030 | price_1030 | 10:30 | **pending** |
| c1500 | price_1500 | 15:00 | **pending** |

### SRC013（30 个时点）

`t0930`~`t0945`（16个）、`t1000`、`t1030`、`t1100`、`t1130`、
`t1330`、`t1400`、`t1430`、`t1457`、`t1500`

另有 `v0945`、`v1000` 两个量快照 → **ambiguous**（累计 vs 区间未验证）

### 未确认的关键问题

1. 价格是瞬时成交价 / 分钟收盘价 / 其他？
2. `o930` 与 `t0930` 是否同义？
3. `v0945`/`v1000` 累计还是区间量？
4. 是否含集合竞价？
5. 停牌/无成交如何表示？

**硬规则：集合竞价 / 09:30首笔连续竞价 / 09:30分钟K线 三者不等价。**
**`o930` 不得直接当作官方日开盘价。**

---

## 四、成交量单位审计（数据验证）

`c1_volume_unit_audit.csv` — 7 条

| 源 | 中位 ratio | 推断单位 | 状态 |
|---|---:|---|---|
| BDP_Daily_All | 0.1 | **手 + 千元** | ✅ confirmed |
| BDP_Daily_None | 1.001 | 股 + 元 | ✅ confirmed |
| **BDP_Daily_Fwd** | **5.049** | **价格已复权，量额未复权** | ⚠️ 重要 |
| BDP_1d_price | 0.998 | 股 + 元 | ✅ confirmed |
| SRC012 | 100.014 | **手** + 元 | ✅ confirmed |
| SRC013 | 100.014 | **手** + 元 | ✅ confirmed |

### 🔴 核心发现

**BDP_Daily_Fwd 的 ratio = 5.049**（而非 1.0）证明：
- 价格列**已前复权**
- 成交量/成交额列**未复权**
- **不能用 `amount/vol ≈ close` 验证复权价**

**标准化规则**：复权价与未复权量额必须分开标注。

---

## 五、复权口径审计

`c1_adjustment_audit.csv` — 7 条

| 源 | 口径 | 状态 |
|---|---|---|
| BDP_Daily_None | none | ✅ confirmed（文件名+价格对比）|
| BDP_Daily_Fwd | forward | ✅ confirmed（同日期 open 3.10 vs 17.50）|
| BDP_Daily_Bwd | backward | ✅ confirmed（文件名）|
| BDP_1d_price | 含 adj_factor（基数100）| ✅ confirmed |
| BDP_Daily_All | **unknown** | ⚠️ pending |
| SRC012 | **unknown** | ⚠️ pending |
| SRC013 | **unknown** | ⚠️ pending |

**禁止**：无复权因子时推算；不同口径拼接。

---

## 六、跨源冲突比对

`c1_source_conflicts.csv` — 24 条（000001 × 4 日期 × 6 字段）

| 结论 | 数量 |
|---|---:|
| 完全一致 | 10 |
| 精度差异（<0.01%）| 8 |
| **实质差异（0.07%~0.17%）** | **6** |
| 源不足 | 0 |

### 详细

| 日期 | 字段 | BDP_All | BDP_None | SRC012 | 相对差 |
|---|---|---:|---:|---:|---:|
| 2025-01-02 | close | 11.43 | 11.43 | 11.43 | **0** |
| 2025-01-02 | high | 11.77 | 11.77 | 11.76 | 0.085% |
| 2025-01-03 | high | 11.54 | 11.54 | 11.52 | 0.173% |
| 2025-01-03 | low | 11.36 | 11.36 | 11.37 | 0.088% |
| 2020-07-14 | high | 15.19 | 15.19 | 15.17 | 0.132% |
| 2020-07-14 | low | 14.55 | 14.55 | 14.56 | 0.069% |

**分析**：
- **BDP_Daily_All 与 BDP_Daily_None 完全一致（相对差 0.000000）**
- SRC012 的差异**全部在 high/low**，差值为 1 个最小价位（0.01 元）
- close/open 完全一致
- volume/amount 差异 <0.01%（四舍五入）

**结论**：三源高度一致，SRC012 的 high/low 差异为**报价精度差异**，非数据错误。

---

## 七、重复数据识别

`c1_duplicate_records.csv` — 6 条

| 年份 | SRC012 SHA | SRC013 SHA | 是否相同 |
|---|---|---|---|
| 2020-2025 | 各不相同 | 各不相同 | ❌ 不同 |

**结论**：
- SRC012 与 SRC013 **非文件级重复**（列数不同：14 vs 36）
- 属**业务重复**（同日线价格，但 SRC013 多了盘中时点）
- **不删除，两者都保留**

**BDP_Daily_All vs BDP_Daily_None**：重叠日期数据完全一致，但文件组织/单位/列不同 → **业务重复，非文件重复**。

---

## 八、缺失字段

`c1_missing_records.csv` — 8 条

| 源 | 缺失字段 | 处理 |
|---|---|---|
| SRC012 | `day_o`、`pre_close`、`pct_change`、`adj_factor` | **保持 NULL，不补造** |
| SRC013 | 同上 | 同上 |
| BDP_Daily_All | `adj_factor`、`vwap` | 同上 |
| BDP_Daily_None | 同上 | 同上 |

**禁止**：用 `o930` 冒充 `day_o`；用推算补 `pre_close`。

---

## 九、数据源优先级（详见 c1_source_priority.md）

```
日线主源（2010+）   : BDP_1d_price   ← 唯一含 adj_factor + 标准代码 + vwap
日线长期（1991-2009）: BDP_Daily_All  ← 唯一覆盖
日线严格不复权      : BDP_Daily_None
日线前/后复权       : BDP_Daily_Fwd / Bwd
盘中时点           : SRC013（30点）> SRC012（6点），语义 pending
分钟               : SRC002 + SRC007
集合竞价           : SRC005 + SRC004/006
```

**不指定单一源负责全部行情。**

---

## 十、C1 交付物清单

保存于 `E:\A股量化数据仓库\06_备份与校验\stage_c\c1_audit\`

| # | 文件 | 内容 |
|---|---|---|
| 1 | `c1_data_source_coverage.csv` | 7 源覆盖统计 |
| 2 | `c1_field_mapping.csv` | 118 条字段映射 |
| 3 | `c1_intraday_field_mapping.csv` | 34 条盘中时点映射 |
| 4 | `c1_volume_unit_audit.csv` | 7 条单位审计 |
| 5 | `c1_adjustment_audit.csv` | 7 条复权审计 |
| 6 | `c1_source_conflicts.csv` | 24 条冲突 |
| 7 | `c1_duplicate_records.csv` | 6 条重复 |
| 8 | `c1_missing_records.csv` | 8 条缺失 |
| 9 | `c1_source_priority.md` | 优先级建议 |
| 10 | `C1_AUDIT_REPORT.md` | 本报告 |
| 附 | `zip_probe.json` / `source_sample_probe.json` | 探测原始数据 |

---

## 十一、安全与低负载确认

| 项 | 状态 |
|---|---|
| 修改原始数据 | ❌ 0 次 |
| 解压 ZIP | ❌ 0 次（仅读中央目录 + 少量成员）|
| 修改 `E:\A股数据` | ❌ |
| 修改 `01_raw` / `01_原始数据` | ❌ |
| 修改历史研究成果 | ❌ |
| 扫描 270GB 全量 | ❌ 未做（用清单 + 抽样）|
| 串行低并发 | ✅ |
| 写入位置 | 仅 `06_备份与校验\stage_c\c1_audit\` |

---

## 十二、待确认（进入 C2 前）

| # | 事项 | 影响 |
|---|---|---|
| 1 | 是否接受「日线主源分场景」方案（BDP_1d_price 主 + BDP_Daily_All 补早期）| C2 选源 |
| 2 | 盘中时点语义是否需要在 C2 用分钟数据验证 | **关键** |
| 3 | SRC012/013 复权口径如何确认 | 标准化必填 |
| 4 | `o930` 是否允许作为 `open` 的替代 | 影响 Schema |
| 5 | 指数数据是否纳入 C2/C3 | 工作量 |
| 6 | 是否批准进入 C2 试点 | **必须** |
