<template>
  <div ref="cardRootRef" class="network-loss-card">
    <!-- 顶部标题与紧凑图例栏 -->
    <div class="network-loss-header">
      <div class="network-loss-header__top">
        <h3 class="network-loss-title">主城区近{{ days }}日热网损耗</h3>
        <span v-if="dateRangeLabel" class="network-loss-range">{{ dateRangeLabel }}</span>
      </div>
      <div class="network-loss-legend" aria-label="图例说明">
        <span class="nl-legend-item">
          <span class="nl-legend-bar"></span>日网损量
        </span>
        <span class="nl-legend-item">
          <span class="nl-legend-line nl-legend-line--curr"></span>本期网损率
        </span>
        <span class="nl-legend-item">
          <span class="nl-legend-line nl-legend-line--avg"></span>{{ days }}日均值
        </span>
        <span class="nl-legend-item">
          <span class="nl-legend-line nl-legend-line--peer"></span>同期网损率
        </span>
      </div>
    </div>

    <!-- 加载中与异常态 -->
    <div v-if="loading && !hasData" class="nl-state-box">
      <div class="nl-spinner"></div>
      <span>正在读取近{{ days }}日网损数据…</span>
    </div>
    <div v-else-if="errorMsg" class="nl-state-box nl-state-box--error">
      <span>{{ errorMsg }}</span>
      <button type="button" class="nl-retry-btn" @click="loadData">重试</button>
    </div>
    <div v-else-if="!hasData" class="nl-state-box">
      <span>暂无可展示的网损数据</span>
    </div>

    <!-- 纵向双泳道：汽网网损 + 高温水网网损 -->
    <div v-show="hasData" class="nl-lanes">
      <!-- 泳道 1：汽网网损 -->
      <section class="nl-lane" v-if="steamItem">
        <div class="nl-lane-header">
          <div class="nl-lane-header__left">
            <span class="nl-dot nl-dot--steam"></span>
            <span class="nl-lane-name">{{ steamItem.short_title || '汽网' }}</span>
            <strong class="nl-latest-rate nl-latest-rate--steam">
              {{ formatRate(steamItem.summary?.latest_rate) }}
            </strong>
            <span
              v-if="steamItem.summary?.latest_rate_diff_pp !== null && steamItem.summary?.latest_rate_diff_pp !== undefined"
              class="nl-diff-badge"
              :class="steamItem.summary.latest_rate_diff_pp <= 0 ? 'is-good' : 'is-warn'"
              :title="`较去年同期 ${formatRate(steamItem.summary?.latest_peer_rate)} 变化`"
            >
              {{ steamItem.summary.latest_rate_diff_pp <= 0 ? '▼' : '▲' }}
              {{ Math.abs(steamItem.summary.latest_rate_diff_pp).toFixed(2) }}pp
            </span>
          </div>
          <div class="nl-lane-header__right">
            <span
              v-if="steamItem.summary?.period_rate !== null && steamItem.summary?.period_rate !== undefined"
              class="nl-avg-pill nl-avg-pill--steam"
              :title="buildPeriodAvgTitle(steamItem)"
            >
              {{ days }}日均 {{ formatRate(steamItem.summary.period_rate) }}
            </span>
            <span
              v-if="steamItem.summary?.period_rate_diff_pp !== null && steamItem.summary?.period_rate_diff_pp !== undefined"
              class="nl-diff-badge"
              :class="steamItem.summary.period_rate_diff_pp <= 0 ? 'is-good' : 'is-warn'"
              :title="`近${days}日加权均值较去年同期 ${formatRate(steamItem.summary?.period_peer_rate)} 变化`"
            >
              {{ steamItem.summary.period_rate_diff_pp <= 0 ? '▼' : '▲' }}
              {{ Math.abs(steamItem.summary.period_rate_diff_pp).toFixed(2) }}pp
            </span>
            <span class="nl-latest-loss">
              当日 {{ formatAmount(steamItem.summary?.latest_loss, steamItem.loss_unit) }}
            </span>
          </div>
        </div>
        <div ref="steamChartRef" class="nl-chart nl-chart--steam"></div>
      </section>

      <div class="nl-lane-divider"></div>

      <!-- 泳道 2：高温水网网损 -->
      <section class="nl-lane" v-if="highTempItem">
        <div class="nl-lane-header">
          <div class="nl-lane-header__left">
            <span class="nl-dot nl-dot--hightemp"></span>
            <span class="nl-lane-name">{{ highTempItem.short_title || '高温水网' }}</span>
            <strong class="nl-latest-rate nl-latest-rate--hightemp">
              {{ formatRate(highTempItem.summary?.latest_rate) }}
            </strong>
            <span
              v-if="highTempItem.summary?.latest_rate_diff_pp !== null && highTempItem.summary?.latest_rate_diff_pp !== undefined"
              class="nl-diff-badge"
              :class="highTempItem.summary.latest_rate_diff_pp <= 0 ? 'is-good' : 'is-warn'"
              :title="`较去年同期 ${formatRate(highTempItem.summary?.latest_peer_rate)} 变化`"
            >
              {{ highTempItem.summary.latest_rate_diff_pp <= 0 ? '▼' : '▲' }}
              {{ Math.abs(highTempItem.summary.latest_rate_diff_pp).toFixed(2) }}pp
            </span>
          </div>
          <div class="nl-lane-header__right">
            <span
              v-if="highTempItem.summary?.period_rate !== null && highTempItem.summary?.period_rate !== undefined"
              class="nl-avg-pill nl-avg-pill--hightemp"
              :title="buildPeriodAvgTitle(highTempItem)"
            >
              {{ days }}日均 {{ formatRate(highTempItem.summary.period_rate) }}
            </span>
            <span
              v-if="highTempItem.summary?.period_rate_diff_pp !== null && highTempItem.summary?.period_rate_diff_pp !== undefined"
              class="nl-diff-badge"
              :class="highTempItem.summary.period_rate_diff_pp <= 0 ? 'is-good' : 'is-warn'"
              :title="`近${days}日加权均值较去年同期 ${formatRate(highTempItem.summary?.period_peer_rate)} 变化`"
            >
              {{ highTempItem.summary.period_rate_diff_pp <= 0 ? '▼' : '▲' }}
              {{ Math.abs(highTempItem.summary.period_rate_diff_pp).toFixed(2) }}pp
            </span>
            <span class="nl-latest-loss">
              当日 {{ formatAmount(highTempItem.summary?.latest_loss, highTempItem.loss_unit) }}
            </span>
          </div>
        </div>
        <div ref="highTempChartRef" class="nl-chart nl-chart--hightemp"></div>
      </section>
    </div>
  </div>
</template>

<script setup>
import { computed, nextTick, onBeforeUnmount, onMounted, ref, watch } from 'vue'
import * as echarts from 'echarts'
import { getDashboardNetworkLoss7d } from '../services/api'

const props = defineProps({
  projectKey: {
    type: String,
    default: 'daily_report_25_26',
  },
  bizDate: {
    type: String,
    default: '',
  },
  days: {
    type: Number,
    default: 7,
  },
})

const cardRootRef = ref(null)
const steamChartRef = ref(null)
const highTempChartRef = ref(null)

const loading = ref(false)
const errorMsg = ref('')
const payload = ref(null)

let steamChart = null
let highTempChart = null
let resizeObserver = null
let abortController = null
let resizeRafId = 0

const items = computed(() => (Array.isArray(payload.value?.items) ? payload.value.items : []))
const steamItem = computed(() => items.value.find((it) => it.key === 'steam') || null)
const highTempItem = computed(() => items.value.find((it) => it.key === 'high_temp') || null)
const hasData = computed(() => Boolean(steamItem.value || highTempItem.value))
const dateRangeLabel = computed(() => payload.value?.date_range_label || '')

const THEME_CONFIG = {
  steam: {
    lineColor: '#2563eb',
    barColor: '#bfdbfe',
    barBorder: '#93c5fd',
    avgColor: '#1d4ed8',
    avgBg: 'rgba(37, 99, 235, 0.1)',
  },
  high_temp: {
    lineColor: '#ea580c',
    barColor: '#fed7aa',
    barBorder: '#fdba74',
    avgColor: '#c2410c',
    avgBg: 'rgba(234, 88, 12, 0.1)',
  },
}

function formatRate(val) {
  if (val === null || val === undefined || Number.isNaN(Number(val))) return '—'
  return `${Number(val).toFixed(2)}%`
}

function formatAmount(val, unit = '') {
  if (val === null || val === undefined || Number.isNaN(Number(val))) return '—'
  const num = Number(val)
  const formatted = num.toLocaleString('zh-CN', {
    minimumFractionDigits: 0,
    maximumFractionDigits: Math.abs(num) >= 100 ? 0 : 1,
  })
  return unit ? `${formatted}${unit}` : formatted
}

function buildPeriodAvgTitle(item) {
  const s = item?.summary || {}
  const parts = [`${props.days}日加权平均网损率（分子累计 ÷ 分母累计）: ${formatRate(s.period_rate)}`]
  if (s.period_peer_rate !== null && s.period_peer_rate !== undefined) {
    parts.push(`去年同期: ${formatRate(s.period_peer_rate)}`)
  }
  if (s.period_rate_diff_pp !== null && s.period_rate_diff_pp !== undefined) {
    const sign = s.period_rate_diff_pp > 0 ? '+' : ''
    parts.push(`同比: ${sign}${s.period_rate_diff_pp.toFixed(2)}pp`)
  }
  if (s.period_daily_avg_loss !== null && s.period_daily_avg_loss !== undefined) {
    parts.push(`日均网损量: ${formatAmount(s.period_daily_avg_loss, item.loss_unit)}`)
  }
  return parts.join(' | ')
}

function computeRateAxisBounds(daily, periodRate) {
  const values = []
  for (const pt of daily) {
    if (pt.rate !== null && pt.rate !== undefined) values.push(Number(pt.rate))
    if (pt.peer_rate !== null && pt.peer_rate !== undefined) values.push(Number(pt.peer_rate))
  }
  if (periodRate !== null && periodRate !== undefined) values.push(Number(periodRate))
  if (!values.length) return { min: 0, max: 30 }
  const minVal = Math.min(...values)
  const maxVal = Math.max(...values)
  const span = Math.max(maxVal - minVal, 4)
  const pad = Math.max(span * 0.25, 1.5)
  const rawMin = Math.max(0, minVal - pad)
  const rawMax = maxVal + pad
  return {
    min: Math.floor(rawMin),
    max: Math.ceil(rawMax),
  }
}

function buildLaneOption(item, showXAxisLabels) {
  const daily = Array.isArray(item?.daily) ? item.daily : []
  const summary = item?.summary || {}
  const theme = THEME_CONFIG[item.key] || THEME_CONFIG.steam
  const labels = daily.map((d) => d.label)
  const lossData = daily.map((d) => d.loss)
  const rateData = daily.map((d) => d.rate)
  const peerRateData = daily.map((d) => d.peer_rate)
  const rateBounds = computeRateAxisBounds(daily, summary.period_rate)
  const avgVal = summary.period_rate

  const markLine =
    avgVal !== null && avgVal !== undefined
      ? {
          symbol: ['none', 'none'],
          silent: true,
          animation: false,
          lineStyle: {
            color: theme.avgColor,
            type: [4, 3],
            width: 1.5,
            opacity: 0.9,
          },
          label: {
            show: true,
            position: 'insideEndTop',
            formatter: `均 ${Number(avgVal).toFixed(1)}%`,
            color: theme.avgColor,
            fontSize: 10,
            fontWeight: 600,
            backgroundColor: theme.avgBg,
            padding: [1, 4],
            borderRadius: 3,
            distance: [2, 2],
          },
          data: [{ yAxis: avgVal }],
        }
      : undefined

  return {
    animationDuration: 300,
    grid: {
      top: 22,
      left: 44,
      right: 42,
      bottom: showXAxisLabels ? 24 : 8,
      containLabel: false,
    },
    tooltip: {
      trigger: 'axis',
      confine: true,
      axisPointer: {
        type: 'shadow',
        shadowStyle: { color: 'rgba(148, 163, 184, 0.14)' },
      },
      backgroundColor: 'rgba(15, 23, 42, 0.92)',
      borderColor: 'rgba(148, 163, 184, 0.25)',
      textStyle: { color: '#f8fafc', fontSize: 12 },
      formatter(params) {
        const idx = params?.[0]?.dataIndex
        const pt = idx != null ? daily[idx] : null
        if (!pt) return ''
        const diff =
          pt.rate !== null && pt.peer_rate !== null
            ? pt.rate - pt.peer_rate
            : null
        const diffText =
          diff !== null
            ? ` <span style="color:${diff <= 0 ? '#4ade80' : '#f87171'}">(${diff > 0 ? '+' : ''}${diff.toFixed(2)}pp)</span>`
            : ''
        const periodDiff =
          summary.period_rate_diff_pp !== null && summary.period_rate_diff_pp !== undefined
            ? Number(summary.period_rate_diff_pp)
            : null
        const periodDiffText =
          periodDiff !== null
            ? ` <span style="color:${periodDiff <= 0 ? '#4ade80' : '#f87171'}">(${periodDiff > 0 ? '+' : ''}${periodDiff.toFixed(2)}pp)</span>`
            : ''
        const lines = [
          `<div style="font-weight:600;margin-bottom:4px;">${pt.date} · ${item.title}</div>`,
          `<div>本期网损率：<strong>${formatRate(pt.rate)}</strong>${diffText}</div>`,
          `<div>同期网损率：${formatRate(pt.peer_rate)}${pt.peer_date ? ` (${pt.peer_date})` : ''}</div>`,
          `<div>当日网损量：${formatAmount(pt.loss, item.loss_unit)}</div>`,
          `<div>当日${item.supply_label}：${formatAmount(pt.supply, item.loss_unit)}</div>`,
          `<div style="margin-top:4px;padding-top:4px;border-top:1px solid rgba(255,255,255,0.16);color:#cbd5e1;">` +
            `${props.days}日加权均值：<strong>${formatRate(summary.period_rate)}</strong>${periodDiffText}` +
            ` · 日均 ${formatAmount(summary.period_daily_avg_loss, item.loss_unit)}</div>`,
        ]
        return lines.join('')
      },
    },
    xAxis: {
      type: 'category',
      data: labels,
      axisLine: { lineStyle: { color: '#e2e8f0' } },
      axisTick: { show: showXAxisLabels, alignWithLabel: true, lineStyle: { color: '#cbd5e1' } },
      axisLabel: {
        show: showXAxisLabels,
        interval: 0,
        color: '#475569',
        fontSize: 11,
        margin: 7,
      },
    },
    yAxis: [
      {
        type: 'value',
        name: item.loss_unit,
        nameTextStyle: { color: '#94a3b8', fontSize: 10, padding: [0, 0, 0, -10] },
        splitNumber: 3,
        axisLine: { show: false },
        axisTick: { show: false },
        axisLabel: {
          color: '#94a3b8',
          fontSize: 10,
          formatter(val) {
            if (Math.abs(val) >= 1000) return `${(val / 1000).toFixed(val % 1000 === 0 ? 0 : 1)}k`
            return String(Math.round(val))
          },
        },
        splitLine: { lineStyle: { color: '#f1f5f9', type: 'solid' } },
      },
      {
        type: 'value',
        name: '%',
        nameTextStyle: { color: '#94a3b8', fontSize: 10, padding: [0, -10, 0, 0] },
        min: rateBounds.min,
        max: rateBounds.max,
        splitNumber: 3,
        axisLine: { show: false },
        axisTick: { show: false },
        axisLabel: {
          color: '#64748b',
          fontSize: 10,
          formatter: (val) => `${Number(val).toFixed(0)}%`,
        },
        splitLine: { show: false },
      },
    ],
    series: [
      {
        name: '日网损量',
        type: 'bar',
        yAxisIndex: 0,
        data: lossData,
        barMaxWidth: 18,
        itemStyle: {
          color: theme.barColor,
          borderColor: theme.barBorder,
          borderWidth: 0.6,
          borderRadius: [3, 3, 0, 0],
        },
        emphasis: {
          itemStyle: { opacity: 0.9 },
        },
      },
      {
        name: '同期网损率',
        type: 'line',
        yAxisIndex: 1,
        data: peerRateData,
        smooth: 0.2,
        symbol: 'circle',
        symbolSize: 4,
        showSymbol: false,
        lineStyle: {
          color: '#94a3b8',
          width: 1.4,
          type: 'dashed',
        },
        itemStyle: { color: '#94a3b8' },
        connectNulls: true,
        z: 3,
      },
      {
        name: '本期网损率',
        type: 'line',
        yAxisIndex: 1,
        data: rateData,
        smooth: 0.15,
        symbol: 'circle',
        symbolSize: 6,
        lineStyle: {
          color: theme.lineColor,
          width: 2.2,
        },
        itemStyle: {
          color: theme.lineColor,
          borderColor: '#ffffff',
          borderWidth: 1.2,
        },
        label: {
          show: true,
          position: 'top',
          distance: 4,
          color: theme.lineColor,
          fontSize: 9.5,
          fontWeight: 600,
          formatter(p) {
            if (p.value === null || p.value === undefined) return ''
            return `${Number(p.value).toFixed(1)}%`
          },
        },
        markLine,
        connectNulls: true,
        z: 4,
      },
    ],
  }
}

function renderAllCharts() {
  if (!hasData.value) return
  if (steamChartRef.value && steamItem.value) {
    if (!steamChart) {
      steamChart = echarts.init(steamChartRef.value)
    }
    steamChart.setOption(buildLaneOption(steamItem.value, false), true)
    steamChart.resize()
  }
  if (highTempChartRef.value && highTempItem.value) {
    if (!highTempChart) {
      highTempChart = echarts.init(highTempChartRef.value)
    }
    highTempChart.setOption(buildLaneOption(highTempItem.value, true), true)
    highTempChart.resize()
  }
}

async function loadData() {
  if (abortController) {
    abortController.abort()
  }
  abortController = new AbortController()
  loading.value = true
  errorMsg.value = ''
  try {
    const res = await getDashboardNetworkLoss7d(props.projectKey, {
      showDate: props.bizDate,
      days: props.days,
      signal: abortController.signal,
    })
    payload.value = res
    await nextTick()
    renderAllCharts()
  } catch (err) {
    if (err?.name === 'AbortError') return
    console.error('加载主城区近7日热网损耗失败:', err)
    errorMsg.value = '网损数据加载失败'
  } finally {
    loading.value = false
  }
}

function scheduleResize() {
  if (resizeRafId) cancelAnimationFrame(resizeRafId)
  resizeRafId = requestAnimationFrame(() => {
    resizeRafId = 0
    if (steamChart) steamChart.resize()
    if (highTempChart) highTempChart.resize()
  })
}

watch(
  () => [props.projectKey, props.bizDate, props.days],
  () => {
    loadData()
  },
)

onMounted(() => {
  loadData()
  if (typeof ResizeObserver !== 'undefined' && cardRootRef.value) {
    resizeObserver = new ResizeObserver(() => {
      scheduleResize()
    })
    resizeObserver.observe(cardRootRef.value)
  }
  window.addEventListener('resize', scheduleResize)
})

onBeforeUnmount(() => {
  if (abortController) abortController.abort()
  if (resizeRafId) cancelAnimationFrame(resizeRafId)
  if (resizeObserver) {
    resizeObserver.disconnect()
    resizeObserver = null
  }
  window.removeEventListener('resize', scheduleResize)
  if (steamChart) {
    steamChart.dispose()
    steamChart = null
  }
  if (highTempChart) {
    highTempChart.dispose()
    highTempChart = null
  }
})

defineExpose({
  renderAllCharts,
  reload: loadData,
})
</script>

<style scoped>
.network-loss-card {
  flex: 1 1 auto;
  width: 100%;
  min-width: 0;
  box-sizing: border-box;
  display: flex;
  flex-direction: column;
  gap: 10px;
  padding: 18px 20px;
  border-radius: 16px;
  background: #ffffff;
  border: 1px solid rgba(226, 232, 240, 0.9);
  box-shadow: 0 4px 16px rgba(15, 23, 42, 0.04);
}

.network-loss-header {
  display: flex;
  flex-direction: column;
  gap: 6px;
}

.network-loss-header__top {
  display: flex;
  align-items: baseline;
  justify-content: space-between;
  gap: 8px;
}

.network-loss-title {
  margin: 0;
  font-size: 16px;
  font-weight: 700;
  color: #0f172a;
  line-height: 1.3;
}

.network-loss-range {
  font-size: 12px;
  font-weight: 500;
  color: #64748b;
  white-space: nowrap;
}

.network-loss-legend {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 10px;
  font-size: 11px;
  color: #64748b;
}

.nl-legend-item {
  display: inline-flex;
  align-items: center;
  gap: 4px;
  white-space: nowrap;
}

.nl-legend-bar {
  width: 9px;
  height: 9px;
  border-radius: 2px;
  background: #bfdbfe;
  border: 1px solid #93c5fd;
}

.nl-legend-line {
  display: inline-block;
  width: 14px;
  height: 0;
}

.nl-legend-line--curr {
  border-top: 2px solid #2563eb;
}

.nl-legend-line--avg {
  border-top: 1.8px dashed #1d4ed8;
}

.nl-legend-line--peer {
  border-top: 1.5px dashed #94a3b8;
}

.nl-lanes {
  flex: 1 1 auto;
  display: flex;
  flex-direction: column;
  justify-content: space-between;
  gap: 8px;
  min-height: 0;
}

.nl-lane {
  flex: 1 1 0;
  display: flex;
  flex-direction: column;
  gap: 4px;
  min-height: 0;
}

.nl-lane-divider {
  height: 1px;
  background: #f1f5f9;
  margin: 0 -4px;
}

.nl-lane-header {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 6px;
  flex-wrap: wrap;
}

.nl-lane-header__left {
  display: inline-flex;
  align-items: center;
  gap: 6px;
  min-width: 0;
}

.nl-lane-header__right {
  display: inline-flex;
  align-items: center;
  justify-content: flex-end;
  flex-wrap: wrap;
  gap: 5px;
  margin-left: auto;
}

.nl-dot {
  width: 8px;
  height: 8px;
  border-radius: 50%;
  flex-shrink: 0;
}

.nl-dot--steam {
  background: #2563eb;
}

.nl-dot--hightemp {
  background: #ea580c;
}

.nl-lane-name {
  font-size: 13px;
  font-weight: 600;
  color: #1e293b;
}

.nl-latest-rate {
  font-size: 15px;
  font-weight: 700;
  line-height: 1;
}

.nl-latest-rate--steam {
  color: #1d4ed8;
}

.nl-latest-rate--hightemp {
  color: #c2410c;
}

.nl-diff-badge {
  font-size: 10.5px;
  font-weight: 600;
  padding: 1px 5px;
  border-radius: 999px;
  line-height: 1.3;
  white-space: nowrap;
}

.nl-diff-badge.is-good {
  background: #dcfce7;
  color: #15803d;
}

.nl-diff-badge.is-warn {
  background: #fee2e2;
  color: #b91c1c;
}

.nl-avg-pill {
  font-size: 11px;
  font-weight: 600;
  padding: 1px 6px;
  border-radius: 6px;
  white-space: nowrap;
  cursor: help;
}

.nl-avg-pill--steam {
  background: rgba(37, 99, 235, 0.1);
  color: #1d4ed8;
}

.nl-avg-pill--hightemp {
  background: rgba(234, 88, 12, 0.1);
  color: #c2410c;
}

.nl-latest-loss {
  font-size: 11px;
  color: #64748b;
  white-space: nowrap;
}

.nl-chart {
  width: 100%;
  flex: 1 1 auto;
}

.nl-chart--steam {
  min-height: 142px;
}

.nl-chart--hightemp {
  min-height: 158px;
}

.nl-state-box {
  flex: 1 1 auto;
  min-height: 260px;
  display: flex;
  flex-direction: column;
  align-items: center;
  justify-content: center;
  gap: 8px;
  font-size: 13px;
  color: #64748b;
}

.nl-state-box--error {
  color: #b91c1c;
}

.nl-spinner {
  width: 20px;
  height: 20px;
  border: 2px solid #e2e8f0;
  border-top-color: #2563eb;
  border-radius: 50%;
  animation: nl-spin 0.8s linear infinite;
}

@keyframes nl-spin {
  to {
    transform: rotate(360deg);
  }
}

.nl-retry-btn {
  border: 1px solid #cbd5e1;
  background: #ffffff;
  color: #334155;
  font-size: 12px;
  padding: 4px 12px;
  border-radius: 6px;
  cursor: pointer;
}

.nl-retry-btn:hover {
  border-color: #2563eb;
  color: #2563eb;
}

@media (max-width: 640px) {
  .network-loss-card {
    padding: 14px 14px;
  }
}
</style>
