# -*- coding: utf-8 -*-
"""「我的外观」：多外观档案存储 + 原版 UICharacterSelect 风格角色选择面板。

覆盖：
  * AppearanceStore 迁移 / 排序 / 增删改收藏 / 持久化往返 / 激活项管理
  * char:<id> 接入原版分层渲染注册表与缓存失效
  * 面板逻辑几何（650x855 原版坐标）、滚动条公式、行内按钮坐标
  * 隐藏模式（老板键隐藏态）下打开/渲染/交互不闪窗
  * hover 高亮与按钮标签、收藏/重命名/删除确认/双击开始游戏
  * 菜单「我的外观 / 创建外观…」与选择面板「新建」回列表流程

跑：python tests\\test_appearance_select.py
"""
from __future__ import annotations

import json

from harness import check_true as check, close, finish, pet

import deskpet.appearances as appearances
import deskpet.art as art
import deskpet.character as character
import deskpet.player_rig as player_rig
import deskpet.store as pet_store
from deskpet import timebase
from deskpet.ui import char_creation as cc
from deskpet.ui import character_select as cs


class _Evt:
    def __init__(self, x=0, y=0, delta=0, keysym="", char="", state=0):
        self.x = x
        self.y = y
        self.delta = delta
        self.keysym = keysym
        self.char = char
        self.state = state


def _new_char(name="", hair=0, variant=0, custom=True):
    c = character.Character.default("ash", custom=custom)
    c.name = name
    c.hair = hair
    c.skin_variant = variant
    c.male = character.is_male_variant(variant)
    return c


def _test_store():
    # 空存档
    st = appearances.AppearanceStore.from_state({})
    check("空状态无档案且 next_id=1", len(st) == 0 and st.next_id == 1
          and st.active_id is None, str(st.next_id))

    # 老存档迁移：旧 custom 角色 → 外观 1；只在 form=ash 时激活
    old = _new_char("旧角色", hair=12, variant=4)
    migrated = appearances.AppearanceStore.from_state(
        {"character": old.to_dict(), "form": "ash"})
    prof = migrated.get("1")
    check("老存档 custom 角色迁移为外观 1",
          prof is not None and len(migrated) == 1
          and prof["character"].hair == 12 and prof["character"].name == "旧角色",
          str(len(migrated)))
    check("老存档 form=ash 时迁移项被激活",
          migrated.active_id == "1" and migrated.legacy_migrated_id == "1",
          str(migrated.active_id))
    migrated_snow = appearances.AppearanceStore.from_state(
        {"character": old.to_dict(), "form": "snow"})
    check("老存档停在霜色时迁移但不激活",
          migrated_snow.get("1") is not None and migrated_snow.active_id is None
          and migrated_snow.legacy_migrated_id == "1",
          str(migrated_snow.active_id))
    plain = appearances.AppearanceStore.from_state(
        {"character": _new_char("向导", custom=False).to_dict(), "form": "ash"})
    check("老存档非自定义角色不迁移", len(plain) == 0 and plain.active_id is None,
          str(len(plain)))
    empty_list = appearances.AppearanceStore.from_state(
        {"characters": [], "character": old.to_dict(), "form": "ash"})
    check("显式空 characters 不复活旧 character",
          len(empty_list) == 0 and empty_list.active_id is None,
          str(len(empty_list)))

    # 坏数据清洗 + 重复 id 重新编号 + next_id 取最大值
    raw = {
        "characters": [
            {"id": "1", "character": _new_char("甲").to_dict(),
             "favorite": True, "last_played": 10, "play_seconds": 5},
            {"id": "1", "character": _new_char("乙").to_dict()},
            {"id": "bad", "character": _new_char("丙").to_dict()},
            {"id": "2", "character": "not-a-dict"},
            {"character": _new_char("丁").to_dict()},
            "garbage",
        ],
        "active_character_id": "999",
        "next_character_id": 1,
    }
    fixed = appearances.AppearanceStore.from_state(raw)
    ids = [p["id"] for p in fixed.profiles]
    check("坏档案过滤且 id 唯一非空", len(ids) == 4 and len(set(ids)) == 4
          and all(i.isdigit() for i in ids), str(ids))
    check("active_character_id 不存在时清空", fixed.active_id is None,
          str(fixed.active_id))
    check("next_id 大于最大档案 id",
          fixed.next_id > max(int(i) for i in ids), str(fixed.next_id))

    # 默认名 / 排序：收藏优先 → 最近游玩降序 → 名字 casefold → id
    st = appearances.AppearanceStore(next_id=5)
    auto = st.create(_new_char("", hair=1))
    check("空名档案回退 外观 {id}", auto["character"].name == "外观 5"
          and auto["id"] == "5" and st.next_id == 6,
          f"{auto['id']} {auto['character'].name}")
    st = appearances.AppearanceStore()
    pa = st.create(_new_char("b"), last_played=10.0)
    pb = st.create(_new_char("a"), last_played=100.0)
    pc = st.create(_new_char("z"), favorite=True, last_played=1.0)
    pd = st.create(_new_char("A"), last_played=100.0)
    order = [p["character"].name for p in st.profiles_sorted()]
    check("排序：收藏优先→最近游玩→名字→id",
          order == ["z", "a", "A", "b"], str(order))

    # 重命名：去空白、最多 20 字、空名回退默认显示名
    check("重命名去空白并截 20 字",
          st.rename(pa["id"], "  " + "长" * 30 + "  ")
          and st.get(pa["id"])["character"].name == "长" * 20,
          st.get(pa["id"])["character"].name)
    check("空名重命名回退默认显示名",
          st.rename(pa["id"], "   ")
          and st.get(pa["id"])["character"].name == f"外观 {pa['id']}",
          st.get(pa["id"])["character"].name)
    check("重命名不存在 id 返回 False", st.rename("999", "x") is False)

    # 收藏 / 有效游玩秒 / 最近游玩 / 删除
    check("收藏切换", st.toggle_favorite(pb["id"]) is True
          and st.get(pb["id"])["favorite"] is True
          and st.toggle_favorite(pb["id"]) is False)
    check("无效游玩秒忽略",
          st.add_play_seconds(pb["id"], -1) is False
          and st.add_play_seconds(pb["id"], float("nan")) is False
          and st.add_play_seconds("999", 1) is False)
    check("累计游玩秒单调累加",
          st.add_play_seconds(pb["id"], 12.5)
          and abs(st.get(pb["id"])["play_seconds"] - 12.5) < 1e-6,
          str(st.get(pb["id"])["play_seconds"]))
    old_lp = st.get(pb["id"])["last_played"]
    st.touch_play(pb["id"], now=old_lp + 55)
    check("最近游玩时间更新", abs(st.get(pb["id"])["last_played"] - (old_lp + 55)) < 1e-6)

    # 存档往返：JSON 可序列化、颜色/收藏/游玩时长/激活项不丢
    st.active_id = pd["id"]
    dumped = json.loads(json.dumps(st.to_state(), ensure_ascii=False))
    back = appearances.AppearanceStore.from_state(
        {"characters": dumped, "active_character_id": st.active_id,
         "next_character_id": st.next_id})
    bp = back.get(pd["id"])
    check("存档往返保留激活项与 next_id",
          back.active_id == pd["id"] and back.next_id == st.next_id,
          f"{back.active_id} {back.next_id}")
    check("存档往返保留收藏/名字/外观字段",
          bp is not None and bp["character"].name == "A"
          and bp["character"].colors == pd["character"].colors
          and bp["character"].custom is True, "colors")
    check("存档往返保留游玩秒与最近游玩",
          abs(back.get(pb["id"])["play_seconds"] - 12.5) < 0.002
          and abs(back.get(pb["id"])["last_played"] - (old_lp + 55)) < 0.002,
          str(back.get(pb["id"])["play_seconds"]))
    check("删除激活档案后 active_id 清空",
          back.delete(pd["id"]) is True and back.get(pd["id"]) is None
          and back.active_id is None)
    check("删除不存在档案返回 False", back.delete("999") is False)


def _test_registry_and_art():
    saved = character.current().to_dict()
    try:
        appearances.reset_registry()
        art.invalidate_appearance()
        st = appearances.AppearanceStore()
        c1 = _new_char("注册角色", hair=12, variant=4)
        c2 = _new_char("另一个", hair=1, variant=0)
        p1 = st.create(c1)
        p2 = st.create(c2)
        st.sync_registry()
        f1 = appearances.form_for(p1["id"])
        f2 = appearances.form_for(p2["id"])
        check("char 表单 id 格式", f1 == "char:1" and f2 == "char:2", f"{f1} {f2}")
        check("registry 识别 char 表单", appearances.has_form(f1)
              and appearances.has_form(f2) and not appearances.has_form("char:99")
              and not appearances.has_form("char:abc") and not appearances.has_form("ash"))
        got = appearances.character_for_form(f1)
        check("registry 返回档案角色对象", got is not None and got.name == "注册角色"
              and got.hair == 12, str(getattr(got, "name", None)))
        check("art.form_ok / _custom_active 接 char 表单",
              art.form_ok(f1) and art.form_ok(f2)
              and art._custom_active(f1) is True
              and not art.form_ok("char:99"))
        sheet = art.sheet(f1)
        check("char 表单预合成 26 帧且非空",
              sheet.size == (40, 56 * 26)
              and sheet.crop((0, 0, 40, 56)).getbbox() is not None
              and sheet.crop((0, 7 * 56, 40, 8 * 56)).getbbox() is not None,
              str(sheet.size))
        check("两个档案帧表不同", art.sheet(f1).tobytes() != art.sheet(f2).tobytes())
        check("char 缓存写入 _SHEETS",
              any(appearances.is_form(k) for k in art._SHEETS),
              str([k for k in art._SHEETS if appearances.is_form(k)]))
        art.invalidate_appearance()
        check("invalidate_appearance 清理 char 帧表缓存",
              not any(appearances.is_form(k) for k in art._SHEETS),
              str([k for k in art._SHEETS if appearances.is_form(k)]))
        # 删除档案后表单失效
        st.delete(p1["id"])
        st.sync_registry()
        check("删除档案后 char 表单失效", not appearances.has_form(f1)
              and not art.form_ok(f1) and art._custom_active(f1) is False)
        # peview_row 悬停行走 14 帧确实不同
        rows = [player_rig.preview_row(c1, r) for r in range(6, 20)]
        check("悬停预览 6..19 行走帧 14 张均非空且不全相同",
              all(im is not None and im.size == (40, 56) and im.getbbox() is not None
                  for im in rows)
              and len({im.tobytes() for im in rows}) > 1,
              str(len({im.tobytes() for im in rows})))
    finally:
        appearances.reset_registry()
        art.invalidate_appearance()
        character.set_current(character.Character.from_dict(saved))


def _test_geometry_and_pure():
    check("列表内容高：0 行=0", cs.total_content_height(0) == 0)
    check("列表内容高：1 行=96 无间距", cs.total_content_height(1) == 96)
    check("列表内容高：2 行=202（96*2+5*2）", cs.total_content_height(2) == 202)
    check("列表内容高：7 行=707 不滚动", cs.total_content_height(7) == 7 * 96 + 7 * 5
          and cs.has_scrollbar_for(7) is False)
    check("列表内容高：8 行=808 触发滚动", cs.total_content_height(8) == 808
          and cs.has_scrollbar_for(8) is True)
    check("列表宽：无滚动 626 / 有滚动 601",
          cs.list_width_for(7) == 626 and cs.list_width_for(8) == 601)
    check("最大滚动 = 总高 - 视口 726", abs(cs.max_scroll_for(8) - 82.0) < 1e-9)
    check("行顶坐标 96+5 步进",
          [cs.row_top(i) for i in range(4)] == [0, 101, 202, 303])

    # 滚动条手柄公式：按反编译 UIScrollbar.GetHandleRectangle
    total = float(cs.total_content_height(8))
    exp_h = int(cs.SCROLLBAR_INNER_H * (cs.LIST_H / total)) + 7
    exp_y0 = int(cs.SCROLLBAR_INNER_Y + 0) - 3
    check("滚动条手柄顶部几何",
          cs.handle_rect_for(0.0, 8) == (cs.SCROLLBAR_X, exp_y0,
                                         cs.SCROLLBAR_W, exp_h),
          str(cs.handle_rect_for(0.0, 8)))
    y_bottom = int(cs.SCROLLBAR_INNER_Y + cs.SCROLLBAR_INNER_H * (82.0 / total)) - 3
    check("滚动条手柄底部几何",
          cs.handle_rect_for(82.0, 8) == (cs.SCROLLBAR_X, y_bottom,
                                          cs.SCROLLBAR_W, exp_h),
          str(cs.handle_rect_for(82.0, 8)))
    check("不需要滚动条时手柄为 None",
          cs.handle_rect_for(0.0, 7) is None and cs.handle_rect_for(0.0, 0) is None)
    # 原版 UIScrollbar.DrawBar：顶帽 y-6、中段 y..y+h、底帽 y+h
    hx, hy, hw, hh = cs.handle_rect_for(0.0, 8)
    check("滚动条 DrawBar 三段矩形（手柄顶/底帽外扩 6px）",
          cs.scrollbar_bar_rects((hx, hy, hw, hh))
          == ((hx, hy - 6, hw, 6), (hx, hy, hw, hh),
              (hx, hy + hh, hw, 6)),
          str(cs.scrollbar_bar_rects((hx, hy, hw, hh))))
    # 原版 UICharacterListItem 第三块信息面板宽 = innerRight - 425
    check("三块信息面板宽度 200/140/第三块右侧留 6px",
          cs.info_panel_widths(626) == (200, 140, 195)
          and cs.info_panel_widths(601) == (200, 140, 170),
          f"{cs.info_panel_widths(626)} {cs.info_panel_widths(601)}")
    # 原版 UICharacter.GetPlayerPosition + DrawPlayer_12_Skin 落点
    check("玩家预览 40x56 帧落点 (19,4)",
          (cs.PREVIEW_FRAME_X, cs.PREVIEW_FRAME_Y) == (19, 4)
          and cs.PREVIEW_FRAME_Y < cs.PLAYER_BG_Y,
          f"{cs.PREVIEW_FRAME_X},{cs.PREVIEW_FRAME_Y}")
    # 原版 UICharacterListItem 常态 BorderColor=(89,116,213)*0.7 → alpha178
    row_panel = cc.make_panel(100, cs.ROW_H, bg_rgb=cs.ROW_BG,
                              bg_alpha=cs.ROW_ALPHA, border=True,
                              border_rgb=cs.ROW_BORDER, border_alpha=178)
    check("常态行边框 alpha=178、内部背景 alpha=178",
          row_panel.getpixel((50, 1)) == (62, 81, 149, 178)
          and row_panel.getpixel((50, 3)) == (44, 57, 105, 178),
          f"{row_panel.getpixel((50, 1))} {row_panel.getpixel((50, 3))}")
    check("行内按钮坐标按原版（10/34/58/右对齐26）",
          cs.CharacterSelectPanel.row_button_rects(None, 0, 626)
          == {"play": (10, 68, 22, 22), "favorite": (34, 68, 22, 22),
              "rename": (58, 68, 22, 22), "delete": (598, 68, 22, 22)},
          str(cs.CharacterSelectPanel.row_button_rects(None, 0, 626)))
    check("行内按钮坐标按原版（有滚动条宽 601）",
          cs.CharacterSelectPanel.row_button_rects(None, 0, 601)["delete"]
          == (573, 68, 22, 22))
    check("游玩时数格式 HH:MM:SS",
          cs.format_playtime(0) == "00:00:00"
          and cs.format_playtime(61) == "00:01:01"
          and cs.format_playtime(3661) == "01:01:01"
          and cs.format_playtime(360000) == "100:00:00"
          and cs.format_playtime(-5) == "00:00:00",
          cs.format_playtime(3661))
    check("悬停行走帧 6..19 按 0.07s 循环",
          cs.hover_anim_row(0.0) == 6 and cs.hover_anim_row(0.069) == 6
          and cs.hover_anim_row(0.07) == 7 and cs.hover_anim_row(14 * 0.07) == 6
          and all(6 <= cs.hover_anim_row(t * 0.031) <= 19 for t in range(200)))
    # 原版中文文案
    check("原版中文文案常量",
          [cs.TEXT_SELECT, cs.TEXT_BACK, cs.TEXT_NEW, cs.TEXT_PLAY, cs.TEXT_FAVORITE,
           cs.TEXT_UNFAVORITE, cs.TEXT_RENAME, cs.TEXT_DELETE, cs.TEXT_CANNOT_DELETE,
           cs.TEXT_CLASSIC, cs.TEXT_RENAME_TITLE, cs.TEXT_YES, cs.TEXT_NO]
          == ["选择玩家", "返回", "新建", "开始游戏", "收藏", "取消收藏", "重命名",
              "删除", "无法删除（已收藏）", "经典", "输入人物名称：", "是", "否"])
    check("生命/魔力展示文案 100生命 / 20魔力",
          cs.LIFE_VALUE == 100 and cs.MANA_VALUE == 20
          and cs.LIFE_TEXT == "生命" and cs.MANA_TEXT == "魔力")


def _panel_basics(p):
    """在隐藏+老板键隐藏态下核对面板窗口/渲染/几何。"""
    p.appearances.profiles.clear()
    p.appearances.next_id = 1
    p.appearances.active_id = None
    records = []
    for i, (nm, hair, variant, fav, lp) in enumerate((
            ("Giorno Giovanna", 12, 0, False, 300.0),
            ("Sora", 5, 4, True, 200.0),
            ("旅行者", 2, 2, False, 100.0))):
        prof = p.appearances.create(_new_char(nm, hair, variant),
                                    favorite=fav, last_played=lp)
        records.append(prof["id"])
    p.appearances.sync_registry()
    panel = p.open_my_appearances()
    check("老板键隐藏态打开我的外观返回面板", panel is not None)
    if panel is None:
        return None, records
    check("老板键隐藏态下面板窗口保持 withdrawn",
          p.boss_api.hidden is True and panel.win.state() == "withdrawn",
          panel.win.state())
    # 窗口在老板键隐藏态下不会 deiconify；核对请求尺寸与逻辑画布
    check("面板窗口逻辑尺寸 650x855（Canvas 请求尺寸）",
          int(float(panel.canvas.cget("width"))) == panel.S(cs.LOGICAL_W)
          and int(float(panel.canvas.cget("height"))) == panel.S(cs.LOGICAL_H),
          f"{panel.canvas.cget('width')}x{panel.canvas.cget('height')}")
    # 几何 rect
    tx, ty, tw, th = panel.title_panel_rect()
    check("标题栏居中、高 56、宽=文字+30",
          ty == 0 and th == 56
          and tw == cs.text_width(cs.TEXT_SELECT, cs.TITLE_TEXT_PX) + 30
          and abs((tx + tw / 2.0) - cs.LOGICAL_W / 2.0) <= 0.5,
          str((tx, ty, tw, th)))
    check("底部 返回/新建 两个 315x50 按钮",
          panel.back_rect() == (0, 805, 315, 50)
          and panel.new_rect() == (335, 805, 315, 50),
          str(panel.back_rect()))
    check("3 个档案不显示滚动条", panel.scroll_handle_rect() is None)

    img = panel.render_image()
    check("渲染图尺寸 650x855", img.size == (650, 855), str(img.size))
    # 容器背景色 (26,34,63) alpha204 位于 (0,40,650,750)
    pix = img.getpixel((2, 70))
    check("容器背景色按原版 RGBA(26,34,63,204)", pix == (26, 34, 63, 204), str(pix))
    # 标题面板底色 (73,94,171) 在标题栏靠左内部
    tpix = img.getpixel((tx + 6, ty + 10))
    check("标题面板底色 (73,94,171)", tpix[:3] == (73, 94, 171), str(tpix))
    # 行区域有像素
    row_pix = img.getpixel((cs.LIST_X + 300, cs.LIST_Y + 8))
    check("列表首行已绘制", row_pix[3] > 0 and row_pix[:3] != (26, 34, 63),
          str(row_pix))

    # 命中测试 & hover
    first = panel.sorted_profiles()[0]
    row_y = cs.LIST_Y + 40
    part, pid = panel.hit_test(cs.LIST_X + 300, row_y)
    check("命中列表行", part == "row" and pid == first["id"], f"{part} {pid}")
    part, pid = panel.hit_test(cs.LIST_X + 34 + 11, cs.LIST_Y + 68 + 11)
    check("命中收藏按钮", part == "favorite" and pid == first["id"], f"{part} {pid}")
    part, pid = panel.hit_test(cs.LIST_X + 10 + 11, cs.LIST_Y + 68 + 11)
    check("命中开始游戏按钮", part == "play" and pid == first["id"], f"{part} {pid}")
    part, pid = panel.hit_test(cs.LIST_X + 58 + 11, cs.LIST_Y + 68 + 11)
    check("命中重命名按钮", part == "rename" and pid == first["id"], f"{part} {pid}")
    part, pid = panel.hit_test(cs.LIST_X + 626 - 28 + 11, cs.LIST_Y + 68 + 11)
    check("命中删除按钮", part == "delete" and pid == first["id"], f"{part} {pid}")
    check("命中返回/新建按钮",
          panel.hit_test(150, 830) == ("back", None)
          and panel.hit_test(500, 830) == ("new", None))

    # hover 行变色 & 按钮高亮
    base = panel.render_image().tobytes()
    panel.pointer_move(cs.LIST_X + 300, row_y)
    check("悬停行 hover_part=row", panel.hover_part == "row"
          and panel.hover_pid == first["id"], f"{panel.hover_part} {panel.hover_pid}")
    check("悬停行重绘变色", panel.render_image().tobytes() != base)
    check("悬停行触发预览动画 ticker", panel._hovered_row_pid() == first["id"]
          and panel._anim_job is not None)
    panel.pointer_move(cs.LIST_X + 300, -50)
    check("移出列表后 hover 清空并停动画",
          panel.hover_part is None and panel._hovered_row_pid() is None
          and panel._anim_job is None)
    # 鼠标直接移出窗口：Tk 不再发 Motion，必须靠 <Leave> 清 hover 并停动画
    panel.pointer_move(cs.LIST_X + 300, row_y)
    check("重新悬停行激活 hover 与动画",
          panel.hover_part == "row" and panel._anim_job is not None)
    panel._on_leave()
    check("窗口 <Leave> 清空 hover 并停动画",
          panel.hover_part is None and panel.hover_pid is None
          and panel._hovered_row_pid() is None and panel._anim_job is None
          and panel._last_anim_row is None)
    panel.pointer_move(cs.LIST_X + 34 + 11, cs.LIST_Y + 68 + 11)
    check("悬停收藏按钮高亮",
          panel.hover_part == "favorite" and panel.hover_pid == first["id"],
          f"{panel.hover_part} {panel.hover_pid}")
    check("悬停按钮也驱动行预览动画", panel._hovered_row_pid() == first["id"])
    panel.pointer_move(-1, -1)
    return panel, records


def _test_panel_interactions(p):
    panel, records = _panel_basics(p)
    if panel is None:
        return
    try:
        # 收藏切换：点击后 profile favorite 翻转并写档；收藏行排到最前
        first = panel.sorted_profiles()[0]
        was_fav = bool(first["favorite"])
        panel.pointer_click(cs.LIST_X + 34 + 11, cs.LIST_Y + 68 + 11)
        check("点击收藏按钮翻转状态",
              bool(panel.store.get(first["id"])["favorite"]) is (not was_fav),
              str(panel.store.get(first["id"])["favorite"]))
        check("收藏变更后点击不关闭面板", not panel._closed)

        # 重命名：点击按钮进入遮罩；键盘输入/退格/Ctrl+V；回车提交
        rename_prof = panel.sorted_profiles()[1]
        rpid = rename_prof["id"]
        panel.pointer_click(cs.LIST_X + 300, cs.LIST_Y + 101 + 40)
        panel.pointer_click(cs.LIST_X + 58 + 11, cs.LIST_Y + 101 + 68 + 11)
        check("点击重命名打开重命名遮罩",
              panel.modal is not None and panel.modal["type"] == "rename"
              and panel.modal["pid"] == rpid, str(panel.modal))
        panel._on_key(_Evt(keysym="BackSpace"))
        panel._on_key(_Evt(keysym="BackSpace"))
        panel._on_key(_Evt(keysym="BackSpace"))
        panel._on_key(_Evt(keysym="BackSpace"))
        panel._on_key(_Evt(keysym="a", char="x"))
        panel._on_key(_Evt(keysym="b", char="y"))
        panel._on_key(_Evt(keysym="BackSpace"))
        check("重命名输入与退格", panel.modal["text"] == "x", panel.modal["text"])
        panel.win.clipboard_clear()
        panel.win.clipboard_append("新名字")
        panel._on_key(_Evt(keysym="v", char="\x16", state=4))
        check("重命名 Ctrl+V 粘贴", panel.modal["text"] == "x新名字",
              panel.modal["text"])
        # 超长截断 20
        panel.modal["text"] = "一" * 20
        panel._on_key(_Evt(keysym="c", char="z"))
        check("重命名最多 20 字符", len(panel.modal["text"]) == 20)
        panel._on_key(_Evt(keysym="Return", char="\r"))
        check("回车提交重命名并关闭遮罩",
              panel.modal is None and panel.store.get(rpid)["character"].name == "一" * 20,
              panel.store.get(rpid)["character"].name)

        # 空名重命名回退默认显示名
        panel.open_rename(rpid)
        check("重命名空名允许提交且回退 外观 N",
              panel.submit_rename("   ") is True
              and panel.store.get(rpid)["character"].name == f"外观 {rpid}",
              panel.store.get(rpid)["character"].name)
        panel.open_rename(rpid)
        panel._on_key(_Evt(keysym="Escape", char=""))
        check("重命名 ESC 取消不改名", panel.modal is None
              and panel.store.get(rpid)["character"].name == f"外观 {rpid}")

        # 重命名当前激活外观：同步 pet.character / character.current() 名字
        active_pid = records[0]
        p.switch_form(appearances.form_for(active_pid), announce=False)
        panel.open_rename(active_pid)
        panel.submit_rename("运行中改名")
        check("重命名激活外观同步运行中角色名",
              p.character.name == "运行中改名"
              and character.current().name == "运行中改名"
              and p.appearances.get(active_pid)["character"].name == "运行中改名",
              p.character.name)

        # 删除：收藏不可删；未收藏进入确认「是/否」遮罩；点否不改；点是删除
        check("设置一个收藏档案用于删除限制",
              panel.toggle_favorite(rpid) is True)
        fav_prof = next(pf for pf in panel.sorted_profiles() if pf["favorite"])
        check("收藏档案禁止打开删除确认", panel.open_delete(fav_prof["id"]) is False
              and panel.modal is None)
        victim = next(pf for pf in panel.sorted_profiles() if not pf["favorite"])
        vpid = victim["id"]
        check("非收藏档案进入删除确认遮罩",
              panel.open_delete(vpid) is True and panel.modal["type"] == "delete")
        img_modal = panel.render_image()
        check("删除确认遮罩绘制成功", img_modal.size == (650, 855))
        panel.cancel_modal()
        check("取消删除不删档案", panel.store.get(vpid) is not None
              and panel.modal is None)
        # 删掉当前激活项 active_pid（非收藏）
        check("激活项可删除", panel.open_delete(active_pid) is True)
        check("确认删除成功",
              panel.confirm_delete() is True and panel.store.get(active_pid) is None
              and panel.modal is None)
        check("删除激活外观后回退 ash 且 active_id 清空",
              p.form == "ash" and p.appearances.active_id is None,
              f"{p.form} {p.appearances.active_id}")
        check("面板仍打开并刷新列表", not panel._closed)

        # 取消删除按钮命中
        left = panel.sorted_profiles()
        left_nonfav = next(pf for pf in left if not pf["favorite"])
        panel.open_delete(left_nonfav["id"])
        panel.pointer_click(325, 498 + 24)
        check("点击删除遮罩「否」取消", panel.modal is None)

        # 双击行/开始游戏按钮切换外观并关闭面板
        target = next(pf for pf in panel.sorted_profiles()
                      if pf["id"] != panel.store.active_id)
        tpid = target["id"]
        trow = panel.sorted_profiles().index(target)
        gy = cs.LIST_Y + cs.row_top(trow) - int(round(panel.scroll_pos)) + 40
        panel._on_double(_Evt(x=(cs.LIST_X + 300) * panel.scale, y=gy * panel.scale))
        check("双击行切换外观并关闭选择面板",
              p.form == appearances.form_for(tpid) and panel._closed,
              f"{p.form} closed={panel._closed}")
        with open(pet_store.CONFIG_PATH, "r", encoding="utf-8") as f:
            saved_state = json.load(f)
        saved_profs = {str(pf.get("id")): pf for pf in saved_state.get("characters", [])}
        check("切换后激活项写回存档",
              p.appearances.active_id == tpid
              and saved_state.get("active_character_id") == tpid
              and tpid in saved_profs
              and saved_state.get("form") == appearances.form_for(tpid),
              f"active={saved_state.get('active_character_id')} form={saved_state.get('form')}")
    finally:
        try:
            panel.close()
        except Exception:
            pass


def _test_scroll_and_buttons(p):
    """8 个档案触发布局宽 601 + 滚动条；测试滚轮/拖拽/空列表/渲染稳定。"""
    p.appearances.profiles.clear()
    p.appearances.next_id = 1
    p.appearances.active_id = None
    for i in range(8):
        p.appearances.create(_new_char(f"角色{i}", hair=i, variant=i % 10),
                             last_played=1000.0 - i)
    p.appearances.sync_registry()
    panel = p.open_my_appearances()
    try:
        check("8 个档案出现滚动条", panel.scroll_handle_rect() is not None)
        check("8 个档案列表宽 601",
              cs.list_width_for(len(panel.store)) == 601)
        check("老板键隐藏态滚动面板仍 withdrawn",
              p.boss_api.hidden is True and panel.win.state() == "withdrawn")
        h0 = panel.scroll_handle_rect()
        check("滚轮向上滚动",
              panel.scroll_by(-120) is True and panel.scroll_pos == cs.max_scroll_for(8),
              str(panel.scroll_pos))
        h1 = panel.scroll_handle_rect()
        check("滚动后手柄下移", h1 is not None and h0 is not None and h1[1] > h0[1],
              f"{h0} -> {h1}")
        check("滚轮反向滚回顶部",
              panel.scroll_by(120) is True and panel.scroll_pos == 0.0,
              str(panel.scroll_pos))
        panel._on_wheel(_Evt(delta=-120))
        check("MouseWheel 事件滚动", panel.scroll_pos > 0.0, str(panel.scroll_pos))
        panel.scroll_pos = 0.0
        # 点击轨道空白处（手柄下方）滚到下方
        panel.pointer_click(cs.SCROLLBAR_X + 10, cs.SCROLLBAR_Y + 700)
        check("点击滚动条轨道定位", panel.scroll_pos > 0.0, str(panel.scroll_pos))
        # 拖动手柄
        panel.scroll_pos = 0.0
        handle = panel.scroll_handle_rect()
        panel.pointer_click(cs.SCROLLBAR_X + 10, handle[1] + 5)
        check("按住滚动条手柄进入拖拽",
              panel._drag_scroll is True and panel._drag_offset == 5.0,
              str(panel._drag_offset))
        panel._on_drag(_Evt(x=(cs.SCROLLBAR_X + 10) * panel.scale,
                            y=(cs.SCROLLBAR_Y + 300) * panel.scale))
        check("拖动滚动条改变滚动位置", panel.scroll_pos > 0.0,
              str(panel.scroll_pos))
        panel._on_release(_Evt())
        check("松开滚动条停止拖拽", panel._drag_scroll is False)

        # 滚动后渲染/命中底行仍正确
        panel.scroll_pos = cs.max_scroll_for(8)
        img = panel.render_image()
        check("滚动到底渲染非空", img.size == (650, 855))
        last = panel.sorted_profiles()[-1]
        ly = cs.LIST_Y + cs.row_top(7) - int(round(panel.scroll_pos)) + 40
        part, pid = panel.hit_test(cs.LIST_X + 300, ly)
        check("滚动后命中最后一行", part == "row" and pid == last["id"],
              f"{part} {pid}")

        # 滚动后点击返回按钮关闭面板
        panel.pointer_click(150, 830)
        check("点击返回关闭选择面板", panel._closed is True)
    finally:
        try:
            panel.close()
        except Exception:
            pass

    # 空列表：不出现滚动条、可渲染、新建按钮可用
    p.appearances.profiles.clear()
    p.appearances.sync_registry()
    panel2 = p.open_my_appearances()
    try:
        check("空列表无滚动条且渲染不崩",
              panel2.scroll_handle_rect() is None
              and panel2.render_image().size == (650, 855))
        # 空列表点新建 → 打开创建面板(create_new=True, return_to_select=True)
        panel2.pointer_click(500, 830)
        check("空列表点新建关闭选择面板并打开创建面板",
              panel2._closed is True
              and getattr(p, "_char_creator_panel", None) is not None
              and p._char_creator_panel.create_new is True
              and p._char_creator_panel.return_to_select is True,
              str(getattr(p, "_char_creator_panel", None)))
        creator = getattr(p, "_char_creator_panel", None)
        if creator is not None:
            check("创建面板同样在老板键隐藏态 withdrawn",
                  p.boss_api.hidden is True and creator.win.state() == "withdrawn",
                  creator.win.state())
            creator.cancel()
            p.root.update()
            back_sel = getattr(p, "_char_select_panel", None)
            check("创建面板取消后回到选择面板",
                  back_sel is not None and not back_sel._closed
                  and back_sel.win.state() == "withdrawn",
                  str(back_sel))
            if back_sel is not None:
                back_sel.close()
    finally:
        try:
            panel2.close()
        except Exception:
            pass


def _test_menu_and_create_flow(p):
    """菜单勾入口：我的外观 / 创建外观…；从我的外观点新建保存后回列表。"""
    for name in ("_char_select_panel", "_char_creator_panel"):
        w = getattr(p, name, None)
        if w is not None:
            try:
                w.close()
            except Exception:
                pass
    p.appearances.profiles.clear()
    p.appearances.next_id = 1
    p.appearances.active_id = None
    p.appearances.sync_registry()
    if hasattr(p, "_set_form_state"):
        p._set_form_state("ash", character.Character.default("ash", custom=False),
                          custom=False)
    else:
        p.form = "ash"
    p.appearances.active_id = None
    skin_entry = next((e for e in p.menu.entries if e["label"] == "皮肤"), None)
    skin_menu = skin_entry.get("menu") if skin_entry else None
    if skin_menu is None:
        check("找不到皮肤子菜单", False)
        return
    entries = {e["label"]: e for e in skin_menu.entries if e.get("label")}
    my_cmd = entries.get("我的外观", {}).get("command")
    new_cmd = entries.get("创建外观…", {}).get("command")
    check("我的外观/创建外观… 菜单命令已绑定",
          callable(my_cmd) and callable(new_cmd))

    # 皮肤菜单 → 我的外观
    my_cmd()
    panel = getattr(p, "_char_select_panel", None)
    check("菜单点击我的外观打开选择面板",
          panel is not None and not panel._closed
          and p.boss_api.hidden is True and panel.win.state() == "withdrawn",
          str(panel))
    if panel is not None:
        panel.close()

    # 皮肤菜单 → 创建外观…：独立创建入口，保存后直接切换
    new_cmd()
    creator = getattr(p, "_char_creator_panel", None)
    check("菜单点击创建外观…打开新建角色面板",
          creator is not None and creator.create_new is True
          and creator.return_to_select is False
          and p.boss_api.hidden is True and creator.win.state() == "withdrawn",
          str(creator))
    if creator is not None:
        creator.cancel()
        check("取消创建不改任何档案", p.form == "ash"
              and len(p.appearances) == 0, f"{p.form} n={len(p.appearances)}")

    # 从「我的外观」点新建 → 保存 → 回到选择面板，新档案在列表里且不替换当前外观
    p.appearances.create(_new_char("已有外观", hair=3), last_played=50.0)
    p.appearances.sync_registry()
    before_ids = {pf["id"] for pf in p.appearances.profiles}
    sel = p.open_my_appearances()
    sel.pointer_click(500, 830)  # 新建
    creator = getattr(p, "_char_creator_panel", None)
    check("选择面板新建打开创建面板并保持隐藏",
          creator is not None and creator.create_new is True
          and creator.return_to_select is True
          and creator.win.state() == "withdrawn",
          str(creator))
    if creator is not None:
        creator.player_name = "新建外观"
        creator.save()
        p.root.update()
        after_ids = {pf["id"] for pf in p.appearances.profiles}
        new_ids = after_ids - before_ids
        sel2 = getattr(p, "_char_select_panel", None)
        check("创建保存后新增独立档案且不替换当前外观",
              len(new_ids) == 1 and p.form == "ash", f"new={new_ids} form={p.form}")
        check("创建保存后回到选择面板（still 老板键隐藏）",
              sel2 is not None and not sel2._closed
              and p.boss_api.hidden is True and sel2.win.state() == "withdrawn",
              str(sel2))
        if sel2 is not None and new_ids:
            nid = next(iter(new_ids))
            names = [pf["character"].name for pf in sel2.sorted_profiles()]
            check("新档案出现在选择列表且名字正确",
                  names.count("新建外观") == 1 and sel2.store.get(nid) is not None,
                  str(names))
            # 在选择面板里点“开始游戏”按钮切到新外观
            idx = sel2.sorted_profiles().index(sel2.store.get(nid))
            y = cs.LIST_Y + cs.row_top(idx) - int(round(sel2.scroll_pos)) + 68 + 11
            sel2.pointer_click(cs.LIST_X + 10 + 11, y)
            check("选择面板点开始游戏切到该外观并关闭面板",
                  sel2._closed and p.form == appearances.form_for(nid)
                  and p.appearances.active_id == nid,
                  f"{sel2._closed} {p.form} {p.appearances.active_id}")
        elif sel2 is not None:
            sel2.close()
    # 新建流程关闭残留窗口
    for name in ("_char_select_panel", "_char_creator_panel"):
        w = getattr(p, name, None)
        if w is not None:
            try:
                w.close()
            except Exception:
                pass


def main():
    _test_store()
    _test_registry_and_art()
    _test_geometry_and_pure()

    saved_char = character.current().to_dict()
    p = pet(hidden=True)
    p.boss_api.set_hidden(True)
    try:
        check("测试进程处于老板键隐藏态", p.boss_api.hidden is True)
        _test_panel_interactions(p)
        _test_scroll_and_buttons(p)
        _test_menu_and_create_flow(p)
    finally:
        for name in ("_char_select_panel", "_char_creator_panel"):
            w = getattr(p, name, None)
            if w is not None:
                try:
                    w.close()
                except Exception:
                    pass
        close(p)
        appearances.reset_registry()
        art.invalidate_appearance()
        character.set_current(character.Character.from_dict(saved_char))

    finish()


if __name__ == "__main__":
    main()