# -*- coding: utf-8 -*-
"""菜单背后的动作：人点一下才会跑一次的那种。

这里全是「一次性」逻辑 —— 摸头、投喂、散步、换色、改尺寸、开机自启。
每帧要跑的循环（走路、下落、吃东西的进度）在 `deskpet/states.py`；
窗口几何与平台在 `deskpet/perch.py`。

每个函数第一个参数都是 `pet`（DeskPet 实例），DeskPet 上有同名门面转调过来。
"""
from __future__ import annotations
from deskpet import timebase

import os
import random
import time

from PIL import Image, ImageTk

import deskpet.appearances as appearances
import deskpet.art as pet_art
import deskpet.character as character
import deskpet.config as og
import deskpet.paths as paths
import deskpet.world as world
from deskpet import scaling, store
from deskpet.paths import APP_NAME, AUTOSTART_VBS, CONFIG_PATH
from deskpet.ui.terraria_dialogs import show_dialog
from deskpet.ui.terraria_inventory import show_inventory
from deskpet.win32 import virtual_screen

# 睡觉的时长窗（秒）：自然醒。菜单点的和随机犯困的都用这一个
SLEEP_TIME = (45.0, 130.0)


# --------------------------------------------------------------------------- #
# 互动
# --------------------------------------------------------------------------- #
def _awake(pet) -> bool:
    """动作的优先级在睡觉之上：点什么动作，先把他叫醒再干活。

    以前砍树/散步这些入口把 "sleep" 当挡箭牌直接 return，睡着的时候点菜单
    就是「没反应」，看着像卡住。现在统一在这里解：只挡真正动不了的状态
    （被拖着、正在下落、嘴里还嚼着）。
    """
    if pet.mode == "sleep":
        wake(pet, "动作")
    return pet.mode not in ("drag", "fall", "eat")


def pet_head(pet):
    if not _awake(pet):
        return
    pet.mood = min(100.0, pet.mood + 4)
    pet.intimacy += 1
    pet.set_mode("pet", 1.1)


def feed(pet):
    if not _awake(pet):
        return
    # 原版苹果 DefaultToFood：useAnimation=useTime=17 tick（17/60 秒）；
    # Player.ItemCheck_StartActualUse 在起手同一 tick 播 Item2 音效，
    # Player.ItemCheck 同 tick 执行 ItemTimeIsZero && itemAnimation>0 分支：
    # AddBuff(26, 18000) + 扣物品，动画再继续播完 17 tick（不是播完才结算）。
    if pet.mode == "eat":
        return
    pet.set_mode("eat", og.EAT_TIME)
    pet._eat_done = False
    pet._eat_dust_ticks = 0
    if pet.food_item:
        pet.canvas.delete(pet.food_item)
        pet.food_item = None
    # 起手即结算（音效 / Well Fed / 扣苹果），被打断也不回滚——与原版一致。
    pet._apply_food()


def apply_food(pet):
    """原版起手结算：SoundID.Item2 + Well Fed(26, 18000) + 扣苹果。

    桌宠沿用原有三项数值映射（饥饿 +26 / 心情 +8 / 亲密 +1）。
    """
    if getattr(pet, "_eat_done", False):
        return
    pet._eat_done = True
    pet.hunger = min(100.0, pet.hunger + 26)
    pet.mood = min(100.0, pet.mood + 8)
    pet.intimacy += 1
    # 原版苹果吃下：SoundID.Item2 + buffType=26 Well Fed / 18000 tick
    from deskpet import sfx
    sfx.play("eat")
    buffs = getattr(pet, "buffs", None)
    if buffs is not None:
        buffs.apply(og.WELL_FED_BUFF, og.WELL_FED_TICKS)
    # 有苹果就扣背包里的一个；一个都没有也照样喂（投喂是核心互动）。
    inv = getattr(pet, "inventory", None)
    if inv is not None:
        inv.remove("apple", 1)
    elif pet.apples > 0:
        pet.apples -= 1


# --------------------------------------------------------------------------- #
# 姿态
# --------------------------------------------------------------------------- #
def wander(pet, run=False):
    # 接管时也照跑：接管主循环看到 _auto_walk 就让路，玩家一按方向键立刻交还
    # （见 states.takeover / _owns）。以前直接 return，菜单点了没反应。
    if not _awake(pet):
        return
    if pet.mode in ("curl", "roll", "turn", "attack"):
        return
    if pet.battle.active:
        return
    vl, _vt, vr, _vb = virtual_screen()
    w = pet._win_size()[0]
    lo, hi = vl + 10, vr - w - 10
    if hi <= lo:
        return
    pet._auto_walk = True
    pet.target_x = random.uniform(lo, hi)
    new_dir = 1 if pet.target_x > pet.x else -1
    mode = "run" if run else "walk"
    # 目的地多半在身后，先转个身再走，看着自然些
    if new_dir != pet.dir and random.random() < 0.55:
        # 转身期间保持旧朝向，跳完落地那一刻才翻面
        pet._pending_dir = new_dir
        pet._after_turn = mode
        pet.set_mode("turn", 0.62)
    else:
        pet.dir = new_dir
        pet.set_mode(mode)
    pet.next_wander = timebase.now() + random.uniform(20, 40)


def dash(pet):
    wander(pet, run=True)


def chop_tree(pet):
    """砍树：铜斧每击 8 伤、13 斧放倒，掉原版木材（每格 1~2）和橡实（细节在 scenes/tree.py）。"""
    if not _awake(pet):
        return
    if pet.chop.active:
        return
    pet.chop.start()


def go_fishing(pet):
    """钓鱼：甩竿、等咬钩、收线，钓上来一条鱼或一个木匣（细节在 scenes/fishing.py）。

    函数名不是 fish —— `pet.fish` 是「鱼仓里还有几条」，两者撞名。
    """
    if not _awake(pet):
        return
    if pet.fishing.active:
        return
    pet.fishing.start()


def mine(pet):
    """挖矿：原版铜镐 3 镐一块，敲石头和铜矿各掉 1 件（细节在 scenes/mining.py）。"""
    if not _awake(pet):
        return
    if pet.mining.active:
        return
    pet.mining.start()


def curl_up(pet):
    if not _awake(pet):
        return
    pet.set_mode("curl", random.uniform(3.5, 6.5))


def roll(pet):
    if not _awake(pet):
        return
    pet.set_mode("roll", 1.35)
    pet.mood = min(100.0, pet.mood + 2)


def sleep(pet, announce=True):
    """睡一觉。以前不设时长、只有点击/拖动才醒，勾着跟随就等于永久罢工；
    现在给个自然醒的窗口，被怪刷出来还会提前叫醒（见 scenes 里的 start）。
    原版床会同时设出生点：这里记下这次睡觉的位置当复活点。"""
    pet.set_mode("sleep", random.uniform(SLEEP_TIME[0], SLEEP_TIME[1]))
    try:
        pet.record_sleep_spot()
    except Exception:
        pass


def wake(pet, reason=""):
    """把睡着的人叫醒。睡着的时候什么都不干，怪来了总得起来打。"""
    if pet.mode != "sleep":
        return False
    pet.set_mode("idle")
    pet.next_doze = timebase.now() + random.uniform(90, 240)
    return True


def switch_form(pet, key: str, announce: bool = True):
    """换皮肤/外观：内置三款、我的外观 `char:<id>`、兼容旧文件夹皮肤 `skin:*`。

    内置皮肤各自用独立默认预设，不会覆盖已保存的外观档案；外观档案保存在
    AppearanceStore 里，切换只改激活项、最近游玩时间并同步渲染层 registry。
    """
    if key == pet.form or not pet_art.form_ok(key):
        return
    store_app = getattr(pet, "appearances", None)
    if appearances.is_form(key):
        if store_app is None:
            return
        pid = appearances.id_from_form(key)
        prof = store_app.get(pid) if pid is not None else None
        if prof is None:
            return
        flush = getattr(pet, "_flush_appearance_playtime", None)
        if callable(flush):
            flush()
        store_app.active_id = pid
        store_app.touch_play(pid)
        store_app.sync_registry()
        ch = prof["character"].copy().sanitize()
        ch.custom = True
        if hasattr(pet, "_set_form_state"):
            pet._set_form_state(key, ch, custom=True)
        else:
            pet.character = ch
            character.set_current(ch)
            pet.form = key
            if hasattr(pet, "form_var"):
                pet.form_var.set(key)
            pet.state["form"] = key
            pet_art.invalidate_appearance()
            pet.clips.clear()
            if getattr(pet, "sprite_item", None) is not None:
                pet.canvas.delete(pet.sprite_item)
                pet.sprite_item = None
        if hasattr(pet, "_appearance_t0"):
            pet._appearance_t0 = timebase.now()
    else:
        flush = getattr(pet, "_flush_appearance_playtime", None)
        if callable(flush):
            flush()
        if store_app is not None:
            store_app.active_id = None
        ch = character.Character.default(
            key if key in pet_art.FORMS else "ash", custom=False).sanitize()
        if hasattr(pet, "_set_form_state"):
            pet._set_form_state(key, ch, custom=False)
        else:
            pet.character = ch
            character.set_current(ch)
            pet.form = key
            if hasattr(pet, "form_var"):
                pet.form_var.set(key)
            pet.state["form"] = key
            pet_art.invalidate_appearance()
            pet.clips.clear()
            if getattr(pet, "sprite_item", None) is not None:
                pet.canvas.delete(pet.sprite_item)
                pet.sprite_item = None
        if hasattr(pet, "_appearance_t0"):
            pet._appearance_t0 = timebase.now()
    # 换色特效：一圈光点 + 短暂抖动
    if hasattr(pet, "_form_effects"):
        pet._form_effects()
    else:
        pet.set_mode("transform", 0.75)
        pet.spawn_sparks(10)
        pet._prebake()
    try:
        store.save(pet)
    except Exception:
        pass
    return True


# --------------------------------------------------------------------------- #
# 窗口与设置
# --------------------------------------------------------------------------- #
def _normalize_scale_name(pet, name):
    custom = getattr(pet, "CUSTOM_SCALE", "自定义")
    if name == custom:
        return custom
    if name == "芝麻":          # 老名字兼容：原最小档就是现在的「小」
        return "小"
    if name in pet.SIZES:
        return name
    return "小"


def _refresh_food_item(pet):
    """换档时无需单独重建苹果：苹果已在立绘里按当前 zoom 重烘（sprite 缓存带缩放）。"""
    if getattr(pet, "food_item", None):
        try:
            pet.canvas.delete(pet.food_item)
        except Exception:
            pass
        pet.food_item = None


def _apply_scale(pet, name):
    old_w, old_h = pet._win_size()
    pet.scale_name = name
    pet.zoom = pet.scale_factor * pet.ui
    pet.clips.clear()
    # 战斗场景绑定旧比例，直接收场；其余在场场景（砍树/兔子/墓碑/宁芙/掉落物）
    # 通过全局缩放接口收到 on_scale 后按新系数重烘，避免“人变大、树和怪还是旧的”。
    pet.battle.stop()
    if pet.sprite_item is not None:
        pet.canvas.delete(pet.sprite_item)
        pet.sprite_item = None
    w, h = pet._win_size()
    # 窗口真实高度含 pad_bottom（挖矿/挖碑时脚下留白）；以前这里只设了 _win_size
    # 的高度，会把脚底那截画布裁掉。
    pet.canvas.config(width=w, height=pet._win_h())
    # 以脚底和水平中心为基准缩放，别让人在半空中漂着
    pet.x += (old_w - w) / 2
    pet.y = pet.y + old_h - h
    pet.y = min(pet.y, pet.ground - h)
    pet._place()
    # 几何已经切到新尺寸后再广播：监听者读到的新 k、窗口中心、脚线都一致。
    _refresh_food_item(pet)
    scaling.of(pet).notify()
    pet.state["scale_name"] = name
    pet.state["scale_custom"] = round(float(getattr(pet, "scale_custom", 1.0)), 2)
    pet.state["scale_version"] = 2
    var = getattr(pet, "size_var", None)
    if var is not None:
        try:
            var.set(name)
        except Exception:
            pass
    pet._prebake()
    try:
        store.save(pet)
    except Exception:
        pass


def refresh_dpi(pet, dpi):
    """跨显示器 DPI 变化：更新全局缩放系数并重烘缓存，保持脚底位置。"""
    old_w, old_h = pet._win_size()
    pet.ui = max(1.0, float(dpi))
    pet.zoom = pet.scale_factor * pet.ui
    wr = getattr(pet, "work_rect", None)
    if wr:
        pet.ground = wr[3] - int(2 * pet.ui)
    pet.clips.clear()
    pet.battle.stop()
    if pet.sprite_item is not None:
        pet.canvas.delete(pet.sprite_item)
        pet.sprite_item = None
    w, h = pet._win_size()
    pet.canvas.config(width=w, height=pet._win_h())
    pet.x += (old_w - w) / 2.0
    pet.y += old_h - h
    pet.y = min(pet.y, pet.ground - h)
    pet._place()
    _refresh_food_item(pet)
    scaling.of(pet).notify()
    pet._prebake()


def set_scale(pet, name):
    _apply_scale(pet, _normalize_scale_name(pet, name))


def set_custom_scale(pet, value):
    """自定义系数：夹到可渲染范围，实时按世界系数缩放并保存。"""
    lo = float(getattr(pet, "CUSTOM_SCALE_MIN", 0.5))
    hi = float(getattr(pet, "CUSTOM_SCALE_MAX", 8.0))
    try:
        v = float(value)
    except (TypeError, ValueError):
        v = float(getattr(pet, "scale_custom", 1.0))
    if v != v:
        v = 1.0
    v = round(max(lo, min(hi, v)), 2)
    pet.scale_custom = v
    _apply_scale(pet, getattr(pet, "CUSTOM_SCALE", "自定义"))
    return v


def step_custom_scale(pet, delta):
    custom = getattr(pet, "CUSTOM_SCALE", "自定义")
    base = (pet.scale_custom if getattr(pet, "scale_name", "") == custom
            else pet.scale_factor)
    return set_custom_scale(pet, base + float(delta))


def toggle_follow(pet):
    pet.follow = bool(pet.follow_var.get())
    pet.state["follow"] = pet.follow
    # 勾完就落盘。以前只等退出 / 那 60 秒一次的自动存档：改代码重启（直接杀进程）
    # 之后刚勾上的「跟随鼠标」就没了，看着像是这个功能自己失效了。
    store.save(pet)


def toggle_topmost(pet):
    val = bool(pet.topmost_var.get())
    api = getattr(pet, "boss_api", None)
    if api is not None:
        api.set_topmost(val)
    else:
        pet.root.attributes("-topmost", val)
    pet.state["topmost"] = val


def toggle_autostart(pet):
    # 自启脚本要拉起桌宠自己。
    # 源码运行时：拉 pythonw + app.py（app.py 自带 __main__ 分支），别指向本文件。
    # 打成 exe 之后（sys.frozen）：直接拉 DeskPet.exe —— PyInstaller 的
    # _MEIPASS 解包目录是临时目录，里面的 .py 不能当入口。
    frozen = bool(getattr(os.sys, "frozen", False))
    script = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
                          "app.py")
    try:
        if pet.autostart_var.get():
            exe = os.sys.executable
            if frozen:
                vbs = (
                    'Set s = CreateObject("WScript.Shell")\r\n'
                    f's.CurrentDirectory = "{os.path.dirname(exe)}"\r\n'
                    f's.Run """{exe}""", 0, False\r\n'
                )
            else:
                if exe.lower().endswith("python.exe"):
                    candid = exe[:-10] + "pythonw.exe"
                    if os.path.exists(candid):
                        exe = candid
                vbs = (
                    'Set s = CreateObject("WScript.Shell")\r\n'
                    f's.CurrentDirectory = "{os.path.dirname(script)}"\r\n'
                    f's.Run """{exe}"" ""{script}""", 0, False\r\n'
                )
            # 用 UTF-16 写，避免路径里带中文时 cscript 解析出错
            os.makedirs(os.path.dirname(AUTOSTART_VBS), exist_ok=True)
            with open(AUTOSTART_VBS, "w", encoding="utf-16") as f:
                f.write(vbs)
        else:
            if os.path.exists(AUTOSTART_VBS):
                os.remove(AUTOSTART_VBS)
    except Exception as exc:
        pet.autostart_var.set(os.path.exists(AUTOSTART_VBS))
        show_dialog(pet, "设置失败", f"无法修改开机自启：{exc}", warn=True)


# --------------------------------------------------------------------------- #
# 对话框
# --------------------------------------------------------------------------- #
def show_status(pet):
    left = pet.rain_left() if hasattr(pet, "rain_left") else 0.0
    if left > 0:
        sky = "下雨（手动，还剩 %d 秒）" % int(round(left))
    else:
        sky = world.weather()
    items = [
        (paths.APPLE, int(pet.apples)),
        (paths.BASS, int(pet.fish)),
        (paths.WOODEN_CRATE, int(pet.crates)),
        (paths.STONE_BLOCK, int(pet.stones)),
        (paths.COPPER_ORE, int(pet.ores)),
        (paths.TOMBSTONE_ITEM, int(getattr(pet, "tombstones", 0))),
    ]
    # 原版 Utils.CoinsSplit：铜/银/金/铂金四列（1 金=100 银=10000 铜，1 铂金=100 金）
    coins = max(0, int(pet.coins))
    coin_items = [
        (paths.COPPER_COIN, coins % 100),
        (paths.SILVER_COIN, (coins // 100) % 100),
        (paths.GOLD_COIN, (coins // 10000) % 100),
        (paths.PLATINUM_COIN, coins // 1000000),
    ]
    stats = (f"饱食 {int(pet.hunger)} · 心情 {int(pet.mood)} · "
             f"亲密 {int(pet.intimacy)}")
    footer = f"现在 {world.phase()} · 天气{sky}"
    max_hp = max(1, int(getattr(pet, "max_hp", og.GUIDE_MAX_HP)
                        or og.GUIDE_MAX_HP))
    hp = max(0, min(max_hp, int(getattr(pet, "hp", max_hp))))
    max_mana = max(0, int(getattr(pet, "max_mana", og.PLAYER_BASE_MANA)
                          or og.PLAYER_BASE_MANA))
    mana = max(0, min(max_mana, int(getattr(pet, "mana", max_mana))))
    try:
        defense = int(round(og.GUIDE_DEFENSE
                            + pet.buffs.stats().get("defense", 0.0)))
    except Exception:
        defense = int(og.GUIDE_DEFENSE)
    vitals = {"hp": hp, "max_hp": max_hp, "mana": mana,
              "max_mana": max_mana, "defense": defense}
    inv = getattr(pet, "inventory", None)
    if inv is not None:
        # 背包模型直接驱动 UI：槽位可交换 / 进垃圾桶 / 整理 / 快速堆叠
        return show_inventory(pet, inventory=inv, stats=stats, footer=footer,
                              vitals=vitals)
    return show_inventory(pet, items=items, coin_items=coin_items,
                          ammo_items=[], stats=stats, footer=footer,
                          vitals=vitals)


def _about_icon(path, box=None):
    """读取关于面板里用的原版素材图（可裁帧表第一帧），失败返回 None。"""
    try:
        with Image.open(path) as im:
            img = im.convert("RGBA")
        if box is not None:
            img = img.crop(box)
        bb = img.getbbox()
        if bb:
            img = img.crop(bb)
        return img
    except Exception:
        return None


def _about_player_icon(pet):
    """用当前皮肤的原版玩家首帧做关于面板头像。"""
    try:
        sh = pet_art.sheet(getattr(pet, "form", "ash"))
        fr = sh.crop((0, 0, min(40, sh.width), min(56, sh.height))).convert("RGBA")
        bb = fr.getbbox()
        return fr.crop(bb) if bb else fr
    except Exception:
        return None


def about(pet):
    items = [
        {"icons": [_about_player_icon(pet)],
         "text": f"{APP_NAME} v1.2\n"
                 "按《泰拉瑞亚》原版玩家逻辑行动（100 血 / 木套装 / 无饰品）。\n"
                 "默认皮肤「玩家」，另有霜色、赤岩与 assets/skins 自定义皮肤。"},
        {"icons": [_about_icon(paths.APPLE)],
         "text": "右键菜单：投喂苹果 / 钓鱼 / 砍树 / 睡觉 / 设置；"
                 "左键单击招手，按住拎起，松手会下落。"},
        {"icons": [_about_icon(paths.WOODEN_ARROW)],
         "text": "菜单勾「接管」：A/D 左右跑 · 空格跳 · 左键朝鼠标射箭；"
                 "大小有 小 / 中 / 大 与自定义系数。"},
        {"icons": [_about_icon(paths.BLUE_SLIME), _about_icon(paths.COPPER_COIN)],
         "text": "史莱姆偶尔从屏幕边跳来打架；打赢掉铜币，它会自己走过去捡。"},
        {"icons": [_about_icon(paths.LOST_GIRL_SHEET, (0, 0, 20, 46)),
                   _about_icon(paths.NYMPH_SHEET, (0, 0, 38, 56))],
         "text": "哭哭啼啼的迷失女孩，一靠近就变形成宁芙扑上来；"
                 "用箭打退，掉的钱更多。"},
        {"icons": [_about_icon(paths.SLEEP_ICON)],
         "text": "累了会自己睡觉；还会跳上你正在用的窗口顶边站着，窗口动了也跟着晃。"},
    ]
    return show_dialog(
        pet, f"关于{APP_NAME}", items=items,
        footer=f"配置文件：{CONFIG_PATH}")



