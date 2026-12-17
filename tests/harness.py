# -*- coding: utf-8 -*-
"""测试用的公共脚手架。

原则：**不碰用户正在跑的那只桌宠**。
  · 用一份假的 state 建实例，不读也不写 %APPDATA%\\DeskPet\\state.json
  · 建完立刻 withdraw，屏幕上不留窗口（canvas 操作在隐藏窗口上照样有效）
  · 关掉自动漫游 / 自动战斗 / 自动事件，测试自己决定什么时候开什么
  · 收尾用 root.destroy()，不走 quit()，因此不会存档

用法：
    from harness import pet, pump, check, report, finish
from deskpet import timebase  # noqa: E402
"""
from __future__ import annotations

import os
import sys
import tempfile
import time

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

import main  # noqa: E402
from deskpet import paths, sfx, store, timebase  # noqa: E402

# ---- 测试屏蔽罩：任何 UI 测试都不允许在用户屏幕上出现窗口 ----
# 1) 所有 Toplevel 一创建就 alpha=0（包括测试自己 new 的 Toplevel 与已有子类）；
# 2) 所有 deiconify 前再确认 alpha=0；3) 屏蔽 focus_force/focus_set，
# 避免 alpha=0 的窗口仍然抢走用户焦点或任务栏闪动。
# 4) pet(hidden=True) 默认同时进入老板键隐藏态，弹出面板登记后保持 withdraw。
import tkinter as tk  # noqa: E402

_ORIG_TOPLEVEL_INIT = tk.Toplevel.__init__
_ORIG_DEICONIFY = tk.Wm.deiconify


def _transparent_toplevel_init(self, *args, **kwargs):
    _ORIG_TOPLEVEL_INIT(self, *args, **kwargs)
    try:
        self.attributes("-alpha", 0.0)
    except Exception:
        pass


def _transparent_deiconify(self):
    try:
        self.attributes("-alpha", 0.0)
    except Exception:
        pass
    return _ORIG_DEICONIFY(self)


tk.Toplevel.__init__ = _transparent_toplevel_init
tk.Wm.deiconify = _transparent_deiconify
tk.Misc.focus_force = lambda self: None
tk.Misc.focus_set = lambda self: None

sfx.set_enabled(False)      # 测试机不响：原版音效真放起来是一串「咚咚咚」

# 存档也指到临时目录：有的用例会调 pet.save()（比如勾选随机生成），
# 不拦就会把测试状态写进用户真实存档（踩过一次，把 topmost 关了）
_TMP_SAVE = tempfile.mkdtemp(prefix="deskpet_test_state_")
store.CONFIG_DIR = _TMP_SAVE
store.CONFIG_PATH = os.path.join(_TMP_SAVE, "state.json")
paths.LOG_PATH = os.path.join(_TMP_SAVE, "crash.log")   # 测试异常别写进用户真实日志

main.enable_dpi_awareness()

# 测试用的一份干净存档：位置摆在屏幕中间偏左，免得贴边被夹
FAKE_STATE = {
    "x": 600, "y": 600, "scale_name": "小", "scale_version": 2, "form": "ash",
    "follow": False, "topmost": False,
    "hunger": 80.0, "mood": 82.0, "intimacy": 0.0,
    "battle_on": False, "event_on": False, "coins": 0,
    "_test_no_global_hotkey": True,   # 测试不抢用户的老板键注册
}

_RESULTS: list[tuple[bool, str]] = []


def pet(hidden: bool = True, scale: str | None = None, boss: bool = False):
    """建一只离屏桌宠（默认不进入老板键隐藏态，保证主循环模拟照常推进）。

    测试屏蔽罩已经保证不会在用户屏幕上出现 UI：
    · root 与所有 Toplevel 创建/显示时都设 alpha=0；
    · focus_force/focus_set 被屏蔽，不抢焦点；
    · 纯 UI 测试会显式 `p.boss_api.set_hidden(True)` 进入老板键隐藏态，
      菜单/面板登记后保持 withdraw。
    """
    st = dict(FAKE_STATE)
    if scale:
        st["scale_name"] = scale
    p = main.DeskPet(st)
    if hidden:
        try:
            p.root.attributes("-alpha", 0.0)
        except Exception:
            pass
    # __init__ 会装全局键鼠钩子；离屏测试必须马上摘掉，否则真实鼠标/键盘点击会串进
    # p.keys / p._click，造成 test_takeover 等依赖按键时序的用例偶发跳到 attack/jump。
    try:
        p.hook.uninstall()
    except Exception:
        pass
    p.hook.install = lambda: True
    # 禁掉所有自主动作，测试里自己触发
    p.next_wander = time.time() + 1e9
    p.next_battle = time.time() + 1e9
    p.next_event = time.time() + 1e9
    p.next_perch = time.time() + 1e9
    p.set_mode("idle")
    # 假存档里的 y=600 和真地面（_stand_y）差着一大截，刚建出来会先「从半空往下掉」，
    # 各测试头 0.3 秒都在下坠状态里 —— 有的场景（迷失女孩 / 刷怪）会被 fall 挡在门外，
    # 于是整组偶发失败。这里直接放到地面上站稳再交给测试。
    p.y = float(p._stand_y())
    p._place()
    p.root.update()
    if hidden:
        p.root.withdraw()
        if boss:
            p.boss_api.set_hidden(True)
    return p


def pump(p, sec: float):
    """跑主循环 sec 秒（不 sleep 满，按帧推进）。"""
    t_end = timebase.now() + sec
    while timebase.now() < t_end:
        try:
            p.root.update()
        except Exception:
            return
        time.sleep(0.004)


def close(p):
    """收尾：停止战斗、销毁窗口，不写存档。"""
    try:
        p.boss_listener.stop()
    except Exception:
        pass
    try:
        p.hook.uninstall()
    except Exception:
        pass
    try:
        p.battle.stop()
    except Exception:
        pass
    try:
        p.event.stop()
    except Exception:
        pass
    try:
        p.root.destroy()
    except Exception:
        pass


def check(name: str, expect: float, actual: float, tol: float,
          unit: str = "", note: str = "") -> bool:
    """expect ± tol（tol 是绝对量）判 PASS/FAIL，并打印一行。"""
    ok = abs(actual - expect) <= tol
    _RESULTS.append((ok, name))
    flag = "PASS" if ok else "FAIL"
    extra = ("  " + note) if note else ""
    print("[%s] %-26s 期望 %8.2f ±%-6.2f 实测 %8.2f %s%s"
          % (flag, name, expect, tol, actual, unit, extra))
    return ok


def check_true(name: str, cond: bool, note: str = "") -> bool:
    _RESULTS.append((bool(cond), name))
    print("[%s] %-26s %s" % ("PASS" if cond else "FAIL", name, note))
    return bool(cond)


def info(name: str, value, note: str = ""):
    print("[info] %-26s %s %s" % (name, value, note))


def finish() -> int:
    bad = [n for ok, n in _RESULTS if not ok]
    print("\n%d 项检查，%d 失败%s" % (len(_RESULTS), len(bad),
                                     ("：" + "、".join(bad)) if bad else ""))
    return 1 if bad else 0
