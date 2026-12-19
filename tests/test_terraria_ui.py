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
from deskpet.ui import terraria_inventory as inventory  # noqa: E402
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
        "settings_panel.png": (8, 30),
        "inventory_back.png": (52, 52),
        "inventory_back9.png": (52, 52),
        "inventory_back7.png": (52, 52),
        "trash.png": (32, 32),
        "chest_stack.png": (32, 30),
        "sort_inventory.png": (30, 30),
        "bestiary_button.png": (64, 30),
        "emotes_button.png": (64, 32),
        "lock_1.png": (50, 22),
        "block_replace_0.png": (72, 22),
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
    check_true("开关两帧 14x14 且不同（已选=带中心点左帧 / 未选=实心白右帧）",
               t0.size == (14, 14) and t1.size == (14, 14)
               and t0.tobytes() != t1.tobytes())
    check_true("已选帧中心透明带圆点、未选帧中心不透明实心",
               t1.getpixel((7, 7))[3] == 0 and t0.getpixel((7, 7))[3] == 255)
    check_true("开关贴图与原版设置行一致始终纯白（不随悬停变暗/变亮）",
               theme.toggle_image(True, 1.0, hover=False).tobytes()
               == theme.toggle_image(True, 1.0, hover=True).tobytes()
               and t0.getpixel((7, 7))[0] >= 240)
    check_true("没有全局 PhotoImage 列表", not hasattr(theme, "_PHOTO_REFS"))
    row_n = theme.settings_row(120, 30, False, s=1.0)
    row_h = theme.settings_row(120, 30, True, s=1.0)
    check_true("设置行底条 8x30→目标尺寸，悬停比常态亮",
               row_n.size == (120, 30) and row_h.size == (120, 30)
               and sum(row_h.getpixel((60, 15))[:3])
               > sum(row_n.getpixel((60, 15))[:3]))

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
                       and p.menu.entrycget(i, "label") == "背包")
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
        check_true("菜单文字颜色跟原版设置行（悬停 White / 其余 Silver）",
                   menu_fills.get("背包") == "#ffffff"
                   and menu_fills.get("皮肤") == "#c0c0c0",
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
        # 原版 UIKeybindingToggleListItem 布局：文字在左、开关贴图在最右侧
        from tkinter import BooleanVar as _BV
        v_side = _BV(master=root, value=True)
        v_side_off = _BV(master=root, value=False)
        m_side = TerrariaMenu(root, owner=p)
        m_side.add_checkbutton(label="测试开关", variable=v_side)
        m_side.add_checkbutton(label="测试关闭", variable=v_side_off)
        m_side._compute_layout()
        bg_side = m_side._render_background(None)
        cy_side = m_side._layout[0]["top"] + m_side._layout[0]["h"] // 2
        cy_side_off = m_side._layout[1]["top"] + m_side._layout[1]["h"] // 2
        _ui = m_side.ui
        _sc = lambda v: theme.sc(_ui, v)
        _icon = theme.toggle_image(True, _ui)
        icon_left = m_side._width - m_side._row_x - _sc(10) - _icon.width
        _ring_off = max(1, _sc(3))
        _mid_off = _icon.width // 2
        px_right = bg_side.getpixel((icon_left + _ring_off, cy_side))
        px_center = bg_side.getpixel((icon_left + _mid_off, cy_side))
        px_off_center = bg_side.getpixel((icon_left + _mid_off, cy_side_off))
        px_left = bg_side.getpixel((_sc(8), cy_side))
        check_true("勾选图标在行最右侧（已选=白圈带中心点、未选=实心白），左侧不再是图标列",
                   sum(px_right[:3]) > 650 and sum(px_center[:3]) < 300
                   and sum(px_off_center[:3]) > 650
                   and sum(px_left[:3]) < 300,
                   "ring=%s center=%s off=%s left=%s" % (
                       px_right, px_center, px_off_center, px_left))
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
        ui = p.ui
        pan_sc = lambda v: theme.sc(ui, v)
        sp = p.open_spawn_panel(400, 300)
        pump(p, 0.08)
        check_true("随机生成面板是原版风格自绘面板",
                   isinstance(sp, widgets.SpawnPanel)
                   and (sp.W, sp.H) == (pan_sc(284), pan_sc(214)),
                   "%s vs %s" % ((sp.W, sp.H), (pan_sc(284), pan_sc(214))))
        sp_bottom = [r for r in sp._rects if r[4][0] == "btn"]
        check_true("随机生成面板底部按钮统一 60×28 且 x=12/112/212",
                   len(sp_bottom) == 3 and
                   all(r[2] - r[0] == pan_sc(60) and r[3] - r[1] == pan_sc(28)
                       for r in sp_bottom)
                   and [r[0] for r in sp_bottom]
                   == [pan_sc(12), pan_sc(112), pan_sc(212)],
                   str([(r[4], r[0], r[2]-r[0], r[3]-r[1]) for r in sp_bottom]))
        spawn_base = theme.make_panel(pan_sc(284), pan_sc(214), s=ui).tobytes()
        sp_fills0 = {sp._canvas.itemcget(i, "text"):
                     sp._canvas.itemcget(i, "fill")
                     for i in sp._canvas.find_all()
                     if sp._canvas.type(i) == "text"
                     and sp._canvas.itemcget(i, "fill") != "#000000"}
        check_true("随机生成：常态文字为原版 Silver",
                   all(v == "#c0c0c0" for k, v in sp_fills0.items()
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
        check_true("随机生成：悬停项文字 White、其余 Silver",
                   sp_fills1.get("史莱姆") == "#ffffff"
                   and sp_fills1.get("兔子") == "#c0c0c0",
                   str(sp_fills1))
        sp._on_leave(None)
        pump(p, 0.06)
        check_true("小面板移出后清除悬停高亮", sp._hover is None)
        check_true("悬停不污染小面板底图缓存",
                   theme.make_panel(pan_sc(284), pan_sc(214),
                                    s=ui).tobytes() == spawn_base)
        p._close_spawn_panel()
        scp = p.open_scale_panel(400, 300)
        pump(p, 0.08)
        check_true("自定义大小面板是原版风格自绘面板",
                   isinstance(scp, widgets.ScalePanel)
                   and (scp.W, scp.H) == (pan_sc(284), pan_sc(126)),
                   "%s vs %s" % ((scp.W, scp.H), (pan_sc(284), pan_sc(126))))
        sc_close = [r for r in scp._rects if r[4] == ("close",)]
        check_true("自定义大小面板关闭按钮统一 60×28 且居中",
                   len(sc_close) == 1 and
                   sc_close[0][2] - sc_close[0][0] == pan_sc(60) and
                   sc_close[0][3] - sc_close[0][1] == pan_sc(28) and
                   sc_close[0][0] == pan_sc(112),
                   str(sc_close))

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
                   and (hk.W, hk.H) == (pan_sc(284), pan_sc(148)),
                   "%s vs %s" % ((hk.W, hk.H), (pan_sc(284), pan_sc(148))))
        hk_bottom = hk._rects
        check_true("老板键面板底部按钮统一 60×28 且 x=12/112/212",
                   len(hk_bottom) == 3 and
                   all(r[2] - r[0] == pan_sc(60) and r[3] - r[1] == pan_sc(28)
                       for r in hk_bottom)
                   and [r[0] for r in hk_bottom]
                   == [pan_sc(12), pan_sc(112), pan_sc(212)],
                   str([(r[4], r[0], r[2]-r[0], r[3]-r[1]) for r in hk_bottom]))
        check_true("三个小面板宽度统一为 284",
                   sp.W == scp.W == hk.W == pan_sc(284),
                   "spawn=%d scale=%d hotkey=%d" % (sp.W, scp.W, hk.W))
        p._close_hotkey_panel()

        # 弹窗（状态面板：原版主背包 10×5 槽位 + 钱币/弹药列 + 垃圾桶 + 图鉴/表情/排序按钮）
        rects = inventory.slot_rects(1.0)
        coin_r = inventory.coin_slot_rects(1.0)
        ammo_r = inventory.ammo_slot_rects(1.0)
        small_r = inventory.small_button_rects(1.0)
        check_true("背包槽位是原版 10×5 布局（0.85 缩放、步长 56、起点 20）",
                   len(rects) == 50
                   and rects[0] == (20, 20, 44, 44)
                   and rects[9] == (448, 20, 44, 44)
                   and rects[10] == (20, 67, 44, 44)
                   and rects[49] == (448, 210, 44, 44),
                   str((rects[0], rects[9], rects[10], rects[49])))
        check_true("钱币/弹药 4 行 0.6 缩放槽位与垃圾桶/图鉴/表情/排序按钮坐标同原版源码",
                   len(coin_r) == 4 and coin_r[0] == (497, 105, 31, 31)
                   and coin_r[-1] == (497, 205, 31, 31)
                   and ammo_r[0] == (534, 105, 31, 31)
                   and ammo_r[-1] == (534, 205, 31, 31)
                   and inventory.trash_rect(1.0) == (448, 258, 44, 44)
                   and small_r["quickstack"] == (498, 244, 32, 30)
                   and small_r["sort"] == (534, 244, 30, 30)
                   and small_r["bestiary"] == (498, 278, 30, 30)
                   and small_r["emotes"] == (534, 278, 30, 30),
                   str((coin_r[0], coin_r[-1], ammo_r[0], small_r)))
        status_items = [
            (paths.APPLE, 3), (paths.BASS, 2), (paths.WOODEN_CRATE, 1),
            (paths.STONE_BLOCK, 0), (paths.COPPER_ORE, 5),
            (paths.TOMBSTONE_ITEM, 2),
        ]
        coin_items = [
            (paths.COPPER_COIN, 12), (paths.SILVER_COIN, 1),
            (paths.GOLD_COIN, 0), (paths.PLATINUM_COIN, 0),
        ]
        geom = inventory.compose_inventory(1.0, status_items,
                                           coin_items, [])
        sizes = {e["path"]: e["icon_size"] for e in geom["items"]}
        check_true("背包物品按原版 0.85 缩放 + 32px 上限绘制，空槽 / 堆叠 1 规则同原版",
                   len(geom["items"]) == 5
                   and sizes[paths.APPLE] == (20, 22)
                   and sizes[paths.BASS] == (27, 27)
                   and sizes[paths.WOODEN_CRATE] == (27, 27)
                   and sizes[paths.COPPER_ORE] == (14, 14)
                   and sizes[paths.TOMBSTONE_ITEM] == (22, 26)
                   and len(geom["coin_items"]) == 2
                   and geom["coin_items"][0]["count"] == 12
                   and geom["coin_items"][1]["count"] == 1,
                   str(sizes))
        check_true("背包文字用原版素材规则：物品栏/钱币/弹药 + 快捷栏 1..0 + 仅堆叠>1 出数字",
                   all(t in geom["texts"] for t in
                       ("物品栏", "钱币", "弹药", "1", "2", "3", "4", "5",
                        "6", "7", "8", "9", "0", "12"))
                   and geom["texts"].count("1") == 1
                   and not any(w in " ".join(geom["texts"])
                               for w in ("金币", "苹果", "鱼", "石块", "铜矿",
                                         "墓碑", "木匣", "枚", "个", "条", "块")),
                   str(geom["texts"]))
        bg_img = geom["image"]
        check_true("首行用 Inventory_Back9、其余行/钱币列用 Inventory_Back 原版槽底（按 Main.inventoryBack 220 乘色、Alpha 220）",
                   bg_img.getpixel((470, 42)) == (54, 70, 130, 220)
                   and bg_img.getpixel((42, 89)) == (54, 56, 130, 220)
                   and bg_img.getpixel((512, 187)) == (54, 56, 130, 220)
                   and bg_img.getpixel((20, 20))[3] == 0,
                   "%s / %s / %s" % (bg_img.getpixel((470, 42)),
                                     bg_img.getpixel((42, 89)),
                                     bg_img.getpixel((512, 187))))
        check_true("背包窗口是完整原版宽高 800×612（含装备三列/血魔）+ 底部统一 60×28 关闭按钮",
                   (geom["W"], geom["H"]) == (800, 612)
                   and inventory.BTN_W == 60 and inventory.BTN_H == 28,
                   "%dx%d" % (geom["W"], geom["H"]))
        eq = inventory.equip_slot_rects(1.0)
        ticks = inventory.equip_tick_rects(1.0)
        drect = inventory.defense_rect(1.0)
        check_true("装备/社交/染料三列按原版 8 行（3 护甲+5 配饰）与 47px 列距布局",
                   all(len(eq[k]) == 8 for k in ("equip", "vanity", "dye"))
                   and eq["equip"][0] == (708, 174, 44, 44)
                   and eq["equip"][3] == (708, 320, 44, 44)
                   and eq["equip"][-1] == (708, 511, 44, 44)
                   and eq["vanity"][0] == (661, 174, 44, 44)
                   and eq["dye"][0] == (614, 174, 44, 44)
                   and len(ticks) == 5 and ticks[0] == (742, 318, 16, 12)
                   and drect == (590, 533.0, 44, 41),
                   str((eq["equip"][0], eq["equip"][-1], eq["vanity"][0],
                        eq["dye"][0], ticks[:1], drect)))
        v = geom["vitals"]
        check_true("原版 HUD 红心 5 颗（每颗 20 血）+ 魔力星 1 颗（20 魔）+ 防御 3",
                   len(v["hearts"]) == 5 and v["full_hearts"] == 5
                   and v["hearts"][0] == (654, 20, 22, 22)
                   and v["hearts"][-1] == (758, 20, 22, 22)
                   and len(v["stars"]) == 1 and v["full_stars"] == 1
                   and v["stars"][0] == (758, 74, 22, 24)
                   and v["defense"] == 3 and v["hp"] == 100
                   and v["max_hp"] == 100 and v["mana"] == 20
                   and v["max_mana"] == 20
                   and "生命 100/100" in geom["texts"]
                   and "魔力 20/20" in geom["texts"],
                   str((v, geom["texts"][-6:])))
        g_dmg = inventory.compose_inventory(
            1.0, vitals={"hp": 67, "max_hp": 100, "mana": 10,
                         "max_mana": 20, "defense": 5})
        check_true("残血/残魔按底部裁切绘制，数值跟着当前状态变化",
                   g_dmg["vitals"]["full_hearts"] == 3
                   and abs(g_dmg["vitals"]["heart_part"] - 0.35) < 1e-6
                   and g_dmg["vitals"]["full_stars"] == 0
                   and abs(g_dmg["vitals"]["star_part"] - 0.5) < 1e-6
                   and g_dmg["vitals"]["defense"] == 5
                   and "生命 67/100" in g_dmg["texts"]
                   and "魔力 10/20" in g_dmg["texts"],
                   str(g_dmg["vitals"]))
        check_true("背包所需原版字体与新增装备/防御/血魔贴图均存在且能加载",
                   os.path.exists(paths.FONT_ITEM_STACK)
                   and os.path.exists(paths.FONT_MOUSE_TEXT)
                   and all(os.path.exists(inventory.theme_path(n)) for n in (
                       "equipment_icons.png", "inventory_tick_on.png",
                       "inventory_defense.png", "hud_heart.png", "hud_mana.png"))
                   and all(inventory._load_item_icon(path, inventory.INVENTORY_SCALE, 1.0)
                           is not None for path, _n in status_items))

        d = actions.show_status(p)
        pump(p, 0.08)
        check_true("状态弹窗是原版背包风格窗口且老板键隐藏态下不显示",
                   d is not None and bool(d.winfo_exists())
                   and d.state() == "withdrawn")
        st_texts = list(getattr(d, "_inventory_texts", []) or [])
        canvas_items = []
        canvas_size = (0, 0)
        if d is not None and d.winfo_exists():
            scv = d.winfo_children()[0]
            canvas_items = [(scv.type(i)) for i in scv.find_all()]
            canvas_size = (int(scv.cget("width")), int(scv.cget("height")))
        ui = max(1.0, float(getattr(p, "ui", 1.0) or 1.0))
        check_true("状态背包全部文字用原版字体画进贴图，Canvas 只放一张合成图",
                   bool(st_texts)
                   and "物品栏" in st_texts and "钱币" in st_texts
                   and "弹药" in st_texts and "关闭" in st_texts
                   and any("饱食" in t for t in st_texts)
                   and any("天气" in t for t in st_texts)
                   and canvas_items == ["image"]
                   and canvas_size == (inventory.theme.sc(ui, 800),
                                       inventory.theme.sc(ui, 612))
                   and not any(w in " ".join(st_texts)
                               for w in ("金币", "苹果", "鱼", "石块", "铜矿",
                                         "墓碑", "木匣", "枚", "个", "条", "块")),
                   str((canvas_items, canvas_size, st_texts[:12])))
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