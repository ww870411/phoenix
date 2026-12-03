import { buildChartGrid, compactYAxisName } from './spotChartResponsive.js'

// 上网电量使用独立MWh轴，避免与电价、价差或负电价点数共用刻度；支持按两厂或单厂筛选展示。
export function addPlantSalesToOption(
  option,
  rows,
  { enabled, fields, suffix = '', include = () => true, scope = 'all', isMobile = false },
) {
  if (!enabled) return option
  const allPlants = [
    { key: 'beihai', name: `北海上网电量${suffix}`, field: fields[0], color: '#0891b2' },
    { key: 'xianghai', name: `香海上网电量${suffix}`, field: fields[1], color: '#8b5cf6' },
  ]
  const plants = scope === 'all' ? allPlants : allPlants.filter(p => p.key === scope)
  if (!plants.length) return option
  const hasOtherRightAxis = Boolean(option.yAxis[1]?.show)
  if (hasOtherRightAxis) option.yAxis[1].position = 'right'
  const axisIndex = option.yAxis.length
  option.yAxis.push({
    type: 'value',
    name: compactYAxisName('上网电量 (MWh)', isMobile),
    position: 'right',
    offset: hasOtherRightAxis ? (isMobile ? 42 : 66) : 0,
    grace: '10%',
    nameGap: isMobile ? 8 : 12,
    nameTextStyle: {
      color: '#64748b',
      fontSize: isMobile ? 10 : 12,
      ...(isMobile ? { align: 'right' } : {}),
    },
    axisLabel: { color: '#64748b', fontSize: isMobile ? 10 : 12 },
    splitLine: { show: false },
  })
  const responsiveGrid = buildChartGrid({
    isMobile,
    hasLegend: true,
    hasLeftAxis: Boolean(option.yAxis[0]?.show),
    hasExtraRightAxis: hasOtherRightAxis,
  })
  option.grid = {
    ...(option.grid || {}),
    ...responsiveGrid,
  }
  option.legend = {
    show: true,
    top: isMobile ? 2 : 4,
    left: 'center',
    type: 'scroll',
    itemWidth: isMobile ? 12 : 20,
    itemHeight: isMobile ? 8 : 12,
    itemGap: isMobile ? 10 : 14,
    data: plants.map(p => p.name),
    textStyle: { color: '#64748b', fontSize: isMobile ? 10 : 11 },
  }
  if (option.tooltip) {
    option.tooltip.confine = true
  }
  const added = plants.map(plant => ({
    name: plant.name, type: 'line', yAxisIndex: axisIndex, smooth: false, connectNulls: false,
    showSymbol: false, lineStyle: { width: 2, color: plant.color }, itemStyle: { color: plant.color },
    data: rows.map(row => include(row) ? (row[plant.field] ?? null) : null),
  }))
  option.series.push(...added)
  const originalFormatter = option.tooltip.formatter
  option.tooltip.formatter = params => {
    if (!params?.length) return ''
    const base = params.filter(p => !plants.some(plant => plant.name === p.seriesName))
    let tip = originalFormatter ? originalFormatter(base.length ? base : params) :
      `${params[0].axisValueLabel ?? params[0].name ?? ''}<br/>` + base.map(p => `${p.marker ?? ''}${p.seriesName}: ${p.value ?? '暂无数据'}`).join('<br/>')
    const index = params[0].dataIndex
    for (const series of added) {
      const value = series.data[index]
      if (value != null) tip += `<div style="color:${series.itemStyle.color}">● ${series.name}: ${Number(value).toLocaleString('zh-CN', { maximumFractionDigits: 4 })} MWh</div>`
    }
    return tip
  }
  return option
}
