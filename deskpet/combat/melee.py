# -*- coding: utf-8 -*-
"""铜短剑近战挥刺（原版 ItemID 3507 / ProjectileID 938 / AI_161）.

原版数值（1.4.5.8 反编译 Item.cs case 3507 + Projectile.cs DefaultToShortsword + AI_161）：
- 物品：伤害 5、击退 4、useTime/useAnimation 13 tick、shootSpeed 2.1、
  noMelee=true、autoReuse=false、暴击率走玩家默认 4%。
- 弹幕 938：friendly/melee、penetrate=-1（无限穿透）、tileCollide=false、
  extraUpdates=1（每游戏 tick 更新 2 次）、localNPCHitCooldown=10。
- 每次 Update：rotation = velocity.ToRotation() + π/2；ai[0] += 1；
  Center = 玩家 RotatedRelativePoint(MountedCenter) + velocity * (ai[0] - 1)；
  ai[0] >= 16 时 Kill（所以实际可见 Update 1..15，共 8 游戏 tick）。
  Opacity = clamp(ai/7) * clamp((16-ai)/(16-12))，前 7 步淡入、12..16 淡出。
- 命中：从 Center 到 Center + velocity*6 的线段，线宽 10*scale（CheckAABBvLineCollision）。

桌宠映射：1 游戏像素 = k 屏幕像素；MountedCenter 用 minion.player_center()
（与雀宝宝同一套玩家锚点）。色键窗口不能真半透明，淡入淡出按原版 opacity
计算后做阈值显示，避免边缘与色键混色发粉。
"""
import math

from PIL import Image, ImageTk

from deskpet import config as og
from deskpet import paths, sfx, timebase
from deskpet.combat import minion as minion_mod

COPPER_SHORTSWORD_ITEM_ID = 3507
COPPER_SHORTSWORD_PROJECTILE_ID = 938
SHORTSWORD_DAMAGE = 5
SHORTSWORD_KNOCKBACK = 4.0
SHORTSWORD_USE_TIME = 13          # tick
SHORTSWORD_USE_ANIMATION = 13     # tick
SHORTSWORD_SHOOT_SPEED = 2.1      # 游戏像素 / Update
AI_TOTAL = 16.0                   # ai[0] >= 16 → Kill
AI_FADE_IN_END = 7.0
AI_FADE_OUT_START = 12.0
AI_EXTRA_UPDATES = 1              # extraUpdates=1 → 每游戏 tick 2 次 Update
HIT_LINE_TICKS = 6.0
HIT_LINE_WIDTH = 10.0             # 游戏像素（CheckAABBvLineCollision lineWidth）
HIT_LOCAL_COOLDOWN = 10           # tick
# 贴图 32x32 里剑身沿左下→右上 45°；视觉上把剑尖对准速度方向需再顺时针 45°
SPRITE_TIP_OFFSET_DEG = 45.0
OPACITY_DRAW_MIN = 0.35           # 色键渲染下限，避免淡入淡出混色发粉


def _clamp01(v: float) -> float:
    return 0.0 if v < 0.0 else (1.0 if v > 1.0 else v)


def _lerp(a: float, b: float, t: float) -> float:
    return a + (b - a) * _clamp01(t)


def use_ticks(pet=None) -> int:
    """原版近战攻速：Player.CapAttackSpeeds 把 meleeSpeed 换成使用时间倍率
    1/meleeSpeed，ApplyItemTime 取 (int)(useTime * 倍率)。
    铜短剑基础 13 tick，Well Fed(+5%) → int(13 / 1.05) = 12 tick。"""
    extra = 0.0
    b = getattr(pet, "buffs", None) if pet is not None else None
    if b is not None:
        try:
            extra = float(b.stats().get("melee_speed", 0.0))
        except Exception:
            extra = 0.0
    speed = min(3.0, max(0.01, 1.0 + extra))
    return max(1, int(SHORTSWORD_USE_TIME / speed))


def use_seconds(pet=None) -> float:
    return use_ticks(pet) / 60.0


def projectile_opacity(ai0: float) -> float:
    """原版 AI_161 的 Opacity 公式（ai[0] 从 1 开始）。"""
    return _clamp01((float(ai0) - 0.0) / AI_FADE_IN_END) * _clamp01(
        (AI_TOTAL - float(ai0)) / (AI_TOTAL - AI_FADE_OUT_START))


def _segment_hits_rect(x0, y0, x1, y1, rx0, ry0, rx1, ry1) -> bool:
    """线段 (x0,y0)-(x1,y1) 是否与轴对齐矩形相交（Liang-Barsky）。"""
    dx = x1 - x0
    dy = y1 - y0
    t0, t1 = 0.0, 1.0
    for p, q in ((-dx, x0 - rx0), (dx, rx1 - x0),
                 (-dy, y0 - ry0), (dy, ry1 - y0)):
        if abs(p) < 1e-12:
            if q < 0.0:
                return False
        else:
            r = q / p
            if p < 0.0:
                if r > t1:
                    return False
                if r > t0:
                    t0 = r
            else:
                if r < t0:
                    return False
                if r < t1:
                    t1 = r
    return t0 <= t1


def _target_box(tg):
    """复用的目标碰撞盒（Mob / GirlTarget / 兔子）。"""
    box = minion_mod.target_box(tg)
    if box is not None:
        return box
    # 兔子：窗口左上角 x,y + w,h，判定盒收紧到中心 76%（同 Bunny.hit_test）
    if hasattr(tg, "w") and hasattr(tg, "h") and hasattr(tg, "x") \
            and hasattr(tg, "y") and not hasattr(tg, "feet_y"):
        try:
            w = float(tg.w)
            h = float(tg.h)
            return (float(tg.x) + w * 0.5, float(tg.y) + h * 0.5,
                    max(1.0, w * 0.38), max(1.0, h * 0.38))
        except (TypeError, ValueError):
            return None
    return None


class StabProjectile:
    """原版 Projectile 938（AI_161_RapierStabs）的单次挥刺实例。"""

    def __init__(self, vx: float, vy: float):
        self.vx = float(vx)          # 游戏像素 / Update
        self.vy = float(vy)
        self.ai0 = 0.0
        self.x = 0.0                 # 当前 Center（屏幕像素）
        self.y = 0.0
        self.opacity = 0.0
        self.hit = set()             # 本次挥刺已命中的目标 id（无限穿透但每个目标只结算一次）

    @property
    def rotation(self) -> float:
        return math.atan2(self.vy, self.vx) + math.pi / 2.0

    @property
    def sprite_direction(self) -> int:
        return -1 if self.vx < 0.0 else 1


class MeleeSystem:
    """短铜剑（铜短剑）近战攻击：管理挥刺弹幕的模拟更新、命中与绘制。"""

    def __init__(self, pet):
        self.pet = pet
        self.stab: StabProjectile | None = None
        self._sheet: Image.Image | None = None
        self._sheet_failed = False
        self._photos: dict = {}
        self._item = None
        self._canvas = None
        self._canvas_kind = None
        self._last_key = None
        self._hidden_canvas = None
        self._ready_at = 0.0
        self._next_attack_at = 0.0
        self.attack_count = 0

    # ---------------- 几何 ---------------- #
    def _k(self) -> float:
        return max(1e-6, float(getattr(self.pet, "k", 1.0)))

    def mounted_center(self):
        """原版 Player.MountedCenter（桌面坐标按 k 缩放）。"""
        mn = getattr(self.pet, "minion", None)
        if mn is not None and hasattr(mn, "player_center"):
            return mn.player_center()
        pet = self.pet
        w, _ = pet._win_size()
        k = self._k()
        return (float(pet.x) + w / 2.0,
                float(pet.stand_feet()) - 23.0 * k)

    def can_use(self, now=None) -> bool:
        now = timebase.now() if now is None else float(now)
        return now >= self._next_attack_at

    # ---------------- 开火 ---------------- #
    def attack(self, tx: float, ty: float, now=None) -> bool:
        """朝屏幕坐标 (tx, ty) 挥刺一次（对应 ItemCheck + SpawnProjectile 938）。"""
        now = timebase.now() if now is None else float(now)
        if now < self._next_attack_at:
            return False
        inv = getattr(self.pet, "inventory", None)
        if inv is not None and inv.count_main("copper_shortsword") <= 0:
            return False
        cx, cy = self.mounted_center()
        dx = float(tx) - cx
        dy = float(ty) - cy
        d = math.hypot(dx, dy)
        if d <= 1e-9:
            dx, dy, d = 1.0, 0.0, 1.0
        vx = dx / d * SHORTSWORD_SHOOT_SPEED
        vy = dy / d * SHORTSWORD_SHOOT_SPEED
        self.stab = StabProjectile(vx, vy)
        self._next_attack_at = now + use_seconds(self.pet)
        self.attack_count += 1
        try:
            sfx.play("swing")
        except Exception:
            pass
        return True

    def cancel(self):
        self.stab = None

    # ---------------- 模拟（60Hz 游戏 tick） ---------------- #
    def _candidate_targets(self):
        pet = self.pet
        out = []
        try:
            if getattr(pet.battle, "active", False) and pet.battle.mob is not None:
                m = pet.battle.mob
                if not getattr(m, "dead", False) and not getattr(m, "leaving", False):
                    out.append(m)
            ev = getattr(pet, "event", None)
            if ev is not None and getattr(ev, "active", False):
                m = getattr(ev, "mob", None)
                if m is not None and not getattr(m, "dead", False) \
                        and not getattr(m, "leaving", False):
                    out.append(m)
                elif m is None and getattr(ev, "state", "") in (
                        "spawn", "wait", "transform"):
                    g = getattr(ev, "girl_target", None)
                    if g is not None:
                        out.append(g)
            bunny = getattr(pet, "bunny", None)
            if bunny is not None and getattr(bunny, "active", False) \
                    and not getattr(bunny, "dying", False):
                out.append(bunny)
        except Exception:
            pass
        return out

    def _knockback(self) -> float:
        b = getattr(self.pet, "buffs", None)
        if b is not None:
            try:
                return b.weapon_knockback(SHORTSWORD_KNOCKBACK, summon=False)
            except Exception:
                pass
        return SHORTSWORD_KNOCKBACK

    def _hit_target(self, tg, sx: float, sy: float):
        kb = self._knockback()
        try:
            tg.on_hit(sx, sy, damage=SHORTSWORD_DAMAGE, knockback=kb)
        except TypeError as exc:
            # 兼容只接受 (x, y, damage) 的旧替身（兔子 / 旧测试）
            if "knockback" not in str(exc):
                raise
            tg.on_hit(sx, sy, damage=SHORTSWORD_DAMAGE)

    def step_tick(self):
        """推进 1 个 60Hz 游戏 tick（extraUpdates=1 → 内部跑 2 次 Update）。"""
        for _ in range(AI_EXTRA_UPDATES + 1):
            st = self.stab
            if st is None:
                return
            st.ai0 += 1.0
            if st.ai0 >= AI_TOTAL:
                self.stab = None
                return
            k = self._k()
            mcx, mcy = self.mounted_center()
            # Center = RotatedRelativePoint(MountedCenter) + velocity * (ai[0] - 1)
            st.x = mcx + st.vx * (st.ai0 - 1.0) * k
            st.y = mcy + st.vy * (st.ai0 - 1.0) * k
            st.opacity = projectile_opacity(st.ai0)
            # 命中线段：Center → Center + velocity * 6（线宽 10 游戏像素）
            end_x = st.x + st.vx * HIT_LINE_TICKS * k
            end_y = st.y + st.vy * HIT_LINE_TICKS * k
            half_w = HIT_LINE_WIDTH * k * 0.5
            for tg in self._candidate_targets():
                if id(tg) in st.hit:
                    continue
                box = _target_box(tg)
                if box is None:
                    continue
                tcx, tcy, hw, hh = box
                if _segment_hits_rect(st.x, st.y, end_x, end_y,
                                      tcx - hw - half_w, tcy - hh - half_w,
                                      tcx + hw + half_w, tcy + hh + half_w):
                    st.hit.add(id(tg))
                    try:
                        self._hit_target(tg, st.x, st.y)
                    except Exception:
                        pass
            if self.stab is None:
                return

    # ---------------- 绘制 ---------------- #
    def _load_sheet(self):
        if self._sheet is not None or self._sheet_failed:
            return self._sheet
        try:
            with Image.open(paths.COPPER_SHORTSWORD_STAB) as im:
                self._sheet = im.convert("RGBA")
        except Exception:
            self._sheet_failed = True
            self._sheet = None
        return self._sheet

    def render_sprite(self, st: StabProjectile):
        """按当前旋转/缩放生成 RGBA 挥刺贴图（32x32 原版图按 k 缩放 + 旋转）。"""
        sheet = self._load_sheet()
        if sheet is None:
            return None
        k = self._k()
        w = max(1, int(round(sheet.width * k)))
        h = max(1, int(round(sheet.height * k)))
        im = sheet.resize((w, h), Image.NEAREST)
        # 剑尖在贴图的右上 45°；把剑尖对准速度方向
        deg_cw = math.degrees(math.atan2(st.vy, st.vx)) + SPRITE_TIP_OFFSET_DEG
        if abs(deg_cw) > 0.01:
            im = im.rotate(-deg_cw, resample=Image.NEAREST, expand=True)
        # 色键窗口没有真 alpha：二值化 alpha，避免边缘和色键混色
        r, g, b, a = im.split()
        a = a.point(lambda v: 255 if v >= 128 else 0)
        im = Image.merge("RGBA", (r, g, b, a))
        return im

    def _pick_canvas(self):
        pet = self.pet
        try:
            if getattr(pet.battle, "active", False):
                stg = pet.battle.stage
                if getattr(stg, "canvas", None) is not None:
                    return stg.canvas, stg, "stage"
            ev = getattr(pet, "event", None)
            if ev is not None and getattr(ev, "active", False):
                stg = getattr(ev, "stage", None)
                if stg is not None and getattr(stg, "canvas", None) is not None:
                    return stg.canvas, stg, "stage"
        except Exception:
            pass
        return getattr(pet, "canvas", None), None, "main"

    def _hide(self):
        if self._canvas is not None and self._item is not None:
            try:
                self._canvas.itemconfig(self._item, state="hidden")
                self._hidden_canvas = self._canvas
            except Exception:
                pass

    def draw(self):
        st = self.stab
        if st is None or st.opacity < OPACITY_DRAW_MIN:
            self._hide()
            return
        canvas, stage, kind = self._pick_canvas()
        if canvas is None:
            return
        img = self.render_sprite(st)
        if img is None:
            return
        bb = img.getbbox()
        if bb is None:
            self._hide()
            return
        k = self._k()
        mcx, mcy = self.mounted_center()
        # 重新按当前玩家位置算屏幕 Center（玩家每帧可能移动）
        cx = mcx + st.vx * (st.ai0 - 1.0) * k
        cy = mcy + st.vy * (st.ai0 - 1.0) * k
        pet = self.pet
        if stage is not None:
            x = cx - stage.vl
            y = cy - stage.vt
            crop = img.crop(bb)
            tag = ("stab", img.size, round(math.degrees(math.atan2(st.vy, st.vx)), 1),
                   bb, crop.size)
            try:
                photo = stage.photo(crop, tag)
            except Exception:
                return
            ix = int(round(x - img.width * 0.5)) + bb[0]
            iy = int(round(y - img.height * 0.5)) + bb[1]
        else:
            left = cx - float(pet.x) - img.width * 0.5
            top = cy - float(pet.y) - img.height * 0.5
            mn = getattr(pet, "minion", None)
            snap = None
            if mn is not None and hasattr(mn, "_sprite_snapshot"):
                try:
                    snap = mn._sprite_snapshot(canvas)
                except Exception:
                    snap = None
            if snap is not None:
                under, ul, ut, usig = snap
            else:
                under, ul, ut, usig = None, 0, 0, None
            try:
                pil, ix, iy = minion_mod.compose_main_overlay(
                    img, left, top, under, ul, ut)
            except Exception:
                return
            if pil is None:
                self._hide()
                return
            tag = ("stab-main", img.size, round(math.degrees(
                math.atan2(st.vy, st.vx)), 1), round(left, 2), round(top, 2),
                usig, bb)
            photo = self._photos.get(tag)
            if photo is None:
                try:
                    photo = (mn._main_photo(pil, tag) if mn is not None
                             and hasattr(mn, "_main_photo")
                             else ImageTk.PhotoImage(pil))
                except Exception:
                    return
                if len(self._photos) >= 96:
                    self._photos.clear()
                self._photos[tag] = photo
        if self._canvas is not canvas or self._item is None:
            if self._canvas is not None and self._item is not None \
                    and self._canvas is not canvas:
                try:
                    self._canvas.delete(self._item)
                except Exception:
                    pass
            self._item = None
            try:
                self._item = canvas.create_image(ix, iy, image=photo, anchor="nw")
                if kind == "main":
                    try:
                        canvas.tag_raise(self._item)
                    except Exception:
                        pass
                if self._hidden_canvas is not None and self._hidden_canvas is not canvas:
                    # 旧画布上的 item 已删；隐藏记录清掉
                    self._hidden_canvas = None
            except Exception:
                self._item = None
                return
            self._canvas = canvas
            self._canvas_kind = kind
            self._last_key = tag
            return
        try:
            if tag != self._last_key:
                canvas.itemconfig(self._item, image=photo)
                self._last_key = tag
            if kind == "main":
                canvas.tag_raise(self._item)
            canvas.coords(self._item, ix, iy)
            try:
                canvas.itemconfig(self._item, state="normal")
            except Exception:
                pass
        except Exception:
            self._item = None
            self._canvas = None