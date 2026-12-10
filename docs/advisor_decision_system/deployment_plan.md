# 阶段1 · 部署与回滚方案

生成时间：2026-12-10
适用：`D:\DeepseekHarness\股票分析投资`（生产运行目录）
仓库：`driveCar777/a-stock-strategy`，分支 `feature/advisor-decision-assistant-v1`

---

## 一、核心原则

1. **仓库只负责开发与版本控制**，不直接作为生产目录
2. **生产目录暂时不动**，直到测试版本验收通过
3. **部署按「文件清单」精确更新**，不做整目录覆盖
4. **每次部署前自动备份 + 记录 SHA256**
5. **任何一步失败可一键回滚**

---

## 二、目录规划

```
D:\DeepseekHarness\
├── 股票分析投资\                    ← 生产运行目录（当前，不改结构）
│   ├── （现有 100 个 .py + 数据）
│   └── deploy\                      ← 新增：部署工具与清单
│       ├── deploy.py
│       ├── backup.py
│       ├── rollback.py
│       ├── verify.py
│       └── manifests\
│           ├── v20261210_baseline.json
│           └── v20261210_phase1.json
│
├── 股票分析投资_versions\            ← 新增：版本备份
│   ├── v20261210_baseline\          （13 个运行时文件 + 校验清单）
│   └── v20261210_phase1\
│
└── 股票分析投资_test\                ← 新增：独立测试环境
    └── v20261210_phase1\            （从 git commit 导出）
        ├── prod_files\              （13 个运行时文件的新版）
        ├── new_modules\             （阶段1 新增模块）
        ├── config\                  （脱敏配置副本）
        └── data\                    （独立测试数据库）
```

---

## 三、三个环境的职责

| 环境 | 路径 | 用途 | 数据 |
|---|---|---|---|
| **开发** | Git 仓库工作区 | 写代码、跑单测 | 无 |
| **测试** | `股票分析投资_test\v<ver>\` | 验收新版本 | 独立测试库 `test.db` |
| **生产** | `股票分析投资\` | 实际运行 | 生产数据（只读接入） |

**测试环境可以只读访问微信数据库**（`MOECT_KEYS` 指向同一 keys.json），但**不得写入**。

---

## 四、部署清单（Manifest）

每个版本一个 JSON，记录要部署的每个文件：

```json
{
  "version": "v20261210_phase1",
  "git_commit": "<sha>",
  "created_at": "2026-12-10T14:30:00",
  "target_dir": "D:\\DeepseekHarness\\股票分析投资",
  "files": [
    {"path": "wechat_pick.py", "action": "replace", "sha256": "...", "backup": true},
    {"path": "live.py",        "action": "replace", "sha256": "...", "backup": true},
    {"path": "advisor_decision/db.py", "action": "create", "sha256": "...", "backup": false}
  ],
  "tasks": [
    {"name": "微信推荐归档", "old_exec": "...", "new_exec": "..."}
  ],
  "rollback": {
    "backup_dir": "D:\\DeepseekHarness\\股票分析投资_versions\\v20261210_baseline",
    "restore_files": ["wechat_pick.py", "live.py"]
  }
}
```

**部署脚本只动清单里的文件，其他文件一律不碰。**

---

## 五、部署流程（四步，每步可回退）

### 步骤 1：备份当前生产版本

```
python deploy/backup.py --tag v20261210_baseline
```

动作：
1. 读取当前 13 个运行时文件的 SHA256
2. 复制到 `股票分析投资_versions\v20261210_baseline\`
3. 生成 `manifests\v20261210_baseline.json`
4. **如果目录已存在则拒绝覆盖**（防止覆盖好版本）

验证：备份目录文件数 = 13，SHA256 全部匹配。

### 步骤 2：生成测试版本

```
python deploy/deploy.py --commit <sha> --mode test
```

动作：
1. `git archive <sha>` 导出到 `股票分析投资_test\v20261210_phase1\`
2. 复制脱敏配置模板
3. 创建独立测试库 `test.db`
4. **不碰生产目录**

验证：测试目录可导入、可启动 GUI（连测试库）。

### 步骤 3：测试环境验收

在 `股票分析投资_test\v20261210_phase1\` 下运行：

```
python -m pytest tests/            # 单元测试
python tests/test_e2e_wechat.py    # 只读读微信 + 解析测试
python tests/test_archive_task.py  # 归档任务修复验证
python tests/test_db.py            # 数据库迁移/备份/恢复验证
```

**任何一项失败 → 停止，不部署。**

### 步骤 4：正式部署（可回滚）

```
python deploy/deploy.py --commit <sha> --mode prod --dry-run   # 先看要改什么
python deploy/deploy.py --commit <sha> --mode prod             # 实际部署
```

动作：
1. 校验备份存在（步骤 1 的产物）
2. 逐个文件：备份旧版 → 写入新版 → 校验 SHA256
3. 修复定时任务路径（仅这一项，不动其他任务）
4. 输出部署摘要

**回滚**：

```
python deploy/rollback.py --to v20261210_baseline
```

动作：
1. 从备份目录恢复所有文件
2. 校验 SHA256
3. 恢复定时任务原配置
4. 输出回滚摘要

---

## 六、快捷方式与定时任务的变更规则

### 快捷方式

| 规则 | 说明 |
|---|---|
| **不变更** | 三个快捷方式的目标脚本名保持不变（`wechat_gui.py` 等） |
| 若必须改 | 先备份 `.lnk` 文件到 backup 目录，再改，并记录旧参数 |
| 验收 | 改后实际双击启动一次 |

### 定时任务

| 任务 | 阶段1 是否改 | 改动内容 |
|---|---|---|
| 微信密钥刷新 | ❌ 不改 | — |
| 微信跟单守护 | ❌ 不改 | — |
| **微信推荐归档** | ✅ **改** | Execute 路径补 `python\` |

**修复方式**（已诊断）：

```
旧: C:\Users\<USER>\.dsh\...\dependencies\pythonw.exe          ← 不存在
新: C:\Users\<USER>\.dsh\...\dependencies\python\pythonw.exe   ← 存在
```

**规则**：只改这一个任务的 Execute 字段，其他字段（触发时间、参数）不变。
**备份**：修改前 `schtasks /Query /XML` 导出原配置到 `manifests\`。

---

## 七、生产目录的安全边界

### 允许部署脚本修改

- 清单内列出的 `.py` 文件
- `deploy/` 自身目录
- 指定定时任务的 Execute 字段

### 绝对不允许触碰

- `E:\A股数据`（行情数据）
- `D:\A股历史日线*`
- `stock_strategy/data/stock.db`
- `.pylibs`
- `wechat_recs.csv` / `wechat_archive.csv` / `canonical_trades.csv`
- `*.log`（追加可以，覆盖不行）
- 未在清单中的 `.py`

### 绝对不允许上传

- Token、API Key、微信密钥
- 数据库、行情数据
- 个人路径与用户名

---

## 八、阶段1 的部署清单（预计）

### 修改（4 个）

| 文件 | 改动 |
|---|---|
| `wechat_pick.py` | 消息分类 + 多消息聚合 + 投顾编号提取 |
| `wechat_auto.py` | 使用分类后的推荐、错误不静默 |
| `wechat_gui.py` | 显示失败原因、处理状态 |
| `live.py` | 行情元数据字段 |

### 新增（约 6 个）

| 文件 | 作用 |
|---|---|
| `advisor_decision/__init__.py` | 包 |
| `advisor_decision/db.py` | SQLite 基础层（建表/迁移/备份） |
| `advisor_decision/models.py` | 数据模型 |
| `advisor_decision/message_classifier.py` | 消息类型分类 |
| `advisor_decision/recorder.py` | 推荐/状态/错误记录 |
| `advisor_decision/config.py` | 配置读取（环境变量优先） |

### 不改动

- `canonical.py`
- `engine.py` / `backtest_lib.py` / `strategies.py` / `scan.py` / `recs.py`
- `stock_app.py`
- `clipboard_watch.py`
- `apiclient.py`

---

## 九、数据库版本管理

### 方案

每个数据库文件内置 `schema_version` 表：

```sql
CREATE TABLE IF NOT EXISTS schema_version (
    version     INTEGER PRIMARY KEY,
    applied_at  TEXT,
    description TEXT
);
```

### 迁移流程

1. 部署前 `backup_db.py` 复制 `stock.db` → `stock.db.bak.<timestamp>`
2. 按版本顺序执行迁移 SQL（幂等）
3. 迁移失败自动还原备份

### 测试要求

- 在 `股票分析投资_test\...\data\test.db` 上验证迁移
- 验证：迁移 → 查询 → 回滚 → 再迁移，数据不丢

---

## 十、验收检查表

部署后逐项确认：

| # | 检查项 | 方法 |
|---|---|---|
| 1 | 13 个运行时文件 SHA256 匹配清单 | `deploy/verify.py` |
| 2 | 三个快捷方式可正常启动 | 双击 |
| 3 | 三个定时任务状态正常 | `Get-ScheduledTask` |
| 4 | 归档任务下次能成功 | 手动触发一次 |
| 5 | GUI 能读出当天真实推荐 | 实际打开 |
| 6 | 宣传消息不被当成推荐 | 用 12-10 三条消息测试 |
| 7 | 失败原因可见 | 断网测试行情失败 |
| 8 | 数据能落库 | 查 `recommendations` 表 |
| 9 | 回滚可用 | 执行 rollback 到 baseline |

---

## 十一、风险与应对

| 风险 | 应对 |
|---|---|
| 部署中途断电/崩溃 | 每文件独立校验，rollback 脚本可重入 |
| 新版有 bug | 回滚到 baseline（13 个文件，秒级） |
| 数据库迁移失败 | 自动还原 `.bak` |
| 定时任务改错 | 提前导出 XML，可还原 |
| 生产数据被误改 | 测试库隔离，生产库只读接入 |
| 微信密钥失效 | 有 `parse_warnings.log` + 明确错误提示 |

---

## 十二、当前状态

| 项 | 状态 |
|---|---|
| 文件映射 | ✅ 完成（`file_mapping_analysis.md`） |
| 依赖闭包 | ✅ 完成（13 个文件） |
| 部署方案 | ✅ 本文档 |
| `deploy/` 工具 | ⏸️ 待实现 |
| 测试环境 | ⏸️ 待建立 |
| 阶段1 代码 | ⏸️ 待实现 |

**下一步：实现 `deploy/` 三个工具 + 建立 baseline 备份，然后开始阶段1 代码。**
