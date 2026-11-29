"""PLATEAU(国土交通省の 3D 都市モデル、2025 年度・東京都)の建物 LOD2 の 3D Tiles から、
神宮球場と秩父宮の入っている区画だけを取り出す。出力は refs/plateau/(git に入れない)。

  python3 tools/plateau/fetch.py
  blender -b --factory-startup --python tools/plateau/dump.py -- refs/plateau/dump.json refs/plateau/*.glb
  blender -b --factory-startup --python tools/plateau/hmap.py -- refs/plateau/dump.json config/jingu_plateau.json

出どころ: https://api.plateau.reearth.io/datacatalog/plateau-datasets の 13104_bldg_lod2_no_texture(新宿区)、
13103_bldg_lod2_no_texture(港区)。ライセンスは PLATEAU のサイトポリシー(CC BY 4.0 互換、出典の明記)。
"""
import json, os, struct, urllib.request

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
OUT = os.path.join(ROOT, "refs", "plateau")
SJ = ("https://assets.cms.plateau.reearth.io/assets/2f/d4f9a7-13ad-43cb-b984-033803199eab/"
      "13104_shinjuku-ku_pref_2025_citygml_1_op_bldg_3dtiles_13104_shinjuku-ku_lod2_no_texture/data/data%d.b3dm")
MN = ("https://assets.cms.plateau.reearth.io/assets/c7/1aabcb-eb54-4cfe-9b75-3a6458c9d29e/"
      "13103_minato-ku_pref_2025_citygml_1_op_bldg_3dtiles_13103_minato-ku_lod2_no_texture/data/data%d.b3dm")
# tileset.json を緯度経度でたどって選んだ、2 つの競技場を含む最も細かい区画
TILES = [("sj", SJ, i) for i in (555, 556, 560, 562, 563)] + [("mn", MN, i) for i in (178, 180, 193, 194)]


def split(b3dm, stem):
    """b3dm を glb と属性表(batch table)に分ける。CESIUM_RTC は Blender が読めないので必須から外す(中心は dump.py が足す)。"""
    mg, ver, L, fj, fb, bj, bb = struct.unpack("<4sIIIIII", b3dm[:28])
    o = 28 + fj + fb
    bt = json.loads(b3dm[o:o + bj] or b"{}")
    glb = b3dm[o + bj + bb:]
    n = struct.unpack("<I", glb[12:16])[0]
    g = json.loads(glb[20:20 + n])
    rest = glb[20 + n:]
    for k in ("extensionsRequired", "extensionsUsed"):
        g[k] = [x for x in g.get(k, []) if x != "CESIUM_RTC"]
    js = json.dumps(g).encode()
    js += b" " * ((4 - len(js) % 4) % 4)
    out = b"glTF" + struct.pack("<II", 2, 20 + len(js) + len(rest)) + struct.pack("<I", len(js)) + b"JSON" + js + rest
    open(stem + ".glb", "wb").write(out)
    json.dump(bt, open(stem + "_bt.json", "w"), ensure_ascii=False)
    # 中心(CESIUM_RTC)は glb の JSON に残してある


def main():
    os.makedirs(OUT, exist_ok=True)
    for tag, url, i in TILES:
        stem = os.path.join(OUT, "%s_%d" % (tag, i))
        if os.path.exists(stem + ".glb"):
            continue
        data = urllib.request.urlopen(urllib.request.Request(url % i, headers={"User-Agent": "chichibu-model"}), timeout=120).read()
        split(data, stem)
        print("ok", stem)


if __name__ == "__main__":
    main()
