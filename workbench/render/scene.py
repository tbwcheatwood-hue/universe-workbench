"""Scene construction: double-precision positions and camera-relative offsets.

Positions are computed and kept in metres as Python floats.  The renderer only
receives offsets from the focus, and the camera only receives offsets from the
eye.  Switching scale changes the offset smoothly; the focus stays fixed, so
the selected object does not jump at the origin.
"""
from __future__ import annotations

from dataclasses import dataclass
import math

from workbench import ephemeris
from workbench.catalog import Catalog, ObjectRecord
from workbench.engine_math import add, length, mul, sub
from workbench.units import AU_M, BODY_RADIUS_KM, km_to_m

SCALE_COMPRESSION_M = 1.0e11   # 0.67 AU: distances below this barely change
DEEP_SCALE_M = 1.0e16
LOD_TABLE = ((6.0, 16, 24), (26.0, 28, 44), (1e9, 48, 96))
PLANET_ORDER = ("sun", "mercury", "venus", "earth", "moon", "mars",
                "jupiter", "saturn", "uranus", "neptune")
DEFAULT_COLORS = {
    "sun": "#ffbe65", "mercury": "#a6a0a5", "venus": "#dab384",
    "earth": "#4f8fdf", "moon": "#c9cfda", "mars": "#f68e67",
    "jupiter": "#eac293", "saturn": "#f1d09a", "uranus": "#85dedb",
    "neptune": "#6289ec",
}


@dataclass(frozen=True)
class RenderBody:
    id: str
    name: str
    kind: str
    position_m: tuple[float, float, float]
    radius_m: float
    color: tuple[float, float, float]
    texture: str | None = None
    night_map: bool = False
    group: str = "Solar System"


def rgb(code: str) -> tuple[float, float, float]:
    text = str(code).lstrip("#")
    if len(text) == 3:
        text = "".join(c * 2 for c in text)
    try:
        return tuple(int(text[i:i + 2], 16) / 255.0 for i in (0, 2, 4))
    except (ValueError, IndexError):
        return (0.62, 0.72, 0.9)


def to_world(vector: tuple[float, float, float]) -> tuple[float, float, float]:
    """Map J2000 ecliptic/ICRS (x, y, z) to a Y-up scene.

    The source frames use z as the pole.  The camera uses +Y as screen-up, so
    the ecliptic becomes the horizontal x-z plane.  This is a fixed rotation;
    it does not change any physical value.
    """
    return (vector[0], vector[2], -vector[1])


def compress(offset: tuple[float, float, float], length_m: float = SCALE_COMPRESSION_M):
    """Log-compress a focus-relative offset while keeping its direction."""
    r = length(offset)
    if r <= 0.0:
        return (0.0, 0.0, 0.0)
    compressed = length_m * math.log1p(r / length_m)
    factor = compressed / r
    return (offset[0] * factor, offset[1] * factor, offset[2] * factor)


def relative(position_m, focus_m, scale: str = "physical", blend: float = 0.0):
    """Focus-relative scene offset.  blend 0 = physical, 1 = exploration."""
    offset = sub(position_m, focus_m)
    blend = max(0.0, min(1.0, float(blend)))
    # The blend, not the label, owns the geometry.  If the label changed first
    # the scene would snap for one frame before the blend caught up.
    if blend <= 0.0:
        return offset
    compressed = compress(offset)
    return (offset[0] + (compressed[0] - offset[0]) * blend,
            offset[1] + (compressed[1] - offset[1]) * blend,
            offset[2] + (compressed[2] - offset[2]) * blend)


def solar_bodies(jd_tdb: float, catalog: Catalog | None = None) -> list[RenderBody]:
    """Heliocentric positions for the ten modelled bodies, in metres."""
    bodies: list[RenderBody] = []
    for ident in PLANET_ORDER:
        position = to_world(tuple(value * AU_M for value in ephemeris.heliocentric_au(ident, jd_tdb)))
        record = catalog.by_id.get(ident) if catalog else None
        radius = km_to_m(record.radius_km if record and record.radius_km else BODY_RADIUS_KM[ident])
        kind = "star" if ident == "sun" else ("moon" if ident == "moon" else "planet")
        bodies.append(RenderBody(
            id=ident,
            name=record.name if record else ident.title(),
            kind=kind,
            position_m=position,
            radius_m=radius,
            color=rgb(record.color if record else DEFAULT_COLORS[ident]),
            texture=record.texture if record else None,
            night_map=ident == "earth",
            group="Solar System",
        ))
    return bodies


def planet_orbit_m(name: str, jd_tdb: float, samples: int = 160) -> list[tuple[float, float, float]]:
    return [to_world(tuple(value * AU_M for value in point))
            for point in ephemeris.orbit_au(name, jd_tdb, samples)]


def deep_position(record: ObjectRecord) -> tuple[float, float, float]:
    """Compressed display position for a deep-sky direction.

    Direction is the true ICRS direction.  Radius is a display compression, not
    a measured three-dimensional position.
    """
    if record.ra_deg is None or record.dec_deg is None:
        raise ValueError(f"{record.id} has no sky direction in the pinned slice.")
    ra = math.radians(record.ra_deg)
    dec = math.radians(record.dec_deg)
    unit = to_world((math.cos(dec) * math.cos(ra), math.cos(dec) * math.sin(ra), math.sin(dec)))
    distance = max(0.0, float(record.distance_ly or 0.0))
    radius = DEEP_SCALE_M * math.log1p(distance / 10.0)
    return mul(unit, radius)


def lod_for_screen_radius(screen_px: float) -> tuple[int, int]:
    radius = max(0.0, float(screen_px))
    for limit, rings, sectors in LOD_TABLE:
        if radius <= limit:
            return rings, sectors
    return LOD_TABLE[-1][1], LOD_TABLE[-1][2]


def star_point_size(brightness: float) -> float:
    """Point size in pixels; always clamped so a distant star stays small."""
    value = 0.9 + 2.6 * max(0.0, min(1.0, float(brightness))) ** 2.2
    return max(1.0, min(4.0, value))


def marker_size_px(kind: str) -> float:
    return {"exoplanet": 12.0, "galaxy": 16.0, "nebula": 14.0, "blackhole": 18.0}.get(kind, 9.0)


def minimum_camera_distance(radius_m: float) -> float:
    """Closest useful orbit distance: outside the body, never below 100 km."""
    return max(1.0e5, float(radius_m) * 1.1)


def screen_radius_px(radius_m: float, distance_m: float, fov_deg: float, height_px: int) -> float:
    distance = max(1e-9, float(distance_m))
    return (height_px * float(radius_m)) / (2.0 * distance * math.tan(math.radians(fov_deg) / 2.0))


def label_above_px(radius_px: float) -> float:
    return max(14.0, min(240.0, float(radius_px) + 12.0))


@dataclass
class SceneTransform:
    focus_m: tuple[float, float, float]
    scale: str = "physical"
    blend: float = 0.0

    def offset(self, position_m) -> tuple[float, float, float]:
        return relative(position_m, self.focus_m, self.scale, self.blend)

    def point(self, position_m, eye_m) -> tuple[float, float, float]:
        """Camera-relative point, ready for float32 upload."""
        return sub(self.offset(position_m), eye_m)


def path_offsets(points_m, transform: SceneTransform):
    return [transform.offset(point) for point in points_m]


__all__ = [
    "RenderBody", "SceneTransform", "rgb", "to_world", "compress", "relative", "solar_bodies",
    "planet_orbit_m", "deep_position", "lod_for_screen_radius", "minimum_camera_distance", "star_point_size",
    "marker_size_px", "screen_radius_px", "label_above_px", "path_offsets",
    "SCALE_COMPRESSION_M", "DEEP_SCALE_M",
]
