"""Universe Workbench: a native OpenGL 3.3 observatory and physics lab.

One window owns the GPU scene, the HUD, the tour timeline, the sources drawer
and the black-hole lab.  No web view and no network call is needed to finish
the guided tour.
"""
from __future__ import annotations

import datetime
import math
import os
import sys
import threading
import time
from pathlib import Path

import pyglet
from pyglet import gl
from pyglet.graphics.shader import Shader, ShaderProgram
from pyglet.window import key

from workbench import ai
from workbench import ephemeris
from workbench import relativity
from workbench.catalog import Catalog
from workbench.engine_math import (
    add, dot, length, multiply, normalize, rotation_y, rotation_z, scaling, sub,
    translation,
)
from workbench.render import scene as sc
from workbench.render.camera import Camera
from workbench.provenance import drawer_text
from workbench.render.shaders import (
    BH_FRAG, LINE_FRAG, LINE_VERT, QUAD_VERT, SPHERE_FRAG, SPHERE_VERT, STAR_FRAG,
    STAR_VERT, SUN_FRAG,
)
from workbench.timebase import RATES, Clock, format_jd, format_utc, jd_from_utc
from workbench.tour import DEFAULT_TOUR, Director, effective_lensing, load_tour
from workbench.units import AU_M, format_distance

ROOT = Path(__file__).resolve().parent.parent.parent
ASSETS = ROOT / "assets"
TAU = math.tau
NEAR = 1.0
FAR_HUGE = 1.0e18


class SafeProgram(ShaderProgram):
    """Shader program that ignores uniforms the driver optimised away."""

    def __init__(self, vert, frag):
        super().__init__(vert, frag)
        self._missing = set()

    def __setitem__(self, name, value):
        try:
            super().__setitem__(name, value)
        except (KeyboardInterrupt, SystemExit):
            raise
        except BaseException:
            if name not in self._missing:
                self._missing.add(name)
                print(f"Workbench: uniform {name} not active", file=sys.stderr)


def sphere_mesh(rings=48, sectors=96):
    positions, uvs, indices = [], [], []
    for i in range(rings + 1):
        lat = -math.pi / 2 + math.pi * i / rings
        for j in range(sectors + 1):
            lon = TAU * j / sectors
            positions.extend((math.cos(lat) * math.sin(lon), math.sin(lat),
                              math.cos(lat) * math.cos(lon)))
            uvs.extend((j / sectors, 1.0 - i / rings))
    for i in range(rings):
        for j in range(sectors):
            a = i * (sectors + 1) + j
            b = a + 1
            c = a + sectors + 1
            d = c + 1
            indices.extend((a, c, b, b, c, d))
    return positions, uvs, indices


def parse_color(code):
    text = str(code).lstrip("#")
    if len(text) == 3:
        text = "".join(c * 2 for c in text)
    try:
        return (int(text[0:2], 16) / 255.0, int(text[2:4], 16) / 255.0,
                int(text[4:6], 16) / 255.0)
    except (ValueError, IndexError):
        return (0.7, 0.8, 1.0)


def orbits_visible(mode: str, distance: float) -> bool:
    """Solar orbit lines belong only to the Solar System view."""
    return mode == "solar" and float(distance) > 5.0e8


def tour_start_index(start_stop: int) -> int:
    """Convert the one-based CLI stop number to the zero-based tour index."""
    return max(0, int(start_stop) - 1)


class Workbench(pyglet.window.Window):
    def __init__(self, catalog: Catalog, tour, width=1600, height=900,
                 budget_mb=512, start_stop=0):
        config = gl.Config(double_buffer=True, depth_size=24,
                           major_version=3, minor_version=3)
        super().__init__(width=width, height=height, resizable=True,
                         caption="Universe Workbench", config=config)
        self.catalog = catalog
        self.tour = tour
        self.director = Director(tour)
        self.tour_active = False
        self.tour_paused = False
        self._paused_before_explore = False
        self.narrator_text = ""
        self.narrator_status = ""
        self.ai_asked = False
        self._ai_thread = None
        self.show_ai = False

        self.clock = Clock(jd=jd_from_utc(datetime.datetime(2026, 1, 1, tzinfo=datetime.timezone.utc)))
        self.camera = Camera(fov=55.0, min_distance=1e6, max_distance=1e19)
        self.selected = catalog.get("earth")
        self.mode = "solar"
        self.scale_mode = "physical"
        self.scale_blend = 0.0
        self.scale_target = 0.0
        self.focus_position_m = (0.0, 0.0, 0.0)
        self.eye_rel = (0.0, 0.0, 0.0)
        self.sources_open = False
        self.drawer_scroll = 0
        self.show_debug = False
        self.show_labels = True
        self.searching = False
        self.search_query = ""
        self.search_results = []
        self.status = "Ready. Press T for the guided tour."
        self.bh = {"distance_rs": 26.0, "lensing": True, "show_horizon": True,
                   "show_photon": True, "mass_msun": 6.5e9}
        self.budget_bytes = max(32, int(budget_mb)) * 1024 * 1024
        self.texture_bytes = 0
        self.textures = {}
        self.texture_failures = set()
        self.fps = 0.0
        self.frame_ms = 0.0
        self._last_draw = time.monotonic()
        self._frames = 0
        self._fps_start = time.monotonic()
        self.keys = set()

        gl.glEnable(gl.GL_PROGRAM_POINT_SIZE)
        self._programs()
        self._meshes()
        self._stars()
        self._overlays()
        self._labels()
        self._eht_asset()
        self._apply_record(self.selected, instant=True)
        if start_stop:
            self.start_tour(tour_start_index(start_stop))
        pyglet.clock.schedule_interval(self.update, 1 / 60)
        print(f"Workbench GL {gl.gl_info.get_version()} | {gl.gl_info.get_renderer()} | "
              f"textures {self.texture_bytes / 1048576:.1f} MiB", flush=True)

    # -- construction -----------------------------------------------------
    def _programs(self):
        self.prog_planet = SafeProgram(Shader(SPHERE_VERT, "vertex"), Shader(SPHERE_FRAG, "fragment"))
        self.prog_sun = SafeProgram(Shader(SPHERE_VERT, "vertex"), Shader(SUN_FRAG, "fragment"))
        self.prog_stars = SafeProgram(Shader(STAR_VERT, "vertex"), Shader(STAR_FRAG, "fragment"))
        self.prog_line = SafeProgram(Shader(LINE_VERT, "vertex"), Shader(LINE_FRAG, "fragment"))
        self.prog_bh = SafeProgram(Shader(QUAD_VERT, "vertex"), Shader(BH_FRAG, "fragment"))

    def _meshes(self):
        pos, uv, idx = sphere_mesh()
        self.sphere = self.prog_planet.vertex_list_indexed(
            len(pos) // 3, gl.GL_TRIANGLES, indices=idx,
            position=("f", pos), normal=("f", pos), texcoord=("f", uv))
        self.sun_sphere = self.prog_sun.vertex_list_indexed(
            len(pos) // 3, gl.GL_TRIANGLES, indices=idx,
            position=("f", pos), normal=("f", pos), texcoord=("f", uv))
        low_pos, low_uv, low_idx = sphere_mesh(20, 40)
        self.sphere_low = self.prog_planet.vertex_list_indexed(
            len(low_pos) // 3, gl.GL_TRIANGLES, indices=low_idx,
            position=("f", low_pos), normal=("f", low_pos), texcoord=("f", low_uv))
        self.sun_sphere_low = self.prog_sun.vertex_list_indexed(
            len(low_pos) // 3, gl.GL_TRIANGLES, indices=low_idx,
            position=("f", low_pos), normal=("f", low_pos), texcoord=("f", low_uv))
        quad = (-1.0, -1.0, 1.0, -1.0, -1.0, 1.0, 1.0, 1.0)
        self.bh_quad = self.prog_bh.vertex_list(4, gl.GL_TRIANGLE_STRIP,
                                                position=("f", quad))
        self.orbit_lists = {}
        for ident in sc.PLANET_ORDER[1:]:
            if ident == "moon":
                continue
            self.orbit_lists[ident] = self.prog_line.vertex_list(
                320, gl.GL_LINES, position=("f", [0.0] * 960),
                color=("f", [0.0] * 1280))
        self.marker_list = self.prog_stars.vertex_list(
            1, gl.GL_POINTS, position=("f", [0.0, 0.0, 0.0]),
            color=("f", [1.0, 0.4, 0.4, 1.0]), size=("f", [12.0]))
        self.planet_markers = self.prog_stars.vertex_list(
            10, gl.GL_POINTS, position=("f", [0.0] * 30),
            color=("f", [0.0] * 40), size=("f", [0.0] * 10))

    def _stars(self):
        import random
        rng = random.Random(7)
        positions, colors, sizes = [], [], []
        for _ in range(3000):
            z = rng.uniform(-1.0, 1.0)
            phi = rng.uniform(0.0, TAU)
            r = math.sqrt(max(0.0, 1.0 - z * z))
            positions.extend((5.0e5 * r * math.cos(phi), 5.0e5 * z, 5.0e5 * r * math.sin(phi)))
            warm = rng.random()
            colors.extend((0.72 + 0.28 * warm, 0.80 + 0.15 * warm, 1.0 - 0.20 * warm,
                           0.35 + 0.65 * rng.random()))
            sizes.append(sc.star_point_size(0.3 + 0.7 * rng.random()))
        self.star_list = self.prog_stars.vertex_list(
            len(positions) // 3, gl.GL_POINTS,
            position=("f", positions), color=("f", colors), size=("f", sizes))

    def _overlays(self):
        verts, colors = [], []
        for axis in range(3):
            for i in range(96):
                a = TAU * i / 96
                b = TAU * (i + 1) / 96
                for angle in (a, b):
                    p = [1.5 * math.cos(angle), 1.5 * math.sin(angle), 0.0]
                    if axis == 1:
                        p = [p[1], p[2], p[0]]
                    elif axis == 2:
                        p = [p[2], p[0], p[1]]
                    verts.extend(p)
                colors.extend((0.28, 0.95, 0.85, 0.55))
                colors.extend((0.28, 0.95, 0.85, 0.55))
        self.photon_list = self.prog_line.vertex_list(len(verts) // 3, gl.GL_LINES,
                                                      position=("f", verts),
                                                      color=("f", colors))

    def _labels(self):
        def make(size, color, anchor_y="top", width=None):
            return pyglet.text.Label(
                "", font_size=size, color=color, anchor_x="left", anchor_y=anchor_y,
                width=width, multiline=width is not None)
        self.lbl_title = make(15, (150, 240, 220, 255))
        self.lbl_object = make(22, (238, 244, 255, 255))
        self.lbl_group = make(10, (160, 180, 210, 230))
        self.lbl_clock = make(11, (190, 205, 230, 240))
        self.lbl_hud = make(10, (150, 170, 200, 230), "bottom", 1200)
        self.lbl_caption = make(13, (245, 228, 185, 245), "bottom", 900)
        self.lbl_help = make(10, (135, 155, 185, 215), "bottom", 900)
        self.lbl_search = make(13, (225, 238, 255, 255), "top", 760)
        self.lbl_drawer = make(10, (210, 224, 240, 245), "top", 620)
        self.lbl_debug = make(10, (160, 235, 210, 240), "bottom", 360)
        self.lbl_eht = make(10, (235, 235, 235, 240), "top", 440)
        self.lbl_ai = make(11, (222, 222, 250, 240), "bottom", 760)
        self.lbl_status = make(11, (245, 208, 140, 245), "bottom", 1100)
        self.body_labels = {
            ident: pyglet.text.Label("", font_size=9, color=(205, 222, 244, 220),
                                     anchor_y="bottom")
            for ident in sc.PLANET_ORDER
        }
        self.scrim = pyglet.shapes.Rectangle(0, 0, 500, 96, color=(3, 6, 14))
        self.scrim.opacity = 180

    def _eht_asset(self):
        self.eht_sprite = None
        path = ASSETS / "images" / "eht-m87-2019.jpg"
        try:
            image = pyglet.image.load(str(path))
            texture = image.get_texture()
            self._track(texture)
            self.eht_sprite = pyglet.sprite.Sprite(texture)
            self.eht_sprite.visible = False
        except Exception as exc:
            print(f"Workbench: EHT image unavailable: {exc}", file=sys.stderr)

    def _track(self, texture):
        self.texture_bytes += int(getattr(texture, "width", 0)) * int(getattr(texture, "height", 0)) * 4 * 1.33

    def _texture(self, name):
        if not name:
            return None
        if name in self.textures:
            return self.textures[name]
        if name in self.texture_failures:
            return None
        path = ASSETS / "images" / name
        try:
            image = pyglet.image.load(str(path))
            texture = image.get_texture()
            gl.glBindTexture(gl.GL_TEXTURE_2D, texture.id)
            gl.glTexParameteri(gl.GL_TEXTURE_2D, gl.GL_TEXTURE_MIN_FILTER, gl.GL_LINEAR_MIPMAP_LINEAR)
            gl.glTexParameteri(gl.GL_TEXTURE_2D, gl.GL_TEXTURE_MAG_FILTER, gl.GL_LINEAR)
            gl.glTexParameteri(gl.GL_TEXTURE_2D, gl.GL_TEXTURE_WRAP_S, gl.GL_REPEAT)
            gl.glTexParameteri(gl.GL_TEXTURE_2D, gl.GL_TEXTURE_WRAP_T, gl.GL_CLAMP_TO_EDGE)
            gl.glGenerateMipmap(gl.GL_TEXTURE_2D)
            estimate = int(texture.width) * int(texture.height) * 4 * 1.33
            if self.texture_bytes + estimate > self.budget_bytes:
                raise MemoryError("texture budget")
            self._track(texture)
            self.textures[name] = texture
            return texture
        except Exception:
            self.texture_failures.add(name)
            return None

    # -- state ------------------------------------------------------------
    def _record(self):
        return self.selected

    def _focus(self, record=None):
        record = record or self.selected
        jd = self.clock.jd_tdb
        if record.kind == "blackhole":
            return (0.0, 0.0, 0.0)
        if record.group == "Solar System":
            return sc.to_world(tuple(value * AU_M for value in ephemeris.heliocentric_au(record.id, jd)))
        if record.ra_deg is not None:
            return sc.deep_position(record)
        return (0.0, 0.0, 0.0)

    def _limits_for(self, record):
        if record.kind == "blackhole":
            return 4.0, 160.0
        if record.group == "Solar System":
            radius_m = (record.radius_km or 6371.0) * 1000.0
            return sc.minimum_camera_distance(radius_m), 2.0e16
        return 1.0e13, 1.0e19

    def _default_distance(self, record):
        if record.kind == "blackhole":
            return 26.0
        if record.group == "Solar System":
            radius = record.radius_km or 6371.0
            return max(2.0e7, radius * 1000.0 * 5.5)
        return 2.5e15

    def _apply_record(self, record, *, pose=None, instant=True):
        self.selected = record
        self.mode = "blackhole" if record.kind == "blackhole" else (
            "solar" if record.group == "Solar System" else "deep")
        minimum, maximum = self._limits_for(record)
        self.camera.limits(minimum, maximum)
        self.focus_position_m = self._focus(record)
        if self.mode == "blackhole":
            self.camera.target_goal = (0.0, 0.0, 0.0)
            self.camera.target = (0.0, 0.0, 0.0)
            distance = float((pose or {}).get("distance_rs", self.bh["distance_rs"]))
            self.bh["distance_rs"] = max(4.0, min(160.0, distance))
            yaw = float((pose or {}).get("yaw", 0.4))
            pitch = float((pose or {}).get("pitch", 0.16))
            fov = float((pose or {}).get("fov", 55.0))
            self.camera.set_pose(yaw, pitch, self.bh["distance_rs"], fov, instant=instant)
        else:
            distance = float((pose or {}).get("distance_m", self._default_distance(record)))
            self.camera.focus(self.focus_position_m, distance, instant=instant)
            if pose:
                self.camera.set_pose(float(pose.get("yaw", self.camera.yaw)),
                                     float(pose.get("pitch", self.camera.pitch)),
                                     distance, float(pose.get("fov", self.camera.fov)),
                                     instant=instant)
        self.scale_mode = "physical" if self.mode == "blackhole" else self.scale_mode
        self.scale_target = 1.0 if self.scale_mode == "exploration" else 0.0
        if instant:
            self.scale_blend = self.scale_target
        self.status = f"{record.name} selected."
        self.narrator_text = ""
        self.narrator_status = ""
        self.sources_open = False

    def _set_scale(self, mode: str, *, instant=False):
        if mode not in ("physical", "exploration"):
            return
        self.scale_mode = mode
        self.scale_target = 1.0 if mode == "exploration" else 0.0
        if instant:
            self.scale_blend = self.scale_target
        self.status = f"{mode.title()} scale."

    def _enter_explore(self):
        """Freeze the tour without losing the user's paused/playing state."""
        if not self.tour_active or self.director.exploring:
            return False
        self._paused_before_explore = self.tour_paused
        self.director.explore()
        self.tour_paused = True
        self.status = "Exploring. Press E to return to the tour."
        return True

    def _return_from_explore(self):
        if not self.director.exploring:
            return False
        paused = self._paused_before_explore
        stop = self.director.return_to_tour()
        self.apply_stop(stop, instant=False)
        self.tour_paused = paused
        self.director.playing = not paused
        return True

    def start_tour(self, index=0):
        self.tour_active = True
        self.tour_paused = False
        self._paused_before_explore = False
        stop = self.director.start(index)
        self.apply_stop(stop)
        self.status = f"Tour: {self.tour.title}"

    def apply_stop(self, stop, *, instant=True):
        record = self.catalog.get(stop.object_id)
        self.clock.set_jd(stop.jd())
        self.clock.paused = bool(stop.time.get("paused", True))
        try:
            self.clock.set_rate_label(str(stop.time.get("rate", "Real time")))
        except Exception:
            pass
        if record.kind == "blackhole":
            self.bh["lensing"] = effective_lensing(stop)
            self.bh["show_horizon"] = bool(stop.blackhole.get("show_horizon", True))
            self.bh["show_photon"] = bool(stop.blackhole.get("show_photon", True))
            self.bh["distance_rs"] = float(stop.camera.get(
                "distance_rs", stop.blackhole.get("distance_rs", 26.0)))
        self._set_scale(stop.scale, instant=instant)
        # Leave free flight before the keyframe is applied; otherwise the
        # camera's fly->orbit transition overwrites the stop's distance.
        self.camera.set_mode(str(stop.camera.get("mode", "orbit")))
        self._apply_record(record, pose=stop.camera, instant=instant)
        self.tour_paused = False
        self.status = f"Stop {self.director.index + 1}/{len(self.tour.stops)}: {stop.title}"

    def _next_stop(self, step=1):
        if not self.tour_active:
            self.start_tour(0)
            return
        stop = self.director.next() if step > 0 else self.director.previous()
        self.apply_stop(stop)

    # -- update -----------------------------------------------------------
    def update(self, dt):
        try:
            self.clock.advance(dt)
            if self.tour_active and not self.tour_paused:
                stop = self.director.advance(dt)
                if stop is not None:
                    self.apply_stop(stop)
            self.scale_blend += (self.scale_target - self.scale_blend) * min(1.0, dt * 4.0)
            if abs(self.scale_blend - self.scale_target) < 1e-4:
                self.scale_blend = self.scale_target
            self.focus_position_m = self._focus(self.selected)
            if self.camera.mode == "fly":
                forward = (1.0 if "w" in self.keys else 0.0) - (1.0 if "s" in self.keys else 0.0)
                right = (1.0 if "d" in self.keys else 0.0) - (1.0 if "a" in self.keys else 0.0)
                if forward or right:
                    self.camera.move(forward, right, 0.0, dt)
            else:
                self.camera.target_goal = self.focus_position_m
            self.camera.update(dt)
            if self.mode == "blackhole":
                self.camera.distance_goal = max(4.0, min(160.0, self.bh["distance_rs"]))
            self.eye_rel = sub(self.camera.eye(), self.focus_position_m)
        except Exception as exc:
            self.status = f"Update error: {exc}"

    # -- drawing ----------------------------------------------------------
    def on_draw(self):
        now = time.monotonic()
        self.frame_ms = (now - self._last_draw) * 1000.0
        self._last_draw = now
        self._frames += 1
        if now - self._fps_start > 0.4:
            self.fps = self._frames / (now - self._fps_start)
            self._frames = 0
            self._fps_start = now
        self.clear()
        gl.glClearColor(0.003, 0.006, 0.014, 1.0)
        gl.glClear(gl.GL_COLOR_BUFFER_BIT | gl.GL_DEPTH_BUFFER_BIT)
        try:
            self._draw_stars()
            if self.mode == "blackhole":
                self._draw_black_hole()
            else:
                self._draw_world()
        except Exception as exc:
            print(f"Workbench draw error: {exc}", file=sys.stderr)
        self._draw_hud()

    def _basis_view(self):
        forward, right, up = self.camera.basis()
        return forward, right, up, (right[0], up[0], -forward[0], 0.0,
                                    right[1], up[1], -forward[1], 0.0,
                                    right[2], up[2], -forward[2], 0.0,
                                    0.0, 0.0, 0.0, 1.0)

    def _draw_stars(self):
        forward, right, up, view_rot = self._basis_view()
        prog = self.prog_stars
        prog.use()
        prog["u_view_rot"] = view_rot
        prog["u_proj"] = self.camera.projection(max(0.2, self.width / max(1, self.height)), 1.0, 1.0e7)
        prog["u_pixel_scale"] = max(0.8, self.height / 900.0)
        prog["u_max_size"] = 4.0
        gl.glDisable(gl.GL_DEPTH_TEST)
        gl.glDepthMask(gl.GL_FALSE)
        gl.glEnable(gl.GL_BLEND)
        gl.glBlendFunc(gl.GL_SRC_ALPHA, gl.GL_ONE)
        self.star_list.draw(gl.GL_POINTS)
        gl.glDepthMask(gl.GL_TRUE)

    def _draw_world(self):
        forward, right, up, view = self._basis_view()
        aspect = max(0.2, self.width / max(1, self.height))
        eye_distance = max(1.0, length(self.eye_rel))
        near = max(1.0, eye_distance * 1.0e-3)
        # The far plane follows the scene extent, not the current zoom.  If it
        # followed the eye distance, zooming in would delete the outer planets.
        far = max(1.0e18 if self.mode == "deep" else 1.0e13, eye_distance * 100.0)
        proj = self.camera.projection(aspect, near, far)
        transform = sc.SceneTransform(self.focus_position_m, self.scale_mode, self.scale_blend)
        if orbits_visible(self.mode, self.camera.distance):
            self._draw_orbits(transform, view, proj)
        if self.mode == "deep":
            self._draw_deep(transform, view, proj)
            gl.glDisable(gl.GL_DEPTH_TEST)
            return
        bodies = sc.solar_bodies(self.clock.jd_tdb, self.catalog)
        sun = next(b for b in bodies if b.id == "sun")
        sun_rel = sub(transform.offset(sun.position_m), self.eye_rel)
        drawables = []
        marker_positions, marker_colors, marker_sizes = [], [], []
        for body in bodies:
            rel = sub(transform.offset(body.position_m), self.eye_rel)
            screen_px = sc.screen_radius_px(body.radius_m, max(1.0, length(rel)),
                                            self.camera.fov, self.height)
            drawables.append((length(rel), body, rel, screen_px))
            # Keep planets findable when real radii are sub-pixel.  The marker
            # is a navigation aid, not an enlarged planet.
            visible = 0.0 if screen_px >= 1.2 else 1.0
            marker_positions.extend(rel)
            marker_colors.extend((body.color[0], body.color[1], body.color[2], visible))
            marker_sizes.append(6.0 if visible else 0.0)
        drawables.sort(key=lambda row: -row[0])
        for _, body, rel, screen_px in drawables:
            radius = body.radius_m
            if screen_px < 0.35:
                continue
            sun_dir = normalize(sub(sun_rel, rel))
            if body.id == "sun":
                mesh = self.sun_sphere_low if screen_px < 18 else self.sun_sphere
                self._sphere(self.prog_sun, mesh, rel, radius, sun_dir,
                             None, False, 0, spin=0.0, view=view, proj=proj,
                             base_color=body.color)
            else:
                spin = self._spin(body.id)
                texture = self._texture(body.texture)
                kind = 1 if body.id in ("jupiter", "saturn", "uranus", "neptune") else (
                    2 if body.id in ("pluto",) else 0)
                mesh = self.sphere_low if screen_px < 18 else self.sphere
                self._sphere(self.prog_planet, mesh, rel, radius, sun_dir,
                             texture, body.night_map, kind, spin=spin, view=view, proj=proj,
                             base_color=body.color)
        if any(marker_sizes):
            self.planet_markers.position[:] = marker_positions
            self.planet_markers.color[:] = marker_colors
            self.planet_markers.size[:] = marker_sizes
            self.prog_stars.use()
            self.prog_stars["u_view_rot"] = view
            self.prog_stars["u_proj"] = proj
            self.prog_stars["u_pixel_scale"] = 1.0
            self.prog_stars["u_max_size"] = 9.0
            gl.glEnable(gl.GL_BLEND)
            gl.glBlendFunc(gl.GL_SRC_ALPHA, gl.GL_ONE)
            self.planet_markers.draw(gl.GL_POINTS)
        self._draw_labels(transform)
        gl.glDisable(gl.GL_DEPTH_TEST)

    def _spin(self, ident):
        hours = {"earth": 23.9345, "moon": 655.72, "mars": 24.6229, "jupiter": 9.925,
                 "saturn": 10.56, "venus": -5832.5}.get(ident, 0.0)
        if not hours:
            return 0.0
        days = self.clock.jd - 2451545.0
        return (days * 24.0 / hours) * 0.35 % TAU

    def _sphere(self, prog, mesh, rel, radius, sun_dir, texture, night, kind, *, spin, view, proj,
                base_color):
        prog.use()
        model = multiply(translation(rel), multiply(rotation_y(spin), scaling(radius)))
        prog["u_model"] = model
        prog["u_view"] = view
        prog["u_proj"] = proj
        prog["u_base"] = base_color
        prog["u_sun_dir"] = sun_dir
        prog["u_eye"] = (0.0, 0.0, 0.0)
        prog["u_time"] = self.time_if_any()
        prog["u_kind"] = kind
        prog["u_night_map"] = 1 if night else 0
        prog["u_has_diffuse"] = 0
        if texture is not None:
            gl.glActiveTexture(gl.GL_TEXTURE0)
            gl.glBindTexture(gl.GL_TEXTURE_2D, texture.id)
            prog["u_diffuse"] = 0
            prog["u_has_diffuse"] = 1
        gl.glEnable(gl.GL_DEPTH_TEST)
        gl.glDepthFunc(gl.GL_LEQUAL)
        gl.glDepthMask(gl.GL_TRUE)
        gl.glDisable(gl.GL_BLEND)
        mesh.draw(gl.GL_TRIANGLES)
        gl.glActiveTexture(gl.GL_TEXTURE0)

    def time_if_any(self):
        return (self.clock.jd - 2451545.0) * 86400.0

    def _draw_orbits(self, transform, view, proj):
        prog = self.prog_line
        prog.use()
        prog["u_view"] = view
        prog["u_proj"] = proj
        gl.glEnable(gl.GL_BLEND)
        gl.glBlendFunc(gl.GL_SRC_ALPHA, gl.GL_ONE_MINUS_SRC_ALPHA)
        gl.glDepthMask(gl.GL_FALSE)
        jd = self.clock.jd_tdb
        for ident, vertex_list in self.orbit_lists.items():
            points = sc.planet_orbit_m(ident, jd, 160)
            positions, colors = [], []
            base = sc.rgb(sc.DEFAULT_COLORS.get(ident, "#7fa8d0"))
            bright = 1.0 if ident == self.selected.id else 0.42
            for i in range(160):
                for p in (points[i], points[i + 1]):
                    rel = sub(transform.offset(p), self.eye_rel)
                    if not all(math.isfinite(v) for v in rel):
                        rel = (0.0, 0.0, 0.0)
                    positions.extend(rel)
                    colors.extend((base[0], base[1], base[2], bright))
            vertex_list.position[:] = positions
            vertex_list.color[:] = colors
            prog["u_alpha"] = 0.55
            vertex_list.draw(gl.GL_LINES)
        gl.glDepthMask(gl.GL_TRUE)
        gl.glDisable(gl.GL_BLEND)

    def _draw_deep(self, transform, view, proj):
        rel = sub(transform.offset(self.focus_position_m), self.eye_rel)
        prog = self.prog_stars
        color = self.selected.color
        rgb = parse_color(color)
        self.marker_list.position[:] = list(rel)
        self.marker_list.color[:] = [rgb[0], rgb[1], rgb[2], 1.0]
        self.marker_list.size[:] = [sc.marker_size_px(self.selected.kind)]
        prog.use()
        prog["u_view_rot"] = view
        prog["u_proj"] = proj
        prog["u_pixel_scale"] = 1.0
        prog["u_max_size"] = 26.0
        gl.glDisable(gl.GL_DEPTH_TEST)
        gl.glDepthMask(gl.GL_FALSE)
        gl.glEnable(gl.GL_BLEND)
        gl.glBlendFunc(gl.GL_SRC_ALPHA, gl.GL_ONE)
        self.marker_list.draw(gl.GL_POINTS)
        gl.glDepthMask(gl.GL_TRUE)
        point = self.camera.screen_offset(rel, self.width, self.height)
        if point is not None and 0 <= point[0] <= self.width and 0 <= point[1] <= self.height:
            label = pyglet.text.Label(f"{self.selected.name} - marker, no resolved image",
                                      font_size=9, color=(238, 190, 200, 225),
                                      anchor_y="bottom")
            label.x, label.y = point[0] + 16, point[1] + 8
            label.draw()

    def _draw_black_hole(self):
        forward, right, up, view = self._basis_view()
        aspect = max(0.2, self.width / max(1, self.height))
        gl.glDisable(gl.GL_DEPTH_TEST)
        gl.glDepthMask(gl.GL_FALSE)
        gl.glDisable(gl.GL_BLEND)
        prog = self.prog_bh
        prog.use()
        prog["u_eye"] = self.eye_rel
        prog["u_forward"] = forward
        prog["u_right"] = right
        prog["u_up"] = up
        prog["u_tan_half"] = math.tan(math.radians(self.camera.fov) / 2.0)
        prog["u_aspect"] = aspect
        prog["u_lensing"] = 1 if self.bh["lensing"] else 0
        prog["u_show_disk"] = 1
        prog["u_show_horizon"] = 1 if self.bh["show_horizon"] else 0
        prog["u_time"] = self.time_if_any()
        self.bh_quad.draw(gl.GL_TRIANGLE_STRIP)
        if self.bh["show_photon"]:
            self.prog_line.use()
            from workbench.engine_math import look_at_rotation
            bh_view = look_at_rotation(right, up, forward, self.eye_rel)
            self.prog_line["u_view"] = bh_view
            self.prog_line["u_proj"] = self.camera.projection(aspect, 0.1, 500.0)
            self.prog_line["u_alpha"] = 0.75
            gl.glEnable(gl.GL_BLEND)
            gl.glBlendFunc(gl.GL_SRC_ALPHA, gl.GL_ONE)
            self.photon_list.draw(gl.GL_LINES)
        gl.glDepthMask(gl.GL_TRUE)

    # -- HUD --------------------------------------------------------------
    def _draw_hud(self):
        w, h = self.width, self.height
        gl.glDisable(gl.GL_DEPTH_TEST)
        gl.glEnable(gl.GL_BLEND)
        gl.glBlendFunc(gl.GL_SRC_ALPHA, gl.GL_ONE_MINUS_SRC_ALPHA)
        self.lbl_hud.width = max(120, w - 36)
        self.scrim.width = min(560, w * 0.62)
        self.scrim.height = 96
        self.scrim.x, self.scrim.y = 0, h - 96
        self.scrim.draw()
        self.lbl_title.text = "UNIVERSE WORKBENCH"
        self.lbl_title.x, self.lbl_title.y = 20, h - 14
        self.lbl_object.text = self.selected.name
        self.lbl_object.x, self.lbl_object.y = 20, h - 36
        self.lbl_group.text = f"{self.selected.group}  |  {self.mode.upper()}  |  {self.scale_mode.upper()} SCALE  |  CAMERA {self.camera.mode.upper()}"
        self.lbl_group.x, self.lbl_group.y = 20, h - 66
        self.lbl_clock.text = (f"{format_utc(self.clock.jd)}   {format_jd(self.clock.jd)}   "
                               f"rate {self.clock.rate_label}{'  (paused)' if self.clock.paused else ''}")
        self.lbl_clock.x, self.lbl_clock.y = w - 20, h - 18
        self.lbl_clock.anchor_x = "right"
        for label in (self.lbl_title, self.lbl_object, self.lbl_group, self.lbl_clock):
            label.draw()

        if self.mode == "blackhole":
            self._draw_eht_panel()
            self.lbl_hud.text = (
                f"MODEL: Schwarzschild (no spin, no charge)  |  r_s = {relativity.schwarzschild_radius_km(self.bh['mass_msun']):.3g} km  |  "
                f"camera {self.bh['distance_rs']:.1f} r_s\n"
                f"horizon 1.0 r_s  |  photon sphere 1.5 r_s  |  shadow edge b_c 2.598 r_s  |  "
                f"lensing {'ON' if self.bh['lensing'] else 'OFF (shadow not drawn)'} (shader approximation)\n"
                f"shader disk = ARTISTIC  |  image = EHT reconstruction at 1.3 mm  |  "
                f"wheel: distance  L: lens  H: shadow edge  P: photon sphere  S: scale")
            self.lbl_hud.x, self.lbl_hud.y = 18, 26
            self.lbl_hud.draw()
        else:
            frame = self.selected.frame
            self.lbl_hud.text = (
                f"FRAME {frame}  |  SIM TIME TDB (clock UTC)  |  UNITS: AU internally, km/AU/ly in labels\n"
                f"fps {self.fps:4.0f}  frame {self.frame_ms:4.1f} ms  |  camera distance {format_distance(self.camera.distance)}  |  "
                f"scale blend {self.scale_blend:.2f}  |  textures {self.texture_bytes / 1048576:.1f} MiB / {self.budget_bytes / 1048576:.0f} MiB"
                + (f"\nfly speed {self.camera.fly_speed * self.camera.speed_multiplier:.2e} m/s" if self.camera.mode == "fly" else ""))
            self.lbl_hud.x, self.lbl_hud.y = 18, 26
            self.lbl_hud.draw()

        caption = ""
        if self.tour_active:
            stop = self.director.stop
            caption = f"{stop.title}   |   {stop.caption}"
            if self.director.exploring:
                caption += "   [exploring - press E to return]"
            if self.narrator_text:
                caption = self.narrator_text
        if caption:
            self.lbl_caption.text = caption
            self.lbl_caption.x, self.lbl_caption.y = 24, 150 if self.mode == "blackhole" else 96
            self.lbl_caption.width = min(980, w - 48)
            self.lbl_caption.draw()
        status = self.status
        if self.clock.clamped:
            status = "At the 1800-2050 coverage limit. The clock stops; it does not extrapolate."
        if self.ai_asked and self.narrator_status:
            status = self.narrator_status
        if status:
            self.lbl_status.text = status
            self.lbl_status.x, self.lbl_status.y = 18, 120 if self.mode == "blackhole" else 66
            self.lbl_status.width = w - 36
            self.lbl_status.draw()
        self.lbl_help.text = (
            "T next stop  Shift+T previous  Y pause tour  E explore/return  Space clock  [ ] rate  , . scrub day  "
            "S scale  M camera  F fly  / search  Tab sources  N local narrator  F3 debug"
        )
        self.lbl_help.x, self.lbl_help.y = 18, 8
        self.lbl_help.width = w - 36
        self.lbl_help.draw()

        if self.tour_active:
            self._draw_timeline()
        if self.sources_open:
            self._draw_sources()
        if self.searching:
            self._draw_search()
        if self.show_debug:
            self._draw_debug()
        if self.show_ai and self.narrator_text:
            self.lbl_ai.text = "LOCAL MODEL (not a source): " + self.narrator_text
            self.lbl_ai.x, self.lbl_ai.y = 24, 140
            self.lbl_ai.width = min(760, w - 48)
            self.lbl_ai.draw()

    def _draw_timeline(self):
        w, h = self.width, self.height
        n = len(self.tour.stops)
        margin = 24
        bar_w = w - margin * 2
        y = h - 118
        for i in range(n):
            x = margin + bar_w * i / n
            width = bar_w / n - 4
            color = (80, 190, 170) if i == self.director.index else (30, 48, 66)
            rect = pyglet.shapes.Rectangle(x, y, width, 5, color=color)
            rect.draw()
        progress = self.director.elapsed / max(1e-6, self.director.stop.duration_s)
        x0 = margin + bar_w * self.director.index / n
        rect = pyglet.shapes.Rectangle(x0, y, (bar_w / n - 4) * min(1.0, progress), 5,
                                       color=(236, 214, 150))
        rect.draw()

    def _draw_eht_panel(self):
        if self.eht_sprite is None:
            return
        w, h = self.width, self.height
        target_w = min(w * 0.34, 440)
        source_w = max(1, self.eht_sprite.image.width)
        source_h = max(1, self.eht_sprite.image.height)
        scale = target_w / source_w
        target_h = source_h * scale
        self.eht_sprite.scale_x = scale
        self.eht_sprite.scale_y = scale
        x = w - target_w - 24
        y = h - 158 - target_h
        self.eht_sprite.x = x
        self.eht_sprite.y = y
        self.eht_sprite.visible = True
        gl.glEnable(gl.GL_BLEND)
        gl.glBlendFunc(gl.GL_SRC_ALPHA, gl.GL_ONE_MINUS_SRC_ALPHA)
        panel = pyglet.shapes.Rectangle(x - 10, y - 10, target_w + 20, target_h + 20,
                                        color=(8, 12, 20))
        panel.opacity = 225
        panel.draw()
        border = pyglet.shapes.Rectangle(x - 10, y - 10, target_w + 20, target_h + 20,
                                         color=(120, 100, 70))
        border.opacity = 120
        border.draw()
        self.eht_sprite.draw()
        self.lbl_eht.text = (
            "OBSERVATION: EHT 2019, M87*, 1.3 mm radio\n"
            "Image: reconstructed brightness, false colour. Emission ring 42 +/- 3 microarcsec; "
            "the shadow is the dark centre.\n"
            "Credit: EHT Collaboration / ESO, CC BY 4.0. Accessed 2026-12-14.\n"
            "MODEL: non-spinning Schwarzschild + artistic disk. Not a fit to the image."
        )
        self.lbl_eht.x, self.lbl_eht.y = x, max(150, y - 12)
        self.lbl_eht.width = target_w
        self.lbl_eht.draw()

    def _draw_sources(self):
        w, h = self.width, self.height
        panel_w = min(700, w * 0.52)
        panel = pyglet.shapes.Rectangle(0, 0, panel_w, h, color=(4, 8, 16))
        panel.opacity = 250
        panel.draw()
        items = list(self.selected.items)
        header = f"SOURCES: {self.selected.name}"
        unknowns = self.selected.unknown
        if self.tour_active:
            allowed = set(self.director.stop.sources)
            scoped = [item for item in items if item.id in allowed]
            if scoped:
                items = scoped
                unknowns = []
                header += f" - stop {self.director.index + 1} cards ({len(items)} of {len(self.selected.items)})"
        subtitle = f"{self.selected.group} - {self.selected.kind} - frame {self.selected.frame}"
        lines = [header, subtitle, ""] + drawer_text(self.selected.name, subtitle, items, unknowns)[2:]
        rows = max(10, (h - 120) // 17)
        self.drawer_scroll = max(0, min(self.drawer_scroll, max(0, len(lines) - rows)))
        shown = lines[self.drawer_scroll:self.drawer_scroll + rows]
        scroll = "  Up/Down: scroll" if len(lines) > rows else ""
        self.lbl_drawer.text = ("\n".join(shown)
                                + f"\n\nTab / Esc: close{scroll}  ({self.drawer_scroll + 1}-{min(len(lines), self.drawer_scroll + rows)} of {len(lines)})")
        self.lbl_drawer.x, self.lbl_drawer.y = 24, h - 24
        self.lbl_drawer.width = max(120, panel_w - 48)
        self.lbl_drawer.draw()

    def _draw_search(self):
        w, h = self.width, self.height
        panel = pyglet.shapes.Rectangle(w * 0.18, h * 0.25, w * 0.5, 300, color=(4, 9, 18))
        panel.opacity = 245
        panel.draw()
        results = "\n".join(f"{r.name}  ({r.group})" for r in self.search_results) or "no match"
        self.lbl_search.text = f"SEARCH TO FLY\n> {self.search_query}\n\n{results}\n\nEnter: fly   Esc: cancel"
        self.lbl_search.x, self.lbl_search.y = w * 0.18 + 20, h * 0.25 + 270
        self.lbl_search.width = w * 0.46
        self.lbl_search.draw()

    def _draw_debug(self):
        gpu = f"{gl.gl_info.get_renderer()}"
        text = (
            f"DEBUG\nfps {self.fps:5.1f}  frame {self.frame_ms:5.1f} ms\n"
            f"renderer: {gpu}\n"
            f"textures {self.texture_bytes / 1048576:.1f} MiB / budget {self.budget_bytes / 1048576:.0f} MiB\n"
            f"cache: {len(self.textures)} loaded, {len(self.texture_failures)} failed\n"
            f"scale {self.scale_mode} blend {self.scale_blend:.3f}\n"
            f"camera {self.camera.mode} distance {self.camera.distance:.3e}\n"
            f"eye-relative anchor {length(self.eye_rel):.3e} m"
        )
        self.lbl_debug.text = text
        self.lbl_debug.x, self.lbl_debug.y = self.width - 360, 10
        self.lbl_debug.draw()

    def _draw_labels(self, transform):
        if not self.show_labels:
            return
        allowed = set(self.body_labels)
        if self.camera.distance < 1.0e9:
            allowed = {self.selected.id}
        for body in sc.solar_bodies(self.clock.jd_tdb, self.catalog):
            if body.id not in allowed:
                continue
            rel = sub(transform.offset(body.position_m), self.eye_rel)
            point = self.camera.screen_offset(rel, self.width, self.height)
            if point is None:
                continue
            if 0 <= point[0] <= self.width and 0 <= point[1] <= self.height:
                label = self.body_labels[body.id]
                label.text = body.name
                label.x = point[0] + 6
                label.y = point[1] + (-16 if body.id == "sun" else 6)
                label.draw()

    # -- events -----------------------------------------------------------
    def on_mouse_drag(self, x, y, dx, dy, buttons, mods):
        if self.camera.mode == "fly":
            self.camera.look(dx, dy)
        else:
            self.camera.orbit(-dx, dy)
        self._enter_explore()

    def on_mouse_scroll(self, x, y, dx, dy):
        if self.mode == "blackhole":
            self.bh["distance_rs"] = max(4.0, min(160.0, self.bh["distance_rs"] * (0.92 ** dy)))
            self.camera.distance_goal = self.bh["distance_rs"]
        else:
            self.camera.zoom(1.15 ** dy)
        self._enter_explore()

    def _escape_action(self):
        if self.sources_open:
            return "sources"
        if self.show_ai:
            return "ai"
        if self.show_debug:
            return "debug"
        return "close"

    def on_key_press(self, symbol, mods):
        shift = bool(mods & key.MOD_SHIFT)
        if self.searching:
            if symbol == key.ENTER:
                if self.search_results:
                    # A search is an exploration: keep the stop for return.
                    if self.tour_active:
                        self._enter_explore()
                    was_flying = self.camera.mode == "fly"
                    if was_flying:
                        self.camera.set_mode("orbit")
                    self._apply_record(self.search_results[0], instant=was_flying)
                self.searching = False
            elif symbol == key.ESCAPE:
                self.searching = False
            elif symbol == key.BACKSPACE:
                self.search_query = self.search_query[:-1]
                self.search_results = self.catalog.search(self.search_query)
            return
        if self.sources_open and symbol in (key.UP, key.DOWN, key.PAGEUP, key.PAGEDOWN):
            step = {key.UP: -1, key.DOWN: 1, key.PAGEUP: -10, key.PAGEDOWN: 10}[symbol]
            self.drawer_scroll = max(0, self.drawer_scroll + step)
            return
        if symbol == key.ESCAPE:
            action = self._escape_action()
            if action == "sources":
                self.sources_open = False
            elif action == "ai":
                self.show_ai = False
            elif action == "debug":
                self.show_debug = False
            else:
                self.close()
        elif symbol == key.TAB:
            self.sources_open = not self.sources_open
            self.drawer_scroll = 0
        elif symbol == key.SLASH:
            self.searching = True
            self.search_query = ""
            self.search_results = self.catalog.search("")
        elif symbol == key.F3:
            self.show_debug = not self.show_debug
        elif symbol == key.SPACE:
            self.clock.paused = not self.clock.paused
        elif symbol == key.BRACKETLEFT:
            self.clock.set_rate_index(self.clock.rate_index - 1)
        elif symbol == key.BRACKETRIGHT:
            self.clock.set_rate_index(self.clock.rate_index + 1)
        elif symbol == key.COMMA:
            self.clock.scrub(-30.0 if shift else -1.0)
        elif symbol == key.PERIOD:
            self.clock.scrub(30.0 if shift else 1.0)
        elif symbol == key.T:
            self._next_stop(1 if not shift else -1)
        elif symbol == key.Y:
            if self.tour_active:
                self.tour_paused = not self.tour_paused
                self.status = "Tour paused." if self.tour_paused else "Tour resumed."
        elif symbol == key.E:
            if self.tour_active:
                if self.director.exploring:
                    self._return_from_explore()
                else:
                    self._enter_explore()
        elif symbol == key.S:
            if self.camera.mode == "fly":
                self.keys.add("s")
            else:
                self._set_scale("exploration" if self.scale_mode == "physical" else "physical")
        elif symbol == key.M:
            self.camera.set_mode("cinematic" if self.camera.mode == "orbit" else "orbit")
            self.status = f"Camera: {self.camera.mode}."
        elif symbol == key.F:
            if self.camera.mode == "fly":
                self.camera.set_mode("orbit")
            else:
                self.camera.fly_speed = max(1000.0, self.camera.distance_goal * 0.12)
                self.camera.speed_multiplier = 1.0
                self.camera.set_mode("fly")
            if self.tour_active:
                self._enter_explore()
        elif symbol == key.R:
            self.camera.set_pose(0.55, 0.12, self.camera.distance_goal, instant=False)
        elif symbol == key.L and self.mode == "blackhole":
            self.bh["lensing"] = not self.bh["lensing"]
        elif symbol == key.H and self.mode == "blackhole":
            self.bh["show_horizon"] = not self.bh["show_horizon"]
        elif symbol == key.P and self.mode == "blackhole":
            self.bh["show_photon"] = not self.bh["show_photon"]
        elif symbol == key.N:
            self.request_narration()
        elif symbol == key.I:
            self.show_ai = not self.show_ai
        elif self.camera.mode == "fly":
            if symbol == key.W:
                self.keys.add("w")
            elif symbol == key.S:
                self.keys.add("s")
            elif symbol == key.A:
                self.keys.add("a")
            elif symbol == key.D:
                self.keys.add("d")

    def on_key_release(self, symbol, mods):
        for name, code in (("w", key.W), ("a", key.A), ("s", key.S), ("d", key.D)):
            if symbol == code:
                self.keys.discard(name)

    def on_text(self, text):
        if self.searching:
            self.search_query += text
            self.search_results = self.catalog.search(self.search_query)

    def request_narration(self):
        if self._ai_thread is not None and self._ai_thread.is_alive():
            return
        self.ai_asked = True
        provider = os.environ.get("WORKBENCH_AI_PROVIDER", "LM Studio")
        model = os.environ.get("WORKBENCH_AI_MODEL", "")
        if not model:
            self.narrator_text = (self.director.scripted_text() if self.tour_active
                                  else self.selected.summary)
            self.narrator_status = ("No local narrator configured. Set WORKBENCH_AI_MODEL after starting "
                                    "LM Studio or Ollama. Showing scripted narration.")
            self.show_ai = False
            self.status = self.narrator_status
            return
        record = self.selected
        stop = self.director.stop if self.tour_active else None
        self.narrator_status = f"Asking {provider} ({model}) on loopback..."
        answer, error = [""], [""]

        def run():
            try:
                if stop is None:
                    from workbench.tour import Stop
                    pseudo = Stop("free", record.name, record.id, 10, record.summary,
                                  record.summary, {}, {}, "physical", ())
                else:
                    pseudo = stop
                port = os.environ.get("WORKBENCH_AI_PORT", "").strip()
                token = os.environ.get("WORKBENCH_AI_TOKEN", "")
                answer[0] = ai.source_guard(ai.narrate(
                    pseudo, record, provider, model,
                    port=int(port) if port else None, token=token), record)
            except Exception as exc:
                error[0] = str(exc)

        self._ai_thread = threading.Thread(target=run, daemon=True)
        self._ai_thread.start()

        def collect():
            if self._ai_thread and self._ai_thread.is_alive():
                pyglet.clock.schedule_once(lambda _dt: collect(), 0.3)
                return
            if answer[0]:
                self.narrator_text = answer[0]
                self.narrator_status = "Local model text (not a source). Press I to hide."
                self.show_ai = True
            elif error[0]:
                self.narrator_status = error[0]
                self.status = error[0]
        pyglet.clock.schedule_once(lambda _dt: collect(), 0.3)

    def on_resize(self, width, height):
        super().on_resize(width, height)


def _arg(argv, flag, default=None):
    if flag in argv:
        index = argv.index(flag)
        if index + 1 < len(argv):
            return argv[index + 1]
    return default


def main(argv=None):
    argv = list(sys.argv[1:] if argv is None else argv)
    width = int(_arg(argv, "--width", "1600"))
    height = int(_arg(argv, "--height", "900"))
    budget = int(_arg(argv, "--texture-budget-mb", "512"))
    delay = float(_arg(argv, "--delay", "1.2"))
    screenshot = _arg(argv, "--screenshot")
    smoke = "--smoke" in argv or screenshot is not None
    start_stop = int(_arg(argv, "--start-stop", "0"))
    catalog_path = _arg(argv, "--catalog", str(Path(__file__).resolve().parent.parent / "data" / "objects.json"))
    tour_path = _arg(argv, "--tour", str(DEFAULT_TOUR))
    catalog = Catalog(catalog_path)
    tour = load_tour(tour_path, catalog)
    try:
        app = Workbench(catalog, tour, width, height, budget, start_stop)
    except BaseException as exc:
        print(f"Universe Workbench could not start: {exc}", file=sys.stderr)
        return 2
    if "--sources" in argv:
        app.sources_open = True
    if "--debug" in argv:
        app.show_debug = True
    if "--tour-run" in argv:
        app.start_tour(tour_start_index(start_stop))
    if smoke:
        print("GL", gl.gl_info.get_version(), gl.gl_info.get_renderer(), flush=True)

        def finish():
            if screenshot:
                try:
                    app.switch_to()
                    image = pyglet.image.get_buffer_manager().get_color_buffer()
                    image.save(screenshot)
                    print("screenshot", screenshot, flush=True)
                except Exception as exc:
                    print("screenshot failed:", exc, file=sys.stderr)
            app.close()
        pyglet.clock.schedule_once(lambda _dt: finish(), delay)
    pyglet.app.run(1 / 60)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
