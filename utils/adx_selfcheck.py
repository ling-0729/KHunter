# -*- coding: utf-8 -*-
"""ADX / 大盘档位 **自检**（REQ-2026-011 ✓，2026-11-29 ✓）

## 为什么要有本模块 ✗✓

原自检只存在于 `tools/manual_check_adx.py` ✗ ⇒ **没有任何自动调用点** ✗
⇒ "是否就绪"只能靠人记得去跑 ✓✗（这正是 README 那条"必做"清单的由来之一 ✓）。

本模块把 7 项检查**下沉为可复用函数** ✓：
  · 日更收尾（`utils.adx_readiness.ensure_all` ✓）自动跑一遍 ✓ → 落盘 + 日志 ✓
  · CLI（`tools/manual_check_adx.py` ✓）变成**薄壳** ✓ → 只负责打印 ✓

⚠️ **判据单一** ✗✓：本模块**只**做检查 ✓，绝不重算 / 不写库 ✗（重算是 `adx_readiness` 的职责 ✓）。
⚠️ **只读** ✓：除 `selfcheck` 自身的返回外不改任何状态 ✓；秒级 ✓、**不联网** ✗、**不跑回测** ✗。
⚠️ 参数口径 ✓：一律以 `config/*.yaml` 为准 ✓（`backtest_engine_config.yaml` / `regime_router.yaml`
  / `config.yaml` ✓），不从 SQL 反推 ✗（否则"yaml 改了却没生效"查不出来 ✗）。
"""
import logging
import sqlite3
from pathlib import Path
from typing import Dict, List, Optional, Tuple

logger = logging.getLogger(__name__)

#: 仓库根目录 ✓（`utils/` 的上一级 ✓）—— 源码接线检查要用 ✓
ROOT = Path(__file__).resolve().parent.parent


def _conn_or_new(conn):
    """取连接 ✓（调用方没给就自建 ✓，并标记"需自行关闭" ✓）"""
    if conn is not None:
        return conn, False
    from utils.global_db import get_global_db
    return get_global_db().connect(), True


# ---------------------------------------------------------------- ① yaml 参数
def check_yaml_snapshot(conn=None) -> Tuple[bool, str]:
    """① yaml 参数快照 ✓（回测模式 / 个股 ADX 入场档 / 大盘路由口径 ✓）

    ⚠️ 本项**不依赖数据库** ✓ —— 它回答的是"**现在生效的参数**是什么"✓；
      参数本身对不对是人的判断 ✓，故**恒为 True** ✓（只作快照 ✓，不当闸门 ✗）。
    """
    import yaml
    from utils.backtest_mode import effective
    eng = yaml.safe_load((ROOT / 'config' / 'backtest_engine_config.yaml')
                         .read_text(encoding='utf-8')) or {}
    rt = (yaml.safe_load((ROOT / 'config' / 'regime_router.yaml')
                         .read_text(encoding='utf-8')) or {}).get('regime_router') or {}
    vals = {k: effective(k) for k in ('enable_stock_adx_filter', 'pool_entry_mode',
                                      'enable_add_open_rise_check')}
    note = (f"模式={eng.get('backtest_mode')} | 生效: "
            + ' '.join(f'{k}={v}' for k, v in vals.items())
            + f" | 入场={effective('adx_entry_mode', default='range')}"
              f"{list(effective('adx_entry_range', default=[21, 30]) or [])}"
              f"（上限仅首仓 ✓）"
            + f" | dir_mode={rt.get('dir_mode') or 'two_day(默认)'}"
              f" 确认={rt.get('confirm_days')}"
              f" auto_warmup={rt.get('auto_warmup')}"
            + f" | 仓位上限={'开' if effective('enable_index_position_cap') else '关'}"
              f"(ADX>{effective('index_cap_high_adx', default=25):g} "
              f"连续≥{int(effective('index_cap_high_min_days', default=2) or 2)}天"
              f"(门槛日须抬升) 且上升⇒"
              f"{effective('index_cap_high_ratio', default=1.0):.0%} ✓；"
              f"ADX<{effective('index_cap_low_adx', default=18):g} "
              f"连续≥{int(effective('index_cap_low_min_days', default=2) or 2)}天"
              f"(门槛日须抬升) 且上升⇒"
              f"{effective('index_cap_low_ratio', default=0.5):.0%} ✓；"
              f"其他⇒{effective('index_cap_other_ratio', default=0.0):.0%}"
              f" 仅开新仓 ✓ 加仓不受限 ✓)")
    return True, note


# ---------------------------------------------------------------- ② 个股 ADX 覆盖
def check_stock_adx_gate(conn=None) -> Tuple[bool, str]:
    """② 个股 ADX 覆盖率 ✓（近 60 个交易日 ✓，**真缺口**口径 ✓）

    ⚠️ 与回测闸门**同一函数** ✓（`backtest_data_gate.check_adx` ✓）——
      自检说"过"而回测被拦 ✗ 是最坏体验 ✗✓。
    """
    from utils.backtest_data_gate import check_adx
    c, own = _conn_or_new(conn)
    try:
        row = c.execute('SELECT MAX(date) FROM stock_kline').fetchone()
        end = row[0] if row else None
        if not end:
            return False, 'stock_kline 为空 ✗（请先初始化/更新 ✓）'
        start = c.execute('SELECT MIN(date) FROM (SELECT date FROM stock_kline '
                          'GROUP BY date ORDER BY date DESC LIMIT 60)').fetchone()[0]
        it = check_adx(c, start, end)
        return bool(it['ok']), (f"{start} ~ {end}：真缺口 {it.get('missing_rows')} 行"
                                f"（占比 {it.get('missing_ratio', 0):.4%}）预热 NULL "
                                f"{it.get('expected_warmup_nulls')} 行 ✓")
    finally:
        if own:
            c.close()


# ---------------------------------------------------------------- ③ 指数 ADX 起点/预热
def check_index_adx_gate(conn=None, probe_start: str = '2025-01-01') -> Tuple[bool, str]:
    """③ 大盘指数 ADX 起点 + 状态预热 ✓

    ⚠️ `end` **动态取库内最新** ✗✓（原 CLI 写死 `2026-09-24` ✗ ⇒ 过一天就误报"落后"✗）。
    ⚠️ `required=False` ✓：本项只作"提醒" ✓ —— 硬拦与否由**回测入口**按策略是否走路由决定 ✓
      （这里硬拦会把"普通回测"误报成失败 ✗✓）。
    """
    from utils.backtest_data_gate import check_index_adx
    c, own = _conn_or_new(conn)
    try:
        row = c.execute('SELECT MAX(trade_date) FROM market_index_adx').fetchone()
        end = (row[0] if row else None) or None
        if not end:
            return False, 'market_index_adx 为空 ✗（请先初始化/更新 ✓）'
        it = check_index_adx(c, probe_start, end, required=False)
        ok = bool(it['ok'])
        note = (f"起点 {it.get('first_date')} ✓ 预热 {it.get('pre_start_days')} 交易日 "
                f"（≥{it.get('min_warmup_days')} ✓）")
        if it.get('warn') and it.get('detail'):
            note += f" | 提示: {str(it['detail'])[:80]}"
        return ok, note
    finally:
        if own:
            c.close()


# ---------------------------------------------------------------- ④ 迁移审计
def check_migration(conn=None) -> Tuple[bool, str]:
    """④ 启动迁移审计 ✓（表存在即通过 ✓；历史行允许为空 ✓）

    ⚠️ 本库 `adx` 列是在"审计漏记 bug"修复**前**加的 ✓ ⇒ 那一笔**注定没有记录** ✗
      （不伪造 ✓）。自 2026-09-27 起 `run_startup_migrations` 无论是否迁移都会先建表 ✓。
    """
    c, own = _conn_or_new(conn)
    try:
        n = c.execute("SELECT COUNT(*) FROM sqlite_master WHERE type='table' "
                      "AND name='schema_migration_log'").fetchone()[0]
        if not n:
            return False, 'schema_migration_log 不存在 ✗（重启一次即建 ✓）'
        rows = c.execute('SELECT name, action FROM schema_migration_log ORDER BY id').fetchall()
        hit = [r for r in rows if 'adx' in str(r[0])]
        return True, (f'审计表已就绪 ✓；记录 {len(rows)} 条'
                      + (f'；adx 相关 {hit} ✓' if hit else '（历史那笔在修复前 ⇒ 本就无记录 ✓）'))
    finally:
        if own:
            c.close()


# ---------------------------------------------------------------- ⑤ 状态机与判定式
def check_machine(conn=None) -> Tuple[bool, str]:
    """⑤ 状态机与判定式 ✓（band 迟滞 / dir 两日同向 / `regime_of` 铁律 ✓）

    ⚠️ 纯函数自证 ✓，**不依赖库** ✓ —— 它锁的是"档位语义"✗（不是数据 ✓）。
    """
    from utils import stock_adx_state as S
    cases = [
        ([10.0, 21.0, 26.0], '明确', '正常换挡（21≥21 ✓ 26≥26 ✓）'),
        # 反转日 ✓：迟滞托住「明确」✓ + **两日连升** ✓ ⇒ 当日按原值 24.8 直判 ⇒ 萌芽 ✓
        ([30.0, 24.0, 24.4, 24.8], '萌芽', '反转日按原值 ✓（迟滞托住却不吃 buffer ✓）'),
        # 高位守门**不是**降温 ✗：`regime_of` 看当日 `adx`/`dir` ⇒ 只改**结论档** ✓，不改 `band` ✓
        ([45.0, 41.0, 38.0], '明确', 'band 迟滞仍托住 ✓（原值 38 ≥ 25 ⇒ 明确 ✓）'),
    ]
    bad: List[str] = []
    for vals, want_band, _why in cases:
        st = S.AdxState()
        for v in vals:
            st = S.step(st, v)
        if st.band != want_band:
            bad.append(f'{vals}⇒band={st.band}(期望 {want_band})')
    # ② 方向 ✓：两日同向才改向 ✓；**没方向沿用前一日** ✓
    for vals, want_dir in (([20.0, 22.0, 24.0], '上升'),
                           ([20.0, 22.0, 24.0, 23.0], '上升'),
                           ([30.0, 28.0], ''),
                           ([30.0, 28.0, 26.0, 27.0], '下降')):
        st = S.AdxState()
        for v in vals:
            st = S.step(st, v)
        if st.dir != want_dir:
            bad.append(f'{vals}⇒dir={st.dir or "未定"}(期望 {want_dir or "未定"})')
    # ③ 判定式 ✓（含"迟滞托住的 24.5 + dir=下降 ⇒ 萌芽"这条 **bug 回归** ✓）
    for band, d, a, want in (('明确', '上升', 45.0, '明确'),
                             ('明确', '下降', 45.0, '震荡'),
                             ('明确', '下降', 24.5, '萌芽'),
                             ('明确', '', 30.0, '萌芽'),
                             ('萌芽', '上升', 22.0, '萌芽')):
        got = S.regime_of(S.AdxState(band=band, dir=d, adx=a))
        if got != want:
            bad.append(f'regime_of({band},{d or "未定"},{a})⇒{got}(期望 {want})')
    for b in ('', '震荡', '萌芽', '明确'):
        for a in (24.5, 30.0, 40.0, 60.0):
            if S.regime_of(S.AdxState(band=b, dir='下降', adx=a)) == '明确':
                bad.append(f'★ 铁律破坏：dir=下降 却判明确（band={b}, adx={a}）')
    total = len(cases) + 4 + 5 + 16
    return not bad, (f'{total} 项全过 ✓' if not bad else ' ✗ '.join(bad))


# ---------------------------------------------------------------- ⑥ 接线检查
def check_wiring(conn=None) -> Tuple[bool, str]:
    """⑥ 写入方 / 消费方 / **就绪保障**接线 ✓（源码关键字 ✓，防止"改了但没接上"✗）

    ⚠️ 本项是**静态检查** ✓（读源码 ✓，不导入 ✓）—— 它专治"模块写了、调用没接"✗。
    """
    need = {
        'trading/backtest_engine.py': ['stock_adx', 'merge_backtest_defaults',
                                       'log_backtest_params', '_resolve_end_date'],
        'utils/trade_date_utils.py': ['resolve_end_date_for_data'],
        'utils/backtest_data_gate.py': ['_today_hint'],
        'trading/regime_router.py': ['def judge', 'index_position_cap',
                                     'backtest_gate_config', '_REGIME_BY_RULE_ID',
                                     'rule_id', 'regime_of_rule_id'],
        'trading/stock_adx_filter.py': ['format_gate_result',
                                        'dir_mode=_resolve_dir_mode',
                                        'entry_allowed',
                                        'describe_adx_params'],
        'trading/regime_backtest_engine.py': ['_warmup_router', "'rule_id': d.rule_id",
                                              "'tag': d.tag", '_decide'],
        'trading/strategy_runner.py': ['stock_adx', '【实盘参数】', '【实盘·ADX】'],
        'trading/index_adx_filter.py': ['index_position_cap_gate', 'enable_index_position_cap',
                                        'index_cap_low_ratio', 'index_cap_other_ratio',
                                        '不允许开仓', '_state_at', 'index_cap_high_ratio',
                                        'should_skip_selection_when_blocked',
                                        # ⚠️【2026-11-29 校正 ✗→✓】**板块回退已整体删除** ✗
                                        #   （1.8.0：0% 即整体不放行 ✓）⇒ 旧自检还在找
                                        #   `index_cap_board_fallback` / `board_release_cap` /
                                        #   `any_board_release` ✗ ⇒ 本项**恒红** ✗✓
                                        #   （"检查项过期"比"没检查"更糟 ✗ —— 会导致整表被无视 ✗）。
                                        'classify_board'],
        'utils/stock_adx.py': ['def ensure_column', 'def run_selfheal',
                               'def codes_with_missing_between'],
        'utils/kline_initializer.py': ['stock_adx'],
        'utils/data_collection_service.py': ['stock_adx'],
        # ★★【2026-11-29 REQ-2026-011 ✓】**就绪保障必须真的接上** ✗✓ ★★
        #   ⚠️ 只建模块不接线 ⇒ 用户仍然要手工跑 ✗ ⇒ 本需求等于没做 ✗✓（故锁死三处 ✓）。
        'utils/adx_readiness.py': ['def ensure_stock_adx', 'def ensure_index_adx',
                                   'def ensure_all', 'def startup_check'],
        'utils/data_collection_service.py::init': ['ensure_all'],
        'utils/db_initializer.py': ['adx_readiness', 'startup_check'],
        'tools/manual_check_adx.py': ['utils.adx_selfcheck'],
    }
    bad: List[str] = []
    for rel, keys in need.items():
        path_rel = rel.split('::')[0]
        p = ROOT / path_rel
        src = p.read_text(encoding='utf-8', errors='ignore') if p.exists() else ''
        miss = [k for k in keys if k not in src]
        if miss:
            bad.append(f'{rel} 缺 {miss}')
    return not bad, (f'{len(need)} 处全部接线 ✓' if not bad else ' ✗ '.join(bad))


# ---------------------------------------------------------------- ⑦ 配置一致性
def check_yaml_vs_db(conn=None) -> Tuple[bool, str]:
    """⑦ yaml `backtest:` 与库内 `backtest_config` 一致 ✓（防"yaml 改了但 DB 没同步"✗）"""
    import yaml
    c, own = _conn_or_new(conn)
    try:
        has = c.execute("SELECT COUNT(*) FROM sqlite_master WHERE type='table' "
                        "AND name='backtest_config'").fetchone()[0]
        if not has:
            return True, '（无 backtest_config 表 ⇒ 跳过 ✓）'
        sec = (yaml.safe_load((ROOT / 'config' / 'backtest_engine_config.yaml')
                              .read_text(encoding='utf-8')) or {}).get('backtest') or {}
        cols = [r[1] for r in c.execute('PRAGMA table_info(backtest_config)')]
        row = c.execute('SELECT * FROM backtest_config LIMIT 1').fetchone()
        if not row:
            return True, '（backtest_config 空 ⇒ 跳过 ✓）'
        d = dict(zip(cols, row))
        diff = []
        for k, v in sec.items():
            if k in d and d[k] is not None:
                try:
                    if float(v) != float(d[k]):
                        diff.append(k)
                except (TypeError, ValueError):
                    if v != d[k]:
                        diff.append(k)
        return not diff, ('yaml `backtest:` 与 DB 一致 ✓' if not diff
                          else f'不一致 ✗: {diff}（请同步 yaml 或 DB ✓）')
    finally:
        if own:
            c.close()


#: 全部检查项 ✓（顺序即 CLI 打印顺序 ✓）
CHECKS = [
    ('① yaml 参数快照', check_yaml_snapshot),
    ('② 个股 ADX 覆盖率（近 60 交易日）', check_stock_adx_gate),
    ('③ 大盘 ADX 起点 + 状态预热', check_index_adx_gate),
    ('④ 启动迁移审计', check_migration),
    ('⑤ 状态机与判定式（换挡/反转日/方向/守门）', check_machine),
    ('⑥ 写入方与消费方接线', check_wiring),
    ('⑦ yaml `backtest:` 与 DB 一致', check_yaml_vs_db),
]


def run_all(conn: Optional[sqlite3.Connection] = None) -> Dict:
    """跑完全部检查 ✓，返回**结构化**结果 ✓（CLI 与日更**共用** ✓，不打印 ✓）

    Returns:
        `{'ok': bool, 'items': [{'name','ok','note'}], 'note': ''}` ✓
        （**单项异常不中断** ✓：转成该项 `ok=False` + 异常摘要 ✓）
    """
    items: List[Dict] = []
    c, own = _conn_or_new(conn)
    try:
        for name, fn in CHECKS:
            try:
                ok, note = fn(c)
            except Exception as e:                # noqa: BLE001 —— 自检项失败**不得**炸整体 ✓
                ok, note = False, f'{type(e).__name__}: {str(e)[:80]}'
            items.append({'name': name, 'ok': bool(ok), 'note': str(note)})
    finally:
        if own:
            try:
                c.close()
            except Exception:                      # noqa: BLE001
                pass
    bad = [i['name'] for i in items if not i['ok']]
    return {'ok': not bad, 'items': items,
            'note': '' if not bad else f'{len(bad)} 项未过 ✗: {", ".join(bad)}'}
