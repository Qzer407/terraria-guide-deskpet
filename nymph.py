# -*- coding: utf-8 -*-
"""随机事件：迷失女孩 → 宁芙。

素材全部来自游戏原版（本机 Terraria 的 xnb 解出来，和 guide_official.png 同一像素尺度）：
    assets/source/lost_girl_sheet.png   20x322  7 帧 x 20x46   f0 伪装站姿 … f6 宁芙站姿
    assets/source/nymph_sheet.png       38x784  14 帧 x 38x56  宁芙动作循环

流程：
    SPAWN     淡入（缩放进场 + 扬灰）
    WAIT      站着装可怜，每 1.6s 抖一下；20s 没人来就走掉
    TRANSFORM 播原版 7 帧变形（0.05s/帧）
    FIGHT     宁芙近战：走路追 → 蓄力 → 突进撞人；没有远程
    DIE       白闪、压扁、掉金币
    DONE      收场

舞台是一条铺满虚拟屏幕的透明穿透层（和 battle.py 一个路数），平时 withdraw。
"""
from __future__ import annotations

import math
import os
import random
import time
import tkinter as tk

from PIL import Image, ImageDraw, ImageTk

import battle
import original as og

HERE = os.path.dirname(os.path.abspath(__file__))
ASSETS = os.path.join(HERE, "assets", "source")

# 帧尺寸（源像素）
LG_PATH = os.path.join(ASSETS, "lost_girl_sheet.png")
NY_PATH = os.path.join(ASSETS, "nymph_sheet.png")
LG_FW, LG_FH, LG_N = 20, 46, 7
NY_FW, NY_FH, NY_N = 38, 56, 14
# 两张表脚底都在帧底下 2px（实测），对齐时要用
FOOT_PAD = 2

# 时间参数
WAIT_LIFE = 20.0        # 没人靠近多久走掉
TRANS_DT = 0.05         # 变形每帧
WALK_DT = 0.07          # 宁芙循环每帧
SPAWN_T = 0.40

# 触发距离（屏幕像素，会乘 ui）
TRIGGER = 250.0

# 战斗
# 原版宁芙 300 HP、木弓 5 伤要 60 箭，桌面上打不动；桌面版按「5 箭打死」配。
HP = 5                  # 5 箭打死
# 速度走原版 Fighter AI：最大水平速度 2 px/tick，见 original.py
# 原版宁芙只有贴身接触伤害，没有突进/冲刺，所以这里也不再留 DASH_SPEED
HIT_COOL = 1.3          # 撞到人的冷却（原版接触伤害每 20 tick 判定一次）
SHOOT_GAP = 0.9         # 向导自动射箭间隔（与史莱姆战斗一致，0.52 秒拉弓 + 间隙）

# 掉落的金币：必掉铜币，小概率银币 / 金币
COIN_DROP = (("coin", 1, 3, 1.00), ("coin_silver", 1, 1, 0.12), ("coin_gold", 1, 1, 0.03))


# --------------------------------------------------------------------------- #
# 贴图
# --------------------------------------------------------------------------- #
_SHEETS: dict[str, Image.Image] = {}


def sheet(path: str) -> Image.Image:
    got = _SHEETS.get(path)
    if got is None:
        got = Image.open(path).convert("RGBA")
        _SHEETS[path] = got
    return got


_FRAMES: dict[tuple, Image.Image] = {}


def npc_frame(path: str, fw: int, fh: int, idx: int, k: float,
              flip: bool = False, squash: float = 1.0, flash: float = 0.0,
              lean: float = 0.0) -> Image.Image:
    """按 k（每个源像素画多大）渲染一帧，脚底对齐到图片底部。

    flash>0 时整体发白（受击 / 变形闪光），和史莱姆的闪白一个做法。
    """
    idx = int(idx)
    squash = round(max(0.55, min(1.35, squash)) * 30) / 30.0
    flash = round(max(0.0, min(1.0, flash)) * 10) / 10.0
    lean = round(lean, 1)
    key = (path, idx, round(k, 4), flip, squash, flash, lean)
    got = _FRAMES.get(key)
    if got is not None:
        return got

    src = sheet(path).crop((0, idx * fh, fw, (idx + 1) * fh))
    w = max(1, int(round(fw * k)))
    h = max(1, int(round(fh * k)))
    im = src.resize((w, h), Image.NEAREST)
    if squash != 1.0:
        # 压扁时横向摊开一点，保持体积感
        im = im.resize((max(2, int(w * (1.0 + (1.0 - squash) * 0.45))),
                        max(2, int(h * squash))), Image.NEAREST)
    if flip:
        im = im.transpose(Image.FLIP_LEFT_RIGHT)
    if abs(lean) > 0.2:
        pad = int(abs(math.radians(lean)) * im.height * 0.6) + 2
        canvas = Image.new("RGBA", (im.width + pad * 2, im.height + pad * 2), (0, 0, 0, 0))
        canvas.alpha_composite(im, (pad, pad))
        im = canvas.rotate(-lean, resample=Image.NEAREST, center=(canvas.width / 2, canvas.height - 1))
    if flash > 0:
        alpha = im.split()[3]
        white = Image.new("RGBA", im.size, (255, 255, 255, 255))
        white.putalpha(alpha.point(lambda a: int(a * min(0.55, flash))))
        im = Image.alpha_composite(im, white)

    _FRAMES[key] = im
    return im


# --------------------------------------------------------------------------- #
# 事件
# --------------------------------------------------------------------------- #
class NymphEvent:
    """迷失女孩 / 宁芙事件。挂在 pet.event 上，与 pet.battle 互斥。"""

    def __init__(self, pet):
        self.pet = pet
        self.win = None
        self.canvas = None
        self.item = None
        self.job = None
        self.active = False
        self.state = "off"

        self.vl = self.vt = 0
        self.vw, self.vh = 1920, 1080

        self.x = 0.0            # 她的中心 x（屏幕坐标）
        self.ground = 0.0       # 脚底 y
        self.k = 1.0            # 每个源像素多大
        self.dir = -1
        self.t0 = 0.0
        self.stage_t0 = 0.0

        self.flash = 0.0
        self.squash = 1.0
        self.lean = 0.0
        self.anim = 0.0          # 走路相位：按走过的距离推，不是按时间，不然脚会打滑

        self.hp = HP
        self.cool = 0.0
        self.next_shot = 0.0
        self.pending = None
        self.fight = "chase"     # chase / wind / dash / recover / die
        self.fight_t0 = 0.0
        self.fx = []

    # ---------------- 生命周期 ---------------- #
    def start(self) -> bool:
        if self.active or self.pet.battle.active:
            return False
        if self.pet.mode in ("drag", "fall"):
            return False
        # 站在别人窗口上的时候先落地，不然会悬在半空开打
        if self.pet.perch is not None:
            self.pet._hop_down()

        self._ensure()
        if self.win is None:
            return False

        pet = self.pet
        w, h = pet._win_size()
        self.k = (240.0 * pet.zoom * 0.875) / 56.0
        self.ground = float(pet.ground)

        cx = pet.x + w / 2.0
        side = random.choice((-1, 1))
        self.x = cx + side * random.uniform(420, 700) * pet.ui
        self.x = max(self.vl + 40 * pet.ui, min(self.x, self.vl + self.vw - 40 * pet.ui))
        self.dir = 1 if self.x < cx else -1

        self.hp = HP
        self.cool = SPAWN_T
        self.flash = 0.0
        self.squash = 0.6
        self.lean = 0.0
        self.pending = None
        self.next_shot = 0.0
        self.fight = "chase"
        self.fx = []
        self.anim = 0.0
        self._gored = False
        self._dropped = False
        self.home_x = pet.x        # 走位围着出发位置，不会一路退到屏幕边
        self.kite_cd = 0.0

        self.canvas.delete("all")
        self.item = self.canvas.create_image(self.x - self.vl, self.ground - self.vt,
                                             anchor="s")
        self.win.deiconify()
        self.win.attributes("-topmost", True)
        self._set_state("spawn")
        self.active = True
        return True

    def stop(self):
        self.active = False
        self._set_state("off")
        if self.job is not None:
            try:
                self.pet.root.after_cancel(self.job)
            except Exception:
                pass
            self.job = None
        if self.canvas is not None:
            try:
                self.canvas.delete("all")
            except Exception:
                pass
        if self.win is not None:
            try:
                self.win.destroy()
            except Exception:
                pass
        self.win = None
        self.canvas = None
        self.item = None
        self.fx = []
        _FRAMES.clear()

    def _ensure(self):
        r = self.pet.root
        self.vl = r.winfo_vrootx()
        self.vt = r.winfo_vrooty()
        self.vw = max(400, r.winfo_vrootwidth())
        self.vh = max(400, r.winfo_vrootheight())
        if self.win is not None:
            return
        self.win = tk.Toplevel(self.pet.root)
        self.win.overrideredirect(True)
        self.win.config(bg=battle.KEY)
        try:
            self.win.wm_attributes("-transparentcolor", battle.KEY)
        except Exception:
            pass
        self.win.attributes("-topmost", True)
        self.win.geometry(f"{self.vw}x{self.vh}+{self.vl}+{self.vt}")
        self.canvas = tk.Canvas(self.win, width=self.vw, height=self.vh,
                                bg=battle.KEY, highlightthickness=0, bd=0)
        self.canvas.pack()
        self.win.update_idletasks()
        try:
            import ctypes
            hwnd = self.win.winfo_id()
            parent = ctypes.windll.user32.GetParent(hwnd)
            battle._click_through(parent or hwnd)
        except Exception:
            pass
        self.win.withdraw()

    # ---------------- 状态 ---------------- #
    def _set_state(self, state: str):
        self.state = state
        self.stage_t0 = time.perf_counter()

    def tick(self, t: float, dt: float):
        """由桌宠主循环每帧调用，别自己再起 after 循环。"""
        if not self.active:
            return
        pet = self.pet
        try:
            if pet.mode in ("drag", "fall"):
                self.stop()
                return
            if self.win is None or not self.win.winfo_exists():
                self.stop()
                return
            now = self.stage_t0
            age = t - now
            if self.state == "spawn":
                self._tick_spawn(age)
            elif self.state == "wait":
                self._tick_wait(age)
            elif self.state == "transform":
                self._tick_transform(age)
            elif self.state == "fight":
                self._tick_fight(t, dt)
            elif self.state == "die":
                self._tick_die(age)
            else:  # done / leave
                if self.state == "leave":
                    # 没人理她：缩下去淡出，别硬消失
                    self.squash = max(0.45, 1.0 - age * 0.9)
                if age > 0.6:
                    self.stop()
                    return
            self._tick_fx(dt)
            self._draw(t)
        except tk.TclError:
            # 画布出错只当这一帧没画成，别把事件循环掐死
            return

    # ---------------- 各阶段 ---------------- #
    def _tick_spawn(self, age):
        k = min(1.0, age / SPAWN_T)
        self.squash = 0.6 + 0.4 * k
        if age >= SPAWN_T:
            self.squash = 1.0
            self._burst(6)
            self._set_state("wait")

    def _tick_wait(self, age):
        pet = self.pet
        w, h = pet._win_size()
        cx = pet.x + w / 2.0
        gap = abs(cx - self.x)
        near = gap < TRIGGER * pet.ui
        on_ground = pet.mode in ("idle", "walk", "run", "land", "attack", "pet") and pet.perch is None
        # 一个人在那儿发抖：小幅呼吸 + 左右轻晃，别像贴纸一样钉着
        self.squash = 1.0 + 0.012 * math.sin(age * 3.4)
        self.lean = 1.5 * math.sin(age * 1.7)
        if near and on_ground:
            pet.face_to(self.x)
            self._set_state("transform")
            return
        # 向导看见有人蹲在那儿，会自己走过去看 —— 走的过程里一进 TRIGGER 就变身，
        # 所以这里只管朝她走，不用自己判断停在哪
        if not near and not pet.takeover and on_ground:
            pet.walk_to(self.x - w / 2.0, min_gap=6.0)
        if age > WAIT_LIFE:
            self._set_state("leave")

    def _tick_transform(self, age):
        idx = min(LG_N - 1, int(age / TRANS_DT))
        self.squash = 1.0 + 0.10 * math.sin(min(1.0, age / (TRANS_DT * LG_N)) * math.pi)
        self.flash = max(0.0, 0.55 - age * 2.2)
        if age >= TRANS_DT * LG_N:
            self.flash = 0.0
            self.squash = 1.0
            self._burst(8)
            self.hp = HP
            self.fight = "chase"
            self.next_shot = time.perf_counter() + 0.6
            self._set_state("fight")

    # ---------------- 战斗 ---------------- #
    def _tick_fight(self, t, dt):
        pet = self.pet
        w, h = pet._win_size()
        cx = pet.x + w / 2.0
        dx = self.x - cx
        self.dir = 1 if dx > 0 else -1
        self.flash = max(0.0, self.flash - dt * 6.0)
        self.cool = max(0.0, self.cool - dt)

        # ---- 贴身追击（原版 Fighter AI：上限 2 px/tick，没有突进）----
        # 泰拉瑞亚的宁芙只会走过来撞人，接触伤害就是她的全部攻击方式；
        # 原来那套「蓄力 → 冲刺」是自创的，这里按原版去掉，只用走向前 + 接触判定。
        prev_x = self.x
        self.fight = "chase"
        self.lean = 0.0
        self.squash = 1.0
        speed = og.v(og.FIGHT_VMAX, pet.zoom)
        gap = abs(dx) - (w * 0.30 + 8 * pet.zoom)     # 还差多少才贴到身上
        if gap > 1.0:
            self.x -= math.copysign(min(speed * dt, gap), dx)
        # 撞到向导（接管时只计数不打断，向导的动作全归玩家）
        if self.cool <= 0 and abs(self.x - cx) < (w * 0.30 + 20 * pet.zoom):
            self.cool = HIT_COOL
            if not pet.takeover:
                pet.hit_by_slime(self.x - cx)
            self._burst(3)

        # ---- 走位：她贴到身前，就往另一侧散步挪半步（和打史莱姆一个路数）----
        # 向导散步 73px/s、宁芙 146px/s，逃不掉，但「边打边退」比站着挨撞像玩家。
        if (not pet.takeover and gap < w * 0.45 and t >= self.kite_cd
                and pet.mode not in ("drag", "fall", "eat")):
            away = -1.0 if self.x >= cx else 1.0
            # 出发点那边飘太远就往回走
            drift = pet.x - self.home_x
            if abs(drift) > w * 1.1 and abs(drift + away * w * 0.55) > abs(drift):
                away = -away
            if pet.walk_to(pet.x + away * w * 0.55):
                self.kite_cd = t + 1.1
            else:
                self.kite_cd = t + 0.5

        # 别穿到屏幕外
        pad = 30 * pet.ui
        self.x = max(self.vl + pad, min(self.x, self.vl + self.vw - pad))

        # 走路相位跟着位移走：一个循环迈过约 1.15 个身位，脚才不会打滑
        stride = max(8.0, NY_FW * self.k * 1.15)
        self.anim = (self.anim + abs(self.x - prev_x) / stride) % 1.0

        # ---- 向导还手：进射程就自动射一箭 ----
        # 接管状态下向导只听键盘鼠标的，这段自动行为必须整个跳过
        if pet.takeover:
            self.pending = None
        elif pet.mode in ("idle", "walk", "run", "attack") and t >= self.next_shot:
            # 射程和打史莱姆用同一个（battle 里 max(150, 史莱姆宽*3.4)）：以前是 240*ui≈300px，
            # 隔着两个多身位就开始放箭，和史莱姆那边的手感对不上
            if abs(dx) < max(150.0, w * 1.9):
                pet.face_to(self.x)
                pet.set_mode("attack", 0.52)
                self.pending = t + 0.17
                self.next_shot = t + SHOOT_GAP

        if self.pending is not None and t >= self.pending:
            self.pending = None
            self._shoot()

        # ---- 箭有没有打中 ----
        self._check_arrows()

    def _shoot(self):
        pet = self.pet
        hx, hy = pet.hand_pos()
        ty = self.ground - (56 - FOOT_PAD) * self.k * 0.55
        pet.battle.shoot_at(hx, hy, self.x, ty)

    def _check_arrows(self):
        """宁芙没有远程，但她得会挨箭：直接拿 battle 里在飞的那些箭判碰撞。"""
        arr = getattr(self.pet.battle, "arrows", None)
        if not arr:
            return
        top = self.ground - (NY_FH - FOOT_PAD) * self.k
        half = max(4.0, NY_FW * self.k * 0.30)
        keep = []
        hit = False
        for a in arr:
            if (abs(a["x"] - self.x) < half and top - 6 <= a["y"] <= self.ground):
                try:
                    self.pet.battle.canvas.delete(a["item"])
                except Exception:
                    pass
                hit = True
                continue
            keep.append(a)
        if keep != arr:
            self.pet.battle.arrows = keep
        if hit:
            self.hp -= 1
            self.flash = 1.0
            self._burst(3)
            if self.hp <= 0:
                self.fight = "die"
                self._set_state("die")

    def _tick_die(self, age):
        """按原版来：先白闪（受击那一下），然后人不倒、直接碎成肉块四散，地上留钱。

        泰拉瑞亚的怪物没有「压扁再倒地」这种动作，都是闪一下、尸体炸成 gore，
        所以我们不做 squash/lean，只用白闪 + 碎块。
        """
        self.flash = 1.0 if age < 0.10 else 0.0
        if age >= 0.10 and not getattr(self, "_gored", False):
            self._gored = True
            self.squash = 1.0
            self.lean = 0.0
            self._spawn_gore()
        if age > 0.45 and not getattr(self, "_dropped", False):
            self._dropped = True
            self._drop_coins()
        if age > 1.15:
            self._dropped = False
            # 这里不能再把 _gored 清掉：清了下一帧就会把整张立绘画回来
            self.pet.cheer()
            self._set_state("done")

    def _spawn_gore(self):
        """把她的立绘切成几块弹出去 —— 就是原版 NPC 死亡时那套 gore。

        直接拿当前帧的源图按网格切，只取不透明的块，这样碎片和她本人配色一致。
        """
        if self.canvas is None:
            return
        src = sheet(NY_PATH).crop((0, 0, NY_FW, NY_FH))
        if self.anim:
            idx = int(self.anim * NY_N) % NY_N
            src = sheet(NY_PATH).crop((0, idx * NY_FH, NY_FW, (idx + 1) * NY_FH))
        if self.dir < 0:
            src = src.transpose(Image.FLIP_LEFT_RIGHT)

        cols, rows = 4, 5
        cells = []
        cw, ch = NY_FW // cols, NY_FH // rows
        for r in range(rows):
            for c in range(cols):
                box = (c * cw, r * ch, (c + 1) * cw, (r + 1) * ch)
                piece = src.crop(box)
                if piece.getbbox() is None:
                    continue
                cells.append((box, piece))
        random.shuffle(cells)
        pick = cells[:max(6, min(len(cells), 10))]

        pet = self.pet
        cx = self.x
        top = self.ground - (NY_FH - FOOT_PAD) * self.k
        for i, (box, piece) in enumerate(pick):
            w = max(2, int(round(piece.width * self.k)))
            h = max(2, int(round(piece.height * self.k)))
            img = piece.resize((w, h), Image.NEAREST)
            photo = battle.photo_of(img, ("gore", box, self.k))
            # 碎片从原位置出发，向两侧上方炸开
            px = cx - NY_FW * self.k / 2 + (box[0] + cw / 2) * self.k
            py = top + (box[1] + ch / 2) * self.k
            item = self.canvas.create_image(px - self.vl, py - self.vt, image=photo)
            ang = random.uniform(0, math.tau)
            spd = random.uniform(240, 520) * pet.zoom
            self.fx.append({
                "item": item, "kind": "gore",
                "x": px - self.vl, "y": py - self.vt, "r": 0,
                "vx": math.cos(ang) * spd,
                "vy": math.sin(ang) * spd - 200 * pet.zoom,
                "life": random.uniform(0.7, 1.2),
            })
        # 血点：小方块，落地就停
        for _ in range(10):
            r = max(1, int(random.uniform(1.0, 2.4) * pet.ui))
            px = cx - self.vl + random.uniform(-8, 8) * pet.zoom
            py = top - self.vt + random.uniform(6, NY_FH * self.k * 0.8)
            item = self.canvas.create_rectangle(px - r, py - r, px + r, py + r,
                                                fill=random.choice(("#a3232b", "#7d1a20", "#c23a3f")),
                                                width=0)
            self.fx.append({"item": item, "kind": "blood",
                            "x": px, "y": py, "r": r,
                            "vx": random.uniform(-70, 70) * pet.zoom,
                            "vy": random.uniform(-90, -20) * pet.zoom,
                            "life": random.uniform(0.5, 1.0)})

    def _drop_coins(self):
        pet = self.pet
        for kind, lo, hi, chance in COIN_DROP:
            if chance < 1.0 and random.random() > chance:
                continue
            for _ in range(random.randint(lo, hi)):
                pet.drop_loot(self.x + random.uniform(-14, 14) * pet.ui, self.ground, kind)

    # ---------------- 绘制 ---------------- #
    def _draw(self, t):
        if self.state == "wait":
            idx = 0
            img = npc_frame(LG_PATH, LG_FW, LG_FH, idx, self.k,
                            flip=(self.dir < 0), squash=self.squash, flash=self.flash)
        elif self.state in ("spawn", "leave"):
            idx = 0
            img = npc_frame(LG_PATH, LG_FW, LG_FH, 0, self.k,
                            flip=(self.dir < 0), squash=self.squash, flash=0.0)
        elif self.state == "transform":
            idx = min(LG_N - 1, int((t - self.stage_t0) / TRANS_DT))
            img = npc_frame(LG_PATH, LG_FW, LG_FH, idx, self.k,
                            flip=(self.dir < 0), squash=self.squash, flash=self.flash)
        elif self.state == "fight":
            idx = int(self.anim * NY_N) % NY_N
            img = npc_frame(NY_PATH, NY_FW, NY_FH, idx, self.k,
                            flip=(self.dir < 0), squash=self.squash,
                            flash=self.flash, lean=self.lean)
        else:  # die / done
            idx = 0
            img = npc_frame(NY_PATH, NY_FW, NY_FH, 0, self.k,
                            flip=(self.dir < 0), squash=self.squash,
                            flash=self.flash, lean=self.lean)

        tag = (self.state, idx, img.size, self.dir, round(self.squash, 2),
               round(self.flash, 1), round(self.lean, 1))
        photo = battle.photo_of(img, ("nymph",) + tag)
        self.canvas.itemconfig(self.item, image=photo)
        self.canvas.coords(self.item, self.x - self.vl, self.ground - self.vt)
        # 碎了之后本体就没了，只剩飞出去的碎块；收场那一小段也别把立绘画回来
        hidden = getattr(self, "_gored", False) or self.state == "done"
        self.canvas.itemconfig(self.item, state=("hidden" if hidden else "normal"))

    # ---------------- 粒子（扬灰 / 变形烟尘） ---------------- #
    def _burst(self, n=6):
        pet = self.pet
        cols = ("#b9ad9c", "#9a8f80", "#cfc4b2")
        for _ in range(n):
            r = max(1, int(random.uniform(1.2, 2.8) * pet.ui))
            side = random.choice((-1, 1))
            x = self.x - self.vl + random.uniform(0, 12) * side
            y = self.ground - self.vt - random.uniform(2, 14) * pet.zoom
            item = self.canvas.create_rectangle(x - r, y - r, x + r, y + r,
                                                fill=random.choice(cols), width=0)
            self.fx.append({"item": item, "x": x, "y": y, "r": r,
                            "vx": side * random.uniform(20, 70) * pet.zoom,
                            "vy": -random.uniform(20, 80) * pet.zoom,
                            "life": random.uniform(0.30, 0.60)})

    def _tick_fx(self, dt):
        if not self.fx:
            return
        alive = []
        for p in self.fx:
            p["life"] -= dt
            if p["life"] <= 0:
                try:
                    self.canvas.delete(p["item"])
                except Exception:
                    pass
                continue
            p["vy"] += 320 * self.pet.zoom * dt if p.get("kind") != "gore" else 900 * self.pet.zoom * dt
            p["x"] += p["vx"] * dt
            p["y"] += p["vy"] * dt
            # 落到地面就弹一下再躺平，别一路穿到屏幕外
            gy = self.ground - self.vt
            if p["y"] > gy:
                p["y"] = gy
                p["vy"] *= -0.35
                p["vx"] *= 0.6
                if abs(p["vy"]) < 40 * self.pet.zoom:
                    p["vy"] = 0.0
                    p["vx"] = 0.0
            if p.get("kind") == "gore":
                # 碎块用图片，整体平移就够（画布不转，省得每帧重画）
                self.canvas.coords(p["item"], p["x"], p["y"])
            else:
                r = p["r"]
                self.canvas.coords(p["item"], p["x"] - r, p["y"] - r, p["x"] + r, p["y"] + r)
            alive.append(p)
        self.fx = alive
