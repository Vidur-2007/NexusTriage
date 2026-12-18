/** F37 data quality of the pack (L3). */
import { useQuery } from '@tanstack/react-query'
import { get } from '@/api/client'

export interface FieldQuality { field: string; missing: number; implausible: number; recovered: number; n: number }
export interface DayQuality { date: string; visits: number; any_missing: number; implausible: number; recovered: number; bp_zero: number; junk: number }
export interface Example { visit_id: string; field: string; raw: string; used: string; note: string }
export interface FixKind { kind: string; count: number; examples: Example[] }
export interface DataQuality {
  visits: number
  fields: FieldQuality[]
  bp_zero: number
  bp_zero_share: number
  junk: number
  junk_share: number
  languages: Record<string, number>
  by_day: DayQuality[]
  fixes: FixKind[]
  source: string
}

export const useDataQuality = () => useQuery({ queryKey: ['dataquality'], queryFn: () => get<DataQuality>('/dataquality'), staleTime: Infinity })
