/**
 * Lane mix for the particles: the real training label mix (L1 0.4%, L2 3.6%, L3 18.5%, L4 45.1%, L5 32.5%)
 * with ~13% ABSTAIN under our policy taken proportionally from the others, so the picture is honest.
 */
export const LABEL_MIX = [0.004, 0.036, 0.185, 0.451, 0.325] as const
export const ABSTAIN_SHARE = 0.13

// The published percentages sum to 100.1% (rounding), so normalise before splitting off ABSTAIN.
const MIX_TOTAL = LABEL_MIX.reduce((a, b) => a + b, 0)
export const LANE_SHARES: number[] = [...LABEL_MIX.map((p) => (p / MIX_TOTAL) * (1 - ABSTAIN_SHARE)), ABSTAIN_SHARE]

/** Deterministic lane for the i-th of n particles (stratified, so small lanes always get their share). */
export function laneFor(i: number, n: number): number {
  const u = (i + 0.5) / n
  let acc = 0
  for (let lane = 0; lane < LANE_SHARES.length; lane++) {
    acc += LANE_SHARES[lane]!
    if (u < acc) return lane
  }
  return LANE_SHARES.length - 1
}

/** Triage colours as hex (same values as design/tokens.css; WebGL can't read CSS variables). */
export const LANE_HEX = ['#FF3B5C', '#FF8A3D', '#FFD23F', '#3DDC97', '#4DA3FF', '#E040FB'] as const
export const LANE_LABELS = ['Level 1', 'Level 2', 'Level 3', 'Level 4', 'Level 5', 'Nurse now'] as const
