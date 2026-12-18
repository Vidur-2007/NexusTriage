/** Pure data and point-cloud geometry for the landing page canvases (no React). */

export type Vec3 = [number, number, number]

export function smoothstep(a: number, b: number, x: number): number {
  const t = Math.min(1, Math.max(0, (x - a) / (b - a)))
  return t * t * (3 - 2 * t)
}

/** Heartbeat curve over time in ms: a sharp systole and a softer echo, about 70 bpm. */
export function beat(ms: number): number {
  const t = (ms / 857) % 1
  return Math.exp(-((t - 0.05) ** 2) / 0.0012) + 0.5 * Math.exp(-((t - 0.2) ** 2) / 0.002)
}

export const LEVEL_HEX = ['', '#ff3b5c', '#ff8a3d', '#ffd23f', '#3ddc97', '#4da3ff'] as const

export const INK = {
  accent: '#3ee6ff',
  lime: '#8b5cff',
  violet: '#8b5cff',
  text: '#e8ecf3',
  muted: '#8a93a6',
} as const

/** Classic heart curve point for parameter t, scaled by r in [0, 1]. */
function heartXY(t: number, r: number): [number, number] {
  const x = 16 * Math.sin(t) ** 3 * r
  const y = -(13 * Math.cos(t) - 5 * Math.cos(2 * t) - 2 * Math.cos(3 * t) - Math.cos(4 * t)) * r
  return [x, y]
}

/** Preloader cloud: each point has a sphere position and a heart position to morph between. */
export function preloaderPoints(count: number): { sphere: Vec3[]; heart: Vec3[] } {
  const sphere: Vec3[] = []
  const heart: Vec3[] = []
  for (let i = 0; i < count; i++) {
    const u = Math.random() * 2 - 1
    const phi = Math.random() * Math.PI * 2
    const s = Math.sqrt(1 - u * u)
    sphere.push([15 * s * Math.cos(phi), 15 * u, 15 * s * Math.sin(phi)])
    const t = Math.random() * Math.PI * 2
    const r = Math.sqrt(Math.random())
    const [x, y] = heartXY(t, r)
    heart.push([x, y, (Math.random() * 2 - 1) * (1 - r * r) * 8])
  }
  return { sphere, heart }
}

/** Hero heart: a filled heart cloud plus a flat ring of points beneath it. */
export function heroHeartPoints(heartCount: number, ringCount: number): { heart: Vec3[]; ring: Vec3[] } {
  const heart: Vec3[] = []
  for (let i = 0; i < heartCount; i++) {
    const t = Math.random() * Math.PI * 2
    const r = Math.sqrt(Math.random())
    const [x, y] = heartXY(t, r)
    heart.push([x, y, (Math.random() * 2 - 1) * (1 - r * r) * 9 + (Math.random() - 0.5) * 1.2])
  }
  const ring: Vec3[] = []
  for (let i = 0; i < ringCount; i++) {
    const a = Math.random() * Math.PI * 2
    const rad = 14 + Math.random() * 12
    ring.push([Math.cos(a) * rad, 24 + Math.random() * 0.6, Math.sin(a) * rad])
  }
  return { heart, ring }
}

/** Points on a tapered tube from a to b. */
function tube(out: Vec3[], a: Vec3, b: Vec3, r0: number, r1: number, n: number): void {
  for (let k = 0; k < n; k++) {
    const i = Math.random()
    const ang = Math.random() * Math.PI * 2
    const rad = (r0 + (r1 - r0) * i) * (0.86 + Math.random() * 0.14)
    out.push([
      a[0] + (b[0] - a[0]) * i + Math.cos(ang) * rad,
      a[1] + (b[1] - a[1]) * i + (Math.random() - 0.5) * 0.4,
      a[2] + (b[2] - a[2]) * i + Math.sin(ang) * rad * 0.7,
    ])
  }
}

/** Points on the surface of an ellipsoid. */
function ellipsoid(out: Vec3[], c: Vec3, rx: number, ry: number, rz: number, n: number): void {
  for (let k = 0; k < n; k++) {
    const u = Math.random() * 2 - 1
    const phi = Math.random() * Math.PI * 2
    const s = Math.sqrt(1 - u * u) * (0.9 + Math.random() * 0.1)
    out.push([c[0] + rx * s * Math.cos(phi), c[1] + ry * u, c[2] + rz * s * Math.sin(phi)])
  }
}

/** A standing human figure as a point cloud of exactly `count` points. */
export function humanPoints(count: number): Vec3[] {
  const p: Vec3[] = []
  ellipsoid(p, [0, -15.5, 0], 2.5, 3.1, 2.6, 260)
  tube(p, [0, -12.6, 0], [0, -10.8, 0], 1.1, 1.2, 50)
  for (let k = 0; k < 640; k++) {
    const t = -10.2 + Math.random() * 14.5
    const n = (t + 10.2) / 14.5
    const r = n < 0.12 ? 3.6 + n * 14 : 5.3 - (n - 0.12) * 1.6
    const ang = Math.random() * Math.PI * 2
    const a = 0.88 + Math.random() * 0.12
    p.push([Math.cos(ang) * r * a, t, Math.sin(ang) * 2.7 * a])
  }
  for (const s of [-1, 1]) {
    tube(p, [s * 5.4, -9.2, 0], [s * 6.9, -1.8, 0.4], 1.25, 1, 150)
    tube(p, [s * 6.9, -1.8, 0.4], [s * 7.5, 5.2, 1.1], 1, 0.8, 130)
    ellipsoid(p, [s * 7.6, 6.6, 1.2], 0.8, 1.2, 0.5, 30)
    tube(p, [s * 2.3, 4.8, 0], [s * 2.6, 13, 0.2], 1.85, 1.35, 230)
    tube(p, [s * 2.6, 13, 0.2], [s * 2.7, 20.6, 0], 1.3, 0.95, 190)
    ellipsoid(p, [s * 2.8, 21.2, 0.9], 0.8, 0.4, 1.5, 30)
  }
  while (p.length < count) {
    const src = p[Math.floor(Math.random() * p.length)]!
    p.push([src[0] + (Math.random() - 0.5) * 0.3, src[1] + (Math.random() - 0.5) * 0.3, src[2] + (Math.random() - 0.5) * 0.3])
  }
  return p.slice(0, count).map(([x, y, z]) => [x, y - 2.5, z])
}

export interface NetNode {
  id: string
  x: number
  y: number
  label: string
  level: number
  side: 'left' | 'centre' | 'right'
}

export const NET_NODES: NetNode[] = [
  { id: 'cp', x: -16, y: -10, label: 'Chest pain', level: 0, side: 'left' },
  { id: 'br', x: -16, y: -5, label: 'Breathless', level: 0, side: 'left' },
  { id: 'sp', x: -16, y: 0, label: 'SpO2 88%', level: 0, side: 'left' },
  { id: 'if', x: -16, y: 5, label: 'Fever, infant', level: 0, side: 'left' },
  { id: 'pb', x: -16, y: 10, label: 'Bleeding, pregnant', level: 0, side: 'left' },
  { id: 'vc', x: 0, y: -9, label: 'Vitals check', level: 0, side: 'centre' },
  { id: 'sr', x: 0, y: 0, label: '31 safety rules', level: 0, side: 'centre' },
  { id: 'cm', x: 0, y: 9, label: 'Calibrated models', level: 0, side: 'centre' },
  { id: 'l1', x: 16, y: -12, label: 'Level 1', level: 1, side: 'right' },
  { id: 'l2', x: 16, y: -6, label: 'Level 2', level: 2, side: 'right' },
  { id: 'l3', x: 16, y: 0, label: 'Level 3', level: 3, side: 'right' },
  { id: 'l4', x: 16, y: 6, label: 'Level 4', level: 4, side: 'right' },
  { id: 'l5', x: 16, y: 12, label: 'Level 5', level: 5, side: 'right' },
]

const EDGE_IDS: [string, string][] = [
  ['cp', 'sr'], ['br', 'sr'], ['sp', 'vc'], ['sp', 'sr'], ['if', 'sr'], ['pb', 'sr'], ['cp', 'cm'], ['br', 'cm'],
  ['vc', 'l1'], ['sr', 'l1'], ['sr', 'l2'], ['cm', 'l2'], ['cm', 'l3'], ['cm', 'l4'], ['cm', 'l5'],
]

const byId = new Map(NET_NODES.map((n) => [n.id, n]))
export const NET_EDGES: [NetNode, NetNode][] = EDGE_IDS.map(([a, b]) => [byId.get(a)!, byId.get(b)!])

/** Target positions of the decision network for each of `count` points; colour is set only on level nodes. */
export function networkPoints(count: number): { pos: Vec3[]; color: (string | null)[] } {
  const pos: Vec3[] = []
  const color: (string | null)[] = []
  for (let n = 0; n < count; n++) {
    if (n % 20 < 11) {
      const node = NET_NODES[n % NET_NODES.length]!
      const r = Math.sqrt(-2 * Math.log(Math.random() + 1e-9)) * 0.55
      const a = Math.random() * Math.PI * 2
      pos.push([node.x + Math.cos(a) * r, node.y + Math.sin(a) * r, (Math.random() - 0.5) * 1.2])
      color.push(node.level ? (LEVEL_HEX[node.level] ?? null) : null)
    } else {
      const [a, b] = NET_EDGES[n % NET_EDGES.length]!
      const t = Math.random()
      pos.push([
        a.x + (b.x - a.x) * t + (Math.random() - 0.5) * 0.3,
        a.y + (b.y - a.y) * t + (Math.random() - 0.5) * 0.3,
        (Math.random() - 0.5) * 0.6,
      ])
      color.push(null)
    }
  }
  return { pos, color }
}

export interface Lane {
  label: string
  color: string
  speed: number
  share: number
}

export const QUEUE_LANES: Lane[] = [
  { label: 'Level 1', color: '#ff3b5c', speed: 0.34, share: 0.04 },
  { label: 'Level 2', color: '#ff8a3d', speed: 0.2, share: 0.08 },
  { label: 'Level 3', color: '#ffd23f', speed: 0.1, share: 0.2 },
  { label: 'Level 4', color: '#3ddc97', speed: 0.065, share: 0.38 },
  { label: 'Level 5', color: '#4da3ff', speed: 0.05, share: 0.3 },
]

/** Pick a lane index by share. */
export function pickLane(r: number): number {
  let left = r
  for (let i = 0; i < QUEUE_LANES.length; i++) {
    left -= QUEUE_LANES[i]!.share
    if (left <= 0) return i
  }
  return QUEUE_LANES.length - 1
}

export interface LevelRow {
  n: number
  name: string
  target: string
  count: number
  example: string
}

export const TRAINING_VISITS = 21455
export const LARGEST_LEVEL = 9677

export const LEVEL_ROWS: LevelRow[] = [
  { n: 1, name: 'Resuscitation', target: 'immediately', count: 89, example: 'SpO2 88%, BP 80/50, a pulse of 140' },
  { n: 2, name: 'Emergency', target: 'within 10 minutes', count: 766, example: 'chest pain with sweating, fits, snakebite' },
  { n: 3, name: 'Urgent', target: 'within 30 minutes', count: 3959, example: 'high fever for days, a vomiting child' },
  { n: 4, name: 'Less urgent', target: 'within 60 minutes', count: 9677, example: 'knee pain, ear pain, a boil' },
  { n: 5, name: 'Routine', target: 'within 2 hours', count: 6964, example: 'follow-up, itching, a glasses check' },
]
