# 标准集合竞价 Schema（独立，不并入分钟线）

**硬规则**：

1. 竞价与09:30分钟K线必须分别保存
2. 不得用09:30分钟成交量替代完整竞价量
3. 不得假设09:30所有字段等于竞价字段

| 字段 | 类型 | 必填 | 说明 |
|---|---|---|---|
| symbol | string | Y |  |
| trade_date | date | Y |  |
| auction_time | string | Y | 通常 09:25 |
| auction_open | float | Y | 竞价成交价 |
| auction_volume | float | N | 完整竞价量（股） |
| auction_amount | float | N | 完整竞价额（元） |
| source | string | Y |  |
| data_status | enum | Y |  |
