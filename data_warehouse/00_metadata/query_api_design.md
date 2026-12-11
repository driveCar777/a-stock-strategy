# 统一查询接口设计（阶段A 草案）

版本：`query-api-v0.1-draft`
状态：**设计，未实现**
生成：2026-12-11

---

## 一、设计目标

让后续所有研究、回测、投顾跟踪与 GUI **不再直接到处读文件**，而是通过统一接口取数。

**核心要求**：
1. 自动检查数据是否存在
2. 返回数据来源
3. 返回覆盖情况
4. 发现重复
5. 区分缺失与停牌
6. 记录调用日志
7. 明确返回口径
8. **不静默返回不完整数据**
9. 关键字段缺失时明确报错或返回状态

---

## 二、模块规划

```
data_warehouse/06_query/
├── data_reader.py        # 底层读取 + 缓存
├── market_data.py        # get_daily / get_minute / get_auction
├── advisor_data.py       # get_advisor_recommendations
├── coverage_checker.py   # check_coverage
└── exceptions.py         # 统一异常
```

---

## 三、接口定义

### 3.1 `get_daily`

```python
get_daily(
    symbol: str,             # "300353.SZ"
    start: str,              # "2026-12-01"
    end: str,                # "2026-12-10"
    adjustment: str = "none",   # none / forward / backward
    source: str | None = None,  # 指定来源；None=自动
    strict: bool = True,        # True=覆盖不全则抛错
) -> pd.DataFrame
```

**返回**：标准日线 DataFrame + `.attrs` 元数据

```python
df.attrs = {
    "source": "SRC002",
    "adjustment": "none",
    "volume_unit": "shares",
    "coverage": {"requested": 8, "found": 8, "complete": True},
    "data_status_summary": {"normal": 8},
    "warnings": [],
}
```

**strict=True 时**：若缺日期 → 抛 `CoverageError`，附缺失清单。
**strict=False 时**：返回已有数据，`attrs["coverage"]["complete"]=False`，并在 `warnings` 说明。

### 3.2 `get_minute`

```python
get_minute(
    symbol: str,
    start: str,
    end: str,
    frequency: str = "1min",   # 1min / 5min / 30min / 60min
    adjustment: str = "none",
    include_auction: bool = False,  # 是否包含 09:30 根
    strict: bool = True,
) -> pd.DataFrame
```

**关键约束**：
- `include_auction=False` 时**剔除 09:30 根**（因为它含竞价，口径不同）
- 返回 `bar_time` 为**K线结束标签**
- `attrs["auction_included"]` 明确标记

### 3.3 `get_auction`

```python
get_auction(
    symbol: str,
    trade_date: str,
    source: str | None = None,
) -> dict
```

**返回**（独立结构，不并入分钟）：

```python
{
    "symbol": "300353.SZ",
    "trade_date": "2026-12-01",
    "auction_time": "09:25",
    "auction_open": 15.56,
    "auction_volume": 1234500,   # 完整竞价量（股）
    "auction_amount": 19234567.0,
    "source": "SRC004",
    "data_status": "normal",
    "note": "完整竞价量；与09:30分钟K线成交量不同（后者仅75.5%）",
}
```

### 3.4 `get_bars_after`

```python
get_bars_after(
    symbol: str,
    at_time: str,           # 消息送达时间 "2026-12-01 12:00:00"
    frequency: str = "1min",
    forward_days: int = 5,
) -> pd.DataFrame
```

**用途**：投顾推荐回放——只返回**消息送达之后**的可用K线。

**硬规则**：
- 严格 `bar_end_time > at_time`
- 若 `at_time` 在当前K线内部（如 12:00 在午休），返回**下一根**已完成的K线
- `attrs["at_time"]`、`attrs["first_bar"]` 明确记录

### 3.5 `check_coverage`

```python
check_coverage(
    symbol: str,
    start: str,
    end: str,
    frequency: str = "1min",
) -> dict
```

**返回**：

```python
{
    "symbol": "300353.SZ",
    "requested_days": 8,
    "found_days": 8,
    "missing_days": [],
    "suspended_days": [],
    "out_of_coverage_days": [],
    "sources_used": ["SRC002", "SRC007"],
    "conflicts": [],
    "complete": True,
}
```

**必须区分**：`missing` / `suspended` / `out_of_coverage` / `pending`

### 3.6 `get_advisor_recommendations`

```python
get_advisor_recommendations(
    advisor: str = "陈畅经理",
    start: str = "2026-12-01",
    end: str = "2026-12-31",
    include_posters: bool = False,   # 是否含宣传涨幅
) -> pd.DataFrame
```

**返回字段**：推荐实例 ID / 股票 / 日期 / 送达时间 / 买入区间 / 止盈 / 止损 / 仓位 / 解析状态

**硬规则**：
- `poster_displayed_gain` **默认不返回**（宣传数据，不可用于收益）
- 隐私字段（原文）需要显式参数才返回

---

## 四、异常体系

```python
class WarehouseError(Exception): ...
class CoverageError(WarehouseError):     # 覆盖不足
class ConflictError(WarehouseError):     # 多源冲突
class SchemaError(WarehouseError):       # 字段缺失/类型错误
class UnverifiedError(WarehouseError):   # 数据无法验证
```

**原则**：宁可报错，不静默返回半截数据。

---

## 五、调用日志

每次调用记录：

| 字段 | 说明 |
|---|---|
| ts | 调用时间 |
| api | 接口名 |
| args | 参数 JSON |
| source | 实际使用来源 |
| rows | 返回行数 |
| coverage_ok | 覆盖是否完整 |
| warnings | 警告数 |
| elapsed_ms | 耗时 |

写入 `07_logs/query/YYYYMMDD.jsonl`。

**用途**：追溯"某个脚本读了什么数据"，解决"脚本读了旧数据"问题。

---

## 六、缓存策略

| 层 | 策略 |
|---|---|
| 文件读取 | LRU 内存缓存（按文件+列子集）|
| 标准层 parquet | DuckDB 直接查询，不整表加载 |
| 元数据 | 启动时加载 SQLite |

**禁止**：缓存跨越不同 `source` 参数混用。

---

## 七、与现有脚本的兼容

阶段D 接入时提供**适配层**：

```python
# 旧代码
df = pd.read_parquet(r'E:\A股数据\1min_全市场\300353.SZ.parquet')

# 新代码
from data_warehouse.query.market_data import get_minute
df = get_minute('300353.SZ', '2026-12-01', '2026-12-10')
```

**迁移原则**：
- 先并行跑（新旧对比）
- 数值必须完全一致
- 不一致先查原因，**不得直接替换**

---

## 八、阶段B试点验收标准

| # | 验收项 |
|---|---|
| 1 | 3 只股票 × 20 交易日转换后数值与原始完全一致 |
| 2 | 成交量单位转换有完整记录 |
| 3 | 竞价与分钟分开保存 |
| 4 | 覆盖检查能区分 missing/suspended/out_of_coverage |
| 5 | 调用日志可追溯 |
| 6 | 投顾回放结果与阶段A前一致 |

---

## 九、明确不做（本阶段）

| 项 | 状态 |
|---|---|
| 实现查询接口代码 | ❌ 仅设计 |
| 标准化任何数据 | ❌ 仅设计 |
| 修改现有脚本 | ❌ |
| 接入生产 | ❌ |
