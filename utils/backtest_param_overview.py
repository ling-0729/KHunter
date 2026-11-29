# -*- coding: utf-8 -*-
"""回测参数「**条目式总览**」构建器 ✓（**只读** ✗✓）

★★ 背景 ✓（2026-10-10 用户要求 ✓）★★
  用户原话 ✓①："**参数保存，展示不对**" ✓；
  用户原话 ✓②："我希望**按条目式清楚展示各个参数的情况**。现在有点混乱" ✓。

  问题实况 ✗✓（已实测定位 ✓）：
    · 「回测配置」面板只回填 **yaml 里显式写过的键** ✗（`backtest_config_store`
      按 `ALL_KEYS` 过滤 ✓）⇒ 实测 **yaml 仅 22/39 键** ✓ ⇒ 其余 **17 键控件留空** ✗✓
      （`index_cap_high_adx` / `index_cap_high_min_days` / `index_cap_low_adx` /
        `index_cap_ma_period` / `adx_*` … ✓），**而引擎里都有内置默认值** ✓
      ⇒ 用户看到"**面板空白、日志有值**"✗ ⇒ 无从判断到底按什么在跑 ✗；
    · 真生效值 + 来源**只出现在日志** ✓，且是 `describe_*` 的**一长坨字符串** ✗
      （`【回测参数·普通引擎】 仓位上限: …` ✓）⇒ 正是用户说的"**有点混乱**"✗。

★★ 本模块的三条硬口径 ✓（改本文件前务必遵守 ✗✓）★★
  ① **不造第二份真值** ✗：每个值都调**所属模块自己的解析器** ✓
     （`is_*/resolve_*` ✓）或 `backtest_mode.effective()` ✓（优先级链唯一入口 ✓）
     ⇒ 与**回测引擎实际取值同源** ✓ ⇒ 面板不可能"看着有值、跑起来另一个值"✗✓。
     ⚠️ **绝不**在本文件里再抄一份默认值 ✗（那正是本仓库历史上
       "三层漂移 ⇒ 批量回测与单次回测差一倍"✗ 的成因 ✓）。
  ② **来源用公共判据** ✗：`backtest_mode.is_explicit()` ✓ —— 它看**三层**
     （请求 config ✓ / yaml **顶层** ✓ / yaml `backtest:` 节 ✓）。
     ⚠️ 只看 `config` 会把 yaml **顶层**键（如 `enable_limit_up_check` ✓）误标成
       "内置默认"✗（`is_explicit` 的 docstring 明确记着这次实测踩坑 ✓）。
  ③ **绝不抛** ✗：本模块**纯展示** ✓ ⇒ 单项失败只影响该项 ✓（标红提示 ✓），
     整页/整接口照常 ✓（与 `describe_*` 同取向 ✓）。

⚠️ 与 `describe_*` 的关系 ✓：**不替代**它们 ✗ ——
  日志仍是引擎的"逐字自证" ✓（A/B 排查靠它 ✓）；本模块只是把**同一批真值**
  重新组织成**条目** ✓ 供面板渲染 ✓（口径同源 ⇒ 两边不会打架 ✗✓）。
"""
from __future__ import annotations

import importlib
import logging
from typing import Any, Dict, List, Optional

logger = logging.getLogger(__name__)

#: 来源标注 ✓（与 `backtest_engine.log_backtest_params._src` / `describe_switches`
#:   的用词保持一致 ✓ —— 免得同一件事在日志和面板里叫两个名字 ✗✓）
SRC_CONFIG = '配置'
SRC_PRESET = '模式预设'
SRC_DEFAULT = '内置默认'
SRC_HARDCODE = '硬编码'

#: ★★ **已废弃键** ✗✓（仍可能残留在 yaml / DB 里 ✓，但**已不参与回测** ✗）★★
#   用户原话 ✓（2026-10-10）："还有 **`buy_amount=30000` 这种已经不适用了**，但是新增的
#     参数没有看到" ✓ ⇒ 总览**不再列出**它们 ✓（否则又是一处"看着像在跑的参数"✗ 误导 ✓）。
#   ⚠️ 判定依据 ✗✓：面板控件**已删**（`web/templates/index.html` 里无 `params-buy-amount` ✓，
#     实测确认 ✓）+ 回测下单金额已改为**按信号股数 / 半份凯利** ✓ ⇒ 该键不再被读取 ✓。
#   ⚠️ **不要**把它从 `backtest_config_store` 白名单里删 ✗ —— 它仍在 yaml 里 ✓，
#     删了白名单会让前端"保存其它参数"时把它当未知键处理 ✗（且历史记录要能对上 ✓）。
DEPRECATED_KEYS: Dict[str, str] = {
    'buy_amount': '单笔买入金额 —— 已废弃 ✗：回测下单价改按**信号股数 / 半份凯利** ✓'
                  '（面板控件已于 2026-10-09 按用户要求删除 ✓；yaml 若仍有残留值 ✓ 无影响 ✓）',
}

#: ★ 展示**格式** ✓（不是真值 ✓）
FMT_BOOL = 'bool'
FMT_RATIO = 'ratio'      # 0~1 ⇒ 显示为 %
FMT_NUM = 'num'
FMT_TEXT = 'text'


def _mod(name: str):
    """**延迟导入** ✓（`utils/` 与 `trading/` 互相引用 ⇒ 模块级 import 会成环 ✗）"""
    if name in ('backtest_mode', 'stock_adx_state', 'backtest_config_store'):
        return importlib.import_module('utils.' + name)
    return importlib.import_module('trading.' + name)


def _fmt(value: Any, kind: str = FMT_TEXT, suffix: str = '') -> str:
    """把值渲染成人读文本 ✓（`None` ⇒ `—` ✓，绝不抛 ✗）"""
    if value is None:
        return '—'
    try:
        if kind == FMT_BOOL:
            return ('开' if value else '关') + suffix
        if kind == FMT_RATIO:
            return f'{float(value) * 100:.0f}%' + suffix
        if kind == FMT_NUM:
            return (f'{float(value):g}' if isinstance(value, float)
                    else str(value)) + suffix
        return str(value) + suffix
    except Exception:
        return str(value) + suffix


def _source(key: str, cfg: Dict, ec: Dict, pres: Dict,
            override: Optional[str] = None) -> str:
    """**来源** ✓：显式（三层 ✓）⇒ `配置` ✓；模式预设 ✓；否则内置默认 ✓"""
    if override:
        return override
    try:
        if _mod('backtest_mode').is_explicit(key, cfg, ec):
            return SRC_CONFIG
    except Exception:
        pass
    if isinstance(pres, dict) and key in pres:
        return SRC_PRESET
    return SRC_DEFAULT


def _row(key: str, label: str, value: Any, source: str, note: str = '',
         kind: str = FMT_TEXT, suffix: str = '') -> Dict:
    """**一条** ✓（= 用户要的"条目" ✓）"""
    return {
        'key': key,
        'label': label,
        'value': _fmt(value, kind, suffix),
        'raw': value if isinstance(value, (str, int, float, bool)) else None,
        'source': source,
        'note': note,
    }


def _group(name: str, rows: List[Dict], note: str = '') -> Dict:
    return {'name': name, 'note': note, 'rows': rows}


def _safe(fn, *args) -> Any:
    """调解析器 ✓（**失败 ⇒ None** ✗，绝不让展示把接口打挂 ✗）"""
    try:
        return fn(*args)
    except Exception as e:                       # noqa: BLE001 —— 展示用 ✓
        logger.debug(f'参数总览：解析失败（按 None 处理 ✓）: {e}')
        return None


# ============================================================================
# 各分组 ✓（值全部来自**所属模块的解析器** ✓）
# ============================================================================

def _rows_switches(cfg: Dict, ec: Dict, pres: Dict) -> List[Dict]:
    """回测模式与总开关 ✓"""
    S = _mod('stock_adx_filter')
    I = _mod('index_adx_filter')
    P = _mod('pool_entry_rules')
    mode = _safe(_mod('backtest_mode').resolve_mode, cfg, ec)
    po = _safe(P.resolve_pool_entry_mode, cfg, ec)
    rows = [
        _row('backtest_mode', '回测模式', mode,
             _source('backtest_mode', cfg, ec, pres),
             'legacy = 旧口径 ✓；adx = 按 ADX 口径（个股闸门 + 仓位上限）✓'),
        _row('enable_stock_adx_filter', '个股 ADX 闸门',
             _safe(S.is_adx_filter_enabled, cfg),
             _source('enable_stock_adx_filter', cfg, ec, pres),
             '首仓 + 加仓共用同一判据 ✓（`adx` 模式预设 = 开 ✓）', FMT_BOOL),
        _row('enable_add_open_rise_check', '加仓「开盘涨跌幅 ±4%」护栏',
             _safe(S.is_add_open_rise_enabled, cfg),
             _source('enable_add_open_rise_check', cfg, ec, pres),
             '默认**关** ✗（加仓此前完全不过滤 ⇒ 供 A/B ✓）', FMT_BOOL),
        _row('enable_index_position_cap', '大盘仓位上限总开关',
             _safe(I.is_index_position_cap_enabled, cfg),
             _source('enable_index_position_cap', cfg, ec, pres),
             '按**持仓比例**停开新仓 ✓（**加仓不受限** ✗✓）', FMT_BOOL),
        _row('skip_selection_when_no_new_position', '不开新仓 ⇒ 跳过选股',
             _safe(I.should_skip_selection_when_blocked, cfg),
             _source('skip_selection_when_no_new_position', cfg, ec, pres),
             '关 ⇒ 选股/评分照跑、结果置 0 ✓（旧行为 ✓）', FMT_BOOL),
        _row('pool_entry_mode', '入池模式', po,
             _source('pool_entry_mode', cfg, ec, pres),
             'scored=否决+评分 ✓ / veto_only=免评分 ✓ / direct=直通 ✓'),
        # ★★【2026-10-10 用户反馈 ✓】**补齐两个管辖键** ✗→✓ ★★
        #   用户原话 ✓："**新增的参数没有看到**" ✓ —— 实测缺口就是这两个 ✓：
        #     · `pool_order` ✓ = **买入股票池排序** ✓（REQ-2026-008 ✓ 2026-10-08 **新增** ✓）
        #     · `score_threshold` ✓ = 评分门槛 ✓
        #   根因 ✗✓：本模块原先**手写**条目清单 ✗ ⇒ 新增键时**不会自动出现** ✗
        #     ⇒ 除本处补齐外 ✓，`build_overview()` 末尾加了**完备性兜底** ✓
        #       （凡管辖键未覆盖 ⇒ 自动补一行 ✓）⇒ 以后**不可能再漏** ✓✓。
        _row('pool_order', '买入股票池排序',
             _safe(_mod('backtest_mode').effective, 'pool_order', cfg, ec, None),
             _source('pool_order', cfg, ec, pres),
             '留空 ⇒ 跟随 `reverse_pool_order` ⇒ 再回落 `added_asc` ✓；'
             '白名单值：`added_asc` / `added_desc` / `mid_score` ✓'),
        _row('score_threshold', '评分门槛（入池评分用）',
             cfg.get('score_threshold'),
             _source('score_threshold', cfg, ec, pres),
             '仅 `pool_entry_mode=scored` 时生效 ✓（低于此分不入池 ✓）', FMT_NUM),
        _row('enable_no_new_high_exit', '三日未创新高 ⇒ 卖出',
             _safe(_mod('backtest_mode').effective, 'enable_no_new_high_exit',
                   cfg, ec, False),
             _source('enable_no_new_high_exit', cfg, ec, pres),
             '默认**关** ✗（自适应回测另有同名总开关 ✓）', FMT_BOOL),
    ]
    return rows


def _rows_stock_adx(cfg: Dict, ec: Dict, pres: Dict) -> List[Dict]:
    """个股 ADX 闸门（入场口径）✓"""
    S = _mod('stock_adx_filter')
    St = _mod('stock_adx_state')
    raw_rng = _safe(_mod('backtest_mode').effective, 'adx_entry_range', cfg, ec, None)
    rng = _safe(St.resolve_entry_ranges, raw_rng) or []
    rng_txt = ' ∪ '.join(f'{a:g} < ADX < {b:g}' for a, b in rng) or '—'
    raw_bd = _safe(_mod('backtest_mode').effective, 'adx_entry_bands', cfg, ec, None)
    bd = _safe(St.resolve_entry_bands, raw_bd) or ()
    raw_dm = _safe(_mod('backtest_mode').effective, 'adx_dir_mode', cfg, ec, None)
    dm = _safe(St.resolve_dir_mode, raw_dm) or '—'
    em = _safe(_mod('backtest_mode').effective, 'adx_entry_mode', cfg, ec, None)
    return [
        _row('adx_entry_mode', '入场口径', em or 'range',
             _source('adx_entry_mode', cfg, ec, pres),
             'range = 按 ADX 区间 ✓；band = 按档位集合 + 高位守门 ✓'),
        _row('adx_entry_range', '入场 ADX 区间（**只约束首仓** ✓）', rng_txt,
             _source('adx_entry_range', cfg, ec, pres),
             '★ **加仓完全不校验 ADX 区间/上界** ✗✓（只看方向 ✓）'),
        _row('adx_entry_bands', '入场档位集合（band 口径用 ✓）',
             '、'.join(str(x) for x in bd) or '—',
             _source('adx_entry_bands', cfg, ec, pres),
             '默认只放「明确」✓'),
        _row('adx_dir_mode', '方向口径', dm,
             _source('adx_dir_mode', cfg, ec, pres),
             'two_day = 两日同向 ✓（默认 ✓）；epsilon = |Δ|≤ε 保持 ✓'),
        _row('adx_entry_require_above_ma', '首仓：收盘(T-1) > MA',
             _safe(S.is_entry_above_ma_required, cfg),
             _source('adx_entry_require_above_ma', cfg, ec, pres),
             '默认**开** ✓', FMT_BOOL),
        _row('adx_add_require_above_ma', '加仓：收盘(T-1) > MA',
             _safe(S.is_add_above_ma_required, cfg),
             _source('adx_add_require_above_ma', cfg, ec, pres),
             '★ **独立开关** ✓（与首仓分开 ✓，可各自 A/B ✓）', FMT_BOOL),
        _row('adx_entry_ma_period', 'MA 周期', _safe(S.resolve_entry_ma_period, cfg),
             _source('adx_entry_ma_period', cfg, ec, pres),
             '非法（<2 / >250）⇒ 回落 20 ✓', FMT_NUM),
        _row('adx_use_signal_day', '取 ADX/收盘的时点',
             _safe(S.resolve_use_signal_day, cfg),
             _source('adx_use_signal_day', cfg, ec, pres),
             '关 = 取信号日前一根（**回测**口径 ✓）；实盘未显式时注入开 ✓',
             FMT_BOOL),
    ]


def _rows_index_cap(cfg: Dict, ec: Dict, pres: Dict) -> List[Dict]:
    """大盘仓位上限（**只剩 v2.2**：r1~r5 每档 + 其他档 + 拥挤度阈值）✓"""
    I = _mod('index_adx_filter')
    r = _safe(I.resolve_position_cap_rules, cfg) or {}
    src = lambda k: _source(k, cfg, ec, pres)     # noqa: E731 —— 组内简写 ✓
    _v22 = _safe(I.resolve_v22_rules, cfg) or {}
    return [
        _row('index_adx_code', '判定用指数', _safe(I.resolve_index_adx_code, cfg),
             src('index_adx_code'), '兜底 `000985.CSI` ✓（全A）'),
        _row('index_adx_dir_mode', '大盘方向判定',
             {'two_day': '2 日同向', 'epsilon': '单日变化超阈值'}.get(
                 _safe(I.resolve_index_adx_dir_mode, cfg),
                 _safe(I.resolve_index_adx_dir_mode, cfg)),
             src('index_adx_dir_mode'),
             '默认 **2 日同向** ?（连续两日同向才改方向 ?）'),
        _row('index_cap_ma_period', '大盘 MA 周期（v2.2 均线条件用）',
             r.get('ma_period'), src('index_cap_ma_period'),
             '非法 ⇒ 回落 20 ✓', FMT_NUM),
        # ★★【2026-11-12 用户要求 ✓】**v2.2 每档独立配置**（阈值 / 方向 / 均线 / 仓位）★★
        #   每档 5 行 ✓（`min/max/dir/ma/ratio` ✓）—— 总览必须**逐键可见** ✓
        #   （否则会被“未覆盖自动补录”当成无名行 ✗）。
        # ★【2026-11-12 ✓】最终三条规则中的「旧规则1 / 旧规则2」（高优先）
        _row('index_cap_high_adx', '规则1：ADX 下限（不含）',
             (_v22.get('legacy') or {}).get('high_adx'), src('index_cap_high_adx'),
             '', FMT_NUM),
        _row('index_cap_high_adx_upper', '规则1：ADX 上限（不含，默认 45）',
             (_v22.get('legacy') or {}).get('high_adx_upper'),
             src('index_cap_high_adx_upper'), '≥上限 ⇒ 不再按旧规则1 满仓 ✓', FMT_NUM),
        _row('index_cap_high_min_days', '规则1：连续 ≥N 天',
             (_v22.get('legacy') or {}).get('high_min_days'),
             src('index_cap_high_min_days'), '且门槛日须递增 ✓', FMT_NUM),
        _row('index_cap_high_ratio', '规则1：仓位上限',
             (_v22.get('legacy') or {}).get('high_ratio'), src('index_cap_high_ratio'),
             '', FMT_RATIO),
        _row('index_cap_ret60_floor', '规则1：ret60 阈值',
             (_v22.get('legacy') or {}).get('ret60_floor'), src('index_cap_ret60_floor'),
             'ret60 > 本值 或 收上 MA（二者其一）✓', FMT_NUM),
        _row('index_cap_ret60_ma_period', '规则1：反转通道 MA 周期',
             (_v22.get('legacy') or {}).get('ret60_ma_period'),
             src('index_cap_ret60_ma_period'), '', FMT_NUM),
        _row('index_cap_low_adx', '规则2：ADX 上限（不含）',
             (_v22.get('legacy') or {}).get('low_adx'), src('index_cap_low_adx'),
             '', FMT_NUM),
        _row('index_cap_low_min_days', '规则2：连续 ≥N 天',
             (_v22.get('legacy') or {}).get('low_min_days'), src('index_cap_low_min_days'),
             '且门槛日须递增 ✓', FMT_NUM),
        _row('index_cap_low_ratio', '规则2：仓位上限',
             (_v22.get('legacy') or {}).get('low_ratio'), src('index_cap_low_ratio'),
             '', FMT_RATIO),
        _row('index_cap_low_require_above_ma', '规则2：收盘 > MA',
             (_v22.get('legacy') or {}).get('low_require_above_ma'),
             src('index_cap_low_require_above_ma'), 'MA 周期见下方 ✓', FMT_BOOL),
        *[row for t in (_v22.get('tiers') or []) for row in (
            _row(f'index_cap_v22_{t["name"]}_min',
                 f'v22 {t["name"]}：ADX 下限（含）', t['min'],
                 src(f'index_cap_v22_{t["name"]}_min'),
                 '空 = −∞ ✓', FMT_NUM),
            _row(f'index_cap_v22_{t["name"]}_max',
                 f'v22 {t["name"]}：ADX 上限（不含）', t['max'],
                 src(f'index_cap_v22_{t["name"]}_max'),
                 '空 = +∞ ✓（区间 [下限, 上限) ✓）', FMT_NUM),
            _row(f'index_cap_v22_{t["name"]}_dir',
                 f'v22 {t["name"]}：方向',
                 I.V22_DIR_LABEL.get(str(t['dir']), t['dir']),
                 src(f'index_cap_v22_{t["name"]}_dir'),
                 'both_up = ADX↑∧指数↑ / adx_down_index_up = ADX↓∧指数↑ / any ✓',
                 FMT_TEXT),
            _row(f'index_cap_v22_{t["name"]}_ma',
                 f'v22 {t["name"]}：均线条件',
                 ('收盘 > MA' + str(int(_v22.get('ma_period') or 20))) if t['ma'] else '不要求',
                 src(f'index_cap_v22_{t["name"]}_ma'),
                 '周期复用 `index_cap_ma_period` ✓', FMT_TEXT),
            _row(f'index_cap_v22_{t["name"]}_ratio',
                 f'v22 {t["name"]}：仓位上限', t['ratio'],
                 src(f'index_cap_v22_{t["name"]}_ratio'),
                 '★ v22 专用（求值 r1→r5、区间命中即占用 ✓）', FMT_RATIO),
        )],
        _row('index_cap_v22_other_ratio', 'v22：其他档仓位（未落入任何一档 / 缺数据）',
             _v22.get('other_ratio'), src('index_cap_v22_other_ratio'),
             '默认 **0% = 不允许开仓** ✓', FMT_RATIO),
        _row('index_cap_use_signal_day', '档位取「信号日当天」',
             _safe(I.resolve_cap_use_signal_day, cfg),
             src('index_cap_use_signal_day'),
             '默认关 = 取前一根（回测 ✓）；实盘注入开 ✓', FMT_BOOL),
        # ★【2026-11-12 用户要求 ✓】**板块回退已整体删除** ✗✓
        #   ⇒ 「板块回退开关」「板块回退拥挤度上限」「双创指数代码」三组行一并移除 ✓。
        _row('board_crowding_stop_buy_pct',
             '拥挤度停买线（%）：> 本值 ⇒ 停止买入该板块标的',
             _safe(_mod('backtest_mode').effective, 'board_crowding_stop_buy_pct',
                   cfg, ec, 96.0),
             src('board_crowding_stop_buy_pct'),
             '★ 2026-10-10 ✓：科创板/创业板 **拥挤度分位 > 本值** ⇒ **停止买入** ✗'
             '（**首仓 + 加仓都拦** ✓；**填 0 ⇒ 关闭** ✓；⚠️ **缺数据不触发** ✓；'
             '★ **已在前端面板可设** ✓）',
             FMT_NUM),
        _row('board_crowding_sell_pct',
             '拥挤度卖出线（%）：> 本值 ⇒ 卖出该板块持仓',
             _safe(_mod('backtest_mode').effective, 'board_crowding_sell_pct',
                   cfg, ec, 99.0),
             src('board_crowding_sell_pct'),
             '★ 2026-10-10 ✓：科创板/创业板 **拥挤度分位 > 本值** ⇒ **卖出** ✗'
             '（**填 0 ⇒ 关闭** ✓；⚠️ **缺数据不卖** ✓；'
             '判定价 = 判档那一根 ✓ **无前视** ✓；★ **已在前端面板可设** ✓）', FMT_NUM),
    ]


def _rows_run(cfg: Dict, ec: Dict, pres: Dict) -> List[Dict]:
    """运行基础与成本 ✓（含**硬编码**项 ⇒ 必须标出来 ✗，否则用户以为能改 ✗）"""
    eff = _mod('backtest_mode').effective
    return [
        _row('initial_capital', '初始资金', cfg.get('initial_capital'),
             _source('initial_capital', cfg, ec, pres), '', FMT_NUM),
        # ⚠️【2026-10-10 用户反馈 ✓】**`buy_amount` 已废弃 ⇒ 不再列出** ✗→✓
        #   用户原话 ✓："还有 **`buy_amount=30000` 这种已经不适用了**" ✓ ⇒
        #   见本文件顶部 `DEPRECATED_KEYS` ✓（原因 + 为什么不能从白名单里删 ✓）。
        _row('max_daily_buys', '每日最大买入数', cfg.get('max_daily_buys'),
             _source('max_daily_buys', cfg, ec, pres),
             '**加仓也占额度** ✗✓（一只票一天仍最多买一次 ✓）', FMT_NUM),
        _row('hold_period', '最大持有天数', cfg.get('hold_period'),
             _source('hold_period', cfg, ec, pres), '', FMT_NUM),
        _row('stop_loss', '止损（%）', cfg.get('stop_loss'),
             _source('stop_loss', cfg, ec, pres), '', FMT_NUM),
        _row('take_profit', '止盈（%）', cfg.get('take_profit'),
             _source('take_profit', cfg, ec, pres), '', FMT_NUM),
        _row('trailing_drawdown_pct', '移动止损回撤比例（%）',
             eff('trailing_drawdown_pct', cfg, ec, None),
             _source('trailing_drawdown_pct', cfg, ec, pres),
             '移动止损位 = 持仓期最高价 ×(1−本比例) ✓', FMT_NUM),
        _row('enable_limit_up_check', '涨停基因过滤（规则4）',
             eff('enable_limit_up_check', cfg, ec, True),
             _source('enable_limit_up_check', cfg, ec, pres),
             '⚠️ 本键在 yaml **顶层**（节外 ✓）⇒ 三层判据才认得它 ✓', FMT_BOOL),
        # ---- 硬编码（**从配置读不到** ✗ ⇒ 必须让用户在面板上看得到 ✗✓）----
        _row('commission_rate', '佣金率', '0.00015（0.015%，双向，最低 5 元）',
             SRC_HARDCODE, '★ 写死在 `trading/backtest_engine.py` 内 ✗ ⇒ **改不了** ✗'),
        _row('stamp_tax_rate', '印花税率', '0.001（0.1%，**仅卖出** ✓）',
             SRC_HARDCODE, '★ 同上 ✗（写死 ✓）'),
        _row('transfer_fee_rate', '过户费率', '0.00001（0.001%，仅沪市）',
             SRC_HARDCODE, '★ 同上 ✗（写死 ✓）'),
        _row('max_buy_count_per_stock', '同一股票累计买入次数上限', 6,
             SRC_HARDCODE,
             '★ 写死在引擎内 ✗：**既不在 yaml、也不在配置白名单** ⇒ 前端改不了 ✗'
             '（首仓 1 次 + 加仓最多 5 次 ✓；加仓也计入 ✗）', FMT_NUM),
    ]


def _rows_add_stop(cfg: Dict, ec: Dict, pres: Dict) -> List[Dict]:
    """加仓标的止损 ✓"""
    A = _mod('add_stop_rule')
    r = _safe(A.resolve_add_stop_config, cfg) or {}
    src = lambda k: _source(k, cfg, ec, pres)     # noqa: E731
    return [
        _row('enable_add_stop', '加仓标的止损开关', r.get('enabled'),
             src('enable_add_stop'),
             '★ **默认否（不启用）** ✓（2026-10-10 用户口径 ✓）；'
             '**前端已移除设置项** ✗ ⇒ 要启用请手改 '
             '`config/backtest_engine_config.yaml` 写 `enable_add_stop: true` ✓', FMT_BOOL),
        _row('add_stop_return_threshold', '↳ 收益低于（%）',
             r.get('return_threshold'), src('add_stop_return_threshold'),
             '填负数 ⇒ 更宽松 ✓', FMT_NUM),
        _row('add_stop_drawdown_pct', '↳ 自高点回落超过（%）',
            r.get('drawdown_pct'), src('add_stop_drawdown_pct'),
            '0 / 负 ⇒ **关闭本分支** ✓', FMT_NUM),
        # ★★【2026-10-13 补齐 ✓】移动止损「两档」3 键**必须自证** ✗→✓ ★★
        #   为何必须补 ✗✓（本模块自己的硬纪律 ✓，见文件头 ✓）：它们是**管辖键** ✓
        #   （前端**存得下** ✓）⇒ 不写 ⇒ 会被**自动补录**进
        #   "其他管辖参数（待补中文名 ✗）"✗ ⇒ 组数 5 → 6 ⇒
        #   用户又"看不到新增参数"✗✓（`TestStructure` / `TestNeverRaises` 当场红 ✓ —— 实测 ✓）。
        _row('trailing_mode', '移动止损档位模式', ec.get('trailing_mode'),
             src('trailing_mode'),
             '★ `fixed`（默认 ✓）= **单档**（基础 8% ✓）；`adx_scaled` = **两档**'
             '（基础 / 放宽 ✓）；⚠️ `fixed` ⇒ 下面两个「↳」键**不生效** ✗✓'),
        _row('trailing_adx_k_wide', '↳ 放宽档倍数（×）', ec.get('trailing_adx_k_wide'),
             src('trailing_adx_k_wide'),
             '★ 只在 `trailing_mode=adx_scaled` 时生效 ✓（默认 1.5 ⇒ 8% × 1.5 = 12% ✓）',
             FMT_NUM),
        _row('trailing_adx_wide_hold_bull', '↳ 放宽档「保持」的方向口径',
             ec.get('trailing_adx_wide_hold_bull'),
             src('trailing_adx_wide_hold_bull'),
             '★ `true`（默认 ✓）= `dir=上升` **或** 多头（`+DI > −DI` ✓）；'
             '`false` = 只认 `dir=上升` ✓（旧行为 ✓，A/B 用 ✓）；'
             '⚠️ **只作用于"保持"** ✗✓（进入端仍只认 `dir=上升` ✓）', FMT_BOOL),
    ]


# ============================================================================
# 入口 ✓
# ============================================================================

def build_overview(config: Optional[Dict] = None,
                   engine_config: Optional[Dict] = None) -> Dict:
    """构建**条目式总览** ✓（**只读** ✓；任何异常都不会让接口挂 ✗✓）

    Args:
        config: 请求侧 config ✓（Web 调用可传 `None` ✓ ⇒ 只用 yaml ✓）
        engine_config: yaml 全文 ✓（缺省 ⇒ `load_engine_yaml()` ✓）

    Returns:
        `{'groups': [{'name': 分组名, 'note': 说明, 'rows': [条目…]}, …],
          'yaml_keys': n, 'managed_keys': m, 'unwritten': [未写进 yaml 的键…]}`

        ★ `unwritten` 就是"**面板留空、但引擎有内置默认**"✗✓ 的那些键 ✓
          （用户本次反馈的核心 ✓）—— 显式列出来，用户一眼能看出
          "**哪些值我没设过、走的是内置默认**"✓。
    """
    ec = engine_config if engine_config is not None else _safe(
        _mod('backtest_mode').load_engine_yaml) or {}
    try:
        cfg = _mod('backtest_mode').merge_backtest_defaults(dict(config or {}), ec)
    except Exception:                            # 兜底 ✓（绝不抛 ✗）
        cfg = dict(config or {})
    pres = {}
    try:
        pres = dict(_mod('backtest_mode').preset(cfg, ec) or {})
    except Exception:
        pass

    groups: List[Dict] = []
    for name, fn in (('回测模式与总开关', _rows_switches),
                     ('个股 ADX 闸门（入场）', _rows_stock_adx),
                     ('大盘仓位上限（开新仓）', _rows_index_cap),
                     ('运行基础与成本', _rows_run),
                     ('加仓 / 止损', _rows_add_stop)):
        try:
            groups.append(_group(name, fn(cfg, ec, pres)))
        except Exception as e:                   # noqa: BLE001 —— 单组失败不影响其它 ✓
            logger.warning(f'参数总览：分组「{name}」构建失败 ✗（已跳过 ✓）: {e}')
            groups.append(_group(name, [], note=f'⚠️ 本组构建失败 ✗：{e}'))

    unwritten: List[str] = []
    managed: List[str] = []
    try:
        store = _mod('backtest_config_store')
        managed = list(store.ALL_KEYS)
        written = set(store.load_yaml_section() or {})
        unwritten = sorted(set(managed) - written)
    except Exception as e:                       # noqa: BLE001
        logger.debug(f'参数总览：统计未写键失败（忽略 ✓）: {e}')

    # ★★ **完备性兜底** ✗→✓（2026-10-10 用户反馈 ✓："**新增的参数没有看到**" ✓）★★
    #   问题 ✗✓：条目原先是**手写**的 ✗ ⇒ 后来新增的管辖键（实测漏了
    #     `pool_order` ✓ 与 `score_threshold` ✓）**不会自动出现** ✗ ⇒ 用户"看不到"✓。
    #   口径 ✓：**管辖键（`ALL_KEYS`）= 前端存得下的键** ✓ ⇒ 它**必须**在总览里有条目 ✓
    #     （唯一例外 = `DEPRECATED_KEYS` ✓）。凡未覆盖 ⇒ 此处**自动补一行** ✓
    #     （标签回落键名 ✓ 并标注"待补"✗ ⇒ 一眼能看出是自动补的 ✓，并由单测逼着补全 ✓）。
    covered = {r['key'] for g in groups for r in g['rows']}
    missing = [k for k in managed
               if k not in covered and k not in DEPRECATED_KEYS]
    if missing:
        auto_rows = []
        for _k in missing:
            auto_rows.append(_row(
                _k, _k,                              # 无中文名 ⇒ 回落键名 ✓
                _safe(_mod('backtest_mode').effective, _k, cfg, ec, None),
                _source(_k, cfg, ec, pres),
                '⚠️ **自动补录** ✗ —— 本键受管辖（前端**存得下** ✓）但总览里没写'
                '中文名 / 口径 ✗，请在 `utils/backtest_param_overview.py` 补上 ✓'))
        groups.append(_group('其他管辖参数（待补中文名 ✗）', auto_rows))
        logger.warning(f'参数总览：{len(missing)} 个管辖键未被覆盖 ✗ '
                       f'⇒ 已自动补录 ✓：{missing}')

    return {
        'groups': groups,
        'managed_keys': len(managed),
        'yaml_keys': len(managed) - len(unwritten),
        'unwritten': unwritten,
        # ★ 已废弃键也如实回给前端 ✓（面板里注明"为什么本表不列它们"✓）
        'deprecated': dict(DEPRECATED_KEYS),
    }
