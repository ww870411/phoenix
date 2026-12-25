<template>
  <div class="dashboard-page" :class="{ 'is-scope-exclude': isExcludeScope }" :style="pageStyles">
    <!-- PDF 标准宽屏导出全屏遮罩 -->
    <div v-if="isExportingPdf" class="pdf-export-loading-mask">
      <div class="pdf-export-loading-card">
        <div class="pdf-export-spinner"></div>
        <div class="pdf-export-loading-title">正在生成标准看板 PDF</div>
        <div class="pdf-export-loading-desc">正在按桌面宽屏版式（1800px）渲染整页数据与图表，请稍候...</div>
      </div>
    </div>

    <div v-if="cacheLogVisible" class="log-modal">
      <div class="log-modal__mask" @click="cacheLogVisible = false"></div>
      <div class="log-modal__panel">
        <div class="log-modal__header">
          <h3>缓存发布日志</h3>
          <button class="log-modal__close" @click="cacheLogVisible = false">×</button>
        </div>
        <div class="log-modal__content">
          <div v-if="cacheWorkerGroups.length" class="log-worker-grid">
            <div
              v-for="group in cacheWorkerGroups"
              :key="group.key"
              class="worker-card"
              :class="`is-${group.status}`"
            >
              <div class="worker-card__header">
                <span class="worker-card__title">{{ group.label }}</span>
                <span class="worker-card__badge">{{ formatCacheWorkerStatus(group.status) }}</span>
              </div>
              <div class="worker-card__message">{{ group.message || '等待开始' }}</div>
              <div class="worker-card__meta">
                <span>分块：{{ group.sectionsText }}</span>
                <span v-if="group.updatedAt">{{ group.updatedAt }}</span>
              </div>
            </div>
          </div>
          <div v-if="cacheLogs.length === 0 && !cacheWorkerGroups.length" class="log-modal__empty">暂无日志</div>
          <div v-else class="log-list" ref="logContentRef">
            <div class="log-list__title">最近日志</div>
            <div v-for="(log, index) in cacheLogs" :key="`${index}-${log.time || ''}`" class="log-item">
              <span class="log-item__time">{{ log.time }}</span>
              <span class="log-item__text">{{ log.text }}</span>
            </div>
          </div>
        </div>
        <div class="log-modal__footer">
          <button class="cache-btn" @click="pollCacheJobStatus">刷新</button>
          <button class="cache-btn cache-btn--primary" @click="cacheLogVisible = false">关闭</button>
        </div>
      </div>
    </div>

    <div v-if="temperatureImportDialogVisible" class="temp-import-modal">
      <div class="temp-import-modal__mask" @click="closeTemperatureImportDialog"></div>
      <div class="temp-import-modal__panel">
        <div class="temp-import-modal__header">
          <div class="temp-import-modal__title-wrap">
            <span class="temp-import-modal__icon">🌤️</span>
            <h3>气温数据导入与核验</h3>
            <span v-if="temperatureImportStatus.fetchedAt" class="temp-import-modal__time-tag">
              获取于 {{ temperatureImportStatus.fetchedAt.replace('T', ' ').slice(0, 19) }}
            </span>
          </div>
          <button class="temp-import-modal__close" @click="closeTemperatureImportDialog" title="关闭 (Esc)">×</button>
        </div>

        <!-- A. 入库成功完成态 -->
        <div v-if="isImportCommitted" class="temp-import-success-panel">
          <div class="success-icon-badge">🎉</div>
          <h3 class="success-title">气温数据已成功覆盖入库！</h3>
          <p class="success-desc">{{ temperatureImportStatus.writeMessage }}</p>
          <div class="success-hint">看板与标煤动态分解计划已同步刷新，窗口即将自动关闭...</div>
          <button
            type="button"
            class="temp-import-btn temp-import-btn--primary"
            @click="closeTemperatureImportDialog"
          >
            立即完成并关闭
          </button>
        </div>

        <!-- B. 预览核验主体 (未入库前) -->
        <div v-else class="temp-import-modal__content">
          <!-- 1. 顶部指标概览卡片 (KPI Grid) -->
          <div class="temp-summary-grid">
            <div class="temp-summary-card">
              <div class="temp-summary-card__label">涉及日期跨度</div>
              <div class="temp-summary-card__value temp-summary-card__value--date">
                {{ temperatureDateSpan || '—' }}
              </div>
            </div>
            <div class="temp-summary-card">
              <div class="temp-summary-card__label">接口总时段数</div>
              <div class="temp-summary-card__value">
                {{ temperatureImportStatus.totalHours || (temperatureImportStatus.dates.length * 24) }} <span class="temp-summary-card__unit">小时</span>
              </div>
            </div>
            <div class="temp-summary-card">
              <div class="temp-summary-card__label">库内重合时段</div>
              <div class="temp-summary-card__value">
                {{ temperatureImportStatus.overlapHours }} <span class="temp-summary-card__unit">小时</span>
              </div>
            </div>
            <div
              class="temp-summary-card"
              :class="temperatureDiffCount > 0 ? 'temp-summary-card--warn' : 'temp-summary-card--success'"
            >
              <div class="temp-summary-card__label">气温比对状态</div>
              <div class="temp-summary-card__value">
                <template v-if="temperatureDiffCount > 0">
                  <span class="status-num-warn">差异 {{ temperatureDiffCount }}</span> <span class="temp-summary-card__unit">小时</span>
                </template>
                <template v-else>
                  <span class="status-text-success">完全一致</span>
                </template>
              </div>
            </div>
          </div>

          <!-- 重合区间提示条 -->
          <div v-if="temperatureImportStatus.overlapRange" class="temp-import-info-bar">
            <span>⏱️ <strong>重合覆盖区间：</strong>{{ temperatureImportStatus.overlapRange }}</span>
            <span class="temp-import-info-bar__hint">（确认入库将更新重合时间段历史气温，并同步补全新增时段数据）</span>
          </div>

          <!-- 2. 明细核验区域（带过滤切换与紧凑滚动表格） -->
          <div v-if="temperatureImportStatus.overlapRecords.length" class="temp-import-details-box">
            <div class="temp-import-details-header">
              <div class="temp-import-details-title">
                <span>时段逐小时明细</span>
                <span class="temp-import-details-count">（共 {{ temperatureImportStatus.overlapRecords.length }} 条）</span>
              </div>
              <div class="temp-import-filter-tabs">
                <button
                  type="button"
                  class="temp-filter-btn"
                  :class="{ 'temp-filter-btn--active': tempDiffFilter === 'diff' }"
                  @click="tempDiffFilter = 'diff'"
                >
                  <span class="filter-dot filter-dot--warn"></span>
                  仅看差异 ({{ temperatureDiffCount }})
                </button>
                <button
                  type="button"
                  class="temp-filter-btn"
                  :class="{ 'temp-filter-btn--active': tempDiffFilter === 'all' }"
                  @click="tempDiffFilter = 'all'"
                >
                  <span class="filter-dot filter-dot--all"></span>
                  全部记录 ({{ temperatureImportStatus.overlapRecords.length }})
                </button>
              </div>
            </div>

            <!-- 空态：若在“仅看差异”模式下且 0 差异 -->
            <div v-if="tempDiffFilter === 'diff' && temperatureDiffCount === 0" class="temp-import-matched-state">
              <div class="matched-badge">🎉 全部数据完全一致</div>
              <p class="matched-desc">重合时段的 {{ temperatureImportStatus.overlapRecords.length }} 条逐小时气温与数据库现有记录完全一致，未发现任何数值差异。</p>
              <button type="button" class="matched-action-btn" @click="tempDiffFilter = 'all'">
                查看全部 {{ temperatureImportStatus.overlapRecords.length }} 条时段明细 →
              </button>
            </div>

            <!-- 紧凑表格区域（限高内部滚动，固定表头） -->
            <div v-else class="temp-import-table-wrap">
              <table class="temp-import-table">
                <thead>
                  <tr>
                    <th style="width: 160px;">时段时间</th>
                    <th style="width: 120px;">接口最新气温</th>
                    <th style="width: 120px;">数据库现有气温</th>
                    <th style="width: 110px;">差值 (接口 - 库)</th>
                    <th style="width: 100px;">状态</th>
                  </tr>
                </thead>
                <tbody>
                  <tr
                    v-for="item in filteredOverlapRecords"
                    :key="item.time"
                    :class="{ 'temp-row--diff': item.different }"
                  >
                    <td class="col-time">{{ item.time }}</td>
                    <td class="col-val">{{ item.apiValue !== null && item.apiValue !== undefined ? item.apiValue + ' ℃' : '—' }}</td>
                    <td class="col-val">{{ item.inDb ? (item.dbValue !== null && item.dbValue !== undefined ? item.dbValue + ' ℃' : '—') : '未录入' }}</td>
                    <td class="col-delta">
                      <template v-if="item.different && item.apiValue !== null && item.dbValue !== null">
                        <span :class="item.apiValue - item.dbValue > 0 ? 'delta--high' : 'delta--low'">
                          {{ item.apiValue - item.dbValue > 0 ? '+' : '' }}{{ (item.apiValue - item.dbValue).toFixed(1) }} ℃
                        </span>
                      </template>
                      <template v-else-if="!item.inDb">—</template>
                      <template v-else><span class="delta--zero">0.0 ℃</span></template>
                    </td>
                    <td class="col-status">
                      <span v-if="item.different" class="status-tag status-tag--diff">存在差异</span>
                      <span v-else-if="!item.inDb" class="status-tag status-tag--new">新时段</span>
                      <span v-else class="status-tag status-tag--same">一致</span>
                    </td>
                  </tr>
                </tbody>
              </table>
            </div>
          </div>

          <!-- 3. 入库反馈提示 (若发生错误时) -->
          <div v-if="temperatureImportStatus.writeMessage && !isImportCommitted" class="temp-import-write-banner temp-import-write-banner--error">
            <span class="write-icon">⚠️</span>
            <span>{{ temperatureImportStatus.writeMessage }}</span>
          </div>
        </div>

        <!-- 4. 底部操作栏 (仅在未完成时展示) -->
        <div v-if="!isImportCommitted" class="temp-import-modal__actions">
          <div class="temp-import-actions__hint">
            💡 点击“确认覆盖入库”将数据正式持久化至数据库；关闭预览则不产生任何修改。
          </div>
          <div class="temp-import-actions__buttons">
            <button
              class="temp-import-btn temp-import-btn--secondary"
              :disabled="temperatureImportCommitBusy"
              @click="closeTemperatureImportDialog"
            >
              稍后处理
            </button>
            <button
              class="temp-import-btn temp-import-btn--primary"
              :disabled="temperatureImportCommitBusy"
              @click="handleConfirmTemperatureImport"
            >
              {{ temperatureImportCommitBusy ? '正在入库…' : '确认覆盖入库' }}
            </button>
          </div>
        </div>
      </div>
    </div>

    <header class="dashboard-header">
      <div class="dashboard-header__info">
        <div class="dashboard-header__titles">
          <div class="dashboard-header__title">大连洁净能源集团生产日报</div>
          <div class="dashboard-header__subtitle">Daily Production Report &amp; Dashboard</div>
          <div
            class="dashboard-scope-group"
            role="radiogroup"
            :aria-label="`北部三家单位统计口径（全局：${globalUnitScopeLabel}）`"
            :title="`全局默认模式：${globalUnitScopeLabel}${hasGlobalCutoffDate ? '（截断日 T=' + globalUnitCutoffDate + '）' : ''}。含北部三家对应正常/停报模式（始终展示三家图形），不含北部三家对应可比模式。`"
          >
            <span class="dashboard-scope-group__label">统计口径</span>
            <div class="dashboard-scope-group__options">
              <label
                v-for="opt in northThreeScopeOptions"
                :key="opt.value"
                class="dashboard-scope-chip"
                :class="{ 'is-selected': northThreeScope === opt.value }"
                :title="opt.desc"
              >
                <input
                  type="radio"
                  name="dashboardNorthThreeScope"
                  :value="opt.value"
                  :checked="northThreeScope === opt.value"
                  @change="handleNorthThreeScopeChange(opt.value)"
                />
                <span>{{ opt.label }}</span>
              </label>
            </div>
            <span class="dashboard-scope-group__meta">
              全局：{{ globalUnitScopeLabel }}
              <template v-if="hasGlobalCutoffDate && globalUnitScopeMode && globalUnitScopeMode !== 'normal'">
                · T={{ globalUnitCutoffDate }}
              </template>
            </span>
          </div>
        </div>
      </div>
      <div class="dashboard-header__actions">
        <label class="dashboard-header__date-group" title="业务日期">
          <span>业务日期：</span>
          <input type="date" v-model="bizDateInput" />
          <span class="dashboard-header__date-hint" v-if="effectiveBizDate">当前：{{ effectiveBizDate }}</span>
          <span class="dashboard-header__date-hint" v-else>当前：regular</span>
        </label>
        <button class="pdf-download-btn" :disabled="isLoading || spotElecLoading || dispatchLoading || isCoalPlanLoading || isStaticCoalPlanLoading || !dashboardData.meta.pushDate || isExportingPdf" @click="downloadPDF">下载PDF</button>
        <div v-if="canManageCache" class="dashboard-cache-controls">
          <div class="dashboard-cache-buttons">
            <DashboardCacheManager :project-key="projectKey" @started="handleCacheManagerStarted" @changed="handleManagedCacheChanged" />
            <button
              v-if="cacheJob.status === 'running'"
              class="cache-btn cache-btn--warning"
              type="button"
              @click="handleCancelCacheJob"
              :disabled="cacheActionBusy"
            >
              停止发布
            </button>
            <button
              class="cache-btn cache-btn--danger"
              type="button"
              @click="handleDisableDashboardCache"
              :disabled="cacheActionBusy"
            >
              禁用缓存
            </button>
            <button
              class="cache-btn"
              type="button"
              @click="handleImportTemperatureData"
              :disabled="temperatureImportBusy"
            >
              {{ temperatureImportBusy ? '获取中…' : '导入气温' }}
            </button>
            <button
              class="cache-btn"
              type="button"
              @click="cacheLogVisible = true"
            >
              📜 日志
            </button>
          </div>
          <div class="dashboard-cache-progress" v-if="cacheJob.status !== 'idle'">
            <template v-if="cacheJob.status === 'running'">
              缓存写入 {{ cacheJob.processed }}/{{ cacheJob.total }} ·
              {{ cacheJob.currentLabel || '...' }}
            </template>
            <template v-else-if="cacheJob.status === 'completed'">
              缓存发布完成（{{ cacheJob.total }} 天）
            </template>
            <template v-else-if="cacheJob.status === 'failed'">
              缓存发布失败：{{ cacheJob.error || '未知错误' }}
            </template>
            <template v-else-if="cacheJob.status === 'aborted'">
              缓存发布已停止
            </template>
          </div>
          <div class="dashboard-cache-status">
            <span>{{ cacheStatusLabel }}</span>
            <span v-if="cacheStatus.updatedAt">最近：{{ cacheStatus.updatedAt }}</span>
          </div>
          <transition name="fade">
            <div class="dashboard-cache-toast" v-if="cacheActionMessage">
              <span>{{ cacheActionMessage }}</span>
              <button type="button" class="dashboard-cache-toast__close" @click="cacheActionMessage = ''">×</button>
            </div>
          </transition>
        </div>
      </div>
    </header>

    <div v-if="isLoading" role="status" aria-live="polite" class="dashboard-loading-hint">正在加载{{ effectiveBizDate ? ` ${effectiveBizDate} ` : '' }}看板数据，请稍候…</div>

    <!-- 保留加载中的卡片轮廓，不用旧日期数据或零值充当当前结果。 -->
    <section v-if="isLoading && !dashboardData.meta.pushDate" class="dashboard-skeleton" aria-hidden="true">
      <div class="dashboard-summary">
        <div v-for="label in ['当日平均气温', '当日集团可比煤价边际利润', '当日集团标煤消耗', '当日投诉量']" :key="label" class="skeleton-summary-card">
          <div class="skeleton-card-title">{{ label }}</div>
          <div class="skeleton-bar skeleton-bar--value"></div>
          <div class="skeleton-bar skeleton-bar--detail"></div>
        </div>
      </div>
      <div class="skeleton-panel-grid">
        <div v-for="label in ['日均气温', '边际利润', '集团汇总收入明细', '电力现货市场', '生产调度信息', '标煤耗量']" :key="label" class="skeleton-panel">
          <div class="skeleton-card-title">{{ label }}</div>
          <div class="skeleton-bar skeleton-bar--chart"></div>
        </div>
      </div>
    </section>

    <div v-if="dashboardError" role="alert" class="dashboard-request-error">
      {{ dashboardError }}
      <button type="button" @click="loadDashboardData(selectedShowDate, { allowCache: false })">重试</button>
    </div>
    <div v-if="coalPlanError" role="alert" class="dashboard-request-error">
      标煤计划加载失败：{{ coalPlanError }}
      <button type="button" @click="loadCoalPlanComparison(effectiveBizDate)">重试</button>
    </div>
    <div v-if="!dashboardError && !coalPlanError && !isLoading && !dashboardData.meta.pushDate">请选择业务日期。</div>
    <template v-if="dashboardData.meta.pushDate">
    <section class="dashboard-summary">
      <div class="summary-card summary-card--primary">
        <div class="summary-card__icon summary-card__icon--sunrise" aria-hidden="true"></div>
        <div class="summary-card__meta">
          <div class="summary-card__label">当日平均气温（及同比增量）</div>
          <div class="summary-card__value">
            <template v-if="Number.isFinite(averageTempToday.main)">
              {{ averageTempToday.main.toFixed(1) }}℃
              <span v-if="Number.isFinite(averageTempToday.diff)" class="summary-card__delta">
                ({{ averageTempToday.diff >= 0 ? '+' : '' }}{{ averageTempToday.diff.toFixed(1) }})
              </span>
            </template>
            <template v-else>—</template>
          </div>
        </div>
      </div>
      <div class="summary-card summary-card--success">
        <div class="summary-card__icon summary-card__icon--profit" aria-hidden="true"></div>
        <div class="summary-card__meta">
          <div class="summary-card__label">当日集团可比煤价边际利润</div>
          <div class="summary-card__value">
            <template v-if="primaryMarginHeadline.value !== null">
              {{ formatHeadlineNumber(primaryMarginHeadline.value, primaryMarginHeadline.digits) }} 万元
              <span
                v-if="primaryMarginHeadline.diff !== null"
                class="summary-card__delta"
              >
                （{{ formatHeadlineDelta(
                  primaryMarginHeadline.diff,
                  primaryMarginHeadline.deltaDigits,
                ) }}）
              </span>
            </template>
            <template v-else>—</template>
          </div>
        </div>
      </div>
      <div class="summary-card summary-card--warning">
        <div class="summary-card__icon summary-card__icon--coal" aria-hidden="true"></div>
        <div class="summary-card__meta">
          <div class="summary-card__label">当日集团标煤消耗</div>
          <div class="summary-card__value">
            <template v-if="primaryCoalHeadline.value !== null">
              {{ formatHeadlineNumber(
                primaryCoalHeadline.value,
                primaryCoalHeadline.digits,
                { useThousands: true },
              ) }} 吨标煤
              <span
                v-if="primaryCoalHeadline.diff !== null"
                class="summary-card__delta"
              >
                （{{ formatHeadlineDelta(
                  primaryCoalHeadline.diff,
                  primaryCoalHeadline.deltaDigits,
                  { useThousands: true },
                ) }}）
              </span>
            </template>
            <template v-else>—</template>
          </div>
        </div>
      </div>
      <div class="summary-card summary-card--danger">
        <div class="summary-card__icon summary-card__icon--complaint" aria-hidden="true"></div>
        <div class="summary-card__meta">
          <div class="summary-card__label">当日集团投诉量/净投诉量</div>
          <div class="summary-card__value summary-card__value--paired">
            <template v-if="primaryComplaintHeadline.value !== null || primaryNetComplaintHeadline.value !== null">
              <span class="summary-card__pair-item">
                <template v-if="primaryComplaintHeadline.value !== null">
                  {{ primaryComplaintHeadline.value }} 件
                  <span
                    v-if="primaryComplaintHeadline.diff !== null"
                    class="summary-card__delta"
                  >
                    （{{ formatHeadlineDelta(primaryComplaintHeadline.diff, 0) }}）
                  </span>
                </template>
                <template v-else>—</template>
              </span>
              <span class="summary-card__value-separator">/</span>
              <span class="summary-card__pair-item">
                <template v-if="primaryNetComplaintHeadline.value !== null">
                  {{ primaryNetComplaintHeadline.value }} 件
                  <span
                    v-if="primaryNetComplaintHeadline.diff !== null"
                    class="summary-card__delta"
                  >
                    （{{ formatHeadlineDelta(primaryNetComplaintHeadline.diff, 0) }}）
                  </span>
                </template>
                <template v-else>—</template>
              </span>
            </template>
            <template v-else>—</template>
          </div>
        </div>
      </div>
      <div class="summary-card summary-card--outline summary-card--compact">
        <div class="summary-card__meta summary-card__meta--centered">
          <div class="summary-card__label">供暖期平均气温</div>
          <div class="summary-card__value">
            <template v-if="cumulativeSeasonAverageHeadline.value !== null">
              {{ formatHeadlineNumber(
                cumulativeSeasonAverageHeadline.value,
                cumulativeSeasonAverageHeadline.digits,
                { useThousands: cumulativeSeasonAverageHeadline.useThousands },
              ) }}{{ cumulativeSeasonAverageHeadline.unit }}
              <span class="summary-card__delta">
                （{{ formatHeadlineDelta(
                  cumulativeSeasonAverageHeadline.diff,
                  cumulativeSeasonAverageHeadline.deltaDigits,
                  { useThousands: cumulativeSeasonAverageHeadline.useThousands },
                ) }}）
              </span>
            </template>
            <template v-else>—</template>
          </div>
        </div>
      </div>
      <div class="summary-card summary-card--outline summary-card--compact">
        <div class="summary-card__meta summary-card__meta--centered">
          <div class="summary-card__label">供暖期可比煤价边际利润</div>
          <div class="summary-card__value">
            <template v-if="cumulativeMarginHeadline.value !== null">
              {{ formatHeadlineNumber(
                cumulativeMarginHeadline.value,
                cumulativeMarginHeadline.digits,
                { useThousands: cumulativeMarginHeadline.useThousands },
              ) }} {{ cumulativeMarginHeadline.unit }}
              <span class="summary-card__delta">
                （{{ formatHeadlineDelta(
                  cumulativeMarginHeadline.diff,
                  cumulativeMarginHeadline.deltaDigits,
                  { useThousands: cumulativeMarginHeadline.useThousands },
                ) }}）
              </span>
            </template>
            <template v-else>—</template>
          </div>
        </div>
      </div>
      <div class="summary-card summary-card--outline summary-card--compact">
        <div class="summary-card__meta summary-card__meta--centered">
          <div class="summary-card__label">供暖期标煤耗量</div>
          <div class="summary-card__value">
            <template v-if="cumulativeCoalHeadline.value !== null">
              {{ formatHeadlineNumber(
                cumulativeCoalHeadline.value,
                cumulativeCoalHeadline.digits,
                { useThousands: cumulativeCoalHeadline.useThousands },
              ) }} {{ cumulativeCoalHeadline.unit }}
              <span class="summary-card__delta">
                （{{ formatHeadlineDelta(
                  cumulativeCoalHeadline.diff,
                  cumulativeCoalHeadline.deltaDigits,
                  { useThousands: cumulativeCoalHeadline.useThousands },
                ) }}）
              </span>
            </template>
            <template v-else>—</template>
          </div>
        </div>
      </div>
      <div class="summary-card summary-card--outline summary-card--compact">
        <div class="summary-card__meta summary-card__meta--centered">
          <div class="summary-card__label">供暖期投诉量/净投诉量</div>
          <div class="summary-card__value summary-card__value--paired">
            <template v-if="cumulativeComplaintHeadline.value !== null || cumulativeNetComplaintHeadline.value !== null">
              <span class="summary-card__pair-item">
                <template v-if="cumulativeComplaintHeadline.value !== null">
                  {{ formatHeadlineNumber(
                    cumulativeComplaintHeadline.value,
                    cumulativeComplaintHeadline.digits,
                    { useThousands: cumulativeComplaintHeadline.useThousands },
                  ) }} {{ cumulativeComplaintHeadline.unit }}
                  <span class="summary-card__delta">
                    （{{ formatHeadlineDelta(
                      cumulativeComplaintHeadline.diff,
                      cumulativeComplaintHeadline.deltaDigits,
                      { useThousands: cumulativeComplaintHeadline.useThousands },
                    ) }}）
                  </span>
                </template>
                <template v-else>—</template>
              </span>
              <span class="summary-card__value-separator">/</span>
              <span class="summary-card__pair-item">
                <template v-if="cumulativeNetComplaintHeadline.value !== null">
                  {{ formatHeadlineNumber(
                    cumulativeNetComplaintHeadline.value,
                    cumulativeNetComplaintHeadline.digits,
                    { useThousands: cumulativeNetComplaintHeadline.useThousands },
                  ) }} {{ cumulativeNetComplaintHeadline.unit }}
                  <span class="summary-card__delta">
                    （{{ formatHeadlineDelta(
                      cumulativeNetComplaintHeadline.diff,
                      cumulativeNetComplaintHeadline.deltaDigits,
                      { useThousands: cumulativeNetComplaintHeadline.useThousands },
                    ) }}）
                  </span>
                </template>
                <template v-else>—</template>
              </span>
            </template>
            <template v-else>—</template>
          </div>
        </div>
      </div>
      <div class="summary-card summary-card--outline summary-card--compact summary-card--span-full summary-card--expandable">
        <div class="summary-card__meta summary-card__meta--full-width">
          <div class="summary-card__expandable-header">
            <div class="summary-card__expandable-info">
              <div class="summary-card__label summary-card__label--center summary-card__label--strong">
                供暖期焦点指标详表(点击右侧按钮展开)
              </div>
            </div>
            <button
              type="button"
              class="summary-card__toggle"
              @click="toggleCumulativeTable"
            >
              {{ cumulativeTableExpanded ? '收起' : '展开' }}
              <span class="summary-card__toggle-icon" :class="{ 'is-open': cumulativeTableExpanded }"></span>
            </button>
          </div>
          <transition name="fold">
            <div v-show="cumulativeTableExpanded" class="summary-card__foldable">
              <div class="summary-fold-table-wrapper">
                <table class="summary-fold-table">
                  <colgroup>
                    <col class="summary-fold-table__col-metric" />
                    <col class="summary-fold-table__col-phase" />
                    <col class="summary-fold-table__col-value" />
                    <col class="summary-fold-table__col-value" />
                    <col class="summary-fold-table__col-value" />
                  </colgroup>
                  <thead>
                    <tr>
                      <th>指标</th>
                      <th>供暖期</th>
                      <th>本日</th>
                      <th>本月累计</th>
                      <th>供暖期累计</th>
                    </tr>
                  </thead>
                  <tbody>
                    <template v-for="item in summaryFoldTable" :key="item.label">
                      <tr>
                        <td :rowspan="item.rows.length">
                          <div class="summary-fold-table__metric">
                            <span>{{ item.label }}</span>
                            <span v-if="item.unit" class="summary-fold-table__unit">（{{ item.unit }}）</span>
                          </div>
                        </td>
                        <td>{{ item.rows[0].phase }}</td>
                        <td class="summary-fold-table__value">{{ item.rows[0].daily }}</td>
                        <td class="summary-fold-table__value">{{ item.rows[0].monthly }}</td>
                        <td class="summary-fold-table__value">{{ item.rows[0].seasonal }}</td>
                      </tr>
                      <tr v-if="item.rows.length > 1">
                        <td>{{ item.rows[1].phase }}</td>
                        <td class="summary-fold-table__value">{{ item.rows[1].daily }}</td>
                        <td class="summary-fold-table__value">{{ item.rows[1].monthly }}</td>
                        <td class="summary-fold-table__value">{{ item.rows[1].seasonal }}</td>
                      </tr>
                    </template>
                  </tbody>
                </table>
              </div>
            </div>
          </transition>
        </div>
      </div>
    </section>


    <main class="dashboard-grid">
      <section class="dashboard-grid__item dashboard-grid__item--temp">
        <Card title="气温变化情况（向后预测3日，含同期）" subtitle="平均气温" extra="单位：℃">
          <EChart :option="tempOpt" height="280px" />
          <div class="dashboard-table-wrapper">
            <Table :columns="temperatureColumns" :data="temperatureTableData" />
          </div>
        </Card>
      </section>

      <section class="dashboard-grid__item dashboard-grid__item--margin">
        <Card title="边际利润简报" extra="单位：万元">
          <EChart :option="marginOpt" height="300px" />
          <div class="dashboard-table-wrapper dashboard-table-wrapper--compact">
            <Table :columns="marginColumns" :data="marginTableData" font-size="11px" />
          </div>
        </Card>
      </section>

      <section class="dashboard-grid__item dashboard-grid__item--income">
        <Card title="收入分类对比（集团）" extra="单位：万元">
          <EChart :option="incomeOpt" :height="incomeChartHeight" />
          <div class="dashboard-table-wrapper dashboard-table-wrapper--compact">
            <Table :columns="incomeColumns" :data="incomeTableData" />
          </div>
        </Card>
      </section>
      
      <section class="dashboard-grid__item dashboard-grid__item--complaint">
        <Card
          title="投诉量分项"
          :extra="`单位：${complaintUnit || '件'}`"
        >
          <div class="complaint-charts">
            <div
              v-for="chart in complaintChartConfigs"
              :key="chart.key"
              class="complaint-charts__item"
            >
              <div class="complaint-charts__title">{{ chart.title }}</div>
              <div class="complaint-charts__chart">
                <EChart :option="chart.option" height="260px" />
              </div>
            </div>
          </div>
          <div class="dashboard-table-wrapper dashboard-table-wrapper--small">
            <Table :columns="complaintColumns" :data="complaintTableData" font-size="9px" />
          </div>
        </Card>
      </section>

      <!-- 各单位热网耗水量对比情况（置于供暖单耗对比上方） -->
      <section class="dashboard-grid__item dashboard-grid__item--water">
        <NetworkWaterDumbbellCard
          ref="networkWaterCardRef"
          :project-key="projectKey"
          :biz-date="pushDateValue || dashboardData.meta.pushDate"
          :north-three-scope="northThreeScope"
          :cache-epoch="scopeCacheEpoch"
        />
      </section>

      <!-- 主城区供热联合评价双图（置于热网耗水量下方、供暖单耗对比上方，占整行） -->
      <section class="dashboard-grid__item dashboard-grid__item--joint-eval">
        <JointEvaluationDashboardCard
          ref="jointEvalCardRef"
          :project-key="projectKey"
          :biz-date="pushDateValue || dashboardData.meta.pushDate"
        />
      </section>

      <!-- 业务日电力现货大盘（左栏，两种模式下均置于主城区供热联合评价下方） -->
      <section class="dashboard-grid__item dashboard-grid__item--spot-elec">
        <Card
          title="辽宁省统一结算点实时电价"
          extra="单位：元/MWh"
        >
          <template #default>
            <div class="spot-card-container">
              <!-- 快捷跳转 -->
              <div class="card-action-bar card-action-bar--end">
                <button type="button" class="card-action-link" @click="navToSpotElectricity">
                  查看现货大盘 →
                </button>
              </div>

              <!-- 4 宫格 KPI 统计条 -->
              <div class="spot-kpi-bar">
                <div class="spot-kpi-item">
                  <div class="spot-kpi-item__label">实时均价</div>
                  <div class="spot-kpi-item__value text-orange">
                    {{ formatSpotNum(spotElecSummary?.avg_real_time_price) }}
                    <span class="spot-kpi-item__unit">元/MWh</span>
                  </div>
                </div>
                <div class="spot-kpi-item">
                  <div class="spot-kpi-item__label">最高实时价</div>
                  <div class="spot-kpi-item__value text-red">
                    {{ formatSpotNum(spotElecSummary?.max_real_time_price) }}
                    <span class="spot-kpi-item__unit">元/MWh</span>
                  </div>
                </div>
                <div class="spot-kpi-item">
                  <div class="spot-kpi-item__label">最低实时价</div>
                  <div
                    class="spot-kpi-item__value"
                    :class="(spotElecSummary?.min_real_time_price || 0) < 0 ? 'text-green' : 'text-blue'"
                  >
                    {{ formatSpotNum(spotElecSummary?.min_real_time_price) }}
                    <span class="spot-kpi-item__unit">元/MWh</span>
                  </div>
                </div>
                <div class="spot-kpi-item">
                  <div class="spot-kpi-item__label">负电价点数</div>
                  <div
                    class="spot-kpi-item__value spot-kpi-item__value--ratio"
                    :class="(spotElecSummary?.negative_price_points || 0) > 0 ? 'text-purple' : 'text-gray'"
                  >
                    <template v-if="spotElecSummary">
                      <span>{{ spotElecSummary?.negative_price_points ?? 0 }}/96点</span>
                      <span class="spot-kpi-item__pct">({{ formatNegativePercent(spotElecSummary?.negative_price_points) }}%)</span>
                    </template>
                    <template v-else>
                      <span>—</span>
                    </template>
                  </div>
                </div>
              </div>

              <!-- 曲线图 -->
              <div class="spot-chart-box">
                <div v-if="spotElecLoading" class="card-loading-mask">
                  <span class="card-loading-spinner"></span> 加载现货电价数据...
                </div>
                <div v-else-if="spotElecError" role="alert" class="card-empty-box">
                  现货电价加载失败：{{ spotElecError }}
                  <button type="button" @click="fetchSpotElectricityData(effectiveBizDate)">重试</button>
                </div>
                <div v-else-if="!hasSpotPoints" class="card-empty-box">
                  当日暂无电力现货交易曲线数据
                </div>
                <EChart v-else :option="spotElecChartOpt" height="340px" />
              </div>
            </div>
          </template>
        </Card>
      </section>

      <!-- 业务日生产调度信息（右栏，两种模式下均置于主城区供热联合评价下方） -->
      <section class="dashboard-grid__item dashboard-grid__item--dispatch">
        <Card title="生产调度信息">
          <template #default>
            <div class="dispatch-card-container">
              <!-- 快捷跳转 -->
              <div class="card-action-bar card-action-bar--end">
                <button type="button" class="card-action-link" @click="navToDispatchInfo">
                  查看调度大盘 →
                </button>
              </div>

              <!-- 加载中 -->
              <div v-if="dispatchLoading" class="card-loading-mask">
                <span class="card-loading-spinner"></span> 加载调度工况数据...
              </div>

              <!-- 当日无信息时直接显示空态，不展示任何工况与事件 -->
              <div v-else-if="dispatchError" role="alert" class="card-empty-box">
                调度信息加载失败：{{ dispatchError }}
                <button type="button" @click="fetchDispatchInfoData(effectiveBizDate)">重试</button>
              </div>
              <div v-else-if="!dispatchReport" class="card-empty-box">
                该业务日暂无调度信息
              </div>

              <!-- 当日有调度信息时才展示 -->
              <template v-else>
                <!-- 首站供水工况概览胶囊 -->
                <div class="dispatch-stations-summary" v-if="keyFirstStations.length">
                  <div
                    v-for="(st, idx) in keyFirstStations"
                    :key="idx"
                    class="dispatch-station-card"
                  >
                    <div class="dispatch-station-card__header">
                      <span class="dispatch-station-card__tag">{{ st.plant }}</span>
                      <span class="dispatch-station-card__name">{{ st.station_name }}</span>
                    </div>
                    <div class="dispatch-station-card__metrics">
                      <div class="station-metric-item">
                        <span class="metric-label">供/回水温</span>
                        <span class="metric-val">{{ formatTemp(st.supply_temp_c) }} / {{ formatTemp(st.return_temp_c) }} ℃</span>
                      </div>
                      <div class="station-metric-item">
                        <span class="metric-label">温差</span>
                        <span class="metric-val text-amber">{{ formatTemp(st.temp_diff_c) }} ℃</span>
                      </div>
                      <div class="station-metric-item">
                        <span class="metric-label">循环流量</span>
                        <span class="metric-val text-cyan">{{ formatFlow(st.flow_rate_th) }} t/h</span>
                      </div>
                    </div>
                  </div>
                </div>

                <!-- 生产调度操作事件（严格剔除抢修工作票） -->
                <div class="dispatch-events-section">
                  <div class="dispatch-events-header">
                    <span class="dispatch-events-title">⚡ 生产运行调度事件</span>
                    <span class="dispatch-events-count" v-if="pureDispatchEvents.length">
                      共 {{ pureDispatchEvents.length }} 条记录
                    </span>
                  </div>
                  <div v-if="!pureDispatchEvents.length" class="dispatch-events-empty">
                    各热源厂、高温水网及蒸汽管网运行正常
                  </div>
                  <div v-else class="dispatch-events-timeline">
                    <div
                      v-for="(ev, evIdx) in pureDispatchEvents"
                      :key="evIdx"
                      class="dispatch-event-row"
                    >
                      <span class="dispatch-event-time">{{ ev.time || ev.time_str || '--:--' }}</span>
                      <span class="dispatch-event-org" v-if="ev.responsible_org">{{ ev.responsible_org }}</span>
                      <span class="dispatch-event-content">{{ ev.raw_description || ev.content }}</span>
                    </div>
                  </div>
                </div>
              </template>
            </div>
          </template>
        </Card>
      </section>

      <section class="dashboard-grid__item dashboard-grid__item--unit-toggle">
        <div class="unit-phase-toggle" role="group" aria-label="供暖单耗展示范围">
          <span class="unit-phase-toggle__label">展示范围：</span>
          <button
            v-for="option in unitPhaseOptions"
            :key="option.value"
            type="button"
            class="unit-phase-toggle__btn"
            :class="{ 'is-active': option.value === unitPhaseMode }"
            @click="unitPhaseMode = option.value"
          >
            {{ option.label }}
          </button>
        </div>
      </section>

      <section class="dashboard-grid__item dashboard-grid__item--unit">
        <Card title="供暖热单耗对比" :extra="`单位：${unitSeries.units['供暖热单耗'] || '—'}`">
          <EChart :option="unitHeatOpt" :height="unitChartHeight" />
        </Card>
      </section>

      <section class="dashboard-grid__item dashboard-grid__item--unit">
        <Card title="供暖电单耗对比" :extra="`单位：${unitSeries.units['供暖电单耗'] || '—'}`">
          <EChart :option="unitElecOpt" :height="unitChartHeight" />
        </Card>
      </section>

      <section class="dashboard-grid__item dashboard-grid__item--unit">
        <Card title="供暖水单耗对比" :extra="`单位：${unitSeries.units['供暖水单耗'] || '—'}`">
          <EChart :option="unitWaterOpt" :height="unitChartHeight" />
        </Card>
      </section>

      <section class="dashboard-grid__item dashboard-grid__item--center">
        <Card title="主城区供热服务中心单耗明细">
          <div v-if="heatingCenterExtraLabel" class="center-card__unit-note">
            {{ heatingCenterExtraLabel }}
          </div>
          <div class="center-card__toolbar">
            <div class="unit-phase-toggle" role="group" aria-label="供热服务中心单耗展示维度">
              <span class="unit-phase-toggle__label">展示维度：</span>
              <button
                v-for="option in heatingCenterPhaseOptions"
                :key="option.value"
                type="button"
                class="unit-phase-toggle__btn"
                :class="{ 'is-active': option.value === heatingCenterPhaseMode }"
                @click="selectHeatingCenterPhase(option.value)"
              >
                {{ option.label }}
              </button>
            </div>
            <div class="center-card__controls" role="group" aria-label="供热服务中心单耗排序">
              <span class="center-card__controls-label">排序指标：</span>
              <button
                v-for="option in heatingCenterMetricOptions"
                :key="option.key"
                type="button"
                class="center-card__metric-btn"
                :class="{ 'is-active': option.key === heatingCenterMetric }"
                @click="selectHeatingCenterMetric(option.key)"
              >
                {{ option.label }}
              </button>
            </div>
          </div>
          <div class="center-card__content">
            <EChart :option="heatingCenterOpt" height="346px" />
            <div class="center-card__table">
              <Table
                :columns="heatingCenterTableColumns"
                :data="heatingCenterTableData"
                font-size="7px"
                rowHeight="31px"
              />
            </div>
          </div>
        </Card>
      </section>

      <!-- 主城区近7日热网损耗专题卡（右 4 格，与左侧服务中心单耗明细同行） -->
      <section class="dashboard-grid__item dashboard-grid__item--network-loss">
        <NetworkLossCard
          ref="networkLossCardRef"
          :project-key="projectKey"
          :biz-date="pushDateValue || dashboardData.meta.pushDate"
        />
      </section>

      <section class="dashboard-grid__item dashboard-grid__item--coal">
        <Card title="标煤消耗量对比" :extra="coalStdExtraLabel">
          <div class="unit-phase-toggle" role="group" aria-label="标煤耗量展示维度">
            <span class="unit-phase-toggle__label">展示维度：</span>
            <button
              v-for="option in coalStdPhaseOptions"
              :key="option.value"
              type="button"
              class="unit-phase-toggle__btn"
              :class="{ 'is-active': option.value === coalStdPhaseMode }"
              @click="selectCoalStdPhase(option.value)"
            >
              {{ option.badge || option.label }}
            </button>
          </div>
          <MonthlyCoalProgressCard
            :project-key="projectKey"
            :biz-date="dashboardData.meta.pushDate"
            :phase="coalStdPhaseMode"
            :comparison-rows="coalStdTableData"
            :north-three-scope="northThreeScope"
            :cache-epoch="scopeCacheEpoch"
            @loading="isStaticCoalPlanLoading = $event"
          >
            <EChart :option="coalStdOpt" :height="coalChartHeight" />
          </MonthlyCoalProgressCard>
          <div class="dashboard-table-wrapper">
            <Table :columns="coalStdColumns" :data="coalStdTableData" />
          </div>
        </Card>
      </section>


      <section class="dashboard-grid__item dashboard-grid__item--stock">
        <Card title="煤炭库存" subtitle="厂内/港口/在途（堆积）" extra="单位：吨">
          <EChart :option="coalStockOpt" :height="stockChartHeight" />
          <div class="dashboard-table-wrapper">
            <Table :columns="coalStockColumns" :data="coalStockTableData" />
          </div>
        </Card>
      </section>

      <section class="dashboard-grid__item dashboard-grid__item--device">
        <Card title="各单位运行设备数量明细表" extra="单位：台">
          <div class="dashboard-table-wrapper">
            <Table :columns="deviceStatusColumns" :data="deviceStatusTableData" />
          </div>
        </Card>
      </section>

      <section class="dashboard-grid__item dashboard-grid__item--trend">
        <Card
          :class="{ 'dashboard-card--collapsed': dailyTrendCollapsed }"
          title="标煤耗量与平均气温趋势图"
          :extra="dailyTrendExtraLabel"
        >
          <div class="card-collapse-toolbar">
            <button
              type="button"
              class="collapse-btn"
              @click="dailyTrendCollapsed = !dailyTrendCollapsed"
              :aria-expanded="(!dailyTrendCollapsed).toString()"
            >
              {{ dailyTrendCollapsed ? '展开' : '收起' }}
            </button>
          </div>
          <transition name="trend-collapse">
            <div v-show="!dailyTrendCollapsed" class="daily-trend-content">
              <div class="daily-trend-toolbar" v-if="dailyTrendWindowMeta.size">
                <div class="daily-trend-range">
                  {{ dailyTrendWindowRangeLabel }}
                </div>
                <div class="daily-trend-actions">
                  <button type="button" class="cache-btn" @click="resetDailyTrendWindow">
                    跳至最新
                  </button>
                </div>
              </div>
              <EChart :option="dailyTrendOpt" height="360px" :events="dailyTrendChartEvents" />
            </div>
          </transition>
        </Card>
      </section>
    </main>

    </template>
    <footer class="dashboard-footer">
      大连洁净能源集团有限公司  生产日报系统
    </footer>
  </div>
</template>

<script setup>
import { computed, defineComponent, h, nextTick, onBeforeUnmount, onMounted, reactive, ref, shallowRef, watch } from 'vue'
import { storeToRefs } from 'pinia'
import DashboardCacheManager from '../components/DashboardCacheManager.vue'
import MonthlyCoalProgressCard from '../components/MonthlyCoalProgressCard.vue'
import NetworkWaterDumbbellCard from '../components/NetworkWaterDumbbellCard.vue'
import JointEvaluationDashboardCard from '../components/JointEvaluationDashboardCard.vue'
import NetworkLossCard from '../components/NetworkLossCard.vue'
import {
  cancelCachePublishJob,
  disableDashboardCache,
  getCachePublishStatus,
  getDashboardBizDate,
  getDashboardData,
  getUnitScopeConfig,
  importTemperatureData,
  commitTemperatureData,
  getSpotElectricitySummary,
  getSpotElectricityPoints,
  fetchCoalPlanComparison,
  recordDailyReportOperationLog,
} from '../services/api'
import { useRouter } from 'vue-router'
import { queryDispatchData } from '../services/dispatchApi'
import { useAuthStore } from '../store/auth'

// --- 仪表盘局部组件 ---
const Card = defineComponent({
  name: 'DashboardCard',
  props: {
    title: { type: String, required: true },
    subtitle: { type: String, default: '' },
    extra: { type: String, default: '' },
  },
  setup(props, { slots, attrs }) {
    return () => {
      const { class: className, ...restAttrs } = attrs
      return h(
        'section',
        {
          ...restAttrs,
          class: ['dashboard-card', className],
        },
        [
          h('div', { class: 'dashboard-card__header' }, [
            h('div', { class: 'dashboard-card__header-left' }, [
              props.subtitle ? h('div', { class: 'dashboard-card__subtitle' }, props.subtitle) : null,
              h('h3', { class: 'dashboard-card__title' }, props.title),
            ]),
            props.extra ? h('div', { class: 'dashboard-card__extra' }, props.extra) : null,
          ]),
          h('div', { class: 'dashboard-card__body' }, (slots.default && slots.default()) || null),
        ],
      )
    }
  },
})

const Table = defineComponent({
  name: 'DashboardTable',
  props: {
    columns: {
      type: Array,
      required: true
    },
    data: {
      type: Array,
      required: true
    },
    fontSize: {
      type: String,
      default: '13px'
    },
    rowHeight: {
      type: String,
      default: ''
    }
  },
  setup(props) {
    const thStyle = {
      padding: '8px 12px',
      fontWeight: '600',
      textAlign: 'left',
      backgroundColor: '#fafafa',
      borderBottom: '1px solid #f0f0f0',
      fontSize: props.fontSize,
      height: props.rowHeight || undefined,
    };
    const tdStyle = {
      padding: '8px 12px',
      borderBottom: '1px solid #f0f0f0',
      fontSize: props.fontSize,
      height: props.rowHeight || undefined,
    };

    const hasColumns = computed(() => Array.isArray(props.columns) && props.columns.length > 0)
    const hasData = computed(() => Array.isArray(props.data) && props.data.length > 0)

    const isNumericValue = (value) => {
      if (typeof value === 'number') {
        return Number.isFinite(value)
      }
      if (typeof value === 'string') {
        const trimmed = value.trim()
        if (!trimmed) return false
        const parsed = Number(trimmed.replace(/,/g, ''))
        return Number.isFinite(parsed)
      }
      return false
    }

    const tableInlineStyle = {
      width: '100%',
      borderCollapse: 'collapse',
      borderSpacing: '0',
      borderWidth: '1px',
      borderStyle: 'solid',
      borderColor: 'rgba(148, 163, 184, 0.35)',
    }
    const headerCellInlineStyle = {
      borderWidth: '1px',
      borderStyle: 'solid',
      borderColor: 'rgba(148, 163, 184, 0.35)',
      textAlign: 'center',
      verticalAlign: 'middle',
    }
    const emptyCellInlineStyle = {
      borderWidth: '1px',
      borderStyle: 'solid',
      borderColor: 'rgba(226, 232, 240, 0.9)',
      textAlign: 'center',
      verticalAlign: 'middle',
    }
    const normalizeRow = (row, index) => {
      if (Array.isArray(row)) {
        return { key: index, cells: row, meta: {} }
      }
      if (row && typeof row === 'object') {
        const cells = Array.isArray(row.value) ? row.value : []
        const meta =
          row.meta && typeof row.meta === 'object'
            ? row.meta
            : {}
        const key = row.key ?? meta.key ?? index
        return { key, cells, meta }
      }
      return { key: index, cells: [], meta: {} }
    }

    const renderDeviceCombo = (cell) => {
      if (!Array.isArray(cell.items) || !cell.items.length) {
        return h('span', { class: 'combo-zero-cell' }, '—') // 如果 items 为空，显示 —
      }

      const activeItems = cell.items.filter(item => !(item.current <= 0 && item.peer <= 0)); // 过滤掉全部为零的项

      if (activeItems.length === 0) {
        return h('span', { class: 'combo-zero-cell' }, '—') // 如果所有项都为零，显示 —
      }

      const elements = activeItems.map(item => {
        const displayValue = [
          h('span', { class: 'combo-val-current', style: { color: item.color } }, item.current),
          h('span', { class: 'combo-sep' }, '/'),
          h('span', { class: 'combo-val-peer', style: { color: item.color } }, item.peer)
        ];

        return h('div', { class: 'combo-item' }, [
          h('span', { class: 'combo-label', style: { backgroundColor: item.color + '20', color: item.color, marginRight: '4px' } }, item.label),
          h('span', { class: 'combo-value' }, displayValue)
        ]);
      });

      return h('div', { class: 'device-combo-cell' }, elements);
    }

    return () =>
      h(
        'div',
        {
          class: 'dashboard-table',
          style: {
            width: '100%',
          },
        },
        [
          h('table', { style: tableInlineStyle }, [
            hasColumns.value
              ? h(
                'thead',
                null,
                h(
                  'tr',
                  null,
                  props.columns.map((column) => {
                    const content = Array.isArray(column)
                      ? h('div', { style: { display: 'flex', flexDirection: 'column', alignItems: 'center' } }, [
                          h('div', null, column[0]),
                          h('div', { style: { fontSize: '0.8em', opacity: 0.8 } }, column[1]),
                        ])
                      : column
                    return h(
                      'th',
                      {
                        key: Array.isArray(column) ? column.join('-') : column,
                        style: { ...headerCellInlineStyle, height: props.rowHeight || undefined },
                      },
                      content,
                    )
                  }),
                ),
              )
            : null,
          hasData.value
            ? h(
                'tbody',
                null,
                props.data.map((row, rowIndex) => {
                  const normalized = normalizeRow(row, rowIndex)
                  return h(
                    'tr',
                    {
                      key: normalized.key,
                      class: {
                        'dashboard-table__row--highlight': Boolean(normalized.meta.highlight),
                      },
                    },
                    normalized.cells.map((cell, cellIndex) => {
                      // Render device combo group
                      if (cell && typeof cell === 'object' && cell.type === 'device-combo') {
                        return h(
                          'td',
                          {
                            key: `${rowIndex}-${cellIndex}`,
                            style: { ...tdStyle, textAlign: 'center', verticalAlign: 'middle', padding: '6px 12px' },
                          },
                          renderDeviceCombo(cell)
                        )
                      }

                      // Render device bars (kept for backward compatibility if needed elsewhere)
                      if (cell && typeof cell === 'object' && cell.type === 'device-bar') {
                        return h(
                          'td',
                          {
                            key: `${rowIndex}-${cellIndex}`,
                            style: { ...tdStyle, textAlign: 'center', verticalAlign: 'middle', padding: '8px 16px' },
                          },
                          renderDeviceBar(cell)
                        )
                      }

                      // 渲染带悬浮提示的纯文本单元格
                      if (cell && typeof cell === 'object' && cell.type === 'text-hint') {
                        return h(
                          'td',
                          {
                            key: `${rowIndex}-${cellIndex}`,
                            class: cell.className || undefined,
                            title: cell.title || undefined,
                            style: {
                              borderWidth: '1px',
                              borderStyle: 'solid',
                              borderColor: 'rgba(226, 232, 240, 0.9)',
                              textAlign: 'center',
                              verticalAlign: 'middle',
                              height: props.rowHeight || undefined,
                              ...(cell.style && typeof cell.style === 'object' ? cell.style : {}),
                            },
                          },
                          cell.text ?? '-',
                        )
                      }
                      
                      const numeric = isNumericValue(cell) && cell !== ''
                      const display =
                        numeric && typeof cell === 'number'
                          ? cell.toLocaleString('zh-CN')
                          : cell ?? '—'
                      return h(
                        'td',
                        {
                          key: `${rowIndex}-${cellIndex}`,
                          class: {
                            'dashboard-table__numeric': numeric,
                            'dashboard-table__first': cellIndex === 0,
                          },
                          style: {
                            borderWidth: '1px',
                            borderStyle: 'solid',
                            borderColor:
                              cellIndex === 0
                                ? 'rgba(148, 163, 184, 0.35)'
                                : 'rgba(226, 232, 240, 0.9)',
                            textAlign: 'center',
                            verticalAlign: 'middle',
                            height: props.rowHeight || undefined,
                          },
                        },
                        display,
                      )
                    }),
                  )
                }),
              )
            : h('tbody', null, [
                h('tr', null, [
                  h(
                    'td',
                    {
                      class: 'dashboard-table__empty',
                      colspan: hasColumns.value ? props.columns.length : 1,
                      style: emptyCellInlineStyle,
                    },
                    '暂无数据',
                  ),
                ]),
              ]),
        ]),
      ])
  },
})

const EChart = defineComponent({
  name: 'DashboardEChart',
  props: {
    option: {
      type: Object,
      required: true,
    },
    height: {
      type: [Number, String],
      default: '260px',
    },
    autoresize: {
      type: Boolean,
      default: true,
    },
    events: {
      type: Object,
      default: () => ({}),
    },
  },
  setup(props) {
    const container = ref(null)
    const styleHeight = computed(() =>
      typeof props.height === 'number' ? `${props.height}px` : props.height || '260px',
    )
    let chart = null
    const latestOption = shallowRef(null)
    const registeredEvents = new Map()

    const dispose = () => {
      if (chart) {
        registeredEvents.forEach((handler, eventName) => {
          chart.off(eventName, handler)
        })
        registeredEvents.clear()
        chart.dispose()
        chart = null
      }
    }

    const bindEvents = () => {
      if (!chart) return
      registeredEvents.forEach((handler, name) => {
        chart.off(name, handler)
      })
      registeredEvents.clear()
      const events = props.events || {}
      Object.entries(events).forEach(([eventName, handler]) => {
        if (typeof handler !== 'function') return
        chart.on(eventName, handler)
        registeredEvents.set(eventName, handler)
      })
    }

    const applyOption = () => {
      if (!chart) return
      if (!latestOption.value) return
      chart.setOption(latestOption.value, { notMerge: false, lazyUpdate: true })
    }

    const ensureChart = () => {
      if (!container.value) return
      if (!window.echarts) {
        console.warn('ECharts 全局对象未加载，检查 index.html 是否引入 CDN 脚本')
        return
      }
      if (!chart) {
        chart = window.echarts.init(container.value)
      }
      bindEvents()
      applyOption()
    }

    let resizeObserver = null

    const handleResize = () => {
      if (chart) {
        chart.resize()
      }
    }

    onMounted(() => {
      ensureChart()
      if (props.autoresize) {
        window.addEventListener('resize', handleResize)
        if (container.value && typeof ResizeObserver !== 'undefined') {
          resizeObserver = new ResizeObserver(() => {
            if (chart) chart.resize()
          })
          resizeObserver.observe(container.value)
        }
      }
    })

    onBeforeUnmount(() => {
      if (props.autoresize) {
        window.removeEventListener('resize', handleResize)
        resizeObserver?.disconnect()
      }
      dispose()
    })

    watch(
      () => props.option,
      (option) => {
        latestOption.value = option || null
        ensureChart()
      },
      { immediate: true },
    )

    watch(
      () => props.events,
      () => {
        bindEvents()
      },
      { deep: true },
    )

    return () =>
      h('div', {
        ref: container,
        class: 'dashboard-chart',
        style: { height: styleHeight.value },
      })
  },
})

// --- 通用工具函数 ---
const acquireWatchSuppress = () => {
  suppressDashboardWatchDepth += 1
  let released = false
  return () => {
    if (released) return
    released = true
    suppressDashboardWatchDepth = Math.max(0, suppressDashboardWatchDepth - 1)
  }
}

const setBizDateInputSilently = (value) => {
  const release = acquireWatchSuppress()
  bizDateInput.value = value
  // 日期监听同步执行，只屏蔽本次程序回填，不跨异步周期屏蔽用户输入。
  release()
}

const fmt = (date) => date.toISOString().slice(0, 10)
const clamp = (value, min, max) => {
  if (!Number.isFinite(value)) return min
  if (value < min) return min
  if (value > max) return max
  return value
}
const isIsoDateKey = (value) => typeof value === 'string' && /^\d{4}-\d{2}-\d{2}$/.test(value)
const syncCacheStatus = (payload, sourceHint = '') => {
  const disabled = typeof payload?.cache_disabled === 'boolean' ? payload.cache_disabled : false
  cacheStatus.disabled = disabled
  const rawDates = Array.isArray(payload?.cache_dates) ? payload.cache_dates : []
  cacheStatus.dates = rawDates.filter(isIsoDateKey)
  cacheStatus.updatedAt =
    typeof payload?.cache_updated_at === 'string' ? payload.cache_updated_at : ''
  if (sourceHint) {
    cacheStatus.lastSource = sourceHint
  } else if (typeof payload?.cache_hit === 'boolean') {
    cacheStatus.lastSource = payload.cache_hit ? 'cache' : 'live'
  }
}

// --- 日期与摘要指标 ---
const today = new Date()
let defaultBizDate = (() => {
  const bizDate = new Date(today)
  bizDate.setDate(bizDate.getDate() - 1)
  return fmt(bizDate)
})()

// --- 数据看板顶部交互占位 ---
const bizDateInput = ref('')
const effectiveBizDate = computed(() => {
  const value = bizDateInput.value
  return typeof value === 'string' && value.trim() ? value.trim() : ''
})

const projectKey = 'daily_report_25_26'
const globalUnitScopeMode = ref('')
const globalUnitCutoffDate = ref('')
const northThreeScope = ref('')
const northThreeScopeInitialized = ref(false)
const northThreeScopeOptions = [
  {
    value: 'include',
    label: '含北部三家单位',
    desc: '始终展示北部三家单位图形（正常模式全期计入；停报模式自 T 日起本期数据及暖收入记为 0，累计保留 T 前历史且按期末面积计算）',
  },
  {
    value: 'exclude',
    label: '不含北部三家单位',
    desc: '对应可比模式：自始按留存 5 家计算（含去年同期）并隐藏北部三家单位',
  },
]
const hasGlobalCutoffDate = computed(() => Boolean(String(globalUnitCutoffDate.value || '').trim()))
const normalizeGlobalMode = (val) => {
  const clean = typeof val === 'string' ? val.trim() : ''
  if (clean === 'stop_report' || clean === 'comparable' || clean === 'normal') return clean
  return 'normal'
}
const defaultScopeForGlobalMode = (mode) => (normalizeGlobalMode(mode) === 'comparable' ? 'exclude' : 'include')
const normalizeScopeValue = (val) => {
  const clean = typeof val === 'string' ? val.trim() : ''
  return clean === 'exclude' || clean === 'comparable' ? 'exclude' : 'include'
}
const globalUnitScopeLabel = computed(() => {
  if (!globalUnitScopeMode.value) return '读取中…'
  const mode = normalizeGlobalMode(globalUnitScopeMode.value)
  if (mode === 'comparable') return '可比模式'
  if (mode === 'stop_report') return '停报模式'
  return '正常模式'
})
const northThreeScopeLabel = computed(() => {
  return northThreeScope.value === 'exclude' ? '不含北部三家单位' : '含北部三家单位'
})
// 不含北部三家单位时启用紧凑双态排版，切回含三家模式时 100% 保持原版布局与高度。
const isExcludeScope = computed(() => northThreeScope.value === 'exclude')
const incomeChartHeight = computed(() => (isExcludeScope.value ? '290px' : '380px'))
const unitChartHeight = computed(() => (isExcludeScope.value ? '295px' : '450px'))
const coalChartHeight = computed(() => (isExcludeScope.value ? '270px' : '340px'))
const stockChartHeight = computed(() => (isExcludeScope.value ? '195px' : '300px'))
let suppressDashboardWatchDepth = 0
// 初始化查询业务日期期间也显示占位，避免先闪出空页面和选日提示。
const isLoading = ref(true)
const dashboardError = ref('')
let dashboardRequestId = 0
let dashboardDisposed = false
const dashboardBootstrapState = reactive({
  initialized: false,
  targetDate: '',
})
const DASHBOARD_DEBOUNCE_MS = 450
let dashboardLoadTimer = null
const dashboardCache = new Map()
const scopeCacheEpoch = ref(0)
let dashboardAbortController = null
let dashboardPrefetchController = null
// 切日期时立即作废旧请求，不能等防抖结束后才取消。
const invalidateDashboardRequest = () => {
  dashboardRequestId += 1
  dashboardAbortController?.abort()
  dashboardAbortController = null
  return dashboardRequestId
}
const abortPrefetchRequests = () => {
  dashboardPrefetchController?.abort()
  dashboardPrefetchController = null
  coalPlanPrefetchController?.abort()
  coalPlanPrefetchController = null
}
const getAlternateScope = (scope) => (normalizeScopeValue(scope) === 'exclude' ? 'include' : 'exclude')
const clearDashboardData = () => {
  dashboardData.sections = {}
  dashboardData.meta.showDate = ''
  dashboardData.meta.pushDate = ''
  dashboardData.meta.generatedAt = ''
}
const DASHBOARD_DEFAULT_CACHE_KEY = '__latest__'
const getDashboardCacheKey = (value, scope = northThreeScope.value) => {
  const datePart = typeof value === 'string' && value.trim() ? value.trim() : DASHBOARD_DEFAULT_CACHE_KEY
  return `${datePart}::${normalizeScopeValue(scope)}`
}
const cacheDashboardPayload = (showDate, scope, payload) => {
  if (!payload || typeof payload !== 'object') return
  const normScope = normalizeScopeValue(scope)
  dashboardCache.set(getDashboardCacheKey(showDate, normScope), payload)
  const resolved = typeof payload.push_date === 'string' ? payload.push_date.trim() : ''
  if (resolved) {
    dashboardCache.set(getDashboardCacheKey(resolved, normScope), payload)
  }
}
const prefetchAlternateDashboardScope = (showDate, currentScope, resolvedDate = '') => {
  if (dashboardDisposed) return
  const targetDate = (showDate || resolvedDate || '').trim()
  const altScope = getAlternateScope(currentScope)
  const altKey = getDashboardCacheKey(targetDate, altScope)
  if (dashboardCache.has(altKey)) return

  dashboardPrefetchController?.abort()
  const controller = new AbortController()
  dashboardPrefetchController = controller
  getDashboardData(projectKey, {
    showDate: targetDate,
    northThreeScope: altScope,
    signal: controller.signal,
  })
    .then((altPayload) => {
      if (dashboardDisposed || dashboardPrefetchController !== controller || controller.signal.aborted) return
      cacheDashboardPayload(targetDate, altScope, altPayload)
    })
    .catch(() => {})
}

const dashboardData = reactive({
  meta: {
    projectKey,
    showDate: '',
    pushDate: '',
    generatedAt: '',
  },
  sections: {},
})
const pushDateValue = computed(() => dashboardData.meta.pushDate || dashboardData.meta.showDate || '')
const selectedShowDate = computed(() => (effectiveBizDate.value || '').trim())
const cacheStatusLabel = computed(() => {
  if (cacheStatus.disabled) return '缓存已禁用'
  if (cacheStatus.lastSource === 'cache') return '命中缓存'
  if (cacheStatus.lastSource === 'live') return '实时加载'
  return '状态未知'
})

const authStore = useAuthStore()
const isGlobalAdmin = computed(() => {
  const g = String(authStore.user?.group || '').toLowerCase()
  const groups = Array.isArray(authStore.user?.groups)
    ? authStore.user.groups.map((item) => String(item).toLowerCase())
    : []
  return g === 'global_admin' || groups.includes('global_admin') || Boolean(authStore.canAccessAdminConsole)
})
const canManageCache = computed(() => isGlobalAdmin.value)
const cacheActionBusy = ref(false)
const cacheActionMessage = ref('')
let cacheActionTimer = null

const setCacheActionMessage = (msg, duration = 4000) => {
  cacheActionMessage.value = msg
  if (cacheActionTimer) clearTimeout(cacheActionTimer)
  if (duration > 0 && msg) {
    cacheActionTimer = setTimeout(() => {
      cacheActionMessage.value = ''
      cacheActionTimer = null
    }, duration)
  }
}

const temperatureImportBusy = ref(false)
const temperatureImportDialogVisible = ref(false)
const temperatureImportCommitBusy = ref(false)
const isImportCommitted = ref(false)
const temperatureImportStatus = reactive({
  message: '',
  fetchedAt: '',
  totalHours: 0,
  dates: [],
  overlapRange: '',
  overlapHours: 0,
  differences: [],
  overlapRecords: [],
  writeMessage: '',
})
const tempDiffFilter = ref('diff') // 'diff' (仅看差异) | 'all' (全部)

const temperatureDiffCount = computed(() => {
  return (temperatureImportStatus.overlapRecords || []).filter((r) => r.different).length
})

const temperatureDateSpan = computed(() => {
  const dates = temperatureImportStatus.dates || []
  if (!dates.length) return ''
  if (dates.length === 1) return dates[0]
  return `${dates[0]} 至 ${dates[dates.length - 1]}（共 ${dates.length} 天）`
})

const filteredOverlapRecords = computed(() => {
  const records = temperatureImportStatus.overlapRecords || []
  if (tempDiffFilter.value === 'diff') {
    return records.filter((r) => r.different)
  }
  return records
})

const cacheStatus = reactive({
  disabled: false,
  dates: [],
  updatedAt: '',
  lastSource: '',
})

const resetTemperatureImportStatus = () => {
  temperatureImportStatus.message = ''
  temperatureImportStatus.fetchedAt = ''
  temperatureImportStatus.totalHours = 0
  temperatureImportStatus.dates = []
  temperatureImportStatus.overlapRange = ''
  temperatureImportStatus.overlapHours = 0
  temperatureImportStatus.differences = []
  temperatureImportStatus.overlapRecords = []
  temperatureImportStatus.writeMessage = ''
  temperatureImportDialogVisible.value = false
  temperatureImportCommitBusy.value = false
  isImportCommitted.value = false
  tempDiffFilter.value = 'diff'
}

const assignDashboardPayload = (payload, { showDate }) => {
  if (payload && typeof payload === 'object') {
    const scopeCfg = payload?.unit_scope
    if (scopeCfg && typeof scopeCfg === 'object') {
      const scopeMode = normalizeGlobalMode(scopeCfg.mode)
      globalUnitScopeMode.value = scopeMode
      if (typeof scopeCfg.cutoff_date === 'string') {
        globalUnitCutoffDate.value = scopeCfg.cutoff_date.trim()
      }
      if (!northThreeScopeInitialized.value) {
        northThreeScope.value = normalizeScopeValue(
          payload.default_north_three_scope ?? defaultScopeForGlobalMode(scopeMode)
        )
        northThreeScopeInitialized.value = true
      }
    }
  }
  const allowBizDateSync = !showDate && !bizDateInput.value
  if (payload?.push_date && allowBizDateSync) {
    setBizDateInputSilently(payload.push_date)
  } else if (!bizDateInput.value) {
    setBizDateInputSilently(defaultBizDate)
  }

  if (payload && typeof payload === 'object') {
    dashboardData.meta.showDate = typeof payload.show_date === 'string' ? payload.show_date : ''
    dashboardData.meta.pushDate = typeof payload.push_date === 'string' ? payload.push_date : ''
    dashboardData.meta.generatedAt =
      typeof payload.generated_at === 'string' ? payload.generated_at : ''

    const rawSections =
      payload.data && typeof payload.data === 'object' ? { ...payload.data } : {}
    if (typeof rawSections.push_date === 'string' && !dashboardData.meta.pushDate) {
      dashboardData.meta.pushDate = rawSections.push_date
    }
    delete rawSections.push_date
    if (Object.prototype.hasOwnProperty.call(rawSections, '展示日期')) {
      delete rawSections['展示日期']
    }
    dashboardData.sections = rawSections
    syncCacheStatus(payload)
  }
}

const scheduleDashboardLoad = (value) => {
  if (dashboardLoadTimer) {
    clearTimeout(dashboardLoadTimer)
  }
  dashboardLoadTimer = setTimeout(() => {
    loadDashboardData(value || '')
  }, DASHBOARD_DEBOUNCE_MS)
}

const ALIAS_BUCKET_KEY = '口径别名'
const metricAliasMap = computed(() => {
  const sections = dashboardData.sections || {}
  const bucket = sections[ALIAS_BUCKET_KEY]
  return bucket && typeof bucket === 'object' ? bucket : {}
})

const metricAliasInverse = computed(() => {
  const inverse = {}
  Object.entries(metricAliasMap.value).forEach(([alias, canonical]) => {
    if (typeof canonical !== 'string' || !canonical.trim()) {
      return
    }
    const normalized = canonical.trim()
    const list = inverse[normalized] || (inverse[normalized] = [])
    const value = typeof alias === 'string' ? alias.trim() : ''
    if (value && !list.includes(value)) {
      list.push(value)
    }
  })
  return inverse
})

const buildLabelVariants = (label) => {
  const seed = typeof label === 'string' ? label.trim() : ''
  if (!seed) return []
  const visited = new Set()
  const queue = [seed]
  while (queue.length) {
    const current = queue.shift()
    if (!current || visited.has(current)) continue
    visited.add(current)
    const normalized = metricAliasMap.value[current]
    if (typeof normalized === 'string' && normalized && !visited.has(normalized)) {
      queue.push(normalized)
    }
    const aliasList = metricAliasInverse.value[current]
    if (Array.isArray(aliasList)) {
      aliasList.forEach((alias) => {
        if (alias && !visited.has(alias)) {
          queue.push(alias)
        }
      })
    }
  }
  return Array.from(visited)
}

const resolveBucketByLabel = (section, label) => {
  const variants = buildLabelVariants(label)
  for (const key of variants) {
    const bucket = section && typeof section === 'object' ? section[key] : undefined
    if (bucket && typeof bucket === 'object') {
      return bucket
    }
  }
  return undefined
}

const pickUnitByLabel = (bucket, label, fallback) => {
  const variants = buildLabelVariants(label)
  for (const key of variants) {
    const value = bucket?.[key]
    if (typeof value === 'string' && value.trim()) {
      return value.trim()
    }
  }
  return fallback
}

const getDisplayLabel = (label) => {
  if (typeof label !== 'string') return label
  const mapped = metricAliasMap.value[label]
  return typeof mapped === 'string' && mapped ? mapped : label
}

async function loadDashboardData(showDate = '', options = {}) {
  if (dashboardDisposed) return
  if (dashboardLoadTimer) {
    clearTimeout(dashboardLoadTimer)
    dashboardLoadTimer = null
  }
  const requestId = invalidateDashboardRequest()
  const normalizedShowDate = typeof showDate === 'string' ? showDate.trim() : ''
  const rawScope = options.northThreeScope ?? northThreeScope.value
  const activeScope = rawScope ? normalizeScopeValue(rawScope) : ''
  const cacheKey = activeScope ? getDashboardCacheKey(normalizedShowDate, activeScope) : ''
  const allowCache = options.allowCache !== false && Boolean(cacheKey)
  const cachedPayload = allowCache ? dashboardCache.get(cacheKey) : undefined

  dashboardError.value = ''

  if (cachedPayload) {
    assignDashboardPayload(cachedPayload, { showDate: normalizedShowDate })
    isLoading.value = false
    prefetchAlternateDashboardScope(normalizedShowDate, activeScope, cachedPayload?.push_date || '')
    return
  }

  isLoading.value = true
  clearDashboardData()
  const controller = new AbortController()
  dashboardAbortController = controller

  try {
    const payload = await getDashboardData(projectKey, {
      showDate: normalizedShowDate,
      northThreeScope: activeScope,
      signal: controller.signal,
    })
    if (dashboardDisposed || requestId !== dashboardRequestId || controller.signal.aborted) return
    const resolvedScope =
      activeScope ||
      normalizeScopeValue(payload?.north_three_scope ?? payload?.default_north_three_scope)
    cacheDashboardPayload(normalizedShowDate, resolvedScope, payload)
    assignDashboardPayload(payload, { showDate: normalizedShowDate })
    prefetchAlternateDashboardScope(normalizedShowDate, resolvedScope, payload?.push_date || '')
  } catch (err) {
    if (requestId !== dashboardRequestId || dashboardDisposed || err?.name === 'AbortError') {
      return
    }
    const message = err instanceof Error ? err.message : String(err)
    console.error('[dashboard] 数据加载失败', message)
    clearDashboardData()
    dashboardError.value = `业务日 ${normalizedShowDate || '默认日期'} 数据加载失败：${message}`
  } finally {
    if (requestId === dashboardRequestId) {
      dashboardAbortController = null
      isLoading.value = false
    }
  }
}

function handleCacheManagerStarted(snapshot) {
  if (snapshot) handleCacheJobSnapshot(snapshot)
  if (snapshot?.status === 'running') startCacheJobPolling()
}

function clearLocalDashboardCaches() {
  abortPrefetchRequests()
  dashboardCache.clear()
  coalPlanCache.clear()
  scopeCacheEpoch.value += 1
}

async function handleManagedCacheChanged() {
  // 服务端区间变化后丢弃本页面记忆的所有日期，防止再次切换到已清除的旧快照。
  clearLocalDashboardCaches()
  await loadDashboardData(selectedShowDate.value, { allowCache: false })
}

async function handleCancelCacheJob() {
  if (!canManageCache.value || cacheJob.status !== 'running' || cacheActionBusy.value) return
  cacheActionBusy.value = true
  try {
    const payload = await cancelCachePublishJob(projectKey)
    if (payload?.job) {
      handleCacheJobSnapshot(payload.job)
    }
  } catch (err) {
    cacheActionMessage.value = err instanceof Error ? err.message : String(err)
  } finally {
    cacheActionBusy.value = false
  }
}

async function handleDisableDashboardCache() {
  if (!canManageCache.value || cacheActionBusy.value) return
  cacheActionBusy.value = true
  cacheActionMessage.value = ''
  try {
    await disableDashboardCache(projectKey)
    clearLocalDashboardCaches()
    cacheActionMessage.value = '缓存已禁用'
    await loadDashboardData(selectedShowDate.value, { allowCache: false })
  } catch (err) {
    cacheActionMessage.value = err instanceof Error ? err.message : String(err)
  } finally {
    cacheActionBusy.value = false
  }
}

async function handleImportTemperatureData() {
  if (!canManageCache.value || temperatureImportBusy.value) return
  temperatureImportBusy.value = true
  resetTemperatureImportStatus()
  try {
    const payload = await importTemperatureData(projectKey)
    const total = Number(payload?.summary?.total_hours ?? (Array.isArray(payload?.dates) ? payload.dates.length * 24 : 0))
    temperatureImportStatus.totalHours = total
    temperatureImportStatus.message =
      total > 0
        ? `成功获取 ${total} 条逐小时气温数据`
        : '成功获取气温数据，但响应中未包含条数'
    temperatureImportStatus.fetchedAt =
      typeof payload?.fetched_at === 'string' ? payload.fetched_at : ''
    temperatureImportStatus.dates = Array.isArray(payload?.dates) ? payload.dates : []
    const overlap = payload?.overlap
    if (overlap && typeof overlap === 'object' && overlap.start && overlap.end) {
      temperatureImportStatus.overlapRange = `${overlap.start} ~ ${overlap.end}`
      temperatureImportStatus.overlapHours = Number(overlap.hours || 0)
    } else {
      temperatureImportStatus.overlapRange = ''
      temperatureImportStatus.overlapHours = 0
    }
    temperatureImportStatus.differences = Array.isArray(payload?.differences)
      ? payload.differences.map((item) => ({
          time: item?.time || '',
          apiValue: typeof item?.api_value === 'number' ? item.api_value : item?.apiValue,
          dbValue: typeof item?.db_value === 'number' ? item.db_value : item?.dbValue,
        }))
      : []
    temperatureImportStatus.overlapRecords = Array.isArray(payload?.overlap_records)
      ? payload.overlap_records.map((item) => ({
          time: item?.time || '',
          apiValue: typeof item?.api_value === 'number' ? item.api_value : item?.apiValue,
          dbValue: typeof item?.db_value === 'number' ? item.db_value : item?.dbValue,
          different: Boolean(item?.different),
          inDb: Boolean(item?.in_db),
        }))
      : []
    const diffs = temperatureImportStatus.overlapRecords.filter((r) => r.different).length
    tempDiffFilter.value = diffs > 0 ? 'diff' : 'all'
    temperatureImportDialogVisible.value = true
  } catch (err) {
    temperatureImportStatus.message = err instanceof Error ? err.message : String(err)
    setCacheActionMessage(`气温预览失败：${temperatureImportStatus.message}`, 0)
  } finally {
    temperatureImportBusy.value = false
  }
}

function handleConfirmTemperatureImport() {
  if (!canManageCache.value || temperatureImportCommitBusy.value) return
  temperatureImportCommitBusy.value = true
  temperatureImportStatus.writeMessage = ''
  commitTemperatureData(projectKey)
    .then((resp) => {
      const inserted = Number(resp?.write_result?.inserted || 0)
      const replaced = Number(resp?.write_result?.replaced || 0)
      const summaryMsg = `气温入库成功：已写入 ${inserted} 条，覆盖 ${replaced} 条记录`
      temperatureImportStatus.writeMessage = summaryMsg
      isImportCommitted.value = true
      setCacheActionMessage(`✨ ${summaryMsg}`, 4500)

      // 服务端已更新气温版本，丢弃页面所有旧日期快照后重取。
      clearLocalDashboardCaches()
      loadDashboardData(selectedShowDate.value, { allowCache: false })
      if (effectiveBizDate.value) {
        loadCoalPlanComparison(effectiveBizDate.value)
      }

      // 1.5 秒后自动平滑关闭弹窗并清理临时状态
      setTimeout(() => {
        closeTemperatureImportDialog()
      }, 1500)
    })
    .catch((err) => {
      const msg = err instanceof Error ? err.message : String(err)
      temperatureImportStatus.writeMessage = `入库失败：${msg}`
      setCacheActionMessage(`气温入库失败：${msg}`, 5000)
    })
    .finally(() => {
      temperatureImportCommitBusy.value = false
    })
}

function closeTemperatureImportDialog() {
  if (temperatureImportCommitBusy.value) return
  temperatureImportDialogVisible.value = false
  isImportCommitted.value = false
  resetTemperatureImportStatus()
}

onMounted(() => {
  bootstrapDashboard()
  pollCacheJobStatus().then(() => {
    if (cacheJob.status === 'running') {
      startCacheJobPolling()
    }
  })
})

watch(
  () => bizDateInput.value,
  (value, oldValue) => {
    if (suppressDashboardWatchDepth > 0) return
    if (value === oldValue) return
    invalidateDashboardRequest()
    clearDashboardData()
    dashboardError.value = ''
    isLoading.value = Boolean(value)
    if (dashboardLoadTimer) clearTimeout(dashboardLoadTimer)
    if (value) scheduleDashboardLoad(value)
  },
  { flush: 'sync' },
)

onBeforeUnmount(() => {
  dashboardDisposed = true
  invalidateDashboardRequest()
  abortPrefetchRequests()
  if (dashboardLoadTimer) {
    clearTimeout(dashboardLoadTimer)
    dashboardLoadTimer = null
  }
  if (dashboardAbortController) {
    dashboardAbortController.abort()
    dashboardAbortController = null
  }
  stopCacheJobPolling()
})

const sectionIndexMap = computed(() => {
  const sections = dashboardData.sections || {}
  const map = {}
  Object.keys(sections).forEach((key) => {
    if (typeof key !== 'string') return
    const match = key.match(/^(\d+(?:\.\d+)?)/)
    if (match && !map[match[1]]) {
      map[match[1]] = key
    }
  })
  return map
})

function resolveSection(index, ...legacyKeys) {
  const sections = dashboardData.sections || {}
  const key = sectionIndexMap.value[index]
  if (key && sections[key] && typeof sections[key] === 'object') {
    return sections[key]
  }
  for (const legacyKey of legacyKeys) {
    if (legacyKey && sections[legacyKey] && typeof sections[legacyKey] === 'object') {
      return sections[legacyKey]
    }
  }
  return undefined
}

const temperatureSection = computed(() => {
  const section = resolveSection('1', '1.日均气温', '1.逐小时气温')
  return section && typeof section === 'object' ? section : {}
})

const calcAverageFromList = (values) => {
  if (typeof values === 'number' && Number.isFinite(values)) {
    return Number(values.toFixed(2))
  }
  if (values && typeof values === 'object' && !Array.isArray(values)) {
    const candidate = [values.avg, values.aver_temp, values.average, values.value]
      .map((item) => item === null || item === undefined || item === '' ? NaN : Number(item))
      .find((item) => Number.isFinite(item))
    if (Number.isFinite(candidate)) {
      return Number(candidate.toFixed(2))
    }
  }
  if (!Array.isArray(values) || !values.length) return null
  const numbers = values
    .map((item) => {
      if (typeof item === 'number') return item
      if (item && typeof item === 'object') {
        return Number(item.avg ?? item.aver_temp ?? item.average ?? item.value)
      }
      return Number(item)
    })
    .filter((item) => Number.isFinite(item))
  if (!numbers.length) return null
  const sum = numbers.reduce((acc, item) => acc + item, 0)
  return Number((sum / numbers.length).toFixed(2))
}

const normalizeDateKey = (value) => {
  if (!value) return ''
  const str = String(value)
  if (str.includes('T')) {
    return str.split('T')[0]
  }
  if (str.includes(' ')) {
    return str.split(' ')[0]
  }
  return str
}

const toDate = (value) => {
  const key = normalizeDateKey(value)
  if (!key) return null
  const timestamp = Date.parse(key)
  return Number.isNaN(timestamp) ? null : new Date(timestamp)
}

const formatDateKey = (date) => {
  if (!(date instanceof Date) || Number.isNaN(date.valueOf())) {
    return ''
  }
  return date.toISOString().slice(0, 10)
}

const shiftDate = (date, offsetDays) => {
  const result = new Date(date)
  result.setDate(result.getDate() + offsetDays)
  return result
}

const shiftYears = (date, offsetYears) => {
  const result = new Date(date)
  const originalMonth = result.getMonth()
  result.setFullYear(result.getFullYear() + offsetYears)
  if (result.getMonth() !== originalMonth) {
    result.setDate(0)
  }
  return result
}

const temperatureSeries = computed(() => {
  const section = temperatureSection.value
  const mainBucket =
    section && typeof section === 'object' && typeof section['本期'] === 'object'
      ? section['本期']
      : {}
  const peerBucket =
    section && typeof section === 'object' && typeof section['同期'] === 'object'
      ? section['同期']
      : {}

  const mainLabels = Object.keys(mainBucket || {}).sort()
  const peerLabels = Object.keys(peerBucket || {}).sort()
  let labels = mainLabels.length ? mainLabels : peerLabels

  const highlightKey = normalizeDateKey(pushDateValue.value)
  let windowStart = null
  if (highlightKey) {
    const highlightDate = toDate(highlightKey)
    if (highlightDate instanceof Date && !Number.isNaN(highlightDate.valueOf())) {
      windowStart = shiftDate(highlightDate, -3)
      labels = labels.filter((label) => {
        const date = toDate(label)
        if (!(date instanceof Date) || Number.isNaN(date.valueOf())) {
          return true
        }
        return date >= windowStart
      })
    }
  }

  const mapPeerValue = (label) => {
    const date = toDate(label)
    if (!(date instanceof Date) || Number.isNaN(date.valueOf())) {
      return calcAverageFromList(peerBucket[label])
    }
    const peerDate = shiftYears(date, -1)
    const peerKey = formatDateKey(peerDate)
    return calcAverageFromList(peerBucket[peerKey])
  }

  const mainAverages = labels.map((label) => calcAverageFromList(mainBucket[label]))
  const peerAverages = labels.map((label) => mapPeerValue(label))

  const tableRows = labels.map((label, index) => ({
    value: [
      label,
      Number.isFinite(mainAverages[index]) ? mainAverages[index] : '—',
      Number.isFinite(peerAverages[index]) ? peerAverages[index] : '—',
    ],
    meta: {
      highlight: Boolean(
        highlightKey && normalizeDateKey(label) === highlightKey,
      ),
    },
    key: label,
  }))

  return {
    labels,
    mainAverages,
    peerAverages,
    mainChart: mainAverages.map((value) => (Number.isFinite(value) ? value : 0)),
    peerChart: peerAverages.map((value) => (Number.isFinite(value) ? value : 0)),
    tableRows,
  }
})

const averageTempToday = computed(() => {
  const series = temperatureSeries.value
  const highlightKey = normalizeDateKey(pushDateValue.value)
  if (!highlightKey || !series?.labels?.length) {
    return { main: null, peer: null, diff: null }
  }
  const index = series.labels.findIndex(label => normalizeDateKey(label) === highlightKey)
  if (index === -1) {
    return { main: null, peer: null, diff: null }
  }
  const main = series.mainAverages?.[index]
  const peer = series.peerAverages?.[index]
  const diff = (Number.isFinite(main) && Number.isFinite(peer)) ? main - peer : null
  return { main, peer, diff }
})

// --- 边际利润数据映射 ---
const normalizeMetricValue = (value) => {
  if (value === null || value === undefined) return null
  if (typeof value === 'number' && Number.isFinite(value)) return value
  const parsed = Number(value)
  return Number.isFinite(parsed) ? parsed : null
}

const roundOrZero = (value) => {
  if (value === null || value === undefined) return 0
  return Number.isFinite(value) ? Number(value.toFixed(2)) : 0
}

const LABEL_EPSILON = 1e-9
const shouldDisplayLabel = (value) => Number.isFinite(value) && Math.abs(value) >= LABEL_EPSILON
const formatLabelNumber = (value, digits) => {
  if (!shouldDisplayLabel(value)) return ''
  if (typeof digits === 'number') {
    return Number(value).toFixed(digits)
  }
  return value
}

const roundOrNull = (value, digits = 2) => {
  const normalized = normalizeMetricValue(value)
  return Number.isFinite(normalized) ? Number(normalized.toFixed(digits)) : null
}

const formatIncomeValue = (value) => {
  if (!Number.isFinite(value)) return '—'
  return value.toLocaleString('zh-CN', { minimumFractionDigits: 2, maximumFractionDigits: 2 })
}

const formatHeadlineNumber = (value, digits = 2, { useThousands = false } = {}) => {
  if (!Number.isFinite(value)) return '—'
  return useThousands
    ? formatWithThousands(value, digits)
    : Number(value).toFixed(digits)
}

const formatHeadlineDelta = (value, digits = 2, { useThousands = false } = {}) => {
  if (!Number.isFinite(value)) return '—'
  const formatted = useThousands
    ? formatWithThousands(Math.abs(value), digits)
    : Math.abs(value).toFixed(digits)
  const sign = value > 0 ? '+' : value < 0 ? '-' : '+'
  return `${sign}${formatted}`
}

const buildCumulativeHeadline = (main, peer, options = {}) => {
  const {
    digits = 2,
    deltaDigits = digits,
    unit = '',
    useThousands = false,
  } = options

  if (!Number.isFinite(main)) {
    return {
      value: null,
      diff: null,
      unit,
      digits,
      deltaDigits,
      useThousands,
    }
  }

  const diff = Number.isFinite(peer) ? main - peer : null
  return {
    value: main,
    diff,
    unit,
    digits,
    deltaDigits,
    useThousands,
  }
}

const computeAverageFromEntries = (entries) => {
  if (!Array.isArray(entries) || !entries.length) return null
  const values = entries
    .map((entry) => normalizeMetricValue(entry?.value))
    .filter((value) => Number.isFinite(value))
  if (!values.length) return null
  const sum = values.reduce((acc, value) => acc + value, 0)
  return sum / values.length
}

const cumulativeSection = computed(() => {
  const section = resolveSection('9', '9.累计卡片')
  return section && typeof section === 'object' ? section : {}
})

const cumulativeUnits = computed(() => {
  const bucket = cumulativeSection.value['计量单位'] || {}
  return {
    temperature: pickUnitByLabel(bucket, '平均气温', '℃'),
    margin: pickUnitByLabel(bucket, '可比煤价边际利润', '万元'),
    coal: pickUnitByLabel(bucket, '标煤耗量', '吨'),
    complaints: pickUnitByLabel(bucket, '省市平台投诉量', '件'),
  }
})

const cumulativeSeasonAverageHeadline = computed(() => {
  const averageBucket = cumulativeSection.value['供暖期平均气温']
  if (!averageBucket || typeof averageBucket !== 'object') {
    return buildCumulativeHeadline(null, null, { unit: cumulativeUnits.value.temperature })
  }
  const main = computeAverageFromEntries(averageBucket['本期'])
  const peer = computeAverageFromEntries(averageBucket['同期'])
  return buildCumulativeHeadline(main, peer, {
    digits: 2,
    unit: cumulativeUnits.value.temperature,
  })
})

const getCumulativeMetric = (label) => {
  const bucket = resolveBucketByLabel(cumulativeSection.value, label)
  if (!bucket) {
    return { main: null, peer: null }
  }
  return {
    main: normalizeMetricValue(bucket['本期']),
    peer: normalizeMetricValue(bucket['同期']),
  }
}

const cumulativeMarginHeadline = computed(() => {
  const { main, peer } = getCumulativeMetric('集团汇总供暖期可比煤价边际利润')
  return buildCumulativeHeadline(main, peer, {
    digits: 2,
    unit: cumulativeUnits.value.margin,
    useThousands: true,
  })
})

const cumulativeCoalHeadline = computed(() => {
  const { main, peer } = getCumulativeMetric('集团汇总供暖期标煤耗量')
  return buildCumulativeHeadline(main, peer, {
    digits: 0,
    deltaDigits: 0,
    unit: cumulativeUnits.value.coal,
    useThousands: true,
  })
})

const cumulativeComplaintHeadline = computed(() => {
  const { main, peer } = getCumulativeMetric('集团汇总供暖期省市平台投诉量')
  return buildCumulativeHeadline(main, peer, {
    digits: 0,
    deltaDigits: 0,
    unit: cumulativeUnits.value.complaints,
    useThousands: true,
  })
})

const cumulativeNetComplaintHeadline = computed(() => {
  const { main, peer } = getCumulativeMetric('集团汇总净投诉量')
  return buildCumulativeHeadline(main, peer, {
    digits: 0,
    deltaDigits: 0,
    unit: cumulativeUnits.value.complaints,
    useThousands: true,
  })
})

const resolvePeerHeadlineValue = (headline) => {
  if (!headline || !Number.isFinite(headline.value) || !Number.isFinite(headline.diff)) {
    return null
  }
  return headline.value - headline.diff
}

const formatSummaryCell = (value, digits = 2, options = {}) => {
  if (!Number.isFinite(value)) return '—'
  return formatHeadlineNumber(value, digits, options)
}

const buildSummaryRows = ({
  label,
  unit = '',
  dailyCurrent = null,
  dailyPeer = null,
  dailyDigits = 2,
  dailyOptions = {},
  monthlyCurrent = null,
  monthlyPeer = null,
  monthlyDigits = 2,
  monthlyOptions = {},
  seasonalHeadline = null,
}) => {
  const seasonalValue = seasonalHeadline?.value ?? null
  const seasonalPeer = resolvePeerHeadlineValue(seasonalHeadline)
  const seasonalDigits = seasonalHeadline?.digits ?? 2
  const seasonalOptions = { useThousands: seasonalHeadline?.useThousands ?? false }

  return {
    label,
    unit: unit || '',
    rows: [
      {
        phase: '本期',
        daily: formatSummaryCell(dailyCurrent, dailyDigits, dailyOptions),
        monthly: formatSummaryCell(monthlyCurrent, monthlyDigits, monthlyOptions),
        seasonal: formatSummaryCell(seasonalValue, seasonalDigits, seasonalOptions),
      },
      {
        phase: '同期',
        daily: formatSummaryCell(dailyPeer, dailyDigits, dailyOptions),
        monthly: formatSummaryCell(monthlyPeer, monthlyDigits, monthlyOptions),
        seasonal: formatSummaryCell(seasonalPeer, seasonalDigits, seasonalOptions),
      },
    ],
  }
}

const summaryFoldSection = computed(() => {
  const section = resolveSection('0.5', '0.5卡片详细信数据表（折叠）')
  return section && typeof section === 'object' ? section : {}
})

const parseMetricLabel = (text) => {
  if (typeof text !== 'string') return { label: text, unit: '' }
  const match = text.match(/^(.*?)(?:（(.*)）)?$/)
  const label = (match?.[1] ?? text).trim()
  const unit = (match?.[2] ?? '').trim()
  return { label, unit }
}

// 折叠表显示规则：仅使用后端 0.5 段落提供的数据，不再启用兜底推导。

const SUMMARY_VALUE_DIGITS = {
  平均气温: 1,
  标煤耗量: 1,
  可比煤价边际利润: 2,
  省市平台投诉量: 0,
  净投诉量: 0,
}

const SUMMARY_VALUE_OPTIONS = {
  平均气温: { useThousands: false },
  标煤耗量: { useThousands: true },
  可比煤价边际利润: { useThousands: true },
  省市平台投诉量: { useThousands: false },
  净投诉量: { useThousands: false },
}

const formatSummaryDisplayValue = (value, label) => {
  const digits = SUMMARY_VALUE_DIGITS[label] ?? 2
  const options = SUMMARY_VALUE_OPTIONS[label] || {}
  const normalized = normalizeMetricValue(value)
  return formatSummaryCell(normalized, digits, options)
}

const buildSummaryTableFromSection = (section) => {
  if (!section || typeof section !== 'object') {
    return []
  }
  const phases = ['本期', '同期']
  const labelMap = new Map()
  phases.forEach((phase) => {
    const bucket = section[phase]
    if (!bucket || typeof bucket !== 'object') return
    Object.entries(bucket).forEach(([rawLabel, values]) => {
      if (!values || typeof values !== 'object') return
      const record = labelMap.get(rawLabel) || { phaseData: {} }
      record.phaseData[phase] = values
      labelMap.set(rawLabel, record)
    })
  })
  if (!labelMap.size) {
    return []
  }
  const rows = []
  labelMap.forEach((entry, rawLabel) => {
    const { label, unit } = parseMetricLabel(rawLabel)
    const phaseRows = ['本期', '同期'].map((phase) => {
      const phaseBucket = entry.phaseData[phase] || {}
      return {
        phase,
        daily: formatSummaryDisplayValue(phaseBucket['本日'], label),
        monthly: formatSummaryDisplayValue(phaseBucket['本月累计'], label),
        seasonal: formatSummaryDisplayValue(phaseBucket['本供暖期累计'], label),
      }
    })
    rows.push({ label, unit, rows: phaseRows })
  })
  return rows
}

const summaryFoldTable = computed(() => {
  const tableFromSection = buildSummaryTableFromSection(summaryFoldSection.value)
  return tableFromSection
})

const cumulativeTableExpanded = ref(false)
const toggleCumulativeTable = () => {
  cumulativeTableExpanded.value = !cumulativeTableExpanded.value
}

const UNIT_COMPANY_ORDER = ['研究院', '庄河环海', '金普热电', '北方热电', '金州热电', '主城区', '集团汇总']
const PREFERRED_GROUP_NAMES = ['集团汇总', '集团全口径', 'Group']

const findPreferredIndex = (candidates = []) => {
  if (!Array.isArray(candidates) || !candidates.length) return -1
  for (const name of PREFERRED_GROUP_NAMES) {
    const idx = candidates.indexOf(name)
    if (idx !== -1) {
      return idx
    }
  }
  return candidates.length ? 0 : -1
}

const pickPreferredOrgValue = (bucket, extractor) => {
  if (!bucket || typeof bucket !== 'object') return null
  const names = [...PREFERRED_GROUP_NAMES, ...Object.keys(bucket)]
  for (const name of names) {
    const record = bucket[name]
    if (!record || typeof record !== 'object') continue
    const value = extractor(record)
    if (Number.isFinite(value)) {
      return value
    }
  }
  return null
}

const unitMetrics = ['供暖热单耗', '供暖电单耗', '供暖水单耗']
const unitFallbackOrgs = [...UNIT_COMPANY_ORDER]
const unitFallbackSeries = unitFallbackOrgs.map((org) => ({
  org,
  heat: 0,
  elec: 0,
  water: 0,
}))
const unitFallbackUnits = {
  '供暖热单耗': 'GJ/万㎡',
  '供暖电单耗': 'kWh/万㎡',
  '供暖水单耗': '吨/万㎡',
}
const unitFallbackMatrix = {
  '供暖热单耗': unitFallbackSeries.map((item) => item.heat),
  '供暖电单耗': unitFallbackSeries.map((item) => item.elec),
  '供暖水单耗': unitFallbackSeries.map((item) => item.water),
}
const orderUnitCompanies = (items) => {
  const seen = new Set()
  const result = []
  UNIT_COMPANY_ORDER.forEach((org) => {
    const found = items.find((item) => item.org === org)
    if (found) {
      result.push(found)
      seen.add(found)
    }
  })
  items.forEach((item) => {
    if (!seen.has(item)) {
      result.push(item)
    }
  })
  return result
}
const coalStdFallbackCategories = ['集团汇总', '主城区', '金州热电', '北方热电', '金普热电', '庄河环海']
const coalStdFallbackCurrent = Array(coalStdFallbackCategories.length).fill(0)
const coalStdFallbackPeer = Array(coalStdFallbackCategories.length).fill(0)
const coalStdPhaseOptions = [
  {
    value: 'daily',
    label: '本期 / 同期',
    badge: '当日',
    currentKey: '本期',
    peerKey: '同期',
    currentLabel: '本期',
    peerLabel: '同期',
  },
  {
    value: 'monthly',
    label: '本月累计 / 同期月累计',
    badge: '本月累计',
    currentKey: '本月累计',
    peerKey: '同期月累计',
    currentLabel: '本月累计',
    peerLabel: '同期月累计',
  },
  {
    value: 'seasonal',
    label: '供暖期累计 / 同供暖期累计',
    badge: '供暖期累计',
    currentKey: '本供暖期累计',
    peerKey: '同供暖期累计',
    currentLabel: '本供暖期累计',
    peerLabel: '同供暖期累计',
  },
]
const coalStdPhaseMode = ref(coalStdPhaseOptions[0].value)
const selectedCoalStdPhase = computed(() => {
  return coalStdPhaseOptions.find((option) => option.value === coalStdPhaseMode.value) || coalStdPhaseOptions[0]
})
const complaintMetricOrder = ['当日省市平台投诉量', '当日省市平台服务投诉量', '当日净投诉量']
const complaintMetricTitleMap = {
  当日省市平台投诉量: '省市平台投诉量',
  当日省市平台服务投诉量: '省市平台服务投诉量',
  当日净投诉量: '净投诉量',
}
const complaintFallbackCompanies = ['集团汇总', '主城区', '金州热电', '北方热电', '金普热电', '庄河环海', '研究院']

const normalizeComplaintValue = (value) => {
  const normalized = normalizeMetricValue(value)
  if (!Number.isFinite(normalized)) return null
  return Math.round(normalized)
}

const marginSection = computed(() => {
  const section = resolveSection('2', '2.边际利润')
  return section && typeof section === 'object' ? section : {}
})

const marginCurrent = computed(() => {
  const bucket = marginSection.value?.['本期']
  return bucket && typeof bucket === 'object' ? bucket : {}
})

const marginPeer = computed(() => {
  const bucket = marginSection.value?.['同期']
  return bucket && typeof bucket === 'object' ? bucket : {}
})

const marginOrganizations = computed(() => {
  const currentKeys = Object.keys(marginCurrent.value || {})
  if (currentKeys.length) {
    return currentKeys
  }
  return Object.keys(marginPeer.value || {})
})

const marginSeries = computed(() => {
  const orgs = marginOrganizations.value
  return orgs.map((org) => {
    const current = marginCurrent.value?.[org] || {}
    const peer = marginPeer.value?.[org] || {}
    return {
      org,
      direct: normalizeMetricValue(current['直接收入']),
      coal: normalizeMetricValue(current['煤成本']),
      purchaseHeat: normalizeMetricValue(current['外购热成本']),
      utilities: normalizeMetricValue(current['水、电及辅材成本']),
      margin: normalizeMetricValue(current['边际利润']),
      marginCmpCoal: normalizeMetricValue(current['可比煤价边际利润']),
      peerMarginCmpCoal: normalizeMetricValue(peer['可比煤价边际利润']),
    }
  })
})

const incomeSection = computed(() => {
  const section = resolveSection('3', '3.集团汇总收入明细', '3.集团全口径收入明细')
  return section && typeof section === 'object' ? section : {}
})

const incomeCurrent = computed(() => {
  const bucket = incomeSection.value?.['本期']
  return bucket && typeof bucket === 'object' ? bucket : {}
})

const incomePeer = computed(() => {
  const bucket = incomeSection.value?.['同期']
  return bucket && typeof bucket === 'object' ? bucket : {}
})

const incomeSeries = computed(() => {
  const categories = []
  const seen = new Set()
  const currentEntries = incomeCurrent.value
  const peerEntries = incomePeer.value
  if (currentEntries && typeof currentEntries === 'object') {
    for (const key of Object.keys(currentEntries)) {
      if (!seen.has(key)) {
        seen.add(key)
        categories.push(key)
      }
    }
  }
  if (peerEntries && typeof peerEntries === 'object') {
    for (const key of Object.keys(peerEntries)) {
      if (!seen.has(key)) {
        seen.add(key)
        categories.push(key)
      }
    }
  }
  const currentValues = categories.map((label) => normalizeMetricValue(currentEntries?.[label]))
  const peerValues = categories.map((label) => normalizeMetricValue(peerEntries?.[label]))
  return {
    categories,
    current: currentValues,
    peer: peerValues,
  }
})

const complaintSection = computed(() => {
  const section = resolveSection('6', '6.当日省市平台服务投诉量')
  return section && typeof section === 'object' ? section : {}
})

const complaintUnit = computed(() => {
  const unit = complaintSection.value?.['计量单位']
  if (typeof unit === 'string' && unit.trim()) {
    return unit.trim()
  }
  return '件'
})

const complaintMetricKeys = computed(() => {
  const section = complaintSection.value || {}
  const metaKeys = new Set(['数据来源', '查询结构', '计量单位'])
  const ordered = []
  complaintMetricOrder.forEach((metric) => {
    if (Object.prototype.hasOwnProperty.call(section, metric)) {
      ordered.push(metric)
    }
  })
  for (const key of Object.keys(section)) {
    if (metaKeys.has(key) || ordered.includes(key)) continue
    ordered.push(key)
  }
  return ordered.length ? ordered : complaintMetricOrder
})

const complaintBuckets = computed(() => {
  const section = complaintSection.value || {}
  const buckets = {}
  complaintMetricKeys.value.forEach((metric) => {
    const bucket = section[metric]
    if (bucket && typeof bucket === 'object') {
      buckets[metric] = bucket
    }
  })
  return buckets
})

const complaintCompanies = computed(() => {
  const list = []
  const seen = new Set()
  const buckets = complaintBuckets.value
  const phases = ['本期', '同期']
  complaintMetricKeys.value.forEach((metric) => {
    const container = buckets[metric]
    if (!container || typeof container !== 'object') return
    phases.forEach((phase) => {
      const companyBucket = container[phase]
      if (!companyBucket || typeof companyBucket !== 'object') return
      Object.keys(companyBucket).forEach((company) => {
        if (!seen.has(company)) {
          seen.add(company)
          list.push(company)
        }
      })
    })
  })
  return list.length ? list : complaintFallbackCompanies
})

const complaintColumns = computed(() => {
  const columns = ['单位']
  const regex = /(.+)(（.+）)/ // Splits "Metric（unit）" into ["Metric", "（unit）"]
  complaintMetricKeys.value.forEach((metric) => {
    const displayMetric = getDisplayLabel(metric)
    const currentHeader = `${displayMetric}（本期）`
    const peerHeader = `${displayMetric}（同期）`
    const currentMatch = currentHeader.match(regex)
    const peerMatch = peerHeader.match(regex)

    if (currentMatch) {
      columns.push([currentMatch[1], currentMatch[2]])
    } else {
      columns.push(currentHeader)
    }

    if (peerMatch) {
      columns.push([peerMatch[1], peerMatch[2]])
    } else {
      columns.push(peerHeader)
    }
  })
  return columns
})

const complaintTableData = computed(() => {
  const buckets = complaintBuckets.value
  const phases = ['本期', '同期']
  return complaintCompanies.value.map((company) => {
    const row = [company]
    complaintMetricKeys.value.forEach((metric) => {
      phases.forEach((phase) => {
        const value = normalizeComplaintValue(buckets[metric]?.[phase]?.[company])
        row.push(Number.isFinite(value) ? value : '')
      })
    })
    return row
  })
})

const buildComplaintHeadlineByMetric = (metricKey) => {
  if (!metricKey) {
    return buildCumulativeHeadline(null, null, {
      digits: 0,
      deltaDigits: 0,
      unit: '件',
    })
  }
  const buckets = complaintBuckets.value || {}
  const preferredCompanies = ['集团汇总', '主城区', ...complaintCompanies.value]
  const pickValue = (bucket) => {
    if (!bucket || typeof bucket !== 'object') return null
    for (const company of preferredCompanies) {
      const value = normalizeComplaintValue(bucket[company])
      if (Number.isFinite(value)) {
        return value
      }
    }
    for (const key of Object.keys(bucket)) {
      const value = normalizeComplaintValue(bucket[key])
      if (Number.isFinite(value)) {
        return value
      }
    }
    return null
  }

  const main = pickValue(buckets[metricKey]?.['本期'])
  const peer = pickValue(buckets[metricKey]?.['同期'])

  return buildCumulativeHeadline(main, peer, {
    digits: 0,
    deltaDigits: 0,
    unit: '件',
  })
}

const coalStockSection = computed(() => {
  const section = resolveSection('7', '7.煤炭库存明细')
  return section && typeof section === 'object' ? section : {}
})

const coalStockSeries = computed(() => {
  const section = coalStockSection.value
  const metaKeys = new Set(['数据来源', '查询结构', '根指标', '计量单位', '预计可烧天数'])
  const companies = []
  const stacks = []
  const seenStacks = new Set()

  Object.entries(section).forEach(([company, storageMap]) => {
    if (metaKeys.has(company)) return
    if (!storageMap || typeof storageMap !== 'object') return
    companies.push(company)
    Object.keys(storageMap).forEach((storage) => {
      const storageName = String(storage || '').trim()
      if (!storageName || seenStacks.has(storageName)) return
      seenStacks.add(storageName)
      stacks.push(storageName)
    })
  })

  const stacksToUse = stacks.length ? stacks : coalStockFallbackStacks
  const companiesToUse = companies.length ? companies : coalStockFallbackCompanies
  const matrix = stacksToUse.map((stack, stackIndex) => {
    const fallbackRow =
      coalStockFallbackMatrix[stackIndex] ?? companiesToUse.map(() => 0)
    return companiesToUse.map((company, companyIndex) => {
      if (!companies.length) {
        const fallbackValue = Array.isArray(fallbackRow) ? fallbackRow[companyIndex] : 0
        return Number(fallbackValue) || 0
      }
      const raw = section?.[company]?.[stack]
      const numeric = normalizeMetricValue(raw)
      if (Number.isFinite(numeric)) {
        return Number(numeric)
      }
      const fallbackValue = Array.isArray(fallbackRow) ? fallbackRow[companyIndex] : 0
      return Number(fallbackValue) || 0
    })
  })
  const totals = companiesToUse.map((_, companyIndex) =>
    matrix.reduce((sum, stackRow) => {
      const value = stackRow?.[companyIndex]
      return sum + (Number.isFinite(value) ? Number(value) : 0)
    }, 0),
  )

  return { companies: companiesToUse, stacks: stacksToUse, matrix, totals }
})

const coalStockColumns = computed(() => {
  const stacks = coalStockSeries.value.stacks || coalStockFallbackStacks
  const baseColumns = ['单位', ...stacks, '合计']
  return isExcludeScope.value ? [...baseColumns, '预计可烧天数'] : baseColumns
})

const formatWithThousands = (value, fractionDigits = 0) => {
  if (!Number.isFinite(value)) return ''
  return Number(value).toLocaleString('zh-CN', {
    minimumFractionDigits: fractionDigits,
    maximumFractionDigits: fractionDigits,
  })
}

const coalBurnDaysMeta = computed(() => {
  const meta = coalStockSection.value?.['预计可烧天数']
  return meta && typeof meta === 'object' ? meta : null
})

const COAL_BURN_DAYS_PLANTS = new Set(['北海热电厂', '香海热电厂'])

const buildCoalBurnDaysCell = (company) => {
  const companyName = String(company || '').trim()
  if (!COAL_BURN_DAYS_PLANTS.has(companyName)) {
    return '-'
  }
  const meta = coalBurnDaysMeta.value
  const detail = meta?.['单位明细']?.[companyName]
  if (!detail || typeof detail !== 'object') {
    return '-'
  }
  const plantDays = normalizeMetricValue(detail.plant_days)
  const withPortDays = normalizeMetricValue(detail.with_port_days)
  if (!Number.isFinite(plantDays) && !Number.isFinite(withPortDays)) {
    return '-'
  }
  const plantText = Number.isFinite(plantDays) ? String(Math.round(plantDays)) : '-'
  const withPortText = Number.isFinite(withPortDays) ? String(Math.round(withPortDays)) : '-'
  const sameDays =
    Number.isFinite(plantDays) &&
    Number.isFinite(withPortDays) &&
    Math.round(plantDays) === Math.round(withPortDays)
  const text = sameDays ? `厂内${plantText}天` : `厂内${plantText}天/含港口${withPortText}天`

  const rangeArr = Array.isArray(meta?.['窗口起止']) ? meta['窗口起止'] : []
  const rangeText =
    rangeArr.length === 2
      ? `${String(rangeArr[0]).slice(5)}~${String(rangeArr[1]).slice(5)}`
      : ''
  const windowDays = Number.isFinite(Number(meta?.['测算窗口天数']))
    ? Number(meta['测算窗口天数'])
    : 5
  const validDays = normalizeMetricValue(detail.valid_days)
  const avgCoal = normalizeMetricValue(detail.avg_daily_raw_coal)
  const plantStock = normalizeMetricValue(detail.plant_stock)
  const withPortStock = normalizeMetricValue(detail.with_port_stock)
  const plantExact = normalizeMetricValue(detail.plant_days_exact)
  const withPortExact = normalizeMetricValue(detail.with_port_days_exact)

  const parts = []
  if (rangeText) {
    const validText = Number.isFinite(validDays) ? `，有效${validDays}/${windowDays}天` : ''
    parts.push(`前${windowDays}日(${rangeText}${validText})`)
  }
  if (Number.isFinite(avgCoal)) {
    parts.push(`日均原煤耗量 ${formatWithThousands(avgCoal, 0)} 吨`)
  }
  const stockParts = []
  if (Number.isFinite(plantStock)) {
    const exactSuffix = Number.isFinite(plantExact) ? `（约${plantExact.toFixed(1)}天）` : ''
    stockParts.push(`厂内存煤 ${formatWithThousands(plantStock, 0)} 吨${exactSuffix}`)
  }
  if (Number.isFinite(withPortStock)) {
    const exactSuffix = Number.isFinite(withPortExact) ? `（约${withPortExact.toFixed(1)}天）` : ''
    stockParts.push(`厂内+港口 ${formatWithThousands(withPortStock, 0)} 吨${exactSuffix}`)
  }
  if (stockParts.length) {
    parts.push(`${stockParts.join('，')}（不含在途）`)
  }

  return {
    type: 'text-hint',
    text,
    title: parts.join('；'),
    className: 'coal-burn-days-cell',
  }
}

const coalStockTableData = computed(() => {
  const { companies, stacks, matrix, totals } = coalStockSeries.value
  return companies.map((company, rowIndex) => {
    let total = 0
    const stackValues = stacks.map((_, stackIndex) => {
      const raw =
        Array.isArray(matrix?.[stackIndex]) && Number.isFinite(matrix[stackIndex][rowIndex])
          ? Number(matrix[stackIndex][rowIndex])
          : Number.NaN
      if (Number.isFinite(raw)) {
        total += raw
        return raw
      }
      return null
    })
    const formattedStacks = stackValues.map((value) =>
      value === null ? '' : formatWithThousands(value, 0),
    )
    const totalFormatted = Number.isFinite(totals?.[rowIndex])
      ? formatWithThousands(totals[rowIndex], 0)
      : Number.isFinite(total)
        ? formatWithThousands(total, 0)
        : ''
    const baseRow = [company, ...formattedStacks, totalFormatted]
    return isExcludeScope.value ? [...baseRow, buildCoalBurnDaysCell(company)] : baseRow
  })
})

const deviceStatusSection = computed(() => {
  const section = resolveSection('11', '11.各单位运行设备数量明细表')
  return section && typeof section === 'object' ? section : {}
})

const deviceStatusMeta = computed(() => {
  const section = deviceStatusSection.value
  const fallbackOrgs = ['北海热电厂', '香海热电厂', '金州热电', '北方热电', '金普热电', '庄河环海', '研究院']

  const rawOrgs = Array.isArray(section?.['单位']) ? section['单位'] : fallbackOrgs
  // 不含北部三家单位模式下，运行设备明细表一并剔除庄河环海主体。
  const orgs = isExcludeScope.value
    ? rawOrgs.filter((org) => String(org).trim() !== '庄河环海')
    : rawOrgs
  const currentData = section?.['本期数据'] || {}
  const peerData = section?.['同期数据'] || {}

  return { orgs, currentData, peerData }
})

// Define logical groups for display
const deviceGroups = [
  {
    title: '炉机组态',
    metrics: [
      { key: '运行汽炉数', label: '炉', color: '#f97316' },
      { key: '运行汽轮机数', label: '机', color: '#3b82f6' },
    ]
  },
  {
    title: '调峰水炉',
    metrics: [
      { key: '运行水炉数', label: '水', color: '#06b6d4' },
    ]
  },
  {
    title: '燃煤锅炉',
    metrics: [
      { key: '运行燃煤锅炉房锅炉数', label: '煤', color: '#8b5cf6' },
    ]
  },
  {
    title: '电锅炉',
    metrics: [
      { key: '运行电锅炉数', label: '电', color: '#10b981' },
    ]
  }
]

// 不含北部三家单位模式下，运行设备明细表不展示“燃煤锅炉”字段。
const visibleDeviceGroups = computed(() => {
  return isExcludeScope.value
    ? deviceGroups.filter((g) => g.title !== '燃煤锅炉')
    : deviceGroups
})

const deviceStatusColumns = computed(() => {
  return ['单位', ...visibleDeviceGroups.value.map(g => g.title)]
})

const deviceStatusTableData = computed(() => {
  const { orgs, currentData, peerData } = deviceStatusMeta.value

  return orgs.map((org) => {
    const row = [org]
    
    visibleDeviceGroups.value.forEach(group => {
      const items = group.metrics.map(m => {
        const currentVal = normalizeMetricValue(currentData[org]?.[m.key])
        const peerVal = normalizeMetricValue(peerData[org]?.[m.key])
        return {
          label: m.label,
          color: m.color,
          current: Number.isFinite(currentVal) ? currentVal : 0,
          peer: Number.isFinite(peerVal) ? peerVal : 0,
        }
      })

      row.push({
        type: 'device-combo',
        items: items
      })
    })
    return row
  })
})

const dailyTrendExtraLabel = computed(() => {
  const leftUnit = dailyTrendSeries.value.leftUnit || '吨'
  const rightUnit = dailyTrendSeries.value.rightUnit || '℃'
  return `标煤耗量（${leftUnit}）｜平均气温（${rightUnit}）`
})

const dailyTrendCollapsed = ref(false)

const unitSection = computed(() => {
  const section = resolveSection('4', '4.供暖单耗')
  return section && typeof section === 'object' ? section : {}
})

const unitCurrent = computed(() => {
  const bucket = unitSection.value?.['本期']
  return bucket && typeof bucket === 'object' ? bucket : {}
})

const unitPeer = computed(() => {
  const bucket = unitSection.value?.['同期']
  return bucket && typeof bucket === 'object' ? bucket : {}
})

const unitMonthCurrent = computed(() => {
  const bucket = unitSection.value?.['本月累计']
  return bucket && typeof bucket === 'object' ? bucket : {}
})

const unitMonthPeer = computed(() => {
  const bucket = unitSection.value?.['同期月累计']
  return bucket && typeof bucket === 'object' ? bucket : {}
})

const unitSeasonCurrent = computed(() => {
  const bucket = unitSection.value?.['本供暖期累计']
  return bucket && typeof bucket === 'object' ? bucket : {}
})

const unitSeasonPeer = computed(() => {
  const bucket = unitSection.value?.['同供暖期累计']
  return bucket && typeof bucket === 'object' ? bucket : {}
})

const unitOrganizations = computed(() => {
  const categories = []
  const seen = new Set()
  const appendFromBucket = (bucket) => {
    if (!bucket || typeof bucket !== 'object') return
    for (const key of Object.keys(bucket)) {
      if (key === '计量单位') continue
      if (!seen.has(key)) {
        seen.add(key)
        categories.push(key)
      }
    }
  }
  appendFromBucket(unitCurrent.value)
  appendFromBucket(unitPeer.value)
  appendFromBucket(unitMonthCurrent.value)
  appendFromBucket(unitMonthPeer.value)
  appendFromBucket(unitSeasonCurrent.value)
  appendFromBucket(unitSeasonPeer.value)
  return categories
})

const unitPhaseOptions = [
  { value: 'current', label: '本期 / 同期' },
  { value: 'monthly', label: '本月累计 / 同期月累计' },
  { value: 'seasonal', label: '供暖期累计' },
]

const unitPhaseMode = ref(unitPhaseOptions[0].value)

const unitPhaseBuckets = computed(() => {
  if (unitPhaseMode.value === 'monthly') {
    return {
      current: unitMonthCurrent.value,
      peer: unitMonthPeer.value,
      legend: { current: '本月累计', peer: '同期月累计' },
    }
  }
  if (unitPhaseMode.value === 'seasonal') {
    return {
      current: unitSeasonCurrent.value,
      peer: unitSeasonPeer.value,
      legend: { current: '本供暖期累计', peer: '同供暖期累计' },
    }
  }
  return {
    current: unitCurrent.value,
    peer: unitPeer.value,
    legend: { current: '本期', peer: '同期' },
  }
})

const shouldHideOrgForMetric = (metric, org) =>
  metric === '供暖电单耗' && org === '研究院'

const sanitizeUnitMatrix = (matrix, categories, metrics) => {
  metrics.forEach((metric, metricIdx) => {
    if (!Array.isArray(matrix?.[metricIdx])) return
    categories.forEach((org, orgIdx) => {
      if (shouldHideOrgForMetric(metric, org)) {
        matrix[metricIdx][orgIdx] = null
      }
    })
  })
}

const unitSeries = computed(() => {
  const categories = unitOrganizations.value
  const metrics = unitMetrics
  const phase = unitPhaseBuckets.value
  const currentEntries = phase.current || {}
  const peerEntries = phase.peer || {}
  const units = unitSection.value?.['计量单位']
  if (!categories.length) {
    const fallbackCategories = [...unitFallbackOrgs]
    const fallbackCurrent = [
      unitFallbackSeries.map((item) => roundOrNull(item.heat)),
      unitFallbackSeries.map((item) => roundOrNull(item.elec)),
      unitFallbackSeries.map((item) => roundOrNull(item.water)),
    ]
    const fallbackPeer = metrics.map(() => fallbackCategories.map(() => null))
    sanitizeUnitMatrix(fallbackCurrent, fallbackCategories, metrics)
    sanitizeUnitMatrix(fallbackPeer, fallbackCategories, metrics)
    return {
      categories: fallbackCategories,
      metrics,
      current: fallbackCurrent,
      peer: fallbackPeer,
      units: unitFallbackUnits,
      legend: phase.legend,
    }
  }
  const current = metrics.map((metric) =>
    categories.map((org) => roundOrNull(currentEntries?.[org]?.[metric])),
  )
  const peer = metrics.map((metric) =>
    categories.map((org) => roundOrNull(peerEntries?.[org]?.[metric])),
  )
  sanitizeUnitMatrix(current, categories, metrics)
  sanitizeUnitMatrix(peer, categories, metrics)
  return {
    categories,
    metrics,
    current,
    peer,
    units: units && typeof units === 'object' ? units : unitFallbackUnits,
    legend: phase.legend,
  }
})

const heatingCenterMetricKeys = ['供暖热单耗', '供暖电单耗', '供暖水单耗']
const heatingCenterMetaKeys = new Set(['数据来源', '查询结构', '计量单位'])

const heatingCenterSection = computed(() => {
  const section = resolveSection('8', '8.供热分中心单耗明细')
  return section && typeof section === 'object' ? section : {}
})

const heatingCenterPhaseOptions = [
  { value: 'daily', label: '本期', bucketKey: '本期' },
  { value: 'monthly', label: '本月累计', bucketKey: '本月累计' },
  { value: 'seasonal', label: '供暖期累计', bucketKey: '本供暖期累计' },
]

const heatingCenterPhaseMode = ref(heatingCenterPhaseOptions[0].value)

const heatingCenterPhaseSelection = computed(() => {
  return heatingCenterPhaseOptions.find((option) => option.value === heatingCenterPhaseMode.value) || heatingCenterPhaseOptions[0]
})

const resolveHeatingCenterBucket = (key) => {
  if (!key) return null
  const bucket = heatingCenterSection.value?.[key]
  return bucket && typeof bucket === 'object' ? bucket : null
}

const heatingCenterCurrentBucket = computed(() => {
  const selection = heatingCenterPhaseSelection.value
  return resolveHeatingCenterBucket(selection.bucketKey) || resolveHeatingCenterBucket('本期') || {}
})

const heatingCenterUnits = computed(() => {
  const rawUnits = heatingCenterSection.value?.['计量单位']
  if (rawUnits && typeof rawUnits === 'object') {
    return rawUnits
  }
  return {
    '供暖热单耗': 'GJ/万㎡',
    '供暖电单耗': 'kWh/万㎡',
    '供暖水单耗': '吨/万㎡',
  }
})

const heatingCenterCenters = computed(() => {
  const bucket = heatingCenterCurrentBucket.value
  const centers = []
  for (const [name, payload] of Object.entries(bucket || {})) {
    if (heatingCenterMetaKeys.has(name)) continue
    if (!payload || typeof payload !== 'object') continue
    const metrics = {}
    let hasValue = false
    heatingCenterMetricKeys.forEach((metric) => {
      const normalized = normalizeMetricValue(payload?.[metric])
      if (Number.isFinite(normalized)) {
        metrics[metric] = Number(normalized)
        hasValue = true
      } else {
        metrics[metric] = null
      }
    })
    if (hasValue) {
      centers.push({ name, metrics })
    }
  }
  return centers
})

const selectHeatingCenterPhase = (value) => {
  if (typeof value !== 'string') return
  if (heatingCenterPhaseMode.value === value) return
  heatingCenterPhaseMode.value = value
}

const heatingCenterMetricOptions = computed(() => {
  const units = heatingCenterUnits.value || {}
  return heatingCenterMetricKeys.map((metric) => ({
    key: metric,
    label: metric,
    unit: units?.[metric] || '',
  }))
})

const heatingCenterMetric = ref(heatingCenterMetricKeys[0])

watch(
  heatingCenterMetricOptions,
  (options) => {
    if (!options.length) {
      heatingCenterMetric.value = ''
      return
    }
    if (!options.some((option) => option.key === heatingCenterMetric.value)) {
      heatingCenterMetric.value = options[0].key
    }
  },
  { immediate: true },
)

const heatingCenterData = computed(() => {
  const centers = heatingCenterCenters.value
  const metric = heatingCenterMetric.value
  const units = heatingCenterUnits.value || {}
  const phaseLabel = heatingCenterPhaseSelection.value?.label || ''
  if (!metric || !centers.length) {
    return { metric, unit: units?.[metric] || '', list: [], average: null, phaseLabel }
  }
  const sorted = [...centers].sort((a, b) => {
    const av = a.metrics?.[metric]
    const bv = b.metrics?.[metric]
    if (!Number.isFinite(av) && !Number.isFinite(bv)) return 0
    if (!Number.isFinite(av)) return 1
    if (!Number.isFinite(bv)) return -1
    return av - bv
  })
  const enriched = sorted.map((item, index) => ({
    name: item.name,
    rank: index + 1,
    metrics: item.metrics,
    metricValue: item.metrics?.[metric],
  }))
  const validValues = enriched
    .map((item) => item.metricValue)
    .filter((value) => Number.isFinite(value))
  const average =
    validValues.length > 0
      ? validValues.reduce((sum, value) => sum + Number(value), 0) / validValues.length
      : null
  return {
    metric,
    unit: units?.[metric] || '',
    list: enriched,
    average,
    units,
    phaseLabel,
  }
})

const heatingCenterOpt = computed(() => useHeatingCenterOption(heatingCenterData.value))

const heatingCenterTableColumns = computed(() => {
  const units = heatingCenterUnits.value || {}
  const withUnit = (metric) => {
    const unit = units?.[metric]
    return unit ? [metric, `（${unit}）`] : metric
  }
  return ['排名', '中心', withUnit('供暖热单耗'), withUnit('供暖电单耗'), withUnit('供暖水单耗')]
})

const formatMetricDisplay = (value, digits = 2) => {
  if (!Number.isFinite(value)) return '—'
  return Number(value).toLocaleString('zh-CN', {
    minimumFractionDigits: digits,
    maximumFractionDigits: digits,
  })
}

const heatingCenterTableData = computed(() => {
  const list = heatingCenterData.value.list || []
  return list.map((item) => {
    const row = [
      String(item.rank),
      item.name,
      formatMetricDisplay(item.metrics?.['供暖热单耗']),
      formatMetricDisplay(item.metrics?.['供暖电单耗']),
      formatMetricDisplay(item.metrics?.['供暖水单耗']),
    ]
    return {
      key: `${item.rank}-${item.name}`,
      value: row,
      meta: {
        highlight: item.rank === 1,
      },
    }
  })
})

const heatingCenterExtraLabel = computed(() => {
  const unit = heatingCenterData.value.unit
  const phaseLabel = heatingCenterData.value.phaseLabel
  if (unit && phaseLabel) {
    return `单位：${unit} · ${phaseLabel}`
  }
  return unit ? `单位：${unit}` : ''
})

const selectHeatingCenterMetric = (metric) => {
  if (metric && heatingCenterMetric.value !== metric) {
    heatingCenterMetric.value = metric
  }
}

const coalStdSection = computed(() => {
  const section = resolveSection('5', '5.标煤耗量', '5.标煤耗量汇总(张屯)')
  return section && typeof section === 'object' ? section : {}
})

const getCoalStdBucket = (key) => {
  if (!key) return {}
  const bucket = coalStdSection.value?.[key]
  return bucket && typeof bucket === 'object' ? bucket : {}
}

const selectCoalStdPhase = (value) => {
  if (typeof value !== 'string') return
  if (coalStdPhaseMode.value === value) return
  coalStdPhaseMode.value = value
}

const coalStdSeries = computed(() => {
  const phase = selectedCoalStdPhase.value
  const categories = []
  const seen = new Set()
  const currentEntries = getCoalStdBucket(phase.currentKey)
  const peerEntries = getCoalStdBucket(phase.peerKey)
  if (currentEntries && typeof currentEntries === 'object') {
    for (const key of Object.keys(currentEntries)) {
      if (!seen.has(key)) {
        seen.add(key)
        categories.push(key)
      }
    }
  }
  if (peerEntries && typeof peerEntries === 'object') {
    for (const key of Object.keys(peerEntries)) {
      if (!seen.has(key)) {
        seen.add(key)
        categories.push(key)
      }
    }
  }
  if (!categories.length) {
    return {
      categories: coalStdFallbackCategories,
      current: coalStdFallbackCurrent,
      peer: coalStdFallbackPeer,
    }
  }
  const orderedCategories =
    isExcludeScope.value && (seen.has('北海热电厂') || seen.has('香海热电厂'))
      ? ['集团汇总', '北海热电厂', '香海热电厂'].filter((org) => seen.has(org))
      : categories
  const current = orderedCategories.map((org) => roundOrNull(currentEntries?.[org], 2) ?? 0)
  const peer = orderedCategories.map((org) => roundOrNull(peerEntries?.[org], 2) ?? 0)
  return { categories: orderedCategories, current, peer }
})
const coalStdColumns = computed(() => {
  const phase = selectedCoalStdPhase.value
  const currentLabel = phase.currentLabel || phase.currentKey || '本期'
  const peerLabel = phase.peerLabel || phase.peerKey || '同期'
  return ['单位', currentLabel, peerLabel, '差值']
})
const coalStdExtraLabel = computed(() => {
  const phase = selectedCoalStdPhase.value
  const badge = phase.badge || phase.label
  return badge ? `单位：吨标煤 · ${badge}` : '单位：吨标煤'
})

const dailyTrendSection = computed(() => {
  const section = resolveSection('10', '10.每日对比趋势')
  return section && typeof section === 'object' ? section : {}
})

const DAILY_TREND_DEFAULT_WINDOW = 15
const DAILY_TREND_MIN_WINDOW = 5
const dailyTrendStartIndex = ref(null)
const dailyTrendWindowSize = ref(DAILY_TREND_DEFAULT_WINDOW)

// 深度监听业务日期变化：只要日期切换，立即强制重置滑动窗口和视口，根除脏索引残留
watch(
  () => [effectiveBizDate.value, pushDateValue.value],
  () => {
    dailyTrendStartIndex.value = null
    dailyTrendWindowSize.value = DAILY_TREND_DEFAULT_WINDOW
  },
)

const normalizeTrendBucket = (bucket, units) => {
  if (!bucket || typeof bucket !== 'object' || Array.isArray(bucket)) {
    return { labels: [], series: [] }
  }
  const labels = Array.isArray(bucket.labels) ? bucket.labels : []
  const rawSeries = Array.isArray(bucket.series) ? bucket.series : []
  const normalized = rawSeries
    .map((item) => {
      const key = typeof item?.key === 'string' ? item.key : ''
      if (!key) return null
      const axis = item?.axis === 'right' ? 'right' : 'left'
      const unit = typeof item?.unit === 'string' && item.unit ? item.unit : pickUnitByLabel(units, key, axis === 'right' ? '℃' : '')
      const values = Array.isArray(item?.values) ? item.values : labels.map(() => null)
      return { key, axis, unit, values }
    })
    .filter(Boolean)
  return { labels, series: normalized }
}

const dailyTrendSeries = computed(() => {
  const section = dailyTrendSection.value
  const units = (section && typeof section['计量单位'] === 'object') ? section['计量单位'] : {}
  const currentBucket = normalizeTrendBucket(section?.['本期'], units)
  const peerBucket = normalizeTrendBucket(section?.['同期'], units)
  const labels = currentBucket.labels.length ? currentBucket.labels : peerBucket.labels
  const peerSeries = peerBucket.series.map((item) => ({ ...item, phase: '同期' }))
  const currentSeries = currentBucket.series.map((item) => ({ ...item, phase: '本期' }))
  return {
    labels,
    current: currentSeries,
    peer: peerSeries,
    units,
    leftUnit: pickUnitByLabel(units, '标煤耗量', pickUnitByLabel(units, '标煤耗量汇总(张屯)', '吨')),
    rightUnit: pickUnitByLabel(units, '平均气温', '℃'),
  }
})

watch(
  () => dailyTrendSeries.value.labels.length,
  (length) => {
    if (!length) {
      dailyTrendStartIndex.value = null
      dailyTrendWindowSize.value = DAILY_TREND_DEFAULT_WINDOW
      return
    }
    const requested = Math.max(DAILY_TREND_MIN_WINDOW, Number(dailyTrendWindowSize.value) || DAILY_TREND_DEFAULT_WINDOW)
    const size = Math.min(requested, length)
    dailyTrendWindowSize.value = size
    const maxStart = Math.max(length - size, 0)
    const start = dailyTrendStartIndex.value
    if (typeof start !== 'number' || Number.isNaN(start)) {
      dailyTrendStartIndex.value = maxStart
      return
    }
    if (start > maxStart) {
      dailyTrendStartIndex.value = maxStart
    }
  },
)

const dailyTrendWindowMeta = computed(() => {
  const labels = dailyTrendSeries.value.labels || []
  const total = labels.length
  if (!total) {
    return {
      size: 0,
      startLabel: '',
      endLabel: '',
      maxStart: 0,
      startIndex: 0,
      endIndex: 0,
    }
  }
  const requestedSize = Math.max(DAILY_TREND_MIN_WINDOW, Number(dailyTrendWindowSize.value) || DAILY_TREND_DEFAULT_WINDOW)
  const size = Math.min(requestedSize, total)
  const maxStart = Math.max(total - size, 0)
  const rawStart = dailyTrendStartIndex.value
  const start =
    typeof rawStart === 'number' && !Number.isNaN(rawStart)
      ? clamp(Math.round(rawStart), 0, maxStart)
      : maxStart
  const end = Math.min(start + size - 1, total - 1)
  return {
    size,
    startLabel: labels[start] || '',
    endLabel: labels[end] || '',
    maxStart,
    startIndex: start,
    endIndex: end,
  }
})

const dailyTrendWindowRangeLabel = computed(() => {
  if (!dailyTrendWindowMeta.value.size) return '暂无数据'
  const startLabel = dailyTrendWindowMeta.value.startLabel || '—'
  const endLabel = dailyTrendWindowMeta.value.endLabel || '—'
  return `${startLabel} ~ ${endLabel}`
})

const resetDailyTrendWindow = () => {
  const labels = dailyTrendSeries.value.labels || []
  dailyTrendWindowSize.value = DAILY_TREND_DEFAULT_WINDOW
  if (!labels.length) {
    dailyTrendStartIndex.value = null
    return
  }
  dailyTrendStartIndex.value = Math.max(labels.length - DAILY_TREND_DEFAULT_WINDOW, 0)
}

const dailyTrendDataZoom = computed(() => {
  const labels = dailyTrendSeries.value.labels || []
  if (!labels.length) return []
  const meta = dailyTrendWindowMeta.value
  if (!meta.size) return []
  const span = meta.size
  const showSlider = labels.length > span
  const slider = {
    type: 'slider',
    show: showSlider,
    xAxisIndex: 0,
    startValue: meta.startIndex,
    endValue: meta.endIndex,
    height: 24,
    bottom: 8,
    brushSelect: false,
    handleSize: 16,
    borderColor: '#cbd5e1',
    fillerColor: 'rgba(37, 99, 235, 0.12)',
    textStyle: { color: '#64748b', fontSize: 11 },
  }
  const inside = {
    type: 'inside',
    xAxisIndex: 0,
    startValue: meta.startIndex,
    endValue: meta.endIndex,
    zoomLock: false,
    minSpan: labels.length > 0 ? (DAILY_TREND_MIN_WINDOW / labels.length) * 100 : undefined,
  }
  return [slider, inside]
})

const handleDailyTrendZoom = (event) => {
  const payload =
    Array.isArray(event?.batch) && event.batch.length
      ? event.batch[0]
      : event
  if (!payload) return
  const labels = dailyTrendSeries.value.labels || []
  if (!labels.length) return
  const total = labels.length
  const resolveValueIndex = (value, percentField, fallbackIndex) => {
    if (value != null) {
      if (typeof value === 'number') {
        return clamp(Math.round(value), 0, total - 1)
      }
      const idx = labels.indexOf(value)
      if (idx !== -1) return idx
    }
    if (typeof payload[percentField] === 'number') {
      const percent = clamp(payload[percentField], 0, 100) / 100
      return clamp(Math.round(percent * (total - 1)), 0, total - 1)
    }
    return clamp(fallbackIndex, 0, total - 1)
  }

  const currentSize = Math.max(
    DAILY_TREND_MIN_WINDOW,
    Number(dailyTrendWindowSize.value) || DAILY_TREND_DEFAULT_WINDOW,
  )
  const startIdx = resolveValueIndex(
    payload.startValue,
    'start',
    dailyTrendStartIndex.value ?? total - currentSize,
  )
  const endIdx = resolveValueIndex(
    payload.endValue,
    'end',
    startIdx + currentSize - 1,
  )
  const normalizedStart = Math.min(startIdx, endIdx)
  const normalizedEnd = Math.max(startIdx, endIdx)
  const size = clamp(normalizedEnd - normalizedStart + 1, DAILY_TREND_MIN_WINDOW, total)
  const maxStart = Math.max(total - size, 0)
  const nextStart = clamp(normalizedStart, 0, maxStart)
  dailyTrendStartIndex.value = nextStart
  dailyTrendWindowSize.value = size
}

const dailyTrendChartEvents = { dataZoom: handleDailyTrendZoom }

// --- 模拟数据（后续可替换为后端数据源） ---

const coalStockFallbackStacks = ['厂内存煤', '港口存煤', '在途煤炭']
const coalStockFallbackCompanies = ['集团汇总', '主城区', '金州热电', '北方热电', '金普热电', '庄河环海']
const coalStockFallbackMatrix = coalStockFallbackStacks.map(() =>
  coalStockFallbackCompanies.map(() => 0),
)

// --- 图表配置构造 ---

const cacheJob = reactive({
  status: 'idle',
  total: 0,
  processed: 0,
  currentLabel: '',
  error: '',
})
let cacheJobPoller = null
const cacheLogVisible = ref(false)
const cacheLogs = reactive([])
const cacheWorkerGroups = reactive([])
const logContentRef = ref(null)

const formatCacheWorkerStatus = (status) => {
  if (status === 'running') return '进行中'
  if (status === 'completed') return '已完成'
  if (status === 'failed') return '失败'
  if (status === 'aborted') return '已中止'
  return '待执行'
}
const getCacheWorkerOrder = (status) => {
  if (status === 'running') return 0
  if (status === 'failed') return 1
  if (status === 'aborted') return 2
  if (status === 'pending') return 3
  if (status === 'completed') return 4
  return 5
}

const updateCacheJob = (job = {}) => {
  cacheJob.status = job.status || 'idle'
  cacheJob.total = job.total ?? 0
  cacheJob.processed = job.processed ?? 0
  cacheJob.currentLabel = job.current_label || ''
  cacheJob.error = job.error || ''

  const nextLogs = Array.isArray(job.logs) ? job.logs : []
  cacheLogs.splice(0, cacheLogs.length, ...nextLogs.map((entry) => ({
    time: entry?.time || '',
    pid: entry?.pid ?? null,
    text: entry?.text || '',
    level: entry?.level || 'info',
  })))

  const workerGroups = Array.isArray(job.worker_groups) ? job.worker_groups : []
  const orderedWorkerGroups = workerGroups
    .map((group, index) => ({
      key: group?.key || '',
      label: group?.label || '未命名分块',
      status: group?.status || 'pending',
      message: group?.message || '',
      updatedAt: group?.updated_at || '',
      sectionsText: Array.isArray(group?.sections) ? group.sections.join(' / ') : '',
      originalIndex: index,
    }))
    .sort((a, b) => {
      const orderDiff = getCacheWorkerOrder(a.status) - getCacheWorkerOrder(b.status)
      if (orderDiff !== 0) return orderDiff
      return a.originalIndex - b.originalIndex
    })
    .map(({ originalIndex, ...group }) => group)
  cacheWorkerGroups.splice(0, cacheWorkerGroups.length, ...orderedWorkerGroups)

  if (cacheLogVisible.value && logContentRef.value) {
    nextTick(() => {
      if (logContentRef.value) {
        logContentRef.value.scrollTop = logContentRef.value.scrollHeight
      }
    })
  }
}

const stopCacheJobPolling = () => {
  if (cacheJobPoller) {
    clearInterval(cacheJobPoller)
    cacheJobPoller = null
  }
}

const startCacheJobPolling = () => {
  if (cacheJobPoller) return
  cacheJobPoller = setInterval(() => {
    pollCacheJobStatus()
  }, 1500)
}

const handleCacheJobSnapshot = (job) => {
  const previous = cacheJob.status
  updateCacheJob(job)
  if (previous === 'running' && job?.status !== 'running') {
    stopCacheJobPolling()
    handleManagedCacheChanged()
    if (job?.status === 'completed') {
      cacheActionMessage.value = '缓存发布完成'
    } else if (job?.status === 'failed') {
      cacheActionMessage.value = `缓存发布失败：${job?.error || '未知错误'}`
    } else if (job?.status === 'aborted') {
      cacheActionMessage.value = '缓存发布已停止'
    }
  }
}

const pollCacheJobStatus = async () => {
  try {
    const payload = await getCachePublishStatus(projectKey)
    if (payload?.job) {
      handleCacheJobSnapshot(payload.job)
    }
  } catch (err) {
    console.warn('[cache job] 状态获取失败', err)
  }
}

const bootstrapDashboard = async () => {
  if (dashboardBootstrapState.initialized) {
    return loadDashboardData(dashboardBootstrapState.targetDate || '')
  }
  dashboardBootstrapState.initialized = true
  try {
    const [dateResult, scopeResult] = await Promise.allSettled([
      getDashboardBizDate(projectKey),
      getUnitScopeConfig(projectKey),
    ])
    if (dashboardDisposed) return
    if (scopeResult.status === 'fulfilled' && scopeResult.value) {
      const mode = normalizeGlobalMode(scopeResult.value.mode)
      globalUnitScopeMode.value = mode
      globalUnitCutoffDate.value =
        typeof scopeResult.value.cutoff_date === 'string'
          ? scopeResult.value.cutoff_date.trim()
          : ''
      // 用户若在初始化期间已手动切换口径，保留用户选择。
      if (!northThreeScopeInitialized.value) {
        northThreeScope.value = defaultScopeForGlobalMode(mode)
        northThreeScopeInitialized.value = true
      }
    }

    const payload = dateResult.status === 'fulfilled' ? dateResult.value : null
    // 用户已在初始化请求期间选日时，保留用户选择。
    if (bizDateInput.value) return loadDashboardData(bizDateInput.value)
    const date =
      typeof payload?.set_biz_date === 'string' ? payload.set_biz_date.trim() : ''
    if (date) {
      defaultBizDate = date
      setBizDateInputSilently(date)
      dashboardBootstrapState.targetDate = date
      await loadDashboardData(date)
      return
    }
  } catch (err) {
    console.warn('[dashboard] 获取业务日期或口径配置失败', err)
  }
  await loadDashboardData()
}

// 仅响应用户显式点击切换口径，避免程序初始化赋值引发 Vue 异步 watch 双发与 Abort 竞态。
const handleNorthThreeScopeChange = (nextScope) => {
  const normalized = normalizeScopeValue(nextScope)
  const changed = northThreeScope.value !== normalized
  northThreeScopeInitialized.value = true
  northThreeScope.value = normalized
  if (!changed) return
  loadDashboardData(selectedShowDate.value || pushDateValue.value || '')
}

const useTempOption = (series, highlightDate) => {
  const highlightKey = normalizeDateKey(highlightDate)
  const highlightIndex =
    highlightKey && Array.isArray(series.labels)
      ? series.labels.findIndex((label) => normalizeDateKey(label) === highlightKey)
      : -1
  const highlightExists = highlightIndex !== -1
  const highlightLabel = highlightExists ? series.labels[highlightIndex] : ''
  const mainChartValue = highlightExists ? series.mainChart?.[highlightIndex] : null
  const peerChartValue = highlightExists ? series.peerChart?.[highlightIndex] : null
  const mainRawValue =
    highlightExists && Array.isArray(series.mainAverages)
      ? series.mainAverages[highlightIndex]
      : null
  const peerRawValue =
    highlightExists && Array.isArray(series.peerAverages)
      ? series.peerAverages[highlightIndex]
      : null

  const formatTempDisplay = (value) => {
    if (!Number.isFinite(value)) return '—'
    return Number(value.toFixed(1)).toString()
  }

  const mainValueVisible = highlightExists && shouldDisplayLabel(mainChartValue)
  const peerValueVisible = highlightExists && shouldDisplayLabel(peerChartValue)
  const comparable = mainValueVisible && peerValueVisible
  const mainAbovePeer = comparable
    ? mainChartValue >= peerChartValue
    : mainValueVisible
      ? true
      : false

  const mainLabelPlacement = mainAbovePeer ? 'top' : 'bottom'
  const peerLabelPlacement = mainAbovePeer ? 'bottom' : 'top'
  const resolveOffset = (position) => (position === 'top' ? [0, -4] : [0, 6])

  const buildTempLabel = (formatter, color, position) => ({
    show: true,
    formatter,
    position,
    distance: 10,
    color,
    fontWeight: 600,
    lineHeight: 18,
    offset: resolveOffset(position),
  })

  return {
    tooltip: { trigger: 'axis' },
    legend: { data: ['本期', '同期'], bottom: 0 },
    grid: { left: 40, right: 20, top: 40, bottom: 60 },
    xAxis: { type: 'category', data: series.labels },
    yAxis: { type: 'value' },
    series: [
      {
        name: '本期',
        type: 'line',
        smooth: true,
        data: series.mainChart,
        markLine: highlightExists
          ? {
              symbol: 'none',
              lineStyle: { type: 'dashed', color: '#f59e0b' },
              label: { show: false },
              data: [{ xAxis: highlightLabel }],
            }
          : undefined,
        markPoint:
          highlightExists && shouldDisplayLabel(mainRawValue) && mainValueVisible
            ? {
                symbol: 'circle',
                symbolSize: 10,
                itemStyle: { color: '#1d4ed8', borderColor: '#fff', borderWidth: 1 },
                labelLayout: { moveOverlap: 'shiftY' },
                label: buildTempLabel(
                  () => `本期 ${formatTempDisplay(mainRawValue)}`,
                  '#1d4ed8',
                  mainLabelPlacement,
                ),
                data: [
                  {
                    coord: [highlightLabel, mainChartValue],
                    value: mainChartValue,
                  },
                ],
              }
            : undefined,
      },
      {
        name: '同期',
        type: 'line',
        smooth: true,
        data: series.peerChart,
        markPoint:
          highlightExists && shouldDisplayLabel(peerRawValue) && peerValueVisible
            ? {
                symbol: 'diamond',
                symbolSize: 12,
                itemStyle: { color: '#f97316', borderColor: '#fff', borderWidth: 1 },
                labelLayout: { moveOverlap: 'shiftY' },
                label: buildTempLabel(
                  () => `同期 ${formatTempDisplay(peerRawValue)}`,
                  '#f97316',
                  peerLabelPlacement,
                ),
                data: [
                  {
                    coord: [highlightLabel, peerChartValue],
                    value: peerChartValue,
                  },
                ],
              }
            : undefined,
      },
    ],
  }
}

const useMarginOption = (seriesData) => {
  const series = Array.isArray(seriesData) ? seriesData : []
  const categories = series.map((item) => item.org)
  const compactBarMaxWidth = isExcludeScope.value ? 42 : undefined
  return {
    tooltip: { trigger: 'axis' },
    legend: { data: ['直接收入', '煤成本', '外购热成本', '水电辅材成本', '可比煤价边际利润'], bottom: 0 },
    grid: isExcludeScope.value
      ? { left: 44, right: 20, top: 38, bottom: 68 }
      : { left: 40, right: 20, top: 40, bottom: 80 },
    xAxis: isExcludeScope.value
      ? { type: 'category', data: categories, axisLabel: { interval: 0, rotate: 0, fontSize: 12 } }
      : { type: 'category', data: categories },
    yAxis: { type: 'value' },
    series: [
      { name: '直接收入', type: 'bar', stack: 'base', barMaxWidth: compactBarMaxWidth, data: series.map((item) => roundOrZero(item.direct)) },
      { name: '煤成本', type: 'bar', stack: 'base', barMaxWidth: compactBarMaxWidth, data: series.map((item) => -roundOrZero(item.coal)) },
      { name: '外购热成本', type: 'bar', stack: 'base', barMaxWidth: compactBarMaxWidth, data: series.map((item) => -roundOrZero(item.purchaseHeat)) },
      { name: '水电辅材成本', type: 'bar', stack: 'base', barMaxWidth: compactBarMaxWidth, data: series.map((item) => -roundOrZero(item.utilities)) },
      {
        name: '可比煤价边际利润',
        type: 'line',
        data: series.map((item) => roundOrZero(item.marginCmpCoal)),
        label: {
          show: true,
          formatter: ({ value }) => formatLabelNumber(value, 1),
          position: 'top',
          color: '#0f172a',
          borderRadius: 6,
          padding: [4, 6],
          backgroundColor: 'rgba(255, 255, 255, 0.75)',
        },
        itemStyle: { color: '#2563eb' },
        emphasis: { focus: 'series' },
      },
    ],
  }
}

const useIncomeCompareOption = (seriesData) => {
  const categories = Array.isArray(seriesData?.categories) ? seriesData.categories : []
  const current = Array.isArray(seriesData?.current) ? seriesData.current : []
  const peer = Array.isArray(seriesData?.peer) ? seriesData.peer : []

  const axisLabelFormatter = (label) => {
    if (typeof label !== 'string') return label
    if (label.length <= 6) return label
    return label.replace(/(.{6})/g, '$1\n')
  }

  const tooltipFormatter = (params) => {
    if (!params || !params.length) return ''
    const axisValue = params[0]?.axisValue || params[0]?.name
    const index = categories.indexOf(axisValue)
    if (index === -1) return ''
    const currentVal = current[index]
    const peerVal = peer[index]
    const lines = [`<strong>${axisValue}</strong>`]
    lines.push(`本期：${formatIncomeValue(currentVal)}`)
    lines.push(`同期：${formatIncomeValue(peerVal)}`)
    return lines.join('<br/>')
  }

  return {
    tooltip: {
      trigger: 'axis',
      axisPointer: { type: 'shadow' },
      formatter: tooltipFormatter,
    },
    legend: { data: ['本期', '同期'], bottom: 0 },
    grid: { left: 40, right: 20, top: 40, bottom: 90 },
    xAxis: {
      type: 'category',
      data: categories,
      axisTick: { alignWithLabel: true },
      axisLabel: {
        interval: 0,
        hideOverlap: false,
        formatter: axisLabelFormatter,
        fontSize: 13,
        lineHeight: 18,
        rotate: 30,
      },
    },
    yAxis: {
      type: 'value',
      axisLabel: {
        formatter: (value) => formatIncomeValue(value),
      },
      splitLine: { lineStyle: { type: 'dashed' } },
    },
    series: [
      {
        name: '本期',
        type: 'bar',
        barWidth: 26,
        data: current.map((value) => (Number.isFinite(value) ? value : 0)),
        itemStyle: { color: '#2563eb' },
        label: {
          show: true,
          position: 'top',
          distance: 6,
          formatter: ({ value }) => formatLabelNumber(value, 1),
          color: '#0f172a',
          borderRadius: 6,
          padding: [4, 6],
        },
        labelLayout: { moveOverlap: 'shiftY' },
        emphasis: {
          label: {
            show: true,
            distance: 8,
          },
        },
      },
      {
        name: '同期',
        type: 'bar',
        barWidth: 26,
        data: peer.map((value) => (Number.isFinite(value) ? value : 0)),
        itemStyle: {
          color: '#0ea5e9',
          decal: {
            symbol: 'rect',
            dashArrayX: [1, 0],
            dashArrayY: [4, 4],
            rotation: Math.PI / 4,
            color: 'rgba(14, 165, 233, 0.45)',
          },
        },
        label: {
          show: true,
          position: 'top',
          distance: 6,
          formatter: ({ value }) => formatLabelNumber(value, 1),
          color: '#0f172a',
          borderRadius: 6,
          padding: [4, 6],
        },
        labelLayout: { moveOverlap: 'shiftY' },
        emphasis: {
          label: {
            show: true,
            distance: 8,
          },
        },
      },
    ],
  }
}

const useUnitConsumptionOption = (seriesData, metricName, orientation = 'vertical') => {
  const categories =
    Array.isArray(seriesData?.categories) && seriesData.categories.length
      ? [...seriesData.categories]
      : [...UNIT_COMPANY_ORDER]
  const metrics = Array.isArray(seriesData?.metrics) ? seriesData.metrics : []
  const currentMatrix = Array.isArray(seriesData?.current) ? seriesData.current : []
  const peerMatrix = Array.isArray(seriesData?.peer) ? seriesData.peer : []
  const units = seriesData && typeof seriesData.units === 'object' ? seriesData.units : unitFallbackUnits
  const legendConfig =
    seriesData && typeof seriesData.legend === 'object'
      ? seriesData.legend
      : { current: '本期', peer: '同期' }
  const targetIndex = metrics.indexOf(metricName)
  const metricLabel = targetIndex >= 0 ? metricName : metricName
  const currentData =
    targetIndex >= 0 && Array.isArray(currentMatrix[targetIndex]) && currentMatrix[targetIndex].length
      ? currentMatrix[targetIndex].map((value) => (Number.isFinite(value) ? value : null))
      : unitFallbackMatrix[metricLabel] || categories.map(() => null)
  const peerData =
    targetIndex >= 0 && Array.isArray(peerMatrix[targetIndex]) && peerMatrix[targetIndex].length
      ? peerMatrix[targetIndex].map((value) => (Number.isFinite(value) ? value : null))
      : categories.map(() => null)

  const legendData = []
  const chartSeries = []
  const currentBarColor = '#2563eb'
  const peerBarColor = '#f97316'
  const peerDecalColor = 'rgba(249, 115, 22, 0.35)'

  const resolveItemValue = (item) => {
    if (!item) return Number.NaN
    if (typeof item.value === 'number') return item.value
    if (Array.isArray(item.value)) {
      const candidate = item.value[item.value.length - 1]
      return typeof candidate === 'number' ? candidate : Number.NaN
    }
    if (typeof item.data === 'number') return item.data
    return Number.NaN
  }

  const formatLabelValue = (params) => {
    const value = resolveItemValue(params)
    if (!shouldDisplayLabel(value)) return ''
    return Number(value).toFixed(2)
  }

  const tooltipFormatter = (params) => {
    if (!Array.isArray(params) || !params.length) return ''
    const axisLabel = params[0]?.axisValue ?? params[0]?.name ?? ''
    const lines = [`<strong>${axisLabel}</strong>`]
    params.forEach((item) => {
      const rawName = typeof item.seriesName === 'string' ? item.seriesName : ''
      const metricName = rawName.replace(/（.*?）$/, '')
      const resolved = resolveItemValue(item)
      const numericValue = Number.isFinite(resolved) ? Number(resolved).toFixed(2) : '—'
      const color = item.color || '#475569'
      lines.push(
        `<span style="display:inline-block;width:8px;height:8px;border-radius:50%;background:${color};margin-right:4px;"></span>${rawName}：${numericValue}`,
      )
    })
    return lines.join('<br/>')
  }

  const metricsToRender = targetIndex >= 0 ? [metricLabel] : [metricLabel]

  let chartCategories = categories

  metricsToRender.forEach((metric) => {
    const currentLabel = `${metric}（${legendConfig.current || '本期'}）`
    const peerLabel = `${metric}（${legendConfig.peer || '同期'}）`
    legendData.push(currentLabel, peerLabel)

    const zipped = categories.map((org, index) => ({
      org,
      current: currentData[index],
      peer: peerData[index],
    }))
    const ordered = orderUnitCompanies(zipped)
    const filtered = ordered.filter(
      (item) => Number.isFinite(item.current) || Number.isFinite(item.peer),
    )
    const plotItems =
      filtered.length > 0
        ? filtered
        : ordered.length > 0
          ? ordered
          : zipped
    chartCategories = plotItems.map((item) => item.org)
    const plotCurrent = plotItems.map((item) =>
      Number.isFinite(item.current) ? Number(item.current) : null,
    )
    const plotPeer = plotItems.map((item) =>
      Number.isFinite(item.peer) ? Number(item.peer) : null,
    )

    const unitBarWidth = isExcludeScope.value ? 30 : 24
    const unitCategoryGap = isExcludeScope.value ? '30%' : '45%'
    chartSeries.push({
      name: currentLabel,
      type: 'bar',
      barWidth: unitBarWidth,
      barCategoryGap: unitCategoryGap,
      barGap: '10%',
      itemStyle: { color: currentBarColor },
      data: plotCurrent,
      label: {
        show: true,
        position: 'top',
        distance: 6,
        formatter: formatLabelValue,
        color: '#0f172a',
        lineHeight: 16,
        borderRadius: 6,
        padding: [4, 6],
        offset: [0, -8],
      },
      labelLayout: { moveOverlap: 'shiftY' },
      emphasis: { focus: 'series' },
    })
    chartSeries.push({
      name: peerLabel,
      type: 'bar',
      barWidth: unitBarWidth,
      barCategoryGap: unitCategoryGap,
      barGap: '10%',
      itemStyle: {
        color: peerBarColor,
        opacity: 0.9,
        decal: {
          symbol: 'rect',
          dashArrayX: [1, 0],
          dashArrayY: [4, 4],
          rotation: Math.PI / 4,
          color: peerDecalColor,
        },
      },
      data: plotPeer,
      label: {
        show: true,
        position: 'top',
        distance: 6,
        formatter: formatLabelValue,
        color: '#7c2d12',
        lineHeight: 16,
        borderRadius: 6,
        padding: [4, 6],
        offset: [0, -8],
      },
      emphasis: { focus: 'series' },
    })
  })

  const isHorizontal = orientation === 'horizontal'
  return {
    tooltip: {
      trigger: 'axis',
      axisPointer: { type: isHorizontal ? 'shadow' : 'shadow' },
      formatter: tooltipFormatter,
    },
    legend: {
      data: legendData,
      type: 'scroll',
      bottom: 0,
      itemWidth: 16,
      itemHeight: 10,
      icon: 'roundRect',
    },
    grid: isHorizontal
      ? { left: 120, right: 50, top: 50, bottom: 90 }
      : (isExcludeScope.value
        ? { left: 46, right: 26, top: 56, bottom: 58 }
        : { left: 50, right: 50, top: 70, bottom: 90 }),
    xAxis: isHorizontal
      ? {
          type: 'value',
          splitLine: { lineStyle: { type: 'dashed' } },
        }
      : {
          type: 'category',
          data: chartCategories,
          axisTick: { alignWithLabel: true },
          axisLabel: {
            interval: 0,
            hideOverlap: false,
            rotate: isExcludeScope.value ? 0 : 30,
            fontSize: isExcludeScope.value ? 12 : 11,
          },
        },
    yAxis: isHorizontal
      ? {
          type: 'category',
          data: chartCategories,
          axisTick: { alignWithLabel: true },
          axisLabel: { interval: 0, hideOverlap: false },
        }
      : {
          type: 'value',
          splitLine: { lineStyle: { type: 'dashed' } },
        },
    series: chartSeries.map((series) =>
      isHorizontal
        ? {
            ...series,
            barWidth: 16,
            label: series.label
              ? {
                  ...series.label,
                  position: 'right',
                  offset: [6, 0],
                }
              : series.label,
          }
        : series,
    ),
  }
}

const useHeatingCenterOption = (payload) => {
  const list = Array.isArray(payload?.list) ? payload.list : []
  const metric = payload?.metric || ''
  const units = payload?.units || {}
  const unitLabel = units?.[metric] || ''

  const categories = list.map((item) => `${item.rank}. ${item.name}`)
  const dataSource = list.map((item, index) => ({
    value: Number.isFinite(item.metricValue) ? Number(item.metricValue) : 0,
    realValue: item.metricValue,
    name: item.name,
    metrics: item.metrics,
    rank: item.rank,
    index,
  }))

  const formatValue = (value, digits = 2) =>
    Number.isFinite(value)
      ? Number(value).toLocaleString('zh-CN', {
          minimumFractionDigits: digits,
          maximumFractionDigits: digits,
        })
      : '—'

  const tooltipFormatter = (params) => {
    if (!Array.isArray(params) || !params.length) return ''
    const param = params[0]
    const data = param?.data
    if (!data || typeof data !== 'object') return ''
    const centerName = data.name || categories[param.dataIndex] || ''
    const lines = [`<strong>${centerName}</strong>`]
    heatingCenterMetricKeys.forEach((metricKey) => {
      const unit = units?.[metricKey] || ''
      const raw = data.metrics?.[metricKey]
      lines.push(
        `${metricKey}：${formatValue(raw)}${unit ? ` ${unit}` : ''}`,
      )
    })
    return lines.join('<br/>')
  }

  const average = Number.isFinite(payload?.average) ? Number(payload.average) : null

  return {
    tooltip: {
      trigger: 'axis',
      axisPointer: { type: 'shadow' },
      formatter: tooltipFormatter,
    },
    grid: { left: 120, right: 40, top: 50, bottom: 30 },
    xAxis: {
      type: 'value',
      axisLabel: {
        show: false,
      },
      axisTick: { show: false },
      axisLine: {
        lineStyle: { color: 'rgba(148, 163, 184, 0.4)' },
      },
      splitLine: { lineStyle: { type: 'dashed' } },
      name: '',
    },
    yAxis: {
      type: 'category',
      data: categories,
      axisLabel: { interval: 0, hideOverlap: true },
      axisTick: { alignWithLabel: true },
    },
    series: [
      {
        name: metric,
        type: 'bar',
        barWidth: 16,
        data: dataSource,
        itemStyle: { color: '#2563eb' },
        label: {
          show: true,
          position: 'right',
          color: '#0f172a',
          fontWeight: 500,
          backgroundColor: 'rgba(255, 255, 255, 0.8)',
          borderRadius: 6,
          padding: [4, 6],
          formatter: ({ data }) => formatValue(data?.realValue),
        },
        emphasis: { focus: 'series' },
        markLine: average
          ? {
              symbol: 'none',
              lineStyle: { type: 'dashed', color: '#94a3b8' },
              label: {
                show: true,
                formatter: () => `平均 ${formatValue(average)}`,
                color: '#475569',
                padding: [4, 6],
                backgroundColor: 'rgba(241, 245, 249, 0.9)',
                borderRadius: 6,
              },
              data: [{ xAxis: average }],
            }
          : undefined,
      },
    ],
  }
}

const useCoalStdOption = (seriesData) => {
  const categories = Array.isArray(seriesData?.categories) ? seriesData.categories : coalStdFallbackCategories
  const current = Array.isArray(seriesData?.current) ? seriesData.current : coalStdFallbackCurrent
  const peer = Array.isArray(seriesData?.peer) ? seriesData.peer : coalStdFallbackPeer

  const formatValue = (value) => {
    if (!shouldDisplayLabel(value)) return ''
    return formatWithThousands(value, 1)
  }

  const phaseGap = '15%'
  const metricGap = '55%'

  const formatCombinedLabel = ({ value, dataIndex }) => {
    const currentValue = Number.isFinite(value) ? Number(value) : null
    const currentText = formatValue(currentValue)
    const peerValue =
      Array.isArray(peer) && typeof dataIndex === 'number' ? peer[dataIndex] : null
    const peerText = formatValue(peerValue)
    const parts = []
    if (currentText) parts.push(`本期 ${currentText}`)
    if (peerText) parts.push(`同期 ${peerText}`)
    return parts.join('\n') || ''
  }

  return {
    tooltip: {
      trigger: 'axis',
      axisPointer: { type: 'shadow' },
      formatter: (params) => {
        if (!Array.isArray(params) || !params.length) return ''
        const axisLabel = params[0]?.axisValue ?? params[0]?.name ?? ''
        const lines = [`<strong>${axisLabel}</strong>`]
        params.forEach((item) => {
          const color = item.color || '#475569'
          const resolved = Number.isFinite(item.value) ? Number(item.value) : Number.NaN
          lines.push(
            `<span style="display:inline-block;width:8px;height:8px;border-radius:50%;background:${color};margin-right:4px;"></span>${item.seriesName}：${Number.isFinite(resolved) ? resolved.toFixed(1) : '—'}`,
          )
        })
        return lines.join('<br/>')
      },
    },
    legend: { data: ['本期', '同期'], bottom: 0 },
    grid: isExcludeScope.value
      ? { left: 48, right: 24, top: 50, bottom: 48 }
      : { left: 40, right: 30, top: 50, bottom: 60 },
    xAxis: {
      type: 'category',
      data: categories,
    axisTick: { alignWithLabel: true },
    axisLabel: {
      interval: 0,
      hideOverlap: false,
      rotate: isExcludeScope.value ? 0 : 30,
      fontSize: isExcludeScope.value ? 12 : 11,
    },
  },
    yAxis: {
      type: 'value',
      splitLine: { lineStyle: { type: 'dashed' } },
      axisLabel: {
        formatter: (val) => (Number.isFinite(val) ? formatWithThousands(val, 0) : val),
      },
    },
    series: [
      {
        name: '本期',
        type: 'bar',
        barWidth: isExcludeScope.value ? 32 : 18,
        barCategoryGap: isExcludeScope.value ? '32%' : undefined,
        data: current.map((value) => (Number.isFinite(value) ? value : null)),
        itemStyle: { color: '#2563eb' },
        label: {
          show: true,
          position: 'top',
          distance: 6,
          formatter: formatCombinedLabel,
          color: '#0f172a',
          lineHeight: 16,
          borderRadius: 6,
          padding: [4, 6],
          offset: [0, -12],
        },
        labelLayout: { moveOverlap: 'shiftY' },
        emphasis: { focus: 'series' },
      },
      {
        name: '同期',
        type: 'bar',
        barWidth: isExcludeScope.value ? 32 : 18,
        barCategoryGap: isExcludeScope.value ? '32%' : undefined,
        data: peer.map((value) => (Number.isFinite(value) ? value : null)),
        itemStyle: {
          color: '#0ea5e9',
          decal: {
            symbol: 'rect',
            dashArrayX: [1, 0],
            dashArrayY: [4, 4],
            rotation: Math.PI / 4,
            color: 'rgba(14, 165, 233, 0.45)',
          },
        },
        label: { show: false },
        labelLayout: { moveOverlap: 'shiftY' },
        emphasis: { focus: 'series' },
      },
    ],
  }
}

const useComplaintSingleOption = (metricKey, { companies, buckets, unitLabel }) => {
  const categories =
    Array.isArray(companies) && companies.length ? companies : complaintFallbackCompanies

  const resolveSeriesData = (phase) =>
    categories.map((company) => {
      const raw = buckets?.[metricKey]?.[phase]?.[company]
      const value = normalizeComplaintValue(raw)
      return Number.isFinite(value) ? value : 0
    })

  const currentData = resolveSeriesData('本期')
  const peerData = resolveSeriesData('同期')
  const formatComplaintLabel = ({ value }) => {
    if (!Number.isFinite(value)) return '—'
    return Number(value).toLocaleString('zh-CN', {
      minimumFractionDigits: 0,
      maximumFractionDigits: 0,
    })
  }

  const tooltipFormatter = (params) => {
    if (!Array.isArray(params) || !params.length) return ''
    const axisLabel = params[0]?.axisValue ?? params[0]?.name ?? ''
    const suffix = unitLabel ? unitLabel : ''
    const lines = [`<strong>${axisLabel}</strong>`]
    params.forEach((item) => {
      const color = item.color || '#475569'
      const resolved = Number.isFinite(item.value) ? item.value : '—'
      lines.push(
        `<span style="display:inline-block;width:8px;height:8px;border-radius:50%;background:${color};margin-right:4px;"></span>${item.seriesName}：${resolved}${suffix}`,
      )
    })
    return lines.join('<br/>')
  }

  return {
    tooltip: {
      trigger: 'axis',
      axisPointer: { type: 'shadow' },
      formatter: tooltipFormatter,
    },
    legend: { data: ['本期', '同期'], bottom: 0 },
    grid: isExcludeScope.value
      ? { left: 36, right: 16, top: 44, bottom: 46 }
      : { left: 40, right: 24, top: 50, bottom: 60 },
    xAxis: {
      type: 'category',
      data: categories,
      axisLabel: {
        hideOverlap: false,
        interval: 0,
        rotate: isExcludeScope.value ? 0 : 30,
        fontSize: isExcludeScope.value ? 11 : 10,
      },
      axisTick: { alignWithLabel: true },
    },
    yAxis: {
      type: 'value',
      min: 0,
      minInterval: 1,
      splitLine: { lineStyle: { type: 'dashed' } },
      axisLabel: { hideOverlap: true },
    },
    series: [
      {
        name: '本期',
        type: 'bar',
        barWidth: isExcludeScope.value ? 24 : 20,
        data: currentData,
        itemStyle: { color: '#2563eb' },
        label: {
          show: true,
          position: 'top',
          distance: 6,
          color: '#0f172a',
          formatter: formatComplaintLabel,
        },
        labelLayout: { moveOverlap: 'shiftY' },
        emphasis: { focus: 'series' },
      },
      {
        name: '同期',
        type: 'bar',
        barWidth: isExcludeScope.value ? 24 : 20,
        data: peerData,
        itemStyle: {
          color: '#f97316',
        },
        label: {
          show: true,
          position: 'top',
          distance: 6,
          color: '#0f172a',
          formatter: formatComplaintLabel,
        },
        labelLayout: { moveOverlap: 'shiftY' },
        emphasis: { focus: 'series' },
      },
    ],
  }
}

const useCoalStockOption = (seriesPayload) => {
  const payload = seriesPayload || {}
  const companies =
    Array.isArray(payload.companies) && payload.companies.length
      ? payload.companies
      : coalStockFallbackCompanies
  const stacks =
    Array.isArray(payload.stacks) && payload.stacks.length ? payload.stacks : coalStockFallbackStacks
  const matrix =
    Array.isArray(payload.matrix) && payload.matrix.length === stacks.length
      ? payload.matrix
      : coalStockFallbackMatrix

  const colorMap = {
    厂内存煤: '#2563eb',
    港口存煤: '#f97316',
    在途煤炭: '#22c55e',
  }
  const palette = ['#2563eb', '#f97316', '#22c55e', '#d946ef', '#facc15', '#0ea5e9', '#ef4444']

  return {
    tooltip: { trigger: 'axis' },
    legend: { data: [...stacks], bottom: 0 },
    grid: isExcludeScope.value
      ? { left: 46, right: 18, top: 40, bottom: 52 }
      : { left: 40, right: 20, top: 40, bottom: 60 },
    xAxis: {
      type: 'category',
      data: companies,
      axisLabel: isExcludeScope.value
        ? { interval: 0, hideOverlap: false, rotate: 0, fontSize: 12 }
        : { hideOverlap: true },
      axisTick: { alignWithLabel: true },
    },
    yAxis: { type: 'value', splitLine: { lineStyle: { type: 'dashed' } } },
    series: [
      ...stacks.map((stack, index) => {
        const values = Array.isArray(matrix[index]) ? matrix[index] : companies.map(() => 0)
        return {
          name: stack,
          type: 'bar',
          stack: 'total',
          barMaxWidth: isExcludeScope.value ? 42 : undefined,
          data: values.map((value) => (Number.isFinite(value) ? Number(value) : 0)),
          itemStyle: { color: colorMap[stack] || palette[index % palette.length] },
        }
      }),
      {
        name: '合计',
        type: 'scatter',
        symbol: 'circle',
        symbolSize: 0,
        data: (payload.totals || []).map((value) => (Number.isFinite(value) ? Number(value) : 0)),
        label: {
          show: true,
          position: 'top',
        formatter: ({ value }) =>
          Number.isFinite(value) ? formatWithThousands(value, 0) : '',
          color: '#0f172a',
          borderRadius: 6,
          padding: [4, 6],
          distance: 6,
        },
        itemStyle: { color: 'transparent' },
        z: 5,
        emphasis: { focus: 'series' },
      },
    ],
  }
}

const useDailyTrendOption = (payload, highlightLabel, dataZoomConfig = []) => {
  const labels = Array.isArray(payload?.labels) ? payload.labels : []
  const currentSeries = Array.isArray(payload?.current) ? payload.current : []
  const peerSeries = Array.isArray(payload?.peer) ? payload.peer : []
  const legendEntries = []

  // 经典配色：本期使用经典蓝，同期使用活力橙
  const CURRENT_COLOR = '#2563eb'
  const PEER_COLOR = '#f97316'

  const highlightIndex = highlightLabel ? labels.indexOf(highlightLabel) : -1

  const buildSeries = (entries, isPeer = false) => {
    return entries.map((entry) => {
      const isTemperatureSeries = entry.axis === 'right' || (typeof entry.key === 'string' && entry.key.includes('气温'))
      const nameBase = getDisplayLabel(entry.key)
      const legendName = isPeer ? `${nameBase}（同期）` : nameBase
      if (!legendEntries.includes(legendName)) {
        legendEntries.push(legendName)
      }

      const color = isPeer ? PEER_COLOR : CURRENT_COLOR
      const values = Array.isArray(entry.values)
        ? entry.values.map((v) => (v === null || v === undefined ? null : Number(v)))
        : []

      const seriesConfig = {
        name: legendName,
        type: isTemperatureSeries ? 'bar' : 'line',
        smooth: true,
        data: values,
        barWidth: isTemperatureSeries ? 14 : undefined,
        lineStyle: isTemperatureSeries
          ? undefined
          : {
              width: 2,
              type: isPeer ? 'dashed' : 'solid',
              color,
            },
        symbol: 'circle',
        symbolSize: 5,
        itemStyle: isTemperatureSeries
          ? {
              color: isPeer ? 'rgba(249, 115, 22, 0.25)' : 'rgba(37, 99, 235, 0.25)',
              borderColor: color,
              borderWidth: 1.2,
              borderType: isPeer ? 'dashed' : 'solid',
              borderRadius: [3, 3, 0, 0],
            }
          : { color },
        yAxisIndex: isTemperatureSeries ? 1 : 0,
        z: isTemperatureSeries ? 2 : 5, // 折线浮在柱状图之上，层次分明通透
        emphasis: {
          focus: 'series',
        },
      }

      // 在当前业务日打上清晰标线与高光指示
      if (!isPeer && !isTemperatureSeries && highlightIndex !== -1 && values[highlightIndex] != null) {
        seriesConfig.markPoint = {
          symbol: 'circle',
          symbolSize: 8,
          silent: true,
          data: [
            {
              coord: [labels[highlightIndex], values[highlightIndex]],
              itemStyle: {
                color: CURRENT_COLOR,
                borderColor: '#ffffff',
                borderWidth: 2,
                shadowColor: 'rgba(37, 99, 235, 0.6)',
                shadowBlur: 8,
              },
            },
          ],
        }
        seriesConfig.markLine = {
          symbol: 'none',
          silent: true,
          lineStyle: {
            type: 'dashed',
            color: '#3b82f6',
            width: 1.5,
          },
          data: [
            {
              xAxis: labels[highlightIndex],
              label: {
                show: true,
                position: 'end',
                formatter: '业务日',
                color: '#1d4ed8',
                fontSize: 11,
                fontWeight: 600,
              },
            },
          ],
        }
      }

      return seriesConfig
    })
  }

  const series = [...buildSeries(currentSeries, false), ...buildSeries(peerSeries, true)]

  return {
    tooltip: {
      trigger: 'axis',
      backgroundColor: 'rgba(255, 255, 255, 0.98)',
      borderColor: '#cbd5e1',
      borderWidth: 1,
      padding: [10, 14],
      textStyle: { color: '#0f172a', fontSize: 12 },
      extraCssText: 'box-shadow: 0 10px 25px -5px rgba(0, 0, 0, 0.1), 0 8px 10px -6px rgba(0, 0, 0, 0.08); border-radius: 8px;',
      axisPointer: {
        type: 'cross',
        lineStyle: { color: '#94a3b8', type: 'dashed' },
        crossStyle: { color: '#94a3b8' },
      },
      formatter: (params) => {
        if (!Array.isArray(params) || !params.length) return ''
        const dateStr = params[0].axisValueLabel || params[0].name || ''
        let coalCurrent = null
        let coalPeer = null
        let tempCurrent = null
        let tempPeer = null

        params.forEach((p) => {
          const val = p.value
          const sName = p.seriesName || ''
          if (sName.includes('气温')) {
            if (sName.includes('同期')) tempPeer = val
            else tempCurrent = val
          } else {
            if (sName.includes('同期')) coalPeer = val
            else coalCurrent = val
          }
        })

        let html = `<div style="font-weight: 700; margin-bottom: 6px; font-size: 13px; color: #0f172a; border-bottom: 1px solid #f1f5f9; padding-bottom: 4px;">📅 日期：${dateStr}</div>`

        // 标煤组（折线指标）
        html += `<div style="margin-bottom: 6px;">`
        html += `<div style="font-weight: 600; color: #1e3a8a; font-size: 11px; margin-bottom: 3px;">⚡ 标煤耗量 (${payload?.leftUnit || '吨'})</div>`
        html += `<div style="display: flex; justify-content: space-between; gap: 16px; margin: 2px 0;">`
        html += `<span><span style="display:inline-block;width:8px;height:8px;border-radius:50%;background:#2563eb;margin-right:6px;"></span>本期标煤</span>`
        html += `<b style="color: #2563eb;">${Number.isFinite(coalCurrent) ? formatWithThousands(coalCurrent, 1) + ' 吨' : '—'}</b>`
        html += `</div>`
        html += `<div style="display: flex; justify-content: space-between; gap: 16px; margin: 2px 0;">`
        html += `<span><span style="display:inline-block;width:8px;height:8px;border-radius:50%;background:#f97316;margin-right:6px;"></span>同期标煤</span>`
        html += `<span style="color: #f97316;">${Number.isFinite(coalPeer) ? formatWithThousands(coalPeer, 1) + ' 吨' : '—'}</span>`
        html += `</div>`
        if (Number.isFinite(coalCurrent) && Number.isFinite(coalPeer)) {
          const diff = coalCurrent - coalPeer
          const diffPct = coalPeer !== 0 ? (diff / coalPeer) * 100 : 0
          const isSave = diff <= 0
          const color = isSave ? '#16a34a' : '#dc2626'
          const tag = isSave ? '节省' : '超耗'
          html += `<div style="display: flex; justify-content: space-between; gap: 16px; font-size: 11px; color: ${color}; margin-top: 3px; padding-top: 3px; border-top: 1px dashed #f1f5f9;">`
          html += `<span>同比${tag}</span>`
          html += `<b>${Math.abs(diff).toFixed(1)} 吨 (${Math.abs(diffPct).toFixed(1)}%)</b>`
          html += `</div>`
        }
        html += `</div>`

        // 气温组（柱状指标）
        html += `<div>`
        html += `<div style="font-weight: 600; color: #b45309; font-size: 11px; margin-bottom: 3px;">🌡️ 平均气温 (${payload?.rightUnit || '℃'})</div>`
        html += `<div style="display: flex; justify-content: space-between; gap: 16px; margin: 2px 0;">`
        html += `<span><span style="display:inline-block;width:8px;height:8px;border-radius:2px;background:rgba(37,99,235,0.4);border:1px solid #2563eb;margin-right:6px;"></span>本期气温</span>`
        html += `<b style="color: #2563eb;">${Number.isFinite(tempCurrent) ? Number(tempCurrent).toFixed(1) + ' ℃' : '—'}</b>`
        html += `</div>`
        html += `<div style="display: flex; justify-content: space-between; gap: 16px; margin: 2px 0;">`
        html += `<span><span style="display:inline-block;width:8px;height:8px;border-radius:2px;background:rgba(249,115,22,0.4);border:1px solid #f97316;margin-right:6px;"></span>同期气温</span>`
        html += `<span style="color: #f97316;">${Number.isFinite(tempPeer) ? Number(tempPeer).toFixed(1) + ' ℃' : '—'}</span>`
        html += `</div>`
        if (Number.isFinite(tempCurrent) && Number.isFinite(tempPeer)) {
          const diff = tempCurrent - tempPeer
          const colder = diff < 0
          html += `<div style="display: flex; justify-content: space-between; gap: 16px; font-size: 11px; color: #0284c7; margin-top: 3px; padding-top: 3px; border-top: 1px dashed #f1f5f9;">`
          html += `<span>温差 (本期-同期)</span>`
          html += `<b>${diff > 0 ? '+' : ''}${diff.toFixed(1)} ℃ (${colder ? '偏冷' : '偏暖'})</b>`
          html += `</div>`
        }
        html += `</div>`

        return html
      },
    },
    legend: {
      data: legendEntries,
      top: 6,
      left: 'center',
      itemGap: 16,
      textStyle: { color: '#475569', fontSize: 12 },
    },
    grid: { left: 55, right: 55, top: 48, bottom: 62 },
    xAxis: {
      type: 'category',
      data: labels,
      axisLine: { lineStyle: { color: '#cbd5e1' } },
      axisTick: { alignWithLabel: true, lineStyle: { color: '#cbd5e1' } },
      axisLabel: {
        color: '#64748b',
        fontSize: 11,
        hideOverlap: true,
        formatter: (val) => {
          if (typeof val === 'string' && val.length >= 10) {
            return val.slice(5)
          }
          return val
        },
      },
    },
    yAxis: [
      {
        type: 'value',
        name: `标煤耗量 (${payload?.leftUnit || '吨'})`,
        nameTextStyle: { color: '#1e3a8a', fontSize: 12, padding: [0, 0, 4, 0] },
        axisLine: { show: true, lineStyle: { color: '#2563eb' } },
        axisLabel: { color: '#334155', fontSize: 11 },
        splitLine: { lineStyle: { color: '#f1f5f9', type: 'dashed' } },
        min: 0,
      },
      {
        type: 'value',
        name: `平均气温 (${payload?.rightUnit || '℃'})`,
        position: 'right',
        nameTextStyle: { color: '#c2410c', fontSize: 12, padding: [0, 0, 4, 0] },
        axisLine: { show: true, lineStyle: { color: '#f97316' } },
        axisLabel: {
          color: '#f97316',
          fontSize: 11,
          formatter: (val) => `${val}℃`,
        },
        splitLine: { show: false },
      },
    ],
    series,
    dataZoom: dataZoomConfig && dataZoomConfig.length ? dataZoomConfig : undefined,
  }
}

// --- 图表 option 实例 ---
const tempOpt = computed(() => useTempOption(temperatureSeries.value, pushDateValue.value))
const marginOpt = computed(() => useMarginOption(marginSeries.value))
const incomeOpt = computed(() => useIncomeCompareOption(incomeSeries.value))
const unitHeatOpt = computed(() =>
  useUnitConsumptionOption(unitSeries.value, '供暖热单耗', 'horizontal'),
)
const unitElecOpt = computed(() =>
  useUnitConsumptionOption(unitSeries.value, '供暖电单耗', 'horizontal'),
)
const unitWaterOpt = computed(() =>
  useUnitConsumptionOption(unitSeries.value, '供暖水单耗', 'horizontal'),
)
const coalStdOpt = computed(() => useCoalStdOption(coalStdSeries.value))
const dailyTrendOpt = computed(() =>
  useDailyTrendOption(dailyTrendSeries.value, pushDateValue.value, dailyTrendDataZoom.value),
)
const complaintChartConfigs = computed(() => {
  const companies = complaintCompanies.value
  const buckets = complaintBuckets.value
  const unitLabel = complaintUnit.value
  const baseMetrics = complaintMetricKeys.value.length
    ? [...complaintMetricKeys.value]
    : [...complaintMetricOrder]
  const selected = baseMetrics.slice(0, 2)
  if (selected.length < 2) {
    complaintMetricOrder.forEach((metric) => {
      if (!selected.includes(metric)) {
        selected.push(metric)
      }
      if (selected.length === 2) return
    })
  }
  if (!selected.length) {
    selected.push(complaintMetricOrder[0])
  }
  return selected.slice(0, 2).map((metric) => {
    const title = getDisplayLabel(complaintMetricTitleMap[metric] || metric)
    return {
      key: metric,
      title,
      option: useComplaintSingleOption(metric, { companies, buckets, unitLabel }),
    }
  })
})
const coalStockOpt = computed(() => useCoalStockOption(coalStockSeries.value))

// --- 表格列与数据 ---
const incomeColumns = ['分类', '本期', '同期']
const temperatureColumns = ['日期', '本期(℃)', '同期(℃)']
const temperatureTableData = computed(() => temperatureSeries.value.tableRows)

const incomeTableData = computed(() => {
  const categories = incomeSeries.value.categories
  const current = incomeSeries.value.current
  const peer = incomeSeries.value.peer
  return categories.map((label, index) => {
    const displayLabel = getDisplayLabel(label)
    const currentVal = current[index]
    const peerVal = peer[index]
    return [
      displayLabel,
      Number.isFinite(currentVal) ? formatIncomeValue(currentVal) : '—',
      Number.isFinite(peerVal) ? formatIncomeValue(peerVal) : '—',
    ]
  })
})

const marginColumns = [
  '单位',
  '直接收入',
  '煤成本',
  '外购热成本',
  '水电辅材成本',
  '边际利润',
  '可比煤价边际利润',
]
const marginTableData = computed(() =>
  marginSeries.value.map((item) => [
    item.org,
    Number.isFinite(item.direct) ? Number(item.direct.toFixed(2)) : null,
    Number.isFinite(item.coal) ? Number(item.coal.toFixed(2)) : null,
    Number.isFinite(item.purchaseHeat) ? Number(item.purchaseHeat.toFixed(2)) : null,
    Number.isFinite(item.utilities) ? Number(item.utilities.toFixed(2)) : null,
    Number.isFinite(item.margin) ? Number(item.margin.toFixed(2)) : null,
    Number.isFinite(item.marginCmpCoal) ? Number(item.marginCmpCoal.toFixed(2)) : null,
  ]),
)

const baseCoalStdColumns = ['单位', '本期', '同期', '差值']
const coalStdTableData = computed(() => {
  const categories = coalStdSeries.value.categories
  const current = coalStdSeries.value.current
  const peer = coalStdSeries.value.peer
  return categories.map((org, index) => {
    const currentVal = current[index]
    const peerVal = peer[index]
    const diff =
      Number.isFinite(currentVal) && Number.isFinite(peerVal)
        ? Number((currentVal - peerVal).toFixed(1))
        : null
    return [
      org,
      Number.isFinite(currentVal) ? Number(currentVal.toFixed(1)) : null,
      Number.isFinite(peerVal) ? Number(peerVal.toFixed(1)) : null,
      diff,
    ]
  })
})


const waitForNextFrame = () => new Promise((resolve) => requestAnimationFrame(() => resolve()))
const delay = (ms = 0) => new Promise((resolve) => setTimeout(resolve, ms))
const FOLD_TRANSITION_GUARD_MS = 360

const ensureCumulativeTableVisibleForExport = async () => {
  const alreadyExpanded = Boolean(cumulativeTableExpanded.value)
  if (!alreadyExpanded) {
    cumulativeTableExpanded.value = true
  }
  await nextTick()
  await waitForNextFrame()
  if (!alreadyExpanded) {
    await delay(FOLD_TRANSITION_GUARD_MS)
  }
  return async () => {
    if (!alreadyExpanded) {
      cumulativeTableExpanded.value = false
      await nextTick()
    }
  }
}

const SUMMARY_CARD_ICON_PATHS = {
  sunrise: 'M11 8V2h2v6Zm6.36 1.64L20.5 6.5l1.41 1.41l-3.13 3.15ZM4 13h16v2H4Zm-.91-4.09L4.5 6.5l3.15 3.14L6.24 10.5ZM12 18a5 5 0 0 1-5-5h10a5 5 0 0 1-5 5Zm-6 3h12v2H6Z',
  profit: 'M5 3h14v2H5Zm0 4h10v2H5Zm0 4h7v2H5Zm0 4h4v2H5Zm0 4h7v2H5Zm10.5-5q-1.4 0-2.7.75t-1.9 2.1l1.85.75q.35-1.05 1.23-1.65T15.5 15q1.75 0 2.88 1.1Q19.5 17.25 19.5 19q0 1.75-1.12 2.88Q17.25 23 15.5 23q-1.35 0-2.27-.65T11.35 20h-2q.35 1.95 1.82 3.225Q12.65 24.5 15.5 24.5q2.3 0 3.9-1.6t1.6-3.9q0-2.3-1.6-3.9t-3.9-1.6Z',
  coal: 'm13 22-10-2l2-4l-2-4l10-2l10 2l-2 4l2 4l-10 2Zm0-2.15L18.15 18L19 16l-1.85-1.85L13 13.15l-4.15 1L7 16l1.85 1.85Z',
  complaint: 'M12 12q-.825 0-1.412-.587T10 10t.588-1.413T12 8t1.413.587T14 10t-.587 1.413T12 12Zm0 8.5q1.35 0 2.612-.387t2.301-1.088l2.087.538l-.55-2.05q.9-1.05 1.4-2.35T20.85 12q0-3.2-2.3-5.5T13.05 4.3L12 2l-1.05 2.3q-3.2.2-5.5 2.5T3.15 12q0 1.625.5 2.937T5.05 17l-.55 2.05l2.087-.538q1.05.7 2.312 1.088T12 20.5Z'
}
const PDF_SUMMARY_ICON_FILL = '#ffffff'

const createSummaryIconSvgElement = (doc, iconType, fillColor = PDF_SUMMARY_ICON_FILL) => {
  const pathD = SUMMARY_CARD_ICON_PATHS[iconType]
  if (!pathD) {
    return null
  }
  const svgNs = 'http://www.w3.org/2000/svg'
  const svg = doc.createElementNS(svgNs, 'svg')
  svg.setAttribute('viewBox', '0 0 24 24')
  svg.setAttribute('aria-hidden', 'true')
  svg.setAttribute('focusable', 'false')
  svg.classList.add('summary-card__icon-svg')

  const path = doc.createElementNS(svgNs, 'path')
  path.setAttribute('d', pathD)
  path.setAttribute('fill', fillColor)
  svg.appendChild(path)
  return svg
}

const injectPdfSafeSummaryIcons = (clonedDocument) => {
  const styleId = 'pdf-summary-card-icon-fallback'
  if (!clonedDocument.getElementById(styleId)) {
    const styleEl = clonedDocument.createElement('style')
    styleEl.id = styleId
    styleEl.textContent = `
      .summary-card__icon {
        background: transparent !important;
        box-shadow: none !important;
        border: 0 !important;
        backdrop-filter: none !important;
        -webkit-backdrop-filter: none !important;
      }
      .summary-card__icon::before {
        content: none !important;
      }
      .summary-card__icon-svg {
        width: 32px;
        height: 32px;
        display: block;
      }
    `
    clonedDocument.head?.appendChild(styleEl)
  }

  const iconElements = clonedDocument.querySelectorAll('.summary-card__icon')
  iconElements.forEach((iconEl) => {
    let iconType = null
    if (iconEl.classList.contains('summary-card__icon--sunrise')) iconType = 'sunrise'
    if (iconEl.classList.contains('summary-card__icon--profit')) iconType = 'profit'
    if (iconEl.classList.contains('summary-card__icon--coal')) iconType = 'coal'
    if (iconEl.classList.contains('summary-card__icon--complaint')) iconType = 'complaint'
    if (!iconType) {
      return
    }
    const svg = createSummaryIconSvgElement(clonedDocument, iconType, PDF_SUMMARY_ICON_FILL)
    if (!svg) {
      return
    }
    iconEl.replaceChildren(svg)
  })
}

const networkWaterCardRef = ref(null)
const jointEvalCardRef = ref(null)
const networkLossCardRef = ref(null)
const isExportingPdf = ref(false)
const EXPORT_STANDARD_WIDTH = 1800

const downloadPDF = async () => {
  if (isExportingPdf.value || isLoading.value || spotElecLoading.value || dispatchLoading.value || isCoalPlanLoading.value || isStaticCoalPlanLoading.value || !dashboardData.meta.pushDate) return
  const { jsPDF } = window.jspdf || {}
  if (!jsPDF) {
    console.error('未找到 jsPDF 实例')
    return
  }
  const dashboard = document.querySelector('.dashboard-page')
  if (!dashboard) {
    console.warn('未找到 dashboard 容器，取消导出。')
    return
  }

  isExportingPdf.value = true
  await nextTick()

  // 记录原始滚动位置，并在导出前将页面平滑置顶，彻底根除 html2canvas 滚动偏移截断
  const prevScrollX = window.scrollX || window.pageXOffset || 0
  const prevScrollY = window.scrollY || window.pageYOffset || 0
  window.scrollTo(0, 0)

  let releaseFold = async () => {}
  const prevDailyTrendCollapsed = dailyTrendCollapsed.value
  try {
    // 1. 展开累计明细表格与趋势图折叠卡片，确保全部数据完整呈现
    releaseFold = await ensureCumulativeTableVisibleForExport()
    if (dailyTrendCollapsed.value) {
      dailyTrendCollapsed.value = false
    }

    // 2. 锁定 1800px 桌面宽屏版式，消除移动端视口响应式折行与变形
    dashboard.classList.add('dashboard-page--export-standard')
    document.body.classList.add('body--export-pdf-locked')
    await nextTick()

    // 显式触发热网耗水量图表与联合评价双图按 1800px 宽屏双栏Option进行精确重绘
    if (networkWaterCardRef.value?.renderBothCharts) {
      networkWaterCardRef.value.renderBothCharts()
    }
    if (jointEvalCardRef.value?.renderAllCharts) {
      jointEvalCardRef.value.renderAllCharts()
    }
    if (networkLossCardRef.value?.renderAllCharts) {
      networkLossCardRef.value.renderAllCharts()
    }

    // 3. 驱动页面上所有 ECharts 图表按 1800px 桌面宽度重新计算与重绘
    window.dispatchEvent(new Event('resize'))
    // 留足 ECharts 动画、重新计算与 DOM 渲染时间
    await delay(480)

    // 精确获取展开后的完整内容高度（消除 offsetHeight 被视口高度锁死导致的截断）
    const targetHeight = Math.ceil(Math.max(
      dashboard.scrollHeight,
      dashboard.offsetHeight,
      dashboard.getBoundingClientRect().height
    ))

    // 动态计算安全像素比率，防止超长画布触发浏览器 Canvas 单边与总面积上限
    const safeScale = Math.min(2, Math.sqrt(48000000 / (EXPORT_STANDARD_WIDTH * targetHeight)))

    // 4. 使用 html2canvas 执行高清渲染，明确指定目标高度与视口高度一致
    const canvas = await html2canvas(dashboard, {
      useCORS: true,
      scale: safeScale,
      width: EXPORT_STANDARD_WIDTH,
      windowWidth: EXPORT_STANDARD_WIDTH,
      height: targetHeight,
      windowHeight: targetHeight,
      scrollX: 0,
      scrollY: 0,
      x: 0,
      y: 0,
      onclone: (clonedDocument) => {
        if (clonedDocument.defaultView) {
          clonedDocument.defaultView.scrollTo(0, 0)
        }
        const clonedDashboard = clonedDocument.querySelector('.dashboard-page')
        if (clonedDashboard) {
          clonedDashboard.classList.add('dashboard-page--export-standard')
          clonedDashboard.style.height = `${targetHeight}px`
          clonedDashboard.style.minHeight = `${targetHeight}px`
        }
        if (clonedDocument.body) {
          clonedDocument.body.classList.add('body--export-pdf-locked')
          clonedDocument.body.style.height = `${targetHeight}px`
          clonedDocument.body.style.minHeight = `${targetHeight}px`
        }
        // 隐藏下载按钮、缓存发布工具条、折叠按钮等交互控件
        const hideSelectors = [
          '.pdf-download-btn',
          '.dashboard-cache-controls',
          '.dashboard-cache-toast',
          '.collapse-btn',
          '.card-collapse-toolbar',
          '.pdf-export-loading-mask',
          '.dashboard-scope-chip:not(.is-selected)',
        ]
        hideSelectors.forEach((sel) => {
          clonedDocument.querySelectorAll(sel).forEach((el) => {
            el.style.display = 'none'
          })
        })
        injectPdfSafeSummaryIcons(clonedDocument)
      },
    })

    // 5. 生成高质量 JPEG 图片数据
    const imgData = canvas.toDataURL('image/jpeg', 0.95)
    const imgWidth = canvas.width
    const imgHeight = canvas.height

    // 6. 按标准 A4 宽度 (210mm) 等比例无缝生成长页 PDF
    const pdfWidth = 210
    const pdfHeight = (imgHeight * pdfWidth) / imgWidth

    const pdf = new jsPDF({
      orientation: 'p',
      unit: 'mm',
      format: [pdfWidth, pdfHeight],
    })

    pdf.addImage(imgData, 'JPEG', 0, 0, pdfWidth, pdfHeight)
    const targetBizDate = effectiveBizDate.value || bizDateInput.value || ''
    const formattedDate = targetBizDate.replace(/-/g, '.')
    pdf.save(`${formattedDate} 洁净能源集团生产日报数据看板（${northThreeScopeLabel.value}）.pdf`)
    recordDailyReportOperationLog(projectKey, {
      action_type: 'EXPORT_DASHBOARD_PDF',
      action_desc: `导出 ${formattedDate || '当前'} 洁净能源集团生产日报数据看板标准 PDF（${northThreeScopeLabel.value}）`,
      resource_id: `dashboard:${targetBizDate || 'latest'}`,
      after_value: { biz_date: targetBizDate, north_three_scope: northThreeScope.value, mode: 'standard_wide_pdf' },
    })
  } catch (err) {
    console.error('导出标准看板 PDF 失败:', err)
  } finally {
    // 7. 优雅还原状态与视口自适应
    dashboard.classList.remove('dashboard-page--export-standard')
    document.body.classList.remove('body--export-pdf-locked')
    await releaseFold()
    dailyTrendCollapsed.value = prevDailyTrendCollapsed
    isExportingPdf.value = false
    window.scrollTo(prevScrollX, prevScrollY)
    await nextTick()
    if (networkWaterCardRef.value?.renderBothCharts) {
      networkWaterCardRef.value.renderBothCharts()
    }
    if (jointEvalCardRef.value?.renderAllCharts) {
      jointEvalCardRef.value.renderAllCharts()
    }
    if (networkLossCardRef.value?.renderAllCharts) {
      networkLossCardRef.value.renderAllCharts()
    }
    // 再次触发 resize，使界面图表平滑恢复适配当前设备的真实屏幕尺寸
    window.dispatchEvent(new Event('resize'))
  }
}

// --- 顶部指标展示 ---
const resolveDailyValues = (bucket, targetDate) => {
  if (!bucket || typeof bucket !== 'object' || !targetDate) return undefined
  if (Object.prototype.hasOwnProperty.call(bucket, targetDate)) {
    return bucket[targetDate]
  }
  const normalizedTarget = normalizeDateKey(targetDate)
  return Object.entries(bucket).find(
    ([key]) => normalizeDateKey(key) === normalizedTarget,
  )?.[1]
}

const averageTemp = computed(() => {
  const pushDate = dashboardData.meta.pushDate || dashboardData.meta.showDate || ''
  const mainBucket =
    temperatureSection.value && typeof temperatureSection.value === 'object'
      ? temperatureSection.value['本期']
      : null
  if (!pushDate || !mainBucket || typeof mainBucket !== 'object') {
    return '—'
  }
  const values = resolveDailyValues(mainBucket, pushDate)
  const avg = calcAverageFromList(values)
  if (avg === null || Number.isNaN(avg)) {
    return '—'
  }
  const peerBucket =
    temperatureSection.value && typeof temperatureSection.value === 'object'
      ? temperatureSection.value['同期']
      : null
  const peerValues =
    peerBucket && typeof peerBucket === 'object'
      ? resolveDailyValues(peerBucket, pushDate) ??
        resolveDailyValues(peerBucket, dashboardData.meta.showDate || '')
      : undefined
  const peerAvg = calcAverageFromList(peerValues)
  if (peerAvg === null || Number.isNaN(peerAvg)) {
    return avg.toFixed(2)
  }
  const delta = Number((avg - peerAvg).toFixed(2))
  const sign = delta > 0 ? '+' : delta < 0 ? '' : ''
  return `${avg.toFixed(2)}（${sign}${delta}）`
})
const resolvePreferredMarginEntry = () => {
  const entries = Array.isArray(marginSeries.value) ? marginSeries.value : []
  if (!entries.length) {
    return undefined
  }
  for (const name of PREFERRED_GROUP_NAMES) {
    const entry = entries.find((item) => item.org === name)
    if (entry) {
      return entry
    }
  }
  return entries[0]
}

const primaryMarginHeadline = computed(() => {
  const entry = resolvePreferredMarginEntry()
  const current = normalizeMetricValue(entry?.marginCmpCoal)
  const peer = normalizeMetricValue(entry?.peerMarginCmpCoal)
  return buildCumulativeHeadline(current, peer, {
    digits: 2,
    deltaDigits: 2,
    unit: '万元',
  })
})

const primaryCoalHeadline = computed(() => {
  // 顶部当日卡片固定使用日口径，不随下方图表的累计范围切换。
  const current = getCoalStdBucket('本期')
  const peer = getCoalStdBucket('同期')
  const categories = [...new Set([...Object.keys(current), ...Object.keys(peer)])]
  const index = findPreferredIndex(categories)
  const currentValue = index !== -1 ? normalizeMetricValue(current[categories[index]]) : null
  const peerValue = index !== -1 ? normalizeMetricValue(peer[categories[index]]) : null
  return buildCumulativeHeadline(currentValue, peerValue, {
    digits: 1,
    deltaDigits: 1,
    unit: '吨标煤',
    useThousands: true,
  })
})

// --- 标煤耗量动态分解计划对比状态与逻辑 ---
// 动态分解计划自 26-27 供暖期正式加入，从 2026-11-01 开始启用展示
const DYNAMIC_PLAN_START_DATE = '2026-11-01'
const coalPlanComparisonData = ref(null)
const isStaticCoalPlanLoading = ref(false)
const isCoalPlanLoading = ref(false)
const coalPlanError = ref('')
let coalPlanRequestId = 0
const coalPlanCache = new Map()
let coalPlanPrefetchController = null

function prefetchAlternateCoalPlan(targetDate, currentScope) {
  if (dashboardDisposed || !targetDate || targetDate < DYNAMIC_PLAN_START_DATE) return
  const altScope = getAlternateScope(currentScope)
  const altKey = `${targetDate}::${altScope}`
  if (coalPlanCache.has(altKey)) return

  coalPlanPrefetchController?.abort()
  const controller = new AbortController()
  coalPlanPrefetchController = controller
  fetchCoalPlanComparison({
    projectKey,
    bizDate: targetDate,
    company: 'Group',
    northThreeScope: altScope,
    signal: controller.signal,
  })
    .then((res) => {
      if (dashboardDisposed || coalPlanPrefetchController !== controller || controller.signal.aborted) return
      if (res && res.ok) {
        coalPlanCache.set(altKey, res)
      }
    })
    .catch(() => {})
}

async function loadCoalPlanComparison(dateStr) {
  const requestId = ++coalPlanRequestId
  const targetDate = (dateStr || effectiveBizDate.value || '').trim()
  coalPlanError.value = ''
  isCoalPlanLoading.value = false
  if (!targetDate) {
    coalPlanComparisonData.value = null
    return
  }

  // 历史日期（早于 2026-11-01）不发起多余请求，直接设为非期间状态
  if (targetDate < DYNAMIC_PLAN_START_DATE) {
    coalPlanComparisonData.value = {
      in_plan_period: false,
      daily: { plan_value: null, status: 'out_of_period' },
      season: { cumulative_plan_value: null, status: 'out_of_period' },
    }
    return
  }

  const activeScope = normalizeScopeValue(northThreeScope.value)
  const cacheKey = `${targetDate}::${activeScope}`
  const cached = coalPlanCache.get(cacheKey)
  if (cached) {
    coalPlanComparisonData.value = cached
    prefetchAlternateCoalPlan(targetDate, activeScope)
    return
  }

  coalPlanComparisonData.value = null
  isCoalPlanLoading.value = true
  try {
    const res = await fetchCoalPlanComparison({
      projectKey,
      bizDate: targetDate,
      company: 'Group',
      northThreeScope: activeScope,
    })
    if (dashboardDisposed || requestId !== coalPlanRequestId) return
    if (res && res.ok) {
      coalPlanCache.set(cacheKey, res)
      coalPlanComparisonData.value = res
      prefetchAlternateCoalPlan(targetDate, activeScope)
    } else {
      throw new Error(res?.message || '计划数据响应异常')
    }
  } catch (err) {
    if (dashboardDisposed || requestId !== coalPlanRequestId) return
    console.warn('[dashboard] 获取标煤计划对比数据失败', err)
    coalPlanComparisonData.value = null
    coalPlanError.value = err instanceof Error ? err.message : String(err)
  } finally {
    if (!dashboardDisposed && requestId === coalPlanRequestId) isCoalPlanLoading.value = false
  }
}

watch(
  () => [effectiveBizDate.value, northThreeScope.value],
  ([newDate, scope]) => {
    if (!newDate || !scope) return
    loadCoalPlanComparison(newDate)
  },
  { immediate: true, flush: 'sync' },
)

const dailyCoalPlanSummary = computed(() => {
  const curDate = (effectiveBizDate.value || bizDateInput.value || '').trim()
  if (!curDate || curDate < DYNAMIC_PLAN_START_DATE) {
    return null
  }
  if (!coalPlanComparisonData.value || coalPlanComparisonData.value.in_plan_period === false) {
    return null
  }
  if (dashboardData.meta.pushDate !== curDate) return null
  const comp = coalPlanComparisonData.value?.daily
  if (!comp || comp.plan_value === null || comp.plan_value === undefined || comp.status === 'out_of_period' || comp.status === 'none') {
    return null
  }
  const planVal = Number(comp.plan_value)
  if (!Number.isFinite(planVal) || planVal <= 0) {
    return null
  }
  const actVal = Number.isFinite(primaryCoalHeadline.value?.value) ? Number(primaryCoalHeadline.value.value) : null
  const isDynamic = comp.status === 'dynamic'
  const isFallback = comp.status === 'fallback'

  const badgeText = isDynamic ? '动态计划' : (isFallback ? '均摊计划*' : '基准计划')
  const tooltip = isDynamic
    ? '基于 HDD20 供热度日与建议 k 模型动态分解的当日标煤计划'
    : (isFallback ? '当月全月气温待录入完整，当前基准为月计划按日均摊' : '当日计划基准')

  const planText = `${formatHeadlineNumber(planVal, 1, { useThousands: true })} 吨`

  let hasDiff = false
  let diff = null
  let diffClass = ''
  let diffText = ''
  let rateText = ''

  if (actVal !== null && planVal > 0) {
    hasDiff = true
    diff = actVal - planVal
    diffClass = diff > 0 ? 'sub-compare__diff--over' : 'sub-compare__diff--saved'
    const sign = diff > 0 ? '超 +' : '省 '
    diffText = `${sign}${formatHeadlineNumber(Math.abs(diff), 1, { useThousands: true })}`
    rateText = `${((actVal / planVal) * 100).toFixed(1)}%`
  }

  return {
    badgeText,
    tooltip,
    planText,
    hasDiff,
    diff,
    diffClass,
    diffText,
    rateText,
  }
})

const seasonCoalPlanSummary = computed(() => {
  const curDate = (effectiveBizDate.value || bizDateInput.value || '').trim()
  if (!curDate || curDate < DYNAMIC_PLAN_START_DATE) {
    return null
  }
  if (!coalPlanComparisonData.value || coalPlanComparisonData.value.in_plan_period === false) {
    return null
  }
  const comp = coalPlanComparisonData.value?.season
  if (dashboardData.meta.pushDate !== curDate) return null
  if (!comp || comp.cumulative_plan_value === null || comp.cumulative_plan_value === undefined || comp.status === 'out_of_period' || comp.status === 'none') {
    return null
  }
  const planVal = Number(comp.cumulative_plan_value)
  if (!Number.isFinite(planVal) || planVal <= 0) {
    return null
  }
  const totalPlan = Number.isFinite(comp.total_plan_value) ? Number(comp.total_plan_value) : null
  const actVal = Number.isFinite(cumulativeCoalHeadline.value?.value) ? Number(cumulativeCoalHeadline.value.value) : null
  const isDynamic = comp.status === 'dynamic'

  const totalPlanStr = totalPlan ? `${formatHeadlineNumber(totalPlan, 0, { useThousands: true })} 吨` : '—'
  const badgeText = isDynamic ? '动态累计计划' : '累计计划*'
  const tooltip = isDynamic
    ? `供暖期各日动态分解计划累计至当日（全期总计划：${totalPlanStr}）`
    : `供暖期计划累计至当日（含部分未录入全月气温月份均摊，全期总计划：${totalPlanStr}）`

  const planText = `${formatHeadlineNumber(planVal, 0, { useThousands: true })} 吨`

  let hasDiff = false
  let diff = null
  let diffClass = ''
  let diffText = ''
  let rateText = ''

  if (actVal !== null && planVal > 0) {
    hasDiff = true
    diff = actVal - planVal
    diffClass = diff > 0 ? 'sub-compare__diff--over' : 'sub-compare__diff--saved'
    const sign = diff > 0 ? '超 +' : '省 '
    diffText = `${sign}${formatHeadlineNumber(Math.abs(diff), 0, { useThousands: true })}`
    rateText = `${((actVal / planVal) * 100).toFixed(1)}%`
  }

  return {
    badgeText,
    tooltip,
    planText,
    hasDiff,
    diff,
    diffClass,
    diffText,
    rateText,
  }
})

const primaryComplaintHeadline = computed(() => buildComplaintHeadlineByMetric(complaintMetricOrder[0]))
const primaryNetComplaintHeadline = computed(() => buildComplaintHeadlineByMetric('当日净投诉量'))

const chartPalette = ref(['#2563eb', '#38bdf8', '#10b981', '#f97316', '#facc15', '#ec4899'])

const pageStyles = computed(() => {
  const colors = chartPalette.value
  const primary = colors[0] || '#2563eb'
  const secondary = colors[1] || '#38bdf8'
  const accent = colors[3] || '#f97316'
  return {
    '--dashboard-table-border': `linear-gradient(90deg, ${primary}, ${accent})`,
    '--dashboard-table-header': `linear-gradient(135deg, ${primary}1A, ${secondary}0F)`,
    '--dashboard-table-hover': `${primary}12`,
    '--dashboard-border-color': `${primary}30`,
  }
})

onMounted(() => {
  const candidate = window.echarts?.config?.color
  if (Array.isArray(candidate) && candidate.length) {
    chartPalette.value = candidate
  }
})

// ==================== 电力现货与调度看板数据联动 ====================
const router = useRouter()
const spotElecLoading = ref(false)
const spotElecError = ref('')
let spotElecRequestId = 0
const spotElecSummary = ref(null)
const spotElecPoints = ref([])

const dispatchLoading = ref(false)
const dispatchError = ref('')
let dispatchRequestId = 0
const dispatchReport = ref(null)

const navToSpotElectricity = () => {
  if (router) {
    router.push(`/projects/${projectKey}/pages/spot_electricity?pageName=电力现货市场`)
  }
}

const navToDispatchInfo = () => {
  if (router) {
    router.push(`/projects/${projectKey}/pages/dispatch_info?pageName=调度信息`)
  }
}

const formatSpotNum = (val) => {
  if (val === null || val === undefined || isNaN(val)) return '—'
  return Number(val).toFixed(2)
}

const formatTemp = (val) => {
  if (val === null || val === undefined || isNaN(val)) return '—'
  return Number(val).toFixed(1)
}

const formatFlow = (val) => {
  if (val === null || val === undefined || isNaN(val)) return '—'
  return Number(val).toLocaleString('zh-CN', { maximumFractionDigits: 0 })
}

const formatNegativePercent = (val) => {
  if (val === null || val === undefined || isNaN(val)) return '0.0'
  const pct = (Number(val) / 96) * 100
  return pct.toFixed(1)
}

const spotElecExtraText = computed(() => {
  if (!spotElecSummary.value) return '单位：元/MWh'
  const count = spotElecSummary.value.point_count || 0
  return `96点覆盖率：${count}/96`
})

const hasSpotPoints = computed(() => {
  return Array.isArray(spotElecPoints.value) && spotElecPoints.value.length > 0
})

const spotElecChartOpt = computed(() => {
  const points = spotElecPoints.value || []
  if (!points.length) return {}

  const xData = points.map(p => p.time_label || '')
  const rtData = points.map(p => (p.real_time_price != null ? Number(p.real_time_price) : null))
  const daData = points.map(p => (p.day_ahead_price != null ? Number(p.day_ahead_price) : null))

  return {
    tooltip: {
      trigger: 'axis',
      axisPointer: { type: 'line', lineStyle: { color: 'rgba(255,255,255,0.25)', type: 'dashed' } },
      backgroundColor: 'rgba(15, 23, 42, 0.94)',
      borderColor: '#334155',
      textStyle: { color: '#f8fafc', fontSize: 13 },
      formatter: (params) => {
        if (!params || !params.length) return ''
        const time = params[0].axisValue
        let html = `<div style="font-weight:700;margin-bottom:6px;color:#e2e8f0;font-size:13px;">交易时点：${time}</div>`
        params.forEach(item => {
          const valStr = item.value != null ? `${Number(item.value).toFixed(2)} 元/MWh` : '—'
          html += `<div style="display:flex;justify-content:space-between;gap:16px;font-size:12px;margin-top:3px;">
            <span>${item.marker} ${item.seriesName}</span>
            <strong style="color:#ffffff;">${valStr}</strong>
          </div>`
        })
        return html
      }
    },
    legend: {
      top: 4,
      right: 8,
      itemWidth: 16,
      itemHeight: 5,
      textStyle: { color: '#64748b', fontSize: 12 },
      data: ['实时电价', '日前电价']
    },
    grid: {
      top: 36,
      right: 16,
      bottom: 26,
      left: 55
    },
    xAxis: {
      type: 'category',
      data: xData,
      boundaryGap: false,
      axisLine: { lineStyle: { color: '#cbd5e1' } },
      axisLabel: {
        color: '#64748b',
        fontSize: 12,
        interval: 15
      }
    },
    yAxis: {
      type: 'value',
      name: '元/MWh',
      nameTextStyle: { color: '#64748b', fontSize: 12, padding: [0, 0, 4, 0] },
      splitLine: { lineStyle: { color: 'rgba(226, 232, 240, 0.8)' } },
      axisLabel: { color: '#64748b', fontSize: 12 }
    },
    series: [
      {
        name: '实时电价',
        type: 'line',
        smooth: true,
        showSymbol: false,
        itemStyle: { color: '#f97316' },
        lineStyle: { width: 2, color: '#f97316' },
        areaStyle: {
          color: {
            type: 'linear',
            x: 0, y: 0, x2: 0, y2: 1,
            colorStops: [
              { offset: 0, color: 'rgba(249, 115, 22, 0.35)' },
              { offset: 1, color: 'rgba(249, 115, 22, 0.02)' }
            ]
          }
        },
        markLine: {
          silent: true,
          symbol: 'none',
          data: [
            {
              yAxis: 0,
              lineStyle: { color: '#ef4444', type: 'dashed', width: 1.2 },
              label: { formatter: '0元分界', position: 'insideEndBottom', color: '#ef4444', fontSize: 10 }
            }
          ]
        },
        data: rtData
      },
      {
        name: '日前电价',
        type: 'line',
        smooth: true,
        showSymbol: false,
        itemStyle: { color: '#38bdf8' },
        lineStyle: { width: 1.5, type: 'dashed', color: '#38bdf8' },
        data: daData
      }
    ]
  }
})

// 调度数据衍生计算
const keyFirstStations = computed(() => {
  if (!dispatchReport.value || !Array.isArray(dispatchReport.value.first_stations)) return []
  return dispatchReport.value.first_stations.slice(0, 3)
})

// 严格校验是否为清晰、有效的生产调度操作事件（彻底过滤无时间、工期施工残片及套话）
function isValidDispatchOperation(ev) {
  if (!ev) return false
  if (ev.is_ticket) return false

  // 1. 严格检查发生时间点：必须存在且具备有效时间格式（禁止缺失、'--:--' 或无时间点）
  const time = String(ev.time || ev.time_str || '').trim()
  if (!time || time === '--:--' || time === '-' || time === 'null' || time === 'undefined') {
    return false
  }
  // 必须包含至少一个时分格式或有效时间标记（如 14:15, 8:30, 08点等）
  if (!/\d{1,2}[:：点时]\d{1,2}|\b\d{1,2}:\d{2}\b/.test(time)) {
    return false
  }

  // 2. 检查事件描述内容
  const desc = String(ev.raw_description || ev.content || '').trim()
  if (!desc || desc.length < 4) return false

  // 3. 彻底过滤纯工期/抢修施工时间段残片（如“工期29/10.6:00至29/10.24:00”）
  if (/^工期/i.test(desc) || /^时间[:：]/i.test(desc)) return false
  if (/工期\s*[\d/.:~ -]+至[\d/.:~ -]+/i.test(desc)) return false

  // 4. 彻底过滤单纯的抢修/检修恢复时间报告（如“21/3 5:00,21日00:28恢复”）
  if (/^[\d/.:~ -]+(?:恢复|结束|完毕)/.test(desc) || /^(?:已恢复|于[\d/.:~ -]+恢复)/.test(desc)) return false

  // 5. 过滤包含工作票、抢修标签等非调度操作残留
  if (/工作票|抢修/i.test(desc)) return false

  // 6. 过滤泛化日常例行套话（无具体设备动作的空洞公文描述）
  if (/^(?:热源厂|管网|系统|设备)?(?:、高温水网|及蒸汽管网)?(?:运行正常|无异常|正常运行)[。.]?$/.test(desc)) {
    return false
  }

  return true
}

// 解析调度事件时间并转为统一的分钟数（用于时间先后升序排序）
function getDispatchEventMinutes(ev, bizDateStr) {
  if (!ev) return Infinity
  const timeStr = String(ev.time || ev.time_str || '').trim()
  if (!timeStr) return Infinity

  // 1. 匹配显式带“日/号”的跨天格式，例如 "10日1:12"、"3日 02:00"、"15日3:40"
  const dayMatch = timeStr.match(/(?:^|[^\d])(\d{1,2})\s*[日号]\s*(\d{1,2})[:：点时](\d{1,2})?/)
  if (dayMatch) {
    const eventDay = parseInt(dayMatch[1], 10)
    const h = parseInt(dayMatch[2], 10)
    const m = parseInt(dayMatch[3] || '0', 10)

    let dayOffset = 0
    if (bizDateStr) {
      const parts = bizDateStr.split('-')
      if (parts.length === 3) {
        const bizDay = parseInt(parts[2], 10)
        let diff = eventDay - bizDay
        // 处理月末跨月（如 31日跨到次月 1日 diff 为 -30；1日回溯到上月末 31日 diff 为 30）
        if (diff < -20) diff = 1
        else if (diff > 20) diff = -1
        dayOffset = diff
      }
    }
    return (dayOffset * 24 + h) * 60 + m
  }

  // 2. 标准时分匹配，如 "08:30"、"8:00"、"14:15"、"22:17"、"8点30"
  const hmMatch = timeStr.match(/(\d{1,2})[:：点时](\d{1,2})?/)
  if (hmMatch) {
    const h = parseInt(hmMatch[1], 10)
    const m = parseInt(hmMatch[2] || '0', 10)
    return h * 60 + m
  }

  return Infinity
}

// 纯生产运行调度事件，严格筛选清晰有效的指令与操作，并按发生时间先后升序排列
const pureDispatchEvents = computed(() => {
  if (!dispatchReport.value) return []
  const list = dispatchReport.value.operations_and_tickets || dispatchReport.value.operations || []
  const filtered = list.filter(isValidDispatchOperation)
  const currentBizDate = effectiveBizDate.value || dispatchReport.value.biz_date || ''

  return [...filtered]
    .map((ev, index) => ({ ev, index, mins: getDispatchEventMinutes(ev, currentBizDate) }))
    .sort((a, b) => (a.mins !== b.mins ? a.mins - b.mins : a.index - b.index))
    .map(item => item.ev)
})

// 异步数据获取
async function fetchSpotElectricityData(date) {
  const requestId = ++spotElecRequestId
  spotElecSummary.value = null
  spotElecPoints.value = []
  spotElecError.value = ''
  spotElecLoading.value = false
  if (!date) return
  spotElecLoading.value = true
  try {
    const [summaryRes, pointsRes] = await Promise.all([
      getSpotElectricitySummary(projectKey, date, date),
      getSpotElectricityPoints(projectKey, { date })
    ])
    if (dashboardDisposed || requestId !== spotElecRequestId) return
    if (!summaryRes?.ok || !pointsRes?.ok) throw new Error(summaryRes?.message || pointsRes?.message || '现货接口响应异常')
    if (summaryRes && summaryRes.ok && summaryRes.data) {
      spotElecSummary.value = summaryRes.data
    } else {
      spotElecSummary.value = null
    }
    if (pointsRes && pointsRes.ok && Array.isArray(pointsRes.items)) {
      spotElecPoints.value = pointsRes.items
    } else {
      spotElecPoints.value = []
    }
  } catch (err) {
    if (dashboardDisposed || requestId !== spotElecRequestId) return
    console.error('[DashBoard] 拉取电力现货数据失败:', err)
    spotElecSummary.value = null
    spotElecPoints.value = []
    spotElecError.value = err instanceof Error ? err.message : String(err)
  } finally {
    if (!dashboardDisposed && requestId === spotElecRequestId) spotElecLoading.value = false
  }
}

async function fetchDispatchInfoData(date) {
  const requestId = ++dispatchRequestId
  dispatchReport.value = null
  dispatchError.value = ''
  dispatchLoading.value = false
  if (!date) {
    dispatchReport.value = null
    return
  }
  dispatchLoading.value = true
  try {
    // 严格按看板设定的业务日期查询该日调度信息，该日无信息则置空，不借用其他日期
    const res = await queryDispatchData(projectKey, { biz_date: date, limit: 1 })
    if (dashboardDisposed || requestId !== dispatchRequestId) return
    if (res?.ok === false) throw new Error(res.message || '调度接口响应异常')
    const items = (res && (res.items || res.data)) || []
    if (items.length > 0) {
      dispatchReport.value = items[0]
    } else {
      dispatchReport.value = null
    }
  } catch (err) {
    if (dashboardDisposed || requestId !== dispatchRequestId) return
    console.error('[DashBoard] 拉取调度信息数据失败:', err)
    dispatchReport.value = null
    dispatchError.value = err instanceof Error ? err.message : String(err)
  } finally {
    if (!dashboardDisposed && requestId === dispatchRequestId) dispatchLoading.value = false
  }
}

watch(
  () => effectiveBizDate.value,
  (newDate) => {
    fetchSpotElectricityData(newDate)
    fetchDispatchInfoData(newDate)
  },
  { immediate: true, flush: 'sync' }
)
</script>

<style scoped>
.dashboard-skeleton {
  width: 100%;
}
.skeleton-summary-card,
.skeleton-panel {
  padding: 22px;
  background: #fff;
  border: 1px solid #e2e8f0;
  border-radius: 16px;
}
.skeleton-card-title {
  margin-bottom: 20px;
  color: #64748b;
  font-size: 14px;
}
.skeleton-bar {
  background: #e2e8f0;
  border-radius: 6px;
  animation: dashboard-skeleton-pulse 1.6s ease-in-out infinite;
}
.skeleton-bar--value {
  width: 65%;
  height: 32px;
  margin-bottom: 14px;
}
.skeleton-bar--detail {
  width: 40%;
  height: 12px;
}
.skeleton-panel-grid {
  display: grid;
  grid-template-columns: repeat(2, minmax(0, 1fr));
  gap: 18px;
}
.skeleton-bar--chart {
  width: 100%;
  height: 220px;
}
@keyframes dashboard-skeleton-pulse {
  50% { opacity: 0.45; }
}
@media (max-width: 767px) {
  .skeleton-panel-grid { grid-template-columns: 1fr; }
}
@media (prefers-reduced-motion: reduce) {
  .skeleton-bar { animation: none; }
}
.dashboard-request-error {
  margin: 12px 0;
  padding: 12px 16px;
  color: #991b1b;
  background: #fef2f2;
  border: 1px solid #fecaca;
  border-radius: 8px;
}
.dashboard-page {
  min-height: 100vh;
  background: #f8fafc;
  padding: 24px;
  display: flex;
  flex-direction: column;
}

@media (min-width: 768px) {
  .dashboard-page {
    padding: 32px;
  }
}

.dashboard-header {
  display: flex;
  flex-direction: column;
  gap: 12px;
  margin-bottom: 24px;
}

@media (min-width: 768px) {
  .dashboard-header {
    flex-direction: row;
    flex-wrap: wrap;
    align-items: flex-end;
    justify-content: space-between;
    gap: 16px;
  }
}

.dashboard-header__info {
  display: flex;
  flex-direction: column;
  gap: 12px;
  min-width: 0;
}

@media (min-width: 768px) {
  .dashboard-header__info {
    flex-direction: row;
    align-items: flex-end;
    gap: 28px;
  }
}

.dashboard-header__titles {
  display: flex;
  flex-direction: column;
  gap: 6px;
}

.dashboard-header__title {
  margin: 0;
  font-size: 26px;
  font-weight: 700;
  letter-spacing: -0.02em;
  color: #1f2937;
  line-height: 1.2;
}

@media (min-width: 1024px) {
  .dashboard-header__title {
    font-size: 32px;
  }
}

.dashboard-header__subtitle {
  font-size: 14px;
  color: #64748b;
}

.dashboard-header__actions {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 12px;
  background: rgba(255, 255, 255, 0.6);
  padding: 12px 16px;
  border-radius: 12px;
  box-shadow: 0 6px 20px rgba(15, 23, 42, 0.06);
}

.dashboard-scope-group {
  display: inline-flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 8px;
  margin-top: 4px;
  width: fit-content;
  max-width: 100%;
  padding: 5px 10px;
  border: 1px solid #e2e8f0;
  border-radius: 10px;
  background: rgba(255, 255, 255, 0.85);
  box-shadow: 0 2px 8px rgba(15, 23, 42, 0.04);
}

.dashboard-scope-group__label {
  font-size: 12px;
  font-weight: 600;
  color: #475569;
  white-space: nowrap;
}

.dashboard-scope-group__options {
  display: inline-flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 6px;
}

.dashboard-scope-group__meta {
  font-size: 12px;
  color: #64748b;
  white-space: nowrap;
  padding-left: 6px;
  border-left: 1px solid #e2e8f0;
}

.dashboard-scope-chip {
  display: inline-flex;
  align-items: center;
  gap: 5px;
  padding: 3px 10px;
  border: 1px solid #cbd5e1;
  border-radius: 999px;
  background: #ffffff;
  color: #475569;
  font-size: 12px;
  font-weight: 500;
  white-space: nowrap;
  cursor: pointer;
  user-select: none;
  transition: all 0.16s ease;
}

.dashboard-scope-chip input[type="radio"] {
  margin: 0;
  accent-color: #2563eb;
  cursor: pointer;
}

.dashboard-scope-chip:hover:not(.is-disabled) {
  border-color: #93c5fd;
  color: #1e40af;
}

.dashboard-scope-chip.is-disabled {
  opacity: 0.52;
  cursor: not-allowed;
  background: #f8fafc;
}

.dashboard-scope-chip.is-disabled input[type="radio"] {
  cursor: not-allowed;
}

.dashboard-scope-chip.is-selected {
  background: #eff6ff;
  border-color: #2563eb;
  color: #1d4ed8;
  font-weight: 600;
  box-shadow: 0 1px 3px rgba(37, 99, 235, 0.14);
}

.dashboard-cache-controls {
  display: flex;
  flex-direction: column;
  gap: 6px;
  min-width: 220px;
}

.dashboard-cache-buttons {
  display: flex;
  flex-wrap: wrap;
  gap: 8px;
}

.cache-days-control {
  display: inline-flex;
  align-items: center;
  gap: 6px;
  padding: 4px 8px;
  border: 1px solid #cbd5e1;
  border-radius: 8px;
  background: #f8fafc;
  color: #0f172a;
  font-size: 12px;
}

.cache-days-control select {
  border: 1px solid #cbd5e1;
  border-radius: 6px;
  padding: 2px 4px;
  background: #fff;
  color: #0f172a;
  font-size: 12px;
}

.cache-btn {
  padding: 6px 12px;
  border-radius: 8px;
  border: 1px solid #c7d2fe;
  background: #eef2ff;
  color: #1e1b4b;
  font-size: 13px;
  cursor: pointer;
  transition: all 0.2s ease;
}

.cache-btn:disabled {
  opacity: 0.45;
  cursor: not-allowed;
}

.cache-btn:not(:disabled):hover {
  background: #dbeafe;
  border-color: #93c5fd;
}

.cache-btn--danger {
  border-color: #fecdd3;
  background: #ffe4e6;
  color: #9f1239;
}

.cache-btn--danger:not(:disabled):hover {
  background: #fecdd3;
}

.cache-btn--warning {
  border-color: #fde68a;
  background: #fef3c7;
  color: #92400e;
}

.cache-btn--warning:not(:disabled):hover {
  background: #fde68a;
}

.cache-btn--info {
  border-color: #bae6fd;
  background: #e0f2fe;
  color: #075985;
}

.cache-btn--info:not(:disabled):hover {
  background: #bae6fd;
}

.dashboard-cache-toast {
  display: inline-flex;
  align-items: center;
  gap: 8px;
  padding: 4px 12px;
  background: #f0fdf4;
  border: 1px solid #bbf7d0;
  border-radius: 999px;
  color: #15803d;
  font-size: 12px;
  font-weight: 600;
  box-shadow: 0 2px 6px rgba(22, 163, 74, 0.12);
  margin-top: 4px;
}

.dashboard-cache-toast__close {
  border: none;
  background: transparent;
  color: #15803d;
  font-size: 14px;
  font-weight: 700;
  cursor: pointer;
  line-height: 1;
  padding: 0;
  opacity: 0.7;
}

.dashboard-cache-toast__close:hover {
  opacity: 1;
}
/* ==========================================================================
   气温数据导入与核验弹窗 (现代交互升级)
   ========================================================================== */
.temp-import-modal {
  position: fixed;
  z-index: 9999;
  inset: 0;
  display: flex;
  align-items: center;
  justify-content: center;
  padding: 16px;
  animation: tempModalFadeIn 0.2s cubic-bezier(0.16, 1, 0.3, 1);
}

@keyframes tempModalFadeIn {
  from { opacity: 0; }
  to { opacity: 1; }
}

.temp-import-modal__mask {
  position: absolute;
  inset: 0;
  background: rgba(15, 23, 42, 0.55);
  backdrop-filter: blur(6px);
}

.temp-import-modal__panel {
  position: relative;
  z-index: 1;
  width: min(840px, 95vw);
  max-height: 88vh;
  background: #ffffff;
  border-radius: 16px;
  box-shadow: 0 24px 48px -12px rgba(15, 23, 42, 0.25), 0 0 0 1px rgba(15, 23, 42, 0.08);
  display: flex;
  flex-direction: column;
  overflow: hidden;
}

.temp-import-modal__header {
  display: flex;
  justify-content: space-between;
  align-items: center;
  padding: 16px 22px;
  background: #f8fafc;
  border-bottom: 1px solid #e2e8f0;
}

.temp-import-modal__title-wrap {
  display: flex;
  align-items: center;
  gap: 10px;
  flex-wrap: wrap;
}

.temp-import-modal__icon {
  font-size: 22px;
  line-height: 1;
}

.temp-import-modal__header h3 {
  margin: 0;
  font-size: 18px;
  font-weight: 700;
  color: #0f172a;
  letter-spacing: -0.01em;
}

.temp-import-modal__time-tag {
  font-size: 12px;
  color: #64748b;
  background: #e2e8f0;
  padding: 2px 8px;
  border-radius: 999px;
  font-weight: 500;
}

.temp-import-modal__close {
  border: none;
  background: transparent;
  color: #94a3b8;
  font-size: 24px;
  cursor: pointer;
  line-height: 1;
  width: 32px;
  height: 32px;
  border-radius: 8px;
  display: flex;
  align-items: center;
  justify-content: center;
  transition: all 0.15s ease;
}

.temp-import-modal__close:hover {
  background: #e2e8f0;
  color: #0f172a;
}

.temp-import-modal__content {
  overflow-y: auto;
  flex: 1 1 auto;
  padding: 18px 22px;
  display: flex;
  flex-direction: column;
  gap: 16px;
}

/* 顶部概览四宫格卡片 */
.temp-summary-grid {
  display: grid;
  grid-template-columns: 1.4fr 1fr 1fr 1.2fr;
  gap: 12px;
}

@media (max-width: 640px) {
  .temp-summary-grid {
    grid-template-columns: repeat(2, 1fr);
  }
}

.temp-summary-card {
  background: #f8fafc;
  border: 1px solid #e2e8f0;
  border-radius: 12px;
  padding: 12px 14px;
  display: flex;
  flex-direction: column;
  gap: 4px;
  transition: all 0.2s ease;
}

.temp-summary-card:hover {
  border-color: #cbd5e1;
  background: #f1f5f9;
}

.temp-summary-card__label {
  font-size: 11.5px;
  font-weight: 600;
  color: #64748b;
  text-transform: uppercase;
  letter-spacing: 0.04em;
}

.temp-summary-card__value {
  font-size: 20px;
  font-weight: 700;
  color: #0f172a;
  line-height: 1.2;
}

.temp-summary-card__value--date {
  font-size: 13.5px;
  font-weight: 600;
  color: #334155;
  margin-top: 2px;
}

.temp-summary-card__unit {
  font-size: 12px;
  font-weight: 500;
  color: #64748b;
}

.temp-summary-card--warn {
  background: #fffbeb;
  border-color: #fde68a;
}

.temp-summary-card--warn .temp-summary-card__label {
  color: #b45309;
}

.status-num-warn {
  color: #d97706;
}

.temp-summary-card--success {
  background: #f0fdf4;
  border-color: #bbf7d0;
}

.temp-summary-card--success .temp-summary-card__label {
  color: #15803d;
}

.status-text-success {
  color: #16a34a;
  font-size: 17px;
}

/* 重合时段提示条 */
.temp-import-info-bar {
  background: #f0f9ff;
  border: 1px solid #bae6fd;
  border-radius: 8px;
  padding: 8px 12px;
  font-size: 12.5px;
  color: #0369a1;
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 8px;
  flex-wrap: wrap;
}

.temp-import-info-bar__hint {
  color: #0284c7;
  font-size: 12px;
  opacity: 0.88;
}

/* 明细区域 */
.temp-import-details-box {
  border: 1px solid #e2e8f0;
  border-radius: 12px;
  overflow: hidden;
  background: #ffffff;
}

.temp-import-details-header {
  display: flex;
  justify-content: space-between;
  align-items: center;
  padding: 10px 14px;
  background: #f8fafc;
  border-bottom: 1px solid #e2e8f0;
  flex-wrap: wrap;
  gap: 8px;
}

.temp-import-details-title {
  font-size: 13.5px;
  font-weight: 700;
  color: #1e293b;
  display: flex;
  align-items: baseline;
  gap: 4px;
}

.temp-import-details-count {
  font-size: 12px;
  font-weight: normal;
  color: #64748b;
}

.temp-import-filter-tabs {
  display: flex;
  background: #e2e8f0;
  padding: 2px;
  border-radius: 8px;
  gap: 2px;
}

.temp-filter-btn {
  border: none;
  background: transparent;
  padding: 4px 10px;
  font-size: 12px;
  font-weight: 600;
  color: #475569;
  border-radius: 6px;
  cursor: pointer;
  display: flex;
  align-items: center;
  gap: 6px;
  transition: all 0.15s ease;
}

.temp-filter-btn:hover {
  color: #0f172a;
}

.temp-filter-btn--active {
  background: #ffffff;
  color: #0f172a;
  box-shadow: 0 1px 3px rgba(15, 23, 42, 0.1);
}

.filter-dot {
  width: 6px;
  height: 6px;
  border-radius: 50%;
}

.filter-dot--warn {
  background: #f59e0b;
}

.filter-dot--all {
  background: #3b82f6;
}

/* 全一致卡片 */
.temp-import-matched-state {
  padding: 28px 16px;
  text-align: center;
  background: #fcfdfd;
  display: flex;
  flex-direction: column;
  align-items: center;
  gap: 8px;
}

.matched-badge {
  display: inline-flex;
  align-items: center;
  gap: 6px;
  padding: 6px 14px;
  background: #ecfdf5;
  border: 1px solid #a7f3d0;
  border-radius: 999px;
  color: #065f46;
  font-size: 14px;
  font-weight: 700;
}

.matched-desc {
  margin: 0;
  font-size: 13px;
  color: #64748b;
  max-width: 460px;
}

.matched-action-btn {
  margin-top: 6px;
  border: none;
  background: transparent;
  color: #2563eb;
  font-size: 12.5px;
  font-weight: 600;
  cursor: pointer;
  text-decoration: underline;
  text-underline-offset: 3px;
}

.matched-action-btn:hover {
  color: #1d4ed8;
}

/* 表格容器（限高滚动，固定表头） */
.temp-import-table-wrap {
  max-height: 260px;
  overflow-y: auto;
  scrollbar-width: thin;
  scrollbar-color: #cbd5e1 #f8fafc;
}

.temp-import-table-wrap::-webkit-scrollbar {
  width: 6px;
  height: 6px;
}

.temp-import-table-wrap::-webkit-scrollbar-thumb {
  background: #cbd5e1;
  border-radius: 4px;
}

.temp-import-table {
  width: 100%;
  border-collapse: collapse;
  text-align: left;
  font-size: 12.5px;
}

.temp-import-table th {
  position: sticky;
  top: 0;
  z-index: 2;
  background: #f8fafc;
  color: #475569;
  font-weight: 600;
  padding: 8px 12px;
  border-bottom: 1px solid #e2e8f0;
  white-space: nowrap;
}

.temp-import-table td {
  padding: 7px 12px;
  border-bottom: 1px solid #f1f5f9;
  color: #334155;
  font-variant-numeric: tabular-nums;
}

.temp-import-table tbody tr:hover {
  background: #f8fafc;
}

.temp-row--diff {
  background: #fff8f8;
}

.temp-row--diff:hover {
  background: #fee2e2 !important;
}

.col-time {
  font-weight: 600;
  color: #1e293b;
}

.col-val {
  font-weight: 500;
}

.col-delta {
  font-weight: 700;
}

.delta--high {
  color: #dc2626;
}

.delta--low {
  color: #2563eb;
}

.delta--zero {
  color: #94a3b8;
  font-weight: normal;
}

/* 状态标签 */
.status-tag {
  display: inline-block;
  padding: 2px 7px;
  border-radius: 4px;
  font-size: 11px;
  font-weight: 600;
  line-height: 1.2;
}

.status-tag--diff {
  background: #fef2f2;
  color: #b91c1c;
  border: 1px solid #fecaca;
}

.status-tag--same {
  background: #f0fdf4;
  color: #15803d;
  border: 1px solid #bbf7d0;
}

.status-tag--new {
  background: #eff6ff;
  color: #1d4ed8;
  border: 1px solid #bfdbfe;
}

/* 入库反馈提示横幅 */
.temp-import-write-banner {
  background: #ecfdf5;
  border: 1px solid #a7f3d0;
  color: #065f46;
  border-radius: 8px;
  padding: 8px 12px;
  font-size: 13px;
  font-weight: 600;
  display: flex;
  align-items: center;
  gap: 8px;
}

.temp-import-write-banner--error {
  background: #fef2f2;
  border-color: #fecaca;
  color: #b91c1c;
}

/* 入库成功完成态卡片 */
.temp-import-success-panel {
  padding: 42px 24px;
  display: flex;
  flex-direction: column;
  align-items: center;
  text-align: center;
  gap: 12px;
}

.temp-import-success-panel .success-icon-badge {
  font-size: 44px;
  line-height: 1;
}

.temp-import-success-panel .success-title {
  margin: 0;
  font-size: 20px;
  font-weight: 700;
  color: #0f172a;
}

.temp-import-success-panel .success-desc {
  margin: 0;
  font-size: 14px;
  color: #166534;
  background: #f0fdf4;
  border: 1px solid #bbf7d0;
  padding: 8px 18px;
  border-radius: 999px;
  font-weight: 600;
}

.temp-import-success-panel .success-hint {
  font-size: 12.5px;
  color: #64748b;
  margin-top: 4px;
}

/* 底部操作栏 */
.temp-import-modal__actions {
  display: flex;
  justify-content: space-between;
  align-items: center;
  padding: 14px 22px;
  background: #f8fafc;
  border-top: 1px solid #e2e8f0;
  gap: 12px;
  flex-wrap: wrap;
}

.temp-import-actions__hint {
  font-size: 12px;
  color: #64748b;
  flex: 1 1 240px;
}

.temp-import-actions__buttons {
  display: flex;
  gap: 10px;
  align-items: center;
}

.temp-import-btn {
  padding: 8px 18px;
  font-size: 13.5px;
  font-weight: 600;
  border-radius: 8px;
  cursor: pointer;
  transition: all 0.15s ease;
  border: 1px solid transparent;
}

.temp-import-btn--secondary {
  background: #ffffff;
  border-color: #cbd5e1;
  color: #475569;
}

.temp-import-btn--secondary:hover:not(:disabled) {
  background: #f1f5f9;
  color: #0f172a;
  border-color: #94a3b8;
}

.temp-import-btn--primary {
  background: #2563eb;
  color: #ffffff;
  box-shadow: 0 2px 4px rgba(37, 99, 235, 0.2);
}

.temp-import-btn--primary:hover:not(:disabled) {
  background: #1d4ed8;
  box-shadow: 0 4px 6px rgba(37, 99, 235, 0.3);
}

.temp-import-btn:disabled {
  opacity: 0.6;
  cursor: not-allowed;
}

.log-modal {
  position: fixed;
  z-index: 10000;
  inset: 0;
  display: flex;
  align-items: center;
  justify-content: center;
}
.log-modal__mask {
  position: absolute;
  inset: 0;
  background: rgba(0, 0, 0, 0.4);
}
.log-modal__panel {
  position: relative;
  z-index: 1;
  width: min(600px, 90vw);
  height: 70vh;
  background: #fff;
  border-radius: 10px;
  box-shadow: 0 10px 30px rgba(0, 0, 0, 0.2);
  display: flex;
  flex-direction: column;
  overflow: hidden;
}
.log-modal__header {
  display: flex;
  justify-content: space-between;
  align-items: center;
  padding: 16px 20px;
  border-bottom: 1px solid #f0f0f0;
}
.log-modal__header h3 {
  margin: 0;
  font-size: 16px;
  color: #1f2937;
}
.log-modal__close {
  border: none;
  background: transparent;
  font-size: 20px;
  cursor: pointer;
  line-height: 1;
  color: #9ca3af;
}
.log-modal__content {
  flex: 1;
  min-height: 0;
  display: flex;
  flex-direction: column;
  gap: 14px;
  padding: 16px;
  background: #f8fafc;
}
.log-modal__footer {
  padding: 12px 20px;
  border-top: 1px solid #f0f0f0;
  display: flex;
  justify-content: flex-end;
  gap: 10px;
}
.log-modal__empty {
  text-align: center;
  color: #94a3b8;
  padding: 40px 0;
}
.log-list {
  flex: 1;
  min-height: 0;
  overflow-y: auto;
  padding-right: 4px;
  display: flex;
  flex-direction: column;
  gap: 8px;
}
.log-item {
  display: flex;
  gap: 12px;
  font-family: ui-monospace, SFMono-Regular, Menlo, Monaco, Consolas, monospace;
  font-size: 12px;
  line-height: 1.5;
}
.log-item__time {
  color: #64748b;
  flex-shrink: 0;
  width: 60px;
}
.log-item__text {
  color: #334155;
  word-break: break-all;
}
.cache-btn--primary {
  background: #2563eb;
  color: white;
  border-color: #2563eb;
}
.cache-btn--primary:hover {
  background: #1d4ed8;
  border-color: #1d4ed8;
}

.dashboard-cache-status {
  font-size: 12px;
  color: #475569;
  display: flex;
  gap: 12px;
  flex-wrap: wrap;
}

.dashboard-cache-message {
  font-size: 12px;
  color: #dc2626;
}

.dashboard-cache-progress {
  font-size: 12px;
  color: #2563eb;
}

.daily-trend-toolbar {
  display: flex;
  flex-direction: column;
  gap: 8px;
  margin-bottom: 12px;
}

@media (min-width: 768px) {
  .daily-trend-toolbar {
    flex-direction: row;
    align-items: center;
    justify-content: space-between;
  }
}

.daily-trend-range {
  font-size: 13px;
  font-weight: 600;
  color: #0f172a;
}

.daily-trend-actions {
  display: flex;
  align-items: center;
  gap: 12px;
}

.dashboard-header__checkbox {
  display: inline-flex;
  align-items: center;
  gap: 6px;
  font-size: 14px;
  color: #0f172a;
}

.dashboard-header__date-group {
  display: inline-flex;
  align-items: center;
  gap: 8px;
  font-size: 14px;
  color: #0f172a;
}

.dashboard-header__date-group input[type='date'] {
  border: 1px solid #cbd5f5;
  border-radius: 6px;
  padding: 4px 8px;
  font-size: 14px;
  background-color: #ffffff;
  color: #0f172a;
}

.dashboard-header__date-group input[type='date']:focus {
  outline: none;
  border-color: #3b82f6;
  box-shadow: 0 0 0 3px rgba(59, 130, 246, 0.15);
}

.dashboard-header__date-hint {
  font-size: 12px;
  color: #64748b;
}

.dashboard-summary {
  display: grid;
  grid-template-columns: 1fr;
  gap: 18px;
  margin-bottom: 32px;
  position: relative;
  z-index: 1;
}

.dashboard-loading-hint {
  margin: 16px 0 32px;
  padding: 14px 18px;
  border-radius: 12px;
  border: 1px dashed rgba(148, 163, 184, 0.55);
  background: rgba(248, 250, 252, 0.95);
  color: #0f172a;
  font-weight: 600;
  display: flex;
  align-items: center;
  gap: 10px;
}

@media (min-width: 640px) {
  .dashboard-summary {
    grid-template-columns: repeat(2, minmax(0, 1fr));
  }
}

@media (min-width: 1024px) {
  .dashboard-summary {
    grid-template-columns: repeat(4, minmax(0, 1fr));
  }
}

.summary-card {
  position: relative;
  overflow: hidden;
  border-radius: 16px;
  padding: 18px;
  display: flex;
  align-items: center;
  gap: 14px;
  color: #ffffff;
  box-shadow: 0 12px 24px rgba(15, 23, 42, 0.16);
}

.summary-card::after {
  content: '';
  position: absolute;
  inset: 0;
  opacity: 0.08;
  background: radial-gradient(circle at 20% 20%, #ffffff, transparent 60%);
}

.summary-card__icon {
  z-index: 1;
  width: 44px;
  height: 44px;
  border-radius: 14px;
  backdrop-filter: blur(6px);
  display: flex;
  align-items: center;
  justify-content: center;
  font-size: 20px;
  color: inherit;
  box-shadow: inset 0 0 0 1px rgba(255, 255, 255, 0.32);
}

.summary-card__icon::before {
  content: '';
  display: block;
  width: 32px;
  height: 32px;
  mask-size: contain;
  mask-repeat: no-repeat;
  background-color: currentColor;
}

.summary-card__icon--sunrise::before {
  mask-image: url('data:image/svg+xml,<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24"><path fill="currentColor" d="M11 8V2h2v6Zm6.36 1.64L20.5 6.5l1.41 1.41l-3.13 3.15ZM4 13h16v2H4Zm-.91-4.09L4.5 6.5l3.15 3.14L6.24 10.5ZM12 18a5 5 0 0 1-5-5h10a5 5 0 0 1-5 5Zm-6 3h12v2H6Z"/></svg>');
}

.summary-card__icon--profit::before {
  mask-image: url('data:image/svg+xml,<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24"><path fill="currentColor" d="M5 3h14v2H5Zm0 4h10v2H5Zm0 4h7v2H5Zm0 4h4v2H5Zm0 4h7v2H5Zm10.5-5q-1.4 0-2.7.75t-1.9 2.1l1.85.75q.35-1.05 1.23-1.65T15.5 15q1.75 0 2.88 1.1Q19.5 17.25 19.5 19q0 1.75-1.12 2.88Q17.25 23 15.5 23q-1.35 0-2.27-.65T11.35 20h-2q.35 1.95 1.82 3.225Q12.65 24.5 15.5 24.5q2.3 0 3.9-1.6t1.6-3.9q0-2.3-1.6-3.9t-3.9-1.6Z"/></svg>');
}

.summary-card__icon--coal::before {
  mask-image: url('data:image/svg+xml,<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24"><path fill="currentColor" d="m13 22-10-2l2-4l-2-4l10-2l10 2l-2 4l2 4l-10 2Zm0-2.15L18.15 18L19 16l-1.85-1.85L13 13.15l-4.15 1L7 16l1.85 1.85Z"/></svg>');
}

.summary-card__icon--complaint::before {
  mask-image: url('data:image/svg+xml,<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24"><path fill="currentColor" d="M12 12q-.825 0-1.412-.587T10 10t.588-1.413T12 8t1.413.587T14 10t-.587 1.413T12 12Zm0 8.5q1.35 0 2.612-.387t2.301-1.088l2.087.538l-.55-2.05q.9-1.05 1.4-2.35T20.85 12q0-3.2-2.3-5.5T13.05 4.3L12 2l-1.05 2.3q-3.2.2-5.5 2.5T3.15 12q0 1.625.5 2.937T5.05 17l-.55 2.05l2.087-.538q1.05.7 2.312 1.088T12 20.5Z"/></svg>');
}

.summary-card__meta {
  position: relative;
  z-index: 1;
  display: flex;
  flex-direction: column;
  gap: 4px;
}

.summary-card__label {
  font-size: 13px;
  letter-spacing: 0.08em;
  text-transform: uppercase;
  opacity: 0.78;
}
.summary-card__expandable-info {
  flex: 1 1 auto;
  text-align: center;
  display: flex;
  flex-direction: column;
  gap: 4px;
}
.summary-card__label--center {
  display: inline-block;
  width: 100%;
  text-align: center;
}
.summary-card__label--strong {
  font-weight: 700;
  text-transform: none;
}

.summary-card__meta--centered {
  align-items: center;
  text-align: center;
  width: 100%;
}

.summary-card__value {
  font-size: 24px;
  font-weight: 700;
}

.summary-card__value--paired {
  display: flex;
  align-items: baseline;
  gap: 8px;
  flex-wrap: wrap;
  font-size: 21px;
}

.summary-card__pair-item {
  display: inline-flex;
  align-items: baseline;
  gap: 4px;
}

.summary-card__value-separator {
  color: #64748b;
  font-weight: 600;
}

.summary-card__delta {
  margin-left: 6px;
  font-size: 0.85em;
  font-weight: 600;
}

.summary-card--compact {
  padding: 14px;
  gap: 10px;
}

.summary-card--compact .summary-card__icon {
  width: 36px;
  height: 36px;
  border-radius: 12px;
  font-size: 16px;
}

.summary-card--compact .summary-card__icon::before {
  width: 26px;
  height: 26px;
}

.summary-card--compact .summary-card__label {
  font-size: 11px;
}

.summary-card--compact .summary-card__value {
  font-size: 19px;
}

.summary-card--span-full {
  grid-column: 1 / -1;
}

.summary-card__meta--full-width {
  width: 100%;
}

.summary-card__value--muted {
  font-size: 16px;
  font-weight: 500;
  color: #475569;
}

.summary-card--outline {
  background: transparent;
  color: #0f172a;
  border: 1px solid rgba(15, 23, 42, 0.18);
  box-shadow: none;
  justify-content: center;
}

.summary-card--outline::after {
  display: none;
}

.summary-card--outline .summary-card__label {
  color: #475569;
  opacity: 1;
  text-transform: none;
  letter-spacing: 0.04em;
  font-size: 14px;
}

.summary-card--outline .summary-card__value {
  color: #0f172a;
  font-size: 20px;
  text-align: center;
}

.summary-card--expandable .summary-card__value {
  text-align: left;
}

.summary-card__expandable-header {
  width: 100%;
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 12px;
}

.summary-card__toggle {
  border: 1px solid rgba(15, 23, 42, 0.15);
  background: #fff;
  color: #0f172a;
  border-radius: 999px;
  padding: 6px 14px;
  display: inline-flex;
  align-items: center;
  gap: 6px;
  font-size: 14px;
  font-weight: 600;
  cursor: pointer;
  transition: border-color 0.2s ease, background 0.2s ease;
}

.summary-card__toggle:hover {
  border-color: rgba(37, 99, 235, 0.4);
  background: rgba(37, 99, 235, 0.04);
}

.summary-card__toggle-icon {
  display: inline-flex;
  width: 14px;
  height: 14px;
  border-radius: 50%;
  border: 1px solid currentColor;
  align-items: center;
  justify-content: center;
  transition: transform 0.2s ease;
}

.summary-card__toggle-icon::before {
  content: '';
  width: 6px;
  height: 6px;
  border-left: 2px solid currentColor;
  border-bottom: 2px solid currentColor;
  transform: rotate(-45deg);
  display: inline-block;
}

.summary-card__toggle-icon.is-open {
  transform: rotate(180deg);
}

.summary-card__foldable {
  margin-top: 12px;
  padding-top: 12px;
  border-top: 1px dashed rgba(15, 23, 42, 0.12);
}

.summary-fold-table-wrapper {
  width: 100%;
  overflow-x: auto;
  -webkit-overflow-scrolling: touch;
}

.summary-fold-table {
  width: 100%;
  border-collapse: collapse;
  min-width: 520px;
  font-size: 13px;
  table-layout: fixed;
}

.summary-fold-table th,
.summary-fold-table td {
  border: 1px solid rgba(15, 23, 42, 0.12);
  padding: 8px 12px;
  text-align: center;
}

.summary-fold-table th {
  background: rgba(37, 99, 235, 0.04);
  font-weight: 600;
}

.summary-fold-table__col-metric {
  width: 180px;
}

.summary-fold-table__col-phase {
  width: 76px;
}

.summary-fold-table__col-value {
  width: 120px;
}

.summary-fold-table__metric {
  display: flex;
  flex-direction: column;
  gap: 2px;
  font-weight: 600;
  color: #0f172a;
}

.summary-fold-table__unit {
  font-size: 12px;
  color: #475569;
}

.summary-fold-table__value {
  text-align: right;
  font-variant-numeric: tabular-nums;
}

.summary-card--outline .summary-card__delta {
  color: #2563eb;
}

.summary-card--outline.summary-card--compact {
  padding: 12px;
  gap: 8px;
}

.summary-card--primary {
  background: linear-gradient(135deg, #2563eb, #60a5fa);
}

.summary-card--success {
  background: linear-gradient(135deg, #10b981, #34d399);
}

.summary-card--warning {
  background: linear-gradient(135deg, #f59e0b, #fbbf24);
}

/* 标煤耗量动态分解计划对比信息条 */
.summary-card__sub-compare {
  margin-top: 6px;
  display: inline-flex;
  align-items: center;
  gap: 6px;
  font-size: 11.5px;
  line-height: 1.4;
  padding: 3px 8px;
  background: rgba(255, 255, 255, 0.22);
  border-radius: 6px;
  backdrop-filter: blur(4px);
  width: fit-content;
  max-width: 100%;
  flex-wrap: wrap;
  cursor: help;
  transition: all 0.2s ease;
}

.summary-card__sub-compare:hover {
  background: rgba(255, 255, 255, 0.3);
}

.summary-card__sub-compare .sub-compare__badge {
  font-size: 10.5px;
  font-weight: 600;
  padding: 1px 5px;
  border-radius: 4px;
  background: rgba(255, 255, 255, 0.32);
  color: #ffffff;
  letter-spacing: 0.02em;
}

.summary-card__sub-compare .sub-compare__val {
  font-weight: 700;
  color: #ffffff;
}

.summary-card__sub-compare .sub-compare__diff {
  display: inline-flex;
  align-items: baseline;
  gap: 2px;
  font-weight: 700;
  padding: 1px 6px;
  border-radius: 4px;
}

/* 在预警/黄橙色卡片（当日集团标煤消耗）下的高对比度表现 */
.summary-card--warning .sub-compare__diff--over {
  background: rgba(220, 38, 38, 0.45);
  color: #ffffff;
  border: 1px solid rgba(254, 202, 202, 0.5);
  text-shadow: 0 1px 2px rgba(0, 0, 0, 0.2);
}

.summary-card--warning .sub-compare__diff--saved {
  background: rgba(16, 185, 129, 0.45);
  color: #ffffff;
  border: 1px solid rgba(167, 243, 208, 0.5);
  text-shadow: 0 1px 2px rgba(0, 0, 0, 0.2);
}

.summary-card__sub-compare .sub-compare__rate {
  font-size: 10.5px;
  opacity: 0.92;
  font-weight: 600;
}

/* 在 outline/白底浅色卡片（供暖期标煤耗量）下的表现 */
.summary-card__sub-compare--outline {
  background: #f8fafc;
  border: 1px solid #e2e8f0;
  color: #334155;
  margin-left: auto;
  margin-right: auto;
}

.summary-card__sub-compare--outline:hover {
  background: #f1f5f9;
}

.summary-card__sub-compare--outline .sub-compare__badge {
  background: #e2e8f0;
  color: #475569;
}

.summary-card__sub-compare--outline .sub-compare__val {
  color: #0f172a;
}

.summary-card__sub-compare--outline .sub-compare__diff--over {
  background: #fef2f2;
  color: #dc2626;
  border: 1px solid #fecaca;
}

.summary-card__sub-compare--outline .sub-compare__diff--saved {
  background: #ecfdf5;
  color: #059669;
  border: 1px solid #a7f3d0;
}

.summary-card--danger {
  background: linear-gradient(135deg, #ef4444, #fb7185);
}

.fold-enter-active,
.fold-leave-active {
  transition: max-height 0.25s ease, opacity 0.25s ease;
}

.fold-enter-from,
.fold-leave-to {
  max-height: 0;
  opacity: 0;
}

.fold-enter-to,
.fold-leave-from {
  max-height: 500px;
  opacity: 1;
}

.summary-card--stock {
  background: linear-gradient(135deg, #1f2937, #4b5563);
}

.summary-card--heat {
  background: linear-gradient(135deg, #f97316, #fb923c);
}

.summary-card--electric {
  background: linear-gradient(135deg, #6366f1, #a855f7);
}

.summary-card--water {
  background: linear-gradient(135deg, #0ea5e9, #22d3ee);
}

.summary-card__icon--storage::before {
  mask-image: url('data:image/svg+xml,<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24"><path fill="currentColor" d="M3 20V8l9-5l9 5v12H3Zm9-7l7-3.89l-7-3.89l-7 3.89Zm0 2.1l-7-3.89V18l7 3.89l7-3.89v-6.79Z"/></svg>');
}

.summary-card__icon--heat::before {
  mask-image: url('data:image/svg+xml,<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24"><path fill="currentColor" d="M11.5 22q-2.3 0-3.9-1.6T6 16.5q0-1.05.413-2.1T7.5 12q1.05-1.2 1.775-2.563T10 6q0-1.2-.4-2.275T8.5 1q2.2 1.05 3.35 2.938T13 8.5q0 1.5-.363 2.938T11.5 13.5q-1.2 1.45-1.85 2.738T9 19q0 1.2.8 2.1t1.7.9q1.05 0 1.775-.787T14 19.5q0-.95-.4-1.9t-1.1-2q2.2 1.25 3.35 2.887T17 19.5q0 2.1-1.45 3.8T11.5 22Z"/></svg>');
}

.summary-card__icon--electric::before {
  mask-image: url('data:image/svg+xml,<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24"><path fill="currentColor" d="M9 22v-7H5l8-13v7h4Z"/></svg>');
}

.summary-card__icon--water::before {
  mask-image: url('data:image/svg+xml,<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24"><path fill="currentColor" d="M12 22q-3.225 0-5.612-2.188T4 14.5q0-1.05.363-2.138T5.5 10Q7.6 7.45 8.8 5.075T10 1q1.45 1.75 2.725 3.4T15.5 10q1.1 1.35 1.55 2.437T17 14.5q0 3.125-2.388 5.313T12 22Z"/></svg>');
}

  .dashboard-grid {
    display: grid;
    grid-template-columns: 1fr;
    gap: 14px;
    grid-auto-rows: auto;
    align-items: stretch;
  }

  .dashboard-grid__item {
    min-width: 0;
    position: relative;
    z-index: auto;
    display: flex;
  }

.dashboard-grid__item > .dashboard-card {
  flex: 1 1 auto;
}

.dashboard-grid__item--unit-toggle {
  min-height: auto;
}

@media (min-width: 1024px) {
  .dashboard-grid {
    grid-template-columns: repeat(12, minmax(0, 1fr));
  }

  .dashboard-grid__item--temp {
    grid-column: span 6;
  }

  .dashboard-grid__item--margin {
    grid-column: span 6;
  }

  .dashboard-grid__item--temp .dashboard-card,
  .dashboard-grid__item--margin .dashboard-card {
    min-height: 320px;
  }

  .dashboard-grid__item--income {
    grid-column: span 4;
  }

  .dashboard-grid__item--unit {
    grid-column: span 4;
  }

  .dashboard-grid__item--coal {
    grid-column: span 6;
  }

  .dashboard-grid__item--center {
    grid-column: span 8;
  }

  .dashboard-grid__item--network-loss {
    grid-column: span 4;
  }

  .dashboard-grid__item--water {
    grid-column: 1 / -1;
  }

  .dashboard-grid__item--joint-eval {
    grid-column: 1 / -1;
  }

  .dashboard-grid__item--complaint {
    grid-column: span 8;
    min-height: 360px;
  }

  .dashboard-grid__item--spot-elec {
    grid-column: span 6;
    min-height: 480px;
  }

  .dashboard-grid__item--dispatch {
    grid-column: span 6;
    min-height: 480px;
  }

  .dashboard-grid__item--stock {
    grid-column: span 6;
  }

  .dashboard-grid__item--device {
    grid-column: 1 / -1;
  }
  .dashboard-grid__item--trend {
    grid-column: 1 / -1;
  }

  .dashboard-grid__item--unit-toggle {
    grid-column: 1 / -1;
    min-height: auto;
    display: flex;
    align-items: center;
  }

  /* 不含北部三家单位专属紧凑排版：切回含三家模式自动恢复原版 */
  .dashboard-page.is-scope-exclude .dashboard-grid__item--income {
    grid-column: span 6;
  }

  .dashboard-page.is-scope-exclude .dashboard-grid__item--complaint {
    grid-column: span 6;
  }

  /* 收入对比与投诉分项上下严格对齐：图表区统一 290px（20px 标题 + 10px 间距 + 260px 图） */
  .dashboard-page.is-scope-exclude .complaint-charts__item {
    gap: 10px;
  }

  .dashboard-page.is-scope-exclude .complaint-charts__title {
    height: 20px;
    line-height: 20px;
  }

  .dashboard-page.is-scope-exclude .dashboard-grid__item--income .dashboard-table-wrapper--compact,
  .dashboard-page.is-scope-exclude .dashboard-grid__item--complaint .dashboard-table-wrapper--small {
    margin-top: 0;
    align-items: flex-start;
  }

  .dashboard-page.is-scope-exclude .dashboard-grid__item--income .dashboard-table-wrapper--compact > .dashboard-table {
    flex: 0 0 auto;
    width: 100%;
  }

  /* 方案 A：左列标煤跨两行，右列煤炭库存与运行设备明细表上下叠放，高度自然齐平 */
  .dashboard-page.is-scope-exclude .dashboard-grid__item--coal {
    grid-column: 1 / span 6;
    grid-row: span 2;
  }

  .dashboard-page.is-scope-exclude .dashboard-grid__item--stock {
    grid-column: 7 / span 6;
  }

  .dashboard-page.is-scope-exclude .dashboard-grid__item--device {
    grid-column: 7 / span 6;
  }

  /* 压缩煤耗、库存、设备三板块内部留白与高度，消除卡片底部空区 */
  .dashboard-page.is-scope-exclude .dashboard-grid__item--coal > .dashboard-card,
  .dashboard-page.is-scope-exclude .dashboard-grid__item--stock > .dashboard-card,
  .dashboard-page.is-scope-exclude .dashboard-grid__item--device > .dashboard-card {
    padding: 14px 18px;
    gap: 8px;
    min-height: auto;
  }

  .dashboard-page.is-scope-exclude .dashboard-grid__item--coal .dashboard-card__body,
  .dashboard-page.is-scope-exclude .dashboard-grid__item--stock .dashboard-card__body,
  .dashboard-page.is-scope-exclude .dashboard-grid__item--device .dashboard-card__body {
    min-height: auto;
    gap: 8px;
  }

  .dashboard-page.is-scope-exclude .dashboard-grid__item--coal .unit-phase-toggle {
    margin: 2px 0 0;
  }

  .dashboard-page.is-scope-exclude .dashboard-grid__item--coal .dashboard-table-wrapper,
  .dashboard-page.is-scope-exclude .dashboard-grid__item--stock .dashboard-table-wrapper,
  .dashboard-page.is-scope-exclude .dashboard-grid__item--device .dashboard-table-wrapper {
    margin-top: 2px;
  }

  .dashboard-page.is-scope-exclude .dashboard-grid__item--coal .dashboard-table th,
  .dashboard-page.is-scope-exclude .dashboard-grid__item--coal .dashboard-table td,
  .dashboard-page.is-scope-exclude .dashboard-grid__item--stock .dashboard-table th,
  .dashboard-page.is-scope-exclude .dashboard-grid__item--stock .dashboard-table td,
  .dashboard-page.is-scope-exclude .dashboard-grid__item--device .dashboard-table th,
  .dashboard-page.is-scope-exclude .dashboard-grid__item--device .dashboard-table td {
    padding: 5px 10px !important;
  }
}

/* 煤炭库存“预计可烧天数”尾列（仅不含模式显示）保持单行并允许小屏横向滚动 */
.dashboard-page.is-scope-exclude .dashboard-grid__item--stock .dashboard-table-wrapper {
  overflow-x: auto;
}

.dashboard-page.is-scope-exclude .dashboard-grid__item--stock .dashboard-table th:last-child,
.dashboard-page.is-scope-exclude .dashboard-grid__item--stock .dashboard-table td.coal-burn-days-cell {
  white-space: nowrap;
}

.dashboard-page.is-scope-exclude .dashboard-grid__item--stock .dashboard-table td.coal-burn-days-cell {
  cursor: help;
  font-size: 12px;
  color: #334155;
}

.dashboard-card {
  background: #ffffff;
  border-radius: 16px;
  border: 1px solid rgba(148, 163, 184, 0.28);
  box-shadow: 0 8px 18px rgba(15, 23, 42, 0.10);
  padding: 20px;
  display: flex;
  flex-direction: column;
  gap: 18px;
  flex: 1 1 auto;
  min-height: 320px;
}

.dashboard-card--collapsed {
  min-height: auto;
}

.card-collapse-toolbar {
  display: flex;
  justify-content: flex-end;
  margin-bottom: 8px;
}

.collapse-btn {
  border: 1px solid #cbd5f5;
  background: #f8fafc;
  border-radius: 999px;
  padding: 4px 14px;
  font-size: 12px;
  color: #0f172a;
  transition: background 0.2s ease, color 0.2s ease;
}

.collapse-btn:hover {
  background: #e2e8f0;
}

.trend-collapse-enter-active,
.trend-collapse-leave-active {
  transition: all 0.25s ease;
}

.trend-collapse-enter-from,
.trend-collapse-leave-to {
  opacity: 0;
  transform: translateY(-6px);
  height: 0;
}

.dashboard-card__header {
  display: flex;
  flex-direction: column;
  gap: 12px;
}

@media (min-width: 640px) {
  .dashboard-card__header {
    flex-direction: row;
    align-items: flex-start;
    justify-content: space-between;
  }
}

.dashboard-card__header-left {
  display: flex;
  flex-direction: column;
  gap: 6px;
}

.dashboard-card__subtitle {
  font-size: 13px;
  color: #64748b;
}

.dashboard-card__title {
  margin: 0;
  font-size: 18px;
  font-weight: 600;
  color: #0f172a;
}

.dashboard-card__extra {
  font-size: 12px;
  color: #94a3b8;
}

.dashboard-card__body {
  min-height: 220px;
  display: flex;
  flex-direction: column;
  gap: 16px;
  flex: 1 1 auto;
}

.dashboard-chart {
  width: 100%;
}

.dashboard-table-wrapper {
  margin-top: 8px;
  width: 100%;
}

.dashboard-table-wrapper--compact {
  flex: 1 1 auto;
  display: flex;
}

.dashboard-table-wrapper--compact > .dashboard-table {
  flex: 1 1 auto;
  overflow: auto;
}

.dashboard-table-wrapper--small .dashboard-table table {
  font-size: 11px;
}

.unit-phase-toggle {
  display: flex;
  align-items: center;
  flex-wrap: wrap;
  gap: 8px;
  margin: 12px 0 8px;
}

.unit-phase-toggle__label {
  font-size: 13px;
  color: #475569;
  font-weight: 600;
}

.unit-phase-toggle__btn {
  border: 1px solid rgba(148, 163, 184, 0.6);
  background: #fff;
  color: #0f172a;
  border-radius: 999px;
  padding: 4px 14px;
  font-size: 13px;
  cursor: pointer;
  transition: all 0.2s ease;
}

.unit-phase-toggle__btn.is-active {
  border-color: #2563eb;
  background: rgba(37, 99, 235, 0.1);
  color: #1d4ed8;
  box-shadow: inset 0 0 0 1px rgba(37, 99, 235, 0.1);
}

.unit-phase-toggle__btn:not(.is-active):hover {
  background: rgba(148, 163, 184, 0.12);
}

.complaint-charts {
  display: grid;
  gap: 16px;
}

@media (min-width: 768px) {
  .complaint-charts {
    grid-template-columns: repeat(2, minmax(0, 1fr));
  }
}

.complaint-charts__item {
  display: flex;
  flex-direction: column;
  gap: 12px;
}

.complaint-charts__title {
  font-size: 14px;
  font-weight: 600;
  color: #1f2937;
}

.complaint-charts__chart {
  flex: 1 1 auto;
  min-height: 0;
}

.dashboard-grid__item--center .dashboard-card {
  padding: 18px 20px;
  gap: 2px;
}

.dashboard-grid__item--center .dashboard-card__body {
  gap: 6px;
}

.center-card__unit-note {
  font-size: 12px;
  line-height: 1.3;
  color: #94a3b8;
  margin: 0;
}

.center-card__toolbar {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  justify-content: space-between;
  gap: 8px 16px;
  margin-bottom: 0;
}

.center-card__toolbar .unit-phase-toggle,
.center-card__toolbar .center-card__controls {
  margin-bottom: 0;
}

.center-card__controls {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 6px;
  margin-bottom: 12px;
}

.center-card__controls-label {
  font-size: 13px;
  color: #475569;
}

.center-card__metric-btn {
  border: 1px solid rgba(148, 163, 184, 0.5);
  border-radius: 999px;
  padding: 4px 12px;
  font-size: 13px;
  color: #475569;
  background: rgba(248, 250, 252, 0.7);
  cursor: pointer;
  transition: all 0.2s ease;
}

.center-card__metric-btn.is-active {
  color: #0f172a;
  background: rgba(37, 99, 235, 0.12);
  border-color: #2563eb;
  font-weight: 600;
}

.center-card__content {
  display: flex;
  flex-direction: column;
  gap: 16px;
  flex: 1 1 auto;
}

@media (min-width: 1024px) {
  .center-card__content {
    flex-direction: row;
    align-items: stretch;
    gap: 16px;
  }
}

.center-card__content .dashboard-chart {
  flex: 0 0 46%;
  min-width: 0;
}

.center-card__table {
  flex: 1 1 54%;
  min-width: 0; /* Allow shrinking */
  display: flex;
  flex-direction: column;
  justify-content: center;
  padding: 0;
  height: 100%;
}

.center-card__table .dashboard-table {
  box-shadow: none;
  flex: 1 1 auto;
}

@media (max-width: 1023px) {
  .center-card__content .dashboard-chart,
  .center-card__table {
    flex: 1 1 auto;
    padding: 0;
  }

  .center-card__table {
    max-height: none;
  }

  .summary-fold-table th,
  .summary-fold-table td {
    padding: 7px 8px;
    font-size: 12px;
  }

  .summary-fold-table__col-metric {
    width: 148px;
  }

  .summary-fold-table__col-value {
    width: 96px;
  }

  .center-card__controls {
    gap: 6px;
    margin-bottom: 10px;
  }
}

@media (max-width: 640px) {
  .summary-fold-table-wrapper {
    margin: 0 -10px;
    padding: 0 10px;
  }

  .summary-fold-table {
    min-width: 460px;
    font-size: 12px;
  }

  .summary-fold-table th,
  .summary-fold-table td {
    padding: 6px 7px;
  }

  .summary-fold-table__col-metric {
    width: 132px;
  }

  .summary-fold-table__col-phase {
    width: 64px;
  }

  .summary-fold-table__col-value {
    width: 88px;
  }

  .summary-fold-table__metric {
    align-items: flex-start;
    text-align: left;
  }

  .center-card__controls {
    flex-direction: column;
    align-items: stretch;
  }

  .center-card__controls-label {
    width: 100%;
  }

  .center-card__metric-btn {
    width: 100%;
    text-align: center;
  }

  .center-card__table .dashboard-table th,
  .center-card__table .dashboard-table td {
    padding: 10px 12px;
    font-size: 12px;
  }
}

.center-card__table .dashboard-table th,
.center-card__table .dashboard-table td {
  padding: 8px 10px;
}

.dashboard-table-wrapper--small .dashboard-table th,
.dashboard-table-wrapper--small .dashboard-table td {
  padding: 8px 12px;
}

.dashboard-table {
  width: 100%;
  display: block;
  overflow-x: auto;
  border-radius: 16px;
  border: 1px solid transparent;
  background: #ffffff;
  border-image: var(
      --dashboard-table-border,
      linear-gradient(90deg, #2563eb, #f97316)
    )
    1;
  box-shadow: 0 16px 28px rgba(15, 23, 42, 0.12);
  box-sizing: border-box;
}

.dashboard-table table {
  width: 100%;
  border-collapse: collapse;
  border-spacing: 0;
  table-layout: fixed;
  font-size: 13px;
  color: #0f172a;
  background: #ffffff;
  border-radius: 14px;
  overflow: hidden;
  border: 1px solid rgba(148, 163, 184, 0.35);
  margin: 0;
}

.dashboard-table thead {
  background: var(
    --dashboard-table-header,
    linear-gradient(135deg, rgba(37, 99, 235, 0.12), rgba(56, 189, 248, 0.05))
  );
}

.dashboard-table th {
  color: #1d4ed8;
  font-weight: 600;
  padding: 14px 18px;
  text-align: center;
  vertical-align: middle;
  border: 1px solid rgba(148, 163, 184, 0.35);
}

.dashboard-table td {
  padding: 14px 18px;
  text-align: center;
  vertical-align: middle;
  border: 1px solid rgba(226, 232, 240, 0.9);
  background: #ffffff;
}

.dashboard-table__numeric {
  text-align: center;
  font-variant-numeric: tabular-nums;
}

.dashboard-table__first {
  text-align: center;
  color: #1f2937;
  font-weight: 600;
}

.dashboard-table tbody td:not(.dashboard-table__first) {
  color: #0f172a;
}

.dashboard-table tbody tr:nth-child(even) td {
  background: rgba(248, 250, 252, 0.7);
}

.dashboard-table__row--highlight td {
  background: rgba(37, 99, 235, 0.12);
  font-weight: 600;
}

.dashboard-table tr:hover td {
  background: var(--dashboard-table-hover, rgba(37, 99, 235, 0.08));
}

.dashboard-table__empty {
  text-align: center;
  color: #64748b;
  padding: 24px 16px;
}

.dashboard-footer {
  margin-top: 32px;
  text-align: center;
  font-size: 12px;
  color: #94a3b8;
}

/* === layout polish patch (added) === */

/* Table cards: vertical scroll + sticky headers */
@media (min-width: 1024px) {
  .dashboard-card .dashboard-table-wrapper {
    max-height: 320px;
    overflow: auto;
    -webkit-overflow-scrolling: touch;
  }
}
.dashboard-table thead th {
  position: sticky;
  top: 0;
  z-index: 1;
  background: var(--card-bg, #fff);
}

/* Keep table cells tidy on wide rows */
.dashboard-table th,
.dashboard-table td {
  white-space: nowrap;
  overflow: hidden;
  text-overflow: ellipsis;
  max-width: 0;
}

/* Optional: make table-heavy cards take a full row on desktop */
@media (min-width: 1024px) {
  .dashboard-grid__item--table { grid-column: 1 / -1; }
}
/* === end patch === */

.pdf-download-btn {
  background-color: #2563eb;
  color: white;
  border: none;
  border-radius: 6px;
  padding: 6px 12px;
  font-size: 14px;
  cursor: pointer;
  transition: background-color 0.2s;
}

.pdf-download-btn:hover {
  background-color: #1d4ed8;
}

/* Device Status Visualization */
.device-bar-cell {
  display: flex;
  flex-direction: column;
  justify-content: center;
  gap: 4px;
  height: 100%;
  width: 100%;
  min-width: 60px;
}

.device-values {
  display: flex;
  align-items: baseline;
  justify-content: space-between;
  line-height: 1;
}

.device-num-current {
  font-weight: 700;
  color: #0f172a;
  font-size: 14px;
}

.device-sep {
  margin: 0 4px;
  color: #cbd5e1;
  font-size: 12px;
}

.device-num-peer {
  font-size: 12px;
  color: #64748b;
  font-weight: 500;
}

.device-bar-track {
  width: 100%;
  height: 4px;
  background-color: #f1f5f9; /* Slate-100 */
  border-radius: 999px;
  overflow: hidden;
}

.device-bar-fill {
  height: 100%;
  border-radius: 999px;
  transition: width 0.5s ease-out;
}

/* Device Combo Visualization */
.device-combo-cell {
  display: flex;
  align-items: center;
  justify-content: center;
  gap: 12px;
  height: 100%;
}

.combo-item {
  display: flex;
  align-items: center;
  gap: 4px;
  white-space: nowrap;
}

.combo-label {
  padding: 1px 5px;
  border-radius: 4px;
  font-size: 11px;
  font-weight: 700;
  line-height: 1.4;
  display: inline-block;
}

.combo-value {
  display: flex;
  align-items: baseline;
  font-size: 13px;
  line-height: 1;
}

.combo-val-current {
  font-weight: 700;
  color: #0f172a;
}

.combo-sep {
  margin: 0 2px;
  color: #94a3b8;
  font-size: 11px;
  transform: scale(0.9);
}

.combo-val-peer {
  color: #64748b;
  font-size: 12px;
}

.combo-zero {
  color: #cbd5e1;
}

.combo-zero-cell {
  display: flex;
  align-items: center;
  justify-content: center;
  height: 100%;
  color: #cbd5e1;
  font-weight: 400;
  font-size: 14px;
}

.log-worker-grid {
  display: grid;
  grid-template-columns: repeat(auto-fit, minmax(220px, 1fr));
  gap: 12px;
  margin-bottom: 14px;
}
.worker-card {
  border: 1px solid rgba(148, 163, 184, 0.24);
  border-radius: 14px;
  background: rgba(15, 23, 42, 0.36);
  padding: 12px 14px;
  display: flex;
  flex-direction: column;
  gap: 8px;
}
.worker-card.is-running {
  border-color: rgba(59, 130, 246, 0.48);
  background: rgba(30, 64, 175, 0.18);
}
.worker-card.is-completed {
  border-color: rgba(34, 197, 94, 0.38);
  background: rgba(20, 83, 45, 0.18);
}
.worker-card.is-failed {
  border-color: rgba(248, 113, 113, 0.44);
  background: rgba(127, 29, 29, 0.22);
}
.worker-card.is-aborted {
  border-color: rgba(250, 204, 21, 0.4);
  background: rgba(113, 63, 18, 0.22);
}
.worker-card__header {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 10px;
}
.worker-card__title {
  font-size: 14px;
  font-weight: 700;
  color: #f8fafc;
}
.worker-card__badge {
  border-radius: 999px;
  padding: 2px 9px;
  font-size: 12px;
  font-weight: 700;
  color: #e2e8f0;
  background: rgba(148, 163, 184, 0.18);
}
.worker-card__message {
  font-size: 13px;
  line-height: 1.6;
  color: #e2e8f0;
}
.worker-card__meta {
  display: flex;
  flex-wrap: wrap;
  gap: 6px 12px;
  font-size: 12px;
  color: #94a3b8;
}
.log-list__title {
  margin-bottom: 8px;
  font-size: 12px;
  font-weight: 700;
  letter-spacing: 0.08em;
  color: #94a3b8;
  text-transform: uppercase;
}

/* ==================== 看板电力现货与生产调度板块专用样式 ==================== */
.spot-card-container,
.dispatch-card-container {
  display: flex;
  flex-direction: column;
  height: 100%;
}

.card-action-bar {
  display: flex;
  justify-content: space-between;
  align-items: center;
  margin-bottom: 12px;
  font-size: 13px;
}

.card-action-bar--end {
  justify-content: flex-end;
}

.card-action-bar__date {
  color: #475569;
  font-weight: 600;
  font-size: 13px;
  display: flex;
  align-items: center;
}

.card-action-link {
  background: #eff6ff;
  border: 1px solid #bfdbfe;
  border-radius: 9999px;
  padding: 4px 14px;
  font-size: 12px;
  font-weight: 600;
  color: #2563eb;
  cursor: pointer;
  transition: all 0.2s ease-in-out;
}

.card-action-link:hover {
  background: #2563eb;
  color: #ffffff;
  border-color: #2563eb;
  box-shadow: 0 2px 6px rgba(37, 99, 235, 0.25);
}

.spot-kpi-bar {
  display: grid;
  grid-template-columns: repeat(4, 1fr);
  gap: 10px;
  margin-bottom: 14px;
}

@media (max-width: 640px) {
  .spot-kpi-bar {
    grid-template-columns: repeat(2, 1fr);
  }
}

.spot-kpi-item {
  background: #f8fafc;
  border: 1px solid #e2e8f0;
  border-radius: 8px;
  padding: 10px 12px;
  display: flex;
  flex-direction: column;
  transition: box-shadow 0.2s ease;
}

.spot-kpi-item:hover {
  box-shadow: 0 2px 8px rgba(15, 23, 42, 0.05);
}

.spot-kpi-item__label {
  font-size: 13px;
  font-weight: 500;
  color: #64748b;
  margin-bottom: 4px;
}

.spot-kpi-item__value {
  font-size: 22px;
  font-weight: 700;
  display: flex;
  align-items: baseline;
  gap: 4px;
  line-height: 1.2;
}

.spot-kpi-item__value--ratio {
  font-size: 18px;
  white-space: nowrap;
}

.spot-kpi-item__pct {
  font-size: 13px;
  font-weight: 500;
  margin-left: 3px;
  opacity: 0.88;
}

.spot-kpi-item__unit {
  font-size: 12px;
  font-weight: 400;
  color: #94a3b8;
}

.text-orange { color: #ea580c; }
.text-red { color: #dc2626; }
.text-green { color: #16a34a; }
.text-blue { color: #0284c7; }
.text-purple { color: #9333ea; }
.text-gray { color: #64748b; }
.text-amber { color: #d97706; }
.text-cyan { color: #0891b2; }

.spot-chart-box {
  position: relative;
  flex: 1;
  min-height: 340px;
  display: flex;
  flex-direction: column;
}

.card-loading-mask {
  display: flex;
  align-items: center;
  justify-content: center;
  gap: 10px;
  padding: 60px 0;
  color: #64748b;
  font-size: 13px;
}

.card-loading-spinner {
  width: 16px;
  height: 16px;
  border: 2px solid #cbd5e1;
  border-top-color: #2563eb;
  border-radius: 50%;
  animation: card-spin 0.8s linear infinite;
}

@keyframes card-spin {
  to { transform: rotate(360deg); }
}

.card-empty-box {
  display: flex;
  align-items: center;
  justify-content: center;
  padding: 80px 0;
  color: #94a3b8;
  font-size: 14px;
}

.dispatch-stations-summary {
  display: grid;
  grid-template-columns: repeat(auto-fit, minmax(180px, 1fr));
  gap: 10px;
  margin-bottom: 12px;
}

.dispatch-station-card {
  background: #f8fafc;
  border: 1px solid #e2e8f0;
  border-radius: 8px;
  padding: 10px 12px;
  transition: box-shadow 0.2s ease;
}

.dispatch-station-card:hover {
  box-shadow: 0 2px 8px rgba(15, 23, 42, 0.05);
}

.dispatch-station-card__header {
  display: flex;
  align-items: center;
  gap: 8px;
  margin-bottom: 6px;
}

.dispatch-station-card__tag {
  background: #e0f2fe;
  color: #0369a1;
  font-size: 12px;
  padding: 2px 7px;
  border-radius: 4px;
  font-weight: 600;
}

.dispatch-station-card__name {
  font-size: 14px;
  font-weight: 700;
  color: #1e293b;
}

.dispatch-station-card__metrics {
  display: flex;
  flex-direction: column;
  gap: 4px;
}

.station-metric-item {
  display: flex;
  justify-content: space-between;
  align-items: center;
  font-size: 12px;
}

.metric-label {
  color: #64748b;
  font-size: 12px;
}

.metric-val {
  font-weight: 700;
  font-size: 13px;
  color: #1e293b;
}

.dispatch-events-section {
  background: #f8fafc;
  border: 1px solid #e2e8f0;
  border-radius: 8px;
  padding: 12px 14px;
  flex: 1;
  display: flex;
  flex-direction: column;
  min-height: 220px;
}

.dispatch-events-header {
  display: flex;
  justify-content: space-between;
  align-items: center;
  margin-bottom: 8px;
  padding-bottom: 6px;
  border-bottom: 1px dashed #e2e8f0;
}

.dispatch-events-title {
  font-size: 13px;
  font-weight: 700;
  color: #1e293b;
}

.dispatch-events-count {
  font-size: 12px;
  color: #64748b;
}

.dispatch-events-timeline {
  max-height: 220px;
  overflow-y: auto;
  padding-right: 6px;
  display: flex;
  flex-direction: column;
  gap: 8px;
}

.dispatch-event-row {
  display: flex;
  align-items: flex-start;
  gap: 8px;
  font-size: 13px;
  line-height: 1.5;
}

.dispatch-event-time {
  background: #e2e8f0;
  color: #334155;
  font-weight: 700;
  padding: 2px 7px;
  border-radius: 4px;
  flex-shrink: 0;
  font-family: ui-monospace, SFMono-Regular, Menlo, Monaco, Consolas, monospace;
  font-size: 12px;
}

.dispatch-event-org {
  background: #fef3c7;
  color: #92400e;
  font-weight: 600;
  padding: 2px 7px;
  border-radius: 4px;
  flex-shrink: 0;
  font-size: 12px;
}

.dispatch-event-content {
  color: #334155;
  font-size: 13px;
  word-break: break-all;
  flex: 1;
}

.dispatch-events-empty {
  padding: 40px 0;
  text-align: center;
  color: #94a3b8;
  font-size: 13px;
}

/* ==========================================================================
   PDF 标准宽屏无缝长页导出专属样式（全设备 1800px 桌面版式）
   ========================================================================== */

/* 1. 全屏高质感 Loading 遮罩 */
.pdf-export-loading-mask {
  position: fixed;
  inset: 0;
  z-index: 999999;
  background: rgba(15, 23, 42, 0.76);
  backdrop-filter: blur(8px);
  -webkit-backdrop-filter: blur(8px);
  display: flex;
  align-items: center;
  justify-content: center;
  padding: 24px;
}

.pdf-export-loading-card {
  background: #ffffff;
  border-radius: 16px;
  padding: 32px 36px;
  box-shadow: 0 20px 45px rgba(0, 0, 0, 0.28);
  display: flex;
  flex-direction: column;
  align-items: center;
  text-align: center;
  max-width: 440px;
  width: 100%;
  animation: pdfModalFadeIn 0.25s ease-out;
}

.pdf-export-spinner {
  width: 48px;
  height: 48px;
  border: 4px solid #e2e8f0;
  border-top-color: #2563eb;
  border-radius: 50%;
  animation: pdfSpinnerRotate 0.8s linear infinite;
  margin-bottom: 20px;
}

.pdf-export-loading-title {
  font-size: 18px;
  font-weight: 700;
  color: #0f172a;
  margin-bottom: 8px;
}

.pdf-export-loading-desc {
  font-size: 13px;
  color: #64748b;
  line-height: 1.6;
}

@keyframes pdfSpinnerRotate {
  to {
    transform: rotate(360deg);
  }
}

@keyframes pdfModalFadeIn {
  from {
    opacity: 0;
    transform: scale(0.95);
  }
  to {
    opacity: 1;
    transform: scale(1);
  }
}

/* 2. 主页面 1800px 宽屏版式强制锁定（手机、平板及电脑使用统一导出布局） */
.dashboard-page.dashboard-page--export-standard {
  display: flex !important;
  flex-direction: column !important;
  width: 1800px !important;
  min-width: 1800px !important;
  max-width: 1800px !important;
  height: auto !important;
  padding: 32px !important;
  box-sizing: border-box !important;
  margin: 0 auto !important;
  background: #f8fafc !important;
}

/* 头部横排布局与字号 */
.dashboard-page--export-standard .dashboard-header {
  display: flex !important;
  flex-direction: row !important;
  align-items: flex-end !important;
  justify-content: space-between !important;
  gap: 16px !important;
  margin-bottom: 24px !important;
}

.dashboard-page--export-standard .dashboard-header__info {
  display: flex !important;
  flex-direction: row !important;
  align-items: flex-end !important;
  gap: 28px !important;
}

.dashboard-page--export-standard .dashboard-header__title {
  font-size: 32px !important;
}

/* 隐藏所有交互性与管理控制台按钮 */
.dashboard-page--export-standard .pdf-download-btn,
.dashboard-page--export-standard .dashboard-cache-controls,
.dashboard-page--export-standard .dashboard-cache-toast,
.dashboard-page--export-standard .collapse-btn,
.dashboard-page--export-standard .card-collapse-toolbar,
.dashboard-page--export-standard .pdf-export-loading-mask,
.dashboard-page--export-standard .dashboard-scope-chip input[type='radio'] {
  display: none !important;
}

/* 核心指标 4 宫格卡片：强制 4 列单排横向展开 */
.dashboard-page--export-standard .dashboard-summary {
  display: grid !important;
  grid-template-columns: repeat(4, minmax(0, 1fr)) !important;
  gap: 18px !important;
  margin-bottom: 32px !important;
}

/* 主看板 12 栅格系统：强制桌面标准并排布局 */
.dashboard-page--export-standard .dashboard-grid {
  display: grid !important;
  grid-template-columns: repeat(12, minmax(0, 1fr)) !important;
  gap: 14px !important;
}

.dashboard-page--export-standard .dashboard-grid__item--temp {
  grid-column: span 6 !important;
}

.dashboard-page--export-standard .dashboard-grid__item--margin {
  grid-column: span 6 !important;
}

.dashboard-page--export-standard .dashboard-grid__item--temp .dashboard-card,
.dashboard-page--export-standard .dashboard-grid__item--margin .dashboard-card {
  min-height: 320px !important;
}

.dashboard-page--export-standard .dashboard-grid__item--income {
  grid-column: span 4 !important;
}

.dashboard-page--export-standard .dashboard-grid__item--unit {
  grid-column: span 4 !important;
}

.dashboard-page--export-standard .dashboard-grid__item--coal {
  grid-column: span 6 !important;
}

.dashboard-page--export-standard .dashboard-grid__item--center {
  grid-column: span 8 !important;
}

.dashboard-page--export-standard .dashboard-grid__item--network-loss {
  grid-column: span 4 !important;
}

.dashboard-page--export-standard .dashboard-grid__item--water {
  grid-column: 1 / -1 !important;
}

.dashboard-page--export-standard .dashboard-grid__item--joint-eval {
  grid-column: 1 / -1 !important;
}

.dashboard-page--export-standard .dashboard-grid__item--complaint {
  grid-column: span 8 !important;
  min-height: 360px !important;
}

.dashboard-page--export-standard .dashboard-grid__item--spot-elec {
  grid-column: span 6 !important;
  min-height: 480px !important;
}

.dashboard-page--export-standard .dashboard-grid__item--dispatch {
  grid-column: span 6 !important;
  min-height: 480px !important;
}

.dashboard-page--export-standard .dashboard-grid__item--stock {
  grid-column: span 6 !important;
}

.dashboard-page--export-standard .dashboard-grid__item--device {
  grid-column: 1 / -1 !important;
}

.dashboard-page--export-standard .dashboard-grid__item--trend {
  grid-column: 1 / -1 !important;
}

.dashboard-page--export-standard .dashboard-grid__item--unit-toggle {
  grid-column: 1 / -1 !important;
  min-height: auto !important;
  display: flex !important;
  align-items: center !important;
}

.dashboard-page--export-standard.is-scope-exclude .dashboard-grid__item--income {
  grid-column: span 6 !important;
}

.dashboard-page--export-standard.is-scope-exclude .dashboard-grid__item--complaint {
  grid-column: span 6 !important;
}

.dashboard-page--export-standard.is-scope-exclude .complaint-charts__item {
  gap: 10px !important;
}

.dashboard-page--export-standard.is-scope-exclude .complaint-charts__title {
  height: 20px !important;
  line-height: 20px !important;
}

.dashboard-page--export-standard.is-scope-exclude .dashboard-grid__item--income .dashboard-table-wrapper--compact,
.dashboard-page--export-standard.is-scope-exclude .dashboard-grid__item--complaint .dashboard-table-wrapper--small {
  margin-top: 0 !important;
  align-items: flex-start !important;
}

.dashboard-page--export-standard.is-scope-exclude .dashboard-grid__item--income .dashboard-table-wrapper--compact > .dashboard-table {
  flex: 0 0 auto !important;
  width: 100% !important;
}

.dashboard-page--export-standard.is-scope-exclude .dashboard-grid__item--coal {
  grid-column: 1 / span 6 !important;
  grid-row: span 2 !important;
}

.dashboard-page--export-standard.is-scope-exclude .dashboard-grid__item--stock {
  grid-column: 7 / span 6 !important;
}

.dashboard-page--export-standard.is-scope-exclude .dashboard-grid__item--device {
  grid-column: 7 / span 6 !important;
}

.dashboard-page--export-standard.is-scope-exclude .dashboard-grid__item--coal > .dashboard-card,
.dashboard-page--export-standard.is-scope-exclude .dashboard-grid__item--stock > .dashboard-card,
.dashboard-page--export-standard.is-scope-exclude .dashboard-grid__item--device > .dashboard-card {
  padding: 14px 18px !important;
  gap: 8px !important;
  min-height: auto !important;
}

.dashboard-page--export-standard.is-scope-exclude .dashboard-grid__item--coal .dashboard-card__body,
.dashboard-page--export-standard.is-scope-exclude .dashboard-grid__item--stock .dashboard-card__body,
.dashboard-page--export-standard.is-scope-exclude .dashboard-grid__item--device .dashboard-card__body {
  min-height: auto !important;
  gap: 8px !important;
}

.dashboard-page--export-standard.is-scope-exclude .dashboard-grid__item--coal .unit-phase-toggle {
  margin: 2px 0 0 !important;
}

.dashboard-page--export-standard.is-scope-exclude .dashboard-grid__item--coal .dashboard-table-wrapper,
.dashboard-page--export-standard.is-scope-exclude .dashboard-grid__item--stock .dashboard-table-wrapper,
.dashboard-page--export-standard.is-scope-exclude .dashboard-grid__item--device .dashboard-table-wrapper {
  margin-top: 2px !important;
}

.dashboard-page--export-standard.is-scope-exclude .dashboard-grid__item--coal .dashboard-table th,
.dashboard-page--export-standard.is-scope-exclude .dashboard-grid__item--coal .dashboard-table td,
.dashboard-page--export-standard.is-scope-exclude .dashboard-grid__item--stock .dashboard-table th,
.dashboard-page--export-standard.is-scope-exclude .dashboard-grid__item--stock .dashboard-table td,
.dashboard-page--export-standard.is-scope-exclude .dashboard-grid__item--device .dashboard-table th,
.dashboard-page--export-standard.is-scope-exclude .dashboard-grid__item--device .dashboard-table td {
  padding: 5px 10px !important;
}

.dashboard-page--export-standard .dashboard-card {
  flex: 1 1 auto !important;
  min-height: 320px !important;
}

/* 主城区供热服务中心单耗明细：8格宽强制左图右表水平并排排布 */
.dashboard-page--export-standard .center-card__content {
  display: flex !important;
  flex-direction: row !important;
  align-items: stretch !important;
  gap: 16px !important;
}

.dashboard-page--export-standard .center-card__content .dashboard-chart {
  flex: 0 0 46% !important;
  width: 46% !important;
  min-width: 0 !important;
}

.dashboard-page--export-standard .center-card__table {
  flex: 1 1 54% !important;
  width: 54% !important;
  min-width: 0 !important;
  padding: 0 !important;
  height: 100% !important;
}

.dashboard-page--export-standard .center-card__table .dashboard-table th,
.dashboard-page--export-standard .center-card__table .dashboard-table td {
  padding: 8px 10px !important;
}

/* 气温概览四宫格卡片 */
.dashboard-page--export-standard .temp-summary-grid {
  display: grid !important;
  grid-template-columns: 1.4fr 1fr 1fr 1.2fr !important;
  gap: 12px !important;
}

/* 投诉图表卡片 */
.dashboard-page--export-standard .complaint-charts {
  display: grid !important;
  grid-template-columns: repeat(2, minmax(0, 1fr)) !important;
  gap: 16px !important;
}

/* 日趋势工具栏 */
.dashboard-page--export-standard .daily-trend-toolbar {
  flex-direction: row !important;
  align-items: center !important;
  justify-content: space-between !important;
}

/* 热网耗水量组件深层穿透排版锁定 (双栏桌面并排) */
.dashboard-page--export-standard :deep(.water-dumbbell-header) {
  flex-direction: row !important;
  align-items: center !important;
  justify-content: space-between !important;
}

.dashboard-page--export-standard :deep(.water-global-summary-bar) {
  display: grid !important;
  grid-template-columns: 1fr auto 1fr !important;
  align-items: center !important;
  gap: 24px !important;
  padding: 16px 22px !important;
}

.dashboard-page--export-standard :deep(.water-global-metric__val) {
  font-size: 24px !important;
}

.dashboard-page--export-standard :deep(.water-global-metric__compare) {
  font-size: 13.5px !important;
}

.dashboard-page--export-standard :deep(.water-global-metric__divider) {
  display: block !important;
  width: 1px !important;
  height: 44px !important;
  background: #cbd5e1 !important;
}

.dashboard-page--export-standard :deep(.water-columns-grid) {
  display: grid !important;
  grid-template-columns: 1fr auto 1fr !important;
  gap: 16px !important;
  align-items: stretch !important;
}

.dashboard-page--export-standard :deep(.water-columns-divider) {
  display: block !important;
  width: 1px !important;
  background: #e2e8f0 !important;
  margin: 4px 0 !important;
}

.dashboard-page--export-standard :deep(.water-column) {
  min-width: 0 !important;
}

.dashboard-page--export-standard :deep(.water-dumbbell-card) {
  padding: 20px 24px !important;
  border-radius: 16px !important;
  gap: 16px !important;
}

.dashboard-page--export-standard :deep(.water-dumbbell-title) {
  font-size: 20px !important;
}

/* ============================================================
   📱 窄屏手机模式精细化响应式排版适配 (max-width: 767px)
   （限定仅在非 PDF 导出锁定状态下生效，杜绝导出时样式污染）
   ============================================================ */
@media (max-width: 767px) {
  /* 1. 页面容器边距与溢出防撑破 */
  .dashboard-page:not(.dashboard-page--export-standard) {
    padding: 12px 10px !important;
    overflow-x: hidden !important;
    width: 100% !important;
    box-sizing: border-box !important;
  }

  /* 核心容器防撑爆规则：确保所有网格项和卡片不被内部宽表格撑破横向视口 */
  .dashboard-page:not(.dashboard-page--export-standard) .dashboard-grid,
  .dashboard-page:not(.dashboard-page--export-standard) .dashboard-grid__item,
  .dashboard-page:not(.dashboard-page--export-standard) .dashboard-card,
  .dashboard-page:not(.dashboard-page--export-standard) .dashboard-card__body,
  .dashboard-page:not(.dashboard-page--export-standard) .dashboard-summary,
  .dashboard-page:not(.dashboard-page--export-standard) .summary-card,
  .dashboard-page:not(.dashboard-page--export-standard) .dashboard-table-wrapper {
    min-width: 0 !important;
    max-width: 100% !important;
    box-sizing: border-box !important;
  }

  /* 表格横向平滑触控滚动 */
  .dashboard-page:not(.dashboard-page--export-standard) .dashboard-table-wrapper,
  .dashboard-page:not(.dashboard-page--export-standard) .dashboard-table {
    width: 100% !important;
    overflow-x: auto !important;
    -webkit-overflow-scrolling: touch;
  }

  /* 2. 页面头部 Header */
  .dashboard-page:not(.dashboard-page--export-standard) .dashboard-header {
    gap: 12px;
    margin-bottom: 16px;
  }

  .dashboard-page:not(.dashboard-page--export-standard) .dashboard-header__title {
    font-size: 20px !important;
  }

  .dashboard-page:not(.dashboard-page--export-standard) .dashboard-header__subtitle {
    font-size: 12px;
  }

  .dashboard-page:not(.dashboard-page--export-standard) .dashboard-scope-group {
    width: 100%;
    padding: 6px 10px;
    box-sizing: border-box;
  }

  .dashboard-page:not(.dashboard-page--export-standard) .dashboard-scope-group__meta {
    padding-left: 0;
    border-left: none;
  }

  .dashboard-page:not(.dashboard-page--export-standard) .dashboard-header__actions {
    width: 100%;
    padding: 10px 12px;
    gap: 10px;
    box-sizing: border-box;
  }

  .dashboard-page:not(.dashboard-page--export-standard) .dashboard-header__date-group {
    width: 100%;
    display: flex;
    align-items: center;
    justify-content: space-between;
  }

  .dashboard-page:not(.dashboard-page--export-standard) .dashboard-header__date-group input[type='date'] {
    flex: 1;
    min-width: 0;
    padding: 6px 8px;
    font-size: 14px;
    box-sizing: border-box;
  }

  .dashboard-page:not(.dashboard-page--export-standard) .pdf-download-btn {
    width: 100%;
    padding: 8px;
    font-size: 13px;
    text-align: center;
    justify-content: center;
  }

  .dashboard-page:not(.dashboard-page--export-standard) .dashboard-cache-controls {
    width: 100%;
    min-width: 0;
  }

  .dashboard-page:not(.dashboard-page--export-standard) .dashboard-cache-buttons {
    width: 100%;
    display: flex;
    justify-content: space-between;
    gap: 8px;
  }

  /* 3. 核心指标卡 (summary-card) */
  .dashboard-page:not(.dashboard-page--export-standard) .dashboard-summary {
    gap: 10px;
    margin-bottom: 16px;
  }

  .dashboard-page:not(.dashboard-page--export-standard) .summary-card {
    padding: 14px 12px;
    gap: 10px;
    border-radius: 12px;
  }

  .dashboard-page:not(.dashboard-page--export-standard) .summary-card__icon {
    width: 38px;
    height: 38px;
    flex-shrink: 0;
    border-radius: 10px;
  }

  .dashboard-page:not(.dashboard-page--export-standard) .summary-card__icon::before {
    width: 24px;
    height: 24px;
  }

  .dashboard-page:not(.dashboard-page--export-standard) .summary-card__value {
    font-size: 20px;
  }

  .dashboard-page:not(.dashboard-page--export-standard) .summary-card__value--paired {
    font-size: 16px;
    gap: 6px;
    flex-wrap: wrap;
  }

  .dashboard-page:not(.dashboard-page--export-standard) .summary-card__delta {
    font-size: 12px;
    margin-left: 2px;
  }

  /* 4. 通用卡片内部样式 */
  .dashboard-page:not(.dashboard-page--export-standard) .dashboard-card {
    padding: 14px 12px;
    border-radius: 12px;
    gap: 12px;
  }

  .dashboard-page:not(.dashboard-page--export-standard) .dashboard-card__header {
    gap: 6px;
  }

  .dashboard-page:not(.dashboard-page--export-standard) .dashboard-card__title {
    font-size: 16px;
    line-height: 1.4;
  }

  .dashboard-page:not(.dashboard-page--export-standard) .dashboard-card__extra {
    font-size: 11px;
  }

  /* 5. 单耗切换栏与工具条 */
  .dashboard-page:not(.dashboard-page--export-standard) .unit-phase-toggle {
    width: 100%;
    padding: 8px 10px;
    background: rgba(255, 255, 255, 0.7);
    border-radius: 10px;
    box-sizing: border-box;
  }

  .dashboard-page:not(.dashboard-page--export-standard) .unit-phase-toggle__btn {
    padding: 4px 10px;
    font-size: 12px;
  }

  .dashboard-page:not(.dashboard-page--export-standard) .coal-phase-toggle {
    flex-wrap: wrap;
  }

  .dashboard-page:not(.dashboard-page--export-standard) .daily-trend-toolbar {
    flex-direction: column;
    align-items: flex-start;
    gap: 8px;
  }

  /* 6. 电力现货与调度卡片 */
  .dashboard-page:not(.dashboard-page--export-standard) .spot-kpi-bar {
    grid-template-columns: repeat(2, 1fr) !important;
    gap: 8px;
  }

  .dashboard-page:not(.dashboard-page--export-standard) .spot-kpi-item {
    padding: 8px 10px;
  }

  .dashboard-page:not(.dashboard-page--export-standard) .spot-kpi-item__label {
    font-size: 11px;
  }

  .dashboard-page:not(.dashboard-page--export-standard) .spot-kpi-item__value {
    font-size: 18px;
  }

  .dashboard-page:not(.dashboard-page--export-standard) .dispatch-event-row {
    grid-template-columns: 46px 1fr;
    gap: 6px 8px;
  }

  /* 7. 主城区服务中心指标选择器 */
  .dashboard-page:not(.dashboard-page--export-standard) .center-card__controls {
    flex-wrap: wrap;
    gap: 6px;
  }

  .dashboard-page:not(.dashboard-page--export-standard) .center-card__metric-btn {
    padding: 4px 10px;
    font-size: 12px;
  }
}
</style>

<style>
/* 全局页面视口防横向滚动条闪烁 */
body.body--export-pdf-locked {
  overflow-x: hidden !important;
}
</style>
