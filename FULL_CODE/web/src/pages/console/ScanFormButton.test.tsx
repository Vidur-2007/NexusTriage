import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { render, screen, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { useRef } from 'react'
import type { FormScan } from '@/api/types'
import { SCAN_FIXTURE, SCAN_STATUS } from '@/mocks/fixtures/scan'
import { IntakeForm, type IntakeFormHandle } from './IntakeForm'
import { ScanFormButton } from './ScanFormButton'
import { scanToForm } from './scanDraft'

const scan = vi.hoisted(() => ({
  mutate: vi.fn(),
  reset: vi.fn(),
  isPending: false,
}))

// F27 bands are fetched by the form; these tests assert that nothing is sent.
vi.mock('@/api/features/l1-risk', async (orig) => ({ ...(await orig<object>()), useVitalBands: () => ({ data: undefined }) }))
vi.mock('@/api/hooks', () => ({
  useScanStatus: () => ({ data: SCAN_STATUS }),
  useScanForm: () => scan,
  useLlmStatus: () => ({ data: { enabled: false, languages: [], voice: false } }),
  useTranscribe: () => ({ mutate: vi.fn(), isPending: false }),
}))

function Harness({ onSubmit }: { onSubmit: () => void }) {
  const ref = useRef<IntakeFormHandle>(null)
  return (
    <QueryClientProvider client={new QueryClient({ defaultOptions: { queries: { retry: false, enabled: false } } })}>
      <ScanFormButton onFill={(values, check) => ref.current?.load(values, { check })} />
      <IntakeForm ref={ref} onSubmit={onSubmit} pending={false} />
    </QueryClientProvider>
  )
}

const photo = () => new File(['jpeg bytes'], 'form.jpg', { type: 'image/jpeg' })

describe('ScanFormButton', () => {
  beforeEach(() => {
    scan.mutate.mockImplementation((_blob: Blob, opts: { onSuccess: (s: FormScan) => void }) => opts.onSuccess(SCAN_FIXTURE))
  })
  afterEach(() => vi.restoreAllMocks())

  it('opens a dialog with the camera input, the print link and what will happen', async () => {
    const user = userEvent.setup()
    render(<Harness onSubmit={vi.fn()} />)
    await user.click(screen.getByRole('button', { name: 'Scan paper form' }))
    const dialog = screen.getByRole('dialog')
    const input = within(dialog).getByLabelText('Take a photo or choose a file')
    expect(input).toHaveAttribute('accept', 'image/*')
    expect(input).toHaveAttribute('capture', 'environment')
    expect(within(dialog).getByRole('link', { name: 'Print blank form' })).toHaveAttribute('href', '/intake-form.pdf')
    expect(within(dialog).getByTestId('scan-plan')).toHaveTextContent('Read on this device (offline) · handwriting shown as photo')
  })

  it('shows every field with confidence pills, the ticks and the warnings', async () => {
    const user = userEvent.setup()
    render(<Harness onSubmit={vi.fn()} />)
    await user.click(screen.getByRole('button', { name: 'Scan paper form' }))
    await user.upload(screen.getByLabelText('Take a photo or choose a file'), photo())
    expect(scan.mutate).toHaveBeenCalledOnce()
    const dialog = screen.getByRole('dialog')
    expect(within(dialog).getByRole('heading', { name: 'Check what was read' })).toBeInTheDocument()
    const row = (key: string) => dialog.querySelector(`[data-field="${key}"]`) as HTMLElement
    expect(row('spo2_pct')).toHaveTextContent('95')
    expect(row('weight_kg')).toHaveTextContent('triage does not use weight')
    // Staff vitals are listed first.
    expect(dialog.querySelector('[data-field]')).toHaveAttribute('data-field', 'bp_systolic')
    expect(row('age_years')).toHaveTextContent('58')
    expect(row('age_years').querySelector('[data-confidence]')).toBeNull()
    expect(row('arrival_mode')).toHaveTextContent('Family')
    expect(row('arrival_mode').querySelector('[data-confidence="check"]')).toHaveTextContent('check')
    expect(row('age_months').querySelector('[data-confidence="blank"]')).toBeInTheDocument()
    expect(row('chief_complaint')).toHaveTextContent('chest pain, struggling to breathe for 2 days')
    expect(within(dialog).getByRole('region', { name: 'Ticked' })).toHaveTextContent('Chest pain')
    expect(within(dialog).getByRole('region', { name: 'Check these' })).toHaveTextContent('Handwriting in describe not read')
    expect(within(dialog).getByRole('img', { name: 'Straightened page' })).toBeInTheDocument()
    // The first empty handwriting box has focus so staff can type what they read.
    expect(within(dialog).getByLabelText("Problem in the patient's words")).toHaveFocus()
  })

  it('fills the form for the nurse with the staff vitals, highlights the doubtful field, submits nothing', async () => {
    const user = userEvent.setup()
    const fetchSpy = vi.spyOn(globalThis, 'fetch')
    const onSubmit = vi.fn()
    render(<Harness onSubmit={onSubmit} />)
    await user.click(screen.getByRole('button', { name: 'Scan paper form' }))
    await user.upload(screen.getByLabelText('Take a photo or choose a file'), photo())
    await user.type(screen.getByLabelText("Problem in the patient's words"), 'pain since morning')
    await user.click(screen.getByRole('button', { name: 'Fill intake form' }))

    expect(screen.queryByRole('dialog')).toBeNull()
    expect(screen.getByLabelText('Age (years)')).toHaveValue('58')
    expect(screen.getByLabelText('Age (years)')).not.toHaveAttribute('data-check')
    expect(screen.getByLabelText('Chief complaint (any language)')).toHaveValue('chest pain, struggling to breathe for 2 days; pain since morning')
    expect(screen.getByLabelText('Known conditions')).toHaveValue('diabetes')
    expect(screen.getByLabelText('Current medicines')).toHaveValue('insulin')
    const arrival = screen.getByRole('radiogroup', { name: 'arrival mode' })
    expect(arrival).toHaveAttribute('data-check')
    expect(within(arrival).getByRole('radio', { name: 'Family' })).toBeChecked()
    const vitals: [string, string][] = [['BP systolic (mmHg)', '150'], ['BP diastolic (mmHg)', '92'], ['Pulse (bpm)', '104'], ['Temperature (°C)', '37.0'], ['SpO2 (%)', '95']]
    for (const [label, value] of vitals) expect(screen.getByLabelText(label)).toHaveValue(value)
    expect(screen.queryByLabelText(/weight/i)).toBeNull() // shown in the review only: not part of the triage record
    expect(onSubmit).not.toHaveBeenCalled()
    expect(fetchSpy).not.toHaveBeenCalled()

    // Editing the doubtful field clears its ring.
    await user.click(within(arrival).getByText('Walk-in'))
    expect(arrival).not.toHaveAttribute('data-check')
  })

  it('shows the server error and lets staff retry', async () => {
    const { ApiError } = await import('@/api/client')
    scan.mutate.mockImplementation((_b: Blob, opts: { onError: (e: unknown) => void }) => opts.onError(new ApiError(422, 'not a readable image (send a JPEG or PNG photo)')))
    const user = userEvent.setup()
    render(<Harness onSubmit={vi.fn()} />)
    await user.click(screen.getByRole('button', { name: 'Scan paper form' }))
    await user.upload(screen.getByLabelText('Take a photo or choose a file'), photo())
    expect(screen.getByRole('alert')).toHaveTextContent('Could not read the photo: not a readable image')
  })
})

describe('ScanFormButton: not our form', () => {
  it('stays on the upload screen with the reason when no markers were found and nothing was read', async () => {
    const warning = 'No corner markers found: photograph the whole printed form, or use the Gemini reader'
    const none: FormScan = { template_found: false, fields: {}, ticked: {}, draft: SCAN_FIXTURE.draft, crops: {}, page_preview: '', warnings: [warning] }
    scan.mutate.mockImplementation((_b: Blob, opts: { onSuccess: (s: FormScan) => void }) => opts.onSuccess(none))
    const user = userEvent.setup()
    render(<Harness onSubmit={vi.fn()} />)
    await user.click(screen.getByRole('button', { name: 'Scan paper form' }))
    await user.upload(screen.getByLabelText('Take a photo or choose a file'), photo())
    expect(screen.getByRole('alert')).toHaveTextContent(warning)
    expect(screen.queryByRole('heading', { name: 'Check what was read' })).toBeNull()
    expect(screen.queryByText('Not our printed form: read by Gemini')).toBeNull()
  })
})

describe('scanToForm', () => {
  it('replaces Gemini text with the edited handwriting and rings required blanks', () => {
    const s: FormScan = {
      ...SCAN_FIXTURE,
      fields: {
        ...SCAN_FIXTURE.fields,
        age_years: { value: null, confidence: 0, source: 'marks', note: 'two digits marked' },
        describe: { value: 'pain since mornin', confidence: 0.5, source: 'gemini', note: '' },
      },
      draft: { ...SCAN_FIXTURE.draft, age_years: '', chief_complaint: 'chest pain for 2 days; pain since mornin' },
    }
    const { values, check } = scanToForm(s, { describe: 'pain since morning', medicines: '' })
    expect(values.chief_complaint).toBe('chest pain for 2 days; pain since morning')
    expect(values.age_years).toBe('')
    expect(check).toEqual(expect.arrayContaining(['age_years', 'arrival_mode']))
    expect(check).not.toContain('chief_complaint') // staff typed it
    expect(values.spo2_pct).toBe('95')
    expect(check).not.toContain('weight_kg')
  })

  it('rings a doubtful vital and leaves an unmarked one blank without a ring', () => {
    const s: FormScan = {
      ...SCAN_FIXTURE,
      fields: {
        ...SCAN_FIXTURE.fields,
        temp_c: { value: '38', confidence: 0.55, source: 'marks', note: 'decimal not marked: check' },
        spo2_pct: { value: null, confidence: 0.9, source: 'none', note: 'not marked' },
      },
      draft: { ...SCAN_FIXTURE.draft, temp_c: '38', spo2_pct: '' },
    }
    const { values, check } = scanToForm(s, { describe: '', medicines: '' })
    expect(values.temp_c).toBe('38')
    expect(values.spo2_pct).toBe('')
    expect(check).toContain('temp_c')
    expect(check).not.toContain('spo2_pct')
  })

  it('rings Gemini handwriting left as read', () => {
    const s: FormScan = {
      ...SCAN_FIXTURE,
      fields: { ...SCAN_FIXTURE.fields, describe: { value: 'sweating', confidence: 0.5, source: 'gemini', note: '' } },
      draft: { ...SCAN_FIXTURE.draft, chief_complaint: 'chest pain; sweating' },
    }
    const { values, check } = scanToForm(s, { describe: 'sweating', medicines: '' })
    expect(values.chief_complaint).toBe('chest pain; sweating')
    expect(check).toContain('chief_complaint')
  })
})
