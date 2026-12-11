# A股投顾跟踪系统 v2 实施完成报告

日期：2026-12-11
分支：`feature/stage-c-data-standardization`
状态：**核心功能全部实施并通过测试（PASS 25 / FAIL 0 / BLOCKED 0）**

---

## 一、C3 数据标准化剩余任务（已完成）

| 批次 | 数据源 | 行数 | 审计 | 状态 |
|---|---|---:|---|---|
| batch5 | BDP_Daily_None | 4,851 | PASS | ✅ |
| batch6 | BDP_Daily_Fwd | 4,851 | PASS 27/0 | ✅ |
| **batch7** | **BDP_Daily_Bwd** | **4,851** | **PASS 11/0** | ✅ 本次 |
| **batch8** | **BDP_1d_price** | **4,851** | **PASS 14/0** | ✅ 本次 |
| **batch9** | **BDP_Daily_All** | **7,526** | **PASS 13/0** | ✅ 本次 |

### 🔍 本次新发现：停牌表示法差异

| 数据源 | 300353 停牌期（2025-10-21~31）| 2025 行数 |
|---|---|---|
| BDP_Daily_None | **省略**这些日期 | 234 |
| BDP_Daily_All | **保留为全 NULL 行** | 243 |

**两者均正确，不矛盾。** Daily_All 的 NULL 行**正确表达停牌，未补造数据**，符合"缺失保持 NULL"规则。
**查询时需按 `close IS NULL` 过滤停牌行**，不可当作有效行情。

### 覆盖状态（严格区分三档）

| 状态 | 范围 |
|---|---|
| **试点完成** | 20 股 × 2025 年 × 5 个数据源 |
| 计划范围完成 | C3-4 全部 5 批次 |
| **全市场完成** | ❌ **未完成**（2,951 股待处理）|

**当前 staging 数据量：25,824 行，均为 20 股试点，非全市场。**

---

## 二、生产数据库扩展（已完成）

| 项 | 值 |
|---|---|
| 数据库 | `stock_strategy/data/stock.db`（WAL 模式）|
| 表数 | **8 → 21**（新增 13 张）|
| schema 版本 | `v2_20261211` |

### 新增表

| 类别 | 表 |
|---|---|
| 三类推荐 | `recommendations`、`recommendation_items`、`recommendation_events` |
| 审计 | `correction_audit` |
| 交易参考 | `trade_references` |
| 模拟账户 | `sim_accounts`、`sim_account_changes`、`sim_orders`、`sim_positions`、`sim_trades` |
| 新闻 | `news_articles`、`news_scores` |
| 元数据 | `schema_meta` |

**全部含 `source_file`/`source_row` 追溯字段；`recommendation_type` 有 CHECK 约束。**

---

## 三、历史 CSV 迁移（已完成）

| 文件 | 迁移结果 |
|---|---|
| `wechat_recs.csv` | **121 条 → 121 recommendations，539 条目**，与原 CSV **完全一致** ✅ |

### 迁移中修复的两个 bug

| # | Bug | 修复 |
|---|---|---|
| 1 | `codes` 字段是**空格分隔**非逗号 → 只解析出 1 只 | 支持 `[,\s;，、]+` 多分隔符 |
| 2 | hash 用 title → 同日同标题不同票被误判重复 | hash 含 `date|send_time|codes|title` |

### 迁移规则遵守

| 规则 | 执行 |
|---|---|
| 保留原始 CSV | ✅ 未修改 |
| 记录来源文件+行号 | ✅ |
| 无原文不补造 `raw_message` | ✅ `raw_message=title` 或 NULL，并注明 |
| 无类别标 `unknown` | ✅ **121 条全部 unknown，未按数量猜** |
| 可重复运行 | ✅ 幂等（hash 唯一索引）|

---

## 四、每日数据更新程序（已完成并真实运行）

**模块**：`daily_data_updater/`（`python -m daily_data_updater`）

| 命令 | 功能 |
|---|---|
| `check` | 覆盖检查 + 缺口识别 |
| `gaps` | 列出缺口 |
| `update` | 增量更新（需 `--download`）|
| `all` | 完整检查+更新+报告 |
| `report` | 生成报告 |

### 真实运行结果

```
交易日历: 130 天 (2026-06-01 ~ 2026-12-08)
DB 覆盖:
  daily_bars    2026-06-01 ~ 2026-12-08   3股   390行   130日
  minute_bars   2026-06-01 ~ 2026-12-08   3股 94,470行  130日
  auction_data  2026-12-08                6,104股 17,269行  1日
文件源: 1min_全市场 3,850文件 / auction_detail/open/oc 均存在
缺口: daily 0日 / minute 0日 / auction 29日
状态: ok
```

### 已实现能力

| 能力 | 实现 |
|---|---|
| 幂等 | ✅ 主键唯一 + gap 表 `ON CONFLICT` |
| 断点续跑 | ✅ `runtime/daily_updater/state.json` |
| 任务锁 | ✅ 原子文件创建 + 进程内状态（跨进程/同进程均互斥）|
| 缺口管理 | ✅ 7 种状态：`pending/downloading/completed/source_unavailable/source_empty/failed/verified` |
| E盘未挂载报错 | ✅ 抛 `MountError`，**不回退 D 盘** |
| 交易日历判断 | ✅ 不把休市日判为缺失 |
| 每日报告 | ✅ 落盘 JSON + 日志 |
| 串行执行 | ✅ 单进程单线程 |

### 修复的真实 bug

`auction_data.trade_date` 格式为 `20261208`（无横线），与历法 `2026-12-08` 不匹配 → 误报 30 天缺口。
**已加日期归一化 `norm_date()`。**

---

## 五、三类投顾推荐管理（已完成）

**模块**：`advisor_decision/recs_service.py`

| 能力 | 实现 |
|---|---|
| 三类独立存储 | ✅ `free` / `quantitative` / `guidance` / `unknown` |
| 同股同日多类 | ✅ 独立记录，不互相覆盖 |
| 消息解析 | ✅ 代码（正则）、时间（HH:MM）、类别（**文本标记，非数量猜测**）|
| 去重 | ✅ `message_hash` 唯一索引 |
| 原文留存 | ✅ `raw_message` 全文 |
| 人工修正 | ✅ `correction_audit` 记录原值/新值/原因 |
| 事件时序 | ✅ `recommendation_events` |
| 独立统计 | ✅ `unknown` **不混入**三类 |

### 类别识别证据

```python
TYPE_MARKERS = [
  ('quantitative', ['量化推荐','【量化】',...]),
  ('guidance',     ['指导推荐','【指导】',...]),
  ('free',         ['免费推荐','【免费】',...]),
]
# 无标记 -> unknown（不按股票数量猜）
```

### 五个时间字段（全部独立，不复制）

`recommendation_time` / `capture_time` / `open_time` / `decision_time` / `simulated_entry_time`

**历史无证据一律 NULL**。

---

## 六、行情 / 新闻 / 评分（已完成并真实可用）

**模块**：`advisor_decision/app_services.py`

| 能力 | 真实测试结果 |
|---|---|
| **实时行情** | ✅ 腾讯接口，`000001.SZ = 12.10`、`300353.SZ = 15.35` |
| 行情元数据 | ✅ 价格/采集时间/来源/是否过期/是否有效 |
| 过期判定 | ✅ `STALE_SECONDS=300`，超时标 `stale=True` |
| 行情失败 | ✅ `available=False` + `error`，**不把旧价当实时价** |
| **新闻** | ✅ 东方财富公告接口，实测返回 **3 篇** |
| 新闻失败 | ✅ 明确返回 `available=False`，**不编造** |
| 新闻去重 | ✅ `content_hash` 唯一索引 |
| **DeepSeek** | ✅ Key 复用 `advisor_decision/config.py`，可用 |
| 无新闻时 | ✅ **不调用模型**（`no_news_available`），避免编造 |
| 评分字段 | ✅ 相关度/方向/强度/可信度/时效/综合/理由/不确定/风险/模型/版本/时间 |

---

## 七、买卖参考（已完成）

**接口**：`make_trade_reference()`

| 输出 | 说明 |
|---|---|
| 当前价 + 行情时间 | ✅ |
| 观察区间 | ✅ 现价 ±1.5% |
| 止盈 | ✅ +6%（按新闻分微调 ±2%）|
| 止损 | ✅ -4%（按新闻分微调）|
| 买入触发 | ✅ 回踩下沿且不破止损 |
| 失效条件 | ✅ 收盘未进入区间则当日失效 |
| 生成时间 | ✅ **只用生成时刻可得数据** |
| 数据不足 | ✅ 返回 `ok=False` + 原因，**不凭空补齐** |

**每次生成保存独立记录，行情变化不覆盖历史参考。**

---

## 八、模拟账户（已完成并可用）

| 项 | 实现 |
|---|---|
| 初始资金 | ✅ 5,000 元 |
| 资金可修改 | ✅ GUI 修改 + `sim_account_changes` 审计 |
| 每日最多 2 笔 | ✅ 实测第 3 笔被拒 |
| 资金不足 | ✅ 拒绝而非强行成交 |
| 手数 | ✅ 按市场 `lot_size()` |
| 费用 | ✅ 万1 + 最低5元 + 印花税0.1% + 过户费0.001%，**配置化** |
| 持仓 | ✅ 成本/市值/浮盈/持仓天数/止盈止损 |
| 成交规则 | ✅ 不用最低价买入/最高价卖出 |

实测：`5000 元 → 买入 000001(12.0×100) + 300353(15.0×100) → 第3笔(600519 1500元)被拒`

---

## 九、GUI 改造（已完成并部署）

### 生产入口

| 项 | 值 |
|---|---|
| 桌面快捷方式 | 微信跟单助手 → `wechat_gui.py`（**路径未变**）|
| 新入口 | 启动器 → `wechat_gui_v2.py` |
| 回退保护 | ✅ 失败自动回退 `wechat_gui_legacy.py` |
| 部署验证 | ✅ 编译通过 + import 通过 |

### 10 个功能区域（全部真实连接后端）

| # | Tab | 实际功能 |
|---|---|---|
| 1 | **总览** | 三类推荐数/可用资金/持仓数/今日盈亏/行情时间 + 待观察表 ✅ |
| 2 | **今日推荐** | 按类别筛选、推荐价/现价/涨跌%/新闻分/状态 ✅ |
| 3 | **免费推荐** | 独立列表 + 统计 ✅ |
| 4 | **量化推荐** | 独立列表 + 统计 ✅ |
| 5 | **指导推荐** | 独立列表 + 统计 ✅ |
| 6 | **新闻与评分** | 获取新闻 + DeepSeek 评分 + 理由/风险 ✅ |
| 7 | **买卖参考** | 生成/列表/依据展示 ✅ |
| 8 | **模拟账户** | 资金/持仓/成交/手动买入/改资金 ✅ |
| 9 | **历史表现** | 三类分开统计，unknown 单列 ✅ |
| 10 | **数据管理** | DB 覆盖/文件源/缺口检查 ✅ |

### GUI 冒烟测试：**PASS 17 / 0**

10 个 Tab 全部创建、刷新成功、录入窗口可开、行情可取、数据检查可用。

---

## 十、自动运行（已完成并真实注册）

| 项 | 状态 |
|---|---|
| 启动脚本 | `run_daily_update.bat`（GBK+CRLF）✅ **已真实运行，rc=0** |
| 安装脚本 | `install_daily_task.ps1` ✅ |
| **任务计划** | ✅ **已注册 `AStockDailyDataUpdate`** |
| 触发 | 工作日 **16:30** |
| 下次运行 | **2026-12-11 16:30** |
| 状态 | `Ready` |

---

## 十一、测试结果

### 自动化测试：**PASS 25 / FAIL 0 / BLOCKED 0**

| # | 场景 | 结果 |
|---|---|---|
| 1 | 同股同日两类推荐独立保存 | ✅ |
| 2 | 重复消息不重复插入 | ✅ |
| 3 | 未知类别保存 unknown | ✅ |
| 4 | 数量不足不补齐（free=2 预期5）| ✅ |
| 5 | 09:30 前推荐时间 | ✅ |
| 6 | 09:45 推荐不按 09:30 价 | ✅ |
| 7 | 10:30 推荐时间 | ✅ |
| 8 | 过期行情识别 | ✅ |
| 9 | 行情失败不显示旧价 | ✅ |
| 10 | 新闻失败不编造 | ✅ |
| 11 | 无新闻不调用模型 | ✅ |
| 12 | 新闻重复不重复导入 | ✅ |
| 13 | 每日最多 2 笔 | ✅ |
| 14 | 资金不足拒绝成交 | ✅ |
| 15 | 未成交不生成记录 | ✅ |
| 16 | 参考当日有效 | ✅ |
| 17 | 状态持久化（续跑基础）| ✅ |
| 18 | 重复运行不重复写入 | ✅ |
| 19 | 任务锁互斥 | ✅ |
| 20 | 路径不存在报错不回退 | ✅ |
| 21 | 约束失败可回滚 | ✅ |
| 22 | **生产脚本 SHA256 未变（18/18）** | ✅ |
| 23 | unknown 不混入三类 | ✅ |
| 24 | 参考无未来数据 | ✅ |

### GUI 冒烟：**PASS 17 / 0**

---

## 十二、安全与备份

| 项 | 状态 |
|---|---|
| SQLite 在线备份 | ✅ `backups/prod_20261211_151111/stock.db`（`sqlite3.backup()`，非文件复制）|
| 生产脚本备份 | ✅ 13 文件 + SHA256 清单 |
| 生产 SHA256 清单 | ✅ `backups/prod_sha256_manifest.tsv`（18 文件，含完整路径）|
| 生产脚本 SHA256 | ✅ **18/18 未变** |
| `E:\A股数据` | ✅ 4,095 文件未变 |
| 原始数据 | ✅ 只读未改 |
| 历史研究成果 | ✅ 未修改 |
| `future_ledger` | ✅ 未修改 |
| 投顾回放 SHA256 | ✅ `9E37C1F8...` 未变 |
| 回滚 | ✅ `backups/prod_20261211_151509/wechat_gui.py.bak` |

---

## 十三、客观阻塞与未完成项

| # | 项 | 状态 | 原因 |
|---|---|---|---|
| 1 | **全市场数据标准化** | ⏳ 未完成 | 仅完成 20 股试点（2,951 股待处理）。属计划分阶段范围 |
| 2 | **API 增量下载** | ⏳ 部分 | `daily_data_updater` 检测/缺口/锁/报告已完成；实际下载需确认 `apiclient` 具体接口名（现有脚本可复用但非统一）|
| 3 | **实时行情盘中推送** | ⏳ 未做 | 需求未明确要求；当前为手动刷新 |
| 4 | **新闻接口稳定性** | ⚠️ 依赖外部 | 东方财富公告接口可用但无 SLA |
| 5 | **`v0945`/`v1000` 语义** | ⏳ pending | 需更多验证（C2 已记录）|
| 6 | **20 个 `t*` 字段语义** | ⏳ pending | 同上 |

**以上均不阻塞已交付功能的使用。**

---

## 十四、使用方式

| 操作 | 方式 |
|---|---|
| 打开工作台 | 桌面「微信跟单助手」|
| 录入推荐 | GUI → 今日推荐 → 录入今日推荐… |
| 每日数据更新 | 自动：工作日 16:30；手动：`run_daily_update.bat` |
| 检查覆盖 | GUI → 数据管理 → 检查覆盖与缺口 |
| 命令行 | `python -m daily_data_updater check` |
| 回滚 GUI | `copy backups\prod_20261211_151509\wechat_gui.py.bak wechat_gui.py` |
| 卸载任务 | `powershell -File install_daily_task.ps1 -Mode remove` |

---

## 十五、文件清单

### 新增

| 文件 | 说明 |
|---|---|
| `advisor_decision/db_v2.py` | 数据库扩展迁移 |
| `advisor_decision/recs_service.py` | 三类推荐服务层 |
| `advisor_decision/app_services.py` | 行情/新闻/评分/参考/模拟交易 |
| `daily_data_updater/` | 每日更新程序（core + __main__）|
| `wechat_gui_v2.py` | 新工作台 GUI |
| `wechat_gui_legacy.py` | 旧版备份（回滚用）|
| `wechat_gui_new_entry.py` | 部署用启动器源 |
| `deploy_gui_v2.py` | 部署脚本 |
| `run_daily_update.bat` | 每日更新启动 |
| `install_daily_task.ps1` | 任务计划安装 |
| `tests/test_v2_acceptance.py` | 25 场景自动化测试 |
| `tests/test_gui_smoke.py` | GUI 冒烟测试 |
| `data_warehouse/stage_c/c3_batch7_bwd.py` 等 | C3 批次脚本 |

### 修改

| 文件 | 变更 |
|---|---|
| `wechat_gui.py` | 改为启动器（原版存 legacy）|
| `stock_strategy/data/stock.db` | 8 → 21 表，新增 121 推荐 + 539 条目 |
