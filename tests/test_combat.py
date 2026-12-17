# -*- coding: utf-8 -*-
"""怪物出手 / 向导受击：前摇、扑空、无敌帧、击退、动作收尾。

这两块以前都很薄：
  · 怪一贴身就立刻掉心情，看不出是谁打的，也没有躲的余地
  · 向导挨打只是借 `land` 演一下，不后退、没有无敌，两只怪能一秒扣三次心情

这里不看窗口，只喂一只假舞台上的怪，按真实时间推进主循环，检查：
  1. 走过去打的怪有前摇，前摇里不伤人、还站定不动
  2. 前摇结束才扑，扑中才算伤害，方向、距离对得上
  3. 无敌帧内的第二次伤害被吞掉
  4. 人拉开之后扑空，不扣心情
  5. 腾空扑人的史莱姆保持一触即伤（不进蓄力）
  6. 接管 / 拖动时怪不出手、人也打不动
"""
import sys
import time

from harness import ROOT, check, check_true, close, finish, info, pet, pump  # noqa: E402
from deskpet import timebase  # noqa: E402

sys.path.insert(0, ROOT)

import deskpet.app as app_mod            # noqa: E402
from deskpet import mobs, states          # noqa: E402
from deskpet.config import dist           # noqa: E402
from deskpet.mobs import registry         # noqa: E402


class FakeStage:
    """不出图：mob 只拿它算画布偏移，测试里一律不画。"""
    canvas = None
    vl, vt, vw, vh = 0, 0, 1920, 1080


class FakeParts:
    def block(self, *a, **k):
        pass

    def flash(self, *a, **k):
        pass

    def image(self, *a, **k):
        pass


def spin(p, mob=None, sec=0.0, watch=None):
    """按真实时间跑一段：推主循环，顺手推怪。watch(dt, now) 每帧回调。"""
    t0 = timebase.now()
    last = t0
    while True:
        now = timebase.now()
        if now - t0 >= sec:
            break
        dt = now - last
        last = now
        if mob is not None:
            mob.step(dt, now)
        p.root.update()
        if watch is not None:
            watch(dt, now)
        time.sleep(0.004)


def main():
    p = pet()
    p.x = 700.0
    pump(p, 0.3)
    w = p._win_size()[0]
    cx = p.x + w / 2.0
    ground = p.stand_feet()
    info("尺寸", "窗口宽 %.0f，k=%.2f" % (w, (w / 240.0) * 3.75))

    # ---- 1. 宁芙：有前摇，前摇里不动手 ----
    spec = registry.get("nymph")
    m = mobs.Mob(spec, p, FakeStage(), FakeParts(), x=cx + 6, ground=ground)
    hurt_at = []
    x0 = m.x
    spin(p, m, 0.22, watch=lambda dt, now: None)
    info("前摇中", "atk=%s hold=%s mode=%s" % (m.atk, m.hold, p.mode))
    check_true("怪出手前先蓄力", m.atk is not None and m.atk.get("squash", 1.0) < 1.0,
               "squash=%.2f" % (m.atk or {}).get("squash", 1.0))
    check_true("蓄力时站定（不边抬手边蹭过来）", m.hold,
               "位移 %.1f px" % abs(m.x - x0))
    check_true("前摇里不伤人", p.mode != "hurt", "mode=%s" % p.mode)

    # 扑出去：前摇 0.30 秒，之后 0.14 秒内落地伤害
    before = p.x
    spin(p, m, 0.20, watch=None)
    info("扑之后", "mode=%s 怪位移 %.1f px" % (p.mode, m.x - x0))
    check_true("前摇结束才扑中", p.mode == "hurt", "mode=%s" % p.mode)
    knock = p.x - before
    want = dist(app_mod.KNOCK_DIST, p.zoom)
    check_true("被打退半步（方向朝外）", knock < -1.0, "位移 %.1f px" % knock)
    check("击退距离", want, abs(knock), max(4.0, want * 0.6), "px", "怪在右边 → 往左退")

    # ---- 2. 无敌帧 ----
    p.set_mode("idle")
    p.invuln_until = 0.0
    first = p.hit_by_mob(-10)
    second = p.hit_by_mob(-10)
    check_true("挨打后无敌帧内第二下被吞", first and not second,
               "first=%s second=%s" % (first, second))
    p.invuln_until = 0.0

    # ---- 3. 受击动作会自己收尾 ----
    p.hit_by_mob(-10)
    seq = []
    t0 = timebase.now()
    while timebase.now() - t0 < 1.2:
        p.root.update()
        time.sleep(0.004)
        if not seq or seq[-1] != p.mode:
            seq.append(p.mode)
    info("受击后动作序列", " -> ".join(seq))
    check_true("受击是独立动作、演完回 idle",
               seq[0] == "hurt" and seq[-1] == "idle", " -> ".join(seq))
    check_true("受击动作整段不超过 0.5 秒", app_mod.HURT_TIME <= 0.5,
               "%.2f 秒" % app_mod.HURT_TIME)
    frames, fps, loop = p.sprite.clip("hurt")
    check_true("受击动作有帧表（不是借 land）",
               len(frames) >= 4 and not loop, "%d 帧 @%.0ffps" % (len(frames), fps))
    check_true("受击时跟随让路（算动作层）",
               states.owns_action(type("X", (), {"mode": "hurt", "_auto_walk": False})()),
               "ACTION_MODES 里有 hurt")

    # ---- 4. 扑空：人拉开就不掉心情 ----
    p.set_mode("idle")
    p.invuln_until = 0.0
    cx = p.x + w / 2.0
    m2 = mobs.Mob(spec, p, FakeStage(), FakeParts(), x=cx + 6, ground=ground)
    mood0 = p.mood
    spin(p, m2, 0.24)
    p.x += 260.0          # 蓄力最后关头拉开
    p._place()
    spin(p, m2, 0.75)     # 扑(0.14) + 收招(0.26) 都要跑完
    info("扑空后", "mode=%s mood %.1f -> %.1f" % (p.mode, mood0, p.mood))
    check_true("拉开之后扑空、不扣心情", abs(p.mood - mood0) < 1e-6,
               "mood %.1f" % p.mood)
    check_true("扑空也会自己收招", m2.hold is False, "hold=%s phase 已回 idle" % m2.hold)

    # ---- 5. 史莱姆：腾空扑中，一触即伤（不进蓄力）----
    p.set_mode("idle")
    p.invuln_until = 0.0
    p.x = 700.0
    p._place()
    cx = p.x + w / 2.0
    slime = mobs.Mob(registry.get("slime"), p, FakeStage(), FakeParts(),
                     x=cx + 4, ground=ground)
    slime.motion.air = True
    slime.motion.vy = 0.0
    slime.feet_y = ground - 40.0
    slime.cool = 0.0
    slime.step(0.004, timebase.now())
    info("史莱姆空扑", "mode=%s air=%s" % (p.mode, slime.motion.air))
    check_true("史莱姆跳上去就伤人（跳就是它的出手）", p.mode == "hurt",
               "mode=%s atk=%s" % (p.mode, slime.atk))
    check_true("史莱姆不进蓄力状态机", slime.atk is None)

    # ---- 6. 接管 / 拖动：怪不出手，人也打不动 ----
    p.set_mode("idle")
    p.invuln_until = 0.0
    m3 = mobs.Mob(spec, p, FakeStage(), FakeParts(), x=cx + 6, ground=ground)
    p.takeover = True
    spin(p, m3, 0.6)
    check_true("接管时怪不出手", m3.atk is None and p.mode != "hurt",
               "atk=%s mode=%s" % (m3.atk, p.mode))
    p.takeover = False

    p.set_mode("drag")
    p.dragging = True
    check_true("拖动时打不动", not p.hit_by_mob(10) and p.mode == "drag",
               "mode=%s" % p.mode)
    p.dragging = False

    close(p)


main()
sys.exit(finish())
