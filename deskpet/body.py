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


def jump_step(jz, jv, dt, zoom, hold=0.0, holding=True):
    """空中一帧：返回 (离地高度, 向上速度, 剩余保持 tick)。

    按原版 Player.cs 起跳流程逐 tick 积分：`jumpHeight = 15`，
    controlJump 按住且 `jump > 0` 时每 tick 把 `velocity.Y` 重置为
    `-jumpSpeed`（5.01 px/tick）匀速上升，计数用完后才按 `gravity = 0.4`
    加速下落；中途松开空格立刻转入重力，形成原版的可变跳高。
    """
    g = og.acc(og.GRAVITY, zoom)
    up = og.v(og.JUMP_V, zoom)
    vmax_fall = og.v(og.FALL_VMAX, zoom)
    ticks = max(0.0, min(float(dt), 0.25)) * 60.0
    hold = float(hold)
    while ticks > 1e-9:
        s = 1.0 if ticks >= 1.0 else ticks
        ticks -= s
        sec = s / 60.0
        if hold > 1e-9 and holding:
            jv = up
            jz += jv * sec
            hold = max(0.0, hold - s)
            jv -= g * sec
        else:
            jz += jv * sec - 0.5 * g * sec * sec
            jv -= g * sec
            if jv < -vmax_fall:
                jv = -vmax_fall
    return jz, jv, hold


def jump_takeoff(zoom):
    """起跳初速度：原版 Player.jumpSpeed = 5.01 px/tick。"""
    return og.v(og.JUMP_V, zoom)


def is_airborne(jz, jv):
    """还在空中吗（接管里判断当前帧要不要算跳跃）。"""
    return jz > 0.0 or jv != 0.0
