#version 440
// D9 page aura - sdr: layered flowing signal bands (live correction feel).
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

float band(vec2 uv, float y, float amp, float freq, float phase) {
    float c = y + amp * sin(uv.x * freq + phase);
    float d = abs(uv.y - c);
    return exp(-d * d * 900.0);
}

void main() {
    vec2 uv = qt_TexCoord0;
    float t = ubuf.uTime * ubuf.uParams.z;
    float dens = ubuf.uParams.y;
    float twist = ubuf.uParams.w;

    float g = 0.0;
    g += band(uv, 0.62, 0.10, 6.0 * dens, t * 1.4);
    g += band(uv, 0.50, 0.14, 4.5 * dens, t * -1.1 + 1.7) * 0.8;
    g += band(uv, 0.38, 0.08, 7.5 * dens, t * 1.9 + 3.1) * 0.6;

    // vertical twist adds a slow cross sway
    g *= 0.85 + twist * 0.3 * sin(uv.y * 8.0 - t);
    float a = clamp(g, 0.0, 1.0) * ubuf.uParams.x * 0.50;
    a = clamp(a, 0.0, 0.55);
    vec3 col = mix(ubuf.uColor1.rgb, ubuf.uColor2.rgb, uv.y);
    fragColor = ubuf.qt_Opacity * vec4(col * a, a);
}
