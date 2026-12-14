"""Schwarzschild black-hole physics, numerical integration and its checks.

The lab starts with a non-spinning, uncharged black hole.  This module owns the
numbers the UI reports; the shader is a separate, visibly approximate lens model
and is never called physically accurate.
"""
from __future__ import annotations

from dataclasses import dataclass
from math import acos, pi, sqrt, sin, cos

B_CRITICAL_RS = 1.5 * sqrt(3.0)          # 3*sqrt(3)/2, in units of r_s
PHOTON_SPHERE_RS = 1.5
HORIZON_RS = 1.0
ISCO_RS = 3.0
EHT_2019_DOI = "https://doi.org/10.3847/2041-8213/ab0ec7"
EHT_2019_IMAGE = "https://www.eso.org/public/images/eso1907a/"


class RelativityError(ValueError):
    pass


def schwarzschild_radius_km(mass_msun: float) -> float:
    """2GM/c^2 for a mass in solar masses, in km."""
    if mass_msun <= 0:
        raise RelativityError("Mass must be positive.")
    return 2.953_250_08 * mass_msun


def clock_rate(r_rs: float) -> float:
    """Rate of a stationary clock at r, compared with one at infinity."""
    if r_rs <= HORIZON_RS:
        raise RelativityError("A stationary clock needs r > r_s.")
    return sqrt(1.0 - 1.0 / r_rs)


def shadow_angular_radius_rad(observer_r_rs: float) -> float:
    """Angular radius of the shadow seen by a static observer at r.

    sin(alpha) = b_c * sqrt(1 - r_s/r) / r.  As r -> infinity this tends to
    b_c / r, and the observer must stay outside the photon sphere.
    """
    if observer_r_rs <= PHOTON_SPHERE_RS:
        raise RelativityError("Place the observer outside the photon sphere (r > 1.5 r_s).")
    return _asin(B_CRITICAL_RS * sqrt(1.0 - 1.0 / observer_r_rs) / observer_r_rs)


def _asin(value: float) -> float:
    from math import asin
    return asin(max(-1.0, min(1.0, value)))


def weak_field_deflection_rad(b_rs: float) -> float:
    """First two weak-field terms, 2 r_s/b + 15 pi/16 (r_s/b)^2."""
    if b_rs <= 0:
        raise RelativityError("Impact parameter must be positive.")
    x = 1.0 / b_rs
    return 2.0 * x + 15.0 * pi / 16.0 * x * x


@dataclass(frozen=True)
class RayResult:
    outcome: str
    deflection_rad: float
    phi_total_rad: float
    steps: int
    b_rs: float


def integrate_ray(b_rs: float, *, step: float = 2.0e-4, max_phi: float = 4.0 * pi) -> RayResult:
    """Integrate an incoming equatorial null geodesic.

    Uses u'' = -u + 3/2 u^2 (r_s = 1, u = r_s/r) with fixed-step RK4 in the
    azimuth phi.  A capture is u >= 1; an escape is u < 0 with u decreasing
    after the ray has passed the hole.  The photon starts at u = 0 with
    du/dphi = 1/b, i.e. at infinity.
    """
    if not (1.0 < b_rs <= 1.0e5):
        raise RelativityError("Impact parameter must be between 1 and 100000 r_s.")
    if not (1.0e-6 <= step <= 1.0e-2):
        raise RelativityError("Step must be between 1e-6 and 1e-2 rad.")
    u, w, phi = 0.0, 1.0 / b_rs, 0.0

    def f(x: float) -> float:
        return -x + 1.5 * x * x

    steps = 0
    while phi < max_phi:
        previous_u = u
        previous_phi = phi
        k1u, k1w = w, f(u)
        k2u, k2w = w + 0.5 * step * k1w, f(u + 0.5 * step * k1u)
        k3u, k3w = w + 0.5 * step * k2w, f(u + 0.5 * step * k2u)
        k4u, k4w = w + step * k3w, f(u + step * k3u)
        u += step * (k1u + 2 * k2u + 2 * k3u + k4u) / 6.0
        w += step * (k1w + 2 * k2w + 2 * k3w + k4w) / 6.0
        phi += step
        steps += 1
        if u >= 1.0:
            return RayResult("captured", 0.0, phi, steps, b_rs)
        if u <= 0.0:
            if phi <= pi:
                return RayResult("numerical chord", 0.0, phi, steps, b_rs)
            # Linear interpolation to u = 0 removes the step-size bias from
            # the deflection angle (important at large impact parameters).
            fraction = previous_u / max(1e-300, previous_u - u)
            phi_zero = previous_phi + fraction * step
            return RayResult("escaped", phi_zero - pi, phi_zero, steps, b_rs)
    return RayResult("integration limit", 0.0, phi, steps, b_rs)


def critical_impact_scan(*, low: float = 2.0, high: float = 3.2,
                         tolerance: float = 1.0e-4, step: float = 2.0e-4) -> float:
    """Bisection for the capture threshold; should return 3*sqrt(3)/2."""
    lo_out = integrate_ray(low, step=step).outcome
    hi_out = integrate_ray(high, step=step).outcome
    if lo_out != "captured" or hi_out == "captured":
        raise RelativityError("The scan needs a captured lower bound and an escaping upper bound.")
    while high - low > tolerance:
        mid = 0.5 * (low + high)
        if integrate_ray(mid, step=step).outcome == "captured":
            low = mid
        else:
            high = mid
    return 0.5 * (low + high)


def shadow_ratio_check(observer_r_rs: float = 1.0e4) -> dict:
    """Compare the exact static-observer shadow with the far-field limit."""
    exact = shadow_angular_radius_rad(observer_r_rs)
    far = B_CRITICAL_RS / observer_r_rs
    return {"exact_rad": exact, "far_field_rad": far, "relative_difference": abs(exact - far) / far}


def catalog_facts() -> dict:
    """The fixed values the lab displays, with their validation state."""
    return {
        "model": "Schwarzschild (non-spinning, uncharged)",
        "horizon_rs": HORIZON_RS,
        "photon_sphere_rs": PHOTON_SPHERE_RS,
        "isco_rs": ISCO_RS,
        "critical_impact_rs": B_CRITICAL_RS,
        "integrator": "RK4 on u'' = -u + 3u^2/2 (u = r_s/r), step 2e-4 rad",
        "validated": [
            "capture threshold reproduced by bisection to 1e-4 r_s",
            "weak-field deflection agrees with 2/b + 15pi/16b^2",
            "clock ratio and shadow angle checked against closed forms",
        ],
        "not_modelled": "black-hole spin, charge, magnetohydrodynamics, radiative transfer",
    }


__all__ = [
    "B_CRITICAL_RS", "PHOTON_SPHERE_RS", "HORIZON_RS", "ISCO_RS", "EHT_2019_DOI",
    "EHT_2019_IMAGE", "RelativityError", "RayResult", "schwarzschild_radius_km",
    "clock_rate", "shadow_angular_radius_rad", "weak_field_deflection_rad",
    "integrate_ray", "critical_impact_scan", "shadow_ratio_check", "catalog_facts",
]
