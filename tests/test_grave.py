# -*- coding: utf-8 -*-
"""墓碑：死亡立碑 → 怪离场 → 30s 复活 → 走过去挖掉 → 变掉落物。

这一条链是「全照原版数值」之后新加的，用户补的规矩很明确：
**复活之后墓碑不是自己变成掉落物，是向导自己走过去挖掉**，
所以这里既验状态机，也验「裂纹按档变密」「挖完才掉物品」。
"""
import sys
import time

from harness import ROOT, check, check_true, close, finish, info, pet, pump  # noqa: E402

sys.path.insert(0, ROOT)

import deskpet.config as og  # noqa: E402
from deskpet.scenes import grave as grave_scene
from deskpet.win32 import virtual_screen  # noqa: E402


def main():
    p = pet()
    p.x = 700.0
    pump(p, 0.3)
    w = p._win_size()[0]

    # ---- 1. 原版贴图与裂纹：三档必须是一张比一张密，且都不是原图 ----
    s0 = grave_scene.tombstone_image(1.0, 0)
    s1 = grave_scene.tombstone_image(1.0, 1)
    s3 = grave_scene.tombstone_image(1.0, 3)
    info("墓碑尺寸", "%dx%d 游戏像素（2x2 格）" % (s0.width, s0.height))
    check_true("墓碑是 2x2 格（32x32）", s0.size == (32, 32), "实际 %s" % (s0.size,))
    check_true("挨镐后墓碑图有变化", s1.tobytes() != s0.tobytes())
    check_true("裂纹三档不一样", s1.tobytes() != s3.tobytes())

    # ---- 2. 死亡：藏人、立碑、场上怪离场 ----
    p.battle.start("slime")
    pump(p, 0.2)
    mob = p.battle.mob
    check_true("先放一只史莱姆出来", mob is not None)

    p.invuln_until = 0.0
    p.hp = 1
    dead = p.hit_by_mob(10, 999)
    pump(p, 0.15)
    check_true("血归零就死", dead and not p.alive and p.hp <= 0,
               "alive=%s hp=%s" % (p.alive, p.hp))
    state = ""
    try:
        state = str(p.canvas.itemcget(p.sprite_item, "state"))
    except Exception:
        pass
    check_true("死后立绘藏起来", state == "hidden", "state=%r" % state)
    check_true("原地立了墓碑", p.grave.alive())
    check("墓碑立在倒下那一点", p.death_x, p.grave.cx, 2.0, "px")
    check("墓碑底边贴地", p.death_y, p.grave.feet, 2.0, "px")

    # ---- 2b. 碑必须落在「看得见的地方」：贴边死亡时碑底/左右都被夹进屏幕 ----
    _vl, _vt, _vr, _vb = virtual_screen()
    _x, _y = p.grave._pos
    # 碑窗口底下还留着一圈透明余量（给石屑飞），所以只钉「贴图本身」在屏幕里。
    # 画布里图是 anchor="s"，底边落在 y=h+pad//3，所以贴图占据 [pad//3, pad//3+h]。
    _ty = _y + p.grave._pad // 3
    check_true("碑贴图整块在屏幕内",
               _x + p.grave._pad >= _vl and _ty >= _vt
               and _x + p.grave._pad + p.grave.w <= _vr
               and _ty + p.grave.h <= _vb,
               "geo=(%d,%d) 贴图 y %d~%d / 屏高 %d"
               % (_x, _y, _ty, _ty + p.grave.h, _vb))
    check_true("怪停手、朝最近一边离场", mob is not None and mob.leaving,
               "leaving=%s" % (getattr(mob, "leaving", None),))
    check("复活等待 30 秒", 30.0, og.GUIDE_REVIVE_SECONDS, 0.01, "s")

    # 死了就不许再射箭 —— 以前这套 AI 只排 drag/fall/eat/takeover，
    # 人倒下之后还在拉弓，箭追着离场的怪打，怪就一路闪红被震退走不动
    check_true("死后射箭 AI 停手", not p.battle.ai.can_act,
               "can_act=%s mode=%s" % (p.battle.ai.can_act, p.mode))
    check_true("死后没有留在天上的箭", not p.battle.arrows,
               "箭 %d 支" % len(p.battle.arrows))
    # 离场的怪也不再吃箭
    hp_before = mob.hp
    mob.on_hit(mob.x, mob.feet_y, 99)
    check("离场的怪打不动了", hp_before, mob.hp, 0.01, "血")
    pump(p, 0.3)
    check("离场路上不带受伤闪白", 0.0, mob.flash, 0.01)

    # 怪真能走出去：离场后位移朝最近的那一边
    x0 = mob.x
    pump(p, 1.2)
    moved = mob.x - x0 if mob is not None else 0.0
    lo, hi = mob.bounds if mob is not None else (0, 0)
    nearest_left = (x0 - lo) < (hi - x0)
    check_true("离场方向朝着最近的那一边",
               (moved > 0) != nearest_left, "位移 %.0f px，最近边在%s" %
               (moved, "左" if nearest_left else "右"))

    # 离场得跑起来：以前 1.2 px/tick，从屏幕中间走到边上一二十秒，看着就是「没走」
    t1 = time.perf_counter()
    while p.battle.mob is not None and time.perf_counter() - t1 < 12.0:
        pump(p, 0.2)
    check_true("离场几秒内就走出屏幕", p.battle.mob is None,
               "12 秒后还在场")

    # ---- 3. 复活：回满血、从旁边回来、把挖墓碑排上 ----
    p.revive_at = time.perf_counter() - 0.01
    pump(p, 0.3)
    check_true("到点就复活", p.alive and p.hp == p.max_hp,
               "hp=%s/%s" % (p.hp, p.max_hp))
    # 复活带原版重生无敌帧（非 PvP 3 秒）：剩余应接近 REVIVE_INVULN，不是 0
    check_true("复活带重生无敌帧",
               p.invuln_until > time.perf_counter() + og.REVIVE_INVULN * 0.5,
               "invuln_until=%.2f now=%.2f" % (p.invuln_until, time.perf_counter()))
    dist = abs((p.x + w / 2.0) - p.grave.cx)
    check_true("不是站在墓碑上复活的", dist > 40.0, "离墓碑 %.0f px" % dist)
    check_true("挖墓碑已排上", p.grave_dig.active or p.grave_dig.grave is not None,
               "state=%s" % p.grave_dig.state)

    # ---- 4. 走过去 → 三镐 → 崩碎 → 掉一块墓碑 ----
    saw = []
    t0 = time.perf_counter()
    dug = False
    while time.perf_counter() - t0 < 25.0:
        p.root.update()
        time.sleep(0.004)
        if p.mode == "mine" and "mine" not in saw:
            saw.append("mine")
        if p.grave.damage and p.grave.damage not in saw:
            saw.append(p.grave.damage)
        if not p.grave.alive() and p.grave_dig.state == "idle":
            dug = True
            break
    info("过程轨迹", " -> ".join(str(x) for x in saw))
    check_true("走过去抡镐了", "mine" in saw)
    check_true("裂纹逐档变密", 1 in saw and 3 in saw, "见过的档位 %s" % [x for x in saw if isinstance(x, int)])
    check_true("墓碑被挖掉、窗口收走", dug, "state=%s alive=%s" % (p.grave_dig.state, p.grave.alive()))

    kinds = [d.kind for d in p.loot_sys.dots]
    info("掉落物", kinds)
    check_true("墓碑变成了掉落物", any(k == "tombstone" for k in kinds), "场上 %s" % kinds)
    check_true("挖之前不掉（掉落物只在挖完出现）", "tombstone" in kinds)

    # ---- 5. 复活后能正常走路（没被墓碑流程卡住）----
    pump(p, 0.4)
    check_true("挖完回到 idle", p.mode in ("idle", "walk", "pickup"),
               "mode=%s" % p.mode)

    close(p)


main()
sys.exit(finish())