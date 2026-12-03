import assert from 'node:assert/strict'
import test from 'node:test'
import {
  buildChartDataZoom,
  buildChartGrid,
  buildResponsiveXAxisLabel,
  buildResponsiveYAxis,
  compactYAxisName,
} from '../src/projects/daily_report_25_26/utils/spotChartResponsive.js'
import { addPlantSalesToOption } from '../src/projects/daily_report_25_26/utils/spotPlantSalesChart.js'

test('移动端压缩 Y 轴标题与网格边距，防止与图例或右侧双轴重叠', () => {
  assert.equal(compactYAxisName('电价 (元/MWh)', false), '电价 (元/MWh)')
  assert.equal(compactYAxisName('电价 (元/MWh)', true), '元/MWh')
  assert.equal(compactYAxisName('价差 (元/MWh)', true), '价差')
  assert.equal(compactYAxisName('上网电量 (MWh)', true), 'MWh')

  const mobileGridWithLegend = buildChartGrid({
    isMobile: true,
    hasLegend: true,
    hasLeftAxis: true,
    hasExtraRightAxis: true,
  })
  assert.equal(mobileGridWithLegend.top, 72)
  assert.equal(mobileGridWithLegend.right, 84)
  assert.equal(mobileGridWithLegend.containLabel, true)

  const yLeft = buildResponsiveYAxis({ name: '电价 (元/MWh)', isRight: false, isMobile: true })
  const yRight = buildResponsiveYAxis({ name: '价差 (元/MWh)', isRight: true, isMobile: true, showSplitLine: false })
  assert.equal(yLeft.name, '元/MWh')
  assert.equal(yLeft.nameTextStyle.align, 'left')
  assert.equal(yLeft.grace, '10%')
  assert.equal(yRight.name, '价差')
  assert.equal(yRight.nameTextStyle.align, 'right')
})

test('移动端 X 轴刻度抽稀、启用防重叠并隐藏滑块悬浮起止标签', () => {
  const singleMobile = buildResponsiveXAxisLabel({ mode: 'single', timelineLength: 96, isMobile: true })
  assert.equal(singleMobile.interval, 15)
  assert.equal(singleMobile.hideOverlap, true)
  assert.equal(singleMobile.fontSize, 10)

  const dailyMobile = buildResponsiveXAxisLabel({ mode: 'daily', timelineLength: 15, isMobile: true })
  assert.equal(dailyMobile.hideOverlap, true)
  assert.equal(dailyMobile.formatter('2026-12-03'), '12-03')
  assert.ok(dailyMobile.interval >= 2)

  const zoomMobile = buildChartDataZoom(true)
  assert.equal(zoomMobile[1].showDetail, false)
  assert.equal(zoomMobile[1].height, 18)
})

test('addPlantSalesToOption 在移动端收紧右侧偏移、增加顶部图例空间并限制 tooltip 不越界', () => {
  const opt = {
    tooltip: { trigger: 'axis' },
    grid: { top: 52, left: 8, right: 8, bottom: 52, containLabel: true },
    yAxis: [{ show: true }, { show: true }],
    series: [{ name: '实时电价' }],
  }
  const result = addPlantSalesToOption(opt, [{ beihai_total_sales: 12, xianghai_total_sales: 20 }], {
    enabled: true,
    fields: ['beihai_total_sales', 'xianghai_total_sales'],
    isMobile: true,
  })
  assert.equal(result.yAxis[2].name, 'MWh')
  assert.equal(result.yAxis[2].offset, 42)
  assert.equal(result.grid.top, 72)
  assert.equal(result.grid.right, 84)
  assert.equal(result.legend.textStyle.fontSize, 10)
  assert.equal(result.tooltip.confine, true)
})
