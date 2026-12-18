import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { render, screen } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { CHECK_FIELDS_EVENT, type QualityReport } from '@/api/features/l1-quality'
import type { TriageRequest, TriageResult } from '@/api/types'
import { useUi } from '@/store/ui'
import QualityRing from '../intake/l1-quality-ring'
import ResultQuality from './l1-quality'

const server = vi.hoisted(() => ({ get: vi.fn() }))
vi.mock('@/api/client', () => ({ get: server.get, post: vi.fn(), USE_MOCKS: false, ApiError: class extends Error {} }))

const REPORT: QualityReport = {
  visit_id: 'OPD-Q0001', score: 60, band: 'check',
  items: [
    { code: 'Q.MISSING.temp_c', severity: 'warn', message: 'temperature not recorded', penalty: 10, fields: ['temp_c'] },
    { code: 'C.BP_ORDER', severity: 'warn', message: 'Diastolic 120 is not below systolic 80', penalty: 10, fields: ['bp_systolic', 'bp_diastolic'] },
  ],
  contradictions: [{ id: 'C.BP_ORDER', message: 'Diastolic 120 is not below systolic 80', fields: ['bp_systolic', 'bp_diastolic'] }],
  ood: { similarity: 0.12, threshold: 0.442, unusual: true, note: '' },
}

function renderAll(load = vi.fn()) {
  const qc = new QueryClient({ defaultOptions: { queries: { retry: false } } })
  const values = { age_years: 40, sex: 'M', arrival_mode: 'walk-in', bp_systolic: 80, bp_diastolic: 120 } as TriageRequest
  render(
    <QueryClientProvider client={qc}>
      <QualityRing getValues={() => values} load={load} />
      <ResultQuality result={{ visit_id: 'OPD-Q0001' } as TriageResult} />
    </QueryClientProvider>,
  )
  return load
}

describe('quality chip', () => {
  beforeEach(() => useUi.setState({ lang: 'en' }))
  afterEach(() => vi.resetAllMocks())

  it('shows score and band, expands to the items with contradictions in amber, and rings the fields', async () => {
    const user = userEvent.setup()
    server.get.mockResolvedValue(REPORT)
    const load = renderAll()
    const chip = await screen.findByRole('button', { name: /Form quality 60/ })
    expect(chip).toHaveTextContent('check')
    expect(chip).toHaveTextContent('1 to check')
    expect(screen.getByText('Unusual input')).toBeInTheDocument()
    expect(screen.queryByText('temperature not recorded')).toBeNull()
    await user.click(chip)
    const contradiction = screen.getByText('Diastolic 120 is not below systolic 80').closest('li')!
    expect(contradiction).toHaveClass('text-l3')
    expect(screen.getByText('A guide for the nurse: it never changes the level.')).toBeInTheDocument()
    await user.click(screen.getByRole('button', { name: 'Show on form' }))
    expect(load).toHaveBeenCalledTimes(1)
    expect(load.mock.calls[0]![1]).toEqual({ check: ['temp_c', 'bp_systolic', 'bp_diastolic'] })
    expect(load.mock.calls[0]![0]).toMatchObject({ bp_systolic: '80', bp_diastolic: '120', age_years: '40' })
    expect(server.get).toHaveBeenCalledWith('/quality/OPD-Q0001')
  })

  it('ignores ring requests while the form is not valid', () => {
    const load = vi.fn()
    const qc = new QueryClient()
    render(
      <QueryClientProvider client={qc}>
        <QualityRing getValues={() => null} load={load} />
      </QueryClientProvider>,
    )
    window.dispatchEvent(new CustomEvent(CHECK_FIELDS_EVENT, { detail: ['temp_c'] }))
    expect(load).not.toHaveBeenCalled()
  })
})
