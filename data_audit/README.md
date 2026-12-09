# Tushare 兼容数据服务 · Token 权限审计

审计服务地址：`https://quantdata888.duckdns.org`
用途：搞清楚当前 Token 到底能访问哪些接口，为「A 股单只股票高抛低吸策略追踪系统」提供数据可行性依据。

---

## 一、安全说明

- Token **只从环境变量 `TUSHARE_TOKEN` 读取**，不硬编码、不写入任何文件、不写日志。
- 所有输出、报告、CSV、JSON 中的 Token 均经过脱敏（只保留前缀与末 4 位）。
- 若你曾公开暴露过旧 Token，请视为已泄露，务必使用重新生成的 Token。

## 二、环境要求

- Python 3.8+（本机为 3.12）
- pandas（本机已安装）
- **本项目不会执行任何 pip 安装/升级/卸载操作**

> 说明：该服务域名在 TLS 握手中携带 SNI 会被对端断开连接。
> `audit.py` 内部实现了与 Tushare SDK **完全一致**的 HTTP 协议
> （`POST /`，JSON body：`api_name` / `token` / `params` / `fields`），
> 并直连 IP、跳过 SNI，因此**不安装 tushare 也能完成等价审计**。
> 如你仍想安装官方 SDK：`pip install tushare`（可选，不影响审计结果）。

## 三、设置 Token

PowerShell（当前窗口临时生效）：

```powershell
$env:TUSHARE_TOKEN = "你的完整Token"
```

PowerShell（永久写入用户环境变量）：

```powershell
[Environment]::SetEnvironmentVariable("TUSHARE_TOKEN", "你的完整Token", "User")
```

设置后验证（不会显示完整 Token）：

```powershell
if ($env:TUSHARE_TOKEN) { "已设置，长度 " + $env:TUSHARE_TOKEN.Length } else { "未设置" }
```

## 四、运行

```powershell
cd D:\DeepseekHarness\股票分析投资\data_audit
python audit.py --quick      # 快速验证（14 个核心接口）
python audit.py              # 完整审计（201 个接口，约 5~8 分钟）
```

## 五、测试策略

- 基准股票：`601398.SH`（工商银行，文档示例，流动性好）
- 基准交易日：最近一个**已结束**的交易日（当前为 `20261208`）
- 历史分钟：`stk_mins` 仅测 2026 年及以后
- 每个接口按文档准备**多组候选参数**，参数错误时自动换下一组再试
- 串行请求，间隔 ≥ 0.5 秒（文档上限 200 次/分钟）

## 六、结果分类

| 状态 | 含义 |
|---|---|
| PASS | 调用成功且有数据 |
| EMPTY | 调用成功但 0 行（**不等于无权限**） |
| NO_PERMISSION | 明确返回 `api not purchased` |
| PARAM_ERROR | 参数被拒绝（已尝试多组仍失败） |
| AUTH_ERROR | Token 无效/过期/吊销 |
| NETWORK_ERROR | 连接、超时、TLS 异常 |
| UNKNOWN_ERROR | 其他无法确定 |

判定原则：
- 空 DataFrame → `EMPTY`，**不判为无权限**
- `api not purchased` → `NO_PERMISSION`
- 参数错误 → `PARAM_ERROR`，并自动换参数重试
- 业务提示"数据正在同步 / 暂无可交易时段行情" → `EMPTY`

## 七、输出

```
data_audit/
├── audit.py
├── config.py
├── requirements.txt
├── README.md
├── results/
│   ├── token_status.json      Token 状态（已脱敏）
│   ├── interface_audit.json   逐接口完整结果
│   ├── interface_audit.csv    逐接口结果表
│   ├── audit_summary.md       汇总报告
│   └── failed_interfaces.md   非 PASS 明细
└── logs/
    └── audit.log              执行日志（含参数、耗时、返回条数）
```

## 八、单独购买权限（依据官方文档）

| 权限 | 接口 |
|---|---|
| 集合竞价 | `stk_auction`、`stk_auction_o`、`stk_auction_c` |
| 实时分钟 | `rt_min` |
| ETF 实时分钟 | `rt_etf_min`、`rt_etf_min_daily` |
| 历史分钟 | `stk_mins`（仅 2026 年起） |
| 港股日线 | `hk_daily`、`hk_adjfactor` |
| 新闻资讯 | `news`、`major_news`、`cctv_news` |

基础套餐 `basic_15000` 声明包含 189 个接口名称，但**是否真正开通需以实测为准**。
