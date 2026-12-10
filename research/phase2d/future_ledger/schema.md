# 未来投顾跟踪账本 — 字段定义

## messages_index.csv（只追加）

| 字段 | 类型 | 说明 |
|---|---|---|
| msg_uid | string | 唯一ID：m_YYYYMMDD_HHMMSS_<hash8> |
| received_at | datetime | 本机接收时间（精确到秒） |
| message_time | datetime | 消息原始送达时间（精确到秒） |
| sender | string | 发送者（原样） |
| raw_file | string | 原始文件相对路径 |
| content_sha256 | string | 原始内容哈希（防篡改） |
| raw_text | text | 原始文本（完整，不截断） |
| stock_codes | string | 股票代码（空格分隔，原样） |
| stock_names | string | 股票名称（空格分隔，原样） |
| parse_status | enum | ok / partial / failed |
| notes | text | 备注 |

## trade_records.csv（只追加）

| 字段 | 类型 | 说明 |
|---|---|---|
| msg_uid | string | 关联消息ID |
| stock_code | string | 股票代码 |
| action | enum | buy / sell / observe |
| ref_price | float | 我方给出的参考价 |
| ref_price_basis | text | 参考价依据（如：VWAP偏离、前5分钟高点） |
| ref_time | datetime | 给出参考价的时间 |
| data_asof | datetime | 决策所依据的数据截止时点 |
| actual_fill_price | float | 实际成交价（可空） |
| actual_fill_time | datetime | 实际成交时间（可空） |
| fill_status | enum | simulated / actual / unverifiable / no_fill |
| notes | text | 备注 |

## 关键约束

1. **raw_text 必须完整**，不得截断或修改
2. **stock_codes/names 原样保存**，即使发现笔误也不纠正（在 notes 中说明）
3. **content_sha256 用于防篡改**，写入后不得修改
4. ctual_fill_price 与 ef_price **必须分开**，不得混用
