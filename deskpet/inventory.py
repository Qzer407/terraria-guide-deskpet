# -*- coding: utf-8 -*-
"""原版背包数据模型：10×5 主背包 + 4 钱币槽 + 4 弹药槽 + 垃圾桶。

布局、堆叠与槽位语义对齐《泰拉瑞亚》1.4.5.8：

* 主背包 50 格（`Main.DrawInventory` 的 10×5），钱币 / 弹药各 4 格；
* 原版 `Item.CommonMaxStack = 9999`，钱币另外是 100 上限；
* 铜 / 银 / 金 / 铂金按 100 进制：1 银 = 100 铜，1 金 = 100 银，
  1 铂金 = 100 金（`Utils.CoinsSplit` / `CoinsCombineStacks`）；
* 垃圾桶只保留 1 格，关闭背包时清空（原版行为）；
* 左键选中槽位再点另一格 = 交换；右键把物品放进垃圾桶 / 从垃圾桶换回；
* 「整理」：原版 ItemSorting.SortInventory()——保留快捷栏 0..9 不动，
  只整理主背包 10..49，并把钱币/弹药各自归并进 50..57 的专用槽；
  原版「快速堆叠」是把物品送到附近箱子/存钱罐，桌宠没有箱子时不吞物品（no-op）。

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
# 原版快捷栏 10 格（Main.hotbar = inventory[0..9] 的前 10 格）
HOTBAR_SIZE = 10
# 初始武器：先按顺序摆在快捷栏 1/2/3 格，之后玩家自己拖动换位不再重置
STARTER_HOTBAR = ("copper_shortsword", "wooden_bow", "finch_staff")
HOTBAR_LAYOUT_VERSION = 2

# 原版槽位 50..53 从上到下是铂金/金/银/铜（ItemSorting.SortCoins: 铂金先填 50）。
COIN_IDS = ("platinum_coin", "gold_coin", "silver_coin", "copper_coin")
COIN_VALUES = {
    "copper_coin": 1,
    "silver_coin": 100,
    "gold_coin": 10000,
    "platinum_coin": 1000000,
}
# 铜/银/金 maxStack=100；铂金在 Item.cs case 74 没覆写 maxStack，走 CommonMaxStack=9999。
PLATINUM_MAX_STACK = COMMON_MAX_STACK
# 原版 Utils.CoinsCombineStacks 的总额上限（9999 铂 + 99 金 + 99 银 + 99 铜）。
MAX_COIN_VALUE = 9999999999
COIN_LAYOUT_VERSION = "terraria_slots_v1"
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
    # 原版 ItemID 27 / Lang「橡实」，森林树底部 50% 掉落
    "acorn": ItemDef("acorn", "橡实", paths.ACORN, category="material"),
    "tombstone": ItemDef("tombstone", "墓碑", paths.TOMBSTONE_ITEM,
                         category="misc"),
    "wooden_arrow": ItemDef("wooden_arrow", "木箭", paths.WOODEN_ARROW,
                            group=GROUP_AMMO, category="ammo"),
    # 原版 ItemID 4281 / Lang ItemName.BabyBirdStaff 简中「雀杖」
    "finch_staff": ItemDef("finch_staff", "雀杖", paths.FINCH_STAFF,
                           max_stack=1, category="weapon"),
    # 原版 ItemID 3507 铜短剑 / 简体中文 Lang ItemName.CopperShortsword「铜短剑」。
    # 游戏内官方简中名是「铜短剑」，用户口头说的“短铜剑”即这把。
    "copper_shortsword": ItemDef("copper_shortsword", "铜短剑",
                                 paths.COPPER_SHORTSWORD, max_stack=1,
                                 category="weapon"),
    # 原版 ItemID 3480 Wooden Bow（width=14, height=32, maxStack=1）
    "wooden_bow": ItemDef("wooden_bow", "木弓", paths.WOODEN_BOW,
                          max_stack=1, category="weapon"),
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
                             max_stack=PLATINUM_MAX_STACK, group=GROUP_COIN,
                             category="coin"),
}

# 掉落物 kind → (物品 id, 数量)。墓碑 11 种样式进背包统一记成「墓碑」，
# 与旧存档 tombstones 计数兼容。
LOOT_ITEM = {
    "coin": ("copper_coin", 1),
    "coin_silver": ("silver_coin", 1),
    "coin_gold": ("gold_coin", 1),
    "apple": ("apple", 1),
    "wood": ("wood", 1),
    "acorn": ("acorn", 1),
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
        # 当前选中的快捷栏格（0..9，对应 main[0..9]）；1/2/3 键切换
        self.selected: int = 0
        # 初始武器已经摆进快捷栏的版本；2 起不再重复调整玩家自己摆好的位置
        self.layout_version: int = 0
        # 鼠标上「拿着」的那一堆物品（原版 Main.mouseItem）；只在背包打开期间存在
        self.held: dict | None = None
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
                cap = ITEMS[item_id].max_stack
                out[i] = {"id": item_id, "count": min(count, cap)}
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
            coin_raw = raw.get("coins")
            if (isinstance(coin_raw, (list, tuple))
                    and raw.get("coin_layout") != COIN_LAYOUT_VERSION):
                # 旧版桌宠把铜币放第 0 格；迁移到原版槽位顺序（铂金 0 → 铜 3）。
                remapped = [None] * COIN_SIZE
                if len(coin_raw) == 4 and not any(
                        isinstance(e, dict) and e.get("id") in COIN_SLOT_BY_ID
                        and COIN_SLOT_BY_ID[e["id"]] == i
                        for i, e in enumerate(coin_raw)):
                    # 明确是旧顺序 [铜, 银, 金, 铂]
                    for old_i, e in enumerate(coin_raw):
                        if isinstance(e, dict):
                            remapped[3 - old_i] = e
                    coin_raw = remapped
            inv = cls(raw.get("main"), coin_raw, raw.get("ammo"),
                       raw.get("trash"))
            inv.selected = cls._clamp_selected(raw.get("selected", 0))
            try:
                inv.layout_version = int(raw.get("layout_version", 0) or 0)
            except (TypeError, ValueError, OverflowError):
                inv.layout_version = 0
            return inv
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
            "coin_layout": COIN_LAYOUT_VERSION,
            "ammo": [dict(s) if s else None for s in self.ammo],
            "trash": dict(self.trash) if self.trash else None,
            "selected": int(self.selected),
            "layout_version": int(self.layout_version),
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
            # 原版拾取钱币按总价值合并：达到 100 铜 / 100 银 / 100 金自动进位，
            # 不能只看某个面额槽是否已经 100（Player.DoCoins / Utils.CoinsSplit）。
            unit = COIN_VALUES[item_id]
            room_units = (MAX_COIN_VALUE - self.coin_value()) // unit
            return room_units >= min(int(count), d.max_stack)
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
            # 原版 DoCoins：铜/银/金满 100 自动进位成 1 枚高一级钱币。
            # 以铜币总价值为唯一口径重算四格，避免「铜币叠到 100 就捡不起来」。
            old_total = self.coin_value()
            unit = COIN_VALUES[item_id]
            add_n = min(n, max(0, (MAX_COIN_VALUE - old_total) // unit))
            if add_n <= 0:
                return 0
            self.coins = self._coins_split(old_total + add_n * unit)
            added = add_n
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

    @staticmethod
    def _coins_split(value: int) -> list:
        """原版 Utils.CoinsSplit：100 进制取位（铜/银/金 0..99，铂 0..9999）。

        与原版 `CoinsCombineStacks` 一样把总额夹在 9999999999 以内。
        """
        try:
            v = max(0, min(MAX_COIN_VALUE, int(value)))
        except (TypeError, ValueError, OverflowError):
            v = 0
        out = [None] * COIN_SIZE
        # COIN_IDS 顺序 铂(0), 金(1), 银(2), 铜(3)
        pt = min(PLATINUM_MAX_STACK, v // 1000000)
        if pt > 0:
            out[0] = {"id": "platinum_coin", "count": int(pt)}
        v %= 1000000
        gold = (v // 10000) % 100
        if gold > 0:
            out[1] = {"id": "gold_coin", "count": int(gold)}
        v %= 10000
        silver = (v // 100) % 100
        if silver > 0:
            out[2] = {"id": "silver_coin", "count": int(silver)}
        v %= 100
        if v > 0:
            out[3] = {"id": "copper_coin", "count": int(v)}
        return out

    def set_coin_value(self, value: int):
        """按铜币总额重填四格钱币槽（原版槽位 0 铂 → 3 铜）。"""
        self.coins = self._coins_split(value)
        self._changed()

    def sync_legacy(self, pet):
        """把旧计数门面（pet.coins/apples/...）和背包保持同一份数据。"""
        # 旧字段都是 property 转发到本背包，这里无需复制；保留方法给门面调用。
        return True

    # ---------------- 快捷栏（原版 Main.hotbar = main[0..9]） ---------------- #
    @staticmethod
    def _clamp_selected(value) -> int:
        try:
            idx = int(value)
        except (TypeError, ValueError, OverflowError):
            return 0
        return max(0, min(HOTBAR_SIZE - 1, idx))

    def select_hotbar(self, index) -> bool:
        """切换当前快捷栏格（1..0 键 → main[0..9]）。变了才通知监听者。"""
        idx = self._clamp_selected(index)
        if idx == self.selected:
            return False
        self.selected = idx
        self._changed()
        return True

    def selected_slot(self):
        return self.main[self.selected] if 0 <= self.selected < HOTBAR_SIZE else None

    def selected_item_id(self) -> str | None:
        slot = self.selected_slot()
        return slot.get("id") if slot else None

    def select_item_id(self, item_id: str) -> bool:
        """像玩家按 1..0 一样把快捷栏切到指定物品（AI 自动换武器用）。"""
        for i in range(HOTBAR_SIZE):
            slot = self.main[i]
            if slot and slot.get("id") == item_id and int(slot.get("count", 0)) > 0:
                self.select_hotbar(i)
                return True
        return False

    def ensure_starter_kit(self) -> bool:
        """老档补发初始武器并把「铜短剑 / 木弓 / 雀杖」摆到快捷栏 1/2/3。

        只在 layout_version 低于当前版本时做一次；之后玩家怎么拖都由玩家决定。
        """
        if self.layout_version >= HOTBAR_LAYOUT_VERSION:
            return False
        changed = False
        missing = False
        for item_id in STARTER_HOTBAR:
            if item_id in ITEMS and self.count_main(item_id) <= 0:
                if self.add(item_id, 1) > 0:
                    changed = True
                else:
                    missing = True
        for target, item_id in enumerate(STARTER_HOTBAR):
            if target >= MAIN_SIZE or item_id not in ITEMS:
                continue
            cur = self.main[target]
            if cur and cur.get("id") == item_id:
                continue
            idx = None
            for i in range(target + 1, MAIN_SIZE):
                s = self.main[i]
                if s and s.get("id") == item_id:
                    idx = i
                    break
            if idx is None:
                continue
            self.main[target], self.main[idx] = self.main[idx], self.main[target]
            changed = True
        self.layout_version = HOTBAR_LAYOUT_VERSION
        if missing:
            # 背包满到发不下初始武器：不记版本，清出空间后下次启动还会补
            self.layout_version = 0
            changed = True
        if changed:
            self._changed()
        return changed

    # ---------------- 鼠标拿起 / 放下（原版 ItemSlot 左/右键） ---------------- #
    def left_click(self, ref):
        """原版 ItemSlot.LeftClick（背包 / 钱币 / 弹药 / 垃圾桶通用）。

        空手：整堆拿起到鼠标；手持时点空格/同类：放下或合并到上限；
        点不同物品：交换（槽位拒绝该物品时不动）。返回 `(ok, notice)`。
        """
        if ref is None:
            return False, ""
        slot = self.get_slot(ref)
        held = self.held
        if held is None:
            if slot is None:
                return False, ""
            self.held = {"id": slot["id"], "count": int(slot["count"])}
            self._write_raw(ref, None)
            self._changed()
            return True, ""
        # 手里拿着东西
        if ref[0] == GROUP_TRASH:
            old = self.trash
            self.trash = {"id": held["id"], "count": int(held["count"])}
            self.held = ({"id": old["id"], "count": int(old["count"])}
                         if old else None)
            self._changed()
            return True, ""
        if not self._slot_accepts(ref, held):
            return False, "这个槽位不能放该物品"
        if slot is None:
            self._write_raw(ref, {"id": held["id"], "count": int(held["count"])})
            self.held = None
            self._changed()
            return True, ""
        if slot.get("id") == held.get("id"):
            cap = min(ITEMS[slot["id"]].max_stack, ITEMS[held["id"]].max_stack)
            total = int(slot["count"]) + int(held["count"])
            take = min(cap, total)
            rem = total - take
            slot["count"] = take
            self.held = ({"id": held["id"], "count": rem} if rem > 0 else None)
            self._changed()
            return True, ""
        # 不同物品：交换（旧槽物品到鼠标上）
        self._write_raw(ref, {"id": held["id"], "count": int(held["count"])})
        self.held = {"id": slot["id"], "count": int(slot["count"])}
        self._changed()
        return True, ""

    def right_click(self, ref):
        """原版 ItemSlot.RightClick：从槽位拿 1 个到鼠标（右键按住会连续拿）。

        空手点一堆 → 拿 1 个；手里已有同类且未满 → 再拿 1 个叠上去；
        垃圾桶（context 6）右键无效；手里是别的物品也不能放一个（原版右键不负责放）。
        """
        if ref is None or ref[0] == GROUP_TRASH:
            return False, ""
        slot = self.get_slot(ref)
        if slot is None:
            return False, ""
        held = self.held
        if held is not None and held.get("id") != slot.get("id"):
            return False, ""
        cap = ITEMS[slot["id"]].max_stack
        if held is not None and int(held.get("count", 0)) >= cap:
            return False, ""
        if int(slot.get("count", 0)) <= 0:
            return False, ""
        if held is None:
            self.held = {"id": slot["id"], "count": 1}
        else:
            self.held = {"id": slot["id"], "count": int(held["count"]) + 1}
        slot["count"] = int(slot["count"]) - 1
        if slot["count"] <= 0:
            self._write_raw(ref, None)
        self._changed()
        return True, ""

    def return_held(self) -> int:
        """关闭背包时把鼠标上的物品放回背包，返回没能放下的数量。"""
        held = self.held
        if not held:
            self.held = None
            return 0
        n = int(held.get("count", 0))
        item_id = held.get("id")
        self.held = None
        added = self.add(item_id, n) if item_id in ITEMS and n > 0 else 0
        if added < n:
            # 背包实在塞不下：原版会掉在脚边，这里至少不丢，放回鼠标状态由调用方处理
            self.held = {"id": item_id, "count": n - added}
            self._changed()
            return n - added
        self._changed()
        return 0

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

    # ---------------- 整理 / 快速堆叠（对齐原版 ItemSorting） ---------------- #
    def quick_stack(self) -> int:
        """原版 QuickStacking.QuickStackToNearbyInventories：把物品送进附近箱子/存钱罐。

        桌宠目前没有箱子、存钱罐或虚空袋，因此原版语义下就是无处可送（no-op）。
        以前「把背包内部同类合并」是自创行为，会悄悄改动玩家摆好的槽位，已移除。
        """
        return 0

    def sort(self) -> bool:
        """原版 ItemSorting.SortInventory()。

        * 快捷栏 main[0..9] 不参与整理（原版 ignore 参数 0..9）；
        * 主背包 10..49 合并同类、按类别顺序稳定排进 10..49；
        * 钱币槽按总额重拆为原版面额顺序（槽 0 铂金 → 槽 3 铜）；
        * 弹药槽合并同类、向前压缩（原版 ClearAmmoSlotSpaces / FillAmmoFromInventory）。
        """
        old_main = [dict(s) if s else None for s in self.main]
        old_coins = [dict(s) if s else None for s in self.coins]
        old_ammo = [dict(s) if s else None for s in self.ammo]

        # 主背包：只统计 10..49，快捷栏 0..9 原样保留
        totals: dict[str, int] = {}
        for s in self.main[10:]:
            if s:
                totals[s["id"]] = totals.get(s["id"], 0) + int(s["count"])
        ordered_ids = sorted(
            totals,
            key=lambda iid: (_CATEGORY_ORDER.get(ITEMS[iid].category, 99),
                             ITEMS[iid].name, iid))
        new_main = list(self.main[:10])
        for item_id in ordered_ids:
            left = totals[item_id]
            cap = ITEMS[item_id].max_stack
            while left > 0 and len(new_main) < MAIN_SIZE:
                take = min(cap, left)
                new_main.append({"id": item_id, "count": take})
                left -= take
        new_main.extend([None] * (MAIN_SIZE - len(new_main)))
        self.main = new_main[:MAIN_SIZE]

        # 钱币：同 SortCoins()，按总值重新拆分面额（铂金超 9999 才需要额外堆，桌宠 4 槽内拆分）
        coin_total = sum(COIN_VALUES.get(s["id"], 0) * int(s.get("count", 0))
                         for s in self.coins if s)
        self.coins = self._coins_split(coin_total)

        # 弹药：同 ClearAmmoSlotSpaces，合并并贴近槽 0
        ammo_totals: dict[str, int] = {}
        for s in self.ammo:
            if s:
                ammo_totals[s["id"]] = ammo_totals.get(s["id"], 0) + int(s["count"])
        new_ammo = []
        for item_id in sorted(ammo_totals):
            left = ammo_totals[item_id]
            cap = ITEMS[item_id].max_stack
            while left > 0 and len(new_ammo) < AMMO_SIZE:
                take = min(cap, left)
                new_ammo.append({"id": item_id, "count": take})
                left -= take
        new_ammo.extend([None] * (AMMO_SIZE - len(new_ammo)))
        self.ammo = new_ammo[:AMMO_SIZE]

        if (self.main != old_main or self.coins != old_coins
                or self.ammo != old_ammo):
            self._changed()
            return True
        return False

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