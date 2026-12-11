# KHunter - 开箱即用的A股量化交易系统

KHunter 是一套**开箱即用的A股量化交易系统**，集数据管理、策略选股、择时交易、风险控制、回测验证于一体，为个人投资者提供从数据到交易的全流程量化解决方案。

> **当前版本：1.9.0（2026-12-11）** ｜ 详细变更见 [`RELEASE_NOTES.md`](RELEASE_NOTES.md) ｜ 发布清单见 [`RELEASE_FILES.md`](RELEASE_FILES.md)
>
> ### 🆕 1.9.0 亮点（实盘反馈文件口径 / 规则3 收口 / 跨年冷却 / 止损可配）
> - **PTrade 反馈文件按「数据归属日期」解析**（修 2026-12-10「面板资金/持仓全 0」）：
>   PTrade **盘后导出**以「下一交易日」命名（如 12-10 17:15 导出 `Fund_20261211.csv`，内容仍是 12-10 收盘）
>   ⇒ 归属日期 = `min(文件名日期, mtime 日期)`；**只读、不改名、不删文件**
>   （PTrade 会持续导出，改名必然被它写回）；
> - **早盘口径不变**：未收盘 ⇒ 工作日回退前一交易日（`get_working_date` 既有规则）；
>   **归属日期晚于工作日的一律不用**（防止用次日持仓/成交污染当日判定）；
> - **卖出冷却跨年不再崩**（修 2026-12-10 实盘卖出失败）：新增
>   `utils.trade_date_utils.future_trading_days`（本地缓存优先 + 工作日兜底，**零联网、零异常**），
>   `_get_future_trading_day` 改用它；冷却登记**逐票隔离**，单笔失败不再连带跳过持仓落盘；
> - **当日仓位上限·规则3（r5）ADX 上界收到 45**（原无上限）⇒ 与规则1 同分界，`ADX ≥ 45` 落「其他档」0%；
> - **止损可配 + 总开关**：固定止损改读 `stop_loss`（原硬编码 −6，导致前端「止损比例」对固定止损无效）；
>   新增 `enable_trailing_stop`（回测配置页三态下拉）；固定止损与移动止损**同时生效，
>   任一触发即卖，取更紧（更高）的一条**。
>
> ### 🆕 1.8.0 亮点（上一版 · 2026-11-29）
> - **新增选股策略「低位企稳」**（`low_stabilize`）⇒ 选股策略 **13 种**；**低波趋势、恐慌反包**归档 ⇒ 归档合计 **11 个**；
> - **买入闸门成链**（首仓与加仓**一律**过闸）：当日仓位上限 → 市场广度（研究，默认关）→ 个股 ADX → **高位九转**（新增，默认开）
>   → **板块拥挤度停买**（新增）→ K 线前置过滤；
> - **卖出规则族**：止盈 / 止损 / **移动止损（回撤比例可配 + 强趋势 8%→12% 两档）** / **加仓标的专属止损**（默认关）
>   / **板块拥挤度卖出** / 持仓过期（持有天数真正生效）/ 亏损冷却；
> - ★ **未来函数成批修复**：止盈·持仓过期·加仓止损改用**信号日收盘**判定（原先误用执行日开盘价）；
>   大盘档位、个股 ADX、九转、拥挤度、移动止损档位**共用同一份配置**，回测**硬钉"前一根"**；
> - **当日仓位上限升级**：规则1 加 ADX 上界（25~45）与 ret60 地板、规则2 仓位 0.5→**0.7**，两条均要求**连续 ≥2 天**；
>   求值路径为 **v2.2**（旧规则1 + 旧规则2 + r5；2026-12-11 起 `index_cap_rule_mode` 已无分叉，
>   r5 上界收到 **45**）；**板块回退已删除**（0% 即整体不放行）；
> - **买入池排序 K2**（`mid_score`）：持仓整段优先 + 其余"距池内中位最近"优先，回测/自适应/实盘同一实现；
> - **数据结构**：`market_index_adx` 就地加 4 列（`ret20 / crowding / crowding_pct / crowding_pct_n`），
>   启动迁移**逐列判缺 + 幂等 + WAL 安全自动备份 + 审计表**；
> - **首页新增「板块拥挤度」卡**（科创板 / 创业板 相对全A 超额 + 分位徽章），替换原「风控 VaR」卡；
> - **实盘（PTrade）**：委托价改为"当前价 +0.3%"、卖出市价单、**±4% 双向护栏**、加仓免检、卖出成交确认后再买入；
> - **飞书日报**新增「仓位上限（大盘档位）」整块（打印判定日、口径、上限与命中规则，缺数据如实回退）；
> - **发布端口统一 5001**：`main.py web` / `web_server.py` / `wsgi.py` / `start_prod.bat` 四处同一口径
>   （原先代码默认 5000、生产 5001 ⇒ `start.bat` 与生产入口起在不同端口）。
>
> ### ✅ 升级 / 新装：**跑完数据更新即就绪**（2026-11-29 起内建，无需手工回填）
> - **初始化**：K 线写完后自动补算 ADX ✓；收尾再统一复检**个股 ADX 历史段** / 指数 ADX **2020 起点** / 板块拥挤度 ✓
> - **日更**：新增【第 14 步】「ADX 就绪保障」—— 体检发现**真缺口**即自动补齐（**历史段也补**，
>   不是只看最近 5 日），收尾自动跑一遍自检 ✓；结果落盘 `data/running/adx_readiness.json` ✓
> - **启动**：只读体检（**不重算 / 不联网**），有缺口只告警；跑一次数据更新即自动补齐 ✓
> - **开关**（`config/config.yaml` → `update.stock_adx`）：
>   `ensure_on_update`（日更自动补 ✓）/ `ensure_on_startup`（启动体检 ✓）/ `full_check`（全库体检 ✓）
> - 以下命令**仅排障时使用**（日常无需执行）：
> ```python
> # 排障① 手动全量回填个股 ADX（幂等；正常由初始化/日更自动完成）
> from utils.global_db import get_global_db
> from utils import stock_adx as SA
> print(SA.backfill_all(get_global_db().connect()))
> ```
> ```powershell
> # 排障② 手动回填指数 ADX（正常由初始化/日更自动完成）
> python tools/backfill_index_adx.py --indexes 399006.SZ,000688.SH --start 20200101 --end 20261129
> # 排障③ 自检（覆盖率 / 起点预热 / 接线 / yaml↔DB 一致性；日更已自动跑同一实现）
> python tools/manual_check_adx.py
> ```
> 升级步骤：**重启**（自动建表/补列 + 启动只读体检）→ 初始化页勾全 **7 项**（含「大盘指数 ADX」）
> → **跑一次数据更新**（或初始化）⇒ ADX / 拥挤度自动就绪 ✓ → 才开回测。
>
> ⚠️ 本仓库**只发布源码**：`test_*.py`（本地回归测试）**不入库**；
> `config/config.yaml` **已纳入版本管理的是脱敏版** —— 本机含真实飞书凭据的版本**严禁提交**。


## ✨ 核心优势

### 🎯 多策略选股和择时
- **13 种选股策略** - 覆盖底部反转、形态突破、均线共振、超跌反弹、低位企稳等多个维度
  （★ 2026-11-29：新增 **低位企稳**；**11 个已归档**至 `strategy/disabled/`，不参与选股）
- **8 种择时策略** - 辅助判断买卖时机（另有 1 个研究对照 `always_buy`，仅用于隔离"选股 vs 择时"）
- **策略灵活组合** - 支持多策略组合，精准捕捉投资机会

### 🛡️ 一体化的闸门与卖出规则
- **买入闸门成链** - 大盘仓位上限 → 市场广度（研究项）→ 个股 ADX → 高位九转 → 板块拥挤度停买 → K 线前置过滤
- **卖出规则族** - 止盈 / 止损 / 移动止损（**总开关可关** + 可配回撤比例，强趋势自动放宽）/ 加仓标的专属止损 / 板块拥挤度卖出 / 持仓过期 / 亏损冷却
- **时点口径唯一** - 所有判定都用**信号日收盘**，执行日用**执行日开盘**；回测硬钉"前一根"，实盘用 T 日收盘，两边同一条口径

### 📊 完整的数据支持
- **5000+只A股数据** - 覆盖全市场股票，支持最多三年历史数据回溯
- **智能数据更新** - 自动判断更新时机，避免不必要的网络请求
- **多层降级机制** - 确保数据获取的稳定性和可用性

### 🌐 可视化管理界面
- **Web管理系统** - 实时查看股票数据、执行选股、分析结果
- **K线图可视化** - 为每只入选股票生成K线图，直观展示技术形态，并标注九转计数
- **策略参数配置** - 在线修改策略参数
- **闸门与卖出规则可视化** - 仓位上限、九转、拥挤度、移动止损、池排序均可在回测配置页调整

### 🔒 风险控制
- **VaR风险控制** - 基于VaR的风险评估和仓位管理（首页卡片已替换为板块拥挤度，接口保留）
- **自动风险过滤** - 自动排除ST股、退市股、市值过低股票、近期涨幅过高等高风险标的
- **仓位上限 + 板块拥挤度** - 用大盘 ADX 分档控制当日总仓位；双创拥挤度过高时停买/卖出

## 📈 股票评分系统

KHunter采用**五维度综合评分模型**，从多个角度全面评估股票投资价值。

### 五维度评分体系

| 维度 | 权重 | 评分范围 | 说明 |
|------|------|--------|------|
| **技术面** | 35% | 不限 | 策略命中情况，权重累加 |
| **资金面** | 35% | -100~100 | 资金流向分析，最重要指标 |
| **基本面** | 10% | -60~+60 | 财务指标分析，排雷为主 |
| **板块强度** | 10% | -100~+200 | 所属板块表现，顺势而为 |
| **事件驱动** | 10% | -100~+100 | 重大事件催化，短期机会 |

### 狩猎场使用流程

1. **执行选股** - 运行选股策略，获得初步候选股票
2. **排名评分** - 对选股结果进行五维评分和排名
3. **筛选过滤** - 按评分等级、支撑位等条件筛选
4. **狩猎场展示** - 查看符合条件的优质股票
5. **追踪管理** - 对狩猎场股票进行追踪和管理

### 📈 策略回测功能
- **回测配置** - 配置回测参数：策略选择、时间范围、资金管理、闸门与卖出规则
- **回测执行** - 执行策略回测，模拟真实交易环境（数据闸门前置校验、离线可复现）
- **结果分析** - 展示收益率、胜率、最大回撤等指标，附**参数快照**（历史结果可回看当时口径）
- **交易记录** - 查看详细交易明细，卖出类型可区分 止盈 / 止损 / 移动止损 / 加仓止损 / 拥挤度卖出 / 持仓过期 / 策略卖出
- **收益曲线** - 展示资金曲线（日终按当日收盘估值，可逐笔对账）
- **批量回测** - 后端队列执行，关闭浏览器不中断，带 ETA 预估


### 🚀 开箱即用
- **一键启动** - 快速开始选股
- **完善的文档** - 详细的策略说明和使用指南
### 环境要求
- ★ **Python 3.10+**（**3.8 / 3.9 起不来**：`web_server.py` 等使用 `StrategyRunner | None` 联合类型注解，
  且未启用 `from __future__ import annotations` ⇒ 该语法会立即求值）
  - 开发/生产环境实测为 **3.12**
- pip 或 conda

### 安装步骤

```bash
# 1. 克隆项目
git clone https://github.com/ling-0729/KHunter.git
cd KHunter

# 2. 安装依赖
pip install -r requirements.txt

# 3. 启动Web界面（默认端口 5001）
python main.py web
#   如需临时换端口： python main.py web --port 5001
```
第2，3步也可以直接在windows下双击根目录下start.bat文件自动处理

**端口口径（2026-11-29 起统一为 5001）**：四个入口读同一默认值 `web_server.DEFAULT_PORT`，不存在"生产一套、开发一套"。

| 入口 | 用途 | 端口 |
|---|---|---|
| `python main.py web` | 日常开发（`--port` 可覆盖） | **5001** |
| `python web_server.py` | 直接起 Flask（`start.bat` 走这条） | **5001** |
| `python wsgi.py` | 生产（waitress，`PORT` 环境变量可覆盖） | **5001** |
| `start_prod.bat` | Windows 生产启动（`set PORT=` 可覆盖） | **5001** |


## 🌐 Web界面功能

访问 `http://localhost:5001` 可使用以下功能：

- **系统概览** - 股票数量、最新数据日期、系统状态；★ 首页新增 **板块拥挤度卡**（科创板 / 创业板 相对全A 超额 + 分位徽章 + 样本数）
- **股票列表** - 所有股票基本信息，支持搜索和分页；K 线支持九转标注
- **选股执行** - 执行选股并查看详细结果，支持多策略组合
- **策略配置** - 在线查看和修改策略参数
- **回测配置** - 闸门 / 仓位上限 / 卖出规则 / 池排序等参数可视化调整（yaml 为唯一真源）
- **策略回测** - 配置和执行策略回测，查看回测结果、交易明细、收益曲线与参数快照
- **自适应回测** - 按市场状态分档回测（入口默认隐藏，页面与接口保留）
- **批量回测** - 后端队列执行，关闭浏览器不中断，支持 ETA 预估
- **狩猎场** - 查看多维度评分的股票筛选结果
- **数据管理 / 初始化** - 一键初始化 **7 项**维度（基础数据 / 历史行情 / 交易日历 / 资金流 / 基本面 / 公告 / **大盘指数 ADX**）
- **看板功能** - 展示金股、热门行业和板块分布
- **策略运行器** - 策略自动化执行（需配置文件），实盘与回测同一套闸门与卖出规则

初次使用必须执行的功能：
初始化数据，数据更新
日常每天收盘后执行数据更新，增量更新最新k线数据
通过查询基础数据和首页的数据最新日期，股票数量等信息可以验证数据准备情况
数据准备好了以后，可以通过执行选股功能，按策略选股，并保存选股结果
选股完成后，可以通过选股排名功能，对选股结果进行五维分析，并对结果排名
对于选股结果，通过分数阈值和跟踪天数过滤，对当前价格和支撑位价格比较分析，对于符合条件的股票筛选到狩猎场
可以对排名靠前的股票，狩猎场股票进行跟踪，便于调整策略参数，迭代优化策略，有一定开发基础的朋友可以自己扩展策略
可以对策略进行历史数据回测，便于进一步优化策略

**注意**：由于免费数据源的稳定性问题，经过测试，策略选股功能可以稳定使用，但是由于选股排名和狩猎场等功能依赖于除k线以外的如资金面，基本面，板块，事件等数据，可能存在数据无法稳定获取的情况，对功能有一定影响。一方面开发者积极探索稳定数据源，另一方面可以通过注册tushare获取api token解决数据稳定性问题，完整功能需要6000积分，带来的困扰请理解。

## 📊 13 种选股策略

> ★ **2026-11-29 更新**（以**启动时注册表**为准）：
> 1. 本表 = 启动时 `StrategyRegistry` **真实注册**的 13 个策略（注册方式：扫描 `strategy/*.py` 中的 `BaseStrategy` 子类，
>    **跳过 `_` 开头文件与 `disabled/` 子目录**；启动时还会**自动剔除**"文件已不存在的旧条目"）；
> 2. 另有 **11 个已归档**、不参与选股：底部趋势拐点、趋势加速拐点、涨停横盘、强势洗盘弱转强、趋势起点、W底、
>    金叉未绿、低位TD9、**低波趋势**、**恐慌反包**（以上 10 个在 `strategy/disabled/`）
>    ＋ 碗口反弹（`_bowl_rebound_disabled.py`，下划线前缀不被扫描）；
>    如需启用 ⇒ 移回 `strategy/`（并在 `strategy_params.yaml` / `strategy_weights.json` 补登记）；
> 3. `config/strategy_order.yaml` 中仍列有 `MTopStrategy` / `MultiDeathCrossStrategy` / `MA20MA60Strategy` 等
>    **已不存在的策略** ⇒ 属**历史遗留**，实际执行以注册表为准。

| # | 策略名称 | 核心逻辑 | 适用场景 |
|----|---------|--------|--------|
| 1 | **金三角策略** | 均线金三角形态（多头排列共振） | 趋势启动 |
| 2 | **涨停回马枪策略** | 涨停后回调再次启动 | 短期强势 |
| 3 | **启明星策略** | 三根K线底部反转形态 | 底部反转 |
| 4 | **多金叉共振** | 均线/KDJ/MACD金叉共振 | 多头共振 |
| 5 | **多方炮策略** | 两阳夹一阴K线组合 | 短期反弹 |
| 6 | **阻力位突破策略** | 股价突破关键阻力位 | 突破选股 |
| 7 | **仙人指路策略** | 长上影线突破形态 | 突破选股 |
| 8 | **龙头策略** | 强势领涨股识别 | 题材/主线 |
| 9 | **主升低吸策略** | 主升浪中的回调低吸 | 趋势回踩 |
| 10 | **次新腰斩策略** | 次新股大幅回撤后的反弹 | 超跌反弹 |
| 11 | **超跌反弹** | 短期超跌后的修复反弹 | 反弹博弈 |
| 12 | **2560战法** | 基于特定K线形态的选股策略 | 形态突破 |
| 13 | **低位企稳策略**（`low_stabilize`） | ★ 新增：**低动量** ∧（**低位九转** ∨ **第二个底分型**）∧ **阳线 + 温和放量**（默认放量 ≥20%） | 深跌后首阳抄底 |

> 备注：`低位企稳` 需要**全市场 K 线**做横截面动量排名；全市场数据不可得时**当日不产信号**（缺数据不放行的严格取向）。

## ⏰ 8 种择时策略

> ★ 相对 1.7.1 无新增正式择时策略；另有 **1 个研究对照** `always_buy`（无条件买入，用于隔离"选股 vs 择时"），
> **不在前端下拉中**，只可通过回测参数指定。

| # | 策略名称 | 核心逻辑 | 适用场景 |
|----|---------|--------|--------|
| 1 | **布林带策略** | 基于布林带上下轨判断买卖时机 | 震荡行情 |
| 2 | **RSI策略** | 基于相对强弱指数判断超买超卖 | 短线交易 |
| 3 | **支撑位策略** | 基于支撑位和压力位判断买卖 | 波段操作 |
| 4 | **海龟策略** | 基于ATR的突破和仓位管理 | 趋势交易 |
| 5 | **低位海龟**（`low_turtle`） | 海龟系，**去掉 MA20 过滤** | 更早入场 |
| 6 | **海龟plus**（`turtle_plus`） | 海龟系，**只做第二买点** | 趋势确认后加仓 |
| 7 | **趋势回调缩量策略**（`uptrend_pullback`） | 上升趋势中**回调且缩量**时介入 | 趋势回踩 |
| 8 | **顺势宝**（`macd_bollinger`） | 买 2 种（稳健启动 / 强势突破）＋ 加仓 1 种（=买②口径，数量按**海龟递减** `1/(已加仓+2)`）＋ 卖出 1 种（**最低价 < 中轨 且 MACD 转绿** ⇒ 全清） | 趋势跟随 |

### 策略参数配置

可以前端功能调整策略参数。每个策略都有独立的参数配置，支持在线修改。

### 交易闸门与卖出参数配置

回测配置页（`🔧 回测配置`）可直接调整，**回测与实盘共用同一份** `config/backtest_engine_config.yaml`：

- **仓位上限**：`enable_index_position_cap`；规则1（`25 < ADX < 45` + 连续 ≥2 天 + 门槛日递增 + dir↑ + ret60/MA10）、
  规则2（`ADX < 18` + 收盘 > MA20）、**规则3（`25 ≤ ADX < 45` + ADX↓ + 指数↑ + 收盘 < MA60，只做阶段底部）**，
  三条各自可关；求值顺序 **规则1 → 规则2 → 规则3**（命中即返回），其余情形（含 `ADX ≥ 45`）一律 0%；
  持仓 ≥ 上限即停开新仓（**加仓不受限**）；
- **个股 ADX**：入场区间、是否要求站上均线（首仓/加仓各自）；
- **高位九转**：`enable_high_td9_filter`、`high_td9_threshold`（默认 8）；
- **板块拥挤度**：停买线（默认 96）/ 卖出线（默认 99），填 **0 = 关闭**；
- **止损 / 移动止损**：固定止损读 `stop_loss`（负百分数，前端「止损比例」直接生效）；
  `enable_trailing_stop` 三态**总开关**（未显式设置 / 开启 / 关闭）；回撤比例（默认 8%）、
  模式（`fixed` / `adx_scaled`）、放宽档倍数（1.5 ⇒ 8%→12%）；
  **固定与移动同时生效，任一触发即卖，取更紧（更高）的一条**；
- **卖出与持有**：止盈、持有天数、持仓过期收益阈值、加仓标的止损（默认关）、亏损冷却。

## 🛠️ 技术栈

- ★ **Python 3.10+** - 核心语言（"3.8+" 与代码不符，见「环境要求」说明）
- **akshare** - A股实时/历史数据获取（另有 Tushare / 东财 / 腾讯作为降级通道）
- **pandas/numpy** - 数据处理与技术指标计算
- **matplotlib** - K线图生成
- **Flask** - Web管理界面
- **SQLite** - 数据存储（WAL 模式，启动自动建表/补列）

## 📁 项目结构

```
├── main.py                      # 主程序入口
├── web_server.py                # Web服务器
├── stock_analyzer/              # 股票分析器模块
│   ├── data_fetcher.py          # 数据获取
│   ├── technical_analyzer.py    # 技术分析
│   ├── fundamental_analyzer.py  # 基本面分析
│   ├── sector_analyzer.py       # 行业分析
│   ├── fund_flow_analyzer.py    # 资金流分析
│   ├── event_analyzer.py        # 事件分析
│   └── report_generator.py      # 报告生成
├── strategy/                    # 策略模块（★ 2026-11-29：13 个生效 / 11 个归档）
│   ├── base_strategy.py         # 策略基类
│   ├── strategy_registry.py     # 策略注册表（扫描顶层 *.py，剔除已下线条目）
│   ├── golden_triangle_strategy.py      # 金三角策略
│   ├── limit_up_pullback_strategy.py    # 涨停回马枪策略
│   ├── morning_star.py          # 启明星策略
│   ├── multi_golden_cross.py    # 多金叉共振
│   ├── multi_party_cannon.py    # 多方炮策略
│   ├── resistance_breakout.py   # 阻力位突破策略
│   ├── immortal_guidance_strategy.py    # 仙人指路策略
│   ├── leader_strategy.py       # 龙头策略
│   ├── main_uptrend_dip_buy_strategy.py # 主升低吸策略
│   ├── new_stock_drawdown_strategy.py   # 次新腰斩策略
│   ├── oversold_rebound_strategy.py     # 超跌反弹
│   ├── strategy_2560_selection.py       # 2560战法
│   ├── low_stabilize_strategy.py        # ★ 低位企稳（新增）
│   ├── parallel_strategy_executor.py    # 并行策略执行器
│   ├── pattern_config.py / pattern_library.py / pattern_matcher.py  # 形态库
│   ├── _bowl_rebound_disabled.py        # 碗口反弹（下划线前缀 ⇒ 不注册）
│   └── disabled/                # ★ 已归档策略（不参与选股，共 10 个）
│       ├── low_vol_trend_strategy.py    # 低波趋势（★ 新增归档）
│       ├── panic_reversal_strategy.py   # 恐慌反包（★ 新增归档）
│       ├── bottom_trend_inflection.py   # 底部趋势拐点
│       ├── trend_acceleration_inflection.py  # 趋势加速拐点
│       ├── limit_up_sideways_strategy.py     # 涨停横盘
│       ├── strong_wash_weak_to_strong.py     # 强势洗盘弱转强
│       ├── trend_start_strategy.py      # 趋势起点
│       ├── w_bottom_strategy.py         # W底
│       ├── golden_cross_not_green.py    # 金叉未绿
│       └── low_td9_strategy.py          # 低位TD9
├── trading/                     # 交易、闸门、回测与评分模块
│   ├── backtest_engine.py       # 回测引擎（闸门链 + 卖出规则族 + 参数快照）
│   ├── regime_backtest_engine.py  # 自适应（市场状态路由）回测
│   ├── regime_router.py         # 市场状态路由（复用大盘 ADX 三档，无状态机）
│   ├── index_adx_filter.py      # 大盘档位 / 当日仓位上限 / 板块拥挤度停买与卖出
│   ├── stock_adx_filter.py      # 个股 ADX 闸门
│   ├── td9_filter.py            # ★ 高位九转买入闸门
│   ├── trailing_stop.py         # ★ 移动止损（基础档 / 放宽档）
│   ├── add_stop_rule.py         # ★ 加仓标的专属止损
│   ├── market_breadth_filter.py # ★ 市场广度仓位上限（研究，默认关）
│   ├── pool_ranker.py           # ★ 买入池排序（added_asc / added_desc / mid_score）
│   ├── buy_filter.py            # K 线买入前置过滤（含双向 ±4%）
│   ├── always_buy_timing.py     # ★ 研究对照：无条件买入（不在前端下拉）
│   ├── timing_strategies.py     # 择时策略工厂
│   ├── backtest_dao.py / backtest_batch_queue.py  # 回测数据访问 / 批量队列
│   ├── routes.py                # API路由
│   ├── khunter_*.py             # 狩猎场（API / DAO / 处理 / 支撑位 / 买点）
│   ├── stock_score_*.py         # 五维评分
│   ├── strategy_execution_plan.py  # 策略执行计划
│   ├── strategy_runner.py       # 策略运行器 / 实盘调度（与回测同口径）
│   ├── ptrade/khunter_auto_trade.py  # PTrade 实盘下单
│   └── macd_bollinger_strategy.py  # 顺势宝策略
├── utils/                       # 工具模块
│   ├── akshare_fetcher.py       # AKShare数据获取
│   ├── trade_date_utils.py      # 交易日历（权威源 / K线兜底 / 完整性校验）
│   ├── sector_crowding.py       # ★ 板块拥挤度（ret20 超额 + 前 500 日分位）
│   ├── market_index_adx.py      # 大盘指数 ADX（多指数 / 区间补齐）
│   ├── stock_adx.py             # 个股 ADX（回填 / 日更重算 / 缺口判据单一事实源）
│   ├── adx_readiness.py         # ★ ADX/拥挤度就绪保障（初始化 / 日更第14步 / 启动体检）
│   ├── adx_selfcheck.py         # ★ ADX 自检（日更与 CLI 共用同一实现，防两套口径）
│   ├── td_sequential.py         # 九转（唯一实现）
│   ├── schema_migrations.py     # 启动自愈迁移（幂等 / 备份 / 审计）
│   ├── backtest_config_store.py # 回测配置读写（yaml 为源）
│   ├── backtest_data_gate.py    # 回测数据闸门（7 项校验）
│   ├── backtest_param_overview.py  # ★ 参数总览（生效值 + 来源）
│   ├── backtest_mode.py         # 回测模式/预设与持有天数唯一解析口
│   ├── market_temperature.py    # 市场温度（四维降级链）
│   ├── kline_chart.py / technical.py / csv_manager.py
│   ├── log_config.py            # 日志配置与自动清理
│   ├── risk_manager.py / risk_controller.py / var_calculator.py / risk_config_loader.py
│   └── ...
├── config/                      # 配置文件
│   ├── config.yaml              # 主配置（**仓库内为脱敏版**，本机凭据版不得提交）
│   ├── config.yaml.template     # 配置模板
│   ├── backtest_engine_config.yaml  # 回测/实盘共用的闸门与卖出参数（yaml 为源）
│   ├── regime_router.yaml       # 市场状态路由参数
│   ├── strategy_params.yaml     # 策略参数
│   ├── strategy_order.yaml      # 策略顺序（含历史遗留项，执行以注册表为准）
│   ├── strategy_weights.json    # 策略权重
│   ├── strategy_kelly_config.yaml / support_methods.yaml / pool_removal_config.yaml
│   ├── risk_config.yaml         # 风险配置
│   └── ...
├── tools/                       # 运维与研究脚本
│   ├── backfill_index_adx.py    # 指数 ADX 回填
│   ├── manual_check_adx.py      # ADX 自检（覆盖率/接线/yaml↔DB 一致性）
│   ├── run_adx_ab.py            # ADX A/B 对比
│   ├── backfill_backtest_metrics.py  # 回测指标回填
│   └── exit_param_walkforward.py  # ★ 出场参数 walk-forward 防过拟合校验
├── web/                         # Web前端
│   ├── templates/               # HTML模板
│   └── static/                  # 静态资源（资源版本号 ?v=57）
├── data/                        # 数据库脚本
│   ├── DataSql.sql              # 数据库结构脚本
│   └── InitData.sql             # 初始化数据脚本
└── doc/                         # 文档
```

## ⚙️ 配置说明

### 配置文件

- **主配置文件** (`config/config.yaml`) - 系统级配置，包括数据获取、定时流水线、飞书通知、PTrade 目录
  （⚠️ **仓库内为脱敏版**；本机填入真实凭据的版本**不要提交**）
- **回测/实盘参数** (`config/backtest_engine_config.yaml`) - 闸门、仓位上限、止损止盈、池排序、成交口径
  （**yaml 为唯一真源**，改完按 mtime 自动失效缓存，不必重启）
- **市场状态路由** (`config/regime_router.yaml`) - 自适应回测的方向口径与确认天数
- **策略参数配置** (`config/strategy_params.yaml`) - 各策略的参数配置
- **策略顺序/权重** (`config/strategy_order.yaml` / `config/strategy_weights.json`) - 执行顺序与五维评分权重
- **风险与配套配置** - `risk_config.yaml`、`strategy_kelly_config.yaml`、`support_methods.yaml`、`pool_removal_config.yaml`

详细配置说明请参考各配置文件中的注释。

### 实盘反馈文件（PTrade）口径

- **目录**：`config/config.yaml → ptrade.feedback_dir`（如 `D:/ptrade/input`），文件为
  `Fund_YYYYMMDD.csv` / `Hold_YYYYMMDD.csv`（GBK 编码，Fund+Hold 必须同时存在）；
- **命名有两种**：某个时点**之前**导出 ⇒ 文件名为**当日**；过了那个时点（盘后）⇒ 文件名为**下一交易日**
  （例：12-10 17:15 导出 `Fund_20261211.csv`，内容仍是 12-10 收盘）；
- **解析规则**：按「**归属日期** = `min(文件名日期, mtime 日期)`」挑选，同一天多份取 **mtime 最新**；
  对 PTrade 目录**只读**（不改名、不删除，避免与它持续导出抢文件）；
- **早盘**：未收盘时工作日已是**前一交易日**（`get_working_date`），直接命中它的归属文件；
  **归属日期晚于工作日的一律不用**（禁前视）；
- **找不到归属当日的完整文件** ⇒ 面板提示「PTrade 反馈数据未就绪」、策略同步终止，**不静默用旧数据**。

## 🔄 智能数据更新

系统采用智能更新策略：

1. **3点前** - 不更新，使用本地已有数据
2. **3点后** - 检查每只股票是否有当天数据
3. **100%有当天数据** - 跳过更新，直接使用
4. **否则** - 执行增量更新

这样既能保证数据的及时性，又能避免不必要的网络请求。为保证数据完整准确，建议16：00后执行更新。

### 日更流水线要点（收盘后）

- **个股 ADX** 紧跟 K 线更新之后重算（`update.stock_adx`）；
- 【第 12 步】 **大盘指数 ADX**：默认指数 + 科创50 + 创业板指，按上次更新日 `fill_from` **连续补齐断洞**，单指数失败不影响其它；
- 【第 13 步】 **板块拥挤度**：必须排在大盘 ADX 之后（纯读库计算），新增 `ret20 / crowding / crowding_pct / crowding_pct_n` 四列；
- **市场温度**：四个维度各有降级通道（本地 K 线 / 东财 / 腾讯），单个接口故障不再整环节停摆；
- **交易日历**：akshare 权威源（近 3 年、6h 缓存）→ Tushare → 本地缓存；缓存原子写、只增不减、拒绝空写、损坏隔离；
  在线权威不可用时自动用本机 `stock_kline` 并集兜底修复。

### 回测数据闸门（离线可复现）

- 回测进程内**禁止一切在线调用**；开跑前逐项校验 `交易日历 / 资金流 / 基本面 / 公告 / 个股 ADX / 大盘 ADX` 并写入数据指纹；
- 资金流默认**不校验**；`pool_entry_mode=direct` 时自动跳过评分类维度；`strict` 默认 true，缺失即**终止**而非静默跑；
- 缺数据时会明确提示"缺的是哪一项、缺到哪天"，并对"缺的正是今天"给出"改终点 / 等收盘"两条出路。

## 🔧 扩展新策略

### 创建新策略

1. 在 `strategy/` 目录创建新文件，继承 `BaseStrategy`（**文件名不要以 `_` 开头**，否则不会被扫描注册）
2. 实现 `calculate_indicators()` 和 `select_stocks()` 方法
3. 在 `config/strategy_params.yaml` 添加参数，并在 `config/strategy_name_mapping.yaml` / `utils/strategy_name_mapper.py` 登记中文名
   （否则回测按中文名解析会找不到；建议同时补 `strategy_weights.json` 与 `strategy_kelly_config.yaml`）
4. 系统启动时自动识别并执行；若要下线策略，移入 `strategy/disabled/` 即可（启动时会自动剔除残留注册项）

示例：
```python
from strategy.base_strategy import BaseStrategy

class MyStrategy(BaseStrategy):
    def __init__(self, params=None):
        super().__init__("我的策略", params)
    
    def calculate_indicators(self, df):
        # 计算指标
        return df
    
    def select_stocks(self, df, stock_name=''):
        # 选股逻辑
        return signals
```

## ⚠️ 免责声明
1. **本项目仅供学习和研究使用**，不构成任何投资建议。
2. **筛选结果仅为技术指标计算结果**，不代表对任何股票的推荐或预测。
3. **过往表现不代表未来收益**，股市有风险，投资需谨慎。
4. **使用者应基于独立判断进行投资决策**，因使用本项目产生的任何投资损失，作者不承担任何责任。
5. **本项目按“原样”提供**，不附带任何明示或暗示的保证，包括但不限于适销性、特定用途适用性的保证。

📄 License
本项目基于 MIT 许可证开源，详见 LICENSE 文件。
特别致谢原项目 a-share-quant-selector 的作者 Dzy-HW-XD，本项目在其优秀的基础架构上扩展开发。

🙏 致谢
感谢以下开源项目：

a-share-quant-selector - 原项目基础架构

akshare - A股数据获取库

pandas - 数据处理库

Flask - Web框架

GitHub: https://github.com/ling-0729/khunter

## 📫 联系与交流

如需获取项目更新、技术文档详细介绍、和作者深度交流，请访问飞书文档：

👉 [KHunter - 项目与技术交流入口](https://my.feishu.cn/wiki/NSOrwyfRNi6OhVkRiNucoL30nAh?from=from_copylink)