# -*- coding: utf-8 -*-
"""回测基础参数 **单一存储层** ✓（yaml 为源 ✓，DB 为**兼容镜像** ✗，2026-09-27）

## 背景 ✗✓（用户 2026-09-27 建议 ✓）

用户建议"**去掉 DB 表存储、都改为 yaml** ✓ + 前端可配置" ✓。方向对 ✓，但**不能直接删表** ✗：

| 风险 ✗ | 说明 |
|---|---|
| **12 个模块在读它** ✗ | `strategy_runner` ✓ / `pipeline_orchestrator` ✓ / `routes.py` ✓ / `khunter_buy_point_judge` ✓ / `khunter_support_calculator` ✓ / `khunter_data_processor` ✓ / `web_server` ✓ / `backtest_dao` ✓ / `db_initializer` ✓ … |
| yaml **无事务** ✗ | 多进程/多线程同时写会**互相覆盖** ✗（DB 有事务 ✓）|
| yaml **无权限/审计** ✗ | DB 那套 `created_at` 等元信息会丢 ✗ |
| **注释会被毁** ✗✓ | 朴素 `yaml.safe_dump` 会把 `backtest_engine_config.yaml` 里**大量注释清空** ✗（该文件注释很密 ✓）|

## 三步走 ✓（**可回滚** ✓，每步都能停 ✓）

| 步 | 内容 | 状态 |
|---|---|---|
| **① yaml 为源 + DB 镜像** ✓ | 读写都走 yaml ✓；同时**镜像回 DB** ✗ ⇒ 老读取方**不受影响** ✓✓ | ✅ **本模块** ✓ |
| ② 停写 DB ✓ | 各读取方切到本 store ✓；镜像可关（`mirror_db=False` ✓）| 待办 ✗ |
| ③ 删表 ✓ | 确认**无任何**读取方 ✓ 后走迁移删 ✓（**在此之前绝不删** ✗✓）| 待办 ✗ |

## 关键实现点 ✗✓

1. **保注释** ✓：只**替换 `backtest:` 块内各键的"值"** ✓（逐行正则 ✓），**不重写整个文件** ✗
   —— 该 yaml 的注释是**设计文档级**的 ✓，不能被 `safe_dump` 冲掉 ✗✓。
2. **原子写** ✓：先写临时文件 ✓ → `os.replace` ✓（避免半截文件 ✗）。
3. **DB 兼容回退** ✓：yaml 缺键时回落到 DB ✓（平滑升级 ✓）；DB 不可用也不报错 ✓。
"""
import logging
import os
import re
import tempfile
from pathlib import Path
from typing import Dict, Optional, Tuple

logger = logging.getLogger(__name__)

#: 目标 yaml ✓（与引擎/实盘**同一份** ✓）
YAML_PATH = Path(__file__).resolve().parents[1] / 'config' / 'backtest_engine_config.yaml'
#: 目标节 ✓（`backtest:` ✓）
YAML_SECTION = 'backtest'

#: 本节管辖的键 ✓（= 前端"回测配置"页 ✓ + 引擎读取的那些 ✓；**DB 也有这些列** ✓）
SECTION_KEYS: Tuple[str, ...] = (
    'score_threshold', 'hold_period', 'stop_loss', 'take_profit',
    'initial_capital', 'max_daily_buys',
)
# ★★【2026-11-12 用户口径 ✓】**`buy_amount` 已整体退出配置面** ✗→✓
#   用户原话 ✓："**buy_amount 已经不需要**" ✓
#   ⇒ 从 `SECTION_KEYS` 移除 ✓ ⇒ 不再参与 yaml↔DB 镜像/一致性校验 ✓
#     （原先那个"yaml=30000 vs DB=100000"的红用例因此自然消失 ✓）；
#     前端从未有过它的控件 ✓（原本登记在测试的 `FRONTEND_HIDDEN` 里，现已删 ✓）。
#   ⚠️ **零行为变化** ✗✓：引擎里“加仓信号数为 0 时的数量兜底”仍读
#     `config.get('buy_amount', 100000)` ✓（取不到就 100000 ✓ = 原代码默认 ✓）；
#     DB 列 `backtest_config.buy_amount` 与历史快照**保留不动** ✗✓（只读不留 ✗）。

#: **仅 yaml 有**的键 ✓（DB 无对应列 ✗ ⇒ **不镜像 DB** ✗）：
#: 模式 ✓ / 三个开关 ✓ —— 写在 `backtest:` 节里 ✓ ⇒ 用户"**看一个块就够**" ✓✓
#: ⚠️ 默认是**注释掉**的 ✗✓（否则"显式单键"会盖掉**模式预设** ✗ ⇒ 切模式失效 ✗）；
#:    写值时**自动取消注释** ✓，写 `None` ⇒ **自动还原为注释** ✓（= 跟随模式预设 ✓）。
EXTRA_KEYS: Tuple[str, ...] = (
    'backtest_mode', 'enable_stock_adx_filter',
    'enable_add_open_rise_check', 'pool_entry_mode',
    # ★【2026-11-30 修复 ✓】**移动止损总开关** ✗→✓
    #   此前该键**不在 ALL_KEYS** ✗ ⇒ 前端保存会被 `save()` **静默过滤** ✗，
    #   也没有控件 ⇒ 回测/实盘恒取默认 `True`（关不掉移动止损）✗✓。
    #   ⚠️ 只在 yaml 有（DB 无对应列 ✓ ⇒ 不镜像 ✓）。
    'enable_trailing_stop',
    # ★【2026-09-28 用户口径 ✓】**个股入场口径与区间阈值** ✗→✓
    #   动机 ✗✓（用户问"上限/下限在哪儿配置"✓）：此前**不在白名单** ✗ ⇒
    #   前端"回测配置"页存这 4 个键会被 `save()` **静默过滤** ✗（只能手改 yaml ✓）。
    #   ⚠️ 它们**只在 yaml 有**（DB 无对应列 ✓ ⇒ 不镜像 ✓，同上面 4 键 ✓）。
    'adx_entry_range',     # ★ **[下限, 上限]** ✓（默认 [21, 30] ✓，**开区间** ✓）
    'adx_dir_mode',        # 方向口径 ✓（默认 two_day ✓）
    # ★★【2026-09-30 用户要求 ✓】**个股放行新增「`close(T-1) > MA20`」** ✗→✓ ★★
    #   用户原话 ✓："**个股放行过滤增加 t-1(close) > ma20**" ✓
    #   ⚠️ **只约束首仓** ✗✓（加仓仍只看 `dir=上升` ✓ —— 用户 2026-09-29 定稿 ✓）
    #   ⚠️ 默认 **true** ✓（= 用户要的口径 ✓）；置 `false` = **旧行为** ✓（A/B 对比用 ✓）
    'adx_entry_require_above_ma',
    'adx_entry_ma_period',         # ★ MA 周期 ✓（默认 20 ✓ = 用户原话 `MA20` ✓；2~250 ✓）
    # ★★【2026-10-04 用户要求 ✓】**加仓也判 `close(T-1) > MA20`** ✗→✓（用户答"需要" ✓）★★
    #   ⚠️ **独立于首仓** ✗✓（`adx_entry_require_above_ma` ✓）——
    #     加仓口径你 2026-09-29 定稿过"只看 `dir=上升`" ✓ ⇒ 必须能**各自 A/B / 各自回退** ✓
    'adx_add_require_above_ma',
    # ★【2026-09-28 用户口径 ✓】**大盘（指数）参数** ✓（供「当日仓位上限」用 ✓）
    #   ⚠️ 原「大盘 ADX 硬闸门」**已整体取消** ✗（"由仓位上限总控"✓）
    #     ⇒ `enable_index_adx_filter` / `index_adx_entry_threshold` 两键**已删除** ✗
    'index_adx_code',               # 指数代码 ✓（默认与大盘路由同指数 ✓）
    'index_adx_dir_mode',           # 大盘方向口径 ✓（默认回落 `adx_dir_mode` ✓）
    # ★【2026-09-28 用户口径 ✓】**当日仓位上限** ✓（**仅开新仓** ✓；阈值/比例可配 ✓）
    'enable_index_position_cap',    # 总开关 ✓（默认关 ✗；`adx` 模式预设开 ✓）
    # ★【2026-09-29 用户要求 ✓】**不开新仓当日是否跳过"选股执行"**（**性能开关** ✓，
    #   `true`（默认 ✓）= 直接返回选股结果 0 ✓；`false` = 旧行为（选股/评分照跑、结果置 0 ✓）
    #   ⇒ **A/B 对比用** ✗✓（跳过会让当日本该入池的候选不进池 ✗ ⇒ 次日买入集可能不同 ✓）
    'skip_selection_when_no_new_position',
                                    #   ★【2026-10-08 用户要求 ✓（本轮澄清）】"**当天是第二天 >25 时
                                    #     要求递增** ✓，**后面还是 adx>25 且 dir 上升**" ✓
                                    #   ⇒ **只查门槛日那一步递增** ✗✓（**不是逐日递增** ✗）；
                                    #     N=1 ⇒ 不加该条件（= 单日 >25 即可 ✓，A/B 用 ✓）
                                    #   ⚠️ **只作用于规则1** ✗✓（规则2 ADX<18 不受影响 ✓）
                                    #   ⚠️ 原「规则1 收盘 > MA20」键**已按用户要求删除** ✗✓
                                    #     （同日先加后撤 ✓ ⇒ 白名单/界面/yaml 都不留 ✗）
    # ★★【2026-10-13 用户要求 ✓】**规则2 的连续天数门槛** ✗→✓（镜像规则1 ✓）
    #   用户原话 ✓："**规则2入场也采用类似规则1，增加门槛日限制。**" ✓
    #   ⇒ 判定 = `ADX < index_cap_low_adx`（18 ✓）**连续 ≥N 天** ✓
    #     ∧ **门槛日（第 N 天）须"后一天 > 前一天"** ✓（★ 与规则1 **同向** ✓）
    #     ⇒ 默认 **2** ✓；置 **1** = 旧行为（单日 <18 即放行 ✓，A/B 用 ✓）
    #   ⚠️ **只作用于规则2** ✗✓（规则1 用 `index_cap_high_min_days` ✓）；
    #     范围 1~60 ✓；**必须登记** ✗✓（否则前端保存被 `save()` 静默过滤 ✗，
    #     见上文同一坑 ✓；登记后 `TestExtraKeysAllHaveFrontendControls` 强制"有键必有控件"✓）。
    # ★★【2026-10-09 用户要求 ✓（REQ-2026-011）】**规则1 的方向条件** ✗→✓
    #   用户原话 ✓："3、dir上升或多头" ✓ ＋
    #     "确定就是数据库中的 `trend_direction`（`+DI > −DI`）" ✓
    #   ⇒ `true`（**默认** ✓）= `dir=上升` **或** 多头 ✓；
    #     `false` = **只认 `dir=上升`** ✓（逐字旧行为 ✓，A/B 用 ✓）
    #   ⚠️ **只作用于规则1** ✗✓（规则2 / 兜底 / **兜底⇒板块回退** 一律不动 ✓
    #     —— 用户 2026-10-09："不改规则2，也不改兜底回退规则2的条件" ✓）
    # ★★【2026-11-12 用户要求 ✓】**仓位规则 v2.2 各档位仓位前端可设** ✗→✓ ★★
    #   用户原话 ✓："请修改系统前端，可以在前端设置各档位仓位" ✓
    #   · `index_cap_rule_mode`：`legacy`（默认 ✓ = 旧口径零变化 ✓）/ `v22`（四档 + r5 ✓）；
    #   · `index_cap_v22_b1/b2/b3` = 四档分界（默认 **25/35/45** ✓，必须 b1<b2<b3 ✓，
    #     非法 ⇒ 告警并整体回落默认 ✓）；
    #   · `index_cap_v22_r1..r5` = 各档仓位（默认 **1.0 / 0.5 / 0.3 / 0.3 / 0.5** ✓）；
    #     `index_cap_v22_other_ratio` = 其余情形（默认 **0** ⇒ 不允许开仓 ✓）；
    #   · v22 的 MA 周期**复用** `index_cap_ma_period`（默认 20 ✓，不另设键 ✓）。
    #   ⚠️ **必须登记** ✗✓（否则前端保存被 `save()` 静默过滤 ✗，本项目血泪见 :57-59 ✓）；
    #     登记后 `TestExtraKeysAllHaveFrontendControls` 强制"有键必有控件"✓（已同步补 index.html + backtest.js）。
    # ★★【2026-11-12 用户要求 ✓】**v2.2 每档独立配置**（阈值 / 方向 / 均线 / 仓位）★★
    #   每档 5 键 × 5 档 + 其他档比例 = 26 键 ✓：
    #     · `_min` / `_max`：ADX 区间（左闭右开 ✓；空 = 无界 ✓）
    #     · `_dir`：`both_up`（ADX↑∧指数↑）/ `adx_down_index_up`（ADX↓∧指数↑）/ `any`
    #     · `_ma`：`above_ma`（要求收盘>MA）/ `none`
    #     · `_ratio`：该档仓位上限
    #   ⚠️ 必须登记 ✓（否则前端保存被 `save()` 静默过滤 ✗）
    # ★【2026-11-12 ✓】旧规则1(25~45)/旧规则2（高优先）✓
    'index_cap_high_adx',
    'index_cap_high_adx_upper',
    'index_cap_high_ratio',
    'index_cap_high_min_days',
    'index_cap_low_adx',
    'index_cap_low_ratio',
    'index_cap_low_min_days',
    'index_cap_low_require_above_ma',
    'index_cap_ret60_floor',
    'index_cap_ret60_ma_period',
    # ★【2026-11-12 ✓】**三条规则逐条开关**（true=启用 ✓ 默认；false=停用 ✓ 供回测 A/B）
    'index_cap_rule1_enabled',
    'index_cap_rule2_enabled',
    'index_cap_rule3_enabled',
    # ★【2026-11-12 ✓】旧规则1(25~45)/旧规则2（高优先）✓
    'index_cap_v22_r5_min',
    'index_cap_v22_r5_max',
    'index_cap_v22_r5_dir',
    'index_cap_v22_r5_ma',
    'index_cap_v22_r5_ratio',
    'index_cap_v22_r5_pos',
    'index_cap_v22_other_ratio',
    # ★★【2026-09-30 用户要求 ✓】**规则2 的附加条件** ✗→✓ ★★
    #   用户原话 ✓："大盘仓位控制规则：**adx<18 时增加条件，dir 上升，而且 >ma20**" ✓
    #   ① 满足 ⇒ 规则2 的 50% 档 ✓；② 不满足（**收盘 ≤ MA20** ✓ / MA 不足 ✓）⇒ 落**兜底**档 ✓
    #   ⚠️ 默认 **true** ✓（= 用户要的口径 ✓）；置 `false` = **旧行为** ✓（`ADX<18 ∧ 上升` 即 50% ✓）
    #      —— 供 **A/B 对比** ✓
    'index_cap_ma_period',          # ★ MA 周期 ✓（默认 20 ✓ = 用户原话 `MA20` ✓；2~250 ✓）
    # ★★【2026-10-10 用户要求 ✓】**三条「拥挤度应用阈值」搬上前端** ✗→✓ ★★
    #   用户原话 ✓："**板块拥挤度的相关应用阈值作为参数在前端设置。**" ✓
    #   · 两条 ✓（都只作用于**科创板 / 创业板** ✓；其余票不适用 ✓）：
    #       ★【2026-11-12 ✓】原 ① `index_cap_crowding_max_pct`（板块回退放行上限）
    #         已随板块回退**一并删除** ✗✓（现在只剩下面两条「停买 / 卖出」✓）。
    #       ① `board_crowding_stop_buy_pct`（默认 **96** ✓）——
    #          **停买**线 ✓：**> 本值** ⇒ 停止买入该板块标的 ✓（首仓 + 加仓都拦 ✓）；
    #          **缺数据 ⇒ 不停买** ✓（克制 ✓）；
    #       ③ `board_crowding_sell_pct`（默认 **99** ✓）——
    #          **卖出**线 ✓：**> 本值** ⇒ 卖出该板块持仓 ✓；**缺数据 ⇒ 不卖** ✓（克制 ✓）。
    #   · ★ **`0` 是有效值** ✗✓（= **关闭该条** ✓ —— `_fmt_value(0) = '0'` ✓ 会**照写生效** ✓，
    #     不会被当"空值"✗ 滤掉 ✓）；**留空** ⇒ 后端写 `None` ⇒ **还原为注释** ✓ = 走代码默认 ✓✓。
    #   · ⚠️ 沿革 ✗✓：这三键原先**故意不登记** ✓（"yaml 直改"✓，理由见 `index_adx_filter.py` ✓）；
    #     用户本轮要求**前端可设** ⇒ **转为登记** ✓ —— 登记后
    #     `test_backtest_config_store.py::TestExtraKeysAllHaveFrontendControls` ✓
    #     会强制"**有键必有控件**" ✓（已同时补齐：`index.html` 三个控件 ✓ +
    #     `backtest.js` 存/回填 ✓）。
    #   · ⚠️ **DB 无对应列** ✗ ⇒ 只在 yaml ✓（同本元组其它键 ✓ ⇒ `mirror_db` 不涉及 ✓）。
    'board_crowding_stop_buy_pct',
    'board_crowding_sell_pct',
    # ★★【2026-10-08 用户需求 ✓ REQ-2026-008】**买入股票池遍历顺序** ✗→✓ ★★
    #   用户原话 ✓："**是否排序通过回测参数设置，前端可以设置**" ✓
    #   · `added_asc`（默认 = 现状 ✓）/ `added_desc` / `mid_score`（K2 ✓）；
    #   ⚠️ **必须登记** ✗✓ —— 否则前端保存会被 `save()` **静默过滤** ✗
    #     （本项目血泪，见本文件 `:57-59` ✓）；且登记后由
    #     `test_backtest_config_store.py::TestExtraKeysAllHaveFrontendControls` ✓
    #     强制"**有键必有控件**" ✓（忘加控件 ⇒ 当场红 ✓）。
    #   ⚠️ K2 的 5 个**细节键**（`pool_order_min_n` 等 ✓）**故意不登记** ✗✓：
    #     日常不调 ✓；登记 ⇒ 要多 5 个控件 ✗；不登记**不会**被静默过滤 ✗✓
    #     （`save()` 只写**提交的键** ✓，且引擎经 `load_engine_yaml()` **全量读 yaml** ✓）
    #     ⇒ 手改 yaml 照旧生效 ✓。
    'pool_order',
    # ★★【2026-10-09 用户要求 ✓】**移动止损「回撤比例」** ✗→✓
    #   用户原话 ✓："**将移动止损的比例做成参数，可以在前端设置**" ✓
    #   · 含义 ✓：移动止损位 = **持仓期最高价 × (1 − 本比例)** ✓（默认 **8%** ✓）
    #   · ⚠️ **必须登记** ✗✓ —— 否则前端"回测配置"页存本键会被 `save()`
    #     **静默过滤** ✗（本项目血泪 ✓，见本文件 `:57-59` ✓ / `:126-133` ✓）；
    #     登记后由 `test_backtest_config_store.py::TestExtraKeysAllHaveFrontendControls` ✓
    #     强制"**有键必有控件**" ✓（忘加控件 ⇒ 当场红 ✓）。
    #   · ⚠️ 本键**只在 yaml 有**（DB `backtest_config` 无对应列 ✗）⇒ **不镜像 DB** ✗ ✓。
    'trailing_drawdown_pct',
    # ★★【2026-10-12 用户要求 ✓】**移动止损「两档」3 键** ✗→✓ ★★
    #   用户原话 ✓："**现有三档，建议简化为 2 档**" ✓
    #     ＋ "**基础移动止损和放宽移动止损，分两种档**" ✓
    #     ＋（**当日第二次修正** ✓）"**不需要 adx<20 的缓冲，只要不满足 adx>25，
    #       dir=上升 ∨ 多头（+DI > −DI ✓）就收紧**" ✓
    #   · `trailing_mode` ✓：`fixed`（**默认** ✓ = 现状 ✓，零行为变化 ✓）
    #     / `adx_scaled`（**基础**档 ×1.0 ✓ ＋ 强趋势时【放宽】档 ✓）；
    #   · `trailing_adx_k_wide` ✓：**放宽**档倍数 ✓（默认 **1.5** ⇒ 8% → 12% ✓）；
    #     ⚠️ **基础档没有键** ✗✓（固定 ×1.0 = 现状 ✓）—— 这是"简化为 2 档"的一半 ✓；
    #   · `trailing_adx_wide_hold_bull` ✓：**保持【放宽】的方向口径** ✓
    #     （`true`（默认 ✓）= `dir=上升` **∨ 多头**（`+DI > −DI` ✓）；
    #      `false` ⇒ **只认 `dir=上升`** ✓ = 逐字旧行为 ✓，供 A/B ✓）；
    #     ⚠️ **进入端不受它影响** ✗✓（仍只认 `dir=上升` ✓ ⇒ 进严出宽 ✓）。
    #   · ⚠️⚠️ **旧键 `trailing_adx_wide_exit_adx`（缓冲带下沿 20 ✓）已整体删除** ✗✓
    #     【2026-10-12 用户要求 ✓】："**不需要 adx<20 的缓冲，只要不满足 adx>25，
    #     dir=上升 ∨ 多头（+DI > −DI ✓）就收紧**" ✓
    #     ⇒ 保持门槛 = **进入阈值本身** ✓（`index_cap_high_adx` ✓，**不重复设阈值** ✓，
    #       上沿 = 下沿 ✓）⇒ 该键从 白名单／yaml／前端控件／判定 **一处不留** ✗
    #       （与"去除 >ma20"那次同纪律 ✓：不留半开档 ✗）。
    #   · ⚠️ **必须登记** ✗✓ —— 否则前端保存被 `save()` **静默过滤** ✗
    #     （见上文 `:156-163` 同一坑 ✓）；登记后
    #     `TestExtraKeysAllHaveFrontendControls` 会强制"**有键必有控件**"✓。
    #   · ⚠️ 只在 yaml 有（DB `backtest_config` 无对应列 ✗）⇒ **不镜像 DB** ✗ ✓。
    'trailing_mode',
    'trailing_adx_k_wide',
    'trailing_adx_wide_hold_bull',
    # ★★【2026-10-10 用户要求 ✓】**加仓标的止损的 3 键：已从白名单「注销」** ✗→✓ ★★
    #   用户原话 ✓："**前端去除加仓标的止损的相关设置，默认为否，不启用**" ✓
    #   · 原文案（2026-10-09 ✓）是**登记**这 3 键 ✓，理由 = "不登记 ⇒ 前端保存被静默过滤"✗；
    #     但**登记的另一面**是 `TestExtraKeysAllHaveFrontendControls` 强制
    #     "**有键必有控件**"✗（忘加控件 ⇒ 当场红 ✓✓）。
    #   · 既然用户要求**前端不再有设置项** ✗ ⇒ 两个前提同时消失 ✓ ⇒ **正确动作 = 注销** ✓：
    #       ✔ 穷尽校验按 `EXTRA_KEYS` 参数化 ✓ ⇒ 注销后自动收敛 ✓（不会红 ✓）；
    #       ✔ 引擎读这些键**不经本白名单** ✗✓ —— 它走 `merge_backtest_defaults()`
    #         ⇒ **全量读 `backtest_engine_config.yaml`** ✓ ⇒ 手改 yaml **照旧生效** ✓✓；
    #       ✔ `save()` 只写**提交的键** ✓ ⇒ 无控件即无提交 ✓ ⇒ 不会再把它们写回 yaml ✓。
    #   ⚠️ **若将来又要在面板上配置** ✗ ⇒ 把 3 个键加回本元组 **并** 加控件 ✓
    #     （约 3 处：`index.html` ✓ + `backtest.js` 存/回填 ✓）✓；默认值见
    #     `trading/add_stop_rule.DEFAULT_ENABLE_ADD_STOP` ✓（现为 **False** ✓）。
)

#: 允许出现在**节外（顶层 ✓ 缩进 0）**的键 ✓（`backtest_mode` 顶部那个 ✓）
TOP_KEYS: Tuple[str, ...] = ('backtest_mode',)

#: 本 store 管辖的全部键 ✓
ALL_KEYS: Tuple[str, ...] = SECTION_KEYS + EXTRA_KEYS


def _read_text() -> str:
    try:
        return YAML_PATH.read_text(encoding='utf-8')
    except Exception as e:
        logger.error(f'读取 {YAML_PATH} 失败 ✗: {e}')
        return ''


def _block_span(text: str, section: str = YAML_SECTION) -> Optional[Tuple[int, int]]:
    """定位 `section:` 块的**行号范围** ✓（`[start, end)` ✓；找不到 ⇒ None ✓）"""
    lines = text.splitlines(keepends=True)
    start = None
    pat = re.compile(r'^%s:\s*(#.*)?$' % re.escape(section))
    for i, ln in enumerate(lines):
        if pat.match(ln):
            start = i
            continue
        if start is not None:
            # 块结束 ✓：遇到"顶格且非注释"的新键，或文件结束 ✓
            if ln.strip() and not ln.startswith((' ', '\t', '#')):
                return start, i
    if start is not None:
        return start, len(lines)
    return None


def load_yaml_section() -> Dict:
    """读 yaml `backtest:` 节 ✓（缺失/异常 ⇒ 空字典 ✓）"""
    text = _read_text()
    span = _block_span(text)
    if not span:
        return {}
    import yaml
    lines = text.splitlines(keepends=True)
    block = ''.join(lines[span[0]:span[1]])
    try:
        data = yaml.safe_load(block) or {}
        sec = data.get(YAML_SECTION) or {}
        return {k: v for k, v in sec.items() if k in ALL_KEYS}
    except Exception as e:
        logger.error(f'解析 `{YAML_SECTION}:` 节失败 ✗: {e}')
        return {}


def load_db_config() -> Dict:
    """**兼容回退** ✗✓：读 DB `backtest_config` ✓（无库/无行 ⇒ 空 ✓，不抛 ✓）"""
    try:
        import sqlite3
        db = Path(__file__).resolve().parents[1] / 'data' / 'stock_selection.db'
        if not db.exists():
            return {}
        conn = sqlite3.connect(str(db))
        cols = [r[1] for r in conn.execute('PRAGMA table_info(backtest_config)')]
        row = conn.execute('SELECT * FROM backtest_config LIMIT 1').fetchone()
        if not row:
            return {}
        d = dict(zip(cols, row))
        return {k: d[k] for k in SECTION_KEYS if k in d and d[k] is not None}
    except Exception as e:
        logger.debug(f'读 DB 回测配置失败（按空处理 ✓）: {e}')
        return {}


def load(prefer: str = 'yaml', db_fallback: bool = True) -> Dict:
    """**读回测基础参数** ✓（默认：yaml 为源 ✓，缺键回落 DB ✓）

    Returns:
        dict ✓ —— ⚠️ **不只 `SECTION_KEYS`** ✗✓：`load_yaml_section()` 按 **`ALL_KEYS`**
          过滤 ✓ ⇒ **`EXTRA_KEYS`（yaml-only 的那些 ✓，含 `index_cap_*` /
          `board_crowding_*` ✓）也在这里** ✓ —— 前端"回测配置"页的回填正是靠它 ✓
          （`trading/routes.py::get_backtest_configs` ✓ 用它覆盖 DB 值 ✓）。
          键缺失 = "**两边都没有**" ✓（≠ 值为空 ✗）。
    """
    out: Dict = {}
    if db_fallback:
        out.update(load_db_config())
    if prefer == 'yaml':
        out.update(load_yaml_section())          # yaml 覆盖 DB ✓（yaml 为源 ✓）
    return out


def source_map() -> Dict[str, str]:
    """每个键的**来源** ✓（`yaml` / `db` / `-` ✓）—— 前端可据此显示"值从哪来" ✓"""
    y, d = load_yaml_section(), load_db_config()
    return {k: ('yaml' if k in y else 'db' if k in d else '-') for k in SECTION_KEYS}


def _fmt_value(val) -> Optional[str]:
    """值 → yaml token ✓（`None` ⇒ **None** ✓ = 表示"还原为注释 / 跟随模式预设" ✓）"""
    if val is None:
        return None
    if isinstance(val, bool):
        return 'true' if val else 'false'
    if isinstance(val, str):
        return '"%s"' % val
    return str(val)


def _update_block(text: str, values: Dict) -> Tuple[str, list]:
    """**只改"值"** ✓（**保留全部注释** ✗✓），并支持"**注释 ⇄ 取消注释**" ✓

    · 写入具体值 ⇒ 若该行是**注释**（`# key: …` ✓）⇒ **自动取消注释** ✓✓
    · 写入 `None` ⇒ 若该行是**生效行** ⇒ **自动还原为注释** ✓✓（= "跟随 `backtest_mode` 预设" ✓）
    · **行尾注释**一律原样保留 ✓
    · 值没变时**不报告 changed** ✓（避免"假改动" ✓）

    Returns: (新文本, **真正改动**的键列表 ✓)
    """
    lines = text.splitlines(keepends=True)
    changed = []
    span = _block_span(text)
    if not span:
        logger.error(f'yaml 中找不到 `{YAML_SECTION}:` 节 ✗（未写入 ✓）')
        return text, []

    # ① `backtest:` 节内（**缩进** ✓）
    for i in range(span[0] + 1, span[1]):
        m = re.match(r'^(\s+)([A-Za-z_][A-Za-z0-9_]*)(\s*:\s*)(.*)$', lines[i])
        if m:
            key = m.group(2)
            if key not in values or key not in ALL_KEYS:
                continue
            token = _fmt_value(values[key])
            if token is None:
                if lines[i].lstrip().startswith('#'):
                    continue                              # 已是注释 ⇒ 无需动 ✓
                _eol = '\n' if lines[i].endswith('\n') else ''
                lines[i] = (f'{m.group(1)}# {key}: '
                            f'# （跟随 `backtest_mode` 预设 ✓）{_eol}')
                changed.append(key)
                continue
            rest = m.group(4)
            cm = re.search(r'\s+#', rest)
            comment = rest[cm.start():] if cm else ''
            eol = '\n' if lines[i].endswith('\n') else ''    # ⚠️ **必须保留行尾换行** ✗✓
            new_line = f'{m.group(1)}{key}{m.group(3)}{token}{comment}{eol}'
            if new_line != lines[i]:
                lines[i] = new_line
                changed.append(key)
            continue
        # 被**注释掉**的键 ✓ ⇒ 要写值就**取消注释** ✓
        cm2 = re.match(r'^(\s*)#\s*([A-Za-z_][A-Za-z0-9_]*)(\s*:\s*)(.*)$', lines[i])
        if cm2:
            key = cm2.group(2)
            if key not in values or key not in ALL_KEYS:
                continue
            token = _fmt_value(values[key])
            if token is None:
                continue                                   # 已是注释 ⇒ 保持 ✓
            _dm = re.search(r'\s+#', cm2.group(4))
            desc = cm2.group(4)[_dm.start():] if _dm else ''
            eol = '\n' if lines[i].endswith('\n') else ''
            new_line = f'{cm2.group(1)}{key}{cm2.group(3)}{token}{desc}{eol}'
            if new_line != lines[i]:
                lines[i] = new_line
                changed.append(key)

    # ② 节外**顶层**键 ✓（仅 `TOP_KEYS` ✓，如 `backtest_mode` ✓）
    for i, ln in enumerate(lines):
        m = re.match(r'^([A-Za-z_][A-Za-z0-9_]*)(\s*:\s*)(.*)$', ln)
        if not m or m.group(1) not in TOP_KEYS:
            continue
        key = m.group(1)
        if key not in values:
            continue
        token = _fmt_value(values[key])
        if token is None:
            continue
        rest = m.group(3)
        cm = re.search(r'\s+#', rest)
        comment = rest[cm.start():] if cm else ''
        # ★★【2026-10-05 修复 ✓】**必须保留行尾换行** ✗→✓ ★★
        #   事故 ✗✓（今日实测 ✓）：本分支**漏了 `eol`** ✗ —— 而 `re.match(..., ln)` 里
        #     `.` **不匹配换行**且 `$` 落在换行前 ✗ ⇒ `m.group(3)`（连同 `comment`）
        #     **永远不含 `\n`** ✗✓ ⇒ 写出的 `new_line` **没有换行** ✗
        #     ⇒ 下一次保存时**把下面一行粘上来** ✗ ⇒ 每保存一次粘一行 ✗✓✓
        #     ⇒ 实测把 `backtest_mode:` 后面的**整段注释**逐次粘成一行 ✗，
        #       最后连 `backtest:` 行也被吞进注释 ✗ ⇒ **整份 YAML 解析失败** ✗
        #       ⇒ 批量回测两个任务全 failed ✗（报错坐标 24,1 / 25,3 ✓）。
        #   ⚠️ 为什么只有顶层键中招 ✗✓：缩进分支（`_update_block` ①）**本来就有 `eol`** ✓
        #     ⇒ **只有 `backtest_mode` 这一个顶层键会粘行** ✗✓（与被粘位置完全吻合 ✓）。
        eol = '\n' if lines[i].endswith('\n') else ''    # ⚠️ **必须保留行尾换行** ✗✓
        new_line = f'{key}{m.group(2)}{token}{comment}{eol}'
        if new_line != lines[i]:
            lines[i] = new_line
            changed.append(key)

    return ''.join(lines), changed


def save(values: Dict, mirror_db: bool = True) -> Dict:
    """**写回测基础参数** ✓：**yaml 为主** ✓（保注释 ✓ 原子写 ✓）+ **DB 镜像** ✗（兼容 ✓）

    Args:
        values: 要写入的键值 ✓（只认 `SECTION_KEYS` ✓，其余忽略 ✗）
        mirror_db: 是否同时镜像回 DB ✓（默认 True ✓ —— **旧读取方仍能拿到新值** ✓✓）

    Returns:
        {'changed': [...], 'yaml_ok': bool, 'db_ok': bool, 'source': {...}}
    """
    # ⚠️ **保留 `None`** ✗✓ —— 它是"**还原为注释 / 跟随模式预设**"的信号 ✓（不能滤掉 ✗）
    vals = {k: v for k, v in (values or {}).items() if k in ALL_KEYS}
    res = {'changed': [], 'yaml_ok': False, 'db_ok': False}

    if vals:
        text = _read_text()
        new_text, changed = _update_block(text, vals)
        if changed and new_text != text:
            # ★★【2026-10-05 加固 ✓】**写坏就绝不落盘** ✗→✓（宁可失败，也不写坏配置 ✗✓）★★
            #   事故 ✗✓（今日 ✓）：写入方**吃掉换行** ⇒ 把注释一行行粘上来 ✗ ⇒
            #     最后连 `backtest:` 行都被吞进注释 ✗ ⇒ **整份 YAML 解析失败** ✗
            #     ⇒ `load_engine_yaml()` 返回空 ✗ ⇒ 回测**全失败** ✗（用户侧只看到
            #       "while parsing a block mapping" ✗，与"参数没生效"✗ 两种症状并存 ✗）。
            #   ⇒ 与本项目既有取向一致（同 `utils/backtest_data_gate.py` 的
            #     "**宁可失败，也不产出看起来正常的结果**" ✗✓）：
            #     写盘**前**先 `yaml.safe_load` 校验新文本 ✓ —— **解析不过 ⇒ 直接拒绝写入** ✗
            #     （原文件**一字不动** ✓，并把原因如实报回 ✓），而不是"写进去、事后才发现"✗。
            #   ⚠️ 校验失败时**同时跳过 DB 镜像** ✗✓：否则 yaml（旧值 ✓）与 DB（新值 ✗）
            #     会**静默不一致** ✗ —— 那是最难查的一类问题 ✗✓。
            ok, err = True, ''
            try:
                import yaml as _yaml
                _yaml.safe_load(new_text)
            except Exception as e:                     # noqa: BLE001 —— 任何解析失败都拒写 ✓
                ok, err = False, str(e)
            if not ok:
                res['error'] = (f'新写入的 yaml **无法解析** ✗ ⇒ **已拒绝写入**（原文件未改 ✓）：'
                                f'{err}')
                logger.error(f'【回测参数】写入前 YAML 校验失败 ✗ ⇒ **拒绝落盘**（原文件未改 ✓）：'
                             f'{err}\n  ⚠️ 这不是你的操作问题 ✓ —— 请把本条日志反馈给开发者 ✗✓'
                             f'（历史上"吃掉换行 ⇒ 粘行 ⇒ `backtest:` 被吞"✗ 正是这一类 ✗）。')
                return res                             # ★ 早退：不写文件、不镜像 DB ✓
            try:
                fd, tmp = tempfile.mkstemp(dir=str(YAML_PATH.parent),
                                           prefix='.btcfg-', suffix='.tmp')
                with os.fdopen(fd, 'w', encoding='utf-8') as f:
                    f.write(new_text)
                os.replace(tmp, YAML_PATH)            # **原子替换** ✓
                res['yaml_ok'] = True
                res['changed'] = changed
                try:                                    # 让共享缓存失效 ✓
                    from utils.backtest_mode import clear_engine_yaml_cache
                    clear_engine_yaml_cache()
                except Exception:
                    pass
                logger.info(f'回测参数已写入 yaml ✓ `{YAML_SECTION}:` 节：{changed} ✓（注释保留 ✓）')
            except Exception as e:
                logger.error(f'写入 yaml 失败 ✗: {e}（未改动原文件 ✓）')
        else:
            res['yaml_ok'] = True                       # 无变化也算成功 ✓

    if mirror_db:
        # ⚠️ **只镜像 DB 有的列** ✗✓（`backtest_mode` 等 4 键 DB 没有 ✗ ⇒ 不能镜像 ✗）
        #   `None`（= 还原信号 ✗）也**不镜像** ✗（避免把 DB 列写成 NULL ✗）
        res['db_ok'] = _mirror_to_db({k: v for k, v in vals.items()
                                      if k in SECTION_KEYS and v is not None})
    res['source'] = source_map()
    return res


def _mirror_to_db(values: Dict) -> bool:
    """把值**镜像**回 DB `backtest_config` ✓（失败只告警 ✗，不影响 yaml 主存储 ✓）"""
    if not values:
        return True
    try:
        import sqlite3
        db = Path(__file__).resolve().parents[1] / 'data' / 'stock_selection.db'
        conn = sqlite3.connect(str(db))
        cols = [r[1] for r in conn.execute('PRAGMA table_info(backtest_config)')]
        if not conn.execute('SELECT 1 FROM backtest_config LIMIT 1').fetchone():
            conn.execute(
                'INSERT INTO backtest_config (config_name, %s) VALUES (?, %s)'
                % (', '.join(values), ', '.join('?' * len(values))),
                ['默认配置'] + list(values.values()))
        else:
            sets = ', '.join(f'{k}=?' for k in values)
            conn.execute(f'UPDATE backtest_config SET {sets}', list(values.values()))
        conn.commit()
        logger.info(f'回测参数已**镜像**回 DB ✓（{list(values)} ✓）—— 旧的 DB 读取方不受影响 ✓')
        return True
    except Exception as e:
        logger.warning(f'镜像回 DB 失败 ✗（yaml 已写入 ✓，不影响主存储 ✓）: {e}')
        return False
