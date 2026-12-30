#version 440
// D9 page aura - capture: viewfinder scan (raster lines, vertical sweep,
// glowing focus frame). Section identity: accent blue (Theme.sectionAccent).
layout(location = 0) in vec2 qt_TexCoord0;
layout(location = 0) out vec4 fragColor;
layout(std140, binding = 0) uniform buf {
    mat4 qt_Matrix;
    float qt_Opacity;
    float uTime;        // seconds
    vec2  uResolution;  // pixels
    vec4  uColor1;      // section accent rgba
    vec4  uColor2;      // aura secondary tint rgba
    vec4  uParams;      // x intensity, y density, z speed, w twist
} ubuf;

void main() {
    vec2 uv = qt_TexCoord0;
    float t = ubuf.uTime * ubuf.uParams.z;

    // faint raster (screen-door lines)
    float lines = 0.5 + 0.5 * sin(uv.y * ubuf.uResolution.y * 0.25);
    float raster = pow(lines, 6.0) * 0.30;

    // vertical scan sweep with soft halo
    float d = abs(uv.y - fract(t * 0.05));
    float sweep = exp(-d * 22.0) + 0.35 * exp(-d * 6.0);

    // viewfinder frame: edge glow + brighter corner brackets
    vec2 e = min(uv, 1.0 - uv);
    float frame = exp(-min(e.x, e.y) * 26.0) * 0.30;
    float corner = frame * (0.6 + 1.6 * exp(-abs(e.x - e.y) * 6.0));

    float a = (raster * 0.35 + sweep * 0.50 + corner * 0.40)
              * ubuf.uParams.x * 0.46;
    a = clamp(a, 0.0, 0.55);
    vec3 col = mix(ubuf.uColor1.rgb, ubuf.uColor2.rgb, clamp(sweep, 0.0, 1.0));
    fragColor = ubuf.qt_Opacity * vec4(col * a, a);
}
