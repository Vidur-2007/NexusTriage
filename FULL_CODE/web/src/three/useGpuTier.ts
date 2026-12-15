/** GPU tier heuristic (Part D spec "3D"): high | mid | low. `?gpu=high|mid|low` overrides (poster capture, tests). */
export type GpuTier = 'high' | 'mid' | 'low'

export function detectGpuTier(): GpuTier {
  const forced = new URLSearchParams(window.location.search).get('gpu')
  if (forced === 'high' || forced === 'mid' || forced === 'low') return forced
  if (window.matchMedia('(prefers-reduced-motion: reduce)').matches) return 'low'
  const cores = navigator.hardwareConcurrency ?? 4
  const memory = (navigator as Navigator & { deviceMemory?: number }).deviceMemory ?? 4
  let renderer: string
  try {
    const gl = document.createElement('canvas').getContext('webgl2')
    if (!gl) return 'low'
    const ext = gl.getExtension('WEBGL_debug_renderer_info')
    renderer = String(ext ? gl.getParameter(ext.UNMASKED_RENDERER_WEBGL) : gl.getParameter(gl.RENDERER)).toLowerCase()
  } catch {
    return 'low'
  }
  if (/swiftshader|llvmpipe|software|basic render/.test(renderer) || cores <= 2 || memory <= 2) return 'low'
  const mobile = /android|iphone|ipad|mobile/i.test(navigator.userAgent)
  if (mobile || cores <= 4 || memory <= 4 || /mali|adreno [1-5]|powervr|intel\(r\) (hd|uhd) graphics [1-5]/.test(renderer)) return 'mid'
  return 'high'
}

const INSTANCES: Record<GpuTier, number> = { high: 6000, mid: 3000, low: 0 }

/** Spec budget: ≤ 6,000 instances on desktop, ≤ 1,500 on phones. */
export function instanceBudget(tier: GpuTier): number {
  const mobile = /android|iphone|ipad|mobile/i.test(navigator.userAgent) || window.innerWidth < 768
  return Math.min(INSTANCES[tier], mobile ? 1500 : 6000)
}
