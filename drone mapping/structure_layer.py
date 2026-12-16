"""Read OpenStreetMap linework for visual inspection on a small map."""
import json
import math
from functools import lru_cache
from urllib.parse import urlencode
from urllib.request import Request, urlopen
from urllib.error import HTTPError

from PIL import ImageDraw

from satellite_map import geographic, mercator


COLORS = {"building": "#ffcf6c", "road": "#e8edf2", "waterway": "#4cdeff"}


def read_ways(query):
    suffix = "/api/interpreter?" + urlencode({"data": query})
    for host in ("overpass-api.de", "overpass.private.coffee"):
        request = Request("https://" + host + suffix, headers={"User-Agent": "WaypointMapStudio/1.0 (desktop cartography)"})
        try:
            with urlopen(request, timeout=26) as response:
                raw = response.read(12_000_001)
            break
        except OSError as error:
            if host == "overpass.private.coffee" or isinstance(error, HTTPError) and error.code < 500:
                raise
    if len(raw) > 12_000_000:
        raise ValueError("Area too detailed. Zoom in and retry.")
    data = json.loads(raw)
    if data.get("remark") or not isinstance(data.get("elements"), list):
        raise ValueError("The map service could not finish this area. Zoom in or retry.")
    return data["elements"]


@lru_cache(maxsize=3)
def fetch_structures(bounds, detailed):
    west, south, east, north = bounds
    lat_min, lon_min = geographic(west, south)
    lat_max, lon_max = geographic(east, north)
    filters = (['["building"]["building"!="no"]', '["highway"~"^(motorway|trunk|primary|secondary|tertiary|residential|unclassified|service|living_street)$"]',
                '["waterway"~"^(river|canal|stream)$"]'] if detailed else
               ['["highway"~"^(motorway|trunk|primary)$"]', '["waterway"="river"]'])
    ranges = [(lon_min, lon_max)] if lon_min < lon_max else [(lon_min, 180), (-180, lon_max)]
    ways = {}
    for lo, hi in ranges:
        bbox = f"{lat_min:.7f},{lo:.7f},{lat_max:.7f},{hi:.7f}"
        query = "[out:json][timeout:18];(" + "".join(f"way{f}({bbox});" for f in filters) + f");out tags geom({bbox});"
        for way in read_ways(query):
            tags = way.get("tags", {})
            kind = "building" if "building" in tags else ("road" if "highway" in tags else "waterway")
            part = []
            for node in [*way.get("geometry", []), None]:
                if node is None:
                    if len(part) >= 2:
                        ways.setdefault((way["id"], kind), []).append(part)
                    part = []
                else:
                    x, y = mercator(node["lat"], node["lon"])
                    period = 2*math.pi*6378137
                    x += round(((west+east)/2-x)/period)*period
                    part.append((x, y))
    return ways


def draw_structures(image, ways, bounds):
    west, south, east, north = bounds
    sx, sy = image.width/(east-west), image.height/(north-south)
    draw = ImageDraw.Draw(image)
    for (_, kind), parts in ways.items():
        for part in parts:
            points = [((x-west)*sx, (north-y)*sy) for x, y in part]
            draw.line(points, fill="#273342", width=3)
            draw.line(points, fill=COLORS[kind], width=1)
