# blender -b --python plateau_dump.py -- out.json a.glb b.glb ...
import bpy, sys, json, math, struct
args = sys.argv[sys.argv.index("--") + 1:]
out, files = args[0], args[1:]
LAT0, LON0 = 35.672651, 139.718350
AZ = math.radians(338.2)
a = 6378137.0; f = 1 / 298.257222101; e2 = f * (2 - f)
def geodetic(x, y, z):
    lon = math.atan2(y, x); p = math.hypot(x, y)
    lat = math.atan2(z, p * (1 - e2))
    for _ in range(5):
        N = a / math.sqrt(1 - e2 * math.sin(lat) ** 2)
        h = p / math.cos(lat) - N
        lat = math.atan2(z, p * (1 - e2 * N / (N + h)))
    return math.degrees(lat), math.degrees(lon), h
def model(lat, lon):
    e = (lon - LON0) * math.cos(math.radians(LAT0)) * 111320.0
    n = (lat - LAT0) * 110574.0
    # +X は方位 AZ、+Y はその左
    ux, uy = math.sin(AZ), math.cos(AZ)
    return e * ux + n * uy, -e * uy + n * ux
res = []
for fp in files:
    b = open(fp, "rb").read()
    L = struct.unpack("<I", b[12:16])[0]; g = json.loads(b[20:20 + L])
    rtc = g.get("extensions", {}).get("CESIUM_RTC", {}).get("center", [0, 0, 0])
    bt = json.load(open(fp.replace(".glb", "_bt.json")))
    for o in list(bpy.data.objects): bpy.data.objects.remove(o)
    bpy.ops.import_scene.gltf(filepath=fp)
    for ob in bpy.data.objects:
        if ob.type != "MESH": continue
        me = ob.data; mw = ob.matrix_world
        bid = None
        for nm in ("_BATCHID", "_batchid", "batchid"):
            if nm in me.attributes: bid = me.attributes[nm]; break
        print("attrs", [x.name for x in me.attributes])
        V = []
        for v in me.vertices:
            w = mw @ v.co
            # blender (x,y,z) = gltf (x,-z,y) は 3D Tiles の y-up→z-up と同じ
            X, Y, Z = w.x + rtc[0], w.y + rtc[1], w.z + rtc[2]
            la, lo, h = geodetic(X, Y, Z)
            mx, my = model(la, lo)
            V.append((round(mx, 3), round(my, 3), round(h, 3)))
        F = []
        for p in me.polygons:
            k = int(bid.data[p.vertices[0]].value) if bid else -1
            F.append((k, list(p.vertices)))
        res.append({"file": fp.split("/")[-1], "verts": V, "faces": F,
                    "attr": {k: bt[k] for k in ("gml_id", "bldg:usage", "bldg:measuredHeight", "bldg:storeysAboveGround", "bldg:address") if isinstance(bt.get(k), list)}})
json.dump(res, open(out, "w"), ensure_ascii=False)
print("done", sum(len(r["verts"]) for r in res))
