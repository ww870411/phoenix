const rawBase =
  typeof import.meta !== 'undefined' && import.meta.env && import.meta.env.VITE_API_BASE
    ? import.meta.env.VITE_API_BASE
    : ''

function shouldPreferSameOriginProxy(base) {
  if (!base || typeof window === 'undefined') return false
  const origin = String(window.location?.origin || '')
  const isLocalFrontend = /^https?:\/\/(localhost|127\.0\.0\.1)(:\d+)?$/i.test(origin)
  if (!isLocalFrontend) return false
  return /^https?:\/\/(localhost|127\.0\.0\.1)(:\d+)?(\/api(\/v1)?)?$/i.test(base)
}

// 兼容 VITE_API_BASE 未包含 /api/v1 的情况：自动补全标准前缀
const API_BASE = (() => {
  const base = rawBase ? String(rawBase).replace(/\/$/, '') : ''
  if (!base) return '/api/v1'
  const normalizedBase = /(\/api)(\/|$)/.test(base) ? base : `${base}/api/v1`
  // 本机开发优先同源 /api 代理，规避 localhost:5173 -> 127.0.0.1:8001 的 CORS 问题。
  if (shouldPreferSameOriginProxy(normalizedBase)) return '/api/v1'
  return normalizedBase
})()

const JSON_HEADERS = { 'Content-Type': 'application/json' }

let authToken = null
let cachedProjects = null
let cachedProjectsToken = null

function attachAuthHeaders(baseHeaders = {}, skipAuth = false) {
  const headers = { ...(baseHeaders || {}) }
  if (!skipAuth) {
    let tokenToUse = authToken
    if (!tokenToUse && typeof window !== 'undefined') {
      try {
        const rawState = localStorage.getItem('phoenix_auth_state') || sessionStorage.getItem('phoenix_auth_state')
        if (rawState) {
          const parsed = JSON.parse(rawState)
          if (parsed && parsed.token) {
            tokenToUse = parsed.token
            setAuthToken(parsed.token)
          }
        }
      } catch (e) {}
    }
    if (tokenToUse) {
      headers.Authorization = `Bearer ${tokenToUse}`
    }
  }
  return headers
}

export function setAuthToken(token) {
  const normalized = token || null
  const changed = normalized !== authToken
  authToken = normalized
  if (changed) {
    resetProjectCache()
  }
}

export function getAuthToken() {
  return authToken
}

export const AUTH_EXPIRED_EVENT = 'phoenix-auth-expired'

export function clearAuthToken() {
  authToken = null
  resetProjectCache()
}

function notifyAuthExpired() {
  if (typeof window === 'undefined') return
  window.dispatchEvent(new CustomEvent(AUTH_EXPIRED_EVENT))
}

async function authAwareFetch(url, options = {}, config = {}) {
  const { skipUnauthorizedHandling = false } = config
  const response = await globalThis.fetch(url, options)
  if (!skipUnauthorizedHandling && response.status === 401) {
    clearAuthToken()
    notifyAuthExpired()
  }
  return response
}

async function ensureSuperResponseOk(response, fallbackMessage) {
  if (response.ok) return
  const message = await response.text()
  throw new Error(message || fallbackMessage)
}

async function parseErrorDetail(response, fallbackMessage) {
  try {
    const data = await response.json()
    if (data && data.detail) {
      if (typeof data.detail === 'string') return data.detail
      if (Array.isArray(data.detail)) {
        return data.detail.map(err => err.msg || JSON.stringify(err)).join(', ')
      }
      return JSON.stringify(data.detail)
    }
    if (data && data.message) return data.message
  } catch (e) {
    // ignore
  }
  try {
    const text = await response.text()
    if (text) return text
  } catch (e) {
    // ignore
  }
  return response.statusText || fallbackMessage
}

const normalized = (path) => `${API_BASE}${path}`

const projectPath = (projectKey) => normalized(`/projects/${encodeURIComponent(projectKey)}`)

export async function dataCorrectionRequest(path = '', { method = 'GET', body } = {}) {
  const response = await authAwareFetch(`${projectPath('daily_report_25_26')}/data-corrections${path}`, {
    method, headers: attachAuthHeaders(JSON_HEADERS),
    ...(body === undefined ? {} : { body: JSON.stringify(body) }),
  })
  if (!response.ok) throw new Error(await parseErrorDetail(response, '数据修正操作失败'))
  return response.json()
}

export async function fetchDailyBrief(showDate = '', { signal } = {}) {
  const query = showDate ? `?${new URLSearchParams({ show_date: showDate })}` : ''
  const response = await authAwareFetch(`${projectPath('daily_report_25_26')}/daily-brief${query}`, {
    headers: attachAuthHeaders(), signal,
  })
  if (!response.ok) throw new Error(await parseErrorDetail(response, '读取每日简报失败'))
  return response.json()
}

export async function fetchPeriodReport(params = {}, { signal } = {}) {
  const query = new URLSearchParams(params)
  const response = await authAwareFetch(`${projectPath('daily_report_25_26')}/period-report?${query}`, {
    headers: attachAuthHeaders(), signal,
  })
  if (!response.ok) throw new Error(await parseErrorDetail(response, '生成生产运行汇报失败'))
  return response.json()
}

export async function fetchPeriodReportFiles({ signal } = {}) {
  const response = await authAwareFetch(`${projectPath('daily_report_25_26')}/period-report/files`, {
    headers: attachAuthHeaders(), signal,
  })
  if (!response.ok) throw new Error(await parseErrorDetail(response, '获取汇报文件列表失败'))
  return response.json()
}

export async function savePeriodReportHtml({ filename, content }, { signal } = {}) {
  const response = await authAwareFetch(`${projectPath('daily_report_25_26')}/period-report/files/save`, {
    method: 'POST',
    headers: attachAuthHeaders(JSON_HEADERS),
    body: JSON.stringify({ filename, content }),
    signal,
  })
  if (!response.ok) throw new Error(await parseErrorDetail(response, '保存汇报 HTML 文件失败'))
  return response.json()
}

export async function uploadPeriodReportFile(file, { signal } = {}) {
  const formData = new FormData()
  formData.append('file', file)
  const response = await authAwareFetch(`${projectPath('daily_report_25_26')}/period-report/files/upload`, {
    method: 'POST',
    headers: attachAuthHeaders(),
    body: formData,
    signal,
  })
  if (!response.ok) throw new Error(await parseErrorDetail(response, '上传汇报 HTML 文件失败'))
  return response.json()
}

export async function fetchPeriodReportContent(relPath, { signal } = {}) {
  const query = new URLSearchParams({ path: relPath })
  const response = await authAwareFetch(`${projectPath('daily_report_25_26')}/period-report/files/content?${query}`, {
    headers: attachAuthHeaders(), signal,
  })
  if (!response.ok) throw new Error(await parseErrorDetail(response, '读取汇报 HTML 内容失败'))
  return response.json()
}

export async function fetchPeriodReportFileBlob(relPath, { signal } = {}) {
  const query = new URLSearchParams({ path: relPath })
  const url = `${projectPath('daily_report_25_26')}/period-report/files/download?${query}`
  const response = await authAwareFetch(url, {
    headers: attachAuthHeaders(),
    signal,
  })
  if (!response.ok) throw new Error(await parseErrorDetail(response, '获取材料文件失败'))
  return response.blob()
}

export async function downloadPeriodReportFile(relPath) {
  const query = new URLSearchParams({ path: relPath })
  const url = `${projectPath('daily_report_25_26')}/period-report/files/download?${query}`
  const response = await authAwareFetch(url, {
    headers: attachAuthHeaders(),
  })
  if (!response.ok) throw new Error(await parseErrorDetail(response, '下载汇报文件失败'))
  const blob = await response.blob()
  const downloadUrl = URL.createObjectURL(blob)
  const a = document.createElement('a')
  a.href = downloadUrl
  const filename = relPath.split('/').pop() || 'report.html'
  a.download = filename
  document.body.appendChild(a)
  a.click()
  document.body.removeChild(a)
  URL.revokeObjectURL(downloadUrl)
}

export async function deletePeriodReportFile(relPath, { signal } = {}) {
  const query = new URLSearchParams({ path: relPath })
  const response = await authAwareFetch(`${projectPath('daily_report_25_26')}/period-report/files?${query}`, {
    method: 'DELETE',
    headers: attachAuthHeaders(),
    signal,
  })
  if (!response.ok) throw new Error(await parseErrorDetail(response, '删除汇报文件失败'))
  return response.json()
}

export async function renamePeriodReportFile(path, newName, { signal } = {}) {
  const response = await authAwareFetch(`${projectPath('daily_report_25_26')}/period-report/files/rename`, {
    method: 'POST',
    headers: attachAuthHeaders(JSON_HEADERS),
    body: JSON.stringify({ path, new_name: newName }),
    signal,
  })
  if (!response.ok) throw new Error(await parseErrorDetail(response, '重命名汇报文件失败'))
  return response.json()
}

// ==================== 工作流目录（Workflow Space）前端 API ====================

export async function fetchWorkflowFiles(folder = '', { signal } = {}) {
  const query = folder ? `?folder=${encodeURIComponent(folder)}` : ''
  const response = await authAwareFetch(`${projectPath('daily_report_25_26')}/period-report/workflow/files${query}`, {
    headers: attachAuthHeaders(),
    signal,
  })
  if (!response.ok) throw new Error(await parseErrorDetail(response, '获取工作流文件列表失败'))
  return response.json()
}

export async function createWorkflowFolder(parentFolder, folderName, { signal } = {}) {
  const response = await authAwareFetch(`${projectPath('daily_report_25_26')}/period-report/workflow/folders/create`, {
    method: 'POST',
    headers: attachAuthHeaders(JSON_HEADERS),
    body: JSON.stringify({ parent_folder: parentFolder, folder_name: folderName }),
    signal,
  })
  if (!response.ok) throw new Error(await parseErrorDetail(response, '创建工作流子目录失败'))
  return response.json()
}

export async function fetchWorkflowFileContent(relPath, { signal } = {}) {
  const query = new URLSearchParams({ path: relPath })
  const response = await authAwareFetch(`${projectPath('daily_report_25_26')}/period-report/workflow/files/content?${query}`, {
    headers: attachAuthHeaders(),
    signal,
  })
  if (!response.ok) throw new Error(await parseErrorDetail(response, '读取工作流文档内容失败'))
  return response.json()
}

export async function fetchWorkflowFileBlob(relPath, { signal } = {}) {
  const query = new URLSearchParams({ path: relPath })
  const url = `${projectPath('daily_report_25_26')}/period-report/workflow/files/download?${query}`
  const response = await authAwareFetch(url, {
    headers: attachAuthHeaders(),
    signal,
  })
  if (!response.ok) throw new Error(await parseErrorDetail(response, '获取工作流文件失败'))
  return response.blob()
}

export async function downloadWorkflowFile(relPath) {
  const query = new URLSearchParams({ path: relPath })
  const url = `${projectPath('daily_report_25_26')}/period-report/workflow/files/download?${query}`
  const response = await authAwareFetch(url, {
    headers: attachAuthHeaders(),
  })
  if (!response.ok) throw new Error(await parseErrorDetail(response, '下载工作流文件失败'))
  const blob = await response.blob()
  const downloadUrl = URL.createObjectURL(blob)
  const a = document.createElement('a')
  a.href = downloadUrl
  const filename = relPath.split('/').pop() || 'workflow_doc.md'
  a.download = filename
  document.body.appendChild(a)
  a.click()
  document.body.removeChild(a)
  URL.revokeObjectURL(downloadUrl)
}

export async function uploadWorkflowFile(file, folder = '', { signal } = {}) {
  const formData = new FormData()
  formData.append('file', file)
  const query = folder ? `?folder=${encodeURIComponent(folder)}` : ''
  const response = await authAwareFetch(`${projectPath('daily_report_25_26')}/period-report/workflow/files/upload${query}`, {
    method: 'POST',
    headers: attachAuthHeaders(),
    body: formData,
    signal,
  })
  if (!response.ok) throw new Error(await parseErrorDetail(response, '上传工作流文件失败'))
  return response.json()
}

export async function renameWorkflowFile(path, newName, { signal } = {}) {
  const response = await authAwareFetch(`${projectPath('daily_report_25_26')}/period-report/workflow/files/rename`, {
    method: 'POST',
    headers: attachAuthHeaders(JSON_HEADERS),
    body: JSON.stringify({ path, new_name: newName }),
    signal,
  })
  if (!response.ok) throw new Error(await parseErrorDetail(response, '重命名工作流文件失败'))
  return response.json()
}

export async function deleteWorkflowFile(relPath, { signal } = {}) {
  const query = new URLSearchParams({ path: relPath })
  const response = await authAwareFetch(`${projectPath('daily_report_25_26')}/period-report/workflow/files?${query}`, {
    method: 'DELETE',
    headers: attachAuthHeaders(),
    signal,
  })
  if (!response.ok) throw new Error(await parseErrorDetail(response, '删除工作流文件失败'))
  return response.json()
}

export async function downloadWorkflowArchive(folder = '', { signal } = {}) {
  const query = folder ? `?folder=${encodeURIComponent(folder)}` : ''
  const url = `${projectPath('daily_report_25_26')}/period-report/workflow/archive${query}`
  const response = await authAwareFetch(url, {
    method: 'GET',
    headers: attachAuthHeaders({
      Accept: 'application/zip, application/octet-stream',
    }),
    signal,
  })
  if (!response.ok) throw new Error(await parseErrorDetail(response, '打包下载工作流目录失败'))

  const blob = await response.blob()
  const downloadUrl = URL.createObjectURL(blob)
  const a = document.createElement('a')
  a.href = downloadUrl

  let filename = '工作流资料包.zip'
  const disposition = response.headers.get('content-disposition') || ''
  const utf8Match = disposition.match(/filename\*=utf-8''([^;]+)/i)
  if (utf8Match && utf8Match[1]) {
    filename = decodeURIComponent(utf8Match[1])
  } else {
    const plainMatch = disposition.match(/filename="?([^";]+)"?/i)
    if (plainMatch && plainMatch[1]) {
      filename = decodeURIComponent(plainMatch[1])
    }
  }

  a.download = filename
  document.body.appendChild(a)
  a.click()
  document.body.removeChild(a)
  URL.revokeObjectURL(downloadUrl)
  return { ok: true, filename }
}

export async function exportPeriodReportXlsx(
  {
    start,
    end,
    include_prev = true,
    save_to_space = false,
    filename = null,
    north_three_scope = '',
    split_beihai = undefined,
  },
  { signal } = {},
) {
  const params = new URLSearchParams({
    start,
    end,
    include_prev: String(include_prev),
    save_to_space: String(save_to_space),
  })
  if (filename) {
    params.set('filename', filename)
  }
  const normalizedScope = normalizeNorthThreeScopeParam(north_three_scope)
  if (normalizedScope) {
    params.set('north_three_scope', normalizedScope)
  }
  if (typeof split_beihai === 'boolean') {
    params.set('split_beihai', String(split_beihai))
  }
  const url = `${projectPath('daily_report_25_26')}/period-report/export-xlsx?${params.toString()}`

  if (save_to_space) {
    const response = await authAwareFetch(url, {
      headers: attachAuthHeaders(),
      signal,
    })
    if (!response.ok) throw new Error(await parseErrorDetail(response, '保存生产数据 XLSX 报表失败'))
    return response.json()
  } else {
    const response = await authAwareFetch(url, {
      headers: attachAuthHeaders(),
      signal,
    })
    if (!response.ok) throw new Error(await parseErrorDetail(response, '导出生产数据 XLSX 报表失败'))
    const blob = await response.blob()
    const downloadUrl = URL.createObjectURL(blob)
    const a = document.createElement('a')
    a.href = downloadUrl
    let outFilename = filename ? (filename.toLowerCase().endsWith('.xlsx') ? filename : `${filename}.xlsx`) : ''
    if (!outFilename) {
      const disposition = response.headers.get('content-disposition') || ''
      const match = disposition.match(/filename\*=utf-8''([^;]+)/i) || disposition.match(/filename="?([^";]+)"?/i)
      if (match && match[1]) {
        outFilename = decodeURIComponent(match[1])
      } else {
        outFilename = `${start}_${end}_生产数据明细.xlsx`
      }
    }
    a.download = outFilename
    document.body.appendChild(a)
    a.click()
    document.body.removeChild(a)
    URL.revokeObjectURL(downloadUrl)
    return { ok: true, filename: outFilename }
  }
}

export async function fetchPeriodReportDisplayConfig({ signal } = {}) {
  const response = await authAwareFetch(`${projectPath('daily_report_25_26')}/period-report/display-config`, {
    headers: attachAuthHeaders(),
    signal,
  })
  if (!response.ok) throw new Error(await parseErrorDetail(response, '获取默认显示配置失败'))
  return response.json()
}

export async function savePeriodReportDisplayConfig({ mode, target_file }, { signal } = {}) {
  const response = await authAwareFetch(`${projectPath('daily_report_25_26')}/period-report/display-config`, {
    method: 'POST',
    headers: attachAuthHeaders(JSON_HEADERS),
    body: JSON.stringify({ mode, target_file }),
    signal,
  })
  if (!response.ok) throw new Error(await parseErrorDetail(response, '保存默认显示配置失败'))
  return response.json()
}

export async function fetchSpaceFolders(space = 'material', { signal } = {}) {
  const query = new URLSearchParams({ space })
  const response = await authAwareFetch(`${projectPath('daily_report_25_26')}/period-report/folders?${query}`, {
    headers: attachAuthHeaders(),
    signal,
  })
  if (!response.ok) throw new Error(await parseErrorDetail(response, '获取空间文件夹列表失败'))
  return response.json()
}

export async function createSpaceFolder(space, parentFolder, folderName, { signal } = {}) {
  const response = await authAwareFetch(`${projectPath('daily_report_25_26')}/period-report/folders/create-in-space`, {
    method: 'POST',
    headers: attachAuthHeaders(JSON_HEADERS),
    body: JSON.stringify({ space, parent_folder: parentFolder, folder_name: folderName }),
    signal,
  })
  if (!response.ok) throw new Error(await parseErrorDetail(response, '创建空间文件夹失败'))
  return response.json()
}

export async function transferPeriodReportFile({ source_space, source_path, target_space, target_folder = '', action = 'copy', overwrite = false }, { signal } = {}) {
  const response = await authAwareFetch(`${projectPath('daily_report_25_26')}/period-report/files/transfer`, {
    method: 'POST',
    headers: attachAuthHeaders(JSON_HEADERS),
    body: JSON.stringify({
      source_space,
      source_path,
      target_space,
      target_folder,
      action,
      overwrite,
    }),
    signal,
  })
  if (!response.ok) throw new Error(await parseErrorDetail(response, '传输文件失败'))
  return response.json()
}

function buildDev8001FallbackUrl(url) {
  const rawUrl = String(url || '')
  if (!rawUrl) return ''
  if (/^https?:\/\/127\.0\.0\.1:8001\//i.test(rawUrl) || /^https?:\/\/localhost:8001\//i.test(rawUrl)) {
    return ''
  }
  if (rawUrl.startsWith('/api/')) {
    return `http://127.0.0.1:8001${rawUrl}`
  }
  if (/^https?:\/\/(127\.0\.0\.1|localhost)(:\d+)?\/api\//i.test(rawUrl)) {
    return rawUrl.replace(/^https?:\/\/(127\.0\.0\.1|localhost)(:\d+)?/i, 'http://127.0.0.1:8001')
  }
  return ''
}

function buildSameOriginApiUrl(url) {
  const rawUrl = String(url || '')
  if (!rawUrl) return ''
  if (rawUrl.startsWith('/api/')) return rawUrl
  const match = rawUrl.match(/^https?:\/\/[^/]+(\/api\/.*)$/i)
  return match ? match[1] : ''
}

async function fetchWithDevChatFallback(url, options = {}) {
  const sameOriginUrl = buildSameOriginApiUrl(url)
  if (sameOriginUrl && typeof window !== 'undefined' && /localhost:5173|127\.0\.0\.1:5173/i.test(window.location.origin)) {
    try {
      return await authAwareFetch(sameOriginUrl, options)
    } catch (error) {
      const message = error instanceof Error ? error.message : String(error)
      if (!/Failed to fetch/i.test(message || '')) {
        throw error
      }
    }
  }
  try {
    return await authAwareFetch(url, options)
  } catch (error) {
    const message = error instanceof Error ? error.message : String(error)
    const fallbackUrl = buildDev8001FallbackUrl(url)
    if (!fallbackUrl || !/Failed to fetch/i.test(message || '')) {
      throw error
    }
    return authAwareFetch(fallbackUrl, options)
  }
}

export async function login(credentials) {
  const response = await authAwareFetch(
    normalized('/auth/login'),
    {
      method: 'POST',
      headers: attachAuthHeaders(JSON_HEADERS, true),
      body: JSON.stringify(credentials),
    },
    { skipUnauthorizedHandling: true },
  )
  if (!response.ok) {
    const message = await response.text()
    throw new Error(message || '登录失败')
  }
  return response.json()
}

export async function fetchSession() {
  const response = await authAwareFetch(normalized('/auth/me'), {
    headers: attachAuthHeaders(),
  })
  if (response.status === 401) {
    const err = new Error('登录状态已过期')
    err.status = 401
    throw err
  }
  if (!response.ok) {
    const message = await response.text()
    const err = new Error(message || '获取登录信息失败')
    err.status = response.status
    throw err
  }
  return response.json()
}

export async function logout() {
  await authAwareFetch(normalized('/auth/logout'), {
    method: 'POST',
    headers: attachAuthHeaders(),
  })
  clearAuthToken()
}

export async function listProjects(force = false) {
  if (!force && Array.isArray(cachedProjects) && cachedProjectsToken === authToken) {
    return cachedProjects
  }

  const response = await authAwareFetch(normalized('/projects'), {
    headers: attachAuthHeaders(),
  })
  if (!response.ok) {
    resetProjectCache()
    throw new Error(`加载项目列表失败: ${response.status}`)
  }

  const payload = await response.json()
  const list = Array.isArray(payload?.projects) ? payload.projects : []
  cachedProjects = list
  cachedProjectsToken = authToken
  return list
}

export async function listPages(projectKey) {
  const response = await authAwareFetch(`${projectPath(projectKey)}/pages`, {
    headers: attachAuthHeaders(),
  })
  if (!response.ok) {
    throw new Error(`加载页面配置失败: ${response.status}`)
  }
  return response.json()
}

export async function listPageShowcasePages(projectKey = 'page_showcase') {
  const response = await authAwareFetch(`${projectPath(projectKey)}/page-showcase/pages`, {
    headers: attachAuthHeaders(),
  })
  if (!response.ok) {
    throw new Error(`读取页面展示列表失败: ${response.status}`)
  }
  return response.json()
}



export async function inspectAdminAuditMigration() {
  const response = await authAwareFetch(normalized('/admin/audit/migration/inspect'), {
    headers: attachAuthHeaders(),
  })
  if (!response.ok) {
    const message = await response.text()
    throw new Error(message || `预检历史日志文件失败: ${response.status}`)
  }
  return response.json()
}

export async function triggerAdminAuditMigration() {
  const response = await authAwareFetch(normalized('/admin/audit/migrate-from-ndjson'), {
    method: 'POST',
    headers: attachAuthHeaders(),
  })
  if (!response.ok) {
    const message = await response.text()
    throw new Error(message || `历史日志迁移失败: ${response.status}`)
  }
  return response.json()
}

export async function getPageShowcaseHtml(projectKey, fileName) {
  const encodedFileName = encodeURIComponent(String(fileName || ''))
  const response = await authAwareFetch(`${projectPath(projectKey)}/page-showcase/html/${encodedFileName}`, {
    headers: attachAuthHeaders(),
  })
  if (!response.ok) {
    const message = await response.text()
    throw new Error(message || `读取页面内容失败: ${response.status}`)
  }
  return response.json()
}

export async function getTubeWorkspaceConfigSummary(projectKey = 'insulation_pipe_supply_2026') {
  const response = await authAwareFetch(`${projectPath(projectKey)}/workspace/config-summary`, {
    headers: attachAuthHeaders(),
  })
  if (!response.ok) {
    const message = await response.text()
    throw new Error(message || `读取 tube 配置摘要失败: ${response.status}`)
  }
  return response.json()
}

export async function getTubeBigScreenData(projectKey = 'insulation_pipe_supply_2026') {
  const response = await authAwareFetch(`${projectPath(projectKey)}/big-screen/data`, {
    headers: attachAuthHeaders(),
  })
  if (!response.ok) {
    const message = await response.text()
    throw new Error(message || `读取大屏真实数据失败: ${response.status}`)
  }
  return response.json()
}

export async function updateTubeBigScreenConfig(projectKey = 'insulation_pipe_supply_2026', configData) {
  const response = await authAwareFetch(`${projectPath(projectKey)}/big-screen/config`, {
    method: 'POST',
    headers: {
      ...attachAuthHeaders(),
      'Content-Type': 'application/json'
    },
    body: JSON.stringify(configData)
  })
  if (!response.ok) {
    const message = await response.text()
    throw new Error(message || `保存大屏配置失败: ${response.status}`)
  }
  return response.json()
}

export async function recordTubeBigScreenAccess(projectKey = 'insulation_pipe_supply_2026', payload = {}) {
  try {
    const response = await authAwareFetch(`${projectPath(projectKey)}/big-screen/access-log`, {
      method: 'POST',
      headers: {
        ...attachAuthHeaders(),
        'Content-Type': 'application/json'
      },
      body: JSON.stringify(payload)
    })
    if (!response.ok) return null
    return await response.json()
  } catch (e) {
    return null
  }
}

export async function getTubeDemandManagementOptions(projectKey = 'insulation_pipe_supply_2026') {
  const response = await authAwareFetch(`${projectPath(projectKey)}/demand-management/options`, {
    headers: attachAuthHeaders(),
  })
  if (!response.ok) {
    const message = await response.text()
    throw new Error(message || `读取需求侧页面选项失败: ${response.status}`)
  }
  return response.json()
}

export const fetchTubeConfig = getTubeDemandManagementOptions

export async function getTubeDemandManagementBaseline(projectKey, section1Id) {
  const params = new URLSearchParams({ section_1_id: String(section1Id || '') })
  const response = await authAwareFetch(`${projectPath(projectKey)}/demand-management/baseline?${params.toString()}`, {
    headers: attachAuthHeaders(),
  })
  if (!response.ok) {
    const message = await response.text()
    throw new Error(message || `读取需求侧基准数据失败: ${response.status}`)
  }
  return response.json()
}

export async function getTubeDemandManagementFittingBaseline(projectKey, section1Id) {
  const params = new URLSearchParams({ section_1_id: String(section1Id || '') })
  const response = await authAwareFetch(`${projectPath(projectKey)}/demand-management/fitting-baseline?${params.toString()}`, {
    headers: attachAuthHeaders(),
  })
  if (!response.ok) {
    const message = await response.text()
    throw new Error(message || `读取需求侧管件基准数据失败: ${response.status}`)
  }
  return response.json()
}

export async function getTubeDemandManagementPlanMatrix(projectKey, section1Id, anchorDate) {
  const params = new URLSearchParams({
    section_1_id: String(section1Id || ''),
    anchor_date: String(anchorDate || ''),
  })
  const response = await authAwareFetch(`${projectPath(projectKey)}/demand-management/plan-matrix?${params.toString()}`, {
    headers: attachAuthHeaders(),
  })
  if (!response.ok) {
    const message = await response.text()
    throw new Error(message || `读取三日计划失败: ${response.status}`)
  }
  return response.json()
}

export async function saveTubeDemandManagementPlanMatrix(projectKey, payload) {
  const response = await authAwareFetch(`${projectPath(projectKey)}/demand-management/plan-matrix`, {
    method: 'POST',
    headers: attachAuthHeaders(JSON_HEADERS),
    body: JSON.stringify(payload),
  })
  if (!response.ok) {
    const message = await response.text()
    throw new Error(message || `保存三日计划失败: ${response.status}`)
  }
  return response.json()
}

export async function getTubeDemandManagementUsageSheet(projectKey, section1Id, usageDate) {
  const params = new URLSearchParams({
    section_1_id: String(section1Id || ''),
    usage_date: String(usageDate || ''),
  })
  const response = await authAwareFetch(`${projectPath(projectKey)}/demand-management/usage-sheet?${params.toString()}`, {
    headers: attachAuthHeaders(),
  })
  if (!response.ok) {
    const message = await response.text()
    throw new Error(message || `读取实际使用表单失败: ${response.status}`)
  }
  return response.json()
}

export async function saveTubeDemandManagementUsageSheet(projectKey, payload) {
  const response = await authAwareFetch(`${projectPath(projectKey)}/demand-management/usage-sheet`, {
    method: 'POST',
    headers: attachAuthHeaders(JSON_HEADERS),
    body: JSON.stringify(payload),
  })
  if (!response.ok) {
    const message = await response.text()
    throw new Error(message || `保存实际使用表单失败: ${response.status}`)
  }
  return response.json()
}

export async function submitTubeDemandManagementSection1Status(projectKey, payload) {
  const response = await authAwareFetch(`${projectPath(projectKey)}/demand-management/submission`, {
    method: 'POST',
    headers: attachAuthHeaders(JSON_HEADERS),
    body: JSON.stringify(payload || {}),
  })
  if (!response.ok) {
    const message = await response.text()
    throw new Error(message || `提交换热站填报状态失败: ${response.status}`)
  }
  return response.json()
}

export async function getTubeDemandManagementPendingArrivals(projectKey, section1Id) {
  const params = new URLSearchParams({ section_1_id: String(section1Id || '') })
  const response = await authAwareFetch(`${projectPath(projectKey)}/demand-management/pending-arrivals?${params.toString()}`, {
    headers: attachAuthHeaders(),
  })
  if (!response.ok) {
    const message = await response.text()
    throw new Error(message || `读取待确认到货记录失败: ${response.status}`)
  }
  return response.json()
}

export async function getTubeDemandManagementLogisticsRecords(projectKey, section1Id, params = {}) {
  const search = new URLSearchParams({ section_1_id: String(section1Id || '') })
  if (params.orderNo) search.set('order_no', String(params.orderNo))
  if (params.shipmentNo) search.set('shipment_no', String(params.shipmentNo))
  if (params.pipeModelId) search.set('pipe_model_id', String(params.pipeModelId))
  if (params.shippedDate) search.set('shipped_date', String(params.shippedDate))
  if (params.arrivedDate) search.set('arrived_date', String(params.arrivedDate))
  const response = await authAwareFetch(`${projectPath(projectKey)}/demand-management/logistics-records?${search.toString()}`, {
    headers: attachAuthHeaders(),
  })
  if (!response.ok) {
    const message = await response.text()
    throw new Error(message || `读取需求侧物流确认记录失败: ${response.status}`)
  }
  return response.json()
}

export async function getTubeDemandManagementPendingDeliveriesSummary(projectKey, params = {}) {
  const search = new URLSearchParams()
  if (params.section_1_id) search.set('section_1_id', String(params.section_1_id))
  if (params.category) search.set('category', String(params.category))
  if (params.status) search.set('status', String(params.status))
  if (params.search) search.set('search', String(params.search))
  const response = await authAwareFetch(`${projectPath(projectKey)}/demand-management/pending-deliveries-summary?${search.toString()}`, {
    headers: attachAuthHeaders(),
  })
  if (!response.ok) {
    const message = await response.text()
    throw new Error(message || `读取全标段待到货与待接收汇总失败: ${response.status}`)
  }
  return response.json()
}

export async function getTubeDemandManagementGovernanceOverview(projectKey) {
  const response = await authAwareFetch(`${projectPath(projectKey)}/demand-management/governance-overview`, {
    headers: attachAuthHeaders(),
  })
  if (!response.ok) {
    const message = await response.text()
    throw new Error(message || `读取全标段每日填报履约大盘失败: ${response.status}`)
  }
  return response.json()
}

export async function confirmTubeDemandManagementDeliveryArrival(projectKey, deliveryId, payload) {
  const response = await authAwareFetch(`${projectPath(projectKey)}/demand-management/deliveries/${encodeURIComponent(String(deliveryId || ''))}/arrival`, {
    method: 'POST',
    headers: attachAuthHeaders(JSON_HEADERS),
    body: JSON.stringify(payload || {}),
  })
  if (!response.ok) {
    const message = await response.text()
    throw new Error(message || `需求侧确认到货失败: ${response.status}`)
  }
  return response.json()
}

export async function confirmTubeDemandManagementDeliveryReceipt(projectKey, deliveryId, payload) {
  const response = await authAwareFetch(`${projectPath(projectKey)}/demand-management/deliveries/${encodeURIComponent(String(deliveryId || ''))}/receipt`, {
    method: 'POST',
    headers: attachAuthHeaders(JSON_HEADERS),
    body: JSON.stringify(payload || {}),
  })
  if (!response.ok) {
    const message = await response.text()
    throw new Error(message || `需求侧确认施工接收失败: ${response.status}`)
  }
  return response.json()
}

export async function superUpdateTubeFittingDelivery(projectKey, deliveryId, payload) {
  const response = await authAwareFetch(`${projectPath(projectKey)}/supply-management/fitting-deliveries/${encodeURIComponent(String(deliveryId || ''))}/super-update`, {
    method: 'POST',
    headers: attachAuthHeaders(JSON_HEADERS),
    body: JSON.stringify(payload || {}),
  })
  if (!response.ok) {
    const message = await response.text()
    throw new Error(message || `超级管理员强力订正管件发货记录失败: ${response.status}`)
  }
  return response.json()
}

export async function updateTubeFittingShipmentCommonInfo(projectKey, shipmentNo, payload) {
  const response = await authAwareFetch(`${projectPath(projectKey)}/supply-management/fitting-deliveries/shipments/${encodeURIComponent(String(shipmentNo || ''))}/common-update`, {
    method: 'POST',
    headers: attachAuthHeaders(JSON_HEADERS),
    body: JSON.stringify(payload || {}),
  })
  if (!response.ok) {
    const message = await response.text()
    throw new Error(message || `统一修改车次公共信息失败: ${response.status}`)
  }
  return response.json()
}

export async function approveTubeDemandManagementDeliveryDifference(projectKey, deliveryId, payload) {
  const response = await authAwareFetch(`${projectPath(projectKey)}/demand-management/deliveries/${encodeURIComponent(String(deliveryId || ''))}/diff-approve`, {
    method: 'POST',
    headers: attachAuthHeaders(JSON_HEADERS),
    body: JSON.stringify(payload || {}),
  })
  if (!response.ok) {
    const message = await response.text()
    throw new Error(message || `审批接收差异失败: ${response.status}`)
  }
  return response.json()
}

export async function getTubeGlobalManagementConfig(projectKey = 'insulation_pipe_supply_2026') {
  const response = await authAwareFetch(`${projectPath(projectKey)}/global-management/config`, {
    headers: attachAuthHeaders(),
  })
  if (!response.ok) {
    const detail = await parseErrorDetail(response, '读取 tube 全局管理配置失败')
    throw new Error(detail)
  }
  return response.json()
}

export async function getTubeSubmissionLogs(projectKey, params = {}) {
  const query = new URLSearchParams()
  if (params.category) query.append('category', params.category)
  if (params.entityType) query.append('entity_type', params.entityType)
  if (params.actionType) query.append('action_type', params.actionType)
  if (params.operator) query.append('operator', params.operator)
  if (params.startDate) query.append('start_date', params.startDate)
  if (params.endDate) query.append('end_date', params.endDate)
  query.append('page', params.page || 1)
  query.append('limit', params.limit || 50)
  
  const response = await authAwareFetch(`${projectPath(projectKey)}/global-management/submission-logs?${query.toString()}`, {
    headers: attachAuthHeaders(),
  })
  if (!response.ok) {
    const detail = await parseErrorDetail(response, '读取主体提交数据记录失败')
    throw new Error(detail)
  }
  return response.json()
}

export const getDailyReportSubmissionLogs = getTubeSubmissionLogs

export async function recordDailyReportOperationLog(projectKey = 'daily_report_25_26', payload = {}) {
  try {
    const response = await authAwareFetch(`${projectPath(projectKey)}/global-management/operation-logs`, {
      method: 'POST',
      headers: attachAuthHeaders({ 'Content-Type': 'application/json' }),
      body: JSON.stringify(payload || {}),
    })
    if (!response.ok) return { ok: false }
    return await response.json()
  } catch (err) {
    console.warn('上报前端业务操作日志失败（已忽略）:', err)
    return { ok: false }
  }
}

export async function getTubeIpLocation(projectKey, ip) {
  const query = new URLSearchParams()
  query.append('ip', ip)
  const response = await authAwareFetch(`${projectPath(projectKey)}/global-management/ip-location?${query.toString()}`, {
    headers: attachAuthHeaders(),
  })
  if (!response.ok) {
    const detail = await parseErrorDetail(response, '解析 IP 归属地失败')
    throw new Error(detail)
  }
  return response.json()
}

export async function getTubeAuditLogs(projectKey, params = {}) {
  const query = new URLSearchParams()
  if (params.actionType) query.append('action_type', params.actionType)
  if (params.operator) query.append('operator', params.operator)
  if (params.resourceId) query.append('resource_id', params.resourceId)
  if (params.keyword) query.append('keyword', params.keyword)
  if (params.isSensitive) query.append('is_sensitive', 'true')
  if (params.startDate) query.append('start_date', params.startDate)
  if (params.endDate) query.append('end_date', params.endDate)
  query.append('page', params.page || 1)
  query.append('limit', params.limit || 50)
  
  const response = await authAwareFetch(`${projectPath(projectKey)}/global-management/operation-logs?${query.toString()}`, {
    headers: attachAuthHeaders(),
  })
  if (!response.ok) {
    const detail = await parseErrorDetail(response, '读取操作审计日志失败')
    throw new Error(detail)
  }
  return response.json()
}

export async function exportTubeAuditLogs(projectKey, params = {}) {
  const query = new URLSearchParams()
  if (params.actionType) query.append('action_type', params.actionType)
  if (params.operator) query.append('operator', params.operator)
  if (params.resourceId) query.append('resource_id', params.resourceId)
  if (params.keyword) query.append('keyword', params.keyword)
  if (params.isSensitive) query.append('is_sensitive', 'true')
  if (params.startDate) query.append('start_date', params.startDate)
  if (params.endDate) query.append('end_date', params.endDate)
  
  const response = await authAwareFetch(`${projectPath(projectKey)}/global-management/operation-logs/export?${query.toString()}`, {
    headers: attachAuthHeaders(),
  })
  if (!response.ok) {
    const detail = await parseErrorDetail(response, '导出操作审计日志失败')
    throw new Error(detail)
  }
  return response.blob()
}

export async function saveTubeGlobalManagementConfig(projectKey, payload) {
  const response = await authAwareFetch(`${projectPath(projectKey)}/global-management/config`, {
    method: 'POST',
    headers: attachAuthHeaders({
      'Content-Type': 'application/json',
    }),
    body: JSON.stringify(payload || {}),
  })
  if (!response.ok) {
    const detail = await parseErrorDetail(response, '保存 tube 全局管理配置失败')
    throw new Error(detail)
  }
  return response.json()
}

export async function saveTubeGlobalManagementConfigSection(projectKey, payload) {
  const response = await authAwareFetch(`${projectPath(projectKey)}/global-management/config-section`, {
    method: 'POST',
    headers: attachAuthHeaders({
      'Content-Type': 'application/json',
    }),
    body: JSON.stringify(payload || {}),
  })
  if (!response.ok) {
    const detail = await parseErrorDetail(response, '保存 tube 全局管理配置区块失败')
    throw new Error(detail)
  }
  return response.json()
}

export async function getTubeWorkspaceWeatherData(projectKey = 'insulation_pipe_supply_2026', params = {}) {
  const query = params.show_date ? `?show_date=${encodeURIComponent(params.show_date)}` : ''
  const response = await authAwareFetch(`${projectPath(projectKey)}/workspace/weather${query}`, {
    headers: attachAuthHeaders(),
  })
  if (!response.ok) {
    const detail = await parseErrorDetail(response, '读取大盘气温数据失败')
    throw new Error(detail)
  }
  return response.json()
}

export async function getTubeWeatherConfig(projectKey = 'insulation_pipe_supply_2026') {
  const response = await authAwareFetch(`${projectPath(projectKey)}/global-management/weather/config`, {
    headers: attachAuthHeaders(),
  })
  if (!response.ok) {
    const detail = await parseErrorDetail(response, '读取天气配置与统计失败')
    throw new Error(detail)
  }
  return response.json()
}

export async function evaluateTubeWeatherImport(projectKey = 'insulation_pipe_supply_2026', payload = {}) {
  const response = await authAwareFetch(`${projectPath(projectKey)}/global-management/weather/eval`, {
    method: 'POST',
    headers: attachAuthHeaders({
      'Content-Type': 'application/json',
    }),
    body: JSON.stringify(payload),
  })
  if (!response.ok) {
    const detail = await parseErrorDetail(response, '评估天气数据导入失败')
    throw new Error(detail)
  }
  return response.json()
}

export async function importTubeWeatherData(projectKey = 'insulation_pipe_supply_2026', payload = {}) {
  const response = await authAwareFetch(`${projectPath(projectKey)}/global-management/weather/import`, {
    method: 'POST',
    headers: attachAuthHeaders({
      'Content-Type': 'application/json',
    }),
    body: JSON.stringify(payload),
  })
  if (!response.ok) {
    const detail = await parseErrorDetail(response, '物理导入天气数据失败')
    throw new Error(detail)
  }
  return response.json()
}

export async function getTubeSupplyManagementOptions(projectKey = 'insulation_pipe_supply_2026') {
  const response = await authAwareFetch(`${projectPath(projectKey)}/supply-management/options`, {
    headers: attachAuthHeaders(),
  })
  if (!response.ok) {
    const message = await response.text()
    throw new Error(message || '读取管件发货关联配置失败')
  }
  return response.json()
}

export async function createCustomSupplyEntity(projectKey = 'insulation_pipe_supply_2026', payload = {}) {
  const response = await authAwareFetch(`${projectPath(projectKey)}/supply-management/custom-entities`, {
    method: 'POST',
    headers: attachAuthHeaders({
      'Content-Type': 'application/json',
    }),
    body: JSON.stringify(payload),
  })
  if (!response.ok) {
    const message = await parseErrorMessage(response)
    throw new Error(message || '保存自定义供给主体失败')
  }
  return response.json()
}

export async function getFittingDeliveriesList(projectKey = 'insulation_pipe_supply_2026', query = {}) {
  const pageSize = Math.min(Math.max(Number(query.limit || 200), 1), 500)
  const allItems = []
  let page = 1
  let latestResult = { ok: true, total: 0, page: 1, page_size: pageSize, has_more: false }

  do {
    const params = new URLSearchParams()
    if (query.section1Id) params.append('section_1_id', query.section1Id)
    if (query.supplyEntityId) params.append('supply_entity_id', query.supplyEntityId)
    if (query.status) params.append('status', query.status)
    if (query.exclude_cancelled || query.excludeCancelled) params.append('exclude_cancelled', 'true')
    if (query.startDate) params.append('start_date', query.startDate)
    if (query.endDate) params.append('end_date', query.endDate)
    if (query.searchKeyword) params.append('search_keyword', query.searchKeyword)
    if (query.public_view || query.publicView) params.append('public_view', 'true')
    params.append('page', String(page))
    params.append('limit', String(pageSize))

    const response = await authAwareFetch(`${projectPath(projectKey)}/workspace/fitting_deliveries/list?${params.toString()}`, {
      headers: attachAuthHeaders(),
    })
    if (!response.ok) {
      const detail = await parseErrorDetail(response, '查询管件发货记录失败')
      throw new Error(detail)
    }
    latestResult = await response.json()
    allItems.push(...(latestResult.items || []))
    page += 1
  } while (latestResult.has_more && page <= 1000)

  return {
    ...latestResult,
    items: allItems,
    total: Number(latestResult.total ?? allItems.length),
    has_more: false,
  }
}

export async function checkRecentFittingShipment(projectKey = 'insulation_pipe_supply_2026', params = {}) {
  const query = new URLSearchParams(params).toString()
  const response = await authAwareFetch(`${projectPath(projectKey)}/workspace/fitting_deliveries/check_recent?${query}`, {
    method: 'GET',
    headers: attachAuthHeaders(),
  })
  if (!response.ok) {
    const detail = await parseErrorDetail(response, '预检近期管件发货失败')
    throw new Error(detail)
  }
  return response.json()
}

export async function submitFittingDelivery(projectKey = 'insulation_pipe_supply_2026', payload = {}) {
  const response = await authAwareFetch(`${projectPath(projectKey)}/workspace/fitting_deliveries/submit`, {
    method: 'POST',
    headers: attachAuthHeaders({ 'Content-Type': 'application/json' }),
    body: JSON.stringify(payload),
  })
  if (!response.ok) {
    const detail = await parseErrorDetail(response, '提交管件发货记录失败')
    throw new Error(detail)
  }
  return response.json()
}

export async function confirmFittingDeliveryArrival(projectKey = 'insulation_pipe_supply_2026', payload = {}) {
  const response = await authAwareFetch(`${projectPath(projectKey)}/workspace/fitting_deliveries/confirm_arrival`, {
    method: 'POST',
    headers: attachAuthHeaders({ 'Content-Type': 'application/json' }),
    body: JSON.stringify(payload),
  })
  if (!response.ok) {
    const detail = await parseErrorDetail(response, '确认管件到货失败')
    throw new Error(detail)
  }
  return response.json()
}

export async function confirmFittingDeliveryConstruction(projectKey = 'insulation_pipe_supply_2026', payload = {}) {
  const response = await authAwareFetch(`${projectPath(projectKey)}/workspace/fitting_deliveries/confirm_construction`, {
    method: 'POST',
    headers: attachAuthHeaders({ 'Content-Type': 'application/json' }),
    body: JSON.stringify(payload),
  })
  if (!response.ok) {
    const detail = await parseErrorDetail(response, '施工确认管件接收失败')
    throw new Error(detail)
  }
  return response.json()
}

export async function confirmFittingDeliveryWarehouse(projectKey = 'insulation_pipe_supply_2026', payload = {}) {
  const response = await authAwareFetch(`${projectPath(projectKey)}/workspace/fitting_deliveries/confirm_warehouse`, {
    method: 'POST',
    headers: attachAuthHeaders({ 'Content-Type': 'application/json' }),
    body: JSON.stringify(payload),
  })
  if (!response.ok) {
    const detail = await parseErrorDetail(response, '库管确认管件入库失败')
    throw new Error(detail)
  }
  return response.json()
}

export async function cancelFittingDelivery(projectKey = 'insulation_pipe_supply_2026', payload = {}) {
  const response = await authAwareFetch(`${projectPath(projectKey)}/workspace/fitting_deliveries/cancel`, {
    method: 'POST',
    headers: attachAuthHeaders({ 'Content-Type': 'application/json' }),
    body: JSON.stringify(payload),
  })
  if (!response.ok) {
    const detail = await parseErrorDetail(response, '撤销管件发货失败')
    throw new Error(detail)
  }
  return response.json()
}

export async function getTubeSupplyManagementDemandSummary(projectKey = 'insulation_pipe_supply_2026', params = {}) {
  const search = new URLSearchParams()
  if (params?.show_date) search.set('show_date', String(params.show_date))
  const queryStr = search.toString() ? `?${search.toString()}` : ''
  const response = await authAwareFetch(`${projectPath(projectKey)}/supply-management/demand-summary${queryStr}`, {
    headers: attachAuthHeaders(),
  })
  if (!response.ok) {
    const message = await response.text()
    throw new Error(message || `读取供给侧需求汇总失败: ${response.status}`)
  }
  return response.json()
}

export async function getTubeSupplierInventory(projectKey = 'insulation_pipe_supply_2026', params = {}) {
  const search = new URLSearchParams()
  if (params?.supply_entity_id) search.set('supply_entity_id', String(params.supply_entity_id))
  if (params?.report_date) search.set('report_date', String(params.report_date))
  const queryStr = search.toString() ? `?${search.toString()}` : ''
  const response = await authAwareFetch(`${projectPath(projectKey)}/supply-management/inventory${queryStr}`, {
    headers: attachAuthHeaders(),
  })
  if (!response.ok) {
    const message = await response.text()
    throw new Error(message || `读取供给主体库存盘点失败: ${response.status}`)
  }
  return response.json()
}

export async function saveTubeSupplierInventory(projectKey = 'insulation_pipe_supply_2026', payload = {}) {
  const response = await authAwareFetch(`${projectPath(projectKey)}/supply-management/inventory/save`, {
    method: 'POST',
    headers: attachAuthHeaders(JSON_HEADERS),
    body: JSON.stringify(payload || {}),
  })
  if (!response.ok) {
    const message = await response.text()
    throw new Error(message || `保存供给主体库存盘点失败: ${response.status}`)
  }
  return response.json()
}

export async function getTubeFittingSupplierInventory(projectKey = 'insulation_pipe_supply_2026', params = {}) {
  const search = new URLSearchParams()
  if (params?.supply_entity_id) search.set('supply_entity_id', String(params.supply_entity_id))
  const queryStr = search.toString() ? `?${search.toString()}` : ''
  const response = await authAwareFetch(`${projectPath(projectKey)}/supply-management/fitting-inventory${queryStr}`, {
    headers: attachAuthHeaders(),
  })
  if (!response.ok) {
    const message = await response.text()
    throw new Error(message || `读取供给主体管件库存盘点失败: ${response.status}`)
  }
  return response.json()
}

export async function saveTubeFittingSupplierInventory(projectKey = 'insulation_pipe_supply_2026', payload = {}) {
  const response = await authAwareFetch(`${projectPath(projectKey)}/supply-management/fitting-inventory/save`, {
    method: 'POST',
    headers: attachAuthHeaders(JSON_HEADERS),
    body: JSON.stringify(payload || {}),
  })
  if (!response.ok) {
    const message = await response.text()
    throw new Error(message || `保存供给主体管件库存盘点失败: ${response.status}`)
  }
  return response.json()
}


export async function getTubeSupplyManagementDeliveries(projectKey, params = {}) {
  const search = new URLSearchParams()
  if (params.section1Id) search.set('section_1_id', String(params.section1Id))
  if (params.status) search.set('status', String(params.status))
  if (params.supplyEntityId) search.set('supply_entity_id', String(params.supplyEntityId))
  const suffix = search.toString() ? `?${search.toString()}` : ''
  const response = await authAwareFetch(`${projectPath(projectKey)}/supply-management/deliveries${suffix}`, {
    headers: attachAuthHeaders(),
  })
  if (!response.ok) {
    const message = await response.text()
    throw new Error(message || `读取供给侧发货记录失败: ${response.status}`)
  }
  return response.json()
}

export async function createTubeSupplyManagementDelivery(projectKey, payload) {
  const response = await authAwareFetch(`${projectPath(projectKey)}/supply-management/deliveries`, {
    method: 'POST',
    headers: attachAuthHeaders(JSON_HEADERS),
    body: JSON.stringify(payload || {}),
  })
  if (!response.ok) {
    const message = await response.text()
    throw new Error(message || `新增供给侧发货记录失败: ${response.status}`)
  }
  return response.json()
}

export async function createTubeSupplyManagementDeliveryBatch(projectKey, payload) {
  const response = await authAwareFetch(`${projectPath(projectKey)}/supply-management/deliveries/batch`, {
    method: 'POST',
    headers: attachAuthHeaders(JSON_HEADERS),
    body: JSON.stringify(payload || {}),
  })
  if (!response.ok) {
    const message = await response.text()
    throw new Error(message || `批量新增供给侧发货记录失败: ${response.status}`)
  }
  return response.json()
}

export async function cancelTubeSupplyManagementDelivery(projectKey, deliveryId, payload) {
  const response = await authAwareFetch(`${projectPath(projectKey)}/supply-management/deliveries/${encodeURIComponent(String(deliveryId || ''))}/cancel`, {
    method: 'POST',
    headers: attachAuthHeaders(JSON_HEADERS),
    body: JSON.stringify(payload || {}),
  })
  if (!response.ok) {
    const message = await response.text()
    throw new Error(message || `撤销发货失败: ${response.status}`)
  }
  return response.json()
}

export async function superUpdateTubeSupplyManagementDelivery(projectKey, deliveryId, payload) {
  const response = await authAwareFetch(`${projectPath(projectKey)}/supply-management/deliveries/${encodeURIComponent(String(deliveryId || ''))}/super-update`, {
    method: 'POST',
    headers: attachAuthHeaders(JSON_HEADERS),
    body: JSON.stringify(payload || {}),
  })
  if (!response.ok) {
    const message = await response.text()
    throw new Error(message || `超级管理员强力订正发货记录失败: ${response.status}`)
  }
  return response.json()
}

export async function getTubeWarehouseManagementOptions(projectKey = 'insulation_pipe_supply_2026') {
  const response = await authAwareFetch(`${projectPath(projectKey)}/warehouse-management/options`, {
    headers: attachAuthHeaders(),
  })
  if (!response.ok) {
    const message = await response.text()
    throw new Error(message || `读取库管页面选项失败: ${response.status}`)
  }
  return response.json()
}

export async function getTubeWarehouseManagementDeliveries(projectKey, params = {}) {
  const search = new URLSearchParams()
  if (params.section1Id) search.set('section_1_id', String(params.section1Id))
  if (params.status) search.set('status', String(params.status))
  if (params.supplyEntityId) search.set('supply_entity_id', String(params.supplyEntityId))
  if (params.pipeModelId) search.set('pipe_model_id', String(params.pipeModelId))
  if (params.shipmentNo) search.set('shipment_no', String(params.shipmentNo))
  if (params.orderNo) search.set('order_no', String(params.orderNo))
  if (params.vehiclePlateNo) search.set('vehicle_plate_no', String(params.vehiclePlateNo))
  const suffix = search.toString() ? `?${search.toString()}` : ''
  const response = await authAwareFetch(`${projectPath(projectKey)}/warehouse-management/deliveries${suffix}`, {
    headers: attachAuthHeaders(),
  })
  if (!response.ok) {
    const message = await response.text()
    throw new Error(message || `读取库管发货记录失败: ${response.status}`)
  }
  return response.json()
}

export async function confirmTubeWarehouseDeliveryWarehouse(projectKey, deliveryId, payload) {
  const response = await authAwareFetch(`${projectPath(projectKey)}/warehouse-management/deliveries/${encodeURIComponent(String(deliveryId || ''))}/warehouse`, {
    method: 'POST',
    headers: attachAuthHeaders(JSON_HEADERS),
    body: JSON.stringify(payload || {}),
  })
  if (!response.ok) {
    const message = await response.text()
    throw new Error(message || `库管确认失败: ${response.status}`)
  }
  return response.json()
}

export function getPageShowcasePublicUrl(projectKey = 'page_showcase', fileName = '') {
  const encodedFileName = encodeURIComponent(String(fileName || ''))
  const relative = `${projectPath(projectKey)}/page-showcase/public-html/${encodedFileName}`
  if (typeof window === 'undefined') return relative
  return new URL(relative, window.location.origin).toString()
}

export async function extractSpringFestivalJson(projectKey, file, options = {}) {
  if (!file) {
    throw new Error('请先选择 xlsx 文件')
  }
  const formData = new FormData()
  formData.append('file', file)
  if (options.sheetName) formData.append('sheet_name', options.sheetName)
  formData.append('keep_diff_cell', String(options.keepDiffCell ?? true))
  formData.append('compute_diff', String(options.computeDiff ?? true))
  formData.append('normalize_metric', String(options.normalizeMetric ?? true))

  const response = await authAwareFetch(`${projectPath(projectKey)}/spring-festival/extract-json`, {
    method: 'POST',
    headers: attachAuthHeaders({}, false),
    body: formData,
  })
  if (!response.ok) {
    let message = ''
    try {
      const payload = await response.json()
      const detail = payload?.detail
      if (typeof detail === 'string') {
        message = detail
      } else if (detail && typeof detail === 'object') {
        const base = detail.message || '解析 Excel 失败'
        const issues = Array.isArray(detail?.validation?.issues) ? detail.validation.issues : []
        message = issues.length ? `${base}：${issues.join('；')}` : base
      }
    } catch {
      message = await response.text()
    }
    throw new Error(message || `解析 Excel 失败: ${response.status}`)
  }
  return response.json()
}

export async function getMonthlyDataPullWorkspace(projectKey) {
  const response = await authAwareFetch(`${projectPath(projectKey)}/monthly-data-pull/workspace`, {
    headers: attachAuthHeaders(),
  })
  if (!response.ok) {
    const message = await response.text()
    throw new Error(message || `读取导表工作目录失败: ${response.status}`)
  }
  return response.json()
}

export async function listMonthlyDataPullFiles(projectKey, bucket) {
  const response = await authAwareFetch(
    `${projectPath(projectKey)}/monthly-data-pull/files?bucket=${encodeURIComponent(bucket || '')}`,
    { headers: attachAuthHeaders() },
  )
  if (!response.ok) {
    const message = await response.text()
    throw new Error(message || `读取目录文件失败: ${response.status}`)
  }
  return response.json()
}

export async function uploadMonthlyDataPullFiles(projectKey, bucket, files = []) {
  if (!Array.isArray(files) || files.length === 0) {
    throw new Error('请先选择要上传的文件')
  }
  const formData = new FormData()
  for (const file of files) {
    formData.append('files', file)
  }
  const response = await authAwareFetch(
    `${projectPath(projectKey)}/monthly-data-pull/files/upload?bucket=${encodeURIComponent(bucket || '')}`,
    {
      method: 'POST',
      headers: attachAuthHeaders({}, false),
      body: formData,
    },
  )
  if (!response.ok) {
    const message = await response.text()
    throw new Error(message || `上传文件失败: ${response.status}`)
  }
  return response.json()
}

export async function analyzeMonthlyDataPullMapping(projectKey, file) {
  if (!file) throw new Error('请先选择映射文件')
  const formData = new FormData()
  formData.append('file', file)
  const response = await authAwareFetch(`${projectPath(projectKey)}/monthly-data-pull/analyze-mapping`, {
    method: 'POST',
    headers: attachAuthHeaders({}, false),
    body: formData,
  })
  if (!response.ok) {
    const message = await response.text()
    throw new Error(message || `解析映射失败: ${response.status}`)
  }
  return response.json()
}

export async function getMonthlyDataPullSheets(projectKey, bucket, file) {
  if (!file) throw new Error('请先选择文件')
  const formData = new FormData()
  formData.append('file', file)
  const response = await authAwareFetch(
    `${projectPath(projectKey)}/monthly-data-pull/get-sheets?bucket=${encodeURIComponent(bucket || '')}`,
    {
      method: 'POST',
      headers: attachAuthHeaders({}, false),
      body: formData,
    },
  )
  if (!response.ok) {
    const message = await response.text()
    throw new Error(message || `读取工作表失败: ${response.status}`)
  }
  return response.json()
}

export async function executeMonthlyDataPull(projectKey, payload) {
  const response = await authAwareFetch(`${projectPath(projectKey)}/monthly-data-pull/execute`, {
    method: 'POST',
    headers: attachAuthHeaders(JSON_HEADERS),
    body: JSON.stringify(payload || {}),
  })
  if (!response.ok) {
    const message = await response.text()
    throw new Error(message || `执行导表失败: ${response.status}`)
  }
  return response.json()
}

export async function clearMonthlyDataPullWorkspace(projectKey, includeMapping = false) {
  const query = includeMapping ? '?include_mapping=true' : ''
  const response = await authAwareFetch(`${projectPath(projectKey)}/monthly-data-pull/clear-workspace${query}`, {
    method: 'POST',
    headers: attachAuthHeaders(JSON_HEADERS),
    body: JSON.stringify({}),
  })
  if (!response.ok) {
    const message = await response.text()
    throw new Error(message || `清空目录失败: ${response.status}`)
  }
  return response.json()
}

export async function downloadMonthlyDataPullOutputsZip(projectKey, files = []) {
  const params = new URLSearchParams()
  if (Array.isArray(files)) {
    for (const name of files) {
      const trimmed = String(name || '').trim()
      if (trimmed) params.append('files', trimmed)
    }
  }
  const query = params.toString()
  const url = `${projectPath(projectKey)}/monthly-data-pull/download-outputs-zip${query ? `?${query}` : ''}`
  const response = await authAwareFetch(url, {
    headers: attachAuthHeaders(),
  })
  if (!response.ok) {
    const message = await response.text()
    throw new Error(message || `打包下载失败: ${response.status}`)
  }
  const blob = await response.blob()
  const disposition = response.headers.get('content-disposition') || ''
  const matched = disposition.match(/filename="?([^"]+)"?/i)
  return {
    blob,
    filename: matched?.[1] || 'monthly_data_pull_outputs.zip',
  }
}

export function buildMonthlyDataPullDownloadUrl(projectKey, filename) {
  return `${projectPath(projectKey)}/monthly-data-pull/download/${encodeURIComponent(filename || '')}`
}

export async function downloadMonthlyDataPullOutputFile(projectKey, filename) {
  const response = await authAwareFetch(buildMonthlyDataPullDownloadUrl(projectKey, filename), {
    headers: attachAuthHeaders(),
  })
  if (!response.ok) {
    const message = await response.text()
    throw new Error(message || `下载文件失败: ${response.status}`)
  }
  const blob = await response.blob()
  const disposition = response.headers.get('content-disposition') || ''
  const matched = disposition.match(/filename="?([^"]+)"?/i)
  return {
    blob,
    filename: matched?.[1] || filename || 'download.bin',
  }
}

export async function inspectMonthlyDataShowFile(projectKey, file) {
  if (!file) throw new Error('请先选择文件')
  const formData = new FormData()
  formData.append('file', file)
  const response = await authAwareFetch(`${projectPath(projectKey)}/monthly-data-show/inspect`, {
    method: 'POST',
    headers: attachAuthHeaders({}, false),
    body: formData,
  })
  if (!response.ok) {
    const message = await response.text()
    throw new Error(message || `读取可选项失败: ${response.status}`)
  }
  return response.json()
}

export async function extractMonthlyDataShowCsv(
  projectKey,
  file,
  companies = [],
  fields = [],
  sourceColumns = [],
  extractionRuleIds = [],
  reportYear = null,
  reportMonth = null,
  constantsEnabled = false,
  constantRules = [],
) {
  if (!file) throw new Error('请先选择文件')
  const formData = new FormData()
  formData.append('file', file)
  for (const company of companies || []) {
    formData.append('companies', company)
  }
  for (const field of fields || []) {
    formData.append('fields', field)
  }
  for (const sourceColumn of sourceColumns || []) {
    formData.append('source_columns', sourceColumn)
  }
  for (const ruleId of extractionRuleIds || []) {
    formData.append('extraction_rule_ids', ruleId)
  }
  if (Number.isInteger(reportYear)) {
    formData.append('report_year', String(reportYear))
  }
  if (Number.isInteger(reportMonth)) {
    formData.append('report_month', String(reportMonth))
  }
  formData.append('constants_enabled', String(Boolean(constantsEnabled)))
  formData.append('constant_rules_json', JSON.stringify(Array.isArray(constantRules) ? constantRules : []))
  const response = await authAwareFetch(`${projectPath(projectKey)}/monthly-data-show/extract-csv`, {
    method: 'POST',
    headers: attachAuthHeaders({}, false),
    body: formData,
  })
  if (!response.ok) {
    const message = await response.text()
    throw new Error(message || `提取 CSV 失败: ${response.status}`)
  }
  const blob = await response.blob()
  const disposition = response.headers.get('content-disposition') || ''
  const matched = disposition.match(/filename=\"?([^\"]+)\"?/i)
  const semiCalculatedCompleted = Number.parseInt(response.headers.get('x-monthly-semi-calculated-completed') || '0', 10)
  const jinpuHeatingAreaAdjusted = Number.parseInt(response.headers.get('x-monthly-jinpu-heating-area-adjusted') || '0', 10)
  const itemExcludeHits = Number.parseInt(response.headers.get('x-monthly-item-exclude-hits') || '0', 10)
  const itemRenameHits = Number.parseInt(response.headers.get('x-monthly-item-rename-hits') || '0', 10)
  const constantsInjected = Number.parseInt(response.headers.get('x-monthly-constants-injected') || '0', 10)
  const extractedTotalRows = Number.parseInt(response.headers.get('x-monthly-extracted-total-rows') || '0', 10)
  return {
    blob,
    filename: matched?.[1] || 'monthly_data_show_extract.csv',
    stats: {
      semiCalculatedCompleted: Number.isFinite(semiCalculatedCompleted) ? semiCalculatedCompleted : 0,
      jinpuHeatingAreaAdjusted: Number.isFinite(jinpuHeatingAreaAdjusted) ? jinpuHeatingAreaAdjusted : 0,
      itemExcludeHits: Number.isFinite(itemExcludeHits) ? itemExcludeHits : 0,
      itemRenameHits: Number.isFinite(itemRenameHits) ? itemRenameHits : 0,
      constantsInjected: Number.isFinite(constantsInjected) ? constantsInjected : 0,
      extractedTotalRows: Number.isFinite(extractedTotalRows) ? extractedTotalRows : 0,
    },
  }
}

export async function importMonthlyDataShowCsv(projectKey, file) {
  if (!file) throw new Error('请先选择 CSV 文件')
  const formData = new FormData()
  formData.append('file', file)
  const response = await authAwareFetch(`${projectPath(projectKey)}/monthly-data-show/import-csv`, {
    method: 'POST',
    headers: attachAuthHeaders({}, false),
    body: formData,
  })
  if (!response.ok) {
    const message = await response.text()
    throw new Error(message || `CSV 入库失败: ${response.status}`)
  }
  return response.json()
}

export async function getMonthlyDataShowQueryOptions(projectKey) {
  const response = await authAwareFetch(`${projectPath(projectKey)}/monthly-data-show/query-options`, {
    headers: attachAuthHeaders(),
    cache: 'no-store',
  })
  if (!response.ok) {
    const message = await response.text()
    throw new Error(message || `读取查询筛选项失败: ${response.status}`)
  }
  return response.json()
}

export async function queryMonthlyDataShow(projectKey, payload = {}) {
  const response = await authAwareFetch(`${projectPath(projectKey)}/monthly-data-show/query`, {
    method: 'POST',
    headers: attachAuthHeaders(JSON_HEADERS),
    body: JSON.stringify(payload || {}),
  })
  if (!response.ok) {
    const message = await response.text()
    throw new Error(message || `查询月报数据失败: ${response.status}`)
  }
  return response.json()
}

export async function queryMonthlyDataShowComparison(projectKey, payload = {}) {
  const response = await authAwareFetch(`${projectPath(projectKey)}/monthly-data-show/query-comparison`, {
    method: 'POST',
    headers: attachAuthHeaders(JSON_HEADERS),
    body: JSON.stringify(payload || {}),
  })
  if (!response.ok) {
    const message = await response.text()
    throw new Error(message || `查询月报同比环比失败: ${response.status}`)
  }
  return response.json()
}

export async function queryMonthlyDataShowAiChat(projectKey, payload = {}) {
  const response = await authAwareFetch(`${projectPath(projectKey)}/monthly-data-show/ai-chat/query`, {
    method: 'POST',
    headers: attachAuthHeaders(JSON_HEADERS),
    body: JSON.stringify(payload || {}),
  })
  if (!response.ok) {
    const message = await response.text()
    throw new Error(message || `月报对话查询失败: ${response.status}`)
  }
  return response.json()
}

export async function queryMonthlyDataShowDialogChat(projectKey, payload = {}) {
  const requestUrl = `${projectPath(projectKey)}/monthly-data-show/ai-chat/dialog`
  const response = await fetchWithDevChatFallback(requestUrl, {
    method: 'POST',
    headers: attachAuthHeaders(JSON_HEADERS),
    body: JSON.stringify(payload || {}),
  })
  if (!response.ok) {
    const message = await response.text()
    throw new Error(message || `月报页面聊天失败: ${response.status} (${requestUrl})`)
  }
  return response.json()
}

export async function startMonthlyDataShowAiReport(projectKey, payload = {}) {
  const response = await authAwareFetch(`${projectPath(projectKey)}/monthly-data-show/ai-report/start`, {
    method: 'POST',
    headers: attachAuthHeaders(JSON_HEADERS),
    body: JSON.stringify(payload || {}),
  })
  if (!response.ok) {
    const message = await response.text()
    throw new Error(message || `启动月报 AI 报告失败: ${response.status}`)
  }
  return response.json()
}

export async function getMonthlyDataShowAiReport(projectKey, jobId) {
  if (!jobId) throw new Error('缺少月报 AI 报告任务 ID')
  const response = await authAwareFetch(
    `${projectPath(projectKey)}/monthly-data-show/ai-report/${encodeURIComponent(jobId)}`,
    {
      headers: attachAuthHeaders(),
    },
  )
  if (!response.ok) {
    const message = await response.text()
    throw new Error(message || `获取月报 AI 报告失败: ${response.status}`)
  }
  return response.json()
}

// 网关错误可能返回 HTML；保留 HTTP 状态，避免 JSON 解析错误掩盖实际原因。
async function parseEfficiencyUploadResponse(response, fallbackMessage) {
  const body = await response.text()
  let result = null
  try {
    result = JSON.parse(body)
  } catch {
    // 非 JSON 错误统一在下方按 HTTP 状态提示，不向页面输出 HTML。
  }
  const status = `HTTP ${response.status}`
  if (response.status === 413) {
    throw new Error(`上传文件超过服务器允许的大小（${status}），请检查各层 Nginx 的 client_max_body_size 配置`)
  }
  if (response.status === 502 || response.status === 503) {
    throw new Error(`报表解析服务暂不可用（${status}），请检查后端服务及反向代理`)
  }
  if (response.status === 504) {
    throw new Error(`报表解析请求超时（${status}），请检查后端解析耗时及代理超时配置`)
  }
  if (!result || typeof result !== 'object' || Array.isArray(result)) {
    throw new Error(`服务器未返回有效 JSON（${status}），请检查 API 路由、反向代理及服务日志`)
  }
  if (!response.ok || !result.ok) {
    const detail = typeof result.detail === 'string' ? result.detail : ''
    throw new Error(`${result.message || detail || fallbackMessage}（${status}）`)
  }
  return result
}

export async function uploadBeihaiEfficiencyReport(projectKey, file, bizDate) {
  const formData = new FormData()
  formData.append('file', file)
  formData.append('biz_date', bizDate)

  const response = await authAwareFetch(
    `${projectPath(projectKey)}/data_entry/beihai/parse_efficiency_report`,
    {
      method: 'POST',
      headers: attachAuthHeaders(),
      body: formData,
    },
  )
  return parseEfficiencyUploadResponse(response, '解析能效报表失败')
}

export async function uploadXianghaiEfficiencyReport(projectKey, file, bizDate) {
  const formData = new FormData()
  formData.append('file', file)
  formData.append('biz_date', bizDate)

  const response = await authAwareFetch(
    `${projectPath(projectKey)}/data_entry/xianghai/parse_efficiency_report`,
    {
      method: 'POST',
      headers: attachAuthHeaders(),
      body: formData,
    },
  )
  return parseEfficiencyUploadResponse(response, '解析香海能效报表失败')
}

export async function uploadGongreEfficiencyReport(projectKey, file, bizDate) {
  const formData = new FormData()
  formData.append('file', file)
  formData.append('biz_date', bizDate)

  const response = await authAwareFetch(
    `${projectPath(projectKey)}/data_entry/gongre/parse_efficiency_report`,
    {
      method: 'POST',
      headers: attachAuthHeaders(),
      body: formData,
    },
  )
  return parseEfficiencyUploadResponse(response, '解析供热公司能效报表失败')
}

export async function optimizeComplaintWorkbook(projectKey, file) {
  const formData = new FormData()
  formData.append('file', file)
  const response = await authAwareFetch(`${projectPath(projectKey)}/data_entry/complaints/optimize`, {
    method: 'POST',
    headers: attachAuthHeaders(),
    body: formData,
  })
  if (!response.ok) {
    throw new Error(await parseErrorDetail(response, `投诉报表处理失败 (${response.status})`))
  }
  return response.json()
}

export async function calculateComplaintStatistics(projectKey, file, bizDate) {
  const formData = new FormData()
  formData.append('file', file)
  formData.append('biz_date', bizDate)
  const response = await authAwareFetch(`${projectPath(projectKey)}/data_entry/complaints/statistics`, {
    method: 'POST', headers: attachAuthHeaders(), body: formData,
  })
  if (!response.ok) throw new Error(await parseErrorDetail(response, `投诉统计失败 (${response.status})`))
  return response.json()
}

export async function listSheets(projectKey, configFile) {
  const search = configFile ? `?config=${encodeURIComponent(configFile)}` : ''
  const response = await authAwareFetch(`${projectPath(projectKey)}/data_entry/sheets${search}`, {
    headers: attachAuthHeaders(),
  })
  if (!response.ok) {
    throw new Error(`加载表格列表失败: ${response.status}`)
  }
  return response.json()
}

export async function getSheetsSubmissionStatus(projectKey, configFile) {
  const search = configFile ? `?config=${encodeURIComponent(configFile)}` : ''
  const response = await authAwareFetch(
    `${projectPath(projectKey)}/data_entry/sheets/submission-status${search}`,
    {
      headers: attachAuthHeaders(),
    },
  )
  if (!response.ok) {
    // 静默失败，返回空状态
    console.warn('获取填报状态失败', response.status)
    return { ok: true, status: {} }
  }
  return response.json()
}

export async function getTemplate(projectKey, sheetKey, options = {}) {
  const { config, bizDate } = options
  const params = new URLSearchParams()
  if (config) params.set('config', config)
  if (bizDate) params.set('biz_date', bizDate)
  const search = params.toString() ? `?${params.toString()}` : ''
  const response = await authAwareFetch(
    `${projectPath(projectKey)}/data_entry/sheets/${encodeURIComponent(sheetKey)}/template${search}`,
    {
      headers: attachAuthHeaders(),
    },
  )
  if (!response.ok) {
    throw new Error(`加载模板失败: ${response.status}`)
  }
  return response.json()
}

export async function submitData(projectKey, sheetKey, payload, options = {}) {
  const { config } = options
  const search = config ? `?config=${encodeURIComponent(config)}` : ''
  const response = await authAwareFetch(
    `${projectPath(projectKey)}/data_entry/sheets/${encodeURIComponent(sheetKey)}/submit${search}`,
    {
      method: 'POST',
      headers: attachAuthHeaders(JSON_HEADERS),
      body: JSON.stringify(payload),
    },
  )
  if (!response.ok) {
    const message = await response.text()
    throw new Error(message || '提交数据失败')
  }
  return response.json()
}

export async function queryData(projectKey, sheetKey, payload, options = {}) {
  const { config } = options
  const search = config ? `?config=${encodeURIComponent(config)}` : ''
  // 附加请求ID（若外部未提供）
  const requestId = payload && payload.request_id
    ? String(payload.request_id)
    : `${Date.now()}_${Math.random().toString(36).slice(2,8)}`
  const enriched = { ...(payload || {}), request_id: requestId }
  const response = await authAwareFetch(
    `${projectPath(projectKey)}/data_entry/sheets/${encodeURIComponent(sheetKey)}/query${search}`,
    {
      method: 'POST',
      headers: attachAuthHeaders(JSON_HEADERS),
      body: JSON.stringify(enriched),
    },
  )
  if (!response.ok) {
    throw new Error(`查询数据失败: ${response.status}`)
  }
  const data = await response.json()
  return { ...data, __request_id: requestId }
}

export function resetProjectCache() {
  cachedProjects = null
  cachedProjectsToken = null
}

// 运行时表达式求值（审批渲染）
export async function evalSpec(projectKey, body, options = {}) {
  const url = normalized('/projects/daily_report_25_26/runtime/spec/eval')
  const response = await authAwareFetch(url, {
    method: 'POST',
    headers: attachAuthHeaders(JSON_HEADERS),
    body: JSON.stringify(body || {}),
    signal: options?.signal,
  })
  if (!response.ok) {
    const message = await response.text()
    throw new Error(message || `runtime eval 失败: ${response.status}`)
  }
  return response.json()
}

export async function evalSpecsBatch(projectKey, body, options = {}) {
  const url = normalized('/projects/daily_report_25_26/runtime/spec/eval-batch')
  const response = await authAwareFetch(url, {
    method: 'POST',
    headers: attachAuthHeaders(JSON_HEADERS),
    body: JSON.stringify(body || {}),
    signal: options?.signal,
  })
  if (!response.ok) {
    const message = await response.text()
    throw new Error(message || `runtime batch eval 失败: ${response.status}`)
  }
  return response.json()
}

export async function getWorkflowStatus(projectKey) {
  const response = await authAwareFetch(`${projectPath(projectKey)}/workflow/status`, {
    headers: attachAuthHeaders(),
  })
  if (!response.ok) {
    const message = await response.text()
    throw new Error(message || '获取审批进度失败')
  }
  return response.json()
}

export async function approveWorkflow(projectKey, payload) {
  const response = await authAwareFetch(`${projectPath(projectKey)}/workflow/approve`, {
    method: 'POST',
    headers: attachAuthHeaders(JSON_HEADERS),
    body: JSON.stringify(payload || {}),
  })
  if (!response.ok) {
    const message = await response.text()
    throw new Error(message || '提交审批状态失败')
  }
  return response.json()
}

export async function revokeWorkflow(projectKey, payload) {
  const response = await authAwareFetch(`${projectPath(projectKey)}/workflow/revoke`, {
    method: 'POST',
    headers: attachAuthHeaders(JSON_HEADERS),
    body: JSON.stringify(payload || {}),
  })
  if (!response.ok) {
    const message = await response.text()
    throw new Error(message || '取消批准失败')
  }
  return response.json()
}

export async function publishWorkflow(projectKey) {
  const response = await authAwareFetch(`${projectPath(projectKey)}/workflow/publish`, {
    method: 'POST',
    headers: attachAuthHeaders(JSON_HEADERS),
    body: JSON.stringify({ confirm: true }),
  })
  if (!response.ok) {
    const message = await response.text()
    throw new Error(message || '发布日报失败')
  }
  return response.json()
}

function normalizeNorthThreeScopeParam(val) {
  const clean = typeof val === 'string' ? val.trim() : ''
  if (
    clean === 'normal' ||
    clean === 'stop_report' ||
    clean === 'comparable' ||
    clean === 'include' ||
    clean === 'exclude'
  ) {
    return clean
  }
  return ''
}

export async function getDashboardData(projectKey, params = {}) {
  const showDate =
    typeof params.showDate === 'string' ? params.showDate : ''
  const northThreeScope = normalizeNorthThreeScopeParam(params.northThreeScope)
  const searchParams = new URLSearchParams({ show_date: showDate })
  if (northThreeScope) {
    searchParams.set('north_three_scope', northThreeScope)
  }
  const search = `?${searchParams.toString()}`
  const response = await authAwareFetch(`${projectPath(projectKey)}/dashboard${search}`, {
    headers: attachAuthHeaders(),
    signal: params.signal,
  })
  if (!response.ok) {
    const message = await response.text()
    throw new Error(message || `获取数据看板失败: ${response.status}`)
  }
  return response.json()
}

export async function getDashboardTemperatureTrend(projectKey, params = {}) {
  const showDate =
    typeof params.showDate === 'string' ? params.showDate : ''
  const startDate =
    typeof params.startDate === 'string' ? params.startDate : ''
  const endDate =
    typeof params.endDate === 'string' ? params.endDate : ''
  const search = new URLSearchParams({
    show_date: showDate,
    start_date: startDate,
    end_date: endDate,
  })
  const response = await authAwareFetch(`${projectPath(projectKey)}/dashboard/temperature/trend?${search.toString()}`, {
    headers: attachAuthHeaders(),
    signal: params.signal,
  })
  if (!response.ok) {
    const message = await response.text()
    throw new Error(message || `获取气温趋势失败: ${response.status}`)
  }
  return response.json()
}

export async function getDashboardNetworkWaterDumbbell(projectKey, params = {}) {
  const showDate = typeof params.showDate === 'string' ? params.showDate : (params.show_date || '')
  const northThreeScope = normalizeNorthThreeScopeParam(params.northThreeScope)
  const search = new URLSearchParams()
  if (showDate) {
    search.set('show_date', showDate)
  }
  if (northThreeScope) {
    search.set('north_three_scope', northThreeScope)
  }
  const queryStr = search.toString() ? `?${search.toString()}` : ''
  const response = await authAwareFetch(`${projectPath(projectKey)}/dashboard/network_water_dumbbell${queryStr}`, {
    headers: attachAuthHeaders(),
    signal: params.signal,
  })
  if (!response.ok) {
    const message = await response.text()
    throw new Error(message || `获取热网耗水量哑铃图失败: ${response.status}`)
  }
  return response.json()
}

// 获取数据看板主城区近 7 日热网损耗数据（汽网 / 高温水网）
export async function getDashboardNetworkLoss7d(projectKey, params = {}) {
  const showDate = typeof params.showDate === 'string' ? params.showDate : (params.show_date || '')
  const search = new URLSearchParams()
  if (showDate) {
    search.set('show_date', showDate)
  }
  if (params.days != null) {
    search.set('days', String(params.days))
  }
  const queryStr = search.toString() ? `?${search.toString()}` : ''
  const response = await authAwareFetch(`${projectPath(projectKey)}/dashboard/network_loss_7d${queryStr}`, {
    headers: attachAuthHeaders(),
    signal: params.signal,
  })
  if (!response.ok) {
    const message = await response.text()
    throw new Error(message || `获取主城区近7日热网损耗失败: ${response.status}`)
  }
  return response.json()
}

// 获取数据看板主城区供热联合评价双图数据（无权限限制，非测算期自动回退至最近有效日）
export async function getDashboardJointEvaluation(projectKey, params = {}) {
  const showDate = typeof params.showDate === 'string' ? params.showDate : (params.show_date || '')
  const search = new URLSearchParams()
  if (showDate) {
    search.set('show_date', showDate)
  }
  if (params.periodCount != null) {
    search.set('period_count', String(params.periodCount))
  }
  const queryStr = search.toString() ? `?${search.toString()}` : ''
  const response = await authAwareFetch(`${projectPath(projectKey)}/dashboard/joint_evaluation${queryStr}`, {
    headers: attachAuthHeaders({ Accept: 'application/json' }),
    signal: params.signal,
    cache: 'no-store',
  })
  if (!response.ok) {
    throw new Error(await parseErrorDetail(response, '获取主城区供热联合评价数据失败'))
  }
  return response.json()
}

export async function getDashboardBizDate(projectKey) {
  const response = await authAwareFetch(`${projectPath(projectKey)}/dashboard/date`, {
    headers: attachAuthHeaders(),
  })
  if (!response.ok) {
    const message = await response.text()
    throw new Error(message || `获取业务日期失败: ${response.status}`)
  }
  return response.json()
}

function dashboardCachePublishQuery(params) {
  if (params.startDate || params.endDate) {
    return new URLSearchParams({ start_date: params.startDate || '', end_date: params.endDate || '' }).toString()
  }
  return params.preset ? `preset=${encodeURIComponent(params.preset)}` : `days=${params.days || 7}`
}

export async function getDashboardCacheInventory(projectKey) {
  const response = await authAwareFetch(`${projectPath(projectKey)}/dashboard/cache/status`, { headers: attachAuthHeaders() })
  if (!response.ok) throw new Error(await response.text() || '读取缓存日期失败')
  return response.json()
}

export async function deleteDashboardCacheRange(projectKey, params) {
  const query = new URLSearchParams({ start_date: params.startDate, end_date: params.endDate })
  const response = await authAwareFetch(`${projectPath(projectKey)}/dashboard/cache/range?${query}`, { method: 'DELETE', headers: attachAuthHeaders() })
  if (!response.ok) throw new Error(await response.text() || '清除缓存失败')
  return response.json()
}

export async function publishDashboardCache(projectKey, params = {}) {
  const query = dashboardCachePublishQuery(params)
  const response = await authAwareFetch(`${projectPath(projectKey)}/dashboard/cache/publish?${query}`, {
    method: 'POST',
    headers: attachAuthHeaders(JSON_HEADERS),
    body: JSON.stringify({}),
  })
  if (!response.ok) {
    const message = await response.text()
    throw new Error(message || `发布缓存失败: ${response.status}`)
  }
  return response.json()
}

export async function getCachePublishStatus(projectKey) {
  const response = await authAwareFetch(`${projectPath(projectKey)}/dashboard/cache/publish/status`, {
    headers: attachAuthHeaders(),
  })
  if (!response.ok) {
    const message = await response.text()
    throw new Error(message || `获取缓存任务状态失败: ${response.status}`)
  }
  return response.json()
}

export async function cancelCachePublishJob(projectKey) {
  const response = await authAwareFetch(`${projectPath(projectKey)}/dashboard/cache/publish/cancel`, {
    method: 'POST',
    headers: attachAuthHeaders(JSON_HEADERS),
    body: JSON.stringify({}),
  })
  if (!response.ok) {
    const message = await response.text()
    throw new Error(message || `发布缓存失败: ${response.status}`)
  }
  return response.json()
}

export async function refreshDashboardCache(projectKey, params = {}) {
  const showDate = typeof params.showDate === 'string' ? params.showDate : ''
  const search = `?show_date=${encodeURIComponent(showDate)}`
  const response = await authAwareFetch(`${projectPath(projectKey)}/dashboard/cache/refresh${search}`, {
    method: 'POST',
    headers: attachAuthHeaders(JSON_HEADERS),
    body: JSON.stringify({}),
  })
  if (!response.ok) {
    const message = await response.text()
    throw new Error(message || `刷新缓存失败: ${response.status}`)
  }
  return response.json()
}

export async function disableDashboardCache(projectKey) {
  const response = await authAwareFetch(`${projectPath(projectKey)}/dashboard/cache`, {
    method: 'DELETE',
    headers: attachAuthHeaders(),
  })
  if (!response.ok) {
    const message = await response.text()
    throw new Error(message || `禁用缓存失败: ${response.status}`)
  }
  return response.json()
}

// 全局管理中心与看板导入共用同一份气温来源配置。
export async function getTemperatureImportConfig(projectKey) {
  const response = await authAwareFetch(`${projectPath(projectKey)}/dashboard/temperature/config`, {
    headers: attachAuthHeaders(),
  })
  if (!response.ok) throw new Error(await parseErrorDetail(response, '读取气温 API 配置失败'))
  return response.json()
}

export async function saveTemperatureImportConfig(projectKey, apiUrl) {
  const response = await authAwareFetch(`${projectPath(projectKey)}/dashboard/temperature/config`, {
    method: 'PUT',
    headers: attachAuthHeaders(JSON_HEADERS),
    body: JSON.stringify({ api_url: apiUrl }),
  })
  if (!response.ok) throw new Error(await parseErrorDetail(response, '保存气温 API 配置失败'))
  return response.json()
}

export async function getTemperatureAutoImportStatus(projectKey) {
  const response = await authAwareFetch(`${projectPath(projectKey)}/dashboard/temperature/auto-import/status`, {
    headers: attachAuthHeaders(),
  })
  if (!response.ok) throw new Error(await parseErrorDetail(response, '读取气温自动获取状态失败'))
  return response.json()
}

export async function saveTemperatureAutoImportConfig(projectKey, payload) {
  const response = await authAwareFetch(`${projectPath(projectKey)}/dashboard/temperature/auto-import/config`, {
    method: 'PUT',
    headers: attachAuthHeaders(JSON_HEADERS),
    body: JSON.stringify(payload || {}),
  })
  if (!response.ok) throw new Error(await parseErrorDetail(response, '保存气温自动获取设置失败'))
  return response.json()
}

export async function runTemperatureImportNow(projectKey) {
  const response = await authAwareFetch(`${projectPath(projectKey)}/dashboard/temperature/auto-import/run`, {
    method: 'POST',
    headers: attachAuthHeaders(JSON_HEADERS),
    body: JSON.stringify({}),
  })
  if (!response.ok) throw new Error(await parseErrorDetail(response, '执行气温导入失败'))
  return response.json()
}

export async function clearTemperatureAutoImportHistory(projectKey, scope = 'failed') {
  const response = await authAwareFetch(`${projectPath(projectKey)}/dashboard/temperature/auto-import/history/clear`, {
    method: 'POST',
    headers: attachAuthHeaders(JSON_HEADERS),
    body: JSON.stringify({ scope }),
  })
  if (!response.ok) throw new Error(await parseErrorDetail(response, '清理气温导入历史失败'))
  return response.json()
}

export async function getEnsembleTemperatureImportConfig(projectKey) {
  const response = await authAwareFetch(`${projectPath(projectKey)}/dashboard/temperature/ensemble/config`, {
    headers: attachAuthHeaders(),
  })
  if (!response.ok) throw new Error(await parseErrorDetail(response, '读取 35 天预报 API 配置失败'))
  return response.json()
}

export async function saveEnsembleTemperatureImportConfig(projectKey, apiUrl) {
  const response = await authAwareFetch(`${projectPath(projectKey)}/dashboard/temperature/ensemble/config`, {
    method: 'PUT',
    headers: attachAuthHeaders(JSON_HEADERS),
    body: JSON.stringify({ api_url: apiUrl }),
  })
  if (!response.ok) throw new Error(await parseErrorDetail(response, '保存 35 天预报 API 配置失败'))
  return response.json()
}

export async function getEnsembleTemperatureAutoImportStatus(projectKey) {
  const response = await authAwareFetch(`${projectPath(projectKey)}/dashboard/temperature/ensemble/auto-import/status`, {
    headers: attachAuthHeaders(),
  })
  if (!response.ok) throw new Error(await parseErrorDetail(response, '读取 35 天预报自动获取状态失败'))
  return response.json()
}

export async function saveEnsembleTemperatureAutoImportConfig(projectKey, payload) {
  const response = await authAwareFetch(`${projectPath(projectKey)}/dashboard/temperature/ensemble/auto-import/config`, {
    method: 'PUT',
    headers: attachAuthHeaders(JSON_HEADERS),
    body: JSON.stringify(payload || {}),
  })
  if (!response.ok) throw new Error(await parseErrorDetail(response, '保存 35 天预报自动获取设置失败'))
  return response.json()
}

export async function runEnsembleTemperatureImportNow(projectKey) {
  const response = await authAwareFetch(`${projectPath(projectKey)}/dashboard/temperature/ensemble/auto-import/run`, {
    method: 'POST',
    headers: attachAuthHeaders(JSON_HEADERS),
    body: JSON.stringify({}),
  })
  if (!response.ok) throw new Error(await parseErrorDetail(response, '执行 35 天预报导入失败'))
  return response.json()
}

export async function clearEnsembleTemperatureAutoImportHistory(projectKey, scope = 'failed') {
  const response = await authAwareFetch(`${projectPath(projectKey)}/dashboard/temperature/ensemble/auto-import/history/clear`, {
    method: 'POST',
    headers: attachAuthHeaders(JSON_HEADERS),
    body: JSON.stringify({ scope }),
  })
  if (!response.ok) throw new Error(await parseErrorDetail(response, '清理 35 天预报导入历史失败'))
  return response.json()
}

export async function importTemperatureData(projectKey) {
  const response = await authAwareFetch(`${projectPath(projectKey)}/dashboard/temperature/import`, {
    method: 'POST',
    headers: attachAuthHeaders(JSON_HEADERS),
    body: JSON.stringify({}),
  })
  if (!response.ok) {
    const message = await response.text()
    throw new Error(message || `获取气温数据失败: ${response.status}`)
  }
  return response.json()
}

export async function commitTemperatureData(projectKey) {
  const response = await authAwareFetch(`${projectPath(projectKey)}/dashboard/temperature/import/commit`, {
    method: 'POST',
    headers: attachAuthHeaders(JSON_HEADERS),
    body: JSON.stringify({}),
  })
  if (!response.ok) {
    const message = await response.text()
    throw new Error(message || `写入气温数据失败: ${response.status}`)
  }
  return response.json()
}

export async function getDataAnalysisSchema(projectKey, options = {}) {
  const { config } = options
  const search = config ? `?config=${encodeURIComponent(config)}` : ''
  const response = await authAwareFetch(
    `${projectPath(projectKey)}/data_analysis/schema${search}`,
    { headers: attachAuthHeaders(), cache: 'no-store' },
  )
  if (!response.ok) {
    const message = await response.text()
    throw new Error(message || `获取数据分析配置失败: ${response.status}`)
  }
  return response.json()
}

export async function runDataAnalysis(projectKey, payload, options = {}) {
  const { config } = options
  const search = config ? `?config=${encodeURIComponent(config)}` : ''
  const response = await authAwareFetch(
    `${projectPath(projectKey)}/data_analysis/query${search}`,
    {
      method: 'POST',
      headers: attachAuthHeaders(JSON_HEADERS),
      body: JSON.stringify(payload || {}),
    },
  )
  if (!response.ok) {
    const message = await response.text()
    throw new Error(message || `执行数据分析失败: ${response.status}`)
  }
  return response.json()
}

export async function runDataAnalysisBatch(projectKey, payload, options = {}) {
  const { config } = options
  const search = config ? `?config=${encodeURIComponent(config)}` : ''
  const response = await authAwareFetch(
    `${projectPath(projectKey)}/data_analysis/query-batch${search}`,
    {
      method: 'POST',
      headers: attachAuthHeaders(JSON_HEADERS),
      body: JSON.stringify(payload || {}),
    },
  )
  if (!response.ok) {
    const message = await response.text()
    throw new Error(message || `执行批量数据分析失败: ${response.status}`)
  }
  return response.json()
}

export async function getDataAnalysisAiReport(projectKey, jobId) {
  if (!jobId) {
    throw new Error('缺少智能报告任务 ID')
  }
  const response = await authAwareFetch(
    `${projectPath(projectKey)}/data_analysis/ai_report/${encodeURIComponent(jobId)}`,
    {
      headers: attachAuthHeaders(),
    },
  )
  if (!response.ok) {
    const message = await response.text()
    throw new Error(message || `获取智能报告失败: ${response.status}`)
  }
  return response.json()
}

export async function runDataAnalysisDialogChat(projectKey, payload = {}) {
  const requestUrl = `${projectPath(projectKey)}/data_analysis/ai-chat/dialog`
  const response = await fetchWithDevChatFallback(requestUrl, {
    method: 'POST',
    headers: attachAuthHeaders(JSON_HEADERS),
    body: JSON.stringify(payload || {}),
  })
  if (!response.ok) {
    const message = await response.text()
    throw new Error(message || `数据分析聊天失败: ${response.status} (${requestUrl})`)
  }
  return response.json()
}

export async function getAiSettings(projectKey) {
  const response = await authAwareFetch(`${projectPath(projectKey)}/data_analysis/ai_settings`, {
    headers: attachAuthHeaders(),
    cache: 'no-store',
  })
  if (!response.ok) {
    const message = await response.text()
    throw new Error(message || `获取智能体配置失败: ${response.status}`)
  }
  return response.json()
}

export async function updateAiSettings(projectKey, payload) {
  const response = await authAwareFetch(`${projectPath(projectKey)}/data_analysis/ai_settings`, {
    method: 'POST',
    headers: attachAuthHeaders(JSON_HEADERS),
    body: JSON.stringify({
      api_keys: Array.isArray(payload?.api_keys) ? payload.api_keys : [],
      model: payload?.model ?? '',
      provider: payload?.provider ?? 'gemini',
      newapi_base_url: payload?.newapi_base_url ?? '',
      newapi_api_keys: Array.isArray(payload?.newapi_api_keys) ? payload.newapi_api_keys : [],
      newapi_model: payload?.newapi_model ?? '',
      providers: Array.isArray(payload?.providers) ? payload.providers : [],
      active_provider_id: payload?.active_provider_id ?? '',
      instruction_daily: payload?.instruction_daily ?? payload?.instruction,
      instruction_monthly: payload?.instruction_monthly,
      report_mode: payload?.report_mode ?? 'full',
      enable_validation: payload?.enable_validation ?? true,
      allow_non_admin_report: payload?.allow_non_admin_report ?? false,
      show_chat_bubble: payload?.show_chat_bubble ?? true,
    }),
  })
  if (!response.ok) {
    const message = await response.text()
    throw new Error(message || `保存智能体配置失败: ${response.status}`)
  }
  return response.json()
}

export async function testAiSettings(projectKey, payload) {
  const response = await authAwareFetch(`${projectPath(projectKey)}/data_analysis/ai_settings/test`, {
    method: 'POST',
    headers: attachAuthHeaders(JSON_HEADERS),
    body: JSON.stringify({
      provider: payload?.provider ?? 'gemini',
      api_keys: Array.isArray(payload?.api_keys) ? payload.api_keys : [],
      model: payload?.model ?? '',
      newapi_base_url: payload?.newapi_base_url ?? '',
      newapi_api_keys: Array.isArray(payload?.newapi_api_keys) ? payload.newapi_api_keys : [],
      newapi_model: payload?.newapi_model ?? '',
      providers: Array.isArray(payload?.providers) ? payload.providers : [],
      active_provider_id: payload?.active_provider_id ?? '',
    }),
  })
  if (!response.ok) {
    const message = await response.text()
    throw new Error(message || `测试智能体配置失败: ${response.status}`)
  }
  return response.json()
}

export async function getUnitAnalysisMetrics(projectKey, params = {}) {
  const { config, unit_key: unitKey } = params
  const searchParams = new URLSearchParams()
  if (config) searchParams.set('config', config)
  if (unitKey) searchParams.set('unit_key', unitKey)
  const response = await authAwareFetch(
    `${projectPath(projectKey)}/data_entry/analysis/metrics?${searchParams.toString()}`,
    { headers: attachAuthHeaders() },
  )
  if (!response.ok) {
    const message = await response.text()
    throw new Error(message || `获取本单位分析指标失败: ${response.status}`)
  }
  return response.json()
}

export async function getValidationMasterSwitch(projectKey) {
  const response = await authAwareFetch(`${projectPath(projectKey)}/data_entry/validation/master-switch`, {
    headers: attachAuthHeaders(),
  })
  if (!response.ok) {
    const message = await response.text()
    throw new Error(message || `获取全局校验状态失败: ${response.status}`)
  }
  return response.json()
}

export async function setValidationMasterSwitch(projectKey, enabled) {
  const response = await authAwareFetch(`${projectPath(projectKey)}/data_entry/validation/master-switch`, {
    method: 'POST',
    headers: attachAuthHeaders(JSON_HEADERS),
    body: JSON.stringify({ validation_enabled: Boolean(enabled) }),
  })
  if (!response.ok) {
    const message = await response.text()
    throw new Error(message || `更新全局校验状态失败: ${response.status}`)
  }
  return response.json()
}

export async function getSheetValidationSwitch(projectKey, sheetKey, options = {}) {
  const { config } = options
  const search = config ? `?config=${encodeURIComponent(config)}` : ''
  const response = await authAwareFetch(
    `${projectPath(projectKey)}/data_entry/sheets/${encodeURIComponent(sheetKey)}/validation-switch${search}`,
    {
      headers: attachAuthHeaders(),
    },
  )
  if (!response.ok) {
    const message = await response.text()
    throw new Error(message || `获取表级校验状态失败: ${response.status}`)
  }
  return response.json()
}

export async function setSheetValidationSwitch(projectKey, sheetKey, enabled, options = {}) {
  const { config } = options
  const search = config ? `?config=${encodeURIComponent(config)}` : ''
  const response = await authAwareFetch(
    `${projectPath(projectKey)}/data_entry/sheets/${encodeURIComponent(sheetKey)}/validation-switch${search}`,
    {
      method: 'POST',
      headers: attachAuthHeaders(JSON_HEADERS),
      body: JSON.stringify({ validation_enabled: Boolean(enabled) }),
    },
  )
  if (!response.ok) {
    const message = await response.text()
    throw new Error(message || `更新表级校验状态失败: ${response.status}`)
  }
  return response.json()
}

export async function getSheetAiSwitch(projectKey, sheetKey, options = {}) {
  const { config } = options
  const search = config ? `?config=${encodeURIComponent(config)}` : ''
  const response = await authAwareFetch(
    `${projectPath(projectKey)}/data_entry/sheets/${encodeURIComponent(sheetKey)}/ai-switch${search}`,
    {
      headers: attachAuthHeaders(),
    },
  )
  if (!response.ok) {
    const message = await response.text()
    throw new Error(message || `获取表级 AI 开关失败: ${response.status}`)
  }
  return response.json()
}

export async function setSheetAiSwitch(projectKey, sheetKey, enabled, options = {}) {
  const { config } = options
  const search = config ? `?config=${encodeURIComponent(config)}` : ''
  const response = await authAwareFetch(
    `${projectPath(projectKey)}/data_entry/sheets/${encodeURIComponent(sheetKey)}/ai-switch${search}`,
    {
      method: 'POST',
      headers: attachAuthHeaders(JSON_HEADERS),
      body: JSON.stringify({ ai_report_enabled: Boolean(enabled) }),
    },
  )
  if (!response.ok) {
    const message = await response.text()
    throw new Error(message || `更新表级 AI 开关失败: ${response.status}`)
  }
  return response.json()
}

export async function getAdminOverview(projectKey = 'daily_report_25_26') {
  const search = `?project_key=${encodeURIComponent(projectKey)}`
  const response = await authAwareFetch(normalized(`/admin/overview${search}`), {
    headers: attachAuthHeaders(),
  })
  if (!response.ok) {
    const message = await response.text()
    throw new Error(message || `获取管理后台概览失败: ${response.status}`)
  }
  return response.json()
}

export async function listAdminProjects() {
  const response = await authAwareFetch(normalized('/admin/projects'), {
    headers: attachAuthHeaders(),
  })
  if (!response.ok) {
    const message = await response.text()
    throw new Error(message || `获取项目列表失败: ${response.status}`)
  }
  return response.json()
}

export async function getAdminProjectSubmitPermissions(projectKey = 'daily_report_25_26') {
  const response = await authAwareFetch(
    normalized(`/admin/projects/${encodeURIComponent(projectKey)}/submit-permissions`),
    {
      headers: attachAuthHeaders(),
    },
  )
  if (!response.ok) {
    const message = await response.text()
    throw new Error(message || `获取提交权限列表失败: ${response.status}`)
  }
  return response.json()
}

export async function setAdminProjectSubmitPermission(
  projectKey = 'daily_report_25_26',
  groupName,
  canSubmit,
) {
  const response = await authAwareFetch(
    normalized(`/admin/projects/${encodeURIComponent(projectKey)}/submit-permissions`),
    {
      method: 'POST',
      headers: attachAuthHeaders(JSON_HEADERS),
      body: JSON.stringify({
        group_name: groupName,
        can_submit: Boolean(canSubmit),
      }),
    },
  )
  if (!response.ok) {
    const message = await response.text()
    throw new Error(message || `更新提交权限失败: ${response.status}`)
  }
  return response.json()
}

export async function getAdminProjectPageAccessGroups(projectKey, pageKey) {
  const response = await authAwareFetch(
    normalized(
      `/admin/projects/${encodeURIComponent(projectKey)}/page-access-groups?page_key=${encodeURIComponent(pageKey)}`,
    ),
    {
      headers: attachAuthHeaders(),
    },
  )
  if (!response.ok) {
    const message = await response.text()
    throw new Error(message || `获取页面访问用户组失败: ${response.status}`)
  }
  return response.json()
}

export async function setAdminProjectPageAccessGroup(projectKey, pageKey, groupName, hasAccess) {
  const response = await authAwareFetch(
    normalized(
      `/admin/projects/${encodeURIComponent(projectKey)}/page-access-groups?page_key=${encodeURIComponent(pageKey)}`,
    ),
    {
      method: 'POST',
      headers: attachAuthHeaders(JSON_HEADERS),
      body: JSON.stringify({
        group_name: groupName,
        has_access: Boolean(hasAccess),
      }),
    },
  )
  if (!response.ok) {
    const message = await response.text()
    throw new Error(message || `更新页面访问用户组失败: ${response.status}`)
  }
  return response.json()
}

export async function listAdminFileDirectories() {
  const response = await authAwareFetch(normalized('/admin/files/directories'), {
    headers: attachAuthHeaders(),
  })
  if (!response.ok) {
    const message = await response.text()
    throw new Error(message || `获取目录列表失败: ${response.status}`)
  }
  return response.json()
}

export async function listAdminFiles(directory) {
  const search = `?directory=${encodeURIComponent(directory || '')}`
  const response = await authAwareFetch(normalized(`/admin/files${search}`), {
    headers: attachAuthHeaders(),
  })
  if (!response.ok) {
    const message = await response.text()
    throw new Error(message || `获取文件列表失败: ${response.status}`)
  }
  return response.json()
}

export async function readAdminFile(path) {
  const search = `?path=${encodeURIComponent(path || '')}`
  const response = await authAwareFetch(normalized(`/admin/files/content${search}`), {
    headers: attachAuthHeaders(),
  })
  if (!response.ok) {
    const message = await response.text()
    throw new Error(message || `读取文件失败: ${response.status}`)
  }
  return response.json()
}

export async function saveAdminFile(path, content) {
  const response = await authAwareFetch(normalized('/admin/files/content'), {
    method: 'POST',
    headers: attachAuthHeaders(JSON_HEADERS),
    body: JSON.stringify({ path, content }),
  })
  if (!response.ok) {
    const message = await response.text()
    throw new Error(message || `保存文件失败: ${response.status}`)
  }
  return response.json()
}

export async function uploadAdminFile(directory, file) {
  if (!file) {
    throw new Error('请先选择上传文件')
  }
  const search = `?directory=${encodeURIComponent(directory || '')}`
  const formData = new FormData()
  formData.append('file', file)
  const response = await authAwareFetch(normalized(`/admin/files/upload${search}`), {
    method: 'POST',
    headers: attachAuthHeaders(),
    body: formData,
  })
  if (!response.ok) {
    const message = await response.text()
    throw new Error(message || `上传文件失败: ${response.status}`)
  }
  return response.json()
}

export async function deleteAdminFile(path) {
  const search = `?path=${encodeURIComponent(path || '')}`
  const response = await authAwareFetch(normalized(`/admin/files${search}`), {
    method: 'DELETE',
    headers: attachAuthHeaders(),
  })
  if (!response.ok) {
    const message = await response.text()
    throw new Error(message || `删除文件失败: ${response.status}`)
  }
  return response.json()
}

export async function deleteAdminDirectory(path) {
  const search = `?path=${encodeURIComponent(path || '')}`
  const response = await authAwareFetch(normalized(`/admin/files/directories${search}`), {
    method: 'DELETE',
    headers: attachAuthHeaders(),
  })
  if (!response.ok) {
    const message = await response.text()
    throw new Error(message || `删除目录失败: ${response.status}`)
  }
  return response.json()
}

export async function listAdminDbTables() {
  const response = await authAwareFetch(normalized('/admin/db/tables'), {
    headers: attachAuthHeaders(),
  })
  if (!response.ok) {
    const message = await response.text()
    throw new Error(message || `获取数据库表失败: ${response.status}`)
  }
  return response.json()
}

export async function queryAdminDbTable(payload = {}) {
  const response = await authAwareFetch(normalized('/admin/db/table/query'), {
    method: 'POST',
    headers: attachAuthHeaders(JSON_HEADERS),
    body: JSON.stringify({
      table: payload?.table || '',
      limit: payload?.limit ?? 200,
      offset: payload?.offset ?? 0,
      search: payload?.search ?? '',
      filters: Array.isArray(payload?.filters) ? payload.filters : [],
      order_by: payload?.order_by ?? '',
      order_dir: payload?.order_dir ?? 'asc',
    }),
  })
  if (!response.ok) {
    const message = await response.text()
    throw new Error(message || `查询数据表失败: ${response.status}`)
  }
  return response.json()
}

export async function batchUpdateAdminDbTable(payload = {}) {
  const response = await authAwareFetch(normalized('/admin/db/table/batch-update'), {
    method: 'POST',
    headers: attachAuthHeaders(JSON_HEADERS),
    body: JSON.stringify({
      table: payload?.table || '',
      updates: Array.isArray(payload?.updates) ? payload.updates : [],
    }),
  })
  if (!response.ok) {
    const message = await response.text()
    throw new Error(message || `保存数据表修改失败: ${response.status}`)
  }
  return response.json()
}

export async function getAdminValidationMasterSwitch() {
  const response = await authAwareFetch(normalized('/admin/validation/master-switch'), {
    headers: attachAuthHeaders(),
  })
  if (!response.ok) {
    const message = await response.text()
    throw new Error(message || `获取全局校验状态失败: ${response.status}`)
  }
  return response.json()
}

export async function setAdminValidationMasterSwitch(enabled) {
  const response = await authAwareFetch(normalized('/admin/validation/master-switch'), {
    method: 'POST',
    headers: attachAuthHeaders(JSON_HEADERS),
    body: JSON.stringify({ validation_enabled: Boolean(enabled) }),
  })
  if (!response.ok) {
    const message = await response.text()
    throw new Error(message || `更新全局校验状态失败: ${response.status}`)
  }
  return response.json()
}

export async function getAdminAiSettings() {
  const response = await authAwareFetch(normalized('/admin/ai-settings'), {
    headers: attachAuthHeaders(),
    cache: 'no-store',
  })
  if (!response.ok) {
    const message = await response.text()
    throw new Error(message || `获取 AI 设置失败: ${response.status}`)
  }
  return response.json()
}

export async function updateAdminAiSettings(payload) {
  const response = await authAwareFetch(normalized('/admin/ai-settings'), {
    method: 'POST',
    headers: attachAuthHeaders(JSON_HEADERS),
    body: JSON.stringify({
      api_keys: Array.isArray(payload?.api_keys) ? payload.api_keys : [],
      model: payload?.model ?? '',
      provider: payload?.provider ?? 'gemini',
      newapi_base_url: payload?.newapi_base_url ?? '',
      newapi_api_keys: Array.isArray(payload?.newapi_api_keys) ? payload.newapi_api_keys : [],
      newapi_model: payload?.newapi_model ?? '',
      providers: Array.isArray(payload?.providers) ? payload.providers : [],
      active_provider_id: payload?.active_provider_id ?? '',
      instruction_daily: payload?.instruction_daily ?? payload?.instruction,
      instruction_monthly: payload?.instruction_monthly,
      report_mode: payload?.report_mode ?? 'full',
      enable_validation: payload?.enable_validation ?? true,
      allow_non_admin_report: payload?.allow_non_admin_report ?? false,
      show_chat_bubble: payload?.show_chat_bubble ?? true,
    }),
  })
  if (!response.ok) {
    const message = await response.text()
    throw new Error(message || `保存 AI 设置失败: ${response.status}`)
  }
  return response.json()
}

export async function testAdminAiSettings(payload) {
  const response = await authAwareFetch(normalized('/admin/ai-settings/test'), {
    method: 'POST',
    headers: attachAuthHeaders(JSON_HEADERS),
    body: JSON.stringify({
      provider: payload?.provider ?? 'gemini',
      api_keys: Array.isArray(payload?.api_keys) ? payload.api_keys : [],
      model: payload?.model ?? '',
      newapi_base_url: payload?.newapi_base_url ?? '',
      newapi_api_keys: Array.isArray(payload?.newapi_api_keys) ? payload.newapi_api_keys : [],
      newapi_model: payload?.newapi_model ?? '',
      providers: Array.isArray(payload?.providers) ? payload.providers : [],
      active_provider_id: payload?.active_provider_id ?? '',
    }),
  })
  if (!response.ok) {
    const message = await response.text()
    throw new Error(message || `测试 AI 设置失败: ${response.status}`)
  }
  return response.json()
}

export async function publishAdminDashboardCache(params = {}) {
  const query = dashboardCachePublishQuery(params)
  const response = await authAwareFetch(normalized(`/admin/cache/publish?${query}`), {
    method: 'POST',
    headers: attachAuthHeaders(JSON_HEADERS),
    body: JSON.stringify({}),
  })
  if (!response.ok) {
    const message = await response.text()
    throw new Error(message || `发布缓存失败: ${response.status}`)
  }
  return response.json()
}

export async function getAdminCachePublishStatus() {
  const response = await authAwareFetch(normalized('/admin/cache/publish/status'), {
    headers: attachAuthHeaders(),
  })
  if (!response.ok) {
    const message = await response.text()
    throw new Error(message || `获取缓存任务状态失败: ${response.status}`)
  }
  return response.json()
}

export async function cancelAdminCachePublishJob() {
  const response = await authAwareFetch(normalized('/admin/cache/publish/cancel'), {
    method: 'POST',
    headers: attachAuthHeaders(JSON_HEADERS),
    body: JSON.stringify({}),
  })
  if (!response.ok) {
    const message = await response.text()
    throw new Error(message || `停止缓存任务失败: ${response.status}`)
  }
  return response.json()
}

export async function disableAdminCache() {
  const response = await authAwareFetch(normalized('/admin/cache'), {
    method: 'DELETE',
    headers: attachAuthHeaders(),
  })
  if (!response.ok) {
    const message = await response.text()
    throw new Error(message || `禁用缓存失败: ${response.status}`)
  }
  return response.json()
}

export async function refreshAdminCache(params = {}) {
  const showDate = typeof params?.showDate === 'string' ? params.showDate : ''
  const response = await authAwareFetch(
    normalized(`/admin/cache/refresh?show_date=${encodeURIComponent(showDate)}`),
    {
      method: 'POST',
      headers: attachAuthHeaders(JSON_HEADERS),
      body: JSON.stringify({}),
    },
  )
  if (!response.ok) {
    const message = await response.text()
    throw new Error(message || `刷新缓存失败: ${response.status}`)
  }
  return response.json()
}

export async function getProjectDashboardBizDate(projectKey) {
  const response = await authAwareFetch(`${projectPath(projectKey)}/dashboard/date`, {
    headers: attachAuthHeaders(),
  })
  if (!response.ok) {
    const message = await response.text()
    throw new Error(message || `获取业务日期失败: ${response.status}`)
  }
  return response.json()
}

export async function importProjectTemperatureData(projectKey) {
  const response = await authAwareFetch(`${projectPath(projectKey)}/dashboard/temperature/import`, {
    method: 'POST',
    headers: attachAuthHeaders(JSON_HEADERS),
    body: JSON.stringify({}),
  })
  if (!response.ok) {
    const message = await response.text()
    throw new Error(message || `获取气温数据失败: ${response.status}`)
  }
  return response.json()
}

export async function commitProjectTemperatureData(projectKey) {
  const response = await authAwareFetch(`${projectPath(projectKey)}/dashboard/temperature/import/commit`, {
    method: 'POST',
    headers: attachAuthHeaders(JSON_HEADERS),
    body: JSON.stringify({}),
  })
  if (!response.ok) {
    const message = await response.text()
    throw new Error(message || `写入气温数据失败: ${response.status}`)
  }
  return response.json()
}

export async function getAdminSystemMetrics() {
  const response = await authAwareFetch(normalized('/admin/system/metrics'), {
    headers: attachAuthHeaders(),
  })
  if (!response.ok) {
    const message = await response.text()
    throw new Error(message || `获取系统指标失败: ${response.status}`)
  }
  return response.json()
}

export async function postAdminAuditEvents(events = []) {
  const response = await authAwareFetch(normalized('/audit/events'), {
    method: 'POST',
    headers: attachAuthHeaders(JSON_HEADERS),
    body: JSON.stringify({ events: Array.isArray(events) ? events : [] }),
  })
  if (!response.ok) {
    const message = await response.text()
    throw new Error(message || `上报审计日志失败: ${response.status}`)
  }
  return response.json()
}

export async function getAdminAuditEvents(params = {}) {
  const search = new URLSearchParams()
  if (params.days != null) search.set('days', String(params.days))
  if (params.project_key) search.set('project_key', String(params.project_key))
  if (params.username) search.set('username', String(params.username))
  if (params.category) search.set('category', String(params.category))
  if (params.action) search.set('action', String(params.action))
  if (params.keyword) search.set('keyword', String(params.keyword))
  if (params.limit != null) search.set('limit', String(params.limit))
  const response = await authAwareFetch(normalized(`/admin/audit/events?${search.toString()}`), {
    headers: attachAuthHeaders(),
  })
  if (!response.ok) {
    const message = await response.text()
    throw new Error(message || `获取审计日志失败: ${response.status}`)
  }
  return response.json()
}

export async function getAdminAuditStats(params = {}) {
  const search = new URLSearchParams()
  if (params.days != null) search.set('days', String(params.days))
  const response = await authAwareFetch(normalized(`/admin/audit/stats?${search.toString()}`), {
    headers: attachAuthHeaders(),
  })
  if (!response.ok) {
    const message = await response.text()
    throw new Error(message || `获取审计统计失败: ${response.status}`)
  }
  return response.json()
}

export async function getAdminAuditDevicesOverview() {
  const response = await authAwareFetch(normalized('/admin/audit/devices/overview'), {
    headers: attachAuthHeaders(),
  })
  if (!response.ok) {
    const message = await response.text()
    throw new Error(message || `获取账号设备统计失败: ${response.status}`)
  }
  return response.json()
}

export async function getAdminAuditAccountDevices(username) {
  const search = new URLSearchParams()
  search.set('username', String(username || ''))
  const response = await authAwareFetch(normalized(`/admin/audit/devices/account?${search.toString()}`), {
    headers: attachAuthHeaders(),
  })
  if (!response.ok) {
    const message = await response.text()
    throw new Error(message || `获取账号设备明细失败: ${response.status}`)
  }
  return response.json()
}

export async function execSuperCommand(payload) {
  const response = await authAwareFetch(normalized('/admin/super/terminal/exec'), {
    method: 'POST',
    headers: attachAuthHeaders(JSON_HEADERS),
    body: JSON.stringify({
      command: payload?.command || '',
      cwd: payload?.cwd || '',
      timeout_seconds: payload?.timeout_seconds ?? 20,
    }),
  })
  await ensureSuperResponseOk(response, `命令执行失败: ${response.status}`)
  return response.json()
}

export async function listSuperFiles(path) {
  const response = await authAwareFetch(normalized(`/admin/super/files/list?path=${encodeURIComponent(path || '')}`), {
    headers: attachAuthHeaders(),
  })
  await ensureSuperResponseOk(response, `目录读取失败: ${response.status}`)
  return response.json()
}

export async function readSuperFile(path) {
  const response = await authAwareFetch(normalized(`/admin/super/files/read?path=${encodeURIComponent(path || '')}`), {
    headers: attachAuthHeaders(),
  })
  await ensureSuperResponseOk(response, `文件读取失败: ${response.status}`)
  return response.json()
}

export async function writeSuperFile(path, content) {
  const response = await authAwareFetch(normalized('/admin/super/files/write'), {
    method: 'POST',
    headers: attachAuthHeaders(JSON_HEADERS),
    body: JSON.stringify({ path, content }),
  })
  await ensureSuperResponseOk(response, `文件写入失败: ${response.status}`)
  return response.json()
}

export async function makeSuperDirectory(path) {
  const response = await authAwareFetch(normalized('/admin/super/files/mkdir'), {
    method: 'POST',
    headers: attachAuthHeaders(JSON_HEADERS),
    body: JSON.stringify({ path }),
  })
  await ensureSuperResponseOk(response, `创建目录失败: ${response.status}`)
  return response.json()
}

export async function moveSuperPath(source, destination) {
  const response = await authAwareFetch(normalized('/admin/super/files/move'), {
    method: 'POST',
    headers: attachAuthHeaders(JSON_HEADERS),
    body: JSON.stringify({ source, destination }),
  })
  await ensureSuperResponseOk(response, `移动失败: ${response.status}`)
  return response.json()
}

export async function deleteSuperPath(path) {
  const response = await authAwareFetch(normalized(`/admin/super/files?path=${encodeURIComponent(path || '')}`), {
    method: 'DELETE',
    headers: attachAuthHeaders(),
  })
  await ensureSuperResponseOk(response, `删除失败: ${response.status}`)
  return response.json()
}

export async function uploadSuperFiles(targetDir, files = []) {
  const formData = new FormData()
  for (const file of files) {
    formData.append('files', file)
  }
  const response = await authAwareFetch(
    normalized(`/admin/super/files/upload?target_dir=${encodeURIComponent(targetDir || '')}`),
    {
      method: 'POST',
      headers: attachAuthHeaders({}, false),
      body: formData,
    },
  )
  await ensureSuperResponseOk(response, `上传失败: ${response.status}`)
  return response.json()
}

export async function getTubeHistoryData(projectKey, params) {
  const query = new URLSearchParams()
  if (params.startDate) query.append('start_date', params.startDate)
  if (params.endDate) query.append('end_date', params.endDate)
  if (params.section1Id) query.append('section_1_id', params.section1Id)
  
  const response = await authAwareFetch(`${projectPath(projectKey)}/global-management/history?${query.toString()}`, {
    headers: attachAuthHeaders(),
  })
  if (!response.ok) {
    const detail = await parseErrorDetail(response, '读取历史填报与到货数据失败')
    throw new Error(detail)
  }
  return response.json()
}

export async function exportTubeHistoryData(projectKey, params) {
  const query = new URLSearchParams()
  if (params.startDate) query.append('start_date', params.startDate)
  if (params.endDate) query.append('end_date', params.endDate)
  if (params.section1Id) query.append('section_1_id', params.section1Id)
  
  const response = await authAwareFetch(`${projectPath(projectKey)}/global-management/history/export?${query.toString()}`, {
    headers: attachAuthHeaders(),
  })
  if (!response.ok) {
    const detail = await parseErrorDetail(response, '导出历史数据失败')
    throw new Error(detail)
  }
  return response.blob()
}

export async function getAdminAccounts() {
  const response = await authAwareFetch(normalized('/admin/accounts'), {
    headers: attachAuthHeaders(),
  })
  if (!response.ok) {
    throw new Error(`加载账户列表失败: ${response.status}`)
  }
  return response.json()
}

export async function saveAdminAccount(payload) {
  const response = await authAwareFetch(normalized('/admin/accounts'), {
    method: 'POST',
    headers: attachAuthHeaders(JSON_HEADERS),
    body: JSON.stringify(payload),
  })
  if (!response.ok) {
    const msg = await response.text()
    throw new Error(msg || '保存账户信息失败')
  }
  return response.json()
}

export async function deleteAdminAccount(username) {
  const response = await authAwareFetch(normalized(`/admin/accounts/${encodeURIComponent(username)}`), {
    method: 'DELETE',
    headers: attachAuthHeaders(),
  })
  if (!response.ok) {
    const msg = await response.text()
    throw new Error(msg || '删除账户失败')
  }
  return response.json()
}

export async function getAdminPermissionsMatrix() {
  const response = await authAwareFetch(normalized('/admin/permissions/matrix'), {
    headers: attachAuthHeaders(),
  })
  if (!response.ok) {
    throw new Error(`加载权限矩阵失败: ${response.status}`)
  }
  return response.json()
}

export async function updateAdminPermissionMatrixItem(payload) {
  const response = await authAwareFetch(normalized('/admin/permissions/matrix'), {
    method: 'POST',
    headers: attachAuthHeaders(JSON_HEADERS),
    body: JSON.stringify(payload),
  })
  if (!response.ok) {
    const msg = await response.text()
    throw new Error(msg || '更新权限状态失败')
  }
  return response.json()
}

export async function getAdminDatabaseBackups() {
  const response = await authAwareFetch(normalized('/admin/database/backups'), {
    headers: attachAuthHeaders(),
  })
  if (!response.ok) {
    const msg = await response.text()
    throw new Error(msg || '获取数据库备份列表失败')
  }
  return response.json()
}

export async function createAdminDatabaseBackup() {
  const response = await authAwareFetch(normalized('/admin/database/backup'), {
    method: 'POST',
    headers: attachAuthHeaders(JSON_HEADERS),
  })
  if (!response.ok) {
    const msg = await response.text()
    throw new Error(msg || '创建数据库备份失败')
  }
  return response.json()
}

export async function deleteAdminDatabaseBackup(filename) {
  const response = await authAwareFetch(normalized(`/admin/database/backup/${encodeURIComponent(filename)}`), {
    method: 'DELETE',
    headers: attachAuthHeaders(),
  })
  if (!response.ok) {
    const msg = await response.text()
    throw new Error(msg || '删除备份文件失败')
  }
  return response.json()
}

export async function uploadAdminDatabaseBackup(file) {
  const formData = new FormData()
  formData.append('file', file)
  const response = await authAwareFetch(normalized('/admin/database/upload'), {
    method: 'POST',
    headers: attachAuthHeaders(),
    body: formData,
  })
  if (!response.ok) {
    const msg = await response.text()
    throw new Error(msg || '上传备份文件失败')
  }
  return response.json()
}

export async function inspectAdminDatabaseBackup(filename) {
  const response = await authAwareFetch(normalized('/admin/database/inspect'), {
    method: 'POST',
    headers: attachAuthHeaders(JSON_HEADERS),
    body: JSON.stringify({ filename }),
  })
  if (!response.ok) {
    const msg = await response.text()
    throw new Error(msg || '解析备份结构失败')
  }
  return response.json()
}

export async function startAdminDatabaseRestore(payload) {
  const response = await authAwareFetch(normalized('/admin/database/restore'), {
    method: 'POST',
    headers: attachAuthHeaders(JSON_HEADERS),
    body: JSON.stringify(payload),
  })
  if (!response.ok) {
    const msg = await response.text()
    throw new Error(msg || '启动数据库恢复任务失败')
  }
  return response.json()
}

export async function getAdminDatabaseRestoreJob(jobId) {
  const response = await authAwareFetch(normalized(`/admin/database/restore/job/${encodeURIComponent(jobId)}`), {
    headers: attachAuthHeaders(),
  })
  if (!response.ok) {
    const msg = await response.text()
    throw new Error(msg || '获取恢复进度日志失败')
  }
  return response.json()
}

export async function getAdminRemoteSyncConfig() {
  const response = await authAwareFetch(normalized('/admin/database/remote-sync/config'), {
    headers: attachAuthHeaders(),
  })
  if (!response.ok) {
    const msg = await parseErrorDetail(response, '获取远程同步配置失败')
    throw new Error(msg)
  }
  return response.json()
}

export async function saveAdminRemoteSyncConfig(payload) {
  const response = await authAwareFetch(normalized('/admin/database/remote-sync/config'), {
    method: 'POST',
    headers: attachAuthHeaders(JSON_HEADERS),
    body: JSON.stringify(payload),
  })
  if (!response.ok) {
    const msg = await parseErrorDetail(response, '保存远程同步配置失败')
    throw new Error(msg)
  }
  return response.json()
}

export async function testAdminRemoteSyncConnection() {
  const response = await authAwareFetch(normalized('/admin/database/remote-sync/test'), {
    method: 'POST',
    headers: attachAuthHeaders(JSON_HEADERS),
    body: JSON.stringify({}),
  })
  if (!response.ok) {
    const msg = await parseErrorDetail(response, '测试远程生产环境连接失败')
    throw new Error(msg)
  }
  return response.json()
}

export async function getAdminRemoteSyncBackups() {
  const response = await authAwareFetch(normalized('/admin/database/remote-sync/list'), {
    headers: attachAuthHeaders(),
  })
  if (!response.ok) {
    const msg = await parseErrorDetail(response, '获取远程生产备份列表失败')
    throw new Error(msg)
  }
  return response.json()
}

export async function pullAdminRemoteSyncBackup(payload = {}) {
  const response = await authAwareFetch(normalized('/admin/database/remote-sync/pull'), {
    method: 'POST',
    headers: attachAuthHeaders(JSON_HEADERS),
    body: JSON.stringify(payload),
  })
  if (!response.ok) {
    const msg = await parseErrorDetail(response, '拉取远程生产备份失败')
    throw new Error(msg)
  }
  return response.json()
}

export async function startAdminRemoteSyncPull(payload = {}) {
  const response = await authAwareFetch(normalized('/admin/database/remote-sync/pull/start'), {
    method: 'POST',
    headers: attachAuthHeaders(JSON_HEADERS),
    body: JSON.stringify(payload),
  })
  if (!response.ok) {
    const msg = await parseErrorDetail(response, '启动远程备份拉取任务失败')
    throw new Error(msg)
  }
  return response.json()
}

export async function getAdminRemoteSyncPullJob(jobId) {
  const response = await authAwareFetch(normalized(`/admin/database/remote-sync/pull/job/${encodeURIComponent(jobId)}`), {
    headers: attachAuthHeaders(),
  })
  if (!response.ok) {
    const msg = await parseErrorDetail(response, '获取远程拉取进度失败')
    throw new Error(msg)
  }
  return response.json()
}

export async function cancelAdminRemoteSyncPullJob(jobId) {
  const response = await authAwareFetch(normalized(`/admin/database/remote-sync/pull/job/${encodeURIComponent(jobId)}/cancel`), {
    method: 'POST',
    headers: attachAuthHeaders(JSON_HEADERS),
    body: JSON.stringify({}),
  })
  if (!response.ok) {
    const msg = await parseErrorDetail(response, '取消远程拉取任务失败')
    throw new Error(msg)
  }
  return response.json()
}

// ----------------------------------------------------------------------
// Cloudflare R2 云端备份配置与上传 API
// ----------------------------------------------------------------------

export async function getAdminR2BackupConfig() {
  const response = await authAwareFetch(normalized('/admin/r2-backup/config'), {
    headers: attachAuthHeaders(),
  })
  if (!response.ok) {
    const msg = await parseErrorDetail(response, '获取 R2 备份配置失败')
    throw new Error(msg)
  }
  return response.json()
}

export async function saveAdminR2BackupConfig(payload) {
  const response = await authAwareFetch(normalized('/admin/r2-backup/config'), {
    method: 'POST',
    headers: attachAuthHeaders(JSON_HEADERS),
    body: JSON.stringify(payload),
  })
  if (!response.ok) {
    const msg = await parseErrorDetail(response, '保存 R2 备份配置失败')
    throw new Error(msg)
  }
  return response.json()
}

export async function testAdminR2BackupConnection(payload = null) {
  const response = await authAwareFetch(normalized('/admin/r2-backup/test'), {
    method: 'POST',
    headers: attachAuthHeaders(JSON_HEADERS),
    body: payload ? JSON.stringify(payload) : undefined,
  })
  if (!response.ok) {
    const msg = await parseErrorDetail(response, '测试 R2 连接失败')
    throw new Error(msg)
  }
  return response.json()
}

export async function getAdminR2BackupObjects(prefix = null) {
  const query = prefix !== null && prefix !== undefined ? `?prefix=${encodeURIComponent(prefix)}` : ''
  const response = await authAwareFetch(normalized(`/admin/r2-backup/objects${query}`), {
    headers: attachAuthHeaders(),
  })
  if (!response.ok) {
    const msg = await parseErrorDetail(response, '获取 R2 云端文件列表失败')
    throw new Error(msg)
  }
  return response.json()
}

export async function deleteAdminR2BackupObject(key) {
  const response = await authAwareFetch(normalized(`/admin/r2-backup/object?key=${encodeURIComponent(key)}`), {
    method: 'DELETE',
    headers: attachAuthHeaders(),
  })
  if (!response.ok) {
    const msg = await parseErrorDetail(response, '删除 R2 云端文件失败')
    throw new Error(msg)
  }
  return response.json()
}

export async function startAdminR2BackupUpload(payload = {}) {
  const response = await authAwareFetch(normalized('/admin/r2-backup/upload/start'), {
    method: 'POST',
    headers: attachAuthHeaders(JSON_HEADERS),
    body: JSON.stringify(payload),
  })
  if (!response.ok) {
    const msg = await parseErrorDetail(response, '启动 R2 上传任务失败')
    throw new Error(msg)
  }
  return response.json()
}

export async function getAdminR2BackupUploadJob(jobId) {
  const response = await authAwareFetch(normalized(`/admin/r2-backup/upload/job/${encodeURIComponent(jobId)}`), {
    headers: attachAuthHeaders(),
  })
  if (!response.ok) {
    const msg = await parseErrorDetail(response, '获取 R2 上传进度失败')
    throw new Error(msg)
  }
  return response.json()
}

export async function cancelAdminR2BackupUploadJob(jobId) {
  const response = await authAwareFetch(normalized(`/admin/r2-backup/upload/job/${encodeURIComponent(jobId)}/cancel`), {
    method: 'POST',
    headers: attachAuthHeaders(JSON_HEADERS),
    body: JSON.stringify({}),
  })
  if (!response.ok) {
    const msg = await parseErrorDetail(response, '取消 R2 上传任务失败')
    throw new Error(msg)
  }
  return response.json()
}

export function getAdminR2BackupDownloadUrl(key, token = '') {
  return normalized(`/admin/r2-backup/download?key=${encodeURIComponent(key)}&token=${encodeURIComponent(token || '')}`)
}

export async function getAdminR2BackupManifest(key) {
  const response = await authAwareFetch(normalized(`/admin/r2-backup/manifest?key=${encodeURIComponent(key)}`), {
    headers: attachAuthHeaders(),
  })
  if (!response.ok) {
    const msg = await parseErrorDetail(response, '读取 R2 清单文件失败')
    throw new Error(msg)
  }
  return response.json()
}

export async function deleteAdminR2BackupBatch(keys) {
  const response = await authAwareFetch(normalized('/admin/r2-backup/batch/delete'), {
    method: 'POST',
    headers: attachAuthHeaders(JSON_HEADERS),
    body: JSON.stringify({ keys }),
  })
  if (!response.ok) {
    const msg = await parseErrorDetail(response, '批量删除 R2 备份失败')
    throw new Error(msg)
  }
  return response.json()
}

export async function startAdminR2BackupPullRestore(payload = {}) {
  const response = await authAwareFetch(normalized('/admin/r2-backup/restore/pull-start'), {
    method: 'POST',
    headers: attachAuthHeaders(JSON_HEADERS),
    body: JSON.stringify(payload),
  })
  if (!response.ok) {
    const msg = await parseErrorDetail(response, '启动 R2 数据库备份拉取任务失败')
    throw new Error(msg)
  }
  return response.json()
}

export async function getAdminR2BackupPullRestoreJob(jobId) {
  const response = await authAwareFetch(normalized(`/admin/r2-backup/restore/pull-job/${encodeURIComponent(jobId)}`), {
    headers: attachAuthHeaders(),
  })
  if (!response.ok) {
    const msg = await parseErrorDetail(response, '获取 R2 数据库备份拉取进度失败')
    throw new Error(msg)
  }
  return response.json()
}

export async function cancelAdminR2BackupPullRestoreJob(jobId) {
  const response = await authAwareFetch(normalized(`/admin/r2-backup/restore/pull-job/${encodeURIComponent(jobId)}/cancel`), {
    method: 'POST',
    headers: attachAuthHeaders(JSON_HEADERS),
    body: JSON.stringify({}),
  })
  if (!response.ok) {
    const msg = await parseErrorDetail(response, '取消 R2 数据库备份拉取任务失败')
    throw new Error(msg)
  }
  return response.json()
}

// ----------------------------------------------------------------------
// 管件现场动态库存与安装使用量填报 API (Fitting Inventory & Daily Usage)
// ----------------------------------------------------------------------

export async function getTubeFittingInventorySummary(projectKey, section1Id) {
  const normalizedKey = projectKey || 'insulation_pipe_supply_2026'
  const url = normalized(
    `/projects/${encodeURIComponent(normalizedKey)}/demand-management/fitting-usage/inventory-summary?section_1_id=${encodeURIComponent(section1Id)}`
  )
  const response = await authAwareFetch(url, {
    headers: attachAuthHeaders(),
  })
  if (!response.ok) {
    const msg = await parseErrorDetail(response, '获取管件现场库存失败')
    throw new Error(msg)
  }
  return response.json()
}

export async function submitTubeFittingUsage(projectKey, payload) {
  const normalizedKey = projectKey || 'insulation_pipe_supply_2026'
  const url = normalized(`/projects/${encodeURIComponent(normalizedKey)}/demand-management/fitting-usage/submit`)
  const response = await authAwareFetch(url, {
    method: 'POST',
    headers: attachAuthHeaders(JSON_HEADERS),
    body: JSON.stringify(payload),
  })
  if (!response.ok) {
    const msg = await parseErrorDetail(response, '提交管件安装使用量失败')
    throw new Error(msg)
  }
  return response.json()
}

export async function listTubePipeUsageHistory(projectKey, params = {}) {
  const normalizedKey = projectKey || 'insulation_pipe_supply_2026'
  const query = new URLSearchParams()
  if (params.section_1_id) query.set('section_1_id', params.section_1_id)
  if (params.start_date) query.set('start_date', params.start_date)
  if (params.end_date) query.set('end_date', params.end_date)
  if (params.keyword) query.set('keyword', params.keyword)

  const url = normalized(
    `/projects/${encodeURIComponent(normalizedKey)}/demand-management/pipe-usage/history?${query.toString()}`
  )
  const response = await authAwareFetch(url, {
    headers: attachAuthHeaders(),
  })
  if (!response.ok) {
    const msg = await parseErrorDetail(response, '获取保温管使用量历史台账失败')
    throw new Error(msg)
  }
  return response.json()
}

export async function listTubeFittingUsageHistory(projectKey, params = {}) {
  const normalizedKey = projectKey || 'insulation_pipe_supply_2026'
  const query = new URLSearchParams()
  if (params.section_1_id) query.set('section_1_id', params.section_1_id)
  if (params.start_date) query.set('start_date', params.start_date)
  if (params.end_date) query.set('end_date', params.end_date)
  if (params.keyword) query.set('keyword', params.keyword)
  if (params.status) query.set('status', params.status)

  const url = normalized(
    `/projects/${encodeURIComponent(normalizedKey)}/demand-management/fitting-usage/history?${query.toString()}`
  )
  const response = await authAwareFetch(url, {
    headers: attachAuthHeaders(),
  })
  if (!response.ok) {
    const msg = await parseErrorDetail(response, '获取管件安装台账失败')
    throw new Error(msg)
  }
  return response.json()
}

export async function cancelTubeFittingUsage(projectKey, payload) {
  const normalizedKey = projectKey || 'insulation_pipe_supply_2026'
  const url = normalized(`/projects/${encodeURIComponent(normalizedKey)}/demand-management/fitting-usage/cancel`)
  const response = await authAwareFetch(url, {
    method: 'POST',
    headers: attachAuthHeaders(JSON_HEADERS),
    body: JSON.stringify(payload),
  })
  if (!response.ok) {
    const msg = await parseErrorDetail(response, '撤回管件使用记录失败')
    throw new Error(msg)
  }
  return response.json()
}

export async function updateTubeFittingUsageItem(projectKey, payload) {
  const normalizedKey = projectKey || 'insulation_pipe_supply_2026'
  const url = normalized(`/projects/${encodeURIComponent(normalizedKey)}/demand-management/fitting-usage/update-item`)
  const response = await authAwareFetch(url, {
    method: 'POST',
    headers: attachAuthHeaders(JSON_HEADERS),
    body: JSON.stringify(payload),
  })
  if (!response.ok) {
    const msg = await parseErrorDetail(response, '更新管件使用记录失败')
    throw new Error(msg)
  }
  return response.json()
}

export async function updateTubeFittingUsageBatch(projectKey, payload) {
  const normalizedKey = projectKey || 'insulation_pipe_supply_2026'
  const url = normalized(`/projects/${encodeURIComponent(normalizedKey)}/demand-management/fitting-usage/update-batch`)
  const response = await authAwareFetch(url, {
    method: 'POST',
    headers: attachAuthHeaders(JSON_HEADERS),
    body: JSON.stringify(payload),
  })
  if (!response.ok) {
    const msg = await parseErrorDetail(response, '批量更新管件使用记录失败')
    throw new Error(msg)
  }
  return response.json()
}

// -----------------------------------------------------------------------------
// 📊 综合历史数据查询中心 API
// -----------------------------------------------------------------------------

export async function getComprehensiveDailyFlow(projectKey, params = {}) {
  const normalizedKey = projectKey || 'insulation_pipe_supply_2026'
  const searchParams = new URLSearchParams()
  if (params.startDate) searchParams.set('start_date', params.startDate)
  if (params.endDate) searchParams.set('end_date', params.endDate)
  if (params.section1Ids && params.section1Ids.length) {
    searchParams.set('section_1_ids', Array.isArray(params.section1Ids) ? params.section1Ids.join(',') : params.section1Ids)
  }
  if (params.pipeModelIds && params.pipeModelIds.length) {
    searchParams.set('pipe_model_ids', Array.isArray(params.pipeModelIds) ? params.pipeModelIds.join(',') : params.pipeModelIds)
  }
  if (params.materialType) searchParams.set('material_type', params.materialType)

  const url = normalized(`/projects/${encodeURIComponent(normalizedKey)}/comprehensive-history/daily-flow?${searchParams.toString()}`)
  const response = await authAwareFetch(url, { headers: attachAuthHeaders() })
  if (!response.ok) {
    const msg = await parseErrorDetail(response, '获取每日综合流转数据失败')
    throw new Error(msg)
  }
  return response.json()
}

export async function getComprehensiveBaselineProgress(projectKey, params = {}) {
  const normalizedKey = projectKey || 'insulation_pipe_supply_2026'
  const searchParams = new URLSearchParams()
  if (params.section1Ids && params.section1Ids.length) {
    searchParams.set('section_1_ids', Array.isArray(params.section1Ids) ? params.section1Ids.join(',') : params.section1Ids)
  }
  if (params.pipeModelIds && params.pipeModelIds.length) {
    searchParams.set('pipe_model_ids', Array.isArray(params.pipeModelIds) ? params.pipeModelIds.join(',') : params.pipeModelIds)
  }
  if (params.materialType) searchParams.set('material_type', params.materialType)

  const url = normalized(`/projects/${encodeURIComponent(normalizedKey)}/comprehensive-history/baseline-progress?${searchParams.toString()}`)
  const response = await authAwareFetch(url, { headers: attachAuthHeaders() })
  if (!response.ok) {
    const msg = await parseErrorDetail(response, '获取设计采购基准量与进度失败')
    throw new Error(msg)
  }
  return response.json()
}

export async function getComprehensiveEntityDirectory(projectKey) {
  const normalizedKey = projectKey || 'insulation_pipe_supply_2026'
  const url = normalized(`/projects/${encodeURIComponent(normalizedKey)}/comprehensive-history/entity-directory`)
  const response = await authAwareFetch(url, { headers: attachAuthHeaders() })
  if (!response.ok) {
    const msg = await parseErrorDetail(response, '获取责任主体与人员管辖速查矩阵失败')
    throw new Error(msg)
  }
  return response.json()
}

export async function getComprehensiveSupplierLedger(projectKey, params = {}) {
  const normalizedKey = projectKey || 'insulation_pipe_supply_2026'
  const searchParams = new URLSearchParams()
  if (params.startDate) searchParams.set('start_date', params.startDate)
  if (params.endDate) searchParams.set('end_date', params.endDate)
  if (params.supplierIds && params.supplierIds.length) {
    searchParams.set('supplier_ids', Array.isArray(params.supplierIds) ? params.supplierIds.join(',') : params.supplierIds)
  }
  if (params.section1Ids && params.section1Ids.length) {
    searchParams.set('section_1_ids', Array.isArray(params.section1Ids) ? params.section1Ids.join(',') : params.section1Ids)
  }
  if (params.pipeModelIds && params.pipeModelIds.length) {
    searchParams.set('pipe_model_ids', Array.isArray(params.pipeModelIds) ? params.pipeModelIds.join(',') : params.pipeModelIds)
  }
  if (params.materialType) searchParams.set('material_type', params.materialType)

  const url = normalized(`/projects/${encodeURIComponent(normalizedKey)}/comprehensive-history/supplier-ledger?${searchParams.toString()}`)
  const response = await authAwareFetch(url, { headers: attachAuthHeaders() })
  if (!response.ok) {
    const msg = await parseErrorDetail(response, '获取供给方台账数据失败')
    throw new Error(msg)
  }
  return response.json()
}

export async function getComprehensiveSupplierInventory(projectKey, params = {}) {
  const normalizedKey = projectKey || 'insulation_pipe_supply_2026'
  const searchParams = new URLSearchParams()
  if (params.materialKind) searchParams.set('material_kind', params.materialKind)
  if (params.viewMode) searchParams.set('view_mode', params.viewMode)
  if (params.startDate) searchParams.set('start_date', params.startDate)
  if (params.endDate) searchParams.set('end_date', params.endDate)
  if (params.supplierIds && params.supplierIds.length) {
    searchParams.set('supplier_ids', Array.isArray(params.supplierIds) ? params.supplierIds.join(',') : params.supplierIds)
  }
  if (params.pipeModelIds && params.pipeModelIds.length) {
    searchParams.set('pipe_model_ids', Array.isArray(params.pipeModelIds) ? params.pipeModelIds.join(',') : params.pipeModelIds)
  }
  if (params.fittingTypes && params.fittingTypes.length) {
    searchParams.set('fitting_types', Array.isArray(params.fittingTypes) ? params.fittingTypes.join(',') : params.fittingTypes)
  }
  if (params.keyword) searchParams.set('keyword', params.keyword)

  const url = normalized(`/projects/${encodeURIComponent(normalizedKey)}/comprehensive-history/supplier-inventory?${searchParams.toString()}`)
  const response = await authAwareFetch(url, { headers: attachAuthHeaders() })
  if (!response.ok) {
    const msg = await parseErrorDetail(response, '获取供货商厂区库存数据失败')
    throw new Error(msg)
  }
  return response.json()
}


export async function getTubeMaterialPrices(projectKey = 'insulation_pipe_supply_2026', params = {}) {
  const normalizedKey = projectKey || 'insulation_pipe_supply_2026'
  const searchParams = new URLSearchParams()
  if (params.materialKind) searchParams.set('material_kind', params.materialKind)
  if (params.supplierName) searchParams.set('supplier_name', params.supplierName)
  if (params.category) searchParams.set('category', params.category)
  if (params.keyword) searchParams.set('keyword', params.keyword)
  if (params.section1Id || params.section_1_id) searchParams.set('section_1_id', params.section1Id || params.section_1_id)
  if (params.applicableSections || params.applicable_sections) searchParams.set('applicable_sections', params.applicableSections || params.applicable_sections)

  const url = normalized(`/projects/${encodeURIComponent(normalizedKey)}/material-prices?${searchParams.toString()}`)
  const response = await authAwareFetch(url, { headers: attachAuthHeaders() })
  if (!response.ok) {
    const msg = await parseErrorDetail(response, '获取物料采购价格字典失败')
    throw new Error(msg)
  }
  return response.json()
}

export async function ocrDeliveryBill(projectKey = 'insulation_pipe_supply_2026', payload = {}) {
  const normalizedKey = projectKey || 'insulation_pipe_supply_2026'
  const url = normalized(`/projects/${encodeURIComponent(normalizedKey)}/tools/ocr-delivery-bill`)
  const response = await authAwareFetch(url, {
    method: 'POST',
    headers: attachAuthHeaders(JSON_HEADERS),
    body: JSON.stringify(payload),
  })
  if (!response.ok) {
    const msg = await parseErrorDetail(response, '单据识别解析失败')
    throw new Error(msg)
  }
  return response.json()
}

export async function getOcrToolConfig(projectKey = 'insulation_pipe_supply_2026') {
  const normalizedKey = projectKey || 'insulation_pipe_supply_2026'
  const url = normalized(`/projects/${encodeURIComponent(normalizedKey)}/tools/ocr-config`)
  const response = await authAwareFetch(url, { headers: attachAuthHeaders() })
  if (!response.ok) {
    const msg = await parseErrorDetail(response, '获取单据识别配置失败')
    throw new Error(msg)
  }
  return response.json()
}

export async function saveOcrToolConfig(projectKey = 'insulation_pipe_supply_2026', payload = {}) {
  const normalizedKey = projectKey || 'insulation_pipe_supply_2026'
  const url = normalized(`/projects/${encodeURIComponent(normalizedKey)}/tools/ocr-config`)
  const response = await authAwareFetch(url, {
    method: 'POST',
    headers: attachAuthHeaders(JSON_HEADERS),
    body: JSON.stringify(payload),
  })
  if (!response.ok) {
    const msg = await parseErrorDetail(response, '保存单据识别配置失败')
    throw new Error(msg)
  }
  return response.json()
}

async function spotBillRequest(projectKey, path, options = {}) {
  const response = await authAwareFetch(normalized(`/projects/${encodeURIComponent(projectKey)}/spot_electricity/bills/${path}`), {
    ...options, headers: attachAuthHeaders(options.body instanceof FormData ? {} : JSON_HEADERS),
  })
  if (!response.ok) throw new Error(await parseErrorDetail(response, '账单操作失败'))
  const result = await response.json()
  if (result?.ok !== true && result?.needs_overwrite !== true) throw new Error(result?.message || '账单响应无效')
  return result
}

export function previewSpotBills(projectKey, files) {
  const form = new FormData()
  for (const file of files) form.append('files', file)
  return spotBillRequest(projectKey, 'preview', { method: 'POST', body: form })
}

export function confirmSpotBills(projectKey, token, overwrite = false) {
  return spotBillRequest(projectKey, 'confirm', { method: 'POST', body: JSON.stringify({ token, overwrite }) })
}

export function listSpotBillImports(projectKey) {
  return spotBillRequest(projectKey, 'imports')
}

export function listSpotBillRecords(projectKey, { importId, offset = 0 }) {
  return spotBillRequest(projectKey, `records?${new URLSearchParams({ import_id: importId, offset, limit: 100 })}`)
}

export async function getSpotElectricityMeta(projectKey = 'daily_report_25_26') {
  const url = normalized(`/projects/${encodeURIComponent(projectKey)}/spot_electricity/meta`)
  const response = await authAwareFetch(url, { headers: attachAuthHeaders() })
  if (!response.ok) {
    const msg = await parseErrorDetail(response, '获取电力现货元信息失败')
    throw new Error(msg)
  }
  return response.json()
}

function appendCappedDatesParam(params, cappedDates = []) {
  if (Array.isArray(cappedDates) && cappedDates.length > 0) {
    const cleaned = cappedDates.map(d => String(d || '').trim()).filter(Boolean)
    if (cleaned.length > 0) params.set('capped_dates', cleaned.join(','))
  }
}

export async function getSpotElectricitySummary(projectKey = 'daily_report_25_26', startDate = '', endDate = '', cappedDates = []) {
  const params = new URLSearchParams()
  if (startDate) params.set('start_date', startDate)
  if (endDate) params.set('end_date', endDate)
  appendCappedDatesParam(params, cappedDates)
  const qs = params.toString() ? `?${params.toString()}` : ''
  const url = normalized(`/projects/${encodeURIComponent(projectKey)}/spot_electricity/summary${qs}`)
  const response = await authAwareFetch(url, { headers: attachAuthHeaders() })
  if (!response.ok) {
    const msg = await parseErrorDetail(response, '获取电力现货汇总数据失败')
    throw new Error(msg)
  }
  return response.json()
}

export async function getSpotElectricityPoints(projectKey = 'daily_report_25_26', { date = '', startDate = '', endDate = '', onlyNegative = false, limit = null, cappedDates = [] } = {}) {
  const params = new URLSearchParams()
  if (date) params.set('date', date)
  if (startDate) params.set('start_date', startDate)
  if (endDate) params.set('end_date', endDate)
  if (onlyNegative) params.set('only_negative', 'true')
  if (limit != null && Number(limit) > 0) params.set('limit', String(limit))
  appendCappedDatesParam(params, cappedDates)
  const qs = params.toString() ? `?${params.toString()}` : ''
  const url = normalized(`/projects/${encodeURIComponent(projectKey)}/spot_electricity/points${qs}`)
  const response = await authAwareFetch(url, { headers: attachAuthHeaders() })
  if (!response.ok) {
    const msg = await parseErrorDetail(response, '获取电力现货明细点位失败')
    throw new Error(msg)
  }
  return response.json()
}

export async function getSpotElectricityDailyTrends(projectKey = 'daily_report_25_26', startDate = '', endDate = '', cappedDates = []) {
  const params = new URLSearchParams({ start_date: startDate, end_date: endDate })
  appendCappedDatesParam(params, cappedDates)
  const url = normalized(`/projects/${encodeURIComponent(projectKey)}/spot_electricity/daily_trends?${params.toString()}`)
  const response = await authAwareFetch(url, { headers: attachAuthHeaders() })
  if (!response.ok) {
    const msg = await parseErrorDetail(response, '获取电力现货日度走势失败')
    throw new Error(msg)
  }
  return response.json()
}

export async function getSpotElectricityPeriodTrends(projectKey = 'daily_report_25_26', startDate = '', endDate = '', cappedDates = []) {
  const params = new URLSearchParams({ start_date: startDate, end_date: endDate })
  appendCappedDatesParam(params, cappedDates)
  const url = normalized(`/projects/${encodeURIComponent(projectKey)}/spot_electricity/period_trends?${params.toString()}`)
  const response = await authAwareFetch(url, { headers: attachAuthHeaders() })
  if (!response.ok) {
    const msg = await parseErrorDetail(response, '获取电力现货时段聚合平均走势失败')
    throw new Error(msg)
  }
  return response.json()
}

export async function getSpotElectricityMonthlyTrends(projectKey = 'daily_report_25_26', startDate = '', endDate = '', cappedDates = []) {
  const params = new URLSearchParams({ start_date: startDate, end_date: endDate })
  appendCappedDatesParam(params, cappedDates)
  const url = normalized(`/projects/${encodeURIComponent(projectKey)}/spot_electricity/monthly_trends?${params.toString()}`)
  const response = await authAwareFetch(url, { headers: attachAuthHeaders() })
  if (!response.ok) {
    const msg = await parseErrorDetail(response, '获取电力现货月度走势失败')
    throw new Error(msg)
  }
  return response.json()
}

export async function saveSpotElectricityCappedDates(projectKey = 'daily_report_25_26', cappedDates = []) {
  const url = normalized(`/projects/${encodeURIComponent(projectKey)}/spot_electricity/capped_dates`)
  const response = await authAwareFetch(url, {
    method: 'POST',
    headers: attachAuthHeaders({ 'Content-Type': 'application/json' }),
    body: JSON.stringify({ capped_dates: Array.isArray(cappedDates) ? cappedDates : [] }),
  })
  if (!response.ok) {
    const msg = await parseErrorDetail(response, '保存全局限价日配置失败')
    throw new Error(msg)
  }
  return response.json()
}

export async function getSpotElectricitySyncConfig(projectKey = 'daily_report_25_26') {
  const url = normalized(`/projects/${encodeURIComponent(projectKey)}/spot_electricity/sync/config`)
  const response = await authAwareFetch(url, { headers: attachAuthHeaders() })
  if (!response.ok) {
    const msg = await parseErrorDetail(response, '获取现货电价自动同步配置失败')
    throw new Error(msg)
  }
  return response.json()
}

export async function saveSpotElectricitySyncConfig(projectKey = 'daily_report_25_26', payload = {}) {
  const url = normalized(`/projects/${encodeURIComponent(projectKey)}/spot_electricity/sync/config`)
  const response = await authAwareFetch(url, {
    method: 'POST',
    headers: attachAuthHeaders({ 'Content-Type': 'application/json' }),
    body: JSON.stringify(payload),
  })
  if (!response.ok) {
    const msg = await parseErrorDetail(response, '保存现货电价自动同步配置失败')
    throw new Error(msg)
  }
  return response.json()
}

export async function manualSyncSpotElectricity(projectKey = 'daily_report_25_26', payload = {}) {
  const url = normalized(`/projects/${encodeURIComponent(projectKey)}/spot_electricity/sync/manual`)
  const response = await authAwareFetch(url, {
    method: 'POST',
    headers: attachAuthHeaders({ 'Content-Type': 'application/json' }),
    body: JSON.stringify(payload),
  })
  if (!response.ok) {
    const msg = await parseErrorDetail(response, '手动拉取电力现货数据失败')
    throw new Error(msg)
  }
  return response.json()
}

export async function manualSyncSpotElectricityLive(projectKey = 'daily_report_25_26', date = '') {
  const params = new URLSearchParams()
  if (date && String(date).trim()) {
    params.set('date', String(date).trim())
  }
  const qs = params.toString() ? `?${params.toString()}` : ''
  const url = normalized(`/projects/${encodeURIComponent(projectKey)}/spot_electricity/sync/live${qs}`)
  const response = await authAwareFetch(url, {
    method: 'POST',
    headers: attachAuthHeaders({ 'Content-Type': 'application/json' }),
    body: JSON.stringify(date && String(date).trim() ? { date: String(date).trim() } : {}),
  })
  if (!response.ok) {
    const msg = await parseErrorDetail(response, '手动拉取准实时现货电价失败')
    throw new Error(msg)
  }
  return response.json()
}

export async function getDynamicPlanMeta(projectKey = 'daily_report_25_26') {
  const response = await authAwareFetch(`${projectPath(projectKey)}/dynamic_plan/meta`, {
    method: 'GET',
    headers: attachAuthHeaders(),
  })
  if (!response.ok) {
    const msg = await parseErrorDetail(response, '获取动态计划元数据失败')
    throw new Error(msg)
  }
  return response.json()
}

export async function getDynamicPlanData(projectKey = 'daily_report_25_26', params = {}) {
  const query = new URLSearchParams()
  if (params.company) query.set('company', params.company)
  if (params.start_month) query.set('start_month', params.start_month)
  if (params.end_month) query.set('end_month', params.end_month)
  if (params.plan_type) query.set('plan_type', params.plan_type)

  const url = `${projectPath(projectKey)}/dynamic_plan/plans?${query.toString()}`
  const response = await authAwareFetch(url, {
    method: 'GET',
    headers: attachAuthHeaders(),
  })
  if (!response.ok) {
    const msg = await parseErrorDetail(response, '获取动态计划数据失败')
    throw new Error(msg)
  }
  return response.json()
}

export async function importEnsembleTemperature(projectKey = 'daily_report_25_26') {
  const url = `${projectPath(projectKey)}/dynamic_plan/import_ensemble_temperature`
  const response = await authAwareFetch(url, {
    method: 'POST',
    headers: attachAuthHeaders(),
  })
  if (!response.ok) {
    const msg = await parseErrorDetail(response, '导入35天集合气温预报失败')
    throw new Error(msg)
  }
  return response.json()
}

export async function fetchDynamicDailyDecomposition({
  projectKey = 'daily_report_25_26',
  company = 'Group',
  yearMonth = '2026-11',
} = {}) {
  const url = `${projectPath(projectKey)}/dynamic_plan/daily_decomposition?company=${encodeURIComponent(company)}&year_month=${encodeURIComponent(yearMonth)}`
  const response = await authAwareFetch(url, {
    method: 'GET',
    headers: attachAuthHeaders(),
  })
  if (!response.ok) {
    const msg = await parseErrorDetail(response, '获取动态日分解计划失败')
    throw new Error(msg)
  }
  return response.json()
}

export async function fetchDynamicPlanActuals(projectKey, params, signal) {
  const query = new URLSearchParams(params)
  const response = await authAwareFetch(`${projectPath(projectKey)}/dynamic_plan/actuals?${query}`, {
    method: 'GET', headers: attachAuthHeaders(), signal,
  })
  if (!response.ok) throw new Error(await parseErrorDetail(response, '实际值读取失败'))
  return response.json()
}

export async function fetchDynamicPlanCumulativeActuals(projectKey, params, signal) {
  const response = await authAwareFetch(`${projectPath(projectKey)}/dynamic_plan/cumulative_actuals`, {
    method: 'POST', headers: { ...JSON_HEADERS, ...attachAuthHeaders() }, signal,
    body: JSON.stringify(params),
  })
  if (!response.ok) throw new Error(await parseErrorDetail(response, '累计实际值读取失败'))
  return response.json()
}

export async function fetchMonthlyCoalProgress(projectKey, bizDate, signalOrOptions = null) {
  const isOpts =
    signalOrOptions && typeof signalOrOptions === 'object' && !('aborted' in signalOrOptions)
  const signal = isOpts ? signalOrOptions.signal : signalOrOptions
  const northThreeScope = normalizeNorthThreeScopeParam(isOpts ? signalOrOptions.northThreeScope : '')
  const search = new URLSearchParams({ biz_date: bizDate })
  if (northThreeScope) {
    search.set('north_three_scope', northThreeScope)
  }
  const response = await authAwareFetch(`${projectPath(projectKey)}/dynamic_plan/monthly_coal_progress?${search.toString()}`, {
    method: 'GET', headers: attachAuthHeaders(), signal,
  })
  if (!response.ok) throw new Error(await parseErrorDetail(response, '月度标煤计划读取失败'))
  return response.json()
}

export async function fetchCoalPlanComparison({
  projectKey = 'daily_report_25_26',
  bizDate = '',
  company = 'Group',
  northThreeScope = '',
  signal = null,
} = {}) {
  const search = new URLSearchParams({
    biz_date: bizDate,
    company,
  })
  const cleanScope = normalizeNorthThreeScopeParam(northThreeScope)
  if (cleanScope) {
    search.set('north_three_scope', cleanScope)
  }
  const url = `${projectPath(projectKey)}/dynamic_plan/coal_plan_comparison?${search.toString()}`
  const response = await authAwareFetch(url, {
    method: 'GET',
    headers: attachAuthHeaders(),
    signal,
  })
  if (!response.ok) {
    const msg = await parseErrorDetail(response, '获取标煤计划对比数据失败')
    throw new Error(msg)
  }
  return response.json()
}



export async function updateDynamicPlanKParameters(projectKey = 'daily_report_25_26', payload) {
  const url = `${projectPath(projectKey)}/dynamic_plan/update_k_parameters`
  const response = await authAwareFetch(url, {
    method: 'POST',
    headers: attachAuthHeaders(JSON_HEADERS),
    body: JSON.stringify(payload),
  })
  if (!response.ok) {
    const msg = await parseErrorDetail(response, '保存 k/m 模型参数失败')
    throw new Error(msg)
  }
  return response.json()
}

export async function checkSpotElectricityExists(projectKey = 'daily_report_25_26', date) {
  const url = normalized(`/projects/${encodeURIComponent(projectKey)}/spot_electricity/sync/check_exists?date=${encodeURIComponent(date)}`)
  const response = await authAwareFetch(url, {
    method: 'GET',
    headers: attachAuthHeaders(),
  })
  if (!response.ok) {
    const msg = await parseErrorDetail(response, '检查现货数据存在性失败')
    throw new Error(msg)
  }
  return response.json()
}

// 供暖期指标竞赛：一键系统自动取数
export async function fetchCompetitionAutoData(month, projectKey = 'monthly_data_show') {
  const query = `?month=${encodeURIComponent(month)}`
  const url = `${projectPath(projectKey)}/monthly-data-show/competition/auto-fetch${query}`
  const response = await authAwareFetch(url, {
    method: 'GET',
    headers: attachAuthHeaders({ Accept: 'application/json' }),
  })
  if (!response.ok) {
    const errorMsg = await parseErrorDetail(response, '从系统自动提取竞赛指标数据失败')
    throw new Error(errorMsg)
  }
  return response.json()
}

// 供暖期指标竞赛：读取已存测算记录
export async function getCompetitionRecord(month, projectKey = 'monthly_data_show') {
  const query = `?month=${encodeURIComponent(month)}`
  const url = `${projectPath(projectKey)}/monthly-data-show/competition/record${query}`
  const response = await authAwareFetch(url, {
    method: 'GET',
    headers: attachAuthHeaders({ Accept: 'application/json' }),
  })
  if (!response.ok) {
    const errorMsg = await parseErrorDetail(response, '读取已保存竞赛记录失败')
    throw new Error(errorMsg)
  }
  return response.json()
}

// 供暖期指标竞赛：汇总多月份定稿与兑现台账
export async function fetchCompetitionSeasonRecords(
  months = ['2026-11', '2026-12', '2027-01', '2027-02', '2027-03'],
  projectKey = 'monthly_data_show',
) {
  const query = new URLSearchParams({
    months: Array.isArray(months) ? months.join(',') : String(months || ''),
  })
  const url = `${projectPath(projectKey)}/monthly-data-show/competition/records?${query}`
  const response = await authAwareFetch(url, {
    method: 'GET',
    headers: attachAuthHeaders({ Accept: 'application/json' }),
  })
  if (!response.ok) {
    const errorMsg = await parseErrorDetail(response, '获取供暖期兑现记录失败')
    throw new Error(errorMsg)
  }
  return response.json()
}

// 供暖期指标竞赛：持久化保存打分测算记录（支持 saved / final）
export async function saveCompetitionRecord(month, payload = {}, projectKey = 'monthly_data_show') {
  const url = `${projectPath(projectKey)}/monthly-data-show/competition/save`
  const body = {
    month,
    status: payload.status ?? 'saved',
    base_reward: payload.baseReward ?? payload.base_reward ?? null,
    extra_reward: payload.extraReward ?? payload.extra_reward ?? null,
    total_reward: payload.totalReward ?? payload.total_reward ?? 0,
    disqualified_count: payload.disqualifiedCount ?? payload.disqualified_count ?? 0,
    data_payload: payload.dataPayload ?? payload.data_payload ?? [],
    summary_payload: payload.summaryPayload ?? payload.summary_payload ?? {},
  }
  const response = await authAwareFetch(url, {
    method: 'POST',
    headers: attachAuthHeaders({
      'Content-Type': 'application/json',
      Accept: 'application/json',
    }),
    body: JSON.stringify(body),
  })
  if (!response.ok) {
    const errorMsg = await parseErrorDetail(response, '持久化保存竞赛测算记录失败')
    throw new Error(errorMsg)
  }
  return response.json()
}

// 供暖期指标竞赛：解除已发布定稿状态，恢复可编辑
export async function unlockCompetitionRecord(month, projectKey = 'monthly_data_show') {
  const url = `${projectPath(projectKey)}/monthly-data-show/competition/unlock`
  const response = await authAwareFetch(url, {
    method: 'POST',
    headers: attachAuthHeaders({
      'Content-Type': 'application/json',
      Accept: 'application/json',
    }),
    body: JSON.stringify({ month }),
  })
  if (!response.ok) {
    const errorMsg = await parseErrorDetail(response, '解除竞赛定稿状态失败')
    throw new Error(errorMsg)
  }
  return response.json()
}

// 供暖期指标竞赛：导出 3-Sheet 联动 Excel 考评报表
export async function exportCompetitionExcel(month, payload = {}, projectKey = 'monthly_data_show') {
  const url = `${projectPath(projectKey)}/monthly-data-show/competition/export`
  const body = {
    month: month || '',
    month_label: payload.monthLabel ?? payload.month_label ?? month ?? '',
    status_note: payload.statusNote ?? payload.status_note ?? '',
    units_data: payload.unitsData ?? payload.units_data ?? [],
    custom_extra_rewards: payload.customExtraRewards ?? payload.custom_extra_rewards ?? [],
    include_yoy_actual: Boolean(payload.includeYoyActual ?? payload.include_yoy_actual ?? false),
  }
  const response = await authAwareFetch(url, {
    method: 'POST',
    headers: attachAuthHeaders({
      'Content-Type': 'application/json',
      Accept: 'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet',
    }),
    body: JSON.stringify(body),
  })
  if (!response.ok) {
    const errorMsg = await parseErrorDetail(response, '导出竞赛考评报表失败')
    throw new Error(errorMsg)
  }
  const blob = await response.blob()
  const disposition = response.headers.get('content-disposition') || ''
  let filename = `供暖期指标竞赛考评表_${month || 'export'}.xlsx`
  const utf8Matched = disposition.match(/filename\*=UTF-8''([^;]+)/i)
  if (utf8Matched && utf8Matched[1]) {
    try {
      filename = decodeURIComponent(utf8Matched[1].trim())
    } catch {
      // keep fallback filename
    }
  } else {
    const plainMatched = disposition.match(/filename=\"?([^\";]+)\"?/i)
    if (plainMatched && plainMatched[1]) {
      filename = plainMatched[1].trim()
    }
  }
  return { blob, filename }
}

// 主城区供热运行联合评价模型测算接口（面向所有有权访问生产日报项目的用户组）
export async function getJointEvaluation(projectKey = 'daily_report_25_26', params = {}) {
  const search = new URLSearchParams()
  if (params.mode) search.set('mode', params.mode)
  if (params.biz_date) search.set('biz_date', params.biz_date)
  if (params.start_date) search.set('start_date', params.start_date)
  if (params.end_date) search.set('end_date', params.end_date)
  if (params.period_days != null) search.set('period_days', String(params.period_days))
  if (params.period_count != null) search.set('period_count', String(params.period_count))
  const qs = search.toString()
  const response = await authAwareFetch(
    `${projectPath(projectKey)}/joint-evaluation${qs ? `?${qs}` : ''}`,
    {
      headers: attachAuthHeaders({ Accept: 'application/json' }),
      cache: 'no-store',
    },
  )
  if (!response.ok) {
    throw new Error(await parseErrorDetail(response, '获取主城区供热联合评价模型数据失败'))
  }
  return response.json()
}

// 读取北部三家单位（金州、北方、金普）集团口径三态运行模式配置
export async function getUnitScopeConfig(projectKey = 'daily_report_25_26') {
  const response = await authAwareFetch(`${projectPath(projectKey)}/global-management/unit-scope`, {
    headers: attachAuthHeaders({ Accept: 'application/json' }),
    cache: 'no-store',
  })
  if (!response.ok) {
    throw new Error(await parseErrorDetail(response, '读取集团口径运行模式失败'))
  }
  return response.json()
}

// 保存北部三家单位集团口径三态运行模式配置（不修改数据库）
export async function saveUnitScopeConfig(projectKey = 'daily_report_25_26', payload = {}) {
  const response = await authAwareFetch(`${projectPath(projectKey)}/global-management/unit-scope`, {
    method: 'POST',
    headers: attachAuthHeaders({
      'Content-Type': 'application/json',
      Accept: 'application/json',
    }),
    body: JSON.stringify(payload || {}),
  })
  if (!response.ok) {
    throw new Error(await parseErrorDetail(response, '保存集团口径运行模式失败'))
  }
  return response.json()
}





