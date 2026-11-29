# -*- coding: utf-8 -*-
"""市场广度闸门（可直接放进 KHunter `trading/` 目录）

用途
----
在现有「大盘 ADX 仓位上限」之外，增加一个**市场广度**维度：

    breadth = 全市场「收盘价 > MA20」的股票占比（剔除 ST / 退市名称）

结论来自 2020-2026 本地数据回测：
  · 广度与 ADX 相互独立：ADX 看趋势强度，广度看赚钱效应/内部结构；
  · 两者取 **min** 后，指数择时的最大回撤显著小于单用 ADX；
  · 广度 < 0.30 时，趋势类策略的胜率明显下降（2023-2026 全样本）。

本模块**只读本地 `stock_kline` / `stock_basic` / `market_index_adx`**，
不联网、不新增数据源。

用法
----
    from trading.market_breadth_filter import (
        market_snapshot, breadth_position_cap, combine_caps)
    snap = market_snapshot('2026-10-20')
    cap = breadth_position_cap('2026-10-20')
    final = combine_caps(adx_cap=0.0, breadth_cap=cap)   # 恐慌日允许 30%

⚠️ 时点：默认取 `signal_date` **当天收盘**（与 KHunter 现行「信号日收盘」口径一致）；
   回测调用方若需要 T-1，请自己把 `signal_date` 往前挪一根（本模块不做隐式位移）。
"""
from __future__ import annotations

import sqlite3
import threading
import time
from pathlib import Path
from typing import Dict, Optional

import numpy as np
import pandas as pd

_PROJECT_ROOT = Path(__file__).resolve().parent.parent
_CACHE: Dict[str, tuple] = {}
_SERIES: Dict[str, Dict] = {}
_CONFIRM_CACHE: Dict[str, Dict] = {}
_RECENT_CACHE: Dict[str, tuple] = {}
_CACHE_TTL = 60.0          # 秒；数据更新后最多 1 分钟自动失效
_LOCK = threading.Lock()

# 默认阈值（全部可在 config 覆盖）
DEFAULT_CFG = {
    'ma_period': 20,          # 广度均线
    'full': 0.55,             # >=55% ⇒ 100%
    'good': 0.40,             # 40%~55% ⇒ 70%
    'weak': 0.30,             # 30%~40% ⇒ 40%
    'zero': 0.00,             # <30% ⇒ 0%（趋势策略停止开仓）
    'panic_breadth': 0.22,    # 恐慌：广度 <22%
    'panic_dd60': -0.08,      # 且指数距 60 日高点回撤 >8%
    'panic_ratio': 0.30,      # 恐慌日允许 30%（只建议给反转型策略）
    'panic_lookback_days': 3, # 恐慌后 N 个交易日内仍视为“恢复窗口”
    'recovery_breadth': 0.35, # 恢复窗口内广度低于该值才允许 30%
    'index_code': '000985.CSI',
}


def _db_path() -> str:
    """读 `config/database.yaml`；取不到则回落到 `data/stock_selection.db`。"""
    cfg = _PROJECT_ROOT / 'config' / 'database.yaml'
    try:
        import yaml
        with open(cfg, 'r', encoding='utf-8') as f:
            p = (yaml.safe_load(f) or {}).get('database', {}).get('path')
        if p:
            return str((_PROJECT_ROOT / p).resolve())
    except Exception:
        pass
    return str((_PROJECT_ROOT / 'data' / 'stock_selection.db').resolve())


def _connect() -> sqlite3.Connection:
    conn = sqlite3.connect(_db_path(), timeout=30)
    conn.execute('PRAGMA query_only = ON')
    return conn


def _load_close_matrix(as_of_date: str, days: int = 90) -> Optional[pd.DataFrame]:
    """读取 `as_of_date` 之前 `days` 个自然日的全市场收盘价（date × code，升序）。"""
    end = pd.Timestamp(str(as_of_date)[:10])
    start = end - pd.Timedelta(days=days)
    sql = ("SELECT k.code, k.date, k.close FROM stock_kline k "
           "LEFT JOIN stock_basic b ON b.code = k.code "
           "WHERE k.date BETWEEN ? AND ? "
           "AND (b.name IS NULL OR (b.name NOT LIKE '%ST%' AND b.name NOT LIKE '%退%')) "
           "ORDER BY k.date")
    try:
        with _connect() as conn:
            df = pd.read_sql(sql, conn, params=[start.strftime('%Y-%m-%d'),
                                                end.strftime('%Y-%m-%d')])
        if df.empty:
            return None
        df['date'] = df['date'].astype(str).str[:10]
        return df.pivot_table(index='date', columns='code', values='close').sort_index()
    except Exception:
        return None


def _index_series(index_code: str, as_of_date: str, days: int = 160) -> Optional[pd.DataFrame]:
    """指数收盘序列；`market_index_adx.trade_date` 是 **YYYYMMDD** 字符串。"""
    end = pd.Timestamp(str(as_of_date)[:10])
    start = end - pd.Timedelta(days=days)
    sql = ("SELECT trade_date, close FROM market_index_adx "
           "WHERE index_code = ? AND trade_date BETWEEN ? AND ? ORDER BY trade_date")
    try:
        with _connect() as conn:
            df = pd.read_sql(sql, conn, params=[index_code, start.strftime('%Y%m%d'),
                                                end.strftime('%Y%m%d')])
        if df.empty:
            return None
        df['trade_date'] = pd.to_datetime(df['trade_date'].astype(str).str[:8], format='%Y%m%d')
        return df.set_index('trade_date')
    except Exception:
        return None


def preload_breadth(start_date: str, end_date: str, config: Optional[Dict] = None) -> pd.DataFrame:
    """Bulk-compute breadth for a backtest range (one SQL read).

    Populates the in-process cache so `market_snapshot` / `breadth_position_cap`
    become dict lookups. Call once before a backtest loop.
    """
    cfg = dict(DEFAULT_CFG)
    cfg.update(config or {})
    end = pd.Timestamp(str(end_date)[:10])
    start = pd.Timestamp(str(start_date)[:10])
    mat = _load_close_matrix(end.strftime('%Y-%m-%d'),
                             days=int((end - start).days) + max(120, cfg['ma_period'] * 4))
    if mat is None or mat.empty:
        return pd.DataFrame()
    ma = mat.rolling(cfg['ma_period']).mean()
    v = mat.notna() & ma.notna()
    breadth = ((mat > ma) & v).sum(axis=1) / v.sum(axis=1).replace(0, np.nan)
    ma60 = mat.rolling(60).mean()
    v60 = mat.notna() & ma60.notna()
    breadth60 = ((mat > ma60) & v60).sum(axis=1) / v60.sum(axis=1).replace(0, np.nan)
    idx = _index_series(cfg['index_code'], end.strftime('%Y-%m-%d'),
                        days=int((end - start).days) + 200)
    idx_close = idx['close'].astype(float) if idx is not None else None
    rows = {}
    for d in mat.index:
        if d < start.strftime('%Y-%m-%d'):
            continue
        b = float(breadth.get(d, np.nan))
        b6 = float(breadth60.get(d, np.nan))
        snap = {'ok': bool(np.isfinite(b)), 'as_of': d, 'total': int(v.loc[d].sum()),
                'above20': int(((mat.loc[d] > ma.loc[d]) & v.loc[d]).sum()),
                'breadth': b, 'breadth60': b6, 'above60': 0,
                'index_close': np.nan, 'index_ma20': np.nan, 'index_ma60': np.nan,
                'index_dd60': np.nan, 'panic': False}
        if idx_close is not None and d in idx_close.index:
            ts = pd.Timestamp(d)
            sub = idx_close.loc[:ts]
            if len(sub) >= 20:
                snap['index_close'] = float(sub.iloc[-1])
                snap['index_ma20'] = float(sub.rolling(20).mean().iloc[-1])
                if len(sub) >= 60:
                    snap['index_ma60'] = float(sub.rolling(60).mean().iloc[-1])
                    snap['index_dd60'] = float(sub.iloc[-1] / sub.tail(60).max() - 1)
            if (np.isfinite(b) and b < cfg['panic_breadth'] and np.isfinite(snap['index_dd60'])
                    and snap['index_dd60'] < cfg['panic_dd60']):
                snap['panic'] = True
        _SERIES[d] = snap
        rows[d] = snap
    return pd.DataFrame.from_dict(rows or {}, orient='index')


def market_snapshot(as_of_date: str, config: Optional[Dict] = None) -> Dict:
    """返回某一交易日的市场广度快照。

    Returns:
        {'ok','as_of','total','above20','breadth','above60','breadth60',
         'index_close','index_ma20','index_ma60','index_dd60','panic'}
    """
    cfg = dict(DEFAULT_CFG)
    cfg.update(config or {})
    dkey = str(as_of_date)[:10]
    if dkey in _SERIES:
        return _SERIES[dkey]
    key = f"{dkey}|{cfg['ma_period']}"
    now = time.time()
    with _LOCK:
        hit = _CACHE.get(key)
        if hit and (now - hit[0] < _CACHE_TTL or dkey < pd.Timestamp.now().strftime('%Y-%m-%d')):
            return hit[1]

    out = {'ok': False, 'as_of': str(as_of_date)[:10], 'total': 0, 'above20': 0,
           'breadth': np.nan, 'above60': 0, 'breadth60': np.nan,
           'index_close': np.nan, 'index_ma20': np.nan, 'index_ma60': np.nan,
           'index_dd60': np.nan, 'panic': False}

    mat = _load_close_matrix(as_of_date, days=max(120, cfg['ma_period'] * 4))
    if mat is None or len(mat) < cfg['ma_period']:
        with _LOCK:
            _CACHE[key] = (now, out)
        return out

    ma = mat.rolling(cfg['ma_period']).mean()
    valid = mat.notna() & ma.notna()
    last = mat.index[-1]
    v = valid.loc[last]
    total = int(v.sum())
    if total:
        above = int(((mat.loc[last] > ma.loc[last]) & v).sum())
        out.update(ok=True, total=total, above20=above, breadth=above / total)
        if len(mat) >= 60:
            ma60 = mat.rolling(60).mean()
            v60 = mat.notna() & ma60.notna()
            vv = v60.loc[last]
            n60 = int(vv.sum())
            if n60:
                a60 = int(((mat.loc[last] > ma60.loc[last]) & vv).sum())
                out.update(above60=a60, breadth60=a60 / n60)

    idx = _index_series(cfg['index_code'], as_of_date)
    if idx is not None and len(idx) >= 20:
        close = idx['close'].astype(float)
        out['index_close'] = float(close.iloc[-1])
        out['index_ma20'] = float(close.rolling(20).mean().iloc[-1])
        if len(close) >= 60:
            out['index_ma60'] = float(close.rolling(60).mean().iloc[-1])
            out['index_dd60'] = float(close.iloc[-1] / close.tail(60).max() - 1)
        if (out['breadth'] < cfg['panic_breadth']
                and np.isfinite(out['index_dd60']) and out['index_dd60'] < cfg['panic_dd60']):
            out['panic'] = True

    with _LOCK:
        _CACHE[key] = (now, out)
    return out



def _recent_panic(as_of_date: str, lookback: int = 3,
                  config: Optional[Dict] = None) -> tuple:
    """是否在最近 `lookback` 个交易日内出现过恐慌（含当日）。"""
    cfg = dict(DEFAULT_CFG)
    cfg.update(config or {})
    key = f"{str(as_of_date)[:10]}|{lookback}"
    if key in _RECENT_CACHE:
        return _RECENT_CACHE[key]
    mat = _load_close_matrix(as_of_date, days=max(120, cfg['ma_period'] * 4))
    if mat is None or mat.empty:
        res = (False, [])
    else:
        ds = [str(d) for d in mat.index[-lookback - 1:]]
        hits = [d for d in ds if market_snapshot(d, cfg).get('panic')]
        res = (bool(hits), hits)
    _RECENT_CACHE[key] = res
    return res


def market_confirmed(as_of_date: str, config: Optional[Dict] = None,
                     breadth_eps: float = 0.01) -> Dict:
    """恐慌后的**确认信号**：指数上涨 或 广度回升。

    研究结论（2023-06 ~ 2026-09，恐慌反包组合）：
      · 恐慌当日直接买：胜率 50%、单笔 +1.06%、最大回撤 -15.1%；
      · 等「指数上涨 或 广度回升」：胜率 60.8%、单笔 +1.76%、最大回撤 -8.6%，
        且 2023/2024/2025/2026 每年单笔均值均为正。
    ⇒ 反转型策略建议加此确认；趋势型策略不需要。

    Returns:
        {'ok','confirmed','index_up','breadth_up','prev_date','breadth','prev_breadth'}
    """
    cfg = dict(DEFAULT_CFG)
    cfg.update(config or {})
    key = str(as_of_date)[:10]
    if key in _CONFIRM_CACHE:
        return _CONFIRM_CACHE[key]
    out = {'ok': False, 'confirmed': False, 'index_up': False, 'breadth_up': False,
           'prev_date': None, 'breadth': None, 'prev_breadth': None}
    snap = market_snapshot(as_of_date, cfg)
    if not snap.get('ok'):
        return out
    mat = _load_close_matrix(as_of_date, days=max(120, cfg['ma_period'] * 4))
    if mat is None or len(mat) < 2:
        return out
    prev = str(mat.index[-2])
    prev_snap = market_snapshot(prev, cfg)
    if not prev_snap.get('ok'):
        return out
    index_up = bool(np.isfinite(snap.get('index_close', np.nan))
                    and np.isfinite(prev_snap.get('index_close', np.nan))
                    and snap['index_close'] > prev_snap['index_close'])
    breadth_up = bool(np.isfinite(snap['breadth']) and np.isfinite(prev_snap['breadth'])
                      and snap['breadth'] > prev_snap['breadth'] + breadth_eps)
    recent_panic, panic_days = _recent_panic(as_of_date, int(cfg.get('panic_lookback_days', 3)), cfg)
    out.update(ok=True, confirmed=(index_up or breadth_up) and recent_panic,
               index_up=index_up, breadth_up=breadth_up, recent_panic=recent_panic,
               panic_days=panic_days, prev_date=prev, breadth=snap['breadth'],
               prev_breadth=prev_snap['breadth'])
    _CONFIRM_CACHE[key] = out
    return out


def breadth_position_cap(as_of_date: str, config: Optional[Dict] = None) -> Dict:
    """把广度映射成**当日仓位上限**。

    Returns:
        {'cap','rule','breadth','panic','as_of','error'}
        rule ∈ full / good / weak / zero / panic / no_data
    """
    cfg = dict(DEFAULT_CFG)
    cfg.update(config or {})
    snap = market_snapshot(as_of_date, cfg)
    if not snap['ok']:
        return {'cap': 0.0, 'rule': 'no_data', 'breadth': None, 'panic': False,
                'as_of': snap['as_of'], 'error': 'breadth unavailable'}
    b = snap['breadth']
    if snap['panic']:
        return {'cap': cfg['panic_ratio'], 'rule': 'panic', 'breadth': b,
                'panic': True, 'as_of': snap['as_of'], 'error': None}
    recent_panic, _ = _recent_panic(as_of_date, int(cfg.get('panic_lookback_days', 3)), cfg)
    if recent_panic and b < float(cfg.get('recovery_breadth', 0.35)):
        return {'cap': cfg['panic_ratio'], 'rule': 'panic_recovery', 'breadth': b,
                'panic': True, 'as_of': snap['as_of'], 'error': None}
    if b >= cfg['full']:
        rule, cap = 'full', 1.0
    elif b >= cfg['good']:
        rule, cap = 'good', 0.7
    elif b >= cfg['weak']:
        rule, cap = 'weak', 0.4
    else:
        rule, cap = 'zero', 0.0
    return {'cap': cap, 'rule': rule, 'breadth': b, 'panic': False,
            'as_of': snap['as_of'], 'error': None}


def combine_caps(adx_cap: float, breadth_cap: Dict, allow_panic_bypass: bool = True) -> Dict:
    """把 ADX 上限与广度上限合并。

    正常：`min(adx_cap, breadth_cap)`。
    恐慌（breadth < 22% 且指数回撤 >8%）：默认**绕过 ADX 上限**，只给 `panic_ratio`
    （30%）—— 否则 ADX 在暴跌末端通常为「高 ADX + 空头」⇒ 上限 0% ⇒ 永远等不到反弹。
    若只想保守，把 `allow_panic_bypass=False`。
    """
    b_cap = float(breadth_cap.get('cap') or 0.0)
    a_cap = float(adx_cap or 0.0)
    if breadth_cap.get('rule') in ('panic', 'panic_recovery') and allow_panic_bypass:
        return {'cap': b_cap, 'rule': 'panic_bypass', 'source': 'breadth',
                'breadth': breadth_cap.get('breadth'), 'detail': breadth_cap}
    cap = min(a_cap, b_cap)
    src = 'adx' if a_cap <= b_cap else 'breadth'
    return {'cap': cap, 'rule': breadth_cap.get('rule'), 'source': src,
            'breadth': breadth_cap.get('breadth'), 'detail': breadth_cap}


if __name__ == '__main__':
    import json
    d = '2026-10-20'
    print(json.dumps(market_snapshot(d), ensure_ascii=False, indent=2))
    print(json.dumps(breadth_position_cap(d), ensure_ascii=False, indent=2))
