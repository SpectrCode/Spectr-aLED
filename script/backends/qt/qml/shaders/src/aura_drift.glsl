#version 440
// D9 page aura - info: slow drifting gradient wash + soft scan (diagnostics).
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

void main() {
    vec2 uv = qt_TexCoord0;
    vec2 asp = vec2(ubuf.uResolution.x / ubuf.uResolution.y, 1.0);
    float t = ubuf.uTime * ubuf.uParams.z * 0.5;

    // twin corner washes (accent + secondary) breathing diagonally
    float w1 = exp(-length((uv - vec2(0.14, 0.16)) * asp) * 2.4);
    float w2 = exp(-length((uv - vec2(0.86, 0.84)) * asp) * 2.4);
    float breathe = 0.7 + 0.3 * sin(t * 1.2);

    // faint diagnostic scan line
    float scan = exp(-abs(uv.y - fract(t * 0.04)) * 18.0) * 0.25;

    float a = ((w1 * 0.55 + w2 * 0.45) * breathe + scan) * ubuf.uParams.x * 0.56;
    a = clamp(a, 0.0, 0.6);
    vec3 col = mix(ubuf.uColor1.rgb, ubuf.uColor2.rgb, clamp(w2 * 1.6, 0.0, 1.0));
    fragColor = ubuf.qt_Opacity * vec4(col * a, a);
}
