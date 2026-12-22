/**
 * 会议助手（meeting_assistant）前端 API 客户端 —— 仅限 Global_admin 访问。
 */

import { useAuthStore } from '../../daily_report_25_26/store/auth'

const BASE_PATH = '/api/v1/projects/meeting_assistant/speeches'

async function request(path, options = {}) {
  const auth = useAuthStore()
  const headers = {
    'Content-Type': 'application/json',
    ...(options.headers || {}),
  }
  if (auth.token) {
    headers.Authorization = `Bearer ${auth.token}`
  }

  const response = await fetch(`${BASE_PATH}${path}`, {
    ...options,
    headers,
  })

  let payload = null
  try {
    payload = await response.json()
  } catch {
    payload = null
  }

  if (!response.ok) {
    const detail = payload?.detail || payload?.message || `请求失败（HTTP ${response.status}）`
    throw new Error(detail)
  }
  return payload
}

/** 获取筛选元数据（会议列表、发言人、主题短标签、单位简称与统计）。 */
export function fetchSpeechMeta() {
  return request('/meta')
}

/** 多维查询讲话记录或金句速览。 */
export function fetchSpeechEntries(params = {}) {
  const qs = new URLSearchParams()
  if (params.only_golden) qs.set('only_golden', 'true')
  if (Array.isArray(params.session_ids) && params.session_ids.length) {
    qs.set('session_ids', params.session_ids.join(','))
  } else if (params.session_id) {
    qs.set('session_id', String(params.session_id))
  }
  if (params.speaker) qs.set('speaker', params.speaker)
  if (params.topic) qs.set('topic', params.topic)
  if (params.unit) qs.set('unit', params.unit)
  if (params.keyword) qs.set('keyword', params.keyword)
  if (params.limit) qs.set('limit', String(params.limit))
  if (params.offset) qs.set('offset', String(params.offset))
  const suffix = qs.toString() ? `?${qs.toString()}` : ''
  return request(`/entries${suffix}`)
}

/** 新增单条讲话语录。 */
export function createSpeechEntry(payload) {
  return request('/entries', {
    method: 'POST',
    body: JSON.stringify(payload),
  })
}

/** 更新单条讲话语录（支持局部更新，如切换金句）。 */
export function updateSpeechEntry(entryId, payload) {
  return request(`/entries/${encodeURIComponent(entryId)}`, {
    method: 'PUT',
    body: JSON.stringify(payload),
  })
}

/** 删除单条讲话语录。 */
export function deleteSpeechEntry(entryId) {
  return request(`/entries/${encodeURIComponent(entryId)}`, {
    method: 'DELETE',
  })
}

/** 批量导入会议与语录 JSON。 */
export function importSpeechesJson(data, replaceExisting = false) {
  return request('/import', {
    method: 'POST',
    body: JSON.stringify({ data, replace_existing: replaceExisting }),
  })
}

/** 删除整场会议及其关联语录。 */
export function deleteSpeechSession(sessionId) {
  return request(`/sessions/${encodeURIComponent(sessionId)}`, {
    method: 'DELETE',
  })
}

/** 读取指定会议完整纪要/整理稿文本。 */
export function fetchSpeechSessionDoc(sessionId) {
  return request(`/sessions/${encodeURIComponent(sessionId)}/doc`)
}

/** 更新会议元数据或纪要全文。 */
export function updateSpeechSession(sessionId, payload) {
  return request(`/sessions/${encodeURIComponent(sessionId)}`, {
    method: 'PUT',
    body: JSON.stringify(payload),
  })
}
