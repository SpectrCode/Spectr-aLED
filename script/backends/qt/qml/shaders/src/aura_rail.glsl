#version 440
// D9 rail aura - left nav rail backdrop (NavRail.qml): a breathing vertical
// wash between the active section hue (uColor1) and the secondary tint, two
// slow energy ribbons flowing down the strip, an accent glow + light streak
// that glide with the active-page pill (NavRail feeds the animated pill
// center through uParams.z) and sparse micro-scintillation. Alpha stays low
// by design: nav icons/labels paint above the aura. uParams:
// x intensity, y speed, z activeY (normalized pill center), w expand phase.
layout(location = 0) in vec2 qt_TexCoord0;
layout(location = 0) out vec4 fragColor;
layout(std140, binding = 0) uniform buf {
    mat4 qt_Matrix;
    float qt_Opacity;
    float uTime;
    vec2  uResolution;
    vec4  uColor1;
    vec4  uColor2;
    vec4  uParams;
} ubuf;

float hash21(vec2 p) {
    return fract(sin(dot(p, vec2(12.9898, 78.233))) * 43758.5453);
}

void main() {
    vec2 uv = qt_TexCoord0;
    float h = max(ubuf.uResolution.y, 1.0);
    vec2 px = uv * ubuf.uResolution;              // pixel space
    float t = ubuf.uTime * ubuf.uParams.y;
    float act = ubuf.uParams.z * h;

    // breathing vertical wash, accent bleeding from the indicator edge
    float w1 = 0.5 + 0.5 * sin(uv.y * 4.2 + t * 0.13);
    float w2 = 0.5 + 0.5 * sin(uv.y * 2.3 - t * 0.09 + 2.1);
    float edge = exp(-uv.x * 4.0);
    float wash = (0.30 + 0.70 * edge) * (0.45 + 0.55 * w1 * w2);

    // two thin luminous ribbons drifting down the rail
    float r1 = pow(max(0.0, sin(uv.y * 9.5 - t * 0.55
                 + 1.2 * sin(uv.y * 2.6 + t * 0.17))), 22.0);
    float r2 = pow(max(0.0, sin(uv.y * 5.5 + t * 0.34 + 0.7)), 26.0);
    float ribbons = (r1 * 0.55 + r2 * 0.40) * exp(-uv.x * 2.2);

    // accent glow + horizontal streak gliding with the active pill
    vec2 g = (px - vec2(3.0, act)) * vec2(1.0, 0.62);
    float glow = exp(-pow(length(g) / 90.0, 2.0));
    float streak = exp(-abs(px.y - act) * 0.10) * exp(-uv.x * 2.6);

    // sparse blocky scintillation (fresh cells every ~0.5 s)
    vec2 cell = floor(uv * vec2(10.0, h / 5.0));
    float tw = step(0.972, hash21(cell + floor(t * 2.0))) * hash21(cell * 1.7);

    float a = wash * 0.22 + ribbons * 0.30
            + glow * 0.55 + streak * 0.16 + tw * 0.16;
    a = clamp(a, 0.0, 0.42) * ubuf.uParams.x;

    vec3 col = mix(ubuf.uColor2.rgb, ubuf.uColor1.rgb,
                   clamp(wash * 0.8 + glow * 1.2, 0.0, 1.0));
    fragColor = ubuf.qt_Opacity * vec4(col * a, a);
}
