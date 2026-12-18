import { render, screen, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { MemoryRouter } from 'react-router'
import type { LiveLoad } from '@/api/features/l3-overload'
import { mockLive } from '@/mocks/features/l3-overload'
import { useUi } from '@/store/ui'
import OverloadBanner, { order } from './l3-overload'

const live = vi.hoisted(() => ({ data: undefined as LiveLoad | undefined }))

vi.mock('@/api/features/l3-overload', async (importOriginal) => ({
  ...(await importOriginal<typeof import('@/api/features/l3-overload')>()),
  useOpsLive: () => ({ data: live.data, isError: false }),
}))

const show = () => render(<MemoryRouter><OverloadBanner /></MemoryRouter>)

describe('overload banner', () => {
  afterEach(() => useUi.getState().setLang('en'))

  it('says nothing while every department is ok', () => {
    live.data = mockLive({ 'General Medicine': 30 })
    show()
    expect(screen.queryByRole('status')).not.toBeInTheDocument()
    expect(order).toBeTypeOf('number')
  })

  it('names the overloaded department first, marks capacity simulated and suggests without acting', () => {
    live.data = mockLive()
    show()
    const banner = screen.getByRole('status', { name: 'Department load alerts' })
    const lines = within(banner).getAllByText(/in the last hour/)
    expect(lines[0]).toHaveTextContent('General Medicine overloaded: 91 in the last hour (capacity 85, simulated)')
    expect(lines[1]).toHaveTextContent('Paediatrics busy: 17 in the last hour (capacity 20, simulated)')
    expect(within(banner).getAllByText('simulated')[0]).toHaveAttribute('data-simulated')
    expect(within(banner).getByText(/opening another General Medicine desk/)).toBeInTheDocument()
    expect(within(banner).getByText(/nothing happens automatically/)).toBeInTheDocument()
    expect(within(banner).queryByRole('link')).not.toBeInTheDocument()
  })

  it('uses the casualty suggestion and links to /ops when more departments are on alert', () => {
    live.data = mockLive({ 'Emergency/Casualty': 20, 'General Medicine': 70, Cardiology: 4 })
    show()
    const banner = screen.getByRole('status')
    expect(within(banner).getByText('Consider calling the on-call doctor to casualty.')).toBeInTheDocument()
    expect(within(banner).getByRole('link', { name: '+1 more on the operations page' })).toHaveAttribute('href', '/ops')
  })

  it('hides until the set of alerts changes', async () => {
    live.data = mockLive()
    const { rerender } = show()
    await userEvent.click(screen.getByRole('button', { name: 'Hide until something changes' }))
    expect(screen.queryByRole('status')).not.toBeInTheDocument()
    live.data = mockLive({ 'General Medicine': 91, Paediatrics: 25 })
    rerender(<MemoryRouter><OverloadBanner /></MemoryRouter>)
    expect(screen.getByRole('status')).toHaveTextContent('Paediatrics overloaded')
  })

  it('speaks Hindi, department names included', () => {
    useUi.getState().setLang('hi')
    live.data = mockLive()
    show()
    expect(screen.getByRole('status')).toHaveTextContent('सामान्य चिकित्सा में अत्यधिक भीड़: पिछले एक घंटे में 91 (क्षमता 85, सिम्युलेटेड)')
  })
})
