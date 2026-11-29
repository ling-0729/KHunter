# -*- coding: utf-8 -*-
"""★ **手工验收自检** ✓ —— 一条命令跑完，只看 ✓/✗ 表 ✓

    python tools/manual_check_adx.py

★★【2026-11-29 REQ-2026-011 ✓】**本文件已降级为薄壳** ✗→✓ ★★
  · 检查逻辑**全部**下沉到 `utils/adx_selfcheck.py` ✓ ——
    日更收尾（`utils.adx_readiness.ensure_all` ✓）与 CLI **共用同一实现** ✓；
  · 为什么必须这样 ✗✓：原先判据只活在本脚本里 ✗ ⇒ 日更**没有任何自动自检** ✗
    ⇒ 文档只能写"用户自己记得跑"✗（这正是"升级/新装必做"那条清单的由来 ✓）。
  · ⚠️ **本文件不得再出现任何判据实现** ✗✓（只允许导入 + 打印 ✓，
    否则"脚本口径"与"流程口径"会再次漂移 ✗ —— 已有守卫用例锁死 ✓）。

**口径** ✓：所有参数以 yaml 文件配置为准 ✓（详见 `utils/adx_selfcheck.py` ✓）。
**范围** ✓：只读 ✓、**不联网** ✓、**不跑回测** ✓（秒级 ✓）。
"""
import logging
import sys

sys.path.insert(0, '.')
logging.disable(logging.CRITICAL)          # 自检只输出结论 ✓

# ⚠️【2026-11-29 ✓】Windows 控制台默认 GBK ⇒ 打印 `✓/✗` 会 `UnicodeEncodeError` ✗
#   （实测：`'gbk' codec can't encode character '\u2713'` ⇒ 脚本**直接崩** ✗✓）
#   ⇒ 显式切到 UTF-8 + `replace` 兜底 ✓（老终端最多显示成 `?`，但**不会崩** ✓）。
try:
    sys.stdout.reconfigure(encoding='utf-8', errors='replace')
    sys.stderr.reconfigure(encoding='utf-8', errors='replace')
except Exception:                          # noqa: BLE001 —— 旧 Python / 非标准流 ⇒ 忽略 ✓
    pass

from utils.adx_selfcheck import run_all   # noqa: E402  ★ 唯一实现 ✓


def main() -> int:
    """打印自检表 ✓ 并返回退出码 ✓（0 = 全过 ✓，1 = 有未过项 ✗）"""
    print('=' * 96)
    print('★ ADX / 大盘档位 —— 手工验收自检 ✓（所有参数以 yaml 为准 ✓）')
    print('=' * 96)

    res = run_all()
    for item in res.get('items') or []:
        mark = '✓' if item.get('ok') else '✗'
        print(f'{mark} {item.get("name"):<34} {item.get("note")}')

    bad = [i.get('name') for i in (res.get('items') or []) if not i.get('ok')]
    print('-' * 96)
    print('结论：' + ('**全部通过 ✓**' if not bad
                    else '**有 ' + str(len(bad)) + ' 项未过 ✗**: ' + ', '.join(bad)))
    return 0 if not bad else 1


if __name__ == '__main__':
    sys.exit(main())
