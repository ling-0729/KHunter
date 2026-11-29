# -*- coding: utf-8 -*-
"""★★ 股票池**每日排序**（K2 · 持仓股优先）✓ —— REQ-2026-008 ★★

用户口径 ✓（2026-10-08 定稿 ✓，共 8 项 ✓）：
  ① **持仓股优先** ✓ —— 持仓股（用于加仓）**整体排在非持仓股之前** ✓
  ② **K2 仅作用于非持仓股** ✓ —— 非持仓股按"**距池内中位越近越优先**"排 ✓
  ③ 持仓段**保持池内原序** ✓（不重排 ✗）
  ④ 非持仓段 **> 1 只即排序** ✓（`pool_order_min_n` 默认 **2** ✓）
  ⑤ RS20 基准 = **中证全指 `000985.CSI`** ✓（`market_index_adx` ✓ `period=14` ✓）
  ⑥ **回测 ✓ 自适应 ✓ 实盘 ✓ 复用本模块**（**同一实现** ✓ 防口径分叉 ✗）
  ⑦ 默认 `pool_order=added_asc` ✓（= 现状 ✓ 零行为变化 ✓）
  ⑧ `pool_order` 可经**回测参数 / 前端**设置 ✓

## K2 公式 ✓（特征一律取 **T-1** ✓ 防前视 ✗）

    pct_bias = 池内升序分位( BIAS5(T-1) )          # 池内 ✓ 不是全市场 ✗
    pct_rs   = 池内升序分位( RS20(T-1)  )
    G        = 0.5*(1-pct_bias) + 0.5*(1-pct_rs)   # 偏好"冷"端 ✓
    score    = -abs(G - 0.5)                       # ★ 距中位越近越大 ✓
    非持仓段 = sorted(score 降序) ✓

  · `BIAS5 = (close(T-1) − MA5(T-1)) / MA5(T-1) × 100` ✓
  · `RS20  = [close(T-1)/close(T-21) − 1] − [idx(T-1)/idx(T-21) − 1]` ✓

## 降级规则 ✓（**绝不静默** ✗✓ —— 降级必打 WARNING ✓）

| 情形 ✓ | 处理 ✓ |
|---|---|
| 非持仓组 `n ≤ min_n−1`（默认 ≤1 ✓） | **不排序** ✗ 保持原序 ✓ |
| **有效样本 < 2**（缺 K 线/缺指数 ✓） | **整组原序** ✓ + WARNING ✓（避免"无信息却重排"✗） |
| 某票 `BIAS5`/`RS20` 为 NaN ✓ | **排非持仓段最后** ✓，**仍留池** ✓（≠ 拒买 ✓） |
| 指数数据不足 21 根 ✓ | 同"有效样本<2" ⇒ 整组原序 + WARNING ✓ |

⚠️ 本模块**只排序、不增删、不改字段** ✗✓（返回**新列表** ✓，元素为**原 dict 引用** ✓）。
"""
import logging
from typing import Dict, List, Optional, Sequence, Tuple

logger = logging.getLogger(__name__)

# ==================== 排序口径常量 ✓ ====================
ORDER_ADDED_ASC = 'added_asc'      #: 正序（老票优先）✓ = **默认** ✓ = 现状 ✓
ORDER_ADDED_DESC = 'added_desc'    #: 倒序（新票优先）✓ = 旧 `reverse_pool_order: 1` ✓
ORDER_MID_SCORE = 'mid_score'      #: ★ K2 ✓（持仓优先 + 非持仓"距中位" ✓）

VALID_ORDERS: Tuple[str, ...] = (ORDER_ADDED_ASC, ORDER_ADDED_DESC, ORDER_MID_SCORE)

#: 别名 ✓（大小写/中文/旧写法 ✓；`''`/None ⇒ **跟随** ✓ 由调用方决定 ✓）
ORDER_ALIASES: Dict[str, str] = {
    'added_asc': ORDER_ADDED_ASC, 'asc': ORDER_ADDED_ASC, '正序': ORDER_ADDED_ASC,
    'old_first': ORDER_ADDED_ASC, '老票优先': ORDER_ADDED_ASC,
    'added_desc': ORDER_ADDED_DESC, 'desc': ORDER_ADDED_DESC, '倒序': ORDER_ADDED_DESC,
    'new_first': ORDER_ADDED_DESC, '新票优先': ORDER_ADDED_DESC,
    'mid_score': ORDER_MID_SCORE, 'k2': ORDER_MID_SCORE, 'mid': ORDER_MID_SCORE,
    '中位': ORDER_MID_SCORE, '距中位': ORDER_MID_SCORE,
    # ⚠️ 以下表示"**未显式设置**"✗ ⇒ 回落 `reverse_pool_order` / 默认 ✓
    '': '', 'none': '', 'follow': '', '跟随': '', '跟随回测模式': '',
}

#: 默认值 ✓
DEFAULT_POOL_ORDER = ORDER_ADDED_ASC
DEFAULT_MIN_N = 2                  #: ★ 决议 ④：非持仓组 **> 1 只即排序** ✓
DEFAULT_TARGET_PCT = 0.5           #: 参照点 = 池内中位 ✓
DEFAULT_BIAS_WINDOW = 5            #: BIAS5 ✓
DEFAULT_RS_WINDOW = 20             #: RS20 ✓
DEFAULT_BENCHMARK = '000985.CSI'   #: ★ 决议 ⑤：中证全指 ✓

#: 引擎 side 键名 ✓（与 yaml / 前端**同名** ✓）
KEY_POOL_ORDER = 'pool_order'
KEY_MIN_N = 'pool_order_min_n'
KEY_TARGET_PCT = 'pool_order_target_pct'
KEY_BIAS_WINDOW = 'pool_order_bias_window'
KEY_RS_WINDOW = 'pool_order_rs_window'
KEY_BENCHMARK = 'pool_order_benchmark'

#: 只用于**本模块**的诊断（**不进 yaml** ✗ —— 避免"配了没人读"✗）
_BENCH_CLOSE_CACHE: Dict[Tuple[str, str], List[Tuple[str, float]]] = {}


# ==================== 配置解析 ✓（复用唯一入口 `effective` ✓） ====================
def _resolve(config: Optional[Dict], key: str, engine_config: Optional[Dict], default):
    """★ 复用 `utils.backtest_mode.effective` ✗✓（与 `adx_*` / `index_cap_*` **同一范式** ✓）

    优先级 ✓：请求 config 显式 ✓ > yaml 显式（顶层/节内 ✓）> 模式预设 ✓ > 默认 ✓
    ⚠️ 不自己写解析 ✗（本项目血泪：两份解析器 ⇒ 必然分叉 ✗）。
    """
    from utils.backtest_mode import effective
    return effective(key, config, engine_config, default)


def resolve_pool_order(config: Optional[Dict] = None,
                       engine_config: Optional[Dict] = None) -> str:
    """解析**排序口径** ✓（`pool_order` ✓；**回测与实盘共用** ✓）

    ① 显式 `pool_order`（请求 config ✓ / yaml ✓）⇒ 用它 ✓（支持别名 ✓）；
    ② 未显式 ✗ ⇒ **兼容映射** `reverse_pool_order`（`0→added_asc` ✓ / `1→added_desc` ✓）；
    ③ 仍无 ⇒ **默认 `added_asc`** ✓（= 现状 ✓ 零行为变化 ✓）。

    ⚠️ 非法值 ⇒ **回落 `added_asc`** ✓ + WARNING ✓（**不抛异常** ✗ —— 不因一个笔误让回测失败 ✓）。
    """
    raw = _resolve(config, KEY_POOL_ORDER, engine_config, '')
    val = _normalize_order(raw)
    if val:
        return val
    # ⚠️ `follow` / `跟随` 等"**未显式设置**"别名 ⇒ **静默**回落 ✓（不是笔误 ✗，不该告警 ✗）
    _raw_key = '' if raw is None else str(raw).strip().lower()
    if _raw_key not in ORDER_ALIASES:
        logger.warning(f'[池排序] pool_order={raw!r} 非法 ⇒ 回落默认 {DEFAULT_POOL_ORDER} ✓')

    # ② 兼容旧键 ✓（`reverse_pool_order`：0 正序 / 1 倒序 ✓）
    try:
        legacy = _resolve(config, 'reverse_pool_order', engine_config, None)
    except Exception:
        legacy = None
    try:
        return ORDER_ADDED_DESC if int(legacy) else ORDER_ADDED_ASC
    except (TypeError, ValueError):
        return DEFAULT_POOL_ORDER


def _normalize_order(raw) -> str:
    """把各种写法归一到三档 ✓（认不出 ⇒ `''` = 未显式 ✓）"""
    if raw is None:
        return ''
    key = str(raw).strip().lower()
    if key in ORDER_ALIASES:
        return ORDER_ALIASES[key]
    return key if key in VALID_ORDERS else ''


def _resolve_num(config, key, engine_config, default, cast):
    raw = _resolve(config, key, engine_config, None)
    if raw is None or raw == '':
        return default
    try:
        return cast(raw)
    except (TypeError, ValueError):
        logger.warning(f'[池排序] {key}={raw!r} 非法 ⇒ 回落默认 {default} ✓')
        return default


def resolve_min_n(config=None, engine_config=None) -> int:
    """非持仓组**排序门槛** ✓（默认 2 ⇒ **>1 只即排序** ✓）"""
    v = _resolve_num(config, KEY_MIN_N, engine_config, DEFAULT_MIN_N, int)
    return v if v >= 2 else DEFAULT_MIN_N


def resolve_target_pct(config=None, engine_config=None) -> float:
    v = _resolve_num(config, KEY_TARGET_PCT, engine_config, DEFAULT_TARGET_PCT, float)
    return v if 0.0 <= v <= 1.0 else DEFAULT_TARGET_PCT


def resolve_bias_window(config=None, engine_config=None) -> int:
    v = _resolve_num(config, KEY_BIAS_WINDOW, engine_config, DEFAULT_BIAS_WINDOW, int)
    return v if 2 <= v <= 250 else DEFAULT_BIAS_WINDOW


def resolve_rs_window(config=None, engine_config=None) -> int:
    v = _resolve_num(config, KEY_RS_WINDOW, engine_config, DEFAULT_RS_WINDOW, int)
    return v if 2 <= v <= 250 else DEFAULT_RS_WINDOW


def resolve_benchmark(config=None, engine_config=None) -> str:
    raw = _resolve(config, KEY_BENCHMARK, engine_config, None)
    s = str(raw).strip() if raw not in (None, '') else ''
    return s or DEFAULT_BENCHMARK


# ==================== 小工具 ✓ ====================
def norm_date(v) -> str:
    """日期归一为 **`YYYY-MM-DD`** ✓（`YYYYMMDD` ✓ / `date` ✓ / `datetime` ✓）

    ⚠️ 必须归一 ✗✓：个股 K 线是 `'2026-09-30'` ✓，而指数表 `market_index_adx.trade_date`
      是 **`'20260930'`** ✓ ⇒ 不归一 ⇒ "找不到 T-1" ✗（静默降级 ✗）。
    """
    if v is None:
        return ''
    if hasattr(v, 'strftime'):
        return v.strftime('%Y-%m-%d')
    s = str(v).strip()
    digits = ''.join(ch for ch in s if ch.isdigit())
    if len(digits) >= 8:
        return f'{digits[:4]}-{digits[4:6]}-{digits[6:8]}'
    return s[:10]


def is_holding(candidate: Dict, holding_codes: Optional[set] = None) -> bool:
    """★ 是否**持仓股** ✓（**必须双判** ✗✓ —— REQ-2026-008 §5.1 ✓）

    ① 当日**新入池**的持仓股：条目带 `from_holding=True` ✓
       （`backtest_engine._add_holdings_to_pool` ✓ / `strategy_runner._add_holdings_to_pool` ✓）；
    ② **历史池继承**来的持仓股：**没有该标记** ✗ ⇒ 用当日持仓集合兜底 ✓
       （⚠️ 只信 ① ⇒ 会把这类票当非持仓股、被 K2 重排 ✗ ⇒ **违背"持仓股优先"** ✗✗）。

    Args:
        candidate: 池条目 ✓（`{'stock': {...}, ...}` ✓）
        holding_codes: 当日持仓代码集合 ✓（回测=positions ✓ / 实盘=portfolio ✓）
    """
    if not isinstance(candidate, dict):
        return False
    if candidate.get('from_holding') is True:
        return True
    if not holding_codes:
        return False
    code = (candidate.get('stock') or {}).get('stock_code')
    if code is None:
        code = candidate.get('stock_code')
    return str(code) in holding_codes


def _added_date_of(candidate: Dict) -> str:
    v = (candidate or {}).get('added_date')
    return norm_date(v) if v is not None else ''


def _code_of(candidate: Dict) -> str:
    code = ((candidate or {}).get('stock') or {}).get('stock_code')
    if code is None:
        code = (candidate or {}).get('stock_code')
    return '' if code is None else str(code)


def closes_before(df, trade_date: str, need: int) -> List[float]:
    """取 `df` 中 **`date < trade_date`** 的**最后至多 `need` 个** `close` ✓（**可能更少** ✓）

    ⚠️ 防前视 ✓：**严格 `<`** ✗✓（调用方传的 T 那根**一律排除** ✗）；
    ⚠️ 不假设入参排序 ✓（升/倒序都归一 ✓ —— 历史踩过"缓存顺序不定"的坑 ✓）；
    ⚠️ **不足 `need` 也照返** ✗✓（`BIAS5` 只要 5 根 ✓，`RS20` 才要 21 根 ✓ ⇒
      由调用方**各自**判长度 ✓；若这里直接返 `None` ⇒ 5 根 K 线的次新股连 BIAS5 都算不出 ✗）。
    """
    if df is None or len(df) == 0:
        return []
    try:
        cols = list(getattr(df, 'columns', []))
        if 'close' not in cols:
            return []
        if 'date' in cols:
            t = norm_date(trade_date)
            rows = [(norm_date(d), c) for d, c in zip(df['date'], df['close'])
                    if norm_date(d) and norm_date(d) < t]
            rows.sort(key=lambda x: x[0])                 # ★ 升序 ✓ 与入参顺序无关 ✓
            return [float(c) for _, c in rows[-need:]]
        return [float(c) for c in list(df['close'])[-need:]]   # 无 date ⇒ 只能按最后 need 行 ✓
    except (TypeError, ValueError, KeyError):
        return []


def _pct_rank(values: Dict[str, float]) -> Dict[str, float]:
    """★ **池内**升序分位 ✓（0..1 ✓；分母 `n−1` ✓）

    ⚠️ 必须在**当日池内**算 ✗✓（套全市场分位 ⇒ 池内结论反掉 ✗ —— 上游实测教训 ✓）；
    ⚠️ 并列 ⇒ 按 `code` 升序**依次占位** ✓ ⇒ **确定性** ✓（同一输入同一输出 ✓）。
    """
    codes = sorted(values.keys(), key=lambda c: (values[c], c))
    n = len(codes)
    if n <= 1:
        return {c: 0.0 for c in codes}
    return {c: i / (n - 1) for i, c in enumerate(codes)}


# ==================== 基准（指数）取数 ✓ ====================
def load_benchmark_closes(benchmark: str, trade_date: str,
                          db_path: Optional[str] = None) -> List[Tuple[str, float]]:
    """读基准指数收盘序列 ✓（`(date, close)` **升序** ✓；失败 ⇒ `[]` ✓ 不抛 ✗）

    - 源 ✓：`market_index_adx`（`index_code=benchmark` ✓、`period=14` ✓ 库内唯一取值 ✓）；
    - ⚠️ `trade_date` 为 **`YYYYMMDD`** ✓ ⇒ 统一归一到 `YYYY-MM-DD` ✓（便于与个股比较 ✓）；
    - **进程内缓存** ✓（同一 `(benchmark, date)` 只查一次 ✓ —— 每日一次即可 ✓）。
    """
    key = (str(benchmark), norm_date(trade_date))
    if key in _BENCH_CLOSE_CACHE:
        return _BENCH_CLOSE_CACHE[key]
    out: List[Tuple[str, float]] = []
    try:
        import sqlite3
        from pathlib import Path
        db = Path(db_path) if db_path else (
            Path(__file__).resolve().parents[1] / 'data' / 'stock_selection.db')
        if not db.exists():
            logger.warning(f'[池排序] 指数库不存在（{db}）⇒ 无法算 RS20 ⇒ 降级原序 ✓')
            _BENCH_CLOSE_CACHE[key] = out
            return out
        conn = sqlite3.connect(str(db))
        try:
            rows = conn.execute(
                'SELECT trade_date, close FROM market_index_adx '
                'WHERE index_code=? AND close IS NOT NULL AND trade_date < ? '
                'ORDER BY trade_date DESC LIMIT 40',
                (str(benchmark), norm_date(trade_date).replace('-', ''))).fetchall()
        finally:
            conn.close()
        rows = [(norm_date(d), float(c)) for d, c in rows if c is not None]
        rows.sort(key=lambda x: x[0])
        out = rows
    except Exception as e:                       # ⚠️ 取数失败 ⇒ 降级 ✓（绝不因此中断回测 ✗）
        logger.warning(f'[池排序] 读基准 {benchmark} 失败（{e}）⇒ 降级原序 ✓')
    _BENCH_CLOSE_CACHE[key] = out
    return out


def clear_benchmark_cache() -> None:
    """清基准缓存 ✓（回测切换区间/换基准时用 ✓，与 `clear_engine_yaml_cache` 同理 ✓）"""
    _BENCH_CLOSE_CACHE.clear()


# ==================== 因子 ✓ ====================
def compute_factors(others: Sequence[Dict], trade_date: str,
                    kline_map: Optional[Dict] = None,
                    benchmark_closes: Optional[Sequence] = None,
                    config: Optional[Dict] = None,
                    engine_config: Optional[Dict] = None) -> Dict[str, Dict]:
    """算**非持仓股**的 `BIAS5 / RS20 / pct / G / score` ✓（诊断 + 排序共用 ✓）

    Returns:
        `{code: {'bias5', 'rs20', 'pct_bias', 'pct_rs', 'g', 'score'}}` ✓
        ⚠️ 缺数据的票**照给条目** ✓，只是 `bias5/rs20 = None` ✓（⇒ 排序时排最后 ✓ 但仍留池 ✓）。
    """
    bias_w = resolve_bias_window(config, engine_config)
    rs_w = resolve_rs_window(config, engine_config)
    target = resolve_target_pct(config, engine_config)
    need_bias = bias_w                          # BIAS5 只要 bias_w 根 ✓
    need_rs = rs_w + 1                          # RS20 要 `close(T-1)` 与 `close(T-21)` ✓
    need = max(need_bias, need_rs)

    b_closes: List[float] = []
    if benchmark_closes:
        try:
            if isinstance(benchmark_closes, dict):
                items = [(norm_date(d), float(c)) for d, c in benchmark_closes.items()]
            else:
                items = [(norm_date(d), float(c)) for d, c in benchmark_closes]
            items.sort(key=lambda x: x[0])       # ★ 基准也要**归一日期** ✓（`YYYYMMDD` ✗✓）
            t = norm_date(trade_date)
            b_closes = [float(c) for d, c in items if d < t][-need_rs:]
        except (TypeError, ValueError):
            b_closes = []

    out: Dict[str, Dict] = {}
    raw_bias: Dict[str, float] = {}
    raw_rs: Dict[str, float] = {}
    for c in others:
        code = _code_of(c)
        df = (kline_map or {}).get(code)
        closes = closes_before(df, trade_date, need) if df is not None else []
        bias5 = rs20 = None
        if closes:
            try:
                if len(closes) >= need_bias:       # ★ BIAS5 **单独**判长度 ✓
                    ma = sum(closes[-bias_w:]) / float(bias_w)
                    if ma > 0:
                        bias5 = (closes[-1] - ma) / ma * 100.0
                if (len(closes) >= need_rs and len(b_closes) >= need_rs
                        and b_closes[-rs_w - 1] > 0 and closes[-rs_w - 1] > 0):
                    stock_ret = closes[-1] / closes[-rs_w - 1] - 1.0
                    bench_ret = b_closes[-1] / b_closes[-rs_w - 1] - 1.0
                    rs20 = (stock_ret - bench_ret) * 100.0
            except (TypeError, ValueError, ZeroDivisionError):
                bias5 = rs20 = None
        out[code] = {'bias5': bias5, 'rs20': rs20, 'pct_bias': None,
                     'pct_rs': None, 'g': None, 'score': None}
        if bias5 is not None:
            raw_bias[code] = bias5
        if rs20 is not None:
            raw_rs[code] = rs20

    pb = _pct_rank(raw_bias) if len(raw_bias) >= 2 else {}
    pr = _pct_rank(raw_rs) if len(raw_rs) >= 2 else {}
    for code, d in out.items():
        if code in pb and code in pr:
            g = 0.5 * (1.0 - pb[code]) + 0.5 * (1.0 - pr[code])
            d.update(pct_bias=pb[code], pct_rs=pr[code], g=g,
                     score=-abs(g - target))
    return out


# ==================== 主入口 ✓ ====================
def _last_kline_day(kline_map: Optional[Dict], code, trade_date) -> str:
    """★ 该票 **严格早于 `trade_date`** 的**最后一根** K 线日期 ✓（无 ⇒ `''` ✓）

    ⚠️ 只对"**缺样本**"的少数票调用 ✓ —— **不得**全池遍历 ✗
      （回测里池可上千只、每只上千行 ⇒ 会白烧时间 ✗）。
    """
    df = (kline_map or {}).get(str(code))
    if df is None:
        return ''
    try:
        days = [norm_date(v) for v in list(df['date'])]
    except (KeyError, TypeError):
        return ''
    t = norm_date(trade_date)
    days = [d for d in days if d and d < t]
    return max(days) if days else ''


def _benchmark_ref_day(benchmark_closes, trade_date) -> str:
    """★ **市场最新行情日** ✓ = 基准序列里严格早于 `trade_date` 的最后一根 ✓（无 ⇒ `''` ✓）

    ⚠️ 拿它当"**停牌判定锚点**"✗✓（基准**每个交易日都有行情** ✓）：
      某票最后一根 **< 它** ⇒ 该票**当日没有交易** ✓ = **停牌/无行情** ✓。
      · 比"全池扫一遍取 max"便宜 ✗✓（O(基准根数) 而已 ✓）；
      · 回测 ✓ 实盘 ✓ 两处都成立 ✓（都按各自的 `trade_date` 截止 ✓ 不越界 ✗）。
    """
    try:
        items = (list(benchmark_closes.items())
                 if isinstance(benchmark_closes, dict) else list(benchmark_closes or []))
    except Exception:
        return ''
    t = norm_date(trade_date)
    days = [norm_date(k) for k, _v in items]
    days = [d for d in days if d and d < t]
    return max(days) if days else ''


def describe_diag_suffix(diag: Optional[Dict], order: str) -> str:
    """★ 排序诊断**摘要后缀**（**唯一实现** ✓）：主回测 ✓ 自适应 ✓ 实盘 ✓ 共用

    用户口径 ✓（2026-10-08 ✓）："**直接改为停牌中 N 只**" ✓
      —— 原日志只写"有效样本 116"✗ ⇒ 用户必问"为什么**非持仓 119**、
        **有效样本 116**"✗（实测发生过 ✓）⇒ 现在**直接写明**归因 ✓。

    输出示例 ✓：
      `｜持仓优先 8 只 ✓ + 非持仓 119 只（有效样本 116 ✓，**停牌中 3 只** ⇒ 排最后、仍在池中 ✓）`
      `｜持仓优先 1 只 ✓ + 非持仓 60 只（有效样本 58 ✓，**停牌中 1 只**…，其它缺数据 1 只 ⇒ 排最后、仍在池中 ✓）`

    ⚠️ 两档**都不拒买、不丢票** ✗✓（只是 `_key` 里排最后 ✓、清单会标 `缺数据 ⇒ 排最后` ✓）：
      · **停牌中** ✓：无 K 线 ✓（实盘预加载会排除停牌/退市 ✓）或"最新一根 < 市场最新行情日"✓；
      · **其它缺数据** ✓：有最新行情但样本不足（新股 ✗）/缺列 ✗ ⇒ BIAS5/RS20 算不出 ✓。
    ⚠️ 非 K2 档（`added_asc` ✓ / `added_desc` ✓）⇒ 返回 `''` ✓（与旧日志逐字一致 ✓）。
    ⚠️ 无锚点（基准缺 ✓）⇒ **不猜** ✗ 一律计入"其它缺数据" ✓。
    """
    d = diag or {}
    if order != ORDER_MID_SCORE:
        return ''
    _susp = int(d.get('n_suspended') or 0)
    _miss = int(d.get('n_missing') or 0)
    out = (f"｜持仓优先 {d.get('n_holding')} 只 ✓ + 非持仓 {d.get('n_others')} 只"
           f"（有效样本 {d.get('n_scored')} ✓")
    if _susp > 0:
        out += f"，**停牌中 {_susp} 只** ⇒ 排最后、仍在池中 ✓"
    if _miss > 0:
        out += f"，其它缺数据 {_miss} 只 ⇒ 排最后、仍在池中 ✓"
    return out + '）'


def rank_pool(candidates: Optional[Sequence[Dict]],
              trade_date,
              holding_codes: Optional[set] = None,
              config: Optional[Dict] = None,
              engine_config: Optional[Dict] = None,
              kline_map: Optional[Dict] = None,
              benchmark_closes: Optional[Sequence] = None,
              diag: Optional[Dict] = None) -> List[Dict]:
    """★★ 池排序**唯一实现** ✓（回测 ✓ 自适应 ✓ 实盘 ✓ 共用 —— REQ-2026-008 决议 ⑥ ✓）★★

    Args:
        candidates: 当日池 ✓（`list[{'stock': {...}, 'added_date': ...}]` ✓）
        trade_date: **T 日** ✓（特征一律取 `T-1` 及更早 ✓ 防前视 ✗）
        holding_codes: 当日持仓代码集合 ✓（与 `from_holding` 标记**双判** ✓）
        config / engine_config: 解析 `pool_order*` 用 ✓（**复用 `effective`** ✓）
        kline_map: `{code: DataFrame(date, close...)}` ✓（回测=引擎缓存 ✓ 实盘=预加载缓存 ✓）
        benchmark_closes: 基准序列 ✓（`dict{date: close}` 或 `[(date, close)]` ✓；
                          **None ⇒ 模块内自取** ✓ —— 单测可注入 ⇒ 不碰库 ✓）
        diag: **可选出参** ✓（填 `order / counts / factors / degraded` ✓ 供日志 ✓）

    Returns:
        **新列表** ✓：`[持仓股组（原序 ✓）] + [非持仓股组（K2 序 ✓）]`
        ⚠️ **不修改入参** ✗✓、**不增删条目** ✗✓（元素为原 dict 引用 ✓）。
    """
    pool = list(candidates or [])
    order = resolve_pool_order(config, engine_config)

    def _fill_diag(**kw):
        if diag is not None:
            diag.clear()
            diag.update({'order': order, 'n_total': len(pool)}, **kw)

    if not pool:
        _fill_diag(n_holding=0, n_others=0, n_scored=0, factors={}, degraded='池为空')
        return []

    # ---- ① 分组 ✓（**持仓股优先** ✓；持仓段**保持原序** ✓ 决议 ① ✓）----
    holding = [c for c in pool if is_holding(c, holding_codes)]
    others = [c for c in pool if not is_holding(c, holding_codes)]

    # ---- ② 非 `mid_score` ⇒ **原序** ✓（默认路径 = 现状 ✓ 零行为变化 ✓）----
    if order != ORDER_MID_SCORE:
        if order == ORDER_ADDED_DESC:
            ordered = list(reversed(pool))            # 兼容旧键 ✓（整体倒序 ✓）
        else:
            ordered = pool
        _fill_diag(n_holding=len(holding), n_others=len(others), n_scored=0,
                   factors={}, degraded='')
        return ordered

    # ---- ③ K2 门槛 ✓（决议 ④ ✓：**>1 只即排序** ✓）----
    min_n = resolve_min_n(config, engine_config)
    if len(others) <= min_n - 1:
        _fill_diag(n_holding=len(holding), n_others=len(others), n_scored=0,
                   factors={}, degraded=f'非持仓组 {len(others)} 只 ≤ {min_n - 1} ⇒ 不排序 ✓')
        return holding + others

    # ---- ④ 基准 ✓（未注入 ⇒ 模块内自取 ✓ 一次/日 ✓）----
    if benchmark_closes is None:
        benchmark_closes = load_benchmark_closes(
            resolve_benchmark(config, engine_config), norm_date(trade_date))

    # ---- ⑤ 因子 ✓ ----
    factors = compute_factors(others, trade_date, kline_map=kline_map,
                              benchmark_closes=benchmark_closes,
                              config=config, engine_config=engine_config)
    scored = [c for c in others if (factors.get(_code_of(c)) or {}).get('score') is not None]

    # ---- ⑤b 缺失**归因** ✓（2026-10-08 用户口径 ✓："**直接改为停牌中 N 只**" ✓）----
    #   ★ 口径 ✓（两档都**不拒买、不丢票** ✗✓，只是排最后 ✓）：
    #     · **停牌中** ✓：无 K 线 ✓（实盘预加载把停牌/退市排除 ✓）
    #       或"最新一根 < 市场最新行情日"✓（锚点 = 基准最后一根 ✓ 见 `_benchmark_ref_day` ✓）；
    #     · **其它缺数据** ✓：有最新行情 ✓ 但样本不足（新股 ✗）/缺列 ✗ ⇒ RS20 算不出 ✓。
    #   ⚠️ **只扫"缺样本"的少数票** ✗✓（全池扫 = 回测里白烧时间 ✗）。
    _ref_day = _benchmark_ref_day(benchmark_closes, trade_date)
    _na = [c for c in others if (factors.get(_code_of(c)) or {}).get('score') is None]
    if _ref_day:
        _n_susp = sum(1 for c in _na
                      if _last_kline_day(kline_map, _code_of(c), trade_date) < _ref_day)
    else:
        _n_susp = 0        # 无锚点 ⇒ **不猜** ✗（一律计入"其它缺数据" ✓）
    _na_diag = {'n_suspended': _n_susp, 'n_missing': max(0, len(_na) - _n_susp),
                'ref_day': _ref_day}

    # ⚠️ **有效样本 < 2 ⇒ 整组原序** ✓ + **WARNING 不静默** ✗✓
    #   （否则"全 NaN"会按 (added_date, code) 重排 ⇒ **无信息却改了顺序** ✗）
    if len(scored) < 2:
        logger.warning(
            f'[池排序] {norm_date(trade_date)} pool_order=mid_score 但**有效样本仅 '
            f'{len(scored)}/{len(others)}** ✓（缺 K 线/缺基准 ⇒ RS20 不可算）'
            f' ⇒ **整组保持原序** ✓（不静默 ✗）')
        _fill_diag(n_holding=len(holding), n_others=len(others), n_scored=len(scored),
                   factors=factors, degraded='有效样本<2 ⇒ 原序', **_na_diag)
        return holding + others

    # ---- ⑥ 排序 ✓（NaN ⇒ 最后 ✓；并列 ⇒ `added_date` 升序 ✓ 再 `code` 升序 ✓）----
    def _key(c: Dict):
        f = factors.get(_code_of(c)) or {}
        s = f.get('score')
        nan = s is None
        return (1 if nan else 0,            # ★ 缺数据的排**最后** ✓（仍留池 ✓）
                -float(s) if not nan else 0.0,
                _added_date_of(c),          # 二级键：老票优先 ✓（确定性 ✓）
                _code_of(c))                # 三级键：代码升序 ✓（确定性 ✓）

    ordered = holding + sorted(others, key=_key)
    _fill_diag(n_holding=len(holding), n_others=len(others), n_scored=len(scored),
               factors=factors, degraded='', **_na_diag)
    return ordered


def describe_order(order: str) -> str:
    """一行口径摘要 ✓（供日志 ✓ —— 与 `describe_adx_params` 同风格 ✓）"""
    return {
        ORDER_ADDED_ASC: '正序（老票优先）✓ = 现状 ✓',
        ORDER_ADDED_DESC: '倒序（新票优先）✓',
        ORDER_MID_SCORE: ('★ K2 ✓：**持仓股优先** ✗✓ + 非持仓股'
                          '「距池内中位越近越优先」✓'),
    }.get(order, str(order))


def format_pool_listing(candidates: Optional[Sequence[Dict]],
                        order: str = '',
                        diag: Optional[Dict] = None,
                        holding_codes: Optional[set] = None) -> List[str]:
    """★★ 池清单**展示的唯一实现** ✓（2026-10-08 用户要求 ✓）：主回测 ✓ 自适应 ✓ 实盘 ✓ 共用 ★★

    用户原话 ✓："**股票池应该显示排序后的股票池，请显著标明持仓股在最前面，
    请参考回测的格式，保持一致**" ✓

    ⚠️ 动机 ✗✓（此前三处**各写一遍** ✗ ⇒ 显示不一致 ✗）：
      · **主回测** ✓：`可买股票池详情（按买入顺序 ✓）` + **分组头** ✓ + K2 明细 ✓
        ⇒ **基准格式** ✓（本函数**逐字复刻** ✓，输出与改造前**完全一致** ✓）；
      · **自适应回测** ✗：平铺 ✓ 且**在排序之前**打印 ✗ ⇒ 显示的是**未排序**池 ✗；
      · **实盘** ✗：`股票池清单` 平铺 ✗（无分组头 ⇒ 看不出"持仓股在最前"✗）。
    ⇒ 抽成唯一实现 ✓ ⇒ 谁改格式都一起变 ✓ ⇒ **不可能再分叉** ✗✓。

    口径 ✓：
      · `order == mid_score`（K2 ✓）⇒ **分组** ✓：持仓段在前 ✓ + 头
        `── ① 持仓股优先（加仓）✓ ──` ✓；非持仓段 + 头
        `── ② 非持仓股（K2：距池内中位越近越优先 ✓）──` ✓（**各只打一次** ✓）；
      · 其它档（`added_asc` ✓ / `added_desc` ✓）⇒ **平铺** ✗（不出现分组头 ✗）；
      · 传入顺序 = **买入/加仓顺序** ✓（调用方必须先 `rank_pool` ✓ ——
        ⚠️ **不得**在排序前调用 ✗，否则显示的是物理序 ✗）；
      · K2 明细 ✓：有因子 ⇒ `，score=…，G=…，BIAS5=…，RS20=…` ✓；
        非持仓但缺因子 ⇒ `，**缺数据 ⇒ 排最后** ✓（仍在池中 ✓）` ✓（不静默 ✓）；
      · **空池 ⇒ 返回 `[]`** ✓（调用方自行决定是否打印 ✓）。

    ⚠️ **纯函数** ✓：不打印 ✗、不改入参 ✗、不读文件 ✗ ⇒ 便于单测与"三处同源"守卫 ✓。

    Args:
        candidates: 已排序的候选（= `rank_pool` 的输出 ✓）
        order: 排序档（`resolve_pool_order(...)` ✓）
        diag: `rank_pool` 的 `diag` 出参 ✓（取 `factors` ✓）
        holding_codes: 持仓代码集合 ✓（供 `is_holding` 双判 ✓）
    Returns:
        逐行文本 ✓（**不含**外层头/尾 ✗ —— 实盘原"清单"头尾已在此统一成回测格式 ✓）
    """
    rows = list(candidates or [])
    if not rows:
        return []
    lines = ['可买股票池详情（**按买入顺序** ✓）:']
    factors = (diag or {}).get('factors') or {}
    _hdr_h = _hdr_o = False
    for i, cand in enumerate(rows):
        stock = cand.get('stock', cand) or {}
        added_date = cand.get('added_date', 'N/A')
        method = cand.get('support_method', 'unknown')
        score = stock.get('score', 'N/A')
        try:
            support = float(cand.get('support_level', 0.0) or 0.0)
        except (TypeError, ValueError):
            support = 0.0
        support_info = (f'，支撑位={support:.2f}({method})' if support > 0
                        else '，支撑位=未计算')
        head = (f"  {i+1}. {stock.get('stock_code')} {stock.get('stock_name')}: "
                f"加入日期={added_date}，评分={score}{support_info}")
        if order != ORDER_MID_SCORE:
            lines.append(head)                       # 非 K2 档 ⇒ 平铺 ✓（与旧输出逐字一致 ✓）
            continue
        _is_h = is_holding(cand, holding_codes)
        if _is_h and not _hdr_h:
            lines.append('  ── ① 持仓股优先（加仓）✓ ──')
            _hdr_h = True
        elif not _is_h and not _hdr_o:
            lines.append('  ── ② 非持仓股（K2：距池内中位越近越优先 ✓）──')
            _hdr_o = True
        _k2 = ''
        _f = factors.get(_code_of(cand))
        if _f and _f.get('score') is not None:
            _k2 = (f"，score={_f['score']:.4f}，G={_f['g']:.3f}"
                   f"，BIAS5={_f['bias5']:.2f}，RS20={_f['rs20']:.2f}")
        elif not _is_h:
            _k2 = '，**缺数据 ⇒ 排最后** ✓（仍在池中 ✓）'
        lines.append(f'{head}{_k2}')
    return lines
