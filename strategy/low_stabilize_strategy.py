# -*- coding: utf-8 -*-
"""★★ 低位企稳策略 ✓（2026-10-19 用户要求 ✓）★★

用户原话 ✓："**我希望增加一个选股策略，低位企稳，基本条件：近20日动量排名倒数前100名，
出现低位企稳形态，包括5日内完成低位九转或者3日内完成近30日内的第二个底分型形态。**"

## 一、口径（三条 ✓）

| # | 条件 ✓ | 默认 ✓ |
|---|---|---|
| ① | **横截面动量**：近 `momentum_window` 日动量 = `close[0]/close[-momentum_window] - 1` ✓，**全市场升序排名**取**倒数前** `momentum_rank_limit` 名 ✓ | 20 日 / **前 200** ✓ |
| ② | **低位九转**：最近 `td9_recent_bars` 根内出现**完整 9 转** ✓ 且是**低位线**（`buy_setup` / `buy_countdown` ✓） | **3 根** ✓ |
| ③ | **当日完成「近 30 日第二个底分型」** ✓：近 `fractal_lookback_days` 日内 ≥ 2 个底分型 ✓，且**最近那个的确认根就是判定那根** ✓ | 30 日 / 确认根≤当日 ✓ |
| ④ | ★ **当日阳线** ✓（`close > open` ✓）∧ **温和放量** ✓（`volume[当日]/volume[昨日] − 1 ≥ volume_growth_min` ✓） | 阳线 / **+20%** ✓ |

⇒ **命中 = ① ∧（② ∨ ③）∧ ④** ✓

★★【2026-10-19 v2 用户要求 ✓（口径收紧 ✗→✓）】用户原话 ✓："**改为选股日3日内完成低位九转，
  或者当日完成30交易日内第二个底分型，同时出现当日为阳线，并出现温和放量（相较昨日放量20%以上）**" ✓
  · ② 窗口 **5 → 3** ✓；
  · ③ 由"次近那个 + 3 根内"改为"**最近那个 + 确认根就是当日** + 近 30 日 ≥2 个" ✓
    （⚠️ 原口径经推演**恒假** ✗ —— 见该函数注释 ✓）；
  · ④ 为**新增** ✓，且对 **②/③ 两条分支都生效** ✓（"同时"在两分支之后 ✓）。

## 二、复用（**不另写** ✗）

- 九转 ✓：**唯一实现** `utils.td_sequential.compute_td_marks(..., only_complete=False)` ✓
  （⚠️ **必须** `only_complete=False` ✗✓ —— 默认只留"完整 9 转"，会看不到**窗口内的过渡段** ✗）；
- K 线 ✓：一律**倒序**（`idx=0` = 最新 ✓），与 `BaseStrategy.execute_selection` 的归一化同口径 ✓；
- 全市场取数 ✓：`utils.db_manager.read_all_stocks_kline` ✓ —— **一次**读全市场 ⇒ 模块级按
  `as_of_date` 缓存 ✓（**绝不逐票查库** ✗）。

## 三、⚠️ 时点（**由调用方决定** ✗✓）

本策略判"**`df` 最新那根**" ✓ —— 与 `oversold_rebound_strategy` 等既有策略**同一惯例** ✓；
回测/实盘的 T / T−1 截断**由引擎负责** ✓。本模块**不做**"往前挪一根"的隐式动作 ✗✓
（否则会与引擎口径叠加成**双保险式错位** ✗）。

## 四、⚠️ 缺数据时（**不产生信号** ✗✓）

动量排名需要全市场数据 ✓；取不到（离线/库异常/样本不足）⇒ **返回空** + WARNING ✓
—— **绝不**用"猜"的名单放行 ✗（本策略是**选股**，不是"缺数据就放行"的辅助闸门 ✓）。
"""
import logging
from typing import Dict, List, Optional, Set

import numpy as np
import pandas as pd

from strategy.base_strategy import BaseStrategy

logger = logging.getLogger(__name__)

#: 默认参数 ✓（全部可在 `config/strategy_params.yaml` 覆盖 ✓）
DEFAULT_PARAMS = {
    'momentum_window': 20,        # ★ 近 20 日动量 ✓
    'momentum_rank_limit': 200,   # ★ 横截面**倒数**前 200 ✓（2026-10-19 用户要求：100 → 200）
    'td9_recent_bars': 3,         # ★【v2 ✓】**3 日内**完成低位九转 ✓（原 5 ✓）
    'fractal_lookback_days': 30,  # ★ 近 30 个交易日内 ✓
    # ★【v2 ✓】**当日完成**：确认根与判定那根的距离须 **≤0** ⇒ 确认根就是当日 ✓
    'fractal_recent_bars': 0,
    'fractal_swing_window': 1,    # 底分型：左右各 1 根 ✓
    # ★【v2 ✓】**当日阳线** ✓（`close > open` ✓）
    'require_yang': True,
    # ★【v2 ✓】**温和放量**：`volume[当日] / volume[昨日] − 1 ≥ 本值` ✓（20% ✓）
    'volume_growth_min': 0.20,
    'min_data_len': 40,           # 少于该根数 ⇒ 不判 ✓
}

#: ★ 低位（买入）九转线 ✓ —— 与 `trading/td9_filter.py` 的 `_HIGH_TYPES` **对称** ✓
LOW_TD9_TYPES = ('buy_setup', 'buy_countdown')

#: 动量 universe 缓存 ✓（`as_of_date` → 代码集合 ✓；进程内 ✓ 避免逐票重复读全市场 ✗）
_UNIVERSE_CACHE: Dict[str, Optional[Set[str]]] = {}
#: 全市场收盘价矩阵缓存 ✓（**进程内最多一读** ✓ —— 集成到回测时必需的优化 ✓）
_MATRIX_CACHE: Dict = {}


def _full_close_matrix(as_of_date: str) -> Optional[pd.DataFrame]:
    """全市场收盘价矩阵 ✓（进程内**最多一次**库读 ✓；调用方按 `as_of` **切片** ✓）

    ⚠️ 为什么必须这样 ✗✓（集成到**回测**时实测发现的坑 ✓）：
      回测**逐日**推进 ✓ 若每个 `as_of` 都重读全市场 ✗ ⇒ 一年 ≈ 250 次 × 16~55s
      = **80+ 分钟** ✗✗（回测直接不可用 ✗）。
      ⇒ 一次读到"今天" ✓ + 调用方 `mat.loc[:as_of]` **切片** ✓
        ⇒ **逐日结果与"按日重读"完全一致** ✓（切片不含未来 ✓），但只需 **1 次**读库 ✓✓。
    ⚠️ 首读窗口 ✓：从 `as_of − 90 天` 起 ✓（够算 20 日动量 ✓ 又不读十年全量 ✗）；
      之后 `as_of` 越来越大 ⇒ 直接命中缓存 ✓（回测里就是**一次** ✓）。
    """
    today = pd.Timestamp.now().strftime('%Y-%m-%d')
    need_start = (pd.Timestamp(str(as_of_date)[:10])
                  - pd.Timedelta(days=90)).strftime('%Y-%m-%d')
    hit = _MATRIX_CACHE.get('full')
    if hit is not None and hit['end'] == today and hit['start'] <= need_start:
        return hit['mat']
    start = need_start if hit is None else min(str(hit['start']), need_start)
    mat = LowStabilizeStrategy._fetch_close_matrix(today, start=start)
    _MATRIX_CACHE['full'] = {'start': start, 'end': today, 'mat': mat}
    return mat


def _as_bool(v, default: bool = True) -> bool:
    """布尔参数**宽容解析** ✓（面板/ YAML 里可能是 `'false'` 字符串 ✗）

    ⚠️ 为什么必须显式解析 ✗✓：`bool('false')` 在 Python 里是 **True** ✗✗
      —— 本仓库为此踩过坑（`strategy_registry` 里就有同款注释 ✓）。
      前端目前**只有 int/float 校验** ✗（无 bool 控件 ⇒ `require_yang` 会渲染成文本框 ✓）
      ⇒ 这里必须容忍 `'true'/'false'/'1'/'0'/'是'/'否'` ✓，否则"关掉阳线过滤"会**静默失效** ✗。
    """
    if isinstance(v, bool):
        return v
    if v is None or v == '':
        return default
    return str(v).strip().lower() in ('true', '1', 'yes', 'on', 'y', '是', '开')


def _code_key(code) -> str:
    """统一成 **6 位数字代码** ✓（`000001.SZ` / `000001` / `SZ000001` 都能对上 ✓）"""
    s = str(code or '').strip().upper()
    digits = ''.join(ch for ch in s if ch.isdigit())
    return digits[:6] if len(digits) >= 6 else digits


class LowStabilizeStrategy(BaseStrategy):
    """低位企稳 ✓：动量倒数前 N ∧（低位九转 ∨ 第二个底分型 ✓）"""

    def __init__(self, params: Optional[Dict] = None):
        merged = dict(DEFAULT_PARAMS)
        merged.update(params or {})
        # ⚠️ 名称必须与 `config/strategy_params.yaml` 的 `display_name` **逐字一致** ✗✓
        #   （注册器用**名称**做 key ✓ ⇒ 否则 `get_strategy('低位企稳策略')` 解析不到 ✗；
        #    回测按中文名解析也走这张表 ✓ —— 见 `strategy_name_mapping.yaml` ✓）
        super().__init__('低位企稳策略', merged)

    # ------------------------------------------------------------------ #
    # 选股条件说明（前端展示 ✓）
    # ------------------------------------------------------------------ #
    def get_selection_criteria(self) -> List[str]:
        return [
            f"近 {int(self.params['momentum_window'])} 日动量排名**倒数前 "
            f"{int(self.params['momentum_rank_limit'])}** ✓",
            f"**最近 {int(self.params['td9_recent_bars'])} 根内完成低位九转**（"
            f"buy_setup / buy_countdown 9 转 ✓）",
            f"**或** 最近 {int(self.params['fractal_recent_bars'])} 根内完成"
            f"「近 {int(self.params['fractal_lookback_days'])} 日内的**第二个**底分型」✓",
        ]

    def calculate_indicators(self, df: pd.DataFrame) -> pd.DataFrame:
        """本策略只用原始 OHLC ✓ —— 不改 df（保持与调用方同一份 ✓）"""
        return df

    # ------------------------------------------------------------------ #
    # ① 横截面动量：全市场倒数前 N ✓
    # ------------------------------------------------------------------ #
    @staticmethod
    def _fetch_close_matrix(as_of_date: str,
                            start: Optional[str] = None) -> Optional[pd.DataFrame]:
        """读**全市场**收盘价矩阵 ✓（`index=date` 升序 ✓、`columns=code` ✓）

        ⚠️ 异常/空 ⇒ `None` ✓（调用方据此**不产生信号** ✓，**不抛** ✗）。
        `start` 不传 ⇒ 只读 120 个自然日（= 单选股日 ✓ 的省流路径 ✓）。
        """
        try:
            # ⚠️ 正确入口是 **`DBManager` 类** ✗✓（实测踩到：不存在的 `get_db_manager` ✗
            #   ⇒ 会被下面的 `except` 吞掉 ⇒ **静默不产生信号** ✗✗ —— 全市场实跑当场发现 ✓）
            from utils.db_manager import DBManager
            db = DBManager()
            end = pd.Timestamp(str(as_of_date)[:10])
            if start is None:
                _s = end - pd.Timedelta(days=120)     # 缓冲：20 交易日 + 停牌缺口 ✓
                start = _s.strftime('%Y-%m-%d')
            df = db.read_all_stocks_kline(str(start)[:10], end.strftime('%Y-%m-%d'))
            if df is None or len(df) == 0:
                return None
            d = df.copy()
            d['date'] = d['date'].astype(str).str[:10]
            mat = d.pivot_table(index='date', columns='code', values='close')
            return mat.sort_index() if len(mat) else None
        except Exception as e:
            logger.warning(f'[低位企稳] 全市场收盘价读取失败 ✗({e}) ⇒ 本次不产生信号 ✓')
            return None

    def _momentum_universe(self, as_of_date: str) -> Optional[Set[str]]:
        """近 N 日动量**倒数前 M** 的代码集合 ✓（6 位数字 ✓；不可得 ⇒ `None` ✓）"""
        key = str(as_of_date)[:10]
        if key in _UNIVERSE_CACHE:
            return _UNIVERSE_CACHE[key]
        w = int(self.params['momentum_window'])
        limit = int(self.params['momentum_rank_limit'])
        mat = _full_close_matrix(key)
        res: Optional[Set[str]] = None
        if mat is not None:
            # ★★ **按 as_of 切片** ✗✓（进程内矩阵读到"今天"✓ ⇒ 这里只取 ≤ as_of 的行 ✓
            #   ⇒ **逐日结果与"按日重读"完全一致** ✓，但回测只需**一次**库读 ✓✓）
            sub = mat.loc[:key] if len(mat) else mat
            if sub is not None and len(sub) >= w + 1:
                seg = sub.iloc[-(w + 1):]             # 只取算动量所需的那几根 ✓
                seg = seg.dropna(axis=1, how='any')   # 窗口内**缺根/停牌**的票剔除 ✓
                if seg.shape[1] > 0:
                    mom = seg.iloc[-1] / seg.iloc[0] - 1.0
                    mom = mom.replace([np.inf, -np.inf], np.nan).dropna()
                    if len(mom):
                        n = int(min(limit, len(mom)))
                        res = {_code_key(c) for c in mom.nsmallest(n).index}
        if res is None:
            logger.warning(f'[低位企稳] {key} 动量排名不可得 ✗（全市场数据缺失/样本不足）'
                           f' ⇒ 本次**不产生信号** ✓（绝不猜名单 ✗）')
        _UNIVERSE_CACHE[key] = res
        return res

    # ------------------------------------------------------------------ #
    # ② 5 日内完成「低位九转」✓
    # ------------------------------------------------------------------ #
    def _low_td9_in_recent(self, df: pd.DataFrame) -> Dict:
        """最近 `td9_recent_bars` 根内是否出现**低位完整 9 转** ✓"""
        out = {'hit': False, 'date': '', 'type': ''}
        bars = max(1, int(self.params['td9_recent_bars']))
        try:
            d = df
            if len(d) >= 2 and str(d['date'].iloc[0]) < str(d['date'].iloc[-1]):
                d = d.iloc[::-1].reset_index(drop=True)   # 统一倒序 ✓（idx0=最新 ✓）
            from utils.td_sequential import compute_td_marks
            res = compute_td_marks(d, only_complete=False)   # ★ 必须 False ✓（见模块文档）
            dates = [str(x)[:10] for x in d['date'].tolist()]
            win = set(dates[:bars])
            for m in (res.get('marks') or []):
                if str(m.get('type') or '') not in LOW_TD9_TYPES:
                    continue
                if m.get('cancelled'):                  # ⚠️ 被取消 ⇒ 未完成 ✓ 不算 ✗
                    continue
                try:
                    if int(m.get('seq') or 0) != 9:     # ★ "完成" = 完整 9 转 ✓
                        continue
                except (TypeError, ValueError):
                    continue
                dt = str(m.get('date') or '')[:10]
                if dt in win:
                    out.update(hit=True, date=dt, type=str(m.get('type')))
                    break
        except Exception as e:
            logger.debug(f'[低位企稳] 低位九转判定异常 ⇒ 视为未命中 ✓：{e}', exc_info=True)
        return out

    # ------------------------------------------------------------------ #
    # ③ 3 日内完成「近 30 日内第二个底分型」✓
    # ------------------------------------------------------------------ #
    def _second_bottom_fractal(self, df: pd.DataFrame) -> Dict:
        """近 `lookback` 日内 ≥2 个底分型 ✓，且**次近那个**在最近 `recent` 根内 ✓"""
        look = int(self.params['fractal_lookback_days'])
        rec = int(self.params['fractal_recent_bars'])
        sw = max(1, int(self.params['fractal_swing_window']))
        out = {'hit': False, 'positions': [], 'count': 0, 'second_pos': None}
        try:
            lows = np.asarray(df['low'], dtype=float)
            highs = np.asarray(df['high'], dtype=float)
            n = len(lows)
            # ⚠️ 倒序（idx0=最新）⇒ "左侧" = p-1（更早 ✓）、"右侧" = p+1 ✓
            poss = []
            for p in range(sw, min(n - sw, look)):
                l_left, l_right = lows[p - sw:p], lows[p + 1:p + 1 + sw]
                h_left, h_right = highs[p - sw:p], highs[p + 1:p + 1 + sw]
                if l_left.size == 0 or l_right.size == 0:
                    continue
                # ★ 与 `oversold_rebound_strategy._check_bottom_fractal` **同一判据** ✓
                if (lows[p] < l_left.min() and lows[p] < l_right.min()
                        and highs[p] < h_left.min() and highs[p] < h_right.min()):
                    poss.append(p)
            out['positions'] = poss
            out['count'] = len(poss)
            if poss:
                newest = poss[0]                       # 倒序下标 ⇒ poss[0] = **最近**那个 ✓
                confirm = newest - sw                  # 它的**确认根** ✓（倒序：右邻=更晚=下标更小 ✓）
                out['second_pos'] = newest
                out['confirm_pos'] = confirm
                # ★★【2026-10-19 v2 用户要求 ✓】**"当日完成"第二个底分型** ✗→✓ ★★
                #   用户原话 ✓："…**或者当日完成30交易日内第二个底分型**" ✓
                #   · "**当日完成**" ✓ = 该底分型的**确认根就是判定那根** ✓
                #     ⇒ `confirm <= fractal_recent_bars`（默认 **0** ⇒ 必须等于 0 ✓）；
                #   · "**第二个**" ✓ = 近 `lookback` 日内**至少已有 2 个** ✓
                #     （今天这个是"第 2 个（或更晚的一个）"✓）；
                #   ⚠️ 为什么不用"次近那个（poss[1]）"✗：次近那个的确认根**不可能**是当日
                #     （那样就得存在一个**更新**的底分型在 pos 0/1 ✗ —— 相邻极值互斥 ✗）
                #     ⇒ 那条口径**恒假** ✗✓（v1 实测推演 ✓）⇒ 改为"最近那个 + 计数 ≥2" ✓。
                out['hit'] = (confirm <= rec) and len(poss) >= 2
        except Exception as e:
            logger.debug(f'[低位企稳] 底分型判定异常 ⇒ 视为未命中 ✓：{e}', exc_info=True)
        return out

    # ------------------------------------------------------------------ #
    # 选股主逻辑 ✓
    # ------------------------------------------------------------------ #
    def select_stocks(self, df: pd.DataFrame, stock_name: str = '',
                      stock_code: str = '', selection_date: Optional[str] = None) -> list:
        """命中 ⇒ `[signal_dict]` ✓；否则 `[]` ✓（契约与 `oversold_rebound` 对齐 ✓）"""
        if df is None or len(df) < int(self.params['min_data_len']):
            return []
        # ⚠️ 统一成**倒序**（idx0=最新 ✓）—— `select_stocks` 可能被直接调用 ✓
        #   （`execute_selection` 会归一 ✓，但本模块不依赖调用方 ✓）
        if len(df) >= 2 and str(df['date'].iloc[0]) < str(df['date'].iloc[-1]):
            df = df.iloc[::-1].reset_index(drop=True)
        code = _code_key(stock_code)
        if not code:
            return []
        try:
            as_of = str(df['date'].iloc[0])[:10]       # ★ 判定那根 = df 最新那根 ✓
        except Exception:
            return []

        # ① 动量倒数前 N ✓（不可得 ⇒ 不产信号 ✓）
        uni = self._momentum_universe(as_of)
        if uni is None or code not in uni:
            return []

        # ★★【2026-10-19 v2 用户要求 ✓】**当日阳线 + 温和放量（≥+20%）** ✗→✓ ★★
        #   用户原话 ✓："…**同时出现当日为阳线，并出现温和放量（相较昨日放量20%以上）**" ✓
        #   ⚠️ 口径 ✓：**两条分支都要过** ✗✓（"同时"在两分支之后 ✓ ⇒ 对整体追加 ✓）。
        #   ⚠️ 放在"形态"之前 ✓（便宜的过滤先做 ✓，不白算九转/分型 ✗）。
        try:
            _o = float(df['open'].iloc[0])
            _c = float(df['close'].iloc[0])
            _v0 = float(df['volume'].iloc[0])
            _v1 = float(df['volume'].iloc[1])
        except Exception:
            return []
        if _as_bool(self.params.get('require_yang', True)) and not (_c > _o):
            return []
        _gmin = float(self.params.get('volume_growth_min', 0.0) or 0.0)
        _vol_growth = None
        if _gmin > 0:
            if _v1 <= 0:
                return []                              # 昨日量非正 ⇒ 无法判放量 ✓ 保守不选 ✗
            _vol_growth = _v0 / _v1 - 1.0
            # ⚠️ **浮点容差** ✗✓：`1.2/1.0 − 1` 在 IEEE754 下是 `0.19999999999999996` ✗
            #   ⇒ 若按 `<_gmin` 判，**恰好 +20% 会被误杀** ✗✓（实测踩到 ✓）
            #   ⇒ 留 `1e-9` 容差 ✓（用户口径"放量 20% 以上" ✓ ⇒ 边界必须算过 ✓）。
            if _vol_growth < _gmin - 1e-9:
                return []

        # ② / ③ ✓
        td9 = self._low_td9_in_recent(df)
        frac = self._second_bottom_fractal(df)
        if not (td9['hit'] or frac['hit']):
            return []

        reasons = [
            f"近 {int(self.params['momentum_window'])} 日动量排名**倒数前 "
            f"{int(self.params['momentum_rank_limit'])}** ✓",
        ]
        features = ['低动量']
        if _as_bool(self.params.get('require_yang', True)):
            reasons.append(f"当日**阳线** ✓（收盘 {_c:.2f} > 开盘 {_o:.2f}）")
            features.append('阳线')
        if _vol_growth is not None:
            reasons.append(f"当日**温和放量** ✓（{_vol_growth:+.1%} ≥ "
                           f"+{_gmin:.0%} ✓）")
            features.append('温和放量')
        if td9['hit']:
            reasons.append(f"{as_of} 前 {int(self.params['td9_recent_bars'])} 根内完成"
                           f"**低位九转**（{td9['type']} 9 转 @{td9['date']}）✓")
            features.append('低位九转')
        if frac['hit']:
            reasons.append(f"最近 {int(self.params['fractal_recent_bars'])} 根内完成"
                           f"「近 {int(self.params['fractal_lookback_days'])} 日第二个底分型」"
                           f"（第 {frac['second_pos']} 根 ✓）")
            features.append('第二个底分型')

        return [{
            'code': '',                       # 由 `execute_selection` 填充 ✓（与既有策略一致 ✓）
            'name': stock_name,
            'key_date': as_of,
            'key_date_type': '低位企稳',
            'reasons': reasons,
            'strategy_type': 'LowStabilizeStrategy',
            'features': features,
        }]
