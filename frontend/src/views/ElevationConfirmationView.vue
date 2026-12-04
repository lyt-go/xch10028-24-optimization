<template>
  <section class="page elevation-page" data-module="elevation_confirmation">
    <header class="page-head">
      <div>
        <h2>剖面高程确认单</h2>
        <p class="page-desc">
          测绘高程与基准在同一份测点记录查看：点位签认即冻结原始读数，零点更正只追加基准版本，
          整组起点与各段高程、层厚均可从同一记录复算。
        </p>
      </div>
      <div class="page-actions">
        <button class="btn primary" data-testid="open-create" type="button" @click="openCreate">编制确认单</button>
        <button class="btn" type="button" @click="loadResurvey">待复测原点（{{ resurveyCount }}）</button>
      </div>
    </header>

    <div class="stat-row">
      <article class="stat-card">
        <span class="stat-label">确认单总数</span>
        <strong class="stat-value">{{ rows.length }}</strong>
      </article>
      <article class="stat-card">
        <span class="stat-label">复核中/待更正</span>
        <strong class="stat-value">{{ openCount }}</strong>
      </article>
      <article class="stat-card">
        <span class="stat-label">已结案</span>
        <strong class="stat-value">{{ closedCount }}</strong>
      </article>
    </div>

    <p class="status-legend">
      <span v-for="status in statuses" :key="status" class="legend-item">
        {{ status }}：{{ rows.filter((r) => r.status === status).length }}
      </span>
    </p>

    <form class="filter-bar" @submit.prevent="reload">
      <label class="filter-item">
        <span>确认单编号</span>
        <input v-model="filterCode" data-testid="filter-code" placeholder="按确认单编号检索" />
      </label>
      <label class="filter-item">
        <span>所属探方</span>
        <input v-model="filterTrench" data-testid="filter-trench" placeholder="按所属探方检索" />
      </label>
      <button class="btn" data-testid="query" type="submit">查询</button>
      <button class="btn ghost" data-testid="reset" type="button" @click="resetFilters">重置条件</button>
    </form>

    <div class="elev-layout">
      <!-- 左：确认单清单 -->
      <div class="table-scroll sheet-list">
        <table class="data-table">
          <thead>
            <tr>
              <th v-for="column in listFields" :key="column">{{ column }}</th>
              <th>当前状态</th>
            </tr>
          </thead>
          <tbody>
            <tr
              v-for="row in filteredRows"
              :key="String(row.id)"
              :data-testid="`row-${row.id}`"
              :class="{ active: selectedId === row.id }"
              @click="selectSheet(row.id)"
            >
              <td v-for="column in listFields" :key="column">{{ row[column] ?? '—' }}</td>
              <td>{{ row.status }}</td>
            </tr>
            <tr v-if="!filteredRows.length">
              <td :colspan="listFields.length + 1" class="empty-state">暂无确认单，可先编制</td>
            </tr>
          </tbody>
        </table>
      </div>

      <!-- 右：确认单详情与领域动作 -->
      <div v-if="detail" class="sheet-detail">
        <div class="detail-head">
          <h3>{{ detail.sheet.确认单编号 }} <small>{{ detail.sheet.剖面编号 }} · {{ detail.sheet.所属探方 }}</small></h3>
          <span class="sheet-status" :data-status="detail.sheet.status">{{ detail.sheet.status }}</span>
        </div>
        <p class="sheet-meta">
          关联测绘 {{ detail.sheet.关联测绘 || '—' }} ｜ 地层编号 {{ detail.sheet.地层编号 || '—' }} ｜
          现行基准 <strong>{{ detail.sheet.当前基准 }}</strong> ｜ 编制人 {{ detail.sheet.编制人 }}
        </p>

        <div class="action-bar">
          <button class="btn" type="button" @click="openForm('point')">点位签认</button>
          <button class="btn" type="button" @click="openForm('segment')">登记分段</button>
          <button class="btn" type="button" @click="openForm('verify')">分段层厚复核</button>
          <button class="btn primary" type="button" @click="openForm('correction')">补报高程/更正零点</button>
          <button class="btn" type="button" @click="doReopen">重新打开原单</button>
          <button class="btn" type="button" @click="loadRecompute">复算高程</button>
          <button class="btn" type="button" @click="loadAcceptance">验收回执</button>
          <button class="btn ghost" type="button" @click="doAccept">验收结案</button>
        </div>

        <!-- 基准版本 -->
        <section class="detail-section">
          <h4>基准版本（共同零点更正留痕，只追加不改写）</h4>
          <table class="data-table compact">
            <thead>
              <tr><th>版本号</th><th>基准名称</th><th>零点更正量(米)</th><th>启用日期</th><th>说明</th><th>现行</th></tr>
            </thead>
            <tbody>
              <tr v-for="v in detail.sheet.基准版本" :key="v.版本号">
                <td>{{ v.版本号 }}</td>
                <td>{{ v.基准名称 }}</td>
                <td>{{ v.零点更正量 }}</td>
                <td>{{ v.启用日期 }}</td>
                <td>{{ v.启用说明 }}</td>
                <td>{{ v.是否现行 ? '是' : '否' }}</td>
              </tr>
            </tbody>
          </table>
        </section>

        <!-- 测点记录 -->
        <section class="detail-section">
          <h4>测点记录（原始读数冻结，各版本高程分别复算）</h4>
          <table class="data-table compact">
            <thead>
              <tr><th>测点编号</th><th>角色</th><th>原始读数</th><th>签认基准</th><th>签认人/日期</th><th>各版本复算高程</th><th>待复测</th></tr>
            </thead>
            <tbody>
              <tr v-for="p in detail.sheet.测点记录" :key="p.测点编号">
                <td>{{ p.测点编号 }}</td>
                <td>{{ p.测点角色 }}</td>
                <td>{{ p.原始读数 }}</td>
                <td>{{ p.签认基准版本 }}</td>
                <td>{{ p.签认人 }} / {{ p.签认日期 }}</td>
                <td>
                  <span v-for="e in p.各版本高程" :key="e.版本号" class="elev-chip" :class="{ current: e.是否现行 }">
                    {{ e.版本号 }}: {{ e.复算高程 }}
                  </span>
                </td>
                <td>{{ p.待复测 ? '是' : '否' }}</td>
              </tr>
              <tr v-if="!detail.sheet.测点记录.length">
                <td colspan="7" class="empty-state">尚无签认测点</td>
              </tr>
            </tbody>
          </table>
        </section>

        <!-- 复核分段 -->
        <section class="detail-section">
          <h4>复核分段（层厚由同基准两测点高程差复算）</h4>
          <table class="data-table compact">
            <thead>
              <tr><th>分段</th><th>上界/下界测点</th><th>采用基准</th><th>状态</th><th>复算层厚</th><th>复核签名</th></tr>
            </thead>
            <tbody>
              <tr v-for="s in detail.sheet.复核分段" :key="s.分段编号">
                <td>{{ s.分段编号 }}</td>
                <td>{{ s.上界测点 }} / {{ s.下界测点 }}</td>
                <td>{{ s.采用基准版本 }}</td>
                <td>{{ s.分段状态 }}</td>
                <td>{{ s.复算层厚 ?? '—' }}</td>
                <td>{{ s.复核签名 ? `${s.复核签名}（${s.复核采用基准}）` : '—' }}</td>
              </tr>
              <tr v-if="!detail.sheet.复核分段.length">
                <td colspan="6" class="empty-state">尚无复核分段</td>
              </tr>
            </tbody>
          </table>
        </section>

        <!-- 复算结果 -->
        <section v-if="recompute" class="detail-section">
          <h4>复算结果</h4>
          <p class="formula">{{ recompute.复算公式 }}</p>
          <p v-if="recompute.整组起点" class="formula">
            整组起点 {{ recompute.整组起点.测点编号 }}：
            <span v-for="e in recompute.整组起点.各版本高程" :key="e.版本号" class="elev-chip" :class="{ current: e.是否现行 }">
              {{ e.版本号 }} = {{ e.复算高程 }}
            </span>
          </p>
        </section>

        <!-- 验收回执 -->
        <section v-if="acceptance" class="detail-section">
          <h4>验收回执（两组数据各能复算：{{ acceptance.两组数据可各自复算 ? '是' : '否' }}）</h4>
          <table class="data-table compact">
            <thead>
              <tr><th>分段</th><th>状态</th><th>可按整组旧测点继续复核</th><th>可交现场使用</th><th>重新签测责任方</th><th>依据基准</th><th>复算层厚</th></tr>
            </thead>
            <tbody>
              <tr v-for="v in acceptance.分段验收" :key="v.分段编号">
                <td>{{ v.分段编号 }}</td>
                <td>{{ v.分段状态 }}</td>
                <td :class="v.可按整组旧测点继续复核 ? 'ok' : 'no'">{{ v.可按整组旧测点继续复核 ? '可' : '否' }}</td>
                <td :class="v.可交现场使用 ? 'ok' : 'no'">{{ v.可交现场使用 ? '可' : '否' }}</td>
                <td>{{ v.重新签测责任方 }}</td>
                <td>{{ v.办理依据基准 }}</td>
                <td>{{ v.复算层厚 ?? '—' }}</td>
              </tr>
            </tbody>
          </table>
        </section>

        <!-- 待复测原点 -->
        <section v-if="resurveyTasks.length" class="detail-section">
          <h4>测绘人员待复测原点</h4>
          <table class="data-table compact">
            <thead>
              <tr><th>确认单</th><th>探方</th><th>测点</th><th>原始读数</th><th>现行基准复算高程</th><th>原签认人</th></tr>
            </thead>
            <tbody>
              <tr v-for="t in resurveyTasks" :key="`${t.确认单}-${t.测点编号}`">
                <td>{{ t.确认单 }}</td>
                <td>{{ t.所属探方 }}</td>
                <td>{{ t.测点编号 }}</td>
                <td>{{ t.原始读数 }}</td>
                <td>{{ t.现行基准复算高程 }}</td>
                <td>{{ t.原签认人 }}</td>
              </tr>
            </tbody>
          </table>
        </section>
      </div>
      <div v-else class="sheet-detail empty-detail">
        <p class="empty-state">请选择左侧确认单查看基准版本、测点记录、复核分段与验收回执</p>
      </div>
    </div>

    <footer class="page-foot">
      <span>共 {{ filteredRows.length }} 张确认单</span>
      <span v-if="message" :class="messageOk ? 'ok-text' : 'error-text'">{{ message }}</span>
    </footer>

    <!-- 统一弹窗表单 -->
    <div v-if="formKind" class="modal-backdrop" data-testid="sheet-modal">
      <form class="modal" @submit.prevent="submitForm">
        <h3>{{ formTitle }}</h3>
        <template v-if="formKind === 'create'">
          <label v-for="f in createFields" :key="f.key" class="create-field">
            <span>{{ f.label }}<em v-if="f.required">*</em></span>
            <input v-model="formValues[f.key]" :data-testid="`form-${f.key}`" :required="f.required" />
          </label>
        </template>
        <template v-else-if="formKind === 'point'">
          <label class="create-field"><span>测点编号<em>*</em></span><input v-model="formValues.测点编号" required /></label>
          <label class="create-field"><span>原始读数<em>*</em></span><input v-model="formValues.原始读数" type="number" step="0.001" required /></label>
          <label class="create-field"><span>签认人<em>*</em></span><input v-model="formValues.签认人" required /></label>
          <label class="create-field"><span>测点角色</span><input v-model="formValues.测点角色" placeholder="剖面控制点" /></label>
        </template>
        <template v-else-if="formKind === 'segment'">
          <label class="create-field"><span>分段编号<em>*</em></span><input v-model="formValues.分段编号" required /></label>
          <label class="create-field"><span>上界测点<em>*</em></span><input v-model="formValues.上界测点" required /></label>
          <label class="create-field"><span>下界测点<em>*</em></span><input v-model="formValues.下界测点" required /></label>
        </template>
        <template v-else-if="formKind === 'verify'">
          <label class="create-field"><span>分段编号<em>*</em></span><input v-model="formValues.分段编号" required /></label>
          <label class="create-field"><span>复核人<em>*</em></span><input v-model="formValues.复核人" required /></label>
        </template>
        <template v-else-if="formKind === 'correction'">
          <label class="create-field"><span>新版本号<em>*</em></span><input v-model="formValues.新版本号" placeholder="BM-V2" required /></label>
          <label class="create-field"><span>零点更正量(米)<em>*</em></span><input v-model="formValues.零点更正量" type="number" step="0.001" required /></label>
          <label class="create-field"><span>基准名称</span><input v-model="formValues.基准名称" placeholder="补报高程基准" /></label>
          <label class="create-field"><span>启用说明</span><input v-model="formValues.启用说明" /></label>
        </template>
        <div class="page-actions">
          <button class="btn" type="button" @click="formKind = ''">取消</button>
          <button class="btn primary" data-testid="submit-form" type="submit">确认提交</button>
        </div>
      </form>
    </div>
  </section>
</template>

<script setup lang="ts">
import { computed, onMounted, ref } from 'vue'
import {
  acceptElevationSheet,
  addElevationSegment,
  fetchElevationAcceptance,
  fetchElevationRecompute,
  fetchElevationSheet,
  fetchResurveyTasks,
  listEntries,
  openElevationSheet,
  reopenElevationSheet,
  signElevationPoint,
  submitElevationCorrection,
  verifyElevationSegment,
  type SheetActionResult,
} from '@/api/backend-service'
import type { EntryRow } from '@/data/types'

type FormKind = '' | 'create' | 'point' | 'segment' | 'verify' | 'correction'
type AnyRecord = Record<string, any>

const listFields = ['确认单编号', '所属探方', '剖面编号', '关联测绘', '地层编号', '当前基准', '编制人', '备注说明']
const statuses = ['待签认', '复核中', '待更正', '已结案']

const rows = ref<EntryRow[]>([])
const selectedId = ref<number | null>(null)
const detail = ref<{ ok: boolean; sheet: AnyRecord } | null>(null)
const recompute = ref<AnyRecord | null>(null)
const acceptance = ref<AnyRecord | null>(null)
const resurveyTasks = ref<AnyRecord[]>([])
const resurveyCount = ref(0)
const filterCode = ref('')
const filterTrench = ref('')
const message = ref('')
const messageOk = ref(true)

const formKind = ref<FormKind>('')
const formValues = ref<Record<string, string>>({})

const createFields = [
  { key: '确认单编号', label: '确认单编号', required: true },
  { key: '所属探方', label: '所属探方', required: true },
  { key: '剖面编号', label: '剖面编号', required: true },
  { key: '编制人', label: '编制人', required: true },
  { key: '关联测绘', label: '关联测绘（如 SURV-116）', required: false },
  { key: '地层编号', label: '地层编号（如 STRA-1116）', required: false },
  { key: '起点测点编号', label: '整组起点测点编号', required: false },
  { key: '起点原始读数', label: '起点原始读数', required: false },
  { key: '备注说明', label: '备注说明', required: false },
]

const formTitle = computed(() => ({
  create: '编制剖面高程确认单',
  point: '点位签认（原始读数将冻结）',
  segment: '登记复核分段',
  verify: '分段层厚复核',
  correction: '补报高程／更正共同零点',
  '': '',
}[formKind.value]))

const filteredRows = computed(() =>
  rows.value.filter((r) =>
    (!filterCode.value || String(r.确认单编号 ?? '').includes(filterCode.value))
    && (!filterTrench.value || String(r.所属探方 ?? '').includes(filterTrench.value)),
  ),
)
const openCount = computed(() => rows.value.filter((r) => r.status === '复核中' || r.status === '待更正').length)
const closedCount = computed(() => rows.value.filter((r) => r.status === '已结案').length)

function notify(ok: boolean, text: string) {
  messageOk.value = ok
  message.value = text
}

async function reload() {
  const payload = await listEntries('elevation_confirmation')
  rows.value = payload.items
  if (selectedId.value === null && rows.value.length) {
    await selectSheet(rows.value[0].id)
  }
}

function resetFilters() {
  filterCode.value = ''
  filterTrench.value = ''
}

async function selectSheet(id: number) {
  selectedId.value = id
  recompute.value = null
  acceptance.value = null
  const data = await fetchElevationSheet(id)
  detail.value = data
}

function openCreate() {
  formKind.value = 'create'
  formValues.value = Object.fromEntries(createFields.map((f) => [f.key, '']))
}

function openForm(kind: Exclude<FormKind, '' | 'create'>) {
  if (selectedId.value === null) {
    notify(false, '请先选择一张确认单')
    return
  }
  formKind.value = kind
  formValues.value = {}
}

async function submitForm() {
  const kind = formKind.value
  const id = selectedId.value
  let result: SheetActionResult
  try {
    if (kind === 'create') {
      result = await openElevationSheet(formValues.value)
    } else if (id === null) {
      notify(false, '请先选择一张确认单')
      return
    } else if (kind === 'point') {
      result = await signElevationPoint(id, formValues.value)
    } else if (kind === 'segment') {
      result = await addElevationSegment(id, formValues.value)
    } else if (kind === 'verify') {
      result = await verifyElevationSegment(id, formValues.value)
    } else if (kind === 'correction') {
      result = await submitElevationCorrection(id, formValues.value)
    } else {
      return
    }
  } catch (error) {
    notify(false, error instanceof Error ? error.message : '操作失败')
    return
  }
  notify(result.ok, result.message)
  if (result.ok) {
    formKind.value = ''
    await reload()
    if (id !== null) await selectSheet(id)
  }
}

async function doReopen() {
  if (selectedId.value === null) return
  const result = await reopenElevationSheet(selectedId.value)
  notify(result.ok, result.message)
  if (result.ok) await selectSheet(selectedId.value)
}

async function loadRecompute() {
  if (selectedId.value === null) return
  recompute.value = await fetchElevationRecompute(selectedId.value)
  notify(true, '已从同一份测点记录复算全部基准版本下的高程与层厚')
}

async function loadAcceptance() {
  if (selectedId.value === null) return
  acceptance.value = await fetchElevationAcceptance(selectedId.value)
  notify(true, '验收回执已生成')
}

async function doAccept() {
  if (selectedId.value === null) return
  const result = await acceptElevationSheet(selectedId.value)
  notify(result.ok, result.message)
  if (result.ok) {
    await reload()
    await selectSheet(selectedId.value)
  }
}

async function loadResurvey() {
  const data = await fetchResurveyTasks()
  resurveyTasks.value = data.tasks
  resurveyCount.value = data.count
  notify(true, `测绘人员可领取 ${data.count} 个待复测原点`)
}

onMounted(() => {
  void reload()
  void loadResurvey()
})
</script>

<style scoped>
.elev-layout { display: grid; grid-template-columns: minmax(360px, 1fr) minmax(480px, 1.4fr); gap: 16px; align-items: start; }
.sheet-list { max-height: 70vh; overflow: auto; }
.sheet-list tr { cursor: pointer; }
.sheet-list tr.active { background: #e3f2fd; }
.sheet-detail { border: 1px solid #e0e0e0; border-radius: 8px; padding: 16px; background: #fff; max-height: 78vh; overflow: auto; }
.empty-detail { display: flex; align-items: center; justify-content: center; min-height: 200px; }
.detail-head { display: flex; justify-content: space-between; align-items: center; gap: 12px; }
.detail-head h3 { margin: 0; font-size: 16px; }
.detail-head small { font-weight: 400; color: #777; margin-left: 6px; }
.sheet-status { padding: 2px 10px; border-radius: 999px; background: #fff3e0; color: #e65100; font-size: 12px; white-space: nowrap; }
.sheet-status[data-status='已结案'] { background: #e8f5e9; color: #2e7d32; }
.sheet-meta { font-size: 12px; color: #666; margin: 8px 0; }
.action-bar { display: flex; flex-wrap: wrap; gap: 8px; margin: 10px 0 14px; }
.detail-section { margin-top: 14px; }
.detail-section h4 { margin: 0 0 6px; font-size: 13px; color: #37474f; }
.data-table.compact { font-size: 12px; }
.data-table.compact th, .data-table.compact td { padding: 6px 8px; }
.elev-chip { display: inline-block; margin: 1px 4px 1px 0; padding: 1px 6px; border-radius: 4px; background: #eceff1; font-size: 11px; }
.elev-chip.current { background: #e3f2fd; color: #1565c0; font-weight: 700; }
.formula { font-size: 12px; color: #455a64; margin: 4px 0; }
.ok { color: #2e7d32; font-weight: 700; }
.no { color: #c62828; font-weight: 700; }
.ok-text { color: #2e7d32; }
.error-text { color: #c62828; }
.create-field em { color: #c62828; font-style: normal; margin-left: 2px; }
@media (max-width: 1100px) { .elev-layout { grid-template-columns: 1fr; } }
</style>
