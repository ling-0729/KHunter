# -*- coding: utf-8 -*-
"""低波趋势回踩策略（LowVolTrendStrategy）

放进 `strategy/` 目录并在 `config/strategy_params.yaml` 增加同名配置即可被注册器自动加载。

设计依据（本地 2023-06 ~ 2026-09 全市场回测）
--------------------------------------------
· 低波动是 2023-2026 唯一**每年都稳定**的横截面因子：
  20 日收益 Rank IC = -0.086 / -0.039 / -0.087（2024 / 2025 / 2026），低波组每年跑赢；
· 「低波 + 趋势 + 回踩 MA10 + 缩量」在 2024 / 2025 均取得正超额，
  在 2026 的高波动下跌段明显抗跌（2026-07 指数 -13.3%，低波组合 +6.7%）；
· 追突破/追动量在同期是**负超额**（60 日突破 -1.6%/20 日，强动量 -1.0%），故本策略不追高。

信号（全部在 T 日收盘判定，T+1 开盘买入）
------------------------------------------
1. 趋势：close > MA60 且 MA60 较 10 日前抬升；
2. 动量：20 日涨幅在 [-5%, +30%]（排除下跌趋势与过度加速）；
3. 回踩：|close/MA10 - 1| <= 3%，且 |close/MA20 - 1| <= 6%；
4. 低波：20 日波动率处于全市场**后 40%**（横截面排名）；
5. 缩量：当日量 / 20 日均量 <= 1.0；
6. 相对强度：个股 60 日涨幅 > 中证全指 60 日涨幅；
7. ADX 在 15~45（有趋势但不过热）；
8. 当日阳线（close > open）。

⚠️ 横截面排名按「月」缓存（每月首个交易日算一次），回测时避免逐日读全市场。
"""
from __future__ import annotations

import logging
import sqlite3
from pathlib import Path
from typing import Dict, List, Optional

import numpy as np
import pandas as pd

from strategy.base_strategy import BaseStrategy

logger = logging.getLogger(__name__)

_PROJECT_ROOT = Path(__file__).resolve().parent.parent

DEFAULT_PARAMS = {
    'ma_fast': 10,
    'ma_slow': 60,
    'slope_window': 10,
    'momentum_window': 20,
    'momentum_min': -0.05,
    'momentum_max': 0.30,
    'dev_fast_max': 0.03,
    'dev_slow_max': 0.06,
    'vol_window': 20,
    'vol_rank_max': 0.40,      # 低波：全市场后 40%
    'volume_ratio_max': 1.00,
    'relative_window': 60,
    'adx_min': 15,
    'adx_max': 45,
    'min_data_len': 80,
    'index_code': '000985.CSI',
}

_VOL_CACHE: Dict[str, Optional[pd.Series]] = {}
_INDEX_CACHE: Dict[str, Optional[pd.Series]] = {}


def _db_path() -> str:
    try:
        import yaml
        with open(_PROJECT_ROOT / 'config' / 'database.yaml', 'r', encoding='utf-8') as f:
            p = (yaml.safe_load(f) or {}).get('database', {}).get('path')
        if p:
            return str((_PROJECT_ROOT / p).resolve())
    except Exception:
        pass
    return str((_PROJECT_ROOT / 'data' / 'stock_selection.db').resolve())


def _month_key(date_str: str) -> str:
    return str(date_str)[:7]


def _vol_rank(as_of_date: str, window: int = 20) -> Optional[pd.Series]:
    """全市场 20 日波动率的分位排名（0~1，越小越平静）；按月缓存。"""
    key = _month_key(as_of_date)
    if key in _VOL_CACHE:
        return _VOL_CACHE[key]
    end = pd.Timestamp(str(as_of_date)[:10])
    start = end - pd.Timedelta(days=window * 3 + 30)
    sql = ("SELECT k.code, k.date, k.close FROM stock_kline k "
           "LEFT JOIN stock_basic b ON b.code = k.code "
           "WHERE k.date BETWEEN ? AND ? "
           "AND (b.name IS NULL OR (b.name NOT LIKE '%ST%' AND b.name NOT LIKE '%退%'))")
    try:
        with sqlite3.connect(_db_path(), timeout=30) as conn:
            df = pd.read_sql(sql, conn, params=[start.strftime('%Y-%m-%d'), end.strftime('%Y-%m-%d')])
        if df.empty:
            _VOL_CACHE[key] = None
            return None
        df['date'] = df['date'].astype(str).str[:10]
        mat = df.pivot_table(index='date', columns='code', values='close').sort_index()
        ret = mat.pct_change(fill_method=None)
        vol = ret.tail(window + 1).std()
        vol = vol.replace([np.inf, -np.inf], np.nan).dropna()
        if vol.empty:
            _VOL_CACHE[key] = None
            return None
        rank = vol.rank(pct=True)
        _VOL_CACHE[key] = rank
        return rank
    except Exception as e:
        logger.debug(f'[低波趋势] 波动率排名读取失败：{e}')
        _VOL_CACHE[key] = None
        return None


def _index_mom(as_of_date: str, window: int, index_code: str) -> Optional[float]:
    key = f'{index_code}|{_month_key(as_of_date)}|{window}'
    if key in _INDEX_CACHE:
        s = _INDEX_CACHE[key]
        return None if s is None else float(s)
    end = pd.Timestamp(str(as_of_date)[:10])
    start = end - pd.Timedelta(days=window * 3 + 30)
    sql = ("SELECT trade_date, close FROM market_index_adx WHERE index_code = ? "
           "AND trade_date BETWEEN ? AND ? ORDER BY trade_date")
    try:
        with sqlite3.connect(_db_path(), timeout=30) as conn:
            df = pd.read_sql(sql, conn, params=[index_code, start.strftime('%Y%m%d'),
                                                end.strftime('%Y%m%d')])
        if df.empty or len(df) < window + 1:
            _INDEX_CACHE[key] = None
            return None
        v = float(df['close'].iloc[-1] / df['close'].iloc[-window - 1] - 1)
        _INDEX_CACHE[key] = v
        return v
    except Exception:
        _INDEX_CACHE[key] = None
        return None


def _adx_wilder(df: pd.DataFrame, period: int = 14) -> float:
    """用 ascending 数据计算 ADX（返回最后一根）。"""
    h = df['high'].astype(float).to_numpy()
    l = df['low'].astype(float).to_numpy()
    c = df['close'].astype(float).to_numpy()
    n = len(h)
    if n < period * 3:
        return np.nan
    tr = np.zeros(n); pdm = np.zeros(n); ndm = np.zeros(n)
    for i in range(1, n):
        tr[i] = max(h[i] - l[i], abs(h[i] - c[i - 1]), abs(l[i] - c[i - 1]))
        up = h[i] - h[i - 1]; dn = l[i - 1] - l[i]
        pdm[i] = up if (up > dn and up > 0) else 0.0
        ndm[i] = dn if (dn > up and dn > 0) else 0.0
    # Wilder smoothing
    atr = np.zeros(n); sp = np.zeros(n); sn = np.zeros(n)
    atr[period] = tr[1:period + 1].sum(); sp[period] = pdm[1:period + 1].sum(); sn[period] = ndm[1:period + 1].sum()
    for i in range(period + 1, n):
        atr[i] = atr[i - 1] - atr[i - 1] / period + tr[i]
        sp[i] = sp[i - 1] - sp[i - 1] / period + pdm[i]
        sn[i] = sn[i - 1] - sn[i - 1] / period + ndm[i]
    dx = np.full(n, np.nan)
    for i in range(period, n):
        if atr[i] > 0:
            pdi = 100 * sp[i] / atr[i]; ndi = 100 * sn[i] / atr[i]
            s = pdi + ndi
            dx[i] = 100 * abs(pdi - ndi) / s if s > 0 else 0.0
    # ADX = Wilder smoothing of DX
    adx = np.full(n, np.nan)
    valid = np.where(np.isfinite(dx))[0]
    if len(valid) < period:
        return np.nan
    first = valid[0]
    adx[first + period - 1] = np.nanmean(dx[first:first + period])
    for i in range(first + period, n):
        adx[i] = (adx[i - 1] * (period - 1) + dx[i]) / period
    return float(adx[-1])


class LowVolTrendStrategy(BaseStrategy):
    """低波趋势回踩。"""

    def __init__(self, params: Optional[Dict] = None):
        merged = dict(DEFAULT_PARAMS)
        merged.update(params or {})
        super().__init__('低波趋势策略', merged)

    def get_selection_criteria(self) -> List[str]:
        p = self.params
        return [
            f"close > MA{int(p['ma_slow'])} 且 MA{int(p['ma_slow'])} 较 "
            f"{int(p['slope_window'])} 日前抬升",
            f"{int(p['momentum_window'])} 日涨幅在 [{p['momentum_min']:+.0%}, {p['momentum_max']:+.0%}]",
            f"回踩 MA{int(p['ma_fast'])}（偏离≤{p['dev_fast_max']:.0%}）且不过度偏离 MA20",
            f"20 日波动率处于全市场后 {p['vol_rank_max']:.0%}",
            f"当日量/20日均量 ≤ {p['volume_ratio_max']:.2f}",
            f"{int(p['relative_window'])} 日涨幅跑赢中证全指",
            f"ADX ∈ [{int(p['adx_min'])}, {int(p['adx_max'])}]",
        ]

    def calculate_indicators(self, df: pd.DataFrame) -> pd.DataFrame:
        return df

    def select_stocks(self, df: pd.DataFrame, stock_name: str = '',
                      stock_code: str = '', selection_date: Optional[str] = None) -> list:
        p = self.params
        if df is None or len(df) < int(p['min_data_len']):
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
        last = d.iloc[-1]
        c = float(last['close']); o = float(last['open'])
        if not np.isfinite(c) or c < 2:
            return []

        ma_f = d['close'].rolling(int(p['ma_fast'])).mean()
        ma_s = d['close'].rolling(int(p['ma_slow'])).mean()
        if len(d) < int(p['ma_slow']) + int(p['slope_window']):
            return []
        maf = float(ma_f.iloc[-1]); mas = float(ma_s.iloc[-1])
        mas_prev = float(ma_s.iloc[-1 - int(p['slope_window'])])
        mom = c / float(d['close'].iloc[-1 - int(p['momentum_window'])]) - 1
        vol20 = float(d['close'].pct_change(fill_method=None).tail(int(p['vol_window'])).std())
        vma = float(d['volume'].tail(int(p['vol_window'])).mean())
        vr = float(last['volume']) / vma if vma > 0 else np.nan
        rel_mom = c / float(d['close'].iloc[-1 - int(p['relative_window'])]) - 1

        # 1-3, 5, 8
        if not (c > mas and mas > mas_prev):
            return []
        if not (p['momentum_min'] <= mom <= p['momentum_max']):
            return []
        if abs(c / maf - 1) > float(p['dev_fast_max']):
            return []
        if abs(c / float(d['close'].tail(20).mean()) - 1) > float(p['dev_slow_max']):
            return []
        if not (np.isfinite(vr) and vr <= float(p['volume_ratio_max'])):
            return []
        if not c > o:
            return []

        # 4 低波排名
        rank = _vol_rank(as_of, int(p['vol_window']))
        if rank is None:
            return []
        code6 = ''.join(ch for ch in str(stock_code) if ch.isdigit())[:6]
        if not code6 or code6 not in rank.index:
            return []
        if float(rank[code6]) > float(p['vol_rank_max']):
            return []

        # 6 相对强度
        im = _index_mom(as_of, int(p['relative_window']), str(p['index_code']))
        if im is None or not (rel_mom > im):
            return []

        # 7 ADX
        a = _adx_wilder(d.tail(80), 14)
        if not np.isfinite(a) or not (float(p['adx_min']) <= a <= float(p['adx_max'])):
            return []

        return [{
            'code': '',
            'name': stock_name,
            'key_date': as_of,
            'key_date_type': '低波趋势回踩',
            'reasons': [
                f"趋势：close {c:.2f} > MA{int(p['ma_slow'])} {mas:.2f}，且 MA60 抬升",
                f"动量：{int(p['momentum_window'])} 日 {mom:+.1%}",
                f"回踩：偏离 MA{int(p['ma_fast'])} {c/maf-1:+.1%}",
                f"低波：20 日波动率全市场分位 {rank[code6]:.0%}",
                f"缩量：量比 {vr:.2f}",
                f"相对强度：{int(p['relative_window'])} 日 {rel_mom:+.1%} vs 指数 {im:+.1%}",
                f"ADX {a:.1f}",
            ],
            'strategy_type': 'LowVolTrendStrategy',
            'features': ['低波', '趋势', '回踩', '缩量'],
        }]
