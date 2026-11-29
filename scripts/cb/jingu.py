"""明治神宮野球場(神宮球場)。exterior.py から呼ぶ。

確かな情報から作る(出どころは docs/reference.md の「神宮球場」):
- 客席の外形と高さ: PLATEAU 2025 新宿区の建物 LOD2(config/jingu_plateau.json、1 m おきの高さの表)。
  空中写真(国土地理院、refs/map_jingu)と重ねて、外形がずれないことを確かめた。
- グラウンド: 公式の両翼 97.5 m・中堅 120 m・左右中間 112.3 m。本塁は、内野スタンドの内側の縁(模型の X 軸と Y 軸に平行)と
  直線のバックネットから決め、PLATEAU の客席の縁までの距離(両翼 95〜98 m、中堅 122 m、左右中間 112 m)で確かめた。
- 照明塔 6 基(内野 4・外野 2)、スコアボードの表示部 12 × 27.2 m、外野フェンス 3.3 m(ラバー 1.8 m+金網 1.5 m)は
  Wikipedia(球場の公式サイトの数字)。形・色・構成は Commons の写真(2016〜2025 年)。

座標: 本塁 HOME から中堅へ +u、三塁(レフト)側へ +v。レフトの線は模型の +X、ライトの線は -Y。高さは PLATEAU の足もとを 0。
"""
import json
import math
import os

from mathutils import Matrix, Vector

from . import config, materials as M
from .util import MB, coll, text_obj

HOME = (198.1, 65.3)
S2 = math.sqrt(0.5)
U = (S2, -S2)          # 中堅の向き
V = (S2, S2)           # 三塁側
C = (240.5, 22.9)      # 客席の断面を取る放射の中心(グラウンドの中ほど)

BS_TOP = 8.6           # バックスクリーンの黒い斜面の上端(写真 042 でスコアボードの下の広告 z 10.1 より下。推定)
PITCH = 0.85           # 客席の段の奥行(推定。座席の前後幅の写真の見た目)
SEAT_W = 0.5           # 1 席の幅
AISLE_EVERY = 13.0     # 縦通路の間隔(内側の縁の長さ。写真 040 のブロックの幅)
AISLE_W = 1.1

# 照明塔の灯具の中心(空中写真で読んだ灯具の枠の真上からの位置、±3 m)。本塁と中堅を結ぶ線に対して左右対称に並ぶ
TOWERS = [(282.6, 113.6), (220.0, 126.0), (138.0, 45.0), (150.0, -19.4), (256.0, -82.0), (340.0, 6.0)]
TOWER_HEAD_Z = 36.5    # 灯具の中心の高さ(比較写真 2 枚の向きの交点から測った 35〜38 m)

# 外野フェンスの架空の広告(実在の企業名は使わない)
FENCE_ADS = ["ガイエン食品", "KASUMI BANK", "イチョウ生命", "SHINANOMACHI", "アオヤマ建設", "GAIEN WATER",
             "カスミ運輸", "SENDAGAYA", "メイジ通り商会", "JINGU-MAE", "ホシノ電機", "KITA-AOYAMA"]


def W(u, v, z=0.0):
    return (HOME[0] + u * U[0] + v * V[0], HOME[1] + u * U[1] + v * V[1], z)


def to_uv(x, y):
    dx, dy = x - HOME[0], y - HOME[1]
    return (dx * U[0] + dy * U[1], dx * V[0] + dy * V[1])


# ---------------------------------------------------------------- 高さの表
class HMap:
    def __init__(self):
        with open(os.path.join(config.ROOT, "config", "jingu_plateau.json")) as f:
            d = json.load(f)
        self.X0, self.Y0, self.st = d["X0"], d["Y0"], d["step"]
        self.nx, self.ny, self.h = d["nx"], d["ny"], d["h"]

    def at(self, x, y):
        i = int((x - self.X0) / self.st)
        j = int((y - self.Y0) / self.st)
        if 0 <= i < self.nx and 0 <= j < self.ny:
            v = self.h[j][i]
            return None if v < 0 else v
        return None


def _smooth(vals, w):
    out = []
    n = len(vals)
    for i in range(n):
        s = [vals[(i + k) % n] for k in range(-w, w + 1) if vals[(i + k) % n] is not None]
        out.append(sum(s) / len(s) if s and vals[i] is not None else None)
    return out


def _gauss(vals, sigma, cut=None):
    """円周の値の列をガウスでならす(None は飛ばす)。cut(i, j) が真なら i と j は混ぜない。"""
    n = len(vals)
    w = int(3 * sigma)
    ks = [math.exp(-0.5 * (k / sigma) ** 2) for k in range(-w, w + 1)]
    out = []
    for i in range(n):
        if vals[i] is None:
            out.append(None)
            continue
        sw = sv = 0.0
        for k, g in zip(range(-w, w + 1), ks):
            j = (i + k) % n
            if vals[j] is None or (cut and cut(i, j)):
                continue
            sw += g
            sv += g * vals[j]
        out.append(sv / sw)
    return out


# 外野フェンスの本塁からの距離(公式: 両翼 97.5 m、左右中間 112.3 m、中堅 120 m)を、中堅からの角 φ の
# なめらかな式 a + b cos 2φ + c cos 4φ で表す(3 点を通る)
FENCE_A, FENCE_B, FENCE_C = 100.18, 17.14, 2.68


def fence_r(phi):
    return FENCE_A + FENCE_B * math.cos(2 * phi) + FENCE_C * math.cos(4 * phi)


def _fence_hit(theta, off=0.0):
    """C からの放射 θ が、フェンスの曲線(外へ off)と交わる C からの距離。"""
    a = math.radians(theta)
    lo, hi = 30.0, 200.0
    for _ in range(50):
        m = (lo + hi) / 2
        x, y = C[0] + m * math.cos(a), C[1] + m * math.sin(a)
        u, v = to_uv(x, y)
        if math.hypot(u, v) < fence_r(math.atan2(v, u)) + off:
            lo = m
        else:
            hi = m
    return lo


def rays(step=0.5):
    """C からの放射ごとの断面。[(θ, ri, ro, zf(d), kind, rcut)]。kind は 'stand' か 'front'(本塁の後ろの建物つき)。"""
    hm = HMap()
    n = int(360 / step)
    raw = []
    for k in range(n):
        a = math.radians(k * step)
        ca, sa = math.cos(a), math.sin(a)
        prof = []
        r = 30.0
        ri = None
        while r < 175.0:
            z = hm.at(C[0] + r * ca, C[1] + r * sa)
            if z is not None:
                if ri is None:
                    ri = r
                prof.append((r, z))
            elif ri is not None:
                break
            r += 0.5
        if ri is None or len(prof) < 12:
            raw.append(None)
            continue
        rcut = None
        for (r0, z0), (r1, z1) in zip(prof, prof[1:]):
            if z1 - z0 > 8.0 and to_uv(C[0] + r1 * ca, C[1] + r1 * sa)[0] < -20:   # 本塁の後ろだけ(中堅はスコアボード)
                rcut = r1
                break
        raw.append((ri, prof[-1][0] + 0.5, prof, rcut))
    # PLATEAU の高さの表の短い抜け(16 度まで。三塁側のポールの手前と本塁の後ろに 1〜4 本)は両隣から埋める。
    # 一塁側の同じ所は抜けていないので、実際の切れ目ではなく表の抜けとみなす
    # 三塁側のポールの手前(θ 52.5〜67.5 度)は、PLATEAU の客席の建物がここで切れて外周が 20 m 以上内へへこむ。
    # 一塁側の同じ所(θ 200〜215 度)は続いているので、表の切れ目とみなして両隣から埋める
    for k in range(n):
        if 52.5 <= k * step <= 67.5:
            raw[k] = None
    orig = list(raw)
    GAP = int(16 / step)
    for k in range(n):
        if orig[k] is not None:
            continue
        lo = next((q for q in range(1, GAP + 1) if orig[(k - q) % n] is not None), None)
        hi = next((q for q in range(1, GAP + 1) if orig[(k + q) % n] is not None), None)
        if lo is None or hi is None:
            continue
        A, B = orig[(k - lo) % n], orig[(k + hi) % n]
        f = lo / (lo + hi)
        ri_n = A[0] + (B[0] - A[0]) * f
        ro_n = A[1] + (B[1] - A[1]) * f
        nb = A if f < 0.5 else B
        sh = ri_n - nb[0]
        rc = (A[3] + (B[3] - A[3]) * f) if (A[3] and B[3]) else (nb[3] + sh if nb[3] else None)
        raw[k] = (ri_n, ro_n, [(r + sh, z) for (r, z) in nb[2]], rc)
    # 内側の縁と外周は PLATEAU の 1 m の格子のぎざぎざをガウス(σ 2〜3 度)でならす。内側の縁は本塁の後ろとも混ぜて
    # 段が跳ばないようにし、外周は本塁の後ろの建物とは混ぜない
    isf = [bool(x and x[3]) for x in raw]
    cut = lambda i, j: isf[i] != isf[j]
    ri_s = _gauss([x[0] if x else None for x in raw], 2.0 / step)
    NB = 6     # 断面の高さは前後 ±3 度の放射の平均
    ro_s = _gauss([x[1] if x else None for x in raw], 3.0 / step, cut)
    # 外野(両翼のポールの間)の内側の縁は、公式の距離を通るフェンスの曲線にそろえる(ポールの前後 2 度で PLATEAU とつなぐ)
    for k in range(n):
        if ri_s[k] is None or isf[k]:
            continue
        th = k * step
        u, v = to_uv(*P(th, ri_s[k])[:2])
        phi = abs(math.degrees(math.atan2(v, u)))
        w = min(1.0, max(0.0, (47.0 - phi) / 4.0))
        if w > 0:
            ri_s[k] = w * _fence_hit(th, 0.35) + (1 - w) * ri_s[k]
    # 本塁のまわり(u < 8 m)は、写真 040 で客席の前の縁が模型より 1〜3 m 奥(ベンチの前の縁と本塁の後ろの壁から。
    # 壁は u −17.5〜−20 m)。u 8 m から −2 m にかけてなめらかに 2 m 外へ下げる(段差を作らない)
    for k in range(n):
        if ri_s[k] is None:
            continue
        u, v = to_uv(*P(k * step, ri_s[k])[:2])
        t = min(1.0, max(0.0, (8.0 - u) / 10.0))
        ri_s[k] += 2.0 * t * t * (3 - 2 * t)
    # 両翼のポールの前後(本塁から見て 38〜62 度)は、内野席の前の壁がポールへ寄っていく所で、ブルペンのくぼみと
    # フェンスへのつなぎで波打つので、σ 4 度でもう一度ならす(写真 308 では前の壁はひと続きのなめらかな線)
    ri_w = _gauss(ri_s, 4.0 / step)
    for k in range(n):
        if ri_s[k] is None:
            continue
        u, v = to_uv(*P(k * step, ri_s[k])[:2])
        phi = abs(math.degrees(math.atan2(v, u)))
        wz = min(1.0, max(0.0, min(phi - 38.0, 62.0 - phi) / 4.0))
        ri_s[k] = wz * ri_w[k] + (1 - wz) * ri_s[k]
    out = []
    for k, x in enumerate(raw):
        if not x:
            out.append(None)
            continue
        ri, ro, prof, rcut = ri_s[k], ro_s[k], x[2], x[3]
        # 断面の高さを、奥行に対する割合 t = d / 奥行 の関数にする。前後の放射も混ぜて 1 m の格子の段差をならす
        depth = ((rcut - x[0] + ri) if rcut else ro) - ri
        NBIN = 48
        acc = [[0.0, 0] for _ in range(NBIN)]
        for kk in range(-NB, NB + 1):
            y = raw[(k + kk) % n]
            if not y or (y[3] is None) != (rcut is None):
                continue
            dy = (y[3] if y[3] else y[1]) - y[0]
            for r, z in y[2]:
                if (y[3] is not None and r >= y[3]) or z > 15.5:
                    continue                   # 本塁の後ろの建物と、中堅のスコアボード(27 m)は客席の断面に入れない
                b = min(NBIN - 1, max(0, int((r - y[0]) / dy * NBIN)))
                acc[b][0] += z
                acc[b][1] += 1
        prof_t = []
        for b, (sz, cnt) in enumerate(acc):
            if cnt:
                prof_t.append(((b + 0.5) / NBIN, sz / cnt))

        def zf(d, prof_t=prof_t, depth=depth):
            t = d / depth
            if t <= prof_t[0][0]:
                return prof_t[0][1]
            for (t0, z0), (t1, z1) in zip(prof_t, prof_t[1:]):
                if t0 <= t <= t1:
                    return z0 + (z1 - z0) * (t - t0) / (t1 - t0)
            return prof_t[-1][1]
        out.append(dict(theta=k * step, ri=ri, ro=ro, zf=zf, kind="front" if rcut else "stand",
                        rcut=(rcut - x[0] + ri) if rcut else None, depth=depth))
    # 本塁の後ろの建物: 下段と建物の境は u = -43 m の直線、外壁は C を中心とする円弧(PLATEAU の屋根の帯と空中写真の白い屋根の形)。
    # 1 m の格子で決めた放射ごとの値のぎざぎざをなくす
    F = [x for x in out if x and x["kind"] == "front"]
    if F:
        rf = sum(x["ro"] for x in F) / len(F)
        for x in F:
            a = math.radians(x["theta"])
            du = math.cos(a) * U[0] + math.sin(a) * U[1]
            u_c = (C[0] - HOME[0]) * U[0] + (C[1] - HOME[1]) * U[1]
            if du < -0.2:
                x["rcut"] = (-43.0 - u_c) / du
                x["depth"] = x["rcut"] - x["ri"]
            x["ro"] = rf
    # 断面の高さも放射の向きにならす(σ 3 度)。内側の縁からの実際の距離 d(0.5 m ごと)の表にして、同じ d どうしで混ぜる。
    # 割合 t = d / 奥行 で混ぜると、奥行の違う隣(本塁の後ろの建物の脇、ポールの前後)で同じ位置の高さが食い違って段が切れる
    DS = 0.5
    tab = []
    for x in out:
        if not x:
            tab.append(None)
            continue
        nb = int(x["depth"] / DS) + 1
        tab.append([x["zf"](min(x["depth"], (b + 0.5) * DS)) for b in range(nb)])
    NDB = max(len(t) for t in tab if t)
    cols = [_gauss([(t[b] if t and b < len(t) else None) for t in tab], 3.0 / step) for b in range(NDB)]
    for k, x in enumerate(out):
        if not x:
            continue
        zs = [cols[b][k] for b in range(len(tab[k]))]
        for b in range(1, len(zs)):
            zs[b] = max(zs[b], zs[b - 1])

        def zf2(d, zs=zs):
            f = d / DS - 0.5
            if f <= 0:
                return zs[0]
            b = int(f)
            if b >= len(zs) - 1:
                return zs[-1]
            return zs[b] + (zs[b + 1] - zs[b]) * (f - b)
        x["zf"] = zf2
    # 中堅の近く(バックスクリーンの両脇)の外野席は、写真 040・042 で上端がスコアボードの下の広告の下端(z 10)と同じ高さ。
    # PLATEAU の高さには外野中央の棟の両脇の低い棟(13.8 m)が混ざっているとみて、|v| < 22 m は 9.8 m まで、|v| 32 m で元へ戻す
    for k, x in enumerate(out):
        if not x:
            continue
        u, v = to_uv(*P(k * step, x["ro"])[:2])
        if u < 100:
            continue
        f = min(1.0, max(0.0, (abs(v) - 22.0) / 10.0))
        if f >= 1.0:
            continue

        def zf4(d, zf=x["zf"], f=f):
            z = zf(d)
            return min(z, 9.8) * (1 - f) + z * f
        x["zf"] = zf4
    # 本塁の後ろとその両脇(ネット裏と、ベンチの後ろ)は、最前列がほぼグラウンドの高さで前の壁は 1.2 m(写真 040)。
    # PLATEAU の高さは前のほうが高く出る(2 階席の下の天井などを拾う)ので、前の段は 0.5 m から傾き 0.4 で始める。
    # 建物つきの放射は全部、その両隣は 10 度かけて元へ戻す
    fr = [k for k, x in enumerate(out) if x and x["kind"] == "front"]
    if fr:
        k0, k1 = min(fr), max(fr)
        span = int(10 / step)
        for k, x in enumerate(out):
            if not x:
                continue
            dk = 0 if k0 <= k <= k1 else min(abs(k - k0), abs(k - k1))
            if dk > span:
                continue
            w = 1.0 - dk / span

            def zf3(d, zf=x["zf"], w=w):
                z = zf(d)
                return z - w * max(0.0, z - (0.5 + 0.4 * d))
            x["zf"] = zf3
    return out


def P(theta, r, z=0.0):
    a = math.radians(theta)
    return (C[0] + r * math.cos(a), C[1] + r * math.sin(a), z)


# ---------------------------------------------------------------- グラウンド
def _poly_uv(pts, z):
    return [W(u, v, z) for (u, v) in pts]


def field(c):
    """人工芝、赤土(アンツーカー)の内野とマウンド、ライン、ブルペン(写真 040・060)。"""
    turf = M.get("jingu_turf")
    clay = M.get("jingu_clay")
    line = M.get("line_white")
    mb = MB()
    # 芝はスタンドの内側の縁まで(外へ少しはみ出してスタンドの下に隠す)
    R = rays(1.0)
    # 地図の運動場の面(高さ 0.008)より上に敷く
    ring = [P(x["theta"], x["ri"] + 1.5, 0.03) for x in R if x]
    mb.face(ring, turf)
    z1, z2, z3 = 0.036, 0.042, 0.048
    # 内野の赤土: マウンドの中心(18.44, 0)から半径 29 m(95 ft)の弧と、線の外へ 0.9 m の走路
    mc = 18.44
    rr = 29.0
    pts = []
    # 一塁の線(v = -u)の外 0.9 m から弧を回って三塁の線(v = u)の外 0.9 m へ
    off = 0.9 * math.sqrt(2)
    def arc_end(sign):
        # 線 v = sign*(u) - sign*off を、円 (u-mc)^2 + v^2 = rr^2 と交わらせる
        lo, hi = 0.0, 60.0
        for _ in range(60):
            m = (lo + hi) / 2
            v = sign * m - sign * off * 0.5
            if (m - mc) ** 2 + v ** 2 < rr ** 2:
                lo = m
            else:
                hi = m
        return lo
    ue_r = arc_end(-1)
    ue_l = arc_end(1)
    a0 = math.atan2(-(ue_r - off * 0.5), ue_r - mc)
    a1 = math.atan2((ue_l - off * 0.5), ue_l - mc)
    pts.append((-0.6, 0.0))
    pts.append((ue_r, -(ue_r - off * 0.5)))
    for i in range(1, 48):
        a = a0 + (a1 - a0) * i / 48
        pts.append((mc + rr * math.cos(a), rr * math.sin(a)))
    pts.append((ue_l, ue_l - off * 0.5))
    mb.face(_poly_uv(pts, z1), clay)
    # 内側の芝(塁の間の四角。線から 0.9 m 内、塁の手前で角を落とす)
    b = 27.43
    g = []
    for (pa, pb) in ((0.9, 0.9), (b - 3.2, 0.9), (b - 1.8, 2.4), (b - 0.9, b - 0.9), (2.4, b - 1.8), (0.9, b - 3.2)):
        g.append(((pa + pb) * S2, (pb - pa) * S2))
    mb.face(_poly_uv(g, z2), turf)
    # マウンド(半径 2.74 m)と本塁のまわり(半径 3.96 m)
    for (cu, rad) in ((mc, 2.74), (0.0, 3.96)):
        mb.face([W(cu + rad * math.cos(2 * math.pi * i / 40), rad * math.sin(2 * math.pi * i / 40), z3) for i in range(40)], clay)
    # ライン: ファウルラインはフェンスまで、打席、塁
    for sgn in (-1, 1):
        L = 97.5
        mb.face(_poly_uv(_strip((0.0, 0.0), (L * S2, sgn * L * S2), 0.08), z3 + 0.002), line)
        # 打席の枠(1.22 × 1.83 m、本塁から 0.15 m 離す)
        for (pa, pb) in (((0.15 + 0.0) * 1, 0.0),):
            pass
        v0 = sgn * 0.15
        v1 = sgn * (0.15 + 1.22)
        for (a, bb) in (((-0.9, v0), (-0.9, v1)), ((0.93, v0), (0.93, v1)), ((-0.9, v0), (0.93, v0)), ((-0.9, v1), (0.93, v1))):
            mb.face(_poly_uv(_strip(a, bb, 0.07), z3 + 0.002), line)
        # 次打者の円(写真では緑)
        mb.face([W(-6.0 + 0.8 * math.cos(2 * math.pi * i / 24), sgn * 13.0 + 0.8 * math.sin(2 * math.pi * i / 24), z1)
                 for i in range(24)], M.get("jingu_turf_dark"))
        # ブルペン(外野側のファウルグラウンド、2 組。写真 040 の両翼の赤い四角)
        for k in (0, 1):
            d = 70.0 + k * 9.0
            u0, v_line = d * S2, sgn * d * S2
            # 線から外へ 6 m
            nx, ny = (-S2, sgn * S2)
            cu, cv = u0 + nx * 6.5, v_line + ny * 6.5
            tu, tv = S2, sgn * S2
            q = [(cu - tu * 3.0 - nx * 1.6, cv - tv * 3.0 - ny * 1.6), (cu + tu * 3.0 - nx * 1.6, cv + tv * 3.0 - ny * 1.6),
                 (cu + tu * 3.0 + nx * 1.6, cv + tv * 3.0 + ny * 1.6), (cu - tu * 3.0 + nx * 1.6, cv - tv * 3.0 + ny * 1.6)]
            if sgn < 0:
                q = list(reversed(q))
            mb.face(_poly_uv(q, z1), clay)
    # 塁(0.38 m 四方の白)と投手板
    for (bu, bv) in ((b * S2, -b * S2), (2 * b * S2, 0.0), (b * S2, b * S2)):
        mb.box(*_sq(bu, bv, 0.19), z3, z3 + 0.08, M.get("pad_white"), bottom=False)
    mb.face(_poly_uv(_strip((mc - 0.08, -0.3), (mc - 0.08, 0.3), 0.15), z3 + 0.15), M.get("pad_white"))
    hp = [(0.0, 0.0), (0.22, -0.22), (0.43, -0.22), (0.43, 0.22), (0.22, 0.22)]
    mb.face(_poly_uv([(-p[0] + 0.43, p[1]) for p in hp], z3 + 0.004), M.get("pad_white"))
    mb.build("jingu_field", c)


def _sq(u, v, h):
    x, y, _ = W(u, v)
    return (x - h, x + h, y - h, y + h)


def _strip(a, b, w):
    du, dv = b[0] - a[0], b[1] - a[1]
    L = math.hypot(du, dv) or 1.0
    nu, nv = -dv / L * w / 2, du / L * w / 2
    return [(a[0] - nu, a[1] - nv), (b[0] - nu, b[1] - nv), (b[0] + nu, b[1] + nv), (a[0] + nu, a[1] + nv)]


# ---------------------------------------------------------------- 客席
def _is_infield(theta, r):
    x, y, _ = P(theta, r)
    u, v = to_uv(x, y)
    return abs(v) > u * 0.95 - 4.0           # 線より外(ファウルの側)


def _backscreen(theta):
    """中堅の後ろの客席のない黒い面(バックスクリーン、写真 040・042)。幅は写真のスコアボードの下の黒い所からの推定。"""
    x, y, _ = P(theta, 70.0)
    u, v = to_uv(x, y)
    return u > 90 and abs(v) < 0.075 * u


def _cross_aisle(R):
    """内野の段の傾きが変わる所(前方はゆるく、後方は急。写真 040 と Wikipedia)に横通路を置く。放射ごとの d。"""
    ds = []
    for x in R:
        if not x or not _is_infield(x["theta"], x["ri"] + 10) or x["depth"] < 24:
            ds.append(None)
            continue
        zf = x["zf"]
        brk = None
        d = 8.0
        while d < x["depth"] - 6:
            if (zf(d + 3) - zf(d - 3)) / 6.0 > 0.42:
                brk = d - 1.5
                break
            d += 0.5
        ds.append(brk)
    # ならす(中央値)
    out = []
    n = len(ds)
    for i in range(n):
        s = sorted(v for v in (ds[(i + k) % n] for k in range(-10, 11)) if v is not None)
        out.append(s[len(s) // 2] if s and ds[i] is not None else None)
    return out


def _rows_for(x, kb):
    """放射 1 本の段: [(d0, d1, z, kind)]。段は全周で同じ格子 d = 1.0 + k × PITCH に置き、隣の放射と列がずれないようにする。
    横通路は格子の 2 つ分(kb と kb + 1、1.7 m)で平ら。"""
    rows = []
    top = x["depth"] - 0.7
    zf = x["zf"]
    k = 0
    while 1.0 + (k + 1) * PITCH <= top:
        d0 = 1.0 + k * PITCH
        if kb is not None and k in (kb, kb + 1):
            rows.append((d0, d0 + PITCH, zf(1.0 + kb * PITCH + 0.4), "aisle"))
        else:
            rows.append((d0, d0 + PITCH, zf(d0 + PITCH), "row"))
        k += 1
    return rows


def _aisle_cells(brks):
    """横通路の位置を、ひと続きの内野(一塁側・三塁側)ごとに 1 つの格子の番号にそろえる(中央値)。"""
    n = len(brks)
    out = [None] * n
    seen = [False] * n
    for i in range(n):
        if brks[i] is None or seen[i]:
            continue
        j0 = i
        while brks[(j0 - 1) % n] is not None and (j0 - 1) % n != i:
            j0 = (j0 - 1) % n
        run = []
        j = j0
        while brks[j] is not None and not seen[j]:
            seen[j] = True
            run.append(j)
            j = (j + 1) % n
        vals = sorted(brks[j] for j in run)
        kb = int(round((vals[len(vals) // 2] - 1.0) / PITCH))
        for j in run:
            out[j] = kb
    return out


def _aisle_thetas(R):
    """縦通路の向き(内側の縁の長さで AISLE_EVERY ごと)。かたまりの切れ目でも 1 本。"""
    out = []
    acc = 0.0
    prev = None
    for x in R:
        if not x:
            prev = None
            acc = AISLE_EVERY * 0.5
            continue
        if prev is not None:
            acc += math.radians(x["theta"] - prev["theta"]) * x["ri"]
        if acc >= AISLE_EVERY:
            out.append(x["theta"])
            acc = 0.0
        prev = x
    return out


def stands(c):
    R = rays(0.5)
    brks = _cross_aisle(R)
    conc = M.get("concrete")
    conc_l = M.get("concrete_light")
    wall_mat = M.get("jingu_terracotta")
    pad = M.get("jingu_fence_blue")
    mb = MB()
    seats, rots, kinds = [], [], []
    aisles = _aisle_thetas(R)
    yellow = M.get("vom_yellow")
    black = M.get("jingu_backscreen")
    n = len(R)
    kbs = _aisle_cells(brks)
    rowsets = [(_rows_for(x, kbs[i]) if x else None) for i, x in enumerate(R)]
    for i in range(n):
        a, b = R[i], R[(i + 1) % n]
        ra, rb = rowsets[i], rowsets[(i + 1) % n]
        if not a or not b or abs(b["theta"] - a["theta"]) > 1.01 and abs(b["theta"] - a["theta"]) < 359:
            continue
        ta, tb = a["theta"], b["theta"] if b["theta"] > a["theta"] else b["theta"] + 360.0
        m = min(len(ra), len(rb))
        # 前の壁(グラウンドから最前列まで)
        z0a, z0b = ra[0][2] if ra else 1.0, rb[0][2] if rb else 1.0
        fa, fb = a["ri"], b["ri"]
        if not _in_dug(to_uv(*P((ta + tb) / 2, (fa + fb) / 2 + 1.0)[:2])):      # ベンチの前は壁を作らない
            mb.face((P(ta, fa, 0.0), P(tb, fb, 0.0), P(tb, fb, z0b + 0.9), P(ta, fa, z0a + 0.9)), pad)
            mb.face((P(ta, fa, z0a + 0.9), P(tb, fb, z0b + 0.9), P(tb, fb + 0.3, z0b + 0.9), P(ta, fa + 0.3, z0a + 0.9)), conc)
            # 最前の通路
            mb.face((P(ta, fa + 0.3, z0a - 0.4), P(tb, fb + 0.3, z0b - 0.4), P(tb, fb + 1.0, z0b - 0.4), P(ta, fa + 1.0, z0a - 0.4)), conc)
        prev_z = (z0a - 0.4, z0b - 0.4)
        for k in range(m):
            (d0a, d1a, za, ka), (d0b, d1b, zb, kb) = ra[k], rb[k]
            r0a, r1a, r0b, r1b = a["ri"] + d0a, a["ri"] + d1a, b["ri"] + d0b, b["ri"] + d1b
            # 蹴上げ
            bs = _backscreen(ta) and _backscreen(tb)
            if bs:
                if k == 0:
                    # バックスクリーンの黒い面は z BS_TOP まで(写真 040・042 でスコアボードの下の広告が見える)。その先は黒い平らな面
                    def cut(rr, zz, x):
                        dd = [d for d in (0.25 * q for q in range(400)) if d < x["depth"] and x["zf"](d) <= BS_TOP]
                        return (x["ri"] + (dd[-1] if dd else 0.0), min(zz, BS_TOP))
                    rta, zta = cut(None, ra[m - 1][2], a)
                    rtb, ztb = cut(None, rb[m - 1][2], b)
                    mb.face((P(ta, r0a, za), P(tb, r0b, zb), P(tb, rtb, ztb), P(ta, rta, zta)), black)
                    mb.face((P(ta, rta, zta), P(tb, rtb, ztb), P(tb, b["ro"], ztb), P(ta, a["ro"], zta)), black)
                prev_z = (za, zb) if k == 0 else prev_z
                continue
            # ベンチ(写真 040)の箱の中に入る段は作らない(箱が前の段をおおう。前の縁は動かさないので隣と列がずれない)
            if _in_dug(to_uv(*P((ta + tb) / 2, (r0a + r1a + r0b + r1b) / 4)[:2])):
                prev_z = (za, zb)
                continue
            mb.face((P(ta, r0a, prev_z[0]), P(tb, r0b, prev_z[1]), P(tb, r0b, zb), P(ta, r0a, za)), black if bs else conc)
            mb.face((P(ta, r0a, za), P(tb, r0b, zb), P(tb, r1b, zb), P(ta, r1a, za)),
                    black if bs else (conc_l if ka == "aisle" else conc))
            prev_z = (za, zb)
        # 本塁の後ろの建物(下段だけ)と、隣の高い内野席の境: 内野席の横腹を、段の上端から地面まで壁で閉じる
        if a["kind"] != b["kind"]:
            sx, srow, sth = (a, ra, ta) if a["kind"] == "stand" else (b, rb, tb)
            d_st = (ra if sx is b else rb)[m - 1][1] if m else 1.0
            poly = [P(sth, sx["ri"] + d_st, 0.0)]
            d = d_st
            while d < sx["depth"] - 0.7:
                poly.append(P(sth, sx["ri"] + d, sx["zf"](d)))
                d += PITCH
            zt = sx["zf"](sx["depth"] - 0.7)
            poly += [P(sth, sx["ro"], zt), P(sth, sx["ro"], zt + 1.1), P(sth, sx["ro"], 0.0)]
            mb.face(poly, conc)
        # 上の通路と外壁の上の手すり壁(パラペット)。高さは段の数ではなく断面の上端(放射ごとに連続)から取り、段の数が
        # 隣と 1 つ違う所で上端ががたつかないようにする
        zla = ra[m - 1][2] if m else z0a
        zlb = rb[m - 1][2] if m else z0b
        za_top = max(zla, a["zf"](a["depth"] - 0.7))
        zb_top = max(zlb, b["zf"](b["depth"] - 0.7))
        if _backscreen(ta) and _backscreen(tb):
            continue                    # バックスクリーンの後ろは上の通路と手すり壁を作らない(スコアボードの下の黒い壁が受ける)
        r1a = a["ri"] + (ra[m - 1][1] if m else 1.0)
        r1b = b["ri"] + (rb[m - 1][1] if m else 1.0)
        if a["kind"] == "front" and b["kind"] == "front":
            continue
        roa, rob = a["ro"], b["ro"]
        mb.face((P(ta, r1a, zla), P(tb, r1b, zlb), P(tb, r1b, zb_top), P(ta, r1a, za_top)), conc)
        mb.face((P(ta, r1a, za_top), P(tb, r1b, zb_top), P(tb, rob - 0.25, zb_top), P(ta, roa - 0.25, za_top)), conc)
        mb.face((P(ta, roa - 0.25, za_top), P(tb, rob - 0.25, zb_top), P(tb, rob - 0.25, zb_top + 1.1), P(ta, roa - 0.25, za_top + 1.1)), wall_mat)
        mb.face((P(ta, roa - 0.25, za_top + 1.1), P(tb, rob - 0.25, zb_top + 1.1), P(tb, rob, zb_top + 1.1), P(ta, roa, za_top + 1.1)), conc_l)
    # 縦通路の段の縁の黄色い線(写真 040)と手すり
    for ath in aisles:
        x = R[int(round(ath / 0.5)) % n]
        if not x:
            continue
        rs = rowsets[int(round(ath / 0.5)) % n]
        for (d0, d1, z, k) in rs:
            if k != "row":
                continue
            r = x["ri"] + d0
            half = math.degrees((AISLE_W / 2) / r)
            mb.face((P(ath - half, r, z + 0.005), P(ath + half, r, z + 0.005), P(ath + half, r + 0.06, z + 0.005), P(ath - half, r + 0.06, z + 0.005)), yellow)
    mb.build("jingu_stands", c)
    # 座席: 段ごとに、放射を順にたどった 1 本の折れ線の上を SEAT_W ごとに置く(縦通路とバックスクリーンはよける)
    nk = max(len(r) for r in rowsets if r)
    ok = lambda i, k: (R[i] is not None and rowsets[i] is not None and k < len(rowsets[i]) and rowsets[i][k][3] == "row"
                       and not _backscreen(R[i]["theta"]))
    for k in range(nk):
        i0 = next((i for i in range(n) if not ok(i, k)), None)
        order = list(range(n)) if i0 is None else [(i0 + 1 + q) % n for q in range(n)]
        runs, cur = [], []
        for i in order:
            if ok(i, k):
                x = R[i]
                d0, d1, z, _ = rowsets[i][k]
                cur.append((x["theta"], Vector(P(x["theta"], x["ri"] + (d0 + d1) / 2 + 0.05, z))))
            elif cur:
                runs.append(cur)
                cur = []
        if cur:
            runs.append(cur)
        for run in runs:
            acc = SEAT_W / 2
            for (ta, pa), (tb, pb) in zip(run, run[1:]):
                seg = pb - pa
                L = seg.length
                if L < 1e-6 or L > 3.0:
                    acc = SEAT_W / 2
                    continue
                tdir = seg / L
                inward = Vector((-tdir.y, tdir.x, 0.0))
                if inward.dot(Vector((C[0], C[1], 0)) - pa) < 0:
                    inward = -inward
                rot = math.atan2(inward.x, -inward.y)
                if tb < ta - 180:
                    tb += 360.0
                rr = (pa - Vector((C[0], C[1], pa.z))).length
                while acc < L:
                    t = acc / L
                    th = ta + (tb - ta) * t
                    if not any(abs(((th - ath + 180) % 360) - 180) * math.pi / 180 * rr < AISLE_W / 2 + 0.2 for ath in aisles) \
                            and not _in_dug(to_uv(*(pa + seg * t)[:2])):
                        p = pa + seg * t
                        seats.append((p.x, p.y, p.z))
                        rots.append(rot)
                        kinds.append(0 if _is_infield(th % 360, rr) else 1)
                    acc += SEAT_W
                acc -= L
    _instance_seats(c, seats, rots, kinds)
    print("[jingu] 座席 %d 席(内野 %d、外野 %d)" % (len(seats), kinds.count(0), kinds.count(1)))
    return R


def _seat_proto(name, mat):
    from .seats import _seat_mesh
    return _seat_mesh(name, mat)


def _instancer(name, pts, rots, proto_me, c):
    """点ごとに Z の回転を持たせて 1 脚の形を並べる(ジオメトリノード)。"""
    import bpy
    me = bpy.data.meshes.new(name + "_pts")
    me.from_pydata(pts, [], [])
    at = me.attributes.new("rot", "FLOAT", "POINT")
    at.data.foreach_set("value", rots)
    ob = bpy.data.objects.new(name, me)
    c.objects.link(ob)
    proto = bpy.data.objects.new(name + "_proto", proto_me)
    pc = coll("seat_proto")
    pc.objects.link(proto)
    ng = bpy.data.node_groups.new(name + "_gn", "GeometryNodeTree")
    ng.interface.new_socket("Geometry", in_out="INPUT", socket_type="NodeSocketGeometry")
    ng.interface.new_socket("Geometry", in_out="OUTPUT", socket_type="NodeSocketGeometry")
    gi = ng.nodes.new("NodeGroupInput")
    go = ng.nodes.new("NodeGroupOutput")
    inst = ng.nodes.new("GeometryNodeInstanceOnPoints")
    oi = ng.nodes.new("GeometryNodeObjectInfo")
    oi.inputs["Object"].default_value = proto
    na = ng.nodes.new("GeometryNodeInputNamedAttribute")
    na.data_type = "FLOAT"
    na.inputs["Name"].default_value = "rot"
    cx = ng.nodes.new("ShaderNodeCombineXYZ")
    ng.links.new(gi.outputs[0], inst.inputs["Points"])
    ng.links.new(oi.outputs["Geometry"], inst.inputs["Instance"])
    ng.links.new(na.outputs["Attribute"], cx.inputs["Z"])
    ng.links.new(cx.outputs[0], inst.inputs["Rotation"])
    ng.links.new(inst.outputs["Instances"], go.inputs[0])
    mod = ob.modifiers.new("seats", "NODES")
    mod.node_group = ng
    return ob


def _instance_seats(c, pts, rots, kinds, tag="jingu_seats"):
    for kind, mname in ((0, "jingu_seat_in"), (1, "jingu_seat_out")):
        sel = [i for i, k in enumerate(kinds) if k == kind]
        if not sel:
            continue
        me = _seat_proto("proto_%s_%s" % (tag, mname), M.get(mname))
        _instancer("%s_%d" % (tag, kind), [pts[i] for i in sel], [rots[i] for i in sel], me, c)


# ---------------------------------------------------------------- 外野フェンスとポール
def fence(c, R):
    """外野フェンス: 青いラバー 1.8 m の上に金網 1.5 m(Wikipedia)。架空の広告の白い文字(写真 040)。黄色いポール。"""
    pad = M.get("jingu_fence_blue")
    mesh = M.get("fence_mesh")
    white = M.get("white_paint")
    mb = MB()
    pts = []
    for x in R:
        if not x or x["kind"] == "front":
            pts.append(None)
            continue
        xx, yy, _ = P(x["theta"], x["ri"])
        u, v = to_uv(xx, yy)
        if abs(v) <= u + 0.5:          # フェアの側(両翼のポールの間)
            pts.append((x["theta"], x["ri"] - 0.35))
        else:
            pts.append(None)
    seg = [p for p in pts if p]
    seg.sort(key=lambda p: to_uv(*P(p[0], p[1])[:2])[1])
    for p, q in zip(seg, seg[1:]):
        a, b = P(p[0], p[1]), P(q[0], q[1])
        if math.dist(a[:2], b[:2]) > 3.0:
            continue
        mb.face((a, b, (b[0], b[1], 1.8), (a[0], a[1], 1.8)), pad)
        mb.face((a, b, (b[0], b[1], 1.8), (a[0], a[1], 1.8))[::-1], pad)
        mb.face(((a[0], a[1], 1.8), (b[0], b[1], 1.8), (b[0], b[1], 3.3), (a[0], a[1], 3.3)), mesh)
    # 金網の柱 3 m ごと
    acc = 0.0
    for p, q in zip(seg, seg[1:]):
        a, b = P(p[0], p[1]), P(q[0], q[1])
        acc += math.dist(a[:2], b[:2])
        if acc > 3.0:
            mb.cyl((a[0], a[1], 1.8), (a[0], a[1], 3.35), 0.03, M.get("grey_steel"), n=6)
            acc = 0.0
    mb.build("jingu_fence", c)
    # 広告の文字(フェンスの面に、12 m ごと)
    acc = 6.0
    k = 0
    for p, q in zip(seg, seg[1:]):
        a, b = Vector(P(p[0], p[1])), Vector(P(q[0], q[1]))
        acc += (b - a).length
        if acc >= 12.0 and (b - a).length < 3:
            acc = 0.0
            t = (b - a).normalized()
            nrm = Vector((-t.y, t.x, 0))
            if nrm.dot(Vector((HOME[0], HOME[1], 0)) - a) < 0:
                nrm = -nrm
            text_obj("jingu_ad_%02d" % k, FENCE_ADS[k % len(FENCE_ADS)], 0.55, white, c, a + nrm * 0.02 + Vector((0, 0, 0.95)),
                     nrm, jp=not FENCE_ADS[k % len(FENCE_ADS)].isascii(), max_width=8.5)
            k += 1
    # ポール(両翼 97.5 m、黄色。高さは写真の見た目で外野席の上へ 8 m ほど)
    pm = MB()
    for sgn in (-1, 1):
        x, y, _ = W(97.5 * S2 + 0.6, sgn * (97.5 * S2 + 0.6))
        pm.cyl((x, y, 0), (x, y, 19.0), 0.22, M.get("jingu_pole_yellow"), n=10)
        # 内側の網(ポールの脇の細い板)
        ux, uy = HOME[0] - x, HOME[1] - y
        L = math.hypot(ux, uy)
        ex, ey = -uy / L * sgn, ux / L * sgn
        pm.face(((x, y, 3.3), (x + ex * 0.9, y + ey * 0.9, 3.3), (x + ex * 0.9, y + ey * 0.9, 18.0), (x, y, 18.0)), M.get("jingu_pole_yellow"))
    pm.build("jingu_poles", c)


# ---------------------------------------------------------------- 外壁のアーチ
# ベンチ(写真 040 の屋根の前の縁 z 1.4 の 2 点を地面へ投げ戻した位置): グラウンド側の縁 A→B、外へ DUG_W(u, v は本塁の座標。三塁側 v > 0)
DUG_A, DUG_B, DUG_W = (-2.4, 26.0), (-20.5, 14.4), 3.0


def dugout_poly(sgn, extra=0.0):
    A = (DUG_A[0], sgn * DUG_A[1])
    B = (DUG_B[0], sgn * DUG_B[1])
    du, dv = A[0] - B[0], A[1] - B[1]
    Ln = math.hypot(du, dv)
    ou, ov = -dv / Ln * sgn, du / Ln * sgn
    w = DUG_W + extra
    return [A, B, (B[0] + ou * w, B[1] + ov * w), (A[0] + ou * w, A[1] + ov * w)]


def _inside(pt, poly):
    x, y = pt
    c = False
    for (x0, y0), (x1, y1) in zip(poly, poly[1:] + poly[:1]):
        if (y0 > y) != (y1 > y) and x < x0 + (x1 - x0) * (y - y0) / (y1 - y0):
            c = not c
    return c


_DUG_POLYS = None


def _in_dug(uv):
    global _DUG_POLYS
    if _DUG_POLYS is None:
        _DUG_POLYS = [dugout_poly(sg, 0.3) for sg in (-1, 1)]
    return any(_inside(uv, pg) for pg in _DUG_POLYS)


CF_HALF = 19.6   # 外野中央の入口の棟の半幅(PLATEAU の両脇の棟 v ±19 m)。この区間は外壁と外野の網を作らない


def _in_cf(x):
    mu, mv = to_uv(*P(x["theta"], x["ro"])[:2])
    return mu > 120.0 and abs(mv) < CF_HALF


def outer_wall(c, R):
    """外壁: 赤茶の塗り壁に、1 階の高さのアーチが並ぶ(写真 068・060・063)。アーチの奥に格子の窓。正面の建物の所は除く。"""
    wall = M.get("jingu_terracotta")
    inner = M.get("jingu_terracotta_dark")
    grille = M.get("dark_steel")
    ledge = M.get("concrete_light")
    # 外周の点列(θ の順)。正面と切れ目で分ける
    runs, cur = [], []
    for x in R:
        if not x or x["kind"] == "front" or _in_cf(x):
            if cur:
                runs.append(cur)
            cur = []
            continue
        ztop = x["zf"](x["depth"] - 1.2) + 1.1
        cur.append((Vector(P(x["theta"], x["ro"])), ztop))
    if cur:
        runs.append(cur)
    if len(runs) > 1 and R[0] and R[-1] and R[0]["kind"] != "front" and R[-1]["kind"] != "front":
        runs[0] = runs[-1] + runs[0]
        runs.pop()
    mb = MB()
    BAY = 5.6
    for run in runs:
        # 弧の長さで BAY ごとに区切る
        pts = [run[0]]
        acc = 0.0
        for (p, z), (q, zq) in zip(run, run[1:]):
            acc += (q - p).length
            if acc >= BAY:
                pts.append((q, zq))
                acc = 0.0
        for (p0, z0), (p1, z1) in zip(pts, pts[1:]):
            L = (p1 - p0).length
            if L < 1.0:
                continue
            ex = (p1 - p0) / L
            ny = Vector((ex.y, -ex.x, 0.0))
            if ny.dot(p0 - Vector((C[0], C[1], 0))) < 0:
                ny = -ny
            xf = Matrix.Identity(4)
            for i, col in enumerate((ex, ny, Vector((0, 0, 1)))):
                xf[0][i], xf[1][i], xf[2][i] = col
            xf = Matrix.Translation(p0) @ xf
            b = MB(xf)
            mu, mv = to_uv((p0.x + p1.x) / 2, (p0.y + p1.y) / 2)
            inf = abs(mv) > mu * 0.95 - 4.0
            # 内野は 2 層分の高いアーチと中ほどの灰色の床の帯(写真 312)、外野は 1 層のアーチと奥の格子の窓(写真 068)
            AW, ZS = (3.6, 7.6) if inf else (3.9, 3.0)
            xa, xb = (L - AW) / 2, (L + AW) / 2
            za = ZS + AW / 2
            # 壁の面(アーチの穴あき)。外向き = 局所 +Y
            arc = [((xa + xb) / 2 - (AW / 2) * math.cos(math.pi * i / 12), 0.0, ZS + (AW / 2) * math.sin(math.pi * i / 12)) for i in range(13)]
            ztl, ztr = z0, z1
            outline = [(0, 0, 0), (xa, 0, 0)] + [(xa, 0, ZS)] + arc[1:-1] + [(xb, 0, ZS), (xb, 0, 0), (L, 0, 0), (L, 0, ztr), (0, 0, ztl)]
            b.face(list(reversed(outline)), wall)
            # アーチの奥(0.9 m 内)と側面・天井
            dep = -2.2 if inf else -0.9
            b.face(((xa, dep, 0), (xb, dep, 0), (xb, dep, za), (xa, dep, za)), inner)
            b.face(((xa, 0, 0), (xa, dep, 0), (xa, dep, ZS), (xa, 0, ZS)), wall)
            b.face(((xb, dep, 0), (xb, 0, 0), (xb, 0, ZS), (xb, dep, ZS)), wall)
            for i in range(12):
                p, q = arc[i], arc[i + 1]
                b.face(((p[0], 0, p[2]), (p[0], dep, p[2]), (q[0], dep, q[2]), (q[0], 0, q[2])), wall)
            if inf:
                # 中ほどの床の帯(灰色のコンクリート、少し外へ出る)と奥の通路の天井
                b.box(xa, xb, dep, 0.15, 3.9, 4.5, ledge)
                b.box(xa + 0.3, xb - 0.3, dep + 0.02, dep + 0.08, 5.2, 6.6, grille)
            else:
                # 奥の格子の窓(写真 068: 腰壁の上に縦格子)
                b.box(xa + 0.4, xb - 0.4, dep + 0.02, dep + 0.08, 1.2, 2.7, grille)
                b.box(xa + 0.2, xb - 0.2, dep + 0.02, dep + 0.25, 1.05, 1.15, ledge)
            # 上の縁の笠木と、アーチの上の細い帯
            b.box(-0.02, L + 0.02, -0.1, 0.18, ztl - 0.15, ztl + 0.05, ledge)
            mb.v.extend(b.v)
            base = len(mb.v) - len(b.v)
            for f, fm in zip(b.f, b.fm):
                mb.f.append(tuple(i + base for i in f))
                mb.fm.append(mb._mi(b.mats[fm]))
    mb.build("jingu_outer_wall", c)


# ---------------------------------------------------------------- 本塁の後ろの建物(正面)
XF_UV = Matrix.Translation((HOME[0], HOME[1], 0.0)) @ Matrix.Rotation(-math.pi / 4, 4, "Z")   # 局所 x = u、y = v

ROOF_Z = 21.5          # 2 階席の屋根の高さ(PLATEAU。写真 064 のテフロン膜の屋根)
FACADE_TOP = 18.6      # 正面の外壁の灰色の帯の上端(写真 064 の比から。屋根の下の V 字のトラスが見える高さ)


def front_building(c, R):
    """正面の 2 階席と屋根、れんがと灰色の格子の外壁(写真 064・063・041)。

    PLATEAU では本塁の後ろの下段(高さ 2〜7 m)の外に、屋根の高さ 21.5 m の帯(幅 58 m、奥行 15 m)がある。
    その下に 2 階席があり(1962 年の増築、Wikipedia)、外は 4 層の外壁。2 階席の段の高さは推定。
    """
    F = [x for x in R if x and x["kind"] == "front"]
    if not F:
        return
    F.sort(key=lambda x: x["theta"])
    grey = M.get("jingu_facade_grey")
    brick = M.get("jingu_facade_brick")
    glass = M.get("glass_dark")
    conc = M.get("concrete")
    memb = M.get("roof_membrane")
    steel = M.get("white_steel")
    mb = MB()
    seats, rots = [], []
    for a, b in zip(F, F[1:]):
        ta, tb = a["theta"], b["theta"]
        if tb - ta > 1.01:
            continue
        rca, rcb = a["rcut"], b["rcut"]
        roa, rob = a["ro"], b["ro"]
        zla, zlb = a["zf"](a["depth"]), b["zf"](b["depth"])
        # 2 階席の前の壁(下段のいちばん後ろから手すりまで)と、その下の放送席の暗いガラス
        z_up0 = 8.2
        mb.face((P(ta, rca, zla), P(tb, rcb, zlb), P(tb, rcb, z_up0 + 1.0), P(ta, rca, z_up0 + 1.0)), grey)
        mb.face((P(ta, rca - 0.02, zla + 0.6), P(tb, rcb - 0.02, zlb + 0.6), P(tb, rcb - 0.02, z_up0 - 0.4), P(ta, rca - 0.02, z_up0 - 0.4)), glass)
        # 2 階席の段: r = rcut+0.6 から外壁の 2 m 手前まで、高さ 8.2 → 16.8 m(推定)
        r0a, r0b = rca + 0.6, rcb + 0.6
        r1a, r1b = roa - 2.0, rob - 2.0
        n = max(1, int(min(r1a - r0a, r1b - r0b) / PITCH))
        prev = (z_up0, z_up0)
        for k in range(n):
            fa, fb = r0a + (r1a - r0a) * k / n, r0b + (r1b - r0b) * k / n
            ga, gb = r0a + (r1a - r0a) * (k + 1) / n, r0b + (r1b - r0b) * (k + 1) / n
            z = z_up0 + (16.8 - z_up0) * (k + 1) / n
            mb.face((P(ta, fa, prev[0]), P(tb, fb, prev[1]), P(tb, fb, z), P(ta, fa, z)), conc)
            mb.face((P(ta, fa, z), P(tb, fb, z), P(tb, gb, z), P(ta, ga, z)), conc)
            prev = (z, z)
            # 座席
            rm = (fa + ga) / 2
            pa, pb = Vector(P(ta, rm, z)), Vector(P(tb, (fb + gb) / 2, z))
            seg = pb - pa
            L = seg.length
            t = seg / L
            inward = Vector((-t.y, t.x, 0.0))
            if inward.dot(Vector((C[0], C[1], 0)) - pa) < 0:
                inward = -inward
            rot = math.atan2(inward.x, -inward.y)
            s0 = math.radians(ta) * rm
            sj = math.ceil(s0 / SEAT_W) * SEAT_W
            while sj < s0 + L:
                q = pa + seg * ((sj - s0) / L)
                seats.append((q.x, q.y, q.z))
                rots.append(rot)
                sj += SEAT_W
        # 2 階席の後ろの通路と外壁の内側
        mb.face((P(ta, r1a, 16.8), P(tb, r1b, 16.8), P(tb, roa - 0.3, 16.8), P(ta, roa - 0.3, 16.8)), conc)
        mb.face((P(ta, roa - 0.3, 16.8), P(tb, rob - 0.3, 16.8), P(tb, rob - 0.3, FACADE_TOP), P(ta, roa - 0.3, FACADE_TOP)), grey)
        # 屋根: 下段の後ろの 4 m 手前(グラウンド側)から外壁の 2.5 m 外まで。上面は白い膜、下面は白い鋼
        ra0, rb0 = rca - 4.0, rcb - 4.0
        ra1, rb1 = roa + 2.5, rob + 2.5
        mb.face((P(ta, ra0, ROOF_Z), P(tb, rb0, ROOF_Z), P(tb, rb1, ROOF_Z - 0.6), P(ta, ra1, ROOF_Z - 0.6)), memb)
        mb.face((P(ta, ra1, ROOF_Z - 1.0), P(tb, rb1, ROOF_Z - 1.0), P(tb, rb0, ROOF_Z - 0.4), P(ta, ra0, ROOF_Z - 0.4)), M.get("roof_under"))
        mb.face((P(ta, ra0, ROOF_Z - 0.4), P(tb, rb0, ROOF_Z - 0.4), P(tb, rb0, ROOF_Z), P(ta, ra0, ROOF_Z)), steel)
        mb.face((P(tb, rb1, ROOF_Z - 1.0), P(ta, ra1, ROOF_Z - 1.0), P(ta, ra1, ROOF_Z - 0.6), P(tb, rb1, ROOF_Z - 0.6)), steel)
    # 屋根の下の骨: 放射の梁 4 m ごと、梁の間に V 字の斜材(写真 064・063)
    acc = 0.0
    beams = []
    for a, b in zip(F, F[1:]):
        acc += math.radians(b["theta"] - a["theta"]) * a["ro"]
        if acc >= 4.2 or a is F[0]:
            beams.append(a)
            acc = 0.0
    beams.append(F[-1])
    for i, x in enumerate(beams):
        th = x["theta"]
        r0, r1 = x["rcut"] - 4.0, x["ro"] + 2.5
        mb.bar(P(th, r0, ROOF_Z - 0.6), P(th, r1, ROOF_Z - 1.2), 0.25, 0.5, steel)
        # 下弦材(外壁の上から前の柱の上まで)
        mb.bar(P(th, x["ro"] - 0.4, FACADE_TOP + 0.1), P(th, x["rcut"] + 0.6, ROOF_Z - 2.6), 0.18, 0.18, steel)
        if i + 1 < len(beams):
            y = beams[i + 1]
            tm = (th + y["theta"]) / 2
            for (ra, rb) in ((x["ro"] + 2.4, x["ro"] - 1.0), (x["ro"] - 1.0, (x["ro"] + x["rcut"]) / 2)):
                mb.bar(P(th, ra, ROOF_Z - 1.15), P(tm, rb, FACADE_TOP + 0.6), 0.14, 0.14, steel)
                mb.bar(P(y["theta"], ra, ROOF_Z - 1.15), P(tm, rb, FACADE_TOP + 0.6), 0.14, 0.14, steel)
        # 前の柱(2 階席の前、写真 041 の細い柱)は 2 本おき
        if i % 2 == 0 and abs(th - F[len(F) // 2]["theta"]) > 3.0:
            mb.cyl(P(th, x["rcut"] + 0.8, 9.2), P(th, x["rcut"] + 0.8, ROOF_Z - 0.6), 0.22, steel, n=10)
    # 両端の壁
    for x, sgn in ((F[0], -1), (F[-1], 1)):
        th = x["theta"]
        pts = [P(th, x["rcut"], x["zf"](x["depth"])), P(th, x["ro"], 0.0)]
        mb.face((P(th, x["rcut"], 0.0), P(th, x["ro"], 0.0), P(th, x["ro"], FACADE_TOP), P(th, x["rcut"], 9.2))[::sgn], grey)
    mb.build("jingu_front", c)
    _instance_seats(c, seats, rots, [0] * len(seats), tag="jingu_seats_up")
    print("[jingu] 2 階席 %d 席" % len(seats))
    _facade(c, F)


SLAB_OUT, SLAB_Z0, SLAB_Z1 = 1.9, 3.9, 4.9   # 正面 1 階の上のひさしの帯(写真 064 の比からの推定)


def _facade(c, F):
    """正面の外壁(写真 064): 灰色の柱と床の帯の格子に、れんがの板と横長の窓。1 階に TICKETS、上に施設名の看板。"""
    grey = M.get("jingu_facade_grey")
    brick = M.get("jingu_facade_brick")
    glass = M.get("glass")
    frame = M.get("aluminium")
    mb = MB()
    BAYW = 5.4
    # 外壁の点列を弧の長さで柱の間隔ごとに区切る
    pts = [F[0]]
    acc = 0.0
    for a, b in zip(F, F[1:]):
        acc += math.radians(b["theta"] - a["theta"]) * a["ro"]
        if acc >= BAYW:
            pts.append(b)
            acc = 0.0
    if pts[-1] is not F[-1]:
        pts.append(F[-1])
    floors = [(0.0, 4.6), (4.6, 8.2), (8.2, 11.8), (11.8, 15.4)]
    nb = len(pts) - 1
    chord = [Vector(P(a["theta"], a["ro"])) for a in pts]
    for i, (a, b) in enumerate(zip(pts, pts[1:])):
        pa, pb = Vector(P(a["theta"], a["ro"])), Vector(P(b["theta"], b["ro"]))
        L = (pb - pa).length
        ex = (pb - pa) / L
        ny = Vector((ex.y, -ex.x, 0))
        if ny.dot(pa - Vector((C[0], C[1], 0))) < 0:
            ny = -ny
        xf = Matrix.Identity(4)
        for k, col in enumerate((ex, ny, Vector((0, 0, 1)))):
            xf[0][k], xf[1][k], xf[2][k] = col
        b_ = MB(Matrix.Translation(pa) @ xf)
        # 柱(外へ 0.35 m 出る)
        for x0 in (0.0, L - 0.7) if i == nb - 1 else (0.0,):
            b_.box(x0, x0 + 0.7, 0.0, 0.35, 0.0, FACADE_TOP - 2.6, grey)
        # 1 階: 灰色の壁と、その上で外へ 1.9 m 張り出す灰色のひさしの帯(写真 064。TICKETS はこの帯の前の面)
        # ひさしの下は奥まったれんがの壁で、柱の間ごとに 1 つおきに暗い入口(写真 064)
        b_.face(((0, 0, SLAB_Z0), (L, 0, SLAB_Z0), (L, 0, 4.6), (0, 0, 4.6))[::-1], grey)
        b_.face(((0.7, -0.4, 0), (L, -0.4, 0), (L, -0.4, SLAB_Z0), (0.7, -0.4, SLAB_Z0))[::-1], brick)
        b_.face(((0.7, 0, SLAB_Z0), (L, 0, SLAB_Z0), (L, -0.4, SLAB_Z0), (0.7, -0.4, SLAB_Z0)), grey)
        if i % 2 == 1:
            dw = min(2.6, L - 1.6)
            d0 = 0.7 + (L - 0.7 - dw) / 2
            b_.face(((d0, -0.38, 0), (d0 + dw, -0.38, 0), (d0 + dw, -0.38, 2.7), (d0, -0.38, 2.7))[::-1], M.get("concourse_dark"))
        b_.box(0.0, 0.7, -0.4, 0.0, 0.0, SLAB_Z0, grey)
        b_.box(-0.02, L + 0.02, 0.0, SLAB_OUT, SLAB_Z0, SLAB_Z1, grey)
        # 2〜4 階: 床の帯 0.7 m、その上にれんがの腰壁と窓。窓の有無は柱の間ごとに交互(写真 064 の並び)
        for (z0, z1) in floors[1:]:
            b_.box(0, L, 0.0, 0.2, z0, z0 + 0.7, grey)
            win = (i + int(z0)) % 3 != 0
            if i in (0, 1):
                # 左端の 2 本の柱の間(写真 064 の左のれんがの塔)は窓のかわりに横の羽根板(ガラリ)
                b_.face(((0.7, 0, z0 + 0.7), (L, 0, z0 + 0.7), (L, 0, z1), (0.7, 0, z1))[::-1], brick)
                zz = z0 + 1.0
                while zz < z1 - 0.3:
                    b_.box(0.8, L - 0.1, -0.02, 0.12, zz, zz + 0.12, M.get("jingu_terracotta_dark"))
                    zz += 0.32
                continue
            zw0, zw1 = z0 + 1.3, z1 - 0.25
            b_.face(((0.7, 0, z0 + 0.7), (L, 0, z0 + 0.7), (L, 0, zw0), (0.7, 0, zw0))[::-1], brick)
            if win:
                b_.face(((0.7, -0.15, zw0), (L, -0.15, zw0), (L, -0.15, zw1), (0.7, -0.15, zw1))[::-1], glass)
                for xm in [0.7 + (L - 0.7) * q / 4 for q in range(1, 4)]:
                    b_.box(xm - 0.04, xm + 0.04, -0.15, -0.05, zw0, zw1, frame)
                b_.box(0.7, L, -0.15, -0.05, (zw0 + zw1) / 2 - 0.03, (zw0 + zw1) / 2 + 0.03, frame)
                b_.face(((0.7, 0, zw1), (L, 0, zw1), (L, 0, z1), (0.7, 0, z1))[::-1], brick)
                # 窓の脇の見込み
                b_.face(((0.7, 0, zw0), (L, 0, zw0), (L, -0.15, zw0), (0.7, -0.15, zw0)), grey)
            else:
                b_.face(((0.7, 0, zw0), (L, 0, zw0), (L, 0, z1), (0.7, 0, z1))[::-1], brick)
        # いちばん上の灰色の帯(曲面の手すり壁)
        b_.box(-0.05, L + 0.05, 0.0, 0.5, 15.4, FACADE_TOP, grey)
        mb.v.extend(b_.v)
        base = len(mb.v) - len(b_.v)
        for f, fm in zip(b_.f, b_.fm):
            mb.f.append(tuple(k + base for k in f))
            mb.fm.append(mb._mi(b_.mats[fm]))
    mb.build("jingu_facade", c)
    # 施設名の看板と TICKETS(中央の放射の向き)
    mid = F[len(F) // 2]
    th = mid["theta"]
    p = Vector(P(th, mid["ro"] + 0.6, 0.0))
    nrm = (p - Vector((C[0], C[1], 0))).normalized()
    nrm.z = 0
    sm = MB()
    q = p + Vector((0, 0, 12.3))
    side = Vector((-nrm.y, nrm.x, 0))
    # 看板は高さ 3.2 m(写真 064 で窓の段の 1.5 倍ほど)
    sm.face([q - side * 8.5 + Vector((0, 0, -1.6)), q + side * 8.5 + Vector((0, 0, -1.6)),
             q + side * 8.5 + Vector((0, 0, 1.6)), q - side * 8.5 + Vector((0, 0, 1.6))][::(1 if side.cross(nrm).z > 0 else -1)],
            M.get("jingu_signboard"))
    sm.build("jingu_signboard", c)
    text_obj("jingu_name", "明治神宮野球場", 1.5, M.get("text_white"), c, q + nrm * 0.05, nrm, jp=True, max_width=15.5)
    # TICKETS: 紺の太い文字を、ひさしの帯の前の面に(写真 064)
    # 壁の面は柱の点を結ぶ折れ線なので、中央の放射の線と折れ線の交点を壁の位置にする(弧の上だと 0.2 m 浮く)
    pw = Vector(P(th, mid["ro"], 0.0))
    fl = 1 if side.cross(nrm).z > 0 else -1
    cc = Vector((C[0], C[1], 0.0))
    dd = (pw - cc).normalized()
    for a, b in zip(chord, chord[1:]):
        e = b - a
        den = dd.x * e.y - dd.y * e.x
        if abs(den) < 1e-9:
            continue
        t = ((a.x - cc.x) * e.y - (a.y - cc.y) * e.x) / den
        k = ((a.x - cc.x) * dd.y - (a.y - cc.y) * dd.x) / den
        if 0.0 <= k <= 1.0 and t > 0:
            pw = cc + dd * t
            # 1 階の札は壁の面に平行に貼る(放射の向きは壁の法線から 25 度ほどずれる)
            nrm = Vector((e.y, -e.x, 0.0)).normalized()
            if nrm.dot(dd) < 0:
                nrm = -nrm
            side = Vector((-nrm.y, nrm.x, 0.0))     # 上の看板と同じ向きの決め方
            break
    text_obj("jingu_tickets", "TICKETS", 0.85, M.get("jingu_navy"), c,
             pw + nrm * (SLAB_OUT + 0.01) + Vector((0, 0, (SLAB_Z0 + SLAB_Z1) / 2)) - side * 6.0, nrm, max_width=8.6)
    # 切符売り場: ひさしの下に壁と同じ面で、青い帯(白い小さな文字)と白いシャッター 3 枚
    tb = MB()
    o = pw - side * 6.0 + nrm * 0.03
    for k in range(3):
        a0 = o + side * (-4.4 + 2.95 * k)
        tb.face([a0, a0 + side * 2.85, a0 + side * 2.85 + Vector((0, 0, 2.7)), a0 + Vector((0, 0, 2.7))][::fl], M.get("shutter_white"))
    blue0 = o + nrm * 0.25
    tb.face([blue0 - side * 4.6 + Vector((0, 0, 3.0)), blue0 + side * 4.6 + Vector((0, 0, 3.0)),
             blue0 + side * 4.6 + Vector((0, 0, SLAB_Z0)), blue0 - side * 4.6 + Vector((0, 0, SLAB_Z0))][::fl], M.get("sign_blue"))
    tb.face([o - side * 4.6 + Vector((0, 0, 3.0)), o + side * 4.6 + Vector((0, 0, 3.0)),
             blue0 + side * 4.6 + Vector((0, 0, 3.0)), blue0 - side * 4.6 + Vector((0, 0, 3.0))][::-fl], M.get("sign_blue"))
    # 左の暗い入口(写真 064 の切符売り場の左)
    d0 = pw - side * 13.0 + nrm * 0.03
    tb.face([d0, d0 + side * 3.2, d0 + side * 3.2 + Vector((0, 0, 3.0)), d0 + Vector((0, 0, 3.0))][::fl], M.get("concourse_dark"))
    tb.build("jingu_ticket_box", c)
    text_obj("jingu_ticket_label", "チケットボックス", 0.28, M.get("text_white"), c,
             blue0 + nrm * 0.02 + Vector((0, 0, 3.45)), nrm, jp=True, max_width=4.0)
    # 丸い球場の札(白い縁に緑の球場図)と、両脇の青い矢印の板(ゲートの番号)。ひさしの帯の前、TICKETS の左
    gm = MB()
    g0 = pw + nrm * (SLAB_OUT + 0.06) - side * 12.6 + Vector((0, 0, SLAB_Z1 + 0.2))
    for i2 in range(24):
        a0, a1 = 2 * math.pi * i2 / 24, 2 * math.pi * (i2 + 1) / 24
        for (rad, mat, dn) in ((1.0, "sign_white", 0.0), (0.72, "jingu_turf", 0.02)):
            q0 = g0 + nrm * dn
            gm.face([q0, q0 + side * rad * math.cos(a0) + Vector((0, 0, rad * math.sin(a0))),
                     q0 + side * rad * math.cos(a1) + Vector((0, 0, rad * math.sin(a1)))][::fl], M.get(mat))
    for sg in (-1, 1):
        a = g0 - Vector((0, 0, 0.5))
        pts = [a + side * sg * 1.2, a + side * sg * 2.9, a + side * sg * 3.4 + Vector((0, 0, 0.4)),
               a + side * sg * 2.9 + Vector((0, 0, 0.8)), a + side * sg * 1.2 + Vector((0, 0, 0.8))]
        gm.face(pts[::fl * sg], M.get("sign_blue"))
    gm.build("jingu_front_gate_sign", c)


# ---------------------------------------------------------------- スコアボード
def scoreboard(c):
    """中堅のスコアボード(写真 042・040): 黒い表示部(公式 12 × 27.2 m)、両脇の縦の広告、上に時計と広告、旗ざお 3 本、
    下に広告 3 枚。前の面は本塁から 150.8 m(PLATEAU)、上端 27 m、時計の箱の上 30.8 m(PLATEAU)。広告と選手名は架空。"""
    from .util import frame_xf
    U0 = 150.8
    nrm = Vector((-U[0], -U[1], 0.0))
    base = Vector(W(U0, 0.0))
    mb = MB(XF_UV)
    dark = M.get("screen_frame")
    blk = M.get("black")
    led_bg = M.emissive("jingu_led_bg", M.srgb(10, 12, 14), 0.0, 0.0, base=M.srgb(8, 9, 10))
    # 背面の構造は cf_entrance()(外野中央の入口の棟)
    mb.box(U0, U0 + 0.4, -14.3, 14.3, 14.2, 27.0, dark)
    mb.box(U0 - 0.06, U0, -13.6, 13.6, 14.7, 26.7, led_bg)
    # 下の広告の帯と、その下の黒い壁(バックスクリーンの上)
    mb.box(U0 - 0.3, U0 + 0.4, -20.5, 20.5, 10.1, 14.1, dark)
    mb.box(U0 - 0.2, U0 + 0.4, -12.0, 12.0, 6.0, 10.1, blk)
    # 時計の箱
    mb.box(U0 + 0.1, U0 + 1.6, -7.0, 7.0, 27.2, 30.2, M.get("sign_white"))
    mb.box(U0 + 0.0, U0 + 0.1, -1.4, 1.4, 27.35, 30.05, M.emissive("jingu_clock", M.srgb(40, 140, 230), 0.4, 1.2, base=M.srgb(30, 130, 220)))
    # 旗ざお(中央は高く、左右は低い。写真 042)
    for (v, top, fm) in ((0.0, 39.0, "flag_a"), (-7.4, 35.5, "flag_d"), (7.4, 35.5, "flag_c")):
        mb.cyl((U0 + 1.0, v, 27.0), (U0 + 1.0, v, top), 0.08, M.get("white_steel"), n=6)
        mb.box(U0 + 1.0, U0 + 1.05, v, v + 2.2, top - 1.6, top - 0.1, M.get(fm))
    mb.build("jingu_scoreboard", c)
    # 下の広告 3 枚と時計の脇の広告、縦の広告(架空)
    ads = [(13.75, 13.0, "jingu_ad_red", "GAIEN SODA", "text_white"),         # 前から見て左が赤、中央が白、右が黄(写真 042)
           (0.0, 14.0, "sign_white", "ホシノ電機", "text_red"),
           (-13.75, 13.0, "jingu_ad_yellow", "外苑ビール", "text_dark")]
    am = MB(XF_UV)
    for (v, w, bg, txt, fg) in ads:
        am.box(U0 - 0.36, U0 - 0.3, v - w / 2 + 0.1, v + w / 2 - 0.1, 10.3, 13.9, M.get(bg))
    col_blue = M.emissive("jingu_ad_col", M.srgb(30, 110, 215), 0.5, 1.4, base=M.srgb(25, 100, 205))
    for v in (-11.9, 11.9):
        am.box(U0 - 0.1, U0 - 0.06, v - 1.4, v + 1.4, 15.0, 26.4, col_blue)
    # 時計: 青い四角に白い目盛り 12 本と針(写真 042)
    led_w = M.emissive("led_white", (1.0, 1.0, 0.96, 1), 1.6, 3.0, base=M.srgb(220, 220, 215))
    wht = M.emissive("jingu_clock_white", (1.0, 1.0, 1.0, 1), 0.5, 1.2, base=M.srgb(240, 240, 240))
    cz, cr, uc = 28.7, 1.15, U0 - 0.02
    for q in range(12):
        a = 2 * math.pi * q / 12
        L = 0.3 if q % 3 == 0 else 0.18
        dv, dz = -math.sin(a), math.cos(a)        # 時計回り: 前から見て右は −v
        p0, p1 = (dv * (cr - L), cz + dz * (cr - L)), (dv * cr, cz + dz * cr)
        nv, nz = dz * 0.06, -dv * 0.06
        am.face(((uc, p0[0] - nv, p0[1] - nz), (uc, p1[0] - nv, p1[1] - nz), (uc, p1[0] + nv, p1[1] + nz), (uc, p0[0] + nv, p0[1] + nz)), wht)
    for (ang, L, wd) in ((math.radians(65), 0.6, 0.09), (math.radians(330), 0.95, 0.06)):
        dv, dz = -math.sin(ang), math.cos(ang)
        nv, nz = dz * wd, -dv * wd
        am.face(((uc - 0.01, -nv, cz - nz), (uc - 0.01, dv * L - nv, cz + dz * L - nz), (uc - 0.01, dv * L + nv, cz + dz * L + nz), (uc - 0.01, nv, cz + nz)), wht)
    # B・S・O の丸(B は緑 2、S は消えた黄 2、O は赤 2。写真 042)と、両チームの印
    def disc(v0, z0, r, mat):
        n = 12
        am.face([(U0 - 0.11, v0 + r * math.cos(2 * math.pi * q / n), z0 + r * math.sin(2 * math.pi * q / n)) for q in range(n)][::-1], mat)
    g_on = M.emissive("led_green", (0.2, 1.0, 0.6, 1), 1.6, 3.0, base=M.srgb(40, 210, 140))
    r_on = M.emissive("led_red", (1.0, 0.15, 0.15, 1), 1.6, 3.0, base=M.srgb(220, 40, 40))
    y_off = M.emissive("led_off", M.srgb(40, 34, 18), 0.0, 0.0, base=M.srgb(40, 34, 18))
    for row, (zrow, mat) in enumerate(((26.2, g_on), (25.55, y_off), (24.9, r_on))):
        for q in range(2):
            disc(0.2 - q * 0.62, zrow, 0.24, mat)
    for (zz, mat) in ((23.6, M.get("jingu_ad_red")), (21.5, M.get("jingu_navy"))):
        am.box(U0 - 0.11, U0 - 0.07, 4.2, 5.6, zz - 0.5, zz + 0.5, mat)
    am.build("jingu_scoreboard_ads", c)
    for k, (v, w, bg, txt, fg) in enumerate(ads):
        text_obj("jingu_sb_ad%d" % k, txt, 2.0, M.get(fg), c, Vector(W(U0 - 0.4, v, 12.1)), nrm, jp=not txt.isascii(), max_width=w * 0.85)
    for k, (v, txt) in enumerate(((-3.6, "外苑に、森を残そう。"), (3.6, "AOBA HOUSE"))):
        text_obj("jingu_sb_top%d" % k, txt, 0.8, M.get("text_dark"), c, Vector(W(U0 + 0.05, v + (-1.8 if v < 0 else 1.8), 28.7)), nrm,
                 jp=not txt.isascii(), max_width=4.8)
    # 両脇の縦の広告: 写真では濃い青に大きな縦書き。ここは架空の「アオバ」を 1 字ずつ縦に、上に小さく AOBA
    for k, v in enumerate((-11.9, 11.9)):
        for q, ch in enumerate("アオバ"):
            text_obj("jingu_sb_col%d_%d" % (k, q), ch, 2.0, M.get("text_white"), c, Vector(W(U0 - 0.12, v, 22.6 - q * 2.75)), nrm, jp=True)
        text_obj("jingu_sb_colh%d" % k, "AOBA", 0.5, M.get("text_white"), c, Vector(W(U0 - 0.12, v, 25.5)), nrm, max_width=2.3)
    # 表示部の文字(写真 042 の並び。選手名・チームの印・数は架空)
    led_o = M.emissive("led_orange", (1.0, 0.55, 0.15, 1), 1.6, 3.0, base=M.srgb(230, 130, 40))
    T = lambda nm, txt, h, mat, v, z, **kw: text_obj("jingu_sb_" + nm, txt, h, mat, c, Vector(W(U0 - 0.1, v, z)), nrm,
                                                    jp=not txt.isascii(), **kw)
    T("inn", "一  二  三  四  五  六  七  八  九", 0.7, led_o, 0.3, 22.4, max_width=8.8)
    T("judge", "TIME  JUDGE", 0.55, led_o, 3.8, 26.2, max_width=4.6)
    T("time", "0:24", 0.55, led_o, 5.6, 25.5)
    for q, ch in enumerate("BSO"):
        T("bso%d" % q, ch, 0.5, led_o, 1.0, 26.2 - q * 0.65)
    T("av", "AV", 0.5, led_o, -3.4, 26.2)
    T("hr", "HR", 0.5, led_o, -3.4, 25.5)
    T("tm_l1", "G", 0.7, led_w, 4.9, 23.6)
    T("tm_l2", "A", 0.7, led_w, 4.9, 21.5)
    for q, (txt, z) in enumerate((("3", 23.6), ("R", 22.6), ("1", 21.5))):
        T("r%d" % q, txt, 0.75, led_o if txt == "R" else led_w, -5.2, z)
    for side, v in (("l", 5.2), ("r", -5.2)):
        T("pit_" + side, "PITCHES", 0.4, led_o, v, 16.6, max_width=2.2)
    T("pit_lv", "48", 0.55, led_w, 5.2, 15.8)
    T("pit_rv", "61", 0.55, led_w, -5.2, 15.8)
    # 打順と守備(1 番〜9 番と投手 P の 10 行、写真 042 と同じ並び)
    names_l = ["6 青山 翔", "4 霞丘 陸", "8 外苑 蓮", "3 神宮 湊", "7 信濃 樹", "5 千駄 颯", "9 権田 蒼", "2 明治 律", "D 杜 奏太", "P 絵画 陽"]
    names_r = ["8 赤坂 海", "6 原宿 晴", "4 代木 旭", "3 四谷 碧", "9 青葉 隼", "5 銀杏 航", "7 杜野 朔", "2 霞町 慧", "D 星野 拓", "P 白金 遥"]
    for k in range(10):
        z = 25.1 - k * 1.0
        T("l%d" % k, names_l[k], 0.62, led_w, 8.5, z, max_width=3.3)
        T("r%d_" % k, names_r[k], 0.62, led_w, -8.5, z, max_width=3.3)


def cf_entrance(c, R=None):
    """スコアボードの裏の「外野中央」の入口の棟(写真 070・072、2019 年)。PLATEAU: 高い所は u 150.8〜154・幅 27.6 m・27 m、
    両脇の低い棟は v ±19 m まで 13〜14 m、外の面は u 154。こげ茶の板張り、上に白い施設名、下の部分は外へ斜めに張り出し、
    斜めの鉄骨(足は黄と黒のしま)で支える。張り出しの寸法と文字の大きさは写真の比からの推定。"""
    clad = M.get("jingu_cladding")
    steel = M.get("jingu_cladding_dark")
    if R:
        info = [(to_uv(*P(x["theta"], x["ro"])[:2]), x["zf"](x["depth"] - 1.2) + 1.1) for x in R if x and _in_cf(x)]
        print("[jingu] 外野中央の区間 外周 u %.1f〜%.1f、v %.1f〜%.1f、上端 z %.1f〜%.1f" % (
            min(a[0][0] for a in info), max(a[0][0] for a in info), min(a[0][1] for a in info), max(a[0][1] for a in info),
            min(a[1] for a in info), max(a[1] for a in info)))
    mb = MB(XF_UV)
    UB, UO = 151.2, 156.0                     # 背面の塔の前(スコアボードの枠の後ろ)と外の面。PLATEAU は 154 だが、スタンドの外周が中央で 155.6 まで出るので覆う
    ZS0, ZS1, PR = 10.0, 7.0, 2.6           # 斜めの張り出し: 上端 z 10、下端 z 7(写真 072 の比で 9.8・7.1)、外へ 2.6 m(推定)
    mb.box(UB, UO, -13.8, 13.8, ZS0, 27.0, clad)
    # 屋上の手すりと塔屋
    mb.box(UB + 0.6, UO - 0.4, -6.0, 6.0, 27.0, 29.0, clad)
    for v in (-13.6, 13.6):
        mb.bar((UO - 0.1, v, 28.1), (UB + 0.2, v, 28.1), 0.05, 0.05, M.get("grey_steel"))
    mb.bar((UO - 0.1, -13.6, 28.1), (UO - 0.1, 13.6, 28.1), 0.05, 0.05, M.get("grey_steel"))
    # 両脇の低い棟
    for sg in (-1, 1):
        v0, v1 = sorted((sg * 13.8, sg * 19.0))
        mb.box(151.3, UO, v0, v1, 0.0, 13.8, clad)          # スコアボードの下の広告(u 150.5)より後ろから(写真 042 で広告の両端が見える)
    # 下の部分: 外の面 UO は z 10 まで、そこから下へ斜めに張り出して z 7 で UO + 2.6。下は鉄骨の奥の暗い入口
    mb.face(((UO, -19.0, ZS0), (UO, 19.0, ZS0), (UO + PR, 19.0, ZS1), (UO + PR, -19.0, ZS1)), clad)
    mb.face(((UO + PR, -19.0, ZS1), (UO + PR, 19.0, ZS1), (UO, 19.0, ZS1), (UO, -19.0, ZS1)), steel)
    # 張り出しの下の奥の壁は赤茶(写真 070)。中央の幅 7 m・高さ 3.6 m だけ暗い入口
    mb.box(UO - 2.5, UO, -19.0, 19.0, 0.0, ZS0, M.get("jingu_terracotta"))
    mb.box(UO - 0.3, UO + 0.02, -3.5, 3.5, 0.0, 3.6, M.get("concourse_dark"))
    # 鉄骨(写真 070 の寄り・072): 前の縁に縦の柱 6 m ごと(下 1.6 m は黄色)。柱の足から斜めの材が左右へ V の字に開いて
    # 張り出しの縁(柱の間の中ほど)を受け、隣の V と上で出会う。斜めの材の下 1.5 m は黄と黒のしま。横の梁 2 段、
    # 奥の建物へ戻る梁、ゲートの札の後ろの通路の手すり
    yel, blk = M.get("jingu_ad_yellow"), M.get("black")
    uf = UO + PR - 0.05
    for k in range(-3, 4):
        v = k * 6.0
        mb.bar((uf, v, 0.0), (uf, v, ZS1), 0.28, 0.28, steel)
        mb.box(uf - 0.16, uf + 0.16, v - 0.16, v + 0.16, 0.0, 1.6, yel)
        mb.bar((uf, v, ZS1 - 0.3), (UO + 0.2, v, 3.0), 0.18, 0.18, steel)
        for sg in (-1, 1):
            if abs(v + sg * 3.0) > 19.0:
                continue
            a = Vector((uf + 0.05, v + sg * 0.25, 0.4))
            b = Vector((uf + 0.05, v + sg * 3.0, ZS1 - 0.15))
            mb.bar(tuple(a), tuple(b), 0.2, 0.2, steel)
            L = (b - a).length
            n_st = 6                                   # しまの数(下 1.5 m を 25 cm ごとに黄と黒)
            for q in range(n_st):
                p0 = a + (b - a) * (q * 0.25 / L)
                p1 = a + (b - a) * ((q + 1) * 0.25 / L)
                mb.bar(tuple(p0 + Vector((0.01, 0, 0))), tuple(p1 + Vector((0.01, 0, 0))), 0.22, 0.22, yel if q % 2 == 0 else blk)
    for z in (3.5, 4.9):
        mb.box(uf - 0.12, uf + 0.12, -19.0, 19.0, z, z + 0.25, steel)
    # ゲートの札の後ろの通路(写真 070: 中央の 16 m に手すりの格子)
    for z in (4.35, 5.55):
        mb.bar((UO + PR - 0.8, -8.5, z), (UO + PR - 0.8, 8.5, z), 0.06, 0.06, steel)
    for q in range(22):
        v = -8.4 + q * 0.8
        mb.bar((UO + PR - 0.8, v, 4.35), (UO + PR - 0.8, v, 5.55), 0.04, 0.04, steel)
    # 板張りの横の目地(写真 072 で塔の面に 2.4 m ごと)
    for k in range(1, 8):
        z = ZS0 + 2.4 * k
        if z < 27.0:
            mb.box(UO, UO + 0.04, -13.8, 13.8, z - 0.05, z + 0.05, steel)
    mb.build("jingu_cf_entrance", c)
    nrm = Vector((U[0], U[1], 0.0))
    text_obj("jingu_cf_name", "明治神宮野球場", 2.4, M.get("text_white"), c, Vector(W(UO + 0.05, 0.0, 22.6)), nrm, jp=True, max_width=17.5)
    # 斜めの帯の文字(面の外向きは外と上、文字の上は面に沿って上)。写真 072 で「外野中央」は z 8.5、矢印の行は z 7.4
    L = math.hypot(ZS0 - ZS1, PR)
    no, nu = (ZS0 - ZS1) / L, PR / L
    n2 = Vector((U[0] * no, U[1] * no, nu))
    up2 = (-U[0] * nu, -U[1] * nu, no)
    for (v, z, txt, h) in ((0.0, 8.7, "外 野 中 央", 1.1), (-7.0, 7.65, "←── 一塁", 0.7), (7.0, 7.65, "三塁 ──→", 0.7)):
        uu = UO + (ZS0 - z) / (ZS0 - ZS1) * PR
        text_obj("jingu_cf_t%d" % int(v + 10), txt, h, M.get("text_white"), c, Vector(W(uu, v, z)) + n2 * 0.04, n2, jp=True, up=up2)
    # ゲートの札(丸い球場図と青い矢印、写真 070・072): 張り出しの下、z 5.4 を中心に
    gm = MB(XF_UV)
    ZG, RG = 5.4, 1.3
    xg = UO + PR + 0.45
    for i in range(32):
        a0, a1 = 2 * math.pi * i / 32, 2 * math.pi * (i + 1) / 32
        gm.face(((xg, 0.0, ZG), (xg, RG * math.cos(a0), ZG + RG * math.sin(a0)), (xg, RG * math.cos(a1), ZG + RG * math.sin(a1))), M.get("sign_white"))
        gm.face(((xg + 0.05, 0.0, ZG), (xg + 0.05, 0.95 * math.cos(a0), ZG + 0.95 * math.sin(a0)), (xg + 0.05, 0.95 * math.cos(a1), ZG + 0.95 * math.sin(a1))), M.get("sign_blue"))
    # 球場図(緑の扇とダイヤ)
    fan = [(0.0, ZG - 0.75)] + [(0.8 * math.cos(a), ZG - 0.75 + 0.8 * math.sin(a) * 1.6) for a in [math.radians(45 + 90 * q / 12) for q in range(13)]]
    gm.face([(xg + 0.1, y, z) for (y, z) in fan], M.get("jingu_turf"))
    for sg in (-1, 1):
        gm.face(((xg, sg * 1.5, ZG - 0.45), (xg, sg * 3.7, ZG - 0.45), (xg, sg * 4.2, ZG), (xg, sg * 3.7, ZG + 0.45), (xg, sg * 1.5, ZG + 0.45))[::(1 if sg > 0 else -1)], M.get("sign_blue"))
        for r in range(3):
            for q in range(3):
                y0 = sg * (1.75 + q * 0.62)
                gm.face(((xg + 0.03, y0, ZG + 0.25 - r * 0.27), (xg + 0.03, y0 + sg * 0.48, ZG + 0.25 - r * 0.27),
                         (xg + 0.03, y0 + sg * 0.48, ZG + 0.05 - r * 0.27), (xg + 0.03, y0, ZG + 0.05 - r * 0.27))[::(1 if sg > 0 else -1)], M.get("sign_white"))
    gm.build("jingu_cf_gate_sign", c)
    # 入口の前の歩道の街灯 3 本(写真 070: 細い柱に四角い灯具)。夜は下を照らす面の光
    from .lights import _area
    lamp = M.emissive("cf_street_lamp", (1.0, 0.93, 0.8, 1.0), 0.0, 25.0, base=M.srgb(220, 220, 215))
    lm = MB(XF_UV)
    nc = coll("night_lights")
    for k, v in enumerate((-12.0, 1.5, 12.5)):
        uu = UO + 8.5
        lm.cyl((uu, v, 0.0), (uu, v, 7.6), 0.09, M.get("dark_steel"), n=8)
        lm.bar((uu, v, 7.6), (uu - 1.2, v, 7.6), 0.06, 0.06, M.get("dark_steel"))
        lm.box(uu - 1.7, uu - 0.9, v - 0.22, v + 0.22, 7.45, 7.75, M.get("dark_steel"))
        lm.box(uu - 1.65, uu - 0.95, v - 0.18, v + 0.18, 7.43, 7.45, lamp)
        loc = Vector(W(uu - 1.3, v, 7.3))
        _area("jingu_cf_lamp_%d" % k, nc, loc, Vector(W(UO, v, 0.0)) - loc, 1.0, 1.0, 2.5e3, spread=150.0)
    lm.build("jingu_cf_lamps", c)


def outfield_extras(c, R):
    """外野の外の物(写真 068・070、2019 年):
    - 三塁側の外野中央の棟の脇と左中間の塔の間の外壁の前に、白い柱 4 本で立つ灰色の大きな板(上端 19 m。写真 068・070)。
      前の面(グラウンド側)は写真がないので暗い灰色のまま。一塁側は写真がなく作らない
    - 左中間・右中間の外の階段の塔(PLATEAU の 2 棟。exterior で灰色に)の外側に、斜めに下りる囲われた階段(写真 068)"""
    white = M.get("white_paint")
    grey = M.get("jingu_tower_grey")
    dark = M.get("screen_frame")
    mb = MB()
    # 三塁側の外野中央の棟の脇(写真 070 の右、写真 068 は中堅の側から左翼の方を見ている)。一塁側は写真がなく作らない
    for (vlo, vhi) in ((20.0, 27.0),):
      cols = []
      for x in R:
        if not x or x["kind"] == "front":
            continue
        u, v = to_uv(*P(x["theta"], x["ro"])[:2])
        if u > 90 and vlo <= v <= vhi:
            cols.append((v, x))
      cols.sort(key=lambda t: t[0])
      if len(cols) >= 4:
          picks = [cols[int(i * (len(cols) - 1) / 3)] for i in range(4)]
          ps = [Vector(P(x["theta"], x["ro"] + 1.2, 0.0)) for (_, x) in picks]
          for p in ps:
              mb.cyl((p.x, p.y, 0.0), (p.x, p.y, 13.9), 0.38, white, n=12)
          a, b = ps[0], ps[-1]
          t = (b - a).normalized()
          nrm = Vector((-t.y, t.x, 0.0))
          if nrm.dot(Vector((C[0], C[1], 0.0)) - a) < 0:
              nrm = -nrm                                  # グラウンドの方
          a2, b2 = a - t * 2.5, b + t * 2.5
          z0, z1 = 13.9, 19.0
          quad = lambda p, q, za, zb: (Vector((p.x, p.y, za)), Vector((q.x, q.y, za)), Vector((q.x, q.y, zb)), Vector((p.x, p.y, zb)))
          mb.face(quad(a2 - nrm * 0.45, b2 - nrm * 0.45, z0, z1), grey)            # 後ろ(外)の面
          mb.face(quad(b2 + nrm * 0.45, a2 + nrm * 0.45, z0, z1), dark)            # 前の面
          mb.face((Vector((a2.x, a2.y, z1)) - nrm * 0.45, Vector((b2.x, b2.y, z1)) - nrm * 0.45,
                   Vector((b2.x, b2.y, z1)) + nrm * 0.45, Vector((a2.x, a2.y, z1)) + nrm * 0.45), grey)
          mb.face((Vector((a2.x, a2.y, z0)) + nrm * 0.45, Vector((b2.x, b2.y, z0)) + nrm * 0.45,
                   Vector((b2.x, b2.y, z0)) - nrm * 0.45, Vector((a2.x, a2.y, z0)) - nrm * 0.45), M.get("dark_steel"))
          for p in (a2, b2):
              mb.face((Vector((p.x, p.y, z0)) - nrm * 0.45, Vector((p.x, p.y, z0)) + nrm * 0.45,
                       Vector((p.x, p.y, z1)) + nrm * 0.45, Vector((p.x, p.y, z1)) - nrm * 0.45), grey)
    mb.build("jingu_outfield_board", c)
    # 階段: 塔の外側(u 148.8)の z 8 から、外と三塁側(一塁側)へ斜めに 11 m で地面へ下りる、幅 2.2 m・高さ 2.6 m の囲い
    # (写真 068 の右。向きは写真の見え方からの推定)
    sm = MB(XF_UV)
    for sg in (-1, 1):
        sm.bar((149.6, sg * 34.0, 9.3), (157.5, sg * 41.5, 1.3), 2.2, 2.6, grey)
        sm.box(148.8, 150.6, sg * 34.0 - 1.4, sg * 34.0 + 1.4, 0.0, 10.6, grey)             # 階段の上の踊り場の箱
    sm.build("jingu_tower_stairs", c)


# ---------------------------------------------------------------- 照明塔
def towers(c):
    """照明塔 6 基(写真 060・312・040): 白い 2 本の円柱が上で直角に曲がって球場の側へ水平の腕を伸ばし、
    腕の先に白い格子の枠と投光器。枠は幅 16 m・高さ 9 m、腕は 6 m(写真の円柱の太さとの比)、灯具は 6 段 × 12 列。夜は光る。"""
    from .lights import _lens, _area
    white = M.get("white_steel")
    lens = _lens()
    nc = coll("night_lights")
    mb = MB()
    for i, (hx, hy) in enumerate(TOWERS):
        d = Vector((C[0] - hx, C[1] - hy, 0)).normalized()
        side = Vector((-d.y, d.x, 0))
        head = Vector((hx, hy, 0))
        ARM = 6.0                # 水平の腕の長さ(写真 312 の円柱の太さとの比)
        RB = 1.5                 # 曲がりの半径
        base = head - d * (RB + ARM - 0.6)
        zc = TOWER_HEAD_Z
        z_arm = zc - 4.5         # 腕の高さ = 枠の下端
        for s in (-3.6, 3.6):
            b0 = base + side * s
            mb.cyl(b0, b0 + Vector((0, 0, z_arm - RB)), 0.62, white, n=14, r1=0.55)
            prev = b0 + Vector((0, 0, z_arm - RB))
            for k in range(1, 7):
                a = math.pi / 2 * k / 6
                p = b0 + Vector((0, 0, z_arm - RB)) + d * (RB - RB * math.cos(a)) + Vector((0, 0, RB * math.sin(a)))
                mb.cyl(prev, p, 0.55, white, n=14)
                prev = p
            mb.cyl(prev, prev + d * (ARM + 0.4), 0.5, white, n=14)
            # 中ほどの丸い足場(写真 060・312)
            zz = z_arm - 14.0
            for k in range(12):
                a0, a1 = 2 * math.pi * k / 12, 2 * math.pi * (k + 1) / 12
                p0 = b0 + Vector((math.cos(a0) * 1.4, math.sin(a0) * 1.4, zz))
                p1 = b0 + Vector((math.cos(a1) * 1.4, math.sin(a1) * 1.4, zz))
                mb.face((b0 + Vector((math.cos(a0) * 0.6, math.sin(a0) * 0.6, zz)), p0, p1,
                         b0 + Vector((math.cos(a1) * 0.6, math.sin(a1) * 0.6, zz))), M.get("grey_steel"))
                mb.bar(p0 + Vector((0, 0, 1.0)), p1 + Vector((0, 0, 1.0)), 0.05, 0.05, white)
        # 2 本の腕をつなぐ格子(写真 312)
        a0 = base + d * RB + Vector((0, 0, z_arm))
        for q in range(0, 7):
            pa = a0 + d * q
            mb.bar(pa - side * 3.6, pa + side * 3.6, 0.15, 0.15, white)
            if q < 6:
                mb.bar(pa - side * 3.6, pa + d + side * 3.6, 0.08, 0.08, white)
        fc0 = base + d * (RB + ARM - 0.6) + Vector((0, 0, z_arm))
        zb = z_arm
        # 枠: 外の四角、縦材 2 m ごと、横材は灯具の段ごと、X の斜材
        fc = fc0
        W2, H = 8.0, 9.0
        corners = []
        for s in (-W2, W2):
            mb.bar(fc + side * s, fc + side * s + Vector((0, 0, H)), 0.3, 0.3, white)
        for zz in [H * q / 6 for q in range(7)]:
            mb.bar(fc - side * W2 + Vector((0, 0, zz)), fc + side * W2 + Vector((0, 0, zz)), 0.2, 0.2, white)
        for q in range(-4, 4):
            p0 = fc + side * (q * 2.0)
            p1 = fc + side * ((q + 1) * 2.0)
            mb.bar(p0, p1 + Vector((0, 0, H)), 0.1, 0.1, white)
            mb.bar(p1, p0 + Vector((0, 0, H)), 0.1, 0.1, white)
            mb.bar(p0, p0 + Vector((0, 0, H)), 0.14, 0.14, white)
        # 枠の下の歩廊
        mb.face((fc - side * W2 - d * 0.8, fc + side * W2 - d * 0.8, fc + side * W2 + d * 1.2, fc - side * W2 + d * 1.2), M.get("grey_steel"))
        # 投光器 6 段 × 12 列(球場の側の面に、下向きに傾ける)
        for row in range(6):
            for col in range(12):
                p = fc + side * (-W2 + 0.67 + col * (2 * W2 - 1.34) / 11) + Vector((0, 0, 0.75 + row * (H - 1.5) / 5)) + d * 0.5
                q0 = p - side * 0.32 - Vector((0, 0, 0.28))
                mb.box_xf = None
                mb.face((q0 + d * 0.6, q0 + side * 0.64 + d * 0.6, q0 + side * 0.64 + d * 0.5 + Vector((0, 0, 0.56)),
                         q0 + d * 0.5 + Vector((0, 0, 0.56))), lens)
                mb.face((q0, q0 + side * 0.64, q0 + side * 0.64 + Vector((0, 0, 0.56)), q0 + Vector((0, 0, 0.56)))[::-1], M.get("grey_steel"))
                for e in ((q0, q0 + d * 0.6), (q0 + side * 0.64, q0 + side * 0.64 + d * 0.6)):
                    mb.face((e[0], e[1], e[1] + Vector((0, 0, 0.56)), e[0] + Vector((0, 0, 0.56))), M.get("grey_steel"))
        # 避雷針
        mb.cyl(fc + Vector((0, 0, H)), fc + Vector((0, 0, H + 6.0)), 0.05, white, n=5)
        # 夜の照らす光(グラウンドの中ほどへ)
        loc = fc + Vector((0, 0, H / 2)) + d * 2.0
        tgt = Vector((C[0], C[1], 0.0))
        _area("jingu_tower_light_%d" % i, nc, loc, tgt - loc, 14.0, 7.0, 5.0e4, spread=90.0)
    mb.build("jingu_towers", c)


# ---------------------------------------------------------------- ベンチ、バックネット、ネット
def dugouts_and_nets(c, R):
    """一・三塁のベンチ(青い箱、写真 040)、直線のバックネットと屋根からの網(写真 040・060)、内野の前の防球ネット、
    内野スタンドの上の白い柱の高いネット(写真 063・064)、外野の外壁の上の網(写真 068)。高さと間隔は写真の見た目。"""
    blue = M.get("jingu_fence_blue")
    dark = M.get("concourse_dark")
    white = M.get("white_steel")
    net = M.get("jingu_net")
    mb = MB(XF_UV)
    dugout_roofs = []
    for sgn in (-1, 1):
        def L(a, off, z):           # 線に沿って a、線から外へ off
            return ((a - off * sgn * sgn) * S2 if False else (a * S2 - off * S2), sgn * (a * S2 + off * S2) if False else sgn * a * S2 + sgn * off * S2, z)
        def Q(a, off, z):
            u = a * S2 - off * S2
            v = sgn * (a * S2 + off * S2)
            return (u, v, z)
        # 写真 040: ネット裏の席の両脇。グラウンド側の縁は DUG_A → DUG_B(写真の 2 点を地面へ
        # 投げ戻した位置)、幅 3 m で外へ。屋根はグラウンドの方へ下がる青い板(前 1.4 m、後ろ 2.6 m)
        quad = lambda pts: pts if sgn > 0 else pts[::-1]
        A, B, Bo, Ao = dugout_poly(sgn)
        du, dv = A[0] - B[0], A[1] - B[1]
        Ln = math.hypot(du, dv)
        ou, ov = -dv / Ln * sgn, du / Ln * sgn            # 外向き(グラウンドから離れる)
        mb.face(quad([(B[0], B[1], 1.4), (A[0], A[1], 1.4), (Ao[0], Ao[1], 3.0), (Bo[0], Bo[1], 3.0)]), blue)
        mb.face(quad([(B[0], B[1], 1.4), (B[0], B[1], -0.6), (A[0], A[1], -0.6), (A[0], A[1], 1.4)])[::-1], dark)
        mb.face(quad([(B[0], B[1], 1.4), (A[0], A[1], 1.4), (A[0] - ou * 0.08, A[1] - ov * 0.08, 1.15), (B[0] - ou * 0.08, B[1] - ov * 0.08, 1.15)]), blue)
        for (P0, P1, k) in ((A, Ao, 1), (B, Bo, -1)):
            mb.face(quad([(P0[0], P0[1], -0.6), (P1[0], P1[1], -0.6), (P1[0], P1[1], 3.0), (P0[0], P0[1], 1.4)])[::k], blue)
        # 前の手すり(白)
        mb.bar((B[0] - ou * 0.3, B[1] - ov * 0.3, 1.0), (A[0] - ou * 0.3, A[1] - ov * 0.3, 1.0), 0.05, 0.05, white)
        dugout_roofs.append((A, B, (ou, ov)))
        # 内野の前の防球ネット(本塁から 32 m まで、高さ 4.5 m)
        for a in [24.0 + 3.0 * q for q in range(0, 4)]:
            mb.cyl(Q(a, 10.9, 1.0), Q(a, 10.9, 5.0), 0.05, M.get("grey_steel"), n=6)
        mb.face(quad([Q(24.0, 10.9, 1.6), Q(33.0, 10.9, 1.6), Q(33.0, 10.9, 5.0), Q(24.0, 10.9, 5.0)]), net)
    mb.build("jingu_dugouts", c)
    # ベンチの屋根の白い文字(写真では大学名。ここは架空のチーム名で、屋根の長い向きに沿ってネット裏から読める向き)
    for (A, B, (ou, ov)), name in zip(dugout_roofs, ("AOBA", "外苑大")):
        du, dv = A[0] - B[0], A[1] - B[1]
        Ln = math.hypot(du, dv)
        xw = Vector((du / Ln * U[0] + dv / Ln * V[0], du / Ln * U[1] + dv / Ln * V[1], 0.0))
        ow = Vector((ou * U[0] + ov * V[0], ou * U[1] + ov * V[1], 0.0))
        n = (-ow * 1.6 + Vector((0, 0, 3.0))).normalized()
        upv = n.cross(xw).normalized()
        mid = Vector(W((A[0] + B[0]) / 2 + ou * 1.5, (A[1] + B[1]) / 2 + ov * 1.5, 2.2)) + n * 0.03
        text_obj("jingu_dugout_" + ("r" if name == "AOBA" else "l"), name, 1.5, M.get("text_white"), c, mid, n,
                 jp=not name.isascii(), max_width=Ln * 0.75, up=tuple(upv))
    # バックネットと屋根からの網: 本塁の後ろの放射の前の縁から屋根の前の縁まで
    F = sorted([x for x in R if x and x["kind"] == "front"], key=lambda x: x["theta"])
    nm = MB()
    for a, b in zip(F, F[1:]):
        ta, tb = a["theta"], b["theta"]
        if tb - ta > 1.01:
            continue
        nm.face((P(ta, a["ri"] - 0.2, 1.4), P(tb, b["ri"] - 0.2, 1.4), P(tb, b["ri"] - 0.2, 7.0), P(ta, a["ri"] - 0.2, 7.0)), net)
        nm.face((P(ta, a["ri"] - 0.2, 7.0), P(tb, b["ri"] - 0.2, 7.0), P(tb, b["rcut"] - 4.0, ROOF_Z - 0.4), P(ta, a["rcut"] - 4.0, ROOF_Z - 0.4)), net)
    acc = 0.0
    for a, b in zip(F, F[1:]):
        acc += math.radians(b["theta"] - a["theta"]) * a["ri"]
        if acc > 2.5:
            acc = 0.0
            nm.cyl(P(a["theta"], a["ri"] - 0.2, 1.4), P(a["theta"], a["ri"] - 0.2, 7.0), 0.03, white, n=5)
            nm.cyl(P(a["theta"], a["ri"] - 0.2, 7.0), P(a["theta"], a["rcut"] - 4.0, ROOF_Z - 0.4), 0.015, white, n=4)
    nm.build("jingu_backstop", c)
    # スタンドの上のネット: 内野は白い高い柱(12 m)、外野は外壁の上の 4 m の網
    tm = MB()
    acc = 0.0
    prev = None
    for x in R:
        if not x or x["kind"] == "front" or _in_cf(x):
            prev = None
            continue
        inf = _is_infield(x["theta"], x["ri"] + 10)
        h = 12.0 if inf else 4.0
        sp = 8.0 if inf else 5.0
        zt = x["zf"](x["depth"] - 1.2) + 1.1
        p = P(x["theta"], x["ro"] - 0.1, zt)
        if prev is not None:
            q = prev
            if math.dist(p[:2], q[0][:2]) < 2.0:
                tm.face((q[0], p, (p[0], p[1], p[2] + h), (q[0][0], q[0][1], q[0][2] + q[1])), net)
                acc += math.dist(p[:2], q[0][:2])
                if acc >= sp:
                    acc = 0.0
                    tm.cyl(p, (p[0], p[1], p[2] + h + 0.2), 0.12 if inf else 0.05, white if inf else M.get("dark_steel"), n=8)
        prev = (p, h)
    tm.build("jingu_top_nets", c)


def extras(c, R):
    """内野の前の壁の広告(架空、写真 308)、三塁側の内野スタンドの上のブロックの記号の札(写真 308 の Q〜X)、正面の夜の明かり。"""
    from .lights import _area
    white = M.get("white_paint")
    acc = 4.0
    k = 0
    seq = []
    for x in R:
        if not x or x["kind"] == "front" or not _is_infield(x["theta"], x["ri"] + 1):
            acc = 4.0
            continue
        acc += math.radians(0.5) * x["ri"]
        if acc >= 10.0:
            acc = 0.0
            p = Vector(P(x["theta"], x["ri"] - 0.03, 0.0))
            nrm = (Vector((C[0], C[1], 0)) - p)
            nrm.z = 0
            nrm.normalize()
            name = FENCE_ADS[(k * 5 + 3) % len(FENCE_ADS)]
            text_obj("jingu_inad_%02d" % k, name, 0.5, white, c, p + Vector((0, 0, 1.15)), nrm, jp=not name.isascii(), max_width=7.0)
            k += 1
    # ブロックの記号: 三塁側(+v)の縦通路の上。レフトの角の端が X、本塁へ向かって 1 字ずつ戻る(写真 308)
    ths = [th for th in _aisle_thetas(R)]
    tops = []
    for th in ths:
        x = R[int(round(th / 0.5)) % len(R)]
        if not x or x["kind"] == "front":
            continue
        q = P(th, x["ro"] - 0.6)
        u, v = to_uv(q[0], q[1])
        if v > 0 and v > u * 0.95 - 4:
            tops.append((u, th, x))
    tops.sort(key=lambda t: -t[0])
    sm = MB()
    letters = "XWVUTSRQPONMLKJ"
    for i, (u, th, x) in enumerate(tops[:len(letters)]):
        zt = x["zf"](x["depth"] - 1.2) + 1.1
        p = Vector(P(th, x["ro"] - 0.45, zt))
        nrm = (Vector((C[0], C[1], zt)) - p)
        nrm.z = 0
        nrm.normalize()
        side = Vector((-nrm.y, nrm.x, 0))
        quad = [p - side * 0.55, p + side * 0.55, p + side * 0.55 + Vector((0, 0, 1.1)), p - side * 0.55 + Vector((0, 0, 1.1))]
        sm.face(quad if side.cross(nrm).z < 0 else quad[::-1], M.get("sign_blue"))
        text_obj("jingu_blk_%s" % letters[i], letters[i], 0.7, white, c, p + nrm * 0.03 + Vector((0, 0, 0.55)), nrm)
    sm.build("jingu_block_signs", c)
    # 正面の夜: 外壁を下から照らす面の光と、看板の光
    F = sorted([x for x in R if x and x["kind"] == "front"], key=lambda x: x["theta"])
    if F:
        nc = coll("night_lights")
        for j, f in enumerate((0.2, 0.5, 0.8)):
            x = F[int(f * (len(F) - 1))]
            loc = Vector(P(x["theta"], x["ro"] + 9.0, 2.5))
            tgt = Vector(P(x["theta"], x["ro"], 11.0))
            _area("jingu_facade_light_%d" % j, nc, loc, tgt - loc, 14.0, 4.0, 9.0e3, spread=110.0)


def build(c):
    field(c)
    R = stands(c)
    fence(c, R)
    outer_wall(c, R)
    front_building(c, R)
    scoreboard(c)
    cf_entrance(c, R)
    outfield_extras(c, R)
    towers(c)
    dugouts_and_nets(c, R)
    extras(c, R)
