# 统一数据仓库（阶段A：只读审计与设计）

状态：**阶段A 完成，等待用户确认后才进入阶段B**
生成：2026-12-11

---

## ⚠️ 最重要：本阶段只读

**未执行任何**：复制 / 移动 / 重命名 / 解压 / 删除 / 覆盖。

所有现有数据保持原位。本目录只含**元数据与设计文档**。

---

## 目录内容

```
data_warehouse/00_metadata/
├── README.md                     # 本文件
├── warehouse_design.md           # 仓库设计
├── query_api_design.md           # 统一查询接口设计
├── migration_plan.md             # 分批迁移计划
├── data_quality_report.md        # 数据质量报告
├── inventory_summary.md          # 盘点摘要
│
├── data_inventory.csv            # 20,418 行完整资产清单
├── data_inventory_raw.csv        # 原始扫描结果
├── data_catalog.csv              # 统一数据目录（含 dataset_id）
├── source_registry.csv           # 11 个数据源登记
├── coverage_calendar.csv         # 2026 年 225 个交易日覆盖矩阵
├── duplicate_records.csv         # 重复数据清单
├── source_conflicts.csv          # 来源冲突清单（当前 0）
├── missing_records.csv           # 缺失清单
├── data_quality_issues.csv       # 8 条质量问题
├── schema_registry/              # 4 个 Schema 文档
│   ├── daily_schema.md
│   ├── minute_schema.md
│   ├── auction_schema.md
│   └── data_status.md
│
├── scan_inventory.py             # 盘点脚本（只读）
└── gen_deliverables.py           # 交付物生成脚本（只读）
```

---

## 快速结论

| 项 | 数字 |
|---|---:|
| 总文件数 | **20,418** |
| 总大小 | **~276 GB** |
| 数据源 | **11 个** |
| 已知质量问题 | **8 条** |
| 已确认等价源 | **1 对**（SRC002 ≡ SRC003）|
| 当前冲突 | **0** |

### 三个最需要注意的问题

1. **成交量单位**：2025=手 / 2026=股，不能凭年份猜
2. **集合竞价**：09:30 分钟量的成交量只是完整竞价的 **75.5%**，必须分开存
3. **复权口径**：zip 内 none/forward/backward 混杂，不能拼接

---

## 使用方式

### 查看某文件属于哪个数据源

```python
import pandas as pd
inv = pd.read_csv('data_warehouse/00_metadata/data_inventory.csv')
inv[inv['file_name'].str.contains('300353')]
```

### 查看数据源登记

```python
pd.read_csv('data_warehouse/00_metadata/source_registry.csv')
```

### 查看某日哪些源有数据

```python
cal = pd.read_csv('data_warehouse/00_metadata/coverage_calendar.csv')
cal[cal['trade_date'] == '20261204']
```

---

## 下一步（需用户确认）

| 阶段 | 内容 | 状态 |
|---|---|---|
| **B** | 空仓库 + Schema + **3 股 × 8 日试点** | ⏳ 待批准 |
| C | 逐批标准化 | ⏸ |
| D | 研究程序接入 | ⏸ |

### 待确认事项（6 项）

1. 是否批准阶段B试点范围（3 股 × 8 日）
2. 磁盘空间是否可提供约 1 TB（用于历史 1min 解压）
3. 日线双源 SRC008/SRC009 以哪个为准
4. 疑似广告目录 7 文件如何处理
5. 是否需要标准化 5/30/60min
6. 研究程序是否允许改为统一接口

---

## 重新生成

```powershell
$py='C:\Users\Phoenix\.dsh\dsh-runtimes\dsh-primary-runtime\dependencies\python\python.exe'
& $py -X utf8 data_warehouse\00_metadata\scan_inventory.py
& $py -X utf8 data_warehouse\00_metadata\gen_deliverables.py
```

两个脚本均为**只读**，不修改任何数据。
