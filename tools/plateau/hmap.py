"""PLATEAU の神宮球場(1 棟の LOD2)を真上から 1 m おきに測り、高さの表を config/jingu_plateau.json に書く。
高さは建物の足もと(標高 67.2 m、楕円体高)からの値。exterior/jingu.py が客席の段と外壁の高さに使う。

  blender -b --factory-startup --python tools/plateau/hmap.py -- refs/plateau/dump.json config/jingu_plateau.json
"""
import bpy, json, sys
from mathutils.bvhtree import BVHTree
from mathutils import Vector

args = sys.argv[sys.argv.index("--") + 1:]
dump, out = args[0], args[1]
D = json.load(open(dump))
best = None
for r in D:
    by = {}
    for k, f in r["faces"]:
        by.setdefault(k, []).append(f)
    for k, F in by.items():
        vs = {i for f in F for i in f}
        P = [r["verts"][i] for i in vs]
        cx = sum(p[0] for p in P) / len(P); cy = sum(p[1] for p in P) / len(P)
        if abs(cx - 240) < 40 and abs(cy - 25) < 40 and (best is None or len(vs) > best[0]):
            best = (len(vs), r, k, F, P)
_, r, k, F, P = best
z0 = min(p[2] for p in P)
gid = r["attr"].get("gml_id", [None] * (k + 1))[k]
verts = [Vector((v[0], v[1], v[2] - z0)) for v in r["verts"]]
bvh = BVHTree.FromPolygons(verts, F)
X0, X1, Y0, Y1, st = 120, 360, -100, 140, 1.0
nx, ny = int((X1 - X0) / st), int((Y1 - Y0) / st)
H = []
for j in range(ny):
    row = []
    for i in range(nx):
        hit = bvh.ray_cast(Vector((X0 + (i + .5) * st, Y0 + (j + .5) * st, 300)), Vector((0, 0, -1)))
        row.append(round(hit[0].z, 2) if hit[0] else -1)
    H.append(row)
json.dump({"_comment": "PLATEAU 2025 新宿区 建築物 LOD2(%s)の高さ。h[j][i] は X = X0 + (i+0.5)*step、Y = Y0 + (j+0.5)*step の点の、足もと(楕円体高 %.1f m)からの高さ。-1 は建物の外。" % (gid, z0),
           "X0": X0, "Y0": Y0, "step": st, "nx": nx, "ny": ny, "gml_id": gid, "z0": round(z0, 2), "h": H},
          open(out, "w"), separators=(",", ":"))
print("ok", gid, z0)
