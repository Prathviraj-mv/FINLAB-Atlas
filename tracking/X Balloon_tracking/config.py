from __future__ import annotations

from dataclasses import dataclass, replace


@dataclass(frozen=True)
class AppConfig:
    # Index 1 deliberately avoids silently falling back to the usual built-in camera (index 0).
    camera_index: int = 1
    width: int = 1280
    height: int = 720
    fps: int = 30
    horizontal_fov_deg: float = 70.0
    vertical_fov_deg: float = 43.0
    min_area_px: float = 80.0
    min_circularity: float = 0.42
    smoothing_alpha: float = 0.35
    max_lost_frames: int = 8
    max_position_jump_px: float = 320.0


DEFAULT_CONFIG = AppConfig()


def with_camera_index(camera_index: int) -> AppConfig:
    return replace(DEFAULT_CONFIG, camera_index=camera_index)
