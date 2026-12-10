# 阶段1 · 文件映射与依赖分析

生成时间：2026-12-10
方法：静态 AST 解析 import + 文件哈希比对 + 运行入口追踪
数据来源：`file_mapping.csv`、`runtime_closure.txt`

---

## 一、总览

| 项目 | 数量 |
|---|---|
| 本地根目录 `.py` | **100** |
| 仓库 `develop` 文件总数 | 115 |
| ├ `advisor_follow/` py | 29 |
| └ `stock_strategy/` + `data_audit/` py | 49（其它类） |
| **仓库与本地一致** | **13** |
| **两边存在但内容不同** | **16** |
| **本地独有** | **71** |
| **仓库独有** | 0（advisor_follow 内） |

---

## 二、实际运行入口（实机确认）

| 入口 | 类型 | 目标脚本 |
|---|---|---|
| 微信跟单助手 | 桌面快捷方式 | `wechat_gui.py` |
| A股数据与选股助手 | 桌面快捷方式 | `stock_app.py` |
| 盯盘助手 | 桌面快捷方式 | `clipboard_watch.py` |
| 微信跟单守护 | 定时任务 09:25 | `wechat_auto.py` |
| 微信推荐归档 | 定时任务 10:30 | `archive_recs.py` |
| 微信密钥刷新 | 定时任务 09:20 | `Moect.exe`（非 Python） |

---

## 三、运行时依赖闭包（13 个文件）

从 5 个 Python 入口静态追踪 import，得到**生产运行必需的最小文件集**：

| # | 文件 | 大小 | 在仓库中 | 说明 |
|---|---|---|---|---|
| 1 | `wechat_gui.py` | 7.9 KB | ✅ | 主 GUI |
| 2 | `wechat_auto.py` | 7.4 KB | ✅ | 守护 |
| 3 | `wechat_pick.py` | 5.8 KB | ✅ | 微信读取+解析+规则 |
| 4 | `live.py` | 7.1 KB | ✅ | 行情 |
| 5 | `apiclient.py` | 2.5 KB | ✅ | no-SNI 客户端 |
| 6 | `archive_recs.py` | 2.5 KB | ✅ | 归档 |
| 7 | `clipboard_watch.py` | 5.7 KB | ✅ | 剪贴板 |
| 8 | `stock_app.py` | 27.0 KB | ✅ | 第二 GUI |
| 9 | `engine.py` | 8.9 KB | ✅ | 回测引擎 |
| 10 | `scan.py` | 3.6 KB | ✅ | 扫描 |
| 11 | `recs.py` | 5.6 KB | ✅ | 推荐结构 |
| 12 | `strategies.py` | 1.8 KB | ✅ | 策略参数 |
| 13 | **`backtest_lib.py`** | **7.0 KB** | ❌ **本地独有** | **被 stock_app.py 依赖** |

### 关键结论

**13 个运行时文件中，12 个已在仓库；只有 `backtest_lib.py` 是本地独有的生产必需文件。**

`backtest_lib.py` 被 `stock_app.py` 直接 import，**不能删除**，需要纳入仓库。

---

## 四、71 个本地独有文件分类

### 4.1 生产必需（1 个）

| 文件 | 原因 |
|---|---|
| `backtest_lib.py` | 在 `stock_app.py` 的依赖闭包内 |

### 4.2 研究/一次性脚本（70 个）

按用途分组（**均不在运行闭包内，不影响生产**）：

#### A. 回测与研究（24 个）

`backtest.py`、`backtest_hist.py`、`run_full_backtest.py`、`analyze_full.py`、`analyze_ic.py`、`audit.py`、`audit_5k.py`、`audit_t1.py`、`advisor_exit.py`、`exit_test`类、`sensitivity.py`、`per_trade.py`、`utilization.py`、`mainboard.py`、`market_wide.py`、`mimic_strict.py`、`strategy_maxret.py`、`strategy_reasonable.py`、`sell_test.py`、`test_filters.py`、`pool_2020_now.py`、`full_year.py`、`build_features2.py`、`build_panel.py`

#### B. 数据抓取/修复（10 个）

`fetch_all_1min.py`、`fetch_auction_detail.py`、`fetch_auction_oc.py`、`fetch_missing.py`、`fill_all.py`、`extract_hist.py`、`extract_minute2.py`、`overnight_fix.py`、`overnight_rev.py`、`final_check.py`

#### C. 探测/诊断（18 个）

`probe_api.py`、`probe_full.py`、`verify_api.py`、`inspect_schema.py`、`scan_*.py`（11 个）、`compute_volprofile.py`、`test_vr_6years.py`、`test_factors_hist.py`

#### D. 对比/分析（3 个）

`compare_doubao.py`、`diag_doubao.py`、`analyze_ic.py`

#### E. 今日/临时（3 个）

`pick_today.py`、`publish.py`、`run_today_manual.py`

#### F. 阶段0/1 审计脚本（9 个）

`phase0_*.py`（5）、`phase1_*.py`（2）、`check_advisor_today.py`、`check_wechat_today.py`、`diagnose_morning.py`

> **注意**：`check_advisor_today.py` / `check_wechat_today.py` / `diagnose_morning.py` 是 2026-12-10 排查微信推送问题时临时创建的诊断脚本。

### 4.3 处理建议

| 类别 | 建议 |
|---|---|
| `backtest_lib.py` | **纳入仓库**（生产必需） |
| 回测/研究脚本 | 归档到 `research/` 或保持本地，不进生产闭包 |
| 数据抓取脚本 | 同上 |
| 探测/诊断脚本 | 同上 |
| 阶段0/1 审计脚本 | 已归档到 `docs/` |
| 临时诊断脚本 | 归档或保留本地 |

**不删除任何文件。** 本地全部保留；仓库只补充 `backtest_lib.py`。

---

## 五、16 个「两边不同」文件的差异性质

| 文件 | 差异原因 | 是否影响逻辑 |
|---|---|---|
| `wechat_pick.py` | 正则修复 + parse_warnings + KEYS 脱敏 | ⚠️ 仓库版缺 2026-12-10 修复 |
| `wechat_auto.py` | SENDKEY 脱敏 | 否（仅配置） |
| `wechat_gui.py` | KEYS 脱敏 | 否 |
| `live.py` | 路径脱敏 | 否 |
| `apiclient.py` | TOKEN_FILE 改环境变量（仓库版更长） | 否 |
| `wechat_recs.py` | KEYS 脱敏 | 否 |
| 其余 10 个 | 脱敏/注释差异 | 否 |

**关键**：仓库版 `wechat_pick.py` 落后于本地版（缺 2026-12-10 的正则修复）。

---

## 六、配置文件、数据与缓存（不进仓库）

| 类型 | 位置 | 进仓库 |
|---|---|---|
| Token | `E:\A股数据\20261206\卡号.txt` | ❌ |
| 微信解密密钥 | `%LOCALAPPDATA%\Moect\archives\...\keys.json` | ❌ |
| Server酱 SendKey | `wechat_auto.py` L51 硬编码 | ❌（需改环境变量） |
| 行情数据 | `E:\A股数据`（5.3 GB） | ❌ |
| 历史日线 | `D:\A股历史日线`、`D:\A股历史日线2` | ❌ |
| 数据库 | `stock_strategy/data/stock.db`（25 MB） | ❌ |
| CSV 数据 | `wechat_recs.csv`、`wechat_archive.csv`、`canonical_trades.csv` | ❌（样本可脱敏后入库） |
| 日志 | `parse_warnings.log`、`wechat_auto.log` | ❌ |
| 第三方库 | `.pylibs`（sqlcipher3/zstandard/pyarrow） | ❌ |

---

## 七、结论

1. **生产运行闭包只有 13 个文件**，比想象的小得多
2. **只有 1 个本地独有文件是生产必需的**（`backtest_lib.py`）
3. **70 个本地独有文件是研究/一次性脚本**，不影响生产
4. **16 个文件差异主要是脱敏**，但 `wechat_pick.py` 仓库版落后
5. **不需要"全仓库覆盖本地"** —— 只需精确维护 13 个运行时文件

**这为部署方案提供了明确边界：部署 = 更新 13 个运行时文件 + 新增模块。**
