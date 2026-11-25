"""Map data, captured once during the run so the printed report can draw where the rivals are
(print plan item 4a, added 2026-11-23).

After the rival search, this fetches OpenStreetMap roads, water, parks and rail for the area
around the rivals (and the founder's site, when the brief names one place) from the public
Overpass API, and keeps it in the run. The printed report draws only from what is kept, so
printing the same run twice draws the same map, offline.

It is a section only to have a place in the run's record: no writer reads it, the composing
pass does not receive it, and the report never shows it as a section. It never fails a run:
no rivals, no network or a busy server leave it unavailable, and the map is left out.
"""
from __future__ import annotations

import math
import time
from typing import Any

from .analysis import base

KEY = "site_map"
LABEL = "Map data"
OVERPASS = "https://overpass-api.de/api/interpreter"
ATTRIBUTION = "Map data © OpenStreetMap contributors (ODbL)"
USER_AGENT = "CastorResearch-report-maps/1.0 (castor-advisory.com)"
MARGIN = 1.25        # the map's half-width as a multiple of the farthest point from its centre
MIN_HALF_KM = 0.9    # never tighter than this
MAX_HALF_KM = 6.0    # never wider: rivals farther out fall off the edge
WIDE_KM = 2.5        # past this half-width, small streets are left out (they print as noise)
TRIES = 3            # Overpass is a shared public server: a busy answer is retried, then given up
#: The road classes kept, and the smaller ones dropped on a wide map.
MAJOR_ROADS = "motorway|trunk|primary|secondary|tertiary"
MINOR_ROADS = "unclassified|residential|living_street|pedestrian"


def extent(points: list[tuple[float, float]]) -> tuple[dict, float]:
    """The map's centre and half-width in km: every point in view, with a margin."""
    lat0 = (min(p[0] for p in points) + max(p[0] for p in points)) / 2
    lng0 = (min(p[1] for p in points) + max(p[1] for p in points)) / 2
    kx = 111.32 * math.cos(math.radians(lat0))
    far = max(max(abs(p[1] - lng0) * kx, abs(p[0] - lat0) * 110.57) for p in points)
    return {"lat": round(lat0, 6), "lng": round(lng0, 6)}, round(min(MAX_HALF_KM, max(MIN_HALF_KM, far * MARGIN)), 3)


def bbox(centre: dict, half: float) -> tuple[float, float, float, float]:
    dlat = half / 110.57
    dlng = half / (111.32 * math.cos(math.radians(centre["lat"])))
    return centre["lat"] - dlat, centre["lng"] - dlng, centre["lat"] + dlat, centre["lng"] + dlng


def query(box: tuple[float, float, float, float], wide: bool) -> str:
    b = ",".join(f"{v:.5f}" for v in box)
    roads = MAJOR_ROADS if wide else f"{MAJOR_ROADS}|{MINOR_ROADS}"
    return (f'[out:json][timeout:90];(way["highway"~"^({roads})$"]({b});way["natural"="water"]({b});'
            f'way["waterway"~"^(river|canal|riverbank)$"]({b});relation["natural"="water"]({b});'
            f'way["leisure"~"^(park|garden)$"]({b});way["landuse"~"^(grass|forest|recreation_ground|cemetery)$"]({b});'
            f'way["railway"="rail"]({b}););out geom;')


def slim(payload: Any) -> list[dict]:
    """What the map draws: a kind and the coordinates, rounded to about a metre."""
    out = []
    for el in (payload or {}).get("elements") or []:
        tags = el.get("tags") or {}
        if "highway" in tags:
            kind = "road_" + str(tags["highway"])
        elif tags.get("natural") == "water" or tags.get("waterway") == "riverbank":
            kind = "water"
        elif "waterway" in tags:
            kind = "river"
        elif tags.get("railway") == "rail":
            kind = "rail"
        else:
            kind = "green"
        rings = []
        if el.get("type") == "way" and el.get("geometry"):
            rings.append(el["geometry"])
        elif el.get("type") == "relation":
            rings += [m["geometry"] for m in el.get("members") or [] if m.get("role") == "outer" and m.get("geometry")]
        for ring in rings:
            pts = [[round(p["lat"], 5), round(p["lon"], 5)] for p in ring if "lat" in p and "lon" in p]
            if len(pts) >= 2:
                out.append({"kind": kind, "pts": pts})
    return out


def _unavailable(reason: str) -> dict:
    return _envelope({"available": False, "reason": reason})


def _envelope(data: dict) -> dict:
    return {"title": LABEL, "narrative": "", "findings": [], "assumptions": [], "uncertainties": [],
            "metrics": {}, "data": data}


def produce(context: dict, *, session=None, sleep=time.sleep) -> dict:
    """The map data for the rivals the search found, or an unavailable record saying why."""
    cc = ((context.get("competitor_count") or {}).get("data") or {})
    rivals = [r for r in cc.get("competitors") or [] if isinstance(r.get("lat"), (int, float))
              and isinstance(r.get("lng"), (int, float))]
    site = cc.get("site") if isinstance(cc.get("site"), dict) else None
    points = [(r["lat"], r["lng"]) for r in rivals] + ([(site["lat"], site["lng"])] if site else [])
    if len(points) < 2:
        return _unavailable("fewer than two places to map")
    centre, half = extent(points)
    box = bbox(centre, half)
    last = ""
    for attempt in range(TRIES):
        try:
            payload = base.http_json("POST", OVERPASS, form={"data": query(box, half > WIDE_KM)},
                                     headers={"User-Agent": USER_AGENT}, timeout=100, session=session)
            features = slim(payload)
            return _envelope({"available": True, "centre": centre, "half_km": half,
                              "areas": str(cc.get("location") or ""), "attribution": ATTRIBUTION,
                              "features": features})
        except base.AnalysisError as exc:
            last = str(exc)
            if attempt < TRIES - 1:
                sleep(20 * (attempt + 1))
        except Exception as exc:  # map data is optional: nothing here may fail the run
            last = type(exc).__name__
            break
    return _unavailable(f"the map server did not answer ({last})")


def validate(value: Any) -> None:
    if not isinstance(value, dict) or not isinstance(value.get("data"), dict):
        raise ValueError("the map data section needs its data")
    data = value["data"]
    if not isinstance(data.get("available"), bool):
        raise ValueError("the map data must say whether it is available")
    if data["available"]:
        if not isinstance(data.get("features"), list) or not isinstance(data.get("half_km"), (int, float)):
            raise ValueError("available map data needs its features and half-width")
        for f in data["features"]:
            if not isinstance(f, dict) or not isinstance(f.get("kind"), str) or not isinstance(f.get("pts"), list):
                raise ValueError("each map feature needs a kind and its points")
