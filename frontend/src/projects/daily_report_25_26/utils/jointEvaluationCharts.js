/**
 * 主城区供热联合评价模型：双图（四象限演进轨迹图 + 耗热量/单耗与投诉联动走势图）共享配置构建器。
 * 供 JointEvaluationView.vue 与数据看板组件共同复用，保证视觉样式与口径完全一致。
 */
import * as echarts from 'echarts'
import { buildShrunkArrowEdge, hexToRgba } from './jointEvaluationGrouping.js'

// 时间渐变色盘（晴空蓝(最早) -> 亮靛蓝 -> 亮洋红 -> 珊瑚红(最新)）
export const TIME_COLOR_STOPS = [
  [14, 165, 233],
  [99, 102, 241],
  [217, 70, 239],
  [239, 68, 68],
]

// 气温高低色盘（深紫(最低温) -> 靛蓝 -> 青绿 -> 琥珀橙 -> 正红(最高温)）
export const TEMP_COLOR_STOPS = [
  [126, 34, 206],
  [37, 99, 235],
  [20, 184, 166],
  [245, 158, 11],
  [220, 38, 38],
]

/**
 * 在多段 RGB 色标间线性插值并输出 rgb() 字符串。
 */
export function interpolateGradient(stops, ratio) {
  const clamped = Math.max(0, Math.min(1, ratio))
  const scaled = clamped * (stops.length - 1)
  const idx = Math.min(stops.length - 2, Math.floor(scaled))
  const local = scaled - idx
  const c1 = stops[idx]
  const c2 = stops[idx + 1]
  const r = Math.round(c1[0] + (c2[0] - c1[0]) * local)
  const g = Math.round(c1[1] + (c2[1] - c1[1]) * local)
  const b = Math.round(c1[2] + (c2[2] - c1[2]) * local)
  return `rgb(${r}, ${g}, ${b})`
}

export function interpolateColor(ratio) {
  return interpolateGradient(TIME_COLOR_STOPS, ratio)
}

export function interpolateTempColor(ratio) {
  return interpolateGradient(TEMP_COLOR_STOPS, ratio)
}

export function formatEvalNum(val, digits = 2) {
  if (val === null || val === undefined || !Number.isFinite(Number(val))) return '—'
  return Number(val).toLocaleString('zh-CN', {
    minimumFractionDigits: digits,
    maximumFractionDigits: digits,
  })
}

export function formatSignedPercent(val) {
  if (val === null || val === undefined || !Number.isFinite(Number(val))) return '—'
  const num = Number(val)
  const prefix = num > 0 ? '+' : ''
  return `${prefix}${num.toFixed(2)}%`
}

/**
 * 根据接口返回的周期或逐日数组构建四象限轨迹点列表。
 */
export function buildTrajectoryPoints({ mode = 'single', periodDays = 1, dailyRows = [], periods = [] }) {
  const usePeriods = mode === 'rolling' && periodDays > 1
  if (usePeriods) {
    return (Array.isArray(periods) ? periods : [])
      .filter(p => p.heat_deviation_pct != null && p.complaint_index != null)
      .map((p, idx) => ({
        key: `period-${idx}-${p.start_date}`,
        shortLabel: `${idx + 1}`,
        name: p.label,
        dateRange: `${p.start_date} ~ ${p.end_date}`,
        x: Number(p.heat_deviation_pct),
        y: Number(p.complaint_index),
        avgTemp: p.avg_temp,
        actualUnitHeat: p.actual_unit_heat_avg,
        refUnitHeat: p.ref_unit_heat_avg,
        actualComplaints: p.actual_complaints,
        refComplaints: p.ref_complaints,
        quadrant: p.quadrant,
        seq: idx + 1,
      }))
  }
  return (Array.isArray(dailyRows) ? dailyRows : [])
    .filter(r => r.heat_deviation_pct != null && r.complaint_index != null)
    .map((r, idx) => ({
      key: r.date,
      shortLabel: r.date.slice(5),
      name: r.date,
      dateRange: r.date,
      x: Number(r.heat_deviation_pct),
      y: Number(r.complaint_index),
      avgTemp: r.avg_temp,
      actualUnitHeat: r.actual_unit_heat,
      refUnitHeat: r.ref_unit_heat,
      actualComplaints: r.actual_complaints,
      refComplaints: r.ref_complaints,
      quadrant: r.quadrant,
      seq: idx + 1,
    }))
}

/**
 * 计算四象限顶部时间顺序渐变图例条元信息。
 */
export function computeTrajectoryTimeMeta({
  pts = [],
  orderedGroups = [],
  onlyShowGroups = false,
  usePeriods = false,
}) {
  if (onlyShowGroups && orderedGroups.length > 0) {
    if (orderedGroups.length <= 1) return null
    return {
      count: orderedGroups.length,
      firstLabel: orderedGroups[0].name,
      lastLabel: orderedGroups[orderedGroups.length - 1].name,
    }
  }
  if (pts.length <= 1) return null
  return {
    count: pts.length,
    firstLabel: usePeriods ? pts[0].name : pts[0].shortLabel,
    lastLabel: usePeriods ? pts[pts.length - 1].name : pts[pts.length - 1].shortLabel,
  }
}

/**
 * 计算四象限顶部气温渐变图例条元信息。
 */
export function computeTrajectoryTempMeta({
  pts = [],
  validGroups = [],
  onlyShowGroups = false,
}) {
  const sourceList = onlyShowGroups && validGroups.length > 0 ? validGroups : pts
  const temps = sourceList
    .map(p => (p.avgTemp == null ? Number.NaN : Number(p.avgTemp)))
    .filter(Number.isFinite)
  if (!temps.length) return null
  const minTemp = Math.min(...temps)
  const maxTemp = Math.max(...temps)
  return {
    minTemp,
    maxTemp,
    hasRange: maxTemp - minTemp >= 1e-6,
  }
}

/**
 * 构建四象限联合评价演进轨迹图 ECharts Option 与点位索引映射。
 */
export function buildQuadrantChartOption({
  pts = [],
  summary = null,
  trajectorySummary = null,
  dailyRows = [],
  periods = [],
  mode = 'single',
  periodDays = 1,
  groupPts = [],
  orderedGroupPts = [],
  colorMode = 'time',
  showEmpiricalBand = true,
  showAggregateStar = true,
  showArrowLines = true,
  onlyShowGroups = false,
  highlightedRowKey = '',
  focusedGroupId = '',
  isFullscreen = false,
  isMobile = false,
  animation = true,
  chartWidth = 620,
  chartHeight = 460,
}) {
  const indexByRowKey = new Map()
  pts.forEach((p, idx) => {
    indexByRowKey.set(p.key, idx)
  })

  const hasGroups = groupPts.length > 0
  const hideDailyTrace = hasGroups && onlyShowGroups
  const dimDailyTrace = hasGroups && !onlyShowGroups

  const hasAggregatePoint = mode === 'single'
    ? dailyRows.length > 1 && Boolean(trajectorySummary)
    : (mode === 'rolling' ? periods.length : dailyRows.length) > 1
  const aggSource = mode === 'single' ? trajectorySummary : summary
  const aggPoint =
    showAggregateStar &&
    hasAggregatePoint &&
    aggSource?.heat_deviation_pct != null &&
    aggSource?.complaint_index != null
      ? {
          name: mode === 'single' ? '轨迹区间累计' : '所选区间累计',
          x: Number(aggSource.heat_deviation_pct),
          y: Number(aggSource.complaint_index),
          quadrant: aggSource.quadrant,
          actualHeat: aggSource.actual_heat_gj,
          refHeat: aggSource.ref_heat_gj,
          actualComp: aggSource.actual_complaints,
          refComp: aggSource.ref_complaints,
        }
      : null

  const allX = (hideDailyTrace ? [] : pts.map(p => p.x))
    .concat(groupPts.map(g => g.heatDeviationPct))
    .concat(aggPoint ? [aggPoint.x] : [])
  const allY = (hideDailyTrace ? [] : pts.map(p => p.y))
    .concat(groupPts.map(g => g.complaintIndex))
    .concat(aggPoint ? [aggPoint.y] : [])
  const band = summary?.empirical_band
  if (showEmpiricalBand && band) {
    allX.push(Number(band.p5), Number(band.p95))
  }

  const minXRaw = allX.length ? Math.min(...allX, -15) : -25
  const maxXRaw = allX.length ? Math.max(...allX, 15) : 25
  const maxAbsX = Math.max(24, Math.ceil(Math.max(Math.abs(minXRaw), Math.abs(maxXRaw)) / 5) * 5 + 3)
  const xMin = -maxAbsX
  const xMax = maxAbsX

  const maxYRaw = allY.length ? Math.max(...allY, 160) : 200
  const yMin = 0
  const yMax = Math.max(200, Math.ceil((maxYRaw + 25) / 20) * 20)

  const totalPts = pts.length
  const labelThreshold = isFullscreen ? 45 : 22
  const isTimeColor = colorMode === 'time'
  const isTempColor = colorMode === 'temp'
  const tempMeta = computeTrajectoryTempMeta({ pts, validGroups: groupPts, onlyShowGroups })
  const tempSpan = tempMeta ? tempMeta.maxTemp - tempMeta.minTemp : 0
  const tempRatios = pts.map((p) => {
    const val = p.avgTemp == null ? Number.NaN : Number(p.avgTemp)
    if (!Number.isFinite(val) || !tempMeta) return null
    return tempSpan < 1e-6 ? 0.5 : (val - tempMeta.minTemp) / tempSpan
  })

  const scatterData = hideDailyTrace
    ? []
    : pts.map((p, idx) => {
        const ratio = totalPts <= 1 ? 1 : idx / (totalPts - 1)
        const tempRatio = tempRatios[idx]
        const tempPointColor = tempRatio == null ? '#94a3b8' : interpolateTempColor(tempRatio)
        const color = isTimeColor
          ? interpolateColor(ratio)
          : isTempColor
            ? tempPointColor
            : (p.quadrant?.color || '#3b82f6')
        const isStart = idx === 0
        const isLatest = idx === totalPts - 1
        const isFocused = highlightedRowKey === p.key
        const baseSize = isTimeColor
          ? (isFullscreen ? 12 : 10) + Math.round(ratio * (isFullscreen ? 9 : 7))
          : (isLatest ? (isFullscreen ? 19 : 16) : (isFullscreen ? 14 : 12))
        const labelText = isFocused
          ? `📌 ${p.shortLabel}`
          : totalPts > 1 && isLatest
            ? `最新 ${p.shortLabel}`
            : totalPts > 1 && isStart
              ? `起 ${p.shortLabel}`
              : p.shortLabel
        const labelColor = isFocused
          ? '#6d28d9'
          : isTimeColor && totalPts > 1 && isLatest
            ? '#dc2626'
            : isTimeColor && totalPts > 1 && isStart
              ? '#0369a1'
              : '#334155'
        const labelBg = isFocused
          ? 'rgba(245, 243, 255, 0.96)'
          : isTimeColor && totalPts > 1 && isLatest
            ? 'rgba(254, 242, 242, 0.96)'
            : isTimeColor && totalPts > 1 && isStart
              ? 'rgba(224, 242, 254, 0.94)'
              : 'rgba(255, 255, 255, 0.88)'
        const labelBorder = isFocused
          ? '#c4b5fd'
          : isTimeColor && totalPts > 1 && isLatest
            ? '#fca5a5'
            : isTimeColor && totalPts > 1 && isStart
              ? '#7dd3fc'
              : (totalPts > 1 && (isLatest || isStart) ? '#cbd5e1' : 'transparent')

        const baseOpacity = isTimeColor ? Number((0.84 + ratio * 0.16).toFixed(2)) : 1
        return {
          value: [p.x, p.y],
          rowKey: p.key,
          meta: { ...p, pointColor: color },
          symbolSize: isFocused ? Math.max(baseSize + 3, 20) : baseSize,
          itemStyle: {
            color,
            opacity: dimDailyTrace && !isFocused ? Number((baseOpacity * 0.28).toFixed(2)) : baseOpacity,
            borderColor: isFocused ? '#7c3aed' : '#ffffff',
            borderWidth: isFocused ? 3.5 : 2,
            shadowBlur: dimDailyTrace && !isFocused ? 0 : (isFocused ? 18 : isLatest ? 14 : 6),
            shadowColor: isFocused ? 'rgba(124, 58, 237, 0.72)' : `${color}88`,
          },
          emphasis: {
            scale: 1.4,
            itemStyle: {
              opacity: 1,
              borderColor: '#0f172a',
              borderWidth: 3,
              shadowBlur: 18,
              shadowColor: 'rgba(15, 23, 42, 0.45)',
            },
          },
          label: {
            show: dimDailyTrace ? isFocused : (totalPts <= labelThreshold || isLatest || isFocused || isStart),
            position: 'top',
            distance: isLatest || isFocused ? 8 : 6,
            formatter: labelText,
            fontSize: isFocused || isLatest ? (isFullscreen ? 12.5 : 11.5) : (isFullscreen ? 11 : 10),
            fontWeight: isFocused || isLatest || isStart ? 700 : 500,
            color: labelColor,
            backgroundColor: labelBg,
            borderColor: labelBorder,
            borderWidth: labelBorder === 'transparent' ? 0 : 1,
            padding: [2, 5],
            borderRadius: 4,
          },
        }
      })

  const chartW = chartWidth || 620
  const chartH = chartHeight || 460
  const plotLeft = isMobile ? 40 : (isFullscreen ? 66 : 56)
  const plotRight = Math.max(plotLeft + 40, chartW - (isMobile ? 14 : (isFullscreen ? 36 : 28)))
  const plotTop = isMobile ? 20 : (isFullscreen ? 28 : 24)
  const plotBottom = Math.max(plotTop + 40, chartH - (isMobile ? 38 : (isFullscreen ? 52 : 44)))
  const spanX = Math.max(xMax - xMin, 1e-6)
  const spanY = Math.max(yMax - yMin, 1e-6)
  const toPx = (x, y) => [
    plotLeft + ((x - xMin) / spanX) * (plotRight - plotLeft),
    plotBottom - ((y - yMin) / spanY) * (plotBottom - plotTop),
  ]
  const toData = (px, py) => [
    xMin + ((px - plotLeft) / (plotRight - plotLeft)) * spanX,
    yMin + ((plotBottom - py) / (plotBottom - plotTop)) * spanY,
  ]

  const lineEdges = []
  if (showArrowLines && !hideDailyTrace) {
    for (let i = 0; i < pts.length - 1; i += 1) {
      const ratio = pts.length <= 2 ? 1 : i / (pts.length - 2)
      let segColor = '#6366f1'
      if (isTimeColor) {
        segColor = interpolateColor(ratio)
      } else if (isTempColor) {
        const r0 = tempRatios[i]
        const r1 = tempRatios[i + 1]
        if (r0 != null && r1 != null) {
          segColor = interpolateTempColor((r0 + r1) / 2)
        } else if (r0 != null || r1 != null) {
          segColor = interpolateTempColor(r0 ?? r1)
        } else {
          segColor = '#94a3b8'
        }
      }
      const baseOpacity = isTimeColor ? Number((0.68 + ratio * 0.30).toFixed(2)) : (isTempColor ? 0.86 : 0.82)
      lineEdges.push(
        buildShrunkArrowEdge({
          fromX: pts[i].x,
          fromY: pts[i].y,
          toX: pts[i + 1].x,
          toY: pts[i + 1].y,
          fromSize: scatterData[i]?.symbolSize || 12,
          toSize: scatterData[i + 1]?.symbolSize || 12,
          toPx,
          toData,
          color: segColor,
          width: isTimeColor ? Number((2.0 + ratio * 1.5).toFixed(2)) : (isTempColor ? 2.4 : 2.2),
          opacity: dimDailyTrace ? Number((baseOpacity * 0.25).toFixed(2)) : baseOpacity,
          curveness: 0.09,
        }),
      )
    }
  }

  const orderIndexByGroupId = new Map()
  orderedGroupPts.forEach((g, idx) => {
    orderIndexByGroupId.set(g.id, idx)
  })
  const groupTempRatioById = new Map()
  groupPts.forEach((g) => {
    const val = g.avgTemp == null ? Number.NaN : Number(g.avgTemp)
    if (!Number.isFinite(val) || !tempMeta) {
      groupTempRatioById.set(g.id, null)
    } else {
      groupTempRatioById.set(g.id, tempSpan < 1e-6 ? 0.5 : (val - tempMeta.minTemp) / tempSpan)
    }
  })

  const resolveGroupFillColor = (g) => {
    if (isTempColor) {
      const tr = groupTempRatioById.get(g.id)
      return tr == null ? '#94a3b8' : interpolateTempColor(tr)
    }
    if (colorMode === 'quadrant') {
      return g.quadrant?.color || '#3b82f6'
    }
    if (hideDailyTrace && orderedGroupPts.length > 1) {
      const orderIdx = orderIndexByGroupId.get(g.id) ?? 0
      return interpolateColor(orderIdx / (orderedGroupPts.length - 1))
    }
    return g.color
  }

  const groupScatterData = groupPts.map((g) => {
    const isFocused = focusedGroupId === g.id
    const size = isFocused ? (isFullscreen ? 28 : 24) : (isFullscreen ? 24 : 20)
    const fillColor = resolveGroupFillColor(g)
    return {
      value: [g.heatDeviationPct, g.complaintIndex],
      groupId: g.id,
      groupMeta: { ...g, pointColor: fillColor },
      symbolSize: size,
      itemStyle: {
        color: fillColor,
        borderColor: isFocused ? '#0f172a' : '#ffffff',
        borderWidth: isFocused ? 3 : 2.5,
        shadowBlur: isFocused ? 20 : 12,
        shadowColor: hexToRgba(fillColor, isFocused ? 0.72 : 0.5),
      },
      emphasis: {
        scale: 1.28,
        itemStyle: {
          borderColor: '#0f172a',
          borderWidth: 3,
          shadowBlur: 20,
        },
      },
      label: {
        show: true,
        position: 'top',
        distance: 8,
        formatter: `{dot|◆} ${g.name}`,
        rich: {
          dot: {
            color: g.color,
            fontSize: isFullscreen ? 12 : 11,
            fontWeight: 900,
          },
        },
        fontSize: isFullscreen ? 12 : 11,
        fontWeight: 800,
        color: '#0f172a',
        backgroundColor: 'rgba(255, 255, 255, 0.94)',
        borderColor: hexToRgba(g.color, isFocused ? 0.95 : 0.6),
        borderWidth: isFocused ? 1.8 : 1.2,
        padding: [2, 6],
        borderRadius: 5,
      },
    }
  })

  const groupLineEdges = []
  if (hideDailyTrace && showArrowLines && orderedGroupPts.length > 1) {
    for (let i = 0; i < orderedGroupPts.length - 1; i += 1) {
      const gFrom = orderedGroupPts[i]
      const gTo = orderedGroupPts[i + 1]
      const ratio = orderedGroupPts.length <= 2 ? 1 : i / (orderedGroupPts.length - 2)
      let segColor = '#6366f1'
      if (isTimeColor) {
        segColor = interpolateColor(ratio)
      } else if (isTempColor) {
        const r0 = groupTempRatioById.get(gFrom.id)
        const r1 = groupTempRatioById.get(gTo.id)
        if (r0 != null && r1 != null) {
          segColor = interpolateTempColor((r0 + r1) / 2)
        } else if (r0 != null || r1 != null) {
          segColor = interpolateTempColor(r0 ?? r1)
        } else {
          segColor = '#94a3b8'
        }
      }
      const fromSize = focusedGroupId === gFrom.id ? (isFullscreen ? 28 : 24) : (isFullscreen ? 24 : 20)
      const toSize = focusedGroupId === gTo.id ? (isFullscreen ? 28 : 24) : (isFullscreen ? 24 : 20)
      groupLineEdges.push(
        buildShrunkArrowEdge({
          fromX: gFrom.heatDeviationPct,
          fromY: gFrom.complaintIndex,
          toX: gTo.heatDeviationPct,
          toY: gTo.complaintIndex,
          fromSize,
          toSize,
          toPx,
          toData,
          color: segColor,
          width: isTimeColor ? Number((2.2 + ratio * 1.4).toFixed(2)) : 2.8,
          opacity: isTimeColor ? Number((0.72 + ratio * 0.26).toFixed(2)) : 0.88,
          curveness: 0.12,
        }),
      )
    }
  }

  const latestPoint = !hideDailyTrace && totalPts ? scatterData[totalPts - 1] : null
  const focusedPoint = !hideDailyTrace && highlightedRowKey
    ? scatterData.find(item => item.rowKey === highlightedRowKey) || null
    : null
  const focusedGroupPoint = focusedGroupId
    ? groupScatterData.find(item => item.groupId === focusedGroupId) || null
    : null

  const areaLabelSize = isMobile ? 10 : (isFullscreen ? 13 : 12)
  const areaLabelPad = isMobile ? [6, 6] : (isFullscreen ? [12, 16] : [10, 12])

  const markAreas = [
    [
      {
        name: 'Ⅰ 高耗热 · 高投诉\n投入与效果背离',
        xAxis: 0,
        yAxis: 100,
        itemStyle: { color: 'rgba(254, 226, 226, 0.52)' },
        label: { position: 'insideTopRight', color: '#dc2626', fontSize: areaLabelSize, fontWeight: 700, padding: areaLabelPad },
      },
      { xAxis: xMax, yAxis: yMax },
    ],
    [
      {
        name: 'Ⅱ 低耗热 · 高投诉\n供热不足或滞后',
        xAxis: xMin,
        yAxis: 100,
        itemStyle: { color: 'rgba(254, 243, 199, 0.55)' },
        label: { position: 'insideTopLeft', color: '#d97706', fontSize: areaLabelSize, fontWeight: 700, padding: areaLabelPad },
      },
      { xAxis: 0, yAxis: yMax },
    ],
    [
      {
        name: 'Ⅲ 低耗热 · 低投诉\n潜在能效改善区',
        xAxis: xMin,
        yAxis: yMin,
        itemStyle: { color: 'rgba(209, 250, 229, 0.52)' },
        label: { position: 'insideBottomLeft', color: '#059669', fontSize: areaLabelSize, fontWeight: 700, padding: areaLabelPad },
      },
      { xAxis: 0, yAxis: 100 },
    ],
    [
      {
        name: 'Ⅳ 高耗热 · 低投诉\n服务良好但偏粗放',
        xAxis: 0,
        yAxis: yMin,
        itemStyle: { color: 'rgba(219, 234, 254, 0.52)' },
        label: { position: 'insideBottomRight', color: '#2563eb', fontSize: areaLabelSize, fontWeight: 700, padding: areaLabelPad },
      },
      { xAxis: xMax, yAxis: 100 },
    ],
  ]

  const markLines = [
    { xAxis: 0, lineStyle: { color: '#334155', width: 1.8, type: 'dashed' }, label: { formatter: '偏差率 0%', position: 'insideEndTop', color: '#334155', fontSize: isMobile ? 10 : 11, fontWeight: 600 } },
    { yAxis: 100, lineStyle: { color: '#334155', width: 1.8, type: 'dashed' }, label: { formatter: '投诉指数 100', position: 'insideEndTop', color: '#334155', fontSize: isMobile ? 10 : 11, fontWeight: 600 } },
  ]

  if (showEmpiricalBand && band) {
    markAreas.push([
      {
        name: `${band.label}历史5%~95%经验带`,
        xAxis: band.p5,
        yAxis: yMin,
        itemStyle: {
          color: 'rgba(15, 118, 110, 0.08)',
          borderColor: 'rgba(15, 118, 110, 0.35)',
          borderWidth: 1,
          borderType: 'dashed',
        },
        label: { position: 'insideBottom', color: '#0f766e', fontSize: isFullscreen ? 11 : 10, padding: [0, 0, 6, 0] },
      },
      { xAxis: band.p95, yAxis: yMax },
    ])
  }

  const series = [
    {
      name: '背景象限',
      type: 'scatter',
      data: [],
      silent: true,
      markArea: { silent: true, data: markAreas },
      markLine: { silent: true, symbol: ['none', 'none'], data: markLines },
    },
    ...(showArrowLines && !hideDailyTrace
      ? [
          {
            name: '演进路径',
            type: 'lines',
            coordinateSystem: 'cartesian2d',
            symbol: ['none', 'arrow'],
            symbolSize: isMobile ? 11 : (isFullscreen ? 14 : 13),
            data: lineEdges,
            silent: true,
            z: 6,
          },
        ]
      : []),
    ...(groupLineEdges.length
      ? [
          {
            name: '分组演进路径',
            type: 'lines',
            coordinateSystem: 'cartesian2d',
            symbol: ['none', 'arrow'],
            symbolSize: isMobile ? 12 : (isFullscreen ? 15 : 14),
            data: groupLineEdges,
            silent: true,
            z: 7,
          },
        ]
      : []),
    {
      name: '运行点位',
      type: 'scatter',
      data: scatterData,
      labelLayout: { hideOverlap: true },
      z: 5,
    },
  ]

  if (latestPoint && !dimDailyTrace) {
    series.push({
      name: '最新位置',
      type: 'effectScatter',
      coordinateSystem: 'cartesian2d',
      data: [{ value: latestPoint.value, meta: latestPoint.meta }],
      symbolSize: isFullscreen ? 22 : 19,
      rippleEffect: { brushType: 'stroke', scale: 2.4, period: 3.2 },
      itemStyle: { color: latestPoint.itemStyle.color, borderColor: '#fff', borderWidth: 2 },
      silent: true,
      z: 4,
    })
  }

  if (focusedPoint) {
    series.push({
      name: '当前锁定点',
      type: 'effectScatter',
      coordinateSystem: 'cartesian2d',
      data: [{ value: focusedPoint.value, meta: focusedPoint.meta }],
      symbolSize: isFullscreen ? 24 : 22,
      rippleEffect: { brushType: 'stroke', scale: 2.8, period: 2.2 },
      itemStyle: { color: '#7c3aed', borderColor: '#ffffff', borderWidth: 2.5 },
      silent: true,
      z: 6,
    })
  }

  if (focusedGroupPoint) {
    series.push({
      name: '当前锁定分组',
      type: 'effectScatter',
      coordinateSystem: 'cartesian2d',
      data: [{ value: focusedGroupPoint.value, groupMeta: focusedGroupPoint.groupMeta }],
      symbol: 'diamond',
      symbolSize: isFullscreen ? 30 : 26,
      rippleEffect: { brushType: 'stroke', scale: 2.4, period: 2.2 },
      itemStyle: { color: focusedGroupPoint.itemStyle.color, borderColor: '#ffffff', borderWidth: 2.5 },
      silent: true,
      z: 7,
    })
  }

  if (groupScatterData.length) {
    series.push({
      name: '分组聚合',
      type: 'scatter',
      symbol: 'diamond',
      data: groupScatterData,
      labelLayout: { hideOverlap: true },
      z: 8,
    })
  }

  if (aggPoint) {
    series.push({
      name: '区间汇总',
      type: 'scatter',
      symbol: 'path://M512 64l138.24 280.32 309.12 44.8-223.68 218.24 52.8 307.84L512 769.92 235.52 915.2l52.8-307.84L64.64 389.12l309.12-44.8z',
      symbolSize: isFullscreen ? 25 : 22,
      data: [{
        value: [aggPoint.x, aggPoint.y],
        agg: aggPoint,
        itemStyle: {
          color: '#f59e0b',
          borderColor: '#78350f',
          borderWidth: 1.5,
          shadowBlur: 12,
          shadowColor: 'rgba(245, 158, 11, 0.55)',
        },
        label: {
          show: true,
          position: 'bottom',
          formatter: `★ ${aggPoint.name}`,
          color: '#92400e',
          fontWeight: 700,
          fontSize: isFullscreen ? 12 : 11,
          backgroundColor: 'rgba(254, 243, 199, 0.92)',
          padding: [2, 6],
          borderRadius: 4,
        },
      }],
      z: 7,
    })
  }

  const option = {
    animation,
    animationDuration: animation ? 550 : 0,
    grid: {
      left: plotLeft,
      right: Math.max(14, chartW - plotRight),
      top: plotTop,
      bottom: Math.max(38, chartH - plotBottom),
    },
    tooltip: {
      trigger: 'item',
      confine: true,
      backgroundColor: 'rgba(15, 23, 42, 0.94)',
      borderColor: '#334155',
      borderWidth: 1,
      textStyle: { color: '#f8fafc', fontSize: 12 },
      formatter: (params) => {
        if (params.data?.groupMeta) {
          const g = params.data.groupMeta
          const groupTempBadge = isTempColor && g.pointColor
            ? `<span style="display:inline-block;width:8px;height:8px;border-radius:50%;background:${g.pointColor};margin-right:5px;vertical-align:middle;border:1px solid rgba(255,255,255,0.65);"></span>`
            : ''
          return [
            `<div style="font-weight:700;margin-bottom:6px"><span style="display:inline-block;width:9px;height:9px;transform:rotate(45deg);background:${g.color};margin-right:6px;"></span>${g.name} <span style="color:#94a3b8;font-weight:500">(${g.startDate} ~ ${g.endDate} · ${g.validDays}天)</span></div>`,
            `<div>象限归属：<b style="color:${g.quadrant?.color || '#fff'}">${g.quadrant?.name || '—'}</b></div>`,
            `<div>供热偏差率：<b>${formatSignedPercent(g.heatDeviationPct)}</b></div>`,
            `<div>投诉强度指数：<b>${formatEvalNum(g.complaintIndex, 1)}</b></div>`,
            `<div>区间平均气温：${groupTempBadge}<b>${formatEvalNum(g.avgTemp, 2)} ℃</b></div>`,
            `<div>日均单耗（实际/参考）：${formatEvalNum(g.actualUnitHeatAvg, 2)} / ${formatEvalNum(g.refUnitHeatAvg, 2)} GJ/万㎡·日</div>`,
            `<div>累计耗热：${formatEvalNum(g.actualHeatSum, 0)} / 参考 ${formatEvalNum(g.refHeatSum, 0)} GJ</div>`,
            `<div>累计投诉：${formatEvalNum(g.actualComplaintsSum, 0)} / 参考 ${formatEvalNum(g.refComplaintsSum, 1)} 件</div>`,
          ].join('')
        }
        if (params.data?.agg) {
          const a = params.data.agg
          return [
            `<div style="font-weight:700;color:#fbbf24;margin-bottom:6px">★ ${a.name}</div>`,
            `<div>象限归属：<b>${a.quadrant?.name || '—'}</b></div>`,
            `<div>供热偏差率：<b>${formatSignedPercent(a.x)}</b></div>`,
            `<div>投诉强度指数：<b>${formatEvalNum(a.y, 1)}</b></div>`,
            `<div>累计耗热：${formatEvalNum(a.actualHeat, 0)} / 参考 ${formatEvalNum(a.refHeat, 0)} GJ</div>`,
            `<div>累计投诉：${formatEvalNum(a.actualComp, 0)} / 参考 ${formatEvalNum(a.refComp, 1)} 件</div>`,
          ].join('')
        }
        const m = params.data?.meta
        if (!m) return ''
        const seqHint = totalPts > 1 && m.seq ? `（第 ${m.seq} / ${totalPts} 步）` : ''
        const tempBadge = isTempColor && m.pointColor
          ? `<span style="display:inline-block;width:8px;height:8px;border-radius:50%;background:${m.pointColor};margin-right:5px;vertical-align:middle;border:1px solid rgba(255,255,255,0.65);"></span>`
          : ''
        return [
          `<div style="font-weight:700;margin-bottom:6px">${m.name} <span style="color:#94a3b8;font-weight:500">${seqHint}</span></div>`,
          `<div>象限归属：<b style="color:${m.quadrant?.color || '#fff'}">${m.quadrant?.name || '—'}</b></div>`,
          `<div>供热偏差率：<b>${formatSignedPercent(m.x)}</b></div>`,
          `<div>投诉强度指数：<b>${formatEvalNum(m.y, 1)}</b></div>`,
          `<div>日均气温：${tempBadge}<b>${formatEvalNum(m.avgTemp, 2)} ℃</b></div>`,
          `<div>单耗（实际/参考）：${formatEvalNum(m.actualUnitHeat, 2)} / ${formatEvalNum(m.refUnitHeat, 2)} GJ/万㎡·日</div>`,
          `<div>投诉（实际/参考）：${formatEvalNum(m.actualComplaints, 0)} / ${formatEvalNum(m.refComplaints, 1)} 件</div>`,
        ].join('')
      },
    },
    xAxis: {
      type: 'value',
      name: '气象修正供热偏差率 (%)',
      nameLocation: 'middle',
      nameGap: isMobile ? 22 : (isFullscreen ? 30 : 26),
      nameTextStyle: { color: '#475569', fontSize: isMobile ? 11 : (isFullscreen ? 13 : 12) },
      min: xMin,
      max: xMax,
      splitLine: { lineStyle: { color: 'rgba(148, 163, 184, 0.22)' } },
      axisLabel: { color: '#475569', fontSize: isMobile ? 10 : (isFullscreen ? 12 : 12), formatter: '{value}%' },
    },
    yAxis: {
      type: 'value',
      name: '投诉强度指数',
      nameTextStyle: { color: '#475569', fontSize: isMobile ? 11 : (isFullscreen ? 13 : 12) },
      min: yMin,
      max: yMax,
      splitLine: { lineStyle: { color: 'rgba(148, 163, 184, 0.22)' } },
      axisLabel: { color: '#475569', fontSize: isMobile ? 10 : 12 },
    },
    series,
  }

  return { option, indexByRowKey }
}

/**
 * 构建耗热量/单耗对照与投诉强度联动走势图 ECharts Option 与索引映射。
 */
export function buildTrendChartOption({
  mode = 'single',
  periodDays = 1,
  dailyRows = [],
  periods = [],
  forecastData = null,
  trendMetricMode = 'heat',
  highlightedRowKey = '',
  isFullscreen = false,
  isMobile = false,
  animation = true,
  chartHeight = 498,
}) {
  const usePeriods = mode === 'rolling' && periodDays > 1
  const items = usePeriods ? (Array.isArray(periods) ? periods : []) : (Array.isArray(dailyRows) ? dailyRows : [])
  const baseIso = forecastData?.base_date || ''
  const forecastDays = Array.isArray(forecastData?.days) ? forecastData.days : []
  const lastHistDate = !usePeriods && items.length ? items[items.length - 1]?.date : ''
  const showForecastTail = Boolean(
    !usePeriods &&
    baseIso &&
    lastHistDate === baseIso &&
    forecastDays.length > 0,
  )
  const forecastExtras = showForecastTail ? forecastDays : []
  const histCount = items.length
  const combinedEntries = [
    ...items.map(item => ({ isForecast: false, data: item })),
    ...forecastExtras.map(f => ({ isForecast: true, data: f })),
  ]

  const rowKeys = items.map((item, idx) => (usePeriods ? `period-${idx}-${item.start_date}` : item.date))
  const indexByRowKey = new Map()
  rowKeys.forEach((key, idx) => {
    indexByRowKey.set(key, idx)
  })
  const focusedTrendIndex = highlightedRowKey ? indexByRowKey.get(highlightedRowKey) : null

  const isHeatMode = trendMetricMode === 'heat'
  const actualSeriesName = isHeatMode ? '实际耗热量' : '实际单耗'
  const refSeriesName = isHeatMode ? '参考耗热量基准' : '参考单耗基准'
  const xLabels = combinedEntries.map(entry => (usePeriods ? entry.data.label : entry.data.date.slice(5)))
  const actualSeriesData = combinedEntries.map((entry) => {
    if (entry.isForecast) return null
    return isHeatMode
      ? entry.data.actual_heat_gj
      : (usePeriods ? entry.data.actual_unit_heat_avg : entry.data.actual_unit_heat)
  })
  const refSeriesData = combinedEntries.map((entry) => {
    const val = isHeatMode
      ? entry.data.ref_heat_gj
      : (usePeriods ? entry.data.ref_unit_heat_avg : entry.data.ref_unit_heat)
    if (!entry.isForecast) return val
    return {
      value: val,
      symbol: 'diamond',
      symbolSize: 8,
      itemStyle: {
        color: '#7c3aed',
        borderColor: '#ffffff',
        borderWidth: 1.5,
      },
    }
  })
  const hdd20BarData = combinedEntries.map((entry) => {
    const hddVal = entry.isForecast
      ? entry.data.hdd20_today
      : (usePeriods ? entry.data.avg_hdd20_today : entry.data.hdd20_today)
    return {
      value: hddVal,
      itemStyle: entry.isForecast
        ? {
            color: 'rgba(139, 92, 246, 0.20)',
            borderColor: 'rgba(124, 58, 237, 0.45)',
            borderWidth: 1,
            borderRadius: [4, 4, 0, 0],
          }
        : {
            color: 'rgba(6, 182, 212, 0.22)',
            borderColor: 'rgba(8, 145, 178, 0.42)',
            borderWidth: 1,
            borderRadius: [4, 4, 0, 0],
          },
    }
  })
  const actualComplaints = combinedEntries.map((entry, idx) => {
    if (entry.isForecast) return null
    const item = entry.data
    const isFocused = focusedTrendIndex === idx
    return {
      value: item.actual_complaints,
      itemStyle: {
        color: item.quadrant?.color || '#94a3b8',
        borderRadius: [4, 4, 0, 0],
        borderColor: isFocused ? '#7c3aed' : 'transparent',
        borderWidth: isFocused ? 2.5 : 0,
      },
    }
  })
  const refComplaints = combinedEntries.map(entry => entry.data.ref_complaints)

  const topMarkLineItems = []
  const bottomMarkLineItems = []
  if (showForecastTail && histCount > 0) {
    topMarkLineItems.push({
      xAxis: histCount - 1,
      lineStyle: { color: 'rgba(249, 115, 22, 0.38)', width: 1.2, type: 'dashed' },
      label: {
        position: 'insideStartTop',
        formatter: '业务日对照',
        color: '#c2410c',
        fontSize: 10,
        fontWeight: 600,
        backgroundColor: 'rgba(255, 247, 237, 0.85)',
        padding: [1, 4],
        borderRadius: 3,
      },
    })
    bottomMarkLineItems.push({
      xAxis: histCount - 1,
      lineStyle: { color: 'rgba(249, 115, 22, 0.32)', width: 1.2, type: 'dashed' },
      label: { show: false },
    })
  }
  if (focusedTrendIndex != null) {
    topMarkLineItems.push({
      xAxis: focusedTrendIndex,
      lineStyle: { color: '#7c3aed', width: 2, type: 'dashed' },
      label: {
        position: 'insideEndTop',
        formatter: `📌 ${xLabels[focusedTrendIndex]}`,
        color: '#6d28d9',
        fontWeight: 700,
        backgroundColor: '#f5f3ff',
        padding: [2, 6],
        borderRadius: 4,
      },
    })
    bottomMarkLineItems.push({
      xAxis: focusedTrendIndex,
      lineStyle: { color: '#7c3aed', width: 2, type: 'dashed' },
      label: { show: false },
    })
  }

  const focusMarkLineTop = topMarkLineItems.length
    ? { silent: true, symbol: ['none', 'none'], data: topMarkLineItems }
    : undefined
  const focusMarkLineBottom = bottomMarkLineItems.length
    ? { silent: true, symbol: ['none', 'none'], data: bottomMarkLineItems }
    : undefined

  const forecastMarkAreaTop = showForecastTail && histCount > 0
    ? {
        silent: true,
        data: [[
          {
            name: `未来${forecastExtras.length}日预计`,
            xAxis: histCount - 1,
            itemStyle: { color: 'rgba(124, 58, 237, 0.055)' },
            label: {
              position: 'insideTopRight',
              color: '#6d28d9',
              fontSize: isMobile ? 9.5 : 10.5,
              fontWeight: 700,
              padding: [4, 6],
            },
          },
          { xAxis: combinedEntries.length - 1 },
        ]],
      }
    : undefined

  const forecastMarkAreaBottom = showForecastTail && histCount > 0
    ? {
        silent: true,
        data: [[
          {
            xAxis: histCount - 1,
            itemStyle: { color: 'rgba(124, 58, 237, 0.04)' },
          },
          { xAxis: combinedEntries.length - 1 },
        ]],
      }
    : undefined

  const chartH = chartHeight || 498
  const fsTopPad = isMobile ? 48 : 54
  const fsBottomPad = isMobile ? 48 : 42
  const fsLegendGap = 26
  const fsSubHead = 36
  const fsAvailH = Math.max(240, chartH - fsTopPad - fsBottomPad - fsLegendGap - fsSubHead)
  const fsTopGridH = Math.round(fsAvailH * 0.54)
  const fsBottomGridH = fsAvailH - fsTopGridH
  const fsSecondLegendTop = fsTopPad + fsTopGridH + fsLegendGap
  const fsBottomGridTop = fsSecondLegendTop + fsSubHead
  const trendGrid = isFullscreen
    ? [
        { left: isMobile ? 42 : 62, right: isMobile ? 42 : 60, top: fsTopPad, height: fsTopGridH },
        { left: isMobile ? 42 : 62, right: isMobile ? 42 : 60, top: fsBottomGridTop, height: fsBottomGridH },
      ]
    : (isMobile
        ? [
            { left: 38, right: 38, top: 50, height: 154 },
            { left: 38, right: 38, top: 272, height: 138 },
          ]
        : [
            { left: 50, right: 48, top: 56, height: 174 },
            { left: 50, right: 48, top: 304, height: 158 },
          ])
  const secondLegendTop = isFullscreen ? fsSecondLegendTop : (isMobile ? 222 : 250)

  const option = {
    animation,
    animationDuration: animation ? 450 : 0,
    tooltip: {
      trigger: 'axis',
      confine: true,
      axisPointer: { type: 'cross' },
      backgroundColor: 'rgba(15, 23, 42, 0.94)',
      borderColor: '#334155',
      textStyle: { color: '#f8fafc', fontSize: 12 },
      formatter: (params) => {
        const list = Array.isArray(params) ? params : []
        const idx = list[0]?.dataIndex
        const entry = idx != null ? combinedEntries[idx] : null
        if (!entry) return ''
        if (entry.isForecast) {
          const f = entry.data
          const minMax = f.min_temp != null && f.max_temp != null
            ? `（${formatEvalNum(f.min_temp, 1)} ~ ${formatEvalNum(f.max_temp, 1)}℃）`
            : ''
          return [
            `<div style="font-weight:700;color:#c4b5fd;margin-bottom:4px;">${f.date}（未来第${f.offset_days}日预计 · near）</div>`,
            `<div>HDD20：<b style="color:#7dd3fc;">${formatEvalNum(f.hdd20_today, 2)}</b>（前3日均值 ${formatEvalNum(f.hdd20_prev3, 2)}）</div>`,
            `<div>参考耗热量基准：<b style="color:#fbbf24;">${formatEvalNum(f.ref_heat_gj, 0)} GJ</b></div>`,
            `<div>参考单耗基准：<b style="color:#fdba74;">${formatEvalNum(f.ref_unit_heat, 2)} GJ/万㎡·日</b></div>`,
            `<div>预报日均气温：<b style="color:#67e8f9;">${formatEvalNum(f.avg_temp, 2)} ℃</b>${minMax}</div>`,
            `<div>参考投诉基准（${f.month}月）：<b>${formatEvalNum(f.ref_complaints, 1)} 件</b></div>`,
          ].join('')
        }
        const item = entry.data
        const title = usePeriods ? item.label : `${item.date}${item.date === baseIso ? '（业务日对照）' : ''}`
        const actualU = usePeriods ? item.actual_unit_heat_avg : item.actual_unit_heat
        const refU = usePeriods ? item.ref_unit_heat_avg : item.ref_unit_heat
        const devText = formatSignedPercent(item.heat_deviation_pct)
        const monthHint = !usePeriods && item.month ? `（${item.month}月）` : ''
        return [
          `<div style="font-weight:700;margin-bottom:4px;">${title}</div>`,
          `<div>实际耗热量：<b>${formatEvalNum(item.actual_heat_gj, 0)} GJ</b></div>`,
          `<div>参考耗热量基准：<b style="color:#fdba74;">${formatEvalNum(item.ref_heat_gj, 0)} GJ</b>（偏差 ${devText}）</div>`,
          `<div>实际 / 参考单耗：<b>${formatEvalNum(actualU, 2)}</b> / <b style="color:#fdba74;">${formatEvalNum(refU, 2)}</b> GJ/万㎡</div>`,
          `<div>日均气温：<b style="color:#67e8f9;">${formatEvalNum(item.avg_temp, 2)} ℃</b></div>`,
          `<div>实际 / 参考投诉${monthHint}：<b>${formatEvalNum(item.actual_complaints, 0)}</b> / <b>${formatEvalNum(item.ref_complaints, 1)}</b> 件</div>`,
        ].join('')
      },
    },
    axisPointer: { link: [{ xAxisIndex: 'all' }] },
    legend: [
      {
        top: 2,
        left: 'center',
        itemGap: isMobile ? 8 : (isFullscreen ? 18 : 14),
        itemWidth: isMobile ? 12 : 16,
        itemHeight: isMobile ? 9 : 10,
        textStyle: { color: '#334155', fontSize: isMobile ? 10.5 : (isFullscreen ? 12 : 11) },
        data: [actualSeriesName, refSeriesName, '当日HDD20'],
      },
      {
        top: secondLegendTop,
        left: 'center',
        itemGap: isMobile ? 10 : (isFullscreen ? 18 : 16),
        itemWidth: isMobile ? 14 : 18,
        itemHeight: isMobile ? 9 : 10,
        textStyle: { color: '#334155', fontSize: isMobile ? 10.5 : (isFullscreen ? 12 : 11) },
        formatter: name => (name === '实际投诉量' ? '实际投诉量(按象限着色)' : name),
        data: ['实际投诉量', '参考投诉基准'],
      },
    ],
    grid: trendGrid,
    xAxis: [
      {
        type: 'category',
        data: xLabels,
        gridIndex: 0,
        axisLabel: { show: false },
        axisLine: { lineStyle: { color: '#cbd5e1' } },
      },
      {
        type: 'category',
        data: xLabels,
        gridIndex: 1,
        axisLabel: {
          color: '#475569',
          fontSize: isMobile ? 10 : 11,
          rotate: isMobile && xLabels.length > 7 ? 35 : 0,
          formatter: (val, idx) => (idx >= histCount ? `{fc|${val}}` : val),
          rich: {
            fc: {
              color: '#6d28d9',
              fontWeight: 700,
              fontSize: isMobile ? 10 : 11,
            },
          },
        },
        axisLine: { lineStyle: { color: '#cbd5e1' } },
      },
    ],
    yAxis: [
      {
        type: 'value',
        name: isHeatMode ? '耗热量(GJ)' : '单耗',
        nameGap: isMobile ? 8 : 10,
        gridIndex: 0,
        scale: true,
        boundaryGap: ['10%', '10%'],
        nameTextStyle: { color: '#64748b', fontSize: isMobile ? 10 : 11 },
        splitLine: { lineStyle: { color: '#f1f5f9' } },
        axisLabel: {
          color: '#475569',
          fontSize: isMobile ? 10 : 11,
          formatter: isHeatMode
            ? val => (Math.abs(Number(val)) >= 10000 ? `${(Number(val) / 10000).toFixed(1)}万` : `${val}`)
            : undefined,
        },
      },
      {
        type: 'value',
        name: 'HDD20',
        nameGap: isMobile ? 8 : 10,
        gridIndex: 0,
        min: 0,
        max: value => Math.ceil(Math.max(Number(value?.max || 0), 5) * 1.18),
        nameTextStyle: { color: '#0891b2', fontSize: isMobile ? 10 : 11 },
        splitLine: { show: false },
        axisLabel: { color: '#0891b2', fontSize: isMobile ? 10 : 11 },
      },
      {
        type: 'value',
        name: '投诉(件)',
        nameGap: isMobile ? 8 : 10,
        gridIndex: 1,
        nameTextStyle: { color: '#64748b', fontSize: isMobile ? 10 : 11 },
        splitLine: { lineStyle: { color: '#f1f5f9' } },
        axisLabel: { color: '#475569', fontSize: isMobile ? 10 : 11 },
      },
    ],
    series: [
      {
        name: actualSeriesName,
        type: 'line',
        xAxisIndex: 0,
        yAxisIndex: 0,
        z: 4,
        smooth: 0.25,
        symbolSize: 7,
        data: actualSeriesData,
        markLine: focusMarkLineTop,
        markArea: forecastMarkAreaTop,
        itemStyle: { color: '#2563eb' },
        lineStyle: { width: 2.5, color: '#2563eb' },
        areaStyle: {
          color: new echarts.graphic.LinearGradient(0, 0, 0, 1, [
            { offset: 0, color: 'rgba(37, 99, 235, 0.14)' },
            { offset: 1, color: 'rgba(37, 99, 235, 0.01)' },
          ]),
        },
      },
      {
        name: refSeriesName,
        type: 'line',
        xAxisIndex: 0,
        yAxisIndex: 0,
        z: 5,
        smooth: 0.25,
        symbolSize: 6,
        data: refSeriesData,
        itemStyle: { color: '#f97316' },
        lineStyle: { width: 2.2, type: 'dashed', color: '#f97316' },
      },
      {
        name: '当日HDD20',
        type: 'bar',
        xAxisIndex: 0,
        yAxisIndex: 1,
        z: 1,
        barMaxWidth: 24,
        data: hdd20BarData,
        itemStyle: { color: 'rgba(6, 182, 212, 0.22)' },
      },
      {
        name: '实际投诉量',
        type: 'bar',
        xAxisIndex: 1,
        yAxisIndex: 2,
        barMaxWidth: 26,
        itemStyle: {
          color: new echarts.graphic.LinearGradient(0, 0, 1, 0, [
            { offset: 0, color: '#ef4444' },
            { offset: 0.34, color: '#f59e0b' },
            { offset: 0.67, color: '#10b981' },
            { offset: 1, color: '#3b82f6' },
          ]),
          borderRadius: [4, 4, 0, 0],
        },
        data: actualComplaints,
        markLine: focusMarkLineBottom,
        markArea: forecastMarkAreaBottom,
      },
      {
        name: '参考投诉基准',
        type: 'line',
        xAxisIndex: 1,
        yAxisIndex: 2,
        step: 'middle',
        symbol: 'circle',
        showSymbol: false,
        symbolSize: 5,
        data: refComplaints,
        itemStyle: { color: 'rgba(15, 118, 110, 0.65)' },
        lineStyle: { width: 1.4, type: 'dashed', color: 'rgba(15, 118, 110, 0.42)' },
      },
    ],
  }

  return {
    option,
    rowKeys,
    indexByRowKey,
    layoutMeta: {
      items,
      histCount,
      usePeriods,
      trendGrid,
      xLabelsCount: combinedEntries.length,
    },
  }
}
