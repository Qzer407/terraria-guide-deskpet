# -*- coding: utf-8 -*-
"""可交互背包弹窗（老板键隐藏态）：原版拿起/拖到鼠标/放下、右键拿 1 个、垃圾桶、整理、快捷栏切换。"""
import sys
from types import SimpleNamespace

from harness import ROOT, check_true, finish, pet, pump, close

sys.path.insert(0, ROOT)

from deskpet.ui import actions, terraria_inventory as tinv  # noqa: E402
from deskpet.ui import terraria_theme as theme  # noqa: E402


def main():
    p = pet(hidden=True, boss=True)
    try:
        p.boss_api.set_hidden(True)
        p.inventory = tinv.inv_mod.Inventory()
        p.inventory.add("apple", 3)
        p.inventory.add("stone", 5)
        p.inventory.add("copper_coin", 70)
        win = actions.show_status(p)
        pump(p, 0.08)
        st = win._inventory_state
        api = win._inventory_api
        canvas = win.winfo_children()[0]
        ui = max(1.0, float(p.ui))
        rects = tinv.slot_rects(ui)
        coin_rects = tinv.coin_slot_rects(ui)
        btns = tinv.small_button_rects(ui)

        def center(r):
            return (r[0] + r[2] // 2, r[1] + r[3] // 2)

        def click_xy(x, y, shift=False):
            api["click"](SimpleNamespace(x=x, y=y, state=1 if shift else 0))

        def rect_of(ref):
            if ref[0] == "main":
                return rects[ref[1]]
            if ref[0] == "coin":
                return coin_rects[ref[1]]
            if ref[0] == "trash":
                return st["geom"]["trash_rect"]
            return st["geom"]["ammo_rects"][ref[1]]

        def click_slot(ref, shift=False):
            x, y = center(rect_of(ref))
            click_xy(x, y, shift=shift)

        def right_slot(ref):
            x, y = center(rect_of(ref))
            api["right_click"](SimpleNamespace(x=x, y=y, state=0))

        check_true("老板键隐藏态打开背包仍保持 withdrawn",
                   win.state() == "withdrawn" and bool(win.winfo_exists()))
        check_true("背包弹窗显示真实物品（苹果 3 / 石块 5）",
                   p.inventory.main[0] == {"id": "apple", "count": 3}
                   and p.inventory.main[1] == {"id": "stone", "count": 5}
                   and "3" in win._inventory_texts
                   and "5" in win._inventory_texts, str(win._inventory_texts))
        rx, ry, rw, rh = rects[0]
        base_img = st["display_img"]
        gold_px = 0
        for dx in range(rw):
            for yy in (ry + 1, ry + 2):
                try:
                    r_, g_, b_ = base_img.getpixel((rx + dx, yy))[:3]
                except Exception:
                    continue
                if r_ > 220 and g_ > 190 and b_ < 140:
                    gold_px += 1
        styles = st["geom"]["hotbar_styles"]
        check_true("原版主背包不画金色描边；快捷栏选中格改为白色 Alpha200 编号并上移 2px",
                   p.inventory.selected == 0
                   and canvas.type(canvas.find_all()[0]) == "image"
                   and gold_px == 0
                   and styles[0]["selected"] is True
                   and styles[0]["fill"] == (255, 255, 255, 200)
                   and styles[1]["fill"] == (220, 220, 220, 220)
                   and abs(styles[0]["pos"][1] - (ry + 2.0 * 0.85 * ui)) <= 1.0,
                   "%s styles=%s" % (gold_px, styles[:2]))
        # 槽位底图按原版 Main.inventoryBack=(220,220,220,220) 乘色（不是裸贴图 255）
        pcheck = base_img.getpixel((rx + rw // 2, ry + rh - 3))
        check_true("槽位底图按 Main.inventoryBack 220 乘色（RGB 变暗、Alpha 220）",
                   pcheck[3] == 220 and 40 <= pcheck[0] <= 60
                   and 50 <= pcheck[1] <= 80 and 120 <= pcheck[2] <= 145,
                   str(pcheck))

        # 原版 Item.GetHoverName：堆叠 >1 时显示「名称 (数量)」
        adx, ady = center(rects[0])
        api["motion"](SimpleNamespace(x=adx, y=ady, state=0))
        check_true("物品悬停显示原版格式「苹果 (3)」并使用带框 tooltip",
                   st["tip_text"] == "苹果 (3)" and st["tip_kind"] == "item")
        tip_x, tip_y = [int(v) for v in canvas.coords(st["tip_item"])]
        tip_patch = st["tip_patch"]
        base_tip_crop = st["base_rgb"].crop(
            (tip_x, tip_y, tip_x + tip_patch.width, tip_y + tip_patch.height))
        check_true("tooltip 补丁保留底图圆角外区域，不把背包 UI 挖成透明",
                   tip_patch.getpixel((0, 0)) == base_tip_crop.getpixel((0, 0))
                   and tip_patch.getpixel((tip_patch.width - 1,
                                           tip_patch.height - 1))
                   == base_tip_crop.getpixel((tip_patch.width - 1,
                                              tip_patch.height - 1)),
                   "xy=%s" % ((tip_x, tip_y),))

        # ---- 快捷栏 1/2/3 键切换（原版 main[0..9]）----
        prev_img = st["display_img"]
        api["key"](SimpleNamespace(char="2", keysym="2"))
        check_true("背包打开时按 2 切到快捷栏第 2 格（main[1]）",
                   p.inventory.selected == 1)
        check_true("切换后选中编号样式随原版移动到第 2 格并刷新底图",
                   st["geom"]["hotbar_styles"][1]["selected"] is True
                   and st["geom"]["hotbar_styles"][0]["selected"] is False
                   and st["display_img"] is not prev_img)
        api["key"](SimpleNamespace(char="3", keysym="3"))
        check_true("按 3 切到 main[2]", p.inventory.selected == 2)
        api["key"](SimpleNamespace(char="1", keysym="1"))
        check_true("按 1 切回 main[0]", p.inventory.selected == 0)

        # ---- 原版左键：整堆拿起到鼠标 / 拖到另一格交换 / 放下 ----
        click_slot(("main", 0))
        bx0, by0 = center(rects[0])
        check_true("左键点苹果：整堆拿起到鼠标（槽位清空、按原版 cursorScale 跟随光标绘制）",
                   p.inventory.held == {"id": "apple", "count": 3}
                   and p.inventory.main[0] is None
                   and st["held_photo"] is not None
                   and 0.98 <= float(st["held_scale"] or 0) <= 1.10
                   and list(canvas.coords(st["held_item"])) == [float(bx0), float(by0)],
                   "%s %s %s" % (st.get("held_scale"), canvas.coords(st["held_item"]) if st.get("held_item") else None, (bx0, by0)))
        # 叠加层不能直接压透明键色单独显示（会挖穿底下背包 UI），必须是底图局部 + 图标合成补丁
        hx = str(theme.BG_KEY).lstrip("#")
        key_rgb = tuple(int(hx[i:i + 2], 16) for i in (0, 2, 4))
        hpatch = st["held_patch"]
        base_rgb = st["base_rgb"]
        h_origin = [int(v) for v in canvas.coords(st["held_item"])]
        base_crop = base_rgb.crop((h_origin[0], h_origin[1],
                                   h_origin[0] + hpatch.width,
                                   h_origin[1] + hpatch.height))
        hb, bb = hpatch.tobytes(), base_crop.tobytes()
        changed_px = sum(1 for i in range(0, len(hb), 3)
                         if hb[i:i + 3] != bb[i:i + 3])
        check_true("手持物品叠加层与底图合成：空白处保留背包 UI、不露窗口透明键，图标可见",
                   hpatch.getpixel((0, 0)) == base_crop.getpixel((0, 0))
                   and hpatch.getpixel((hpatch.width - 1, 0))
                   == base_crop.getpixel((hpatch.width - 1, 0))
                   and base_crop.getpixel((0, 0)) != key_rgb
                   and changed_px > 20,
                   "origin=%s corner=%s/%s key=%s changed=%d" % (
                       h_origin, hpatch.getpixel((0, 0)),
                       base_crop.getpixel((0, 0)), key_rgb, changed_px))
        api["motion"](SimpleNamespace(x=bx0 + 40, y=by0 + 30, state=0))
        check_true("移动鼠标时物品仍被拿着（拖到鼠标效果）",
                   p.inventory.held == {"id": "apple", "count": 3}
                   and st["mouse"] == (bx0 + 40, by0 + 30)
                   and st["held_photo"] is not None)
        # 呼吸缩放周期内：PhotoImage 不重建、canvas 坐标始终停在鼠标处，不闪到左上角
        held_ph_before = st["held_photo"]
        seen_scales = {st["held_scale"]}
        coords_ok = True
        for _ in range(11):
            pump(p, 0.1)
            seen_scales.add(st["held_scale"])
            if tuple(canvas.coords(st["held_item"])) != (float(bx0 + 40),
                                                         float(by0 + 30)):
                coords_ok = False
        check_true("手持物品呼吸动画期间原地刷新，不重建图、不跳到左上角",
                   st["held_photo"] is held_ph_before
                   and coords_ok and len(seen_scales) >= 2
                   and st["held_item"] is not None
                   and st["held_scale"] in seen_scales,
                   "scales=%s coords=%s" % (
                       sorted(seen_scales), canvas.coords(st["held_item"])))
        click_slot(("main", 1))
        check_true("拿着苹果点石块：原版交换（石块到鼠标、苹果放进该格）",
                   p.inventory.main[1] == {"id": "apple", "count": 3}
                   and p.inventory.held == {"id": "stone", "count": 5}
                   and p.inventory.main[0] is None)
        click_slot(("main", 0))
        check_true("拿着石块点空槽：放下，鼠标清空",
                   p.inventory.main[0] == {"id": "stone", "count": 5}
                   and p.inventory.held is None)
        check_true("拖放后物品数量不变",
                   p.apples == 3 and p.stones == 5)

        # ---- 同类合并到上限 ----
        p.inventory.main[2] = {"id": "stone", "count": 9997}
        click_slot(("main", 0))
        click_slot(("main", 2))
        check_true("同类合并到堆叠上限 9999，剩余留在鼠标",
                   p.inventory.main[2] == {"id": "stone", "count": 9999}
                   and p.inventory.held == {"id": "stone", "count": 3})
        click_slot(("main", 0))
        check_true("剩余 3 个放回空槽",
                   p.inventory.main[0] == {"id": "stone", "count": 3}
                   and p.inventory.held is None)
        p.inventory.main[2] = None
        p.inventory.main[0] = {"id": "stone", "count": 5}
        p.inventory._changed()
        pump(p, 0.02)

        # ---- 原版右键：每次从槽位拿 1 个到鼠标 ----
        right_slot(("main", 0))
        check_true("右键石块：拿 1 个到鼠标，槽剩 4",
                   p.inventory.held == {"id": "stone", "count": 1}
                   and p.inventory.main[0] == {"id": "stone", "count": 4})
        right_slot(("main", 0))
        check_true("再右键：鼠标同类叠到 2，槽剩 3",
                   p.inventory.held == {"id": "stone", "count": 2}
                   and p.inventory.main[0] == {"id": "stone", "count": 3})
        click_slot(("main", 0))
        check_true("拿着的同类左键点回原槽：合并回 5",
                   p.inventory.main[0] == {"id": "stone", "count": 5}
                   and p.inventory.held is None)

        # ---- 钱币槽拒绝不对应面额 ----
        click_slot(("main", 0))
        click_slot(("coin", 1))  # 银币槽是空的，石块不能放
        check_true("钱币槽拒绝非对应面额，鼠标物品不丢并给出提示",
                   p.inventory.held == {"id": "stone", "count": 5}
                   and "不能放" in st["notice"], st["notice"])
        click_slot(("main", 0))
        check_true("点回主背包槽放回石块", p.inventory.held is None
                   and p.inventory.main[0] == {"id": "stone", "count": 5})

        # ---- Shift+左键（空手）进垃圾桶；左键垃圾桶拿起；右键垃圾桶无效 ----
        click_slot(("main", 0), shift=True)
        check_true("Shift+左键把物品放进垃圾桶（空手快速丢弃）",
                   p.inventory.trash and p.inventory.trash["id"] == "stone"
                   and p.inventory.main[0] is None)
        right_slot(("trash", 0))
        check_true("原版右键对垃圾桶无效",
                   p.inventory.trash and p.inventory.trash["id"] == "stone"
                   and p.inventory.held is None)
        click_slot(("trash", 0))
        check_true("左键垃圾桶拿起物品", p.inventory.held == {"id": "stone", "count": 5}
                   and p.inventory.trash is None)
        click_slot(("main", 0))
        check_true("再把垃圾桶物品放回主背包", p.inventory.main[0]["id"] == "stone"
                   and p.inventory.held is None)

        # ---- 悬停提示（雀杖不再写「双击使用」）----
        p.inventory.main[2] = {"id": "finch_staff", "count": 1}
        p.inventory._changed()
        pump(p, 0.02)
        bx, by = center(rects[2])
        api["motion"](SimpleNamespace(x=bx, y=by, state=0))
        check_true("悬停雀杖只显示原版物品名「雀杖」",
                   st["hover_ref"] == ("main", 2)
                   and st["tip_photo"] is not None
                   and st["tip_text"] == "雀杖"
                   and st["tip_kind"] == "item"
                   and "双击" not in "".join(
                       getattr(t, "text", "") or "" for t in []))
        # 悬停按钮：原版切到第 2 帧贴图（不再画程序化矩形描边），提示为无框单行
        qx, qy = center(btns["quickstack"])
        api["motion"](SimpleNamespace(x=qx, y=qy, state=0))
        check_true("悬停快速堆叠按钮切到原版悬停帧贴图（非矩形描边）",
                   st["hover_btn"] == "quickstack"
                   and st["btn_hover_photo"] is not None
                   and st["hover_rect_item"] is not None
                   and canvas.type(st["hover_rect_item"]) == "image"
                   and st["tip_text"] == "快速堆叠到附近宝箱"
                   and st["tip_kind"] == "plain"
                   and not any(canvas.type(i) == "rectangle"
                               for i in canvas.find_all()))
        # 提示框外观：槽位物品=原版深蓝九宫格底框；按钮=无底框单行
        item_tip = tinv._make_tooltip("苹果 (3)", ui, boxed=True)
        plain_tip = tinv._make_tooltip("整理背包", ui, boxed=False)
        interior = item_tip.getpixel((theme.sc(ui, 8),
                                      int(item_tip.height * 0.6)))
        check_true("原版 tooltip 样式：物品带深蓝圆角底框（Color(23,25,81)*0.925f），按钮提示无底框",
                   item_tip.getpixel((0, 0)) == (0, 0, 0, 0)
                   and interior == (21, 23, 74, 235)
                   and plain_tip.getpixel((plain_tip.width - 1,
                                           plain_tip.height - 1))[3] == 0,
                   str(interior))
        p.inventory.main[2] = None
        p.inventory._changed()
        pump(p, 0.02)

        # ---- 快速堆叠 no-op（没有附近箱子/存钱罐）----
        p.inventory.main[1] = {"id": "apple", "count": 4}
        p.inventory.main[20] = {"id": "apple", "count": 9999}
        qx, qy = center(btns["quickstack"])
        click_xy(qx, qy)
        check_true("快速堆叠按钮：没有附近箱子时不改背包并给出原版语义提示",
                   p.inventory.main[1] == {"id": "apple", "count": 4}
                   and p.inventory.main[20] == {"id": "apple", "count": 9999}
                   and p.inventory.count_main("apple") == 10003
                   and "附近没有" in st["notice"], st["notice"])

        # ---- 整理：保留快捷栏 0..9，只排 10..49 ----
        p.inventory.main = [None] * 50
        p.inventory.main[0] = {"id": "stone", "count": 5}
        p.inventory.main[10] = {"id": "stone", "count": 3}
        p.inventory.main[30] = {"id": "apple", "count": 2}
        sx, sy = center(btns["sort"])
        click_xy(sx, sy)
        check_true("整理按钮保留快捷栏，10..49 食物排材料前并压缩空槽",
                   p.inventory.main[0] == {"id": "stone", "count": 5}
                   and p.inventory.main[10] == {"id": "apple", "count": 2}
                   and p.inventory.main[11] == {"id": "stone", "count": 3}
                   and p.inventory.main[12] is None
                   and st["notice"] == "已整理", str(p.inventory.main[:12]))

        check_true("表情/图鉴按钮保留原版 30×30 坐标（按 DPI 缩放）",
                   btns["emotes"][2:] == (theme.sc(ui, 30), theme.sc(ui, 30))
                   and btns["bestiary"][2:] == (theme.sc(ui, 30), theme.sc(ui, 30)))

        # ---- 交互回归：左键松开触发、右键按住连拿、离开窗口清提示 ----
        check_true("Canvas 左键按下只做聚焦记录、松开才触发点击，双击绑定已移除，右键按下/松开已绑定",
                   "on_focus_press" in canvas.bind("<Button-1>")
                   and "on_left_release" in canvas.bind("<ButtonRelease-1>")
                   and not bool(canvas.bind("<Double-Button-1>"))
                   and "on_right_press" in canvas.bind("<ButtonPress-3>")
                   and "on_right_release" in canvas.bind("<ButtonRelease-3>")
                   and bool(canvas.bind("<KeyPress>")),
                   str([canvas.bind("<Button-1>"), canvas.bind("<ButtonRelease-1>")]))
        # 窗口外松开（没有在本窗口按下过左键）不能误拿物品
        p.inventory.main[10] = {"id": "stone", "count": 5}
        p.inventory._changed()
        pump(p, 0.02)
        tx, ty = center(rects[10])
        api["motion"](SimpleNamespace(x=tx, y=ty, state=0))
        check_true("悬停槽位时出现 tooltip",
                   st["tip_photo"] is not None and st["tip_text"].startswith("石块"))
        api["leave"](SimpleNamespace(x=0, y=0, state=0))
        check_true("鼠标离开窗口：tooltip/悬停图清空、坐标复位、不显示手持物",
                   st["inside"] is False and st["mouse"] == (-1, -1)
                   and st["tip_photo"] is None and st["hover_ref"] is None
                   and st["tip_text"] == "" and st["hover_btn"] is None)
        # 右键按住连拿（500ms 后每 100ms 拿 1 个），松开停止
        p.inventory.main[10] = {"id": "stone", "count": 8}
        p.inventory.held = None
        p.inventory._changed()
        pump(p, 0.02)
        tx, ty = center(rects[10])
        api["right_press"](SimpleNamespace(x=tx, y=ty, state=0))
        first = dict(p.inventory.held) if p.inventory.held else None
        pump(p, 0.68)
        held_mid = dict(p.inventory.held) if p.inventory.held else None
        api["right_release"](SimpleNamespace(x=tx, y=ty, state=0))
        after_release = dict(p.inventory.held) if p.inventory.held else None
        pump(p, 0.30)
        held_end = dict(p.inventory.held) if p.inventory.held else None
        check_true("右键按下立即拿 1 个，按住继续连拿，松开后停止",
                   first == {"id": "stone", "count": 1}
                   and held_mid is not None and held_mid["count"] >= 3
                   and p.inventory.main[10]["count"] == 8 - held_mid["count"]
                   and held_end == after_release and st["right_timer"] is None,
                   "%s -> %s -> %s" % (first, held_mid, held_end))
        # 把连拿的石块放回并清干净，避免影响后续断言
        click_slot(("main", 10))
        p.inventory.main[10] = None
        p.inventory._changed()
        pump(p, 0.02)

        # ---- 关闭时：手里拿着的物品放回背包 + 清空垃圾桶并写档 ----
        p.inventory.main[1] = {"id": "stone", "count": 5}
        p.inventory._changed()
        pump(p, 0.02)
        click_slot(("main", 1))
        p.inventory.move_to_trash(("main", 0))  # 再把石块（快捷栏 0）扔进垃圾桶
        p.inventory._changed()
        pump(p, 0.02)
        check_true("关闭前鼠标拿着石块且垃圾桶里有物品",
                   p.inventory.held == {"id": "stone", "count": 5}
                   and p.inventory.trash is not None)
        cx, cy = center(st["btn_rect"])
        click_xy(cx, cy)
        pump(p, 0.08)
        check_true("点关闭按钮销毁窗口、清空垃圾桶、鼠标物品放回背包",
                   st["closed"] and not bool(win.winfo_exists())
                   and p.inventory.trash is None
                   and p.inventory.held is None
                   and p.inventory.count_main("stone") == 8)
        check_true("关闭后背包变化已写档",
                   bool(getattr(p, "last_save", None)))
    finally:
        close(p)


main()
sys.exit(finish())