import { render, screen, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { MemoryRouter } from 'react-router'
import { mockDisagreement, mockMonitor } from '@/mocks/features/l3-monitor'
import { Component as Monitor } from './Monitor'

const uploaded = vi.hoisted(() => ({ files: [] as string[], done: false }))

vi.mock('@/api/features/l3-monitor', () => ({
  useMonitor: () => ({ data: mockMonitor(), isError: false }),
  useMonitorFile: () => ({
    data: uploaded.done ? mockMonitor(true) : undefined,
    isPending: false,
    isError: false,
    mutate: (f: File, o?: { onSuccess?: () => void }) => { uploaded.files.push(f.name); uploaded.done = true; o?.onSuccess?.() },
  }),
  useDisagreement: () => ({ data: mockDisagreement(), isError: false }),
}))
vi.mock('@/api/hooks', () => ({ useMetrics: () => ({ data: { score: { confusion_true_by_pred: { '2': { '2': 30, '4': 2 } } } }, isPending: false }) }))

const show = () => render(<MemoryRouter><Monitor /></MemoryRouter>)

describe('model monitor', () => {
  it('shows each input with a status chip, green on the live window', () => {
    show()
    expect(screen.getByRole('heading', { name: 'Model monitor' })).toBeInTheDocument()
    const lang = screen.getByRole('region', { name: 'Language mix' })
    expect(within(lang).getByText('ok')).toHaveAttribute('data-status', 'ok')
    expect(screen.getByText('Overall').querySelector('[data-status]')).toHaveAttribute('data-status', 'ok')
  })

  it('checks an uploaded file and names the biggest shift', async () => {
    const { rerender } = show()
    await userEvent.upload(screen.getByLabelText('Check a CSV file'), new File(['visit_id\n'], 'odd.csv', { type: 'text/csv' }))
    rerender(<MemoryRouter><Monitor /></MemoryRouter>)
    expect(uploaded.files).toEqual(['odd.csv'])
    const lang = screen.getByRole('region', { name: 'Language mix' })
    expect(within(lang).getByText('drift')).toBeInTheDocument()
    expect(within(lang).getByText('Language mix shifted: te-latn 40% vs 3% in holdout')).toBeInTheDocument()
  })

  it('shows staff vs AI next to the holdout matrix, real clicks only', async () => {
    show()
    await userEvent.click(screen.getByRole('tab', { name: 'Staff vs AI' }))
    const live = screen.getByRole('region', { name: 'Staff vs AI, live' })
    expect(within(live).getByText('75%')).toBeInTheDocument()
    expect(within(live).getByText('Real clicks only; nothing simulated.')).toBeInTheDocument()
    expect(within(live).getByRole('link', { name: 'OPD-MOCK0001' })).toHaveAttribute('href', '/emergencies?visit=OPD-MOCK0001')
    expect(screen.getByRole('region', { name: 'AI vs label, holdout' })).toBeInTheDocument()
  })
})
