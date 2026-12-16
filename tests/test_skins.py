# -*- coding: utf-8 -*-
"""自定义皮肤：扫描 / 切换 / 坏图跳过 / 存档记得住。

跑：python tests\test_skins.py
"""
from __future__ import annotations

import os
import shutil

from harness import check_true as check, close, finish, pet, pump

import deskpet.art as art
import deskpet.character as character
import deskpet.paths as paths
import deskpet.player_rig as rig
import deskpet.skins as skins
from PIL import Image

SAMPLE = "skin:example"


def main():
    forms = dict(art.all_forms())
    print("[info] 配色表                        %s" % list(forms.items()))
    check("内置三个配色还在", all(k in forms for k in ("ash", "snow", "peach")))
    check("扫到了示例皮肤", SAMPLE in forms, str(list(forms)))
    check("皮肤显示名来自 skin.json", forms.get(SAMPLE) == "示例·青绿",
          str(forms.get(SAMPLE)))

    # ---- 皮肤真的能画出来，而且跟向导不是一张图 ----
    im_skin = art.render(SAMPLE, 0, size=80)
    im_ash = art.render("ash", 0, size=80)
    check("皮肤能渲染", im_skin.getbbox() is not None, str(im_skin.size))
    check("皮肤和向导不是同一张", im_skin.tobytes() != im_ash.tobytes())
    frame = art.frame(5, SAMPLE)
    check("皮肤的一帧还是 40x56", frame.size == (40, 56), str(frame.size))

    # ---- 菜单里换过去 / 换回来 ----
    p = pet()
    p.switch_form(SAMPLE)
    pump(p, 0.25)
    check("换到皮肤了", p.form == SAMPLE, p.form)
    check("换肤有过渡动作", p.mode == "transform", p.mode)
    p.switch_form("ash")
    pump(p, 1.0)
    check("能换回向导", p.form == "ash", p.form)

    # ---- 只有 1 帧的皮肤：所有动作都贴这一帧，不能崩 ----
    one = os.path.join(paths.SKINS, "_tmp_single")
    os.makedirs(one, exist_ok=True)
    try:
        Image.open(os.path.join(paths.SKINS, "example", "skin.png")).crop(
            (0, 0, 40, 56)).save(os.path.join(one, "skin.png"))
        art._SKIN_FORMS = None            # 重新扫
        p.switch_form("skin:_tmp_single")
        pump(p, 0.4)
        check("单帧皮肤也能换", p.form == "skin:_tmp_single", p.form)
        check("单帧皮肤走路不崩", art.frame(9, "skin:_tmp_single").getbbox() is not None)

        # ---- 尺寸不合规的皮肤要被跳过 ----
        bad = os.path.join(paths.SKINS, "_tmp_bad")
        os.makedirs(bad, exist_ok=True)
        Image.new("RGBA", (30, 30), (255, 0, 0, 255)).save(os.path.join(bad, "skin.png"))
        art._SKIN_FORMS = None
        keys = dict(art.all_forms())
        check("坏尺寸的皮肤被跳过", "skin:_tmp_bad" not in keys, str(list(keys)))
    finally:
        p.switch_form("ash")
        pump(p, 0.9)
        shutil.rmtree(one, ignore_errors=True)
        shutil.rmtree(os.path.join(paths.SKINS, "_tmp_bad"), ignore_errors=True)
        art._SKIN_FORMS = None

    # ---- 存档：皮肤 id 存得下、读得回 ----
    check("皮肤的 id 前缀固定", SAMPLE.split(":")[0] == "skin")
    check("form_ok 认这个 id", art.form_ok(SAMPLE))

    # ---- 文件夹皮肤的原版玩家分层档案：优先于 skin.png，走同一套 Player_* 合成 ----
    art.invalidate_skins()
    layered = "skin:player_example"
    forms2 = dict(art.all_forms())
    check("扫到玩家分层示例皮肤", layered in forms2, str(list(forms2)))
    check("分层皮肤标签来自 skin.json", forms2.get(layered) == "示例·玩家分层",
          str(forms2.get(layered)))
    prof = skins.profile(layered)
    check("分层皮肤读到 character 档案", isinstance(prof, character.Character),
          str(type(prof)))
    check("分层皮肤启用原版玩家分层", art._custom_active(layered) is True)
    got0 = art.frame(0, layered)
    exp0 = rig.character_frame(prof, 0, eye_frame=0)
    check("分层皮肤帧=原版分层合成", got0.tobytes() == exp0.tobytes())
    check("分层皮肤工具姿态有原版分层",
          art.rig_frame(3, layered) is not None)
    check("分层皮肤有独立嘴部锚点", art.mouth_point(layered) is not None)
    check("分层皮肤有独立手部锚点", art.hand_tip(22, layered) is not None)

    # 切换全局玩家角色不能污染文件夹皮肤外观
    saved = character.current().to_dict()
    try:
        other = character.Character.default("ash", custom=True).sanitize()
        other.colors["shirt_color"] = (250, 10, 10)
        character.set_current(other)
        art.invalidate_appearance()
        again = art.frame(0, layered)
        check("改面板角色不污染文件夹皮肤", again.tobytes() == exp0.tobytes())
    finally:
        character.set_current(character.Character.from_dict(saved))
        art.invalidate_appearance()

    # 霜色/赤岩工具姿态同样不能被全局自定义玩家外观覆盖
    def snow_rig():
        art.invalidate_appearance()
        im = art.rig_frame(3, "snow")
        return im.tobytes() if im is not None else None
    saved = character.current().to_dict()
    try:
        plain = character.Character.default("ash", custom=False).sanitize()
        character.set_current(plain)
        a = snow_rig()
        custom = character.Character.default("ash", custom=True).sanitize()
        custom.colors["shirt_color"] = (10, 240, 20)
        character.set_current(custom)
        b = snow_rig()
        check("霜色工具姿态不受面板角色影响", a is not None and a == b)
    finally:
        character.set_current(character.Character.from_dict(saved))
        art.invalidate_appearance()

    # 复用上面已创建的桌宠实例，避免多个隐藏 Tk root 的 PhotoImage 串根
    p.switch_form(layered)
    pump(p, 0.35)
    check("菜单能切到玩家分层文件夹皮肤", p.form == layered, p.form)
    check("切到分层皮肤后渲染正常", art.render(layered, 3, size=80).getbbox() is not None)
    p.switch_form("ash")
    pump(p, 0.2)
    close(p)

    finish()


if __name__ == "__main__":
    main()
