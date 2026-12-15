varying vec3 vColor;
varying vec2 vUv;
varying float vAlpha;

void main() {
  float d = length(vUv - 0.5) * 2.0;
  float a = smoothstep(1.0, 0.0, d);
  a *= a;
  gl_FragColor = vec4(vColor * (0.55 + a * 0.9), a * vAlpha);
  #include <colorspace_fragment>
}
