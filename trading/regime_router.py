# -*- coding: utf-8 -*-
"""ADX 自适应路由模块（七态，独立功能，默认关闭）

★★【2026-12-15 七态 MVP3】**分档判据 = 市场趋势七态** ★★
  · 判据 = `trading/index_adx_filter.py::index_position_cap()['state']`
    —— 单一真源、零新增阈值（本模块不自己算 ADX 阈值）；
  · 七态档位键（`config/regime_router.yaml` 与 `DEFAULT_RULES` 同键）：
      震荡 / 明确·多·萌芽 / 明确·多·趋势加强 / 明确·多·趋势减弱 /
      明确·空·萌芽 / 明确·空·趋势加强 / 明确·空·趋势减弱；
  · 判档**无状态**（不再需要预热与 `regime_state.json`）；
  · 旧 `rule_id`（high/low/other）与 `_REGIME_BY_RULE_ID` 仅保留兼容；
  · 逐票闸门（`index_position_cap_gate`）与实盘口径不动。

决定当日的：选股策略 / 择时策略 / 仓位系数 / 买入执行方式
  ★ 四者一律取自配置（`regime_router.yaml`；用户在前端设置）

设计文档：`doc/市场趋势七态判定与仓位控制_需求详细设计说明书.md`

核心特性：
  1. 独立、无副作用、可单测；异常一律回退 disabled，不阻断主流程
  2. 判档无状态、单一口径（与大盘闸门同源）
  3. `confirm_days > 1` 时按"前溯同档"确认（无状态实现；默认 1 = 不附加确认）
  4. 人工覆盖优先于自动路由
  5. 防前视：判据硬钉 T-1（经 `backtest_gate_config`），只用到 `trade_date` 及之前

使用示例：
    router = RegimeRouter()
    d = router.decide('2026-09-10')
    if d.source != 'disabled':
        selector, timing, position = d.selector_strategy, d.timing_strategy, d.position_ratio
"""
import json
import logging
from dataclasses import dataclass
from datetime import datetime, timedelta
from pathlib import Path
from typing import Dict, List, Optional

# 【2026-10-09 REQ-2026-009 ✓】旧状态机（`band` 迟滞 ✓/`dir` ✓/`regime_of` ✓/`HIGH_ADX_GUARD` ✓）
#   **不再参与判档** ✗✓ —— 判档改为复用大盘 ADX 三档（见模块头 ✓）。
#   ⇒ 本文件**不再 import** `utils.stock_adx_state` ✓
#     （⚠️ 该模块本身**不动** ✗ —— 个股闸门仍在用它，那是它的既有职责 ✓）。

logger = logging.getLogger(__name__)

_PROJECT_ROOT = Path(__file__).resolve().parent.parent
_CONFIG_PATH = _PROJECT_ROOT / 'config' / 'regime_router.yaml'
_STATE_PATH = _PROJECT_ROOT / 'data' / 'running' / 'regime_state.json'

# 买入执行方式默认值（按档位，2026-09-11）：
#   明确 → open      ：T 日开盘价成交（趋势向上，不苛求回踩均线）
#   萌芽 → ma_limit  ：方向不明确 → 保守，挂均线委托价
#   震荡 → ma_limit  ：弱趋势 → 保守，挂均线委托价
#   参数与口径见 config/backtest_engine_config.yaml 的 buy_execution
BUY_EXECUTION_BY_REGIME: Dict[str, str] = {
    # 七态默认（2026-12-15 替换三档）：多头强趋势 open，其余保守 ma_limit
    '明确·多·趋势加强': 'open',
    '明确·多·趋势减弱': 'open',
    '明确·多·萌芽': 'open',
    '震荡': 'ma_limit',
    '明确·空·萌芽': 'ma_limit',
    '明确·空·趋势加强': 'ma_limit',
    '明确·空·趋势减弱': 'ma_limit',
}


def default_buy_execution(regime: str) -> str:
    """按档位给出默认买入执行方式；无法判定时回退 open"""
    return BUY_EXECUTION_BY_REGIME.get(str(regime or ''), 'open')


# 选股策略「空值」= 当日空仓（2026-09-16）：
#   配置写法（config/regime_router.yaml）：selector: 空仓
#   语义：该档位当日**仍照常执行选股与评分流程**，只是把选股结果固定为 0 只（等价空仓）；
#         其余流程（卖出/止损/择时/买入方式/持仓管理/股票池维护）完全不变；
#         **不代表强制清仓**（是否持仓由 position 等既有规则决定）。
#   兼容别名：空仓 / none / 无（大小写、首尾空白不敏感）
NO_SELECTION_LABEL = '空仓'
NO_SELECTION_VALUES = ('空仓', 'none', '无')


def is_no_selection(value) -> bool:
    """是否为选股「空值」（显式空仓信号）

    仅识别显式空仓写法（空仓 / none / 无）；None 与空串视为「未配置」，
    交由调用方走原有回退逻辑（不改变历史行为）。
    """
    if value is None:
        return False
    return str(value).strip().lower() in NO_SELECTION_VALUES


# 内置默认路由表（配置文件缺失时使用；依据见设计文档第 3、4 节）
# 仅采用样本量 >= 1000 的策略（Q3 决策），剔除启明星(852)等小样本结论
#
# 2026-09-11 简化分类：6 档（强度 × 方向）→ 3 档（仅强度）
#   明确(>=25) → 沿用原"明确·多头"配置（策略层面最优档）
#   萌芽(20-25) → 沿用原"萌芽·多头"选股/择时，仓位取中性 0.5（原 1.0 偏激进）
#   震荡(<20)  → 沿用原"震荡·空头"配置（弱趋势少参与，保守）
# buy_execution：买入执行方式（open=T日开盘价 | ma_limit=均线委托价）
DEFAULT_RULES: Dict[str, Dict] = {
    '震荡': {'selector': '空仓', 'timing': 'uptrend_pullback', 'position': 0.3,
             'buy_execution': 'ma_limit'},
    '明确·多·萌芽': {'selector': '空仓', 'timing': 'turtle_plus', 'position': 0.5,
                  'buy_execution': 'open'},
    '明确·多·趋势加强': {'selector': '金三角策略', 'timing': 'turtle_plus',
                    'position': 1.0, 'buy_execution': 'open'},
    '明确·多·趋势减弱': {'selector': '空仓', 'timing': 'turtle_plus',
                    'position': 0.5, 'buy_execution': 'open'},
    '明确·空·萌芽': {'selector': '空仓', 'timing': 'uptrend_pullback',
                 'position': 0.0, 'buy_execution': 'ma_limit'},
    '明确·空·趋势加强': {'selector': '空仓', 'timing': 'uptrend_pullback',
                    'position': 0.0, 'buy_execution': 'ma_limit'},
    '明确·空·趋势减弱': {'selector': '空仓', 'timing': 'uptrend_pullback',
                    'position': 0.0, 'buy_execution': 'ma_limit'},
}

DEFAULT_CONFIG: Dict = {
    'enabled': False,            # 默认关闭（Q6 决策）
    'confirm_days': 1,           # 连续确认天数；1 = 即时切换（2026-09-11 由 5 调整）
    # ★【2026-09-28 用户口径 ✓】原 `enable_adx_falloff`（降温状态机开关 ✓）**已删除** ✗✓
    #   —— 机制整体移除 ✓（"过于复杂、很难理解"✗）；档位只由 `band`(缓冲 ✓)+`dir` 决定 ✓
    'index_code': '000985.CSI',
    # ★【2026-09-28 用户口径 ✓】**首次启用自动预热** ✓（默认 **关** ✗）
    #   动机 ✗✓：`band`（迟滞 ✓）与 `dir`（两日同向 ＋ 没方向沿用 ✓）都是**路径依赖** ✗
    #   ⇒ **实盘首次**启用时状态文件是空的 ✗ ⇒ 头 1~2 天「方向」为空 ✗（"无方向"✗）
    #   ⇒ 置 `true` 时，`decide()` 首次调用会先 `ensure_warmed()` 用**指数 ADX 全历史**
    #     回放到目标日之前 ✓（**幂等** ✓：状态里已有方向就直接跳过 ✓）。
    #   ⚠️ 默认关 ✗：单测 / 短任务不应触发 DB 回放 ✗（生产实盘请置 true ✓）。
    'auto_warmup': False,
    'init_immediate': True,      # 首次运行是否立即生效（否则需等 confirm_days）
    'state_file': None,          # None → data/running/regime_state.json
    'rules': None,               # None → DEFAULT_RULES
    'manual_override': {'enabled': False, 'selector': None, 'timing': None, 'position': None},
    # 【2026-09-26 **已删除** ✗】方向过滤（'-DI>+DI 当日不开新仓'）
    #   实测结论 ✗✓（用户指正 ✓ + 代码核实 ✓）：它在生产配置下**从未生效** ✗ ——
    #     ① `config/regime_router.yaml → regime_router.enabled: false` ✗（整条链路未启用 ✓）
    #     ② 该过滤自身 `direction_filter.enabled: false` ✗
    #     ③ `bear_blocked` 字段**无任何消费方** ✗（只赋不用 ✓）
    #   ⇒ 按用户决策**整体删除** ✓，删除**行为中性** ✓（原本就不会触发 ✓，
    #     不改变任何历史/回测结果 ✓）。如需恢复，见 git 历史 ✓。
}


# ★★【2026-10-09 REQ-2026-009 ✓】**档位键"沿用"** ✓（用户口径 ④："沿用" ✓）★★
#   判据（`rule_id` ✓）⇒ 档位键（沿用旧名 ✓ ⇒ **yaml / 界面 / 接口零改动** ✗✓）
_REGIME_BY_RULE_ID: Dict[str, str] = {'high': '明确', 'low': '萌芽', 'other': '震荡'}
# ★ 判据名 ✓：**只用于展示/日志/统计** ✓（如 `明确（规则1）` ✓）—— 供你在前端对账 ✓
_TAG_BY_RULE_ID: Dict[str, str] = {'high': '规则1', 'low': '规则2', 'other': '兜底'}


@dataclass
class RouteDecision:
    """路由决策结果"""
    regime: str = ''                 # 生效档位（**沿用旧名** ✓：'震荡' | '萌芽' | '明确'）
    selector_strategy: str = ''      # 选股策略（中文名，可直接传给选股流程）
    no_selection: bool = False       # 选股「空值」=空仓：选股/评分照常执行，结果置 0 只
    timing_strategy: str = ''        # 择时策略（工厂 key，如 'macd_bollinger'）
    position_ratio: float = 1.0      # 仓位系数 0.0 ~ 1.0（★ 取**配置值** ✓，**不受规则 cap 影响** ✗）
    buy_execution: str = ''          # 买入执行方式：'open' | 'ma_limit'
    source: str = 'disabled'         # 'auto' | 'manual' | 'stale' | 'pending' | 'disabled'
    raw_regime: str = ''             # ⚠️ 旧字段（"纯阈值即时档" ✗）⇒ 现已**恒为空** ✓
    #   （**保留字段仅为兼容既有消费方** ✗ ⇒ 新代码请看 `tag` / `rule_id` ✓）
    confirm_count: int = 0           # 当前连续确认天数（`confirm_days > 1` 时有意义 ✓）
    # ★★【2026-10-09 REQ-2026-009 ✓】**判据自证字段** ✓（全部来自 `index_position_cap` ✓）★★
    tag: str = ''                    # 判据名（七态键 / 兜底）
    rule_id: str = ''                # 兼容旧消费方：high | low | other
    rule: str = ''                   # 判定归因（中文 ✓）
    adx: Optional[float] = None      # 判据用的 ADX（T-1 ✓）
    dir: str = ''                    # 判据用的 ADX 方向（T-1 ✓）
    high_streak: Optional[int] = None      # 兼容保留
    high_step_up: Optional[bool] = None    # 兼容保留
    error: str = ''                  # 非空 ⇒ 大盘数据不可用 ⇒ 走保守兜底 ✓
    # ★★【2026-12-15 七态字段】★★
    state: str = ''                  # 七态键（震荡 / 明确·多·萌芽 ...）
    direction: str = ''              # DI 方向确认（多/空/不明）
    phase: str = ''                  # 萌芽/趋势加强/趋势减弱
    position_cap: float = 0.0        # 当日仓位上限（0~1）
    allow_buy: bool = False          # 七态允许开新仓
    allow_add: bool = False           # 七态允许加仓（★2026-12-18：仅明确·多·萌芽/明确·多·趋势加强）
    force_clear: bool = False        # 强制清仓（★2026-12-17：任一明确·空态）
    state_date: str = ''             # 判定所用交易日（T-1 / T）
    di_diff: Optional[float] = None  # DI差
    price_ok: Optional[bool] = None  # 价格确认
    ma20_ok: Optional[bool] = None   # MA20 同侧
    basis: str = ''                  # 判定依据（七态引擎）

    def is_active(self) -> bool:
        return self.source in ('auto', 'manual', 'stale')


class RegimeRouter:
    """ADX 自适应路由器

    ★★【2026-10-09 REQ-2026-009 ✓】**判档 = 复用大盘 ADX 三档** ✗→✓ ★★
      `judge()` ⇒ `index_position_cap()['rule_id']` ✓（**单一真源** ✓、**无状态** ✓）。
      ⚠️ 旧 `STRENGTH_BANDS`（`20/25` ✗）与 `BAND_BUFFER`（±1 迟滞 ✗）**已整体移除** ✗✓，
        `classify()` 同去 ✗（用户口径 ③："**只是分档的规则变化了**" ✓）。
    """

    def __init__(self, config: Optional[Dict] = None, in_memory: bool = False):
        """
        Args:
            config: 配置覆盖（优先级：传入 > regime_router.yaml > 内置默认）
            in_memory: True 时状态仅存于实例内存（**回测必须用 True**，
                       否则会读写实盘的 data/running/regime_state.json 造成污染）
        """
        cfg = dict(DEFAULT_CONFIG)
        cfg.update(self._load_yaml_config() or {})
        cfg.update(config or {})

        self.in_memory = bool(in_memory)
        self._mem_state: Dict = {}
        self.cfg = cfg
        self.enabled = bool(cfg.get('enabled', False))
        self.confirm_days = max(1, int(cfg.get('confirm_days', 5)))
        self.index_code = cfg.get('index_code') or '000985.CSI'
        self.init_immediate = bool(cfg.get('init_immediate', True))
        self.rules: Dict[str, Dict] = cfg.get('rules') or DEFAULT_RULES
        # 七态规则：YAML / 前端只覆盖部分状态时补齐默认，避免缺键导致 disabled
        if isinstance(self.rules, dict):
            merged_rules = {k: dict(v) for k, v in DEFAULT_RULES.items()}
            for k, v in self.rules.items():
                if isinstance(v, dict):
                    merged_rules[str(k)] = {**merged_rules.get(str(k), {}), **v}
            self.rules = merged_rules
        self.manual: Dict = cfg.get('manual_override') or {}
        # 【2026-09-26 删除 ✗】原 `self.direction_filter`（-DI>+DI 不开新仓）已整体移除 ✓
        self.state_path = Path(cfg.get('state_file') or _STATE_PATH)
        # ★★【2026-10-09 REQ-2026-009 ✓】**判档已无状态** ✗→✓ ★★
        #   ⇒ 以下**全部不再需要** ✗✓：`_adx_state`(AdxState ✗) / `_dir_mode` ✓ /
        #     `_in_warmup` ✓ —— 因为判据改为"大盘 ADX 三档"（规则1 自带"连续≥2天+门槛递增"✓、
        #     规则2 自带 MA20 ✓，见设计说明书 §3.4 ✓）。
        #   ⚠️ `auto_warmup` 仅**兼容保留** ✗（不再有任何判档作用 ⇒ `ensure_warmed()` 已变 no-op ✓）。
        self.auto_warmup = bool(cfg.get('auto_warmup', False))
        # ★【2026-09-27 可观测性 ✓】**配置快照**：每次构造都打一行 ✓（A/B 一眼可核对 ✓）
        logger.info(f'[RegimeRouter] 生效配置 ✓ enabled={self.enabled} '
                    f'confirm_days={self.confirm_days} '
                    f'init_immediate={self.init_immediate} index={self.index_code} '
                    f'in_memory={self.in_memory} '
                    f'判档=大盘ADX三档 ✓ rule_id ⇒ {_REGIME_BY_RULE_ID} ✓')

    # ------------------------------------------------------------------
    # 配置
    # ------------------------------------------------------------------
    @staticmethod
    def _load_yaml_config() -> Dict:
        """读取 config/regime_router.yaml（缺失/异常时返回空字典）"""
        if not _CONFIG_PATH.exists():
            logger.debug(f'路由配置文件不存在，使用内置默认: {_CONFIG_PATH}')
            return {}
        try:
            import yaml
            with open(_CONFIG_PATH, 'r', encoding='utf-8') as f:
                data = yaml.safe_load(f) or {}
            return data.get('regime_router', data) or {}
        except Exception as e:
            logger.warning(f'读取路由配置失败，使用内置默认: {e}')
            return {}

    # ------------------------------------------------------------------
    # ★★【2026-10-09 REQ-2026-009 ✓】**判档（唯一入口）** ✗→✓ ★★
    #   ⚠️ 旧"纯阈值分档 + 缓冲带（迟滞）"（`_band_of` / `_lower_bound` / `classify` ✗）
    #     **已整体删除** ✗✓（用户口径 ③："只是分档的规则变化了" ✓）。
    # ------------------------------------------------------------------
    def judge(self, trade_date: str) -> Dict:
        """**判档 = 复用大盘 ADX 三档** ✓（单一真源 ✓；纯查询、**无状态** ✓）

        判据 ✓：`trading/index_adx_filter.py::index_position_cap()` ✓：
          · 传 **`backtest_gate_config(self.cfg)`** ✓ ⇒ **硬钉 T-1** ✓（防前视 ✓，
            与普通回测、与**逐票闸门**逐字同口径 ✓）；
          · 传 `index_code=self.index_code` ✓（= yaml `index_code` ✓，与闸门同一指数 ✓）；
          · 返回 `rule_id` ✓（`'high'`/`'low'`/`'other'` ✓）⇒ 由 `_REGIME_BY_RULE_ID` 映射档位键 ✓；
          · ⚠️ **缺数据**（`error` 非空 ✓）⇒ `rule_id='other'` ✓ ⇒ **兜底** ✓（保守 ✓，与闸门同取向 ✓）。

        Returns:
            `index_position_cap` 的原始返回 ✓（含 `cap/rule_id/rule/adx/dir/error/...` ✓）
        """
        from trading.index_adx_filter import (backtest_gate_config,
                                              index_position_cap)
        return index_position_cap(str(trade_date or ''),
                                  backtest_gate_config(self.cfg),
                                  index_code=self.index_code)

    @staticmethod
    def regime_of_rule_id(rule_id) -> str:
        """`rule_id` ⇒ **档位键**（沿用旧名 ✓）；未知值 ⇒ **兜底档** ✓（保守 ✓）"""
        return _REGIME_BY_RULE_ID.get(str(rule_id or ''), '震荡')

    @staticmethod
    def tag_of_rule_id(rule_id) -> str:
        """`rule_id` ⇒ **判据名** ✓（'规则1' / '规则2' / '兜底' ✓，**仅展示用** ✓）"""
        return _TAG_BY_RULE_ID.get(str(rule_id or ''), '兜底')

    # ------------------------------------------------------------------
    # 状态持久化
    # ------------------------------------------------------------------
    def _load_state(self) -> Dict:
        if self.in_memory:
            return dict(self._mem_state)
        try:
            if self.state_path.exists():
                with open(self.state_path, 'r', encoding='utf-8') as f:
                    return json.load(f) or {}
        except Exception as e:
            logger.warning(f'读取 regime 状态失败，按空状态处理: {e}')
        return {}

    def _save_state(self, state: Dict) -> None:
        if self.in_memory:
            self._mem_state = dict(state)
            return
        try:
            self.state_path.parent.mkdir(parents=True, exist_ok=True)
            state = dict(state)
            state['updated_at'] = datetime.now().strftime('%Y-%m-%d %H:%M:%S')
            with open(self.state_path, 'w', encoding='utf-8') as f:
                json.dump(state, f, ensure_ascii=False, indent=2)
        except Exception as e:
            logger.warning(f'保存 regime 状态失败（不影响决策）: {e}')

    # ------------------------------------------------------------------
    # ADX 读取（防前视：只用 trade_date 及之前）
    # ------------------------------------------------------------------
    def _read_adx(self, trade_date: str) -> Optional[Dict]:
        """读取 trade_date 当日 ADX；当日无数据时回退到不晚于该日的最近一条"""
        from trading.market_index_adx_dao import MarketIndexADXDAO

        d = str(trade_date).replace('-', '')
        dao = MarketIndexADXDAO()

        rec = dao.query_by_date(d, self.index_code)
        if rec:
            return rec

        # 回退：取 <= d 的最近一条（避免当日 ADX 尚未生成时无法决策）
        # ★【2026-10-05 适配 ✓】起点**不再写死 `20200101`** ✗→✓（与 `_warmup_dates()` 的
        #   `19000101` 口径一致 ✓）—— 原值对"历史更短/更晚发布"的指数 ✗（如科创50 2019-12-31 ✓）
        #   会在回退时**截掉更早的行** ✗ ⇒ 预热/方向判定可能少算 ✗✓。
        try:
            rows = dao.query_range('19000101', d, self.index_code) or []
            if rows:
                return rows[-1]
        except Exception as e:
            logger.debug(f'回退查询 ADX 失败: {e}')
        return None

    # ★【2026-10-09 REQ-2026-009 ✓】原 `raw_regime()`（旧 band "即时档" ✗）**已删除** ✗✓
    #   —— 新判据请看 `judge()` ✓；档位键/判据名见 `regime_of_rule_id()` / `tag_of_rule_id()` ✓。

    def recent_adx(self, trade_date: str, days: int = 5) -> List[Dict]:
        """读取【截至 trade_date（含当日）】的最近 N 个交易日 ADX（日期升序）

        仅用于日志展示/排查（防前视：查询上界 = trade_date，不含未来数据）。
        查询失败或无数据时返回空列表，绝不抛出。
        """
        try:
            from trading.market_index_adx_dao import MarketIndexADXDAO

            d = str(trade_date).replace('-', '')
            # 往前取 40 个自然日，足以覆盖 N 个交易日（含长假）
            start = (datetime.strptime(d, '%Y%m%d')
                     - timedelta(days=40)).strftime('%Y%m%d')
            rows = MarketIndexADXDAO().query_range(start, d, self.index_code) or []
            return rows[-days:] if len(rows) > days else rows
        except Exception as e:
            logger.debug(f'读取近 {days} 日 ADX 失败({trade_date}): {e}')
            return []

    # ------------------------------------------------------------------
    # ★【2026-09-27 用户要求 ✓】**判定依据**（一行 ✓，可直接 grep ✓）
    # ------------------------------------------------------------------
    def _basis_line(self, trade_date: str, cap: Dict, regime: str,
                    count: int = 0, source: str = '') -> str:
        """把"这一天**为什么**是这个档"压成**一行** ✓（字段顺序固定 ⇒ 可 grep/比对 ✓）

        字段 ✓：`日期` · `档位`（**沿用键名** ✓）· ★**`判据`**（规则1/规则2/兜底 ＋ `rule_id` ✓）·
        `ADX` ✓ · `dir` ✓ · `连续/门槛日递增`（仅规则1 ✓）· `归因`（**人话** ✓）·
        `数据`（缺数据 ⇒ 兜底 ✓）· `来源` ✓ · `确认`（`confirm_days>1` 时 ✓）。

        ⚠️ 纯日志 ✓：**不参与**任何判定 ✗（可安全删除 ✓）。
        """
        cap = cap or {}
        rid = cap.get('rule_id')
        state = str(cap.get('state') or '')
        bits = [f'日期={trade_date}',
                f'档位={regime or "-"}',
                f'状态={state or "数据缺失"}',
                f'方向={cap.get("direction") or "-"}',
                f'阶段={cap.get("phase") or "-"}',
                f'ADX={cap.get("adx") if cap.get("adx") is not None else "-"}',
                f'dir={cap.get("dir") or "-"}',
                f'DI差={cap.get("di_diff") if cap.get("di_diff") is not None else "-"}',
                f'价格确认={"是" if cap.get("price_ok") else "否"}',
                f'MA20={"是" if cap.get("ma20_ok") else "否"}',
                f'仓位上限={float(cap.get("cap") or 0.0):.0%}',
                f'允许买={"是" if cap.get("allow_buy") else "否"}',
                f'允许加={"是" if cap.get("allow_add") else "否"}',
                f'强制清仓={"是" if cap.get("force_clear") else "否"}',
                f'判据={self.tag_of_rule_id(rid)}({rid or "-"})']
        if cap.get('error'):
            bits.append(f'数据={cap.get("error")}⇒保守兜底')
        if source:
            bits.append(f'来源={source}')
        if count:
            bits.append(f'确认={count}/{self.confirm_days}')
        return '[RegimeRouter] 判定依据 ✓ ' + ' '.join(bits)

    # ------------------------------------------------------------------
    # ★★【2026-10-09 REQ-2026-009 ✓】**预热已不需要** ✗→✓（判据无状态 ✓）★★
    #   ⚠️ 原 `_warmup_dates()`（取全历史 ADX 交易日 ✓）**已删除** ✗✓
    #     —— 旧状态机（`band`/`dir` 逐日递推 ✗）是路径依赖才需预热 ✓；
    #     新判据**逐日独立可判** ✓（规则1 的"连续 ≥2 天"由**数据回溯**得出 ✓）。
    # ------------------------------------------------------------------

    def ensure_warmed(self, trade_date: Optional[str] = None) -> int:
        """**no-op** ✓（保留仅为兼容调用方 ✓ —— **判档已无状态，无需预热** ✗✓）

        ⚠️ 为什么不再需要 ✗✓（设计说明书 REQ-2026-009 §3.4 ✓）：
          新判据是"**对该日期直接判定**"✓ ——
            · 规则1 的"连续 ≥2 天 + 门槛日递增"由**数据回溯**算出 ✓；
            · 规则2 的"收盘 > MA20"同理 ✓；
          ⇒ **任一交易日都可独立判定** ✓ ⇒ 结果与"回测起点"无关 ✓（§5-A4 ✓）。
        ⇒ 旧"全历史逐日回放"（`_warmup_dates` ✗）**已删除** ✗✓。

        Returns:
            **0** ✓（永远 ✓ —— 不再回放任何历史 ✓，调用方无需改动 ✓）
        """
        return 0

    # ------------------------------------------------------------------
    # 主入口
    # ------------------------------------------------------------------
    def decide(self, trade_date: str, persist: bool = True,
               verbose: bool = True) -> RouteDecision:
        """输出路由决策；任何异常均回退 disabled，绝不抛出

        ★★【2026-10-09 REQ-2026-009 ✓】**判档已改为复用大盘 ADX 三档** ✗→✓ ★★
          · 判据 = `judge(trade_date)` ✓（= `index_position_cap()['rule_id']` ✓，**单一真源** ✓）；
          · **无状态** ✓ ⇒ 不再读写状态机 ✓（`persist` 参数**保留但已无效** ✗✓，仅为签名兼容 ✓）；
          · 档位键**沿用旧名** ✓（`明确`/`萌芽`/`震荡` ✓）⇒ yaml/界面**零改动** ✓；
          · 四键（`selector`/`timing`/`position`/`buy_execution`）**一律取自配置** ✓（你在前端设置 ✓）。

        ⚠️ **防前视（重要）**：入参 `trade_date` 是【信号日】✓，调用方必须传
        **前一交易日（T-1）** ✓（`RegimeBacktestEngine._decide` 已如此 ✓）；
        `judge()` 内部再经 `backtest_gate_config` ✓ **硬钉 T-1** ✓ ⇒ **双保险** ✓。

        Args:
            trade_date: 【信号日】✓（调用方须传 **T-1** ✓）
            persist: ⚠️ **已无效** ✗（判档无状态 ✓；保留仅为调用方签名兼容 ✓）
            verbose: 是否输出「**判定依据**」一行 ✓（默认**开** ✓）——
                这是本次决策**唯一**的 INFO 明细 ✓；字段见 `_basis_line()` ✓
                （`档位/判据/ADX/dir/连续/门槛日递增/归因/来源` ✓）。
                ⚠️ 该开关**只影响日志** ✗ —— **不改**任何判定 ✓。
        """
        decision = RouteDecision()
        try:
            if not self.enabled and not self.manual.get('enabled'):
                decision.source = 'disabled'
                return decision

            # ★★【2026-10-09 REQ-2026-009 ✓】**判档 = 大盘 ADX 三档** ✗→✓（**无状态** ✓）★★
            #   · 旧"状态机推进（`band` 迟滞 ✗ + `dir` ✗）+ `regime_of`"**已整体移除** ✗✓；
            #     新判据**自带确认**（规则1：连续≥2天 ＋ 门槛日递增 ✓；规则2：收盘>MA20 ✓，
            #     见设计说明书 §3.4 ✓）⇒ **不需要**任何状态/预热 ✓；
            #   · ⚠️ 旧字段 `raw_regime`（旧 band 即时档 ✗）**恒为空** ✓（保留字段仅为兼容 ✓）；
            #   · 防前视 ✓：`judge()` 内部经 `backtest_gate_config` **硬钉 T-1** ✓
            #     （与普通回测、与逐票闸门**逐字同口径** ✓）。
            cap = self.judge(trade_date)                        # ★ 唯一判据（七态）✓
            raw_state = str(cap.get('state') or '')
            try:
                from utils.regime7_state import STATE_LABELS
            except Exception:
                STATE_LABELS = ()
            regime = raw_state if raw_state in STATE_LABELS else '震荡'
            rid = str(cap.get('rule_id') or ('high' if float(cap.get('cap') or 0) >= 0.999
                                             else ('low' if float(cap.get('cap') or 0) > 0
                                                   else 'other')))
            decision.rule_id = rid
            decision.state = raw_state
            decision.tag = raw_state or self.tag_of_rule_id(rid)
            decision.rule = str(cap.get('rule') or '')
            decision.adx = cap.get('adx')
            decision.dir = str(cap.get('dir') or '')
            decision.high_streak = cap.get('high_streak')
            decision.high_step_up = cap.get('high_step_up')
            decision.error = str(cap.get('error') or '')
            decision.direction = str(cap.get('direction') or '')
            decision.phase = str(cap.get('phase') or '')
            decision.position_cap = float(cap.get('cap') or 0.0)
            decision.allow_buy = bool(cap.get('allow_buy'))
            decision.allow_add = bool(cap.get('allow_add'))
            decision.force_clear = bool(cap.get('force_clear'))
            decision.state_date = str(cap.get('state_date') or '')
            decision.di_diff = cap.get('di_diff')
            decision.price_ok = cap.get('price_ok')
            decision.ma20_ok = cap.get('ma20_ok')
            decision.basis = str(cap.get('basis') or '')

            # ★ 确认天数（★ **无状态实现** ✓：前溯若干交易日的**同一判据** ✓）
            #   ⚠️ 与旧"状态机连续计数"**不同** ✗✓：旧法靠逐日递推的状态（路径依赖 ✗），
            #     本法则**独立回放**（`_confirm_count` ✓）⇒ 结果与回测起点**无关** ✓（§5-A4 ✓）。
            #   ⚠️ `confirm_days = 1`（**当前 yaml 取值** ✓）⇒ **不附加确认** ✓（零额外查询 ✓）。
            count = 1
            if self.confirm_days > 1:
                count = self._confirm_count(trade_date, raw_state or regime)
                if count < self.confirm_days and not self.init_immediate:
                    decision.source = 'pending'
                    decision.confirm_count = count
                    if verbose:
                        logger.info(self._basis_line(trade_date, cap, regime,
                                                     count, 'pending'))
                    return decision

            if verbose:
                logger.info(self._basis_line(trade_date, cap, regime, count, 'auto'))
            result = self._build(regime, decision, count, source='auto')
            logger.debug(f'[RegimeRouter] 生效决策: {result.regime}（{result.tag}）| '
                         f'选股={result.selector_strategy or (NO_SELECTION_LABEL + "(结果置0)")} '
                         f'择时={result.timing_strategy} '
                         f'仓位={result.position_ratio:.0%}')   # ★ 四者**均取自配置** ✓
            return result

        except Exception as e:
            logger.warning(f'[RegimeRouter] 决策异常，回退 disabled: {e}')
            return RouteDecision(source='disabled')

    def _confirm_count(self, trade_date: str, state_key: str) -> int:
        """前溯同七态天数（confirm_days > 1 时附加确认；默认 1 不附加）"""
        n = max(1, int(self.confirm_days or 1))
        if n <= 1:
            return 1
        try:
            from utils.trade_date_utils import get_previous_trading_day
        except Exception:
            return 1
        cnt, d = 1, str(trade_date or '')
        for _ in range(n - 1):
            try:
                d = get_previous_trading_day(d) or ''
            except Exception:
                d = ''
            cur = str((self.judge(d) or {}).get('state') or '') if d else ''
            if not d or cur != state_key:
                break
            cnt += 1
        return cnt

    def _build(self, regime: str, decision: RouteDecision, count: int,
               source: str = 'auto') -> RouteDecision:
        """按 regime 查表 + 应用人工覆盖 ✓

        【2026-09-26 ✗→✓】原第 3 步"方向过滤（-DI>+DI 不开新仓 ✓）"**已整体删除** ✗
        （实证从未生效 ✓，见 `DEFAULT_CONFIG` 注释 ✓）⇒ 入参 `adx_rec` 随之移除 ✓。
        """
        rule = self.rules.get(regime)
        if not rule:
            rule = DEFAULT_RULES.get(regime)
        if not rule:
            logger.debug(f'路由表缺少 regime={regime}，回退 disabled')
            decision.source = 'disabled'
            return decision

        decision.regime = regime
        decision.selector_strategy = rule.get('selector') or ''
        # 选股「空值」= 空仓：归一化为空串（避免被当策略名去选股），并打标记；
        # 调用方（回测引擎）据 no_selection 把当日选股结果置 0
        decision.no_selection = is_no_selection(decision.selector_strategy)
        if decision.no_selection:
            decision.selector_strategy = ''
        decision.timing_strategy = rule.get('timing') or ''
        decision.position_ratio = float(rule.get('position', 1.0))
        # 买入执行方式：缺省按方向推导（多头 open / 空头 ma_limit）
        decision.buy_execution = (rule.get('buy_execution')
                                  or default_buy_execution(regime))
        decision.confirm_count = count
        decision.source = source

        # 人工覆盖优先
        if self.manual.get('enabled'):
            if self.manual.get('selector'):
                decision.selector_strategy = self.manual['selector']
                # 人工覆盖同样支持「空值」（空仓）
                decision.no_selection = is_no_selection(decision.selector_strategy)
                if decision.no_selection:
                    decision.selector_strategy = ''
            if self.manual.get('timing'):
                decision.timing_strategy = self.manual['timing']
            if self.manual.get('position') is not None:
                decision.position_ratio = float(self.manual['position'])
            decision.source = 'manual'
            logger.info(f'[RegimeRouter] 人工覆盖生效: '
                        f'选股={decision.selector_strategy or (NO_SELECTION_LABEL + "(结果置0)")} '
                        f'择时={decision.timing_strategy} 仓位={decision.position_ratio:.0%}')

        return decision

    # ------------------------------------------------------------------
    # 辅助
    # ------------------------------------------------------------------
    def reset_state(self) -> None:
        """清空平滑状态（回测开始/测试用）"""
        self._save_state({'active_regime': '', 'pending_regime': '', 'pending_count': 0})
