"""⑤細部: 縦通路の段、出入口の箱、手すり。花園の details.py を秩父宮に合わせて直したもの。

出入口の箱の色は写真から: 青い区画は薄い水色、黄色い区画は薄い黄色、北は赤い枠(写真 Asian Rugby-3、Stadium-w3)。
"""
from . import config, layout, materials as M, seats
from .util import MB, coll


def rail_u(mb, u0, u1, d, z, h=1.1, mat=None, post=1.5):
    """u 方向の手すり(支柱、笠木、中桟)。"""
    mat = mat or M.get("aluminium")
    if u1 - u0 < 0.3:
        return
    n = max(1, round((u1 - u0) / post))
    for i in range(n + 1):
        u = u0 + (u1 - u0) * i / n
        mb.cyl((u, d, z), (u, d, z + h), 0.022, mat, n=6)
    mb.cyl((u0, d, z + h), (u1, d, z + h), 0.028, mat, n=6)
    mb.cyl((u0, d, z + h * 0.5), (u1, d, z + h * 0.5), 0.016, mat, n=5)


def rail_line(mb, p0, p1, h=1.0, mat=None, post=1.5):
    """p0 から p1(局所座標の床の点、傾いていてよい)に沿う手すり。"""
    mat = mat or M.get("aluminium")
    L = sum((a - b) ** 2 for a, b in zip(p0, p1)) ** 0.5
    if L < 0.3:
        return
    n = max(1, round(L / post))
    for i in range(n + 1):
        q = [a + (b - a) * i / n for a, b in zip(p0, p1)]
        mb.cyl(q, (q[0], q[1], q[2] + h), 0.022, mat, n=6)
    top = [(p0[0], p0[1], p0[2] + h), (p1[0], p1[1], p1[2] + h)]
    mb.cyl(top[0], top[1], 0.028, mat, n=6)


VOM_DROP = 1.2      # 出入口の床は横通路から奥へ下がる(奥の口の高さを取るため。推定)


def _vom_mat(name, u):
    if layout.base_name(name) == "north":
        return M.get("vom_red")
    return M.get("vom_yellow") if seats.seat_color(name, u) == "yellow" else M.get("vom_blue")


def _gate_no(c, xf, v, zn, name):
    """出入口の白い札にゲート番号(JSC の座席案内の番号)。"""
    from mathutils import Vector
    from .util import text_obj
    if v.get("no") is None:
        return
    um = (v["u0"] + v["u1"]) / 2
    if _hood(name):
        p = xf @ Vector((um, v["d0"] - 0.11, zn + 0.9 - 0.35))   # 箱の前の帯の札
    else:
        p = xf @ Vector((um, v["d1"] - 0.185, zn + 0.5))
    nrm = (xf.to_3x3() @ Vector((0, -1, 0))).normalized()
    text_obj("gate_no_%s_%d" % (name, v["no"]), str(v["no"]), 0.26, M.get("text_dark"), c, p, nrm)


def _vom(mb, name, T, v):
    """出入口: 横通路の後ろの段を切った上の開いた穴。両脇は段ごとの低いコンクリートの壁(段+0.9 m)と手すり、
    床は奥へ下がり、奥の壁に暗い口と色の枠、口の上の手すりにゲート番号の札。写真 Rugby2・Stadium-4・03。"""
    conc, wall = M.get("concrete"), M.get("concrete_light")
    col = _vom_mat(name, (v["u0"] + v["u1"]) / 2)
    if layout.base_name(name) == "north":
        wall = col                     # 北スタンドの出入口は両脇と奥の壁まで赤く塗ってある(写真 Stadium-w3)
    u0, u1, d0, d1, zf = v["u0"], v["u1"], v["d0"], v["d1"], v["zf"]
    zb = zf - VOM_DROP
    rows = [t for t in T if d0 - 1e-6 <= t["d0"] < d1 - 1e-6]
    nxt = [t for t in T if t["d0"] >= d1 - 1e-6]
    zn = nxt[0]["z"] if nxt else rows[-1]["z"] + rows[-1]["riser"]
    mb.face(((u0, d0, zf + 0.01), (u1, d0, zf + 0.01), (u1, d1 - 0.2, zb), (u0, d1 - 0.2, zb)), conc)
    hood = _hood(name)
    zr = zn + 0.9                      # 箱の屋根の高さ(後ろの列の手すりの高さ)
    if hood:
        # 写真 023・025: 出入口全体に色の箱がかぶさる。両脇は縦の板、上は平らな屋根、横通路の側に番号の帯、帯の下が開く
        for (x0, x1) in ((u0 - 0.2, u0), (u1, u1 + 0.2)):
            mb.box(x0, x1, d0, d1, zb, zr, col)
        mb.box(u0 - 0.2, u1 + 0.2, d0, d1, zr - 0.15, zr, col)
        mb.box(u0 - 0.2, u1 + 0.2, d0 - 0.06, d0 + 0.12, zr - HOOD_BAND, zr, col)
        mb.box(u0 - 0.05, u1 + 0.05, d0 + 0.12, d1 - 0.2, zr - 0.2, zr - 0.15, M.get("vom_inner"))
    else:
        for t in rows:
            top = t["z"] + 0.9
            mb.box(u0 - 0.2, u0, t["d0"], t["d1"], zb, top, wall)
            mb.box(u1, u1 + 0.2, t["d0"], t["d1"], zb, top, wall)
        for u in (u0 - 0.1, u1 + 0.1):
            rail_line(mb, (u, d0 + 0.1, rows[0]["z"] + 0.9), (u, d1 - 0.1, rows[-1]["z"] + 0.9), h=0.5)
    # 奥の壁と口
    mb.box(u0 - 0.2, u1 + 0.2, d1 - 0.2, d1, zb, zn, wall if not hood else col)
    hm = min(2.3, zn - zb - 0.35)
    mb.box(u0 + 0.35, u1 - 0.35, d1 - 0.23, d1 - 0.2, zb, zb + hm, M.get("black"))
    for (x0, x1) in ((u0 + 0.15, u0 + 0.35), (u1 - 0.35, u1 - 0.15)):
        mb.box(x0, x1, d1 - 0.26, d1 - 0.2, zb, zb + hm + 0.2, col)
    mb.box(u0 + 0.15, u1 - 0.15, d1 - 0.26, d1 - 0.2, zb + hm, zb + hm + 0.2, col)
    um = (u0 + u1) / 2
    if hood:
        # 箱の上の後ろの列の前の手すり、帯の上の番号の札
        rail_u(mb, u0 - 0.2, u1 + 0.2, d1 - 0.1, zr, h=0.6)
        mb.box(um - 0.4, um + 0.4, d0 - 0.1, d0 - 0.06, zr - 0.62, zr - 0.08, M.get("sign_white"))
    else:
        rail_u(mb, u0 - 0.2, u1 + 0.2, d1 - 0.1, zn, h=0.9)
        mb.box(um - 0.4, um + 0.4, d1 - 0.16, d1 - 0.12, zn + 0.25, zn + 0.75, col)
        mb.box(um - 0.32, um + 0.32, d1 - 0.17, d1 - 0.16, zn + 0.31, zn + 0.69, M.get("sign_white"))


HOOD_BAND = 0.7     # 箱の前の帯の高さ(写真 023 で開口の 1/3 ほど。推定)


def _hood(name):
    """色の箱がかぶさる出入口か。箱はバックスタンドだけ(写真 023・025・03 にはっきり写る)。
    北スタンドは箱がなく赤く塗った壁だけ(写真 007・Stadium-w3)。南スタンドは写真 04・019 に、メインスタンドは写真 03 の手前と Rugby1 に箱が写らない。"""
    return name == "east"           # 角のブロック(east_c0・c1)の出入口は灰色の壁(写真 02 の手前)


FRONT_MESH = ("south",)     # 前の壁の上が網の柵のスタンド(写真 025: 南スタンドの前の通路と芝の間)


def _front_mesh(mb, u0, u1, d, z, h=1.2):
    """前の壁の上の網の柵(高さ 1.2 m、2.5 m ごとの柱、上下の横棒)。写真 025。"""
    mesh, steel = M.get("fence_mesh"), M.get("grey_steel")
    mb.face(((u0, d, z), (u1, d, z), (u1, d, z + h), (u0, d, z + h)), mesh)
    for zz in (z + 0.04, z + h):
        mb.cyl((u0, d, zz), (u1, d, zz), 0.025, steel, n=6)
    n = max(1, int((u1 - u0) / 2.5))
    for i in range(n + 1):
        u = u0 + (u1 - u0) * i / n
        mb.cyl((u, d, z), (u, d, z + h), 0.03, steel, n=6)


def build():
    c = coll("details")
    sc = config.load()["seats"]
    for name in layout.names():
        st = layout.stand(name)
        xf = layout.xf(name)
        T = layout.treads(st)
        V = layout.voms(st)
        AU = layout.aisle_us(st)
        w, ew = sc["aisle_w"], sc["edge_w"]

        # 縦通路: 少し明るいコンクリートの帯と、蹴上げを半分に割る小段。端の通路は斜めの縁に沿わせる
        mb = MB(xf)
        step = M.get("concrete_light")
        for t in T:
            if t["kind"] != "row":
                continue
            dA, dB = t["d0"], t["d1"] - 0.42
            a0, b0 = layout.u_range(st, dA)
            a1, b1 = layout.u_range(st, dB)
            if min(b0 - a0, b1 - a1) < 2 * ew + 0.5:
                continue
            lanes = [((u - w / 2, u + w / 2), (u - w / 2, u + w / 2)) for u in AU
                     if a0 + ew < u < b0 - ew and a1 + ew < u < b1 - ew]
            lanes += [((a0, a0 + ew), (a1, a1 + ew)), ((b0 - ew, b0), (b1 - ew, b1))]
            # 縦通路の上に載る出入口の箱の両脇の短い階段(箱の段だけ)
            for v in V:
                if v["d0"] - 1e-6 <= t["d0"] < v["d1"] - 1e-6:
                    lanes += [((s0, s1), (s0, s1)) for (s0, s1) in v.get("side", [])]
            for (l0a, l1a), (l0b, l1b) in lanes:
                um = (l0a + l1a) / 2
                if any(v["u0"] - 0.3 < um < v["u1"] + 0.3 and v["d0"] - 1e-6 <= t["d0"] < v["d1"] - 1e-6 for v in V):
                    continue
                zl = t["z"] + 0.006
                mb.face(((l0a, dA, zl), (l1a, dA, zl), (l1b, dB, zl), (l0b, dB, zl)), step)
                mb.box(l0b, l1b, dB, t["d1"], t["z"], t["z"] + t["riser"] / 2, step, bottom=False)
        if not mb.empty():
            mb.build("aisles_" + name, c)

        # 座席のないスタンド(北)の長いベンチ: 各段に灰色の金属の腰掛け(写真 Stadium-w3)
        if layout.base_name(name) in sc.get("no_seats", []):
            mb = MB(xf)
            steel = M.get("grey_steel")
            for t in T:
                if t["kind"] != "row":
                    continue
                a, b = layout.u_range(st, t["d0"] + 0.4)
                cuts = [(u - w / 2, u + w / 2) for u in AU] + [(a - 1, a + ew), (b - ew, b + 1)]
                cuts += [(v["u0"] - 0.35, v["u1"] + 0.35) for v in V if v["d0"] - 1e-6 <= t["d0"] < v["d1"] - 1e-6]
                for (x0, x1) in layout.subtract(a, b, cuts):
                    if x1 - x0 < 1.0:
                        continue
                    mb.box(x0, x1, t["d0"] + 0.28, t["d0"] + 0.52, t["z"] + 0.38, t["z"] + 0.43, steel)
                    k = max(1, int((x1 - x0) / 2.0))
                    for j in range(k + 1):
                        x = x0 + 0.1 + (x1 - x0 - 0.2) * j / k
                        mb.box(x - 0.03, x + 0.03, t["d0"] + 0.38, t["d0"] + 0.44, t["z"], t["z"] + 0.38, steel)
            if not mb.empty():
                mb.build("benches_" + name, c)

        # 出入口
        mb = MB(xf)
        for v in V:
            _vom(mb, name, T, v)
            nxt = [t for t in T if t["d0"] >= v["d1"] - 1e-6]
            _gate_no(c, xf, v, nxt[0]["z"] if nxt else v["ztop"], name)
        if not mb.empty():
            mb.build("voms_" + name, c)

        # 手すり: 前の壁の上、横通路の前
        mb = MB(xf)
        a, b = layout.u_range(st, 0.15)
        if layout.base_name(name) in FRONT_MESH:
            _front_mesh(mb, a + 0.1, b - 0.1, 0.15, st["front_wall_h"])
        else:
            rail_u(mb, a + 0.1, b - 0.1, 0.15, st["front_wall_h"])
        flats = [t for t in T if t["kind"] == "flat"]
        mids = flats[1:-1] if T[0]["kind"] == "flat" else flats[:-1]
        for t in mids:
            a, b = layout.u_range(st, t["d0"])
            if b - a < 2 * ew + 0.5:
                continue
            cuts = [(u - w / 2, u + w / 2) for u in AU]
            for (x0, x1) in layout.subtract(a + ew, b - ew, cuts):
                rail_u(mb, x0 + 0.05, x1 - 0.05, t["d0"] + 0.08, t["z"], h=1.0)
        if not mb.empty():
            mb.build("rails_" + name, c, smooth=True)
