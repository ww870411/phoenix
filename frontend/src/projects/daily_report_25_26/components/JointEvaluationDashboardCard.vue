<template>
  <div ref="cardRootRef" class="joint-eval-dashboard-card">
    <div class="joint-eval-dashboard-header">
      <div class="joint-eval-dashboard-header__left">
        <h3 class="joint-eval-dashboard-title">主城区供热联合评价</h3>
        <span class="joint-eval-dashboard-subtitle">
          以采暖度日数 HDD20 为基础的“投入偏差 × 服务效果”双维诊断（近 7 日轨迹）
        </span>
      </div>
      <div v-if="effectiveDateLabel" class="joint-eval-dashboard-header__right">
        <span
          class="joint-eval-date-badge"
          :class="{ 'is-fallback': fellBackToNearest }"
        >
          {{
            fellBackToNearest
              ? `非测算期 · 展示最近有效评价日 ${effectiveDateLabel}`
              : `评价基准日：${effectiveDateLabel}`
          }}
        </span>
      </div>
    </div>

    <!-- 加载中与错误态 -->
    <div v-if="loading && !hasData" class="joint-eval-state-box">
      <div class="joint-eval-spinner"></div>
      <span>正在测算主城区供热联合评价近 7 日轨迹…</span>
    </div>
    <div v-else-if="errorMsg" class="joint-eval-state-box joint-eval-state-box--error">
      <span>{{ errorMsg }}</span>
    </div>
    <div v-else-if="payload && !hasValidEvaluation" class="joint-eval-state-box">
      <span>暂无可展示的联合评价有效测算数据</span>
    </div>

    <!-- 双图联动展示区：左四象限轨迹 + 右耗热量对照与投诉强度联动走势 -->
    <div v-show="hasData && hasValidEvaluation" class="joint-eval-charts-grid">
      <article class="joint-eval-chart-panel">
        <header class="joint-eval-chart-header">
          <h4 class="joint-eval-chart-title">四象限联合评价演进轨迹</h4>
          <p class="joint-eval-chart-desc">
            横轴：气象修正供热偏差率（0% 为中性线）；纵轴：用户投诉强度指数（100 为中性线）。按时间序号串联演进路径。
          </p>
        </header>

        <div v-if="trajectoryTimeMeta" class="time-order-strip">
          <span class="time-order-badge start">起点 {{ trajectoryTimeMeta.firstLabel }}</span>
          <span class="time-order-bar" aria-hidden="true"></span>
          <span class="time-order-badge end">最新 {{ trajectoryTimeMeta.lastLabel }}</span>
          <span class="time-order-hint">
            点位由小到大、颜色由晴空蓝渐变至珊瑚红，箭头指示推进方向
          </span>
        </div>

        <div ref="quadrantChartEl" class="joint-eval-canvas quadrant-canvas"></div>
      </article>

      <div class="joint-eval-columns-divider"></div>

      <article class="joint-eval-chart-panel">
        <header class="joint-eval-chart-header">
          <h4 class="joint-eval-chart-title">耗热量对照与投诉强度联动走势</h4>
          <p class="joint-eval-chart-desc">
            上图：实际耗热量 vs 参考耗热量基准；下图：实际投诉量（按象限着色）vs 参考投诉基准。
          </p>
        </header>

        <div ref="trendChartEl" class="joint-eval-canvas trend-canvas"></div>
      </article>
    </div>
  </div>
</template>

<script setup>
import { computed, nextTick, onBeforeUnmount, onMounted, ref, watch } from 'vue'
import * as echarts from 'echarts'
import { getDashboardJointEvaluation } from '../services/api'
import {
  buildQuadrantChartOption,
  buildTrajectoryPoints,
  buildTrendChartOption,
  computeTrajectoryTimeMeta,
} from '../utils/jointEvaluationCharts'

const props = defineProps({
  projectKey: {
    type: String,
    default: 'daily_report_25_26',
  },
  bizDate: {
    type: String,
    default: '',
  },
})

const cardRootRef = ref(null)
const quadrantChartEl = ref(null)
const trendChartEl = ref(null)

const loading = ref(false)
const errorMsg = ref('')
const payload = ref(null)
const highlightedRowKey = ref('')

let quadrantChart = null
let trendChart = null
let resizeObserver = null
let abortController = null
let resizeRafId = 0
let quadrantIndexByRowKey = new Map()
let trendIndexByRowKey = new Map()
let trendRowKeys = []
let activeSyncSource = null
let lastRenderedWidth = 0
let lastRenderedMobile = false

const dailyRows = computed(() => (Array.isArray(payload.value?.daily_rows) ? payload.value.daily_rows : []))
const summary = computed(() => payload.value?.summary || null)
const trajectorySummary = computed(() => payload.value?.trajectory_summary || null)
const forecastData = computed(() => payload.value?.forecast || null)

const hasData = computed(() => Boolean(payload.value))
const hasValidEvaluation = computed(() => Boolean(payload.value?.anchor_in_valid_window) && dailyRows.value.length > 0)
const effectiveDateLabel = computed(() => payload.value?.effective_date || payload.value?.anchor_date || '')
const fellBackToNearest = computed(() => Boolean(payload.value?.fell_back_to_nearest))

const trajectoryTimeMeta = computed(() =>
  computeTrajectoryTimeMeta({
    pts: buildTrajectoryPoints({ mode: 'single', periodDays: 1, dailyRows: dailyRows.value }),
    orderedGroups: [],
    onlyShowGroups: false,
    usePeriods: false,
  }),
)

const isExportStandardActive = () =>
  Boolean(cardRootRef.value?.closest('.dashboard-page--export-standard'))

const isMobileMode = () => {
  if (isExportStandardActive()) return false
  return typeof window !== 'undefined' && window.innerWidth <= 640
}

function syncHoverToTrend(rowKey) {
  if (!trendChart || !rowKey) return
  const tIdx = trendIndexByRowKey.get(rowKey)
  if (tIdx == null) return
  trendChart.dispatchAction({ type: 'downplay' })
  trendChart.dispatchAction({ type: 'highlight', seriesIndex: 0, dataIndex: tIdx })
  trendChart.dispatchAction({ type: 'highlight', seriesIndex: 3, dataIndex: tIdx })
  trendChart.dispatchAction({ type: 'showTip', seriesIndex: 0, dataIndex: tIdx })
}

function syncHoverToQuadrant(rowKey) {
  if (!quadrantChart || !rowKey) return
  const qIdx = quadrantIndexByRowKey.get(rowKey)
  quadrantChart.dispatchAction({ type: 'downplay', seriesName: '运行点位' })
  if (qIdx == null) {
    quadrantChart.dispatchAction({ type: 'hideTip' })
    return
  }
  quadrantChart.dispatchAction({ type: 'highlight', seriesName: '运行点位', dataIndex: qIdx })
  quadrantChart.dispatchAction({ type: 'showTip', seriesName: '运行点位', dataIndex: qIdx })
}

function clearChartSyncPreview() {
  activeSyncSource = null
  quadrantChart?.dispatchAction({ type: 'downplay', seriesName: '运行点位' })
  quadrantChart?.dispatchAction({ type: 'hideTip' })
  trendChart?.dispatchAction({ type: 'downplay' })
  trendChart?.dispatchAction({ type: 'hideTip' })
}

function toggleFocusedRow(rowKey) {
  if (!rowKey) return
  highlightedRowKey.value = highlightedRowKey.value === rowKey ? '' : rowKey
  renderAllCharts()
}

function bindQuadrantEvents(chart) {
  chart.on('click', (params) => {
    if (params?.data?.rowKey) {
      toggleFocusedRow(params.data.rowKey)
    }
  })
  chart.on('mouseover', (params) => {
    if (params?.seriesName === '运行点位' && params?.data?.rowKey) {
      activeSyncSource = 'quadrant'
      syncHoverToTrend(params.data.rowKey)
    }
  })
  chart.on('globalout', () => {
    if (activeSyncSource === 'quadrant') {
      clearChartSyncPreview()
    }
  })
}

function bindTrendEvents(chart) {
  const zr = chart.getZr()
  const isInsideGrid = pt =>
    chart.containPixel({ gridIndex: 0 }, pt) || chart.containPixel({ gridIndex: 1 }, pt)

  chart.on('updateAxisPointer', (event) => {
    if (activeSyncSource === 'quadrant') return
    const axisInfo = Array.isArray(event?.axesInfo) ? event.axesInfo[0] : null
    const rawIdx = axisInfo?.value
    const idx = typeof rawIdx === 'number' ? rawIdx : Number(rawIdx)
    if (!Number.isInteger(idx) || idx < 0 || idx >= trendRowKeys.length) return
    activeSyncSource = 'trend'
    syncHoverToQuadrant(trendRowKeys[idx])
  })

  chart.on('globalout', () => {
    if (activeSyncSource === 'trend') {
      clearChartSyncPreview()
    }
  })

  zr.on('click', (event) => {
    if (!trendRowKeys.length) return
    const pt = [event.offsetX, event.offsetY]
    if (!isInsideGrid(pt)) return
    const gridIdx = chart.containPixel({ gridIndex: 0 }, pt) ? 0 : 1
    const coord = chart.convertFromPixel({ seriesIndex: gridIdx === 0 ? 0 : 3 }, pt)
    const idx = Array.isArray(coord) ? Math.round(coord[0]) : -1
    if (idx >= 0 && idx < trendRowKeys.length) {
      toggleFocusedRow(trendRowKeys[idx])
    }
  })
}

function renderQuadrantChart() {
  if (!quadrantChartEl.value || !hasValidEvaluation.value) return
  if (!quadrantChart) {
    quadrantChart = echarts.init(quadrantChartEl.value)
    bindQuadrantEvents(quadrantChart)
  }
  const exportMode = isExportStandardActive()
  const pts = buildTrajectoryPoints({
    mode: 'single',
    periodDays: 1,
    dailyRows: dailyRows.value,
  })
  const { option, indexByRowKey } = buildQuadrantChartOption({
    pts,
    summary: summary.value,
    trajectorySummary: trajectorySummary.value,
    dailyRows: dailyRows.value,
    mode: 'single',
    periodDays: 1,
    colorMode: 'time',
    showEmpiricalBand: true,
    showAggregateStar: true,
    showArrowLines: true,
    highlightedRowKey: highlightedRowKey.value,
    isFullscreen: false,
    isMobile: isMobileMode(),
    animation: !exportMode,
    chartWidth: quadrantChartEl.value.clientWidth || quadrantChart.getWidth() || 620,
    chartHeight: quadrantChartEl.value.clientHeight || quadrantChart.getHeight() || 460,
  })
  quadrantIndexByRowKey = indexByRowKey
  quadrantChart.setOption(option, true)
}

function renderTrendChart() {
  if (!trendChartEl.value || !hasValidEvaluation.value) return
  if (!trendChart) {
    trendChart = echarts.init(trendChartEl.value)
    bindTrendEvents(trendChart)
  }
  const exportMode = isExportStandardActive()
  const { option, rowKeys, indexByRowKey } = buildTrendChartOption({
    mode: 'single',
    periodDays: 1,
    dailyRows: dailyRows.value,
    forecastData: forecastData.value,
    trendMetricMode: 'heat',
    highlightedRowKey: highlightedRowKey.value,
    isFullscreen: false,
    isMobile: isMobileMode(),
    animation: !exportMode,
    chartHeight: trendChartEl.value.clientHeight || trendChart.getHeight() || 498,
  })
  trendRowKeys = rowKeys
  trendIndexByRowKey = indexByRowKey
  trendChart.setOption(option, true)
}

function renderAllCharts() {
  if (!hasValidEvaluation.value) return
  lastRenderedWidth = quadrantChartEl.value?.clientWidth || 0
  lastRenderedMobile = isMobileMode()
  quadrantChart?.resize()
  trendChart?.resize()
  renderQuadrantChart()
  renderTrendChart()
}

function handleResize() {
  if (!hasValidEvaluation.value) return
  if (resizeRafId) cancelAnimationFrame(resizeRafId)
  resizeRafId = requestAnimationFrame(() => {
    resizeRafId = 0
    const currentWidth = quadrantChartEl.value?.clientWidth || 0
    const mobileNow = isMobileMode()
    if (Math.abs(currentWidth - lastRenderedWidth) > 30 || mobileNow !== lastRenderedMobile) {
      renderAllCharts()
    } else {
      quadrantChart?.resize()
      trendChart?.resize()
    }
  })
}

async function loadData() {
  abortController?.abort()
  const requestController = new AbortController()
  abortController = requestController

  payload.value = null
  highlightedRowKey.value = ''
  activeSyncSource = null
  loading.value = true
  errorMsg.value = ''

  try {
    const res = await getDashboardJointEvaluation(props.projectKey, {
      showDate: props.bizDate,
      periodCount: 7,
      signal: requestController.signal,
    })
    if (abortController !== requestController) return
    payload.value = res
    await nextTick()
    if (abortController === requestController && hasValidEvaluation.value) {
      renderAllCharts()
    }
  } catch (err) {
    if (abortController === requestController && err?.name !== 'AbortError') {
      errorMsg.value = err instanceof Error ? err.message : '加载主城区供热联合评价失败'
      console.error('[JointEvaluationDashboardCard] 加载失败:', err)
    }
  } finally {
    if (abortController === requestController) {
      loading.value = false
    }
  }
}

watch(
  () => [props.projectKey, props.bizDate],
  () => {
    loadData()
  },
  { immediate: true, flush: 'sync' },
)

onMounted(() => {
  if (typeof ResizeObserver !== 'undefined') {
    resizeObserver = new ResizeObserver(() => {
      handleResize()
    })
    if (quadrantChartEl.value) resizeObserver.observe(quadrantChartEl.value)
    if (trendChartEl.value) resizeObserver.observe(trendChartEl.value)
  }
  window.addEventListener('resize', handleResize)
})

onBeforeUnmount(() => {
  abortController?.abort()
  abortController = null
  if (resizeRafId) cancelAnimationFrame(resizeRafId)
  resizeObserver?.disconnect()
  resizeObserver = null
  window.removeEventListener('resize', handleResize)
  if (quadrantChart) {
    quadrantChart.dispose()
    quadrantChart = null
  }
  if (trendChart) {
    trendChart.dispose()
    trendChart = null
  }
})

defineExpose({
  renderAllCharts,
  resize: handleResize,
})
</script>

<style scoped>
.joint-eval-dashboard-card {
  background: #ffffff;
  border-radius: 16px;
  border: 1px solid rgba(148, 163, 184, 0.28);
  box-shadow: 0 8px 18px rgba(15, 23, 42, 0.08);
  padding: 20px 24px;
  display: flex;
  flex-direction: column;
  gap: 16px;
  width: 100%;
  box-sizing: border-box;
}

.joint-eval-dashboard-header {
  display: flex;
  flex-direction: column;
  gap: 10px;
}

@media (min-width: 860px) {
  .joint-eval-dashboard-header {
    flex-direction: row;
    align-items: center;
    justify-content: space-between;
  }
}

.joint-eval-dashboard-header__left {
  display: flex;
  flex-direction: column;
  gap: 4px;
}

.joint-eval-dashboard-title {
  margin: 0;
  font-size: 20px;
  font-weight: 700;
  color: #0f172a;
}

.joint-eval-dashboard-subtitle {
  font-size: 12.5px;
  color: #64748b;
}

.joint-eval-dashboard-header__right {
  display: flex;
  align-items: center;
  flex-wrap: wrap;
  gap: 10px;
}

.joint-eval-date-badge {
  display: inline-flex;
  align-items: center;
  padding: 4px 12px;
  border-radius: 999px;
  font-size: 12px;
  font-weight: 600;
  color: #1e40af;
  background: #eff6ff;
  border: 1px solid #bfdbfe;
}

.joint-eval-date-badge.is-fallback {
  color: #92400e;
  background: #fffbeb;
  border-color: #fde68a;
}

.joint-eval-state-box {
  min-height: 180px;
  display: flex;
  align-items: center;
  justify-content: center;
  gap: 10px;
  color: #64748b;
  font-size: 13.5px;
  background: #f8fafc;
  border: 1px dashed #cbd5e1;
  border-radius: 12px;
}

.joint-eval-state-box--error {
  color: #b91c1c;
  background: #fef2f2;
  border-color: #fecaca;
}

.joint-eval-spinner {
  width: 18px;
  height: 18px;
  border-radius: 50%;
  border: 2px solid #cbd5e1;
  border-top-color: #2563eb;
  animation: joint-eval-spin 0.8s linear infinite;
}

@keyframes joint-eval-spin {
  to {
    transform: rotate(360deg);
  }
}

.joint-eval-charts-grid {
  display: grid;
  grid-template-columns: 1fr;
  gap: 18px;
  width: 100%;
}

.joint-eval-columns-divider {
  display: none;
}

@media (min-width: 1024px) {
  .joint-eval-charts-grid {
    grid-template-columns: minmax(0, 1fr) auto minmax(0, 1fr);
    gap: 18px;
    align-items: stretch;
  }

  .joint-eval-columns-divider {
    display: block;
    width: 1px;
    background: #e2e8f0;
    margin: 4px 0;
  }
}

.joint-eval-chart-panel {
  display: flex;
  flex-direction: column;
  gap: 10px;
  min-width: 0;
}

.joint-eval-chart-header {
  display: flex;
  flex-direction: column;
  gap: 4px;
}

.joint-eval-chart-title {
  margin: 0;
  font-size: 16px;
  font-weight: 800;
  color: #0f172a;
}

.joint-eval-chart-desc {
  margin: 0;
  font-size: 12px;
  color: #64748b;
  line-height: 1.45;
}

.time-order-strip {
  display: flex;
  align-items: center;
  gap: 8px;
  flex-wrap: wrap;
  padding: 6px 12px;
  background: #f8fafc;
  border: 1px solid #e2e8f0;
  border-radius: 10px;
  font-size: 11.5px;
  color: #475569;
}

.time-order-badge {
  font-weight: 700;
  padding: 2px 7px;
  border-radius: 999px;
  font-size: 11px;
}

.time-order-badge.start {
  background: #e0f2fe;
  color: #0369a1;
  border: 1px solid #7dd3fc;
}

.time-order-badge.end {
  background: #fef2f2;
  color: #dc2626;
  border: 1px solid #fca5a5;
}

.time-order-bar {
  width: 88px;
  height: 7px;
  border-radius: 999px;
  background: linear-gradient(90deg, #0ea5e9 0%, #6366f1 35%, #d946ef 70%, #ef4444 100%);
  display: inline-block;
}

.time-order-hint {
  color: #64748b;
  font-size: 11px;
}

.joint-eval-canvas {
  width: 100%;
}

.quadrant-canvas {
  height: 460px;
}

.trend-canvas {
  height: 498px;
}

@media (max-width: 640px) {
  .joint-eval-dashboard-card {
    padding: 16px;
    border-radius: 14px;
  }

  .joint-eval-dashboard-title {
    font-size: 17px;
  }

  .quadrant-canvas {
    height: 360px;
  }

  .trend-canvas {
    height: 456px;
  }
}
</style>

<style>
/* PDF 导出标准宽屏锁定样式（置于非 scoped 块中，避免 :global() 后代选择器被 Vue 编译器剥离） */
.dashboard-page--export-standard .joint-eval-dashboard-card {
  padding: 20px 24px !important;
  border-radius: 16px !important;
  gap: 16px !important;
  box-sizing: border-box !important;
}

.dashboard-page--export-standard .joint-eval-dashboard-header {
  flex-direction: row !important;
  align-items: center !important;
  justify-content: space-between !important;
}

.dashboard-page--export-standard .joint-eval-dashboard-title {
  font-size: 20px !important;
}

.dashboard-page--export-standard .joint-eval-charts-grid {
  display: grid !important;
  grid-template-columns: minmax(0, 1fr) auto minmax(0, 1fr) !important;
  gap: 18px !important;
  align-items: stretch !important;
}

.dashboard-page--export-standard .joint-eval-columns-divider {
  display: block !important;
  width: 1px !important;
  background: #e2e8f0 !important;
  margin: 4px 0 !important;
}

.dashboard-page--export-standard .joint-eval-chart-panel {
  min-width: 0 !important;
}

.dashboard-page--export-standard .quadrant-canvas {
  height: 460px !important;
}

.dashboard-page--export-standard .trend-canvas {
  height: 498px !important;
}
</style>
