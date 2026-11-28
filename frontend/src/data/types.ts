/** 纯前端数据层的公共类型：与全栈版后端返回的结构保持一致，换回后端时页面不用改。 */

export type EntryRow = {
  id: number
  status: string
  pending: boolean
  abnormal: boolean
  [field: string]: string | number | boolean
}

export type ModuleMeta = {
  key: string
  name: string
  entity: string
  desc: string
  fields: string[]
  statuses: string[]
  actions: string[]
  actionTargets: Record<string, string>
  metrics: string[]
}

export type PageResult = {
  items: EntryRow[]
  total: number
  page: number
  size: number
}

export type ActionResult = {
  ok: boolean
  message: string
}

export type OverviewResult = {
  cards: { label: string; value: number }[]
  modules: { name: string; created: number; pending: number; abnormal: number }[]
}

/** 整改列表中的单项整改：整改依据取自实际不合格评估。 */
export type RectificationItem = {
  evaluation_id: number
  评估指标: string
  评估得分: string
  评估结论: string
  评估日期: string
  整改依据: string
  签认状态: string
  领取状态: string
  claim_id: string | null
}

export type RectificationBoardItem = {
  inheritor_id: number
  姓名: string
  传承项目: string
  传承状态: string
  整改项: RectificationItem[]
}

export type RectificationClaim = {
  id: string
  inheritor_id: number
  evaluation_id: number
  姓名: string
  评估指标: string
  整改依据: string
  状态: string
  领取时间: string
}

/** 冲突处理回执：评分与结论冲突时生成，供复核核验原始记分。 */
export type ConflictReceipt = {
  id: string
  evaluation_id: number
  评估对象: string
  评估指标: string
  原始记分: { 评估得分: string; 评估结论: string }
  冲突原因: string
  受理状态: string
  状态: string
  复核意见: { 复核人: string; 复核意见: string; 登记时间: string }[]
  待补登记: { 复核人: string; 复核意见: string; 待补原因: string; 提交时间: string }[]
  创建时间: string
  更正记录?: { 更正人: string; 更正内容: Record<string, string>; 更正时间: string }
}

export type EvaluationHistory = {
  evaluation_id: number
  当前记录: Record<string, string>
  更正历史: Record<string, string>[]
  已领取整改: RectificationClaim[]
}
