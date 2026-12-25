// 仅限以下新增指标允许在导入能效报表与普通填报中同时写入同期值（须与后端 PEER_EDITABLE_EFFICIENCY_ITEMS 保持一致）。
export const PEER_EDITABLE_EFFICIENCY_LABELS = Object.freeze({
  BeiHai_co_generation_Sheet: Object.freeze(['首站供热量']),
  BeiHai_water_boiler_Sheet: Object.freeze(['首站供热量']),
  XiangHai_Sheet: Object.freeze(['首站供热量', '低真空供热量']),
  GongRe_Sheet: Object.freeze(['汽网网损量', '高温水网网损量', '低温水网网损量']),
})

export function hasEfficiencyPeerAllowed(sheetKey) {
  return Array.isArray(PEER_EDITABLE_EFFICIENCY_LABELS[String(sheetKey || '').trim()])
}

export function isEfficiencyPeerAllowed(sheetKey, rowLabel) {
  const allowed = PEER_EDITABLE_EFFICIENCY_LABELS[String(sheetKey || '').trim()]
  if (!Array.isArray(allowed)) return false
  return allowed.includes(String(rowLabel ?? '').trim())
}

function resolveCurrentColumn(cols, baseCols, bizDate, isPeerColumn) {
  const base = Array.isArray(baseCols) ? baseCols : []
  const idx = base.findIndex(name => String(name).includes('本期'))
  const target = idx >= 0 ? idx : cols.findIndex(name => String(name).includes('本期') || name === bizDate)
  if (target < 0 || target >= cols.length) return -1
  if (typeof isPeerColumn === 'function' && isPeerColumn(target, cols, baseCols)) return -1
  return target
}

function resolvePeerColumn(cols, baseCols, isPeerColumn) {
  const base = Array.isArray(baseCols) ? baseCols : []
  let target = base.findIndex(name => String(name).includes('同期'))
  if (target < 0 && typeof isPeerColumn === 'function') {
    target = cols.findIndex((_, idx) => isPeerColumn(idx, cols, baseCols))
  }
  if (target < 0 || target >= cols.length) return -1
  if (typeof isPeerColumn === 'function' && !isPeerColumn(target, cols, baseCols)) return -1
  return target
}

/**
 * 将后端解析出的能效指标单元格写入表格缓存。
 * 本期项仅写入本期列；同期项（period === 'peer'）仅对白名单指标写入同期列。
 */
export function writeEfficiencyCells({
  sheetKey,
  cells,
  source,
  tableRows,
  cols,
  baseCols,
  bizDate,
  isPeerColumn,
}) {
  if (!Array.isArray(cells) || !Array.isArray(source) || !Array.isArray(tableRows) || !Array.isArray(cols)) {
    return 0
  }
  const currentTarget = resolveCurrentColumn(cols, baseCols, bizDate, isPeerColumn)
  const peerTarget = resolvePeerColumn(cols, baseCols, isPeerColumn)

  let written = 0
  for (const cell of cells) {
    if (!Number.isFinite(cell?.value)) continue
    const label = String(cell.row_label || '').trim()
    const sub = String(cell.sub_label || '').trim()
    if (!label) continue

    const isPeer = cell.period === 'peer'
    let target = -1
    if (isPeer) {
      if (!isEfficiencyPeerAllowed(sheetKey, label) || sub) continue
      target = peerTarget
    } else {
      target = currentTarget
    }
    if (target < 0 || (cell.col_index != null && cell.col_index !== target)) continue

    const index = source.findIndex(row => String(row.c0 ?? '').trim() === label &&
      (!sub || String(row.c1 ?? '').trim() === sub))
    if (index < 0 || !tableRows[index]) continue

    const value = String(cell.value)
    source[index][`c${target}`] = value
    tableRows[index][target] = value
    written++
  }
  return written
}
