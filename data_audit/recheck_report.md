# 接口权限审计 · 二次复核报告

复核时间：2026-12-09 16:56:04

## 一、复核结论（先说结果）

**第一次审计结论正确：196 个接口确实没有权限。**

第一次审计不存在程序问题。8 个重点基础接口重新用正确参数、正确协议实测，仍然全部返回 `{"code":2003,"msg":"api not purchased"}`。

## 二、请求协议验证

| 请求方式 | 服务端响应 | 判定 |
|---|---|---|
| JSON body（当前方式） | `{"code":2003,"msg":"api not purchased"}` | ✅ 协议正确 |
| 表单编码 form-urlencoded | `{"code":2004,"msg":"请求 JSON 格式或字段无效"}` | ❌ 协议错误 |
| 对照：stk_auction 用 JSON | `{"code":0,...}` 返回数据 | ✅ 证明方法有效 |

**结论：服务端只接受 JSON body，第一次审计使用的正是 JSON，协议无误。**

## 三、8 个基础接口复核明细

| 接口 | 复核参数 | 重新请求 | 返回 code | 原始信息 | 最终判定 |
|---|---|---|---|---|---|
| `stock_basic` | `{"exchange": "", "list_status": "L"}` | 是 | 2003 | api not purchased | **NO_PERMISSION** |
| `trade_cal` | `{"exchange": "SSE", "start_date": "20261101", "end_date": "2` | 是 | 2003 | api not purchased | **NO_PERMISSION** |
| `daily` | `{"ts_code": "601398.SH", "trade_date": "20261208"}` | 是 | 2003 | api not purchased | **NO_PERMISSION** |
| `adj_factor` | `{"ts_code": "601398.SH", "trade_date": "20261208"}` | 是 | 2003 | api not purchased | **NO_PERMISSION** |
| `daily_basic` | `{"ts_code": "601398.SH", "trade_date": "20261208"}` | 是 | 2003 | api not purchased | **NO_PERMISSION** |
| `stk_limit` | `{"trade_date": "20261208"}` | 是 | 2003 | api not purchased | **NO_PERMISSION** |
| `suspend_d` | `{"trade_date": "20261208"}` | 是 | 2003 | api not purchased | **NO_PERMISSION** |
| `moneyflow` | `{"ts_code": "601398.SH", "trade_date": "20261208"}` | 是 | 2003 | api not purchased | **NO_PERMISSION** |

**8 个接口中 0 个 PASS，8 个 NO_PERMISSION。**

## 四、排除参数问题的三项证据

1. **空参数测试**：`daily` 传 `{}` 仍返回 `api not purchased`，说明服务端**先校验权限、后校验参数**。
2. **fields 参数测试**：带完整 fields 字段，结果不变。
3. **错误码区分**：参数错误时服务端返回 `2004 / parameter not allowed: xxx`（如 `page` 参数），与权限错误的 `2003 / api not purchased` 明确不同。

## 五、rt_min 复核

| 项 | 值 |
|---|---|
| 测试时间 | 2026-12-09 16:56（**非交易时段**） |
| 参数 | `ts_code=601398.SH, freq=1MIN` |
| 返回 | `{"code":50302,"msg":"暂无符合当前交易时段的最新分钟行情，请稍后再试"}` |
| 判定 | **EMPTY**（有权限，但当前时点无数据） |
| 待办 | **必须在交易日 09:30-15:00 之间复测** |

## 六、stk_mins 复核

| 项目 | 实测结果 |
|---|---|
| 是否返回历史分钟 | ✅ 正常 |
| 字段 | `ts_code, trade_time, open, close, high, low, vol, amount` |
| 1min 单日行数 | **241 根**（A 股标准） |
| 5min / 15min / 30min / 60min | 49 / 17 / 9 / 5 根 |
| 时间顺序 | **倒序**（首行 15:00，末行 09:30），使用时需排序 |
| 单次上限 | **8,000 行**（45/60/90 天均被截断到 8000） |
| 分页 | ✅ 支持 `limit` + `offset`（`page`/`page_size` 被拒绝） |
| 数据范围 | 仅 2026 年及以后；2025 年返回"请您去网盘下载26年以前数据" |

## 七、第一次审计的遗漏：rt_k

| 项目 | 说明 |
|---|---|
| 接口 | `rt_k`（实时日 K） |
| 为什么漏 | **它不在官方文档第六节的 189 个接口清单里**，第一次审计按文档清单构建目标，因此未纳入 |
| 实测结果 | ✅ **可用**：返回 `name / pre_close / open / high / low / close / vol / amount` |
| 样例 | `601398.SH 工商银行 昨收8.90 开8.87 高8.90 低8.71 收8.81` |
| 影响 | 实际可用**数据接口为 5 个**，不是 4 个 |

## 八、最终判定

| 项目 | 结论 |
|---|---|
| 第一次审计是否有程序问题 | **无**（协议、参数、分类均正确） |
| 196 个 NO_PERMISSION 是否真实 | **是**，服务端明确返回 `code=2003 api not purchased` |
| 第一次审计的疏漏 | **有 1 个**：`rt_k` 未纳入测试清单（不在文档 189 个之内） |
| 实际可用数据接口 | **5 个**：`stk_auction`、`stk_auction_o`、`stk_auction_c`、`stk_mins`、`rt_k` |
| 待验证 | `rt_min`（非交易时段返回 50302，需盘中复测） |
| 是否需要联系服务商 | **需要** |

## 八、建议向服务商核实的问题

1. Token 显示 `product_code=basic_15000`，但 189 个基础接口全部返回 `api not purchased`，为什么？
2. 我的 Token 实际开通了哪几项权限？（目前只有集合竞价 3 个 + 历史分钟 1 个可用）
3. 基础套餐是否需要单独激活或补拍？
4. `rt_min` 在交易时段是否可用？
