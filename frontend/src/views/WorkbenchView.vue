<template>
  <section class="page" :data-module="meta.key">
    <header class="page-head">
      <div>
        <h2>{{ meta.name }}</h2>
        <p class="page-desc">{{ meta.desc }}</p>
      </div>
      <div class="page-actions">
        <button class="btn primary" data-testid="open-create" type="button" @click="openCreate">
          登记{{ meta.entity }}
        </button>
        <button class="btn" data-testid="export" type="button" @click="exportRows">
          导出{{ meta.name }}清单
        </button>
      </div>
    </header>

    <div class="stat-row">
      <article v-for="item in stats" :key="item.label" class="stat-card">
        <span class="stat-label">{{ item.label }}</span>
        <strong class="stat-value">{{ item.value }}</strong>
      </article>
    </div>

    <p class="status-legend">
      <span v-for="item in statusSummary" :key="item.status" class="legend-item">
        {{ item.status }}：{{ item.count }}
      </span>
    </p>

    <form class="filter-bar" @submit.prevent="reload">
      <label v-for="field in filterFields" :key="field" class="filter-item">
        <span>{{ field }}</span>
        <input v-model="filters[field]" :data-testid="`filter-${field}`" :placeholder="`按${field}检索`" />
      </label>
      <button class="btn" data-testid="query" type="submit">查询</button>
      <button class="btn ghost" data-testid="reset" type="button" @click="resetFilters">重置条件</button>
    </form>

    <!-- 跨模块联动面板：按模块显示关联业务信息 -->
    <div v-if="crossModuleInfo.show" class="cross-module-panel">
      <h4>{{ crossModuleInfo.title }}</h4>
      <ul class="cross-module-list">
        <li v-for="item in crossModuleInfo.items" :key="item.key" class="cross-module-item">
          <span class="cm-label">{{ item.label }}：</span>
          <span :class="{ 'cm-warn': item.warning }">{{ item.value }}</span>
        </li>
      </ul>
    </div>

    <!-- 传承人管理：整改列表（评估签认联动，整改依据取自实际不合格评估） -->
    <div v-if="meta.key === 'inheritor'" class="cross-module-panel" data-testid="rectification-board">
      <h4>整改列表（评估签认联动）</h4>
      <p v-if="!rectificationBoard.length" class="empty-line">暂无待整改传承人</p>
      <div v-for="item in rectificationBoard" :key="item.inheritor_id" class="rectification-group">
        <p class="rectification-head">
          <strong>{{ item.姓名 }}</strong>（{{ item.传承项目 }}）传承状态：
          <span class="cm-warn">{{ item.传承状态 }}</span>
        </p>
        <ul class="cross-module-list">
          <li v-for="rect in item.整改项" :key="rect.evaluation_id" class="cross-module-item">
            <span class="cm-label">
              {{ rect.评估指标 }}评估 {{ rect.评估得分 }}分「{{ rect.评估结论 }}」：
            </span>
            <span>整改依据 {{ rect.整改依据 }}</span>
            <span :class="{ 'cm-warn': rect.领取状态 === '待领取' }">（{{ rect.领取状态 }}）</span>
            <button
              class="link"
              type="button"
              :data-testid="`claim-${item.inheritor_id}-${rect.evaluation_id}`"
              @click="claimRectificationAction(item.inheritor_id, rect.evaluation_id)"
            >
              {{ rect.领取状态 === '待领取' ? '领取整改' : '查看整改依据' }}
            </button>
          </li>
        </ul>
      </div>
    </div>

    <!-- 传承评估：冲突处理回执（评分与结论冲突的受理、复核与更正） -->
    <div v-if="meta.key === 'evaluation'" class="cross-module-panel" data-testid="conflict-panel">
      <h4>冲突处理回执</h4>
      <p v-if="!conflictReceipts.length" class="empty-line">暂无评分与结论冲突的记录</p>
      <div v-for="receipt in conflictReceipts" :key="receipt.id" class="receipt-card">
        <p class="receipt-head">
          <strong>{{ receipt.id }}</strong>
          ｜{{ receipt.评估对象 }}｜{{ receipt.评估指标 }}
          ｜原始记分：{{ receipt.原始记分.评估得分 }}分 /「{{ receipt.原始记分.评估结论 }}」
        </p>
        <p class="cm-warn">
          {{ receipt.冲突原因 }}；受理状态：{{ receipt.受理状态 }}；回执状态：{{ receipt.状态 }}
        </p>
        <ul v-if="receipt.复核意见.length || receipt.待补登记.length" class="cross-module-list">
          <li v-for="(op, i) in receipt.复核意见" :key="`op-${i}`" class="cross-module-item">
            已登记：{{ op.复核人 }}：{{ op.复核意见 }}（{{ op.登记时间 }}）
          </li>
          <li v-for="(pd, i) in receipt.待补登记" :key="`pd-${i}`" class="cross-module-item">
            <span class="cm-warn">待补：{{ pd.复核人 }}：{{ pd.待补原因 }}（{{ pd.提交时间 }}）</span>
          </li>
        </ul>
        <div v-if="receipt.状态 !== '已更正'" class="receipt-forms">
          <div class="receipt-form-row">
            <input v-model="reviewForms[receipt.id].复核人" placeholder="复核人"
              :data-testid="`reviewer-${receipt.id}`" />
            <input v-model="reviewForms[receipt.id].复核意见" placeholder="复核意见（核验原始记分）"
              :data-testid="`opinion-${receipt.id}`" />
            <label class="receipt-check">
              <input v-model="reviewForms[receipt.id].许可已生效" type="checkbox"
                :data-testid="`qualified-${receipt.id}`" />
              复核许可已生效
            </label>
            <button class="btn" type="button" :data-testid="`submit-review-${receipt.id}`"
              @click="submitReviewAction(receipt.id)">
              提交复核意见
            </button>
          </div>
          <div class="receipt-form-row">
            <input v-model="correctForms[receipt.id].评估结论" placeholder="更正后结论（如：不合格）"
              :data-testid="`correct-conclusion-${receipt.id}`" />
            <input v-model="correctForms[receipt.id].整改要求" placeholder="更正后整改要求"
              :data-testid="`correct-requirement-${receipt.id}`" />
            <button class="btn" type="button" :data-testid="`submit-correct-${receipt.id}`"
              @click="submitCorrectAction(receipt.id)">
              提交更正
            </button>
          </div>
        </div>
        <button class="link" type="button" :data-testid="`history-${receipt.evaluation_id}`"
          @click="toggleHistory(receipt.evaluation_id)">
          回查历史
        </button>
        <div v-if="histories[receipt.evaluation_id]" class="history-block">
          <p>
            当前：{{ histories[receipt.evaluation_id].当前记录.评估得分 }}分
            /「{{ histories[receipt.evaluation_id].当前记录.评估结论 }}」
          </p>
          <ul class="cross-module-list">
            <li v-for="(snap, i) in histories[receipt.evaluation_id].更正历史" :key="`snap-${i}`"
              class="cross-module-item">
              更正前：{{ snap.评估得分 }}分 /「{{ snap.评估结论 }}」（{{ snap.快照时间 }}）
            </li>
            <li v-for="claim in histories[receipt.evaluation_id].已领取整改" :key="claim.id"
              class="cross-module-item">
              已领取整改 {{ claim.id }}：评估#{{ claim.evaluation_id }}｜{{ claim.整改依据 }}｜{{ claim.状态 }}
            </li>
          </ul>
        </div>
      </div>
    </div>

    <table class="data-table">
      <thead>
        <tr>
          <th v-for="column in meta.fields" :key="column">{{ column }}</th>
          <th>当前状态</th>
          <th>可执行动作</th>
        </tr>
      </thead>
      <tbody>
        <tr v-for="row in rows" :key="String(row.id)" :data-testid="`row-${row.id}`" :data-status="String(row.status)">
          <td v-for="column in meta.fields" :key="column">{{ row[column] ?? '—' }}</td>
          <td>{{ row.status }}</td>
          <td class="row-actions">
            <button
              v-for="action in meta.actions"
              :key="action"
              class="link"
              type="button"
              :data-testid="`action-${row.id}-${action}`"
              @click="runAction(action, row)"
            >
              {{ action }}
            </button>
          </td>
        </tr>
        <tr v-if="!rows.length">
          <td :colspan="meta.fields.length + 2" class="empty-state">
            暂无{{ meta.name }}数据，可先登记{{ meta.entity }}
          </td>
        </tr>
      </tbody>
    </table>

    <div v-if="showCreate" class="modal-backdrop" data-testid="create-modal">
      <form class="modal" @submit.prevent="submitCreate">
        <h3>登记{{ meta.entity }}</h3>
        <label v-for="field in meta.fields" :key="field" class="create-field">
          <span>{{ field }}</span>
          <input v-model="createValues[field]" :data-testid="`create-${field}`" required />
        </label>
        <div class="page-actions">
          <button class="btn" type="button" @click="showCreate = false">取消</button>
          <button class="btn primary" data-testid="submit-create" type="submit" :disabled="creating">
            {{ creating ? '提交中…' : '确认登记' }}
          </button>
        </div>
      </form>
    </div>

    <footer class="page-foot">
      <span>共 {{ total }} 条{{ meta.name }}记录</span>
      <span v-if="errorMessage" class="error-text">{{ errorMessage }}</span>
    </footer>
  </section>
</template>

<script setup lang="ts">
import { computed, onMounted, ref, watch } from 'vue'

import {
  claimRectification,
  correctConflictEvaluation,
  createEntry,
  downloadEntries,
  listEntries,
  loadConflictReceipts,
  loadEvaluationHistory,
  loadRectificationBoard,
  moduleMeta,
  runAction as applyAction,
  submitReviewOpinion,
} from '@/api/backend-service'
import type {
  ConflictReceipt,
  EntryRow,
  EvaluationHistory,
  RectificationBoardItem,
} from '@/data/types'

const props = defineProps<{ moduleKey: string }>()
const meta = moduleMeta(props.moduleKey)
const rows = ref<EntryRow[]>([])
const total = ref(0)
const errorMessage = ref('')
const filters = ref<Record<string, string>>({})
const filterFields = meta.fields.slice(0, 3)
const showCreate = ref(false)
const creating = ref(false)
const createValues = ref<Record<string, string>>({})
const stats = computed(() => [
  { label: meta.metrics[0], value: total.value },
  { label: meta.metrics[1], value: rows.value.filter((row) => row.status === meta.statuses[1]).length },
  {
    label: meta.metrics[2],
    value: rows.value.filter((row) => row.status === meta.statuses[meta.statuses.length - 1]).length,
  },
])
const statusSummary = computed(() =>
  meta.statuses.map((status) => ({
    status,
    count: rows.value.filter((row) => String(row.status) === status).length,
  })),
)

// 跨模块联动数据
const crossInheritorRows = ref<EntryRow[]>([])
const crossMediaRows = ref<EntryRow[]>([])

// 评估整改复核工作流数据
const rectificationBoard = ref<RectificationBoardItem[]>([])
const conflictReceipts = ref<ConflictReceipt[]>([])
const reviewForms = ref<Record<string, { 复核人: string; 复核意见: string; 许可已生效: boolean }>>({})
const correctForms = ref<Record<string, { 评估结论: string; 整改要求: string }>>({})
const histories = ref<Record<number, EvaluationHistory>>({})

async function refreshRectificationBoard() {
  if (props.moduleKey !== 'inheritor') return
  try {
    rectificationBoard.value = await loadRectificationBoard()
  } catch { /* 静默失败 */ }
}

async function refreshConflictReceipts() {
  if (props.moduleKey !== 'evaluation') return
  try {
    conflictReceipts.value = await loadConflictReceipts()
    for (const receipt of conflictReceipts.value) {
      reviewForms.value[receipt.id] ??= { 复核人: '', 复核意见: '', 许可已生效: false }
      correctForms.value[receipt.id] ??= { 评估结论: '', 整改要求: '' }
    }
  } catch { /* 静默失败 */ }
}

async function claimRectificationAction(inheritorId: number, evaluationId: number) {
  errorMessage.value = ''
  try {
    const result = await claimRectification(inheritorId, evaluationId)
    if (!result.ok) throw new Error(result.message)
    errorMessage.value = result.message
    await refreshRectificationBoard()
  } catch (error) {
    errorMessage.value = error instanceof Error ? error.message : '领取整改失败'
  }
}

async function submitReviewAction(receiptId: string) {
  errorMessage.value = ''
  try {
    const form = reviewForms.value[receiptId]
    const result = await submitReviewOpinion(receiptId, form)
    // 许可未生效时后端返回 ok=false 并留存待补原因，同样展示给复核人
    errorMessage.value = result.message
    if (result.ok) form.复核意见 = ''
    await refreshConflictReceipts()
  } catch (error) {
    errorMessage.value = error instanceof Error ? error.message : '提交复核意见失败'
  }
}

async function submitCorrectAction(receiptId: string) {
  errorMessage.value = ''
  try {
    const form = correctForms.value[receiptId]
    const result = await correctConflictEvaluation(
      receiptId,
      { 评估结论: form.评估结论, 整改要求: form.整改要求 },
      '管理台更正',
    )
    if (!result.ok) throw new Error(result.message)
    errorMessage.value = result.message
    await Promise.all([refreshConflictReceipts(), reload()])
  } catch (error) {
    errorMessage.value = error instanceof Error ? error.message : '提交更正失败'
  }
}

async function toggleHistory(evaluationId: number) {
  errorMessage.value = ''
  if (histories.value[evaluationId]) {
    delete histories.value[evaluationId]
    return
  }
  try {
    histories.value[evaluationId] = await loadEvaluationHistory(evaluationId)
  } catch (error) {
    errorMessage.value = error instanceof Error ? error.message : '历史回查失败'
  }
}

const crossModuleInfo = computed(() => {
  // 评估模块：显示关联传承人审批状态
  if (props.moduleKey === 'evaluation') {
    const inheritors = crossInheritorRows.value
    const items = inheritors.length > 0
      ? inheritors.map((r: EntryRow) => ({
          key: String(r.id),
          label: `${r['姓名'] || '—'}（${r['传承项目'] || '—'}）`,
          value: `${r.status || '—'} | ${r['传承状态'] || '—'}`,
          warning: String(r.status || '').includes('待审核') || String(r.status || '').includes('草稿'),
        }))
      : [{ key: 'none', label: '关联传承人', value: '暂无数据', warning: false }]
    return { show: true, title: '关联传承人审批状态', items }
  }

  // 展演模块：显示关联媒体报道统计
  if (props.moduleKey === 'exhibition') {
    const media = crossMediaRows.value
    const total = media.length
    const published = media.filter((r: EntryRow) => String(r.status) === '已收录').length
    const pending = media.filter((r: EntryRow) => String(r.status) === '待审核').length
    return {
      show: true,
      title: '关联媒体报道统计',
      items: [
        { key: 'total', label: '报道总数', value: String(total), warning: false },
        { key: 'published', label: '已收录', value: String(published), warning: false },
        { key: 'pending', label: '待审核', value: String(pending), warning: pending > 0 },
      ],
    }
  }

  return { show: false, title: '', items: [] }
})

// 监听模块切换，加载跨模块数据
watch(
  () => props.moduleKey,
  async (newKey: string) => {
    crossInheritorRows.value = []
    crossMediaRows.value = []
    rectificationBoard.value = []
    conflictReceipts.value = []
    histories.value = {}
    if (newKey === 'evaluation') {
      try {
        const result = await listEntries('inheritor', {})
        crossInheritorRows.value = result.items
      } catch { /* 静默失败 */ }
      await refreshConflictReceipts()
    } else if (newKey === 'exhibition') {
      try {
        const result = await listEntries('media_coverage', {})
        crossMediaRows.value = result.items
      } catch { /* 静默失败 */ }
    } else if (newKey === 'inheritor') {
      await refreshRectificationBoard()
    }
  },
  { immediate: true },
)

function resetFilters() {
  filters.value = {}
  void reload()
}

async function exportRows() {
  errorMessage.value = ''
  try {
    await downloadEntries(meta.key, filters.value)
  } catch (error) {
    errorMessage.value = error instanceof Error ? error.message : '导出失败'
  }
}

function openCreate() {
  createValues.value = Object.fromEntries(meta.fields.map((field) => [field, '']))
  errorMessage.value = ''
  showCreate.value = true
}

async function submitCreate() {
  creating.value = true
  errorMessage.value = ''
  try {
    const result = await createEntry(meta.key, createValues.value)
    if (!result.ok) throw new Error(result.message)
    showCreate.value = false
    await reload()
  } catch (error) {
    errorMessage.value = error instanceof Error ? error.message : '登记失败'
  } finally {
    creating.value = false
  }
}

async function runAction(action: string, row: EntryRow) {
  errorMessage.value = ''
  try {
    const result = await applyAction(meta.key, Number(row.id), action)
    // 签认未受理时也要把冲突原因和本次受理状态展示给评估员
    if (!result.ok) throw new Error(result.message)
    await reload()
    await Promise.all([refreshRectificationBoard(), refreshConflictReceipts()])
  } catch (error) {
    errorMessage.value = error instanceof Error ? error.message : '操作失败'
    await Promise.all([refreshRectificationBoard(), refreshConflictReceipts()])
  }
}

async function reload() {
  errorMessage.value = ''
  try {
    const payload = await listEntries(meta.key, filters.value)
    rows.value = payload.items
    total.value = payload.total
  } catch (error) {
    errorMessage.value = error instanceof Error ? error.message : '业务列表读取失败'
  }
}

onMounted(reload)
</script>
