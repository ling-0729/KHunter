# -*- coding: utf-8 -*-
"""ADX / 板块拥挤度 **就绪保障**（REQ-2026-011 ✓，2026-11-29 ✓）

## 为什么需要本模块 ✗✓

`stock_kline.adx` 是**派生列** ✗ ⇒ 建表 / 加列都不会产生值 ✓；指数 ADX 表同理 ✓。
若下游闸门（个股 ADX / 九转 / 拥挤度 / 当日仓位上限）读到的是 NULL ✗：
  · 个股 ADX 闸门按 §5.2 归因为 `not_applicable` ⇒ **放行** ✓✗
  · ⇒ 策略照常出信号 ✓、闸门**实际未生效** ✗，且日志**无异常** ✗✓
这就是 README 旧文案「否则相关闸门会**静默不生效**」的真实含义 ✓。

## 本模块的定位 ✗✓

**执行层 + 可观测层** ✓ —— 判据一律**不**在这里实现 ✗：
  · 缺口判据 = `utils.stock_adx.missing_stats` / `codes_with_missing_between` ✓（单一事实源 ✓）
  · 个股回填 = `utils.stock_adx.backfill_all` ✓（算法不变 ✓）
  · 指数回填 = `tools.backfill_index_adx.backfill_one` ✓（与脚本**同一实现** ✓，防口径漂移 ✗）
  · 拥挤度   = `utils.sector_crowding.update_all_sector_crowding` ✓（全历史模式 ✓）

## 三种作用域（`scope`）✓

| scope | 个股 | 指数 | 拥挤度 | 自检 | 联网 |
|---|---|---|---|---|---|
| `init`    | 全区间补缺 ✓ | 补起点/补最新 ✓ | 全历史 ✓ | 是 ✓ | 是（过闸 ✓）|
| `update`  | 全区间补缺 ✓ | 补起点/补最新 ✓ | 仅体检 ✓（第 13 步已自愈 ✓）| 是 ✓ | 是（过闸 ✓）|
| `startup` | **仅体检** ✗ | **仅体检** ✗ | **仅体检** ✗ | 否 ✗ | **否** ✗ |

⚠️ `startup` **绝不**重算、**绝不**联网 ✗✓ —— 它是启动热路径 ✓（阻塞会让 Web 起不来 ✗）。

## 口径不变量 ✓

1. **每只仍从自身全历史递推** ✓（ADX 是 Wilder 递推 ✗，截断历史会算错 ✗）；
2. **幂等** ✓（回填是 `UPDATE`、指数/拥挤度是 upsert ✓ ⇒ 重跑逐位相同 ✓）；
3. **失败不阻断** ✓（只告警 + 落盘 ✓，不抛给数据更新主流程 ✗）；
4. **时点不变** ✓（ADX 只是信号日 T-1 的判定输入 ✓，补历史值不引入未来函数 ✓）。
"""
import json
import logging
import os
import threading
import time
from datetime import datetime, timedelta
from pathlib import Path
from typing import Dict, List, Optional

logger = logging.getLogger(__name__)

#: 指数 ADX 期望起点 ✓（与 `tools/backfill_index_adx.DEFAULT_START` **同口径** ✗✓）
INDEX_START = '20200101'
#: 报告落盘路径 ✓（`data/running/` 已被 .gitignore 忽略 ✓，不进版本库 ✓）
REPORT_PATH = Path('data') / 'running' / 'adx_readiness.json'
#: 全量体检关闭时的回看交易日数 ✓（够覆盖"最近写入方清空"的场景 ✓）
RECENT_CHECK_DAYS = 60


# ================================================================ 配置
def _stock_adx_cfg() -> Dict:
    """读取 `config/config.yaml` 的 `update.stock_adx` 节 ✓（**只读** ✓，不缓存 ✓）

    ⚠️ 缺文件 / 缺键 / 解析失败 ⇒ 一律按**默认值** ✓（与 `is_daily_update_enabled`
      的容错风格一致 ✓ —— 启动期不能因为配置读不到就崩 ✗）。
    """
    default = {'enabled': True, 'ensure_on_update': True,
               'ensure_on_startup': True, 'full_check': True}
    path = Path('config') / 'config.yaml'
    try:
        if not path.exists():
            return default
        import yaml
        data = yaml.safe_load(path.read_text(encoding='utf-8')) or {}
        sec = ((data.get('update') or {}).get('stock_adx') or {})
        out = dict(default)
        for k in default:
            if k in sec and sec[k] is not None:
                out[k] = bool(sec[k])
        return out
    except Exception as e:
        logger.warning(f'[ADX就绪] 读取 update.stock_adx 失败（按默认值 ✓）: {e}')
        return default


def _scope_enabled(scope: str) -> bool:
    """该作用域是否启用手工以外的自动化 ✓（开关见设计说明书 §6.4 ✓）"""
    cfg = _stock_adx_cfg()
    if not cfg.get('enabled', True):
        return False
    if scope == 'startup':
        return cfg.get('ensure_on_startup', True)
    return cfg.get('ensure_on_update', True)


# ================================================================ 通用工具
def _norm_day(value) -> str:
    """日期归一化为 `YYYYMMDD` ✓（`None` / `YYYY-MM-DD` / `date` 都认 ✓）"""
    if not value:
        return ''
    if hasattr(value, 'strftime'):
        try:
            return value.strftime('%Y%m%d')
        except Exception:
            pass
    return str(value).replace('-', '').strip()[:8]


#: 指数起点比较的**自然日容差** ✓ —— 覆盖"要求起点不是交易日"的情形 ✓
#:   实测 ✗：`20200101` 是元旦（非交易日 ✓）⇒ 库里首行必然 `20200102` ✓
#:   ⇒ 不带容差 ⇒ 永远判"起点落后"✗ ⇒ 每次启动/日更都白跑一遍联网 ✗✓。
START_TOLERANCE_DAYS = 10


def _tolerant_day(day: str, days: int = START_TOLERANCE_DAYS) -> str:
    """把 `YYYYMMDD` 往后推 `days` 个自然日 ✓（解析失败 ⇒ 原样返回 ✓，不抛 ✗）"""
    try:
        return (datetime.strptime(str(day), '%Y%m%d')
                + timedelta(days=int(days))).strftime('%Y%m%d')
    except Exception:                             # noqa: BLE001
        return str(day)


def _kline_range(conn) -> tuple:
    """取 `stock_kline` 的 `(MIN(date), MAX(date))` ✓（`YYYY-MM-DD` ✓；空表 ⇒ `('', '')` ✓）"""
    try:
        row = conn.execute('SELECT MIN(date), MAX(date) FROM stock_kline').fetchone()
        return (str(row[0] or ''), str(row[1] or '')) if row else ('', '')
    except Exception as e:
        logger.warning(f'[ADX就绪] 读取 stock_kline 日期范围失败 ✗: {e}')
        return ('', '')


def _emit(progress, message: str) -> None:
    """向调用方推送一行进度 ✓（日更日志 / 初始化日志 ✓；回调异常**不得**影响主流程 ✗）"""
    if progress is None:
        return
    try:
        progress(message)
    except Exception:                             # noqa: BLE001 —— 日志回调是最外层 ✓
        logger.debug(f'[ADX就绪] 进度回调异常（已忽略 ✓）: {message}')


# ================================================================ 个股 ADX
def check_stock_adx(conn, start: Optional[str] = None,
                    end: Optional[str] = None, full_check: bool = True) -> Dict:
    """**只读体检**个股 ADX 覆盖 ✓（真缺口 ✓，预热期 NULL 不算 ✗）

    Args:
        start / end: 体检区间 ✓（缺省 = 全库 `MIN(date) ~ MAX(date)` ✓）
        full_check: `False` ⇒ 只回看最近 `RECENT_CHECK_DAYS` 个交易日 ✓（快速模式 ✓）

    Returns:
        `{'ok','start','end','rows','null_rows','expected_warmup_nulls',
           'missing_rows','missing_ratio','warmup_bars','note'}`
    """
    from utils.stock_adx import ADX_COLUMN, TABLE, missing_stats

    out = {'ok': False, 'start': start, 'end': end, 'rows': 0, 'null_rows': 0,
           'expected_warmup_nulls': 0, 'missing_rows': 0, 'missing_ratio': 0.0,
           'warmup_bars': None, 'note': ''}
    try:
        # ① 表与列是否就绪 ✓（列缺失时**不**在这里补 —— 那是 `ensure_column` 的职责 ✓）
        exists = conn.execute(
            "SELECT COUNT(*) FROM sqlite_master WHERE type='table' AND name=?",
            (TABLE,)).fetchone()[0]
        if not exists:
            out['note'] = f'表 {TABLE} 不存在 ✗（请先初始化/更新 K 线 ✓）'
            return out
        cols = {r[1] for r in conn.execute(f'PRAGMA table_info({TABLE})')}
        if ADX_COLUMN not in cols:
            out['note'] = f'{TABLE} 缺 `{ADX_COLUMN}` 列 ✗（启动迁移应自动补列 ✓）'
            return out

        # ② 确定区间 ✓（缺省取全库；快速模式只回看最近 N 个交易日 ✓）
        lo, hi = _kline_range(conn)
        if not lo or not hi:
            out['note'] = 'stock_kline 为空 ✗（无行可体检 ✓）'
            return out
        if start is None or end is None:
            if full_check:
                start, end = lo, hi
            else:
                from utils.stock_adx import recent_dates
                dates = recent_dates(conn, RECENT_CHECK_DAYS)
                start, end = (dates[0], dates[-1]) if dates else (lo, hi)
        out['start'], out['end'] = start, end

        # ③ 缺口统计 ✓（判据下沉在 `missing_stats` ✓ —— **不**在此另写一份 ✗）
        st = missing_stats(conn, start, end)
        out.update({k: st.get(k) for k in
                    ('rows', 'null_rows', 'expected_warmup_nulls',
                     'missing_rows', 'missing_ratio', 'warmup_bars')})
        out['ok'] = int(st.get('missing_rows') or 0) == 0
        if not out['ok']:
            out['note'] = (f'真缺口 {out["missing_rows"]} 行'
                           f'（占应算 {float(out["missing_ratio"] or 0):.2%}）✗')
        else:
            # ⚠️ 达标也**要有一句** ✓：否则调用方日志会出现"个股ADX：-"✗（看起来像没检查 ✗）
            out['note'] = (f'无真缺口 ✓（{start} ~ {end}，'
                           f'预热 NULL {out["expected_warmup_nulls"]} 行 ✓）')
        return out
    except Exception as e:                        # noqa: BLE001 —— 体检**绝不**抛给主流程 ✓
        out['note'] = f'体检异常 ✗: {type(e).__name__}: {str(e)[:120]}'
        logger.warning(f'[ADX就绪] 个股 ADX 体检失败 ✗: {e}', exc_info=True)
        return out


def ensure_stock_adx(conn, *, chunk_size: int = 200, max_codes: Optional[int] = None,
                     progress=None) -> Dict:
    """**保障**个股 ADX 就绪 ✓：先体检 ✓，**只在有真缺口时**才回填 ✓（幂等 ✓）

    Args:
        chunk_size: 每处理多少只打一次进度日志 ✓（0 = 不打 ✓）
        max_codes: 单次最多重算多少只 ✓（`None` = **全补** ✓，用户 2026-11-29 口径 ✓）
        progress: 可选进度回调 ✓（接日更 / 初始化日志 ✓）

    Returns:
        `{'ok','skipped','note','before','after','codes','updated_rows',
           'failed','elapsed'}` ✓
    """
    from utils.stock_adx import (backfill_all, clear_adx_cache, codes_with_missing_between,
                                 ensure_column, is_daily_update_enabled, missing_stats,
                                 record_failures)

    t0 = time.time()
    out = {'ok': False, 'skipped': False, 'note': '', 'before': {}, 'after': {},
           'codes': 0, 'updated_rows': 0, 'failed': {}, 'elapsed': 0.0}

    # ① 总开关 ✓：关掉就是"回到手工口径" ✓（必须**如实**说，不静默 ✗）
    if not is_daily_update_enabled():
        out.update({'skipped': True,
                    'note': 'update.stock_adx.enabled=false ⇒ 跳过回填 ✓（闸门将不生效 ✗）'})
        out['elapsed'] = round(time.time() - t0, 1)
        return out

    try:
        # ② 列自愈 ✓（升级库可能还没有这一列 ✓）
        ensure_column(conn)

        # ③ 体检（前）✓
        before = check_stock_adx(conn)
        out['before'] = {'start': before.get('start'), 'end': before.get('end'),
                         'missing_rows': before.get('missing_rows'),
                         'missing_ratio': before.get('missing_ratio')}
        if before.get('note') and not before.get('rows'):
            out['note'] = before['note']                   # 空库 / 缺表 ⇒ 无从补 ✓
            out['elapsed'] = round(time.time() - t0, 1)
            return out
        if before.get('ok'):
            out.update({'ok': True, 'note': '无真缺口 ✓（未触发任何重算 ✓）'})
            out['after'] = dict(out['before'])
            out['elapsed'] = round(time.time() - t0, 1)
            return out

        # ④ 只挑**真有缺口**的股票 ✓（判据 = `codes_with_missing_between` ✓ 单一事实源 ✓）
        start, end = before['start'], before['end']
        codes = codes_with_missing_between(conn, start, end)
        if not codes:
            # 统计说"有缺口"但清单为空 ⇒ 判据漂移 ✗（必须**响亮**报出来 ✗）
            out['note'] = '体检报缺口但缺口清单为空 ✗（判据可能漂移 ✓，请自查 ✓）'
            logger.error(f'[ADX就绪] {out["note"]}')
            out['elapsed'] = round(time.time() - t0, 1)
            return out
        if max_codes:
            codes = codes[:int(max_codes)]
        _emit(progress, f'· 个股ADX：体检发现真缺口 ⇒ 重算 {len(codes)} 只'
                        f'（每只从全历史递推 ✓，本批上限 {max_codes or "不限"} ✓）')

        # ⑤ 回填 ✓（算法完全没变 ✓：仍每只从全历史递推 ✓）
        res = backfill_all(conn, codes=codes, chunk_size=int(chunk_size or 0))
        out.update({'codes': res.get('codes', 0),
                    'updated_rows': res.get('updated_rows', 0),
                    'failed': res.get('failed') or {}})
        if out['failed']:
            # 单股失败**逐条落盘** ✓（§5.5 要求 ✓，不静默 ✗）
            try:
                record_failures(conn, out['failed'])
            except Exception as e:                # noqa: BLE001
                logger.warning(f'[ADX就绪] 失败登记落盘异常（忽略 ✓）: {e}')

        # ⑥ 清进程内缓存 ✓（长驻进程否则继续拿旧 NULL ✗）
        try:
            clear_adx_cache()
        except Exception:                         # noqa: BLE001
            pass

        # ⑦ 复检 ✓（**用同一判据** ✓ —— 补完是否真的没缺口，要能自证 ✓）
        after = missing_stats(conn, start, end)
        out['after'] = {'start': start, 'end': end,
                        'missing_rows': after.get('missing_rows'),
                        'missing_ratio': after.get('missing_ratio')}
        out['ok'] = int(after.get('missing_rows') or 0) == 0
        out['note'] = ('回填后真缺口已清零 ✓' if out['ok']
                       else f'回填后仍有 {out["after"]["missing_rows"]} 行缺口 ✗（见 failed ✓）')
        _emit(progress, f'· 个股ADX：{out["note"]}'
                        f'（重算 {out["codes"]} 只 / {out["updated_rows"]} 行 ✓，'
                        f'失败 {len(out["failed"])} 只 ✗）')
        return out
    except Exception as e:                        # noqa: BLE001 —— 保障失败**不阻断**主流程 ✓
        out['note'] = f'执行异常 ✗: {type(e).__name__}: {str(e)[:120]}'
        logger.warning(f'[ADX就绪] 个股 ADX 保障失败 ✗: {e}', exc_info=True)
        return out
    finally:
        out['elapsed'] = round(time.time() - t0, 1)


# ================================================================ 个股 DI（七态升级自动回填）
_DI_BACKFILL_LOCK = threading.Lock()
_DI_BACKFILL_RUNNING = False


def check_stock_di(conn) -> Dict:
    """**只读体检**个股 `plus_di/minus_di` 覆盖 ✓（七态升级用）

    判据：凡 `adx IS NOT NULL` 的行都必须同时有 DI（与 ADX 同预热）；
    缺列 ⇒ `ready=False, ok=False`（需启动迁移先加列）。
    """
    from utils.stock_adx import di_missing_stats
    st = di_missing_stats(conn)
    return {'ok': bool(st.get('ok')), 'ready': bool(st.get('ready')),
            'rows': int(st.get('rows') or 0),
            'missing_rows': int(st.get('missing_rows') or 0),
            'codes': list(st.get('codes') or []), 'note': st.get('note', '')}


def ensure_stock_di(conn, *, chunk_size: int = 200, progress=None) -> Dict:
    """**保障**个股 DI 就绪 ✓：有缺口才回填（复用 `backfill_all` 全历史重算 ✓ 幂等 ✓）

    2026-12-15 七态需求：老用户升级自动完成 DI 回填，无需手工脚本。
    """
    from utils.stock_adx import (backfill_all, clear_adx_cache,
                                 di_missing_stats, ensure_column,
                                 is_daily_update_enabled, record_failures)

    t0 = time.time()
    out = {'ok': False, 'skipped': False, 'note': '', 'before': {}, 'after': {},
           'codes': 0, 'updated_rows': 0, 'failed': {}, 'elapsed': 0.0}
    if not is_daily_update_enabled():
        out.update({'skipped': True,
                    'note': 'update.stock_adx.enabled=false ⇒ 跳过 DI 回填 ✓'})
        out['elapsed'] = round(time.time() - t0, 1)
        return out
    try:
        if not ensure_column(conn):
            out['note'] = '确保 stock_kline DI 列失败 ✗（无法自动回填 ✓）'
            return out
        before = di_missing_stats(conn)
        out['before'] = {'rows': before.get('rows', 0),
                         'missing_rows': before.get('missing_rows', 0),
                         'codes': len(before.get('codes') or [])}
        if before.get('ok'):
            out.update({'ok': True, 'note': 'DI 无缺口 ✓（未触发任何重算 ✓）'})
            out['after'] = dict(out['before'])
            return out
        codes = list(before.get('codes') or [])
        if not codes:
            out['note'] = '体检报 DI 缺口但清单为空 ✗（请自查 ✓）'
            logger.error(f'[ADX就绪] {out["note"]}')
            return out
        _emit(progress, f'· 个股DI：体检发现缺口 ⇒ 回填 {len(codes)} 只（每只从全历史递推 ✓）')
        res = backfill_all(conn, codes=codes, chunk_size=int(chunk_size or 0))
        out.update({'codes': len(codes),
                    'updated_rows': res.get('updated_rows', 0),
                    'failed': res.get('failed') or {}})
        if out['failed']:
            try:
                record_failures(conn, out['failed'], data_type='stock_adx')
            except Exception as e:
                logger.warning(f'[ADX就绪] DI 回填失败登记异常（忽略 ✓）: {e}')
        try:
            clear_adx_cache()
        except Exception:
            pass
        after = di_missing_stats(conn)
        out['after'] = {'rows': after.get('rows', 0),
                        'missing_rows': after.get('missing_rows', 0),
                        'codes': len(after.get('codes') or [])}
        out['ok'] = bool(after.get('ok'))
        out['note'] = ('DI 回填后缺口已清零 ✓' if out['ok']
                       else f'DI 回填后仍有 {out["after"]["missing_rows"]} 行缺口 ✗')
        _emit(progress, f'· 个股DI：{out["note"]}（重算 {out["codes"]} 只 / '
                        f'{out["updated_rows"]} 行 ✓，失败 {len(out["failed"])} 只 ✗）')
        return out
    except Exception as e:
        out['note'] = f'执行异常 ✗: {type(e).__name__}: {str(e)[:120]}'
        logger.warning(f'[ADX就绪] 个股 DI 保障失败 ✗: {e}', exc_info=True)
        return out
    finally:
        out['elapsed'] = round(time.time() - t0, 1)


def trigger_di_backfill_if_needed(conn=None, *, background: bool = True,
                                  progress=None) -> Dict:
    """老用户升级自动完成：发现 DI 缺口 ⇒ 自动回填 ✓

    · `background=True`（启动路径默认）：启动守护线程（自建连接）回填，不阻塞 Web 启动；
    · `background=False`：同步回填（测试 / 手动触发用）；
    · 幂等：DI 已就绪 / 列未就绪 / 开关关闭 ⇒ 不做任何重算。
    """
    global _DI_BACKFILL_RUNNING
    own = False
    try:
        if conn is None:
            from utils.global_db import get_global_db
            conn = get_global_db().connect()
            own = True
        from utils.stock_adx import di_missing_stats
        info = di_missing_stats(conn)
        if not info.get('ready'):
            return {'scheduled': False, 'reason': f'DI 列未就绪: {info.get("note")}',
                    'info': info}
        if info.get('ok'):
            return {'scheduled': False, 'reason': 'DI 已就绪', 'info': info}
        if not _stock_adx_cfg().get('enabled', True):
            return {'scheduled': False, 'reason': 'update.stock_adx.enabled=false',
                    'info': info}
        if not background:
            res = ensure_stock_di(conn, progress=progress)
            return {'scheduled': True, 'background': False,
                    'ok': bool(res.get('ok')), 'result': res, 'info': info}
        with _DI_BACKFILL_LOCK:
            if _DI_BACKFILL_RUNNING:
                return {'scheduled': False, 'reason': 'DI 回填已在进行', 'info': info}
            _DI_BACKFILL_RUNNING = True

        def _task():
            global _DI_BACKFILL_RUNNING
            tconn = None
            try:
                from utils.global_db import get_global_db
                tconn = get_global_db().connect()
                logger.warning(
                    f'[ADX就绪] 检测到老库升级缺 DI（{info.get("missing_rows")} 行 / '
                    f'{len(info.get("codes") or [])} 只）⇒ 自动后台回填开始 ✓')
                res = ensure_stock_di(tconn, progress=progress)
                if res.get('ok'):
                    logger.warning(
                        f'[ADX就绪] DI 自动后台回填完成 ✓（{res.get("codes")} 只 / '
                        f'{res.get("updated_rows")} 行 / {res.get("elapsed")}s）')
                else:
                    logger.error(f'[ADX就绪] DI 自动后台回填未完成 ✗: {res.get("note")}')
            except Exception as e:
                logger.error(f'[ADX就绪] DI 自动后台回填异常 ✗: {e}', exc_info=True)
            finally:
                try:
                    if tconn is not None:
                        tconn.close()
                except Exception:
                    pass
                with _DI_BACKFILL_LOCK:
                    _DI_BACKFILL_RUNNING = False

        t = threading.Thread(target=_task, name='stock-di-backfill', daemon=True)
        t.start()
        return {'scheduled': True, 'background': True, 'info': info}
    except Exception as e:
        return {'scheduled': False,
                'reason': f'触发异常: {type(e).__name__}: {str(e)[:120]}'}
    finally:
        if own and conn is not None:
            try:
                conn.close()
            except Exception:
                pass


# ================================================================ 指数 ADX
def _index_rows(conn) -> Dict[str, Dict]:
    """取 `market_index_adx` 每指数的 `(min, max, rows)` ✓（只读 ✓）"""
    out: Dict[str, Dict] = {}
    try:
        cur = conn.execute(
            'SELECT index_code, MIN(trade_date), MAX(trade_date), COUNT(*) '
            'FROM market_index_adx GROUP BY index_code')
        for code, lo, hi, n in cur.fetchall():
            out[str(code)] = {'min': _norm_day(lo), 'max': _norm_day(hi),
                              'rows': int(n or 0)}
    except Exception as e:
        logger.warning(f'[ADX就绪] 读取 market_index_adx 失败 ✗（按空表处理 ✓）: {e}')
    return out


def check_index_adx(conn, start: str = INDEX_START,
                    end: Optional[str] = None) -> Dict:
    """**只读体检**指数 ADX 覆盖 ✓（起点 ✓ + 是否追到最新 ✓）

    Returns:
        `{'ok','start','end','indices':{code:{'min','max','rows','ok','note'}},'note'}`
    """
    out = {'ok': False, 'start': _norm_day(start), 'end': '',
           'indices': {}, 'note': ''}
    try:
        from utils.market_index_adx import daily_index_codes
        codes = [str(c) for c in (daily_index_codes() or [])]
        _lo, _hi = _kline_range(conn)
        latest = _norm_day(end or _hi or datetime.now().strftime('%Y-%m-%d'))
        out['end'] = latest
        if not codes:
            out['note'] = '未解析到任何指数代码 ✗'
            return out

        rows = _index_rows(conn)
        # ⚠️ 起点比较必须**带容差** ✗✓（实测踩到 ✗）：`INDEX_START='20200101'` 是**自然日** ✓，
        #   而 1 月 1 日**不是交易日** ✗ ⇒ 库里首行必然是 `20200102` ✓
        #   ⇒ 若要求"min ≤ 20200101"✗ ⇒ **永远不达标**✗ ⇒ 每次启动/日更都白喊"需回填"✗✓。
        start_tol = _tolerant_day(out['start'])
        all_ok = True
        for code in codes:
            item = rows.get(code) or {'min': '', 'max': '', 'rows': 0}
            ok = bool(item['rows']) and item['min'] <= start_tol and item['max'] >= latest
            note = ''
            if not item['rows']:
                note = '表内无该指数 ✗'
            elif item['min'] > start_tol:
                note = f'起点 {item["min"]} 晚于 {out["start"]}（容差至 {start_tol}）✗（需历史回填 ✓）'
            elif item['max'] < latest:
                note = f'末行 {item["max"]} 落后最新 {latest} ✗（需补最新 ✓）'
            out['indices'][code] = {**item, 'ok': ok, 'note': note}
            all_ok = all_ok and ok
        out['ok'] = all_ok
        if not all_ok:
            out['note'] = '存在未达标指数 ✗（见 indices ✓）'
        else:
            # ⚠️ 达标也**要有一句** ✓（否则日志显示"指数ADX：-"✗，像是没检查 ✗）
            out['note'] = (f'{len(codes)} 个指数均达标 ✓（起点 ≤ {start_tol} ✓；'
                           f'末行 ≥ {latest} ✓）')
        return out
    except Exception as e:                        # noqa: BLE001
        out['note'] = f'体检异常 ✗: {type(e).__name__}: {str(e)[:120]}'
        logger.warning(f'[ADX就绪] 指数 ADX 体检失败 ✗: {e}', exc_info=True)
        return out


def ensure_index_adx(conn, *, start: str = INDEX_START, end: Optional[str] = None,
                     progress=None) -> Dict:
    """**保障**指数 ADX 就绪 ✓：起点落后 / 末行落后 ⇒ 复用 `backfill_one` 回填 ✓

    ⚠️ **复用脚本实现** ✗✓（`tools.backfill_index_adx.backfill_one` ✓）——
      绝不在本模块另写取数 / 计算逻辑 ✗（否则"脚本口径"与"流程口径"迟早漂移 ✗）。
    ⚠️ 联网**必须过闸** ✓（`guard_online_call(purpose='update')` ✓）；
      离线 / 无权限 ⇒ **如实跳过** ✓，不算失败 ✗（与初始化页口径一致 ✓）。
    ⚠️ `backfill_one` 自带**交叉验证 + 健全性校验** ✓（口径不一致会**中止不写** ✗✓）。
    """
    t0 = time.time()
    out = {'ok': False, 'skipped': False, 'note': '',
           'indices': {}, 'elapsed': 0.0}
    try:
        chk = check_index_adx(conn, start=start, end=end)
        out['indices'] = {c: dict(v) for c, v in (chk.get('indices') or {}).items()}
        if chk.get('ok'):
            out.update({'ok': True, 'note': '指数 ADX 已达标 ✓（未触发任何联网 ✓）'})
            return out
        if not chk.get('indices'):
            out['note'] = chk.get('note') or '无可回填指数 ✗'
            return out

        # ① 只对**未达标**的指数动手 ✓（达标者绝不重跑 ✗，省流量 ✓）
        todo = [c for c, v in chk['indices'].items() if not v.get('ok')]
        if not todo:
            out.update({'ok': True, 'note': '无需回填 ✓'})
            return out

        # ② 联网过闸 ✓（离线 ⇒ 抛异常 ⇒ 下面统一降级为 skipped ✓）
        from utils.online_guard import PURPOSE_UPDATE, guard_online_call
        guard_online_call('指数 ADX 就绪保障（数据更新 ✓）', purpose=PURPOSE_UPDATE)

        from tools.backfill_index_adx import backfill_one
        from trading.market_index_adx_dao import MarketIndexADXDAO
        from utils.online_guard import is_permission_error
        dao = MarketIndexADXDAO()
        latest = _norm_day(chk.get('end') or datetime.now().strftime('%Y-%m-%d'))
        _emit(progress, f'· 指数ADX：{len(todo)} 个未达标 ⇒ 回填 {start} ~ {latest}'
                        f'（复用 tools/backfill_index_adx ✓）')

        # ③ 逐指数隔离 ✓：单个失败**绝不**拖垮其它 ✓（与初始化页同口径 ✓）
        for code in todo:
            try:
                n = backfill_one(code, start, latest, dao)
                out['indices'].setdefault(code, {})
                out['indices'][code].update({'status': 'backfilled', 'backfilled': int(n or 0)})
                _emit(progress, f'  ✓ 指数ADX回填 [{code}]：写入 {int(n or 0)} 行 ✓')
            except Exception as e:                # noqa: BLE001
                if is_permission_error(e):         # 无权限 ⇒ 跳过 ✓（不中断 ✓）
                    out['indices'].setdefault(code, {})
                    out['indices'][code].update({'status': 'skipped',
                                                'error': f'数据源无权限 ✓: {str(e)[:80]}'})
                    _emit(progress, f'  ⏭ 指数ADX跳过 [{code}]：数据源无权限 ✓')
                    logger.warning(f'[ADX就绪] 指数 ADX 无权限跳过 {code}: {e}')
                else:
                    out['indices'].setdefault(code, {})
                    out['indices'][code].update({'status': 'failed',
                                                'error': f'{type(e).__name__}: {str(e)[:80]}'})
                    _emit(progress, f'  ⚠ 指数ADX失败 [{code}]：{str(e)[:80]}')
                    logger.error(f'[ADX就绪] 指数 ADX 回填失败 {code}: {e}')

        # ④ 复检 ✓（自证：回填后是否真的达标 ✓）
        re = check_index_adx(conn, start=start, end=end)
        for c, v in (re.get('indices') or {}).items():
            prev = out['indices'].get(c) or {}
            prev.update({k: v.get(k) for k in ('min', 'max', 'rows', 'ok', 'note')})
            out['indices'][c] = prev
        out['ok'] = bool(re.get('ok'))
        out['note'] = ('指数 ADX 已达标 ✓' if out['ok']
                       else '回填后仍有指数未达标 ✗（见 indices ✓）')
        return out
    except Exception as e:                        # noqa: BLE001 —— 离线 / 无权限 ⇒ 降级 ✓
        from utils.online_guard import is_permission_error
        if is_permission_error(e) or '离线' in str(e):
            out['skipped'] = True
            out['note'] = f'跳过（离线 / 无权限 ✓）: {str(e)[:100]}'
            logger.info(f'[ADX就绪] 指数 ADX 跳过（离线/无权限 ✓）: {e}')
        else:
            out['note'] = f'执行异常 ✗: {type(e).__name__}: {str(e)[:120]}'
            logger.warning(f'[ADX就绪] 指数 ADX 保障失败 ✗: {e}', exc_info=True)
        return out
    finally:
        out['elapsed'] = round(time.time() - t0, 1)


# ================================================================ 板块拥挤度
def check_crowding(conn, days: int = 5) -> Dict:
    """**只读体检**板块拥挤度 ✓（最近 `days` 个交易日里"该有值却为空"的行 ✓）

    ⚠️ 基准（全A）行的 `crowding` **本就恒为 NULL** ✗（自己跟自己比无意义 ✓）
      ⇒ 只统计**非基准**板块行 ✓，否则会天天误报 ✗✓。
    """
    out = {'ok': False, 'days': int(days), 'checked': 0, 'null_rows': 0,
           'missing_rows': 0, 'note': ''}
    try:
        from utils.sector_crowding import base_index_code
        from utils.stock_adx import recent_dates
        # ⚠️ **日期格式必须归一** ✗✓（实测踩到 ✗）：`stock_kline.date` 是 `YYYY-MM-DD` ✓，
        #   而 `market_index_adx.trade_date` 是 `YYYYMMDD` ✓ ⇒ 直接拿前者查后者
        #   ⇒ **一行都匹配不到**✗ ⇒ 体检恒报"无板块行"✗✓（假警报 ✓，比不检查更糟 ✗）。
        dates = [_norm_day(d) for d in recent_dates(conn, days)]
        if not dates:
            out['note'] = '库内无 K 线日期 ✗'
            return out
        base = base_index_code()
        ph = ','.join('?' * len(dates))
        row = conn.execute(
            f'SELECT COUNT(*), SUM(CASE WHEN crowding IS NULL THEN 1 ELSE 0 END) '
            f'FROM market_index_adx WHERE trade_date IN ({ph}) AND index_code<>?',
            (*dates, base)).fetchone()
        out['checked'] = int(row[0] or 0)
        out['null_rows'] = int(row[1] or 0)
        # 缺口 = ①**整行缺失**（该日板块行压根没有 ✓）+ ②有行但 `crowding` 为空 ✓
        #   ⚠️ 两者都必须算 ✗✓：只算 ② 会漏掉"第 12 步没跑 ⇒ 整行都没写"✗
        #     （那正是新装/升级后最常见的形态 ✓，漏掉就等于体检说"齐备"✗✓）。
        expect = len(dates) * max(1, len(_crowding_sector_count()))
        out['expect_rows'] = expect
        out['missing_rows'] = max(0, expect - out['checked']) + int(out['null_rows'])
        out['ok'] = out['checked'] > 0 and out['missing_rows'] == 0
        if out['checked'] == 0:
            out['note'] = '最近区间无板块行 ✗（指数 ADX 可能未就绪 ✓）'
        elif not out['ok']:
            out['note'] = (f'拥挤度缺口 {out["missing_rows"]} 行 ✗'
                           f'（检查 {out["checked"]}/{expect} 行 ✓；第 13 步自愈应补齐 ✓）')
        else:
            out['note'] = '最近区间拥挤度齐备 ✓'
        return out
    except Exception as e:                        # noqa: BLE001
        out['note'] = f'体检异常 ✗: {type(e).__name__}: {str(e)[:120]}'
        logger.warning(f'[ADX就绪] 拥挤度体检失败 ✗: {e}', exc_info=True)
        return out


def _crowding_sector_count() -> List[str]:
    """拥挤度**板块**代码清单 ✓（不含基准 ✓；供热路径只读 ✓）"""
    try:
        from utils.sector_crowding import SECTORS
        return [str(s) for s, _n in SECTORS]
    except Exception as e:                        # noqa: BLE001
        logger.debug(f'[ADX就绪] 读取 SECTORS 失败（按 0 处理 ✓）: {e}')
        return []


def ensure_crowding(conn, *, progress=None) -> Dict:
    """**保障**拥挤度就绪 ✓（`scope='init'` 走**全历史**重算 ✓，幂等 ✓）

    ⚠️ 日更路径**不**在这里重算 ✗ ——【第 13 步】已有 `heal_missing_sector_crowding` ✓，
      本模块只做体检 ✓（避免同一晚算两遍 ✗）。
    """
    t0 = time.time()
    out = {'ok': False, 'skipped': False, 'rows_written': 0, 'note': '', 'elapsed': 0.0}
    try:
        from utils.sector_crowding import update_all_sector_crowding
        _emit(progress, '· 板块拥挤度：全历史重算（幂等 ✓，只写自己的 4 列 ✓）')
        res = update_all_sector_crowding(None)     # None ⇒ **全历史** ✓
        out['rows_written'] = int(res.get('rows_written') or 0)
        out['ok'] = not res.get('failed')
        out['note'] = (f'全历史已重算 ✓（写 {out["rows_written"]} 行 ✓）'
                       if out['ok'] else f'存在失败 ✗: {list((res.get("failed") or {}))}')
        return out
    except Exception as e:                        # noqa: BLE001
        out['note'] = f'执行异常 ✗: {type(e).__name__}: {str(e)[:120]}'
        logger.warning(f'[ADX就绪] 拥挤度保障失败 ✗: {e}', exc_info=True)
        return out
    finally:
        out['elapsed'] = round(time.time() - t0, 1)


# ================================================================ 自检 / 汇总
def run_selfcheck(conn=None) -> Dict:
    """跑一遍等价于 `tools/manual_check_adx.py` 的自检 ✓（**同一实现** ✓）

    ⚠️ 自检项只保留在 `utils/adx_selfcheck.py` 一份 ✓ ——
      CLI（`tools/manual_check_adx.py` ✓）与日更**都**调它 ✓ ⇒ 不会"两套口径"✗。
    """
    try:
        from utils.adx_selfcheck import run_all
        return run_all(conn)
    except Exception as e:                        # noqa: BLE001 —— 自检失败不阻断 ✓
        logger.warning(f'[ADX就绪] 自检执行失败 ✗: {e}', exc_info=True)
        return {'ok': False, 'items': [],
                'note': f'自检异常 ✗: {type(e).__name__}: {str(e)[:120]}'}


def ensure_all(conn, *, scope: str = 'update', progress=None) -> Dict:
    """**统一入口** ✓：按 `scope` 依次保障个股 / 指数 / 拥挤度 / 自检 ✓

    Args:
        scope: `'init'` | `'update'` | `'startup'` ✓（语义见模块 docstring 表 ✓）

    Returns:
        `{'scope','ok','elapsed','stock_adx','index_adx','crowding','selfcheck','note'}`
    """
    t0 = time.time()
    out = {'scope': scope, 'ok': True, 'elapsed': 0.0, 'stock_adx': None,
           'stock_di': None, 'index_adx': None, 'crowding': None,
           'selfcheck': None, 'note': ''}

    # ① 作用域开关 ✓（关掉 ⇒ **只体检** ✓，绝不静默跳过 ✗）
    enabled = _scope_enabled(scope)
    read_only = (scope == 'startup') or (not enabled)
    if not enabled:
        out['note'] = f'scope={scope} 的自动化已关闭 ⇒ 仅体检 ✓'

    try:
        # ② 个股 ADX ✓（本地、无网 ✓ ⇒ 放最前面 ✓）
        out['stock_adx'] = (check_stock_adx(conn) if read_only
                            else ensure_stock_adx(conn, progress=progress))
        # ②-b 个股 DI ✓（2026-12-15 七态：老库升级自动回填 ✓）
        if not read_only:
            out['stock_di'] = ensure_stock_di(conn, progress=progress)
        # ③ 指数 ADX ✓（需联网 ✓；只读模式下**绝不**联网 ✗）
        out['index_adx'] = (check_index_adx(conn) if read_only
                            else ensure_index_adx(conn, progress=progress))
        # ④ 拥挤度 ✓（`init` 才全历史重算 ✓；其余只体检 ✓）
        if read_only or scope != 'init':
            out['crowding'] = check_crowding(conn)
        else:
            out['crowding'] = ensure_crowding(conn, progress=progress)
        # ⑤ 自检 ✓（启动路径不跑：它要读 yaml + 源码文件 ✓，属"排障"而非"启动"✓）
        if scope != 'startup':
            out['selfcheck'] = run_selfcheck(conn)
        # ⑥ 汇总 ✓（**任何一项不过 ⇒ 整体不 ok** ✓，但**不抛** ✗）
        out['ok'] = all(bool((out[k] or {}).get('ok'))
                        for k in ('stock_adx', 'stock_di', 'index_adx', 'crowding')
                        if out[k] is not None)
        if out['selfcheck'] is not None:
            out['ok'] = out['ok'] and bool(out['selfcheck'].get('ok'))
        return out
    except Exception as e:                        # noqa: BLE001 —— 统一入口**绝不**抛 ✓
        out['ok'] = False
        out['note'] = f'执行异常 ✗: {type(e).__name__}: {str(e)[:120]}'
        logger.warning(f'[ADX就绪] ensure_all 异常 ✗: {e}', exc_info=True)
        return out
    finally:
        out['elapsed'] = round(time.time() - t0, 1)
        try:
            write_report(out)                     # 每次保障都留痕 ✓（失败只 warning ✓）
        except Exception as e:                    # noqa: BLE001
            logger.warning(f'[ADX就绪] 报告落盘失败 ✗（不影响主流程 ✓）: {e}')


# ================================================================ 报告
def write_report(report: Dict) -> str:
    """把保障结果**原子**写入 `data/running/adx_readiness.json` ✓（运行产物 ✓，不入库 ✓）

    ⚠️ 原子写 ✓：先写 `.tmp` 再 `replace()` ✓ —— 避免并发读到**半截 JSON** ✗。
    """
    payload = dict(report or {})
    payload.setdefault('generated_at', datetime.now().isoformat(timespec='seconds'))
    path = Path(REPORT_PATH)
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(path.name + '.tmp')
    tmp.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding='utf-8')
    os.replace(tmp, path)                         # 同目录 ⇒ 原子 ✓（Windows 亦可 ✓）
    return str(path)


def read_report() -> Dict:
    """读回上次保障结果 ✓（不存在 / 损坏 ⇒ `{}` ✓，**不抛** ✗）"""
    path = Path(REPORT_PATH)
    try:
        if not path.exists():
            return {}
        return json.loads(path.read_text(encoding='utf-8')) or {}
    except Exception as e:                        # noqa: BLE001
        logger.warning(f'[ADX就绪] 读取报告失败 ✗（按空处理 ✓）: {e}')
        return {}


def startup_check(conn=None) -> Dict:
    """**启动热路径**入口 ✓：只读体检 + 落盘 + WARNING ✓（**绝不**重算 / 联网 ✗）

    返回 `ensure_all(scope='startup')` 的结果 ✓（调用方一般只记日志 ✓）。
    """
    own = False
    try:
        # ① 开关 ✓：`ensure_on_startup=false` ⇒ **连体检都不跑** ✓（用户明确关掉就不要打扰 ✓）
        if not _stock_adx_cfg().get('ensure_on_startup', True):
            return {'scope': 'startup', 'ok': True, 'skipped': True,
                    'note': 'update.stock_adx.ensure_on_startup=false ⇒ 跳过启动体检 ✓'}
        if conn is None:
            from utils.global_db import get_global_db
            conn = get_global_db().connect()
            own = True
        res = ensure_all(conn, scope='startup')
        # 2026-12-15 七态升级：启动体检仍只读；若老库已加 DI 列但缺值，
        # 触发后台线程自动回填（不阻塞 Web 启动、不联网、幂等）。
        try:
            di_res = trigger_di_backfill_if_needed(conn, background=True)
            if di_res.get('scheduled'):
                res['di_backfill'] = di_res
                logger.warning(
                    f'[ADX就绪] 启动检测到 DI 缺口 ⇒ 已启动后台自动回填 ✓'
                    f'（{di_res.get("info", {}).get("missing_rows", 0)} 行）')
        except Exception as e:
            logger.warning(f'[ADX就绪] 启动触发 DI 后台回填失败（忽略 ✓）: {e}')
        if not res.get('ok'):
            # ⚠️ 启动期**只告警** ✓（不能因为缺数据就让 Web 起不来 ✗）
            logger.warning(
                f'[ADX就绪] 启动体检未通过 ✗：个股={((res.get("stock_adx") or {}).get("note") or "-")}；'
                f'指数={((res.get("index_adx") or {}).get("note") or "-")}；'
                f'拥挤度={((res.get("crowding") or {}).get("note") or "-")}'
                f' ⇒ 跑一次数据更新即可自动补齐 ✓')
        return res
    except Exception as e:                        # noqa: BLE001 —— 启动**绝不**因体检失败而失败 ✓
        logger.warning(f'[ADX就绪] 启动体检异常 ✗（已忽略 ✓）: {e}')
        return {'scope': 'startup', 'ok': False,
                'note': f'{type(e).__name__}: {str(e)[:120]}'}
    finally:
        if own:
            try:
                conn.close()
            except Exception:                      # noqa: BLE001
                pass
