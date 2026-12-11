# P2 数据关系图

```
┌──────────────────┐
│  L1 raw_messages │  只追加 · 不可修改 · 不可删除
├──────────────────┤
│ message_id  (PK) │
│ raw_content      │
│ raw_content_sha256│
│ source_timezone  │
│ send_time_normalized│
│ duplicate_of  ───┼──┐ 自引用（重复消息）
│ duplicate_group  │  │
│ prev_record_sha256│  │ 链式哈希
└────────┬─────────┘  │
         │ 1:N        │
         ▼            │
┌──────────────────┐  │
│ L2 parsed_records│  │  可新增版本 · 不改原文
├──────────────────┤  │
│ parse_id    (PK) │  │
│ message_id  (FK) │◄─┘
│ parse_version    │  ← 同批次多股票共享版本
│ seq              │  ← 批次内序号
│ parse_status     │  ← explicit/absent/unparseable/ambiguous/manually_corrected
│ *_raw            │  ← 原文
│ *_low / *_high   │  ← 仅原文明确时填数值
│ manual_corrections│
└────────┬─────────┘
         │ 1:N
         ▼
┌────────────────────────────────────┐
│ L3 analysis_records                │  完全独立
├────────────────────────────────────┤
│ analysis_id (PK)                   │
│ group  A/B/C/D                     │
│ message_id (FK→L1) ────────────────┼──► 可追溯
│ parse_id   (FK→L2)                 │
│ model_version                      │
│ predict_time / data_cutoff_time    │
│ last_bar                           │
│ pred_* (区间/追价/失效/止盈)        │
│ sim_order_price / sim_order_qty    │
│ order_status / fill_status         │
│ exit_reason / gross / net          │
└────────────────────────────────────┘

禁止：L3 → L1 或 L3 → L2 的任何写入
禁止：L2 → L1 的任何写入
禁止：任何层覆盖已存在的 L1 记录
```

## 追溯链

```
analysis_records.analysis_id
  → message_id  → raw_messages.message_id
  → parse_id    → parsed_records.parse_id
                  → message_id → raw_messages.message_id
```

## 重复消息处理

```
m_001 (首发)  duplicate_of=null, duplicate_group=dg_1
m_002 (重复)  duplicate_of=m_001, duplicate_group=dg_1
m_003 (重复)  duplicate_of=m_001, duplicate_group=dg_1
→ 三条记录都保留，不覆盖，可追溯来源与时间
```
