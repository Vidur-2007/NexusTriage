import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { render, screen, waitFor } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { createRef, type ReactNode } from 'react'
import type { MedsCheck } from '@/api/features/l1-meds'
import type { TriageResult } from '@/api/types'
import ResultFhir from '@/components/slots/result/l1-fhir'
import ResultMeds from '@/components/slots/result/l1-meds'
import { useUi } from '@/store/ui'
import { IntakeForm, type IntakeFormHandle } from './IntakeForm'

const server = vi.hoisted(() => ({ get: vi.fn(), post: vi.fn(), request: vi.fn() }))
vi.mock('@/api/client', () => ({ get: server.get, post: server.post, request: server.request, USE_MOCKS: false, ApiError: class extends Error {} }))
vi.mock('@/api/features/l1-risk', async (orig) => ({ ...(await orig<object>()), useVitalBands: () => ({ data: undefined }) }))
vi.mock('@/lib/shrinkImage', () => ({ shrinkImage: (f: Blob) => Promise.resolve(f) }))
vi.mock('sonner', () => ({ toast: { success: vi.fn(), error: vi.fn(), message: vi.fn(), warning: vi.fn() } }))

const el = (id: string) => document.getElementById(id) as HTMLInputElement

function wrap(ui: ReactNode) {
  const qc = new QueryClient({ defaultOptions: { queries: { retry: false } } })
  return render(<QueryClientProvider client={qc}>{ui}</QueryClientProvider>)
}

const RESULT = { visit_id: 'OPD-F46TEST' } as TriageResult

beforeEach(() => {
  server.get.mockReset()
  server.post.mockReset()
  server.request.mockReset()
  localStorage.clear()
  useUi.setState({ lang: 'en', role: 'nurse' })
})

describe('F46 allergy field', () => {
  it('is kept out of the triage request and read through the form handle', async () => {
    server.get.mockResolvedValue({ offline: true, handwriting: false, any_form: false })
    const onSubmit = vi.fn()
    const ref = createRef<IntakeFormHandle>()
    const user = userEvent.setup()
    wrap(<IntakeForm ref={ref} onSubmit={onSubmit} pending={false} />)
    await user.type(el('age_years'), '40')
    await user.click(screen.getByText('Male', { exact: true }))
    await user.click(screen.getByText('Walk-in', { exact: true }))
    await user.type(el('chief_complaint'), 'dant dard')
    await user.type(el('current_medications'), 'amoxicillin')
    await user.type(el('allergies'), ' penicillin ')
    await user.click(screen.getByRole('button', { name: /Triage/ }))
    await waitFor(() => expect(onSubmit).toHaveBeenCalled())
    const req = onSubmit.mock.calls[0]![0] as Record<string, unknown>
    expect(req.current_medications).toBe('amoxicillin')
    expect(JSON.stringify(req)).not.toMatch(/penicillin|allerg/i)
    expect(ref.current!.getAllergies()).toBe('penicillin')
  })
})

describe('F48 Read prescription', () => {
  it('is hidden while the LLM vision layer is off', async () => {
    server.get.mockResolvedValue({ offline: true, handwriting: false, any_form: false })
    wrap(<IntakeForm onSubmit={() => undefined} pending={false} />)
    await waitFor(() => expect(server.get).toHaveBeenCalledWith('/intake-form/status'))
    expect(screen.queryByRole('button', { name: 'Read prescription' })).toBeNull()
  })

  it('fills Current medicines as a ringed draft from the photo', async () => {
    server.get.mockResolvedValue({ offline: true, handwriting: true, any_form: true })
    server.request.mockResolvedValue({ lines: [{ line: 'Amoxicillin 500 mg TDS', confidence: 0.9 }], current_medications: 'Amoxicillin 500 mg TDS', unreadable: false })
    const user = userEvent.setup()
    wrap(<IntakeForm onSubmit={() => undefined} pending={false} />)
    await user.type(el('current_medications'), 'metformin')
    await screen.findByRole('button', { name: 'Read prescription' })
    await user.upload(screen.getByLabelText('Read prescription', { selector: 'input' }), new File(['x'], 'rx.jpg', { type: 'image/jpeg' }))
    await waitFor(() => expect(el('current_medications').value).toBe('metformin; Amoxicillin 500 mg TDS'))
    expect(el('current_medications')).toHaveAttribute('data-check')
    const [path, init] = server.request.mock.calls[0]! as [string, RequestInit]
    expect(path).toBe('/quality/prescription')
    expect(init.body).toBeInstanceOf(FormData)
  })
})

describe('F46 result card', () => {
  it('shows the highlights with "Check with the doctor" and saves an edited allergy', async () => {
    const check: MedsCheck = {
      allergies: 'penicillin',
      medicines: [],
      highlights: [
        { kind: 'allergy_class', class_id: 'penicillins', class_label: 'penicillins', items: ['amoxicillin 500'], message: '' },
        { kind: 'duplicate_class', class_id: 'nsaids', class_label: 'NSAIDs (painkillers)', items: ['ibuprofen', 'diclofenac'], message: '' },
      ],
    }
    server.get.mockResolvedValue(check)
    server.request.mockResolvedValue({ ...check, allergies: 'penicillin, sulfa' })
    const user = userEvent.setup()
    wrap(<ResultMeds result={RESULT} />)
    const notes = await screen.findAllByRole('note')
    expect(notes[0]).toHaveTextContent('Allergy: penicillin. amoxicillin 500 is in the same class (penicillins). Check with the doctor.')
    expect(notes[1]).toHaveTextContent('Two medicines of the same class (NSAIDs (painkillers)): ibuprofen, diclofenac. Check with the doctor.')
    await user.click(screen.getByRole('button', { name: 'Edit' }))
    const input = screen.getByRole('textbox', { name: 'Allergies' })
    await user.clear(input)
    await user.type(input, 'penicillin, sulfa{Enter}')
    await waitFor(() => expect(document.querySelector('[data-allergies]')).toHaveTextContent('penicillin, sulfa'))
    expect(server.request).toHaveBeenCalledWith('/visits/OPD-F46TEST/allergies', { method: 'PUT', body: JSON.stringify({ allergies: 'penicillin, sulfa', role: 'nurse' }) })
  })
})

describe('F44 FHIR download', () => {
  it('downloads the bundle as a file and says it is an export only', async () => {
    server.get.mockResolvedValue(JSON.stringify({ resourceType: 'Bundle', type: 'collection', entry: [] })) // fhir+json arrives as text
    const blobs: Blob[] = []
    const created = vi.fn((b: Blob) => (blobs.push(b), 'blob:fhir'))
    vi.stubGlobal('URL', Object.assign(URL, { createObjectURL: created, revokeObjectURL: vi.fn() }))
    const click = vi.spyOn(HTMLAnchorElement.prototype, 'click').mockImplementation(() => undefined)
    const user = userEvent.setup()
    wrap(<ResultFhir result={RESULT} />)
    expect(screen.getByText(/Export file only \(FHIR R4\): nothing is sent to any other system\./)).toBeInTheDocument()
    await user.click(screen.getByRole('button', { name: 'Download FHIR JSON' }))
    await waitFor(() => expect(click).toHaveBeenCalled())
    expect(server.get).toHaveBeenCalledWith('/visits/OPD-F46TEST/fhir?role=nurse')
    expect(JSON.parse(await blobs[0]!.text())).toEqual({ resourceType: 'Bundle', type: 'collection', entry: [] })
    click.mockRestore()
  })
})
