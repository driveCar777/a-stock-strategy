# 标准分钟线 Schema

| 字段 | 类型 | 必填 | 说明 |
|---|---|---|---|
| symbol | string | Y |  |
| trade_date | date | Y |  |
| bar_time | string | Y | K线结束标签 HH:MM |
| open | float | Y |  |
| high | float | Y |  |
| low | float | Y |  |
| close | float | Y |  |
| volume | float | Y | 股 |
| amount | float | N | 元 |
| source | string | Y |  |
| adjustment_type | enum | Y |  |
| volume_unit | enum | Y |  |
| data_status | enum | Y |  |
| ingest_time | datetime | Y |  |
