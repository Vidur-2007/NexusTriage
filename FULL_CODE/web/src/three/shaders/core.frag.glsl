// Translucent "triage core": fresnel rim from cyan to violet, brightening on each pulse.
uniform vec3 uInner;
uniform vec3 uRim;
uniform float uPulse;
varying vec3 vNormal;
varying vec3 vView;

void main() {
  float f = pow(1.0 - max(dot(normalize(vNormal), normalize(vView)), 0.0), 2.4);
  vec3 c = mix(uInner, uRim, f);
  float glow = f * 1.15 + 0.015 + uPulse * 0.35;
  gl_FragColor = vec4(c * glow, clamp(f * 0.7 + 0.01 + uPulse * 0.12, 0.0, 1.0));
  #include <colorspace_fragment>
}
