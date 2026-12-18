import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { render, screen } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { ApiError } from '@/api/client'
import { mockAnswer } from '@/mocks/features/l3-analytics'
import { useUi } from '@/store/ui'
import { AskPanel } from './AskPanel'

const sent = vi.hoisted(() => ({ questions: [] as string[] }))
vi.mock('@/api/client', async (importOriginal) => ({
  ...(await importOriginal<typeof import('@/api/client')>()),
  post: async (_path: string, body: { question: string }) => {
    sent.questions.push(body.question)
    const a = mockAnswer(body.question)
    if (!a) throw new (await import('@/api/client')).ApiError(422, 'could not map')
    return a
  },
}))

class NoopObserver {
  observe() {}
  unobserve() {}
  disconnect() {}
}

const renderPanel = () =>
  render(
    <QueryClientProvider client={new QueryClient({ defaultOptions: { mutations: { retry: false } } })}>
      <AskPanel />
    </QueryClientProvider>,
  )

describe('Ask the data', () => {
  beforeEach(() => {
    sent.questions.length = 0
    vi.stubGlobal('ResizeObserver', NoopObserver)
  })
  afterEach(() => {
    vi.unstubAllGlobals()
    useUi.getState().setLang('en')
  })

  it('says how it read the question, where the numbers come from, and shows the table', async () => {
    renderPanel()
    await userEvent.type(screen.getByRole('textbox'), 'Which departments were busiest on 25 Aug?')
    await userEvent.click(screen.getByRole('button', { name: /Ask/ }))
    expect(await screen.findByText('On 25 Aug, General Medicine had the most patients (346, 43%).')).toBeInTheDocument()
    expect(screen.getByText('I read this as: department load on 25 Aug.')).toBeInTheDocument()
    expect(screen.getByText('matched by keywords')).toBeInTheDocument()
    expect(document.querySelector('[data-source="pipeline"]')).not.toBeNull()
    expect(screen.getByRole('columnheader', { name: 'Department' })).toBeInTheDocument()
    expect(screen.getByRole('cell', { name: 'Paediatrics' })).toBeInTheDocument()
    expect(document.querySelector('[data-simulated]')).toBeNull()
  })

  it('tags a simulated answer', async () => {
    renderPanel()
    await userEvent.click(screen.getByRole('button', { name: 'Emergency wait under FCFS, 25 Aug' }))
    expect(await screen.findByText(/37.8 min under first come, first served/)).toBeInTheDocument()
    expect(document.querySelector('[data-simulated]')).not.toBeNull()
    expect(document.querySelector('[data-source="simulation"]')).not.toBeNull()
  })

  it('sends examples in English but shows them and the answer in Hindi', async () => {
    useUi.getState().setLang('hi')
    renderPanel()
    await userEvent.click(screen.getByRole('button', { name: '10 अगस्त का सबसे व्यस्त घंटा' }))
    expect(sent.questions).toEqual(['What was the busiest hour on 10 Aug?'])
    expect(await screen.findByText('10 Aug का सबसे व्यस्त घंटा 10:00 था, 278 आगमन।')).toBeInTheDocument()
    expect(screen.getByRole('textbox')).toHaveValue('10 अगस्त का सबसे व्यस्त घंटा')
    // Pressing Ask again with the translated chip text still sends the English question.
    await userEvent.click(screen.getByRole('button', { name: /पूछें/ }))
    expect(sent.questions[1]).toBe('What was the busiest hour on 10 Aug?')
  })

  it('explains when a question cannot be mapped', async () => {
    renderPanel()
    await userEvent.type(screen.getByRole('textbox'), 'tell me a joke')
    await userEvent.click(screen.getByRole('button', { name: /Ask/ }))
    expect(await screen.findByRole('alert')).toHaveTextContent('I could not match that')
    expect(ApiError).toBeDefined()
  })
})
