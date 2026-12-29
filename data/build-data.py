#!/usr/bin/env python3
"""Build local, static airport and coastline JSON from the credited source files."""
from __future__ import annotations
import csv
import json
import math
import re
import unicodedata
from pathlib import Path
import duckdb

ROOT = Path(__file__).resolve().parent.parent
SOURCE = ROOT / "data" / "source"
OUT = ROOT / "data"
AIRPORTS_CSV = SOURCE / "ourairports-airports.csv"
COUNTRIES_CSV = SOURCE / "ourairports-countries.csv"
OVERTURE_PARQUET = SOURCE / "osm-overture-aerodromes.parquet"
NATURAL_EARTH = SOURCE / "natural-earth-countries.geojson"
OUT.mkdir(parents=True, exist_ok=True)


def clean(v):
    if v is None:
        return ""
    return str(v).strip()


def number(v):
    try:
        x = float(v)
        return x if math.isfinite(x) else None
    except (ValueError, TypeError):
        return None


def normal(v):
    v = unicodedata.normalize("NFKD", clean(v)).encode("ascii", "ignore").decode("ascii").lower()
    return re.sub(r"[^a-z0-9]+", " ", v).strip()


def xy_in_ring(lon, lat, ring):
    inside = False
    j = len(ring) - 1
    for i in range(len(ring)):
        xi, yi = ring[i][0], ring[i][1]
        xj, yj = ring[j][0], ring[j][1]
        if ((yi > lat) != (yj > lat)) and lon < (xj - xi) * (lat - yi) / ((yj - yi) or 1e-20) + xi:
            inside = not inside
        j = i
    return inside


def country_locator(geo):
    areas = []
    for feature in geo.get("features", []):
        props = feature.get("properties") or {}
        geom = feature.get("geometry") or {}
        kind, coords = geom.get("type"), geom.get("coordinates") or []
        if kind == "Polygon": polygons = [coords]
        elif kind == "MultiPolygon": polygons = coords
        else: continue
        rings = []
        for poly in polygons:
            if not poly or len(poly[0]) < 4: continue
            ring = poly[0]
            lons = [p[0] for p in ring]
            lats = [p[1] for p in ring]
            rings.append((min(lons), min(lats), max(lons), max(lats), ring))
        if not rings: continue
        areas.append({
            "name": clean(props.get("ADMIN") or props.get("NAME")),
            "a2": clean(props.get("ISO_A2_EH") or props.get("ISO_A2")),
            "a3": clean(props.get("ISO_A3_EH") or props.get("ISO_A3")),
            "rings": rings,
        })
    def locate(lon, lat):
        if lon is None or lat is None: return None, None
        for item in areas:
            for x0, y0, x1, y1, ring in item["rings"]:
                if x0 <= lon <= x1 and y0 <= lat <= y1 and xy_in_ring(lon, lat, ring):
                    return item["name"], item["a2"] if item["a2"] != "-99" else None
        return None, None
    return areas, locate


def simplify(points, tolerance=0.24):
    if len(points) <= 4: return points
    closed = points[0] == points[-1]
    pts = points[:-1] if closed else points[:]
    if len(pts) <= 3: return points
    keep = {0, len(pts) - 1}
    stack = [(0, len(pts) - 1)]
    tol2 = tolerance * tolerance
    while stack:
        a, b = stack.pop()
        ax, ay = pts[a][0], pts[a][1]
        bx, by = pts[b][0], pts[b][1]
        dx, dy = bx - ax, by - ay
        denom = dx * dx + dy * dy
        best_i, best_dist = None, -1.0
        for i in range(a + 1, b):
            px, py = pts[i][0], pts[i][1]
            if denom:
                t = max(0.0, min(1.0, ((px - ax) * dx + (py - ay) * dy) / denom))
                qx, qy = ax + t * dx, ay + t * dy
                dist = (px - qx) ** 2 + (py - qy) ** 2
            else:
                dist = (px - ax) ** 2 + (py - ay) ** 2
            if dist > best_dist: best_i, best_dist = i, dist
        if best_i is not None and best_dist > tol2:
            keep.add(best_i)
            stack.append((a, best_i))
            stack.append((best_i, b))
    out = [pts[i] for i in sorted(keep)]
    if closed: out.append(out[0])
    return out


def build_world_outline():
    raw = json.loads(NATURAL_EARTH.read_text(encoding="utf-8"))
    countries = []
    for feature in raw.get("features", []):
        geom = feature.get("geometry") or {}
        kind, coords = geom.get("type"), geom.get("coordinates") or []
        if kind == "Polygon": polys = [coords]
        elif kind == "MultiPolygon": polys = coords
        else: continue
        outer_rings = []
        for poly in polys:
            if poly and len(poly[0]) >= 4:
                ring = simplify([[round(float(x), 4), round(float(y), 4)] for x, y, *_ in poly[0]])
                if len(ring) >= 4: outer_rings.append(ring)
        if outer_rings: countries.append(outer_rings)
    payload = {
        "schema": 1,
        "source": "Natural Earth 1:110m Admin 0 Countries",
        "sourceUrl": "https://www.naturalearthdata.com/downloads/110m-cultural-vectors/110m-admin-0-countries/",
        "license": "Public domain",
        "simplificationToleranceDegrees": 0.24,
        "land": countries,
    }
    target = OUT / "world-outline.json"
    target.write_text(json.dumps(payload, separators=(",", ":")), encoding="utf-8")
    print("world-outline", len(countries), "countries, bytes", target.stat().st_size)


def build_airports():
    countries = {}
    code_to_name = {}
    for row in csv.DictReader(COUNTRIES_CSV.open(encoding="utf-8-sig", newline="")):
        code, name = clean(row.get("code")).upper(), clean(row.get("name"))
        if code and name:
            countries[code] = name
            code_to_name[normal(name)] = (name, code)
    raw_country_codes = {k.upper() for k in countries}
    geo = json.loads(NATURAL_EARTH.read_text(encoding="utf-8"))
    areas, locate = country_locator(geo)
    for area in areas:
        if area["name"]:
            code_to_name.setdefault(normal(area["name"]), (area["name"], area["a2"] or ""))
        if area["a2"] and area["name"]:
            countries.setdefault(area["a2"], area["name"])

    con = duckdb.connect(":memory:")
    con.execute(f"CREATE VIEW osm AS SELECT * FROM read_parquet('{OVERTURE_PARQUET.as_posix()}')")
    con.execute(f"CREATE VIEW oa AS SELECT * FROM read_csv_auto('{AIRPORTS_CSV.as_posix()}', header=true, all_varchar=true)")
    query = """
    SELECT o.id AS osm_record_id, o.osm_type, o.osm_id, o.osm_url, o.osm_updated,
           o.class AS map_class, o.aeroway, o.name AS osm_name, o.name_en, o.icao AS osm_icao,
           o.iata AS osm_iata, o.faa, o.local_ref, o.ref, o.aerodrome_type, o.aerodrome,
           o.operator, o.operator_type, o.military, o.access, o.ele, o.disused, o.source_tags,
           o.geometry_kind, o.centroid_lon, o.centroid_lat, o.ourairports_id, o.ourairports_match,
           a.id AS oa_id, a.type AS oa_type, a.name AS oa_name, a.icao_code AS oa_icao,
           a.iata_code AS oa_iata, a.local_code AS oa_local, a.country_name AS oa_country_name,
           a.iso_country AS oa_country_code, a.latitude_deg AS oa_lat, a.longitude_deg AS oa_lon,
           a.elevation_ft AS oa_elevation_ft, a.scheduled_service AS oa_scheduled,
           a.municipality AS oa_municipality, a.score AS oa_score
    FROM osm o LEFT JOIN oa a ON try_cast(a.id AS BIGINT) = o.ourairports_id
    WHERE o.disused IS NULL OR lower(o.disused) NOT IN ('yes','true','1')
    """
    records = con.execute(query).fetchdf().to_dict("records")
    groups = {}
    civil_classes = {"international_airport", "regional_airport", "municipal_airport", "private_airport", "seaplane_airport"}
    for r in records:
        map_class = clean(r.get("map_class"))
        if map_class in {"heliport"}: continue
        oa_type = clean(r.get("oa_type"))
        if oa_type in {"closed_airport", "closed"}: continue
        tags = r.get("source_tags") or {}
        if not isinstance(tags, dict): tags = {}
        oa_lat = number(r.get("oa_lat"))
        oa_lon = number(r.get("oa_lon"))
        lat = oa_lat if oa_lat is not None else number(r.get("centroid_lat"))
        lon = oa_lon if oa_lon is not None else number(r.get("centroid_lon"))
        if lat is None or lon is None or not -90 <= lat <= 90 or not -180 <= lon <= 180: continue
        name = clean(r.get("oa_name") or r.get("name_en") or r.get("osm_name"))
        if not name: continue
        icao = clean(r.get("oa_icao") or r.get("osm_icao")).upper()
        iata = clean(r.get("oa_iata") or r.get("osm_iata")).upper()
        local = clean(r.get("oa_local") or r.get("local_ref") or r.get("faa") or r.get("ref"))
        country_code = clean(r.get("oa_country_code")).upper()
        if country_code not in raw_country_codes:
            tag_country = clean(tags.get("addr:country") or tags.get("is_in:country_code"))
            if len(tag_country) == 2 and tag_country.upper() in raw_country_codes:
                country_code = tag_country.upper()
            elif normal(tag_country) in code_to_name:
                _, found_code = code_to_name[normal(tag_country)]
                country_code = found_code if found_code in raw_country_codes else ""
        country = clean(r.get("oa_country_name")) or (countries.get(country_code) if country_code else "")
        if not country:
            country, found_code = locate(lon, lat)
            country_code = country_code or clean(found_code)
        if not country: continue

        sched = clean(r.get("oa_scheduled")).lower() in {"yes", "1", "true"}
        aer_type = clean(r.get("aerodrome_type")).lower()
        mil_tag = clean(r.get("military")).lower() == "airfield" or clean(r.get("operator_type")).lower() == "military" or "military" in aer_type or clean(tags.get("military")).lower() == "airfield"
        military = map_class == "military_airport" or mil_tag
        civil = map_class in civil_classes or sched or "public" in aer_type
        if not military and not civil: continue
        if military and civil: kind = "dual"
        elif military: kind = "military"
        else: kind = "civil"
        if clean(r.get("ourairports_match")) in {"icao", "iata", "faa", "local_code"}:
            point_quality = 3
        elif clean(r.get("geometry_kind")) == "point": point_quality = 2
        else: point_quality = 1
        # One key per source-matched aerodrome; otherwise prefer globally unique codes,
        # then Wikidata ID, then a name/location composite to merge OSM point+outline.
        if r.get("oa_id"):
            key = "OA:" + clean(r.get("oa_id"))
        elif icao:
            key = "ICAO:" + icao
        elif iata:
            key = "IATA:" + iata + ":" + country_code
        elif clean(r.get("source_tags", {}).get("wikidata") if isinstance(r.get("source_tags"), dict) else ""):
            key = "WD:" + clean(tags.get("wikidata"))
        else:
            key = "NAME:" + normal(name) + ":" + country + ":" + str(round(lat, 2)) + ":" + str(round(lon, 2))

        elev_ft = number(r.get("oa_elevation_ft"))
        elevation_source = "OurAirports" if elev_ft is not None else ""
        if elev_ft is None:
            elev_m = number(r.get("ele"))
            if elev_m is not None and -500 <= elev_m <= 12000:
                elev_ft = round(elev_m * 3.280839895)
                elevation_source = "OpenStreetMap"
        source_class = "Overture/OSM military_airport class" if map_class == "military_airport" else ("OpenStreetMap military tag" if mil_tag else "")
        if civil and not military:
            source_civil = "OurAirports scheduled-service record" if sched else "Overture civil airport class"
        elif civil:
            source_civil = "OurAirports scheduled-service record" if sched else "Overture civil airport class"
        else: source_civil = ""
        item = {
            "id": key,
            "name": name,
            "icao": icao or None,
            "iata": iata or None,
            "localCode": local or None,
            "country": country,
            "countryCode": country_code or None,
            "lat": round(lat, 6),
            "lon": round(lon, 6),
            "type": kind,
            "sourceClassification": {"civil": source_civil or None, "military": source_class or None},
            "militaryClassifiedInSource": bool(military),
            "sourceEditDate": clean(r.get("osm_updated"))[:10] or None,
            "fieldElevationFt": int(round(elev_ft)) if elev_ft is not None else None,
            "elevationSource": elevation_source or None,
            "facilityClass": map_class or None,
            "facilityType": oa_type or None,
            "scheduledService": sched,
            "populationScore": int(number(r.get("oa_score")) or 0),
            "osmUrl": clean(r.get("osm_url")) or None,
            "matchKind": clean(r.get("ourairports_match")) or None,
            "pointQuality": point_quality,
        }
        cur = groups.get(key)
        if cur is None:
            groups[key] = item
        else:
            old = cur
            types = {old["type"], kind}
            combined_type = "dual" if ("military" in types or "dual" in types) and ("civil" in types or "dual" in types) else ("military" if "military" in types or "dual" in types else "civil")
            military_source = old["sourceClassification"]["military"] or item["sourceClassification"]["military"]
            civil_source = old["sourceClassification"]["civil"] or item["sourceClassification"]["civil"]
            military_source_classified = old["militaryClassifiedInSource"] or item["militaryClassifiedInSource"]
            if old["pointQuality"] < item["pointQuality"]: old.update(item)
            old["type"] = combined_type
            old["sourceClassification"]["military"] = military_source
            old["sourceClassification"]["civil"] = civil_source
            old["militaryClassifiedInSource"] = military_source_classified

    airports = sorted(groups.values(), key=lambda a: (a["country"].casefold(), (a["icao"] or a["iata"] or a["name"]).casefold()))
    counts = {k: sum(1 for x in airports if x["type"] == k) for k in ("civil", "military", "dual")}
    fields = ["id", "name", "icao", "iata", "localCode", "country", "countryCode", "lat", "lon", "type", "militaryClassifiedInSource", "fieldElevationFt", "elevationSource", "scheduledService", "facilityClass", "sourceEditDate", "osmUrl", "matchKind"]
    payload = {
        "schema": 1,
        "fields": fields,
        "builtAt": "2026-12-29",
        "counts": counts,
        "recordCount": len(airports),
        "caveats": [
            "OurAirports and OpenStreetMap/Overture are public, community-maintained geodata, not operational aeronautical charts.",
            "Airport selection, coordinates, codes, classification, elevation, and whether a runway is open or access is authorized may be stale, incomplete, or wrong. Verify current official AIP/airport information before real-world use.",
            "A military classification means the source carries the relevant class/tag. It is not independent confirmation of current military status, access permission, or operational availability.",
            "Civil records are included only when the source has an explicit civil-class airport category or scheduled-service flag; the map is not an exhaustive civil-airfield register."
        ],
        "sources": [
            {"name": "OurAirports airports.csv, downloaded 2026-12-29", "url": "https://ourairports.com/data/", "fieldUrl": "https://ourairports.com/help/data-dictionary.html", "license": "Public domain", "role": "airport names, codes, country names, coordinates, field elevation, scheduled-service flags"},
            {"name": "OpenStreetMap aerodromes via Overture Maps base theme 2026-11-18.0", "url": "https://data.source.coop/portolan-mirrors/global-airports-catalog/openstreetmap/osm-aerodromes/README.md", "license": "ODbL 1.0", "role": "civil and military classification tags; supplementary codes, names, coordinates and elevation"},
            {"name": "Natural Earth 1:110m Admin 0 Countries", "url": "https://www.naturalearthdata.com/downloads/110m-cultural-vectors/110m-admin-0-countries/", "license": "Public domain", "role": "world map coastline outlines and country fallback for airport coordinates"}
        ],
        "airports": [[a.get(field) for field in fields] for a in airports]
    }
    target = OUT / "airports.json"
    target.write_text(json.dumps(payload, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
    print("airports", len(airports), "counts", counts, "bytes", target.stat().st_size)
    print("with_codes", sum(bool(a["icao"] or a["iata"] or a["localCode"]) for a in airports),
          "countryCodes", sum(bool(a["countryCode"]) for a in airports),
          "elevations", sum(a["fieldElevationFt"] is not None for a in airports),
          "militarySourceClassified", sum(a["militaryClassifiedInSource"] for a in airports))
    print("country sample", [(a["name"], a["country"], a["countryCode"], a["type"], a["fieldElevationFt"]) for a in airports[:5]])

if __name__ == "__main__":
    build_airports()
    build_world_outline()
