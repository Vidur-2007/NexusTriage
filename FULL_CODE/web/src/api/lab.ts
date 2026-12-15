/**
 * The parts of GET /api/models (models/manifest.yaml, Part B) the Lab page reads. Every field is optional:
 * the page renders whatever is present and an empty state for the rest. Shape proposed by D; B to confirm.
 */
export interface ZooModel {
  name: string
  task?: string
  weight?: number
  holdout?: { ap?: number; recall?: number; brier?: number }
}
export interface BlendRow {
  method: string
  ap?: number
  brier?: number
  ece?: number
  recall?: number
  primary?: number
  chosen?: boolean
}
export interface TreeNode {
  id: string
  feature?: string
  threshold?: number
  samples: number
  value: number // P(emergency) at this node
  left?: string
  right?: string
}
export interface Curve {
  feature: string
  x: number[]
  y: number[]
}
export interface LabManifest {
  version?: string
  trained?: boolean
  illustrative?: boolean
  blend_method?: string
  models?: ZooModel[]
  comparison?: BlendRow[]
  shap_summary?: Array<{ feature: string; mean_abs: number }>
  surrogate?: { fidelity: number; depth?: number; nodes: TreeNode[] }
  ebm?: { shapes: Curve[] }
  conformal?: { alpha: number; coverage: number; avg_set_size?: number }
  pdp?: Curve[]
}
