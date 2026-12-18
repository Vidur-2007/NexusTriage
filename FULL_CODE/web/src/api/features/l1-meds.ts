/**
 * F44 FHIR export, F46 allergy and medicine checks, F48 prescription photo (backend api/interop.py and
 * api/quality.py). Owner: L1 (01-LAPTOP-1-SPEC.md F44, F46, F48).
 */
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { get, request } from '@/api/client'

export interface Medicine { text: string; classes: string[] }
export interface MedsHighlight { kind: 'allergy_class' | 'duplicate_class'; class_id: string; class_label: string; items: string[]; message: string }
export interface MedsCheck { allergies: string; medicines: Medicine[]; highlights: MedsHighlight[] }
export interface PrescriptionDraft { lines: { line: string; confidence: number }[]; current_medications: string; unreadable: boolean }

export const medsKeys = { one: (visitId: string) => ['meds', visitId] as const }

export const useMeds = (visitId: string) => useQuery({ queryKey: medsKeys.one(visitId), queryFn: () => get<MedsCheck>(`/quality/${encodeURIComponent(visitId)}/meds`) })

export function useSaveAllergies() {
  const qc = useQueryClient()
  return useMutation({
    mutationFn: ({ visitId, allergies, role }: { visitId: string; allergies: string; role: string }) =>
      request<MedsCheck>(`/visits/${encodeURIComponent(visitId)}/allergies`, { method: 'PUT', body: JSON.stringify({ allergies, role }) }),
    onSuccess: (data, v) => qc.setQueryData(medsKeys.one(v.visitId), data),
  })
}

/** F48: a prescription photo → a draft of current_medications (503 when the LLM vision layer is off). */
export function useReadPrescription() {
  return useMutation({
    mutationFn: (image: Blob) => {
      const body = new FormData()
      body.append('file', image, 'prescription.jpg')
      return request<PrescriptionDraft>('/quality/prescription', { method: 'POST', body })
    },
  })
}

/** F44: download the visit's FHIR R4 Bundle as a file (audited as fhir_export). */
export async function downloadFhir(visitId: string, role: string): Promise<void> {
  // Served as application/fhir+json, which the API client returns as text.
  const raw = await get<unknown>(`/visits/${encodeURIComponent(visitId)}/fhir?role=${encodeURIComponent(role)}`)
  const bundle: unknown = typeof raw === 'string' ? JSON.parse(raw) : raw
  const url = URL.createObjectURL(new Blob([JSON.stringify(bundle, null, 2)], { type: 'application/fhir+json' }))
  const a = document.createElement('a')
  a.href = url
  a.download = `${visitId}-fhir.json`
  a.click()
  setTimeout(() => URL.revokeObjectURL(url), 1000)
}
