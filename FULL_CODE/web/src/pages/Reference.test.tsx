import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { render, screen, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import type { ReactNode } from 'react'
import { MemoryRouter } from 'react-router'
import { primerAnchor, type ComplaintStructure } from '@/api/features/l1-reference'
import type { TriageResult } from '@/api/types'
import ResultStructure from '@/components/slots/result/l1-structure'
import { PrimerRef } from '@/pages/console/RuleBanner'
import { useUi } from '@/store/ui'
import { Component as Reference } from './Reference'

const server = vi.hoisted(() => ({ get: vi.fn() }))
vi.mock('@/api/client', () => ({ get: server.get, post: vi.fn(), USE_MOCKS: false, ApiError: class extends Error {} }))

const DATA: Record<string, unknown> = {
  '/reference/primer': [{ number: '3', title: 'The decision steps', markdown: '### Step B: Level 2 if ANY red flag\n\nSpO2 < 92.', subsections: [{ anchor: '3B', title: 'Level 2' }] }],
  '/reference/red-flags': [{ code: 'RF_SNAKEBITE', definition: 'Any snakebite' }, { code: 'RF_DENGUE_WARNING', definition: 'Fever with warning signs' }],
  '/reference/departments': [{ department: 'General Medicine', typical_complaints: 'fever, cough' }],
  '/reference/glossary': { needs_proofreading: ['hi', 'te'], entries: [{ term: 'red flag', en: 'A serious sign', hi: 'गंभीर संकेत', te: 'తీవ్రమైన సూచన' }] },
}
const STRUCTURE: ComplaintStructure = {
  visit_id: 'OPD-F26MOCK', parts: ['chest pain since morning', 'sweating', 'no breathlessness'],
  symptoms: [
    { phrase: 'chest pain since morning', span: [0, 24], flag: 'RF_CHEST_PAIN_CARDIAC', negated: false },
    { phrase: 'sweating', span: [29, 37], flag: null, negated: false },
    { phrase: 'no breathlessness', span: [39, 56], flag: null, negated: true },
  ],
  duration: 'since morning', fever_days: null, severity_words: ['severe'], negated: ['breathlessness'],
  departments: [{ department: 'Emergency/Casualty', probability: 0.9 }, { department: 'General Medicine', probability: 0.083 }, { department: 'General Surgery', probability: 0.017 }],
  possible_flags: [{ code: 'RF_SEPSIS_SIGNS', phrase: 'bukhar' }],
}

function wrap(ui: ReactNode, path = '/reference') {
  const qc = new QueryClient({ defaultOptions: { queries: { retry: false } } })
  return render(<QueryClientProvider client={qc}><MemoryRouter initialEntries={[path]}>{ui}</MemoryRouter></QueryClientProvider>)
}

describe('F25 reference', () => {
  beforeEach(() => {
    useUi.setState({ lang: 'en' })
    server.get.mockImplementation((path: string) => Promise.resolve(path.endsWith('/structure') ? STRUCTURE : DATA[path]))
    Element.prototype.scrollIntoView = vi.fn()
  })
  afterEach(() => vi.resetAllMocks())

  it('anchors primer steps and flags, scrolls to the hash, and searches', async () => {
    const user = userEvent.setup()
    wrap(<Reference />, '/reference#RF_SNAKEBITE')
    const step = await screen.findByRole('heading', { name: /Step B/ })
    expect(step).toHaveAttribute('id', '3B')
    expect(document.getElementById('RF_SNAKEBITE')).toHaveClass('bg-l1/10')
    expect(Element.prototype.scrollIntoView).toHaveBeenCalled()
    await user.type(screen.getByRole('searchbox'), 'dengue')
    expect(screen.queryByText('RF_SNAKEBITE')).toBeNull()
    expect(screen.getByText('RF_DENGUE_WARNING')).toBeInTheDocument()
  })

  it('shows the glossary in the screen language, marked for proofreading', async () => {
    useUi.setState({ lang: 'hi' })
    wrap(<Reference />)
    expect(await screen.findByText('गंभीर संकेत')).toBeInTheDocument()
    expect(screen.getByText(/मूल वक्ता द्वारा जाँच/)).toBeInTheDocument()
  })

  it('links primer refs to their section', () => {
    expect(primerAnchor('Primer 3B (NEWS2)')).toBe('3B')
    expect(primerAnchor('Primer 3B / 4')).toBe('3B')
    expect(primerAnchor('Primer 4')).toBe('4')
    expect(primerAnchor('NEWS2')).toBeNull()
    wrap(<PrimerRef primerRef="Primer 3C" />)
    expect(screen.getByRole('link', { name: 'Primer 3C' })).toHaveAttribute('href', '/reference#3C')
  })
})

describe('F26 structured complaint', () => {
  beforeEach(() => {
    useUi.setState({ lang: 'en' })
    server.get.mockImplementation(() => Promise.resolve(STRUCTURE))
  })
  afterEach(() => vi.resetAllMocks())

  it('shows chips, negation, duration, other departments and possible flags', async () => {
    wrap(<ResultStructure result={{ visit_id: 'OPD-F26MOCK', department: 'Emergency/Casualty' } as TriageResult} />)
    const box = await screen.findByRole('region', { name: 'Complaint as read' })
    expect(within(box).getByText('chest pain since morning')).toHaveAttribute('data-flag', 'RF_CHEST_PAIN_CARDIAC')
    expect(within(box).getByText('no breathlessness')).toHaveClass('line-through')
    expect(box).toHaveTextContent('Duration: since morning · Severity words: severe')
    expect(box).toHaveTextContent('Other possible departments: General Medicine 8% · General Surgery 2%')
    expect(box).not.toHaveTextContent('Emergency/Casualty 90%') // the chosen department is not an "other"
    expect(within(box).getByRole('link', { name: 'RF_SEPSIS_SIGNS' })).toHaveAttribute('href', '/reference#RF_SEPSIS_SIGNS')
    expect(box).toHaveTextContent('Possible, not confirmed:')
  })
})
