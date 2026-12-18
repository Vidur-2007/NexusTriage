import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { render, screen, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { mockBoard, mockDataQuality, mockIncidents } from '@/mocks/features/l3-safetyboard'
import { useUi } from '@/store/ui'
import { DataQualityTab } from './monitor/DataQualityTab'
import { Component as SafetyBoard } from './SafetyBoard'

const state = vi.hoisted(() => ({ filled: true, posts: [] as { path: string; body: unknown }[] }))
vi.mock('@/api/feed', () => ({ useFeed: () => undefined }))
vi.mock('@/api/client', async (importOriginal) => ({
  ...(await importOriginal<typeof import('@/api/client')>()),
  get: async (path: string) => (path.startsWith('/safetyboard') ? mockBoard(state.filled) : path === '/incidents' ? mockIncidents() : mockDataQuality()),
  post: async (path: string, body: unknown) => {
    state.posts.push({ path, body })
    return { id: 1 }
  },
}))

class NoopObserver {
  observe() {}
  unobserve() {}
  disconnect() {}
}

const wrap = (ui: React.ReactNode) => render(<QueryClientProvider client={new QueryClient({ defaultOptions: { queries: { retry: false } } })}>{ui}</QueryClientProvider>)

describe('Safety board', () => {
  beforeEach(() => {
    state.posts.length = 0
    vi.stubGlobal('ResizeObserver', NoopObserver)
  })
  afterEach(() => {
    vi.unstubAllGlobals()
    state.filled = true
    useUi.getState().setLang('en')
  })

  it('shows filled sections with translated metrics and tags demo-acknowledged alerts', async () => {
    wrap(<SafetyBoard />)
    const alerts = await screen.findByRole('region', { name: 'Emergency alerts' })
    expect(within(alerts).getByText('Median to acknowledge')).toBeInTheDocument()
    expect(within(alerts).getByText('2 min')).toBeInTheDocument()
    expect(alerts.querySelector('[data-simulated]')).not.toBeNull()
    expect(within(screen.getByRole('region', { name: 'Time to first assessment, Level 1–2' })).getByText('50%')).toBeInTheDocument()
    expect(within(screen.getByRole('region', { name: 'Re-check compliance' })).getByText(/No data yet/)).toBeInTheDocument()
  })

  it('says "no data yet" for every empty source instead of zeros', async () => {
    state.filled = false
    wrap(<SafetyBoard />)
    await screen.findByRole('region', { name: 'Emergency alerts' })
    expect(screen.getAllByText(/No data yet/)).toHaveLength(5)
    expect(screen.queryByText('0')).toBeNull()
  })

  it('reports an anonymous incident', async () => {
    wrap(<SafetyBoard />)
    await screen.findByRole('region', { name: 'Incidents and near misses' })
    await userEvent.type(await screen.findByRole('textbox', { name: 'What happened' }), 'Token 14 called twice, patient missed')
    await userEvent.click(screen.getByRole('checkbox', { name: 'Report anonymously' }))
    await userEvent.click(screen.getByRole('button', { name: 'Report' }))
    expect(state.posts[0]).toMatchObject({ path: '/incidents', body: { type: 'near_miss', anonymous: true, description: 'Token 14 called twice, patient missed' } })
  })

  it('data quality tab shows real-style raw → used examples in Hindi', async () => {
    useUi.getState().setLang('hi')
    wrap(<DataQualityTab />)
    expect(await screen.findByText('°F तापमान को °C में पढ़ा')).toBeInTheDocument()
    expect(screen.getByText('102 read as °F → 38.9 °C')).toBeInTheDocument()
    expect(screen.getByText('उपयोग नहीं')).toBeInTheDocument()
  })
})
