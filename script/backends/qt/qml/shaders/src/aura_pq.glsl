#version 440
// D9 page aura - hdrpq: stepped PQ tone curve (staircase) with moving band.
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

    float steps = floor(8.0 * dens);
    float edgeX = abs(fract(uv.x * steps) - 0.5);
    float edgeY = abs(fract(uv.y * steps) - 0.5);
    float frame = 1.0 - smoothstep(0.42, 0.5, min(edgeX, edgeY));

    // PQ-ish diagonal staircase ridge
    float ridge = pow(clamp(uv.x, 0.0, 1.0), 0.72);
    float d = abs(uv.y - ridge);
    float curve = exp(-d * d * 1400.0);

    // travelling highlight sweep
    float band = exp(-pow(uv.x - fract(t * 0.06), 2.0) * 40.0);

    float a = (frame * 0.08 + curve * 0.6 + band * 0.28) * ubuf.uParams.x * 0.58;
    a = clamp(a, 0.0, 0.6);
    vec3 col = mix(ubuf.uColor1.rgb, ubuf.uColor2.rgb, clamp(band, 0.0, 1.0));
    fragColor = ubuf.qt_Opacity * vec4(col * a, a);
}
