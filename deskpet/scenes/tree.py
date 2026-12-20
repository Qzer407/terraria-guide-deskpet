# -*- coding: utf-8 -*-
"""砍树：树出现在向导手边 → 三斧子 → 树当场消失、崩一蓬木屑 → 掉三个苹果。

为什么单独一个文件、而不是塞进 scenes/：`scenes/` 那边是「随机刷怪」的剧本，
怪由 mobs/registry 定义、行为在 abilities 里，一套是「敌人」的逻辑；
砍树是**菜单点的一次性动作**，树不是怪、也不会主动干人。两者混在一起，
以后加「钓鱼 / 挖矿」还得往 RULES 里塞假事件。

树画在自己的小窗口上（和掉落物一个路数：透明色键 + 鼠标穿透），
因为它 16 格高（84x256 游戏像素）、比桌宠窗口（64 宽）高出一大截，塞不进主画布。
主画布上只画砍树的动作（`sprite.CLIPS["chop"]`），树在窗口外面。

几条规矩（改了会不像原版，别乱动）：
1. **树干贴着手**：树心离人身 23 游戏像素，斧头正好落在树干上，不是隔空砍。
2. **树不晃**：原版的树是图格，被砍时整棵树纹丝不动，只有斧口崩 dust；
   所谓「摇晃（ShakeTree）」是另一套机制（掉橡实/小动物），不是砍树的动画。
3. **砍在树根那一格**：斧口咬在最底下那层树干上（`art.TREE_HIT_UP` = 32 游戏像素，离树根 2 格），
   原版砍这一格会摧毁整棵树。
4. **砍断是崩开、不是倒下**：原版树被摧毁没有「整棵躺在地上」这一态，是当场消失、
   每一格各崩一蓬木屑（Dust.png 的木材那颗，8x8、会缩小散掉）。
5. **苹果从树干落点掉**：三颗落在树根附近，走原有掉落物流程（自己走过去捡）。
6. **树在最底层**：树窗钉在 Z 序最下面（`HWND_BOTTOM`），人和斧子都在它前面。
"""
from __future__ import annotations
from deskpet import timebase

import random
import time
import tkinter as tk

from PIL import Image, ImageTk

import deskpet.art as pet_art
from deskpet import scaling, sfx, visibility
from deskpet.win32 import (KEY, make_click_through, place_at_bottom,
                           place_below, virtual_screen)

# 原版 1.4.5.8 Player.cs L51134：斧砍树每击伤害 = int(axe * 1.2f)。
# 铜斧 3506 axe=7 → 每击 int(7*1.2)=8；树图格 HP 上限 100（HitTile.cs）
# → 13 击（13*8=104 ≥ 100）砍倒。出处：terraria-guide-deskpet 对齐记录。
AXE_POWER = 7
AXE_HIT = int(AXE_POWER * 1.2)      # 8
CHOP_HP = 100
CHOPS = 13                          # ceil(100 / 8) = 13 斧
# 铜斧出处：斧力 35%、伤 3、击退 4.5、暴击 4%；useTime 21 tick(0.35s)、
# Use animation 30 tick(0.5s)（zenith）。桌宠 SWING 对齐挥砍动画 30 tick=0.5s；
# 挥砍帧 21→24→22 以 8fps 铺在这 0.5s 内。
SWING = 0.5
SWING_FPS = 8.0
# 一斧子里「斧头咬进树干」的时刻（第二帧 24 的中段）
HIT_AT = 0.28
# 砍断：原版树被摧毁是「当场消失」，没有整棵倒下、也没有碎块动画 ——
# 屏幕上只剩一蓬 Dust.png 里的原版木屑尘，飘完就没。
BURST_TIME = 0.62          # 树消失后木屑飘多久收场
# 树心离人身多远（游戏像素）
TREE_GAP = 23.0

# 砍中那一下、以及崩开时喷的原版 dust：Dust.png 行 0 的棕色颗粒。
# 原版每颗 dust 就是一张 8×8 的 sprite，不播帧动画，靠漂移 + 渐隐收场。
CHIP_N = 9
BURST_N = 80               # 崩开时整棵树（每一格各一蓬）喷多少粒
# 树高（游戏像素）：原版森林树长成后 9~20 格，这里取 16 格 = 树的上限档
# （wiki：多数树 9-20 格、长成要 16 格净空）。原生贴图只有 8.9 格（76x142），
# 所以树干按原版那 8 行「纯树干」一节一节往上接，树冠大小不动 —— 原版高树就是这么长的。
TREE_GAME_H = 256
# 原版砍树掉落（WorldGen.KillTile_GetTreeDrops，1.4.5.8）：
#   · 每格树图格基础掉 1 木材；若 rand.Next(35) <= axe(7) 或 rand.Next(3)==0
#     再额外掉 1 木材 → 每格 1~2 木材，没有固定苹果；
#   · 底部树干（frameY>=198）50% 掉 1 橡实；森林树有 3 处叶丛，
#     对应原版每片叶子 50% 掉 1 橡实。
# 桌宠树高 16 格 = 16 个树图格；木材按 3 堆放地上（避免桌上同时开 20 多扇
# 掉落物小窗），每堆带件数，全部捡完总数和逐格掉一致。
TREE_TILES = 16
WOOD_PILE_COUNT = 3
LEAF_PATCHES = 3
ACORN_CHANCE = 0.5
# 裂纹表 TileCracks 共 4 档；13 击按 1/4/7/10 斧推进到第 0/1/2/3 行。
CRACK_STAGES = 4


def crack_stage(hits: int) -> int:
    """把 0~13 击映射到原版裂纹表的 1~4 档（0 击不叠裂纹）。"""
    if hits <= 0:
        return 0
    return min(CRACK_STAGES, 1 + (hits - 1) * CRACK_STAGES // CHOPS)


def roll_tree_drops(rand=None):
    """按原版 KillTile_GetTreeDrops 掷一棵 16 格树的（木材数, 橡实数）。"""
    rnd = rand or random
    wood = 0
    for _ in range(TREE_TILES):
        wood += 1
        # 原版 genRand.Next(35) <= axe || Main.rand.Next(3) == 0
        if rnd.randint(0, 34) <= AXE_POWER or rnd.randint(0, 2) == 0:
            wood += 1
    acorns = sum(1 for _ in range(LEAF_PATCHES) if rnd.random() < ACORN_CHANCE)
    return wood, acorns


class ChopTree:
    """砍树这一场戏的全部状态。`app.DeskPet` 挂一个实例，主循环每帧 tick。"""

    def __init__(self, pet):
        self.pet = pet
        self.active = False
        self.win = None
        self.canvas = None
        self.photo = None
        self.item = None
        self.img = None             # 立着的树（PIL，挨斧子时换受伤版）
        self._dust_cache = {}       # dust 动画帧（PhotoImage），按 anim+k 缓存
        self.w = self.h = 0
        self.base_screen = (0, 0)   # 树根在屏幕上的位置
        self.t0 = 0.0
        self.phase = "idle"         # chop / burst
        self.hits = 0
        self.cw = self.ch = 0
        self._sig = None
        self.chips = []             # 崩出来的木屑 / 叶子
        self.dmg = 0                # 已经砍中几斧（0~13），裂纹按 crack_stage 折算
        self._last_step = 0.0
        self._top = None            # 树窗上一次的置顶状态（跟人走，别每帧重设）
        self._stack_at = 0.0        # 下一次重排 Z 序的时刻
        self._pos = None            # 树窗上一次的整数坐标（没变就不发 geometry）
        scaling.of(pet).register(self)

    def on_scale(self, scale):
        """大小档位变化：树按新世界系数重烘、重新对齐到玩家手边。"""
        if not self.active or self.phase != "chop":
            return
        pet = self.pet
        k = pet.k
        img = pet_art.tree_art(TREE_GAME_H, k, crack_stage(self.hits))
        self.img = img
        self.w, self.h = img.size
        wpet = pet._win_size()[0]
        feet = pet.stand_feet()
        cx = pet.x + wpet * 0.5 + TREE_GAP * k
        self.base_screen = (int(round(cx)), int(round(feet)))
        if self.win is not None:
            self._close_window()
            self.chips = []
        self._sig = None
        self._pos = None
        self._open_window()

    # ---------------- 开场 / 收场 ---------------- #
    def start(self):
        pet = self.pet
        if self.active or pet.mode in ("drag", "sleep", "fall", "jump", "pinch"):
            return False
        k = pet.k
        self.img = pet_art.tree_art(TREE_GAME_H, k, 0)
        self.w, self.h = self.img.size
        self.dmg = 0

        wpet = pet._win_size()[0]
        feet = pet.stand_feet()
        cx = pet.x + wpet * 0.5 + TREE_GAP * k
        self.base_screen = (int(round(cx)), int(round(feet)))

        # 树站在人右边：先朝向它，再进砍树动作
        pet.dir = 1
        self._top = None
        self._stack_at = 0.0
        self._open_window()
        self.active = True
        self.phase = "chop"
        self._pos = None
        self._sig = None
        self.hits = 0
        self.t0 = timebase.now()
        pet.set_mode("chop")
        return True

    def stop(self, drop_apples=True, drop_loot=None):
        pet = self.pet
        # drop_apples 是旧参数名（states/tests 传 False 收场不掉东西）；
        # drop_loot 是语义更清楚的新别名，二者任一为 False 都不掉。
        should_drop = drop_apples if drop_loot is None else drop_loot
        if should_drop and self.active and self.hits >= CHOPS:
            self._drop_tree_loot()
        self._close_window()
        if self.active and pet.mode == "chop":
            pet.set_mode("idle")
        self.active = False
        self.phase = "idle"
        self.img = None
        self.chips = []

    def _drop_tree_loot(self):
        """按原版 KillTile_GetTreeDrops 掉木材（3 堆，每堆带件数）和橡实。"""
        pet = self.pet
        bx, by = self.base_screen
        k = pet.k
        wood, acorns = roll_tree_drops()
        # 木材分成 3 堆，左右错开落在树根附近
        piles = []
        base, rem = divmod(wood, WOOD_PILE_COUNT)
        for i in range(WOOD_PILE_COUNT):
            n = base + (1 if i < rem else 0)
            if n > 0:
                piles.append(n)
        for i, n in enumerate(piles):
            off = (i - (len(piles) - 1) / 2.0) * 12.0 * k
            pet.drop_loot(bx + off, by, "wood", stack=n)
        # 橡实逐颗掉（原版每片叶子 50% 掉 1 颗）；苹果不是砍树主掉落
        for i in range(acorns):
            off = random.uniform(-14.0, 14.0) * k
            pet.drop_loot(bx + off, by, "acorn")

    # ---------------- 窗口 ---------------- #
    def _open_window(self):
        pet = self.pet
        pad = self.h + 12          # 碎块要往两边飞出去，画布留够（树根钉在正中）
        self.cw = self.w + 2 * pad
        self.ch = self.h + 12
        self.win = tk.Toplevel(pet.root)
        self.win.overrideredirect(True)
        self.win.config(bg=KEY)
        try:
            self.win.wm_attributes("-transparentcolor", KEY)
        except Exception:
            pass
        self.canvas = tk.Canvas(self.win, width=self.cw, height=self.ch, bg=KEY,
                                highlightthickness=0, bd=0)
        self.canvas.pack()
        self._paint(self.img, 0.0)
        self._mask()
        # 树在人后面：光 lift() 抢不过「后建的窗口」，直接排 Z 序
        self.restack()
        visibility.of(pet).register_window(self.win)

    def restack(self):
        """树永远在人下面：人和斧子压着树，树压在别的东西后面。

        以前是把人硬抬成置顶（顺手改了用户「总在最前」的设置）再压在树上面，
        窗口一改尺寸、系统重排 Z 序，树又翻上去把人盖住。现在两头分开管：
        · 人开了「总在最前」→ 树也跟着置顶，但插在人**后面一层**（同一层里排 Z 序）；
        · 人没开 → 树直接钉到 `HWND_BOTTOM`，最底下那一层，谁都压得住它。
        换句话说，树的置顶状态永远跟着人走，既不偷偷改人的设置，也不会自己冒头。
        """
        if self.win is None:
            return
        pet = self.pet
        top = bool(int(pet.root.attributes("-topmost") or 0))
        if top != self._top:
            self._top = top
            try:
                self.win.attributes("-topmost", top)
            except Exception:
                pass
        if top:
            place_below(self.win.winfo_id(), pet.root.winfo_id())
        else:
            place_at_bottom(self.win.winfo_id())

    def _mask(self):
        try:
            make_click_through(self.win.winfo_id())
        except Exception:
            pass

    # ---------------- 木屑（原版 Dust.png） ---------------- #
    def _dust_photo(self, type_id, scale=1.0):
        """Dust.png 里的一颗（转成 Tk 图，按 k*scale 缓存）。"""
        key = (int(type_id), round(self.pet.k * scale, 3))
        got = self._dust_cache.get(key)
        if got is not None:
            return got
        img = pet_art.dust_sprite(type_id, self.pet.k * scale)
        photo = ImageTk.PhotoImage(self.pet._to_photo(img))
        self._dust_cache[key] = photo
        return photo

    def _spawn_dust(self, x, y, vx, vy, life=None, grav=None):
        """放一粒原版 dust：一张 8×8 sprite，带初速和重力，飘完就从画布上删掉。

        原版 dust 在寿命后半程会**缩小**（不是淡出，Tk 画布做不了逐帧混合），
        所以同时备一张 0.55 倍的小图，到点换上去 —— 看起来就是木屑碎没了。
        """
        if self.canvas is None:
            return
        k = self.pet.k
        type_id = random.choice(pet_art.DUST_WOOD)
        scale = random.uniform(0.75, 1.0)
        photo = self._dust_photo(type_id, scale)
        item = self.canvas.create_image(x, y, image=photo, anchor="nw")
        life = random.uniform(0.26, 0.40) if life is None else life
        self.chips.append({
            "item": item, "photo": photo,
            "small": self._dust_photo(type_id, scale * 0.55),
            "shrink_at": life * 0.55,
            "born": timebase.now(),
            "birth_y": y,
            "x": x, "y": y, "vx": vx, "vy": vy,
            "g": (900.0 if grav is None else grav) * k,
            "life": life,
        })

    def _chips(self, big=False):
        """挨斧子那一下：斧口崩出原版木屑尘（Dust.png 里木材那几颗）。

        落点就是斧头砍中的位置 —— 按原版，斧子砍的是**树干最底下那一格**，
        所以 dust 从树根上方一点点（TREE_HIT_UP = 12 游戏像素）迸出来，
        朝两侧和斜上方飞，跟原版打在图格上的那蓬木屑一个位置。
        """
        sfx.play("chop")
        if self.canvas is None:
            return
        k = self.pet.k
        pad = (self.cw - self.w) // 2
        cx = pad + self.w // 2 - 4.0 * k
        cy = self.h - pet_art.TREE_HIT_UP * k
        n = CHIP_N * (2 if big else 1)
        for _ in range(n):
            side = 1 if random.random() < 0.55 else -1       # 多数往外面崩
            x = cx + random.uniform(-1.5, 2.5) * k
            y = cy + random.uniform(-5, 3) * k
            self._spawn_dust(x, y,
                             side * random.uniform(55.0, 165.0) * k,
                             -random.uniform(60.0, 190.0) * k)

    def _burst_dust(self):
        """砍断那一下：树当场消失，整棵树的每一格各崩一蓬原版木屑。

        原版树是图格拼的，摧毁时是**每一格各碎一次**，所以 dust 不是从树心
        往外炸一圈，而是沿整条树干（含树冠）上下均匀地一颗一颗蹦出来、
        两三帧就散掉。这里按树干 7 : 树冠 3 的比例撒。
        """
        self._hide_tree()
        if self.canvas is None:
            return
        k = self.pet.k
        pad = (self.cw - self.w) // 2
        w, h = float(self.w), float(self.h)
        trunk_x = pad + w * 0.5
        for i in range(BURST_N):
            if i % 10 < 7:                       # 树干：细长一条，整根都碎
                x = trunk_x + random.uniform(-7.0, 7.0) * k
                y = random.uniform(0.10, 0.98) * h
            else:                                # 树冠：宽一些，位置偏上
                x = pad + random.uniform(0.16, 0.84) * w
                y = random.uniform(0.04, 0.46) * h
            # 每格各自往两边崩，带一点随机，不朝同一个中心收
            self._spawn_dust(x, y,
                             random.uniform(-1.0, 1.0) * random.uniform(90.0, 300.0) * k,
                             -random.uniform(30.0, 210.0) * k,
                             life=random.uniform(0.20, 0.34))

    def _hide_tree(self):
        """把立着的树从画布上摘掉（原版砍倒是瞬间消失，不是慢慢淡出）。"""
        if self.canvas is not None and self.item is not None:
            try:
                self.canvas.delete(self.item)
            except Exception:
                pass
        self.item = None
        self.photo = None

    def _step_chips(self, t):
        if not self.chips:
            return
        if self.canvas is None:
            self.chips = []
            return
        # 真实帧间隔：主循环偶尔挤帧，写死 0.033 会让碎屑一秒就没了
        dt = t - getattr(self, "_chip_t", t)
        self._chip_t = t
        dt = min(0.05, max(0.001, dt))
        alive = []
        for c in self.chips:
            c["life"] -= dt
            if c["life"] <= 0:
                try:
                    self.canvas.delete(c["item"])
                except Exception:
                    pass
                continue
            c["vy"] += c["g"] * dt
            c["x"] += c["vx"] * dt
            c["y"] += c["vy"] * dt
            # 寿命过半就换成小一号的 sprite：原版 dust 是缩着散掉的
            if c.get("small") is not None and c["life"] <= c["shrink_at"]:
                try:
                    self.canvas.itemconfig(c["item"], image=c["small"])
                except Exception:
                    pass
                c["small"] = None
            try:
                self.canvas.coords(c["item"], c["x"], c["y"])
            except Exception:
                continue
            alive.append(c)
        self.chips = alive

    def _close_window(self):
        if self.win is not None:
            visibility.of(self.pet).unregister_window(self.win)
            try:
                self.win.destroy()
            except Exception:
                pass
        self.win = None
        self.canvas = None
        self.photo = None
        self.item = None

    # ---------------- 画一帧 ---------------- #
    def _paint(self, im: Image.Image, angle: float):
        """把树贴到窗口上：树根钉在 base_screen，按 angle 绕树根转。

        原版砍树树是图格（tile），被砍时整棵树**不晃动**，只有斧口崩 dust；
        所以这里只按「角度 + 已经挨了几斧」签名，不再做任何横移。
        """
        if self.canvas is None:
            return
        # 树没动就别重画：站着不动的时候每帧都合成一张大图太费
        sig = (round(angle, 1), int(getattr(self, "dmg", 0)))
        if sig == self._sig:
            return
        self._sig = sig

        pad = (self.cw - self.w) // 2
        base_local = (pad + self.w // 2, self.h)
        canvas = Image.new("RGBA", (self.cw, self.ch), (0, 0, 0, 0))
        canvas.alpha_composite(im, (pad, 0))
        if abs(angle) > 0.3:
            # rotate 的正方向是逆时针：往右倒就是负角
            canvas = canvas.rotate(-angle, resample=Image.NEAREST,
                                   center=base_local)
        left = self.base_screen[0] - base_local[0]
        top = self.base_screen[1] - base_local[1]
        pos = (int(left), int(top))
        # 倒树时这个坐标其实一直没变，以前每帧都发一次 geometry
        if pos != self._pos:
            self._pos = pos
            self.win.geometry("%dx%d+%d+%d" % (self.cw, self.ch, pos[0], pos[1]))
        self.photo = ImageTk.PhotoImage(self.pet._to_photo(canvas))
        if self.item is None:
            self.item = self.canvas.create_image(0, 0, image=self.photo, anchor="nw")
        else:
            self.canvas.itemconfig(self.item, image=self.photo)
        self.canvas.coords(self.item, 0, 0)

    # ---------------- 每帧 ---------------- #
    def tick(self, t):
        if not self.active:
            return
        pet = self.pet
        # 优先级：接管一动手 / 被拖 / 动作被别人顶掉 → 立刻收摊
        # （接管按方向键或左键时 states._cancel_action 会把 mode 从 chop 换掉，
        #   这里只需要认 mode 变没变，不重复判一遍输入）
        if pet.dragging or pet.mode != "chop":
            self.stop(drop_apples=False)
            return

        el = t - self.t0
        if self.phase == "chop":
            # Well Fed：原版 meleeSpeed +5% → 挥斧周期 ÷1.05（Player.cs L12619）
            mods = pet.buffs.stats() if getattr(pet, "buffs", None) else {}
            swing = SWING / (1.0 + mods.get("melee_speed", 0.0))
            hit_at = HIT_AT * swing / SWING
            total = CHOPS * swing
            if el >= total:
                # 砍断：原版是树当场消失 + 一蓬木屑尘，没有倒下、也没有碎块
                self.phase = "burst"
                self.t0 = t
                self._burst_dust()
                pet.set_mode("chop")          # 收势继续定格，人别在木屑飘时走开
                return
            # 每一斧子的命中时刻
            done = int(el // swing)
            into = el - done * swing
            if into >= hit_at and self.hits <= done:
                self.hits = done + 1
                self.dmg = self.hits
                # 树上叠一层裂纹：每砍一斧都换一张「受伤」的树
                self.img = pet_art.tree_art(TREE_GAME_H, pet.k, crack_stage(self.dmg))
                self._paint(self.img, 0.0)
                self._chips(self.hits >= CHOPS)
        else:
            age = t - self.t0
            if age >= BURST_TIME:
                self.stop(drop_apples=True)
                return
        self._step_chips(t)
        # 系统随时可能重排 Z 序（改窗口尺寸、别的窗口冒出来），每 0.35 秒补一次，
        # 不然砍到一半树又翻到人上面去了
        if t >= self._stack_at:
            self._stack_at = t + 0.35
            self.restack()
