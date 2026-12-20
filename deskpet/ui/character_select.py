# -*- coding: utf-8 -*-
"""「我的外观」：原版《泰拉瑞亚》UICharacterSelect / UICharacterListItem 复刻。

几何/配色/交互按 1.4.5.8 反编译源还原：
    * 根窗口 650x855（裁掉原版 root 顶部 180 之后的部分）：
      标题栏 (Top=-40, 高 56)、列表面板 (0,40,650,750)、底部 返回 / 新建
      (高 50，宽 315，位于 y=805)。
    * 列表行高 96、行间距 5（仅当元素数 >1 才在每行后加 5），
      收藏优先 → 最近游玩 → 名字 → id 排序。
    * 行内：59x58 玩家背景 + 角色预览、名字、divider.png、100生命/20魔力、
      难度「经典」、游玩时数；按钮 22x22（开始游戏/收藏/重命名/删除），
      常态 alpha 0.4（收藏态 0.8），悬停 1.0；悬停显示原版中文标签。
    * 有滚动条时列表宽 626→601，滚动条贴右 (x=618)，内高 716。
    * 原版删除确认：`删除 名字?` + 「是」「否」；重命名走「输入人物名称：」
      虚拟键盘样式（允许空名，空名回退默认显示名、最多 20 字）。

桌面映射（非原版游戏逻辑，最终会单独列出）：
    * 角色列表来自本地桌宠的外观档案（`pet.appearances`），不是游戏 .plr 文件；
    * 生命/魔力固定 100生命 / 20魔力，难度固定「经典」；
    * 游玩时数是桌宠累计在线秒数（00:00:00 起）；
    * 没有云存档按钮（按原版无 SocialAPI.Cloud 分支省略）。
"""
from __future__ import annotations

import os
import time
import tkinter as tk
from collections import OrderedDict

from PIL import Image, ImageDraw, ImageFont, ImageTk

import deskpet.appearances as appearances
import deskpet.character as character
import deskpet.paths as paths
import deskpet.player_rig as player_rig
import deskpet.store as pet_store
from deskpet import timebase, win32
from deskpet.ui import char_creation as cc
from deskpet.ui import terraria_theme as theme

try:  # 项目统一通过 visibility.of(pet) 取老板键接口
    from deskpet import visibility as visibility_mod
except Exception:  # pragma: no cover
    visibility_mod = None


def _vis(pet):
    if visibility_mod is not None:
        return visibility_mod.of(pet)
    from deskpet.visibility import of
    return of(pet)


# --------------------------------------------------------------------------- #
# 原版文案（来自官方 zh-Hans 本地化）
# --------------------------------------------------------------------------- #
TEXT_SELECT = "选择玩家"          # UI.SelectPlayer
TEXT_BACK = "返回"                # UI.Back
TEXT_NEW = "新建"                 # UI.New
TEXT_PLAY = "开始游戏"            # UI.Play
TEXT_FAVORITE = "收藏"            # UI.Favorite
TEXT_UNFAVORITE = "取消收藏"      # UI.Unfavorite
TEXT_RENAME = "重命名"            # UI.Rename
TEXT_DELETE = "删除"              # UI.Delete
TEXT_CANNOT_DELETE = "无法删除（已收藏）"   # UI.CannotDeleteFavorited
TEXT_CLASSIC = "经典"             # UI.Softcore
TEXT_RENAME_TITLE = "输入人物名称："  # LegacyMenu.45
TEXT_YES = "是"                   # LegacyMenu.104
TEXT_NO = "否"                    # LegacyMenu.105
LIFE_VALUE = 100
MANA_VALUE = 20
LIFE_TEXT = "生命"                # GameUI.PlayerLifeMax
MANA_TEXT = "魔力"                # GameUI.PlayerManaMax

# --------------------------------------------------------------------------- #
# 原版 UI 几何（逻辑像素，1080p 原版坐标裁掉 root y=180 以上）
# --------------------------------------------------------------------------- #
LOGICAL_W, LOGICAL_H = 650, 855

TITLE_H = 56
CONTAINER_Y = 40
CONTAINER_W = 650
CONTAINER_H = 750

LIST_X = 12
LIST_Y = 52
LIST_H = 726
LIST_W_FULL = 626
LIST_W_SCROLL = 601

ROW_H = 96
ROW_GAP = 5
SCROLLBAR_X = 618
SCROLLBAR_Y = 52
SCROLLBAR_W = 20
SCROLLBAR_H = 726
SCROLLBAR_INNER_Y = 57
SCROLLBAR_INNER_H = 716

BOTTOM_Y = 805
BOTTOM_H = 50
BOTTOM_W = 315
BACK_X = 0
NEW_X = 335
# UITextPanel(large: true) 用 DeathText：标题 0.8、底部按钮 0.7（Droid 字号按
# 原版截图/中文版截图白字实测像素高换算：标题约 33px、按钮约 28px）。
TITLE_TEXT_PX = 37
BOTTOM_TEXT_PX = 32

# 原版 UIPanel / UICharacterListItem 颜色（XNA Color * 0.7 / 0.8 按字节截断）
CONTAINER_BG = (26, 34, 63)
CONTAINER_ALPHA = 204
ROW_BG = (44, 57, 105)
ROW_ALPHA = 178
ROW_BORDER = (62, 81, 149)
ROW_HOVER_BG = (73, 94, 171)
ROW_HOVER_BORDER = (89, 116, 213)
TITLE_BG = (73, 94, 171)
BUTTON_BG = (44, 57, 105)
BUTTON_ALPHA = 178
BUTTON_HOVER_BG = (73, 94, 171)
OUR_FAVORITE = (255, 231, 69)

WHITE = (255, 255, 255, 255)
BLACK = (0, 0, 0, 255)
MODAL_BACKDROP = (8, 12, 28, 196)

# 玩家预览框 / 行内按钮位置（相对行左上角）
PLAYER_BG_X = 10
PLAYER_BG_Y = 6
PLAYER_BG_W = 59
PLAYER_BG_H = 58
BUTTON_SIZE = 22
BUTTON_Y = 68
BTN_PLAY_X = 10
BTN_FAV_X = 34
BTN_RENAME_X = 58
# 玩家预览 40x56 帧在 59x58 框内的落点：原版 UICharacter.GetPlayerPosition
# 返回 (10+59/2-10, 6+58/2-21)=(29.5,14)，PlayerDrawLayers.DrawPlayer_12_Skin
# 再算左上角 (int(29.5-20+10), int(14+42-56+4))=(19,4)。
# 注意帧顶边比 PlayerBackground 顶边(y=6)高 2px，底边留 4px。
PREVIEW_FRAME_X = 19
PREVIEW_FRAME_Y = 4
CONTENT_NAME_X = 75
CONTENT_DIVIDER_X = 69
CONTENT_DIVIDER_Y = 27
CONTENT_INFO_Y = 35
INFO_X = 75
INFO_W = 200
INFO_H = 27
INFO2_X = 280
INFO2_W = 140
INFO3_X = 425

# --------------------------------------------------------------------------- #
# 字体：ASCII 用项目里的原版 Andy Bold，中文用 Droid Sans Fallback
# --------------------------------------------------------------------------- #
_FONT_CACHE: dict = {}


def _font(kind: str, px: int):
    px = max(6, int(round(px)))
    key = (kind, px)
    got = _FONT_CACHE.get(key)
    if got is not None:
        return got
    if kind == "andy":
        path = paths.FONT_ITEM_STACK
    else:
        path = paths.FONT_MOUSE_TEXT
    try:
        f = ImageFont.truetype(path, px)
    except Exception:
        f = ImageFont.load_default()
    _FONT_CACHE[key] = f
    return f


def _runs(text: str, px: int):
    """按 ASCII / 非 ASCII 切成 Andy / Droid 字体 run。"""
    out = []
    for ch in str(text or ""):
        kind = "andy" if ord(ch) < 128 else "droid"
        if out and out[-1][0] == kind:
            out[-1] = (kind, out[-1][1] + ch)
        else:
            out.append((kind, ch))
    runs = []
    for kind, s in out:
        if kind == "andy":
            f = _font("andy", max(1, int(round(px * 1.25))))
        else:
            f = _font("droid", px)
        runs.append((s, f, kind))
    return runs


def text_width(text: str, px: int) -> int:
    try:
        return int(round(sum(f.getlength(s) for s, f, _k in _runs(text, px))))
    except Exception:
        return int(len(str(text)) * px)


def _baseline_for(px: int, y: float, anchor: str) -> float:
    """把 UI 坐标换算为 Pillow 'ls' 基线；与 Terraria 文字位置观感一致。"""
    if anchor in ("la", "lt", "nw"):
        try:
            asc = _font("droid", px).getmetrics()[0]
        except Exception:
            asc = int(px * 1.06)
        return float(y) + asc
    # 垂直居中（原版 UIElement 文字都以行盒视觉居中）
    return float(y) + round(float(px) * 0.36)


def draw_text(draw: ImageDraw.ImageDraw, x, y, text, px=16,
              fill=WHITE, anchor="la", stroke=1):
    text = str(text or "")
    if not text:
        return
    runs = _runs(text, px)
    try:
        total = sum(f.getlength(s) for s, f, _k in runs)
    except Exception:
        total = len(text) * px
    if anchor in ("center", "mm", "m"):
        x0 = float(x) - total / 2.0
    elif anchor in ("rm", "ra", "right"):
        x0 = float(x) - total
    else:
        x0 = float(x)
    baseline = _baseline_for(px, y, anchor)
    cur = x0
    sw = max(0, int(stroke))
    for s, f, _kind in runs:
        draw.text((cur, baseline), s, font=f, fill=fill,
                  anchor="ls", stroke_width=sw, stroke_fill=BLACK)
        try:
            cur += f.getlength(s)
        except Exception:
            cur += len(s) * px


_ALPHA_LUT_CACHE: dict = {}


def _with_alpha(img: Image.Image, factor: float) -> Image.Image:
    factor = max(0.0, min(1.0, float(factor)))
    if factor >= 0.999:
        return img
    # 缓存 alpha 乘法查表，避免每次 split/getchannel + point(lambda) 逐像素回调
    key = factor
    lut = _ALPHA_LUT_CACHE.get(key)
    if lut is None:
        lut = tuple(int(v * factor) for v in range(256))
        if len(_ALPHA_LUT_CACHE) > 64:
            _ALPHA_LUT_CACHE.clear()
        _ALPHA_LUT_CACHE[key] = lut
    out = img.copy()
    a = out.getchannel("A").point(lut)
    out.putalpha(a)
    return out


_TEXTURE_ALPHA_CACHE: dict = {}


def _texture(name: str, alpha: float = 1.0) -> Image.Image:
    key = (name, round(float(alpha), 4))
    got = _TEXTURE_ALPHA_CACHE.get(key)
    if got is not None:
        return got
    img = _with_alpha(theme.texture(name), alpha)
    if len(_TEXTURE_ALPHA_CACHE) > 200:
        _TEXTURE_ALPHA_CACHE.clear()
    _TEXTURE_ALPHA_CACHE[key] = img
    return img


def _composite_clipped(dst: Image.Image, src: Image.Image, x: int, y: int):
    """把 src 以左上角 (x,y) 合成到 dst，自动裁掉越界部分。"""
    dx = int(x)
    dy = int(y)
    sx0 = max(0, -dx)
    sy0 = max(0, -dy)
    sx1 = min(src.width, dst.width - dx)
    sy1 = min(src.height, dst.height - dy)
    if sx1 <= sx0 or sy1 <= sy0:
        return
    piece = src.crop((sx0, sy0, sx1, sy1)) if (sx0 or sy0 or sx1 < src.width
                                               or sy1 < src.height) else src
    dst.alpha_composite(piece, (dx + sx0, dy + sy0))


# --------------------------------------------------------------------------- #
# 纯函数：列表布局 / 滚动条 / 时间 / 悬停帧
# --------------------------------------------------------------------------- #
def total_content_height(count: int) -> int:
    """原版 UIList：每行 96；数量 >1 时每行后加 5 像素间距（含末尾）。"""
    n = max(0, int(count))
    if n == 0:
        return 0
    return n * ROW_H + (n * ROW_GAP if n > 1 else 0)


def row_top(index: int) -> int:
    return int(index) * (ROW_H + ROW_GAP)


def has_scrollbar_for(count: int) -> bool:
    return total_content_height(count) > LIST_H


def list_width_for(count: int) -> int:
    return LIST_W_SCROLL if has_scrollbar_for(count) else LIST_W_FULL


def max_scroll_for(count: int) -> float:
    return float(max(0, total_content_height(count) - LIST_H))


def handle_rect_for(scroll_pos: float, count: int):
    """原版 UIScrollbar.GetHandleRectangle；不需要滚动条返回 None。"""
    if not has_scrollbar_for(count):
        return None
    total = float(max(1, total_content_height(count)))
    view = float(LIST_H)
    pos = max(0.0, min(float(scroll_pos), max_scroll_for(count)))
    h = int(SCROLLBAR_INNER_H * (view / total)) + 7
    y = int(SCROLLBAR_INNER_Y + SCROLLBAR_INNER_H * (pos / total)) - 3
    return (SCROLLBAR_X, y, SCROLLBAR_W, h)


def info_panel_widths(list_w: int):
    """原版三块信息面板宽度：200 / 140 / innerRight - 425。

    UICharacterListItem 里第三块 `num4 = innerDimensions.X + innerDimensions.Width
    - val4.X`；行内边距 6，所以第三块右边到行右缘留 6px（list_w - 431），
    不是贴边（list_w - 425）。
    """
    return (INFO_W, INFO2_W, max(0, int(list_w) - INFO3_X - 6))


def scrollbar_bar_rects(rect):
    """原版 UIScrollbar.DrawBar：顶帽 y-6、中段 y..y+h 拉伸、底帽 y+h。

    传入的是逻辑矩形（轨道或手柄矩形），返回三段实际绘制矩形；两端帽
    会伸到矩形外各 6px。
    """
    x, y, w, h = [int(v) for v in rect]
    return ((x, y - 6, w, 6), (x, y, w, h), (x, y + h, w, 6))


def format_playtime(seconds: float) -> str:
    """原版 UICharacterListItem 时数格式：HH:MM:SS（不足两位补 0）。"""
    try:
        total = max(0, int(float(seconds)))
    except (TypeError, ValueError, OverflowError):
        total = 0
    hours = total // 3600
    mm = (total % 3600) // 60
    ss = total % 60
    return ("%02d:%02d:%02d" % (hours, mm, ss))


def hover_anim_row(now: float | None = None) -> int:
    """原版 UICharacter.MouseOver：GlobalTimeWrappedHourly/0.07 %14 +6。"""
    t = timebase.now() if now is None else float(now)
    return int(t / 0.07) % 14 + 6


def _point_in(rect, x, y) -> bool:
    if rect is None:
        return False
    rx, ry, rw, rh = rect
    return rx <= x < rx + rw and ry <= y < ry + rh


def _flatten_rgb(img: Image.Image, bg=(1, 2, 3)) -> Image.Image:
    """RGBA 按窗口透明键色压平成 RGB（大图 RGBA→PhotoImage 在 Windows 慢 30~40 倍）。"""
    if img.mode == "RGB":
        return img
    base = Image.new("RGBA", img.size, (bg[0], bg[1], bg[2], 255))
    base.alpha_composite(img)
    return base.convert("RGB")


def _profile_visual_tag(ch: character.Character):
    return (int(ch.hair), int(ch.skin_variant), bool(ch.male),
            tuple(tuple(ch.colors[k]) for k in character.COLOR_KEYS))


# --------------------------------------------------------------------------- #
# 面板
# --------------------------------------------------------------------------- #
class CharacterSelectPanel:
    def __init__(self, pet):
        self.pet = pet
        self.origin_root = pet.root
        self.scale = max(1.0, float(getattr(pet, "ui", 1.0)))
        self.store = getattr(pet, "appearances", None)
        if self.store is None:
            self.store = appearances.AppearanceStore()
            try:
                pet.appearances = self.store
            except Exception:
                pass
        self.scroll_pos = 0.0
        self.hover_part = None
        self.hover_pid = None
        self.mouse_logical = (-1.0, -1.0)
        self.modal = None                    # {"type":"rename"/"delete", ...}
        self._drag_scroll = False
        self._drag_offset = 0.0
        self._closed = False
        self._preview_cache: dict = {}
        self._photos: dict = {}
        self._photo = None
        self._canvas_item = None
        # 分层快速绘制状态（悬停行走动画只换一行小图，不再整窗 PIL + PhotoImage）
        self._layer_cache = OrderedDict()  # key -> PhotoImage（LRU 上限）
        self._fast_active: dict = {}       # slot -> PhotoImage（保持 Tk 图存活）
        self._fast_items: dict = {}        # slot -> canvas item id
        self._fast_item_state: dict = {}   # slot -> (photo, x, y)
        self._fast_row_items: dict = {}    # pid -> canvas item id
        self._fast_row_state: dict = {}    # pid -> (photo, x, y)
        self._row_layer_cache: dict = {}   # (pid, 状态签名) -> RGBA 行图
        self._fast_bg_rgb = None
        self._fast_mode = False
        self._anim_job = None
        self._blink_job = None
        self._cursor_on = True
        self._last_anim_row = None

        W = self.S(LOGICAL_W)
        H = self.S(LOGICAL_H)
        try:
            cx = pet.x + pet._win_size()[0] / 2.0
            cy = pet.y + pet._win_size()[1] / 2.0
            _mr, wr, _hm = win32.monitor_info_at(cx, cy)
            left, top, right, bottom = wr
        except Exception:
            left, top = 0, 0
            right = int(self.origin_root.winfo_screenwidth())
            bottom = int(self.origin_root.winfo_screenheight())
        x = left + max(0, (right - left - W) // 2)
        y = top + max(0, (bottom - top - H) // 2 - self.S(24))
        self.win = tk.Toplevel(self.origin_root)
        self.win.withdraw()
        self.win.overrideredirect(True)
        vis = _vis(pet)
        try:
            self.win.attributes("-topmost", bool(vis.topmost))
        except Exception:
            pass
        self.bg_key = "#010203"
        self.win.configure(bg=self.bg_key)
        try:
            self.win.attributes("-transparentcolor", self.bg_key)
        except Exception:
            pass
        self.win.geometry("%dx%d+%d+%d" % (W, H, x, y))
        self.canvas = tk.Canvas(self.win, width=W, height=H, bg=self.bg_key,
                                highlightthickness=0, bd=0)
        self.canvas.pack(fill="both", expand=True)
        self.canvas.bind("<Motion>", self._on_motion)
        self.canvas.bind("<Button-1>", self._on_click)
        self.canvas.bind("<Double-Button-1>", self._on_double)
        self.canvas.bind("<B1-Motion>", self._on_drag)
        self.canvas.bind("<ButtonRelease-1>", self._on_release)
        self.canvas.bind("<MouseWheel>", self._on_wheel)
        self.canvas.bind("<Leave>", self._on_leave)
        self.win.bind("<Key>", self._on_key)
        self.win.protocol("WM_DELETE_WINDOW", self.close)
        # 老板键隐藏期间不要 deiconify 闪屏：先登记（隐藏态 register 会 withdraw），
        # 只有非隐藏态才真正显示并抢焦点。
        vis.register_window(self.win)
        self._hidden_at_open = bool(vis.hidden)
        if not self._hidden_at_open:
            self.win.deiconify()
            try:
                self.win.lift()
                self.win.focus_force()
            except Exception:
                pass
        self.redraw()

    # ---------------- 缩放 / 图片 ----------------
    def S(self, v: float) -> int:
        return max(1, int(round(float(v) * self.scale)))

    def _photo_for(self, pil_img: Image.Image):
        # 整窗大图先压平成 RGB 再转 PhotoImage（RGBA 在 Windows 上慢 30~40 倍）
        im = _flatten_rgb(pil_img)
        if abs(self.scale - 1.0) > 1e-6:
            im = im.resize((self.S(im.width), self.S(im.height)),
                           Image.NEAREST)
        return ImageTk.PhotoImage(im, master=self.canvas)

    # ---------------- 数据 / 排序 ----------------
    def sorted_profiles(self):
        try:
            return self.store.profiles_sorted()
        except Exception:
            return []

    def _invalidate_preview(self, pid=None):
        if pid is None:
            self._preview_cache.clear()
        else:
            for k in [k for k in self._preview_cache
                      if k[0] == str(pid)]:
                self._preview_cache.pop(k, None)

    def _preview(self, pid, ch, row):
        tag = _profile_visual_tag(ch)
        key = (str(pid), tag, int(row))
        got = self._preview_cache.get(key)
        if got is not None:
            return got
        try:
            im = player_rig.preview_row(ch, int(row))
        except Exception:
            im = None
        if im is None:
            im = Image.new("RGBA", (40, 56), (0, 0, 0, 0))
        if len(self._preview_cache) > 400:
            self._preview_cache.clear()
        self._preview_cache[key] = im
        return im

    def _save(self):
        try:
            pet_store.save(self.pet)
        except Exception:
            pass

    # ---------------- 几何 ----------------
    def title_panel_rect(self):
        w = text_width(TEXT_SELECT, TITLE_TEXT_PX) + 30
        return ((LOGICAL_W - w) // 2, 0, w, TITLE_H)

    def back_rect(self):
        return (BACK_X, BOTTOM_Y, BOTTOM_W, BOTTOM_H)

    def new_rect(self):
        return (NEW_X, BOTTOM_Y, BOTTOM_W, BOTTOM_H)

    def row_button_rects(self, top: int, list_w: int):
        return {
            "play": (BTN_PLAY_X, top + BUTTON_Y, BUTTON_SIZE, BUTTON_SIZE),
            "favorite": (BTN_FAV_X, top + BUTTON_Y, BUTTON_SIZE, BUTTON_SIZE),
            "rename": (BTN_RENAME_X, top + BUTTON_Y, BUTTON_SIZE, BUTTON_SIZE),
            "delete": (list_w - 28, top + BUTTON_Y, BUTTON_SIZE, BUTTON_SIZE),
        }

    def scroll_handle_rect(self):
        return handle_rect_for(self.scroll_pos, len(self.store))

    def _scroll_track_rect(self):
        return (SCROLLBAR_X, SCROLLBAR_Y, SCROLLBAR_W, SCROLLBAR_H)

    # 重命名 / 删除确认弹层（桌面虚拟键盘布局）
    def rename_label_rect(self):
        return (60, 310, 530, 44)

    def rename_textbox_rect(self):
        return (75, 358, 500, 48)

    def rename_submit_rect(self):
        return (225, 445, 200, 52)

    def rename_cancel_rect(self):
        return (225, 515, 200, 52)

    def delete_prompt_rect(self):
        return (40, 330, 570, 50)

    def delete_yes_rect(self):
        return (225, 430, 200, 48)

    def delete_no_rect(self):
        return (225, 498, 200, 48)

    # ---------------- 滚动 ----------------
    def _clamp_scroll(self):
        mx = max_scroll_for(len(self.store))
        self.scroll_pos = max(0.0, min(float(self.scroll_pos), mx))
        return self.scroll_pos

    def scroll_by(self, delta: float):
        if not has_scrollbar_for(len(self.store)):
            self.scroll_pos = 0.0
            return False
        old = self.scroll_pos
        self.scroll_pos = float(self.scroll_pos) - float(delta)
        self._clamp_scroll()
        changed = abs(old - self.scroll_pos) > 1e-6
        if changed:
            self._recompute_hover()
            self.redraw()
        return changed

    def _scroll_to_handle(self, ly: float):
        count = len(self.store)
        if not has_scrollbar_for(count):
            return
        total = float(total_content_height(count))
        mx = max_scroll_for(count)
        num = float(ly) - SCROLLBAR_INNER_Y - self._drag_offset
        self.scroll_pos = max(0.0, min(mx,
                           num / float(SCROLLBAR_INNER_H) * total))
        self.scroll_pos = max(0.0, min(self.scroll_pos, mx))
        self._recompute_hover()

    # ---------------- 悬停 ----------------
    def hit_test(self, lx: float, ly: float):
        """逻辑坐标 → (part, pid)；原版 UI 的命中测试。"""
        if self.modal is not None:
            if self.modal.get("type") == "rename":
                if _point_in(self.rename_submit_rect(), lx, ly):
                    return ("rename_submit", None)
                if _point_in(self.rename_cancel_rect(), lx, ly):
                    return ("rename_cancel", None)
                return (None, None)
            if self.modal.get("type") == "delete":
                if _point_in(self.delete_yes_rect(), lx, ly):
                    return ("modal_yes", None)
                if _point_in(self.delete_no_rect(), lx, ly):
                    return ("modal_no", None)
                return (None, None)
            return (None, None)
        if _point_in(self.back_rect(), lx, ly):
            return ("back", None)
        if _point_in(self.new_rect(), lx, ly):
            return ("new", None)
        count = len(self.store)
        if has_scrollbar_for(count) and _point_in(self._scroll_track_rect(),
                                                  lx, ly):
            handle = self.scroll_handle_rect()
            if _point_in(handle, lx, ly):
                return ("scroll", None)
            return ("scroll_track", None)
        list_w = list_width_for(count)
        if not (LIST_X <= lx < LIST_X + list_w and
                LIST_Y <= ly < LIST_Y + LIST_H):
            return (None, None)
        rel_x = lx - LIST_X
        rel_y = ly - LIST_Y + self.scroll_pos
        profiles = self.sorted_profiles()
        for idx, prof in enumerate(profiles):
            top = row_top(idx)
            if top <= rel_y < top + ROW_H:
                pid = str(prof["id"])
                if top + BUTTON_Y <= rel_y < top + BUTTON_Y + BUTTON_SIZE:
                    btns = self.row_button_rects(top, list_w)
                    for name in ("play", "favorite", "rename", "delete"):
                        if _point_in(btns[name], rel_x, rel_y):
                            return (name, pid)
                return ("row", pid)
        return (None, None)

    def _recompute_hover(self):
        if self._closed:
            return False
        part, pid = self.hit_test(*self.mouse_logical)
        changed = (part != self.hover_part or pid != self.hover_pid)
        self.hover_part, self.hover_pid = part, pid
        return changed

    def _hovered_row_pid(self):
        if self.modal is not None:
            return None
        if self.hover_pid is not None and self.hover_part in (
                "row", "play", "favorite", "rename", "delete"):
            return self.hover_pid
        return None

    def pointer_move(self, lx: float, ly: float):
        self.mouse_logical = (float(lx), float(ly))
        changed = self._recompute_hover()
        if changed:
            self.redraw()
            if self._hovered_row_pid() is not None:
                self._last_anim_row = hover_anim_row()
        self._sync_anim()
        return changed

    # ---------------- 鼠标事件 ----------------
    def _to_logical(self, event):
        return (event.x / self.scale, event.y / self.scale)

    def _on_motion(self, event):
        lx, ly = self._to_logical(event)
        self.pointer_move(lx, ly)

    def _on_leave(self, _event=None):
        """鼠标离开面板窗口：清掉行/按钮/滚动条 hover，停掉 hover 行走动画。

        拖动滚动条期间保留状态：Tk 会继续把 B1-Motion 发给按住按钮的窗口。
        """
        if self._closed or self._drag_scroll:
            return
        self.mouse_logical = (-1.0, -1.0)
        changed = self._recompute_hover()
        if changed:
            self.redraw()
        self._sync_anim()

    def _on_click(self, event):
        lx, ly = self._to_logical(event)
        self.pointer_click(lx, ly)

    def _on_double(self, event):
        lx, ly = self._to_logical(event)
        if self.modal is not None:
            return
        part, pid = self.hit_test(lx, ly)
        # 原版 OnLeftDoubleClick：双击行区域（非按钮）开始游戏/切换外观
        if part == "row" and pid is not None:
            self.play_profile(pid)

    def pointer_click(self, lx: float, ly: float):
        if self._closed:
            return
        self.mouse_logical = (float(lx), float(ly))
        part, pid = self.hit_test(lx, ly)
        self.hover_part, self.hover_pid = part, pid
        if self.modal is not None:
            if part == "rename_submit":
                self.submit_rename(self.modal.get("text", ""))
            elif part == "rename_cancel":
                self.cancel_modal()
            elif part == "modal_yes":
                self.confirm_delete()
            elif part == "modal_no":
                self.cancel_modal()
            else:
                self.redraw()
            return
        if part == "back":
            self.close()
            return
        if part == "new":
            self._click_new()
            return
        if part in ("scroll", "scroll_track"):
            count = len(self.store)
            if not has_scrollbar_for(count):
                return
            handle = self.scroll_handle_rect()
            if part == "scroll" and handle is not None:
                self._drag_scroll = True
                self._drag_offset = float(ly) - float(handle[1])
            else:
                handle_h = handle[3] if handle else 0
                # 原版 UIScrollbar.LeftMouseDown: handleRectangle.Height >> 1
                self._drag_offset = float(handle_h // 2)
                self._scroll_to_handle(ly)
                self.redraw()
            return
        if pid is not None:
            if part == "play":
                self.play_profile(pid)
                return
            if part == "favorite":
                self.toggle_favorite(pid)
                return
            if part == "rename":
                self.open_rename(pid)
                return
            if part == "delete":
                self.open_delete(pid)
                return
        self._recompute_hover()
        self.redraw()

    def _on_drag(self, event):
        lx, ly = self._to_logical(event)
        self.mouse_logical = (float(lx), float(ly))
        if self._drag_scroll:
            self._scroll_to_handle(ly)
            self.redraw()
        else:
            self.pointer_move(lx, ly)

    def _on_release(self, event):
        if self._drag_scroll:
            self._drag_scroll = False
            self._recompute_hover()
            self.redraw()

    def _on_wheel(self, event):
        if self._closed or self.modal is not None:
            return
        try:
            delta = float(event.delta)
        except Exception:
            return
        # 原版 UIList：ViewPosition -= evt.ScrollWheelValue
        self.scroll_by(delta)

    def _on_escape(self, _event=None):
        self._on_key(_KeyEvent(keysym="Escape", char=""))

    # ---------------- 操作 ----------------
    def _click_new(self):
        pet = self.pet
        self.close()
        cb = getattr(pet, "create_appearance", None)
        if callable(cb):
            try:
                cb(return_to_select=True)
            except TypeError:
                cb()
            return
        cc.open_panel(pet, create_new=True)

    def play_profile(self, pid):
        pid = str(pid)
        prof = self.store.get(pid)
        if prof is None:
            return False
        flush = getattr(self.pet, "_flush_appearance_playtime", None)
        if callable(flush):
            try:
                flush()
            except Exception:
                pass
        form = appearances.form_for(pid)
        try:
            self.pet.switch_form(form)
        except Exception:
            return False
        self.close()
        return True

    def toggle_favorite(self, pid):
        pid = str(pid)
        state = self.store.toggle_favorite(pid)
        if state is None:
            return False
        self._save()
        self._recompute_hover()
        self.redraw()
        return state

    def open_rename(self, pid):
        pid = str(pid)
        prof = self.store.get(pid)
        if prof is None:
            return False
        self.modal = {"type": "rename", "pid": pid,
                      "text": str(prof["character"].name or "")}
        self._cancel_anim()
        self._start_blink()
        self._recompute_hover()
        self.redraw()
        return True

    def submit_rename(self, text):
        if not self.modal or self.modal.get("type") != "rename":
            return False
        pid = self.modal.get("pid")
        new_name = str(text or "").strip()[:20]
        ok = self.store.rename(pid, new_name)
        if ok:
            prof = self.store.get(pid)
            # 重命名的是当前激活外观时，同步运行中角色名，避免桌宠内部还拿旧名字
            if (prof is not None and
                    getattr(self.pet, "appearances", None) is self.store and
                    self.store.active_id == pid):
                try:
                    self.pet.character.name = prof["character"].name
                    character.current().name = prof["character"].name
                except Exception:
                    pass
            self._save()
        self._cancel_blink()
        self.modal = None
        self._recompute_hover()
        self._sync_anim()
        self.redraw()
        return ok

    def open_delete(self, pid):
        pid = str(pid)
        prof = self.store.get(pid)
        if prof is None:
            return False
        # 原版：收藏角色删除按钮不挂点击事件（hover 提示「无法删除（已收藏）」）
        if prof.get("favorite"):
            return False
        self.modal = {"type": "delete", "pid": pid}
        self._cancel_anim()
        self._recompute_hover()
        self.redraw()
        return True

    def confirm_delete(self):
        if not self.modal or self.modal.get("type") != "delete":
            return False
        pid = self.modal.get("pid")
        prof = self.store.get(pid)
        if prof is None:
            self.modal = None
            self.redraw()
            return False
        if prof.get("favorite"):
            self.cancel_modal()
            return False
        ok = self.delete_profile(pid)
        return ok

    def delete_profile(self, pid):
        pid = str(pid)
        prof = self.store.get(pid)
        if prof is None or prof.get("favorite"):
            return False
        remover = getattr(self.pet, "remove_appearance", None)
        if callable(remover):
            ok = bool(remover(pid))
        else:
            ok = self.store.delete(pid)
            self.store.sync_registry()
            if ok:
                self._save()
        self._invalidate_preview(pid)
        self.modal = None
        self._clamp_scroll()
        self._recompute_hover()
        self._sync_anim()
        self.redraw()
        return ok

    def cancel_modal(self):
        if self.modal is None:
            return False
        self._cancel_blink()
        self.modal = None
        self._recompute_hover()
        self._sync_anim()
        self.redraw()
        return True

    # ---------------- 键盘 ----------------
    def _clipboard_paste(self):
        try:
            txt = self.win.clipboard_get()
        except Exception:
            return ""
        txt = str(txt or "").replace("\r", " ").replace("\n", " ").replace("\t", " ")
        return "".join(c for c in txt if c.isprintable())[:20]

    def _on_key(self, event):
        if self._closed:
            return
        keysym = str(getattr(event, "keysym", "") or "")
        ch = str(getattr(event, "char", "") or "")
        state = int(getattr(event, "state", 0) or 0)
        ctrl = bool(state & 0x4)
        if self.modal is not None:
            mtype = self.modal.get("type")
            if mtype == "rename":
                if keysym == "Escape":
                    self.cancel_modal()
                    return
                if keysym in ("Return", "KP_Enter"):
                    self.submit_rename(self.modal.get("text", ""))
                    return
                if keysym == "BackSpace":
                    self.modal["text"] = str(self.modal.get("text", ""))[:-1]
                    self.redraw()
                    return
                if (ctrl and keysym.lower() == "v") or ch == "\x16":
                    add = self._clipboard_paste()
                    if add:
                        cur = str(self.modal.get("text", ""))
                        self.modal["text"] = (cur + add)[:20]
                        self.redraw()
                    return
                if ctrl:
                    return
                if ch and ch.isprintable() and ch not in ("\r", "\n", "\t"):
                    cur = str(self.modal.get("text", ""))
                    if len(cur) < 20:
                        self.modal["text"] = (cur + ch)[:20]
                        self.redraw()
                return
            if mtype == "delete":
                if keysym in ("Escape", "Return", "KP_Enter"):
                    # 安全默认：回车/ESC 都先当作「否」，确认删除必须点「是」
                    self.cancel_modal()
                return
        if keysym == "Escape":
            self.close()

    # ---------------- 定时器 ----------------
    def _cancel_anim(self):
        if self._anim_job is not None:
            try:
                self.win.after_cancel(self._anim_job)
            except Exception:
                pass
            self._anim_job = None
        self._last_anim_row = None

    def _sync_anim(self):
        if self._closed:
            return
        pid = self._hovered_row_pid()
        if pid is None:
            self._cancel_anim()
            return
        if self._anim_job is None:
            try:
                # 原版每帧按 GlobalTimeWrappedHourly/0.07 取帧；这里用 20ms 轮询，
                # 只在帧号真的变化时重绘，避免 70ms 定时器和 0.07s 帧长拍频跳帧。
                self._anim_job = self.win.after(20, self._anim_tick)
            except Exception:
                self._anim_job = None

    def _anim_tick(self):
        self._anim_job = None
        if self._closed:
            return
        if self._hovered_row_pid() is None:
            self._last_anim_row = None
            return
        row = hover_anim_row()
        if row != self._last_anim_row:
            self._last_anim_row = row
            self.redraw()
        if not self._closed and self._hovered_row_pid() is not None:
            try:
                self._anim_job = self.win.after(20, self._anim_tick)
            except Exception:
                self._anim_job = None

    def _cancel_blink(self):
        if self._blink_job is not None:
            try:
                self.win.after_cancel(self._blink_job)
            except Exception:
                pass
            self._blink_job = None

    def _start_blink(self):
        self._cancel_blink()
        self._cursor_on = True
        if self._closed:
            return
        try:
            self._blink_job = self.win.after(450, self._blink_tick)
        except Exception:
            self._blink_job = None

    def _blink_tick(self):
        self._blink_job = None
        if self._closed:
            return
        if not self.modal or self.modal.get("type") != "rename":
            return
        self._cursor_on = not self._cursor_on
        self.redraw()
        try:
            self._blink_job = self.win.after(450, self._blink_tick)
        except Exception:
            self._blink_job = None

    # ---------------- 绘制 ----------------
    def _draw_inner_panel(self, img: Image.Image, x: int, y: int,
                          w: int, h: int = INFO_H):
        """UIPanel.DrawPanel(inner_panel_background.png 24x27)：左8/中8拉伸/右8。"""
        if w <= 0 or h <= 0:
            return
        tex = theme.texture("inner_panel_background.png")
        if tex.width < 24 or tex.height != 27:
            piece = tex.resize((max(1, w), max(1, h)), Image.NEAREST)
            _composite_clipped(img, piece, int(x), int(y))
            return
        left = tex.crop((0, 0, 8, 27))
        mid_src = tex.crop((8, 0, 16, 27))
        right = tex.crop((16, 0, 24, 27))
        mid_w = max(0, w - 16)
        piece = Image.new("RGBA", (w, 27), (0, 0, 0, 0))
        piece.alpha_composite(left, (0, 0))
        if mid_w > 0:
            piece.alpha_composite(mid_src.resize((mid_w, 27), Image.NEAREST), (8, 0))
        piece.alpha_composite(right, (w - 8, 0))
        _composite_clipped(img, piece, int(x), int(y))

    def _row_layer_key(self, prof: dict, list_w: int):
        ch = prof["character"]
        pid = str(prof["id"])
        part = self.hover_part if (self.hover_pid == pid and
                                   self.modal is None) else None
        hovered = part in ("row", "play", "favorite", "rename", "delete")
        if hovered:
            anim = hover_anim_row()
            part_key = part if part in ("play", "favorite", "rename",
                                        "delete") else "row"
        else:
            anim, part_key = 0, None
        return (pid, int(list_w), _profile_visual_tag(ch),
                str(ch.name or ""), bool(prof.get("favorite")),
                format_playtime(prof.get("play_seconds", 0.0)),
                part_key, int(anim))

    def _row_layer(self, prof: dict, list_w: int,
                   key=None) -> Image.Image:
        """渲染/复用单行 RGBA 逻辑图（悬停帧、文本、按钮都缓存在内）。"""
        if key is None:
            key = self._row_layer_key(prof, list_w)
        got = self._row_layer_cache.get(key)
        if got is not None:
            return got
        row = Image.new("RGBA", (list_w, ROW_H), (0, 0, 0, 0))
        self._draw_row(row, prof, 0, list_w)
        if len(self._row_layer_cache) > 300:
            self._row_layer_cache.clear()
        self._row_layer_cache[key] = row
        return row

    def _draw_row(self, layer: Image.Image, prof: dict, top: int,
                  list_w: int):
        ch = prof["character"]
        pid = str(prof["id"])
        hovered_row = (self.hover_pid == pid and
                       self.hover_part in ("row", "play", "favorite",
                                           "rename", "delete") and
                       self.modal is None)
        part = self.hover_part if (self.hover_pid == pid and
                                   self.modal is None) else None
        row = Image.new("RGBA", (list_w, ROW_H), (0, 0, 0, 0))
        if hovered_row:
            bg = cc.make_panel(list_w, ROW_H, bg_rgb=ROW_HOVER_BG, bg_alpha=255,
                               border=True, border_rgb=ROW_HOVER_BORDER,
                               border_alpha=255)
        else:
            # 原版 BorderColor=(89,116,213)*0.7 → (62,81,149,178)
            bg = cc.make_panel(list_w, ROW_H, bg_rgb=ROW_BG, bg_alpha=ROW_ALPHA,
                               border=True, border_rgb=ROW_BORDER,
                               border_alpha=178)
        row.alpha_composite(bg, (0, 0))

        # 1) 角色预览框 59x58 + 玩家预览 40x56（原版落点 (19,4)）
        pbg = theme.texture("playerbackground.png")
        row.alpha_composite(pbg, (PLAYER_BG_X, PLAYER_BG_Y))
        if hovered_row:
            p_row = hover_anim_row()
        else:
            p_row = 0
        frame = self._preview(pid, ch, p_row)
        row.alpha_composite(frame, (PREVIEW_FRAME_X, PREVIEW_FRAME_Y))

        draw = ImageDraw.Draw(row)
        # 2) 角色名：原版 UITextPanel/UIText 统一 MouseText scale=1（px16/stroke1）
        name = str(ch.name or "")
        draw_text(draw, CONTENT_NAME_X, 4, name, px=16, anchor="la",
                  stroke=1)

        # 3) divider.png 8x4 横向拉伸
        div = theme.texture("divider.png")
        dw = max(1, list_w - CONTENT_DIVIDER_X)
        d_img = div.resize((dw, 4), Image.NEAREST)
        _composite_clipped(row, d_img, CONTENT_DIVIDER_X, CONTENT_DIVIDER_Y)

        # 4) 信息面板 1：生命 / 魔力
        info_y = CONTENT_INFO_Y
        w1, w2, w3 = info_panel_widths(list_w)
        self._draw_inner_panel(row, INFO_X, info_y, w1, INFO_H)
        heart = theme.texture("heart.png")
        mana = theme.texture("mana.png")
        row.alpha_composite(heart, (INFO_X + 5, info_y + 2))
        draw_text(draw, INFO_X + 32, info_y + 3, f"{LIFE_VALUE}{LIFE_TEXT}",
                  px=16, anchor="la", stroke=1)
        row.alpha_composite(mana, (INFO_X + 102, info_y + 2))
        draw_text(draw, INFO_X + 129, info_y + 3, f"{MANA_VALUE}{MANA_TEXT}",
                  px=16, anchor="la", stroke=1)

        # 5) 信息面板 2：难度（原版固定经典；文字 x 居中、y 仍为 val.y+3）
        self._draw_inner_panel(row, INFO2_X, info_y, w2, INFO_H)
        tx2 = INFO2_X + w2 / 2.0 - text_width(TEXT_CLASSIC, 16) / 2.0
        draw_text(draw, tx2, info_y + 3, TEXT_CLASSIC, px=16, anchor="la",
                  stroke=1)

        # 6) 信息面板 3：游玩时数（右侧留 6px 内边距）
        if w3 > 0:
            self._draw_inner_panel(row, INFO3_X, info_y, w3, INFO_H)
            play_txt = format_playtime(prof.get("play_seconds", 0.0))
            tx3 = INFO3_X + w3 / 2.0 - text_width(play_txt, 16) / 2.0
            draw_text(draw, tx3, info_y + 3, play_txt, px=16, anchor="la",
                      stroke=1)

        # 7) 行内 22x22 按钮（UIImageButton：常态 alpha 0.4 / 收藏 0.8，hover 1.0）
        btns = self.row_button_rects(0, list_w)
        fav = bool(prof.get("favorite"))
        specs = (
            ("play", "button_play.png", 1.0, 0.4),
            ("favorite", "button_favorite_active.png" if fav
             else "button_favorite_inactive.png", 1.0, 0.8 if fav else 0.4),
            ("rename", "button_rename.png", 1.0, 0.4),
            ("delete", "button_delete.png", 1.0, 0.4),
        )
        for name, tex_name, a_on, a_off in specs:
            bx, by, bw, bh = btns[name]
            a = a_on if part == name else a_off
            row.alpha_composite(_texture(tex_name, a), (bx, by))

        # 8) 悬停按钮标签（原版：label 在 (innerX+80, bottom-3)；
        #    delete label 右对齐 innerRight-30）
        label_y = BUTTON_Y + BUTTON_SIZE / 2.0
        if part == "play":
            draw_text(draw, 86, label_y, TEXT_PLAY, px=16, anchor="lm",
                      stroke=1)
        elif part == "favorite":
            draw_text(draw, 86, label_y,
                      TEXT_UNFAVORITE if fav else TEXT_FAVORITE,
                      px=16, anchor="lm", stroke=1)
        elif part == "rename":
            draw_text(draw, 86, label_y, TEXT_RENAME, px=16, anchor="lm",
                      stroke=1)
        elif part == "delete":
            draw_text(draw, list_w - 36, label_y,
                      TEXT_CANNOT_DELETE if fav else TEXT_DELETE,
                      px=16, anchor="rm", stroke=1)

        _composite_clipped(layer, row, 0, int(top))

    def _draw_scrollbar(self, img: Image.Image, count: int, ox: int = 0,
                        oy: int = 0):
        if not has_scrollbar_for(count):
            return

        def draw_bar(tex: Image.Image, rect):
            top_r, mid_r, bot_r = scrollbar_bar_rects(rect)
            top = tex.crop((0, 0, tex.width, 6))
            mid = tex.crop((0, 6, tex.width, 10))
            bot = tex.crop((0, tex.height - 6, tex.width, tex.height))
            for piece, (rx, ry, rw, rh) in (
                    (top, top_r), (mid, mid_r), (bot, bot_r)):
                if rw <= 0 or rh <= 0:
                    continue
                if piece.size != (rw, rh):
                    piece = piece.resize((rw, rh), Image.NEAREST)
                _composite_clipped(img, piece, rx - ox, ry - oy)

        # 轨道 UIScrollbar.DrawBar(scrollbar.png, 20x726)
        draw_bar(theme.texture("scrollbar.png"),
                 (SCROLLBAR_X, SCROLLBAR_Y, SCROLLBAR_W, SCROLLBAR_H))
        handle = self.scroll_handle_rect()
        if handle is None:
            return
        alpha = 1.0 if (self._drag_scroll or
                        (self.hover_part == "scroll" and
                         self.modal is None)) else 0.85
        draw_bar(_with_alpha(theme.texture("scrollbarinner.png"), alpha),
                 handle)

    def _draw_bottom_button(self, img: Image.Image, rect, label, hovered):
        x, y, w, h = rect
        if hovered:
            panel = cc.make_panel(w, h, bg_rgb=BUTTON_HOVER_BG, bg_alpha=255,
                                  border=True, border_rgb=OUR_FAVORITE)
        else:
            panel = cc.make_panel(w, h, bg_rgb=BUTTON_BG, bg_alpha=BUTTON_ALPHA,
                                  border=True, border_rgb=(0, 0, 0))
        img.alpha_composite(panel, (x, y))
        draw = ImageDraw.Draw(img)
        # 原版 DrawBorderStringBig：3×3 个 ±1px 黑色副本（即 1px 描边）
        draw_text(draw, x + w / 2.0, y + h / 2.0, label, px=BOTTOM_TEXT_PX,
                  anchor="center", stroke=1)

    def _draw_overlay_rename(self, img: Image.Image):
        backdrop = Image.new("RGBA", (LOGICAL_W, LOGICAL_H), MODAL_BACKDROP)
        img.alpha_composite(backdrop, (0, 0))
        draw = ImageDraw.Draw(img)
        lx, ly, lw, lh = self.rename_label_rect()
        draw_text(draw, LOGICAL_W / 2.0, ly + lh / 2.0, TEXT_RENAME_TITLE,
                  px=28, anchor="center", stroke=2)
        tx, ty, tw, th = self.rename_textbox_rect()
        text = str(self.modal.get("text", "")) if self.modal else ""
        draw_text(draw, LOGICAL_W / 2.0, ty + th / 2.0, text, px=29,
                  anchor="center", stroke=2)
        if self._cursor_on:
            cur_x = LOGICAL_W / 2.0 + text_width(text, 29) / 2.0 + 1
            draw_text(draw, cur_x, ty + th / 2.0, "|", px=29, anchor="lm",
                      stroke=1)
        for rect, label, hit in (
                (self.rename_submit_rect(), "提交", "rename_submit"),
                (self.rename_cancel_rect(), "取消", "rename_cancel")):
            sx, sy, sw, sh = rect
            hov = (self.hover_part == hit and self.modal is not None)
            draw_text(draw, sx + sw / 2.0, sy + sh / 2.0, label,
                      px=32 if hov else 27, anchor="center", stroke=2,
                      fill=WHITE if hov else (192, 192, 192, 255))

    def _draw_overlay_delete(self, img: Image.Image):
        backdrop = Image.new("RGBA", (LOGICAL_W, LOGICAL_H), MODAL_BACKDROP)
        img.alpha_composite(backdrop, (0, 0))
        draw = ImageDraw.Draw(img)
        pid = self.modal.get("pid") if self.modal else None
        prof = self.store.get(pid) if pid is not None else None
        name = str(prof["character"].name or "") if prof is not None else ""
        px, py, pw, ph = self.delete_prompt_rect()
        draw_text(draw, LOGICAL_W / 2.0, py + ph / 2.0,
                  f"{TEXT_DELETE} {name}?", px=28, anchor="center", stroke=2)
        for rect, label, hit in (
                (self.delete_yes_rect(), TEXT_YES, "modal_yes"),
                (self.delete_no_rect(), TEXT_NO, "modal_no")):
            bx, by, bw, bh = rect
            hov = (self.hover_part == hit and self.modal is not None)
            draw_text(draw, bx + bw / 2.0, by + bh / 2.0, label,
                      px=32 if hov else 27, anchor="center", stroke=2,
                      fill=WHITE if hov else (192, 192, 192, 255))

    def render_image(self) -> Image.Image:
        """渲染当前整窗逻辑图（测试与 Tk 显示共用；不涉及窗口状态）。"""
        img = Image.new("RGBA", (LOGICAL_W, LOGICAL_H), (0, 0, 0, 0))
        # 1) 容器面板 UIPanel(650x750)：BackgroundColor=(33,43,79)*0.8
        container = cc.make_panel(CONTAINER_W, CONTAINER_H,
                                  bg_rgb=CONTAINER_BG,
                                  bg_alpha=CONTAINER_ALPHA,
                                  border=True, border_rgb=(0, 0, 0))
        img.alpha_composite(container, (0, CONTAINER_Y))

        # 2) 列表层（裁剪在 626x726 / 601x726 视口内）
        profiles = self.sorted_profiles()
        count = len(profiles)
        self._clamp_scroll()
        has_scroll = has_scrollbar_for(count)
        list_w = list_width_for(count)
        layer = Image.new("RGBA", (list_w, LIST_H), (0, 0, 0, 0))
        for idx, prof in enumerate(profiles):
            top = row_top(idx) - int(round(self.scroll_pos))
            if top + ROW_H <= 0 or top >= LIST_H:
                continue
            _composite_clipped(layer, self._row_layer(prof, list_w), 0, top)
        img.alpha_composite(layer, (LIST_X, LIST_Y))

        # 3) 滚动条（容器内，位于列表之后）
        if has_scroll:
            self._draw_scrollbar(img, count)

        # 4) 标题 UITextPanel(UI.SelectPlayer, 0.8, large) 居中，底边压着面板顶
        tx, ty, tw, th = self.title_panel_rect()
        title = cc.make_panel(tw, th, bg_rgb=TITLE_BG, bg_alpha=255,
                              border=True, border_rgb=(0, 0, 0))
        img.alpha_composite(title, (tx, ty))
        draw = ImageDraw.Draw(img)
        # 标题 UITextPanel(large:true) 同用 DrawBorderStringBig（1px 描边）
        draw_text(draw, tx + tw / 2.0, ty + th / 2.0, TEXT_SELECT,
                  px=TITLE_TEXT_PX, anchor="center", stroke=1)

        # 5) 底部 返回 / 新建
        self._draw_bottom_button(img, self.back_rect(), TEXT_BACK,
                                 self.hover_part == "back" and self.modal is None)
        self._draw_bottom_button(img, self.new_rect(), TEXT_NEW,
                                 self.hover_part == "new" and self.modal is None)

        # 6) 弹层（重命名 / 删除确认）
        if self.modal is not None:
            if self.modal.get("type") == "rename":
                self._draw_overlay_rename(img)
            elif self.modal.get("type") == "delete":
                self._draw_overlay_delete(img)
        return img

    # ---------------- 分层快速绘制（悬停动画/滚动不整窗重绘） ----------------
    def _bg_rgb_tuple(self):
        hx = str(self.bg_key).lstrip("#")
        return tuple(int(hx[i:i + 2], 16) for i in (0, 2, 4))

    def _scaled_photo(self, key, builder):
        """按 key 复用 PhotoImage；builder 返回逻辑/物理尺寸已定的 RGB 图。"""
        ph = self._layer_cache.get(key)
        if ph is not None:
            self._layer_cache.move_to_end(key)
            return ph
        rgb = builder()
        ph = ImageTk.PhotoImage(rgb, master=self.canvas)
        if len(self._layer_cache) > 160:
            while len(self._layer_cache) > 128:
                self._layer_cache.popitem(last=False)
        self._layer_cache[key] = ph
        return ph

    def _resize_rgb(self, rgb, tw, th):
        if abs(self.scale - 1.0) <= 1e-6 or rgb.size == (tw, th):
            return rgb
        return rgb.resize((tw, th), Image.NEAREST)

    def _ensure_fast_bg(self):
        if self._fast_bg_rgb is None:
            container = cc.make_panel(
                CONTAINER_W, CONTAINER_H, bg_rgb=CONTAINER_BG,
                bg_alpha=CONTAINER_ALPHA, border=True, border_rgb=(0, 0, 0))
            full = Image.new("RGBA", (LOGICAL_W, LOGICAL_H), (0, 0, 0, 0))
            full.alpha_composite(container, (0, CONTAINER_Y))
            self._fast_bg_rgb = _flatten_rgb(full, self._bg_rgb_tuple())
        return self._scaled_photo(
            ("bg", self.scale),
            lambda: self._resize_rgb(
                self._fast_bg_rgb, self.S(LOGICAL_W), self.S(LOGICAL_H)))

    def _row_photo_for(self, prof, list_w, top, vis_y0, vis_y1):
        row_key = self._row_layer_key(prof, list_w)
        row = self._row_layer(prof, list_w, row_key)
        crop = row.crop((0, int(vis_y0 - top), int(list_w),
                         int(vis_y1 - top)))
        px = self.S(LIST_X)
        py = self.S(LIST_Y + vis_y0)
        dest_w = self.S(LIST_X + list_w) - px
        dest_h = self.S(LIST_Y + vis_y1) - py
        key = ("row", row_key,
               int(vis_y0 - top), crop.height, dest_w, dest_h)

        def build():
            back = self._fast_bg_rgb.crop(
                (LIST_X, LIST_Y + vis_y0,
                 LIST_X + list_w, LIST_Y + vis_y0 + crop.height))
            back.paste(crop, (0, 0), crop)
            return self._resize_rgb(back, dest_w, dest_h)

        return self._scaled_photo(key, build), px, py

    def _scroll_photo_for(self, count):
        handle = self.scroll_handle_rect()
        hover = bool(self._drag_scroll or
                     (self.hover_part == "scroll" and self.modal is None))
        key = ("scroll", count, handle, hover, self.scale)

        def build():
            strip = Image.new("RGBA", (SCROLLBAR_W, LIST_H), (0, 0, 0, 0))
            self._draw_scrollbar(strip, count,
                                 ox=SCROLLBAR_X, oy=SCROLLBAR_Y)
            back = self._fast_bg_rgb.crop(
                (SCROLLBAR_X, SCROLLBAR_Y,
                 SCROLLBAR_X + SCROLLBAR_W, SCROLLBAR_Y + LIST_H))
            back.paste(strip, (0, 0), strip)
            tw = self.S(SCROLLBAR_X + SCROLLBAR_W) - self.S(SCROLLBAR_X)
            th = self.S(SCROLLBAR_Y + LIST_H) - self.S(SCROLLBAR_Y)
            return self._resize_rgb(back, tw, th)

        return self._scaled_photo(key, build)

    def _title_photo(self):
        tx, ty, tw, th = self.title_panel_rect()
        key = ("title", tx, ty, tw, th, self.scale)

        def build():
            panel = cc.make_panel(tw, th, bg_rgb=TITLE_BG, bg_alpha=255,
                                  border=True, border_rgb=(0, 0, 0))
            img = Image.new("RGBA", (tw, th), (0, 0, 0, 0))
            img.alpha_composite(panel, (0, 0))
            draw = ImageDraw.Draw(img)
            draw_text(draw, tw / 2.0, th / 2.0, TEXT_SELECT,
                      px=TITLE_TEXT_PX, anchor="center", stroke=1)
            back = self._fast_bg_rgb.crop((tx, ty, tx + tw, ty + th))
            back.paste(img, (0, 0), img)
            return self._resize_rgb(
                back, self.S(tx + tw) - self.S(tx),
                self.S(ty + th) - self.S(ty))

        return self._scaled_photo(key, build)

    def _button_photo(self, rect, label, hovered):
        x, y, w, h = rect
        key = ("btn", rect, label, bool(hovered), self.scale)

        def build():
            if hovered:
                panel = cc.make_panel(w, h, bg_rgb=BUTTON_HOVER_BG,
                                      bg_alpha=255, border=True,
                                      border_rgb=OUR_FAVORITE)
            else:
                panel = cc.make_panel(w, h, bg_rgb=BUTTON_BG,
                                      bg_alpha=BUTTON_ALPHA, border=True,
                                      border_rgb=(0, 0, 0))
            img = Image.new("RGBA", (w, h), (0, 0, 0, 0))
            img.alpha_composite(panel, (0, 0))
            draw = ImageDraw.Draw(img)
            draw_text(draw, w / 2.0, h / 2.0, label, px=BOTTOM_TEXT_PX,
                      anchor="center", stroke=1)
            back = self._fast_bg_rgb.crop((x, y, x + w, y + h))
            back.paste(img, (0, 0), img)
            return self._resize_rgb(
                back, self.S(x + w) - self.S(x), self.S(y + h) - self.S(y))

        return self._scaled_photo(key, build)

    def _fast_set_item(self, slot, photo, x, y, tags=()):
        self._fast_active[slot] = photo
        prev = self._fast_item_state.get(slot)
        iid = self._fast_items.get(slot)
        if iid is None:
            iid = self.canvas.create_image(x, y, anchor="nw", image=photo,
                                           tags=tags)
            self._fast_items[slot] = iid
            self._fast_item_state[slot] = (photo, x, y)
            return iid, True
        if prev is None or prev[0] is not photo:
            self.canvas.itemconfig(iid, image=photo, state="normal")
        if prev is None or prev[1] != x or prev[2] != y:
            self.canvas.coords(iid, x, y)
        self._fast_item_state[slot] = (photo, x, y)
        return iid, False

    def _redraw_layered(self):
        profiles = self.sorted_profiles()
        count = len(profiles)
        self._clamp_scroll()
        has_scroll = has_scrollbar_for(count)
        list_w = list_width_for(count)
        # 先算好底图与可见行贴图，再切换图元；从整窗模式切回时不会先清屏再阻塞生成
        bgph = self._ensure_fast_bg()
        needed = {}
        for idx, prof in enumerate(profiles):
            top = row_top(idx) - int(round(self.scroll_pos))
            if top + ROW_H <= 0 or top >= LIST_H:
                continue
            vis_y0 = max(0, top)
            vis_y1 = min(LIST_H, top + ROW_H)
            pid = str(prof["id"])
            ph, px, py = self._row_photo_for(prof, list_w, top,
                                             vis_y0, vis_y1)
            needed[pid] = (ph, px, py)
        if not self._fast_mode:
            self.canvas.delete("all")
            self._fast_items.clear()
            self._fast_item_state.clear()
            self._fast_row_items.clear()
            self._fast_row_state.clear()
            self._fast_active.clear()
            self._canvas_item = None
            self._fast_mode = True
        self._fast_set_item("bg", bgph, 0, 0)
        for pid in list(self._fast_row_items):
            if pid not in needed:
                try:
                    self.canvas.delete(self._fast_row_items.pop(pid))
                except Exception:
                    self._fast_row_items.pop(pid, None)
                self._fast_row_state.pop(pid, None)
                self._fast_active.pop("row:" + pid, None)
        new_row = False
        for pid, (ph, px, py) in needed.items():
            self._fast_active["row:" + pid] = ph
            iid = self._fast_row_items.get(pid)
            prev = self._fast_row_state.get(pid)
            if iid is None:
                iid = self.canvas.create_image(
                    px, py, anchor="nw", image=ph, tags=("row",))
                self._fast_row_items[pid] = iid
                new_row = True
            else:
                if prev is None or prev[0] is not ph:
                    self.canvas.itemconfig(iid, image=ph, state="normal")
                if prev is None or prev[1] != px or prev[2] != py:
                    self.canvas.coords(iid, px, py)
            self._fast_row_state[pid] = (ph, px, py)

        # 滚动条
        created_any = False
        if has_scroll:
            sph = self._scroll_photo_for(count)
            _iid, made = self._fast_set_item(
                "scroll", sph, self.S(SCROLLBAR_X), self.S(SCROLLBAR_Y))
            created_any = created_any or made
        else:
            iid = self._fast_items.pop("scroll", None)
            if iid is not None:
                self.canvas.delete(iid)
            self._fast_item_state.pop("scroll", None)
            self._fast_active.pop("scroll", None)

        # 标题与底部按钮（最后画，盖在列表之上，和整窗渲染顺序一致）
        tx, ty, _tw, _th = self.title_panel_rect()
        _iid, made = self._fast_set_item(
            "title", self._title_photo(), self.S(tx), self.S(ty))
        created_any = created_any or made
        _iid, made = self._fast_set_item(
            "back", self._button_photo(
                self.back_rect(), TEXT_BACK,
                self.hover_part == "back" and self.modal is None),
            self.S(self.back_rect()[0]), self.S(self.back_rect()[1]))
        created_any = created_any or made
        _iid, made = self._fast_set_item(
            "new", self._button_photo(
                self.new_rect(), TEXT_NEW,
                self.hover_part == "new" and self.modal is None),
            self.S(self.new_rect()[0]), self.S(self.new_rect()[1]))
        created_any = created_any or made
        # 只有新建了 item 才需要重排叠放（滚动/悬停动画帧不产生新 item）
        if new_row or created_any or getattr(self, "_fast_need_raise", True):
            for slot in ("scroll", "title", "back", "new"):
                if slot in self._fast_items:
                    self.canvas.tag_raise(self._fast_items[slot])
            self._fast_need_raise = False

    def _redraw_full(self):
        # 先把整窗图与 PhotoImage 建好，再切换图元；中途异常时保留旧画面，
        # 不会出现先清屏、阻塞渲染期间露黑块的情况。
        pil = self.render_image()
        ph = self._photo_for(pil)
        if self._fast_mode:
            self._fast_items.clear()
            self._fast_item_state.clear()
            self._fast_row_items.clear()
            self._fast_row_state.clear()
            self._fast_active.clear()
            self._fast_mode = False
            self._fast_need_raise = True
        self._photo = ph
        self.canvas.delete("all")
        self._canvas_item = self.canvas.create_image(
            0, 0, anchor="nw", image=ph)

    def redraw(self):
        if self._closed:
            return
        if self.modal is not None:
            try:
                self._redraw_full()
            except Exception:
                pass
            return
        try:
            self._redraw_layered()
        except Exception:
            try:
                self._redraw_full()
            except Exception:
                pass

    # ---------------- 关闭 ----------------
    def close(self):
        if self._closed:
            return
        self._closed = True
        self._cancel_anim()
        self._cancel_blink()
        try:
            _vis(self.pet).unregister_window(self.win)
        except Exception:
            pass
        try:
            self.win.destroy()
        except Exception:
            pass
        self._photos.clear()
        try:
            if getattr(self.pet, "_char_select_panel", None) is self:
                self.pet._char_select_panel = None
        except Exception:
            pass


class _KeyEvent:
    """测试/内部用：模拟 Tk keyboard event 的最小字段。"""
    def __init__(self, keysym="", char="", state=0):
        self.keysym = keysym
        self.char = char
        self.state = state


def open_panel(pet):
    """打开「我的外观」角色选择面板；已有旧面板先关掉。"""
    old = getattr(pet, "_char_select_panel", None)
    if old is not None:
        try:
            old.close()
        except Exception:
            pass
    old_c = getattr(pet, "_char_creator_panel", None)
    if old_c is not None:
        try:
            old_c.close()
        except Exception:
            pass
    panel = CharacterSelectPanel(pet)
    try:
        pet._char_select_panel = panel
    except Exception:
        pass
    return panel