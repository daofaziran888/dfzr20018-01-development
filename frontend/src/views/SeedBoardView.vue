<template>
  <section class="page board-page" data-testid="board-page">
    <header class="page-head">
      <div>
        <h2>领苗看板</h2>
        <p class="page-desc">
          按待种地块呈现剩余苗源与已接手的交接。供应单位相同的多个种源编号各占一行，
          领取甲号不消耗乙号；同一份苗只能交给一块地。
        </p>
      </div>
      <div class="page-actions">
        <button class="btn" data-testid="board-refresh" type="button" :disabled="loading" @click="reload">
          {{ loading ? '刷新中…' : '刷新看板' }}
        </button>
      </div>
    </header>

    <div class="lookup-bar">
      <input
        v-model="lookupNo"
        class="lookup-input"
        data-testid="board-lookup-input"
        placeholder="输入领苗交接单号（如 JJ-0001），断开重开也能查明是否已领到"
        @keyup.enter="openLookup"
      />
      <button class="btn primary" data-testid="board-lookup-btn" type="button" @click="openLookup">
        打开原交接单核查
      </button>
    </div>

    <p v-if="errorMessage" class="error-text" role="alert" data-testid="board-error">{{ errorMessage }}</p>
    <p v-if="successMessage" class="success-text" role="status" data-testid="board-success">{{ successMessage }}</p>

    <div class="stat-row" data-testid="board-stats">
      <article v-for="card in statCards" :key="card.label" class="stat-card">
        <span class="stat-label">{{ card.label }}</span>
        <strong class="stat-value">{{ card.value }}</strong>
      </article>
    </div>

    <section class="board-section">
      <div class="section-head">
        <h3>剩余苗源（按种源登记编号逐行计量）</h3>
        <span class="section-hint">同一供应单位的甲号、乙号始终分行，库存互不扣减</span>
      </div>
      <div class="table-scroll">
        <table class="data-table" data-testid="board-source-table">
          <thead>
            <tr>
              <th>种源登记编号</th>
              <th>品种名称</th>
              <th>供应单位</th>
              <th>当前产地 / 版本</th>
              <th>产地依据</th>
              <th>苗源总数</th>
              <th>剩余苗量</th>
              <th>状态</th>
              <th>操作</th>
            </tr>
          </thead>
          <tbody>
            <tr v-for="row in board?.seed_sources ?? []" :key="row.id ?? row['登记编号']"
                :data-testid="`source-row-${row.id}`">
              <td class="mono strong">{{ row['登记编号'] }}</td>
              <td>{{ row['品种名称'] || '—' }}</td>
              <td>{{ row['供应单位'] || '—' }}</td>
              <td>
                <div>{{ row['种源产地'] || '—' }}</div>
                <span class="muted">{{ row['生效版本'] || 'V1.0' }}</span>
              </td>
              <td>
                <div>{{ row['产地依据编号'] || '未登记依据编号' }}</div>
                <span class="muted">{{ row['产地依据名称'] || '—' }}</span>
              </td>
              <td>{{ row['苗源总数'] ?? '—' }}</td>
              <td>
                <span class="stock-num" :class="{ zero: row['剩余苗量'] === 0 }"
                      :data-testid="`source-remain-${row['登记编号']}`">
                  {{ row['剩余苗量'] }}
                </span>
              </td>
              <td><span class="badge" :class="`badge-${row.status}`">{{ row.status || '—' }}</span></td>
              <td class="row-actions">
                <button class="link" type="button"
                        :data-testid="`claim-open-${row['登记编号']}`"
                        :disabled="row.status === '已撤回' || row['剩余苗量'] === 0 && row['剩余苗量'] !== '未计量'"
                        @click="openClaim(row)">
                  领取苗种
                </button>
                <button class="link" type="button"
                        :data-testid="`correction-open-${row['登记编号']}`"
                        @click="openCorrection(row)">
                  产地更正
                </button>
                <button class="link" type="button"
                        :data-testid="`history-open-${row['登记编号']}`"
                        @click="openHistory(row)">
                  更正前后核对
                </button>
              </td>
            </tr>
          </tbody>
        </table>
      </div>
    </section>

    <section class="board-section">
      <div class="section-head">
        <h3>待种地块与已接手的交接</h3>
        <span class="section-hint">地块负责人接手后，可在原交接单上继续签收与播种核查</span>
      </div>
      <div class="table-scroll">
        <table class="data-table" data-testid="board-plot-table">
          <thead>
            <tr>
              <th>地块编号</th>
              <th>负责人</th>
              <th>种植阶段</th>
              <th>领苗交接</th>
            </tr>
          </thead>
          <tbody>
            <tr v-for="plot in board?.plots ?? []" :key="plot.id ?? plot['登记编号']"
                :data-testid="`plot-row-${plot.id}`">
              <td class="mono strong">{{ plot['地块编号'] || plot['登记编号'] }}</td>
              <td>{{ plot['负责人'] || '—' }}</td>
              <td><span class="badge" :class="stageClass(plot['种植阶段'])">{{ plot['种植阶段'] }}</span></td>
              <td>
                <div v-if="!plot['交接单']?.length" class="muted">暂无交接，待领取苗种</div>
                <div v-for="h in plot['交接单']" :key="h.id" class="handover-chip">
                  <RouterLink class="link" :data-testid="`handover-link-${h['交接单号']}`"
                              :to="`/handover/${encodeURIComponent(h['交接单号'])}`">
                    {{ h['交接单号'] }}
                  </RouterLink>
                  <span class="badge mini" :class="`badge-${h.status}`">{{ h.status }}</span>
                  <span class="muted">{{ h['种源登记编号'] }} · {{ h['苗份编号'] }}</span>
                  <span v-if="h['接手人']" class="muted">· 接手 {{ h['接手人'] }}</span>
                </div>
              </td>
            </tr>
          </tbody>
        </table>
      </div>
    </section>

    <section class="board-section">
      <div class="section-head">
        <h3>全部领苗交接单</h3>
        <span class="section-hint">未签收或已失效的交接单不能登记播种</span>
      </div>
      <div class="table-scroll">
        <table class="data-table" data-testid="board-handover-table">
          <thead>
            <tr>
              <th>交接单号</th>
              <th>种源登记编号</th>
              <th>地块</th>
              <th>苗份</th>
              <th>状态</th>
              <th>接手人 / 时间</th>
              <th>签收人 / 时间</th>
              <th>播种记录</th>
              <th>操作</th>
            </tr>
          </thead>
          <tbody>
            <tr v-for="h in board?.handovers ?? []" :key="h.id" :data-testid="`handover-row-${h.id}`">
              <td class="mono strong">
                <RouterLink class="link" :to="`/handover/${encodeURIComponent(h['交接单号'])}`">
                  {{ h['交接单号'] }}
                </RouterLink>
              </td>
              <td class="mono">{{ h['种源登记编号'] }}</td>
              <td>{{ h['地块编号'] }}</td>
              <td class="mono">{{ h['苗份编号'] }}</td>
              <td><span class="badge" :class="`badge-${h.status}`">{{ h.status }}</span></td>
              <td>
                <div>{{ h['接手人'] || '—' }}</div>
                <span class="muted">{{ h['接手时间'] || '' }}</span>
              </td>
              <td>
                <div>{{ h['签收人'] || '—' }}</div>
                <span class="muted">{{ h['签收时间'] || '' }}</span>
              </td>
              <td class="mono">{{ h['播种登记编号'] || '—' }}</td>
              <td>
                <RouterLink class="link" :to="`/handover/${encodeURIComponent(h['交接单号'])}`">
                  打开交接单
                </RouterLink>
              </td>
            </tr>
            <tr v-if="!(board?.handovers?.length)">
              <td colspan="9" class="empty-state">还没有领苗交接单，先在上方剩余苗源中选择「领取苗种」</td>
            </tr>
          </tbody>
        </table>
      </div>
    </section>

    <!-- 领取苗种弹窗 -->
    <div v-if="claimOpen" class="modal-backdrop" data-testid="claim-modal" @click.self="claimOpen = false">
      <form class="modal" @submit.prevent="submitClaim">
        <h3>领取苗种（创建领苗交接单）</h3>
        <p class="modal-tip">同一份苗在提交事务内占用：两块地同时请求时只有一块地成功。</p>
        <label class="create-field">
          <span>苗源（种源登记编号）</span>
          <select v-model="claimForm.source" data-testid="claim-source" required>
            <option value="" disabled>请选择剩余苗源</option>
            <option v-for="s in board?.seed_sources ?? []" :key="s.id ?? s['登记编号']"
                    :value="s['登记编号']" :disabled="s.status === '已撤回'">
              {{ s['登记编号'] }}｜{{ s['品种名称'] }}｜{{ s['供应单位'] }}｜剩余 {{ s['剩余苗量'] }}
            </option>
          </select>
        </label>
        <label class="create-field">
          <span>待种地块</span>
          <select v-model="claimForm.plot" data-testid="claim-plot" required>
            <option value="" disabled>请选择地块</option>
            <option v-for="p in board?.plots ?? []" :key="p.id ?? p['登记编号']" :value="p['登记编号']">
              {{ p['地块编号'] || p['登记编号'] }}｜负责人 {{ p['负责人'] || '未填写' }}｜{{ p['种植阶段'] }}
            </option>
          </select>
        </label>
        <label class="create-field">
          <span>种植户 / 申请人</span>
          <input v-model="claimForm.grower" data-testid="claim-grower" placeholder="默认为地块负责人" />
        </label>
        <label class="create-field">
          <span>领取份数</span>
          <input v-model.number="claimForm.qty" type="number" min="1" step="1"
                 data-testid="claim-qty" required />
        </label>
        <p v-if="claimError" class="error-text" data-testid="claim-error">{{ claimError }}</p>
        <div v-if="claimResultNo" class="claim-ok" data-testid="claim-result">
          <p>✅ 已创建交接单 <strong class="mono">{{ claimResultNo }}</strong></p>
          <RouterLink class="btn primary" :to="`/handover/${encodeURIComponent(claimResultNo)}`">
            打开交接单完成接手
          </RouterLink>
        </div>
        <div class="page-actions modal-actions">
          <button class="btn" type="button" @click="claimOpen = false">关闭</button>
          <button class="btn primary" data-testid="claim-submit" type="submit" :disabled="submitting">
            {{ submitting ? '提交中…' : '确认领取' }}
          </button>
        </div>
      </form>
    </div>

    <!-- 产地更正弹窗 -->
    <div v-if="correctionOpen" class="modal-backdrop" data-testid="correction-modal"
         @click.self="correctionOpen = false">
      <form class="modal wide" @submit.prevent="submitCorrection">
        <h3>苗源产地更正 · {{ correctionForm.sourceNo }}</h3>
        <div class="before-after">
          <div class="ba-col before" data-testid="correction-before">
            <h4>更正前（当前有效）</h4>
            <dl>
              <dt>产地</dt><dd>{{ correctionBefore.origin || '—' }}</dd>
              <dt>依据编号</dt><dd class="mono">{{ correctionBefore.code || '—' }}</dd>
              <dt>依据名称</dt><dd>{{ correctionBefore.name || '—' }}</dd>
              <dt>版本</dt><dd class="mono">{{ correctionBefore.version || 'V1.0' }}</dd>
            </dl>
          </div>
          <div class="ba-arrow">→</div>
          <div class="ba-col after">
            <h4>更正后（提交即新版本）</h4>
            <label class="create-field">
              <span>更正后产地 *</span>
              <input v-model="correctionForm.origin" data-testid="correction-origin"
                     :placeholder="correctionBefore.origin" />
            </label>
            <label class="create-field">
              <span>新产地依据编号</span>
              <input v-model="correctionForm.code" data-testid="correction-code"
                     :placeholder="correctionBefore.code" />
            </label>
            <label class="create-field">
              <span>新产地依据名称</span>
              <input v-model="correctionForm.name" data-testid="correction-name"
                     :placeholder="correctionBefore.name" />
            </label>
          </div>
        </div>
        <label class="create-field">
          <span>供应员</span>
          <input v-model="correctionForm.operator" data-testid="correction-operator" />
        </label>
        <label class="create-field">
          <span>更正原因</span>
          <input v-model="correctionForm.reason" data-testid="correction-reason"
                 placeholder="例如：行政区划调整 / 产地证明换发" />
        </label>
        <p v-if="correctionError" class="error-text" data-testid="correction-error">{{ correctionError }}</p>
        <div class="page-actions modal-actions">
          <button class="btn" type="button" @click="correctionOpen = false">取消</button>
          <button class="btn primary" data-testid="correction-submit" type="submit" :disabled="submitting">
            {{ submitting ? '提交中…' : '提交产地更正' }}
          </button>
        </div>
      </form>
    </div>

    <!-- 更正历史弹窗 -->
    <div v-if="historyOpen" class="modal-backdrop" data-testid="history-modal" @click.self="historyOpen = false">
      <div class="modal wide">
        <h3>产地更正前后核对 · {{ historySourceNo }}</h3>
        <p v-if="historyLoading" class="muted">加载更正记录…</p>
        <div v-else class="table-scroll">
          <table class="data-table" data-testid="history-table">
            <thead>
              <tr><th>更正单号</th><th>更正前产地</th><th>更正后产地</th><th>依据编号（前→后）</th>
                <th>版本（前→后）</th><th>供应员</th><th>时间 / 原因</th></tr>
            </thead>
            <tbody>
              <tr v-for="c in historyRows" :key="c['更正单号']">
                <td class="mono">{{ c['更正单号'] }}</td>
                <td>{{ c['更正前产地'] }}</td>
                <td class="strong">{{ c['更正后产地'] }}</td>
                <td class="mono">{{ c['更正前依据编号'] || '—' }} → {{ c['更正后依据编号'] || '—' }}</td>
                <td class="mono">{{ c['更正前版本'] }} → {{ c['更正后版本'] }}</td>
                <td>{{ c['供应员'] }}</td>
                <td><div>{{ c['更正时间'] }}</div><span class="muted">{{ c['更正原因'] }}</span></td>
              </tr>
              <tr v-if="!historyRows.length"><td colspan="7" class="empty-state">该种源暂无产地更正记录</td></tr>
            </tbody>
          </table>
        </div>
        <div class="page-actions modal-actions">
          <button class="btn primary" type="button" @click="historyOpen = false">关闭</button>
        </div>
      </div>
    </div>
  </section>
</template>

<script setup lang="ts">
import { computed, onMounted, ref } from 'vue'
import { useRouter } from 'vue-router'
import {
  claimSeed,
  loadBoard,
  loadOriginCorrections,
  submitOriginCorrection,
  type BoardPayload,
  type Row,
} from '@/api/seed-board'

const router = useRouter()
const board = ref<BoardPayload | null>(null)
const loading = ref(false)
const submitting = ref(false)
const errorMessage = ref('')
const successMessage = ref('')
const lookupNo = ref('')

const claimOpen = ref(false)
const claimError = ref('')
const claimResultNo = ref('')
const claimForm = ref<{ source: string; plot: string; grower: string; qty: number }>({
  source: '', plot: '', grower: '', qty: 1,
})

const correctionOpen = ref(false)
const correctionError = ref('')
const correctionForm = ref<{ sourceNo: string; origin: string; code: string; name: string; operator: string; reason: string }>({
  sourceNo: '', origin: '', code: '', name: '', operator: '供应员', reason: '',
})
const correctionBefore = ref<{ origin: string; code: string; name: string; version: string }>({
  origin: '', code: '', name: '', version: 'V1.0',
})

const historyOpen = ref(false)
const historyLoading = ref(false)
const historySourceNo = ref('')
const historyRows = ref<Row[]>([])

const statCards = computed(() => {
  const s = board.value?.stats ?? {}
  return [
    { label: '种源编号行数', value: s['种源编号行数'] ?? 0 },
    { label: '待种地块', value: s['待种地块数'] ?? 0 },
    { label: '待接手', value: s['待接手'] ?? 0 },
    { label: '已接手', value: s['已接手'] ?? 0 },
    { label: '已签收', value: s['已签收'] ?? 0 },
    { label: '已失效', value: s['已失效'] ?? 0 },
    { label: '产地更正', value: s['产地更正次数'] ?? 0 },
    { label: '剩余可领份数', value: s['剩余可领份数'] ?? 0 },
  ]
})

function stageClass(stage: string): string {
  return {
    待领苗: 'badge-muted',
    领苗交接中: 'badge-warn',
    已签收待播种: 'badge-info',
    已播种: 'badge-ok',
  }[stage] ?? 'badge-muted'
}

async function reload() {
  loading.value = true
  errorMessage.value = ''
  try {
    board.value = await loadBoard()
  } catch (error) {
    errorMessage.value = error instanceof Error ? error.message : '领苗看板读取失败'
  } finally {
    loading.value = false
  }
}

function openLookup() {
  const no = lookupNo.value.trim()
  if (!no) {
    errorMessage.value = '请输入领苗交接单号'
    return
  }
  void router.push(`/handover/${encodeURIComponent(no)}`)
}

function openClaim(row: Row) {
  claimError.value = ''
  claimResultNo.value = ''
  claimForm.value = {
    source: String(row['登记编号'] ?? ''),
    plot: '',
    grower: row['负责人'] ? String(row['负责人']) : '',
    qty: 1,
  }
  // 默认选中第一个待种地块
  const firstPending = board.value?.plots.find((p) => p['待种'])
  if (firstPending) claimForm.value.plot = String(firstPending['登记编号'])
  claimOpen.value = true
}

async function submitClaim() {
  claimError.value = ''
  claimResultNo.value = ''
  if (!claimForm.value.source || !claimForm.value.plot) {
    claimError.value = '请选择苗源和地块'
    return
  }
  submitting.value = true
  try {
    const result = await claimSeed({
      种源登记编号: claimForm.value.source,
      地块编号: claimForm.value.plot,
      种植户: claimForm.value.grower,
      领取份数: claimForm.value.qty || 1,
    })
    if (!result.ok) {
      claimError.value = result.message
      return
    }
    claimResultNo.value = String(result.entry?.['交接单号'] ?? '')
    successMessage.value = result.message
    await reload()
  } catch (error) {
    claimError.value = error instanceof Error ? error.message : '领取失败'
  } finally {
    submitting.value = false
  }
}

function openCorrection(row: Row) {
  correctionError.value = ''
  correctionForm.value = {
    sourceNo: String(row['登记编号'] ?? ''),
    origin: '', code: '', name: '',
    operator: '供应员', reason: '',
  }
  correctionBefore.value = {
    origin: String(row['种源产地'] ?? ''),
    code: String(row['产地依据编号'] ?? ''),
    name: String(row['产地依据名称'] ?? ''),
    version: String(row['生效版本'] ?? 'V1.0'),
  }
  correctionOpen.value = true
}

async function submitCorrection() {
  correctionError.value = ''
  const f = correctionForm.value
  if (!f.origin.trim() && !f.code.trim() && !f.name.trim()) {
    correctionError.value = '请至少填写更正后的产地或产地依据'
    return
  }
  submitting.value = true
  try {
    const result = await submitOriginCorrection(f.sourceNo, {
      更正后产地: f.origin,
      产地依据编号: f.code,
      产地依据名称: f.name,
      供应员: f.operator,
      更正原因: f.reason,
    })
    if (!result.ok) {
      correctionError.value = result.message
      return
    }
    correctionOpen.value = false
    successMessage.value = result.message
    await reload()
  } catch (error) {
    correctionError.value = error instanceof Error ? error.message : '产地更正提交失败'
  } finally {
    submitting.value = false
  }
}

async function openHistory(row: Row) {
  historySourceNo.value = String(row['登记编号'] ?? '')
  historyRows.value = []
  historyOpen.value = true
  historyLoading.value = true
  try {
    const payload = await loadOriginCorrections(historySourceNo.value)
    historyRows.value = payload.corrections
  } catch (error) {
    errorMessage.value = error instanceof Error ? error.message : '更正记录读取失败'
  } finally {
    historyLoading.value = false
  }
}

onMounted(reload)
</script>

<style scoped>
.lookup-bar { display: flex; gap: 10px; margin: 8px 0 14px; }
.lookup-input { flex: 1; max-width: 560px; border: 1px solid #9eafa4; border-radius: 6px; padding: 9px 12px; font: inherit; }
.board-section { margin-bottom: 26px; }
.section-head { display: flex; align-items: baseline; gap: 12px; flex-wrap: wrap; margin: 18px 0 10px; }
.section-head h3 { margin: 0; font-size: 17px; color: #163e32; }
.section-hint { color: var(--muted); font-size: 12px; }
.mono { font-family: 'IBM Plex Mono', ui-monospace, monospace; font-size: 12.5px; }
.strong { font-weight: 700; }
.muted { color: var(--muted); font-size: 12px; }
.stock-num { font-weight: 700; font-size: 15px; }
.stock-num.zero { color: #b42318; }
.badge { display: inline-block; padding: 2px 9px; border-radius: 999px; font-size: 12px; white-space: nowrap; background: #e6ede7; color: #344e40; border: 1px solid #cfdbd5; }
.badge.mini { padding: 0 7px; font-size: 11px; }
.badge-待接手 { background: #fef3e2; color: #9a5b06; border-color: #f0d3a3; }
.badge-已接手 { background: #e7f0ff; color: #1d4ed8; border-color: #b9cffb; }
.badge-已签收 { background: #e4f5ea; color: #166534; border-color: #a9dcbd; }
.badge-已失效 { background: #fdecec; color: #b42318; border-color: #f3c2c2; }
.badge-草稿 { background: #f1f3f5; color: #55606e; }
.badge-待确认 { background: #fef3e2; color: #9a5b06; }
.badge-已确认 { background: #e4f5ea; color: #166534; }
.badge-已撤回 { background: #fdecec; color: #b42318; }
.badge-muted { background: #f1f3f5; color: #55606e; }
.badge-warn { background: #fef3e2; color: #9a5b06; border-color: #f0d3a3; }
.badge-info { background: #e7f0ff; color: #1d4ed8; border-color: #b9cffb; }
.badge-ok { background: #e4f5ea; color: #166534; border-color: #a9dcbd; }
.handover-chip { display: flex; align-items: center; gap: 6px; flex-wrap: wrap; padding: 2px 0; }
.success-text { background: #e4f5ea; border: 1px solid #a9dcbd; color: #166534; padding: 8px 12px; border-radius: 8px; font-size: 13px; }
.modal.wide { width: min(860px, 100%); }
.modal-tip { color: var(--muted); font-size: 12.5px; margin: 0 0 12px; }
.modal-actions { justify-content: flex-end; margin-top: 12px; }
.claim-ok { background: #e4f5ea; border: 1px solid #a9dcbd; border-radius: 8px; padding: 12px; margin: 10px 0; }
.claim-ok p { margin: 0 0 10px; }
.before-after { display: grid; grid-template-columns: 1fr 32px 1fr; gap: 12px; align-items: start; }
.ba-col { border: 1px solid var(--border); border-radius: 8px; padding: 12px; background: #fafbfc; }
.ba-col.after { background: #f4f9f2; }
.ba-col h4 { margin: 0 0 8px; font-size: 14px; }
.ba-col dl { display: grid; grid-template-columns: 88px 1fr; gap: 6px 8px; margin: 0; font-size: 13px; }
.ba-col dt { color: var(--muted); }
.ba-col dd { margin: 0; word-break: break-all; }
.ba-arrow { font-size: 22px; color: #708c70; text-align: center; padding-top: 26px; }
@media (max-width: 720px) {
  .before-after { grid-template-columns: 1fr; }
  .ba-arrow { transform: rotate(90deg); padding: 0; }
  .lookup-bar { flex-direction: column; }
}
</style>
