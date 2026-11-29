# -*- coding: utf-8 -*-
"""板块「**拥挤度**」：板块指数相对全A指数的超额涨幅 + **无前视**分位 ✓

★★ 用户口径 ✓（2026-10-10，原话 ✓）★★
    拥挤度(板块, T) = 板块指数 20 日涨幅 − 大盘指数 20 日涨幅     单位：百分点(pp)
    分位 = 该值在【**T 之前** 500 个交易日】里的分位(0~100%)          **无前视**
    请帮我每天计算**科创板和创业板**相对**全a**指数的拥挤度，
    在数据库持久化，并在首页展示 ✓
    ★ 用户二次口径 ✓（架构）✓："**不应该新建表，应该在 market_index_adx 上增加字段即可**" ✓
      ⇒ 本模块**就地写 4 列** ✓（`ret20` / `crowding` / `crowding_pct` / `crowding_pct_n` ✓），
        **不建任何新表** ✗（建表见 `data/DataSql.sql` ✓、老库补列见
        `utils/schema_migrations.py::migrate_market_index_adx_crowding` ✓）。

★★ 无前视（look-ahead）三条硬口径 ✗✓（本模块存在的**全部意义** ✓）★★
  ① 20 日涨幅**只用 ≤ T 的收盘** ✓：`ret20(T) = close[T] / close[T−20] − 1` ✓；
  ② 分位样本 = **T 之前**的 500 个交易日 ✓，**不含 T 自己** ✗✓（用户原话"T 之前"✓）；
  ③ 分位里每个历史点的 20 日涨幅差，**当时**也只用了它自己当时的数据 ✓
     ⇒ 整条链**严格因果** ✓ ⇒ **回测里可直接使用** ✗✓（否则就是"用未来判现在"✗）。

★ 分位定义 ✓（**平均秩** ✗✓，含并列）：
      `pct = 100 × (#{x < v} + 0.5 × #{x == v}) / n`
  为什么不用 `#{x ≤ v}/n` ✗ ⇒ 全并列时会给出 **100%** ✗（"极度拥挤"✗，纯属误导 ✓）；
  平均秩给 **50%** ✓（中性 ✓，符合直觉 ✓）。

★ 样本下限 ✓：`T 之前`不足 `PCT_MIN_SAMPLES` 天 ⇒ **分位留空（NULL）** ✗✓
  —— **不**用"能凑几天算几天"✗ 冒充满窗 ✓（`crowding_pct_n` 会如实记录实际窗口 ✓）。
  ⚠️ 窗口 ≥60 但不满 500 时**照算** ✓（早期历史也能用 ✓），`crowding_pct_n<500` 会回给前端 ✓
    ⇒ 界面可标注"（样本 n<500 ✓）"✗✓。

★ 落到哪一列 ✓（**就地写 `market_index_adx`** ✗✓，不新增采集 ✗）：
    · **三个指数**（全A `000985.CSI` ✓ / 科创50 `000688.SH` ✓ / 创业板指 `399006.SZ` ✓）
      **都写 `ret20`** ✓（拥挤度要用两份涨幅 ✓；基准行的 ret20 也是有用信息 ✓）；
    · **两个板块行**再写 `crowding` ✓ = `ret20(板块) − ret20(全A)` ✓
      + `crowding_pct` ✓ + `crowding_pct_n` ✓；
    · **基准行（全A）的 `crowding` 恒为 NULL** ✓ —— 自己跟自己比无意义 ✓（**不写 0** ✗，
      否则会被误读成"拥挤度=0 pp"✗）。
"""
import logging
from typing import Dict, List, Optional, Sequence, Tuple

logger = logging.getLogger(__name__)

#: 20 日涨幅窗口 ✓（用户口径 ✓）
RET_WINDOW = 20
#: 分位窗口：**T 之前** 500 个交易日 ✓（用户口径 ✓）
PCT_WINDOW = 500
#: 分位样本下限 ✓（不足 ⇒ 留空 ✓；见模块头"样本下限"✓）
PCT_MIN_SAMPLES = 60

#: ★★【2026-10-10 用户要求 ✓】日更「**缺口自愈**」默认回溯天数 ✗→✓（**方案 A** ✓）
#:   用户原话 ✓（本轮选择）："**A**" ✓
#:     （= 日更跑完后，顺带补齐"最近 N 天内**仍为空**"的那些行 ✓）。
#:   为什么必须有 ✗✓：日更只写**当天** ✓（与 ADX 同契约 ✓）⇒ 某天【第13步】
#:     失败 / 整轮中断 / 当时指数数据未就绪 ✗ ⇒ 那一行会**一直空着** ✗ ——
#:     而闸门遇空值只会"**缺数据 ⇒ 不放行**" ✓ ⇒ 表现为
#:     "**某几天板块回退莫名不放行**"✗（静默 ✗，最难查 ✗）。
#:   口径 ✓：`30` 个**交易日** ✓（按板块自己的交易日历 ✓）；`≤0` ⇒ **关闭自愈** ✗✓。
#:   可配 ✓：键 `crowding_heal_lookback_days` ✓（见 `resolve_heal_lookback_days` ✓）。
DEFAULT_HEAL_LOOKBACK_DAYS = 30

#: 板块清单 ✓（`sector_code` → 中文名 ✓）；指数代码**读配置** ✓（见 `board_index_code` ✓）
SECTORS: Tuple[Tuple[str, str], ...] = (('star', '科创板'), ('chinext', '创业板'))

#: 档位阈值 ✓（按**分位**分档 ✓；仅用于展示 ✓，不影响计算 ✓）
LEVELS: Tuple[Tuple[float, str], ...] = (
    (90.0, '拥挤'), (70.0, '偏拥挤'), (30.0, '中性'), (10.0, '偏冷'), (0.0, '冷清'),
)


# ============================================================================
# 配置解析 ✓（**读同一份配置** ✗✓ —— 与 ADX / 板块回退同源 ✓）
# ============================================================================

def base_index_code(config: Optional[Dict] = None) -> str:
    """「大盘」= **全A** 指数代码 ✓（走 `resolve_index_adx_code()` ✓，缺省 `000985.CSI` ✓）"""
    try:
        from trading.index_adx_filter import resolve_index_adx_code
        return str(resolve_index_adx_code(config) or '000985.CSI').strip()
    except Exception as e:
        logger.warning(f'解析大盘指数失败（回退 000985.CSI ✓）: {e}')
        return '000985.CSI'


def board_index_code(sector_code: str, config: Optional[Dict] = None) -> str:
    """板块指数代码 ✓（走 `resolve_board_index_code()` ✓ ⇒ 与「板块回退」**同一份配置** ✓）"""
    try:
        from trading.index_adx_filter import resolve_board_index_code
        return str(resolve_board_index_code(sector_code, config) or '').strip()
    except Exception as e:
        logger.warning(f'解析板块指数失败（{sector_code} ✓）: {e}')
        return ''


def daily_codes(config: Optional[Dict] = None) -> List[str]:
    """本指标涉及的指数清单 ✓（**去重保序** ✓：全A → 科创板 → 创业板 ✓）"""
    out, seen = [], set()
    for code in [base_index_code(config)] + [board_index_code(s, config)
                                             for s, _n in SECTORS]:
        if code and code not in seen:
            seen.add(code)
            out.append(code)
    return out


def resolve_heal_lookback_days(config: Optional[Dict] = None) -> int:
    """自愈回溯天数 ✓（键 `crowding_heal_lookback_days` ✓；缺省 `30` ✓；`≤0` ⇒ 关闭 ✓）

    ⚠️ **非法值回退默认** ✗✓（**不抛** ✓）：配置属运维项 ✓，写错不该让日更炸 ✗。
    """
    raw = config.get('crowding_heal_lookback_days') if isinstance(config, dict) else None
    if raw is None:
        return DEFAULT_HEAL_LOOKBACK_DAYS
    try:
        return int(float(raw))
    except (TypeError, ValueError):
        logger.warning('自愈回溯天数非法 ✗（%r ✓）⇒ 回退默认 %d ✓',
                       raw, DEFAULT_HEAL_LOOKBACK_DAYS)
        return DEFAULT_HEAL_LOOKBACK_DAYS


# ============================================================================
# 纯函数 ✓（**可单测** ✓，不碰库 ✓ —— 无前视的守卫全在这里 ✓）
# ============================================================================

def ret_pct(closes: Sequence[float], i: int, window: int = RET_WINDOW
            ) -> Optional[float]:
    """第 `i` 天的 **window 日涨幅（%）** ✓ —— 只用 `≤ i` 的数据 ✓（**无前视** ✓）

    `ret = (close[i] / close[i−window] − 1) × 100` ✓
    越界 / 非法 / 前值 ≤ 0 ⇒ `None` ✓（**不猜** ✗）
    """
    if i < window or i >= len(closes):
        return None
    cur, prev = closes[i], closes[i - window]
    try:
        cur, prev = float(cur), float(prev)
    except (TypeError, ValueError):
        return None
    if prev <= 0 or cur <= 0:
        return None
    return (cur / prev - 1.0) * 100.0


def ret20_series(dates: Sequence[str], closes: Sequence[float]
                 ) -> Dict[str, float]:
    """逐日 `ret20`（%）✓ —— 缺值的日子**不出现**在结果里 ✓（**不留半个数** ✗）"""
    out: Dict[str, float] = {}
    for i, d in enumerate(dates or ()):
        v = ret_pct(closes, i)
        if v is not None:
            out[str(d)] = round(float(v), 4)
    return out


def percentile_rank(value: Optional[float],
                    history: Sequence[Optional[float]]) -> Optional[float]:
    """**平均秩分位** ✓（0~100 ✓，含并列 ✓；`history` 里的 `None` 自动剔除 ✓）

    见模块头"分位定义"✓。样本不足 / 值缺失 ⇒ `None` ✓（**不留半个数** ✗）。
    """
    if value is None:
        return None
    try:
        v = float(value)
    except (TypeError, ValueError):
        return None
    xs = []
    for x in history or ():
        if x is None:
            continue
        try:
            xs.append(float(x))
        except (TypeError, ValueError):
            continue
    n = len(xs)
    if n < PCT_MIN_SAMPLES:
        return None
    lt = sum(1 for x in xs if x < v)
    eq = sum(1 for x in xs if x == v)
    return 100.0 * (lt + 0.5 * eq) / n


def crowding_level(pct: Optional[float]) -> str:
    """分位 → 档位文案 ✓（仅展示 ✓）"""
    if pct is None:
        return '样本不足'
    try:
        p = float(pct)
    except (TypeError, ValueError):
        return '样本不足'
    for thr, name in LEVELS:
        if p >= thr:
            return name
    return '冷清'


def crowding_series(board_dates: Sequence[str], board_closes: Sequence[float],
                    base_dates: Sequence[str], base_closes: Sequence[float]
                    ) -> List[Dict]:
    """**纯计算** ✓：按**共同交易日**对齐后，逐日算出拥挤度 + 分位 ✓（**不碰库** ✓）

    对齐口径 ✓：以**板块指数的交易日序列**为基准 ✓，全A 缺该日 ⇒ 该日**不算** ✓
      （宁可少几天 ✓，也不"用邻近日期凑"✗ —— 那会引入错位 ✓）。

    Returns:
        `[{trade_date, ret20_board, ret20_base, crowding, crowding_pct,
           crowding_pct_n}, …]` ✓ —— **按日期升序** ✓；前值缺失的日子**不出现** ✓
          （分位缺失则 `crowding_pct=None` ✓，但仍保留该行 ✓）。
    """
    base_map = {str(d): c for d, c in zip(base_dates or (), base_closes or ())}
    seq: List[Tuple[str, float, float]] = []
    for d, c in zip(board_dates or (), board_closes or ()):
        if str(d) in base_map:
            seq.append((str(d), c, base_map[str(d)]))
    b_closes = [x[1] for x in seq]
    a_closes = [x[2] for x in seq]

    # ① 先算**逐日**拥挤度（只用 ≤ 当日的数据 ✓）
    crowds: List[Optional[float]] = []
    rets_b: List[Optional[float]] = []
    rets_a: List[Optional[float]] = []
    for i in range(len(seq)):
        rb = ret_pct(b_closes, i)
        ra = ret_pct(a_closes, i)
        rets_b.append(rb)
        rets_a.append(ra)
        crowds.append(None if (rb is None or ra is None) else (rb - ra))

    # ② 再算分位：★ 样本 = **i 之前**的 500 个（**不含 i 自己** ✗✓ ⇒ 无前视 ✓）
    rows: List[Dict] = []
    for i, (d, _cb, _ca) in enumerate(seq):
        v = crowds[i]
        if v is None:
            continue
        lo = max(0, i - PCT_WINDOW)
        hist = [x for x in crowds[lo:i] if x is not None]   # ★ 不含 i ✓
        pct = percentile_rank(v, hist)
        rows.append({
            'trade_date': d,
            'ret20_board': round(float(rets_b[i]), 4),
            'ret20_base': round(float(rets_a[i]), 4),
            'crowding': round(float(v), 4),
            'crowding_pct': None if pct is None else round(float(pct), 2),
            'crowding_pct_n': len(hist),
        })
    return rows


# ============================================================================
# 数据读取 ✓（**只读** `market_index_adx` ✓ —— 不新增采集 ✗✓）
# ============================================================================

def close_series(index_code: str, end_date: Optional[str] = None
                 ) -> Tuple[List[str], List[float]]:
    """取某指数的**收盘序列** ✓（升序 ✓；来自 `market_index_adx` ✓）

    ⚠️ 必须**显式传 `index_code`** ✗✓ —— 该表多指数，不传会"跨指数取任意行"✗
      （2026-10-05 首页 ADX 卡正是这样出过"数字与文案不符"✗✓）。
    """
    from trading.market_index_adx_dao import MarketIndexADXDAO
    try:
        rows = MarketIndexADXDAO().query_range('00000000', str(end_date or '99999999'),
                                               str(index_code)) or []
    except Exception as e:
        logger.warning(f'读取指数收盘序列失败（{index_code} ✓）: {e}')
        return [], []
    dates, closes = [], []
    for r in rows:
        c = r.get('close')
        if c is None:
            continue
        try:
            closes.append(float(c))
        except (TypeError, ValueError):
            continue
        dates.append(str(r.get('trade_date')))
    return dates, closes


# ============================================================================
# 落库入口 ✓（形态对齐 `update_all_index_adx()` ✓ ⇒ 调用方/日志/单测都能照抄 ✓）
# ============================================================================

def update_all_sector_crowding(trade_date: Optional[str] = None,
                               config: Optional[Dict] = None) -> Dict:
    """**逐指数写 `ret20` ✓ + 逐板块写拥挤度/分位 ✓**（**就地写 `market_index_adx`** ✗✓）

    - `trade_date=None` ⇒ **整段历史**都算并写 ✓（**回填** ✓；`UPDATE` ⇒ 可反复重跑 ✓）；
    - `trade_date='YYYYMMDD'` ⇒ **只写该日** ✓（日更用 ✓）；该日算不出 ⇒ `skipped` ✓
      （非交易日 / 【第12步】还没落库 ✓ —— **不是错误** ✗✓，与 ADX 同口径 ✓）。

    ⚠️ **顺序** ✗✓：本函数依赖 `close` ✓ ⇒ 必须**排在日更【第12步】之后** ✓
      （否则当天这行还不存在 ⇒ 算不出 ✓，此时记"跳过"✓，不报错 ✓）。
    ⚠️ **只写自己的 4 列** ✗✓（`MarketIndexADXDAO.update_crowding()` ✓）⇒
      **绝不动** `adx` / `close` 等列 ✓ ⇒ 与【第12步】互补覆盖 ✓。

    Returns:
        `{'trade_date','sectors','indices','saved':[...],'skipped':[...],'failed':{},
           'rows_written':int}` ✓
        ★ 日更路径（`trade_date` 非空 ✓）**另有** `'heal'` ✓ = 缺口自愈结果 ✓
          （见 `heal_missing_sector_crowding()` ✓；全历史回填时**不出现** ✓）。
    """
    want = None if trade_date is None else str(trade_date)
    codes = daily_codes(config)
    out = {'trade_date': str(trade_date or '(全历史)'),
           'sectors': [s for s, _n in SECTORS], 'indices': codes,
           'saved': [], 'skipped': [], 'failed': {}, 'rows_written': 0}

    from trading.market_index_adx_dao import MarketIndexADXDAO
    dao = MarketIndexADXDAO()

    # ---------- ① 逐指数取序列 + 算 ret20（**只写自己的 ret20 列** ✓）----------
    series: Dict[str, Tuple[List[str], List[float]]] = {}
    ret20_map: Dict[str, Dict[str, float]] = {}
    for code in codes:
        d, c = close_series(code, want)
        series[code] = (d, c)
        ret20_map[code] = ret20_series(d, c)

    base = base_index_code(config)

    def _dates_to_write(dates: Sequence[str]) -> List[str]:
        return [d for d in dates if (want is None or str(d) == want)]

    for code in codes:
        d, _c = series[code]
        for dt in _dates_to_write(d):
            try:
                if code == base:
                    # ★ 基准行：ret20 照写 ✓，crowding 恒 **NULL** ✓（自己跟自己比无意义 ✗）
                    ok = dao.update_crowding(dt, code,
                                             ret20=ret20_map[code].get(dt),
                                             crowding=None, crowding_pct=None,
                                             crowding_pct_n=None)
                else:
                    # 板块行：① 先只落 `ret20` ✓（拥挤度三列**此刻显式置空** ✓，
                    #   ② 立即补齐 ✓）—— 为何要两步 ✗✓：`update_crowding()` 是
                    #   "**四列整写**"✓（不然基准行的 NULL 写不进去 ✓），
                    #   而拥挤度必须等①的 ret20 **都就绪**才算得出 ✓。
                    #   ⚠️ 两步都幂等 ✓ ⇒ 中途失败只会"**暂时为空**"✗，重跑即修 ✓。
                    ok = dao.update_crowding(dt, code,
                                             ret20=ret20_map[code].get(dt),
                                             crowding=None, crowding_pct=None,
                                             crowding_pct_n=None)
                if ok:
                    out['rows_written'] += 1
            except Exception as e:                    # 派生列 ⇒ 单点失败不抛 ✓
                out['failed'][f'{code}@{dt}'] = str(e)

    # ---------- ② 逐板块算拥挤度 + 分位（**同一行再补 3 列** ✓）----------
    for sector_code, sector_name in SECTORS:
        try:
            idx = board_index_code(sector_code, config)
            if not idx or idx not in series:
                out['failed'][sector_code] = f'板块指数不可用（{sector_code} ✓）'
                continue
            b_dates, b_closes = series[idx]
            a_dates, a_closes = series.get(base, ([], []))
            if not b_dates or not a_dates:
                out['skipped'].append(sector_code)
                continue
            rows = crowding_series(b_dates, b_closes, a_dates, a_closes)
            rows = [r for r in rows if (want is None or r['trade_date'] == want)]
            if not rows:
                out['skipped'].append(sector_code)
                continue
            for r in rows:
                dao.update_crowding(
                    r['trade_date'], idx,
                    ret20=r['ret20_board'],                   # ★ 与①一致 ✓（同一值 ✓）
                    crowding=r['crowding'],
                    crowding_pct=r['crowding_pct'],
                    crowding_pct_n=r['crowding_pct_n'])
            out['saved'].append(sector_code)
        except Exception as e:                        # ★ 单板块失败 ⇒ 不影响其它 ✓
            out['failed'][sector_code] = str(e)
            logger.warning(f'板块拥挤度计算失败（{sector_code} ✓）: {e}')

    # ---------- ③ 日更专属「**缺口自愈**」✓（★★ 2026-10-10 用户要求 ✓ 方案 A ✓）----------
    #   用户原话 ✓："**A**" ✓ ⇒ 顺带补齐最近 N 天内"**行在、列空**"的拥挤度 ✓。
    #   ⚠️ 只在**日更**（`want is not None` ✓）时做 ✗✓：全历史回填（`want is None` ✓）
    #     本就把每天都写全 ✓ ⇒ 自愈纯属空转 ✗ ⇒ 省掉 ✓。
    #   ⚠️ 本块**自带** try/except ✓，且 `heal_missing_sector_crowding()` 内部整体兜底 ✓
    #     ⇒ 自愈出问题**绝不**让"当天写数"这一步失败 ✗✓（主流程优先 ✓）。
    if want is not None:
        try:
            out['heal'] = heal_missing_sector_crowding(config=config)
        except Exception as e:
            out['heal'] = {'lookback': resolve_heal_lookback_days(config),
                           'scanned': 0, 'healed': [], 'rows_written': 0,
                           'skipped': [f'自愈异常 ✗({e})'], 'failed': {}}
            logger.warning(f'拥挤度自愈异常（不影响当天写数 ✓）: {e}')
    return out


def heal_missing_sector_crowding(lookback_days: Optional[int] = None,
                                 config: Optional[Dict] = None) -> Dict:
    """★★【2026-10-10 用户要求 ✓】日更「**缺口自愈**」✗→✓（**方案 A** ✓）★★

    用户原话 ✓（本轮选择）："**A**" ✓ —— 日更跑完后顺带补齐"最近 N 天内
      **拥挤度仍为空**"的那些行 ✓。

    ★ 四条硬口径 ✓（全部写死在这里 ✓，测试逐条锁 ✓）：
      ① **只补空值** ✗✓：`crowding` 已有值 ⇒ **绝不覆写** ✗
         （运维/回填过的行不会被改 ✓）；
      ② **不新增行** ✗✓：该日表里**没有行** ⇒ 跳过 ✓ ——
         补整行是【第12步】ADX 的职责 ✓，本函数只补**自己那 3 列** ✓
         ⇒ 不会造出"**有拥挤度、没有 ADX**"✗的半行 ✓；
      ③ **只补"本来算得出"的** ✗✓：重算为空（前值缺失 / 样本 < 60 ✓）⇒ 跳过 ✓
         ⇒ **幂等** ✓（第二遍必然 0 行 ✓，不会天天去"修"一个本就不算缺口的地方 ✗）；
      ④ **无前视** ✓：重算走 `crowding_series()` ✓（与判定**同一批纯函数** ✓）
         ⇒ 自愈出来的值与"当天就写好"的值**逐字段相等** ✓
         （该性质已有独立守卫 ✓：`TestNoLookahead` ✓）。

    ⚠️ **不覆盖的情况** ✗✓（如实说明 ✓）：某天**整行都不在**（跨多天更新 ✓ ——
      第12步 ADX 同样只写当天 ✓）⇒ 本函数**不动** ✗ ⇒ 那几天闸门会沿用
      **更早一行**的判定 ✓（= 既有 ADX 语义 ✓，不是本函数引入的 ✓）。

    Returns:
        `{'lookback','scanned','healed':[...],'rows_written','skipped':[...],'failed':{}}` ✓
        （**绝不抛** ✗✓ —— 日更在它的热路径上 ✓）。
    """
    n = int(lookback_days) if lookback_days is not None \
        else resolve_heal_lookback_days(config)
    out: Dict = {'lookback': n, 'scanned': 0, 'healed': [], 'rows_written': 0,
                 'skipped': [], 'failed': {}}
    if n <= 0:
        out['skipped'].append('自愈已关闭 ✗（回溯天数 ≤ 0 ✓）')
        return out
    try:
        from trading.market_index_adx_dao import MarketIndexADXDAO
        dao = MarketIndexADXDAO()
        base = base_index_code(config)
        # ★ 取**全量**序列 ✓（分位要 500 日历史 ✓，与日更/判定同一函数 ✓ ⇒ 同源 ✓）
        series = {code: close_series(code) for code in daily_codes(config)}
        a_dates, a_closes = series.get(base, ([], []))
        if not a_dates:
            out['skipped'].append('基准（全A）收盘序列为空 ⇒ 无法重算 ✗')
            return out
        for sector_code, sector_name in SECTORS:
            try:
                idx = board_index_code(sector_code, config)
                if not idx or idx not in series:
                    out['failed'][sector_code] = f'板块指数不可用（{sector_code} ✓）'
                    continue
                b_dates, b_closes = series[idx]
                if not b_dates:
                    out['skipped'].append(f'{sector_name}：无收盘序列 ✓')
                    continue
                expect = {r['trade_date']: r for r in
                          crowding_series(b_dates, b_closes, a_dates, a_closes)}
                window = list(b_dates)[-n:]                      # ★ 近 N 个交易日 ✓
                if not window:
                    continue
                stored = {str(r.get('trade_date')): r for r in (dao.query_range(
                    window[0], window[-1], idx) or [])}
                for d in window:
                    cur = stored.get(d)
                    if cur is None:                              # ② 不新增行 ✓
                        continue
                    out['scanned'] += 1
                    if cur.get('crowding') is not None:          # ① 绝不覆写 ✓
                        continue
                    e = expect.get(d)
                    if not e:                                    # ③ 本来就算不出 ✓
                        continue
                    if dao.update_crowding(d, idx,
                                           ret20=e['ret20_board'],
                                           crowding=e['crowding'],
                                           crowding_pct=e['crowding_pct'],
                                           crowding_pct_n=e['crowding_pct_n']):
                        out['rows_written'] += 1
                        out['healed'].append(f'{sector_name}@{d}')
            except Exception as e:                               # ★ 单板块失败 ⇒ 不影响其它 ✓
                out['failed'][sector_code] = str(e)
                logger.warning(f'拥挤度自愈失败（{sector_code} ✓）: {e}')
    except Exception as e:                                       # ★ 整体兜底：绝不抛 ✗✓
        out['skipped'].append(f'自愈整体跳过 ✗({e})')
        logger.warning(f'拥挤度自愈整体失败（不影响主流程 ✓）: {e}')
    return out


def crowding_pct_on(sector_code: str, trade_date: str,
                    config: Optional[Dict] = None) -> Dict:
    """查**指定交易日那一行**的拥挤度分位 ✓（**只查该日** ✗✓ —— 不回退、不看未来 ✓）

    ★ 用途 ✗✓：供**板块回退闸门**判定「拥挤度 < 上限」✓
      （`trading/index_adx_filter.board_release_cap` ✓）—— 那里传进来的
      `trade_date` 就是 **`_state_at` 判档用的那一根**（`state_date` ✓）
      ⇒ 与 ADX / MA / DI **同一根铁律** ✗✓（不会"档位按 T-1、拥挤度按别的天"✗）。

    ⚠️ **只查该日** ✗✓（**刻意不"向前找最近一行"** ✗）：`state_date` 本身已是
      "有数据的最后一个交易日"✓（由 `_index_of` 定 ✓）⇒ 正常必有该行 ✓；
      若查不到 ⇒ 如实报错 ✓（说明**没回填 / 表未加列**✗）⇒ 调用方**保守不放行** ✓，
      **绝不**悄悄用邻近日期顶替 ✗（那是另一条口径 ✗）。

    Returns:
        `{'sector_code','index_code','trade_date','crowding','crowding_pct',
           'crowding_pct_n','error'}` ✓；`crowding_pct=None` ⇒ 样本不足 / 该列未回填 ✓
    """
    out = {'sector_code': sector_code, 'index_code': '', 'trade_date': str(trade_date),
           'crowding': None, 'crowding_pct': None, 'crowding_pct_n': None,
           'error': ''}
    try:
        idx = board_index_code(sector_code, config)
        out['index_code'] = idx
        if not idx:
            out['error'] = f'板块指数代码不可得（{sector_code} ✓）'
            return out
        if not trade_date:
            out['error'] = '判定价为空 ✗'
            return out
        from trading.market_index_adx_dao import MarketIndexADXDAO
        row = MarketIndexADXDAO().query_by_date(str(trade_date), idx)
        if not row:
            out['error'] = (f'`market_index_adx` 无该日行 ✗（{idx} @ {trade_date} ✓）'
                            f'⇒ 未回填 / 未加列 ✓')
            return out
        out['crowding'] = row.get('crowding')
        out['crowding_pct'] = row.get('crowding_pct')
        out['crowding_pct_n'] = row.get('crowding_pct_n')
        return out
    except Exception as e:                            # 闸门热路径 ⇒ 绝不抛 ✗✓
        out['error'] = f'拥挤度读取失败 ✗({e})'
        logger.warning('读取板块拥挤度失败（%s @ %s ✓）: %s', sector_code, trade_date, e)
        return out


def get_latest() -> List[Dict]:
    """**各板块最新一行** ✓（含档位 ✓）—— 供首页/接口 ✓（取不到 ⇒ 空列表 ✓，绝不抛 ✗）"""
    from trading.market_index_adx_dao import MarketIndexADXDAO
    out: List[Dict] = []
    for sector_code, sector_name in SECTORS:
        try:
            idx = board_index_code(sector_code)
            if not idx:
                continue
            row = MarketIndexADXDAO().get_latest(idx)
        except Exception as e:
            logger.warning(f'读取板块拥挤度失败（{sector_code} ✓）: {e}')
            row = None
        if not row:
            continue
        row['sector_code'] = sector_code
        row['sector_name'] = sector_name
        row['level'] = crowding_level(row.get('crowding_pct'))
        out.append(row)
    return out
