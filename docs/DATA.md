# Pinned data, sources and checksums

Access date for every online item: **2026-12-14**. The offline pack is
`workbench/data/objects.json` plus `assets/images/`. No download happens at
run time.

## Ephemeris

- Model: NASA/JPL **Approximate Positions of the Planets**, Table 1,
  heliocentric J2000 mean ecliptic, 1800-01-01 to 2050-12-31.
  <https://ssd.jpl.nasa.gov/planets/approx_pos.html>
- Moon: abridged Meeus/ELP lunar theory, main periodic terms, rotated to J2000.
- Time scale: TDB for the export frame. The visible clock is UTC. The app uses
  a ten-year Delta T table from 1800 to 2050 for the offset (13.7 s in 1800,
  63.8 s in 2000, about 80 s in 2050, extrapolated). This is a teaching
  approximation, not a navigation-grade time conversion.
- Earth: the JPL row is the Earth-Moon barycentre. The app subtracts
  `q * r_moon`, `q = m_moon / (m_earth + m_moon)`, to report Earth's centre.
  The lunar theory is rotated from the mean equinox of date to J2000.
- Not imported: SPICE kernels, JPL Horizons interpolation, mission ephemerides.
  Coverage ends at the published window; the clock clamps and says so.

### JPL Horizons reference vectors

Centre: Sun body centre (500@10). Reference plane: ecliptic of J2000.0.
Output units: AU and AU/day. Objects: Earth 399 and Moon 301. Times are TDB.

| File | Epoch (JD TDB) | SHA-256 |
| --- | --- | --- |
| `earth-2000.json` | 2451544.5 | `085c0a20892fffcd5de624757fc794c7ba75bdc9e5f60c779da178bb3ed784c7` |
| `earth.json` | 2461041.5 | `89cb38f594ecd45dc34627645382335d2437ee7f4584b71b84ab9aac8ef91634` |
| `moon-2000.json` | 2451544.5 | `811fda65a3acaec5c461b23d07336d04ea211eb31ae3a6794f2c25f548086ea4` |
| `moon.json` | 2461041.5 | `45db6d2ed85c8e391251b5f8ad883dc72b6c569503d123ded86cfb180186b187` |
| `earth-1800.json` | 2378487.5 | `eea7143f17884f9bd48b278a415e45da663817a07067329034e185d0befd18c0` |
| `earth-2050.json` | 2469958.5 | `effcdbc6fb83d3055f517be85e12ca33c3cbd561c63e27bee4dc62e99fdb1941` |
| `moon-1800.json` | 2378487.5 | `ee5835cb52de549f06b52b7c729638f1d421ac25af8f6f29b0550352879005e2` |
| `moon-2050.json` | 2469958.5 | `074cba01c416f46d82dcee2840b17d1c1087e7a9c9a5453e1703ce4de1bbd13b` |

The raw API responses are stored unchanged. Tests parse the `$$SOE` block and
compare positions in AU. Measured errors: Earth 1,990 km (2000), 4,524 km
(2026), 9,815 km (2050); geocentric Moon 167 km (2000), 111 km (2026), 171 km
(1800), 71 km (2050).

## Images

| File | Source | Rights | SHA-256 |
| --- | --- | --- | --- |
| `earth-night.jpg` | NASA Earth Observatory / NOAA, *Earth at Night* (2012 Suomi NPP composite), downsampled to 4096x2048 | Public domain | `5007b29dd5c9b76499a36e348cb282bfbf33f9b94ec7de0d21d56a3c08285de2` |
| `moon.jpg` | NASA SVS / LRO *CGI Moon Kit* global colour map, 1024x512, not downsampled | Public domain | `4375f043401262b7e2cbed44f905a220f2ffa74171551a3d63966056ede1cc90` |
| `eht-m87-2019.jpg` | EHT Collaboration / ESO, M87* first image (eso1907a), 980x571 | CC BY 4.0 | `71ff0097ac6c8b85be4ef61990c1b8c7c2b654959ba7bc92f7375f025bb0a1b2` |

Source pages:

- <https://visibleearth.nasa.gov/images/79765/earth-at-night>
- <https://svs.gsfc.nasa.gov/4720>
- <https://www.eso.org/public/images/eso1907a/>

## Exoplanet slice

Pinned from the NASA Exoplanet Archive TAP service on 2026-12-14, table `ps`,
object `TRAPPIST-1 e`. Values used:

| Field | Value | Row / note |
| --- | --- | --- |
| Radius | 0.92 +/- 0.013 Earth radii | Agol et al. 2021 |
| Orbital period | 6.101013 d | Agol et al. 2021 |
| Semi-major axis | 0.02925 AU | Archive row |
| Equilibrium temperature | 251 K | Gillon et al. 2017; model-dependent |
| Detection method | Transit | Archive |
| Distance | 40.7 ly | Archive / literature |
| Eccentricity | unknown in the pinned slice | not filled |
| Distance | 40.7 ly (12.5 pc), approximate | separate NASA Exoplanet Catalog item; TAP row has `sy_dist = null` |
| Atmosphere, surface | unknown | no resolved data |

The raw TAP response is stored in `workbench/data/exoplanet/trappist-1e.json`
(SHA-256 `2aebb9515d8f92bf535b6768173aafaf562e053a72c602bb7f0d2817436ff11c`).
Archive table DOI: 10.26133/NEA12. The archive asks for acknowledgment and
citation of the original papers, so its item does not claim a public-domain
dedication.

The archive holds several literature rows with different values. The app does
not average them; it names the row it used and keeps the uncertainty.

- <https://exoplanetarchive.ipac.caltech.edu/docs/TAP/usingTAP.html>
- <https://ui.adsabs.harvard.edu/abs/2021PSJ.....2....1A/abstract>
- <https://ui.adsabs.harvard.edu/abs/2017Natur.542..456G/abstract>

## M87*

- Paper: EHT Collaboration, *First M87 Event Horizon Telescope Results I*,
  ApJL 875, L1 (2019), <https://doi.org/10.3847/2041-8213/ab0ec7>.
- Values displayed: mass 6.5 +/- 0.7 billion solar masses; distance
  16.8 +/- 0.8 Mpc; emission-ring diameter 42 +/- 3 microarcseconds; 1.3 mm
  radio. The shadow is the dark central depression, not the 42 microarcsecond
  ring.
- Image rights: CC BY 4.0, EHT Collaboration / ESO.
- Model: Schwarzschild, no spin, no charge, no MHD. The disk is an artistic
  visualization. The shader is an approximation, not a validated solver.
