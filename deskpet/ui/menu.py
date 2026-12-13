# -*- coding: utf-8 -*-
"""右键菜单：一级只留常用项，设置类收进二级菜单。

排菜单的规矩（改之前先看一眼）：
    · 一级菜单：配色 / 动作 / 事件 / 接管 / 跟随鼠标 / 大小 / 设置 / 状态 / 关于 / 退出
    · 勾选项（接管、跟随、随机刷新、总在最前、开机自启）用 BooleanVar，
      勾完立刻把值写回 `pet` —— 别让菜单变量和实例状态各存一份
    · 每项都指向 `pet` 上的门面方法，菜单不自己实现动作
"""
from __future__ import annotations

import os
import tkinter as tk

import deskpet.art as pet_art
from deskpet.paths import AUTOSTART_VBS

MENU_FONT = ("Microsoft YaHei UI", 10)


def _sub(pet, label):
    """建一个二级菜单并挂到主菜单上。"""
    sub = tk.Menu(pet.menu, tearoff=0, font=MENU_FONT)
    pet.menu.add_cascade(label=label, menu=sub)
    return sub


def build_menu(pet):
    """建好 `pet.menu`（右键弹出用），顺手把各个 BooleanVar 挂到 `pet` 上。"""
    pet.menu = tk.Menu(pet.root, tearoff=0, font=MENU_FONT)

    # ---------- 配色 ----------
    form_menu = _sub(pet, "配色")
    pet.form_var = tk.StringVar(value=pet.form)
    # 三个内置配色 + assets/skins 下自己放的皮肤，都在这张表里
    for key, label in pet_art.all_forms():
        form_menu.add_radiobutton(
            label=label, value=key,
            variable=pet.form_var, command=lambda k=key: pet.switch_form(k))
    pet.menu.add_separator()

    # ---------- 动作 ----------
    # 名字一律两个字：菜单窄，长了容易顶到屏幕边上，扫一眼也快
    act = _sub(pet, "动作")
    act.add_command(label="摸头", command=pet.pet_head)
    act.add_command(label="投喂", command=pet.feed)
    act.add_separator()
    act.add_command(label="砍树", command=pet.chop_tree)
    act.add_command(label="钓鱼", command=pet.go_fishing)
    act.add_command(label="挖矿", command=pet.mine)
    act.add_separator()
    act.add_command(label="散步", command=pet.wander)
    act.add_command(label="奔跑", command=pet.dash)
    act.add_command(label="蜷缩", command=pet.curl_up)
    act.add_command(label="打滚", command=pet.roll)
    act.add_command(label="跳跃", command=pet.jump)
    act.add_command(label="上窗", command=pet.menu_perch)
    act.add_separator()
    act.add_command(label="睡觉", command=pet.sleep)

    # ---------- 事件 ----------
    # 刷一只的项就直接写怪名（「史莱姆」「僵尸」「兔子」），刷一串的才用「随机…」
    evt = _sub(pet, "事件")
    evt.add_command(label="史莱姆", command=pet.summon_slime)
    # 白天也能点：原版僵尸只在夜里刷，这里是手点，不按钟点
    evt.add_command(label="僵尸", command=pet.summon_zombie)
    evt.add_separator()
    evt.add_command(label="迷失女孩", command=pet.summon_lost_girl)
    evt.add_separator()
    evt.add_command(label="兔子", command=pet.summon_bunny)
    evt.add_separator()
    # 下面三条是「随机」，才带「随机」两个字
    pet.battle_var = tk.BooleanVar(value=pet.battle_on)
    # 白天来史莱姆、夜里来僵尸（按系统时钟挑，见 scenes/slime.py）
    evt.add_checkbutton(label="随机刷怪", variable=pet.battle_var,
                        command=pet._toggle_battle)
    pet.event_var = tk.BooleanVar(value=pet.event_on)
    evt.add_checkbutton(label="随机迷失女孩", variable=pet.event_var,
                        command=pet._toggle_event)
    pet.bunny_var = tk.BooleanVar(value=pet.bunny_on)
    evt.add_checkbutton(label="随机兔子", variable=pet.bunny_var,
                        command=pet._toggle_bunny)

    pet.takeover_var = tk.BooleanVar(value=False)
    pet.menu.add_checkbutton(label="接管", variable=pet.takeover_var,
                             command=pet._toggle_takeover)

    pet.menu.add_separator()
    pet.follow_var = tk.BooleanVar(value=pet.follow)
    pet.menu.add_checkbutton(label="跟随鼠标", variable=pet.follow_var,
                             command=pet._toggle_follow)

    # ---------- 大小 ----------
    size = _sub(pet, "大小")
    pet.size_var = tk.StringVar(value=pet.scale_name)
    for name in pet.SIZES:
        size.add_radiobutton(label=name, value=name, variable=pet.size_var,
                             command=lambda n=name: pet.set_scale(n))

    # ---------- 设置 ----------
    cfg = _sub(pet, "设置")
    pet.topmost_var = tk.BooleanVar(value=bool(pet.state.get("topmost", True)))
    cfg.add_checkbutton(label="总在最前", variable=pet.topmost_var,
                        command=pet._toggle_topmost)
    pet.sound_var = tk.BooleanVar(value=bool(pet.state.get("sound_on", True)))
    cfg.add_checkbutton(label="音效", variable=pet.sound_var,
                        command=pet._toggle_sound)
    pet.autostart_var = tk.BooleanVar(value=os.path.exists(AUTOSTART_VBS))
    cfg.add_checkbutton(label="开机自启", variable=pet.autostart_var,
                        command=pet._toggle_autostart)
    # 躺下时人贴着被子那条线的高低看屏幕缩放，各人眼里不一样，留个现场微调
    cfg.add_separator()
    cfg.add_command(label="睡姿下移", command=lambda: pet.nudge_lie(0.8))
    cfg.add_command(label="睡姿上移", command=lambda: pet.nudge_lie(-0.8))
    cfg.add_command(label="睡姿复位", command=pet.reset_lie)
    cfg.add_command(label="Zzz 右移", command=lambda: pet.nudge_zzz(1.0))
    cfg.add_command(label="Zzz 左移", command=lambda: pet.nudge_zzz(-1.0))
    cfg.add_command(label="Zzz 复位", command=pet.reset_zzz)

    pet.menu.add_separator()
    pet.menu.add_command(label="看看状态", command=pet.show_status)
    pet.menu.add_command(label="关于", command=pet.about)
    pet.menu.add_command(label="退出", command=pet.quit)
    return pet.menu

