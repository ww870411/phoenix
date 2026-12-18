import assert from 'node:assert/strict'
import { readFileSync } from 'node:fs'
import test from 'node:test'

// 直接运行组件内的导出函数，校验协议和资源清理；真实排版需浏览器验收。
const source = readFileSync(new URL('../src/projects/daily_report_25_26/pages/DisplayRuntimeView.vue', import.meta.url), 'utf8')
function section(start, end) {
  const a = source.indexOf(start)
  const b = source.indexOf(end, a + start.length)
  assert.ok(a >= 0 && b > a, `导出函数边界缺失：${start}`)
  return source.slice(a, b)
}
const code = section('function escapeHtml(', 'function downloadCanvasAsPng(')
  + section('async function captureWorksheetToPng(', 'async function prepareExportWorkbook(')
const syncCode = section('function trimExportWorksheet(', 'async function prepareExportWorkbook(')
  + section('function beautifyWorksheet(', 'const isCapturing = ref(false)')
const XLSX = { utils: {
  decode_range: () => ({ s: { r: 0, c: 0 }, e: { r: 2, c: 3 } }),
  encode_cell: ({ r, c }) => `${String.fromCharCode(65 + c)}${r + 1}`,
} }
const ws = {
  '!ref': 'A1:D3', '!cols': [{ wch: 28 }, { wch: 12 }, { wch: 12 }, { wch: 12 }],
  '!merges': [{ s: { r: 1, c: 0 }, e: { r: 1, c: 1 } }],
  A2: { t: 's', v: '长指标名称\n第二行说明' }, C2: { t: 'n', v: 12345678.9 },
  A3: { t: 's', v: '<经营单位>' },
}
function createExport(document, download, window) {
  return new Function('XLSX', 'document', 'downloadCanvasAsPng', 'window',
    `${code}; return { buildHtmlForWorksheet, captureWorksheetToPng };`)(XLSX, document, download, window)
}

test('截图 HTML 固定 1600px，保留列宽比例、合并和数字格式', () => {
  const { buildHtmlForWorksheet } = createExport({ createElement: () => ({}) }, () => {}, { innerWidth: 375 })
  const html = buildHtmlForWorksheet(ws, '日报', '2026-10-30')
  assert.match(html, /width:1600px;min-width:1600px;max-width:none/)
  assert.match(html, /table-layout:fixed/)
  const widths = [...html.matchAll(/<col style="width:([\d.]+)%;/g)].map(m => Number(m[1]))
  assert.equal(widths.length, 4)
  assert.ok(Math.abs(widths.reduce((a, b) => a + b, 0) - 100) < 0.00001)
  assert.ok(Math.abs(widths[0] / widths[1] - 28 / 12) < 0.00001)
  assert.match(html, /colspan="2"/)
  assert.match(html, /长指标名称<br\/>第二行说明/)
  assert.match(html, /white-space:nowrap;word-break:normal;[^>]*>12,345,678\.90/)
  assert.match(html, /&lt;经营单位&gt;/)
})

test('超长数值和字符串形式的数字会扩宽各自列，截图宽度随之增长', () => {
  const { buildHtmlForWorksheet } = createExport({ createElement: () => ({}) }, () => {}, { innerWidth: 375 })
  const longNumber = '1234567890'.repeat(45)
  const html = buildHtmlForWorksheet({ ...ws, C2: { t: 'n', v: 1, w: longNumber }, D3: { t: 's', v: longNumber } }, '日报', '')
  const cardWidth = Number(html.match(/table-screenshot-card" style="width:(\d+)px/)[1])
  const widths = [...html.matchAll(/<col style="width:([\d.]+)%;/g)].map(m => Number(m[1]))
  assert.ok(cardWidth > 1600)
  for (const column of [2, 3]) assert.ok((cardWidth - 60) * widths[column] / 100 >= longNumber.length * 12 * 0.8 + 21)
})

test('字符串百分比连同空格和全角百分号保持在同一行', () => {
  const { buildHtmlForWorksheet } = createExport({ createElement: () => ({}) }, () => {}, { innerWidth: 375 })
  const html = buildHtmlForWorksheet({ ...ws, C2: { t: 's', v: '-123.45\n%' }, D3: { t: 's', v: '88.12 ％' } }, '第三张表', '')
  assert.match(html, /white-space:nowrap;word-break:normal;[^>]*>-123\.45 %<\/td>/)
  assert.match(html, /white-space:nowrap;word-break:normal;[^>]*>88\.12 ％<\/td>/)
})

for (const viewport of [{ width: 375, height: 812, dpr: 3 }, { width: 1920, height: 1080, dpr: 1 }]) {
  test(`视口 ${viewport.width}px：截图尺寸独立于窗口并等待字体、清理容器`, async () => {
    const children = []
    let fontsReady = false
    const card = { scrollHeight: 1420, getBoundingClientRect: () => ({ width: 1600, height: 1419.5 }) }
    const document = {
      fonts: { ready: Promise.resolve().then(() => { fontsReady = true }) },
      body: {
        appendChild(node) { node.parentNode = this; children.push(node) },
        removeChild(node) { children.splice(children.indexOf(node), 1); node.parentNode = null },
      },
      createElement: () => ({ style: {}, querySelector: () => card }),
    }
    const downloads = []
    const { captureWorksheetToPng } = createExport(document,
      async (canvas, name) => downloads.push({ canvas, name }),
      { innerWidth: viewport.width, innerHeight: viewport.height, devicePixelRatio: viewport.dpr })
    const canvas = { width: 3200, height: 2840 }
    const render = async (element, options) => {
      assert.equal(fontsReady, true)
      assert.equal(element, card)
      assert.equal(children[0].style.width, '1600px')
      assert.deepEqual(
        [options.width, options.height, options.windowWidth, options.windowHeight, options.scale],
        [1600, 1420, 1600, 1420, 2],
      )
      return canvas
    }
    await captureWorksheetToPng(ws, '日报', '2026-10-30', render)
    assert.deepEqual(downloads, [{ canvas, name: '日报_2026-10-30.png' }])
    assert.equal(children.length, 0)
    await assert.rejects(captureWorksheetToPng(ws, '日报', '', async () => { throw new Error('模拟渲染失败') }), /模拟渲染失败/)
    assert.equal(children.length, 0)
  })
}

test('可比模式下表1与表2导出同步裁剪行列并移除北部三家单位', async () => {
  const realXlsxMod = await import('xlsx-js-style')
  const RealXLSX = realXlsxMod.default || realXlsxMod
  const templateBuf = readFileSync(new URL('../public/25-26生产日报标准模板.xlsx', import.meta.url))
  const wb = RealXLSX.read(templateBuf, { type: 'buffer', cellStyles: true })

  const {
    trimExportWorksheet,
    syncExportRowLabels,
    syncExportGroupedColumnMerges,
    syncExportSeasonHeaders,
    syncExportCrosstabHeaders,
    beautifyWorksheet,
    buildHtmlForWorksheet,
  } = new Function('XLSX', 'document',
    `${code}\n${syncCode}; return { trimExportWorksheet, syncExportRowLabels, syncExportGroupedColumnMerges, syncExportSeasonHeaders, syncExportCrosstabHeaders, beautifyWorksheet, buildHtmlForWorksheet };`)(
    RealXLSX,
    { createElement: () => ({}) },
  )

  // 1) 表1：可比模式仅剩 集团全口径(11) + 主城区(10) + 庄河环海(11) + 研究院(8) = 40 行
  const ws1 = wb.Sheets['展示表1.集团全口径汇总表']
  const unitCounts = [
    ['集团全口径', 11],
    ['主城区', 10],
    ['庄河环海', 11],
    ['研究院', 8],
  ]
  const rows1 = []
  for (const [unit, count] of unitCounts) {
    for (let i = 0; i < count; i++) {
      rows1.push([unit, `${unit}指标${i + 1}`, '万元', 100 + i, 90 + i, '11.11%', 200, 180, '11.11%', 300, 270, '11.11%'])
    }
  }
  const cols1 = ['经营单位', '项目', '计量单位', '2026-12-16', '2025-12-16', '日差异', '2026-12', '2025-12', '月差异', '26-27', '25-26', '供暖期差异']
  RealXLSX.utils.sheet_add_aoa(ws1, rows1.map(r => r.slice(3)), { origin: 'D3' })
  const lastRow1 = 2 + rows1.length
  trimExportWorksheet(ws1, lastRow1)
  syncExportRowLabels(ws1, rows1, 3, [0, 1, 2], lastRow1)
  syncExportGroupedColumnMerges(ws1, rows1, 3, 0, lastRow1)
  syncExportSeasonHeaders(ws1, cols1, [9, 10])
  beautifyWorksheet(ws1, {
    headerStartRow: 1,
    headerEndRow: 1,
    dataStartRow: 2,
    unitCol: 0,
    itemCol: 1,
    measureCol: 2,
    dataStartCol: 3,
    bizDateStr: '2026-12-16',
  })

  const range1 = RealXLSX.utils.decode_range(ws1['!ref'])
  assert.equal(range1.e.r, 41)
  assert.deepEqual(
    ws1['!merges'].filter(m => m.s.c === 0).map(m => [m.s.r, m.e.r]),
    [[2, 12], [13, 22], [23, 33], [34, 41]],
  )
  const html1 = buildHtmlForWorksheet(ws1, '1.集团全口径汇总表', '2026-12-16')
  assert.doesNotMatch(html1, /金州|北方|金普/)
  assert.match(html1, /集团全口径/)
  assert.match(html1, /庄河环海/)
  assert.match(html1, /研究院/)

  // 2) 表2：可比模式列从 23 列缩减至 14 列（仅集团全口径、主城区、庄河环海、研究院）
  const ws2 = wb.Sheets['展示表2.分析简报']
  const rows2 = Array.from({ length: 34 }, (_, i) => [
    `指标${i + 1}`, '万元',
    1, 2, '10%',
    3, 4, '20%',
    5, 6, '30%',
    7, 8, '40%',
  ])
  const res2 = {
    columns: [
      '项目', '计量单位',
      '集团全口径\n2026-12-16', '集团全口径\n2025-12-16', '集团全口径\n日差异',
      '主城区\n2026-12-16', '主城区\n2025-12-16', '主城区\n日差异',
      '庄河环海\n2026-12-16', '庄河环海\n2025-12-16', '庄河环海\n日差异',
      '研究院\n2026-12-16', '研究院\n2025-12-16', '研究院\n日差异',
    ],
    column_headers: [
      ['项目', '计量单位', '集团全口径', '集团全口径', '集团全口径', '主城区', '主城区', '主城区', '庄河环海', '庄河环海', '庄河环海', '研究院', '研究院', '研究院'],
      ['', '', '2026-12-16', '2025-12-16', '日差异', '2026-12-16', '2025-12-16', '日差异', '2026-12-16', '2025-12-16', '日差异', '2026-12-16', '2025-12-16', '日差异'],
    ],
    column_groups: [
      { start: 0, span: 1, title: '项目' },
      { start: 1, span: 1, title: '计量单位' },
      { start: 2, span: 3, title: '集团全口径' },
      { start: 5, span: 3, title: '主城区' },
      { start: 8, span: 3, title: '庄河环海' },
      { start: 11, span: 3, title: '研究院' },
    ],
    rows: rows2,
  }
  RealXLSX.utils.sheet_add_aoa(ws2, rows2.map(r => r.slice(2)), { origin: 'C4' })
  trimExportWorksheet(ws2, 36)
  syncExportRowLabels(ws2, rows2, 4, [0, 1], 36)
  syncExportCrosstabHeaders(ws2, res2, { titleRow: 0, headerStartRow: 1, headerEndRow: 2 })
  beautifyWorksheet(ws2, {
    headerStartRow: 1,
    headerEndRow: 2,
    dataStartRow: 3,
    unitCol: -1,
    itemCol: 0,
    measureCol: 1,
    dataStartCol: 2,
    bizDateStr: '2026-12-16',
  })

  const range2 = RealXLSX.utils.decode_range(ws2['!ref'])
  assert.equal(range2.e.c, 13)
  assert.equal(range2.e.r, 35)
  const html2 = buildHtmlForWorksheet(ws2, '2.分析简报', '2026-12-16')
  assert.doesNotMatch(html2, /金州|北方|金普/)
  assert.match(html2, /庄河环海/)
  assert.match(html2, /研究院/)
  assert.equal((html2.match(/<col style=/g) || []).length, 14)
})
