# -*- coding: utf-8 -*-
"""怪物图鉴面板（对齐原版 Terraria 1.4.5.8 UIBestiaryTest）。

对照原版源码与素材（`C:/Users/.../terr_src/_src` + terrararia-hd-textures source-pngs）：

* 槽位：`Slot_Back` → 条目图标（未解锁画 `Icon_Locked`，白色 * 0.15）
  → `Slot_Overlay`（白色 * 0.6）→ `Slot_Front`；悬停时改画
  `Slot_Front` + `Slot_Selection`（与 `UIBestiaryEntryButton.MouseOver` 一致）。
* 网格：`UIBestiaryEntryGrid`，格子 72×72，列数 `width / 72`。
* 顶栏：返回/前进 28×28 + 135 宽页码条；排序 114×28、筛选 114×28；
  右侧 230 宽搜索栏（`Button_Search` 22×22 + 205×24 输入框 + SearchCancel）。
* 排序：原版 9 个 `IBestiarySortStep`，隐藏 `解锁 / ID`，默认优先 `解锁`；
  下拉面板 126 宽、行高 28、`Left=-118`。
* 筛选：原版筛选器顺序（已解锁/敌方Boss/稀有生物/地表/白天/夜间/地下/洞穴），
  12 列 × 34 间距，面板 418 宽；无可用条目时显示 `Icon_Tags_Shadow` 0,4 淡出图标。
* 详情页：宽 230，`Nameplate → Portrait_Front + 5 星 → FlavorText → 击杀计数
  → 属性（Stat_HP/Knockback/Attack/Defense + 金币）→ 捕获物 → 掉落物`；
  解锁等级 0/1/2/3/4 与原版 `BestiaryEntryUnlockState` 完全一致。
* 掉落行：32 高、边框 `(89,116,213)`、左 padding 10；解锁 <3 只画
  `Icon_Locked` × 0.55；=3 物品图标 + `???`；=4 物品图标 + 数量 + 掉率
  （`Utils.PrettifyPercentDisplay` 同样算法）。
* 底部：解锁进度条（悬停显示「已收集{Percent}」）+ 原版 285×50 返回按钮。
"""
from __future__ import annotations

import os
import tkinter as tk
from functools import lru_cache
from tkinter import font as tkfont

from PIL import Image, ImageDraw, ImageFont

from deskpet import paths, visibility
from deskpet import bestiary as bestiary_mod
from deskpet.ui import terraria_theme as theme
from deskpet.ui.terraria_dialogs import _clamp_center

WIN_W, WIN_H = 800, 610
PANEL_H = 520
INNER_PAD = 9
TOP_STRIP = 24
GRID_GAP = 12
INFO_W = 230
GRID_X = INNER_PAD
GRID_Y = INNER_PAD + TOP_STRIP + 6
GRID_W = WIN_W - INNER_PAD * 2 - GRID_GAP - INFO_W   # 540
INFO_X = WIN_W - INNER_PAD - INFO_W                 # 561
INFO_Y = GRID_Y
GRID_BOTTOM = PANEL_H - INNER_PAD - 20 - 4
GRID_H = GRID_BOTTOM - GRID_Y                        # 448
CELL = 72
BACK_X = (WIN_W - 285) // 2
BACK_Y = 535
BACK_W, BACK_H = 285, 50

INFO_BG = (73, 94, 171)
INFO_BORDER = (89, 116, 213)
INFO_PANEL = (43, 56, 101)
INFO_LINE = (63, 65, 155)
SLOT_BORDER = (196, 161, 75)
BAR_EMPTY = (35, 43, 81)
BAR_FILL = (51, 137, 255)
FANCY_HOVER = (255, 231, 69)
INV_DEFAULT = (63, 65, 155)
FILTER_SELECTED = (152, 175, 235)
DIM_COLOR = (35, 40, 83, 128)

KEYS = ("slime", "zombie", "bunny", "lost_girl", "nymph")

# 原版排序步骤（BestiaryDatabase.SortSteps 顺序）。HiddenFromSortOptions 的不进菜单。
SORT_STEPS = (
    ("unlock", "解锁", True),
    ("bestiary_id", "怪物图鉴ID", False),
    ("name", "名称", False),
    ("net_id", "ID", True),
    ("attack", "攻击", False),
    ("defense", "防御", False),
    ("coins", "钱币", False),
    ("hp", "生命", False),
    ("rarity", "稀有度", False),
)
SORT_VISIBLE = tuple(i for i, _s in enumerate(SORT_STEPS) if not _s[2])

# 原版筛选器（BestiaryDatabase.Filters 的顺序；只保留桌宠 5 种怪有意义的项）。
# icon: ("tag", frame) 对应 Icon_Tags_Shadow 16×5 第 frame 格；("rank", None) 用 Icon_Rank_Light。
FILTERS = (
    {"id": "unlock", "label": "已解锁", "kind": "unlock", "icon": ("tag", 62),
     "forced": True},
    {"id": "boss", "label": "敌方Boss", "kind": "boss", "icon": ("tag", 63),
     "forced": False},
    {"id": "rare", "label": "稀有生物", "kind": "rare", "icon": ("rank", None),
     "forced": False},
    {"id": "surface", "label": "地表", "kind": "tag", "value": "surface",
     "icon": ("tag", 0), "forced": False},
    {"id": "day", "label": "白天", "kind": "tag", "value": "day",
     "icon": ("tag", 36), "forced": False},
    {"id": "night", "label": "夜间", "kind": "tag", "value": "night",
     "icon": ("tag", 37), "forced": False},
    {"id": "underground", "label": "地下", "kind": "tag", "value": "underground",
     "icon": ("tag", 1), "forced": False},
    {"id": "caverns", "label": "洞穴", "kind": "tag", "value": "caverns",
     "icon": ("tag", 2), "forced": False},
)

BESTIARY_DIR = os.path.join(paths.UI_DIR, "bestiary")
_ITEMS_DIR = os.path.join(BESTIARY_DIR, "items")


@lru_cache(maxsize=32)
def _font(px: int):
    for p in (r"C:\Windows\Fonts\msyh.ttc", paths.FONT_MOUSE_TEXT):
        try:
            return ImageFont.truetype(p, max(1, int(px)))
        except Exception:
            continue
    return ImageFont.load_default()


@lru_cache(maxsize=128)
def _base_tex(name: str) -> Image.Image:
    p = os.path.join(BESTIARY_DIR, name)
    try:
        return Image.open(p).convert("RGBA")
    except Exception:
        im = Image.new("RGBA", (1, 1), (0, 0, 0, 0))
        return im


_ALPHA_LUT_CACHE: dict = {}


def _solid_color(im: Image.Image, rgb, alpha: int = 255) -> Image.Image:
    r, g, b = int(rgb[0]), int(rgb[1]), int(rgb[2])
    alpha = int(alpha)
    a = im.getchannel("A")
    if alpha != 255:
        lut = _ALPHA_LUT_CACHE.get(alpha)
        if lut is None:
            lut = tuple(int(v * alpha / 255) for v in range(256))
            if len(_ALPHA_LUT_CACHE) > 64:
                _ALPHA_LUT_CACHE.clear()
            _ALPHA_LUT_CACHE[alpha] = lut
        a = a.point(lut)
    out = Image.new("RGBA", im.size, (r, g, b, 0))
    out.putalpha(a)
    return out


@lru_cache(maxsize=256)
def _tex_variant(name: str, rgb, alpha: int, ui_key: float) -> Image.Image:
    im = _base_tex(name)
    if rgb is not None or alpha != 255:
        if rgb is None:
            rgb = (255, 255, 255)
        im = _solid_color(im, rgb, alpha)
    nw = max(1, int(round(im.width * ui_key)))
    nh = max(1, int(round(im.height * ui_key)))
    if (nw, nh) != im.size:
        im = im.resize((nw, nh), Image.NEAREST)
    return im


def _nine_slice(tex: Image.Image, w: int, h: int, dst_corner: int) -> Image.Image:
    """按原版 UIPanel 的方式做九宫格拉伸（边角 1:1，中段最近邻）。"""
    w = max(1, int(w))
    h = max(1, int(h))
    tw, th = tex.size
    c = max(1, min(int(dst_corner), max(1, tw // 2), max(1, th // 2)))
    if w < c * 2 or h < c * 2:
        return tex.resize((w, h), Image.NEAREST)
    out = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    xs = ((0, c), (c, tw - c), (tw - c, tw))
    ys = ((0, c), (c, th - c), (th - c, th))
    xd = ((0, c), (c, w - c), (w - c, w))
    yd = ((0, c), (c, h - c), (h - c, h))
    for (sx0, sx1), (dx0, dx1) in zip(xs, xd):
        for (sy0, sy1), (dy0, dy1) in zip(ys, yd):
            if sx1 <= sx0 or sy1 <= sy0 or dx1 <= dx0 or dy1 <= dy0:
                continue
            part = tex.crop((sx0, sy0, sx1, sy1))
            if part.size != (dx1 - dx0, dy1 - dy0):
                part = part.resize((dx1 - dx0, dy1 - dy0), Image.NEAREST)
            out.paste(part, (dx0, dy0))
    return out


@lru_cache(maxsize=32)
def _monster_frame(key: str) -> Image.Image:
    """取怪物贴图首帧（尺寸见 deskpet/paths.py 注释）。"""
    root = paths.CHARACTERS
    try:
        if key == "slime":
            im = Image.open(os.path.join(root, "blue_slime", "blue_slime.png")).convert("RGBA")
        elif key == "zombie":
            # 原版 NPCBestiaryDrawOffset[3].Velocity=1, PortraitPositionXOverride=2
            sh = Image.open(paths.ZOMBIE_SHEET).convert("RGBA")
            im = sh.crop((0, 0, min(34, sh.width), min(46, sh.height)))
        elif key == "bunny":
            sh = Image.open(paths.BUNNY_SHEET).convert("RGBA")
            im = sh.crop((0, 0, min(30, sh.width), min(28, sh.height)))
        elif key == "lost_girl":
            sh = Image.open(paths.LOST_GIRL_SHEET).convert("RGBA")
            im = sh.crop((0, 0, min(20, sh.width), min(46, sh.height)))
        elif key == "nymph":
            sh = Image.open(paths.NYMPH_SHEET).convert("RGBA")
            im = sh.crop((0, 0, min(38, sh.width), min(56, sh.height)))
        else:
            raise FileNotFoundError(key)
    except Exception:
        im = Image.new("RGBA", (16, 16), (120, 120, 120, 255))
    return im


@lru_cache(maxsize=64)
def _monster_fit(key: str, max_w: int, max_h: int, max_scale: float) -> Image.Image:
    im = _monster_frame(key)
    w, h = im.size
    scale = min(float(max_w) / max(1, w), float(max_h) / max(1, h), float(max_scale))
    scale = max(0.25, scale)
    nw, nh = max(1, int(round(w * scale))), max(1, int(round(h * scale)))
    if (nw, nh) != (w, h):
        im = im.resize((nw, nh), Image.NEAREST)
    return im


@lru_cache(maxsize=128)
def _slot_layer(key: str, locked: bool, hovered: bool, ui_key: float) -> Image.Image:
    """原版 UIBestiaryEntryButton 72×72 槽位合成图（1x 72px 画好再按 ui 放大）。"""
    u = ui_key
    base = Image.new("RGBA", (72, 72), (0, 0, 0, 0))
    back = _base_tex("slot_back.png").crop((1, 1, 69, 69))  # 68×68 可见区
    base.alpha_composite(back.resize((68, 68), Image.NEAREST), (2, 2))
    if locked:
        lock = _solid_color(_base_tex("icon_locked.png"), (255, 255, 255), int(255 * 0.15))
        lx = 36 - lock.width // 2
        ly = 36 - lock.height // 2
        base.alpha_composite(lock, (lx, ly))
    else:
        # 原版 UnlockableNPCEntryIcon：scale 默认 1，iconbox(189×108) 底边中点 - 8
        m = _monster_fit(key, 60, 60, 1.0)
        base.alpha_composite(m, (36 - m.width // 2, 62 - m.height))
    overlay = _base_tex("slot_overlay.png")
    front = _base_tex("slot_front.png")
    sel = _base_tex("slot_selection.png")
    if hovered:
        base.alpha_composite(front, (1, 1))
        base.alpha_composite(sel, (1, 1))
    else:
        ov = _solid_color(overlay, (255, 255, 255), int(255 * 0.6))
        base.alpha_composite(ov, (1, 1))
        base.alpha_composite(front, (1, 1))
    nw = max(1, int(round(72 * u)))
    if nw != 72:
        base = base.resize((nw, nw), Image.NEAREST)
    return base


def _prettify_percent(rate: float, fmt: str) -> str:
    """原版 Utils.PrettifyPercentDisplay（含去尾零 / 去前导 0）。"""
    if fmt == "P4":
        s = "%.4f%%" % (float(rate) * 100.0)
    else:
        s = "%.2f%%" % (float(rate) * 100.0)
    s = s.rstrip("0% ")
    s = s.rstrip(". ")
    s = s.lstrip("0 ")
    return s + "%"


class BestiaryPanel:
    def __init__(self, pet):
        self.pet = pet
        self.ui = max(1.0, float(getattr(pet, "ui", 1.0) or 1.0))
        self.sc = lambda v: theme.sc(self.ui, v)
        self.W, self.H = self.sc(WIN_W), self.sc(WIN_H)
        self.panel_h = self.sc(PANEL_H)
        self.book = getattr(pet, "bestiary", None) or bestiary_mod.Bestiary()

        # 排序 / 筛选 / 搜索状态（对照 EntrySorter / EntryFilterer）
        self.prioritized = 0            # 默认优先 ByUnlockState
        self.sort_menu_open = False
        self.filter_menu_open = False
        self.active_filters: set[str] = set()
        self.search = ""
        self.search_focus = False
        self._entry = None
        self._search_var = None
        self._entry_visible = False
        self._syncing_entry = False
        self.page_index = 0
        self._visible: list[str] = []
        self._last_mouse_click = None

        self.selected = None            # 原版打开时不自动选中条目
        self.hover_key = None
        self.hover_back = False
        self.hover_forward = False
        self.hover_sort = False
        self.hover_filter = False
        self.hover_search = False
        self.hover_cancel = False
        self.hover_sort_row = None
        self.hover_filter_btn = None
        self.info_scroll = 0
        self._info_total_h = 0
        self._info_meta: list[tuple] = []
        self._info_view = (0, 0, 0, 0, 0)
        self._info_content = None
        self._info_content_key = None
        self._tooltip = None
        self.mouse = (0, 0)
        self.closed = False
        self._base_photo = None
        self._bg_layer = None
        self._bg_layer_key = None
        self._compose_layers = {}
        self._img_item = None
        self._layer_items = {}
        self._layer_keys = {}
        self._layer_photos = {}
        self._back_text_items = []
        self._tip_items = []
        self._tip_shown = False
        self._tip_text = None
        self._tip_pos = (0, 0)
        self._measure = ImageDraw.Draw(Image.new("RGBA", (1, 1), (0, 0, 0, 0)))
        self._visible = self._compute_visible()

        self._build_window()
        self.redraw()

    # ---------------- window ---------------- #
    def _build_window(self):
        pet = self.pet
        x, y = _clamp_center(pet.root, self.W, self.H, pet)
        win = tk.Toplevel(pet.root)
        win.withdraw()
        win.overrideredirect(True)
        try:
            win.attributes("-topmost", visibility.of(pet).topmost)
        except Exception:
            pass
        win.configure(bg=theme.BG_KEY)
        try:
            win.attributes("-transparentcolor", theme.BG_KEY)
        except Exception:
            pass
        win.geometry("%dx%d+%d+%d" % (self.W, self.H, x, y))
        canvas = tk.Canvas(win, width=self.W, height=self.H, bg=theme.BG_KEY,
                           highlightthickness=0, bd=0)
        canvas.pack(fill="both", expand=True)
        win.bind("<Escape>", self._on_escape)
        win.bind("<Key>", self._on_key)
        canvas.bind("<Motion>", self._on_motion)
        canvas.bind("<Leave>", self._on_leave)
        canvas.bind("<Button-1>", self._on_click)
        canvas.bind("<MouseWheel>", self._on_wheel)
        self.win = win
        self.canvas = canvas
        win._bestiary_panel = self
        win._bestiary_state = self
        win._bestiary_texts = list(KEYS) + [bestiary_mod.LABELS[k] for k in KEYS]
        api = getattr(pet, "boss_api", None)
        try:
            if api is not None:
                api.register_window(win)
        except Exception:
            pass
        if not getattr(api, "hidden", False):
            win.deiconify()
            try:
                win.lift()
                win.focus_force()
            except Exception:
                pass

    # ---------------- original UI logic ---------------- #
    def _state(self, key: str) -> int:
        return self.book.unlock_state(key)

    def _entry_fits_filter(self, key: str, fdef: dict) -> bool:
        e = bestiary_mod.ENTRIES[key]
        kind = fdef["kind"]
        if kind == "unlock":
            return self._state(key) > 0
        if kind == "boss":
            return bool(e.get("boss"))
        if kind == "rare":
            return bool(e.get("rare"))
        if kind == "tag":
            return fdef.get("value") in e.get("tags", ())
        return True

    def _filter_available(self, fdef: dict) -> bool:
        if fdef.get("forced"):
            return True
        for k in KEYS:
            if self._state(k) > 0 and self._entry_fits_filter(k, fdef):
                return True
        return False

    def _search_text(self, key: str) -> str:
        st = self._state(key)
        if st <= 0:
            return ""
        e = bestiary_mod.ENTRIES[key]
        parts = [bestiary_mod.LABELS.get(key, key), str(e.get("english", "")), key]
        # FilterProviderInfoElement.GetSearchString：解锁后标签文字可搜
        tag_names = {"surface": "地表", "day": "白天", "night": "夜间",
                     "underground": "地下", "caverns": "洞穴"}
        for tg in e.get("tags", ()):
            parts.append(tag_names.get(tg, tg))
        if st >= 2:
            for dr in e.get("drops", ()):
                parts.append(dr["name"])
            parts.append(str(e.get("life", "")))
            parts.append(str(e.get("damage", "")))
            parts.append(str(e.get("defense", "")))
        if st >= 3 and e.get("catch"):
            parts.append(e["catch"]["name"])
        return " ".join(parts).lower()

    def _compute_visible(self) -> list[str]:
        q = self.search.strip().lower()
        out = []
        for k in KEYS:
            if q and q not in self._search_text(k):
                continue
            if self.active_filters:
                ok = False
                for fdef in FILTERS:
                    if fdef["id"] in self.active_filters and self._entry_fits_filter(k, fdef):
                        ok = True
                        break
                if not ok:
                    continue
            out.append(k)
        return self._sort_keys(out)

    def _cmp_step(self, step_id: str, a: str, b: str) -> int:
        ea, eb = bestiary_mod.ENTRIES[a], bestiary_mod.ENTRIES[b]
        if step_id == "unlock":
            return self._state(b) - self._state(a)
        if step_id == "bestiary_id":
            return ea["sort_id"] - eb["sort_id"]
        if step_id == "name":
            la, lb = bestiary_mod.LABELS[a], bestiary_mod.LABELS[b]
            return (la > lb) - (la < lb)
        if step_id == "net_id":
            return ea["npc_id"] - eb["npc_id"]
        if step_id == "attack":
            return eb["damage"] - ea["damage"]
        if step_id == "defense":
            return eb["defense"] - ea["defense"]
        if step_id == "coins":
            return eb["value"] - ea["value"]
        if step_id == "hp":
            return eb["life"] - ea["life"]
        if step_id == "rarity":
            return eb["stars"] - ea["stars"]
        return 0

    def _sort_keys(self, keys: list[str]) -> list[str]:
        from functools import cmp_to_key

        prio = SORT_STEPS[self.prioritized][0]
        order = [prio] + [s[0] for i, s in enumerate(SORT_STEPS) if i != self.prioritized]

        def cmp(a, b):
            for step_id in order:
                c = self._cmp_step(step_id, a, b)
                if c:
                    return c
            return 0

        return sorted(keys, key=cmp_to_key(cmp))

    def _apply_change(self):
        """排序 / 筛选 / 搜索变化 → 原版 UpdateBestiaryContents → 清空选中。"""
        self._sync_entry_text()
        self._visible = self._compute_visible()
        self.selected = None
        self.page_index = 0
        self.info_scroll = 0
        self._info_meta = []
        self._info_content = None
        # 清理已不可用的筛选器（原版 UpdateAvailability 会 ActiveFilters.Remove）
        for fid in list(self.active_filters):
            fdef = next((f for f in FILTERS if f["id"] == fid), None)
            if fdef is None or not self._filter_available(fdef):
                self.active_filters.discard(fid)
        self.redraw()

    def _filter_display_name(self) -> str:
        return "筛选器（%d个）" % len(self.active_filters)

    # ---------------- geometry (all scaled px) ---------------- #
    def _grid_cols(self):
        return max(1, self.sc(GRID_W) // self.sc(CELL))

    def _page_capacity(self):
        return self._grid_cols() * max(1, self.sc(GRID_H) // self.sc(CELL))

    def _entry_rects(self):
        cols = self._grid_cols()
        cell = self.sc(CELL)
        gx, gy = self.sc(GRID_X), self.sc(GRID_Y)
        cap = self._page_capacity()
        start = self.page_index * cap
        keys = self._visible[start:start + cap]
        rects = []
        for i, key in enumerate(keys):
            r, c = divmod(i, cols)
            x = gx + c * cell
            y = gy + r * cell
            rects.append((key, (x, y, x + cell, y + cell)))
        return rects

    def _back_rect(self):
        return (self.sc(BACK_X), self.sc(BACK_Y),
                self.sc(BACK_X + BACK_W), self.sc(BACK_Y + BACK_H))

    def _top_rects(self):
        S = self.sc
        sy = S(INNER_PAD)
        back = (S(INNER_PAD), sy, S(INNER_PAD + 28), sy + S(28))
        fwd = (S(INNER_PAD + 29), sy, S(INNER_PAD + 57), sy + S(28))
        idx = (S(INNER_PAD + 60), sy, S(INNER_PAD + 60 + 135), sy + S(24))
        sort_btn = (S(INFO_X - 17 - 114 - 3 - 114), sy,
                    S(INFO_X - 17 - 114 - 3), sy + S(28))
        filter_btn = (S(INFO_X - 17 - 114), sy,
                      S(INFO_X - 17), sy + S(28))
        search_btn = (S(INFO_X), sy + S(1), S(INFO_X + 22), sy + S(23))
        search_box = (S(INFO_X + 25), sy, S(INFO_X + INFO_W), sy + S(24))
        cancel = (search_box[2] - S(26), sy, search_box[2] - S(2), sy + S(24))
        scrollbar = (S(INFO_X + INFO_W - 20), S(INFO_Y),
                     S(INFO_X + INFO_W), S(INFO_Y + GRID_H))
        return dict(back=back, forward=fwd, index=idx, sort=sort_btn,
                    filter=filter_btn, search_btn=search_btn,
                    search_box=search_box, cancel=cancel, scrollbar=scrollbar)

    def _sort_menu_geom(self):
        S = self.sc
        w, h = 126, len(SORT_VISIBLE) * 28 + 8
        x = GRID_X + GRID_W - 118 - w      # 305
        y = GRID_Y
        panel = (S(x), S(y), S(x + w), S(y + h))
        rows = []
        for k, step_idx in enumerate(SORT_VISIBLE):
            ry = y + 5 + k * 28
            rows.append((step_idx, (S(x + 6), S(ry), S(x + 6 + 114), S(ry + 26))))
        return panel, rows

    def _filter_panel_geom(self):
        S = self.sc
        w = 12 * 34 + 10                  # 418
        rows = (len(FILTERS) + 11) // 12
        h = rows * 34 + 10
        x = GRID_X + GRID_W - w           # 131
        y = GRID_Y
        panel = (S(x), S(y), S(x + w), S(y + h))
        btns = []
        for i, fdef in enumerate(FILTERS):
            r, c = divmod(i, 12)
            bx = x + 6 + c * 34
            by = y + 6 + r * 34
            btns.append((i, (S(bx), S(by), S(bx + 32), S(by + 32))))
        return panel, btns

    @staticmethod
    def _inside(rect, x, y):
        return rect[0] <= x < rect[2] and rect[1] <= y < rect[3]

    def _hit_entry(self, x, y):
        for key, rect in self._entry_rects():
            if self._inside(rect, x, y):
                return key
        return None

    def _hit_sort_row(self, x, y):
        if not self.sort_menu_open:
            return None
        _panel, rows = self._sort_menu_geom()
        for step_idx, rect in rows:
            if self._inside(rect, x, y):
                return step_idx
        return None

    def _hit_filter_btn(self, x, y):
        if not self.filter_menu_open:
            return None
        _panel, btns = self._filter_panel_geom()
        for i, rect in btns:
            if self._inside(rect, x, y):
                return i
        return None

    # ---------------- events ---------------- #
    def _ensure_entry(self):
        if self._entry is not None:
            return
        self._search_var = tk.StringVar(master=self.win, value=self.search)
        ent = tk.Entry(self.canvas, textvariable=self._search_var,
                       bg="#232853", fg="#ffffff", insertbackground="#ffffff",
                       relief="flat", bd=0, highlightthickness=0,
                       font=(theme.FONT_FAMILY, -max(9, int(self.sc(12)))))
        ent.bind("<Escape>", lambda _e: self._end_search())
        ent.bind("<Return>", lambda _e: self._end_search())
        self._search_var.trace_add("write", self._on_search_var)
        self._entry = ent

    def _on_search_var(self, *_args):
        if self._syncing_entry or self.closed:
            return
        val = self._search_var.get()[:100]
        if val == self.search:
            return
        self.search = val
        self._apply_change()

    def _sync_entry_text(self):
        if self._entry is None or self._search_var is None:
            return
        if self._search_var.get() != self.search:
            self._syncing_entry = True
            try:
                self._search_var.set(self.search)
            finally:
                self._syncing_entry = False

    def _show_entry(self):
        self._ensure_entry()
        self._sync_entry_text()
        top = self._top_rects()
        S = self.sc
        sx0, sy0, sx1, sy1 = top["search_box"]
        x = sx0 + S(4)
        y = sy0 + S(1)
        w = max(10, sx1 - S(28) - x)
        h = max(10, (sy1 - sy0) - S(2))
        self._entry.place(x=x, y=y, width=w, height=h)
        self._entry_visible = True
        self.search_focus = True
        try:
            self._entry.focus_set()
            self._entry.icursor("end")
        except Exception:
            pass

    def _hide_entry(self):
        if not self._entry_visible:
            return
        self._entry_visible = False
        self.search_focus = False
        try:
            if self._entry is not None:
                self._entry.selection_clear()
                self._entry.place_forget()
        except Exception:
            pass

    def _end_search(self):
        self._hide_entry()
        try:
            self.canvas.focus_set()
        except Exception:
            pass
        self.redraw()

    def _on_escape(self, _event=None):
        if self.sort_menu_open or self.filter_menu_open:
            self.sort_menu_open = False
            self.filter_menu_open = False
            self.redraw()
            return
        if self.search_focus:
            self._end_search()
            return
        self.close()

    def _on_key(self, e):
        if not self.search_focus:
            return
        try:
            keysym = getattr(e, "keysym", "")
            ch = getattr(e, "char", "")
        except Exception:
            return
        if keysym == "Escape":
            self._end_search()
            return
        if keysym == "Return":
            self._end_search()
            return
        if keysym == "BackSpace":
            if self.search:
                self.search = self.search[:-1]
                self._apply_change()
            return
        if keysym in ("v", "V") and (getattr(e, "state", 0) & 0x4):
            try:
                pasted = self.win.clipboard_get()
            except Exception:
                pasted = ""
            if pasted:
                self.search = (self.search + pasted)[:100]
                self._apply_change()
            return
        if ch and (32 <= ord(ch) < 127) and (getattr(e, "state", 0) & 0x4) == 0:
            self.search = (self.search + ch)[:100]
            self._apply_change()

    def _on_motion(self, e):
        mx, my = int(e.x), int(e.y)
        old_tip = self._tooltip
        self.mouse = (mx, my)
        top = self._top_rects()
        hk = self._hit_entry(mx, my)
        if self.sort_menu_open or self.filter_menu_open:
            hk = None
        hb = self._inside(top["back"], mx, my)
        hf = self._inside(top["forward"], mx, my)
        hs = self._inside(top["sort"], mx, my)
        hfi = self._inside(top["filter"], mx, my)
        hsr = self._inside(top["search_btn"], mx, my) or self._inside(top["search_box"], mx, my)
        hc = bool(self.search) and self._inside(top["cancel"], mx, my)
        hrow = self._hit_sort_row(mx, my)
        hfbtn = self._hit_filter_btn(mx, my)
        changed = (hk != self.hover_key or hb != self.hover_back
                   or hf != self.hover_forward or hs != self.hover_sort
                   or hfi != self.hover_filter or hsr != self.hover_search
                   or hc != self.hover_cancel or hrow != self.hover_sort_row
                   or hfbtn != self.hover_filter_btn)
        self.hover_key = hk
        self.hover_back = hb
        self.hover_forward = hf
        self.hover_sort = hs
        self.hover_filter = hfi
        self.hover_search = hsr
        self.hover_cancel = hc
        self.hover_sort_row = hrow
        self.hover_filter_btn = hfbtn
        new_tip = self._compute_tooltip(mx, my)
        self._tooltip = new_tip
        if changed:
            self.redraw()
        elif new_tip != old_tip:
            # 只在详情页 tooltip 文本变化时改提示文字，不重建整张面板图
            self._sync_tooltip()

    def _on_leave(self, _e):
        if (self.hover_key is not None or self.hover_back or self.hover_forward
                or self.hover_sort or self.hover_filter or self.hover_search
                or self.hover_cancel or self.hover_sort_row is not None
                or self.hover_filter_btn is not None or self._tooltip):
            self.hover_key = None
            self.hover_back = self.hover_forward = False
            self.hover_sort = self.hover_filter = False
            self.hover_search = self.hover_cancel = False
            self.hover_sort_row = None
            self.hover_filter_btn = None
            self._tooltip = None
            self.redraw()

    def _on_wheel(self, e):
        if not self.selected:
            return
        try:
            delta = int(getattr(e, "delta", 0) or 0)
        except Exception:
            delta = 0
        if not delta:
            return
        step = -int((delta / 120.0) * self.sc(48))
        maxs = max(0, self._info_total_h - max(1, self._info_view[3]))
        ns = max(0, min(maxs, self.info_scroll + step))
        if ns != self.info_scroll:
            self.info_scroll = ns
            self.redraw()

    def _scrollbar_click(self, mx, my):
        if not self.selected or self._info_total_h <= self._info_view[3]:
            return False
        top = self._top_rects()
        if not self._inside(top["scrollbar"], mx, my):
            return False
        _x, vy, _w, vh, _scroll = self._info_view
        maxs = max(0, self._info_total_h - vh)
        frac = max(0.0, min(1.0, (my - vy) / max(1, vh)))
        target = int(round(frac * (self._info_total_h - vh)))
        self.info_scroll = max(0, min(maxs, target))
        self.redraw()
        return True

    def _on_click(self, e):
        if self.closed:
            return
        mx, my = int(e.x), int(e.y)
        top = self._top_rects()
        # 点到搜索框之外 → 结束搜索输入
        if self._entry_visible and not (
                self._inside(top["search_box"], mx, my)
                or self._inside(top["search_btn"], mx, my)):
            self._hide_entry()
            self.redraw()

        # 1) 打开的下拉菜单优先处理（原版 grid 覆盖 bestiarySpace 区域）
        if self.sort_menu_open:
            if self._inside(top["sort"], mx, my):
                self.sort_menu_open = False
                self.redraw()
                return
            if self._inside(top["filter"], mx, my):
                self.sort_menu_open = False
                self.filter_menu_open = True
                self.redraw()
                return
            row = self._hit_sort_row(mx, my)
            if row is not None:
                if self.prioritized == row and row != 0:
                    self.prioritized = 0
                else:
                    self.prioritized = row
                self.sort_menu_open = False
                self._apply_change()
                return
            self.sort_menu_open = False
            if self._inside((self.sc(GRID_X), self.sc(GRID_Y),
                             self.sc(GRID_X + GRID_W), self.sc(GRID_Y + GRID_H)), mx, my):
                self.redraw()
                return
            self.redraw()

        if self.filter_menu_open:
            if self._inside(top["filter"], mx, my):
                self.filter_menu_open = False
                self.redraw()
                return
            if self._inside(top["sort"], mx, my):
                self.filter_menu_open = False
                self.sort_menu_open = True
                self.redraw()
                return
            idx = self._hit_filter_btn(mx, my)
            if idx is not None:
                fdef = FILTERS[idx]
                if not self._filter_available(fdef):
                    return
                fid = fdef["id"]
                if fid in self.active_filters:
                    self.active_filters.remove(fid)
                else:
                    self.active_filters.add(fid)
                self._apply_change()
                return
            self.filter_menu_open = False
            if self._inside((self.sc(GRID_X), self.sc(GRID_Y),
                             self.sc(GRID_X + GRID_W), self.sc(GRID_Y + GRID_H)), mx, my):
                self.redraw()
                return
            self.redraw()

        # 2) 顶部按钮
        if self._inside(top["sort"], mx, my):
            self.filter_menu_open = False
            self.sort_menu_open = not self.sort_menu_open
            self._hide_entry()
            self.redraw()
            return
        if self._inside(top["filter"], mx, my):
            self.sort_menu_open = False
            self.filter_menu_open = not self.filter_menu_open
            self._hide_entry()
            self.redraw()
            return
        if self._inside(top["search_btn"], mx, my):
            self._focus_search()
            return
        if self._inside(top["search_box"], mx, my):
            if self._inside(top["cancel"], mx, my) and self.search:
                self.search = ""
                self._apply_change()
                self._show_entry()
                return
            self._focus_search()
            return

        # 3) 滚轮条 / 返回
        if self._scrollbar_click(mx, my):
            return
        if self._inside(top["back"], mx, my):
            self.page_index = max(0, self.page_index - 1)
            self.redraw()
            return
        if self._inside(top["forward"], mx, my):
            cap = self._page_capacity()
            max_page = max(0, (len(self._visible) - 1) // max(1, cap))
            if self.page_index < max_page:
                self.page_index += 1
                self.redraw()
            return
        if self._inside(top["search_box"], mx, my):
            return

        # 4) 详情页滚动条
        if self._scrollbar_click(mx, my):
            return

        bx0, by0, bx1, by1 = self._back_rect()
        if bx0 <= mx < bx1 and by0 <= my < by1:
            self.close()
            return

        key = self._hit_entry(mx, my)
        if key is not None:
            self._hide_entry()
            self.selected = key
            self.info_scroll = 0
            self.redraw()
            return

        # 点击空白处结束搜索输入
        if self.search_focus:
            self._end_search()

    def _focus_search(self):
        self.sort_menu_open = False
        self.filter_menu_open = False
        self._show_entry()
        self.redraw()

    def select(self, key):
        if key in KEYS:
            self.selected = key
            self.info_scroll = 0
            self.redraw()

    def close(self, _event=None):
        if self.closed:
            return
        self.closed = True
        api = getattr(self.pet, "boss_api", None)
        try:
            if api is not None:
                api.unregister_window(self.win)
        except Exception:
            pass
        try:
            self.win.destroy()
        except Exception:
            pass

    # ---------------- drawing helpers ---------------- #
    def _t(self, name: str, rgb=None, alpha: int = 255) -> Image.Image:
        return _tex_variant(name, rgb, alpha, round(self.ui, 4))

    def _stat_panel(self, w: int, h: int, rgb, alpha: int = 255, corner: int = 8):
        tex = self._t("stat_panel.png", rgb, alpha)
        return _nine_slice(tex, w, h, max(1, self.sc(corner)))

    def _panel_box(self, w: int, h: int, bg_rgb, border_rgb, bg_alpha: int = 255):
        return theme.make_panel(w, h, bg_rgb=bg_rgb, bg_alpha=bg_alpha,
                                border=True, border_rgb=border_rgb, s=self.ui)

    def _text(self, d, xy, text, font, fill=(255, 255, 255, 255), anchor="la"):
        if not text:
            return
        off = max(1, self.sc(1))
        d.text((xy[0] + off, xy[1] + off), text, font=font,
               fill=(0, 0, 0, 215), anchor=anchor)
        d.text(xy, text, font=font, fill=fill, anchor=anchor)

    def _wrap(self, text: str, font, max_w: int) -> list[str]:
        lines = []
        cur = ""
        for ch in text:
            if ch == "\n":
                lines.append(cur)
                cur = ""
                continue
            if not cur or self._measure.textlength(cur + ch, font=font) <= max_w:
                cur += ch
            else:
                lines.append(cur)
                cur = ch
        if cur:
            lines.append(cur)
        return lines or [""]

    def _tag_icon(self, frame: int, alpha: int = 255) -> Image.Image:
        base = _base_tex("icon_tags_shadow.png")
        col, row = frame % 16, frame // 16
        cell = base.crop((col * 30, row * 30, col * 30 + 30, row * 30 + 30))
        if alpha != 255:
            cell = _solid_color(cell, (255, 255, 255), alpha)
        nw = max(1, int(round(30 * self.ui)))
        if nw != 30:
            cell = cell.resize((nw, nw), Image.NEAREST)
        return cell

    # ---------------- entry slot ---------------- #
    def _draw_entry(self, img, d, key, rect, hovered):
        x0, y0, x1, y1 = rect
        size = x1 - x0
        st = self._state(key)
        layer = _slot_layer(key, st <= 0, hovered, round(self.ui, 4))
        if layer.width != size:
            layer = layer.resize((size, size), Image.NEAREST)
        img.alpha_composite(layer, (x0, y0))

    # ---------------- top bar ---------------- #
    def _draw_top_bar(self, img, d):
        S = self.sc
        top = self._top_rects()
        # back / forward
        for name, rect, hov in (("button_back.png", top["back"], self.hover_back),
                                ("button_forward.png", top["forward"], self.hover_forward)):
            tex = self._t(name)
            img.alpha_composite(tex, (rect[0], rect[1]))
            if hov:
                img.alpha_composite(self._t("button_border.png"), (rect[0], rect[1]))
        # index range panel
        rx0, ry0, rx1, ry1 = top["index"]
        box = self._panel_box(rx1 - rx0, ry1 - ry0, (35, 40, 83), (35, 40, 83))
        img.alpha_composite(box, (rx0, ry0))
        cap = self._page_capacity()
        total = len(self._visible)
        start = self.page_index * cap
        if total <= 0:
            range_txt = "0-0 (0)"
        else:
            a = min(total, start + 1)
            b = min(total, start + cap)
            range_txt = "%d-%d (%d)" % (a, b, total)
        f13 = _font(S(12))
        self._text(d, ((rx0 + rx1) // 2, (ry0 + ry1) // 2), range_txt, f13, anchor="mm")

        # sort / filter buttons
        for texname, rect, hov, label in (
            ("button_sorting.png", top["sort"], self.hover_sort,
             SORT_STEPS[self.prioritized][1]),
            ("button_filtering.png", top["filter"], self.hover_filter,
             self._filter_display_name()),
        ):
            img.alpha_composite(self._t(texname), (rect[0], rect[1]))
            if hov:
                img.alpha_composite(self._t("button_wide_border.png"), (rect[0], rect[1]))
            self._text(d, (rect[0] + S(34), (rect[1] + rect[3]) // 2 - S(1)),
                       label, _font(S(12)), anchor="lm")
            if hov:
                img.alpha_composite(self._t("button_wide_border.png"), (rect[0], rect[1]))
                self._text(d, (rect[0] + S(34), (rect[1] + rect[3]) // 2 - S(1)),
                           label, _font(S(12)), anchor="lm")

        # search button
        sbtn = top["search_btn"]
        img.alpha_composite(self._t("button_search.png"), (sbtn[0], sbtn[1]))
        if self.hover_search:
            img.alpha_composite(self._t("button_search_border.png"), (sbtn[0], sbtn[1]))

        # search box
        sx0, sy0, sx1, sy1 = top["search_box"]
        border_rgb = FANCY_HOVER if self.search_focus else (35, 40, 83)
        box = theme.make_panel(sx1 - sx0, sy1 - sy0, bg_rgb=(35, 40, 83), bg_alpha=255,
                               border=True, border_rgb=border_rgb, s=self.ui)
        img.alpha_composite(box, (sx0, sy0))
        f13 = _font(S(12))
        tx = sx0 + S(4)
        ty = (sy0 + sy1) // 2
        if self._entry_visible:
            pass  # 原生 Entry 覆盖在输入框上（支持中文输入法 / 剪贴板）
        elif self.search:
            self._text(d, (tx, ty), self.search, f13, anchor="lm")
            tw = self._measure.textlength(self.search, font=f13)
            if self.search_focus:
                cx = int(tx + tw + S(1))
                d.rectangle((cx, ty - S(7), cx + max(1, S(1)), ty + S(7)),
                            fill=(255, 255, 255, 230))
        else:
            self._text(d, (tx, ty), "搜索…", f13, fill=(150, 160, 196, 255),
                       anchor="lm")
            if self.search_focus:
                cx = tx + S(1)
                d.rectangle((cx, ty - S(7), cx + max(1, S(1)), ty + S(7)),
                            fill=(255, 255, 255, 230))
        # search cancel button (原版 SearchCancel 24×24, HAlign right, Left=-2)
        if self.search:
            cin = top["cancel"]
            ctex = self._t("searchcancel.png")
            img.alpha_composite(ctex, (cin[0] + (cin[2] - cin[0] - ctex.width) // 2,
                                       cin[1] + (cin[3] - cin[1] - ctex.height) // 2))

    # ---------------- info page ---------------- #
    def _draw_portrait(self, img: Image.Image, x: int, y: int, key: str, st: int):
        S = self.sc
        w, h = S(193), S(112)
        # 背景：原版是生物群系背景图（素材仓库没有地图背景），用原版 Stat_Panel 深蓝底
        inner_w, inner_h = S(189), S(108)
        bg = self._stat_panel(inner_w, inner_h, INFO_PANEL, 255, corner=5)
        img.alpha_composite(bg, (x + S(2), y + S(2)))
        cx = x + S(2) + inner_w // 2
        if st <= 0:
            lock = self._t("icon_locked.png", (255, 255, 255), int(255 * 0.15))
            img.alpha_composite(lock, (cx - lock.width // 2,
                                       y + S(2) + inner_h // 2 - lock.height // 2))
        else:
            # 原版 NPC.scale = 1（不放大）；僵尸 PortraitPositionXOverride = +2
            m = _monster_fit(key, inner_w, inner_h, 1.0)
            bottom = y + S(2) + inner_h - S(8)
            x_off = S(2) if key == "zombie" else 0
            img.alpha_composite(m, (cx - m.width // 2 + x_off, bottom - m.height))
            # 五星面板：Stat_Panel 60×16，星星 14×14、step 11
            sx, sy = x + S(10), y + S(6)
            sw, sh = S(60), S(16)
            panel = self._stat_panel(sw, sh, (43, 56, 101), 255, corner=5)
            img.alpha_composite(panel, (sx, sy))
            stars = bestiary_mod.ENTRIES[key].get("stars", 0)
            light = self._t("icon_rank_light.png")
            dim = self._t("icon_rank_dim.png")
            for i in range(5):
                star = light if i < stars else dim
                stx = sx + S(1 + 11 * i)
                sty = sy + (sh - star.height) // 2
                img.alpha_composite(star, (stx, sty))
        img.alpha_composite(self._t("portrait_front.png"), (x, y))

    def _item_tex(self, item_id: int, box: int) -> Image.Image:
        tex = self._t("items/item_%d.png" % int(item_id))
        if tex.width <= box and tex.height <= box:
            return tex
        scale = min(float(box) / tex.width, float(box) / tex.height)
        nw = max(1, int(round(tex.width * scale)))
        nh = max(1, int(round(tex.height * scale)))
        return tex.resize((nw, nh), Image.NEAREST)

    def _drop_text(self, drop: dict, st: int) -> str:
        if st < 4:
            return "???"
        denom = max(1, int(drop.get("denom", 1)))
        rate = 1.0 / denom
        if denom == 1:
            droprate = "100%"
        else:
            fmt = "P4" if rate < 0.001 else "P"
            droprate = _prettify_percent(rate, fmt)
        mn, mx = int(drop.get("min", 1)), int(drop.get("max", 1))
        if mn != mx:
            stack = " (%d-%d)" % (mn, mx)
        elif mn == 1:
            stack = ""
        else:
            stack = " (%d)" % mn
        if stack:
            droprate = stack + " " + droprate
        return droprate

    def _build_info_plan(self, key: str):
        """按原版 UIBestiaryEntryInfoPage 的分类顺序生成布局计划（物理像素）。"""
        S = self.sc
        e = bestiary_mod.ENTRIES[key]
        st = self._state(key)
        kills = self.book.count(key)
        plan = []
        prev_cat = -1

        def add(kind, cat, h, data=None):
            nonlocal prev_cat
            if prev_cat != -1 and cat != prev_cat:
                plan.append(("sep", "sep", S(6), None))
            plan.append((kind, cat, h, data))
            prev_cat = cat

        # 1. Nameplate
        label = bestiary_mod.LABELS.get(key, key) if st > 0 else "???"
        add("name", 0, S(24), label)
        # 2. Portrait
        add("portrait", 1, S(112), None)
        # 3. FlavorText（解锁 >=2 才出现）
        if st >= 2 and e.get("flavor"):
            ffont = _font(S(13))
            lines = self._wrap(e["flavor"], ffont, S(195 - 16))
            fh = max(S(36), len(lines) * S(18) + S(16))
            add("flavor", 2, fh, lines)
        # 4. Stats 分类：KillCounter + NPCStatsReport（critter 无属性）
        if kills >= 1:
            add("kill", 3, S(30), kills)
        # 原版 NPCStatsReportInfoElement.ProvideUIElement：NotKnownAtAll_0 → null
        if (not e.get("critter")) and st >= 1:
            h_stats = S(108) if int(e.get("value", 0)) > 0 else S(70)
            add("stats", 3, h_stats, None)
        # 5. 捕获物
        if e.get("catch") and st >= 3:
            add("catch", 4, S(32), e["catch"])
        # 6. 掉落物（>=2 出现；<3 只显示锁图标）
        if st >= 2:
            for dr in e.get("drops", ()):
                add("drop", 5, S(32), dr)

        total_h = S(4)
        for kind, _cat, h, _data in plan:
            total_h += h + (0 if kind == "sep" else S(4))
        total_h += S(2)
        return plan, total_h

    def _draw_item_line(self, img, d, x, y, w, h, item_id, text, locked: bool,
                        tooltip_name: str = ""):
        S = self.sc
        box = theme.make_panel(w, h, bg_rgb=INFO_LINE, bg_alpha=255,
                               border=True, border_rgb=INFO_BORDER, s=self.ui)
        img.alpha_composite(box, (x, y))
        if locked:
            tex = self._t("icon_locked.png")
            sw = max(1, int(round(tex.width * 0.55)))
            sh = max(1, int(round(tex.height * 0.55)))
            tex = tex.resize((sw, sh), Image.NEAREST)
            img.alpha_composite(tex, (x + (w - sw) // 2, y + (h - sh) // 2))
            return
        box32 = S(32)
        icon = self._item_tex(item_id, box32)
        ix = x + S(4) + (box32 - icon.width) // 2
        iy = y + (h - icon.height) // 2
        img.alpha_composite(icon, (ix, iy))
        if text:
            self._text(d, (x + w - S(10), y + h // 2 - S(1)), text,
                       _font(S(15)), anchor="rm")

    def _draw_stats(self, img, d, x, y, e: dict, st: int, meta: list, w: int):
        S = self.sc
        icons = (
            ("stat_hp.png", 3, 0, str(e["life"]), "生命"),
            ("stat_knockback.png", 102, 0, None, "所受击退力"),
            ("stat_attack.png", 3, 35, str(e["damage"]), "攻击"),
            ("stat_defense.png", 102, 35, str(e["defense"]), "防御"),
        )
        kb = float(e.get("knockback", 0))
        if kb > 0.8:
            kb_text = "高"
        elif kb > 0.4:
            kb_text = "中"
        elif kb > 0:
            kb_text = "低"
        else:
            kb_text = "无"
        if st < 2:
            vals = {"life": "???", "kb": "???", "damage": "???", "defense": "???"}
        else:
            vals = {"life": str(e["life"]), "kb": kb_text,
                    "damage": str(e["damage"]), "defense": str(e["defense"])}
        val_for = {
            "stat_hp.png": vals["life"],
            "stat_knockback.png": vals["kb"],
            "stat_attack.png": vals["damage"],
            "stat_defense.png": vals["defense"],
        }
        fv = _font(S(15))
        for name, bx, by, _unused, tip in icons:
            tex = self._t(name)
            ix, iy = x + S(bx), y + S(by)
            img.alpha_composite(tex, (ix, iy))
            self._text(d, (ix + tex.width - S(10), iy + tex.height // 2),
                       val_for[name], fv, anchor="rm")
            meta.append(("item", tip, (x + S(bx), y + S(by),
                                       x + S(bx + 96), y + S(by + 31))))

        value = int(e.get("value", 0))
        if value > 0:
            sep = theme.make_separator(w, rgb=INFO_BORDER, alpha=int(255 * 0.9),
                                       s=self.ui)
            img.alpha_composite(sep, (x, y + S(70) - sep.height // 2))
            platinum = min(999, value // 1000000)
            gold = min(99, value % 1000000 // 10000)
            silver = min(99, value % 10000 // 100)
            copper = min(99, value % 100)
            texts = [str(platinum), str(gold), str(silver), str(copper)]
            if value // 1000000 < 1:
                texts[0] = "-"
            if value // 10000 < 1:
                texts[1] = "-"
            if value // 100 < 1:
                texts[2] = "-"
            if value < 1:
                texts[3] = "-"
            if st < 2:
                texts = ["?", "?", "?", "?"]
            coins = (
                ("stat_platinum.png", 3, 0),
                ("stat_gold.png", 3 + 49, 1),
                ("stat_silver.png", 3 + 49 * 2 + 1, 2),
                ("stat_copper.png", 3 + 49 * 3 + 1, 3),
            )
            fc = _font(S(13))
            for name, bx, idx in coins:
                if texts[idx] == "-":
                    continue
                tex = self._t(name)
                ix, iy = x + S(bx), y + S(78)
                img.alpha_composite(tex, (ix, iy))
                self._text(d, (ix + tex.width - S(7), iy + tex.height // 2),
                           texts[idx], fc, anchor="rm")

    def _draw_kill_bar(self, img, d, x, y, kills: int, w: int):
        S = self.sc
        bw = S(195)
        bar = self._stat_panel(bw, S(30), INFO_PANEL, 255, corner=6)
        img.alpha_composite(bar, (x + S(3), y))
        icon = self._item_tex(321, S(24))
        img.alpha_composite(icon, (x + S(3) + S(2),
                                   y + (S(30) - icon.height) // 2))
        self._text(d, (x + S(3) + bw - S(8), y + S(15)),
                   str(kills), _font(S(13)), anchor="rm")

    def _render_info_content(self, key: str):
        S = self.sc
        plan, total_h = self._build_info_plan(key)
        cw = S(206)
        content = Image.new("RGBA", (cw, max(1, total_h)), (0, 0, 0, 0))
        d = ImageDraw.Draw(content)
        meta = []
        y = S(4)
        st = self._state(key)
        for kind, _cat, h, data in plan:
            if kind == "sep":
                sep = theme.make_separator(cw, rgb=INFO_BORDER, alpha=int(255 * 0.9),
                                           s=self.ui)
                content.alpha_composite(sep, (0, y + max(0, (h - sep.height) // 2)))
                y += h
                continue
            if kind == "name":
                self._text(d, (cw // 2, y + h // 2), data, _font(S(17)), anchor="mm")
            elif kind == "portrait":
                self._draw_portrait(content, S(4), y, key, st)
            elif kind == "flavor":
                panel = self._stat_panel(S(195), h, INFO_PANEL, 255, corner=8)
                content.alpha_composite(panel, (S(3), y))
                ff = _font(S(13))
                ty = y + S(8)
                for line in data:
                    self._text(d, (S(3) + S(8), ty), line, ff, anchor="la")
                    ty += S(18)
            elif kind == "kill":
                self._draw_kill_bar(content, d, 0, y, data, cw)
                meta.append(("kill", "被杀", (S(3), y, S(3) + S(195), y + S(30))))
            elif kind == "stats":
                e = bestiary_mod.ENTRIES[key]
                self._draw_stats(content, d, 0, y, e, st, meta, cw)
            elif kind == "catch":
                catch = data
                self._draw_item_line(content, d, S(5), y, cw - S(14), h,
                                     catch["item_id"], catch["name"], False)
                meta.append(("item", catch["name"], (S(5), y, cw - S(9), y + h)))
            elif kind == "drop":
                dr = data
                locked = st < 3
                if locked:
                    self._draw_item_line(content, d, S(5), y, cw - S(14), h,
                                         dr["item_id"], "", True)
                else:
                    text = self._drop_text(dr, st)
                    self._draw_item_line(content, d, S(5), y, cw - S(14), h,
                                         dr["item_id"], text, False)
                    meta.append(("item", dr["name"], (S(5), y, cw - S(9), y + h)))
            y += h + S(4)
        return content, total_h, meta

    def _draw_info(self, img, d, ox: int = 0, oy: int = 0):
        S = self.sc
        ax, ay = S(INFO_X), S(INFO_Y)
        x, y = ax - ox, ay - oy
        w, h = S(INFO_W), S(GRID_H)
        box = self._panel_box(w, h, INFO_BG, INFO_BORDER)
        img.alpha_composite(box, (x, y))
        key = self.selected
        if key not in KEYS:
            self._info_total_h = 0
            self._info_meta = []
            self._info_view = (ax + S(4), ay + S(2), S(206), h - S(4), 0)
            return

        cache_key = (key, self._state(key), self.book.count(key), round(self.ui, 4))
        if self._info_content_key != cache_key or self._info_content is None:
            self._info_content, self._info_total_h, self._info_meta = \
                self._render_info_content(key)
            self._info_content_key = cache_key
        # 注意 meta 需要随内容一起缓存
        content = self._info_content
        content_w = content.width
        view_x = x + S(4)
        view_y = y + S(2)
        view_h = h - S(4)
        view_w = content_w
        max_scroll = max(0, self._info_total_h - view_h)
        self.info_scroll = max(0, min(max_scroll, int(self.info_scroll)))
        top = int(self.info_scroll)
        bottom = min(content.height, top + view_h)
        if bottom > top:
            piece = content.crop((0, top, content_w, bottom))
            img.alpha_composite(piece, (view_x, view_y))
        # _info_view / 命中检测仍用绝对坐标
        self._info_view = (ax + S(4), ay + S(2), view_w, view_h,
                           self.info_scroll)

        # scrollbar（Scrollbar / ScrollbarInner 原版贴图）
        if max_scroll > 0:
            sb_x = S(INFO_X + INFO_W - 20) - ox
            sb_y = ay - oy
            track = self._t("scrollbar.png").resize((S(20), view_h), Image.NEAREST)
            img.alpha_composite(track, (sb_x, sb_y))
            thumb_h = max(S(24), int(round(view_h * view_h / max(1, self._info_total_h))))
            travel = max(1, view_h - thumb_h)
            ty = sb_y + int(round(travel * self.info_scroll / max(1, max_scroll)))
            inner = self._t("scrollbarinner.png")
            inner = inner.resize((S(16), thumb_h), Image.NEAREST)
            img.alpha_composite(inner, (sb_x + S(2), ty))

    # ---------------- bottom / back ---------------- #
    def _progress_rect(self):
        S = self.sc
        by1 = self.panel_h - S(INNER_PAD)
        by0 = by1 - S(15)
        return (S(INNER_PAD), by0, self.W - S(INNER_PAD), by1)

    def _draw_progress(self, img, d, oy: int = 0):
        bx0, by0, bx1, by1 = self._progress_rect()
        by0 -= oy
        by1 -= oy
        total = max(1, len(KEYS))
        disc = sum(1 for k in KEYS if self._state(k) > 0)
        frac = float(disc) / total
        d.rectangle((bx0, by0, bx1, by1), fill=BAR_EMPTY + (255,),
                    outline=(0, 0, 0, 255), width=max(1, self.sc(1)))
        fw = int((bx1 - bx0 - self.sc(2)) * frac)
        if fw > 0:
            d.rectangle((bx0 + self.sc(1), by0 + self.sc(1),
                         bx0 + self.sc(1) + fw, by1 - self.sc(1)),
                        fill=BAR_FILL + (255,))

    def _draw_back(self, img, d, oy: int = 0):
        S = self.sc
        bimg = theme.button_bg(S(BACK_W), S(BACK_H), self.hover_back, self.ui)
        img.alpha_composite(bimg, (S(BACK_X), S(BACK_Y) - oy))

    def _draw_dim_and_menu(self, img, d, ox: int = 0, oy: int = 0):
        S = self.sc
        if not (self.sort_menu_open or self.filter_menu_open):
            return
        gx0, gy0 = S(GRID_X) - ox, S(GRID_Y) - oy
        gx1, gy1 = S(GRID_X + GRID_W) - ox, S(GRID_Y + GRID_H) - oy
        overlay = Image.new("RGBA", (gx1 - gx0, gy1 - gy0), DIM_COLOR)
        img.alpha_composite(overlay, (gx0, gy0))

        def local(r):
            return (r[0] - ox, r[1] - oy, r[2] - ox, r[3] - oy)

        if self.sort_menu_open:
            panel, rows = self._sort_menu_geom()
            px0, py0, px1, py1 = local(panel)
            pimg = theme.make_panel(px1 - px0, py1 - py0, bg_rgb=(73, 94, 171),
                                    bg_alpha=230, border=True,
                                    border_rgb=INFO_BORDER, s=self.ui)
            img.alpha_composite(pimg, (px0, py0))
            f13 = _font(S(13))
            for step_idx, rect in rows:
                rx0, ry0, rx1, ry1 = local(rect)
                is_sel = (step_idx == self.prioritized)
                is_hov = (self.hover_sort_row == step_idx)
                if is_sel:
                    bg = self._stat_panel(rx1 - rx0, ry1 - ry0, FILTER_SELECTED, 255)
                elif is_hov:
                    bg = self._stat_panel(rx1 - rx0, ry1 - ry0, (88, 100, 196), 235)
                else:
                    bg = self._stat_panel(rx1 - rx0, ry1 - ry0, INV_DEFAULT, 178)
                img.alpha_composite(bg, (rx0, ry0))
                self._text(d, ((rx0 + rx1) // 2, (ry0 + ry1) // 2),
                           SORT_STEPS[step_idx][1], f13, anchor="mm")
        if self.filter_menu_open:
            panel, btns = self._filter_panel_geom()
            px0, py0, px1, py1 = local(panel)
            pimg = theme.make_panel(px1 - px0, py1 - py0, bg_rgb=(73, 94, 171),
                                    bg_alpha=230, border=True,
                                    border_rgb=INFO_BORDER, s=self.ui)
            img.alpha_composite(pimg, (px0, py0))
            for i, rect in btns:
                bx0, by0, bx1, by1 = local(rect)
                fdef = FILTERS[i]
                avail = self._filter_available(fdef)
                active = fdef["id"] in self.active_filters
                hovered = (self.hover_filter_btn == i)
                if not avail:
                    bg = self._stat_panel(bx1 - bx0, by1 - by0, INV_DEFAULT, 90)
                elif active:
                    bg = self._stat_panel(bx1 - bx0, by1 - by0, FILTER_SELECTED, 255)
                elif hovered:
                    bg = self._stat_panel(bx1 - bx0, by1 - by0, (88, 100, 196), 225)
                else:
                    bg = self._stat_panel(bx1 - bx0, by1 - by0, INV_DEFAULT, 178)
                img.alpha_composite(bg, (bx0, by0))
                icon_kind, icon_val = fdef["icon"]
                if not avail:
                    ico = self._tag_icon(64, 200)  # Icon_Tags_Shadow 0,4 with alpha 0.2
                    ico = _solid_color(ico, (255, 255, 255), int(255 * 0.2))
                elif icon_kind == "rank":
                    ico = self._t("icon_rank_light.png")
                else:
                    ico = self._tag_icon(int(icon_val))
                img.alpha_composite(ico, (bx0 + (bx1 - bx0 - ico.width) // 2,
                                          by0 + (by1 - by0 - ico.height) // 2))

    # ---------------- tooltip ---------------- #
    def _compute_tooltip(self, mx, my):
        if self.closed:
            return None
        if self.hover_key is not None:
            st = self._state(self.hover_key)
            return bestiary_mod.LABELS.get(self.hover_key, self.hover_key) if st > 0 else "???"
        if self.filter_menu_open and self.hover_filter_btn is not None:
            fdef = FILTERS[self.hover_filter_btn]
            if self._filter_available(fdef):
                return fdef["label"]
            return None
        if self.selected in KEYS:
            vx, vy, vw, vh, scroll = self._info_view
            if vx <= mx < vx + vw and vy <= my < vy + vh:
                cy = my - vy + scroll
                cx = mx - vx
                for _kind, tip, rect in self._info_meta:
                    if rect[0] <= cx < rect[2] and rect[1] <= cy < rect[3]:
                        return tip
        # 底部进度条
        bx0, by0, bx1, by1 = self._progress_rect()
        if bx0 <= mx < bx1 and by0 <= my < by1:
            total = max(1, len(KEYS))
            disc = sum(1 for k in KEYS if self._state(k) > 0)
            pct = _prettify_percent(float(disc) / total, "P2")
            return "已收集" + pct
        return None

    # ---------------- redraw ---------------- #
    def _get_bg_layer(self):
        key = (round(float(self.ui), 4), self.W, self.H, self.panel_h)
        if self._bg_layer_key == key and self._bg_layer is not None:
            return self._bg_layer
        S = self.sc
        panel = theme.make_panel(self.W, self.panel_h,
                                 bg_rgb=(33, 43, 79), bg_alpha=204,
                                 border=True, border_rgb=theme.BORDER_RGB,
                                 s=self.ui)
        img = Image.new("RGBA", (self.W, self.H), (0, 0, 0, 0))
        img.alpha_composite(panel, (0, 0))
        self._bg_layer_key = key
        self._bg_layer = img
        return img

    def _cached_compose_layer(self, key, builder):
        got = self._compose_layers.get(key)
        if got is not None:
            return got
        img = builder()
        if len(self._compose_layers) >= 40:
            self._compose_layers.clear()
        self._compose_layers[key] = img
        return img

    def _prepare_layers(self):
        """计算可见项/分页并返回 (bg, layers)。

        layers 每项是 (name, key, PIL 图层, (x, y))。图层按状态各自缓存：
        悬停单个条目只重建网格小图层；顶栏/详情/底部都不动。
        """
        S = self.sc
        self._visible = self._compute_visible()
        if self.selected is not None and self.selected not in KEYS:
            self.selected = None
        cap = self._page_capacity()
        max_page = max(0, (len(self._visible) - 1) // max(1, cap))
        self.page_index = max(0, min(max_page, self.page_index))
        book_sig = tuple((k, self._state(k), self.book.count(k)) for k in KEYS)
        ui_sig = round(float(self.ui), 4)
        layers = []

        # ---- 顶栏小图层（y: 0..GRID_Y） ----
        top_h = max(1, S(GRID_Y))
        top_key = (
            "top", ui_sig, top_h,
            len(self._visible), self.page_index, cap,
            self.prioritized, len(self.active_filters),
            self.search, self.search_focus, self._entry_visible,
            self.hover_back, self.hover_forward, self.hover_sort,
            self.hover_filter, self.hover_search, self.hover_cancel,
        )

        def build_top():
            layer = Image.new("RGBA", (self.W, top_h), (0, 0, 0, 0))
            self._draw_top_bar(layer, ImageDraw.Draw(layer))
            return layer

        layers.append(("top", top_key,
                       self._cached_compose_layer(top_key, build_top), (0, 0)))

        # ---- 网格 + 遮罩/下拉菜单小图层 ----
        gx, gy = S(GRID_X), S(GRID_Y)
        gw = max(1, S(GRID_X + GRID_W) - gx)
        gh = max(1, S(GRID_Y + GRID_H) - gy)
        menu_open = self.sort_menu_open or self.filter_menu_open
        grid_key = (
            "grid", ui_sig, gx, gy, gw, gh,
            tuple(self._visible), self.page_index,
            self.hover_key, self.prioritized,
            tuple(sorted(self.active_filters)),
            self.sort_menu_open, self.filter_menu_open,
            self.hover_sort_row, self.hover_filter_btn,
            book_sig,
        )

        def build_grid():
            layer = Image.new("RGBA", (gw, gh), (0, 0, 0, 0))
            gd = ImageDraw.Draw(layer)
            for key, rect in self._entry_rects():
                lr = (rect[0] - gx, rect[1] - gy,
                      rect[2] - gx, rect[3] - gy)
                self._draw_entry(layer, gd, key, lr, False if menu_open else key == self.hover_key)
            self._draw_dim_and_menu(layer, gd, ox=gx, oy=gy)
            return layer

        layers.append(("grid", grid_key,
                       self._cached_compose_layer(grid_key, build_grid), (gx, gy)))

        # ---- 详情页小图层 ----
        ax, ay = S(INFO_X), S(INFO_Y)
        iw, ih = max(1, S(INFO_W)), max(1, S(GRID_H))
        info_key = ("info", ui_sig, self.selected, int(self.info_scroll),
                    ax, ay, iw, ih, book_sig)

        def build_info():
            layer = Image.new("RGBA", (iw, ih), (0, 0, 0, 0))
            self._draw_info(layer, ImageDraw.Draw(layer), ox=ax, oy=ay)
            return layer

        layers.append(("info", info_key,
                       self._cached_compose_layer(info_key, build_info), (ax, ay)))

        # ---- 底部进度条 + 返回按钮小图层 ----
        by = S(PANEL_H - INNER_PAD - 20)
        bh = max(1, self.H - by)
        bottom_key = ("bottom", ui_sig, by, bh, bool(self.hover_back), book_sig)

        def build_bottom():
            layer = Image.new("RGBA", (self.W, bh), (0, 0, 0, 0))
            bd = ImageDraw.Draw(layer)
            self._draw_progress(layer, bd, oy=by)
            self._draw_back(layer, bd, oy=by)
            return layer

        layers.append(("bottom", bottom_key,
                       self._cached_compose_layer(bottom_key, build_bottom),
                       (0, by)))
        return self._get_bg_layer(), layers

    def _compose_image(self):
        """把整块面板画到一张 RGBA 图上（测试/预览可直接保存）。"""
        bg, layers = self._prepare_layers()
        img = bg.copy()
        for _name, _key, layer, pos in layers:
            img.alpha_composite(layer, pos)
        return img

    # ---------------- canvas 持久图元 ---------------- #
    _OUTLINE_OFFS = ((-1, 0), (1, 0), (0, -1), (0, 1),
                     (-1, -1), (1, -1), (-1, 1), (1, 1))

    def _create_outline(self, x, y, text, font, fill="#ffffff",
                        anchor="center", thickness=1, tag=None, visible=True):
        c = self.canvas
        t = max(1, int(thickness))
        tags = (tag,) if tag else ()
        items = []
        for dx, dy in self._OUTLINE_OFFS:
            items.append(c.create_text(x + dx * t, y + dy * t, text=text,
                                       font=font, fill="#000000", anchor=anchor,
                                       tags=tags))
        items.append(c.create_text(x, y, text=text, font=font, fill=fill,
                                   anchor=anchor, tags=tags))
        if not visible:
            if tag:
                c.itemconfigure(tag, state="hidden")
            else:
                for i in items:
                    c.itemconfigure(i, state="hidden")
        return items

    def _ensure_canvas_items(self):
        if self._img_item is not None:
            return
        from PIL import ImageTk
        S = self.sc
        c = self.canvas
        self._bg_rgb = theme.flatten_rgb(self._get_bg_layer())
        self._bg_photo = ImageTk.PhotoImage(self._bg_rgb, master=self.win)
        self._img_item = c.create_image(0, 0, anchor="nw",
                                        image=self._bg_photo)
        # 各小图层独立成 canvas image，只更新变化的那一层
        for name in ("top", "grid", "info", "bottom"):
            item = c.create_image(0, 0, anchor="nw", state="hidden")
            self._layer_items[name] = item
            self._layer_keys[name] = None
        bfont = tkfont.Font(root=self.win, family=theme.FONT_FAMILY,
                            size=-S(18), weight="normal")
        tf = tkfont.Font(root=self.win, family=theme.FONT_FAMILY,
                         size=-S(15), weight="normal")
        self._back_text_items = self._create_outline(
            self.W // 2, S(BACK_Y + BACK_H // 2), "返回", bfont,
            fill="#ffffff", anchor="center", thickness=max(1, S(1)))
        self._tip_items = self._create_outline(
            0, 0, "", tf, fill="#ffffff", anchor="w",
            thickness=max(1, S(1)), tag="bestiary_tip", visible=False)
        self._tip_shown = False
        self._tip_text = None
        self._tip_pos = (0, 0)

    def _sync_tooltip(self):
        if self._img_item is None:
            return
        c = self.canvas
        if not self._tooltip:
            if self._tip_shown:
                c.itemconfigure("bestiary_tip", state="hidden")
                self._tip_shown = False
                self._tip_text = None
            return
        S = self.sc
        if self._tooltip != self._tip_text:
            c.itemconfigure("bestiary_tip", text=self._tooltip)
            self._tip_text = self._tooltip
        if not self._tip_shown:
            c.itemconfigure("bestiary_tip", state="normal")
            self._tip_shown = True
        x = self.mouse[0] + S(12)
        y = self.mouse[1] + S(14)
        dx, dy = x - self._tip_pos[0], y - self._tip_pos[1]
        if dx or dy:
            c.move("bestiary_tip", dx, dy)
            self._tip_pos = (x, y)

    def redraw(self):
        if self.closed:
            return
        from PIL import ImageTk
        bg, layers = self._prepare_layers()
        self._ensure_canvas_items()
        c = self.canvas
        for name, key, layer, pos in layers:
            if self._layer_keys.get(name) == key:
                continue
            cached = self._layer_photos.get(name)
            if cached is not None and cached[0] == key:
                ph = cached[1]
            else:
                x, y = pos
                w, h = layer.size
                base_rgb = self._bg_rgb.crop((x, y, x + w, y + h))
                rgb = theme.over_rgb(base_rgb, layer)
                ph = ImageTk.PhotoImage(rgb, master=self.win)
                self._layer_photos[name] = (key, ph)
            self._layer_keys[name] = key
            item = self._layer_items[name]
            c.coords(item, pos[0], pos[1])
            c.itemconfigure(item, image=ph, state="normal")
        self._base_photo = self._bg_photo
        self._tooltip = self._compute_tooltip(self.mouse[0], self.mouse[1])
        self._sync_tooltip()


def show_bestiary(pet):
    """打开原版风格怪物图鉴面板；返回 BestiaryPanel。"""
    return BestiaryPanel(pet)