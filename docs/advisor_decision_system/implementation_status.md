# 投顾推荐增强决策系统 · 实施状态

最后更新：2026-12-10
当前阶段：**阶段1 进行中（第一批完成）**
下一步：生产代码接入 + 部署验收

---

## 阶段进度

| 阶段 | 内容 | 状态 |
|---|---|---|
| **0** | 现有系统只读审计 | ✅ 完成 |
| **1** | 基础架构升级（第一批） | 🔄 **进行中** |
| 2 | 盘前准备与投顾预瞄 | ⏸️ 未开始 |
| 3 | 新闻与 DeepSeek | ⏸️ 未开始 |
| 4 | 投顾增强决策 | ⏸️ 未开始 |
| 5 | 模拟交易与持仓管理 | ⏸️ 未开始 |
| 6 | GUI 集成 | ⏸️ 未开始 |
| 7 | 历史回测与模拟验证 | ⏸️ 未开始 |

---

## 阶段1 第一批完成情况

| # | 任务 | 状态 | 证据 |
|---|---|---|---|
| 1 | 消息分类 | ✅ 完成 | `message_classifier.py`，13/13 真实消息回归正确 |
| 2 | 多消息处理 | ✅ 完成 | `daily_recs.py`，12-10 聚合出 5 只 |
| 3 | 失败不静默 | ✅ 架构完成 | `error_log` + `processing_status` 表 |
| 4 | 归档任务修复 | ✅ 完成 | 手动触发结果 0（成功） |
| 5 | 基础持久化 | ✅ 完成 | `advisor.db` 5 张表，schema_version=1 |
| 6 | 数据库版本/备份 | ✅ 完成 | `db.migrate()` 自动备份 |
| 7 | 文件映射 | ✅ 完成 | `file_mapping_analysis.md` |
| 8 | 部署方案 | ✅ 完成 | `deployment_plan.md` + `deploy/deploy.py` |
| 9 | baseline 备份 | ✅ 完成 | 13 个文件 + 3 个任务 XML，校验 0 异常 |

---

## 阶段1 已验证的关键结果

### 消息分类（13 条真实消息）

| 类型 | 数量 | 是否可交易 |
|---|---|---|
| recommendation | **2** | ✅ |
| recap（复盘/宣传） | 8 | ❌ |
| forward_history（转发记录） | 3 | ❌ |

**回归正确率 13/13 = 100%**

### 2026-12-10 实际结果

```
消息 3 条，分类: {'recommendation': 1, 'recap': 2}
可交易推荐 5 只:
  1. 001255.SZ 博菲电气（09:30:24）
  2. 002579.SZ 中京电子（09:30:24）
  3. 002724.SZ 海洋王（09:30:24）
  4. 603316.SH 诚邦股份（09:30:24）
  5. 603662.SH 柯力传感（09:30:24）
```

**对比旧逻辑**：旧 GUI 在 11:52 手动扫描时只显示 1 只（宣传消息）；
新逻辑正确显示 5 只真实推荐，宣传消息被排除。

### 定时任务修复

| 项 | 修复前 | 修复后 |
|---|---|---|
| Execute 路径 | `...\dependencies\pythonw.exe`（不存在） | `...\dependencies\python\pythonw.exe` |
| 上次结果 | 2147942402（0x80070002） | **0（成功）** |

---

## 阶段1 新增文件

```
advisor_decision/
├── __init__.py
├── config.py                 配置（环境变量优先，无硬编码）
├── db.py                     SQLite 基础层（5 表 + 版本迁移 + 备份）
├── message_classifier.py     消息分类器
├── recorder.py               记录器（消息/股票/状态/错误）
└── daily_recs.py             每日推荐聚合（替代 recs[-1]）

tests/
├── test_message_classifier.py   13 条真实消息回归
└── test_phase1_acceptance.py    23 项全链路验收（PASS 23 / FAIL 0）

deploy/
├── deploy.py                 备份/部署/回滚/校验
└── manifests/
    └── v20261210_baseline.json

docs/advisor_decision_system/
├── current_state_audit.md      阶段0 审计
├── file_mapping_analysis.md    文件映射分析
├── deployment_plan.md          部署与回滚方案
├── implementation_status.md    本文件
├── file_mapping.csv            100 个文件逐一映射
└── runtime_closure.txt         13 个运行时文件清单
```

---

## 尚未完成（阶段1 第二批）

- [ ] 生产代码接入（`wechat_gui.py` / `wechat_auto.py` 切换新逻辑）
- [ ] 行情失败可见化（`live.py` 元数据字段）
- [ ] 测试环境目录建立（`股票分析投资_test\`）
- [ ] 部署验收（`deploy verify` 全流程）

**当前生产代码零改动，新逻辑以独立模块形式存在。**

---

## 未决问题

1. `DEEPSEEK_API_KEY` 尚未配置（用户将配置）
2. 新闻源：证监会/北交所 SSL 证书验证失败，其余 6 个可访问
3. 集合竞价：接受"不可用"降级，需诊断日志（第二批）

---

## 约束遵守记录

- ❌ 未修改 `main`
- ✅ 在 `feature/advisor-decision-assistant-v1` 开发
- ✅ 生产 13 个运行时文件**零改动**（SHA256 与 baseline 一致）
- ✅ 数据库：新建独立 `advisor.db`，未动 `stock.db`
- ✅ 未删除任何历史推荐或行情数据
- ✅ 未执行真实交易
- ✅ 无 Token/密钥写入代码或日志
- ⚠️ 仅修改了 1 个定时任务的 Execute 路径（已备份 XML，可回滚）

---

## 阶段1 第二批完成情况（2026-12-10 补充）

| # | 任务 | 状态 |
|---|---|---|
| 1 | 独立测试环境 | ✅ `股票分析投资_test\v20261210_phase1b` |
| 2 | 测试版 GUI/守护接入新逻辑 | ✅ `ADVISOR_MODE` 切换 |
| 3 | 扩大消息分类测试 | ✅ 13 真实 + 16 合成，混淆矩阵全对角 |
| 4 | 行情失败可见化 | ✅ `quote_center.py`，35 项测试 |
| 5 | DeepSeek 连通性 | ✅ HTTP 200，155ms |
| 6 | 部署回滚演练 | ✅ 15/15，本地独有文件未删 |
| 7 | 交付报告 | ✅ `phase1_test_report.md` |

**测试总计：86 项通过，0 失败。**

### 关键未解决

- 真实消息样本仅 13 条，分类器未充分验证
- 无"一天多条推荐"/"多投顾"真实样本
- 环境变量命名不规范（`DeepseekAPI` vs `DEEPSEEK_API_KEY`）

### 生产影响

**生产 13 个运行时文件零改动，未部署。等确认。**
