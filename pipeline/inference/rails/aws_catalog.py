"""Raster year catalog in the AWS-published format (2024/2025, 2026-11), for RAILS years.

The AWS generator is not in the repo; this reproduces its output, checked byte-for-byte by
regenerating 2024 from live inputs (``verify`` subcommand). Writes, under OUT/raster/{year}/:
items, gzd/zone catalogs + README/AGENTS, collection.json + README/AGENTS, items.parquet.

    python aws_catalog.py verify 2024 ZONES...           # regenerate 2024 zones, diff vs live
    python aws_catalog.py build 2022 OUT BROWSE          # BROWSE holds overview/thumbnail.webp
"""

import hashlib
import json
import sys
import urllib.request
from pathlib import Path

import numpy as np
from pyproj import Transformer

PUB = "https://data.source.coop/ftw/global-data-2e"
S3 = "s3://us-west-2.opendata.source.coop/ftw/global-data-2e"
ROOT_TITLE = "Fields of the World — Global Data (2nd Edition)"
MOSAICS = "https://source.coop/tge-labs/sentinel-2-quarterly-cloudless-mosaics/"
COG = "image/tiff; application=geotiff; profile=cloud-optimized"
EXT = [
    "https://stac-extensions.github.io/projection/v2.0.0/schema.json",
    "https://stac-extensions.github.io/raster/v2.0.0/schema.json",
    "https://stac-extensions.github.io/file/v2.1.0/schema.json",
    "https://stac-extensions.github.io/alternate-assets/v1.2.0/schema.json",
]
PORTOLAN = "https://schemas.portolan-sdi.org/portolan/v0.2.0/schema.json"
SCALE = 1 / 255
BANDS = [
    {"data_type": "uint8", "description": "Field-interior probability: the model's probability "
     "that the pixel lies inside an agricultural field. probability = value × 1/255.",
     "name": "field", "raster:offset": 0, "raster:sampling": "area", "raster:scale": SCALE,
     "raster:spatial_resolution": 2.5},
    {"data_type": "uint8", "description": "Field-boundary probability: the model's probability "
     "that the pixel lies on a field boundary. probability = value × 1/255.",
     "name": "boundary", "raster:offset": 0, "raster:sampling": "area", "raster:scale": SCALE,
     "raster:spatial_resolution": 2.5},
]
DENSIFY = 22  # segments per bbox edge (89-vertex ring), as in the AWS items


def compact(d) -> str:
    return json.dumps(d, sort_keys=True) + "\n"


def pretty(d) -> str:
    return json.dumps(d, sort_keys=True, indent=4) + "\n"


def footprint(epsg: int, pb: list[float]) -> tuple[dict, list[float]]:
    """Densified proj:bbox ring in EPSG:4326 (TL -> TR -> BR -> BL), and its bbox."""
    x0, y0, x1, y1 = pb
    xs, ys = np.linspace(x0, x1, DENSIFY + 1), np.linspace(y1, y0, DENSIFY + 1)
    pts = ([(x, y1) for x in xs] + [(x1, y) for y in ys[1:]]
           + [(x, y0) for x in xs[::-1][1:]] + [(x0, y) for y in ys[::-1][1:]])
    lon, lat = Transformer.from_crs(epsg, 4326, always_xy=True).transform(*zip(*pts))
    ring = [[float(a), float(b)] for a, b in zip(lon, lat)]
    return ({"coordinates": [ring], "type": "Polygon"},
            [min(lon), min(lat), max(lon), max(lat)])


def rnd(v):
    return None if v is None else round(v, 6)


def zone_of(t):
    return t[:2]


def gzd_of(t):
    return t.split("_")[0][:3]


def item(year: int, r: dict) -> dict:
    """r: tile, epsg, transform, shape, size, field, boundary, cropland, source_items, model,
    model_sha256, fingerprint."""
    t, (h, w), tr = r["tile"], r["shape"], r["transform"]
    pb = [tr[2], tr[5] + tr[4] * h, tr[2] + tr[0] * w, tr[5]]
    geom, bbox = footprint(r["epsg"], pb)
    rel = f"raster/{year}/zone={zone_of(t)}/gzd={gzd_of(t)}/{t}/{t}.tif"
    return {
        "assets": {
            "data": {"alternate": {"s3": {"href": f"{S3}/{rel}", "title": "S3 URI"}},
                     "bands": BANDS, "file:size": r["size"], "href": f"./{t}.tif",
                     "roles": ["data"],
                     "title": f"{t} {year} — field & boundary probabilities (COG)", "type": COG},
            "thumbnail": {"href": f"./{t}.thumb.png", "roles": ["thumbnail"],
                          "title": f"{t} {year} — field probability preview",
                          "type": "image/png"},
        },
        "bbox": bbox,
        "collection": f"ftw-raster-{year}",
        "geometry": geom,
        "id": t,
        "links": [
            {"href": "../../../../../catalog.json", "rel": "root", "title": ROOT_TITLE,
             "type": "application/json"},
            {"href": "../catalog.json", "rel": "parent",
             "title": f"Grid zone {gzd_of(t)} — {year}", "type": "application/json"},
            {"href": "../../../collection.json", "rel": "collection",
             "title": f"FTW Global — Field & Boundary Probabilities {year} (COG)",
             "type": "application/json"},
            {"href": MOSAICS, "rel": "derived_from",
             "title": "TGE Labs Sentinel-2 quarterly cloudless mosaics (source item ids in "
                      "ftw:source_items)", "type": "text/html"},
        ],
        "properties": {
            "datetime": f"{year}-01-01T00:00:00Z",
            "description": f"Field and boundary probability raster for Sentinel-2 tile {t} in "
                           f"{year}. Probability = pixel value / 255. Field and boundary "
                           "fractions are descriptive coarsest-overview measurements using "
                           "uint8 >128 and >64, respectively; they are not vector extraction "
                           "thresholds.",
            "end_datetime": f"{year}-12-31T23:59:59Z",
            "ftw:boundary_frac": rnd(r["boundary"]),
            "ftw:cropland_frac": rnd(r["cropland"]),
            "ftw:field_frac": rnd(r["field"]),
            "ftw:inference_fingerprint": r["fingerprint"],
            "ftw:model": r["model"],
            "ftw:model_sha256": r["model_sha256"],
            "ftw:overview_statistics": {"boundary_uint8_gt": 64, "field_uint8_gt": 128,
                                        "sampling": "coarsest_overview"},
            "ftw:source_items": r["source_items"],
            "ftw:tile_key": t,
            "gsd": 2.5,
            "proj:bbox": pb,
            "proj:code": f"EPSG:{r['epsg']}",
            "proj:shape": [h, w],
            "proj:transform": tr,
            "start_datetime": f"{year}-01-01T00:00:00Z",
            "title": f"{t} — {year} field & boundary probabilities",
        },
        "stac_extensions": EXT,
        "stac_version": "1.1.0",
        "type": "Feature",
    }


def gzd_docs(year, zone, gzd, tiles):
    desc = (f"{len(tiles)} field/boundary probability STAC items for {year}, grid zone {gzd}. "
            "Raster assets are described in each item; browse assets and publication are "
            "validated separately.")
    links = [
        {"href": "../../../../catalog.json", "rel": "root", "title": ROOT_TITLE,
         "type": "application/json"},
        {"href": "../catalog.json", "rel": "parent",
         "title": f"UTM zone {int(zone)} — {year}", "type": "application/json"},
        {"href": "./README.md", "rel": "describedby", "title": "Grid zone README",
         "type": "text/markdown"},
        {"href": "./AGENTS.md", "rel": "agents", "title": "Grid zone agent guide",
         "type": "text/markdown"},
    ] + [{"href": f"./{t}/{t}.json", "rel": "item", "title": f"{t} — {year}",
          "type": "application/geo+json"} for t in sorted(tiles)]
    cat = {"description": desc, "id": f"ftw-raster-{year}-{gzd.lower()}", "links": links,
           "stac_extensions": [PORTOLAN], "stac_version": "1.1.0",
           "title": f"Grid zone {gzd} — {year}", "type": "Catalog"}
    md = f"# Grid zone {gzd} — {year}\n\n{desc}\n"
    return compact(cat), md, md


def zone_docs(year, zone, gzds: dict):
    n = sum(len(v) for v in gzds.values())
    names = ", ".join(f"`{g}`" for g in sorted(gzds))
    desc = (f"The {n} field/boundary probability tiles of {year} that fall in UTM zone "
            f"{int(zone)}, grouped by grid zone designator ({len(gzds)} of them: {names}). "
            f"Part of [FTW Global — Field & Boundary Probabilities {year}](../collection.json).")
    links = [
        {"href": "../../../catalog.json", "rel": "root", "title": ROOT_TITLE,
         "type": "application/json"},
        {"href": "../collection.json", "rel": "parent",
         "title": f"FTW Global — Field & Boundary Probabilities {year} (COG)",
         "type": "application/json"},
        {"href": "./README.md", "rel": "describedby", "title": "Zone README",
         "type": "text/markdown"},
        {"href": "./AGENTS.md", "rel": "agents", "title": "Zone agent guide",
         "type": "text/markdown"},
    ] + [{"href": f"./gzd={g}/catalog.json", "rel": "child", "title": f"Grid zone {g}",
          "type": "application/json"} for g in sorted(gzds)]
    cat = {"description": desc, "id": f"ftw-raster-{year}-zone-{zone}", "links": links,
           "stac_extensions": [PORTOLAN], "stac_version": "1.1.0",
           "title": f"UTM zone {int(zone)} — {year}", "type": "Catalog"}
    md = f"# UTM zone {int(zone)} — {year}\n\n{desc}\n"
    return compact(cat), md, md


def multihash(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for c in iter(lambda: f.read(16 << 20), b""):
            h.update(c)
    return "1220" + h.hexdigest()


def collection_docs(year, items: list[dict], tmpl: dict, browse: dict[str, Path]):
    """tmpl: the live 2024 collection (providers, item_assets, license, link shapes)."""
    n = len(items)
    total = sum(i["assets"]["data"]["file:size"] for i in items)
    zones = sorted({zone_of(i["id"]) for i in items})
    nulls = sum(i["properties"]["ftw:cropland_frac"] is None for i in items)
    b = np.array([i["bbox"] for i in items])
    desc = (f"Field and boundary probability rasters for {year}: {n:,} COGs at 2.5 m, totaling "
            f"{total:,} bytes. Each raster has two uint8 bands, field and boundary; probability "
            f"equals pixel value / 255. Follow the {len(zones)} UTM-zone catalogs and their "
            "grid-zone catalogs to every item. Each item records its actual model checksum, "
            "four source mosaic IDs, projection, bounds and data destination. Field and "
            "boundary fractions are descriptive coarsest-overview measurements using uint8 "
            ">128 and >64; these are not vector extraction thresholds. Crop coverage uses the "
            f"fixed 2017/2020/2024 observations; {nulls} unknown fractions remain null. The "
            "STAC GeoParquet mirror contains the same item metadata for bulk queries.")
    c = json.loads(json.dumps(tmpl))
    c["description"] = desc
    c["id"] = f"ftw-raster-{year}"
    c["title"] = f"FTW Global — Field & Boundary Probabilities {year} (COG)"
    c["keywords"] = [str(year) if k == str(tmpl_year(tmpl)) else k for k in tmpl["keywords"]]
    c["extent"] = {"spatial": {"bbox": [[float(b[:, 0].min()), float(b[:, 1].min()),
                                         float(b[:, 2].max()), float(b[:, 3].max())]]},
                   "temporal": {"interval": [[f"{year}-01-01T00:00:00Z",
                                              f"{year}-12-31T23:59:59Z"]]}}
    c["summaries"] = {**tmpl["summaries"], "proj:code": sorted(
        {i["properties"]["proj:code"] for i in items})}
    keep = [ln for ln in tmpl["links"] if ln["rel"] != "child"]
    c["links"] = keep + [{"href": f"./zone={z}/catalog.json", "rel": "child",
                          "title": f"UTM zone {int(z)}", "type": "application/json"}
                         for z in zones]
    for key, fname in (("mirror", "items.parquet"), ("overview", "overview.tif"),
                       ("thumbnail", "thumbnail.webp")):
        a = c["assets"][key]
        a["title"] = a["title"].replace(str(tmpl_year(tmpl)), str(year))
        a["file:size"] = browse[fname].stat().st_size
        a["file:checksum"] = multihash(browse[fname])
    readme = (f"# FTW raster probabilities {year}\n\n{desc}\n\n[Collection]({PUB}/raster/{year}/"
              "collection.json) lists the browse tree and its checksummed STAC mirror. Item "
              "JSON is normative.\n\nThe collection also declares `overview.tif` and "
              "`thumbnail.webp` browse assets, with their sizes and SHA256 checksums.\n")
    agents = (f"# FTW raster {year} guide\n\nFollow collection.json through zone=NN and gzd=NNX "
              "catalogs to each tile item. Use each data asset's exact URL. Preserve unknown "
              "crop values as null. Overview statistics are descriptive, not extraction "
              "thresholds.\n")
    return pretty(c), readme, agents


def tmpl_year(tmpl):
    return int(tmpl["id"].rsplit("-", 1)[1])


def absolute(year: int, it: dict) -> dict:
    """Item with every href absolute, as the AWS items.parquet stores it."""
    t = it["id"]
    base = f"{PUB}/raster/{year}/zone={zone_of(t)}/gzd={gzd_of(t)}/{t}/"
    it = json.loads(json.dumps(it))
    for a in it["assets"].values():
        a["href"] = base + a["href"][2:]
    abs_links = {"root": f"{PUB}/catalog.json",
                 "parent": f"{PUB}/raster/{year}/zone={zone_of(t)}/gzd={gzd_of(t)}/catalog.json",
                 "collection": f"{PUB}/raster/{year}/collection.json"}
    for ln in it["links"]:
        ln["href"] = abs_links.get(ln["rel"], ln["href"])
    return it


def write_mirror(year: int, items: list[dict], out: Path):
    from stac_geoparquet.arrow import parse_stac_items_to_arrow, to_parquet
    rows = [absolute(year, i) for i in sorted(items, key=lambda i: i["id"])]
    to_parquet(parse_stac_items_to_arrow(rows), out)


def get(url):
    req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
    return urllib.request.urlopen(req, timeout=60).read()


def write_tree(year, items, out: Path):
    groups: dict = {}
    for it in items:
        t = it["id"]
        groups.setdefault(zone_of(t), {}).setdefault(gzd_of(t), []).append(t)
        d = out / f"zone={zone_of(t)}/gzd={gzd_of(t)}/{t}"
        d.mkdir(parents=True, exist_ok=True)
        (d / f"{t}.json").write_text(compact(it))
    for z, gz in groups.items():
        for g, tiles in gz.items():
            d = out / f"zone={z}/gzd={g}"
            for name, txt in zip(("catalog.json", "README.md", "AGENTS.md"),
                                 gzd_docs(year, z, g, tiles)):
                (d / name).write_text(txt)
        for name, txt in zip(("catalog.json", "README.md", "AGENTS.md"), zone_docs(year, z, gz)):
            (out / f"zone={z}" / name).write_text(txt)
    return groups


def index_rows(year: int, src: str) -> dict[str, dict]:
    import duckdb
    con = duckdb.connect()
    con.execute("SET http_retries=20")
    q = (f"select tile_key, size_bytes, field_frac, boundary_frac, cropland_frac, epsg "
         f"from read_parquet('{src}') where year={year}")
    return {t: {"size": s, "field": f, "boundary": b, "cropland": c, "epsg": e}
            for t, s, f, b, c, e in con.execute(q).fetchall()}


def verify(year: int, zones: list[str]):
    """Regenerate live `year` zones from the live index + item proj fields; diff byte-for-byte."""
    idx = index_rows(year, f"{PUB}/index/raster.parquet")
    base = f"{PUB}/raster/{year}"
    bad = n = 0
    for z in zones:
        zc = json.loads(get(f"{base}/zone={z}/catalog.json"))
        gzds = {}
        for ln in (x for x in zc["links"] if x["rel"] == "child"):
            g = ln["href"].split("=")[1].split("/")[0]
            gc = get(f"{base}/zone={z}/gzd={g}/catalog.json").decode()
            tiles = [x["href"].split("/")[1] for x in json.loads(gc)["links"] if x["rel"] == "item"]
            gzds[g] = tiles
            mine = gzd_docs(year, z, g, tiles)
            for name, txt in zip(("catalog.json", "README.md", "AGENTS.md"), mine):
                live = gc if name == "catalog.json" else get(f"{base}/zone={z}/gzd={g}/{name}").decode()
                n += 1
                if live != txt:
                    bad += 1
                    print("DIFF", z, g, name)
            for t in tiles:
                raw = get(f"{base}/zone={z}/gzd={g}/{t}/{t}.json").decode()
                live = json.loads(raw)
                p = live["properties"]
                r = {**idx[t], "tile": t, "transform": p["proj:transform"], "shape": p["proj:shape"],
                     "source_items": p["ftw:source_items"], "model": p["ftw:model"],
                     "model_sha256": p["ftw:model_sha256"], "fingerprint": p["ftw:inference_fingerprint"]}
                r["epsg"] = int(p["proj:code"].split(":")[1])
                txt = compact(item(year, r))
                n += 1
                if txt != raw:
                    bad += 1
                    mine_d = json.loads(txt)
                    keys = [k for k in set(mine_d) | set(live) if mine_d.get(k) != live.get(k)]
                    pk = [k for k in set(mine_d["properties"]) | set(p)
                          if mine_d["properties"].get(k) != p.get(k)]
                    print("DIFF item", t, keys, pk, "json-equal" if mine_d == live else "")
        mine = zone_docs(year, z, gzds)
        for name, txt in zip(("catalog.json", "README.md", "AGENTS.md"), mine):
            live = get(f"{base}/zone={z}/{name}").decode()
            n += 1
            if live != txt:
                bad += 1
                print("DIFF zone", z, name)
    print(f"{'VERIFY_OK' if bad == 0 else 'VERIFY_DIFF'} {n} files, {bad} differ")


if __name__ == "__main__" and sys.argv[1] == "verify":
    verify(int(sys.argv[2]), sys.argv[3:])
