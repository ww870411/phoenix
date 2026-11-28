/**
 * 主城区供热联合评价：走势图多区间拖选分组与四象限聚合计算工具。
 * 聚合口径与后端 services/joint_evaluation.py 中 aggregate_eval_rows() 严格一致：
 * “先累计区间总量，再求偏差率与投诉强度指数”。
 */

export const GROUP_COLOR_PALETTE = [
  '#7c3aed', // 亮紫
  '#0284c7', // 天蓝
  '#db2777', // 玫红
  '#059669', // 翠绿
  '#d97706', // 琥珀
  '#4f46e5', // 靛蓝
  '#0891b2', // 青绿
  '#e11d48', // 绯红
]

const DEFAULT_QUADRANTS = [
  { code: 'I', name: 'Ⅰ 高耗热·高投诉', short_name: 'Ⅰ 高耗高诉', diagnosis: '投入与效果背离', color: '#ef4444' },
  { code: 'II', name: 'Ⅱ 低耗热·高投诉', short_name: 'Ⅱ 低耗高诉', diagnosis: '供热不足或滞后', color: '#f59e0b' },
  { code: 'III', name: 'Ⅲ 低耗热·低投诉', short_name: 'Ⅲ 低耗低诉', diagnosis: '潜在能效改善区', color: '#10b981' },
  { code: 'IV', name: 'Ⅳ 高耗热·低投诉', short_name: 'Ⅳ 高耗低诉', diagnosis: '服务良好但偏粗放', color: '#3b82f6' },
]

/**
 * 将十六进制颜色转换为指定透明度的 rgba 字符串。
 * @param {string} hex
 * @param {number} alpha
 * @returns {string}
 */
export function hexToRgba(hex, alpha = 1) {
  const cleaned = String(hex || '').trim().replace('#', '')
  if (!/^[0-9a-fA-F]{6}$/.test(cleaned)) {
    return `rgba(124, 58, 237, ${alpha})`
  }
  const r = parseInt(cleaned.slice(0, 2), 16)
  const g = parseInt(cleaned.slice(2, 4), 16)
  const b = parseInt(cleaned.slice(4, 6), 16)
  return `rgba(${r}, ${g}, ${b}, ${alpha})`
}

/**
 * 根据供热偏差率（0% 分界）与投诉强度指数（100 分界）归属四象限。
 * @param {number|null|undefined} heatDeviationPct
 * @param {number|null|undefined} complaintIndex
 * @param {Array<Object>} quadrantDefs
 * @returns {Object|null}
 */
export function classifyQuadrant(heatDeviationPct, complaintIndex, quadrantDefs = DEFAULT_QUADRANTS) {
  if (heatDeviationPct == null || complaintIndex == null) return null
  const dev = Number(heatDeviationPct)
  const idx = Number(complaintIndex)
  if (!Number.isFinite(dev) || !Number.isFinite(idx)) return null
  const highHeat = dev > 0
  const highComplaint = idx > 100
  let code = 'IV'
  if (highHeat && highComplaint) code = 'I'
  else if (!highHeat && highComplaint) code = 'II'
  else if (!highHeat && !highComplaint) code = 'III'
  const list = Array.isArray(quadrantDefs) && quadrantDefs.length ? quadrantDefs : DEFAULT_QUADRANTS
  return list.find(q => q.code === code) || DEFAULT_QUADRANTS.find(q => q.code === code) || null
}

/**
 * 筛选落入指定日期闭区间 [startDate, endDate] 的逐日明细记录。
 * @param {Array<Object>} dailyRows
 * @param {string} startDate
 * @param {string} endDate
 * @returns {Array<Object>}
 */
export function resolveGroupDailyRows(dailyRows, startDate, endDate) {
  if (!Array.isArray(dailyRows) || !startDate || !endDate) return []
  const lo = startDate <= endDate ? startDate : endDate
  const hi = startDate <= endDate ? endDate : startDate
  return dailyRows.filter(row => row?.date && row.date >= lo && row.date <= hi)
}

/**
 * 按“先累计区间总量、再求比值”计算单个拖选分组在四象限及联动指标中的聚合结果。
 * @param {Object} group
 * @param {Array<Object>} dailyRows
 * @param {Array<Object>} quadrantDefs
 * @returns {Object}
 */
export function aggregateGroupMetrics(group, dailyRows, quadrantDefs = DEFAULT_QUADRANTS) {
  const rows = resolveGroupDailyRows(dailyRows, group.startDate, group.endDate)

  const heatPairs = rows.filter(
    r =>
      r.actual_heat_gj != null &&
      r.ref_heat_gj != null &&
      Number.isFinite(Number(r.actual_heat_gj)) &&
      Number.isFinite(Number(r.ref_heat_gj)),
  )
  const complaintPairs = rows.filter(
    r =>
      r.actual_complaints != null &&
      r.ref_complaints != null &&
      Number.isFinite(Number(r.actual_complaints)) &&
      Number.isFinite(Number(r.ref_complaints)),
  )
  const tempVals = rows
    .map(r => (r.avg_temp == null ? Number.NaN : Number(r.avg_temp)))
    .filter(Number.isFinite)

  const actualHeatSum = heatPairs.length
    ? heatPairs.reduce((acc, r) => acc + Number(r.actual_heat_gj), 0)
    : null
  const refHeatSum = heatPairs.length
    ? heatPairs.reduce((acc, r) => acc + Number(r.ref_heat_gj), 0)
    : null
  const heatDeltaSum =
    actualHeatSum != null && refHeatSum != null ? actualHeatSum - refHeatSum : null
  const heatDeviationPct =
    heatDeltaSum != null && refHeatSum != null && refHeatSum > 0
      ? (heatDeltaSum / refHeatSum) * 100
      : null

  const areaDaysSum = heatPairs.reduce((acc, r) => {
    const area = Number(r.area_10k_m2)
    return Number.isFinite(area) && area > 0 ? acc + area : acc
  }, 0)
  const actualUnitHeatAvg =
    actualHeatSum != null && areaDaysSum > 0 ? actualHeatSum / areaDaysSum : null
  const refUnitHeatAvg =
    refHeatSum != null && areaDaysSum > 0 ? refHeatSum / areaDaysSum : null

  const actualComplaintsSum = complaintPairs.length
    ? complaintPairs.reduce((acc, r) => acc + Number(r.actual_complaints), 0)
    : null
  const refComplaintsSum = complaintPairs.length
    ? complaintPairs.reduce((acc, r) => acc + Number(r.ref_complaints), 0)
    : null
  const complaintIndex =
    actualComplaintsSum != null && refComplaintsSum != null && refComplaintsSum > 0
      ? (actualComplaintsSum / refComplaintsSum) * 100
      : null

  const avgTemp = tempVals.length
    ? tempVals.reduce((acc, v) => acc + v, 0) / tempVals.length
    : null
  const quadrant = classifyQuadrant(heatDeviationPct, complaintIndex, quadrantDefs)
  const completeDays = rows.filter(r => Boolean(r.is_complete)).length

  return {
    ...group,
    validDays: rows.length,
    completeDays,
    heatValidDays: heatPairs.length,
    complaintValidDays: complaintPairs.length,
    actualHeatSum,
    refHeatSum,
    heatDeltaSum,
    heatDeviationPct,
    actualUnitHeatAvg,
    refUnitHeatAvg,
    actualComplaintsSum,
    refComplaintsSum,
    complaintIndex,
    avgTemp,
    quadrant,
    hasValidCoord: heatDeviationPct != null && complaintIndex != null,
  }
}

/**
 * 将分组日期范围映射回趋势图当前横轴历史数组（逐日或逐周期）的起止索引。
 * @param {{ startDate: string, endDate: string }} group
 * @param {Array<Object>} items
 * @param {boolean} usePeriods
 * @returns {{ startIdx: number, endIdx: number }|null}
 */
export function resolveTrendGroupIndexBounds(group, items, usePeriods) {
  if (!group || !Array.isArray(items) || !items.length) return null
  let startIdx = -1
  let endIdx = -1
  items.forEach((item, idx) => {
    const itemStart = usePeriods ? item.start_date : item.date
    const itemEnd = usePeriods ? item.end_date : item.date
    if (!itemStart || !itemEnd) return
    if (itemEnd >= group.startDate && itemStart <= group.endDate) {
      if (startIdx === -1) startIdx = idx
      endIdx = idx
    }
  })
  if (startIdx === -1 || endIdx === -1) return null
  return { startIdx, endIdx }
}

/**
 * 按画布像素半径缩进连线起终点，构造箭头不被目标点位遮挡的 ECharts lines 边对象。
 * @param {Object} params
 * @returns {Object}
 */
export function buildShrunkArrowEdge({
  fromX,
  fromY,
  toX,
  toY,
  fromSize = 12,
  toSize = 12,
  toPx,
  toData,
  color,
  width = 2.2,
  opacity = 0.85,
  curveness = 0.09,
}) {
  const p0 = toPx(fromX, fromY)
  const p1 = toPx(toX, toY)
  const dx = p1[0] - p0[0]
  const dy = p1[1] - p0[1]
  const dist = Math.hypot(dx, dy)
  const rStart = fromSize / 2 + 2
  const rEnd = toSize / 2 + 3

  let startCoord = [fromX, fromY]
  let endCoord = [toX, toY]
  if (dist > rStart + rEnd + 6) {
    const ux = dx / dist
    const uy = dy / dist
    startCoord = toData(p0[0] + ux * rStart, p0[1] + uy * rStart)
    endCoord = toData(p1[0] - ux * rEnd, p1[1] - uy * rEnd)
  } else if (dist > rEnd + 3) {
    const ux = dx / dist
    const uy = dy / dist
    const shrinkEnd = Math.min(rEnd, dist * 0.45)
    endCoord = toData(p1[0] - ux * shrinkEnd, p1[1] - uy * shrinkEnd)
  }

  return {
    coords: [startCoord, endCoord],
    lineStyle: {
      color,
      width,
      opacity,
      curveness,
    },
  }
}
