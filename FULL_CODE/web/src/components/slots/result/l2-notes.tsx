/** F33 (L2): the visit's note thread on the console result card, live via the feed. */
import type { TriageResult } from '@/api/types'
import { VisitNotes } from '@/pages/tasks/VisitNotes'

export const order = 60

export default function L2Notes({ result }: { result: TriageResult }) {
  return <VisitNotes visitId={result.visit_id} />
}
