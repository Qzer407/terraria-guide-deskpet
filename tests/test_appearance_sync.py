# -*- coding: utf-8 -*-
"""角色外观同步：皮肤切换不丢自定义角色、外观缓存随角色失效、原版眼皮层。

跑：python tests\test_appearance_sync.py
"""
from __future__ import annotations

from harness import check_true as check, finish, pet, pump, close

import deskpet.art as art
import deskpet.character as character
import deskpet.player_rig as rig


def main():
    saved = character.current().to_dict()
    try:
        # 语音类型/音调随角色存档往返
        c = character.Character.default("ash", custom=True)
        c.voice_variant = 3
        c.voice_pitch = 0.45
        back = character.Character.from_dict(c.to_dict())
        check("语音类型随角色存档往返", back.voice_variant == 3, str(back.voice_variant))
        check("语音音调随角色存档往返", abs(back.voice_pitch - 0.45) < 1e-6, str(back.voice_pitch))
        bad = character.Character.from_dict({"voice_variant": 9, "voice_pitch": 5.0})
        check("非法语音类型回退 1", bad.voice_variant == 1, str(bad.voice_variant))
        check("音调夹紧到 [-1,1]", bad.voice_pitch == 1.0, str(bad.voice_pitch))

        # 原版眼皮层 15：第 2 行是闭眼
        lid = rig.eyelid_frame(0, 2, (239, 132, 90))
        check("原版眼皮层可加载", lid is not None and lid.getbbox() is not None,
              str(lid.getbbox() if lid else None))

        # 切内置皮肤不应把面板创建好的角色外观重置掉
        p = pet()
        try:
            draft = character.Character.default("ash", custom=True)
            draft.hair = 12
            draft.skin_variant = 4
            draft.name = "测试玩家"
            p.apply_character(draft)
            pump(p, 0.2)
            check("保存角色后回到玩家形态", p.form == "ash", p.form)
            p.switch_form("snow", announce=False)
            check("切霜色不丢发型", p.character.hair == 12, str(p.character.hair))
            check("切霜色不丢体型", p.character.skin_variant == 4, str(p.character.skin_variant))
            check("切霜色不丢角色名", p.character.name == "测试玩家", p.character.name)
            check("当前角色仍为自定义", character.current().custom is True)
            p.switch_form("ash", announce=False)
            check("切回玩家恢复自定义", p.character.hair == 12, str(p.character.hair))
        finally:
            close(p)

        # 外观缓存必须按外观分键，换发型/衣服色后不能复用上一版睡觉帧
        a = character.Character.default("ash", custom=True)
        a.hair = 1
        a.skin_variant = 0
        character.set_current(a)
        art.invalidate_appearance()
        sleep_a = art.sleeping_frame("ash", True).tobytes()

        b = character.Character.default("ash", custom=True)
        b.hair = 2
        b.skin_variant = 2
        b.colors["shirt_color"] = (20, 200, 80)
        character.set_current(b)
        art.invalidate_appearance()
        sleep_b = art.sleeping_frame("ash", True).tobytes()
        check("换外观后睡觉帧不复用旧缓存", sleep_a != sleep_b, "sleep bytes differ")
        check("睡觉帧缓存带外观 tag",
              any(key[-1] is not None for key in art._SLEEP_FRAMES),
              str(list(art._SLEEP_FRAMES)))

        # 自定义闭眼：眼皮层深色线应落在眼睛区域，且和睁眼帧不同
        closed = art.sleeping_frame("ash", True)
        opened = art.sleeping_frame("ash", False)
        hand_b = art.hand_tip(22)
        mouth_b = art.mouth_point()
        dark = [(x, y) for y in range(16, 27) for x in range(16, 25)
                if closed.getpixel((x, y))[3] > 0 and sum(closed.getpixel((x, y))[:3]) < 160]
        check("自定义闭眼有原版眼皮深色线", len(dark) >= 4, str(dark))
        check("自定义睁眼/闭眼帧不同", opened.tobytes() != closed.tobytes())
        check("手嘴锚点缓存按外观分键",
              any(key[-1] is not None for key in art._HANDS) and
              any(key[-1] is not None for key in art._MOUTHS),
              "hands=%d mouths=%d" % (len(art._HANDS), len(art._MOUTHS)))
        _ = hand_b, mouth_b
    finally:
        character.set_current(character.Character.from_dict(saved))
        art.invalidate_appearance()

    finish()


if __name__ == "__main__":
    main()
