# -*- coding: utf-8 -*-
"""背包数据模型：堆叠 / 钱币换算 / 交换 / 垃圾桶 / 整理 / 快速堆叠 / 老存档迁移。"""
import sys

from harness import ROOT, check_true, finish, info

sys.path.insert(0, ROOT)

from deskpet import inventory  # noqa: E402
from deskpet.inventory import Inventory  # noqa: E402


def main():
    inv = Inventory()
    check_true("初始 50 主格 + 4 钱币 + 4 弹药 + 空垃圾桶",
               len(inv.main) == 50 and len(inv.coins) == 4
               and len(inv.ammo) == 4 and inv.trash is None)
    check_true("原版槽位顺序：第 0 槽铂金、第 3 槽铜；CommonMaxStack=9999",
               inventory.COIN_IDS == ("platinum_coin", "gold_coin",
                                      "silver_coin", "copper_coin")
               and inventory.COMMON_MAX_STACK == 9999
               and inventory.ITEMS["apple"].max_stack == 9999
               and inventory.ITEMS["platinum_coin"].max_stack == 9999
               and inventory.ITEMS["copper_coin"].max_stack == 100)
    coins = Inventory()
    check_true("铜币进钱币第 3 槽", coins.add("copper_coin", 12) == 12
               and coins.coins[3] == {"id": "copper_coin", "count": 12}
               and coins.coin_value() == 12)
    check_true("银币进第 2 槽", coins.add("silver_coin", 2) == 2
               and coins.coins[2] == {"id": "silver_coin", "count": 2}
               and coins.coin_value() == 212)
    got150 = coins.add("copper_coin", 150)
    check_true("原版 DoCoins：铜币满 100 自动进位成银币（总价值 362 = 3 银 62 铜）",
               got150 == 150 and coins.coin_value() == 362
               and coins.coins[2] == {"id": "silver_coin", "count": 3}
               and coins.coins[3] == {"id": "copper_coin", "count": 62},
               str(coins.coins))
    near_full = Inventory()
    near_full.add("copper_coin", 99)
    check_true("99 铜时仍可再捡 1 铜（can_add 不再被 100 槽位卡死）",
               near_full.can_add("copper_coin", 1))
    check_true("99 铜 + 1 铜 → 1 银 0 铜",
               near_full.add("copper_coin", 1) == 1
               and near_full.coins[2] == {"id": "silver_coin", "count": 1}
               and near_full.coins[3] is None
               and near_full.coin_value() == 100,
               str(near_full.coins))
    near_full.add("silver_coin", 98)   # 1 银 + 98 银 = 99 银
    check_true("99 银 + 1 银 → 1 金（同级 100 进位）",
               near_full.add("silver_coin", 1) == 1
               and near_full.coins[1] == {"id": "gold_coin", "count": 1}
               and near_full.coins[2] is None
               and near_full.coin_value() == 10000,
               str(near_full.coins))
    near_full.add("gold_coin", 98)     # 1 金 + 98 金 = 99 金
    check_true("99 金 + 1 金 → 1 铂金（跨到最高面额）",
               near_full.add("gold_coin", 1) == 1
               and near_full.coins[0] == {"id": "platinum_coin", "count": 1}
               and near_full.coins[1] is None
               and near_full.coin_value() == 1000000,
               str(near_full.coins))
    maxed = Inventory()
    maxed.set_coin_value(inventory.MAX_COIN_VALUE)
    check_true("钱币总额到原版上限 9999999999 后拒绝继续拾取",
               not maxed.can_add("copper_coin", 1)
               and maxed.add("copper_coin", 1) == 0
               and maxed.coins[0]["count"] == 9999)
    big_pt = Inventory.add(coins, "platinum_coin", 500)
    check_true("铂金币按原版可叠到 9999（不是 100）",
               big_pt == 500 and coins.coins[0]["count"] == 500,
               str(coins.coins[0]))
    check_true("加铂金不影响原有银/铜换算（500 铂 + 3 银 62 铜）",
               coins.coins[2] == {"id": "silver_coin", "count": 3}
               and coins.coins[3] == {"id": "copper_coin", "count": 62},
               str(coins.coins))
    coins.set_coin_value(1234567)
    check_true("set_coin_value 按原版槽位/100 进制拆分：铂/金/银/铜",
               coins.coins == [
                   {"id": "platinum_coin", "count": 1},
                   {"id": "gold_coin", "count": 23},
                   {"id": "silver_coin", "count": 45},
                   {"id": "copper_coin", "count": 67},
               ] and coins.coin_value() == 1234567, str(coins.coins))
    check_true("钱币槽不接受非对应面额",
               not coins.swap(("coin", 0), ("coin", 1))
               and coins.coins[0]["id"] == "platinum_coin")
    added = inv.add("apple", 10005)
    check_true("超过单格上限自动拆成两堆", added == 10005
               and inv.main[0] == {"id": "apple", "count": 9999}
               and inv.main[1] == {"id": "apple", "count": 6})
    added2 = inv.add("apple", 3)
    check_true("新拾取优先并入已有未满堆", added2 == 3
               and inv.main[1]["count"] == 9 and inv.main[2] is None)

    full = Inventory()
    for i in range(50):
        full.main[i] = {"id": "stone", "count": 9999}
    check_true("主背包满时拒绝新种类", not full.can_add("apple", 1)
               and full.add("apple", 2) == 0)
    check_true("主背包满时同种满堆也不能再加",
               full.add("stone", 1) == 0)

    # 弹药槽
    inv.add("wooden_arrow", 75)
    check_true("木箭进弹药槽而非主背包",
               inv.ammo[0] == {"id": "wooden_arrow", "count": 75}
               and inv.count_main("wooden_arrow") == 0)
    check_true("弹药槽只接受弹药（非弹药不能换进弹药槽）",
               not inv.swap(("main", 1), ("ammo", 0))
               and inv.ammo[0]["count"] == 75 and inv.main[1]["id"] == "apple")

    # 交换 / 垃圾桶
    a = Inventory()
    a.add("apple", 3)
    a.add("stone", 5)
    check_true("主格交换", a.swap(("main", 0), ("main", 1))
               and a.main[0]["id"] == "stone" and a.main[1]["id"] == "apple")
    check_true("右键放进垃圾桶", a.move_to_trash(("main", 0))
               and a.trash["id"] == "stone" and a.main[0] is None)
    check_true("垃圾桶不参与可用库存计数", a.count("stone") == 0)
    check_true("再右键换回", a.move_to_trash(("main", 0))
               and a.main[0]["id"] == "stone" and a.trash is None)
    a.move_to_trash(("main", 1))
    old = a.clear_trash()
    check_true("关闭背包清空垃圾桶（原版行为）",
               old["id"] == "apple" and a.trash is None and a.count("apple") == 0)

    # 整理 / 快速堆叠：对齐原版 ItemSorting / QuickStacking
    b = Inventory()
    b.main[3] = {"id": "stone", "count": 40}
    b.main[7] = {"id": "apple", "count": 10}
    b.main[10] = {"id": "stone", "count": 60}
    b.main[20] = {"id": "apple", "count": 5}
    moved = b.quick_stack()
    check_true("快速堆叠：没有箱子/存钱罐时 no-op，不私自合并背包",
               moved == 0 and b.main[3]["count"] == 40
               and b.main[7]["count"] == 10
               and b.main[10]["count"] == 60 and b.main[20]["count"] == 5,
               "moved=%d" % moved)
    b.sort()
    check_true("整理保留快捷栏 0..9 不动（原版 ignore 0..9）",
               b.main[3] == {"id": "stone", "count": 40}
               and b.main[7] == {"id": "apple", "count": 10},
               str((b.main[3], b.main[7])))
    check_true("整理只排 10..49：食物在材料前且同类合堆",
               b.main[10]["id"] == "apple" and b.main[10]["count"] == 5
               and b.main[11]["id"] == "stone" and b.main[11]["count"] == 60
               and b.main[12] is None, str(b.main[10:13]))
    b.coins[0] = {"id": "platinum_coin", "count": 1}
    b.coins[2] = {"id": "silver_coin", "count": 3}
    b.coins[3] = {"id": "copper_coin", "count": 250}
    b.sort()
    check_true("整理按原版 SortCoins 重拆钱币槽（铂/金/银/铜顺序）",
               b.coins == [{"id": "platinum_coin", "count": 1}, None,
                           {"id": "silver_coin", "count": 5},
                           {"id": "copper_coin", "count": 50}],
               str(b.coins))

    # 存档 / 老存档迁移
    state = {"inventory": a.to_state()}
    restored = Inventory.from_state(state)
    check_true("inventory 存档往返无损失",
               restored.main[0] == {"id": "stone", "count": 5}
               and restored.trash is None)
    old_state = {"coins": 205, "apples": 4, "fish": 2, "crates": 1,
                 "stones": 3, "ores": 5, "tombstones": 1}
    mig = Inventory.from_state(old_state, legacy=old_state)
    check_true("老存档整数字段迁移进背包（含 205 铜 = 2 银 5 铜）",
               mig.count_main("apple") == 4 and mig.count_main("bass") == 2
               and mig.count_main("crate") == 1
               and mig.count_main("stone") == 3
               and mig.count_main("copper_ore") == 5
               and mig.count_main("tombstone") == 1
               and mig.coins[2]["count"] == 2 and mig.coins[3]["count"] == 5
               and mig.coin_value() == 205, str(mig.coins))
    # 旧存档（铜币在第 0 格）自动迁移到原版铂→铜槽位
    legacy_inv = Inventory.from_state({"inventory": {
        "main": [], "coins": [{"id": "copper_coin", "count": 5},
                              {"id": "silver_coin", "count": 2},
                              {"id": "gold_coin", "count": 1},
                              {"id": "platinum_coin", "count": 3}],
        "ammo": []}})
    check_true("旧版铜→铂槽位存档迁移为铂→铜",
               legacy_inv.coins[0] == {"id": "platinum_coin", "count": 3}
               and legacy_inv.coins[1] == {"id": "gold_coin", "count": 1}
               and legacy_inv.coins[2] == {"id": "silver_coin", "count": 2}
               and legacy_inv.coins[3] == {"id": "copper_coin", "count": 5},
               str(legacy_inv.coins))
    check_true("存档写入 coin_layout 版本，往返不重排",
               restored.to_state().get("coin_layout") == inventory.COIN_LAYOUT_VERSION)
    check_true("坏 inventory JSON 自动回退旧计数迁移",
               Inventory.from_state({"inventory": {"main": "bad"},
                                     "apples": 2}, legacy={"apples": 2})
               .count_main("apple") == 2)
    # 非法槽内容清洗
    dirty = Inventory.from_state({"inventory": {
        "main": [{"id": "unknown", "count": 5},
                 {"id": "apple", "count": -3},
                 {"id": "apple", "count": 99999}],
        "coins": [{"id": "gold_coin", "count": 5}, None, None, None],
        "coin_layout": inventory.COIN_LAYOUT_VERSION,
        "ammo": [{"id": "stone", "count": 2}],
        "trash": {"id": "apple", "count": 1},
    }})
    check_true("未知物品 / 负数 / 超上限 / 错槽位都被清洗",
               dirty.main[0] is None and dirty.main[1] is None
               and dirty.main[2]["count"] == 9999
               and dirty.coins[0] is None and dirty.ammo[0] is None
               and dirty.trash == {"id": "apple", "count": 1},
               str((dirty.main[:3], dirty.coins, dirty.ammo, dirty.trash)))

    # 监听
    calls = []
    inv2 = Inventory()
    cb = lambda: calls.append(1)  # noqa: E731
    inv2.add_listener(cb)
    inv2.add("apple", 1)
    inv2.remove("apple", 1)
    inv2.remove_listener(cb)
    inv2.add("apple", 1)
    check_true("变更会通知 UI 监听器且可注销", len(calls) == 2)


main()
sys.exit(finish())