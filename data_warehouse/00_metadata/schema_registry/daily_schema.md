# 标准日线 Schema

| 字段 | 类型 | 必填 | 说明 |
|---|---|---|---|
| symbol | string | Y | 标准代码 000001.SZ |
| trade_date | date | Y | YYYY-MM-DD |
| open | float | Y | 不复权开盘 |
| high | float | Y |  |
| low | float | Y |  |
| close | float | Y |  |
| volume | float | Y | 成交量，标准单位=股 |
| amount | float | N | 成交额，元 |
| pre_close | float | N | 前收 |
| change_pct | float | N | 涨跌幅 |
| source | string | Y | 来源ID |
| adjustment_type | enum | Y | none/forward/backward |
| volume_unit | enum | Y | shares/lots |
| data_status | enum | Y | 见状态定义 |
| ingest_time | datetime | Y | 入库时间 |
