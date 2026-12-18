/**
 * Slot hosts (docs/specs/features/00-OVERALL-SPEC.md Section 4.2): a feature adds a file to
 * `components/slots/<slot>/` (named `l1-…`, `l2-…`, `l3-…`) with `export default` a component and an
 * optional `export const order = <number>` (lower renders first, default 100). The host renders every file
 * in its folder, each inside an error boundary so a broken feature never takes down the page around it.
 */
import { Component, type ReactNode } from 'react'
import type { Slot } from './collect'

class SlotBoundary extends Component<{ id: string; children: ReactNode }, { failed: boolean }> {
  state = { failed: false }

  static getDerivedStateFromError() {
    return { failed: true }
  }

  componentDidCatch(error: unknown) {
    console.error(`slot ${this.props.id} failed`, error)
  }

  render() {
    return this.state.failed ? null : this.props.children
  }
}

/** Renders each slot with the same props. */
export function SlotList<P extends object>({ slots, props }: { slots: Slot<P>[]; props: P }) {
  return (
    <>
      {slots.map(({ id, Component: C }) => (
        <SlotBoundary key={id} id={id}>
          <C {...props} />
        </SlotBoundary>
      ))}
    </>
  )
}
