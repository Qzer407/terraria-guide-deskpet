# -*- coding: utf-8 -*-
"""角色物理：只有「掉」和「跳」两件事，纯数字进出，不碰窗口也不碰画布。

以前这两段在 `_tick` 和 `_tick_takeover` 里各写了一遍（接管那份还漏了落地扬灰、
land 时长也不一样），于是「按 S 下平台原地冒灰」「跳过界落不住」
这类问题总是只在一半路径上修好。现在只留这一份。

坐标系：屏幕像素，y 向下为正。跳跃用「离地高度 jz」表示，jz 越大越高。
"""
from __future__ import annotations

import deskpet.config as og


# 掉落的加速度 / 终端速度（px/s，zoom=1 基准，会乘 ui）。
# 接线到 config 原版常量：重力 0.4 px/tick² = 1440 px/s²；终端下落 10.0 px/tick = 600 px/s。
# 以前本地写 1500 / 750，比重力高 4.2%、终端速度高 25%（无出处自造值）。
FALL_GRAVITY = og.GRAVITY * 3600.0
FALL_MAX_VY = og.FALL_VMAX * 60.0


def fall_step(y, vy, dt, ui):
    """自由下落一帧，返回 (y, vy)。

    按时间积分而不是每帧加固定像素：24ms 的主循环里后者会快到像瞬移。
    """
    vy = min(FALL_MAX_VY * ui, vy + FALL_GRAVITY * ui * dt)
    return y + vy * dt, vy


def jump_step(jz, jv, dt, zoom):
    """空中一帧：只算竖直位置和速度，返回 (jz, jv)。

    用精确积分（含 0.5·g·dt²），30fps 下跳高才不会比原版少一截。
    """
    g = og.acc(og.GRAVITY, zoom)
    return jz + jv * dt - 0.5 * g * dt * dt, jv - g * dt


def jump_takeoff(zoom):
    """起跳初速度：按原版基础跳高 6.27 格（=100.33 游戏像素）反推的等效速度。"""
    return og.v(og.JUMP_V_EQ, zoom)


def is_airborne(jz, jv):
    """还在空中吗（接管里判断当前帧要不要算跳跃）。"""
    return jz > 0.0 or jv != 0.0
