# -*- coding: utf-8 -*-
"""状态机：一个状态一个函数，外加两条路径（自己走 / 玩家接管）共用的下落与跳跃。

搬出 app.py 的原因写在任务清单里：`_tick` 是一条 150 行的 elif 链，`_tick_takeover`
又是一条 110 行的链，两条各写了一遍「掉下去 / 跳起来 / 落地」的物理。
后果是历年 bug 都只在一条路径上修好：

* 按 S 下平台原地冒灰 —— 因为 ignore_land 只在一份物理里判
* 跳过界落不住 —— 因为只有一份物理回问了「半路踩到平台没」
* 接管时「啪」一下瞬移落地 —— 因为 `elif takeover` 排在 `elif fall` 前面，
  fall 分支在接管时根本轮不到，只好再抄一份

现在下落只有 `tick_fall`、跳跃只有 `tick_jump`，两条路径都调它们。
"""
from __future__ import annotations
from deskpet import timebase

import random
import time

import deskpet.config as og
import deskpet.fx as fx
import deskpet.input_hook as input_hook
from deskpet.body import fall_step, is_airborne, jump_step
from deskpet.win32 import virtual_screen


# 自动跳窗口（自己随机跑别人标题栏上站着）：关掉，只在菜单里手动触发
AUTO_PERCH = False

# 下面犯困频率/概率、落地扬尘门限、落地补偿时长均为桌面观感值：原版玩家不会自发
# 犯困睡觉，wiki 无对照数值，未照搬原版，列入待评估。
# 自己犯困：每隔这么久掷一次骰子，掷中就睡一觉（时长在 ui/actions.sleep）
DOZE_GAP = (70.0, 190.0)
DOZE_CHANCE = 0.45

# 落地扬灰的门限（游戏像素 / tick，乘世界缩放）：慢慢滑下来那种别跟着冒烟
DUST_IMPACT = 5.0
# 落地补偿动作的时长（秒）：掉下来砸地上 / 半路踩到平台，脚步压力不一样
LAND_AFTER_DROP = 0.26
LAND_ON_PLATFORM = 0.2


# --------------------------------------------------------------------------- #
# 两条路径共用的物理
# --------------------------------------------------------------------------- #
def tick_fall(pet, dt, ground_y, dust=True):
    """下落一帧。落到地面或半路踩到平台就切 land，返回 True 表示还悬在空中。"""
    prev_feet = pet.y + pet._win_size()[1]
    zoom = getattr(pet, "zoom", pet.k)
    pet.y, pet.vy = fall_step(pet.y, pet.vy, dt, zoom)
    feet = pet.y + pet._win_size()[1]
    if pet.y >= ground_y:
        impact = abs(pet.vy)
        pet.y = ground_y
        pet.vy = 0.0
        if dust and impact > og.v(DUST_IMPACT, zoom):
            pet.spawn_dust(max(3, min(8, int(impact / og.v(220.0 / 60.0, zoom)))))
        pet.set_mode("land", LAND_AFTER_DROP)
        return False
    if pet._try_land_platform(prev_feet, feet):
        # 半路踩到别的平台（窗口顶边 / 任务栏）：站上去，别一路掉到底
        pet.set_mode("land", LAND_ON_PLATFORM)
        return False
    return True


def tick_jump(pet, dt, ground_y, holding=True):
    """腾空一帧。落回地面或半路踩到平台就切 land，返回 True 表示还在空中。"""
    h = pet._win_size()[1]
    prev_feet = pet.y + h
    pet.jz, pet.jv, pet.jump_hold = jump_step(
        pet.jz, pet.jv, dt, pet.zoom,
        getattr(pet, "jump_hold", 0.0), holding)
    if pet.jz <= 0.0:
        pet.jz = 0.0
        pet.jv = 0.0
        pet.jump_hold = 0.0
        if not pet._try_land_platform(prev_feet, ground_y + h):
            pet.y = ground_y
        pet.set_mode("land", LAND_ON_PLATFORM)
        return False
    new_y = ground_y - pet.jz
    # 下落途中跨过某块平台的顶边就地站住。以前只在「跳回原地」那一刻问一次，
    # 跳上窗口标题栏这种半路能踩的永远判不到 —— 看着就是「跳上去了又掉下来」。
    if pet.jv < 0.0 and pet._try_land_platform(prev_feet, new_y + h):
        pet.jz = 0.0
        pet.jv = 0.0
        pet.jump_hold = 0.0
        pet.set_mode("land", LAND_ON_PLATFORM)
        return False
    pet.y = new_y
    return True


# --------------------------------------------------------------------------- #
# 自己走：一个状态一个函数
# --------------------------------------------------------------------------- #
def state_idle(pet, t, dt, ground_y):
    """站着：先捡脚下的东西，其次去站窗口（默认关），最后才是自己瞎逛。"""
    # 原版松手后按 runSlowdown 滑停（不会一帧瞬停），停下前保持落地
    if abs(getattr(pet, "vx_tick", 0.0)) > 1e-4:
        pet.step_run_x(0, dt, on_ground=True)
        pet._place()
    fighting = pet.battle.active or pet.event.active
    gate = getattr(pet, "gate", None)
    # 有人占着更高优先级的活儿（玩家动作 / 打怪 / 挖碑 / 捡东西）就别自己找事做
    busy = gate is not None and not gate.allows("idle")
    # 地上有东西就先捡东西，捡完了才轮到自己瞎逛。
    # 站在平台上也算：同一层掉的战利品凭什么不捡（以前 `not self.perch`
    # 把整个平台上的人都排除在外，打赢了钱就躺在脚边没人要）
    # 跟随鼠标的也照样捡：跟随现在会让路给 `loot_sys.target`，
    # 不然勾着跟随就永远不收钱，看着像捡东西又坏了。
    if (pet.loot and not pet.dragging and not fighting
            and not pet.takeover
            and (gate is None or gate.allows("loot_walk"))):
        if gate is not None:
            gate.hold("loot_walk", 0.8)
        pet.loot_sys.go()
    # 隔一阵子跳到前台窗口的标题栏上站一会儿（AUTO_PERCH 关着就只剩菜单手动触发）
    elif (not busy and AUTO_PERCH and timebase.now() > pet.next_perch
            and not pet.dragging and not fighting and not pet.perch
            and not pet.follow and not pet.takeover):
        pet.next_perch = timebase.now() + random.uniform(70, 160)
        if random.random() < 0.6:
            pet.perch_on_window()
    # 犯困：跟瞎逛一样是「自己的事」，但优先级更低一档 —— 有活干（打架 / 捡钱 /
    # 跟着鼠标走）就先不睡。睡着的时长和「被怪吵醒」在 ui/actions.sleep 与
    # 各场景的 start() 里。走 doze() 而不是 sleep()：AI 犯困不该占玩家级闸门。
    elif (not busy and timebase.now() > pet.next_doze and not pet.dragging
            and not fighting and not pet.perch and not pet.takeover
            and pet.loot_sys.target is None):
        pet.next_doze = timebase.now() + random.uniform(*DOZE_GAP)
        if random.random() < DOZE_CHANCE:
            pet.doze()
    # 跟随鼠标 / 接管时不自己乱逛：否则漫游会偷偷改 target_x、还会插一段转身，
    # 和「去鼠标那儿」抢同一个目标，人就会停在原地一直迈步。
    elif (not busy and timebase.now() > pet.next_wander and not pet.dragging
            and not fighting and not pet.perch and not pet.follow
            and not pet.takeover):
        if random.random() < 0.55:
            pet.wander()
        else:
            pet.next_wander = timebase.now() + random.uniform(10, 22)


def state_walk(pet, t, dt, ground_y):
    """走 / 跑同一套：按原版玩家水平加速度/减速朝 target_x 走，到了就回 idle。

    原版没有「跑 1.6 倍」，walk / run 的位移上限都是 3.0 px/tick；
    区别只在动画状态。到点前会提前反向制动，免得按 0.2 px/tick² 的
    原版减速冲过头。
    """
    dx = pet.target_x - pet.x
    v = float(getattr(pet, "vx_tick", 0.0))
    sign = 1 if dx >= 0 else -1
    slow = og.PLAYER_RUN_SLOWDOWN
    boost = 1.0 + pet.buffs.stats().get("move_speed", 0.0)
    reverse_decel = slow + og.PLAYER_RUN_ACCEL * boost

    if abs(dx) < 2.0 and abs(v) < 0.25:
        pet.vx_tick = 0.0
        pet.vx = 0.0
        pet._fleeing = False
        pet.loot_sys.target = None
        pet.set_mode("idle")
        pet.next_wander = timebase.now() + random.uniform(6, 16)
        return

    vt = v * sign                       # 朝目标方向的速度（游戏 px/tick）
    brake_dist = (vt * vt) / (2.0 * reverse_decel) if vt > 0.0 else 0.0
    if abs(dx) <= brake_dist + 0.8:
        # 快到目标：朝反方向按键制动（原版玩家松手/反向操作）
        control = -sign if vt > 0.05 else 0
    else:
        control = sign
    pet.dir = sign
    prev_x = pet.x
    pet.step_run_x(control, dt, on_ground=True)
    # 贴近目标且速度已经很小：直接落点收步，避免亚像素来回抖
    if abs(pet.target_x - pet.x) < 2.5 and abs(pet.vx_tick) < 0.6:
        pet.x = pet.target_x
        pet.vx_tick = 0.0
        pet.vx = 0.0
    pet.y += (ground_y - pet.y) * min(1.0, dt * 12)
    pet._place()
    if abs(pet.target_x - pet.x) < 2.0 and abs(pet.vx_tick) < 0.25:
        pet.vx_tick = 0.0
        pet.vx = 0.0
        pet._fleeing = False
        pet.loot_sys.target = None
        pet.set_mode("idle")
        pet.next_wander = timebase.now() + random.uniform(6, 16)
        return
    # 兜底：顶到屏幕边或被夹住，一步都挪不动时别再原地踏步
    if abs(pet.x - prev_x) < 0.02 and (t - pet.mode_t0) > 0.5:
        pet.vx_tick = 0.0
        pet.vx = 0.0
        pet._fleeing = False
        pet.set_mode("idle")
        pet.next_wander = timebase.now() + random.uniform(6, 16)


def state_turn(pet, t, dt, ground_y):
    """原地转身：转到一半才翻面，翻完接着做原来想做的事。"""
    if t - pet.mode_t0 > 0.62:
        pending = getattr(pet, "_pending_dir", None)
        if pending is not None:
            pet.dir = pending
            pet._pending_dir = None
        nxt = getattr(pet, "_after_turn", None)
        pet._after_turn = None
        pet.set_mode(nxt or "idle")


def state_drag(pet, t, dt, ground_y):
    """被拎着：松手之后才开始往下掉。"""
    if not pet.dragging and pet.mode_until and t > pet.mode_until:
        pet.set_mode("fall")


def state_fall(pet, t, dt, ground_y):
    tick_fall(pet, dt, ground_y)
    # 落地那一帧也必须挪窗口。以前写成「还在空中才 _place」，落点只改了 y 没落到窗口上：
    # 脚底已经站在平台顶，画面还停在上一帧的半空，要等 land 结束、站平台平滑或开始走路
    # 才补上——看着就是「快落地时浮空顿一下，再掉到平台上」。
    pet._place()


def state_jump(pet, t, dt, ground_y):
    tick_jump(pet, dt, ground_y)
    pet._place()


def state_land(pet, t, dt, ground_y):
    if t - pet.mode_t0 > 0.26:
        pet.set_mode("idle")
        pet.next_wander = timebase.now() + random.uniform(5, 12)


def state_timed(pet, t, dt, ground_y):
    """带播放窗口的一次性动作：睡 / 吃 / 摸头 / 换色 / 打滚 / 蜷缩 / 射箭。"""
    m = pet.mode
    if m == "eat":
        # 原版 ItemCheck_EmitFoodParticles：动画期间每 tick 50% 喷 Dust 284。
        # state_timed 按 GUI 帧间隔跑，这里按已过 tick 补齐每个 tick 的判定，
        # 保证 30Hz 渲染下粒子总量和原版 60Hz 一致。
        elapsed_ticks = int(max(0.0, t - pet.mode_t0) / og.TICK)
        last = int(getattr(pet, "_eat_dust_ticks", 0))
        upto = min(elapsed_ticks, og.EAT_TICKS)
        if upto > last:
            import deskpet.fx as fx
            for _k in range(last, upto):
                if random.random() < og.FOOD_DUST_CHANCE:
                    fx.food_dust(pet, 1)
            pet._eat_dust_ticks = upto
        # 原版效果/扣物品已在起手 tick 结算（actions.feed → _apply_food），
        # 这里只负责播放 17 tick 动画，时间到回待机，不再二次结算。
        if pet.mode_until and t > pet.mode_until:
            pet.set_mode("idle")
        return
    if pet.mode_until and t > pet.mode_until:
        pet.set_mode("idle")


# 状态 → 处理函数。加状态：这里加一行（并把帧表加进 sprite.CLIPS），
# 不要再往主循环里塞 elif
DISPATCH = {
    "idle": state_idle,
    "walk": state_walk,
    "run": state_walk,
    "turn": state_turn,
    "drag": state_drag,
    "fall": state_fall,
    "jump": state_jump,
    "land": state_land,
    "sleep": state_timed,
    "eat": state_timed,
    "pet": state_timed,
    "transform": state_timed,
    "roll": state_timed,
    "curl": state_timed,
    "attack": state_timed,
    "hurt": state_timed,
    "chop": state_timed,      # 砍树：时长由 scenes/tree.py 管，这里只负责定格站住
    "mine": state_timed,      # 挖矿：时长由 scenes/mining.py 管
    "fish": state_timed,      # 钓鱼：时长由 scenes/fishing.py 管
}


def run(pet, t, dt, ground_y):
    """自己走的那条路径：按当前状态派发。"""
    DISPATCH.get(pet.mode, state_idle)(pet, t, dt, ground_y)


# --------------------------------------------------------------------------- #
# 玩家接管
# --------------------------------------------------------------------------- #
# 接管里也允许整段播完的动作：菜单点的（摸头 / 投喂 / 换色 / 蜷缩 / 打滚 / 睡觉 /
# 散步 / 跑 / 射箭）和它们演出来的 turn。玩家一动手就立刻让路。
ACTION_MODES = ("eat", "pet", "transform", "curl", "roll", "sleep",
                "attack", "hurt", "chop", "mine", "fish")


def _owns(pet):
    """当前这个模式算不算「正在演的动作」，接管得先让开。

    walk / run / turn 只有从菜单点散步 / 跑时才算（`_auto_walk`）：
    接管自己按键走出来的 walk 要是也当动作，一松手它就会顺着上次的目标自己走开。
    """
    if pet.mode in ("walk", "run", "turn"):
        return pet._auto_walk
    return pet.mode in ACTION_MODES


def _input_pressed(pet):
    """玩家这一帧动没动手：A/D 左右、空格跳、S 下平台、左键射箭。"""
    return bool(pet._dir_pressed() or pet._click is not None
                or pet._jump_queued or pet._down_queued)


# 对外只读的小门面：优先级判定只有一份，别再各写一套
owns_action = _owns
input_pressed = _input_pressed


def _cancel_action(pet):
    """把正在播的动作收干净，交还控制权。

    吃了半口 / 摸到一半 / 换色换到一半、散步散到一半时人动手了：
    桌宠的接管打断按「没吃完」处理：只标记取消、不扣苹果、不给数值；
    画布上若还有旧版遗留的苹果图层也一并收掉。
    """
    m = pet.mode
    if m == "chop":
        pet.chop.stop(drop_apples=False)  # 树连着窗口一起收，别把半棵树立在桌上
    elif m == "mine":
        pet.mining.stop(drop=False)       # 镐子收掉，挖到一半的石头不给了
    elif m == "fish":
        pet.fishing.stop(drop=False)      # 鱼线浮标一起收，这一竿算没钓着
    elif m == "eat":
        # 桌宠接管打断：按没吃完处理，不结算、不扣苹果；立绘回 idle 后苹果自动消失
        pet._eat_done = True
        if pet.food_item:
            pet.canvas.delete(pet.food_item)
            pet.food_item = None
    pet.set_mode("idle")


def takeover(pet, t, dt, ground_y):
    """接管：A/D 走、空格跳、S 下平台、左键射箭。

    菜单里的动作在接管下照样能点、能整段播完（否则点了没反应）：
    动作演的时候接管不抢位置，玩家一动（方向键 / 空格 / S / 左键）立刻收摊交还。
    """
    w, h = pet._win_size()
    vl, vt, vr, vb = virtual_screen()

    if _owns(pet):
        if _input_pressed(pet):
            _cancel_action(pet)          # 玩家动手：这一帧就开始走位 / 射箭
        else:
            # 动作照常播：位置先跟地面（或脚下的平台）对齐，别在半空里做动作
            pet.y = ground_y - pet.jz
            DISPATCH[pet.mode](pet, t, dt, ground_y)
            pet._place()
            return

    if pet.mode == "fall":
        tick_fall(pet, dt, ground_y, dust=False)
        pet._place()
        return

    keys = pet.keys

    if pet._down_queued:
        pet._down_queued = False
        if pet.perch is not None or pet._hop is not None:
            pet._hop_down()              # S：从平台上直接下去，落回地面
            pet._place()
            return

    if pet._jump_queued:
        pet._jump_queued = False
        if pet.jz <= 0.5 and pet.mode != "drag":
            pet.jv = og.v(og.JUMP_V, pet.zoom)
            pet.jump_hold = float(og.JUMP_HOLD)

    ax = (1 if (input_hook.VK_D in keys or input_hook.VK_RIGHT in keys) else 0) \
         - (1 if (input_hook.VK_A in keys or input_hook.VK_LEFT in keys) else 0)
    if ax:
        pet.dir = ax
    # 手操与原版玩家同一条移动曲线：0.08 px/tick² 加速、0.2 px/tick² 减速、上限 3.0
    if ax or abs(getattr(pet, "vx_tick", 0.0)) > 1e-4:
        pet.step_run_x(ax, dt, on_ground=(pet.jz <= 0.5))

    # 竖直：v -= g·dt；落回地面时压一下（精确积分，30fps 下跳高才不会少算）
    landed_other = False
    if is_airborne(pet.jz, pet.jv):
        prev_feet = pet.y + h
        pet.jz, pet.jv, pet.jump_hold = jump_step(
            pet.jz, pet.jv, dt, pet.zoom,
            getattr(pet, "jump_hold", 0.0),
            holding=(input_hook.VK_SPACE in keys))
        if pet.jz <= 0.0:
            pet.jz = 0.0
            pet.jv = 0.0
            pet.jump_hold = 0.0
            # 跳过界的时候正好落在一块标题栏 / 任务栏上就踩住它
            if pet._try_land_platform(prev_feet, ground_y + h):
                landed_other = True
            pet.set_mode("land", 0.18)
        elif pet.jv < 0.0 and pet._try_land_platform(prev_feet, ground_y - pet.jz + h):
            # 上升穿过平台、下落时踩到：就地站住
            pet.jz = 0.0
            pet.jv = 0.0
            pet.jump_hold = 0.0
            landed_other = True
            pet.set_mode("land", 0.18)

    if pet._click is not None:
        cx, cy = pet._click
        pet._click = None
        pet._fire_at(cx, cy)

    if t < pet.attack_until:
        want = "attack"
    elif pet.jz > 0.5:
        want = "jump"
    elif pet.mode == "land" and t - pet.mode_t0 < 0.18:
        want = "land"
    elif ax or abs(getattr(pet, "vx_tick", 0.0)) > 0.05:
        want = "walk"
    else:
        want = "idle"

    if want != pet.mode:
        if want == "attack":
            pet.set_mode("attack", og.BOW_USE)
        elif want == "land":
            pet.set_mode("land", 0.18)
        else:
            pet.set_mode(want)

    # 跳跃要能顶出屏幕上方，所以这里不走 _place 的 y 夹取
    pet.x = max(vl - w * 0.25, min(pet.x, vr - w * 0.75))
    if not landed_other:
        pet.y = ground_y - pet.jz
    pet.root.geometry(f"{w}x{h}+{int(pet.x)}+{int(pet.y)}")

