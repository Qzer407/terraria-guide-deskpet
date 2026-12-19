# -*- coding: utf-8 -*-
"""原版风格怪物图鉴面板（UIBestiaryTest）：贴图 / 排序 / 筛选 / 搜索 / 详情页。"""
import sys
from types import SimpleNamespace

from harness import ROOT, check_true, close, finish, pet, pump

sys.path.insert(0, ROOT)

from deskpet import bestiary as bestiary_mod  # noqa: E402
from deskpet.ui import terraria_bestiary as tb  # noqa: E402
from deskpet.ui import terraria_inventory as tinv  # noqa: E402
from deskpet.ui import actions  # noqa: E402


def click_rect(pan, rect):
    pan._on_click(SimpleNamespace(x=(rect[0] + rect[2]) // 2,
                                  y=(rect[1] + rect[3]) // 2))


def motion_rect(pan, rect, dx=2, dy=2):
    pan._on_motion(SimpleNamespace(x=rect[0] + dx, y=rect[1] + dy))


def find_btn(btns, step_or_index):
    for idx, rect in btns:
        if idx == step_or_index:
            return rect
    raise AssertionError("button %r not found" % (step_or_index,))


def main():
    p = pet(hidden=True, boss=True)
    try:
        p.boss_api.set_hidden(True)
        p.bestiary = bestiary_mod.Bestiary(
            {"slime": 12, "zombie": 3, "bunny": 50, "lost_girl": 30})
        pan = tb.show_bestiary(p)
        pump(p, 0.06)
        check_true("老板键隐藏态打开图鉴保持 withdrawn",
                   pan.win.state() == "withdrawn" and bool(pan.win.winfo_exists()))
        check_true("窗口 800×610，主面板高 520",
                   (pan.W, pan.H, pan.panel_h)
                   == (pan.sc(800), pan.sc(610), pan.sc(520)),
                   "%s %s %s ui=%s" % (pan.W, pan.H, pan.panel_h, pan.ui))
        check_true("原版布局常量：详情页宽 230 / 格子 72 / 返回 285×50",
                   tb.INFO_W == 230 and tb.CELL == 72
                   and (tb.BACK_W, tb.BACK_H) == (285, 50)
                   and tb.GRID_X == 9 and tb.INFO_X == 561,
                   "GRID_W=%s INFO_X=%s" % (tb.GRID_W, tb.INFO_X))
        check_true("原版贴图素材齐全",
                   all(tb._base_tex(n).width > 1 for n in (
                       "slot_back.png", "slot_front.png", "slot_overlay.png",
                       "slot_selection.png", "portrait_front.png",
                       "stat_hp.png", "stat_attack.png", "stat_defense.png",
                       "stat_knockback.png", "stat_platinum.png",
                       "icon_rank_light.png", "icon_locked.png",
                       "icon_tags_shadow.png", "button_sorting.png",
                       "button_filtering.png", "button_search.png",
                       "searchcancel.png", "scrollbar.png", "scrollbarinner.png")))

        cols = pan._grid_cols()
        rects = pan._entry_rects()
        # 默认：ByUnlockState 降序 + BestiaryID 升序
        order0 = ["bunny", "lost_girl", "slime", "zombie", "nymph"]
        check_true("默认排序 = 解锁状态降序 + 图鉴 ID 升序",
                   cols == 7 and [k for k, _ in rects] == order0,
                   "cols=%d keys=%s" % (cols, [k for k, _ in rects]))
        x0, y0, x1, y1 = rects[0][1]
        check_true("条目格 72×72",
                   (x1 - x0, y1 - y0) == (pan.sc(tb.CELL), pan.sc(tb.CELL)))
        check_true("5 个条目占满第一行前 5 格（原版网格排布）",
                   all(rect[1] == y0 for _, rect in rects)
                   and [rect[0] for _, rect in rects]
                   == [pan.sc(tb.GRID_X) + i * pan.sc(tb.CELL) for i in range(5)],
                   str([rect[0] for _, rect in rects]))
        check_true("打开时默认不选中条目", pan.selected is None)

        # 点击选中条目 / hover
        click_rect(pan, rects[2][1])
        check_true("点击条目选中", pan.selected == rects[2][0],
                   "%s vs %s" % (pan.selected, rects[2][0]))
        pan.select("lost_girl")
        check_true("select 只接受目录内条目", pan.selected == "lost_girl")
        pan.select("not_a_monster")
        check_true("未知条目不会改选中", pan.selected == "lost_girl")

        # 选中项没有原版持续金框，只有 hover 才画 Slot_Selection
        pan.selected = "slime"
        pan.hover_key = None
        pan.redraw()
        img_a = pan._compose_image()
        slime_rect = next(r for k, r in pan._entry_rects() if k == "slime")
        pan.selected = "zombie"
        pan.redraw()
        img_b = pan._compose_image()
        crop_a = img_a.crop(slime_rect)
        crop_b = img_b.crop(slime_rect)
        check_true("选中条目无持续金框（与未选中像素一致）",
                   crop_a.tobytes() == crop_b.tobytes())
        pan.hover_key = "slime"
        pan.selected = "zombie"
        pan.redraw()
        crop_h = pan._compose_image().crop(slime_rect)
        check_true("悬停条目叠原版 Slot_Selection 金框",
                   crop_h.tobytes() != crop_a.tobytes())
        pan.hover_key = None

        # 悬停 / 离开 + tooltip
        rects = pan._entry_rects()
        motion_rect(pan, rects[1][1], 5, 5)
        check_true("悬停条目高亮", pan.hover_key == rects[1][0])
        check_true("已解锁条目 tooltip 显示中文名",
                   pan._tooltip == bestiary_mod.LABELS[rects[1][0]],
                   str(pan._tooltip))
        pan._on_leave(None)
        check_true("移出清空悬停", pan.hover_key is None)
        motion_rect(pan, rects[4][1], 5, 5)
        check_true("未解锁条目 tooltip 显示 ???", pan._tooltip == "???",
                   str(pan._tooltip))
        pan._on_leave(None)

        # 解锁分级照原版 0/1/10/25/50
        st = {(k, p.bestiary.unlock_state(k)) for k in tb.KEYS}
        check_true("图鉴解锁等级按原版阈值（12→2 / 3→1 / 50→4 / 30→3 / 0→0）",
                   p.bestiary.unlock_state("slime") == 2
                   and p.bestiary.unlock_state("zombie") == 1
                   and p.bestiary.unlock_state("bunny") == 4
                   and p.bestiary.unlock_state("lost_girl") == 3
                   and p.bestiary.unlock_state("nymph") == 0, str(sorted(st)))
        check_true("面板引用 5 个原版标签",
                   pan.win._bestiary_texts[-5:] == [bestiary_mod.LABELS[k]
                                                   for k in tb.KEYS])

        # ---------- 排序 ----------
        top = pan._top_rects()
        click_rect(pan, top["sort"])
        check_true("排序按钮打开下拉菜单", pan.sort_menu_open)
        s_panel, s_rows = pan._sort_menu_geom()
        check_true("排序下拉 126 宽、7 个可见项（隐藏 解锁/ID）",
                   abs((s_panel[2] - s_panel[0]) - 126 * pan.ui) <= 1.5
                   and len(s_rows) == 7
                   and [tb.SORT_STEPS[i][1] for i, _ in s_rows]
                   == ["怪物图鉴ID", "名称", "攻击", "防御", "钱币", "生命", "稀有度"],
                   str([tb.SORT_STEPS[i][1] for i, _ in s_rows]))
        attack_rect = find_btn(s_rows, 4)
        click_rect(pan, attack_rect)
        check_true("按攻击降序排序并清空选中",
                   pan.selected is None and pan.prioritized == 4
                   and [k for k, _ in pan._entry_rects()]
                   == ["nymph", "zombie", "lost_girl", "slime", "bunny"],
                   str([k for k, _ in pan._entry_rects()]))
        # 菜单打开时再次点击当前排序项恢复默认
        click_rect(pan, top["sort"])
        _panel, rows_attack = pan._sort_menu_geom()
        click_rect(pan, find_btn(rows_attack, 4))
        check_true("再点当前排序项回退默认排序（解锁优先）",
                   pan.prioritized == 0
                   and [k for k, _ in pan._entry_rects()] == order0)

        # ---------- 筛选 ----------
        click_rect(pan, top["filter"])
        check_true("筛选按钮打开筛选网格", pan.filter_menu_open)
        f_panel, f_btns = pan._filter_panel_geom()
        check_true("筛选面板 418 宽 / 8 个 32×32 按钮",
                   f_panel[2] - f_panel[0] == pan.sc(418) and len(f_btns) == 8
                   and all(r[2] - r[0] == pan.sc(32) and r[3] - r[1] == pan.sc(32)
                           for _i, r in f_btns))
        avail = {tb.FILTERS[i]["id"]: pan._filter_available(tb.FILTERS[i])
                 for i in range(len(tb.FILTERS))}
        check_true("筛选可用性：已解锁恒可用 / Boss 不可用 / 稀有可用",
                   avail["unlock"] and not avail["boss"] and avail["rare"]
                   and avail["surface"] and avail["underground"], str(avail))
        # 点不可用的 Boss 筛选无效果
        click_rect(pan, find_btn(f_btns, 1))
        check_true("不可用筛选器点击无效",
                   pan.active_filters == set() and pan.filter_menu_open)
        # 选地表
        click_rect(pan, find_btn(f_btns, 3))   # surface
        check_true("筛选地表 → 仅 slime/zombie/bunny 且清空选中",
                   pan.selected is None and pan.active_filters == {"surface"}
                   and [k for k, _ in pan._entry_rects()]
                   == ["bunny", "slime", "zombie"]
                   and pan._filter_display_name() == "筛选器（1个）",
                   str([k for k, _ in pan._entry_rects()]))
        # 多选 OR：加 underground → nymph(未解锁但符合地下标签) 也进来
        click_rect(pan, find_btn(f_btns, 6))   # underground
        check_true("多筛选器为 OR（地表 + 地下，含未解锁条目）",
                   [k for k, _ in pan._entry_rects()] == order0,
                   str([k for k, _ in pan._entry_rects()]))
        # 取消地表，只留地下 → lost_girl + nymph
        click_rect(pan, find_btn(f_btns, 3))
        check_true("仅地下筛选 → lost_girl + nymph",
                   pan.active_filters == {"underground"}
                   and [k for k, _ in pan._entry_rects()]
                   == ["lost_girl", "nymph"],
                   str([k for k, _ in pan._entry_rects()]))
        # 取消地下，只留 unlock → 锁定条目被过滤
        click_rect(pan, find_btn(f_btns, 6))
        click_rect(pan, find_btn(f_btns, 0))
        check_true("仅已解锁筛选 → 4 条",
                   pan.active_filters == {"unlock"}
                   and [k for k, _ in pan._entry_rects()]
                   == ["bunny", "lost_girl", "slime", "zombie"])
        click_rect(pan, find_btn(f_btns, 0))
        check_true("取消筛选恢复 5 条与默认顺序",
                   pan.active_filters == set()
                   and [k for k, _ in pan._entry_rects()] == order0)
        click_rect(pan, top["filter"])  # 关闭筛选网格

        # ---------- 搜索 ----------
        pan._focus_search()
        check_true("搜索按钮激活输入框", pan.search_focus and pan._entry_visible)
        pan._search_var.set("史莱姆")
        check_true("搜索中文名（Entry 输入链路）→ 仅史莱姆",
                   pan.search == "史莱姆"
                   and [k for k, _ in pan._entry_rects()] == ["slime"]
                   and pan.selected is None)
        pan._search_var.set("凝胶")
        check_true("搜索掉落物名（未解锁 2 时也可搜）→ 仅史莱姆",
                   [k for k, _ in pan._entry_rects()] == ["slime"])
        pan._search_var.set("地下")
        check_true("搜索标签名 → 仅已解锁的迷失女孩（锁定条目不可搜）",
                   [k for k, _ in pan._entry_rects()] == ["lost_girl"])
        pan._search_var.set("兔兔")
        check_true("搜索捕获物/名称 → 兔兔",
                   [k for k, _ in pan._entry_rects()] == ["bunny"])
        # 取消按钮清空搜索并保持焦点
        click_rect(pan, top["cancel"])
        check_true("搜索取消按钮清空并保持输入焦点",
                   pan.search == "" and pan.search_focus
                   and [k for k, _ in pan._entry_rects()] == order0)
        pan._on_leave(None)
        # 点击空白网格结束输入
        click_rect(pan, (pan.sc(150), pan.sc(400), pan.sc(180), pan.sc(430)))
        check_true("点击空白结束搜索输入", not pan.search_focus)

        # ---------- 详情页：解锁等级 0..4 ----------
        slime_e = bestiary_mod.ENTRIES["slime"]
        check_true("原版属性/掉落数据（蓝史莱姆）",
                   slime_e["life"] == 25 and slime_e["damage"] == 7
                   and slime_e["defense"] == 2 and slime_e["stars"] == 1
                   and [d["item_id"] for d in slime_e["drops"]] == [23, 1309])

        def kinds_of(panel, key):
            plan, _h = panel._build_info_plan(key)
            return [k for k, _c, _h, _d in plan if k != "sep"]

        # 0 解锁：只显示 ??? 名称 + 锁肖像，不显示属性/掉落/介绍
        pan.book = bestiary_mod.Bestiary({})
        pan.select("slime")
        plan0, _h0 = pan._build_info_plan("slime")
        check_true("解锁 0：仅名称(???) + 肖像",
                   kinds_of(pan, "slime") == ["name", "portrait"]
                   and plan0[0][3] == "???",
                   str(kinds_of(pan, "slime")))
        img0 = pan._compose_image()
        check_true("解锁 0：不绘制属性/掉落 tooltip",
                   all(m[1] not in ("生命", "凝胶") for m in pan._info_meta),
                   str(pan._info_meta))

        # 1 解锁：+ 击杀数 + 属性(???) + 不掉落/无介绍
        pan.book = bestiary_mod.Bestiary({"zombie": 1})
        pan.select("zombie")
        k1 = kinds_of(pan, "zombie")
        check_true("解锁 1：名称/肖像/击杀/属性，无介绍与掉落",
                   k1 == ["name", "portrait", "kill", "stats"], str(k1))
        pan.redraw()
        tips1 = [m[1] for m in pan._info_meta]
        check_true("属性 tooltip 中文名（生命/所受击退力/攻击/防御）",
                   tips1[:5] == ["被杀", "生命", "所受击退力", "攻击", "防御"],
                   str(tips1))

        # 2 解锁：+ 介绍 + 掉落行（锁图标，无物品 tooltip）
        pan.book = bestiary_mod.Bestiary({"slime": 12})
        pan.select("slime")
        k2 = kinds_of(pan, "slime")
        check_true("解锁 2：加入介绍与 2 个掉落行（锁）",
                   k2 == ["name", "portrait", "flavor", "kill", "stats",
                          "drop", "drop"], str(k2))
        pan.redraw()
        tips2 = [m[1] for m in pan._info_meta]
        check_true("解锁 2：掉落行未解锁不显示物品名 tooltip",
                   "凝胶" not in tips2 and "史莱姆法杖" not in tips2,
                   str(tips2))
        # 3 解锁：显示物品图标 + ???，显示物品 tooltip
        pan.book = bestiary_mod.Bestiary({"slime": 25})
        pan.select("slime")
        pan.redraw()
        tips3 = [m[1] for m in pan._info_meta]
        check_true("解锁 3：掉落行显示物品 tooltip，掉率 ???",
                   "凝胶" in tips3 and "史莱姆法杖" in tips3
                   and pan._drop_text(slime_e["drops"][0], 3) == "???",
                   str(tips3))
        # 4 解锁：完整掉率文本
        pan.book = bestiary_mod.Bestiary({"slime": 50})
        pan.select("slime")
        pan.redraw()
        # 原版原样拼接：stackRange 自带前导空格，再 + " " + droprate
        check_true("解锁 4：掉落文本按原版格式",
                   pan._drop_text(slime_e["drops"][0], 4) == " (1-2) 100%"
                   and pan._drop_text(slime_e["drops"][1], 4) == ".01%",
                   repr(pan._drop_text(slime_e["drops"][0], 4)) + " / "
                   + repr(pan._drop_text(slime_e["drops"][1], 4)))
        check_true("原版 PrettifyPercentDisplay 算法",
                   tb._prettify_percent(1.0, "P") == "100%"
                   and tb._prettify_percent(0.5, "P") == "50%"
                   and tb._prettify_percent(0.02, "P") == "2%"
                   and tb._prettify_percent(0.004, "P") == ".4%"
                   and tb._prettify_percent(0.0001, "P4") == ".01%"
                   and tb._prettify_percent(1.0 / 1500, "P4") == ".0667%")

        # 兔兔（critter）：无属性/掉落，只有名称/肖像/介绍/击杀/捕获物
        pan.book = bestiary_mod.Bestiary({"bunny": 50})
        pan.select("bunny")
        kb = kinds_of(pan, "bunny")
        check_true("兔兔 critter：无属性/掉落，解锁 3 显示捕获物行",
                   kb == ["name", "portrait", "flavor", "kill", "catch"], str(kb))
        pan.redraw()
        tipsb = [m[1] for m in pan._info_meta]
        check_true("兔兔捕获物行 tooltip 为中文名「兔兔」",
                   "兔兔" in tipsb and "被杀" in tipsb, str(tipsb))

        # 滚轮滚动 + 详情 tooltip 命中
        pan.book = bestiary_mod.Bestiary(
            {"slime": 50, "zombie": 50, "bunny": 50, "lost_girl": 50, "nymph": 50})
        pan.select("slime")
        pan.redraw()
        total_before = pan._info_total_h
        before = pan.info_scroll
        pan._on_wheel(SimpleNamespace(delta=-120))
        check_true("详情页滚轮可向下滚动",
                   pan._info_total_h > pan._info_view[3]
                   and pan.info_scroll > before,
                   "%s/%s" % (pan._info_total_h, pan._info_view[3]))
        vx, vy, vw, vh, scroll = pan._info_view
        # 找「被杀」meta 并验证 hover 命中
        kill_meta = next(m for m in pan._info_meta if m[1] == "被杀")
        kx = vx + (kill_meta[2][0] + kill_meta[2][2]) // 2
        ky = vy + (kill_meta[2][1] + kill_meta[2][3]) // 2 - scroll
        if kill_meta[2][1] - scroll < 0 or kill_meta[2][3] - scroll > vh:
            pan.info_scroll = 0
            pan.redraw()
            vx, vy, vw, vh, scroll = pan._info_view
            ky = vy + (kill_meta[2][1] + kill_meta[2][3]) // 2
        pan._on_motion(SimpleNamespace(x=kx, y=ky))
        check_true("详情页击杀条 hover tooltip = 被杀",
                   pan._tooltip == "被杀", str(pan._tooltip))
        pan._on_leave(None)
        # 滚轮回顶
        pan._on_wheel(SimpleNamespace(delta=1200))
        check_true("滚轮向上滚动夹紧到 0", pan.info_scroll == 0)
        # 进度条 tooltip：5/5 = 100%
        prog = pan._progress_rect()
        motion_rect(pan, prog)
        check_true("进度条 tooltip：已收集 100%", pan._tooltip == "已收集100%",
                   str(pan._tooltip))
        pan._on_leave(None)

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
        r = rects_btn["bestiary"]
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