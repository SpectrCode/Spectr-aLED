#version 440
// D9 page aura - hdr: floating bloom orbs (highlight blooming).
layout(location = 0) in vec2 qt_TexCoord0;
layout(location = 0) out vec4 fragColor;
layout(std140, binding = 0) uniform buf {
    mat4 qt_Matrix;
    float qt_Opacity;
    float uTime;
    vec2  uResolution;
    vec4  uColor1;
    vec4  uColor2;
    vec4  uParams;      // x intensity, y density, z speed, w twist
} ubuf;

float orb(vec2 uv, vec2 c, float r) {
    vec2 d = (uv - c) * vec2(ubuf.uResolution.x / ubuf.uResolution.y, 1.0);
    return exp(-dot(d, d) / (r * r));
}

void main() {
    vec2 uv = qt_TexCoord0;
    float t = ubuf.uTime * ubuf.uParams.z;
    float o = 0.0;
    o += orb(uv, vec2(0.78 + 0.05 * sin(t), 0.30 + 0.04 * cos(t * 0.8)), 0.30);
    o += orb(uv, vec2(0.22 + 0.04 * cos(t * 0.7), 0.70 + 0.05 * sin(t * 0.9)), 0.26);
    o += orb(uv, vec2(0.50, 0.46 + 0.06 * sin(t * 0.6)), 0.18) * 0.7;
    float a = clamp(o, 0.0, 1.0) * ubuf.uParams.x * 0.62;
    a = clamp(a, 0.0, 0.6);
    vec3 col = mix(ubuf.uColor1.rgb, ubuf.uColor2.rgb, clamp(o * 1.4, 0.0, 1.0));
    fragColor = ubuf.qt_Opacity * vec4(col * a, a);
}
