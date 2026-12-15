import Lenis from 'lenis'
import { useEffect } from 'react'
import { Outlet } from 'react-router'
import { useMotionLevel } from '@/lib/useMotionLevel'

/** Story pages: no app chrome; Lenis smooth scroll unless motion is reduced. */
export function StoryLayout() {
  const level = useMotionLevel('story')
  useEffect(() => {
    if (level === 'reduced') return
    const lenis = new Lenis({ lerp: 0.1, smoothWheel: true })
    let raf = 0
    const loop = (time: number) => {
      lenis.raf(time)
      raf = requestAnimationFrame(loop)
    }
    raf = requestAnimationFrame(loop)
    return () => {
      cancelAnimationFrame(raf)
      lenis.destroy()
    }
  }, [level])
  return <Outlet />
}
