/** F25 reference panel and F26 structured complaint (backend nexus/api/reference.py, quality.py). Owner: L1. */
import { useQuery } from '@tanstack/react-query'
import { get } from '@/api/client'

export interface PrimerSection {
  number: string
  title: string
  markdown: string
  /** "Step A…D" of section 3 as anchors 3A…3D. */
  subsections: { anchor: string; title: string }[]
}
export interface RedFlagDef {
  code: string
  definition: string
}
export interface DepartmentDef {
  department: string
  typical_complaints: string
}
export interface GlossaryEntry {
  term: string
  en: string
  hi: string
  te: string
}
export interface Glossary {
  needs_proofreading: string[]
  entries: GlossaryEntry[]
}

export interface ComplaintStructure {
  visit_id: string
  parts: string[]
  symptoms: { phrase: string; span: [number, number]; flag: string | null; negated: boolean }[]
  duration: string | null
  fever_days: number | null
  severity_words: string[]
  negated: string[]
  departments: { department: string; probability: number }[]
  /** Weak hits, never raised as red flags: ask the patient. */
  possible_flags: { code: string; phrase: string }[]
}

const STATIC = { staleTime: Infinity, retry: false } as const

export const usePrimer = () => useQuery({ queryKey: ['reference', 'primer'], queryFn: () => get<PrimerSection[]>('/reference/primer'), ...STATIC })
export const useRedFlagDefs = () => useQuery({ queryKey: ['reference', 'red-flags'], queryFn: () => get<RedFlagDef[]>('/reference/red-flags'), ...STATIC })
export const useDepartmentDefs = () => useQuery({ queryKey: ['reference', 'departments'], queryFn: () => get<DepartmentDef[]>('/reference/departments'), ...STATIC })
export const useGlossary = () => useQuery({ queryKey: ['reference', 'glossary'], queryFn: () => get<Glossary>('/reference/glossary'), ...STATIC })

export function useStructure(visitId: string | undefined) {
  return useQuery({
    queryKey: ['structure', visitId ?? ''],
    queryFn: () => get<ComplaintStructure>(`/quality/${encodeURIComponent(visitId ?? '')}/structure`),
    enabled: Boolean(visitId),
    retry: false,
  })
}

/** "Primer 3B (NEWS2)" → "3B"; "Primer 4" → "4"; null when there is no section number. */
export function primerAnchor(ref: string): string | null {
  return /Primer\s+(\d+[A-Z]?)/i.exec(ref)?.[1]?.toUpperCase() ?? null
}

export const referenceHref = (anchor: string) => `/reference#${encodeURIComponent(anchor)}`
