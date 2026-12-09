import { postAdminAuditEvents } from './api'

const BUFFER_LIMIT = 20
const FLUSH_INTERVAL_MS = 4000
const CLICK_SELECTOR = 'button, a, [role="button"], .btn, .tab-btn, .list-btn'

let queue = []
let timerId = null
let initialized = false
let detachClick = null
let stopRouterHook = null
let getAuthStore = null
let cachedStaticDeviceProfile = null
let deviceProfilePromise = null

function nowIso() {
  return new Date().toISOString()
}

function getScreenResolution() {
  try {
    const w = Number(window?.screen?.width)
    const h = Number(window?.screen?.height)
    if (Number.isFinite(w) && Number.isFinite(h) && w > 0 && h > 0) {
      return `${Math.round(w)}x${Math.round(h)}`
    }
  } catch {
    // ignore
  }
  return ''
}

function getCpuCores() {
  try {
    const cores = Number(navigator?.hardwareConcurrency)
    if (Number.isFinite(cores) && cores > 0) {
      return Math.round(cores)
    }
  } catch {
    // ignore
  }
  return null
}

function getDeviceMemory() {
  try {
    const mem = Number(navigator?.deviceMemory)
    if (Number.isFinite(mem) && mem > 0) {
      return mem
    }
  } catch {
    // ignore
  }
  return null
}

function getGpuRenderer() {
  try {
    if (typeof document === 'undefined') return ''
    const canvas = document.createElement('canvas')
    const gl =
      canvas.getContext('webgl2') ||
      canvas.getContext('webgl') ||
      canvas.getContext('experimental-webgl')
    if (!gl) return ''
    let renderer = ''
    try {
      const debugInfo = gl.getExtension('WEBGL_debug_renderer_info')
      if (debugInfo) {
        renderer = String(gl.getParameter(debugInfo.UNMASKED_RENDERER_WEBGL) || '').trim()
      }
      if (!renderer) {
        renderer = String(gl.getParameter(gl.RENDERER) || '').trim()
      }
    } finally {
      try {
        gl.getExtension('WEBGL_lose_context')?.loseContext()
      } catch {
        // ignore
      }
    }
    return renderer.slice(0, 200)
  } catch {
    return ''
  }
}

function parseOsFromUserAgent(ua) {
  const text = String(ua || '')
  if (/Windows NT 10\.0/i.test(text)) return 'Windows 10/11'
  if (/Windows NT 6\.3/i.test(text)) return 'Windows 8.1'
  if (/Windows NT 6\.2/i.test(text)) return 'Windows 8'
  if (/Windows NT 6\.1/i.test(text)) return 'Windows 7'
  if (/Windows/i.test(text)) return 'Windows'
  if (/iPhone|iPad|iPod/i.test(text)) return 'iOS'
  if (/Android/i.test(text)) return 'Android'
  if (/Mac OS X|Macintosh/i.test(text)) return 'macOS'
  if (/Linux/i.test(text)) return 'Linux'
  return 'Unknown OS'
}

function parseBrowserFromUserAgent(ua) {
  const text = String(ua || '')
  let match = text.match(/Edg(?:e|A|iOS)?\/(\d+)/i)
  if (match) return `Edge ${match[1]}`
  match = text.match(/OPR\/(\d+)/i)
  if (match) return `Opera ${match[1]}`
  match = text.match(/MicroMessenger\/(\d+)/i)
  if (match) return `WeChat ${match[1]}`
  match = text.match(/Firefox\/(\d+)/i)
  if (match) return `Firefox ${match[1]}`
  match = text.match(/Chrome\/(\d+)/i)
  if (match) return `Chrome ${match[1]}`
  match = text.match(/Version\/(\d+)[^ ]*\s+Safari/i)
  if (match) return `Safari ${match[1]}`
  if (/Safari/i.test(text)) return 'Safari'
  return 'Unknown Browser'
}

async function detectOsAndBrowser() {
  const ua = typeof navigator !== 'undefined' ? navigator.userAgent || '' : ''
  let osName = parseOsFromUserAgent(ua)
  let browserInfo = parseBrowserFromUserAgent(ua)

  try {
    const uaData = navigator?.userAgentData
    if (uaData) {
      if (Array.isArray(uaData.brands) && uaData.brands.length) {
        const brandRules = [
          ['Microsoft Edge', 'Edge'],
          ['Opera', 'Opera'],
          ['Brave', 'Brave'],
          ['Vivaldi', 'Vivaldi'],
          ['Google Chrome', 'Chrome'],
          ['Chromium', 'Chromium'],
        ]
        for (const [needle, label] of brandRules) {
          const hit = uaData.brands.find((b) => String(b?.brand || '').includes(needle))
          if (hit) {
            const major = String(hit.version || '').split('.')[0]
            browserInfo = major ? `${label} ${major}` : label
            break
          }
        }
      }

      if (typeof uaData.getHighEntropyValues === 'function') {
        const high = await Promise.race([
          uaData.getHighEntropyValues(['platform', 'platformVersion']),
          new Promise((resolve) => window.setTimeout(() => resolve(null), 200)),
        ])
        if (high && high.platform) {
          const platform = String(high.platform)
          const majorVer = parseInt(String(high.platformVersion || '0').split('.')[0], 10)
          if (platform === 'Windows') {
            if (Number.isFinite(majorVer) && majorVer >= 13) {
              osName = 'Windows 11'
            } else if (Number.isFinite(majorVer) && majorVer >= 1) {
              osName = 'Windows 10'
            } else {
              osName = 'Windows'
            }
          } else if (platform === 'macOS') {
            osName = Number.isFinite(majorVer) && majorVer > 0 ? `macOS ${majorVer}` : 'macOS'
          } else {
            osName = platform
          }
        }
      }
    }
  } catch {
    // 降级保留 UA 解析结果
  }

  return { os_name: osName, browser_info: browserInfo }
}

async function ensureStaticDeviceProfile() {
  if (cachedStaticDeviceProfile) return cachedStaticDeviceProfile
  if (!deviceProfilePromise) {
    deviceProfilePromise = (async () => {
      const { os_name, browser_info } = await detectOsAndBrowser()
      cachedStaticDeviceProfile = {
        os_name,
        browser_info,
        gpu_renderer: getGpuRenderer(),
        cpu_cores: getCpuCores(),
        device_memory: getDeviceMemory(),
      }
      return cachedStaticDeviceProfile
    })()
  }
  try {
    return await Promise.race([
      deviceProfilePromise,
      new Promise((resolve) => window.setTimeout(() => resolve(cachedStaticDeviceProfile || {
        os_name: parseOsFromUserAgent(navigator?.userAgent),
        browser_info: parseBrowserFromUserAgent(navigator?.userAgent),
        gpu_renderer: getGpuRenderer(),
        cpu_cores: getCpuCores(),
        device_memory: getDeviceMemory(),
      }), 250)),
    ])
  } catch {
    return {
      os_name: parseOsFromUserAgent(navigator?.userAgent),
      browser_info: parseBrowserFromUserAgent(navigator?.userAgent),
      gpu_renderer: '',
      cpu_cores: getCpuCores(),
      device_memory: getDeviceMemory(),
    }
  }
}

function getCurrentUser() {
  const auth = typeof getAuthStore === 'function' ? getAuthStore() : null
  if (!auth || !auth.isAuthenticated) return null
  return auth.user || null
}

function normalizeLabel(text) {
  const value = String(text || '').replace(/\s+/g, ' ').trim()
  return value.slice(0, 80)
}

function enqueue(event) {
  if (!event || !event.action) return
  queue.push({
    category: event.category || 'ui',
    action: event.action,
    page: event.page || window.location.pathname,
    target: event.target || '',
    detail: event.detail && typeof event.detail === 'object' ? event.detail : {},
    screen_resolution: getScreenResolution(),
    ts: nowIso(),
  })
  if (queue.length >= BUFFER_LIMIT) {
    flush().catch(() => {})
  }
}

async function flush() {
  if (!queue.length) return
  const user = getCurrentUser()
  if (!user) {
    queue = []
    return
  }
  const profile = await ensureStaticDeviceProfile()
  const batch = queue.slice(0, BUFFER_LIMIT).map((item) => ({
    ...item,
    os_name: profile.os_name || '',
    browser_info: profile.browser_info || '',
    gpu_renderer: profile.gpu_renderer || '',
    cpu_cores: profile.cpu_cores,
    device_memory: profile.device_memory,
  }))
  queue = queue.slice(BUFFER_LIMIT)
  try {
    await postAdminAuditEvents(batch)
  } catch (err) {
    console.warn('审计日志上报失败', err)
  }
}

function startTimer() {
  stopTimer()
  timerId = window.setInterval(() => {
    flush().catch(() => {})
  }, FLUSH_INTERVAL_MS)
}

function stopTimer() {
  if (timerId) {
    clearInterval(timerId)
    timerId = null
  }
}

function buildClickTarget(element) {
  const label = normalizeLabel(element?.innerText || element?.textContent || '')
  if (label) return label
  const id = String(element?.id || '').trim()
  if (id) return `#${id}`
  const className = String(element?.className || '').trim()
  if (className) return className.split(/\s+/).slice(0, 2).join('.')
  return element?.tagName?.toLowerCase() || 'unknown'
}

function attachClickTracking() {
  const onClick = (evt) => {
    const target = evt.target instanceof Element ? evt.target.closest(CLICK_SELECTOR) : null
    if (!target) return
    enqueue({
      category: 'ui',
      action: 'click',
      target: buildClickTarget(target),
      detail: {
        tag: target.tagName?.toLowerCase() || '',
      },
    })
  }
  document.addEventListener('click', onClick, true)
  detachClick = () => {
    document.removeEventListener('click', onClick, true)
  }
}

export function initAuditTracking({ router, resolveAuthStore }) {
  if (initialized || typeof window === 'undefined') return
  initialized = true
  getAuthStore = resolveAuthStore
  // 预热设备特征采集（OS/浏览器/显卡/CPU/内存），避免首条埋点异步竞态
  ensureStaticDeviceProfile().catch(() => {})

  stopRouterHook = router.afterEach((to, from) => {
    const auth = getCurrentUser()
    if (!auth) return
    enqueue({
      category: 'navigation',
      action: 'page_open',
      page: to.fullPath,
      target: to.name ? String(to.name) : to.path,
      detail: {
        from: from?.fullPath || '',
      },
    })
  })
  attachClickTracking()
  startTimer()
}

export function stopAuditTracking() {
  if (!initialized) return
  stopTimer()
  if (typeof stopRouterHook === 'function') stopRouterHook()
  stopRouterHook = null
  if (typeof detachClick === 'function') detachClick()
  detachClick = null
  initialized = false
}
