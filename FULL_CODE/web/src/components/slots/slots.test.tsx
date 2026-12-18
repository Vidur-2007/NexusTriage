import { render, screen } from '@testing-library/react'
import { collectSlots, type SlotModule } from './collect'
import { SlotList } from './slots'

type Props = { name: string }

// A fake `import.meta.glob(..., { eager: true })` result, as the hosts get it from Vite.
const modules: Record<string, SlotModule<Props>> = {
  './result/l2-wait.tsx': { order: 20, default: ({ name }) => <p>wait for {name}</p> },
  './result/l1-alert.tsx': { order: 10, default: ({ name }) => <p>alert for {name}</p> },
  './result/l3-zzz.tsx': { default: () => <p>no order</p> },
  './result/l1-broken.tsx': {
    order: 15,
    default: () => {
      throw new Error('feature bug')
    },
  },
  './result/helpers.tsx': {},
}

describe('slot hosts', () => {
  it('collects every file with a default export, sorted by order then name', () => {
    expect(collectSlots(modules).map((s) => [s.id, s.order])).toEqual([
      ['l1-alert', 10],
      ['l1-broken', 15],
      ['l2-wait', 20],
      ['l3-zzz', 100],
    ])
  })

  it('renders each slot with the props, and a throwing slot does not break the others', () => {
    const error = vi.spyOn(console, 'error').mockImplementation(() => {})
    render(<SlotList slots={collectSlots(modules)} props={{ name: 'OPD-1' }} />)
    expect(screen.getAllByRole('paragraph').map((p) => p.textContent)).toEqual(['alert for OPD-1', 'wait for OPD-1', 'no order'])
    expect(error).toHaveBeenCalled()
    error.mockRestore()
  })
})
