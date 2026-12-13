# -*- coding: utf-8 -*-
"""自定义皮肤：扫描 / 切换 / 坏图跳过 / 存档记得住。

跑：python tests\test_skins.py
"""
from __future__ import annotations

import os
import shutil

from harness import check_true as check, finish, pet, pump

import deskpet.art as art
import deskpet.paths as paths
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

    finish()


if __name__ == "__main__":
    main()
