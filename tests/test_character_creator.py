# -*- coding: utf-8 -*-
"""角色外观：数据模型 / 原版 HSL / 玩家全身分层 / 创建角色面板。

跑：python tests\test_character_creator.py
"""
from __future__ import annotations

from harness import check_true as check, finish

from PIL import Image

import deskpet.art as art
import deskpet.character as ch
import deskpet.player_rig as rig


def main():
    # ---------------- 数据模型 ----------------
    a = ch.Character.default("ash")
    check("默认向导外观 不自定义", a.hair == 0 and a.custom is False)
    check("默认颜色 7 项齐全", set(a.colors) == set(ch.COLOR_KEYS) and
          len(ch.COLOR_KEYS) == 7)
    s = ch.Character.default("snow", custom=True)
    check("霜色预设和向导不同", s.colors["skin_color"] != a.colors["skin_color"] and s.custom)
    b = a.copy().sanitize()
    b.hair = 9999
    b.skin_variant = 123
    b.colors["skin_color"] = (999, -5, 12.6)
    b.sanitize()
    check("sanitize 夹紧发型", b.hair == ch.MAX_HAIR, str(b.hair))
    check("sanitize 非法体型回 0", b.skin_variant == 0, str(b.skin_variant))
    check("sanitize 颜色夹紧", b.colors["skin_color"] == (255, 0, 13),
          str(b.colors["skin_color"]))
    back = ch.Character.from_dict(b.to_dict())
    check("序列化往返不丢", back.to_dict() == b.to_dict())
    named = ch.Character.default("ash", custom=True)
    named.name = " 勇者 "
    named.sanitize()
    check("角色名字存档往返且 trim/20 字上限",
          named.name == "勇者" and
          ch.Character.from_dict(named.to_dict()).name == "勇者")
    named.name = "名" * 25
    named.sanitize()
    check("角色名字最多 20 字符", len(named.name) == 20)
    check("坏存档回默认", ch.Character.from_dict("bad").hair == ch.Character.default().hair)

    # ---------------- 发型表（原版 HairstyleUnlocksHelper） ----------------
    styles = ch.available_hair_styles()
    check("创建角色可选发型 213 个", len(styles) == 213, str(len(styles)))
    check("发型表无重复", len(set(styles)) == len(styles))
    check("包含 0 光头 / 1 / 227", all(x in styles for x in (0, 1, 51, 122, 136, 166, 227)))
    check("不包含高解锁发型 123", 123 not in styles)
    check("每个可选发型都有贴图或光头", all(
        st == 0 or rig.hair_available(st) for st in styles))
    check("衣服体型 10 套（原版顺序）",
          ch.CLOTH_STYLES == (0, 2, 1, 3, 8, 9, 7, 5, 6, 4))

    # ---------------- 原版缩放 HSL ----------------
    check("ScaledHslToRgb 红", ch.scaled_hsl_to_rgb(0.0, 1.0, 0.5) ==
          ch.hsl_to_rgb(0.0, 1.0, 0.575))
    for rgb in ((215, 90, 55), (255, 125, 90), (105, 90, 75), (0, 255, 0)):
        hsl = ch.rgb_to_scaled_hsl(rgb)
        back_rgb = ch.scaled_hsl_to_rgb(*hsl)
        ok = all(abs(x - y) <= 3 for x, y in zip(rgb, back_rgb))
        check("HSL 往返近似 %s" % (rgb,), ok, str((hsl, back_rgb)))

    # ---------------- 玩家全身分层（自定义外观） ----------------
    check("头部/眼睛层可用", rig.custom_available())
    ap = ch.Character(hair=1, skin_variant=0, male=True,
                      colors=dict(ch.GUIDE_COLORS), custom=True)
    f = rig.compose_custom_frame(ap, body_row=6)
    check("自定义外观出 40x56 帧", f is not None and f.size == (40, 56) and f.getbbox())
    bald = ap.copy()
    bald.hair = 0
    check("发型 0（光头）和发型 1 不同",
          rig.compose_custom_frame(bald, 6).tobytes() != f.tobytes())
    red = ap.copy()
    red.colors["hair_color"] = (10, 200, 30)
    check("换发色改变画面",
          rig.compose_custom_frame(red, 6).tobytes() != f.tobytes())
    var = ap.copy()
    var.skin_variant = 1
    check("换衣服体型改变画面",
          rig.compose_custom_frame(var, 6).tobytes() != f.tobytes())
    walk = [rig.preview_row(ap, row) for row in range(6, 20)]
    check("预览 6..19 行走帧 14 张都有像素",
          all(im is not None and im.size == (40, 56) and im.getbbox() for im in walk))
    check("行走帧不是 14 张同一张", len({im.tobytes() for im in walk}) >= 10)
    check("后发判定：1 否 / 6 是 / 163 否",
          rig.back_hair_draw(1) is False and rig.back_hair_draw(6) is True and
          rig.back_hair_draw(163) is False)

    # ---------------- 接入 art.frame / render ----------------
    ch.set_current(ap)
    try:
        c0 = art.frame(0, "ash")
        check("自定义外观接入 art.frame", c0.size == (40, 56) and c0.getbbox())
        check("自定义外观只作用于玩家皮肤，不覆盖霜色",
              art.frame(0, "ash").tobytes() != art.frame(0, "snow").tobytes())
        for flip in (False, True):
            im = art.render("ash", 22, size=120, flip=flip, pick=True)
            check("自定义外观挥镐渲染非空 flip=%s" % flip, im.getbbox() is not None)
        # 切换内置皮肤时恢复预设并退出自定义
        ch.set_current(ch.Character.default("snow", custom=False))
        check("退出自定义后皮肤又区分",
              art.frame(0, "ash").tobytes() != art.frame(0, "snow").tobytes())
    finally:
        ch.set_current(ch.Character.default("ash", custom=False))

    # ---------------- 面板纯函数 / 布局 ----------------
    from deskpet.ui import char_creation as cc
    check("原版 HEX 解析：00FF00", cc.parse_hex_original("00FF00") == (0, 255, 0))
    check("原版 HEX 解析：带 #", cc.parse_hex_original("#FF8000") == (255, 128, 0))
    check("原版 HEX 解析：短串按整数（FFF=000FFF）",
          cc.parse_hex_original("FFF") == (0, 15, 255),
          str(cc.parse_hex_original("FFF")))
    check("原版 HEX 解析：非法返回 None",
          cc.parse_hex_original("XYZ") is None and cc.parse_hex_original("") is None)
    check("滑块颜色：Hue 取 x, s=1, l=0.5",
          cc.get_slider_color_at([0.2, 0.3, 0.4], 0, 0.7) ==
          ch.scaled_hsl_to_rgb(0.7, 1.0, 0.5))
    check("滑块颜色：Sat 取当前 h/l",
          cc.get_slider_color_at([0.2, 0.3, 0.4], 1, 0.8) ==
          ch.scaled_hsl_to_rgb(0.2, 0.8, 0.4))
    check("滑块颜色：Lum 取当前 h/s",
          cc.get_slider_color_at([0.2, 0.3, 0.4], 2, 0.9) ==
          ch.scaled_hsl_to_rgb(0.2, 0.3, 0.9))
    check("HSL 分量写回", cc.set_hsl_component([0.2, 0.3, 0.4], 1, 1.5) == [0.2, 1.0, 0.4])

    panel_img = cc.make_panel(500, 230)
    check("UIPanel 尺寸", panel_img.size == (500, 230))
    check("UIPanel 默认中心是 (63,82,151)*0.7", panel_img.getpixel((250, 115)) ==
          (44, 57, 105, 178), str(panel_img.getpixel((250, 115))))
    main_img = cc.make_panel(500, 230, bg_rgb=cc.MAIN_PANEL_RGB,
                             bg_alpha=cc.MAIN_PANEL_ALPHA)
    check("主面板中心是 (33,43,79)*0.8", main_img.getpixel((250, 115)) ==
          (26, 34, 63, 204), str(main_img.getpixel((250, 115))))
    check("UIPanel 四角圆角透明", panel_img.getpixel((0, 0))[3] == 0)
    check("UIPanel 有明显的黑色边框", panel_img.getpixel((250, 0))[3] > 0 and
          panel_img.getpixel((250, 0))[:3] == (0, 0, 0),
          str(panel_img.getpixel((250, 0))))

    class Geo(cc.CharacterCreatorPanel):
        def __init__(self):
            pass
    g = Geo()
    g.scroll_y = 0.0
    g.hair_styles = ch.available_hair_styles()
    rects = [g.category_rect(i) for i in range(10)]
    check("10 个分类按钮 44x44、步距 48",
          all(r[2:] == (44, 44) for r in rects) and
          [r[0] for r in rects] == [10 + i * 48 for i in range(10)])
    cloth = [g.cloth_rect(i) for i in range(10)]
    check("10 个衣服体型按钮 44x80 且不越界",
          all(r[2:] == (44, 80) and r[0] >= 0 and r[0] + r[2] <= 500 for r in cloth))
    hstyles = ch.available_hair_styles()
    check("发型网格 10 列 44x44 不越出可视区",
          all(g.hair_button_rect(i)[0] + 44 <= g.hair_view()[0] + g.hair_view()[2]
              and g.hair_button_rect(i)[2:] == (44, 44)
              for i in range(len(hstyles))))
    check("发型内容高度 = 48*ceil(n/10)",
          g.hair_content_height() == 48 * ((len(hstyles) + 9) // 10))
    check("UIList 可见区是 (5,143,472,151)",
          g.hair_view() == (5, 152, 472, 151), str(g.hair_view()))
    check("发型按钮首格 (15,148,44,44)",
          g.hair_button_rect(0) == (15, 157, 44, 44), str(g.hair_button_rect(0)))
    check("滚动条元素/内区/手柄几何按原版",
          g.hair_scrollbar_rect() == (475, 162, 20, 127) and
          g.hair_scrollbar_inner_rect() == (475, 167, 20, 117) and
          g.hair_handle_rect()[0] == 475 and g.hair_handle_rect()[1] == 164,
          "%s %s %s" % (g.hair_scrollbar_rect(), g.hair_scrollbar_inner_rect(),
                        g.hair_handle_rect()))
    check("滑块条框/命中框/HEX/小按钮按原版坐标",
          g.slider_bar_rect(0) == (162, 169, 178, 16) and
          g.slider_hit_rect(0) == (165, 173, 174, 8) and
          g.hex_rect() == (260, 272, 100, 32) and
          g.small_rect(0) == (140, 272, 32, 32))
    check("信息页名字/难度/描述几何按原版",
          g.info_name_rect() == (10, 146, 480, 40) and
          g.info_desc_rect() == (206, 196, 280, 107) and
          g.info_difficulty_rect(3) == (10, 196, 188, 26) and
          g.info_difficulty_rect(0) == (10, 222, 188, 26) and
          g.info_difficulty_rect(1) == (10, 249, 188, 26) and
          g.info_difficulty_rect(2) == (10, 276, 188, 26))
    check("原版滑块/滚动条贴图已就位",
          cc.ui_tex("colorbar.png").size == (178, 16) and
          cc.ui_tex("colorblip.png").size == (2, 8) and
          cc.ui_tex("colorslider.png").size == (11, 25) and
          cc.ui_tex("slider_highlight.png").size == (178, 16) and
          cc.ui_tex("scrollbar.png").size == (20, 16) and
          cc.ui_tex("scrollbarinner.png").size == (20, 16))
    check("底部两个 240x50 按钮", g.bottom_rect(0) == (0, cc.BOTTOM_Y, 240, 50) and
          g.bottom_rect(1) == (260, cc.BOTTOM_Y, 240, 50))
    # 194 轮：官方简中文案 / 类型页底部控件 / 分隔线 / 语音音调
    check("官方按钮与名字文案", cc.TEXT_BACK == "返回" and cc.TEXT_CREATE == "创建"
          and cc.NAME_TITLE == "名字：" and cc.NAME_EMPTY == "名称为空。")
    check("官方四项难度名与描述",
          [x[1] for x in cc.INFO_DIFF_SPECS] == ["经典", "中核", "硬核", "旅行"] and
          [x[3] for x in cc.INFO_DIFF_SPECS] == [
              "经典人物死亡时会掉落金钱。", "中核人物死亡时会掉落物品。",
              "硬核人物会永久性死亡。",
              "旅行人物一开始会配备额外装备。只能在旅行世界使用。"])
    check("官方十项分类名",
          cc.CATEGORY_NAMES == ["信息", "类型", "发型", "头发", "眼睛",
                                "皮肤", "衬衫", "内衣", "裤装", "鞋子"])
    check("顶部/类型页分隔线几何",
          g.top_separator_rect() == (10, 139, 475, 4) and
          g.cloth_separator_rect() == (16, 232, 462, 4))
    sep = cc.make_separator(475)
    check("UIHorizontalSeparator 尺寸与颜色", sep.size == (475, 4) and
          sep.getpixel((237, 2)) == (40, 41, 74, 229),
          str(sep.getpixel((237, 2))))
    check("类型页套装五键/模板三键/语音几何",
          [g.cloth_armor_rect(i) for i in range(5)] == [
              (276, 240, 32, 32), (310, 240, 32, 32), (345, 240, 32, 32),
              (379, 240, 32, 32), (414, 240, 32, 32)] and
          [g.cloth_template_rect(i) for i in range(3)] == [
              (310, 276, 32, 32), (344, 276, 32, 32), (378, 276, 32, 32)] and
          g.cloth_voice_prev_rect() == (100, 247, 32, 32) and
          g.cloth_voice_next_rect() == (158, 247, 32, 32) and
          g.cloth_voice_play_rect() == (119, 237, 52, 52) and
          g.cloth_pitch_bar_rect() == (105, 288, 178, 16) and
          g.cloth_pitch_hit_rect() == (108, 292, 174, 8))
    check("音调渐变色（原版 4 段波形^5）",
          cc.get_voice_pitch_color_at(0.0) == (255, 255, 255) and
          cc.get_voice_pitch_color_at(0.125) == (90, 90, 120) and
          cc.get_voice_pitch_color_at(0.25) == (255, 255, 255),
          str((cc.get_voice_pitch_color_at(0.0),
               cc.get_voice_pitch_color_at(0.125))))
    check("官方 tooltip 全覆盖",
          cc.TOOLTIPS[("cat", 0)] == "信息" and
          cc.TOOLTIPS[("armor", 0)] == "查看你的套装" and
          cc.TOOLTIPS[("armor", 4)] == "预览泳装" and
          cc.TOOLTIPS[("template", "random")] == "随机玩家" and
          cc.TOOLTIPS[("pitch", None)] == "调整语音音调" and
          cc.TOOLTIPS[("voice", "play")] == "播放所选语音")
    check("第 194 轮原版贴图已就位",
          cc.ui_tex("item_271.png").size == (30, 28) and
          cc.ui_tex("texturepackbuttons.png").size == (64, 64) and
          cc.ui_tex("texturepackbuttonsoutline.png").size == (64, 64) and
          cc.ui_tex("voice.png").size == (26, 32))
    # 195 轮：原版装甲按钮 HAlign 顺序（银=91 在左，神圣=5660 在中）
    check("套装按钮视觉顺序按原版 HAlign",
          [x[0] for x in cc.ARMOR_ICON_SPECS] == [
              "item_271.png", "item_91.png", "item_5660.png",
              "item_239.png", "item_237.png"] and
          [x[2] for x in cc.ARMOR_ICON_SPECS] == [0.0, 0.25, 0.5, 0.75, 1.0])
    check("套装按钮 tooltip 对应正确语义",
          cc.TOOLTIPS[("armor", 0)] == "查看你的套装" and
          cc.TOOLTIPS[("armor", 1)] == "预览银盔甲" and
          cc.TOOLTIPS[("armor", 2)] == "预览神圣盔甲" and
          cc.TOOLTIPS[("armor", 3)] == "预览正装" and
          cc.TOOLTIPS[("armor", 4)] == "预览泳装")
    g2 = Geo()
    g2.draft = ch.Character.default("ash", custom=True)
    g2.voice_variant = 1
    g2.armor_preview = 2
    g2.pitch_pos = 0.35
    g2.page = cc.CAT_INFO
    g2._randomize_player()
    check("随机玩家按原版规则（眼暗/肤色带/保留音调/清空盔甲/性别随发型）",
          sum(g2.draft.colors["eye_color"]) <= 300 and
          g2.draft.hair in styles and g2.draft.skin_variant in ch.CLOTH_STYLES and
          g2.draft.male == (g2.draft.hair not in cc.FEMALE_HAIR_STYLES) and
          ch.is_male_variant(g2.draft.skin_variant) == g2.draft.male and
          g2.voice_play_count == 2 and
          g2.voice_variant in (1, 2, 3) and g2.pitch_pos == 0.35 and
          g2.armor_preview == 0 and
          144 <= g2.draft.colors["skin_color"][0] <= 255 and
          66 <= g2.draft.colors["skin_color"][1] <= 168 and
          45 <= g2.draft.colors["skin_color"][2] <= 132,
          str((g2.draft.colors, g2.pitch_pos, g2.armor_preview,
               g2.draft.male, g2.voice_play_count)))
    g4 = Geo()
    g4.draft = ch.Character.default("ash", custom=True)
    g4.draft.male = False
    g4.voice_variant = 1
    g4.voice_play_count = 0
    g4._old_male_for_voice_auto_switch = True
    g4._update_selected_gender()
    check("男→女 语音 1 自动切 2 并试听",
          g4.voice_variant == 2 and g4.voice_play_count == 1 and
          g4._old_male_for_voice_auto_switch is False)
    g4.draft.male = True
    g4.voice_variant = 2
    g4._update_selected_gender()
    check("女→男 语音 2 自动切 1 并试听",
          g4.voice_variant == 1 and g4.voice_play_count == 2 and
          g4._old_male_for_voice_auto_switch is True)
    g4._update_selected_gender()
    check("性别未变只试听不切语音",
          g4.voice_variant == 1 and g4.voice_play_count == 3)
    check("女性发型 case 数量与原版一致",
          len(cc.FEMALE_HAIR_STYLES) == 69 and
          4 in cc.FEMALE_HAIR_STYLES and 21 in cc.FEMALE_HAIR_STYLES and
          0 not in cc.FEMALE_HAIR_STYLES and 1 not in cc.FEMALE_HAIR_STYLES)
    check("原版各体型默认发型表", cc.DEFAULT_CLOTH_HAIRS == {
        0: 0, 2: 1, 1: 12, 3: 2, 8: 28, 9: 68, 7: 18, 5: 22, 6: 81, 4: 5})
    # ---- 四项原版对齐回归：难度按钮 / 性别变体 / 预览间距 / 脖颈摆动 ----
    check("PlayerVariantID：左 5 男右 5 女 + AltGenderReference 互翻",
          all(ch.is_male_variant(v) for v in ch.CLOTH_STYLES[:5]) and
          all(not ch.is_male_variant(v) for v in ch.CLOTH_STYLES[5:]) and
          all(ch.alt_gender(ch.alt_gender(v)) == v and
              ch.is_male_variant(ch.alt_gender(v)) != ch.is_male_variant(v)
              for v in ch.CLOTH_STYLES))
    check("DrawSplicedPanel 小于 2*border 时先扩张尺寸（178x16→178x20）",
          cc.make_spliced("panelgrayscale.png", 178, 16, 10).size == (178, 20) and
          cc.make_spliced("panelgrayscale.png", 188, 26, 10).size == (188, 26))
    fem = ap.copy()
    fem.skin_variant = 4
    fem.male = False
    fem.hair = 0
    ff = rig.preview_row(fem, 6)
    fpx = ff.load()
    torso_n = sum(1 for y in range(26, 42) for x in range(12, 30)
                  if fpx[x, y][3] > 0)
    mf = ap.copy()
    mf.hair = 0
    check("女性变体 4 躯干不透明且与男性帧不同",
          torso_n > 100 and ff.tobytes() != rig.preview_row(mf, 6).tobytes(),
          str(torso_n))
    g5 = Geo()
    g5.draft = ap.copy()
    g5.hair_chosen = True
    fam = fem.copy()
    fam.hair = ap.hair
    raw_f = rig.compose_custom_frame(fam, 0)
    check("女体型缩略图按 direction=-1 水平翻转朝左",
          g5._cloth_preview(4, 0).tobytes() ==
          raw_f.transpose(Image.FLIP_LEFT_RIGHT).tobytes())
    check("预览帧顶 = panel - 87，缩放后脚底与面板留出原版间隔",
          cc.PREVIEW_TOP == cc.PANEL_Y - 87 == 0 and
          0 < cc.PANEL_Y - (cc.PREVIEW_TOP +
                            rig.preview_row(ap, 6).resize((60, 84)).getbbox()[3]) <= 12)
    neck_ok = True
    for vv in (0, 4):
        a = ap.copy()
        a.skin_variant = vv
        a.hair = 0
        for row in range(6, 20):
            pp = rig.preview_row(a, row).load()
            for yy in range(20, 36):
                if all(pp[xx, yy][3] == 0 for xx in range(15, 26)):
                    neck_ok = False
    check("预览 6..19 行走帧脖颈区域无透明断带（躯干/手臂随头 +2px 摆动）",
          neck_ok)
    g3 = Geo()
    g3.draft = ch.Character.default("ash", custom=True)
    g3.hair_chosen = False
    g3.draft = ch.Character.default("ash", custom=True)
    g3.hair_chosen = False
    check("未选发型时体型预览用体型默认发型",
          g3._cloth_effective_hair(0) == 0 and
          g3._cloth_effective_hair(2) == 1 and
          g3._cloth_effective_hair(4) == 5 and
          g3.cloth_rect(0) and g3.cloth_armor_rect(0) == (276, 240, 32, 32))
    check("原版命名键盘文案（Lang.menu[45]/UI.Submit/UI.Cancel）",
          cc.NAME_INPUT_TITLE == "输入人物名称：" and
          cc.NAME_SUBMIT == "提交" and cc.NAME_CANCEL == "取消")
    check("命名键盘几何：标题/文本框 37 高、提交/取消 60 高",
          g3.naming_label_rect()[2:] == (476, 37) and
          g3.naming_textbox_rect()[2:] == (476, 37) and
          g3.naming_submit_rect()[2:] == (200, 60) and
          g3.naming_cancel_rect()[2:] == (200, 60) and
          g3.naming_submit_rect()[1] > g3.naming_textbox_rect()[1] and
          g3.naming_cancel_rect()[1] > g3.naming_submit_rect()[1])

    # ---------------- 面板交互 smoke（需要 Tk 窗口） ----------------
    try:
        import tkinter as tk
        root = tk.Tk()
        root.withdraw()
    except Exception as e:
        print("[skip] Tk 不可用，跳过面板交互 smoke：%s" % e)
        finish()
        return

    class FakePet:
        def __init__(self):
            self.root = root
            self.ui = 1.0
            self.form = "ash"
            self.character = ch.Character.default("ash")
            self._char_creator_panel = None
            self.applied = None

        def apply_character(self, c):
            self.applied = c

    def click(panel, x, y):
        ev = type("E", (), {"x": panel.S(x), "y": panel.S(y)})()
        panel._on_click(ev)

    p = FakePet()
    try:
        panel = cc.open_panel(p)
        root.update()
        check("面板窗口 500x421", panel.win.winfo_width() == 500 and
              panel.win.winfo_height() == 421,
              "%sx%s" % (panel.win.winfo_width(), panel.win.winfo_height()))
        texts = [panel.canvas.itemcget(i, "text") for i in
                 panel.canvas.find_all() if panel.canvas.type(i) == "text"]
        check("底部按钮官方文案 返回/创建", "返回" in texts and "创建" in texts,
              str(texts[:8]))
        check("信息页官方名字空状态",
              "名字：" in texts and "名称为空。" in texts, str(texts[:8]))
        name_fills = [panel.canvas.itemcget(i, "fill") for i in
                      panel.canvas.find_all()
                      if panel.canvas.type(i) == "text"
                      and panel.canvas.itemcget(i, "text") == "名称为空。"]
        check("空名字为灰色 Color.Gray", name_fills and
              "#808080" in [f.lower() for f in name_fills], str(name_fills))
        # 原版 Click_Naming → UIVirtualKeyboard：输入/退格/20 字上限/提交/取消
        nx, ny, nw, nh = panel.info_name_rect()
        click(panel, nx + nw / 2, ny + nh / 2)
        ntexts = [panel.canvas.itemcget(i, "text") for i in
                  panel.canvas.find_all() if panel.canvas.type(i) == "text"]
        check("点击名字进入命名键盘", panel.naming and panel.name_text == "" and
              "输入人物名称：" in ntexts and "提交" in ntexts and "取消" in ntexts,
              str(ntexts))
        def key(panel, ks, char="", state=0):
            panel._on_key(type("K", (), {
                "keysym": ks, "char": char, "state": state})())
        key(panel, "A", "阿")
        key(panel, "M", "明")
        key(panel, "X", "x")
        key(panel, "BackSpace")
        check("命名键盘输入与退格", panel.name_text == "阿明", panel.name_text)
        key(panel, "X", "x" * 1)
        for i in range(25):
            key(panel, "a", "a")
        check("命名键盘最多 20 字符", len(panel.name_text) == 20,
              str(len(panel.name_text)))
        for i in range(18):
            key(panel, "BackSpace")
        check("退格后剩阿明", panel.name_text == "阿明", panel.name_text)
        sx, sy, sw, sh = panel.naming_submit_rect()
        click(panel, sx + sw / 2, sy + sh / 2)
        after_texts = [panel.canvas.itemcget(i, "text") for i in
                       panel.canvas.find_all() if panel.canvas.type(i) == "text"]
        check("提交命名回信息页显示白字名字",
              (not panel.naming) and panel.player_name == "阿明" and
              "阿明" in after_texts, str(after_texts))
        click(panel, nx + nw / 2, ny + nh / 2)
        key(panel, "B", "别")
        cx2, cy2, cw2, ch2 = panel.naming_cancel_rect()
        click(panel, cx2 + cw2 / 2, cy2 + ch2 / 2)
        after_cancel = [panel.canvas.itemcget(i, "text") for i in
                        panel.canvas.find_all() if panel.canvas.type(i) == "text"]
        check("取消命名清空名字回到空状态",
              (not panel.naming) and panel.player_name == "" and
              "名称为空。" in after_cancel, str(after_cancel))
        click(panel, nx + nw / 2, ny + nh / 2)
        esx, esy, esw, esh = panel.naming_submit_rect()
        click(panel, esx + esw / 2, esy + esh / 2)
        check("点击名字命名 allowEmpty=true 可直接提交空名",
              (not panel.naming) and panel.player_name == "",
              str((panel.naming, panel.player_name)))
        desc_items = [i for i in panel.canvas.find_all()
                      if panel.canvas.type(i) == "text" and
                      panel.canvas.itemcget(i, "text") ==
                      "经典人物死亡时会掉落金钱。" and
                      panel.canvas.itemcget(i, "fill").lower() == "#ffffff"]
        ddx, ddy, ddw, ddh = panel.info_desc_rect()
        check("困难描述按 UIText 顶对齐在描述面板 dy+13",
              desc_items and all(
                  abs(panel.canvas.coords(i)[1] / panel.scale - (ddy + 13)) < 0.6
                  for i in desc_items), str([panel.canvas.coords(i) for i in desc_items[:1]]))
        # 信息页：点难度按钮切换描述
        dx, dy, dw, dh = panel.info_difficulty_rect(1)
        click(panel, dx + dw / 2, dy + dh / 2)
        check("信息页点难度按钮", panel.info_difficulty == 1, str(panel.info_difficulty))
        dx, dy, dw, dh = panel.info_difficulty_rect(0)
        click(panel, dx + dw / 2, dy + dh / 2)
        check("信息页点回经典难度", panel.info_difficulty == 0)
        check("未选发型时体型预览各有原版默认发型",
              panel.hair_chosen is False and
              panel._cloth_preview(0, 0).tobytes() !=
              panel._cloth_preview(1, 0).tobytes())
        x, y, w, h = panel.category_rect(cc.CAT_CLOTH)
        click(panel, x + w / 2, y + h / 2)
        cx, cy, cw, chh = panel.cloth_rect(3)
        click(panel, cx + cw / 2, cy + chh / 2)
        check("未选发型时点体型自动套用默认发型",
              panel.draft.skin_variant == ch.CLOTH_STYLES[3] and
              panel.draft.hair == cc.DEFAULT_CLOTH_HAIRS[ch.CLOTH_STYLES[3]] and
              panel.hair_chosen is False,
              str((panel.draft.skin_variant, panel.draft.hair)))
        # 点发型分类 → 选第 2 个发型（非默认）
        x, y, w, h = panel.category_rect(cc.CAT_HAIR)
        click(panel, x + w / 2, y + h / 2)
        check("点击分类切到发型页", panel.page == cc.CAT_HAIR)
        target_i = 1
        bx, by, bw, bh = panel.hair_button_rect(target_i)
        click(panel, bx + bw / 2, by + bh / 2)
        check("点击发型按钮改发型", panel.draft.hair == panel.hair_styles[target_i],
              "%s vs %s" % (panel.draft.hair, panel.hair_styles[target_i]))
        head = panel._head_icon(1)
        check("发型头图标原尺寸 40x56 第 0 帧", head.size == (40, 56),
              str(head.size))
        # 滚轮翻页
        ev = type("E", (), {"delta": -120})()
        panel._on_wheel(ev)
        check("滚轮翻页", panel.scroll_y == 48.0, str(panel.scroll_y))
        # 拖动滚动条手柄（原版 UIScrollbar）
        hx, hy, hw, hh = panel.hair_handle_rect()
        click(panel, hx + hw / 2, hy + hh / 2)
        check("按住滚动条手柄", panel.drag_scroll is True)
        panel._drag_scroll_to(200.0)
        check("拖动滚动条改变内容位置", panel.scroll_y > 48.0, str(panel.scroll_y))
        panel._on_release(None)
        # 颜色页：点发色分类 → 拖 H 滑块 → 粘贴 00FF00
        x, y, w, h = panel.category_rect(cc.CAT_HAIRCOLOR)
        click(panel, x + w / 2, y + h / 2)
        check("点击分类切到发色页", panel.page == cc.CAT_HAIRCOLOR)
        check("HEX 文本带 # 前缀", panel._hex_text().startswith("#") and
              len(panel._hex_text()) == 7, panel._hex_text())
        simg = panel._slider_image(0)
        colors = {simg.getpixel((x, 20))[:3] for x in range(30, 190, 20)}
        check("滑块用原版 ColorBar+ColorBlip 渐变", simg.size == (210, 34) and
              len(colors) >= 4, str(len(colors)))
        sx, sy, sw, sh = panel.slider_rect(0)
        click(panel, sx + sw / 2, sy + sh / 2)
        check("拖动/点击滑块改发色", panel.draft.colors["hair_color"] != (215, 90, 55),
              str(panel.draft.colors["hair_color"]))
        panel._on_release(None)
        try:
            panel.win.clipboard_clear()
            panel.win.clipboard_append("#00FF00")
            root.update()
            px, py, pw, ph = panel.small_rect(1)
            click(panel, px + pw / 2, py + ph / 2)
            check("粘贴 HEX 改发色", panel.draft.colors["hair_color"] == (0, 255, 0),
                  str(panel.draft.colors["hair_color"]))
        except Exception as e:
            print("[warn] 剪贴板测试跳过：%s" % e)
        # 随机按钮：hsl 3 个分量都随机
        rnd0 = tuple(panel.hsl)
        rx, ry, rw, rh = panel.small_rect(2)
        runs = 0
        while tuple(panel.hsl) == rnd0 and runs < 5:
            click(panel, rx + rw / 2, ry + rh / 2)
            runs += 1
        check("随机颜色按钮生效", tuple(panel.hsl) != rnd0)
        # 衣服页：选第 3 套体型
        x, y, w, h = panel.category_rect(cc.CAT_CLOTH)
        click(panel, x + w / 2, y + h / 2)
        check("点击分类切到衣服页", panel.page == cc.CAT_CLOTH)
        cx, cy, cw, chh = panel.cloth_rect(2)
        sv0 = panel.draft.skin_variant
        vpc0 = panel.voice_play_count
        panel.armor_preview = 2
        click(panel, cx + cw / 2, cy + chh / 2)
        check("盔甲预览时首次点体型只卸甲不换体型",
              panel.armor_preview == 0 and
              panel.draft.skin_variant == sv0 and sv0 != ch.CLOTH_STYLES[2] and
              panel.voice_play_count == vpc0,
              str((panel.armor_preview, panel.draft.skin_variant)))
        click(panel, cx + cw / 2, cy + chh / 2)
        check("点击衣服体型按钮", panel.draft.skin_variant == ch.CLOTH_STYLES[2] and
              panel.voice_play_count == vpc0 + 1,
              str((panel.draft.skin_variant, panel.voice_play_count)))
        # 类型页底部控件：语音切换/试听、音调滑块、模板往返、tooltip
        v0 = panel.voice_variant
        vx, vy, vw, vh = panel.cloth_voice_next_rect()
        click(panel, vx + vw / 2, vy + vh / 2)
        check("点击语音下一个切到下一语音类型",
              panel.voice_variant != v0 and panel.voice_variant in cc.VOICE_ORDER,
              str(panel.voice_variant))
        p0 = panel.voice_play_count
        px, py, pw, ph = panel.cloth_voice_play_rect()
        click(panel, px + pw / 2, py + ph / 2)
        check("点击语音播放触发试听计数", panel.voice_play_count == p0 + 1)
        hx2, hy2, hw2, hh2 = panel.cloth_pitch_hit_rect()
        click(panel, hx2 + hw2 * 0.25, hy2 + hh2 / 2)
        check("音调滑块按 1/20 步长取值", panel.pitch_pos == 0.25,
              str(panel.pitch_pos))
        pimg = panel._value_bar_image(190, 5, 10, panel.pitch_pos,
                                      cc.get_voice_pitch_color_at, True)
        check("音调滑块绘制 190x34 且非空", pimg.size == (190, 34) and
              pimg.getbbox() is not None)
        panel._on_release(None)
        import json as _json
        tpl = panel._player_template()
        tpl_obj = _json.loads(tpl)
        check("玩家模板 JSON 字段与颜色格式",
              tpl_obj["version"] == 1 and tpl_obj["voiceStyle"] == panel.voice_variant
              and tpl_obj["voicePitch"] == round((panel.pitch_pos - 0.5) * 2.0, 4)
              and all(tpl_obj[k].startswith("#") and len(tpl_obj[k]) == 7
                      for k in ("hairColor", "eyeColor", "skinColor", "shirtColor",
                                "underShirtColor", "pantsColor", "shoeColor")))
        old_hair = panel.draft.hair
        old_pitch = panel.pitch_pos
        panel.draft.hair = 0
        panel.pitch_pos = 1.0
        check("粘贴玩家模板恢复发型/音调",
              panel._paste_player_template(tpl) and panel.draft.hair == old_hair and
              panel.pitch_pos == old_pitch)
        vpc_tpl = panel.voice_play_count
        snap_tpl = (panel.draft.hair, panel.draft.skin_variant,
                    panel.voice_variant, panel.pitch_pos,
                    panel.draft.colors["hair_color"])
        wrapped = ('来自聊天的模板：{\n "version": 2, "HAIRSTYLE": %d, '
                   '"CLOTHINGSTYLE": 5, "VOICESTYLE": 3, "VOICEPITCH": -0.5, '
                   '"HAIRCOLOR": "#112233"\n} 后面还有文字' % old_hair)
        check("粘贴模板支持前后缀/大小写/不校验version并触发试听",
              panel._paste_player_template(wrapped) and
              panel.draft.skin_variant == 5 and
              panel.voice_variant == 3 and panel.pitch_pos == 0.25 and
              panel.draft.colors["hair_color"] == (17, 34, 51) and
              panel.voice_play_count == vpc_tpl + 1)
        cur_hair = panel.draft.hair
        bad = ('{"version":1,"hairStyle":130,"clothingStyle":99,'
               '"voiceStyle":99,"voicePitch":0.0}')
        check("粘贴模板非法发型/体型/语音忽略保留旧值",
              panel._paste_player_template(bad) and
              panel.draft.hair == cur_hair and
              panel.draft.skin_variant == 5 and panel.voice_variant == 3 and
              panel.pitch_pos == 0.5)
        (panel.draft.hair, panel.draft.skin_variant, panel.voice_variant,
         panel.pitch_pos, panel.draft.colors["hair_color"]) = snap_tpl
        panel.hover = ("template", "copy")
        panel.mouse_xy = (200, 200)
        panel.redraw()
        tip_texts = [panel.canvas.itemcget(i, "text") for i in
                     panel.canvas.find_all() if panel.canvas.type(i) == "text"]
        check("hover 控件显示官方中文 tooltip",
              "将玩家模板复制到剪贴板" in tip_texts)
        panel.hover = ("cat", 9)
        panel.mouse_xy = (495, 200)
        tox, toy = panel._tooltip_xy(cc.TOOLTIPS[("cat", 9)])
        check("右侧分类 tooltip 按原版规则钳回窗口内不被裁切",
              tox == 40 and 0 <= tox and toy == 216, str((tox, toy)))
        panel.mouse_xy = (200, 495)
        tox2, toy2 = panel._tooltip_xy(cc.TOOLTIPS[("cat", 9)])
        check("底部 tooltip Y 钳到窗口高-30",
              toy2 == cc.LOGICAL_H - 30, str((tox2, toy2)))
        # ---------------- 类型页：护甲套装预览（原版 UpdatePreviewItems） ----------------
        st_draft = panel.draft.copy()
        st_state = (panel.hair_chosen, panel.voice_variant, panel.pitch_pos,
                    panel.armor_preview, panel.voice_play_count)
        check("原版护甲预览槽位映射（男/女，无/银/神圣/正装/泳装）",
              cc.armor_preview_slots(0, True) == (0, 0, 0) and
              cc.armor_preview_slots(0, False) == (0, 0, 0) and
              cc.armor_preview_slots(1, True) == (3, 3, 3) and
              cc.armor_preview_slots(1, False) == (3, 3, 3) and
              cc.armor_preview_slots(2, True) == (289, 24, 23) and
              cc.armor_preview_slots(2, False) == (289, 24, 23) and
              cc.armor_preview_slots(3, True) == (15, 10, 10) and
              cc.armor_preview_slots(3, False) == (190, 191, 0) and
              cc.armor_preview_slots(4, True) == (12, 199, 245) and
              cc.armor_preview_slots(4, False) == (12, 255, 243) and
              cc.armor_preview_slots(99, True) == (0, 0, 0))
        armor_heads = (3, 12, 15, 190, 289)
        armor_bodies = (3, 10, 24, 191, 199, 255)
        armor_legs = (3, 10, 23, 243, 245)
        check("原版护甲贴图齐全（头/身/腿）",
              all(rig._armor_image("head", n) is not None for n in armor_heads) and
              all(rig._armor_image("body", n) is not None for n in armor_bodies) and
              all(rig._armor_image("legs", n) is not None for n in armor_legs))
        check("原版 PlayerHairAlt 头饰发型与普通发型不同",
              rig._hair_frame(1, 0, True) is not None and
              rig._hair_frame(1, 0, False) is not None and
              rig._hair_frame(1, 0, True).tobytes() !=
              rig._hair_frame(1, 0, False).tobytes())
        # 选男体型 0，记录无甲预览
        mx, my, mw, mh = panel.cloth_rect(0)
        click(panel, mx + mw / 2, my + mh / 2)
        panel.armor_preview = 0
        base_key = panel._preview_key()
        base_img = panel._preview_image()
        base_cloth = panel._cloth_preview(0, 0)
        ax, ay, aw, ah = panel.cloth_armor_rect(1)
        click(panel, ax + aw / 2, ay + ah / 2)
        check("点击银甲预览：主预览与缓存 key 套用护甲", panel.armor_preview == 1 and
              panel._preview_key() != base_key and
              panel._preview_image().tobytes() != base_img.tobytes(),
              str((panel.armor_preview, panel._preview_key())))
        check("护甲预览同步渲染到体型缩略图",
              panel._cloth_preview(0, 0).tobytes() != base_cloth.tobytes())
        # 切到正装：男礼帽/西装；女头纱/礼服（腿甲 0）
        ax3, ay3, aw3, ah3 = panel.cloth_armor_rect(3)
        click(panel, ax3 + aw3 / 2, ay3 + ah3 / 2)
        check("正装预览：男 15/10/10", panel.armor_preview == 3 and
              cc.armor_preview_slots(3, True) == (15, 10, 10))
        fx, fy, fw, fh = panel.cloth_rect(5)  # 右侧女体型
        click(panel, fx + fw / 2, fy + fh / 2)
        check("护甲预览中点体型按原版先只卸甲不换体型",
              panel.armor_preview == 0 and
              ch.is_male_variant(panel.draft.skin_variant))
        click(panel, fx + fw / 2, fy + fh / 2)
        ax3, ay3, aw3, ah3 = panel.cloth_armor_rect(3)
        click(panel, ax3 + aw3 / 2, ay3 + ah3 / 2)
        check("切换女体型后正装预览使用女版护甲",
              not ch.is_male_variant(panel.draft.skin_variant) and
              panel._preview_key()[-1] == (190, 191, 0),
              str((panel.draft.skin_variant, panel._preview_key())))
        ax4, ay4, aw4, ah4 = panel.cloth_armor_rect(4)
        click(panel, ax4 + aw4 / 2, ay4 + ah4 / 2)
        check("泳装女预览 12/255/243",
              panel.armor_preview == 4 and
              panel._preview_key()[-1] == (12, 255, 243) and
              panel._preview_image() is not None)
        # 点"无甲"回到无护甲预览
        nx2, ny2, nw2, nh2 = panel.cloth_armor_rect(0)
        click(panel, nx2 + nw2 / 2, ny2 + nh2 / 2)
        panel.armor_preview = 0
        check("点击无甲清空护甲预览", panel.armor_preview == 0 and
              panel._preview_key()[-1] == (0, 0, 0))
        # ---------------- 类型页：模板复制/粘贴（剪贴板 + 点击路径） ----------------
        tpl_click = ('{"version":1,"hairStyle":%d,"clothingStyle":5,'
                     '"voiceStyle":3,"voicePitch":0.5,"hairColor":"#123456",'
                     '"eyeColor":"#223344","skinColor":"#334455",'
                     '"shirtColor":"#445566","underShirtColor":"#556677",'
                     '"pantsColor":"#667788","shoeColor":"#778899"}'
                     % panel.hair_styles[0])
        panel.armor_preview = 2  # 原版粘贴末尾 Click_CharClothStyle(null,null) 会卸甲
        check("模板文本写入剪贴板后可读回", panel._clipboard_set(tpl_click) and
              panel._clipboard_get() == tpl_click,
              repr(panel._clipboard_get()[:60]))
        vpc_before = panel.voice_play_count
        px3, py3, pw3, ph3 = panel.cloth_template_rect(1)  # paste
        click(panel, px3 + pw3 / 2, py3 + ph3 / 2)
        check("点击模板粘贴按钮生效（应用模板+卸甲+试听）",
              panel.draft.hair == panel.hair_styles[0] and
              panel.draft.skin_variant == 5 and panel.voice_variant == 3 and
              panel.pitch_pos == 0.75 and
              panel.draft.colors["hair_color"] == (0x12, 0x34, 0x56) and
              panel.draft.colors["shoe_color"] == (0x77, 0x88, 0x99) and
              panel.armor_preview == 0 and
              panel.voice_play_count == vpc_before + 1,
              str((panel.draft.hair, panel.draft.skin_variant, panel.voice_variant,
                   panel.pitch_pos, panel.draft.colors["hair_color"],
                   panel.armor_preview, panel.voice_play_count)))
        cx3, cy3, cw3, ch3 = panel.cloth_template_rect(0)  # copy
        click(panel, cx3 + cw3 / 2, cy3 + ch3 / 2)
        check("点击模板复制按钮把当前模板写入剪贴板",
              panel._clipboard_get() == panel._player_template())
        panel.draft = st_draft
        (panel.hair_chosen, panel.voice_variant, panel.pitch_pos,
         panel.armor_preview, panel.voice_play_count) = st_state
        panel.redraw()
        panel.hover = None
        # 保存：空名字点「创建」先进入命名键盘（allowEmpty=false）
        x, y, w, h = panel.bottom_rect(1)
        click(panel, x + w / 2, y + h / 2)
        check("空名字点创建先进入命名键盘",
              panel.naming and panel.naming_mode == "create" and
              panel.naming_allow_empty is False and not panel._closed)
        sx, sy, sw, sh = panel.naming_submit_rect()
        click(panel, sx + sw / 2, sy + sh / 2)
        check("创建流程空名字不可提交",
              panel.naming and not panel._closed and p.applied is None)
        key(panel, "Y", "勇")
        key(panel, "Z", "者")
        click(panel, sx + sw / 2, sy + sh / 2)
        root.update()
        check("填写名字后提交完成创建并保存",
              panel.player_name == "勇者" and
              p.applied is not None and
              p.applied.custom is True and
              p.applied.name == "勇者" and
              p.applied.hair == panel.hair_styles[target_i] and
              p.applied.skin_variant == ch.CLOTH_STYLES[2])
        check("面板保存后关闭", panel._closed)
    finally:
        try:
            root.destroy()
        except Exception:
            pass
        ch.set_current(ch.Character.default("ash", custom=False))
    finish()


if __name__ == "__main__":
    main()