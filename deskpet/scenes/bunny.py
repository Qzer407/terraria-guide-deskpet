# -*- coding: utf-8 -*-
"""兔子：桌面上溜达的原版小动物（Bunny）。

它不打架、不掉东西，就是「活的背景」：在地上跳着走，人一靠近就跑开，
待够了就跳出屏幕。原版素材 30x28 一帧、横排 7 帧的跑跳循环，
按 1:1 像素尺子贴（和角色、史莱姆同一把尺子）。

窗口只有兔子那么大，每一跳直接搬窗口 —— 和掉落物、树是同一套做法，
比开一块大画布省事，也不用管透明区域的命中。
"""
from __future__ import annotations

import math
import random
import time
import tkinter as tk

from PIL import Image, ImageTk

import deskpet.paths as paths
from deskpet.win32 import KEY, make_click_through, place_below, virtual_screen

SRC_W, SRC_H = 30, 28      # 原版 Bunny 一帧
N_FRAMES = 7               # 跑跳循环
HOP_TIME = 0.42            # 一跳的滞空时间（原版跳跃感偏轻）
HOP_DIST = 22.0            # 一跳走多远（游戏像素）
HOP_PEAK = 9.0             # 跳多高（游戏像素）
REST = (0.35, 1.1)         # 落地后歇多久
FLEE_REACH = 96.0          # 人离这么近就逃（游戏像素）
LIFE = (22.0, 40.0)        # 待多久自己走掉（秒）
FLEE_LIFE = (6.0, 10.0)    # 被赶来赶去时缩到这么长，别赖着不走

_FRAMES: dict[int, list] = {}


def frames(w: int, h: int) -> list[Image.Image]:
    """把 7 帧缩到窗口大小（最近邻，保持像素块）。"""
    key = (w, h)
    got = _FRAMES.get(key)
    if got is not None:
        return got
    sheet = Image.open(paths.BUNNY_SHEET).convert("RGBA")
    out = []
    for i in range(N_FRAMES):
        f = sheet.crop((i * SRC_W, 0, (i + 1) * SRC_W, SRC_H))
        out.append(f.resize((w, h), Image.NEAREST))
    _FRAMES[key] = out
    return out


class Bunny:
    """对外只暴露 active / start / stop / tick。"""

    def __init__(self, pet):
        self.pet = pet
        self.active = False
        self.win = None
        self.canvas = None
        self.item = None
        self.photo = None
        self.photos = []
        self.w = 0
        self.h = 0
        self.x = 0.0            # 窗口左上角
        self.y = 0.0
        self.dir = 1
        self.phase = "rest"     # rest / hop
        self.t_next = 0.0       # 下一次起跳的时刻
        self.hop_t0 = 0.0
        self.hop_from = 0.0
        self.hop_to = 0.0
        self.deadline = 0.0
        self.leaving = False

    # ---------------- 上场 / 收场 ---------------- #
    def start(self) -> bool:
        pet = self.pet
        if self.active:
            return False
        if pet.mode in ("drag", "fall"):
            return False
        k = pet.k
        self.w = max(10, int(round(SRC_W * k)))
        self.h = max(10, int(round(SRC_H * k)))
        self.photos = [ImageTk.PhotoImage(pet._to_photo(f))
                       for f in frames(self.w, self.h)]
        self.photos_flip = [ImageTk.PhotoImage(pet._to_photo(f))
                            for f in flipped_frames(self.w, self.h)]
        vl, _vt, vr, _vb = virtual_screen()
        cx = pet.x + pet._win_size()[0] * 0.5
        side = random.choice((-1, 1))
        # 从屏幕一侧进场：离人 120~260 像素，别一出现就贴脸
        sx = cx + side * random.uniform(120, 260) * k
        self.x = max(vl + 6, min(sx, vr - self.w - 6))
        self.y = pet.stand_feet() - self.h
        self.dir = 1 if cx > self.x else -1        # 先朝人这边
        self.phase = "rest"
        now = time.perf_counter()      # 主循环传进来的 t 就是这个钟
        self.t_next = now + random.uniform(0.2, 0.6)
        self.deadline = now + random.uniform(*LIFE)
        self.leaving = False
        self._open()
        self.active = True
        self._pos = None
        self._place()
        return True

    def stop(self):
        self._close()
        self.active = False
        self.phase = "rest"

    def _open(self):
        pet = self.pet
        self.win = tk.Toplevel(pet.root)
        self.win.overrideredirect(True)
        # 兔子跟人同进退：人没勾「总在最前」时兔子也别置顶。否则会出现
        # 「任务栏把向导盖住了、兔子还在任务栏上面跳」——看着就像人没了。
        self.win.attributes("-topmost", bool(int(pet.root.attributes("-topmost") or 0)))
        self.win.config(bg=KEY)
        try:
            self.win.wm_attributes("-transparentcolor", KEY)
        except Exception:
            pass
        self.canvas = tk.Canvas(self.win, width=self.w, height=self.h, bg=KEY,
                                highlightthickness=0, bd=0)
        self.canvas.pack()
        self.item = self.canvas.create_image(0, 0, image=self.photos[0], anchor="nw")
        try:
            make_click_through(self.win.winfo_id())
        except Exception:
            pass
        # 兔子在人后面：后建的 Toplevel 默认压在人身上，排一次 Z 序
        try:
            pet.root.lift()
            place_below(self.win.winfo_id(), pet.root.winfo_id())
        except Exception:
            pass

    def _close(self):
        if self.win is not None:
            try:
                self.win.destroy()
            except Exception:
                pass
        self.win = None
        self.canvas = None
        self.item = None
        self.photo = None

    # ---------------- 每帧 ---------------- #
    def _place(self):
        """搬窗口。整数坐标没变就不发 geometry —— 实测兔子 57% 的搬动是原地重复。"""
        if self.win is None:
            return
        pos = (int(round(self.x)), int(round(self.y)), self.w, self.h)
        if pos == getattr(self, "_pos", None):
            return
        self._pos = pos
        self.win.geometry("%dx%d+%d+%d" % (pos[2], pos[3], pos[0], pos[1]))

    def _set_frame(self, idx: int, flip: bool):
        if self.canvas is None:
            return
        idx = max(0, min(N_FRAMES - 1, idx))
        key = (idx, flip)
        if getattr(self, "_cur", None) == key:
            return
        self._cur = key
        im = (self.photos_flip if flip else self.photos)[idx]
        self._photo = im            # 留个引用，别让 PhotoImage 被 GC 掉
        self.canvas.itemconfig(self.item, image=im)

    def tick(self, t: float):
        if not self.active:
            return
        pet = self.pet
        k = pet.k
        vl, _vt, vr, _vb = virtual_screen()
        if self.win is None:
            self.stop()
            return

        # 人一靠近就逃：方向拨开，状态从「歇着」立刻转「跳」
        cx_pet = pet.x + pet._win_size()[0] * 0.5
        cx_bun = self.x + self.w * 0.5
        near = (not self.leaving) and abs(cx_pet - cx_bun) < FLEE_REACH * k
        if near:
            away = 1 if cx_bun >= cx_pet else -1
            if self.dir != away:
                self.dir = away
            if self.phase == "rest" and t >= self.t_next:
                self.t_next = t          # 立刻起跳

        # 时间到：朝外走，直到出屏
        if t > self.deadline:
            self.leaving = True
            self.dir = 1 if cx_bun >= cx_pet else -1

        if self.phase == "rest":
            self._set_frame(0, self.dir > 0)
            if t >= self.t_next:
                self.phase = "hop"
                self.hop_t0 = t
                self.hop_from = self.x
                dist = HOP_DIST * k * (1.35 if (near or self.leaving) else 1.0)
                self.hop_to = self.x + self.dir * dist
        else:
            span = HOP_TIME * (0.82 if (near or self.leaving) else 1.0)
            u = (t - self.hop_t0) / span
            if u >= 1.0:
                self.x = self.hop_to
                self.phase = "rest"
                self.t_next = t + random.uniform(*REST) * (0.45 if near else 1.0)
            else:
                self.x = self.hop_from + (self.hop_to - self.hop_from) * u
                # 抛物线：4h·u(1-u)，一跳一个拱
                self.y = (pet.stand_feet() - self.h
                          - 4.0 * HOP_PEAK * k * u * (1.0 - u))
                self._set_frame(int(u * N_FRAMES), self.dir > 0)

        self.y = pet.stand_feet() - self.h if self.phase == "rest" else self.y
        self._place()

        # 出屏就收场（离场时才算，平时可能站在屏幕边上）
        if self.leaving and (self.x < vl - self.w or self.x > vr):
            self.stop()

    # 兼容老写法
    def update(self, t):
        self.tick(t)


def flipped_frames(w: int, h: int) -> list[Image.Image]:
    """朝右的一套。

    原版 `Bunny.png` 是**朝左**画的：眼睛在距左侧 6~7 像素那一列，耳朵和脸都在左边，
    身子的重量也压在左边（左边 10 列 184 个不透明像素，右边 10 列 84 个）。
    所以**往右走**才要整帧镜像 —— 以前写成 `dir < 0` 时镜像，结果往左走显示朝右、
    往右走显示朝左，怎么看都是「反着跳」。
    """
    key = (w, h, "flip")
    got = _FRAMES.get(key)
    if got is not None:
        return got
    out = [f.transpose(Image.FLIP_LEFT_RIGHT) for f in frames(w, h)]
    _FRAMES[key] = out
    return out
