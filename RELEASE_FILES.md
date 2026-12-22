# 发布文件清单

> **当前版本：1.10.0（2026-12-22）** ｜ 详细变更见 [`RELEASE_NOTES.md`](RELEASE_NOTES.md) ｜ 项目说明见 [`README.md`](README.md)

## 需要发布的文件和目录

### 核心目录
- `config/` - 配置文件目录（仓库内均为**脱敏版**）
- `data/` - 数据库脚本目录
- `scheduler/` - 定时流水线 / 飞书通知与指令
- `stock_analyzer/` - 股票分析器模块
- `strategy/` - 策略实现目录（**13 个生效** + `disabled/` 10 个归档）
- `tools/` - 运维与研究脚本（ADX 回填 / 自检 / A/B / walk-forward 校验）
- `trading/` - 交易、闸门、回测与评分代码目录
- `utils/` - 工具类目录
- `web/` - 前端文件目录

### 根目录文件
- `README.md` - 项目说明文件
- `RELEASE_NOTES.md` - 版本发布说明
- `RELEASE_FILES.md` - 发布文件清单（本文件）
- `LICENSE` - 许可证文件
- `CODE_OF_CONDUCT.md` - 行为准则
- `CONTRIBUTING.md` - 贡献指南
- `SECURITY.md` - 安全说明
- `requirements.txt` - 依赖文件
- `main.py` - 主脚本
- `web_server.py` - Web服务器脚本
- `start.bat` - 启动脚本

### 配置文件（均在版本管理中）
- ★ `config/config.yaml` - **主配置（仓库内为脱敏版）**
  - 历史：2026-09-13 起飞书推送/指令配置已从入库版本移除 ⇒ **远端不含任何敏感信息**
  - ⚠️ **本机版本含真实飞书 `app_id` / `app_secret` / `chat_id`** ⇒ **严禁提交**
    （提交前必须还原为脱敏版；历史上 `.gitignore` 相关注释已更新为该口径）
- `config/config.yaml.template` - 配置模板（结构对齐，脱敏）
- ★ `config/backtest_engine_config.yaml` - **回测/实盘共用的闸门与卖出参数（yaml 为唯一真源）**
  - 含：`backtest_mode`、七态判定参数与七态仓位上限（`regime7_*`）、个股七态闸门、高位九转、拥挤度停买/卖出、
    多萌芽档止盈/固定止损/移动回撤、加仓止损、持仓过期、池排序（`pool_*`）、成交与滑点、交易日历校验
  - 已核查：**不含**密钥/凭据、**不含**本机绝对路径；运行时按 mtime 失效缓存 ⇒ 改完不必重启
- ★ `config/regime7_stop_config.json` - 七态五档分组止损止盈（非默认四档 12 键：多加强 / 震荡 / 明确·空 / 多减弱；
  不含密钥；档位键留空 ⇒ 继承多萌芽档；不改数据库）
- `config/regime_router.yaml` - 市场状态路由参数（七态档位 ⇒ 选股 / 择时 / 仓位系数 / 买入执行方式）
- `config/strategy_params.yaml` - 策略参数（含「低位企稳策略」节；仍留 12 个已归档策略的参数块，属历史遗留）
- `config/strategy_order.yaml` - 策略顺序（含历史遗留项，实际执行以注册表为准）
- `config/strategy_weights.json` - 五维评分权重（含已归档策略残留条目）
- `config/strategy_name_mapping.yaml` - 策略中文名映射（含 `LowStabilizeStrategy: 低位企稳策略`）
- `config/strategy_kelly_config.yaml` - 凯利公式配置（含低位企稳）
- `config/support_methods.yaml` - 支撑位计算方法（含低位企稳 / 低位九转）
- `config/pool_removal_config.yaml` - 股票池移除配置（`fund_flow_rules` 默认关闭）
- `config/risk_config.yaml` - 风险控制配置（含 `market_index_adx` 指数与周期）
- `config/database.yaml` / `config/data_sources.json` - 数据库与数据源配置
- `config/data_source_gaps.yaml` / `config/continuous_temp_risk.yaml` - 数据缺口与连续风险配置
- ⚠️ `config/tushare_config.json`、`config/87659999*.json` 等 - **本地凭据，严禁入库**

### 数据库脚本
- `data/DataSql.sql` - 数据库结构脚本（★ 1.8.0：`market_index_adx` 新增 4 列，见下）
- `data/InitData.sql` - 初始化数据脚本（本次无变更）

### 策略文件
- `strategy/*.py` - 全部策略实现（★ 1.8.0：**13 个生效**）
  - ★ 新增：`strategy/low_stabilize_strategy.py`（低位企稳策略）
- `strategy/disabled/*.py` - **10 个归档策略**（不参与选股）
  - ★ 新增归档：`low_vol_trend_strategy.py`（低波趋势）、`panic_reversal_strategy.py`（恐慌反包）
- `strategy/_bowl_rebound_disabled.py` - 碗口反弹（下划线前缀 ⇒ 不被扫描注册）

### 股票分析器文件
- `stock_analyzer/*.py` - 所有股票分析器模块
  - `data_fetcher.py` / `technical_analyzer.py` / `fundamental_analyzer.py`
  - `sector_analyzer.py` / `fund_flow_analyzer.py` / `event_analyzer.py` / `report_generator.py`

### 交易相关文件（★ 1.8.0 新增；★ 1.10.0 以 `regime7_stop_policy.py` 替换 `trailing_stop.py`）
- ★ `trading/td9_filter.py` - 高位九转买入闸门（顶部九转 ≥8，或 3 日内出现完整 9 转 ⇒ 拒买）
- ★ `trading/regime7_stop_policy.py` - 七态五档分组止损止盈（多萌芽/多加强分开；每档止盈/固定止损/移动回撤，回测与实盘共用）
- ★ `trading/add_stop_rule.py` - 加仓标的专属止损（默认关）
- ★ `trading/market_breadth_filter.py` - 市场广度仓位上限（研究项，默认关，仅接回测）
- ★ `trading/pool_ranker.py` - 买入池排序（`added_asc` / `added_desc` / `mid_score`）
- ★ `trading/always_buy_timing.py` - 研究对照：无条件买入（不在前端下拉）
- `trading/backtest_engine.py` - 回测引擎（闸门链 / 卖出规则族 / 参数快照）
- `trading/regime_backtest_engine.py` / `trading/regime_router.py` - 自适应回测 / 七态档位路由（选股 / 择时 / 仓位系数 / 买入执行方式）
- `trading/index_adx_filter.py` - 大盘七态档位 / 七态仓位上限 / 板块拥挤度停买与卖出
- `trading/stock_adx_filter.py` / `trading/buy_filter.py` - 个股七态闸门（与大盘共用 `regime7_*` 与权限表）/ K 线前置过滤
- `trading/backtest_dao.py` / `trading/backtest_batch_queue.py` - 回测数据访问 / 批量队列
- `trading/routes.py` - API 路由
- `trading/khunter_api.py` / `khunter_dao.py` / `khunter_data_processor.py`
  / `khunter_support_calculator.py` / `khunter_buy_point_judge.py` - 狩猎场
- `trading/stock_score_calculator.py` / `stock_score_dao.py` / `stock_score_api.py` - 五维评分
- `trading/strategy_execution_plan.py` / `trading/strategy_runner.py` - 执行计划 / 策略运行器（实盘）
- `trading/timing_strategies.py` / `trading/macd_bollinger_strategy.py` - 择时工厂 / 顺势宝
- `trading/ptrade/khunter_auto_trade.py` - PTrade 实盘下单（当前价+0.3% 委托、市价卖出、±4% 护栏）
- `trading/low_turtle_strategy.py` / `turtle_strategy.py` / `turtle_plus_strategy.py` - 海龟系

### 工具类文件（★ 1.8.0 新增 2 个；★ 1.10.0 新增 `regime7_state.py`）
- ★ `utils/regime7_state.py` - 市场趋势七态判定状态机（大盘与个股共用唯一实现；纯函数 / 可单测）
- ★ `utils/sector_crowding.py` - 板块拥挤度（ret20 超额 + **T 之前** 500 日分位，无前视）
- ★ `utils/backtest_param_overview.py` - 参数总览（生效值 + 来源 + 未落盘键）
- `utils/trade_date_utils.py` - 交易日历（akshare 权威 / K 线兜底 / 完整性校验）
- `utils/market_index_adx.py` - 大盘指数 ADX（多指数 / 区间补齐）
- `utils/market_temperature.py` - 市场温度（四维降级链）
- `utils/td_sequential.py` - 九转（唯一实现）
- `utils/schema_migrations.py` - 启动自愈迁移（幂等 / WAL 安全备份 / 审计）
- `utils/backtest_config_store.py` / `backtest_data_gate.py` / `backtest_mode.py` - 回测配置 / 数据闸门 / 模式解析
- `utils/data_collection_service.py` / `index_data_fetcher.py` - 数据采集与指数取数
- `utils/akshare_fetcher.py` / `csv_manager.py` / `technical.py` / `kline_chart.py`
- `utils/log_config.py` - 日志配置与自动清理
- `utils/risk_manager.py` / `risk_controller.py` / `var_calculator.py` / `risk_config_loader.py`

### 运维与研究脚本（`tools/`）
- ★ `tools/exit_param_walkforward.py` - 出场参数 walk-forward 校验（防"只在上行样本调参"落地）
- `tools/backfill_index_adx.py` - 指数 ADX 回填
- `tools/manual_check_adx.py` - ADX 自检（覆盖率 / 预热 / 接线 / yaml↔DB 一致性）
- `tools/run_adx_ab.py` - ADX A/B 对比
- `tools/backfill_backtest_metrics.py` - 回测指标回填
- `tools/setup_feishu_chat.py` - 飞书群初始化辅助

### 前端文件

#### 模板文件
- `web/templates/index.html` - 主页面模板（★ 静态资源版本号统一为 `?v=57`）

#### 静态资源 - CSS
- `web/static/css/style.css` - 主样式表
- `web/static/css/khunter.css` - KHunter 特定样式（含板块拥挤度卡排版）

#### 静态资源 - JavaScript (根级)
- `web/static/js/app.js` - 应用主入口
- `web/static/js/kline_chart.js` - K线图表（含九转标注）
- `web/static/js/data_update.js` - 数据更新
- `web/static/js/init_simple.js` - 简化初始化（7 项维度）
- `web/static/js/trading.js` - 交易功能
- `web/static/js/dashboard_stats.js` - 看板统计（★ 新增板块拥挤度卡渲染）
- `web/static/js/lib/chart.umd.min.js` - Chart.js（本地内置）
- `web/static/js/lib/lightweight-charts.standalone.production.js` - K线图库（本地内置）
- `web/static/js/lib/socket.io.min.js` - Socket.IO（本地内置）

#### 静态资源 - JavaScript 模块 (modules/)
- `navigation.js` / `stocks.js` / `selection.js` / `analysis.js` / `strategies.js`
- `history.js` / `ranking.js` / `utils.js` / `websocket.js` / `khunter.js`
- `backtest.js`（★ 闸门与卖出规则控件接线）/ `backtest-batch.js` / `backtest-executor.js`
- `regime-backtest.js` - 自适应回测（入口默认隐藏）
- `market_temperature.js` / `money_flow.js` / `risk.js` / `favorites.js` / `strategy-runner.js`

#### 静态资源 - 图片
- `web/static/images/logo.svg` - 系统Logo
- `web/static/images/favicon.svg` - 网站图标

#### 本次前端删除
- 「参数总览」展示块（渲染器与加载器一并删除；后端 `param_overview` 字段仍提供）
- 「买入金额」控件、板块回退 3 个控件、加仓止损 3 个控件（后端内核保留，默认关）

## ⚠️ 发布前必须处理（阻断项）

1. ★ **`config/config.yaml` 含真实飞书凭据**（`app_id` / `app_secret` / `chat_id`）：
   该文件已被版本管理（入库内容为脱敏版），本机改动**不得提交**。
   处理：提交前用脱敏版覆盖工作区文件，或 `git checkout -- config/config.yaml`；
   需要新增配置项 ⇒ 改 `config/config.yaml.template` 并同步脱敏内容。
2. ★ 该文件工作区版本的中文注释出现 `?????` **乱码**（编辑编码丢失），还原时一并修复。
3. **未追踪的临时/本地目录**（不得入库）：`_rpt_tmp/`、`config/_backup_research_20261021_*/`、
   `config/095c73f4b3bb4f8f.md`、`data/backups/*.json`、`KHunter使用指南.docx`、`config/*.bak`。

## 不需要发布的文件

### 临时文件和目录
- `logs/` - 日志目录（运行时自动创建）
- `__pycache__/` - Python缓存目录
- `*.pyc` - 编译后的Python文件
- `.coverage` - 测试覆盖率文件
- `_rpt_tmp/` - 回测报告临时目录

### 数据库文件
- `data/stock_selection.db` - 本地数据库（运行时自动创建；`-wal` / `-shm` 同属运行产物）
- `data/backups/` - 自动备份产物

### 测试文件
- `test/` - 测试目录
- `test_*.py` - 回归测试脚本
  - ⚠️ **策略性不入库**（`.gitignore` 已写明）：远端**仅保留源码**
  - ⇒ 本项目的**回归测试是"本地资产"**（如 `test_adx_time_point_parity.py` / `test_new_install_completeness.py`
    / `test_permission_skip.py` / `test_notifier_position_cap.py` / `test_market_adx_multi_index.py` 等）
  - ⇒ 同步/克隆后**没有测试**是**预期行为**，不是缺失

### 本地凭据 / 本机配置（**严禁入库**）
- `config/tushare_config.json`、`config/87659999*.json`（已加密/解密副本）
- `config/*.bak`（`regime_router.yaml.bak` / `strategy_params.yaml.bak` 等）

### IDE配置文件
- `.kiro/`、`.vscode/`、`.git/`

### ★ 根目录"一次性脚本 / 分析报告 / 过程文档"（2026-10-07 起**移出版本管理**）
- `优化数据库性能.sql`、`应用数据库优化.py`、`测试数据更新性能.py`、`补充历史K线数据.py`
- 各类性能分析报告、回测数据本地化运维手册、策略代码审查报告
- ⇒ 均为开发过程产物，不属"可运行源码"；历史提交里仍可翻到（彻底抹除需 `git filter-repo`，另行确认）
- ⇒ **升级必做的 ADX 回填与拥挤度回填步骤已内联进 `README.md`**，不留死链

### ★ 可选生产启动入口（2026-10-07 起**移出版本管理**）
- `wsgi.py`（waitress 生产 WSGI 入口）与 `start_prod.bat`（生产启动脚本）—— 非运行必须，
  日常 `start.bat` / `python main.py web` 即可；如需找回：`git checkout 1.7.0 -- wsgi.py start_prod.bat`

### 其他临时文件
- `*.log` / `*.bak` / `*.swp` / `*.tmp` / `*.zip`
- `sync_files.py` / `cleanup_khunter.py`

## 数据结构变更

### 1.10.0
- **无新增表 / 列 / 迁移**；`data/DataSql.sql` 仅更新 `backtest_trade.sell_type` 注释
  （`trailing_stop` 改为按七态五档分组；卖出类型值域不变）。
- 七态判定结果由 `market_index_adx` / 个股 K 线即时回放计算，不落库。

### 1.8.0

| 表 | 变更 | 说明 |
|----|------|------|
| `market_index_adx` | ★ 新增 4 列：`ret20` / `crowding` / `crowding_pct` / `crowding_pct_n` | 本指数 20 日涨幅% / 拥挤度（板块 − 全A，pp）/ **T 之前** 500 交易日平均秩分位（0~100）/ 参与分位样本数；基准行 `000985.CSI` 的 `crowding` 留 NULL |
| `backtest_trade` | `sell_type` 值域扩展 | 新增 `add_stop` / `board_crowding` / `no_new_high` / `position_expire`（文档已同步） |
| `schema_migration_log` | 迁移审计表 | 无论是否迁移都会建表；记录动作、前后行数、备份路径、耗时 |

- 新装库走 `data/DataSql.sql`；老库由 `utils/schema_migrations.py` 启动时**自动补列**（逐列判缺 / 幂等 /
  只在真需要迁移时**备份一次**；备份为 SQLite 官方口径 + 三级降级，WAL 模式安全）。

## 发布检查清单

### 升级/新装必做
- [x] 重启一次（自动建表/补列，含迁移前备份与审计）
- [x] 初始化页勾全 **7 项**（基础数据 / 历史行情 / 交易日历 / 资金流 / 基本面 / 公告 / **大盘指数 ADX**）
- [x] 个股 ADX 回填 `stock_adx.backfill_all(...)`
- [x] 指数 ADX 回填 `python tools/backfill_index_adx.py --indexes 399006.SZ,000688.SH ...`
- [x] 板块拥挤度回填（与 ADX 同批自动完成，或等日更【第 13 步】）
- [x] 自检 `python tools/manual_check_adx.py`

### 前端功能验证
- [x] 页面导航菜单正常工作（自适应回测入口按设计隐藏）
- [x] 所有 JavaScript 模块正确加载（资源版本 `?v=57`）
- [x] 首页板块拥挤度卡显示正常（取不到显示 `—`，不编数）
- [x] 回测配置页新增控件可保存并回填（七态判定参数 / 七态仓位上限 / 五档止盈止损 / 池排序 / 规则开关 / 拥挤度阈值）
- [x] 高级参数区"拥挤度阈值填 0 即关闭"生效
- [x] 所有 API 端点可访问（含 `/api/sector-crowding/latest`）

### 后端功能验证
- [x] 数据库初始化脚本完整（含 `market_index_adx` 4 个新列）
- [x] 所有 Python 依赖已列出
- [x] 策略实现完整（★ **13 个选股策略**；10 个归档在 `strategy/disabled/`）
- [x] 择时策略完整（8 个正式 + 1 个研究对照 `always_buy`）
- [x] 闸门链与卖出规则族齐全（七态仓位上限 / 个股七态闸门 / 九转 / 拥挤度 / 七态五档止损 / 加仓止损 / 持仓过期 / 明确·空强制清仓）
- [x] 回测数据闸门 7 项校验与 strict 行为正常
- [x] 实盘（PTrade）委托价、市价卖出、±4% 护栏、成交确认逻辑正常

### 文档完整性
- [x] README.md 版本头（1.10.0）、七态体系说明、策略清单（13/8+1）、项目结构、升级步骤已同步
- [x] RELEASE_NOTES.md 新增 1.10.0 段（含七态规则 / 权限 / 五档止损 / 兼容性影响）
- [x] RELEASE_FILES.md 新增文件、数据结构变更、凭据红线已同步
- [x] 策略说明书已核实：`strategy/spec/` 共 18 篇（覆盖部分生效策略与已归档策略），
      ⚠️ **「低位企稳策略」说明书尚未编写**（本次新增策略，列为后续待补，不影响运行）
- [x] `data/DataSql.sql` 的 `sell_type` 值域注释已同步到实际落库值（take_profit / stop_loss / trailing_stop /
      add_stop / board_crowding / position_expire / no_new_high / strategy_sell / strategy_reduce / manual）

## 发布版本信息

**发布日期**: 2026-12-22
**版本**: **1.10.0**（上一版 1.9.0 / 2026-12-11，历史版本见 `RELEASE_NOTES.md`）
**状态**: 生产就绪（⚠️ 运行环境要求 **Python 3.10+**，见 README「环境要求」）

### 版本更新内容

#### 市场趋势七态（本次核心）
- **七态判定**（`utils/regime7_state.py` ▲）：大盘 `000985.CSI` 与个股共用唯一状态机；
  震荡 / 明确·多·萌芽 / 明确·多·趋势加强 / 明确·多·趋势减弱 / 明确·空·萌芽 / 明确·空·趋势加强 / 明确·空·趋势减弱；
- **交易权限**（2026-12-18 口径）：仅明确·多·萌芽 / 明确·多·趋势加强允许开新仓与加仓；
  震荡、多趋势减弱、任一明确·空态一律禁止；任一明确·空态 ⇒ 立即强制清仓（大盘与个股同口径）；
- **七态仓位上限**：`regime7_cap_*` 逐档配置（替换旧 v2.2 规则1/2/3）；加仓不受仓位上限控制；
- **个股七态闸门**：与大盘共用 `regime7_*` 判定参数与权限表；个股「震荡」排除；个股明确·空立即清仓；
- **七态五档分组止损止盈**（`trading/regime7_stop_policy.py` ▲）：多萌芽（默认）/ 多加强 / 震荡 / 明确·空 / 多减弱；
  每档止盈 + 固定止损 + 移动回撤；非默认四档 12 键存 `config/regime7_stop_config.json`（不改数据库）；
  移动触发阈值固定 5%；固定与移动同时生效取更紧；旧宽档规则 `trailing_stop.py` 已删除；
- **自适应路由与实盘同步**：`regime_router.py` 按七态档位判档；回测 / 实盘 / PTrade 自动下单 / 前端配置页全链路同步。

#### 新增 / 删除文件
- ▲ 新增 `utils/regime7_state.py`、`trading/regime7_stop_policy.py`、`config/regime7_stop_config.json`
- ✗ 删除 `trading/trailing_stop.py`（功能并入七态五档分组）

#### 兼容性影响
- 仓位上限 / 个股买入闸门口径变更 ⇒ 历史回测结果不可直接与 1.9.0 及更早对比（需重跑基线）；
- 旧配置键 `index_cap_*` / 旧个股 ADX 入场键 / `trailing_mode` / `trailing_adx_k_wide` 不再生效；
- 无需数据库迁移；`config/regime7_stop_config.json` 为用户本地分档参数，部署时请保留或在前端重设。

#### 历史版本（1.9.0 / 1.8.0）
- 详见 `RELEASE_NOTES.md` 对应章节；1.9.0 的 PTrade 反馈文件口径 / 跨年冷却 / 止损可配仍保留。
