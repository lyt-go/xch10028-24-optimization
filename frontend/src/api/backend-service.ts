import { fetchJson, request } from './client'
import { moduleMeta } from '@/data/modules'
import type { ActionResult, EntryRow, OverviewResult, PageResult } from '@/data/types'

export { moduleMeta }

export async function listEntries(
  key: string,
  filters: Record<string, string> = {},
): Promise<PageResult> {
  const query = new URLSearchParams(filters)
  query.set('size', '200')
  const items: EntryRow[] = []
  for (let page = 1; ; page++) {
    query.set('page', String(page))
    const response = await request(`/api/${key}?${query}`)
    if (!response.ok) throw new Error('业务数据读取失败')
    const result: PageResult = await response.json()
    items.push(...result.items)
    if (!result.items.length || items.length >= result.total) {
      return { ...result, items, total: items.length }
    }
  }
}

export async function createEntry(
  key: string,
  values: Record<string, string>,
): Promise<ActionResult> {
  const response = await request(`/api/${key}`, {
    method: 'POST',
    body: JSON.stringify({ values }),
  })
  return await response.json()
}

export async function runAction(
  key: string,
  id: number,
  action: string,
): Promise<ActionResult> {
  const response = await request(`/api/${key}/${id}/actions`, {
    method: 'POST',
    body: JSON.stringify({ action }),
  })
  return await response.json()
}

export async function downloadEntries(
  key: string,
  filters: Record<string, string> = {},
): Promise<void> {
  const query = new URLSearchParams(filters).toString()
  const response = await request(`/api/${key}/export?${query}`)
  if (!response.ok) throw new Error('业务数据导出失败')
  const url = URL.createObjectURL(await response.blob())
  const anchor = document.createElement('a')
  anchor.href = url
  anchor.download = `${key}.csv`
  document.body.appendChild(anchor)
  anchor.click()
  document.body.removeChild(anchor)
  URL.revokeObjectURL(url)
}

export async function loadOverview(): Promise<OverviewResult> {
  const response = await request('/api/overview')
  if (!response.ok) throw new Error('运营概览读取失败')
  return await response.json()
}

// ---- cross-module APIs ----
export function fetchTrenchGrid(siteCode = '') {
  return fetchJson<{ ok: boolean; grid: any[]; count: number }>(
    `/api/trench-grid?site_code=${encodeURIComponent(siteCode)}`,
  )
}

export function fetchStratumProfile(trenchCode = '') {
  return fetchJson<{ ok: boolean; profile: any[]; count: number }>(
    `/api/stratum-profile?trench_code=${encodeURIComponent(trenchCode)}`,
  )
}

export function fetchRestorationProgress() {
  return fetchJson<{ ok: boolean; total: number; completed: number; in_progress: number; pending: number; redo: number; completion_rate: number; env_issues: number; items: any[] }>(
    '/api/restoration-progress',
  )
}

// ---- 剖面高程确认单 ----
export type SheetActionResult = ActionResult & { entry?: Record<string, any> | null }

function sheetPost(path: string, values: Record<string, any> = {}): Promise<SheetActionResult> {
  return request(path, { method: 'POST', body: JSON.stringify({ values }) }).then((r) => r.json())
}

export function openElevationSheet(values: Record<string, any>) {
  return sheetPost('/api/elevation-sheets', values)
}

export function fetchElevationSheet(sheetId: number) {
  return fetchJson<{ ok: boolean; sheet: Record<string, any> }>(`/api/elevation-sheets/${sheetId}`)
}

export function signElevationPoint(sheetId: number, values: Record<string, any>) {
  return sheetPost(`/api/elevation-sheets/${sheetId}/points`, values)
}

export function addElevationSegment(sheetId: number, values: Record<string, any>) {
  return sheetPost(`/api/elevation-sheets/${sheetId}/segments`, values)
}

export function verifyElevationSegment(sheetId: number, values: Record<string, any>) {
  return sheetPost(`/api/elevation-sheets/${sheetId}/segments/verify`, values)
}

export function submitElevationCorrection(sheetId: number, values: Record<string, any>) {
  return sheetPost(`/api/elevation-sheets/${sheetId}/corrections`, values)
}

export function reopenElevationSheet(sheetId: number) {
  return sheetPost(`/api/elevation-sheets/${sheetId}/reopen`)
}

export function fetchElevationRecompute(sheetId: number) {
  return fetchJson<Record<string, any>>(`/api/elevation-sheets/${sheetId}/recompute`)
}

export function fetchElevationAcceptance(sheetId: number) {
  return fetchJson<Record<string, any>>(`/api/elevation-sheets/${sheetId}/acceptance`)
}

export function acceptElevationSheet(sheetId: number) {
  return sheetPost(`/api/elevation-sheets/${sheetId}/accept`)
}

export function fetchResurveyTasks() {
  return fetchJson<{ ok: boolean; count: number; tasks: Record<string, any>[] }>(
    '/api/elevation-sheets/tasks/resurvey',
  )
}
