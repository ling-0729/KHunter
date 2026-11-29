#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""出场参数 walk-forward 校验工具（纯标准库，可直接用平台 Python 跑）。

用途：**防止"只在上行样本上调出来的参数"被当成改进落地**。
2026-10-10 的教训：把 `trailing_drawdown_pct` 8→12、`hold_period` 10→20 之后，
  · 同区间 2025-05-01~2026-10：+107.79% ⇒ +63.88%（**−43.91pp**）；
  · **同一 2026 段、不同起跑日符号相反**：2026-01 起 +9.98pp、2025-05 起 −8.44pp。
  ⇒ 典型过拟合（路径依赖 + 样本期偏差）。本工具就是把这次的手工排查固化成一条命令。

用法（两种模式）：

  1) 校验（读已有回测结果，秒级）：
     python tools/exit_param_walkforward.py check \\
         --version "旧(8/10)=808,809" --version "新(12/20)=814,815"

  2) 计划（打印"要跑哪些批次"的清单；⚠️ 出场参数多为 yaml-only，**不能一个批次并行**）：
     python tools/exit_param_walkforward.py plan \\
         --param trailing_drawdown_pct=8,10,12 --param hold_period=10,15,20 \\
         --starts 20250101,20250501,20260101 --strategy 金三角策略

判定口径（check 模式）：
  · 对**每个共同起跑日**，比较两个版本在各分段的收益差；
  · 若同一分段的差值在不同起跑日**符号相反** ⇒ ⚠️ **翻号**（过拟合嫌疑，最严重）；
  · 若所有起跑日、所有分段**同向为正** ⇒ ✅ 一致改善（可进入下一步）；
  · 若所有起跑日、所有分段**同向为负** ⇒ ❌ 一致变差（放弃）；
  · 其余 ⇒ ⚠️ 混合，需人工判断。
"""
import argparse
import json
import os
import sqlite3
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
DB_DEFAULT = os.path.join(ROOT, "data", "stock_selection.db")


def dash(d):
    d = str(d)
    return "%s-%s-%s" % (d[:4], d[4:6], d[6:8]) if len(d) == 8 and '-' not in d else d


def load_curve(cur, rid):
    cur.execute("SELECT date, capital FROM backtest_equity_curve WHERE result_id=? ORDER BY date", (rid,))
    return [(str(d).replace('-', ''), float(c)) for d, c in cur.fetchall()]


def seg_stats(cv, lo, hi):
    """分段收益 + 段内最大回撤（基准 = 区间前一交易日权益）

    ⚠️ 日期必须归一为 `YYYYMMDD` ✗✓ —— 曲线里存的是 `YYYYMMDD`（本项目其它表用 `YYYY-MM-DD`，
       混用会让比较**静默失配**（全部分段返回 None），实测踩过 ✗。
    """
    lo, hi = str(lo).replace('-', '')[:8], str(hi).replace('-', '')[:8]
    idx = [i for i, (d, _c) in enumerate(cv) if lo <= d <= hi]
    if not idx:
        return None, None
    i0 = idx[0]
    base = cv[i0 - 1][1] if i0 > 0 else cv[i0][1]
    peak, mdd = base, 0.0
    for i in idx:
        peak = max(peak, cv[i][1])
        mdd = min(mdd, cv[i][1] / peak - 1)
    return (cv[idx[-1]][1] / base - 1) * 100, mdd * 100


def cmd_check(args):
    con = sqlite3.connect(args.db)
    cur = con.cursor()
    versions = []
    for spec in args.version:
        name, _, ids = spec.partition('=')
        runs = []
        for rid in [x.strip() for x in ids.split(',') if x.strip()]:
            cur.execute("SELECT id, start_date, end_date, total_return, max_drawdown FROM backtest_result WHERE id=?", (rid,))
            r = cur.fetchone()
            if not r:
                print("  ⚠️ 找不到 result_id=%s，跳过" % rid)
                continue
            cv = load_curve(cur, rid)
            runs.append(dict(rid=r[0], sd=dash(r[1]), ed=dash(r[2]),
                             total=r[3], mdd=r[4], cv=cv))
        versions.append((name.strip(), runs))
    con.close()

    segs = []
    for s in (args.segments.split(',') if args.segments else []):
        lo, _, hi = s.partition(':')
        segs.append((dash(lo), dash(hi)))
    if not segs:
        # 默认：按"起跑日不同"自动取年份分段
        years = set()
        for _n, runs in versions:
            for r in runs:
                years.add(r['sd'][:4])
                years.add(r['ed'][:4])
        for y in sorted(years):
            segs.append(("%s0101" % y, "%s1231" % y))

    print("=" * 108)
    print("分段：%s" % "，".join("%s~%s" % s for s in segs))
    for name, runs in versions:
        print()
        print("### 版本：%s" % name)
        print("   %-6s %-10s %-10s %10s %9s | %s" % ("id", "起跑日", "结束日", "全段收益", "全段回撤",
                                                    "  ".join("%s~%s" % (a[:6], b[:6]) for a, b in segs)))
        for r in sorted(runs, key=lambda x: x['sd']):
            cells = []
            for lo, hi in segs:
                v, _m = seg_stats(r['cv'], lo, hi)
                cells.append("%+8.2f%%" % v if v is not None else "    -   ")
            print("   %-6s %-10s %-10s %+9.2f%% %8.2f%% | %s"
                  % (r['rid'], r['sd'], r['ed'], r['total'] or 0, r['mdd'] or 0, "  ".join(cells)))

    if len(versions) != 2:
        print()
        print("（需恰好两个 --version 才能做对比判定）")
        return 0

    (na, ra), (nb, rb) = versions
    print()
    print("=" * 108)
    print("### 对比：%s  ⇒  %s" % (na, nb))
    a_by_sd = {r['sd']: r for r in ra}
    signs = []           # 每段、每起跑日的差值（用于翻号判定）
    rows_out = []
    all_pairs = []
    for sd in sorted(set(a_by_sd) & {r['sd'] for r in rb}):
        A = a_by_sd[sd]
        B = [r for r in rb if r['sd'] == sd][0]
        all_pairs.append((sd, A, B))
        cells = []
        for lo, hi in segs:
            va, _ma = seg_stats(A['cv'], lo, hi)
            vb, _mb = seg_stats(B['cv'], lo, hi)
            if va is None or vb is None:
                cells.append(("    -   ", None))
                continue
            d = vb - va
            signs.append((sd, "%s~%s" % (lo[:6], hi[:6]), d))
            cells.append(("%+8.2fpp" % d, d))
        print("   起跑日 %s：全段 %+.2f%% ⇒ %+.2f%%（%+.2fpp）" %
              (sd, A['total'] or 0, B['total'] or 0, (B['total'] or 0) - (A['total'] or 0)))
        print("       分段差值（新 − 旧）：%s" % "  ".join("%s=%s" % (segs[i][0][:6], cells[i][0])
                                                        for i in range(len(segs))))
        rows_out.append((sd, cells))

    # ---- 判定（**全段差值也纳入** ✓：它是最强的翻号信号 ✗✓） ----
    print()
    print("### 判定")
    per_seg = {}
    for sd, seg, d in signs:
        per_seg.setdefault(seg, []).append((sd, d))
    for sd, A, B in all_pairs:
        per_seg.setdefault("全段", []).append((sd, (B['total'] or 0) - (A['total'] or 0)))
    flip = False
    for seg, items in per_seg.items():
        pos = any(d > 1e-9 for _s, d in items)
        neg = any(d < -1e-9 for _s, d in items)
        if pos and neg:
            flip = True
            print("   ⚠️ 分段 %s **在不同起跑日符号相反**：%s"
                  % (seg, "，".join("%s %+.2fpp" % (s, d) for s, d in items)))
    if flip:
        print("   ⇒ ❌ **判定：过拟合（翻号）** —— 同一段行情、不同起跑日结论相反，说明差异来自路径依赖而非参数优劣。")
        print("   ⇒ 处理：**回滚该参数**，并在 yaml 注释里记录本条证据。")
    else:
        alld = [d for _s, _seg, d in signs]
        if alld and all(d > 0 for d in alld):
            print("   ⇒ ✅ 一致改善（所有起跑日、所有分段同向为正）——仍需跑 walk-forward 新样本确认。")
        elif alld and all(d < 0 for d in alld):
            print("   ⇒ ❌ 一致变差，放弃该参数。")
        else:
            print("   ⇒ ⚠️ 混合（无翻号但有正有负），需人工判断，建议扩样本。")
    return 0


def cmd_plan(args):
    grid = [p.split('=') for p in args.param]
    names = [g[0] for g in grid]
    vals = [[v.strip() for v in g[1].split(',')] for g in grid]
    combos = [[]]
    for v in vals:
        combos = [c + [x] for c in combos for x in v]
    starts = [dash(s) for s in args.starts.split(',')]

    print("=" * 108)
    print("### 参数组合（%d 组）× 起跑日（%d 个）= %d 次回测" % (len(combos), len(starts), len(combos) * len(starts)))
    print()
    print("⚠️ **关键限制**：`%s` 等出场参数多为 **yaml-only**（`config/backtest_engine_config.yaml` 的 `backtest:` 节），" % "/".join(names))
    print("   前端/批次 config **带不动**它们，且同一批次内后面的任务会读到**被改过的 yaml** ⇒")
    print("   **必须先改 yaml、再提交该组合的批次，串行执行**（不能一个大批次并行跑完）。")
    print()
    print("#### 执行清单（按序执行，每组一次）")
    for i, c in enumerate(combos, 1):
        setting = "，".join("%s=%s" % (n, v) for n, v in zip(names, c))
        print("   %2d) 改 yaml: %-46s ⇒ 提交批次（%d 个区间）" % (i, setting, len(starts)))
    print()
    print("#### 提交用 payload 模板（每组把 tasks 填成各起跑日；end 用当前数据末日）")
    tasks = [dict(strategy_name=args.strategy, start_date=s, end_date=args.end,
                  timing_strategy=args.timing, support_level_method=args.support)
             for s in starts]
    print(json.dumps({"tasks": tasks,
                      "config": {"initial_capital": 500000, "score_threshold": 60,
                                 "max_daily_buys": 20, "stop_loss": -6,
                                 "take_profit": 60, "max_hold_days": 10}},
                     ensure_ascii=False, indent=2))
    print()
    print("#### 提交命令（示例；服务需在跑）")
    print("   curl -X POST http://127.0.0.1:5000/backtest/batch/submit \\")
    print("        -H \"Content-Type: application/json\" -d @plan_payload.json")
    print()
    print("#### 跑完后校验")
    print("   python tools/exit_param_walkforward.py check \\")
    for i, c in enumerate(combos):
        print("       %s --version \"%s=%s\"" % ("  " if i else "", "，".join("%s=%s" % (n, v) for n, v in zip(names, c)), "<该组的 result_id，逗号分隔>"))
    print()
    print("判定要求：**所有起跑日、所有分段同向为正**才可落地（见 check 模式判定口径）。")
    return 0


def main():
    ap = argparse.ArgumentParser(description="出场参数 walk-forward 校验/计划工具")
    sub = ap.add_subparsers(dest='mode', required=True)

    c = sub.add_parser('check', help='读已有结果做分段/多起跑日一致性判定')
    c.add_argument('--version', action='append', required=True,
                   help='形如 "标签=808,809"（可重复两次做对比）')
    c.add_argument('--segments', default='', help='形如 20250101:20251231,20260101:20261031；默认按年自动分段')
    c.add_argument('--db', default=DB_DEFAULT)

    p = sub.add_parser('plan', help='生成参数网格的执行清单与提交 payload')
    p.add_argument('--param', action='append', required=True, help='形如 trailing_drawdown_pct=8,10,12')
    p.add_argument('--starts', default='20250101,20250501,20260101')
    p.add_argument('--end', default='20261009')
    p.add_argument('--strategy', default='金三角策略')
    p.add_argument('--timing', default='turtle_plus')
    p.add_argument('--support', default='ma20')

    args = ap.parse_args()
    return cmd_check(args) if args.mode == 'check' else cmd_plan(args)


if __name__ == '__main__':
    sys.exit(main())
