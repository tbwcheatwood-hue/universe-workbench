# Verification record

Recorded 2026-12-14 on the user's Linux machine.

## Environment

| Item | Value |
| --- | --- |
| Kernel | Linux 7.0.0-48-generic (Ubuntu) |
| Display | X11/XWayland, `DISPLAY=:0` |
| GPUs | 2 x NVIDIA GeForce RTX 3050, 6144 MiB each |
| Driver | 595.112.07 |
| OpenGL reported by the driver | 3.3, `NVIDIA GeForce RTX 3050/PCIe/SSE2` |
| Python | 3.14.4 |
| Pyglet | 2.1.19 |
| Pillow | 13.0.0 |

The GL context in this test came from GPU 0. The app printed the renderer
string above; it does not claim that `--gpu 1` moved the context.

## Tests

```sh
./.venv/bin/python -m unittest discover -s tests -v
```

Result: **96 tests, OK**, about 0.25 s. Coverage:

- Earth and Moon against eight pinned JPL Horizons vectors;
- ray capture threshold by bisection; weak-field deflection; shadow angle;
  clock rate; Schwarzschild radius;
- catalogue and evidence validation (rights, access date, https, kind);
- tour route, source references, coverage rejection, pause/explore/resume;
- tour camera modes, black-hole camera distance, source-list validation;
- clock bounds, rate reversal, non-finite rejection, and the last UTC second
  inside the TDB bound;
- scale continuity, camera up/orientation, fly-mode exit, body colours,
  star-size clamp, LOD selection, marker directions;
- shader edge order, packaging and launcher checks;
- offline narrator error path, scripted fallback, proposal filtering, source
  guard.

Measured ephemeris differences from Horizons:

| Body | Epoch | Position error |
| --- | --- | --- |
| Earth | 1800-01-01 | 3,790 km |
| Earth | 2000-01-01 | 1,990 km |
| Earth | 2026-01-01 | 4,524 km |
| Earth | 2050-06-01 | 9,815 km |
| Moon (geocentric) | 1800-01-01 | 171 km |
| Moon (geocentric) | 2000-01-01 | 167 km |
| Moon (geocentric) | 2026-01-01 | 111 km |
| Moon (geocentric) | 2050-06-01 | 71 km |

These are teaching-grade elements, not navigation data. The Moon model's
error is not a claim of sub-kilometre accuracy.

## Black-hole checks

- Analytic critical impact parameter: `2.598076211353316 r_s`.
- Numeric bisection with RK4, step 2e-4: within 5e-3 r_s of the analytic value.
- 2.55 r_s: captured. 2.65 r_s: escaped.
- Weak field at b=200 r_s: within 0.1% of `2/b + 15*pi/(16 b^2)`.
- Shadow ratio at r=1e5 r_s: within 1e-4 of the far-field limit.
- Clock rate at 4 r_s: sqrt(0.75), exact to 1e-12.

The screen shader is **not** part of these checks. The UI labels it as an
approximation.

## Rendering and tour

Commands used (each exit code 0):

```sh
./run.py --smoke --screenshot /tmp/earth.png --delay 3 --start-stop 1
./run.py --smoke --screenshot /tmp/moon.png  --delay 3 --start-stop 2
./run.py --smoke --screenshot /tmp/solar.png --delay 3 --start-stop 3
./run.py --smoke --screenshot /tmp/exo.png   --delay 3 --start-stop 4
./run.py --smoke --screenshot /tmp/bh.png    --delay 3 --start-stop 5
./run.py --smoke --screenshot /tmp/src.png   --delay 3 --start-stop 1 --sources
```

The screenshots were refreshed after the camera-up, ecliptic-to-world and
stop-card fixes.

- All five stops drew without a draw error in the final runs.
- The Earth night map, Moon map and EHT image loaded; texture use reported
  48.1 MiB at 1280x800.
- The black-hole shadow centre sampled `(0, 0, 0)` in the PNG.
- The EHT panel and the model were visible side by side.
- The Sources drawer showed rights, access date and content kinds.
- Frame time at 1280x800 with vsync: 16.7 ms, 60 fps at stops 1, 2, 3, 4 and 5.
  This is a vsync-capped number, not a measurement of spare capacity.

Screenshots in `docs/screenshots/` are these captures, not mock-ups. They were
taken from this build at 1280x800.

## Optional narrator

Both local runtimes answered a model-list request during the session:
Ollama on 127.0.0.1:11434 (17 models) and LM Studio on 127.0.0.1:1234 (16
models). A real narration request to the installed Ollama model returned text
grounded in the TRAPPIST-1 e record. The small model added an incorrect claim
that the record says nothing about the orbit; the UI labels model text as "not
a source" and the drawer keeps the measured period. The guided tour does not
depend on either runtime.

## Not verified

- Windows and macOS: no build, no launcher.
- 4K rendering and long sessions.
- Using both GPUs for one scene; the renderer used one card.
- Hard VRAM caps. The texture budget is a software limit and an estimate.
- Spin, charge, MHD or radiative transfer: not implemented.
- The N-body sandbox and run comparison: not implemented in this release.
- Any claim that the shader matches a numerical geodesic solution: rejected
  by design; the shader is labelled approximate.
