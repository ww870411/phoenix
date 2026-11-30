// 前端目录运行：node src/projects/daily_report_25_26/tests/jointEvaluationCharts.test.mjs
import assert from 'node:assert/strict'
import { readFile } from 'node:fs/promises'
import { parse, compileScript, compileTemplate, compileStyle } from '@vue/compiler-sfc'
import {
  buildQuadrantChartOption,
  buildTrajectoryPoints,
  buildTrendChartOption,
} from '../utils/jointEvaluationCharts.js'

const sampleRows = [
  {
    date: '2026-11-24',
    month: 11,
    avg_temp: 0.56,
    hdd20_today: 19.44,
    actual_unit_heat: 17.6,
    ref_unit_heat: 16.5,
    actual_heat_gj: 40876,
    ref_heat_gj: 38331,
    heat_deviation_pct: 6.64,
    actual_complaints: 95,
    ref_complaints: 83.8,
    complaint_index: 113.3,
    quadrant: { code: 'I', name: 'Ⅰ 高耗热·高投诉', color: '#ef4444' },
  },
  {
    date: '2026-11-25',
    month: 11,
    avg_temp: 7.82,
    hdd20_today: 12.18,
    actual_unit_heat: 14.1,
    ref_unit_heat: 15.2,
    actual_heat_gj: 32755,
    ref_heat_gj: 35311,
    heat_deviation_pct: -7.24,
    actual_complaints: 62,
    ref_complaints: 83.8,
    complaint_index: 74.0,
    quadrant: { code: 'III', name: 'Ⅲ 低耗热·低投诉', color: '#10b981' },
  },
]

const pts = buildTrajectoryPoints({ mode: 'single', periodDays: 1, dailyRows: sampleRows })
assert.equal(pts.length, 2)
assert.equal(pts[0].key, '2026-11-24')
assert.equal(pts[1].shortLabel, '11-25')

const quadRes = buildQuadrantChartOption({
  pts,
  summary: { empirical_band: { label: '1日', p5: -20.8, p95: 21.89 } },
  trajectorySummary: {
    heat_deviation_pct: 0.0,
    complaint_index: 93.6,
    actual_heat_gj: 73631,
    ref_heat_gj: 73642,
    actual_complaints: 157,
    ref_complaints: 167.6,
    quadrant: { code: 'III', name: 'Ⅲ 低耗热·低投诉' },
  },
  dailyRows: sampleRows,
  highlightedRowKey: '2026-11-24',
})
assert.equal(quadRes.indexByRowKey.get('2026-11-24'), 0)
assert.equal(quadRes.indexByRowKey.get('2026-11-25'), 1)
assert.ok(quadRes.option.series.some(s => s.name === '当前锁定点'))
assert.ok(quadRes.option.series.some(s => s.name === '区间汇总'))

const trendRes = buildTrendChartOption({
  mode: 'single',
  periodDays: 1,
  dailyRows: sampleRows,
  forecastData: {
    base_date: '2026-11-25',
    days: [
      {
        date: '2026-11-26',
        month: 11,
        offset_days: 1,
        avg_temp: 10.78,
        hdd20_today: 9.22,
        hdd20_prev3: 13.61,
        ref_heat_gj: 30000,
        ref_unit_heat: 12.9,
        ref_complaints: 83.8,
      },
    ],
  },
  highlightedRowKey: '2026-11-25',
})
assert.deepEqual(trendRes.rowKeys, ['2026-11-24', '2026-11-25'])
assert.equal(trendRes.layoutMeta.histCount, 2)
assert.equal(trendRes.layoutMeta.xLabelsCount, 3)

// 验证 JointEvaluationDashboardCard.vue 模板与脚本编译无错误，且不含多余设置控件
const cardFile = new URL('../components/JointEvaluationDashboardCard.vue', import.meta.url)
const cardSource = await readFile(cardFile, 'utf8')
const { descriptor, errors } = parse(cardSource)
assert.equal(errors.length, 0)
const script = compileScript(descriptor, { id: 'joint-eval-dashboard-test' })
const template = compileTemplate({
  source: descriptor.template.content,
  filename: cardFile.pathname,
  id: 'joint-eval-dashboard-test',
  compilerOptions: { bindingMetadata: script.bindings },
})
assert.deepEqual(template.errors, [])
assert.ok(!descriptor.template.content.includes('fullscreen-trigger-btn'))
assert.ok(!descriptor.template.content.includes('trend-drag-btn'))

// 验证导出锁屏样式未被 scoped :global 剥离，且动画关闭参数生效
const compiledStyles = descriptor.styles
  .map(s => compileStyle({ source: s.content, filename: cardFile.pathname, id: 'data-v-joint-eval-test', scoped: Boolean(s.scoped) }).code)
  .join('\n')
assert.ok(compiledStyles.includes('.dashboard-page--export-standard .joint-eval-charts-grid'))
assert.ok(compiledStyles.includes('.dashboard-page--export-standard .quadrant-canvas'))
assert.ok(compiledStyles.includes('.dashboard-page--export-standard .trend-canvas'))

const noAnimQuad = buildQuadrantChartOption({ pts, animation: false })
assert.equal(noAnimQuad.option.animation, false)
assert.equal(noAnimQuad.option.animationDuration, 0)
const noAnimTrend = buildTrendChartOption({ dailyRows: sampleRows, animation: false })
assert.equal(noAnimTrend.option.animation, false)
assert.equal(noAnimTrend.option.animationDuration, 0)

console.log('jointEvaluationCharts tests passed')
