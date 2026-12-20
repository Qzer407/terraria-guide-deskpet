# -*- coding: utf-8 -*-
"""挖矿：按原版铜镐数值敲掉一块石头、一块铜矿，出现原版矿块 UI 和裂纹。

原版 1.4.5.8 数值（已核对源码）：
  · 铜镐 ItemID 3509：pick=35、useTime=15、useAnimation=23、damage=4；
  · 图格 HP 上限 100（HitTile.AddDamage），GetPickaxeDamage 对石头(type 1) /
    铜矿(type 7) 返回 pickPower=35 → 3 镐挖破（35*3=105）；
  · 每块图格掉 1 个对应物品（石块→石块×1，铜矿→铜矿石×1）。
桌宠没有世界地图，所以把一块石头和一块铜矿摆在脚前当目标：
每块都是原版 Tiles_1 / Tiles_7 的 16x16 图块，敲击时叠原版 TileCracks
裂纹帧，挖破后当场消失并按原版掉 1 件、走原有掉落物拾取流程。
"""
from __future__ import annotations
from deskpet import timebase

import deskpet.art as pet_art
from deskpet import fx, sfx

from PIL import ImageTk

# 铜镐按原版 useAnimation=23 tick≈0.383s；桌宠保持既有四帧挥手节奏 0.5s，
# 数值（伤害/耐久/掉落）与素材按原版，节奏沿用项目统一挥动时长。
SWING = 0.5
HIT_AT = 0.40
# 原版图格 HP 100、铜镐 pick=35 → 3 镐破一块
HITS_PER_TILE = 3
PICK_DAMAGE = 35
TILE_HP = 100
# 脚前摆的原版图块：先石头，再铜矿（各掉 1 件对应物品）
TARGETS = ("stone", "copper_ore")
HITS = HITS_PER_TILE * len(TARGETS)
# 兼容旧测试/外部引用：一块图格 3 镐；挖完总掉落是石×1 + 铜矿×1
DROP = (("stone", 1), ("copper_ore", 1))
TILE_GAME = 16

# 镐子挥到脚底以下，窗口底仍保留这份留白
MINE_PAD_X = 24
MINE_PAD_TOP = 14
MINE_PAD_BOTTOM = 30


class Mining:
    """挖矿这一场戏的全部状态。`app.DeskPet` 挂一个实例，主循环每帧 tick。"""

    def __init__(self, pet):
        self.pet = pet
        self.active = False
        self.t0 = 0.0
        self.hits = 0
        self._items = []          # 每块图块的画布 image id（None=已挖掉）
        self._photos = {}         # (kind, stage) -> PhotoImage，必须留引用
        self._broken = [False] * len(TARGETS)

    # ---------------- 开场 / 收场 ---------------- #
    def start(self) -> bool:
        pet = self.pet
        if self.active:
            return False
        if pet.mode in ("drag", "fall", "jump", "sleep"):
            return False
        pet.dir = 1
        self.hits = 0
        self.t0 = timebase.now()
        self._broken = [False] * len(TARGETS)
        self.active = True
        self._build_items()
        pet.set_mode("mine")
        return True

    def stop(self, drop=False):
        pet = self.pet
        if drop and self.active:
            # 正常跑完时每块在敲破那一镐已经掉过；这里只补没来得及掉的
            # （正常不会发生，保留接口给旧测试/中断收尾）。
            for i, kind in enumerate(TARGETS):
                if not self._broken[i]:
                    self._break_tile(i)
        self._clear_items()
        if self.active and pet.mode == "mine":
            pet.set_mode("idle")
        self.active = False

    # ---------------- 原版矿块 UI ---------------- #
    def _photo(self, kind, stage):
        key = (kind, stage, round(float(self.pet.k), 4))
        got = self._photos.get(key)
        if got is None:
            im = pet_art.mine_tile(kind, self.pet.k, stage)
            got = ImageTk.PhotoImage(self.pet._to_photo(im))
            self._photos[key] = got
        return got

    def _build_items(self):
        """开矿时在脚前摆出两块原版图块（画布 image，主循环绘制后 front 提层）。"""
        self._clear_items()
        pet = self.pet
        cv = pet.canvas
        self._items = []
        for kind in TARGETS:
            photo = self._photo(kind, 0)
            item = cv.create_image(0, 0, image=photo, anchor="nw")
            self._items.append(item)
        self._layout()

    def _clear_items(self):
        cv = self.pet.canvas
        for item in self._items:
            if item is not None:
                try:
                    cv.delete(item)
                except Exception:
                    pass
        self._items = []

    def _layout(self):
        """图块踩在脚底那条地面线上，摆在向导面朝的前方（右侧）。"""
        if not self._items:
            return
        pet = self.pet
        k = pet.k
        w = pet._win_size()[0]
        h = pet._win_h()
        feet_y = h - pet.pad_bottom
        edge = max(6, int(round(TILE_GAME * k)))
        cx = w * 0.5
        # 第一块离身体中心 12 游戏像素，两块间隔 1 像素，和原版并排方块一致
        start = cx + 12.0 * k
        gap = 1.0 * k
        for i, item in enumerate(self._items):
            if item is None:
                continue
            x = start + i * (edge + gap)
            y = feet_y - edge
            try:
                pet.canvas.coords(item, x, y)
            except Exception:
                pass

    def front(self):
        """立绘/雀宝宝画完之后把矿块重新提到最上层，别被重新贴上的立绘盖住。"""
        if not self.active:
            return
        self._layout()
        for item in self._items:
            if item is not None:
                try:
                    self.pet.canvas.tag_raise(item)
                except Exception:
                    pass

    # ---------------- 每帧 ---------------- #
    def tick(self, t):
        if not self.active:
            return
        pet = self.pet
        if pet.dragging or pet.mode != "mine":
            self.stop(drop=False)
            return
        self._layout()
        el = t - self.t0
        # Well Fed：原版 pickSpeed -5% → 每镐耗时 ×(1-0.05)，总时长同比缩短
        mods = pet.buffs.stats() if getattr(pet, "buffs", None) else {}
        swing = SWING * max(0.2, 1.0 - mods.get("pick_speed", 0.0))
        if el >= HITS * swing:
            self.stop(drop=True)
            return
        done = int(el // swing)
        into = el - done * swing
        if into >= HIT_AT and self.hits <= done:
            self.hits = done + 1
            self._on_hit(self.hits)
            fx.stone(pet, 7 if self.hits % HITS_PER_TILE else 11)
            sfx.play("dig")

    def _on_hit(self, hits):
        """第 hits 镐：更新当前矿块的裂纹 / 敲破掉落。"""
        idx = (hits - 1) // HITS_PER_TILE
        if idx >= len(TARGETS):
            return
        stage_hits = hits % HITS_PER_TILE       # 1、2、0（0=破）
        item = self._items[idx] if idx < len(self._items) else None
        kind = TARGETS[idx]
        if stage_hits == 0:
            self._break_tile(idx)
            return
        # 1 镐=浅裂纹（表第 0 行），2 镐=重裂纹（表第 2 行）
        stage = 1 if stage_hits == 1 else 3
        if item is not None:
            photo = self._photo(kind, stage)
            try:
                self.pet.canvas.itemconfig(item, image=photo)
            except Exception:
                pass

    def _break_tile(self, idx):
        """原版图格挖破：图块消失，当场掉 1 件对应物品。"""
        if idx < 0 or idx >= len(TARGETS) or self._broken[idx]:
            return
        self._broken[idx] = True
        item = self._items[idx] if idx < len(self._items) else None
        if item is not None:
            try:
                coords = self.pet.canvas.coords(item)
                self.pet.canvas.delete(item)
            except Exception:
                coords = []
            self._items[idx] = None
            if coords:
                sx = self.pet.x + coords[0] + max(6, int(round(TILE_GAME * self.pet.k))) * 0.5
                self.pet.drop_loot(sx, self.pet.stand_feet(), TARGETS[idx])
                return
        # 拿不到画布坐标时退到脚前原位
        w = self.pet._win_size()[0]
        self.pet.drop_loot(self.pet.x + w * 0.5 + 12.0 * self.pet.k,
                           self.pet.stand_feet(), TARGETS[idx])