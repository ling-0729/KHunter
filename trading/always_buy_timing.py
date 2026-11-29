# -*- coding: utf-8 -*-
"""Always-buy timing strategy (research control).

Purpose
-------
Isolate the **selection** strategy from the timing gate: whenever the engine asks
for a timing result on a flat position, return `is_buy=True`. Exits are still
handled by the engine's stop-loss / take-profit / hold-period / pool rules.

This is NOT a production timing strategy; it is only used for A/B research
(e.g. "does the selector itself have an edge?").
"""
from typing import Dict, Optional

import pandas as pd

from trading.timing_strategies import TimingResult, TimingStrategy


class AlwaysBuyStrategy(TimingStrategy):
    """Buy on every flat-position timing check; never emit a sell."""

    def __init__(self, config: Optional[Dict] = None):
        super().__init__(config or {})

    def get_timing_result(self, df: pd.DataFrame, position: Optional[Dict] = None,
                          cash: Optional[float] = None, use_prev_day_signal: bool = True,
                          stock_code: str = "") -> TimingResult:
        r = TimingResult()
        if position:
            return r
        if df is None or len(df) < 2:
            return r
        r.is_buy = True
        r.signal_strength = 1.0
        r.trade_type = 'buy'
        r.message = '研究对照：无条件买入（仅用于验证选股）'
        return r
