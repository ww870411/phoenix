import assert from 'node:assert/strict'
import test from 'node:test'
import { createLiveAutoRefresher } from '../src/projects/daily_report_25_26/utils/spotLivePolling.js'

test('LIVE 模式按周期触发刷新，退出 LIVE 或隐藏标签页时跳过/停止', async () => {
  let live = true
  let hidden = false
  let nowMs = 1000
  let refreshCount = 0
  let scheduledCb = null
  let clearedId = null

  const refresher = createLiveAutoRefresher({
    isLive: () => live,
    isHidden: () => hidden,
    onRefresh: async () => {
      refreshCount += 1
    },
    intervalMs: 30000,
    visibilityStaleMs: 10000,
    now: () => nowMs,
    setIntervalFn: (fn) => {
      scheduledCb = fn
      return 101
    },
    clearIntervalFn: (id) => {
      clearedId = id
    },
  })

  refresher.start()
  assert.equal(refresher.isRunning(), true)

  // 可见且处于 LIVE 时触发刷新
  await scheduledCb()
  assert.equal(refreshCount, 1)

  // 标签页隐藏时跳过轮询
  hidden = true
  await scheduledCb()
  assert.equal(refreshCount, 1)

  // 切回可见且超过过期阈值时立即补刷新
  hidden = false
  nowMs += 15000
  await refresher.handleVisibilityChange()
  assert.equal(refreshCount, 2)

  // 刚刷新过未超阈值时切回不重复刷新
  nowMs += 2000
  const triggeredTooSoon = await refresher.handleVisibilityChange()
  assert.equal(triggeredTooSoon, false)
  assert.equal(refreshCount, 2)

  // 退出 LIVE 模式后下一次 tick 自动停止定时器
  live = false
  await scheduledCb()
  assert.equal(clearedId, 101)
  assert.equal(refresher.isRunning(), false)
  assert.equal(refreshCount, 2)
})

test('并发防护：上一次静默刷新未完成时不重入触发', async () => {
  let resolvePending = null
  let calls = 0

  const refresher = createLiveAutoRefresher({
    isLive: () => true,
    onRefresh: () => new Promise((resolve) => {
      calls += 1
      resolvePending = resolve
    }),
  })

  const first = refresher.triggerNow()
  const second = await refresher.triggerNow()
  assert.equal(second, false)
  assert.equal(calls, 1)

  resolvePending()
  assert.equal(await first, true)

  // 完成后可再次触发
  const third = refresher.triggerNow()
  resolvePending()
  assert.equal(await third, true)
  assert.equal(calls, 2)
})
