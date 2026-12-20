# -*- coding: utf-8 -*-
"""雀杖（Finch Staff）与雀宝宝小兵：对齐《泰拉瑞亚》1.4.5.8 原版逻辑。

数据来源（反编译源 `Terraria 1.4.5.8`）：
  * `Item.cs` L36893 case 4281：damage=7、knockBack=4、shoot=759、
    buffType=216、useTime=useAnimation=36、summon=true、autoReuse=true；
  * `Projectile.cs` L7851 type 759：width=height=10、penetrate=-1、
    tileCollide=true、aiStyle=158、drawLayer=4；
  * `Projectile.cs` L65002 `AI_158_BabyBird`：每 6 tick 换一帧（共 5 帧，
    末帧为停在主人头顶时的姿态）；索敌 800 游戏像素；目标距离 >150 时
    以 0.15 向目标方向*6 插值；≤150 时每轴 sign*0.35 加速并限速 8；
    与目标碰撞盒相交时速度 *=1.1（若 |vx|+|vy|<8）并限速 8；
    无目标时按 `AI_158_GetHomeLocation` 回玩家头顶：>2000 传送、>40
    用 `6+dist*0.006` 与 `Lerp(1,5,GetLerpValue(40,800,dist))` 回家，
    >8+玩家速度时每轴 0.05 加速，否则贴回家位置并切末帧；
  * `Player.cs` L11379 BuffID 216：玩家活着、Buff 生效且背包里有雀杖时，
    若场上没有 759 号弹幕就补召一只；Buff 每 tick 续到 18000；
    `Player.AutoFinchStaff`（L41548）在出生 / 复活时自动施加 3600 tick；
  * `Player.cs` L61625 `GetWeaponKnockback`：召唤武器命中时
    `KnockBack += minionKB`（Well Fed 给 minionKB +0.5）。

桌宠侧适配：
  * 小兵在整块桌面坐标里飞；战斗时画到当前场景的全屏透明舞台，
    平时画到桌宠主画布（同一屏幕坐标系，只是减去窗口原点）；
  * 伤害 7 为物品基础值，`Mob.on_hit` 内统一结算 Well Fed 的全伤害 +5%
    与暴击（和向导箭同一结算入口）；
  * 击退通过 `buffs.weapon_knockback(4.0, summon=True)` 取实际值，传给
    `on_hit(..., knockback=...)`；无 Well Fed 为 4.0，有 Well Fed 为 4.5；
  * 小兵每 15 tick（原版 localNPCHitCooldown）才能再次命中同一目标；
  * 原版是用鼠标位置召唤（`ItemCheck_Shoot` → `SpawnMinionOnCursor`）：
    桌宠快捷栏选中雀杖后左键，在鼠标处生成 759（冷却 36 tick），
    对应 `use_finch_staff(at=(x, y))`；`use_finch_staff()` 不带 at 仍保留
    头顶生成给自动补召 / 旧脚本用；
  * 睡觉时（`PlayerSleepingHelper` 设 fullRotation）AI_158 的 flag=false：
    home 改为床中心偏 1 像素、地板上方 41 游戏像素，且不瞬移归位、
    不停在末帧 4，保持 0..3 扇翅帧在 home 附近悬停；原版 Projectile.Update
    每 tick 仍按 velocity 推进位置，所以带残余速度时会在 home 附近滑行/回摆。
  * 不在战斗 / 事件且雀宝宝画到主画布时，如果鸟身包围盒超出桌宠小窗口，
    会临时切到一块鼠标穿透的过场透明层绘制，避免飞回 / 光标召唤时被窗口
    边界裁掉几帧。
"""
from __future__ import annotations

import math
import os

from PIL import Image, ImageChops, ImageTk

from deskpet import buffs as buffs_mod
from deskpet import paths, timebase
from deskpet.win32 import KEY_RGB

# ---------------- 原版常量 ---------------- #
FINCH_ITEM_ID = 4281
FINCH_PROJECTILE_ID = 759
FINCH_BUFF = buffs_mod.FINCH_BABY
FINCH_DAMAGE = 7
FINCH_KNOCKBACK = 4.0
FINCH_WIDTH = 10.0
FINCH_HEIGHT = 10.0
FINCH_FRAME_W = 30
FINCH_FRAME_H = 24
FINCH_FRAMES = 5                 # 0..3 飞行拍翅，4 停在主人头顶
FINCH_FLY_FRAMES = FINCH_FRAMES - 1
FINCH_FRAME_TICKS = 6
FINCH_TARGET_RANGE = 800.0       # 原版 num3
FINCH_FAR_DIST = 150.0           # 原版 num4
FINCH_RETURN_SPEED = 6.0         # 原版 num
FINCH_ATTACK_SPEED = 8.0         # 原版 num2
FINCH_USE_TIME = 36              # 原版 useTime = 36 tick = 0.6 s
FINCH_HIT_COOLDOWN = 15          # 原版 localNPCHitCooldown = 15 tick
KB_DISPLACEMENT = 0.045          # 1 点击退 = 0.045 身位；4.0 → 0.18（与旧箭击退同基准）

GIRL_FW = 20.0                   # scenes/nymph.py 的迷失女孩帧尺寸（与原版一致）
GIRL_FH = 46.0


def _sign(v: float) -> float:
    if v > 0.0:
        return 1.0
    if v < 0.0:
        return -1.0
    return 0.0


def _vec_len(x: float, y: float) -> float:
    return math.hypot(x, y)


def _directional(dx: float, dy: float, fallback=(-1.0, 0.0)):
    d = math.hypot(dx, dy)
    if d <= 1e-9:
        return float(fallback[0]), float(fallback[1])
    return dx / d, dy / d


def _lerp(a: float, b: float, t: float) -> float:
    return a + (b - a) * t


def _rgb_key_to_rgba(rgb: Image.Image) -> Image.Image:
    """把立绘快照里的透明色 KEY_RGB 还原成 alpha=0，其余像素保持不透明。"""
    rgb = rgb.convert("RGB")
    key = Image.new("RGB", rgb.size, KEY_RGB)
    diff = ImageChops.difference(rgb, key)
    r, g, b = diff.split()
    mask = ImageChops.lighter(ImageChops.lighter(r, g), b).point(
        lambda v: 255 if v else 0)
    out = rgb.convert("RGBA")
    out.putalpha(mask)
    return out


def compose_main_overlay(frame: Image.Image, left: float, top: float,
                         under: Image.Image | None = None,
                         under_left: int = 0, under_top: int = 0):
    """把雀宝宝帧做成主画布上「不打洞」的贴图，返回 `(RGB 图, x, y)`。

    坑：Tk 画布不认 alpha，靠 `-transparentcolor` 把 KEY_RGB 抠成透明洞。
    主画布上小鸟是一张独立 item，叠在立绘 item 之上——它的透明像素会把底下
    立绘的像素盖成 KEY_RGB，窗口跟着把那一块抠穿，看着就是玩家半个头
    「卡透明」。原版是单张带 alpha 的合图，鸟在头前但头不会缺块。

    做法：只保留鸟身不透明包围盒（不再拿 30x24 整帧的大透明边去盖人），
    包围盒里鸟没画到的像素换成同一位置底下立绘的像素（`under` 是主画布立绘
    当前的 RGB 快照，KEY_RGB 代表立绘本身也透明的地方，保持 KEY）。叠上
    去以后：鸟的不透明像素在立绘前面，其余像素与底下一模一样，不再打洞。
    """
    bb = frame.getbbox()
    if bb is None:
        return None, 0, 0
    crop = frame.crop(bb)
    ix = int(round(left)) + bb[0]
    iy = int(round(top)) + bb[1]
    base = Image.new("RGBA", crop.size, KEY_RGB + (255,))
    if under is not None and under.width > 0 and under.height > 0:
        # 立绘快照左上角在画布 (under_left, under_top)；换算到裁剪框本地坐标
        ox = under_left - ix
        oy = under_top - iy
        x0 = max(0, ox)
        y0 = max(0, oy)
        x1 = min(crop.width, ox + under.width)
        y1 = min(crop.height, oy + under.height)
        if x1 > x0 and y1 > y0:
            part = under.crop((x0 - ox, y0 - oy, x1 - ox, y1 - oy))
            base.alpha_composite(_rgb_key_to_rgba(part), (x0, y0))
    # 鸟身不透明像素压在立绘前面（alpha_composite 只覆盖鸟真正画到的像素）
    base.alpha_composite(crop)
    return base.convert("RGB"), ix, iy


def target_box(tg):
    """目标的屏幕坐标碰撞盒 `(cx, cy, hw, hh)`；认不出返回 None。"""
    if tg is None:
        return None
    # Mob：x 为中心、feet_y 为脚底、w/h 为像素尺寸
    if hasattr(tg, "feet_y") and hasattr(tg, "w") and hasattr(tg, "h"):
        try:
            return (float(tg.x), float(tg.feet_y) - float(tg.h) * 0.5,
                    max(1.0, float(tg.w) * 0.5), max(1.0, float(tg.h) * 0.5))
        except (TypeError, ValueError):
            return None
    # 迷失女孩 GirlTarget：通过 ev 取位置与缩放
    ev = getattr(tg, "ev", None)
    if ev is not None:
        try:
            k = float(ev.k)
            return (float(ev.x), float(ev.ground) - GIRL_FH * k * 0.5,
                    max(1.0, GIRL_FW * k * 0.5), max(1.0, GIRL_FH * k * 0.5))
        except (TypeError, ValueError):
            return None
    return None


class FinchMinion:
    """一只雀宝宝。单实例（原版 Buff 216 也只维护 `player.babyBird` 一只）。"""

    def __init__(self, pet):
        self.pet = pet
        self.active = False
        self.x = 0.0
        self.y = 0.0
        self.vx = 0.0                  # 游戏像素 / tick
        self.vy = 0.0
        self.frame = FINCH_FRAMES - 1
        self.frame_counter = 0
        self.direction = 1
        self.sprite_direction = 1
        self.rotation = 0.0            # 弧度
        self.frame_ticks = FINCH_FRAME_TICKS
        self._tick_no = 0
        self._hit_until: dict[int, int] = {}
        self._last_player = None
        self._use_ready_at = 0.0

        self._sheet = None
        self._sheet_failed = False
        self._canvas = None
        self._item = None
        self._canvas_kind = None
        self._main_photos: dict = {}
        self._last_photo_key = None
        self._under_cache = None       # 主画布立绘快照 (photo, sx, sy, (rgb, l, t, sig))
        self._transit = None           # 窗外过场层（懒建、隐藏复用）

    # ---------------- 生命周期 ---------------- #
    def spawn(self) -> bool:
        """在主人头顶生成（对应原版 Buff 分支的 Projectile.NewProjectile(Top)）。"""
        if self.active:
            return False
        self.x, self.y = self.home_location(0)
        self.vx = self.vy = 0.0
        self.frame = FINCH_FRAMES - 1
        self.frame_counter = 0
        self.direction = self.sprite_direction = int(getattr(self.pet, "dir", 1) or 1)
        self.rotation = 0.0
        self._hit_until.clear()
        self._last_player = None
        self.active = True
        return True

    def despawn(self):
        self.active = False
        self.vx = self.vy = 0.0
        self._hidden_item()
        self._transit_destroy()

    def auto_finch_staff(self) -> bool:
        """原版 Player.AutoFinchStaff：有雀杖就给 3600 tick Buff 并召出。"""
        inv = getattr(self.pet, "inventory", None)
        if inv is None or inv.count_main("finch_staff") <= 0:
            return False
        try:
            self.pet.buffs.apply(FINCH_BUFF, buffs_mod.FINCH_BUFF_TICKS)
        except Exception:
            return False
        self.spawn()
        return True

    def spawn_at(self, screen_x, screen_y) -> bool:
        """原版 SpawnMinionOnCursor：在鼠标世界坐标生成 Projectile 759（速度 0）。

        桌宠只维持一只雀宝宝：已有时直接把它挪到光标处（等同原版旧雀消失、
        新雀在光标处出现），随后由 AI_158 自己飞回头顶。
        """
        self.x = float(screen_x)
        self.y = float(screen_y)
        self.vx = self.vy = 0.0
        self.frame = 0
        self.frame_counter = 0
        self.direction = self.sprite_direction = int(getattr(self.pet, "dir", 1) or 1)
        self.rotation = 0.0
        self._hit_until.clear()
        self._last_player = None
        self.active = True
        return True

    def use_finch_staff(self, now=None, at=None) -> bool:
        """使用雀杖（原版 ItemID 4281）：36 tick 冷却、Buff 216。

        at=(x, y) 时按原版 SpawnMinionOnCursor 在光标处生成；at=None 保持
        旧接口在头顶生成（给旧测试和自动召出用）。
        """
        inv = getattr(self.pet, "inventory", None)
        if inv is None or inv.count_main("finch_staff") <= 0:
            return False
        now = timebase.now() if now is None else float(now)
        if now < self._use_ready_at:
            return False
        self._use_ready_at = now + FINCH_USE_TIME / 60.0
        self.pet.buffs.apply(FINCH_BUFF, buffs_mod.FINCH_BUFF_TICKS)
        if at is not None:
            self.spawn_at(at[0], at[1])
        elif not self.active:
            self.spawn()
        return True

    # ---------------- 原版 Buff 216 同步 ---------------- #
    def tick_buff(self):
        """每模拟 tick 调用一次，对齐 Player.cs L11379-11403。"""
        pet = self.pet
        b = getattr(pet, "buffs", None)
        if b is None:
            return
        if not getattr(pet, "alive", True):
            if self.active:
                self.despawn()
            b.remove(FINCH_BUFF)
            return
        if not b.has(FINCH_BUFF):
            if self.active:
                self.despawn()
            return
        if self.active:
            # 原版：player.babyBird == true → buffTime = 18000、projectile.timeLeft = 2
            b.active[FINCH_BUFF] = buffs_mod.FINCH_BUFF_REFRESH
            return
        inv = getattr(pet, "inventory", None)
        if inv is not None and inv.count_main("finch_staff") > 0:
            self.spawn()
            b.active[FINCH_BUFF] = buffs_mod.FINCH_BUFF_REFRESH
        else:
            b.remove(FINCH_BUFF)

    # ---------------- 几何 ---------------- #
    def _k(self) -> float:
        return max(1e-6, float(getattr(self.pet, "k", 1.0)))

    def _feet_y(self) -> float:
        """玩家立绘脚底的真实屏幕 y。

        立绘画布锚点是窗口底边（SpriteView.draw: anchor='s', y=窗口高），
        所以脚底 = pet.y + 窗口真实高度。以前用 pet.stand_feet()，它只有在
        站地面 / 站窗口时才对：被拖着走、跳起、下落时 stand_feet 还停在原
        地面线，雀宝宝的 home 会留在原地不跟人走。原版 MountedCenter 跟的是
        玩家实体位置，这里改成直接读窗口的实际位置。
        """
        pet = self.pet
        try:
            h = (float(pet._win_h()) if hasattr(pet, "_win_h")
                 else float(pet._win_size()[1]))
        except Exception:
            h = float(pet._win_size()[1])
        return float(pet.y) + h

    def player_center(self):
        """玩家 MountedCenter 的屏幕坐标（碰撞盒中心：脚底上方 23*k）。

        玩家帧 40x56（hitbox 是帧内 y10..52）：窗口底 = 帧 y54 脚线，
        hitbox 顶 = 脚底上方 44*k，高 42*k，中心 = 脚底上方 23*k。
        """
        pet = self.pet
        w, _ = pet._win_size()
        k = self._k()
        return (float(pet.x) + w / 2.0, self._feet_y() - 23.0 * k)

    def is_sleeping(self) -> bool:
        """桌宠是否正躺在床上睡觉（对应原版 Player.sleeping.isSleeping）。"""
        pet = self.pet
        return (getattr(pet, "mode", None) == "sleep"
                and bool(getattr(pet, "alive", True)))

    def home_location(self, stacked_index: int = 0):
        """原版 Projectile.AI_158_GetHomeLocation（无坐骑、重力 1）。

        Main.OffsetsPlayerHeadgear 普通身体 index 0 = (0, 2)，随后原版
        `pos.Y -= 2` 与之抵消；因此基础偏移净值为 0。返回点 =
        MountedCenter + (0, -21) = 脚底上方 44*k（玩家 hitbox 顶）。

        睡觉时（Player.sleeping.isSleeping）：原版 RotatedRelativePoint 对
        睡眠强制 num=0（不旋转），只用床的 visualOffsetOfBedBase=(-9, +1)
        （默认床，随朝向翻转），于是 home 落在床中心偏 1 游戏像素、距地板
        41 游戏像素的位置 —— 正好悬在躺着的身体上方，而不是站着时的头顶。
        """
        pet = self.pet
        k = self._k()
        cx, cy = self.player_center()
        direction = 1 if int(getattr(pet, "dir", 1) or 1) >= 0 else -1
        if self.is_sleeping():
            # 床锚点 = 脚底当前所在那条线（被拖动 / 站在平台上时也跟人走）
            floor_y = self._feet_y()
            return (cx - 1.0 * direction * k, floor_y - 41.0 * k)
        ox, oy = 0.0, 0.0
        slot = int(stacked_index) % 6
        if slot == 1:
            ox += direction * 8
            oy += -2
        elif slot == 2:
            ox += direction * -10
            oy += -2
        elif slot == 3:
            oy += -10
        elif slot == 4:
            ox += direction * 10
            oy += -10
        elif slot == 5:
            ox += direction * -12
            oy += -10
        oy += -16 * (int(stacked_index) // 6)
        return (cx + ox * k, cy + (-21.0 + oy) * k)

    def hitbox(self):
        """当前小兵碰撞盒 `(x0, y0, x1, y1)`，10×10 游戏像素居中。"""
        k = self._k()
        hw = FINCH_WIDTH * k * 0.5
        hh = FINCH_HEIGHT * k * 0.5
        return (self.x - hw, self.y - hh, self.x + hw, self.y + hh)

    # ---------------- 目标 ---------------- #
    def _candidate_targets(self):
        pet = self.pet
        out = []
        try:
            if getattr(pet.battle, "active", False) and pet.battle.mob is not None:
                m = pet.battle.mob
                if not getattr(m, "dead", False) and not getattr(m, "leaving", False):
                    out.append(m)
            ev = getattr(pet, "event", None)
            if ev is not None and getattr(ev, "active", False):
                m = getattr(ev, "mob", None)
                if m is not None and not getattr(m, "dead", False) \
                        and not getattr(m, "leaving", False):
                    out.append(m)
                elif m is None and getattr(ev, "state", "") in (
                        "spawn", "wait", "transform"):
                    out.append(getattr(ev, "girl_target", None))
        except Exception:
            pass
        return [t for t in out if t is not None and target_box(t) is not None]

    def find_target(self):
        """原版 Minion_FindTargetInRange(800) + 玩家到目标距离 ≤800 校验。"""
        pet = self.pet
        k = self._k()
        pcx, pcy = self.player_center()
        best = None
        best_d = float("inf")
        for tg in self._candidate_targets():
            box = target_box(tg)
            if box is None:
                continue
            tcx, tcy, _hw, _hh = box
            # 原版先按「小兵或主人到目标的距离」筛选，再用 player.Distance > 800 剔除
            pd = math.hypot((tcx - pcx) / k, (tcy - pcy) / k)
            if pd > FINCH_TARGET_RANGE:
                continue
            md = math.hypot((tcx - self.x) / k, (tcy - self.y) / k)
            score = min(pd, md)
            if score < best_d:
                best_d = score
                best = tg
        return best

    def _intersects(self, box) -> bool:
        if box is None:
            return False
        tcx, tcy, hw, hh = box
        x0, y0, x1, y1 = self.hitbox()
        return not (x1 < tcx - hw or x0 > tcx + hw
                    or y1 < tcy - hh or y0 > tcy + hh)

    def _try_hit(self, tg) -> bool:
        if tg is None:
            return False
        if getattr(tg, "dead", False) or getattr(tg, "leaving", False):
            return False
        key = id(tg)
        if self._tick_no < self._hit_until.get(key, 0):
            return False
        pet = self.pet
        b = getattr(pet, "buffs", None)
        kb = (b.weapon_knockback(FINCH_KNOCKBACK, summon=True)
              if b is not None else FINCH_KNOCKBACK)
        try:
            tg.on_hit(self.x, self.y, damage=FINCH_DAMAGE, knockback=kb)
        except TypeError as exc:
            # 兼容只接受 (x, y, damage) 的旧测试替身；别吞掉目标内部真正的 TypeError
            if "knockback" not in str(exc):
                raise
            tg.on_hit(self.x, self.y, damage=FINCH_DAMAGE)
        self._hit_until[key] = self._tick_no + FINCH_HIT_COOLDOWN
        return True

    # ---------------- 每 tick 行为 ---------------- #
    def step_tick(self):
        """推进 1 个 60Hz 模拟 tick（对齐 AI_158_BabyBird）。"""
        self._tick_no += 1
        if not self.active:
            return
        # 帧计数：每 6 tick 在 0..3 之间循环；停在头顶时会被下面改成末帧 4
        self.frame_counter += 1
        if self.frame_counter >= FINCH_FRAME_TICKS:
            self.frame_counter = 0
            self.frame += 1
            if self.frame >= FINCH_FLY_FRAMES:
                self.frame = 0

        tg = self.find_target()
        if tg is not None:
            self._tick_target(tg)
        else:
            self._tick_home()

    def _tick_target(self, tg):
        k = self._k()
        box = target_box(tg)
        if box is None:
            self._tick_home()
            return
        tcx, tcy, _hw, _hh = box
        dx = (tcx - self.x) / k
        dy = (tcy - self.y) / k
        dist = math.hypot(dx, dy)
        if self._intersects(box):
            if abs(self.vx) + abs(self.vy) < FINCH_ATTACK_SPEED:
                self.vx *= 1.1
                self.vy *= 1.1
            sp = _vec_len(self.vx, self.vy)
            if sp > FINCH_ATTACK_SPEED:
                self.vx *= FINCH_ATTACK_SPEED / sp
                self.vy *= FINCH_ATTACK_SPEED / sp
        elif dist > FINCH_FAR_DIST:
            ux, uy = _directional(dx, dy)
            self.vx = _lerp(self.vx, ux * FINCH_RETURN_SPEED, 0.15)
            self.vy = _lerp(self.vy, uy * FINCH_RETURN_SPEED, 0.15)
        else:
            ux, uy = _directional(dx, dy)
            self.vx += _sign(ux) * 0.35
            self.vy += _sign(uy) * 0.35
            sp = _vec_len(self.vx, self.vy)
            if sp > FINCH_ATTACK_SPEED:
                self.vx *= FINCH_ATTACK_SPEED / sp
                self.vy *= FINCH_ATTACK_SPEED / sp
        self.rotation = self.vx * 0.1
        self.direction = 1 if self.vx > 0.0 else -1
        self.sprite_direction = self.direction
        self.x += self.vx * k
        self.y += self.vy * k
        if self._intersects(box):
            self._try_hit(tg)

    def _tick_home(self):
        k = self._k()
        pet = self.pet
        home = self.home_location(0)
        pcx, pcy = self.player_center()
        if self._last_player is None:
            player_move = 0.0
        else:
            lx, ly = self._last_player
            player_move = math.hypot((pcx - lx) / k, (pcy - ly) / k)
        self._last_player = (pcx, pcy)

        dx = (home[0] - self.x) / k
        dy = (home[1] - self.y) / k
        dist = math.hypot(dx, dy)
        pdir = 1 if int(getattr(pet, "dir", 1) or 1) >= 0 else -1
        # 原版 AI_158：flag = gravDir > 0 && fullRotation == 0 && headRotation == 0。
        # 睡觉时 PlayerSleepingHelper 把 fullRotation 设为 ±π/2 → flag=False：
        # 不瞬移归位、不停在末帧 4，而是保持扇翅帧在 home 附近悬停/微调。
        can_settle = not self.is_sleeping()

        if dist > 2000.0:
            self.x, self.y = home
            self.frame = FINCH_FRAMES - 1
            self.frame_counter = 0
            self.vx = self.vy = 0.0
            self.direction = self.sprite_direction = pdir
            self.rotation = 0.0
        elif dist > 40.0:
            speed = FINCH_RETURN_SPEED + dist * 0.006
            ux, uy = _directional(dx, dy)
            t = max(0.0, min(1.0, (dist - 40.0) / (800.0 - 40.0)))
            scale = _lerp(1.0, 5.0, t)
            tx, ty = ux * scale * speed, uy * scale * speed
            self.vx = _lerp(self.vx, tx, 0.025)
            self.vy = _lerp(self.vy, ty, 0.025)
            sp = _vec_len(self.vx, self.vy)
            if sp > speed:
                self.vx *= speed / sp
                self.vy *= speed / sp
            self.rotation = self.vx * 0.04
            self.direction = 1 if self.vx > 0.0 else -1
            self.sprite_direction = self.direction
            self.x += self.vx * k
            self.y += self.vy * k
        elif dist > 8.0 + player_move:
            ux, uy = _directional(dx, dy)
            self.vx += _sign(ux) * 0.05
            self.vy += _sign(uy) * 0.05
            sp = _vec_len(self.vx, self.vy)
            if sp > FINCH_RETURN_SPEED:
                self.vx *= FINCH_RETURN_SPEED / sp
                self.vy *= FINCH_RETURN_SPEED / sp
            self.rotation = self.vx * 0.1
            self.direction = 1 if self.vx > 0.0 else -1
            self.sprite_direction = self.direction
            self.x += self.vx * k
            self.y += self.vy * k
        elif can_settle:
            self.x, self.y = home
            self.frame = FINCH_FRAMES - 1
            self.frame_counter = 0
            self.vx = self.vy = 0.0
            self.direction = self.sprite_direction = pdir
            self.rotation = 0.0
        else:
            # 睡眠且已贴近 home：原版 AI 分支不再改速度/朝向/帧号，但
            # Projectile.Update 仍在 AI 之后 position += velocity。之前这里
            # 什么都不做会把带残余速度的鸟冻在半空；补上位置积分后才是原版
            # 的贴床滑行 / 来回小幅悬停（拍翅帧由顶部 frameCounter 继续循环）。
            self.x += self.vx * k
            self.y += self.vy * k

    # ---------------- 绘制 ---------------- #
    def _load_sheet(self):
        if self._sheet is not None or self._sheet_failed:
            return self._sheet
        try:
            with Image.open(paths.FINCH_MINION) as im:
                self._sheet = im.convert("RGBA")
        except Exception:
            self._sheet_failed = True
            self._sheet = None
        return self._sheet

    def render_frame_anchor(self):
        """生成 `(img, ax, ay)`：`(ax, ay)` 为原版绘制锚点相对图片中心的偏移。

        原版 Main.DrawProjDirect 对 type 759 的特判：
          origin = frame.Size()/2 → x += 朝左 ? +1 : -1，y = frameH - 2 (=22)
        即 30x24 帧的绘制锚点不是帧中心，而是 (14|16, 22)——鸟身像素全部
        在锚点上方。桌宠旧实现按帧中心画，等于把整只鸟往下挪了 10 游戏像素，
        所以停在头顶时会盖住玩家头/身体。这里按原版锚点计算偏移，
        绘制时把锚点落在 (self.x, self.y)。
        """
        sheet = self._load_sheet()
        if sheet is None:
            return None, 0.0, 0.0
        fw = FINCH_FRAME_W
        fh = FINCH_FRAME_H
        idx = max(0, min(FINCH_FRAMES - 1, int(self.frame)))
        try:
            if sheet.width != fw or sheet.height != fh * FINCH_FRAMES:
                # 素材尺寸异常时按行切分兜底
                fh = max(1, sheet.height // FINCH_FRAMES)
                fw = sheet.width
            fr = sheet.crop((0, idx * fh, fw, (idx + 1) * fh))
        except Exception:
            return None, 0.0, 0.0
        k = self._k()
        w = max(1, int(round(fw * k)))
        h = max(1, int(round(fh * k)))
        if fr.size != (w, h):
            fr = fr.resize((w, h), Image.NEAREST)
        # 原版默认朝右（spriteDirection=1 不翻转）；朝左镜像，锚点 x 同步 14↔16
        facing_left = self.sprite_direction < 0
        if facing_left:
            fr = fr.transpose(Image.FLIP_LEFT_RIGHT)
        ox_native = 16.0 if facing_left else 14.0
        oy_native = 22.0
        pivot_x = ox_native * (w / float(fw))
        pivot_y = oy_native * (h / float(fh))
        ax = pivot_x - w * 0.5
        ay = pivot_y - h * 0.5
        if abs(self.rotation) > 1e-4:
            deg = -math.degrees(self.rotation)
            fr = fr.rotate(deg, resample=Image.NEAREST, expand=True)
            # Pillow rotate 绕图片中心旋转；把锚点向量同步旋转到新画布
            a = math.radians(deg)
            dx2 = ax * math.cos(a) + ay * math.sin(a)
            dy2 = -ax * math.sin(a) + ay * math.cos(a)
            ax, ay = dx2, dy2
        return fr, ax, ay

    def render_frame(self):
        """按当前帧 / 朝向 / 旋转 / 世界缩放生成 RGBA 图；素材缺失返回 None。"""
        fr, _ax, _ay = self.render_frame_anchor()
        return fr

    def _pick_canvas(self):
        """返回 `(canvas, stage, kind)`；战斗 / 事件优先，否则主画布。"""
        pet = self.pet
        try:
            if getattr(pet.battle, "active", False):
                st = pet.battle.stage
                if getattr(st, "canvas", None) is not None:
                    return st.canvas, st, "stage"
            ev = getattr(pet, "event", None)
            if ev is not None and getattr(ev, "active", False):
                st = getattr(ev, "stage", None)
                if st is not None and getattr(st, "canvas", None) is not None:
                    return st.canvas, st, "stage"
        except Exception:
            pass
        return getattr(pet, "canvas", None), None, "main"

    def _main_photo(self, pil_img, key):
        got = self._main_photos.get(key)
        if got is not None:
            return got
        got = ImageTk.PhotoImage(pil_img)
        if len(self._main_photos) >= 96:
            self._main_photos.clear()
        self._main_photos[key] = got
        return got

    def _sprite_snapshot(self, canvas):
        """主画布立绘当前的像素快照，返回 `(rgb, left, top, sig)` 或 None。

        快照就是 SpriteView.photo（to_photo 压到 KEY_RGB 的 RGB 图）反读回来的，
        每次换帧只读一次（PhotoImage -> PIL ~0.5ms），之后同帧同位置直接命中缓存。
        """
        pet = self.pet
        sp = getattr(pet, "sprite", None)
        if sp is None or getattr(sp, "item", None) is None:
            return None
        photo = getattr(sp, "photo", None)
        if photo is None:
            return None
        try:
            if canvas.itemcget(sp.item, "state") == "hidden":
                return None
            coords = canvas.coords(sp.item)
            if len(coords) < 2:
                return None
            sx, sy = float(coords[0]), float(coords[1])
        except Exception:
            return None
        cache = self._under_cache
        if cache is not None and cache[0] is photo and cache[1] == sx and cache[2] == sy:
            return cache[3]
        try:
            pil = ImageTk.getimage(photo)
            rgb = pil if pil.mode == "RGB" else pil.convert("RGB")
        except Exception:
            return None
        left = int(round(sx - photo.width() / 2.0))
        top = int(round(sy - photo.height()))
        got = (rgb, left, top, (str(photo), round(sx, 2), round(sy, 2)))
        self._under_cache = (photo, sx, sy, got)
        return got

    # ---------------- 窗外过场层 ---------------- #
    def _transit_destroy(self):
        st = self._transit
        if st is None:
            return
        self._transit = None
        if self._canvas is getattr(st, "canvas", None):
            self._canvas = None
            self._item = None
            self._canvas_kind = None
        try:
            st.destroy()
        except Exception:
            pass

    def _transit_hide(self):
        st = self._transit
        if st is None:
            return
        # 已经收起就别每帧再 withdraw 一次（会反复走 Tk/Win32 显隐流程）
        vis = getattr(st, "_shown", None)
        if vis is None:
            vis = getattr(st, "visible", None)
        if vis is False:
            return
        try:
            # 关键：先清空整块画布并让窗口重绘，再 withdraw。
            # 只删 item / 直接 withdraw 时，隐藏窗口的旧后备缓冲还留着上一帧
            # 的鸟；下次 show 出来的最初几帧会先闪出旧位置那只鸟 → 看起来
            # 同时有两只鸟。
            canvas = getattr(st, "canvas", None)
            if canvas is not None:
                canvas.delete("all")
                win = getattr(st, "win", None)
                if win is not None:
                    try:
                        win.update_idletasks()
                    except Exception:
                        pass
            st.hide()
        except Exception:
            pass

    def _transit_ready(self):
        """准备过场层窗口（只 ensure，不立刻 show），返回 stage 或 None。"""
        st = self._transit
        if st is None:
            try:
                from deskpet.render.arena import Stage
                st = Stage(self.pet)
            except Exception:
                return None
            self._transit = st
        try:
            if not st.ensure():
                return None
        except Exception:
            return None
        return st

    def _transit_activate(self, st) -> bool:
        try:
            ok = bool(st.show())
        except Exception:
            return False
        if ok:
            # deiconify 后立刻把新图元画进窗口，别让旧内容或空窗停留一帧
            win = getattr(st, "win", None)
            if win is not None:
                try:
                    win.update_idletasks()
                except Exception:
                    pass
        return ok

    def _flush_redraw(self):
        """切层时把旧画布的删除/隐藏立刻画到屏幕上，避免旧鸟残留一帧。"""
        root = getattr(self.pet, "root", None)
        if root is not None:
            try:
                root.update_idletasks()
            except Exception:
                pass

    def _fits_main(self, ix, iy, w, h, margin: float = 0.0) -> bool:
        """鸟身包围盒（画布左上角 ix,iy，宽高 w,h）是否完整落在桌宠窗口内。"""
        try:
            mw = float(self.pet._win_size()[0])
            mh = float(self.pet._win_h()) if hasattr(self.pet, "_win_h") \
                else float(self.pet._win_size()[1])
        except Exception:
            return True
        m = max(0.0, min(float(margin), max(0.0, (min(mw, mh) - min(w, h)) * 0.5)))
        return (ix >= m and iy >= m
                and ix + w <= mw - m and iy + h <= mh - m)

    def _item_alive(self) -> bool:
        if self._canvas is None or self._item is None:
            return False
        try:
            return bool(self._canvas.type(self._item))
        except Exception:
            return False

    def _hidden_item(self):
        canvas = self._canvas
        item = self._item
        self._item = None
        if canvas is not None and item is not None:
            try:
                canvas.itemconfig(item, state="hidden")
            except Exception:
                pass

    def draw(self):
        if not self.active:
            self._hidden_item()
            self._transit_hide()
            return
        canvas, stage, kind = self._pick_canvas()
        if canvas is None:
            self._transit_hide()
            return
        img, ax, ay = self.render_frame_anchor()
        if img is None:
            return
        bb = img.getbbox()
        if bb is None:
            self._hidden_item()
            self._transit_hide()
            return
        crop = img.crop(bb)
        cw, ch = crop.size
        using_transit = False
        if stage is not None:
            # 战斗 / 事件舞台优先，收掉窗外过场层避免同时画两只鸟
            self._transit_hide()
            x = self.x - stage.vl - ax
            y = self.y - stage.vt - ay
            # 舞台同样靠色键抠洞：只贴鸟身包围盒，不再拿整帧透明边去盖怪
            tag = ("minion", self.frame, crop.size, self.sprite_direction,
                   round(self.rotation, 2), round(ax, 1), round(ay, 1), bb)
            photo = stage.photo(crop, tag)
            ix = int(round(x - img.width * 0.5)) + bb[0]
            iy = int(round(y - img.height * 0.5)) + bb[1]
        else:
            pet = self.pet
            x = self.x - float(pet.x) - ax
            y = self.y - float(pet.y) - ay
            left = x - img.width * 0.5
            top = y - img.height * 0.5
            ix = int(round(left)) + bb[0]
            iy = int(round(top)) + bb[1]
            # 已经在过场层上时多留 4px 回差；且下落/被拖/跳跃期间不急着切
            # 回主画布（窗口在动，鸟追人时很容易在顶边一进一出反复切层）。
            # 稳定落地且贴近 home 后再一次性交回主画布。
            on_transit = (self._transit is not None
                          and self._canvas is getattr(self._transit, "canvas", None)
                          and self._item is not None and self._item_alive())
            accepts = True
            if on_transit:
                mode = str(getattr(pet, "mode", "") or "")
                k = self._k()
                hx, hy = self.home_location(0)
                near_home = math.hypot(self.x - hx, self.y - hy) <= 16.0 * k
                accepts = mode not in ("drag", "fall", "jump", "land") and near_home
            transit = None
            if (not accepts) or not self._fits_main(
                    ix, iy, cw, ch, 4.0 if on_transit else 0.0):
                # 主窗口只是桌宠那小方块：鸟飞在外面（战斗刚收场回家、
                # 光标处召唤、事件结束、拖拽跟随）时画主画布会被窗口边界切掉。
                # 过场层这里只 ensure 不 show：先把主画布旧图元删掉、新图元建好，
                # 最后才把过场层亮出来（见下方切换顺序），否则切层瞬间两处同时
                # 显示鸟 → 旁边闪出另一只鸟。
                transit = self._transit_ready()
            if transit is not None:
                stage = transit
                canvas = transit.canvas
                kind = "stage"
                using_transit = True
                x = self.x - stage.vl - ax
                y = self.y - stage.vt - ay
                tag = ("minion-transit", self.frame, crop.size,
                       self.sprite_direction, round(self.rotation, 2),
                       round(ax, 1), round(ay, 1), bb)
                photo = stage.photo(crop, tag)
                ix = int(round(x - img.width * 0.5)) + bb[0]
                iy = int(round(y - img.height * 0.5)) + bb[1]
            else:
                snap = self._sprite_snapshot(canvas)
                if snap is not None:
                    under, ul, ut, usig = snap
                else:
                    under, ul, ut, usig = None, 0, 0, None
                tag = ("minion-main", self.frame, img.size, self.sprite_direction,
                       round(self.rotation, 2), round(ax, 1), round(ay, 1),
                       round(left, 2), round(top, 2), usig)
                photo = self._main_photos.get(tag)
                if photo is None:
                    # 立绘底下透明像素补成立绘自己的像素：局部合成，不打穿玩家
                    pil = compose_main_overlay(img, left, top, under, ul, ut)[0]
                    if pil is None:
                        self._hidden_item()
                        return
                    photo = self._main_photo(pil, tag)

        same_canvas = self._canvas is canvas and self._item_alive()
        if not same_canvas:
            # 切层统一顺序：先删/收旧层 → 再在新层建图元 → 最后亮过场层。
            # 主画布 ↔ 过场层切换时两处绝不同时可见同一只鸟。
            if self._canvas is not None and self._item is not None:
                try:
                    self._canvas.delete(self._item)
                except Exception:
                    pass
            if not using_transit:
                self._transit_hide()
            self._item = None
            try:
                self._item = canvas.create_image(ix, iy, image=photo, anchor="nw")
                if kind == "main":
                    try:
                        canvas.tag_raise(self._item)
                    except Exception:
                        pass
            except Exception:
                self._item = None
                return
            self._canvas = canvas
            self._canvas_kind = kind
            self._last_photo_key = tag
            if using_transit:
                # 主画布先重绘（擦掉旧鸟）再亮过场层；过场层内部新图元已就位
                self._flush_redraw()
                self._transit_activate(stage)
            else:
                # 过场层已先 withdraw；把主画布新图元立刻刷出来，不留空帧
                self._flush_redraw()
            return
        try:
            if tag != self._last_photo_key:
                canvas.itemconfig(self._item, image=photo)
                self._last_photo_key = tag
            canvas.coords(self._item, ix, iy)
            if kind == "main":
                canvas.tag_raise(self._item)
            if using_transit:
                self._transit_activate(stage)
            else:
                self._transit_hide()
        except Exception:
            self._item = None
            self._canvas = None