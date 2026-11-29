# -*- coding: utf-8 -*-
"""★★ 买入前「**高位九转**」过滤 ✓（2026-10-07 用户要求 ✓）★★

用户原话 ✓："**在回测买入前增加九转过滤，即如果某只买入的股票如果当日出现高位九转
（包括 8 转及以上），拒绝买入**" ✓

## 一、口径（**复用唯一实现** ✗✓）

- 九转计算**一律走** `utils.td_sequential.compute_td_marks` ✓ —— 这是全仓库**唯一**
  的 TD Sequential 实现 ✓（前端 K 线标注 ✓、`LowTD9Strategy` ✓、`超跌反弹` ✓ **同源** ✓）
  ⇒ 本模块**绝不另写一套** ✗（否则"图上画的"与"按它拒的"会不一致 ✗ = 本项目大忌 ✓）。
- ★ 关键 ✓：必须传 `only_complete=False` ✗✓ —— 该函数**默认只保留"完整 9 转"** ✗，
  而用户要求**含 8 转** ⇒ 必须保留**中间计数** ✓（`seq` 就是 1..9 的序号 ✓）。

## 一之二、★★【2026-10-13 用户要求 ✓】**拦截 = 两条取或** ✗→✓ ★★

用户原话 ✓："**九转拦截改为信号当日九转>=8 或者买入前三个交易日内存在九转=9**" ✓

| 条 | 判据 ✓ | 说明 ✓ |
|---|---|---|
| ① | **判定那根**（实盘=信号日当天 ✓／回测=前一根 ✓）`seq >= 阈值`（默认 **8** ✓） | 原有口径 ✓ 不变 |
| ② | **买入前 3 个交易日内**（**含**判定那根 ✓）存在**完整九转 `seq == 9`** ✓ | **本次新增** ✓ |

⚠️ ② 的窗口**随口径自动平移** ✗✓（**绝不引入前视** ✗）：
- **回测** ✓（判"前一根" ⇒ `idx=1` ✓）：窗口 = **T−1 / T−2 / T−3** ✓（买入在执行日 T ✓）；
- **实盘** ✓（判"信号日" ⇒ `idx=0` ✓）：窗口 = **T / T−1 / T−2** ✓（买入在 T+1 ✓）
  ⇒ 两者**都恰是"买入前三个交易日"** ✓✓。
⚠️ ② 只用**绝对 9** ✓（与 ① 的阈值**无关** ✗ —— 阈值改成 5 或 9 都不影响 ② ✓）；
⚠️ ② **只加严** ✗✓（它只**多拦**，绝不放过 ① 会拦的 ✓）；窗口天数 = `DEFAULT_HIGH_TD9_WINDOW_DAYS`（**3** ✓）。

## 二、"高位"= **顶部 `Setup` 与 顶部 `Countdown` 均拦截** ✓（★ 2026-10-08 晚 用户口径 ✓）

`compute_td_marks` 产四条线 ✓：`buy_setup`/`buy_countdown`（**底部/低位** ✗）与
`sell_setup`/`sell_countdown`（**顶部/高位** ✓）。
- ★★【2026-10-08 晚 用户要求 ✓（现行 ✓）】**两条顶部线都拦** ✗→✓
  · 用户原话 ✓："**顶部 Setup和顶部 Countdown 均拦截**" ✓
    ⇒ **两条顶部线取最大序号 ✓ ≥ 阈值 ⇒ 拒** ✗（命中哪条写进 `type=` ✓）；
  · ⚠️ 命中哪条**必须写进日志** ✓（`type=sell_setup` / `type=sell_countdown` ✓）
    ⇒ 排查"图上有 9、闸门却放行"时一眼看出**凭哪条线判的** ✓（那正是 10-08 的教训 ✓）；
    ⚠️ 实测两条线**同一根互斥** ✗✓（`sell_setup` 只在 Countdown 未激活时累计 ✓）
    ⇒ 故**不另设**"另一条线序号"字段 ✓（否则就是"**配了没人读**"✗）；
  · ⚠️ 被**取消**的 Countdown（`cancelled=True` ✓）**不计** ✗✓（未完成 ⇒ 不构成九转 ✓）。
- ⚠️ **低位九转（买入线）一律不触发** ✗✓ —— 那是买点信号 ✓，拒它就荒诞了 ✗。

### ⚠️ 沿革 ✓（本口径**四改** ✓，如实留档 ✗→✓；下列 1、3 均**非现行** ✓）
1. 10-08 初版：**只认 `sell_setup`** ✗ ⇒ `603073` 的 **09-30 Countdown 9 转**被漏判 ✗
   ⇒ "**图上有 9、闸门却放行**"✗（用户实测报障 ✓）；
2. 10-08 修正：**两条顶部线取最大** ✓（`sell_setup ∪ sell_countdown` ✓）；
3. 10-08 晚（短暂）：按用户要求**只拦 `sell_countdown`** ✗（顶部 Setup 一度被排除 ✗）；
4. **10-08 晚（现行 ✓）**：用户定稿 **"顶部 Setup 和顶部 Countdown 均拦截"** ✓
   ⇒ **回到 2 的口径** ✓（两条线取最大 ✓）。

## 三、时点（**与 ADX 闸门同一呼吸** ✗✓）

- 判定用**哪一根**由 `resolve_td9_use_signal_day(config)` 决定 ✓，而它**直接委托**
  `trading.index_adx_filter.resolve_cap_use_signal_day` ✓ ⇒
  **个股九转 ✓ 与 大盘档位 ✓ 与 个股 ADX ✓ 三者用同一时点** ✓✓（同一实现、同一键序 ✓）；
- **实盘** ✓（默认注入 `True` ✓）：用**信号日当天**那根 ✓（收盘后决策 ✓、**T+1 成交** ✓ ⇒ 非前视 ✓）；
- **回测** ✓：由 `backtest_gate_config()` **硬钉"前一根"** ✓（执行日 T **开盘成交** ⇒
  当天收盘的九转尚不存在 ✗）⇒ 若允 yaml 开成"当天" ⇒ **前视** ✗✗ ⇒ 必须钉 ✓。

## 四、适用范围（★ 2026-10-08 晚 用户口径 ✓：**买入一律拦 = 首仓 ✓ + 加仓 ✓**）

用户原话 ✓："**九转拦截仍然改回买入均拦截，包括加仓**" ✓ ⇒ 由**接线位置**实现 ✓
（**不在本模块内加分支** ✗）：
⚠️ 沿革 ✗✓：10-07"加仓也算" ✗→✓ ⇒ 10-08 上午"只拦首仓" ✗ ⇒ **10-08 晚改回"买入均拦"** ✓
  ⇒ 九转块与 **ADX 闸门同级** ✓（`existing_pos` 有无**都判** ✓）。

| 场景 ✓ | 是否评估九转 ✓ | 依据 ✓ |
|---|---|---|
| **回测首仓** ✓（`existing_pos is None` ✓） | **是** ✓ | 块在 `existing_pos` 判断**之外** ✓（`backtest_engine` / `regime_backtest_engine` ✓） |
| **回测加仓** ✓ | **是** ✓ | 同上 ✓（与 ADX 闸门同级 ✓ ⇒ 加仓也过闸 ✓） |
| **实盘首仓** ✓（`trade_type != 'add'` ✓） | **是** ✓ | 块在"首仓/加仓"分流**之外** ✓（`strategy_runner` ✓） |
| **实盘加仓** ✓ | **是** ✓ | 同上 ✓（`add_entry_gate` 同一段之后 ✓） |
| ★ **选股 / 入池阶段** ✗ | **否** ✗✓ | ★【2026-10-08 用户口径 ✓】"**九转过滤时机不对，应该在最后出信号之前验证，
**不应该影响入池**" ✓ ⇒ 该阶段**已无**九转闸门 ✗（与回测**从来如此** ✓ 一致 ✓）|
| ★ **三处的时机** | 一律**只在"出买入信号之前"**（涨/仓/加仓统一 ✓） | 回测两处 = 买入循环内 ✓；实盘 = `_execute_buy_operations` 内 ✓
⇒ 被拒者 **不出信号** ✓ 但 **仍在候选池中** ✓（次日九转回落可自动恢复 ✓）|

⚠️ 因此本模块**没有** `is_add` 参数 ✗✓（范围纯由调用处决定 ✓，由源码守卫锁死 ✓）。

## 五、返回值范式（与 `stock_adx_filter` 对齐 ✓）

`high_td9_gate(...) -> {'passed', 'reason', 'skipped', 'seq', 'date',
                        'threshold', 'use_signal_day', 'type'}` ✓
- `passed=False` ⇒ 拒绝买入 ✓（`seq >= threshold` ✓）；
- ⚠️ **缺数据 ⇒ 放行** ✓（**与 ADX 闸门相反** ✗✓ —— 这里刻意"不拦"：九转是
  **辅助排除** ✓，数据不足（新股/缺列）时**不构成"高位九转"的证据** ✓，
  拦了会把"没数据"变成"不能买" ✗ ⇒ 那不是用户要的 ✓；且日志会写明"未判定" ✓ 不静默 ✓）。
"""
import logging
from typing import Dict, Optional

logger = logging.getLogger(__name__)

#: 开关默认值 ✓ —— **默认为真** ✓（用户本次要求即为默认行为 ✓）；yaml 可一键关 ✓
DEFAULT_ENABLE_HIGH_TD9_FILTER = True
#: 阈值默认 **8** ✓（用户口径：**8 转及以上即拒** ✓；设 9 ⇒ 只拒"完整九转" ✓）
DEFAULT_HIGH_TD9_THRESHOLD = 8

#: ★★【2026-10-13 用户要求 ✓】**回看窗口 = 3 个交易日** ✗→✓ ★★
#:   用户原话 ✓："**九转拦截改为信号当日九转>=8 或者买入前三个交易日内存在九转=9**" ✓
#:   ⇒ 判据**两条取或** ✓：
#:     ① **判定那根**（信号当日 ✓）的顶部九转 `seq >= 阈值`（默认 8 ✓）；
#:     ② **买入前 3 个交易日内**（**含**判定那根 ✓）存在**完整九转 `seq == 9`** ✓。
#:   ⚠️ "买入前三个交易日"的**确切窗口**（随口径自动平移 ✓，**不引入前视** ✗✓）：
#:     · **回测** ✓（判"前一根" `idx=1` ✓）：窗口 = `idx/idx+1/idx+2` = **T−1 / T−2 / T−3** ✓
#:       （买入发生在执行日 T ✓ ⇒ 正是"买入前三个交易日"✓）；
#:     · **实盘** ✓（判"信号日" `idx=0` ✓）：窗口 = `0/1/2` = **T / T−1 / T−2** ✓
#:       （买入在 T+1 ✓ ⇒ 同样恰是"买入前三个交易日"✓）。
#:   ⚠️ 窗口**只加严** ✗✓：② 只会**多拦**，绝不放过任何 ① 会拦的 ✓（保守方向 ✓）。
DEFAULT_HIGH_TD9_WINDOW_DAYS = 3
#: ② 的判据是**绝对 9** ✓（用户原话"存在九转**=9**"✓ —— 与 ① 的阈值**无关** ✗：
#:   即便把阈值调成 9 ✓、或调成 5 ✓，② 永远只认"完整九转"✓）。
TD9_FULL_SEQ = 9

#: ★★【2026-10-08 晚 用户口径 ✓（定稿 ✓）】**高位 = 顶部两条线都拦** ✗→✓
#:   · `sell_setup`     = 顶部 **Setup**（连续 N 根 `close > close[i-4]` ✓；序号 1..9 ✓）
#:   · `sell_countdown` = 顶部 **Countdown**（累计 N 根 `close >= close[i-2]` ✓；序号 1..9 ✓）
#:     ⇒ ★ 用户原话："**顶部 Setup和顶部 Countdown 均拦截**" ✓ ⇒ **取两者最大序号** ✓
#:       ⇒ 与 K 线图上标注的九转**一致** ✓（图上标了 9 就一定拦 ✓）。
#:   ⚠️ 沿革 ✓：初版只认 Setup ✗（漏判 `603073` 的 Countdown 9 ✗）⇒ 两条线都算 ✓
#:     ⇒ 中途一度按用户要求"只拦 Countdown" ✗ ⇒ **本版定稿回到"两条线都拦"** ✓。
_SELL_SETUP = 'sell_setup'
_SELL_COUNTDOWN = 'sell_countdown'
#: ★ 两条顶部线**都**触发拦截 ✓（取最大序号 ✓）
_HIGH_TYPES = (_SELL_SETUP, _SELL_COUNTDOWN)

_ENGINE_YAML_CACHE: Dict = {}


def _load_engine_yaml() -> Dict:
    """读回测/实盘共用配置 ✓（与 `stock_adx_filter` 同源 ✓；进程内缓存 ✓）"""
    from utils.backtest_mode import load_engine_yaml
    return load_engine_yaml()


def _resolve(config: Optional[Dict], key: str, default):
    from utils.backtest_mode import effective
    return effective(key, config, _load_engine_yaml(), default)


def is_high_td9_filter_enabled(config: Optional[Dict] = None) -> bool:
    """开关 ✓：`enable_high_td9_filter`（默认 **True** ✓）"""
    return bool(_resolve(config, 'enable_high_td9_filter',
                         DEFAULT_ENABLE_HIGH_TD9_FILTER))


def resolve_high_td9_threshold(config: Optional[Dict] = None) -> int:
    """阈值 ✓：`high_td9_threshold`（默认 **8** ✓ = 用户口径"8 转及以上" ✓）

    ⚠️ 非法值（非整数 / < 5 / > 9 ✓）⇒ **回落默认 8** ✓（不抛 ✗，但打 WARNING ✓）。
    """
    raw = _resolve(config, 'high_td9_threshold', None)
    if raw is None or raw == '':
        return DEFAULT_HIGH_TD9_THRESHOLD
    try:
        v = int(float(raw))
    except (TypeError, ValueError):
        logger.warning(f'[TD9] high_td9_threshold 非法（{raw!r}）⇒ 回落默认 '
                       f'{DEFAULT_HIGH_TD9_THRESHOLD} ✓')
        return DEFAULT_HIGH_TD9_THRESHOLD
    # TD 序号天然 1..9 ✓；5 以下拦不住任何东西（等于关闭 ✓）、9 以上不存在 ✓
    if v < 5 or v > 9:
        logger.warning(f'[TD9] high_td9_threshold={v} 越界（应 5~9）⇒ 回落默认 '
                       f'{DEFAULT_HIGH_TD9_THRESHOLD} ✓')
        return DEFAULT_HIGH_TD9_THRESHOLD
    return v


def resolve_td9_use_signal_day(config: Optional[Dict] = None) -> bool:
    """★★【2026-10-07 ✓】**九转判定用哪一根** —— **直接委托 ADX 的解析器** ✗✓ ★★

    ⚠️ 为什么必须**复用**而不是自己写 ✗✓（这是上一轮审计的血泪 ✓）：
      先前个股/大盘各写一份解析器 ✗ ⇒ 键集合与顺序不同 ⇒ **时点分叉** ✗✗。
      ⇒ 现在**三处（大盘档位 ✓ / 个股 ADX ✓ / 个股九转 ✓）共用同一实现** ✓
        ⇒ 结构上**不可能**再分叉 ✓✓。

    ⚠️ 导入失败时的兜底 ✓：取 **`False`（前一根）** ✗✓ —— 宁可口径更严 ✓，
      也绝不因一次导入异常而**悄悄**换成"用当天"✗（那会改变实盘成交口径 ✗）。
    """
    try:
        from trading.index_adx_filter import (
            resolve_cap_use_signal_day as _shared)
        return bool(_shared(config))
    except Exception:
        logger.debug('[TD9] 复用共享时点解析器失败 ⇒ 回退"前一根"口径 ✓', exc_info=True)
        try:
            raw = _resolve(config, 'index_cap_use_signal_day', None)
        except Exception:
            raw = None
        if raw is None or raw == '':
            return False
        return (bool(raw) if not isinstance(raw, str)
                else raw.strip().lower() in ('1', 'true', 'yes', 'on', '是', '开'))


def _sorted_desc(df):
    """统一成 `compute_td_marks` 要求的**倒序**（index=0 最新 ✓）

    ⚠️ 调用方（回测/实盘）传的 `df_to_date` 已是倒序 ✓，但**不假设** ✗ ——
      有些取数路径会返回升序 ✓ ⇒ 用首末日期判断 ✓ 不一致就排序 ✓（含 date 列时 ✓）。
    """
    if df is None or len(df) == 0:
        return df
    if 'date' not in getattr(df, 'columns', []):
        return df                       # 无 date ⇒ 只能按调用方给的方向用 ✓
    try:
        first, last = str(df['date'].iloc[0])[:10], str(df['date'].iloc[-1])[:10]
        if first < last:                # 首 < 末 ⇒ 升序 ⇒ 翻成倒序 ✓
            return df.sort_values('date', ascending=False).reset_index(drop=True)
    except Exception:
        pass
    return df


def high_td9_gate(df, stock_code: Optional[str] = None,
                  config: Optional[Dict] = None,
                  include_signal_day: bool = False) -> Dict:
    """★★ 买入前「**高位九转**」闸门 ✓（`seq >= threshold` ⇒ 拒绝 ✓）★★

    Args:
        df: 该股 K 线（含 `close` ✓ 建议含 `date` ✓；**倒序/升序都可** ✓ 内部会归一 ✓）
        stock_code: 仅用于日志 ✓（不参与判定 ✓）
        config: 回测/实盘配置 ✓（含 `_gate_cfg` 那种"被钉过时点"的 ✓）
        include_signal_day:
            `True`  ⇒ 判定**信号日当天**那根 ✓（**实盘** ✓，见模块文档 ✓）；
            `False` ⇒ 判定**信号日的前一根** ✓（**回测** ✓，防前视 ✓）。

    Returns:
        dict:
          `passed`  ✓ `False` ⇒ **拒绝买入** ✓
          `reason`  ✓ 人话理由（带 `seq`/阈值/日期 ✓，**不留白** ✗）
          `skipped` ✓ 未启用 / 数据不足 ⇒ `True` ✓（⚠️ 未启用时 `passed=True` ✓）
          `seq`     ✓ 判定那根的**顶部九转序号** ✓（`sell_setup` **与** `sell_countdown`
                      取**最大** ✓；★ 现行口径：**两条都拦** ✓）
          `seq_window` ✓ **买入前 3 个交易日内**（含判定那根 ✓）顶部九转的**最大**序号 ✓
          `window_days` ✓ 实际纳入的交易日数 ✓（正常 = **3** ✓；缺 `date` 列 ⇒ 0 ✓ 不静默 ✓）
          `hit9_date` ✓ 窗口内**完整九转（9 转）**的发生日 ✓（无 ⇒ `None` ✓）
                      ⇒ ★【2026-10-13 用户要求 ✓】② 命中它即**拒绝** ✓
                        （用户原话："…**或者买入前三个交易日内存在九转=9**"✓）；
          `type`    ✓ 命中的那条线 ✓（`sell_setup` / `sell_countdown` / `''` 未命中 ✓）
                      ⇒ "图上标了 9 到底是哪条线"一眼看出 ✓
          （⚠️ 不再提供"另一条线序号"✓ —— 实测**两条线在同一天互斥** ✗✓：
            `sell_setup` 只在卖出 Countdown **未激活**时累计 ✓ ⇒ 同一根不可能两者都有 ✗
            ⇒ 留着就是"**配了没人读**"✗ ⇒ 按本项目口径**不设** ✓；日志靠 `type=` 已自证 ✓）
          `date`    ✓ 判定所用日期 ✓
          `threshold` / `use_signal_day` ✓ 口径自证 ✓（日志能直接看出用的哪根 ✓）

    ⚠️ **数据不足 ⇒ 放行** ✓（`skipped=True` ✓）—— 见模块文档"五"的说明 ✓：
      九转是**辅助排除** ✓，不是"缺数据就禁买"的门 ✓（与 ADX 闸门取向**刻意相反** ✗✓）。
    """
    thr = resolve_high_td9_threshold(config)
    #: ★【2026-10-13 ✓】② 的回看窗口（**3 个交易日** ✓ —— 用户原话"买入前三个交易日内"✓）
    win_days = DEFAULT_HIGH_TD9_WINDOW_DAYS
    out = {'passed': True, 'reason': '', 'skipped': True, 'seq': 0,
           'date': None, 'threshold': thr, 'use_signal_day': False,
           'type': '',          # ★ 未命中 ⇒ 空 ✓（不默认写 Setup ✗ 以免日志误导 ✗）
           # ★【2026-10-13 ✓】② 的留痕 ✓（排查"窗口内到底有没有 9"必须能一眼看出 ✓）：
           'seq_window': 0,     # 窗口内顶部九转的**最大**序号 ✓
           'window_days': win_days,   # 实际纳入的交易日数 ✓（缺 date 列 ⇒ 0 ✓）
           'hit9_date': None}   # 窗口内**完整九转**的发生日 ✓（无 ⇒ None ✓）

    if not is_high_td9_filter_enabled(config):
        out['reason'] = '高位九转过滤未启用（enable_high_td9_filter=false ✓）'
        return out

    out['use_signal_day'] = bool(include_signal_day)
    lbl = '信号日' if include_signal_day else '前一根'

    try:
        d = _sorted_desc(df)
        if d is None or len(d) == 0 or 'close' not in getattr(d, 'columns', []):
            out['reason'] = f'无 K 线/缺 close 列 ⇒ 未判定（放行 ✓）'
            return out
        if len(d) < 6:                       # 至少需 setup_offset(4) + 2 根 ✓
            out['reason'] = f'K 线仅 {len(d)} 根（不足判定 ✓）⇒ 未判定（放行 ✓）'
            return out

        # ★ 判定那根 ✓：倒序 index 0 = 最新 = 信号日当天 ✓；1 = 前一根 ✓
        idx = 0 if include_signal_day else 1
        if idx >= len(d):
            out['reason'] = '无「前一根」（历史不足 ✓）⇒ 未判定（放行 ✓）'
            return out
        target_date = (str(d['date'].iloc[idx])[:10]
                       if 'date' in d.columns else None)
        out['date'] = target_date

        from utils.td_sequential import compute_td_marks
        # ★★ `only_complete=False` ✗✓ —— **必须**保留中间计数（否则 8 转看不到 ✗）
        res = compute_td_marks(d, only_complete=False)

        # ---- 把"顶部两条线"的序号**按日期归拢** ✓（一次遍历 ✓；同一天取该线最大 ✓）----
        #   ⚠️ **顶部两条线都拦** ✓（现行口径 ✓）：`sell_setup` / `sell_countdown` 一视同仁；
        #     ⚠️ 被取消的 Countdown 不算 ✗（未完成 ⇒ 不构成九转 ✓）。
        by_date: Dict = {}
        for m in (res.get('marks') or []):
            if m.get('type') not in _HIGH_TYPES:
                continue
            if m.get('cancelled'):
                continue
            _dt = str(m.get('date') or '')
            try:
                _s = int(m.get('seq') or 0)
            except (TypeError, ValueError):
                continue
            _prev = by_date.get(_dt)
            if _prev is None or _s > _prev[0]:
                by_date[_dt] = (_s, str(m.get('type')))

        seq, hit_type = by_date.get(target_date, (0, '')) if target_date else (0, '')
        out['seq'] = seq

        # ---- ★★【2026-10-13 用户要求 ✓】**② 买入前 3 个交易日内存在 9 转** ✗→✓ ----
        #   窗口 = 判定那根 ＋ 其后 2 根（倒序 ✓）⇒ 正序上就是"**买入前三个交易日**"✓
        #   （回测 T−1/T−2/T−3 ✓；实盘 T/T−1/T−2 ✓ —— 见 `DEFAULT_HIGH_TD9_WINDOW_DAYS` ✓）。
        #   ⚠️ **绝不引入前视** ✗✓：窗口**起点就是判定那根** ✓（回测那根是 T−1 ✓，不含 T ✓）。
        win_dates = []
        if 'date' in d.columns:
            _all = [str(x)[:10] for x in d['date'].tolist()]
            win_dates = _all[idx:idx + win_days]
        win_max, hit9_date, hit9_type = 0, None, ''
        for _wd in win_dates:
            _s, _t = by_date.get(_wd, (0, ''))
            if _s > win_max:
                win_max = _s
            if _s == TD9_FULL_SEQ and hit9_date is None:
                hit9_date, hit9_type = _wd, _t       # 取**最近**那一次完整九转 ✓
        out['seq_window'] = win_max
        out['window_days'] = len(win_dates) or win_days
        out['hit9_date'] = hit9_date
        if hit_type:
            out['type'] = hit_type                   # ① 命中哪条线 ✓（优先级更高 ✓）
        elif hit9_type:
            out['type'] = hit9_type                  # ② 命中哪条线 ✓
        out['skipped'] = False

        def _which_of(t: str) -> str:
            return ('顶部 Setup' if t == _SELL_SETUP else
                    ('顶部 Countdown' if t == _SELL_COUNTDOWN else '顶部九转'))

        _which = _which_of(hit_type)
        if seq >= thr:
            out['passed'] = False
            out['reason'] = (f'{lbl}（{target_date or "-"}）出现**高位九转** ✓：'
                             f'{_which} {seq} 转 ≥ 阈值 {thr} ✓ ⇒ '
                             f'**拒绝买入** ✗（防"追在九转顶部" ✗）')
        elif hit9_date is not None:
            # ★ ② 命中 ✓（用户原话："…或者**买入前三个交易日内存在九转=9**"✓）
            out['passed'] = False
            out['reason'] = (f'{lbl}（{target_date or "-"}）九转 {seq} 转未达阈值 {thr} ✓，'
                             f'但**买入前 {out["window_days"]} 个交易日内出现过完整九转** ✗：'
                             f'{_which_of(hit9_type)} 9 转 @{hit9_date} ✓ ⇒ '
                             f'**拒绝买入** ✗（防"买在顶部九转刚过" ✗）')
        else:
            out['reason'] = (f'{lbl}（{target_date or "-"}）顶部九转 {seq} 转 '
                             f'< 阈值 {thr} ✓，且买入前 {out["window_days"]} 个交易日内'
                             f'**无完整九转** ✓ ⇒ 放行 ✓')
        return out
    except Exception as e:                   # ⚠️ 取数/计算异常 ⇒ **放行** ✓（不拦 ✗）
        out['skipped'] = True
        out['reason'] = f'九转计算异常（{e}）⇒ 未判定（放行 ✓）'
        logger.debug(f'[TD9] {stock_code} 九转计算异常 ⇒ 放行 ✓', exc_info=True)
        return out


def format_td9_gate_result(gate: Optional[Dict]) -> str:
    """一行日志 ✓（与 `format_gate_result` 同风格 ✓，便于 grep 比对 ✓）

    输出 ✓：`九转闸门 通过/拒绝/未判定 seq=…（信号日/前一根 @日期 · 阈值 … · type=…）`
    ⚠️ `type` ✓ = **命中的是哪条顶部线** ✓（`sell_setup` / `sell_countdown` ✓；未命中 ⇒ `-` ✓）
      —— 排查"图上有 9、闸门却放行"这类问题**必须**能看出它 ✓
      （2026-10-08 实测：`603073` 的 9 来自 **Countdown** ✗）。
    """
    g = gate or {}
    if g.get('skipped'):
        head = '未判定'
    else:
        head = '通过' if g.get('passed') else '**拒绝**'
    _seq = g.get('seq')
    _seq_txt = '-' if _seq is None else str(int(_seq))
    _d = g.get('date') or '-'
    _thr = g.get('threshold')
    _lbl = '信号日' if g.get('use_signal_day') else '前一根'
    # ★【2026-10-13 ✓】② 窗口留痕 ✓：`窗口 max=… ／ 9转@…`（无 ⇒ `-` ✓）
    #   ⚠️ 必须打出来 ✗✓ —— 否则"当日 7 转却被拒"会被误读成 bug ✗
    #     （实际是"**前 3 日内有 9**"✓ —— 2026-10-13 新口径 ✓）。
    _win = g.get('window_days')
    _wmax = g.get('seq_window')
    _w = (f' · 窗口{_win}日 max={"-" if _wmax is None else int(_wmax)}'
          f' 9转@{g.get("hit9_date") or "-"}')
    return (f'九转闸门 {head} seq={_seq_txt}（{_lbl} @{_d} · '
            f'阈值 {_thr} ✓ · type={g.get("type") or "-"}{_w}）'
            + (f'：{g.get("reason")}' if g.get('reason') else ''))
