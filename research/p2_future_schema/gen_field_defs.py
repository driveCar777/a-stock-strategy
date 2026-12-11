# -*- coding: utf-8 -*-
"""生成 P2 字段字典 CSV"""
import os
import csv

WS = r'D:\DeepseekHarness\股票分析投资'
ROOT = os.path.join(WS, 'research', 'p2_future_schema')

FIELDS = [
    # layer, field, type, required, description
    ('L1', 'message_id', 'string', 'Y', '唯一ID m_YYYYMMDD_HHMMSS_<hash8>'),
    ('L1', 'raw_content', 'string', 'Y', '原始消息全文（逐字节）'),
    ('L1', 'raw_content_sha256', 'string', 'Y', '原文SHA256'),
    ('L1', 'attachments', 'array', 'N', '附件列表(path+sha256+mime)'),
    ('L1', 'source_channel', 'enum', 'Y', 'wechat/app/sms/other'),
    ('L1', 'sender', 'string', 'Y', '发送人标识'),
    ('L1', 'advisor_id', 'string', 'N', '投顾执业编号'),
    ('L1', 'source_send_time', 'string', 'N', '消息自身时间（可能缺失）'),
    ('L1', 'source_timezone', 'string', 'Y', '原始时区'),
    ('L1', 'send_time_normalized', 'string', 'N', '标准化UTC时间'),
    ('L1', 'captured_at', 'string', 'Y', '采集时间'),
    ('L1', 'raw_file_path', 'string', 'Y', '原始文件相对路径'),
    ('L1', 'capture_status', 'enum', 'Y', 'complete/partial/failed'),
    ('L1', 'duplicate_of', 'string', 'N', '重复消息指向首个message_id'),
    ('L1', 'duplicate_group', 'string', 'N', '重复组ID'),
    ('L1', 'prev_record_sha256', 'string', 'N', '链式哈希'),
    ('L1', 'synthetic', 'bool', 'Y', '测试数据必须为true'),

    ('L2', 'parse_id', 'string', 'Y', '<message_id>__v<N>__s<seq>'),
    ('L2', 'message_id', 'string', 'Y', '关联L1'),
    ('L2', 'parse_version', 'int', 'Y', '解析版本（同批次多股票共享）'),
    ('L2', 'seq', 'int', 'Y', '同批次内序号'),
    ('L2', 'parse_status', 'enum', 'Y', 'explicit/absent/unparseable/ambiguous/manually_corrected'),
    ('L2', 'parse_confidence', 'float', 'Y', '0.0~1.0'),
    ('L2', 'stock_code', 'string', 'N', '股票代码（保留前导零）'),
    ('L2', 'stock_name', 'string', 'N', '股票名称'),
    ('L2', 'advisor_buy_price_raw', 'string', 'N', '投顾参考买入价原文'),
    ('L2', 'advisor_buy_price_low', 'float', 'N', '买入价下限（仅原文明确时）'),
    ('L2', 'advisor_buy_price_high', 'float', 'N', '买入价上限'),
    ('L2', 'advisor_sell_price_raw', 'string', 'N', '投顾参考卖出价原文'),
    ('L2', 'advisor_sell_price_low', 'float', 'N', '卖出价下限'),
    ('L2', 'advisor_sell_price_high', 'float', 'N', '卖出价上限'),
    ('L2', 'take_profit_raw', 'string', 'N', '止盈条件原文'),
    ('L2', 'take_profit_value', 'float', 'N', '止盈数值（仅原文明确时）'),
    ('L2', 'stop_loss_raw', 'string', 'N', '止损条件原文'),
    ('L2', 'stop_loss_value', 'float', 'N', '止损数值（仅原文明确时）'),
    ('L2', 'float_range_raw', 'string', 'N', '浮动范围原文'),
    ('L2', 'float_range_low', 'float', 'N', '浮动下限（不自行推算）'),
    ('L2', 'float_range_high', 'float', 'N', '浮动上限'),
    ('L2', 'recommend_time', 'string', 'N', '推荐时间'),
    ('L2', 'target_trade_date', 'string', 'N', '目标交易日YYYY-MM-DD'),
    ('L2', 'rec_type', 'enum', 'N', 'buy/sell/hold/watch/unknown'),
    ('L2', 'source_message_id', 'string', 'Y', '关联L1'),
    ('L2', 'manual_corrections', 'array', 'N', '人工修正记录'),
    ('L2', 'synthetic', 'bool', 'Y', '测试标记'),

    ('L3', 'analysis_id', 'string', 'Y', '<group>_<message_id>_<seq>'),
    ('L3', 'group', 'enum', 'Y', 'A/B/C/D'),
    ('L3', 'message_id', 'string', 'Y', '关联L1（可追溯）'),
    ('L3', 'parse_id', 'string', 'Y', '关联L2'),
    ('L3', 'model_version', 'string', 'Y', '模型版本'),
    ('L3', 'predict_time', 'string', 'Y', '预测时间'),
    ('L3', 'data_cutoff_time', 'string', 'Y', '数据截止时间'),
    ('L3', 'last_bar', 'string', 'N', '使用的最后一根完整K线'),
    ('L3', 'pred_buy_zone_low', 'float', 'N', '预测买入区间下限'),
    ('L3', 'pred_buy_zone_high', 'float', 'N', '预测买入区间上限'),
    ('L3', 'pred_max_chase', 'float', 'N', '最高追价'),
    ('L3', 'pred_risk_invalid', 'float', 'N', '风险失效价'),
    ('L3', 'pred_target_low', 'float', 'N', '止盈区间下限'),
    ('L3', 'pred_target_high', 'float', 'N', '止盈区间上限'),
    ('L3', 'sim_order_price', 'float', 'N', '模拟挂单价'),
    ('L3', 'sim_order_qty', 'int', 'N', '模拟挂单数量（100股整数倍）'),
    ('L3', 'order_status', 'enum', 'Y', 'placed/rejected/expired/cancelled'),
    ('L3', 'fill_px', 'float', 'N', '模拟成交价'),
    ('L3', 'fill_status', 'enum', 'Y', 'simulated_fill_candidate/unverified/confirmed_no_fill'),
    ('L3', 'exit_reason', 'string', 'N', '退出原因'),
    ('L3', 'gross_return', 'float', 'N', '毛收益'),
    ('L3', 'net_return', 'float', 'N', '净收益'),
    ('L3', 'synthetic', 'bool', 'Y', '测试标记'),
]

p = os.path.join(ROOT, 'field_definitions.csv')
os.makedirs(ROOT, exist_ok=True)
with open(p, 'w', encoding='utf-8-sig', newline='') as f:
    w = csv.writer(f)
    w.writerow(['layer', 'field', 'type', 'required', 'description'])
    w.writerows(FIELDS)
print('已写: %s (%d 字段)' % (p, len(FIELDS)))

# ER 图单独文件
ER = '''# P2 数据关系图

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
'''
p2 = os.path.join(ROOT, 'er_diagram.md')
open(p2, 'w', encoding='utf-8').write(ER)
print('已写: %s' % p2)
