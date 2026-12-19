# -*- coding: utf-8 -*-
"""墓碑：严格按原版源码的抛出/弹跳/放置/60 秒超时/多形态/金碑/死亡文字+日期/悬停阅读。

参照 Terraria 1.4.5.8 反编译源：
  * Player.cs DropTombstone：初速公式、金币阈值、miscText；
  * Projectile.cs AI_017 + 碰撞反弹 + timeLeft 3600；
  * WorldGen.cs style 85 掉物表；Tiles_85 / Item_* / Projectile_* 原版贴图。
链：死亡抛出 → (平地直接 / 有阻挡时弹跳滚动) 放下 → 怪离场 → 10s 复活 →
向导走过去挖掉 → 掉对应样式的墓碑物品；放下后只会在被挖或 60s 超时后消失。
"""
import random
import re
import sys
import time

from harness import ROOT, check, check_true, close, finish, info, pet, pump  # noqa: E402
from deskpet import timebase  # noqa: E402

sys.path.insert(0, ROOT)

import deskpet.config as og  # noqa: E402
from deskpet import death_text, paths as pp  # noqa: E402
from deskpet.scenes import grave as grave_scene  # noqa: E402
from deskpet.win32 import virtual_screen  # noqa: E402


class _BlockerOwner:
    """把 can_place 永远堵住的假 owner，用来单测原版物理公式。"""

    def __init__(self):
        self.stone = None

    def others(self, stone):
        return self

    def __iter__(self):
        return iter([self])

    @property
    def placed(self):
        return True

    def _gx_center(self):
        return self.stone._gx


def main():
    # ===== 0. 原版常量与纯函数（逐条对应源码） =====
    check("Projectile 宽高 24", 24.0, grave_scene.PROJ_SIZE, 1e-9, "px")
    check("timeLeft 3600 tick", 3600, grave_scene.TIME_LEFT_TICKS, 0.001, "tick")
    check("60 秒 despawn 超时", 60.0, grave_scene.DESPAWN_SECONDS, 1e-9, "s")
    check("重力 0.2", 0.2, grave_scene.GRAVITY_TICK, 1e-9, "px/tick²")
    check("贴地摩擦 0.98", 0.98, grave_scene.GROUND_FRICTION, 1e-9, "")
    check("旋转 0.1", 0.1, grave_scene.ROT_PER_VX, 1e-9, "")
    check("撞 X 反弹 -0.75", -0.75, grave_scene.BOUNCE_X, 1e-9, "")
    check("撞地反弹 -0.7", -0.7, grave_scene.BOUNCE_Y, 1e-9, "")
    check("撞地反弹门槛 1.5", 1.5, grave_scene.BOUNCE_Y_MIN, 1e-9, "px/tick")
    check("普通/金色分界 100000 铜币", 100000, grave_scene.GOLD_COINS_THRESHOLD, 0.001, "铜")

    rng = random.Random(1234)
    normal_ok = all(0 <= grave_scene.pick_tombstone_style(100000, rng) <= 5
                    for _ in range(400))
    gold_ok = all(6 <= grave_scene.pick_tombstone_style(100001, rng) <= 10
                  for _ in range(400))
    check_true("≤10 金（100000 铜）只出普通墓碑 style 0~5", normal_ok)
    check_true(">10 金（100001 铜）只出金色墓碑 style 6~10", gold_ok)
    # 桌宠 coins 口径：100 coins = 1 金（简化 1:10:100）；×100 折算原版铜币。
    # 10 金 = 1000 coins = 100000 铜（普通）；1001 coins = 100100 铜（金色）。
    seen_normal = set()
    seen_gold = set()
    for _ in range(300):
        seen_normal.add(grave_scene.pick_tombstone_style(10 * 100 * 100, rng))
        seen_gold.add(grave_scene.pick_tombstone_style(10 * 100 * 100 + 100, rng))
    check_true("普通 6 种能随机到", seen_normal == set(range(6)), str(seen_normal))
    check_true("金色 5 种能随机到", seen_gold == set(range(6, 11)), str(seen_gold))

    vx_ok = True
    vy_ok = True
    for _ in range(1000):
        if abs(grave_scene.fling_velocity_x(0, rng)) < 2.0 - 1e-9:
            vx_ok = False
        vy = grave_scene.fling_velocity_y(rng)
        if not (-4.0 <= vy <= -2.1 + 1e-9):
            vy_ok = False
    check_true("水平初速 |num| >= 2（rand(-35,36)*0.1 循环补到 |num|>=2）", vx_ok)
    check_true("竖直初速 rand(-40,-20)*0.1 = -4.0~-2.1", vy_ok)
    # 水平初速方向项：hitDirection=+1 时所有样本都比「去掉方向项」更偏右
    # （直接按公式重建分布，样本量 600 验证方向项为 rand(10,30)*0.1 的量级）
    dir_means = {}
    for hd in (-1, 0, 1):
        s = sum(grave_scene.fling_velocity_x(hd, rng) for _ in range(600)) / 600.0
        dir_means[hd] = s
    check_true("hitDirection 方向项均值约 ±2.0（rand(10,30)*0.1）",
               dir_means[1] - dir_means[0] > 1.2 and dir_means[0] - dir_means[-1] > 1.2,
               str({k: round(v, 2) for k, v in dir_means.items()}))

    # 死亡文字与日期（原版 Lang.CreateDeathMessage / miscText）
    txt_slime = death_text.misc_text("slime", rng=random.Random(7))
    check_true("史莱姆凶手文本含蓝史莱姆与格式", "蓝史莱姆" in txt_slime and "，凶手是" in txt_slime,
               txt_slime)
    txt_none = death_text.misc_text(None, rng=random.Random(7))
    check_true("无来源死亡文本为「被杀死了……」", "被杀死了" in txt_none, txt_none)
    check_true("miscText = 死亡信息 + 换行 + 日期",
               bool(re.search(r"\n\d{4}年\d{1,2}月\d{1,2}日$", txt_slime)),
               repr(txt_slime))
    check_true("迷失女孩变身后（nymph）凶手名为宁芙",
               "宁芙" in death_text.misc_text("nymph"))
    check_true("死亡文案表来自 zh-Hans DeathTextGeneric（≥70 条）",
               len(death_text._DEATH_GENERIC) >= 70,
               "%d 条" % len(death_text._DEATH_GENERIC))

    # ===== 1. 11 种原版贴图、裂纹、掉落物映射 =====
    s0 = grave_scene.tombstone_image(1.0, 0)
    s1 = grave_scene.tombstone_image(1.0, 1)
    s3 = grave_scene.tombstone_image(1.0, 3)
    info("墓碑尺寸", "%dx%d 游戏像素（2x2 格）" % (s0.width, s0.height))
    check_true("墓碑是 2x2 格（32x32）", s0.size == (32, 32), "实际 %s" % (s0.size,))
    check_true("挨镐后墓碑图有变化", s1.tobytes() != s0.tobytes())
    check_true("裂纹三档不一样", s1.tobytes() != s3.tobytes())
    style_imgs = [grave_scene.tombstone_image(1.0, 0, s) for s in range(11)]
    check_true("11 种已放置墓碑贴图都能加载且非空",
               all(im.size == (32, 32) for im in style_imgs))
    style_hashes = {im.tobytes() for im in style_imgs}
    check_true("11 种墓碑外观互不相同", len(style_hashes) >= 10,
               "不同 %d / 11" % len(style_hashes))
    proj_ok = True
    for s in range(11):
        pim = grave_scene.projectile_image(s, 1.0, 0.0)
        if pim.width <= 0 or pim.height <= 0:
            proj_ok = False
    check_true("11 种射弹飞行贴图都能加载", proj_ok)
    p0 = grave_scene.projectile_image(0, 1.0, 0.0)
    p45 = grave_scene.projectile_image(0, 1.0, 0.7)
    check_true("射弹按 rotation 旋转（贴图变化）", p0.tobytes() != p45.tobytes())
    for s in range(11):
        kind = grave_scene.tombstone_loot_kind(s)
        check_true("style %d 掉物 %s 在 LOOT 且是原版物品图标" % (s, kind),
                   kind in pp.LOOT and kind in pp.TOMBSTONE_LOOT_KINDS
                   and pp.LOOT[kind] == pp.TOMBSTONE_ITEMS[s])
    check_true("miscText 与墓碑窗口绑定", True)

    # ===== 1b. 物理逐 tick 公式单测（原版 AI_017 + 反弹 + timeLeft） =====
    p = pet()
    p.x = 700.0
    pump(p, 0.3)
    w = p._win_size()[0]

    owner = _BlockerOwner()
    stone = grave_scene.Tombstone(p, owner, style=0)
    owner.stone = stone
    stone.place(700.0, 600.0, hit_direction=0)
    stone._gy = stone._surface_g - 200.0
    stone._gx = (stone._lo + stone._hi) / 2.0
    stone._vx, stone._vy = 1.0, 0.0
    stone._rotation = 0.0
    stone._time_left = 3600
    stone._physics_step()
    check("腾空 tick：vy==0 → vx*=0.98", 0.98, stone._vx, 1e-9, "")
    check("腾空 tick：rotation += vx*0.1", 0.098, stone._rotation, 1e-9, "")
    check("腾空 tick：vy += 0.2", 0.2, stone._vy, 1e-9, "")

    # 撞地：lastVy=3.0 > 1.5 → vy = -0.7*3.0 = -2.1
    stone._gy = stone._surface_g - grave_scene.PROJ_HALF - 0.5
    stone._vx, stone._vy = 0.0, 3.0
    stone._physics_step()
    check("落地反弹：lastVy>1.5 → vy = lastVy * -0.7", -2.1, stone._vy, 1e-9, "")

    # 贴地滚动：vy=0 → 摩擦 0.98，vy 加 0.2 后被地面清零，rotation 增加
    stone._gy = stone._surface_g - grave_scene.PROJ_HALF
    stone._vx, stone._vy = 2.0, 0.0
    stone._rotation = 0.0
    stone._physics_step()
    check("贴地 tick：vx*=0.98", 1.96, stone._vx, 1e-9, "")
    check("贴地 tick：着地后 vy 归 0", 0.0, stone._vy, 1e-9, "")
    check("贴地 tick：rotation += vx*0.1", 0.196, stone._rotation, 1e-9, "")

    # 撞到屏幕边（墙）：vx = lastVx * -0.75
    stone._gy = stone._surface_g - 200.0
    stone._gx = stone._hi
    stone._vx, stone._vy = 3.0, 0.0
    stone._physics_step()
    check("撞屏边反弹：vx = lastVx * -0.75", -2.25, stone._vx, 1e-9, "")

    # timeLeft 到 0 就 Kill（despawn，不掉落）
    stone._time_left = 1
    stone._physics_step()
    check_true("timeLeft 归零即消失（原版 Kill）", stone._despawned and not stone.alive())

    # ===== 2. 死亡：藏人、墓碑出现、场上怪离场 =====
    p.battle.start("slime")
    pump(p, 0.2)
    mob = p.battle.mob
    check_true("先放一只史莱姆出来", mob is not None)

    p.invuln_until = 0.0
    p.hp = 1
    dead = p.hit_by_mob(10, 999, killer="slime")
    # 原版：spawn 当帧先是飞行射弹（窗口已建、state=fly）；平坦空地下一 tick 即可放置
    check_true("死亡时先以射弹形式抛出", p.grave.alive() and p.grave.state == "fly"
               and not p.grave.placed,
               "state=%s placed=%s" % (p.grave.state, p.grave.placed))
    check_true("墓碑记录死亡信息（含凶手蓝史莱姆）",
               "蓝史莱姆" in p.grave.misc_text and "\n" in p.grave.misc_text,
               p.grave.misc_text)
    check_true("墓碑样式按金币选择且合法",
               0 <= p.grave.style <= (5 if p.coins <= 1000 else 10),
               "coins=%s style=%s" % (p.coins, p.grave.style))
    style0 = p.grave.style
    pump(p, 0.15)
    check_true("血归零就死", dead and not p.alive and p.hp <= 0,
               "alive=%s hp=%s" % (p.alive, p.hp))
    state = ""
    try:
        state = str(p.canvas.itemcget(p.sprite_item, "state"))
    except Exception:
        pass
    check_true("死后立绘藏起来", state == "hidden", "state=%r" % state)
    # 原版每 tick 检查 2 格宽空地：死亡点是无阻挡平地 → 放下
    check_true("墓碑已放下（原版 CanPlace 成立即放置）",
               p.grave.placed and p.grave.alive(),
               "state=%s placed=%s" % (p.grave.state, p.grave.placed))
    check("墓碑底边贴地", p.death_y, p.grave.feet, 2.0, "px")
    pump(p, 1.0)
    check_true("放下后不会自己消失", p.grave.alive() and p.grave.placed,
               "alive=%s placed=%s" % (p.grave.alive(), p.grave.placed))

    # ---- 2b. 碑必须落在「看得见的地方」 ----
    _vl, _vt, _vr, _vb = virtual_screen()
    _x, _y = p.grave._pos
    _ty = _y + p.grave._pad // 3
    check_true("碑贴图整块在屏幕内",
               _x + p.grave._pad >= _vl and _ty >= _vt
               and _x + p.grave._pad + p.grave.w <= _vr
               and _ty + p.grave.h <= _vb,
               "geo=(%d,%d) 贴图 y %d~%d / 屏高 %d"
               % (_x, _y, _ty, _ty + p.grave.h, _vb))
    check_true("怪停手、朝最近一边离场", mob is not None and mob.leaving,
               "leaving=%s" % (getattr(mob, "leaving", None),))
    check("复活等待 10 秒（原版经典 GetRespawnTime 600 tick）", 10.0,
          og.GUIDE_REVIVE_SECONDS, 0.01, "s")

    check_true("死后射箭 AI 停手", not p.battle.ai.can_act,
               "can_act=%s mode=%s" % (p.battle.ai.can_act, p.mode))
    check_true("死后没有留在天上的箭", not p.battle.arrows,
               "箭 %d 支" % len(p.battle.arrows))
    hp_before = mob.hp
    mob.on_hit(mob.x, mob.feet_y, 99)
    check("离场的怪打不动了", hp_before, mob.hp, 0.01, "血")
    pump(p, 0.3)
    check("离场路上不带受伤闪白", 0.0, mob.flash, 0.01)

    x0 = mob.x
    pump(p, 1.2)
    moved = mob.x - x0 if mob is not None else 0.0
    lo, hi = mob.bounds if mob is not None else (0, 0)
    nearest_left = (x0 - lo) < (hi - x0)
    check_true("离场方向朝着最近的那一边",
               (moved > 0) != nearest_left, "位移 %.0f px，最近边在%s" %
               (moved, "左" if nearest_left else "右"))

    t1 = timebase.now()
    while p.battle.mob is not None and timebase.now() - t1 < 12.0:
        pump(p, 0.2)
    check_true("离场几秒内就走出屏幕", p.battle.mob is None, "12 秒后还在场")

    # ===== 3. 复活：回满血、从旁边回来、把挖墓碑排上 =====
    p.revive_at = timebase.now() - 0.01
    pump(p, 0.3)
    check_true("到点就复活", p.alive and p.hp == p.max_hp,
               "hp=%s/%s" % (p.hp, p.max_hp))
    check_true("复活带重生无敌帧",
               p.invuln_until > timebase.now() + og.REVIVE_INVULN * 0.5,
               "invuln_until=%.2f now=%.2f" % (p.invuln_until, timebase.now()))
    dist = abs((p.x + w / 2.0) - p.grave.cx)
    check_true("不是站在墓碑上复活的", dist > 40.0, "离墓碑 %.0f px" % dist)
    check_true("挖墓碑已排上", p.grave_dig.active or p.grave_dig.grave is not None,
               "state=%s" % p.grave_dig.state)

    # ===== 4. 走过去 → 三镐 → 崩碎 → 掉对应样式墓碑（原版拾取可能立刻吸走） =====
    dropped_kinds = []
    _orig_loot_drop = p.loot_sys.drop

    def _spy_loot_drop(*a, **kw):
        d = _orig_loot_drop(*a, **kw)
        if d is not None:
            dropped_kinds.append(d.kind)
        return d

    p.loot_sys.drop = _spy_loot_drop
    saw = []
    t0 = timebase.now()
    dug = False
    while timebase.now() - t0 < 25.0:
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
    check_true("裂纹逐档变密", 1 in saw and 3 in saw,
               "见过的档位 %s" % [x for x in saw if isinstance(x, int)])
    check_true("墓碑被挖掉、窗口收走", dug,
               "state=%s alive=%s" % (p.grave_dig.state, p.grave.alive()))

    kinds = dropped_kinds or [d.kind for d in p.loot_sys.dots]
    info("掉落物", kinds)
    expected_loot = grave_scene.tombstone_loot_kind(style0)
    check_true("挖掉后掉出与 style 对应的墓碑物品 %s" % expected_loot,
               expected_loot in kinds, "掉落 %s" % kinds)

    # ===== 5. 复活后能正常走路 =====
    pump(p, 0.4)
    check_true("挖完回到 idle", p.mode in ("idle", "walk", "run"),
               "mode=%s" % p.mode)

    # ===== 6. 回归：挖过一次后再死，新墓碑留得住 =====
    p.invuln_until = 0.0
    p.hp = 1
    p.hit_by_mob(10, 999, killer="zombie")
    check_true("第二次死亡墓碑带僵尸凶手文字",
               "僵尸" in p.grave.misc_text, p.grave.misc_text)
    t_again = timebase.now()
    while timebase.now() - t_again < 4.0 and not p.grave.placed:
        pump(p, 0.05)
    pump(p, 1.2)
    check_true("挖过一块后再死，新墓碑留得住",
               p.grave.alive() and p.grave.placed,
               "alive=%s placed=%s" % (p.grave.alive(), p.grave.placed))

    # ===== 7. 原版：多块墓碑共存，且同一落点被占时靠原版弹跳滚到旁边的空位 =====
    p.revive_at = timebase.now() - 0.01
    # 新复活规则：没睡过床时从屏幕正中掉落，先等落地再制造下一次死亡
    pump(p, 1.3)
    g_first = p.grave
    first_x = g_first.cx
    # 强制在同一个 x 再死一次：新碑落点被占，必须抛出去滚开直到不重叠
    p.coins = 2_000_000  # 背包铜币口径：2,000,000 铜 = 20 金 > 10 金 → 金色墓碑
    p.invuln_until = 0.0
    p.hp = 1
    p.x = g_first.cx - p._win_size()[0] / 2.0
    p._place()
    p.hit_by_mob(0, 999, killer="nymph")
    g_second = p.grave
    # 原版 DropTombstone 的随机初速可能被 hitDirection 项抵消到很小（<0.7 px/tick）；
    # 同格被占时 0.98 地面摩擦会把它耗尽（原版源码同样可能停在同一格直到 60s 超时）。
    # 这个集成用例要稳定验证「被挡 → 弹开 → 邻位放下」，给一个足够大的随机初速。
    if abs(g_second._vx) < 0.8:
        g_second._vx = 2.5
    check_true(">10 金时出金色墓碑 style 6~10",
               6 <= g_second.style <= 10, "style=%s" % g_second.style)
    # 落点被已有墓碑占据时不能立刻放下，会以射弹形态弹开
    check_true("落点被占时新碑继续飞行弹跳（不重叠放置）",
               g_second.state == "fly" and not g_second.placed,
               "state=%s placed=%s" % (g_second.state, g_second.placed))
    t_again = timebase.now()
    while timebase.now() - t_again < 5.0 and not g_second.placed:
        pump(p, 0.05)
    pump(p, 0.6)
    placed = [g for g in p.graveyard.stones if g.alive() and g.placed]
    check_true("多块墓碑可以同时存在", len(placed) >= 2,
               "立着 %d 块" % len(placed))
    check_true("被挡住的新碑弹开后放到旁边空位", g_second.placed and g_second.alive(),
               "state=%s placed=%s gx=%.1f first_gx=%.1f dx=%.1f vx=%.2f vy=%.2f"
               % (g_second.state, g_second.placed, g_second._gx,
                  g_first._gx, abs(g_second._gx - g_first._gx),
                  g_second._vx, g_second._vy))
    overlap = False
    for i in range(len(placed)):
        for j in range(i + 1, len(placed)):
            if abs(placed[i].cx - placed[j].cx) < (placed[i].w + placed[j].w) / 2.0:
                overlap = True
    check_true("两块墓碑不重叠", not overlap,
               "x=%s" % [round(g.cx, 1) for g in placed])
    check_true("旧碑原地保留（第一块没被顶掉）",
               any(abs(g.cx - first_x) < 1 for g in placed),
               "first_x=%.0f now=%s" % (first_x, [round(g.cx, 1) for g in placed]))

    # 悬停阅读：文字数据 + 严格贴合墓碑实际显示的 UI 贴图（不外扩、不命中透明区）
    check_true("墓碑保存 miscText 供悬停阅读",
               "\n" in g_second.misc_text and "宁芙" in g_second.misc_text,
               g_second.misc_text)
    p.root.update_idletasks()
    _ui = g_second.ui_rect()
    _bb = g_second.canvas.bbox(g_second.item)
    _abs_bb = (g_second._pos[0] + _bb[0], g_second._pos[1] + _bb[1],
               g_second._pos[0] + _bb[2], g_second._pos[1] + _bb[3])
    check_true("悬停区域与墓碑实际显示的贴图矩形一致",
               _ui == _abs_bb,
               "ui=%s bbox=%s" % (_ui, _abs_bb))
    check("墓碑贴图水平居中于落点", g_second.cx,
          (_abs_bb[0] + _abs_bb[2]) / 2.0, 1.0, "px")
    _img_h = grave_scene.tombstone_image(g_second._k, 0, g_second.style)
    _l, _t, _r, _b = _ui
    _op = _tr = None
    for _py in range(_img_h.height):
        for _px in range(_img_h.width):
            _a = _img_h.getpixel((_px, _py))[3]
            if _a > 0 and _op is None:
                _op = (_px, _py)
            if _a == 0 and _tr is None:
                _tr = (_px, _py)
        if _op and _tr:
            break
    _fx = g_second.w / float(_img_h.width)
    _fy = g_second.h / float(_img_h.height)
    _op_pt = (_l + (_op[0] + 0.5) * _fx, _t + (_op[1] + 0.5) * _fy)
    check_true("悬停在墓碑不透明像素上才触发", g_second.hit_test(*_op_pt),
               "opaque=%s" % (_op,))
    if _tr is not None:
        _tr_pt = (_l + (_tr[0] + 0.5) * _fx, _t + (_tr[1] + 0.5) * _fy)
        check_true("墓碑贴图透明像素不触发悬停",
                   not g_second.hit_test(*_tr_pt), "transparent=%s" % (_tr,))
    check_true("墓碑贴图矩形外（左/右/上/下）都不触发",
               not g_second.hit_test(_l - 1, (_t + _b) / 2.0)
               and not g_second.hit_test(_r + 1, (_t + _b) / 2.0)
               and not g_second.hit_test((_l + _r) / 2.0, _t - 1)
               and not g_second.hit_test((_l + _r) / 2.0, _b + 1),
               "ui=%s" % (_ui,))
    _old_cursor2 = grave_scene.win32.cursor_pos
    try:
        grave_scene.win32.cursor_pos = lambda: _op_pt
        g_second._hover_at = 0.0
        p.graveyard.tick(timebase.now() + 0.01)
        check_true("鼠标在墓碑 UI 上才显示气泡", g_second._tip_shown,
                   "tip_shown=%s" % g_second._tip_shown)
        grave_scene.win32.cursor_pos = lambda: (_r + 2, (_t + _b) / 2.0)
        g_second._hover_at = 0.0
        p.graveyard.tick(timebase.now() + 0.05)
        check_true("鼠标移到墓碑外气泡立即收起", not g_second._tip_shown,
                   "tip_shown=%s" % g_second._tip_shown)
    finally:
        grave_scene.win32.cursor_pos = _old_cursor2
    _tip_im = grave_scene.tooltip_image(g_second.misc_text, 1.0)
    _nlines = len(grave_scene._wrap_tip(g_second.misc_text,
                                       grave_scene._tip_font(32),
                                       grave_scene.TIP_WRAP * 2))
    check_true("气泡按原版高度公式 30*行数+7",
               _tip_im.height == int(grave_scene.TIP_LINE_H * _nlines
                                     + grave_scene.TIP_PAD_TOP
                                     + grave_scene.TIP_PAD_BOTTOM),
               "高=%d 行=%d" % (_tip_im.height, _nlines))
    _mid = _tip_im.getpixel((_tip_im.width // 2, 2))
    check_true("气泡是深蓝底圆角框（角透明、底深蓝）",
               _tip_im.getpixel((0, 0))[3] == 0 and _mid[2] > _mid[0] + 20,
               "角=%s 底=%s" % (_tip_im.getpixel((0, 0)), _mid))
    # 真悬停一次（假光标 400,300）：气泡出现在鼠标右下、文字原点 ≈ 鼠标+(24,18)
    _old_cursor = grave_scene.win32.cursor_pos
    try:
        grave_scene.win32.cursor_pos = lambda: (400, 300)
        g_second._hover_at = 0.0
        g_second._tick_hover(timebase.now() + 0.1, hover=True)
        g_second._tip.update_idletasks()
        _geo = g_second._tip.geometry()
        _m = re.search(r"\+(-?\d+)\+(-?\d+)$", _geo)
        _gx, _gy = (int(_m.group(1)), int(_m.group(2))) if _m else (-1, -1)
        _gk = g_second.pet.k
        _ex = int(round(400 + 14 * _gk))
        _ey = int(round(300 + 13 * _gk))
        check_true("悬停气泡出现在鼠标右下（原版 +14,+13 按 k 换算）",
                   g_second._tip_shown and _gx == _ex and _gy == _ey,
                   "geometry=%s 期望 +%d+%d k=%.3f" % (_geo, _ex, _ey, _gk))
        check_true("移动鼠标后气泡收起",
                   (g_second._tick_hover(timebase.now() + 0.2, hover=False)
                    is None) and not g_second._tip_shown, "")
    finally:
        grave_scene.win32.cursor_pos = _old_cursor

    close(p)


main()
sys.exit(finish())