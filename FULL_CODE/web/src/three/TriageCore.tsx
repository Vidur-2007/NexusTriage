import { useFrame } from '@react-three/fiber'
import { useMemo, useRef } from 'react'
import { AdditiveBlending, Color, FrontSide, type Group, type ShaderMaterial } from 'three'
import frag from './shaders/core.frag.glsl?raw'
import vert from './shaders/core.vert.glsl?raw'

/** Translucent icosahedron with a fresnel rim; slow rotation; a pulse each time a red particle passes. */
export function TriageCore() {
  const group = useRef<Group>(null)
  const mat = useRef<ShaderMaterial>(null)
  const params = useMemo(
    () => ({
        vertexShader: vert,
        fragmentShader: frag,
        transparent: true,
        depthWrite: false,
        blending: AdditiveBlending,
        uniforms: { uInner: { value: new Color('#3EE6FF') }, uRim: { value: new Color('#8B5CFF') }, uPulse: { value: 0 } },
    }),
    [],
  )
  useFrame(({ clock }, dt) => {
    const t = clock.elapsedTime
    if (group.current) {
      group.current.rotation.y += dt * 0.18
      group.current.rotation.x = Math.sin(t * 0.3) * 0.2
    }
    // L1 particles cross the core roughly every 2.6 s in the story: a short, sharp pulse.
    if (mat.current) mat.current.uniforms.uPulse!.value = Math.pow(0.5 + 0.5 * Math.sin(t * 2.4), 16)
  })
  return (
    <group ref={group}>
      <mesh>
        <icosahedronGeometry args={[1.05, 5]} />
        <shaderMaterial ref={mat} args={[{ ...params, side: FrontSide }]} />
      </mesh>
      <mesh>
        <icosahedronGeometry args={[1.07, 1]} />
        <meshBasicMaterial color="#3EE6FF" wireframe transparent opacity={0.12} />
      </mesh>
      <mesh>
        <icosahedronGeometry args={[0.38, 2]} />
        <meshBasicMaterial color="#8B5CFF" transparent opacity={0.18} blending={AdditiveBlending} />
      </mesh>
    </group>
  )
}
