# -*- coding: utf-8 -*-
"""
全A指数 ADX 计算模块

用途：在每日数据更新时（与"当日温度"同批次）计算全A指数（中证全指 000985.CSI）的 ADX，
      用于刻画市场趋势强度，结果落库备查。

判读口径：
  ADX < 20   无趋势（震荡市）
  20 ~ 25    趋势萌芽
  25 ~ 50    趋势明确
  >= 50      强趋势
  方向由 +DI / -DI 决定：+DI > -DI 多头方向，+DI < -DI 空头方向。

数据源：Tushare index_daily（与 IndexDataFetcher / MarketTemperature 同一通道）
存储：DB 表 market_index_adx（独立表，不写入 market_temperature）
配置：config/risk_config.yaml 的 market_index_adx 段（index_code / period）
"""
import logging
from datetime import datetime, timedelta
from typing import Dict, Optional

import pandas as pd

from utils.technical import ADX

logger = logging.getLogger(__name__)


class DataNotAvailableError(Exception):
    """指数数据不可用（非交易日或接口无数据）"""
    pass


class MarketIndexADX:
    """全A指数 ADX 计算器"""

    DEFAULT_INDEX_CODE = '000985.CSI'     # 中证全指：覆盖沪深全部A股，最接近"全A"口径
    DEFAULT_PERIOD = 14                   # Wilder 标准周期
    WARMUP_CALENDAR_DAYS = 400            # 预热窗口（自然日）：Wilder 平滑约需 2×period 根K线，多取避免截断

    # 趋势强度分档（阈值由高到低匹配）
    STRENGTH_LEVELS = [
        (50.0, '强趋势'),
        (25.0, '趋势明确'),
        (20.0, '趋势萌芽'),
        (0.0, '无趋势(震荡)'),
    ]

    def __init__(self, tushare_pro=None, index_code: str = None, period: int = None):
        """
        Args:
            tushare_pro: Tushare Pro 实例（预留，当前复用 IndexDataFetcher 取数）
            index_code: 指数代码，默认取配置，再取 000985.CSI
            period: ADX 周期，默认取配置，再取 14
        """
        self.tushare_pro = tushare_pro
        cfg = self._load_config()
        self.index_code = index_code or cfg.get('index_code') or self.DEFAULT_INDEX_CODE
        self.period = int(period or cfg.get('period') or self.DEFAULT_PERIOD)

    @staticmethod
    def _load_config() -> Dict:
        """从 config/risk_config.yaml 读取 market_index_adx 段"""
        try:
            from utils.risk_config_loader import RiskConfigLoader
            config = RiskConfigLoader().load_config() or {}
            return config.get('market_index_adx', {}) or {}
        except Exception as e:
            logger.warning(f"加载指数ADX配置失败，使用默认值: {e}")
            return {}

    def _fetch_index_df(self, trade_date: str, use_cache: bool) -> Optional[pd.DataFrame]:
        """获取指数日线（截至 trade_date，含预热窗口）"""
        return self._fetch_index_df_between(trade_date, trade_date, use_cache)

    def _fetch_index_df_between(self, start_date: str, end_date: str,
                                use_cache: bool) -> Optional[pd.DataFrame]:
        """获取指数日线 `[start_date - 预热, end_date]`（**区间口径** ✓）

        ★ 2026-11-20 新增 ✓：区间补洞时**只取一次数** ✓（否则跨 N 天就要取 N 次 ✗）。
        ★ 预热窗口仍按 `start_date` 往前推 `WARMUP_CALENDAR_DAYS` ✓ ⇒ 区间内**每一天**
          都至少有 ~2 倍周期以上的历史 ✓ ⇒ 与逐日 `calculate()` 的口径**一致** ✓
          （Wilder 平滑按 13/14 收敛 ✓，270 根预热后差异 < 1e-10，四舍五入到 2 位后相同 ✓）。
        """
        from utils.index_data_fetcher import IndexDataFetcher

        start_date = str(start_date).replace('-', '')[:8]
        end_date = str(end_date).replace('-', '')[:8]
        fetch_start = (datetime.strptime(start_date, '%Y%m%d')
                       - timedelta(days=self.WARMUP_CALENDAR_DAYS)).strftime('%Y%m%d')

        fetcher = IndexDataFetcher(ts_code=self.index_code)
        return fetcher.fetch_index_data(start_date=fetch_start, end_date=end_date,
                                        use_cache=use_cache)

    @classmethod
    def _strength(cls, adx_value: float) -> str:
        """ADX 值 → 趋势强度文本"""
        for threshold, label in cls.STRENGTH_LEVELS:
            if adx_value >= threshold:
                return label
        return '无趋势(震荡)'

    @staticmethod
    def _direction(plus_di: float, minus_di: float) -> str:
        if plus_di > minus_di:
            return '多头'
        if plus_di < minus_di:
            return '空头'
        return '缠绕'

    def _build_row(self, df: pd.DataFrame, indicators: pd.DataFrame, i: int) -> Dict:
        """把「第 i 根」拼成落库字典 ✓（**单日 / 区间共用** ✗✓ ⇒ 口径不可能漂移 ✗）

        ★ 2026-11-20 抽出 ✓：原先映射逻辑只写在 `calculate()` 里 ✗ ⇒ 若要按区间算，
          只能复制一份 ✗（两处口径迟早分叉 ✗）⇒ 现在 `calculate()` 与 `calculate_range()`
          **只调本函数** ✓。
        """
        last = indicators.iloc[i]
        adx_value = float(last['adx']) if pd.notna(last['adx']) else 0.0
        plus_di = float(last['plus_di']) if pd.notna(last['plus_di']) else 0.0
        minus_di = float(last['minus_di']) if pd.notna(last['minus_di']) else 0.0

        adx_prev = 0.0
        if i > 0:
            prev = indicators.iloc[i - 1]
            adx_prev = float(prev['adx']) if pd.notna(prev['adx']) else 0.0

        data_points = i + 1
        return {
            'trade_date': df['date'].iloc[i].strftime('%Y%m%d'),
            'index_code': self.index_code,
            'period': self.period,
            'adx': round(adx_value, 2),
            'plus_di': round(plus_di, 2),
            'minus_di': round(minus_di, 2),
            'adx_prev': round(adx_prev, 2),
            'adx_change': round(adx_value - adx_prev, 2),
            'trend_strength': self._strength(adx_value),
            'trend_direction': self._direction(plus_di, minus_di),
            'close': round(float(df['close'].iloc[i]), 2),
            'data_points': data_points,
            'has_enough_data': 1 if data_points >= self.period * 2 else 0,
        }

    def calculate(self, trade_date: str, use_cache: bool = False) -> Dict:
        """
        计算指定交易日的全A指数 ADX

        Args:
            trade_date: 交易日期，YYYYMMDD 或 YYYY-MM-DD
            use_cache: 是否使用指数数据缓存（数据更新时应为 False）

        Returns:
            dict: 含 trade_date / index_code / period / adx / plus_di / minus_di /
                  adx_prev / adx_change / trend_strength / trend_direction /
                  close / data_points / has_enough_data

        Raises:
            DataNotAvailableError: 当日无指数数据（非交易日或接口无数据）
        """
        if not trade_date:
            raise ValueError('trade_date is required')

        trade_date = trade_date.replace('-', '')

        df = self._fetch_index_df(trade_date, use_cache)
        if df is None or df.empty:
            raise DataNotAvailableError(f"指数数据为空: {self.index_code} {trade_date}")

        # 只使用截至 trade_date 的数据，杜绝前视偏差
        df['date'] = pd.to_datetime(df['date'])
        df = df[df['date'] <= pd.to_datetime(trade_date)].copy()
        if df.empty:
            raise DataNotAvailableError(f"当日无指数数据: {self.index_code} {trade_date}")

        df = df.sort_values('date').reset_index(drop=True)
        if df['date'].iloc[-1].strftime('%Y%m%d') != trade_date:
            raise DataNotAvailableError(
                f"指数最新日期为 {df['date'].iloc[-1].strftime('%Y%m%d')}，"
                f"与请求日期 {trade_date} 不符（可能非交易日）")

        indicators = ADX(df, self.period)
        return self._build_row(df, indicators, len(df) - 1)

    def calculate_range(self, start_date: str, end_date: str,
                        use_cache: bool = False) -> list:
        """★ 2026-11-20 新增 ✓：**一次取数，算出区间内每一天的 ADX** ✓（补洞专用 ✓）

        为什么必须补 ✗✓（用户实测 ✓）：日更第 12 步原先**只算 `target_date` 一天** ✗，
          但 K 线更新窗口可能是**多天**（停机 / 连假 / 手动重跑 ✓）⇒ `market_index_adx`
          出现**断洞** ✗ ⇒ 下游状态机（`dir` 两日同向 / `ADX>25` 连击天数 / 回退 3 日递增 ✓）
          **在断点处重新起算** ✗ ⇒ 档位判定静默偏差 ✗（正是用户报的"adx 中断"✓）。

        口径 ✓（与 `calculate()` **逐字同源** ✗✓）：
          · 取数：`[start_date - 预热, end_date]` **一次** ✓；
          · 计算：**同一个** `ADX(df, period)` ✓ 整段算一遍 ✓；
          · 映射：**同一个** `_build_row()` ✓（`adx/plus_di/minus_di/adx_prev/adx_change/
            trend_*/close/data_points/has_enough_data` 全同 ✓）；
          · 只输出 **`start_date ≤ 日期 ≤ end_date`** 的真实交易日 ✓ ⇒ **绝不凭空造日期** ✗✓
            （非交易日天然不在 df 里 ✓）。

        Args:
            start_date / end_date: YYYYMMDD 或 YYYY-MM-DD ✓
            use_cache: 是否用指数数据缓存（日更时应为 False ✓）

        Returns:
            list[dict] ✓ —— **升序** ✓；区间内无任何数据 ⇒ `[]` ✓（调用方按"跳过"处理 ✓）
        """
        if not start_date or not end_date:
            raise ValueError('start_date and end_date are required')
        start_date = str(start_date).replace('-', '')[:8]
        end_date = str(end_date).replace('-', '')[:8]
        if start_date > end_date:
            start_date, end_date = end_date, start_date

        df = self._fetch_index_df_between(start_date, end_date, use_cache)
        if df is None or df.empty:
            raise DataNotAvailableError(
                f"指数数据为空: {self.index_code} {start_date}~{end_date}")

        df['date'] = pd.to_datetime(df['date'])
        df = df[df['date'] <= pd.to_datetime(end_date)].copy()
        if df.empty:
            raise DataNotAvailableError(
                f"区间无指数数据: {self.index_code} {start_date}~{end_date}")
        df = df.sort_values('date').reset_index(drop=True)

        indicators = ADX(df, self.period)
        lo = pd.to_datetime(start_date)
        out = []
        for i in range(len(df)):
            if df['date'].iloc[i] < lo:
                continue                       # 预热段 ⇒ 只喂状态机，不落库 ✓
            out.append(self._build_row(df, indicators, i))
        return out


# ---------------------------------------------------------------------------
# ★★【2026-10-05 用户要求 ✓】**每日更新要算多个大盘 ADX**（不止全A）★★
#   用户原话 ✓："**自动更新需要计算三个大盘 adx**" ✓
#
#   为什么必须改 ✗✓（实测 ✓）：每日更新原先调 `MarketIndexADX()` —— 它只算**配置里那一个**
#     指数 ✗ ⇒ 2026-10-05 新入库的 **创业板指（`399006.SZ`）** / **科创50（`000688.SH`）**
#     **不随日更新** ✗ ⇒ 它们的最后一天**停在回填那天** ✗ ⇒ **板块回退**逐日读到的都是
#     **陈旧状态** ✗✓（`_state_at` 取"≤ 信号日的最后一行"✓ ⇒ **静默沿用旧档位** ✗，
#     这种"数据不动了但没人报错"✗ 正是最难查的一类 ✗）。
#   ⚠️ 即使 `index_cap_board_fallback=false` 也**照算** ✗✓（开关随时可能打开 ✓；
#     停更后再开 = 直接拿陈旧数据 ✗；代价仅 **3 行/天** ✓，可忽略 ✓）。
#   ⚠️ 口径 ✓：仍走**同一个** `MarketIndexADX` ✓（`calculate()` 单日 ✓ /
#     `calculate_range()` 区间 ✓，两者共用 `ADX()` + `_build_row()` ⇒ **不另写计算** ✗✓）。
#
#   ★★ 2026-11-20 用户要求 ✓：**必须连续补到最新** ✗→✓ ★★
#     用户原话 ✓：“计算 adx 时，只计算了一天，但实际上更新数据是更新了多天，导致 adx 中断，
#     请将 adx 计算保证连续更新到最新的日期。” ✓
#     ⇒ 原先只算 `trade_date` 一天 ✗（而 K 线窗口可能是多天 ✗）⇒ 表里断洞 ✗ ⇒ 下游状态机
#     （`dir` 两日同向 / `ADX>25` 连击 / 规则2 `ADX<18` 连击 / 回退 3 日递增 ✓）**在断点处重起算** ✗。
#     ⇒ 现由 `update_all_index_adx()` 从**库里最后一天之后**算到 `trade_date` ✓（一次取数 ✓
#     + 整段算 ADX ✓），窗口内漏算的日子**一并自愈** ✓（upsert 幂等 ✓）。
#     守卫 ✓：`test_index_adx_gap_fill.py`（断洞必补 / 区间≡逐日 / 空表仍只算一天 / 接线锁 ✓）。
# ---------------------------------------------------------------------------


def daily_index_codes(config: Optional[Dict] = None) -> list:
    """★ 每日更新要计算的**指数清单** ✓（**去重、保序** ✓）

    顺序 ✓：① **默认**指数（= 大盘路由 / 当日仓位上限用的那个 ✓ `resolve_index_adx_code()` ✓）
           ② **科创板**指数 ✓ ③ **创业板**指数 ✓（后两个供**板块回退** ✓）。
    ⚠️ ②③ 的代码读**同一份配置** ✓（`index_cap_star_code` / `index_cap_chinext_code` ✓）
      ⇒ 你改配置**不必**再改采集 ✓（否则会"回测按 A 判、采集只算 B"✗ 静默错位 ✗✓）。
    """
    codes = []
    try:
        from trading.index_adx_filter import resolve_index_adx_code
        _d = resolve_index_adx_code(config)
        if _d:
            codes.append(str(_d).strip())
    except Exception as e:                          # 解析失败 ⇒ 回退默认 ✓（不影响采集 ✓）
        logger.warning(f'解析默认指数失败（回退 {MarketIndexADX.DEFAULT_INDEX_CODE} ✓）: {e}')
        codes.append(MarketIndexADX.DEFAULT_INDEX_CODE)
    for _board in ('star', 'chinext'):
        try:
            from trading.index_adx_filter import resolve_board_index_code
            _c = resolve_board_index_code(_board, config)
        except Exception:
            _c = ''
        if _c:
            codes.append(str(_c).strip())
    out, seen = [], set()
    for c in codes:
        if c and c not in seen:
            seen.add(c)
            out.append(c)
    return out or [MarketIndexADX.DEFAULT_INDEX_CODE]


def _norm_day(value) -> str:
    """日期归一化成 `YYYYMMDD` ✓（`None` / `YYYY-MM-DD` / `date` 都认 ✓）"""
    if not value:
        return ''
    if hasattr(value, 'strftime'):
        try:
            return value.strftime('%Y%m%d')
        except Exception:
            pass
    return str(value).replace('-', '').strip()[:8]


def _last_saved_date(dao, code: str) -> str:
    """库里该指数**已落库的最新日期** ✓（取不到 ⇒ `''` ✓，调用方退回"只算一天"✓）

    ⚠️ 走 `dao.get_latest(code)` ✓（显式传指数 ✗✓ —— 不传会**跨指数**取到别的指数 ✓）。
    ⚠️ 测试用的假 DAO 可能没有该方法 ✗ ⇒ `getattr` + `try` 兜底 ✓（**不抛** ✗）。
    """
    try:
        fn = getattr(dao, 'get_latest', None)
        if not fn:
            return ''
        row = fn(code)
        return _norm_day((row or {}).get('trade_date'))
    except Exception as e:                        # 兜底：读不到 ⇒ 只算当天 ✓（旧行为 ✓）
        logger.debug(f'读取指数ADX最新日期失败（{code}，退回单日口径 ✓）: {e}')
        return ''


def _gap_start(last_saved: str, fill_from: str, trade_date: str) -> str:
    """算出本次**该从哪天开始算** ✓（= 补齐断洞的起点 ✓）

    口径 ✓：
      · 库里已有到 `last_saved` ✓ ⇒ 从**它之后**开始补（`last_saved + 1 自然日` ✓，
        非交易日由数据源自然跳过 ✓ —— **不臆造交易日历** ✗✓）；
      · 调用方给了 `fill_from`（= 本次更新的**窗口起点** ✓）⇒ 再往前压到 `fill_from` ✓
        ⇒ 窗口里**曾经失败/跳过的日子也一并自愈** ✓（写入是 upsert ✓ 幂等 ✓）；
      · 什么都没有 / 表是空的 ✓ ⇒ 返回 `trade_date` ✓ = **旧行为**（只算一天 ✓，
        整段历史回填仍走 `tools/backfill_index_adx.py` ✓，不在日更里放全量 ✗）。
    """
    trade_date = _norm_day(trade_date)
    last_saved = _norm_day(last_saved)
    if not last_saved:
        return trade_date                        # 空表 ⇒ 不算历史 ✓（全量走 backfill ✓）
    start = ''
    if last_saved and last_saved < trade_date:
        try:
            start = (datetime.strptime(last_saved, '%Y%m%d')
                     + timedelta(days=1)).strftime('%Y%m%d')
        except ValueError:
            start = ''
    f = _norm_day(fill_from)
    if f and f <= trade_date and (not start or f < start):
        start = f                              # 窗口起点更早 ⇒ 一并重算/自愈 ✓
    if not start or start > trade_date:
        start = trade_date
    return start


def update_all_index_adx(trade_date: str, use_cache: bool = False,
                         config: Optional[Dict] = None, dao=None,
                         fill_from: Optional[str] = None) -> Dict:
    """**逐个**计算并落库各指数 ADX ✓（★ 2026-11-20：**自动补齐到最新** ✓）

    ★★ 用户口径 ✓（2026-11-20）★☆
      "计算 adx 时，只计算了一天，但实际上更新数据是更新了多天，导致 adx 中断，
       **请将 adx 计算保证连续更新到最新的日期**。"
      ⇒ 原先只算 `trade_date` 一天 ✗（K 线窗口可能是多天 ✗）⇒ 表里断洞 ✗ ⇒
        下游 `dir` / 连击天数在断点处重起算 ✗。现改为：**从库里最后一天之后算到今天** ✓，
        一次取数 + 整段算 `ADX` ✓（`calculate_range` ✓），窗口内**每一天都落库** ✓。

    Args:
        trade_date: 本次更新目标日（YYYYMMDD / YYYY-MM-DD ✓）
        fill_from: 可选 ✓，本次更新的**窗口起点**（日更传 `last_update_date` ✓）⇒
                  窗口内"曾漏算"的日子也一并补 ✓（幂等 upsert ✓）

    Returns:
        `{'trade_date','index_codes','saved':[...],'skipped':[...],'failed':{code:err},
          'filled':{code:天数},'filled_dates':{code:[日期,…]}}` ✓
        `skipped` = `DataNotAvailableError` ✓（非交易日 / 接口无数据 ✓ —— **不是错误** ✗）
        `failed`  = 其它异常 ✓（真失败 ✓）

    ⚠️ **失败隔离** ✗✓：单个指数失败/无数据 ⇒ **只记它** ✗，绝不拖垮其它指数 ✗
      （若沿用"一个 try 包全部"✗ ⇒ 加指数后一个失败会**静默少算其它** ✗✓）。
    """
    from trading.market_index_adx_dao import MarketIndexADXDAO

    trade_date = _norm_day(trade_date)
    codes = daily_index_codes(config)
    dao = dao or MarketIndexADXDAO()
    out = {'trade_date': trade_date, 'index_codes': codes,
           'saved': [], 'skipped': [], 'failed': {},
           'filled': {}, 'filled_dates': {}}
    for code in codes:
        try:
            start = _gap_start(_last_saved_date(dao, code), fill_from, trade_date)
            calc = MarketIndexADX(index_code=code)
            if start < trade_date:
                # ★ 多天（断洞 ✓）⇒ 区间一次算完 ✓
                rows = calc.calculate_range(start, trade_date, use_cache=use_cache)
                if not rows:
                    raise DataNotAvailableError(
                        f"区间无数据: {code} {start}~{trade_date}")
                for r in rows:
                    dao.save(r)                 # upsert ⇒ 重跑幂等 ✓
                out['saved'].append(code)
                out['filled'][code] = len(rows)
                out['filled_dates'][code] = [r['trade_date'] for r in rows]
                logger.info(
                    f'指数ADX已连续补齐 ✓ {code}: {start} ~ {trade_date} 共 {len(rows)} 天 ✓')
            else:
                data = calc.calculate(trade_date, use_cache=use_cache)
                dao.save(data)
                out['saved'].append(code)
                out['filled'][code] = 1
                out['filled_dates'][code] = [data['trade_date']]
        except DataNotAvailableError as e:           # 非交易日 / 无数据 ⇒ 正常跳过 ✓
            out['skipped'].append(code)
            logger.info(f'指数ADX跳过（非交易日或数据不可用 ✓）: {trade_date} {code} - {e}')
        except Exception as e:                       # ★ 单指数失败 ⇒ 不影响其它 ✓
            out['failed'][code] = str(e)
            logger.warning(f'指数ADX计算失败 ✗: {trade_date} {code} - {e}')
    return out
