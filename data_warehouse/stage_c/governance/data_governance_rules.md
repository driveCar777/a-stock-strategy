# 数据仓库治理规范（v1.0）

生效：2026-12-11
适用：`E:\A股量化数据仓库` 全部标准化流程

---

## 一、数据保留原则

### 1. 原始数据只读，不做物理删除

| 层 | 权限 |
|---|---|
| `01_原始数据`（269GB zip）| **只读** |
| `01_raw`（阶段B迁移）| **只读** |
| `E:\A股数据`（生产）| **只读，严禁写入** |
| D 盘原件 | **保留，不删除** |

### 2. 重复数据优先保留更好的记录

优先级（从高到低）：
1. 字段更完整
2. 时间精度更高
3. 来源更可靠
4. 质量更好

### 3. 低完整度数据仍需保留

作为交叉验证或备用来源，**不删除**。

### 4. 以下不属于重复数据

| 项 | 说明 |
|---|---|
| **不同复权口径** | none / forward / backward 各自独立 |
| **不同时间粒度** | 日线 / 分钟 / 竞价 各自独立 |
| 不同来源 | 各自保留 |

---

## 二、冲突处理规则

### 5. 同一主键字段冲突不得静默覆盖

### 6. 冲突必须记录

字段：来源、字段名、原始值、候选值、处理结果、时间

### 7. 标准层必须保留追溯信息

必需字段：`source_id`、`source_file`、`trade_date`、`code`

### 8. 去重必须有明确主键

| 数据 | 主键 |
|---|---|
| 日线 | `(code, trade_date)` |
| 分钟 | `(code, trade_date, bar_time)` |
| 竞价（detail/open）| `(code, trade_date)` |
| 竞价（oc，开+收盘）| `(code, trade_date, src_tag)` |
| 盘中快照（长表）| `(code, trade_date, field_name, source_id)` |

**禁止**：仅凭整行内容或股票+日期就直接删除。

### 9. 查询接口可提供优先来源，但不删除其他来源

---

## 三、auction_oc 处理决定

### 底表完整保留

- 文件：`staging/c3_batch3_auction/auction_oc.parquet`
- 主键：**`(code, trade_date, src_tag)`**
- 行数：24（12 open + 12 close）
- **不物理删除任何记录**

### 逻辑视图

| 视图 | 来源过滤 | 行数 |
|---|---|---:|
| `auction_oc_all` | 无过滤（=底表）| 24 |
| `auction_open_view` | `src_tag = 'stk_auction_o'` | 12 |
| `auction_close_view` | `src_tag = 'stk_auction_c'` | 12 |

**验证**：两视图相加 = 底表（12+12=24）✅

---

## 四、标准层 Schema 约定

### 日线

`trade_date, code, name, open, high, low, close, pre_close, volume, amount, adj_factor, adjustment_type, source_id, source_file, data_status, quality_flags`

- 成交量单位：**股**
- 成交额单位：**元**
- `adjustment_type` 必须显式，**不同口径不同表**
- `adj_factor` 单独保留，缺失则 NULL
- 缺失值保持 NULL，**不填 0，不推算**

### 分钟

`trade_date, bar_time, code, open, high, low, close, volume, amount, volume_unit, volume_conversion, adjustment_type, source_id, source_file, data_status, quality_flags`

### 竞价（分源）

- `auction_detail`：`vol, price, amount, pre_close, turnover_rate, volume_ratio, float_share`
- `auction_open`：`open, high, low, close, vol, amount, vwap`
- `auction_oc`：`open, high, low, close, vol, amount, vwap, src_tag`

### 盘中快照（长表）

`trade_date, code, field_name, field_value, source_id, semantic_status, adjustment_type, quality_flags`

- **未确认语义保持 `pending`**
- 每增加时点无需改 Schema

---

## 五、已知口径状态

| 数据 | adjustment_type | 状态 |
|---|---|---|
| BDP_Daily_None | none | ✅ confirmed |
| BDP_Daily_Fwd | forward | ✅ confirmed |
| BDP_Daily_Bwd | backward | ✅ confirmed |
| BDP_1d_price | none（+adj_factor）| ✅ confirmed |
| **BDP_Daily_All** | **unknown** | ⚠️ 强证据倾向 none，待用户确认 |
| **SRC012 / SRC013** | **unknown** | ⚠️ 待确认，**禁止改为 none** |

---

## 六、盘中时点字段语义状态

| 字段 | 状态 |
|---|---|
| `c0935/c0940/c0945/c1030/c1500` | ✅ `confirmed_minute_close` |
| `t0935/t0940/t0945/t1030/t1500` | ✅ `cross_validated_vs_SRC012` |
| `o930` | ✅ `confirmed_0930bar_open_not_dayopen`（**不是 day_open**）|
| 其余 `t*` | ⏳ `pending` |
| `v0945/v1000` | ⏳ `pending` |

---

## 七、执行约束

| 约束 | 要求 |
|---|---|
| 并发 | **单进程、单线程、串行** |
| 解压 | 不全量解压 270GB |
| 读取 | 按日期/股票批次 |
| 写入 | 仅 staging / 标准层 |
| 挂载检查 | E 盘未挂载立即报错，**禁止回退 D 盘** |
| 审计 | 每批完成后独立审计 |
| 扩大范围 | **未经审计批准不得扩大** |
| 生产 | 不修改 `E:\A股数据`、生产13文件、`stock.db` |
| 历史 | 不修改阶段1-6、P0-P3、`future_ledger`、投顾回放 |
