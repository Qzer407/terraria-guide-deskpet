# -*- coding: utf-8 -*-
"""扩展性：给一份新参数，能不能直接长出一只会动、会挨打、会掉钱的怪。

这一组**不测现有怪物**，测的是「加一只怪的门槛」：只写一个 MobSpec（参数）
+ 一张素材，不改任何逻辑代码，就该能跑起来。

如果哪天有人往 mobs.py 里塞「这只怪专用」的分支，这一组就会开始变形 —— 那是提醒。
"""
import sys
import time

from harness import ROOT, check, check_true, close, finish, info, pet, pump  # noqa: E402
from deskpet import timebase  # noqa: E402

sys.path.insert(0, ROOT)

from deskpet.render import arena  # noqa: E402
from deskpet.combat import guide_ai  # noqa: E402
from deskpet import mobs  # noqa: E402
from deskpet import paths  # noqa: E402
from deskpet import config as og  # noqa: E402
from deskpet.combat import projectile, target  # noqa: E402


def _drive(p, secs, tick):
    """按真实时间跑一会儿，每帧回调 tick(dt, now)。"""
    last = timebase.now()
    t0 = last
    while timebase.now() - t0 < secs:
        p.root.update()
        time.sleep(0.004)
        now = timebase.now()
        dt = min(0.06, max(0.001, now - last))
        last = now
        tick(dt, now)


def main():
    p = pet()
    p.x = 700.0
    pump(p, 0.2)

    stage = arena.Stage(p)
    if not stage.ensure():
        check_true("舞台能建", False)
        close(p)
        return
    parts = arena.Particles(stage)
    arrows = projectile.Arrows(stage, p)
    ground_c = p.ground - stage.vt

    # ---------- 1. 名册 ----------
    check_true("名册里有史莱姆和宁芙", {"slime", "nymph"} <= set(mobs.SPECS),
               "现有 %s" % sorted(mobs.SPECS))
    check_true("运动方式可插拔", {"hop", "chase"} <= set(mobs.MOTIONS),
               "现有 %s" % sorted(mobs.MOTIONS))

    # ---------- 1.5 现有怪数值接线：spec 必须和 config 原版常量一致 ----------
    expect = {
        "slime":  (og.SLIME_HP, og.SLIME_DEFENSE, og.SLIME_CONTACT_DMG, 0.0),
        "zombie": (og.ZOMBIE_HP, og.ZOMBIE_DEFENSE, og.ZOMBIE_CONTACT_DMG, 0.50),
        "nymph":  (og.NYMPH_HP, og.NYMPH_DEFENSE, og.NYMPH_CONTACT_DMG, 0.40),
    }
    for key, (hp, def_, dmg, kb) in expect.items():
        s = mobs.SPECS[key]
        check_true("%s 血/防/接触伤/抗性接线一致" % key,
                   s.hp == hp and s.defense == def_ and
                   s.contact_damage == dmg and abs(s.kb_resist - kb) < 1e-9,
                   "%s: hp=%d def=%d dmg=%d kb=%.2f（期望 %d/%d/%d/%.2f）"
                   % (key, s.hp, s.defense, s.contact_damage, s.kb_resist,
                      hp, def_, dmg, kb))
    zs, ns = mobs.SPECS["zombie"], mobs.SPECS["nymph"]
    check_true("僵尸/宁芙原版内部碰撞盒 18×40、僵尸顶速 1.0 px/tick（NPC.cs SetDefaults/AI_003）",
               (zs.box_w, zs.box_h) == (18, 40)
               and (ns.box_w, ns.box_h) == (18, 40)
               and abs(zs.params["vmax"] - 1.0) < 1e-9
               and abs(ns.params["vmax"] - 2.0) < 1e-9,
               "zombie vmax=%s nymph vmax=%s" % (zs.params.get("vmax"), ns.params.get("vmax")))

    # ---------- 2. 一只从没见过的怪：只给参数 ----------
    # 换了眼睛位置、跳得矮（4，比原版 6 矮）、站得短（rest=1 秒）、只打 2 箭就死
    # 单位：速度是 px/tick 的**正值**（内部往上翻符号），时间是**秒**
    demo = mobs.MobSpec(
        key="demo_hop",
        sprite=mobs.Sprite(paths.BLUE_SLIME, 32, 22, n=1,
                           eyes=((10, 7, 2, 3), (18, 7, 2, 3))),
        hp=2, w_ratio=32 / 56, motion="hop",
        params=dict(jump_v=4.0, jump_vx=1.0, rest=1.0, pace=0.5, big_every=99),
        hit_w=0.55, hit_h=0.95, hit_dy=0.55, aim_dy=0.75,
        drops=(("coin", 1, 1, 1.00),),
    )
    m = mobs.Mob(demo, p, stage, parts, p.x + 260, p.ground)
    check_true("新怪一出场就有贴图", m.item is not None and m.w > 0, "宽 %d px" % m.w)

    stat = {"air": False, "peak": 0.0}

    def hop_tick(dt, now):
        m.step(dt, now)
        m.draw()
        parts.step(dt, ground_c)
        if m.motion.air:
            stat["air"] = True
        stat["peak"] = max(stat["peak"], p.ground - m.feet_y)

    _drive(p, 3.0, hop_tick)
    check_true("新怪按自己的参数跳", stat["air"] and stat["peak"] > 5.0,
               "最高离地 %.1f px" % stat["peak"])

    # ---------- 3. 挨箭、死亡、掉东西 ----------
    hx, hy = p.hand_pos()

    def shoot_tick(dt, now):
        m.step(dt, now)
        m.draw()
        arrows.step(dt, [] if m.dead else [m], p.ground)
        parts.step(dt, ground_c)

    for _ in range(4):
        if m.dead:
            break
        arrows.shoot_at(hx, hy, m.x, m.aim_y())
        _drive(p, 0.40, shoot_tick)
    check_true("新怪能挨箭打死", m.dead, "剩血 %d / %d" % (m.hp, demo.hp))

    loot0 = len(p.loot)
    # 量「掉没掉」之前先把向导自己捡东西按暂停：它已经开始往硬币那头走了，
    # 赶上这一秒就捡走，`len(p.loot)` 时 0 时 1 —— 全量跑的时候偶发一条红
    p.next_loot_at = time.time() + 1e9
    _drive(p, demo.die_total + 0.3, shoot_tick)
    check_true("新怪死了会掉东西", len(p.loot) > loot0,
               "%d -> %d 件" % (loot0, len(p.loot)))
    # 掉的钱必须落在向导脚下那条线上。以前用的是 mob.feet_y，怪在半空被打死时
    # 硬币就挂在离地几十像素的空中，_same_level 判不过去，向导永远不去捡。
    off = ["%.0fpx" % abs((d.base_y + d.size) - p.stand_feet()) for d in p.loot]
    check_true("战利品落在脚下那条线上", all(p._same_level(d) for d in p.loot),
               "偏差 %s" % (", ".join(off) or "无掉落"))
    check_true("新怪收场后会被判为走完", m.gone(timebase.now()))

    # 前面新怪掉的钱可能已经触发了自动寻路（run），后面 w2 是相对此刻的 p.x
    # 生成、ai 射程用相对 dx 判定；先把寻路停掉，否则人一直往硬币那头跑，
    # 会把 w2 甩出 400 射程，测试偶发假红（不是向导 AI 不射）。
    p.loot_sys.target = None
    p._auto_walk = False
    p.set_mode("idle")
    # ---------- 4. 走路的怪 ----------
    walker = mobs.MobSpec(
        key="demo_walk",
        sprite=mobs.Sprite(paths.NYMPH_SHEET, 38, 56, n=14, foot_pad=2),
        hp=3, w_ratio=38 / 56, motion="chase",
        params=dict(vmax=2, stride=1.15, frames=14),
    )
    w2 = mobs.Mob(walker, p, stage, parts, p.x + 320, p.ground)
    cx = p.x + p._win_size()[0] / 2.0
    d0 = abs(w2.x - cx)

    def walk_tick(dt, now):
        w2.step(dt, now)
        w2.draw()

    _drive(p, 1.2, walk_tick)
    d1 = abs(w2.x - cx)
    check_true("走路的怪会自己靠近", d1 < d0 - 40,
               "%.0f -> %.0f px" % (d0, d1))
    # 朝向导那边看。素材是原版解出来的、原生朝左，所以往左走时不镜像
    check_true("走路的怪脸朝着人", w2.dir == -1 and not w2.spec.sprite.facing(w2.dir),
               "dir=%+d flip=%s" % (w2.dir, w2.spec.sprite.facing(w2.dir)))
    check_true("朝右时才镜像", w2.spec.sprite.facing(1) and not w2.spec.sprite.facing(-1),
               "朝左不翻、朝右翻")
    # 停下来该回站立帧：以前会定格在「一条腿迈出去」的中间帧
    w3 = mobs.Mob(walker, p, stage, parts, w2.x, p.ground)
    w3.x = w3.pet_center()[0]          # 正贴着人 → 落在 1px 死区里，算站住
    w3.step(1 / 30.0, timebase.now())
    check_true("站住时是第 0 帧", w3.motion.visual()["idx"] == 0,
               "idx=%d" % w3.motion.visual()["idx"])

    # ---------- 4.5 拉扯只往「远离怪」的方向退 ----------
    # 以前退太远会折返，折返正好是朝怪冲，看着像乱跑
    ai2 = guide_ai.GuideFighter(p, arrows)
    ai2.home_x = p.x
    wpx = p._win_size()[0]
    ai2._begin_retreat(timebase.now(), 200.0, wpx, None)     # 怪在右边
    right_ok = ai2.retreat_x is None or ai2.retreat_x < p.x
    ai2.retreat_x = None
    ai2._begin_retreat(timebase.now(), -200.0, wpx, None)    # 怪在左边
    left_ok = ai2.retreat_x is None or ai2.retreat_x > p.x
    check_true("拉扯只往远离怪的一侧退", right_ok and left_ok,
               "怪在右→退左 %s，怪在左→退右 %s" % (right_ok, left_ok))

    # ---------- 5. 向导那只手对所有怪都通用 ----------
    ai = guide_ai.GuideFighter(p, arrows, shoot_gap=0.5)
    ai.range = 400.0
    ai.reset()
    ai.tick(timebase.now(), w2)
    check_true("向导对任意怪都能开火", ai.pending is not None)

    ai.reset()
    p.takeover = True
    ai.tick(timebase.now(), w2)
    check_true("接管时向导绝不自动开火", ai.pending is None)
    p.takeover = False

    # ---------- 6. 远程怪：挂 "ranged" 就会朝向导射 ----------
    # 这一项验证「行为可插拔」：一样只写一条 MobSpec，没碰任何逻辑代码
    shooter = mobs.MobSpec(
        key="demo_shooter",
        sprite=mobs.Sprite(paths.BLUE_SLIME, 32, 22, n=1, eyes=((11, 9, 2, 3),)),
        hp=2, w_ratio=32 / 56, motion="static",
        behaviors=("ranged", "drops", "gore"),
        shot_gap=0.5, shot_range=600,
        drops=(("coin", 1, 1, 1.00),),
    )
    sg = mobs.Mob(shooter, p, stage, parts, p.x + 200, p.ground, arrows=arrows)
    arrows.clear()
    gt = target.GuideTarget(p)
    slapped = []
    orig_slap2 = p.hit_by_mob

    def spy_slap2(dx=0.0, damage=None, **kw):
        slapped.append(dx)
        return orig_slap2(dx, damage, **kw)
    p.hit_by_mob = spy_slap2

    def shoot_tick2(dt, now):
        sg.step(dt, now)
        arrows.step(dt, [sg, gt], p.ground)

    _drive(p, 1.6, shoot_tick2)
    mob_shots = [a for a in arrows.arrows if a.get("team") == "mob"]
    check_true("远程怪会朝向导放箭", len(mob_shots) >= 1,
               "射出 %d 发，命中向导 %d 次" % (len(mob_shots), len(slapped)))
    # 怪的箭只打 team="guide"，不该打到自己
    check_true("怪的箭不会打自己", sg.hp == shooter.hp, "剩血 %d / %d" % (sg.hp, shooter.hp))
    p.hit_by_mob = orig_slap2

    # ---------- 7. 失去索敌：自己游走，别再顶着空气推 ----------
    # 人跳上任务栏 / 被打退掉下平台之后，怪还在原来那条线上。以前它只会朝人的
    # 水平位置走，走到脚下就顶着那片空气原地推；现在看不见就自己溜达，
    # 等人回到这条线上再接着追。
    up_ground = p.stand_feet() - 300.0
    # 给它一块窄平台：走到边沿必须掉头，这样「两边都走过」不靠随机
    p_col = p.x + p._win_size()[0] / 2.0
    lost_mob = mobs.Mob(walker, p, stage, parts, p_col + 120, up_ground,
                        bounds=(p_col - 90, p_col + 190))
    pre_pet = p.stand_feet
    check_true("不在一条线上就算跟丢", lost_mob.sees_pet() is False,
               "人脚 %.0f / 怪脚 %.0f" % (pre_pet(), up_ground))
    x0 = lost_mob.x
    trace = []
    dirs = set()

    def lost_tick(dt, now):
        lost_mob.step(dt, now)
        trace.append(lost_mob.x)
        dirs.add(lost_mob.motion.wander_dir)

    # 游走每 1.2~2.8 秒换一次方向：跑 6 秒足够看见两边都走过
    _drive(p, 6.0, lost_tick)
    span = max(trace) - min(trace)
    check_true("跟丢之后会自己游走", span > 20,
               "x %.0f→%.0f，来回幅度 %.0f px" % (x0, lost_mob.x, span))
    # 游走要两边都走，不能一直朝人那边顶
    check_true("游走会换方向", dirs == {-1, 1}, "走过的方向 %s" % sorted(dirs))

    # 人回到这条线上：重新盯上他。先把它挪到 200px 开外，免得游走正好停在脚边
    p.stand_feet = lambda: up_ground
    cx2 = p.x + p._win_size()[0] / 2.0
    lost_mob.x = cx2 + 200.0
    d0 = abs(lost_mob.x - cx2)
    _drive(p, 1.6, lost_tick)
    d1 = abs(lost_mob.x - cx2)
    check_true("看见人之后接着追", d1 < d0 - 60, "%.0f → %.0f px" % (d0, d1))
    p.stand_feet = pre_pet

    info("新怪", "只写了一条 MobSpec，没改任何逻辑代码")
    close(p)


main()
sys.exit(finish())
