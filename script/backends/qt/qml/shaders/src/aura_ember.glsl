#version 440
// D9 page aura - power/thermal: rising heat embers + pulsing glow band.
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

float hash(float n) { return fract(sin(n) * 43758.5453); }

float ember(vec2 uv, float id, float t) {
    float x = hash(id);
    float speed = 0.08 + 0.12 * hash(id + 3.0);
    float yy = fract(uv.y + t * speed + hash(id + 7.0));
    float wob = 0.03 * sin(yy * 10.0 + id);
    vec2 c = vec2(x + wob, yy);
    float d = length((uv - c) * vec2(ubuf.uResolution.x / ubuf.uResolution.y, 1.0));
    float fade = smoothstep(1.0, 0.4, yy);          // dim toward top
    return exp(-d * d * 300.0) * fade;
}

void main() {
    vec2 uv = qt_TexCoord0;
    float t = ubuf.uTime * ubuf.uParams.z;
    float e = 0.0;
    for (int i = 0; i < 9; ++i) {
        e += ember(uv, float(i), t);
    }

    // bottom heat pulse (throttling warning glow)
    float heat = smoothstep(0.55, 0.0, uv.y) * (0.6 + 0.4 * sin(t * 2.0));
    float a = (e * 0.6 + heat * 0.2) * ubuf.uParams.x * 0.72;
    a = clamp(a, 0.0, 0.6);
    vec3 col = mix(ubuf.uColor1.rgb, ubuf.uColor2.rgb, clamp(e, 0.0, 1.0));
    fragColor = ubuf.qt_Opacity * vec4(col * a, a);
}
