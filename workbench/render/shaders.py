"""GLSL 330 core sources for the native renderer.

The black-hole fragment shader is a first-order visual lens: it bends the view
ray toward the hole and draws an artistic disk.  It is labelled approximate in
the UI.  The validated model is the CPU integration in workbench/relativity.py.
"""

SPHERE_VERT = """
#version 330 core
in vec3 position;
in vec3 normal;
in vec2 texcoord;
uniform mat4 u_model;
uniform mat4 u_view;
uniform mat4 u_proj;
out vec3 v_normal;
out vec3 v_world;
out vec3 v_local;
out vec2 v_uv;
void main() {
    vec4 world = u_model * vec4(position, 1.0);
    v_world = world.xyz;
    v_normal = normalize(mat3(u_model) * normal);
    v_local = position;
    v_uv = texcoord;
    gl_Position = u_proj * u_view * world;
}
"""

SPHERE_FRAG = """
#version 330 core
in vec3 v_normal;
in vec3 v_world;
in vec3 v_local;
in vec2 v_uv;
uniform sampler2D u_diffuse;
uniform int u_has_diffuse;
uniform int u_night_map;
uniform vec3 u_base;
uniform vec3 u_sun_dir;
uniform vec3 u_eye;
uniform float u_time;
uniform int u_kind;
out vec4 frag;

float hash(vec3 p) {
    p = fract(p * 0.3183099 + vec3(0.71, 0.113, 0.419));
    p *= 17.0;
    return fract(p.x * p.y * p.z * (p.x + p.y + p.z));
}

void main() {
    vec3 n = normalize(v_normal);
    vec3 light = normalize(u_sun_dir);
    vec3 view = normalize(u_eye - v_world);
    float diff = max(dot(n, light), 0.0);
    vec3 albedo = u_base;
    if (u_has_diffuse == 1) {
        albedo = texture(u_diffuse, v_uv).rgb;
    }
    if (u_night_map == 1) {
        float night = 1.0 - smoothstep(-0.15, 0.35, dot(n, light));
        vec3 lights = texture(u_diffuse, v_uv).rgb;
        vec3 col = albedo * 0.035 + lights * (0.12 + 1.55 * night);
        float limb = 0.55 + 0.45 * max(dot(n, view), 0.0);
        frag = vec4(col * limb, 1.0);
        return;
    }
    if (u_kind == 1) {
        float band = sin(v_local.y * 34.0 + sin(v_local.x * 7.0 + u_time * 0.03) * 1.6);
        float mott = hash(floor(v_local * 42.0)) - 0.5;
        albedo *= 0.86 + 0.13 * band + 0.05 * mott;
    } else if (u_kind == 2) {
        float chips = hash(floor(v_local * 55.0));
        albedo *= 0.82 + 0.28 * smoothstep(0.55, 0.95, chips);
    } else {
        float mott = hash(floor(v_local * 36.0));
        albedo *= 0.92 + 0.10 * mott;
    }
    float rim = pow(1.0 - max(dot(n, view), 0.0), 3.0);
    vec3 col = albedo * (0.035 + 1.18 * diff) + vec3(0.20, 0.34, 0.55) * rim * 0.22;
    frag = vec4(col, 1.0);
}
"""

SUN_FRAG = """
#version 330 core
in vec3 v_normal;
in vec3 v_world;
in vec3 v_local;
uniform vec3 u_eye;
uniform float u_time;
out vec4 frag;

float hash(vec3 p) {
    p = fract(p * 0.3183099 + vec3(0.31, 0.71, 0.113));
    p *= 17.0;
    return fract(p.x * p.y * p.z * (p.x + p.y + p.z));
}

void main() {
    float cells = hash(floor(v_local * 26.0 + vec3(0.0, u_time * 0.02, 0.0)));
    float bands = 0.5 + 0.5 * sin(v_local.y * 38.0 + cells * 2.4);
    vec3 hot = vec3(1.0, 0.86, 0.52);
    vec3 cool = vec3(1.0, 0.35, 0.06);
    vec3 col = mix(cool, hot, 0.4 + 0.45 * bands);
    vec3 view = normalize(u_eye - v_world);
    float rim = pow(1.0 - max(dot(normalize(v_normal), view), 0.0), 2.2);
    col += vec3(1.0, 0.55, 0.16) * rim * 0.85;
    frag = vec4(col * 1.35, 1.0);
}
"""

STAR_VERT = """
#version 330 core
in vec3 position;
in vec4 color;
in float size;
uniform mat4 u_view_rot;
uniform mat4 u_proj;
uniform float u_pixel_scale;
uniform float u_max_size;
out vec4 v_color;
void main() {
    v_color = color;
    gl_PointSize = clamp(size * u_pixel_scale, 1.0, u_max_size);
    gl_Position = u_proj * u_view_rot * vec4(position, 1.0);
}
"""

STAR_FRAG = """
#version 330 core
in vec4 v_color;
out vec4 frag;
void main() {
    vec2 p = gl_PointCoord * 2.0 - 1.0;
    float d = dot(p, p);
    if (d > 1.0) discard;
    float a = (1.0 - d) * v_color.a;
    frag = vec4(v_color.rgb * a, a);
}
"""

LINE_VERT = """
#version 330 core
in vec3 position;
in vec4 color;
uniform mat4 u_view;
uniform mat4 u_proj;
out vec4 v_color;
void main() {
    v_color = color;
    gl_Position = u_proj * u_view * vec4(position, 1.0);
}
"""

LINE_FRAG = """
#version 330 core
in vec4 v_color;
uniform float u_alpha;
out vec4 frag;
void main() {
    frag = vec4(v_color.rgb, v_color.a * u_alpha);
}
"""

QUAD_VERT = """
#version 330 core
in vec2 position;
out vec2 v_uv;
void main() {
    v_uv = position * 0.5 + 0.5;
    gl_Position = vec4(position, 0.0, 1.0);
}
"""

BH_FRAG = """
#version 330 core
in vec2 v_uv;
uniform vec3 u_eye;
uniform vec3 u_forward;
uniform vec3 u_right;
uniform vec3 u_up;
uniform float u_tan_half;
uniform float u_aspect;
uniform int u_lensing;
uniform int u_show_disk;
uniform int u_show_horizon;
uniform float u_time;
out vec4 frag;

float hash21(vec2 p) {
    p = fract(p * vec2(123.34, 456.21));
    p += dot(p, p + 45.32);
    return fract(p.x * p.y);
}

float stars(vec3 d) {
    vec3 a = abs(d);
    vec2 uv = a.x > 0.5 ? d.yz / a.x : (a.y > 0.5 ? d.xz / a.y : d.xy / a.z);
    uv *= 42.0;
    vec2 cell = floor(uv);
    float h = hash21(cell);
    float star = step(0.985, h) * (1.0 - smoothstep(0.0, 0.16, length(fract(uv) - 0.5)));
    return star * (0.6 + 0.8 * hash21(cell + 3.1));
}

void main() {
    vec2 ndc = v_uv * 2.0 - 1.0;
    vec3 d = normalize(u_forward + u_right * (ndc.x * u_tan_half * u_aspect)
                                 + u_up * (ndc.y * u_tan_half));
    vec3 eye = u_eye;
    vec3 foot = eye - d * dot(eye, d);
    float b = length(foot);
    float bc = 2.59807621;
    float bend = (2.0 / max(b, 0.12) + 0.55 / max(b * b, 0.5)) * float(u_lensing);
    bend = min(bend, 1.35);
    vec3 bent = normalize(d - normalize(foot + vec3(1e-6)) * bend);

    bool inside = (u_lensing == 1 && b < bc);
    vec3 col = vec3(0.0);
    if (!inside) {
        col = vec3(stars(bent)) * vec3(0.86, 0.90, 1.0);
        float photon = exp(-pow((b - bc) * 7.0, 2.0)) * float(u_lensing);
        col += vec3(1.0, 0.70, 0.36) * photon * 0.55;
        if (u_show_disk == 1 && abs(bent.y) > 1e-5) {
            float t = -eye.y / bent.y;
            if (t > 0.0) {
                vec3 p = eye + bent * t;
                float r = length(p.xz);
                if (r > 3.0 && r < 11.0) {
                    float inner = smoothstep(3.0, 3.9, r);
                    float outer = 1.0 - smoothstep(7.5, 11.0, r);
                    float bands = 0.55 + 0.45 * sin(r * 7.0 - u_time * 0.6 + hash21(vec2(r, 1.0)) * 2.0);
                    float doppler = 0.62 + 0.55 * smoothstep(-1.0, 1.0, p.x / max(r, 0.001));
                    vec3 disk = mix(vec3(1.0, 0.26, 0.04), vec3(1.0, 0.86, 0.58),
                                    0.30 + 0.55 * bands) * (0.55 + 1.1 * inner * outer) * doppler;
                    col = mix(col, disk * 0.72, 0.62 * inner * outer);
                }
            }
        }
    }
    if (u_show_horizon == 1) {
        // This is the apparent shadow edge (critical impact parameter), not the
        // event horizon itself.  Use the exact static-observer formula.
        float r_obs = max(length(eye), bc + 0.01);
        float alpha = asin(clamp(bc * sqrt(1.0 - 1.0 / r_obs) / r_obs, 0.0, 1.0));
        float ang = acos(clamp(dot(d, normalize(-eye)), -1.0, 1.0));
        float ring = exp(-pow((ang - alpha) * 85.0, 2.0));
        col += vec3(1.0, 0.46, 0.14) * ring * 0.85;
    }
    float vignette = 1.0 - 0.35 * pow(length(ndc) * 0.72, 2.0);
    frag = vec4(pow(max(col * vignette, 0.0), vec3(0.92)), 1.0);
}
"""
