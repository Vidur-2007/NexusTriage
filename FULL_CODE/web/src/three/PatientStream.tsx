import { useFrame } from '@react-three/fiber'
import { useEffect, useMemo, useRef } from 'react'
import { AdditiveBlending, Color, InstancedBufferAttribute, InstancedMesh, PlaneGeometry, type ShaderMaterial } from 'three'
import { LANE_HEX, laneFor } from './mix'
import frag from './shaders/stream.frag.glsl?raw'
import vert from './shaders/stream.vert.glsl?raw'

interface Props {
  /** Allocated instances (fixed per mount). */
  max: number
  /** Instances actually drawn; PerformanceMonitor lowers it when fps drops. */
  count: number
  scroll: { current: number }
}

function rand(seed: number) {
  let s = seed >>> 0
  return () => {
    s = (s * 1664525 + 1013904223) >>> 0
    return s / 4294967296
  }
}

/** One InstancedMesh; all motion happens in the vertex shader from uTime and uScroll. */
export function PatientStream({ max, count, scroll }: Props) {
  const mesh = useRef<InstancedMesh>(null)
  const geometry = useMemo(() => {
    const g = new PlaneGeometry(1, 1)
    const r = rand(800)
    const seeds = new Float32Array(max * 4)
    const lanes = new Float32Array(max)
    // Shuffle lane order so dropping instances (count < max) keeps the mix.
    const order = Array.from({ length: max }, (_, i) => i)
    for (let i = max - 1; i > 0; i--) {
      const j = Math.floor(r() * (i + 1))
      ;[order[i], order[j]] = [order[j]!, order[i]!]
    }
    for (let i = 0; i < max; i++) {
      seeds.set([r(), r() * 2 - 1, r() * 2 - 1, r()], i * 4)
      lanes[i] = laneFor(order[i]!, max)
    }
    g.setAttribute('aSeed', new InstancedBufferAttribute(seeds, 4))
    g.setAttribute('aLane', new InstancedBufferAttribute(lanes, 1))
    return g
  }, [max])
  const mat = useRef<ShaderMaterial>(null)
  const params = useMemo(
    () => ({
        vertexShader: vert,
        fragmentShader: frag,
        transparent: true,
        depthWrite: false,
        blending: AdditiveBlending,
        uniforms: {
          uTime: { value: 0 },
          uScroll: { value: 0 },
          uSize: { value: 0.075 },
          uColors: { value: LANE_HEX.map((h) => new Color(h)) },
          uGrey: { value: new Color('#5A6275') },
        },
    }),
    [],
  )
  useEffect(() => () => geometry.dispose(), [geometry])
  useEffect(() => {
    if (mesh.current) mesh.current.count = Math.min(count, max)
  }, [count, max])
  useFrame((_, dt) => {
    if (!mat.current) return
    const u = mat.current.uniforms
    u.uTime!.value += Math.min(dt, 0.05)
    u.uScroll!.value += (scroll.current - u.uScroll!.value) * Math.min(1, dt * 4)
  })
  return (
    <instancedMesh ref={mesh} args={[geometry, undefined, max]} frustumCulled={false}>
      <shaderMaterial ref={mat} args={[params]} />
    </instancedMesh>
  )
}
