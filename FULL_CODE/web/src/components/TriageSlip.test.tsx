import { render } from '@testing-library/react'
import type { IntakeRecord } from '@/api/types'
import { buildResult, redFlagRule } from '@/mocks/fixtures/build'
import { TriageSlip } from './TriageSlip'

const record: IntakeRecord = {
  visit_id: 'OPD-SLIP0001',
  arrival_ts: '2026-08-23T10:00:00',
  age_years: 34,
  sex: 'F',
  pregnant: 'Y',
  arrival_mode: 'walk-in',
  bp_systolic: 120,
  bp_diastolic: 80,
  pulse_bpm: 96,
  temp_c: null,
  spo2_pct: 97,
  chief_complaint: 'bleeding in pregnancy',
}

const hit = redFlagRule('RF_PREGNANCY_BLEEDING')
const result = buildResult({
  record,
  level: 2,
  department: 'Obstetrics & Gynaecology',
  hits: [hit],
  pEmergency: 0.8,
  costs: {},
  decisionReason: '',
  reasons: [hit.reason, 'Pregnant, bleeding'],
  band: 'High',
})

describe('TriageSlip', () => {
  it('renders into <body>, outside the app root, with level, target, department and vitals', () => {
    const { container } = render(<TriageSlip result={result} record={record} level={2} />)
    const slip = document.body.querySelector('.print-slip')
    expect(slip).not.toBeNull()
    expect(container.contains(slip)).toBe(false) // portalled: the print CSS keeps only body > .print-slip
    expect(slip).toHaveTextContent('Level 2 · Emergency')
    expect(slip).toHaveTextContent('Within 15 min')
    expect(slip).toHaveTextContent('Obstetrics & Gynaecology')
    expect(slip).toHaveTextContent('34 y · Female · pregnant · walk-in')
    expect(slip).toHaveTextContent('120 mmHg')
    expect(slip).toHaveTextContent('not recorded')
    expect(slip).toHaveTextContent('Triage nurse:')
  })

  it('lists a hard rule once, not again under "Why"', () => {
    render(<TriageSlip result={result} record={record} level={2} />)
    const slip = document.body.querySelector('.print-slip')!
    expect(slip.textContent!.split(hit.reason)).toHaveLength(2)
    expect(slip).toHaveTextContent('Pregnant, bleeding')
  })

  it('states the suggestion when a nurse changed the level', () => {
    render(<TriageSlip result={result} record={record} level={1} suggested={2} />)
    expect(document.body.querySelector('.print-slip')).toHaveTextContent('Nurse changed the suggestion (Level 2 · Emergency)')
  })
})
