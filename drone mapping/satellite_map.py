"""Fetch attributed online basemaps for desktop inspection."""
import io
import math
import urllib.parse
import urllib.request

from PIL import Image
from dataclasses import dataclass


CREDIT = ("EOxCloudless https://cloudless.eox.at by EOX IT Services GmbH "
          "(Contains modified Copernicus Sentinel data 2023)")
LICENSE = "CC BY-NC-SA 4.0 | https://creativecommons.org/licenses/by-nc-sa/4.0/"


@dataclass(frozen=True)
class MapSource:
    name: str
    credit: str
    resolution: str


EOX = MapSource("Sentinel-2, 2023", CREDIT + " · CC BY-NC-SA 4.0", "10 m source")
NAIP = MapSource("US aerial imagery", "USGS / USDA · The National Map, NAIP orthoimagery",
                 "typically 0.6 m source; varies by location")


def geographic(east, north):
    lon = math.degrees(east / 6378137)
    return math.degrees(math.atan(math.sinh(north / 6378137))), (lon + 180) % 360 - 180


def mercator(latitude, longitude):
    radius = 6378137
    return radius * math.radians(longitude), radius * math.asinh(math.tan(math.radians(latitude)))


def map_bounds(latitude, longitude, width_km, *, wrap=False):
    limit = 85 if wrap else 80
    if not (-limit <= latitude <= limit and -180 <= longitude <= 180 and 2 <= width_km <= 100):
        raise ValueError(f"Use latitude -{limit} to {limit}, longitude -180 to 180 and width 2 to 100 km.")
    radius = 6378137
    lat = math.radians(latitude)
    east, north = mercator(latitude, longitude)
    half_w = width_km * 500 / math.cos(lat)
    half_h = half_w * 640 / 960
    if abs(north) + half_h > math.pi * radius:
        raise ValueError("This area extends beyond Web Mercator coverage. Reduce the width or move the centre.")
    if not wrap and abs(east) + half_w > math.pi * radius:
        raise ValueError("Choose a view that does not cross the international date line.")
    return east-half_w, north-half_h, east+half_w, north+half_h


def read_image(url, size):
    with urllib.request.urlopen(url, timeout=20) as response:
        if not response.headers.get_content_type().startswith("image/"):
            raise ValueError("The imagery service returned no map.")
        with Image.open(io.BytesIO(response.read())) as source:
            if source.size != size:
                raise ValueError("Unexpected map image dimensions.")
            return source.convert("RGBA")


def online_view(bounds, size=(1536, 1024)):
    west, south, east, north = bounds
    limit = math.pi * 6378137
    if west >= limit or east <= -limit:
        shift = -2 * limit if west >= limit else 2 * limit
        return online_view((west+shift, south, east+shift, north), size)
    if west < -limit or east > limit:
        seam = -limit if west < -limit else limit
        offset = 2 * limit if seam < 0 else -2 * limit
        split = round((seam-west)/(east-west)*size[0])
        pieces = [(west + (offset if seam < 0 else 0), seam + (offset if seam < 0 else 0), split),
                  (seam + (offset if seam > 0 else 0), east + (offset if seam > 0 else 0), size[0]-split)]
        mosaic = Image.new("RGBA", size)
        xpos = 0
        for start, end, width in pieces:
            if width:
                mosaic.paste(fetch_wms((start,south,end,north), (width,size[1]), alpha=True), (xpos,0))
                xpos += width
        if not mosaic.getchannel("A").getbbox():
            raise ValueError("No satellite coverage for this view.")
        return mosaic.convert("RGB"), EOX
    lat, lon = geographic((west+east)/2, (south+north)/2)
    if 24 <= lat <= 50 and -125 <= lon <= -66:
        params = dict(bbox=",".join(map(str, bounds)), bboxSR=3857, imageSR=3857,
                      size=",".join(map(str, size)), format="png32", f="image",
                      adjustAspectRatio="false", bandIds="0,1,2")
        url = "https://imagery.nationalmap.gov/arcgis/rest/services/USGSNAIPImagery/ImageServer/exportImage?"
        try:
            aerial = read_image(url + urllib.parse.urlencode(params), size)
            if aerial.getchannel("A").getextrema()[0] == 255:
                return aerial.convert("RGB"), NAIP
        except (OSError, ValueError):
            pass  # The global mosaic can also serve views outside NAIP coverage.
    image = fetch_wms(bounds, size, alpha=True)
    if not image.getchannel("A").getbbox():
        raise ValueError("No satellite coverage for this view. Choose a different area.")
    return image.convert("RGB"), EOX


def fetch_wms(bounds, size=(960, 640), *, alpha=False):
    params = dict(service="WMS", request="GetMap", version="1.1.1",
                  layers="s2cloudless-2023_3857", styles="", srs="EPSG:3857",
                  transparent="TRUE" if alpha else "FALSE",
                  bbox=",".join(map(str, bounds)), width=size[0], height=size[1], format="image/png")
    url = "https://tiles.maps.eox.at/wms?" + urllib.parse.urlencode(params)
    image = read_image(url, size)
    return image if alpha else image.convert("RGB")
