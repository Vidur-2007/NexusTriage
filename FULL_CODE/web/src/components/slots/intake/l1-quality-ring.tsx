/**
 * F10: rings form fields amber when the quality chip on the result card asks (renders nothing). Uses the
 * scaffold's `load(values, { check })`, the same as the paper-form scan; editing a field clears its ring.
 * Owner: L1.
 */
import { useEffect } from 'react'
import { CHECK_FIELDS_EVENT } from '@/api/features/l1-quality'
import type { IntakeSlotProps } from '@/components/slots/IntakeSlots'
import { toFormValues } from '@/pages/console/schema'

export const order = 90

export default function QualityRing({ getValues, load }: IntakeSlotProps) {
  useEffect(() => {
    const onCheck = (e: Event) => {
      const fields = (e as CustomEvent<string[]>).detail
      const values = getValues()
      if (values && fields.length) load(toFormValues(values), { check: fields })
    }
    window.addEventListener(CHECK_FIELDS_EVENT, onCheck)
    return () => window.removeEventListener(CHECK_FIELDS_EVENT, onCheck)
  }, [getValues, load])
  return null
}
