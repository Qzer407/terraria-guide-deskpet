# -*- coding: utf-8 -*-
"""角色外观同步：皮肤切换不丢自定义角色、外观缓存随角色失效、原版眼皮层。

跑：python tests\test_appearance_sync.py
"""
from __future__ import annotations

import os

from harness import check_true as check, finish, pet, pump, close

import deskpet.art as art
import deskpet.character as character
import deskpet.player_rig as rig
from deskpet.eye_helper import PlayerEyeHelper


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

        # 保存角色创建独立外观档案；切内置皮肤不丢档案，切回可恢复
        p = pet(hidden=True)
        p.boss_api.set_hidden(True)
        try:
            draft = character.Character.default("ash", custom=True)
            draft.hair = 12
            draft.skin_variant = 4
            draft.name = "测试玩家"
            p.apply_character(draft)
            pump(p, 0.2)
            pid = p.appearances.active_id
            check("保存角色后进入我的外观档案", bool(pid) and p.form == f"char:{pid}",
                  f"{pid} {p.form}")
            check("我的外观档案登记进渲染注册表",
                  art.form_ok(p.form) and art._custom_active(p.form) is True,
                  p.form)
            prof_before = p.appearances.get(pid)
            check("档案保存发型/体型/名字",
                  prof_before["character"].hair == 12
                  and prof_before["character"].skin_variant == 4
                  and prof_before["character"].name == "测试玩家",
                  str(prof_before["character"].to_dict()["hair"]))
            p.switch_form("snow", announce=False)
            check("切到霜色后 form 为 snow 且不再激活档案", p.form == "snow"
                  and p.appearances.active_id is None, str(p.appearances.active_id))
            check("霜色用独立内置配色而非玩家外观", p.character.custom is False
                  and p.character.hair != 12,
                  f"custom={p.character.custom} hair={p.character.hair}")
            check("霜色皮肤不启用自定义分层",
                  art._custom_active("snow") is False and
                  art._custom_active("ash") is False, "snow/ash")
            check("切内置皮肤不丢我的外观档案",
                  p.appearances.get(pid) is not None
                  and p.appearances.get(pid)["character"].hair == 12,
                  str(len(p.appearances.profiles)))
            snow_plain = art.render(form="snow", frame_index=0, size=64).tobytes()
            check("霜色渲染走内置帧表", bool(snow_plain) and
                  art._appearance_for("snow") is None, "snow")
            p.switch_form(f"char:{pid}", announce=False)
            check("切回我的外观恢复发型/名字",
                  p.form == f"char:{pid}" and p.character.hair == 12
                  and p.character.name == "测试玩家",
                  f"{p.form} hair={p.character.hair} name={p.character.name}")
            check("切回后我的外观重新启用分层",
                  art._custom_active(p.form) is True, p.form)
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

        # 原版 PlayerEyeHelper：4 秒周期眨眼 + 受击闭眼 + 床内 60/120 tick
        eh = PlayerEyeHelper()
        frames = []
        for _ in range(240):
            eh.update()
            frames.append(eh.eye_frame_to_show)
        check("原版眨眼周期 0..233 睁眼", all(v == 0 for v in frames[:234]), str(frames[232:240]))
        check("原版眨眼 234-235 半闭", frames[234:236] == [1, 1], str(frames[234:236]))
        check("原版眨眼 236-237 全闭", frames[236:238] == [2, 2], str(frames[236:238]))
        check("原版眨眼 238-239 半闭", frames[238:240] == [1, 1], str(frames[238:240]))
        eh = PlayerEyeHelper()
        eh.blink_because_player_got_hurt()
        hurt = []
        for _ in range(25):
            eh.update()
            hurt.append(eh.eye_frame_to_show)
        check("受击后 20 tick 保持闭眼", all(v == 2 for v in hurt[:20]) and hurt[20] == 0,
              str(hurt[:22]))
        eh = PlayerEyeHelper()
        bed = []
        for tick in range(130):
            eh.update(sleeping=True, time_sleeping=tick)
            bed.append(eh.eye_frame_to_show)
        check("床内 0..59 tick 睁眼", all(v == 0 for v in bed[:60]), str(bed[:3]))
        check("床内 60..119 tick 半闭", all(v == 1 for v in bed[60:120]), str(bed[58:63]))
        check("床内 >=120 tick 全闭", all(v == 2 for v in bed[120:]), str(bed[118:123]))

        # 眼皮层接入自定义玩家渲染：半闭/闭眼帧与睁眼帧不同
        character.set_current(b)
        art.invalidate_appearance()
        eye_open = art.render(form="ash", frame_index=0, size=64, eye_frame=0)
        eye_half = art.render(form="ash", frame_index=0, size=64, eye_frame=1)
        eye_closed = art.render(form="ash", frame_index=0, size=64, eye_frame=2)
        check("自定义玩家渲染消费眼皮帧", eye_open.tobytes() != eye_half.tobytes()
              and eye_open.tobytes() != eye_closed.tobytes(), "eyelid layers differ")
        check("自定义玩家嘴部锚点为固定原版几何",
              art.mouth_point() == tuple([1.0 - v for v in [rig.MOUTH_PIXEL[0]]]) + (rig.MOUTH_PIXEL[1],)
              or art.mouth_point() == (1.0 - art._rig_point_canvas(*rig.MOUTH_PIXEL)[0],
                                       art._rig_point_canvas(*rig.MOUTH_PIXEL)[1]),
              str(art.mouth_point()))
        from deskpet import player_rig as _pr
        check("嘴部锚点按原版 Player.MouthPosition 公式：MountedCenter(20,31)+(8,-4)",
              _pr.mouth_pixel(1) == (28.0, 27.0)
              and _pr.mouth_pixel(-1) == (12.0, 27.0)
              and art.mouth_point() == (
                  1.0 - art._rig_point_canvas(28.0, 27.0)[0],
                  art._rig_point_canvas(28.0, 27.0)[1]),
              "px=%s mouth=%s" % (_pr.mouth_pixel(1), art.mouth_point()))
        from deskpet import paths as _paths
        check("原版第三类语音 player_hit_default.wav 已就位",
              os.path.isfile(_paths.VOICE_FILES["hurt_default"]),
              _paths.VOICE_FILES["hurt_default"])
    finally:
        character.set_current(character.Character.from_dict(saved))
        art.invalidate_appearance()

    finish()


if __name__ == "__main__":
    main()
