# Universe Workbench

**A native desktop sky atlas, JPL ephemeris player and black-hole physics lab.**
The first playable release is the five-stop tour **Earth to a Black Hole**. It
works offline, with no language model and no network connection.

![Earth at night](docs/screenshots/earth-night.png)

| Moon | Solar System, time running |
| --- | --- |
| ![Moon](docs/screenshots/moon.png) | ![Solar System](docs/screenshots/solar-system.png) |
| **TRAPPIST-1 e, a sky marker** | **Black-hole lab: EHT image and model** |
| ![Exoplanet](docs/screenshots/trappist-1e.png) | ![Black hole](docs/screenshots/black-hole.png) |
| **Sources drawer for a tour stop** | |
| ![Sources drawer](docs/screenshots/sources-drawer.png) | |

All pictures are real captures from this build at 1280x800. They are not
mock-ups. See [`docs/screenshots/`](docs/screenshots/) for the full set.

## Status

- **Linux: verified** on this machine with one NVIDIA RTX 3050 (6 GiB),
  OpenGL 3.3, Pyglet 2.1.19 and Python 3.14.4.
- **Windows and macOS: not built, not verified.** The code is Python and
  Pyglet, so a port is plausible, but no installer or test result exists yet.
  Treat those targets as unverified.
- The screenshots above are from this build. They are not mock-ups.

## What the first release does

- **Five guided stops**: Earth at night, the Moon, a time-controlled Solar
  System, TRAPPIST-1 e, and the M87* black-hole lab.
- **Camera-relative double-precision scene.** Positions are computed in
  metres as Python floats; only offsets from the eye reach the GPU. The
  selected object is tracked by id, so switching physical and exploration
  scale does not jump at the origin.
- **Time controls** with a bounded 1800-2050 clock. The clock stops at the
  edge instead of extrapolating.
- **Sources drawer** for every object: access date, rights, and whether each
  item is an observation, reconstruction, measurement, ephemeris, simulation
  or illustration.
- **Black-hole lab** with a non-spinning Schwarzschild model, camera distance
  in Schwarzschild radii, lensing toggle, horizon and photon-sphere overlays,
  and the 2019 EHT image shown next to the model with an explanation of why
  they differ.
- **Editable tour project** (`workbench/data/tours/earth_to_black_hole.json`)
  with keyframes, captions, scripted narration, stopping points and source
  cards. Pause, fly away, and return without losing the place.
- **Optional local narrator** for LM Studio and Ollama, on loopback only. No
  model is required and no model ships with the app.

## Install on Linux

Get the code, then install it for the current user. No root password is
needed:

```sh
git clone https://github.com/tbwcheatwood-hue/universe-workbench.git
cd universe-workbench
sh packaging/install-linux.sh
```

This copies the app to `~/.local/share/universe-workbench`, creates a private
virtual environment, and writes:

- `~/.local/bin/universe-workbench` - command-line launcher.
- `~/.local/share/applications/universe-workbench.desktop` - menu entry.

Start it from the application menu or with:

```sh
universe-workbench
universe-workbench --start-stop 5
```

If you use a desktop with a Desktop folder, copy the menu entry there to make a
shortcut:

```sh
cp ~/.local/share/applications/universe-workbench.desktop ~/Desktop/
chmod +x ~/Desktop/universe-workbench.desktop
gio set ~/Desktop/universe-workbench.desktop metadata::trusted true 2>/dev/null || true
```

To remove the install, delete `~/.local/share/universe-workbench`, the launcher
and the menu entry. User data is not stored in those paths.

## Run from the checkout

```sh
cd universe-workbench
./setup.sh                 # creates .venv, installs Pyglet and Pillow
./run.sh                   # atlas, 1600x900
./run.sh --start-stop 1    # open on tour stop 1
```

Requirements: Python 3.10 or newer, a working X11 or XWayland display, and an
OpenGL 3.3 driver. Python Tk is not used. `setup.sh` installs Python packages
only; it never uses `sudo`.

GPU selection hint (best effort):

```sh
./run.sh --gpu 1
```

GLX owns device choice on Linux. The launcher sets the NVIDIA PRIME/offload
hints before Pyglet creates a context, and the app prints the renderer string
the driver actually gave it. On this machine both cards are identical RTX
3050s and the context came from GPU 0; the app does not claim otherwise.

Texture budget (estimate, not a hard driver allocation):

```sh
./run.sh --texture-budget-mb 256
```

## Controls

| Input | Action |
| --- | --- |
| Drag / wheel | Orbit / zoom (wheel changes camera distance in the black-hole lab) |
| `T` / `Shift+T` | Next / previous tour stop |
| `Y` | Pause or resume the tour |
| `E` | Explore freely, then return to the same place |
| `Space` | Pause or resume the simulation clock |
| `[` `]` | Slower / faster time rate |
| `,` `.` | Scrub one day back or forward (`Shift` = 30 days) |
| `S` | Physical or exploration scale |
| `M` | Orbit or cinematic camera |
| `F` | Free flight (`W A S D`, drag to look, wheel for speed) |
| `/` | Search to fly; type a name and press Enter |
| `Tab` | Open or close the Sources drawer |
| `L` / `H` / `P` | Lensing / shadow-edge overlay / photon-sphere overlay (black-hole lab) |
| `N` | Ask the optional local narrator |
| `F3` | Debug panel: frame time, fps, renderer, texture cache, VRAM budget |
| `Esc` | Close a panel, then close the app |

## Tour authoring

A tour is a JSON project, not UI code. Each stop sets an object, a camera
keyframe, a time and rate, a scale, a caption, scripted narration, and the
source cards it is allowed to show. The loader rejects an unknown object, a
source the object does not own, a rate outside the presets, or a date outside
1800-2050.

```json
{
  "id": "earth-night",
  "object": "earth",
  "camera": {"mode": "orbit", "distance_m": 26000000, "yaw": 0.18, "pitch": 0.05},
  "time": {"jd": 2461040.5, "rate": "Real time", "paused": true},
  "scale": "physical",
  "caption": "City lights trace where people live.",
  "narration": "Scripted text that always works offline.",
  "sources": ["S-EARTH-NIGHT", "S-EARTH-FACT"]
}
```

Editing is done in the JSON file. A drag-and-drop timeline editor is not in
this release; the runtime timeline, captions and source cards are.

## Data and provenance

Every object record lives in `workbench/data/objects.json`. Each evidence item
has a source URL, access date (2026-12-14), rights statement and content kind.
The loader refuses an item without those fields. See
[`docs/DATA.md`](docs/DATA.md) for the pinned sources and checksums.

- **Ephemeris**: JPL approximate planetary elements, J2000 ecliptic, valid
  1800-2050, plus an abridged Meeus lunar theory. Eight JPL Horizons vector
  samples (Earth and Moon, four epochs) are stored under
  `workbench/data/horizons/` and the tests compare
  against them. Measured agreement: Earth 1,990 km in 2000, 4,524 km in 2026
  and 9,815 km in 2050; the Moon's geocentric position 167 km in 2000, 111 km
  in 2026 and 171 km in 1800. The JPL Earth row is the Earth-Moon barycentre;
  the app subtracts the lunar mass-ratio offset to get Earth's centre.
- **Exoplanet**: a pinned NASA Exoplanet Archive slice for TRAPPIST-1 e.
  Radius 0.92 +/- 0.013 Earth radii, period 6.101013 days, distance 40.7 ly,
  detection method transit. Surface, atmosphere and eccentricity are marked
  unknown. The 3D object is a marker, not a surface.
- **Black hole**: the EHT 2019 M87* image is an observation reconstruction at
  1.3 mm, credited EHT Collaboration / ESO, CC BY 4.0. The 3D object is a
  simulation with an artistic disk, not a fit to that image.
- **Textures**: NASA Earth at Night (public domain, 2012 composite), downsampled
  to 4096x2048, and the NASA SVS/LRO Moon colour map (public domain), already
  1024x512. All other planet surfaces are procedural illustrations.

There is no Gaia sample, spacecraft photo collection, or large catalogue
download in this release. The starter pack is small on purpose.

## Physics and honesty

The CPU model in `workbench/relativity.py` integrates the Schwarzschild null
geodesic equation `u'' + u = 3u^2/2` with RK4. The tests check:

- capture threshold by bisection against `3*sqrt(3)/2 = 2.598076 r_s`;
- deflection at large impact parameter against `2/b + 15*pi/(16 b^2)`;
- shadow angle and clock rate against closed forms;
- 2.55 r_s captured and 2.65 r_s escaped.

The screen lens shader is a **first-order visual approximation**. The UI says
so. It is not presented as a validated radiative-transfer or MHD model. Spin,
charge, magnetohydrodynamics and a physical disk are not modelled.

## Performance

Measured at 1280x800 on one RTX 3050 through XWayland, with vsync on:

- 60 fps, 16.7 ms frame time, tour stop 1 (Earth) and stop 5 (black hole);
- 48.1 MiB of GPU textures (Earth night map 4096x2048, Moon map, EHT image);
- texture budget is reported and enforced in software, not by the driver.

This is a vsync-capped measurement, not a headroom benchmark. 4K, both GPUs
at once, and long sessions are unverified. The app does not pool the two 6 GiB
cards and does not claim 12 GiB.

## Optional local narrator

Set a model name from a running local server:

```sh
WORKBENCH_AI_PROVIDER="Ollama" WORKBENCH_AI_MODEL="llama3.2" ./run.sh
# or: WORKBENCH_AI_PROVIDER="LM Studio" WORKBENCH_AI_MODEL="qwen2.5-7b-instruct"
# optional: WORKBENCH_AI_PORT, WORKBENCH_AI_TOKEN
```

Requests go to a literal `127.0.0.1` connection, do not follow redirects and do
not use proxy environment variables. The prompt contains only the selected
object's evidence record. The model can propose object ids, and the app keeps
only ids that exist; it cannot edit source records. Narrative text is labelled
as model output, and scripted text remains available. With no server, pressing
`N` shows a clear message and the tour continues.

## Tests

```sh
cd universe-workbench
./.venv/bin/python -m unittest discover -s tests -v
./run.py --smoke --screenshot /tmp/shot.png --delay 2   # needs a display
```

96 tests cover the ephemeris samples, lensing limits, provenance rules, tour
loading and resume, tour camera/source validation, time bounds and the UTC/TDB
end boundary, scale continuity, camera orientation and fly-mode exit, star size
clamping, shader edge order, packaging, and the offline narrator fallback. See [`docs/VERIFICATION.md`](docs/VERIFICATION.md)
for the recorded results.

## Project layout

```text
universe-workbench/
├── run.py                  entry point and CLI
├── setup.sh                create the local virtual environment
├── run.sh                  launcher used by the desktop entry
├── workbench/
│   ├── ephemeris.py        JPL approximate elements and lunar theory
│   ├── timebase.py         UTC/TDB clock, Delta T table and bounds
│   ├── catalog.py          object and evidence-card loader
│   ├── provenance.py       source-card rules and text
│   ├── tour.py             JSON tour loader, director and resume state
│   ├── relativity.py       Schwarzschild CPU reference model
│   ├── ai.py               optional loopback-only local narrator
│   ├── render/
│   │   ├── app.py          window, HUD, tour, drawers and black-hole lab
│   │   ├── camera.py       orbit, free-flight and cinematic cameras
│   │   ├── scene.py        frames, scale compression and body positions
│   │   └── shaders.py      sphere, star, marker and lens shaders
│   └── data/               objects, tours, Horizons samples, exoplanet slice
├── assets/images/          Earth, Moon and EHT textures
├── tests/                  96 unittest checks
├── docs/                   data notes, verification and screenshots
└── packaging/              tarball, desktop entry, icon and Linux installer
```

## How it works

1. The clock converts UTC to TDB with a Delta T table. It clamps at 1800 and
   2050; it never extrapolates past the ephemeris coverage.
2. `ephemeris.py` returns heliocentric positions in metres. The scene rotates
   the J2000 ecliptic to a Y-up view and compresses large offsets only for the
   exploration view. The physical view keeps true distances.
3. The renderer subtracts the eye position in double precision before it sends
   floats to OpenGL. This avoids losing precision at deep-space distances.
4. A tour stop selects an object, camera pose, time, scale and a list of source
   cards. The drawer shows only cards owned by that stop.
5. The black-hole lab uses a validated CPU reference model for numbers. The
   screen lens is a labelled visual approximation, not a fit to the EHT image.

## Packaging

```sh
sh packaging/build-tarball.sh          # dist/universe-workbench-0.1.0.tar.gz
sh packaging/install-linux.sh          # user-level install in ~/.local
```

The installer copies the source, creates a virtual environment, writes a
`universe-workbench` launcher and a desktop menu entry. No root is needed.

## Known gaps in this release

- No interactive N-body sandbox, run comparison or drift diagnostics yet.
- No tour timeline editor GUI; editing is in JSON.
- No Gaia catalogue, galaxy image collection or spacecraft gallery.
- No SPICE kernel import; JPL approximate elements only.
- No black-hole spin module. That must be a separate, validated module.
- Windows and macOS are unverified and have no launcher.
- The second GPU is not used by the renderer in this build.
- Planet surfaces other than Earth and the Moon are procedural.

## Credits and rights

Application code is proprietary; all rights reserved. Bundled media keeps the
rights recorded in its evidence item: NASA/NOAA public-domain imagery, NASA SVS
and LRO public-domain lunar data, and the EHT Collaboration / ESO M87* image
under CC BY 4.0. If you reuse an image, follow the link in its source card.
