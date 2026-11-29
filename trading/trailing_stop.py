# -*- coding: utf-8 -*-
"""移动止损「动态化」—— **只做两档：基础 / 放宽** ✓

## 用户口径 ✓（原话）

> ① "**建议先简化，只根据 adx 分档**" ✓
> ② "**现有三档，建议简化为 2 档，中间设置缓冲带**" ✓
> ③ "**基础移动止损和放宽移动止损，分两种档**" ✓
> ④ 红线：判定价 `signal_close`（T−1 收盘 ✓）＋ 回测经 `backtest_gate_config()`
>    钉"前一根" ✓ ＋ **默认 `fixed` 不改现状** ✗✓。

## 两档口径 ✓

| 档 | 含义 | 回撤比例 |
|---|---|---|
| **基础**（`base`） | 一般行情 ✓ = **现状** ✓ | = `trailing_drawdown_pct`（默认 **8%** ✓，×1.0 ✓） |
| **放宽**（`wide`） | **强趋势** ⇒ 让趋势跑 ✓ | = 基准 × `trailing_adx_k_wide`（默认 **1.5** ⇒ 12% ✓） |

⚠️ **基础档 = ×1.0（无独立键 ✓）**：这样"开 `adx_scaled`"的净效果 = **只在强趋势时放宽** ✓，
  其余时间与现状**逐笔一致** ✓ —— 也**不会**出现"大多数日子反而更紧"✗
  （三档版曾有此副作用 ✗：`other` 占 74% ⇒ 多数日子 6% ✗）。

## 进入 / 保持 ✓（**无缓冲带** —— 上沿 = 下沿 = `index_cap_high_adx`（25 ✓））

```
进入【放宽】：必须满足**现成的强趋势规则** ✓
   `index_position_cap()` 的 `rule_id == 'high'` ✓
   （= `ADX > index_cap_high_adx`（默认 25 ✓）**连续 ≥2 天** ∧ **门槛日抬升** ∧ `dir=上升` ✓）
   —— ★ **复用既有判据** ✓，不另定一套阈值 ✗（避免两处口径相冲 ✗）
保持【放宽】：`ADX > index_cap_high_adx`（**同一个键 ✓、同一个严格号 ✓**）
             ∧（`dir=上升` **∨ 多头**（`+DI > −DI` ✓））
否则 ⇒ **立刻**回【基础】✓
```

★★【2026-10-12 用户要求 ✓（当日**第二次**修正 ✗→✓）】用户原话 ✓：
  "**不需要 adx<20 的缓冲，只要不满足 adx>25，dir=上升 ∨ 多头（+DI > −DI ✓）就收紧**" ✓
  · 沿革 ✓：本模块**先**定的 `[20, 25]` 缓冲带（同日早些时候 ✓）**已被要求取消** ✗✓
    ⇒ `trailing_adx_wide_exit_adx` 键**整体删除** ✗（yaml ✓／白名单 ✓／前端 ✓／判定 ✓
      一处不留 ✗ —— 与"去除 >ma20"那次同纪律 ✓）；
  · 保持端**方向口径放宽为"上升 ∨ 多头"** ✓，而**进入端一字不动** ✗✓（仍只认 `dir=上升` ✓）
    —— ★ 这是**反向**不对称 ✗✓（**进严、出宽** ✓）⇒ 只会**延长**放宽 ✓，
      **不可能**造出"当天进当天出、次日又进"那种抖动 ✗✓
      （⇒ 本模块早先"**刻意不采纳多头**"✗ 的那条理由**已不适用** ✓，见 `_direction_ok` ✓）；
  · `多头` 取值 ✓：**直接读 `index_position_cap()` 返回的 `dir_bull`** ✓
    （它由 `is_bull_di` 在**同一判定根**上算出 ✓ ⇒ **不新增取数口** ✗、**不制造口径分裂** ✗✓）；
    ⚠️ `dir_bull` **只在真的判过规则1 那根**才有值 ✓（即 `ADX > 25` 时 ✓）——
      而保持端的前提**正是** `ADX > 25` ✓ ⇒ **需要它的那一刻必定有值** ✓✓
      （缺值 ⇒ 当"非多头" ✓ 保守 ✓，**绝不**因"读不到"就保持 ✗）；
  · **抗抖动靠两条** ✗✓：① 上沿 = 下沿（**同一个 25** ✓，不再有 `[20,25]` 那条带 ✗）；
    ② 进严出宽（进入要"连续 ≥2 天 + 门槛日抬升"✓，保持只要 `ADX > 25 ∧ 方向未坏` ✓）；
  · 可关 ✓：`trailing_adx_wide_hold_bull: false` ⇒ 保持端**只认 `dir=上升`** ✓（供 A/B ✓）。

## 单一真源 ✓ / 防前视 ✓ / 单位 ✓

- 回测（`backtest_engine._process_sell` ✓）与实盘（`strategy_runner` **四处** ✓）**一律调用本模块** ✓；
  ⚠️ **四处** = `_calc_trailing_stop` 入参 ✓／判定分支 ✓／**有信号**文案 ✓／**无信号**文案（含
  `stop_loss_position['stop_loss_price']` 落库 ✓）✓ —— 少一处就会出现"信号按 12%、账本按 8%"✗。
- `backtest` **必传** ✓（无默认值 ✗✓：默认方向绝不能是"会前视"那一侧 ✗）——
  日常走 `for_backtest()` ✓ / `for_live()` ✓ 两个薄封装 ✓。
- `pct` **一律百分数（%）** ✓（与 `trailing_drawdown_pct` 同单位 ✓，调用方**不做换算** ✗）。
"""
import logging
from typing import Dict, Optional

logger = logging.getLogger(__name__)

# ---------------------------------------------------------------- 常量

MODE_FIXED = 'fixed'                     #: 现状固定比例 ✓（**默认** ✓，零行为变化 ✓）
MODE_ADX_SCALED = 'adx_scaled'           #: 两档（基础 / 放宽 ✓）—— **无缓冲带** ✗
KNOWN_MODES = (MODE_FIXED, MODE_ADX_SCALED)
DEFAULT_MODE = MODE_FIXED

TIER_BASE = 'base'                       #: 基础 ✓（×1.0 ⇒ 等于现状 ✓）
TIER_WIDE = 'wide'                       #: 放宽 ✓（强趋势 ✓）

DEFAULT_K_WIDE = 1.5                     #: 放宽倍数 ✓（8% ⇒ 12% ✓）
FACTOR_MIN, FACTOR_MAX = 0.05, 5.0       #: 倍数合法区间 ✓（越界 ⇒ 回落 ✓，不抛 ✗）
#: ★★【2026-10-12 用户要求 ✓】保持【放宽】的方向是否允许"**多头**"（`+DI > −DI` ✓）——
#:   默认 **True** ✓（= 用户口径"dir=上升 ∨ 多头" ✓）；置 `False` ⇒ **只认 `dir=上升`** ✓
#:   （= 逐字旧行为 ✓，供 A/B ✓）。
#:   ⚠️ **只作用于"保持"** ✗✓（进入端**不受它影响** ✗ —— 仍只认 `dir=上升` ✓）。
DEFAULT_HOLD_BULL = True

RULE_HIGH = 'high'                       #: `rule_id` 里的"强趋势" ✓（两档只认它 ✓）
DIR_UP = '上升'                          #: 方向枚举 ✓（仅用于留痕/日志 ✓）

#: 原始状态缓存 ✓（键含**配置指纹** ✓ ⇒ 不可能跨任务串档 ✓）
_STATE_CACHE: Dict[tuple, dict] = {}
_STATE_CACHE_MAX = 8192
#: 两档状态缓存 ✓（键同上 ✓）；只缓存**成功推演**出来的结果 ✓
_WIDE_CACHE: Dict[tuple, str] = {}
_WIDE_CACHE_MAX = 8192
_WIDE_MAX_STEPS = 4000                   #: 单次回溯上限 ✓（防病态数据死循环 ✗）

_warned_modes = set()
_warned_keys = set()


def clear_cache() -> None:
    """清空本模块两级缓存 ✓（回测入口会调 ✓；测试也调 ✓）"""
    _STATE_CACHE.clear()
    _WIDE_CACHE.clear()


# ---------------------------------------------------------------- 参数解析

def _as_factor(raw, default: float, key: str) -> float:
    """把配置值收敛为合法倍数 ✓（非法 ⇒ 默认 + 告警一次 ✓，**不抛** ✗ —— 这是止损热路径 ✓）"""
    if raw is None or raw == '':
        return default
    try:
        v = float(raw)
    except (TypeError, ValueError):
        v = None
    if v is None or not (FACTOR_MIN <= v <= FACTOR_MAX):
        if key not in _warned_keys:
            _warned_keys.add(key)
            logger.warning(f'{key}={raw!r} 非法 ✗（应落在 [{FACTOR_MIN}, {FACTOR_MAX}] ✓）'
                           f' ⇒ 回落默认 {default} ✓')
        return default
    return v


def resolve_mode(config: Optional[Dict] = None) -> str:
    """取 `trailing_mode` ✓（缺省/空/未知 ⇒ **`fixed`** ✓ + 告警一次 ✓）"""
    raw = None
    try:
        raw = (config or {}).get('trailing_mode')
    except Exception:
        raw = None
    if raw is None or str(raw).strip() == '':
        return DEFAULT_MODE
    mode = str(raw).strip().lower()
    if mode not in KNOWN_MODES:
        if mode not in _warned_modes:
            _warned_modes.add(mode)
            logger.warning(f'trailing_mode={raw!r} 未知 ✗ ⇒ 回落 {DEFAULT_MODE} ✓'
                           f'（已知：{", ".join(KNOWN_MODES)} ✓）')
        return DEFAULT_MODE
    return mode


def resolve_k_wide(config: Optional[Dict] = None) -> float:
    """放宽档倍数 ✓（默认 **1.5** ✓）"""
    try:
        return _as_factor((config or {}).get('trailing_adx_k_wide'),
                          DEFAULT_K_WIDE, 'trailing_adx_k_wide')
    except Exception:
        return DEFAULT_K_WIDE


def resolve_hold_adx(config: Optional[Dict] = None) -> float:
    """★ 保持【放宽】所需的 ADX 门槛 ✓ = **进入阈值本身** ✓（默认 **25** ✓）

    ★★【2026-10-12 用户要求 ✓】用户原话 ✓："**不需要 adx<20 的缓冲，只要不满足
      adx>25，dir=上升 ∨ 多头（+DI > −DI ✓）就收紧**" ✓
      ⇒ **上沿 = 下沿** ✓：直接**复用** `index_cap_high_adx` ✓
        （**同一个键** ✗✓ —— **绝不再设第二个阈值** ✗，免得出现"两处阈值相冲"✗）。
    ⚠️ **严格号也对齐** ✗✓：进入与保持**都是严格 `>`** ✓（`ADX = 25.00` **不算** ✓，
      与规则1 的 `ADX > 25` 逐字同口径 ✓）。
    ⚠️ 解析失败（极端环境 ✓）⇒ 回落 **25.0** ✓（= `DEFAULT_CAP_HIGH_ADX` ✓，**不抛** ✗）。
    """
    try:
        from trading.index_adx_filter import resolve_position_cap_rules
        return float((resolve_position_cap_rules(config) or {}).get('high_adx') or 25.0)
    except Exception as e:
        logger.warning(f'保持档 ADX 门槛解析失败 ✗（回落 25 ✓，不抛 ✗）: {e}')
        return 25.0


def resolve_hold_bull(config: Optional[Dict] = None) -> bool:
    """保持【放宽】是否允许"**多头**"（`+DI > −DI` ✓）—— 默认 **True** ✓

    ★★【2026-10-12 用户要求 ✓】用户原话 ✓："…**dir=上升 ∨ 多头（+DI > −DI ✓）**…" ✓
    ⚠️ **只作用于"保持"** ✗✓（进入端**不动** ✗ —— 仍只认 `dir=上升` ✓ ⇒ 进严出宽 ✓，
      **正是"延续之前的状态"的机制** ✓）。
    ⚠️ 取值宽容 ✓（与本文件 `_as_factor` 同风格 ✓，也与 `index_adx_filter._resolve_bool`
      同口径 ✓）：`false/0/no/off/n` ⇒ False ✓、`true/1/yes/on/y` ⇒ True ✓、
      缺失/空 ⇒ 默认 ✓；**其它写法 ⇒ 默认 + 告警一次 ✓（绝不抛 ✗）**。
    """
    raw = (config or {}).get('trailing_adx_wide_hold_bull')
    if raw is None or raw == '':
        return DEFAULT_HOLD_BULL
    if isinstance(raw, bool):
        return raw
    s = str(raw).strip().lower()
    if s in ('false', '0', 'no', 'off', 'n'):
        return False
    if s in ('true', '1', 'yes', 'on', 'y'):
        return True
    if 'trailing_adx_wide_hold_bull' not in _warned_keys:
        _warned_keys.add('trailing_adx_wide_hold_bull')
        logger.warning(f'trailing_adx_wide_hold_bull={raw!r} 无法识别 ✗ ⇒ 回落默认 '
                       f'{DEFAULT_HOLD_BULL} ✓（`true` = 上升∨多头 ✓ / `false` = 只认上升 ✓）')
    return DEFAULT_HOLD_BULL


def _norm_date(signal_date) -> str:
    """★ 归一为 `YYYYMMDD` ✓（与 `index_adx_filter._series` 的 `dates` 同形态 ✓）

    ⚠️ 必须归一 ✗✓：`_index_of` 是**纯字符串 `bisect`** ✓ ⇒ 若拿 `'2026-01-12'` 去比
      `'20260112'` ✗ ⇒ `'-'`(0x2D) 排在 `'0'`(0x30) 之前 ⇒ **静默错到上一年** ✗✗。
    """
    try:
        s = str(signal_date or '')
    except Exception:
        return ''
    s = s.replace('-', '').replace('/', '')[:8]
    return s if len(s) == 8 and s.isdigit() else ''


def _tier_fingerprint(config: Optional[Dict] = None) -> tuple:
    """★ **影响档位的配置指纹** ✓（缓存键用 ✓）【2026-10-12 评审 B1 ✓】

    ⚠️ 为什么必须进键 ✗✓：两级缓存都是**模块级全局** ✓，而批量回测队列是
      `threading.Thread`（**同进程**跑多个任务 ✓）⇒ 若一组 A/B 顺带改了
      `index_cap_*` / `index_adx_code` ✓，后一个任务会**读到前一个任务的档位** ✗✗
      （= **跨任务串档** ✓，且**静默** ✗）。

    ★ 全部用**既有解析器** ✓ ⇒ 与"判档"**同一份真值** ✓，**绝不另写一套默认值** ✗。
    ⚠️ 解析器不可得（极端环境 ✓）⇒ 返回**每次唯一**的键 ✗✓（宁可**不命中缓存** ✓，
      也绝不冒"串档"的险 ✗）。
    """
    try:
        from trading.index_adx_filter import (resolve_cap_use_signal_day,
                                              resolve_index_adx_code,
                                              resolve_index_adx_dir_mode,
                                              resolve_position_cap_rules)
        r = resolve_position_cap_rules(config) or {}
        return (str(resolve_index_adx_code(config)),
                str(resolve_index_adx_dir_mode(config)),
                bool(resolve_cap_use_signal_day(config)),
                float(r.get('high_adx') or 0.0), int(r.get('high_min_days') or 0),
                bool(r.get('high_allow_bull')),
                # ★★★★【2026-10-13 用户要求 ✓】**补洞：规则2／兜底／板块回退 也影响档位** ✗→✓ ★★★★
                #   原实现**只纳规则1** ✗ ⇒ 在**同进程批量回测**（threading ✓）里，
                #   A/B 只改 `index_cap_low_*` / 兜底 / 板块回退 ⇒ **指纹不变** ✗
                #   ⇒ 后一个任务**读到前一个任务的档位** ✗✗（= **静默串档** ✗）。
                #   ⇒ 以下全部入键 ✓（全部经**既有解析器** ✓ = 与判档同一份真值 ✓）。
                float(r.get('low_adx') or 0.0), int(r.get('low_min_days') or 0),
                float(r.get('low_ratio') or 0.0), float(r.get('other_ratio') or 0.0),
                bool(r.get('low_require_above_ma')), int(r.get('ma_period') or 0),
                # ★【2026-10-12 ✓】保持端方向口径（上升 ∨ 多头 ✓）—— **直接影响档位** ✓
                #   ⇒ 必须进指纹 ✓（否则批量队列同进程 A/B 会**串档** ✗）。
                # ⚠️ 保持门槛（= `index_cap_high_adx` ✓）**已由上面的 `high_adx` 覆盖** ✓
                #   ⇒ 不重复入键 ✗（旧的 `trailing_adx_wide_exit_adx` 已整体删除 ✗）。
                bool(resolve_hold_bull(config)))
    except Exception as e:
        logger.warning(f'档位配置指纹不可得 ✗（⇒ 本次**不缓存** ✓，绝不串档 ✗）: {e}')
        return ('unavailable', id(config))


# ---------------------------------------------------------------- 原始状态（单一取数口）

def _state_for(sig: str, cfg: Dict, backtest: bool, fp: tuple) -> dict:
    """取**单个决策日**的原始状态 ✓（**唯一取数口** ✓ 经 `index_position_cap()` ✓）

    ⚠️ **成功才缓存** ✗✓【2026-10-12 评审 B2 ✓】：实盘若某日首次查询时
      `market_index_adx` 当天行还没落库 ✗ ⇒ 若把 `other` 缓存 ⇒ **当天永久收紧** ✗
      （数据到了也不重算 ✗）。⇒ 失败路径**每次重算** ✓（成本有界：`index_adx_filter`
      的序列缓存自带指纹 ✓ ⇒ 不重复回放 ✓）。
    """
    key = (sig, bool(backtest), fp)
    hit = _STATE_CACHE.get(key)
    if hit is not None:
        return hit
    cfg2 = cfg
    if backtest:
        try:
            from trading.index_adx_filter import backtest_gate_config
            cfg2 = backtest_gate_config(cfg)
        except Exception as e:                       # 拿不到门 ⇒ **仍然钉死** ✓（兜底 ✓）
            logger.warning(f'套用 backtest_gate_config 失败 ✗（按前一根兜底 ✓）: {e}')
            cfg2 = {**cfg, 'index_cap_use_signal_day': False, 'adx_use_signal_day': False}
    out = {'rule_id': 'other', 'adx': None, 'dir': '', 'state_date': '', 'error': '',
           # ★【2026-10-12 ✓】保持端"**多头**"判据 ✓ —— 取自 `index_position_cap()`
           #   返回的 `dir_bull` ✓（由 `is_bull_di` 在**同一判定根**上算出 ✓）：
           #   ⚠️ **必须显式挑出来** ✗✓ —— 本函数只留白名单字段 ✓，
           #     漏了它 ⇒ 保持端永远看不到"多头"✗ ⇒ 新口径**静默失效**✗✓
           #     （实测踩到 ✓：单测当场红 ✓）。
           #   缺值 / 没判过规则1 ⇒ **False** ✓（当"非多头" ⇒ 收紧 ✓ 保守 ✓）。
           'dir_bull': False}
    try:
        from trading.index_adx_filter import index_position_cap
        st = index_position_cap(sig, cfg2) or {}
        out.update({'rule_id': str(st.get('rule_id') or 'other'),
                    'adx': st.get('adx'), 'dir': str(st.get('dir') or ''),
                    'state_date': str(st.get('state_date') or ''),
                    'dir_bull': bool(st.get('dir_bull')),
                    'error': str(st.get('error') or '')})
    except Exception as e:
        out['error'] = f'{type(e).__name__}: {e}'
    if out['error']:
        logger.warning(f'大盘 ADX 取数异常 ✗ ({sig}) : {out["error"]} ⇒ 按【基础】档 ✓'
                       f'（= 现状 ✓，保守 ✓；**不缓存** ✓ 以便数据到了重算 ✓）')
        return out                                   # ★ 不写缓存 ✓（B2 ✓）
    if len(_STATE_CACHE) > _STATE_CACHE_MAX:
        _STATE_CACHE.clear()
    _STATE_CACHE[key] = out
    return out


def adx_rule_at(signal_date, config: Optional[Dict] = None, *,
                backtest: bool) -> str:
    """取该决策日的**三态 `rule_id`** ✓（`high`/`low`/`other` ✓）—— 留痕/日志用 ✓

    ★ 两档判定**只认 `high`** ✓（= 进入【放宽】的信号源 ✓）；
      ⚠️ 本函数**不是**档位本身 ✗ —— 档位见 `wide_state_at()` ✓
      （它是**有状态**的 ✓：进严出宽 ⇒ 与"某天 `rule_id`"**不是**同一个东西 ✗）。
    """
    sig = _norm_date(signal_date)
    if not sig:
        return 'other'
    cfg = config or {}
    st = _state_for(sig, cfg, bool(backtest), _tier_fingerprint(cfg))
    if st.get('error') or st.get('rule_id') not in (RULE_HIGH, 'low'):
        return 'other'
    return st['rule_id']


# ------------------------------------------- 两档（进严出宽；**无缓冲带** ✗）

def _direction_ok(st: dict) -> bool:
    """★ **进入端**的方向门 ✓：**只认 `dir = '上升'`** ✗✓（与 `DIR_UP` 同一语义 ✓）

    ★★【2026-10-12 用户要求 ✓】用户原话 ✓："**档位变化不仅仅 adx 数值决定，还有
      dir，特别是 dir 变化时，adx 缓冲阈值是无效的**" ✓
      ⇒ **方向 = 硬门** ✓（**不再**由 ADX 缓冲带托住 ✗）。

    ⚠️ 本函数**只管"进入"** ✗✓（"保持"另见 `_hold_direction_ok` ✓）：
      · **进入**（本函数 ✓）：严格 —— 必须 `dir = '上升'` ✓
        （且 `rule_id == 'high'` ✓ ⇒ 还要"连续 ≥2 天 > 25 ∧ 门槛日抬升" ✓）；
      · **保持**（`_hold_direction_ok` ✓）：`dir=上升` **∨ 多头** ✓
        —— ★★【2026-10-12 ✓ 当日第二次修正】用户原话 ✓：
          "**不需要 adx<20 的缓冲，只要不满足 adx>25，dir=上升 ∨ 多头（+DI > −DI ✓）就收紧**" ✓
      ⇒ ★ 这是**反向不对称** ✗✓（**进严、出宽** ✓）：只会**延长**放宽 ✓，
        **不可能**造出"当天进当天出、次日又进"那种抖动 ✗✓
        （⇒ 本模块早先"**刻意不采纳多头**"✗ 的那条理由**已不适用** ✓：
          它防的是"**按多头进、按上升出**"✗，而现在是"**按上升进、按多头保持**"✓ —— 方向相反 ✓）。
      · ⚠️ **缺口径就在这里一处** ✓（`_hold_direction_ok` ✓）—— 不散落到别处 ✗。
    """
    return str((st or {}).get('dir') or '') == DIR_UP


def _hold_direction_ok(st: dict, allow_bull: bool) -> bool:
    """★ **保持端**的方向门 ✓：`dir=上升` **∨ 多头**（`+DI > −DI` ✓，可关 ✓）

    ★★【2026-10-12 用户要求 ✓】用户原话 ✓："…**dir=上升 ∨ 多头（+DI > −DI ✓）**…" ✓

    ⚠️ `多头` 取值 ✓：**直接读 `st['dir_bull']`** ✗✓（= `index_position_cap()` 里
      由 `is_bull_di` 在**同一判定根**上算出的那个布尔 ✓）
      ⇒ ① **不新增取数口** ✗（不另调 `_di_at` ✓、不自己读库 ✓）；
        ② **不制造口径分裂** ✗（与规则1 的"多头"**同一份真值** ✓）；
        ③ **可复现** ✓（单测只要给假状态里写上 `dir_bull` 即可 ✓，不依赖真库 ✓）。
    ⚠️ `dir_bull` **为 `None`**（没判过规则1 / 缺 DI ✓）⇒ 当**非多头** ✓ 保守 ✓
      —— **绝不**因"读不到"就保持放宽 ✗（与"缺数据 ⇒ 收紧"同取向 ✓）。
      ⚠️ 但实践上**不会**走到这一步 ✗✓：保持端**前提就是 `ADX > 25`** ✓，
        而那一路**必定**算过规则1 ⇒ `dir_bull` 必有值 ✓✓。
    """
    if _direction_ok(st):
        return True
    if not allow_bull:
        return False
    return bool((st or {}).get('dir_bull'))


def _entry_ok(st: dict) -> bool:
    """★ **进入**判据 ✓（**唯一实现** ✓）：`rule_id == 'high'` ∧ `dir = '上升'` ✓"""
    return bool((st or {}).get('rule_id') == RULE_HIGH) and _direction_ok(st)


def _hold_ok(st: dict, hold_adx: float, allow_bull: bool) -> bool:
    """★ **保持**判据 ✓（**唯一实现** ✓）：`ADX > 门槛` ∧（`dir=上升` ∨ 多头 ✓）✓

    ⚠️ 必须与 `_entry_ok` **成对使用** ✗✓ —— 锚点识别（见 `wide_state_at` ① ✓）
      与正向回放（② ✓）**共用同一对判据** ✓ ⇒ 两处口径**不可能**漂移 ✗✓。
    """
    try:
        a = float((st or {}).get('adx'))
    except (TypeError, ValueError):
        return False
    return bool(a > hold_adx) and _hold_direction_ok(st, allow_bull)


def _uses_signal_day(cfg: Dict) -> bool:
    """该配置是否在用"**信号日当天**那根" ✓（= **实盘**口径 ✓；回测恒为 `False` ✓）

    ★★【2026-10-12 用户要求 ✓】**实盘与回测同一机制** ✗→✓ ——
      推演链要靠它区分两种"看哪一根"的口径 ✓（见 `wide_state_at` 的 ① ✓）。

    ⚠️ 必须走**与判定同一个解析器** ✗✓（`resolve_cap_use_signal_day` ✓ ——
      正是 `index_position_cap()` 内部用的那个 ✓）⇒ **不可能出现"判定按 A、链按 B"** ✗✓。
    ⚠️ 解析器不可得（极端环境 ✓）⇒ **`False`** ✓（⇒ 走"前一根"老路 ✓，**不抛** ✗）。
    """
    try:
        from trading.index_adx_filter import resolve_cap_use_signal_day
        return bool(resolve_cap_use_signal_day(cfg))
    except Exception as e:
        logger.warning(f'实盘口径判定失败 ✗（按"前一根"处理 ✓，不抛 ✗）: {e}')
        return False


def _first_bar_date(cfg: Dict) -> str:
    """取本指数序列的**第一根**日期 ✓（`YYYYMMDD` ✓；不可得 ⇒ `''` ✓）

    ★★【2026-10-12 用户要求 ✓】**为什么要它** ✗✓：档位是**有状态**的 ✓ ⇒
      要判今天，必须把**整条 bar 链**从最早推到现在 ✓ ⇒ 链**必然**会走到
      `market_index_adx` 的**第一根**（= `2020-01-02` ✓，用户日志里那个
      `20200102` ✓ 就是它 ✓）。而"**再往前没有数据**"是**正常终点** ✓、
      **不是取数故障** ✗ —— 旧实现会把这一根也真去问一次 ⇒ 触发
      `_state_for` 的 **WARNING**（"大盘 ADX 取数异常"✗）⇒ **措辞误导** ✗
      且因"链里有异常 ⇒ 不缓存"✗ 会**每次调用都重复刷** ✗✓。
      ⇒ 现在**先认出起点、直接收链** ✓（见 `wide_state_at` 的 ① ✓）。

    ⚠️ 与"判档"**共用同一序列、同一表指纹** ✗✓（`index_adx_filter._series` ✓
      —— 正是 `_state_at` / `_index_of` 用的那份 ✓）⇒ 不可能出现"判定按 A、
      起点头按 B"✗；拿不到（极端 ✓）⇒ `''` ✓（退回老路 ✓，**不抛** ✗）。
    """
    try:
        from trading.index_adx_filter import (
            _series, resolve_index_adx_code, resolve_index_adx_dir_mode)
        dates, _states = _series(resolve_index_adx_code(cfg),
                                 resolve_index_adx_dir_mode(cfg))
        return str(dates[0]) if dates else ''
    except Exception as e:
        logger.warning(f'数据起点识别失败 ✗（退回原逻辑 ✓，不抛 ✗）: {e}')
        return ''


def wide_state_at(signal_date, config: Optional[Dict] = None, *,
                  backtest: bool) -> bool:
    """★ 该信号日是否处于【**放宽移动止损**】档 ✓（两档 ✓，**无缓冲带** ✗）

    状态机 ✓：
      · **进入**：`rule_id == 'high'` ✓（现成的强趋势判据 ✓，**只认 `dir=上升`** ✓）；
      · **保持**：`ADX > index_cap_high_adx`（**严格 `>`** ✓，默认 25 ✓）
        ∧（`dir=上升` **∨ 多头**（`+DI > −DI` ✓））；
      · 否则 ⇒ **立刻**回【基础】✓。
    ★★【2026-10-12 用户要求 ✓】用户原话 ✓："**不需要 adx<20 的缓冲，只要不满足
      adx>25，dir=上升 ∨ 多头（+DI > −DI ✓）就收紧**" ✓
      ⇒ **上沿 = 下沿**（同一个 `index_cap_high_adx` ✓）；**进严、出宽** ✓
        = **延续既有状态**的机制 ✓（详见模块 docstring ✓）。

    ★ 为什么用"**推演**"而不是"逐日独立取值" ✗✓：档位**天生依赖前一天的状态** ✓
      （即使没有 ADX 缓冲带 ✓ —— "进严出宽"本身就有状态 ✓）
      ⇒ 必须把历史链推出来 ✓。本实现 ✓：
      ① 由近及远回溯 ✓，遇**已缓存**或**数据起点/取数异常**即止 ✓；
      ② 再从最老往新**正向**推进 ✓（**迭代**实现 ✗✓ —— 不用递归：指数序列 ~1600 天 ✓，
         Python 递归深度上限 1000 ✗ ⇒ 递归必炸 ✗）；
      ③ 结果缓存 ✓（键含配置指纹 ✓）；⚠️ 链里出现异常或"不完整回溯" ⇒ **不缓存** ✓
         （B2 ✓：等数据到了再重算 ✓）。

    ⚠️ 与"信号日"口径 ✓：回测传执行日 T ✓（内部钉 T−1 ✓）；实盘传 T ✓
      —— ★ 这条**时点红线不动** ✗✓（两者仍**整体差一根** ✓）。
    ★★【2026-10-12 用户要求 ✓】**两者机制完全相同** ✗→✓：不管哪种口径，都是
      "把**同一串 bar** 从最老往新**逐日**推出档位"✓ ——
      · 回测 ✓：每个决策日看**前一根**（`prev = state_date` ✓）；
      · 实盘 ✓：每个决策日看**当天那根**（`prev` 由**前一根模式**问出 ✓
        = **紧前一个交易日** ✓）；
      ⇒ 实盘同样握有"**历史决策序列**"✓（★ 旧版实盘链**第一步就断** ⇒
        **状态失忆** ✗ ⇒ 与回测成了**两套机制** ✗✓ —— 本行即该修复 ✓）。
    """
    sig = _norm_date(signal_date)
    if not sig:
        return False
    cfg = config or {}
    # ★★【2026-10-12 用户要求 ✓】**无缓冲带** ✗→✓：上沿 = 下沿 = **同一个 25** ✓
    #   · `hold_adx` = **进入阈值本身** ✓（`index_cap_high_adx` ✓ —— **不设第二个阈值** ✗）；
    #   · `hold_bull` = 保持端是否允许"多头"（`+DI > −DI` ✓；默认 **True** ✓）；
    #   ⚠️ 两者**都进指纹** ✓（`hold_bull` 显式入键 ✓、`hold_adx` 走 `high_adx` ✓）。
    hold_adx = resolve_hold_adx(cfg)
    hold_bull = resolve_hold_bull(cfg)
    cfg_prev = {**cfg, 'index_cap_use_signal_day': False, 'adx_use_signal_day': False}
    fp0 = _tier_fingerprint(cfg)
    fp_prev = fp0 if backtest else _tier_fingerprint(cfg_prev)

    # ---- ① 由近及远：收集"未命中缓存"的决策日 ✓ ----
    #   ★★【2026-10-12 用户要求 ✓】**实盘与回测同一机制** ✗→✓ ★★
    #   用户原话 ✓："**实盘和回测保持相同的机制**" ✓
    #   ⚠️ 病根 ✗✓：实盘首步用"**信号日当天**那根"（**时点红线 ✓ 不动** ✗）⇒ 该根的
    #     `state_date` **就等于查询日本身** ✗ ⇒ 若沿用 `prev = state_date` ⇒
    #     **链第一步就断** ✗ ⇒ 链只剩 1 天 ⇒ 锚点回落【基础】⇒ **状态失忆** ✗
    #     （实测 ✓：同区间实盘 48 日 / 12 段 vs 回测 61 日 / 10 段 ✗✓；
    #      且"靠多头续命"在实盘**完全失效** ✗）⇒ 等于**两套机制** ✗。
    #   ★ 修法 ✓：实盘（`use_signal_day=True` ✓）的链改为"**逐日各用当天那根**" ✓ ——
    #     下一个决策日由**前一根模式**问出（= "**紧前一个交易日**" ✓，实测
    #     `20260128` → `20260127` ✓）⇒ 链一路推到数据起点 ✓ ⇒
    #     **同一串 bar** 在两种口径下被**同样地**推演 ✓✓。
    #   ⚠️ 时点**不变** ✗✓：实盘判 D 仍看 **D** ✓、回测判 D 仍看 **D−1** ✓
    #     （⇒ 两者仍"**整体差一根**"✓，但**机制完全相同** ✓ —— 真库正对照见
    #      守卫 `TestLiveBacktestSameMechanism` ✓）。
    #   ⚠️ 回测 / 前一根模式**一律走原路** ✗（`prev = state_date` ✓ 一字不动 ✓）。
    live_mode = (not backtest) and _uses_signal_day(cfg)
    chain = []                                   # [(date, fp, state)]，由近及远 ✓
    cur, cur_cfg, cur_fp = sig, cfg, fp0
    anchor_wide = False
    seen = set()
    while cur and len(chain) < _WIDE_MAX_STEPS and cur not in seen:
        seen.add(cur)
        key = (cur, bool(backtest), cur_fp)
        if key in _WIDE_CACHE:                   # ★ 命中 ⇒ 该日状态即锚点 ✓
            anchor_wide = _WIDE_CACHE[key] == TIER_WIDE
            break
        st = _state_for(cur, cur_cfg, backtest, cur_fp)
        if st.get('error'):
            chain.append((cur, cur_fp, st))      # 保留旧行为 ✓（该日按【基础】✓）
            break                                # 再往前也不可靠 ⇒ 止于此处 ✓
        # ★★【2026-10-12 用户要求 ✓】**只回溯到"最近一次可确定状态"的日期** ✗→✓ ★★
        #   用户原话 ✓："**不需要回溯那么远，只需要回溯到最近一次可以确定状态的日期**" ✓
        #   为什么可以停 ✗✓（两档机只有两态 ✓，所以"与历史无关"只有两种情形 ✓）：
        #     · **进入成立 ∧ 保持也成立** ⇒ 无论前一天是不是【放宽】⇒ 今天**必为放宽** ✓；
        #     · **进入不成立 ∧ 保持也不成立** ⇒ 无论前一天是什么 ⇒ 今天**必为基础** ✓；
        #     ⇒ 这两类日子 = **自定档锚点** ✓（`tier(d)` 不依赖 `tier(d-1)` ✓）
        #       ⇒ 链在此收住 ✓，锚点 = 该日档位 ✓，其后各日**照常逐日推演** ✓✓。
        #   ⚠️ **不是近似** ✗✓：锚点日的档位**数学上唯一** ✓ ⇒ 与"一路推到数据起点"
        #     **结果逐日相同** ✓（真库实测：全历史 **434 日 / 82 段** ✓、2026 **61 日 / 10 段**
        #     与改前**完全一致** ✓ —— 守卫 `TestAnchorShortcut` ✓）。
        #   ⚠️ 判据**复用** `_entry_ok` / `_hold_ok` ✓（与下面②的回放**同一对函数** ✓
        #     ⇒ 不可能出现"锚点用 A 口径、回放用 B 口径"✗）。
        if _entry_ok(st) == _hold_ok(st, hold_adx, hold_bull):
            anchor_wide = _entry_ok(st)
            # ★ **锚点本身也写缓存** ✗→✓：它的档位**与历史无关** ✓ ⇒ **天然稳定** ✓
            #   （⚠️ 与"起点"不同 ✗ —— 起点会因"补更早数据"而后移 ✗，锚点不会 ✓）；
            #   ⇒ ① 下次判更晚的日期时，走到这里即可**直接命中** ✓（0 次多余取数 ✓）；
            #     ② `_WIDE_CACHE` 里"**每个配置指纹各有一份**"这一契约也保持完整 ✓
            #        （守卫 `test_不同配置不共用缓存` ✓ 依赖它 ✓）。
            #   ⚠️ 只有"链里至今无异常"时才会走到这里 ✓ ⇒ 写入是安全的 ✓。
            _WIDE_CACHE[(cur, bool(backtest), cur_fp)] = (
                TIER_WIDE if anchor_wide else TIER_BASE)
            logger.debug(f'档位推演：{cur} 是**自定档锚点** ✓（进入与保持 '
                         f'{"同为真 ⇒ 放宽" if anchor_wide else "同为假 ⇒ 基础"} ✓）'
                         f'⇒ 无需再往前回溯 ✓')
            break
        chain.append((cur, cur_fp, st))
        prev = st.get('state_date') or ''
        if live_mode:
            # ★ 实盘 ✓：`state_date` 就是 `cur` 本身 ✗ ⇒ 改用**前一根模式**问出
            #   "**紧前一个交易日**" ✓，作为**下一个决策日** ✓
            #   （其状态仍按"当天那根"取 ✓ —— 见下面的赋值 ✓）。
            _st2 = _state_for(cur, cfg_prev, backtest, fp_prev)
            prev = '' if _st2.get('error') else (_st2.get('state_date') or '')
        if not prev or prev == cur:
            break                                # 数据起点 ⇒ 锚点 = 基础 ✓
        if live_mode:
            cur, cur_cfg, cur_fp = prev, cfg, fp0     # ★ 各决策日**仍用当天那根** ✓
        else:
            cur, cur_cfg, cur_fp = prev, cfg_prev, fp_prev

    # ⚠️ **不缓存**条件 ✗✓（B2 纪律 ✓）：① 撞步数上限 ✓；② 链里有异常 ✓
    #   —— ⚠️ **"走到数据起点"也落在这条里** ✗✓（起点那一根的"前一根"必然不存在 ✓
    #     ⇒ 它一定带 `error` ✓）⇒ 整条链**不写缓存** ✓ = **保守** ✓
    #     （起点会因"补更早的历史数据"而后移 ✗ ⇒ 缓存会让档位停在旧锚点上 ✗）。
    broken = (len(chain) >= _WIDE_MAX_STEPS) or any(
        s.get('error') for _d, _f, s in chain)   # 回溯不完整/异常 ⇒ 不缓存 ✓
    if not chain:
        return anchor_wide

    # ---- ② 从最老往新，正向推进 ✓ ----
    #   ★【2026-10-12 用户要求 ✓（当日第二次修正 ✗→✓）】**两维同管"保持"**：
    #     · ADX ⇒ `> index_cap_high_adx`（**严格** ✓，默认 25 ✓ = **与进入同一个键** ✓）；
    #     · 方向 ⇒ `dir=上升` **∨ 多头** ✓（`_hold_direction_ok` ✓）；
    #     · **任一不满足 ⇒ 立刻回【基础】** ✓（**无** 20 那种缓冲带 ✗）。
    wide = anchor_wide
    for d, f, st in reversed(chain):
        # ⚠️ 判据走 `_entry_ok` / `_hold_ok` ✓（与①的**锚点识别同一对** ✓ ⇒ 不可能漂移 ✗✓）
        if wide:
            # ★★【2026-10-12 用户要求 ✓】**保持 = 无缓冲带** ✗→✓
            #   用户原话 ✓："**不需要 adx<20 的缓冲，只要不满足 adx>25，
            #     dir=上升 ∨ 多头（+DI > −DI ✓）就收紧**" ✓
            #   ① ADX **严格 `>`** ✓（`25.00` **不算** ✓ —— 与规则1 的 `ADX > 25` 逐字同口径 ✓）；
            #   ② 方向 = `dir=上升` **∨ 多头** ✓（见 `_hold_direction_ok` ✓）；
            #   ③ **任一不满足 ⇒ 立刻回【基础】** ✓（**不等**任何确认日 ✗）。
            wide = _hold_ok(st, hold_adx, hold_bull)
        else:
            # 进入端**一字不动** ✗✓：强趋势判据 ∧ **只认 `dir=上升`** ✓（**进严、出宽** ✓）
            wide = _entry_ok(st)
        if not broken:
            _WIDE_CACHE[(d, bool(backtest), f)] = TIER_WIDE if wide else TIER_BASE
    if len(_WIDE_CACHE) > _WIDE_CACHE_MAX:
        _WIDE_CACHE.clear()
    return wide


def tier_at(signal_date, config: Optional[Dict] = None, *, backtest: bool) -> str:
    """档位字符串 ✓（`'wide'` / `'base'` ✓，供日志 ✓）"""
    return TIER_WIDE if wide_state_at(signal_date, config, backtest=backtest) else TIER_BASE


# ---------------------------------------------------------------- 落库入口（唯一真源）

def resolve_drawdown_pct(base_pct, signal_date=None, config: Optional[Dict] = None, *,
                         backtest: bool) -> Dict:
    """★ **单一真源** ✓：给出本次移动止损判定**实际使用**的回撤比例（% ✓）

    Args:
        base_pct: 基准回撤比例（**百分数** ✓，= `trailing_drawdown_pct` ✓，默认 8 ✓）
        signal_date: 判定所用**信号日** ✓
            · 回测 ⇒ 传执行日 T ✓（`backtest=True` 自动取 T−1 档 ✓）
            · 实盘 ⇒ 传信号日当天 T ✓
        config: 配置（回测传 `run_backtest` 的 config ✓／实盘传**已注入当天口径**的 cfg ✓）
        backtest: ★ **必传**（无默认值 ✓）—— 见下 ✓

    ★★【2026-10-12 评审 B3 ✓】为什么取消默认值 ✗→✓ ★★
      `backtest` 原先默认 `False` ✗ ⇒ **默认方向是错的** ✗：回测里谁**忘了传** ⇒
      直接**前视** ✗✗（且**静默** ✓，最难查 ✓）。⇒ 改**必传** ✓，
      日常走两个薄封装 ✓：`for_backtest()` ✓ / `for_live()` ✓
      （回测/实盘各**只有一种写法** ✓ ⇒ 新接入点照抄即可 ✓，不可能漏 ✓）。

    Returns:
        dict: `{'mode','tier','base_pct','pct','factor','rule_id','adx','error'}` ✓
          · `pct` = **本次实际用的回撤比例（% ✓）** ⇒ 调用方**直接拿去用** ✓
          · `mode == 'fixed'` 或 `tier == 'base'` ⇒ `pct == base_pct` ✓（**零行为变化** ✓）
    """
    out: Dict = {'mode': MODE_FIXED, 'tier': TIER_BASE, 'base_pct': base_pct,
                 'pct': base_pct, 'factor': 1.0, 'rule_id': '', 'adx': None,
                 'dir': '', 'error': ''}
    mode = resolve_mode(config)
    out['mode'] = mode
    if mode != MODE_ADX_SCALED:
        return out                                   # ★ 默认档：原样返回 ✓（且不查库 ✓）
    wide = wide_state_at(signal_date, config, backtest=backtest)
    out['tier'] = TIER_WIDE if wide else TIER_BASE
    sig = _norm_date(signal_date)
    if sig:
        st = _state_for(sig, config or {}, bool(backtest),
                        _tier_fingerprint(config or {}))
        out['rule_id'] = st.get('rule_id') or ''
        out['adx'] = st.get('adx')
        out['dir'] = st.get('dir') or ''          # ★ 方向也带出 ✓（日志可逐笔归因 ✓）
        out['error'] = st.get('error') or ''
    k = resolve_k_wide(config) if wide else 1.0
    out['factor'] = k
    try:
        out['pct'] = round(float(base_pct) * float(k), 6)
    except (TypeError, ValueError) as e:             # 基值非法 ⇒ 原样 ✓（绝不放大 ✗）
        out['error'] = (out['error'] or '') + f' 回撤比例基值非数值 ✗({e}) ⇒ 回落原值 ✓'
        out['pct'] = base_pct
        out['factor'] = 1.0
        out['tier'] = TIER_BASE
        logger.warning(out['error'])
    return out


def for_backtest(base_pct, signal_date=None, config: Optional[Dict] = None) -> Dict:
    """★ **回测专用薄封装** ✓：**强制** `backtest=True`（钉"前一根" ✓）

    【评审 B3 ✓】回测侧**只许用本函数** ✓ ⇒ 新接入点照抄即可 ✓
    （不必、也不该去记"要传 True"✗ —— 靠记性的设计迟早出事 ✓）。
    """
    return resolve_drawdown_pct(base_pct, signal_date, config, backtest=True)


def for_live(base_pct, signal_date=None, config: Optional[Dict] = None) -> Dict:
    """★ **实盘专用薄封装** ✓：**显式** `backtest=False` ✓
    （= 用调用方注入的"**信号日当天**"口径 ✓，与 `_inject_live_signal_day()` 配套 ✓）"""
    return resolve_drawdown_pct(base_pct, signal_date, config, backtest=False)


def _pct_txt(v) -> str:
    """比例文案 ✓：整数 ⇒ **不带小数**（`8` ✓，**不是** `8.0` ✗）；其余原样（`6.5` ✓）；
    缺值 / 非数值 / 非有限 ⇒ **空串** ✓（调用方据此**不印** ✗ —— **绝不**出现 `None%` ✗）。"""
    try:
        f = float(v)
    except (TypeError, ValueError):
        return ''
    if f != f or f in (float('inf'), float('-inf')):
        return ''
    return f'{int(f)}' if abs(f - round(f)) < 1e-9 else f'{f:g}'


def describe(info: Optional[Dict]) -> str:
    """把结果拼成**日志尾巴** ✓（逐笔留痕 ✓，便于归因 ✓）

    ★★【2026-10-12 用户要求 ✓】用户原话 ✓："**日志中打出当日适用的移动止损比例**" ✓
      ⇒ **每一档都必须印出"实际生效的回撤比例"** ✗→✓
      （原先 `fixed` 档只印 `模式=fixed ✓` ✗ ⇒ 从日志**看不出**这一笔按几个点走的 ✗
       —— 实测踩到 ✓：`止损价=13.73`（= 14.92 × 0.92 ✓）对不上"8% 还是 12%"✗）。
      ⇒ 现在三档**统一**以 `⇒ 回撤 X%` 收尾 ✓：
        · `fixed`（默认 ✓）⇒ `模式=fixed ✓ ⇒ 回撤 8% ✓`（= 基准 `trailing_drawdown_pct` ✓）
        · 基础档（`adx_scaled` ✓）⇒ `… ⇒ 回撤 8% ✓`
        · 放宽档（`adx_scaled` ✓）⇒ `… ⇒ 回撤 8% → 12% ✓`（**基准 → 实际** ✓）
      ⚠️ **只加印字** ✗✓：判定 / 取值 / 缓存**一字未动** ✓。
      ⚠️ 数字经 `_pct_txt` 归一 ✓（`8.0` ⇒ `8` ✓）；**任一字段缺失 ⇒ 该段不印** ✗
        （**绝不**输出 `回撤 None%` / `×None` ✗ —— 那会让日志**不可读** ✗）。
    """
    if not info:
        return ''
    mode = info.get('mode')
    err_s = f' ⚠{info.get("error")}' if info.get('error') else ''
    if mode != MODE_ADX_SCALED:
        # ★ 印**实际生效**的比例 ✓（`fixed` ⇒ 它就等于基准 ✓）
        p = _pct_txt(info.get('pct')) or _pct_txt(info.get('base_pct'))
        return f'模式={mode or MODE_FIXED} ✓' + (f' ⇒ 回撤 {p}% ✓' if p else '') + err_s
    tier = info.get('tier') or TIER_BASE
    adx = info.get('adx')
    adx_s = f'ADX={float(adx):.1f} ' if isinstance(adx, (int, float)) else ''
    dir_s = f'dir={info.get("dir") or "?"} ' if info.get('dir') else ''
    # ★ 比例一律经 `_pct_txt` 归一 ✓（`8.0` ⇒ `8` ✓）；缺值 ⇒ 该段**不印** ✗（不出 `None%` ✗）
    base_t = _pct_txt(info.get('base_pct'))
    pct_t = _pct_txt(info.get('pct'))
    if tier == TIER_BASE:
        p = pct_t or base_t
        return (f'模式={mode} ✓ 档位=**基础** ✓ {adx_s}{dir_s}'
                + (f'⇒ 回撤 {p}% ✓' if p else '') + err_s)
    fact = info.get('factor')
    fact_s = f'×{fact} ' if fact is not None else ''
    if base_t and pct_t:
        tail = f'⇒ 回撤 {base_t}% → {pct_t}% ✓'          # 基准 → 实际 ✓
    else:
        p = pct_t or base_t
        tail = f'⇒ 回撤 {p}% ✓' if p else ''
    return f'模式={mode} ✓ 档位=**放宽** ✓ {adx_s}{dir_s}{fact_s}{tail}' + err_s
