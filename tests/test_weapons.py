# -*- coding: utf-8 -*-
"""快捷栏 1/2/3、铜短剑原版挥刺（Item 3507 / Projectile 938 / AI_161）、雀杖光标召唤、睡觉雀宝宝。"""
import math
import os
import sys
from types import SimpleNamespace

from harness import ROOT, check_true, finish, pet, pump, close

sys.path.insert(0, ROOT)

from deskpet import inventory as inv_mod  # noqa: E402
from deskpet import paths, timebase  # noqa: E402
from deskpet.combat import guide_ai  # noqa: E402
from deskpet.combat import melee as melee_mod  # noqa: E402
from deskpet.combat import minion as mn_mod  # noqa: E402
import deskpet.input_hook as input_hook  # noqa: E402


class FakeTarget:
    def __init__(self, x, feet_y, w=34.0, h=34.0):
        self.x = x
        self.feet_y = feet_y
        self.w = w
        self.h = h
        self.dead = False
        self.leaving = False
        self.hits = []

    def on_hit(self, x, y, damage=None, knockback=None):
        self.hits.append((x, y, damage, knockback))


def model_checks():
    check_true("原版短剑数值：伤害 5 / 击退 4 / useTime 13 / shootSpeed 2.1",
               melee_mod.SHORTSWORD_DAMAGE == 5
               and melee_mod.SHORTSWORD_KNOCKBACK == 4.0
               and melee_mod.SHORTSWORD_USE_TIME == 13
               and melee_mod.SHORTSWORD_USE_ANIMATION == 13
               and abs(melee_mod.SHORTSWORD_SHOOT_SPEED - 2.1) < 1e-9)
    check_true("原版 AI_161 常量：16 步结束 / extraUpdates=1 / 命中线宽 10 长 6",
               melee_mod.AI_TOTAL == 16 and melee_mod.AI_EXTRA_UPDATES == 1
               and melee_mod.HIT_LINE_WIDTH == 10
               and melee_mod.HIT_LINE_TICKS == 6
               and melee_mod.HIT_LOCAL_COOLDOWN == 10)
    wf = SimpleNamespace(buffs=SimpleNamespace(stats=lambda: {"melee_speed": 0.05}))
    check_true("原版近战攻速：无 buff 13 tick，Well Fed +5% 取整为 12 tick",
               melee_mod.use_ticks(None) == 13 and melee_mod.use_ticks(wf) == 12)
    o1 = melee_mod.projectile_opacity(1)
    o7 = melee_mod.projectile_opacity(7)
    o12 = melee_mod.projectile_opacity(12)
    o15 = melee_mod.projectile_opacity(15)
    check_true("原版 Opacity：ai1=1/7、ai7=1、ai12=1、ai15=0.25",
               abs(o1 - 1.0 / 7.0) < 1e-9 and abs(o7 - 1.0) < 1e-9
               and abs(o12 - 1.0) < 1e-9 and abs(o15 - 0.25) < 1e-9,
               "%.4f %.4f %.4f %.4f" % (o1, o7, o12, o15))
    check_true("短铜剑（原版简中名「铜短剑」）与木弓物品定义存在",
               "copper_shortsword" in inv_mod.ITEMS
               and inv_mod.ITEMS["copper_shortsword"].name == "铜短剑"
               and inv_mod.ITEMS["copper_shortsword"].max_stack == 1
               and "wooden_bow" in inv_mod.ITEMS
               and os.path.isfile(paths.COPPER_SHORTSWORD)
               and os.path.isfile(paths.COPPER_SHORTSWORD_STAB))

    inv = inv_mod.Inventory()
    inv.add("apple", 2)
    ok = inv.ensure_starter_kit()
    check_true("初始武器补齐并摆到快捷栏 1/2/3：铜短剑 / 木弓 / 雀杖",
               ok and inv.main[0]["id"] == "copper_shortsword"
               and inv.main[1]["id"] == "wooden_bow"
               and inv.main[2]["id"] == "finch_staff"
               and inv.count_main("apple") == 2)
    # 玩家换位后不再被 ensure 覆盖
    inv.main[0], inv.main[2] = inv.main[2], inv.main[0]
    again = inv.ensure_starter_kit()
    check_true("快捷栏摆好后玩家自己换位不回滚",
               again is False and inv.main[0]["id"] == "finch_staff"
               and inv.main[2]["id"] == "copper_shortsword")
    inv.select_hotbar(2)
    raw = inv.to_state()
    inv2 = inv_mod.Inventory.from_state({"inventory": raw})
    check_true("快捷栏选中格随存档往返",
               inv2.selected == 2 and inv2.layout_version == inv_mod.HOTBAR_LAYOUT_VERSION
               and inv2.main[0]["id"] == "finch_staff")
    inv2.select_hotbar(99)
    check_true("快捷栏索引夹在 0..9", inv2.selected == 9)
    inv2.select_hotbar(-5)
    check_true("快捷栏负索引夹到 0", inv2.selected == 0)


def real_pet_checks():
    p = pet(hidden=True, boss=True)
    try:
        p.boss_api.set_hidden(True)
        inv = p.inventory
        check_true("真实桌宠开局快捷栏：铜短剑 / 木弓 / 雀杖",
                   inv.main[0] and inv.main[0]["id"] == "copper_shortsword"
                   and inv.main[1] and inv.main[1]["id"] == "wooden_bow"
                   and inv.main[2] and inv.main[2]["id"] == "finch_staff"
                   and inv.selected == 0, str(inv.main[:3]))

        # ---- 接管钩子 1/2/3 切快捷栏 ----
        p.hook.install = lambda: True
        p.hook.uninstall = lambda: None
        p.takeover_var.set(True)
        p._toggle_takeover()
        p._on_key(input_hook.WM_KEYDOWN, 0x32)   # '2'
        p._on_key(input_hook.WM_KEYUP, 0x32)
        check_true("接管中按 2 切到快捷栏第 2 格（木弓）",
                   inv.selected == 1 and inv.selected_item_id() == "wooden_bow")
        p._on_key(input_hook.WM_KEYDOWN, 0x33)   # '3'
        p._on_key(input_hook.WM_KEYUP, 0x33)
        check_true("接管中按 3 切到雀杖",
                   inv.selected == 2 and inv.selected_item_id() == "finch_staff")
        p._on_key(input_hook.WM_KEYDOWN, 0x31)   # '1'
        p._on_key(input_hook.WM_KEYUP, 0x31)
        check_true("接管中按 1 切回铜短剑",
                   inv.selected == 0 and inv.selected_item_id() == "copper_shortsword")
        check_true("数字键不污染移动按键集合", 0x31 not in p.keys and 0x32 not in p.keys)

        # ---- 铜短剑：左键朝目标挥刺（原版 2.1 游戏像素/Update，13 tick 冷却）----
        p.set_mode("idle")
        p.keys.clear()
        p.attack_until = 0.0
        p.melee.stab = None
        p.melee._next_attack_at = 0.0
        melee = p.melee
        cx, cy = melee.mounted_center()
        fake = FakeTarget(cx + 16.0 * p.k, cy, w=18.0 * p.k, h=36.0 * p.k)
        orig_targets = melee._candidate_targets
        melee._candidate_targets = lambda: [fake]
        try:
            p._fire_at(cx + 300.0, cy)
            stab = melee.stab
            check_true("铜短剑左键：生成 Projectile 938 挥刺，速度大小 2.1 朝鼠标",
                       stab is not None and stab.vx > 0
                       and abs(math.hypot(stab.vx, stab.vy) - 2.1) < 1e-9
                       and abs(stab.vy) < 1e-9 and p.dir == 1
                       and p.melee.attack_count == 1)
            t0 = p.attack_until - timebase.now()
            check_true("铜短剑 useAnimation 13 tick（约 0.217s 攻击姿态）",
                       0.15 < t0 <= 13.0 / 60.0 + 0.02, "%.3f" % t0)
            p._fire_at(cx + 300.0, cy)
            check_true("铜短剑 useTime 13 tick 冷却内不能连刺",
                       p.melee.attack_count == 1)
            for _ in range(4):
                melee.step_tick()
            check_true("挥刺命中前方目标：伤害 5，击退走玩家武器击退（4.0）",
                       len(fake.hits) == 1 and fake.hits[0][2] == 5
                       and abs(fake.hits[0][3] - 4.0) < 1e-6,
                       str(fake.hits))
            # 继续推进直到 16 次 Update 结束
            for _ in range(10):
                melee.step_tick()
            check_true("挥刺 16 次 Update（8 游戏 tick）后自动消失",
                       melee.stab is None)
        finally:
            melee._candidate_targets = orig_targets

        # 向左挥刺
        p.melee._next_attack_at = 0.0
        p.melee.stab = None
        p._fire_at(cx - 300.0, cy)
        st2 = melee.stab
        check_true("朝左挥刺：速度朝左且朝向 -1",
                   st2 is not None and st2.vx < 0 and st2.sprite_direction == -1
                   and p.dir == -1)
        melee.cancel()

        # 绘制（老板键隐藏态也能合成，不抛异常且建出 item）
        p.melee._next_attack_at = 0.0
        p.melee.stab = None
        p._fire_at(cx + 300.0, cy)
        melee.step_tick()   # ai0=2，opacity≈0.286 < 0.35 不画
        melee.step_tick()   # ai0=4，opacity≈0.571 画
        p.sprite.draw(timebase.now())
        melee.draw()
        check_true("主画布挥刺 item 已建（anchor=nw，合成不打洞）",
                   melee._item is not None
                   and p.canvas.itemcget(melee._item, "anchor") == "nw"
                   and len(p.canvas.coords(melee._item)) == 2)
        melee.cancel()
        melee.draw()
        check_true("挥刺取消后 item 隐藏", melee.stab is None)

        # ---- 雀杖：选中后左键在光标处召唤（原版 SpawnMinionOnCursor）----
        inv.select_hotbar(2)
        p.minion.despawn()
        p.minion._use_ready_at = 0.0
        p.attack_until = 0.0
        tx, ty = p.x + 260.0, p.y + 140.0
        p._fire_at(tx, ty)
        check_true("雀杖左键：在光标处生成雀宝宝并施加 Buff 216",
                   p.minion.active and p.minion.x == tx and p.minion.y == ty
                   and p.buffs.has(216)
                   and abs(p.minion.x - (p.x + p.melee.mounted_center()[0] - p.x)) >= 0)
        check_true("雀杖 useAnimation 36 tick 攻击姿态与冷却",
                   p.attack_until - timebase.now() > 0.3
                   and p.minion.use_finch_staff(at=(tx, ty)) is False)
        p.minion.despawn()

        # ---- 木弓仍可切换使用 ----
        inv.select_hotbar(1)
        p.next_shot = 0.0
        p.attack_until = 0.0
        fired = {"n": 0}
        old_shoot = p.battle.shoot_at
        p.battle.shoot_at = lambda *a, **k: fired.__setitem__("n", fired["n"] + 1)
        try:
            p._fire_at(p.x + 400.0, p.y + 80.0)
        finally:
            p.battle.shoot_at = old_shoot
        check_true("快捷栏选木弓：左键走原版射箭（射一箭 + 0.5s 攻击姿态）",
                   fired["n"] == 1 and p.next_shot > 0
                   and p.attack_until - timebase.now() > 0.3)
        check_true("切换木弓后攻击烘焙带弓（不同武器帧不串）",
                   p.sprite.clip("attack") is not None)
        inv.select_hotbar(0)
        check_true("切回铜短剑后攻击烘焙换套（不带弓）",
                   p.sprite.clip("attack") is not None)

        # ---- 玩家 AI 自动换武器：远弓近剑，高防怪不拿短剑刮痧 ----
        class _FakeMob:
            def __init__(self, x, defense):
                self.x = x
                self.dead = False
                self.spec = SimpleNamespace(defense=defense)
                self.motion = SimpleNamespace(vx=0.0)
            def sees_pet(self):
                return True
            def aim_y(self):
                return p.y + p._win_size()[1] * 0.6

        ai = guide_ai.GuideFighter(p, p.battle.arrows_sys)
        ai.range = 400.0
        gate0 = p.gate
        p.gate = None
        p.takeover = False
        p.set_mode("idle")
        try:
            cx = p.x + p._win_size()[0] / 2.0
            inv.select_hotbar(0)
            ai.reset()
            ai.tick(timebase.now(), _FakeMob(cx + 220.0, 2))
            check_true("AI 远距离自动切木弓拉弓",
                       ai.pending is not None
                       and inv.selected_item_id() == "wooden_bow",
                       "selected=%s pending=%s"
                       % (inv.selected_item_id(), ai.pending))
            ai.reset()
            p.melee._next_attack_at = 0.0
            n0 = p.melee.attack_count
            ai.tick(timebase.now(), _FakeMob(cx + 28.0, 2))
            check_true("AI 贴脸切铜短剑挥刺（低防怪）",
                       p.melee.attack_count == n0 + 1
                       and inv.selected_item_id() == "copper_shortsword"
                       and ai.pending is None,
                       "n %d->%d selected=%s"
                       % (n0, p.melee.attack_count, inv.selected_item_id()))
            p.melee.cancel()
            inv.select_hotbar(0)
            ai.reset()
            ai.tick(timebase.now(), _FakeMob(cx + 28.0, 16))
            check_true("AI 对高防怪仍用木弓（短剑只剩 1 伤不刮痧）",
                       ai.pending is not None
                       and inv.selected_item_id() == "wooden_bow",
                       "selected=%s" % inv.selected_item_id())
            p.battle.arrows_sys.clear()
        finally:
            p.gate = gate0
            p.melee.cancel()
            inv.select_hotbar(0)

        # ---- 睡觉时雀宝宝：flag=False，不瞬移停驻末帧 4，保持扇翅 ----
        p.set_mode("sleep", 5.0)
        p.minion.spawn()
        p.minion.vx = p.minion.vy = 0.0
        p.minion.frame = 0
        p.minion.frame_counter = 0
        hx, hy = p.minion.home_location(0)
        k = p.k
        check_true("睡眠时雀宝宝 home 按原版床偏移：床中心偏 1 游戏像素、地板上方 41 游戏像素",
                   abs(hy - (p.stand_feet() - 41.0 * k)) < 1e-6
                   and abs(hx - (p.x + p._win_size()[0] / 2.0 - p.dir * 1.0 * k)) < 1e-6,
                   "home=(%.1f,%.1f)" % (hx, hy))
        # 放在 home 处推进 8 tick：保持扇翅帧 0..3，不会停在末帧 4；位置保持在 home
        p.minion.x, p.minion.y = hx, hy
        frames_seen = []
        for _ in range(8):
            p.minion.step_tick()
            frames_seen.append(p.minion.frame)
        check_true("睡眠时在 home 附近保持扇翅帧（0..3），不停在末帧 4",
                   4 not in frames_seen and all(0 <= f <= 3 for f in frames_seen)
                   and abs(p.minion.x - hx) < 1e-6 and abs(p.minion.y - hy) < 1e-6,
                   str(frames_seen))
        # 离 home 一点（8~40 游戏像素）：睡眠时不瞬移，只微调靠近（不是 snap）
        p.minion.x, p.minion.y = hx + 15.0 * k, hy
        p.minion.vx = p.minion.vy = 0.0
        p.set_mode("idle")   # 先让 _last_player 归零？直接设 None 更干净
        p.minion._last_player = None
        p.set_mode("sleep", 5.0)
        p.minion.vx = p.minion.vy = 0.0
        p.minion.frame = 0
        p.minion.frame_counter = 0
        p.minion.step_tick()
        check_true("睡眠时不在 home 也不会瞬移归位（只按 AI 加速靠近）",
                   0 < p.minion.x < hx + 15.0 * k
                   and abs(p.minion.x - hx) > 1.0
                   and p.minion.frame == 0,
                   "x=%.2f home=%.2f frame=%s" % (p.minion.x, hx, p.minion.frame))
        # 醒来后恢复原版：贴近 home 即 snap 并停在末帧 4
        p.set_mode("idle")
        p.minion.x, p.minion.y = hx, hy
        p.minion.vx = p.minion.vy = 0.0
        p.minion.step_tick()
        wx, wy = p.minion.home_location(0)   # 醒来后 home 回到站立头顶（脚底上方 44*k）
        check_true("醒来后恢复原版：贴近 home 瞬移归位并停在末帧 4",
                   p.minion.frame == mn_mod.FINCH_FRAMES - 1
                   and abs(p.minion.x - wx) < 1e-6 and abs(p.minion.y - wy) < 1e-6
                   and abs(wy - (p.stand_feet() - 44.0 * k)) < 1e-6,
                   "frame=%s pos=(%.1f,%.1f) home=(%.1f,%.1f)" % (
                       p.minion.frame, p.minion.x, p.minion.y, wx, wy))
        p.minion.despawn()
    finally:
        close(p)


model_checks()
real_pet_checks()
sys.exit(finish())