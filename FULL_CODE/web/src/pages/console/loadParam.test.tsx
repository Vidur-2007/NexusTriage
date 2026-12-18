import { renderHook, waitFor } from '@testing-library/react'
import type { ReactNode } from 'react'
import { createMemoryRouter, RouterProvider, useLocation } from 'react-router'
import type { IntakeRecord } from '@/api/types'
import { recheckValues, useLoadParam } from './loadParam'

const REC: IntakeRecord = {
  visit_id: 'OPD-LOAD0001', arrival_ts: '2026-08-25T09:14:00', age_years: 52, sex: 'F', arrival_mode: 'walk-in',
  bp_systolic: 150, bp_diastolic: 90, pulse_bpm: 104, temp_c: 38.4, spo2_pct: 93, chief_complaint: 'fever 4 days', known_conditions: null, current_medications: null,
}

const api = vi.hoisted(() => ({ get: vi.fn() }))
vi.mock('@/api/client', () => ({ get: api.get }))

function wrapperAt(url: string) {
  return ({ children }: { children: ReactNode }) => {
    const router = createMemoryRouter([{ path: '/console', element: children }], { initialEntries: [url] })
    return <RouterProvider router={router} />
  }
}

describe('console ?load=&recheck=1', () => {
  afterEach(() => api.get.mockReset())

  it('loads the stored form and then drops the query', async () => {
    api.get.mockResolvedValue(REC)
    const onLoad = vi.fn()
    const { result } = renderHook(
      () => {
        useLoadParam(onLoad, vi.fn())
        return useLocation().search
      },
      { wrapper: wrapperAt('/console?load=OPD-LOAD0001&recheck=1') },
    )
    await waitFor(() => expect(onLoad).toHaveBeenCalledWith(REC, true))
    expect(api.get).toHaveBeenCalledWith('/queue/OPD-LOAD0001/record')
    await waitFor(() => expect(result.current).toBe(''))
  })

  it('reports a visit with no stored form', async () => {
    api.get.mockRejectedValue(new Error('404'))
    const onError = vi.fn()
    renderHook(() => useLoadParam(vi.fn(), onError), { wrapper: wrapperAt('/console?load=OPD-NOPE0000') })
    await waitFor(() => expect(onError).toHaveBeenCalledWith('OPD-NOPE0000'))
  })

  it('does nothing without the parameter', () => {
    renderHook(() => useLoadParam(vi.fn(), vi.fn()), { wrapper: wrapperAt('/console') })
    expect(api.get).not.toHaveBeenCalled()
  })

  it('a re-check keeps the form and blanks every vital', () => {
    const v = recheckValues(REC)
    expect([v.bp_systolic, v.bp_diastolic, v.pulse_bpm, v.temp_c, v.spo2_pct]).toEqual(['', '', '', '', ''])
    expect([v.age_years, v.sex, v.chief_complaint]).toEqual(['52', 'F', 'fever 4 days'])
  })
})
