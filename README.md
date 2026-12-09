# A 股数据与策略研究

本仓库包含两套相互衔接的项目：先做**数据服务权限审计**，再基于审计结果搭建**单股策略数据底座与分析引擎**。

## 目录结构

```
.
├── data_audit/          Tushare 兼容数据服务的 Token 权限审计
├── stock_strategy/      单股策略追踪系统的数据底座 + 行为分析引擎
└── advisor_follow/      投顾跟单项目（信号采集 → 策略判断 → 回测 → GUI → 推送）
```

## 一、`data_audit/` —— 接口权限审计

对 `https://quantdata888.duckdns.org` 提供的 201 个 Tushare 兼容接口做逐项实测，区分：

- 真正可用 / 有权限但当前无数据 / 明确未购买 / 参数错误 / 网络错误

**实测结论**：201 个接口中仅 **5 个数据接口**可用：

| 接口 | 能力 |
|---|---|
| `stk_mins` | 历史分钟（2026 年起，单次 8000 行，支持分页） |
| `rt_k` | 实时日 K 快照（支持逗号批量） |
| `stk_auction` | 集合竞价成交明细 |
| `stk_auction_o` | 开盘集合竞价 OHLC（按日全市场 5,583 只） |
| `stk_auction_c` | 收盘集合竞价 OHLC（按日全市场 5,583 只） |
| `rt_min` | 实时分钟（需盘中复测） |

其余 196 个接口（含 `daily`、`adj_factor`、`moneyflow`、`cyq_chips` 等）均返回 `api not purchased`。

详见 [`data_audit/README.md`](data_audit/README.md) 与 `data_audit/results/`。

## 二、`stock_strategy/` —— 单股策略系统

### 第一阶段：数据底座

- 采集 `stk_mins` / `rt_k` / 集合竞价
- 标准化（代码、时间、升序、去重）
- SQLite 存储（7 张表）
- 数据质检（缺失、重复、OHLC 异常）
- 由分钟聚合成日线

详见 [`stock_strategy/README.md`](stock_strategy/README.md) 与 `stock_strategy/reports/stage1_report.md`。

### 第二阶段：行为分析引擎

六类分析 + 七种周期：

| 模块 | 内容 |
|---|---|
| 趋势 | MA5/10/20/60、斜率、偏离、枢轴点、趋势持续与转换 |
| 波动 | ATR、振幅、反弹/回撤、时段波动特征 |
| 支撑压力 | 枢轴聚类成价格区域，统计触及/突破/近期有效性 |
| 量价 | VWAP、相对量、涨跌放量比、价量背离、时段特征 |
| 时间规律 | 8 个子时段的振幅/成交额/涨跌频率/反转次数 |
| 市场状态 | 上涨/下跌/高波动震荡/低波动震荡/趋势转换 + 判定依据 |

支持周期：`1min` / `5min` / `15min` / `30min` / `60min` / `日线` / `周线`

**关键保证**：
- 重采样与官方 API 逐根一致（时间序列 + 数值 0 差异）
- 午休 11:31–13:00 不参与任何计算
- 枢轴点需右侧确认后才可用，**无未来函数**
- 原始数据只读，异常不静默丢弃

详见 `stock_strategy/reports/stage2/`。

## 三、环境要求

- Python 3.12
- pandas
- sqlite3（内置）
- 无需安装 tushare SDK（服务端要求 JSON 协议且域名有 SNI 问题，项目内已自实现客户端）

## 四、快速开始

```powershell
# 1. 设置 Token（只从环境变量读取，绝不写入代码或提交）
$env:TUSHARE_TOKEN = "你的Token"

# 2. 采集数据
cd stock_strategy
python scripts/run_ingest.py

# 3. 运行分析
python scripts/run_stage2.py

# 4. 跑测试
python tests/test_foundation.py
python tests/test_analysis.py
```

## 五、安全说明

- **Token 只从环境变量 `TUSHARE_TOKEN` 读取**，不硬编码、不写日志、不入库、不提交
- 数据库、原始数据、依赖包、二进制均被 `.gitignore` 排除
- 仓库只包含源码、文档、测试和报告

## 六、分支策略

| 分支 | 用途 |
|---|---|
| `main` | 稳定版本，只接受已验证的合并 |
| `develop` | 日常开发集成 |
| `feature/<名称>` | 单个功能开发，完成后合入 `develop` |
| `fix/<名称>` | 缺陷修复 |

每个功能或修复从 `develop` 拉出独立分支，验证通过后合并，不直接往 `main` 推。
