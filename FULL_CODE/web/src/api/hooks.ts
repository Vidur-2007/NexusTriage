/** One react-query hook per endpoint (master spec Section 8). */
import { keepPreviousData, useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { useUi } from '@/store/ui'
import { get, post } from './client'
import type {
  ActionRequest,
  AuditResponse,
  BatchResponse,
  ConfigResponse,
  DemoCase,
  FormScan,
  HealthResponse,
  LlmStatus,
  MetricsResponse,
  ModelManifest,
  QueueItem,
  ReplayRequest,
  ReplayStatus,
  RuleInfo,
  RulesTestRequest,
  RulesTestResponse,
  ScanStatus,
  SimulationResponse,
  TriageRequest,
  TranslateResponse,
  TriageResult,
  WhatIfRequest,
} from './types'

export const keys = {
  health: ['health'] as const,
  llm: ['llm-status'] as const,
  scanStatus: ['scan-status'] as const,
  rules: ['rules'] as const,
  metrics: ['metrics'] as const,
  models: ['models'] as const,
  modelCard: ['model-card'] as const,
  demo: ['demo-cases'] as const,
  queue: ['queue'] as const,
  replay: ['replay'] as const,
  simulation: (date: string) => ['simulation', date] as const,
  audit: (limit: number) => ['audit', limit] as const,
  config: ['config'] as const,
}

/** Polled every 15 s so the offline banner appears (and clears) on its own. */
export const useHealth = () =>
  useQuery({ queryKey: keys.health, queryFn: () => get<HealthResponse>('/health'), staleTime: 15_000, refetchInterval: 15_000 })
export const useRules = () => useQuery({ queryKey: keys.rules, queryFn: () => get<RuleInfo[]>('/rules'), staleTime: Infinity })
export const useMetrics = () => useQuery({ queryKey: keys.metrics, queryFn: () => get<MetricsResponse>('/metrics'), staleTime: 60_000 })
export const useModels = () => useQuery({ queryKey: keys.models, queryFn: () => get<ModelManifest>('/models'), staleTime: Infinity })
export const useModelCard = () => useQuery({ queryKey: keys.modelCard, queryFn: () => get<string>('/model-card'), staleTime: Infinity })
export const useDemoCases = () => useQuery({ queryKey: keys.demo, queryFn: () => get<DemoCase[]>('/demo-cases'), staleTime: Infinity, retry: 1 })
export const useConfig = () => useQuery({ queryKey: keys.config, queryFn: () => get<ConfigResponse>('/config'), staleTime: 60_000 })
export const useQueue = () => useQuery({ queryKey: keys.queue, queryFn: () => get<QueueItem[]>('/queue') })
export const useAudit = (limit = 100) =>
  useQuery({ queryKey: keys.audit(limit), queryFn: () => get<AuditResponse>(`/audit?limit=${limit}`) })
export const useSimulation = (date: string) =>
  useQuery({
    queryKey: keys.simulation(date),
    queryFn: () => get<SimulationResponse>(`/simulation?date=${date}`),
    staleTime: Infinity,
    placeholderData: keepPreviousData,
  })
/** Polls once a second only while a replay is running. */
export const useReplayStatus = () =>
  useQuery({
    queryKey: keys.replay,
    queryFn: () => get<ReplayStatus>('/queue/replay'),
    refetchInterval: (q) => (q.state.data?.status === 'running' ? 1000 : false),
  })

export const useLlmStatus = () =>
  useQuery({ queryKey: keys.llm, queryFn: () => get<LlmStatus>('/llm/status'), staleTime: 60_000, retry: false })
export const useTranslateReasons = () =>
  useMutation({ mutationFn: (req: { reasons: string[]; lang: 'hi' | 'te' }) => post<TranslateResponse>('/llm/translate', req) })
export const useTranscribe = () =>
  useMutation({
    mutationFn: (audio: Blob) => {
      const form = new FormData()
      form.append('file', audio, 'complaint.webm')
      return post<{ text: string }>('/llm/transcribe', form)
    },
  })
/** Which readers a paper-form scan will use (offline always; Gemini when the LLM layer is on). */
export const useScanStatus = () =>
  useQuery({ queryKey: keys.scanStatus, queryFn: () => get<ScanStatus>('/intake-form/status'), staleTime: 60_000, retry: false })
/** A photo of a filled paper form → a draft for the nurse to check (never triages). */
export const useScanForm = () =>
  useMutation({
    mutationFn: (photo: Blob) => {
      const form = new FormData()
      form.append('file', photo, 'form.jpg')
      // The draft's ticked phrases come back in the screen's language where triage reads them the same.
      form.append('lang', useUi.getState().lang)
      return post<FormScan>('/intake-form/scan', form)
    },
  })
export const useTriage = () => useMutation({ mutationFn: (rec: TriageRequest) => post<TriageResult>('/triage', rec) })
export const useWhatIf = () => useMutation({ mutationFn: (req: WhatIfRequest) => post<TriageResult>('/whatif', req) })
export const useRulesTest = () =>
  useMutation({ mutationFn: (req: RulesTestRequest) => post<RulesTestResponse>('/rules/test', req) })

export function useQueueAction() {
  const qc = useQueryClient()
  return useMutation({
    mutationFn: ({ visitId, body }: { visitId: string; body: ActionRequest }) =>
      post<QueueItem>(`/queue/${encodeURIComponent(visitId)}/action`, body),
    onSuccess: () => {
      void qc.invalidateQueries({ queryKey: keys.queue })
      void qc.invalidateQueries({ queryKey: ['audit'] })
    },
  })
}

export function useStartReplay() {
  const qc = useQueryClient()
  return useMutation({
    mutationFn: (req: ReplayRequest) => post<ReplayStatus>('/queue/replay', req),
    onSuccess: () => void qc.invalidateQueries({ queryKey: keys.replay }),
  })
}

export function useBatchUpload() {
  return useMutation({
    mutationFn: (file: File) => {
      const form = new FormData()
      form.append('file', file)
      return post<BatchResponse>('/triage/batch', form)
    },
  })
}
