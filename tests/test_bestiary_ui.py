# -*- coding: utf-8 -*-
"""原版风格怪物图鉴面板（UIBestiaryTest 布局）+ 背包入口。"""
import sys
from types import SimpleNamespace

from harness import ROOT, check_true, close, finish, pet, pump

sys.path.insert(0, ROOT)

from deskpet import bestiary as bestiary_mod  # noqa: E402
from deskpet.ui import terraria_bestiary as tb  # noqa: E402
from deskpet.ui import terraria_inventory as tinv  # noqa: E402
from deskpet.ui import actions  # noqa: E402


def main():
    p = pet(hidden=True, boss=True)
    try:
        p.boss_api.set_hidden(True)
        p.bestiary = bestiary_mod.Bestiary({"slime": 12, "zombie": 3, "bunny": 50})
        pan = tb.show_bestiary(p)
        pump(p, 0.06)
        check_true("老板键隐藏态打开图鉴保持 withdrawn",
                   pan.win.state() == "withdrawn" and bool(pan.win.winfo_exists()))
        check_true("窗口 800×610，主面板高 520",
                   (pan.W, pan.H, pan.panel_h) == (800, 610, 520),
                   "%s %s %s" % (pan.W, pan.H, pan.panel_h))
        check_true("原版布局常量：详情页宽 230 / 格子 72 / 返回 285×50",
                   tb.INFO_W == 230 and tb.CELL == 72
                   and (tb.BACK_W, tb.BACK_H) == (285, 50)
                   and tb.GRID_X == 9 and tb.INFO_X == 561,
                   "GRID_W=%s INFO_X=%s" % (tb.GRID_W, tb.INFO_X))
        cols = pan._grid_cols()
        rects = pan._entry_rects()
        check_true("网格按 width/72 计算列数并容纳 5 个条目",
                   cols == 7 and len(rects) == 5
                   and [k for k, _ in rects]
                   == ["slime", "zombie", "bunny", "lost_girl", "nymph"],
                   "cols=%d keys=%s" % (cols, [k for k, _ in rects]))
        x0, y0, x1, y1 = rects[0][1]
        check_true("条目格 72×72", (x1 - x0, y1 - y0) == (72, 72))
        check_true("5 个条目占满第一行前 5 格（原版网格排布）",
                   all(rect[1] == y0 for _, rect in rects)
                   and [rect[0] for _, rect in rects]
                   == [9 + 72 * i for i in range(5)])

        # 点击切换选中条目
        pan._on_click(SimpleNamespace(x=rects[2][1][0] + 10,
                                      y=rects[2][1][1] + 10))
        check_true("点击条目切换选中", pan.selected == "bunny")
        pan.select("lost_girl")
        check_true("select 只接受目录内条目", pan.selected == "lost_girl")
        pan.select("not_a_monster")
        check_true("未知条目不会改选中", pan.selected == "lost_girl")

        # 解锁分级照原版 0/1/10/25/50
        st = {(k, p.bestiary.unlock_state(k)) for k in tb.KEYS}
        check_true("图鉴解锁等级按原版阈值（12→2 / 3→1 / 50→4 / 0→0）",
                   p.bestiary.unlock_state("slime") == 2
                   and p.bestiary.unlock_state("zombie") == 1
                   and p.bestiary.unlock_state("bunny") == 4
                   and p.bestiary.unlock_state("lost_girl") == 0
                   and p.bestiary.unlock_state("nymph") == 0, str(sorted(st)))
        check_true("面板引用 5 个原版标签",
                   pan.win._bestiary_texts[-5:] == [bestiary_mod.LABELS[k]
                                                   for k in tb.KEYS])

        # hover / 离开
        pan._on_motion(SimpleNamespace(x=rects[1][1][0] + 5,
                                       y=rects[1][1][1] + 5))
        check_true("悬停条目高亮", pan.hover_key == "zombie")
        pan._on_leave(None)
        check_true("移出清空悬停", pan.hover_key is None)

        # 返回按钮关闭
        bx0, by0, bx1, by1 = pan._back_rect()
        pan._on_click(SimpleNamespace(x=(bx0 + bx1) // 2,
                                      y=(by0 + by1) // 2))
        pump(p, 0.04)
        check_true("返回按钮关闭图鉴面板", pan.closed)

        # 背包图鉴按钮 → 关闭背包并打开图鉴
        p.inventory = tinv.inv_mod.Inventory()
        win = actions.show_status(p)
        pump(p, 0.08)
        api = win._inventory_api
        rects_btn = tinv.small_button_rects(max(1.0, float(p.ui)))
        r = rects_btn["bestiary"]  # (x, y, w, h)
        api["click"](SimpleNamespace(x=r[0] + r[2] // 2,
                                     y=r[1] + r[3] // 2, state=0))
        pump(p, 0.12)
        opened = [w for w in p.root.winfo_children()
                  if hasattr(w, "_bestiary_panel")]
        check_true("背包图鉴按钮关闭背包并打开原版风格图鉴",
                   bool(opened) and not win.winfo_exists(),
                   "opened=%d" % len(opened))
        for w in opened:
            w._bestiary_panel.close()
    finally:
        close(p)
    return finish()


if __name__ == "__main__":
    raise SystemExit(main())