# -*- coding: utf-8 -*-
"""右键菜单：一级只留常用项，设置类收进二级菜单。

排菜单的规矩（改之前先看一眼）：
    · 一级菜单：皮肤 / 动作 / 事件 / 接管 / 跟随 / 大小 / 设置 / 背包 / 关于 / 退出
    · 勾选项（接管、跟随、随机刷新、总在最前、开机自启）用 BooleanVar，
      勾完立刻把值写回 `pet` —— 别让菜单变量和实例状态各存一份
    · 每项都指向 `pet` 上的门面方法，菜单不自己实现动作
"""
from __future__ import annotations

import os
import tkinter as tk

import deskpet.art as pet_art
from deskpet.paths import AUTOSTART_VBS
from deskpet.ui.terraria_menu import TerrariaMenu

MENU_FONT = ("Microsoft YaHei UI", 10)


def _sub(pet, label, parent=None):
    """建一个二级菜单并挂到 `parent` 上（默认是主菜单）。"""
    sub = TerrariaMenu(parent or pet.menu, owner=pet)
    (parent or pet.menu).add_cascade(label=label, menu=sub)
    return sub


def build_menu(pet):
    """建好 `pet.menu`（右键弹出用），顺手把各个 BooleanVar 挂到 `pet` 上。"""
    pet.menu = TerrariaMenu(pet.root, owner=pet)

    # ---------- 皮肤 ----------
    t = _sub(pet, "皮肤")
    pet.form_var = tk.StringVar(value=pet.form)
    # 内置三款独立外观：玩家 / 霜色 / 赤岩
    for key in pet_art.FORM_ORDER:
        t.add_radiobutton(
            label=pet_art.FORMS[key]["label"], value=key,
            variable=pet.form_var, command=lambda k=key: pet.switch_form(k))
    # 原版 UICharacterSelect：多外观列表（切换/收藏/重命名/删除/新建）
    t.add_command(label="我的外观", command=pet.open_my_appearances)
    t.add_separator()
    # 原版创建角色面板：新建一个独立外观档案
    t.add_command(label="创建外观…", command=pet.create_appearance)
    pet.menu.add_separator()

    # ---------- 动作 ----------
    # 名字一律两个字：菜单窄，长了容易顶到屏幕边上，扫一眼也快
    act = _sub(pet, "动作")
    act.add_command(label="招手", command=pet.pet_head)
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
    # 刷一只的项就直接写怪名（「史莱姆」「僵尸」「兔子」），
    # 「随机生成」那一条才是「谁会自己登场」，勾上的才进随机池
    evt = _sub(pet, "事件")
    evt.add_command(label="史莱姆", command=pet.summon_slime)
    # 白天也能点：原版僵尸只在夜里刷，这里是手点，不按钟点
    evt.add_command(label="僵尸", command=pet.summon_zombie)
    evt.add_separator()
    evt.add_command(label="迷失女孩", command=pet.summon_lost_girl)
    evt.add_separator()
    evt.add_command(label="兔子", command=pet.summon_bunny)
    evt.add_separator()
    # 原版数值下怪几乎咬不死人，想看墓碑/复活/挖碑那套流程就点这一条
    evt.add_command(label="死亡", command=pet.die_demo)
    evt.add_separator()
    # 「随机生成」不做成三级菜单：Tk 原生菜单点一下 checkbutton 就自动收起，
    # 想多勾只能反复右键。这里点开一个仿菜单样式的小面板，能连着勾。
    # 走 popup_spawn_panel 而不是 open_spawn_panel：菜单 unpost 之后才建窗口，
    # 免得在 tk_popup 的 grab 里重入 Tk 把进程崩掉。
    evt.add_command(label="随机生成", command=pet.popup_spawn_panel)

    # 老变量留着：外部脚本和老测试还在用它们开/关整场戏
    pet.battle_var = tk.BooleanVar(value=pet.battle_on)
    pet.event_var = tk.BooleanVar(value=pet.event_on)
    pet.bunny_var = tk.BooleanVar(value=pet.bunny_on)

    pet.takeover_var = tk.BooleanVar(value=False)
    pet.menu.add_checkbutton(label="接管", variable=pet.takeover_var,
                             command=pet._toggle_takeover)

    pet.menu.add_separator()
    pet.follow_var = tk.BooleanVar(value=pet.follow)
    pet.menu.add_checkbutton(label="跟随", variable=pet.follow_var,
                             command=pet._toggle_follow)

    # ---------- 天气 ----------
    # 手动下一场雨：点完立刻飘雨丝，50 秒后自己停（不动世界的真天气）
    sky = _sub(pet, "天气")
    sky.add_command(label="雨天", command=lambda: pet.rain_now(50.0))

    # ---------- 大小 ----------
    # 只保留 小 / 中 / 大 三档；自定义走小面板 +/− 连续调整（点按钮不关面板）
    size = _sub(pet, "大小")
    pet.size_var = tk.StringVar(value=pet.scale_name)
    for name in pet.SIZES:
        size.add_radiobutton(label=name, value=name, variable=pet.size_var,
                             command=lambda n=name: pet.set_scale(n))
    size.add_separator()
    size.add_radiobutton(label="自定义", value="自定义",
                         variable=pet.size_var,
                         command=pet.popup_scale_panel)

    # ---------- 设置 ----------
    cfg = _sub(pet, "设置")
    pet.topmost_var = tk.BooleanVar(value=bool(pet.state.get("topmost", True)))
    cfg.add_checkbutton(label="置顶", variable=pet.topmost_var,
                        command=pet._toggle_topmost)
    pet.sound_var = tk.BooleanVar(value=bool(pet.state.get("sound_on", True)))
    cfg.add_checkbutton(label="音效", variable=pet.sound_var,
                        command=pet._toggle_sound)
    pet.autostart_var = tk.BooleanVar(value=os.path.exists(AUTOSTART_VBS))
    cfg.add_checkbutton(label="开机自启", variable=pet.autostart_var,
                        command=pet._toggle_autostart)
    cfg.add_command(label="老板键", command=pet.popup_hotkey_panel)

    pet.menu.add_separator()
    pet.menu.add_command(label="背包", command=pet.show_status)
    pet.menu.add_command(label="关于", command=pet.about)
    pet.menu.add_command(label="退出", command=pet.quit)
    return pet.menu

