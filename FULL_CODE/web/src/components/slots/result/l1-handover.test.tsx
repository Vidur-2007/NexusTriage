import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { render, screen } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import type { Handover } from '@/api/features/l1-handover'
import type { TriageResult } from '@/api/types'
import { useUi } from '@/store/ui'
import ResultHandover from './l1-handover'

const server = vi.hoisted(() => ({ get: vi.fn() }))
vi.mock('@/api/client', () => ({ get: server.get, post: vi.fn(), USE_MOCKS: false, ApiError: class extends Error {} }))

const LINES = ['66 F, brought by family, waiting 12 min', 'C/O: "pet mein gas, thanda pasina" (Hinglish)', 'Red flags: RF_CHEST_PAIN_CARDIAC (phrase "thanda pasina")']
const HANDOVER: Handover = { visit_id: 'OPD-4SS70U83', lines: LINES, text: LINES.join('\n'), generated_at: '2026-08-25T10:42:00' }

function renderSlot() {
  const qc = new QueryClient({ defaultOptions: { queries: { retry: false } } })
  return render(
    <QueryClientProvider client={qc}>
      <ResultHandover result={{ visit_id: 'OPD-4SS70U83' } as TriageResult} />
    </QueryClientProvider>,
  )
}

describe('handover block', () => {
  beforeEach(() => useUi.setState({ lang: 'en' }))
  afterEach(() => vi.resetAllMocks())

  it('is collapsed, opens to the lines and copies the text', async () => {
    const user = userEvent.setup()
    const writeText = vi.spyOn(navigator.clipboard, 'writeText').mockResolvedValue()
    server.get.mockResolvedValue(HANDOVER)
    renderSlot()
    const toggle = await screen.findByRole('button', { name: /Handover/ })
    expect(toggle).toHaveAttribute('aria-expanded', 'false')
    expect(screen.queryByText(LINES[1]!)).toBeNull()
    await user.click(toggle)
    expect(screen.getByText(LINES[1]!)).toBeInTheDocument()
    await user.click(screen.getByRole('button', { name: 'Copy' }))
    expect(writeText).toHaveBeenCalledWith(HANDOVER.text)
    expect(await screen.findByRole('button', { name: 'Copied' })).toBeInTheDocument()
    expect(server.get).toHaveBeenCalledWith('/queue/OPD-4SS70U83/handover')
  })

  it('shows nothing for a visit that was not queued', async () => {
    server.get.mockRejectedValue(new Error('404'))
    const { container } = renderSlot()
    await new Promise((r) => setTimeout(r, 20))
    expect(container).toBeEmptyDOMElement()
  })
})
