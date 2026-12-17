# -*- coding: utf-8 -*-
"""移动止损「动态化」—— **两档：基础 / 放宽**（★ 2026-12-16 与大盘七态判定结合）

## 口径 ✓

| 档 | 含义 | 回撤比例 |
|---|---|---|
| **基础**（`base`） | 一般行情（= 现状） | = `trailing_drawdown_pct`（默认 **8%**，×1.0） |
| **放宽**（`wide`） | 大盘处于「**明确·多·趋势加强**」 ⇒ 让趋势跑 | = 基准 × `trailing_adx_k_wide`（默认 **1.5** ⇒ 12%） |

★★【2026-12-16 用户要求 ✓】"原来的移动止损放宽和七态结合起来"：
  · **放宽档判据** = 信号日**大盘七态** `state == '明确·多·趋势加强'` —— 直接复用
    `index_adx_filter.index_position_cap()` 的七态判定结果（单一真源 ✓）；
  · 七态机本身已是**路径依赖**（DI 连续确认、ADX/MA20 两日同向、生命周期约束；状态确认默认 1 日=满足即切 ✓）
    ⇒ **不再另设** ADX 阈值 / 方向门 / 缓冲带 / 进严出宽回溯链（旧的
    `_entry_ok` / `_hold_ok` / `wide_state_at` 回溯 已整体删除）；
  · 旧配置键 `trailing_adx_wide_hold_bull`（保持端是否认多头）随旧规则一并**整体删除**；
  · 乘法系数沿用 `trailing_adx_k_wide`（默认 1.5）；`trailing_mode` 仍默认 `fixed`（零行为变化）。

## 时点（信号日 / 执行日）✓ —— 红线不动

- **回测**：调用方传执行日 T；本模块经 `backtest_gate_config()` 钉死
  `index_cap_use_signal_day=False` ⇒ 取**信号日 = T−1** 收盘后的当日七态；T 开盘成交。
- **实盘**：调用方传信号日当天 T；配置已由 `_inject_live_signal_day()` 注入
  `index_cap_use_signal_day=True` ⇒ 取**信号日 = T** 收盘后的当日七态；T+1 成交。

## 防前视 / 异常 ✓

- 取数/判定异常或数据缺失 ⇒ 按【基础】档（保守，= 现状）且**不写缓存**（数据到了可重算）。
- 档位缓存键含**七态参数指纹**（index_code + 七态规则参数 + 时点口径）⇒ 同进程 A/B 不串档。
- `backtest` 必传（无默认值）—— 回测用途只许 `for_backtest()`，实盘只许 `for_live()`。
"""
import logging
from typing import Dict, Optional

logger = logging.getLogger(__name__)

# ---------------------------------------------------------------- 常量

MODE_FIXED = 'fixed'                     #: 现状固定比例（**默认**，零行为变化）
MODE_ADX_SCALED = 'adx_scaled'           #: 两档（基础 / 放宽）
KNOWN_MODES = (MODE_FIXED, MODE_ADX_SCALED)
DEFAULT_MODE = MODE_FIXED

TIER_BASE = 'base'                       #: 基础（×1.0 ⇒ 等于现状）
TIER_WIDE = 'wide'                       #: 放宽（大盘七态 = 明确·多·趋势加强）

DEFAULT_K_WIDE = 1.5                     #: 放宽倍数（8% ⇒ 12%）
FACTOR_MIN, FACTOR_MAX = 0.05, 5.0       #: 倍数合法区间（越界 ⇒ 回落，不抛）

#: ★【2026-12-16 七态结合】触发【放宽】档的大盘七态集合（默认仅强多头趋势加强）
WIDE_REGIME7_STATE = '明确·多·趋势加强'
WIDE_REGIME7_STATES = (WIDE_REGIME7_STATE,)

#: 状态缓存（键含配置指纹 ⇒ 不跨任务串档）
_STATE_CACHE: Dict[tuple, dict] = {}
_STATE_CACHE_MAX = 8192
#: 兼容旧清缓存入口（七态机已自带有状态回放，本模块不再维护独立档位链）
_WIDE_CACHE: Dict[tuple, str] = {}

_warned_modes = set()
_warned_keys = set()


def clear_cache() -> None:
    """清空本模块缓存（回测入口 / 测试调用）"""
    _STATE_CACHE.clear()
    _WIDE_CACHE.clear()


# ---------------------------------------------------------------- 参数解析

def _as_factor(raw, default: float, key: str) -> float:
    """把配置值收敛为合法倍数（非法 ⇒ 默认 + 告警一次，不抛）"""
    if raw is None or raw == '':
        return default
    try:
        v = float(raw)
    except (TypeError, ValueError):
        v = None
    if v is None or not (FACTOR_MIN <= v <= FACTOR_MAX):
        if key not in _warned_keys:
            _warned_keys.add(key)
            logger.warning(f'{key}={raw!r} 非法（应落在 [{FACTOR_MIN}, {FACTOR_MAX}]）'
                           f' ⇒ 回落默认 {default}')
        return default
    return v


def resolve_mode(config: Optional[Dict] = None) -> str:
    """取 `trailing_mode`（缺省/空/未知 ⇒ `fixed` + 告警一次）"""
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
            logger.warning(f'trailing_mode={raw!r} 未知 ⇒ 回落 {DEFAULT_MODE}'
                           f'（已知：{", ".join(KNOWN_MODES)}）')
        return DEFAULT_MODE
    return mode


def resolve_k_wide(config: Optional[Dict] = None) -> float:
    """放宽档倍数（默认 **1.5**）"""
    try:
        return _as_factor((config or {}).get('trailing_adx_k_wide'),
                          DEFAULT_K_WIDE, 'trailing_adx_k_wide')
    except Exception:
        return DEFAULT_K_WIDE


def _norm_date(signal_date) -> str:
    """归一为 `YYYYMMDD`（与 `index_adx_filter` 的日期形态一致）"""
    try:
        s = str(signal_date or '')
    except Exception:
        return ''
    s = s.replace('-', '').replace('/', '')[:8]
    return s if len(s) == 8 and s.isdigit() else ''


def _tier_fingerprint(config: Optional[Dict] = None) -> tuple:
    """影响七态档位的配置指纹（缓存键用；七态规则参数 + 指数代码 + 时点口径）"""
    try:
        from trading.index_adx_filter import (resolve_cap_use_signal_day,
                                              resolve_index_adx_code,
                                              resolve_regime7_rules)
        r = resolve_regime7_rules(config) or {}
        frozen = tuple(sorted((str(k), repr(v)) for k, v in r.items()))
        return (str(resolve_index_adx_code(config)),
                bool(resolve_cap_use_signal_day(config)),
                frozen)
    except Exception as e:
        logger.warning(f'档位配置指纹不可得（本次不缓存，绝不串档）: {e}')
        return ('unavailable', id(config))


# ---------------------------------------------------------------- 七态取数（单一取数口）

def _state_for(sig: str, cfg: Dict, backtest: bool, fp: tuple) -> dict:
    """取**单个决策日**的大盘七态状态（唯一取数口，经 `index_position_cap()`）

    · 回测：`backtest_gate_config()` 钉死信号日 = T−1（防前视）；
    · 实盘：直接使用调用方已注入的 `index_cap_use_signal_day=True` 配置（信号日 = T）；
    · 成功才缓存（失败路径每次重算，等数据到了即可生效）。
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
        except Exception as e:
            logger.warning(f'套用 backtest_gate_config 失败（按前一根兜底）: {e}')
            cfg2 = {**cfg, 'index_cap_use_signal_day': False, 'adx_use_signal_day': False}
    out = {'state': '', 'direction': '', 'phase': '', 'state_start_date': '',
           'rule_id': 'other', 'adx': None, 'dir': '', 'state_date': '', 'error': ''}
    try:
        from trading.index_adx_filter import index_position_cap
        st = index_position_cap(sig, cfg2) or {}
        out.update({
            'state': str(st.get('state') or ''),
            'direction': str(st.get('direction') or ''),
            'phase': str(st.get('phase') or ''),
            'state_start_date': str(st.get('state_start_date') or ''),
            'rule_id': str(st.get('rule_id') or 'other'),
            'adx': st.get('adx'), 'dir': str(st.get('dir') or ''),
            'state_date': str(st.get('state_date') or ''),
            'error': str(st.get('error') or ''),
        })
    except Exception as e:
        out['error'] = f'{type(e).__name__}: {e}'
    if out['error']:
        logger.warning(f'大盘七态取数异常 ({sig}) : {out["error"]} ⇒ 按【基础】档'
                       f'（= 现状，保守；不缓存以便重算）')
        return out
    if len(_STATE_CACHE) > _STATE_CACHE_MAX:
        _STATE_CACHE.clear()
    _STATE_CACHE[key] = out
    return out


def _is_wide_state(st: dict) -> bool:
    """判定：该状态是否触发【放宽】档（缺状态/异常 ⇒ False 保守）"""
    if not st or st.get('error'):
        return False
    return str(st.get('state') or '') in WIDE_REGIME7_STATES


def wide_state_at(signal_date, config: Optional[Dict] = None, *,
                  backtest: bool) -> bool:
    """★ 该信号日是否处于【**放宽移动止损**】档（大盘七态 = 明确·多·趋势加强）

    时点：回测传执行日 T（内部钉 T−1）；实盘传信号日 T（配置注入 T 日口径）。
    路径依赖与 2 日确认均由 `index_adx_filter` 七态状态机承担（单一真源）。
    """
    sig = _norm_date(signal_date)
    if not sig:
        return False
    cfg = config or {}
    st = _state_for(sig, cfg, bool(backtest), _tier_fingerprint(cfg))
    return _is_wide_state(st)


def tier_at(signal_date, config: Optional[Dict] = None, *, backtest: bool) -> str:
    """档位字符串（`'wide'` / `'base'`，供日志）"""
    return TIER_WIDE if wide_state_at(signal_date, config, backtest=backtest) else TIER_BASE


# ---------------------------------------------------------------- 落库入口（唯一真源）

def resolve_drawdown_pct(base_pct, signal_date=None, config: Optional[Dict] = None, *,
                         backtest: bool) -> Dict:
    """★ **单一真源**：给出本次移动止损判定**实际使用**的回撤比例（%）

    Args:
        base_pct: 基准回撤比例（百分数，= `trailing_drawdown_pct`，默认 8）
        signal_date: 判定所用**信号日**
            · 回测 ⇒ 传执行日 T（`backtest=True` 自动取 T−1 档）
            · 实盘 ⇒ 传信号日当天 T
        config: 配置（回测传 `run_backtest` 的 config／实盘传已注入当天口径的 cfg）
        backtest: 必传 —— 日常走 `for_backtest()` / `for_live()` 两个薄封装

    Returns:
        dict: `{'mode','tier','base_pct','pct','factor','state','rule_id','adx',
        'dir','state_date','error'}`
          · `pct` = 本次实际用的回撤比例（%）
          · `mode == 'fixed'` 或 `tier == 'base'` ⇒ `pct == base_pct`（零行为变化）
    """
    out: Dict = {'mode': MODE_FIXED, 'tier': TIER_BASE, 'base_pct': base_pct,
                 'pct': base_pct, 'factor': 1.0, 'state': '', 'rule_id': '',
                 'adx': None, 'dir': '', 'state_date': '', 'error': ''}
    mode = resolve_mode(config)
    out['mode'] = mode
    if mode != MODE_ADX_SCALED:
        return out                                   # 默认档：原样返回（且不查库）
    cfg = config or {}
    sig = _norm_date(signal_date)
    st = (_state_for(sig, cfg, bool(backtest), _tier_fingerprint(cfg))
          if sig else {'error': ''})
    wide = _is_wide_state(st)
    out['tier'] = TIER_WIDE if wide else TIER_BASE
    out['rule_id'] = st.get('rule_id') or ''
    out['state'] = st.get('state') or ''
    out['adx'] = st.get('adx')
    out['dir'] = st.get('dir') or ''
    out['state_date'] = st.get('state_date') or ''
    out['error'] = st.get('error') or ''
    k = resolve_k_wide(config) if wide else 1.0
    out['factor'] = k
    try:
        out['pct'] = round(float(base_pct) * float(k), 6)
    except (TypeError, ValueError) as e:
        out['error'] = (out['error'] or '') + f' 回撤比例基值非数值({e}) ⇒ 回落原值'
        out['pct'] = base_pct
        out['factor'] = 1.0
        out['tier'] = TIER_BASE
        logger.warning(out['error'])
    return out


def for_backtest(base_pct, signal_date=None, config: Optional[Dict] = None) -> Dict:
    """★ **回测专用薄封装**：强制 `backtest=True`（钉“前一根”/T−1）"""
    return resolve_drawdown_pct(base_pct, signal_date, config, backtest=True)


def for_live(base_pct, signal_date=None, config: Optional[Dict] = None) -> Dict:
    """★ **实盘专用薄封装**：显式 `backtest=False`（用调用方注入的“信号日当天”口径）"""
    return resolve_drawdown_pct(base_pct, signal_date, config, backtest=False)


def _pct_txt(v) -> str:
    """比例文案：整数不带小数（`8`），其余原样（`6.5`）；缺值/非法 ⇒ 空串"""
    try:
        f = float(v)
    except (TypeError, ValueError):
        return ''
    if f != f or f in (float('inf'), float('-inf')):
        return ''
    return f'{int(f)}' if abs(f - round(f)) < 1e-9 else f'{f:g}'


def describe(info: Optional[Dict]) -> str:
    """把结果拼成**日志尾巴**（逐笔留痕；每档都印实际生效的回撤比例）

    · `fixed` ⇒ `模式=fixed ⇒ 回撤 8%`
    · 基础档（`adx_scaled`）⇒ `… 档位=**基础** 七态=… ⇒ 回撤 8%`
    · 放宽档（`adx_scaled`）⇒ `… 档位=**放宽** 七态=明确·多·趋势加强 ×1.5 ⇒ 回撤 8% → 12%`
    """
    if not info:
        return ''
    mode = info.get('mode')
    err_s = f' ⚠{info.get("error")}' if info.get('error') else ''
    if mode != MODE_ADX_SCALED:
        p = _pct_txt(info.get('pct')) or _pct_txt(info.get('base_pct'))
        return f'模式={mode or MODE_FIXED}' + (f' ⇒ 回撤 {p}%' if p else '') + err_s
    tier = info.get('tier') or TIER_BASE
    st = info.get('state')
    state_s = f'七态={st} ' if st else ''
    base_t = _pct_txt(info.get('base_pct'))
    pct_t = _pct_txt(info.get('pct'))
    if tier == TIER_BASE:
        p = pct_t or base_t
        return (f'模式={mode} 档位=**基础** {state_s}'
                + (f'⇒ 回撤 {p}%' if p else '') + err_s)
    fact = info.get('factor')
    fact_s = f'×{fact} ' if fact is not None else ''
    if base_t and pct_t:
        tail = f'⇒ 回撤 {base_t}% → {pct_t}%'
    else:
        p = pct_t or base_t
        tail = f'⇒ 回撤 {p}%' if p else ''
    return f'模式={mode} 档位=**放宽** {state_s}{fact_s}{tail}' + err_s
