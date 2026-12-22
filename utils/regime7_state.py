# -*- coding: utf-8 -*-
"""市场趋势七态判定状态机（纯函数/可单测，2026-12-15 七态需求 MVP2）

唯一判定实现：大盘（000985.CSI）与个股共用本模块，禁止在买卖闸门另写阈值/状态机。

规则来源：`doc/市场趋势七态判定与仓位控制规则.docx`（REGIME7-2026-12-14）
与《市场趋势七态判定与仓位控制_需求详细设计说明书》v1.1。

口径摘要：
  · 方向：DI差 = +DI − −DI；≥+3 多、≤−3 空、其间不明；
    连续 3 日同向信号确认方向，未确认前维持原方向；方向不明连续 3 日确认 ⇒ 震荡。
  · ADX 方向：复用 `utils.stock_adx_state.step`（连续两日同向，其余沿用前日）。
  · 价格确认：多头 收盘 ≥ 20日最高收盘×0.985；空头 收盘 ≤ 20日最低收盘×1.015；
    MA20：多头 收盘>MA20，空头 收盘<MA20；窗口和 MA20 均包含信号日当日。
  · 七态：震荡 / 明确·多·萌芽|趋势加强|趋势减弱 / 明确·空·萌芽|趋势加强|趋势减弱。
  · 萌芽（2026-12-17 调整）：
    多萌芽两种进入方式（任一即可；★2026-12-17：不再附加“状态连续2日确认”，满足即切）：
      方式一：方向确认多 + ADX方向上升 + ADX≤30 + MA20 连续两日向上；
      方式二（底部回升特例）：收盘>MA20、收盘≤MA20×1.015、收盘≥20日最低收盘×1.05、
        20日低点距今≤12交易日、ADX≤35；不要求DI多确认/dir上升/ADX≤30。
    空萌芽：常规路径 + MA20 连续两日向下（不设顶部回落特例）。
    MA20 连续两日方向：MA20(T)>MA20(T-1)>MA20(T-2) 为向上，反向为向下。
  · 状态切换：候选目标状态连续 2 个交易日一致才生效，无单日状态段。
  · ★【2026-12-17 用户要求】多头延续维持：前提**已经处于「明确·多·萌芽」**，
    同时满足 收盘>MA20 且 ADX≤35 ⇒ 即使 ADX 下降（dir 非上升）或 DI 暂时为中性/仍报空，
    也保持「明确·多·萌芽」，不因 ADX 回落被踢回震荡；仅用于维持，
    **不能从震荡或空状态新增进入**；若同时满足趋势加强升级条件则仍正常升级。
  · 交易权限（★2026-12-18 用户要求更新）：任一「明确·空」态（萌芽/趋势加强/趋势减弱）
    ⇒ 立即强制清仓 + 禁止买入 + 禁止加仓；**买入（开新仓）与加仓均仅允许
    「明确·多·萌芽」与「明确·多·趋势加强」**（震荡 / 多趋势减弱一律禁止买入与加仓）。
"""
import logging
import math
from dataclasses import dataclass
from typing import Any, Dict, Iterable, List, Mapping, Optional, Tuple

from utils.stock_adx_state import AdxState, step as adx_step

logger = logging.getLogger(__name__)

# ------------------------------------------------------------------ 常量
STATE_RANGE = '震荡'
STATE_BULL_SPROUT = '明确·多·萌芽'
STATE_BULL_STRONG = '明确·多·趋势加强'
STATE_BULL_WEAK = '明确·多·趋势减弱'
STATE_BEAR_SPROUT = '明确·空·萌芽'
STATE_BEAR_STRONG = '明确·空·趋势加强'
STATE_BEAR_WEAK = '明确·空·趋势减弱'

STATE_LABELS: Tuple[str, ...] = (
    STATE_RANGE,
    STATE_BULL_SPROUT, STATE_BULL_STRONG, STATE_BULL_WEAK,
    STATE_BEAR_SPROUT, STATE_BEAR_STRONG, STATE_BEAR_WEAK,
)

PHASE_SPROUT = '萌芽'
PHASE_STRONG = '趋势加强'
PHASE_WEAK = '趋势减弱'

DIR_BULL = '多'
DIR_BEAR = '空'
DIR_UNKNOWN = '不明'

ADX_DIR_UP = '上升'
ADX_DIR_DOWN = '下降'

#: 七态默认仓位上限（小数，0.30 = 30%；★2026-12-17：震荡默认 0%，前端可配）
DEFAULT_POSITION_CAPS: Dict[str, float] = {
    STATE_RANGE: 0.0,
    STATE_BULL_SPROUT: 0.50,
    STATE_BULL_STRONG: 1.00,
    STATE_BULL_WEAK: 0.50,
    STATE_BEAR_SPROUT: 0.0,
    STATE_BEAR_STRONG: 0.0,
    STATE_BEAR_WEAK: 0.0,
}

#: ★【2026-12-17 用户要求】明确·空三态（任一即：强制清仓 + 禁买 + 禁加仓）
BEAR_STATES: Tuple[str, ...] = (
    STATE_BEAR_SPROUT, STATE_BEAR_STRONG, STATE_BEAR_WEAK,
)

#: ★【2026-12-18 用户要求】允许买入（开新仓）的状态集合：只买多萌芽和多加强
#:   （震荡 / 多趋势减弱 / 任一明确·空态均禁止开新仓）
ALLOW_BUY_STATES: Tuple[str, ...] = (
    STATE_BULL_SPROUT, STATE_BULL_STRONG,
)
#: ★【2026-12-18 用户要求】允许加仓的状态集合：加仓也只允许多萌芽和多加强
#:   （震荡 / 多趋势减弱 / 任一明确·空态均禁止加仓）
ALLOW_ADD_STATES: Tuple[str, ...] = (
    STATE_BULL_SPROUT, STATE_BULL_STRONG,
)
#: 强制清仓状态（★2026-12-17 用户要求：明确·空三态全部立即清仓）
FORCE_CLEAR_STATES: Tuple[str, ...] = BEAR_STATES


# ------------------------------------------------------------------ 参数
@dataclass(frozen=True)
class Regime7Params:
    """七态判定参数（默认值按规则文档）"""
    adx_threshold: float = 30.0
    di_deadband: float = 3.0
    di_confirm_days: int = 3
    state_confirm_days: int = 1      # ★2026-12-17：不再额外等待状态连续2日确认（默认1=满足即切）
    price_lookback: int = 20
    price_band: float = 0.015
    ma_period: int = 20
    # ★【2026-12-17 用户要求】明确·多·萌芽「方式二：底部回升特例」参数
    bottom_adx_threshold: float = 35.0     # 方式二 ADX 上限
    bottom_ma_band: float = 0.015          # 收盘 ≤ MA20 × (1 + band)
    bottom_rebound_pct: float = 0.05       # 收盘 ≥ 20日最低收盘 × (1 + pct)
    bottom_low_max_age: int = 12           # 20日低点距今最大交易日数
    # ★【2026-12-17 用户要求】「多头延续维持」规则：ADX≤35 且 收盘>MA20 维持多萌芽
    bull_maintain_adx_threshold: float = 35.0
    position_caps: Tuple[Tuple[str, float], ...] = tuple(DEFAULT_POSITION_CAPS.items())


DEFAULT_PARAMS = Regime7Params()


# ------------------------------------------------------------------ 工具
def _fin(value: Any) -> Optional[float]:
    """转有限 float（None/非数值/NaN/Inf ⇒ None；不抛异常）"""
    if value is None:
        return None
    try:
        v = float(value)
    except (TypeError, ValueError):
        return None
    return v if math.isfinite(v) else None


def normalize_date(value: Any) -> str:
    """日期归一化为 YYYY-MM-DD 字符串（兼容 YYYYMMDD / datetime / Timestamp）"""
    if value is None:
        return ''
    if hasattr(value, 'strftime'):
        try:
            return value.strftime('%Y-%m-%d')
        except Exception:
            pass
    s = str(value).strip()
    if not s:
        return ''
    if len(s) == 8 and s.isdigit():
        return f'{s[:4]}-{s[4:6]}-{s[6:]}'
    return s[:10] if len(s) >= 10 else s


def phase_of(state: str) -> str:
    """由七态键取阶段（萌芽/趋势加强/趋势减弱；震荡返回空串）"""
    if '萌芽' in state:
        return PHASE_SPROUT
    if '趋势加强' in state:
        return PHASE_STRONG
    if '趋势减弱' in state:
        return PHASE_WEAK
    return ''


def _side_of_state(state: str) -> str:
    """七态键对应方向（多/空；震荡/未知返回空串）"""
    if state.startswith('明确·多'):
        return DIR_BULL
    if state.startswith('明确·空'):
        return DIR_BEAR
    return ''


def _caps_dict(params: Optional[Regime7Params]) -> Dict[str, float]:
    """取参数中的仓位上限映射（自动补默认值）"""
    p = params or DEFAULT_PARAMS
    out = dict(DEFAULT_POSITION_CAPS)
    try:
        out.update({str(k): float(v) for k, v in (p.position_caps or ())})
    except Exception:
        logger.warning('[七态] position_caps 解析失败 ⇒ 使用默认上限')
    return out


# ------------------------------------------------------------------ 方向（DI差）
@dataclass(frozen=True)
class DiDirectionState:
    """DI 方向确认状态（连续 N 日同向确认，未确认维持原方向）"""
    confirmed: str = DIR_UNKNOWN   # 多/空/不明
    raw: str = ''                  # 上一日原始信号
    streak: int = 0                # 连续同向天数


def di_signal(plus_di: Any, minus_di: Any,
              deadband: float = 3.0) -> Optional[str]:
    """由 +DI/−DI 计算原始方向信号：≥+3 多、≤−3 空、其间不明；缺数据返回 None"""
    p, m = _fin(plus_di), _fin(minus_di)
    if p is None or m is None:
        return None
    diff = p - m
    band = abs(float(deadband))
    if diff >= band:
        return DIR_BULL
    if diff <= -band:
        return DIR_BEAR
    return DIR_UNKNOWN


def step_direction(state: Optional[DiDirectionState], raw_signal: Optional[str],
                   confirm_days: int = 3) -> DiDirectionState:
    """推进一日 DI 方向确认（缺失信号重置连续计数但保留已确认方向）"""
    st = state if isinstance(state, DiDirectionState) else DiDirectionState()
    if raw_signal not in (DIR_BULL, DIR_BEAR, DIR_UNKNOWN):
        return DiDirectionState(confirmed=st.confirmed, raw='', streak=0)
    streak = st.streak + 1 if st.raw == raw_signal else 1
    confirmed = st.confirmed
    days = max(1, int(confirm_days or 1))
    if streak >= days:
        confirmed = raw_signal
    return DiDirectionState(confirmed=confirmed, raw=raw_signal, streak=streak)


# ------------------------------------------------------------------ 价格/均线
def price_confirm(close: Any, high20: Any, low20: Any, direction: str,
                  band: float = 0.015) -> bool:
    """价格确认：多头 close ≥ 20日最高收盘×(1−band)；空头 close ≤ 20日最低收盘×(1+band)"""
    c = _fin(close)
    if c is None:
        return False
    if direction == DIR_BULL:
        hi = _fin(high20)
        if hi is None:
            return False
        # 加极小相对容差，避免 100×0.985 / 100×1.015 的二进制浮点边界误差
        eps = 1e-9 * max(1.0, abs(hi))
        return c >= hi * (1.0 - abs(float(band))) - eps
    if direction == DIR_BEAR:
        lo = _fin(low20)
        if lo is None:
            return False
        eps = 1e-9 * max(1.0, abs(lo))
        return c <= lo * (1.0 + abs(float(band))) + eps
    return False


def ma20_side(close: Any, ma20: Any, direction: str) -> bool:
    """MA20 同侧：多头 close>MA20；空头 close<MA20（相等不算）"""
    c, m = _fin(close), _fin(ma20)
    if c is None or m is None:
        return False
    if direction == DIR_BULL:
        return c > m
    if direction == DIR_BEAR:
        return c < m
    return False


def ma20_direction(closes: Any, period: int = 20) -> Tuple[Optional[float], bool, bool]:
    """计算 MA20 当日值及其连续两日方向（★2026-12-17 用户口径：两天连续）

    向上 = MA20(T) > MA20(T-1) > MA20(T-2)；向下 = MA20(T) < MA20(T-1) < MA20(T-2)。
    窗口不足 period+2 根时方向均返回 False（保守）。
    """
    try:
        seq = tuple(float(x) for x in (closes or ()))
    except (TypeError, ValueError):
        return None, False, False
    n = max(2, int(period or 20))
    if len(seq) < n:
        return None, False, False
    ma_t = sum(seq[-n:]) / n
    if len(seq) < n + 2:
        return ma_t, False, False
    ma_t1 = sum(seq[-n - 1:-1]) / n
    ma_t2 = sum(seq[-n - 2:-2]) / n
    return ma_t, bool(ma_t > ma_t1 > ma_t2), bool(ma_t < ma_t1 < ma_t2)


def low_age_days(look_win: Any) -> Optional[int]:
    """20日窗口最低收盘距今的交易日数（同一低点取最近一次；空窗口返回 None）"""
    try:
        seq = tuple(float(x) for x in (look_win or ()))
    except (TypeError, ValueError):
        return None
    if not seq:
        return None
    lo = min(seq)
    # 从右往左找最近一次最低值 ⇒ 距离今天的交易日数最小
    for idx in range(len(seq) - 1, -1, -1):
        if seq[idx] == lo:
            return len(seq) - 1 - idx
    return None


def bottom_rebound_ok(close: Any, ma20: Any, low20: Any, low_age: Any,
                      adx: Any, params: Optional["Regime7Params"] = None) -> bool:
    """★【2026-12-17 用户要求】明确·多·萌芽「方式二：底部回升特例」判定

    条件：收盘>MA20、收盘≤MA20×(1+band)、收盘≥20日最低收盘×(1+pct)、
    20日低点距今≤max_age 个交易日、ADX≤bottom_adx_threshold。
    不要求 DI 多确认 / ADX 方向上升 / ADX≤30。
    """
    p = params or DEFAULT_PARAMS
    c, m, lo = _fin(close), _fin(ma20), _fin(low20)
    if c is None or m is None or lo is None:
        return False
    adx_v = _fin(adx)
    if adx_v is None or adx_v > float(p.bottom_adx_threshold):
        return False
    if low_age is None:
        return False
    try:
        age = int(low_age)
    except (TypeError, ValueError):
        return False
    if age > int(p.bottom_low_max_age):
        return False
    # 收盘 > MA20（严格）
    if c <= m:
        return False
    # 收盘 ≤ MA20×(1+band)（带极小相对容差，避免浮点边界误判）
    eps_m = 1e-9 * max(1.0, abs(m))
    if c > m * (1.0 + float(p.bottom_ma_band)) + eps_m:
        return False
    # 收盘 ≥ 20日最低收盘×(1+pct)
    eps_lo = 1e-9 * max(1.0, abs(lo))
    if c < lo * (1.0 + float(p.bottom_rebound_pct)) - eps_lo:
        return False
    return True


def bull_maintain_ok(close: Any, ma20: Any, adx: Any,
                     params: Optional["Regime7Params"] = None) -> bool:
    """★【2026-12-17 用户要求】多头延续维持判定（仅用于维持多萌芽，不作进入条件）

    条件：收盘 > MA20 且 ADX ≤ `bull_maintain_adx_threshold`（默认 35）。
    """
    p = params or DEFAULT_PARAMS
    c, m, a = _fin(close), _fin(ma20), _fin(adx)
    if c is None or m is None or a is None:
        return False
    return c > m and a <= float(p.bull_maintain_adx_threshold)


# ------------------------------------------------------------------ 权限表
def trade_permission(state: str,
                     params: Optional[Regime7Params] = None) -> Dict[str, Any]:
    """纯状态交易权限表（不包含数据就绪检查；数据缺失由快照额外门控）"""
    caps = _caps_dict(params)
    key = state if state in STATE_LABELS else STATE_RANGE
    return {
        'position_cap': float(caps.get(key, DEFAULT_POSITION_CAPS.get(key, 0.0))),
        'allow_buy': key in ALLOW_BUY_STATES,
        # ★2026-12-17 用户要求：任一明确·空态禁止加仓
        'allow_add': key in ALLOW_ADD_STATES,
        # ★2026-12-17 用户要求：任一明确·空态立即强制清仓
        'force_clear': key in FORCE_CLEAR_STATES,
    }


# ------------------------------------------------------------------ 快照
@dataclass(frozen=True)
class Regime7State:
    """七态判定单日快照（不可变，可日志/回放/测试）"""
    date: str = ''
    state: str = STATE_RANGE
    direction: str = DIR_UNKNOWN
    phase: str = ''
    adx: Optional[float] = None
    adx_dir: str = ''
    di_diff: Optional[float] = None
    di_ok: bool = False
    price_ok: bool = False
    ma20_ok: bool = False
    ma20_up: bool = False            # MA20 连续两日向上（★2026-12-17）
    ma20_down: bool = False          # MA20 连续两日向下（★2026-12-17）
    bottom_rebound: bool = False     # 方式二：底部回升特例（仅多萌芽）
    bull_maintain: bool = False      # ★2026-12-17：多头延续维持（仅多萌芽维持）
    close: Optional[float] = None
    ma20: Optional[float] = None
    high20: Optional[float] = None
    low20: Optional[float] = None
    position_cap: float = 0.0
    allow_buy: bool = False
    allow_add: bool = False
    force_clear: bool = False
    confirm_days: int = 0
    state_start_date: str = ''
    candidate: str = STATE_RANGE
    basis: str = ''


@dataclass(frozen=True)
class Regime7RunState:
    """状态机内部运行态（含方向计数/ADX状态/收盘窗口/待确认目标）"""
    snapshot: Regime7State = Regime7State()
    di_direction: DiDirectionState = DiDirectionState()
    adx_state: AdxState = AdxState()
    current_state: str = STATE_RANGE
    pending_state: str = ''
    pending_days: int = 0
    closes: Tuple[float, ...] = ()
    state_start_date: str = ''


def initial_run_state(params: Optional[Regime7Params] = None) -> Regime7RunState:
    """初始运行态：数据起点前视为「震荡」"""
    perm = trade_permission(STATE_RANGE, params)
    snap = Regime7State(
        state=STATE_RANGE, direction=DIR_UNKNOWN, phase='',
        position_cap=perm['position_cap'], allow_buy=False, allow_add=False,
        force_clear=False, confirm_days=0, state_start_date='',
        candidate=STATE_RANGE, basis='初始状态=震荡（尚未有信号日数据）',
    )
    return Regime7RunState(snapshot=snap, current_state=STATE_RANGE)


# ------------------------------------------------------------------ 候选状态
def candidate_state(current: str, ctx: Mapping[str, Any],
                    params: Optional[Regime7Params] = None) -> str:
    """按规则与生命周期约束计算当日候选目标状态（不含 2 日确认）

    ★【2026-12-17 用户要求】明确·多·萌芽分两种进入方式（任一即可；不再附加状态连续2日确认，
    其他规则本身已含连续/两日条件；大盘与个股共用同一参数）：
      · 方式一（常规）：方向确认多 + ADX 方向上升 + ADX≤30 + MA20 连续两日向上；
      · 方式二（底部回升特例）：收盘>MA20、收盘≤MA20×1.015、收盘≥20日最低收盘×1.05、
        20日低点距今≤12个交易日、ADX≤35；不要求 DI 多确认/dir 上升/ADX≤30；
        不可从趋势减弱直接转入（本函数趋势减弱本就不会转萌芽）。
      空萌芽：常规路径额外要求 MA20 连续两日向下；不设顶部回落特例。

    ★【2026-12-17 用户要求】多头延续维持：
      前提 `current == 明确·多·萌芽`，且 `bull_maintain`（收盘>MA20 且 ADX≤35）
      ⇒ 保持明确·多·萌芽（即使 ADX 下降 / DI 中性或报空），不回落震荡；
      仅用于维持，不能从震荡/空状态新增进入；若同时满足趋势加强升级条件则正常升级。

    Args:
        current: 当前七态键
        ctx: 含 direction(多/空/不明), adx, adx_dir(上升/下降/''),
             price_ok(按已确认方向), ma20_ok(按已确认方向),
             ma20_up / ma20_down（MA 连续两日方向）, bottom_rebound（方式二）,
             bull_maintain（多头延续维持：收盘>MA20 且 ADX≤35）
        params: 判定参数
    """
    p = params or DEFAULT_PARAMS
    cur = current if current in STATE_LABELS else STATE_RANGE
    direction = str(ctx.get('direction') or DIR_UNKNOWN)
    adx = _fin(ctx.get('adx'))
    # 关键数据缺失 ⇒ 不做状态切换（保守保持当前状态）
    if adx is None:
        return cur
    adx_dir = str(ctx.get('adx_dir') or '')
    dir_up = adx_dir == ADX_DIR_UP
    dir_down = adx_dir == ADX_DIR_DOWN
    adx_gt = adx > float(p.adx_threshold)
    adx_le = adx <= float(p.adx_threshold)
    price_ok = bool(ctx.get('price_ok'))
    ma20_ok = bool(ctx.get('ma20_ok'))
    ma20_up = bool(ctx.get('ma20_up'))
    ma20_down = bool(ctx.get('ma20_down'))
    bottom = bool(ctx.get('bottom_rebound'))
    maintain = bool(ctx.get('bull_maintain'))
    # 加强条件（ADX>30 + dir 上升 + 价格确认 + 收盘在 MA20 同侧）
    strong_ok = adx_gt and dir_up and price_ok and ma20_ok
    # ⓪ 多头延续维持（仅维持）：前提已是明确·多·萌芽，收盘>MA20 且 ADX≤35
    #   ⇒ 即使 ADX 下降 / DI 中性或报空也保持萌芽，不因 ADX 回落被踢回震荡；
    #   仅用于维持（cur 必须已是多萌芽，震荡/空状态无法借此进入）；
    #   若仍满足趋势加强升级条件（方向多 + strong_ok）则正常升级不拦截。
    if cur == STATE_BULL_SPROUT and maintain:
        if direction == DIR_BULL and strong_ok:
            return STATE_BULL_STRONG
        return STATE_BULL_SPROUT
    # 常规萌芽（方式一）：多需 MA20 连续两日向上；空需 MA20 连续两日向下
    bull_regular = (direction == DIR_BULL) and dir_up and adx_le and ma20_up
    bear_regular = (direction == DIR_BEAR) and dir_up and adx_le and ma20_down

    # ① 震荡：常规萌芽（方式一）或底部回升特例（方式二，仅多萌芽）
    if cur == STATE_RANGE:
        if bull_regular:
            return STATE_BULL_SPROUT
        if bear_regular:
            return STATE_BEAR_SPROUT
        if bottom:
            return STATE_BULL_SPROUT
        return STATE_RANGE

    # ② 方向失效（确认方向不明）：除震荡外一律转震荡；
    #    ★方式二（底部回升）不要求 DI 多确认 ⇒ 多萌芽在方式二条件持续时可维持
    if direction not in (DIR_BULL, DIR_BEAR):
        if cur == STATE_BULL_SPROUT and bottom:
            return STATE_BULL_SPROUT
        return STATE_RANGE

    # ③ 方向翻转：只有萌芽↔反向萌芽可直接切换，且新方向须满足其萌芽条件
    #   ★方式二不要求 DI 多确认：方向为空但底部回升条件持续时，多萌芽继续维持
    cur_side = _side_of_state(cur)
    side = DIR_BULL if direction == DIR_BULL else DIR_BEAR
    if cur_side != side:
        if cur in (STATE_BULL_SPROUT, STATE_BEAR_SPROUT):
            if side == DIR_BULL and (bull_regular or bottom):
                return STATE_BULL_SPROUT
            if side == DIR_BEAR:
                if bear_regular:
                    return STATE_BEAR_SPROUT
                if cur == STATE_BULL_SPROUT and bottom:
                    return STATE_BULL_SPROUT
        return STATE_RANGE

    # ④ 同方向内部生命周期
    if side == DIR_BULL:
        sprout, strong, weak = STATE_BULL_SPROUT, STATE_BULL_STRONG, STATE_BULL_WEAK
    else:
        sprout, strong, weak = STATE_BEAR_SPROUT, STATE_BEAR_STRONG, STATE_BEAR_WEAK

    if cur == sprout:
        if strong_ok:
            return strong
        if adx_gt:
            # 多萌芽：ADX∈(30,35] 且方式二满足 ⇒ 维持萌芽（非底部回升路径转震荡）
            if side == DIR_BULL and bottom:
                return sprout
            return STATE_RANGE
        # ADX≤30：未满足加强条件 ⇒ 维持萌芽（不要求 ADX 方向上升）
        return sprout

    if cur == strong:
        return weak if dir_down else strong

    if cur == weak:
        # 减弱不能转萌芽；重新满足全部加强条件才可回趋势加强
        return strong if strong_ok else weak

    return STATE_RANGE


# ------------------------------------------------------------------ 单步推进
def _to_bar(bar: Any) -> Dict[str, Any]:
    """统一 bar 入参：Regime7Bar/dict/sqlite Row/(date, adx, plus_di, minus_di, close)"""
    if bar is None:
        return {}
    if isinstance(bar, Mapping):
        date = bar.get('date', bar.get('trade_date', ''))
        return {'date': normalize_date(date), 'adx': bar.get('adx'),
                'plus_di': bar.get('plus_di'), 'minus_di': bar.get('minus_di'),
                'close': bar.get('close')}
    # sqlite3.Row 支持按列名取值
    try:
        keys = bar.keys()
        if keys:
            date = bar['date'] if 'date' in keys else (
                bar['trade_date'] if 'trade_date' in keys else '')
            return {'date': normalize_date(date), 'adx': bar['adx'],
                    'plus_di': bar['plus_di'], 'minus_di': bar['minus_di'],
                    'close': bar['close']}
    except Exception:
        pass
    if isinstance(bar, (tuple, list)):
        vals = list(bar)
        if len(vals) >= 5:
            return {'date': normalize_date(vals[0]), 'adx': vals[1],
                    'plus_di': vals[2], 'minus_di': vals[3], 'close': vals[4]}
    # 对象属性兜底
    return {'date': normalize_date(getattr(bar, 'date', '')),
            'adx': getattr(bar, 'adx', None),
            'plus_di': getattr(bar, 'plus_di', None),
            'minus_di': getattr(bar, 'minus_di', None),
            'close': getattr(bar, 'close', None)}


def step(run: Optional[Regime7RunState], bar: Any,
         params: Optional[Regime7Params] = None) -> Regime7RunState:
    """推进一个交易日（纯函数：输入运行态+当日 bar，输出新运行态）"""
    p = params or DEFAULT_PARAMS
    rs = run if isinstance(run, Regime7RunState) else initial_run_state(p)
    b = _to_bar(bar)
    date = str(b.get('date') or '')
    adx = _fin(b.get('adx'))
    plus_di = _fin(b.get('plus_di'))
    minus_di = _fin(b.get('minus_di'))
    close = _fin(b.get('close'))
    di_ok = plus_di is not None and minus_di is not None
    di_diff = (plus_di - minus_di) if di_ok else None

    # ① 收盘窗口（含当日；至少保留 ma_period+2 根以计算 MA20 连续两日方向）
    max_win = max(int(p.price_lookback or 1), int(p.ma_period or 1) + 2, 1)
    closes = rs.closes
    if close is not None:
        closes = (tuple(closes) + (close,))[-max_win:]
    look = max(1, int(p.price_lookback or 1))
    ma_n = max(1, int(p.ma_period or 1))
    look_win = closes[-look:] if len(closes) >= look else ()
    high20 = max(look_win) if look_win else None
    low20 = min(look_win) if look_win else None
    low_age = low_age_days(look_win)
    ma20, ma20_up, ma20_down = ma20_direction(closes, ma_n)
    # 方式二：底部回升特例（MA20/20日低点/低点年龄/ADX 均满足）
    bottom_rebound = bottom_rebound_ok(close, ma20, low20, low_age, adx, p)
    # ★【2026-12-17 用户要求】多头延续维持（收盘>MA20 且 ADX≤35；仅维持多萌芽）
    bull_maintain = bull_maintain_ok(close, ma20, adx, p)

    # ② ADX 方向（复用既有两日同向状态机）
    adx_state = adx_step(rs.adx_state, adx)
    adx_dir = str(getattr(adx_state, 'dir', '') or '')

    # ③ DI 方向确认
    raw_di = di_signal(plus_di, minus_di, p.di_deadband) if di_ok else None
    di_direction = step_direction(rs.di_direction, raw_di, p.di_confirm_days)
    direction = di_direction.confirmed

    # ④ 价格确认与 MA20 同侧（按已确认方向，窗口/均线含当日）
    price_ok = price_confirm(close, high20, low20, direction, p.price_band)
    ma20_ok = ma20_side(close, ma20, direction)

    # ⑤ 候选目标状态（缺 DI/关键数据时保持当前状态，不做切换）
    current = rs.current_state if rs.current_state in STATE_LABELS else STATE_RANGE
    data_ok = adx is not None and close is not None and di_ok
    ctx = {'direction': direction, 'adx': adx, 'adx_dir': adx_dir,
           'price_ok': price_ok, 'ma20_ok': ma20_ok,
           'ma20_up': ma20_up, 'ma20_down': ma20_down,
           'bottom_rebound': bottom_rebound,
           'bull_maintain': bull_maintain}
    if data_ok:
        cand = candidate_state(current, ctx, p)
    else:
        cand = current

    # ⑥ 目标状态确认（★2026-12-17：默认 1 日 ⇒ 满足候选条件当日即切换；仍可按配置调整）
    confirm_need = max(1, int(p.state_confirm_days or 1))
    new_state = current
    pending_state = rs.pending_state
    pending_days = rs.pending_days
    state_start = rs.state_start_date
    switched = False
    if cand == current:
        pending_state, pending_days = '', 0
    else:
        if pending_state == cand:
            pending_days += 1
        else:
            pending_state, pending_days = cand, 1
        if pending_days >= confirm_need:
            new_state = cand
            switched = True
            state_start = date
            pending_state, pending_days = '', 0
    if not state_start and date:
        state_start = date

    # ⑦ 交易权限（数据缺失时禁止买入/加仓；状态值不因缺数据改变）
    perm = trade_permission(new_state, p)
    allow_buy = bool(perm['allow_buy'] and data_ok)
    allow_add = bool(perm['allow_add'] and data_ok)
    phase = phase_of(new_state)

    # ⑧ 归因文本（人话一行）
    _ma_dir_txt = '上升' if ma20_up else ('下降' if ma20_down else '未定')
    bits = [f'方向确认={direction}(原始={raw_di or "缺DI"},连{di_direction.streak}日)',
            f'ADX={adx if adx is not None else "缺"}({adx_dir or "未定"})',
            f'DI差={di_diff if di_diff is not None else "缺"}',
            f'价格确认={"是" if price_ok else "否"}',
            f'MA20={"是" if ma20_ok else "否"}(方向{_ma_dir_txt})',
            f'底部回升={"是" if bottom_rebound else "否"}',
            f'多头延续维持={"是" if bull_maintain else "否"}']
    if not di_ok:
        bits.append('缺DI数据⇒保守不切换/禁买')
    if not data_ok:
        bits.append('关键数据缺失⇒当日不切换')
    if switched:
        bits.append(f'候选={cand}连续{confirm_need}日⇒切换为{new_state}')
    elif cand != current:
        bits.append(f'当前={current} 候选={cand} 确认{pending_days}/{confirm_need}日（未切换）')
    else:
        bits.append(f'维持{current}')
    basis = '；'.join(bits)

    snap = Regime7State(
        date=date, state=new_state, direction=direction, phase=phase,
        adx=adx, adx_dir=adx_dir, di_diff=di_diff, di_ok=di_ok,
        price_ok=bool(price_ok), ma20_ok=bool(ma20_ok),
        ma20_up=bool(ma20_up), ma20_down=bool(ma20_down),
        bottom_rebound=bool(bottom_rebound),
        bull_maintain=bool(bull_maintain),
        close=close, ma20=ma20, high20=high20, low20=low20,
        position_cap=perm['position_cap'], allow_buy=allow_buy,
        allow_add=allow_add, force_clear=perm['force_clear'],
        confirm_days=pending_days, state_start_date=state_start,
        candidate=cand, basis=basis,
    )
    return Regime7RunState(
        snapshot=snap, di_direction=di_direction, adx_state=adx_state,
        current_state=new_state, pending_state=pending_state,
        pending_days=pending_days, closes=closes,
        state_start_date=state_start,
    )


# ------------------------------------------------------------------ 序列回放
class Regime7Tracker:
    """逐日回放封装（大盘/个股各一个实例；按交易日升序 update）"""

    def __init__(self, params: Optional[Regime7Params] = None):
        self._params = params or DEFAULT_PARAMS
        self._run = initial_run_state(self._params)

    @property
    def run_state(self) -> Regime7RunState:
        return self._run

    @property
    def state(self) -> Regime7State:
        return self._run.snapshot

    def update(self, bar: Any) -> Regime7State:
        """推进一日并返回当日快照"""
        self._run = step(self._run, bar, self._params)
        return self._run.snapshot

    def reset(self) -> None:
        """重置到初始震荡（换股票/换回放起点时必须调用）"""
        self._run = initial_run_state(self._params)


def build_series(rows: Iterable[Any],
                 params: Optional[Regime7Params] = None) -> List[Regime7State]:
    """全历史回放，返回按日期升序的七态快照列表（唯一实现入口）"""
    bars = [_to_bar(r) for r in (rows or [])]
    if bars and all(b.get('date') for b in bars):
        bars.sort(key=lambda x: str(x.get('date') or ''))
    tracker = Regime7Tracker(params)
    return [tracker.update(b) for b in bars]


def series_map(series: Iterable[Regime7State]) -> Dict[str, Regime7State]:
    """把快照序列转为 {归一化日期: 快照} 映射"""
    out: Dict[str, Regime7State] = {}
    for s in series or []:
        if isinstance(s, Regime7State) and s.date:
            out[normalize_date(s.date)] = s
    return out


def state_at(series: Any, signal_date: Any) -> Optional[Regime7State]:
    """按信号日查询快照：精确命中优先，否则取 <= 信号日的最近一根（无前视）"""
    target = normalize_date(signal_date)
    if not target or not series:
        return None
    if isinstance(series, Mapping):
        mp = {normalize_date(k): v for k, v in series.items()}
        if target in mp:
            return mp[target]
        prior = [k for k in mp if k <= target]
        return mp[max(prior)] if prior else None
    best = None
    for s in series:
        if not isinstance(s, Regime7State) or not s.date:
            continue
        d = normalize_date(s.date)
        if d <= target and (best is None or d >= normalize_date(best.date)):
            best = s
    return best


def describe_state(state: Optional[Regime7State]) -> str:
    """生成单行七态判定依据日志"""
    if not isinstance(state, Regime7State):
        return '[七态] 无状态'
    return (f'[七态] 日期={state.date or "-"} 状态={state.state} 方向={state.direction} '
            f'阶段={state.phase or "-"} ADX={state.adx if state.adx is not None else "-"}'
            f' 方向={state.adx_dir or "-"} DI差={state.di_diff if state.di_diff is not None else "-"}'
            f' 价格确认={state.price_ok} MA20={state.ma20_ok} '
            f'仓位上限={state.position_cap:.0%} 允许买={state.allow_buy} '
            f'允许加={state.allow_add} 强制清仓={state.force_clear} '
            f'状态起始={state.state_start_date or "-"} 判定={state.basis}')
