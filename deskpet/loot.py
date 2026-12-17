# -*- coding: utf-8 -*-
"""掉落物与拾取：地上一件东西怎么掉、怎么浮、怎么被吸进手里、到手以后怎么结算。

从 DeskPet 里搬出来的。搬的原因不是"想分层"，是这块状态太多又都带时间戳
（born / in_flight / stage / release），以前和移动、平台、菜单挤在一个类里，
一改拾取就得在两千行里翻。

三条铁律（都是被用户骂出来的，别改）：

1. **先吸到手边，再抬手**。掉落物在战斗层地面上，离手两三百像素；
   抬手和吸附同时进行，看上去就是"空手举到嘴边"。
2. **东西画在主画布上，不靠它自己那个小窗口**。两个 topmost 窗口谁被激活谁在上，
   点一下桌宠硬币就被压在拳头底下。画布上 tag_raise 才能保证永远在立绘之上。
3. **一次只捡一件**。同时吸三枚金币会出现"举一次手收三件"，动作和东西对不上。
"""
from __future__ import annotations
from deskpet import timebase

import math
import time
import tkinter as tk

from PIL import Image, ImageTk

import deskpet.art as pet_art
import deskpet.config as og
import deskpet.scaling as scaling
from deskpet import visibility as visibility_mod
from deskpet import sfx
from deskpet import win32
from deskpet.win32 import KEY, make_click_through, virtual_screen


# 掉落物：最多留几件、多久没人捡就消失。
# 原版对照：一般掉落物不按时间消失（世界在线且未超 400 件就一直在，退出世界才消）；
# 拾取牵引默认玩家为中心 5.25×5.25 格矩形（每向 2.625 格≈42px，直径≈84px）。
# 钱币：官方 wiki 未将其列为定时消失例外；二手玩家来源称会在 2/12/15 分钟后消失，
# 数值彼此冲突、未证实。桌宠窗口空间有限，用 120s + LOOT_MAX=6 做清理取舍，非原版时间值。
LOOT_MAX = 6
LOOT_LIFE = 120.0

# 走到多近才开始吸：按「身位」算，0.55 个身位差不多是手能够到的距离。
# 原版拾取牵引范围是玩家为中心 5.25×5.25 格矩形（约 84 游戏像素）；桌宠按身位比例近似。
# 以前是固定 150*ui（芝麻档约 187px = 2.4 个身位），人物还隔着老远东西就飞起来了，
# 看着像「人没走到、东西自己先飘过来」，飞行动画和走路动作对不上。
PICKUP_REACH = 0.55
# 东西掉在地上先搁这么久再伸手，别一落地就扑
PICKUP_ARM = 0.12
# 第一段「吸」的时长：东西从地上飞到**手边**（人还没抬手）。
# 这段不能省 —— 掉落物在战斗层地面上，跟手差好几百像素，
# 要是抬手的同时东西还在半路，就会出现「空手举到嘴边」的样子。
PICKUP_FLY = 0.22
# 捡东西的动作：腰侧(24) 伸手 → 抬(23) → 抓(22)，就这三帧。
# 后面的 19/0 是「把手放下」，手位会突然横移 15px（身前 → 身侧），
# 东西跟着手走会一格一格地瞬移，所以不收进动作里 —— 抓到手就定格，
# 最后一起回 idle，看着是「拿起来收进兜了」。
PICKUP_CLIP = (24, 23, 22)
PICKUP_FPS = 9.0
# 第几帧算「手到位、东西进手」。吸附的飞行时长**由它推出来**，
# 这样「东西到手」和「手抬到那一格」永远是同一帧 —— 不再各算各的时间。
PICKUP_GRAB = 2
# 到手之后手举着东西定格多久，然后才消失回 idle
PICKUP_TAKE = 0.10


# 每件掉落物的「原版长边」（游戏像素），从贴图本身量，不再手写一张表。
# 手写表漏过一件：墓碑（26x30）没登记，落到默认 12 —— 于是苹果（长边 26）
# 画得比墓碑（12）大一倍多，看着「苹果很大、墓碑很小」。
# 现在一律按贴图真实长边 1:1 换算：苹果 26、墓碑 30、鲈鱼 34、铜币 12。
_ICON_EDGE: dict[str, float] = {}


def icon_edge(kind: str) -> float:
    """掉落物图标的长边（游戏像素）。第一次用时量一次，之后走缓存。"""
    got = _ICON_EDGE.get(kind)
    if got is not None:
        return got
    path = pet_art.LOOT_PATHS.get(kind)
    edge = 12.0
    if path:
        try:
            with Image.open(path) as im:
                edge = float(max(im.size))
        except Exception:
            edge = 12.0
    _ICON_EDGE[kind] = edge
    return edge


class LootDot:
    """桌面上一件掉落物。窗口只有图标那么大，用透明色键抠掉底色。"""

    def __init__(self, root, kind, x, y, size, photo, visibility_api=None):
        self.kind = kind
        self.size = size
        self.photo = photo          # 必须留引用，不然 PhotoImage 会被回收
        self.x = float(x)
        self.y = float(y)
        self.base_y = float(y)
        self.born = timebase.now()
        self.in_flight = False      # 正被吸向手里：位置交给 tick_pickups，别在 tick_bob 里抖
        self._vis = visibility_api
        self.win = tk.Toplevel(root)
        self.win.overrideredirect(True)
        self.win.attributes(
            "-topmost",
            bool(self._vis.topmost) if self._vis is not None else True)
        self.win.config(bg=KEY)
        try:
            self.win.wm_attributes("-transparentcolor", KEY)
        except Exception:
            pass
        cv = tk.Canvas(self.win, width=size, height=size, bg=KEY,
                       highlightthickness=0, bd=0)
        cv.pack()
        self.canvas = cv
        self.item = cv.create_image(size / 2, size / 2, image=photo)
        self.win.geometry(f"{size}x{size}+{int(self.x)}+{int(self.y)}")
        self.win.update_idletasks()
        try:
            make_click_through(self.win.winfo_id())
        except Exception:
            pass
        if self._vis is not None:
            self._vis.register_window(self.win)

    def resize(self, size, photo, x=None, y=None, base_y=None):
        """换档后按新世界系数重烘图标，保留画面中心与地面线。"""
        self.size = int(size)
        self.photo = photo
        if x is not None:
            self.x = float(x)
        if y is not None:
            self.y = float(y)
        if base_y is not None:
            self.base_y = float(base_y)
        try:
            self.canvas.config(width=self.size, height=self.size)
            if self.item is not None:
                self.canvas.itemconfig(self.item, image=photo)
                self.canvas.coords(self.item, self.size / 2.0, self.size / 2.0)
            else:
                self.item = self.canvas.create_image(
                    self.size / 2.0, self.size / 2.0, image=photo)
        except Exception:
            pass
        self.move_to(self.x, self.y)

    def move_to(self, x, y):
        self.x, self.y = float(x), float(y)
        self.win.geometry(f"{self.size}x{self.size}+{int(self.x)}+{int(self.y)}")

    def destroy(self):
        if self._vis is not None:
            self._vis.unregister_window(self.win)
        try:
            self.win.destroy()
        except Exception:
            pass


class LootSystem:
    """挂在 DeskPet 上的掉落物账本 + 拾取动画。

    所有状态都在这里；DeskPet 只保留几个只读门面（`loot` / `_hand_item` 那些），
    因为测试和诊断脚本一直在用那些名字。
    """

    def __init__(self, pet):
        self.pet = pet
        self.dots = []
        self.flying = []            # 正在被吸向手里的（吸附飞行）
        self.target = None          # 正走过去要捡的那件
        self.next_at = 0.0          # 下次允许「出发去捡」的时间
        self.tick_t = 0.0
        self.hand_item = None       # 画在主画布上的那件（到手以后）
        self.hand_photo = None
        self._vis = visibility_mod.of(pet)
        scaling.of(pet).register(self)
        # 掉落物种类 → 到手之后的结算。加新掉落物：这里加一行 + pet_art.loot_image 加图标，
        # 吸附动画是共用的，不用动
        self.take = {
            "coin": self.take_coin,
            "coin_silver": self.take_silver,
            "coin_gold": self.take_gold,
            "apple": self.take_apple,
            "fish": self.take_fish,
            "crate": self.take_crate,
            "stone": self.take_stone,
            "copper_ore": self.take_ore,
        }
        # 11 种墓碑物品（WorldGen style 85：Item 321 / 1173~1177 / 3229~3233）
        for _k in pet_art.LOOT_PATHS:
            if _k == "tombstone" or _k.startswith("tombstone_"):
                self.take[_k] = self.take_tombstone

    # ---------------- 掉在地上 ---------------- #
    def drop(self, sx, sy, kind="coin"):
        """在 (sx, sy) 掉一件原版掉落物，等向导自己走过去捡。

        kind 就是 pet_art.LOOT_PATHS 里的键：coin / coin_silver / coin_gold。
        新种类要同时补 pet_art.LOOT_PATHS 的图标和 self.take 的结算。
        """
        pet = self.pet
        if kind not in pet_art.LOOT_PATHS:
            kind = "coin"
        # 尺寸 = 原版贴图长边 × k，1:1 不额外缩放（和各物品在游戏里的掉落大小一致）。
        # 6 是**桌面像素**的兜底下限，只在极端小的窗口里防 0 像素。
        size = int(max(6.0, icon_edge(kind) * pet.k))
        photo = ImageTk.PhotoImage(pet_art.loot_image(kind, size))
        vl, vt, vr, vb = virtual_screen()
        x = max(vl + 6, min(sx - size / 2, vr - size - 6))
        # 掉在「怪脚下那条线」上：人在窗口 / 任务栏上打怪时，钱别掉回屏幕底部
        y = (sy if sy else pet.stand_feet()) - size
        dot = LootDot(pet.root, kind, x, y, size, photo,
                      visibility_api=self._vis)
        self.dots.append(dot)
        # 掉太多就收走最早那件，别把桌面铺满
        while len(self.dots) > LOOT_MAX:
            old = self.dots.pop(0)
            old.destroy()
        self.next_at = min(self.next_at, timebase.now() + 0.8)
        return dot

    def on_scale(self, scale):
        """大小档位变化：地上的掉落物、手里的苹果/战利品一起按新 k 重建。"""
        pet = self.pet
        if not self.dots and not self.flying:
            return
        vl, _vt, vr, _vb = virtual_screen()
        flying = {id(f["dot"]): f for f in self.flying}
        for dot in list(self.dots):
            if not hasattr(dot, "size"):
                continue
            new_size = int(max(6.0, icon_edge(dot.kind) * pet.k))
            if new_size == dot.size:
                continue
            old_size = dot.size
            f = flying.get(id(dot))
            if f is not None:
                # 正在飞向手心：保留当前画面中心，别让它瞬移
                cx = dot.x + old_size / 2.0
                cy = dot.y + old_size / 2.0
                new_x = cx - new_size / 2.0
                new_y = cy - new_size / 2.0
                new_base = cy + new_size / 2.0 - new_size
            else:
                # 地上的：保留底边（落地线）和水平中心
                cx = dot.x + old_size / 2.0
                bottom = dot.base_y + old_size
                new_x = max(vl + 6, min(cx - new_size / 2.0, vr - new_size - 6))
                new_base = bottom - new_size
                new_y = new_base
            photo = ImageTk.PhotoImage(pet_art.loot_image(dot.kind, new_size))
            dot.resize(new_size, photo, x=new_x, y=new_y, base_y=new_base)
        for f in list(self.flying):
            dot = f.get("dot")
            if dot is None or dot not in self.dots:
                continue
            if f.get("stage", 1) == 1:
                try:
                    hx0, hy0 = pet._hand_at(PICKUP_CLIP[0], dot.size, dot.size)
                    f["reach"] = (pet.x + hx0 - dot.size / 2.0,
                                  pet.y + hy0 - dot.size / 2.0)
                except Exception:
                    pass
            else:
                self.hold_in_hand(dot)

    def tick_bob(self, t):
        """掉落物的呼吸式上下浮动，超时没捡就消失。"""
        # 「正要去捡的那件」已经不在场上了（超时 / 被清掉 / 手动销毁）就立刻放下：
        # 这个标记还留着的话，跟随鼠标会一直给它让路，人站着不动。
        if self.target is not None and self.target not in self.dots:
            self.target = None
        if not self.dots:
            return
        if t - self.tick_t < 0.1:
            return
        self.tick_t = t
        alive = []
        for dot in self.dots:
            if dot.in_flight:
                # 飞行中的位置由 tick_pickups 算，这里别再用浮动去抢
                alive.append(dot)
                continue
            if timebase.now() - dot.born > LOOT_LIFE:
                dot.destroy()
                if dot is self.target:
                    self.target = None
                continue
            bob = abs(math.sin(t * 2.6 + dot.x * 0.02)) * scaling.of(self.pet).pxf(3.0)
            dot.move_to(dot.x, dot.base_y - bob)
            alive.append(dot)
        self.dots = alive

    # ---------------- 吸与抓 ---------------- #
    def start_pickup(self, dot):
        """伸手把地上的东西抓到手里。

        分两段，顺序不能反：
          ① 先「吸」：人站着不动，东西从地上飞到**手边**（PICKUP_FLY）；
             掉落物在战斗层地面上，跟手差两三百像素，要是抬手的同时
             东西还在半路，看上去就是「空着手举到嘴边」。
          ② 东西到手边了，**才**抬手（24→23→22），东西跟着手上到抓取帧；
             到手的时刻和手抬到位是同一帧。
          ③ 到手后每帧按当前帧的手心重算位置，定格 PICKUP_TAKE 再收进兜。
        """
        pet = self.pet
        if getattr(dot, "in_flight", False) or dot not in self.dots:
            return
        if self.flying:                           # 上一件还没收完，排在后面
            return
        if pet.mode == "pickup":                  # 动作已经在放了，别叠第二次
            return
        if timebase.now() - getattr(dot, "born", 0.0) < PICKUP_ARM:
            return                                # 刚落地，先让它停稳
        dot.in_flight = True
        # 飞过来的路上先把它提到最上层：主窗口和掉落物窗口都是 topmost，
        # 谁后激活谁在上面，点一下桌宠硬币就被压在身下
        try:
            dot.win.lift()
        except Exception:
            pass
        if dot is self.target:
            self.target = None
        # 站住再吸：走动时手在摆，东西没法对准，先回 idle 定住
        if pet.mode in ("walk", "run"):
            pet.set_mode("idle")
        # 第一段终点：起手帧(24，腰侧)那只手边；第二段才跟手到 22
        hx0, hy0 = pet._hand_at(PICKUP_CLIP[0], dot.size, dot.size)
        self.flying.append({
            "dot": dot, "x0": dot.x, "y0": dot.y,
            "t0": timebase.now(), "fly": PICKUP_FLY,
            "reach": (pet.x + hx0 - dot.size / 2,      # 掉落物窗口左上角
                      pet.y + hy0 - dot.size / 2),
            "stage": 1, "release": None,
        })

    def hold_in_hand(self, dot):
        """到手之后：每帧把东西摆到「当前这一帧」的手心上，跟着手动。

        这里改成画在**主画布**上（和吃苹果那个一样），不再移动掉落物那个小窗口。
        原因是两个窗口都是 topmost：点一下桌宠、拖一下它，主窗口就跑到小窗口上面，
        硬币立刻变成「压在手下」。画在画布上再 tag_raise 到立绘之上，
        不管谁被激活，它在手里永远是最上面那层。
        """
        pet = self.pet
        t = timebase.now()
        seq = pet.CLIPS["pickup"][0]
        frame = seq[pet._clip_pos(t, "pickup")] if pet.mode == "pickup" else seq[-1]
        hx, hy = pet._hand_at(frame, dot.size, dot.size)
        if self.hand_item is None:
            try:
                dot.win.withdraw()          # 小窗口收起来，改由画布上的这一件顶班
            except Exception:
                pass
            self.hand_photo = dot.photo
            self.hand_item = pet.canvas.create_image(
                hx, hy, image=self.hand_photo, anchor="center")
        else:
            pet.canvas.itemconfig(self.hand_item, image=dot.photo)
            self.hand_photo = dot.photo
            pet.canvas.coords(self.hand_item, hx, hy)
        pet.canvas.tag_raise(self.hand_item)

    def drop_hand_item(self):
        """手里那件收掉（进了兜 / 被打断 / 到点定格结束）。"""
        if self.hand_item is not None:
            try:
                self.pet.canvas.delete(self.hand_item)
            except Exception:
                pass
            self.hand_item = None
        self.hand_photo = None

    def tick_pickups(self, t):
        """① 吸到手边 → ② 抬手抓（东西跟手） → ③ 定格收掉。"""
        if not self.flying:
            return
        pet = self.pet
        clip_len = len(PICKUP_CLIP) / PICKUP_FPS
        keep = []
        for f in self.flying:
            dot = f["dot"]
            if dot not in self.dots:      # 飞行途中被清掉了（超时 / 被顶掉）就别再动它
                self.drop_hand_item()
                continue
            if f["stage"] == 1:
                k = (t - f["t0"]) / f["fly"]
                if k < 1.0:
                    e = 1.0 - (1.0 - k) ** 2      # 先快后慢，贴到手边时慢下来
                    dot.move_to(f["x0"] + (f["reach"][0] - f["x0"]) * e,
                                f["y0"] + (f["reach"][1] - f["y0"]) * e)
                    # 飞过来的这一段还在独立小窗口里（它可能在主窗口外面），
                    # 每帧提一次，免得被激活过的主窗口压到身下
                    try:
                        dot.win.lift()
                    except Exception:
                        pass
                    keep.append(f)
                    continue
                # 东西已经到手边：现在才抬手，物品跟手一起升到抓取帧
                f["stage"] = 2
                f["release"] = t + clip_len + PICKUP_TAKE
                pet.set_mode("pickup", clip_len + PICKUP_TAKE)
            self.hold_in_hand(dot)
            if t >= f["release"]:
                self.finish(dot)
            else:
                keep.append(f)
        self.flying = keep

    def finish(self, dot):
        """到手了：收掉图标，按种类结算。"""
        sfx.play("pickup")
        self.drop_hand_item()
        if dot in self.dots:
            self.dots.remove(dot)
        dot.destroy()
        if dot is self.target:
            self.target = None
        self.collect(dot)

    def collect(self, dot):
        take = self.take.get(dot.kind)
        if take:
            take(dot)

    def abort(self):
        """玩家按方向键要走：手上的东西直接进兜，别拿动作把人钉在原地。"""
        for f in list(self.flying):
            self.finish(f["dot"])
        self.flying = []
        if self.pet.mode == "pickup":
            self.pet.set_mode("idle")

    # ---------------- 结算 ---------------- #
    def take_coin(self, dot):
        pet = self.pet
        # 原版铜币是最小货币单位；桌宠把三种钱币折成单一整数 coins 记账。
        pet.coins += 1
        pet.mood = min(100.0, pet.mood + 0.8)

    def take_silver(self, dot):
        pet = self.pet
        # 原版 1 银 = 100 铜（自动进位兑换，堆叠上限 100）；桌宠简化按 1:10 折成 coins，
        # 非原版兑换比率，待分级钱币闭环拍板后再改。
        pet.coins += 10
        pet.mood = min(100.0, pet.mood + 2.0)

    def take_gold(self, dot):
        pet = self.pet
        # 原版 1 金 = 100 银 = 10000 铜；桌宠简化按 1:100 折成 coins，待拍板。
        pet.coins += 100
        pet.mood = min(100.0, pet.mood + 4.0)

    def take_apple(self, dot):
        """砍树掉下来的苹果：进苹果仓，喂它的时候吃一个。"""
        pet = self.pet
        pet.apples += 1
        pet.mood = min(100.0, pet.mood + 1.2)
        pet.hunger = min(100.0, pet.hunger + 4.0)

    def take_fish(self, dot):
        """钓上来的鲈鱼：进鱼仓（和苹果一样是个存货计数，不做菜谱）。"""
        pet = self.pet
        pet.fish += 1
        pet.mood = min(100.0, pet.mood + 1.6)
        pet.hunger = min(100.0, pet.hunger + 3.0)

    def take_crate(self, dot):
        """木匣：原版是开出来一堆杂货，桌面上简化成「一枚银币 + 一点心情」。"""
        pet = self.pet
        pet.crates += 1
        pet.coins += 10
        pet.mood = min(100.0, pet.mood + 3.0)

    def take_stone(self, dot):
        pet = self.pet
        pet.stones += 1

    def take_tombstone(self, dot):
        """挖掉的墓碑掉对应样式的墓碑物品（WorldGen 掉物表 style 0~10）。"""
        pet = self.pet
        pet.tombstones = int(getattr(pet, "tombstones", 0)) + 1

    def take_ore(self, dot):
        """铜矿：原版是拿去熔成铜锭的原料，这里先记账。"""
        pet = self.pet
        pet.ores += 1
        pet.mood = min(100.0, pet.mood + 0.6)

    # ---------------- 去哪捡 ---------------- #
    def in_grab_box(self, dot) -> bool:
        """原版 Player.GrabItems 判定：玩家 hitbox 扩 itemGrabRange 后与物品 hitbox 相交。

        [代码] Player.cs：defaultItemGrabRange = 42 游戏像素，玩家 hitbox 20×42；
        扩展后的判定区域随世界缩放 k 一起换算，不再用桌面 UI 系数 ui。
        这是「能不能伸手拿到」，不是「在不在同一层地上」。
        """
        pet = self.pet
        w, _h = pet._win_size()
        k = pet.k
        cx = pet.x + w / 2.0
        feet = pet.stand_feet()
        r = og.ITEM_GRAB_RANGE * k
        pw = og.PLAYER_HITBOX_W * k
        ph = og.PLAYER_HITBOX_H * k
        left = cx - pw / 2.0 - r
        right = cx + pw / 2.0 + r
        top = feet - ph - r
        bottom = feet + r
        dx, dy, ds = dot.x, dot.base_y, dot.size
        return (dx + ds >= left and dx <= right
                and dy + ds >= top and dy <= bottom)

    def same_level(self, dot, tol=None) -> bool:
        """这件掉落物是不是掉在「我脚下这条线」上（决定要不要走过去捡）。

        同一层才能过去；能不能伸手拿由 `in_grab_box`（原版拾取框）判断。
        """
        limit = 40.0 if tol is None else float(tol)
        return abs((dot.base_y + dot.size) - self.pet.stand_feet()) <= limit * self.pet.k

    def nearest(self):
        pet = self.pet
        w, _h = pet._win_size()
        cx = pet.x + w / 2
        best, bestd = None, 1e9
        for dot in self.dots:
            if dot.in_flight or not self.same_level(dot):
                continue
            d = abs(dot.x + dot.size / 2 - cx)
            if d < bestd:
                best, bestd = dot, d
        return best, bestd

    def in_reach(self) -> bool:
        """脚边是不是就有一件已经落进原版拾取框的（还没起飞的）。

        给优先级阶梯用：走到硬币跟前那一帧 `target` 刚好被清掉，要是跟随
        这时抢进来，人会先朝鼠标跑半步再折回来捡 —— 看着就是「钱都不要了」。
        """
        for dot in self.dots:
            if dot.in_flight:
                continue
            if self.in_grab_box(dot):
                return True
        return False

    def check_pickup(self):
        """落进原版拾取框（hitbox + 42 游戏像素）才伸手，且一次只捡最近的一件。

        以前是把范围内所有东西同时启动吸附：掉三个金币会一起飞，
        一次抬手收三件，动作和物品对不上。现在串行 —— 捡完一件
        才轮到下一件，每件都有自己的伸手动作。
        """
        pet = self.pet
        w, _h = pet._win_size()
        cx = pet.x + w / 2
        best, bestd = None, 1e9
        for dot in self.dots:
            if dot.in_flight or not self.in_grab_box(dot):
                continue
            d = abs(dot.x + dot.size / 2 - cx)
            if d < bestd:
                best, bestd = dot, d
        if best is not None:
            self.start_pickup(best)

    def go(self):
        """挑最近的一件掉落物走过去；走不到（贴边）就隔几秒再试。"""
        pet = self.pet
        if timebase.now() < self.next_at:
            return
        dot, _dist = self.nearest()
        if dot is None:
            return
        w, _h = pet._win_size()
        vl, vt, vr, vb = virtual_screen()
        tx = max(vl + 6, min(dot.x + dot.size / 2 - w / 2, vr - w - 6))
        # 站在窗口 / 任务栏上时只在平台范围内挪：为了一枚硬币走出边缘会直接掉下去
        if pet.perch is not None:
            rect = win32.window_rect(pet.perch["hwnd"])
            if rect is not None:
                tx = max(rect[0] + 2, min(tx, rect[2] - w - 2))
        if abs(tx - pet.x) < 4:
            self.start_pickup(dot)
            return
        self.target = dot
        pet.target_x = tx
        pet.dir = 1 if tx > pet.x else -1
        pet.set_mode("run" if abs(tx - pet.x) > og.dist(220.0, pet.zoom) else "walk")
        self.next_at = timebase.now() + 3.0



