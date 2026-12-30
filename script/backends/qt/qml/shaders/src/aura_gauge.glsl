#version 440
// D9 page aura - calibration: sweeping gauge dial with tick ring + needle.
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
    vec2 p = (uv - vec2(0.82, 0.26)) * asp;
    float t = ubuf.uTime * ubuf.uParams.z;
    float r = length(p);
    float ang = atan(p.y, p.x);

    // tick ring
    float ringR = 0.30;
    float ring = exp(-abs(r - ringR) * 40.0) * 0.5;
    float ticks = pow(0.5 + 0.5 * sin(ang * 16.0 + t * 0.8), 12.0);
    float tickGlow = ring * ticks * 1.4;

    // sweeping needle (clamped sector -60..+60 deg)
    float sweep = 0.6 * sin(t * 0.7);
    float da = abs(mod(ang - sweep + 3.1416, 6.2832) - 3.1416);
    float needle = exp(-da * da * 400.0) * step(r, ringR) * 0.55;

    float hub = exp(-r * r * 30.0) * 0.22;
    float a = (ring + tickGlow + needle + hub) * ubuf.uParams.x * 0.50;
    a = clamp(a, 0.0, 0.6);
    vec3 col = mix(ubuf.uColor1.rgb, ubuf.uColor2.rgb, clamp(tickGlow + hub, 0.0, 1.0));
    fragColor = ubuf.qt_Opacity * vec4(col * a, a);
}
