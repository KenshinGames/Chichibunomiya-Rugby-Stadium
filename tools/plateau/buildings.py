"""refs/plateau/area.json(dump.py の出力)を、1 棟ずつの小さなメッシュの一覧 config/plateau_buildings.json にする。

- 1 棟の頂点を 1 cm でまとめ、足もと(いちばん低い点)を 0 にする(模型の地面は平ら)。
- 秩父宮のスタンドと神宮球場は自分で作っているので除く。半径 R m の外も除く。
"""
import json, math, os

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
R = 700.0
SKIP_GML = {"bldg_4f2e9188-e6bf-4dd9-8c90-eaf6962e1e15"}      # 神宮球場(jingu.py)


def inside_chichibu(cx, cy):
    # スタンドと正面入場口の外壁(PLATEAU では mn_178 #6、mn_194 #80 など)。芝の中心から X ±97、Y ±80
    return abs(cx) < 97.0 and -80.0 < cy < 80.0


def main():
    D = json.load(open(os.path.join(ROOT, "refs", "plateau", "area.json")))
    out = []
    seen = set()
    for r in D:
        V = r["verts"]
        by = {}
        for k, f in r["faces"]:
            by.setdefault(k, []).append(f)
        A = r["attr"]
        for k, F in by.items():
            gid = (A.get("gml_id") or [None] * (k + 1))[k]
            if gid in SKIP_GML or (gid and gid in seen):
                continue
            idx = {}
            verts = []
            faces = []
            for f in F:
                ff = []
                for i in f:
                    x, y, z = V[i]
                    key = (round(x, 2), round(y, 2), round(z, 2))
                    if key not in idx:
                        idx[key] = len(verts)
                        verts.append(key)
                    ff.append(idx[key])
                if len(set(ff)) >= 3:
                    faces.append(ff)
            if not faces:
                continue
            cx = sum(v[0] for v in verts) / len(verts)
            cy = sum(v[1] for v in verts) / len(verts)
            if math.hypot(cx, cy) > R or inside_chichibu(cx, cy):
                continue
            z0 = min(v[2] for v in verts)
            g = lambda n: (A.get(n) or [None] * (k + 1))[k]
            out.append({"id": gid, "usage": g("bldg:usage"), "h": g("bldg:measuredHeight"), "st": g("bldg:storeysAboveGround"),
                        "v": [round(c, 2) for v in verts for c in (v[0], v[1], v[2] - z0)], "f": faces})
            if gid:
                seen.add(gid)
    json.dump({"_comment": "PLATEAU 2025 東京都(港区・新宿区・渋谷区)建築物 LOD2 の、秩父宮から半径 %d m の建物。座標は模型(m)、高さは各棟の足もとから。tools/plateau/buildings.py で作った。" % R,
               "buildings": out}, open(os.path.join(ROOT, "config", "plateau_buildings.json"), "w"), separators=(",", ":"))
    print(len(out), "棟")


main()
