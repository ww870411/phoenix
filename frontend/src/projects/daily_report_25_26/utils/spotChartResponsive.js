/**
 * 电力现货市场数据页 ECharts 响应式布局工具。
 *
 * 解决手机窄屏模式下多 Y 轴名称与图例重叠、X 轴时间/日期刻度拥挤、
 * dataZoom 滑块与标签碰撞以及极值 markPoint 溢出遮挡问题。
 */

const MOBILE_AXIS_NAME_MAP = {
  '电价 (元/MWh)': '元/MWh',
  '日均电价 (元/MWh)': '元/MWh',
  '月均电价 (元/MWh)': '元/MWh',
  '时段均价 (元/MWh)': '元/MWh',
  '价差 (元/MWh)': '价差',
  '上网电量 (MWh)': 'MWh',
  '负电价时点数': '点数',
  '负电价时点数 (次)': '点数',
  '负电价天数 (天)': '天数',
}

/**
 * 窄屏下将较长的坐标轴名称缩写，避免与图例或相邻右侧轴标题重叠。
 */
export function compactYAxisName(name, isMobile = false) {
  if (!name) return ''
  if (!isMobile) return name
  return MOBILE_AXIS_NAME_MAP[name] || name
}

/**
 * 根据设备宽度与坐标轴/图例数量计算 ECharts grid 边距。
 */
export function buildChartGrid({
  isMobile = false,
  hasLegend = false,
  hasLeftAxis = true,
  hasExtraRightAxis = false,
} = {}) {
  if (!isMobile) {
    return {
      top: hasLegend ? 56 : 48,
      left: '2%',
      right: hasExtraRightAxis ? 125 : hasLegend ? 65 : '2%',
      bottom: 50,
      containLabel: true,
    }
  }
  return {
    top: hasLegend ? 72 : 52,
    left: hasLeftAxis ? 8 : 10,
    right: hasExtraRightAxis ? 84 : hasLegend ? 46 : 8,
    bottom: 52,
    containLabel: true,
  }
}

/**
 * 构造兼容桌面与手机窄屏的 dataZoom 配置，移动端隐藏滑块悬浮起止标签以防与 X 轴文字重叠。
 */
export function buildChartDataZoom(isMobile = false) {
  return [
    { type: 'inside', start: 0, end: 100 },
    {
      type: 'slider',
      bottom: isMobile ? 4 : 5,
      height: isMobile ? 18 : 20,
      borderColor: '#e2e8f0',
      ...(isMobile ? { showDetail: false, handleSize: '90%' } : {}),
    },
  ]
}

/**
 * 按模式与屏幕宽度构造不重叠的 X 轴刻度标签配置。
 */
export function buildResponsiveXAxisLabel({
  mode = 'single',
  timelineLength = 0,
  dayStartIndices = [],
  isMobile = false,
} = {}) {
  const baseFont = isMobile ? { fontSize: 10 } : {}

  if (mode === 'single' || mode === 'period') {
    return {
      color: '#64748b',
      ...baseFont,
      interval: isMobile ? 15 : 7,
      hideOverlap: true,
    }
  }

  if (mode === 'daily') {
    if (!isMobile) {
      return { color: '#64748b', hideOverlap: true }
    }
    return {
      color: '#64748b',
      fontSize: 10,
      hideOverlap: true,
      interval: timelineLength > 6 ? Math.ceil(timelineLength / 5) - 1 : 0,
      formatter: val => (typeof val === 'string' && val.length >= 10 ? val.slice(5) : val),
    }
  }

  if (mode === 'monthly') {
    return {
      color: '#64748b',
      ...baseFont,
      hideOverlap: true,
    }
  }

  // continuous 模式
  if (timelineLength <= 192) {
    return {
      color: '#64748b',
      ...baseFont,
      hideOverlap: true,
      interval: isMobile ? Math.max(23, Math.ceil(timelineLength / 4) - 1) : 7,
      formatter: val => (typeof val === 'string' && val.length >= 16 ? val.slice(5) : val),
    }
  }

  const maxTicks = isMobile ? 5 : 14
  const dayStep = Math.max(1, Math.ceil(dayStartIndices.length / maxTicks))
  const visibleTickSet = new Set()
  for (let k = 0; k < dayStartIndices.length; k += dayStep) {
    visibleTickSet.add(dayStartIndices[k])
  }
  return {
    color: '#64748b',
    ...baseFont,
    hideOverlap: true,
    interval: index => visibleTickSet.has(index),
    formatter: val => (typeof val === 'string' && val.length >= 10 ? val.slice(5, 10) : val),
  }
}

/**
 * 构造响应式 Y 轴配置：窄屏时压缩轴标题、字体并留出上下 grace 避免极值胶囊碰触边界。
 */
export function buildResponsiveYAxis({
  name = '',
  show = true,
  isRight = false,
  isMobile = false,
  showSplitLine = true,
  labelColor = '#64748b',
  grace = '10%',
} = {}) {
  return {
    type: 'value',
    name: show ? compactYAxisName(name, isMobile) : '',
    show,
    grace,
    nameGap: isMobile ? 8 : 12,
    nameTextStyle: {
      color: '#64748b',
      fontSize: isMobile ? 10 : 12,
      ...(isMobile ? { align: isRight ? 'right' : 'left' } : {}),
    },
    splitLine: showSplitLine ? { lineStyle: { color: '#f1f5f9' } } : { show: false },
    axisLabel: {
      color: labelColor,
      fontSize: isMobile ? 10 : 12,
    },
  }
}
