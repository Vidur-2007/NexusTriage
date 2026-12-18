import { render, screen } from '@testing-library/react'
import { OfflineBanner } from './OfflineBanner'

const health = { isError: false, isSuccess: true }
vi.mock('@/api/hooks', () => ({ useHealth: () => health }))

function setOnline(value: boolean) {
  Object.defineProperty(window.navigator, 'onLine', { configurable: true, get: () => value })
}

describe('OfflineBanner', () => {
  afterEach(() => {
    setOnline(true)
    Object.assign(health, { isError: false, isSuccess: true })
  })

  it('stays hidden while the API answers, even with the network adapter off (API on localhost)', () => {
    setOnline(false)
    render(<OfflineBanner />)
    expect(screen.queryByRole('status')).toBeNull()
  })

  it('appears when the API cannot be reached', () => {
    Object.assign(health, { isError: true, isSuccess: false })
    render(<OfflineBanner />)
    expect(screen.getByRole('status')).toHaveTextContent('triage server')
  })

  it('appears offline before the API has answered', () => {
    setOnline(false)
    Object.assign(health, { isError: false, isSuccess: false })
    render(<OfflineBanner />)
    expect(screen.getByRole('status')).toBeInTheDocument()
  })
})
