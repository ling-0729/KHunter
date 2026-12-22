# -*- coding: utf-8 -*-
"""个股 ADX 买入闸门（七态判定，2026-12-15 七态需求 MVP4）

口径（与大盘共用同一套七态引擎、同一份参数与同一张交易权限表）：
  · 数据源：`stock_kline` 全历史 `(date, adx, plus_di, minus_di, close)`
    （df 里若带齐四列则直接用；否则回落 `utils.stock_adx.fetch_adx_di_rows`）。
  · 判定：`utils/regime7_state.py::build_series`（唯一实现，禁止另写阈值/状态机）。
  · 首仓（开新仓）：★2026-12-18 用户要求：个股只买多萌芽和多加强
    （仅 明确·多·萌芽 / 明确·多·趋势加强 放行；震荡/多趋势减弱/空态均拒绝）。
  · 加仓：★2026-12-18 用户要求：也只允许多萌芽和多加强
    （仅 明确·多·萌芽 / 明确·多·趋势加强 放行；震荡/多趋势减弱/空态均拒绝）。
  · ★2026-12-17 用户要求："个股adx过滤时，不选择震荡" ⇒ 震荡（首仓/加仓）一律拒绝；
    个股七态与大盘七态共用同一套判定规则/参数（`build_series` + `resolve_regime7_rules`）；
    该排除仅在个股层；大盘「震荡」默认仓位上限 0%（前端可设置）。
  · 个股 `明确·空`（任一空态）买入/加仓一律禁止；卖出清仓链路见 `stock_regime7_state`。
  · 时点：默认取信号日前一根（回测口径）；实盘 `index_cap_use_signal_day` /
    `adx_use_signal_day` 为真时取信号日当天（与大盘同一解析器，绝不分叉）。
  · 缺 DI / DI 未就绪（回填中）/ 有效收盘不足窗口 ⇒ 保守**不放行**并给出原因。
  · 原有加仓「开盘涨跌幅 ±4%」等其余过滤职责不变、与本闸门依次叠加。
"""
import logging
import math
from typing import Any, Dict, List, Optional

import pandas as pd

from utils.regime7_state import build_series, normalize_date, STATE_RANGE
from trading.buy_filter import BuyPreFilter

logger = logging.getLogger(__name__)

#: ADX 列名 ✓
ADX_COLUMN = 'adx'

#: 闸门判定所需的个股派生列（缺任一列 ⇒ 回落自取库 / 拒绝）
_REQUIRED_COLUMNS = (ADX_COLUMN, 'plus_di', 'minus_di', 'close')

#: 默认开关（生产由 yaml `enable_stock_adx_filter` 显式覆盖）
DEFAULT_STOCK_ADX_FILTER = False       #: 个股 ADX 闸门（默认关；`adx` 模式预设开）
DEFAULT_ADD_OPEN_RISE = False          #: 加仓「开盘涨跌幅 ±4%」（默认关；`adx` 模式预设开）

#: ★【2026-12-17 用户要求】个股 ADX 过滤不选择的状态（震荡：首仓/加仓均排除）
STOCK_EXCLUDED_STATES = (STATE_RANGE,)


def stock_gate_allowed(snap, is_add: bool = False):
    """个股层 ADX 闸门是否放行（★2026-12-17 用户要求：不选择「震荡」）

    口径：
      · 七态 = 震荡 ⇒ 首仓/加仓一律拒绝（大盘层权限不受影响）；
      · 首仓：按 `snap.allow_buy`（★2026-12-18：仅多萌芽/多趋势加强允许买入）；
      · 加仓：按 `snap.allow_add`（★2026-12-18：同样仅多萌芽/多趋势加强允许）。

    Returns:
        (allowed: bool, deny_code: str)
        deny_code='excluded_range' 表示因排除「震荡」被拒；'' 表示按原权限判定。
    """
    state = str(getattr(snap, 'state', '') or '')
    if state in STOCK_EXCLUDED_STATES:
        return False, 'excluded_range'
    allowed = (bool(getattr(snap, 'allow_add', False)) if is_add
               else bool(getattr(snap, 'allow_buy', False)))
    if not is_add and not allowed:
        # ★【2026-12-18 用户要求】首仓只允许多萌芽/多趋势加强
        return False, 'buy_state_disallowed'
    return allowed, ''


def _load_engine_yaml() -> Dict:
    """读 `config/backtest_engine_config.yaml`（委派共享加载器，单一口径）"""
    from utils.backtest_mode import load_engine_yaml
    return load_engine_yaml()


def _resolve(config: Optional[Dict], key: str, default: bool) -> bool:
    """取值优先级：显式单键 > `backtest_mode` 预设 > 内置默认"""
    from utils.backtest_mode import effective
    return bool(effective(key, config, _load_engine_yaml(), default))


def _num(value: Any) -> Optional[float]:
    """转有限 float；None / 非数值 / NaN / Inf ⇒ None（不抛异常）"""
    if value is None:
        return None
    try:
        v = float(value)
    except (TypeError, ValueError):
        return None
    return v if math.isfinite(v) else None


def is_adx_filter_enabled(config: Optional[Dict] = None) -> bool:
    """个股 ADX 闸门是否启用（默认关；`backtest_mode: adx` 时预设为开）"""
    return _resolve(config, 'enable_stock_adx_filter', DEFAULT_STOCK_ADX_FILTER)


def is_add_open_rise_enabled(config: Optional[Dict] = None) -> bool:
    """加仓「开盘涨跌幅 ±4%」是否启用（默认关；`adx` 模式预设开）"""
    return _resolve(config, 'enable_add_open_rise_check', DEFAULT_ADD_OPEN_RISE)


def resolve_use_signal_day(config: Optional[Dict] = None) -> bool:
    """个股闸门时点是否取「信号日当天」：与大盘档位共用同一解析器

    口径：
      · `False`（默认 / 回测）：取信号日前一根（回测执行日开盘时当天数据不存在）；
      · `True`（实盘）：信号日收盘后决策，取信号日当天（T+1 成交，不是前视）。
    """
    try:
        from trading.index_adx_filter import (
            resolve_cap_use_signal_day as _shared)
        return bool(_shared(config))
    except Exception:
        logger.debug('复用共享时点解析器失败 ⇒ 回退"前一根"口径', exc_info=True)
        try:
            from utils.backtest_mode import effective
            raw = effective('index_cap_use_signal_day', config,
                            _load_engine_yaml(), default=None)
        except Exception:
            raw = None
        if raw is None or raw == '':
            return False
        return (bool(raw) if not isinstance(raw, str)
                else raw.strip().lower() in ('1', 'true', 'yes', 'on', '是', '开'))


def _empty_result(passed: bool, reason: str, skipped: bool = False,
                  use_signal_day: bool = False, signal_date: str = '',
                  source: str = '') -> Dict:
    """统一的闸门返回结构（所有分支字段齐全，便于日志/排查）"""
    return {
        'passed': bool(passed), 'reason': str(reason), 'skipped': bool(skipped),
        'state': '', 'direction': '', 'phase': '',
        'adx': None, 'adx_dir': '', 'di_diff': None,
        'position_cap': 0.0, 'allow_buy': False, 'allow_add': False,
        'force_clear': False, 'state_date': '',
        'use_signal_day': bool(use_signal_day), 'signal_date': str(signal_date or ''),
        'basis': '', 'error': '', 'source': '',
    }


def _rows_from_df(df: pd.DataFrame, exclude_last: bool) -> List[Dict]:
    """从 K 线 df 提取七态所需行（按日期升序；`exclude_last` 丢掉最后一根）

    · 日期列存在 ⇒ 按 `date` 升序；否则按传入顺序（保守按"最后一根 = 判定日"）。
    · 输出统一为 `{'date','adx','plus_di','minus_di','close'}`。
    """
    d = df
    in_dates = 'date' in d.columns
    if in_dates:
        d = d.sort_values('date', ascending=True)
    if exclude_last and len(d) > 0:
        d = d.iloc[:-1]                 # 丢掉最后一根（= 信号日当天）
    rows: List[Dict] = []
    for _, r in d.iterrows():
        rows.append({
            'date': normalize_date(r['date']) if in_dates else '',
            'adx': r.get(ADX_COLUMN), 'plus_di': r.get('plus_di'),
            'minus_di': r.get('minus_di'), 'close': r.get('close'),
        })
    return rows


def _rows_from_db(stock_code: str, signal_date: Optional[str],
                  include_signal_day: bool) -> List[Dict]:
    """从 `stock_kline` 取全历史 adx/DI/close（按信号日截断，无前视）

    · 默认 `date < 信号日`（回测：信号日 = 执行日 T ⇒ 取 T-1 及之前）；
    · `include_signal_day=True` ⇒ `date <= 信号日`（实盘：信号日 = T，盘后当天已知）。
    """
    from utils.stock_adx import fetch_adx_di_rows
    try:
        raw = fetch_adx_di_rows(stock_code) or []
    except Exception as e:
        logger.warning(f'[StockAdxFilter] {stock_code} 读取个股 adx/DI 失败({e})')
        return []
    if signal_date:
        sd = normalize_date(signal_date)
        out_raw = []
        for r in raw:
            rd = normalize_date(r[0])
            if (rd <= sd) if include_signal_day else (rd < sd):
                out_raw.append(r)
        raw = out_raw
    rows: List[Dict] = []
    for r in raw:
        rows.append({'date': normalize_date(r[0]), 'adx': r[1],
                     'plus_di': r[2], 'minus_di': r[3], 'close': r[4]})
    return rows


def _di_missing_rows(rows: List[Dict]) -> int:
    """统计"adx 非空但 plus_di/minus_di 缺失"的行数（= DI 未就绪 / 回填中）"""
    bad = 0
    for r in rows:
        if _num(r.get('adx')) is not None:
            if _num(r.get('plus_di')) is None or _num(r.get('minus_di')) is None:
                bad += 1
    return bad


def _snapshot_to_result(snap, passed: bool, reason: str,
                        use_signal_day: bool, signal_date: str,
                        source: str) -> Dict:
    """把七态快照转为闸门返回结构（字段与日志/展示一致）"""
    return {
        'passed': bool(passed), 'reason': str(reason), 'skipped': False,
        'state': str(snap.state), 'direction': str(snap.direction),
        'phase': str(snap.phase),
        'adx': _num(snap.adx), 'adx_dir': str(snap.adx_dir),
        'di_diff': _num(snap.di_diff),
        'position_cap': float(snap.position_cap),
        'allow_buy': bool(snap.allow_buy), 'allow_add': bool(snap.allow_add),
        'force_clear': bool(snap.force_clear),
        'state_date': str(snap.date),
        'use_signal_day': bool(use_signal_day),
        'signal_date': str(signal_date or ''),
        'basis': str(snap.basis), 'error': '', 'source': str(source),
    }


def _regime7_stock_gate(df: pd.DataFrame, stock_code: str,
                        config: Optional[Dict], exclude_last: bool,
                        signal_date: Optional[str], use_db: bool,
                        is_add: bool) -> Dict:
    """个股七态闸门核心：取数 → DI 就绪检查 → 全历史回放 → 权限判定"""
    today = resolve_use_signal_day(config)
    if today:
        exclude_last = False            # 实盘口径：保留信号日当天那根
    # ① 闸门关闭 ⇒ 直接放行（既有契约：主动关闸不拦交易）
    if not is_adx_filter_enabled(config):
        return _empty_result(
            True, 'ADX 闸门未启用（enable_stock_adx_filter=false）',
            skipped=True, use_signal_day=today, signal_date=signal_date or '')
    # ② 无 K 线 ⇒ 保守拒绝（与旧口径一致的"缺数据不放行"）
    if df is None or getattr(df, 'empty', True):
        logger.warning(f'[StockAdxFilter] {stock_code} 无 K 线数据 ⇒ 无法判定个股七态 ⇒ 不放行')
        return _empty_result(
            False, '无 K 线数据 ⇒ 无法判定个股七态 ⇒ 保守不放行',
            use_signal_day=today, signal_date=signal_date or '')
    # ③ 取数：df 带齐 adx/DI/close ⇒ 快路径；否则回落库（防 df 只带固定列）
    cols = set(getattr(df, 'columns', []))
    rows: List[Dict] = []
    source = ''
    if all(c in cols for c in _REQUIRED_COLUMNS):
        rows = _rows_from_df(df, exclude_last)
        source = 'df'
    elif use_db:
        rows = _rows_from_db(stock_code, signal_date, include_signal_day=today)
        source = 'db'
    else:
        logger.error(f'[StockAdxFilter] {stock_code} K 线缺少 adx/DI 列且 use_db=False ⇒ 拒绝')
        return _empty_result(
            False, '缺少 adx/plus_di/minus_di/close 列且禁止取库 ⇒ 保守不放行',
            use_signal_day=today, signal_date=signal_date or '')
    if not rows:
        logger.error(f'[StockAdxFilter] {stock_code} 无个股 adx/DI 数据（missing）⇒ 保守拒绝')
        return _empty_result(
            False, '无个股 ADX/DI 数据（missing，可能 DI 未回填）⇒ 保守不放行',
            use_signal_day=today, signal_date=signal_date or '', source=source)
    # ④ DI 就绪检查：历史中只要有"adx 有值但 DI 缺失"⇒ 状态链不可信 ⇒ 保守拒绝
    bad_di = _di_missing_rows(rows)
    if bad_di > 0:
        logger.warning(f'[StockAdxFilter] {stock_code} 个股 DI 未就绪/回填中'
                       f'（{bad_di} 行 adx 非空但 plus_di/minus_di 缺失）⇒ 保守不放行')
        return _empty_result(
            False, f'个股 DI 未就绪/回填中（{bad_di} 行缺 plus_di/minus_di）⇒ 保守不放行',
            use_signal_day=today, signal_date=signal_date or '', source=source)
    # ⑤ 参数来自与大盘同一份解析器（杜绝两套阈值）
    from trading.index_adx_filter import resolve_regime7_rules
    r = resolve_regime7_rules(config)
    params = r['params']
    need_bars = max(int(params.price_lookback or 1),
                    int(params.ma_period or 1), 1)
    try:
        snaps = build_series(rows, params)
    except Exception as e:
        logger.warning(f'[StockAdxFilter] {stock_code} 七态回放异常({e}) ⇒ 保守不放行',
                       exc_info=True)
        return _empty_result(
            False, f'个股七态回放异常({e}) ⇒ 保守不放行',
            use_signal_day=today, signal_date=signal_date or '', source=source)
    if not snaps:
        return _empty_result(
            False, '个股七态回放无有效结果 ⇒ 保守不放行',
            use_signal_day=today, signal_date=signal_date or '', source=source)
    snap = snaps[-1]
    # ⑥ 数据充分性：窗口/均线/DI/ADX/收盘缺任一 ⇒ 保守拒绝（不猜、不放行）
    missing: List[str] = []
    if snap.adx is None:
        missing.append('ADX')
    if not snap.di_ok:
        missing.append('DI')
    if snap.close is None:
        missing.append('收盘价')
    if snap.high20 is None or snap.low20 is None or snap.ma20 is None:
        missing.append(f'有效收盘不足{need_bars}根')
    if missing:
        reason = (f'个股七态数据不足/缺失（{"、".join(missing)}）⇒ 保守不放行'
                  f'（状态={snap.state}）')
        logger.info(f'[StockAdxFilter] {stock_code} {reason}')
        res = _snapshot_to_result(snap, False, reason, today,
                                  signal_date or '', source)
        return res
    # ⑦ 权限判定：首仓/加仓均仅允许多萌芽/多趋势加强（★2026-12-18 用户要求）；
    #   震荡/多趋势减弱/任一明确·空态一律禁止买入与加仓
    who = '加仓' if is_add else '开新仓'
    allowed, deny_code = stock_gate_allowed(snap, is_add)
    if deny_code == 'excluded_range':
        allowed = False
        reason = (f'个股七态={snap.state} ⇒ {who}禁止'
                  f'（个股ADX过滤不选择震荡；{snap.basis}）')
    elif deny_code == 'buy_state_disallowed':
        allowed = False
        reason = (f'个股七态={snap.state} ⇒ {who}禁止'
                  f'（买入仅允许明确·多·萌芽/明确·多·趋势加强；{snap.basis}）')
    elif allowed:
        reason = f'个股七态={snap.state} ⇒ {who}允许（{snap.basis}）'
    else:
        reason = f'个股七态={snap.state} ⇒ {who}禁止（{snap.basis}）'
    return _snapshot_to_result(snap, allowed, reason, today,
                               signal_date or '', source)


def format_regime7_brief(info: Optional[Dict]) -> str:
    """个股七态判定摘要（供卖出/无卖出判据日志展示）

    info 为 `stock_regime7_state()` 的返回值（可为 None）；
    明确展示 状态 / 状态日 / ADX / ADX方向 / 是否触发强制清仓（或判定不可用原因）。
    """
    if not info:
        return '未判定'
    if info.get('error'):
        return f'判定不可用（{info.get("error")}）'
    state = str(info.get('state') or '-')
    sd = str(info.get('state_date') or '-')
    adx = info.get('adx')
    adx_txt = '-' if adx is None else f'{float(adx):.2f}'
    adx_dir = str(info.get('adx_dir') or '-')
    verdict = '空态强制清仓' if info.get('force_clear') else '非空态不触发清仓'
    return (f'{state}（状态日={sd}, ADX={adx_txt}, ADX方向={adx_dir}）'
            f' ⇒ {verdict}')


def format_gate_result(gate: Dict) -> str:
    """把闸门结果压成一行（通过 / 未通过 / 跳过 都打，便于 grep 对账）"""
    if gate.get('skipped'):
        head = '跳过·放行 ✓'
    elif gate.get('passed'):
        head = '通过 ✓'
    else:
        head = '未通过 ✗'
    label = '信号日' if gate.get('use_signal_day') else 'T-1'
    adx_txt = gate.get('adx')
    adx_txt = '-' if adx_txt is None else f'{float(adx_txt):.2f}'
    di_txt = gate.get('di_diff')
    di_txt = '-' if di_txt is None else f'{float(di_txt):.2f}'
    return (f"ADX 闸门 {head} 状态={gate.get('state') or '-'} "
            f"方向={gate.get('direction') or '-'} "
            f"ADX({label})={adx_txt} ADX方向={gate.get('adx_dir') or '-'} "
            f"DI差={di_txt} "
            f"（{gate.get('reason') or '-'}）")


#: ★【2026-12-17 用户要求】个股层七态强制清仓卖出类型（与大盘 `regime7_force_clear` 区分归因）
SELL_TYPE_STOCK_REGIME7_FORCE_CLEAR = 'stock_regime7_force_clear'


def stock_regime7_state(stock_code: str, signal_date: Optional[str] = None,
                        config: Optional[Dict] = None, *,
                        include_signal_day: Optional[bool] = None,
                        df: Optional[pd.DataFrame] = None,
                        use_db: bool = True) -> Dict:
    """单只个股在信号日的七态判定（供个股层清仓链路复用同一取数/状态机）

    时点口径（与买入闸门同一解析器，绝不分叉）：
      · `include_signal_day` 缺省 ⇒ `resolve_use_signal_day(config)`；
        显式 True（实盘：信号日 T 盘后，取 `date <= T`）；
        显式 False（回测：`signal_date` = 执行日 T，取 `date < T`，即 T-1 及之前）；
      · df 快路径：`exclude_last = not include_signal_day`（回测丢最后一根 = T；实盘保留当天）；
      · 缺数据 / DI 未就绪 / 回放异常 / 数据不足 ⇒ `error` 非空且 `force_clear=False`
        （卖出方向保守：缺数据不砍仓，绝不凭缺数据误清仓）。

    Args:
        stock_code: 股票代码（可带后缀，取数层归一化）
        signal_date: 回测 = 执行日 T（取 `< T`）；实盘 = 信号日 T（取 `<= T`）
        config: 配置（七态参数解析与 `resolve_use_signal_day` 共用）
        include_signal_day: 显式时点覆盖（None = 按配置解析）
        df: 可选快路径 K 线（须带齐 adx/plus_di/minus_di/close 才使用，否则回落库）
        use_db: 缺列或未传 df 时是否允许取库（默认 True）

    Returns:
        `{'state','state_date','direction','phase','adx','adx_dir','di_diff',
          'allow_buy','allow_add','force_clear','error','basis','source'}`
    """
    out: Dict[str, Any] = {
        'state': '', 'state_date': '', 'direction': '', 'phase': '',
        'adx': None, 'adx_dir': '', 'di_diff': None,
        'allow_buy': False, 'allow_add': False, 'force_clear': False,
        'error': '', 'basis': '', 'source': '',
    }
    try:
        today = (resolve_use_signal_day(config) if include_signal_day is None
                 else bool(include_signal_day))
        rows: List[Dict] = []
        source = ''
        # ① 快路径：df 带齐所需列 ⇒ 直接用（不回库）
        if df is not None and all(c in getattr(df, 'columns', [])
                                  for c in _REQUIRED_COLUMNS):
            rows = _rows_from_df(df, exclude_last=not today)
            source = 'df'
        elif use_db:
            rows = _rows_from_db(stock_code, signal_date,
                                 include_signal_day=today)
            source = 'db'
        else:
            out['error'] = '缺少 adx/plus_di/minus_di/close 列且禁止取库'
            return out
        out['source'] = source
        if not rows:
            out['error'] = f'无个股 ADX/DI 数据（信号日={signal_date or "-"}）'
            return out
        # ② DI 就绪检查（与买入闸门同一口径）
        bad_di = _di_missing_rows(rows)
        if bad_di > 0:
            out['error'] = f'个股 DI 未就绪/回填中（{bad_di} 行缺 plus_di/minus_di）'
            return out
        # ③ 与大盘共用同一套七态参数与状态机（唯一实现）
        from trading.index_adx_filter import resolve_regime7_rules
        params = resolve_regime7_rules(config)['params']
        need_bars = max(int(params.price_lookback or 1),
                        int(params.ma_period or 1), 1)
        snaps = build_series(rows, params)
        if not snaps:
            out['error'] = '个股七态回放无有效结果'
            return out
        snap = snaps[-1]
        out.update({
            'state': str(snap.state), 'state_date': str(snap.date),
            'direction': str(snap.direction), 'phase': str(snap.phase),
            'adx': _num(snap.adx), 'adx_dir': str(snap.adx_dir),
            'di_diff': _num(snap.di_diff),
            'allow_buy': bool(snap.allow_buy), 'allow_add': bool(snap.allow_add),
            'force_clear': bool(snap.force_clear), 'basis': str(snap.basis),
        })
        # ④ 数据充分性（与买入闸门同口径）：不充分 ⇒ 卖出方向不触发清仓
        missing: List[str] = []
        if snap.adx is None:
            missing.append('ADX')
        if not snap.di_ok:
            missing.append('DI')
        if snap.close is None:
            missing.append('收盘价')
        if snap.high20 is None or snap.low20 is None or snap.ma20 is None:
            missing.append(f'有效收盘不足{need_bars}根')
        if missing:
            out['force_clear'] = False
            out['error'] = f'个股七态数据不足/缺失（{"、".join(missing)}）'
        return out
    except Exception as e:
        logger.warning(f'[StockAdxFilter] {stock_code} 个股七态判定异常({e}) ⇒ 不触发清仓',
                       exc_info=True)
        out['error'] = f'个股七态判定异常（{e}）'
        out['force_clear'] = False
        return out


def adx_entry_gate(df: pd.DataFrame, stock_code: str = '',
                   config: Optional[Dict] = None,
                   exclude_last: bool = True,
                   signal_date: Optional[str] = None,
                   use_db: bool = True,
                   is_add: bool = False) -> Dict:
    """个股 ADX 买入闸门（首仓 / 加仓共用同一套七态判定）

    Args:
        df: K 线 df（须含 adx/plus_di/minus_di/close 才走快路径，否则回落库）
        stock_code: 股票代码（可带后缀，内部归一化由取数层处理）
        config: 配置
        exclude_last: df 快路径下是否丢掉最后一根（回测默认丢 T 日）
        signal_date: 信号日（库路径据此截断，防前视）
        use_db: 允许自库取数
        is_add: 是否加仓（加仓只校验「非明确·空·趋势加强」）

    Returns:
        含 `passed/reason/state/direction/adx/adx_dir/di_diff/...` 的字典
    """
    return _regime7_stock_gate(df, stock_code, config, exclude_last,
                               signal_date, use_db, is_add)


def add_open_rise_gate(df: pd.DataFrame, stock_code: str = '',
                       config: Optional[Dict] = None) -> Dict:
    """加仓专用：仅「开盘涨跌幅 ±4%（双向）」过滤（职责不变，独立叠加）"""
    if not is_add_open_rise_enabled(config):
        return {'passed': True,
                'reason': '加仓规则2 未启用（enable_add_open_rise_check=false）',
                'skipped': True}
    r = BuyPreFilter._check_open_rise(df, stock_code)       # 只跑规则2
    # `passed` 可能是 numpy.bool_ ⇒ 统一转 Python bool
    ok = bool(r.get('passed'))
    return {'passed': ok, 'reason': r.get('reason', ''), 'skipped': False,
            'value': r.get('value')}


def add_entry_gate(df: pd.DataFrame, stock_code: str = '',
                   config: Optional[Dict] = None,
                   signal_date: Optional[str] = None,
                   use_db: bool = True) -> Dict:
    """加仓总闸门 = 规则2（开盘涨跌幅 ±4%）+ 个股七态（仅多萌芽/多加强允许）"""
    g2 = add_open_rise_gate(df, stock_code, config)
    if not g2['passed']:
        base = _empty_result(False, f'加仓-规则2-{g2["reason"]}',
                             skipped=bool(g2.get('skipped')),
                             use_signal_day=resolve_use_signal_day(config),
                             signal_date=signal_date or '')
        return base
    ga = adx_entry_gate(df, stock_code, config, signal_date=signal_date,
                        use_db=use_db, is_add=True)
    base = dict(ga)
    if not ga['passed']:
        base['passed'] = False
        base['reason'] = f'加仓-ADX-{ga["reason"]}'
        return base
    base['passed'] = True
    base['reason'] = '加仓-规则2-通过' if not g2.get('skipped') else ''
    base['detail'] = {'rule2': g2, 'adx': ga}
    return base


def describe_adx_params(config: Optional[Dict] = None) -> str:
    """ADX 一族参数的一行摘要（回测与实盘共用同一实现，防口径漂移）"""
    parts: List[str] = []
    # ① 开关
    try:
        parts.append(f'enable_stock_adx_filter={is_adx_filter_enabled(config)}')
    except Exception:
        pass
    # ② 七态参数（与大盘共用 regime7_*）
    try:
        from trading.index_adx_filter import resolve_regime7_rules
        r = resolve_regime7_rules(config)
        parts.append(
            '个股七态=与大盘共用 regime7_*'
            f'(ADX阈值={r["adx_threshold"]:g}, DI死区={r["di_deadband"]:g}, '
            f'DI确认={r["di_confirm_days"]}日, 状态确认={r["state_confirm_days"]}日, '
            f'价格窗口={r["price_lookback"]}日±{r["price_band"]:g}, '
            f'MA={r["ma_period"]}日)')
    except Exception:
        pass
    # ③ 时点（与大盘同一解析器）
    try:
        today = resolve_use_signal_day(config)
        parts.append(
            f'时点={"信号日当天(T)" if today else "前一根(T-1)"}'
            f'（{"实盘口径" if today else "回测口径"}）')
    except Exception:
        pass
    # ④ 个股层权限口径：排除震荡 + 明确·空三态禁买/禁加仓（★2026-12-17 用户要求）
    parts.append('首仓/加仓=均仅明确·多·萌芽/明确·多·趋势加强允许（★2026-12-18 用户要求；'
                 '震荡/多趋势减弱/任一明确·空态禁止；加仓不受仓位上限控制）')
    return ' | '.join(parts)
