/** 领苗看板与领苗交接单的专用接口封装。 */
import { fetchJson, postJson } from './client'

export type Row = Record<string, any>

export type ActionResult = {
  ok: boolean
  message: string
  entry?: Row | null
  correction?: Row | null
}

export type BoardStats = Record<string, number>

export type BoardPayload = {
  generated_at: string
  stats: BoardStats
  supplier_groups: { 供应单位: string; 种源登记编号: string[]; 行数: number }[]
  seed_sources: Row[]
  plots: Row[]
  handovers: Row[]
  origin_corrections: Row[]
}

export type HandoverDetail = {
  handover: Row
  holder: Row
  source: Row
  plot: Row | null
  corrections: Row[]
  timeline: Row[]
  origin_check: Row
  planting_records: Row[]
  sowing: { 允许登记播种: boolean; 拦截原因: string | null; 已登记播种编号: string }
}

export function loadBoard(): Promise<BoardPayload> {
  return fetchJson<BoardPayload>('/api/seed-board')
}

export function claimSeed(values: Record<string, string | number>): Promise<ActionResult> {
  return postJson<ActionResult>('/api/seed-board/claims', values)
}

export function loadHandover(key: string): Promise<HandoverDetail> {
  return fetchJson<HandoverDetail>(`/api/seed-board/handovers/${encodeURIComponent(key)}`)
}

export function verifyHandover(key: string): Promise<HandoverDetail> {
  return fetchJson<HandoverDetail>(`/api/seed-board/verify/${encodeURIComponent(key)}`)
}

export function handoverAction(
  key: string,
  action: 'take-over' | 'sign' | 'void',
  values: Record<string, string> = {},
): Promise<ActionResult> {
  return postJson<ActionResult>(`/api/seed-board/handovers/${encodeURIComponent(key)}/${action}`, values)
}

export function submitOriginCorrection(
  sourceKey: string,
  values: Record<string, string>,
): Promise<ActionResult> {
  return postJson<ActionResult>(
    `/api/seed-board/sources/${encodeURIComponent(sourceKey)}/origin-correction`,
    values,
  )
}

export function loadOriginCorrections(sourceKey: string): Promise<{
  source: Row
  corrections: Row[]
  total: number
}> {
  return fetchJson(`/api/seed-board/sources/${encodeURIComponent(sourceKey)}/origin-corrections`)
}

export function registerSowing(values: Record<string, string>): Promise<ActionResult> {
  return postJson<ActionResult>('/api/seed-board/sowing', values)
}
