#version 440
// D9 page aura - mapping: perspective LED-matrix floor with lit cells.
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

float hash(vec2 p) {
    return fract(sin(dot(p, vec2(41.3, 289.1))) * 43758.5453);
}

void main() {
    vec2 uv = qt_TexCoord0;
    float t = ubuf.uTime * ubuf.uParams.z;

    // only the lower half holds the receding floor (hero stays clean up top)
    float horizon = 0.52;
    if (uv.y > horizon) {
        fragColor = ubuf.qt_Opacity * vec4(0.0, 0.0, 0.0, 0.0);
        return;
    }
    float depth = (horizon - uv.y) + 0.06;
    float scale = 8.0 * ubuf.uParams.y / depth;
    vec2 gx = vec2((uv.x - 0.5) * scale, depth * scale);
    gx.x += t * ubuf.uParams.w;

    vec2 cell = floor(gx);
    vec2 gf = abs(fract(gx) - 0.5);
    float lines = 1.0 - smoothstep(0.40, 0.5, min(gf.x, gf.y));
    float lit = step(0.86, hash(cell + floor(t))) * (0.5 + 0.5 * sin(t * 2.0));

    float fade = smoothstep(0.0, 0.35, depth) * depth;
    float a = (lines * 0.6 + lit * 0.7) * clamp(fade, 0.0, 1.0)
              * ubuf.uParams.x * 0.54;
    a = clamp(a, 0.0, 0.6);
    vec3 col = mix(ubuf.uColor1.rgb, ubuf.uColor2.rgb, clamp(lit, 0.0, 1.0));
    fragColor = ubuf.qt_Opacity * vec4(col * a, a);
}
