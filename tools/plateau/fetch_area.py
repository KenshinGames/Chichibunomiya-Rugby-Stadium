"""秩父宮のまわり(半径 R m)の PLATEAU 建物 LOD2(港区・新宿区・渋谷区)の最も細かい区画をすべて取り出す。
出力は refs/plateau/area/(git に入れない)。そのあと:

  blender -b --factory-startup --python tools/plateau/dump.py -- refs/plateau/area.json refs/plateau/area/*.glb
  python3 tools/plateau/buildings.py      # → config/plateau_buildings.json
"""
import json, math, os, sys, urllib.request

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from fetch import split  # noqa: E402

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
OUT = os.path.join(ROOT, "refs", "plateau", "area")
LAT0, LON0, R = 35.672651, 139.718350, 720.0
WARDS = {
    "mn": "https://assets.cms.plateau.reearth.io/assets/c7/1aabcb-eb54-4cfe-9b75-3a6458c9d29e/13103_minato-ku_pref_2025_citygml_1_op_bldg_3dtiles_13103_minato-ku_lod2_no_texture/",
    "sj": "https://assets.cms.plateau.reearth.io/assets/2f/d4f9a7-13ad-43cb-b984-033803199eab/13104_shinjuku-ku_pref_2025_citygml_1_op_bldg_3dtiles_13104_shinjuku-ku_lod2_no_texture/",
    "sb": "https://assets.cms.plateau.reearth.io/assets/4c/92c509-8082-47cb-9c0c-cab712d49dbd/13113_shibuya-ku_pref_2025_citygml_1_op_bldg_3dtiles_13113_shibuya-ku_lod2_no_texture/",
}
UA = {"User-Agent": "chichibu-model"}


def get(url):
    return urllib.request.urlopen(urllib.request.Request(url, headers=UA), timeout=180).read()


def hits(reg):
    w, s, e, n = [math.degrees(v) for v in reg[:4]]
    dl = R / 110574.0
    dn = R / (111320 * math.cos(math.radians(LAT0)))
    return not (LON0 + dn < w or LON0 - dn > e or LAT0 + dl < s or LAT0 - dl > n)


def main():
    os.makedirs(OUT, exist_ok=True)
    for tag, base in WARDS.items():
        ts = json.loads(get(base + "tileset.json"))
        leaves = []

        def walk(node):
            if not hits(node["boundingVolume"]["region"]):
                return
            kids = node.get("children", [])
            if kids:
                for ch in kids:
                    walk(ch)
            elif "content" in node and hits(node["content"]["boundingVolume"]["region"]):
                leaves.append(node["content"]["uri"])
        walk(ts["root"])
        print(tag, len(leaves), "区画")
        for uri in leaves:
            stem = os.path.join(OUT, tag + "_" + os.path.basename(uri).replace(".b3dm", ""))
            if os.path.exists(stem + ".glb"):
                continue
            split(get(base + uri), stem)


if __name__ == "__main__":
    main()
