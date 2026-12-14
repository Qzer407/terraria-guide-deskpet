# -*- coding: utf-8 -*-
"""「设置 → 动作」开出来的数值面板：人物和 Zzz 在同一个窗口。

全部离屏做：面板建出来立刻 withdraw，只 invoke 按钮，不动真实光标。
"""
from __future__ import annotations

import sys
import tkinter as tk

from harness import check, check_true, close, pet, finish

import deskpet.art as pet_art
from deskpet import fx


def find_buttons(win):
    found = {}

    def walk(w):
        for c in w.winfo_children():
            if isinstance(c, tk.Button):
                found.setdefault(str(c.cget("text")), c)
            walk(c)

    walk(win)
    return found


def find_labels(win):
    out = []

    def walk(w):
        for c in w.winfo_children():
            if isinstance(c, tk.Label):
                out.append(str(c.cget("text")))
            walk(c)

    walk(win)
    return out


def main():
    p = pet()
    p.state["zzz_dx"] = fx.ZZZ_DX_DEFAULT
    p.state["zzz_sink"] = fx.ZZZ_SINK_DEFAULT
    fx.ZZZ_SINK = fx.ZZZ_SINK_DEFAULT
    pet_art.LIE_SINK = pet_art.LIE_SINK_DEFAULT

    win = p.open_tweak_panel(300, 300)
    win.withdraw()
    p.root.update()
    check_true("打开一个面板", win.winfo_exists())
    btns = find_buttons(win)
    labels = find_labels(win)
    # 一个窗口里：人物一行 + Zzz 两行
    check_true("人物/左右/上下都在", all(k in labels for k in ("人物", "Zzz", "睡姿", "左右", "上下")),
               "标签=%s" % labels)
    check_true("上移/下移 + 四个方向键", all(k in btns for k in ("上移", "下移", "←", "→", "↑", "↓")))
    check_true("两个复位 + 关闭", all(k in btns for k in ("复位睡姿", "复位 Zzz", "关闭")))

    # 人物：连点两次「下移」
    for _ in range(2):
        btns["下移"].invoke()
        p.root.update()
        check_true("点睡姿后面板还在", p.tweak_panel is win and win.winfo_exists())
    check("睡姿下移两次", pet_art.LIE_SINK_DEFAULT + 0.8, pet_art.LIE_SINK, 0.01, "px")

    # Zzz：同一个面板里接着连点
    for i in range(3):
        btns["↓"].invoke()
        p.root.update()
        check_true("点 Zzz 第 %d 次后面板还在" % (i + 1),
                   p.tweak_panel is win and win.winfo_exists())
    check("Zzz 下移三次", fx.ZZZ_SINK_DEFAULT + 1.5, p.state["zzz_sink"], 0.01, "px")
    btns["←"].invoke()
    p.root.update()
    check("Zzz 左移一次", fx.ZZZ_DX_DEFAULT - 0.5, p.state["zzz_dx"], 0.01, "px")

    # 两个复位各管各的
    btns["复位睡姿"].invoke()
    p.root.update()
    check("复位睡姿", pet_art.LIE_SINK_DEFAULT, pet_art.LIE_SINK, 0.01, "px")
    check("复位睡姿不动 Zzz", fx.ZZZ_SINK_DEFAULT + 1.5, p.state["zzz_sink"], 0.01, "px")
    check_true("复位后面板还在", p.tweak_panel is win)

    btns["复位 Zzz"].invoke()
    p.root.update()
    check("复位 Zzz dx", fx.ZZZ_DX_DEFAULT, p.state["zzz_dx"], 0.01, "px")
    check("复位 Zzz sink", fx.ZZZ_SINK_DEFAULT, p.state["zzz_sink"], 0.01, "px")

    btns["关闭"].invoke()
    p.root.update()
    check_true("点关闭才收", p.tweak_panel is None)

    # 与「随机生成」面板互斥
    win2 = p.open_tweak_panel(300, 300)
    win2.withdraw()
    p.root.update()
    p.open_spawn_panel(300, 300)
    p.root.update()
    check_true("开随机生成时数值面板自动收", p.tweak_panel is None)
    p._close_spawn_panel()

    p.tweak_panel = None
    close(p)
    return finish()


if __name__ == "__main__":
    sys.exit(main())
