<template>
  <div class="spot-sync-panel">
    <!-- 顶部切换卡 -->
    <section class="section-card">
      <div class="card-header-row">
        <div class="card-header-with-tag">
          <h3 class="card-header">⚡ 电力现货数据获取</h3>
          <span class="header-pill">发改委 T+1 (history) · 准实时当日 (real)</span>
        </div>
        <button
          class="btn ghost compact-btn"
          type="button"
          :disabled="loadingConfig"
          @click="loadSyncConfig"
        >
          {{ loadingConfig ? '刷新中…' : '🔄 刷新状态' }}
        </button>
      </div>

      <div class="spot-subtab-bar" role="tablist" aria-label="数据源切换">
        <button
          type="button"
          role="tab"
          :aria-selected="activeSourceTab === 'fgw'"
          :class="['spot-subtab-btn', { active: activeSourceTab === 'fgw' }]"
          @click="activeSourceTab = 'fgw'"
        >
          <span>🏛️ 发改委接口</span>
          <span class="subtab-tag">history</span>
        </button>
        <button
          type="button"
          role="tab"
          :aria-selected="activeSourceTab === 'eleciq'"
          :class="['spot-subtab-btn', { active: activeSourceTab === 'eleciq' }]"
          @click="activeSourceTab = 'eleciq'"
        >
          <span>⚡ 准实时接口</span>
          <span class="subtab-tag">real</span>
        </button>
      </div>
    </section>

    <!-- ========================================== -->
    <!-- 子模块 1: 🏛️ 发改委接口 (history) -->
    <!-- ========================================== -->
    <div v-show="activeSourceTab === 'fgw'" class="spot-subpane">
      <!-- 状态 + 地址与自动配置 -->
      <section class="section-card">
        <div class="card-header-row">
          <h4 class="card-header">📡 状态与自动同步设置</h4>
          <div class="section-actions">
            <button
              class="btn ghost compact-btn"
              type="button"
              :disabled="savingFgwConfig || loadingConfig"
              @click="resetFgwDefaultUrl"
            >
              默认地址
            </button>
            <button
              class="btn primary compact-btn"
              type="button"
              :disabled="savingFgwConfig || loadingConfig"
              @click="handleSaveFgwConfig"
            >
              {{ savingFgwConfig ? '保存中…' : '💾 保存设置' }}
            </button>
          </div>
        </div>

        <div class="spot-status-bar">
          <span
            :class="[
              'spot-status-pill',
              !config.enabled ? 'is-paused' : config.last_run_status === 'RETRYING' ? 'is-retrying' : 'is-enabled',
            ]"
          >
            <span class="spot-status-dot"></span>
            {{ !config.enabled ? '已暂停' : config.last_run_status === 'RETRYING' ? '重试探测中' : '自动守候中' }}
          </span>
          <div class="spot-status-meta">
            <span>下次探测：<strong>{{ config.next_run_time || '—' }}</strong></span>
            <span>最近入库：<strong>{{ config.last_sync_date || '—' }}</strong></span>
            <span>最近运行：<strong>{{ config.last_run_time || '—' }}</strong></span>
          </div>
        </div>

        <div v-if="config.last_run_message" class="spot-msg-banner">
          {{ config.last_run_message }}
        </div>

        <div class="spot-form-grid">
          <label class="field field-full">
            <span class="field-title">接口地址</span>
            <input
              v-model.trim="config.fgw_api_url"
              type="url"
              class="input"
              :disabled="loadingConfig || savingFgwConfig"
              placeholder="https://fgw.ln.gov.cn/indexview/api/getLine"
            />
          </label>

          <div class="field">
            <span class="field-title">自动拉取</span>
            <label class="spot-switch-row">
              <input type="checkbox" class="spot-switch-input" v-model="config.enabled" />
              <span>{{ config.enabled ? '已开启' : '已关闭' }}</span>
            </label>
          </div>

          <label class="field">
            <span class="field-title">每日启动时间</span>
            <input type="time" class="input" v-model="config.cron_time" />
          </label>

          <label class="field">
            <span class="field-title">重试间隔（分钟）</span>
            <input type="number" class="input" v-model.number="config.retry_interval_minutes" min="1" max="120" />
          </label>

          <label class="field">
            <span class="field-title">单日最大重试次数</span>
            <input type="number" class="input" v-model.number="config.max_retries_per_day" min="1" max="144" />
          </label>
        </div>

        <p v-if="fgwConfigTip" :class="['page-tip', fgwConfigTip.type]" role="status">{{ fgwConfigTip.text }}</p>
      </section>

      <!-- 手动拉取 -->
      <section class="section-card">
        <div class="card-header-row">
          <h4 class="card-header">🚀 手动拉取</h4>
        </div>

        <div class="spot-manual-bar">
          <div class="spot-radio-group">
            <label class="spot-radio-label">
              <input type="radio" value="yesterday" v-model="fgwManualMode" />
              <span>昨日（{{ yesterdayDateStr }}）</span>
            </label>
            <label class="spot-radio-label">
              <input type="radio" value="specific" v-model="fgwManualMode" />
              <span>指定日期</span>
            </label>
            <input
              v-if="fgwManualMode === 'specific'"
              v-model="fgwManualDate"
              type="date"
              class="input spot-date-input"
            />
          </div>

          <button
            v-if="!showOverwriteConfirm"
            class="btn primary compact-btn"
            type="button"
            :disabled="fgwManualLoading"
            @click="handleFgwManualSync(false)"
          >
            {{ fgwManualLoading ? '拉取中…' : '⚡ 立即拉取入库' }}
          </button>
        </div>

        <div v-if="showOverwriteConfirm" class="spot-overwrite-box">
          <div class="overwrite-desc">{{ overwriteConfirmMessage }}</div>
          <div class="section-actions">
            <button
              class="btn danger compact-btn"
              type="button"
              :disabled="fgwManualLoading"
              @click="handleFgwManualSync(true)"
            >
              {{ fgwManualLoading ? '覆盖中…' : `确认覆盖【${overwriteTargetDate}】` }}
            </button>
            <button
              class="btn ghost compact-btn"
              type="button"
              :disabled="fgwManualLoading"
              @click="cancelOverwrite"
            >
              取消
            </button>
          </div>
        </div>

        <p v-if="fgwManualTip" :class="['page-tip', fgwManualTip.type]" role="status">{{ fgwManualTip.text }}</p>
      </section>
    </div>

    <!-- ========================================== -->
    <!-- 子模块 2: ⚡ 准实时接口 (real) -->
    <!-- ========================================== -->
    <div v-show="activeSourceTab === 'eleciq'" class="spot-subpane">
      <!-- 状态 + 地址与自动配置 -->
      <section class="section-card">
        <div class="card-header-row">
          <h4 class="card-header">📡 状态与自动轮询设置</h4>
          <div class="section-actions">
            <button
              class="btn ghost compact-btn"
              type="button"
              :disabled="savingLiveConfig || loadingConfig"
              @click="resetEleciqDefaultUrl"
            >
              默认地址
            </button>
            <button
              class="btn primary compact-btn"
              type="button"
              :disabled="savingLiveConfig || loadingConfig"
              @click="handleSaveLiveConfig"
            >
              {{ savingLiveConfig ? '保存中…' : '💾 保存设置' }}
            </button>
          </div>
        </div>

        <div class="spot-status-bar">
          <span
            :class="[
              'spot-status-pill',
              !config.live_enabled ? 'is-paused' : config.live_last_run_status === 'FAILED' ? 'is-retrying' : 'is-enabled',
            ]"
          >
            <span class="spot-status-dot"></span>
            {{
              !config.live_enabled
                ? '已暂停'
                : config.live_last_run_status === 'FAILED'
                  ? '最近拉取异常'
                  : `自动轮询中（每 ${config.live_interval_minutes || 15} 分钟）`
            }}
          </span>
          <div class="spot-status-meta">
            <span>覆盖范围：<strong>全部可用日期（跳过 history）</strong></span>
            <span>最近同步：<strong>{{ config.live_last_sync_date || '—' }}</strong></span>
            <span>最近运行：<strong>{{ config.live_last_run_time || '—' }}</strong></span>
          </div>
        </div>

        <div v-if="config.live_last_run_message" class="spot-msg-banner">
          {{ config.live_last_run_message }}
        </div>

        <div class="spot-form-grid">
          <label class="field field-full">
            <span class="field-title">接口地址</span>
            <input
              v-model.trim="config.eleciq_api_url"
              type="url"
              class="input"
              :disabled="loadingConfig || savingLiveConfig"
              placeholder="https://www.eleciq.com/api/energy/home-market?province=liaoning&scope=province"
            />
          </label>

          <div class="field">
            <span class="field-title">自动轮询</span>
            <label class="spot-switch-row">
              <input type="checkbox" class="spot-switch-input" v-model="config.live_enabled" />
              <span>{{ config.live_enabled ? '已开启' : '已关闭' }}</span>
            </label>
          </div>

          <label class="field">
            <span class="field-title">轮询间隔（分钟）</span>
            <input
              type="number"
              class="input"
              v-model.number="config.live_interval_minutes"
              min="1"
              max="120"
            />
          </label>
        </div>

        <p v-if="liveConfigTip" :class="['page-tip', liveConfigTip.type]" role="status">{{ liveConfigTip.text }}</p>
      </section>

      <!-- 手动拉取 -->
      <section class="section-card">
        <div class="card-header-row">
          <h4 class="card-header">⚡ 手动拉取</h4>
        </div>

        <div class="spot-manual-bar">
          <div class="spot-radio-group">
            <label class="spot-radio-label">
              <input type="radio" value="all" v-model="liveManualMode" />
              <span>全部可用日期（跳过 history）</span>
            </label>
            <label class="spot-radio-label">
              <input type="radio" value="specific" v-model="liveManualMode" />
              <span>指定日期</span>
            </label>
            <input
              v-if="liveManualMode === 'specific'"
              v-model="liveManualDate"
              type="date"
              class="input spot-date-input"
            />
          </div>

          <button
            class="btn primary compact-btn"
            type="button"
            :disabled="liveManualLoading"
            @click="handleLiveManualSync"
          >
            {{ liveManualLoading ? '拉取中…' : '⚡ 立即全量拉取' }}
          </button>
        </div>

        <p v-if="liveManualTip" :class="['page-tip', liveManualTip.type]" role="status">{{ liveManualTip.text }}</p>
      </section>
    </div>
  </div>
</template>

<script setup>
import { onMounted, ref } from 'vue'
import {
  getSpotElectricitySyncConfig,
  manualSyncSpotElectricity,
  manualSyncSpotElectricityLive,
  saveSpotElectricitySyncConfig,
} from '../services/api'

const DEFAULT_FGW_API_URL = 'https://fgw.ln.gov.cn/indexview/api/getLine'
const DEFAULT_ELECIQ_API_URL = 'https://www.eleciq.com/api/energy/home-market?province=liaoning&scope=province'

const props = defineProps({
  projectKey: {
    type: String,
    default: 'daily_report_25_26',
  },
})

function formatBeijingOffsetDate(offsetDays = 0) {
  const now = new Date()
  const utcMs = now.getTime() + now.getTimezoneOffset() * 60000
  const bj = new Date(utcMs + 8 * 3600000 + offsetDays * 86400000)
  const y = bj.getFullYear()
  const m = String(bj.getMonth() + 1).padStart(2, '0')
  const d = String(bj.getDate()).padStart(2, '0')
  return `${y}-${m}-${d}`
}

const todayDateStr = formatBeijingOffsetDate(0)
const yesterdayDateStr = formatBeijingOffsetDate(-1)

const activeSourceTab = ref('fgw')
const loadingConfig = ref(false)
const savingFgwConfig = ref(false)
const savingLiveConfig = ref(false)
const fgwManualLoading = ref(false)
const liveManualLoading = ref(false)

const config = ref({
  enabled: true,
  cron_time: '07:40',
  retry_interval_minutes: 20,
  max_retries_per_day: 30,
  fgw_api_url: DEFAULT_FGW_API_URL,
  live_enabled: true,
  live_interval_minutes: 15,
  eleciq_api_url: DEFAULT_ELECIQ_API_URL,
  last_sync_date: '',
  last_run_time: '',
  last_run_status: 'IDLE',
  last_run_message: '',
  next_run_time: '',
  live_last_sync_date: '',
  live_last_run_time: '',
  live_last_run_status: 'IDLE',
  live_last_run_message: '',
})

const fgwConfigTip = ref(null)
const liveConfigTip = ref(null)
const fgwManualTip = ref(null)
const liveManualTip = ref(null)

const fgwManualMode = ref('yesterday')
const fgwManualDate = ref(yesterdayDateStr)
const showOverwriteConfirm = ref(false)
const overwriteConfirmMessage = ref('')
const overwriteTargetDate = ref('')

const liveManualMode = ref('all')
const liveManualDate = ref(todayDateStr)

async function loadSyncConfig() {
  loadingConfig.value = true
  try {
    const res = await getSpotElectricitySyncConfig(props.projectKey)
    if (res && res.ok && res.data) {
      config.value = {
        ...config.value,
        ...res.data,
        fgw_api_url: res.data.fgw_api_url || DEFAULT_FGW_API_URL,
        eleciq_api_url: res.data.eleciq_api_url || DEFAULT_ELECIQ_API_URL,
      }
    }
  } catch (err) {
    fgwConfigTip.value = { type: 'error', text: err.message || '加载配置失败' }
  } finally {
    loadingConfig.value = false
  }
}

function resetFgwDefaultUrl() {
  config.value.fgw_api_url = DEFAULT_FGW_API_URL
  fgwConfigTip.value = { type: 'success', text: '已恢复默认地址，请点击“保存设置”生效' }
}

function resetEleciqDefaultUrl() {
  config.value.eleciq_api_url = DEFAULT_ELECIQ_API_URL
  liveConfigTip.value = { type: 'success', text: '已恢复默认地址，请点击“保存设置”生效' }
}

async function handleSaveFgwConfig() {
  fgwConfigTip.value = null
  const url = String(config.value.fgw_api_url || '').trim()
  if (!/^https?:\/\//i.test(url)) {
    fgwConfigTip.value = { type: 'error', text: '接口地址须以 http:// 或 https:// 开头' }
    return
  }
  savingFgwConfig.value = true
  try {
    const res = await saveSpotElectricitySyncConfig(props.projectKey, {
      enabled: Boolean(config.value.enabled),
      cron_time: String(config.value.cron_time || '07:40').trim(),
      retry_interval_minutes: Number(config.value.retry_interval_minutes) || 20,
      max_retries_per_day: Number(config.value.max_retries_per_day) || 30,
      fgw_api_url: url,
    })
    if (res && res.ok && res.data) {
      config.value = { ...config.value, ...res.data }
    }
    fgwConfigTip.value = { type: 'success', text: res?.message || '已保存并生效' }
  } catch (err) {
    fgwConfigTip.value = { type: 'error', text: err.message || '保存失败' }
  } finally {
    savingFgwConfig.value = false
  }
}

async function handleSaveLiveConfig() {
  liveConfigTip.value = null
  const url = String(config.value.eleciq_api_url || '').trim()
  if (!/^https?:\/\//i.test(url)) {
    liveConfigTip.value = { type: 'error', text: '接口地址须以 http:// 或 https:// 开头' }
    return
  }
  savingLiveConfig.value = true
  try {
    const res = await saveSpotElectricitySyncConfig(props.projectKey, {
      live_enabled: Boolean(config.value.live_enabled),
      live_interval_minutes: Number(config.value.live_interval_minutes) || 15,
      eleciq_api_url: url,
    })
    if (res && res.ok && res.data) {
      config.value = { ...config.value, ...res.data }
    }
    liveConfigTip.value = { type: 'success', text: res?.message || '已保存并生效' }
  } catch (err) {
    liveConfigTip.value = { type: 'error', text: err.message || '保存失败' }
  } finally {
    savingLiveConfig.value = false
  }
}

async function handleFgwManualSync(forceOverwrite = false) {
  fgwManualTip.value = null
  const targetDate = fgwManualMode.value === 'yesterday'
    ? yesterdayDateStr
    : String(fgwManualDate.value || '').trim()
  if (!targetDate) {
    fgwManualTip.value = { type: 'error', text: '请选择目标日期' }
    return
  }

  fgwManualLoading.value = true
  try {
    const res = await manualSyncSpotElectricity(props.projectKey, {
      date: targetDate,
      overwrite: forceOverwrite,
    })
    if (res && res.status === 'ALREADY_EXISTS') {
      showOverwriteConfirm.value = true
      overwriteTargetDate.value = res.target_date || targetDate
      overwriteConfirmMessage.value = res.message || `【${targetDate}】已有权威数据，是否覆盖？`
      return
    }
    showOverwriteConfirm.value = false
    if (res && res.ok) {
      fgwManualTip.value = { type: 'success', text: res.message || `【${targetDate}】拉取成功` }
      await loadSyncConfig()
    } else {
      fgwManualTip.value = { type: 'warning', text: res?.message || '暂未发布该日数据' }
    }
  } catch (err) {
    fgwManualTip.value = { type: 'error', text: err.message || '拉取失败' }
  } finally {
    fgwManualLoading.value = false
  }
}

function cancelOverwrite() {
  showOverwriteConfirm.value = false
  fgwManualTip.value = { type: 'warning', text: `已取消覆盖【${overwriteTargetDate.value}】` }
}

async function handleLiveManualSync() {
  liveManualTip.value = null
  const targetDate = liveManualMode.value === 'all'
    ? ''
    : String(liveManualDate.value || '').trim()
  if (liveManualMode.value === 'specific' && !targetDate) {
    liveManualTip.value = { type: 'error', text: '请选择目标日期' }
    return
  }

  liveManualLoading.value = true
  try {
    const res = await manualSyncSpotElectricityLive(props.projectKey, targetDate)
    if (res && res.ok) {
      liveManualTip.value = { type: 'success', text: res.message || '刷新成功' }
      await loadSyncConfig()
    } else {
      liveManualTip.value = { type: 'warning', text: res?.message || '暂无可用数据' }
    }
  } catch (err) {
    liveManualTip.value = { type: 'error', text: err.message || '拉取失败' }
  } finally {
    liveManualLoading.value = false
  }
}

defineExpose({
  refresh: loadSyncConfig,
})

onMounted(() => {
  loadSyncConfig()
})
</script>

<style scoped>
.spot-sync-panel,
.spot-subpane {
  display: flex;
  flex-direction: column;
  gap: 16px;
}

.section-card {
  border-radius: 14px;
  padding: 20px 22px;
  background: #ffffff;
  border: 1px solid #e2e8f0;
  box-shadow: 0 1px 3px rgba(15, 23, 42, 0.04), 0 6px 18px rgba(15, 23, 42, 0.03);
}

.card-header-row {
  display: flex;
  justify-content: space-between;
  align-items: center;
  gap: 12px;
  flex-wrap: wrap;
  margin-bottom: 14px;
}

.card-header-with-tag {
  display: flex;
  align-items: center;
  gap: 10px;
  flex-wrap: wrap;
}

.card-header {
  margin: 0;
  font-size: 16px;
  font-weight: 700;
  color: #0f172a;
  line-height: 1.4;
}

.header-pill {
  font-size: 11.5px;
  font-weight: 600;
  padding: 2px 10px;
  border-radius: 999px;
  background: #eff6ff;
  border: 1px solid #dbeafe;
  color: #1d4ed8;
}

.section-actions {
  display: flex;
  align-items: center;
  flex-wrap: wrap;
  gap: 8px;
}

.btn {
  display: inline-flex;
  align-items: center;
  justify-content: center;
  gap: 6px;
  height: 36px;
  padding: 0 14px;
  border-radius: 9px;
  border: 1px solid #cbd5e1;
  background: #ffffff;
  color: #334155;
  font-size: 13px;
  font-weight: 600;
  cursor: pointer;
  white-space: nowrap;
  transition: all 0.16s ease;
}

.btn:disabled {
  opacity: 0.6;
  cursor: not-allowed;
}

.btn.compact-btn {
  height: 34px;
  padding: 0 12px;
  font-size: 12.5px;
  border-radius: 8px;
}

.btn.primary {
  background: linear-gradient(135deg, #2563eb 0%, #1d4ed8 100%);
  border-color: #1d4ed8;
  color: #ffffff;
  box-shadow: 0 2px 6px rgba(37, 99, 235, 0.22);
}

.btn.primary:hover:not(:disabled) {
  background: linear-gradient(135deg, #1d4ed8 0%, #1e40af 100%);
}

.btn.ghost:hover:not(:disabled) {
  background: #f8fafc;
  border-color: #94a3b8;
  color: #0f172a;
}

.btn.danger {
  background: #dc2626;
  border-color: #dc2626;
  color: #ffffff;
}

.input {
  width: 100%;
  height: 38px;
  padding: 0 12px;
  border: 1px solid #cbd5e1;
  border-radius: 9px;
  background: #ffffff;
  font-size: 13.5px;
  color: #0f172a;
  box-sizing: border-box;
  transition: border-color 0.15s ease, box-shadow 0.15s ease;
}

.input:focus {
  outline: none;
  border-color: #2563eb;
  box-shadow: 0 0 0 3px rgba(37, 99, 235, 0.12);
}

.spot-subtab-bar {
  display: grid;
  grid-template-columns: repeat(2, minmax(0, 1fr));
  gap: 8px;
  padding: 6px;
  background: #f1f5f9;
  border: 1px solid #e2e8f0;
  border-radius: 12px;
}

.spot-subtab-btn {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 10px;
  border: 1px solid transparent;
  background: transparent;
  color: #475569;
  border-radius: 9px;
  padding: 10px 14px;
  font-size: 13.5px;
  font-weight: 600;
  cursor: pointer;
  transition: all 0.16s ease;
}

.spot-subtab-btn:hover {
  color: #0f172a;
  background: rgba(255, 255, 255, 0.65);
}

.spot-subtab-btn.active {
  background: #ffffff;
  border-color: #bfdbfe;
  color: #1d4ed8;
  box-shadow: 0 1px 4px rgba(15, 23, 42, 0.08);
}

.subtab-tag {
  flex-shrink: 0;
  font-family: ui-monospace, SFMono-Regular, Menlo, Monaco, Consolas, monospace;
  font-size: 11px;
  padding: 2px 8px;
  border-radius: 999px;
  background: #e2e8f0;
  color: #475569;
}

.spot-subtab-btn.active .subtab-tag {
  background: #dbeafe;
  color: #1d4ed8;
}

.spot-status-bar {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 12px;
  flex-wrap: wrap;
  padding: 10px 14px;
  border-radius: 10px;
  background: #f8fafc;
  border: 1px solid #e2e8f0;
  margin-bottom: 12px;
}

.spot-status-pill {
  display: inline-flex;
  align-items: center;
  gap: 7px;
  padding: 4px 11px;
  border-radius: 999px;
  font-size: 12.5px;
  font-weight: 600;
}

.spot-status-pill.is-enabled {
  background: #ecfdf5;
  color: #047857;
  border: 1px solid #a7f3d0;
}

.spot-status-pill.is-retrying {
  background: #fff7ed;
  color: #c2410c;
  border: 1px solid #fed7aa;
}

.spot-status-pill.is-paused {
  background: #f1f5f9;
  color: #64748b;
  border: 1px solid #cbd5e1;
}

.spot-status-dot {
  width: 7px;
  height: 7px;
  border-radius: 50%;
  background: currentColor;
}

.spot-status-meta {
  display: flex;
  align-items: center;
  flex-wrap: wrap;
  gap: 16px;
  font-size: 12.5px;
  color: #64748b;
}

.spot-status-meta strong {
  color: #0f172a;
  font-weight: 600;
}

.spot-msg-banner {
  background: #f8fafc;
  border: 1px solid #e2e8f0;
  color: #475569;
  border-radius: 8px;
  padding: 8px 12px;
  font-size: 12.5px;
  margin-bottom: 14px;
}

.spot-form-grid {
  display: grid;
  grid-template-columns: repeat(2, minmax(0, 1fr));
  gap: 14px;
}

.field-full {
  grid-column: 1 / -1;
}

.field {
  display: flex;
  flex-direction: column;
  gap: 6px;
  min-width: 0;
}

.field-title {
  font-size: 12.5px;
  font-weight: 600;
  color: #475569;
}

.spot-switch-row {
  display: flex;
  align-items: center;
  gap: 8px;
  height: 38px;
  padding: 0 12px;
  border: 1px solid #cbd5e1;
  border-radius: 9px;
  background: #f8fafc;
  font-size: 13.5px;
  color: #0f172a;
  cursor: pointer;
}

.spot-switch-input {
  width: 16px;
  height: 16px;
  accent-color: #2563eb;
  cursor: pointer;
}

.spot-manual-bar {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 12px;
  flex-wrap: wrap;
  padding: 12px 14px;
  background: #f8fafc;
  border: 1px solid #e2e8f0;
  border-radius: 10px;
}

.spot-radio-group {
  display: flex;
  align-items: center;
  gap: 16px;
  flex-wrap: wrap;
}

.spot-radio-label {
  display: inline-flex;
  align-items: center;
  gap: 6px;
  font-size: 13.5px;
  color: #1e293b;
  cursor: pointer;
}

.spot-date-input {
  width: 165px;
  height: 34px;
}

.spot-overwrite-box {
  margin-top: 12px;
  background: #fffbeb;
  border: 1px solid #fde68a;
  border-radius: 9px;
  padding: 12px 14px;
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 12px;
  flex-wrap: wrap;
}

.overwrite-desc {
  font-size: 13px;
  color: #92400e;
  font-weight: 500;
}

.page-tip {
  margin: 12px 0 0;
  padding: 10px 14px;
  border-radius: 9px;
  font-size: 13px;
  font-weight: 500;
  line-height: 1.45;
}

.page-tip.success {
  background: #ecfdf5;
  color: #065f46;
  border: 1px solid #a7f3d0;
}

.page-tip.warning {
  background: #fffbeb;
  color: #92400e;
  border: 1px solid #fde68a;
}

.page-tip.error {
  background: #fef2f2;
  color: #991b1b;
  border: 1px solid #fecaca;
}

@media (max-width: 768px) {
  .section-card {
    padding: 16px;
  }

  .spot-subtab-bar,
  .spot-form-grid {
    grid-template-columns: 1fr;
  }

  .spot-manual-bar {
    flex-direction: column;
    align-items: stretch;
  }
}
</style>
