/**
 * 电力现货市场数据页 LIVE 准实时模式前端自动刷新控制器。
 *
 * 仅在当前处于单日 LIVE（source_type='real'）视图且页面标签页可见时按固定周期静默拉取最新点位与汇总，
 * 并在标签页从后台切回前台时按过期阈值触发一次即时补刷新。
 */

export const LIVE_REFRESH_INTERVAL_MS = 30000
export const LIVE_VISIBILITY_STALE_MS = 10000

/**
 * 创建 LIVE 模式自动轮询控制器。
 *
 * @param {Object} options
 * @param {() => boolean} options.isLive 当前是否处于 LIVE 模式
 * @param {() => boolean} [options.isHidden] 页面是否处于后台隐藏状态
 * @param {() => Promise<void> | void} options.onRefresh 静默刷新回调
 * @param {number} [options.intervalMs] 轮询周期（毫秒）
 * @param {number} [options.visibilityStaleMs] 切回前台触发补刷新的最小间隔（毫秒）
 * @param {() => number} [options.now] 当前时间戳函数
 * @param {Function} [options.setIntervalFn] 定时器注入（便于单测）
 * @param {Function} [options.clearIntervalFn] 清理定时器注入（便于单测）
 */
export function createLiveAutoRefresher({
  isLive,
  isHidden = () => false,
  onRefresh,
  intervalMs = LIVE_REFRESH_INTERVAL_MS,
  visibilityStaleMs = LIVE_VISIBILITY_STALE_MS,
  now = () => Date.now(),
  setIntervalFn = setInterval,
  clearIntervalFn = clearInterval,
}) {
  let timerId = null
  let inFlight = false
  let lastRefreshAt = 0

  async function runRefresh() {
    if (!isLive() || inFlight) return false
    inFlight = true
    try {
      await onRefresh()
      return true
    } finally {
      lastRefreshAt = now()
      inFlight = false
    }
  }

  function stop() {
    if (timerId != null) {
      clearIntervalFn(timerId)
      timerId = null
    }
  }

  function start() {
    if (!isLive()) {
      stop()
      return
    }
    if (!lastRefreshAt) {
      lastRefreshAt = now()
    }
    if (timerId != null) return
    timerId = setIntervalFn(() => {
      if (!isLive()) {
        stop()
        return
      }
      if (!isHidden()) {
        void runRefresh()
      }
    }, intervalMs)
  }

  function markSynced() {
    lastRefreshAt = now()
  }

  function handleVisibilityChange() {
    if (!isLive() || isHidden()) return false
    if (now() - lastRefreshAt >= visibilityStaleMs) {
      return runRefresh()
    }
    return false
  }

  return {
    start,
    stop,
    markSynced,
    handleVisibilityChange,
    triggerNow: runRefresh,
    isRunning: () => timerId != null,
  }
}
