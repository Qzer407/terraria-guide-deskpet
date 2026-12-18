# -*- coding: utf-8 -*-
"""音效：素材齐不齐、节流管不管用、关掉之后还响不响。

真机是 winsound 异步播放，测试里换成假的 backend —— 只验逻辑，不出声。
"""
import inspect
import os
import sys
import time
import wave

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, HERE)

from tests.harness import check, check_true, finish        # noqa: E402
from deskpet import paths, sfx                             # noqa: E402

print("音效 / 素材")
EXPECT = {
    "chop": (0.05, 0.45),      # 砍树：短、脆
    "dig": (0.03, 0.45),
    "hit": (0.03, 0.45),
    "hurt": (0.15, 0.45),      # 挨打稍微长一点
    "pickup": (0.10, 0.45),
    "jump": (0.02, 0.45),
    "splash": (0.10, 0.45),
    "eat": (0.25, 0.60),       # 原版 Item_2.wav 完整时长 0.557s（45% 增益）
}
check_true("SFX 表八个键", set(paths.SFX) == set(EXPECT), str(sorted(paths.SFX)))
for name, (lo, hi) in EXPECT.items():
    p = paths.SFX[name]
    check_true("素材存在 %s" % name, os.path.exists(p), p)
    if not os.path.exists(p):
        continue
    with wave.open(p, "rb") as w:
        rate = w.getframerate()
        dur = w.getnframes() / float(rate)
        ch = w.getnchannels()
        sw = w.getsampwidth()
    check("时长 %s" % name, (lo + hi) / 2.0, dur, (hi - lo) / 2.0, "s", "%s.wav" % name)
    check_true("%s 44.1k 双声道 16bit" % name,
               rate == 44100 and ch == 2 and sw == 2, "%d/%d/%d" % (rate, ch, sw))
    if os.path.exists(p) and "size" not in name:
        check("%s 体积" % name, 3000, os.path.getsize(p), 120000, "B", "")

print("音效 / 播放逻辑")
played = []


def fake(path):
    played.append(path)
    return True


sfx.set_enabled(True)
sfx._backend = fake
sfx._last.clear()

check_true("开播第一声", sfx.play("chop"), "")
check_true("同名立刻再放被节流", not sfx.play("chop"), "%.2fs 内" % sfx.THROTTLE["chop"])
check_true("换名字不受影响", sfx.play("dig"), "")
time.sleep(0.2)
check_true("过了节流窗口能再响", sfx.play("chop"), "")
check_true("不存在的名字不响", not sfx.play("boom"), "")

sfx.set_enabled(False)
before = len(played)
check_true("关掉后彻底不响", not sfx.play("hurt"), "")
check_true("关掉后没真的调后端", len(played) == before, "%d -> %d" % (before, len(played)))
check_true("is_enabled 跟着走", not sfx.is_enabled(), "")

sfx.set_enabled(True)
sfx._backend = None
print("音效 / 触发点接线")
callers = []
for mod, name in (("deskpet.app", "app"), ("deskpet.scenes.tree", "tree"),
                  ("deskpet.scenes.mining", "mining"), ("deskpet.scenes.fishing", "fishing"),
                  ("deskpet.mobs.mob", "mob"), ("deskpet.loot", "loot")):
    m = __import__(mod, fromlist=["x"]) if not hasattr(sys.modules.get(mod), "x") else sys.modules[mod]
    src = inspect.getsource(m)
    callers.append((name, src.count("sfx.play(")))
for name, n in callers:
    check_true("%s 里有 sfx.play" % name, n >= 1, "%d 处" % n)

# app 的触发点：起跳、拾取、开关；受伤/死亡改走原版玩家语音
src_app = inspect.getsource(sys.modules["deskpet.app"])
for tag in ('sfx.play("jump")', 'sfx.play("pickup")',
            'sfx.play_voice_hurt(', 'sfx.play_voice_death('):
    check_true("app 有 %s" % tag, tag in src_app, "")
check_true("app 不再用旧 hurt 兜底", 'sfx.play("hurt")' not in src_app, "")

print("音效 / 原版玩家语音")
for key, arr in (("hurt_male", paths.VOICE_FILES["hurt_male"]),
                 ("hurt_female", paths.VOICE_FILES["hurt_female"])):
    check_true("%s 三份原版 wav 齐全" % key,
               len(arr) == 3 and all(os.path.isfile(p) for p in arr), str(arr))
    for p in arr:
        if os.path.isfile(p):
            with wave.open(p, "rb") as w:
                check_true("%s 44.1k 16bit" % os.path.basename(p),
                           w.getframerate() == 44100 and w.getsampwidth() == 2,
                           "%d/%d" % (w.getframerate(), w.getsampwidth()))
check_true("player_killed.wav 存在", os.path.isfile(paths.VOICE_FILES["killed"]))
check("音高映射 +1", 0.7, sfx.voice_pitch_offset(1.0), 0.0001, "", "Remap(-1..1→-0.7..0.7)")
check("音高映射 -1", -0.7, sfx.voice_pitch_offset(-1.0), 0.0001, "", "")
check("音高映射越界夹紧", 0.7, sfx.voice_pitch_offset(5.0), 0.0001, "", "")

played.clear()
sfx.set_enabled(True)
sfx._backend = fake
sfx._last.clear()
class _R0:
    def randrange(self, n): return 0
check_true("男声受伤可播放", sfx.play_voice_hurt(1, 0.0, rng=_R0(), bypass_throttle=True))
check_true("男声选自原版 Player_Hit_0", played and os.path.basename(played[-1]) == "player_hit_0.wav",
           str(played[-1:]))
sfx._last.clear()
check_true("女声受伤可播放", sfx.play_voice_hurt(2, 0.0, rng=_R0(), bypass_throttle=True))
check_true("女声选自原版 Female_Hit_0", os.path.basename(played[-1]) == "female_hit_0.wav",
           os.path.basename(played[-1]))
sfx._last.clear()
check_true("第三类语音可播放", sfx.play_voice_hurt(3, 0.0, rng=_R0(), bypass_throttle=True))
check_true("第三类语音有原版素材兜底",
           os.path.basename(played[-1]) in ("player_hit_default.wav", "player_hit_0.wav"),
           os.path.basename(played[-1]))
sfx._last.clear()
check_true("死亡语音可播放", sfx.play_voice_death())
check_true("死亡固定 Player_Killed", os.path.basename(played[-1]) == "player_killed.wav",
           os.path.basename(played[-1]))
# 音高重采样：+1 → 2**0.7 倍速，帧数变短；-1 变长
sfx._last.clear()
check_true("高音调可播放", sfx.play_voice_hurt(1, 1.0, rng=_R0(), bypass_throttle=True))
hi_path = played[-1]
with wave.open(paths.VOICE_FILES["hurt_male"][0], "rb") as w0:
    n0 = w0.getnframes()
with wave.open(hi_path, "rb") as wh:
    nhi = wh.getnframes()
check_true("高音调渲染为更快/更短 wav", os.path.isfile(hi_path) and nhi < n0,
           "%d -> %d" % (n0, nhi))
sfx._last.clear()
check_true("低音调可播放", sfx.play_voice_hurt(1, -1.0, rng=_R0(), bypass_throttle=True))
lo_path = played[-1]
with wave.open(lo_path, "rb") as wl:
    nlo = wl.getnframes()
check_true("低音调渲染为更慢/更长 wav", nlo > n0, "%d -> %d" % (n0, nlo))
sfx._last.clear()
sfx.set_enabled(False)
check_true("关掉后语音也不响",
           not sfx.play_voice_hurt(1, 0.0, rng=_R0(), bypass_throttle=True)
           and not sfx.play_voice_death())
sfx.set_enabled(True)
sfx._backend = None
src_ui = inspect.getsource(sys.modules["deskpet.ui.char_creation"]) if "deskpet.ui.char_creation" in sys.modules else open(os.path.join(HERE, "deskpet", "ui", "char_creation.py"), encoding="utf-8").read()
check_true("创建面板接入语音预览", "_play_voice_preview" in src_ui and "sfx.play_voice_hurt(" in src_ui, "")

print("音效 / 开关落地")
check_true("app 有 _toggle_sound", "_toggle_sound" in src_app, "")
check_true("存档写 sound_on", "sound_on" in inspect.getsource(sys.modules["deskpet.store"]),
           "store.py")
check_true("菜单有音效勾选", "音效" in inspect.getsource(sys.modules["deskpet.ui.menu"]), "")

finish()
