<template>
  <div class="joint-eval-view">
    <AppHeader />
    <main class="joint-eval-main">
      <div class="top-nav-bar">
        <Breadcrumbs :items="breadcrumbItems" />
        <div class="header-actions">
          <button
            class="btn ghost-btn"
            type="button"
            :disabled="loading"
            @click="fetchEvaluation"
          >
            <span>🔄</span>
            <span>{{ loading ? '测算中…' : '刷新测算' }}</span>
          </button>
          <button
            v-if="canExtractXlsx"
            class="btn export-btn"
            type="button"
            :disabled="loading || !dailyRows.length"
            @click="exportExcel"
          >
            <span>📥</span>
            <span>导出 Excel</span>
          </button>
        </div>
      </div>

      <!-- 顶部横幅与口径说明 -->
      <section class="hero-banner">
        <div class="hero-left">
          <div class="hero-badges">
            <span class="badge-season">{{ seasonPeriodLabel }} 供暖期</span>
            <span class="badge-window">有效评价窗口：{{ seasonWindowLabel }}</span>
          </div>
          <h1 class="hero-title">主城区供热联合评价模型</h1>
          <p class="hero-subtitle">
            以采暖度日数HDD20为基础，构建“投入偏差 × 服务效果”双维联合诊断体系
          </p>
        </div>

        <div class="hero-meta-grid">
          <div class="meta-tile">
            <span class="meta-label">基准业务日期</span>
            <strong class="meta-value font-mono">{{ payload?.default_biz_date || '—' }}</strong>
          </div>
          <div class="meta-tile">
            <span class="meta-label">主城区收费面积（GongRe）</span>
            <strong class="meta-value font-mono" :class="{ 'text-warn': areaMissing }">
              {{ areaText }}
            </strong>
          </div>
          <div class="meta-tile">
            <span class="meta-label">有效测算天数</span>
            <strong class="meta-value font-mono">{{ payload?.valid_day_count ?? 0 }} 天</strong>
          </div>
        </div>
      </section>

      <!-- 异常/缺失提醒条 -->
      <div v-if="areaMissing && !loading" class="alert-banner alert-error">
        <span>⚠️ 未读取到当前供暖季（{{ payload?.season_period }}）常量表中 <code>GongRe</code> 的供暖收费面积（<code>amount_heating_fee_area</code>），请先前往“常量指标页面”完成维护后再进行联合测算。</span>
      </div>
      <div v-if="excludedCount > 0" class="alert-banner alert-warn">
        <span>
          🧹 已自动剔除 <b>{{ excludedCount }}</b> 个测算外日期（11.1–11.4 启动期 / 4.1–4.5 供暖末期）：
          <span class="excluded-preview">{{ excludedDatesPreview }}</span>
        </span>
      </div>
      <div v-if="incompleteDaysCount > 0" class="alert-banner alert-info">
        <span>
          ℹ️ 当前区间内有 <b>{{ incompleteDaysCount }}</b> 天缺少完整日报、投诉或前 3 日气温数据（明细表中已标注），汇总比值仅基于完整有效维度累加计算。
        </span>
      </div>

      <!-- 控制台 -->
      <section class="card control-deck">
        <div class="control-row">
          <div class="mode-tabs" role="tablist" aria-label="评价时间模式">
            <button
              v-for="m in modeOptions"
              :key="m.value"
              type="button"
              role="tab"
              :aria-selected="queryState.mode === m.value"
              :class="['mode-tab', { active: queryState.mode === m.value }]"
              @click="switchMode(m.value)"
            >
              <span>{{ m.icon }}</span>
              <span>{{ m.label }}</span>
            </button>
          </div>

          <div class="quick-presets">
            <span class="preset-title">快捷视图：</span>
            <button
              v-for="preset in quickPresets"
              :key="preset.key"
              type="button"
              class="preset-chip"
              @click="applyQuickPreset(preset.key)"
            >
              {{ preset.label }}
            </button>
          </div>
        </div>

        <!-- 各模式专属参数区 -->
        <div class="params-row">
          <!-- 单日模式 -->
          <template v-if="queryState.mode === 'single'">
            <label class="param-field">
              <span class="param-label">评价单日</span>
              <input
                v-model="queryState.bizDate"
                type="date"
                class="param-input"
                @change="fetchEvaluation"
              />
            </label>
            <div class="param-field">
              <span class="param-label">附带轨迹周期数（自当日向前）</span>
              <div class="pill-group">
                <button
                  v-for="n in [1, 7, 14]"
                  :key="`single-trace-${n}`"
                  type="button"
                  :class="['count-pill', { active: queryState.singleTraceDays === n }]"
                  @click="setSingleTraceDays(n)"
                >
                  {{ n === 1 ? '仅当日' : `近 ${n} 日` }}
                </button>
              </div>
            </div>
          </template>

          <!-- 多周期滚动模式 -->
          <template v-else-if="queryState.mode === 'rolling'">
            <label class="param-field">
              <span class="param-label">截止基准日</span>
              <input
                v-model="queryState.endDate"
                type="date"
                class="param-input"
                @change="fetchEvaluation"
              />
            </label>
            <div class="param-field">
              <span class="param-label">单周期跨度</span>
              <div class="pill-group">
                <button
                  v-for="opt in periodSpanOptions"
                  :key="`span-${opt.days}`"
                  type="button"
                  :class="['count-pill', { active: queryState.periodDays === opt.days }]"
                  @click="setRollingSpan(opt.days)"
                >
                  {{ opt.label }}
                </button>
              </div>
            </div>
            <div class="param-field">
              <span class="param-label">显示周期数量</span>
              <div class="pill-group">
                <button
                  v-for="cnt in [3, 5, 7, 10, 12]"
                  :key="`cnt-${cnt}`"
                  type="button"
                  :class="['count-pill', { active: queryState.periodCount === cnt }]"
                  @click="setRollingCount(cnt)"
                >
                  {{ cnt }} 期
                </button>
                <input
                  v-model.number="queryState.periodCount"
                  type="number"
                  min="1"
                  max="60"
                  class="param-number-input"
                  title="自定义显示周期数量（1~60）"
                  @change="clampAndFetchRollingCount"
                />
              </div>
            </div>
          </template>

          <!-- 自定义时段模式 -->
          <template v-else>
            <label class="param-field">
              <span class="param-label">起始日期</span>
              <input
                v-model="queryState.startDate"
                type="date"
                class="param-input"
                @change="fetchEvaluation"
              />
            </label>
            <label class="param-field">
              <span class="param-label">结束日期</span>
              <input
                v-model="queryState.endDate"
                type="date"
                class="param-input"
                @change="fetchEvaluation"
              />
            </label>
          </template>
        </div>
      </section>

      <!-- 加载或错误态 -->
      <section v-if="errorMessage" class="card state-card error-state">
        <p>{{ errorMessage }}</p>
      </section>
      <section v-else-if="loading && !payload" class="card state-card">
        <p>正在计算主城区联合评价模型，请稍候…</p>
      </section>
      <section v-else-if="payload && !hasValidEvaluation" class="card state-card empty-eval-state">
        <div class="empty-icon">📅</div>
        <h3>所选日期不在模型有效测算范围内</h3>
        <p>
          当前模型有效评价区间为 <b>每年 11月5日 — 次年3月31日</b>（已自动剔除 11.1–11.4 启动初期与 4.1–4.5 供暖末期）。
          请切换至有效区间内的日期查看联合评价结果。
        </p>
      </section>

      <!-- 主体结果区 -->
      <template v-else-if="payload && summary">
        <!-- 4 张诊断 KPI 卡 -->
        <section class="kpi-grid">
          <!-- 卡 1：供热偏差率 -->
          <article class="kpi-card" :class="deviationToneClass">
            <div class="kpi-head">
              <span class="kpi-title">气象修正供热偏差率</span>
              <span class="kpi-tag">{{ summaryLabel }}</span>
            </div>
            <div class="kpi-main">
              <span class="kpi-value font-mono">{{ formatSignedPercent(summary.heat_deviation_pct) }}</span>
            </div>
            <div class="kpi-details">
              <div class="kpi-detail-item">
                <span>实际总耗热</span>
                <strong class="font-mono">{{ formatNum(summary.actual_heat_gj, 0) }} GJ</strong>
              </div>
              <div class="kpi-detail-item">
                <span>参考总耗热</span>
                <strong class="font-mono">{{ formatNum(summary.ref_heat_gj, 0) }} GJ</strong>
              </div>
              <div class="kpi-detail-item">
                <span>耗热差额</span>
                <strong class="font-mono">{{ formatSignedNum(summary.heat_delta_gj, 0) }} GJ</strong>
              </div>
            </div>
            <p class="kpi-footnote">{{ summary.band_status?.label || '—' }}</p>
          </article>

          <!-- 卡 2：投诉强度指数 -->
          <article class="kpi-card" :class="complaintToneClass">
            <div class="kpi-head">
              <span class="kpi-title">用户投诉强度指数</span>
              <span class="kpi-tag">基准线 = 100</span>
            </div>
            <div class="kpi-main">
              <span class="kpi-value font-mono">{{ formatNum(summary.complaint_index, 1) }}</span>
            </div>
            <div class="kpi-details">
              <div class="kpi-detail-item">
                <span>实际省市投诉</span>
                <strong class="font-mono">{{ formatNum(summary.actual_complaints, 0) }} 件</strong>
              </div>
              <div class="kpi-detail-item">
                <span>同月参考投诉</span>
                <strong class="font-mono">{{ formatNum(summary.ref_complaints, 1) }} 件</strong>
              </div>
              <div class="kpi-detail-item">
                <span>投诉差额</span>
                <strong class="font-mono">{{ formatSignedNum(summary.complaint_delta, 1) }} 件</strong>
              </div>
            </div>
            <p class="kpi-footnote">基于近两季同口径分月单位面积投诉率折算</p>
          </article>

          <!-- 卡 3：四象限联合定性 -->
          <article class="kpi-card kpi-quadrant" :style="quadrantCardStyle">
            <div class="kpi-head">
              <span class="kpi-title">四象限联合诊断</span>
              <span class="kpi-tag">投入 × 服务</span>
            </div>
            <div class="quadrant-hero">
              <span class="quadrant-pill" :style="{ backgroundColor: activeQuadrantColor }">
                {{ summary.quadrant?.name || '暂无定性' }}
              </span>
              <span class="quadrant-diagnosis">{{ summary.quadrant?.diagnosis || '数据不完整' }}</span>
            </div>
            <p class="quadrant-action">
              {{ summary.quadrant?.action || '请核对当日站内耗热量、投诉量及前 3 日气温是否完整。' }}
            </p>
          </article>

          <!-- 卡 4：气象与单耗表现 -->
          <article class="kpi-card tone-slate">
            <div class="kpi-head">
              <span class="kpi-title">气象需求与日均单耗</span>
              <span class="kpi-tag">有效 {{ summary.valid_days }} 天</span>
            </div>
            <div class="kpi-main">
              <span class="kpi-value font-mono">{{ formatNum(summary.actual_unit_heat_avg, 2) }}</span>
              <span class="kpi-unit">GJ/万㎡·日</span>
            </div>
            <div class="kpi-details">
              <div class="kpi-detail-item">
                <span>模型参考单耗</span>
                <strong class="font-mono">{{ formatNum(summary.ref_unit_heat_avg, 2) }} GJ/万㎡</strong>
              </div>
              <div class="kpi-detail-item">
                <span>区间平均气温</span>
                <strong class="font-mono">{{ formatNum(summary.avg_temp, 2) }} ℃</strong>
              </div>
              <div class="kpi-detail-item">
                <span>当日 / 前3日 HDD20</span>
                <strong class="font-mono">
                  {{ formatNum(summary.avg_hdd20_today, 2) }} / {{ formatNum(summary.avg_hdd20_prev3, 2) }}
                </strong>
              </div>
            </div>
            <p class="kpi-footnote">
              {{ queryState.mode === 'single' && trajectorySummary ? `近 ${trajectorySummary.valid_days} 日轨迹累计偏差 ${formatSignedPercent(trajectorySummary.heat_deviation_pct)}，指数 ${formatNum(trajectorySummary.complaint_index, 1)}` : '先累计区间总量，再求偏差率与投诉指数' }}
            </p>
          </article>
        </section>

        <!-- 走势图拖选分组聚合对比条（存在分组时显示） -->
        <section v-if="aggregatedGroups.length > 0" class="card group-compare-bar">
          <div class="group-bar-head">
            <div class="group-bar-title">
              <span>📊 拖选分组聚合对比</span>
              <span class="group-count-badge">{{ aggregatedGroups.length }} 组</span>
              <span class="group-bar-subhint">支持区间重叠 · 点击胶囊可锁定定位，双击或点 ✎ 可重命名</span>
            </div>
            <div class="group-bar-actions">
              <label class="toggle-chip">
                <input v-model="chartOptions.onlyShowGroups" type="checkbox" @change="renderActiveCharts" />
                <span>仅看分组点</span>
              </label>
              <button
                type="button"
                class="group-clear-btn"
                @click="clearAllCustomGroups"
              >
                清空分组
              </button>
            </div>
          </div>

          <div class="group-pills-list">
            <div
              v-for="g in aggregatedGroups"
              :key="g.id"
              :class="[
                'group-pill',
                {
                  'is-focused': focusedGroupId === g.id,
                  'is-hovered': hoveredGroupId === g.id && focusedGroupId !== g.id,
                },
              ]"
              :style="{ '--group-color': g.color }"
              @click="toggleFocusGroup(g.id)"
              @mouseenter="previewGroupInCharts(g.id)"
              @mouseleave="clearGroupPreview"
            >
              <span class="group-color-dot" :style="{ backgroundColor: g.color }"></span>

              <template v-if="editingGroupId === g.id">
                <input
                  v-model="editingGroupName"
                  type="text"
                  class="group-rename-input"
                  maxlength="24"
                  @click.stop
                  @keydown.enter.prevent="commitRenameGroup"
                  @keydown.esc.prevent="cancelRenameGroup"
                  @blur="commitRenameGroup"
                />
              </template>
              <template v-else>
                <strong class="group-pill-name" @dblclick.stop="startRenameGroup(g)">{{ g.name }}</strong>
              </template>

              <span class="group-pill-dates font-mono">{{ formatGroupDateLabel(g) }} · {{ g.validDays }}天</span>
              <span class="group-pill-metrics font-mono">
                <em :class="deviationTextClass(g.heatDeviationPct)">{{ formatSignedPercent(g.heatDeviationPct) }}</em>
                <span class="metric-sep">/</span>
                <em :class="complaintTextClass(g.complaintIndex)">指数 {{ formatNum(g.complaintIndex, 1) }}</em>
              </span>

              <button
                type="button"
                class="group-pill-icon-btn"
                title="重命名分组"
                @click.stop="startRenameGroup(g)"
              >
                ✎
              </button>
              <button
                type="button"
                class="group-pill-icon-btn remove"
                title="移除该分组"
                @click.stop="removeCustomGroup(g.id)"
              >
                ✕
              </button>
            </div>
          </div>
        </section>

        <!-- 图表区：左侧四象限主图 + 右侧双区趋势对照图 -->
        <section class="charts-layout">
          <!-- 四象限演进轨迹图 -->
          <article class="card chart-card quadrant-chart-card">
            <header class="chart-header">
              <div>
                <h2
                  class="chart-title chart-title-clickable"
                  title="点击弹出并全屏展示"
                  @click="openFullscreenChart('quadrant')"
                >
                  <span>四象限联合评价演进轨迹</span>
                  <span class="title-expand-hint" aria-hidden="true">⤢</span>
                </h2>
                <p class="chart-desc">
                  横轴：气象修正供热偏差率（0% 为中性线）；纵轴：用户投诉强度指数（100 为中性线）。按时间序号串联演进路径。
                </p>
              </div>
              <div class="chart-toggles">
                <button
                  v-if="highlightedRowKey"
                  type="button"
                  class="lock-focus-chip"
                  title="点击解除锁定"
                  @click="toggleFocusedRow(highlightedRowKey)"
                >
                  <span>📌 已锁定：{{ focusedPointLabel }}</span>
                  <span class="lock-close">✕</span>
                </button>
                <button
                  v-if="focusedGroupMeta"
                  type="button"
                  class="lock-focus-chip group-lock-chip"
                  :style="{ color: focusedGroupMeta.color, borderColor: hexToRgba(focusedGroupMeta.color, 0.55), backgroundColor: hexToRgba(focusedGroupMeta.color, 0.08) }"
                  title="点击解除分组锁定"
                  @click="toggleFocusGroup(focusedGroupMeta.id)"
                >
                  <span>◆ 分组：{{ focusedGroupMeta.name }}</span>
                  <span class="lock-close">✕</span>
                </button>
                <label class="toggle-chip">
                  <input v-model="chartOptions.showEmpiricalBand" type="checkbox" @change="renderActiveCharts" />
                  <span>5%–95% 经验带</span>
                </label>
                <div class="table-view-switch" role="group" aria-label="点位着色模式">
                  <button
                    v-for="cm in quadrantColorModeOptions"
                    :key="`inline-cm-${cm.value}`"
                    type="button"
                    :class="['sub-tab', { active: chartOptions.colorMode === cm.value }]"
                    :title="cm.hint"
                    @click="setQuadrantColorMode(cm.value)"
                  >
                    {{ cm.label }}
                  </button>
                </div>
                <label v-if="hasAggregatePoint" class="toggle-chip">
                  <input v-model="chartOptions.showAggregateStar" type="checkbox" @change="renderActiveCharts" />
                  <span>★ 区间汇总点</span>
                </label>
                <label class="toggle-chip">
                  <input v-model="chartOptions.showArrowLines" type="checkbox" @change="renderActiveCharts" />
                  <span>演进箭头线</span>
                </label>
                <label v-if="aggregatedGroups.length > 0" class="toggle-chip">
                  <input v-model="chartOptions.onlyShowGroups" type="checkbox" @change="renderActiveCharts" />
                  <span>仅看分组点</span>
                </label>
                <button
                  type="button"
                  class="fullscreen-trigger-btn"
                  title="点击弹出并全屏展示"
                  @click="openFullscreenChart('quadrant')"
                >
                  <span aria-hidden="true">⛶</span>
                  <span>全屏</span>
                </button>
              </div>
            </header>

            <div v-if="chartOptions.colorMode === 'time' && trajectoryTimeMeta" class="time-order-strip">
              <span class="time-order-badge start">起点 {{ trajectoryTimeMeta.firstLabel }}</span>
              <span class="time-order-bar" aria-hidden="true"></span>
              <span class="time-order-badge end">最新 {{ trajectoryTimeMeta.lastLabel }}</span>
              <span class="time-order-hint">
                {{ chartOptions.showArrowLines ? '点位由小到大、颜色由晴空蓝渐变至珊瑚红，箭头指示推进方向' : '点位由小到大、颜色由晴空蓝渐变至珊瑚红' }}
              </span>
            </div>
            <div v-else-if="chartOptions.colorMode === 'temp' && trajectoryTempMeta" class="time-order-strip">
              <span class="time-order-badge temp-cold">最低 {{ formatNum(trajectoryTempMeta.minTemp, 1) }}℃</span>
              <span class="time-order-bar temp-bar" aria-hidden="true"></span>
              <span class="time-order-badge temp-hot">最高 {{ formatNum(trajectoryTempMeta.maxTemp, 1) }}℃</span>
              <span class="time-order-hint">
                {{
                  trajectoryTempMeta.hasRange
                    ? (chartOptions.showArrowLines
                        ? '点位按所选期间气温相对高低着色（紫色最低温 → 过渡色 → 红色最高温），箭头按起止均值过渡着色'
                        : '点位按所选期间气温相对高低着色（紫色最低温 → 过渡色 → 红色最高温）')
                    : (chartOptions.showArrowLines
                        ? '所选期间有效气温相同，点位与箭头均以中性过渡色着色'
                        : '所选期间有效气温相同，点位以中性过渡色着色')
                }}
              </span>
            </div>

            <div ref="quadrantChartEl" class="chart-canvas quadrant-canvas"></div>
          </article>

          <!-- 逐日/逐期单耗与投诉联动图 -->
          <article class="card chart-card trend-chart-card">
            <header class="chart-header">
              <div>
                <h2
                  class="chart-title chart-title-clickable"
                  title="点击弹出并全屏展示"
                  @click="openFullscreenChart('trend')"
                >
                  <span>{{ trendMetricMode === 'heat' ? '耗热量对照与投诉强度联动走势' : '单耗对照与投诉强度联动走势' }}</span>
                  <span class="title-expand-hint" aria-hidden="true">⤢</span>
                </h2>
                <p class="chart-desc">
                  {{
                    trendMetricMode === 'heat'
                      ? '上图：实际耗热量 vs 参考耗热量基准；下图：实际投诉量（按象限着色）vs 参考投诉基准。'
                      : '上图：实际单耗 vs 参考单耗基准；下图：实际投诉量（按象限着色）vs 参考投诉基准。'
                  }}
                </p>
              </div>
              <div class="chart-toggles">
                <div class="table-view-switch" role="group" aria-label="走势口径切换">
                  <button
                    type="button"
                    :class="['sub-tab', { active: trendMetricMode === 'heat' }]"
                    @click="setTrendMetricMode('heat')"
                  >
                    耗热量(GJ)
                  </button>
                  <button
                    type="button"
                    :class="['sub-tab', { active: trendMetricMode === 'unit' }]"
                    @click="setTrendMetricMode('unit')"
                  >
                    单耗(GJ/万㎡)
                  </button>
                </div>
                <button
                  type="button"
                  :class="['trend-drag-btn', { active: trendDragSelectMode }]"
                  title="桌面端可直接横向拖拽框选多个区间；移动端开启后可单指横向拖选分组"
                  @click="trendDragSelectMode = !trendDragSelectMode"
                >
                  <span aria-hidden="true">◫</span>
                  <span>{{ trendDragSelectMode ? '拖选分组中' : '拖选分组' }}</span>
                </button>
                <button
                  type="button"
                  class="fullscreen-trigger-btn"
                  title="点击弹出并全屏展示"
                  @click="openFullscreenChart('trend')"
                >
                  <span aria-hidden="true">⛶</span>
                  <span>全屏</span>
                </button>
              </div>
            </header>
            <div class="trend-hint-strip">
              <span>
                💡 <b>快捷分组</b>：直接在图内横向拖选区间（可重叠多选），即可在左图聚合显示各组点位；轻点单柱仍可锁定单日联动。
              </span>
              <span v-if="dragPreviewMeta" class="drag-live-badge">
                正在框选：{{ dragPreviewMeta.startLabel }} ~ {{ dragPreviewMeta.endLabel }}（{{ dragPreviewMeta.count }} 项）
              </span>
            </div>
            <div
              ref="trendChartEl"
              :class="['chart-canvas', 'trend-canvas', { 'is-drag-select': trendDragSelectMode }]"
            ></div>
          </article>
        </section>

        <!-- 结构化明细表 -->
        <section class="card table-card">
          <header class="table-header">
            <div class="table-title-group">
              <h2 class="chart-title">联合评价测算明细</h2>
              <div v-if="queryState.mode === 'rolling' && queryState.periodDays > 1" class="table-view-switch">
                <button
                  type="button"
                  :class="['sub-tab', { active: tableViewMode === 'periods' }]"
                  @click="tableViewMode = 'periods'"
                >
                  按周期汇总 ({{ periods.length }})
                </button>
                <button
                  type="button"
                  :class="['sub-tab', { active: tableViewMode === 'daily' }]"
                  @click="tableViewMode = 'daily'"
                >
                  逐日明细 ({{ dailyRows.length }})
                </button>
              </div>
            </div>

            <div class="quadrant-filters">
              <button
                type="button"
                :class="['q-filter-btn', { active: selectedQuadrantFilter === 'ALL' }]"
                @click="selectedQuadrantFilter = 'ALL'"
              >
                全部 ({{ activeTableSourceRows.length }})
              </button>
              <button
                v-for="q in quadrantLegendList"
                :key="`filter-${q.code}`"
                type="button"
                :class="['q-filter-btn', { active: selectedQuadrantFilter === q.code }]"
                @click="selectedQuadrantFilter = q.code"
              >
                <i class="q-dot" :style="{ backgroundColor: q.color }"></i>
                {{ q.short_name }} ({{ countRowsByQuadrant(q.code) }})
              </button>
            </div>
          </header>

          <p class="mobile-scroll-hint">← 左右滑动查看全列指标，轻触行可锁定图内联动 →</p>
          <div class="table-scroll">
            <table class="eval-table">
              <thead>
                <tr>
                  <th>{{ tableViewMode === 'periods' && queryState.mode === 'rolling' && queryState.periodDays > 1 ? '评价周期' : '日期' }}</th>
                  <th class="num">日均气温(℃)</th>
                  <th class="num">当日HDD20</th>
                  <th class="num">前3日均值</th>
                  <th class="num">实际单耗<br /><small>GJ/万㎡·日</small></th>
                  <th class="num">参考单耗<br /><small>GJ/万㎡·日</small></th>
                  <th class="num">实际耗热(GJ)</th>
                  <th class="num">参考耗热(GJ)</th>
                  <th class="num">供热偏差率(%)</th>
                  <th class="num">实际投诉(件)</th>
                  <th class="num">参考投诉(件)</th>
                  <th class="num">投诉强度指数</th>
                  <th>象限归属</th>
                </tr>
              </thead>
              <tbody>
                <tr
                  v-for="row in filteredTableRows"
                  :key="row._rowKey"
                  :class="{
                    'row-highlighted': highlightedRowKey === row._rowKey,
                    'row-hovered': hoveredRowKey === row._rowKey && highlightedRowKey !== row._rowKey,
                    'row-incomplete': row._isIncomplete,
                  }"
                  @click="toggleFocusedRow(row._rowKey)"
                  @mouseenter="previewRowInCharts(row._rowKey)"
                  @mouseleave="clearChartSyncPreview"
                >
                  <td class="font-mono cell-date">
                    <span>{{ row._label }}</span>
                    <span v-if="row._daysLabel" class="days-mini-tag">{{ row._daysLabel }}</span>
                    <span v-if="row._missingHint" class="missing-tip" :title="row._missingHint">缺数</span>
                  </td>
                  <td class="num font-mono">{{ formatNum(row._avgTemp, 2) }}</td>
                  <td class="num font-mono">{{ formatNum(row._hddToday, 2) }}</td>
                  <td class="num font-mono">{{ formatNum(row._hddPrev3, 2) }}</td>
                  <td class="num font-mono">{{ formatNum(row._actualUnitHeat, 2) }}</td>
                  <td class="num font-mono">{{ formatNum(row._refUnitHeat, 2) }}</td>
                  <td class="num font-mono">{{ formatNum(row._actualHeat, 0) }}</td>
                  <td class="num font-mono">{{ formatNum(row._refHeat, 0) }}</td>
                  <td class="num font-mono" :class="deviationTextClass(row._deviation)">
                    {{ formatSignedPercent(row._deviation) }}
                  </td>
                  <td class="num font-mono">{{ formatNum(row._actualComplaints, 0) }}</td>
                  <td class="num font-mono">{{ formatNum(row._refComplaints, 1) }}</td>
                  <td class="num font-mono" :class="complaintTextClass(row._complaintIndex)">
                    {{ formatNum(row._complaintIndex, 1) }}
                  </td>
                  <td>
                    <span
                      v-if="row._quadrant"
                      class="table-q-badge"
                      :style="{ backgroundColor: `${row._quadrant.color}1A`, color: row._quadrant.color, borderColor: `${row._quadrant.color}55` }"
                    >
                      {{ row._quadrant.short_name }}
                    </span>
                    <span v-else class="text-muted">—</span>
                  </td>
                </tr>
              </tbody>
              <tfoot v-if="summaryForTableFoot">
                <tr class="summary-foot-row">
                  <td><strong>合计</strong></td>
                  <td class="num font-mono">{{ formatNum(summaryForTableFoot.avg_temp, 2) }}</td>
                  <td class="num font-mono">{{ formatNum(summaryForTableFoot.avg_hdd20_today, 2) }}</td>
                  <td class="num font-mono">{{ formatNum(summaryForTableFoot.avg_hdd20_prev3, 2) }}</td>
                  <td class="num font-mono">{{ formatNum(summaryForTableFoot.actual_unit_heat_avg, 2) }}</td>
                  <td class="num font-mono">{{ formatNum(summaryForTableFoot.ref_unit_heat_avg, 2) }}</td>
                  <td class="num font-mono">{{ formatNum(summaryForTableFoot.actual_heat_gj, 0) }}</td>
                  <td class="num font-mono">{{ formatNum(summaryForTableFoot.ref_heat_gj, 0) }}</td>
                  <td class="num font-mono" :class="deviationTextClass(summaryForTableFoot.heat_deviation_pct)">
                    {{ formatSignedPercent(summaryForTableFoot.heat_deviation_pct) }}
                  </td>
                  <td class="num font-mono">{{ formatNum(summaryForTableFoot.actual_complaints, 0) }}</td>
                  <td class="num font-mono">{{ formatNum(summaryForTableFoot.ref_complaints, 1) }}</td>
                  <td class="num font-mono" :class="complaintTextClass(summaryForTableFoot.complaint_index)">
                    {{ formatNum(summaryForTableFoot.complaint_index, 1) }}
                  </td>
                  <td>
                    <span
                      v-if="summaryForTableFoot.quadrant"
                      class="table-q-badge"
                      :style="{ backgroundColor: `${summaryForTableFoot.quadrant.color}1A`, color: summaryForTableFoot.quadrant.color, borderColor: `${summaryForTableFoot.quadrant.color}55` }"
                    >
                      {{ summaryForTableFoot.quadrant.short_name }}
                    </span>
                  </td>
                </tr>
              </tfoot>
            </table>
          </div>
        </section>

        <!-- 可折叠模型基准参数透明卡 -->
        <section class="card spec-card">
          <button
            type="button"
            class="spec-toggle-btn"
            :aria-expanded="showModelSpec"
            @click="showModelSpec = !showModelSpec"
          >
            <span>📐 模型公式与参数</span>
            <span class="spec-chevron">{{ showModelSpec ? '▲' : '▼' }}</span>
          </button>

          <div v-if="showModelSpec && payload?.model_spec" class="spec-body">
            <div class="spec-formula-box">
              <div class="formula-title">气象修正参考单耗公式</div>
              <code class="formula-code">{{ payload.model_spec.equation }}</code>
              <p class="formula-meta">
                适用窗口：{{ payload.model_spec.valid_window_rule }} ｜ 区间汇总方式：先累计区间总实际值与总参考值，再计算偏差率与投诉强度指数。
              </p>
            </div>

            <div class="spec-tables-grid">
              <div class="spec-mini-box">
                <h4>分月参考修正与投诉率基准</h4>
                <div class="mini-table-scroll">
                  <table class="mini-spec-table">
                    <thead>
                      <tr>
                        <th>月份</th>
                        <th class="num">耗热月份修正 (GJ/万㎡·日)</th>
                        <th class="num">参考投诉率 (件/万㎡·日)</th>
                      </tr>
                    </thead>
                    <tbody>
                      <tr v-for="(adj, idx) in payload.model_spec.month_heat_adjustments" :key="adj.month">
                        <td>{{ adj.label }}</td>
                        <td class="num font-mono">{{ adj.adjustment > 0 ? `+${adj.adjustment.toFixed(4)}` : adj.adjustment.toFixed(4) }}</td>
                        <td class="num font-mono">{{ payload.model_spec.month_complaint_rates[idx]?.rate_per_10k_m2_day?.toFixed(6) }}</td>
                      </tr>
                    </tbody>
                  </table>
                </div>
              </div>

              <div class="spec-mini-box">
                <h4>历史经验波动参考带（5%—95% 分位）</h4>
                <div class="mini-table-scroll">
                  <table class="mini-spec-table">
                    <thead>
                      <tr>
                        <th>评价周期</th>
                        <th class="num">5%下界(%)</th>
                        <th class="num">中位数(%)</th>
                        <th class="num">95%上界(%)</th>
                        <th class="num">偏差率RMSE(%)</th>
                      </tr>
                    </thead>
                    <tbody>
                      <tr v-for="band in payload.model_spec.empirical_bands" :key="band.period_days">
                        <td>{{ band.label }}</td>
                        <td class="num font-mono">{{ band.p5.toFixed(2) }}</td>
                        <td class="num font-mono">{{ band.median > 0 ? `+${band.median.toFixed(2)}` : band.median.toFixed(2) }}</td>
                        <td class="num font-mono">+{{ band.p95.toFixed(2) }}</td>
                        <td class="num font-mono">{{ band.rmse.toFixed(2) }}</td>
                      </tr>
                    </tbody>
                  </table>
                </div>
              </div>
            </div>
          </div>
        </section>
      </template>
    </main>

    <!-- 图表全屏弹出展示层 -->
    <Teleport to="body">
      <div
        v-if="fullscreenChartType"
        ref="fullscreenModalEl"
        class="chart-fullscreen-overlay"
        role="dialog"
        aria-modal="true"
        :aria-label="fullscreenChartTitle"
        @click.self="closeFullscreenChart"
      >
        <div class="chart-fullscreen-panel">
          <header class="fullscreen-panel-header">
            <div class="fullscreen-title-block">
              <div class="fullscreen-badge-row">
                <span class="fullscreen-badge">
                  {{ fullscreenChartType === 'quadrant' ? '四象限诊断轨迹' : '双维联动走势' }}
                </span>
                <span v-if="summaryLabel" class="fullscreen-scope-tag">{{ summaryLabel }}</span>
              </div>
              <h2 class="fullscreen-title">{{ fullscreenChartTitle }}</h2>
              <p class="fullscreen-desc">{{ fullscreenChartDesc }}</p>
            </div>

            <div class="fullscreen-toolbar">
              <button
                v-if="highlightedRowKey"
                type="button"
                class="lock-focus-chip"
                title="点击解除锁定"
                @click="toggleFocusedRow(highlightedRowKey)"
              >
                <span>📌 已锁定：{{ focusedPointLabel }}</span>
                <span class="lock-close">✕</span>
              </button>
              <button
                v-if="focusedGroupMeta"
                type="button"
                class="lock-focus-chip group-lock-chip"
                :style="{ color: focusedGroupMeta.color, borderColor: hexToRgba(focusedGroupMeta.color, 0.55), backgroundColor: hexToRgba(focusedGroupMeta.color, 0.08) }"
                title="点击解除分组锁定"
                @click="toggleFocusGroup(focusedGroupMeta.id)"
              >
                <span>◆ 分组：{{ focusedGroupMeta.name }}</span>
                <span class="lock-close">✕</span>
              </button>

              <template v-if="fullscreenChartType === 'quadrant'">
                <label class="toggle-chip">
                  <input v-model="chartOptions.showEmpiricalBand" type="checkbox" @change="renderActiveCharts" />
                  <span>5%–95% 经验带</span>
                </label>
                <div class="table-view-switch" role="group" aria-label="点位着色模式">
                  <button
                    v-for="cm in quadrantColorModeOptions"
                    :key="`fs-cm-${cm.value}`"
                    type="button"
                    :class="['sub-tab', { active: chartOptions.colorMode === cm.value }]"
                    :title="cm.hint"
                    @click="setQuadrantColorMode(cm.value)"
                  >
                    {{ cm.label }}
                  </button>
                </div>
                <label v-if="hasAggregatePoint" class="toggle-chip">
                  <input v-model="chartOptions.showAggregateStar" type="checkbox" @change="renderActiveCharts" />
                  <span>★ 区间汇总点</span>
                </label>
                <label class="toggle-chip">
                  <input v-model="chartOptions.showArrowLines" type="checkbox" @change="renderActiveCharts" />
                  <span>演进箭头线</span>
                </label>
                <label v-if="aggregatedGroups.length > 0" class="toggle-chip">
                  <input v-model="chartOptions.onlyShowGroups" type="checkbox" @change="renderActiveCharts" />
                  <span>仅看分组点</span>
                </label>
              </template>

              <template v-else-if="fullscreenChartType === 'trend'">
                <div class="table-view-switch" role="group" aria-label="走势口径切换">
                  <button
                    type="button"
                    :class="['sub-tab', { active: trendMetricMode === 'heat' }]"
                    @click="setTrendMetricMode('heat')"
                  >
                    耗热量(GJ)
                  </button>
                  <button
                    type="button"
                    :class="['sub-tab', { active: trendMetricMode === 'unit' }]"
                    @click="setTrendMetricMode('unit')"
                  >
                    单耗(GJ/万㎡)
                  </button>
                </div>
                <button
                  type="button"
                  :class="['trend-drag-btn', { active: trendDragSelectMode }]"
                  title="桌面端可直接横向拖拽框选多个区间；移动端开启后可单指横向拖选分组"
                  @click="trendDragSelectMode = !trendDragSelectMode"
                >
                  <span aria-hidden="true">◫</span>
                  <span>{{ trendDragSelectMode ? '拖选分组中' : '拖选分组' }}</span>
                </button>
              </template>

              <button
                v-if="supportsNativeFullscreen"
                type="button"
                class="fullscreen-action-btn"
                :title="isNativeFullscreen ? '退出浏览器全屏' : '切换浏览器全屏'"
                @click="toggleNativeFullscreen"
              >
                <span aria-hidden="true">{{ isNativeFullscreen ? '🗗' : '🖥' }}</span>
                <span>{{ isNativeFullscreen ? '窗口化' : '浏览器全屏' }}</span>
              </button>

              <button
                type="button"
                class="fullscreen-close-btn"
                title="退出全屏展示 (Esc)"
                @click="closeFullscreenChart"
              >
                <span aria-hidden="true">✕</span>
                <span>退出全屏</span>
              </button>
            </div>
          </header>

          <div
            v-if="aggregatedGroups.length > 0"
            class="fullscreen-group-strip"
          >
            <div class="group-pills-list">
              <div
                v-for="g in aggregatedGroups"
                :key="`fs-g-${g.id}`"
                :class="[
                  'group-pill',
                  {
                    'is-focused': focusedGroupId === g.id,
                    'is-hovered': hoveredGroupId === g.id && focusedGroupId !== g.id,
                  },
                ]"
                :style="{ '--group-color': g.color }"
                @click="toggleFocusGroup(g.id)"
                @mouseenter="previewGroupInCharts(g.id)"
                @mouseleave="clearGroupPreview"
              >
                <span class="group-color-dot" :style="{ backgroundColor: g.color }"></span>
                <strong class="group-pill-name">{{ g.name }}</strong>
                <span class="group-pill-dates font-mono">{{ formatGroupDateLabel(g) }} · {{ g.validDays }}天</span>
                <span class="group-pill-metrics font-mono">
                  <em :class="deviationTextClass(g.heatDeviationPct)">{{ formatSignedPercent(g.heatDeviationPct) }}</em>
                  <span class="metric-sep">/</span>
                  <em :class="complaintTextClass(g.complaintIndex)">指数 {{ formatNum(g.complaintIndex, 1) }}</em>
                </span>
                <button
                  type="button"
                  class="group-pill-icon-btn remove"
                  title="移除该分组"
                  @click.stop="removeCustomGroup(g.id)"
                >
                  ✕
                </button>
              </div>
              <button
                type="button"
                class="group-clear-btn"
                @click="clearAllCustomGroups"
              >
                清空分组
              </button>
            </div>
          </div>

          <div
            v-if="fullscreenChartType === 'quadrant' && chartOptions.colorMode === 'time' && trajectoryTimeMeta"
            class="time-order-strip fullscreen-time-strip"
          >
            <span class="time-order-badge start">起点 {{ trajectoryTimeMeta.firstLabel }}</span>
            <span class="time-order-bar" aria-hidden="true"></span>
            <span class="time-order-badge end">最新 {{ trajectoryTimeMeta.lastLabel }}</span>
            <span class="time-order-hint">
              {{ chartOptions.showArrowLines ? '点位由小到大、颜色由晴空蓝渐变至珊瑚红，箭头指示推进方向；点击点位可锁定联动' : '点位由小到大、颜色由晴空蓝渐变至珊瑚红；点击点位可锁定联动' }}
            </span>
          </div>
          <div
            v-else-if="fullscreenChartType === 'quadrant' && chartOptions.colorMode === 'temp' && trajectoryTempMeta"
            class="time-order-strip fullscreen-time-strip"
          >
            <span class="time-order-badge temp-cold">最低 {{ formatNum(trajectoryTempMeta.minTemp, 1) }}℃</span>
            <span class="time-order-bar temp-bar" aria-hidden="true"></span>
            <span class="time-order-badge temp-hot">最高 {{ formatNum(trajectoryTempMeta.maxTemp, 1) }}℃</span>
            <span class="time-order-hint">
              {{
                trajectoryTempMeta.hasRange
                  ? (chartOptions.showArrowLines
                      ? '点位按所选期间气温相对高低着色（紫色最低温 → 过渡色 → 红色最高温），箭头按起止均值过渡着色；点击点位可锁定联动'
                      : '点位按所选期间气温相对高低着色（紫色最低温 → 过渡色 → 红色最高温）；点击点位可锁定联动')
                  : (chartOptions.showArrowLines
                      ? '所选期间有效气温相同，点位与箭头均以中性过渡色着色；点击点位可锁定联动'
                      : '所选期间有效气温相同，点位以中性过渡色着色；点击点位可锁定联动')
              }}
            </span>
          </div>

          <div class="fullscreen-canvas-wrap">
            <div
              ref="fullscreenChartEl"
              :class="['fullscreen-chart-canvas', { 'is-drag-select': fullscreenChartType === 'trend' && trendDragSelectMode }]"
            ></div>
          </div>
        </div>
      </div>
    </Teleport>
  </div>
</template>

<script setup>
import { computed, markRaw, nextTick, onBeforeUnmount, onMounted, reactive, ref, shallowRef, watch } from 'vue'
import * as echarts from 'echarts'
import AppHeader from '../components/AppHeader.vue'
import Breadcrumbs from '../components/Breadcrumbs.vue'
import { ensureProjectsLoaded, getProjectNameById } from '../composables/useProjects'
import { getJointEvaluation } from '../services/api'
import { useAuthStore } from '../store/auth'
import { exportJointEvaluationExcelFile } from '../utils/jointEvaluationExcelExport'
import {
  GROUP_COLOR_PALETTE,
  aggregateGroupMetrics,
  hexToRgba,
  resolveGroupDailyRows,
  resolveTrendGroupIndexBounds,
} from '../utils/jointEvaluationGrouping'
import {
  buildQuadrantChartOption,
  buildTrajectoryPoints,
  buildTrendChartOption,
  computeTrajectoryTempMeta,
  computeTrajectoryTimeMeta,
} from '../utils/jointEvaluationCharts'

const PROJECT_KEY = 'daily_report_25_26'
const auth = useAuthStore()
const canExtractXlsx = computed(() => auth.canExtractXlsxFor(PROJECT_KEY))

const loading = ref(false)
const errorMessage = ref('')
const payload = ref(null)
const showModelSpec = ref(false)
const tableViewMode = ref('daily')
const trendMetricMode = ref('heat')
const selectedQuadrantFilter = ref('ALL')
const highlightedRowKey = ref('')
const hoveredRowKey = ref('')

// 走势图拖选分组状态
const customGroups = ref([])
const focusedGroupId = ref('')
const hoveredGroupId = ref('')
const editingGroupId = ref('')
const editingGroupName = ref('')
const trendDragSelectMode = ref(false)
const dragPreviewRange = shallowRef(null)
let groupSequenceCounter = 1
let suppressNextTrendClick = false
const trendLayoutByChart = new WeakMap()
const dragCleanupByChart = new WeakMap()

const quadrantChartEl = ref(null)
const trendChartEl = ref(null)
const fullscreenModalEl = ref(null)
const fullscreenChartEl = ref(null)
const fullscreenChartType = ref(null)
const isNativeFullscreen = ref(false)
let quadrantChart = null
let trendChart = null
let fullscreenChart = null
let chartResizeObserver = null
let resizeRafId = 0
let quadrantIndexByRowKey = new Map()
let trendIndexByRowKey = new Map()
let trendRowKeys = []
let activeSyncSource = null
let previousBodyOverflow = ''
const supportsNativeFullscreen = typeof document !== 'undefined' && Boolean(document.fullscreenEnabled)
const isMobileViewport = () => typeof window !== 'undefined' && window.innerWidth <= 640
let lastMobileChartMode = isMobileViewport()

const fullscreenChartTitle = computed(() => {
  if (fullscreenChartType.value === 'quadrant') return '四象限联合评价演进轨迹'
  if (fullscreenChartType.value === 'trend') {
    return trendMetricMode.value === 'heat'
      ? '耗热量对照与投诉强度联动走势'
      : '单耗对照与投诉强度联动走势'
  }
  return ''
})

const fullscreenChartDesc = computed(() => {
  if (fullscreenChartType.value === 'quadrant') {
    return '横轴：气象修正供热偏差率（0% 为中性线）；纵轴：用户投诉强度指数（100 为中性线）。按时间序号串联演进路径，点击点位可锁定联动。'
  }
  if (fullscreenChartType.value === 'trend') {
    return trendMetricMode.value === 'heat'
      ? '上图：实际耗热量 vs 参考耗热量基准；下图：实际投诉量（按象限着色）vs 参考投诉基准。点击柱/点位可锁定联动。'
      : '上图：实际单耗 vs 参考单耗基准；下图：实际投诉量（按象限着色）vs 参考投诉基准。点击柱/点位可锁定联动。'
  }
  return ''
})

const queryState = reactive({
  mode: 'single',
  bizDate: '',
  startDate: '',
  endDate: '',
  singleTraceDays: 7,
  periodDays: 7,
  periodCount: 4,
})

const chartOptions = reactive({
  showEmpiricalBand: true,
  colorMode: 'time',
  showAggregateStar: true,
  showArrowLines: true,
  onlyShowGroups: false,
})

const quadrantColorModeOptions = [
  { value: 'time', label: '时间渐变', hint: '按时间先后由蓝到红渐变着色' },
  { value: 'temp', label: '气温高低', hint: '按所选期间气温高低由紫(最低)到红(最高)渐变着色' },
  { value: 'quadrant', label: '象限归属', hint: '按所在象限固定色着色' },
]

const modeOptions = [
  { value: 'single', label: '单日诊断', icon: '🎯' },
  { value: 'rolling', label: '周期滚动对比', icon: '🔁' },
  { value: 'range', label: '自定义时段', icon: '📆' },
]

const periodSpanOptions = [
  { days: 1, label: '1日/期' },
  { days: 7, label: '7日/周' },
  { days: 14, label: '14日/双周' },
  { days: 30, label: '30日/月' },
]

const quickPresets = [
  { key: 'biz_day', label: '业务日当日' },
  { key: 'last_7d', label: '近 7 日轨迹' },
  { key: 'last_4w', label: '近 4 周演进' },
  { key: 'month_to_date', label: '本月至今' },
  { key: 'season_to_date', label: '本季累计 (11.5起)' },
]

const projectName = computed(() => getProjectNameById(PROJECT_KEY) ?? PROJECT_KEY)
const breadcrumbItems = computed(() => [
  { label: '项目选择', to: '/projects' },
  { label: projectName.value, to: `/projects/${PROJECT_KEY}/pages` },
  { label: '主城区供热联合评价模型', to: null },
])

const seasonPeriodLabel = computed(() => {
  const code = String(payload.value?.season_period || '26-27')
  const parts = code.split('-')
  if (parts.length === 2) {
    return `20${parts[0]}–20${parts[1]}`
  }
  return code
})

const seasonWindowLabel = computed(() => {
  const code = String(payload.value?.season_period || '26-27')
  const parts = code.split('-')
  if (parts.length === 2) {
    return `20${parts[0]}年11月5日 — 20${parts[1]}年3月31日`
  }
  return '2026年11月5日 — 2027年3月31日'
})

const areaMissing = computed(() => Boolean(payload.value?.area_source?.area_missing))
const areaText = computed(() => {
  const m2 = payload.value?.area_source?.area_m2
  const wM2 = payload.value?.area_source?.area_10k_m2
  if (m2 == null || m2 <= 0) return '未维护'
  return `${Number(m2).toLocaleString('zh-CN', { minimumFractionDigits: 2, maximumFractionDigits: 2 })} ㎡ (${Number(wM2).toFixed(2)} 万㎡)`
})

const excludedCount = computed(() => Number(payload.value?.excluded_count || 0))
const excludedDatesPreview = computed(() => {
  const list = Array.isArray(payload.value?.excluded_dates) ? payload.value.excluded_dates : []
  if (list.length <= 6) return list.join('、')
  return `${list.slice(0, 4).join('、')} 等共 ${list.length} 天`
})

const dailyRows = computed(() => (Array.isArray(payload.value?.daily_rows) ? payload.value.daily_rows : []))
const periods = computed(() => (Array.isArray(payload.value?.periods) ? payload.value.periods : []))
const summary = computed(() => payload.value?.summary || null)
const trajectorySummary = computed(() => payload.value?.trajectory_summary || null)
const forecastData = computed(() => payload.value?.forecast || null)
const forecastDays = computed(() => (Array.isArray(forecastData.value?.days) ? forecastData.value.days : []))
const hasValidEvaluation = computed(() => {
  if (!payload.value) return false
  if (queryState.mode === 'single') {
    return Boolean(payload.value.anchor_in_valid_window)
  }
  return Number(payload.value.valid_day_count || 0) > 0
})

const incompleteDaysCount = computed(() => dailyRows.value.filter(row => !row.is_complete).length)

const quadrantLegendList = computed(() => {
  const list = payload.value?.model_spec?.quadrants
  if (Array.isArray(list) && list.length) return list
  return [
    { code: 'I', name: 'Ⅰ 高耗热·高投诉', short_name: 'Ⅰ 高耗高诉', diagnosis: '投入与效果背离', color: '#ef4444' },
    { code: 'II', name: 'Ⅱ 低耗热·高投诉', short_name: 'Ⅱ 低耗高诉', diagnosis: '供热不足或滞后', color: '#f59e0b' },
    { code: 'III', name: 'Ⅲ 低耗热·低投诉', short_name: 'Ⅲ 低耗低诉', diagnosis: '潜在能效改善区', color: '#10b981' },
    { code: 'IV', name: 'Ⅳ 高耗热·低投诉', short_name: 'Ⅳ 高耗低诉', diagnosis: '服务良好但偏粗放', color: '#3b82f6' },
  ]
})

const summaryLabel = computed(() => {
  if (!summary.value) return ''
  return queryState.mode === 'single' ? `单日 ${summary.value.label}` : `${summary.value.valid_days} 个有效日累计`
})

const activeQuadrantColor = computed(() => summary.value?.quadrant?.color || '#64748b')
const quadrantCardStyle = computed(() => {
  const color = activeQuadrantColor.value
  return {
    borderTopColor: color,
    background: `linear-gradient(135deg, ${color}14 0%, #ffffff 65%)`,
  }
})

const deviationToneClass = computed(() => {
  const dev = summary.value?.heat_deviation_pct
  if (dev == null) return 'tone-slate'
  return dev > 0 ? 'tone-warm' : 'tone-cool'
})

const complaintToneClass = computed(() => {
  const idx = summary.value?.complaint_index
  if (idx == null) return 'tone-slate'
  return idx > 100 ? 'tone-danger' : 'tone-emerald'
})

const hasAggregatePoint = computed(() => {
  if (queryState.mode === 'single') {
    return dailyRows.value.length > 1 && Boolean(trajectorySummary.value)
  }
  return (queryState.mode === 'rolling' ? periods.value.length : dailyRows.value.length) > 1
})

const aggregatedGroups = computed(() =>
  customGroups.value.map(g => aggregateGroupMetrics(g, dailyRows.value, quadrantLegendList.value)),
)

const validAggregatedGroups = computed(() =>
  aggregatedGroups.value.filter(g => g.hasValidCoord),
)

const orderedValidGroups = computed(() =>
  [...validAggregatedGroups.value].sort((a, b) => {
    if (a.startDate !== b.startDate) return a.startDate < b.startDate ? -1 : 1
    if (a.endDate !== b.endDate) return a.endDate < b.endDate ? -1 : 1
    return (a.seq || 0) - (b.seq || 0)
  }),
)

const trajectoryTimeMeta = computed(() =>
  computeTrajectoryTimeMeta({
    pts: getTrajectoryPoints(),
    orderedGroups: orderedValidGroups.value,
    onlyShowGroups: chartOptions.onlyShowGroups,
    usePeriods: queryState.mode === 'rolling' && queryState.periodDays > 1,
  }),
)

const trajectoryTempMeta = computed(() =>
  computeTrajectoryTempMeta({
    pts: getTrajectoryPoints(),
    validGroups: validAggregatedGroups.value,
    onlyShowGroups: chartOptions.onlyShowGroups,
  }),
)

const focusedGroupMeta = computed(() =>
  aggregatedGroups.value.find(g => g.id === focusedGroupId.value) || null,
)

const dragPreviewMeta = computed(() => {
  const dr = dragPreviewRange.value
  if (!dr || dr.startIdx == null || dr.endIdx == null) return null
  const usePeriods = queryState.mode === 'rolling' && queryState.periodDays > 1
  const items = usePeriods ? periods.value : dailyRows.value
  const startItem = items[dr.startIdx]
  const endItem = items[dr.endIdx]
  if (!startItem || !endItem) return null
  return {
    startLabel: usePeriods ? startItem.label : startItem.date.slice(5),
    endLabel: usePeriods ? endItem.label : endItem.date.slice(5),
    count: dr.endIdx - dr.startIdx + 1,
  }
})

const activeTableSourceRows = computed(() => {
  if (queryState.mode === 'rolling' && queryState.periodDays > 1 && tableViewMode.value === 'periods') {
    return periods.value.map((p, idx) => ({
      _rowKey: `period-${idx}-${p.start_date}`,
      _label: p.label,
      _daysLabel: `${p.valid_days}天`,
      _avgTemp: p.avg_temp,
      _hddToday: p.avg_hdd20_today,
      _hddPrev3: p.avg_hdd20_prev3,
      _actualUnitHeat: p.actual_unit_heat_avg,
      _refUnitHeat: p.ref_unit_heat_avg,
      _actualHeat: p.actual_heat_gj,
      _refHeat: p.ref_heat_gj,
      _deviation: p.heat_deviation_pct,
      _actualComplaints: p.actual_complaints,
      _refComplaints: p.ref_complaints,
      _complaintIndex: p.complaint_index,
      _quadrant: p.quadrant,
      _isIncomplete: (p.incomplete_dates || []).length > 0,
      _missingHint: (p.incomplete_dates || []).length > 0 ? `含 ${(p.incomplete_dates || []).length} 个缺数日` : '',
    }))
  }
  return dailyRows.value.map((r) => ({
    _rowKey: r.date,
    _label: r.date,
    _daysLabel: '',
    _avgTemp: r.avg_temp,
    _hddToday: r.hdd20_today,
    _hddPrev3: r.hdd20_prev3,
    _actualUnitHeat: r.actual_unit_heat,
    _refUnitHeat: r.ref_unit_heat,
    _actualHeat: r.actual_heat_gj,
    _refHeat: r.ref_heat_gj,
    _deviation: r.heat_deviation_pct,
    _actualComplaints: r.actual_complaints,
    _refComplaints: r.ref_complaints,
    _complaintIndex: r.complaint_index,
    _quadrant: r.quadrant,
    _isIncomplete: !r.is_complete,
    _missingHint: (r.missing_reasons || []).join('；'),
  }))
})

const filteredTableRows = computed(() => {
  if (selectedQuadrantFilter.value === 'ALL') return activeTableSourceRows.value
  return activeTableSourceRows.value.filter(r => r._quadrant?.code === selectedQuadrantFilter.value)
})

const summaryForTableFoot = computed(() => {
  if (queryState.mode === 'single') {
    return dailyRows.value.length > 1 ? trajectorySummary.value : summary.value
  }
  return summary.value
})

const focusedPointLabel = computed(() => {
  if (!highlightedRowKey.value) return ''
  const matched = activeTableSourceRows.value.find(r => r._rowKey === highlightedRowKey.value)
  return matched?._label || highlightedRowKey.value
})

function countRowsByQuadrant(code) {
  return activeTableSourceRows.value.filter(r => r._quadrant?.code === code).length
}

function formatNum(val, digits = 2) {
  if (val === null || val === undefined || !Number.isFinite(Number(val))) return '—'
  return Number(val).toLocaleString('zh-CN', {
    minimumFractionDigits: digits,
    maximumFractionDigits: digits,
  })
}

function formatSignedNum(val, digits = 2) {
  if (val === null || val === undefined || !Number.isFinite(Number(val))) return '—'
  const num = Number(val)
  const prefix = num > 0 ? '+' : ''
  return `${prefix}${num.toLocaleString('zh-CN', {
    minimumFractionDigits: digits,
    maximumFractionDigits: digits,
  })}`
}

function formatSignedPercent(val) {
  if (val === null || val === undefined || !Number.isFinite(Number(val))) return '—'
  const num = Number(val)
  const prefix = num > 0 ? '+' : ''
  return `${prefix}${num.toFixed(2)}%`
}

function deviationTextClass(val) {
  if (val == null) return ''
  return Number(val) > 0 ? 'num-warm' : 'num-cool'
}

function complaintTextClass(val) {
  if (val == null) return ''
  return Number(val) > 100 ? 'num-danger' : 'num-emerald'
}

function getDefaultBizDate() {
  return payload.value?.default_biz_date || queryState.bizDate || ''
}

function shiftIsoDate(iso, deltaDays) {
  if (!iso) return ''
  const [y, m, d] = iso.split('-').map(Number)
  const dt = new Date(Date.UTC(y, m - 1, d))
  dt.setUTCDate(dt.getUTCDate() + deltaDays)
  return dt.toISOString().slice(0, 10)
}

function getSeasonStartFor(iso) {
  if (!iso) return ''
  const [y, m] = iso.split('-').map(Number)
  const startYear = m >= 10 ? y : y - 1
  return `${startYear}-11-05`
}

function switchMode(newMode) {
  if (queryState.mode === newMode) return
  const baseDate = getDefaultBizDate()
  queryState.mode = newMode
  if (newMode === 'single') {
    queryState.bizDate = queryState.bizDate || baseDate
  } else if (newMode === 'rolling') {
    queryState.endDate = queryState.endDate || baseDate
    tableViewMode.value = queryState.periodDays > 1 ? 'periods' : 'daily'
  } else if (newMode === 'range') {
    queryState.endDate = queryState.endDate || baseDate
    if (!queryState.startDate) {
      queryState.startDate = shiftIsoDate(queryState.endDate, -17)
    }
    tableViewMode.value = 'daily'
  }
  fetchEvaluation()
}

function setSingleTraceDays(days) {
  queryState.singleTraceDays = days
  fetchEvaluation()
}

function setRollingSpan(days) {
  queryState.periodDays = days
  tableViewMode.value = days > 1 ? 'periods' : 'daily'
  fetchEvaluation()
}

function setRollingCount(count) {
  queryState.periodCount = count
  fetchEvaluation()
}

function clampAndFetchRollingCount() {
  const val = Number(queryState.periodCount)
  queryState.periodCount = Number.isFinite(val) ? Math.max(1, Math.min(60, Math.round(val))) : 4
  fetchEvaluation()
}

function applyQuickPreset(key) {
  const base = getDefaultBizDate()
  if (!base) return
  if (key === 'biz_day') {
    queryState.mode = 'single'
    queryState.bizDate = base
    queryState.singleTraceDays = 7
  } else if (key === 'last_7d') {
    queryState.mode = 'rolling'
    queryState.endDate = base
    queryState.periodDays = 1
    queryState.periodCount = 7
    tableViewMode.value = 'daily'
  } else if (key === 'last_4w') {
    queryState.mode = 'rolling'
    queryState.endDate = base
    queryState.periodDays = 7
    queryState.periodCount = 4
    tableViewMode.value = 'periods'
  } else if (key === 'month_to_date') {
    queryState.mode = 'range'
    queryState.startDate = `${base.slice(0, 7)}-01`
    queryState.endDate = base
    tableViewMode.value = 'daily'
  } else if (key === 'season_to_date') {
    queryState.mode = 'range'
    queryState.startDate = getSeasonStartFor(base)
    queryState.endDate = base
    tableViewMode.value = 'daily'
  }
  fetchEvaluation()
}

async function fetchEvaluation() {
  loading.value = true
  errorMessage.value = ''
  try {
    const params = { mode: queryState.mode }
    if (queryState.mode === 'single') {
      if (queryState.bizDate) params.biz_date = queryState.bizDate
      params.period_days = 1
      params.period_count = queryState.singleTraceDays
    } else if (queryState.mode === 'rolling') {
      if (queryState.endDate) params.end_date = queryState.endDate
      params.period_days = queryState.periodDays
      params.period_count = queryState.periodCount
    } else {
      if (queryState.startDate) params.start_date = queryState.startDate
      if (queryState.endDate) params.end_date = queryState.endDate
    }

    const res = await getJointEvaluation(PROJECT_KEY, params)
    payload.value = res
    if (!queryState.bizDate && res?.default_biz_date) {
      queryState.bizDate = res.default_biz_date
    }
    if (!queryState.endDate && res?.anchor_date) {
      queryState.endDate = res.anchor_date
    }
    if (!queryState.startDate && res?.default_biz_date) {
      queryState.startDate = shiftIsoDate(res.default_biz_date, -17)
    }
    selectedQuadrantFilter.value = 'ALL'
    highlightedRowKey.value = ''
    hoveredRowKey.value = ''
    activeSyncSource = null

    // 切换时段后仅保留在当前有效日集合中仍有交集的分组
    const nextDailyRows = Array.isArray(res?.daily_rows) ? res.daily_rows : []
    customGroups.value = customGroups.value.filter(
      g => resolveGroupDailyRows(nextDailyRows, g.startDate, g.endDate).length > 0,
    )
    if (!customGroups.value.some(g => g.id === focusedGroupId.value)) {
      focusedGroupId.value = ''
    }
    if (!customGroups.value.some(g => g.id === hoveredGroupId.value)) {
      hoveredGroupId.value = ''
    }
    if (customGroups.value.length === 0) {
      groupSequenceCounter = 1
      chartOptions.onlyShowGroups = false
    }

    await nextTick()
    renderAllCharts()
  } catch (err) {
    console.error(err)
    errorMessage.value = err instanceof Error ? err.message : '加载主城区供热联合评价模型失败'
  } finally {
    loading.value = false
  }
}

function getTrajectoryPoints() {
  return buildTrajectoryPoints({
    mode: queryState.mode,
    periodDays: queryState.periodDays,
    dailyRows: dailyRows.value,
    periods: periods.value,
  })
}

function syncHoverToTrend(rowKey) {
  if (!trendChart || !rowKey) return
  const tIdx = trendIndexByRowKey.get(rowKey)
  if (tIdx == null) return
  hoveredRowKey.value = rowKey
  trendChart.dispatchAction({ type: 'downplay' })
  trendChart.dispatchAction({ type: 'highlight', seriesIndex: 0, dataIndex: tIdx })
  trendChart.dispatchAction({ type: 'highlight', seriesIndex: 3, dataIndex: tIdx })
  trendChart.dispatchAction({ type: 'showTip', seriesIndex: 0, dataIndex: tIdx })
}

function syncHoverToQuadrant(rowKey) {
  if (!quadrantChart || !rowKey) return
  const qIdx = quadrantIndexByRowKey.get(rowKey)
  hoveredRowKey.value = rowKey
  quadrantChart.dispatchAction({ type: 'downplay', seriesName: '运行点位' })
  if (qIdx == null) {
    quadrantChart.dispatchAction({ type: 'hideTip' })
    return
  }
  quadrantChart.dispatchAction({ type: 'highlight', seriesName: '运行点位', dataIndex: qIdx })
  quadrantChart.dispatchAction({ type: 'showTip', seriesName: '运行点位', dataIndex: qIdx })
}

function previewRowInCharts(rowKey) {
  if (!rowKey) return
  activeSyncSource = 'table'
  syncHoverToQuadrant(rowKey)
  syncHoverToTrend(rowKey)
}

function clearChartSyncPreview() {
  activeSyncSource = null
  hoveredRowKey.value = ''
  quadrantChart?.dispatchAction({ type: 'downplay', seriesName: '运行点位' })
  quadrantChart?.dispatchAction({ type: 'hideTip' })
  trendChart?.dispatchAction({ type: 'downplay' })
  trendChart?.dispatchAction({ type: 'hideTip' })
}

function toggleFocusedRow(rowKey) {
  if (!rowKey) return
  highlightedRowKey.value = highlightedRowKey.value === rowKey ? '' : rowKey
  renderAllCharts()
}

function formatGroupDateLabel(group) {
  if (!group?.startDate || !group?.endDate) return '—'
  const s = group.startDate.slice(5)
  const e = group.endDate.slice(5)
  return s === e ? s : `${s}~${e}`
}

function createCustomGroupFromIndices(meta, startIdx, endIdx) {
  if (!meta?.items?.length) return
  const lo = Math.max(0, Math.min(startIdx, endIdx))
  const hi = Math.min(meta.histCount - 1, Math.max(startIdx, endIdx))
  const startItem = meta.items[lo]
  const endItem = meta.items[hi]
  if (!startItem || !endItem) return
  const startDate = meta.usePeriods ? startItem.start_date : startItem.date
  const endDate = meta.usePeriods ? endItem.end_date : endItem.date
  if (!startDate || !endDate) return

  const color = GROUP_COLOR_PALETTE[(groupSequenceCounter - 1) % GROUP_COLOR_PALETTE.length]
  const newGroup = {
    id: `group-${Date.now()}-${groupSequenceCounter}`,
    name: `组${groupSequenceCounter}`,
    startDate,
    endDate,
    color,
    seq: groupSequenceCounter,
  }
  groupSequenceCounter += 1
  customGroups.value = [...customGroups.value, newGroup]
  focusedGroupId.value = newGroup.id
  renderAllCharts()
}

function removeCustomGroup(groupId) {
  customGroups.value = customGroups.value.filter(g => g.id !== groupId)
  if (focusedGroupId.value === groupId) focusedGroupId.value = ''
  if (hoveredGroupId.value === groupId) hoveredGroupId.value = ''
  if (editingGroupId.value === groupId) editingGroupId.value = ''
  if (customGroups.value.length === 0) {
    groupSequenceCounter = 1
    chartOptions.onlyShowGroups = false
  }
  renderAllCharts()
}

function clearAllCustomGroups() {
  customGroups.value = []
  focusedGroupId.value = ''
  hoveredGroupId.value = ''
  editingGroupId.value = ''
  groupSequenceCounter = 1
  chartOptions.onlyShowGroups = false
  renderAllCharts()
}

function toggleFocusGroup(groupId) {
  if (!groupId) return
  focusedGroupId.value = focusedGroupId.value === groupId ? '' : groupId
  renderAllCharts()
}

function startRenameGroup(group) {
  editingGroupId.value = group.id
  editingGroupName.value = group.name
}

function commitRenameGroup() {
  if (!editingGroupId.value) return
  const trimmed = editingGroupName.value.trim()
  if (trimmed) {
    customGroups.value = customGroups.value.map(g =>
      g.id === editingGroupId.value ? { ...g, name: trimmed } : g,
    )
    renderAllCharts()
  }
  editingGroupId.value = ''
  editingGroupName.value = ''
}

function cancelRenameGroup() {
  editingGroupId.value = ''
  editingGroupName.value = ''
}

function refreshAllTrendGraphicOverlays() {
  if (trendChart) updateTrendGraphicOverlays(trendChart)
  if (fullscreenChart && fullscreenChartType.value === 'trend') {
    updateTrendGraphicOverlays(fullscreenChart)
  }
}

function previewGroupInCharts(groupId) {
  if (!groupId) return
  hoveredGroupId.value = groupId
  refreshAllTrendGraphicOverlays()
  if (quadrantChart) {
    const gIdx = validAggregatedGroups.value.findIndex(g => g.id === groupId)
    if (gIdx >= 0) {
      quadrantChart.dispatchAction({ type: 'highlight', seriesName: '分组聚合', dataIndex: gIdx })
      quadrantChart.dispatchAction({ type: 'showTip', seriesName: '分组聚合', dataIndex: gIdx })
    }
  }
}

function clearGroupPreview() {
  if (!hoveredGroupId.value) return
  hoveredGroupId.value = ''
  refreshAllTrendGraphicOverlays()
  quadrantChart?.dispatchAction({ type: 'downplay', seriesName: '分组聚合' })
  quadrantChart?.dispatchAction({ type: 'hideTip' })
}

function updateTrendGraphicOverlays(chartInstance) {
  if (!chartInstance) return
  const meta = trendLayoutByChart.get(chartInstance)
  if (!meta || !meta.histCount) {
    chartInstance.setOption({ graphic: [] }, { replaceMerge: ['graphic'] })
    return
  }

  const chartW = chartInstance.getWidth() || 600
  const gridLeft = meta.trendGrid[0].left
  const gridRight = chartW - meta.trendGrid[0].right
  const px0 = chartInstance.convertToPixel({ xAxisIndex: 0 }, 0)
  const px1 = meta.xLabelsCount > 1 ? chartInstance.convertToPixel({ xAxisIndex: 0 }, 1) : px0
  const step = meta.xLabelsCount > 1 ? Math.abs(px1 - px0) : Math.max(24, gridRight - gridLeft)
  const halfStep = step * 0.46

  const elements = []
  const appendBand = (startIdx, endIdx, color, labelText, opts = {}) => {
    const { isPreview = false, isFocused = false, isHovered = false, bandIndex = 0 } = opts
    const xStart = chartInstance.convertToPixel({ xAxisIndex: 0 }, startIdx)
    const xEnd = chartInstance.convertToPixel({ xAxisIndex: 0 }, endIdx)
    if (!Number.isFinite(xStart) || !Number.isFinite(xEnd)) return
    const left = Math.max(gridLeft, Math.min(xStart, xEnd) - halfStep)
    const right = Math.min(gridRight, Math.max(xStart, xEnd) + halfStep)
    const width = Math.max(6, right - left)

    const fillAlpha = isPreview ? 0.16 : isFocused ? 0.18 : isHovered ? 0.15 : 0.09
    const lineWidth = isFocused ? 2 : isPreview || isHovered ? 1.5 : 1

    meta.trendGrid.forEach((grid) => {
      elements.push({
        type: 'rect',
        silent: true,
        z: isPreview ? 12 : 2,
        shape: { x: left, y: grid.top, width, height: grid.height, r: 3 },
        style: {
          fill: hexToRgba(color, fillAlpha),
          stroke: hexToRgba(color, isFocused || isPreview ? 0.92 : 0.55),
          lineWidth,
          lineDash: isPreview ? [5, 4] : undefined,
        },
      })
    })

    const tagY = meta.trendGrid[0].top + 4 + (bandIndex % 3) * 18
    const tagText = String(labelText || '')
    const tagWidth = Math.max(32, Math.min(116, tagText.length * 10 + 12))
    elements.push({
      type: 'rect',
      silent: true,
      z: isPreview ? 13 : 9,
      shape: { x: Math.min(left + 3, Math.max(gridLeft, gridRight - tagWidth - 2)), y: tagY, width: tagWidth, height: 16, r: 4 },
      style: {
        fill: color,
        opacity: isPreview ? 0.88 : 0.94,
      },
    })
    elements.push({
      type: 'text',
      silent: true,
      z: isPreview ? 14 : 10,
      style: {
        x: Math.min(left + 3, Math.max(gridLeft, gridRight - tagWidth - 2)) + 6,
        y: tagY + 8,
        text: tagText.length > 9 ? `${tagText.slice(0, 8)}…` : tagText,
        fill: '#ffffff',
        font: '700 10px sans-serif',
        textVerticalAlign: 'middle',
      },
    })
  }

  customGroups.value.forEach((g, index) => {
    const bounds = resolveTrendGroupIndexBounds(g, meta.items, meta.usePeriods)
    if (!bounds) return
    appendBand(bounds.startIdx, bounds.endIdx, g.color, g.name, {
      isFocused: focusedGroupId.value === g.id,
      isHovered: hoveredGroupId.value === g.id,
      bandIndex: index,
    })
  })

  const preview = dragPreviewRange.value
  if (preview && preview.chart === chartInstance && preview.startIdx != null && preview.endIdx != null) {
    const lo = Math.max(0, Math.min(preview.startIdx, preview.endIdx))
    const hi = Math.min(meta.histCount - 1, Math.max(preview.startIdx, preview.endIdx))
    const nextColor = GROUP_COLOR_PALETTE[(groupSequenceCounter - 1) % GROUP_COLOR_PALETTE.length]
    appendBand(lo, hi, nextColor, `新组 ${hi - lo + 1}`, {
      isPreview: true,
      bandIndex: customGroups.value.length,
    })
  }

  chartInstance.setOption({ graphic: elements }, { replaceMerge: ['graphic'] })
}

function bindQuadrantChartEvents(chart, { syncHover = true } = {}) {
  chart.on('click', (params) => {
    if (params?.data?.groupId) {
      toggleFocusGroup(params.data.groupId)
      return
    }
    if (params?.data?.rowKey) {
      toggleFocusedRow(params.data.rowKey)
    }
  })
  chart.on('mouseover', (params) => {
    if (params?.seriesName === '分组聚合' && params?.data?.groupId) {
      hoveredGroupId.value = params.data.groupId
      refreshAllTrendGraphicOverlays()
      return
    }
    if (syncHover && params?.seriesName === '运行点位' && params?.data?.rowKey) {
      activeSyncSource = 'quadrant'
      syncHoverToTrend(params.data.rowKey)
    }
  })
  chart.on('globalout', () => {
    if (hoveredGroupId.value) {
      hoveredGroupId.value = ''
      refreshAllTrendGraphicOverlays()
    }
    if (syncHover && activeSyncSource === 'quadrant') {
      clearChartSyncPreview()
    }
  })
}

function renderQuadrantChartInto(chartInstance, containerEl, { isFullscreen = false } = {}) {
  if (!chartInstance || !containerEl || !hasValidEvaluation.value) return
  const { option, indexByRowKey } = buildQuadrantChartOption({
    pts: getTrajectoryPoints(),
    summary: summary.value,
    trajectorySummary: trajectorySummary.value,
    dailyRows: dailyRows.value,
    periods: periods.value,
    mode: queryState.mode,
    periodDays: queryState.periodDays,
    groupPts: validAggregatedGroups.value,
    orderedGroupPts: orderedValidGroups.value,
    colorMode: chartOptions.colorMode,
    showEmpiricalBand: chartOptions.showEmpiricalBand,
    showAggregateStar: chartOptions.showAggregateStar,
    showArrowLines: chartOptions.showArrowLines,
    onlyShowGroups: chartOptions.onlyShowGroups,
    highlightedRowKey: highlightedRowKey.value,
    focusedGroupId: focusedGroupId.value,
    isFullscreen,
    isMobile: isMobileViewport(),
    chartWidth: chartInstance.getWidth() || containerEl.clientWidth || 620,
    chartHeight: chartInstance.getHeight() || containerEl.clientHeight || 460,
  })
  quadrantIndexByRowKey = indexByRowKey
  chartInstance.setOption(option, true)
}

function renderQuadrantChart() {
  if (!quadrantChartEl.value || !hasValidEvaluation.value) return
  if (!quadrantChart) {
    quadrantChart = echarts.init(quadrantChartEl.value)
    bindQuadrantChartEvents(quadrantChart, { syncHover: true })
  }
  renderQuadrantChartInto(quadrantChart, quadrantChartEl.value, { isFullscreen: false })
}

function bindTrendChartEvents(chart, { syncHover = true } = {}) {
  const zr = chart.getZr()
  let pointerDown = false
  let startPixel = null
  let anchorHistIdx = -1
  let isDragging = false
  let dragRafId = 0

  const getChartMeta = () => trendLayoutByChart.get(chart)
  const isInsideGrid = pt =>
    chart.containPixel({ gridIndex: 0 }, pt) || chart.containPixel({ gridIndex: 1 }, pt)
  const pixelToHistIdx = (pt) => {
    const meta = getChartMeta()
    if (!meta || !meta.histCount) return -1
    const coord = chart.convertFromPixel({ seriesIndex: 0 }, pt)
    const rawX = Array.isArray(coord) ? Number(coord[0]) : Number.NaN
    if (!Number.isFinite(rawX)) return -1
    return Math.max(0, Math.min(meta.histCount - 1, Math.round(rawX)))
  }

  const schedulePreviewOverlay = () => {
    if (dragRafId) return
    dragRafId = requestAnimationFrame(() => {
      dragRafId = 0
      updateTrendGraphicOverlays(chart)
    })
  }

  const resetDragListeners = () => {
    if (typeof window !== 'undefined') {
      window.removeEventListener('mouseup', finishDrag)
      window.removeEventListener('touchend', finishDrag)
      window.removeEventListener('touchcancel', cancelDrag)
    }
  }

  const cancelDrag = () => {
    if (dragRafId) {
      cancelAnimationFrame(dragRafId)
      dragRafId = 0
    }
    resetDragListeners()
    pointerDown = false
    isDragging = false
    anchorHistIdx = -1
    if (dragPreviewRange.value?.chart === chart) {
      dragPreviewRange.value = null
      updateTrendGraphicOverlays(chart)
    }
  }

  const finishDrag = () => {
    resetDragListeners()
    if (!pointerDown) return
    const meta = getChartMeta()
    const committedPreview = isDragging && dragPreviewRange.value?.chart === chart
      ? { ...dragPreviewRange.value }
      : null
    pointerDown = false
    isDragging = false
    anchorHistIdx = -1
    dragPreviewRange.value = null
    if (dragRafId) {
      cancelAnimationFrame(dragRafId)
      dragRafId = 0
    }
    if (committedPreview && meta) {
      suppressNextTrendClick = true
      setTimeout(() => {
        suppressNextTrendClick = false
      }, 0)
      createCustomGroupFromIndices(meta, committedPreview.startIdx, committedPreview.endIdx)
    } else {
      updateTrendGraphicOverlays(chart)
    }
  }

  dragCleanupByChart.set(chart, cancelDrag)

  if (syncHover) {
    chart.on('updateAxisPointer', (event) => {
      if (isDragging || dragPreviewRange.value) return
      if (activeSyncSource === 'quadrant' || activeSyncSource === 'table') return
      const axisInfo = Array.isArray(event?.axesInfo) ? event.axesInfo[0] : null
      const rawIdx = axisInfo?.value
      const idx = typeof rawIdx === 'number' ? rawIdx : Number(rawIdx)
      if (!Number.isInteger(idx) || idx < 0 || idx >= trendRowKeys.length) return
      activeSyncSource = 'trend'
      syncHoverToQuadrant(trendRowKeys[idx])
    })
    chart.on('globalout', () => {
      if (activeSyncSource === 'trend') {
        clearChartSyncPreview()
      }
    })
  }

  zr.on('mousedown', (event) => {
    const domEvt = event?.event
    if (domEvt && typeof domEvt.button === 'number' && domEvt.button !== 0) return
    const meta = getChartMeta()
    if (!meta || !meta.histCount) return
    const pt = [event.offsetX, event.offsetY]
    if (!isInsideGrid(pt)) return
    const coord = chart.convertFromPixel({ seriesIndex: 0 }, pt)
    const rawX = Array.isArray(coord) ? Number(coord[0]) : Number.NaN
    if (!Number.isFinite(rawX) || rawX > meta.histCount - 0.35) return
    const idx = Math.max(0, Math.min(meta.histCount - 1, Math.round(rawX)))
    pointerDown = true
    startPixel = pt
    anchorHistIdx = idx
    isDragging = false
    if (typeof window !== 'undefined') {
      window.addEventListener('mouseup', finishDrag)
      window.addEventListener('touchend', finishDrag)
      window.addEventListener('touchcancel', cancelDrag)
    }
  })

  zr.on('mousemove', (event) => {
    if (!pointerDown || anchorHistIdx < 0) return
    const pt = [event.offsetX, event.offsetY]
    const dx = Math.abs(pt[0] - startPixel[0])
    if (!isDragging && dx > 6) {
      isDragging = true
      chart.dispatchAction({ type: 'hideTip' })
      clearChartSyncPreview()
    }
    if (!isDragging) return
    if (trendDragSelectMode.value && event?.event?.cancelable) {
      event.event.preventDefault()
    }
    const currIdx = pixelToHistIdx(pt)
    if (currIdx < 0) return
    const startIdx = Math.min(anchorHistIdx, currIdx)
    const endIdx = Math.max(anchorHistIdx, currIdx)
    dragPreviewRange.value = { chart: markRaw(chart), startIdx, endIdx }
    schedulePreviewOverlay()
  })

  zr.on('mouseup', finishDrag)

  zr.on('click', (event) => {
    if (suppressNextTrendClick) {
      suppressNextTrendClick = false
      return
    }
    if (!trendRowKeys.length) return
    const pt = [event.offsetX, event.offsetY]
    if (!isInsideGrid(pt)) {
      return
    }
    const gridIdx = chart.containPixel({ gridIndex: 0 }, pt) ? 0 : 1
    const coord = chart.convertFromPixel({ seriesIndex: gridIdx === 0 ? 0 : 3 }, pt)
    const idx = Array.isArray(coord) ? Math.round(coord[0]) : -1
    if (idx >= 0 && idx < trendRowKeys.length) {
      toggleFocusedRow(trendRowKeys[idx])
    }
  })
}

function renderTrendChartInto(chartInstance, containerEl, { isFullscreen = false } = {}) {
  if (!chartInstance || !containerEl || !hasValidEvaluation.value) return
  const { option, rowKeys, indexByRowKey, layoutMeta } = buildTrendChartOption({
    mode: queryState.mode,
    periodDays: queryState.periodDays,
    dailyRows: dailyRows.value,
    periods: periods.value,
    forecastData: forecastData.value,
    trendMetricMode: trendMetricMode.value,
    highlightedRowKey: highlightedRowKey.value,
    isFullscreen,
    isMobile: isMobileViewport(),
    chartHeight: chartInstance.getHeight() || containerEl.clientHeight || 498,
  })
  trendRowKeys = rowKeys
  trendIndexByRowKey = indexByRowKey
  chartInstance.setOption(option, true)
  trendLayoutByChart.set(chartInstance, layoutMeta)
  updateTrendGraphicOverlays(chartInstance)
}

function renderTrendChart() {
  if (!trendChartEl.value || !hasValidEvaluation.value) return
  if (!trendChart) {
    trendChart = echarts.init(trendChartEl.value)
    bindTrendChartEvents(trendChart, { syncHover: true })
  }
  renderTrendChartInto(trendChart, trendChartEl.value, { isFullscreen: false })
}

function renderFullscreenChart() {
  if (!fullscreenChartType.value || !fullscreenChartEl.value || !hasValidEvaluation.value) return
  if (!fullscreenChart) {
    fullscreenChart = echarts.init(fullscreenChartEl.value)
    if (fullscreenChartType.value === 'quadrant') {
      bindQuadrantChartEvents(fullscreenChart, { syncHover: false })
    } else {
      bindTrendChartEvents(fullscreenChart, { syncHover: false })
    }
  }
  if (fullscreenChartType.value === 'quadrant') {
    renderQuadrantChartInto(fullscreenChart, fullscreenChartEl.value, { isFullscreen: true })
  } else {
    renderTrendChartInto(fullscreenChart, fullscreenChartEl.value, { isFullscreen: true })
  }
}

function renderActiveCharts() {
  renderQuadrantChart()
  if (fullscreenChartType.value === 'quadrant') {
    renderFullscreenChart()
  }
}

function setQuadrantColorMode(mode) {
  if (chartOptions.colorMode === mode) return
  chartOptions.colorMode = mode
  renderActiveCharts()
}

function setTrendMetricMode(mode) {
  if (trendMetricMode.value === mode) return
  trendMetricMode.value = mode
  renderTrendChart()
  if (fullscreenChartType.value === 'trend') {
    renderFullscreenChart()
  }
}

function renderAllCharts() {
  renderQuadrantChart()
  renderTrendChart()
  if (fullscreenChartType.value) {
    renderFullscreenChart()
  }
  ensureChartResizeObserver()
}

async function openFullscreenChart(type) {
  if (!hasValidEvaluation.value) return
  clearChartSyncPreview()
  if (fullscreenChart) {
    fullscreenChart.dispose()
    fullscreenChart = null
  }
  if (!fullscreenChartType.value && typeof document !== 'undefined') {
    previousBodyOverflow = document.body.style.overflow
    document.body.style.overflow = 'hidden'
  }
  fullscreenChartType.value = type
  await nextTick()
  renderFullscreenChart()
  ensureChartResizeObserver()
  requestAnimationFrame(() => {
    fullscreenChart?.resize()
    renderFullscreenChart()
  })
}

async function closeFullscreenChart() {
  if (!fullscreenChartType.value) return
  if (typeof document !== 'undefined' && document.fullscreenElement) {
    try {
      await document.exitFullscreen()
    } catch {
      // 忽略浏览器退出全屏异常
    }
  }
  isNativeFullscreen.value = false
  if (fullscreenChart) {
    dragCleanupByChart.get(fullscreenChart)?.()
    dragCleanupByChart.delete(fullscreenChart)
    fullscreenChart.dispose()
  }
  fullscreenChart = null
  fullscreenChartType.value = null
  if (typeof document !== 'undefined') {
    document.body.style.overflow = previousBodyOverflow
  }
  await nextTick()
  scheduleChartResize()
}

async function toggleNativeFullscreen() {
  if (!supportsNativeFullscreen || !fullscreenModalEl.value) return
  try {
    if (!document.fullscreenElement) {
      await fullscreenModalEl.value.requestFullscreen()
    } else {
      await document.exitFullscreen()
    }
  } catch {
    // 部分浏览器/移动端限制原生全屏时保留弹窗全视口展示
  }
}

function handleFullscreenChange() {
  if (typeof document === 'undefined') return
  isNativeFullscreen.value = Boolean(document.fullscreenElement)
  scheduleChartResize()
}

function handleGlobalKeydown(event) {
  if (event.key === 'Escape' && fullscreenChartType.value && !document.fullscreenElement) {
    closeFullscreenChart()
  }
}

function syncChartViewportLayout() {
  const nextMobile = isMobileViewport()
  const modeChanged = nextMobile !== lastMobileChartMode
  lastMobileChartMode = nextMobile
  quadrantChart?.resize()
  trendChart?.resize()
  fullscreenChart?.resize()
  if (hasValidEvaluation.value) {
    if (modeChanged) {
      renderAllCharts()
      quadrantChart?.resize()
      trendChart?.resize()
      fullscreenChart?.resize()
    } else {
      renderQuadrantChart()
      refreshAllTrendGraphicOverlays()
      if (fullscreenChartType.value) {
        renderFullscreenChart()
      }
    }
  }
}

function scheduleChartResize() {
  if (resizeRafId) cancelAnimationFrame(resizeRafId)
  resizeRafId = requestAnimationFrame(() => {
    resizeRafId = 0
    syncChartViewportLayout()
  })
}

function ensureChartResizeObserver() {
  if (typeof ResizeObserver === 'undefined') return
  if (!chartResizeObserver) {
    chartResizeObserver = new ResizeObserver(() => {
      scheduleChartResize()
    })
  }
  if (quadrantChartEl.value) chartResizeObserver.observe(quadrantChartEl.value)
  if (trendChartEl.value) chartResizeObserver.observe(trendChartEl.value)
  if (fullscreenChartEl.value) chartResizeObserver.observe(fullscreenChartEl.value)
}

function handleResize() {
  scheduleChartResize()
}

function exportExcel() {
  if (!canExtractXlsx.value) return
  if (!dailyRows.value.length) return
  exportJointEvaluationExcelFile(payload.value, {
    mode: queryState.mode,
    singleTraceDays: queryState.singleTraceDays,
    periodDays: queryState.periodDays,
    periodCount: queryState.periodCount,
  })
}

watch(hasValidEvaluation, async (ready) => {
  if (ready) {
    await nextTick()
    renderAllCharts()
  } else if (fullscreenChartType.value) {
    closeFullscreenChart()
  }
})

onMounted(async () => {
  window.addEventListener('resize', handleResize)
  window.addEventListener('keydown', handleGlobalKeydown)
  if (typeof document !== 'undefined') {
    document.addEventListener('fullscreenchange', handleFullscreenChange)
  }
  await ensureProjectsLoaded()
  await fetchEvaluation()
})

onBeforeUnmount(() => {
  window.removeEventListener('resize', handleResize)
  window.removeEventListener('keydown', handleGlobalKeydown)
  if (typeof document !== 'undefined') {
    document.removeEventListener('fullscreenchange', handleFullscreenChange)
    if (fullscreenChartType.value) {
      document.body.style.overflow = previousBodyOverflow
    }
  }
  if (resizeRafId) cancelAnimationFrame(resizeRafId)
  chartResizeObserver?.disconnect()
  chartResizeObserver = null
  if (trendChart) dragCleanupByChart.get(trendChart)?.()
  if (fullscreenChart) dragCleanupByChart.get(fullscreenChart)?.()
  quadrantChart?.dispose()
  trendChart?.dispose()
  fullscreenChart?.dispose()
  quadrantChart = null
  trendChart = null
  fullscreenChart = null
})
</script>

<style scoped>
.joint-eval-view {
  min-height: 100vh;
  background: linear-gradient(180deg, #f1f5f9 0%, #f8fafc 45%, #eef2f7 100%);
  color: #0f172a;
}

.joint-eval-main {
  max-width: 1460px;
  margin: 0 auto;
  padding: 20px 24px 48px;
  display: flex;
  flex-direction: column;
  gap: 18px;
}

.top-nav-bar {
  display: flex;
  justify-content: space-between;
  align-items: center;
  gap: 12px;
  flex-wrap: wrap;
}

.header-actions {
  display: flex;
  gap: 10px;
}

.btn {
  display: inline-flex;
  align-items: center;
  gap: 6px;
  padding: 8px 16px;
  border-radius: 10px;
  font-size: 13px;
  font-weight: 600;
  cursor: pointer;
  border: 1px solid transparent;
  transition: all 0.2s ease;
}

.btn:disabled {
  opacity: 0.55;
  cursor: not-allowed;
}

.ghost-btn {
  background: #ffffff;
  color: #1e293b;
  border-color: #cbd5e1;
}

.ghost-btn:hover:not(:disabled) {
  background: #f8fafc;
  border-color: #94a3b8;
}

.export-btn {
  background: linear-gradient(135deg, #2563eb 0%, #0ea5e9 100%);
  color: #ffffff;
  box-shadow: 0 4px 12px rgba(37, 99, 235, 0.22);
}

.export-btn:hover:not(:disabled) {
  transform: translateY(-1px);
  box-shadow: 0 6px 16px rgba(37, 99, 235, 0.3);
}

/* 顶部英雄横幅 */
.hero-banner {
  border-radius: 18px;
  padding: 22px 26px;
  background: linear-gradient(125deg, #0f172a 0%, #1e3a8a 52%, #0f766e 100%);
  color: #ffffff;
  display: flex;
  justify-content: space-between;
  align-items: center;
  gap: 24px;
  flex-wrap: wrap;
  box-shadow: 0 12px 30px rgba(15, 23, 42, 0.14);
}

.hero-left {
  flex: 1 1 560px;
  min-width: 0;
}

.hero-badges {
  display: flex;
  gap: 8px;
  flex-wrap: wrap;
  margin-bottom: 10px;
}

.badge-season,
.badge-window {
  font-size: 11px;
  font-weight: 600;
  padding: 3px 10px;
  border-radius: 999px;
}

.badge-season {
  background: rgba(56, 189, 248, 0.22);
  color: #bae6fd;
  border: 1px solid rgba(56, 189, 248, 0.4);
}

.badge-window {
  background: rgba(16, 185, 129, 0.2);
  color: #a7f3d0;
  border: 1px solid rgba(16, 185, 129, 0.4);
}

.hero-title {
  margin: 0 0 6px;
  font-size: 24px;
  font-weight: 800;
  letter-spacing: 0.3px;
}

.hero-subtitle {
  margin: 0;
  font-size: 13px;
  line-height: 1.6;
  color: rgba(241, 245, 249, 0.86);
  max-width: 760px;
}

.hero-meta-grid {
  display: grid;
  grid-template-columns: repeat(3, minmax(150px, auto));
  gap: 12px;
}

.meta-tile {
  background: rgba(255, 255, 255, 0.1);
  backdrop-filter: blur(8px);
  border: 1px solid rgba(255, 255, 255, 0.18);
  border-radius: 12px;
  padding: 10px 14px;
  display: flex;
  flex-direction: column;
  gap: 4px;
}

.meta-label {
  font-size: 11px;
  color: rgba(226, 232, 240, 0.82);
}

.meta-value {
  font-size: 14px;
  color: #ffffff;
}

.text-warn {
  color: #fca5a5;
}

/* 提示横幅 */
.alert-banner {
  border-radius: 12px;
  padding: 11px 16px;
  font-size: 13px;
  line-height: 1.5;
}

.alert-error {
  background: #fef2f2;
  border: 1px solid #fecaca;
  color: #b91c1c;
}

.alert-warn {
  background: #fffbeb;
  border: 1px solid #fde68a;
  color: #92400e;
}

.alert-info {
  background: #eff6ff;
  border: 1px solid #bfdbfe;
  color: #1e40af;
}

.excluded-preview {
  font-family: ui-monospace, SFMono-Regular, Menlo, monospace;
  font-size: 12px;
}

/* 通用卡片 */
.card {
  background: #ffffff;
  border-radius: 16px;
  border: 1px solid #e2e8f0;
  box-shadow: 0 4px 16px rgba(15, 23, 42, 0.04);
}

/* 控制台 */
.control-deck {
  padding: 16px 20px;
  display: flex;
  flex-direction: column;
  gap: 14px;
}

.control-row {
  display: flex;
  justify-content: space-between;
  align-items: center;
  gap: 14px;
  flex-wrap: wrap;
}

.mode-tabs {
  display: inline-flex;
  background: #f1f5f9;
  padding: 4px;
  border-radius: 12px;
  gap: 4px;
}

.mode-tab {
  display: inline-flex;
  align-items: center;
  gap: 6px;
  border: none;
  background: transparent;
  padding: 7px 14px;
  border-radius: 9px;
  font-size: 13px;
  font-weight: 600;
  color: #475569;
  cursor: pointer;
  transition: all 0.18s ease;
}

.mode-tab.active {
  background: #ffffff;
  color: #1d4ed8;
  box-shadow: 0 2px 8px rgba(15, 23, 42, 0.08);
}

.quick-presets {
  display: flex;
  align-items: center;
  gap: 8px;
  flex-wrap: wrap;
}

.preset-title {
  font-size: 12px;
  color: #64748b;
  font-weight: 600;
}

.preset-chip {
  border: 1px solid #cbd5e1;
  background: #f8fafc;
  color: #334155;
  padding: 5px 12px;
  border-radius: 999px;
  font-size: 12px;
  font-weight: 600;
  cursor: pointer;
  transition: all 0.15s ease;
}

.preset-chip:hover {
  background: #eff6ff;
  border-color: #60a5fa;
  color: #1d4ed8;
}

.params-row {
  display: flex;
  align-items: center;
  gap: 20px;
  flex-wrap: wrap;
  padding-top: 12px;
  border-top: 1px dashed #e2e8f0;
}

.param-field {
  display: flex;
  align-items: center;
  gap: 10px;
  flex-wrap: wrap;
}

.param-label {
  font-size: 12px;
  font-weight: 700;
  color: #475569;
}

.param-input,
.param-number-input {
  border: 1px solid #cbd5e1;
  border-radius: 8px;
  padding: 6px 10px;
  font-size: 13px;
  color: #0f172a;
  background: #ffffff;
}

.param-number-input {
  width: 66px;
  text-align: center;
}

.pill-group {
  display: inline-flex;
  align-items: center;
  gap: 6px;
  flex-wrap: wrap;
}

.count-pill {
  border: 1px solid #cbd5e1;
  background: #ffffff;
  color: #475569;
  padding: 5px 11px;
  border-radius: 8px;
  font-size: 12px;
  font-weight: 600;
  cursor: pointer;
  transition: all 0.15s ease;
}

.count-pill.active {
  background: #1d4ed8;
  border-color: #1d4ed8;
  color: #ffffff;
}

/* KPI 网格 */
.kpi-grid {
  display: grid;
  grid-template-columns: repeat(4, minmax(220px, 1fr));
  gap: 16px;
}

.kpi-card {
  background: #ffffff;
  border: 1px solid #e2e8f0;
  border-top: 4px solid #64748b;
  border-radius: 16px;
  padding: 16px 18px;
  display: flex;
  flex-direction: column;
  gap: 10px;
  box-shadow: 0 4px 16px rgba(15, 23, 42, 0.04);
}

.kpi-card.tone-warm { border-top-color: #f97316; background: linear-gradient(135deg, #fff7ed 0%, #ffffff 60%); }
.kpi-card.tone-cool { border-top-color: #0ea5e9; background: linear-gradient(135deg, #f0f9ff 0%, #ffffff 60%); }
.kpi-card.tone-danger { border-top-color: #ef4444; background: linear-gradient(135deg, #fef2f2 0%, #ffffff 60%); }
.kpi-card.tone-emerald { border-top-color: #10b981; background: linear-gradient(135deg, #ecfdf5 0%, #ffffff 60%); }
.kpi-card.tone-slate { border-top-color: #6366f1; background: linear-gradient(135deg, #eef2ff 0%, #ffffff 60%); }

.kpi-head {
  display: flex;
  justify-content: space-between;
  align-items: center;
  gap: 8px;
}

.kpi-title {
  font-size: 13px;
  font-weight: 700;
  color: #334155;
}

.kpi-tag {
  font-size: 11px;
  padding: 2px 8px;
  border-radius: 999px;
  background: rgba(15, 23, 42, 0.06);
  color: #475569;
  font-weight: 600;
}

.kpi-main {
  display: flex;
  align-items: baseline;
  justify-content: space-between;
  gap: 8px;
}

.kpi-value {
  font-size: 28px;
  font-weight: 800;
  color: #0f172a;
}

.kpi-unit {
  font-size: 12px;
  color: #64748b;
  font-weight: 600;
}

.kpi-details {
  display: grid;
  grid-template-columns: repeat(3, 1fr);
  gap: 8px;
  padding-top: 8px;
  border-top: 1px dashed #e2e8f0;
}

.kpi-detail-item {
  display: flex;
  flex-direction: column;
  gap: 2px;
  font-size: 11px;
  color: #64748b;
}

.kpi-detail-item strong {
  font-size: 12px;
  color: #1e293b;
}

.kpi-footnote {
  margin: 0;
  font-size: 11px;
  color: #64748b;
  line-height: 1.4;
}

.quadrant-hero {
  display: flex;
  align-items: center;
  gap: 10px;
  flex-wrap: wrap;
}

.quadrant-pill {
  color: #ffffff;
  font-size: 14px;
  font-weight: 800;
  padding: 6px 12px;
  border-radius: 10px;
  box-shadow: 0 4px 10px rgba(15, 23, 42, 0.14);
}

.quadrant-diagnosis {
  font-size: 14px;
  font-weight: 700;
  color: #0f172a;
}

.quadrant-action {
  margin: 0;
  font-size: 12px;
  line-height: 1.55;
  color: #334155;
}

/* 图表网格 */
.charts-layout {
  display: grid;
  grid-template-columns: repeat(2, minmax(0, 1fr));
  gap: 18px;
}

.chart-card {
  padding: 18px 20px;
  display: flex;
  flex-direction: column;
  gap: 12px;
  min-width: 0;
}

.chart-header {
  display: flex;
  justify-content: space-between;
  align-items: flex-start;
  gap: 12px;
  flex-wrap: wrap;
}

.chart-title {
  margin: 0;
  font-size: 16px;
  font-weight: 800;
  color: #0f172a;
}

.chart-title-clickable {
  display: inline-flex;
  align-items: center;
  gap: 6px;
  cursor: pointer;
  transition: color 0.16s ease;
}

.chart-title-clickable:hover {
  color: #1d4ed8;
}

.title-expand-hint {
  font-size: 13px;
  color: #64748b;
  opacity: 0.72;
  transition: transform 0.16s ease, color 0.16s ease, opacity 0.16s ease;
}

.chart-title-clickable:hover .title-expand-hint {
  color: #1d4ed8;
  opacity: 1;
  transform: scale(1.12);
}

.chart-desc {
  margin: 4px 0 0;
  font-size: 12px;
  color: #64748b;
}

.chart-toggles {
  display: flex;
  align-items: center;
  gap: 8px;
  flex-wrap: wrap;
}

.fullscreen-trigger-btn {
  display: inline-flex;
  align-items: center;
  gap: 5px;
  font-size: 12px;
  font-weight: 700;
  color: #1e293b;
  background: #f8fafc;
  border: 1px solid #cbd5e1;
  padding: 4px 11px;
  border-radius: 999px;
  cursor: pointer;
  transition: all 0.16s ease;
}

.fullscreen-trigger-btn:hover {
  background: #eff6ff;
  border-color: #60a5fa;
  color: #1d4ed8;
}

.toggle-chip {
  display: inline-flex;
  align-items: center;
  gap: 5px;
  font-size: 12px;
  color: #334155;
  background: #f8fafc;
  border: 1px solid #cbd5e1;
  padding: 4px 10px;
  border-radius: 999px;
  cursor: pointer;
}

.lock-focus-chip {
  display: inline-flex;
  align-items: center;
  gap: 6px;
  font-size: 12px;
  font-weight: 700;
  color: #6d28d9;
  background: #f5f3ff;
  border: 1px solid #c4b5fd;
  padding: 4px 10px;
  border-radius: 999px;
  cursor: pointer;
}

.lock-focus-chip:hover {
  background: #ede9fe;
}

.lock-close {
  font-size: 11px;
  opacity: 0.75;
}

.q-dot {
  width: 9px;
  height: 9px;
  border-radius: 50%;
  display: inline-block;
}

.time-order-strip {
  display: flex;
  align-items: center;
  gap: 8px;
  flex-wrap: wrap;
  padding: 6px 12px;
  background: #f8fafc;
  border: 1px solid #e2e8f0;
  border-radius: 10px;
  font-size: 11.5px;
  color: #475569;
}

.time-order-badge {
  font-weight: 700;
  padding: 2px 7px;
  border-radius: 999px;
  font-size: 11px;
}

.time-order-badge.start {
  background: #e0f2fe;
  color: #0369a1;
  border: 1px solid #7dd3fc;
}

.time-order-badge.end {
  background: #fef2f2;
  color: #dc2626;
  border: 1px solid #fca5a5;
}

.time-order-badge.temp-cold {
  background: #f3e8ff;
  color: #6b21a8;
  border: 1px solid #d8b4fe;
}

.time-order-badge.temp-hot {
  background: #fef2f2;
  color: #dc2626;
  border: 1px solid #fca5a5;
}

.time-order-bar {
  width: 88px;
  height: 7px;
  border-radius: 999px;
  background: linear-gradient(90deg, #0ea5e9 0%, #6366f1 35%, #d946ef 70%, #ef4444 100%);
  display: inline-block;
}

.time-order-bar.temp-bar {
  width: 108px;
  background: linear-gradient(90deg, #7e22ce 0%, #2563eb 25%, #14b8a6 50%, #f59e0b 75%, #dc2626 100%);
}

.time-order-hint {
  color: #64748b;
  font-size: 11px;
}

.chart-canvas {
  width: 100%;
}

.quadrant-canvas {
  height: 460px;
}

.trend-canvas {
  height: 498px;
}

/* 明细表 */
.table-card {
  padding: 18px 20px;
  display: flex;
  flex-direction: column;
  gap: 14px;
}

.table-header {
  display: flex;
  justify-content: space-between;
  align-items: center;
  gap: 12px;
  flex-wrap: wrap;
}

.table-title-group {
  display: flex;
  align-items: center;
  gap: 12px;
  flex-wrap: wrap;
}

.table-view-switch {
  display: inline-flex;
  background: #f1f5f9;
  padding: 3px;
  border-radius: 8px;
  gap: 4px;
}

.sub-tab {
  border: none;
  background: transparent;
  padding: 4px 10px;
  border-radius: 6px;
  font-size: 12px;
  font-weight: 600;
  color: #475569;
  cursor: pointer;
}

.sub-tab.active {
  background: #ffffff;
  color: #1d4ed8;
  box-shadow: 0 1px 4px rgba(15, 23, 42, 0.08);
}

.quadrant-filters {
  display: flex;
  gap: 6px;
  flex-wrap: wrap;
}

.q-filter-btn {
  display: inline-flex;
  align-items: center;
  gap: 5px;
  border: 1px solid #cbd5e1;
  background: #ffffff;
  color: #334155;
  padding: 5px 10px;
  border-radius: 999px;
  font-size: 12px;
  font-weight: 600;
  cursor: pointer;
}

.q-filter-btn.active {
  background: #0f172a;
  color: #ffffff;
  border-color: #0f172a;
}

.table-scroll {
  overflow-x: auto;
  -webkit-overflow-scrolling: touch;
}

.mobile-scroll-hint {
  display: none;
  margin: 0;
  font-size: 11.5px;
  color: #64748b;
}

.mini-table-scroll {
  overflow-x: auto;
  -webkit-overflow-scrolling: touch;
}

.eval-table {
  width: 100%;
  border-collapse: collapse;
  font-size: 12.5px;
  min-width: 1040px;
}

.eval-table th {
  background: #f8fafc;
  color: #475569;
  font-weight: 700;
  padding: 10px;
  text-align: left;
  border-bottom: 2px solid #e2e8f0;
  white-space: nowrap;
}

.eval-table th small {
  font-weight: 500;
  color: #94a3b8;
}

.eval-table td {
  padding: 9px 10px;
  border-bottom: 1px solid #f1f5f9;
  color: #1e293b;
}

.eval-table tbody tr {
  cursor: pointer;
  transition: background-color 0.15s ease;
}

.eval-table tbody tr:hover {
  background: #f8fafc;
}

.eval-table tbody tr.row-highlighted {
  background: #ede9fe;
  box-shadow: inset 3px 0 0 #7c3aed;
}

.eval-table tbody tr.row-hovered {
  background: #eff6ff;
}

.eval-table tbody tr.row-incomplete {
  background: #fffbeb66;
}

.eval-table .num {
  text-align: right;
}

.cell-date {
  display: flex;
  align-items: center;
  gap: 6px;
  white-space: nowrap;
}

.days-mini-tag {
  font-size: 10px;
  padding: 1px 6px;
  border-radius: 999px;
  background: #e2e8f0;
  color: #475569;
}

.missing-tip {
  font-size: 10px;
  padding: 1px 6px;
  border-radius: 999px;
  background: #fef3c7;
  color: #b45309;
}

.table-q-badge {
  display: inline-block;
  font-size: 11px;
  font-weight: 700;
  padding: 2px 8px;
  border-radius: 999px;
  border: 1px solid transparent;
  white-space: nowrap;
}

.summary-foot-row td {
  background: #f1f5f9;
  font-weight: 700;
  border-top: 2px solid #cbd5e1;
}

.num-warm { color: #ea580c; font-weight: 700; }
.num-cool { color: #0284c7; font-weight: 700; }
.num-danger { color: #dc2626; font-weight: 700; }
.num-emerald { color: #059669; font-weight: 700; }
.text-muted { color: #94a3b8; }

/* 模型参数透明卡 */
.spec-card {
  overflow: hidden;
}

.spec-toggle-btn {
  width: 100%;
  border: none;
  background: #f8fafc;
  padding: 14px 20px;
  display: flex;
  justify-content: space-between;
  align-items: center;
  font-size: 14px;
  font-weight: 700;
  color: #1e293b;
  cursor: pointer;
}

.spec-body {
  padding: 16px 20px 20px;
  display: flex;
  flex-direction: column;
  gap: 16px;
}

.spec-formula-box {
  background: #f8fafc;
  border: 1px solid #e2e8f0;
  border-radius: 12px;
  padding: 12px 16px;
}

.formula-title {
  font-size: 12px;
  font-weight: 700;
  color: #475569;
  margin-bottom: 6px;
}

.formula-code {
  display: block;
  font-size: 13px;
  font-weight: 700;
  color: #1d4ed8;
  margin-bottom: 6px;
}

.formula-meta {
  margin: 0;
  font-size: 12px;
  color: #64748b;
}

.spec-tables-grid {
  display: grid;
  grid-template-columns: repeat(2, minmax(0, 1fr));
  gap: 16px;
}

.spec-mini-box h4 {
  margin: 0 0 8px;
  font-size: 13px;
  color: #1e293b;
}

.mini-spec-table {
  width: 100%;
  border-collapse: collapse;
  font-size: 12px;
}

.mini-spec-table th,
.mini-spec-table td {
  padding: 7px 10px;
  border-bottom: 1px solid #e2e8f0;
  text-align: left;
}

.mini-spec-table .num {
  text-align: right;
}

.state-card {
  padding: 48px 24px;
  text-align: center;
  color: #475569;
}

.error-state {
  color: #b91c1c;
  background: #fef2f2;
  border-color: #fecaca;
}

.empty-icon {
  font-size: 36px;
  margin-bottom: 8px;
}

.font-mono {
  font-family: ui-monospace, SFMono-Regular, Menlo, Monaco, Consolas, monospace;
}

@media (max-width: 1180px) {
  .kpi-grid {
    grid-template-columns: repeat(2, minmax(0, 1fr));
  }
  .charts-layout {
    grid-template-columns: 1fr;
  }
  .spec-tables-grid {
    grid-template-columns: 1fr;
  }
}

@media (max-width: 720px) {
  .joint-eval-main {
    padding: 12px 12px 36px;
    gap: 14px;
  }
  .top-nav-bar {
    align-items: stretch;
  }
  .header-actions {
    width: 100%;
    display: grid;
    grid-template-columns: repeat(2, minmax(0, 1fr));
    gap: 8px;
  }
  .header-actions .btn {
    justify-content: center;
    padding: 8px 10px;
  }
  .hero-banner {
    padding: 16px;
    border-radius: 14px;
    gap: 14px;
  }
  .hero-title {
    font-size: 19px;
    line-height: 1.3;
  }
  .hero-subtitle {
    font-size: 12.5px;
  }
  .hero-meta-grid {
    grid-template-columns: repeat(2, minmax(0, 1fr));
    gap: 8px;
    width: 100%;
  }
  .meta-tile {
    padding: 8px 11px;
  }
  .meta-tile:nth-child(2) {
    grid-column: 1 / -1;
  }
  .meta-value {
    font-size: 13px;
  }
  .control-deck {
    padding: 14px;
    gap: 12px;
  }
  .mode-tabs {
    display: grid;
    grid-template-columns: repeat(3, minmax(0, 1fr));
    width: 100%;
  }
  .mode-tab {
    justify-content: center;
    padding: 8px 4px;
    font-size: 12px;
    gap: 4px;
    white-space: nowrap;
  }
  .quick-presets {
    width: 100%;
    gap: 6px;
  }
  .preset-title {
    width: 100%;
  }
  .preset-chip {
    padding: 5px 10px;
    font-size: 11.5px;
  }
  .params-row {
    gap: 12px;
  }
  .param-field {
    width: 100%;
    flex-direction: column;
    align-items: stretch;
    gap: 6px;
  }
  .param-input {
    min-width: 0;
    width: 100%;
    box-sizing: border-box;
  }
  .pill-group {
    width: 100%;
  }
  .count-pill {
    flex: 1 1 auto;
    text-align: center;
    padding: 6px 8px;
  }
  .kpi-grid {
    grid-template-columns: 1fr;
    gap: 12px;
  }
  .kpi-card {
    padding: 14px 15px;
  }
  .kpi-main {
    flex-wrap: wrap;
  }
  .kpi-value {
    font-size: 24px;
  }
  .kpi-details {
    gap: 6px;
  }
  .chart-card,
  .table-card {
    padding: 14px;
  }
  .chart-title {
    font-size: 15px;
  }
  .quadrant-canvas {
    height: 360px;
  }
  .trend-canvas {
    height: 456px;
  }
  .quadrant-filters {
    width: 100%;
    gap: 6px;
  }
  .q-filter-btn {
    padding: 5px 9px;
    font-size: 11.5px;
  }
  .mobile-scroll-hint {
    display: block;
  }
  .table-scroll {
    border: 1px solid #e2e8f0;
    border-radius: 10px;
  }
  .eval-table th:first-child,
  .eval-table td:first-child {
    position: sticky;
    left: 0;
    z-index: 2;
    box-shadow: 2px 0 6px rgba(15, 23, 42, 0.06);
  }
  .eval-table thead th:first-child {
    z-index: 3;
    background: #f8fafc;
  }
  .eval-table tbody td:first-child {
    background: #ffffff;
  }
  .eval-table tbody tr.row-incomplete td:first-child {
    background: #fefce8;
  }
  .eval-table tbody tr.row-hovered td:first-child {
    background: #eff6ff;
  }
  .eval-table tbody tr.row-highlighted td:first-child {
    background: #ede9fe;
  }
  .eval-table tfoot tr.summary-foot-row td:first-child {
    background: #f1f5f9;
  }
  .spec-toggle-btn {
    padding: 12px 14px;
    font-size: 13px;
    text-align: left;
    gap: 8px;
  }
  .spec-body {
    padding: 12px 14px 16px;
  }
  .formula-code {
    font-size: 12px;
    word-break: break-word;
  }
}

@media (max-width: 420px) {
  .mode-tab {
    font-size: 11.5px;
    padding: 7px 2px;
  }
}

/* 图表全屏弹出展示层 */
.chart-fullscreen-overlay {
  position: fixed;
  inset: 0;
  z-index: 2200;
  background: rgba(15, 23, 42, 0.56);
  backdrop-filter: blur(4px);
  display: flex;
  padding: 0;
  box-sizing: border-box;
}

.chart-fullscreen-panel {
  width: 100vw;
  height: 100vh;
  height: 100dvh;
  background: #ffffff;
  color: #0f172a;
  display: flex;
  flex-direction: column;
  padding: 16px 24px 18px;
  gap: 12px;
  box-sizing: border-box;
  overflow: hidden;
}

.fullscreen-panel-header {
  display: flex;
  justify-content: space-between;
  align-items: flex-start;
  gap: 16px;
  flex-wrap: wrap;
  padding-bottom: 12px;
  border-bottom: 1px solid #e2e8f0;
  flex-shrink: 0;
}

.fullscreen-title-block {
  flex: 1 1 360px;
  min-width: 0;
}

.fullscreen-badge-row {
  display: flex;
  align-items: center;
  gap: 8px;
  flex-wrap: wrap;
  margin-bottom: 4px;
}

.fullscreen-badge {
  font-size: 11px;
  font-weight: 700;
  color: #1d4ed8;
  background: #eff6ff;
  border: 1px solid #bfdbfe;
  padding: 2px 9px;
  border-radius: 999px;
}

.fullscreen-scope-tag {
  font-size: 11px;
  font-weight: 600;
  color: #475569;
  background: #f1f5f9;
  padding: 2px 9px;
  border-radius: 999px;
}

.fullscreen-title {
  margin: 0;
  font-size: 20px;
  font-weight: 800;
  color: #0f172a;
  line-height: 1.3;
}

.fullscreen-desc {
  margin: 4px 0 0;
  font-size: 12.5px;
  color: #64748b;
  line-height: 1.45;
}

.fullscreen-toolbar {
  display: flex;
  align-items: center;
  gap: 8px;
  flex-wrap: wrap;
}

.fullscreen-action-btn,
.fullscreen-close-btn {
  display: inline-flex;
  align-items: center;
  gap: 5px;
  padding: 6px 13px;
  border-radius: 999px;
  font-size: 12.5px;
  font-weight: 700;
  cursor: pointer;
  transition: all 0.16s ease;
}

.fullscreen-action-btn {
  background: #f8fafc;
  color: #1e293b;
  border: 1px solid #cbd5e1;
}

.fullscreen-action-btn:hover {
  background: #eff6ff;
  border-color: #60a5fa;
  color: #1d4ed8;
}

.fullscreen-close-btn {
  background: #0f172a;
  color: #ffffff;
  border: 1px solid #0f172a;
}

.fullscreen-close-btn:hover {
  background: #1e293b;
}

.fullscreen-time-strip {
  flex-shrink: 0;
}

.fullscreen-canvas-wrap {
  flex: 1 1 0;
  min-height: 0;
  width: 100%;
  background: #ffffff;
  border: 1px solid #e2e8f0;
  border-radius: 14px;
  padding: 10px 12px;
  box-sizing: border-box;
  display: flex;
}

.fullscreen-chart-canvas {
  width: 100%;
  height: 100%;
  min-height: 300px;
}

@media (max-width: 720px) {
  .chart-fullscreen-panel {
    padding: 12px 12px 14px;
    gap: 10px;
  }
  .fullscreen-panel-header {
    gap: 10px;
    padding-bottom: 10px;
  }
  .fullscreen-title {
    font-size: 16px;
  }
  .fullscreen-desc {
    font-size: 11.5px;
  }
  .fullscreen-toolbar {
    width: 100%;
    gap: 6px;
  }
  .fullscreen-canvas-wrap {
    padding: 6px;
    border-radius: 10px;
  }
}

/* 走势图拖选分组对比条与交互控件 */
.group-compare-bar {
  padding: 12px 18px;
  display: flex;
  flex-direction: column;
  gap: 10px;
  background: linear-gradient(135deg, #f8fafc 0%, #ffffff 70%);
}

.group-bar-head {
  display: flex;
  justify-content: space-between;
  align-items: center;
  gap: 12px;
  flex-wrap: wrap;
}

.group-bar-title {
  display: flex;
  align-items: center;
  gap: 8px;
  flex-wrap: wrap;
  font-size: 13px;
  font-weight: 800;
  color: #0f172a;
}

.group-count-badge {
  font-size: 11px;
  font-weight: 700;
  padding: 2px 8px;
  border-radius: 999px;
  background: #ede9fe;
  color: #6d28d9;
}

.group-bar-subhint {
  font-size: 11.5px;
  font-weight: 500;
  color: #64748b;
}

.group-bar-actions {
  display: flex;
  align-items: center;
  gap: 8px;
  flex-wrap: wrap;
}

.group-clear-btn {
  border: 1px solid #fecaca;
  background: #fef2f2;
  color: #b91c1c;
  padding: 4px 10px;
  border-radius: 999px;
  font-size: 12px;
  font-weight: 700;
  cursor: pointer;
  transition: all 0.15s ease;
}

.group-clear-btn:hover {
  background: #fee2e2;
  border-color: #fca5a5;
}

.group-pills-list {
  display: flex;
  align-items: center;
  gap: 8px;
  flex-wrap: wrap;
}

.group-pill {
  display: inline-flex;
  align-items: center;
  gap: 6px;
  padding: 5px 10px;
  border-radius: 999px;
  background: #ffffff;
  border: 1px solid #cbd5e1;
  font-size: 12px;
  color: #1e293b;
  cursor: pointer;
  transition: all 0.15s ease;
}

.group-pill:hover,
.group-pill.is-hovered {
  border-color: var(--group-color, #7c3aed);
  box-shadow: 0 2px 8px rgba(15, 23, 42, 0.08);
}

.group-pill.is-focused {
  border-color: var(--group-color, #7c3aed);
  box-shadow: 0 0 0 2px rgba(124, 58, 237, 0.16);
  background: #f8fafc;
}

.group-color-dot {
  width: 9px;
  height: 9px;
  border-radius: 2px;
  transform: rotate(45deg);
  flex-shrink: 0;
}

.group-pill-name {
  font-weight: 800;
  color: #0f172a;
}

.group-rename-input {
  width: 84px;
  border: 1px solid #60a5fa;
  border-radius: 6px;
  padding: 1px 6px;
  font-size: 12px;
  font-weight: 700;
  color: #0f172a;
  outline: none;
}

.group-pill-dates {
  font-size: 11px;
  color: #64748b;
}

.group-pill-metrics {
  font-size: 11px;
  font-weight: 700;
  display: inline-flex;
  align-items: center;
  gap: 4px;
}

.group-pill-metrics em {
  font-style: normal;
}

.metric-sep {
  color: #cbd5e1;
}

.group-pill-icon-btn {
  border: none;
  background: transparent;
  color: #64748b;
  font-size: 11px;
  line-height: 1;
  padding: 2px 4px;
  border-radius: 4px;
  cursor: pointer;
}

.group-pill-icon-btn:hover {
  background: #f1f5f9;
  color: #0f172a;
}

.group-pill-icon-btn.remove:hover {
  background: #fee2e2;
  color: #dc2626;
}

.trend-drag-btn {
  display: inline-flex;
  align-items: center;
  gap: 5px;
  font-size: 12px;
  font-weight: 700;
  color: #334155;
  background: #f8fafc;
  border: 1px solid #cbd5e1;
  padding: 4px 10px;
  border-radius: 999px;
  cursor: pointer;
  transition: all 0.16s ease;
}

.trend-drag-btn:hover {
  background: #f5f3ff;
  border-color: #a78bfa;
  color: #6d28d9;
}

.trend-drag-btn.active {
  background: #6d28d9;
  border-color: #6d28d9;
  color: #ffffff;
  box-shadow: 0 2px 8px rgba(109, 40, 217, 0.25);
}

.trend-hint-strip {
  display: flex;
  justify-content: space-between;
  align-items: center;
  gap: 8px;
  flex-wrap: wrap;
  padding: 5px 10px;
  background: #f8fafc;
  border: 1px dashed #cbd5e1;
  border-radius: 8px;
  font-size: 11px;
  color: #475569;
}

.drag-live-badge {
  font-weight: 700;
  color: #6d28d9;
  background: #f5f3ff;
  border: 1px solid #c4b5fd;
  padding: 1px 8px;
  border-radius: 999px;
}

.trend-canvas.is-drag-select,
.fullscreen-chart-canvas.is-drag-select {
  cursor: crosshair;
  touch-action: none;
}

.trend-canvas {
  user-select: none;
  -webkit-user-select: none;
}

.fullscreen-group-strip {
  flex-shrink: 0;
  padding: 6px 10px;
  background: #f8fafc;
  border: 1px solid #e2e8f0;
  border-radius: 10px;
}

@media (max-width: 720px) {
  .group-compare-bar {
    padding: 12px 14px;
  }
  .group-bar-subhint {
    display: none;
  }
  .group-pill {
    font-size: 11.5px;
    padding: 4px 8px;
  }
}
</style>
