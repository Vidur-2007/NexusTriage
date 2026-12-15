// "The stream sorts itself": every particle's position is a function of time, its seeds and the scroll
// uniform, so the CPU never loops over instances. Billboard quads, additive glow.
uniform float uTime;
uniform float uScroll;
uniform float uSize;
uniform vec3 uColors[6];
uniform vec3 uGrey;

attribute vec4 aSeed;   // x: phase 0..1, y/z: position in the unsorted tube (-1..1), w: speed jitter 0..1
attribute float aLane;  // 0..4 = Level 1..5, 5 = ABSTAIN (nurse now)

varying vec3 vColor;
varying vec2 vUv;
varying float vAlpha;

const float SPAN = 24.0;

float laneY(float lane) { return 1.45 - lane * 0.62; }

void main() {
  float isL1 = 1.0 - step(0.5, aLane);
  float isAbstain = step(4.5, aLane);
  float speed = (0.5 + aSeed.w * 0.35) * (1.0 + isL1 * 1.8);   // red L1 particles accelerate to the front
  float x = mod(aSeed.x * SPAN + uTime * speed, SPAN) - SPAN * 0.5;

  // Unsorted grey stream: a loose, slowly breathing tube squeezed through the core at x = 0.
  float wob = sin(uTime * 0.6 + aSeed.x * 37.0) * 0.18;
  float squeeze = 1.0 - 0.78 * exp(-x * x * 0.45);
  vec3 raw = vec3(x, (aSeed.y * 1.7 + wob) * squeeze, aSeed.z * 1.7 * squeeze);

  // Sorted: one lane per level after the core; ABSTAIN peels down and forward towards the nurse marker.
  vec3 lane = vec3(x, laneY(aLane) + aSeed.y * 0.07, aSeed.z * 0.22);
  float peel = isAbstain * smoothstep(0.8, 7.0, x);
  lane.y -= peel * 1.6;
  lane.z += peel * 1.7;

  float sorted = smoothstep(-0.4, 2.4, x) * mix(0.3, 1.0, uScroll);
  vec3 p = mix(raw, lane, sorted);

  vColor = mix(uGrey, uColors[int(aLane + 0.5)], sorted);
  vAlpha = smoothstep(-12.0, -9.5, x) * (1.0 - smoothstep(9.0, 12.0, x));
  float size = uSize * (1.0 + isL1 * 0.9 * sorted) * (0.75 + sorted * 0.45);

  vec4 mv = modelViewMatrix * vec4(p, 1.0);
  mv.xy += position.xy * size;
  gl_Position = projectionMatrix * mv;
  vUv = uv;
}
