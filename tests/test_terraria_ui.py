# -*- coding: utf-8 -*-
"""原版素材风格的右键菜单 / 面板 / 说明弹窗回归。"""
import os
import sys

from harness import ROOT, check_true, check, finish, info, pet, pump, close

sys.path.insert(0, ROOT)

from PIL import Image  # noqa: E402

from deskpet import paths  # noqa: E402
from deskpet.ui import actions  # noqa: E402
from deskpet.ui import terraria_dialogs as dialogs  # noqa: E402
from deskpet.ui import terraria_theme as theme  # noqa: E402
from deskpet.ui import terraria_widgets as widgets  # noqa: E402
from deskpet.ui.terraria_menu import TerrariaMenu  # noqa: E402


def main():
    ui_dir = paths.UI_DIR
    expected = {
        "chat.png": (32, 26),
        "icon_next.png": (16, 16),
        "inner_panel_background.png": (24, 27),
        "settings_inputs_border.png": (66, 32),
        "settings_toggle.png": (30, 14),
    }
    ok_files, ok_size = True, True
    for name, size in expected.items():
        path = os.path.join(ui_dir, name)
        if not os.path.isfile(path):
            ok_files = False
            continue
        with Image.open(path) as im:
            if im.size != size:
                ok_size = False
    check_true("原版 UI 贴图齐全", ok_files, "%d 张" % len(expected))
    check_true("贴图尺寸是原版 1x 尺寸", ok_size)

    bg = theme.make_panel(64, 44)
    check_true("UIPanel 四角透明", bg.getpixel((0, 0))[3] == 0)
    center = bg.getpixel((32, 22))
    check_true("UIPanel 中心为原版深蓝", center[2] > center[0] and center[3] > 200,
               str(center))
    sep = theme.make_separator(120)
    check_true("分隔线尺寸正确", sep.width == 120 and sep.height >= 4)
    t0 = theme.toggle_image(False, 1.0)
    t1 = theme.toggle_image(True, 1.0)
    check_true("开关两帧 15x14 且不同",
               t0.size == (15, 14) and t1.size == (15, 14)
               and t0.tobytes() != t1.tobytes())
    check_true("没有全局 PhotoImage 列表", not hasattr(theme, "_PHOTO_REFS"))

    from tkinter import font as tkfont
    root = None
    p = pet(hidden=False)
    root = p.root
    try:
        f = tkfont.Font(root=root, family=theme.FONT_FAMILY, size=-14)
        sample = "一二三四五六七八九十。"
        max_w = int(f.measure("一二三四五"))
        lines = dialogs._wrap_lines(sample, f, max_w)
        orphan = [ln for ln in lines if ln and ln[0] in dialogs._NO_LINE_START]
        check_true("折行不让标点落单到行首", not orphan, str(lines))
        check_true("折行保留显式空行",
                   dialogs._wrap_lines("甲\n\n乙", f, max_w) == ["甲", "", "乙"])

        check_true("右键菜单是自绘 TerrariaMenu",
                   isinstance(p.menu, TerrariaMenu))
        p.menu.tk_popup(260, 140)
        pump(p, 0.12)
        win = p.menu._win
        check_true("菜单弹出且尺寸=布局尺寸",
                   win is not None and win.winfo_exists()
                   and win.winfo_width() == p.menu._width
                   and win.winfo_height() == p.menu._height,
                   "%dx%d" % (p.menu._width, p.menu._height))
        # 勾选 / 命令调度：独立菜单，不碰桌宠状态
        from tkinter import BooleanVar
        v = BooleanVar(master=root, value=False)
        fired = []
        m = TerrariaMenu(root, owner=p)
        m.add_checkbutton(label="测试", variable=v,
                          command=lambda: fired.append(v.get()))
        m._activate(0)
        pump(p, 0.05)
        check_true("勾选先切变量再执行回调",
                   bool(v.get()) and fired == [True], str(fired))
        p.menu.unpost()
        pump(p, 0.05)
        check_true("unpost 后菜单窗口销毁", p.menu._win is None)

        # 面板类
        sp = p.open_spawn_panel(400, 300)
        pump(p, 0.08)
        check_true("随机生成面板是原版风格自绘面板",
                   isinstance(sp, widgets.SpawnPanel)
                   and (sp.W, sp.H) == (236, 214))
        p._close_spawn_panel()
        scp = p.open_scale_panel(400, 300)
        pump(p, 0.08)
        check_true("自定义大小面板是原版风格自绘面板",
                   isinstance(scp, widgets.ScalePanel)
                   and (scp.W, scp.H) == (260, 182))
        p._close_scale_panel()
        hk = p.popup_hotkey_panel()
        pump(p, 0.08)
        check_true("老板键面板是原版风格自绘面板",
                   isinstance(hk, widgets.HotkeyPanel)
                   and (hk.W, hk.H) == (284, 178))
        p._close_hotkey_panel()

        # 弹窗
        d = actions.show_status(p)
        pump(p, 0.08)
        texts = [d._canvas.itemcget(i, "text")
                 for i in d._canvas.find_all()
                 if d._canvas.type(i) == "text"] if hasattr(d, "_canvas") else []
        check_true("状态弹窗返回原版风格窗口",
                   d is not None and bool(d.winfo_exists()))
        d.event_generate("<Escape>")
        pump(p, 0.08)
        check_true("Esc 关闭状态弹窗",
                   not bool(d.winfo_exists()) if d is not None else True)
        d2 = actions.about(p)
        pump(p, 0.08)
        ok_about = d2 is not None and bool(d2.winfo_exists())
        if ok_about:
            c = d2.winfo_children()[0]
            ts = [c.itemcget(i, "text") for i in c.find_all()
                  if c.type(i) == "text"]
            ok_about = "关于玩家桌宠" in ts
            d2.event_generate("<Escape>")
            pump(p, 0.08)
        check_true("关于弹窗标题/正文由原版风格窗口绘制", ok_about)

        # 源码里不再走系统 messagebox
        for rel in ("deskpet/app.py", "deskpet/ui/actions.py"):
            src = open(os.path.join(ROOT, rel), encoding="utf-8").read()
            check_true("%s 不再用系统 messagebox" % os.path.basename(rel),
                       "messagebox" not in src)
    finally:
        close(p)


main()
sys.exit(finish())