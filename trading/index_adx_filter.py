# -*- coding: utf-8 -*-
"""**大盘（指数）ADX 闸门** ✓ —— **只在「首仓」买入前**检查 ✗→✓（2026-09-28 用户要求 ✓）

用户口径 ✓（2026-09-28 原文 ✓）：

> 处理买入（**首次买入，不含加仓** ✗）前，增加检查：**大盘条件（ADX>25 且 dir 上升）**
> 25 作为参数，**可以设置** ✓。

## 唯一规则：**当日仓位上限** ✓（首仓；2026-09-28 用户**最终口径** ✓）

> ⚠️ **原「大盘 ADX 硬闸门」（`ADX>25 ∧ dir上升` 才许开首仓）已整体取消** ✗
> （用户 2026-09-28 ✓："**这个规则取消，由仓位上限总控**" ✓）——
> 其职责已由下表「**其他 ⇒ 0%**」档承担 ✓，且**更贴合用户规则** ✓
> （`ADX<18 ∧ 上升` 现在**允许**开仓、只是限 50% ✓ —— 硬闸门在时它被整段挡死 ✗）。

| 档 ✓ | 条件 ✓ | 上限 ✓ |
|---|---|---|
| 规则1 ✓ | `ADX > 25` ∧ ★**连续 ≥2 天** ✓ ∧ ★**门槛日（= 第 2 天）必须"后一天 > 前一天"** ✓ ∧ ★**方向 = `dir=上升` 或 `多头`（`+DI > −DI`）** ✓ | **100%** ✓ |
| 规则2 ✓ | `ADX < 18` ∧ `dir=上升` ∧ ★**指数收盘 > MA20** ✓ | **50%** ✓ |
| 其他 ✓ | `18≤ADX≤25` ✗ / ★**方向不满足** ✗（规则1 处 = `dir≠上升` **或 非多头** ✗；其余处 = `dir≠上升` ✗）/ ★**ADX>25 但未连续 ≥2 天（或门槛日未递增）** ✗ / ★**ADX<18 但收盘 ≤ MA20** ✗ / 缺数据 ✗ | **0% ⇒ 不允许开仓** ✓ |

★ **规则1 的「收盘 > MA20」已按用户要求去除** ✓（2026-10-08 ✓，同日**先加后撤** ✗→✓）：
用户原话 ✓："**去除 >ma20，但是增加 至少连续≥2天 而且 后一天>前一天 而且 dir上升**" ✓
⇒ **规则1 不判均线** ✓（连"开关 / 配置键 / 界面控件"都**一并删除** ✗✓ —— 不留僵尸配置 ✗）；
⚠️ 规则2 的「收盘 > MA20」是**另一码事** ✓ **原样保留** ✓（`index_cap_low_require_above_ma` ✓）。

★ **规则1 的「连续 ≥2 天」+「逐日递增」附加条件** ✓（2026-10-08 用户要求 ✓）：
用户原话 ✓："**判定大盘仓位控制时，大盘 adx 应该满足 adx>25 至少 2 天，而且 dir 上升**" ✓。
· 口径 ✓：**含判定那根在内、往前连续** > 25 **且多头**（`+DI>−DI`）的天数 ≥ **2** ✓（`_above_stats_at(require_bull=True)` ✓）；
· ★ **门槛日要求递增** ✓（用户原话 ✓："**当天是第二天 >25 时要求递增** ✓"；**不是逐日递增** ✗）：
  · **门槛日** = 判定日恰好是"连续 >25 的**第 N 天**"（`high_streak == 门槛` ✓）
    ⇒ 必须 `adx(判定那根) > adx(前一根)` ✓（**只查这一步** ✓）；
  · **越过门槛之后**（第 N+1 天起 ✓）⇒ **只看 `ADX>25` ∧ `dir 上升` ∧ `多头`** ✗✓
    （⚠️ **不要求每天递增** ✗ —— 用户本轮明确澄清 ✓）；
  · ⚠️ 为什么它**不是恒真** ✗✓：`dir` 由 ADX 连续两日同向推出 ✓ **且拐点后沿用前一日** ✗
    ⇒ `dir=上升` 时**当天仍可能在跌** ✗（实测真库 **56 天** ✓）；
· ★ **为什么故意这么严** ✓（2026-10-08 用户口径 ✓）："**就按这个规则，避免小反弹追高被套**" ✓
  —— ⇒ **两类都不放行** ✗✓：① **单日脉冲**（只 1 天 >25 ✗）；
  ② **跌两天之后的单日大反弹** ✗（`26 > 25.3` 但 `25.3 < 25.4` ⇒ 不构成"两日同向" ⇒ `dir` **沿用下降** ✓）。
  实例 ✓（用户逐日复核过的串 ✓`23, 24, 25.5, 25.4, 25.3, 26, 27` ✓）：
  **前 6 天全 0%** ✓、**第 7 天（27）才 100%** ✓
  （守卫 ✓：`test_index_adx_gate.py::TestRule1MinDaysAndStep::test_连跌两日后单日大反弹也不放行` ✓）。
· 取数 ✓：与判档**同一根、同一状态机** ✓（共用 `_index_of` + `_series` ✓ ⇒ **不可能**出现
  "ADX 按 T-1 判 ✓ 但连击数按另一根数 ✗"的口径分裂 ✓）；
· ⚠️ 只加在**规则1** ✗✓（规则2 `ADX<18` **不受影响** ✓ —— 与 09-30 那次"只加在规则2"同取向 ✓）；
· ⚠️ **不足** ⇒ 落**兜底**档 ✓（`rule_id='other'` ✓ ⇒ 默认 0% ⇒ **不允许开新仓** ✓，
  与"缺数据 ⇒ 不允许开仓"**同保守取向** ✓）⇒ 板块回退判"是否放行"也**同步变严** ✓；
· 可关 ✓（`index_cap_high_min_days: 1` ⇒ **旧行为**：单日 >25 即 100% ✓，供 A/B 对比 ✓）。

★★ **规则1 的「方向 = 上升 ∧ 多头」** ✓（2026-11-03 用户要求 ✓ → **收紧** ✗）：
用户原话 ✓："**请将规则1增加 ∧ (+DI > −DI)，门槛也加上**" ✓。
· ⇒ 规则1 方向 ✓ = **`dir=上升` ∧ `+DI > −DI`** ✓（**两者同时满足** ✓）；
· ★ **"多头"的口径** ✓：数据库 `trend_direction`（`+DI > −DI`）✓ ⇒ `is_bull_di()` ✓
  （与 `utils/market_index_adx.py::_direction` **同源** ✓：`> ⇒ 多头` / `< ⇒ 空头` / `== ⇒ 缠绕` ✓）；
· ★ **"门槛也加上"** ✓：连击统计走 `_above_stats_at(..., require_bull=True)` ✓
  ⇒ **连续 >25 只累计「同时 `+DI>−DI`」的交易日** ✓（遇非多头日 ⇒ 连击中断 ✓）；
  门槛日仍要求 `ADX` 递增 ✓（原口径不变 ✓）；
· ⚠️⚠️ **沿革** ✓：2026-10-09 → 2026-11-02 是 **`dir=上升` 或 `多头`** ✗ ⇒
  10 月单边下跌（ADX 23→55、`dir` 天天上升、但 `+DI < −DI`）被判成 **100%** ✗ → 现已收紧 ✓；
· ⚠️ **缺 `+DI`/`−DI`** ⇒ 按**非多头**保守处理 ✓（→ 兜底 ✓，**绝不**抛 ✗）；
  `+DI == −DI`（**缠绕** ✓）⇒ **不算多头** ✗✓；
· ⚠️ 规则2 / 兜底 **一律不动** ✓（规则2 仍只认 `dir=上升` ✓）；
· ⚠️ `index_cap_high_allow_bull` 键**保留** ✗✓ 但**不再做 OR 放宽** ✓
  （true/false **行为一致** ✓，仅为历史配置兼容 ✓）。

★ **规则2 的「收盘 > MA20」附加条件** ✓（2026-09-30 用户要求 ✓）：
用户原话 ✓："大盘仓位控制规则：**adx<18 时增加条件，dir 上升，而且 >ma20**" ✓。
· ⚠️ 沿革 ✓：2026-09-30 时**只加在规则2** ✗ ⇒ 2026-10-08 曾短暂"规则1 也加"✗ ⇒
  **同日即被用户撤回**（"**去除 >ma20**" ✓）⇒ 现在**只有规则2 判 MA** ✓✓；
· 数据源 ✓：`market_index_adx.close` ✓ —— 与 ADX **同一张表** ✓（⇒ 零联网 ✓、无需新增采集 ✓、
  与 ADX 状态**同一 T-1 纪律** ✓ 不可能漂移 ✗）；
· ⚠️ **MA 不足 20 根 ⇒ 保守**（落兜底 ✓，与"缺数据 ⇒ 0%"同取向 ✓）；
· 可关 ✓（`index_cap_low_require_above_ma: false` ⇒ **旧行为** ✓，供 A/B 对比 ✓）。

⇒ **持仓 ≥ 上限 ⇒ 停止开新仓** ✓；**加仓不受限** ✓；
⚠️ 比较符用 **`≥`**（不是 `>` ✓ —— 上限 `0%` 时 `>` 会让**空仓反能开仓** ✗，见常量注释 ✓）。

⚠️ **本规则是"开新仓"的唯一大盘判据** ✓（硬闸门已取消 ✗ ⇒ 不存在两套口径相冲 ✓）。

## 边界（都是用户明确口径 ✓）

- ⚠️ **只对首仓** ✓（**加仓不检查** ✗ —— 加仓由择时策略自身条件把关 ✓）；
- ⚠️ **防前视** ✓：只用到 **T-1 及之前** ✓（与个股闸门同口径 ✓）；
- ⚠️ **数据缺失 / 预热不足** ⇒ **保守拒绝** ✓（与个股闸门一致 ✓），但**必须明确归因** ✓
  （日志能看出是"没数据"✗ 还是"条件不满足"✓ —— 实测踩过"闸门不通过却看不到数值"✗）；
- ⚠️ **阈值/指数/方向口径/开关/各档上限都可配** ✓（见下 ✓）。

## 配置（`config/backtest_engine_config.yaml` ✓，与其它 ADX 参数同一处 ✓）

| 键 ✓ | 默认 ✓ | 说明 ✓ |
|---|---|---|
| `enable_index_position_cap` ✓ | **关** ✗（`adx` 预设 **开** ✓） | ★ **仓位上限总开关** ✓ |
| `index_cap_high_adx` / `index_cap_high_ratio` ✓ | **25** / **100%** ✓ | 规则1 ✓ |
| ★ `index_cap_high_min_days` ✓ | **2** ✓ | 规则1 是否要求 `ADX>25` **连续 ≥N 天且逐日递增** ✓（**1 ⇒ 不加该条件** ✓，A/B 用 ✓；范围 1~60 ✓） |
| `index_cap_high_allow_bull` ✓ | **`true`** ✓ | ⚠️ **2026-11-03 起不再放宽** ✗✓：规则1 恒为 `dir=上升` ∧ `多头`（`+DI>−DI`）✓ ⇒ 本键 true/false **行为一致** ✓（保留仅为历史配置兼容 ✓） |
| `index_cap_low_adx` / `index_cap_low_ratio` ✓ | **18** / **50%** ✓ | 规则2 ✓ |
| ★ `index_cap_low_require_above_ma` ✓ | **开** ✓ | 规则2 是否**加**「收盘 > MA20」✓（关 ⇒ 旧行为 ✓） |
| ★ `index_cap_ma_period` ✓ | **20** ✓ | MA 周期 ✓（2~250 ✓，非法回落 20 ✓） |
| `index_cap_other_ratio` ✓ | **0%** ✓ | ★ 其他情况 ⇒ **不允许开仓** ✓ |
| `index_adx_code` ✓ | `regime_router.yaml` 的 `index_code` ✓ ⇒ `000985.CSI` ✓ | 看哪个指数 ✓ |
| `index_adx_dir_mode` ✓ | 回落 `adx_dir_mode` ✓ ⇒ `two_day` ✓ | 方向口径 ✓ |

⇒ 优先级 ✓ 与全库一致 ✓：请求 `config` ✓ > yaml 顶层 ✓ > yaml `backtest:` 节 ✓ >
`backtest_mode` 预设 ✓ > 默认 ✓（**同一入口** `utils.backtest_mode.effective` ✓）。
"""
import bisect
import logging
import math
import time
from typing import Dict, List, Optional, Tuple

logger = logging.getLogger(__name__)

#: 指数代码兜底 ✓（与 `MarketIndexADX.DEFAULT_INDEX_CODE` ✓ / `regime_router.yaml` 一致 ✓）
DEFAULT_INDEX_CODE = '000985.CSI'
# ★★【2026-09-28 用户口径 ✓】**原「大盘 ADX 硬闸门」已整体取消** ✗✓ ★★
#   用户原话 ✓："上一轮的『大盘 ADX 首仓闸门』（`ADX>25 ∧ dir上升` 才许开首仓）**这个规则取消**，
#   **由仓位上限总控**" ✓。
#   ⇒ 本模块**不再有**：`enable_index_adx_filter` ✓ / `index_adx_entry_threshold` ✓ /
#     `index_adx_entry_gate` ✓ / `format_index_gate_result` ✓ /
#     `describe_index_adx_params` ✓ / `conflict_note` ✓
#     ⇒ **开新仓的唯一大盘判据 = 仓位上限**（`index_position_cap*` ✓）。
#   ⚠️ 职责去向 ✓（**不是简单删掉、而是被覆盖** ✓）：硬闸门当初挡的是"非 `ADX>25 ∧ 上升`"
#     的日子 ✗ ⇒ 该职责现由**仓位上限的「其他 ⇒ 0%」档**承担 ✓；
#     且**更贴合用户规则** ✓：`ADX<18 ∧ 上升` 现在**允许**开仓、只是**限 50%** ✓
#     （硬闸门在时它被整段挡死 ✗ —— 实测 **136 天** ✗，正是取消它的原因 ✓）。

# ★★【2026-09-28 用户**最终口径** ✓】**当日仓位上限** ✓（买入前判定 ✓；**只约束"开新仓"** ✗加仓）★★
#   规则 ✓（用户原文 ✓，**完备无缺档** ✓）：
#     · 大盘 `ADX > 25` **且** `dir 上升` ⇒ 仓位上限 **100%** ✓
#     · 大盘 `ADX < 18` **且** `dir 上升` **且** ★**指数收盘 > MA20** ⇒ 仓位上限 **50%** ✓
#       ★【2026-09-30 用户要求 ✓】附加条件 ✓（用户原话："adx<18 时**增加条件**，
#         dir 上升，而且 **>ma20**" ✓）—— 只加在规则2 ✗✓（规则1 **不受影响** ✓）
#     · **其他情况 ⇒ 仓位上限 0 ⇒ 不允许开仓** ✓（`18≤ADX≤25` ✗ / `dir≠上升` ✗ /
#       ★ `ADX<18` 但**收盘 ≤ MA20** ✗ / 缺数据 ✗）
#     · **持仓 ≥ 上限** ⇒ **停止开新仓** ✓（**可以加仓** ✗✓）
#   ⚠️⚠️ **比较符必须是 `≥`（不是 `>`）** ✗✓（**实测推出的硬约束** ✓）：
#     用户原话是"持仓 > 上限"，但**上限 = 0%** 时 `>` 会让 **空仓（持仓=0）反而能开仓** ✗✗
#     ⇒ 与"其他情况**不允许开仓**"✗ **直接矛盾** ✗。故统一用 `≥`：
#       · 上限 `0%` ✓ ⇒ **一律不开新仓** ✓（含空仓 ✓ —— 这正是"不允许开仓" ✓）；
#       · 上限 `50%` ✓ ⇒ 持仓 `≥ 50%` 即停 ✓；
#       · 上限 `100%` ✓ ⇒ 持仓 `≥ 100%` 才停 ✓。
#   ⚠️ 判定用 **T-1** 状态 ✓（防前视 ✓，与大盘闸门**同一份状态** ✓ `_state_at` ✓）。
DEFAULT_INDEX_POSITION_CAP = False           #: 总开关默认**关** ✗（`adx` 模式预设 **开** ✓）
DEFAULT_CAP_HIGH_ADX = 25.0                  #: 规则1 ✓：ADX **> 25** ✓（严格 ✓）
#: ★★【2026-10-08 用户要求 ✓】**规则1 追加"连续 ≥ N 天"确认** ✗→✓ ★★
#:   用户原话 ✓："**判定大盘仓位控制时，大盘 adx 应该满足 adx>25 至少 2 天，而且 dir 上升**" ✓
#:   · 语义 ✓：判定那根（含）往前**连续** > `index_cap_high_adx` 的天数 ≥ 本值 ✓
#:     （⚠️ **断一天就重新数** ✗ ⇒ "两天断续"**不算** ✓）；
#:   · 置 **1** ⇒ **旧行为** ✓（单日 >25 即 100% ✓ —— 供 A/B 对比 ✓）；
#:   · 范围 1~60 ✓（非法回落 2 ✓，见 `resolve_position_cap_rules` ✓）；
#:   · ⚠️ 只作用于**规则1** ✗✓（规则2 `ADX<18` 不受影响 ✓）。
DEFAULT_CAP_HIGH_MIN_DAYS = 2
#: ★★【2026-10-13 用户要求 ✓】**规则2 的「连续 ≥N 天 + 门槛日」限制**（镜像规则1 ✓）✗→✓ ★★
#:   用户原话 ✓："**规则2入场也采用类似规则1，增加门槛日限制。**" ✓
#:   ⇒ 规则2 判定 = `ADX < index_cap_low_adx` **连续 ≥ `index_cap_low_min_days`（默认 2 ✓）天**
#:     ∧ **门槛日（= 第 N 天）须"后一天 > 前一天"** ✓（★ 与规则1 **同向** ✗✓：
#:     要动能**抬升** ⇒ 不拒"ADX 正从地板抬起"的入场 ✓，只挡"**边跌边刚算达标**"✗）；
#:     ⚠️ **越过门槛日**（`below > N`）⇒ **不再要求递增** ✗✓（与规则1 逐字同构 ✓）。
#:   ⚠️ 置 **1** ⇒ **旧行为**（单日 < 阈值即放行 ✓，供 A/B ✓）—— 与 High 同约定 ✓。
DEFAULT_CAP_LOW_MIN_DAYS = 2
#: ★★【2026-10-09 用户要求 ✓（REQ-2026-011）】**规则1 第三条方向条件放宽** ✗→✓ ★★
#:   用户原话 ✓："我希望**重新定义规则一**的条件：**1、adx>25** ✓；
#:     **2、门槛日需要两天>25且后一天>前一天** ✓；**3、dir上升或多头**" ✓
#:   ⇒ 语义 ✓：规则1 的方向条件 = **`dir=上升` 或 `多头`** ✓
#:     （★ 用户 2026-10-09 追问后明确 ✓："**确定就是数据库中的 `trend_direction`
#:       （`+DI > −DI`）**" ✓ ⇒ 判定见 `is_bull_di` ✓；同源定义
#:       `utils/market_index_adx.py::_direction` ✓）
#:   ⚠️⚠️ **只放宽规则1** ✗✓（**其余一律不动** ✗✓ —— 用户 2026-10-09 原话：
#:     "**不改规则2，也不改兜底回退规则2的条件**" ✓）：
#:       · 规则2（`ADX<18` ✓）仍**只认 `dir=上升`** ✗✓；
#:       · 兜底 ✓ 判据不动 ✓；
#:       · ★ **兜底 ⇒ 板块回退**（`_board_index_cap` ✓）同样**只认 `dir=上升`** ✗✓
#:         （该分支**显式**传 `allow_bull=False` ✓ —— 见该函数注释 ✓）。
#:   ⚠️ 置 **`false`** ⇒ **逐字旧行为** ✓（只认 `dir=上升` ✓）—— 供 **A/B 对比** ✓
#:     （★ 用户 2026-10-09 要求："**留开关，并在前端可以设置**" ✓）。
#:   ★ 影响面实测 ✓（真库 `000985.CSI` ✓ 1637 天 ✓）：规则1 天数 **363 → 478**（**+115** ✓）；
#:     ⚠️ 新增 115 天**全部是 `dir=下降`** ✗、其中 **103 天（90%）判定那根 ADX 仍在跌** ✗
#:     ⇒ 本键是**"放松"** ✓，不是微调 ✗（设计说明书 REQ-2026-011 §3 ✓）。
DEFAULT_CAP_HIGH_ALLOW_BULL = True
#: ★★【2026-10-08 用户要求 ✓】**已去除**：规则1 **不再**要求「指数收盘 > MA20」✗✓ ★★
#:   用户原话 ✓："**去除 >ma20，但是增加 至少连续≥2天 而且 后一天>前一天 而且 dir上升**" ✓
#:   ⇒ 规则1 只判 ADX 侧三条 ✓（连续 ≥N 天 ✓ + 逐日递增 ✓ + dir 上升 ✓）；
#:   ⚠️ 规则2 的「收盘 > MA20」是**另一码事** ✓ 原样保留 ✓（`DEFAULT_CAP_LOW_REQUIRE_ABOVE_MA` ✓）。
#:   ⚠️ 曾短暂存在的 `index_cap_high_require_above_ma` 键**已整体删除** ✗✓
#:     （白名单 / yaml / 界面 / 判定 都不留半开档 ✗ —— 避免"两套口径相冲" ✓）。
DEFAULT_CAP_HIGH_RATIO = 1.0                 #: 规则1 ✓：上限 **100%** ✓
DEFAULT_CAP_LOW_ADX = 18.0                   #: 规则2 ✓：ADX **< 18** ✓（严格 ✓）
DEFAULT_CAP_LOW_RATIO = 0.5                  #: 规则2 ✓：上限 **50%** ✓
#: ★★【2026-09-30 用户要求 ✓】规则2 的**附加条件** ✓：指数**收盘价 > MA20** ✓（默认**开** ✓）
#:   用户原话 ✓："大盘仓位控制规则：**adx<18 时增加条件，dir 上升，而且 >ma20**" ✓
#:   ⚠️ 置 `false` ⇒ **旧行为** ✓（`ADX<18 ∧ dir上升` 即 50% ✓）—— 供 **A/B 对比** ✓
DEFAULT_CAP_LOW_REQUIRE_ABOVE_MA = True
#: ★★【2026-10-07 用户口径 ✓】**大盘档位用「信号日当天收盘」判** ✗→✓ ★★
#:   用户原话 ✓①："实盘模式下，应该根据**当日收盘的 adx** 判定仓位，**现在是 t-1 的**" ✓
#:   用户原话 ✓②（时序定稿 ✓）："**T 日出信号，T+1 实盘时按即时价格成交**，
#:     **和回测一致**，信号的价格只是参考价" ✓
#:   ⇒ 两边**本质是同一条** ✗✓（都是"**用信号日当天收盘**"✓）：
#:     · **回测** ✓：信号日 = **T−1** ✓（`current_date` 是执行日 T ✓，内部取"严格早于 T"= T−1 ✓），
#:       成交 = **T 日开盘价** ✓；
#:     · **实盘** ✓：信号日 = **T** ✓，成交 = **T+1 即时价** ✓。
#:   ⇒ 所以本键的准确语义是"**用信号日当天（而不是它的前一天）**" ✓✓
#:     —— 别再读成"实盘就比回测晚一天用数据"✗（那会以为两套口径不一致 ✗）。
#:   · ⚠️ 默认 **`False`** ✓＝"取信号日的前一根" ⇒ 这是**回测**口径 ✓（回测不注入 ✓ ⇒ 零回归 ✓）；
#:     实盘侧在**未显式**时注入 `True` ✓（见 `strategy_runner` ✓，用 `is_explicit` 判 ✓，不硬覆盖 ✗）；
#:   · 置 `false` ⇒ 实盘**回到"取前一根"** ✓（A/B 对比用 ✓）。
DEFAULT_CAP_USE_SIGNAL_DAY = True

#: ★ MA 周期 ✓（默认 **20** ✓；`>MA20` 是用户原话 ✓）—— 非法（<2 / >250）⇒ 回落 20 ✓
DEFAULT_CAP_MA_PERIOD = 20
DEFAULT_CAP_OTHER_RATIO = 0.0                #: ★ 兜底 ✓ ⇒ **0% = 不允许开仓** ✓（用户口径 ✓）
DEFAULT_CAP_RET60_FLOOR = -0.05              #: ★ 2026-11-03 ✓ 规则1：`ret60 > -5%` ✓
#:   ⚠️ 规则2 的**附加条件不满足**（`ADX<18` 但收盘 ≤ MA20 ✓ / MA 不足 ✓）**也落本档** ✓
#:     —— 与"缺数据 ⇒ 不允许开仓"**同取向** ✓（保守 ✓），且**归因明确** ✓（日志写明是哪一条 ✗✓）
#: ★【2026-09-29 用户要求 ✓】**不开新仓当日是否跳过"选股执行"**（默认 **开** ✓ = 用户现行口径 ✓）
#:   ⚠️ 设 `false` 即**旧行为**（选股/评分照跑、结果置 0 ✓）—— 用于**A/B 对比** ✓
DEFAULT_SKIP_SELECTION_WHEN_BLOCKED = True

#: 全历史状态缓存 ✓（**路径依赖** ✗ ⇒ 逐日回放一次、按日查表 ✓；见 `_series` ✓）
_SERIES_CACHE: Dict[Tuple[str, str], Dict] = {}
#: 表指纹缓存 ✓ + TTL ✓（**实测必需** ✗：指纹本身是一次 DB 往返 ✓ ⇒ 每次判都查
#:   ⇒ 单次 ~5.9ms ✗（实测 2000 次 **11.7s** ✗）⇒ 回测逐日逐票调用会拖成分钟级 ✗✓）。
#:   TTL 30s ⇒ 数据更新（每日采集 ✓）后**最多 30 秒**即自动重建 ✓（实盘安全 ✓）。
_SIG_CACHE: Dict[str, Tuple[float, Tuple]] = {}
_SIG_TTL = 30.0
#: 兜底指数代码缓存 ✓ + TTL ✓（**实测必需** ✗：见 `_yaml_index_code` ✓）
_CODE_CACHE: Dict[str, Tuple[float, str]] = {}
_CODE_TTL = 60.0
#: ★【2026-09-30 用户要求 ✓】指数**收盘价**序列缓存 ✓（**同一张表 `market_index_adx`** ✓
#:   同一**表指纹** ✓ ⇒ 数据一更新自动重建 ✓，与 ADX 状态**永不漂移** ✗✓）—— 供规则2 `>MA20` ✓
_CLOSE_CACHE: Dict[str, Dict] = {}
#: ★【2026-11-12 ✓】指数**收盘价 dir** 逐日表缓存 ✓（v2.2 规则用 ✓；与 `_series` 同指纹 ✓）
_CLOSE_DIR_CACHE: Dict[Tuple, Dict] = {}
_RET_CACHE: Dict = {}
#: ★★【2026-10-09 用户要求 ✓（REQ-2026-011）】指数 **`+DI` / `−DI`** 序列缓存 ✓
#:   （**同一张表 `market_index_adx`** ✓ 同一**表指纹** ✓ ⇒ 与 ADX 状态 / 收盘价**永不漂移** ✗✓）
#:   —— 供**规则1 的「多头」条件** ✓（★ 用户 2026-10-09 明确 ✓："**确定就是数据库中的
#:   `trend_direction`（`+DI > −DI`）**" ✓）。**不联网** ✗（表里已落库 ✓）。
_DI_CACHE: Dict[str, Dict] = {}


def _load_engine_yaml() -> Dict:
    """读 `config/backtest_engine_config.yaml` ✓（**委派共享加载器** ✓ 单一口径 ✓）"""
    from utils.backtest_mode import load_engine_yaml
    return load_engine_yaml()


def _resolve_bool(config: Optional[Dict], key: str, default: bool) -> bool:
    from utils.backtest_mode import effective
    return bool(effective(key, config, _load_engine_yaml(), default))


def _yaml_index_code() -> str:
    """从 `config/regime_router.yaml` **直接读** `index_code` ✓（**带 TTL 缓存** ✓）

    ⚠️ **实测踩到** ✗✓：原先回落时写 `RegimeRouter().index_code` ✗ ⇒ **每次判定都构造
      一个路由器** ✗（读 yaml + 打日志 ⇒ 单次 **~4.6ms** ✗，20000 次 **92.8s** ✗）
      ⇒ 回测（逐日 × 每只候选 ✗）会被拖垮 ✗。改为**直接读 yaml + 缓存** ✓ ⇒ 微秒级 ✓。

    ⚠️ 仍是**同一事实源** ✓（读的就是路由器那份 yaml ✓）⇒ "路由看 A、闸门看 B"✗ 不会发生 ✓。
    """
    now = time.monotonic()
    hit = _CODE_CACHE.get('code')
    if hit and (now - hit[0]) < _CODE_TTL:
        return hit[1]
    code = DEFAULT_INDEX_CODE
    try:
        import yaml
        from pathlib import Path
        p = Path(__file__).resolve().parents[1] / 'config' / 'regime_router.yaml'
        if p.exists():
            cfg = yaml.safe_load(p.read_text(encoding='utf-8')) or {}
            code = str(((cfg.get('regime_router') or {}).get('index_code'))
                       or DEFAULT_INDEX_CODE)
    except Exception as e:
        logger.debug(f'读 `regime_router.yaml` 的 index_code 失败'
                     f'（用 {DEFAULT_INDEX_CODE} ✓）: {e}')
    _CODE_CACHE['code'] = (now, code)
    return code


def resolve_index_adx_code(config: Optional[Dict] = None) -> str:
    """看哪个指数 ✓（默认取 `regime_router.yaml` 的 `index_code` ✓ ⇒ `000985.CSI` ✓）

    ⚠️ 与大盘路由**共用同一指数** ✗✓ —— 否则"路由说明确、闸门看另一个指数"✗ 必然自相矛盾 ✗。
    """
    from utils.backtest_mode import effective
    raw = effective('index_adx_code', config, _load_engine_yaml(), default=None)
    if raw:
        return str(raw).strip()
    return _yaml_index_code()                    # 回落：与大盘路由同一指数 ✓（缓存 ✓）


def resolve_index_adx_dir_mode(config: Optional[Dict] = None) -> str:
    """**大盘方向判定口径** ✓ —— 默认 **`two_day`（2 日同向）** ✓

    用户口径 ✓（2026-11-12）："默认为 2 日" ✓
    取值 ✓：
      · `two_day`（**默认** ✓）：**连续两日同向**才算方向，否则**沿用前一日** ✓
        （= 防来回翻向 ✓；与个股共用同一个状态机 ✓）；
      · `epsilon`：**单日变化超过阈值**才改向 ✓（阈值 `DIRECTION_EPSILON` ✓）。
    ⚠️ 旧行为曾"回落 `adx_dir_mode`"✗ —— 那会让"大盘方向"随**个股**配置漂移 ✗ ✓
      ⇒ 已改为**独立默认 `two_day`** ✓（不配就是 2 日 ✓，不再被个股口径带走 ✓）。
    """
    from utils.backtest_mode import effective
    from utils.stock_adx_state import resolve_dir_mode
    raw = effective('index_adx_dir_mode', config, _load_engine_yaml(), default=None)
    if not raw:
        raw = 'two_day'                             # ★ 默认 2 日同向 ✓
    return resolve_dir_mode(raw)


def _load_rows(index_code: str) -> List[Dict]:
    """读**全历史**指数 ADX ✓（升序 ✓）—— **唯一取数口** ✓（测试可只替换它 ✓）"""
    from trading.market_index_adx_dao import MarketIndexADXDAO
    return MarketIndexADXDAO().query_range('19000101', '29991231', index_code) or []


def _signature(index_code: str, ttl: float = _SIG_TTL) -> Tuple:
    """表**指纹** ✓（`COUNT(*) + MAX(trade_date)` ✓）—— 数据一更新（如每日采集 ✓）
    ⇒ 指纹变化 ⇒ **自动重建缓存** ✓✓（否则实盘整天用旧状态 ✗，实测易踩 ✓）

    ⚠️ **必须带 TTL 缓存** ✗✓（**实测** ✓）：指纹是一次 DB 往返 ✓ ⇒ 若每次判定都查 ✗
      ⇒ 单次 ~5.9ms ✗（2000 次 **11.7s** ✗）⇒ 回测（逐日 × 每只候选 × 上千日 ✗）
      会被拖到**分钟级** ✗。TTL **30s** ✓ ⇒ 既快 ✓ 又能让"当日采集完成"在 30 秒内被感知 ✓。
    """
    now = time.monotonic()
    hit = _SIG_CACHE.get(index_code)
    if hit and (now - hit[0]) < ttl:
        return hit[1]
    try:
        from trading.market_index_adx_dao import MarketIndexADXDAO
        dao = MarketIndexADXDAO()
        row = dao.db.query_one(
            'SELECT COUNT(*) AS c, MAX(trade_date) AS m FROM market_index_adx '
            'WHERE index_code = ?', (index_code,)) or {}
        sig: Tuple = (int(row.get('c') or 0), str(row.get('m') or ''))
    except Exception as e:                       # 指纹取不到 ⇒ 视为"不稳定"⇒ 每次重建 ✓（安全 ✓）
        logger.debug(f'大盘 ADX 表指纹读取失败（退化为不缓存 ✓）: {e}')
        sig = (None, str(e))
    _SIG_CACHE[index_code] = (now, sig)
    return sig


def _series(index_code: str, dir_mode: str) -> Tuple[List[str], Dict]:
    """**全历史逐日状态** ✓ ⇒ `(日期升序表, {日期: AdxState})` ✓（**带指纹缓存** ✓）

    为什么**不能**"每次只回放一小段" ✗✓：`dir`（**两日同向** ✓）与 `band`（**迟滞** ✓）
      都是**路径依赖** ✗ ⇒ 必须从**数据起点**逐日推进 ✓（与个股闸门"完整回放"同口径 ✓）。
      指数表约 1600 行 ✓ ⇒ 单次回放毫秒级 ✓；之后按日**查表 O(1)** ✓（回测逐日逐票调用 ✓ 才够快 ✓）。

    ⚠️ **同一实现** ✗✓：直接调 `utils.stock_adx_state.step` ✓
      ⇒ 与个股闸门 / `RegimeRouter` **同一状态机** ✓（杜绝"两处各写一份"✗）。
    """
    key = (index_code, dir_mode)
    sig = _signature(index_code)
    hit = _SERIES_CACHE.get(key)
    if hit and hit.get('sig') == sig:
        return hit['dates'], hit['states']

    from utils.stock_adx_state import step as _step
    rows = _load_rows(index_code)
    states: Dict = {}
    st = None
    for r in rows:
        d = str(r.get('trade_date') or '').replace('-', '')[:8]
        try:
            a = float(r.get('adx'))
        except (TypeError, ValueError):
            continue
        st = _step(st, a, dir_mode=dir_mode)     # ★ 同一状态机 ✓（含 band 迟滞 ✓ / dir 两日 ✓）
        if len(d) == 8:
            states[d] = st
    dates = sorted(states)
    _SERIES_CACHE[key] = {'sig': sig, 'dates': dates, 'states': states}
    return dates, states


def clear_index_adx_cache() -> None:
    """清缓存 ✓（测试 / 数据更新后手工刷新 ✓）"""
    _SERIES_CACHE.clear()
    _SIG_CACHE.clear()
    _CODE_CACHE.clear()
    _CLOSE_CACHE.clear()                      # ★ 收盘价序列也要清 ✓（2026-09-30 ✓）
    _CLOSE_DIR_CACHE.clear()                  # ★ v2.2 的收盘 dir 表也要清 ✓（2026-11-12 ✓）
    _RET_CACHE.clear()                        # ★ ret60 序列也要清 ✓（2026-11-03 ✓）
    _DI_CACHE.clear()                         # ★ `+DI`/`−DI` 序列也要清 ✓（2026-10-09 ✓）
    _REGIME7_SERIES_CACHE.clear()             # ★ 七态序列缓存同清 ✓（2026-12-15 ✓）


def _index_of(dates: List[str], signal_date: str,
              use_signal_day: bool = False) -> int:
    """★ 定位「**判定所用的那一根**」在 `dates` 里的下标 ✓（`-1` = **无可用根** ✗）

    ★【2026-10-08 抽出 ✓】**唯一取根口径** ✗✓：`_state_at`（判档 ✓）与
      `_streak_above_at`（数「ADX>25 连续几天」✓）**共用本函数** ✗ ⇒ 两处
      **不可能取到不同的根** ✓✓（否则会出现"ADX 按 T-1 判 ✓、连击数却按另一根数 ✗"
      这种最难查的口径分裂 ✗）。

    ⚠️ 语义 ✓（与 2026-10-07 实盘口径一致 ✓）：
      · 默认 ⇒ **严格早于信号日的最后一根** ✓ = **T-1** ✓（防前视 ✓）；
      · `use_signal_day=True`（**仅实盘** ✓）⇒ 有**信号日当天**那根就用它 ✓，
        没有 ⇒ **回落 T-1** ✓（保守 ✓，绝不用"未来"那根 ✗）。
    """
    i = bisect.bisect_left(dates, signal_date)   # 严格早于 T 的最近一根的位置 ✓ = T-1 ✓
    if use_signal_day and i < len(dates) and dates[i] == signal_date:
        return i
    return i - 1


def _norm_day(value) -> str:
    """把日期统一成 `YYYYMMDD` 字符串 ✓（`str` / `date` / `datetime` 都认 ✓）

    ★【2026-11-12 修 ✓】**实测事故** ✗✓：实盘卖出链路把 `trade_date` 当 **`date` 对象**
      传进来 ✗ ⇒ `bisect_left(字符串列表, date)` ⇒
      `TypeError: '<' not supported between instances of 'str' and 'datetime.date'`
      ⇒ 拥挤度判读整体异常（日志里那条 "拥挤度取数异常 ✗('<' not supported…)"）✗✓。
    ⇒ 所有"按日期查状态"的入口**先归一化** ✓（根治：不再依赖调用方类型 ✓）。
    """
    if value is None:
        return ''
    if hasattr(value, 'strftime'):
        try:
            return value.strftime('%Y%m%d')
        except Exception:                         # 极端对象 ⇒ 退回字符串处理 ✓
            pass
    return str(value).replace('-', '').strip()[:8]


def _state_at(signal_date: str, index_code: str, dir_mode: str,
              use_signal_day: bool = False) -> Dict:
    """取状态 ✓：默认 **严格早于信号日的最后一根**（= **T-1** ✓，防前视 ✓）；
    ★ `use_signal_day=True` ⇒ **信号日当天（T）那根** ✓（**仅实盘**用 ✓，见常量注释 ✓）

    ★ **单一取数口** ✗✓：**仓位上限**（`index_position_cap` ✓）走这里 ✓
      ⇒ 全库"大盘 ADX 状态"只有**一处**取数口径 ✓（口径不可能漂移 ✗✓）。

    ⚠️ `use_signal_day=True` 的**边界** ✗✓：若**没有 T 日那根**（数据未采集 / T 非交易日 ✓）
      ⇒ **回落 T-1** ✓（**保守** ✓，绝不用"未来"那根 ✗，也绝不猜 ✗）。

    Returns:
        `{'state_date','adx','dir','band','error'}` ✓ —— `error` **非空** ⇒ 调用方须**保守处理** ✓
    """
    out = {'state_date': '', 'adx': None, 'dir': '', 'band': '', 'error': ''}
    signal_date = _norm_day(signal_date)          # ★ 日期归一化（date/str 都能进 ✓）
    try:
        dates, states = _series(index_code, dir_mode)
    except Exception as e:                       # 取数/回放异常 ⇒ 交给调用方**保守处理** ✓
        out['error'] = f'大盘 ADX 读取失败 ✗({e}) ⇒ 保守拒绝 ✓'
        return out
    # ★【2026-10-08】取根口径**下沉到 `_index_of`** ✗→✓（与 `_streak_above_at` 共用 ✓）
    j = _index_of(dates, signal_date, use_signal_day)
    if j < 0:
        out['error'] = (f'大盘 ADX 无「{signal_date}」' +
                        ('当日及之前' if use_signal_day else '之前') +
                        f'的数据 ✗ ⇒ 保守拒绝 ✓'
                        f'（检查数据是否已采集 ✓：`market_index_adx` ✓）')
        return out
    st = states[dates[j]]
    out.update(state_date=dates[j], adx=st.adx, dir=st.dir, band=st.band)
    return out


def _above_stats_at(signal_date: str, index_code: str, dir_mode: str,
                    threshold: float,
                    use_signal_day: bool = False,
                    require_bull: bool = False) -> Tuple[int, bool]:
    """★ 截至「**判定那根**」（含）的两个数 ✓（2026-10-08 用户要求 ✓，本轮**再澄清** ✗→✓）

    用户原话 ✓（**最新定稿** ✓）："**不是逐日递增** ✗，是**当天是第二天 >25 时要求递增** ✓，
      **后面还是 `adx>25`，且 `dir 上升`** ✓"
    ⇒ 口径 ✓（**只查门槛日那一步** ✓）：
      · `above` = 往前**连续** `adx > threshold` 的天数 ✓（含判定那根 ✓，**严格 `>`** ✓）；
      · ★ `step_up` = **判定那根是否高于它的前一根** ✓（= "后一天 > 前一天" ✓）；
      · 调用方只在 **`above == 门槛 N`**（= 当天正好是"第 N 天"✓）时**才要求** `step_up` ✓；
        一旦**越过**门槛日（`above > N` ✓）⇒ **不再要求每天递增** ✗✓（只 `> 阈值` ∧ `dir` ✓）。

    ⚠️ 为什么这条**不是恒真** ✗✓（否则就没必要加 ✓）：
      `dir`（`utils/stock_adx_state.step` ✓）由 **ADX 连续两日同向**推出 ✓，
      **且"拐点后沿用前一日方向"** ✗ ⇒ **`dir=上升` 时当天仍可能在跌** ✗✓
      （实测：真库里有 **56 天**属于"dir 上升但最后一步在跌" ✓）。

    ★ **同一取根口径** ✗✓：与 `_state_at` 共用 `_index_of` + `_series` ✓
      ⇒ "判档用的根"与"判这一步用的根"**永远是同一根** ✓✓（防口径分裂 ✓）。

    ⚠️ 边界 ✓（**保守** ✓）：取数异常 / 无可用根 ⇒ 返回 `(0, False)` ✗
      ⇒ 调用方按"不满足"处理 ✓（与"缺数据 ⇒ 不允许开仓"同取向 ✓，**绝不抛异常** ✗）。

    Returns:
        `(above, step_up)` ✓
    """
    try:
        dates, states = _series(index_code, dir_mode)
    except Exception as e:
        logger.warning(f'【仓位上限】ADX 连击天数读取失败 ✗({e}) ⇒ 按 0 天保守处理 ✓')
        return 0, False
    j = _index_of(dates, signal_date, use_signal_day)
    if j < 0:
        return 0, False
    thr = float(threshold)
    # ★ 2026-11-03：`require_bull=True` ⇒ 连击只累计「ADX>阈值 ∧ +DI>−DI」的天数
    #   （门槛也加多头条件）；遇到非多头日 ⇒ 连击中断（与“连续”语义一致）
    di_map = _di_series(index_code) if require_bull else {}
    above = 0
    k = j
    while k >= 0:
        a = states[dates[k]].adx
        if a is None or float(a) <= thr:
            break                 # 不 > 阈值 ⇒ 到此为止 ✓
        if require_bull:
            _p, _m = di_map.get(dates[k], (None, None))
            if not is_bull_di(_p, _m):
                break             # ★ 非多头 ⇒ 连击中断 ✓
        above += 1
        k -= 1
    # ★ "后一天 > 前一天" ✓
    #   ⚠️【2026-10-13 ✓】原判据是 `above >= 2` ✗ ⇒ "回退口径要求**当天**递增"✓ 时
    #     拿不到 `above == 1` 那天的比较结果 ✗（会被当成"未递增"✗ = 静默多拦 ✗）
    #     ⇒ 放宽为 `above >= 1 且 j >= 1` ✓（**只多算一步** ✓，主判口径不受影响 ✗✓：
    #       它只在 `above == _need(≥2)` 时读这个值 ✓）。
    step_up = False
    if above >= 1 and j >= 1:
        try:
            step_up = float(states[dates[j]].adx) > float(states[dates[j - 1]].adx)
        except (TypeError, ValueError, KeyError, IndexError) as e:
            logger.warning(f'【仓位上限】判定那根的相邻比较失败 ✗({e}) ⇒ 按"未递增"保守处理 ✓')
            step_up = False
    return above, step_up


def _below_stats_at(signal_date: str, index_code: str, dir_mode: str,
                    threshold: float,
                    use_signal_day: bool = False) -> Tuple[int, bool]:
    """★ **规则2 版**的"连续天数 / 门槛日"✓（= `_above_stats_at` 的镜像 ✓）

    ★★【2026-10-13 用户要求 ✓】用户原话 ✓："**规则2入场也采用类似规则1，
      增加门槛日限制。**" ✓
    ⇒ 口径 ✓（与规则1 **逐字同构** ✗✓，只把"比较方向"翻过来 ✓）：
      · `below` = 往前**连续** `adx < threshold` 的天数 ✓（含判定那根 ✓，**严格 `<`** ✓）；
      · `step_up` = **判定那根是否高于前一根** ✓（★ **方向与规则1 相同** ✗✓）；
      · 调用方只在 `below == 门槛 N`（= 当天正好"第 N 天"✓）时**才要求** `step_up` ✓；
        越过门槛日（`below > N`）⇒ **不再要求** ✓。

    ⚠️ 为什么步进方向**不跟着翻** ✗✓（**刻意** ✓，不是抄漏 ✗）：
      若翻成"要求继续下行"✗ ⇒ 会把"**ADX 从 10 抬到 16、刚进 <18 区间**"✗
      —— 那正是规则2 **最典型的入场形态** ✗ —— 一并拒掉 ✗✓。
      那不是"门槛日限制"✗，而是**反向否决** ✗（与本条要求的用意相反 ✗）。

    ⚠️ 边界（**保守** ✓）：取数异常 / 无可用根 ⇒ 返回 `(0, False)` ✓（**不抛** ✗）。
    Returns: `(below, step_up)` ✓
    """
    try:
        dates, states = _series(index_code, dir_mode)
    except Exception as e:
        logger.warning(f'【仓位上限】规则2 连续天数读取失败 ✗({e}) ⇒ 按 0 天保守处理 ✓')
        return 0, False
    j = _index_of(dates, signal_date, use_signal_day)
    if j < 0:
        return 0, False
    thr = float(threshold)
    below = 0
    k = j
    while k >= 0:
        a = states[dates[k]].adx
        if a is None or float(a) >= thr:
            break                 # 不 < 阈值 ⇒ 到此为止 ✓
        below += 1
        k -= 1
    # ★ "后一天 > 前一天" ✓（★ 与规则1 **同向** ✗✓；`below >= 2` 才有"第 2 天"可言 ✓）
    step_up = False
    if below >= 2:
        try:
            step_up = float(states[dates[j]].adx) > float(states[dates[j - 1]].adx)
        except (TypeError, ValueError, KeyError, IndexError) as e:
            logger.warning(f'【仓位上限】规则2 判定那根的相邻比较失败 ✗({e}) '
                           f'⇒ 按"未抬升"保守处理 ✓')
            step_up = False
    return below, step_up


def _up_steps_at(signal_date: str, index_code: str, dir_mode: str,
                 use_signal_day: bool = False) -> int:
    """★【2026-10-13 用户要求 ✓】**回退口径的"连续递增天数"** ✓

    用户原话 ✓："**回退的 dir 改为 3 天连续递增才为上升**" ✓
    ⇒ 返回：截至「**判定那根**」（含 ✓）**连续递增的步数** ✓：
      · `2` ⇒ 判定那根 > 前一根 > 前二根 ✓（= 现行 `two_day` 的"上升" ✓）；
      · `3` ⇒ 再多一步 ✓（回退要求的就是这个 ✓）；
      · `0` ⇒ 判定那根**没有高于前一根** ✗（当天就在跌 ✓）。
    ⚠️ **与 `dir` 的关系** ✗✓：`dir`（`two_day` ✓）要求 **2 步**；回退在此之上
      **再加严到 3 步** ✓ ⇒ 效果 = "回退的 dir 门槛 = 3 天连续递增" ✓
      （⚠️ **不改** `utils/stock_adx_state` 的公共口径 ✗ —— 那是个股/大盘/路由共用 ✓）。
    ⚠️ 同一取根口径 ✓（`_index_of` + `_series` ✓）；异常/无根 ⇒ **0** ✓（保守 ✓ 不抛 ✗）。
    """
    try:
        dates, states = _series(index_code, dir_mode)
    except Exception as e:
        logger.warning(f'【仓位上限】回退连续递增天数读取失败 ✗({e}) ⇒ 按 0 处理 ✓')
        return 0
    j = _index_of(dates, signal_date, use_signal_day)
    if j < 1:
        return 0
    n = 0
    k = j
    while k >= 1:
        try:
            cur = states[dates[k]].adx
            prv = states[dates[k - 1]].adx
            if cur is None or prv is None or float(cur) <= float(prv):
                break
        except (TypeError, ValueError, KeyError, IndexError) as e:
            logger.warning(f'【仓位上限】回退相邻比较失败 ✗({e}) ⇒ 停止计数 ✓')
            break
        n += 1
        k -= 1
    return n


def _close_series(index_code: str) -> List[Tuple[str, float]]:
    """指数**收盘价**升序序列 ✓ `[(日期, 收盘), …]` ✓（**带表指纹缓存** ✓）

    ⚠️ 与 `_series`（ADX 状态）**同一张表、同一指纹** ✗✓ ⇒ 两者**永远同步** ✓
      （不可能出现"ADX 用新数据、MA 用旧数据"✗）。**不联网** ✗（表里已落库 ✓ 实测 1635 行 ✓）。
    ⚠️ `close` 缺失的行 ✗ ⇒ **跳过**（宁可让 MA 不足而**保守** ✓，也不拿 0 当价格 ✗✓）。
    """
    sig = _signature(index_code)
    hit = _CLOSE_CACHE.get(index_code)
    if hit and hit.get('sig') == sig:
        return hit['rows']
    rows: List[Tuple[str, float]] = []
    for r in _load_rows(index_code):
        d = str(r.get('trade_date') or '').replace('-', '')[:8]
        if len(d) != 8:
            continue
        try:
            rows.append((d, float(r.get('close'))))
        except (TypeError, ValueError):
            continue                          # 无收盘价 ⇒ 跳过 ✓（不拿 0 冒充 ✗）
    rows.sort(key=lambda x: x[0])             # 升序 ✓（状态机/MA 都要求时间序 ✓）
    _CLOSE_CACHE[index_code] = {'sig': sig, 'rows': rows}
    return rows


def _ret_series(index_code: str, n: int = 60) -> Dict[str, float]:
    """指数 **n 日收益率**逐日表 ✓ `{日期: close/close[n] - 1}` ✓（带表指纹缓存 ✓）

    ★ 2026-11-03 用户口径 ✓：规则1 改为 `ADX>25 ∧ ret60 > -5%` ✓
    ⚠️ 不足 `n+1` 根 ⇒ **该日不放入映射** ✓ ⇒ 调用方回退旧判据（保守 ✓）。
    """
    key = (index_code, int(n))
    sig = _signature(index_code)
    hit = _RET_CACHE.get(key)
    if hit and hit.get('sig') == sig:
        return hit['map']
    rows = _close_series(index_code)
    out: Dict[str, float] = {}
    for i in range(int(n), len(rows)):
        d, c = rows[i]
        prev = rows[i - int(n)][1]
        if prev:
            out[d] = c / prev - 1.0
    _RET_CACHE[key] = {'sig': sig, 'map': out}
    return out


def _ret_at(index_code: str, date: str, n: int = 60) -> Optional[float]:
    """取**判定那根**的 n 日收益率 ✓；取不到 ⇒ `None`（调用方回退旧判据 ✓）"""
    try:
        return _ret_series(index_code, n).get(str(date or ''))
    except Exception as e:
        logger.warning(f'【仓位上限】ret{n} 读取失败 ✗({e}) ⇒ 回退旧判据 ✓')
        return None


def is_bull_di(plus_di, minus_di) -> bool:
    """★【2026-10-09 用户要求 ✓（REQ-2026-011）】**多头判定** ✓ —— **唯一实现** ✓（纯函数 ✓ 可单测 ✓）

    用户原话 ✓："**1，确定就是数据库中的 `trend_direction`（`+DI > −DI`）**" ✓
    ⇒ 口径 ✓ 与 `utils/market_index_adx.py::_direction` **完全同源** ✓
      （`+DI > −DI` ⇒ `多头` ✓ / `<` ⇒ `空头` ✓ / `==` ⇒ `缠绕` ✓）。

    ⚠️ **刻意保守** ✗✓（**绝不"在放宽的名义下顺手多放"** ✗）：
      · `+DI == −DI`（仓库记作 **`缠绕`** ✓）⇒ **不算多头** ✗✓；
      · 任一侧 **缺值 / 非数值 / 非有限** ⇒ **`False`** ✗✓
        （⇒ 若同时 `dir≠上升` 就落**兜底** ✓ —— 与"缺数据 ⇒ 不允许开仓"**同取向** ✓，
         **绝不**因"读不到"就放行 ✗）。

    Args:
        plus_di / minus_di: 判定那根的 DI 值（可为 `None` ✓）
    Returns:
        bool ✓ —— **True 仅当 `+DI > −DI`** ✓
    """
    try:
        p = float(plus_di)
        m = float(minus_di)
    except (TypeError, ValueError):
        return False
    if not (math.isfinite(p) and math.isfinite(m)):
        return False
    return p > m


def _di_series(index_code: str) -> Dict[str, Tuple[float, float]]:
    """指数 **`+DI` / `−DI`** 逐日表 ✓ `{日期: (plus_di, minus_di)}` ✓（**带表指纹缓存** ✓）

    ⚠️ ★ **必须复用 `_load_rows`** ✗✓（与 `_series` / `_close_series` **同一取数口、
      同一表指纹** ✓ ⇒ 三者**永远同步** ✓，不可能出现"ADX 用新数据、DI 用旧数据"✗）；
      **不联网** ✗（表里已落库 ✓）。
    ⚠️ DI **任一缺值 / 非数值 / 非有限** 的行 ⇒ **不放进映射** ✗✓
      ⇒ 查不到 ⇒ 调用方按 `(None, None)` ⇒ `is_bull_di(...) = False` ⇒ **非多头** ✓（保守 ✓）。
    """
    sig = _signature(index_code)
    hit = _DI_CACHE.get(index_code)
    if hit and hit.get('sig') == sig:
        return hit['map']
    out: Dict[str, Tuple[float, float]] = {}
    for r in _load_rows(index_code):
        d = str(r.get('trade_date') or '').replace('-', '')[:8]
        if len(d) != 8:
            continue
        try:
            p = float(r.get('plus_di'))
            m = float(r.get('minus_di'))
        except (TypeError, ValueError):
            continue                          # 缺 DI ⇒ 跳过 ✓（不拿 0 冒充 ✗）
        if math.isfinite(p) and math.isfinite(m):
            out[d] = (p, m)
    _DI_CACHE[index_code] = {'sig': sig, 'map': out}
    return out


def _di_at(index_code: str, state_date: str) -> Tuple:
    """取**判定那根**的 `(plus_di, minus_di)` ✓（★ **同一根铁律** ✗✓）

    ★ 为什么必须按 `state_date` 取 ✗✓：`state_date` 就是 `_state_at` 判档用的那一根 ✓
      ⇒ 在这里**再定位一次日期**只会制造"两处取根口径"✗；
      故调用方**直接传 `_state_at` 返回的 `state_date`** ✓ ⇒ 判档根 ≡ 判 DI 根 ✓✓
      （与 `_above_stats_at` 共用 `_index_of` 同法 ✓）。
    ⚠️ 取不到（表里没有该日 / DI 缺失 ✓）⇒ 返回 `(None, None)` ✓ ⇒ `is_bull_di` = **False** ✓ 保守 ✓；
      **绝不抛异常** ✗（本函数在逐票逐日的热路径上 ✓）。
    """
    try:
        return _di_series(index_code).get(str(state_date or ''), (None, None))
    except Exception as e:                    # 取数异常 ⇒ 保守当"非多头" ✓
        logger.warning(f'【仓位上限】指数 DI 读取失败 ✗({e}) ⇒ 按**非多头**保守处理 ✓')
        return None, None


def _ma_state_at(signal_date: str, index_code: str, period: int,
                 use_signal_day: bool = False) -> Dict:
    """规则2 附加条件所需的 **收盘 + MA** ✓
    （默认 **只用到 T-1 及之前** ✗✓，防前视 ✓；★ `use_signal_day=True` ⇒ **用 T 日收盘** ✓ 仅实盘 ✓）

    口径 ✓（与 ADX 的 `_state_at` **同一纪律** ✗✓）：
      · 默认 ✓：`close` = **严格早于 T 的最后一根**收盘 ✓（= T-1 ✓）；
                `ma` = **T-1 往前数 `period` 根（**含 T-1** ✓）的算术均值** ✓；
      · `use_signal_day=True` ✓（实盘 ✓）：`close` = **T 日收盘** ✓；
                `ma` = **以 T 为末端**往前 `period` 根（**含 T** ✓）的均值 ✓。
    ⚠️ 没有 T 日那根 ⇒ **回落 T-1** ✓（保守 ✓，与 `_state_at` 同一取向 ✓）。

    Returns:
        `{'close','ma','ma_date','ma_period','error'}` ✓ —— `error` 非空 ⇒ 调用方**保守处理** ✓
        （由"其他 ⇒ 0%"档承担 ✓，与"缺数据 ⇒ 不允许开仓"**同取向** ✓）。
    """
    out = {'close': None, 'ma': None, 'ma_date': '',
           'ma_period': int(period), 'error': ''}
    signal_date = _norm_day(signal_date)          # ★ 同上 ✓
    p = int(period)
    try:
        rows = _close_series(index_code)
    except Exception as e:                    # 取数异常 ⇒ 交给调用方**保守处理** ✓
        out['error'] = f'指数收盘价读取失败 ✗({e})'
        return out
    dates = [d for d, _ in rows]
    i = bisect.bisect_left(dates, signal_date)   # 严格早于 T ✓ = T-1 的位置 ✓
    # ★【2026-10-07 ✓】实盘口径 ✓：窗口**末端** = T 日（若有 ✓），否则 T-1 ✓
    if use_signal_day and i < len(dates) and dates[i] == signal_date:
        j = i + 1                                # 末端含 T ✓
    else:
        j = i                                    # 末端 = T-1 ✓
    if j < p:
        # ⚠️【2026-10-08 修 ✓】文案原写死"不给 **50%** 档" ✗ —— 现在**规则1 也用它** ✗
        #   ⇒ 规则1 失败时会打出"不给 50%"✗ ⇒ **误导排查** ✗✓ ⇒ 改为中性表述 ✓。
        out['error'] = (f'指数收盘价不足 {p} 根（{"当日及之前" if use_signal_day and j > i else "T-1 之前"}'
                        f'仅 {j} 根 ✗）⇒ **保守**不给档 ✓'
                        f'（⚠️ 规则1 与规则2 都要求「收盘 > MA{p}」✓）')
        return out
    window = [c for _, c in rows[j - p:j]]    # ★ 含"末端"在内共 p 根 ✓
    out['close'] = float(rows[j - 1][1])
    out['ma'] = sum(window) / float(p)
    out['ma_date'] = dates[j - 1]
    return out


# ═══════════════════════════════════════════════════════════════════════════
# ★★【2026-11-12 用户要求 ✓】**仓位规则 v2.2**（四档 + 同向 + 低 ADX 需站上 MA）★★
#   用户原话 ✓（2026-11-12）：
#     "v2.1：25≤ADX<35 → 100%；35≤ADX<45 → 50%；ADX≥45（趋势末端/恐慌）→ 30%；
#      ADX<25 → 30%；其他 0%，方向使用dir，连续2日判断，adx和指数均使用相同规则" ✓
#     → 追加 ✓："指数方向用 dir 两日同向，adx<25 时，收盘>MA20" ✓
#
#   官方口径（实现即此）✗→✓：
#     · 方向（同向向上）= `ADX.dir = 上升` **且** `指数收盘.dir = 上升` ✓
#       —— 两者**跑同一个状态机**（`utils.stock_adx_state.step`，`dir_mode=two_day` ✓
#       = 连续两日同向 ✓，没方向沿前一日 ✓），只是**喂的序列不同** ✓
#       （ADX 喂 adx 序列 / 指数喂 close 序列 ✓）—— 用户："均使用相同规则" ✓；
#     · 档位 ✓：`25≤ADX<35`⇒100% / `35≤ADX<45`⇒50% / `ADX≥45`⇒30% /
#       `ADX<25`⇒30%（**且 收盘>MA20** ✓，不满足 ⇒ 0% ✓）/ 其余（含方向不同向）⇒0% ✓；
#     · 依然是 **T-1 判定**（防前视 ✓，实盘可切 T 日 ✓ —— 与旧口径同一纪律 ✓）。
#
#   ⚠️ **旧口径逐字保留** ✗✓：`index_cap_rule_mode` 默认 `legacy` ✓（不配 = 旧行为 ✓）
#     ⇒ 现有回测/实盘结果**零变化** ✓；置 `v22` 才走本段 ✓（A/B 用 ✓）。
#   ⚠️ `rule_id` 映射 ✓（板块回退 / 日志只认这三档 ✓）：100%⇒`high` /
#     50%·30%⇒`low` / 0%⇒`other` ✓ —— 不改既有调用方的语义 ✓。
#   ⚠️ **trailing_stop 不受影响** ✓（它直接读 `index_cap_high_adx` ✓，不走本函数 ✓）。
# ═══════════════════════════════════════════════════════════════════════════

DEFAULT_CAP_RULE_MODE = 'legacy'
#: ★★【2026-11-12 用户要求 ✓】**v2.2 每档独立配置**（阈值 / 方向 / 均线 / 仓位）★★
#:   · 每档 = `{min, max, dir, ma, ratio}`：ADX 区间 **左闭右开** `[min, max)`；
#:     `min=None` ⇒ −∞、`max=None` ⇒ +∞ ✓；
#:   · `dir` ∈ `both_up`（ADX↑ ∧ 指数↑）/ `adx_down_index_up`（ADX↓ ∧ 指数↑）/ `any` ✓；
#:   · `ma=True` ⇒ 追加「收盘 > MA{index_cap_ma_period}」✓（缺数据 ⇒ 该档不成立 ✓）；
#:   · **求值顺序 = r1→r5**，**区间命中即占用**：命中但方向/均线不满足 ⇒ **不往下找** ⇒ 落其他档 ✓。
DEFAULT_V22_TIERS = (
    # ★★【2026-11-12 用户要求 ✓】**最终只保留三条规则** ✗→✓
    #   ① 旧规则1（25<ADX<45 ∧ 连续≥2 ∧ 门槛日递增 ∧ dir↑ ∧ ret60/MA10）
    #   ② 旧规则2（ADX<18 ∧ 连续≥2 ∧ 门槛日递增 ∧ dir↑ ∧ 收盘>MA20）
    #   ③ r5（ADX↓ ∧ 指数↑ ∧ ADX≥25）
    #   ⇒ r1~r4 **已删除**（用户 2026-11-12："最终保留三条规则，旧版1，2 + r5"）
    #: ★【2026-12-10 用户口径 ✓】规则3 上界 = **45（不含）** ✓
    #:   （yaml `index_cap_v22_r5_max: 45` ✓）⇒ `ADX ≥ 45` 不再给 70% ✓ ⇒ 落「其他档」0% ✓；
    #:   ★ 与**规则1 上界 45** 对齐 ✓（两条规则的“过高温”分界一致 ✓）
    #:   本条内置默认仍留 `None` ✓（= 无上限 ✓）：**配置才是口径** ✓，改回无上限只需删 yaml 那个值 ✓。
    {'name': 'rule3', 'min': 25.0, 'max': None, 'dir': 'adx_down_index_up',
     'ma': False, 'ratio': 0.50, 'pos': 'below_ma60'},
)
DEFAULT_V22_OTHER = 0.00          #: 其他档（未落入任何一档）✓
V22_TIER_NAMES = ('r1', 'r2', 'r3', 'r4', 'r5')
V22_DIR_CHOICES = ('both_up', 'adx_down_index_up', 'any')
V22_DIR_LABEL = {
    'both_up': 'ADX↑ ∧ 指数↑',
    'adx_down_index_up': 'ADX↓ ∧ 指数↑',
    'any': '不限方向',
}


def resolve_v22_rules(config: Optional[Dict] = None) -> Dict:
    """**v2.2 每档参数** ✓（阈值 / 方向 / 均线条件 / 仓位 + 其他档 ✓）

    读取键 ✓（每档 5 个 ✓）：
      · `index_cap_v22_r{n}_min` / `_max`（ADX 区间 ✓ 空 = 无界 ✓）
      · `index_cap_v22_r{n}_dir`（`both_up` / `adx_down_index_up` / `any` ✓）
      · `index_cap_v22_r{n}_ma`（`above_ma` / `none` ✓ 空 = 用该档默认 ✓）
      · `index_cap_v22_r{n}_ratio`（仓位上限 ✓）
      · `index_cap_v22_other_ratio`（其他档 ✓）
    ⚠️ 非法（区间反序/相等 ✓、方向拼错 ✓、比例超范围 ✓）⇒ **逐项回落该档默认** ✓ + 告警 ✓。
    """
    from utils.backtest_mode import effective

    def _raw(key: str):
        return effective(key, config, _load_engine_yaml(), default=None)

    def _opt_num(key: str, default):
        raw = _raw(key)
        if raw is None or str(raw).strip() == '':
            return default
        try:
            return float(raw)
        except (TypeError, ValueError):
            logger.warning(f'{key}={raw!r} 非法 ⇒ 回落默认 {default} ✓')
            return default

    tiers = []
    for d in DEFAULT_V22_TIERS:
        name = d['name']
        # ★【2026-11-12 ✓】显示名是「规则3」，配置键沿用 `r5`（面板/白名单一致 ✓）
        key = 'r5' if name == 'rule3' else name
        lo = _opt_num(f'index_cap_v22_{key}_min', d['min'])
        hi = _opt_num(f'index_cap_v22_{key}_max', d['max'])
        if lo is not None and hi is not None and lo >= hi:
            logger.warning(f'v2.2 {name} 区间非法（{lo:g} ≥ {hi:g}）⇒ 回落默认 '
                           f'{d["min"]}/{d["max"]} ✓')
            lo, hi = d['min'], d['max']
        dir_raw = str(_raw(f'index_cap_v22_{key}_dir') or '').strip()
        dir_v = dir_raw or d['dir']
        if dir_v not in V22_DIR_CHOICES:
            logger.warning(f'v2.2 {name} 方向 {dir_raw!r} 非法 ⇒ 回落 {d["dir"]} ✓')
            dir_v = d['dir']
        ma_raw = str(_raw(f'index_cap_v22_{key}_ma') or '').strip().lower()
        ma_v = d['ma'] if not ma_raw else ma_raw in ('above_ma', 'above', 'true', '1', 'yes')
        ratio = _resolve_ratio(config, f'index_cap_v22_{key}_ratio', d['ratio'])
        # ★【2026-11-12 ✓】位置过滤：`below_ma60`（阶段底部）/ `above_ma60` / `any`
        pos_raw = str(_raw(f'index_cap_v22_{key}_pos') or '').strip().lower()
        pos_v = pos_raw or d.get('pos', 'any')
        if pos_v not in ('any', 'below_ma60', 'above_ma60'):
            logger.warning(f'v2.2 {name} 位置过滤 {pos_raw!r} 非法 ⇒ 回落 '
                           f'{d.get("pos", "any")} ✓')
            pos_v = d.get('pos', 'any')
        tiers.append({'name': name, 'min': lo, 'max': hi, 'dir': dir_v,
                      'ma': bool(ma_v), 'ratio': float(ratio), 'pos': pos_v})
    # ★★【2026-11-12 用户要求 ✓】**旧版两条作为高优先档**（v2.2 之上叠加）★★
    #   用户原话 ✓："前一版 规则1 改为（45>ADX>25 连续≥2天、门槛日递增、dir↑、
    #     （ret60>-5% 或 收上MA10））" ✓；并"增加 r5 + 新版的三个规则" ✓
    #   ⇒ 求值优先级：**旧规则1 → 旧规则2 → r1 → r2 → r3 → r4 → r5 → 其他** ✓
    #   ⚠️ 默认：`legacy_high_adx`=25 / `legacy_high_adx_upper`=45 / 仓位 100%；
    #     `legacy_low_adx`=18 / 仓位 70% ✓（可按面板改 ✓）
    def _num(key, default):
        raw = _raw(key)
        if raw is None or str(raw).strip() == '':
            return float(default)
        try:
            return float(raw)
        except (TypeError, ValueError):
            logger.warning(f'{key}={raw!r} 非法 ⇒ 回落 {default} ✓')
            return float(default)

    def _int(key, default, lo_v=1, hi_v=60):
        v = _num(key, default)
        return int(min(max(v, lo_v), hi_v))

    def _flag(key, default=True):
        v = _raw(key)
        if v is None or str(v).strip() == '':
            return bool(default)
        if isinstance(v, bool):
            return v                                   # ★ False 不能被 `or` 吞掉 ✗
        return str(v).strip().lower() not in ('0', 'false', 'no', 'off')

    # ★★【2026-11-12 用户要求 ✓】**三条规则逐条开关**（默认全开 ✓；供回测 A/B）★★
    #   用户原话 ✓："现在有三条放行规则，我希望前端可以逐条选择是否启用，以便回测比较" ✓
    #   · `index_cap_rule1_enabled` / `_rule2_enabled` / `_rule3_enabled`
    #     （`true` = 启用 ✓ **默认** ✓；`false` = 停用 ✓）
    #   · 停用 ⇒ 该条**直接跳过** ✓（不占档、不拦后续规则 ✓）⇒ 落到下一条 或 "其他档" ✓
    rule1_on = _flag('index_cap_rule1_enabled', True)
    rule2_on = _flag('index_cap_rule2_enabled', True)
    rule3_on = _flag('index_cap_rule3_enabled', True)
    legacy = {                                    # ★ 规则1/2（开关见上 ✓）
        'high_enabled': rule1_on,
        'low_enabled': rule2_on,
        'high_adx': _num('index_cap_high_adx', 25.0),
        'high_adx_upper': _num('index_cap_high_adx_upper', 45.0),
        'high_ratio': _resolve_ratio(config, 'index_cap_high_ratio', 1.0),
        'high_min_days': _int('index_cap_high_min_days', 2),
        'low_adx': _num('index_cap_low_adx', 18.0),
        'low_ratio': _resolve_ratio(config, 'index_cap_low_ratio', 0.7),
        'low_min_days': _int('index_cap_low_min_days', 2),
        'low_require_above_ma': _flag('index_cap_low_require_above_ma'),
        'ret60_floor': _num('index_cap_ret60_floor', -0.05),
        'ret60_ma_period': _int('index_cap_ret60_ma_period', 10, 2, 250),
    }
    return {
        'tiers': tiers,
        'legacy': legacy,
        'rule3_enabled': rule3_on,
        'other_ratio': _resolve_ratio(config, 'index_cap_v22_other_ratio',
                                      DEFAULT_V22_OTHER),
        'ma_period': resolve_cap_ma_period(config),
    }


def _close_dir_series(index_code: str, dir_mode: str) -> Tuple[List[str], Dict[str, str]]:
    """指数**收盘价序列的方向** ✓ `(日期升序, {日期: dir})` ✓（带指纹缓存 ✓）

    ★ 关键 ✗✓：与 `_series`（ADX 方向）**调同一个 `step()`** ✓ —— 用户 2026-11-12：
      "adx 和指数均使用相同规则" ✓ ⇒ 两处口径**不可能漂移** ✓，差别只在**喂的数值** ✓
      （这里喂 `close` ⇒ `dir` = **连续两日收涨/收跌** ✓）。
    """
    key = (index_code, dir_mode)
    sig = _signature(index_code)
    hit = _CLOSE_DIR_CACHE.get(key)
    if hit and hit.get('sig') == sig:
        return hit['dates'], hit['dirs']
    from utils.stock_adx_state import step as _step
    states: Dict[str, str] = {}
    st = None
    for d, c in _close_series(index_code):
        st = _step(st, c, dir_mode=dir_mode)     # ★ 与 ADX 同一个状态机 ✓
        states[d] = str(st.dir or '')
    dates = sorted(states)
    _CLOSE_DIR_CACHE[key] = {'sig': sig, 'dates': dates, 'dirs': states}
    return dates, states


def _close_dir_at(state_date: str, index_code: str, dir_mode: str) -> str:
    """取**判档那一根**（= ADX 用的同一根 ✓）的指数收盘方向 ✓；缺数据 ⇒ `''` ✓"""
    try:
        _, dirs = _close_dir_series(index_code, dir_mode)
    except Exception as e:
        logger.debug(f'指数收盘方向读取失败（按"非上升"保守处理 ✓）: {e}')
        return ''
    return str(dirs.get(str(state_date or ''), '') or '')


def _index_position_cap_v22(signal_date, config: Optional[Dict] = None,
                            index_code: Optional[str] = None,
                            dir_mode: Optional[str] = None) -> Dict:
    """**v2.2 仓位上限** ✓（每档独立配置：ADX 区间 / 方向 / 均线 / 仓位 ✓）

    求值 ✓：**旧规则1 → 旧规则2 → r5**（见上）；r5 按区间/方向匹配：
      · 方向满足（按该档 `dir` ✓）+ 均线满足（若该档要求 ✓）⇒ 给该档仓位 ✓；
      · **命中但不满足 ⇒ 不再往下找** ⇒ 落**其他档** ✓（结果可预测 ✓、不会"串档"✓）。
    另外 ✓：`ADX` 无值 / 缺数据 ⇒ 其他档 ✓；方向未定义 ⇒ 按不满足处理 ✓。
    """
    from utils.stock_adx_state import DIR_UP, DIR_DOWN
    code = str(index_code or resolve_index_adx_code(config))
    dm = str(dir_mode or resolve_index_adx_dir_mode(config))
    r = resolve_v22_rules(config)
    sd = str(signal_date or '').replace('-', '')[:8]
    use_today = resolve_cap_use_signal_day(config)
    other = float(r['other_ratio'])
    out = {'cap': other, 'rule': '', 'rule_id': 'other', 'mode': 'v22',
           'adx': None, 'dir': '', 'band': '', 'state_date': '',
           'signal_date': sd, 'index_code': code, 'error': '',
           'use_signal_day': bool(use_today),
           'dir_index': '', 'dir_ok': None, 'v22_tier': '',
           'ma_period': int(r['ma_period']), 'close': None, 'ma': None,
           'ma60': None, 'close_ma60': None}
    if len(sd) != 8:
        out['rule'] = '无有效信号日期 ⇒ 兜底 0% ✓'
        return out
    st = _state_at(sd, code, dm, use_signal_day=use_today)
    out.update({k: st[k] for k in ('adx', 'dir', 'band', 'state_date')})
    if st['error']:
        out['error'] = st['error']
        out['rule'] = f'{st["error"]} ⇒ 兜底 {other:.0%} ✓'
        return out
    a = st['adx']
    if a is None:
        out['rule'] = f'大盘 ADX 预热不足 ⇒ 兜底 {other:.0%} ✓'
        return out
    a = float(a)
    bar = str(st['state_date'] or '')
    d_adx = str(st['dir'] or '')
    d_idx = _close_dir_at(bar, code, dm)
    out['dir_index'] = d_idx
    ma_p = int(r['ma_period'])
    lg = r.get('legacy') or {}

    # ══════════════════════════════════════════════════════════════════════
    # ★★【2026-11-12 用户要求 ✓】**旧规则1 / 旧规则2（高优先）** ✗→✓
    #   旧规则1 ✓：`low < ADX < upper` ∧ 连续 ≥N 天 ∧ 门槛日递增 ∧ `dir=上升`
    #     ∧（`ret60 > floor` 或 `收盘 > MA10`）⇒ high_ratio（默认 100%）
    #     ⚠️ ADX 上限（默认 45）是**用户新加** ✓ ⇒ ≥45 时不再按旧规则1 满仓 ✓
    #   旧规则2 ✓：`ADX < low` ∧ 连续 ≥N 天 ∧ 门槛日递增 ∧ `dir=上升`
    #     ∧（可选）`收盘 > MA{ma_p}` ⇒ low_ratio（默认 70%）
    # ══════════════════════════════════════════════════════════════════════
    if lg:
        _hi, _hi_up = float(lg['high_adx']), float(lg['high_adx_upper'])
        if bool(lg.get('high_enabled', True)) and _hi < a < _hi_up:
            _streak, _step_up = _above_stats_at(sd, code, dm, _hi,
                                                use_signal_day=use_today)
            _ok = (int(_streak or 0) >= int(lg['high_min_days'])
                   and (int(_streak or 0) > int(lg['high_min_days']) or bool(_step_up)))
            if _ok and d_adx == DIR_UP:
                _rt = _ret_at(code, bar, 60)
                _ma10 = _ma_state_at(bar, code, int(lg['ret60_ma_period']),
                                     use_signal_day=True)
                _ret_ok = _rt is not None and float(_rt) > float(lg['ret60_floor'])
                _ma_ok = (_ma10.get('close') is not None and _ma10.get('ma') is not None
                          and float(_ma10['close']) > float(_ma10['ma']))
                if _ret_ok or _ma_ok:
                    cap = float(lg['high_ratio'])
                    out.update(cap=cap, v22_tier='rule1', dir_ok=True,
                               rule_id='high' if cap >= 0.999 else ('low' if cap > 0 else 'other'),
                               rule=(f'**规则1**：{_hi:g}<ADX={a:.2f}<{_hi_up:g} ✓'
                                     f' ∧ 连续{int(_streak)}天(门槛日递增 ✓）'
                                     f' ∧ dir=上升 ✓ ∧ '
                                     + (f'ret60={float(_rt):+.1%} ✓' if _ret_ok
                                        else f'收上 MA{int(lg["ret60_ma_period"])} ✓')
                                     + f' ⇒ **仓位上限 {cap:.0%}** ✓'))
                    return out
        _lo = float(lg['low_adx'])
        if bool(lg.get('low_enabled', True)) and a < _lo:
            _streak2, _step2 = _below_stats_at(sd, code, dm, _lo,
                                               use_signal_day=use_today)
            _ok2 = (int(_streak2 or 0) >= int(lg['low_min_days'])
                    and (int(_streak2 or 0) > int(lg['low_min_days']) or bool(_step2)))
            if _ok2 and d_adx == DIR_UP:
                _ma20 = _ma_state_at(bar, code, ma_p, use_signal_day=True)
                _c20, _m20 = _ma20.get('close'), _ma20.get('ma')
                _ma_ok2 = (not lg['low_require_above_ma']) or (
                    _c20 is not None and _m20 is not None and float(_c20) > float(_m20))
                if _ma_ok2:
                    cap = float(lg['low_ratio'])
                    out.update(cap=cap, v22_tier='rule2', dir_ok=True,
                               rule_id='high' if cap >= 0.999 else ('low' if cap > 0 else 'other'),
                               rule=(f'**规则2**：ADX={a:.2f}<{_lo:g} ✓'
                                     f' ∧ 连续{int(_streak2)}天(门槛日递增 ✓） ∧ dir=上升 ✓'
                                     + (f' ∧ 收盘>MA{ma_p} ✓' if lg['low_require_above_ma'] else '')
                                     + f' ⇒ **仓位上限 {cap:.0%}** ✓'))
                    return out

    def _dir_ok(mode: str) -> bool:
        if mode == 'both_up':
            return d_adx == DIR_UP and d_idx == DIR_UP
        if mode == 'adx_down_index_up':
            return d_adx == DIR_DOWN and d_idx == DIR_UP
        return True                                   # any ✓

    def _rng(t: Dict) -> str:
        lo = '−∞' if t['min'] is None else f'{t["min"]:g}'
        hi = '+∞' if t['max'] is None else f'{t["max"]:g}'
        return f'[{lo}, {hi})'

    _tried = []                                    # 区间命中但条件不满足的档（归因用 ✓）
    for t in r['tiers']:
        # ★【2026-11-12 ✓】逐条开关：规则3 停用 ⇒ 跳过（不占档 ✓ 落其他档 ✓）
        if str(t['name']) == 'rule3' and not bool(r.get('rule3_enabled', True)):
            _tried.append(f'{t["name"]}（已停用 ✗）')
            continue
        if t['min'] is not None and a < float(t['min']):
            continue
        if t['max'] is not None and a >= float(t['max']):
            continue
        # ★ **区间命中** ⇒ 再判方向 / 均线；**不满足则继续看下一档** ✓
        #   （这样 r1~r3 的"双升段"与 r5 的"转跌段"才能各自生效 ✓；
        #    ⚠️ 若你把多个档的区间设成重叠 ⇒ **顺序靠前者优先** ✓）
        if not _dir_ok(str(t['dir'])):
            _tried.append(f'{t["name"]}（方向不符：需 '
                          f'{V22_DIR_LABEL.get(str(t["dir"]), t["dir"])}，'
                          f'实际 ADX={d_adx or "未定"} / 指数={d_idx or "未定"}）')
            continue
        # ★【2026-11-12 用户要求 ✓】**位置过滤：阶段底部（收盘 < MA60）**
        #   用户原话 ✓："规则3可能是阶段底部，adx转向，指数开始回升" ✓
        #   实测 ✓：规则3 的 49 天里，收盘<MA60 的 18 天 5 日均值 +1.30%，
        #     收盘>MA60 的 28 天只有 +0.18%（顶部减速段）⇒ 只做底部 ✓
        _pos = str(t.get('pos') or 'any')
        if _pos != 'any':
            _ms60 = _ma_state_at(bar, code, 60, use_signal_day=True)
            _c60, _m60 = _ms60.get('close'), _ms60.get('ma')
            if _c60 is None or _m60 is None:
                _tried.append(f'{t["name"]}（MA60 数据不足 ✗）')
                continue
            out['ma60'] = float(_m60)
            out['close_ma60'] = float(_c60)
            _ok_pos = (float(_c60) < float(_m60)) if _pos == 'below_ma60' \
                else (float(_c60) > float(_m60))
            if not _ok_pos:
                _tried.append(f'{t["name"]}（位置不符：收盘 {float(_c60):.2f} '
                              f'{">" if _pos == "below_ma60" else "<"} '
                              f'MA60 {float(_m60):.2f}）')
                continue
        if t['ma']:
            ms = _ma_state_at(bar, code, ma_p, use_signal_day=True)
            c, m = ms.get('close'), ms.get('ma')
            out['close'], out['ma'] = c, m
            if c is None or m is None:
                _tried.append(f'{t["name"]}（MA{ma_p} 数据不足）')
                continue
            if float(c) <= float(m):
                _tried.append(f'{t["name"]}（收盘 {float(c):.2f} ≤ '
                              f'MA{ma_p} {float(m):.2f}）')
                continue
        cap = float(t['ratio'])
        out['cap'] = cap
        out['v22_tier'] = str(t['name'])
        out['dir_ok'] = True
        out['rule_id'] = 'high' if cap >= 0.999 else ('low' if cap > 0 else 'other')
        _ma_txt = f' ∧ 收盘>MA{ma_p} ✓' if t['ma'] else ''
        out['rule'] = (f'v2.2 {t["name"]}：ADX={a:.2f} ∈ {_rng(t)} ✓'
                       f' ∧ 方向={V22_DIR_LABEL.get(str(t["dir"]), t["dir"])} ✓'
                       f'{_ma_txt} ⇒ **仓位上限 {cap:.0%}** ✓')
        return out
    out['dir_ok'] = False
    _why = ('；'.join(_tried) if _tried else '没有任何档的 ADX 区间覆盖本值')
    out['rule'] = (f'v2.2：ADX={a:.2f} 未落入任何**完整满足**的档 ✗（{_why}）'
                   f' ⇒ 兜底 {other:.0%} ✓')
    return out


def is_index_position_cap_enabled(config: Optional[Dict] = None) -> bool:
    """仓位上限是否启用 ✓（默认**关** ✗；`adx` 模式预设 **开** ✓；可单键覆盖 ✓）"""
    return _resolve_bool(config, 'enable_index_position_cap',
                         DEFAULT_INDEX_POSITION_CAP)


def should_skip_selection_when_blocked(config: Optional[Dict] = None) -> bool:
    """★【2026-09-29 用户要求 ✓】**不开新仓时是否跳过选股执行**（开关 ✓，默认 **开** ✓）

    用户口径 ✓："回测时，如果判定当日**不开新仓**，**跳过选股执行过程**，直接返回
    选股结果为 0" ✓；随后追加 ✓："**建议作为开关参数，便于对比回测效果**" ✓。

    ⚠️ **为什么必须能关** ✗✓（用户洞察 ✓）：跳过选股 ⇒ 当日 `0%` 档下**本会入池**的
      候选**不进池** ✗ ⇒ **次日**买入集可能不同 ✗ ⇒ **回测结果可能变化** ✗✓
      （候选池是**跨日持久**的 ✓，不是当日即弃 ✓）
      ⇒ 要做 A/B 对比就把它设 `false` ✓（= 旧行为：选股/评分照跑、结果置 0 ✓）。

    读取 ✓：`skip_selection_when_no_new_position`（yaml `backtest:` 节 / 顶层 / 请求 config ✓
    同一优先级链 ✓）；缺省 = **true** ✓（用户现行要求 ✓）。
    """
    return _resolve_bool(config, 'skip_selection_when_no_new_position',
                         DEFAULT_SKIP_SELECTION_WHEN_BLOCKED)


def resolve_cap_low_require_above_ma(config: Optional[Dict] = None) -> bool:
    """★★【2026-09-30 用户要求 ✓】规则2 是否**追加**「指数收盘 > MA20」** ✗→✓ ★★

    用户原话 ✓："大盘仓位控制规则：**adx<18 时增加条件，dir 上升，而且 >ma20**" ✓
    ⇒ 默认 **开** ✓（用户要的就是这个口径 ✓）；置 `false` ⇒ **旧行为** ✓
      （`ADX<18 ∧ dir上升` 即 50% ✓）—— 供 **A/B 对比** ✓。
    """
    return _resolve_bool(config, 'index_cap_low_require_above_ma',
                         DEFAULT_CAP_LOW_REQUIRE_ABOVE_MA)


def resolve_cap_high_allow_bull(config: Optional[Dict] = None) -> bool:
    """★★【2026-10-09 用户要求 ✓（REQ-2026-011）】规则1 是否**接受「多头」**替代 `dir=上升`** ✗→✓ ★★

    用户原话 ✓（①）："我希望**重新定义规则一**的条件 … **3、dir上升或多头**" ✓
    用户原话 ✓（②，**追问后明确**）："**确定就是数据库中的 `trend_direction`（`+DI > −DI`）**" ✓
    用户原话 ✓（③）："**留开关，并在前端可以设置**" ✓

    ⇒ 默认 **`True`** ✓（= 用户要的"重定义" ✓）；
      置 `False` ⇒ **逐字旧行为** ✓（规则1 **只认 `dir=上升`** ✓）—— 供 **A/B 对比 / 一键回退** ✓。

    ⚠️ **只作用于规则1** ✗✓（规则2 / 兜底 / 兜底⇒板块回退 **一律不受影响** ✗✓，
      用户 2026-10-09："**不改规则2，也不改兜底回退规则2的条件**" ✓）。
    """
    return _resolve_bool(config, 'index_cap_high_allow_bull',
                         DEFAULT_CAP_HIGH_ALLOW_BULL)


# ★【2026-10-08 用户口径 ✓】**规则1 的 MA 开关已整体删除** ✗✓（不留半开档 ✗）
#   （用户当日先加"收盘 > MA20"✓、随即要求"**去除 >ma20**"✓ ⇒ 该键从白名单 / yaml /
#    界面 / 判定里**一并清掉** ✓ —— 与硬闸门取消时同一处理方式 ✓，
#    避免出现"留了函数和键、却没人读"的僵尸配置 ✗✓。）

# ---------------------------------------------------------------------------
# ★★【2026-10-05 用户要求 ✓】**板块回退**（全A 不放行 ⇒ 看科创板 / 创业板）★★
#   用户原话 ✓："全a指数adx放行或部分放行（规则1，规则2）时，**全部股票可以买入**；
#     全a指数不放行（兜底仓位限制为0）时，如果**科创板或者创业板**adx符合放行规则，
#     则按**部分放行（规则2）**执行，但**买入股票需要符合对应的指数**" ✓
#
#   落成三条 ✓（只有三条 ✗，其余一律沿用现状 ✓）：
#     ① 全A **放行**（规则1 ✓ 或 规则2 ✓）⇒ **全部股票**照旧 ✓（**不看板块** ✗✓，
#        与现状**逐字一致** ✓ ⇒ 不影响任何既有结果 ✓）；
#     ② 全A **兜底 0%** ✗ ⇒ 逐票看**它所属板块**的指数 ✓：
#        · 688/689（科创板 ✓）⇒ 看 `000688.SH`（科创50 ✓）；
#        · 300/301（创业板 ✓）⇒ 看 `399006.SZ`（创业板指 ✓）；
#        · 其它（主板/北交所 ✓）⇒ **仍 0%** ✗（用户口径：只放行"对应的指数"✓）；
#     ③ 板块指数**放行**（规则1 ✓ 或 规则2 ✓）⇒ 一律按**规则2 的比例**
#        （`index_cap_low_ratio` ✓ = **部分放行** ✓）；⚠️ **即便板块指数走的是规则1** ✗✓
#        ⇒ 也**不给 100%** ✗ —— 用户原话是"**按部分放行（规则2）执行**" ✓（保守 ✓）。
#
#   ⚠️ 口径铁律 ✗✓：与全A 同源同算法 ✓ —— 同一个 `index_position_cap()` ✓、
#     同样只用 **T-1** ✓、同样的 `收盘>MA20` 附加条件 ✓、同样的 `dir=上升` ✓
#     （只换 `index_adx_code` ✓，**不另写任何阈值** ✗✓）。
#   ⚠️ 缺数据/预热不足 ✓ ⇒ 该板块**不放行** ✓（与"缺数据 ⇒ 不允许开仓"**同取向** ✓）。
# ---------------------------------------------------------------------------

#: 板块标识 ✓
BOARD_STAR = 'star'            # 科创板 ✓
BOARD_CHINEXT = 'chinext'      # 创业板 ✓
#: 代码前缀 ✓（科创板 688/689 ✓；创业板 300/301 ✓）
STAR_PREFIXES = ('688', '689')
CHINEXT_PREFIXES = ('300', '301')
#: ★【2026-11-12 用户要求 ✓】**板块回退已整体删除** ✗✓（不再是开关 ✓）。
#: 板块指数代码 ✓（默认即 2026-10-05 已初始化的两个 ✓）
DEFAULT_STAR_INDEX_CODE = '000688.SH'        # 科创50 ✓
DEFAULT_CHINEXT_INDEX_CODE = '399006.SZ'     # 创业板指 ✓


#: ★★【2026-10-10 用户要求 ✓】**板块回退新增「板块拥挤度分位 < 本值」条件** ✗→✓ ★★
#:   用户原话 ✓："新增拥挤度应用点：判定**板块回退**时，增加**板块拥挤度 < 90%** 的条件" ✓
#:   · 取数 ✓：该板块自己的 `market_index_adx.crowding_pct` ✓
#:     （由 `utils/sector_crowding.py` 维护 ✓，口径 = 板块20日涨幅 − 全A20日涨幅 ✔ 的
#:      **T 之前 500 日无前视分位** ✓）；
#: ★★【2026-10-10 用户要求 ✓】**板块拥挤度「卖出 / 停买」两条阈值** ✗→✓ ★★
#:   用户原话 ✓："**某板块拥挤度>99时，卖出对应板块标的。某板块拥挤度>96时，
#:     停止买入对应板块标的。实盘在信号中处理。**" ✓
#:   · 口径 ✓：拥挤度 = `market_index_adx.crowding_pct`（分位 **0~100** ✓，
#:     由 `utils/sector_crowding.py` 维护 ✓，= 板块20日涨幅 − 全A20日涨幅 的
#:     **T 之前 500 日无前视分位** ✓）；
#:   · ★ **取「判档那一根」** ✗✓（`state_date` ✓）—— 与 ADX / MA / DI / 板块回退
#:     **同一根铁律** ✓ ⇒ 不可能出现"档位按 T-1 ✓、拥挤度按别的天 ✗"的口径分裂 ✓；
#:     回测 = **T-1** ✓（`backtest_gate_config()` 硬钉 ✓）；实盘 = **T** ✓（盘后 ✓）；
#:   · ★ **严格大于** ✗✓（用户原话是 ">" ✓）：`96.0` ⇒ **可买** ✓、`96.01` ⇒ **停买** ✗；
#:     `99.0` ⇒ **不卖** ✓、`99.01` ⇒ **卖** ✗（分位已四舍五入到 2 位 ✓ ⇒ 边界可达 ✓）；
#:   · ⚠️ **缺数据 ⇒ 不触发** ✗✓（**不改变默认行为** ✓）—— 即"算不出拥挤度"✗ 时
#:     **既不停买、也不卖** ✓。⚠️ 这与"板块回退缺数据 ⇒ 不放行"**刻意不同** ✗✓：
#:     那条是**额外放行**的许可 ✓ ⇒ 必须保守（宁可不放行 ✓）；
#:     本条是**额外禁止**的义务 ✗ ⇒ 必须克制（不能凭"没数据"✗ 就停买/砍仓 ✓）。
#:   · ⚠️ **只作用于科创板 / 创业板** ✓（只有这两个板块有拥挤度 ✓；其余票**不适用** ✓）；
#:   · ★ `<= 0` ⇒ **关闭该条** ✓（= 2026-10-10 之前的行为 ✓，供 **A/B 对比** ✓）。
DEFAULT_CROWDING_STOP_BUY_PCT = 96.0
DEFAULT_CROWDING_SELL_PCT = 99.0

#: 卖出原因类型 ✓（回测落库 `backtest_trade.sell_type` ✓ / 实盘 signals `sell_type` ✓
#: —— 与 `add_stop_rule.SELL_TYPE_ADD_STOP` 同惯例 ✓：**留痕可辨** ✓，
#: 一眼看出"是拥挤度卖出"✗✓ 而不是 `stop_loss` / `strategy_sell` 混淆 ✓）
SELL_TYPE_BOARD_CROWDING = 'board_crowding'
#: ★【2026-12-16 七态 MVP4】强制清仓卖出类型（对话留痕可辨，落库 sell_type ✓）
SELL_TYPE_REGIME7_FORCE_CLEAR = 'regime7_force_clear'


def _board_crowding_at(board: str, state_date: str,
                       config: Optional[Dict] = None) -> Dict:
    """取该板块在 **`state_date`（= 判档那一根 ✓）** 的拥挤度 ✓

    ⚠️ **只查该日** ✗✓（`utils.sector_crowding.crowding_pct_on` ✓ 的实现口径 ✓）：
      不回退到更早 ✗、也不看未来 ✗（`state_date` 本就是"有数据的最后一个交易日"✓）。
    ⚠️ 本函数**绝不抛** ✗✓（在逐票逐日热路径上 ✓）；取不到 ⇒ `error` 非空 ⇒ 调用方保守 ✓。
    ⚠️ 测试可在 `utils.sector_crowding` 上替换 `crowding_pct_on` 注入 ✓（本处**延迟导入** ✓）。
    """
    try:
        from utils.sector_crowding import crowding_pct_on
        return crowding_pct_on(board, state_date, config) or {}
    except Exception as e:
        return {'error': f'拥挤度读取失败 ✗({e})'}


def _resolve_crowding_threshold(key: str, default_value: float,
                                config: Optional[Dict] = None) -> Optional[float]:
    """读一条**拥挤度阈值** ✓（`<= 0` / 非数值 ⇒ **`None` = 关闭该条** ✓）

    ⚠️ **非法值回退默认** ✗✓（**不关条件** ✓）：写错不该把风控**静默关掉**✗
      —— 那是最危险的一种"配置事故"✗✓。
    """
    from utils.backtest_mode import effective
    raw = effective(key, config, _load_engine_yaml(), default=default_value)
    try:
        v = float(raw)
    except (TypeError, ValueError):
        logger.warning(f'{key}={raw!r} 非法 ⇒ 回落默认 {default_value:g} ✓')
        return default_value
    if not math.isfinite(v) or v <= 0:
        return None                                  # ★ 关条件 ✓（旧行为 ✓ / A/B ✓）
    return v


def resolve_crowding_stop_buy_pct(config: Optional[Dict] = None
                                  ) -> Optional[float]:
    """拥挤度**停买线** ✓（默认 **96** ✓；`None` ⇒ 关闭 ✓）"""
    return _resolve_crowding_threshold('board_crowding_stop_buy_pct',
                                       DEFAULT_CROWDING_STOP_BUY_PCT, config)


def resolve_crowding_sell_pct(config: Optional[Dict] = None
                              ) -> Optional[float]:
    """拥挤度**卖出线** ✓（默认 **99** ✓；`None` ⇒ 关闭 ✓）"""
    return _resolve_crowding_threshold('board_crowding_sell_pct',
                                       DEFAULT_CROWDING_SELL_PCT, config)


def board_crowding_state(stock_code: str, signal_date: str,
                         config: Optional[Dict] = None) -> Dict:
    """★★【2026-10-10 用户要求 ✓】**回测与实盘共用的唯一取数口** ✗→✓ ★★

    取该票所属板块在「**判档那一根**」的拥挤度分位 ✓。

    ⚠️ **非双创票 / 缺数据 ⇒ `crowding_pct=None` 且 `error` 非空** ✗✓
      ⇒ 调用方**一律不触发**（买不停、卖不卖 ✓ —— 见上方默认值注释的取向说明 ✓）。
    ⚠️ 本函数**绝不抛** ✗✓（在逐票逐日的卖出/买入热路径上 ✓）。
    ⚠️ 取"判档那一根"复用 `_board_index_cap()` ✓ ⇒ 与板块回退**逐字同源** ✓
      （`_series()` 有指纹缓存 ✓ ⇒ 逐日逐票调用**不会**拖慢回测 ✓）。

    Returns:
        `{'board','board_name','index_code','state_date','crowding_pct',
           'crowding_pct_n','error'}` ✓
    """
    out = {'board': '', 'board_name': '', 'index_code': '', 'state_date': '',
           'crowding_pct': None, 'crowding_pct_n': None, 'error': ''}
    board = classify_board(stock_code)
    if not board:
        out['error'] = '非科创板/创业板票 ✗ ⇒ 拥挤度规则不适用 ✓'
        return out
    out['board'] = board
    out['board_name'] = '科创板' if board == BOARD_STAR else '创业板'
    try:
        out['index_code'] = resolve_board_index_code(board, config)
        # ★【2026-11-12 ✓】板块回退已删 ⇒ 判读行改为**直接取该板块指数的 T-1 状态** ✓
        #   （与旧路径 `_board_index_cap → index_position_cap` 取的是**同一根** ✓：
        #    同一个 `_state_at` + `_index_of` 口径 ✓，只是不再算档位 ✓）
        _st = _state_at(signal_date, out['index_code'],
                        resolve_index_adx_dir_mode(config),
                        use_signal_day=resolve_cap_use_signal_day(config))
        out['state_date'] = str(_st.get('state_date') or '')
        if not out['state_date']:
            out['error'] = (f"板块指数({out['index_code']})**无可用判读行** ✗"
                            f"（{_st.get('error') or '未取到 ✓'}）")
            return out
        row = _board_crowding_at(board, out['state_date'], config)
        out['crowding_pct'] = row.get('crowding_pct')
        out['crowding_pct_n'] = row.get('crowding_pct_n')
        if out['crowding_pct'] is None:
            out['error'] = (row.get('error')
                            or '拥挤度分位不可得 ✗（未回填 / 样本不足 60 日 ✓）')
    except Exception as e:                                     # 热路径 ⇒ 绝不抛 ✗✓
        out['error'] = f'拥挤度取数异常 ✗({e})'
    return out


def format_board_crowding_result(res: Dict) -> str:
    """一行文案 ✓（**通过也要留痕** ✗✓ —— 否则"为什么没买/没卖"✗ 只能靠猜 ✓）"""
    r = res or {}
    tag = r.get('action') or ''
    return (f"[拥挤度·{tag}] {r.get('board_name') or '（非双创）'} "
            f"判定价={r.get('state_date') or '—'} "
            f"分位={_fmt_pct(r.get('crowding_pct'))} "
            f"样本={r.get('crowding_pct_n') if r.get('crowding_pct_n') is not None else '—'} "
            f"阈值={_fmt_pct(r.get('threshold'))} ⇒ {r.get('reason') or ''}")


def _fmt_pct(v) -> str:
    try:
        return f'{float(v):.2f}%'
    except (TypeError, ValueError):
        return '—'


def _board_crowding_gate(stock_code: str, signal_date: str,
                         threshold: Optional[float], hit_key: str,
                         action: str, verdict: str,
                         config: Optional[Dict] = None) -> Dict:
    """两条规则**共用的判定核** ✓（**只有结论字段名不同** ✗✓ ⇒ 口径不可能漂移 ✓）"""
    out = {'blocked': False, 'sell': False, 'action': action, 'board': '',
           'board_name': '', 'index_code': '', 'state_date': '',
           'crowding_pct': None, 'crowding_pct_n': None,
           'threshold': threshold, 'error': '', 'reason': ''}
    if threshold is None:
        out['reason'] = '条件=**关** ✓（阈值 ≤ 0 ✓ ⇒ 2026-10-10 之前的旧行为 ✓）'
        return out
    st = board_crowding_state(stock_code, signal_date, config)
    for k in ('board', 'board_name', 'index_code', 'state_date',
              'crowding_pct', 'crowding_pct_n', 'error'):
        out[k] = st.get(k)
    if st.get('crowding_pct') is None:
        out['reason'] = (f"{st.get('error') or '拥挤度不可得 ✗'}"
                         f" ⇒ **不触发**{action} ✓（缺数据不改变默认行为 ✓）")
        return out
    if float(st['crowding_pct']) > float(threshold):
        out[hit_key] = True
        out['reason'] = (f"{out['board_name']}拥挤度分位 "
                         f"{float(st['crowding_pct']):.2f}% **>** {float(threshold):g}% "
                         f"⇒ **{verdict}** ✓"
                         f"（判定价={st['state_date']} ✓ 样本={st['crowding_pct_n']} ✓）")
    else:
        out['reason'] = (f"{out['board_name']}拥挤度分位 "
                         f"{float(st['crowding_pct']):.2f}% ≤ {float(threshold):g}% "
                         f"⇒ 不{action} ✓（判定价={st['state_date']} ✓）")
    return out


def board_crowding_stop_buy(stock_code: str, signal_date: str,
                            config: Optional[Dict] = None) -> Dict:
    """★★【2026-10-10 用户要求 ✓】**拥挤度 > 停买线（默认 96%）⇒ 停止买入该板块标的** ★★

    用户原话 ✓："某板块拥挤度 **>96** 时，**停止买入**对应板块标的" ✓
    ⇒ 用途 ✓：**回测（普通 + 自适应）与实盘信号**的买入闸门 ✓（**首仓 + 加仓都拦** ✗✓）。

    Returns:
        `{'blocked','board','board_name','index_code','state_date','crowding_pct',
           'crowding_pct_n','threshold','error','reason'}` ✓
    """
    return _board_crowding_gate(stock_code, signal_date,
                                resolve_crowding_stop_buy_pct(config),
                                'blocked', '停买', '停止买入该板块标的', config)


def board_crowding_should_sell(stock_code: str, signal_date: str,
                               config: Optional[Dict] = None) -> Dict:
    """★★【2026-10-10 用户要求 ✓】**拥挤度 > 卖出线（默认 99%）⇒ 卖出该板块持仓** ★★

    用户原话 ✓："某板块拥挤度 **>99** 时，**卖出**对应板块标的" ✓
    ⇒ 用途 ✓：**回测卖出判定**与**实盘卖出信号** ✓。

    ⚠️ 时点 ✓：`signal_date` 传**信号日 T** ✓（回测由 `backtest_gate_config()` 钉成
      **T-1** ✓，与"止盈止损用 T-1 收盘判定、T 日开盘成交"**同一根** ✓）。

    Returns:
        `{'sell','board','board_name','index_code','state_date','crowding_pct',
           'crowding_pct_n','threshold','error','reason'}` ✓
    """
    return _board_crowding_gate(stock_code, signal_date,
                                resolve_crowding_sell_pct(config),
                                'sell', '卖出', '卖出该板块持仓', config)


def classify_board(stock_code: str) -> str:
    """个股 → 板块 ✓（`'star'` / `'chinext'` / `''`=其它或无法识别 ✓）

    ⚠️ 用**代码前缀**判定 ✗✓（不查库 ✗）：回测里本函数**逐票逐日**调用 ✓，
      查 `stock_basic` 会是每票一次 DB 往返 ✗ ⇒ 前缀判定 O(1) ✓ 且与
      `reinit_kcb_data.py`（"688/689 科创板"✓）等既有口径一致 ✓。
    ⚠️ 无法识别（非 6 位数字 ✓ / 带后缀 ✓ 会先剥掉 ✓）⇒ 返回 `''` ⇒ **不放行** ✓（保守 ✓）。
    """
    c = str(stock_code or '').strip().upper().split('.')[0]
    if len(c) != 6 or not c.isdigit():
        return ''
    if c.startswith(STAR_PREFIXES):
        return BOARD_STAR
    if c.startswith(CHINEXT_PREFIXES):
        return BOARD_CHINEXT
    return ''


def resolve_board_index_code(board: str, config: Optional[Dict] = None) -> str:
    """该板块用**哪个指数**判 ✓（可配 ✓；缺省 = `000688.SH` / `399006.SZ` ✓）

    键 ✓：`index_cap_star_code`（科创板 ✓）/ `index_cap_chinext_code`（创业板 ✓）。
    ⚠️ 改这两个键**必须**保证该指数在 `market_index_adx` 里**已初始化** ✗✓
      （否则档位落"缺数据 ⇒ 0%"✗ ⇒ 等于该板块不放行 ✓ —— 保守 ✓ 但会静默变严 ✗，
       故回退日志会**带上代码** ✓ 便于排查 ✓）。
    """
    star = (board == BOARD_STAR)
    key = 'index_cap_star_code' if star else 'index_cap_chinext_code'
    default = DEFAULT_STAR_INDEX_CODE if star else DEFAULT_CHINEXT_INDEX_CODE
    try:
        from utils.backtest_mode import effective
        raw = effective(key, config, _load_engine_yaml(), default=None)
    except Exception:
        raw = None
    return str(raw).strip() if raw else default


def required_index_codes_for_gate(config: Optional[Dict] = None) -> list:
    """★【2026-10-05 适配 ✓】**回测数据闸门**该校验哪些指数 ✓（**主指数在前** ✓）

    组成 ✓：① 主指数（= 路由 / 当日仓位上限实际判档用的那个 ✓ `resolve_index_adx_code()` ✓）
           ② **板块回退启用时** ✓ 再追加两个板块指数 ✓（供 `check_index_adx` 的预热校验 ✓）。

    ⚠️ 与 `utils.market_index_adx.daily_index_codes()`（**每日采集**用 ✓）**刻意不同** ✗✓：
      · 采集 ✓ 恒算 3 个 ✗（开关随时可能打开 ✓，停更即陈旧 ✗）；
      · 闸门 ✓ 只在**真的会用**它们时才校验 ✓（回退关着 ⇒ 不必拦/不必提醒 ✗✓，避免噪音 ✗）。
    ⚠️ 板块指数在闸门里**只提醒不阻断** ✓（它们是回退路径 ✓，硬拦会误伤正常回测 ✗✓）——
      该语义由 `utils.backtest_data_gate.run_gate()` 实现 ✓（`index_codes[1:]` ✓）。
    """
    out = []
    try:
        _d = resolve_index_adx_code(config)
        if _d:
            out.append(str(_d).strip())
    except Exception:
        pass
    if not out:
        out = [DEFAULT_INDEX_CODE]
    return out


# ============================================================================
# ★★【2026-12-15 七态】市场趋势七态仓位上限（替换原 v2.2 三规则 / 旧口径）
#   规则来源：`doc/市场趋势七态判定与仓位控制规则.docx`
#   引擎单一实现：`utils/regime7_state.py`（大盘与个股共用）
# ============================================================================
REGIME7_STATE_CAPS = (
    ('震荡', 'regime7_cap_range', 0.0),      # ★2026-12-17：震荡默认 0%（前端可设）
    ('明确·多·萌芽', 'regime7_cap_bull_sprout', 0.50),
    ('明确·多·趋势加强', 'regime7_cap_bull_strong', 1.00),
    ('明确·多·趋势减弱', 'regime7_cap_bull_weak', 0.50),
    ('明确·空·萌芽', 'regime7_cap_bear_sprout', 0.0),
    ('明确·空·趋势加强', 'regime7_cap_bear_strong', 0.0),
    ('明确·空·趋势减弱', 'regime7_cap_bear_weak', 0.0),
)
DEFAULT_REGIME7_ADX_THRESHOLD = 30.0
DEFAULT_REGIME7_DI_DEADBAND = 3.0
DEFAULT_REGIME7_DI_CONFIRM_DAYS = 3
DEFAULT_REGIME7_STATE_CONFIRM_DAYS = 1   # ★2026-12-17：不再额外等待状态连续2日确认（大盘/个股共用）
DEFAULT_REGIME7_PRICE_LOOKBACK = 20
DEFAULT_REGIME7_PRICE_BAND = 0.015
DEFAULT_REGIME7_MA_PERIOD = 20
#: 七态序列缓存：{(index_code, params指纹): {'sig': 表指纹, 'dates': [...], 'by_date': {...}}}
_REGIME7_SERIES_CACHE: Dict[Tuple, Dict] = {}


def _regime7_num(config: Optional[Dict], key: str, default: float,
                 lo: Optional[float] = None, hi: Optional[float] = None) -> float:
    """读取七态数值参数（非法/超范围 ⇒ 告警回落默认，绝不抛）"""
    from utils.backtest_mode import effective
    raw = effective(key, config, _load_engine_yaml(), default=None)
    if raw is None or str(raw).strip() == '':
        return float(default)
    try:
        v = float(raw)
    except (TypeError, ValueError):
        logger.warning(f'{key}={raw!r} 非法 ⇒ 回落默认 {default:g} ✓')
        return float(default)
    if (lo is not None and v < lo) or (hi is not None and v > hi):
        logger.warning(f'{key}={raw!r} 超出范围 [{lo}, {hi}] ⇒ 回落默认 {default:g} ✓')
        return float(default)
    return v


def _regime7_int(config: Optional[Dict], key: str, default: int,
                 lo: int, hi: int) -> int:
    """读取七态整数参数（非法/超范围 ⇒ 告警回落默认）"""
    v = _regime7_num(config, key, float(default))
    iv = int(v)
    if not (lo <= iv <= hi):
        logger.warning(f'{key}={v!r} 超出范围 [{lo},{hi}] ⇒ 回落默认 {default} ✓')
        return int(default)
    if abs(v - iv) > 1e-9:
        logger.warning(f'{key}={v!r} 非整数 ⇒ 取整 {iv} ✓')
    return iv


def resolve_regime7_rules(config: Optional[Dict] = None) -> Dict:
    """读取七态判定与仓位上限参数（大盘/个股共用同一份口径）"""
    from utils.regime7_state import Regime7Params
    adx_threshold = _regime7_num(config, 'regime7_adx_threshold',
                                 DEFAULT_REGIME7_ADX_THRESHOLD, 0.0, 100.0)
    if adx_threshold <= 0.0 or adx_threshold >= 100.0:
        logger.warning(f'regime7_adx_threshold={adx_threshold} 非法 ⇒ 回落默认 '
                       f'{DEFAULT_REGIME7_ADX_THRESHOLD:g} ✓')
        adx_threshold = DEFAULT_REGIME7_ADX_THRESHOLD
    di_deadband = _regime7_num(config, 'regime7_di_deadband',
                               DEFAULT_REGIME7_DI_DEADBAND, 0.0, 100.0)
    di_days = _regime7_int(config, 'regime7_di_confirm_days',
                           DEFAULT_REGIME7_DI_CONFIRM_DAYS, 1, 60)
    confirm_days = _regime7_int(config, 'regime7_state_confirm_days',
                                DEFAULT_REGIME7_STATE_CONFIRM_DAYS, 1, 60)
    lookback = _regime7_int(config, 'regime7_price_lookback',
                            DEFAULT_REGIME7_PRICE_LOOKBACK, 2, 250)
    band = _resolve_ratio(config, 'regime7_price_band', DEFAULT_REGIME7_PRICE_BAND)
    ma_period = _regime7_int(config, 'regime7_ma_period',
                             DEFAULT_REGIME7_MA_PERIOD, 2, 250)
    caps: Dict[str, float] = {}
    for state, key, default in REGIME7_STATE_CAPS:
        caps[state] = _resolve_ratio(config, key, default)
    params = Regime7Params(
        adx_threshold=adx_threshold, di_deadband=di_deadband,
        di_confirm_days=di_days, state_confirm_days=confirm_days,
        price_lookback=lookback, price_band=band, ma_period=ma_period,
        position_caps=tuple(caps.items()),
    )
    out = dict(caps)
    out.update({
        'adx_threshold': adx_threshold, 'di_deadband': di_deadband,
        'di_confirm_days': di_days, 'state_confirm_days': confirm_days,
        'price_lookback': lookback, 'price_band': band,
        'ma_period': ma_period, 'position_caps': caps, 'params': params,
    })
    return out


def _regime7_series(index_code: str, params) -> Tuple[List[str], Dict]:
    """全历史回放七态（按表指纹 + 参数指纹缓存）"""
    from utils.regime7_state import build_series
    fp = (params.adx_threshold, params.di_deadband, params.di_confirm_days,
          params.state_confirm_days, params.price_lookback, params.price_band,
          params.ma_period, params.bottom_adx_threshold, params.bottom_ma_band,
          params.bottom_rebound_pct, params.bottom_low_max_age,
          params.bull_maintain_adx_threshold,
          tuple(sorted(params.position_caps)))
    key = (str(index_code), fp)
    sig = _signature(str(index_code))
    hit = _REGIME7_SERIES_CACHE.get(key)
    if hit and hit.get('sig') == sig:
        return hit['dates'], hit['by_date']
    rows = _load_rows(str(index_code)) or []
    snaps = build_series(rows, params)
    by_date: Dict[str, object] = {}
    for sn in snaps:
        d = _norm_day(getattr(sn, 'date', ''))
        if len(d) == 8:
            by_date[d] = sn
    dates = sorted(by_date)
    _REGIME7_SERIES_CACHE[key] = {'sig': sig, 'dates': dates, 'by_date': by_date}
    return dates, by_date


def _pick_regime7_state(index_code: str, signal_date, use_signal_day: bool,
                        params) -> Tuple[object, str, str]:
    """按信号日取七态快照（T-1 / T 口径与旧 _index_of 完全一致）"""
    dates, by_date = _regime7_series(index_code, params)
    sd = _norm_day(signal_date)
    if len(sd) != 8:
        return None, '', f'无有效信号日期（signal_date={signal_date!r}）'
    i = bisect.bisect_left(dates, sd)
    if use_signal_day and i < len(dates) and dates[i] == sd:
        j = i
    else:
        j = i - 1
    if j < 0 or not dates:
        return None, '', f'信号日 {sd} 前无可用 market_index_adx 数据'
    d = dates[j]
    return by_date.get(d), d, ''


def _index_regime7_position_cap(signal_date, config: Optional[Dict] = None,
                                index_code: Optional[str] = None) -> Dict:
    """七态仓位上限（唯一实现；返回兼容字段 + 七态字段）"""
    from utils.regime7_state import describe_state
    r = resolve_regime7_rules(config)
    params = r['params']
    code = str(index_code or resolve_index_adx_code(config))
    use_today = resolve_cap_use_signal_day(config)
    sd = _norm_day(signal_date)
    out = {
        'cap': 0.0, 'rule': '', 'rule_id': 'other', 'mode': 'regime7',
        'state': '', 'direction': '', 'phase': '',
        'position_cap': 0.0, 'allow_buy': False, 'allow_add': False,
        'force_clear': False,
        'adx': None, 'dir': '', 'adx_dir': '', 'band': '', 'state_date': '',
        'signal_date': sd, 'index_code': code, 'error': '',
        'use_signal_day': bool(use_today), 'dir_index': '', 'dir_ok': False,
        'v22_tier': '', 'ma_period': int(r['ma_period']),
        'close': None, 'ma': None, 'ma20': None, 'high20': None, 'low20': None,
        'di_diff': None, 'di_ok': False, 'price_ok': False, 'ma20_ok': False,
        'dir_bull': False, 'state_start_date': '', 'confirm_days': 0,
        'candidate': '', 'basis': '',
        'adx_threshold': r['adx_threshold'], 'di_deadband': r['di_deadband'],
        'di_confirm_days': r['di_confirm_days'],
        'state_confirm_days': r['state_confirm_days'],
        'price_lookback': r['price_lookback'], 'price_band': r['price_band'],
    }
    if len(sd) != 8:
        out['rule'] = '无有效信号日期 ⇒ 保守拒绝 ✓'
        out['error'] = 'invalid signal_date'
        return out
    try:
        snap, state_date, err = _pick_regime7_state(code, sd, use_today, params)
    except Exception as e:
        logger.warning(f'[七态] 全历史回放失败 ✗: {e}', exc_info=True)
        out['rule'] = f'七态回放异常 ⇒ 保守拒绝 ✓: {e}'
        out['error'] = f'{type(e).__name__}: {e}'
        return out
    if snap is None:
        out['rule'] = f'{err} ⇒ 保守拒绝 ✓'
        out['error'] = err or 'no_state_data'
        return out
    cap = float(snap.position_cap)
    out.update({
        'cap': cap, 'position_cap': cap,
        'state': str(snap.state), 'direction': str(snap.direction),
        'phase': str(snap.phase),
        'allow_buy': bool(snap.allow_buy), 'allow_add': bool(snap.allow_add),
        'force_clear': bool(snap.force_clear),
        'adx': snap.adx, 'dir': str(snap.adx_dir), 'adx_dir': str(snap.adx_dir),
        'state_date': state_date, 'rule': describe_state(snap),
        'rule_id': ('high' if cap >= 0.999 else ('low' if cap > 0.0 else 'other')),
        'v22_tier': str(snap.state), 'dir_ok': bool(snap.allow_buy),
        'close': snap.close, 'ma': snap.ma20, 'ma20': snap.ma20,
        'high20': snap.high20, 'low20': snap.low20,
        'di_diff': snap.di_diff, 'di_ok': bool(snap.di_ok),
        'price_ok': bool(snap.price_ok), 'ma20_ok': bool(snap.ma20_ok),
        'dir_bull': bool(snap.di_diff is not None and snap.di_diff > 0),
        'state_start_date': str(snap.state_start_date),
        'confirm_days': int(snap.confirm_days),
        'candidate': str(snap.candidate), 'basis': str(snap.basis),
    })
    return out


def regime7_daily_decision(signal_date, current_ratio=1.0,
                           config: Optional[Dict] = None,
                           index_code: Optional[str] = None) -> Dict:
    """**日级**七态决策（回测/实盘每日处理卖出/买入前调用一次）"""
    cap = index_position_cap(signal_date, config, index_code=index_code)
    enabled = is_index_position_cap_enabled(config)
    try:
        ratio = float(current_ratio)
        if ratio != ratio:
            ratio = None
    except (TypeError, ValueError):
        ratio = None
    state = str(cap.get('state') or '')
    error = str(cap.get('error') or '')
    cap_val = float(cap.get('cap') or 0.0)
    if enabled:
        allow_buy = bool(cap.get('allow_buy')) and not error
        allow_add = bool(cap.get('allow_add')) and not error
        force_clear = bool(cap.get('force_clear')) and not error
        allow_new = bool(allow_buy and ratio is not None and ratio < cap_val)
        allow_add_today = allow_add
    else:
        allow_buy = bool(cap.get('allow_buy'))
        allow_add = bool(cap.get('allow_add'))
        force_clear = False
        allow_new = True
        allow_add_today = True
    if not enabled:
        reason = '仓位上限未启用 ⇒ 跳过七态闸门 ✓'
    elif error:
        reason = f'{error} ⇒ 保守拒绝开新仓/加仓 ✓'
    elif force_clear:
        reason = f'七态={state} ⇒ 强制清仓当日禁止买入/加仓 ✓'
    elif ratio is None:
        reason = '持仓比例不可得 ⇒ 保守禁止开新仓 ✓（加仓按状态许可 ✓）'
    else:
        reason = (f'七态={state} 上限={cap_val:.0%} 当前持仓={ratio:.2%} '
                  f'允许开新仓={allow_new} 允许加仓={allow_add_today}')
    out = dict(cap)
    out.update({
        'enabled': enabled, 'current_ratio': ratio, 'ratio_ok': ratio is not None,
        'allow_new_position_today': allow_new, 'allow_add_today': allow_add_today,
        'allow_buy': allow_buy, 'allow_add': allow_add, 'force_clear': force_clear,
        'daily_reason': reason,
    })
    return out


def format_daily_decision_result(trade_date, day: Optional[Dict]) -> str:
    """**日级七态决策**一行日志（每天只打一次，回测/实盘/对账同格式）

    字段：日期 / 信号日 / 七态 / 方向 / 阶段 / 仓位上限 / 当前持仓 /
    允许开新仓 / 允许加仓 / 强制清仓 / 状态起始 ｜ 判定过程（`basis`）。
    ⚠️ 不再拼 `describe_state` 全文 ✗✓：其中日期/状态/方向/阶段/ADX/DI差/价格确认/
      MA20/上限/买卖许可与本行前段重复，只保留判定过程 `basis`（方向连N日、阈值、
      候选与切换说明等）⇒ 一行无冗余 ✓。
    """
    d = day or {}

    def _f(v, spec: str) -> str:
        try:
            return format(float(v), spec)
        except (TypeError, ValueError):
            return '-'

    def _yn(v) -> str:
        return '是' if v else '否'

    cap = _f(d.get('position_cap', d.get('cap')), '.0%')
    basis = (d.get('basis') or d.get('daily_reason') or d.get('rule') or '-')
    return (f"[七态·日级决策] 日期={trade_date} 信号日={d.get('state_date') or '-'} "
            f"七态={d.get('state') or '-'} 方向={d.get('direction') or '-'} "
            f"阶段={d.get('phase') or '-'} 仓位上限={cap} "
            f"当前持仓={_f(d.get('current_ratio'), '.2%')} "
            f"允许开新仓={_yn(d.get('allow_new_position_today'))} "
            f"允许加仓={_yn(d.get('allow_add_today'))} "
            f"强制清仓={_yn(d.get('force_clear'))} "
            f"状态起始={d.get('state_start_date') or '-'} ｜ 判定过程: {basis}")


def regime7_force_clear_signal(signal_date, config: Optional[Dict] = None,
                               index_code: Optional[str] = None) -> Dict:
    """**当日是否触发七态强制清仓**（`force_clear` 且已启用且无取数错误）

    复用 `regime7_daily_decision` / `index_position_cap` 同一缓存与判定（单一真源）。
    返回：`{'force_clear': bool, 'state': str, 'rule': str, 'enabled': bool, 'error': str}`
    """
    try:
        d = regime7_daily_decision(signal_date, 0.0, config, index_code=index_code)
        return {
            'force_clear': bool(d.get('force_clear')) and bool(d.get('enabled', True)),
            'state': str(d.get('state') or ''),
            'rule': str(d.get('rule') or ''),
            'enabled': bool(d.get('enabled', True)),
            'error': str(d.get('error') or ''),
        }
    except Exception as e:
        logger.debug(f'[七态] 强制清仓信号判定异常({e}) ⇒ 不触发（保守 ✓）')
        return {'force_clear': False, 'state': '', 'rule': '', 'enabled': False,
                'error': str(e)}


def daily_decision_gate(day_decision: Optional[Dict], current_ratio,
                        is_add: bool = False) -> Dict:
    """基于**当日已判定一次**的 `regime7_daily_decision` 做闸门判定（绝不再判七态）

    口径（设计说明书 §4.7）：
      · 首仓（`is_add=False`）：`allow_buy=True` 且 `current_ratio < position_cap`；
      · 加仓（`is_add=True`）：仅看当日 `allow_add_today`（★2026-12-18：仅多萌芽/多加强
        允许，任一明确·空态禁止，且**不受仓位上限控制**）；
      · 强制清仓日：禁止开新仓与加仓；
      · 未启用 ⇒ 跳过放行；决策缺失/异常 ⇒ 保守拒绝。
    返回字段与 `format_index_position_cap_result` 兼容。
    """
    out = {
        'passed': True, 'skipped': True, 'reason': '', 'cap': None, 'ratio': None,
        'rule': '', 'state': '', 'state_date': '', 'allow_buy': True,
        'allow_add': True, 'allow_new_position_today': True, 'allow_add_today': True,
        'force_clear': False, 'error': '',
    }
    if not day_decision:
        out.update({'passed': False, 'skipped': False, 'cap': 0.0,
                    'reason': '当日七态决策缺失 ⇒ 保守拒绝 ✓'})
        return out
    if not day_decision.get('enabled', True):
        out['reason'] = str(day_decision.get('daily_reason')
                            or '仓位上限未启用 ⇒ 跳过七态闸门 ✓')
        return out
    try:
        ratio = float(current_ratio)
        if ratio != ratio:
            ratio = None
    except (TypeError, ValueError):
        ratio = None
    raw_cap = day_decision.get('position_cap')
    if raw_cap is None:
        raw_cap = day_decision.get('cap')
    try:
        cap_val = float(raw_cap or 0.0)
    except (TypeError, ValueError):
        cap_val = 0.0
    allow_buy = bool(day_decision.get('allow_buy'))
    allow_add_today = bool(day_decision.get('allow_add_today',
                                            day_decision.get('allow_add')))
    force_clear = bool(day_decision.get('force_clear'))
    state = str(day_decision.get('state') or '')
    out.update({
        'skipped': False, 'cap': cap_val, 'position_cap': cap_val,
        'rule': str(day_decision.get('rule') or ''), 'ratio': ratio,
        'state': state, 'state_date': str(day_decision.get('state_date') or ''),
        'allow_buy': allow_buy, 'allow_add': allow_add_today,
        'force_clear': force_clear,
        'error': str(day_decision.get('error') or ''),
    })
    if out['error']:
        out.update({'passed': False, 'allow_new_position_today': False,
                    'allow_add_today': False,
                    'reason': f"七态取数异常（{out['error']}）⇒ 保守拒绝 ✓"})
        return out
    if force_clear:
        out.update({'passed': False, 'allow_new_position_today': False,
                    'allow_add_today': False,
                    'reason': f"七态={state} ⇒ 强制清仓当日禁止"
                              f"{'加仓' if is_add else '开新仓'} ✓；{out['rule']}"})
        return out
    if is_add:
        out.update({'passed': allow_add_today, 'allow_add_today': allow_add_today,
                    'allow_new_position_today': False})
        out['reason'] = (
            f"七态={state} ⇒ 允许加仓 ✓（不受仓位上限控制 ✓）" if allow_add_today
            else f"七态={state} ⇒ 禁止加仓 ✗；{out['rule']}")
        return out
    ok = bool(allow_buy and ratio is not None and cap_val > 0.0 and ratio < cap_val)
    out['passed'] = ok
    out['allow_new_position_today'] = ok
    if not allow_buy:
        out['reason'] = f"七态={state} ⇒ 不允许开新仓 ✗；{out['rule']}"
    elif ratio is None:
        out['reason'] = f"持仓比例不可得 ✗ ⇒ 保守拒绝开新仓 ✓；七态={state}"
    elif cap_val <= 0.0:
        out['reason'] = f"仓位上限 {cap_val:.0%} ✗ ⇒ 不允许开新仓 ✓；七态={state}"
    elif ratio >= cap_val:
        out['reason'] = (f"持仓 {ratio:.2%} ≥ 仓位上限 {cap_val:.0%} ✗ ⇒ 停止开新仓 ✓"
                         f"（加仓不受限 ✓）；七态={state}")
    else:
        out['reason'] = (f"七态={state} ✓ 持仓 {ratio:.2%} < 上限 {cap_val:.0%} ✓ "
                         f"⇒ 允许开新仓 ✓")
    return out


def zero_cap_buy_mode(day_decision: Optional[Dict],
                      current_ratio=None) -> Dict:
    """★★【2026-12-17 用户要求 ✓】买入阶段「仅处理加仓」快速判据（回测/实盘唯一判据）

    用户口径 ✓：
      · 某日仓位上限为 0 ⇒ 买入时仅考虑是否加仓（非持仓候选直接跳过）；
      · 当前持仓 > 持仓上限 ⇒ 同样只考虑加仓；
      · 强制清仓日（`force_clear=True`，即任一明确·空态）⇒ 加仓也跳过。

    返回 ✓：
        `{'mode': 'normal'|'add_only'|'skip_all',
           'why': ''|'zero_cap'|'ratio_at_cap'|'force_clear',
           'cap': float|None, 'ratio': float|None}`

    口径 ✓：
      · 未启用 / 决策缺失 / 异常 ⇒ `normal`（绝不改变既有行为）；
      · `force_clear=True` ⇒ `skip_all`（强制清仓日，当日禁止一切买入/加仓）；
      · `cap <= 0` ⇒ `add_only`（why=`zero_cap`）；
      · `current_ratio >= cap` ⇒ `add_only`（why=`ratio_at_cap`；
        与 `daily_decision_gate` 首仓条件 `ratio < cap` 同一口径，`==` 也不可开新仓）；
      · 其余 ⇒ `normal`。
    """
    normal = {'mode': 'normal', 'why': '', 'cap': None, 'ratio': None}
    try:
        if not day_decision or not day_decision.get('enabled', True):
            return normal
        # 上限取值与 `daily_decision_gate` 同序：position_cap 优先，其次 cap
        raw_cap = day_decision.get('position_cap')
        if raw_cap is None:
            raw_cap = day_decision.get('cap')
        try:
            cap = float(raw_cap or 0.0)
        except (TypeError, ValueError):
            cap = 0.0
        try:
            ratio = float(current_ratio) if current_ratio is not None else None
            if ratio is not None and ratio != ratio:      # NaN ⇒ 视为不可得
                ratio = None
        except (TypeError, ValueError):
            ratio = None
        out = {'mode': 'normal', 'why': '', 'cap': cap, 'ratio': ratio}
        # ① 强制清仓日（任一明确·空态）⇒ 连加仓也跳过
        if bool(day_decision.get('force_clear')):
            out.update({'mode': 'skip_all', 'why': 'force_clear'})
            return out
        # ② 仓位上限为 0 ⇒ 仅处理加仓
        if cap <= 0.0:
            out.update({'mode': 'add_only', 'why': 'zero_cap'})
            return out
        # ③ 当前持仓达到/超过上限 ⇒ 仅处理加仓
        if ratio is not None and ratio >= cap:
            out.update({'mode': 'add_only', 'why': 'ratio_at_cap'})
            return out
        return out
    except Exception:
        return normal


def _candidate_stock_code(candidate) -> str:
    """从候选项提取股票代码（兼容 `{'stock': {...}}` 与扁平结构，供拆分工具使用）"""
    try:
        item = (candidate.get('stock', candidate)
                if isinstance(candidate, dict) else candidate)
        if isinstance(item, dict):
            return str(item.get('stock_code') or '')
    except Exception:
        pass
    return ''


def split_add_only_candidates(candidates, holding_codes) -> Dict:
    """★★【2026-12-17 用户要求 ✓】把候选池拆分为「需评估加仓」与「直接跳过」两组

    用途 ✓：仓位上限 0 / 持仓达到或超过上限时，买入循环**只遍历持仓候选**
    （不再逐票处理非持仓候选 ⇒ 提升性能；非持仓候选保留回池中 ✓）。
    保持原顺序 ✓，返回 `{'add': [...], 'skip': [...]}`。
    """
    add, skip = [], []
    try:
        hold = {str(c) for c in (holding_codes or set())}
    except Exception:
        hold = set()
    for c in (candidates or []):
        if _candidate_stock_code(c) in hold:
            add.append(c)
        else:
            skip.append(c)
    return {'add': add, 'skip': skip}


def resolve_cap_use_signal_day(config: Optional[Dict] = None) -> bool:
    """★★【2026-10-07 用户口径 ✓】**大盘档位用「信号日当天收盘」还是"前一根"** ✗→✓ ★★

    用户原话 ✓："**T 日出信号，T+1 实盘时按即时价格成交**，**和回测一致**，
      信号的价格只是**参考价**" ✓

    ⇒ 语义 ✓（**两边一致** ✗✓，都是"信号日当天"）：
      · **回测** ✓：信号日 = 执行日 T 的**前一根**（= T−1 ✓）⇒ 取 `dates[T-1]` ✓
        ⇒ 即"**回测的信号日当天**" ✓；
      · **实盘** ✓：信号日 = T ✓ ⇒ 取 `dates[T]` ✓ ⇒ 即"**实盘的信号日当天**" ✓。
    ⇒ `True` = 用"**信号日当天**" ✓（**实盘**默认 ✓）；`False` = 用"前一根" ✓
      （**回测**默认 ✓ ⇒ **逐字不变、零回归** ✓）。

    ⚠️ 取值走 `effective()` ✓ ⇒ yaml **顶层**或 **`backtest:` 节**里显式写该键都生效 ✓；
      实盘侧只在**未显式**时才注入默认值 ✓（`strategy_runner` ✓，用 `is_explicit` 判 ✓）。
    """
    from utils.backtest_mode import effective
    # ★★★★【2026-10-07 审计修复 ✓】**唯一解析器** ✗→✓ ★★★★
    #   缘由 ✗✓（审计发现 ✗）：本函数原先**只认** `index_cap_use_signal_day` ✗，
    #     而个股侧 `stock_adx_filter.resolve_use_signal_day` **先认** `adx_use_signal_day`
    #     ✗ ⇒ 一旦只写通用键（或两键写反 ✗）⇒ **大盘取一根、个股取另一根** ✗✗
    #     —— 恰好违反用户本次口径："**大盘和个股的 adx 应使用同一时点**" ✗。
    #   ⇒ 改为：**两键都认、顺序固定** ✓，并让个股侧**直接复用本函数** ✓
    #     （`stock_adx_filter.resolve_use_signal_day` ✓ ⇒ **同一实现** ✓ ⇒
    #      结构上**不可能**再分叉 ✓✓）。
    #   ⚠️ 顺序约定 ✗✓：**既有键优先** ✓（`index_cap_use_signal_day` ✓ —— 实盘运行器
    #     注入的就是它 ✓）；`adx_use_signal_day` ✓ 为新通用名 ✓、仅在前者**缺省**时生效 ✓。
    for _k in ('index_cap_use_signal_day', 'adx_use_signal_day'):
        raw = effective(_k, config, _load_engine_yaml(), default=None)
        if raw is None or raw == '':
            continue
        try:
            return (bool(raw) if not isinstance(raw, str)
                    else raw.strip().lower() in ('1', 'true', 'yes', 'on', '是', '开'))
        except Exception:
            continue
    return False        # ★ 默认 **False** ✓（回测安全 ✓）


def backtest_gate_config(config: Optional[Dict] = None) -> Dict:
    """★★【2026-10-07 审计修复 ✓】**回测专用：把"信号日时点"硬钉为「前一根」** ✗✓ ★★

    为什么必须硬钉 ✗✓（**反前视** ✓）：回测里**执行日 = T 日开盘成交** ✓ ⇒
      T 日收盘的 ADX **当天根本还不存在** ✗ ⇒ 若允许配置成"当天"✗ ⇒ **前视** ✗✗
      （回测曲线会虚高 ✓，且实盘永远复现不出来 ✗）。
    ⇒ 故回测**忽略**这两个键 ✓（`index_cap_use_signal_day` / `adx_use_signal_day` ✓），
      且**大盘 ✓ 与 个股 ✓ 用同一份被钉过的 cfg** ✓ ⇒ 两者**必然同一时点** ✓✓。

    ⚠️ 与默认行为的关系 ✓：默认本就是 `False` ✓ ⇒ 本函数**不改变**任何既有回测结果 ✓
      （它只挡住"误配成当天"这一种危险 ✗）。
    ⚠️ 实盘**不得**调用它 ✗✓（实盘要的正是"信号日当天" ✓ —— 见 `strategy_runner` 的注入 ✓）。
    """
    try:
        return {**(config or {}), 'index_cap_use_signal_day': False,
                'adx_use_signal_day': False}
    except Exception:
        return {'index_cap_use_signal_day': False, 'adx_use_signal_day': False}


def resolve_cap_ma_period(config: Optional[Dict] = None) -> int:
    """MA 周期 ✓（用户原话是 `MA20` ✓ ⇒ 默认 **20** ✓；可配 ✓）

    ⚠️ 非法（非数值 / <2 / >250）⇒ **回落 20** ✓ + 告警 ✓（**不抛** ✗、**不静默按 1** ✗
      —— 那会让"收盘 > 1 日均线"变成另一种口径 ✗）。
    """
    from utils.backtest_mode import effective
    raw = effective('index_cap_ma_period', config, _load_engine_yaml(), default=None)
    if raw is None or raw == '':
        return int(DEFAULT_CAP_MA_PERIOD)
    try:
        p = int(float(raw))
    except (TypeError, ValueError):
        logger.warning(f'index_cap_ma_period={raw!r} 非法 ⇒ 回落默认 '
                       f'{DEFAULT_CAP_MA_PERIOD} ✓')
        return int(DEFAULT_CAP_MA_PERIOD)
    if not (2 <= p <= 250):
        logger.warning(f'index_cap_ma_period={raw!r} 超出范围 [2, 250] ⇒ 回落默认 '
                       f'{DEFAULT_CAP_MA_PERIOD} ✓')
        return int(DEFAULT_CAP_MA_PERIOD)
    return p


def _resolve_ratio(config: Optional[Dict], key: str, default: float) -> float:
    """比例参数 ✓（0~1 ✓）；**兼容百分数写法** ✓（写 `50` ⇒ 视作 **50%** ✓）

    ⚠️ 非法（非数值 / 超范围）⇒ **回落默认** ✓ + 告警 ✓（**不抛** ✗ —— 绝不因一个
      配置写法阻断买/回测 ✗；**也不静默按 0** ✗ 那会变成"永不开仓"✗ 最危险 ✗）。
    """
    from utils.backtest_mode import effective
    raw = effective(key, config, _load_engine_yaml(), default=None)
    if raw is None or raw == '':
        return float(default)
    try:
        v = float(raw)
    except (TypeError, ValueError):
        logger.warning(f'{key}={raw!r} 非法（需 0~1 或 0~100）⇒ 回落默认 {default:g} ✓')
        return float(default)
    if 1.0 < v <= 100.0:                          # 百分数写法 ✓（用户习惯写 `50` ✓）
        v = v / 100.0
    if not (0.0 <= v <= 1.0):
        logger.warning(f'{key}={raw!r} 超出范围 ⇒ 回落默认 {default:g} ✓')
        return float(default)
    return v


def resolve_position_cap_rules(config: Optional[Dict] = None) -> Dict:
    """读取**档位 + 比例 + 兜底** ✓（阈值与比例**全部可配** ✓）

    Returns:
        `{'high_adx','high_ratio','high_min_days','high_allow_bull','low_adx',
          'low_ratio','other_ratio','low_require_above_ma','ma_period'}` ✓
        ★【2026-09-30 ✓】`low_require_above_ma` / `ma_period` = 规则2 的
          **附加条件开关与 MA 周期** ✓（用户要求 ✓）；
        ★【2026-10-08 ✓】`high_min_days` = 规则1 的**「连续 ≥N 天」门槛** ✓
          （⚠️ **门槛日**那天还须"后一天 > 前一天" ✓；**越过门槛后不要求递增** ✗✓；
          ⚠️ 规则1 **没有** MA 开关 ✗✓ —— 曾短暂有过、用户当日即要求去除 ✓）

    ⚠️ 校验 ✓：必须 `0 < low_adx < high_adx < 100` ✗✓（反序/相等 ⇒ **告警并按默认
      `18/25`** ✓ —— 否则两条规则会**重叠** ✗、档位无法解释 ✗）。
    """
    from utils.backtest_mode import effective

    def _num(key: str, default: float) -> float:
        raw = effective(key, config, _load_engine_yaml(), default=None)
        if raw is None or raw == '':
            return float(default)
        try:
            return float(raw)
        except (TypeError, ValueError):
            logger.warning(f'{key}={raw!r} 非法 ⇒ 回落默认 {default:g} ✓')
            return float(default)

    def _int(key: str, default: int, lo_i: int, hi_i: int) -> int:
        """★ 整型键读取 ✓（**范围外/非数值 ⇒ 回落默认** ✓，绝不猜 ✗）"""
        raw = effective(key, config, _load_engine_yaml(), default=None)
        if raw is None or raw == '':
            return int(default)
        try:
            v = int(float(raw))
        except (TypeError, ValueError):
            logger.warning(f'{key}={raw!r} 非法 ⇒ 回落默认 {default} ✓')
            return int(default)
        if not (lo_i <= v <= hi_i):
            logger.warning(f'{key}={raw!r} 超范围 [{lo_i},{hi_i}] ⇒ 回落默认 {default} ✓')
            return int(default)
        return v

    lo = _num('index_cap_low_adx', DEFAULT_CAP_LOW_ADX)
    hi = _num('index_cap_high_adx', DEFAULT_CAP_HIGH_ADX)
    if not (0.0 < lo < hi < 100.0):
        logger.warning(f'仓位上限档位非法（low={lo:g} high={hi:g}）⇒ 按默认 '
                       f'{DEFAULT_CAP_LOW_ADX:g}/{DEFAULT_CAP_HIGH_ADX:g} ✓')
        lo, hi = DEFAULT_CAP_LOW_ADX, DEFAULT_CAP_HIGH_ADX
    return {
        'high_adx': hi,
        'high_ratio': _resolve_ratio(config, 'index_cap_high_ratio',
                                     DEFAULT_CAP_HIGH_RATIO),
        # ★★【2026-10-08 用户要求 ✓】规则1 的**连续天数门槛** ✓（默认 2 ✓；1 = 旧行为 ✓）
        'high_min_days': _int('index_cap_high_min_days',
                              DEFAULT_CAP_HIGH_MIN_DAYS, 1, 60),
        # ★【2026-10-08 用户口径 ✓】规则1 **不再**有「收盘 > MA」开关 ✗✓
        #   （用户先加后撤 ✓ ⇒ 键与分支一并删除 ✓；规则2 的 `low_require_above_ma` 保留 ✓）
        'low_adx': lo,
        # ★★【2026-10-13 用户要求 ✓】规则2 的**连续天数门槛**（镜像规则1 ✓；默认 2 ✓，
        #   1 = 旧行为 ✓ 供 A/B ✓）
        'low_min_days': _int('index_cap_low_min_days',
                             DEFAULT_CAP_LOW_MIN_DAYS, 1, 60),
        'low_ratio': _resolve_ratio(config, 'index_cap_low_ratio',
                                    DEFAULT_CAP_LOW_RATIO),
        'other_ratio': _resolve_ratio(config, 'index_cap_other_ratio',
                                      DEFAULT_CAP_OTHER_RATIO),
        # ★【2026-09-30 用户要求 ✓】规则2 的**附加条件** ✓（`收盘 > MA{ma_period}` ✓）
        #   ⚠️ 放进 rules ✓ ⇒ `index_position_cap(..., rules=…)` 的调用方**也一并生效** ✓
        #     （否则"传 rules 时静默丢掉新条件"✗ —— 那正是最难查的一类不一致 ✗✓）
        'low_require_above_ma': resolve_cap_low_require_above_ma(config),
        'ma_period': resolve_cap_ma_period(config),
        # ★★【2026-10-09 用户要求 ✓（REQ-2026-011）】**规则1 的「多头」条件** ✗→✓
        #   ⚠️ 同样**放进 rules** ✓ ⇒ `index_position_cap(..., rules=…)` 的调用方**也一并生效** ✓
        #     （否则"传 rules 时静默丢掉新条件"✗ —— 与 `low_require_above_ma` 同一处理 ✓）。
        #   ⚠️ 唯一**例外**：**兜底⇒板块回退**那条路会**显式覆盖**成 `False` ✗✓
        #     （见 `_board_index_cap` ✓ —— 用户 2026-10-09："不改兜底回退的条件" ✓）。
        'high_allow_bull': resolve_cap_high_allow_bull(config),
        # ★★【2026-11-03 用户要求 ✓】**规则1 改为只看 ret60** ✗→✓
        #   `ADX>25 ∧ ret60 > floor` ✓（floor 默认 -5% ✓）
        'ret60_floor': _num('index_cap_ret60_floor', DEFAULT_CAP_RET60_FLOOR),
        # ★【2026-11-03 用户要求 ✓】**规则1 的反转通道**：`close > MA10`
        #   ⇒ `ret60` 不达标时，若已站上 MA10 ⇒ **也放行**（更早抓到反转 ✓）
        'ret60_ma_period': _int('index_cap_ret60_ma_period', 10, 2, 250),
    }


def index_position_cap(signal_date, config: Optional[Dict] = None,
                       index_code: Optional[str] = None,
                       dir_mode: Optional[str] = None,
                       rules: Optional[Dict] = None,
                       allow_bull: Optional[bool] = None,
                       require_up_days: int = 0) -> Dict:
    """**当日仓位上限** —— 2026-12-15 七态判定（替换旧 v2.2/legacy 口径）

    判定唯一实现：`utils/regime7_state.py`（全A `000985.CSI` 或配置指数）。
    返回七态字段（`state/direction/phase/position_cap/allow_buy/allow_add/force_clear/...`）
    并保留旧消费方兼容字段（`cap/rule/rule_id/adx/dir/state_date/dir_bull/...`）。

    ⚠️ 旧形参 `dir_mode/rules/allow_bull/require_up_days` 仅为签名兼容保留，不再影响判定。
    """
    return _index_regime7_position_cap(signal_date, config, index_code=index_code)


def index_position_cap_gate(signal_date, current_ratio,
                            config: Optional[Dict] = None,
                            stock_code: str = '', **kw) -> Dict:
    """七态仓位上限闸门（替换原 v2.2 闸门）

    2026-12-15 用户口径（★2026-12-17 更新：明确·空三态禁用）：
      · 开新仓：七态 allow_buy 且 当前持仓 < 仓位上限；
      · 加仓（`is_add=True`）：仅明确·多·萌芽/明确·多·趋势加强允许（★2026-12-18），且**不受仓位上限控制**；
      · 缺数据/未启用/上限 0% ⇒ 保守拒绝；
      · 逐日交易链路口径已于 MVP4 改为日级决策 `regime7_daily_decision`，
        本函数保留给兼容调用方与单测。
    """
    is_add = bool(kw.pop('is_add', False))
    out = {'passed': True, 'skipped': True, 'reason': '', 'cap': None,
           'rule': '', 'ratio': None, 'adx': None, 'dir': '', 'state': '',
           'state_date': '', 'allow_buy': True, 'allow_add': True,
           'allow_new_position_today': True, 'allow_add_today': True,
           'force_clear': False, 'error': ''}
    if not is_index_position_cap_enabled(config):
        out['reason'] = '未启用 ✓'
        return out
    cap = index_position_cap(signal_date, config, **kw)
    try:
        ratio = float(current_ratio)
        if ratio != ratio:
            ratio = None
    except (TypeError, ValueError):
        ratio = None
    cap_val = float(cap.get('cap') or 0.0)
    out.update({
        'skipped': False, 'cap': cap_val, 'position_cap': cap_val,
        'rule': cap.get('rule') or '', 'ratio': ratio,
        'adx': cap.get('adx'), 'dir': cap.get('dir') or '',
        'state': cap.get('state') or '', 'state_date': cap.get('state_date') or '',
        'allow_buy': bool(cap.get('allow_buy')),
        'allow_add': bool(cap.get('allow_add')),
        'allow_new_position_today': False, 'allow_add_today': False,
        'force_clear': bool(cap.get('force_clear')),
        'error': str(cap.get('error') or ''),
    })
    if out['error']:
        out['passed'] = False
        out['reason'] = f"{out['error']} ⇒ 保守拒绝 ✓"
        return out
    if is_add:
        out['passed'] = bool(out['allow_add'])
        out['allow_add_today'] = bool(out['allow_add'])
        out['reason'] = (
            f"七态={out['state']} ⇒ 允许加仓 ✓（不受仓位上限控制 ✓）" if out['passed']
            else f"七态={out['state']} ⇒ 禁止加仓 ✗（强制清仓日）")
        return out
    allow_new = bool(out['allow_buy'] and ratio is not None and ratio < cap_val)
    out['allow_new_position_today'] = allow_new
    if not out['allow_buy']:
        out['passed'] = False
        out['reason'] = f"七态={out['state']} ⇒ 不允许开新仓 ✗；{out['rule']}"
        return out
    if ratio is None:
        out['passed'] = False
        out['reason'] = '持仓比例不可得 ✗ ⇒ 保守拒绝开新仓 ✓'
        return out
    if cap_val <= 0.0:
        out['passed'] = False
        out['reason'] = (f"仓位上限 {cap_val:.0%} ✗ ⇒ 不允许开新仓 ✓；"
                         f"七态={out['state']}；{out['rule']}")
        return out
    if ratio >= cap_val:
        out['passed'] = False
        out['reason'] = (f"持仓 {ratio:.2%} ≥ 仓位上限 {cap_val:.0%} ✗ ⇒ 停止开新仓 ✓"
                         f"（加仓不受限 ✓）；七态={out['state']}；{out['rule']}")
        return out
    out['passed'] = True
    out['reason'] = (f"七态={out['state']} ✓ 持仓 {ratio:.2%} < 上限 {cap_val:.0%} ✓ "
                     f"⇒ 允许开新仓 ✓")
    return out


def format_index_position_cap_result(gate: Dict) -> str:
    """压成一行 ✓（**通过 / 未通过 / 跳过** 都打 ✓ —— 与其它闸门同风格 ✓）"""
    if not gate:
        return '仓位上限 无结果 ✗'
    head = ('[通过]' if gate.get('passed')
            else ('[跳过]' if gate.get('skipped') else '[未通过]'))
    cap = gate.get('cap')
    cap_txt = '—' if cap is None else f'{float(cap):.0%}'
    ratio = gate.get('ratio')
    r_txt = '—' if ratio is None else f'{float(ratio):.2%}'
    return (f"仓位上限 {head} 持仓={r_txt} 上限={cap_txt} "
            f"（{gate.get('reason') or gate.get('rule') or 'OK ✓'}）")


def _describe_cap_params_v22(config: Optional[Dict] = None) -> str:
    """v2.2 参数摘要 ✓（**每档一行**：阈值 / 方向 / 均线 / 仓位 ✓；与旧口径分开展示 ✓）"""
    from utils.backtest_mode import is_explicit, preset as _preset
    r = resolve_v22_rules(config)
    _pres = _preset(config) or {}

    def _src(key: str) -> str:
        if is_explicit(key, config):
            return '配置'
        return '模式预设' if key in _pres else '内置默认'

    on = is_index_position_cap_enabled(config)
    ma_p = int(r['ma_period'])
    parts = []
    for t in r['tiers']:
        lo = '−∞' if t['min'] is None else f'{t["min"]:g}'
        hi = '+∞' if t['max'] is None else f'{t["max"]:g}'
        ma_txt = f' ∧ 收盘>MA{ma_p}' if t['ma'] else ''
        _disp = {'rule3': '规则3'}.get(str(t['name']), str(t['name']))
        if str(t['name']) == 'rule3' and not bool(r.get('rule3_enabled', True)):
            _disp += '（已停用 ✗）'          # ★【2026-11-12 ✓】逐条开关
        if str(t.get('pos')) == 'below_ma60':
            _disp += '（仅阶段底部：收盘<MA60）'
        elif str(t.get('pos')) == 'above_ma60':
            _disp += '（仅顶部：收盘>MA60）'
        parts.append(f'**{_disp}**: ADX∈[{lo},{hi}) ∧ '
                     f'{V22_DIR_LABEL.get(str(t["dir"]), t["dir"])}{ma_txt} '
                     f'⇒ {t["ratio"]:.0%}')
    _lg = r.get('legacy') or {}
    _lg_txt = ''
    if _lg:
        _r1_nm = '规则1' if _lg.get('high_enabled', True) else '规则1（已停用 ✗）'
        _r2_nm = '规则2' if _lg.get('low_enabled', True) else '规则2（已停用 ✗）'
        _lg_txt = (
            f'★ **{_r1_nm}**：{_lg["high_adx"]:g}<ADX<{_lg["high_adx_upper"]:g}'
            f' ∧ 连续≥{int(_lg["high_min_days"])}天 ∧ 门槛日递增 ∧ dir↑'
            f' ∧ (ret60>{100 * _lg["ret60_floor"]:+.1f}% 或 收上MA{int(_lg["ret60_ma_period"])})'
            f' ⇒ {_lg["high_ratio"]:.0%} | '
            f'★ **{_r2_nm}**：ADX<{_lg["low_adx"]:g} ∧ 连续≥{int(_lg["low_min_days"])}天'
            f' ∧ dir↑' + (f' ∧ 收盘>MA{ma_p}' if _lg.get('low_require_above_ma') else '')
            + f' ⇒ {_lg["low_ratio"]:.0%} | ')
    return (f'enable_index_position_cap={on}（{_src("enable_index_position_cap")} ✓） | '
            + _lg_txt
            + ' | '.join(parts)
            + f' | 其他（未落入任何档 / 缺数据）⇒ {r["other_ratio"]:.0%}'
            + ('（**不允许开仓** ✓）' if r['other_ratio'] <= 0 else '')
            + ' | 求值 **规则1 → 规则2 → 规则3** ✓（都不满足 ⇒ 其他档 ✓）'
            + ' | 持仓 ≥ 上限 ⇒ **停开新仓** ✓（加仓不受限 ✓）')


def _describe_regime7_params(config: Optional[Dict] = None) -> str:
    """七态参数一行摘要（模式 + 阈值 + 七态仓位上限 + 权限口径）"""
    from utils.backtest_mode import is_explicit
    r = resolve_regime7_rules(config)
    on = is_index_position_cap_enabled(config)
    cap_bits = []
    for state, _key, _default in REGIME7_STATE_CAPS:
        cap_bits.append(f"{state}={r[state]:.0%}")
    src = '配置' if is_explicit('enable_index_position_cap', config) else '内置/模式预设'
    return (
        f"模式=七态判定（替换旧 v2.2） | enable_index_position_cap={on}（{src}） | "
        f"ADX阈值={r['adx_threshold']:g} DI死区={r['di_deadband']:g} "
        f"DI确认={r['di_confirm_days']}日 状态确认={r['state_confirm_days']}日 | "
        f"价格窗口={r['price_lookback']}日 ±{r['price_band']:.1%} MA={r['ma_period']} | "
        + ' '.join(cap_bits) +
        " | 开新仓：仅多萌芽/多加强 ∧ 持仓<上限 | 加仓：仅多萌芽/多加强且不受上限 | "
        "强制清仓：任一明确·空态（萌芽/趋势加强/趋势减弱；停牌/跌停豁免，仅状态持续时重试）"
    )


def describe_index_position_cap_params(config: Optional[Dict] = None) -> str:
    """**仓位上限参数一行摘要**（七态判定；打真生效值 + 来源）"""
    try:
        return _describe_regime7_params(config)
    except Exception as e:                   # 纯日志 ⇒ 绝不抛
        return f'（仓位上限参数读取失败 ✗({e})）'


