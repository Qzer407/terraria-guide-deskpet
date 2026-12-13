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
}
check_true("SFX 表七个键", set(paths.SFX) == set(EXPECT), str(sorted(paths.SFX)))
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

# app 的三个点：起跳、挨打、开关
src_app = inspect.getsource(sys.modules["deskpet.app"])
for tag in ('sfx.play("jump")', 'sfx.play("hurt")', 'sfx.play("pickup")'):
    check_true("app 有 %s" % tag, tag in src_app, "")

print("音效 / 开关落地")
check_true("app 有 _toggle_sound", "_toggle_sound" in src_app, "")
check_true("存档写 sound_on", "sound_on" in inspect.getsource(sys.modules["deskpet.store"]),
           "store.py")
check_true("菜单有音效勾选", "音效" in inspect.getsource(sys.modules["deskpet.ui.menu"]), "")

finish()
