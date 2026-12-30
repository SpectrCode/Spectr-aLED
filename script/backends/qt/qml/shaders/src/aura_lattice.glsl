#version 440
// D9 page aura - settings: calm rotating isometric lattice (configuration).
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
    float t = ubuf.uTime * ubuf.uParams.z * 0.4;

    // slow rotation of the sample space
    float a = t * 0.15 + ubuf.uParams.w;
    mat2 rot = mat2(cos(a), -sin(a), sin(a), cos(a));
    vec2 p = (uv - 0.5) * rot * asp * 10.0 * ubuf.uParams.y;

    // triangular lattice (3 axis dot products)
    float l = min(
        abs(fract(p.x + p.y) - 0.5),
        min(abs(fract(p.y - p.x) - 0.5), abs(fract(p.x * 2.0) - 0.5)));
    float lattice = 1.0 - smoothstep(0.05, 0.12, l);
    float vign = smoothstep(1.1, 0.2, length((uv - 0.5) * asp));

    float al = lattice * vign * ubuf.uParams.x * 0.46;
    al = clamp(al, 0.0, 0.55);
    vec3 col = mix(ubuf.uColor1.rgb, ubuf.uColor2.rgb, uv.x);
    fragColor = ubuf.qt_Opacity * vec4(col * al, al);
}
