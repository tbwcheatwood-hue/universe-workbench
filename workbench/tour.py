"""Editable tour projects and the director that plays them.

Tours are JSON, not UI code.  The director keeps its place while the user
pauses, flies somewhere else, or switches off the narrator.
"""
from __future__ import annotations

import json
from dataclasses import dataclass, field
from pathlib import Path

from workbench.catalog import Catalog, CatalogError
from workbench.timebase import RATES, TimeError, jd_from_utc, COVERAGE_START, COVERAGE_END

TOUR_DIR = Path(__file__).resolve().parent / "data" / "tours"
DEFAULT_TOUR = TOUR_DIR / "earth_to_black_hole.json"
SCALES = ("physical", "exploration")
CAMERA_MODES = ("orbit", "cinematic")


class TourError(ValueError):
    pass


@dataclass(frozen=True)
class Stop:
    id: str
    title: str
    object_id: str
    duration_s: float
    caption: str
    narration: str
    camera: dict
    time: dict
    scale: str
    sources: tuple[str, ...]
    lensing: bool | None = None
    blackhole: dict = field(default_factory=dict)

    def camera_distance(self) -> float:
        return float(self.camera.get("distance_m", 1.0))

    def jd(self) -> float:
        return float(self.time.get("jd", jd_from_utc(COVERAGE_START)))


def effective_lensing(stop: Stop) -> bool:
    """Black-hole lensing flag, accepting the legacy top-level key."""
    if "lensing" in stop.blackhole:
        return bool(stop.blackhole["lensing"])
    if stop.lensing is not None:
        return bool(stop.lensing)
    return True


@dataclass(frozen=True)
class TourProject:
    id: str
    title: str
    description: str
    stops: tuple[Stop, ...]
    path: Path | None = None

    def stop(self, index: int) -> Stop:
        return self.stops[index]


def _rate_ok(label: str) -> bool:
    return label in {name for name, _ in RATES}


def _number(value, name: str, stop_id: str, low: float | None = None,
            high: float | None = None) -> float:
    try:
        number = float(value)
    except (TypeError, ValueError):
        raise TourError(f"Stop {stop_id}: {name} must be a number.") from None
    if number != number or number in (float("inf"), float("-inf")):
        raise TourError(f"Stop {stop_id}: {name} must be finite.")
    if low is not None and number < low:
        raise TourError(f"Stop {stop_id}: {name} is below {low}.")
    if high is not None and number > high:
        raise TourError(f"Stop {stop_id}: {name} is above {high}.")
    return number


def load_tour(path: Path | str, catalog: Catalog) -> TourProject:
    path = Path(path)
    try:
        raw = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError) as exc:
        raise TourError(f"Cannot read tour {path}: {exc}") from None
    if not isinstance(raw, dict):
        raise TourError("Tour must be a JSON object.")
    for key in ("id", "title", "stops"):
        if not raw.get(key):
            raise TourError(f"Tour is missing {key!r}.")
    stops_raw = raw["stops"]
    if not isinstance(stops_raw, list) or not stops_raw:
        raise TourError("A tour needs at least one stop.")
    seen: set[str] = set()
    stops: list[Stop] = []
    for row in stops_raw:
        if not isinstance(row, dict):
            raise TourError("Each stop must be an object.")
        for key in ("id", "title", "object", "caption", "camera", "time", "sources"):
            if row.get(key) in (None, "", [], {}):
                raise TourError(f"Stop {row.get('id', '?')} is missing {key!r}.")
        stop_id = str(row["id"])
        if stop_id in seen:
            raise TourError(f"Duplicate stop id {stop_id!r}.")
        seen.add(stop_id)
        object_id = str(row["object"])
        try:
            record = catalog.get(object_id)
        except CatalogError as exc:
            raise TourError(f"Stop {stop_id}: {exc}") from None
        known = {item.id for item in record.items}
        sources_raw = row["sources"]
        if not isinstance(sources_raw, (list, tuple)) or any(
                not isinstance(item, str) for item in sources_raw):
            raise TourError(f"Stop {stop_id}: sources must be a list of source ids.")
        sources = tuple(sources_raw)
        missing = [source for source in sources if source not in known]
        if missing:
            raise TourError(f"Stop {stop_id} points at sources {missing} that {record.name} does not have.")
        camera = row["camera"]
        if not isinstance(camera, dict):
            raise TourError(f"Stop {stop_id} needs a camera object.")
        if record.kind == "blackhole":
            # The app uses the black-hole distance in r_s.  A camera distance_m
            # is accepted for backwards compatibility but is not required.
            if "distance_rs" in camera:
                _number(camera["distance_rs"], "camera distance_rs", stop_id, 4.0, 160.0)
            if "distance_m" in camera:
                _number(camera["distance_m"], "camera distance_m", stop_id, 1.0)
        else:
            _number(camera.get("distance_m", 0), "camera distance_m", stop_id, 1.0)
        if camera.get("fov") is not None:
            _number(camera["fov"], "camera fov", stop_id, 25.0, 85.0)
        cam_mode = str(camera.get("mode", "orbit"))
        if cam_mode not in CAMERA_MODES:
            raise TourError(f"Stop {stop_id} has unknown camera mode {cam_mode!r}.")
        time = row["time"]
        if not isinstance(time, dict):
            raise TourError(f"Stop {stop_id} needs a time object.")
        if not _rate_ok(str(time.get("rate", ""))):
            raise TourError(f"Stop {stop_id} has unknown time rate {time.get('rate')!r}.")
        jd = _number(time.get("jd", 0), "jd", stop_id)
        if not jd_from_utc(COVERAGE_START) <= jd <= jd_from_utc(COVERAGE_END):
            raise TourError(f"Stop {stop_id} is outside the 1800-2050 ephemeris coverage.")
        scale = str(row.get("scale", "physical"))
        if scale not in SCALES:
            raise TourError(f"Stop {stop_id} has unknown scale {scale!r}.")
        duration = _number(row.get("duration_s", 18), "duration_s", stop_id, 2.0, 600.0)
        if row.get("lensing") is not None and not isinstance(row["lensing"], bool):
            raise TourError(f"Stop {stop_id}: lensing must be true or false.")
        blackhole = row.get("blackhole") or {}
        if not isinstance(blackhole, dict):
            raise TourError(f"Stop {stop_id}: blackhole must be an object.")
        if blackhole and record.kind != "blackhole":
            raise TourError(f"Stop {stop_id} sets black-hole controls on a non-black-hole object.")
        unknown_blackhole = set(blackhole) - {"distance_rs", "lensing", "show_horizon", "show_photon"}
        if unknown_blackhole:
            raise TourError(f"Stop {stop_id}: unknown black-hole keys {sorted(unknown_blackhole)}.")
        for key in ("lensing", "show_horizon", "show_photon"):
            if key in blackhole and not isinstance(blackhole[key], bool):
                raise TourError(f"Stop {stop_id}: {key} must be true or false.")
        if "distance_rs" in blackhole:
            _number(blackhole["distance_rs"], "blackhole distance_rs", stop_id, 4.0, 160.0)
        stops.append(Stop(
            id=stop_id,
            title=str(row["title"]),
            object_id=object_id,
            duration_s=duration,
            caption=str(row["caption"]),
            narration=str(row.get("narration") or row["caption"]),
            camera=camera,
            time=time,
            scale=scale,
            sources=sources,
            lensing=None if row.get("lensing") is None else bool(row["lensing"]),
            blackhole=blackhole,
        ))
    return TourProject(
        id=str(raw["id"]),
        title=str(raw["title"]),
        description=str(raw.get("description", "")),
        stops=tuple(stops),
        path=path,
    )


@dataclass
class Director:
    """Plays a tour without owning the camera or the clock.

    The app applies the returned stop state.  The director only tracks which
    stop is active, how long it has played, and whether the user is exploring.
    """

    tour: TourProject
    index: int = 0
    elapsed: float = 0.0
    playing: bool = False
    exploring: bool = False
    finished: bool = False
    _saved: dict | None = None

    @property
    def stop(self) -> Stop:
        return self.tour.stops[self.index]

    def start(self, index: int = 0) -> Stop:
        self.index = max(0, min(len(self.tour.stops) - 1, int(index)))
        self.elapsed = 0.0
        self.playing = True
        self.exploring = False
        self.finished = False
        self._saved = None
        return self.stop

    def advance(self, dt: float) -> Stop | None:
        if self.playing and not self.exploring:
            self.elapsed += max(0.0, float(dt))
            if self.elapsed >= self.stop.duration_s:
                if self.index + 1 >= len(self.tour.stops):
                    self.playing = False
                    self.finished = True
                    return None
                return self.seek(self.index + 1)
        return None

    def seek(self, index: int) -> Stop:
        self.index = max(0, min(len(self.tour.stops) - 1, int(index)))
        self.elapsed = 0.0
        self.finished = False
        self.exploring = False
        # Re-entering after the final stop must not leave playback frozen.
        self.playing = True
        return self.stop

    def next(self) -> Stop:
        return self.seek((self.index + 1) % len(self.tour.stops))

    def previous(self) -> Stop:
        return self.seek((self.index - 1) % len(self.tour.stops))

    def pause(self) -> None:
        self.playing = False

    def resume(self) -> None:
        if not self.exploring:
            self.playing = True

    def explore(self) -> None:
        """Freeze the tour while the user flies away; keep the place."""
        self._saved = {"index": self.index, "elapsed": self.elapsed, "playing": self.playing}
        self.exploring = True

    def return_to_tour(self) -> Stop:
        if self._saved is not None:
            self.index = int(self._saved["index"])
            self.elapsed = float(self._saved["elapsed"])
            self.playing = bool(self._saved["playing"])
        self.exploring = False
        self._saved = None
        return self.stop

    def progress(self) -> tuple[int, int, float]:
        return self.index + 1, len(self.tour.stops), min(1.0, self.elapsed / self.stop.duration_s)

    def scripted_text(self) -> str:
        return self.stop.narration


def discover_tours(directory: Path = TOUR_DIR) -> list[Path]:
    return sorted(Path(directory).glob("*.json"))


__all__ = [
    "TourError", "Stop", "TourProject", "Director", "effective_lensing", "load_tour", "discover_tours",
    "DEFAULT_TOUR", "SCALES", "CAMERA_MODES",
]
