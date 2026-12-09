# Tushare 兼容服务 · Token 权限审计报告

审计时间：2026-12-09 16:41:19

## 一、Token 状态

- **token_prefix**：tk_live_***c77_
- **status**：active
- **product_code**：basic_15000
- **duration_code**：30d
- **activated_at**：2026-12-06 14:40:36
- **expires_at**：2027-01-05 14:40:36
- **remaining_seconds**：2325727
- **remaining_text**：26天22小时2分钟
- **timezone**：Asia/Shanghai

## 二、测试统计

| 状态 | 数量 |
|---|---|
| 测试接口总数 | 201 |
| PASS | 4 |
| EMPTY | 1 |
| NO_PERMISSION | 196 |
| PARAM_ERROR | 0 |
| AUTH_ERROR | 0 |
| NETWORK_ERROR | 0 |
| UNKNOWN_ERROR | 0 |

## 三、各类别权限情况

| 类别 | 测试数 | PASS | EMPTY | NO_PERMISSION | 其他 |
|---|---|---|---|---|---|
| ETF实时分钟 | 2 | 0 | 0 | 2 | 0 |
| 债券与可转债 | 14 | 0 | 0 | 14 | 0 |
| 历史分钟 | 1 | 1 | 0 | 0 | 0 |
| 基金与ETF | 16 | 0 | 0 | 16 | 0 |
| 宏观经济与利率 | 20 | 0 | 0 | 20 | 0 |
| 实时分钟 | 1 | 0 | 1 | 0 | 0 |
| 已停用 | 1 | 0 | 0 | 1 | 0 |
| 指数与行业 | 16 | 0 | 0 | 16 | 0 |
| 新闻资讯 | 3 | 0 | 0 | 3 | 0 |
| 期货期权贵金属外汇 | 18 | 0 | 0 | 18 | 0 |
| 板块题材与热榜 | 15 | 0 | 0 | 15 | 0 |
| 港股日线 | 2 | 0 | 0 | 2 | 0 |
| 股东交易与融资融券 | 16 | 0 | 0 | 16 | 0 |
| 股票资料与交易日历 | 16 | 0 | 0 | 16 | 0 |
| 行情因子与市场统计 | 18 | 0 | 0 | 18 | 0 |
| 财务报表与业绩 | 17 | 0 | 0 | 17 | 0 |
| 资金流向 | 8 | 0 | 0 | 8 | 0 |
| 集合竞价 | 3 | 3 | 0 | 0 | 0 |
| 龙虎榜涨跌停与市场动向 | 14 | 0 | 0 | 14 | 0 |

## 四、可正常使用的接口（4 个）

`stk_auction`, `stk_auction_o`, `stk_auction_c`, `stk_mins`

## 五、有权限但当前无数据（1 个）

`rt_min`

## 六、无权限接口（196 个）

`stock_basic`, `trade_cal`, `namechange`, `new_share`, `stock_company`, `stk_managers`, `stk_rewards`, `bak_basic`, `bse_mapping`, `stock_st`, `st`, `stock_hsgt`, `hk_basic`, `hk_tradecal`, `us_basic`, `us_tradecal`, `daily`, `weekly`, `monthly`, `stk_weekly_monthly`, `stk_week_month_adj`, `adj_factor`, `daily_basic`, `bak_daily`, `stk_limit`, `suspend_d`, `daily_info`, `sz_daily_info`, `stk_factor`, `stk_factor_pro`, `stk_nineturn`, `cyq_perf`, `cyq_chips`, `stk_ah_comparison`, `index_basic`, `index_daily`, `index_weekly`, `index_monthly`, `index_dailybasic`, `index_weight`, `index_classify`, `index_member_all`, `idx_factor_pro`, `idx_anns`, `sw_daily`, `ci_daily`, `ci_index_member`, `index_global`, `vix_index`, `mkt_idx_bmk`, `income`, `income_vip`, `balancesheet`, `balancesheet_vip`, `cashflow`, `cashflow_vip`, `forecast`, `forecast_vip`, `express`, `express_vip`, `dividend`, `fina_indicator`, `fina_indicator_vip`, `fina_audit`, `fina_mainbz`, `fina_mainbz_vip`, `disclosure_date`, `top10_holders`, `top10_floatholders`, `pledge_stat`, `pledge_detail`, `repurchase`, `share_float`, `block_trade`, `stk_holdernumber`, `stk_holdertrade`, `margin`, `margin_detail`, `margin_secs`, `slb_len`, `hk_hold`, `ccass_hold_detail`, `hsgt_top10`, `moneyflow`, `moneyflow_ths`, `moneyflow_dc`, `moneyflow_cnt_ths`, `moneyflow_ind_ths`, `moneyflow_ind_dc`, `moneyflow_mkt_dc`, `moneyflow_hsgt`, `ths_index`, `ths_daily`, `ths_member`, `ths_hot`, `dc_index`, `dc_daily`, `dc_member`, `dc_concept`, `dc_concept_cons`, `dc_hot`, `tdx_index`, `tdx_daily`, `tdx_member`, `kpl_list`, `kpl_concept_cons`, `top_list`, `top_inst`, `hm_list`, `hm_detail`, `limit_list_ths`, `limit_list_d`, `limit_step`, `limit_cpt_list`, `stk_shock`, `stk_high_shock`, `stk_alert`, `report_rc`, `broker_recommend`, `stk_surv`

（另有 76 个，见 CSV）

## 七、需要进一步核实

（无）

## 八、数据可行性评估

详见 data_feasibility.md（单股高抛低吸策略系统评估，含逐功能表与 A/B/C 结论）。
