# -*- coding: utf-8 -*-
"""原版背包数据模型：10×5 主背包 + 4 钱币槽 + 4 弹药槽 + 垃圾桶。

布局、堆叠与槽位语义对齐《泰拉瑞亚》1.4.5.8：

* 主背包 50 格（`Main.DrawInventory` 的 10×5），钱币 / 弹药各 4 格；
* 原版 `Item.CommonMaxStack = 9999`，钱币另外是 100 上限；
* 铜 / 银 / 金 / 铂金按 100 进制：1 银 = 100 铜，1 金 = 100 银，
  1 铂金 = 100 金（`Utils.CoinsSplit` / `CoinsCombineStacks`）；
* 垃圾桶只保留 1 格，关闭背包时清空（原版行为）；
* 左键选中槽位再点另一格 = 交换；右键把物品放进垃圾桶 / 从垃圾桶换回；
* 「整理」合并同类堆叠并按类别排序；「快速堆叠」把分散的同种堆叠并到已有堆里。

所有读写都走本模块，UI 只负责把 `main/coins/ammo/trash` 画出来并调用这些方法。
"""
from __future__ import annotations

from dataclasses import dataclass

from deskpet import paths

MAIN_SIZE = 50
COIN_SIZE = 4
AMMO_SIZE = 4

GROUP_MAIN = "main"
GROUP_COIN = "coin"
GROUP_AMMO = "ammo"
GROUP_TRASH = "trash"

# 原版 Item.CommonMaxStack（Terraria/Item.cs L85）
COMMON_MAX_STACK = 9999
# 原版钱币堆叠上限（Item.cs 钱币 SetDefaults: maxStack = 100）
COIN_MAX_STACK = 100

COIN_IDS = ("copper_coin", "silver_coin", "gold_coin", "platinum_coin")
COIN_VALUES = {
    "copper_coin": 1,
    "silver_coin": 100,
    "gold_coin": 10000,
    "platinum_coin": 1000000,
}
COIN_SLOT_BY_ID = {item_id: idx for idx, item_id in enumerate(COIN_IDS)}
AMMO_IDS = ("wooden_arrow",)

_CATEGORY_ORDER = {
    "weapon": 0,
    "tool": 1,
    "ammo": 2,
    "armor": 3,
    "food": 4,
    "material": 5,
    "misc": 6,
    "coin": 7,
}


@dataclass(frozen=True)
class ItemDef:
    id: str
    name: str
    texture: str
    max_stack: int = COMMON_MAX_STACK
    category: str = "misc"
    group: str = GROUP_MAIN


ITEMS: dict[str, ItemDef] = {
    "apple": ItemDef("apple", "苹果", paths.APPLE, category="food"),
    "bass": ItemDef("bass", "鲈鱼", paths.BASS, category="food"),
    "crate": ItemDef("crate", "木匣", paths.WOODEN_CRATE, max_stack=99,
                     category="misc"),
    "stone": ItemDef("stone", "石块", paths.STONE_BLOCK, category="material"),
    "copper_ore": ItemDef("copper_ore", "铜矿", paths.COPPER_ORE,
                          category="material"),
    "wood": ItemDef("wood", "木材", paths.WOOD_ITEM, category="material"),
    "tombstone": ItemDef("tombstone", "墓碑", paths.TOMBSTONE_ITEM,
                         category="misc"),
    "wooden_arrow": ItemDef("wooden_arrow", "木箭", paths.WOODEN_ARROW,
                            group=GROUP_AMMO, category="ammo"),
    "copper_coin": ItemDef("copper_coin", "铜币", paths.COPPER_COIN,
                           max_stack=COIN_MAX_STACK, group=GROUP_COIN,
                           category="coin"),
    "silver_coin": ItemDef("silver_coin", "银币", paths.SILVER_COIN,
                           max_stack=COIN_MAX_STACK, group=GROUP_COIN,
                           category="coin"),
    "gold_coin": ItemDef("gold_coin", "金币", paths.GOLD_COIN,
                         max_stack=COIN_MAX_STACK, group=GROUP_COIN,
                         category="coin"),
    "platinum_coin": ItemDef("platinum_coin", "铂金币", paths.PLATINUM_COIN,
                             max_stack=COIN_MAX_STACK, group=GROUP_COIN,
                             category="coin"),
}

# 掉落物 kind → (物品 id, 数量)。墓碑 11 种样式进背包统一记成「墓碑」，
# 与旧存档 tombstones 计数兼容。
LOOT_ITEM = {
    "coin": ("copper_coin", 1),
    "coin_silver": ("silver_coin", 1),
    "coin_gold": ("gold_coin", 1),
    "apple": ("apple", 1),
    "fish": ("bass", 1),
    "crate": ("crate", 1),
    "stone": ("stone", 1),
    "copper_ore": ("copper_ore", 1),
    "tombstone": ("tombstone", 1),
}
for _i in range(1, 11):
    LOOT_ITEM["tombstone_%d" % _i] = ("tombstone", 1)


def item_def(item_id: str) -> ItemDef | None:
    return ITEMS.get(str(item_id or ""))


def _slot(item_id: str, count: int) -> dict | None:
    if count <= 0 or item_id not in ITEMS:
        return None
    return {"id": item_id, "count": int(count)}


def _parse_slots(raw, size: int, allowed: set[str] | None = None):
    out = [None] * size
    if not isinstance(raw, (list, tuple)):
        return out
    for i, entry in enumerate(raw[:size]):
        if not isinstance(entry, dict):
            continue
        item_id = entry.get("id")
        if item_id not in ITEMS:
            continue
        if allowed is not None and item_id not in allowed:
            continue
        try:
            count = int(entry.get("count", 0))
        except (TypeError, ValueError, OverflowError):
            continue
        if count <= 0:
            continue
        cap = ITEMS[item_id].max_stack
        out[i] = {"id": item_id, "count": min(count, cap)}
    return out


class Inventory:
    """玩家背包。所有变更都通过方法完成，变更后通知监听者（UI 刷新）。"""

    def __init__(self, main=None, coins=None, ammo=None, trash=None):
        self.main: list[dict | None] = self._clean_list(main, MAIN_SIZE)
        self.coins: list[dict | None] = self._clean_coin_list(coins)
        self.ammo: list[dict | None] = _parse_slots(
            ammo, AMMO_SIZE, allowed=set(AMMO_IDS))
        self.trash: dict | None = self._clean_trash(trash)
        self._listeners = []

    # ---------------- 清洗 / 存档 ---------------- #
    @staticmethod
    def _clean_list(raw, size):
        return _parse_slots(raw, size)

    @staticmethod
    def _clean_coin_list(raw):
        out = [None] * COIN_SIZE
        if not isinstance(raw, (list, tuple)):
            return out
        for i, entry in enumerate(raw[:COIN_SIZE]):
            if not isinstance(entry, dict):
                continue
            item_id = entry.get("id")
            if COIN_SLOT_BY_ID.get(item_id) != i:
                continue
            try:
                count = int(entry.get("count", 0))
            except (TypeError, ValueError, OverflowError):
                continue
            if count > 0:
                out[i] = {"id": item_id, "count": min(count, COIN_MAX_STACK)}
        return out

    @staticmethod
    def _clean_trash(raw):
        if not isinstance(raw, dict):
            return None
        parsed = _parse_slots([raw], 1)[0]
        return parsed

    @classmethod
    def from_state(cls, state, legacy: dict | None = None):
        """从存档恢复。没有 inventory 字段时按旧计数迁移，不丢老存档物品。"""
        raw = state.get("inventory") if isinstance(state, dict) else None
        if isinstance(raw, dict) and isinstance(raw.get("main"), (list, tuple)):
            return cls(raw.get("main"), raw.get("coins"), raw.get("ammo"),
                       raw.get("trash"))
        inv = cls()
        legacy = legacy or {}
        for item_id, key in (("apple", "apples"), ("bass", "fish"),
                             ("crate", "crates"), ("stone", "stones"),
                             ("copper_ore", "ores"),
                             ("tombstone", "tombstones")):
            try:
                n = int(legacy.get(key, 0) or 0)
            except (TypeError, ValueError, OverflowError):
                n = 0
            if n > 0:
                inv.add(item_id, n)
        try:
            inv.set_coin_value(int(legacy.get("coins", 0) or 0))
        except (TypeError, ValueError, OverflowError):
            pass
        return inv

    def to_state(self) -> dict:
        return {
            "main": [dict(s) if s else None for s in self.main],
            "coins": [dict(s) if s else None for s in self.coins],
            "ammo": [dict(s) if s else None for s in self.ammo],
            "trash": dict(self.trash) if self.trash else None,
        }

    # ---------------- 监听（UI 自动刷新） ---------------- #
    def add_listener(self, fn):
        if callable(fn) and fn not in self._listeners:
            self._listeners.append(fn)

    def remove_listener(self, fn):
        try:
            self._listeners.remove(fn)
        except ValueError:
            pass

    def _changed(self):
        for fn in list(self._listeners):
            try:
                fn()
            except Exception:
                pass

    # ---------------- 槽位访问 ---------------- #
    def _group_list(self, group):
        if group == GROUP_MAIN:
            return self.main
        if group == GROUP_COIN:
            return self.coins
        if group == GROUP_AMMO:
            return self.ammo
        return None

    def get_slot(self, ref):
        if not ref:
            return None
        group, idx = ref
        if group == GROUP_TRASH:
            return self.trash
        arr = self._group_list(group)
        if arr is None or not isinstance(idx, int) or not (0 <= idx < len(arr)):
            return None
        return arr[idx]

    def set_slot(self, ref, value):
        group, idx = ref
        if group == GROUP_TRASH:
            self.trash = value
            self._changed()
            return
        arr = self._group_list(group)
        if arr is None or not (0 <= idx < len(arr)):
            return
        arr[idx] = value
        self._changed()

    def all_refs(self):
        refs = [(GROUP_MAIN, i) for i in range(MAIN_SIZE)]
        refs += [(GROUP_COIN, i) for i in range(COIN_SIZE)]
        refs += [(GROUP_AMMO, i) for i in range(AMMO_SIZE)]
        refs.append((GROUP_TRASH, 0))
        return refs

    # ---------------- 数量 / 堆叠 ---------------- #
    def count(self, item_id: str) -> int:
        total = 0
        for arr in (self.main, self.coins, self.ammo):
            for s in arr:
                if s and s.get("id") == item_id:
                    total += int(s.get("count", 0))
        return total

    def count_main(self, item_id: str) -> int:
        return sum(int(s.get("count", 0)) for s in self.main
                   if s and s.get("id") == item_id)

    def _add_to_group(self, arr, item_id, count, *, fixed_index=None):
        d = ITEMS[item_id]
        cap = d.max_stack
        left = int(count)
        if left <= 0:
            return 0
        added = 0
        # 1) 先并到已有未满堆叠（原版拾取优先塞已有堆）
        if fixed_index is not None:
            indices = [fixed_index]
        else:
            indices = range(len(arr))
        for i in indices:
            if left <= 0:
                break
            s = arr[i]
            if s and s.get("id") == item_id and s["count"] < cap:
                take = min(left, cap - s["count"])
                s["count"] += take
                left -= take
                added += take
        # 2) 再放进空槽（钱币是固定面额槽，只能填自己那一格）
        if left > 0 and fixed_index is not None and arr[fixed_index] is None:
            take = min(left, cap)
            arr[fixed_index] = {"id": item_id, "count": take}
            left -= take
            added += take
        if left > 0 and fixed_index is None:
            for i, s in enumerate(arr):
                if left <= 0:
                    break
                if s is None:
                    take = min(left, cap)
                    arr[i] = {"id": item_id, "count": take}
                    left -= take
                    added += take
        return added

    def can_add(self, item_id: str, count: int = 1) -> bool:
        d = ITEMS.get(item_id)
        if d is None or count <= 0:
            return False
        if d.group == GROUP_COIN:
            i = COIN_SLOT_BY_ID[item_id]
            s = self.coins[i]
            room = COIN_MAX_STACK - (s["count"] if s else 0)
            return room >= min(count, COIN_MAX_STACK)
        target = self.ammo if d.group == GROUP_AMMO else self.main
        room = 0
        for s in target:
            if s is None:
                room += d.max_stack
            elif s.get("id") == item_id:
                room += max(0, d.max_stack - s["count"])
            if room >= count:
                return True
        return room >= count

    def add(self, item_id: str, count: int = 1) -> int:
        """加入物品，返回实际放进背包的数量（背包满时可能少于 count）。"""
        d = ITEMS.get(item_id)
        if d is None:
            return 0
        try:
            n = int(count)
        except (TypeError, ValueError, OverflowError):
            return 0
        if n <= 0:
            return 0
        if d.group == GROUP_COIN:
            i = COIN_SLOT_BY_ID[item_id]
            added = self._add_to_group(self.coins, item_id, n, fixed_index=i)
        elif d.group == GROUP_AMMO:
            added = self._add_to_group(self.ammo, item_id, n)
        else:
            added = self._add_to_group(self.main, item_id, n)
        if added:
            self._changed()
        return added

    def remove(self, item_id: str, count: int = 1) -> int:
        """从背包扣除物品，返回实际扣掉的数量（不足则尽量扣）。"""
        try:
            left = int(count)
        except (TypeError, ValueError, OverflowError):
            return 0
        if left <= 0:
            return 0
        removed = 0
        # 垃圾桶里的东西不算可用库存，不参与扣除
        for arr in (self.main, self.ammo, self.coins):
            for i, s in enumerate(arr):
                if left <= 0:
                    break
                if not s or s.get("id") != item_id:
                    continue
                take = min(left, int(s.get("count", 0)))
                s["count"] -= take
                left -= take
                removed += take
                if s["count"] <= 0:
                    arr[i] = None
        if removed:
            self._changed()
        return removed

    # ---------------- 钱币换算（原版 100 进制） ---------------- #
    def coin_value(self) -> int:
        total = 0
        for s in self.coins:
            if s:
                total += COIN_VALUES.get(s["id"], 0) * int(s.get("count", 0))
        return total

    def set_coin_value(self, value: int):
        """按铜币总额重填四格钱币槽（从大面额往下贪心，每格最多 100）。"""
        try:
            v = max(0, int(value))
        except (TypeError, ValueError, OverflowError):
            v = 0
        self.coins = [None] * COIN_SIZE
        for i in range(COIN_SIZE - 1, -1, -1):
            item_id = COIN_IDS[i]
            unit = COIN_VALUES[item_id]
            n = min(COIN_MAX_STACK, v // unit)
            if n > 0:
                self.coins[i] = {"id": item_id, "count": int(n)}
                v -= n * unit
        self._changed()

    def sync_legacy(self, pet):
        """把旧计数门面（pet.coins/apples/...）和背包保持同一份数据。"""
        # 旧字段都是 property 转发到本背包，这里无需复制；保留方法给门面调用。
        return True

    # ---------------- 交换 / 垃圾桶 ---------------- #
    def swap(self, ref_a, ref_b):
        """交换两个槽位；相同槽位不做事。空槽也能换（等于移动）。"""
        if ref_a == ref_b:
            return False
        a = self.get_slot(ref_a)
        b = self.get_slot(ref_b)
        # 槽位规则：钱币槽只能放对应面额；弹药槽只放弹药；垃圾桶通吃
        if not self._slot_accepts(ref_a, b) or not self._slot_accepts(ref_b, a):
            return False
        self._write_raw(ref_a, b)
        self._write_raw(ref_b, a)
        self._changed()
        return True

    @staticmethod
    def _slot_accepts(ref, slot):
        if slot is None:
            return True
        d = ITEMS.get(slot.get("id"))
        if d is None:
            return False
        group, idx = ref
        if group == GROUP_TRASH:
            return True
        if group == GROUP_COIN:
            return COIN_SLOT_BY_ID.get(d.id) == idx
        if group == GROUP_AMMO:
            return d.group == GROUP_AMMO
        # 主背包：原版允许把弹药/钱币放主背包，但四格钱币槽保持面额专用
        return d.group in (GROUP_MAIN, GROUP_AMMO, GROUP_COIN)

    def _write_raw(self, ref, value):
        group, idx = ref
        if group == GROUP_TRASH:
            self.trash = value
            return
        arr = self._group_list(group)
        if arr is not None and 0 <= idx < len(arr):
            arr[idx] = value

    def move_to_trash(self, ref):
        """右键槽位：与垃圾桶交换（垃圾桶已有物品则换回该槽）。"""
        if ref[0] == GROUP_TRASH:
            return False
        if self.get_slot(ref) is None and self.trash is None:
            return False
        return self.swap(ref, (GROUP_TRASH, 0))

    def clear_trash(self):
        """关闭背包时清空垃圾桶（原版行为），返回被删掉的槽内容。"""
        old = self.trash
        self.trash = None
        if old is not None:
            self._changed()
        return old

    # ---------------- 整理 / 快速堆叠 ---------------- #
    @staticmethod
    def _merge_group(arr):
        """把同种物品的未满堆叠并到靠前的堆里，返回合并的件数。"""
        moved = 0
        for i, s in enumerate(arr):
            if not s:
                continue
            d = ITEMS.get(s["id"])
            if d is None:
                continue
            cap = d.max_stack
            for j in range(i + 1, len(arr)):
                t = arr[j]
                if not t or t.get("id") != s["id"]:
                    continue
                room = cap - s["count"]
                if room <= 0:
                    break
                take = min(room, t["count"])
                s["count"] += take
                t["count"] -= take
                moved += take
                if t["count"] <= 0:
                    arr[j] = None
        return moved

    def quick_stack(self) -> int:
        """快速堆叠：把分散的同类堆叠并到一起（没有箱子时的等价整理）。

        原版按钮在有附近箱子时把物品送进箱子；桌宠没有箱子系统，
        因此只做背包内的同类合并，不改变槽位顺序、不丢物品。
        """
        moved = 0
        moved += self._merge_group(self.main)
        moved += self._merge_group(self.ammo)
        moved += self._merge_group(self.coins)
        if moved:
            self._changed()
        return moved

    def sort(self) -> bool:
        """整理：合并同类堆叠，按原版物品类别顺序稳定排序。"""
        # 先收集主背包所有内容，按类别 + 物品 id 排序
        entries = []
        for idx, s in enumerate(self.main):
            if s:
                entries.append((idx, s["id"], int(s["count"])))
        if not entries and not any(self.main):
            return False
        # 统计每种物品总数，重新按上限切堆
        totals: dict[str, int] = {}
        for _idx, item_id, count in entries:
            totals[item_id] = totals.get(item_id, 0) + count
        ordered_ids = sorted(
            totals,
            key=lambda iid: (_CATEGORY_ORDER.get(ITEMS[iid].category, 99),
                             ITEMS[iid].name, iid))
        new_main = []
        for item_id in ordered_ids:
            left = totals[item_id]
            cap = ITEMS[item_id].max_stack
            while left > 0 and len(new_main) < MAIN_SIZE:
                take = min(cap, left)
                new_main.append({"id": item_id, "count": take})
                left -= take
        new_main.extend([None] * (MAIN_SIZE - len(new_main)))
        changed = new_main != self.main
        self.main = new_main
        # 钱币 / 弹药各自按固定槽位合并，不跨槽移动
        merged = self._merge_group(self.coins) + self._merge_group(self.ammo)
        if changed or merged:
            self._changed()
        return changed or merged > 0

    def is_empty(self) -> bool:
        return not any(self.main) and not any(self.coins) and not any(self.ammo)


def legacy_counts(inv: Inventory) -> dict:
    """背包 → 旧存档整数字段，保持向后兼容。"""
    return {
        "coins": inv.coin_value(),
        "apples": inv.count_main("apple"),
        "fish": inv.count_main("bass"),
        "crates": inv.count_main("crate"),
        "stones": inv.count_main("stone"),
        "ores": inv.count_main("copper_ore"),
        "tombstones": inv.count_main("tombstone"),
    }