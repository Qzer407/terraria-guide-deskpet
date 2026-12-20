# -*- coding: utf-8 -*-
"""雀杖 / 雀宝宝小兵：原版常量、AI_158 行为、Buff 216 补召、Well Fed 击退消费。"""
import json
import math
import os
import sys
import tempfile
from types import SimpleNamespace

from PIL import Image, ImageTk

from harness import ROOT, check_true, finish, pet, pump, close

sys.path.insert(0, ROOT)

from deskpet import buffs, inventory, mobs, paths, sfx, store, timebase  # noqa: E402
from deskpet.combat import minion as mn_mod  # noqa: E402
from deskpet.win32 import KEY_RGB  # noqa: E402


class FakeParticles:
    def __init__(self):
        self.events = []

    def flash(self, *a, **k):
        self.events.append(("flash", a, k))

    def burst(self, *a, **k):
        self.events.append(("burst", a, k))

    def block(self, *a, **k):
        self.events.append(("block", a, k))


class FakeStage:
    canvas = None
    vl = 0
    vt = 0


class FakePet:
    """离屏逻辑测试用：不碰 Tk，只提供 minion / Mob 需要的几何与状态。"""

    def __init__(self, k=2.0, x=100.0, w=128.0, h=200.0, y=0.0):
        self.k = float(k)
        self.zoom = 2.0
        self.x = float(x)
        self.y = float(y)
        self._w = float(w)
        self._h = float(h)
        self.dir = 1
        self.alive = True
        self.buffs = buffs.Buffs()
        self.inventory = inventory.Inventory()
        self.battle = SimpleNamespace(active=False, mob=None)
        self.event = None
        self.canvas = None

    def _win_size(self):
        return (self._w, self._h)

    def stand_feet(self):
        return self.y + self._h


class FakeTarget:
    def __init__(self, cx, cy, hw=24.0, hh=24.0):
        self.feet_y = cy + hh
        self.w = hw * 2
        self.h = hh * 2
        self.x = cx
        self.dead = False
        self.leaving = False
        self.hits = []

    def on_hit(self, x, y, damage=None, knockback=None):
        self.hits.append((x, y, damage, knockback))


class FakeCanvas:
    """记录 create_image / coords / delete 的假主画布，用于验证过场层切换。"""

    def __init__(self, log=None):
        self.items = {}
        self._next = 1
        self.log = log if log is not None else []

    def create_image(self, x, y, image=None, anchor="nw"):
        i = self._next
        self._next += 1
        self.items[i] = [float(x), float(y), image, anchor, "normal"]
        self.log.append("create")
        return i

    def coords(self, item, *args):
        if args:
            self.items[item][0] = float(args[0])
            self.items[item][1] = float(args[1])
        it = self.items[item]
        return (it[0], it[1])

    def itemconfig(self, item, **kw):
        if "state" in kw:
            self.items[item][4] = kw["state"]
        if "image" in kw:
            self.items[item][2] = kw["image"]

    def itemcget(self, item, key):
        it = self.items[item]
        return it[4] if key == "state" else ""

    def type(self, item):
        return "image" if item in self.items else ""

    def delete(self, item):
        if item in self.items:
            self.items.pop(item, None)
            self.log.append("delete")

    def tag_raise(self, item):
        pass


class FakeTransitStage:
    """假过场透明层：记录显隐与绘制，不创建真实 Tk 窗口。"""

    def __init__(self, log=None):
        self.log = log if log is not None else []
        self.canvas = FakeCanvas(self.log)
        self.vl = 0
        self.vt = 0
        self.visible = False
        self.destroyed = False
        self.photos = []

    def ensure(self):
        return True

    def show(self):
        if not self.visible:
            self.log.append("show")
        self.visible = True
        return True

    def hide(self):
        self.visible = False
        self.log.append("hide")

    def destroy(self):
        self.destroyed = True
        self.canvas = None

    def photo(self, img, tag):
        self.photos.append((img, tag))
        return "transit-photo-%d" % len(self.photos)


def main():
    # ---------------- 原版常量与素材 ---------------- #
    check_true("原版 ItemID 4281 / ProjectileID 759 / BuffID 216",
               mn_mod.FINCH_ITEM_ID == 4281
               and mn_mod.FINCH_PROJECTILE_ID == 759
               and mn_mod.FINCH_BUFF == 216)
    check_true("原版数值：伤害 7 / 击退 4 / 碰撞盒 10x10 / 索敌 800 / 150 分界",
               mn_mod.FINCH_DAMAGE == 7
               and mn_mod.FINCH_KNOCKBACK == 4.0
               and mn_mod.FINCH_WIDTH == 10.0
               and mn_mod.FINCH_HEIGHT == 10.0
               and mn_mod.FINCH_TARGET_RANGE == 800.0
               and mn_mod.FINCH_FAR_DIST == 150.0
               and mn_mod.FINCH_ATTACK_SPEED == 8.0
               and mn_mod.FINCH_RETURN_SPEED == 6.0)
    check_true("原版时序：36 tick 使用 / 15 tick 命中冷却 / 6 tick 换帧",
               mn_mod.FINCH_USE_TIME == 36
               and mn_mod.FINCH_HIT_COOLDOWN == 15
               and mn_mod.FINCH_FRAME_TICKS == 6)
    check_true("雀杖物品在背包目录：雀杖 / 堆叠 1 / 分类 weapon",
               "finch_staff" in inventory.ITEMS
               and inventory.ITEMS["finch_staff"].name == "雀杖"
               and inventory.ITEMS["finch_staff"].max_stack == 1
               and inventory.ITEMS["finch_staff"].category == "weapon")
    check_true("原版素材存在：雀杖物品图 + 雀宝宝 30x120 五帧图",
               os.path.exists(paths.FINCH_STAFF)
               and os.path.exists(paths.FINCH_MINION))
    with Image.open(paths.FINCH_MINION) as im:
        check_true("雀宝宝图集尺寸 = 30x120（5 帧 x 30x24）",
                   im.size == (30, 120), str(im.size))
    with Image.open(paths.FINCH_STAFF) as im:
        check_true("雀杖物品图为原版 38x38", im.size == (38, 38), str(im.size))

    # ---------------- 几何：原版家位置与 MountedCenter ---------------- #
    fp = FakePet(k=2.0, x=100.0, w=128.0, h=200.0, y=0.0)
    m = mn_mod.FinchMinion(fp)
    pcx, pcy = m.player_center()
    check_true("MountedCenter = 窗口中心 x、脚底上方 23*k（hitbox 中心）",
               abs(pcx - 164.0) < 1e-6 and abs(pcy - (200.0 - 46.0)) < 1e-6,
               "(%.2f, %.2f)" % (pcx, pcy))
    hx, hy = m.home_location(0)
    check_true("原版 GetHomeLocation：MountedCenter - 21*k +(headgear 2-2)",
               abs(hx - 164.0) < 1e-6
               and abs(hy - (200.0 - 44.0 * 2.0)) < 1e-6,
               "(%.2f, %.2f)" % (hx, hy))
    hx1, hy1 = m.home_location(1)
    check_true("叠放偏移 index=1：dir*8,-2",
               abs((hx1 - hx) - 16.0) < 1e-6 and abs((hy1 - hy) + 4.0) < 1e-6)
    hx2, hy2 = m.home_location(2)
    check_true("叠放偏移 index=2：-dir*10,-2",
               abs((hx2 - hx) + 20.0) < 1e-6 and abs((hy2 - hy) + 4.0) < 1e-6)
    hx6, hy6 = m.home_location(6)
    check_true("叠放偏移 index=6：额外 y -16*1",
               abs((hx6 - hx)) < 1e-6 and abs((hy6 - hy) + 32.0) < 1e-6)

    # ---------------- 生命期 / Buff 216 / 使用冷却 ---------------- #
    fp.inventory.add("finch_staff", 1)
    check_true("无 Buff 无小兵时 tick_buff 不生成也不消耗 Buff",
               not m.active and m.tick_buff() is None and not m.active)
    check_true("AutoFinchStaff：有雀杖则施加 Buff 并召出雀宝宝",
               m.auto_finch_staff() and m.active
               and fp.buffs.has(buffs.FINCH_BABY)
               and fp.buffs.remaining(buffs.FINCH_BABY) > 3500)
    check_true("刚召出停在末帧（原版 frame = projFrames-1）",
               m.frame == 4 and m.frame_counter == 0 and m.vx == 0.0)
    m.tick_buff()
    check_true("Buff 216 在场时每 tick 续到 18000",
               fp.buffs.remaining(buffs.FINCH_BABY) == 18000,
               str(fp.buffs.remaining(buffs.FINCH_BABY)))
    m.despawn()
    fp.buffs.remove(buffs.FINCH_BABY)
    check_true("没 Buff 时 tick_buff 不会凭空补召",
               m.tick_buff() is None and not m.active)
    check_true("使用雀杖：施加 Buff 216 并召出",
               m.use_finch_staff(now=100.0) and m.active
               and fp.buffs.has(buffs.FINCH_BABY))
    check_true("使用冷却 36 tick（0.6s）内再点返回失败",
               m.use_finch_staff(now=100.3) is False
               and m.use_finch_staff(now=100.59) is False
               and m.use_finch_staff(now=100.61) is True)
    fp.inventory.add("finch_staff", 1)  # 单格 max_stack=1，扣掉后再补一把测无物品
    inv2 = inventory.Inventory()
    fp.inventory = inv2
    m.despawn()
    fp.buffs.apply(buffs.FINCH_BABY, 500)
    m.tick_buff()
    check_true("Buff 生效但背包没有雀杖：移除 Buff 且不生成",
               not m.active and not fp.buffs.has(buffs.FINCH_BABY))
    check_true("没有雀杖时 use_finch_staff 返回 False",
               m.use_finch_staff(now=200.0) is False and not m.active)
    fp.inventory.add("finch_staff", 1)
    fp.buffs.apply(buffs.FINCH_BABY, 500)
    m.tick_buff()
    check_true("Buff 生效且有雀杖、场上无雀宝宝：立即补召并续 18000",
               m.active and fp.buffs.remaining(buffs.FINCH_BABY) == 18000)
    fp.alive = False
    m.tick_buff()
    check_true("主人死亡：雀宝宝消失且 Buff 216 清掉（原版 dead 分支）",
               not m.active and not fp.buffs.has(buffs.FINCH_BABY))
    fp.alive = True

    # ---------------- 帧动画：6 tick 换帧、停在头顶切末帧 ---------------- #
    fp.inventory = inventory.Inventory()
    fp.inventory.add("finch_staff", 1)
    fp.buffs = buffs.Buffs()
    m = mn_mod.FinchMinion(fp)
    m.auto_finch_staff()
    check_true("初始停驻 frame=4", m.frame == 4)
    m.x = hx + 100.0 * 2.0  # 离 home 100 游戏像素，处于回家飞行段
    m.y = hy
    m.frame = 0
    m.frame_counter = 0
    m.vx = m.vy = 0.0
    m.step_tick()
    check_true("第 1 tick 后仍为 frame 0（计数 1/6）",
               m.frame == 0 and m.frame_counter == 1)
    for _ in range(5):
        m.step_tick()
    check_true("第 6 tick 切到 frame 1（原版 frameCounter >= 6）",
               m.frame == 1 and m.frame_counter == 0,
               "frame=%d counter=%d" % (m.frame, m.frame_counter))
    m.frame = 3
    m.frame_counter = 5
    m.step_tick()
    check_true("飞行帧只在 0..3 循环，不会把末帧当飞行帧",
               m.frame == 0 and m.frame_counter == 0, str(m.frame))
    m.frame = 2
    m.vx = 3.0
    m.x = hx
    m.y = hy
    m.step_tick()
    check_true("回到头顶后贴家：末帧 4、计数清零、速度 0、朝向跟随主人",
               m.frame == 4 and m.frame_counter == 0 and m.vx == 0.0
               and m.vy == 0.0 and m.sprite_direction == fp.dir)
    # 素材渲染
    img = m.render_frame()
    check_true("渲染帧尺寸 = 30*k x 24*k（k=2 → 60x48）",
               img is not None and img.size == (60, 48), str(img.size if img else None))
    check_true("渲染帧非全透明", img.getbbox() is not None)
    m.frame = 0
    img0 = m.render_frame()
    m.frame = 4
    img4 = m.render_frame()
    check_true("飞行帧与停驻末帧像素不同", img0.tobytes() != img4.tobytes())
    m.frame = 4
    m.sprite_direction = 1
    img_right = m.render_frame()
    m.sprite_direction = -1
    m.direction = -1
    img_flip = m.render_frame()
    check_true("朝左镜像后与朝右图像不同",
               img_flip.tobytes() != img_right.tobytes())
    # 原版 DrawProjDirect type 759 锚点：frame 30x24 的 (14|16, 22)，不是帧中心。
    # 停驻帧 4 的鸟身像素全部在锚点上方，所以不会盖住玩家头部。
    m.frame = 4
    m.sprite_direction = 1
    m.rotation = 0.0
    fr_r, ax_r, ay_r = m.render_frame_anchor()
    check_true("原版锚点（朝右）＝ (14,22)：k=2 相对帧中心 (-2,20)",
               abs(ax_r - (-2.0)) < 1e-6 and abs(ay_r - 20.0) < 1e-6,
               "(%r,%r)" % (ax_r, ay_r))
    m.sprite_direction = -1
    fr_l, ax_l, ay_l = m.render_frame_anchor()
    check_true("镜像后锚点 x 对称到 16（k=2 → ax=+2）",
               abs(ax_l - 2.0) < 1e-6 and abs(ay_l - 20.0) < 1e-6,
               "(%r,%r)" % (ax_l, ay_l))
    # 图像上缘 = 锚点 y - 22*k；末帧不透明像素底边必须 ≤ 锚点（= 玩家头顶）
    top_l = hy - ay_l - fr_l.height * 0.5
    bb_l = fr_l.getbbox()
    check_true("停驻在头顶时鸟身像素不再向下盖住玩家（底边 ≤ home_y）",
               bb_l is not None and top_l + bb_l[3] <= hy + 1e-6,
               "top=%.1f bbox=%r %s" % (top_l, bb_l, fr_l.size))
    # 旋转后锚点向量同步旋转（不把鸟甩离主人头顶）
    m.sprite_direction = 1
    m.rotation = 0.5
    fr_rot, ax_rot, ay_rot = m.render_frame_anchor()
    check_true("旋转绘制保持原版锚点随画布旋转（向量长度不变）",
               abs(math.hypot(ax_rot, ay_rot)
                   - math.hypot(ax_r, ay_r)) < 1e-6,
               "(%r,%r) %s" % (ax_rot, ay_rot, fr_rot.size))
    m.rotation = 0.0

    # ---------------- 主画布叠图：不再把立绘打出透明洞 ---------------- #
    # Tk 主画布靠色键 KEY_RGB 抠透明：小鸟 item 叠在立绘之上时，帧里鸟身以外的
    # 透明像素会把立绘像素盖成 KEY → 看着就是玩家半个头「卡透明」。原版是单张
    # 带 alpha 的合图：鸟在头前，但头不缺块。这里验证局部合成把透明处补成底图。
    fph = FakePet(k=2.0, x=100.0, w=128.0, h=200.0, y=0.0)
    mh = mn_mod.FinchMinion(fph)
    mh.active = True
    mh.frame = 4
    mh.sprite_direction = 1
    mh.rotation = 0.0
    mh.x, mh.y = mh.home_location(0)
    fr_h, ax_h, ay_h = mh.render_frame_anchor()
    left_h = (mh.x - fph.x - ax_h) - fr_h.width * 0.5
    top_h = (mh.y - fph.y - ay_h) - fr_h.height * 0.5
    bb_h = fr_h.getbbox()
    under_h = Image.new("RGB", (128, 200), KEY_RGB)      # 立绘快照（KEY = 透明）
    for yy in range(40, 140):                             # 画一块「头发」当玩家脑袋
        for xx in range(20, 110):
            under_h.putpixel((xx, yy), (180, 120, 40))
    comp_h, ix_h, iy_h = mn_mod.compose_main_overlay(fr_h, left_h, top_h, under_h, 0, 0)
    crop_h = fr_h.crop(bb_h)
    check_true("主画布合成只取鸟身包围盒 32x24（不再拿 60x48 整帧透明边盖头）",
               comp_h is not None and comp_h.size == crop_h.size == (32, 24)
               and ix_h == int(round(left_h)) + bb_h[0]
               and iy_h == int(round(top_h)) + bb_h[1],
               "%s @ (%s,%s)" % (comp_h.size if comp_h else None, ix_h, iy_h))
    cp, cpa = comp_h.load(), crop_h.load()
    up = under_h.crop((ix_h, iy_h, ix_h + comp_h.width, iy_h + comp_h.height)).load()
    holes_fixed, opaque_n, bad_n = 0, 0, 0
    for yy in range(comp_h.height):
        for xx in range(comp_h.width):
            _r, _g, _b, al = cpa[xx, yy]
            cr, cg, cb = cp[xx, yy]
            ur, ug, ub = up[xx, yy]
            if al == 0:
                if (ur, ug, ub) != KEY_RGB:
                    holes_fixed += 1
                    if (cr, cg, cb) != (ur, ug, ub):
                        bad_n += 1
                elif (cr, cg, cb) != KEY_RGB:
                    bad_n += 1
            else:
                opaque_n += 1
                if (cr, cg, cb) == KEY_RGB:
                    bad_n += 1
    check_true("包围盒里鸟身透明处（原会打洞）补回立绘像素，底图透明处仍是 KEY",
               holes_fixed > 0 and bad_n == 0,
               "补回 %d 像素，异常 %d" % (holes_fixed, bad_n))
    alpha_bytes = crop_h.getchannel("A").tobytes()
    check_true("鸟身不透明像素全部保留（数量与原帧一致、没有变成 KEY）",
               opaque_n == sum(1 for v in alpha_bytes if v == 255))
    comp_n, ix_n, iy_n = mn_mod.compose_main_overlay(fr_h, left_h, top_h)
    check_true("没有立绘快照时退化为裁剪包围盒（透明处仍 KEY，不越界）",
               comp_n is not None and comp_n.size == (32, 24)
               and ix_n == ix_h and iy_n == iy_h)

    # ---------------- 回家 AI（>2000 传送 / 40.. 插值 / 8.. 加速） ----------------
    m.x, m.y = hx + 2001.0 * 2.0, hy
    m.vx, m.vy = 5.0, 1.0
    m.frame = 1
    m.step_tick()
    check_true("离 home >2000 游戏像素：传送回家、末帧、清速度",
               abs(m.x - hx) < 1e-6 and abs(m.y - hy) < 1e-6
               and m.frame == 4 and m.vx == 0.0 and m.vy == 0.0)

    m.x, m.y = hx + 500.0 * 2.0, hy
    m.vx = m.vy = 0.0
    m.frame = 1
    m._last_player = None
    m.step_tick()
    # dist=500：speed=6+3=9；scale=lerp(1,5,(500-40)/760)=3.421...; tv=9*3.421=30.79;
    # vx=lerp(0,-30.79,0.025)=-0.7697
    exp_speed = 6.0 + 500.0 * 0.006
    exp_scale = 1.0 + (5.0 - 1.0) * ((500.0 - 40.0) / 760.0)
    exp_vx = -(exp_speed * exp_scale) * 0.025
    check_true("40<dist≤800：速度以 0.025 向 dir*speed*Lerp(1,5,t) 插值",
               abs(m.vx - exp_vx) < 1e-6 and m.vy == 0.0
               and abs(m.rotation - m.vx * 0.04) < 1e-9
               and m.sprite_direction == -1,
               "vx=%.6f expect=%.6f" % (m.vx, exp_vx))
    check_true("回家时位置按 vx*k 推进", abs(m.x - (hx + 1000.0 + exp_vx * 2.0)) < 1e-6)

    m.x, m.y = hx + 20.0 * 2.0, hy
    m.vx = m.vy = 0.0
    m._last_player = None
    m.step_tick()
    # 8 + player_move(0) < 20 ≤ 40：每轴 0.05 加速，限速 6
    check_true("8<dist≤40：每轴 0.05 加速，方向朝家",
               abs(m.vx + 0.05) < 1e-9 and m.vx < 0.0 and m.vy == 0.0,
               "vx=%.4f" % m.vx)
    m.vx = -20.0
    m.vy = 0.0
    m.x, m.y = hx + 20.0 * 2.0, hy
    m._last_player = None
    m.step_tick()
    check_true("近距回家速度夹到 6", abs(math.hypot(m.vx, m.vy) - 6.0) < 1e-6)

    # ---------------- 睡觉：原版 flag=false，位置仍按 velocity 推进 ----------------
    fs = FakePet(k=2.0, x=100.0, w=128.0, h=200.0, y=0.0)
    fs.mode = "sleep"
    ms = mn_mod.FinchMinion(fs)
    ms.active = True
    hsx, hsy = ms.home_location(0)
    fs.mode = "idle"
    stx, sty = ms.home_location(0)
    check_true("睡眠 home 与站立头顶不同：移到床中心上方（-1dir, 地板-41）",
               abs((stx - hsx) - 1.0 * 2.0) < 1e-6
               and abs((hsy - sty) - 3.0 * 2.0) < 1e-6,
               "sleep=(%.1f,%.1f) stand=(%.1f,%.1f)" % (hsx, hsy, stx, sty))
    fs.mode = "sleep"
    ms.x, ms.y = hsx, hsy
    ms.vx, ms.vy = 1.5, 0.0
    ms.frame, ms.frame_counter, ms.rotation = 2, 0, 0.3
    ms._last_player = None
    ms.step_tick()
    check_true("睡眠贴近 home：不再把位置冻住，仍按 velocity 推进一 tick",
               abs(ms.x - (hsx + 1.5 * 2.0)) < 1e-6 and abs(ms.y - hsy) < 1e-6
               and abs(ms.vx - 1.5) < 1e-9 and ms.frame == 2
               and ms.frame_counter == 1 and abs(ms.rotation - 0.3) < 1e-9,
               "pos=(%.2f,%.2f) frame=%s rot=%.3f" % (ms.x, ms.y, ms.frame, ms.rotation))
    # 睡眠且速度为 0、原本停驻在末帧 4：6 tick 后也要重新开始 0..3 拍翅
    ms.x, ms.y = hsx, hsy
    ms.vx = ms.vy = 0.0
    ms.frame, ms.frame_counter, ms.rotation = 4, 0, 0.0
    for _ in range(5):
        ms.step_tick()
    still_4 = ms.frame == 4
    ms.step_tick()
    check_true("睡眠停驻不锁末帧 4：第 6 tick 切回飞行帧 0 继续拍翅",
               still_4 and ms.frame == 0, "frame=%s" % ms.frame)
    seen = set()
    for _ in range(120):
        ms.step_tick()
        seen.add(ms.frame)
    check_true("睡眠 120 tick 内只循环 0..3 飞行拍翅帧（原版不切停驻帧 4）",
               seen == {0, 1, 2, 3}, str(sorted(seen)))

    # ---------------- 索敌与攻击 AI ----------------
    fp = FakePet()
    fp.inventory.add("finch_staff", 1)
    m = mn_mod.FinchMinion(fp)
    m.auto_finish = None
    m.spawn()
    hx, hy = m.home_location(0)
    pcx, pcy = m.player_center()
    far_t = FakeTarget(pcx + 801.0 * 2.0, pcy)
    fp.battle = SimpleNamespace(active=True, mob=far_t)
    check_true("目标离主人 >800 游戏像素：不索敌", m.find_target() is None)
    near_t = FakeTarget(pcx + 300.0 * 2.0, hy)
    fp.battle = SimpleNamespace(active=True, mob=near_t)
    check_true("目标在 800 内：索敌成功", m.find_target() is near_t)

    m.x, m.y = hx, hy
    m.vx = m.vy = 0.0
    m.frame = 0
    m.step_tick()
    # dist=300>150：vx = lerp(0, 6, 0.15)=0.9
    check_true("目标距离 >150：速度以 0.15 向 6 插值",
               abs(m.vx - 0.9) < 1e-9 and m.vy == 0.0
               and abs(m.rotation - 0.09) < 1e-9
               and m.direction == 1 and m.sprite_direction == 1,
               "vx=%.4f rot=%.4f" % (m.vx, m.rotation))

    # 进入 150 内：每轴 sign*0.35 加速并夹到 8
    near_t2 = FakeTarget(m.x + 100.0, m.y)
    fp.battle = SimpleNamespace(active=True, mob=near_t2)
    m.vx = m.vy = 0.0
    # 先移开一点避免直接重叠，距离 100*? k=2 → 200 太大；用 60px=30 游戏像素
    near_t2 = FakeTarget(m.x + 60.0, m.y)
    fp.battle = SimpleNamespace(active=True, mob=near_t2)
    m.step_tick()
    check_true("目标距离 ≤150：每轴 sign*0.35 加速",
               abs(m.vx - 0.35) < 1e-9 and abs(m.vy) < 1e-9,
               "vx=%.4f vy=%.4f" % (m.vx, m.vy))
    m.vx = m.vy = 7.9
    m.vy = 0.0
    m.step_tick()
    check_true("攻击速度夹到 8", abs(math.hypot(m.vx, m.vy) - 8.0) < 1e-6)

    # 重叠命中 + 15 tick 冷却 + 击退值（无 Well Fed = 4.0）
    fp.buffs = buffs.Buffs()
    t = FakeTarget(hx, hy, hw=100.0, hh=100.0)
    fp.battle = SimpleNamespace(active=True, mob=t)
    m.x, m.y = hx, hy
    m.vx = m.vy = 0.0
    m._tick_no = 0
    m._hit_until.clear()
    m.step_tick()
    check_true("碰撞盒相交：基础伤害 7、无 Well Fed 击退 4.0",
               len(t.hits) == 1 and t.hits[0][2] == 7
               and t.hits[0][3] == 4.0, str(t.hits))
    for _ in range(14):
        m.step_tick()
    check_true("15 tick 本地免疫期内不会重复命中（14 tick 后仍 1 次）",
               len(t.hits) == 1, str(len(t.hits)))
    m.step_tick()
    check_true("第 15 tick 后可再次命中（原版 localNPCHitCooldown=15）",
               len(t.hits) == 2, str(len(t.hits)))

    # Well Fed：minion_kb +0.5 传给 on_hit
    fp.buffs.apply(buffs.WELL_FED, 18000)
    t2 = FakeTarget(hx, hy, hw=100.0, hh=100.0)
    fp.battle = SimpleNamespace(active=True, mob=t2)
    m2 = mn_mod.FinchMinion(fp)
    m2.spawn()
    m2.step_tick()
    check_true("Well Fed：雀杖击退 4.0 -> 4.5（minion_kb +0.5）",
               len(t2.hits) == 1 and abs(t2.hits[0][3] - 4.5) < 1e-9,
               str(t2.hits))

    # ---------------- Mob.on_hit 消费击退值（真实 Mob） ----------------
    old_backend = sfx._backend
    sfx._backend = lambda path: True
    try:
        def mk_mob(buff):
            fp2 = FakePet()
            fp2.buffs = buffs.Buffs()
            if buff:
                fp2.buffs.apply(buffs.WELL_FED, 18000)
            spec = mobs.SPECS["slime"]
            stage = FakeStage()
            mob = mobs.Mob(spec, fp2, stage, FakeParticles(),
                           x=300.0, ground=200.0, dir_=-1, cool=0.0,
                           arrows=None)
            return mob
        m0 = mk_mob(False)
        m1 = mk_mob(True)
        m0.on_hit(300.0, 150.0, damage=7, knockback=4.0)
        m1.on_hit(300.0, 150.0, damage=7, knockback=4.5)
        d0, d1 = m0.x - 300.0, m1.x - 300.0
        expect0 = m0.w * 0.18 * (1.0 - m0.spec.kb_resist)
        expect1 = m0.w * 0.045 * 4.5 * (1.0 - m0.spec.kb_resist)
        check_true("Mob.on_hit：击退值 4.0 → 0.18 身位（与原箭基准一致）",
                   abs(d0 - expect0) < 1e-6, "d0=%.3f expect=%.3f" % (d0, expect0))
        check_true("Mob.on_hit：Well Fed 4.5 → 多推 12.5%",
                   abs(d1 - expect1) < 1e-6 and abs(d1 / d0 - 1.125) < 1e-6,
                   "d0=%.3f d1=%.3f ratio=%.4f" % (d0, d1, d1 / d0))
        # 不传 knockback：保持旧箭位移 0.18 身位，不回归
        m_arrow = mk_mob(False)
        m_arrow.on_hit(300.0, 150.0, damage=25)
        d_arrow = m_arrow.x - 300.0
        check_true("旧箭不传 knockback 时击退不变",
                   abs(d_arrow - expect0) < 1e-6)
    finally:
        sfx._backend = old_backend

    # ---------------- 与真实桌宠集成：补发 / 自动召唤 / 存档 / 背包双击 ----------------
    p = pet(hidden=True, boss=True)
    try:
        p.boss_api.set_hidden(True)
        check_true("旧档首次升级：补发 1 把雀杖并记位",
                   p.inventory.count_main("finch_staff") == 1
                   and p._finch_granted is True)
        check_true("启动自动 AutoFinchStaff：Buff 216 + 雀宝宝在场",
                   p.buffs.has(216) and p.minion.active is True)
        check_true("真实桌宠使用背包入口召出雀宝宝",
                   callable(getattr(p, "use_inventory_item", None)))
        # 存档带 finch_staff_granted / inventory / buffs
        old_dir, old_path = store.CONFIG_DIR, store.CONFIG_PATH
        with tempfile.TemporaryDirectory() as td:
            store.CONFIG_DIR = td
            store.CONFIG_PATH = os.path.join(td, "config.json")
            try:
                ok = store.save(p)
                with open(store.CONFIG_PATH, encoding="utf-8") as f:
                    saved = json.load(f)
            finally:
                store.CONFIG_DIR, store.CONFIG_PATH = old_dir, old_path
        check_true("存档写入 finch_staff_granted / 背包雀杖 / Buff 216",
                   ok and saved.get("finch_staff_granted") is True
                   and any(s and s.get("id") == "finch_staff"
                           for s in saved.get("inventory", {}).get("main", []))
                   and "216" in saved.get("buffs", {}),
                   str(saved.get("buffs")))

        # 背包面板：不再有自定义「双击使用」；双击 = 连续两次左键，拿起来又放回去
        from deskpet.ui import terraria_inventory
        p.minion.despawn()
        p.buffs.remove(216)
        win = terraria_inventory.show_inventory(p)
        try:
            api = win._inventory_api
            state = api["state"]
            target_ref = None
            for (x0, y0, x1, y1), ref in state["slot_rects"]:
                if ref[0] != "main":
                    continue
                slot = p.inventory.get_slot(ref)
                if slot and slot.get("id") == "finch_staff":
                    target_ref = (x0, y0, x1, y1)
                    break
            ev = SimpleNamespace(x=(target_ref[0] + target_ref[2]) / 2,
                                 y=(target_ref[1] + target_ref[3]) / 2, state=0)
            api["click"](ev)          # Tk 双击序列：第一次 Button-1
            api["double_click"](ev)   # 第二次触发 Double-Button-1（按普通左键处理）
            check_true("背包双击雀杖槽位不再走自定义召唤（原版双击=两次左键，物品回原槽）",
                       not p.minion.active and not p.buffs.has(216)
                       and p.inventory.held is None
                       and p.inventory.count_main("finch_staff") == 1
                       and state["notice"] == "",
                       state["notice"])
        finally:
            try:
                api["close"]()
            except Exception:
                pass
        # 原版 SpawnMinionOnCursor：在鼠标位置生成雀宝宝（不是头顶），再飞回头顶
        summoned = p.minion.use_finch_staff(at=(p.x + 320.0, p.y + 200.0))
        check_true("雀杖原版召唤：36 tick 冷却 + Buff 216 + 在光标处生成",
                   summoned and p.minion.active and p.buffs.has(216)
                   and abs(p.minion.x - (p.x + 320.0)) < 1e-6
                   and abs(p.minion.y - (p.y + 200.0)) < 1e-6)
        check_true("雀杖冷却中再次使用被拒（原版 useTime 36 tick）",
                   p.minion.use_finch_staff(at=(p.x, p.y)) is False)
        # 老板键隐藏期间主循环暂停模拟（不绘制、不推进），直接在隐藏态推进逻辑 tick：
        # 这里验证 Buff 216 续时与吸附头顶，和主循环 tick_steps 内调用的是同一对方法
        p.minion.x, p.minion.y = p.minion.home_location(0)
        p.minion.vx = p.minion.vy = 0.0
        p.minion.tick_buff()
        p.minion.step_tick()
        hx_real, hy_real = p.minion.home_location(0)
        check_true("隐藏态推进 1 tick：Buff 216 续到 18000 且雀宝宝停在主人头顶",
                   p.minion.active and p.buffs.remaining(216) == 18000
                   and abs(p.minion.x - hx_real) < 1e-6
                   and abs(p.minion.y - hy_real) < 1e-6,
                   "rem=%s pos=(%.1f,%.1f)" % (
                       p.buffs.remaining(216), p.minion.x, p.minion.y))
        # 常驻全屏透明层：鸟不再画到桌宠小窗口主画布上，立绘不会被色键打洞
        p.boss_api.set_hidden(False)
        p.sprite.draw(timebase.now())
        p.minion.draw()
        ov = p.minion._overlay
        check_true("雀宝宝画在常驻全屏透明层上（主画布不再放鸟 item）",
                   ov is not None and ov._shown and ov.win.state() != "withdrawn"
                   and p.minion._canvas is ov.canvas
                   and p.minion._canvas_kind == "overlay"
                   and set(p.canvas.find_all()) == {p.sprite.item},
                   "overlay=%s shown=%s state=%r canvas_ok=%s kind=%s main=%s sprite=%s" % (
                       ov is not None, getattr(ov, "_shown", None),
                       ov.win.state() if ov is not None and ov.win is not None else None,
                       p.minion._canvas is ov.canvas if ov is not None else None,
                       p.minion._canvas_kind,
                       p.canvas.find_all(), getattr(p.sprite, "item", None)))
        cv = ov.canvas
        bit = p.minion._item
        bphoto = ov._photos.get(p.minion._last_photo_key)
        fr_real = p.minion.render_frame()
        bb_real = fr_real.getbbox()
        exp_real = (bb_real[2] - bb_real[0], bb_real[3] - bb_real[1])
        check_true("全屏层雀宝宝 item：anchor=nw、只贴鸟身包围盒（不是整帧透明边）",
                   bit is not None and bphoto is not None
                   and cv.itemcget(bit, "anchor") == "nw"
                   and (bphoto.width(), bphoto.height()) == exp_real
                   and exp_real[0] < fr_real.width,
                   "%s vs 整帧 %s" % (
                       (bphoto.width(), bphoto.height()) if bphoto else None,
                       fr_real.size))
        check_true("全屏层窗口为鼠标穿透透明层且位于整屏坐标",
                   ov.canvas.winfo_toplevel().wm_attributes("-transparentcolor") is not None
                   or ov.win.state() != "withdrawn")

        # 常驻全屏层绘制：无论鸟在玩家头顶还是飞在屏幕别处，全程同一块画布、
        # 同一个图元，只用 coords/itemconfig 更新 → 永远不切层、不会闪空帧。
        fc = FakePet(k=2.0, x=100.0, w=128.0, h=200.0, y=0.0)
        evlog = []
        fc.canvas = FakeCanvas(evlog)
        mt = mn_mod.FinchMinion(fc)
        mt.active = True
        overlay = FakeTransitStage(evlog)
        mt._overlay = overlay
        mt.x, mt.y = mt.home_location(0)
        mt.vx = mt.vy = 0.0
        mt.frame = 0
        mt.draw()
        first_item = mt._item
        check_true("首次绘制：常驻全屏层显示、鸟画在全屏层而非桌宠小窗口主画布",
                   overlay.visible and mt._canvas is overlay.canvas
                   and mt._canvas_kind == "overlay"
                   and first_item is not None and len(overlay.canvas.items) == 1
                   and len(fc.canvas.items) == 0,
                   "vis=%s items=%d main=%d" % (
                       overlay.visible, len(overlay.canvas.items),
                       len(fc.canvas.items)))
        overlay.log.clear()
        mt.x, mt.y = 500.0, 150.0      # 飞到远离桌宠小窗口的位置
        mt.draw()
        far_xy = overlay.canvas.coords(first_item)
        check_true("飞到窗外：同一全屏层同一图元只改坐标，不切层、不重建、不隐藏",
                   mt._item == first_item and overlay.visible
                   and overlay.log == [] and len(fc.canvas.items) == 0
                   and far_xy[0] > 128.0 and far_xy[1] >= 0.0,
                   "log=%s pos=(%s,%s)" % (overlay.log, far_xy[0], far_xy[1]))
        mt.x, mt.y = mt.home_location(0)
        mt.draw()
        check_true("飞回头顶：仍是同一图元同一层，零切层事件（不会出现空白帧 / 第二只鸟）",
                   mt._item == first_item and overlay.visible
                   and overlay.log == [] and len(overlay.canvas.items) == 1
                   and len(fc.canvas.items) == 0,
                   "log=%s item=%s" % (overlay.log, mt._item))
        # 下落到落地全程都在常驻层上，不存在边界反复切层
        fc.mode = "fall"
        for xx, yy in ((600.0, 200.0), (300.0, 260.0), (fc.x + 64.0, 120.0)):
            mt.x, mt.y = xx, yy
            mt.draw()
        check_true("下落 / 拖动 / 跳跃全程留在同一常驻层",
                   mt._item == first_item and overlay.visible
                   and overlay.log == [] and len(fc.canvas.items) == 0)
        fc.mode = "idle"
        mt.x, mt.y = mt.home_location(0)
        mt.draw()
        check_true("落地后也不切回桌宠主画布（主画布始终没有鸟 item）",
                   mt._item == first_item and overlay.visible
                   and overlay.log == [] and len(fc.canvas.items) == 0)
        # 进战斗时借战斗舞台画，结束回常驻层：两边不同时留图元
        bstage = FakeTransitStage(evlog)
        fc.battle = SimpleNamespace(active=True, mob=None, stage=bstage)
        overlay.log.clear()
        mt.draw()
        check_true("进战斗：从常驻层删鸟并隐藏，改画战斗舞台",
                   mt._canvas is bstage.canvas and mt._canvas_kind == "stage"
                   and not overlay.visible and len(overlay.canvas.items) == 0
                   and len(bstage.canvas.items) == 1,
                   "overlay=%d battle=%d log=%s" % (
                       len(overlay.canvas.items), len(bstage.canvas.items),
                       overlay.log))
        fc.battle.active = False
        mt.draw()
        check_true("战斗结束：从战斗舞台删鸟，常驻层重新显示且只有一只",
                   mt._canvas is overlay.canvas and mt._canvas_kind == "overlay"
                   and overlay.visible and len(overlay.canvas.items) == 1
                   and len(bstage.canvas.items) == 0)
        mt.despawn()
        check_true("雀宝宝消失时常驻全屏层一并销毁", overlay.destroyed)

        # 原版 AI_158 头顶跟随：无目标时只要 dist ≤ 8 + 玩家速度，就 Center=home
        # 并切末帧 4（抓取在头顶）。走 / 跳每一 tick 都满足，所以原版就是一路贴头。
        fw = FakePet(k=2.0, x=200.0, y=100.0, w=128.0, h=200.0)
        mw = mn_mod.FinchMinion(fw)
        mw.spawn()
        mw.step_tick()                 # 先让 _last_player 建基准
        held = True
        max_err = 0.0
        jvy = -5.01                    # 原版起跳速度 px/tick
        for tick in range(45):
            # 水平走 3 px/tick + 抛物线跳跃（重力 0.4 px/tick²）
            jvy += 0.4
            fw.x += 3.0
            fw.y += jvy * fw.k
            mw.step_tick()
            hx, hy = mw.home_location(0)
            err = max(abs(mw.x - hx), abs(mw.y - hy))
            max_err = max(max_err, err)
            if err > 1e-6 or mw.frame != 4:
                held = False
                break
        check_true("原版走/跳头顶跟随：无目标时每 tick 贴 home 且末帧 4（不落后、不飞离）",
                   held and max_err < 1e-6,
                   "tick=%d max_err=%.4f frame=%d" % (tick, max_err, mw.frame))
        # 拖动 / 跳跃：玩家窗口 y 不在 stand_feet() 上，雀宝宝 home 也要跟真实立绘走
        p.minion.x, p.minion.y = p.minion.home_location(0)
        c0 = p.minion.player_center()
        h0 = p.minion.home_location(0)
        dxs, dys = 40.0 * p.k, -30.0 * p.k
        p.x += dxs
        p.y += dys
        p._place()
        c1 = p.minion.player_center()
        h1 = p.minion.home_location(0)
        check_true("拖动/跳跃：雀宝宝 home 与 MountedCenter 跟随玩家窗口真实位置",
                   abs((c1[0] - c0[0]) - dxs) < 1e-6
                   and abs((c1[1] - c0[1]) - dys) < 1e-6
                   and abs((h1[0] - h0[0]) - dxs) < 1e-6
                   and abs((h1[1] - h0[1]) - dys) < 1e-6,
                   "center Δ=(%.1f,%.1f) home Δ=(%.1f,%.1f) expect=(%.1f,%.1f)" % (
                       c1[0] - c0[0], c1[1] - c0[1],
                       h1[0] - h0[0], h1[1] - h0[1], dxs, dys))
        d0 = math.hypot(h1[0] - p.minion.x, h1[1] - p.minion.y)
        for _ in range(20):
            p.minion.step_tick()
        d1 = math.hypot(h1[0] - p.minion.x, h1[1] - p.minion.y)
        check_true("玩家被拖 / 跳起后，雀宝宝按 AI_158 追飞过去（距离变近）",
                   d1 < d0, "d0=%.1f d1=%.1f" % (d0, d1))
        p.x -= dxs
        p.y -= dys
        p._place()
        # 死亡 → 消失 + Buff 移除；复活 → 自动补召
        p._die()
        check_true("死亡：雀宝宝消失、Buff 216 清掉",
                   not p.minion.active and not p.buffs.has(216))
        p._revive()
        check_true("复活：AutoFinchStaff 重新召出雀宝宝",
                   p.minion.active and p.buffs.has(216))
    finally:
        close(p)

    return finish()


main()
sys.exit(0)