// 月报数据查询工具样式化 Excel (.xlsx) 导出模块（基于 xlsx-js-style 与共享商务表格基座）
import XLSX from 'xlsx-js-style'
import {
  FONT_NAME,
  THIN_BORDER,
  appendSectionTable,
  calcDisplayWidth,
  makeCell,
  renderStyledRowsToSheet,
  resolveSheetName,
  sanitizeSheetName,
} from '../../daily_report_25_26/utils/styledExcelBase.js'

export { resolveSheetName, sanitizeSheetName }

const ITEM_DECIMAL_DIGITS = new Map([
  ['供暖热耗率', 4],
  ['供暖水耗率', 4],
  ['供暖电耗率', 4],
  ['耗酸量', 2],
  ['耗碱量', 2],
])

const NORTH_THREE_SCOPE_META = {
  include: {
    value: 'include',
    shortLabel: '含北部三家单位',
    fileTag: '含北部三家单位',
    badgeLabel: '含北部三家单位（金州、北方、金普纳入统计）',
    detailLabel: '含北部三家单位（保留金州、北方、金普；全口径沿用库内基础指标并实时计算计算指标）',
    badgeColor: '1D4ED8',
    badgeBg: 'DBEAFE',
  },
  exclude: {
    value: 'exclude',
    shortLabel: '不含北部三家单位',
    fileTag: '不含北部三家单位',
    badgeLabel: '不含北部三家单位（已剔除金州、北方、金普）',
    detailLabel: '不含北部三家单位（已剔除金州、北方、金普并无视截断日；全口径按现存口径实时重算）',
    badgeColor: 'B45309',
    badgeBg: 'FEF3C7',
  },
}

/**
 * 解析当前北部三家单位统计范围的展示文本、文件名后缀与徽章样式。
 */
export function resolveNorthThreeScopeMeta(northThreeScope) {
  return String(northThreeScope || '').trim() === 'exclude'
    ? NORTH_THREE_SCOPE_META.exclude
    : NORTH_THREE_SCOPE_META.include
}

function toFiniteNumberOrNull(value) {
  if (value === null || value === undefined || value === '') return null
  const num = Number(value)
  return Number.isFinite(num) ? num : null
}

function valueDecimals(item) {
  return ITEM_DECIMAL_DIGITS.get(String(item || '').trim()) ?? 2
}

function isPercentUnit(unit) {
  return String(unit || '').trim() === '%'
}

/**
 * 根据计量单位与指标名生成 Excel 数字格式字符串。
 */
export function buildMonthlyExcelNumFmt(unit, item, signed = false) {
  const digits = valueDecimals(item)
  if (isPercentUnit(unit)) {
    const pctBase = digits <= 0 ? '0%' : `0.${'0'.repeat(digits)}%`
    return signed ? `+${pctBase};-${pctBase};${pctBase}` : pctBase
  }
  const numBase = digits <= 0 ? '#,##0' : `#,##0.${'0'.repeat(digits)}`
  const zeroStr = digits <= 0 ? '0' : `0.${'0'.repeat(digits)}`
  return signed ? `+${numBase};-${numBase};${zeroStr}` : numBase
}

function makeFormattedMetricCell(rawValue, unit, item, options = {}) {
  const num = toFiniteNumberOrNull(rawValue)
  if (num === null) {
    return makeCell('—', {
      align: 'center',
      color: '94A3B8',
      bold: false,
      bg: options.bg || null,
    })
  }
  const signed = Boolean(options.signed)
  let textColor = options.color || '0F172A'
  if (options.semanticSignColor) {
    textColor = num > 0 ? 'DC2626' : num < 0 ? '15803D' : '475569'
  }
  return makeCell(num, {
    align: options.align || 'right',
    bold: options.bold !== undefined ? options.bold : true,
    color: textColor,
    bg: options.bg || null,
    numFmt: options.numFmt || buildMonthlyExcelNumFmt(unit, item, signed),
  })
}

function makeMonthlyRateCell(rawRate, options = {}) {
  const num = toFiniteNumberOrNull(rawRate)
  if (num === null) {
    return makeCell('—', {
      align: 'center',
      color: '94A3B8',
      bold: false,
      bg: options.bg || null,
    })
  }
  const isCompletion = Boolean(options.isCompletion)
  const color = isCompletion
    ? (num >= 1 ? '1D4ED8' : 'B45309')
    : (num > 0 ? 'DC2626' : num < 0 ? '15803D' : '475569')
  return makeCell(num, {
    align: options.align || 'center',
    bold: true,
    color: options.color || color,
    bg: options.bg || null,
    numFmt: isCompletion ? '0.00%' : '+0.00%;-0.00%;0.00%',
  })
}

function makeScopeSubtitle(scopeMeta, parts = []) {
  const cleanParts = [`北部三家口径：${scopeMeta.shortLabel}`, ...parts.filter(Boolean)]
  return cleanParts.join('   |   ')
}

function applyAutoFilter(ws, headerRowIndex, colCount) {
  if (!ws || colCount <= 0 || headerRowIndex < 0) return
  ws['!autofilter'] = {
    ref: XLSX.utils.encode_range({
      s: { r: headerRowIndex, c: 0 },
      e: { r: headerRowIndex, c: colCount - 1 },
    }),
  }
}

function formatMonthDisplay(dateText) {
  const text = String(dateText || '').trim()
  if (!text) return '—'
  const rangeMatch = text.match(/^(\d{4})-(\d{2})(?:-\d{2})?\s*~\s*(\d{4})-(\d{2})(?:-\d{2})?$/)
  if (rangeMatch) {
    return `${rangeMatch[1]}年${Number(rangeMatch[2])}月 ~ ${rangeMatch[3]}年${Number(rangeMatch[4])}月`
  }
  const singleMatch = text.match(/^(\d{4})-(\d{2})(?:-\d{2})?$/)
  if (singleMatch) {
    return `${singleMatch[1]}年${Number(singleMatch[2])}月`
  }
  return text
}

function resolveZeroFilterLabel(mode) {
  if (mode === 'row') return '逐条剔除 0 值'
  if (mode === 'all_months_group') return '全月份均为 0 才剔除'
  return '关闭'
}

function resolveOrderLabel(fields = []) {
  const labelMap = { time: '时间', company: '口径', item: '指标' }
  const labels = (Array.isArray(fields) ? fields : []).map((f) => labelMap[f]).filter(Boolean)
  return labels.length ? labels.join(' → ') : '默认顺序'
}

function buildRowHighlightBg(company) {
  const name = String(company || '').trim()
  if (name === '全口径') return 'F0F9FF'
  if (name === '主城区') return 'F5F3FF'
  return null
}

function buildCompanyCell(company, rowBg) {
  const name = String(company || '—').trim() || '—'
  const isFull = name === '全口径'
  const isMain = name === '主城区'
  return makeCell(name, {
    align: 'left',
    bold: isFull || isMain,
    color: isFull ? '1D4ED8' : isMain ? '5B21B6' : '0F172A',
    bg: rowBg,
  })
}

/**
 * 构建「汇总信息」工作表（统计概览 + 统计口径与筛选条件）。
 */
export function buildSummaryWorksheet(context) {
  const scopeMeta = context.scopeMeta
  const summary = context.summary || {}
  const meta = context.comparisonMeta || {}
  const filterInfo = context.filterSummary || {}
  const exportedAt = context.exportedAt || new Date().toLocaleString('zh-CN')
  const colCount = 2

  const rowSpecs = [
    {
      type: 'banner',
      height: 34,
      mergeFullRow: true,
      cells: [makeCell('📊 月报数据查询汇总信息')],
    },
    {
      type: 'subtitle',
      height: 22,
      mergeFullRow: true,
      cells: [
        makeCell(
          makeScopeSubtitle(scopeMeta, [
            `查询窗口：${meta.currentWindowLabel || '未指定'}`,
            `导出时间：${exportedAt}`,
          ]),
        ),
      ],
    },
    { type: 'blank', height: 8, cells: [] },
  ]

  const overviewRows = [
    [
      makeCell('总记录数', { align: 'left', bold: true, color: '334155', bg: 'F8FAFC' }),
      makeFormattedMetricCell(summary.totalRows ?? 0, '', '', {
        align: 'left',
        numFmt: '#,##0',
        color: '0F172A',
      }),
    ],
    [
      makeCell('数值非空条数', { align: 'left', bold: true, color: '334155', bg: 'FFFFFF' }),
      makeFormattedMetricCell(summary.valueNonNullRows ?? 0, '', '', {
        align: 'left',
        numFmt: '#,##0',
        color: '15803D',
      }),
    ],
    [
      makeCell('数值空值条数', { align: 'left', bold: true, color: '334155', bg: 'F8FAFC' }),
      makeFormattedMetricCell(summary.valueNullRows ?? 0, '', '', {
        align: 'left',
        numFmt: '#,##0',
        color: '64748B',
      }),
    ],
    [
      makeCell('对比分析条目数', { align: 'left', bold: true, color: '334155', bg: 'FFFFFF' }),
      makeFormattedMetricCell((context.comparisonRows || []).length, '', '', {
        align: 'left',
        numFmt: '#,##0',
        color: '1D4ED8',
      }),
    ],
  ]
  appendSectionTable(rowSpecs, '📋 查询结果概览', ['统计项', '统计结果'], overviewRows, {
    headerHeight: 26,
  })

  rowSpecs.push({ type: 'blank', height: 10, cells: [] })

  const selectedCompanies = Array.isArray(filterInfo.companies) && filterInfo.companies.length
    ? filterInfo.companies.join('、')
    : '未指定'
  const selectedItemsCount = Array.isArray(filterInfo.items) ? filterInfo.items.length : 0
  const monthText = filterInfo.dateMonthTo && filterInfo.dateMonthTo !== filterInfo.dateMonthFrom
    ? `${filterInfo.dateMonthFrom || '—'} ~ ${filterInfo.dateMonthTo}`
    : filterInfo.dateMonthFrom || '—'
  const toggleParts = [
    filterInfo.aggregateCompanies ? '已聚合口径' : '逐口径列出',
    filterInfo.penetrateHistory
      ? '向前穿透历史'
      : (filterInfo.aggregateMonths ? '已聚合期间月份' : '逐月列出'),
    `4月5日口径：${filterInfo.useApril5ForCurrent ? '是' : '否'}`,
    `0值过滤：${resolveZeroFilterLabel(filterInfo.zeroFilterMode)}`,
    `供暖电单耗：${filterInfo.excludeEbYjyForHeatingPowerRate ? '全口径分子分母不含主城区电锅炉与研究院，主城区不含主城区电锅炉' : '含主城区电锅炉与研究院'}`,
    `层次顺序：${resolveOrderLabel(filterInfo.orderFields)}`,
  ]

  const configRows = [
    [
      makeCell('北部三家单位口径', { align: 'left', bold: true, color: '334155', bg: scopeMeta.badgeBg }),
      makeCell(scopeMeta.detailLabel, {
        align: 'left',
        bold: true,
        color: scopeMeta.badgeColor,
        bg: scopeMeta.badgeBg,
      }),
    ],
    [
      makeCell('查询月份范围', { align: 'left', bold: true, color: '334155' }),
      makeCell(monthText, { align: 'left', color: '0F172A' }),
    ],
    [
      makeCell('所选口径列表', { align: 'left', bold: true, color: '334155' }),
      makeCell(selectedCompanies, { align: 'left', color: '0F172A' }),
    ],
    [
      makeCell('所选指标数量', { align: 'left', bold: true, color: '334155' }),
      makeCell(`${selectedItemsCount} 项`, { align: 'left', color: '0F172A' }),
    ],
    [
      makeCell('查询窗口', { align: 'left', bold: true, color: '334155' }),
      makeCell(meta.currentWindowLabel || '—', { align: 'left', color: '0F172A' }),
    ],
    [
      makeCell('同比窗口', { align: 'left', bold: true, color: '334155' }),
      makeCell(meta.yoyWindowLabel || '—', { align: 'left', color: '0F172A' }),
    ],
    [
      makeCell('环比窗口', { align: 'left', bold: true, color: '334155' }),
      makeCell(meta.momWindowLabel || '—', { align: 'left', color: '0F172A' }),
    ],
    [
      makeCell('计划窗口', { align: 'left', bold: true, color: '334155' }),
      makeCell(meta.planWindowLabel || '—', { align: 'left', color: '0F172A' }),
    ],
    [
      makeCell('年计划口径', { align: 'left', bold: true, color: '334155' }),
      makeCell(meta.annualPlanWindowLabel || '未启用', { align: 'left', color: '0F172A' }),
    ],
    [
      makeCell('当前图表口径', { align: 'left', bold: true, color: '334155' }),
      makeCell(context.comparisonModeLabel || '同比', { align: 'left', bold: true, color: '1D4ED8' }),
    ],
    [
      makeCell('聚合与过滤配置', { align: 'left', bold: true, color: '334155' }),
      makeCell(toggleParts.join('  |  '), { align: 'left', color: '334155' }),
    ],
    ...(
      [meta.currentValueDateNote, meta.yoyValueDateNote, meta.momValueDateNote].some((x) => String(x || '').trim())
        ? [[
            makeCell('特殊取值日期说明', { align: 'left', bold: true, color: '334155' }),
            makeCell(
              [meta.currentValueDateNote, meta.yoyValueDateNote, meta.momValueDateNote]
                .map((x) => String(x || '').trim())
                .filter(Boolean)
                .join('；'),
              { align: 'left', color: '92400E', bg: 'FFFBEB' },
            ),
          ]]
        : []
    ),
    [
      makeCell('导出时间', { align: 'left', bold: true, color: '334155' }),
      makeCell(exportedAt, { align: 'left', color: '475569' }),
    ],
  ]
  appendSectionTable(rowSpecs, '⚙️ 统计口径与筛选条件', ['配置项', '当前口径说明'], configRows, {
    headerHeight: 26,
  })

  // 自适应调整超长说明行高（如北部三家口径说明、所选口径列表、聚合开关说明）
  const detailColWidth = 76
  rowSpecs.forEach((spec) => {
    if (spec.type !== 'data' || !Array.isArray(spec.cells) || spec.cells.length < 2) return
    const textWidth = calcDisplayWidth(spec.cells[1]?.value ?? '')
    const lines = Math.max(1, Math.ceil(textWidth / (detailColWidth - 4)))
    if (lines > 1) {
      spec.height = Math.max(22, lines * 18 + 8)
    }
  })

  const ws = renderStyledRowsToSheet(rowSpecs, colCount, {
    minCols: 2,
    firstColMinWidth: 22,
    otherColMinWidth: detailColWidth,
  })
  ws['!cols'] = [{ wch: 24 }, { wch: detailColWidth }]
  return ws
}

/**
 * 构建「查询结果」工作表（保留当前维度排列顺序、数值精度与全口径高亮）。
 */
export function buildQueryResultsWorksheet(context) {
  const scopeMeta = context.scopeMeta
  const exportRows = Array.isArray(context.exportRows) ? context.exportRows : []
  const columns = Array.isArray(context.resultColumns) && context.resultColumns.length
    ? context.resultColumns
    : [
        { field: 'time', label: '时间' },
        { field: 'company', label: '口径' },
        { field: 'item', label: '指标名' },
        { field: 'value', label: '值' },
        { field: 'unit', label: '计量单位' },
      ]
  const colCount = columns.length
  const meta = context.comparisonMeta || {}
  const exportedAt = context.exportedAt || new Date().toLocaleString('zh-CN')

  const rowSpecs = [
    {
      type: 'banner',
      height: 34,
      mergeFullRow: true,
      cells: [makeCell('📋 月报数据查询结果明细')],
    },
    {
      type: 'subtitle',
      height: 22,
      mergeFullRow: true,
      cells: [
        makeCell(
          makeScopeSubtitle(scopeMeta, [
            `查询窗口：${meta.currentWindowLabel || '—'}`,
            `共 ${exportRows.length} 条记录`,
            `导出时间：${exportedAt}`,
          ]),
        ),
      ],
    },
    { type: 'blank', height: 8, cells: [] },
  ]

  const dataRows = exportRows.map((row) => {
    const rowBg = buildRowHighlightBg(row?.company)
    return columns.map((col) => {
      if (col.field === 'time') {
        return makeCell(formatMonthDisplay(row?.date || row?.report_month || ''), {
          align: 'center',
          color: '334155',
          bg: rowBg,
        })
      }
      if (col.field === 'company') {
        return buildCompanyCell(row?.company, rowBg)
      }
      if (col.field === 'item') {
        return makeCell(row?.item || '—', {
          align: 'left',
          bold: String(row?.company || '').trim() === '全口径',
          color: '0F172A',
          bg: rowBg,
        })
      }
      if (col.field === 'value') {
        return makeFormattedMetricCell(row?.value, row?.unit, row?.item, {
          bg: rowBg,
          bold: String(row?.company || '').trim() === '全口径',
        })
      }
      if (col.field === 'unit') {
        return makeCell(row?.unit || '—', {
          align: 'center',
          color: '475569',
          bg: rowBg,
        })
      }
      return makeCell('—', { align: 'center', color: '94A3B8', bg: rowBg })
    })
  })

  const headerRowIndex = rowSpecs.length + 1
  appendSectionTable(
    rowSpecs,
    `📄 明细数据列表（${scopeMeta.badgeLabel}）`,
    columns.map((c) => c.label),
    dataRows,
    { headerHeight: 28 },
  )

  const ws = renderStyledRowsToSheet(rowSpecs, colCount, {
    minCols: colCount,
    firstColMinWidth: 14,
    otherColMinWidth: 14,
  })
  ws['!cols'] = columns.map((col, idx) => {
    const existing = ws['!cols']?.[idx]?.wch || 14
    if (col.field === 'item') return { wch: Math.max(26, Math.min(40, existing)) }
    if (col.field === 'company') return { wch: Math.max(15, Math.min(26, existing)) }
    if (col.field === 'time') return { wch: Math.max(16, Math.min(24, existing)) }
    if (col.field === 'value') return { wch: Math.max(16, Math.min(22, existing)) }
    return { wch: Math.max(12, Math.min(18, existing)) }
  })
  applyAutoFilter(ws, headerRowIndex, colCount)
  return ws
}

/**
 * 构建「对比明细」工作表（双层分组表头 + 语义涨跌色 + 原生百分比数值格式）。
 */
export function buildComparisonWorksheet(context) {
  const scopeMeta = context.scopeMeta
  const comparisonRows = Array.isArray(context.comparisonRows) ? context.comparisonRows : []
  const showAnnualPlan = Boolean(context.showAnnualPlanColumns)
  const meta = context.comparisonMeta || {}
  const exportedAt = context.exportedAt || new Date().toLocaleString('zh-CN')

  const headers = [
    '口径',
    '指标',
    '计量单位',
    '本期值',
    '同期值',
    '同比差值',
    '同比差异率',
    '上期值',
    '环比差值',
    '环比差异率',
    '计划值',
    '计划差值',
    '计划差异率',
  ]
  if (showAnnualPlan) {
    headers.push('累计完成值', '年计划值', '年计划完成率')
  }
  const colCount = headers.length

  const groupRowCells = Array.from({ length: colCount }, () => makeCell('', { align: 'center', bold: true }))
  groupRowCells[0] = makeCell('基础信息', { align: 'center', bold: true })
  groupRowCells[3] = makeCell(`本期 (${meta.currentWindowLabel || '当期'})`, { align: 'center', bold: true })
  groupRowCells[4] = makeCell(`同比分析 (${meta.yoyWindowLabel || '同期'})`, { align: 'center', bold: true })
  groupRowCells[7] = makeCell(`环比分析 (${meta.momWindowLabel || '上期'})`, { align: 'center', bold: true })
  groupRowCells[10] = makeCell(`月度计划 (${meta.planWindowLabel || '计划'})`, { align: 'center', bold: true })
  const groupMerges = [
    { startCol: 0, endCol: 2 },
    { startCol: 4, endCol: 6 },
    { startCol: 7, endCol: 9 },
    { startCol: 10, endCol: 12 },
  ]
  if (showAnnualPlan) {
    groupRowCells[13] = makeCell(`年度计划 (${meta.annualPlanWindowLabel || '累计'})`, { align: 'center', bold: true })
    groupMerges.push({ startCol: 13, endCol: 15 })
  }

  const rowSpecs = [
    {
      type: 'banner',
      height: 34,
      mergeFullRow: true,
      cells: [makeCell('📈 月报多维对比明细表')],
    },
    {
      type: 'subtitle',
      height: 22,
      mergeFullRow: true,
      cells: [
        makeCell(
          makeScopeSubtitle(scopeMeta, [
            `查询窗口：${meta.currentWindowLabel || '—'}`,
            `同比窗口：${meta.yoyWindowLabel || '—'}`,
            `共 ${comparisonRows.length} 项`,
            `导出时间：${exportedAt}`,
          ]),
        ),
      ],
    },
    { type: 'blank', height: 8, cells: [] },
    {
      type: 'section',
      height: 24,
      mergeFullRow: true,
      cells: [makeCell(`📊 同比 / 环比 / 计划多维对比矩阵（${scopeMeta.badgeLabel}）`)],
    },
  ]

  const groupHeaderRowIndex = rowSpecs.length
  rowSpecs.push({
    type: 'header',
    height: 24,
    merges: groupMerges,
    cells: groupRowCells,
  })
  const colHeaderRowIndex = rowSpecs.length
  rowSpecs.push({
    type: 'header',
    height: 28,
    cells: headers.map((h) => makeCell(h, { align: 'center', bold: true })),
  })

  comparisonRows.forEach((x, idx) => {
    const rowBg = buildRowHighlightBg(x.company)
    const isFull = String(x.company || '').trim() === '全口径'
    const curr = toFiniteNumberOrNull(x.currentValue)
    const yoy = toFiniteNumberOrNull(x.yoyValue)
    const mom = toFiniteNumberOrNull(x.momValue)
    const plan = toFiniteNumberOrNull(x.planValue)
    const yoyDiff = curr !== null && yoy !== null ? curr - yoy : null
    const momDiff = curr !== null && mom !== null ? curr - mom : null
    const planDiff = curr !== null && plan !== null ? curr - plan : null

    const cells = [
      buildCompanyCell(x.company, rowBg),
      makeCell(x.item || '—', { align: 'left', bold: isFull, color: '0F172A', bg: rowBg }),
      makeCell(x.unit || '—', { align: 'center', color: '475569', bg: rowBg }),
      makeFormattedMetricCell(curr, x.unit, x.item, { bg: rowBg, bold: true, color: '0F172A' }),
      makeFormattedMetricCell(yoy, x.unit, x.item, { bg: rowBg, bold: false, color: '334155' }),
      makeFormattedMetricCell(yoyDiff, x.unit, x.item, {
        bg: rowBg,
        bold: false,
        signed: true,
        semanticSignColor: true,
      }),
      makeMonthlyRateCell(x.yoyRate, { bg: rowBg }),
      makeFormattedMetricCell(mom, x.unit, x.item, { bg: rowBg, bold: false, color: '334155' }),
      makeFormattedMetricCell(momDiff, x.unit, x.item, {
        bg: rowBg,
        bold: false,
        signed: true,
        semanticSignColor: true,
      }),
      makeMonthlyRateCell(x.momRate, { bg: rowBg }),
      makeFormattedMetricCell(plan, x.unit, x.item, { bg: rowBg, bold: false, color: '334155' }),
      makeFormattedMetricCell(planDiff, x.unit, x.item, {
        bg: rowBg,
        bold: false,
        signed: true,
        semanticSignColor: true,
      }),
      makeMonthlyRateCell(x.planRate, { bg: rowBg }),
    ]

    if (showAnnualPlan) {
      cells.push(
        makeFormattedMetricCell(x.annualCompletionValue, x.unit, x.item, { bg: rowBg, bold: true, color: '0F172A' }),
        makeFormattedMetricCell(x.annualPlanValue, x.unit, x.item, { bg: rowBg, bold: false, color: '334155' }),
        makeMonthlyRateCell(x.annualPlanRate, { bg: rowBg, isCompletion: true }),
      )
    }

    rowSpecs.push({
      type: 'data',
      zebraIndex: idx,
      height: 22,
      cells,
    })
  })

  const ws = renderStyledRowsToSheet(rowSpecs, colCount, {
    minCols: colCount,
    firstColMinWidth: 14,
    otherColMinWidth: 13,
  })

  // 将第一层分组表头调整为浅一阶的深石板蓝（334155），与列名行（1E293B）形成高级层次感
  for (let c = 0; c < colCount; c += 1) {
    const ref = XLSX.utils.encode_cell({ r: groupHeaderRowIndex, c })
    if (ws[ref]?.s) {
      ws[ref].s = {
        ...ws[ref].s,
        font: { name: FONT_NAME, sz: 10, bold: true, color: { rgb: 'F8FAFC' } },
        fill: { fgColor: { rgb: '334155' } },
        border: THIN_BORDER,
      }
    }
  }

  ws['!cols'] = headers.map((_, idx) => {
    const existing = ws['!cols']?.[idx]?.wch || 14
    if (idx === 0) return { wch: Math.max(15, Math.min(24, existing)) }
    if (idx === 1) return { wch: Math.max(24, Math.min(36, existing)) }
    if (idx === 2) return { wch: Math.max(11, Math.min(16, existing)) }
    return { wch: Math.max(14, Math.min(20, existing)) }
  })
  applyAutoFilter(ws, colHeaderRowIndex, colCount)
  return ws
}

/**
 * 构建「专业分析」工作表（按分析结论层级着重显示并自适应行高）。
 */
export function buildInsightsWorksheet(context) {
  const scopeMeta = context.scopeMeta
  const insights = Array.isArray(context.analysisInsights) ? context.analysisInsights : []
  const meta = context.comparisonMeta || {}
  const exportedAt = context.exportedAt || new Date().toLocaleString('zh-CN')
  const colCount = 2

  const rowSpecs = [
    {
      type: 'banner',
      height: 34,
      mergeFullRow: true,
      cells: [makeCell('💡 月报专业分析结论')],
    },
    {
      type: 'subtitle',
      height: 22,
      mergeFullRow: true,
      cells: [
        makeCell(
          makeScopeSubtitle(scopeMeta, [
            `查询窗口：${meta.currentWindowLabel || '—'}`,
            `共 ${insights.length} 条结论`,
            `导出时间：${exportedAt}`,
          ]),
        ),
      ],
    },
    { type: 'blank', height: 8, cells: [] },
  ]

  const contentWidth = 104
  const insightRows = insights.map((line, idx) => {
    const text = String(line || '').trim()
    const isLevel1 = /^[一二三四五六七八九十]+、/.test(text)
    const isCompany = /^口径：/.test(text)
    const isItem = /^•/.test(text)
    const bg = isLevel1 ? 'DBEAFE' : isCompany ? 'EFF6FF' : null
    const color = isLevel1 ? '1E3A8A' : isCompany ? '1D4ED8' : isItem ? '0F172A' : '334155'
    const bold = isLevel1 || isCompany || isItem
    return {
      isTotal: false,
      height: Math.max(22, Math.ceil(calcDisplayWidth(text) / (contentWidth - 6)) * 18 + 8),
      cells: [
        makeCell(`要点${idx + 1}`, {
          align: 'center',
          bold: isLevel1 || isCompany,
          color: isLevel1 ? '1E3A8A' : '475569',
          bg: bg || 'F8FAFC',
        }),
        makeCell(text, { align: 'left', bold, color, bg }),
      ],
    }
  })

  const headerRowIndex = rowSpecs.length + 1
  appendSectionTable(
    rowSpecs,
    `📝 自动洞察摘要（${scopeMeta.badgeLabel}）`,
    ['序号', '分析结论'],
    insightRows.map((x) => x.cells),
    { headerHeight: 26 },
  )

  // 回填自适应行高
  const dataStartRow = headerRowIndex + 1
  insightRows.forEach((item, idx) => {
    const targetSpec = rowSpecs[dataStartRow + idx]
    if (targetSpec) targetSpec.height = item.height
  })

  const ws = renderStyledRowsToSheet(rowSpecs, colCount, {
    minCols: 2,
    firstColMinWidth: 14,
    otherColMinWidth: contentWidth,
  })
  ws['!cols'] = [{ wch: 14 }, { wch: contentWidth }]
  applyAutoFilter(ws, headerRowIndex, colCount)
  return ws
}

/**
 * 构建「气温日序同比」工作表（含底部期间平均汇总行）。
 */
export function buildTemperatureDailyWorksheet(context) {
  const scopeMeta = context.scopeMeta
  const dailyRows = Array.isArray(context.temperatureDailyRows) ? context.temperatureDailyRows : []
  const tempSummary = context.temperatureSummary || {}
  const meta = context.comparisonMeta || {}
  const exportedAt = context.exportedAt || new Date().toLocaleString('zh-CN')
  const colCount = 6

  const rowSpecs = [
    {
      type: 'banner',
      height: 34,
      mergeFullRow: true,
      cells: [makeCell('🌡️ 气温日序同比明细表')],
    },
    {
      type: 'subtitle',
      height: 22,
      mergeFullRow: true,
      cells: [
        makeCell(
          makeScopeSubtitle(scopeMeta, [
            `查询窗口：${meta.currentWindowLabel || '—'}`,
            `共 ${dailyRows.length} 天`,
            `导出时间：${exportedAt}`,
          ]),
        ),
      ],
    },
    { type: 'blank', height: 8, cells: [] },
  ]

  const dataRows = dailyRows.map((row) => [
    makeCell(row.currentDate || '—', { align: 'center', color: '334155' }),
    makeFormattedMetricCell(row.currentTemp, '℃', '平均气温', { numFmt: '#,##0.00', color: '0F172A' }),
    makeCell(row.yoyDate || '—', { align: 'center', color: '334155' }),
    makeFormattedMetricCell(row.yoyTemp, '℃', '平均气温', { numFmt: '#,##0.00', bold: false, color: '475569' }),
    makeFormattedMetricCell(row.yoyDiff, '℃', '平均气温', {
      numFmt: '+#,##0.00;-#,##0.00;0.00',
      bold: true,
      semanticSignColor: true,
    }),
    makeMonthlyRateCell(row.yoyRate),
  ])

  dataRows.push({
    isTotal: true,
    cells: [
      makeCell('期间平均', { align: 'center', bold: true, color: '0F172A' }),
      makeFormattedMetricCell(tempSummary.currentAvgTemp, '℃', '平均气温', { numFmt: '#,##0.00' }),
      makeCell('同期平均', { align: 'center', bold: true, color: '334155' }),
      makeFormattedMetricCell(tempSummary.yoyAvgTemp, '℃', '平均气温', { numFmt: '#,##0.00', bold: false }),
      makeFormattedMetricCell(tempSummary.yoyAvgDiff, '℃', '平均气温', {
        numFmt: '+#,##0.00;-#,##0.00;0.00',
        semanticSignColor: true,
      }),
      makeMonthlyRateCell(tempSummary.yoyAvgRate),
    ],
  })

  const headerRowIndex = rowSpecs.length + 1
  appendSectionTable(
    rowSpecs,
    '📅 逐日平均气温同比明细',
    ['本期日期', '本期气温(℃)', '同期日期', '同期气温(℃)', '同比差值(℃)', '同比差异率'],
    dataRows,
    { headerHeight: 28 },
  )

  const ws = renderStyledRowsToSheet(rowSpecs, colCount, {
    minCols: colCount,
    firstColMinWidth: 16,
    otherColMinWidth: 15,
  })
  ws['!cols'] = [{ wch: 16 }, { wch: 15 }, { wch: 16 }, { wch: 15 }, { wch: 15 }, { wch: 15 }]
  applyAutoFilter(ws, headerRowIndex, colCount)
  return ws
}

/**
 * 构建「气温汇总」工作表。
 */
export function buildTemperatureSummaryWorksheet(context) {
  const scopeMeta = context.scopeMeta
  const tempSummary = context.temperatureSummary || {}
  const meta = context.comparisonMeta || {}
  const exportedAt = context.exportedAt || new Date().toLocaleString('zh-CN')
  const colCount = 2

  const rowSpecs = [
    {
      type: 'banner',
      height: 34,
      mergeFullRow: true,
      cells: [makeCell('🌡️ 气温期间同比汇总')],
    },
    {
      type: 'subtitle',
      height: 22,
      mergeFullRow: true,
      cells: [
        makeCell(
          makeScopeSubtitle(scopeMeta, [
            `查询窗口：${meta.currentWindowLabel || '—'}`,
            `导出时间：${exportedAt}`,
          ]),
        ),
      ],
    },
    { type: 'blank', height: 8, cells: [] },
  ]

  const summaryRows = [
    [
      makeCell('本期平均气温 (℃)', { align: 'left', bold: true, color: '334155' }),
      makeFormattedMetricCell(tempSummary.currentAvgTemp, '℃', '平均气温', {
        align: 'left',
        numFmt: '#,##0.00',
      }),
    ],
    [
      makeCell('同期平均气温 (℃)', { align: 'left', bold: true, color: '334155' }),
      makeFormattedMetricCell(tempSummary.yoyAvgTemp, '℃', '平均气温', {
        align: 'left',
        numFmt: '#,##0.00',
        bold: false,
        color: '334155',
      }),
    ],
    [
      makeCell('同比差值 (℃)', { align: 'left', bold: true, color: '334155' }),
      makeFormattedMetricCell(tempSummary.yoyAvgDiff, '℃', '平均气温', {
        align: 'left',
        numFmt: '+#,##0.00;-#,##0.00;0.00',
        semanticSignColor: true,
      }),
    ],
    [
      makeCell('同比差异率', { align: 'left', bold: true, color: '334155' }),
      makeMonthlyRateCell(tempSummary.yoyAvgRate, { align: 'left' }),
    ],
  ]

  appendSectionTable(rowSpecs, '📊 期间均温对比概览', ['指标项', '数值'], summaryRows, {
    headerHeight: 26,
  })

  // 修复汇总页表最后一列左侧对齐体验
  rowSpecs.forEach((spec) => {
    if (spec.type === 'data' && spec.cells?.[1]) {
      const refCell = spec.cells[1]
      refCell.align = 'left'
    }
  })

  const ws = renderStyledRowsToSheet(rowSpecs, colCount, {
    minCols: 2,
    firstColMinWidth: 22,
    otherColMinWidth: 28,
  })
  ws['!cols'] = [{ wch: 24 }, { wch: 30 }]
  return ws
}

/**
 * 构建月报查询工具完整的样式化多 Sheet Workbook 与导出文件名。
 */
export function buildQueryToolWorkbook(context = {}) {
  const scopeMeta = resolveNorthThreeScopeMeta(context.northThreeScope)
  const exportedAt = context.exportedAt || new Date().toLocaleString('zh-CN')
  const normalizedContext = {
    ...context,
    scopeMeta,
    exportedAt,
  }

  const wb = XLSX.utils.book_new()
  const usedNames = new Set()

  const summarySheet = buildSummaryWorksheet(normalizedContext)
  XLSX.utils.book_append_sheet(wb, summarySheet, resolveSheetName('汇总信息', usedNames))

  const resultSheet = buildQueryResultsWorksheet(normalizedContext)
  XLSX.utils.book_append_sheet(wb, resultSheet, resolveSheetName('查询结果', usedNames))

  if (Array.isArray(normalizedContext.comparisonRows) && normalizedContext.comparisonRows.length > 0) {
    const compareSheet = buildComparisonWorksheet(normalizedContext)
    XLSX.utils.book_append_sheet(wb, compareSheet, resolveSheetName('对比明细', usedNames))
  }

  if (Array.isArray(normalizedContext.analysisInsights) && normalizedContext.analysisInsights.length > 0) {
    const insightSheet = buildInsightsWorksheet(normalizedContext)
    XLSX.utils.book_append_sheet(wb, insightSheet, resolveSheetName('专业分析', usedNames))
  }

  if (Array.isArray(normalizedContext.temperatureDailyRows) && normalizedContext.temperatureDailyRows.length > 0) {
    const tempDailySheet = buildTemperatureDailyWorksheet(normalizedContext)
    XLSX.utils.book_append_sheet(wb, tempDailySheet, resolveSheetName('气温日序同比', usedNames))

    const tempSummarySheet = buildTemperatureSummaryWorksheet(normalizedContext)
    XLSX.utils.book_append_sheet(wb, tempSummarySheet, resolveSheetName('气温汇总', usedNames))
  }

  const monthTag = String(context.monthTag || 'unknown').trim() || 'unknown'
  const filename = `月报查询分析_${monthTag}_${scopeMeta.fileTag}.xlsx`

  return { wb, filename, scopeMeta }
}

/**
 * 构建并触发浏览器下载样式化月报查询分析 Excel 文件。
 */
export function exportQueryToolExcel(context = {}) {
  const { wb, filename, scopeMeta } = buildQueryToolWorkbook(context)
  XLSX.writeFile(wb, filename)
  return { filename, scopeMeta }
}
