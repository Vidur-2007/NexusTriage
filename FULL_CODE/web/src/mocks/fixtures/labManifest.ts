/** Illustrative manifest for the Lab page on mocks: NOT model results. Part B's manifest replaces it. */
import type { LabManifest } from '@/api/lab'

const range = (a: number, b: number, n: number) => Array.from({ length: n }, (_, i) => a + ((b - a) * i) / (n - 1))
const sig = (v: number) => 1 / (1 + Math.exp(-v))

export const LAB_MANIFEST: LabManifest & { holdout_metrics: Record<string, unknown> } = {
  version: 'mock-2026-12-16',
  trained: true,
  illustrative: true,
  blend_method: 'weighted_average',
  holdout_metrics: {},
  models: [
    { name: 'lightgbm', task: 'emergency', weight: 0.4, holdout: { ap: 0.61, recall: 0.82, brier: 0.031 } },
    { name: 'catboost', task: 'emergency', weight: 0.35, holdout: { ap: 0.6, recall: 0.81, brier: 0.031 } },
    { name: 'xgboost', task: 'emergency', weight: 0.25, holdout: { ap: 0.58, recall: 0.8, brier: 0.033 } },
    { name: 'logreg', task: 'emergency', weight: 0, holdout: { ap: 0.49, recall: 0.74, brier: 0.037 } },
    { name: 'e5_logreg', task: 'emergency', weight: 0, holdout: { ap: 0.52, recall: 0.76, brier: 0.036 } },
    { name: 'ebm', task: 'emergency', weight: 0, holdout: { ap: 0.55, recall: 0.78, brier: 0.034 } },
  ],
  comparison: [
    { method: 'weighted_average', ap: 0.62, brier: 0.03, ece: 0.011, recall: 0.83, primary: 0.512, chosen: true },
    { method: 'stacking', ap: 0.62, brier: 0.031, ece: 0.014, recall: 0.82, primary: 0.507 },
    { method: 'safety_max', ap: 0.6, brier: 0.036, ece: 0.029, recall: 0.86, primary: 0.498 },
  ],
  shap_summary: [
    { feature: 'SpO2', mean_abs: 0.71 },
    { feature: 'arrival: ambulance', mean_abs: 0.58 },
    { feature: 'pulse', mean_abs: 0.44 },
    { feature: "lexicon: breathlessness", mean_abs: 0.39 },
    { feature: 'age', mean_abs: 0.33 },
    { feature: 'systolic BP', mean_abs: 0.29 },
    { feature: "word: 'pasina'", mean_abs: 0.18 },
    { feature: 'temperature', mean_abs: 0.16 },
  ],
  surrogate: {
    fidelity: 0.93,
    depth: 3,
    nodes: [
      { id: 'n0', feature: 'SpO2', threshold: 93.5, samples: 15922, value: 0.04, left: 'n1', right: 'n2' },
      { id: 'n1', feature: 'pulse', threshold: 118, samples: 912, value: 0.31, left: 'n3', right: 'n4' },
      { id: 'n2', feature: 'arrival: ambulance', threshold: 0.5, samples: 15010, value: 0.024, left: 'n5', right: 'n6' },
      { id: 'n3', samples: 640, value: 0.19 },
      { id: 'n4', samples: 272, value: 0.58 },
      { id: 'n5', samples: 14120, value: 0.015 },
      { id: 'n6', samples: 890, value: 0.17 },
    ],
  },
  ebm: {
    shapes: [
      { feature: 'SpO2', x: range(80, 100, 11), y: range(80, 100, 11).map((v) => 2.2 * sig((90 - v) / 1.6) - 0.3) },
      { feature: 'pulse', x: range(40, 180, 15), y: range(40, 180, 15).map((v) => (v > 110 ? (v - 110) / 40 : v < 55 ? (55 - v) / 20 : -0.2)) },
      { feature: 'age', x: range(0, 90, 10), y: range(0, 90, 10).map((v) => (v < 1 ? 0.9 : v > 60 ? (v - 60) / 40 : -0.15)) },
    ],
  },
  conformal: { alpha: 0.1, coverage: 0.904, avg_set_size: 1.37 },
  pdp: [
    { feature: 'SpO2 (%)', x: range(82, 100, 10), y: range(82, 100, 10).map((v) => 0.02 + 0.6 * sig((91 - v) / 1.5)) },
    { feature: 'pulse (bpm)', x: range(50, 170, 13), y: range(50, 170, 13).map((v) => 0.02 + 0.35 * sig((v - 125) / 10)) },
    { feature: 'age (years)', x: range(0, 90, 10), y: range(0, 90, 10).map((v) => 0.03 + (v > 55 ? (v - 55) / 400 : 0) + (v < 1 ? 0.08 : 0)) },
    { feature: 'temperature (°C)', x: range(35, 41, 13), y: range(35, 41, 13).map((v) => 0.02 + 0.12 * sig((v - 39.3) / 0.4)) },
  ],
}
