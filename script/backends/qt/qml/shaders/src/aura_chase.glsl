#version 440
// D9 page aura - wled: chasing pixel matrix (addressable-LED marquee).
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
    vec2 cells = vec2(24.0, 10.0) * ubuf.uParams.y;
    vec2 g = uv * cells;
    vec2 id = floor(g);
    vec2 f = fract(g) - 0.5;
    float d = length(f);

    // round pixel cell
    float pix = smoothstep(0.34, 0.14, d);

    // rainbow chase sweeping across index + row twist
    float chase = 0.5 + 0.5 * sin((id.x + id.y * 0.7) * 1.1 - t * 3.0 + uv.y * ubuf.uParams.w * 10.0);
    float pulse = pow(chase, 3.0);

    float a = pix * (0.22 + 0.78 * pulse) * ubuf.uParams.x * 0.48;
    a = clamp(a, 0.0, 0.55);
    vec3 col = mix(ubuf.uColor1.rgb, ubuf.uColor2.rgb, chase);
    fragColor = ubuf.qt_Opacity * vec4(col * a, a);
}
