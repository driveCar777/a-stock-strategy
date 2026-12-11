# P2：高端投顾未来跟踪账本 Schema 设计

版本：`p2-schema-v1.0.0-draft`
状态：**仅设计，未启用**
生成时间：2026-12-11
边界：**不启用 future_ledger、不写入真实推荐、不生成虚构投顾交易记录**

---

## 一、设计目标

建立**三层完全隔离**的数据结构：

```
┌──────────────────────────────────────────────────────────────┐
│  L1  raw_messages      原始消息层    只追加、不覆盖、不删除   │
├──────────────────────────────────────────────────────────────┤
│  L2  parsed_records    结构化解析层  可新增版本，不改原文      │
├──────────────────────────────────────────────────────────────┤
│  L3  analysis_records  Codex分析层  完全独立，不写回L1/L2     │
└──────────────────────────────────────────────────────────────┘
```

**硬规则**：
1. L1 一旦写入，禁止修改或删除
2. L2 只能通过**新增版本**修正，不能改写 L1
3. L3 完全独立，**不得回写** L1/L2
4. 每条 L3 记录可追溯到 L1
5. 重复消息保留来源与重复关系，**不静默覆盖**

---

## 二、目录结构

```
research/future_tracking/          # 设计目录（当前未启用）
├── ENABLED.flag                   # 开关文件；不存在则不记录
├── schema/
│   ├── schema.md                  # 本文档
│   ├── field_definitions.csv      # 字段字典
│   └── er_diagram.md              # 数据关系图
├── raw_messages/                  # 【L1 只追加】
│   └── YYYY/MM/
│       ├── <message_id>.json
│       └── <message_id>.sha256
├── attachments/                   # 【L1 附件】
│   └── YYYY/MM/
├── parsed_records/                # 【L2 可多版本】
│   └── YYYY/MM/
│       └── <message_id>__v<N>.json
├── analysis_records/              # 【L3 独立】
│   ├── group_A_advisor_price/
│   ├── group_B_codex_premarket/
│   ├── group_C_codex_intraday/
│   └── group_D_advisor_plus_filter/
├── synthetic/                     # 【测试用】明确标记 SYNTHETIC
│   ├── raw_messages/
│   └── expected/
└── audit/
```

**开关机制**：只有存在 `ENABLED.flag` 且内容为 `enabled=true` 时才允许写入。

---

## 三、L1 原始消息层（raw_messages）

### 3.1 字段定义

| # | 字段 | 类型 | 必填 | 说明 |
|---|---|---|---|---|
| 1 | `message_id` | string | ✅ | 唯一 ID（`m_YYYYMMDD_HHMMSS_<hash8>`）|
| 2 | `raw_content` | string | ✅ | **原始消息全文**（逐字节）|
| 3 | `raw_content_sha256` | string | ✅ | 原文 SHA256 |
| 4 | `attachments` | array | ⬜ | 附件列表（路径 + sha256 + mime）|
| 5 | `source_channel` | enum | ✅ | `wechat` / `app` / `sms` / `other` |
| 6 | `sender` | string | ✅ | 发送人标识 |
| 7 | `advisor_id` | string | ⬜ | 投顾执业编号（如 A0910625090018）|
| 8 | `source_send_time` | string | ⬜ | 消息自身时间（可能缺失）|
| 9 | `source_timezone` | string | ✅ | 原始时区（如 `Asia/Shanghai`）|
| 10 | `send_time_normalized` | string | ⬜ | 标准化 UTC 时间 |
| 11 | `captured_at` | string | ✅ | 采集时间（系统时间）|
| 12 | `raw_file_path` | string | ✅ | 原始文件相对路径 |
| 13 | `capture_status` | enum | ✅ | `complete` / `partial` / `failed` |
| 14 | `duplicate_of` | string | ⬜ | 若为重复消息，指向首个 message_id |
| 15 | `duplicate_group` | string | ⬜ | 重复组 ID |
| 16 | `prev_record_sha256` | string | ⬜ | 链式哈希（上一条记录）|
| 17 | `synthetic` | bool | ✅ | **测试数据必须为 true** |

### 3.2 采集状态

| 状态 | 含义 |
|---|---|
| `complete` | 原文完整获取 |
| `partial` | 部分内容（如仅标题）|
| `failed` | 采集失败，仅记录尝试 |

### 3.3 重复消息处理

- **不静默覆盖**
- 新消息写入新记录，`duplicate_of` 指向首个
- `duplicate_group` 标识同一内容组
- 原始时间、采集时间、来源渠道全部保留

---

## 四、L2 结构化解析层（parsed_records）

### 4.1 字段定义

| # | 字段 | 类型 | 必填 | 说明 |
|---|---|---|---|---|
| 1 | `parse_id` | string | ✅ | `<message_id>__v<N>` |
| 2 | `message_id` | string | ✅ | 关联 L1 |
| 3 | `parse_version` | int | ✅ | 解析版本（从 1 开始）|
| 4 | `parse_status` | enum | ✅ | 见 4.2 |
| 5 | `parse_confidence` | float | ✅ | 0.0~1.0 |
| 6 | `stock_code` | string | ⬜ | 股票代码（保留前导零）|
| 7 | `stock_name` | string | ⬜ | 股票名称 |
| 8 | `advisor_buy_price_raw` | string | ⬜ | **投顾参考买入价：原文** |
| 9 | `advisor_buy_price_low` | float | ⬜ | 数值下限（仅原文明确给区间时）|
| 10 | `advisor_buy_price_high` | float | ⬜ | 数值上限 |
| 11 | `advisor_sell_price_raw` | string | ⬜ | **投顾参考卖出价：原文** |
| 12 | `advisor_sell_price_low` | float | ⬜ | 数值下限 |
| 13 | `advisor_sell_price_high` | float | ⬜ | 数值上限 |
| 14 | `take_profit_raw` | string | ⬜ | **止盈条件：原文** |
| 15 | `take_profit_value` | float | ⬜ | 止盈数值（仅原文明确时）|
| 16 | `stop_loss_raw` | string | ⬜ | **止损条件：原文** |
| 17 | `stop_loss_value` | float | ⬜ | 止损数值（仅原文明确时）|
| 18 | `float_range_raw` | string | ⬜ | **浮动范围：原文**（如"上下浮动2%~3%"）|
| 19 | `float_range_low` | float | ⬜ | 浮动下限（**不自行推算**）|
| 20 | `float_range_high` | float | ⬜ | 浮动上限 |
| 21 | `recommend_time` | string | ⬜ | 推荐时间（原文）|
| 22 | `target_trade_date` | string | ⬜ | 目标交易日 YYYY-MM-DD |
| 23 | `rec_type` | enum | ⬜ | `buy` / `sell` / `hold` / `watch` / `unknown` |
| 24 | `source_message_id` | string | ✅ | 关联 L1 |
| 25 | `manual_corrections` | array | ⬜ | 人工修正记录 |
| 26 | `synthetic` | bool | ✅ | |

### 4.2 解析状态（必须区分）

| 状态 | 含义 | 数值字段 |
|---|---|---|
| `explicit` | 原文明确提供 | 填入 |
| `absent` | **原文没有提供** | 全 null |
| `unparseable` | **原文存在但无法解析** | 全 null，原文保留 |
| `ambiguous` | **原文描述模糊** | 全 null，原文保留 |
| `manually_corrected` | **人工修正后的解析值** | 填入 + 修正记录 |

### 4.3 关键规则

- **原始描述与解析数值分别保存**
- **"上下浮动2%~3%" 保留原文**，不自动换算为区间
- **只有原文明确提供时才转换为数值**，不得推算
- 修正必须新增版本，并记录 `manual_corrections`

### 4.4 人工修正记录结构

```json
{
  "corrected_at": "2026-12-11T10:00:00+08:00",
  "field": "advisor_buy_price_low",
  "old_value": null,
  "new_value": 12.5,
  "reason": "原文'12.5元附近'，人工确认为12.5",
  "operator": "manual"
}
```

---

## 五、L3 Codex 分析层（analysis_records）

### 5.1 四套独立实验组

| 组 | 定义 | 入场依据 | 退出依据 |
|---|---|---|---|
| **A** | 投顾原始买卖价格 | 投顾参考买入价 | 投顾参考卖出价/止盈止损 |
| **B** | Codex 盘前独立预测 | Codex 09:28 区间（仅 T-1 数据）| 冻结退出策略 |
| **C** | Codex 盘中动态调整 | 盘中时点区间（已完成K线）| 冻结退出策略 |
| **D** | 投顾推荐 + Codex 过滤 | 投顾推荐中 Codex 判定可买 | 冻结退出策略 |

### 5.2 字段定义

| # | 字段 | 类型 | 说明 |
|---|---|---|---|
| 1 | `analysis_id` | string | `<group>_<message_id>_<seq>` |
| 2 | `group` | enum | `A` / `B` / `C` / `D` |
| 3 | `message_id` | string | 关联 L1 |
| 4 | `parse_id` | string | 关联 L2 |
| 5 | `model_version` | string | 模型版本 |
| 6 | `predict_time` | string | 预测时间 |
| 7 | `data_cutoff_time` | string | 数据截止时间 |
| 8 | `last_bar` | string | 使用的最后一根完整K线 |
| 9 | `pred_buy_zone_low` | float | 预测买入区间下限 |
| 10 | `pred_buy_zone_high` | float | 预测买入区间上限 |
| 11 | `pred_max_chase` | float | 最高追价 |
| 12 | `pred_risk_invalid` | float | 风险失效价 |
| 13 | `pred_target_low` | float | 止盈区间下限 |
| 14 | `pred_target_high` | float | 止盈区间上限 |
| 15 | `sim_order_price` | float | 模拟挂单价 |
| 16 | `sim_order_qty` | int | 模拟挂单数量（100 股整数倍）|
| 17 | `order_status` | enum | 见 5.3 |
| 18 | `fill_px` | float | 模拟成交价 |
| 19 | `fill_status` | enum | 见 5.4 |
| 20 | `exit_reason` | string | 退出原因 |
| 21 | `gross_return` | float | 毛收益 |
| 22 | `net_return` | float | 净收益（扣费后）|
| 23 | `synthetic` | bool | |

### 5.3 订单状态

`placed` / `rejected` / `expired` / `cancelled`

### 5.4 成交验证状态（**关键**）

| 状态 | 含义 |
|---|---|
| `simulated_fill_candidate` | 模拟成交候选（**非真实成交**）|
| `unverified` | 无盘口/逐笔，无法验证 |
| `confirmed_no_fill` | 确认未成交（如一字板）|

### 5.5 硬规则

- L3 **不得包含**任何写入 L1/L2 的权限
- 每条 L3 必须能通过 `message_id` 追溯到 L1
- 模型版本、预测时间、数据截止时间**必须保存**

---

## 六、数据完整性与权限

| 机制 | 实现 |
|---|---|
| SHA256 校验 | 每条 L1 记录含 `raw_content_sha256` |
| 链式哈希 | L1 记录含 `prev_record_sha256` |
| 原始只追加 | L1 目录写入后设置只读；代码层拒绝覆盖 |
| 解析多版本 | L2 文件名含 `__v<N>`，不覆盖旧版本 |
| 分析独立 | L3 目录独立，无写 L1/L2 的代码路径 |
| 可追溯 | L3 → L2 → L1 全链路 `message_id` |
| 时区明确 | `source_timezone` + `send_time_normalized` |
| 重复不覆盖 | `duplicate_of` + `duplicate_group` |

### 6.1 权限矩阵

| 角色 | L1 | L2 | L3 |
|---|---|---|---|
| 采集器 | 追加 | — | — |
| 解析器 | 只读 | 追加新版本 | — |
| Codex | 只读 | 只读 | 追加 |
| 人工修正 | 禁止 | 追加新版本 | — |

---

## 七、数据关系图

```
┌─────────────────┐
│  raw_messages   │  L1  只追加
│  message_id (PK)│
│  raw_content    │
│  sha256         │
│  duplicate_of   │──┐ (自引用：重复消息)
└────────┬────────┘  │
         │ 1:N       │
         ▼           │
┌─────────────────┐  │
│ parsed_records  │  L2  多版本
│  parse_id (PK)  │
│  message_id (FK)│◄─┘
│  parse_version  │
│  *_raw / *_low  │
└────────┬────────┘
         │ 1:N
         ▼
┌─────────────────────────────────────┐
│ analysis_records                    │  L3  独立
│  analysis_id (PK)                   │
│  message_id (FK → L1)               │──► 可追溯
│  parse_id (FK → L2)                 │
│  group (A/B/C/D)                    │
│  predict_time / data_cutoff_time    │
│  pred_* / sim_* / gross / net       │
└─────────────────────────────────────┘

禁止: L3 → L1 或 L3 → L2 的任何写入
```

---

## 八、测试要求（11 个场景）

| # | 场景 | 预期行为 |
|---|---|---|
| 1 | 单消息多股票 | 产生多条 parsed_records，共享 message_id |
| 2 | 多消息重复推荐 | 保留 duplicate_of，不覆盖 |
| 3 | 缺少买入价格 | parse_status=`absent`，价格字段 null |
| 4 | 买卖价格表达模糊 | parse_status=`ambiguous`，保留原文 |
| 5 | 上下浮动2%~3% | 保留 `float_range_raw`，**不推算**数值 |
| 6 | 止盈止损只提供文字 | `*_raw` 有值，`*_value` 为 null |
| 7 | 消息时间缺失 | `source_send_time` null，`captured_at` 有值 |
| 8 | 消息时间跨时区 | `source_timezone` + 标准化 UTC |
| 9 | 原始消息哈希变化 | 检测到哈希不一致，拒绝覆盖 |
| 10 | 解析版本更新 | 新增 `__v2`，`__v1` 保留 |
| 11 | Codex 不能回写原始层 | 尝试写入 L1 被拒绝 |

---

## 九、当前状态

| 项 | 状态 |
|---|---|
| 目录结构 | ✅ 已设计（未创建正式目录）|
| 字段定义 | ✅ 本文档 |
| 数据关系图 | ✅ 本文档 |
| 模拟测试数据 | ✅ `synthetic/`（SYNTHETIC 标记）|
| 自动化测试 | ✅ `tests/test_schema_pipeline.py` |
| **启用 future_ledger** | ❌ **未启用** |
| **写入真实推荐** | ❌ **未写入** |
| **生成虚构投顾记录** | ❌ **未生成** |

---

## 十、启用前提（未满足不启用）

| # | 前提 | 状态 |
|---|---|---|
| P1 | 已实际订阅高端投顾服务 | ⏳ 未确认 |
| P2 | 消息可稳定捕获 | ⏳ 未确认 |
| P3 | 推荐含价格/止损条件 | ⏳ 未确认 |
| P4 | 用户明确授权开始记录 | ⏳ 未授权 |
| P5 | 存储与隐私方案确认 | ⏳ 未定 |
