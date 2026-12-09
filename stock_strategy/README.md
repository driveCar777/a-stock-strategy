# A 股单股策略追踪系统 · 第一阶段：数据底座

本阶段只做**数据采集、标准化、存储、质检**，不包含任何买卖信号或策略逻辑。

---

## 一、已确认可用的数据接口

| 接口 | 能力 | 关键限制 |
|---|---|---|
| `stk_mins` | 历史分钟 K 线 | 2026 年起；单次 8,000 行；支持 `limit`/`offset` 分页；返回**倒序** |
| `rt_k` | 实时日 K 快照 | **仅当日**；不支持任何日期参数；支持逗号批量（≥10 只） |
| `rt_min` | 实时分钟 | 仅交易时段有数据；收盘后返回 50302 |
| `stk_auction` | 集合竞价成交明细 | 单股或按日全市场 |
| `stk_auction_o` | 开盘集合竞价 OHLC | 按日全市场 5,583 只 |
| `stk_auction_c` | 收盘集合竞价 OHLC | 按日全市场 5,583 只 |

**无权限**：`daily`、`adj_factor`、`daily_basic`、`stk_limit`、`moneyflow`、`cyq_chips` 等 196 个。

---

## 二、环境准备

```powershell
$env:TUSHARE_TOKEN = "你的完整Token"
```

永久设置：

```powershell
[Environment]::SetEnvironmentVariable("TUSHARE_TOKEN", "你的完整Token", "User")
```

Token **只从环境变量读取**，不硬编码、不写日志、不入库。

## 三、运行

```powershell
cd D:\DeepseekHarness\股票分析投资\stock_strategy
python scripts/run_ingest.py
```

## 四、项目结构

```
stock_strategy/
├── config/settings.py            配置（Token 只读环境变量、路径、频率、交易时段）
├── database/schema.sql           SQLite 建表语句
├── data/
│   ├── stock.db                  数据库
│   └── raw/                      原始响应留存（不覆盖）
├── src/
│   ├── collectors/
│   │   ├── api_client.py         no-SNI HTTP 客户端、限频、重试、错误分类
│   │   └── minute.py             分页采集（8000 行）、实时、竞价
│   ├── processors/pipeline.py    代码/时间标准化、去重、缺失检测、日线聚合
│   ├── database/dao.py           DAO（建表、写入、查询、日志、问题记录）
│   └── validators/               校验（见 pipeline.check_minute_rows）
├── scripts/run_ingest.py         采集主流程
├── reports/                      报告输出
├── tests/test_foundation.py      自检测试
└── requirements.txt
```

## 五、数据库表

| 表 | 用途 |
|---|---|
| `stock_basic` | 股票基础资料（先手工维护） |
| `minute_bars` | 分钟 K 线，主键 `(ts_code, freq, trade_time)` |
| `daily_bars` | 日线，**由分钟聚合**，带 `source` 与 `adj_type` 标记 |
| `auction_data` | 集合竞价（三种接口分 `auction_type`） |
| `realtime_snapshots` | 实时快照，每次采集**追加**不覆盖 |
| `data_sync_log` | 每次 API 调用的日志 |
| `data_issues` | 数据质量问题（**异常不丢弃，全部记录**） |

索引：`(ts_code, freq, trade_date)`、`(trade_date)`、`(ts_code, snapshot_at)`。

## 六、数据标准化规则

| 项目 | 处理方式 |
|---|---|
| 股票代码 | 统一为 `6位数字.交易所` |
| 时间格式 | 统一 `YYYY-MM-DD HH:MM:SS` |
| 排序 | 全部**升序**入库（API 原始为倒序，已反转） |
| 重复 | 主键去重，`INSERT OR IGNORE`，不覆盖已有数据 |
| 午休 | 交易时段定义为 09:30-11:30 + 13:01-15:00 |
| 日线聚合 | open=首根open，high=max，low=min，close=末根close，vol/amount=求和 |
| 复权 | **不擅自复权**，`adj_type` 固定 `none` |
| 来源标记 | 日线 `source=aggregated_from_1min` |

## 七、质检项目

- 每日 1min 根数是否等于 241
- 上午/下午时段是否缺失
- 是否存在重复时间戳
- OHLC 关系是否合理（low ≤ min(o,c) ≤ max(o,c) ≤ high）
- 价格异常（≤0.01）、成交量异常
- 聚合日线与分钟是否一致

**异常全部写入 `data_issues` 表，不静默丢弃。**

## 八、已知限制

1. **无 `daily` 权限**：日线只能由分钟聚合，5000 只股票全量更新约 40 分钟/天。
2. **`rt_min` 需盘中验证**：收盘后返回 50302。
3. **当日数据有延迟**：收盘后 `stk_mins` 提示"数据正在同步"、竞价文件未生成，需等待数小时。
4. **无复权因子**：日线均为未复权，除权日会有价格跳空。
5. **`rt_k` 无时间戳字段**：无法直接从返回判断数据时点，需靠 `pre_close` 与历史收盘比对验证。
