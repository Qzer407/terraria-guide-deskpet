# -*- coding: utf-8 -*-
"""怪物骨架：**数据和素材进来，一只会走的怪出去**。

加一只新怪要写的东西，就是文件末尾 `SPECS` 里的一条：

    # paths.py 里先登记素材路径
    GREEN_SLIME = os.path.join(CHARACTERS, "green_slime", "green_slime.png")

    MobSpec(
        key="green_slime",
        sprite=Sprite(paths.GREEN_SLIME, 32, 22, eyes=((11, 9, 2, 3), (17, 9, 2, 3))),
        hp=3, w_ratio=32 / 56,
        motion="hop",
        params=dict(jump_v=5.0, jump_vx=1.6, rest=1.2),
        drops=(("coin", 1, 2, 1.0),),
    )

不用写运动、不用写碰撞、不用写死亡 —— 那些在 `Motion` 和 `Mob` 里，所有怪共用一份。

两种运动方式（原版的两套 AI）：
    "hop"    一跳一跳靠近（AI_001_Slimes）：落地站一会儿 → 攒劲抖 → 抛物线起跳
    "chase"  贴地走过来撞人（AI_003_Fighters）：顶速恒定的追，贴住就是接触伤害

素材约定（详见 paths.py）：
    目录 = assets/characters/<物件>/ 、assets/items/<系列>/<物件>/，全小写英文
    帧表 = 竖排，一帧 fw×fh，共 n 帧；单图就 n=1（史莱姆那样一整张就是身体）
    foot_pad = 帧图里脚底离帧下沿还留几像素（对齐地面用）
"""
from __future__ import annotations

import math
import random
from dataclasses import dataclass, field

from PIL import Image

import original as og
import paths


# --------------------------------------------------------------------------- #
# 素材：帧表 / 单图，一套渲染管两家
# --------------------------------------------------------------------------- #
_SHEETS: dict[str, Image.Image] = {}
_FRAMES: dict[tuple, Image.Image] = {}


def sheet(path: str) -> Image.Image:
    got = _SHEETS.get(path)
    if got is None:
        got = Image.open(path).convert("RGBA")
        _SHEETS[path] = got
    return got


@dataclass
class Sprite:
    path: str
    fw: int
    fh: int
    n: int = 1                                    # 1 = 单图
    foot_pad: int = 0                             # 脚底离帧下沿几像素
    eyes: tuple = ()                              # 原版那两只墨黑小眼睛：((x,y,w,h), ...)
    squash_spread: float = 0.45                   # 压扁时横向摊开多少，保持体积感
    # 素材本身朝哪边。泰拉瑞亚解出来的 NPC 立绘几乎全是朝左，所以默认 False。
    # 以前这里写死 flip = (dir < 0)，等于认定素材朝右，结果所有怪都背对着人走。
    face_right: bool = False

    def facing(self, dir_: int) -> bool:
        """按「我要朝 dir_」算出这一帧该不该镜像。dir_ > 0 朝右，< 0 朝左。"""
        return (dir_ > 0) if not self.face_right else (dir_ < 0)

    def frame(self, idx: int, k: float, flip: bool = False, squash: float = 1.0,
              flash: float = 0.0, lean: float = 0.0) -> Image.Image:
        """按 k（每个源像素画多大）渲染一帧，脚底在图片底部。"""
        idx = int(idx) % max(1, self.n)
        squash = round(max(0.55, min(1.35, squash)) * 30) / 30.0
        flash = round(max(0.0, min(1.0, flash)) * 10) / 10.0
        lean = round(lean, 1)
        key = (self.path, idx, round(k, 4), flip, squash, flash, lean)
        got = _FRAMES.get(key)
        if got is not None:
            return got

        if self.n <= 1:
            src = sheet(self.path)
        else:
            src = sheet(self.path).crop((0, idx * self.fh, self.fw, (idx + 1) * self.fh))
        if self.eyes:
            # 眼睛按源像素坐标补（先画再缩放，和原版那样是几个像素块，缩完不会糊）
            from PIL import ImageDraw
            src = src.copy()
            d = ImageDraw.Draw(src)
            for ex, ey, ew, eh in self.eyes:
                d.rectangle([ex, ey, ex + ew - 1, ey + eh - 1], fill=(8, 10, 22, 255))
        w = max(1, int(round(src.width * k)))
        h = max(1, int(round(src.height * k)))
        im = src.resize((w, h), Image.NEAREST)
        if squash != 1.0:
            im = im.resize((max(2, int(w * (1.0 + (1.0 - squash) * self.squash_spread))),
                            max(2, int(h * squash))), Image.NEAREST)
        if flip:
            im = im.transpose(Image.FLIP_LEFT_RIGHT)
        if abs(lean) > 0.2:
            pad = int(abs(math.radians(lean)) * im.height * 0.6) + 2
            canvas = Image.new("RGBA", (im.width + pad * 2, im.height + pad * 2), (0, 0, 0, 0))
            canvas.alpha_composite(im, (pad, pad))
            im = canvas.rotate(-lean, resample=Image.NEAREST,
                               center=(canvas.width / 2, canvas.height - 1))
        if flash > 0:
            alpha = im.split()[3]
            white = Image.new("RGBA", im.size, (255, 255, 255, 255))
            white.putalpha(alpha.point(lambda a: int(a * min(0.55, flash))))
            im = Image.alpha_composite(im, white)

        _FRAMES[key] = im
        return im


# --------------------------------------------------------------------------- #
# 参数
# --------------------------------------------------------------------------- #
@dataclass
class MobSpec:
    key: str
    sprite: Sprite
    hp: int = 3
    w_ratio: float = 32 / 56          # 身宽 = 向导身体高 × 这个比例
    motion: str = "chase"
    params: dict = field(default_factory=dict)
    # 命中盒（都被当成矩形，占自身宽/高的多少）
    hit_w: float = 0.30
    hit_h: float = 0.55
    hit_dy: float = 0.48              # 盒子中心相对脚底往上多少
    aim_dy: float = 0.55              # 箭瞄身体多高（相对脚往上）
    # 接触伤害
    contact_w: float = 0.0            # 自身宽的多少
    contact_pet: float = 0.30         # 向导宽的多少
    contact_pad: float = 0.0          # 固定像素 × zoom
    contact_air_only: bool = False    # 只有腾空时才撞人（史莱姆是扑上去才算）
    hit_cool: float = 1.3
    spawn_cool: float = 0.0           # 出场多久内不撞人
    # 死亡
    die_flash: float = 0.10           # 先白闪这么久
    die_drop: float = 0.45            # 什么时候掉战利品
    die_total: float = 1.15           # 多久算彻底收场
    gore: bool = True
    gore_cols: int = 4
    gore_rows: int = 5
    gore_blood: bool = True
    drops: tuple = ()
    cheer: bool = True
    flash_color: tuple = (255, 255, 255)
    burst_cols: tuple = ("#cfc4b2", "#9a8f80", "#b9ad9c")   # 受击/那一下的碎屑配色


# --------------------------------------------------------------------------- #
# 运动方式
# --------------------------------------------------------------------------- #
class Motion:
    """所有运动方式的共同接口。只碰 mob 的 x / feet_y / squash / anim。"""

    def __init__(self, mob, params: dict):
        self.mob = mob
        self.p = params or {}
        self.squash = 1.0
        self.anim = 0.0
        self.air = False

    def step(self, dt, now):
        raise NotImplementedError

    def visual(self) -> dict:
        return dict(idx=0, squash=self.squash, lean=0.0)


class SlimeHop(Motion):
    """原版 AI_001_Slimes：落地站 rest → 起跳前 windup 抖动 → 抛物线 → 落地。

    参数全是原版 tick 值（见 original.py），换皮成绿/紫史莱姆只要改 jump_v / rest。
    """

    def __init__(self, mob, params):
        super().__init__(mob, params)
        p = self.p
        self.jump_v = p.get("jump_v", og.SLIME_JUMP_V)
        self.big_v = p.get("big_v", og.SLIME_BIG_V)
        self.jump_vx = p.get("jump_vx", og.SLIME_JUMP_VX)
        self.big_vx = p.get("big_vx", og.SLIME_BIG_VX)
        self.rest = p.get("rest", og.SLIME_REST)
        self.big_rest = p.get("big_rest", og.SLIME_BIG_REST)
        self.windup = p.get("windup", og.SLIME_WINDUP)
        self.pace = p.get("pace", 0.35)       # 只压等待时间，跳高跳距保持原版
        self.big_every = p.get("big_every", og.SLIME_BIG_EVERY)
        self.vy = 0.0
        self.vx = 0.0
        self.t = float(self.rest)             # 出场那一下就直接起跳
        self.hops = 0
        self.last_big = False
        self.landed = 0.0

    def step(self, dt, now):
        mob = self.mob
        zoom = mob.pet.zoom
        cx, ground = mob.pet_center()
        dist = mob.x - cx
        self.t += dt
        squash = 1.0

        if self.air:
            # 精确积分（y += v·dt + ½a·dt²）：主循环只有 30fps，
            # 用朴素的「先加再走」每帧都会少算一点，跳高会矮 10% 以上
            g = og.acc(og.GRAVITY, zoom)
            mob.feet_y += self.vy * dt + 0.5 * g * dt * dt
            self.vy += g * dt
            mob.x += self.vx * dt
            if mob.feet_y >= ground:
                mob.feet_y = ground
                self.air = False
                self.vy = 0.0
                self.vx = 0.0
                self.t = 0.0
                self.hops += 1
                self.landed = 0.10            # 落地压一下，0.1 秒回弹
                squash = 0.78
        elif not mob.dead:
            rest = (self.big_rest if self.last_big else self.rest) * self.pace
            self.landed = max(0.0, self.landed - dt)
            if self.landed > 0:
                squash = 0.78 + 0.22 * (1.0 - self.landed / 0.10)
            t0 = max(0.0, rest - self.windup * self.pace)
            if self.t >= t0:                  # 起跳前抖动（原版 aiAction = 1）
                k = min(1.0, (self.t - t0) / self.windup)
                squash = 0.82 + 0.06 * math.sin(k * math.pi * 6.0)
            if self.t >= rest:
                big = self.hops >= self.big_every
                jv = self.big_v if big else self.jump_v
                rv = self.big_vx if big else self.jump_vx
                self.vy = -og.v(jv, zoom)
                self.vx = math.copysign(og.v(rv, zoom), -dist if abs(dist) > 1.0 else 1.0)
                self.last_big = big
                if big:
                    self.hops = 0
                self.air = True
                self.t = 0.0
                squash = 1.08
        self.squash = squash

    def visual(self):
        return dict(idx=0, squash=self.squash, lean=0.0)


class WalkerChase(Motion):
    """原版 AI_003_Fighters：恒定顶速走过来，贴住就是接触伤害。

    宁芙用的就是这套（2 px/tick）。原版 `AI_007_TownEntities` 也是同一族，
    以后要做「会走路的怪」直接挂这个，改 vmax 就行。
    """

    def __init__(self, mob, params):
        super().__init__(mob, params)
        p = self.p
        self.vmax = p.get("vmax", og.FIGHT_VMAX)     # px/tick
        # 原版 Fighter AI 不是一开跑就全速：每 tick 只加 0.07（NPC.cs AI_003_Fighters
        # 里 `velocity.X += 0.07f`，上限 2f），0 到满速要 0.48 秒。
        # 这边以前直接按满速位移，起步那一下特别冲。
        self.accel = p.get("accel", og.FIGHT_ACCEL)
        # 一个走路循环走过几个身位。原版是 2px/tick + 15fps 动画、14 帧一循环，
        # 折算正好 ~2.9 身位；填 1.15 会让脚步快 2.6 倍，看着就是「腿空转、人在滑」。
        self.stride = p.get("stride", 2.9)
        self.stop_ratio = p.get("stop_ratio", 0.0)   # 贴到自身宽多少倍就停
        self.frames = p.get("frames", 14)            # 循环帧数（精灵表用）
        self.vx = 0.0

    def step(self, dt, now):
        mob = self.mob
        cx, _ = mob.pet_center()
        zoom = mob.pet.zoom
        prev_x = mob.x
        vmax = og.v(self.vmax, zoom)
        accel = og.acc(self.accel, zoom)
        stop = mob.w * self.stop_ratio
        gap = abs(mob.x - cx) - stop
        if gap > 1.0:
            d = 1.0 if cx > mob.x else -1.0
            self.vx += d * accel * dt
            self.vx = max(-vmax, min(vmax, self.vx))
            mob.x += max(-gap, min(gap, self.vx * dt))
            if abs(cx - mob.x) > 1.0:
                mob.dir = 1 if cx > mob.x else -1
        else:
            # 到跟前就撒手，速度按原版那样每 tick ×0.8 刹住
            self.vx *= 0.8 ** (dt * 60.0)
            if abs(self.vx) < 1.0:
                self.vx = 0.0
        moved = mob.x - prev_x
        # 朝向只看「人在哪边」，不看这一帧往哪挪 —— 挨箭震退时位移是反的，
        # 以前按位移算朝向，一挨打就猛地转身，看着像朝错方向。
        if abs(cx - mob.x) > 1.0:
            mob.dir = 1 if cx > mob.x else -1
        stride = max(8.0, mob.w * self.stride)
        self.anim = (self.anim + abs(moved) / stride) % 1.0
        self.moving = abs(moved) > 0.05
        self.squash = 1.0
        self.air = False

    def visual(self):
        n = max(1, int(self.p.get("frames", 14)))
        # 站着的时候回第 0 帧（原版就是这样）。以前停在哪儿就定格在那一帧，
        # 常见停在「一条腿迈出去」的中间帧，看着像半蹲着不动。
        idx = (int(self.anim * n) % n) if getattr(self, "moving", False) else 0
        return dict(idx=idx, squash=self.squash, lean=0.0)


MOTIONS = {"hop": SlimeHop, "chase": WalkerChase}


# --------------------------------------------------------------------------- #
# 怪物名册：加一只新怪 = 在这里加一条
# --------------------------------------------------------------------------- #
SPECS: dict[str, MobSpec] = {
    # 蓝史莱姆：一跳一跳靠近，扑到身上才算撞人（原版 AI_001_Slimes）
    "slime": MobSpec(
        key="slime",
        sprite=Sprite(paths.BLUE_SLIME, 32, 22, n=1,
                      eyes=((11, 9, 2, 3), (17, 9, 2, 3)), squash_spread=0.60),
        hp=4,                          # 原版 14 HP、木弓 5 伤 ≈ 3 箭；桌面按 4 箭配
        w_ratio=32 / 56,
        motion="hop",
        params=dict(pace=0.35),        # 只压等待时间，跳高跳距保持原版
        hit_w=0.55, hit_h=0.95, hit_dy=0.55, aim_dy=0.75,
        contact_w=0.52, contact_pet=0.114, contact_air_only=True, hit_cool=2.2,
        die_flash=0.0, die_drop=0.0, die_total=1.05,
        gore_cols=4, gore_rows=5,
        drops=(("coin", 1, 1, 1.00),),
        burst_cols=("#3d7ae0", "#6ba8f5", "#1d3f86", "#dfe9ff"),
    ),
    # 宁芙：贴地走过来撞人（原版 AI_003_Fighters，type 196）
    # 原版满速 2 px/tick（NPC.cs:58131 那张 type 表里就有 196，上限写死 2f）。
    # 桌面按 1.5 跑：桌宠一屏只站得下原版 1/3 的格数，照搬 2 px/tick 会像飞奔。
    "nymph": MobSpec(
        key="nymph",
        sprite=Sprite(paths.NYMPH_SHEET, 38, 56, n=14, foot_pad=2),
        hp=5,                          # 原版 300 HP 要 60 箭，桌面按 5 箭配
        w_ratio=38 / 56,
        motion="chase",
        params=dict(vmax=1.5, accel=og.FIGHT_ACCEL, stride=2.9, frames=14),
        hit_w=0.30, hit_h=0.58, hit_dy=0.48, aim_dy=0.53,
        contact_w=0.0, contact_pet=0.30, contact_pad=20.0, hit_cool=1.3,
        die_flash=0.10, die_drop=0.45, die_total=1.15,
        gore_cols=4, gore_rows=5,
        drops=(("coin", 1, 3, 1.00), ("coin_silver", 1, 1, 0.12),
               ("coin_gold", 1, 1, 0.03)),
        burst_cols=("#b9ad9c", "#9a8f80", "#cfc4b2"),
    ),
}


# --------------------------------------------------------------------------- #
# 怪物
# --------------------------------------------------------------------------- #
class Mob:
    """一只在场上的怪。位置、血量、闪白、死亡、碎块、掉币都在这里，和它长什么样无关。"""

    def __init__(self, spec: MobSpec, pet, stage, particles, x, ground, dir_=-1, cool=None):
        self.spec = spec
        self.pet = pet
        self.stage = stage
        self.particles = particles
        self.x = float(x)
        self.ground = float(ground)
        self.feet_y = float(ground)
        self.dir = dir_
        self.dead = False
        self.gored = False
        self.dropped = False
        self.dead_t0 = None
        self.hp = spec.hp
        self.flash = 0.0
        self.flash_col = spec.flash_color
        self.cool = spec.spawn_cool if cool is None else cool
        self.item = None

        body_h = 240.0 * pet.zoom * 0.875
        self.w = max(10, int(body_h * spec.w_ratio))
        self.k = self.w / float(spec.sprite.fw)
        self.h = max(7, int(spec.sprite.fh * self.k))

        self.motion = MOTIONS.get(spec.motion, WalkerChase)(self, spec.params)
        canvas = stage.canvas
        if canvas is not None:
            self.item = canvas.create_image(self.x - stage.vl, self.feet_y - stage.vt, anchor="s")

    # ---------------- 几何 ---------------- #
    def pet_center(self):
        w, h = self.pet._win_size()
        return self.pet.x + w / 2.0, float(self.pet.ground)

    def aim_y(self):
        return self.feet_y - self.h * self.spec.aim_dy

    def hit_test(self, x, y):
        sp = self.spec
        return (abs(x - self.x) < max(5.0, self.w * sp.hit_w)
                and abs(y - (self.feet_y - self.h * sp.hit_dy)) < max(5.0, self.h * sp.hit_h))

    def touching(self, pet_cx, pet_w):
        sp = self.spec
        if sp.contact_air_only and not self.motion.air:
            return False
        reach = sp.contact_w * self.w + sp.contact_pad * self.pet.zoom + sp.contact_pet * pet_w
        return abs(self.x - pet_cx) < reach

    # ---------------- 生命周期 ---------------- #
    def step(self, dt, now):
        self._now = now
        self.flash = max(0.0, self.flash - dt * 6.0)
        self.cool = max(0.0, self.cool - dt)
        if not self.dead:
            self.motion.step(dt, now)
        else:
            self._step_dead(now)

    def _step_dead(self, now):
        age = now - (self.dead_t0 or now)
        self.flash = 1.0 if age < self.spec.die_flash else 0.0
        if not self.gored and age >= self.spec.die_flash:
            self.gored = True
            if self.spec.gore:
                self._spawn_gore()
        if not self.dropped and age >= self.spec.die_drop:
            self.dropped = True
            self.drop_loot()

    def gone(self, now) -> bool:
        return self.dead and (now - (self.dead_t0 or now)) >= self.spec.die_total

    def kill(self, now=None):
        if self.dead:
            return
        self.dead = True
        self.dead_t0 = now if now is not None else getattr(self, "_now", None) or 0.0
        self.flash = 1.0
        if self.spec.cheer:
            try:
                self.pet.cheer()
            except Exception:
                pass

    def burst(self, x, y, power=1.0):
        """原版那种「挨打/碎掉」的碎屑：从命中点往四周溅，受重力。"""
        pet = self.pet
        n = int(6 + 9 * power)
        for _ in range(n):
            ang = random.uniform(0, math.tau)
            spd = random.uniform(90, 340) * power
            size = random.uniform(3.0, 6.5) * max(0.6, pet.zoom)
            self.particles.block(x, y, size / 2.0,
                                 random.choice(self.spec.burst_cols),
                                 math.cos(ang) * spd,
                                 math.sin(ang) * spd - 80,
                                 random.uniform(0.55, 0.95))

    def on_hit(self, x, y):
        """挨了一箭。震退半步、闪白、掉血，血空了就死。"""
        if self.dead:
            return
        self.hp -= 1
        self.flash = 1.0
        cx, _ = self.pet_center()
        away = 1.0 if self.x >= cx else -1.0
        # 震退只退一点点。以前 0.55 身位，一箭就是一次看得见的瞬移，
        # 而且下一步又走回来，整体像在原地抽搐。
        self.x += away * self.w * 0.18
        self.particles.flash(x - self.stage.vl, y - self.stage.vt,
                            max(4.0, self.w * 0.24))
        self.burst(x - self.stage.vl, y - self.stage.vt, 0.6)
        if self.hp <= 0:
            self.kill(getattr(self, "_now", None))

    # ---------------- 死亡 ---------------- #
    def drop_loot(self):
        for kind, lo, hi, chance in self.spec.drops:
            if chance < 1.0 and random.random() > chance:
                continue
            for _ in range(random.randint(lo, hi)):
                try:
                    self.pet.drop_loot(self.x + random.uniform(-14, 14) * self.pet.ui,
                                       self.feet_y, kind)
                except Exception:
                    pass

    def _spawn_gore(self):
        """把立绘按网格切碎弹出去 —— 原版怪物死亡的那套 gore。

        直接用当前这一帧的源图切，碎片配色和本人一致。
        """
        canvas = self.stage.canvas
        sp = self.spec
        if canvas is None:
            return
        src = sheet(sp.sprite.path)
        if sp.sprite.n > 1:
            idx = int(self.motion.visual().get("idx", 0)) % sp.sprite.n
            src = src.crop((0, idx * sp.sprite.fh, sp.sprite.fw, (idx + 1) * sp.sprite.fh))
        if sp.sprite.facing(self.dir):
            src = src.transpose(Image.FLIP_LEFT_RIGHT)
        W, H = src.size
        cols = max(1, sp.gore_cols)
        rows = max(1, sp.gore_rows)
        cw, ch = max(1, W // cols), max(1, H // rows)
        cells = []
        for r in range(rows):
            for c in range(cols):
                box = (c * cw, r * ch, (c + 1) * cw, (r + 1) * ch)
                piece = src.crop(box)
                if piece.getbbox() is None:
                    continue
                cells.append((box, piece))
        if not cells:
            return
        random.shuffle(cells)
        pick = cells[:max(6, min(len(cells), 10))]

        pet = self.pet
        top = self.feet_y - self.h
        for box, piece in pick:
            w = max(2, int(round(piece.width * self.k)))
            h = max(2, int(round(piece.height * self.k)))
            img = piece.resize((w, h), Image.NEAREST)
            px = self.x - W * self.k / 2 + (box[0] + cw / 2) * self.k
            py = top + (box[1] + ch / 2) * self.k
            ang = random.uniform(0, math.tau)
            spd = random.uniform(240, 520) * pet.zoom
            self.particles.image(px - self.stage.vl, py - self.stage.vt, img,
                                 ("gore", sp.sprite.path, box, round(self.k, 3)),
                                 math.cos(ang) * spd,
                                 math.sin(ang) * spd - 200 * pet.zoom,
                                 random.uniform(0.7, 1.2))
        if sp.gore_blood:
            for _ in range(10):
                r = max(1, int(random.uniform(1.0, 2.4) * pet.ui))
                px = self.x - self.stage.vl + random.uniform(-8, 8) * pet.zoom
                py = top - self.stage.vt + random.uniform(6, H * self.k * 0.8)
                self.particles.block(px, py, r,
                                     random.choice(("#a3232b", "#7d1a20", "#c23a3f")),
                                     random.uniform(-70, 70) * pet.zoom,
                                     random.uniform(-90, -20) * pet.zoom,
                                     random.uniform(0.5, 1.0))

    # ---------------- 绘制 ---------------- #
    def draw(self):
        canvas = self.stage.canvas
        if canvas is None or self.item is None:
            return
        v = self.motion.visual()
        flash = round(self.flash, 1)
        flip = self.spec.sprite.facing(self.dir)
        img = self.spec.sprite.frame(v.get("idx", 0), self.k, flip=flip,
                                     squash=v.get("squash", 1.0), flash=flash,
                                     lean=v.get("lean", 0.0))
        tag = (self.spec.key, v.get("idx", 0), img.size, flip,
               round(v.get("squash", 1.0), 2), flash, round(v.get("lean", 0.0), 1))
        photo = self.stage.photo(img, tag)
        try:
            canvas.itemconfig(self.item, image=photo)
            canvas.coords(self.item, self.x - self.stage.vl, self.feet_y - self.stage.vt)
            canvas.itemconfig(self.item, state=("hidden" if self.gored else "normal"))
        except Exception:
            pass
