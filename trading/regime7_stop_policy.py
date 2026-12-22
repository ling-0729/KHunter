# -*- coding: utf-8 -*-
"""七态分组止损止盈参数解析（★ 2026-12-17 用户要求，回测/实盘唯一真源）

用户口径（★2026-12-18：五档，多萌芽与多加强分开）：
  · 前端按 5 档设置，每档只有 3 个百分比：止盈 + 固定止损 + 移动止损回撤比例；
  · 档位划分：
      bull_sprout 多萌芽档 = 明确·多·萌芽（沿用既有 3 键，作为默认基准）
      bull_strong 多加强档 = 明确·多·趋势加强（新键 `regime7_stop_bull_strong_*`）
      range       震荡档   = 震荡
      bear        明确·空档 = 明确·空·萌芽 + 明确·空·趋势加强 + 明确·空·趋势减弱
      bull_weak   多减弱档 = 明确·多·趋势减弱
    缺失/未知/异常 ⇒ 多萌芽档（保守=现状）；
  · 移动止损触发阈值固定 **5%**（不可配，见 `TRAILING_TRIGGER_THRESHOLD`）；
  · 分组依据 = 信号日**大盘七态**；
  · 其余档组键留空 ⇒ 沿用多萌芽档（默认基准）当前生效值；

时点（单一取数口 `state_at`，绝不分叉）：
  · 回测 backtest=True：入参为执行日 T ⇒ 内部经 `backtest_gate_config()`
    钉死取 T-1 大盘七态（绝不使用 T 日信息）；
  · 实盘 backtest=False：入参为信号日 T ⇒ 使用调用方已注入的 T 日口径（盘后数据已知）。

容错：
  · 参数留空 ⇒ 沿用多萌芽档生效值；非法（非数值/NaN/Inf）⇒ 告警一次 + 回落默认值；
  · 七态取数异常/未知 ⇒ 多萌芽档生效值 + error（保守，不抛异常），失败路径不写缓存。
"""
import json
import logging
import math
import os
import tempfile
from pathlib import Path
from typing import Dict, Optional, Tuple

from utils.regime7_state import (
    STATE_RANGE, STATE_BULL_SPROUT, STATE_BULL_STRONG, STATE_BULL_WEAK,
    STATE_BEAR_SPROUT, STATE_BEAR_STRONG, STATE_BEAR_WEAK,
)

logger = logging.getLogger(__name__)

# ---------------------------------------------------------------- 分组常量
# ★【2026-12-18】五档：多萌芽与多加强分开
GROUP_BULL_SPROUT = 'bull_sprout'   # 明确·多·萌芽（沿用既有 3 键，默认档）
GROUP_BULL_STRONG = 'bull_strong'   # 明确·多·趋势加强（新键，与多萌芽独立）
GROUP_RANGE = 'range'
GROUP_BEAR = 'bear'
GROUP_BULL_WEAK = 'bull_weak'
#: 默认档（沿用既有 yaml/DB 3 键；未知/异常时也回落本档）
GROUP_DEFAULT = GROUP_BULL_SPROUT
STOP_GROUPS = (GROUP_BULL_SPROUT, GROUP_BULL_STRONG, GROUP_RANGE,
               GROUP_BEAR, GROUP_BULL_WEAK)

GROUP_LABELS = {
    GROUP_BULL_SPROUT: '多萌芽档(明确·多·萌芽)',
    GROUP_BULL_STRONG: '多加强档(明确·多·趋势加强)',
    GROUP_RANGE: '震荡档',
    GROUP_BEAR: '明确·空档',
    GROUP_BULL_WEAK: '多减弱档(明确·多·趋势减弱)',
}

_STATE_GROUP = {
    STATE_BULL_SPROUT: GROUP_BULL_SPROUT,
    STATE_BULL_STRONG: GROUP_BULL_STRONG,
    STATE_RANGE: GROUP_RANGE,
    STATE_BEAR_SPROUT: GROUP_BEAR,
    STATE_BEAR_STRONG: GROUP_BEAR,
    STATE_BEAR_WEAK: GROUP_BEAR,
    STATE_BULL_WEAK: GROUP_BULL_WEAK,
}

#: 非默认档配置键前缀（格式：`{prefix}_{param}`）
#: 多萌芽档（默认档）沿用既有 take_profit/stop_loss/trailing_drawdown_pct 3 键
GROUP_KEY_PREFIX = {
    GROUP_BULL_STRONG: 'regime7_stop_bull_strong',
    GROUP_RANGE: 'regime7_stop_range',
    GROUP_BEAR: 'regime7_stop_bear',
    GROUP_BULL_WEAK: 'regime7_stop_bull_weak',
}

#: 每档 3 个百分比参数
PARAM_FIELDS = ('take_profit', 'stop_loss', 'trailing_drawdown_pct')

#: 默认档（多萌芽）配置键（= 既有 3 键，保持回测/实盘/DB 兼容）
BASE_PARAM_KEYS = PARAM_FIELDS

#: 非默认档新键全集（4 档 × 3 = 12 键；前端控件 / JSON 存储单一清单）
GROUP_PARAM_KEYS = tuple(
    f'{prefix}_{field}'
    for prefix in GROUP_KEY_PREFIX.values()
    for field in PARAM_FIELDS
)
#: 本模块管辖的全部新增配置键
ALL_STOP_POLICY_KEYS = GROUP_PARAM_KEYS

#: 移动止损触发阈值：固定 5%（不可配）
TRAILING_TRIGGER_THRESHOLD = 5.0

#: 非默认档 12 键的 JSON 存储文件（★ 不修改数据库 / 不写 yaml）
STOP_CONFIG_JSON_PATH = (
    Path(__file__).resolve().parents[1] / 'config' / 'regime7_stop_config.json')

#: 默认档（多萌芽）兜底默认（与现状一致）
DEFAULT_BASE: Dict[str, float] = {
    'take_profit': 21.0,
    'stop_loss': -6.0,
    'trailing_drawdown_pct': 8.0,
}

_POLICY_CACHE: Dict[tuple, dict] = {}
_POLICY_CACHE_MAX = 8192
_STATE_CACHE: Dict[tuple, dict] = {}
_STATE_CACHE_MAX = 4096
_warned_keys = set()


def clear_cache() -> None:
    """清空策略与七态缓存（回测入口 / 测试调用）"""
    _POLICY_CACHE.clear()
    _STATE_CACHE.clear()


def _as_num(raw) -> Optional[float]:
    """转有限浮点数；None / 空串 / 非数值 / NaN / Inf ⇒ None"""
    if raw is None or isinstance(raw, bool):
        return None
    if isinstance(raw, str) and raw.strip() == '':
        return None
    try:
        v = float(raw)
    except (TypeError, ValueError):
        return None
    if math.isnan(v) or math.isinf(v):
        return None
    return v


def _warn_invalid(key: str, raw) -> None:
    """非法值告警一次（防日志刷屏）"""
    if key in _warned_keys:
        return
    _warned_keys.add(key)
    logger.warning(f'[七态分组止损] 配置 {key}={raw!r} 非法（需为数值）'
                   f' ⇒ 回落继承多萌芽档生效值')


def load_stop_config(path: Optional[Path] = None) -> Dict[str, float]:
    """读取五档分组止损止盈 JSON 配置（不修改数据库）

    Args:
        path: JSON 文件路径（缺省用 `STOP_CONFIG_JSON_PATH`，测试可注入）

    Returns:
        dict: 仅包含 `GROUP_PARAM_KEYS` 中合法的数值项；
              文件缺失/损坏/非数值 ⇒ 忽略（保守：继承多萌芽档），绝不抛异常。
    """
    p = Path(path) if path is not None else STOP_CONFIG_JSON_PATH
    try:
        if not p.exists():
            return {}
        raw = json.loads(p.read_text(encoding='utf-8') or '{}')
        if not isinstance(raw, dict):
            return {}
        out: Dict[str, float] = {}
        for k in GROUP_PARAM_KEYS:
            v = _as_num(raw.get(k))
            if v is not None:
                out[k] = v
        return out
    except Exception as e:
        logger.warning(f'[七态分组止损] 读取 JSON 配置失败（忽略，按多萌芽档继承）: {e}')
        return {}


def save_group_stop_config(values: Optional[Dict],
                           path: Optional[Path] = None) -> Dict:
    """保存五档分组止损止盈配置到 JSON 文件（★ 不改数据库 / 不写 yaml）

    口径：
      · 仅接收 `GROUP_PARAM_KEYS`（非默认档 12 键）；多萌芽档仍走既有 yaml/DB 三键；
      · 请求里未提交的键保持原值；提交 null / 空串 ⇒ 删除该键（= 留空继承多萌芽档）；
      · 固定止损（`*_stop_loss`）若误填正数 ⇒ 归一为负数（保留既有符号约定）；
      · 非法非数值 ⇒ 忽略该键（原值保留）；原子写入，异常返回 `ok=False`。

    Returns:
        dict: `{'ok': bool, 'changed': int, 'path': str, 'error': str}`
    """
    p = Path(path) if path is not None else STOP_CONFIG_JSON_PATH
    try:
        if not isinstance(values, dict):
            return {'ok': True, 'changed': 0, 'path': str(p), 'error': ''}
        submitted = [k for k in GROUP_PARAM_KEYS if k in values]
        if not submitted:
            return {'ok': True, 'changed': 0, 'path': str(p), 'error': ''}
        cur = dict(load_stop_config(p))
        changed = 0
        for k in submitted:
            raw = values.get(k)
            if raw is None or (isinstance(raw, str) and raw.strip() == ''):
                if k in cur:
                    cur.pop(k, None)
                    changed += 1
                continue
            v = _as_num(raw)
            if v is None:
                logger.warning(f'[七态分组止损] 保存 {k}={raw!r} 非法（非数值）⇒ 忽略')
                continue
            if k.endswith('_stop_loss'):
                v = -abs(v)
            if cur.get(k) != v:
                cur[k] = v
                changed += 1
        # 确保只写入合法键
        clean = {k: cur[k] for k in GROUP_PARAM_KEYS if k in cur}
        p.parent.mkdir(parents=True, exist_ok=True)
        fd, tmp = tempfile.mkstemp(prefix='.stop_cfg_', suffix='.tmp',
                                   dir=str(p.parent))
        try:
            with os.fdopen(fd, 'w', encoding='utf-8') as f:
                json.dump(clean, f, ensure_ascii=False, indent=2, sort_keys=True)
                f.write('\n')
            os.replace(tmp, str(p))
        except Exception:
            try:
                os.unlink(tmp)
            except OSError:
                pass
            raise
        clear_cache()
        return {'ok': True, 'changed': changed, 'path': str(p), 'error': ''}
    except Exception as e:
        logger.error(f'[七态分组止损] 写入 JSON 配置失败: {e}')
        return {'ok': False, 'changed': 0, 'path': str(p),
                'error': f'{type(e).__name__}: {e}'}


def classify_stop_group(state: Optional[str]) -> str:
    """大盘七态 ⇒ 止损止盈五档（缺失/未知 ⇒ 多萌芽档 保守）"""
    try:
        return _STATE_GROUP.get(str(state or '').strip(), GROUP_DEFAULT)
    except Exception:
        return GROUP_DEFAULT


def _config_fp(cfg: Dict, dflt: Dict) -> tuple:
    """配置指纹（缓存键用；防不同参数串档）"""
    try:
        items = tuple(sorted((str(k), repr(v)) for k, v in cfg.items()))
    except Exception:
        items = (('__repr__', repr(cfg)),)
    try:
        ditems = tuple(sorted((str(k), repr(v)) for k, v in dflt.items()))
    except Exception:
        ditems = ()
    return (items, ditems)


def _norm_sig(signal_date) -> str:
    """归一日期为 YYYYMMDD"""
    try:
        s = str(signal_date or '').replace('-', '').replace('/', '').strip()
    except Exception:
        return ''
    if len(s) >= 8 and s[:8].isdigit():
        return s[:8]
    return ''


def _state_fingerprint(config: Optional[Dict] = None) -> tuple:
    """七态取数配置指纹（指数代码 + 时点口径 + 七态规则参数）"""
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
        logger.warning(f'七态配置指纹不可得（本次不缓存，绝不串档）: {e}')
        return ('unavailable', id(config))


def state_at(signal_date, config: Optional[Dict] = None, *,
             backtest: bool) -> Dict:
    """大盘七态取数（唯一取数口；回测钉 T-1 / 实盘用已注入的 T 口径）

    Args:
        signal_date: 回测 = 执行日 T（内部钉 T-1）；实盘 = 信号日 T
        config: 配置（回测传回测 config；实盘传已注入当天口径的 config）
        backtest: 必传（True=回测 / False=实盘）

    Returns:
        dict: `state/direction/phase/state_start_date/rule_id/adx/dir/state_date/error`
    """
    sig = _norm_sig(signal_date)
    if not sig:
        return {'state': '', 'direction': '', 'phase': '', 'state_start_date': '',
                'rule_id': 'other', 'adx': None, 'dir': '', 'state_date': '',
                'error': '无效信号日'}
    cfg = config if isinstance(config, dict) else {}
    fp = _state_fingerprint(cfg)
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
            cfg2 = {**cfg, 'index_cap_use_signal_day': False,
                    'adx_use_signal_day': False}
    out = {'state': '', 'direction': '', 'phase': '', 'state_start_date': '',
           'rule_id': 'other', 'adx': None, 'dir': '', 'state_date': '',
           'error': ''}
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
        logger.warning(f'大盘七态取数异常 ({sig}) : {out["error"]}'
                       f' ⇒ 回落多萌芽档（保守=现状；不缓存以便重算）')
        return out
    if len(_STATE_CACHE) > _STATE_CACHE_MAX:
        _STATE_CACHE.clear()
    _STATE_CACHE[key] = out
    return out


def resolve_stop_policy(signal_date, config: Optional[Dict] = None, *,
                        backtest: bool,
                        defaults: Optional[Dict] = None) -> Dict:
    """按信号日大盘七态解析本次生效的止盈止损参数（回测/实盘唯一入口）

    Args:
        signal_date: 回测 = 执行日 T（内部钉 T-1）；实盘 = 信号日 T
        config: 配置（回测传 run_backtest config；实盘传已注入当天口径的 config）
        backtest: 必传（True=回测 T-1 / False=实盘 T）
        defaults: 多萌芽档（默认档）键缺省时的引擎既有兜底默认（可选）

    Returns:
        dict: group/group_label/state/state_date/signal_date/backtest/
              take_profit/stop_loss/trailing_drawdown_pct/
              trailing_trigger_threshold（固定 5）/
              base_take_profit/base_stop_loss/base_trailing_drawdown_pct/error
    """
    cfg = dict(config or {}) if isinstance(config, dict) else {}
    # ★ 非默认档 12 键从 JSON 文件读取（不修改数据库）；调用方显式传入的键优先
    try:
        for _k, _v in load_stop_config().items():
            _rv = cfg.get(_k)
            if _rv is None or (isinstance(_rv, str) and not _rv.strip()):
                cfg[_k] = _v
    except Exception as _e:
        logger.debug(f'[七态分组止损] 合并 JSON 配置失败（忽略）: {_e}')
    dflt = dict(DEFAULT_BASE)
    if isinstance(defaults, dict):
        for k in PARAM_FIELDS:
            v = _as_num(defaults.get(k))
            if v is not None:
                dflt[k] = v

    sig = _norm_sig(signal_date)
    cache_key = (sig, bool(backtest), _config_fp(cfg, dflt))
    hit = _POLICY_CACHE.get(cache_key)
    if hit is not None:
        return dict(hit)

    # ① 多萌芽档（默认档）生效值（既有 3 键；留空/非法 ⇒ 引擎既有默认）
    base: Dict[str, float] = {}
    for field in PARAM_FIELDS:
        raw = cfg.get(field)
        val = _as_num(raw)
        if val is None:
            if raw is not None and not (isinstance(raw, str) and raw.strip() == ''):
                _warn_invalid(field, raw)
            val = float(dflt[field])
        base[field] = val

    # ② 大盘七态（唯一取数口；回测内部钉 T-1，实盘用已注入 T 口径）
    state, state_date, err = '', '', ''
    try:
        st = (state_at(sig, cfg, backtest=bool(backtest)) if sig
              else {'state': '', 'state_date': '', 'error': '无效信号日'})
        state = str(st.get('state') or '')
        state_date = str(st.get('state_date') or '')
        err = str(st.get('error') or '')
    except Exception as e:
        err = f'{type(e).__name__}: {e}'
    if err:
        logger.warning(f'[七态分组止损] 大盘七态取数异常({sig}): {err}'
                       f' ⇒ 回落多萌芽档（现状保守）')

    # 取数异常 ⇒ 一律多萌芽档（保守=现状）；正常才按状态分五档
    group = GROUP_DEFAULT if err else classify_stop_group(state)
    out: Dict = {
        'group': group, 'group_label': GROUP_LABELS[group],
        'state': state, 'state_date': state_date,
        'signal_date': sig, 'backtest': bool(backtest),
        'take_profit': base['take_profit'],
        'stop_loss': base['stop_loss'],
        'trailing_drawdown_pct': base['trailing_drawdown_pct'],
        'trailing_trigger_threshold': TRAILING_TRIGGER_THRESHOLD,
        'base_take_profit': base['take_profit'],
        'base_stop_loss': base['stop_loss'],
        'base_trailing_drawdown_pct': base['trailing_drawdown_pct'],
        'error': err,
    }

    # ③ 其余四档：档位键覆盖，留空/非法 ⇒ 继承多萌芽档（默认档）生效值
    if group != GROUP_BULL_SPROUT:
        prefix = GROUP_KEY_PREFIX[group]
        for field in PARAM_FIELDS:
            key = f'{prefix}_{field}'
            raw = cfg.get(key)
            val = _as_num(raw)
            if val is None:
                if raw is not None and not (isinstance(raw, str) and raw.strip() == ''):
                    _warn_invalid(key, raw)
                val = base[field]
            out[field] = val

    # 失败路径不写缓存（数据到达后可重算）
    if not err:
        if len(_POLICY_CACHE) >= _POLICY_CACHE_MAX:
            _POLICY_CACHE.clear()
        _POLICY_CACHE[cache_key] = dict(out)
    return out


def _fmt_num(v) -> str:
    """数值文案：整数不带小数，其余最多两位"""
    try:
        f = float(v)
    except (TypeError, ValueError):
        return str(v)
    if abs(f - round(f)) < 1e-9:
        return str(int(round(f)))
    return f'{f:.2f}'.rstrip('0').rstrip('.')


def daily_stop_policy_text(signal_date, config: Optional[Dict] = None, *,
                           backtest: bool) -> str:
    """日级仓位上限日志附加文本：返回当日档位生效的止盈/固定止损/移动回撤描述

    时点与 `resolve_stop_policy` 完全一致（回测 `backtest=True` 钉 T-1；
    实盘 `backtest=False` 用已注入的 T 日口径）。异常返回空串，绝不阻断主流程。
    """
    try:
        return describe_stop_policy(
            resolve_stop_policy(signal_date, config, backtest=backtest))
    except Exception as e:
        logger.debug(f'[七态分组止损] 日级日志参数解析失败（忽略）: {e}')
        return ''


def describe_stop_policy(info: Optional[Dict]) -> str:
    """把策略结果拼成日志尾巴（分档/七态/状态日/生效参数）"""
    if not info:
        return ''
    group = str(info.get('group') or GROUP_DEFAULT)
    label = GROUP_LABELS.get(group, group)
    state = str(info.get('state') or '未知')
    tail = f'七态={state}'
    if info.get('state_date'):
        tail += f' 状态日={info["state_date"]}'
    txt = (f'分档={label}（{tail}） 参数: 止盈={_fmt_num(info.get("take_profit"))}% '
           f'固定止损={_fmt_num(info.get("stop_loss"))}% '
           f'移动回撤={_fmt_num(info.get("trailing_drawdown_pct"))}% '
           f'移动触发={_fmt_num(info.get("trailing_trigger_threshold"))}%(固定)')
    if info.get('error'):
        txt += f' ⚠{info["error"]}'
    return txt
