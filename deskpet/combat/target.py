# -*- coding: utf-8 -*-
"""把向导包成「可以被射中」的目标。

`projectile` 只要求目标有两样东西：

    target.hit_test(x, y) -> bool
    target.on_hit(x, y)

怪是 `Mob`（team="mob"），向导是 `GuideTarget`（team="guide"），
箭按 team 过滤，所以向导的箭和怪的箭不会互相误伤。

以前只有怪需要挨打，箭的 targets 里永远是怪；等有远程怪的时候才发现
「人自己不在目标表里」，只能再写一套。
"""
from __future__ import annotations


class GuideTarget:
    """向导本体。命中盒就是他那只窗口的中间一块矩形。

    命中盒宽 w×0.5 / 高 h×0.42、中心 y=h×0.62 为比例近似：原版玩家内部碰撞盒
    公开检索到的多为 tModLoader 模组自设，非原版数据；保留比例近似，不自估像素盒。
    """

    team = "guide"

    def __init__(self, pet, pad: float = 0.0):
        self.pet = pet
        self.pad = pad

    def _box(self):
        pet = self.pet
        w, h = pet._win_size()
        cx = pet.x + w / 2.0
        cy = pet.y + h * 0.62          # 立绘的躯干在窗口下半截
        return cx, cy, w * 0.5 + self.pad, h * 0.42 + self.pad

    def hit_test(self, x, y):
        cx, cy, hw, hh = self._box()
        return abs(x - cx) < max(6.0, hw) and abs(y - cy) < max(6.0, hh)

    def on_hit(self, x: float, y: float, damage=None, knockback=None):
        pet = self.pet
        if getattr(pet, "takeover", False):
            return
        cx, _, _, _ = self._box()
        pet.hit_by_mob(x - cx, damage)
