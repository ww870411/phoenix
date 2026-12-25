import { test } from 'node:test'
import assert from 'node:assert/strict'
import { readFileSync } from 'node:fs'
import {
  hasEfficiencyPeerAllowed,
  isEfficiencyPeerAllowed,
  writeEfficiencyCells,
} from './efficiencyFill.js'

const config = JSON.parse(
  readFileSync(
    new URL('../../../../../backend_data/projects/daily_report_25_26/config/数据结构_基本指标表.json', import.meta.url),
    'utf8',
  ),
)

function buildSheetState(sheetKey, bizDate = '2026-12-01', peerDate = '2025-12-01') {
  const tpl = config[sheetKey]
  const baseCols = [...tpl['列名']]
  const cols = baseCols.map(name => String(name).replace('(本期日)', bizDate).replace('(同期日)', peerDate))
  const rows = structuredClone(tpl['数据'])
  const source = rows.map(row => Object.fromEntries(cols.map((_, i) => [`c${i}`, row[i] ?? ''])))
  const isPeer = (idx, tableCols, rawCols) => {
    if (Array.isArray(rawCols) && String(rawCols[idx] ?? '').includes('同期')) return true
    return String(tableCols[idx] ?? '').includes(peerDate)
  }
  return { baseCols, cols, rows, source, bizDate, isPeer }
}

test('三张表白名单新增指标允许同时回填本期与同期值', () => {
  const cases = [
    [
      'BeiHai_co_generation_Sheet',
      [
        { row_label: '首站供热量', value: 14850 },
        { row_label: '首站供热量', period: 'peer', value: 23173 },
      ],
      [['首站供热量', '14850', '23173']],
    ],
    [
      'BeiHai_water_boiler_Sheet',
      [
        { row_label: '供热量', value: 9206 },
        { row_label: '首站供热量', value: 9206 },
        { row_label: '首站供热量', period: 'peer', value: 11068 },
      ],
      [['首站供热量', '9206', '11068']],
    ],
    [
      'XiangHai_Sheet',
      [
        { row_label: '首站供热量', value: 11152 },
        { row_label: '首站供热量', period: 'peer', value: 14704 },
        { row_label: '低真空供热量', value: 4344 },
        { row_label: '低真空供热量', period: 'peer', value: 7423 },
      ],
      [
        ['首站供热量', '11152', '14704'],
        ['低真空供热量', '4344', '7423'],
      ],
    ],
    [
      'GongRe_Sheet',
      [
        { row_label: '汽网网损量', value: 458.3807 },
        { row_label: '汽网网损量', period: 'peer', value: 651.6906 },
        { row_label: '高温水网网损量', value: 2961.324 },
        { row_label: '高温水网网损量', period: 'peer', value: 7271.138 },
        { row_label: '低温水网网损量', value: 216 },
        { row_label: '低温水网网损量', period: 'peer', value: -1572 },
      ],
      [
        ['汽网网损量', '458.3807', '651.6906'],
        ['高温水网网损量', '2961.324', '7271.138'],
        ['低温水网网损量', '216', '-1572'],
      ],
    ],
  ]

  for (const [sheetKey, cells, expected] of cases) {
    assert.equal(hasEfficiencyPeerAllowed(sheetKey), true)
    const state = buildSheetState(sheetKey)
    const written = writeEfficiencyCells({
      sheetKey,
      cells,
      source: state.source,
      tableRows: state.rows,
      cols: state.cols,
      baseCols: state.baseCols,
      bizDate: state.bizDate,
      isPeerColumn: state.isPeer,
    })
    assert.equal(written, cells.length)
    for (const [label, expCur, expPeer] of expected) {
      const idx = state.rows.findIndex(r => r[0] === label)
      assert.equal(state.source[idx].c2, expCur)
      assert.equal(state.source[idx].c3, expPeer)
      assert.equal(state.rows[idx][2], expCur)
      assert.equal(state.rows[idx][3], expPeer)
    }
  }
})

test('非白名单指标与非白名单表严格拒写同期列', () => {
  assert.equal(hasEfficiencyPeerAllowed('BeiHai_gas_boiler_Sheet'), false)
  assert.equal(isEfficiencyPeerAllowed('BeiHai_co_generation_Sheet', '发电量'), false)
  assert.equal(isEfficiencyPeerAllowed('BeiHai_water_boiler_Sheet', '供热量'), false)

  const coGen = buildSheetState('BeiHai_co_generation_Sheet')
  const written = writeEfficiencyCells({
    sheetKey: 'BeiHai_co_generation_Sheet',
    cells: [
      { row_label: '发电量', value: 100 },
      { row_label: '发电量', period: 'peer', value: 999 },
    ],
    source: coGen.source,
    tableRows: coGen.rows,
    cols: coGen.cols,
    baseCols: coGen.baseCols,
    bizDate: coGen.bizDate,
    isPeerColumn: coGen.isPeer,
  })
  assert.equal(written, 1)
  assert.equal(coGen.source[0].c2, '100')
  assert.equal(coGen.source[0].c3, '')

  const water = buildSheetState('BeiHai_water_boiler_Sheet')
  const waterWritten = writeEfficiencyCells({
    sheetKey: 'BeiHai_water_boiler_Sheet',
    cells: [{ row_label: '供热量', period: 'peer', value: 500 }],
    source: water.source,
    tableRows: water.rows,
    cols: water.cols,
    baseCols: water.baseCols,
    bizDate: water.bizDate,
    isPeerColumn: water.isPeer,
  })
  assert.equal(waterWritten, 0)

  const gas = buildSheetState('BeiHai_gas_boiler_Sheet')
  const gasWritten = writeEfficiencyCells({
    sheetKey: 'BeiHai_gas_boiler_Sheet',
    cells: [{ row_label: '首站供热量', period: 'peer', value: 500 }],
    source: gas.source,
    tableRows: gas.rows,
    cols: gas.cols,
    baseCols: gas.baseCols,
    bizDate: gas.bizDate,
    isPeerColumn: gas.isPeer,
  })
  assert.equal(gasWritten, 0)
})

test('供热分中心子表本期回填正常且拒绝同期写入', () => {
  const state = buildSheetState('GongRe_branches_detail_Sheet')
  const written = writeEfficiencyCells({
    sheetKey: 'GongRe_branches_detail_Sheet',
    cells: [
      { row_label: '其中：换热站补水量', sub_label: '华乐中心', col_index: 3, value: 120 },
      { row_label: '其中：换热站补水量', sub_label: '华乐中心', period: 'peer', value: 888 },
    ],
    source: state.source,
    tableRows: state.rows,
    cols: state.cols,
    baseCols: state.baseCols,
    bizDate: state.bizDate,
    isPeerColumn: state.isPeer,
  })
  assert.equal(written, 1)
  const idx = state.rows.findIndex(r => r[0] === '其中：换热站补水量' && r[1] === '华乐中心')
  assert.equal(state.source[idx].c3, '120')
  assert.equal(state.source[idx].c4, '')
})
