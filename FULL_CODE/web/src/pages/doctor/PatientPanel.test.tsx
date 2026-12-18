import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { render, screen } from '@testing-library/react'
import type { CurrentPatient, Handover } from '@/api/features/l2-doctor'
import { PatientPanel } from './PatientPanel'

const state: { handover: Handover | null } = { handover: null }
vi.mock('@/api/features/l2-doctor', async (orig) => ({
  ...(await orig<typeof import('@/api/features/l2-doctor')>()),
  useHandover: () => ({ isPending: false, data: state.handover }),
}))

const patient: CurrentPatient = {
  item: {
    visit_id: 'OPD-TEST0001', level: 2, triaged_level: 2, department: 'Emergency/Casualty', red_flags: ['RF_CHEST_PAIN_CARDIAC'],
    arrival_ts: '2026-08-25T09:00:00', waited_min: 14, status: 'called', overdue: false, lane: 'main',
  },
  token: 47, called_at: '2026-08-25T09:14:00', called_wall: '2026-12-18T10:02:00',
  complaint: 'chest pain since morning, sweating', age: 66, sex: 'M',
  reasons: ['Pulse 135 > 130 → at least Level 2', 'Phrase "sweating" → RF_CHEST_PAIN_CARDIAC'],
  rule_hits: [{ rule_id: 'B.HR_GT_130', max_level: 2, reason: 'Pulse 135 > 130 → at least Level 2', primer_ref: 'Primer 3B', inputs: {} }],
  vitals: [
    { name: 'pulse_bpm', value: 135, state: 'ok', note: '' },
    { name: 'temp_c', value: 39.3, state: 'recovered', note: '102.7 read as °F → 39.3 °C' },
  ],
  notes: [],
}

const wrap = (ui: React.ReactNode) => render(<QueryClientProvider client={new QueryClient()}>{ui}</QueryClientProvider>)

describe('doctor PatientPanel', () => {
  afterEach(() => {
    state.handover = null
  })

  it("falls back to the stored result's reasons while the handover endpoint is missing", () => {
    wrap(<PatientPanel patient={patient} />)
    expect(screen.getByTestId('l2-doctor-token')).toHaveTextContent('Token 47')
    const reasons = screen.getByTestId('l2-doctor-reasons')
    expect(reasons).toHaveTextContent('Handover summary not available yet')
    expect(reasons).toHaveTextContent('Pulse 135 > 130 → at least Level 2')
    expect(screen.queryByTestId('l2-doctor-handover')).toBeNull()
    expect(screen.getByText('B.HR_GT_130')).toBeInTheDocument()
    expect(screen.getByText('102.7 read as °F → 39.3 °C', { exact: false })).toBeInTheDocument()
    expect(document.getElementById('tpl-complaint')).toHaveValue('chest pain since morning, sweating') // F49 prefill
    expect(document.getElementById('tpl-findings')).toHaveValue('Vitals: HR 135, T 39.3 °C')
    expect(screen.getByRole('button', { name: 'Save note and mark Seen' })).toBeDisabled()
  })

  it("shows L1's handover lines when the endpoint answers", () => {
    state.handover = { text: '', lines: ['66 M, brought by family, waiting 12 min (token 47)', 'Red flags: RF_CHEST_PAIN_CARDIAC'], generated_at: '' }
    wrap(<PatientPanel patient={patient} />)
    expect(screen.getByTestId('l2-doctor-handover')).toHaveTextContent('66 M, brought by family')
    expect(screen.queryByTestId('l2-doctor-reasons')).toBeNull()
  })
})
