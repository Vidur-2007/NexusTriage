import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { render, screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import type { ReactNode } from 'react'
import type { VisitHistory, VitalBands } from '@/api/features/l1-risk'
import type { TriageResult } from '@/api/types'
import ResultBadges from '@/components/slots/result/l1-badges'
import ResultDeterioration from '@/components/slots/result/l1-deterioration'
import { useUi } from '@/store/ui'
import { IntakeForm } from './IntakeForm'
import { ZoneBar } from './ZoneBar'

const server = vi.hoisted(() => ({ get: vi.fn(), post: vi.fn() }))
vi.mock('@/api/client', () => ({ get: server.get, post: server.post, USE_MOCKS: false, ApiError: class extends Error {} }))
vi.mock('sonner', () => ({ toast: { success: vi.fn(), error: vi.fn(), message: vi.fn() } }))

const Z = (low: number, high: number, zone: 'red' | 'amber', rule_id: string) => ({ low, high, zone, rule_id, primer_ref: 'Primer 3B' })
const CHILD: VitalBands = {
  bp_systolic: { plausible: [20, 260], normal: [76, 260], zones: [Z(20, 76, 'red', 'A.SBP_PALS_1_10Y')] },
  bp_diastolic: { plausible: [20, 260], normal: [20, 260], zones: [] },
  pulse_bpm: { plausible: [25, 250], normal: [60, 140], zones: [Z(25, 60, 'red', 'A.HR_LT_60_UNDER_8'), Z(140, 250, 'red', 'B.HR_3_8Y_GT_140')] },
  temp_c: { plausible: [30, 45], normal: [35, 39.1], zones: [Z(30, 35, 'red', 'B.TEMP_LE_35'), Z(39.1, 45, 'amber', 'C.TEMP_GE_39_1')] },
  spo2_pct: { plausible: [50, 100], normal: [93, 100], zones: [Z(50, 92, 'red', 'B.SPO2_LT_92'), Z(92, 93, 'amber', 'C.SPO2_92_93')] },
}
const HISTORY: VisitHistory = {
  visit_id: 'OPD-F28MOCK', since: '2026-08-10T10:12:00',
  entries: [
    { at: '2026-08-10T10:12:00', source: 'console', level: '3', red_flags: [], vitals: { spo2_pct: 96, pulse_bpm: 88 } },
    { at: '2026-08-10T10:40:00', source: 'recheck', level: '2', red_flags: [], vitals: { spo2_pct: 91, pulse_bpm: 112 } },
  ],
  findings: [
    { code: 'spo2_drop', vital: 'spo2_pct', before: 96, after: 91, message: 'SpO2 96 → 91' },
    { code: 'pulse_rise', vital: 'pulse_bpm', before: 88, after: 112, message: 'pulse 88 → 112' },
  ],
}

function wrap(ui: ReactNode) {
  const qc = new QueryClient({ defaultOptions: { queries: { retry: false } } })
  return render(<QueryClientProvider client={qc}>{ui}</QueryClientProvider>)
}

describe('F27 paediatric mode and pregnancy prompts', () => {
  beforeEach(() => {
    useUi.setState({ lang: 'en' })
    server.get.mockResolvedValue(CHILD)
  })
  afterEach(() => vi.resetAllMocks())

  it('under 5: ranges for age, BP behind "BP measured?", "Parent\'s words", and a zone bar', async () => {
    const user = userEvent.setup()
    wrap(<IntakeForm onSubmit={vi.fn()} pending={false} />)
    await user.type(screen.getByLabelText(/Age/i, { selector: 'input#age_years' }), '3')
    expect(await screen.findByText(/for age 60–140/)).toBeInTheDocument()
    expect(server.get).toHaveBeenCalledWith(expect.stringContaining('/reference/vital-bands?age_years=3'))
    expect(screen.getByText("Parent's words")).toBeInTheDocument()
    expect(document.getElementById('bp_systolic')).toBeNull()
    await user.click(screen.getByRole('button', { name: 'BP measured? Add it' }))
    expect(document.getElementById('bp_systolic')).not.toBeNull()
    await waitFor(() => expect(document.activeElement?.id).toBe('bp_systolic')) // focus moves to the revealed BP
    await user.type(document.getElementById('pulse_bpm')!, '150')
    expect(await screen.findByRole('img', { name: /red zone: B.HR_3_8Y_GT_140/ })).toHaveAttribute('data-zone', 'red')
  })

  it('adults keep the plain form', async () => {
    const user = userEvent.setup()
    wrap(<IntakeForm onSubmit={vi.fn()} pending={false} />)
    await user.type(document.getElementById('age_years')!, '34')
    expect(document.getElementById('bp_systolic')).not.toBeNull()
    expect(screen.queryByText("Parent's words")).toBeNull()
  })

  it('pregnancy prompts append phrases the lexicon reads', async () => {
    const user = userEvent.setup()
    wrap(<IntakeForm onSubmit={vi.fn()} pending={false} />)
    await user.type(document.getElementById('age_years')!, '26')
    await user.click(screen.getByText('Female', { exact: true }))
    expect(screen.queryByRole('group', { name: 'Ask in pregnancy' })).toBeNull()
    await user.click(screen.getByText('Yes', { exact: true }))
    const prompts = screen.getByRole('group', { name: 'Ask in pregnancy' })
    await user.click(within(prompts).getByRole('button', { name: /Headache/ }))
    await user.click(within(prompts).getByRole('button', { name: /Blurred vision/ }))
    expect(document.getElementById('chief_complaint')).toHaveValue('severe headache, blurred vision')
    expect(within(prompts).getByRole('button', { name: /Headache/ })).toHaveAttribute('aria-pressed', 'true')
  })

  it('zone bar marks green inside the normal gap', () => {
    render(<ZoneBar vital="spo2_pct" bands={CHILD.spo2_pct} value={97} />)
    expect(screen.getByRole('img')).toHaveAttribute('data-zone', 'green')
  })
})

describe('F27 badges, F28 deterioration', () => {
  beforeEach(() => useUi.setState({ lang: 'en', role: 'nurse' }))
  afterEach(() => vi.resetAllMocks())

  it('shows risk badges', async () => {
    server.get.mockResolvedValue([{ code: 'elderly', label: 'Elderly (70 y)' }, { code: 'ambulance', label: 'Ambulance-referred' }])
    wrap(<ResultBadges result={{ visit_id: 'OPD-F27MOCK' } as TriageResult} />)
    expect(await screen.findByText('Elderly ≥ 65')).toBeInTheDocument()
    expect(screen.getByText('Ambulance-referred')).toBeInTheDocument()
  })

  it('says what got worse since when, draws trends, and escalates in one audited click', async () => {
    const user = userEvent.setup()
    server.get.mockResolvedValue(HISTORY)
    server.post.mockResolvedValue({ visit_id: 'OPD-F28MOCK', level: 1 })
    wrap(<ResultDeterioration result={{ visit_id: 'OPD-F28MOCK', level: 2, latency_ms: 1 } as TriageResult} />)
    expect(await screen.findByRole('alert')).toHaveTextContent('Worse since 10:12: SpO2 96 → 91, pulse 88 → 112')
    expect(document.querySelector('[data-trend="spo2_pct"]')).toHaveTextContent('96 → 91')
    await user.click(screen.getByRole('button', { name: /Escalate/ }))
    expect(server.post).toHaveBeenCalledWith('/queue/OPD-F28MOCK/action', { action: 'escalate', reason: 'deterioration since 10:12: SpO2 96 → 91, pulse 88 → 112', role: 'nurse' })
  })

  it('stays hidden with a single triage', async () => {
    server.get.mockResolvedValue({ ...HISTORY, entries: HISTORY.entries.slice(0, 1), findings: [] })
    const { container } = wrap(<ResultDeterioration result={{ visit_id: 'OPD-F28MOCK', level: 3, latency_ms: 1 } as TriageResult} />)
    await waitFor(() => expect(server.get).toHaveBeenCalled())
    expect(container).toBeEmptyDOMElement()
  })
})
