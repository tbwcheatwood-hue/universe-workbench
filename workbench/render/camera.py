"""Double-precision camera with damped transitions and camera-relative output.

The camera stores its anchor in metres as Python floats (IEEE doubles).  The
renderer uploads only offsets from the eye, so the GPU never sees a 10^11 m
world coordinate as float32.
"""
from __future__ import annotations

from dataclasses import dataclass
from math import cos, exp, log, pi, sin, tan, radians

from workbench.engine_math import (
    dot, look_at_rotation, normalize, perspective, sub, add, mul, clamp,
)

MODES = ("orbit", "cinematic", "fly")


def _damp(current: float, goal: float, dt: float, tau: float) -> float:
    return goal + (current - goal) * exp(-dt / max(1e-6, tau))


def _damp_log(current: float, goal: float, dt: float, tau: float) -> float:
    lo = 1e-9
    current = max(lo, current)
    goal = max(lo, goal)
    return exp(_damp(log(current), log(goal), dt, tau))


def _shortest(current: float, goal: float) -> float:
    delta = (goal - current + pi) % (2 * pi) - pi
    return current + delta


@dataclass
class CameraPose:
    yaw: float
    pitch: float
    distance: float
    fov: float
    mode: str = "orbit"


class Camera:
    def __init__(self, fov: float = 55.0, *, min_distance: float = 1.0,
                 max_distance: float = 1.0e18):
        self.target = (0.0, 0.0, 0.0)
        self.target_goal = (0.0, 0.0, 0.0)
        self.distance = 3.0
        self.distance_goal = 3.0
        self.yaw = 0.55
        self.yaw_goal = 0.55
        self.pitch = 0.12
        self.pitch_goal = 0.12
        self.fov = clamp(fov, 25.0, 85.0)
        self.mode = "orbit"
        self.min_distance = max(1e-6, min_distance)
        self.max_distance = max(self.min_distance * 2.0, max_distance)
        self.fly_speed = 1.0
        self.speed_multiplier = 1.0
        self._saved_distance = self.distance
        self._saved_mode = "orbit"

    # -- state ------------------------------------------------------------
    def limits(self, minimum: float, maximum: float) -> None:
        self.min_distance = max(1e-6, float(minimum))
        self.max_distance = max(self.min_distance * 2.0, float(maximum))
        self.distance = clamp(self.distance, self.min_distance, self.max_distance)
        self.distance_goal = clamp(self.distance_goal, self.min_distance, self.max_distance)

    def set_pose(self, yaw: float, pitch: float, distance: float, fov: float | None = None,
                 *, instant: bool = False, mode: str | None = None) -> None:
        yaw = float(yaw)
        pitch = clamp(float(pitch), -1.45, 1.45)
        distance = clamp(float(distance), self.min_distance, self.max_distance)
        self.yaw_goal = yaw
        self.pitch_goal = pitch
        self.distance_goal = distance
        if fov is not None:
            self.fov = clamp(float(fov), 25.0, 85.0)
        if mode in MODES:
            self._set_mode(mode)
        if instant:
            self.yaw = _shortest(self.yaw, yaw)
            self.pitch = pitch
            self.distance = distance
            self.target = self.target_goal

    def focus(self, position: tuple[float, float, float], distance: float | None = None,
              *, instant: bool = False) -> None:
        self.target_goal = (float(position[0]), float(position[1]), float(position[2]))
        if distance is not None:
            self.distance_goal = clamp(float(distance), self.min_distance, self.max_distance)
        if instant:
            self.target = self.target_goal
            self.distance = self.distance_goal

    def _set_mode(self, mode: str) -> None:
        if mode == self.mode:
            return
        if mode == "fly":
            self._saved_distance = self.distance_goal
            self._saved_mode = self.mode
            eye = self.eye()
            self.target = eye
            self.target_goal = eye
            self.distance = 0.0
            self.distance_goal = 0.0
        elif self.mode == "fly":
            self.distance_goal = max(self.min_distance, self._saved_distance)
            self.target_goal = self.eye_ahead()
            self.target = self.target_goal
            # Keep the eye where it was.  With distance still 0 the eye would
            # jump to the look-ahead point before the orbit distance eased in.
            self.distance = self.distance_goal
        self.mode = mode

    def set_mode(self, mode: str) -> None:
        if mode not in MODES:
            raise ValueError(f"Unknown camera mode {mode!r}.")
        self._set_mode(mode)

    def cycle_mode(self) -> str:
        order = ("orbit", "cinematic", "follow", "fly")
        nxt = order[(order.index(self.mode) + 1) % len(order)] if self.mode in order else "orbit"
        self.set_mode(nxt if nxt != "follow" else "orbit")
        return self.mode

    # -- controls ---------------------------------------------------------
    def orbit(self, dx: float, dy: float, sensitivity: float = 1.0) -> None:
        if self.mode == "fly":
            return
        self.yaw_goal -= dx * 0.005 * sensitivity
        self.pitch_goal = clamp(self.pitch_goal + dy * 0.004 * sensitivity, -1.45, 1.45)

    def look(self, dx: float, dy: float, sensitivity: float = 1.0) -> None:
        self.yaw_goal -= dx * 0.004 * sensitivity
        self.pitch_goal = clamp(self.pitch_goal + dy * 0.004 * sensitivity, -1.45, 1.45)

    def zoom(self, factor: float) -> None:
        if self.mode == "fly":
            self.speed_multiplier = clamp(self.speed_multiplier * (1.15 ** factor), 0.02, 500.0)
            return
        self.distance_goal = clamp(self.distance_goal / max(1e-6, float(factor)),
                                   self.min_distance, self.max_distance)

    def move(self, forward: float, right: float, up: float, dt: float) -> None:
        if self.mode != "fly":
            return
        f, r, u = self.basis()
        step = self.fly_speed * self.speed_multiplier * max(0.0, dt)
        delta = add(add(mul(f, forward * step), mul(r, right * step)), mul(u, up * step))
        self.target = add(self.target, delta)
        self.target_goal = self.target

    def reset(self) -> None:
        self.yaw_goal = 0.55
        self.pitch_goal = 0.12
        self.distance_goal = clamp(self._saved_distance or 3.0, self.min_distance, self.max_distance)

    # -- evaluation -------------------------------------------------------
    def update(self, dt: float) -> None:
        dt = max(0.0, min(0.25, float(dt)))
        if self.mode == "cinematic":
            self.yaw_goal += dt * 0.045
        self.yaw_goal = _shortest(self.yaw, self.yaw_goal)
        if self.mode == "fly":
            self.target = self.target_goal
            self.distance = 0.0
        else:
            self.target = tuple(_damp(c, g, dt, 0.22) for c, g in zip(self.target, self.target_goal))
            self.distance = _damp_log(self.distance, max(self.min_distance, self.distance_goal), dt, 0.30)
        self.yaw = _damp(self.yaw, self.yaw_goal, dt, 0.14)
        self.pitch = _damp(self.pitch, self.pitch_goal, dt, 0.14)
        self.fov = _damp(self.fov, self.fov, dt, 0.2)

    def basis(self) -> tuple[tuple[float, float, float], tuple[float, float, float], tuple[float, float, float]]:
        cp = cos(self.pitch)
        forward = normalize((cp * sin(self.yaw), sin(self.pitch), cp * cos(self.yaw)))
        right = normalize((cos(self.yaw), 0.0, -sin(self.yaw)), (1.0, 0.0, 0.0))
        # Screen-up is cross(forward, right).  cross(right, forward) points
        # down and mirrors the whole scene vertically.
        up = normalize((forward[1] * right[2] - forward[2] * right[1],
                        forward[2] * right[0] - forward[0] * right[2],
                        forward[0] * right[1] - forward[1] * right[0]))
        return forward, right, up

    def eye(self) -> tuple[float, float, float]:
        forward, _, _ = self.basis()
        return sub(self.target, mul(forward, self.distance))

    def eye_ahead(self) -> tuple[float, float, float]:
        forward, _, _ = self.basis()
        return add(self.eye(), mul(forward, max(self._saved_distance, self.min_distance)))

    def view(self) -> tuple:
        forward, right, up = self.basis()
        eye = self.eye()
        return look_at_rotation(right, up, forward, eye)

    def projection(self, aspect: float, near: float, far: float) -> tuple:
        return perspective(self.fov, aspect, near, far)

    def screen_offset(self, point: tuple, width: int, height: int) -> tuple[float, float] | None:
        """Project a camera-relative point to window pixels (None when behind)."""
        forward, right, up = self.basis()
        z = dot(point, forward)
        if z <= 1e-6:
            return None
        tan_half = tan(radians(self.fov) / 2.0)
        aspect = width / max(1, height)
        x = dot(point, right) / (z * tan_half * aspect)
        y = dot(point, up) / (z * tan_half)
        return (width * (0.5 + 0.5 * x), height * (0.5 + 0.5 * y))

    def angular_radius(self, radius: float, point: tuple, height: int) -> float:
        """Approximate on-screen radius in pixels for a sphere at a point."""
        forward, _, _ = self.basis()
        z = max(1e-6, dot(point, forward))
        return height * radius / (2.0 * z * tan(radians(self.fov) / 2.0))


__all__ = ["Camera", "CameraPose", "MODES"]
