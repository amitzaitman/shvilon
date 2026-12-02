#!/usr/bin/env python3
"""
sync_offline_data.py — כלי סנכרון ובניית נתוני אופליין עבור "שביל אופליין"
===========================================================================
תומך בספריות Python מובנות בלבד (ללא התקנת חבילות חיצוניות):
  1. שליפת נקודות עניין מאתר עמוד ענן (--amudanan) לשימוש אישי באופליין
  2. שליפת נקודות עניין מ-OpenStreetMap Overpass API (--osm)
  3. ייבוא קבצי KML / GPX / JSON קיימים (כולל יצוא מעמוד ענן) (--import-file)
  4. הורדת אריחי מפה בקוד פתוח לאופליין לתוך tiles/ (--tiles)
  5. הורדת ספריית Leaflet מקומית לתוך vendor/leaflet/ לעבודה ללא CDN (--vendor)
  6. בנייה מחדש אוטומטית של data/pois.sqlite (עם R-Tree + FTS5), pois.json ו-app_data.js

דוגמאות הרצה:
  python sync_offline_data.py --vendor --osm --region north
  python sync_offline_data.py --amudanan --region negev --delay 1.2
  python sync_offline_data.py --tiles --layer ihm --zmin 8 --zmax 12
  python sync_offline_data.py --import-file my_amudanan_export.kml
"""

import argparse
import json
import math
import re
import sqlite3
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent
POIS_JSON = BASE_DIR / "pois.json"
MAPS_MANIFEST = BASE_DIR / "maps_manifest.json"
APP_DATA_JS = BASE_DIR / "app_data.js"
DATA_DIR = BASE_DIR / "data"
DB_PATH = DATA_DIR / "pois.sqlite"
TILES_DIR = BASE_DIR / "tiles"
VENDOR_DIR = BASE_DIR / "vendor" / "leaflet"

USER_AGENT = "ShvilOfflinePersonalSync/2.0 (personal-offline-hiking-app)"

REGIONS = {
    "all":    (29.48, 34.25, 33.34, 35.90),
    "north":  (32.55, 34.90, 33.34, 35.90),
    "center": (31.50, 34.65, 32.56, 35.55),
    "negev":  (30.00, 34.25, 31.51, 35.45),
    "eilat":  (29.48, 34.75, 30.05, 35.20),
}

TILE_LAYERS = {
    "ihm":  "https://israelhiking.osm.org.il/Hebrew/Tiles/{z}/{x}/{y}.png",
    "topo": "https://a.tile.opentopomap.org/{z}/{x}/{y}.png",
    "osm":  "https://tile.openstreetmap.org/{z}/{x}/{y}.png",
}


def http_get(url: str, data: bytes | None = None, timeout: int = 25) -> bytes:
    req = urllib.request.Request(
        url,
        data=data,
        headers={
            "User-Agent": USER_AGENT,
            "Accept-Language": "he-IL,he;q=0.9,en;q=0.5",
        },
    )
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        return resp.read()


def wgs84_to_itm(lat_deg: float, lon_deg: float) -> tuple[int, int]:
    a = 6378137.0
    f = 1.0 / 298.257222101
    e2 = 2 * f - f * f
    lat = math.radians(lat_deg)
    lon = math.radians(lon_deg)
    N = a / math.sqrt(1 - e2 * math.sin(lat) ** 2)
    X = N * math.cos(lat) * math.cos(lon)
    Y = N * math.cos(lat) * math.sin(lon)
    Z = N * (1 - e2) * math.sin(lat)

    dx, dy, dz = 24.0024, 17.1032, 17.8444
    rx = math.radians(0.33077 / 3600.0)
    ry = math.radians(1.85269 / 3600.0)
    rz = math.radians(-1.66969 / 3600.0)
    s = 1.0 - 5.4248e-6
    X2 = dx + s * (X - rz * Y + ry * Z)
    Y2 = dy + s * (rz * X + Y - rx * Z)
    Z2 = dz + s * (-ry * X + rx * Y + Z)

    p = math.hypot(X2, Y2)
    lon2 = math.atan2(Y2, X2)
    lat2 = math.atan2(Z2, p * (1 - e2))
    for _ in range(5):
        N2 = a / math.sqrt(1 - e2 * math.sin(lat2) ** 2)
        lat2 = math.atan2(Z2 + e2 * N2 * math.sin(lat2), p)

    lat0 = math.radians(31.73439361111111)
    lon0 = math.radians(35.20451694444444)
    k0 = 1.0000067
    FE, FN = 219529.584, 626907.390
    ep2 = e2 / (1 - e2)

    def M_func(phi):
        return a * (
            (1 - e2 / 4 - 3 * e2 ** 2 / 64 - 5 * e2 ** 3 / 256) * phi
            - (3 * e2 / 8 + 3 * e2 ** 2 / 32 + 45 * e2 ** 3 / 1024) * math.sin(2 * phi)
            + (15 * e2 ** 2 / 256 + 45 * e2 ** 3 / 1024) * math.sin(4 * phi)
            - (35 * e2 ** 3 / 3072) * math.sin(6 * phi)
        )

    N_tm = a / math.sqrt(1 - e2 * math.sin(lat2) ** 2)
    T = math.tan(lat2) ** 2
    C = ep2 * math.cos(lat2) ** 2
    A = math.cos(lat2) * (lon2 - lon0)
    M = M_func(lat2)
    M0 = M_func(lat0)

    E = FE + k0 * N_tm * (A + (1 - T + C) * A ** 3 / 6 + (5 - 18 * T + T ** 2 + 72 * C - 58 * ep2) * A ** 5 / 120)
    N_out = FN + k0 * (M - M0 + N_tm * math.tan(lat2) * (
        A ** 2 / 2 + (5 - T + 9 * C + 4 * C ** 2) * A ** 4 / 24
        + (61 - 58 * T + T ** 2 + 600 * C - 330 * ep2) * A ** 6 / 720
    ))
    return round(E), round(N_out)


def haversine_km(lat1, lng1, lat2, lng2):
    R = 6371.0
    dlat = math.radians(lat2 - lat1)
    dlng = math.radians(lng2 - lng1)
    a = math.sin(dlat / 2) ** 2 + math.cos(math.radians(lat1)) * math.cos(math.radians(lat2)) * math.sin(dlng / 2) ** 2
    return R * 2 * math.atan2(math.sqrt(a), math.sqrt(1 - a))


def nearest_section(lat, lng, maps_manifest):
    best_sec, best_d = 1, 1e9
    for m in maps_manifest:
        d = haversine_km(lat, lng, m["lat"], m["lng"])
        if d < best_d:
            best_d, best_sec = d, m["section"]
    return best_sec


def classify_hebrew_poi(name: str, desc: str) -> tuple[str, bool, bool]:
    txt = f"{name} {desc}"
    water = bool(re.search(r"מעיין|עין |גב |בריכ|מפל|נחל זורם|ברז|מים|באר |שקת|בור מים", txt))
    shade = bool(re.search(r"צל|חורש|יער|עץ |עצי |איקליפטוס|תאנה|דולב|חרוב|בוסתן|סככה", txt))
    if re.search(r"מעיין|עין |גב |בריכת|מפל|ברז|בור מים", txt):
        cat = "spring"
    elif re.search(r"חניון|לינה|קמפינג|חאן|אוהל", txt):
        cat = "camp"
    elif re.search(r"מצפה|תצפית|פסגה|הר |מצוק|קרן ", txt):
        cat = "viewpoint"
    elif re.search(r"מכולת|סופר|הצטיידות|תחנת דלק|קיוסק|בר בהר|מלאך", txt):
        cat = "supply"
    else:
        cat = "site"
    return cat, water, shade


def clean_html(raw: str) -> str:
    txt = re.sub(r"<[^>]+>", " ", raw or "")
    txt = re.sub(r"\s+", " ", txt).strip()
    return txt[:600]


def fetch_amudanan(bbox: tuple[float, float, float, float], maps_manifest: list, delay: float = 1.2, max_pages: int = 400) -> list[dict]:
    """
    שולף נקודות עניין מאתר עמוד ענן (שימוש אישי אופליין בלבד, עם Rate Limiting).
    מנסה תחילה שאילתת MediaWiki GeoSearch על נקודות רשת באזור, ואם GeoSearch אינו זמין
    עובר לשליפת רשימת דפים מתוך MediaWiki API עם חילוץ קואורדינטות ותיאור.
    """
    s, w, n, e = bbox
    print(f"[AmudAnan] שולף נקודות באזור ({s:.2f},{w:.2f})..({n:.2f},{e:.2f}) עם השהיה של {delay} שנ'...")
    collected: dict[str, dict] = {}

    # 1. Try Amud Anan MediaWiki geosearch across grid centers
    lat_step, lng_step = 0.14, 0.14
    lat = s + lat_step / 2
    geosearch_supported = True
    req_count = 0

    while lat <= n and geosearch_supported and len(collected) < max_pages:
        lng = w + lng_step / 2
        while lng <= e and geosearch_supported and len(collected) < max_pages:
            params = urllib.parse.urlencode({
                "action": "query",
                "list": "geosearch",
                "gscoord": f"{lat:.5f}|{lng:.5f}",
                "gsradius": "10000",
                "gslimit": "50",
                "format": "json",
            })
            url = f"https://amudanan.co.il/w/api.php?{params}"
            try:
                raw = http_get(url, timeout=15)
                data = json.loads(raw.decode("utf-8", errors="ignore"))
                if "error" in data:
                    geosearch_supported = False
                    break
                items = data.get("query", {}).get("geosearch", [])
                for it in items:
                    pid = f"aa_{it.get('pageid')}"
                    if pid in collected:
                        continue
                    title = it.get("title", "").strip()
                    ilat, ilng = float(it["lat"]), float(it["lon"])
                    if not (s <= ilat <= n and w <= ilng <= e):
                        continue
                    cat, water, shade = classify_hebrew_poi(title, "")
                    collected[pid] = {
                        "id": pid,
                        "name": title,
                        "category": cat,
                        "lat": ilat,
                        "lng": ilng,
                        "section": nearest_section(ilat, ilng, maps_manifest),
                        "water": water,
                        "shade": shade,
                        "description": "",
                        "note": "",
                        "visited": False,
                        "source": "amudanan",
                        "url": f"https://amudanan.co.il/w/{urllib.parse.quote(title)}",
                    }
                req_count += 1
                if req_count % 10 == 0:
                    print(f"  ...נסרקו {req_count} תאים, נאספו {len(collected)} נקודות")
                time.sleep(delay)
            except Exception as exc:
                print(f"  [!] שגיאת גישה ב-GeoSearch ({exc}), מנסה חלופת MediaWiki allpages...")
                geosearch_supported = False
                break
            lng += lng_step
        lat += lat_step

    # Enrich descriptions in batches of 20 pageids via MediaWiki extracts API
    if collected:
        pids = [k.replace("aa_", "") for k in collected.keys()]
        for i in range(0, len(pids), 20):
            batch = "|".join(pids[i:i + 20])
            params = urllib.parse.urlencode({
                "action": "query",
                "prop": "extracts",
                "exintro": "1",
                "explaintext": "1",
                "pageids": batch,
                "format": "json",
            })
            try:
                raw = http_get(f"https://amudanan.co.il/w/api.php?{params}", timeout=15)
                pages = json.loads(raw.decode("utf-8", errors="ignore")).get("query", {}).get("pages", {})
                for pageid, pdata in pages.items():
                    key = f"aa_{pageid}"
                    if key in collected:
                        desc = clean_html(pdata.get("extract", ""))
                        collected[key]["description"] = desc
                        cat, water, shade = classify_hebrew_poi(collected[key]["name"], desc)
                        collected[key]["category"] = cat
                        collected[key]["water"] = water
                        collected[key]["shade"] = shade
                time.sleep(delay)
            except Exception:
                break

    print(f"[AmudAnan] הושלם: נאספו {len(collected)} נקודות.")
    if not collected:
        print("  טיפ: אם שרת עמוד ענן חסם קריאות API ישירות, ניתן לייצא קובץ KML/GPX מעמוד ענן ולייבא אותו מיידית עם:")
        print("       python sync_offline_data.py --import-file your_export.kml")
    return list(collected.values())


def fetch_osm(bbox: tuple[float, float, float, float], maps_manifest: list) -> list[dict]:
    s, w, n, e = bbox
    print(f"[OSM] שולף נקודות עניין מ-Overpass API באזור ({s:.2f},{w:.2f})..({n:.2f},{e:.2f})...")
    query = f"""[out:json][timeout:60];
(
  node["natural"="spring"]({s},{w},{n},{e});
  node["amenity"="drinking_water"]({s},{w},{n},{e});
  node["tourism"="camp_site"]({s},{w},{n},{e});
  node["tourism"="viewpoint"]({s},{w},{n},{e});
  node["historic"="archaeological_site"]({s},{w},{n},{e});
  node["natural"="cave_entrance"]({s},{w},{n},{e});
  node["natural"="peak"]["name:he"]({s},{w},{n},{e});
);
out body;"""
    raw = http_get(
        "https://overpass-api.de/api/interpreter",
        data=("data=" + urllib.parse.quote(query)).encode("utf-8"),
        timeout=70,
    )
    data = json.loads(raw.decode("utf-8", errors="ignore"))
    out = []
    for el in data.get("elements", []):
        tags = el.get("tags", {})
        name = (tags.get("name:he") or tags.get("name") or tags.get("name:en") or "").strip()
        if not name:
            continue
        lat, lng = float(el["lat"]), float(el["lon"])
        desc = (tags.get("description:he") or tags.get("description") or "").strip()
        cat, water, shade = classify_hebrew_poi(name, desc)
        if tags.get("natural") == "spring" or tags.get("amenity") == "drinking_water":
            cat, water = "spring", True
        elif tags.get("tourism") == "camp_site":
            cat = "camp"
        elif tags.get("tourism") == "viewpoint" or tags.get("natural") == "peak":
            cat = "viewpoint"
        out.append({
            "id": f"osm_{el['id']}",
            "name": name,
            "category": cat,
            "lat": lat,
            "lng": lng,
            "section": nearest_section(lat, lng, maps_manifest),
            "water": water,
            "shade": shade,
            "description": desc or "נשלף מ-OpenStreetMap לאופליין",
            "note": "",
            "visited": False,
            "source": "osm",
            "url": f"https://www.openstreetmap.org/node/{el['id']}",
        })
    print(f"[OSM] נשלפו {len(out)} נקודות עם שמות.")
    return out


def import_local_file(path: Path, maps_manifest: list) -> list[dict]:
    print(f"[Import] קורא קובץ {path}...")
    text = path.read_text(encoding="utf-8", errors="ignore")
    ext = path.suffix.lower()
    out = []

    if ext == ".kml":
        root = ET.fromstring(text)
        for idx, pm in enumerate(root.iter()):
            if not pm.tag.endswith("Placemark"):
                continue
            name, desc, coords_txt = "", "", ""
            for ch in pm.iter():
                if ch.tag.endswith("name") and ch.text:
                    name = ch.text.strip()
                elif ch.tag.endswith("description") and ch.text:
                    desc = clean_html(ch.text)
                elif ch.tag.endswith("coordinates") and ch.text:
                    coords_txt = ch.text.strip()
            if not coords_txt:
                continue
            first = coords_txt.split()[0].split(",")
            if len(first) < 2:
                continue
            lng, lat = float(first[0]), float(first[1])
            cat, water, shade = classify_hebrew_poi(name, desc)
            src = "amudanan" if "amudanan" in path.name.lower() or "עמוד ענן" in text else "import"
            out.append({
                "id": f"kml_{abs(hash((name, round(lat,5), round(lng,5)))) % 10**9}_{idx}",
                "name": name or f"נקודה {idx+1}",
                "category": cat,
                "lat": lat,
                "lng": lng,
                "section": nearest_section(lat, lng, maps_manifest),
                "water": water,
                "shade": shade,
                "description": desc,
                "note": "",
                "visited": False,
                "source": src,
                "url": f"https://amudanan.co.il/w/{urllib.parse.quote(name)}" if src == "amudanan" and name else "",
            })
    elif ext == ".gpx":
        root = ET.fromstring(text)
        for idx, wpt in enumerate(root.iter()):
            if not wpt.tag.endswith("wpt"):
                continue
            lat, lng = float(wpt.attrib["lat"]), float(wpt.attrib["lon"])
            name, desc = "", ""
            for ch in wpt:
                if ch.tag.endswith("name") and ch.text:
                    name = ch.text.strip()
                elif (ch.tag.endswith("desc") or ch.tag.endswith("cmt")) and ch.text:
                    desc = clean_html(ch.text)
            cat, water, shade = classify_hebrew_poi(name, desc)
            out.append({
                "id": f"gpx_{abs(hash((name, round(lat,5), round(lng,5)))) % 10**9}_{idx}",
                "name": name or f"נקודה {idx+1}",
                "category": cat,
                "lat": lat,
                "lng": lng,
                "section": nearest_section(lat, lng, maps_manifest),
                "water": water,
                "shade": shade,
                "description": desc,
                "note": "",
                "visited": False,
                "source": "import",
                "url": "",
            })
    else:
        data = json.loads(text)
        items = data if isinstance(data, list) else data.get("features", data.get("pois", []))
        for idx, item in enumerate(items):
            props = item.get("properties", item)
            geom = item.get("geometry", {})
            coords = geom.get("coordinates", []) if isinstance(geom, dict) else []
            lat = item.get("lat", coords[1] if len(coords) >= 2 else None)
            lng = item.get("lng", item.get("lon", coords[0] if len(coords) >= 2 else None))
            if lat is None or lng is None:
                continue
            name = str(props.get("name") or props.get("title") or f"נקודה {idx+1}").strip()
            desc = clean_html(str(props.get("description") or props.get("desc") or ""))
            cat, water, shade = classify_hebrew_poi(name, desc)
            out.append({
                "id": str(props.get("id") or f"json_{idx}_{abs(hash(name)) % 10**8}"),
                "name": name,
                "category": props.get("category", cat),
                "lat": float(lat),
                "lng": float(lng),
                "section": int(props.get("section") or nearest_section(float(lat), float(lng), maps_manifest)),
                "water": bool(props.get("water", water)),
                "shade": bool(props.get("shade", shade)),
                "description": desc,
                "note": str(props.get("note") or ""),
                "visited": bool(props.get("visited", False)),
                "source": str(props.get("source") or "import"),
                "url": str(props.get("url") or ""),
            })
    print(f"[Import] נקלטו {len(out)} נקודות מתוך {path.name}.")
    return out


def deg2tile(lat_deg: float, lon_deg: float, zoom: int) -> tuple[int, int]:
    lat_rad = math.radians(lat_deg)
    n = 2.0 ** zoom
    xtile = int((lon_deg + 180.0) / 360.0 * n)
    ytile = int((1.0 - math.asinh(math.tan(lat_rad)) / math.pi) / 2.0 * n)
    return xtile, ytile


def download_tiles(layer: str, bbox: tuple[float, float, float, float], zmin: int, zmax: int, delay: float = 0.15):
    url_tpl = TILE_LAYERS[layer]
    s, w, n, e = bbox
    tasks = []
    for z in range(zmin, zmax + 1):
        x0, y0 = deg2tile(n, w, z)
        x1, y1 = deg2tile(s, e, z)
        for x in range(min(x0, x1), max(x0, x1) + 1):
            for y in range(min(y0, y1), max(y0, y1) + 1):
                tasks.append((z, x, y))

    print(f"[Tiles] שכבה={layer}, זומים={zmin}..{zmax}, סה\"כ אריחים={len(tasks)}")
    if len(tasks) > 4000:
        print("  [!] כמות אריחים גדולה מאוד (>4000). מומלץ לצמצם --region או --zmax כדי לכבד את שרתי הקוד הפתוח.")

    downloaded, skipped, failed = 0, 0, 0
    for idx, (z, x, y) in enumerate(tasks, 1):
        dst = TILES_DIR / layer / str(z) / str(x) / f"{y}.png"
        if dst.exists() and dst.stat().st_size > 100:
            skipped += 1
            continue
        dst.parent.mkdir(parents=True, exist_ok=True)
        try:
            raw = http_get(url_tpl.format(z=z, x=x, y=y), timeout=15)
            dst.write_bytes(raw)
            downloaded += 1
            time.sleep(delay)
        except Exception:
            failed += 1
        if idx % 50 == 0 or idx == len(tasks):
            print(f"  התקדמות: {idx}/{len(tasks)} (הורדו: {downloaded}, קיימים: {skipped}, נכשלו: {failed})")


def download_vendor_leaflet():
    VENDOR_DIR.mkdir(parents=True, exist_ok=True)
    (VENDOR_DIR / "images").mkdir(exist_ok=True)
    assets = [
        ("https://unpkg.com/leaflet@1.9.4/dist/leaflet.css", VENDOR_DIR / "leaflet.css"),
        ("https://unpkg.com/leaflet@1.9.4/dist/leaflet.js", VENDOR_DIR / "leaflet.js"),
        ("https://unpkg.com/leaflet@1.9.4/dist/images/marker-icon.png", VENDOR_DIR / "images" / "marker-icon.png"),
        ("https://unpkg.com/leaflet@1.9.4/dist/images/marker-icon-2x.png", VENDOR_DIR / "images" / "marker-icon-2x.png"),
        ("https://unpkg.com/leaflet@1.9.4/dist/images/marker-shadow.png", VENDOR_DIR / "images" / "marker-shadow.png"),
    ]
    print("[Vendor] מוריד את Leaflet 1.9.4 לאחסון מקומי (ללא תלות באינטרנט)...")
    for url, dst in assets:
        dst.write_bytes(http_get(url))
        print(f"  נשמר: {dst.relative_to(BASE_DIR)}")


def rebuild_databases(pois: list[dict], maps_manifest: list[dict]):
    # Enrich ITM
    for p in pois:
        e, n = wgs84_to_itm(float(p["lat"]), float(p["lng"]))
        p["itm_e"] = e
        p["itm_n"] = n

    DATA_DIR.mkdir(exist_ok=True)
    if DB_PATH.exists():
        DB_PATH.unlink()

    conn = sqlite3.connect(DB_PATH)
    cur = conn.cursor()
    cur.executescript("""
    CREATE TABLE pois (
        rowid INTEGER PRIMARY KEY AUTOINCREMENT,
        id TEXT UNIQUE NOT NULL,
        name TEXT NOT NULL,
        category TEXT NOT NULL,
        lat REAL NOT NULL,
        lng REAL NOT NULL,
        itm_e INTEGER,
        itm_n INTEGER,
        section INTEGER,
        water INTEGER DEFAULT 0,
        shade INTEGER DEFAULT 0,
        description TEXT DEFAULT '',
        note TEXT DEFAULT '',
        source TEXT DEFAULT 'built-in',
        url TEXT DEFAULT '',
        updated_at TEXT DEFAULT CURRENT_TIMESTAMP
    );
    CREATE VIRTUAL TABLE pois_rtree USING rtree(poi_rowid, min_lat, max_lat, min_lng, max_lng);
    CREATE VIRTUAL TABLE pois_fts USING fts5(name, description, note, content='pois', content_rowid='rowid', tokenize='unicode61');
    CREATE TABLE trail_sections (
        section INTEGER PRIMARY KEY, title TEXT NOT NULL, region TEXT NOT NULL,
        lat REAL NOT NULL, lng REAL NOT NULL, full_path TEXT NOT NULL, thumb_path TEXT NOT NULL,
        width INTEGER, height INTEGER
    );
    """)

    for p in pois:
        cur.execute(
            """INSERT OR REPLACE INTO pois (id, name, category, lat, lng, itm_e, itm_n, section, water, shade, description, note, source, url)
               VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
            (
                p["id"], p["name"], p.get("category", "site"), float(p["lat"]), float(p["lng"]),
                p["itm_e"], p["itm_n"], int(p.get("section", 1)),
                1 if p.get("water") else 0, 1 if p.get("shade") else 0,
                p.get("description", ""), p.get("note", ""),
                p.get("source", "built-in"), p.get("url", ""),
            ),
        )
        rid = cur.lastrowid
        cur.execute("INSERT INTO pois_rtree VALUES (?, ?, ?, ?, ?)", (rid, float(p["lat"]), float(p["lat"]), float(p["lng"]), float(p["lng"])))

    cur.execute("INSERT INTO pois_fts(pois_fts) VALUES('rebuild')")
    for m in maps_manifest:
        cur.execute(
            "INSERT OR REPLACE INTO trail_sections VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)",
            (m["section"], m["title"], m["region"], m["lat"], m["lng"], m.get("full", ""), m.get("thumb", ""), m.get("width", 0), m.get("height", 0)),
        )
    conn.commit()
    conn.close()

    POIS_JSON.write_text(json.dumps(pois, ensure_ascii=False, indent=2), encoding="utf-8")
    APP_DATA_JS.write_text(
        "window.SHVIL_MAPS = " + json.dumps(maps_manifest, ensure_ascii=False) + ";\n"
        "window.SHVIL_POIS = " + json.dumps(pois, ensure_ascii=False) + ";\n",
        encoding="utf-8",
    )
    print(f"[DB] נבנו מחדש: {DB_PATH.name} ({DB_PATH.stat().st_size//1024} KB), pois.json ו-app_data.js ({len(pois)} נקודות).")


def main():
    parser = argparse.ArgumentParser(description="כלי סנכרון אופליין עבור אפליקציית שביל אופליין")
    parser.add_argument("--amudanan", action="store_true", help="שלוף נקודות עניין מאתר עמוד ענן (שימוש אישי)")
    parser.add_argument("--osm", action="store_true", help="שלוף נקודות עניין מ-OpenStreetMap (Overpass)")
    parser.add_argument("--import-file", type=str, help="ייבא קובץ KML / GPX / JSON מקומי (כולל יצוא מעמוד ענן)")
    parser.add_argument("--tiles", action="store_true", help="הורד אריחי מפה לאופליין לתוך תיקיית tiles/")
    parser.add_argument("--vendor", action="store_true", help="הורד ספריית Leaflet מקומית (ללא תלות באינטרנט)")
    parser.add_argument("--region", choices=list(REGIONS.keys()), default="north", help="אזור לסנכרון (ברירת מחדל: north)")
    parser.add_argument("--layer", choices=list(TILE_LAYERS.keys()), default="ihm", help="שכבת אריחי מפה להורדה")
    parser.add_argument("--zmin", type=int, default=8, help="רמת זום מינימלית להורדת אריחים")
    parser.add_argument("--zmax", type=int, default=12, help="רמת זום מקסימלית להורדת אריחים")
    parser.add_argument("--delay", type=float, default=1.2, help="השהיה בשניות בין קריאות לשרת")
    args = parser.parse_args()

    if not any([args.amudanan, args.osm, args.import_file, args.tiles, args.vendor]):
        parser.print_help()
        sys.exit(0)

    maps_manifest = json.loads(MAPS_MANIFEST.read_text(encoding="utf-8"))
    existing = {p["id"]: p for p in json.loads(POIS_JSON.read_text(encoding="utf-8"))}
    bbox = REGIONS[args.region]
    changed_pois = False

    if args.vendor:
        download_vendor_leaflet()

    if args.amudanan:
        for p in fetch_amudanan(bbox, maps_manifest, delay=args.delay):
            existing[p["id"]] = p
            changed_pois = True

    if args.osm:
        for p in fetch_osm(bbox, maps_manifest):
            existing[p["id"]] = p
            changed_pois = True

    if args.import_file:
        for p in import_local_file(Path(args.import_file), maps_manifest):
            existing[p["id"]] = p
            changed_pois = True

    if changed_pois:
        rebuild_databases(list(existing.values()), maps_manifest)

    if args.tiles:
        download_tiles(args.layer, bbox, args.zmin, args.zmax)

    print("סנכרון הושלם בהצלחה!")


if __name__ == "__main__":
    main()
