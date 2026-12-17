# -*- coding: utf-8 -*-
"""原版素材风格的右键菜单 / 面板 / 说明弹窗回归。"""
import os
import sys
from types import SimpleNamespace

from harness import ROOT, check_true, check, finish, info, pet, pump, close

sys.path.insert(0, ROOT)

from PIL import Image  # noqa: E402

from deskpet import paths, win32  # noqa: E402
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
    check_true("开关两帧 14x14 且不同（选中=右帧实心 / 未选=左帧空心）",
               t0.size == (14, 14) and t1.size == (14, 14)
               and t0.tobytes() != t1.tobytes())
    check_true("选中实心帧中心不透明、未选空心帧中心透明",
               t1.getpixel((7, 7))[3] == 255 and t0.getpixel((7, 7))[3] == 0)
    check_true("开关贴图与原版设置行一致始终纯白（不随悬停变暗/变亮）",
               theme.toggle_image(True, 1.0, hover=False).tobytes()
               == theme.toggle_image(True, 1.0, hover=True).tobytes()
               and t1.getpixel((7, 7))[0] >= 240)
    check_true("没有全局 PhotoImage 列表", not hasattr(theme, "_PHOTO_REFS"))

    from tkinter import font as tkfont
    root = None
    p = pet(hidden=True)
    # 测试全程走老板键隐藏态：窗口登记后保持 withdraw，不会在用户屏幕上闪现
    p.boss_api.set_hidden(True)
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
                   and win.winfo_reqwidth() == p.menu._width
                   and win.winfo_reqheight() == p.menu._height,
                   "%dx%d" % (win.winfo_reqwidth(), win.winfo_reqheight()))

        # 悬停高亮：移出后清除，且不会把高亮烤进缓存的底图里
        menu_base = theme.make_panel(p.menu._width, p.menu._height).tobytes()
        idx_cmd = next(i for i in range(p.menu.index("end") + 1)
                       if p.menu.type(i) == "command"
                       and p.menu.entrycget(i, "label") == "状态")
        row_cmd = p.menu._layout_by_idx[idx_cmd]
        p.menu._on_motion(SimpleNamespace(
            x=p.menu._width // 2,
            y=int(row_cmd["top"] + row_cmd["h"] / 2)))
        pump(p, 0.05)
        check_true("菜单悬停高亮生效", p.menu._hover == idx_cmd,
                   "hover=%s" % p.menu._hover)
        menu_fills = {
            p.menu._canvas.itemcget(i, "text"):
            p.menu._canvas.itemcget(i, "fill")
            for i in p.menu._canvas.find_all()
            if p.menu._canvas.type(i) == "text"
            and p.menu._canvas.itemcget(i, "fill") != "#000000"}
        check_true("菜单文字颜色跟悬停走（悬停金黄/其余白色）",
                   menu_fills.get("状态") == "#ffe745"
                   and menu_fills.get("皮肤") == "#f4f4f4",
                   str(menu_fills))
        _old_cursor = win32.cursor_pos
        try:
            win32.cursor_pos = lambda: (1, 1)
            p.menu._check_leave()
        finally:
            win32.cursor_pos = _old_cursor
        check_true("菜单移出后清除悬停高亮", p.menu._hover is None)
        check_true("悬停不污染菜单底图缓存",
                   theme.make_panel(p.menu._width,
                                    p.menu._height).tobytes() == menu_base)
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
        spawn_base = theme.make_panel(236, 214).tobytes()
        sp_fills0 = {sp._canvas.itemcget(i, "text"):
                     sp._canvas.itemcget(i, "fill")
                     for i in sp._canvas.find_all()
                     if sp._canvas.type(i) == "text"
                     and sp._canvas.itemcget(i, "fill") != "#000000"}
        check_true("随机生成：选中项未悬停时文字保持白色",
                   all(v == "#f4f4f4" for k, v in sp_fills0.items()
                       if k in ("史莱姆", "僵尸", "迷失女孩", "兔子")),
                   str(sp_fills0))
        r0 = sp._rects[0]
        sp._on_motion(SimpleNamespace(x=(r0[0] + r0[2]) // 2,
                                      y=(r0[1] + r0[3]) // 2))
        pump(p, 0.06)
        check_true("小面板悬停高亮生效", sp._hover is not None,
                   str(sp._hover))
        sp_fills1 = {sp._canvas.itemcget(i, "text"):
                     sp._canvas.itemcget(i, "fill")
                     for i in sp._canvas.find_all()
                     if sp._canvas.type(i) == "text"
                     and sp._canvas.itemcget(i, "fill") != "#000000"}
        check_true("随机生成：悬停项文字变金黄、选中项仍白色",
                   sp_fills1.get("史莱姆") == "#ffe745"
                   and sp_fills1.get("兔子") == "#f4f4f4",
                   str(sp_fills1))
        sp._on_leave(None)
        pump(p, 0.06)
        check_true("小面板移出后清除悬停高亮", sp._hover is None)
        check_true("悬停不污染小面板底图缓存",
                   theme.make_panel(236, 214).tobytes() == spawn_base)
        p._close_spawn_panel()
        scp = p.open_scale_panel(400, 300)
        pump(p, 0.08)
        check_true("自定义大小面板是原版风格自绘面板",
                   isinstance(scp, widgets.ScalePanel)
                   and (scp.W, scp.H) == (216, 126))

        class _K:
            def __init__(self, keysym, char=""):
                self.keysym = keysym
                self.char = char

        # 直接输入系数：点击读数框 -> 输入 -> 回车确认
        scp._on_hit(("value",))
        check_true("点击系数框进入输入态", scp._editing)
        for ch in "1.25":
            scp._on_key(_K(ch, ch))
        scp._on_key(_K("Return"))
        check_true("直接输入系数生效",
                   abs(p.scale_custom - 1.25) < 1e-9 and not scp._editing,
                   "custom=%.2f" % p.scale_custom)
        # 非法输入不改当前系数
        scp._on_hit(("value",))
        scp._edit_buf = ".."
        scp._on_key(_K("Return"))
        check_true("非法输入不改变系数",
                   abs(p.scale_custom - 1.25) < 1e-9 and not scp._editing,
                   "custom=%.2f" % p.scale_custom)
        # Esc 只取消输入，不关面板
        scp._on_hit(("value",))
        scp._on_key(_K("Escape"))
        check_true("Esc 取消输入且不关面板",
                   not scp._editing and bool(scp.winfo_exists()),
                   "alive=%s" % bool(scp.winfo_exists()))
        texts = [scp._canvas.itemcget(i, "text")
                 for i in scp._canvas.find_all()
                 if scp._canvas.type(i) == "text"]
        check_true("自定义面板不再显示步幅说明或「系数」标注",
                   not any("每步" in t or "步长" in t or "系数" in t
                           for t in texts),
                   str(texts[:6]))
        p._close_scale_panel()
        hk = p.popup_hotkey_panel()
        pump(p, 0.08)
        check_true("老板键面板是原版风格自绘面板",
                   isinstance(hk, widgets.HotkeyPanel)
                   and (hk.W, hk.H) == (284, 148))
        p._close_hotkey_panel()

        # 弹窗
        d = actions.show_status(p)
        pump(p, 0.08)
        texts = [d._canvas.itemcget(i, "text")
                 for i in d._canvas.find_all()
                 if d._canvas.type(i) == "text"] if hasattr(d, "_canvas") else []
        check_true("状态弹窗返回原版风格窗口",
                   d is not None and bool(d.winfo_exists()))
        has_esc = bool(d is not None and d.bind("<Escape>"))
        if d is not None:
            d.destroy()
        pump(p, 0.08)
        check_true("状态弹窗绑定 Esc 关闭且可销毁",
                   has_esc and not bool(d.winfo_exists()) if d is not None
                   else False)
        d2 = actions.about(p)
        pump(p, 0.08)
        ok_about = d2 is not None and bool(d2.winfo_exists())
        if ok_about:
            c = d2.winfo_children()[0]
            ts = [c.itemcget(i, "text") for i in c.find_all()
                  if c.type(i) == "text"]
            ok_about = ("关于玩家桌宠" in ts and bool(d2.bind("<Escape>"))
                        and any("配置文件：" in t for t in ts)
                        and actions._about_player_icon(p) is not None)
            d2.destroy()
            pump(p, 0.08)
        check_true("关于弹窗用原版气泡图标+素材行绘制", ok_about)

        # 源码里不再走系统 messagebox
        for rel in ("deskpet/app.py", "deskpet/ui/actions.py"):
            src = open(os.path.join(ROOT, rel), encoding="utf-8").read()
            check_true("%s 不再用系统 messagebox" % os.path.basename(rel),
                       "messagebox" not in src)
    finally:
        close(p)


main()
sys.exit(finish())