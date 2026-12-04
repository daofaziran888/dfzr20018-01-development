<template>
  <section class="page handover-page" data-testid="handover-page">
    <header class="page-head">
      <div>
        <h2>领苗交接单 <span class="mono ho-no" data-testid="handover-no">{{ no }}</span></h2>
        <p class="page-desc">
          本页面按交接单号从服务端重新打开：即使接手页面断开，也能查明这份苗是否已经领到、
          当前在谁手里，以及产地更正与本次领用的关系。
        </p>
      </div>
      <div class="page-actions">
        <RouterLink class="btn" to="/seed-board" data-testid="back-board">返回领苗看板</RouterLink>
        <button class="btn" data-testid="handover-reload" type="button" :disabled="loading" @click="load">
          {{ loading ? '加载中…' : '重新打开原单' }}
        </button>
      </div>
    </header>

    <p v-if="loadError" class="error-text" role="alert" data-testid="handover-load-error">
      {{ loadError }}
      <RouterLink class="link" to="/seed-board">回到看板重新输入单号</RouterLink>
    </p>

    <template v-if="detail">
      <div class="ho-banner">
        <span class="badge big" :class="`badge-${detail.handover.status}`" data-testid="handover-status">
          {{ detail.handover.status }}
        </span>
        <span class="ho-banner-text">{{ statusHint }}</span>
      </div>

      <p v-if="actionMessage" class="success-text" role="status" data-testid="handover-action-message">
        {{ actionMessage }}
      </p>
      <p v-if="actionError" class="error-text" role="alert" data-testid="handover-action-error">
        {{ actionError }}
      </p>

      <div class="ho-grid">
        <article class="ho-card" data-testid="holder-card">
          <h3>这份苗现在在谁手里</h3>
          <dl class="ho-dl">
            <dt>苗份编号</dt><dd class="mono">{{ detail.holder['苗份编号'] || '—' }}</dd>
            <dt>种源登记编号</dt><dd class="mono">{{ detail.handover['种源登记编号'] }}</dd>
            <dt>品种 / 供应单位</dt>
            <dd>{{ detail.handover['品种名称'] }}｜{{ detail.handover['供应单位'] }}</dd>
            <dt>地块</dt><dd>{{ detail.holder['地块编号'] }}</dd>
            <dt>地块负责人</dt><dd>{{ detail.holder['地块负责人'] || '—' }}</dd>
            <dt>种植户 / 申请人</dt><dd>{{ detail.holder['种植户'] || '—' }}</dd>
            <dt>接手人</dt>
            <dd>{{ detail.holder['接手人'] || '尚未接手' }}
              <span v-if="detail.holder['接手时间']" class="muted">（{{ detail.holder['接手时间'] }}）</span>
            </dd>
            <dt>签收人</dt>
            <dd>{{ detail.holder['签收人'] || '尚未签收' }}
              <span v-if="detail.holder['签收时间']" class="muted">（{{ detail.holder['签收时间'] }}）</span>
            </dd>
          </dl>
        </article>

        <article class="ho-card" data-testid="origin-card">
          <h3>产地依据与更正核查</h3>
          <div class="basis-block">
            <h4>领用当时依据（快照）</h4>
            <p>产地：<strong>{{ detail.origin_check['领用当时依据']['产地'] || '—' }}</strong></p>
            <p class="muted">
              {{ detail.origin_check['领用当时依据']['产地依据编号'] || '无编号' }}
              {{ detail.origin_check['领用当时依据']['产地依据名称'] }}
              ｜版本 {{ detail.origin_check['领用当时依据']['版本'] || '—' }}
            </p>
          </div>
          <div v-if="detail.origin_check['签收确认依据']" class="basis-block frozen" data-testid="confirm-basis">
            <h4>本次确认时的有效依据（已冻结）</h4>
            <p>产地：<strong>{{ detail.origin_check['签收确认依据']['产地'] || '—' }}</strong></p>
            <p class="muted">
              {{ detail.origin_check['签收确认依据']['产地依据编号'] || '无编号' }}
              {{ detail.origin_check['签收确认依据']['产地依据名称'] }}
              ｜版本 {{ detail.origin_check['签收确认依据']['版本'] || '—' }}
              <template v-if="detail.origin_check['签收确认依据']['适用更正单号']">
                ｜适用更正 {{ detail.origin_check['签收确认依据']['适用更正单号'] }}
              </template>
            </p>
          </div>
          <div class="verdict" :class="verdictClass" data-testid="origin-verdict">
            核查结论：{{ detail.origin_check['核查结论'] }}
          </div>
          <details v-if="detail.corrections.length" class="correction-details" data-testid="correction-list">
            <summary>产地更正前后值（{{ detail.corrections.length }} 条，点击核对）</summary>
            <table class="data-table compact">
              <thead><tr><th>更正单号</th><th>更正前产地</th><th>更正后产地</th><th>版本</th><th>供应员/时间</th></tr></thead>
              <tbody>
                <tr v-for="c in detail.corrections" :key="c['更正单号']">
                  <td class="mono">{{ c['更正单号'] }}</td>
                  <td>{{ c['更正前产地'] }}</td>
                  <td class="strong">{{ c['更正后产地'] }}</td>
                  <td class="mono">{{ c['更正前版本'] }}→{{ c['更正后版本'] }}</td>
                  <td>{{ c['供应员'] }}<br /><span class="muted">{{ c['更正时间'] }}</span></td>
                </tr>
              </tbody>
            </table>
          </details>
        </article>
      </div>

      <article class="ho-card actions-card" data-testid="action-card">
        <h3>交接操作</h3>

        <div v-if="status === '待接手'" class="action-row">
          <label class="inline-field">
            <span>接手人</span>
            <input v-model="person" data-testid="takeover-person" :placeholder="detail.holder['地块负责人'] || '经手人'" />
          </label>
          <button class="btn primary" data-testid="takeover-btn" type="button" :disabled="busy" @click="doAction('take-over', { 接手人: person })">
            确认接手
          </button>
          <button class="btn danger" data-testid="void-btn" type="button" :disabled="busy" @click="openVoid">
            交接失效
          </button>
        </div>

        <div v-else-if="status === '已接手'" class="action-row wrap">
          <p class="gate-ok">✅ 负责人已接手（{{ detail.holder['接手人'] }}，{{ detail.holder['接手时间'] }}），等待地块签收确认实际批次。</p>
          <label class="inline-field">
            <span>签收人</span>
            <input v-model="person" data-testid="sign-person" :placeholder="detail.holder['地块负责人'] || detail.holder['接手人']" />
          </label>
          <button class="btn primary" data-testid="sign-btn" type="button" :disabled="busy" @click="doAction('sign', { 签收人: person })">
            地块签收 / 确认领取
          </button>
          <button class="btn danger" data-testid="void-btn" type="button" :disabled="busy" @click="openVoid">
            交接失效
          </button>
        </div>

        <div v-else-if="status === '已签收'" class="action-row column">
          <p class="gate-ok" data-testid="sowing-gate-ok">
            ✅ 已签收（{{ detail.holder['签收人'] }}，{{ detail.holder['签收时间'] }}），
            种植记录 {{ detail.handover['种植记录编号'] }} 已关联种源、交接单与产地依据，可以登记播种。
          </p>
          <form class="sowing-form" data-testid="sowing-form" @submit.prevent="doSowing">
            <label class="inline-field">
              <span>播种日期</span>
              <input v-model="sowingDate" type="date" data-testid="sowing-date" />
            </label>
            <label class="inline-field">
              <span>播种人</span>
              <input v-model="sowingOperator" data-testid="sowing-operator" placeholder="明天登记播种的人" />
            </label>
            <button class="btn primary" data-testid="sowing-submit" type="submit" :disabled="busy">
              {{ detail.sowing['已登记播种编号'] ? '补登/核对播种' : '登记播种' }}
            </button>
          </form>
          <p v-if="sowingMessage" class="success-text" data-testid="sowing-result">{{ sowingMessage }}</p>
          <p v-if="detail.sowing['已登记播种编号']" class="muted" data-testid="sowing-record-no">
            播种记录编号：<span class="mono">{{ detail.sowing['已登记播种编号'] }}</span>
          </p>
        </div>

        <div v-else-if="status === '已失效'" class="action-row column">
          <p class="gate-block" data-testid="void-banner">
            ⛔ 交接单已失效：{{ detail.handover['失效原因'] }}（{{ detail.handover['失效时间'] }}）。
            失效交接单不能登记播种，对应苗份已释放。
          </p>
        </div>
      </article>

      <!-- 失效原因弹层（内联） -->
      <div v-if="voidOpen" class="modal-backdrop" data-testid="void-modal" @click.self="voidOpen = false">
        <form class="modal" @submit.prevent="confirmVoid">
          <h3>令交接单 {{ no }} 失效</h3>
          <label class="create-field">
            <span>失效原因 *</span>
            <input v-model="voidReason" data-testid="void-reason" required placeholder="例如：交接信息有误 / 苗种退回" />
          </label>
          <div class="page-actions modal-actions">
            <button class="btn" type="button" @click="voidOpen = false">取消</button>
            <button class="btn danger" data-testid="void-confirm" type="submit" :disabled="busy">确认失效</button>
          </div>
        </form>
      </div>

      <article class="ho-card">
        <h3>状态流转时间线</h3>
        <ol class="timeline-list" data-testid="handover-timeline">
          <li v-for="(item, idx) in detail.timeline" :key="idx" class="timeline-item">
            <span class="timeline-dot" :class="dotClass(item.action)"></span>
            <div>
              <strong>{{ item.action }}</strong>
              <span class="muted"> · {{ item.at }} · {{ item.by || '系统' }}</span>
              <p class="timeline-detail">{{ item.detail }}</p>
            </div>
          </li>
        </ol>
      </article>

      <article v-if="detail.planting_records.length" class="ho-card">
        <h3>关联到地块的种植记录</h3>
        <div class="table-scroll">
          <table class="data-table compact" data-testid="planting-records-table">
            <thead>
              <tr><th>记录编号</th><th>操作类型</th><th>日期</th><th>操作人员</th>
                <th>种源登记编号</th><th>产地依据</th><th>来源</th></tr>
            </thead>
            <tbody>
              <tr v-for="c in detail.planting_records" :key="c.id ?? c['登记编号']">
                <td class="mono strong">{{ c['登记编号'] }}</td>
                <td>{{ c['操作类型'] }}</td>
                <td>{{ c['操作日期'] }}</td>
                <td>{{ c['操作人员'] }}</td>
                <td class="mono">{{ c['种源登记编号'] || c['种源编号'] }}</td>
                <td>{{ c['产地依据'] || c['产地'] }} <span class="muted">{{ c['产地依据版本'] }}</span></td>
                <td>{{ c['记录来源'] || '手工台账' }}</td>
              </tr>
            </tbody>
          </table>
        </div>
      </article>
    </template>
  </section>
</template>

<script setup lang="ts">
import { computed, onMounted, ref, watch } from 'vue'
import { useRoute } from 'vue-router'
import { handoverAction, loadHandover, registerSowing, type HandoverDetail } from '@/api/seed-board'

const route = useRoute()
const no = computed(() => String(route.params.no ?? ''))

const detail = ref<HandoverDetail | null>(null)
const loading = ref(false)
const busy = ref(false)
const loadError = ref('')
const actionMessage = ref('')
const actionError = ref('')
const sowingMessage = ref('')

const person = ref('')
const sowingDate = ref(new Date().toISOString().slice(0, 10))
const sowingOperator = ref('')
const voidOpen = ref(false)
const voidReason = ref('')

const status = computed(() => detail.value?.handover?.status ?? '')

const statusHint = computed(() => {
  switch (status.value) {
    case '待接手':
      return '交接单已创建，等待地块负责人接手；此刻苗源份额已被本单占用。'
    case '已接手':
      return '第一块地负责人已接手但尚未签收；供应员此刻的产地更正会在签收确认时冻结为有效依据。'
    case '已签收':
      return '地块台账已确认领取，种源编号、交接单与产地依据已写入地块种植记录，可登记播种。'
    case '已失效':
      return '交接单已失效，不能登记播种。'
    default:
      return ''
  }
})

const verdictClass = computed(() => {
  const applies = detail.value?.origin_check?.['更正适用于本次领用']
  if (applies === true) return 'verdict-yes'
  if (applies === false) return 'verdict-no'
  return 'verdict-pending'
})

function dotClass(action: string): string {
  if (action === '领取') return 'dot-claim'
  if (action === '接手') return 'dot-take'
  if (action.includes('签收')) return 'dot-sign'
  if (action === '失效') return 'dot-void'
  if (action === '登记播种') return 'dot-sow'
  return 'dot-default'
}

async function load() {
  loading.value = true
  loadError.value = ''
  try {
    detail.value = await loadHandover(no.value)
    person.value = detail.value.holder['地块负责人'] || detail.value.holder['接手人'] || ''
    sowingOperator.value = detail.value.handover['播种人'] || detail.value.holder['签收人'] || ''
  } catch (error) {
    detail.value = null
    loadError.value = error instanceof Error ? error.message : '交接单读取失败'
  } finally {
    loading.value = false
  }
}

async function doAction(action: 'take-over' | 'sign' | 'void', values: Record<string, string>) {
  actionMessage.value = ''
  actionError.value = ''
  busy.value = true
  try {
    const result = await handoverAction(no.value, action, values)
    if (!result.ok) {
      actionError.value = result.message
      return
    }
    actionMessage.value = result.message
    await load()
  } catch (error) {
    actionError.value = error instanceof Error ? error.message : '操作失败'
  } finally {
    busy.value = false
  }
}

function openVoid() {
  voidReason.value = ''
  voidOpen.value = true
}

async function confirmVoid() {
  if (!voidReason.value.trim()) {
    actionError.value = '请填写失效原因'
    return
  }
  voidOpen.value = false
  await doAction('void', { 失效原因: voidReason.value })
}

async function doSowing() {
  sowingMessage.value = ''
  actionError.value = ''
  busy.value = true
  try {
    const result = await registerSowing({
      领苗交接单号: no.value,
      播种日期: sowingDate.value,
      操作人员: sowingOperator.value,
    })
    if (!result.ok) {
      actionError.value = result.message
      return
    }
    sowingMessage.value = result.message
    await load()
  } catch (error) {
    actionError.value = error instanceof Error ? error.message : '播种登记失败'
  } finally {
    busy.value = false
  }
}

watch(no, () => {
  actionMessage.value = ''
  actionError.value = ''
  sowingMessage.value = ''
  voidOpen.value = false
  voidReason.value = ''
  void load()
})

onMounted(load)
</script>

<style scoped>
.ho-no { font-size: 0.72em; color: var(--brand); }
.ho-banner { display: flex; align-items: center; gap: 14px; background: #fff; border: 1px solid var(--border); border-radius: 10px; padding: 14px 18px; margin-bottom: 14px; }
.badge.big { font-size: 15px; padding: 5px 14px; }
.ho-banner-text { font-size: 13.5px; color: #344e40; line-height: 1.7; }
.ho-grid { display: grid; grid-template-columns: 1fr 1fr; gap: 16px; margin-bottom: 16px; }
.ho-card { background: #fff; border: 1px solid var(--border); border-radius: 10px; padding: 16px 18px; margin-bottom: 16px; }
.ho-card h3 { margin: 0 0 12px; font-size: 16px; color: #163e32; }
.ho-dl { display: grid; grid-template-columns: 130px 1fr; gap: 8px 12px; margin: 0; font-size: 13px; }
.ho-dl dt { color: var(--muted); }
.ho-dl dd { margin: 0; word-break: break-all; }
.basis-block { border: 1px dashed var(--border); border-radius: 8px; padding: 10px 12px; margin-bottom: 10px; background: #fafbfc; }
.basis-block.frozen { border-style: solid; border-color: #a9dcbd; background: #f4f9f2; }
.basis-block h4 { margin: 0 0 6px; font-size: 13px; color: #344e40; }
.basis-block p { margin: 4px 0; font-size: 13px; }
.verdict { border-radius: 8px; padding: 10px 12px; font-size: 13px; line-height: 1.7; margin-top: 6px; }
.verdict-yes { background: #e4f5ea; color: #166534; border: 1px solid #a9dcbd; }
.verdict-no { background: #fdecec; color: #b42318; border: 1px solid #f3c2c2; }
.verdict-pending { background: #fef3e2; color: #9a5b06; border: 1px solid #f0d3a3; }
.correction-details { margin-top: 10px; font-size: 13px; }
.correction-details summary { cursor: pointer; color: var(--brand); }
.data-table.compact th, .data-table.compact td { padding: 7px 8px; font-size: 12.5px; }
.action-row { display: flex; align-items: center; gap: 12px; flex-wrap: wrap; }
.action-row.column { flex-direction: column; align-items: stretch; }
.inline-field { display: flex; align-items: center; gap: 8px; font-size: 13px; }
.inline-field span { color: var(--muted); white-space: nowrap; }
.inline-field input { border: 1px solid #9eafa4; border-radius: 6px; padding: 8px 10px; font: inherit; min-width: 180px; }
.btn.danger { border-color: #e0a3a3; color: #b42318; background: #fff; }
.gate-ok { background: #e4f5ea; border: 1px solid #a9dcbd; color: #166534; border-radius: 8px; padding: 10px 12px; font-size: 13px; margin: 0 0 10px; line-height: 1.7; }
.gate-block { background: #fdecec; border: 1px solid #f3c2c2; color: #b42318; border-radius: 8px; padding: 12px; font-size: 13px; margin: 0; line-height: 1.7; }
.sowing-form { display: flex; gap: 12px; flex-wrap: wrap; align-items: flex-end; }
.modal-actions { justify-content: flex-end; margin-top: 12px; }
.success-text { background: #e4f5ea; border: 1px solid #a9dcbd; color: #166534; padding: 8px 12px; border-radius: 8px; font-size: 13px; margin-bottom: 12px; }
.timeline-list { list-style: none; margin: 0; padding: 0; }
.timeline-item { display: flex; gap: 12px; padding: 8px 0; border-bottom: 1px solid #f0f2f5; }
.timeline-dot { width: 10px; height: 10px; border-radius: 50%; background: #708c70; margin-top: 6px; flex-shrink: 0; }
.dot-claim { background: #1d4ed8; }
.dot-take { background: #d97706; }
.dot-sign { background: #16a34a; }
.dot-void { background: #dc2626; }
.dot-sow { background: #0f766e; }
.dot-default { background: #708c70; }
.timeline-item strong { font-size: 14px; }
.timeline-detail { margin: 4px 0 0; font-size: 12.5px; color: #475569; line-height: 1.6; }
@media (max-width: 900px) {
  .ho-grid { grid-template-columns: 1fr; }
}
</style>
