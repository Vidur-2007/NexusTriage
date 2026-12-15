import { useMemo } from 'react'
import { AdditiveBlending, BufferGeometry, Color, Line, LineBasicMaterial, Vector3 } from 'three'
import { LANE_HEX } from './mix'

const laneY = (lane: number) => 1.45 - lane * 0.62

/** Faint guide line per lane after the core, and the "nurse" marker the ABSTAIN lane peels off towards. */
export function Lanes() {
  const lines = useMemo(
    () =>
      LANE_HEX.map((hex, lane) => {
        const pts: Vector3[] = []
        for (let x = 1.4; x <= 11; x += 0.4) {
          const peel = lane === 5 ? Math.min(Math.max((x - 0.8) / 6.2, 0), 1) : 0
          const s = peel * peel * (3 - 2 * peel)
          pts.push(new Vector3(x, laneY(lane) - s * 1.6, s * 1.7))
        }
        const material = new LineBasicMaterial({ color: new Color(hex), transparent: true, opacity: 0.18, blending: AdditiveBlending })
        return new Line(new BufferGeometry().setFromPoints(pts), material)
      }),
    [],
  )
  return (
    <group>
      {lines.map((l, i) => <primitive key={i} object={l} />)}
      <mesh position={[7.6, laneY(5) - 1.6, 1.7]} rotation={[0, -0.5, 0]}>
        <torusGeometry args={[0.32, 0.035, 12, 48]} />
        <meshBasicMaterial color="#E040FB" transparent opacity={0.9} />
      </mesh>
    </group>
  )
}
