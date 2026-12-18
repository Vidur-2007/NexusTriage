import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { render, screen, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { useRef } from 'react'
import type { FormScan } from '@/api/types'
import { SCAN_FIXTURE, SCAN_STATUS } from '@/mocks/fixtures/scan'
import { useUi } from '@/store/ui'
import { IntakeForm, type IntakeFormHandle } from './IntakeForm'
import { ScanFormButton } from './ScanFormButton'

// F27 bands are fetched by the form; these tests assert that nothing is sent.
vi.mock('@/api/features/l1-risk', async (orig) => ({ ...(await orig<object>()), useVitalBands: () => ({ data: undefined }) }))
vi.mock('@/api/hooks', () => ({
  useScanStatus: () => ({ data: SCAN_STATUS }),
  useScanForm: () => ({
    mutate: (_blob: Blob, opts: { onSuccess: (s: FormScan) => void }) => opts.onSuccess(SCAN_FIXTURE),
    reset: vi.fn(),
    isPending: false,
  }),
  useLlmStatus: () => ({ data: { enabled: false, languages: [], voice: false } }),
  useTranscribe: () => ({ mutate: vi.fn(), isPending: false }),
}))

function Harness({ onSubmit = vi.fn() }: { onSubmit?: () => void }) {
  const ref = useRef<IntakeFormHandle>(null)
  return (
    <QueryClientProvider client={new QueryClient({ defaultOptions: { queries: { retry: false, enabled: false } } })}>
      <ScanFormButton onFill={(values, check) => ref.current?.load(values, { check })} />
      <IntakeForm ref={ref} onSubmit={onSubmit} pending={false} />
    </QueryClientProvider>
  )
}

const complaint = () => screen.getByRole<HTMLTextAreaElement>('textbox', { name: /मुख्य शिकायत|ప్రధాన సమస్య/ })

describe('Intake form in Hindi and Telugu', () => {
  afterEach(() => useUi.getState().setLang('en'))

  it('shows labels, options, vitals, hints and picks in Hindi', () => {
    useUi.getState().setLang('hi')
    render(<Harness />)
    expect(screen.getByLabelText('आयु (वर्ष)')).toBeInTheDocument()
    expect(screen.getByLabelText('पुरुष')).toBeInTheDocument()
    expect(screen.getByLabelText('एम्बुलेंस')).toBeInTheDocument()
    expect(screen.getByLabelText('नब्ज़ (bpm)')).toBeInTheDocument()
    expect(screen.getByLabelText('ऊपर का बीपी (mmHg)')).toHaveAttribute('placeholder', 'नहीं मापा')
    expect(complaint()).toHaveAttribute('placeholder', 'जैसे: सीने में दर्द, पसीना')
    expect(screen.getByRole('button', { name: '+ सीने में दर्द' })).toBeInTheDocument()
    expect(screen.queryByText(/Male|Walk-in|chest pain/)).toBeNull()
  })

  it('inserts the Hindi phrase from a Hindi quick pick (triage reads it the same)', async () => {
    useUi.getState().setLang('hi')
    render(<Harness />)
    await userEvent.click(screen.getByRole('button', { name: '+ सीने में दर्द' }))
    await userEvent.click(screen.getByRole('button', { name: '+ बुखार' }))
    expect(complaint()).toHaveValue('सीने में दर्द, बुखार')
  })

  it('shows Telugu picks but inserts English (triage does not read Telugu script)', async () => {
    useUi.getState().setLang('te')
    render(<Harness />)
    await userEvent.click(screen.getByRole('button', { name: '+ ఛాతీ నొప్పి' }))
    expect(complaint()).toHaveValue('chest pain')
  })

  it('shows validation errors in Hindi', async () => {
    useUi.getState().setLang('hi')
    render(<Harness />)
    await userEvent.type(screen.getByLabelText('नब्ज़ (bpm)'), 'abc')
    await userEvent.click(screen.getByRole('button', { name: /ट्राइएज करें/ }))
    const alert = await screen.findByRole('alert')
    expect(alert).toHaveTextContent('आयु ज़रूरी है')
    expect(alert).toHaveTextContent('लिंग चुनें')
    expect(alert).toHaveTextContent('नब्ज़: संख्या लिखें')
  })

  it('shows the scan review in Hindi, ticked items with the form\'s own Hindi labels', async () => {
    useUi.getState().setLang('hi')
    render(<Harness />)
    await userEvent.click(screen.getByRole('button', { name: 'पेपर फ़ॉर्म स्कैन करें' }))
    const dialog = await screen.findByRole('dialog')
    await userEvent.upload(within(dialog).getByLabelText(/फ़ोटो/), new File(['x'], 'form.jpg', { type: 'image/jpeg' }))
    const ticked = await within(dialog).findByRole('region', { name: 'निशान लगे' })
    expect(ticked).toHaveTextContent('सीने में दर्द')
    expect(ticked).toHaveTextContent('शुगर')
    expect(within(dialog).getByText('पुरुष')).toBeInTheDocument()
  })
})
