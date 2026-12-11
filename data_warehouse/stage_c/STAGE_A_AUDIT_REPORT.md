# 阶段A：现有系统审计报告

生成：2026-12-11
性质：**只读审计，未修改任何代码或数据**
结论：**现有系统可增量扩展，不建议重写**

---

## 一、真实运行入口（已核实）

### 桌面快捷方式 → 实际生产入口（均为**根目录**版本）

| 快捷方式 | 实际脚本 | 行数 | 用途 |
|---|---|---:|---|
| **A股数据与选股助手** | `stock_app.py` | 603 | 主 GUI（数据/选股）|
| **微信跟单助手** | `wechat_gui.py` | 181 | 投顾推荐 GUI |
| **盯盘助手** | `clipboard_watch.py` | 144 | 剪贴板盯盘 |

**启动器**：`pythonw.exe "D:\DeepseekHarness\股票分析投资\<script>.py"`
**工作目录**：`D:\DeepseekHarness\股票分析投资`

### ⚠️ 关键发现：存在两套并行副本

| 文件 | 根目录 | `advisor_follow/` |
|---|---|---|
| `wechat_gui.py` | 12-08 17:48, 7.9KB | 12-10 10:59, 7.7KB |
| `wechat_auto.py` | **12-11 09:39, 8.4KB** | 12-10 10:59, 7.4KB |
| `stock_app.py` | 12-07 22:17, 27.0KB | 12-10 10:59, 26.5KB |

**`advisor_follow/` 所有文件时间戳相同（12-10 10:59）= 批量复制**
**根目录 `wechat_auto.py` 较新（12-11 09:39），且存在 `prod_backup_20261211_093940`**

→ **根目录是生产版本，`advisor_follow/` 是备份/快照副本。修改应只改根目录。**

---

## 二、Git 状态

| 项 | 值 |
|---|---|
| 当前分支 | `feature/stage-c-data-standardization` |
| HEAD | `cefd6bf` |
| 总提交 | 42 |
| 工作区 | **18 项未跟踪**（均为新增验证脚本/报告，**无 tracked 文件被改**）|

**未跟踪项类型**：`reports/audit/*.txt`、`stock_strategy/scripts/verify_*.py`、`数据盘点/`、`phase0_shots/`、`-args/`

**结论**：工作区无对生产代码的未提交修改，可安全开始增量开发。

---

## 三、数据库结构

**位置**：`stock_strategy/data/stock.db`（24.62 MB）
**引擎**：SQLite

| 表 | 行数 | 列数 | 说明 |
|---|---:|---:|---|
| `auction_data` | 17,269 | 16 | 竞价数据 |
| `daily_bars` | 390 | 12 | 日线 |
| `data_issues` | 0 | 9 | 数据问题登记 |
| `data_sync_log` | 24 | 12 | 同步日志 |
| `minute_bars` | 94,470 | 12 | 分钟线 |
| `realtime_snapshots` | 3 | 14 | 实时快照 |
| `stock_basic` | 3 | 8 | 股票基础信息 |

### 🔴 关键缺口：**数据库中没有投顾推荐表**

现有投顾推荐存于 **CSV 文件**：

| 文件 | 行数 | 表头 |
|---|---:|---|
| `wechat_recs.csv` | **121** | `send_time,date,sender,advisor,title,n,codes,names` |
| `wechat_archive.csv` | 39 | `msg_time,sender,code,name,gap,open_px,prev_close,price_at_scan,verdict,scan_time` |
| `wechat_trades.csv` | 250 | `date,hm,buy_hm,code,buy_px,sell_px,cost,pnl,ret,y` |
| `wechat_trades_5k.csv` | 70 | `date,hm,buy_hm,code,sh,buy_px,sell_px,sdate,pnl,ret,eq_after,有赚` |

**问题**：
- 无 `recommendation_type`（三分类）
- 无 `raw_message` 原文留存（`wechat_recs.csv` 只存 codes/names）
- 无 `recommendation_time` / `capture_time` / `open_time` / `decision_time` / `simulated_entry_time` 时序链
- 无 `recommendation_id`

---

## 四、`advisor_decision/` 模块（重要：已有半成品框架）

| 文件 | 行数 | 能力 |
|---|---:|---|
| `config.py` | 113 | DeepSeek key、registry、token 路径、test mode |
| `db.py` | 174 | `Db` 类 |
| `daily_recs.py` | 161 | `get_today`、`format_summary` |
| `message_classifier.py` | 109 | **消息分类**（`classify`/`is_tradable`）|
| `quote_center.py` | 242 | **行情中心**（腾讯+live 双源）|
| `recorder.py` | 128 | `Recorder` 类（含 `_hash` 防重）|

**评估**：这是一个**已具备核心能力的模块化框架**，但**尚未接入 GUI**。

**建议**：**复用它**，不要重建。三类推荐可在 `db.py` 扩展表，`Recorder` 可直接用。

---

## 五、行情接口能力

### `apiclient.py`（67 行）

| 函数 | 用途 |
|---|---|
| `load_token` | 加载 token |
| `connect` | 连接 |
| `call(api, params)` | **通用 API 调用** |
| `to_df` | 转 DataFrame |

- API 域名：`quantdata888.duckdns.org`
- Token：`E:\A股数据\20261206\卡号.txt`
- 限流：0.34 s

**结论**：`call()` 是通用入口，可调用任意已授权接口。**具体接口名未硬编码**，需探测。

### 已有一次性更新脚本（非统一框架）

| 脚本 | 行数 | 功能 |
|---|---:|---|
| `fetch_all_1min.py` | 115 | 全市场 1min |
| `fetch_auction_detail.py` | 69 | 竞价明细 |
| `fetch_auction_oc.py` | 66 | 竞价 OC |
| `fetch_missing.py` | 53 | 补缺 |
| `fill_all.py` | 159 | 全量填充 |
| `extract_hist.py` | 69 | 历史提取 |
| `extract_minute2.py` | 68 | 分钟提取 |

**缺口**：**没有统一的 `daily_data_updater`**（幂等/断点续跑/增量判断/缺口识别/报告均缺）

### 数据仓库路径（已验证可用）

| 路径 | 状态 |
|---|---|
| `E:\A股数据\1min_全市场` | ✅ |
| `E:\A股数据\auction_detail` | ✅ |
| `E:\A股量化数据仓库\03_标准化数据\staging` | ✅ |

---

## 六、现有测试

`tests/` 目录 **10 个测试**，质量较好：

| 测试 | 覆盖 |
|---|---|
| `test_message_classifier.py` | 消息分类 |
| `test_classification_boundary.py` | 分类边界 |
| `test_classification_extended.py` | 分类扩展 |
| `test_quote_credibility.py` | 行情可信度 |
| `test_isolation.py` | 隔离性 |
| `test_deepseek_connectivity.py` | DeepSeek 连通 |
| `test_deepseek_key.py` | Key 管理 |
| `test_phase1_acceptance.py` | 验收 |
| `probe_tencent_fields.py` | 腾讯字段探测 |

**结论**：测试基础设施可复用，新增功能应补测试。

---

## 七、功能现状 vs 目标

| 目标功能 | 现状 | 缺口 |
|---|---|---|
| 每日全市场分时数据自动更新 | ⚠️ 有一次性脚本 | **缺统一 updater** |
| 历史缺口查漏补缺 | ⚠️ `fetch_missing.py` 简单版 | 缺缺口识别+报告 |
| **三类推荐 free/quantitative/guidance** | ❌ **完全缺失** | **需新建** |
| 推荐原文留存 | ❌ 只存 codes/names | 需扩展 |
| 时序链（5 个时间字段）| ❌ 缺失 | 需新建 |
| GUI 10 个页面 | ⚠️ 部分（stock_app 603行 + wechat_gui 181行）| 需扩展 |
| 新闻检索 | ❌ 缺失 | 需新建 |
| DeepSeek 评分 | ⚠️ Key 管理已有，未见评分逻辑 | 需新建 |
| 买卖参考 | ⚠️ `live.py`/`wechat_pick.py` 部分 | 需整合 |
| 模拟持仓 | ⚠️ CSV 交易记录 | 需 DB 化 |
| 历史表现统计 | ⚠️ CSV 统计 | 需按三类分开 |
| 自动下单 | ❌ 不做（符合要求）| — |

---

## 八、风险点

| # | 风险 | 说明 |
|---|---|---|
| 1 | **双副本并存** | 根目录 vs `advisor_follow/`，需明确只改根目录 |
| 2 | **CSV 存储推荐** | 无事务、无并发安全、无类型约束，需迁 DB |
| 3 | **无 recommendation_type** | 历史 121 条推荐无类别，需回填或标记 `unknown` |
| 4 | **时序缺失** | 历史推荐无 `recommendation_time`，回测有前视风险 |
| 5 | **DB 与 CSV 双轨** | `stock.db` 有行情，推荐在 CSV，需统一 |
| 6 | 18 项未跟踪文件 | 不影响生产，但应整理 |

---

## 九、建议实施计划

### 阶段B：`daily_data_updater`（无依赖）

| 步骤 | 内容 |
|---|---|
| B1 | 探测 API 实际可用接口（`call()` 试探）|
| B2 | 建立交易日历读取（复用 `data_warehouse/00_metadata/coverage_calendar.csv`）|
| B3 | 实现覆盖检查（各源最新日期 + 每股缺口）|
| B4 | 实现任务生成（只列缺失）|
| B5 | 实现增量下载（写 staging）|
| B6 | 实现独立校验 |
| B7 | 实现幂等/断点续跑（状态文件）|
| B8 | 生成每日更新报告 |
| **测试** | 3 只股票小样本 → 扩展 |

### 阶段C：三类推荐管理

| 步骤 | 内容 |
|---|---|
| C1 | 在 `advisor_decision/db.py` 新增 `recommendations` 表（含 `recommendation_type` + 5 个时间字段 + `raw_message`）|
| C2 | 历史 121 条 CSV 迁移（`recommendation_type='unknown'`，**不猜类别**）|
| C3 | 微信消息粘贴 + 解析 + 人工修正 |
| C4 | 三类独立统计 |
| C5 | 修正审计日志表 |

### 阶段D：GUI 增量优化

| 步骤 | 内容 |
|---|---|
| D1 | 在 `stock_app.py` 增加 3 个 Tab（免费/量化/指导）|
| D2 | 今日推荐 + 实时价格 + 推荐后涨跌 |
| D3 | 新闻与评分页 |
| D4 | 买卖参考页 |
| D5 | 模拟持仓页 |
| D6 | 历史表现页（按三类分）|
| D7 | 数据更新与缺失检查页 |

**不新建 GUI，只在 `stock_app.py` 增量添加 Tab。**

### 阶段E：集成测试

按用户列出的 11 个场景测试。

---

## 十、本阶段未做

| 项 | 状态 |
|---|---|
| 修改代码 | ❌ 未修改 |
| 修改数据库 | ❌ 未修改 |
| 修改原始数据 | ❌ 未修改 |
| 删除旧功能 | ❌ 未删除 |
| 更换生产入口 | ❌ 未更换 |

---

## 十一、待确认

| # | 事项 | 建议 |
|---|---|---|
| 1 | 是否确认**只修改根目录**，`advisor_follow/` 保持不动 | 是 |
| 2 | 是否**复用 `advisor_decision/` 模块**而非重建 | 是 |
| 3 | 历史 121 条推荐无类别，如何回填 | 标 `unknown`，不猜 |
| 4 | 推荐是否迁入 `stock.db` 还是新建库 | 建议迁入 `stock.db` |
| 5 | 阶段B 先探测哪些 API 接口 | 需你确认可用接口 |
| 6 | 是否批准开始阶段B | 需确认 |
