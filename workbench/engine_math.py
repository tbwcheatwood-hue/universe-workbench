"""Small double-precision vector and matrix helpers (OpenGL column-major)."""
from __future__ import annotations

import math


def add(a, b):
    return (a[0] + b[0], a[1] + b[1], a[2] + b[2])


def sub(a, b):
    return (a[0] - b[0], a[1] - b[1], a[2] - b[2])


def mul(a, s):
    return (a[0] * s, a[1] * s, a[2] * s)


def dot(a, b):
    return a[0] * b[0] + a[1] * b[1] + a[2] * b[2]


def cross(a, b):
    return (a[1] * b[2] - a[2] * b[1],
            a[2] * b[0] - a[0] * b[2],
            a[0] * b[1] - a[1] * b[0])


def length(a):
    return math.sqrt(dot(a, a))


def normalize(a, fallback=(0.0, 0.0, 1.0)):
    n = length(a)
    if n < 1e-15:
        return fallback
    return (a[0] / n, a[1] / n, a[2] / n)


def clamp(value, low, high):
    return low if value < low else high if value > high else value


def identity():
    return (1.0, 0.0, 0.0, 0.0,
            0.0, 1.0, 0.0, 0.0,
            0.0, 0.0, 1.0, 0.0,
            0.0, 0.0, 0.0, 1.0)


def translation(x, y=None, z=None):
    if y is None:
        x, y, z = x
    return (1.0, 0.0, 0.0, 0.0,
            0.0, 1.0, 0.0, 0.0,
            0.0, 0.0, 1.0, 0.0,
            float(x), float(y), float(z), 1.0)


def scaling(value, y=None, z=None):
    if y is None:
        if isinstance(value, (tuple, list)):
            value, y, z = value
        else:
            y = z = value
    return (float(value), 0.0, 0.0, 0.0,
            0.0, float(y), 0.0, 0.0,
            0.0, 0.0, float(z), 0.0,
            0.0, 0.0, 0.0, 1.0)


def rotation_y(angle):
    c, s = math.cos(angle), math.sin(angle)
    return (c, 0.0, -s, 0.0,
            0.0, 1.0, 0.0, 0.0,
            s, 0.0, c, 0.0,
            0.0, 0.0, 0.0, 1.0)


def rotation_z(angle):
    c, s = math.cos(angle), math.sin(angle)
    return (c, s, 0.0, 0.0,
            -s, c, 0.0, 0.0,
            0.0, 0.0, 1.0, 0.0,
            0.0, 0.0, 0.0, 1.0)


def multiply(a, b):
    out = [0.0] * 16
    for col in range(4):
        for row in range(4):
            out[col * 4 + row] = sum(a[k * 4 + row] * b[col * 4 + k] for k in range(4))
    return tuple(out)


def look_at_rotation(right, up, forward, eye):
    """View matrix with an explicit basis; eye in double precision."""
    return (right[0], up[0], -forward[0], 0.0,
            right[1], up[1], -forward[1], 0.0,
            right[2], up[2], -forward[2], 0.0,
            -dot(right, eye), -dot(up, eye), dot(forward, eye), 1.0)


def perspective(fov_y_deg, aspect, near, far):
    f = 1.0 / math.tan(math.radians(fov_y_deg) / 2.0)
    aspect = max(aspect, 1e-6)
    return (f / aspect, 0.0, 0.0, 0.0,
            0.0, f, 0.0, 0.0,
            0.0, 0.0, (far + near) / (near - far), -1.0,
            0.0, 0.0, (2.0 * far * near) / (near - far), 0.0)
