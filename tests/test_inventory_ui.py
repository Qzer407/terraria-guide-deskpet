# -*- coding: utf-8 -*-
"""可交互背包弹窗（老板键隐藏态）：交换 / 垃圾桶 / 整理 / 快速堆叠 / 悬停 / 关闭。"""
import sys
from types import SimpleNamespace

from harness import ROOT, check_true, finish, pet, pump, close

sys.path.insert(0, ROOT)

from deskpet.ui import actions, terraria_inventory as tinv  # noqa: E402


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

        def click_slot(ref):
            if ref[0] == "main":
                r = rects[ref[1]]
            elif ref[0] == "coin":
                r = coin_rects[ref[1]]
            elif ref[0] == "trash":
                r = win._inventory_state["geom"]["trash_rect"]
            else:
                r = win._inventory_state["geom"]["ammo_rects"][ref[1]]
            x, y = center(r)
            click_xy(x, y)

        check_true("老板键隐藏态打开背包仍保持 withdrawn",
                   win.state() == "withdrawn" and bool(win.winfo_exists()))
        check_true("背包弹窗显示真实物品（苹果 3 / 石块 5）",
                   p.inventory.main[0] == {"id": "apple", "count": 3}
                   and p.inventory.main[1] == {"id": "stone", "count": 5}
                   and "3" in win._inventory_texts
                   and "5" in win._inventory_texts, str(win._inventory_texts))

        # 左键选中 → 再点另一格交换
        click_slot(("main", 0))
        check_true("左键点有物品的槽位进入选中态",
                   st["selected"] == ("main", 0)
                   and any(canvas.type(i) == "rectangle"
                           for i in canvas.find_all()))
        click_slot(("main", 1))
        check_true("再点另一格交换物品",
                   p.inventory.main[0]["id"] == "stone"
                   and p.inventory.main[1]["id"] == "apple"
                   and st["selected"] is None)
        check_true("交换后槽位数字文本同步刷新（苹果 3 移到第 2 格）",
                   p.apples == 3 and p.stones == 5)

        # 点空格取消选中 / 无效交换
        click_slot(("main", 5))
        check_true("点空格不选中", st["selected"] is None)
        click_slot(("main", 0))
        click_slot(("coin", 1))  # 银币槽是空的，石块->银币槽应被拒
        check_true("钱币槽拒绝非对应面额，并给出提示",
                   st["selected"] == ("main", 0)
                   and "不能放" in st["notice"], st["notice"])
        click_slot(("main", 0))

        # Shift+左键进垃圾桶
        click_slot(("main", 0))
        x, y = center(rects[0])
        click_xy(x, y, shift=True)
        check_true("Shift+左键把物品放进垃圾桶",
                   p.inventory.trash and p.inventory.trash["id"] == "stone"
                   and p.inventory.main[0] is None)
        # 左键点垃圾桶选中 -> 点空格换回
        click_slot(("trash", 0))
        click_slot(("main", 0))
        check_true("垃圾桶物品可左键选中再放回主背包",
                   p.inventory.main[0]["id"] == "stone"
                   and p.inventory.trash is None)

        # 右键直接进垃圾桶
        click_slot(("main", 1))
        x, y = center(rects[1])
        api["right_click"](SimpleNamespace(x=x, y=y, state=0))
        check_true("右键把苹果放进垃圾桶",
                   p.inventory.trash and p.inventory.trash["id"] == "apple"
                   and p.inventory.main[1] is None)
        # 再右键把垃圾桶换回
        x, y = center(rects[1])
        api["right_click"](SimpleNamespace(x=x, y=y, state=0))
        check_true("空格右键把垃圾桶物品换回原槽",
                   p.inventory.main[1]["id"] == "apple"
                   and p.inventory.trash is None)

        # 悬停物品显示名称气泡（Canvas 多一张 tooltip 图）
        bx, by = center(rects[0])
        api["motion"](SimpleNamespace(x=bx, y=by, state=0))
        check_true("悬停物品槽显示名称气泡",
                   st["hover_ref"] == ("main", 0)
                   and st["tip_photo"] is not None
                   and canvas.type(canvas.find_all()[-1]) == "image")
        # 悬停按钮高亮
        qx, qy = center(btns["quickstack"])
        api["motion"](SimpleNamespace(x=qx, y=qy, state=0))
        check_true("悬停整理类按钮有高亮描边",
                   st["hover_btn"] == "quickstack"
                   and any(canvas.type(i) == "rectangle"
                           for i in canvas.find_all()))

        # 快速堆叠：原版需要附近箱子/存钱罐；桌宠没有，应为 no-op 并提示
        p.inventory.main[1] = {"id": "apple", "count": 4}
        p.inventory.main[20] = {"id": "apple", "count": 9999}
        qx, qy = center(btns["quickstack"])
        click_xy(qx, qy)
        check_true("快速堆叠按钮：没有附近箱子时不改背包并给出原版语义提示",
                   p.inventory.main[1] == {"id": "apple", "count": 4}
                   and p.inventory.main[20] == {"id": "apple", "count": 9999}
                   and p.inventory.count_main("apple") == 10003
                   and "附近没有" in st["notice"], st["notice"])

        # 整理：保留快捷栏 0..9（main[0] 石块 5 不动），只排 10..49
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

        # 表情/图鉴按钮点击会关闭背包并打开原版面板（详见 test_emotes / test_bestiary_ui）；
        # 这里只确认两个按钮仍在原版坐标且尺寸 30×30
        check_true("表情/图鉴按钮保留原版 30×30 坐标",
                   btns["emotes"][2:] == (30, 30)
                   and btns["bestiary"][2:] == (30, 30))

        # 关闭清空垃圾桶并存档
        p.inventory.move_to_trash(("main", 0))  # 把苹果扔进垃圾桶
        p.inventory._changed()
        check_true("关闭前垃圾桶里有物品", p.inventory.trash is not None)
        cx, cy = center(st["btn_rect"])
        click_xy(cx, cy)
        pump(p, 0.08)
        check_true("点关闭按钮销毁窗口并清空垃圾桶",
                   st["closed"] and not bool(win.winfo_exists())
                   and p.inventory.trash is None)
        check_true("关闭后背包变化已写档",
                   bool(getattr(p, "last_save", None)))
    finally:
        close(p)


main()
sys.exit(finish())