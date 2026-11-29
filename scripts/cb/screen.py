"""⑥電光掲示板(得点板): 北スタンド中央の後ろ。写真 Stadium-w3(2018-04-30、江戸村のとくぞう、CC BY-SA 4.0)で中身を読んだ。

黒い箱の LED の面に、左に LED の時計とその下の灰色の小さな板、左右に両チームの 1〜12 番の選手名、
中央に青い線で囲んだ得点の枠(チーム名、2nd・1st の見出し、T・G・PG・DG・SCORE の行、下に TOTAL)。
箱の下は灰色の鉄骨の格子、上に監視カメラ。位置は LED の面の幅と高さに対する割合で写真から読んだ(±2 %)。
チーム名・選手名・得点は架空(得点はラグビーの点の数え方で合うようにした)。"""
import math

from mathutils import Vector

from . import config, materials as M
from .util import MB, coll, text_obj

# 架空のチームと選手(実在の人ではない)
TEAM_L, TEAM_R = "外苑大", "AOBA"
NAMES_L = ["青山 翔太", "霞 大輝", "外苑 蓮", "信濃 陸", "千駄 湊", "神宮 悠真",
           "北原 樹", "権田 颯", "明石 蒼", "銀杏 陽翔", "星野 律", "杜 奏太"]
NAMES_R = ["赤坂 拓海", "原田 海斗", "代木 結翔", "四谷 碧", "青葉 隼", "若松 晴",
           "杉並 旭", "霞町 遥斗", "白金 航", "広尾 朔", "南 慧", ""]
PINK_L, PINK_R = {5, 7, 11}, {2, 5}           # 写真で番号の色が違う行(背番号の色分け)
# 得点: [左の 2nd, 左の 1st, 右の 1st, 右の 2nd](写真と同じ並び)
SCORE = [("T", 1, 2, 1, 1), ("G", 1, 1, 0, 1), ("PG", 1, 0, 1, 0), ("DG", 0, 0, 0, 0), ("SCORE", 10, 12, 8, 7)]
TOTAL = (22, 15)


def build():
    S = config.load()["screen"]
    c = coll("screen")
    mb = MB()
    frame = M.get("screen_frame")
    steel = M.get("grey_steel")
    x0 = S["x_face"]
    x1 = x0 + S["depth"]
    yc, w = S["y_center"], S["w"]
    ya, yb = yc + w / 2, yc - w / 2            # 前から見て左が +Y(西)
    zb, zt = S["z_bottom"], S["z_top"]
    mb.box(x0, x1, yb, ya, zb, zt, frame)

    # 箱の下の灰色の鉄骨の格子(写真では北スタンドの後ろの上に 2 m あまり見え、その下はスタンドに隠れる)。柱 4 本、
    # 横の梁 2.2 m ごと、間に X の筋かい。前と後ろの 2 面
    cols = [ya - 0.6, yc + w / 6, yc - w / 6, yb + 0.6]
    levels = [0.0]
    while levels[-1] + 2.2 < zb - 0.3:
        levels.append(levels[-1] + 2.2)
    levels.append(zb)
    for xx in (x0 + 0.25, x1 - 0.25):
        for y in cols:
            mb.box(xx - 0.18, xx + 0.18, y - 0.18, y + 0.18, 0.0, zb, steel)
        for z in levels[1:]:
            mb.bar((xx, ya - 0.6, z - 0.1), (xx, yb + 0.6, z - 0.1), 0.16, 0.2, steel)
        for (y0, y1_) in zip(cols, cols[1:]):
            for (za, zb_) in zip(levels, levels[1:]):
                mb.bar((xx, y0, za), (xx, y1_, zb_), 0.08, 0.08, steel)
                mb.bar((xx, y1_, za), (xx, y0, zb_), 0.08, 0.08, steel)
    for y in cols:
        for z in levels[1:]:
            mb.bar((x0 + 0.25, y, z - 0.1), (x1 - 0.25, y, z - 0.1), 0.12, 0.16, steel)
    # 上の監視カメラ(写真では中央の少し右、箱の上に小さな腕と白い筐体)
    cy_cam = yc - 2.2
    mb.box(x0 + 0.5, x0 + 0.7, cy_cam - 0.06, cy_cam + 0.06, zt, zt + 0.9, steel)
    mb.box(x0 + 0.15, x0 + 0.75, cy_cam - 0.18, cy_cam + 0.18, zt + 0.75, zt + 1.05, M.get("sign_white"))

    # LED の面
    m = 0.45
    xf = x0 - 0.02
    yl, yr = ya - m, yb + m                   # 面の左端・右端(前から見て)
    zt_, zb_ = zt - m, zb + m
    W_, H_ = yl - yr, zt_ - zb_
    led_bg = M.emissive("screen_image", M.srgb(20, 22, 24), 0.0, 0.0, base=M.srgb(14, 15, 16))
    mb.face(((xf, yl, zb_), (xf, yr, zb_), (xf, yr, zt_), (xf, yl, zt_)), led_bg)

    def Y(fx):
        return yl - W_ * fx

    def Z(fz):
        return zt_ - H_ * fz

    led_w = M.emissive("led_white", (1.0, 1.0, 0.96, 1), 1.6, 3.0, base=M.srgb(220, 220, 215))
    led_o = M.emissive("led_orange", (1.0, 0.55, 0.15, 1), 1.6, 3.0, base=M.srgb(230, 130, 40))
    led_p = M.emissive("led_pink", (1.0, 0.35, 0.6, 1), 1.6, 3.0, base=M.srgb(230, 90, 150))
    led_b = M.emissive("led_blue", (0.45, 0.5, 1.0, 1), 1.4, 2.6, base=M.srgb(110, 120, 240))
    xt = xf - 0.015

    # 時計: LED の目盛り 12 本(3・6・9・12 は太い)と短針・長針。下に灰色の小さな板
    cy, cz, r = Y(0.089), Z(0.19), 1.15
    for k in range(12):
        a = 2 * math.pi * k / 12
        L, wd = (0.32, 0.11) if k % 3 == 0 else (0.22, 0.08)
        dy, dz = math.sin(a), math.cos(a)
        p0 = (cy - dy * (r - L), cz + dz * (r - L))
        p1 = (cy - dy * r, cz + dz * r)
        ny, nz = dz * wd, dy * wd
        mb.face(((xt, p0[0] - ny, p0[1] - nz), (xt, p1[0] - ny, p1[1] - nz), (xt, p1[0] + ny, p1[1] + nz),
                 (xt, p0[0] + ny, p0[1] + nz)), led_w)
    for (ang, L, wd) in ((math.radians(300), r * 0.55, 0.09), (math.radians(140), r * 0.82, 0.06)):   # 時計回りの角(12 時から)
        dy, dz = math.sin(ang), math.cos(ang)
        ny, nz = dz * wd, dy * wd
        mb.face(((xt, cy - ny, cz - nz), (xt, cy - dy * L - ny, cz + dz * L - nz),
                 (xt, cy - dy * L + ny, cz + dz * L + nz), (xt, cy + ny, cz + nz)), led_w)
    mb.face(((xt, Y(0.064), Z(1.0)), (xt, Y(0.194), Z(1.0)), (xt, Y(0.194), Z(0.914)), (xt, Y(0.064), Z(0.914))),
            M.get("grey_steel"))

    # 中央の枠: 青い線(外の枠、チーム名の下、TOTAL の上)
    def hline(fx0, fx1, fz, t=0.05):
        mb.face(((xt, Y(fx0), Z(fz) - t), (xt, Y(fx1), Z(fz) - t), (xt, Y(fx1), Z(fz) + t), (xt, Y(fx0), Z(fz) + t)), led_b)

    def vline(fx, fz0, fz1, t=0.05):
        mb.face(((xt, Y(fx) + t, Z(fz1)), (xt, Y(fx) - t, Z(fz1)), (xt, Y(fx) - t, Z(fz0)), (xt, Y(fx) + t, Z(fz0))), led_b)

    FX0, FX1, FZ0, FZ1 = 0.405, 0.775, 0.03, 0.96
    for fz in (FZ0, 0.17, 0.81, FZ1):
        hline(FX0, FX1, fz)
    vline(FX0, FZ0, FZ1)
    vline(FX1, FZ0, FZ1)
    mb.build("screen", c)

    nrm = Vector((-1.0, 0.0, 0.0))

    def T(name, body, h, mat, fx, fz, align="CENTER", maxw=None):
        jp = not body.isascii()
        text_obj("screen_" + name, body, h, mat, c, Vector((xt - 0.005, Y(fx), Z(fz))), nrm, align=align, jp=jp, max_width=maxw)

    # チーム名、見出し、得点の行、TOTAL
    T("team_l", TEAM_L, 0.62, led_w, 0.50, 0.106, maxw=2.6)
    T("team_r", TEAM_R, 0.55, led_w, 0.69, 0.106, maxw=2.2)
    cols_fx = (0.44, 0.515, 0.665, 0.735)
    for j, (fx, lab) in enumerate(zip(cols_fx, ("2nd", "1st", "1st", "2nd"))):
        T("head%d" % j, lab, 0.38, led_o, fx, 0.222)
    for i, (lab, a, b, cc, d) in enumerate(SCORE):
        fz = (0.314, 0.43, 0.544, 0.654, 0.766)[i]
        T("lab%d" % i, lab, 0.42 if lab == "SCORE" else 0.55, led_w, 0.60, fz, maxw=1.2)
        for j, v in enumerate((a, b, cc, d)):
            T("v%d_%d" % (i, j), str(v), 0.52, led_w, cols_fx[j], fz)
    T("total_l", str(TOTAL[0]), 0.82, led_w, 0.487, 0.886)
    T("total_r", str(TOTAL[1]), 0.78, led_w, 0.705, 0.886)
    T("total", "TOTAL", 0.45, led_w, 0.60, 0.886, maxw=1.4)

    # 両チームの選手名(左は 1〜12 を 0.62 m ごと、右も同じ。番号は右寄せ、名前は左寄せ)
    for side, names, pink, fxn, fz0, dz, maxw in (("l", NAMES_L, PINK_L, 0.232, 0.10, 0.0746, 2.7),
                                                   ("r", NAMES_R, PINK_R, 0.815, 0.126, 0.0712, 2.0)):
        for k in range(12):
            fz = fz0 + dz * k
            T("n%s%d" % (side, k), str(k + 1), 0.44, led_p if (k + 1) in pink else led_w, fxn, fz, align="RIGHT")
            if names[k]:
                T("p%s%d" % (side, k), names[k], 0.44, led_w, fxn + 0.008, fz, align="LEFT", maxw=maxw)
