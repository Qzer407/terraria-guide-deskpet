# -*- coding: utf-8 -*-
"""玩家分层骨架 + 「皮肤」菜单：向导只是皮肤，工具动作走原版玩家手臂。

跑：python tests\test_player_rig.py
"""
from __future__ import annotations

from harness import check_true as check, close, finish, pet

from PIL import Image
import deskpet.art as art
import deskpet.character as character
import deskpet.paths as paths
import deskpet.player_rig as rig


def _expected_body(src, size, mirror):
    k = size * 0.875 / 56.0
    w = max(1, int(round(40 * k)))
    h = max(1, int(round(56 * k)))
    im = src.resize((w, h), Image.NEAREST)
    if mirror:
        im = im.transpose(Image.FLIP_LEFT_RIGHT)
    canvas = Image.new("RGBA", (size, size), (0, 0, 0, 0))
    x = (size - w) // 2
    foot = int(round(2.0 * size / 64.0))
    canvas.alpha_composite(im, (x, size - h + foot))
    return canvas


def main():
    check("原版玩家贴图素材在", rig.available())

    pair = rig.base_layers(5)
    check("玩家分层返回 40x56 两层", pair is not None and
          pair[0].size == (40, 56) and pair[1].size == (40, 56))
    frame = art.frame(22, "ash")
    check("默认 22 帧是玩家骨架", frame.size == (40, 56) and frame.getbbox() is not None)

    # ---- 朝向基准：向导皮肤帧表原生朝左，Player_0 玩家分层原生朝右 ----
    saved_ch = character.current().to_dict()
    try:
        builtin = character.Character.default("ash")
        builtin.custom = False
        character.set_current(builtin)
        src0, native_right0 = art._frame_source(0, "ash")
        check("内置皮肤帧表原生朝左", native_right0 is False)
        check("内置皮肤朝左不镜像",
              art.render("ash", 0, size=96, flip=False).tobytes() ==
              _expected_body(src0, 96, False).tobytes())
        check("内置皮肤朝右才镜像",
              art.render("ash", 0, size=96, flip=True).tobytes() ==
              _expected_body(src0, 96, True).tobytes())

        custom = character.Character.default("ash")
        custom.custom = True
        custom.hair = 1
        custom.skin_variant = 0
        custom.male = True
        character.set_current(custom)
        src1, native_right1 = art._frame_source(0, "ash")
        check("自定义玩家分层原生朝右", native_right1 is True)
        check("自定义玩家朝右不镜像（模型反了修正）",
              art.render("ash", 0, size=96, flip=True).tobytes() ==
              _expected_body(src1, 96, False).tobytes())
        check("自定义玩家朝左才镜像",
              art.render("ash", 0, size=96, flip=False).tobytes() ==
              _expected_body(src1, 96, True).tobytes())
    finally:
        character.set_current(character.Character.from_dict(saved_ch))

    # 内置皮肤的工具骨架 = Player_0 朝右身体 + 朝右翻正后的向导头
    raw_head = Image.open(paths.GUIDE_SHEET).convert("RGBA").crop((0, 0, 40, 28))
    check("内置皮肤骨架的向导头已翻成朝右匹配 Player_0",
          rig._guide_head().tobytes() ==
          raw_head.transpose(Image.FLIP_LEFT_RIGHT).tobytes())

    # ---- 工具动作的姿势列：原版 useStyle 分段 ----
    check("斧 21 抬起", art.action_pose(21, axe=True) == 3, str(art.action_pose(21, axe=True)))
    check("斧 22 身前", art.action_pose(22, axe=True) == 4, str(art.action_pose(22, axe=True)))
    check("斧 23 身前", art.action_pose(23, axe=True) == 4, str(art.action_pose(23, axe=True)))
    check("斧 24 落下", art.action_pose(24, axe=True) == 5, str(art.action_pose(24, axe=True)))
    check("镐同斧分段", [art.action_pose(f, pick=True) for f in (21, 22, 23, 24)] == [3, 4, 4, 5])
    check("钓竿持握", art.action_pose(22, rod=True) == 5, str(art.action_pose(22, rod=True)))
    check("弓持握", art.action_pose(22, bow=True) == 5, str(art.action_pose(22, bow=True)))
    check("空手不覆盖", art.action_pose(22) is None, str(art.action_pose(22)))

    # ---- 内置皮肤共用玩家骨架，自定义皮肤退回自己的帧表 ----
    a = art.rig_frame(3, "ash")
    s = art.rig_frame(3, "snow")
    check("内置皮肤都出玩家帧", a is not None and s is not None)
    check("霜色与向导不同色", a.tobytes() != s.tobytes())
    check("自定义皮肤不套玩家骨架", art.rig_frame(3, "skin:example") is None)

    # ---- 工具渲染：朝左/朝右都能出图，且和前臂分层叠加后非空 ----
    for flip in (False, True):
        im = art.render("ash", 22, size=120, flip=flip, axe=True)
        check("斧 22 渲染非空 flip=%s" % flip, im.getbbox() is not None, str(im.size))

    # ---- 菜单文案：一级「皮肤」；子菜单：玩家/霜色/赤岩 → 我的外观 → 分隔线 → 创建外观… ----
    p = pet()
    labels = [e["label"] for e in p.menu.entries]
    check("一级菜单是「皮肤」", "皮肤" in labels and "配色" not in labels, str(labels[:6]))
    forms = [label for _key, label in art.all_forms() if not _key.startswith("skin:")]
    check("皮肤里有玩家/霜色/赤岩", forms == ["玩家", "霜色", "赤岩"], str(forms))
    skin_entry = next((e for e in p.menu.entries if e["label"] == "皮肤"), None)
    skin_menu = skin_entry.get("menu") if skin_entry else None
    skin_items = [(e["type"], e["label"]) for e in skin_menu.entries] if skin_menu else []
    check("皮肤子菜单：内置三款 + 我的外观",
          skin_items[:4] == [("radiobutton", "玩家"), ("radiobutton", "霜色"),
                             ("radiobutton", "赤岩"), ("command", "我的外观")],
          str(skin_items[:4]))
    check("我的外观后是分隔线与创建外观…",
          skin_items[4:] == [("separator", ""), ("command", "创建外观…")]
          and len(skin_items) == 6, str(skin_items[4:]))
    close(p)

    finish()


if __name__ == "__main__":
    main()