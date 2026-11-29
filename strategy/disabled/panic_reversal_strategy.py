# -*- coding: utf-8 -*-
"""恐慌反包策略（PanicReversalStrategy）

放进 `strategy/`，并确保 `trading/market_breadth_filter.py` 已就位。

设计依据（本地 2020-2026 数据）
------------------------------
· 市场进入「广度<22% 且指数距 60 日高点回撤>8%」的恐慌状态后，
  指数 20 日 forward 收益均值 +1.75%、胜率 55.6%（n=90），但左尾可达 -14.7%；
· 个股层面「超跌 + 当日收在日内高位（反包）」在恐慌段的 20 日绝对收益
  +5.8%、胜率 68%（2023-2026，66 个信号日）；2026 年该组 +7.6%、胜率 73%；
· 因此本策略**只在恐慌段启用**，持有期要短（5 个交易日）、止损要硬（-6% ~ -8%），
  且建议仓位不超过 30%。

信号（T 日收盘判定，T+1 开盘买入）
----------------------------------
市场：广度 < 22% 且 指数 60 日回撤 < -8%（由 `market_breadth_filter` 提供）
个股：
  1. RSI14 < 35 或 5 日跌幅 < -9%；
  2. 当日收在日内高位：close 位于 (high-low) 的 40% 以上（反包）；
  3. close > 120 日最低价 × 1.02（不在自由落体）；
  4. 60 日跌幅 > -45%（排除基本面崩塌式下跌）；
  5. 当日量 / 20 日均量 ∈ [0.7, 3.0]（有承接但非极端放量）；
  6. 当日阳线或收盘不低于开盘 2% 以内；
  7. 非涨停（涨停买不进，且次日溢价不可靠）。

⚠️ 该策略与「市场恐慌」强绑定：非恐慌日**永远不产生信号**。
"""
from __future__ import annotations

import logging
from typing import Dict, List, Optional

import numpy as np
import pandas as pd

from strategy.base_strategy import BaseStrategy

logger = logging.getLogger(__name__)

#: 数据不足只告警一次，避免全市场刷屏
_LEN_WARNED = False

DEFAULT_PARAMS = {
    # ★ medium 档（2026-10-21 收紧）：候选约 -58%，胜率基本不变
    'rsi_max': 30.0,
    'ret5_min': -0.12,
    'clv_min': 0.55,
    'low_buffer': 1.05,
    'vol_ratio_min': 0.80,
    'vol_ratio_max': 2.00,
    'mom60_min': -0.45,
    'require_yang': True,
    # 承接与强度：成交额 / 短均线
    'min_amount': 50_000_000.0,      # 成交额 ≥ 5000 万
    'require_above_ma5_or_gain': True,
    'min_today_gain': 0.005,         # 或当日涨幅 > 0.5%
    'ma_fast': 5,
    # ★ 研究优化：等“指数上涨 或 广度回升”确认，胜率 50%→60.8%、回撤 -15.1%→-8.6%
    'require_market_confirm': True,
    # 超跌条件取 T-N 根（默认 T-1）：市场确认日往往已反弹，当日 RSI 不再超卖
    'oversold_lookback_bars': 1,
    'min_data_len': 140,
    'panic_breadth': 0.22,
    'panic_dd60': -0.08,
    'index_code': '000985.CSI',
}


class PanicReversalStrategy(BaseStrategy):
    """恐慌超跌反包。"""

    def __init__(self, params: Optional[Dict] = None):
        merged = dict(DEFAULT_PARAMS)
        merged.update(params or {})
        super().__init__('恐慌反包策略', merged)

    def get_selection_criteria(self) -> List[str]:
        p = self.params
        return [
            f"市场恐慌：广度 < {p['panic_breadth']:.0%} 且指数 60 日回撤 < {p['panic_dd60']:.0%}",
            f"RSI14 < {p['rsi_max']:.0f} 或 5 日跌幅 < {p['ret5_min']:.0%}",
            f"收盘位于日内振幅前 {(1-p['clv_min']):.0%}（反包）",
            f"close > 120 日低点 × {p['low_buffer']:.2f}，60 日跌幅 > -45%",
            f"量比 ∈ [{p['vol_ratio_min']:.1f}, {p['vol_ratio_max']:.1f}]，成交额 ≥ {p['min_amount']/1e8:.1f} 亿，非涨停",
            f"收盘 > MA{p['ma_fast']} 或 当日涨幅 > {p['min_today_gain']:.1%}",
        ]

    def calculate_indicators(self, df: pd.DataFrame) -> pd.DataFrame:
        return df

    def _market_panic(self, as_of: str) -> bool:
        try:
            from trading.market_breadth_filter import market_snapshot
            snap = market_snapshot(as_of, {
                'panic_breadth': float(self.params['panic_breadth']),
                'panic_dd60': float(self.params['panic_dd60']),
                'index_code': str(self.params['index_code']),
            })
            return bool(snap.get('ok') and snap.get('panic'))
        except Exception as e:
            logger.debug(f'[恐慌反包] 市场广度不可用：{e}')
            return False

    def select_stocks(self, df: pd.DataFrame, stock_name: str = '',
                      stock_code: str = '', selection_date: Optional[str] = None) -> list:
        p = self.params
        if df is None or len(df) < int(p['min_data_len']):
            global _LEN_WARNED
            if not _LEN_WARNED:
                _bars = 0 if df is None else len(df)
                logger.warning(
                    f'[恐慌反包] 历史数据不足：{_bars} 根 < min_data_len='
                    f'{int(p["min_data_len"])}，本策略不会出信号。'
                    f'请检查选股加载窗口（web_server 原 200 天≈132 根，需 ≥320 天）。')
                _LEN_WARNED = True
            return []
        # 过滤 ST / *ST / 退市名称（BaseStrategy 提供，execute_selection 不会自动调用）
        if not self._validate_stock_name(stock_name):
            return []
        d = df
        # 统一成**升序**（idx=-1 = 最新）；KHunter 传入的是降序，必须反转。
        if str(d['date'].iloc[0]) > str(d['date'].iloc[-1]):
            d = d.iloc[::-1]
        d = d.reset_index(drop=True)
        try:
            as_of = str(selection_date or d['date'].iloc[-1])[:10]
        except Exception:
            return []
        _cfg_mkt = {
            'panic_breadth': float(p['panic_breadth']),
            'panic_dd60': float(p['panic_dd60']),
            'index_code': str(p['index_code']),
        }
        if bool(p.get('require_market_confirm', True)):
            # 确认口径 = 最近 N 个交易日内出现过恐慌 ∧ 今日指数上涨或广度回升
            try:
                from trading.market_breadth_filter import market_confirmed
                _mc = market_confirmed(as_of, _cfg_mkt)
                if not _mc.get('confirmed'):
                    return []
            except Exception as e:
                logger.debug(f'[恐慌反包] 市场确认不可用：{e}')
                return []
        else:
            if not self._market_panic(as_of):
                return []

        last = d.iloc[-1]
        c = float(last['close']); o = float(last['open'])
        h = float(last['high']); l = float(last['low'])
        if not (np.isfinite(c) and np.isfinite(h) and np.isfinite(l)) or c < 2:
            return []
        rng = h - l
        clv = (c - l) / rng if rng > 1e-9 else 1.0

        closes = d['close'].astype(float)
        ret1 = closes.pct_change(fill_method=None)
        # 超跌判定取 T-N 根（默认 T-1）：确认日已反弹，当日 RSI 往往不再超卖
        _lb = max(0, int(p.get('oversold_lookback_bars', 1) or 0))
        _k = -1 - _lb
        _c_ref = float(closes.iloc[_k])
        _r = ret1.iloc[:len(ret1) + _k + 1] if _lb else ret1
        up = _r.clip(lower=0).tail(14).mean()
        dn = (-_r.clip(upper=0)).tail(14).mean()
        rsi = 100.0 if dn <= 1e-12 else 100 - 100 / (1 + up / dn)
        ret5 = _c_ref / float(closes.iloc[_k - 5]) - 1 if len(closes) >= 6 + _lb else 0.0
        mom60 = c / float(closes.iloc[-61]) - 1 if len(closes) >= 61 else 0.0
        low120 = float(d['low'].astype(float).iloc[-121:-1].min())
        vma = float(d['volume'].astype(float).tail(20).mean())
        vr = float(last['volume']) / vma if vma > 0 else np.nan
        prev_c = float(closes.iloc[-2])
        amt = c * float(last['volume']) * 100
        _ma_n = max(2, int(p.get('ma_fast', 5) or 5))
        ma_fast = float(closes.tail(_ma_n).mean()) if len(closes) >= _ma_n else c
        gain = c / prev_c - 1 if prev_c > 0 else 0.0
        code = ''.join(ch for ch in str(stock_code) if ch.isdigit())[:6]
        lim = 1.19 if code.startswith(('30', '68')) else 1.095
        if c / prev_c >= lim * 0.995:
            return []

        if not (rsi < float(p['rsi_max']) or ret5 < float(p['ret5_min'])):
            return []
        if clv < float(p['clv_min']):
            return []
        if not c > low120 * float(p['low_buffer']):
            return []
        if mom60 < float(p['mom60_min']):
            return []
        if not (np.isfinite(vr) and float(p['vol_ratio_min']) <= vr <= float(p['vol_ratio_max'])):
            return []
        _min_amt = float(p.get('min_amount', 0) or 0)
        if _min_amt > 0 and amt < _min_amt:
            return []
        if bool(p.get('require_above_ma5_or_gain', False)):
            _min_gain = float(p.get('min_today_gain', 0.0) or 0.0)
            if not (c > ma_fast or gain > _min_gain):
                return []
        if bool(p['require_yang']) and c < o:
            return []

        return [{
            'code': '',
            'name': stock_name,
            'key_date': as_of,
            'key_date_type': '恐慌反包',
            'reasons': [
                '市场处于恐慌段（广度<22% 且指数 60 日回撤>8%），且已出现指数上涨或广度回升确认',
                f"超跌：RSI14 {rsi:.1f}，5 日 {ret5:+.1%}，60 日 {mom60:+.1%}",
                f"反包：收盘位于日内 {clv:.0%} 位置",
                f"承接：量比 {vr:.2f}，成交额 {amt/1e8:.2f} 亿，收盘 {c:.2f} > 120 日低点×{float(p['low_buffer']):.2f}（{low120*float(p['low_buffer']):.2f}）",
                f"强度：close {c:.2f} {'>' if c > ma_fast else '<='} MA{_ma_n} {ma_fast:.2f}，当日 {gain:+.1%}",
            ],
            'strategy_type': 'PanicReversalStrategy',
            'features': ['恐慌', '超跌', '反包'],
        }]
