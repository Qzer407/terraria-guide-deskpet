# -*- coding: utf-8 -*-
"""精灵视图：把原版精灵表按状态烘焙成一组 Tk 图片，每帧挑一张贴到画布上。

从 DeskPet 里搬出来的第三块。搬的理由很实际：帧表（CLIPS）、姿态函数、烘焙缓存
（clips 字典）是一套完整的机制，却和窗口、物理、寻找平台写在一起；而且
「张嘴帧只有 eat 能用」这条规则被写错过三次，得让它和帧表待在一起。

约定：
* 原版精灵朝左；朝右走时 `flip=True` 镜像整张图。
* 稳态零渲染：一个（动作, 配色, 缩放, 朝向）只烘焙一次，之后只是换 itemconfig 的图。
* 待机只用帧 0：帧 1 是迈步姿势，混进去会每 1.6 秒闪一下腿，像原地抽搐。
"""
from __future__ import annotations
from deskpet import timebase

import math
import time

from PIL import Image, ImageTk

import deskpet.art as pet_art
import deskpet.config as og
from deskpet.win32 import KEY_RGB


# --------------------------------------------------------------------------- #
# 姿态：原帧上叠的几何变换
# --------------------------------------------------------------------------- #
def pose_eat(i, n):
    """原版 useStyle==2（EatFood）17 tick：按 itemAnimation/17 分 4 档伸缩前后臂。

    Player.ItemCheck_ApplyUseStyle：num14=1-itemAnimation/itemAnimationMax，
    <=.25 Full(0) / <=.5 ThreeQuarters(1) / <=.75 Quarter(2) / 其余 None(3)。
    """
    total = max(1, int(n))
    item_anim = total - i
    frac = 1.0 - item_anim / float(total)
    row = 0 if frac <= 0.25 else (1 if frac <= 0.5 else (2 if frac <= 0.75 else 3))
    return dict(eat_row=row)


def pose_none(i, n):
    return {}


def pose_sleep(i, n):
    # 原版床内玩家：整身保持站立帧、由 PlayerSleepingHelper 旋转 ±90°并平移到
    # 床锚点，不上下呼吸缩放；眼皮由 PlayerEyeHelper.InBed 的 60/120 tick 驱动。
    return dict(lie=True)


def pose_curl(i, n):
    ph = 2 * math.pi * i / n
    return dict(curl=1.0, squash=0.88 + 0.035 * math.sin(2 * ph))


def pose_roll(i, n):
    return dict(roll=360.0 * i / n)


def pose_turn(i, n):
    k = i / max(1, n - 1)
    jump = math.sin(math.pi * k)
    return dict(squash=1.0 + 0.05 * jump, legs=3.2 * jump)


def pose_jump(i, n):
    # 腾空时人拉长一点，落地压缩交给 land
    return dict(squash=1.07, legs=0.0)


def pose_jump_top(i, n):
    # 顶点这一下收一收：抛物线到顶本来就几乎不移动，同一张拉伸的图停在那里
    # 看着就是「卡了一帧」；换个收腿的姿势，读起来就是「在最高点悬了一下」
    return dict(squash=0.97, legs=1.5)


def pose_jump_down(i, n):
    # 往下掉：稍微再拉长、腿收一点，和上升段区分开
    return dict(squash=1.05, legs=1.1, lean=1.2)


def pose_drag(i, n):
    ph = 2 * math.pi * i / n
    return dict(hold=True, legs=0.7 * abs(math.sin(ph)))


def pose_fall(i, n):
    # 越掉越拉长、脚往上收一点、身体轻微歪：一眼看得出是在空中掉，
    # 而不是一张站着的图被人往下搬
    k = i / max(1, n - 1)
    return dict(squash=1.0 + 0.16 * k, legs=1.2 * k, lean=3.5 * k)


def pose_land(i, n):
    k = i / max(1, n - 1)
    return dict(squash=0.84 + 0.16 * k)


def pose_transform(i, n):
    return dict(squash=1 + 0.13 * math.sin(math.pi * i / max(1, n - 1)))


def pose_hurt(i, n):
    """挨了一下：先往后一仰（lean_away 由 clip() 按朝向翻符号），再弹回来。

    之前受击是借 `land` 演的 —— 落地压一下，跟"挨打"没有半点关系，
    看着就像走路时自己蹲了一下。这里单独一条：仰 + 抬脚 + 压身，
    再配上击退位移（app.hit_by_mob），才认得出是被撞了。
    """
    k = 1.0 - i / max(1, n - 1)          # 1 → 0
    return dict(squash=1.0 - 0.14 * k, lean_away=12.0 * k, legs=1.4 * k)


# 原版吃苹果动画用 useStyle==2 + 原版 composite arm / 苹果 itemLocation，
# 不再需要「张嘴帧 19」的自创咀嚼序列；保留常量给结构测试检查其它动作禁用张嘴帧。

# 跳跃顶点判定：竖直速度掉到「顶点前后各 0.05 秒」这个带宽里就算到顶了。
# 带宽用重力算出来的，换大小（zoom 变了）也跟着缩放，不用手调。
JUMP_TOP_TIME = 0.10

# 精灵表里唯一一张「张嘴」的帧。只有吃苹果能用到它：别的动作（挥手、庆祝、
# 摸头）一旦停在这一帧，看着就是「嘴里在嚼、手上却没东西」，用户已经报过三次。
MOUTH_FRAME = 19

# mode: (帧序列, fps, 是否循环, pose 函数)
# 各动作 fps 为桌面观感节奏：原版角色动画按游戏帧播，未公开逐动作帧率；下列 fps
# 与对应场景节拍对齐（chop/mine 8fps↔SWING0.5、hurt 14fps↔0.34s），未照搬原版，待评估。
# 帧号对应原版精灵表：0-1 站立 / 2-13 行走 / 14-19 挥手 / 20-25 伸手
# 开机就要用到的动作：待机、走、跑、跳、落地、睡。其余按需现烘。
PREBAKE = ("idle", "walk", "run", "jump", "jump_top", "jump_down", "land", "sleep")

CLIPS = {
    "idle":  ([0], 1.0, True, pose_none),
    "walk":  (list(range(2, 14)), 12.0, True, pose_none),
    "run":   (list(range(2, 14)), 20.0, True, pose_none),
    "turn":  ([0] * 8, 13.0, False, pose_turn),
    "jump":  ([0], 8.0, True, pose_jump),
    # 跳跃分三段：上升 / 顶点 / 下落。顶点那一帧位移本来就不到半个像素，
    # 只靠位置动会看成卡住；三段姿势不一样，悬停那一下就说清了「是在最高点」
    "jump_top": ([0], 8.0, True, pose_jump_top),
    "jump_down": ([0], 8.0, True, pose_jump_down),
    "curl":  ([0, 1] * 4, 3.0, True, pose_curl),
    "roll":  ([0] * 12, 18.0, True, pose_roll),
    "sleep": ([0], 1.5, True, pose_sleep),
    "drag":  ([0, 1] * 4, 8.0, True, pose_drag),
    # 掉落用一条不循环的短序列：越掉越拉长，停在空中那段就一直保持拉长
    "fall":  ([0] * 6, 9.0, False, pose_fall),
    "pet":   ([14, 15, 16, 17, 18, 17], 9.0, False, pose_none),
    # 吃：原版苹果 DefaultToFood(22,22,26,18000)：useAnimation=useTime=17 tick，
    # 60fps 下 17 帧；useStyle==2 的 composite arm 4 档逐段收回（见 pose_eat），
    # 苹果位置/手臂旋转都在 art.render(eat_row=...) 里按原版公式画
    "eat":   ([0] * 17, 60.0, False, pose_eat),
    # 射箭：持弓定格在胸前(22)，举 0.52 秒等箭出去。
    # 只能用同一帧：弓的锚点按帧号查表，帧一变弓就跟着跳一格，看着像弓在抖。
    "attack": ([22], 1.0, False, pose_none),
    # 砍树：抬手(21) → 劈下(24) → 收势(22)，CHOP_FRAMES 四帧 @8fps，
    # 一轮 0.5 秒（与 tree.py SWING 对齐）；循环播，砍几下由 CHOPS 管
    "chop": (list(pet_art.CHOP_FRAMES), 8.0, True, pose_none),
    # 挖矿：同一套四帧手位，手上换铜镐（角度在 art.PICK_ANGLES）
    "mine": (list(pet_art.CHOP_FRAMES), 8.0, True, pose_none),
    # 钓鱼：握竿站在那儿等 —— 原版钓鱼时人也是不动的，动静全在浮标上。
    # 帧 22（手横伸到胸前）是唯一一帧手位稳、脸和站立帧一致的手臂姿势，
    # 换帧会让竿梢跳格，鱼线就跟着抖
    "fish": ([pet_art.ATTACK_FRAME], 1.0, True, pose_none),
    # 原版拾取没有独立人物动作（无 pickup CLIPS 条目），由 loot.py 逐 tick 抓取
    "land":  ([0] * 6, 20.0, False, pose_land),
    # 受击：5 帧仰倒再回正，0.34 秒（app.HURT_TIME 与之对齐）
    "hurt":  ([0] * 5, 14.0, False, pose_hurt),
    "transform": ([0] * 8, 16.0, False, pose_transform),
}

IDLE_POSE = dict(squash=1.0, lean=0.0, legs=0.0)
HOVER_POSE = dict(squash=1.02, lean=0.0, legs=0.0)


def to_photo(img: Image.Image) -> Image.Image:
    """把带透明通道的图压到透明色底上（Tk 不认 alpha，靠色键抠洞）。"""
    base = Image.new("RGBA", img.size, KEY_RGB + (255,))
    base.alpha_composite(img)
    return base.convert("RGB")


class SpriteView:
    """精灵帧的烘焙缓存 + 画布上那一张图。

    缓存键带上配色 / 缩放 / 朝向：换配色、改大小、转身各是一套图，互不串味。
    """

    def __init__(self, pet):
        self.pet = pet
        self.clips = {}         # key -> (frames, fps, loop) 或单张 PhotoImage
        self.item = None        # 画布上立绘那张 item
        self.photo = None       # 当前显示的那张（用来判断要不要 itemconfig）
        self.food_item = None   # 吃苹果时嘴边那个苹果

    # ---------------- 烘焙 ---------------- #
    def bake(self, frame_index, pose):
        pet = self.pet
        size = pet.art_size()
        if pose.get("lie"):
            # 睡觉是「床 + 人」合成一张图，不走 render() 的站立构图
            img = pet_art.render_lie(form=pet.form, size=size,
                                     breath=pose.get("breath", 0.0),
                                     closed=pose.get("closed", True),
                                     eye_frame=pose.get("eye_frame"))
        else:
            eye_helper = getattr(pet, "eye_helper", None)
            eye_frame = int(eye_helper.eye_frame_to_show) if eye_helper is not None else 0
            img = pet_art.render(form=pet.form, frame_index=frame_index,
                                 size=size, pad_x=pet.pad, pad_top=pet.pad_top,
                                 pad_bottom=pet.pad_bottom, eye_frame=eye_frame, **pose)
        return ImageTk.PhotoImage(to_photo(img))

    def clip(self, mode):
        """取（必要时先烘焙）某个动作的一组帧。"""
        pet = self.pet
        right = pet.dir > 0          # 原版精灵朝左，向右走时镜像
        key = ("clip", mode, pet.form, round(pet.zoom, 3), right, pet.pad,
               pet.pad_top, pet.pad_bottom)
        closed = True
        eye_frame = 0
        if mode != "sleep":
            eye_helper = getattr(pet, "eye_helper", None)
            if eye_helper is not None:
                eye_frame = int(eye_helper.eye_frame_to_show)
        key = key + ("眼皮%d" % eye_frame,)
        # 攻击姿势跟随快捷栏当前武器：木弓举弓、铜短剑空手挥刺（剑本身是
        # 原版弹幕 938）、雀杖挥杖。切换武器后不能复用另一把武器的烘焙帧。
        attack_weapon = ""
        if mode == "attack":
            inv = getattr(pet, "inventory", None)
            if inv is not None and hasattr(inv, "selected_item_id"):
                attack_weapon = inv.selected_item_id() or ""
            else:
                attack_weapon = "wooden_bow"
            key = key + ("武器%s" % attack_weapon,)
        if mode == "sleep":
            # 原版 PlayerEyeHelper.InBed：入睡 60 tick(1s) 半闭、120 tick(2s) 全闭。
            eye_helper = getattr(pet, "eye_helper", None)
            if eye_helper is not None and eye_helper.state == eye_helper.IN_BED:
                eye_frame = int(eye_helper.eye_frame_to_show)
            else:
                sleep_ticks = int((timebase.now() - pet.mode_t0) * 60.0)
                eye_frame = 0 if sleep_ticks < 60 else (1 if sleep_ticks < 120 else 2)
            closed = eye_frame == 2
            key = key[:-1] + ("眼皮%d" % eye_frame,)
        got = self.clips.get(key)
        if got is None:
            seq, fps, loop, poser = CLIPS[mode]
            frames = []
            for i, idx in enumerate(seq):
                pose = dict(flip=right)
                pose.update(poser(i, len(seq)))
                if mode == "sleep":
                    pose["closed"] = closed
                    pose["eye_frame"] = eye_frame
                if "lean_away" in pose:
                    # 「往后仰」是相对朝向说的：朝右时整帧已经镜像过，
                    # 屏幕上的角度得反过来，不然会往攻击者怀里倒
                    mag = pose.pop("lean_away")
                    pose["lean"] = -mag if right else mag
                if mode == "attack":
                    if attack_weapon in ("", "wooden_bow"):
                        pose["bow"] = True     # 抬手射箭时手上要有弓
                    elif attack_weapon == "finch_staff":
                        pose["staff"] = True   # 原版雀杖 useStyle=1：手持挥杖
                    # 铜短剑：原版 noUseGraphic=true，手上不画剑，剑是弹幕 938
                elif mode == "chop":
                    pose["axe"] = True     # 砍树时手上要有铜斧
                elif mode == "mine":
                    pose["pick"] = True    # 挖矿时手上要有铜镐
                elif mode == "fish":
                    pose["rod"] = True     # 钓鱼时手上要有钓竿
                frames.append(self.bake(idx, pose))
            got = (frames, fps, loop)
            self.clips[key] = got
        return got

    def single(self, name, pose):
        pet = self.pet
        eye_helper = getattr(pet, "eye_helper", None)
        eye_frame = int(eye_helper.eye_frame_to_show) if eye_helper is not None else 0
        key = (name, pet.form, round(pet.zoom, 3), pet.dir > 0, eye_frame)
        img = self.clips.get(key)
        if img is None:
            img = self.bake(0, dict(pose, flip=pet.dir > 0))
            self.clips[key] = img
        return img

    def clip_pos(self, t, mode=None):
        """当前动作播到第几个（列表下标）。**只在这里算，别的地方别重写公式。**"""
        pet = self.pet
        m = mode or (pet.mode if pet.mode in CLIPS else "idle")
        if m not in CLIPS:
            m = "idle"
        seq, fps, loop, _poser = CLIPS[m]
        idx = int((t - pet.mode_t0) * fps)
        return idx % len(seq) if loop else min(idx, len(seq) - 1)

    def frame_for(self, t):
        """当前应显示的帧。"""
        pet = self.pet
        m = pet.mode
        if m == "jump":
            # 按竖直速度挑姿势：上升伸长、顶点收腿、下落微拉长
            top_v = og.acc(og.GRAVITY, pet.zoom) * JUMP_TOP_TIME * 0.5
            if abs(pet.jv) < top_v:
                m = "jump_top"
            elif pet.jv < 0.0:
                m = "jump_down"
        if m not in CLIPS:
            m = "idle"
        # 悬停要持续一小会儿才算，否则窗口自己移动时鼠标在边缘反复进出，
        # 帧会在 hover 和 idle 之间来回跳，看着像抽搐
        if (pet.hover and m == "idle" and not pet.dragging
                and timebase.now() - pet.hover_since > 0.15):
            return self.single("hover", HOVER_POSE)
        frames, fps, loop = self.clip(m)
        return frames[self.clip_pos(t, m)]

    def prebake(self, modes=None):
        """空闲时把开机就会用到的动画帧烘焙好，避免切换状态时卡一下。

        以前是把 CLIPS 里全部动作烘一遍（114 帧、约 4 MB、铺满启动头 1.4 秒）。
        实测其中 pet / eat / roll / transform 这些要等你点菜单才用得上，没必要
        开机就占内存，改成只烘常驻的这几个，其余第一次用到时现烘（一次性
        ~10~20 ms，之后就进缓存）。
        """
        pet = self.pet
        modes = list(modes if modes is not None else PREBAKE)
        if not modes:
            return
        self.clip(modes[0])
        pet.root.after(120, lambda: self.prebake(modes[1:]))

    # ---------------- 贴到画布 ---------------- #
    def draw(self, t):
        """每帧一次：把该显示的那张立绘贴上去，并把它上面的东西重新提上一层。

        立绘是后建的会盖住先建的苹果 / 手里那件，所以换图之后要再 tag_raise 一次。
        """
        pet = self.pet
        w, h = pet._win_size()[0], pet._win_h()
        photo = self.frame_for(t)
        if self.item is None:
            self.item = pet.canvas.create_image(w / 2, h, image=photo, anchor="s")
            # 死亡期间：立绘整件藏起来（墓碑立在原地，人不在场上）
            if not getattr(pet, "alive", True):
                pet.canvas.itemconfig(self.item, state="hidden")
            self._raise_overlays()
        if photo is not self.photo:
            pet.canvas.itemconfig(self.item, image=photo)
            pet.canvas.coords(self.item, w / 2, h)
            self.photo = photo
            self._raise_overlays()

    def _raise_overlays(self):
        pet = self.pet
        if self.food_item:
            pet.canvas.tag_raise(self.food_item)

