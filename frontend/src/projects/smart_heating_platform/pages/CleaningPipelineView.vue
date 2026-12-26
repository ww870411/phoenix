<template>
  <div class="shp-pipeline-root">
    <AppHeader />
    <main class="shp-main container">
      <Breadcrumbs :items="breadcrumbItems" />

      <!-- 顶栏控制区 -->
      <header class="card elevated topbar">
        <div class="topbar-info">
          <div class="title-row">
            <h2>数据清洗与过滤/拦截透视</h2>
            <span class="scope-chip" v-if="currentEntity">{{ currentEntity.time_scope_label }}</span>
          </div>
          <p class="subtitle">
            按「S 数据源 → L0 拦截 → L1/L2 过滤 → G 增益补全（适用主体）→ R 结果」逐层分工呈现；点击任意指标数字、规则项或卡片即可下钻核对名单。
          </p>
        </div>
        <div class="topbar-actions">
          <button class="btn secondary btn-sm" type="button" @click="goBackPages">
            ⬅️ 返回
          </button>
          <DateStepPicker v-model="selectedDate" aria-label="选择透视日期" @change="loadPipeline" />
          <select v-model="selectedPeriod" class="ctrl-input" aria-label="选择统计口径与时段" @change="loadPipeline">
            <option value="day:net">全天汇总（最终出数）</option>
            <option value="day:strict">全天严查（任一小时出错即计）</option>
            <option v-for="h in 24" :key="h - 1" :value="`hour:${h - 1}`">
              {{ String(h - 1).padStart(2, '0') }}:00 单小时
            </option>
          </select>
          <button class="btn primary btn-sm" type="button" :disabled="loading" @click="loadPipeline">
            {{ loading ? '加载中…' : '🔄 刷新' }}
          </button>
        </div>
      </header>

      <div v-if="errorMsg" class="notice-banner err">{{ errorMsg }}</div>

      <!-- 主体类型切换卡片 -->
      <section class="entity-tabs" aria-label="主体类别切换">
        <button
          v-for="tab in entityTabs"
          :key="tab.key"
          type="button"
          :class="['card elevated entity-tab', { active: activeEntity === tab.key }]"
          @click="selectEntity(tab.key)"
        >
          <div class="et-row">
            <span class="et-name"><span class="et-icon">{{ tab.icon }}</span>{{ tab.label }}</span>
            <span class="et-count">{{ entityCountBadge(tab.key) }}</span>
          </div>
          <span class="et-sub">{{ tab.desc }}</span>
        </button>
      </section>

      <template v-if="currentEntity">
        <!-- 口径与清洗前后总账对比条 -->
        <section class="card elevated ledger-bar">
          <div v-if="currentEntity.retention_banner" class="retention-note">
            ⏳ {{ currentEntity.retention_banner }}
          </div>
          <div class="ledger-numbers">
            <div class="ledger-item">
              <span class="l-label">实收 / 应采覆盖</span>
              <strong class="l-val">
                {{ currentEntity.summary?.total_present ?? 0 }} <small>/ {{ currentEntity.summary?.total_expected ?? 0 }}</small>
              </strong>
            </div>
            <template v-if="activeEntity !== 'temp_device'">
              <div class="ledger-item">
                <span class="l-label">
                  {{ activeEntity === 'merchant' ? '原始瞬时参考累计' : '清洗前原值总量' }}
                </span>
                <strong class="l-val mono">
                  {{ fmtNum(currentEntity.summary?.raw_heat_total_gj) }} <small>GJ</small>
                </strong>
              </div>
              <div class="ledger-item">
                <span class="l-label">清洗后正式报表总量</span>
                <strong class="l-val mono text-ok">
                  {{ fmtNum(currentEntity.summary?.clean_heat_total_gj) }} <small>GJ</small>
                </strong>
              </div>
              <div class="ledger-item">
                <span class="l-label">净修正差值 (净-原)</span>
                <strong
                  :class="[
                    'l-val mono',
                    (currentEntity.summary?.heat_diff_gj || 0) < 0 ? 'text-warn' : 'text-info',
                  ]"
                >
                  {{ fmtSignedNum(currentEntity.summary?.heat_diff_gj) }} <small>GJ</small>
                </strong>
              </div>
            </template>
            <template v-else>
              <div class="ledger-item">
                <span class="l-label">清洗前平均室温</span>
                <strong class="l-val mono">
                  {{ fmtNum(currentEntity.summary?.raw_avg_temp) }} <small>℃</small>
                </strong>
              </div>
              <div class="ledger-item">
                <span class="l-label">清洗后有效均温</span>
                <strong class="l-val mono text-ok">
                  {{ fmtNum(currentEntity.summary?.clean_avg_temp) }} <small>℃</small>
                </strong>
              </div>
              <div class="ledger-item">
                <span class="l-label">有效参与户数</span>
                <strong class="l-val">{{ currentEntity.summary?.valid_count ?? 0 }} <small>户</small></strong>
              </div>
            </template>
            <div class="ledger-item">
              <span class="l-label">记录异常工单</span>
              <strong class="l-val text-err">{{ currentEntity.summary?.ticket_count ?? 0 }} <small>条</small></strong>
            </div>
          </div>
        </section>

        <!-- 可视化过滤流水线流程图：横向六层流转漏斗 -->
        <section class="card elevated pipeline-board" aria-label="数据清洗流水线">
          <div class="board-head">
            <div class="board-title-wrap">
              <h3>{{ currentEntity.title }} · {{ stageCountLabel }}数据流转漏斗</h3>
              <div class="role-legend">
                <span class="leg-dot"><i class="dot-c is-source"></i>S 数据源</span>
                <span class="leg-dot"><i class="dot-c is-intercept"></i>L0 拦截</span>
                <span class="leg-dot"><i class="dot-c is-filter"></i>L1~L2 过滤</span>
                <span v-if="hasGainStage" class="leg-dot"><i class="dot-c is-gain"></i>G 增益(+)</span>
                <span class="leg-dot"><i class="dot-c is-result"></i>R 结果</span>
              </div>
            </div>
            <span class="board-tip">横向依次过层，点击任意指标数字、规则或层级卡片即可下钻核对名单</span>
          </div>

          <div class="pipeline-flow">
            <template v-for="(stage, idx) in currentEntity.stages" :key="stage.stage_id">
              <article
                :class="[
                  'stage-node',
                  `role-${stage.role || 'source'}`,
                  `accent-${stage.accent || 'slate'}`,
                  { selected: selectedStageId === stage.stage_id },
                ]"
                @click="selectStage(stage)"
              >
                <div class="stage-head">
                  <span :class="['step-num', `badge-${stage.role || 'source'}`]">{{ stage.step_no }}</span>
                  <div class="stage-head-text">
                    <div class="stage-title-line">
                      <strong class="stage-title">{{ stage.title }}</strong>
                      <span :class="['role-tag', `tag-${stage.role || 'source'}`]">{{ stage.role_label }}</span>
                    </div>
                    <div class="stage-sub" :title="stage.subtitle">{{ stage.subtitle }}</div>
                  </div>
                </div>

                <!-- 逐层指标剩余追踪漏斗（横向各卡逐行对齐，每行数字均可点击下钻） -->
                <div v-if="stage.metric_tracker && stage.metric_tracker.length" class="tracker-list">
                  <button
                    v-for="mt in stage.metric_tracker"
                    :key="mt.key"
                    type="button"
                    :disabled="!mt.inspector"
                    :class="[
                      'tracker-row',
                      {
                        'is-clickable': Boolean(mt.inspector),
                        'is-final': stage.role === 'result',
                        active: Boolean(mt.inspector && selectedRule?.rule_id === mt.inspector.rule_id),
                      },
                    ]"
                    :title="mt.inspector ? `点击查看「${mt.label}」经 ${stage.step_no} 层作用后的全部主体结果` : undefined"
                    @click.stop="selectMetric(stage, mt)"
                  >
                    <span class="tk-label">{{ mt.label }}</span>
                    <span class="tk-nums">
                      <span v-if="mt.deducted > 0" class="tk-delta tk-delta-loss">-{{ mt.deducted }}</span>
                      <span v-if="mt.gained > 0" class="tk-delta tk-delta-gain">+{{ mt.gained }}</span>
                      <span v-if="mt.rescued > 0" class="tk-delta tk-delta-rescue">{{ mt.rescue_label || '补全' }} {{ mt.rescued }}</span>
                      <strong class="tk-rem">{{ mt.remaining }}</strong>
                      <span v-if="mt.inspector" class="tk-arrow" aria-hidden="true">›</span>
                    </span>
                  </button>
                </div>

                <div v-if="stage.rules && stage.rules.length" class="stage-rules">
                  <button
                    v-for="rule in stage.rules"
                    :key="rule.rule_id"
                    type="button"
                    :title="rule.title"
                    :class="[
                      'rule-pill',
                      rule.status === 'triggered' ? 'is-triggered' : 'is-standby',
                      { active: selectedRule?.rule_id === rule.rule_id },
                    ]"
                    @click.stop="selectRule(stage, rule)"
                  >
                    <span class="rp-left">
                      <i :class="['rp-dot', rule.status === 'triggered' ? 'dot-hit' : 'dot-ok']"></i>
                      <span class="rp-title">{{ rule.title }}</span>
                    </span>
                    <span class="rp-badge">{{ rule.hit_entities_count }}</span>
                  </button>
                </div>
                <div v-else-if="stage.stage_inspector" class="stage-rules">
                  <button
                    type="button"
                    :class="[
                      'rule-pill',
                      'stage-inspector-btn',
                      stage.role === 'source' ? 'is-source' : 'is-result',
                      { active: selectedRule?.rule_id === stage.stage_inspector.rule_id },
                    ]"
                    @click.stop="selectRule(stage, stage.stage_inspector)"
                  >
                    <span class="rp-left">
                      <i :class="['rp-dot', stage.role === 'source' ? 'dot-src' : 'dot-ok']"></i>
                      <span class="rp-title">{{ stage.stage_inspector.badge_label }}</span>
                    </span>
                    <span class="rp-badge">{{ stage.stage_inspector.hit_entities_count }}</span>
                  </button>
                </div>
              </article>

              <div
                v-if="idx < currentEntity.stages.length - 1"
                class="flow-arrow"
                aria-hidden="true"
              >
                <span class="arrow-desktop">→</span>
                <span class="arrow-mobile">↓</span>
              </div>
            </template>
          </div>
        </section>

        <!-- 下钻详情面板：规则原理 + 真实 raw -> clean 对照明细 -->
        <section v-if="selectedRule" class="card elevated inspector-panel">
          <div class="inspector-head">
            <div>
              <div class="insp-title-row">
                <span
                  :class="[
                    'insp-state',
                    selectedRule.status === 'inspector'
                      ? 'inspector'
                      : selectedRule.status === 'triggered'
                        ? 'triggered'
                        : 'standby',
                  ]"
                >
                  {{
                    selectedRule.status === 'inspector'
                      ? `台账共 ${selectedRule.hit_records_count} 条主体记录`
                      : selectedRule.status === 'triggered'
                        ? `本次命中 ${selectedRule.hit_entities_count} 个主体 / ${selectedRule.hit_records_count} 条记录`
                        : '本次 0 命中 · 规则正常把关中'
                  }}
                </span>
                <h3>{{ selectedRule.title }}</h3>
                <span class="owner-chip">{{ selectedRule.owner_label }}</span>
              </div>
              <p class="insp-desc">
                <strong>{{ selectedRule.status === 'inspector' ? '清单口径说明：' : '过滤判定逻辑：' }}</strong>{{ selectedRule.plain_rule }}
              </p>
              <p class="insp-strategy">
                <strong>{{ selectedRule.status === 'inspector' ? '流向与用途：' : '系统处置动作：' }}</strong>{{ selectedRule.strategy }}
              </p>
            </div>
            <div class="insp-search">
              <input
                v-model="sampleKeyword"
                type="search"
                class="ctrl-input search-input"
                placeholder="搜索站点/商户名称或原值…"
              />
            </div>
          </div>

          <template v-if="filteredSamples.length">
            <div class="table-wrap">
              <table class="data-table">
                <thead>
                  <tr>
                    <th>主体名称</th>
                    <th>发生时段/维度</th>
                    <th>{{ selectedRule.col_raw_title || '清洗前原值 / 现场快照' }}</th>
                    <th>{{ selectedRule.col_clean_title || '清洗后结果 / 采取动作' }}</th>
                    <th>详细说明</th>
                  </tr>
                </thead>
                <tbody>
                  <tr v-for="(item, i) in filteredSamples" :key="`${item.entity_id}-${item.biz_hour}-${i}`">
                    <td class="col-name">{{ item.entity_name }}</td>
                    <td class="mono col-hour">{{ item.biz_hour }}</td>
                    <td class="col-raw">{{ item.raw_text }}</td>
                    <td class="col-clean">{{ item.clean_text }}</td>
                    <td class="col-note">{{ item.note }}</td>
                  </tr>
                </tbody>
              </table>
            </div>
            <p v-if="selectedRule.truncated" class="truncate-tip">
              仅展示前 {{ selectedRule.limit || 50 }} 条代表性记录（共 {{ selectedRule.hit_records_count }} 条），完整逐小时清单可前往「异常数据监测」导出 Excel。
            </p>
          </template>
          <div v-else class="empty-samples">
            <span v-if="sampleKeyword.trim()">未找到匹配「{{ sampleKeyword }}」的命中记录。</span>
            <span v-else>
              在当前查看范围（{{ currentEntity.time_scope_label }}）内没有触发这条规则，说明源站这项数据目前正常，该规则仍在自动把关中。
            </span>
          </div>
        </section>
      </template>
    </main>
  </div>
</template>

<script setup>
import AppHeader from '../../daily_report_25_26/components/AppHeader.vue'
import Breadcrumbs from '../../daily_report_25_26/components/Breadcrumbs.vue'
import DateStepPicker from '../components/DateStepPicker.vue'
import { computed, onMounted, ref } from 'vue'
import { useRouter } from 'vue-router'
import { fetchCleaningPipeline } from '../services/api'

const router = useRouter()

function todayIso() {
  const d = new Date()
  return `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, '0')}-${String(d.getDate()).padStart(2, '0')}`
}

const selectedDate = ref(todayIso())
const selectedPeriod = ref('day:net')
const loading = ref(false)
const errorMsg = ref('')
const pipelineData = ref(null)
const activeEntity = ref('station')
const selectedStageId = ref('')
const selectedRule = ref(null)
const sampleKeyword = ref('')

const entityTabs = [
  { key: 'station', label: '换热站', icon: '🏭', desc: '表底插值、倍率、降级积分与零耗热' },
  { key: 'merchant', label: '商业用户', icon: '🏢', desc: '测试户剔除、蒸汽÷1000、温压倒挂' },
  { key: 'upstream', label: '热源 / 首站 / 网口', icon: '🔥', desc: '累计寄存器隔离、±1e9防爆、汽水越限' },
  { key: 'temp_device', label: '居民室温', icon: '🌡️', desc: '未入账剔除、>7天僵尸户、越限剔除' },
]

const breadcrumbItems = computed(() => [
  { label: '项目选择', to: '/projects' },
  { label: '智慧供热管理平台数智分析与辅助决策系统', to: '/projects/smart_heating_platform/pages' },
  { label: '数据清洗与过滤透视', to: null },
])

const currentEntity = computed(() => pipelineData.value?.entities?.[activeEntity.value] || null)
const hasGainStage = computed(() => (currentEntity.value?.stages || []).some((s) => s.role === 'gain'))
const stageCountLabel = computed(() => {
  const n = currentEntity.value?.stages?.length || 0
  return n === 5 ? '五层' : n === 6 ? '六层' : `${n}层`
})

const filteredSamples = computed(() => {
  const list = selectedRule.value?.samples || []
  const kw = sampleKeyword.value.trim().toLowerCase()
  if (!kw) return list
  return list.filter((item) =>
    `${item.entity_name} ${item.biz_hour} ${item.raw_text} ${item.clean_text} ${item.note}`.toLowerCase().includes(kw),
  )
})

function goBackPages() {
  router.push('/projects/smart_heating_platform/pages')
}

function fmtNum(val) {
  if (val === null || val === undefined || Number.isNaN(Number(val))) return '-'
  return Number(val).toLocaleString('zh-CN', { maximumFractionDigits: 2 })
}

function fmtSignedNum(val) {
  if (val === null || val === undefined || Number.isNaN(Number(val))) return '-'
  const num = Number(val)
  const prefix = num > 0 ? '+' : ''
  return `${prefix}${num.toLocaleString('zh-CN', { maximumFractionDigits: 2 })}`
}

function entityCountBadge(key) {
  const ent = pipelineData.value?.entities?.[key]
  if (!ent) return '—'
  const cnt = ent.stages?.reduce(
    (sum, st) => sum + (st.rules || []).reduce((s2, r) => s2 + (r.hit_entities_count || 0), 0),
    0,
  ) || 0
  return String(cnt)
}

function pickDefaultRule(ent) {
  if (!ent || !Array.isArray(ent.stages)) {
    selectedStageId.value = ''
    selectedRule.value = null
    return
  }
  for (const st of ent.stages) {
    const hitRule = (st.rules || []).find((r) => r.status === 'triggered')
    if (hitRule) {
      selectedStageId.value = st.stage_id
      selectedRule.value = hitRule
      return
    }
  }
  for (const st of ent.stages) {
    if (st.rules && st.rules.length) {
      selectedStageId.value = st.stage_id
      selectedRule.value = st.rules[0]
      return
    }
  }
  selectedStageId.value = ent.stages[0]?.stage_id || ''
  selectedRule.value = null
}

function selectEntity(key) {
  activeEntity.value = key
  sampleKeyword.value = ''
  pickDefaultRule(pipelineData.value?.entities?.[key] || null)
}

function selectStage(stage) {
  selectedStageId.value = stage.stage_id
  if (stage.rules && stage.rules.length) {
    const keepCurrent = stage.rules.find((r) => r.rule_id === selectedRule.value?.rule_id)
    if (!keepCurrent) {
      selectedRule.value = stage.rules.find((r) => r.status === 'triggered') || stage.rules[0]
      sampleKeyword.value = ''
    }
  } else if (stage.stage_inspector) {
    selectedRule.value = stage.stage_inspector
    sampleKeyword.value = ''
  }
}

function selectRule(stage, rule) {
  selectedStageId.value = stage.stage_id
  selectedRule.value = rule
  sampleKeyword.value = ''
}

function selectMetric(stage, metric) {
  if (!metric?.inspector) return
  selectedStageId.value = stage.stage_id
  selectedRule.value = metric.inspector
  sampleKeyword.value = ''
}

async function loadPipeline() {
  loading.value = true
  errorMsg.value = ''
  try {
    const params = { date: selectedDate.value }
    if (selectedPeriod.value.startsWith('hour:')) {
      params.hour = Number(selectedPeriod.value.slice(5))
    } else {
      params.day_mode = selectedPeriod.value === 'day:strict' ? 'strict' : 'net'
    }
    const res = await fetchCleaningPipeline(params)
    pipelineData.value = res?.data || null
    pickDefaultRule(pipelineData.value?.entities?.[activeEntity.value] || null)
  } catch (err) {
    errorMsg.value = err instanceof Error ? err.message : '加载数据清洗流水线失败'
  } finally {
    loading.value = false
  }
}

onMounted(() => {
  loadPipeline()
})
</script>

<style scoped>
.shp-pipeline-root {
  min-height: 100vh;
  background: #f1f5f9;
}

.shp-main {
  width: 100%;
  max-width: min(1580px, calc(100vw - 32px));
  padding-top: 16px;
  padding-bottom: 40px;
  display: flex;
  flex-direction: column;
  gap: 14px;
}

.card.elevated {
  background: #ffffff;
  border: 1px solid #e2e8f0;
  border-radius: 12px;
  box-shadow: 0 2px 8px rgba(15, 23, 42, 0.04);
}

.topbar {
  padding: 16px 20px;
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 16px;
  flex-wrap: wrap;
}

.title-row {
  display: flex;
  align-items: center;
  gap: 10px;
  flex-wrap: wrap;
}

.title-row h2 {
  margin: 0;
  font-size: 20px;
  color: #0f172a;
}

.scope-chip {
  background: #f1f5f9;
  color: #475569;
  border: 1px solid #e2e8f0;
  border-radius: 6px;
  padding: 2px 9px;
  font-size: 12px;
  font-weight: 500;
}

.subtitle {
  margin: 6px 0 0;
  color: #64748b;
  font-size: 13px;
  line-height: 1.5;
}

.topbar-actions {
  display: flex;
  align-items: center;
  gap: 8px;
  flex-wrap: wrap;
}

.ctrl-input {
  height: 34px;
  padding: 0 10px;
  border: 1px solid #cbd5e1;
  border-radius: 8px;
  background: #fff;
  color: #0f172a;
  font-size: 13px;
}

.btn {
  border-radius: 8px;
  padding: 7px 14px;
  font-size: 13px;
  font-weight: 600;
  cursor: pointer;
  border: 1px solid transparent;
  transition: all 0.15s ease;
}

.btn.btn-sm {
  padding: 6px 12px;
}

.btn.primary {
  background: #1d4ed8;
  color: #fff;
}

.btn.primary:hover:not(:disabled) {
  background: #1e40af;
}

.btn.secondary {
  background: #f8fafc;
  color: #334155;
  border-color: #cbd5e1;
}

.btn.secondary:hover:not(:disabled) {
  background: #f1f5f9;
}

.btn:disabled {
  opacity: 0.6;
  cursor: not-allowed;
}

.notice-banner.err {
  background: #fef2f2;
  color: #991b1b;
  border: 1px solid #fecaca;
  border-radius: 10px;
  padding: 10px 14px;
  font-size: 13px;
}

.entity-tabs {
  display: grid;
  grid-template-columns: repeat(4, minmax(0, 1fr));
  gap: 12px;
}

.entity-tab {
  text-align: left;
  padding: 12px 14px;
  cursor: pointer;
  display: flex;
  flex-direction: column;
  gap: 5px;
  transition: border-color 0.15s ease, box-shadow 0.15s ease, transform 0.15s ease;
}

.entity-tab:hover {
  border-color: #93c5fd;
  transform: translateY(-1px);
}

.entity-tab.active {
  border-color: #2563eb;
  background: #f8fbff;
  box-shadow: 0 2px 10px rgba(37, 99, 235, 0.1);
}

.et-row {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 8px;
}

.et-name {
  display: inline-flex;
  align-items: center;
  gap: 6px;
  font-size: 14px;
  font-weight: 600;
  color: #0f172a;
}

.et-icon {
  font-size: 16px;
  line-height: 1;
}

.et-count {
  min-width: 24px;
  text-align: center;
  font-size: 11.5px;
  font-weight: 700;
  padding: 2px 8px;
  border-radius: 999px;
  background: #f1f5f9;
  color: #475569;
}

.entity-tab.active .et-count {
  background: #dbeafe;
  color: #1d4ed8;
}

.et-sub {
  font-size: 12px;
  color: #64748b;
  line-height: 1.4;
}

.ledger-bar {
  padding: 12px 16px;
  display: flex;
  flex-direction: column;
  gap: 10px;
}

.retention-note {
  font-size: 12.5px;
  color: #92400e;
  background: #fffbeb;
  border: 1px solid #fde68a;
  padding: 5px 10px;
  border-radius: 6px;
}

.ledger-numbers {
  display: grid;
  grid-template-columns: repeat(auto-fit, minmax(150px, 1fr));
  gap: 10px;
}

.ledger-item {
  background: #f8fafc;
  border: 1px solid #e2e8f0;
  border-radius: 8px;
  padding: 9px 12px;
  display: flex;
  flex-direction: column;
  gap: 3px;
}

.l-label {
  font-size: 11.5px;
  color: #64748b;
}

.l-val {
  font-size: 16px;
  color: #0f172a;
}

.l-val small {
  font-size: 12px;
  font-weight: 500;
  color: #64748b;
}

.mono {
  font-family: ui-monospace, SFMono-Regular, Menlo, Monaco, Consolas, monospace;
}

.text-ok { color: #059669; }
.text-warn { color: #d97706; }
.text-info { color: #2563eb; }
.text-err { color: #dc2626; }

.pipeline-board {
  padding: 16px 18px;
  display: flex;
  flex-direction: column;
  gap: 14px;
}

.board-head {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 12px;
  flex-wrap: wrap;
}

.board-title-wrap {
  display: flex;
  align-items: center;
  gap: 14px;
  flex-wrap: wrap;
}

.board-head h3 {
  margin: 0;
  font-size: 16px;
  color: #0f172a;
}

.role-legend {
  display: flex;
  align-items: center;
  gap: 12px;
  flex-wrap: wrap;
}

.leg-dot {
  display: inline-flex;
  align-items: center;
  gap: 5px;
  font-size: 12px;
  font-weight: 500;
  color: #475569;
}

.dot-c {
  width: 8px;
  height: 8px;
  border-radius: 999px;
  display: inline-block;
}

.dot-c.is-source { background: #64748b; }
.dot-c.is-intercept { background: #dc2626; }
.dot-c.is-filter { background: #2563eb; }
.dot-c.is-gain { background: #0d9488; }
.dot-c.is-result { background: #059669; }

.board-tip {
  font-size: 12px;
  color: #64748b;
}

.pipeline-flow {
  display: flex;
  align-items: stretch;
  gap: 6px;
  overflow-x: auto;
  padding-bottom: 4px;
}

.stage-node {
  flex: 1 1 0;
  min-width: 194px;
  border: 1px solid #e2e8f0;
  border-top: 3.5px solid #64748b;
  border-radius: 10px;
  padding: 12px;
  background: #ffffff;
  display: flex;
  flex-direction: column;
  gap: 10px;
  cursor: pointer;
  transition: border-color 0.15s ease, box-shadow 0.15s ease;
}

.stage-node:hover {
  box-shadow: 0 3px 10px rgba(15, 23, 42, 0.06);
}

.stage-node.selected {
  box-shadow: 0 4px 14px rgba(37, 99, 235, 0.12);
}

.stage-node.role-source {
  border-top-color: #64748b;
  background: #fafbfc;
}

.stage-node.role-intercept {
  border-color: #fecaca;
  border-top-color: #dc2626;
  background: linear-gradient(180deg, #fff8f8 0%, #ffffff 30%);
}

.stage-node.role-filter {
  border-color: #bfdbfe;
  border-top-color: #2563eb;
  background: linear-gradient(180deg, #f6f9ff 0%, #ffffff 30%);
}

.stage-node.role-gain {
  border-color: #99f6e4;
  border-top-color: #0d9488;
  background: linear-gradient(180deg, #f3fdfa 0%, #ffffff 30%);
}

.stage-node.role-result {
  border-color: #a7f3d0;
  border-top-color: #059669;
  background: linear-gradient(180deg, #f3fdf8 0%, #ffffff 30%);
}

.stage-node.accent-slate { border-top-color: #64748b; }
.stage-node.accent-red { border-top-color: #dc2626; }
.stage-node.accent-blue { border-top-color: #2563eb; }
.stage-node.accent-teal { border-top-color: #0d9488; }
.stage-node.accent-emerald { border-top-color: #059669; }

.stage-head {
  min-height: 46px;
  display: flex;
  align-items: flex-start;
  gap: 8px;
}

.stage-head-text {
  flex: 1;
  min-width: 0;
}

.stage-title-line {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 6px;
}

.role-tag {
  flex-shrink: 0;
  font-size: 10.5px;
  font-weight: 700;
  padding: 1px 6px;
  border-radius: 4px;
  white-space: nowrap;
}

.tag-source { background: #e2e8f0; color: #334155; }
.tag-intercept { background: #fee2e2; color: #b91c1c; }
.tag-filter { background: #dbeafe; color: #1d4ed8; }
.tag-gain { background: #ccfbf1; color: #0f766e; }
.tag-result { background: #d1fae5; color: #047857; }

.step-num {
  min-width: 28px;
  height: 28px;
  padding: 0 5px;
  border-radius: 7px;
  background: #0f172a;
  color: #fff;
  font-size: 12px;
  font-weight: 700;
  display: inline-flex;
  align-items: center;
  justify-content: center;
  flex-shrink: 0;
}

.badge-source { background: #475569; }
.badge-intercept { background: #dc2626; }
.badge-filter { background: #2563eb; }
.badge-gain { background: #0d9488; }
.badge-result { background: #059669; }

.stage-title {
  font-size: 13.5px;
  color: #0f172a;
  line-height: 1.3;
  white-space: nowrap;
  overflow: hidden;
  text-overflow: ellipsis;
}

.stage-sub {
  font-size: 11px;
  color: #64748b;
  margin-top: 2px;
  white-space: nowrap;
  overflow: hidden;
  text-overflow: ellipsis;
}

.tracker-list {
  display: flex;
  flex-direction: column;
  gap: 3px;
  background: rgba(248, 250, 252, 0.92);
  border: 1px solid #e2e8f0;
  border-radius: 8px;
  padding: 5px;
}

.tracker-row {
  width: 100%;
  height: 30px;
  border: 1px solid transparent;
  background: transparent;
  text-align: left;
  font-family: inherit;
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 6px;
  font-size: 12px;
  padding: 0 6px;
  border-radius: 6px;
  white-space: nowrap;
  transition: background-color 0.14s ease, border-color 0.14s ease;
}

.tracker-row + .tracker-row {
  border-top: 1px dashed #e2e8f0;
}

.tracker-row.is-clickable {
  cursor: pointer;
}

.tracker-row.is-clickable:hover {
  background: #ffffff;
  border-color: #93c5fd;
}

.tracker-row.active {
  background: #eff6ff;
  border-color: #2563eb;
  box-shadow: inset 0 0 0 1px #2563eb;
}

.tk-label {
  color: #475569;
  font-weight: 600;
  white-space: nowrap;
  overflow: hidden;
  text-overflow: ellipsis;
}

.tk-nums {
  display: inline-flex;
  align-items: center;
  gap: 4px;
  flex-shrink: 0;
  white-space: nowrap;
}

.tk-arrow {
  color: #94a3b8;
  font-size: 13px;
  font-weight: 700;
}

.tracker-row.is-clickable:hover .tk-arrow,
.tracker-row.active .tk-arrow {
  color: #2563eb;
}

.tk-delta {
  font-size: 10.5px;
  font-weight: 700;
  padding: 0 4px;
  border-radius: 4px;
}

.tk-delta-loss {
  background: #fee2e2;
  color: #dc2626;
}

.tk-delta-gain {
  background: #ccfbf1;
  color: #0f766e;
}

.tk-delta-rescue {
  background: #dbeafe;
  color: #1d4ed8;
}

.tk-rem {
  font-size: 13px;
  color: #0f172a;
  min-width: 24px;
  text-align: right;
}

.tracker-row.is-final .tk-rem {
  color: #059669;
  font-size: 13.5px;
}

.stage-rules {
  display: flex;
  flex-direction: column;
  gap: 6px;
}

.rule-pill {
  width: 100%;
  min-height: 36px;
  text-align: left;
  border: 1px solid #e2e8f0;
  border-radius: 7px;
  padding: 6px 8px;
  background: #ffffff;
  cursor: pointer;
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 6px;
  transition: border-color 0.14s ease, background-color 0.14s ease;
}

.rule-pill:hover {
  border-color: #93c5fd;
  background: #f8fbff;
}

.rule-pill.active {
  border-color: #2563eb;
  background: #eff6ff;
  box-shadow: inset 0 0 0 1px #2563eb;
}

.rp-left {
  display: flex;
  align-items: center;
  gap: 6px;
  min-width: 0;
  flex: 1;
}

.rp-dot {
  width: 6px;
  height: 6px;
  border-radius: 999px;
  flex-shrink: 0;
}

.dot-hit { background: #d97706; }
.dot-ok { background: #10b981; }
.dot-src { background: #64748b; }

.rp-title {
  font-size: 12px;
  font-weight: 500;
  color: #1e293b;
  line-height: 1.35;
  display: -webkit-box;
  -webkit-line-clamp: 2;
  -webkit-box-orient: vertical;
  overflow: hidden;
}

.rp-badge {
  flex-shrink: 0;
  min-width: 24px;
  text-align: center;
  font-size: 11px;
  font-weight: 700;
  padding: 2px 6px;
  border-radius: 999px;
}

.rule-pill.is-triggered .rp-badge {
  background: #fffbeb;
  color: #b45309;
  border: 1px solid #fde68a;
}

.rule-pill.is-standby .rp-badge {
  background: #f1f5f9;
  color: #64748b;
  border: 1px solid #e2e8f0;
}

.stage-inspector-btn.is-source .rp-badge {
  background: #f1f5f9;
  color: #334155;
  border: 1px solid #cbd5e1;
}

.stage-inspector-btn.is-result .rp-badge {
  background: #ecfdf5;
  color: #047857;
  border: 1px solid #a7f3d0;
}

.flow-arrow {
  display: flex;
  align-items: center;
  justify-content: center;
  color: #94a3b8;
  font-size: 15px;
  font-weight: 700;
  width: 14px;
  flex-shrink: 0;
}

.arrow-mobile {
  display: none;
}

.insp-state.inspector {
  background: #dbeafe;
  color: #1d4ed8;
}

.inspector-panel {
  padding: 18px 20px;
  display: flex;
  flex-direction: column;
  gap: 14px;
}

.inspector-head {
  display: flex;
  align-items: flex-start;
  justify-content: space-between;
  gap: 16px;
  flex-wrap: wrap;
}

.insp-title-row {
  display: flex;
  align-items: center;
  gap: 8px;
  flex-wrap: wrap;
}

.insp-title-row h3 {
  margin: 0;
  font-size: 17px;
  color: #0f172a;
}

.insp-state {
  font-size: 12px;
  font-weight: 700;
  padding: 2px 10px;
  border-radius: 999px;
}

.insp-state.triggered {
  background: #fef3c7;
  color: #92400e;
}

.insp-state.standby {
  background: #dcfce7;
  color: #166534;
}

.owner-chip {
  font-size: 11.5px;
  background: #f1f5f9;
  color: #475569;
  padding: 2px 8px;
  border-radius: 6px;
}

.insp-desc,
.insp-strategy {
  margin: 6px 0 0;
  font-size: 13px;
  color: #334155;
  line-height: 1.5;
}

.search-input {
  min-width: 230px;
}

.table-wrap {
  max-height: min(52vh, 460px);
  overflow: auto;
  border: 1px solid #e2e8f0;
  border-radius: 8px;
}

.data-table {
  width: 100%;
  border-collapse: collapse;
  font-size: 13px;
}

.data-table thead th {
  position: sticky;
  top: 0;
  z-index: 2;
  background: #f8fafc;
  color: #334155;
  font-weight: 700;
  text-align: left;
  padding: 9px 10px;
  box-shadow: inset 0 -2px 0 #e2e8f0;
  white-space: nowrap;
}

.data-table tbody tr:hover td {
  background: #f8fafc;
}

.data-table td {
  padding: 8px 10px;
  border-bottom: 1px solid #f1f5f9;
  color: #1e293b;
  vertical-align: top;
}

.col-name {
  font-weight: 600;
  white-space: nowrap;
}

.col-hour {
  white-space: nowrap;
  color: #475569;
}

.col-raw {
  color: #475569;
}

.col-clean {
  color: #047857;
  font-weight: 600;
}

.col-note {
  color: #475569;
  min-width: 180px;
}

.truncate-tip {
  margin: 10px 0 0;
  font-size: 12px;
  color: #64748b;
}

.empty-samples {
  padding: 18px;
  border-radius: 10px;
  background: #f8fafc;
  border: 1px dashed #cbd5e1;
  color: #475569;
  font-size: 13px;
  text-align: center;
}

@media (max-width: 900px) {
  .entity-tabs {
    grid-template-columns: repeat(2, minmax(0, 1fr));
  }
  .pipeline-flow {
    flex-direction: column;
    overflow-x: visible;
  }
  .stage-node {
    min-width: 0;
  }
  .flow-arrow {
    width: 100%;
    padding: 2px 0;
  }
  .arrow-desktop {
    display: none;
  }
  .arrow-mobile {
    display: inline;
  }
}

@media (max-width: 768px) {
  .topbar {
    padding: 14px;
  }
  .topbar-actions {
    width: 100%;
    display: grid;
    grid-template-columns: repeat(2, minmax(0, 1fr));
  }
  .search-input {
    width: 100%;
    min-width: 0;
  }
  .insp-search {
    width: 100%;
  }
}
</style>
