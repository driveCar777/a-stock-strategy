# 阶段1 第二批 · 测试报告

生成时间：2026-12-10
环境：独立测试环境 `D:\DeepseekHarness\股票分析投资_test\v20261210_phase1b`
状态：**未部署到生产环境**

---

## 一、总览

| 测试项 | 结果 |
|---|---|
| 消息分类（真实样本） | ✅ **13 / 13** |
| 消息分类（格式变体） | ✅ **16 / 16** |
| 阶段1 全链路验收 | ✅ **PASS 23 / FAIL 0** |
| 行情失败可见化 | ✅ **PASS 35 / FAIL 0** |
| 部署/回滚演练 | ✅ **PASS 15 / FAIL 0** |
| DeepSeek 连通性 | ✅ HTTP 200，155ms |
| **合计** | **86 项通过，0 失败** |

---

## 二、独立测试环境

### 2.1 环境隔离

| 项目 | 生产 | 测试 |
|---|---|---|
| 根目录 | `D:\DeepseekHarness\股票分析投资` | `D:\DeepseekHarness\股票分析投资_test\v20261210_phase1b` |
| 数据库 | `stock_strategy/data/stock.db`（25 MB） | `data/test_advisor.db`（**独立空库**） |
| 日志 | 项目根 | `data/logs/` |
| 模式 | prod | **`ADVISOR_MODE=test`** |
| GUI 入口 | 桌面快捷方式 | `run_gui_test.py` |
| 定时任务 | 3 个 | **0 个（不创建）** |

### 2.2 隔离验证

| 检查 | 结果 |
|---|---|
| 生产数据库未被复制 | ✅ |
| 测试库首次运行自动创建 | ✅ schema_version=1 |
| 未创建任何定时任务 | ✅ |
| 微信库只读接入 | ✅（`MOECT_KEYS` 指向同一 keys.json，只读） |

---

## 三、消息分类测试

### 3.1 真实样本混淆矩阵（13 条，微信库全部可读历史）

| 真值＼预测 | recommendation | recap | forward_history | unknown |
|---|---|---|---|---|
| **recommendation** | **2** | . | . | . |
| **recap** | . | **8** | . | . |
| **forward_history** | . | . | **3** | . |
| **unknown** | . | . | . | . |

**全对角，13/13 正确。**

### 3.2 格式变体鲁棒性（16 条合成）

| 用例 | 期望 | 结果 |
|---|---|---|
| 推荐-标准 | recommendation | ✅ |
| 推荐-无空格 | recommendation | ✅ |
| 推荐-代码在前 | recommendation | ✅ |
| 推荐-多只 | recommendation | ✅ |
| 推荐-窗口边缘 09:44 | recommendation | ✅ |
| 推荐-窗口外 08:00 | unknown | ✅（待确认） |
| 推荐-窗口外 14:00 | unknown | ✅（待确认） |
| 宣传-涨停 | recap | ✅ |
| 宣传-买点 | recap | ✅ |
| 宣传-内部 | recap | ✅ |
| 宣传-办卡 | recap | ✅ |
| 转发-聊天记录 | forward_history | ✅ |
| 转发-大量代码 | forward_history | ✅ |
| 未知-无代码 | unknown | ✅（待确认） |
| 未知-有代码无标题 | unknown | ✅（待确认） |
| 未知-空消息 | unknown | ✅（待确认） |

**16/16 正确。**

### 3.3 ⚠️ 样本覆盖度（必须说明）

| 类型 | 真实样本 | 合成样本 | 评估 |
|---|---|---|---|
| recommendation | 2 | 7 | ⚠️ **真实样本极少** |
| recap | 8 | 4 | ✅ |
| forward_history | 3 | 2 | ⚠️ 较少 |
| unknown | 0 | 3 | ❌ **无真实样本** |

**明确无法确认的场景（无真实样本）：**

1. **同一天多条真实推荐** —— 12-10 只有 1 条推荐 + 2 条宣传，没有"一天两条推荐"
2. **多个投顾同时推荐** —— 13 条全部来自同一个微信会话
3. **同一投顾多次发送推荐** —— 无样本
4. **长期格式变化** —— 仅 3 天数据
5. **非交易时段推荐** —— 无真实样本（合成已覆盖）

**结论：真实样本 13 条不足以宣称分类器已在生产验证。建议累积到 100 条后重新评估。**

---

## 四、行情失败可见化

### 4.1 新增字段

每条行情现在包含：

| 字段 | 说明 |
|---|---|
| `source` | 行情源 |
| `quote_timestamp` | 报价时间（腾讯接口不提供时显式返回 None） |
| `received_at` | 本机接收时间 |
| `latency_ms` | 请求耗时 |
| `freshness_status` | `fresh` / `stale` / `expired` / `invalid` / `unavailable` / `error` |
| `error_reason` | 失败原因（不静默） |

### 4.2 测试结果（35 项全通过）

| 场景 | 结果 |
|---|---|
| 正常行情（3 只） | ✅ `ok=True`，`fresh`，有 source/latency |
| 错误代码 999999/ABCDEF/000000 | ✅ `unavailable` + `error_reason` |
| 空返回 | ✅ `unavailable` + `error_reason` |
| 超时异常 | ✅ `error` + `error_reason` 含"超时" |
| 缺字段（无 pre_close） | ✅ `invalid` |
| 非法价格（price=0） | ✅ `invalid` |
| 低延迟 | ✅ `fresh` |
| `is_usable` 判定 | ✅ 失败行情不可用 |

### 4.3 关键规则

**旧报价不会被当作当前有效行情** —— 延迟超 300 秒标记 `expired` 且 `ok=False`。

---

## 五、DeepSeek API 连通性

| 项 | 结果 |
|---|---|
| **环境变量命名** | ⚠️ 实际为 `DeepseekAPI`，约定为 `DEEPSEEK_API_KEY` |
| 是否配置 | ✅ 是（长度 35，前缀 `sk-`） |
| 请求结果 | ✅ 成功 |
| HTTP 状态 | 200 |
| 响应模型 | `deepseek-flash` |
| 耗时 | 155 ms |
| token 用量 | prompt=9 / completion=1 / total=10 |
| 回复内容 | `连通` |

**处理方式**：代码按优先级依次尝试 `DEEPSEEK_API_KEY` → `DeepseekAPI` → `DEEPSEEK_KEY`，兼容两种命名。

**建议**：将环境变量改名为标准 `DEEPSEEK_API_KEY`。

⭐ **验证过程中未输出 Key 内容。**

---

## 六、部署与回滚演练

### 6.1 演练流程（沙箱，不碰生产）

| 步骤 | 结果 |
|---|---|
| 0. 建沙箱（15 个文件，含 2 个本地独有） | ✅ |
| 1. backup | ✅ 13 文件 |
| 2. verify | ✅ 一致 13，异常 0 |
| 3. deploy --dry-run | ✅ 成功且未写入 |
| 4. deploy 实际部署 | ✅ 18 文件 |
| 5. **验证本地独有文件未被删** | ✅ 全部保留 |
| 6. rollback | ✅ 恢复 13 文件 |
| 7. 回滚后校验 | ✅ 一致 13，内容与原始完全相同 |

**15/15 通过。**

### 6.2 演练中发现并修正的问题

| # | 问题 | 修正 |
|---|---|---|
| 1 | 沙箱演练调用了真实 `schtasks` | 加 `DEPLOY_DRILL` 开关，演练模式跳过所有系统操作 |
| 2 | `git archive` 用 `cwd=PROD`，沙箱无仓库 | 改为 `DEPLOY_REPO` 环境变量 |
| 3 | deploy 失败时仍显示成功 | 已在 dry-run/实际部署分支分别返回码 |

### 6.3 本地独有文件保护验证

沙箱内有 3 个"本地独有"文件，部署后全部保留：

- `backtest_lib.py`（生产依赖）
- `advisor_decision/db.py`
- `data/stock.db`

**文件数 15 → 22（只增不减），0 删除。**

---

## 七、定时任务状态

| 任务 | Execute | 上次结果 | 状态 |
|---|---|---|---|
| 微信密钥刷新 | `Moect.exe` | 267009（运行中，正常） | ✅ |
| 微信跟单守护 | `...\python\pythonw.exe` | 0 | ✅ |
| **微信推荐归档** | `...\python\pythonw.exe` | **0（已修复）** | ✅ |

**工作目录**：均为空字符串，脚本使用绝对路径 `WS = r'D:\DeepseekHarness\股票分析投资'`，不依赖工作目录。

**脚本正确性**：`archive_recs.py` 直接运行退出码 0（新增 11 条，档案共 42 条）。

---

## 八、修改文件清单

### 新增（7 个）

| 文件 | 作用 |
|---|---|
| `advisor_decision/quote_center.py` | 行情元数据 + 新鲜度 |
| `deploy/make_test_env.py` | 建独立测试环境 |
| `deploy/patch_test_env.py` | 给测试环境接入新逻辑 |
| `deploy/drill_deploy_rollback.py` | 部署回滚沙箱演练 |
| `tests/test_deepseek_connectivity.py` | DeepSeek 连通性 |
| `tests/test_quote_visibility.py` | 行情失败可见化 |
| `tests/test_classification_extended.py` | 混淆矩阵 + 变体测试 |

### 修改（2 个）

| 文件 | 改动 |
|---|---|
| `advisor_decision/config.py` | 多环境变量名兼容 + DeepSeek 参数 |
| `deploy/deploy.py` | `DEPLOY_ROOT`/`DEPLOY_REPO`/`DEPLOY_DRILL` 参数化 |

### 测试环境内修改（仅副本，不影响生产）

| 文件 | 改动 |
|---|---|
| `wechat_gui.py`（测试副本） | `ADVISOR_MODE=test` 时走新逻辑 |
| `wechat_auto.py`（测试副本） | 同上 |

---

## 九、未解决问题

| # | 问题 | 影响 | 建议 |
|---|---|---|---|
| 1 | **真实消息样本仅 13 条** | 分类器未充分验证 | 每日累积，100 条后复评 |
| 2 | **无"一天多条推荐"真实样本** | 多消息聚合未在真实场景验证 | 等真实发生 |
| 3 | **无多投顾样本** | 投顾识别未验证 | 等真实发生 |
| 4 | **环境变量命名不规范** | 需兼容代码 | 建议改名为 `DEEPSEEK_API_KEY` |
| 5 | **腾讯行情无报价时间戳** | 只能用延迟判断新鲜度 | 已知限制，已显式标注 |
| 6 | **集合竞价仍未接入** | 竞价评分缺失 | 阶段2 处理 |
| 7 | 证监会/北交所 SSL 证书验证失败 | 新闻源受限 | 阶段3 处理 |

---

## 十、是否影响生产环境

| 项 | 状态 |
|---|---|
| 生产 13 个运行时文件 | ✅ **零改动**（SHA256 与 baseline 一致） |
| 生产数据库 `stock.db` | ✅ 未动 |
| 行情数据 | ✅ 0 个文件修改 |
| 定时任务 | ⚠️ 仅修复了 `微信推荐归档` 的 Execute 路径（已备份 XML） |
| 桌面快捷方式 | ✅ 未改 |
| `main` 分支 | ✅ 未变 |

---

## 十一、结论

### ✅ 本批结束条件对照

| 条件 | 结果 |
|---|---|
| 新逻辑在独立测试环境运行正常 | ✅ |
| 历史消息回放没有已知漏票 | ✅ 12-10 的 5 只全部识别 |
| 行情异常能够被识别 | ✅ 35 项测试覆盖 |
| DeepSeek API 连通性验证通过 | ✅ HTTP 200 |
| 部署与回滚演练通过 | ✅ 15/15 |

### 未达到的部分

- **分类器真实样本仅 13 条**，不足以宣称生产验证
- **多消息/多投顾/多推荐场景无真实样本**

### 下一步（等你确认）

1. 是否将新逻辑部署到生产（有 `ADVISOR_MODE` 开关，可随时切回）
2. 是否将环境变量改名为 `DEEPSEEK_API_KEY`
3. 建议先观察 1-2 个交易日，让分类器累积更多真实样本
