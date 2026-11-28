import { request } from './client'
import { moduleMeta } from '@/data/modules'
import type {
  ActionResult,
  ConflictReceipt,
  EntryRow,
  EvaluationHistory,
  OverviewResult,
  PageResult,
  RectificationBoardItem,
  RectificationClaim,
} from '@/data/types'

export { moduleMeta }

export async function listEntries(
  key: string,
  filters: Record<string, string> = {},
): Promise<PageResult> {
  const query = new URLSearchParams(filters).toString()
  const response = await request(`/api/${key}?${query}`)
  if (!response.ok) throw new Error('业务数据读取失败')
  return await response.json()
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

// ── 评估整改复核工作流 ──────────────────────────────────────────

export async function loadRectificationBoard(): Promise<RectificationBoardItem[]> {
  const response = await request('/api/eval-workflow/rectifications')
  if (!response.ok) throw new Error('整改列表读取失败')
  const payload = await response.json()
  return payload.items as RectificationBoardItem[]
}

export async function claimRectification(
  inheritorId: number,
  evaluationId: number,
): Promise<{ ok: boolean; message: string; claim: RectificationClaim | null }> {
  const response = await request('/api/eval-workflow/rectifications/claim', {
    method: 'POST',
    body: JSON.stringify({ inheritor_id: inheritorId, evaluation_id: evaluationId }),
  })
  return await response.json()
}

export async function loadConflictReceipts(): Promise<ConflictReceipt[]> {
  const response = await request('/api/eval-workflow/conflicts')
  if (!response.ok) throw new Error('冲突处理回执读取失败')
  const payload = await response.json()
  return payload.items as ConflictReceipt[]
}

export async function submitReviewOpinion(
  receiptId: string,
  payload: { 复核人: string; 复核意见: string; 许可已生效: boolean },
): Promise<{ ok: boolean; message: string }> {
  const response = await request(`/api/eval-workflow/conflicts/${receiptId}/review`, {
    method: 'POST',
    body: JSON.stringify(payload),
  })
  return await response.json()
}

export async function correctConflictEvaluation(
  receiptId: string,
  values: Record<string, string>,
  更正人: string,
): Promise<{ ok: boolean; message: string }> {
  const response = await request(`/api/eval-workflow/conflicts/${receiptId}/correct`, {
    method: 'POST',
    body: JSON.stringify({ values, 更正人 }),
  })
  return await response.json()
}

export async function loadEvaluationHistory(evaluationId: number): Promise<EvaluationHistory> {
  const response = await request(`/api/eval-workflow/evaluations/${evaluationId}/history`)
  if (!response.ok) throw new Error('评估历史回查失败')
  return await response.json()
}
