# -*- coding: utf-8 -*-
"""原版表情菜单（UIEmotesMenu）与头顶表情气泡（EmoteBubble）。"""
import os
import sys
from types import SimpleNamespace

from harness import ROOT, check, check_true, close, finish, pet, pump

sys.path.insert(0, ROOT)

from deskpet import fx, paths, timebase  # noqa: E402
from deskpet.ui import emote_catalog as cat  # noqa: E402
from deskpet.ui import terraria_emotes as te  # noqa: E402
from deskpet.ui import terraria_inventory as tinv  # noqa: E402
from deskpet.ui import actions  # noqa: E402


def main():
    # ---- 1) 原版素材目录：151 个表情、7 个分组、GIF 与图标一一对应 ----
    counts = [len(items) for _k, _t, items in cat.GROUPS]
    check_true("151 个表情 / 7 组且数量与原版一致",
               cat.EMOTE_COUNT == 151 and counts == [29, 6, 23, 23, 30, 14, 26],
               "counts=%s" % counts)
    ids = [eid for _c, _t, items in cat.GROUPS for eid, _n in items]
    check_true("表情 ID 0..150 唯一无缺", sorted(ids) == list(range(151)))
    missing = []
    for eid in ids:
        for fn in (cat.icon_filename(eid), cat.gif_filename(eid)):
            if not os.path.isfile(os.path.join(paths.UI_DIR, "emotes", fn)):
                missing.append(fn)
    check_true("302 个原版素材（151 GIF + 151 图标）全部存在",
               not missing, "missing=%s" % missing[:5])

    p = pet(hidden=True, boss=True)
    try:
        p.boss_api.set_hidden(True)
        # ---- 2) 原版窗口尺寸 / 列数 / 滚动范围 ----
        pan = te.show_emotes(p)
        pump(p, 0.06)
        check_true("老板键隐藏态打开表情菜单保持 withdrawn",
                   pan.win.state() == "withdrawn" and bool(pan.win.winfo_exists()))
        check_true("窗口尺寸 590×760（原版宽 590 + 面板 700 + 返回 50）",
                   (pan.W, pan.H) == (590, 760), "%dx%d" % (pan.W, pan.H))
        check_true("面板标题 7 组中文名 + 返回",
                   pan.win._emote_texts == ["通用", "石头、剪刀、布！", "物品",
                                            "自然与天气", "城镇",
                                            "小动物与怪物", "危险", "返回"],
                   str(pan.win._emote_texts))
        _h, hits = te.layout(pan.ui)
        check_true("151 个表情命中格全部布局（14 列，36px 步距）",
                   len(hits) == 151
                   and hits[1][0] - hits[0][0] == te.CELL
                   and hits[14][1] - hits[0][1] == te.CELL
                   and hits[1][1] == hits[0][1],
                   "first=%s second=%s 15th=%s" % (hits[0], hits[1], hits[14]))
        check_true("内容高于列表，存在滚动范围",
                   pan.max_scroll > 100 and pan.scroll == 0.0,
                   "max_scroll=%.1f" % pan.max_scroll)
        pan.scroll_by(9999)
        check_true("滚动到底被夹在 max_scroll", abs(pan.scroll - pan.max_scroll) < 1e-6)
        pan.scroll_by(-9999)
        check_true("滚动到顶夹回 0", pan.scroll == 0.0)

        # ---- 3) 悬停命中 / 非命中 ----
        x0, y0, x1, y1, eid0 = hits[0]
        check_true("悬停到表情格能命中",
                   pan._hit_emote(x0 + 4, y0 + 4) == eid0)
        check_true("列表外/非表情区域不命中",
                   pan._hit_emote(pan.W // 2, 20) is None)
        pan._on_motion(SimpleNamespace(x=x0 + 4, y=y0 + 4))
        check_true("hover_id 跟随鼠标", pan.hover_id == eid0)
        pan._on_leave(None)
        check_true("移出后 hover_id 清空", pan.hover_id is None)

        # ---- 4) 选中：关闭窗口 + 头顶气泡 6 秒（360 tick） ----
        target = 12
        pan.choose(target)
        pump(p, 0.05)
        check_true("点击表情后表情菜单关闭", pan.closed)
        st = getattr(p, "emote_bubble_state", None)
        check_true("头顶生成原版表情气泡（EmoteBubble 状态）",
                   st is not None and st["eid"] == target
                   and p.canvas.type(st["item"]) == "image",
                   str(st and {k: st[k] for k in ("eid", "item")}))
        life = (st["until"] - timebase.now()) if st else 0.0
        check_true("气泡寿命 360 tick = 6 秒", 5.7 <= life <= 6.05,
                   "life=%.3f" % life)
        coords = p.canvas.coords(st["item"])
        expect_y = p._win_size()[1] - p.art_size() + 3.0 * p.k
        check_true("气泡锚点在玩家头顶（底边中点）",
                   abs(coords[0] - p._win_size()[0] / 2.0) < 0.6
                   and abs(coords[1] - expect_y) < 0.6,
                   "coords=%s expect_y=%.1f" % (coords, expect_y))
        check_true("气泡使用原版 GIF 两帧 + 原版气泡边框",
                   len(st.get("photos", [])) == 2 and st.get("frame_idx") == 0,
                   "photos=%d" % len(st.get("photos", [])))
        st["frame_idx"] = 0
        st["start"] = timebase.now() - 0.2   # > 1 个 8-tick 帧周期 → 切到第 1 帧
        fx.step(p, 0.016)
        check_true("气泡每 8 tick（0.133s）切帧（原版 EmoteBubble.Update）",
                   st["frame_idx"] == 1, "idx=%s" % st["frame_idx"])

        # 重复发表情替换旧气泡
        old_item = st["item"]
        fx.emote_bubble(p, 3)
        st2 = getattr(p, "emote_bubble_state", None)
        check_true("重复发表情替换旧气泡",
                   st2 is not None and st2["item"] != old_item
                   and st2["eid"] == 3)

        # fx.step 到期自动清理
        st2["until"] = timebase.now() - 0.01
        fx.step(p, 0.016)
        check_true("到期后 fx.step 清理气泡并释放状态",
                   getattr(p, "emote_bubble_state", None) is None)

        # 再次打开通过 API 点击返回按钮关闭
        pan2 = te.show_emotes(p)
        pump(p, 0.04)
        bx0, by0, bx1, by1 = pan2._back_rect()
        pan2._on_click(SimpleNamespace(x=(bx0 + bx1) // 2,
                                       y=(by0 + by1) // 2))
        pump(p, 0.03)
        check_true("返回按钮关闭表情菜单", pan2.closed)

        # ---- 5) 背包表情按钮 → 关闭背包并打开表情菜单 ----
        p.inventory = tinv.inv_mod.Inventory()
        win = actions.show_status(p)
        pump(p, 0.08)
        api = win._inventory_api
        rects = tinv.small_button_rects(max(1.0, float(p.ui)))
        r = rects["emotes"]  # (x, y, w, h)
        api["click"](SimpleNamespace(x=r[0] + r[2] // 2,
                                     y=r[1] + r[3] // 2, state=0))
        pump(p, 0.12)
        opened = [w for w in p.root.winfo_children()
                  if hasattr(w, "_emote_panel")]
        check_true("背包表情按钮关闭背包并打开原版表情菜单",
                   bool(opened) and not win.winfo_exists(),
                   "opened=%d" % len(opened))
        for w in opened:
            w._emote_panel.close()
    finally:
        close(p)
    return finish()


if __name__ == "__main__":
    raise SystemExit(main())