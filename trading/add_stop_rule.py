# -*- coding: utf-8 -*-
"""★★【2026-10-09 用户要求 ✓】**加仓标的专属止损**（在现有止损之外**叠加** ✓）★★

用户原话 ✓：
  "增加**加仓标的止损规则**，在现有已有的止损规则基础上，发生过**加仓**的标的，
   如果**收益<0**，或者**从高点回落>5%**，即触发止损。"

## 口径 ✓（① ∧ (② ∨ ③) ⇒ **清仓** ✓）

| # | 条件 | 默认 | 说明 |
|---|---|---|---|
| ① | **对象** = 发生过加仓 ✓ | — | `add_count > 0` ✓；**从未加仓的标的不适用** ✗ |
| ② | **收益** < 阈值 ✓ | `0`（%） | 即用户口径"**收益<0**"✓ |
| ③ | **自高点回落** > 阈值 ✓ | `5`（%） | `(持仓期最高价 − 判定价) / 持仓期最高价 × 100` ✓ |

## ⚠️ 三条不可动摇的设计纪律 ✗✓

1. **叠加、不取代** ✓（用户原话"在现有已有的止损规则基础上"✓）：
   止盈 / 固定止损 / 移动止损 / 持仓过期 / 策略信号 **一律保留** ✓；
   本规则在优先级队列里排在**止损家族之后、「持仓过期」之前** ✓ ⇒
   只有"前面都没触发"时才轮到他 ✓，触发后 `sell_type = 'add_stop'` ✓（**留痕可辨** ✓，
   不会与 `stop_loss` / `trailing_stop` 混淆 ✓）。
2. **唯一实现** ✗✓：回测 `backtest_engine._process_sell` ✓ 与实盘
   `strategy_runner._execute_sell_operations` ✓ **共用本模块** ✓ ——
   本项目多次因"两处各写一份"✗ 而**漂移**（回测与实盘结论不一致 ✗）⇒ 刻意收敛到一处 ✓。
3. **保守取向** ✗✓：判定价 / 最高价**缺失或非法** ⇒ 对应分支**不触发** ✗
   （**绝不**因为"读不到"就误杀 ✓）；`add_count` 缺失/非法 ⇒ 视为**未加仓** ✓（不适用 ✓）；
   阈值异常 ⇒ 回退默认值 ✓（不静默变成"任意回落都卖"✗）。

## 判定用价（两侧各自与既有止损同源 ✓）

· **回测** ✓：`判定价 = T-1 收盘` ✓（`_get_stock_price(stock_code, prev_trading_day, 'close')` ✓）——
  与固定/移动止损判据同源 ✓；成交仍在 **T 日开盘** ✓（引擎既有设计 ✓）；
· **实盘** ✓：`判定价 = T 日价` ✓（收盘后运行 ✓，与移动止损同源 ✓）。

⚠️ **收益口径** ✓：沿用两侧**既有**口径 ✗✓ ——
  回测 = `return_rate`（**含成本** 佣金/过户费/印花税 ✓）；实盘 = `profit_rate × 100`（**不含成本** ✓）。
  本模块**只接收已算好的百分比** ✓，不自行换算价格 ✗ ⇒ 与两侧既有止损**同源** ✓、
  不会出现"同一持仓在回测/实盘被两套算法算出不同收益"✗。

⚠️ **"高点"口径** ✓（★ 2026-10-09 用户明确 ✓，与本文件初版**不同** ✗→✓）：
  用户原话 ✓："**高点为最后一次加仓后的最高点，含加仓当天**" ✓
  ⇒ 窗口 = **[最后加仓日, 判定价日]**（**闭区间** ✓，**两端都含** ✓）。
  ⚠️ 与移动止损的"持仓期最高价（**不含建仓日** ✓）"**刻意不同** ✗✓：
    · **建仓日要排除** ✗ —— 其高点可能形成于**实际成交之前** ✓（移动止损既有口径 ✓）；
    · **加仓当天要包含** ✓ —— 用户 2026-10-09 明确"**含加仓当天**"✓。
  ⚠️ **`last_add_date` 缺失** ✗（历史持仓 / 实盘账本未同步 ✓）⇒
    ★★ **不做这条回撤判定** ✗✓（★ 2026-10-09 用户明确 ✓：
    "**读不到加仓日就不做这条回撤判定**"✓）——**绝不**退化成
    "建仓以来最高价"之类的**猜测口径** ✗（那等于把"回撤>5%"悄悄换成另一条规则 ✗）。
    ⚠️ 此时 **收益分支照常生效** ✓（"收益<0"**不依赖**加仓日 ✓），只有回撤分支被**跳过** ✗，
      且 `reason` 会写清原因 ✓（**不静默** ✗✓）。
    ⚠️ 同理 ✓：窗口 `[最后加仓日, 判定价日]` **内无行情数据**（停牌 / 缓存缺行 ✓）
      ⇒ 也算"算不出" ⇒ **一样跳过回撤分支** ✗ ✓ ——
      本模块只有**一条**口径 ✗✓：**回撤必须由"最后加仓日以来"那一段窗口算出** ✓。
  ⚠️ 本口径的**唯一实现** = `reference_high()` ✓（回测与实盘共用 ✓）；两侧只负责
    各自把**行情表**传进来 ✓（回测 = `stock_data_cache` ✓ / 实盘 = `holding_df` ✓）。
"""
import logging
import math
from typing import Dict, Optional

import pandas as pd

logger = logging.getLogger(__name__)

#: ★★ 开关 ✓（**默认「否」= 不启用** ✗→✓ ★★）
#   用户原话 ✓（2026-10-10）："**前端去除加仓标的止损的相关设置，默认为否，不启用**" ✓
#   ⇒ ① **默认关** ✓（本常量 = `False` ✓）：未显式打开 ⇒ 本规则**完全不参与** ✓；
#      ② **前端已无设置项** ✓（3 个控件已删 ✓，见 `web/templates/index.html` ✓）；
#         并**同步从 `backtest_config_store.EXTRA_KEYS` 注销** ✓ —— 否则
#         `TestExtraKeysAllHaveFrontendControls` 会因"**有键无控件**"✗ 当场红 ✓
#         （那两个穷尽测试按 `EXTRA_KEYS` 参数化 ✓ ⇒ 注销即自动收敛 ✓）。
#      ③ **功能仍可用** ✓（只是不默认启用 ✓）：要启用手改
#         `config/backtest_engine_config.yaml` 的 `backtest:` 节写 `enable_add_stop: true` ✓
#         —— 引擎经 `merge_backtest_defaults()` **全量读 yaml** ✓ ⇒ 照旧生效 ✓。
#   ⚠️ 模块**不删** ✗：唯一实现（`reference_high()` ✓ / `add_position_stop_gate()` ✓）
#     仍被回测与实盘**共用** ✓ ⇒ 删掉就再也做不了 A/B ✗✓。
DEFAULT_ENABLE_ADD_STOP = False
#: ★ 收益阈值（%）✓ —— `收益 < 本值` ⇒ 触发 ✓（默认 `0` ⇒ 即用户口径"**收益<0**"✓）
DEFAULT_ADD_STOP_RETURN_THRESHOLD = 0.0
#: ★ 自高点回落阈值（%）✓ —— `回落 > 本值` ⇒ 触发 ✓（默认 `5` ⇒ 即"**回落>5%**"✓）
DEFAULT_ADD_STOP_DRAWDOWN_PCT = 5.0

#: 卖出原因类型 ✓（回测落库 `backtest_trade.sell_type` ✓ / 实盘 signals `sell_type` ✓）
SELL_TYPE_ADD_STOP = 'add_stop'


def _as_bool(value, default: bool) -> bool:
    """宽松布尔解析 ✓（`None`/空串/不识别 ⇒ **default** ✓，**绝不**抛异常 ✗）"""
    if value is None:
        return default
    if isinstance(value, bool):
        return value
    if isinstance(value, str):
        s = value.strip().lower()
        if not s:
            return default
        if s in ('1', 'true', 'yes', 'on', 'y'):
            return True
        if s in ('0', 'false', 'no', 'off', 'n'):
            return False
        return default
    if isinstance(value, (int, float)):
        return bool(value)
    return default


def _as_float(value, default: float) -> float:
    """宽松浮点解析 ✓（`None`/空串/非法/非有限 ⇒ **default** ✓）"""
    if value is None or (isinstance(value, str) and not value.strip()):
        return default
    try:
        v = float(value)
    except (TypeError, ValueError):
        return default
    return v if math.isfinite(v) else default


def _as_int(value, default: int = 0) -> int:
    """宽松整数解析 ✓（`None`/空串/非法 ⇒ **default** ✓）"""
    if value is None or (isinstance(value, str) and not value.strip()):
        return default
    try:
        return int(float(value))
    except (TypeError, ValueError):
        return default


def _as_optional_float(value) -> Optional[float]:
    """解析为"可缺"的浮点 ✓（**缺失/非法/非有限 ⇒ `None`** ✓ —— 供"保守不触发"用 ✓）"""
    if value is None or (isinstance(value, str) and not value.strip()):
        return None
    try:
        v = float(value)
    except (TypeError, ValueError):
        return None
    return v if math.isfinite(v) else None


def resolve_add_stop_config(config: Optional[Dict] = None) -> Dict:
    """★ 读取三键 ✓（**唯一入口** ✓，回测/实盘共用 ✓）

    键 ✓（均在 `config/backtest_engine_config.yaml` 的 `backtest:` 节 ✓，**单位 = %** ✓，
    与同族 `trailing_drawdown_pct` ✓ 一致）：

    | 键 | 默认 | 语义 |
    |---|---|---|
    | `enable_add_stop` ✓ | `false` ★ | 总开关 ✓（**默认否 = 不启用** ✓，2026-10-10 用户口径 ✓；`true` ⇒ 启用 ✓） |
    | `add_stop_return_threshold` ✓ | `0` | 收益（%）**< 本值** ⇒ 触发 ✓ |
    | `add_stop_drawdown_pct` ✓ | `5` | 自高点回落（%）**> 本值** ⇒ 触发 ✓；**`<=0` ⇒ 关闭该分支** ✓ |

    ⚠️ `add_stop_drawdown_pct <= 0` ⇒ **关闭回撤分支** ✗✓（而非"任何回落都卖"✗ ——
      后者在数学上几乎必然触发，不可能是本意 ✓）。
    """
    cfg = dict(config or {})
    return {
        'enabled': _as_bool(cfg.get('enable_add_stop'), DEFAULT_ENABLE_ADD_STOP),
        'return_threshold': _as_float(cfg.get('add_stop_return_threshold'),
                                      DEFAULT_ADD_STOP_RETURN_THRESHOLD),
        'drawdown_pct': _as_float(cfg.get('add_stop_drawdown_pct'),
                                  DEFAULT_ADD_STOP_DRAWDOWN_PCT),
    }


def drawdown_from_high_pct(highest_price, judge_price) -> Optional[float]:
    """自高点回落（%）✓ = `(最高价 − 判定价) / 最高价 × 100` ✓

    ⚠️ 任一值**缺失/非法/≤0** ⇒ 返回 `None` ✓（= **无法判定** ✓ ⇒ 调用方**不触发** ✓，保守 ✓）；
      判定价**高于**最高价（理论上不该发生 ✓）⇒ 返回**负数** ✓（不满足 `> 阈值` ⇒ 不触发 ✓）。
    """
    hi = _as_optional_float(highest_price)
    px = _as_optional_float(judge_price)
    if hi is None or px is None or hi <= 0 or px <= 0:
        return None
    return (hi - px) / hi * 100.0


def _norm_date8(value) -> Optional[str]:
    """日期归一为 `'YYYYMMDD'` ✓（认 `date`/`datetime` ✓ / `'2026-10-09'` ✓ / `'20261009'` ✓）

    无法识别 ⇒ `None` ✓（⇒ 上层按"无法判定"处理 ✓ ⇒ **不触发** ✓，保守 ✓）。
    """
    if value is None:
        return None
    _fmt = getattr(value, 'strftime', None)
    if callable(_fmt):
        try:
            return value.strftime('%Y%m%d')
        except (TypeError, ValueError, AttributeError):
            return None
    s = str(value).strip().replace('-', '').replace('/', '').replace('.', '')
    return s[:8] if len(s) >= 8 and s[:8].isdigit() else None


def highest_high_in_window(df, start_date, end_date) -> Optional[float]:
    """★ 行情表 `df` 中 **[start_date, end_date] 闭区间**（**两端都含** ✓）的最高价 ✓

    Args:
        df: 需含 `'date'`（`'YYYY-MM-DD'` 或 `'YYYYMMDD'` ✓）与 `'high'` 列 ✓
        start_date / end_date: **闭区间**端点 ✓（**端点都算在内** ✗✓）

    ⚠️ **保守取向** ✗✓：`df` 为空 / 缺列 / 日期非法 / 区间反了 / 区间内无数据
      ⇒ 一律 **`None`** ✓（= "无法判定" ✓ ⇒ 上层**不触发** ✓，**绝不误杀** ✓）。
    """
    if df is None or getattr(df, 'empty', True):
        return None
    _cols = getattr(df, 'columns', None)
    if _cols is None or 'date' not in _cols or 'high' not in _cols:
        return None
    s, e = _norm_date8(start_date), _norm_date8(end_date)
    if s is None or e is None or s > e:
        return None
    try:
        # 向量化归一（一次 O(n) ✓，回测卖出是逐票逐日 ⇒ 不能写 Python 循环 ✗）
        col = (df['date'].astype(str)
               .str.replace('-', '', regex=False)
               .str.replace('/', '', regex=False)
               .str.slice(0, 8))
        sub = pd.to_numeric(df.loc[(col >= s) & (col <= e), 'high'],
                            errors='coerce').dropna()
    except Exception as ex:      # 任何异常 ⇒ 按"无法判定" ✓（绝不抛 ✗：热路径 ✓）
        logger.warning(f'【加仓标的止损】取区间最高价失败 ✗({ex}) ⇒ 按"无法判定"保守处理 ✓')
        return None
    if sub.empty:
        return None
    v = float(sub.max())
    return v if (math.isfinite(v) and v > 0) else None


def reference_high(df, last_add_date, until_date) -> Dict:
    """★★【2026-10-09 用户要求 ✓】**参照高点**的唯一口径实现 ✓（回测/实盘共用）★★

    用户原话 ✓："**高点为最后一次加仓后的最高点，含加仓当天**" ✓

    ⇒ **只有一条路径** ✗✓：**[最后加仓日, until_date] 闭区间**的最高价 ✓
      （**含加仓当天** ✓；**含两端** ✓）。

    ⚠️⚠️ **刻意不做任何"回退/猜测"** ✗✓（★ 用户 2026-10-09 明确 ✓：
      "**读不到加仓日就不做这条回撤判定**"✓）：
      · `last_add_date` **缺失** ⇒ `high = None` ✓（⇒ 上层**跳过回撤分支** ✗）；
      · 窗口内**无行情数据**（停牌 / 缓存缺行 ✓）⇒ 同样 `high = None` ✓；
      · **绝不**退化成"建仓以来最高价"之类的另一条规则 ✗
        （那会让"从高点回落>5%"悄悄变成别的口径 ✗，**不可预期** ✗）。
      ⚠️ 注意 ✓：这只影响**回撤**分支 ✓；"**收益<0**"分支**不依赖**加仓日 ✓
        ⇒ 缺失时**照常判定** ✓（见 `add_position_stop_gate` ✓）。

    Args:
        df: 行情表 ✓（需含 `'date'` + `'high'` ✓ —— 回测传 `stock_data_cache` ✓ /
            实盘传 `holding_df` ✓）
        last_add_date: **最后一次加仓日** ✓（`date` ✓ / `'2026-10-09'` ✓ / `'YYYYMMDD'` ✓；
            缺失 ⇒ `None` ✓ ⇒ **本判定不成立** ✓）
        until_date: 判定截止日 ✓（回测 = **T-1** ✓；实盘 = **T 日** ✓）—— **含** ✓

    Returns:
        `{'high': float|None, 'source': …}` ✓
        `source` ∈ `'since_last_add'`（**唯一生效路径** ✓）/ `'none'`（**算不出 ⇒ 跳过回撤** ✓）
        —— 供日志自证 ✓（"这次的高点到底按什么算的"一眼可辨 ✓）
    """
    h = highest_high_in_window(df, last_add_date, until_date)
    if h is not None:
        return {'high': h, 'source': 'since_last_add', 'last_add_date': last_add_date}
    return {'high': None, 'source': 'none', 'last_add_date': last_add_date}


def add_stop_applicable(add_count, config: Optional[Dict] = None) -> bool:
    """★ **轻量前置** ✓（热路径用 ✓）：开关开 ✓ **且** 曾加仓 ✓

    ⚠️ 与 `add_position_stop_gate(...)['apply']` **同义** ✓ —— 抽出来的**唯一目的**是
      **避免在"不适用"的持仓上白算最高价** ✗✓（回测卖出循环是**逐票逐日** ✗，
      实测 `highest_high_in_window` 每次要扫一遍该股行情 ✓ ⇒ 能省则省 ✓）。
    """
    if not resolve_add_stop_config(config)['enabled']:
        return False
    return _as_int(add_count, 0) > 0


def add_position_stop_gate(return_rate, highest_price, judge_price, add_count,
                           config: Optional[Dict] = None) -> Dict:
    """★★【2026-10-09 用户要求 ✓】**加仓标的专属止损判定** ✓（**纯函数** ✓ 可单测 ✓）★★

    Args:
        return_rate: 收益（%）✓ —— 回测传 `return_rate`（含成本 ✓）/ 实盘传 `profit_rate*100` ✓
            （`None`/非法 ⇒ 收益分支**不判定** ✓，回撤分支照常 ✓）
        highest_price: **持仓期最高价**（不含建仓日 ✓，与移动止损同源 ✓）
        judge_price: 判定用价 ✓（回测 = T-1 收盘 ✓；实盘 = T 日价 ✓）
        add_count: **已加仓次数** ✓（`>0` 才适用 ✓；缺失/非法 ⇒ 视为 0 ✓）

    Returns:
        dict ✓ —— **全字段都给** ✓（便于日志自证与单测 ✓）：

        | 键 | 含义 |
        |---|---|
        | `enabled` ✓ | 总开关真值 ✓ |
        | `apply` ✓ | **是否适用**（= 开关开 ∧ 曾加仓 ✓） |
        | `stop` ✓ | **是否触发止损** ✓（`True` ⇒ 调用方清仓 ✓） |
        | `reason` ✓ | 人话原因 ✓（触发/不触发**都**给 ✓，便于排查 ✓） |
        | `branch` ✓ | 触发的分支 ✓：`'return'` / `'drawdown'` / `''` ✓ |
        | `add_count` ✓ | 生效的加仓次数 ✓ |
        | `return_rate` / `return_threshold` ✓ | 收益分支的实际值与阈值 ✓ |
        | `drawdown_pct` / `drawdown_limit` ✓ | 回撤分支的实际值与阈值 ✓（无法判定 ⇒ `None` ✓） |
    """
    r = resolve_add_stop_config(config)
    n = _as_int(add_count, 0)
    rr = _as_optional_float(return_rate)
    dd = drawdown_from_high_pct(highest_price, judge_price)

    out = {
        'enabled': r['enabled'],
        'apply': False,
        'stop': False,
        'reason': '',
        'branch': '',
        'add_count': n,
        'return_rate': rr,
        'return_threshold': r['return_threshold'],
        'drawdown_pct': dd,
        'drawdown_limit': r['drawdown_pct'],
    }

    # ① 开关 ✓
    if not r['enabled']:
        out['reason'] = '加仓标的止损：**开关关闭** ✓（按旧行为 ✓）'
        return out
    # ① 对象 ✓：必须"发生过加仓" ✓
    if n <= 0:
        out['reason'] = '加仓标的止损：**未发生过加仓** ✗ ⇒ 本规则不适用 ✓'
        return out
    out['apply'] = True

    # ② 收益分支 ✓（阈值默认 0 ⇒ "收益<0" ✓）
    if rr is not None and rr < r['return_threshold']:
        out['stop'] = True
        out['branch'] = 'return'
        out['reason'] = (f'加仓标的止损：收益 **{rr:.2f}%** < 阈值 '
                         f'{r["return_threshold"]:g}% ✓（已加仓 {n} 次 ✓）')
        return out

    # ③ 回撤分支 ✓（阈值默认 5 ⇒ "回落>5%" ✓；`<=0` ⇒ 关闭 ✓）
    if r['drawdown_pct'] > 0 and dd is not None and dd > r['drawdown_pct']:
        out['stop'] = True
        out['branch'] = 'drawdown'
        out['reason'] = (f'加仓标的止损：自高点回落 **{dd:.2f}%** > 阈值 '
                         f'{r["drawdown_pct"]:g}% ✓（已加仓 {n} 次 ✓）')
        return out

    # 未触发 ✓ —— 原因尽量给全 ✓（缺数据的要**说出来** ✗，不能让人以为"判过了没问题" ✓）
    if rr is None and dd is None:
        out['reason'] = ('加仓标的止损：**无法判定** ✗（收益 与 "最后加仓日以来最高价" '
                         '都不可用）⇒ 不触发 ✓')
    else:
        _bits = []
        if rr is not None:
            _bits.append(f'收益 {rr:.2f}% ≥ {r["return_threshold"]:g}%')
        else:
            _bits.append('收益不可用 ✗')
        if r['drawdown_pct'] <= 0:
            _bits.append('回撤分支**未启用** ✗')
        elif dd is None:
            # ★ 用户 2026-10-09 ✓："读不到加仓日就不做这条回撤判定" ✓
            #   ⇒ **不做猜测口径** ✗（不退回"建仓以来最高价"✗）；窗口内无数据 ⇒ 同样跳过 ✓
            _bits.append('回落不可用 ✗（未按"最后加仓日以来"算出 ⇒ **不做回撤判定** ✓）')
        else:
            _bits.append(f'回落 {dd:.2f}% ≤ {r["drawdown_pct"]:g}%')
        out['reason'] = '加仓标的止损：未触发 ✓（' + '；'.join(_bits) + '）'
    return out
