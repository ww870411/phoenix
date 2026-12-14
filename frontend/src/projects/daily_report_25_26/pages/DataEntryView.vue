<template>
  <div>
    <AppHeader />
    <div class="container">
    <Breadcrumbs :items="breadcrumbItems" class="breadcrumb-spacing" />
    <transition name="submit-feedback-fade">
      <div
        v-if="submitFeedback.visible"
        :class="['submit-feedback', `submit-feedback--${submitFeedback.type}`]"
        role="status"
        aria-live="polite"
      >
        <span>{{ submitFeedback.message }}</span>
        <span v-if="refreshCountdown > 0" class="submit-countdown">（{{ refreshCountdown }} 秒后自动刷新）</span>
      </div>
    </transition>
    <header class="topbar">
      <div class="topbar__title-group">
        <h2>{{ unitGroupName ? `${unitGroupName} 数据填报` : '数据填报' }}</h2>
        <div class="sub">项目：{{ projectName }} ｜ 当前表：{{ sheetDisplayName }}</div>
      </div>
      <div class="topbar__actions">
        <div class="topbar__status-row">
          <span v-if="!canSubmitCurrentProject" class="submit-time" role="status">只读查看：当前账号不可修改或提交数据</span>
          <span class="submit-time" v-if="submitTime">最近提交：{{ submitTime }}</span>
          <input
            v-if="shouldShowSheetValidationToggle"
            type="checkbox"
            class="sheet-validation-toggle"
            :checked="sheetValidationEnabled"
            :disabled="sheetValidationToggleDisabled"
            aria-label="表级校验开关"
            @change="onSheetValidationToggle"
          />
          <label class="unit-analysis-inline" title="本单位数据分析开关">
            <input
              type="checkbox"
              :checked="isUnitAnalysisEnabled"
              :disabled="!canEditUnitAnalysisToggle"
              @change="handleUnitAnalysisToggleChange"
            />
            <span>本单位分析</span>
          </label>
          <label v-if="shouldShowSheetAiToggle" class="unit-analysis-inline" title="开放智能报告给其他用户">
            <input
              type="checkbox"
              :checked="sheetAiReportEnabled"
              :disabled="sheetAiToggleDisabled"
              @change="onSheetAiToggle"
            />
            <span>开放智能报告</span>
          </label>
        </div>
        <div class="topbar__action-row">
          <label v-if="isDailyPage" class="date-group topbar__date" title="业务日期">
            <span>业务日期：</span>
            <input type="date" :value="bizDate" :disabled="correctionBusy || isPreparingSubmission || isSubmitting || efficiencyUploading" @change="onBizDateChanged" />
          </label>
          <div class="topbar__buttons">
            <button class="btn ghost" type="button" :disabled="correctionMode || correctionBusy || isPreparingSubmission || isSubmitting || efficiencyUploading" @click="reloadTemplate().catch(() => {})">重载模板</button>
            <button
              v-if="canUploadEfficiency"
              class="btn secondary efficiency-upload-btn"
              type="button"
              :disabled="correctionMode || correctionBusy || entryLocked"
              :title="efficiencyUploadTitle"
              @click="triggerEfficiencyUpload"
            >
              <span v-if="efficiencyUploading">⏳ 解析中…</span>
              <span v-else>📁 上传能效分析表</span>
            </button>
            <input
              v-if="canUploadEfficiency"
              ref="efficiencyFileInputRef"
              type="file"
              accept=".xlsx, .xls"
              style="display: none"
              @change="onEfficiencyFileSelected"
            />
            <button
              v-if="canUploadComplaint"
              class="btn secondary complaint-upload-btn is-disabled-btn"
              type="button"
              disabled
              title="已升级为云端自动拉取，请点击右侧【⚡ 自动拉取投诉量】"
            >
              📁 上传投诉报表
            </button>
            <button
              v-if="canUploadComplaint"
              class="btn primary complaint-auto-pull-btn"
              type="button"
              :disabled="correctionMode || correctionBusy || entryLocked || complaintAutoPulling"
              title="自动从金山文档共享链接下载最新底表并自动计算填入表格对应单元格"
              @click="triggerAutoPullComplaint"
            >
              <span v-if="complaintAutoPulling">⏳ 正在自动拉取填入…</span>
              <span v-else>⚡ 自动拉取投诉量</span>
            </button>
            <button
              v-if="canUploadComplaint && complaintStats"
              class="btn secondary complaint-view-btn"
              type="button"
              title="查看已上传的投诉统计与核验明细"
              @click="isComplaintModalOpen = true"
            >
              📊 查看统计结果
            </button>
            <input
              v-if="canUploadComplaint"
              ref="complaintFileInputRef"
              type="file"
              accept=".xlsx"
              style="display: none"
              @change="onComplaintFileSelected"
            />
            <button
              v-if="unitSheets.length > 1"
              class="btn primary submit-all-btn"
              type="button"
              :disabled="submitButtonDisabled"
              :title="`一并提交 ${unitGroupName || '本单位'} 全部 ${unitSheets.length} 张表格`"
              @click="onSubmitAll"
            >
              {{ canSubmitCurrentProject ? `一并提交 (共${unitSheets.length}张)` : '当前账号无提交权限' }}
            </button>
            <button
              v-else
              class="btn primary"
              type="button"
              :disabled="submitButtonDisabled"
              @click="onSubmit"
            >
              {{ canSubmitCurrentProject ? '提交' : '当前账号无提交权限' }}
            </button>
            <button
              v-if="unitSheets.length > 1"
              class="btn ghost text-btn"
              type="button"
              :disabled="submitButtonDisabled"
              title="仅提交当前选中的这一张表格"
              @click="onSubmit"
            >
              仅提交当前表
            </button>
          </div>
        </div>
      </div>
    </header>

    <!-- 投诉报表智能统计与核验弹窗 (Modal) -->
    <div
      v-if="isComplaintModalOpen && complaintStats"
      class="complaint-modal-overlay"
      role="dialog"
      aria-modal="true"
      aria-labelledby="complaint-modal-title"
      @click.self="isComplaintModalOpen = false"
    >
      <div class="complaint-modal-card">
        <header class="complaint-modal-header">
          <div class="complaint-modal-title-group">
            <h3 id="complaint-modal-title">📊 投诉报表智能统计与核验</h3>
            <span class="complaint-modal-subtitle">覆盖直办、转办与省办明细；基于新口径自动计算</span>
          </div>
          <button
            class="complaint-modal-close-btn"
            type="button"
            title="关闭弹窗"
            aria-label="关闭"
            @click="isComplaintModalOpen = false"
          >
            ✕
          </button>
        </header>

        <main class="complaint-modal-body">
          <!-- 统计时段标签卡 -->
          <div class="complaint-meta-bar">
            <span class="complaint-badge">业务日期：<strong>{{ complaintStats.business_date }}</strong></span>
            <span class="complaint-badge">本月区间：<strong>{{ complaintStats.month_start }} 至 {{ complaintStats.business_date }}</strong></span>
            <span class="complaint-badge">供暖期区间：<strong>{{ complaintStats.season_start }} 至 {{ complaintStats.business_date }}</strong></span>
          </div>

          <!-- 疑似异常提醒（如有） -->
          <div v-if="!complaintStats.complete" class="complaint-alert-box" role="alert">
            <div class="complaint-alert-title">⚠️ 发现 {{ complaintStats.issues.length }} 条疑似明细缺少有效日期或编号，未计入统计（请核对原文件）：</div>
            <ul class="complaint-alert-list">
              <li v-for="issue in complaintStats.issues" :key="`${issue.sheet}-${issue.row}`">
                【{{ issue.sheet }}】第 {{ issue.row }} 行：{{ issue.reason }}
              </li>
            </ul>
          </div>

          <!-- 核心统计汇总表 -->
          <div class="complaint-section-header">
            <h4>单位统计汇总（点击数字可穿透查看对应明细）</h4>
            <span class="complaint-section-hint">新口径：省市平台总投诉量及净投诉量仅限分类为“投诉”；净投诉量须同时为转办且已办结；省平台净投诉为 0；市平台等于净投诉量</span>
          </div>
          <div class="complaint-table-wrap">
            <table class="complaint-table">
              <thead>
                <tr>
                  <th>单位</th>
                  <th v-for="metric in complaintMetrics" :key="metric.key">{{ metric.label }}</th>
                </tr>
              </thead>
              <tbody>
                <tr v-for="item in complaintSummaryRows" :key="item.name">
                  <th class="unit-th">{{ item.name }}</th>
                  <td v-for="metric in complaintMetrics" :key="metric.key">
                    <button
                      type="button"
                      class="complaint-number-btn"
                      :title="`查看 ${item.name} - ${metric.label} 明细`"
                      @click="selectComplaintDetails(item.name, metric.key)"
                    >
                      {{ item.metrics[metric.key] }}
                    </button>
                  </td>
                </tr>
              </tbody>
            </table>
          </div>

          <!-- 未归属说明 -->
          <p class="complaint-unmatched-note">
            未归属记录：共 {{ complaintStats.unmatched.count }} 条（涉及全部日期）；归属名称明细：{{ Object.entries(complaintStats.unmatched.names).map(([name, count]) => `${name} ${count} 条`).join('、') || '无' }}。供热公司总量已包含全部有效记录。
          </p>

          <!-- 明细穿透核对区域 -->
          <div class="complaint-detail-section">
            <div class="complaint-detail-header">
              <div class="complaint-detail-selectors">
                <label>
                  <span>筛选单位：</span>
                  <select v-model="complaintDetailCenter" class="complaint-select">
                    <option>供热公司</option>
                    <option v-for="item in complaintStats.centers" :key="item.name">{{ item.name }}</option>
                    <option>未归属</option>
                  </select>
                </label>
                <label>
                  <span>筛选指标：</span>
                  <select v-model="complaintDetailMetric" class="complaint-select">
                    <option v-for="metric in complaintMetrics" :key="metric.key" :value="metric.key">{{ metric.label }}</option>
                  </select>
                </label>
              </div>
              <span class="complaint-detail-count">共 <strong>{{ complaintDetailRows.length }}</strong> 条明细记录</span>
            </div>

            <div class="complaint-table-wrap complaint-detail-table-wrap">
              <table class="complaint-table complaint-detail-table">
                <thead>
                  <tr>
                    <th>来源表/行</th>
                    <th>日期</th>
                    <th>受理编号</th>
                    <th>类型</th>
                    <th>投诉类别</th>
                    <th>服务中心</th>
                    <th>办理情况</th>
                  </tr>
                </thead>
                <tbody>
                  <tr v-if="!complaintDetailRows.length">
                    <td colspan="7" class="empty-cell">当前筛选条件下无明细记录</td>
                  </tr>
                  <tr v-for="record in complaintDetailRows" :key="`${record.sheet}-${record.row}`">
                    <td>{{ record.sheet }} / 第 {{ record.row }} 行</td>
                    <td>{{ record.date }}</td>
                    <td class="font-mono">{{ record.identifier }}</td>
                    <td>{{ record.type }}</td>
                    <td>{{ record.category }}</td>
                    <td>{{ record.center_original || '未填写' }}</td>
                    <td>
                      <span :class="['status-tag', record.status === '已办结' ? 'status-done' : 'status-pending']">
                        {{ record.status }}
                      </span>
                    </td>
                  </tr>
                </tbody>
              </table>
            </div>
          </div>
        </main>

        <footer class="complaint-modal-footer">
          <div class="complaint-modal-footer-left">
            <button class="btn secondary" type="button" @click="copyComplaintSummary">📋 复制统计表</button>
            <button v-if="canExtractXlsx" class="btn secondary" type="button" @click="downloadComplaintCsv">📥 导出明细 CSV</button>
          </div>
          <div class="complaint-modal-footer-right">
            <button class="btn ghost" type="button" @click="isComplaintModalOpen = false">稍后核对</button>
            <button
              class="btn primary complaint-modal-fill-btn"
              type="button"
              :disabled="correctionMode || correctionBusy || complaintFilling || entryLocked || !entryDataReady || complaintStats.business_date !== bizDate"
              @click="fillComplaintData"
            >
              <span v-if="complaintFilling">⏳ 正在填入…</span>
              <span v-else>✨ 一键填入供热公司两张表（67项）</span>
            </button>
          </div>
        </footer>
      </div>
    </div>

    <!-- 多表格单位现代分段标签栏 (Segmented Tabs) -->
    <div v-if="unitSheets.length > 1" class="unit-tabs-nav-wrapper">
      <div class="unit-tabs-nav" role="tablist" aria-label="单位所属报表切换">
        <button
          v-for="s in unitSheets"
          :key="s.sheet_key"
          type="button"
          role="tab"
          :aria-selected="s.sheet_key === activeSheetKey"
          :disabled="isPreparingSubmission || isSubmitting || efficiencyUploading"
          :class="['unit-tab-pill', { 'unit-tab-pill--active': s.sheet_key === activeSheetKey }]"
          @click="onSwitchSheetTab(s.sheet_key)"
        >
          <span class="tab-index" v-if="parseSheetNumber(s.sheet_name)">{{ parseSheetNumber(s.sheet_name) }}</span>
          <span class="tab-name">{{ cleanTabTitle(s.sheet_name, unitGroupName) }}</span>
          <span
            v-if="getSheetTabBadge(s.sheet_key)"
            :class="['tab-status-dot', getSheetTabBadge(s.sheet_key).badgeClass]"
            :title="getSheetTabBadge(s.sheet_key).text"
          ></span>
        </button>
      </div>
    </div>

    <section
      v-if="validationEnabled && validationIssues.length"
      class="validation-panel card"
      role="alert"
      aria-live="assertive"
    >
      <div class="validation-panel__header">
        <strong>校验提醒</strong>
        <span class="validation-panel__hint" v-if="hasBlockingValidation">（存在需修正的错误，提交按钮已锁定）</span>
        <span class="validation-panel__hint" v-else>（存在提示信息，建议确认后再提交）</span>
      </div>
      <ul class="validation-panel__list">
        <li
          v-for="issue in validationIssues"
          :key="issue.id"
          :class="['validation-panel__item', `validation-panel__item--${issue.level}`]"
        >
          <span class="validation-panel__badge">{{ issue.level === 'warning' ? '提示' : '错误' }}</span>
          <span class="validation-panel__label">{{ issue.rowLabel }} · {{ issue.columnLabel }}</span>
          <span class="validation-panel__message">{{ issue.message }}</span>
        </li>
      </ul>
    </section>

    <section v-if="correctionAvailable" class="correction-status" role="status">
      <div class="correction-status__copy">
        <strong>{{ correctionMode ? '正在编辑修正申请' : '数据修正' }}</strong>
        <p v-if="correctionMode">修改所需数值后提交申请，审批通过后生效。</p>
        <p v-else>{{ ordinaryCorrectionReadonly ? '所选日期或已审批数据仅支持申请修正。' : '需要修正数据时，可在此发起申请。' }}蓝框表示已有待审批申请。</p>
      </div>
      <div class="correction-status__actions">
        <router-link class="correction-records-link" to="/projects/daily_report_25_26/pages/data_corrections">修正申请记录</router-link>
        <button v-if="correctionMode" class="btn ghost" type="button" :disabled="correctionBusy" @click="cancelCorrectionDraft">放弃修正</button>
        <button :class="['btn', correctionMode ? 'primary' : 'light']" type="button" :disabled="entryLocked || correctionBusy" @click="onCorrectionButton">
          {{ correctionBusy ? '处理中…' : correctionMode ? '提交修正' : '申请修正' }}
        </button>
      </div>
      <p v-if="correctionError && !correctionConfirmOpen" class="correction-error" role="alert">{{ correctionError }}</p>
    </section>
    <div v-if="correctionConfirmOpen" class="correction-modal" role="dialog" aria-modal="true" aria-labelledby="correction-title">
      <section class="correction-modal__panel"><h2 id="correction-title">提交修正申请 · {{ bizDate }}</h2>
        <p class="correction-modal__description">{{ sheetDisplayName }}，共 {{ correctionChanges.length }} 个单元格。确认后原数据保持不变。</p>
        <div class="correction-preview"><table><thead><tr><th>数据项</th><th>数据日期</th><th>原值</th><th>申请值</th></tr></thead>
          <tbody><tr v-for="cell in correctionChanges" :key="cell.cell_key"><td>{{ cell.label }}</td><td>{{ cell.date }}</td><td>{{ correctionValue(cell.old_value) }}</td><td>{{ correctionValue(cell.new_value) }}</td></tr></tbody>
        </table></div>
        <label class="correction-modal__field">修正原因（必填）<textarea v-model="correctionReason" maxlength="2000" rows="3" /></label>
        <p v-if="correctionError" class="correction-error" role="alert">{{ correctionError }}</p>
        <div class="correction-modal__actions"><button class="btn ghost" :disabled="correctionBusy" @click="correctionConfirmOpen = false">继续修改</button><button class="btn primary" :disabled="correctionBusy || !correctionReason.trim()" @click="submitCorrection">{{ correctionBusy ? '提交中…' : '确认提交申请' }}</button></div>
      </section>
    </div>
    <div class="table-wrap card" v-if="columns.length" v-show="entryDataReady">
      <RevoGrid
        ref="gridRef"
        :row-headers="true"
        :hide-attribution="true"
        :stretch="gridStretch"
        :auto-size-column="false"
        :row-size="30"
        :resize="true"
        :range="true"
        :apply-on-close="true"
        :columns="gridColumns"
        :source="gridSource"
        :readonly="entryLocked"
        style="height: 70vh; width: 100%;"
        @afteredit="handleAfterEdit"
        @afterEdit="handleAfterEdit"
        @beforeedit="guardCorrectionEdit"
        @beforerangeedit="guardCorrectionRangeEdit"
      />
    </div>
    <div v-if="!entryDataReady" class="placeholder" role="status">
      {{ isLoadingTemplate ? `正在读取 ${bizDate} 的报表数据…` : entryLoadError || '报表尚未加载完成，暂不能提交。' }}
      <button v-if="entryLoadError && !isLoadingTemplate" class="btn ghost" type="button" :disabled="isPreparingSubmission || isSubmitting" @click="reloadTemplate().catch(() => {})">重试加载</button>
    </div>

    <UnitAnalysisLite
      v-if="isUnitAnalysisEnabled"
      :project-key="projectKey"
      :unit-key="unitId || sheetKey"
      :unit-name="unitName || unitId || sheetKey"
      :sheet-key="sheetKey"
      :page-config="pageConfig"
      :biz-date="bizDate"
      :ai-feature-accessible="aiFeatureAccessible"
    />
  </div>
  </div>
</template>

<script setup>
import '../styles/theme.css'
import RevoGrid from '@revolist/vue3-datagrid'
import AppHeader from '../components/AppHeader.vue'
import Breadcrumbs from '../components/Breadcrumbs.vue'
import UnitAnalysisLite from '../components/UnitAnalysisLite.vue'
import { useRouter, useRoute } from 'vue-router'
import { computed, nextTick, onBeforeUnmount, onMounted, reactive, ref, watch } from 'vue'
import {
  dataCorrectionRequest,
  getTemplate,
  queryData,
  submitData,
  listSheets,
  getSheetValidationSwitch,
  setSheetValidationSwitch,
  getSheetAiSwitch,
  setSheetAiSwitch,
  getDataAnalysisSchema,
  uploadBeihaiEfficiencyReport,
  uploadXianghaiEfficiencyReport,
  uploadGongreEfficiencyReport,
  calculateComplaintStatistics,
  recordDailyReportOperationLog,
} from '../services/api'
import { ensureProjectsLoaded, getProjectNameById } from '../composables/useProjects'
import { useTemplatePlaceholders } from '../composables/useTemplatePlaceholders'
import { useAuthStore } from '../store/auth'
import { entryContextKey, requireEntryQuery, requireSubmissionSuccess } from '../composables/entrySubmissionGuard'
import { prepareComplaintFill } from '../composables/complaintFill'
import { correctionValue } from '../composables/dataCorrectionPresentation'

// --- 基本路由和状态 --- 
const route = useRoute()
const router = useRouter()
const auth = useAuthStore()
const { applyTemplatePlaceholders } = useTemplatePlaceholders()
const projectKey = String(route.params.projectKey ?? '')
const pageKey = String(route.params.pageKey ?? '')
const activeSheetKey = ref(String(route.params.sheetKey ?? ''))
const sheetKey = computed(() => activeSheetKey.value)

// --- 单位多表格 Tabs 支持 ---
const unitSheets = ref([])
const unitSheetsReady = ref(false)
const unitGroupName = ref('')
const currentEfficiencyUnitType = computed(() => {
  const gName = (unitGroupName.value || unitName.value || '').trim()
  const sKey = (activeSheetKey.value || '').toLowerCase()
  if (gName.includes('北海') || sKey.startsWith('beihai')) return 'beihai'
  if (gName.includes('香海') || sKey.startsWith('xianghai')) return 'xianghai'
  if (gName.includes('供热') || sKey.startsWith('gongre')) return 'gongre'
  return null
})
const canUploadEfficiency = computed(() => !!currentEfficiencyUnitType.value)
const isBeihaiUnit = computed(() => currentEfficiencyUnitType.value === 'beihai')
const efficiencyUploadTitle = computed(() => {
  const type = currentEfficiencyUnitType.value
  if (type === 'beihai') return '上传《北海能效分析表》Excel，自动根据当前业务日期识别并填入北海三张表格'
  if (type === 'xianghai') return '上传《香海能效分析表》Excel，自动根据当前业务日期识别并填入香海热电厂表格'
  if (type === 'gongre') return '上传《供热公司能效表》Excel，自动根据当前业务日期识别并填入供热公司表及分中心补水量'
  return ''
})
const efficiencyUploading = ref(false)
const efficiencyFileInputRef = ref(null)

// --- 供热公司投诉报表上传小工具 ---
const canUploadComplaint = computed(() => {
  const gName = (unitGroupName.value || unitName.value || '').trim()
  const sKey = (activeSheetKey.value || '').toLowerCase()
  return gName.includes('供热') || sKey.includes('gongre')
})
const complaintUploadTitle = computed(() => '上传投诉报表 .xlsx，智能统计集团及各中心投诉量并支持一键填入')
const complaintUploading = ref(false)
const complaintAutoPulling = ref(false)
const complaintFileInputRef = ref(null)
const isComplaintModalOpen = ref(false)
const complaintAutofilledCells = ref(new Set())
const complaintError = ref('')
const complaintStats = ref(null)
const complaintFilling = ref(false)
const complaintDetailCenter = ref('供热公司')
const complaintDetailMetric = ref('daily_total')

function makeComplaintCellProperties(colIdx) {
  return (props) => {
    const sKey = activeSheetKey.value
    const rIdx = props.rowIndex
    if (complaintAutofilledCells.value.has(`${sKey}:${rIdx}:${colIdx}`)) {
      return {
        class: {
          'complaint-autofill-highlight': true,
        },
      }
    }
    return undefined
  }
}
const complaintMetrics = [
  { key: 'daily_city', label: '当日市投诉量' }, { key: 'daily_province', label: '当日省投诉量' },
  { key: 'daily_total', label: '当日省市平台服务投诉量' }, { key: 'daily_net', label: '当日净投诉量' },
  { key: 'daily_province_net', label: '其中：省平台净投诉量' }, { key: 'daily_city_net', label: '其中：市平台净投诉量' },
  { key: 'monthly_net', label: '本月累计净投诉量' }, { key: 'season_net', label: '本供暖期累计净投诉量' },
  { key: 'unresolved_complaints', label: '截至该日未办结投诉量' },
]
const complaintSummaryRows = computed(() => complaintStats.value ? [{ name: '供热公司', metrics: complaintStats.value.group }, ...complaintStats.value.centers, { name: '未归属', metrics: complaintStats.value.unmatched.metrics }] : [])
const complaintDetailRows = computed(() => {
  const data = complaintStats.value
  if (!data) return []
  const metric = complaintDetailMetric.value
  return data.records.filter(record => {
    if (complaintDetailCenter.value === '未归属' ? record.center : complaintDetailCenter.value !== '供热公司' && record.center !== complaintDetailCenter.value) return false
    const isComplaint = String(record.type || '').trim() === '投诉'
    const net = record.source === '转办' && record.status === '已办结' && isComplaint
    if (metric === 'unresolved_complaints') return record.source === '转办' && record.status === '未办结' && record.date <= data.business_date
    if (metric === 'daily_province_net') return false
    if (metric === 'monthly_net') return net && record.date >= data.month_start && record.date <= data.business_date
    if (metric === 'season_net') return net && record.date >= data.season_start && record.date <= data.business_date
    if (record.date !== data.business_date) return false
    if (!isComplaint) return false
    if (metric === 'daily_city') return record.source !== '省办'
    if (metric === 'daily_province') return record.source === '省办'
    if (metric === 'daily_net' || metric === 'daily_city_net') return net
    return true
  })
})
const sheetCache = new Map() // sheet_key -> 完整表格状态缓存
const dirtySheets = new Set() // 当前日期未提交的表格，切日期前提醒
const pageConfig = computed(() => {
  const raw = route.query.config;
  return typeof raw === 'string' ? raw : '';
});
const pageDisplayName = computed(() => {
  const raw = route.query.pageName;
  if (typeof raw === 'string' && raw.trim()) {
    return raw.trim();
  }
  return pageKey || '页面';
});

// 是否为“每日数据填报页面”
const isDailyPage = computed(() => {
  const name = pageDisplayName.value || ''
  return name.includes('每日数据填报')
});

const userGroup = computed(() => auth.user?.group ?? '')
const normalizedGroup = computed(() => userGroup.value.toLowerCase())
const canSubmitCurrentProject = computed(() => auth.canSubmitFor(projectKey));
const canExtractXlsx = computed(() => auth.canExtractXlsxFor(projectKey));
const isUnitScopedEditor = computed(() => normalizedGroup.value === 'unit_admin' || normalizedGroup.value === 'unit_filler')
const isGlobalAdmin = computed(() => normalizedGroup.value === 'global_admin')
const isGroupAdminOrHigher = computed(() => normalizedGroup.value === 'global_admin' || normalizedGroup.value === 'group_admin')
const allowNonAdminAiReport = ref(false)
const sheetAiReportEnabled = ref(false)
const sheetAiSwitchLoading = ref(false)
const sheetAiSwitchSaving = ref(false)
const aiFeatureAccessible = computed(() => isGlobalAdmin.value || isGroupAdminOrHigher.value || sheetAiReportEnabled.value)
const shouldShowSheetAiToggle = computed(() => isGroupAdminOrHigher.value && activeSheetKey.value !== 'Coal_inventory_Sheet')
const sheetAiToggleDisabled = computed(() => sheetAiSwitchLoading.value || sheetAiSwitchSaving.value)

function formatDateYYYYMMDD(dateStr) {
  if (!dateStr) return ''
  const d = new Date(dateStr)
  if (Number.isNaN(d.getTime())) return String(dateStr)
  const y = d.getFullYear()
  const m = String(d.getMonth() + 1).padStart(2, '0')
  const dd = String(d.getDate()).padStart(2, '0')
  return `${y}-${m}-${dd}`
}

function peerDateYYYYMMDD(dateStr) {
  const d = new Date(dateStr)
  if (Number.isNaN(d.getTime())) return ''
  d.setFullYear(d.getFullYear() - 1)
  return formatDateYYYYMMDD(d.toISOString().slice(0, 10))
}

function replaceDatePlaceholdersInColumns(cols) {
  if (!Array.isArray(cols)) return cols
  const main = formatDateYYYYMMDD(bizDate.value)
  const peer = peerDateYYYYMMDD(bizDate.value)
  return cols.map((name) => {
    const s = String(name ?? '')
    return s
      .replace(/\(本期日\)|本期日|\(本期\)|本期/g, main || '本期')
      .replace(/\(同期日\)|同期日|\(同期\)|同期/g, peer || '同期')
  })
}
// 默认业务日期使用本地“昨日”，避免 UTC 偏移导致初次查询当天无数据
function formatLocalYYYYMMDD(d) {
  const y = d.getFullYear();
  const m = String(d.getMonth() + 1).padStart(2, '0');
  const day = String(d.getDate()).padStart(2, '0');
  return `${y}-${m}-${day}`;
}
function computeDefaultBizDate() {
  const now = new Date();
  const d = new Date(now.getFullYear(), now.getMonth(), now.getDate());
  d.setDate(d.getDate() - 1);
  return formatLocalYYYYMMDD(d);
}
const initialDate = computeDefaultBizDate();
const canonicalBizDate = ref(String(initialDate));
const bizDate = ref(String(initialDate));
const latestRequestId = ref('');
function newRequestId() { return `${Date.now()}_${Math.random().toString(36).slice(2,8)}` }
// 在模板加载过程中，抑制由程序性设置 bizDate 引发的 watch 重入
const isLoadingTemplate = ref(false);
const entryLoadError = ref('');
const loadedEntryContext = ref(null);
const isPreparingSubmission = ref(false);
let loadGeneration = 0;
let internalDateChange = false;
const currentEntryContext = computed(() => entryContextKey(activeSheetKey.value, bizDate.value, pageConfig.value));
const entryDataReady = computed(() => !isLoadingTemplate.value && !entryLoadError.value && loadedEntryContext.value === currentEntryContext.value);
// 页面访问与写入授权分别判断：无提交权限时，网格编辑和回填入口均保持只读。
const entryLocked = computed(() => !canSubmitCurrentProject.value || !entryDataReady.value || isPreparingSubmission.value || isSubmitting.value || efficiencyUploading.value);

// --- 本单位分析启用开关 ---
const UNIT_ANALYSIS_DEFAULT_ENABLED = new Set([
  'BeiHai_co_generation_Sheet',
  'XiangHai_Sheet',
  'GongRe_Sheet',
  'JinZhou_Sheet',
  'BeiFang_Sheet',
  'JinPu_Sheet',
  'ZhuangHe_Sheet',
  'YanJiuYuan_Sheet',
]);
const UNIT_ANALYSIS_STORAGE_KEY = 'unit_analysis_enabled_map';

function loadUnitAnalysisToggleMap() {
  if (typeof window === 'undefined') return {};
  try {
    const raw = window.localStorage.getItem(UNIT_ANALYSIS_STORAGE_KEY);
    if (!raw) return {};
    const parsed = JSON.parse(raw);
    if (parsed && typeof parsed === 'object') {
      return parsed;
    }
  } catch (err) {
    // ignore
  }
  return {};
}

const unitAnalysisToggleMap = ref(loadUnitAnalysisToggleMap());
const canEditUnitAnalysisToggle = computed(() => normalizedGroup.value === 'global_admin');

const isUnitAnalysisEnabled = computed(() => {
  if (!activeSheetKey.value) return false;
  const map = unitAnalysisToggleMap.value || {};
  if (Object.prototype.hasOwnProperty.call(map, activeSheetKey.value)) {
    return !!map[activeSheetKey.value];
  }
  return UNIT_ANALYSIS_DEFAULT_ENABLED.has(activeSheetKey.value);
});

function persistUnitAnalysisToggle(map) {
  if (typeof window === 'undefined') return;
  try {
    window.localStorage.setItem(UNIT_ANALYSIS_STORAGE_KEY, JSON.stringify(map));
  } catch (err) {
    // ignore
  }
}

function updateUnitAnalysisToggle(value) {
  if (!activeSheetKey.value) return;
  const nextMap = { ...(unitAnalysisToggleMap.value || {}) };
  nextMap[activeSheetKey.value] = !!value;
  unitAnalysisToggleMap.value = nextMap;
  persistUnitAnalysisToggle(nextMap);
}

function handleUnitAnalysisToggleChange(event) {
  if (!canEditUnitAnalysisToggle.value) return;
  updateUnitAnalysisToggle(event.target.checked);
}

if (!projectKey || !pageKey || !activeSheetKey.value) {
  router.replace({ name: 'projects' });
}

// --- 模板和表格状态 ---
const projectName = computed(() => getProjectNameById(projectKey));
const sheetName = ref('');
const unitName = ref('');
const sheetDisplayName = computed(() => sheetName.value || activeSheetKey.value);

const pageListPath = computed(() => {
  const base = `/projects/${encodeURIComponent(projectKey)}/pages/${encodeURIComponent(pageKey)}/sheets`;
  const q = new URLSearchParams();
  if (pageConfig.value) q.set('config', pageConfig.value);
  if (pageDisplayName.value) q.set('pageName', pageDisplayName.value);
  const qs = q.toString();
  return qs ? `${base}?${qs}` : base;
});

const breadcrumbItems = computed(() => [
  { label: '项目选择', to: '/projects' },
  { label: projectName.value || projectKey, to: `/projects/${encodeURIComponent(projectKey)}/pages` },
  { label: pageDisplayName.value, to: pageListPath.value },
  { label: sheetDisplayName.value, to: null },
]);
const unitId = ref('');
const columns = ref([]);
// 基准列缓存：保存“未替换占位符”的原始列头，便于日历变更时重新计算
const baseColumns = ref([]);
const rows = ref([]);
const templateType = ref('standard'); // 新增：模板类型
const templateDicts = ref({ entries: {}, itemPrimary: null, companyPrimary: null });
const submitTime = ref('');
const refreshCountdown = ref(0);
const linkageMap = ref(new Map());
let isApplyingLinkage = false;
const isSubmitting = ref(false);
// 修正草稿与正式提交分离，仅将服务端授权的数值单元格组成申请。
const correctionMode = ref(false), correctionBusy = ref(false), correctionCells = ref([]);
const ordinaryCorrectionReadonly = ref(false);
const correctionError = ref(''), correctionReason = ref(''), correctionConfirmOpen = ref(false);
let correctionBaseline = null;
const correctionAvailable = computed(() => projectKey === 'daily_report_25_26' && pageKey === 'data_entry' && canSubmitCurrentProject.value);
const correctionCellMap = computed(() => new Map(correctionCells.value.map(c => [`${c.row_index}:${c.col_index}`, c])));
const correctionChanges = computed(() => correctionCells.value.filter(c => {
  const raw = gridSource.value[c.row_index]?.[`c${c.col_index}`];
  const normalized = raw == null || String(raw).trim() === '' ? null : String(raw).trim();
  return normalized === null ? c.old_value !== null : c.old_value === null || Number(normalized) !== Number(c.old_value);
}).map(c => ({ ...c, new_value: gridSource.value[c.row_index]?.[`c${c.col_index}`] ?? null })));

async function refreshCorrectionCells() {
  if (!correctionAvailable.value || !entryDataReady.value || correctionBusy.value) return;
  const context = currentEntryContext.value;
  try {
    const result = await dataCorrectionRequest(`/snapshot?${new URLSearchParams({ sheet_key: activeSheetKey.value, biz_date: bizDate.value })}`);
    if (context !== currentEntryContext.value || !entryDataReady.value) return;
    ordinaryCorrectionReadonly.value = result.ordinary_readonly;
    const pendingClosed = correctionCells.value.some(c => c.pending_request_id && !result.cells.some(n => n.cell_key === c.cell_key && n.pending_request_id));
    if (!correctionMode.value) correctionCells.value = result.cells;
    else {
      const pending = new Map(result.cells.map(c => [c.cell_key, c.pending_request_id]));
      correctionCells.value = correctionCells.value.map(c => ({ ...c, pending_request_id: pending.get(c.cell_key) }));
    }
    correctionError.value = '';
    applyReadonlyToColumns();
    if (pendingClosed && !correctionMode.value && !dirtySheets.size) {
      sheetCache.clear();
      await loadTemplate(null, { preserveDate: true });
    }
  } catch (e) { if (context === currentEntryContext.value) correctionError.value = e.message; }
}

async function onCorrectionButton() {
  if (correctionBusy.value || entryLocked.value) return;
  if (correctionMode.value) {
    if (!correctionChanges.value.length) { correctionError.value = '请先修改需要修正的数值单元格。'; return; }
    correctionError.value = ''; correctionConfirmOpen.value = true; return;
  }
  if (dirtySheets.size && !window.confirm('进入修正模式将重新读取当前表格，放弃未提交的普通修改。是否继续？')) return;
  correctionBusy.value = true;
  try {
    if (!await loadTemplate(null, { preserveDate: true })) return;
    const context = currentEntryContext.value;
    const result = await dataCorrectionRequest(`/snapshot?${new URLSearchParams({ sheet_key: activeSheetKey.value, biz_date: bizDate.value })}`);
    if (context !== currentEntryContext.value || !entryDataReady.value) return;
    correctionCells.value = result.cells;
    ordinaryCorrectionReadonly.value = result.ordinary_readonly;
    // 数值和版本取同一次服务端快照，审批时再检查版本。
    for (const c of result.cells) {
      if (gridSource.value[c.row_index]) gridSource.value[c.row_index][`c${c.col_index}`] = c.old_value ?? '';
    }
    correctionBaseline = JSON.parse(JSON.stringify(gridSource.value));
    correctionMode.value = true; correctionReason.value = ''; correctionError.value = '';
    dirtySheets.delete(activeSheetKey.value);
    applyReadonlyToColumns();
  } catch (e) { correctionError.value = e.message; } finally { correctionBusy.value = false; }
}

function cancelCorrectionDraft() {
  if (correctionBusy.value) return;
  if (correctionBaseline) gridSource.value = correctionBaseline;
  correctionBaseline = null; correctionMode.value = false; correctionConfirmOpen.value = false;
  dirtySheets.delete(activeSheetKey.value); applyReadonlyToColumns();
}

async function submitCorrection() {
  if (correctionBusy.value || !correctionReason.value.trim()) return;
  const body = { sheet_key: activeSheetKey.value, biz_date: bizDate.value, reason: correctionReason.value,
    changes: correctionChanges.value.map(c => ({ row_index: c.row_index, col_index: c.col_index, old_value: c.old_value, new_value: c.new_value, version: c.version })) };
  correctionBusy.value = true;
  try {
    const record = await dataCorrectionRequest('', { method: 'POST', body });
    correctionMode.value = false; correctionConfirmOpen.value = false; correctionBaseline = null;
    sheetCache.clear(); dirtySheets.delete(activeSheetKey.value);
    await loadTemplate(null, { preserveDate: true });
    showSubmitFeedback('success', `修正申请 #${record.id} 已提交，原数据保持不变，等待 Global_admin 确认。`, { autoHide: false });
  } catch (e) { correctionError.value = e.message; } finally { correctionBusy.value = false; }
  await refreshCorrectionCells();
}

function correctionWritable(rowIndex, prop) {
  const cell = correctionCellMap.value.get(`${rowIndex}:${String(prop).replace(/^c/, '')}`);
  return !!cell && !cell.pending_request_id;
}
function guardCorrectionEdit(event) {
  if (!correctionMode.value) return;
  const d = event.detail || {};
  if (correctionBusy.value || !correctionWritable(d.rowIndex, d.prop)) event.preventDefault();
}
function guardCorrectionRangeEdit(event) {
  if (!correctionMode.value) return;
  for (const [ri, values] of Object.entries(event.detail?.data || {})) {
    for (const prop of Object.keys(values)) {
      if (correctionBusy.value || !correctionWritable(Number(ri), prop)) { event.preventDefault(); return; }
    }
  }
}
const submitFeedback = reactive({
  visible: false,
  type: 'success',
  message: '',
});
let submitFeedbackTimer = null;
let refreshCountdownTimer = null;
// --- RevoGrid 状态 ---
const gridColumns = ref([]);
const gridSource = ref([]);
const gridRef = ref(null);
const readOnlyThreshold = ref(1);
const rowLabelIndex = ref(new Map());
const templateValidationRaw = ref(null);
const validationRuleMap = ref(new Map());
const validationDependents = ref(new Map());
const cellValidationMap = ref(new Map());
const virtualValidationRules = ref([]);
const validationEnabled = ref(true);
const sheetValidationEnabled = ref(true);
const sheetValidationLoading = ref(false);
const sheetValidationSaving = ref(false);
const sheetValidationError = ref('');
const validationExplanationMap = ref(new Map());
const validationIssues = computed(() => {
  if (!validationEnabled.value) {
    return [];
  }
  const issues = Array.from(cellValidationMap.value.values());
  return issues.sort((a, b) => {
    if (a.level !== b.level) {
      return a.level === 'error' ? -1 : 1;
    }
    if (a.rowIndex !== b.rowIndex) {
      return a.rowIndex - b.rowIndex;
    }
    if (a.colIndex !== b.colIndex) {
      return a.colIndex - b.colIndex;
    }
    return a.id.localeCompare(b.id);
  });
});
const explanationColumnIndex = computed(() => {
  if (!Array.isArray(columns.value)) return -1;
  for (let i = 0; i < columns.value.length; i += 1) {
    const label = columns.value[i];
    if (typeof label !== 'string') continue;
    const trimmed = label.trim();
    if (!trimmed) continue;
    if (trimmed.includes('解释说明') || trimmed.endsWith('说明')) {
      return i;
    }
  }
  return -1;
});

function resolveIssueExplanationRowIndex(issue) {
  if (issue && issue.rowIndex != null && issue.rowIndex >= 0) {
    return issue.rowIndex;
  }
  const map = validationExplanationMap.value;
  if (!(map instanceof Map) || map.size === 0) {
    return null;
  }
  const normalizedIssueLabel = normalizeRowLabelValue(issue?.rowLabel);
  if (!normalizedIssueLabel) {
    return null;
  }
  const mappedLabel = map.get(normalizedIssueLabel);
  if (!mappedLabel) {
    return null;
  }
  const normalizedMapped = normalizeRowLabelValue(mappedLabel);
  if (!normalizedMapped) {
    return null;
  }
  const targetIndex = rowLabelIndex.value?.get(normalizedMapped);
  return typeof targetIndex === 'number' ? targetIndex : null;
}

function isIssueExplained(issue) {
  if (!issue || issue.level !== 'error') {
    return false;
  }
  const explainCol = explanationColumnIndex.value;
  if (explainCol < 0) {
    return false;
  }
  const targetRowIdx = resolveIssueExplanationRowIndex(issue);
  if (targetRowIdx == null) {
    return false;
  }
  const record = Array.isArray(gridSource.value) ? gridSource.value[targetRowIdx] : null;
  if (!record) {
    return false;
  }
  const raw = record[`c${explainCol}`];
  if (raw == null) {
    return false;
  }
  const text = String(raw).trim();
  return text.length > 0;
}

const blockingValidationIssues = computed(() => {
  if (!validationEnabled.value) {
    return [];
  }
  return validationIssues.value.filter(
    issue => issue.level === 'error' && !isIssueExplained(issue),
  );
});

const hasBlockingValidation = computed(() => blockingValidationIssues.value.length > 0);
const shouldShowSheetValidationToggle = computed(() => activeSheetKey.value !== 'Coal_inventory_Sheet');
const canToggleSheetValidation = computed(() => auth.canManageValidationFor(projectKey));
const sheetValidationToggleDisabled = computed(
  () =>
    !shouldShowSheetValidationToggle.value ||
    !canToggleSheetValidation.value ||
    sheetValidationLoading.value ||
    sheetValidationSaving.value,
);

const isReadOnlyForDate = computed(() => (isDailyPage.value && isUnitScopedEditor.value && bizDate.value !== canonicalBizDate.value) || (!isGlobalAdmin.value && ordinaryCorrectionReadonly.value));
const submitDisabled = computed(() => !canSubmitCurrentProject.value || isReadOnlyForDate.value);
const submitButtonDisabled = computed(() => correctionMode.value || correctionBusy.value || submitDisabled.value || entryLocked.value || hasBlockingValidation.value);

watch(
  () => [isReadOnlyForDate.value, entryLocked.value, isGlobalAdmin.value, correctionMode.value],
  () => applyReadonlyToColumns()
);

// 根据模板类型控制列拉伸行为：常量指标页不拉伸，避免最后一列占满剩余空间
const gridStretch = computed(() => {
  return templateType.value !== 'constant'
});

// --- Helper --- 
function clearRefreshCountdown() {
  if (refreshCountdownTimer !== null) {
    clearInterval(refreshCountdownTimer);
    refreshCountdownTimer = null;
  }
  refreshCountdown.value = 0;
}

function cloneDictValue(value) {
  if (value && typeof value === 'object') {
    try { return JSON.parse(JSON.stringify(value)); } catch (err) { return value; }
  }
  return value;
}

function showSubmitFeedback(type, message, options = {}) {
  const { autoHide = true, duration = 3200 } = options;
  if (submitFeedbackTimer !== null) {
    clearTimeout(submitFeedbackTimer);
    submitFeedbackTimer = null;
  }
  if (autoHide) {
    clearRefreshCountdown();
  }
  submitFeedback.type = type;
  submitFeedback.message = message;
  submitFeedback.visible = true;
  if (autoHide) {
    submitFeedbackTimer = window.setTimeout(() => {
    submitFeedback.visible = false;
    submitFeedbackTimer = null;
  }, duration);
  }
}

function startRefreshCountdown(seconds) {
  clearRefreshCountdown();
  refreshCountdown.value = seconds;
  showSubmitFeedback('success', '提交成功，数据已入库！', { autoHide: false });
  refreshCountdownTimer = window.setInterval(() => {
    if (refreshCountdown.value > 1) {
      refreshCountdown.value -= 1;
      return;
    }
    clearRefreshCountdown();
    if (dirtySheets.size) {
      showSubmitFeedback('success', '提交已完成；检测到新的未提交修改，已保留内容并取消自动刷新。', { autoHide: false });
      return;
    }
    showSubmitFeedback('success', '正在刷新数据，请稍候…', { autoHide: false });
    reloadTemplate()
      .then(() => {
        showSubmitFeedback('success', `数据已刷新（业务日期：${bizDate.value}）。`, { autoHide: true, duration: 2600 });
      })
      .catch((err) => {
        const message = err instanceof Error ? err.message : String(err);
        showSubmitFeedback('error', `刷新失败：${message || '请手动刷新页面'}`);
      });
  }, 1000);
}

function normalizeDictPayload(raw) {
  const cloned = cloneDictValue(raw);
  if (!cloned) return null;
  if (Array.isArray(cloned)) {
    const converted = {};
    for (const entry of cloned) {
      if (!entry) continue;
      if (Array.isArray(entry) && entry.length >= 2) {
        converted[String(entry[0])] = entry[1];
      } else if (typeof entry === 'object') {
        for (const [innerKey, innerValue] of Object.entries(entry)) {
          converted[String(innerKey)] = innerValue;
        }
      }
    }
    return Object.keys(converted).length ? converted : null;
  }
  if (typeof cloned === 'object') {
    return cloned;
  }
  return null;
}

function normalizeExplanationMapping(raw) {
  const map = new Map();
  if (!raw || typeof raw !== 'object') {
    return map;
  }
  Object.entries(raw).forEach(([ruleLabel, explanationLabel]) => {
    const normalizedRule = normalizeRowLabelValue(ruleLabel);
    const normalizedExplanation = normalizeRowLabelValue(explanationLabel);
    if (normalizedRule && normalizedExplanation) {
      map.set(normalizedRule, normalizedExplanation);
    }
  });
  return map;
}

function resolveValidationEnabledFlag(payload) {
  if (!payload || typeof payload !== 'object') return true;
  const keys = ['validation_enabled', 'enable_validation', '校验开关'];
  for (const key of keys) {
    if (!Object.prototype.hasOwnProperty.call(payload, key)) continue;
    const raw = payload[key];
    if (typeof raw === 'boolean') return raw;
    if (typeof raw === 'number') return Boolean(raw);
    if (typeof raw === 'string') {
      const lowered = raw.trim().toLowerCase();
      if (['false', '0', 'no', 'off'].includes(lowered)) return false;
      if (['true', '1', 'yes', 'on'].includes(lowered)) return true;
    }
  }
  return true;
}

function pickLinkageDict(source) {
  if (!source || typeof source !== 'object') return null;
  if (source.linkage_dict && typeof source.linkage_dict === 'object') {
    return source.linkage_dict;
  }
  if (source.entries && typeof source.entries === 'object') {
    const nested = source.entries.linkage_dict;
    if (nested && typeof nested === 'object') {
      return nested;
    }
  }
  if (source['指标联动'] && typeof source['指标联动'] === 'object') {
    return source['指标联动'];
  }
  return null;
}

function ensureLinkedRowsAligned() {
  const map = linkageMap.value;
  if (!(map instanceof Map) || map.size === 0) return;
  if (!Array.isArray(gridSource.value) || !Array.isArray(columns.value)) return;
  const readonlyLimit = resolveReadonlyLimit(columns.value);
  const startCol = Math.max(readonlyLimit + 1, 2);
  const totalColumns = columns.value.length;
  if (startCol >= totalColumns) return;
  const updatedRows = new Set();
  const processedPairs = new Set();
  map.forEach((neighbors, srcIdx) => {
    const sourceRow = gridSource.value?.[srcIdx];
    if (!sourceRow) return;
    neighbors.forEach((dstIdx) => {
      const targetRow = gridSource.value?.[dstIdx];
      if (!targetRow) return;
      const pairKey = srcIdx < dstIdx ? `${srcIdx}-${dstIdx}` : `${dstIdx}-${srcIdx}`;
      if (processedPairs.has(pairKey)) return;
      processedPairs.add(pairKey);
      for (let col = startCol; col < totalColumns; col += 1) {
        const propKey = `c${col}`;
        targetRow[propKey] = sourceRow[propKey];
      }
      updatedRows.add(srcIdx);
      updatedRows.add(dstIdx);
    });
  });
  if (updatedRows.size > 0) {
    gridSource.value = gridSource.value.map((row, idx) => {
      if (!updatedRows.has(idx)) return row;
      if (row && typeof row === 'object') {
        return { ...row };
      }
      return row ?? {};
    });
    if (validationEnabled.value) {
      runFullValidation();
    }
  }
}

function rebuildLinkageMapFromPayload(rowsCandidate, dictSource, options = {}) {
  const { syncGrid = false } = options;
  const map = new Map();
  const linkage = pickLinkageDict(dictSource);
  const rowsArray = Array.isArray(rowsCandidate) ? rowsCandidate : [];
  if (linkage && rowsArray.length) {
    const labelIndex = new Map();
    rowsArray.forEach((row, idx) => {
      if (!Array.isArray(row)) return;
      const rawLabel = row[0];
      const label = typeof rawLabel === 'string'
        ? rawLabel.trim()
        : rawLabel != null
          ? String(rawLabel).trim()
          : '';
      if (label) {
        labelIndex.set(label, idx);
      }
    });
    Object.entries(linkage).forEach(([srcLabelRaw, targetsRaw]) => {
      const srcLabel = (srcLabelRaw ?? '').toString().trim();
      if (!srcLabel) return;
      const srcIdx = labelIndex.get(srcLabel);
      if (srcIdx == null) return;
      const targets = Array.isArray(targetsRaw) ? targetsRaw : [targetsRaw];
      targets.forEach((targetLabelRaw) => {
        const targetLabel = (targetLabelRaw ?? '').toString().trim();
        if (!targetLabel) return;
        const targetIdx = labelIndex.get(targetLabel);
        if (targetIdx == null) return;
        if (!map.has(srcIdx)) map.set(srcIdx, new Set());
        map.get(srcIdx).add(targetIdx);
        if (!map.has(targetIdx)) map.set(targetIdx, new Set());
        map.get(targetIdx).add(srcIdx);
      });
    });
  }
  linkageMap.value = map;
  if (syncGrid) {
    ensureLinkedRowsAligned();
  }
}

// --- 数据校验 ---
function normalizeRowLabelValue(label) {
  if (label == null) return '';
  if (typeof label === 'string') return label.trim();
  return String(label).trim();
}

function getRowLabelByIndex(rowIdx) {
  const row = rows.value?.[rowIdx];
  const raw = Array.isArray(row) ? row[0] : row?.c0;
  const normalized = normalizeRowLabelValue(raw);
  return normalized || `第 ${rowIdx + 1} 行`;
}

function getColumnLabel(colIdx) {
  if (!Array.isArray(columns.value)) return `列 ${colIdx + 1}`;
  const raw = columns.value[colIdx];
  if (typeof raw === 'string' && raw.trim()) {
    return raw.trim();
  }
  return `列 ${colIdx + 1}`;
}

function getDefaultDataColumnsIndexes() {
  if (!Array.isArray(columns.value) || !columns.value.length) return [];
  const total = columns.value.length;
  const start = Math.max(readOnlyThreshold.value + 1, 2);
  const result = [];
  for (let ci = start; ci < total; ci += 1) {
    result.push(ci);
  }
  return result;
}

function getRowIndexByLabel(label) {
  if (!label) return null;
  const normalized = normalizeRowLabelValue(label);
  if (!normalized) return null;
  return rowLabelIndex.value.get(normalized);
}

function getRowValueByLabel(label, columnIndex) {
  const rowIdx = getRowIndexByLabel(label);
  if (rowIdx == null) return null;
  return getCellNumericValue(rowIdx, columnIndex);
}

function parseNumericValue(value) {
  if (value == null) return null;
  if (typeof value === 'number') {
    return Number.isFinite(value) ? value : null;
  }
  const str = String(value).trim();
  if (!str) return null;
  const normalized = str.replace(/[,，]/g, '').replace(/％$/, '');
  if (!normalized) return null;
  const num = Number(normalized);
  return Number.isFinite(num) ? num : null;
}

function formatNumericDisplay(value, options = {}) {
  const num = Number(value);
  if (!Number.isFinite(num)) return '';
  const { maximumFractionDigits = Math.abs(num) >= 1 ? 2 : 4 } = options;
  try {
    return num.toLocaleString('zh-CN', {
      minimumFractionDigits: 0,
      maximumFractionDigits,
    });
  } catch {
    const digits = Math.min(Math.max(maximumFractionDigits, 0), 6);
    return num.toFixed(digits);
  }
}

function formatViolationDetail(rule, violation) {
  if (!violation) return '';
  const parts = [];
  if (typeof violation.cellValue === 'number' && Number.isFinite(violation.cellValue)) {
    parts.push(`当前值：${formatNumericDisplay(violation.cellValue)}`);
  }
  const isExpressionReason = typeof violation.reason === 'string' && violation.reason.startsWith('expression');
  if (isExpressionReason && typeof violation.actual === 'number' && Number.isFinite(violation.actual)) {
    parts.push(`计算结果：${formatNumericDisplay(violation.actual)}`);
  }
  const isRatioReason = typeof violation.reason === 'string' && violation.reason.includes('ratio');
  if (isRatioReason && typeof violation.actual === 'number' && Number.isFinite(violation.actual)) {
    parts.push(`当前比例：${formatNumericDisplay(violation.actual, { maximumFractionDigits: 4 })}`);
  }
  if (typeof violation.referenceValue === 'number' && Number.isFinite(violation.referenceValue)) {
    const refLabel = violation.referenceColumnLabel || rule.referenceLabel || '参照值';
    parts.push(`${refLabel}：${formatNumericDisplay(violation.referenceValue)}`);
  }
  if (!parts.length && typeof violation.actual === 'number' && Number.isFinite(violation.actual)) {
    parts.push(`当前值：${formatNumericDisplay(violation.actual)}`);
  }
  return parts.length ? `（${parts.join('，')}）` : '';
}

function compileRuleExpression(expression) {
  if (!expression || typeof expression !== 'string') return null;
  try {
    const fn = new Function(
      'ctx',
      `
        const { value, columnIndex } = ctx;
        return (${expression});
      `
    );
    return (ctx) => {
      try {
        const result = fn(ctx || {});
        if (typeof result === 'number' && Number.isFinite(result)) {
          return result;
        }
        return null;
      } catch {
        return null;
      }
    };
  } catch {
    return null;
  }
}

function evaluateExpressionRule(rule, columnIndex) {
  if (!rule || typeof rule.compiledExpression !== 'function') return null;
  const evaluator = rule.compiledExpression;
  const ctx = {
    columnIndex,
    value: (label, overrideColumn) => {
      const targetColumn = typeof overrideColumn === 'number' ? overrideColumn : columnIndex;
      return getRowValueByLabel(label, targetColumn);
    },
  };
  const result = evaluator(ctx);
  if (typeof result === 'number' && Number.isFinite(result)) {
    return result;
  }
  return parseNumericValue(result);
}

function getCellNumericValue(rowIdx, colIdx) {
  const record = Array.isArray(gridSource.value) ? gridSource.value[rowIdx] : null;
  if (!record) return null;
  const prop = `c${colIdx}`;
  const raw = record[prop];
  return parseNumericValue(raw);
}

function getRuleColumns(rule) {
  if (rule && Array.isArray(rule.columns) && rule.columns.length) {
    return rule.columns;
  }
  return getDefaultDataColumnsIndexes();
}

function collectRuleIssues(rule, rowIdx) {
  const issues = [];
  const columns = getRuleColumns(rule);
  const targetRowIdx = typeof rowIdx === 'number' ? rowIdx : (typeof rule.rowIndex === 'number' ? rule.rowIndex : null);
  const rowLabel = targetRowIdx != null ? getRowLabelByIndex(targetRowIdx) : (rule.targetLabel || '系统校验');
  columns.forEach((colIdx) => {
    const violation = evaluateRule(rule, targetRowIdx, colIdx);
    if (!violation) return;
    const columnLabel = getColumnLabel(colIdx);
    const baseMessage = rule.message || buildDefaultRuleMessage(rule, columnLabel, violation);
    const detail = formatViolationDetail(rule, violation);
    const message = detail ? `${baseMessage}${detail}` : baseMessage;
    const keyPrefix = targetRowIdx != null ? `${targetRowIdx}` : `virtual:${rule.id}`;
    const key = `${keyPrefix}:${colIdx}:${rule.id}`;
    issues.push({
      key,
      issue: {
        id: key,
        rowIndex: targetRowIdx ?? -1,
        colIndex: colIdx,
        rowLabel,
        columnLabel,
        level: rule.level,
        message: message || `${columnLabel} 未通过校验`,
      },
    });
  });
  return issues;
}

function clearIssuesByPrefix(map, prefix) {
  if (!map || !map.size) return { map, mutated: false };
  const next = new Map();
  let mutated = false;
  map.forEach((value, key) => {
    if (key.startsWith(prefix)) {
      mutated = true;
      return;
    }
    next.set(key, value);
  });
  return { map: mutated ? next : map, mutated };
}

function applyIssues(map, issues) {
  if (!issues.length) return { map, mutated: false };
  const next = map instanceof Map ? new Map(map) : new Map();
  issues.forEach(({ key, issue }) => {
    next.set(key, issue);
  });
  return { map: next, mutated: true };
}

function revalidateVirtualRulesForRow(rowIdx, workingMap = cellValidationMap.value) {
  if (!validationEnabled.value || !Array.isArray(virtualValidationRules.value) || !virtualValidationRules.value.length) {
    return { map: workingMap, mutated: false };
  }
  const targetRules = virtualValidationRules.value.filter(rule => rule.dependencies?.has(rowIdx));
  if (!targetRules.length) return { map: workingMap, mutated: false };
  let currentMap = workingMap instanceof Map ? workingMap : new Map();
  let mutated = false;
  targetRules.forEach((rule) => {
    const prefix = `virtual:${rule.id}:`;
    const cleared = clearIssuesByPrefix(currentMap, prefix);
    currentMap = cleared.map;
    mutated = mutated || cleared.mutated;
    const issues = collectRuleIssues(rule, null);
    const applied = applyIssues(currentMap, issues);
    currentMap = applied.map;
    mutated = mutated || applied.mutated;
  });
  return { map: currentMap, mutated };
}

function registerRowDependency(dependentsMap, dependencyIdx, targetRowIdx) {
  if (dependencyIdx == null || targetRowIdx == null) {
    return;
  }
  if (!dependentsMap.has(dependencyIdx)) {
    dependentsMap.set(dependencyIdx, new Set());
  }
  dependentsMap.get(dependencyIdx).add(targetRowIdx);
}

function clearAllValidationIssues() {
  if (cellValidationMap.value.size) {
    cellValidationMap.value = new Map();
  }
}

function rebuildValidationRulesFromRows(rowsPayload = rows.value) {
  if (!validationEnabled.value || templateType.value !== 'standard') {
    validationRuleMap.value = new Map();
    validationDependents.value = new Map();
    virtualValidationRules.value = [];
    clearAllValidationIssues();
    return;
  }
  const rawRules = templateValidationRaw.value;
  if (!rawRules || typeof rawRules !== 'object' || !Array.isArray(rowsPayload)) {
    validationRuleMap.value = new Map();
    validationDependents.value = new Map();
    virtualValidationRules.value = [];
    clearAllValidationIssues();
    return;
  }
  const labelIndex = new Map();
  rowsPayload.forEach((row, idx) => {
    const label = Array.isArray(row) ? row[0] : row?.c0;
    const normalized = normalizeRowLabelValue(label);
    if (normalized) {
      labelIndex.set(normalized, idx);
    }
  });
  rowLabelIndex.value = labelIndex;
  const totalColumns = Array.isArray(columns.value) ? columns.value.length : 0;
  const defaultColumns = getDefaultDataColumnsIndexes();
  const ruleMap = new Map();
  const dependents = new Map();
  const virtualRules = [];
  let ruleSerial = 0;
  Object.entries(rawRules).forEach(([rawLabel, definitions]) => {
    const normalizedLabel = normalizeRowLabelValue(rawLabel);
    if (!normalizedLabel) return;
    const rowIdx = labelIndex.get(normalizedLabel);
    const list = Array.isArray(definitions) ? definitions : [definitions];
    list.forEach((definition) => {
      if (!definition || typeof definition !== 'object') return;
      ruleSerial += 1;
      const normalizedRule = normalizeRuleDefinition(definition, {
        rowIdx,
        totalColumns,
        defaultColumns,
        labelIndex,
        ruleId: `rule_${rowIdx ?? 'virtual'}_${ruleSerial}`,
        ruleLabel: normalizedLabel,
      });
      if (!normalizedRule) return;
      if (normalizedRule.virtual && normalizedRule.rowIndex == null) {
        normalizedRule.targetLabel = normalizedRule.targetLabel || normalizedLabel || normalizedRule.id;
        virtualRules.push(normalizedRule);
        return;
      }
      const targetRowIdx = normalizedRule.rowIndex != null ? normalizedRule.rowIndex : rowIdx;
      if (targetRowIdx == null) {
        normalizedRule.targetLabel = normalizedRule.targetLabel || normalizedLabel || normalizedRule.id;
        virtualRules.push(normalizedRule);
        return;
      }
      if (!ruleMap.has(targetRowIdx)) {
        ruleMap.set(targetRowIdx, []);
      }
      ruleMap.get(targetRowIdx).push(normalizedRule);
      if (normalizedRule.referenceRowIndex != null) {
        registerRowDependency(dependents, normalizedRule.referenceRowIndex, targetRowIdx);
      }
      if (normalizedRule.dependencies && normalizedRule.dependencies.size) {
        normalizedRule.dependencies.forEach((depIdx) => {
          registerRowDependency(dependents, depIdx, targetRowIdx);
        });
      }
    });
  });
  validationRuleMap.value = ruleMap;
  validationDependents.value = dependents;
  virtualValidationRules.value = virtualRules;
}

function normalizeRuleDefinition(definition, context) {
  const type = typeof definition.type === 'string'
    ? definition.type.toLowerCase()
    : 'number_range';
  const normalized = {
    id: context.ruleId,
    type,
    level: definition.level === 'warning' ? 'warning' : 'error',
    columns: resolveColumnIndexes(definition.columns, context),
    min: typeof definition.min === 'number' ? definition.min : null,
    max: typeof definition.max === 'number' ? definition.max : null,
    allowEmpty: definition.allow_empty === false ? false : true,
    referenceRowIndex: null,
    referenceLabel: '',
    tolerance: typeof definition.tolerance === 'number' ? definition.tolerance : 0,
    message: typeof definition.message === 'string' ? definition.message.trim() : '',
    referenceColumn: resolveSingleColumnIndex(
      definition.reference_column ?? definition.compare_column ?? definition.peer_column,
      context
    ),
    minRatio: typeof definition.min_ratio === 'number' ? definition.min_ratio : null,
    maxRatio: typeof definition.max_ratio === 'number' ? definition.max_ratio : null,
    compiledExpression: null,
    expression: typeof definition.expression === 'string' ? definition.expression.trim() : '',
    dependencies: new Set(),
    rowIndex: typeof context.rowIdx === 'number' ? context.rowIdx : null,
    virtual: definition.virtual === true || context.rowIdx == null,
    targetLabel: typeof definition.target_label === 'string' && definition.target_label.trim()
      ? definition.target_label.trim()
      : (typeof context.ruleLabel === 'string' ? context.ruleLabel : ''),
  };
  if (!normalized.columns.length) {
    normalized.columns = context.defaultColumns.slice();
  }
  if (definition.reference_row || definition.reference_label) {
    const referenceLabel = normalizeRowLabelValue(definition.reference_row || definition.reference_label);
    if (referenceLabel) {
      const idx = context.labelIndex.get(referenceLabel);
      if (idx != null) {
        normalized.referenceRowIndex = idx;
        normalized.referenceLabel = referenceLabel;
        normalized.dependencies.add(idx);
      }
    }
  }
  if (Array.isArray(definition.depends_on)) {
    definition.depends_on.forEach((labelRaw) => {
      const label = normalizeRowLabelValue(labelRaw);
      if (!label) return;
      const idx = context.labelIndex.get(label);
      if (idx != null) {
        normalized.dependencies.add(idx);
      }
    });
  }
  if (normalized.expression && (type === 'expression_range' || type === 'expression')) {
    normalized.compiledExpression = compileRuleExpression(normalized.expression);
  }
  if (normalized.columns.length === 0) {
    return null;
  }
  return normalized;
}

function resolveColumnIndexes(columnsDef, context) {
  if (!context || typeof context.totalColumns !== 'number') return [];
  const max = context.totalColumns;
  const validIndexes = [];
  const appendIndex = (value) => {
    const idx = Number(value);
    if (Number.isInteger(idx) && idx >= 0 && idx < max) {
      validIndexes.push(idx);
    }
  };
  if (Array.isArray(columnsDef)) {
    columnsDef.forEach(appendIndex);
    return validIndexes;
  }
  if (typeof columnsDef === 'number') {
    appendIndex(columnsDef);
    return validIndexes;
  }
  if (typeof columnsDef === 'string') {
    const lowered = columnsDef.toLowerCase();
    if (lowered === 'all' || lowered === 'data' || lowered === 'all_data') {
      return context.defaultColumns.slice();
    }
  }
  return [];
}

function resolveSingleColumnIndex(columnDef, context) {
  if (!context || typeof context.totalColumns !== 'number') return null;
  const max = context.totalColumns;
  if (typeof columnDef === 'number' && Number.isInteger(columnDef) && columnDef >= 0 && columnDef < max) {
    return columnDef;
  }
  if (typeof columnDef === 'string') {
    const trimmed = columnDef.trim();
    if (/^\\d+$/.test(trimmed)) {
      const idx = Number(trimmed);
      return Number.isInteger(idx) && idx >= 0 && idx < max ? idx : null;
    }
    const byName = findColumnIndexByName(trimmed);
    if (byName != null) return byName;
  }
  return null;
}

function findColumnIndexByName(name) {
  if (!name || !Array.isArray(columns.value)) return null;
  const target = String(name).trim();
  if (!target) return null;
  for (let i = 0; i < columns.value.length; i += 1) {
    const label = String(columns.value[i] ?? '').trim();
    if (label === target) return i;
  }
  return null;
}

function runFullValidation() {
  if (!validationEnabled.value || templateType.value !== 'standard') {
    clearAllValidationIssues();
    return;
  }
  const ruleMap = validationRuleMap.value;
  const hasVirtual = Array.isArray(virtualValidationRules.value) && virtualValidationRules.value.length > 0;
  if (!(ruleMap instanceof Map) || ruleMap.size === 0) {
    if (!hasVirtual) {
      clearAllValidationIssues();
      return;
    }
  }
  const nextIssues = new Map();
  ruleMap.forEach((ruleList, rowIdx) => {
    ruleList.forEach((rule) => {
      const issues = collectRuleIssues(rule, rowIdx);
      issues.forEach(({ key, issue }) => {
        nextIssues.set(key, issue);
      });
    });
  });
  if (hasVirtual) {
    virtualValidationRules.value.forEach((rule) => {
      const issues = collectRuleIssues(rule, null);
      issues.forEach(({ key, issue }) => {
        nextIssues.set(key, issue);
      });
    });
  }
  cellValidationMap.value = nextIssues;
}

function evaluateRule(rule, rowIdx, colIdx) {
  const numericValue = getCellNumericValue(rowIdx, colIdx);
  if (rule.type === 'number_range') {
    if (numericValue == null) {
      if (rule.allowEmpty === false) {
        return { reason: 'required' };
      }
      return null;
    }
    if (typeof rule.min === 'number' && numericValue < rule.min) {
      return { reason: 'min', expected: rule.min, actual: numericValue, cellValue: numericValue };
    }
    if (typeof rule.max === 'number' && numericValue > rule.max) {
      return { reason: 'max', expected: rule.max, actual: numericValue, cellValue: numericValue };
    }
    return null;
  }
  if (rule.type === 'less_equal_than') {
    if (numericValue == null || rule.referenceRowIndex == null) {
      return null;
    }
    const referenceValue = getCellNumericValue(rule.referenceRowIndex, colIdx);
    if (referenceValue == null) {
      return null;
    }
    const tolerance = typeof rule.tolerance === 'number' ? rule.tolerance : 0;
    if (numericValue > referenceValue + tolerance) {
      return {
        reason: 'greater_than_reference',
        referenceValue,
        cellValue: numericValue,
      };
    }
    return null;
  }
  if (rule.type === 'column_ratio') {
    if (numericValue == null) {
      if (rule.allowEmpty === false) {
        return { reason: 'required' };
      }
      return null;
    }
    if (rule.referenceColumn == null) {
      return null;
    }
    const referenceValue = getCellNumericValue(rowIdx, rule.referenceColumn);
    if (referenceValue == null || referenceValue === 0) {
      return null;
    }
    const ratio = numericValue / referenceValue;
    if (typeof rule.minRatio === 'number' && ratio < rule.minRatio) {
      return {
        reason: 'ratio_min',
        expected: rule.minRatio,
        actual: ratio,
        referenceColumnLabel: getColumnLabel(rule.referenceColumn),
        cellValue: numericValue,
        referenceValue,
      };
    }
    if (typeof rule.maxRatio === 'number' && ratio > rule.maxRatio) {
      return {
        reason: 'ratio_max',
        expected: rule.maxRatio,
        actual: ratio,
        referenceColumnLabel: getColumnLabel(rule.referenceColumn),
        cellValue: numericValue,
        referenceValue,
      };
    }
    return null;
  }
  if (rule.type === 'expression_range' || rule.type === 'expression') {
    const expressionValue = evaluateExpressionRule(rule, colIdx);
    if (expressionValue == null) {
      if (rule.allowEmpty === false) {
        return { reason: 'expression_required' };
      }
      return null;
    }
    if (typeof rule.min === 'number' && expressionValue < rule.min) {
      return {
        reason: 'expression_min',
        expected: rule.min,
        actual: expressionValue,
        expressionValue,
      };
    }
    if (typeof rule.max === 'number' && expressionValue > rule.max) {
      return {
        reason: 'expression_max',
        expected: rule.max,
        actual: expressionValue,
        expressionValue,
      };
    }
    if (rule.referenceColumn != null && (typeof rule.minRatio === 'number' || typeof rule.maxRatio === 'number')) {
      const referenceValue = evaluateExpressionRule(rule, rule.referenceColumn);
      if (referenceValue != null && referenceValue !== 0) {
        const ratio = expressionValue / referenceValue;
        if (typeof rule.minRatio === 'number' && ratio < rule.minRatio) {
          return {
            reason: 'expression_ratio_min',
            expected: rule.minRatio,
            actual: ratio,
            referenceColumnLabel: getColumnLabel(rule.referenceColumn),
            expressionValue,
            referenceValue,
          };
        }
        if (typeof rule.maxRatio === 'number' && ratio > rule.maxRatio) {
          return {
            reason: 'expression_ratio_max',
            expected: rule.maxRatio,
            actual: ratio,
            referenceColumnLabel: getColumnLabel(rule.referenceColumn),
            expressionValue,
            referenceValue,
          };
        }
      }
    }
    return null;
  }
  return null;
}

function buildDefaultRuleMessage(rule, columnLabel, violation) {
  if (!violation) return '';
  if (rule.type === 'number_range') {
    if (violation.reason === 'required') {
      return `${columnLabel} 不能为空`;
    }
    if (violation.reason === 'min') {
      return `${columnLabel} 不得小于 ${violation.expected}`;
    }
    if (violation.reason === 'max') {
      return `${columnLabel} 不得大于 ${violation.expected}`;
    }
  }
  if (rule.type === 'less_equal_than') {
    const referenceLabel = rule.referenceLabel || '参照指标';
    return `${columnLabel} 不得大于 ${referenceLabel}`;
  }
  if (rule.type === 'column_ratio') {
    const referenceColumnLabel = violation.referenceColumnLabel || '参照列';
    if (violation.reason === 'ratio_min') {
      return `${columnLabel} 相比 ${referenceColumnLabel} 的比例不得低于 ${violation.expected}`;
    }
    if (violation.reason === 'ratio_max') {
      return `${columnLabel} 相比 ${referenceColumnLabel} 的比例不得高于 ${violation.expected}`;
    }
  }
  if (rule.type === 'expression_range' || rule.type === 'expression') {
    if (violation.reason === 'expression_required') {
      return `${columnLabel} 的计算结果不能为空`;
    }
    if (violation.reason === 'expression_min') {
      return `${columnLabel} 的计算结果不得小于 ${violation.expected}`;
    }
    if (violation.reason === 'expression_max') {
      return `${columnLabel} 的计算结果不得大于 ${violation.expected}`;
    }
    if (violation.reason === 'expression_ratio_min') {
      const ref = violation.referenceColumnLabel || '参照列';
      return `${columnLabel} 相比 ${ref} 的计算结果比例不得低于 ${violation.expected}`;
    }
    if (violation.reason === 'expression_ratio_max') {
      const ref = violation.referenceColumnLabel || '参照列';
      return `${columnLabel} 相比 ${ref} 的计算结果比例不得高于 ${violation.expected}`;
    }
  }
  return `${columnLabel} 未通过校验`;
}

function validateRow(rowIdx) {
  if (!validationEnabled.value || templateType.value !== 'standard') {
    return;
  }
  const ruleList = validationRuleMap.value.get(rowIdx);
  const currentIssues = cellValidationMap.value;
  const cleared = clearIssuesByPrefix(currentIssues, `${rowIdx}:`);
  let workingMap = cleared.map;
  let mutated = cleared.mutated;
  if (ruleList && ruleList.length) {
    const newIssues = [];
    ruleList.forEach((rule) => {
      newIssues.push(...collectRuleIssues(rule, rowIdx));
    });
    const applied = applyIssues(workingMap, newIssues);
    workingMap = applied.map;
    mutated = mutated || applied.mutated;
  }
  const virtualResult = revalidateVirtualRulesForRow(rowIdx, workingMap);
  workingMap = virtualResult.map;
  mutated = mutated || virtualResult.mutated;
  if (mutated) {
    cellValidationMap.value = workingMap;
  }
}

function resolveReadonlyLimit(columnList) {
  if (!Array.isArray(columnList)) {
    return 1;
  }
  const targetIndex = columnList.findIndex(col => {
    if (typeof col !== 'string') return false;
    return col.trim().includes('计量单位');
  });
  return targetIndex >= 0 ? targetIndex : 1;
}

// 智能识别“同期值”列索引（对除 Global_admin 之外全量锁定只读）
function isPeerColumnIndex(index, colName = null) {
  // 1. 优先检查原始未替换占位符的列名
  const rawName = Array.isArray(baseColumns.value) ? baseColumns.value[index] : null;
  if (typeof rawName === 'string') {
    if (rawName.includes('同期') || rawName.includes('去年') || rawName.includes('同供暖期')) return true;
  }
  // 2. 检查当前显示的列名或日期
  const currentName = colName || (Array.isArray(columns.value) ? columns.value[index] : null);
  if (typeof currentName === 'string') {
    if (currentName.includes('同期') || currentName.includes('去年') || currentName.includes('同供暖期')) return true;
    const peerStr = peerDateYYYYMMDD(bizDate.value);
    if (peerStr && currentName.includes(peerStr)) return true;
  }
  // 3. 5 列标准日报表 (项目, 计量单位, 本期日, 同期日, 解释说明) -> 第 3 列固定为同期日
  if (isDailyPage.value && Array.isArray(columns.value) && columns.value.length === 5 && index === 3) {
    return true;
  }
  // 4. 常量指标表：最后一列为同供暖期/同期值列
  if (templateType.value === 'constant') {
    const cols = Array.isArray(columns.value) && columns.value.length ? columns.value : (Array.isArray(baseColumns.value) ? baseColumns.value : []);
    if (Array.isArray(cols) && cols.length > 0) {
      const limit = resolveReadonlyLimit(cols);
      if (index === cols.length - 1 && index > limit) {
        return true;
      }
    }
  }
  return false;
}

function applyReadonlyToColumns() {
  if (!Array.isArray(gridColumns.value)) return;
  const shouldLockAll = (!correctionMode.value && isReadOnlyForDate.value) || entryLocked.value;
  gridColumns.value = gridColumns.value.map((def, index) => {
    const isBaseLocked = index <= readOnlyThreshold.value;
    let locked = isBaseLocked || shouldLockAll;
    // 同期值字段权限控制：除 Global_admin 之外，全量强制设为只读不可修改
    if (!correctionMode.value && !isGlobalAdmin.value && isPeerColumnIndex(index, def.name)) {
      locked = true;
    }
    const originalProperties = Object.prototype.hasOwnProperty.call(def, '__correctionProperties') ? def.__correctionProperties : def.cellProperties;
    const decorated = { ...def, __correctionProperties: originalProperties,
      cellProperties: props => {
        const original = originalProperties?.(props) || {};
        const pending = correctionCellMap.value.get(`${props.rowIndex}:${index}`)?.pending_request_id;
        return pending ? { ...original, style: { ...(original.style || {}), boxShadow: 'inset 0 0 0 2px #2563eb' }, title: `修正申请 #${pending} 待审批` } : original;
      } };
    if (correctionMode.value) return { ...decorated, readonly: props => shouldLockAll || !correctionWritable(props.rowIndex, `c${index}`), __locked: isBaseLocked };
    const currentReadonly = def.readonly === undefined ? false : def.readonly;
    const currentLocked = def.__locked === undefined ? false : def.__locked;
    if (currentReadonly === locked && currentLocked === isBaseLocked) {
      return decorated;
    }
    return { ...decorated, readonly: locked, __locked: isBaseLocked };
  });
}

async function loadSheetValidationSwitch() {
  if (!shouldShowSheetValidationToggle.value || !projectKey || !activeSheetKey.value) {
    sheetValidationEnabled.value = true;
    return;
  }
  sheetValidationLoading.value = true;
  sheetValidationError.value = '';
  try {
    const payload = await getSheetValidationSwitch(projectKey, activeSheetKey.value, { config: pageConfig.value });
    sheetValidationEnabled.value = Boolean(payload?.validation_enabled ?? true);
  } catch (err) {
    console.error(err);
    sheetValidationError.value = err instanceof Error ? err.message : String(err);
  } finally {
    sheetValidationLoading.value = false;
  }
}

async function updateSheetValidationSwitch(nextValue) {
  if (
    !shouldShowSheetValidationToggle.value ||
    !canToggleSheetValidation.value ||
    !projectKey ||
    !activeSheetKey.value
  ) {
    return;
  }
  sheetValidationSaving.value = true;
  const previous = sheetValidationEnabled.value;
  sheetValidationEnabled.value = nextValue;
  try {
    await setSheetValidationSwitch(projectKey, activeSheetKey.value, nextValue, { config: pageConfig.value });
    await reloadTemplate();
    await loadSheetValidationSwitch();
  } catch (err) {
    console.error(err);
    sheetValidationEnabled.value = previous;
  } finally {
    sheetValidationSaving.value = false;
  }
}

function onSheetValidationToggle(event) {
  if (sheetValidationToggleDisabled.value) {
    if (event?.target) {
      event.target.checked = sheetValidationEnabled.value;
    }
    return;
  }
  const checked = Boolean(event?.target?.checked);
  updateSheetValidationSwitch(checked);
}

async function loadSheetAiSwitch() {
  if (!projectKey || !activeSheetKey.value) {
    sheetAiReportEnabled.value = false
    return
  }
  sheetAiSwitchLoading.value = true
  try {
    const payload = await getSheetAiSwitch(projectKey, activeSheetKey.value, { config: pageConfig.value })
    sheetAiReportEnabled.value = Boolean(payload?.ai_report_enabled)
  } catch (err) {
    // fail silently or log
    console.error('Failed to load AI switch:', err)
  } finally {
    sheetAiSwitchLoading.value = false
  }
}

async function updateSheetAiSwitch(nextValue) {
  if (!projectKey || !activeSheetKey.value || !shouldShowSheetAiToggle.value) return
  sheetAiSwitchSaving.value = true
  const previous = sheetAiReportEnabled.value
  sheetAiReportEnabled.value = nextValue
  try {
    await setSheetAiSwitch(projectKey, activeSheetKey.value, nextValue, { config: pageConfig.value })
  } catch (err) {
    console.error('Failed to save AI switch:', err)
    sheetAiReportEnabled.value = previous
    alert('更新 AI 开关失败：' + (err.message || '未知错误'))
  } finally {
    sheetAiSwitchSaving.value = false
  }
}

function onSheetAiToggle(event) {
  if (sheetAiToggleDisabled.value) {
    if (event?.target) event.target.checked = sheetAiReportEnabled.value
    return
  }
  const checked = Boolean(event?.target?.checked)
  updateSheetAiSwitch(checked)
}

// --- 渲染逻辑：标准模板 ---
async function setupStandardGrid(tpl) {
  const readonlyLimit = resolveReadonlyLimit(tpl.columns);
  readOnlyThreshold.value = readonlyLimit;
  const isConstant = templateType.value === 'constant';
  gridColumns.value = tpl.columns.map((colName, index) => {
    const isConstantPeerColumn = isConstant && (index === tpl.columns.length - 1) && (index > readonlyLimit);
    const isPeer = isPeerColumnIndex(index, colName) || isConstantPeerColumn;
    const isBaseLocked = index <= readonlyLimit;
    const locked = isBaseLocked || (!isGlobalAdmin.value && isPeer);
    return {
      prop: `c${index}`,
      name: String(colName ?? ''),
      autoSize: true,
      minSize: index === 0 ? 160 : 120,
      __locked: isBaseLocked,
      readonly: locked || isReadOnlyForDate.value,
      cellProperties: makeComplaintCellProperties(index),
    };
  });
  applyReadonlyToColumns();

  const src = tpl.rows.map(row => {
    const record = {};
    for (let ci = 0; ci < tpl.columns.length; ci++) {
      record[`c${ci}`] = row?.[ci] ?? '';
    }
    return record;
  });
  gridSource.value = src;
  await autoSizeFirstColumn();
}

// --- 渲染逻辑：交叉表模板 (煤炭库存) ---
async function setupCrosstabGrid(tpl) {
  const readonlyLimit = resolveReadonlyLimit(tpl.columns);
  readOnlyThreshold.value = readonlyLimit;
  gridColumns.value = tpl.columns.map((name, index) => ({
    prop: `c${index}`,
    name: String(name ?? ''),
    autoSize: true,
    minSize: index === 0 ? 160 : 120,
    __locked: index <= readonlyLimit,
    readonly: index <= readonlyLimit || isReadOnlyForDate.value,
  }));
  applyReadonlyToColumns();

  gridSource.value = tpl.rows.map(r => {
    const record = {};
    for (let i = 0; i < tpl.columns.length; i++) {
      record[`c${i}`] = r[i] ?? '';
    }
    return record;
  });
}

// --- 主数据加载逻辑 ---
async function loadTemplate(targetKey = null, { preserveDate = false } = {}) {
  const currentKey = targetKey || activeSheetKey.value;
  const generation = ++loadGeneration;
  const expectedConfig = pageConfig.value;
  let expectedDate = bizDate.value;
  const isCurrent = () => generation === loadGeneration && currentKey === activeSheetKey.value && expectedConfig === pageConfig.value && expectedDate === bizDate.value;
  loadedEntryContext.value = null;
  entryLoadError.value = '';
  clearRefreshCountdown();
  isLoadingTemplate.value = true;
  try {
    linkageMap.value = new Map();
    const rawTemplate = await getTemplate(projectKey, currentKey, { config: pageConfig.value, bizDate: preserveDate ? bizDate.value : undefined });
    if (!isCurrent()) return false;
    if (!rawTemplate || rawTemplate.ok === false || !Array.isArray(rawTemplate.columns) || !rawTemplate.columns.length || !Array.isArray(rawTemplate.rows)) {
      throw new Error(rawTemplate?.message || '报表模板不完整');
    }
    // 强制首次查询已移除，统一在下方“初次加载后的镜像查询”中处理
    // 应用日期占位到列头（仅每日数据填报页面）
    if (isDailyPage.value && Array.isArray(rawTemplate?.columns)) {
      // 缓存原始列头以便后续根据日历重算
      baseColumns.value = Array.isArray(rawTemplate.columns) ? [...rawTemplate.columns] : []
      rawTemplate.columns = replaceDatePlaceholdersInColumns(baseColumns.value)
    }
    const { template: tpl } = applyTemplatePlaceholders(rawTemplate);
    // 若模板给出权威业务日期，优先设置并等待一帧，确保首次查询使用正确日期
    if (tpl.biz_date) {
      canonicalBizDate.value = tpl.biz_date;
      if (!preserveDate) {
        expectedDate = tpl.biz_date;
        internalDateChange = true;
        try { bizDate.value = expectedDate; } finally { internalDateChange = false; }
      }
      await nextTick();
      if (!isCurrent()) return false;
    }
    if (isDailyPage.value) tpl.columns = replaceDatePlaceholdersInColumns(baseColumns.value)
  
    // 存储基础信息
    sheetName.value = tpl.sheet_name || '';
    unitName.value = tpl.unit_name || '';
    unitId.value = tpl.unit_id || '';
    columns.value = tpl.columns || [];
    // 提前确定模板类型与行数据，避免初始化顺序导致回填被覆盖
    rows.value = tpl.rows || [];
    templateType.value = tpl.template_type || 'standard';
    if (!['standard', 'constant', 'crosstab'].includes(templateType.value)) throw new Error('不支持的报表类型，请重新加载');
    validationEnabled.value = resolveValidationEnabledFlag(tpl);
    validationExplanationMap.value = normalizeExplanationMapping(
      tpl.validation_explanation_map || tpl['校验说明映射']
    );
    if (templateType.value === 'standard') {
      templateValidationRaw.value = tpl.validation_rules || tpl['校验规则'] || null;
    } else {
      templateValidationRaw.value = null;
    }
    rebuildValidationRulesFromRows(rows.value);
    // 交叉表需先搭好列与占位行，再执行镜像查询，避免后续初始化覆盖查询结果
    if (templateType.value === 'crosstab') {
      await setupCrosstabGrid(tpl);
    } else {
      // 标准模板也需要预先搭好骨架，再查询填充
      await setupStandardGrid(tpl);
      if (!isCurrent()) return false;
      if (validationEnabled.value) {
        runFullValidation();
      } else {
        clearAllValidationIssues();
      }
    }
    if (!isCurrent()) return false;
    // 初次加载后进行一次镜像查询（按当前 bizDate 或模板类型）；便于刷新后直接看到已填数据
    try {
      if (templateType.value === 'standard') {
        const __rid1 = newRequestId(); latestRequestId.value = __rid1;
        const q = await queryData(
          projectKey,
          currentKey,
          { project_key: projectKey, sheet_key: currentKey, biz_date: bizDate.value, request_id: __rid1 },
          { config: pageConfig.value }
        );
        if (!isCurrent()) return false;
        requireEntryQuery(q);
        await applyStandardQueryResult(q, isCurrent);
      } else if (templateType.value === 'constant') {
        // 常量指标：无需 biz_date；按模板 columns 的 period 标签由后端映射回填
        const __ridc = newRequestId(); latestRequestId.value = __ridc;
        const q = await queryData(
          projectKey,
          currentKey,
          { project_key: projectKey, sheet_key: currentKey, request_id: __ridc },
          { config: pageConfig.value }
        );
        if (!isCurrent()) return false;
        requireEntryQuery(q);
        await applyStandardQueryResult(q, isCurrent);
      } else if (templateType.value === 'crosstab') {
        const __rid2 = newRequestId(); latestRequestId.value = __rid2;
        const q = await queryData(
          projectKey,
          currentKey,
          { project_key: projectKey, sheet_key: currentKey, biz_date: bizDate.value, request_id: __rid2 },
          { config: pageConfig.value }
        );
        if (!isCurrent()) return false;
        requireEntryQuery(q);
        // 更新列头（若由后端基于日期生成），并对齐 gridColumns
        if (q && Array.isArray(q.columns)) {
          columns.value = q.columns;
          if (Array.isArray(gridColumns.value) && gridColumns.value.length === q.columns.length) {
            gridColumns.value = gridColumns.value.map((def, i) => ({ ...def, name: q.columns[i] }));
            applyReadonlyToColumns();
          } else {
            const colDefs = q.columns.map((name, index) => ({
              name: String(name ?? ''),
              prop: `c${index}`,
              size: index === 0 ? 180 : undefined,
              minSize: index === 0 ? 160 : 100,
              __locked: index <= readOnlyThreshold.value,
              readonly: index <= readOnlyThreshold.value || isReadOnlyForDate.value,
            }));
            gridColumns.value = colDefs;
            applyReadonlyToColumns();
          }
        }
        if (q && Array.isArray(q.rows)) {
          gridSource.value = q.rows.map(r => Array.isArray(r)
            ? r.reduce((acc, val, idx) => {
                acc[`c${idx}`] = (val === null || val === undefined) ? '' : String(val);
                return acc;
              }, {})
            : r
          );
          rows.value = Array.isArray(q.rows) ? q.rows : rows.value;
        }
      }
    } catch (err) {
      throw new Error('读取报表失败：' + (err?.message || String(err)));
    }

    if (!isCurrent()) return false;

    // 存储字典
    const dictSnapshot = {};
    let itemPrimary = null;
    let companyPrimary = null;
    Object.entries(tpl).forEach(([key, rawValue]) => {
      if (typeof key !== 'string' || !key.endsWith('_dict')) return;
      const normalizedDict = normalizeDictPayload(rawValue);
      if (!normalizedDict) return;
      dictSnapshot[key] = normalizedDict;
      if (!itemPrimary && key === 'item_dict') itemPrimary = normalizedDict;
      if (!companyPrimary && key === 'company_dict') companyPrimary = normalizedDict;
    });
    if (!dictSnapshot.item_dict) {
      const normalized = normalizeDictPayload(tpl.item_dict);
      if (normalized) {
        dictSnapshot.item_dict = normalized;
        if (!itemPrimary) itemPrimary = normalized;
      }
    }
    if (!dictSnapshot.company_dict) {
      const normalized = normalizeDictPayload(tpl.company_dict);
      if (normalized) {
        dictSnapshot.company_dict = normalized;
        if (!companyPrimary) companyPrimary = normalized;
      }
    }
    templateDicts.value = { entries: dictSnapshot, itemPrimary, companyPrimary };
    const linkagePayload = {
      entries: dictSnapshot,
      linkage_dict: tpl.linkage_dict,
      ['指标联动']: tpl['指标联动'],
    };
    rebuildLinkageMapFromPayload(rows.value, linkagePayload);

    loadedEntryContext.value = entryContextKey(currentKey, expectedDate, expectedConfig);
    return true;
  } catch (error) {
    if (!isCurrent()) return false;
    entryLoadError.value = error?.message || '报表加载失败，请重试';
    throw error;
  } finally {
    if (generation === loadGeneration) {
      isLoadingTemplate.value = false;
      applyReadonlyToColumns();
    }
  }
}

async function loadExisting() {
  // 注意：当前查询和回填逻辑只适用于 standard 模板
  if (templateType.value !== 'standard') return;

  const __rid3 = newRequestId(); latestRequestId.value = __rid3;
  const q = await queryData(
    projectKey,
    sheetKey,
    { project_key: projectKey, sheet_key: sheetKey, biz_date: bizDate.value, request_id: __rid3 },
    { config: pageConfig.value },
  );
  if (q && q.__request_id && q.__request_id !== latestRequestId.value) {
    return
  }
  // cells 路径已删除（rows-only 渲染）
  if (false) {
    for (const _ of []) {
      const { row_label, col_index, value_num, value_text } = cell;
      const ri = rows.value.findIndex(r => r[0] === row_label);
      if (ri >= 0 && col_index >= 0 && gridSource.value[ri]) {
        gridSource.value[ri][`c${col_index}`] = value_num != null ? String(value_num) : String(value_text ?? '');
      }
    }
  }
  await autoSizeFirstColumn();
  if (validationEnabled.value) {
    runFullValidation();
  }
}

async function reloadTemplate() {
  try {
    complaintAutofilledCells.value.clear()
    if (!unitSheetsReady.value) await loadUnitSheets();
    if (await loadTemplate(null, { preserveDate: true })) saveCurrentSheetToCache();
  } catch (error) {
    showSubmitFeedback('error', error.message, { autoHide: false });
    throw error;
  }
}

// --- 提交逻辑 ---
function handleSubmitStandard() {
  const readonlyLimit = resolveReadonlyLimit(columns.value);
  const filledRows = rows.value.map((row, ri) => {
    const newRow = [...row];
    const record = gridSource.value?.[ri] ?? {};
    for (let ci = readonlyLimit + 1; ci < columns.value.length; ci++) {
      const key = `c${ci}`;
      if (record[key] !== undefined) {
        newRow[ci] = record[key];
      }
    }
    return newRow.slice(0, columns.value.length);
  });

  return {
    columns: columns.value,
    rows: filledRows,
  };
}

function handleSubmitCrosstab() {
  // 对于交叉表，我们直接提交 gridSource，后端需要新的解析器
  // 这里我们先按前端能做到的最清晰结构进行构建
  return {
    columns: columns.value,
    rows: gridSource.value.map(record => columns.value.map((_, i) => record[`c${i}`] ?? '')),
  };
}

async function onSubmit() {
  if (correctionMode.value || correctionBusy.value) return;
  if (entryLocked.value) {
    showSubmitFeedback('error', '请等待当前表格和日期的数据完整加载后再提交。');
    return;
  }
  if (!canSubmitCurrentProject.value) {
    window.alert('当前账号未获授权提交该项目日报数据。');
    return;
  }
  if (submitDisabled.value) {
    window.alert('所选日期仅支持查看，不能提交修改。');
    return;
  }
  if (isSubmitting.value) {
    return;
  }
  if (validationEnabled.value) {
    runFullValidation();
    if (hasBlockingValidation.value) {
      showSubmitFeedback('error', '存在未通过的校验项，请先修正提示后再提交。', { autoHide: false });
      return;
    }
  }
  let submissionData;
  if (templateType.value === 'crosstab') {
    submissionData = handleSubmitCrosstab();
  } else {
    submissionData = handleSubmitStandard();
  }

  const now = new Date();
  const pad = n => String(n).padStart(2, '0');
  const currentSubmitTime = `${now.getFullYear()}-${pad(now.getMonth() + 1)}-${pad(now.getDate())} ${pad(now.getHours())}:${pad(now.getMinutes())}:${pad(now.getSeconds())}`;
  
  const payload = {
    project_key: projectKey,
    project_name: projectName.value || projectKey,
    sheet_key: activeSheetKey.value,
    sheet_name: sheetName.value || '',
    unit_name: unitName.value || '',
    biz_date: bizDate.value,
    unit_id: unitId.value,
    submit_time: currentSubmitTime,
    status: 'submit',
    ...submissionData,
  };

  // 添加字典
  const dictBundle = templateDicts.value || {};
  const entryMap = dictBundle.entries || {};
  for (const [dictKey, dictValue] of Object.entries(entryMap)) {
    payload[dictKey] = cloneDictValue(dictValue);
  }
  if (!payload.item_dict && dictBundle.itemPrimary) {
    payload.item_dict = cloneDictValue(dictBundle.itemPrimary);
  }
  if (!payload.company_dict && dictBundle.companyPrimary) {
    payload.company_dict = cloneDictValue(dictBundle.companyPrimary);
  }

  isSubmitting.value = true;
  try {
    requireSubmissionSuccess(await submitData(projectKey, activeSheetKey.value, payload, { config: pageConfig.value }));
    dirtySheets.delete(activeSheetKey.value);
    submitTime.value = currentSubmitTime;
    saveCurrentSheetToCache(activeSheetKey.value);
    startRefreshCountdown(3);
  } catch (error) {
    const message = error instanceof Error ? error.message : String(error);
    console.error('[data-entry] 提交失败', message);
    clearRefreshCountdown();
    showSubmitFeedback('error', `提交失败：${message || '请稍后重试'}`);
  } finally {
    isSubmitting.value = false;
  }
}

// --- 单位多表格 Tabs 支持与一并提交方法 ---

function parseSheetNumber(sheetName) {
  if (!sheetName) return ''
  const m = String(sheetName).match(/^(\d+)[\.、\s]*/)
  return m ? m[1] : ''
}

function cleanTabTitle(title, unitNameStr) {
  if (!title) return ''
  let s = String(title)
  // 去掉前导序号（由 parseSheetNumber 独立展示数字徽标）
  s = s.replace(/^\d+[\.、\s]*/, '').trim()
  // 去掉单位名重复
  if (unitNameStr && s.includes(unitNameStr)) {
    const trimmed = s.replace(unitNameStr, '').trim()
    if (trimmed && trimmed !== '表' && trimmed !== '（表）' && trimmed !== '()') {
      s = trimmed
    }
  }
  // 去掉外层括号
  s = s.replace(/^[（\(](.*?)[）\)]/, '$1').trim()
  if (!s.endsWith('表')) {
    s += '表'
  }
  return s || title
}

function getSheetTabBadge(targetKey) {
  const cached = sheetCache.get(targetKey)
  if (!cached) return null
  const issues = Array.from(cached.cellValidationMap?.values() || [])
  const hasErr = issues.some(i => i.level === 'error')
  if (hasErr) {
    return { text: '校验未通过', badgeClass: 'tab-status-dot--error' }
  }
  if (cached.submitTime) {
    return { text: '已提交', badgeClass: 'tab-status-dot--success' }
  }
  return null
}

async function loadUnitSheets() {
  unitSheetsReady.value = false
  if (!projectKey || !pageConfig.value) return
  try {
    const res = await listSheets(projectKey, pageConfig.value)
    const catalog = res?.content || res
    if (!catalog || typeof catalog !== 'object' || res?.ok === false) throw new Error('报表清单无效')
    
    let targetUnit = ''
    for (const [k, meta] of Object.entries(catalog)) {
      if (k === activeSheetKey.value) {
        targetUnit = meta?.unit_name ? String(meta.unit_name).trim() : ''
        break
      }
    }
    unitGroupName.value = targetUnit
    
    if (targetUnit) {
      const matched = []
      for (const [k, meta] of Object.entries(catalog)) {
        const u = meta?.unit_name ? String(meta.unit_name).trim() : ''
        if (u === targetUnit) {
          matched.push({
            sheet_key: k,
            sheet_name: meta?.sheet_name || k,
            unit_name: u,
          })
        }
      }
      unitSheets.value = matched
    } else {
      unitSheets.value = [{
        sheet_key: activeSheetKey.value,
        sheet_name: sheetName.value || activeSheetKey.value,
        unit_name: unitName.value || ''
      }]
    }
    unitSheetsReady.value = unitSheets.value.length > 0
  } catch (err) {
    console.warn('[DataEntryView] 加载单位表格列表失败', err)
    showSubmitFeedback('error', '单位报表清单加载失败，一并提交暂不可用，请重试加载。', { autoHide: false })
  }
}

function saveCurrentSheetToCache(key = null) {
  const targetKey = key || activeSheetKey.value
  if (!targetKey) return
  if (targetKey !== activeSheetKey.value || !entryDataReady.value) return
  sheetCache.set(targetKey, {
    contextKey: currentEntryContext.value,
    validationEnabled: validationEnabled.value,
    columns: [...columns.value],
    baseColumns: [...baseColumns.value],
    rows: JSON.parse(JSON.stringify(rows.value || [])),
    gridColumns: [...gridColumns.value],
    gridSource: JSON.parse(JSON.stringify(gridSource.value || [])),
    sheetName: sheetName.value,
    unitName: unitName.value,
    unitId: unitId.value,
    templateType: templateType.value,
    templateDicts: JSON.parse(JSON.stringify(templateDicts.value || {})),
    submitTime: submitTime.value,
    readOnlyThreshold: readOnlyThreshold.value,
    linkageMap: new Map(linkageMap.value),
    rowLabelIndex: new Map(rowLabelIndex.value),
    templateValidationRaw: templateValidationRaw.value,
    validationRuleMap: new Map(validationRuleMap.value),
    validationDependents: new Map(validationDependents.value),
    cellValidationMap: new Map(cellValidationMap.value),
    virtualValidationRules: [...virtualValidationRules.value],
    validationExplanationMap: new Map(validationExplanationMap.value),
    sheetValidationEnabled: sheetValidationEnabled.value,
    sheetAiReportEnabled: sheetAiReportEnabled.value,
    isLoaded: true,
  })
}

function restoreSheetFromCache(targetKey) {
  const cached = sheetCache.get(targetKey)
  if (!cached || cached.contextKey !== entryContextKey(targetKey, bizDate.value, pageConfig.value)) return false
  loadGeneration += 1
  isLoadingTemplate.value = false
  entryLoadError.value = ''
  columns.value = [...cached.columns]
  baseColumns.value = [...cached.baseColumns]
  rows.value = JSON.parse(JSON.stringify(cached.rows))
  gridColumns.value = [...cached.gridColumns]
  gridSource.value = JSON.parse(JSON.stringify(cached.gridSource))
  sheetName.value = cached.sheetName
  unitName.value = cached.unitName
  unitId.value = cached.unitId
  templateType.value = cached.templateType
  templateDicts.value = JSON.parse(JSON.stringify(cached.templateDicts))
  submitTime.value = cached.submitTime
  readOnlyThreshold.value = cached.readOnlyThreshold
  linkageMap.value = new Map(cached.linkageMap)
  rowLabelIndex.value = new Map(cached.rowLabelIndex)
  templateValidationRaw.value = cached.templateValidationRaw
  validationRuleMap.value = new Map(cached.validationRuleMap)
  validationDependents.value = new Map(cached.validationDependents)
  cellValidationMap.value = new Map(cached.cellValidationMap)
  virtualValidationRules.value = [...cached.virtualValidationRules]
  validationExplanationMap.value = new Map(cached.validationExplanationMap)
  sheetValidationEnabled.value = cached.sheetValidationEnabled
  sheetAiReportEnabled.value = cached.sheetAiReportEnabled
  validationEnabled.value = cached.validationEnabled
  loadedEntryContext.value = cached.contextKey
  return true
}

async function onSwitchSheetTab(targetKey, { preparing = false } = {}) {
  if (correctionMode.value || correctionBusy.value) {
    showSubmitFeedback('error', '请先提交或放弃当前修正草稿，再切换表格。'); return false;
  }
  if (!targetKey || isSubmitting.value || efficiencyUploading.value || (isPreparingSubmission.value && !preparing)) {
    return false
  }
  if (targetKey === activeSheetKey.value && entryDataReady.value) return true
  try {
    // 1. 保存当前 sheet 的状态到缓存
    saveCurrentSheetToCache(activeSheetKey.value)

    // 2. 切换当前活跃 sheetKey
    activeSheetKey.value = targetKey

    // 3. 尝试从缓存恢复
    if (restoreSheetFromCache(targetKey)) {
      if (templateType.value === 'standard') {
        rebuildValidationRulesFromRows(rows.value)
        const linkagePayload = {
          entries: (templateDicts.value && templateDicts.value.entries) ? templateDicts.value.entries : {},
          linkage_dict: templateDicts.value ? templateDicts.value.linkage_dict : undefined,
          ['指标联动']: templateDicts.value ? templateDicts.value['指标联动'] : undefined,
        }
        rebuildLinkageMapFromPayload(rows.value, linkagePayload, { syncGrid: false })
        if (validationEnabled.value) {
          runFullValidation()
        } else {
          clearAllValidationIssues()
        }
      }
      applyReadonlyToColumns()
    } else {
      // 4. 首次加载该 sheet
      if (!await loadTemplate(targetKey, { preserveDate: true })) return false
      saveCurrentSheetToCache(targetKey)
    }

    // 5. 替换 URL 路由，保持当前 Tab 状态
    try {
      router.replace({
        params: { ...route.params, sheetKey: targetKey },
        query: route.query,
      })
    } catch (err) {
      // 忽略导航相同路由报错
    }

    // 6. 重新检查校验状态与分析开关
    loadSheetValidationSwitch()
    loadSheetAiSwitch()
    return true
  } catch (error) {
    showSubmitFeedback('error', error.message || '切换表格失败，请重试', { autoHide: false })
    if (preparing) throw error
    return false
  }
}

function buildPayloadForCachedState(targetSheetKey, cached, currentSubmitTime) {
  let submissionData
  if (cached.templateType === 'crosstab') {
    submissionData = {
      columns: cached.columns,
      rows: (cached.gridSource || []).map(record => cached.columns.map((_, i) => record[`c${i}`] ?? '')),
    }
  } else {
    const readonlyLimit = resolveReadonlyLimit(cached.columns)
    const filledRows = (cached.rows || []).map((row, ri) => {
      const newRow = [...row]
      const record = cached.gridSource?.[ri] ?? {}
      for (let ci = readonlyLimit + 1; ci < cached.columns.length; ci++) {
        const key = `c${ci}`
        if (record[key] !== undefined) {
          newRow[ci] = record[key]
        }
      }
      return newRow.slice(0, cached.columns.length)
    })
    submissionData = {
      columns: cached.columns,
      rows: filledRows,
    }
  }

  const payload = {
    project_key: projectKey,
    project_name: projectName.value || projectKey,
    sheet_key: targetSheetKey,
    sheet_name: cached.sheetName || targetSheetKey,
    unit_name: cached.unitName || unitGroupName.value || '',
    biz_date: bizDate.value,
    unit_id: cached.unitId || '',
    submit_time: currentSubmitTime,
    status: 'submit',
    ...submissionData,
  }

  const dictBundle = cached.templateDicts || {}
  const entryMap = dictBundle.entries || {}
  for (const [dictKey, dictValue] of Object.entries(entryMap)) {
    payload[dictKey] = cloneDictValue(dictValue)
  }
  if (!payload.item_dict && dictBundle.itemPrimary) {
    payload.item_dict = cloneDictValue(dictBundle.itemPrimary)
  }
  if (!payload.company_dict && dictBundle.companyPrimary) {
    payload.company_dict = cloneDictValue(dictBundle.companyPrimary)
  }
  return payload
}

async function onSubmitAll() {
  if (correctionMode.value || correctionBusy.value) return;
  if (!canSubmitCurrentProject.value || submitDisabled.value || entryLocked.value) return
  const originalKey = activeSheetKey.value
  const expectedDate = bizDate.value
  const expectedConfig = pageConfig.value
  const sheets = unitSheets.value.map(sheet => ({ ...sheet }))
  const sameContext = () => bizDate.value === expectedDate && pageConfig.value === expectedConfig
  let networkStarted = false
  isPreparingSubmission.value = true
  clearRefreshCountdown()
  try {
    if (!unitSheetsReady.value || !sheets.length || new Set(sheets.map(sheet => sheet.sheet_key)).size !== sheets.length) {
      throw new Error('报表清单为空或重复，请重新加载')
    }
    saveCurrentSheetToCache(originalKey)
    const now = new Date()
    const pad = n => String(n).padStart(2, '0')
    const currentSubmitTime = `${now.getFullYear()}-${pad(now.getMonth() + 1)}-${pad(now.getDate())} ${pad(now.getHours())}:${pad(now.getMinutes())}:${pad(now.getSeconds())}`
    const prepared = []
    // 全部加载及校验完成前不发送任何提交；缺表、旧日期缓存均不得跳过。
    for (const sheet of sheets) {
      if (!sameContext()) throw new Error('日期或配置已变化，请重新加载后提交')
      const loaded = await onSwitchSheetTab(sheet.sheet_key, { preparing: true })
      if (!loaded || !sameContext() || !entryDataReady.value) throw new Error(`【${sheet.sheet_name || sheet.sheet_key}】尚未完整加载`)
      if (validationEnabled.value) {
        runFullValidation()
        if (hasBlockingValidation.value) throw new Error(`【${sheet.sheet_name || sheet.sheet_key}】存在未通过的校验项，请修正后提交`)
      }
      saveCurrentSheetToCache(sheet.sheet_key)
      const cached = sheetCache.get(sheet.sheet_key)
      if (!cached?.isLoaded || cached.contextKey !== entryContextKey(sheet.sheet_key, expectedDate, expectedConfig)) {
        throw new Error(`【${sheet.sheet_name || sheet.sheet_key}】缺少当前日期的完整数据`)
      }
      prepared.push({ sheet, payload: buildPayloadForCachedState(sheet.sheet_key, cached, currentSubmitTime) })
    }
    if (!sameContext()) throw new Error('日期或配置已变化，本次未提交')
    if (originalKey !== activeSheetKey.value) await onSwitchSheetTab(originalKey, { preparing: true })
    if (!sameContext() || !entryDataReady.value) throw new Error('当前报表已变化，请重新加载')
    isSubmitting.value = true
    networkStarted = true
    // 独立接口无法保证跨表事务，等待每一项完成并如实显示部分成功。
    const results = await Promise.allSettled(prepared.map(async ({ sheet, payload }) =>
      requireSubmissionSuccess(await submitData(projectKey, sheet.sheet_key, payload, { config: expectedConfig }))
    ))
    const failed = []
    results.forEach((result, index) => {
      const sheet = prepared[index].sheet
      if (result.status === 'fulfilled') {
        dirtySheets.delete(sheet.sheet_key)
        const cached = sheetCache.get(sheet.sheet_key)
        if (cached) cached.submitTime = currentSubmitTime
        if (sheet.sheet_key === activeSheetKey.value) submitTime.value = currentSubmitTime
      } else {
        failed.push(`${sheet.sheet_name || sheet.sheet_key}：${result.reason?.message || '提交失败'}`)
      }
    })
    if (failed.length) {
      showSubmitFeedback('error', `提交完成：成功 ${results.length - failed.length}/${results.length} 张。失败：${failed.join('；')}。成功表已入库，失败表内容已保留，请核对后重试。`, { autoHide: false })
    } else {
      startRefreshCountdown(3)
    }
  } catch (error) {
    const message = networkStarted ? '提交结果确认异常，部分报表可能已入库，请核对后重试' : '提交准备失败，本次未提交任何报表'
    showSubmitFeedback('error', `${message}：${error?.message || String(error)}`, { autoHide: false })
  } finally {
    isSubmitting.value = false
    isPreparingSubmission.value = false
    applyReadonlyToColumns()
  }
}

// --- 自动从金山文档云端拉取投诉量 ---
async function triggerAutoPullComplaint() {
  if (complaintAutoPulling.value || entryLocked.value || !canUploadComplaint.value) return
  const targetDate = bizDate.value
  complaintAutoPulling.value = true
  complaintError.value = ''
  showSubmitFeedback('info', `正在从金山文档云端自动拉取最新 12345 诉求底表并计算【${targetDate}】指标…`, { autoHide: false })

  try {
    const res = await fetch(`/api/v1/projects/${projectKey}/data_entry/complaints/kdocs/sync`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ biz_date: targetDate }),
    })
    const json = await res.json()
    if (!res.ok || !json.ok || !json.data) {
      throw new Error(json.detail || json.message || '从金山文档同步投诉数据失败')
    }

    if (bizDate.value !== targetDate) {
      throw new Error('处理期间业务日期已变更，请核实后重试。')
    }

    complaintStats.value = json.data
    showSubmitFeedback('info', `✔ 云端底表拉取完成（${json.filename}）！正在执行自动计算与表格填入…`, { autoHide: false })

    // 自动调用现有流程：计算并填入供热公司的两张填报表
    await fillComplaintData()
  } catch (err) {
    console.error('自动拉取投诉量失败:', err)
    complaintError.value = err.message || String(err)
    showSubmitFeedback('error', `自动拉取投诉量失败: ${err.message || err}`, { autoHide: false })
  } finally {
    complaintAutoPulling.value = false
  }
}

// --- 投诉报表上传小工具 ---
function triggerComplaintUpload() {
  if (complaintUploading.value) return
  if (complaintFileInputRef.value) {
    complaintFileInputRef.value.value = ''
    complaintFileInputRef.value.click()
  }
}

async function onComplaintFileSelected(event) {
  if (entryLocked.value) return
  const files = event?.target?.files
  if (!files || !files.length) return
  const file = files[0]
  complaintStats.value = null
  complaintError.value = ''
  if (!/\.xlsx$/i.test(file.name)) {
    complaintError.value = '请选择 .xlsx 工作簿；旧版 .xls 请先另存为 .xlsx。'
    showSubmitFeedback('error', complaintError.value)
    return
  }
  complaintUploading.value = true
  showSubmitFeedback('info', `已选取投诉报表【${file.name}】（${(file.size / 1024).toFixed(1)} KB），正在智能统计…`, { autoHide: false })
  try {
    await handleComplaintFileProcess(file)
  } catch (err) {
    console.error('Complaint file process failed:', err)
    complaintError.value = err.message || String(err)
    showSubmitFeedback('error', `投诉报表统计失败: ${err.message || err}`, { autoHide: false })
  } finally {
    complaintUploading.value = false
    if (event?.target) event.target.value = ''
  }
}

async function handleComplaintFileProcess(file) {
  if (file.size > 50 * 1024 * 1024) throw new Error('工作簿文件过大，请勿超过 50 MB。')
  const selectedDate = bizDate.value
  const res = await calculateComplaintStatistics(projectKey, file, selectedDate)
  if (selectedDate !== bizDate.value) throw new Error('处理期间业务日期已变化，请重新上传。')
  if (!res || !res.ok || !res.data) {
    throw new Error(res?.message || '未收到有效的统计结果')
  }
  complaintStats.value = res.data
  isComplaintModalOpen.value = true
  showSubmitFeedback('success', '🎉 投诉明细统计完成！已为您弹出核验窗口，请确认各单位数值。', { autoHide: true, duration: 3500 })
}

function selectComplaintDetails(center, metric) { complaintDetailCenter.value = center; complaintDetailMetric.value = metric }

async function loadComplaintTargetState(targetKey, expectedDate, expectedConfig) {
  const cached = sheetCache.get(targetKey)
  if (cached?.isLoaded && cached.contextKey === entryContextKey(targetKey, expectedDate, expectedConfig)) return cached
  const rawTpl = await getTemplate(projectKey, targetKey, { config: expectedConfig })
  if (!rawTpl || !Array.isArray(rawTpl.rows) || !Array.isArray(rawTpl.columns)) throw new Error(`无法读取 ${targetKey} 模板。`)
  const baseCols = [...rawTpl.columns]
  rawTpl.columns = isDailyPage.value ? replaceDatePlaceholdersInColumns(baseCols) : baseCols
  const { template: tpl } = applyTemplatePlaceholders(rawTpl)
  const query = await queryData(projectKey, targetKey, { project_key: projectKey, sheet_key: targetKey, biz_date: expectedDate }, { config: expectedConfig })
  requireEntryQuery(query)
  if (!Array.isArray(query.rows)) throw new Error(`无法读取 ${targetKey} 的已填数据。`)
  const readonlyLimit = resolveReadonlyLimit(tpl.columns)
  const isConstant = (tpl.template_type || 'standard') === 'constant'
  const gridCols = (tpl.columns || []).map((name, index) => {
    const isConstantPeer = isConstant && index === tpl.columns.length - 1 && index > readonlyLimit
    const isPeer = isPeerColumnForTable(index, tpl.columns, baseCols) || isConstantPeer
    const isBaseLocked = index <= readonlyLimit
    const locked = isBaseLocked || (!isGlobalAdmin.value && isPeer)
    return {
      prop: `c${index}`,
      name: String(name ?? '') + (!isGlobalAdmin.value && isPeer ? ' 🔒' : ''),
      size: index === 0 ? 220 : 120,
      __locked: isBaseLocked,
      readonly: locked || isReadOnlyForDate.value,
      cellProperties: makeComplaintCellProperties(index),
    }
  })
  const loadedRows = JSON.parse(JSON.stringify(query.rows))
  const src = loadedRows.map(row => Object.fromEntries((tpl.columns || []).map((_, index) => [`c${index}`, row?.[index] == null ? '' : String(row[index])])))
  return {
    contextKey: entryContextKey(targetKey, expectedDate, expectedConfig), validationEnabled: resolveValidationEnabledFlag(tpl),
    columns: tpl.columns, baseColumns: baseCols, rows: loadedRows, gridColumns: gridCols, gridSource: src,
    sheetName: tpl.sheet_name || targetKey, unitName: tpl.unit_name || unitGroupName.value || '', unitId: tpl.unit_id || '',
    templateType: tpl.template_type || 'standard',
    templateDicts: { entries: Object.fromEntries(Object.entries(tpl).filter(([key]) => key.endsWith('_dict')).map(([key, value]) => [key, normalizeDictPayload(value)]).filter(([, value]) => value)), itemPrimary: normalizeDictPayload(tpl.item_dict), companyPrimary: normalizeDictPayload(tpl.company_dict) },
    submitTime: '', readOnlyThreshold: readonlyLimit, linkageMap: new Map(), rowLabelIndex: new Map(),
    templateValidationRaw: tpl.validation_rules || tpl['校验规则'] || null, validationRuleMap: new Map(), validationDependents: new Map(),
    cellValidationMap: new Map(), virtualValidationRules: [], validationExplanationMap: normalizeExplanationMapping(tpl.validation_explanation_map || tpl['校验说明映射']),
    sheetValidationEnabled: true, sheetAiReportEnabled: false, isLoaded: true,
  }
}

async function fillComplaintData() {
  if (complaintFilling.value || entryLocked.value || !entryDataReady.value || !complaintStats.value) return
  const expectedDate = bizDate.value
  const expectedConfig = pageConfig.value
  const expectedSheet = activeSheetKey.value
  const statistics = complaintStats.value
  complaintFilling.value = true
  try {
    const targetKeys = ['GongRe_Sheet', 'GongRe_branches_detail_Sheet']
    if (!targetKeys.includes(expectedSheet) || targetKeys.some(key => !unitSheets.value.some(sheet => sheet.sheet_key === key))) throw new Error('未找到供热公司两张填报表，请等待表格清单加载完成。')
    saveCurrentSheetToCache(expectedSheet)
    const states = {}
    for (const key of targetKeys) states[key] = await loadComplaintTargetState(key, expectedDate, expectedConfig)
    if (bizDate.value !== expectedDate || pageConfig.value !== expectedConfig || activeSheetKey.value !== expectedSheet || complaintStats.value !== statistics || entryLocked.value) throw new Error('日期、页面或统计结果已变化，请重新操作。')
    // 查询另一张表期间可能发生手工编辑，以当前表最新状态为准。
    saveCurrentSheetToCache(expectedSheet)
    states[expectedSheet] = sheetCache.get(expectedSheet)
    const plan = prepareComplaintFill(statistics, states, expectedDate)
    for (const item of plan) {
      const state = states[item.sheetKey]
      if (!state.gridSource[item.rowIndex] || !state.rows[item.rowIndex] || isPeerColumnForTable(item.colIndex, state.columns, state.baseColumns) || state.gridColumns?.[item.colIndex]?.readonly) throw new Error('目标单元格不可写或无法确认本期列，未填入。')
    }
    const newHighlightSet = new Set()
    for (const item of plan) {
      const state = states[item.sheetKey]
      state.rows[item.rowIndex][item.colIndex] = item.value
      state.gridSource[item.rowIndex][`c${item.colIndex}`] = item.value
      newHighlightSet.add(`${item.sheetKey}:${item.rowIndex}:${item.colIndex}`)
    }
    complaintAutofilledCells.value = newHighlightSet
    for (const key of targetKeys) {
      sheetCache.set(key, states[key])
      dirtySheets.add(key)
    }
    restoreSheetFromCache(expectedSheet)
    gridSource.value = [...gridSource.value]
    if (validationEnabled.value && templateType.value === 'standard') runFullValidation()
    saveCurrentSheetToCache(expectedSheet)
    isComplaintModalOpen.value = false
    const issueHint = statistics.issues?.length ? `（已容错忽略 ${statistics.issues.length} 条无有效日期/异常明细）` : ''
    showSubmitFeedback('success', `🎉 已成功填入供热公司两张表的 ${plan.length} 个本期指标${issueHint}！已为您激活暖金高亮标记，请核对各行数值后自行提交。`, { autoHide: false })
  } catch (err) {
    showSubmitFeedback('error', `投诉数据填入失败：${err.message || String(err)}`, { autoHide: false })
  } finally {
    complaintFilling.value = false
  }
}
function complaintSummaryText(separator = '\t') {
  return [['单位', ...complaintMetrics.map(m => m.label)], ...complaintSummaryRows.value.map(row => [row.name, ...complaintMetrics.map(m => row.metrics[m.key])])].map(row => row.join(separator)).join('\n')
}
async function copyComplaintSummary() {
  try { await navigator.clipboard.writeText(complaintSummaryText()); showSubmitFeedback('success', '统计表已复制到剪贴板！', { autoHide: true, duration: 3000 }) }
  catch { showSubmitFeedback('error', '复制失败，请使用导出功能。', { autoHide: false }) }
}
function downloadComplaintCsv() {
  if (!canExtractXlsx.value) return
  const quote = value => `"${String(value ?? '').replace(/"/g, '""')}"`
  const rows = [['业务日期', complaintStats.value.business_date], ['本月开始', complaintStats.value.month_start], ['供暖期开始', complaintStats.value.season_start], ['结果完整', complaintStats.value.complete ? '是' : '否'], ['未归属名称及数量', Object.entries(complaintStats.value.unmatched.names).map(([name, count]) => `${name}: ${count}`).join('；')], ...complaintStats.value.issues.map(issue => ['未计入记录', issue.sheet, issue.row, issue.reason]), [], ['单位', ...complaintMetrics.map(m => m.label)], ...complaintSummaryRows.value.map(row => [row.name, ...complaintMetrics.map(m => row.metrics[m.key])]), [], ['工作表', '行号', '来源', '日期', '编号', '类型', '投诉类别', '服务中心', '办理情况'], ...complaintStats.value.records.map(r => [r.sheet, r.row, r.source, r.date, r.identifier, r.type, r.category, r.center_original, r.status])]
  const fileName = `投诉统计_${complaintStats.value.business_date}.csv`
  downloadComplaintBlob(new Blob(['\ufeff', rows.map(row => row.map(quote).join(',')).join('\r\n')], { type: 'text/csv;charset=utf-8' }), fileName)
  recordDailyReportOperationLog(projectKey || 'daily_report_25_26', {
    action_type: 'EXPORT_SHEET_DATA',
    action_desc: `导出 ${complaintStats.value.business_date} 12345 投诉统计明细 CSV`,
    resource_id: `complaint_csv:${complaintStats.value.business_date || 'latest'}`,
    after_value: { biz_date: complaintStats.value.business_date, file_name: fileName, row_count: complaintStats.value.records.length },
  })
}

function downloadComplaintBlob(blob, filename) {
  const url = URL.createObjectURL(blob)
  const link = document.createElement('a')
  link.href = url
  link.download = filename
  document.body.appendChild(link)
  link.click()
  link.remove()
  setTimeout(() => URL.revokeObjectURL(url), 1000)
}

// --- 能效报表上传与回填（支持北海、香海、供热公司） ---
function triggerEfficiencyUpload() {
  if (entryLocked.value) return
  if (efficiencyFileInputRef.value) {
    efficiencyFileInputRef.value.value = ''
    efficiencyFileInputRef.value.click()
  }
}

async function onEfficiencyFileSelected(event) {
  if (entryLocked.value) return
  const files = event?.target?.files
  if (!files || !files.length) return
  const file = files[0]
  if (!file.name.endsWith('.xlsx') && !file.name.endsWith('.xls')) {
    alert('请选择 Excel 文件（.xlsx 或 .xls）')
    return
  }

  const unitType = currentEfficiencyUnitType.value
  const unitDisplayName = unitType === 'beihai' ? '北海热电厂' : (unitType === 'xianghai' ? '香海热电厂' : '供热公司')

  efficiencyUploading.value = true
  showSubmitFeedback('info', `正在智能解析${unitDisplayName}能效报表（业务日期: ${bizDate.value}）…`, { autoHide: false })
  try {
    let res = null
    if (unitType === 'beihai') {
      res = await uploadBeihaiEfficiencyReport(projectKey, file, bizDate.value)
    } else if (unitType === 'xianghai') {
      res = await uploadXianghaiEfficiencyReport(projectKey, file, bizDate.value)
    } else if (unitType === 'gongre') {
      res = await uploadGongreEfficiencyReport(projectKey, file, bizDate.value)
    } else {
      throw new Error('当前单位暂不支持能效报表上传解析')
    }

    if (!res || !res.ok) {
      throw new Error(res?.message || '解析能效分析表失败')
    }

    await applyEfficiencyDataToSheets(res.data)

    showSubmitFeedback(
      'success',
      `🎉 ${res.summary?.message || `已成功自动识别填入${unitDisplayName}报表本期数据！`}（同期值严格保持原状未修改，请核对各标签页确认无误后点击“一并提交”入库）。`,
      { autoHide: false }
    )
  } catch (err) {
    console.error('[DataEntryView] 解析能效分析表失败', err)
    showSubmitFeedback('error', `解析能效报表失败：${err.message || String(err)}`, { autoHide: false })
  } finally {
    efficiencyUploading.value = false
    if (event?.target) event.target.value = ''
  }
}

function findRowIndexInList(rowsList, cell) {
  if (!Array.isArray(rowsList)) return -1
  const targetLabel = String(cell.row_label || '').trim()
  const targetSub = cell.sub_label ? String(cell.sub_label).trim() : ''
  if (targetSub) {
    const found = rowsList.findIndex(row => {
      const c0 = String(row.c0 || '').trim()
      const c1 = String(row.c1 || '').trim()
      const labelMatch = c0 === targetLabel || c0.includes(targetLabel) || targetLabel.includes(c0)
      const subMatch = c1 === targetSub || c1.startsWith(targetSub) || targetSub.startsWith(c1)
      return labelMatch && subMatch
    })
    if (found !== -1) return found
  }
  return rowsList.findIndex(row => String(row.c0 || '').trim() === targetLabel)
}

function isPeerColumnForTable(colIdx, tableCols, baseCols = null) {
  if (!Array.isArray(tableCols) || colIdx < 0 || colIdx >= tableCols.length) return false
  if (Array.isArray(baseCols) && typeof baseCols[colIdx] === 'string') {
    const raw = baseCols[colIdx]
    if (raw.includes('同期') || raw.includes('去年') || raw.includes('同供暖期')) return true
  }
  const cName = String(tableCols[colIdx] ?? '')
  if (cName.includes('同期') || cName.includes('去年') || cName.includes('同供暖期')) return true
  const peerStr = peerDateYYYYMMDD(bizDate.value)
  if (peerStr && cName.includes(peerStr)) return true
  if (tableCols.length === 5 && colIdx === 3 && !cName.includes('本期')) {
    return true
  }
  return false
}

async function applyEfficiencyDataToSheets(sheetsData) {
  if (!canSubmitCurrentProject.value) return
  if (!sheetsData || typeof sheetsData !== 'object') return

  saveCurrentSheetToCache(activeSheetKey.value)

  const NOTE_ONLY_LABELS = new Set(['主设备启停情况', '设备启停情况', '突发情况说明'])

  for (const [sheetKey, sheetPayload] of Object.entries(sheetsData)) {
    const cells = sheetPayload?.cells || []
    if (!cells.length) continue
    dirtySheets.add(sheetKey)

    if (sheetKey === activeSheetKey.value) {
      // 当前活动表格
      const curCols = columns.value || []
      const curBaseCols = baseColumns.value || []
      let updatedCount = 0
      for (const cell of cells) {
        const targetLabel = String(cell.row_label || '').trim()
        const rIdx = findRowIndexInList(gridSource.value, cell)
        if (rIdx === -1) continue

        // 规范安全保护：设备启停情况与突发情况说明绝不写入本期或同期列，必须保留占位符，说明只能填在最后一列（备注）
        if (NOTE_ONLY_LABELS.has(targetLabel) || String(gridSource.value[rIdx]?.c2 || '').includes('若有请填右侧')) {
          const lastColIdx = (curCols.length || 5) - 1
          const noteProp = `c${lastColIdx}`
          const valStr = cell.value !== null && cell.value !== undefined ? String(cell.value).trim() : ''
          if (valStr && valStr !== '（若有请填右侧）' && valStr !== '——→') {
            gridSource.value[rIdx][noteProp] = valStr
            if (rows.value && rows.value[rIdx]) rows.value[rIdx][lastColIdx] = valStr
            updatedCount++
          }
          continue
        }

        let targetCol = (cell.col_index !== undefined && cell.col_index !== null) ? Number(cell.col_index) : -1
        if (targetCol === -1) {
          const currentIdx = curCols.findIndex(c => String(c ?? '').includes('本期'))
          targetCol = currentIdx !== -1 ? currentIdx : 2
        }
        // 安全保护：表级严格判定，严禁向同期列写入数据
        if (isPeerColumnForTable(targetCol, curCols, curBaseCols)) continue

        const valStr = cell.value !== null && cell.value !== undefined ? String(cell.value) : ''
        const colProp = `c${targetCol}`
        gridSource.value[rIdx][colProp] = valStr
        if (rows.value && rows.value[rIdx]) rows.value[rIdx][targetCol] = valStr
        updatedCount++
      }
      if (updatedCount > 0) {
        gridSource.value = [...gridSource.value]
        // 联动关联行同步
        const map = linkageMap.value
        if (map instanceof Map && map.size > 0) {
          for (let r = 0; r < gridSource.value.length; r++) {
            const related = map.get(r)
            if (related && related.size > 0) {
              const val = gridSource.value[r]?.c2
              related.forEach(linkedIdx => {
                if (gridSource.value[linkedIdx]) {
                  gridSource.value[linkedIdx].c2 = val
                  if (rows.value && rows.value[linkedIdx]) rows.value[linkedIdx][2] = val
                }
              })
            }
          }
        }
        // 校验当前表所有行
        if (validationEnabled.value && templateType.value === 'standard') {
          for (let r = 0; r < gridSource.value.length; r++) {
            validateRow(r)
          }
        }
        saveCurrentSheetToCache(activeSheetKey.value)
      }
    } else {
      // 其它子表格（缓存在 sheetCache）
      let cached = sheetCache.get(sheetKey)
      if (!cached) {
        try {
          const rawTpl = await getTemplate(projectKey, sheetKey, { config: pageConfig.value, bizDate: bizDate.value })
          if (rawTpl && Array.isArray(rawTpl.rows)) {
            // 处理列头日期占位符（生成权威日期列头，如 2026-11-05 与 2025-11-05）
            const baseCols = Array.isArray(rawTpl.columns) ? [...rawTpl.columns] : []
            const renderedCols = isDailyPage.value ? replaceDatePlaceholdersInColumns(baseCols) : baseCols
            rawTpl.columns = renderedCols
            const { template: tpl } = applyTemplatePlaceholders(rawTpl)

            // 关键：必须调用 queryData 镜像查询，拉取该表在当前业务日期下的数据库已存数据（尤其是同期值！）
            let tplRows = tpl.rows || []
            try {
              const q = await queryData(
                projectKey,
                sheetKey,
                { project_key: projectKey, sheet_key: sheetKey, biz_date: bizDate.value },
                { config: pageConfig.value }
              )
              requireEntryQuery(q)
              tplRows = q.rows
            } catch (qErr) {
              throw new Error(`【${sheetKey}】读取已存数据失败，未生成可提交缓存：${qErr.message}`)
            }

            const readonlyLimit = resolveReadonlyLimit(tpl.columns)
            const isConstant = (tpl.template_type || 'standard') === 'constant'
            const gridCols = (tpl.columns || []).map((name, index) => {
              const isConstantPeer = isConstant && (index === tpl.columns.length - 1) && (index > readonlyLimit)
              const isPeer = isPeerColumnIndex(index, name) || isConstantPeer
              const isBaseLocked = index <= readonlyLimit
              const locked = isBaseLocked || (!isGlobalAdmin.value && isPeer)
              return {
                prop: `c${index}`,
                name: String(name ?? '') + (!isGlobalAdmin.value && isPeer ? ' 🔒' : ''),
                size: index === 0 ? 220 : 120,
                __locked: isBaseLocked,
                readonly: locked || isReadOnlyForDate.value,
              }
            })

            const src = tplRows.map(row => {
              const rec = {}
              for (let ci = 0; ci < (tpl.columns?.length || 5); ci++) {
                rec[`c${ci}`] = (row?.[ci] !== null && row?.[ci] !== undefined) ? String(row[ci]) : ''
              }
              return rec
            })

            sheetCache.set(sheetKey, {
              contextKey: entryContextKey(sheetKey, bizDate.value, pageConfig.value),
              validationEnabled: resolveValidationEnabledFlag(tpl),
              columns: tpl.columns || [],
              baseColumns: baseCols,
              rows: JSON.parse(JSON.stringify(tplRows)),
              gridColumns: gridCols,
              gridSource: src,
              sheetName: tpl.sheet_name || sheetKey,
              unitName: tpl.unit_name || unitGroupName.value || '',
              unitId: tpl.unit_id || '',
              templateType: tpl.template_type || 'standard',
              templateDicts: {
                entries: Object.fromEntries(Object.entries(tpl).filter(([key]) => key.endsWith('_dict')).map(([key, value]) => [key, normalizeDictPayload(value)]).filter(([, value]) => value)),
                itemPrimary: normalizeDictPayload(tpl.item_dict),
                companyPrimary: normalizeDictPayload(tpl.company_dict),
              },
              submitTime: '',
              readOnlyThreshold: readonlyLimit,
              linkageMap: new Map(),
              rowLabelIndex: new Map(),
              templateValidationRaw: tpl.validation_rules || tpl['校验规则'] || null,
              validationRuleMap: new Map(),
              validationDependents: new Map(),
              cellValidationMap: new Map(),
              virtualValidationRules: [],
              validationExplanationMap: normalizeExplanationMapping(tpl.validation_explanation_map || tpl['校验说明映射']),
              sheetValidationEnabled: true,
              sheetAiReportEnabled: false,
              isLoaded: true,
            })
            cached = sheetCache.get(sheetKey)
          }
        } catch (e) {
          throw new Error(`能效数据回填中止：${e.message}`)
        }
      }

      if (cached && Array.isArray(cached.gridSource)) {
        const cachedCols = cached.columns || []
        const cachedBaseCols = cached.baseColumns || []
        for (const cell of cells) {
          const targetLabel = String(cell.row_label || '').trim()
          const rIdx = findRowIndexInList(cached.gridSource, cell)
          if (rIdx === -1) continue

          if (NOTE_ONLY_LABELS.has(targetLabel) || String(cached.gridSource[rIdx]?.c2 || '').includes('若有请填右侧')) {
            const lastColIdx = (cachedCols.length || 5) - 1
            const noteProp = `c${lastColIdx}`
            const valStr = cell.value !== null && cell.value !== undefined ? String(cell.value).trim() : ''
            if (valStr && valStr !== '（若有请填右侧）' && valStr !== '——→') {
              cached.gridSource[rIdx][noteProp] = valStr
              if (cached.rows && cached.rows[rIdx]) cached.rows[rIdx][lastColIdx] = valStr
            }
            continue
          }

          let targetCol = (cell.col_index !== undefined && cell.col_index !== null) ? Number(cell.col_index) : -1
          if (targetCol === -1) {
            const currentIdx = cachedCols.findIndex(c => String(c ?? '').includes('本期'))
            targetCol = currentIdx !== -1 ? currentIdx : 2
          }
          if (isPeerColumnForTable(targetCol, cachedCols, cachedBaseCols)) continue

          const valStr = cell.value !== null && cell.value !== undefined ? String(cell.value) : ''
          const colProp = `c${targetCol}`
          cached.gridSource[rIdx][colProp] = valStr
          if (cached.rows && cached.rows[rIdx]) cached.rows[rIdx][targetCol] = valStr
        }
      }
    }
  }
}

// --- RevoGrid 事件处理 ---
function handleAfterEdit(evt) {
  if (correctionMode.value) { gridSource.value = [...gridSource.value]; return; }
  if (entryLocked.value) return;
  dirtySheets.add(activeSheetKey.value);
  if (isReadOnlyForDate.value) {
    return;
  }
  const detail = evt?.detail ?? evt;
  const changes = Array.isArray(detail?.changes) ? detail.changes : (detail ? [detail] : []);
  for (const change of changes) {
    const { rowIndex, prop, val } = change || {};
    if (rowIndex == null || !prop) continue;
    // 非 Global_admin 用户严禁修改同期值列
    const colIdx = parseInt(String(prop).replace('c', ''), 10);
    if (!isNaN(colIdx) && !isGlobalAdmin.value && isPeerColumnIndex(colIdx)) {
      continue;
    }
    if (!gridSource.value[rowIndex]) continue;
    gridSource.value[rowIndex][prop] = val;
    const isStandardTemplate = templateType.value === 'standard';
    const shouldValidate = isStandardTemplate && validationEnabled.value;
    const rowsToRevalidate = shouldValidate ? new Set() : null;
    const scheduleValidation = (idx) => {
      if (!rowsToRevalidate || idx == null) return;
      rowsToRevalidate.add(idx);
      const dependents = validationDependents.value.get(idx);
      if (dependents && dependents.size) {
        dependents.forEach(dep => rowsToRevalidate.add(dep));
      }
    };
    scheduleValidation(rowIndex);
    if (isStandardTemplate) {
      const map = linkageMap.value;
      if (map instanceof Map && map.size > 0) {
        const related = map.get(rowIndex);
        if (related && related.size > 0) {
          if (isApplyingLinkage) {
            continue;
          }
          isApplyingLinkage = true;
          try {
            related.forEach((linkedIdx) => {
              if (!gridSource.value[linkedIdx]) return;
              gridSource.value[linkedIdx][prop] = val;
              scheduleValidation(linkedIdx);
            });
          } finally {
            isApplyingLinkage = false;
          }
        }
      }
    }
    if (rowsToRevalidate && rowsToRevalidate.size) {
      rowsToRevalidate.forEach((idx) => validateRow(idx));
    }
  }
}

// --- 生命周期 ---
onMounted(async () => {
  await nextTick();
  await ensureProjectsLoaded().catch(() => {});
  await loadUnitSheets();
  await loadSheetValidationSwitch();
  await loadSheetAiSwitch();
  try {
    if (await loadTemplate()) saveCurrentSheetToCache(activeSheetKey.value);
  } catch (error) {
    showSubmitFeedback('error', error.message, { autoHide: false });
  }
});

// --- 遗留功能：仅用于标准模板 ---
async function autoSizeFirstColumn() {
  if (templateType.value !== 'standard' || !gridColumns.value.length) return;
  await nextTick();
  const gridComponent = gridRef.value;
  const gridElement = gridComponent?.$el ?? gridComponent;
  if (!gridElement) return;

  const computed = typeof window !== 'undefined' ? window.getComputedStyle(gridElement) : null;
  const font = computed?.font || '14px/1.4 "Segoe UI", Arial, sans-serif';
  const candidates = [columns.value[0] ?? ''];
  gridSource.value.forEach(row => candidates.push(row?.c0 ?? ''));
  
  const widest = Math.max(...candidates.map(c => measureTextWidth(c, font)));
  const padding = 36;
  const target = Math.max(gridColumns.value[0]?.minSize ?? 160, Math.ceil(widest) + padding);

  gridColumns.value[0].size = target;
  gridColumns.value = [...gridColumns.value];
}

let textMeasureCtx = null;
function getTextMeasureContext() {
  if (typeof document === 'undefined') return null;
  if (textMeasureCtx) return textMeasureCtx;
  const canvas = document.createElement('canvas');
  textMeasureCtx = canvas.getContext('2d');
  return textMeasureCtx;
}

function measureTextWidth(content, font) {
  const ctx = getTextMeasureContext();
  const text = String(content ?? '');
  if (!ctx || !text) return text.length * 14;
  ctx.font = font || '14px/1.4 "Segoe UI", Arial, sans-serif';
  return ctx.measureText(text).width;
}

async function applyStandardQueryResult(payload, isCurrent = () => true) {
  if (!isCurrent()) return;
  if (!payload || typeof payload !== 'object') return;
  const q = payload;
  if (Array.isArray(q.columns)) {
    if (!isDailyPage.value) {
      columns.value = q.columns;
      const isConstant = templateType.value === 'constant';
      const readonlyLimit = resolveReadonlyLimit(q.columns);
      readOnlyThreshold.value = readonlyLimit;
      const colDefs = q.columns.map((name, index) => {
        const isConstantPeerColumn = isConstant && (index === q.columns.length - 1) && (index > readonlyLimit);
        const isPeer = isPeerColumnIndex(index, name) || isConstantPeerColumn;
        const isBaseLocked = index <= readonlyLimit;
        const locked = isBaseLocked || (!isGlobalAdmin.value && isPeer);
        return {
          name: String(name ?? ''),
          prop: `c${index}`,
          size: index === 0 ? 220 : 120,
          __locked: isBaseLocked,
          readonly: locked || isReadOnlyForDate.value,
        };
      });
      gridColumns.value = colDefs;
      applyReadonlyToColumns();
    }
  }
  if (Array.isArray(q.rows)) {
    gridSource.value = q.rows.map(r => Array.isArray(r)
      ? r.reduce((acc, val, idx) => {
          acc[`c${idx}`] = (val === null || val === undefined) ? '' : String(val);
          return acc;
        }, {})
      : r
    );
    rows.value = q.rows;
    await autoSizeFirstColumn();
    if (!isCurrent()) return;
    applyReadonlyToColumns();
  }
  const linkagePayload = {
    entries: (templateDicts.value && templateDicts.value.entries) ? templateDicts.value.entries : {},
    linkage_dict: q && typeof q === 'object' ? q.linkage_dict : undefined,
    ['指标联动']: q && typeof q === 'object' ? q['指标联动'] : undefined,
  };
  rebuildLinkageMapFromPayload(rows.value, linkagePayload, { syncGrid: true });
  if (templateType.value === 'standard') {
    rebuildValidationRulesFromRows(rows.value);
    if (validationEnabled.value) {
      runFullValidation();
    } else {
      clearAllValidationIssues();
    }
  }
}
function onBizDateChanged(event) {
  const input = event.target
  const nextDate = input.value
  if (nextDate === bizDate.value) return
  if (!nextDate || correctionBusy.value || isPreparingSubmission.value || isSubmitting.value || efficiencyUploading.value) {
    input.value = bizDate.value
    return
  }
  if (correctionMode.value) {
    if (!window.confirm('切换日期将放弃当前修正草稿，是否继续？')) { input.value = bizDate.value; return; }
    cancelCorrectionDraft();
  }
  if (dirtySheets.size && !window.confirm('当前日期有未提交的修改，切换日期将放弃这些修改。是否继续？')) {
    input.value = bizDate.value
    return
  }
  dirtySheets.clear()
  bizDate.value = nextDate
}

// 同步失效旧日期；统一加载标准/常量/交叉表，避免两个日期 watcher 相互覆盖。
const stop = watch(
  () => bizDate.value,
  () => {
    complaintStats.value = null
    complaintAutofilledCells.value.clear()
    isComplaintModalOpen.value = false
    clearRefreshCountdown()
    sheetCache.clear()
    loadedEntryContext.value = null
    if (internalDateChange) return
    if (isPreparingSubmission.value || isSubmitting.value) {
      loadGeneration += 1
      isLoadingTemplate.value = false
      entryLoadError.value = '提交过程中日期发生变化，请重新加载'
      return
    }
    loadTemplate(null, { preserveDate: true }).then(loaded => {
      if (loaded) saveCurrentSheetToCache()
    }).catch(() => {})
  },
  { flush: 'sync' },
)

watch(
  () => route.params.sheetKey,
  () => {
    loadSheetValidationSwitch();
    loadSheetAiSwitch();
  },
);

watch(
  () => pageConfig.value,
  () => {
    loadSheetValidationSwitch();
    loadSheetAiSwitch();
  },
);

async function loadAiFlag() {
  try {
    const payload = await getDataAnalysisSchema(projectKey)
    const flags = payload?.ai_report_flags || {}
    allowNonAdminAiReport.value = Boolean(flags.allow_non_admin)
  } catch (err) {
    allowNonAdminAiReport.value = false
  }
}

watch(
  () => pageConfig.value,
  () => {
    loadAiFlag()
  },
  { immediate: true },
)

watch(() => [currentEntryContext.value, entryDataReady.value], () => {
  if (!entryDataReady.value) { correctionCells.value = []; return; }
  refreshCorrectionCells();
}, { flush: 'post' });
const correctionRefreshTimer = window.setInterval(refreshCorrectionCells, 15000);

onBeforeUnmount(() => {
  window.clearInterval(correctionRefreshTimer);
  loadGeneration += 1;
  if (submitFeedbackTimer !== null) {
    clearTimeout(submitFeedbackTimer);
    submitFeedbackTimer = null;
  }
  clearRefreshCountdown();
});
</script>

<style scoped>
/* 修正操作独立成行，避免挤占日期、普通提交和上传入口。 */
.correction-status { display: flex; flex-wrap: wrap; align-items: center; justify-content: space-between; gap: 12px 20px; padding: 16px; background: #eff6ff; color: #1d4ed8; margin-bottom: 12px; border: 1px solid #bfdbfe; border-radius: 10px; }
.correction-status__copy { flex: 1 1 300px; min-width: 0; font-size: 14px; }
.correction-status__copy p { margin: 6px 0 0; font-size: 13px; line-height: 1.7; color: #475569; overflow-wrap: anywhere; }
.correction-status__actions { display: flex; flex-wrap: wrap; align-items: center; justify-content: flex-end; gap: 10px; }
.correction-records-link { color: var(--primary-700); font-size: 13px; text-underline-offset: 3px; padding: 8px 0; }
.correction-status__actions .btn { white-space: nowrap; }
.correction-error { color: #b91c1c; margin: 0; line-height: 1.7; overflow-wrap: anywhere; }
.correction-status > .correction-error { flex-basis: 100%; }
.correction-modal { position: fixed; inset: 0; z-index: 1200; box-sizing: border-box; background: #0f172a88; display: grid; place-items: center; padding: 20px; overflow-y: auto; }
.correction-modal__panel { box-sizing: border-box; background: white; border-radius: 16px; padding: 24px; width: min(900px, 100%); max-height: calc(100dvh - 40px); overflow-y: auto; min-width: 0; }
.correction-modal__panel h2 { margin: 0; font-size: 20px; line-height: 1.5; }
.correction-modal__description { font-size: 14px; line-height: 1.7; color: var(--muted); overflow-wrap: anywhere; }
.correction-preview { max-height: 40dvh; max-width: 100%; overflow: auto; margin-bottom: 18px; border: 1px solid var(--border); border-radius: 8px; }
.correction-preview table { border-collapse: collapse; width: 100%; min-width: 540px; text-align: left; font-size: 13px; }
.correction-preview th, .correction-preview td { padding: 10px 12px; border-bottom: 1px solid #e2e8f0; line-height: 1.6; }
.correction-preview th { background: #f4f7fb; }
.correction-preview th:nth-child(n+3), .correction-preview td:nth-child(n+3) { text-align: right; font-variant-numeric: tabular-nums; }
.correction-modal__field { display: block; font-size: 14px; }
.correction-modal__field textarea { display: block; width: 100%; min-height: 90px; margin: 10px 0 20px; box-sizing: border-box; border: 1px solid var(--border); border-radius: 8px; padding: 12px; font: inherit; resize: vertical; }
.correction-modal__actions { display: flex; justify-content: flex-end; flex-wrap: wrap; gap: 10px; margin-top: 20px; }
@media (max-width: 640px) {
  .correction-status__actions { width: 100%; justify-content: flex-start; }
  .correction-modal { padding: 12px; }
  .correction-modal__panel { padding: 16px; max-height: calc(100dvh - 24px); }
  .correction-modal__panel h2 { font-size: 18px; }
}
.topbar {
  display: flex;
  flex-wrap: wrap;
  gap: 16px;
  margin-bottom: 16px;
  align-items: flex-start;
  justify-content: space-between;
}
.topbar__title-group {
  display: flex;
  flex-direction: column;
  gap: 6px;
  flex: 1 1 260px;
}
.topbar__actions {
  display: flex;
  flex-direction: column;
  gap: 10px;
  align-items: flex-end;
  flex: 2 1 640px;
  min-width: 0;
}
.topbar__status-row {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  justify-content: flex-end;
  gap: 8px;
  width: 100%;
}
.topbar__action-row {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  justify-content: flex-end;
  gap: 8px;
  width: 100%;
  -webkit-overflow-scrolling: touch;
  padding-bottom: 2px;
}
.topbar__buttons {
  display: inline-flex;
  flex-wrap: wrap;
  align-items: center;
  justify-content: flex-end;
  gap: 8px;
  min-width: 0;
  max-width: 100%;
}
.topbar__buttons .btn {
  min-width: auto;
  height: 34px;
  padding: 0 12px;
  font-size: 13px;
  white-space: nowrap;
  flex-shrink: 0;
}
.topbar__date {
  display: inline-flex;
  align-items: center;
  gap: 6px;
  margin-right: 4px;
  flex-shrink: 0;
  white-space: nowrap;
}

.table-wrap {
  overflow-x: auto;
  -webkit-overflow-scrolling: touch;
}

.table-wrap :deep(revo-grid) {
  min-width: 980px;
}

.date-group input[type="date"] { padding: 4px 8px; border: 1px solid var(--border); border-radius: 6px; }
.breadcrumb-spacing { margin-bottom: 12px; display: inline-block; }
.submit-time { font-size: 13px; color: var(--muted); margin-right: auto; }
.sheet-validation-toggle {
  width: 16px;
  height: 16px;
  margin-right: 4px;
  accent-color: var(--primary-600, #2563eb);
  cursor: pointer;
}
.sheet-validation-toggle:disabled {
  cursor: not-allowed;
  opacity: 0.5;
}
.submit-feedback { margin: 0 auto 20px; padding: 14px 24px; border-radius: 16px; font-weight: 600; font-size: 14px; line-height: 1.55; display: flex; justify-content: center; align-items: center; gap: 10px; border: 1px solid rgba(148, 163, 184, 0.28); box-shadow: none; width: min(100%, 620px); }
.submit-feedback--success { background: rgba(187, 247, 208, 0.9); color: #0f5132; border-color: rgba(34, 197, 94, 0.45); }
.submit-feedback--error { background: rgba(254, 226, 226, 0.92); color: #7f1d1d; border-color: rgba(248, 113, 113, 0.45); }
.submit-countdown { font-weight: 500; }
.submit-feedback-fade-enter-active,
.submit-feedback-fade-leave-active { transition: opacity 0.2s ease, transform 0.2s ease; }
.submit-feedback-fade-enter-from,
.submit-feedback-fade-leave-to { opacity: 0; transform: translateY(-8px); }
.validation-panel { margin-bottom: 16px; padding: 16px 20px; border: 1px dashed rgba(248, 113, 113, 0.6); background: rgba(254, 242, 242, 0.8); border-radius: 12px; }
.validation-panel__header { display: flex; gap: 8px; align-items: baseline; margin-bottom: 12px; font-size: 14px; }
.validation-panel__hint { color: #7f1d1d; font-weight: 500; }
.validation-panel__list { list-style: none; margin: 0; padding: 0; display: flex; flex-direction: column; gap: 8px; }
.validation-panel__item { display: flex; align-items: center; gap: 10px; font-size: 13px; line-height: 1.5; padding: 8px 12px; border-radius: 8px; background: rgba(255, 255, 255, 0.65); border: 1px solid rgba(248, 113, 113, 0.35); }
.validation-panel__item--warning { border-color: rgba(251, 191, 36, 0.5); background: rgba(255, 251, 235, 0.8); color: #92400e; }
.validation-panel__badge { font-size: 12px; font-weight: 700; padding: 2px 8px; border-radius: 999px; background: rgba(248, 113, 113, 0.15); color: #b91c1c; }
.validation-panel__item--warning .validation-panel__badge { background: rgba(251, 191, 36, 0.2); color: #b45309; }
.validation-panel__label { font-weight: 600; color: #1f2937; }
.validation-panel__message { flex: 1; color: #374151; }
.unit-analysis-inline {
  display: inline-flex;
  align-items: center;
  gap: 6px;
  padding: 4px 8px;
  border: 1px solid var(--border);
  border-radius: var(--radius);
  background: var(--neutral-50);
  color: var(--neutral-700);
}
.unit-analysis-inline input {
  width: 16px;
  height: 16px;
  accent-color: var(--primary-600, #2563eb);
}
.unit-analysis-toggle__hint { color: #64748b; font-size: 13px; }
.unit-analysis-toggle__switch { display: inline-flex; align-items: center; gap: 6px; font-weight: 600; color: #0f172a; }
.unit-analysis-toggle__switch input[type="checkbox"] {
  width: 16px;
  height: 16px;
  accent-color: var(--primary-600, #2563eb);
}
.unit-analysis-toggle__switch input:disabled + span { color: #94a3b8; }
.table-wrap { overflow: auto; }

@media (max-width: 768px) {
  .topbar {
    flex-direction: column;
    align-items: stretch;
    gap: 10px;
    margin-bottom: 12px;
  }
  .topbar__title-group {
    flex: none;
    gap: 4px;
  }
  .topbar__actions {
    align-items: stretch;
    flex: none;
    gap: 8px;
  }
  .topbar__status-row,
  .topbar__action-row {
    flex-direction: column;
    align-items: stretch;
    gap: 8px;
  }
  .submit-time {
    margin-right: 0;
    width: auto;
    flex: 1 1 100%;
  }
  .topbar__status-row {
    flex-direction: row;
    align-items: center;
    justify-content: flex-start;
    gap: 8px;
  }
  .unit-analysis-inline {
    width: auto;
    justify-content: flex-start;
    flex: 0 0 auto;
    max-width: 100%;
  }
  .topbar__date {
    width: 100%;
    justify-content: space-between;
  }
  .topbar__buttons {
    flex-direction: column;
  }
  .topbar__buttons .btn {
    width: 100%;
  }
  .validation-panel__item {
    flex-direction: column;
    align-items: flex-start;
  }
  .table-wrap {
    margin: 0 -12px;
    padding: 0 12px;
  }
  .table-wrap.card {
    border-radius: 0;
  }
}

/* 多表格单位 Tabs 栏样式 */
/* 多表格单位现代分段胶囊标签栏 (Segmented Pill Tabs) */
.unit-tabs-nav-wrapper {
  display: flex;
  align-items: center;
  margin-bottom: 20px;
  overflow-x: auto;
  scrollbar-width: none;
}
.unit-tabs-nav-wrapper::-webkit-scrollbar {
  display: none;
}

.unit-tabs-nav {
  display: inline-flex;
  align-items: center;
  gap: 6px;
  background-color: #f1f5f9;
  padding: 4px;
  border-radius: 12px;
  border: 1px solid #e2e8f0;
  box-shadow: inset 0 1px 2px rgba(15, 23, 42, 0.05);
}

.unit-tab-pill {
  position: relative;
  display: inline-flex;
  align-items: center;
  gap: 8px;
  padding: 8px 16px;
  border-radius: 8px;
  border: 1px solid transparent;
  background: transparent;
  color: #64748b;
  font-size: 14px;
  font-weight: 500;
  cursor: pointer;
  white-space: nowrap;
  user-select: none;
  transition: all 0.2s cubic-bezier(0.4, 0, 0.2, 1);
}

.unit-tab-pill:hover:not(.unit-tab-pill--active) {
  color: #1e293b;
  background-color: rgba(255, 255, 255, 0.7);
}

.unit-tab-pill--active {
  background-color: #ffffff !important;
  color: #1d4ed8 !important;
  font-weight: 600;
  border-color: #e2e8f0;
  box-shadow: 0 1px 3px rgba(15, 23, 42, 0.08), 0 4px 6px -1px rgba(15, 23, 42, 0.04);
}

.tab-index {
  display: inline-flex;
  align-items: center;
  justify-content: center;
  min-width: 20px;
  height: 20px;
  padding: 0 5px;
  border-radius: 6px;
  background-color: #e2e8f0;
  color: #475569;
  font-size: 12px;
  font-weight: 700;
  line-height: 1;
  transition: all 0.2s ease;
}

.unit-tab-pill--active .tab-index {
  background-color: #eff6ff;
  color: #2563eb;
  border: 1px solid #bfdbfe;
}

.tab-name {
  line-height: 1.2;
}

.tab-status-dot {
  width: 7px;
  height: 7px;
  border-radius: 50%;
  flex-shrink: 0;
  display: inline-block;
  margin-left: 2px;
}

.tab-status-dot--success {
  background-color: #10b981;
  box-shadow: 0 0 0 2px rgba(16, 185, 129, 0.2);
}

.tab-status-dot--error {
  background-color: #ef4444;
  box-shadow: 0 0 0 2px rgba(239, 68, 68, 0.25);
}

/* 顶部操作区按钮优化 */
.efficiency-upload-btn {
  font-weight: 600 !important;
  color: #0369a1 !important;
  background: #f0f9ff !important;
  border: 1px solid #bae6fd !important;
  border-radius: 8px !important;
  transition: all 0.2s cubic-bezier(0.4, 0, 0.2, 1);
  box-shadow: 0 1px 2px rgba(2, 132, 199, 0.08);
  display: inline-flex;
  align-items: center;
  gap: 6px;
}

.efficiency-upload-btn:hover {
  background: #e0f2fe !important;
  border-color: #7dd3fc !important;
  color: #0284c7 !important;
  transform: translateY(-1px);
  box-shadow: 0 4px 6px -1px rgba(2, 132, 199, 0.15);
}

.complaint-upload-btn {
  font-weight: 600 !important;
  color: #9a3412 !important;
  background: #fff7ed !important;
  border: 1px solid #fed7aa !important;
  border-radius: 8px !important;
  transition: all 0.2s cubic-bezier(0.4, 0, 0.2, 1);
  box-shadow: 0 1px 2px rgba(194, 65, 12, 0.08);
  display: inline-flex;
  align-items: center;
  gap: 6px;
}
.complaint-upload-btn:hover {
  background: #ffedd5 !important;
  border-color: #fdba74 !important;
  color: #c2410c !important;
  transform: translateY(-1px);
  box-shadow: 0 4px 6px -1px rgba(194, 65, 12, 0.15);
}

.complaint-upload-btn:disabled,
.complaint-upload-btn.is-disabled-btn {
  opacity: 0.65 !important;
  cursor: not-allowed !important;
  background: #f8fafc !important;
  border-color: #cbd5e1 !important;
  color: #94a3b8 !important;
  padding: 0 10px !important;
  font-size: 12px !important;
  transform: none !important;
  box-shadow: none !important;
}

.complaint-auto-pull-btn {
  font-weight: 600 !important;
  color: #ffffff !important;
  background: linear-gradient(135deg, #2563eb, #1d4ed8) !important;
  border: 1px solid #1d4ed8 !important;
  border-radius: 8px !important;
  box-shadow: 0 2px 4px rgba(37, 99, 235, 0.2) !important;
  transition: all 0.2s cubic-bezier(0.4, 0, 0.2, 1);
  display: inline-flex;
  align-items: center;
  gap: 6px;
}

.complaint-auto-pull-btn:hover:not(:disabled) {
  background: linear-gradient(135deg, #1d4ed8, #1e40af) !important;
  transform: translateY(-1px);
  box-shadow: 0 4px 6px -1px rgba(37, 99, 235, 0.3) !important;
}

.complaint-view-btn {
  font-weight: 600 !important;
  color: #b45309 !important;
  background: #fef3c7 !important;
  border: 1px solid #fde68a !important;
  border-radius: 8px !important;
  transition: all 0.2s cubic-bezier(0.4, 0, 0.2, 1);
  box-shadow: 0 1px 2px rgba(180, 83, 9, 0.08);
  display: inline-flex;
  align-items: center;
  gap: 6px;
}
.complaint-view-btn:hover {
  background: #fde68a !important;
  border-color: #fcd34d !important;
  color: #92400e !important;
  transform: translateY(-1px);
  box-shadow: 0 4px 6px -1px rgba(180, 83, 9, 0.15);
}

/* 模态弹窗遮罩 */
.complaint-modal-overlay {
  position: fixed;
  top: 0;
  left: 0;
  right: 0;
  bottom: 0;
  background: rgba(15, 23, 42, 0.55);
  backdrop-filter: blur(4px);
  z-index: 1050;
  display: flex;
  align-items: center;
  justify-content: center;
  padding: 24px;
}

/* 模态框主体卡片 */
.complaint-modal-card {
  background: #ffffff;
  border-radius: 12px;
  box-shadow: 0 20px 25px -5px rgba(0, 0, 0, 0.2), 0 10px 10px -5px rgba(0, 0, 0, 0.04);
  width: 95%;
  max-width: 1100px;
  max-height: 90vh;
  display: flex;
  flex-direction: column;
  overflow: hidden;
  border: 1px solid #e2e8f0;
}

/* 弹窗头部 */
.complaint-modal-header {
  padding: 16px 24px;
  background: linear-gradient(135deg, #fff7ed 0%, #ffedd5 100%);
  border-bottom: 1px solid #fed7aa;
  display: flex;
  align-items: center;
  justify-content: space-between;
}
.complaint-modal-title-group h3 {
  margin: 0;
  font-size: 17px;
  font-weight: 700;
  color: #9a3412;
  display: flex;
  align-items: center;
  gap: 8px;
}
.complaint-modal-subtitle {
  font-size: 12px;
  color: #c2410c;
  margin-top: 2px;
  display: block;
}
.complaint-modal-close-btn {
  background: transparent;
  border: none;
  font-size: 18px;
  line-height: 1;
  color: #9a3412;
  cursor: pointer;
  padding: 6px 10px;
  border-radius: 6px;
  transition: all 0.15s ease;
}
.complaint-modal-close-btn:hover {
  background: #fed7aa;
  color: #7c2d12;
}

/* 弹窗内容区 */
.complaint-modal-body {
  padding: 20px 24px;
  overflow-y: auto;
  flex: 1;
  display: flex;
  flex-direction: column;
  gap: 16px;
}

/* 时段标签栏 */
.complaint-meta-bar {
  display: flex;
  flex-wrap: wrap;
  gap: 12px;
  background: #f8fafc;
  padding: 10px 14px;
  border-radius: 8px;
  border: 1px solid #e2e8f0;
}
.complaint-badge {
  font-size: 13px;
  color: #475569;
}
.complaint-badge strong {
  color: #1e293b;
  font-weight: 600;
}

/* 警告提示框 */
.complaint-alert-box {
  background: #fef2f2;
  border: 1px solid #fecaca;
  border-radius: 8px;
  padding: 12px 16px;
  color: #991b1b;
}
.complaint-alert-title {
  font-weight: 600;
  font-size: 13px;
}
.complaint-alert-list {
  margin: 6px 0 0 18px;
  padding: 0;
  font-size: 12px;
  max-height: 80px;
  overflow-y: auto;
}

/* 表格区块标题 */
.complaint-section-header {
  display: flex;
  align-items: baseline;
  justify-content: space-between;
  margin-top: 4px;
}
.complaint-section-header h4 {
  margin: 0;
  font-size: 14px;
  font-weight: 600;
  color: #334155;
}
.complaint-section-hint {
  font-size: 12px;
  color: #d97706;
}

/* 统计表格 */
.complaint-table-wrap {
  border: 1px solid #e2e8f0;
  border-radius: 8px;
  overflow: auto;
  max-height: 280px;
  background: #fff;
}
.complaint-table {
  width: 100%;
  border-collapse: collapse;
  font-size: 13px;
  text-align: right;
}
.complaint-table th,
.complaint-table td {
  padding: 8px 12px;
  border-bottom: 1px solid #f1f5f9;
}
.complaint-table thead th {
  position: sticky;
  top: 0;
  background: #fff7ed;
  color: #9a3412;
  font-weight: 600;
  border-bottom: 2px solid #fed7aa;
  z-index: 1;
}
.complaint-table tbody tr:hover {
  background-color: #fffbeb;
}
.complaint-table .unit-th {
  text-align: left;
  font-weight: 600;
  color: #1e293b;
  background: inherit;
}
.complaint-number-btn {
  background: transparent;
  border: none;
  color: #c2410c;
  font-weight: 600;
  font-family: inherit;
  cursor: pointer;
  padding: 2px 6px;
  border-radius: 4px;
  text-decoration: underline;
  text-underline-offset: 3px;
  transition: all 0.15s ease;
}
.complaint-number-btn:hover {
  background: #fed7aa;
  color: #7c2d12;
}

.complaint-unmatched-note {
  margin: 0;
  font-size: 12px;
  color: #64748b;
  line-height: 1.5;
}

/* 明细穿透核对区域 */
.complaint-detail-section {
  border-top: 1px dashed #cbd5e1;
  padding-top: 14px;
}
.complaint-detail-header {
  display: flex;
  align-items: center;
  justify-content: space-between;
  margin-bottom: 10px;
}
.complaint-detail-selectors {
  display: flex;
  gap: 16px;
  font-size: 13px;
  color: #475569;
}
.complaint-select {
  padding: 4px 8px;
  border: 1px solid #cbd5e1;
  border-radius: 6px;
  background: #ffffff;
  color: #1e293b;
  font-size: 13px;
}
.complaint-detail-count {
  font-size: 13px;
  color: #64748b;
}
.complaint-detail-count strong {
  color: #9a3412;
}
.complaint-detail-table-wrap {
  max-height: 200px;
}
.complaint-detail-table {
  text-align: left;
}
.complaint-detail-table th {
  background: #f8fafc !important;
  color: #475569 !important;
  border-bottom: 2px solid #e2e8f0 !important;
}
.complaint-detail-table .font-mono {
  font-family: monospace;
  font-size: 12px;
  color: #334155;
}
.complaint-detail-table .empty-cell {
  text-align: center;
  color: #94a3b8;
  padding: 24px;
}
.status-tag {
  display: inline-block;
  padding: 2px 8px;
  border-radius: 4px;
  font-size: 12px;
  font-weight: 500;
}
.status-done {
  background: #dcfce7;
  color: #15803d;
}
.status-pending {
  background: #fef3c7;
  color: #b45309;
}

/* 弹窗底部操作栏 */
.complaint-modal-footer {
  padding: 14px 24px;
  background: #f8fafc;
  border-top: 1px solid #e2e8f0;
  display: flex;
  align-items: center;
  justify-content: space-between;
}
.complaint-modal-footer-left {
  display: flex;
  gap: 10px;
}
.complaint-modal-footer-right {
  display: flex;
  gap: 12px;
}
.complaint-modal-fill-btn {
  font-weight: 600 !important;
  background: linear-gradient(135deg, #f59e0b 0%, #d97706 100%) !important;
  border-color: #b45309 !important;
  color: #ffffff !important;
  box-shadow: 0 2px 4px rgba(217, 119, 6, 0.25) !important;
  transition: all 0.2s ease !important;
}
.complaint-modal-fill-btn:hover:not(:disabled) {
  background: linear-gradient(135deg, #d97706 0%, #b45309 100%) !important;
  box-shadow: 0 4px 8px rgba(217, 119, 6, 0.35) !important;
  transform: translateY(-1px);
}

/* 人性化暖金高亮：一键填入后单元格呼吸发光提醒 */
:deep(.complaint-autofill-highlight) {
  background-color: #fef3c7 !important;
  color: #92400e !important;
  font-weight: 700 !important;
  position: relative;
  box-shadow: inset 0 0 0 1.5px #f59e0b !important;
  animation: complaintHighlightPulse 2s ease-in-out infinite alternate;
}

@keyframes complaintHighlightPulse {
  0% {
    background-color: #fef3c7;
    box-shadow: inset 0 0 0 1.5px #f59e0b;
  }
  100% {
    background-color: #fde68a;
    box-shadow: inset 0 0 0 2px #d97706, 0 0 8px rgba(245, 158, 11, 0.45);
  }
}

.submit-all-btn {
  font-weight: 600 !important;
  background: linear-gradient(135deg, #10b981 0%, #059669 100%) !important;
  border-color: #047857 !important;
  box-shadow: 0 2px 4px rgba(5, 150, 105, 0.2);
  transition: all 0.2s ease;
  padding: 0 14px !important;
}
.submit-all-btn:hover {
  background: linear-gradient(135deg, #059669 0%, #047857 100%) !important;
  box-shadow: 0 4px 8px rgba(5, 150, 105, 0.25);
  transform: translateY(-1px);
}
.text-btn {
  font-size: 12px !important;
  color: #64748b !important;
  background: transparent !important;
  border: 1px solid transparent !important;
  padding: 0 8px !important;
  height: 32px !important;
}
.text-btn:hover {
  color: #1e293b !important;
  background: #f1f5f9 !important;
}
</style>
