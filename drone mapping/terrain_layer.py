"""Render an elevation overview in the same Web Mercator extent as the imagery."""
import math
from concurrent.futures import ThreadPoolExecutor
from functools import lru_cache

import numpy as np
from PIL import Image

from satellite_map import geographic, map_bounds, read_image


@lru_cache(maxsize=32)
def terrain_tile(zoom, col, row):
    url = f"https://s3.amazonaws.com/elevation-tiles-prod/terrarium/{zoom}/{col}/{row}.png"
    rgba = np.asarray(read_image(url, (256, 256)), dtype=np.float32)
    height = rgba[:, :, 0]*256 + rgba[:, :, 1] + rgba[:, :, 2]/256 - 32768
    height[(rgba[:, :, 3] == 0) | (height <= -32768)] = np.nan
    return height


def relief(heights, spacing):
    valid = np.isfinite(heights)
    if not valid.any():
        raise ValueError("No terrain data in this area.")
    low, high = float(heights[valid].min()), float(heights[valid].max())
    # Fixed northwest illumination. Avoid cliffs at missing-data edges.
    dy, dx = np.gradient(heights, spacing)
    # Raster rows increase southward; both east-rising and south-rising slopes face northwest.
    light = (0.5*dx + 0.5*dy + math.sqrt(0.5)) / np.sqrt(1 + dx*dx + dy*dy)
    shade = np.nan_to_num(light, nan=math.sqrt(0.5)).clip(0, 1)
    level = (np.where(valid, heights, low)-low)/max(high-low, 25)
    low_color, high_color = np.array([86, 151, 137]), np.array([244, 218, 158])
    colors = (low_color + level[:, :, None]*(high_color-low_color)) * (0.58 + 0.55*shade[:, :, None])
    interval = next(i for i in (10, 25, 50, 100, 250, 500, 1000, 2500) if (high-low)/i <= 25)
    bands = np.floor(heights/interval)
    lines = np.zeros(heights.shape, dtype=bool)
    lines[:, 1:] |= valid[:, 1:] & valid[:, :-1] & (bands[:, 1:] != bands[:, :-1])
    lines[1:, :] |= valid[1:, :] & valid[:-1, :] & (bands[1:, :] != bands[:-1, :])
    colors[lines] *= 0.43
    colors[~valid] = (48, 54, 58)
    # Use a stronger overlay for contour ink than for the relief beneath it.
    # Fully transparent missing cells reveal the underlying photograph.
    image = Image.fromarray(colors.clip(0, 255).astype("uint8"))
    image.putalpha(Image.fromarray(np.where(valid, np.where(lines, 218, 92), 0).astype("uint8")))
    return image, f"{low:.0f}–{high:.0f} m · Contours {interval} m"


def terrain_overview(area, size):
    return terrain_view(map_bounds(*area, wrap=True), size)


def terrain_view(bounds, size):
    west, south, east, north = bounds
    world = 2 * math.pi * 6378137
    zoom = max(0, min(14, math.floor(math.log2(640*world/(256*(east-west))))))
    count = 2**zoom
    scale = count*256/world
    x, y = (west+world/2)*scale, (world/2-north)*scale
    width, height = (east-west)*scale, (north-south)*scale
    first_x, first_y = math.floor(x/256), math.floor(y/256)
    last_x, last_y = math.ceil((x+width)/256), math.ceil((y+height)/256)
    grid = np.full(((last_y-first_y)*256, (last_x-first_x)*256), np.nan, dtype=np.float32)
    with ThreadPoolExecutor(max_workers=4) as pool:
        jobs = [(col, row, pool.submit(terrain_tile, zoom, col % count, row))
                for row in range(first_y, last_y) if 0 <= row < count
                for col in range(first_x, last_x)]
        for col, row, result in jobs:
            left, top = (col-first_x)*256, (row-first_y)*256
            grid[top:top+256, left:left+256] = result.result()
    left, top = x-first_x*256, y-first_y*256
    box = (left, top, min(grid.shape[1], left+width), min(grid.shape[0], top+height))
    native_size = (max(2, round(width)), max(2, round(height)))
    clipped = Image.fromarray(grid).resize(native_size, Image.Resampling.BILINEAR, box)
    latitude, _ = geographic((west+east)/2, (south+north)/2)
    spacing = (east-west)*math.cos(math.radians(latitude))/native_size[0]
    raster, legend = relief(np.asarray(clipped), spacing)
    # Resample color and opacity separately: PIL normally premultiplies RGBA, which
    # would pull the high-opacity contour ink into adjacent low-opacity pixels.
    resized = raster.convert("RGB").resize(size, Image.Resampling.BILINEAR)
    resized.putalpha(raster.getchannel("A").resize(size, Image.Resampling.BILINEAR))
    return resized, legend
