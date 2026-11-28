import assert from 'node:assert/strict'
import test from 'node:test'

import {
  GROUP_COLOR_PALETTE,
  aggregateGroupMetrics,
  buildShrunkArrowEdge,
  classifyQuadrant,
  hexToRgba,
  resolveTrendGroupIndexBounds,
} from '../utils/jointEvaluationGrouping.js'

const sampleDailyRows = [
  {
    date: '2026-11-10',
    area_10k_m2: 1000,
    avg_temp: 2.0,
    actual_heat_gj: 11000,
    ref_heat_gj: 10000,
    actual_complaints: 12,
    ref_complaints: 10,
    is_complete: true,
  },
  {
    date: '2026-11-11',
    area_10k_m2: 1000,
    avg_temp: -2.0,
    actual_heat_gj: 9000,
    ref_heat_gj: 10000,
    actual_complaints: 8,
    ref_complaints: 10,
    is_complete: true,
  },
  {
    date: '2026-11-12',
    area_10k_m2: 1000,
    avg_temp: -4.0,
    actual_heat_gj: 12000,
    ref_heat_gj: 10000,
    actual_complaints: 15,
    ref_complaints: 10,
    is_complete: true,
  },
  {
    date: '2026-11-13',
    area_10k_m2: 1000,
    avg_temp: -1.0,
    actual_heat_gj: null,
    ref_heat_gj: 10000,
    actual_complaints: 5,
    ref_complaints: 10,
    is_complete: false,
  },
]

test('aggregateGroupMetrics 严格按先累计总量再求比值聚合且支持重叠区间', () => {
  const g1 = aggregateGroupMetrics(
    { id: 'g1', name: '组1', startDate: '2026-11-10', endDate: '2026-11-12', color: GROUP_COLOR_PALETTE[0] },
    sampleDailyRows,
  )
  // 实际耗热 = 32000, 参考 = 30000 -> 偏差率 = +6.6667%
  // 实际投诉 = 35, 参考 = 30 -> 指数 = 116.6667
  assert.equal(g1.validDays, 3)
  assert.equal(g1.completeDays, 3)
  assert.equal(g1.hasValidCoord, true)
  assert.ok(Math.abs(g1.heatDeviationPct - 6.666667) < 1e-4)
  assert.ok(Math.abs(g1.complaintIndex - 116.666667) < 1e-4)
  assert.equal(g1.quadrant?.code, 'I')
  assert.ok(Math.abs(g1.avgTemp - (-4 / 3)) < 1e-6)

  // 重叠分组：11-11 ~ 11-13（含11-13缺失耗热量但有投诉量）
  const g2 = aggregateGroupMetrics(
    { id: 'g2', name: '组2', startDate: '2026-11-11', endDate: '2026-11-13', color: GROUP_COLOR_PALETTE[1] },
    sampleDailyRows,
  )
  // 耗热有效仅 11-11 & 11-12：实际 21000 / 参考 20000 -> +5%
  // 投诉有效 11-11~11-13：实际 28 / 参考 30 -> 93.3333
  assert.equal(g2.validDays, 3)
  assert.equal(g2.heatValidDays, 2)
  assert.equal(g2.complaintValidDays, 3)
  assert.ok(Math.abs(g2.heatDeviationPct - 5.0) < 1e-6)
  assert.ok(Math.abs(g2.complaintIndex - 93.333333) < 1e-4)
  assert.equal(g2.quadrant?.code, 'IV')
})

test('classifyQuadrant 与 hexToRgba 边界判定准确', () => {
  assert.equal(classifyQuadrant(0, 100)?.code, 'III')
  assert.equal(classifyQuadrant(0.1, 100)?.code, 'IV')
  assert.equal(classifyQuadrant(-0.1, 100.1)?.code, 'II')
  assert.equal(classifyQuadrant(1.2, 105)?.code, 'I')
  assert.equal(classifyQuadrant(null, 100), null)
  assert.equal(hexToRgba('#7c3aed', 0.2), 'rgba(124, 58, 237, 0.2)')
})

test('resolveTrendGroupIndexBounds 准确映射逐日与逐周期索引范围', () => {
  const dailyBounds = resolveTrendGroupIndexBounds(
    { startDate: '2026-11-11', endDate: '2026-11-12' },
    sampleDailyRows,
    false,
  )
  assert.deepEqual(dailyBounds, { startIdx: 1, endIdx: 2 })

  const periods = [
    { start_date: '2026-11-05', end_date: '2026-11-11' },
    { start_date: '2026-11-12', end_date: '2026-11-18' },
  ]
  const periodBounds = resolveTrendGroupIndexBounds(
    { startDate: '2026-11-10', endDate: '2026-11-15' },
    periods,
    true,
  )
  assert.deepEqual(periodBounds, { startIdx: 0, endIdx: 1 })
})

test('buildShrunkArrowEdge 在足够距离下缩进起终点避让圆点', () => {
  const edge = buildShrunkArrowEdge({
    fromX: 0,
    fromY: 100,
    toX: 10,
    toY: 100,
    fromSize: 20,
    toSize: 20,
    toPx: (x, y) => [x * 10, y],
    toData: (px, py) => [px / 10, py],
    color: '#7c3aed',
  })
  assert.ok(edge.coords[0][0] > 0)
  assert.ok(edge.coords[1][0] < 10)
  assert.equal(edge.lineStyle.color, '#7c3aed')
})
