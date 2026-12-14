# -*- coding: utf-8 -*-
"""「事件 → 随机生成」的池子：勾哪些生物，随机的时候就只从那几只里挑。

原来三个开关是并列的（随机刷怪 / 随机迷失女孩 / 随机兔子），现在收进
一个二级菜单，下面挂具体生物。这里盯住三件事：
    1. 勾选 → spawn_pool 变，RULES 认的三个开关跟着变
    2. 池里只有一只时，白天黑夜都只刷那一只（不再是写死的「白天史莱姆」）
    3. 存档里存的是清单，老存档（没有清单）能按老开关反推回来
"""
import json
import os
import sys
import tempfile

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from harness import close, pet, check_true, finish, info   # noqa: E402

import main                                                  # noqa: E402
from deskpet import store                                    # noqa: E402
from deskpet import world                                    # noqa: E402

# 一上来就把存档指到临时目录：下面每一步 toggle 都会 save()，
# 漏一步就会把测试用的「全不勾」写进用户真实存档（踩过一次）。
_tmp = tempfile.mkdtemp(prefix="deskpet_pool_")
store.CONFIG_DIR = _tmp
store.CONFIG_PATH = os.path.join(_tmp, "state.json")


# ---- 1. 老存档反推：harness 的假存档是 battle_on=False / event_on=False / 没写 bunny_on ----
p = pet()
check_true("老存档按三个开关反推池子",
           p.spawn_pool == {"bunny"},
           "pool=%s battle_on=%s event_on=%s bunny_on=%s"
           % (sorted(p.spawn_pool), p.battle_on, p.event_on, p.bunny_on))
check_true("没勾怪就不开战斗场", p.battle_on is False)
check_true("没勾迷失女孩就不开事件场", p.event_on is False)
check_true("兔子默认还在池里", p.bunny_on is True)

# ---- 2. 勾上史莱姆：战斗场开，挑怪给史莱姆 ----
p.toggle_spawn("slime", True)
check_true("勾上史莱姆 → 战斗场开", p.battle_on is True, "pool=%s" % sorted(p.spawn_pool))
check_true("勾上史莱姆 → 菜单勾选框同步", bool(p.pool_vars["slime"].get()))
import time as _time                                          # noqa: E402

# 白天黑夜都试：只勾史莱姆时，夜里也不该冒出僵尸
night_calls = []
for night in (False, True):
    orig = world.is_night
    world.is_night = lambda: night
    night_calls.append((night, p.random_mob_key()))
    world.is_night = orig
check_true("只勾史莱姆：白天夜里都刷史莱姆",
           all(k == "slime" for _n, k in night_calls), "%s" % night_calls)

# ---- 3. 只勾僵尸：白天照样来僵尸（勾选是硬条件，钟点只当偏好） ----
p.toggle_spawn("slime", False)
p.toggle_spawn("zombie", True)
calls = []
for night in (False, True):
    orig = world.is_night
    world.is_night = lambda: night
    calls.append((night, p.random_mob_key()))
    world.is_night = orig
check_true("只勾僵尸：白天也刷僵尸", all(k == "zombie" for _n, k in calls), "%s" % calls)

# 两只都勾：回到「白天史莱姆、夜里僵尸」
p.toggle_spawn("slime", True)
calls = []
for night in (False, True):
    orig = world.is_night
    world.is_night = lambda: night
    calls.append((night, p.random_mob_key()))
    world.is_night = orig
check_true("都勾上：白天史莱姆、夜里僵尸",
           calls[0][1] == "slime" and calls[1][1] == "zombie", "%s" % calls)

# ---- 4. 全不勾 → 什么都不随机 ----
for kind, _label in p.SPAWN_KINDS:
    p.toggle_spawn(kind, False)
check_true("全不勾 → 三场戏都停",
           (p.battle_on, p.event_on, p.bunny_on) == (False, False, False)
           and not p.spawn_pool,
           "pool=%s flags=%s" % (sorted(p.spawn_pool),
                                 (p.battle_on, p.event_on, p.bunny_on)))

# ---- 5. 存档：存清单，读回来还是那只（存档已经指在临时目录，见文件开头） ----
p.toggle_spawn("lost_girl", True)
p.toggle_spawn("bunny", True)
p.save()
with open(store.CONFIG_PATH, "r", encoding="utf-8") as f:
    data = json.load(f)
check_true("存档里有 spawn_pool 清单", "spawn_pool" in data, "%s" % data.get("spawn_pool"))
check_true("清单内容对得上", sorted(data.get("spawn_pool") or []) == ["bunny", "lost_girl"],
           "%s" % data.get("spawn_pool"))
check_true("老字段也还在（兼容外部脚本）",
           all(k in data for k in ("battle_on", "event_on", "bunny_on")), "")

state2 = store.load()
check_true("读回来只有勾过的那两只",
           {k for k in state2.get("spawn_pool", [])} == {"bunny", "lost_girl"},
           "%s" % state2.get("spawn_pool"))
close(p)

# 用这份存档重新建一只：池子照旧
p2 = main.DeskPet(state2)
p2.next_wander = _time.time() + 1e9
p2.next_battle = _time.time() + 1e9
p2.next_event = _time.time() + 1e9
p2.next_perch = _time.time() + 1e9
p2.set_mode("idle")
check_true("重启后勾选还原", p2.spawn_pool == {"bunny", "lost_girl"},
           "pool=%s" % sorted(p2.spawn_pool))
check_true("重启后兔子/事件开、战斗关",
           (p2.battle_on, p2.event_on, p2.bunny_on) == (False, True, True),
           "%s" % ((p2.battle_on, p2.event_on, p2.bunny_on),))
close(p2)

info("随机生成", "清单 %d 只" % len(p2.SPAWN_KINDS))
sys.exit(finish())
