import { PerformanceMonitor } from '@react-three/drei'
import { Canvas, useFrame } from '@react-three/fiber'
import { Bloom, EffectComposer, Noise, Vignette } from '@react-three/postprocessing'
import { useEffect, useRef, useState } from 'react'
import { Lanes } from './Lanes'
import { PatientStream } from './PatientStream'
import { TriageCore } from './TriageCore'
import { instanceBudget, type GpuTier } from './useGpuTier'

interface Props {
  tier: Exclude<GpuTier, 'low'>
  /** 0..1 progress through the hero; read every frame, never causes a React render. */
  scroll: { current: number }
  onFps?: (fps: number) => void
}

/** Camera: on wide screens the core starts right of the headline, then centres as the stream sorts. */
function Rig({ scroll, offset }: { scroll: { current: number }; offset: number }) {
  useFrame(({ camera, pointer }, dt) => {
    const s = scroll.current
    const k = Math.min(1, dt * 3)
    const look = -offset * (1 - Math.min(s * 1.6, 1)) + s * 1.4
    camera.position.x += (look + pointer.x * 0.35 - camera.position.x) * k
    camera.position.y += (pointer.y * 0.2 + 0.25 - camera.position.y) * k
    camera.position.z += (9.2 - s * 1.6 - camera.position.z) * k
    camera.lookAt(look, 0, 0)
  })
  return null
}

function FpsProbe({ onFps }: { onFps: (fps: number) => void }) {
  const acc = useRef({ t: 0, n: 0 })
  useFrame((_, dt) => {
    acc.current.t += dt
    acc.current.n += 1
    if (acc.current.t >= 2) {
      onFps(acc.current.n / acc.current.t)
      acc.current = { t: 0, n: 0 }
    }
  })
  return null
}

/** The landing hero's WebGL scene. Lazy chunk: only Landing imports it. */
export default function HeroScene({ tier, scroll, onFps }: Props) {
  const host = useRef<HTMLDivElement>(null)
  const max = instanceBudget(tier)
  const [count, setCount] = useState(max)
  const [visible, setVisible] = useState(true)
  const [post, setPost] = useState(tier === 'high')
  const [offset] = useState(() => (window.innerWidth >= 1024 ? 3.4 : 0))

  useEffect(() => {
    const el = host.current
    if (!el) return
    const io = new IntersectionObserver(([e]) => setVisible(e?.isIntersecting ?? true), { threshold: 0 })
    io.observe(el)
    return () => io.disconnect()
  }, [])

  return (
    <div ref={host} className="absolute inset-0" aria-hidden>
      <Canvas
        dpr={[1, 1.75]}
        frameloop={visible ? 'always' : 'demand'}
        camera={{ position: [0, 0.25, 9.2], fov: 42, near: 0.1, far: 60 }}
        gl={{ antialias: false, powerPreference: 'high-performance', alpha: true }}
      >
        <PerformanceMonitor
          onDecline={() => {
            setPost(false)
            setCount((c) => Math.max(Math.round(c * 0.7), Math.round(max * 0.25)))
          }}
          onIncline={() => setCount((c) => Math.min(Math.round(c * 1.15), max))}
        >
          <Rig scroll={scroll} offset={offset} />
          <PatientStream max={max} count={count} scroll={scroll} />
          <TriageCore />
          <Lanes />
          {onFps && <FpsProbe onFps={onFps} />}
          {post && (
            <EffectComposer multisampling={0}>
              <Bloom intensity={0.7} luminanceThreshold={0.2} luminanceSmoothing={0.4} mipmapBlur />
              <Noise opacity={0.025} />
              <Vignette eskil={false} offset={0.25} darkness={0.75} />
            </EffectComposer>
          )}
        </PerformanceMonitor>
      </Canvas>
    </div>
  )
}
