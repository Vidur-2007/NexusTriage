import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { render, screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { RESULT_REPLACED_EVENT, toggle, type FollowupPreview, type FollowupQuestion, type ResultReplaced } from '@/api/features/l1-followup'
import type { IntakeRecord, TriageResult } from '@/api/types'
import { useUi } from '@/store/ui'
import ResultFollowup from './l1-followup'

const server = vi.hoisted(() => ({ post: vi.fn() }))
vi.mock('@/api/client', () => ({ get: vi.fn(), post: server.post, USE_MOCKS: false, ApiError: class extends Error {} }))
vi.mock('sonner', () => ({ toast: { success: vi.fn(), error: vi.fn(), message: vi.fn() } }))

const L = (en: string, hi: string, te: string) => ({ en, hi, te })
const opt = (id: string, label: ReturnType<typeof L>, none = false) => ({ id, label, none, append: none ? null : id, set: {} })
const FEVER: FollowupQuestion = {
  id: 'Q.FEVER_SIGNS', multi: true, text: L('With the fever, is there any of these?', 'बुखार के साथ, क्या इनमें से कुछ है?', 'జ్వరంతో పాటు, వీటిలో ఏదైనా ఉందా?'),
  options: [opt('gums', L('Bleeding from gums or nose', 'मसूड़ों या नाक से खून', 'చిగుళ్ళు లేదా ముక్కు నుండి రక్తం')), opt('rash', L('Red spots', 'लाल दाने', 'ఎర్రని మచ్చలు')), opt('none', L('None of these', 'इनमें से कोई नहीं', 'వీటిలో ఏదీ లేదు'), true)],
}
const DAYS: FollowupQuestion = {
  id: 'Q.FEVER_DAYS', multi: false, text: L('For how many days has the fever been there?', 'बुखार कितने दिन से है?', 'జ్వరం ఎన్ని రోజులుగా ఉంది?'),
  options: [opt('d1', L('Today or 1 day', 'आज से या 1 दिन', 'ఈరోజు లేదా 1 రోజు')), opt('d4_plus', L('4 days or more', '4 दिन या उससे ज़्यादा', '4 రోజులు లేదా అంతకంటే ఎక్కువ'))],
}
const result = (level: TriageResult['level'], red_flags: string[] = []) => ({ visit_id: 'OPD-F13MOCK', level, red_flags, department: level === 2 ? 'Emergency/Casualty' : 'General Medicine' }) as TriageResult
const RECORD = { visit_id: 'OPD-F13MOCK', arrival_ts: '2026-08-25T10:00:00', chief_complaint: 'bukhar hai, bleeding gums' } as IntakeRecord
const PREVIEW: FollowupPreview = {
  visit_id: 'OPD-F13MOCK', before: result(3), after: result(2, ['RF_DENGUE_WARNING']), changed: true,
  summary: 'Level 3 → Level 2: RF_DENGUE_WARNING', new_flags: ['RF_DENGUE_WARNING'], kept_level: null, record: RECORD,
}

function routes(questions: FollowupQuestion[], preview: FollowupPreview = PREVIEW) {
  server.post.mockImplementation((path: string) => {
    if (path === '/followup/questions') return Promise.resolve({ visit_id: 'OPD-F13MOCK', questions })
    if (path === '/followup/preview') return Promise.resolve(preview)
    if (path === '/triage') return Promise.resolve(result(2, ['RF_DENGUE_WARNING']))
    return Promise.reject(new Error(path))
  })
}

function renderSlot() {
  const qc = new QueryClient({ defaultOptions: { queries: { retry: false } } })
  return render(
    <QueryClientProvider client={qc}>
      <ResultFollowup result={result(3)} />
    </QueryClientProvider>,
  )
}

describe('follow-up questions', () => {
  beforeEach(() => useUi.setState({ lang: 'en' }))
  afterEach(() => vi.resetAllMocks())

  it('shows nothing when the bank has no questions for the visit', async () => {
    routes([])
    const { container } = renderSlot()
    await waitFor(() => expect(server.post).toHaveBeenCalledWith('/followup/questions', { visit_id: 'OPD-F13MOCK' }))
    expect(container).toBeEmptyDOMElement()
  })

  it('asks in the screen language with large tap targets', async () => {
    const user = userEvent.setup()
    useUi.setState({ lang: 'hi' })
    routes([DAYS, FEVER])
    renderSlot()
    await user.click(await screen.findByRole('button', { name: '2 छोटे सवाल पूछें' }))
    const dialog = screen.getByRole('dialog')
    expect(within(dialog).getByText('बुखार कितने दिन से है?')).toBeInTheDocument()
    const gums = within(dialog).getByRole('checkbox', { name: 'मसूड़ों या नाक से खून' })
    expect(gums).toHaveClass('min-h-12')
    expect(within(dialog).getAllByRole('radio')).toHaveLength(2)
    expect(within(dialog).getByRole('button', { name: 'नया ट्राइएज देखें' })).toBeDisabled()
  })

  it('previews the change, then "Use updated triage" re-triages the same visit as source followup', async () => {
    const user = userEvent.setup()
    routes([DAYS, FEVER])
    const replaced = vi.fn()
    const onReplaced = (e: Event) => replaced((e as CustomEvent<ResultReplaced>).detail)
    window.addEventListener(RESULT_REPLACED_EVENT, onReplaced)
    renderSlot()
    await user.click(await screen.findByRole('button', { name: 'Ask 2 quick questions' }))
    await user.click(screen.getByRole('radio', { name: '4 days or more' }))
    await user.click(screen.getByRole('checkbox', { name: 'Bleeding from gums or nose' }))
    await user.click(screen.getByRole('button', { name: 'See updated triage' }))
    expect(server.post).toHaveBeenCalledWith('/followup/preview', { visit_id: 'OPD-F13MOCK', answers: { 'Q.FEVER_DAYS': ['d4_plus'], 'Q.FEVER_SIGNS': ['gums'] } })
    expect(await screen.findByRole('status')).toHaveTextContent('Level 3 → Level 2: RF_DENGUE_WARNING')
    expect(screen.getByText('Complaint now reads: bukhar hai, bleeding gums')).toBeInTheDocument()
    expect(server.post.mock.calls.filter(([p]) => p === '/triage')).toHaveLength(0) // the preview queues nothing

    await user.click(screen.getByRole('button', { name: 'Use updated triage' }))
    await waitFor(() => expect(replaced).toHaveBeenCalled())
    expect(server.post).toHaveBeenCalledWith('/triage', { ...RECORD, source: 'followup' })
    expect(replaced.mock.calls[0]![0]).toMatchObject({ result: { level: 2, red_flags: ['RF_DENGUE_WARNING'] }, record: RECORD })
    await waitFor(() => expect(screen.queryByRole('dialog')).toBeNull())
    window.removeEventListener(RESULT_REPLACED_EVENT, onReplaced)
  })

  it('"Keep" closes without re-triaging, and says which level the queue keeps', async () => {
    const user = userEvent.setup()
    routes([FEVER], { ...PREVIEW, after: result(4), new_flags: [], changed: true, kept_level: '3', summary: 'Level 3 → Level 4' })
    renderSlot()
    await user.click(await screen.findByRole('button', { name: 'Ask 1 quick question' }))
    await user.click(screen.getByRole('checkbox', { name: 'Red spots' }))
    await user.click(screen.getByRole('button', { name: 'See updated triage' }))
    expect(await screen.findByRole('status')).toHaveTextContent('Level 3 → Level 4')
    expect(screen.getByText('The queue keeps Level 3, the more urgent level.')).toBeInTheDocument()
    await user.click(screen.getByRole('button', { name: 'Keep' }))
    await waitFor(() => expect(screen.queryByRole('dialog')).toBeNull())
    expect(server.post.mock.calls.filter(([p]) => p === '/triage')).toHaveLength(0)
  })

  it('"None of these" clears the other ticks; a single-choice question keeps one', () => {
    expect(toggle(FEVER, ['gums', 'rash'], 'none')).toEqual(['none'])
    expect(toggle(FEVER, ['none'], 'gums')).toEqual(['gums'])
    expect(toggle(FEVER, ['gums'], 'gums')).toEqual([])
    expect(toggle(DAYS, ['d1'], 'd4_plus')).toEqual(['d4_plus'])
  })
})
