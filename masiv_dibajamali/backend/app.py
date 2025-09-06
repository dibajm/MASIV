from __future__ import annotations

import math
import os
import re
from typing import Any, Dict, List, Optional, Tuple

import requests
from fastapi import Depends, FastAPI, HTTPException, Query
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel
from sqlmodel import Session, select

from db import get_session, init_db
from models import Project

# -----------------------------------------------------------------------------
# FastAPI setup
# -----------------------------------------------------------------------------

app = FastAPI(title="MASIV Local API", version="1.0.0")

# Allow file:// origins and localhost pages to call this API
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],  
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.on_event("startup")
def _startup() -> None:
    init_db()


# -----------------------------------------------------------------------------
# Small helpers
# -----------------------------------------------------------------------------

def _bbox_ok(north: float, south: float, west: float, east: float) -> bool:
    return south < north and west < east and abs(north - south) <= 1.0 and abs(east - west) <= 1.0


def _parse_height_to_meters(val: Optional[str], levels: Optional[str]) -> Optional[float]:
    """Parse OSM 'height' tag or 'building:levels' into meters if possible."""
    if val:
        # Accept things like "50", "50m", "150 ft", "150ft", "49.5 m", etc.
        m = re.search(r"([0-9]*\.?[0-9]+)\s*(m|meter|meters|ft|feet)?", val, re.IGNORECASE)
        if m:
            num = float(m.group(1))
            unit = (m.group(2) or "m").lower()
            if unit in ("ft", "feet"):
                return num * 0.3048
            else:
                return num
    if levels:
        try:
            return float(levels) * 3.2  # rough default per-floor height
        except ValueError:
            pass
    return None


def _meters_to_feet(m: Optional[float]) -> Optional[float]:
    return None if m is None else (m * 3.28084)


def _ring(coords: List[List[float]]) -> List[List[float]]:
    """Ensure polygon ring is closed."""
    if not coords:
        return coords
    if coords[0] != coords[-1]:
        coords = coords + [coords[0]]
    return coords


def _fetch_osm_buildings(north: float, south: float, west: float, east: float) -> Dict[str, Any]:
    """
    Use Overpass to get building footprints within bbox.
    Returns a GeoJSON FeatureCollection of simple Polygon/LineString features.
    """
    if not _bbox_ok(north, south, west, east):
        raise HTTPException(status_code=400, detail="Invalid or too-large bbox.")

    overpass_url = os.environ.get("OVERPASS_URL", "https://overpass-api.de/api/interpreter")

    query = f"""
    [out:json][timeout:25];
    (
      way["building"]({south},{west},{north},{east});
      relation["building"]({south},{west},{north},{east});
    );
    out tags geom;
    """
    try:
        resp = requests.post(overpass_url, data={"data": query}, timeout=40)
        resp.raise_for_status()
        data = resp.json()
    except Exception as e:
        raise HTTPException(status_code=502, detail=f"Overpass error: {e}")

    features: List[Dict[str, Any]] = []
    for el in data.get("elements", []):
        tags = el.get("tags", {})
        eid = f"{el.get('type')}/{el.get('id')}"
        geom = el.get("geometry")  # list of {lat, lon}

        # We only build simple polygons/lines for 'way' with geometry present
        if not geom:
            continue

        coords = [[pt["lon"], pt["lat"]] for pt in geom if "lon" in pt and "lat" in pt]

        # If the way is closed, treat as polygon; otherwise a footprint line
        is_polygon = len(coords) >= 4 and coords[0] == coords[-1]
        if is_polygon:
            geometry = {"type": "Polygon", "coordinates": [_ring(coords)]}
        else:
            # Close it if it seems like a near-closed outline
            if len(coords) >= 3 and coords[0] != coords[-1] and (coords[0][0] != coords[-1][0] or coords[0][1] != coords[-1][1]):
                pass
            geometry = {"type": "LineString", "coordinates": coords}

        meters = _parse_height_to_meters(tags.get("height"), tags.get("building:levels"))
        feet = _meters_to_feet(meters)
        props = {
            "id": eid,  # used by index.html for dimming
            "name": tags.get("name"),
            "building": tags.get("building"),
            "height_m": meters,
            "height_ft": feet,
            "levels": tags.get("building:levels"),
        }

        features.append({"type": "Feature", "id": eid, "properties": props, "geometry": geometry})

    return {"type": "FeatureCollection", "features": features}


# -----------------------------------------------------------------------------
# Schemas
# -----------------------------------------------------------------------------

class BBox(BaseModel):
    north: float
    south: float
    west: float
    east: float


class LLMFilterRequest(BaseModel):
    text: str
    layer: str = "buildings"
    bbox: BBox


# -----------------------------------------------------------------------------
# Routes
# -----------------------------------------------------------------------------

@app.get("/api/health")
def health() -> Dict[str, str]:
    return {"status": "ok"}


@app.get("/api/buildings")
def get_buildings(
    north: float = Query(...),
    south: float = Query(...),
    west: float = Query(...),
    east: float = Query(...),
) -> Dict[str, Any]:
    """
    Returns OSM building footprints for bbox as GeoJSON FeatureCollection.
    """
    return _fetch_osm_buildings(north, south, west, east)


@app.get("/api/zoning")
def get_zoning(
    north: float = Query(...),
    south: float = Query(...),
    west: float = Query(...),
    east: float = Query(...),
) -> Dict[str, Any]:
    """
    Placeholder zoning layer. Returns empty feature collection for now.
    (Your city zoning WFS/ArcGIS endpoint can be proxied here later.)
    """
    return {"type": "FeatureCollection", "features": []}


@app.get("/api/assessments")
def get_assessments(
    north: float = Query(...),
    south: float = Query(...),
    west: float = Query(...),
    east: float = Query(...),
) -> Dict[str, Any]:
    """
    Placeholder property assessment layer. Returns empty feature collection for now.
    """
    return {"type": "FeatureCollection", "features": []}


@app.post("/api/llm_filter")
def llm_filter(req: LLMFilterRequest) -> Dict[str, Any]:
    """
    Extremely small, local 'LLM-like' filter that only understands height conditions.
    Examples it supports:
      - "height > 120 ft"
      - "over 40m"
      - "under 30 m"
      - "height between 100 and 150 ft"
    It fetches buildings for the given bbox and returns matching ids.
    """
    text = req.text.lower()

    # Handle "between A and B (m|ft)"
    m_between = re.search(
        r"between\s+([0-9]*\.?[0-9]+)\s*(m|meter|meters|ft|feet)?\s+and\s+([0-9]*\.?[0-9]+)\s*(m|meter|meters|ft|feet)?",
        text,
    )
    if m_between:
        a_val, a_unit, b_val, b_unit = m_between.groups()
        a = float(a_val)
        b = float(b_val)
        # default to meters if units not specified; convert both to feet for comparison
        a_ft = a * 3.28084 if (a_unit or "m").startswith("m") else a
        b_ft = b * 3.28084 if (b_unit or "m").startswith("m") else b
        lo, hi = sorted((a_ft, b_ft))
        comp = ("between", lo, hi)
    else:
        # Handle "over/under/greater/less" or symbols
        sym = re.search(r"(>=|<=|>|<)", text)
        word = re.search(r"(over|greater than|at least|under|less than|at most|taller than|shorter than)", text)
        num = re.search(r"([0-9]*\.?[0-9]+)\s*(m|meter|meters|ft|feet)?", text)
        comp: Tuple[str, float, Optional[float]]
        if sym and num:
            n = float(num.group(1))
            n_ft = n * 3.28084 if (num.group(2) or "m").startswith("m") else n
            comp = (sym.group(1), n_ft, None)
        elif word and num:
            n = float(num.group(1))
            n_ft = n * 3.28084 if (num.group(2) or "m").startswith("m") else n
            w = word.group(1)
            if w in ("over", "greater than", "at least", "taller than"):
                comp = (">=", n_ft, None)
            else:
                comp = ("<=", n_ft, None)
        else:
            comp = ("all", 0.0, None)

    fc = _fetch_osm_buildings(req.bbox.north, req.bbox.south, req.bbox.west, req.bbox.east)
    ids: List[str] = []
    for feat in fc.get("features", []):
        ft = feat.get("properties", {}).get("height_ft")
        if ft is None:
            continue
        op, a, b = comp
        ok = False
        if op == "between":
            ok = (a <= ft <= (b or a))
        elif op == "all":
            ok = True
        elif op == ">":
            ok = ft > a
        elif op == ">=":
            ok = ft >= a
        elif op == "<":
            ok = ft < a
        elif op == "<=":
            ok = ft <= a
        if ok:
            ids.append(str(feat.get("properties", {}).get("id")))
    return {"ids": ids, "count": len(ids), "explanation": "height-only rule-based filter"}


# -------------------- Project save/load/list --------------------

class SaveProjectIn(BaseModel):
    name: str
    payload: Dict[str, Any]


@app.post("/api/save_project")
def save_project(payload: SaveProjectIn, session: Session = Depends(get_session)) -> Dict[str, Any]:
    p = Project(name=payload.name, payload=payload.payload)
    session.add(p)
    session.commit()
    session.refresh(p)
    return {"id": p.id, "created_at": p.created_at.isoformat()}


@app.get("/api/list_projects")
def list_projects(session: Session = Depends(get_session)) -> List[Dict[str, Any]]:
    rows = session.exec(select(Project).order_by(Project.created_at.desc())).all()
    return [{"id": r.id, "name": r.name, "created_at": r.created_at.isoformat()} for r in rows]


@app.get("/api/load_project")
def load_project(id: int = Query(...), session: Session = Depends(get_session)) -> Dict[str, Any]:
    p = session.get(Project, id)
    if not p:
        raise HTTPException(status_code=404, detail="Project not found")
    return {"id": p.id, "name": p.name, "payload": p.payload, "created_at": p.created_at.isoformat()}
