# -*- coding: utf-8 -*-
"""玩家分层骨架 + 「皮肤」菜单：向导只是皮肤，工具动作走原版玩家手臂。

跑：python tests\test_player_rig.py
"""
from __future__ import annotations

from harness import check_true as check, finish, pet

import deskpet.art as art
import deskpet.player_rig as rig


def main():
    check("原版玩家贴图素材在", rig.available())

    pair = rig.base_layers(5)
    check("玩家分层返回 40x56 两层", pair is not None and
          pair[0].size == (40, 56) and pair[1].size == (40, 56))
    frame = art.frame(22, "ash")
    check("默认 22 帧是玩家骨架", frame.size == (40, 56) and frame.getbbox() is not None)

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

    # ---- 菜单文案：一级「皮肤」，向导/霜色/赤岩在皮肤子菜单 ----
    p = pet()
    labels = []
    for i in range(p.menu.index("end") + 1):
        try:
            labels.append(p.menu.entrycget(i, "label"))
        except Exception:
            pass
    check("一级菜单是「皮肤」", "皮肤" in labels and "配色" not in labels, str(labels[:6]))
    forms = [label for _key, label in art.all_forms() if not _key.startswith("skin:")]
    check("皮肤里有向导/霜色/赤岩", forms == ["向导", "霜色", "赤岩"], str(forms))

    finish()


if __name__ == "__main__":
    main()