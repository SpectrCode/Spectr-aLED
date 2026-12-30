#version 440
// D9 page aura - gamma: EOTF transfer curve drawn as a glowing arc over a
// faint unit grid (custom gamma editor identity).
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
    float t = ubuf.uTime * ubuf.uParams.z;
    float dens = ubuf.uParams.y;

    // unit grid lines (fade with density)
    vec2 g = abs(fract(uv * 6.0 * dens) - 0.5);
    float grid = 1.0 - smoothstep(0.0, 0.04, min(g.x, g.y));

    // animated power curve: gamma sweeps between 1.8 and 2.6
    float gamma = 2.2 + 0.4 * sin(t * 0.6);
    float cy = pow(clamp(uv.x, 0.0, 1.0), gamma);
    float d = abs(uv.y - cy);
    float curve = exp(-d * d * 3000.0);
    float glow = exp(-d * d * 220.0);

    float a = (grid * 0.12 + curve * 0.7 + glow * 0.3) * ubuf.uParams.x * 0.62;
    a = clamp(a, 0.0, 0.6);
    vec3 col = mix(ubuf.uColor1.rgb, ubuf.uColor2.rgb, clamp(curve * 2.0, 0.0, 1.0));
    fragColor = ubuf.qt_Opacity * vec4(col * a, a);
}
