# -*- coding: utf-8 -*-
"""战斗层：箭怎么飞、向导怎么打。**两边都不认识具体的怪。**

    projectile.Arrows      台面上在飞的所有箭（向导的、怪的都在这一套里）
    guide_ai.GuideFighter  向导那双会射箭的手（进射程 / 节奏 / 走位 / 拉扯）
    target.GuideTarget     向导作为「可以被怪射中」的目标
"""
from __future__ import annotations

from . import guide_ai, projectile, target
from .target import GuideTarget

__all__ = ["guide_ai", "projectile", "target", "GuideTarget"]
