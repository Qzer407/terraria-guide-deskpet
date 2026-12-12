# -*- coding: utf-8 -*-
"""渲染层：一整块全屏透明、鼠标穿透的画布，加一套受重力的粒子。

    Stage      一块覆盖虚拟屏幕的透明层（每个场景一件）
    Particles  画在 Stage 上的方块 / 图片 / 闪光粒子
"""
from __future__ import annotations

from .arena import KEY, KEY_RGB, Particles, Stage, click_through

__all__ = ["Stage", "Particles", "click_through", "KEY", "KEY_RGB"]
