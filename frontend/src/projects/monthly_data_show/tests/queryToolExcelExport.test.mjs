// 前端目录运行：node --test src/projects/monthly_data_show/tests/queryToolExcelExport.test.mjs
import assert from 'node:assert/strict'
import test from 'node:test'
import XLSX from 'xlsx-js-style'
import {
  buildQueryToolWorkbook,
  resolveNorthThreeScopeMeta,
} from '../utils/queryToolExcelExport.js'

function createSampleContext(northThreeScope = 'include', excludeEbYjyForHeatingPowerRate = true) {
  return {
    monthTag: '2025-11',
    northThreeScope,
    exportedAt: '2026/12/17 12:00:00',
    summary: {
      totalRows: 4,
      valueNonNullRows: 3,
      valueNullRows: 1,
    },
    filterSummary: {
      dateMonthFrom: '2025-11',
      dateMonthTo: '',
      companies: northThreeScope === 'exclude' ? ['全口径', '主城区', '北海'] : ['全口径', '金州', '北海'],
      items: ['供热量', '供暖热耗率', '供热厂用电率'],
      orderFields: ['company', 'time', 'item'],
      aggregateCompanies: false,
      aggregateMonths: false,
      useApril5ForCurrent: false,
      penetrateHistory: false,
      zeroFilterMode: 'off',
      excludeEbYjyForHeatingPowerRate,
    },
    comparisonMeta: {
      currentWindowLabel: '2025-11-01 ~ 2025-11-30',
      yoyWindowLabel: '2024-11-01 ~ 2024-11-30',
      momWindowLabel: '2025-10-01 ~ 2025-10-31',
      planWindowLabel: '2025-11-01 ~ 2025-11-30',
      annualPlanWindowLabel: '2025-01 ~ 2025-11',
      currentValueDateNote: '本期含4月5日数据',
    },
    comparisonModeLabel: '同比',
    showAnnualPlanColumns: true,
    resultColumns: [
      { field: 'company', label: '口径' },
      { field: 'time', label: '时间' },
      { field: 'item', label: '指标名' },
      { field: 'value', label: '值' },
      { field: 'unit', label: '计量单位' },
    ],
    exportRows: [
      { date: '2025-11-01', company: '全口径', item: '供热量', value: 123456.789, unit: '吉焦' },
      { date: '2025-11-01', company: '主城区', item: '供暖热耗率', value: 0.4321, unit: '吉焦/平方米' },
      { date: '2025-11-01', company: '北海', item: '供热厂用电率', value: 0.1365, unit: '%' },
      { date: '2025-11-01', company: '北海', item: '耗天然气量', value: null, unit: '万立方米' },
    ],
    comparisonRows: [
      {
        company: '全口径',
        item: '供热量',
        unit: '吉焦',
        currentValue: 123456.78,
        yoyValue: 110000,
        yoyRate: 0.1223,
        momValue: 98000,
        momRate: 0.2598,
        planValue: 130000,
        planRate: -0.0503,
        annualCompletionValue: 450000,
        annualPlanValue: 420000,
        annualPlanRate: 1.0714,
      },
      {
        company: '北海',
        item: '供热厂用电率',
        unit: '%',
        currentValue: 0.1329,
        yoyValue: 0.1352,
        yoyRate: -0.017,
        momValue: 0.14,
        momRate: -0.0507,
        planValue: 0.1263,
        planRate: 0.0523,
        annualCompletionValue: 0.1236,
        annualPlanValue: 0.13,
        annualPlanRate: 0.9508,
      },
    ],
    analysisInsights: [
      '一、总体运行概况',
      '口径：全口径',
      '• 供热量本期 123,456.78 吉焦，同比增长 12.23%。',
    ],
    temperatureDailyRows: [
      { currentDate: '2025-11-01', currentTemp: 8.5, yoyDate: '2024-11-01', yoyTemp: 10.0, yoyDiff: -1.5, yoyRate: -0.15 },
    ],
    temperatureSummary: {
      currentAvgTemp: 8.5,
      yoyAvgTemp: 10.0,
      yoyAvgDiff: -1.5,
      yoyAvgRate: -0.15,
    },
  }
}

test('include 与 exclude 两种模式均在文件名、汇总信息与各工作表副标题明确体现北部三家口径', () => {
  const incl = buildQueryToolWorkbook(createSampleContext('include'))
  assert.equal(incl.filename, '月报查询分析_2025-11_含北部三家单位.xlsx')
  assert.equal(resolveNorthThreeScopeMeta('include').shortLabel, '含北部三家单位')
  assert.deepEqual(incl.wb.SheetNames, ['汇总信息', '查询结果', '对比明细', '专业分析', '气温日序同比', '气温汇总'])

  const excl = buildQueryToolWorkbook(createSampleContext('exclude'))
  assert.equal(excl.filename, '月报查询分析_2025-11_不含北部三家单位.xlsx')
  assert.equal(resolveNorthThreeScopeMeta('exclude').shortLabel, '不含北部三家单位')

  for (const sheetName of excl.wb.SheetNames) {
    const ws = excl.wb.Sheets[sheetName]
    assert.match(String(ws.A2?.v || ''), /北部三家口径：不含北部三家单位/)
    assert.equal(ws.A1?.s?.fill?.fgColor?.rgb, 'EFF6FF')
    assert.equal(ws.A1?.s?.font?.name, 'Microsoft YaHei')
  }

  // 汇总信息页中包含醒目的北部三家单位口径徽章着色区分
  const inclSummary = incl.wb.Sheets['汇总信息']
  const exclSummary = excl.wb.Sheets['汇总信息']
  const findScopeRow = (ws) => {
    for (let r = 1; r <= 30; r += 1) {
      if (String(ws[`A${r}`]?.v || '') === '北部三家单位口径') return r
    }
    return -1
  }
  const inclRow = findScopeRow(inclSummary)
  const exclRow = findScopeRow(exclSummary)
  assert.ok(inclRow > 0 && exclRow > 0)
  assert.match(String(inclSummary[`B${inclRow}`]?.v || ''), /含北部三家单位/)
  assert.equal(inclSummary[`B${inclRow}`]?.s?.fill?.fgColor?.rgb, 'DBEAFE')
  assert.match(String(exclSummary[`B${exclRow}`]?.v || ''), /不含北部三家单位/)
  assert.equal(exclSummary[`B${exclRow}`]?.s?.fill?.fgColor?.rgb, 'FEF3C7')

  // 汇总信息页体现供暖电耗率剔除主城区电锅炉与研究院的口径说明
  const findConfigRow = (ws, label) => {
    for (let r = 1; r <= 30; r += 1) {
      if (String(ws[`A${r}`]?.v || '') === label) return r
    }
    return -1
  }
  const aggRow = findConfigRow(exclSummary, '聚合与过滤配置')
  assert.ok(aggRow > 0)
  assert.match(String(exclSummary[`B${aggRow}`]?.v || ''), /供暖电单耗：全口径分子分母不含主城区电锅炉与研究院，主城区不含主城区电锅炉/)

  const inclWithEb = buildQueryToolWorkbook(createSampleContext('include', false))
  const aggRowOff = findConfigRow(inclWithEb.wb.Sheets['汇总信息'], '聚合与过滤配置')
  assert.ok(aggRowOff > 0)
  assert.match(String(inclWithEb.wb.Sheets['汇总信息'][`B${aggRowOff}`]?.v || ''), /供暖电单耗：含主城区电锅炉与研究院/)
})

test('导出工作簿具备商务样式、双层分组表头、数字精度格式与二进制写出可回读能力', () => {
  const { wb } = buildQueryToolWorkbook(createSampleContext('exclude'))

  // 1. 查询结果 Sheet 检查自动筛选、全口径行淡蓝高亮与四位小数格式
  const resultSheet = wb.Sheets['查询结果']
  assert.equal(resultSheet['!autofilter']?.ref, 'A5:E5')
  assert.equal(resultSheet.A5?.s?.fill?.fgColor?.rgb, '1E293B')
  assert.equal(resultSheet.A6?.v, '全口径')
  assert.equal(resultSheet.A6?.s?.fill?.fgColor?.rgb, 'F0F9FF')
  assert.equal(resultSheet.D6?.z, '#,##0.00')
  assert.equal(resultSheet.D7?.z, '#,##0.0000')
  assert.equal(resultSheet.D8?.z, '0.00%')
  assert.equal(resultSheet.D9?.v, '—')

  // 2. 对比明细 Sheet 检查双层分组表头与语义红绿差异率
  const compareSheet = wb.Sheets['对比明细']
  assert.equal(compareSheet['!autofilter']?.ref, 'A6:P6')
  assert.equal(compareSheet.A5?.s?.fill?.fgColor?.rgb, '334155')
  assert.equal(compareSheet.A6?.s?.fill?.fgColor?.rgb, '1E293B')
  assert.equal(compareSheet.G7?.t, 'n')
  assert.equal(compareSheet.G7?.z, '+0.00%;-0.00%;0.00%')
  assert.equal(compareSheet.G7?.s?.font?.color?.rgb, 'DC2626')
  assert.equal(compareSheet.M7?.s?.font?.color?.rgb, '15803D')
  assert.equal(compareSheet.P7?.z, '0.00%')
  assert.equal(compareSheet.P7?.s?.font?.color?.rgb, '1D4ED8')

  // 3. 写出二进制并回读校验工作表完整性
  const buffer = XLSX.write(wb, { type: 'buffer', bookType: 'xlsx' })
  assert.ok(buffer.length > 5000)
  const parsed = XLSX.read(buffer, { type: 'buffer' })
  assert.deepEqual(parsed.SheetNames, ['汇总信息', '查询结果', '对比明细', '专业分析', '气温日序同比', '气温汇总'])
})
