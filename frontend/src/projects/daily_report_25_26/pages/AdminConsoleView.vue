<template>
  <div class="admin-console-view">
    <AppHeader />
    <main class="admin-console-main">
      <div class="admin-top-nav-row">
        <Breadcrumbs :items="breadcrumbItems" />
        <button
          v-if="returnTargetPath"
          class="btn ghost btn-sm return-work-btn"
          type="button"
          @click="goBackToWork"
        >
          ⬅️ 返回刚才工作页面（{{ returnTargetLabel }}）
        </button>
      </div>

      <section class="card elevated top-shell">
        <header class="card-header top-header">
          <div>
            <h2>全局管理后台</h2>
            <p class="subtext">统一处理后台文件与项目设定</p>
          </div>
          <div class="tab-group">
            <button class="tab-btn" :class="{ active: activeTab === 'files' }" type="button" @click="activeTab = 'files'">后台文件编辑</button>
            <button class="tab-btn" :class="{ active: activeTab === 'database' }" type="button" @click="activeTab = 'database'">数据库表编辑</button>
            <button class="tab-btn" :class="{ active: activeTab === 'project' }" type="button" @click="activeTab = 'project'">项目后台设定</button>
            <button class="tab-btn" :class="{ active: activeTab === 'system' }" type="button" @click="activeTab = 'system'">服务器管理</button>
            <button class="tab-btn" :class="{ active: activeTab === 'audit' }" type="button" @click="activeTab = 'audit'">操作日志</button>
            <button class="tab-btn" :class="{ active: activeTab === 'accounts' }" type="button" @click="activeTab = 'accounts'">账户与权限管理</button>
            <button class="tab-btn" :class="{ active: activeTab === 'r2_backup' }" type="button" @click="activeTab = 'r2_backup'">☁️ R2 云端备份</button>
            <button class="tab-btn" :class="{ active: activeTab === 'db_backup' }" type="button" @click="activeTab = 'db_backup'">💾 数据库备份与恢复</button>
          </div>
        </header>

        <section v-if="activeTab === 'files'" class="content-block">
          <div class="toolbar files-toolbar">
            <label class="field grow">
              <span>搜索</span>
              <input v-model.trim="fileSearch" type="text" placeholder="输入目录名或文件名关键字（树中筛选）" />
            </label>
            <div class="files-toolbar-actions">
              <button class="btn ghost" type="button" @click="loadDirectories">刷新目录</button>
              <button
                class="btn ghost"
                type="button"
                :disabled="fileListLoading || fileUploading || !selectedDirectoryPath"
                @click="triggerFileUpload"
              >
                {{ fileUploading ? '上传中…' : '上传到所选目录' }}
              </button>
              <button
                class="btn ghost"
                type="button"
                :disabled="!canOpenSelectedFile"
                @click="openSelectedFileEditor"
              >
                打开所选文件
              </button>
              <button
                class="btn danger"
                type="button"
                :disabled="fileListLoading || fileUploading || fileDeleting || !selectedTreePath"
                @click="deleteSelectedTreeNode"
              >
                {{ fileDeleting ? '删除中…' : '删除所选' }}
              </button>
            </div>
            <input
              ref="adminFileUploadInputRef"
              class="hidden-upload"
              type="file"
              @change="handleAdminFileUpload"
            >
          </div>

          <div class="tree-wrap">
            <div class="tree-head">
              <h3>文件树</h3>
              <p class="subtext">树根为 backend_data；单击用于选中目录或文件，双击文件可直接打开编辑器。</p>
            </div>
            <div v-if="fileListLoading" class="panel-state">文件加载中…</div>
            <div v-else-if="!visibleTreeRows.length" class="panel-state">无匹配文件</div>
            <div v-else class="tree-list">
              <button
                v-for="row in visibleTreeRows"
                :key="row.key"
                class="tree-row"
                :class="[
                  row.type === 'folder' ? 'tree-folder' : 'tree-file',
                  row.type === selectedTreeType && row.path === selectedTreePath ? 'active' : '',
                ]"
                :style="{ paddingLeft: `${12 + row.depth * 18}px` }"
                type="button"
                @click="onTreeRowClick(row)"
                @dblclick="onTreeRowDblClick(row)"
              >
                <span v-if="row.type === 'folder'" class="tree-icon">{{ row.expanded ? '▾' : '▸' }}</span>
                <span v-else class="tree-icon">•</span>
                <span class="tree-label">{{ row.name }}</span>
              </button>
            </div>
            <p v-if="selectedTreePath" class="subtext">当前选中：{{ selectedTreePath }}</p>
            <p v-if="selectedDirectoryPath" class="subtext">上传目标目录：{{ selectedDirectoryPath }}</p>
            <p v-if="selectedFilePath" class="subtext">最近打开：{{ selectedFilePath }}</p>
            <p v-if="fileMessage" class="message">{{ fileMessage }}</p>
          </div>
        </section>

        <section v-else-if="activeTab === 'database'" class="content-block">
          <section class="inner-card db-editor-card">
            <!-- 头部：主标题与操作按钮组，彻底防错位 -->
            <header class="db-header-row">
              <div class="db-title-group">
                <h3>数据库表在线编辑</h3>
                <p class="subtext">支持对底层物理数据库全表进行结构化检索与数据在线编辑</p>
              </div>
              <div class="db-header-actions">
                <button class="btn ghost" type="button" :disabled="dbLoading || dbSaving" @click="loadDbTables">
                  🔄 刷新表清单
                </button>
                <button class="btn primary" type="button" :disabled="dbLoading || dbSaving || !dbSelectedTable" @click="loadDbRows">
                  🔍 {{ dbLoading ? '加载中…' : '查询数据' }}
                </button>
                <button class="btn success" type="button" :disabled="dbSaving || dbDirtyStats.dirtyRows === 0" @click="saveDbRows">
                  💾 {{ dbSaving ? '保存中…' : `保存修改 (${dbDirtyStats.dirtyRows}行)` }}
                </button>
              </div>
            </header>

            <!-- 物理终端信息徽章条 (Glass Status Chips) -->
            <div v-if="dbInfo.database_name" class="db-status-bar">
              <span class="db-chip highlight">
                <span class="chip-label">🖥️ 物理终端:</span>
                <strong>{{ dbInfo.host }}:{{ dbInfo.port }}</strong>
              </span>
              <span class="db-chip">
                <span class="chip-label">💾 数据库:</span>
                <strong>{{ dbInfo.database_name }}</strong>
              </span>
              <span class="db-chip">
                <span class="chip-label">👤 用户:</span>
                <code>{{ dbInfo.user }}</code>
              </span>
              <span class="db-chip">
                <span class="chip-label">📊 物理表:</span>
                <strong>{{ dbInfo.total_tables }} 张</strong>
              </span>
              <span class="db-chip">
                <span class="chip-label">🏷️ Schema:</span>
                <span>{{ dbSchemas.join(', ') }}</span>
              </span>
            </div>

            <!-- 分组工具栏 1：数据源定位与检索翻页区 -->
            <div class="db-control-panel">
              <div class="db-selector-group">
                <label class="db-field">
                  <span class="field-label">Schema (架构)</span>
                  <select v-model="dbSelectedSchema" class="db-select" @change="onSchemaChange">
                    <option v-for="s in dbSchemas" :key="s" :value="s">{{ s }}</option>
                  </select>
                </label>
                <label class="db-field table-grow">
                  <span class="field-label">数据表 (Table)</span>
                  <select v-model="dbSelectedTableName" class="db-select highlight-select" @change="onTableNameChange">
                    <option v-for="t in currentSchemaTables" :key="t" :value="t">{{ t }} {{ getTableBadgeText(t) }}</option>
                  </select>
                </label>
              </div>

              <!-- 分组工具栏 2：检索与排序翻页控制区 -->
              <div class="db-filter-row">
                <label class="db-field search-grow">
                  <span class="field-label">关键字模糊检索</span>
                  <div class="input-with-icon">
                    <span class="search-icon">🔍</span>
                    <input v-model.trim="dbSearchText" type="text" class="db-input search-input" placeholder="在全字段文本中模糊匹配记录…" />
                  </div>
                </label>

                <div class="db-sub-controls">
                  <label class="db-field-compact">
                    <span>排序</span>
                    <select v-model="dbOrderBy" class="db-select-sm">
                      <option value="">默认主键</option>
                      <option v-for="col in dbColumns" :key="`sort-${col.name}`" :value="col.name">{{ col.name }}</option>
                    </select>
                  </label>
                  <label class="db-field-compact">
                    <span>方向</span>
                    <select v-model="dbOrderDir" class="db-select-sm">
                      <option value="asc">↑ 升序</option>
                      <option value="desc">↓ 降序</option>
                    </select>
                  </label>
                  <label class="db-field-compact">
                    <span>每页</span>
                    <input v-model.number="dbLimit" type="number" min="1" max="1000" class="db-input-sm" />
                  </label>
                  <label class="db-field-compact">
                    <span>偏移</span>
                    <input v-model.number="dbOffset" type="number" min="0" class="db-input-sm" />
                  </label>
                </div>
              </div>
            </div>
            <div class="db-filter-wrap">
              <div class="db-filter-head">
                <span>字段筛选（AND）</span>
                <div class="inline-actions">
                  <button class="btn ghost" type="button" @click="addDbFilterRow">新增条件</button>
                  <button class="btn ghost" type="button" @click="resetDbFilters">清空条件</button>
                </div>
              </div>
              <div class="db-filter-list">
                <div v-for="(flt, idx) in dbFilters" :key="`flt-${idx}`" class="db-filter-item">
                  <select v-model="flt.column">
                    <option value="">选择字段</option>
                    <option v-for="col in dbColumns" :key="`flt-col-${idx}-${col.name}`" :value="col.name">{{ col.name }}</option>
                  </select>
                  <select v-model="flt.op">
                    <option value="contains">包含</option>
                    <option value="eq">等于</option>
                    <option value="ne">不等于</option>
                    <option value="starts_with">前缀</option>
                    <option value="ends_with">后缀</option>
                    <option value="gt">大于</option>
                    <option value="gte">大于等于</option>
                    <option value="lt">小于</option>
                    <option value="lte">小于等于</option>
                    <option value="is_null">为空</option>
                    <option value="not_null">非空</option>
                  </select>
                  <input
                    v-model="flt.value"
                    :disabled="flt.op === 'is_null' || flt.op === 'not_null'"
                    type="text"
                    placeholder="筛选值"
                  />
                  <button class="btn danger" type="button" @click="removeDbFilterRow(idx)">删除</button>
                </div>
              </div>
            </div>
            <div class="db-grid-help">
              <p class="subtext">支持全部数据表查询；保存修改仍要求目标表存在主键。主键字段固定在左侧且只读。</p>
              <div class="db-grid-status">
                <span>共 {{ dbRowsDraft.length }} 行 / {{ dbColumns.length }} 列</span>
                <span v-if="dbDirtyStats.dirtyCells" class="db-dirty-badge">
                  已修改 {{ dbDirtyStats.dirtyRows }} 行、{{ dbDirtyStats.dirtyCells }} 个字段
                </span>
                <button
                  class="btn ghost db-compact-btn"
                  type="button"
                  :disabled="!dbFocusedCell.columnName"
                  @click="openFocusedDbCellEditor"
                >
                  完整编辑当前单元格
                </button>
                <button
                  class="btn ghost db-compact-btn"
                  type="button"
                  :disabled="!dbDirtyStats.dirtyCells"
                  @click="resetAllDbChanges"
                >
                  撤销全部修改
                </button>
              </div>
            </div>
            <p v-if="dbMessage" class="message">{{ dbMessage }}</p>
            <div v-if="dbRowsDraft.length" class="db-grid-wrap">
              <RevoGrid
                :key="dbGridRenderKey"
                :row-headers="true"
                :hide-attribution="true"
                :stretch="false"
                :auto-size-column="false"
                :row-size="34"
                :resize="true"
                :range="true"
                :apply-on-close="true"
                :columns="dbGridColumns"
                :source="dbGridSource"
                class="db-data-grid"
                @afterfocus="handleDbGridFocus"
                @afteredit="handleDbGridAfterEdit"
                @dblclick="openFocusedDbCellEditor"
              />
            </div>
            <div v-else class="panel-state">暂无数据，请先设置条件后点击“查询数据”。</div>
          </section>
        </section>

        <section v-else-if="activeTab === 'project'" class="content-block">
          <div class="project-switch">
            <button
              v-for="item in projects"
              :key="item.project_key"
              class="list-btn"
              :class="{ active: item.project_key === selectedProjectKey }"
              type="button"
              @click="selectProject(item.project_key)"
            >
              {{ item.project_name }}（{{ item.project_key }}）
            </button>
          </div>

          <!-- 全局统一项目权限配置中枢卡片（支持全量子项目一键直达） -->
          <section class="inner-card permission-central-card">
            <header class="section-header">
              <div>
                <h3 class="permission-central-title">
                  <span>🎛️ 项目角色与权限配置中枢</span>
                  <span class="permission-central-badge">三维权限矩阵已打通</span>
                </h3>
                <p class="subtext" style="margin-top: 6px;">
                  当前选中项目：<strong style="color: #0284c7;">[{{ getProjectDisplayName(selectedProjectKey) }}]</strong>。各子项目的页面路由访问控制（page_access）与业务操作动作（actions）已全面收敛至三栏权限配置中心统一管控。
                </p>
              </div>
              <button
                class="btn primary permission-central-btn"
                type="button"
                @click="jumpToMatrixForProject(selectedProjectKey)"
              >
                <span>⚙️ 前往配置该项目权限矩阵 ➔</span>
              </button>
            </header>
            <div class="permission-central-tip-box">
              <span class="tip-icon">💡</span>
              <div class="tip-content">
                <strong>统一权限配置提示：</strong>
                <span>在权限配置中心中，您可以直观选择角色组（如供给端厂家、需求端施工、仓库管理、全局观察员等），并按项目一键勾选该角色组允许加载的页面路由与允许执行的业务动作（如提交/审批/撤销/发布等），修改即时生效。</span>
              </div>
            </div>
          </section>

          <div v-if="selectedProjectKey !== TARGET_PROJECT_KEY" class="panel-state" style="text-align: left; padding: 16px 20px; background: #f8fafc; border: 1px solid #e2e8f0; border-radius: 8px;">
            <h4 style="margin: 0 0 6px; color: #334155;">📦 项目业务说明</h4>
            <p style="margin: 0; font-size: 13px; color: #64748b; line-height: 1.6;">
              当前项目【<strong>{{ getProjectDisplayName(selectedProjectKey) }}</strong>】由专属业务看板与工作流直接驱动，无独立的看板缓存或气温导入等后台批处理任务。如需调整该项目的页面访问或人员操作权限，请直接点击上方按钮前往权限配置中心。
            </p>
          </div>

          <template v-else>
            <section class="inner-card">
              <header class="section-header">
                <h3>设定概览</h3>
              </header>
              <div v-if="loading" class="panel-state">加载中…</div>
              <div v-else-if="errorMessage" class="panel-state error">{{ errorMessage }}</div>
              <div v-else class="overview-grid">
                <div class="overview-item">
                  <span class="label">校验开关管理</span>
                  <strong>{{ actionLabel(overview?.actions?.can_manage_validation) }}</strong>
                </div>
                <div class="overview-item">
                  <span class="label">AI 设置管理</span>
                  <strong>{{ actionLabel(overview?.actions?.can_manage_ai_settings) }}</strong>
                </div>
                <div class="overview-item">
                  <span class="label">缓存发布管理</span>
                  <strong>{{ actionLabel(overview?.actions?.can_publish_cache) }}</strong>
                </div>
              </div>
            </section>

            <section class="inner-card">
              <header class="section-header">
                <h3>数据校验总开关</h3>
                <button class="btn primary" type="button" :disabled="!canManageValidation || validationPending" @click="toggleValidationMaster">
                  {{ validationPending ? '保存中…' : '切换开关' }}
                </button>
              </header>
              <p class="subtext">当前状态：{{ validationMasterEnabled ? '已开启' : '已关闭' }}</p>
            </section>

            <section class="inner-card">
              <header class="section-header">
                <h3>AI 设置</h3>
                <button class="btn primary" type="button" :disabled="!canManageAiSettings" @click="openAiSettingsDialog">
                  智能体设定
                </button>
              </header>
              <p class="subtext">与日报查询页、月报查询页共用同一套智能体配置（shared/ai_settings.json）。</p>
            </section>

            <section class="inner-card">
              <header class="section-header">
                <h3>看板功能设置</h3>
              </header>
              <div class="cache-actions">
                <label>
                  <span>业务日期（自动读取）</span>
                  <input v-model="dashboardBizDate" :disabled="!canManageCache || cachePending || bizDateLoading" type="date" />
                </label>
                <button class="btn ghost" type="button" :disabled="!canManageCache || cachePending || bizDateLoading" @click="syncDashboardBizDate">
                  {{ bizDateLoading ? '读取中…' : '读取业务日期' }}
                </button>
                <DashboardCacheManager v-if="canManageCache" :project-key="TARGET_PROJECT_KEY" @started="loadProjectSettings" @changed="loadProjectSettings" />
                <label>
                  <span>刷新日期</span>
                  <input v-model="refreshDate" :disabled="!canManageCache || cachePending" type="date" />
                </label>
                <button class="btn ghost" type="button" :disabled="!canManageCache || cachePending" @click="refreshCache">刷新单日</button>
                <button class="btn ghost" type="button" :disabled="!canManageCache || cachePending" @click="cancelPublish">停止任务</button>
                <button class="btn danger" type="button" :disabled="!canManageCache || cachePending" @click="disableCache">禁用缓存</button>
                <button class="btn ghost" type="button" :disabled="!canManageCache || temperatureImportBusy || cachePending" @click="importTemperature">
                  {{ temperatureImportBusy ? '导入中…' : '导入气温（预览）' }}
                </button>
              </div>
              <p class="subtext">任务状态：{{ cacheJobStatus }}</p>
              <div v-if="cacheWorkerGroups.length" class="cache-worker-grid">
                <div
                  v-for="group in cacheWorkerGroups"
                  :key="group.key"
                  class="cache-worker-card"
                  :class="`is-${group.status}`"
                >
                  <div class="cache-worker-card__header">
                    <span class="cache-worker-card__title">{{ group.label }}</span>
                    <span class="cache-worker-card__badge">{{ formatCacheWorkerStatus(group.status) }}</span>
                  </div>
                  <div class="cache-worker-card__message">{{ group.message || '等待开始' }}</div>
                  <div class="cache-worker-card__meta">
                    <span>分块：{{ group.sectionsText }}</span>
                    <span v-if="group.updatedAt">{{ group.updatedAt }}</span>
                  </div>
                </div>
              </div>
              <div v-if="cacheJobLogs.length" class="panel-state cache-job-log-panel">
                <div class="cache-job-log-panel__title">最近日志</div>
                <div v-for="(log, index) in cacheJobLogs" :key="`${index}-${log.time || ''}`">{{ log.time }} {{ log.text }}</div>
              </div>
              <div v-if="temperatureImportMessage" class="panel-state">{{ temperatureImportMessage }}</div>
            </section>
          </template>
        </section>

        <div v-if="temperatureImportDialogVisible" class="temp-import-modal">
          <div class="temp-import-modal__mask" @click="closeTemperatureImportDialog"></div>
          <div class="temp-import-modal__card">
            <header class="temp-import-modal__header">
              <h3>气温导入确认</h3>
              <button class="temp-import-modal__close" type="button" :disabled="temperatureImportCommitBusy" @click="closeTemperatureImportDialog">×</button>
            </header>
            <section class="temp-import-modal__body">
              <p v-if="temperatureImportStatus.message">{{ temperatureImportStatus.message }}</p>
              <p v-if="temperatureImportStatus.fetchedAt">获取时间：{{ temperatureImportStatus.fetchedAt }}</p>
              <p v-if="temperatureImportStatus.dates.length">涉及日期：{{ temperatureImportStatus.dates.join('、') }}</p>
              <p v-if="temperatureImportStatus.overlapHours">重合区间：{{ temperatureImportStatus.overlapRange }}（{{ temperatureImportStatus.overlapHours }} 小时）</p>
              <p v-if="temperatureImportStatus.diffCount">差异小时：{{ temperatureImportStatus.diffCount }} 条</p>
              <div v-if="temperatureImportStatus.overlapRecords.length" class="temp-import-modal__diffs">
                <div class="temp-import-modal__diffs-title">逐小时一致性（红色为不一致，未命中数据库显示“—”）：</div>
                <ul>
                  <li
                    v-for="item in temperatureImportStatus.overlapRecords"
                    :key="item.time"
                    :class="['temp-import-modal__diff-item', { 'temp-import-modal__diff-item--different': item.different }]"
                  >
                    {{ item.time }}：接口 {{ item.apiValue }}℃ / 数据库 {{ item.inDb ? (item.dbValue ?? '—') : '—' }}℃（{{ item.different ? '不一致' : '一致' }}）
                  </li>
                </ul>
              </div>
              <p class="temp-import-modal__hint">点击“确认入库”将覆盖重合时间段历史气温数据；点击“取消”仅保留预览。</p>
              <p v-if="temperatureImportStatus.writeMessage" class="temp-import-modal__write">{{ temperatureImportStatus.writeMessage }}</p>
            </section>
            <footer class="temp-import-modal__footer">
              <button class="btn primary" type="button" :disabled="temperatureImportCommitBusy" @click="commitTemperature">
                {{ temperatureImportCommitBusy ? '写入中…' : '确认入库' }}
              </button>
              <button class="btn ghost" type="button" :disabled="temperatureImportCommitBusy" @click="closeTemperatureImportDialog">取消</button>
            </footer>
          </div>
        </div>

        <section v-else-if="activeTab === 'system'" class="content-block">
          <section class="inner-card">
            <header class="section-header">
              <h3>服务器性能概览</h3>
              <div class="system-actions">
                <label class="switch-row">
                  <input v-model="systemAutoRefresh" type="checkbox" />
                  <span>自动刷新（5秒）</span>
                </label>
                <button class="btn primary" type="button" :disabled="systemLoading" @click="loadSystemMetrics">
                  {{ systemLoading ? '刷新中…' : '立即刷新' }}
                </button>
              </div>
            </header>
            <p class="subtext">
              指标来源：{{ systemMetrics?.metrics_provider || 'unknown' }} ｜ 最近刷新：{{ formatEast8Time(systemMetrics?.timestamp) }}
            </p>
            <div v-if="systemError" class="panel-state error">{{ systemError }}</div>
            <div v-else-if="!systemMetrics" class="panel-state">暂无系统指标</div>
            <div v-else class="system-grid">
              <div class="overview-item">
                <span class="label">CPU 使用率</span>
                <strong>{{ formatPercent(systemMetrics.cpu?.percent) }}</strong>
                <div class="sparkline-box">
                  <svg class="sparkline-svg" viewBox="0 0 160 44" preserveAspectRatio="none">
                    <polyline :points="sparkPoints(metricHistory.cpu)" class="sparkline-line sparkline-cpu" />
                  </svg>
                </div>
              </div>
              <div class="overview-item">
                <span class="label">内存使用率</span>
                <strong>{{ formatPercent(systemMetrics.memory?.percent) }}</strong>
                <div class="sparkline-box">
                  <svg class="sparkline-svg" viewBox="0 0 160 44" preserveAspectRatio="none">
                    <polyline :points="sparkPoints(metricHistory.memory)" class="sparkline-line sparkline-memory" />
                  </svg>
                </div>
              </div>
              <div class="overview-item">
                <span class="label">磁盘使用率</span>
                <strong>{{ formatPercent(systemMetrics.disk?.percent) }}</strong>
                <div class="sparkline-box">
                  <svg class="sparkline-svg" viewBox="0 0 160 44" preserveAspectRatio="none">
                    <polyline :points="sparkPoints(metricHistory.disk)" class="sparkline-line sparkline-disk" />
                  </svg>
                </div>
              </div>
              <div class="overview-item">
                <span class="label">进程内存(RSS)</span>
                <strong>{{ formatBytes(systemMetrics.process?.memory_rss_bytes) }}</strong>
              </div>
              <div class="overview-item">
                <span class="label">进程 CPU</span>
                <strong>{{ formatPercent(systemMetrics.process?.cpu_percent) }}</strong>
                <div class="sparkline-box">
                  <svg class="sparkline-svg" viewBox="0 0 160 44" preserveAspectRatio="none">
                    <polyline :points="sparkPoints(metricHistory.processCpu)" class="sparkline-line sparkline-proc" />
                  </svg>
                </div>
              </div>
              <div class="overview-item">
                <span class="label">运行时长</span>
                <strong>{{ formatUptime(systemMetrics.uptime_seconds) }}</strong>
              </div>
              <div class="overview-item">
                <span class="label">平台</span>
                <strong>{{ systemMetrics.platform?.system || '—' }} {{ systemMetrics.platform?.release || '' }}</strong>
              </div>
              <div class="overview-item">
                <span class="label">Python</span>
                <strong>{{ systemMetrics.platform?.python || '—' }}</strong>
              </div>
            </div>
            <p class="subtext">趋势图展示最近 {{ METRIC_HISTORY_LIMIT }} 次采样。</p>
          </section>

          <section class="inner-card super-card">
            <header class="section-header">
              <h3>超级管理员控制台</h3>
            </header>

            <p class="subtext">本页不再提供服务器管理员账号登录，命令与文件操作直接使用当前后端服务进程所在机器的权限执行。</p>
            <p v-if="superMessage" class="message">{{ superMessage }}</p>

            <div class="super-split">
              <div class="super-pane">
                <h4>命令执行</h4>
                <div class="super-preset-row">
                  <label class="field grow">
                    <span>默认命令</span>
                    <select v-model="selectedCommandPreset" :disabled="terminalRunning">
                      <option value="">请选择预设命令</option>
                      <option v-for="item in SUPER_COMMAND_PRESETS" :key="item.label" :value="item.label">
                        {{ item.label }}
                      </option>
                    </select>
                  </label>
                  <button class="btn ghost" type="button" :disabled="!selectedCommandPreset || terminalRunning" @click="applySelectedCommandPreset">
                    填充
                  </button>
                </div>
                <label class="field grow">
                  <span>工作目录（可选）</span>
                  <input v-model.trim="terminalCwd" type="text" placeholder="例如 /app 或 C:\\Users\\ww" />
                </label>
                <label class="field grow">
                  <span>命令</span>
                  <textarea v-model="terminalCommand" rows="4" placeholder="输入要执行的命令..." @keydown.ctrl.l.prevent="clearTerminalOutput" />
                </label>
                <label class="field">
                  <span>超时(秒)</span>
                  <input v-model.number="terminalTimeout" type="number" min="1" max="180" />
                </label>
                <div class="super-terminal-actions">
                  <button class="btn primary" type="button" :disabled="terminalRunning" @click="runTerminalCommand">
                    {{ terminalRunning ? '执行中…' : '执行命令' }}
                  </button>
                  <button class="btn ghost" type="button" :disabled="!terminalResult" @click="clearTerminalOutput">清屏</button>
                  <span class="subtext">快捷键：Ctrl+L（命令输入框聚焦时）</span>
                </div>
                <pre ref="terminalOutputRef" class="terminal-output">{{ terminalResult || '暂无输出' }}</pre>
              </div>

              <div class="super-pane">
                <h4>服务器文件管理（任意路径）</h4>
                <div class="toolbar">
                  <label class="field grow">
                    <span>当前目录</span>
                    <input v-model.trim="fileManagerPath" type="text" placeholder="/" />
                  </label>
                  <button class="btn ghost" type="button" :disabled="fileManagerLoading" @click="loadSuperFiles">刷新目录</button>
                </div>

                <div class="toolbar">
                  <label class="field grow">
                    <span>创建目录</span>
                    <input v-model.trim="mkdirPath" type="text" placeholder="输入目录绝对路径" />
                  </label>
                  <button class="btn ghost" type="button" @click="createSuperDirectory">创建</button>
                </div>

                <div class="toolbar">
                  <label class="field grow">
                    <span>移动源路径</span>
                    <input v-model.trim="moveSourcePath" type="text" placeholder="源路径" />
                  </label>
                  <label class="field grow">
                    <span>目标路径</span>
                    <input v-model.trim="moveDestinationPath" type="text" placeholder="目标路径" />
                  </label>
                  <button class="btn ghost" type="button" @click="moveSuperItem">移动/重命名</button>
                </div>

                <div class="super-batch-toolbar">
                  <span class="subtext">已选 {{ selectedSuperCount }} 项</span>
                  <button
                    class="btn danger"
                    type="button"
                    :disabled="!selectedSuperCount || fileManagerLoading"
                    @click="batchDeleteSuperItems"
                  >
                    批量删除
                  </button>
                  <label class="field grow">
                    <span>批量移动目标目录</span>
                    <input v-model.trim="batchMoveDestination" type="text" placeholder="例如 /var/www" />
                  </label>
                  <button
                    class="btn ghost"
                    type="button"
                    :disabled="!selectedSuperCount || !batchMoveDestination || fileManagerLoading"
                    @click="batchMoveSuperItems"
                  >
                    批量移动
                  </button>
                </div>

                <div
                  class="super-upload-dropzone"
                  :class="{ dragging: uploadDragging }"
                  @dragover="onUploadDragOver"
                  @dragleave="onUploadDragLeave"
                  @drop="onUploadDrop"
                >
                  <div class="super-upload-title">拖拽文件到此处上传到当前目录</div>
                  <div class="super-upload-actions">
                    <button class="btn ghost" type="button" :disabled="fileManagerLoading" @click="triggerUploadPicker">
                      选择文件上传
                    </button>
                    <span class="subtext">目标目录：{{ fileManagerPath }}</span>
                  </div>
                  <input ref="uploadInputRef" class="super-upload-input" type="file" multiple @change="onUploadInputChange" />
                </div>

                <p v-if="fileManagerMessage" class="message">{{ fileManagerMessage }}</p>
                <div class="super-explorer">
                  <aside class="super-dir-tree">
                    <div class="super-dir-tree-head">目录树</div>
                    <button
                      v-for="row in superDirRows"
                      :key="row.node.key"
                      class="super-tree-row"
                      :class="{ active: selectedSuperDirPath === row.node.path }"
                      :style="{ paddingLeft: `${8 + row.depth * 12}px` }"
                      type="button"
                      @click="selectSuperDir(row.node)"
                      @contextmenu.prevent="openSuperContextMenu($event, 'tree', { path: row.node.path, name: row.node.name, is_dir: true })"
                    >
                      <span class="super-tree-toggle" @click.stop="toggleSuperDirNode(row.node)">
                        {{ row.node.loading ? '…' : (row.node.expanded ? '▾' : '▸') }}
                      </span>
                      <span class="super-tree-label">{{ row.node.name }}</span>
                    </button>
                  </aside>

                  <div class="super-files-wrap" @contextmenu.prevent="openSuperContextMenu($event, 'list', { path: fileManagerPath, name: getItemName(fileManagerPath), is_dir: true })">
                    <table class="audit-table super-files-table desktop-only-table">
                      <thead>
                        <tr>
                          <th class="super-select-col">
                            <input
                              type="checkbox"
                              :checked="isAllCurrentSelected"
                              :disabled="!fileManagerItems.length"
                              @change="toggleSelectAllCurrentFiles($event.target.checked)"
                            />
                          </th>
                          <th>名称</th>
                          <th>类型</th>
                          <th>大小</th>
                          <th>操作</th>
                        </tr>
                      </thead>
                      <tbody>
                        <tr
                          v-for="item in fileManagerItems"
                          :key="item.path"
                          :class="{ 'super-row-selected': isSuperPathSelected(item.path) }"
                          @contextmenu.prevent="openSuperContextMenu($event, 'list', item)"
                        >
                          <td class="super-select-col">
                            <input
                              type="checkbox"
                              :checked="isSuperPathSelected(item.path)"
                              @click.stop
                              @change="toggleSuperPathSelection(item.path, $event.target.checked)"
                            />
                          </td>
                          <td class="super-path-cell">{{ item.name }}</td>
                          <td>{{ item.is_dir ? '目录' : '文件' }}</td>
                          <td>{{ item.is_dir ? '—' : formatBytes(item.size) }}</td>
                          <td class="super-file-actions">
                            <button class="btn ghost" type="button" @click="openSuperPath(item)">
                              {{ item.is_dir ? '进入' : '打开' }}
                            </button>
                            <button class="btn danger" type="button" @click="deleteSuperItem(item.path)">删除</button>
                          </td>
                        </tr>
                        <tr v-if="!fileManagerItems.length && !fileManagerLoading">
                          <td colspan="5" class="panel-state">目录为空</td>
                        </tr>
                      </tbody>
                    </table>

                    <!-- 手机窄屏服务器文件卡片流 -->
                    <div class="super-mobile-files-list mobile-only-cards">
                      <div v-if="fileManagerItems.length" class="super-mobile-select-bar">
                        <label class="super-mobile-select-all">
                          <input
                            type="checkbox"
                            :checked="isAllCurrentSelected"
                            :disabled="!fileManagerItems.length"
                            @change="toggleSelectAllCurrentFiles($event.target.checked)"
                          />
                          <span>全选当前目录（{{ fileManagerItems.length }} 项）</span>
                        </label>
                      </div>
                      <div v-if="!fileManagerItems.length && !fileManagerLoading" class="panel-state">目录为空</div>
                      <div
                        v-for="item in fileManagerItems"
                        :key="`m-${item.path}`"
                        class="super-mobile-file-card"
                        :class="{ 'super-row-selected': isSuperPathSelected(item.path) }"
                      >
                        <div class="super-mobile-file-top">
                          <label class="super-mobile-file-check">
                            <input
                              type="checkbox"
                              :checked="isSuperPathSelected(item.path)"
                              @change="toggleSuperPathSelection(item.path, $event.target.checked)"
                            />
                            <span class="super-mobile-file-icon">{{ item.is_dir ? '📁' : '📄' }}</span>
                            <span class="super-mobile-file-name">{{ item.name }}</span>
                          </label>
                        </div>
                        <div class="super-mobile-file-meta">
                          <span class="super-type-pill" :class="{ 'is-dir': item.is_dir }">{{ item.is_dir ? '目录' : '文件' }}</span>
                          <span>{{ item.is_dir ? '可点击进入' : formatBytes(item.size) }}</span>
                        </div>
                        <div class="super-mobile-file-actions">
                          <button class="btn ghost btn-sm" type="button" @click="openSuperPath(item)">
                            {{ item.is_dir ? '进入目录' : '打开编辑' }}
                          </button>
                          <button class="btn danger btn-sm" type="button" @click="deleteSuperItem(item.path)">删除</button>
                        </div>
                      </div>
                    </div>
                  </div>
                </div>

                <div
                  v-if="superContextMenu.visible"
                  class="super-context-mask"
                  @click="closeSuperContextMenu"
                  @contextmenu.prevent="closeSuperContextMenu"
                >
                  <div
                    class="super-context-menu"
                    :style="{ left: `${superContextMenu.x}px`, top: `${superContextMenu.y}px` }"
                    @click.stop
                  >
                    <button
                      v-for="item in superContextMenuItems"
                      :key="item.key"
                      class="super-context-item"
                      type="button"
                      @click="performSuperContextAction(item.key)"
                    >
                      {{ item.label }}
                    </button>
                  </div>
                </div>

                <div class="super-editor-wrap">
                  <label class="field grow">
                    <span>当前文件</span>
                    <input v-model="openedSuperFilePath" type="text" placeholder="点击文件后显示路径" />
                  </label>
                  <textarea
                    v-model="openedSuperFileContent"
                    rows="10"
                    class="super-editor"
                    placeholder="文件内容"
                    @input="onSuperFileEditorInput"
                  />
                  <div class="super-editor-actions">
                    <button class="btn primary" type="button" :disabled="!openedSuperFilePath || fileEditorLoading" @click="saveOpenedSuperFile">
                      {{ fileEditorLoading ? '保存中…' : '保存文件' }}
                    </button>
                    <span class="subtext">{{ fileEditorDirty ? '有未保存修改' : '已保存' }}</span>
                  </div>
                </div>
              </div>
            </div>
          </section>
        </section>

        <section v-else-if="activeTab === 'audit'" class="content-block">
          <section class="inner-card audit-main-card">
            <header class="section-header audit-section-header">
              <div class="header-title-box">
                <h3 class="audit-title-heading">
                  <span>📋 操作审计日志</span>
                  <span class="audit-total-badge">{{ auditStats.total }} 条记录</span>
                </h3>
                <p class="subtext">记录全系统关键业务操作、页面访问、配置变更与接口调用流水</p>
              </div>
              <div class="header-actions-group">
                <button
                  class="btn ghost header-action-btn migrate-btn"
                  type="button"
                  :disabled="auditMigrating || auditLoading"
                  @click="openAuditMigrationModal"
                  title="打开历史日志迁移工作台，查看扫描文件明细并一键导入 PostgreSQL 数据库表"
                >
                  <span>{{ auditMigrating ? '⏳ 正在迁移入库…' : '📥 迁移历史日志入库 (明细)' }}</span>
                </button>
                <button class="btn ghost header-action-btn" type="button" @click="toggleAuditDevicePanel">
                  <span>{{ auditDevicesCollapsed ? '💻 展开账号设备统计' : '💻 收起账号设备统计' }}</span>
                  <span v-if="auditDeviceOverview.shared_alerts_count > 0" class="device-alert-mini-badge">
                    {{ auditDeviceOverview.shared_alerts_count }}
                  </span>
                </button>
                <button class="btn ghost header-action-btn" type="button" @click="auditStatsCollapsed = !auditStatsCollapsed">
                  <span>{{ auditStatsCollapsed ? '📊 展开统计大盘' : '📊 收起统计大盘' }}</span>
                </button>
              </div>
            </header>

            <!-- 默认折叠：账号登录设备统计 & 疑似同一设备登录多账号报告区域 -->
            <div v-if="!auditDevicesCollapsed" class="audit-device-panel">
              <div class="device-panel-header">
                <div class="device-panel-meta">
                  <strong>💻 账号终端设备统计与同设备预警</strong>
                  <span class="device-panel-hint">
                    自北京时间 {{ auditDeviceOverview.stats_since || '2026-12-09 00:00:00' }} 起不限时间累计；
                    按「操作系统 + 浏览器 + 显卡 + CPU核数 + 内存」5 项特征判重（分辨率仅记录，不参与判重）
                  </span>
                </div>
                <div class="device-panel-actions">
                  <span class="device-kpi-pill">已统计账号：{{ auditDeviceOverview.total_accounts }}</span>
                  <span class="device-kpi-pill">累计设备实例：{{ auditDeviceOverview.total_devices }}</span>
                  <span
                    class="device-kpi-pill"
                    :class="{ 'is-warn': auditDeviceOverview.shared_alerts_count > 0 }"
                  >
                    同设备多账号预警：{{ auditDeviceOverview.shared_alerts_count }}
                  </span>
                  <button
                    class="btn ghost btn-sm"
                    type="button"
                    :disabled="auditDevicesLoading"
                    @click="loadAuditDevicesOverview"
                  >
                    {{ auditDevicesLoading ? '刷新中…' : '🔄 刷新设备统计' }}
                  </button>
                </div>
              </div>

              <div v-if="auditDevicesError" class="panel-state error">{{ auditDevicesError }}</div>
              <div v-else-if="auditDevicesLoading && !auditDeviceOverview.accounts.length" class="panel-state">
                正在加载账号设备统计…
              </div>
              <div v-else class="device-panel-sections">
                <!-- 1. 账号登录设备数列表 -->
                <div class="device-subcard">
                  <div class="device-subcard-title">
                    <span>👤 各账号登录设备数量（点击账号查看详细设备表）</span>
                  </div>
                  <div class="device-subtable-wrap">
                    <table class="device-summary-table">
                      <thead>
                        <tr>
                          <th>账号</th>
                          <th>归属单位</th>
                          <th>角色组</th>
                          <th>登录设备数</th>
                          <th>涉及 IP 数</th>
                          <th>累计操作数</th>
                          <th>最近活跃时间</th>
                        </tr>
                      </thead>
                      <tbody>
                        <tr
                          v-for="acc in auditDeviceOverview.accounts"
                          :key="`dev-acc-${acc.username}`"
                          class="clickable-account-row"
                          @click="openAccountDevicesModal(acc)"
                        >
                          <td>
                            <button
                              type="button"
                              class="account-link-btn"
                              @click.stop="openAccountDevicesModal(acc)"
                            >
                              {{ acc.username }}
                            </button>
                          </td>
                          <td>{{ acc.unit || '-' }}</td>
                          <td>{{ acc.user_group || '-' }}</td>
                          <td>
                            <span class="device-count-badge">{{ acc.device_count }} 台</span>
                          </td>
                          <td>{{ acc.ip_count }} 个</td>
                          <td>{{ acc.event_count }}</td>
                          <td class="col-time-cell">{{ acc.last_seen_east8 || '-' }}</td>
                        </tr>
                        <tr v-if="!auditDeviceOverview.accounts.length">
                          <td colspan="7" class="table-empty">自 2026-12-09 起暂无带终端特征的账号记录</td>
                        </tr>
                      </tbody>
                    </table>
                  </div>
                </div>

                <!-- 2. 疑似同一台设备（含 IP）登录多个账号报告区域 -->
                <div class="device-subcard shared-alert-card">
                  <div class="device-subcard-title">
                    <span>⚠️ 疑似同一台设备（同 IP + 同 5 项设备特征）登录多个账号报告</span>
                  </div>
                  <div v-if="!auditDeviceOverview.shared_devices.length" class="shared-empty-ok">
                    ✅ 自 {{ auditDeviceOverview.stats_since || '2026-12-09 00:00:00' }} 起，暂未发现相同 IP 且终端特征完全一致的设备登录多个账号。
                  </div>
                  <div v-else class="shared-alert-list">
                    <div
                      v-for="alert in auditDeviceOverview.shared_devices"
                      :key="`shared-${alert.device_hash}-${alert.client_ip}`"
                      class="shared-alert-item"
                    >
                      <div class="shared-alert-top">
                        <div class="shared-alert-badges">
                          <span class="ip-pill">🌐 IP: {{ alert.client_ip }}</span>
                          <span class="shared-count-badge">共 {{ alert.account_count }} 个账号共用</span>
                        </div>
                        <span class="col-time-cell">最近关联：{{ alert.latest_seen_east8 || '-' }}</span>
                      </div>
                      <div class="shared-device-specs">
                        <span><strong>系统：</strong>{{ alert.os_name || '-' }}</span>
                        <span><strong>浏览器：</strong>{{ alert.browser_info || '-' }}</span>
                        <span><strong>CPU：</strong>{{ alert.cpu_cores != null ? `${alert.cpu_cores} 核` : '-' }}</span>
                        <span><strong>内存：</strong>{{ alert.device_memory != null ? `${alert.device_memory} GB` : '-' }}</span>
                        <span><strong>显卡：</strong>{{ alert.gpu_renderer || '-' }}</span>
                      </div>
                      <div class="shared-accounts-chips">
                        <button
                          v-for="u in alert.accounts"
                          :key="`shared-u-${alert.device_hash}-${alert.client_ip}-${u.username}`"
                          type="button"
                          class="shared-account-chip"
                          :title="`单位：${u.unit || '-'} | 分辨率：${u.screen_resolution || '-'} | 最近：${u.last_seen_east8 || '-'}`"
                          @click="openAccountDevicesModal({ username: u.username, unit: u.unit, user_group: u.user_group })"
                        >
                          <strong>{{ u.username }}</strong>
                          <span v-if="u.unit">({{ u.unit }})</span>
                          <span class="chip-time">· {{ u.event_count }}次 · {{ u.last_seen_east8 }}</span>
                        </button>
                      </div>
                    </div>
                  </div>
                </div>
              </div>
            </div>

            <!-- 现代一体化流式筛选搜索条 -->
            <div class="audit-search-filter-card">
              <div class="filter-inputs-grid">
                <!-- 时间范围 -->
                <label class="field filter-field-time">
                  <span>时间范围</span>
                  <select v-model.number="auditFilters.days" @change="reloadAuditData">
                    <option :value="1">🕒 最近 1 天</option>
                    <option :value="3">🕒 最近 3 天</option>
                    <option :value="7">🕒 最近 7 天</option>
                    <option :value="15">🕒 最近 15 天</option>
                    <option :value="30">🕒 最近 30 天</option>
                  </select>
                </label>

                <!-- 所属业务项目 -->
                <label class="field filter-field-project">
                  <span>所属项目</span>
                  <select v-model="auditFilters.project_key" @change="reloadAuditData">
                    <option value="">📁 全部业务项目</option>
                    <option value="insulation_pipe_supply_2026">预制直埋保温管供应链</option>
                    <option value="daily_report_25_26">生产调度生产日报 25-26</option>
                    <option value="daily_report_spring_festval_2026">春节供暖保障日报</option>
                    <option value="monthly_data_show">月度生产数据中心</option>
                  </select>
                </label>

                <!-- 业务分类下拉 -->
                <label class="field filter-field-category">
                  <span>业务分类</span>
                  <select v-model="auditFilters.category" @change="reloadAuditData">
                    <option value="">🏷️ 全部分类</option>
                    <option value="navigation">页面访问 (navigation)</option>
                    <option value="ui">界面操作 (ui / action)</option>
                    <option value="submit">数据填报 (submit)</option>
                    <option value="admin">系统管理 (admin)</option>
                    <option value="system">系统服务 (system)</option>
                  </select>
                </label>

                <!-- 操作用户 -->
                <label class="field filter-field-user">
                  <span>操作用户</span>
                  <input
                    v-model.trim="auditFilters.username"
                    type="text"
                    placeholder="如 admin / 姓名"
                    @keydown.enter="reloadAuditData"
                  />
                </label>

                <!-- 关键字综合模糊检索 -->
                <label class="field filter-field-keyword">
                  <span>关键字模糊检索</span>
                  <input
                    v-model.trim="auditFilters.keyword"
                    type="text"
                    placeholder="🔍 检索页面路由 / 操作目标 / 详情 JSON 内容（回车直接查询）..."
                    @keydown.enter="reloadAuditData"
                  />
                </label>

                <!-- 一体化操作按钮 -->
                <div class="filter-actions-inline">
                  <button class="btn primary search-btn" type="button" :disabled="auditLoading" @click="reloadAuditData">
                    <span>{{ auditLoading ? '查询中…' : '🔍 查询' }}</span>
                  </button>
                  <button class="btn ghost reset-btn" type="button" :disabled="auditLoading" @click="resetAuditFilters">
                    <span>🔄 重置</span>
                  </button>
                </div>
              </div>
            </div>

            <div v-if="auditError" class="panel-state error">{{ auditError }}</div>

            <!-- 可折叠分类统计大盘 -->
            <div v-if="!auditStatsCollapsed" class="audit-grid">
              <div class="overview-item">
                <span class="label">日志总量</span>
                <strong>{{ auditStats.total }}</strong>
              </div>
              <div class="overview-item">
                <span class="label">分类 TOP</span>
                <ul class="audit-list">
                  <li v-for="item in topCategoryStats" :key="`category-${item.key}`">{{ item.key }}：{{ item.value }}</li>
                  <li v-if="!topCategoryStats.length">暂无数据</li>
                </ul>
              </div>
              <div class="overview-item">
                <span class="label">动作 TOP</span>
                <ul class="audit-list">
                  <li v-for="item in topActionStats" :key="`action-${item.key}`">{{ item.key }}：{{ item.value }}</li>
                  <li v-if="!topActionStats.length">暂无数据</li>
                </ul>
              </div>
              <div class="overview-item">
                <span class="label">用户 TOP</span>
                <ul class="audit-list">
                  <li v-for="item in topUserStats" :key="`user-${item.key}`">{{ item.key }}：{{ item.value }}</li>
                  <li v-if="!topUserStats.length">暂无数据</li>
                </ul>
              </div>
            </div>

            <div v-if="auditLoading" class="panel-state">正在检索日志数据…</div>

            <!-- 1. 桌面端宽屏视图 (>= 769px) -->
            <div v-else class="audit-table-wrap desktop-only-table">
              <table class="audit-table">
                <thead>
                  <tr>
                    <th class="col-time">时间</th>
                    <th class="col-user">用户</th>
                    <th class="col-ip">IP</th>
                    <th class="col-category">分类</th>
                    <th class="col-action">动作</th>
                    <th class="col-page">页面</th>
                    <th class="col-target">目标与操作详情</th>
                    <th class="col-res">分辨率</th>
                    <th class="col-cpu">CPU</th>
                    <th class="col-mem">内存</th>
                    <th class="col-os">操作系统</th>
                    <th class="col-browser">浏览器</th>
                    <th class="col-gpu">显卡名称</th>
                  </tr>
                </thead>
                <tbody>
                  <tr v-for="(item, index) in auditEvents" :key="getAuditItemKey(item, index)">
                    <td class="col-time-cell">{{ item.ts_east8 || formatEast8Time(item.ts) }}</td>
                    <td class="col-user-cell">
                      <span class="audit-user-chip">{{ item.username || '-' }}</span>
                    </td>
                    <td class="col-ip-cell"><code>{{ item.client_ip || item.ip || '-' }}</code></td>
                    <td>
                      <span class="audit-cat-chip" :class="`cat-${item.category}`">{{ item.category || '-' }}</span>
                    </td>
                    <td>
                      <span class="audit-act-chip">{{ item.action || '-' }}</span>
                    </td>
                    <td class="col-page-cell" :title="item.page">
                      <span class="page-path-text">{{ item.page || '-' }}</span>
                    </td>
                    <td class="col-target-cell">
                      <div class="target-detail-wrapper">
                        <div class="target-text-preview" :class="{ 'is-expanded': isAuditDetailExpanded(getAuditItemKey(item, index)) }">
                          <code>{{ formatAuditDetail(item) }}</code>
                        </div>
                        <button
                          v-if="hasLongAuditDetail(item)"
                          type="button"
                          class="detail-expand-toggle-btn"
                          @click="toggleExpandAuditDetail(getAuditItemKey(item, index))"
                        >
                          {{ isAuditDetailExpanded(getAuditItemKey(item, index)) ? '收起 ▲' : '查看完整详情 ▼' }}
                        </button>
                      </div>
                    </td>
                    <td class="col-env-cell"><code>{{ item.screen_resolution || '-' }}</code></td>
                    <td class="col-env-cell">{{ item.cpu_cores != null ? `${item.cpu_cores} 核` : '-' }}</td>
                    <td class="col-env-cell">{{ item.device_memory != null ? `${item.device_memory} GB` : '-' }}</td>
                    <td class="col-env-cell">{{ item.os_name || '-' }}</td>
                    <td class="col-env-cell">{{ item.browser_info || '-' }}</td>
                    <td class="col-gpu-cell" :title="item.gpu_renderer || ''">{{ item.gpu_renderer || '-' }}</td>
                  </tr>
                  <tr v-if="!auditEvents.length && !auditLoading">
                    <td colspan="13" class="table-empty">暂无符合条件的审计日志</td>
                  </tr>
                </tbody>
              </table>
            </div>

            <!-- 2. 移动端手机专属视图 (<= 768px)：现代时间线卡片流 -->
            <div v-if="!auditLoading" class="audit-cards-container mobile-only-cards">
              <div 
                v-for="(item, index) in auditEvents" 
                :key="`m-${getAuditItemKey(item, index)}`"
                class="audit-mobile-card"
              >
                <!-- 卡片顶栏：时间与操作人 -->
                <div class="card-top-row">
                  <span class="time-badge">🕒 {{ item.ts_east8 || formatEast8Time(item.ts) }}</span>
                  <span class="user-badge">👤 {{ item.username || '匿名/系统' }}</span>
                </div>

                <!-- 标签与状态行 -->
                <div class="card-tags-row">
                  <span class="cat-pill" :class="`cat-${item.category}`">{{ item.category || 'default' }}</span>
                  <span class="act-pill">{{ item.action || 'action' }}</span>
                  <span v-if="item.client_ip || item.ip" class="ip-pill">🌐 {{ item.client_ip || item.ip }}</span>
                </div>

                <!-- 页面路径 -->
                <div v-if="item.page" class="card-page-row">
                  <span class="field-title">页面:</span>
                  <span class="page-link">{{ item.page }}</span>
                </div>

                <!-- 终端环境信息 -->
                <div
                  v-if="item.screen_resolution || item.cpu_cores != null || item.device_memory != null || item.os_name || item.browser_info || item.gpu_renderer"
                  class="card-env-row"
                >
                  <span v-if="item.screen_resolution" class="env-pill">🖥️ {{ item.screen_resolution }}</span>
                  <span v-if="item.cpu_cores != null" class="env-pill">⚙️ {{ item.cpu_cores }}核</span>
                  <span v-if="item.device_memory != null" class="env-pill">💾 {{ item.device_memory }}GB</span>
                  <span v-if="item.os_name" class="env-pill">💻 {{ item.os_name }}</span>
                  <span v-if="item.browser_info" class="env-pill">🧭 {{ item.browser_info }}</span>
                  <span v-if="item.gpu_renderer" class="env-pill">🎮 {{ item.gpu_renderer }}</span>
                </div>

                <!-- 操作目标与详情详情框 -->
                <div v-if="item.target || item.detail" class="card-detail-section">
                  <div class="detail-sec-header">
                    <span class="field-title">操作详情:</span>
                    <button
                      v-if="hasLongAuditDetail(item)"
                      type="button"
                      class="expand-btn"
                      @click="toggleExpandAuditDetail(getAuditItemKey(item, index))"
                    >
                      {{ isAuditDetailExpanded(getAuditItemKey(item, index)) ? '收起全文 ▲' : '展开全文 ▼' }}
                    </button>
                  </div>
                  <div 
                    class="detail-code-box"
                    :class="{ 'is-collapsed': !isAuditDetailExpanded(getAuditItemKey(item, index)) && hasLongAuditDetail(item) }"
                  >
                    <code>{{ formatAuditDetail(item) }}</code>
                  </div>
                </div>
              </div>

              <div v-if="!auditEvents.length && !auditLoading" class="panel-state">
                暂无符合条件的审计日志
              </div>
            </div>

          </section>
        </section>

        <!-- ================= 账户与权限管理大盘 (2026-07-02 重构优化版) ================= -->
        <section v-else-if="activeTab === 'accounts'" class="content-block accounts-management-block">
          
          <!-- 二级子 Tabs 导航栏 (升级为 iOS 精致 Segmented Control) -->
          <div class="sub-tab-segmented-container">
            <div class="segmented-control">
              <button 
                class="segmented-btn" 
                :class="{ active: activeSubTab === 'accounts_list' }" 
                type="button" 
                @click="activeSubTab = 'accounts_list'"
              >
                👤 账户管理与兼职分配
              </button>
              <button 
                class="segmented-btn" 
                :class="{ active: activeSubTab === 'matrix_control' }" 
                type="button" 
                @click="activeSubTab = 'matrix_control'"
              >
                🎛️ 项目权限配置中心
              </button>
            </div>
          </div>

          <!-- 子 Tab 1：账户管理列表 -->
          <div v-if="activeSubTab === 'accounts_list'" class="accounts-list-view">
            <section class="inner-card account-card">
              <header class="section-header">
                <div>
                  <h3>系统用户账号控制台</h3>
                  <p class="subtext">在此创建新账户、维护密码、并为单位用户分派多项目兼职角色覆盖</p>
                </div>
                <button class="btn primary" type="button" :disabled="accountsLoading" @click="openCreateAccountModal">
                  新建账号
                </button>
              </header>

              <div v-if="accountsLoading" class="panel-state">账号列表加载中…</div>
              <template v-else>
                <div class="table-container desktop-only-table">
                  <table class="admin-table">
                    <thead>
                      <tr>
                        <th>用户名</th>
                        <th>登录密码</th>
                        <th>归属单位</th>
                        <th>系统角色组</th>
                        <th class="col-actions">操作</th>
                      </tr>
                    </thead>
                    <tbody>
                      <tr v-for="user in accounts" :key="user.username">
                        <td class="username-cell">
                          <strong>{{ user.username }}</strong>
                        </td>
                        <td><code>{{ user.password }}</code></td>
                        <td>
                          <span class="unit-badge" :class="{ empty: !user.unit }">
                            {{ user.unit || '未分配单位' }}
                          </span>
                        </td>
                        <td>
                          <span class="role-badge global">{{ user.group }}</span>
                        </td>
                        <td class="col-actions">
                          <div class="action-buttons">
                            <button class="btn ghost btn-sm" type="button" @click="openEditAccountModal(user)">编辑账号</button>
                            <button class="btn danger btn-sm" type="button" @click="deleteAccount(user.username)">删除</button>
                          </div>
                        </td>
                      </tr>
                    </tbody>
                  </table>
                </div>

                <!-- 手机窄屏账号卡片流 -->
                <div class="accounts-mobile-cards mobile-only-cards">
                  <div v-if="!accounts.length" class="panel-state">暂无用户账号</div>
                  <div v-for="user in accounts" :key="`m-acc-${user.username}`" class="account-mobile-card">
                    <div class="account-mobile-top">
                      <strong class="account-mobile-name">👤 {{ user.username }}</strong>
                      <span class="role-badge global">{{ user.group }}</span>
                    </div>
                    <div class="account-mobile-meta">
                      <div class="account-meta-row">
                        <span class="meta-label">归属单位</span>
                        <span class="unit-badge" :class="{ empty: !user.unit }">
                          {{ user.unit || '未分配单位' }}
                        </span>
                      </div>
                      <div class="account-meta-row">
                        <span class="meta-label">登录密码</span>
                        <code class="account-pwd-code">{{ user.password }}</code>
                      </div>
                    </div>
                    <div class="account-mobile-actions">
                      <button class="btn ghost btn-sm" type="button" @click="openEditAccountModal(user)">✏️ 编辑账号</button>
                      <button class="btn danger btn-sm" type="button" @click="deleteAccount(user.username)">🗑️ 删除</button>
                    </div>
                  </div>
                </div>
              </template>
            </section>
          </div>

          <!-- 子 Tab 2：三栏式权限配置中心 (自适应项目隔离) -->
          <div v-else-if="activeSubTab === 'matrix_control'" class="matrix-control-view">
            <section class="inner-card matrix-card-reborn">
              
              <div v-if="matrixLoading" class="panel-state">权限数据加载中…</div>
              <div v-else class="matrix-three-columns-layout">
                
                <!-- 第一栏：选择子项目列表 -->
                <div class="matrix-column project-nav-column">
                  <div class="column-header">
                    <h4>📁 选择子项目</h4>
                  </div>
                  <div class="column-list">
                    <button 
                      v-for="proj in availableProjects" 
                      :key="proj"
                      class="nav-list-btn project-btn"
                      :class="{ active: selectedProjectForMatrix === proj }"
                      type="button"
                      @click="selectedProjectForMatrix = proj"
                    >
                      <span class="btn-icon">{{ proj === 'global' ? '🌐' : '📂' }}</span>
                      <span class="btn-text">{{ getProjectDisplayName(proj) }}</span>
                    </button>
                  </div>
                </div>

                <!-- 第二栏：选择配置角色组列表 -->
                <div class="matrix-column role-nav-column">
                  <div class="column-header">
                    <h4>👥 选择角色组</h4>
                  </div>
                  <div class="column-list">
                    <button
                      v-for="(roleVal, roleName) in permissionMatrix.roles"
                      :key="roleName"
                      class="nav-list-btn role-btn"
                      :class="{ active: selectedRoleForMatrix === roleName }"
                      type="button"
                      @click="selectedRoleForMatrix = roleName"
                    >
                      <span class="btn-text">{{ roleName }}</span>
                      <span class="btn-badge">Lv.{{ roleVal.hierarchy }}</span>
                    </button>
                  </div>
                </div>

                <!-- 第三栏：权限开关卡片网格 -->
                <div class="matrix-column settings-panel-column">
                  <div class="column-header sticky-header">
                    <div class="panel-title-info">
                      <h4>
                        ⚙️ 权限明细: 
                        <span class="highlight-role">[{{ selectedRoleForMatrix }}]</span> 
                        在项目 <span class="highlight-proj">[{{ selectedProjectForMatrix }}]</span>
                      </h4>
                      <p class="subtext">变更选项立即动态热更新底层配置文件并刷新在线用户 Session</p>
                    </div>
                  </div>

                  <div class="permission-scroll-container">
                    
                    <!-- 页面访问控制 -->
                    <div class="permission-section-tile-group">
                      <h5 class="sec-title">🖥️ 允许访问的项目页面</h5>
                      <div v-if="!permissionMatrix.project_metadata[selectedProjectForMatrix]?.pages.length" class="empty-section-tip">
                        该项目目前未配置或无需特定页面访问隔离
                      </div>
                      <div v-else class="switches-grid-reborn">
                        <div 
                          v-for="page in permissionMatrix.project_metadata[selectedProjectForMatrix]?.pages" 
                          :key="`switch-page-${selectedRoleForMatrix}-${selectedProjectForMatrix}-${page}`"
                          class="switch-tile-reborn"
                        >
                          <div class="tile-info">
                            <span class="tile-name">{{ page }}</span>
                            <span class="tile-desc">项目特定页面路由的加载与访问权</span>
                          </div>
                          <label class="switch-container">
                            <input 
                              type="checkbox" 
                              :checked="permissionMatrix.roles[selectedRoleForMatrix]?.projects[selectedProjectForMatrix]?.page_access.includes(page) || (selectedProjectForMatrix === 'global' && permissionMatrix.roles[selectedRoleForMatrix]?.global_pages.includes(page))" 
                              @change="togglePermission(selectedRoleForMatrix, selectedProjectForMatrix, 'page', page, (selectedProjectForMatrix === 'global' ? permissionMatrix.roles[selectedRoleForMatrix]?.global_pages.includes(page) : permissionMatrix.roles[selectedRoleForMatrix]?.projects[selectedProjectForMatrix]?.page_access.includes(page)))"
                            />
                            <span class="switch-slider"></span>
                          </label>
                        </div>
                      </div>
                    </div>

                    <!-- 动作权限控制 -->
                    <div class="permission-section-tile-group">
                      <h5 class="sec-title">⚡ 允许执行的业务动作 (Action Flags)</h5>
                      <div v-if="!permissionMatrix.project_metadata[selectedProjectForMatrix]?.actions.length" class="empty-section-tip">
                        该项目目前未配置任何特定操作动作权限
                      </div>
                      <div v-else class="switches-grid-reborn">
                        <div 
                          v-for="action in permissionMatrix.project_metadata[selectedProjectForMatrix]?.actions" 
                          :key="`switch-action-${selectedRoleForMatrix}-${selectedProjectForMatrix}-${action}`"
                          class="switch-tile-reborn"
                        >
                          <div class="tile-info">
                            <span class="tile-name action-name">{{ action }}</span>
                            <span class="tile-desc">对应后端的业务接口操作鉴权标识</span>
                          </div>
                          <label class="switch-container">
                            <input 
                              type="checkbox" 
                              :checked="(selectedProjectForMatrix === 'global' ? permissionMatrix.roles[selectedRoleForMatrix]?.global_actions[action] : permissionMatrix.roles[selectedRoleForMatrix]?.projects[selectedProjectForMatrix]?.actions[action])" 
                              @change="togglePermission(selectedRoleForMatrix, selectedProjectForMatrix, 'action', action, (selectedProjectForMatrix === 'global' ? permissionMatrix.roles[selectedRoleForMatrix]?.global_actions[action] : permissionMatrix.roles[selectedRoleForMatrix]?.projects[selectedProjectForMatrix]?.actions[action]))"
                            />
                            <span class="switch-slider slider-action"></span>
                          </label>
                        </div>
                      </div>
                    </div>

                  </div>
                </div>

              </div>
            </section>
          </div>

          <!-- 账号新建/编辑磨砂弹窗 -->
          <div v-if="showAccountModal" class="block-modal-overlay show-modal-active">
            <div class="dialog account-form-dialog">
              <header class="dialog-header">
                <h3>{{ isCreateAccount ? '新建用户账户' : '编辑账户权限与兼职' }}</h3>
                <button class="close-btn" type="button" @click="showAccountModal = false">×</button>
              </header>
              <main class="dialog-body">
                <div class="form-grid">
                  <label class="field">
                    <span>用户名</span>
                    <input v-model.trim="editingAccount.username" type="text" :disabled="!isCreateAccount" placeholder="输入唯一的账户登录名" />
                  </label>
                  <label class="field">
                    <span>登录密码</span>
                    <input v-model.trim="editingAccount.password" type="text" placeholder="输入账户密码（明文）" />
                  </label>
                  <label class="field">
                    <span>所属系统角色组</span>
                    <select v-model="editingAccount.group">
                      <option v-for="grp in availableGroups" :key="grp" :value="grp">{{ grp }}</option>
                    </select>
                  </label>
                  <label class="field">
                    <span>归属业务单位 (数据隔离控制)</span>
                    <select v-model="editingAccount.unit">
                      <option :value="null">-- 无单位限制 (未分配) --</option>
                      <option v-for="u in availableUnits" :key="u" :value="u">{{ u }}</option>
                    </select>
                  </label>
                </div>
                <div class="project-roles-editor">
                  <div class="editor-title">
                    <span>💡 单位隔离数据提示</span>
                    <span class="subtext-pure" style="color: #64748b;">此归属单位将用于限制该账号在供暖日报等项目中的填报范围，不分配则默认不受单位数据隔离限制。对于超级管理员等全局角色，此项通常留空。</span>
                  </div>
                </div>
              </main>
              <footer class="dialog-footer">
                <button class="btn ghost" type="button" @click="showAccountModal = false">取消</button>
                <button class="btn primary" type="button" :disabled="accountsLoading" @click="saveAccount">
                  {{ accountsLoading ? '保存中…' : '保存配置' }}
                </button>
              </footer>
            </div>
          </div>
        </section>

        <!-- Cloudflare R2 云端备份 Tab -->
        <section v-else-if="activeTab === 'r2_backup'" class="content-block r2-backup-block">
          <!-- 顶部概览与主操作卡 -->
          <div class="r2-hero-card">
            <div class="r2-hero-head">
              <div class="r2-hero-info">
                <h3 class="r2-hero-title">
                  <span>☁️ R2 云端备份</span>
                </h3>
                <p class="r2-hero-desc">
                  手动打包数据库与 <code>backend_data</code> 归档上传至 Cloudflare R2。
                </p>
              </div>
              <div class="r2-hero-actions">
                <button
                  class="btn primary r2-upload-hero-btn"
                  type="button"
                  :disabled="r2Uploading || r2ConfigLoading"
                  @click="handleStartR2Upload"
                >
                  <span>{{ r2Uploading ? '⏳ 上传中...' : '🚀 立即上传备份' }}</span>
                </button>
                <button
                  class="btn ghost r2-action-btn"
                  type="button"
                  @click="toggleR2ConfigPanel"
                >
                  <span>⚙️ 连接配置 {{ showR2ConfigPanel ? '▲' : '▼' }}</span>
                </button>
                <button
                  class="btn ghost r2-action-btn"
                  type="button"
                  :disabled="r2ObjectsLoading"
                  @click="loadR2Objects"
                >
                  <span>{{ r2ObjectsLoading ? '刷新中...' : '🔄 刷新' }}</span>
                </button>
              </div>
            </div>

            <div class="r2-stats-bar">
              <span>🪣 桶：<strong>{{ r2ConfigForm.bucket_name || '未配置' }}</strong></span>
              <span>📁 前缀：<code>{{ r2ConfigForm.prefix || 'phoenix-backups' }}</code></span>
              <span>📦 云端：<strong>{{ r2Batches.length }} 批 / {{ r2Objects.length }} 文件</strong>（{{ r2TotalSizeFormatted }}）</span>
              <span v-if="r2LastStatus.at">
                🕒 最近：<strong>{{ r2LastStatus.at }}</strong>（{{ r2LastStatus.status === 'completed' ? '成功' : r2LastStatus.status }}）
              </span>
            </div>
          </div>

          <!-- 状态提示条 -->
          <div
            v-if="r2StatusMsg"
            class="remote-sync-status-msg"
            :class="r2StatusType === 'error' ? 'is-error' : 'is-ok'"
            style="margin-bottom: 14px;"
          >
            <span>{{ r2StatusMsg }}</span>
            <button type="button" class="remote-sync-status-close" @click="r2StatusMsg = ''">✕</button>
          </div>

          <!-- R2 连接配置面板 -->
          <div v-if="showR2ConfigPanel" class="inner-card r2-config-card">
            <div class="r2-section-head">
              <h4 class="r2-section-title">🔑 R2 连接配置</h4>
            </div>

            <div class="r2-form-grid">
              <div>
                <label class="remote-sync-label">Account ID</label>
                <input
                  v-model.trim="r2ConfigForm.account_id"
                  name="r2_account_id_cfg"
                  type="text"
                  autocomplete="off"
                  placeholder="32位 Account ID（自动生成 Endpoint）"
                  class="remote-sync-input"
                  @input="handleR2AccountIdInput"
                />
              </div>
              <div>
                <label class="remote-sync-label">Endpoint URL</label>
                <input
                  v-model.trim="r2ConfigForm.endpoint_url"
                  name="r2_endpoint_url_cfg"
                  type="text"
                  autocomplete="off"
                  placeholder="https://<account_id>.r2.cloudflarestorage.com"
                  class="remote-sync-input"
                  @input="markR2ConfigDirty"
                />
              </div>
              <div>
                <label class="remote-sync-label">Bucket 名称</label>
                <input
                  v-model.trim="r2ConfigForm.bucket_name"
                  name="r2_bucket_name_cfg"
                  type="text"
                  autocomplete="off"
                  placeholder="phoenix-backups"
                  class="remote-sync-input"
                  @input="markR2ConfigDirty"
                />
              </div>
              <div>
                <label class="remote-sync-label">Access Key ID</label>
                <input
                  v-model.trim="r2ConfigForm.access_key_id"
                  name="r2_access_key_id_cfg"
                  type="text"
                  autocomplete="off"
                  data-lpignore="true"
                  data-1p-ignore="true"
                  data-bwignore="true"
                  placeholder="R2 Access Key ID"
                  class="remote-sync-input"
                  @input="markR2ConfigDirty"
                />
              </div>
              <div>
                <label class="remote-sync-label">Secret Access Key</label>
                <input
                  v-model="r2ConfigForm.secret_access_key"
                  name="r2_secret_access_key_cfg"
                  type="password"
                  autocomplete="new-password"
                  data-lpignore="true"
                  data-1p-ignore="true"
                  data-bwignore="true"
                  :readonly="r2SecretReadonly"
                  :placeholder="r2ConfigForm.has_secret_access_key ? `已保存（${r2ConfigForm.secret_access_key_masked || '留空不变'}）` : '输入 Secret Access Key'"
                  class="remote-sync-input"
                  @focus="unlockR2SecretInput"
                  @pointerdown="unlockR2SecretInput"
                  @input="handleR2SecretInput"
                />
              </div>
              <div>
                <label class="remote-sync-label">目录前缀</label>
                <input
                  v-model.trim="r2ConfigForm.prefix"
                  name="r2_prefix_cfg"
                  type="text"
                  autocomplete="off"
                  placeholder="phoenix-backups"
                  class="remote-sync-input"
                  @input="markR2ConfigDirty"
                />
              </div>
              <div>
                <label class="remote-sync-label">Region</label>
                <input
                  v-model.trim="r2ConfigForm.region"
                  name="r2_region_cfg"
                  type="text"
                  autocomplete="off"
                  placeholder="auto"
                  class="remote-sync-input"
                  @input="markR2ConfigDirty"
                />
              </div>
            </div>

            <div class="r2-config-footer">
              <button
                class="btn ghost btn-sm"
                type="button"
                :disabled="r2Testing || r2SavingConfig"
                @click="handleTestR2Connection"
              >
                <span>{{ r2Testing ? '⏳ 测试中...' : '📡 测试连接' }}</span>
              </button>
              <button
                class="btn primary btn-sm"
                type="button"
                :disabled="r2SavingConfig"
                @click="handleSaveR2Config"
              >
                <span>{{ r2SavingConfig ? '保存中...' : '💾 保存配置' }}</span>
              </button>
            </div>
          </div>

          <!-- 上传内容选择与执行面板 -->
          <div class="inner-card r2-upload-options-card">
            <div class="r2-section-head">
              <h4 class="r2-section-title">📤 上传内容</h4>
            </div>

            <div class="r2-options-layout">
              <div class="r2-option-group">
                <div class="r2-option-label">数据库 (.dump)</div>
                <div class="r2-radio-list">
                  <label class="r2-choice-item">
                    <input type="radio" value="fresh" v-model="r2UploadForm.db_mode" />
                    <span>⚡ 新建 <code>pg_dump</code> 快照（推荐）</span>
                  </label>
                  <label class="r2-choice-item">
                    <input type="radio" value="existing" v-model="r2UploadForm.db_mode" />
                    <span>📁 选择已有 <code>.dump</code></span>
                  </label>
                  <div v-if="r2UploadForm.db_mode === 'existing'" class="r2-existing-select-wrap">
                    <select v-model="r2UploadForm.existing_db_filename" class="remote-sync-input">
                      <option value="">-- 选择备份文件 --</option>
                      <option v-for="b in backupList" :key="`r2-opt-${b.filename}`" :value="b.filename">
                        {{ b.filename }} ({{ b.file_size_h }})
                      </option>
                    </select>
                  </div>
                  <label class="r2-choice-item">
                    <input type="radio" value="none" v-model="r2UploadForm.db_mode" />
                    <span>⏭️ 不上传数据库</span>
                  </label>
                </div>
                <label v-if="r2UploadForm.db_mode !== 'none'" class="r2-sub-check">
                  <input type="checkbox" v-model="r2UploadForm.verify_db_before_upload" />
                  <span>上传前校验完整性</span>
                </label>
              </div>

              <div class="r2-option-group">
                <div class="r2-option-label">业务目录 (<code>backend_data</code>)</div>
                <label class="r2-choice-item">
                  <input type="checkbox" v-model="r2UploadForm.include_backend_data" />
                  <span>📦 打包 <code>backend_data</code>（<code>.tar.gz</code>，不含 <code>db_backup</code>）</span>
                </label>

                <div class="r2-note-field">
                  <label class="remote-sync-label">备注（可选）</label>
                  <input
                    v-model.trim="r2UploadForm.note"
                    type="text"
                    placeholder="如：升级前备份"
                    class="remote-sync-input"
                  />
                </div>
              </div>
            </div>

            <div class="r2-upload-action-row">
              <button
                class="btn primary"
                type="button"
                :disabled="r2Uploading"
                @click="handleStartR2Upload"
              >
                <span>{{ r2Uploading ? '⏳ 上传中...' : '☁️ 开始上传' }}</span>
              </button>
              <button
                v-if="r2Uploading && r2UploadJob.job_id"
                class="btn danger btn-sm"
                type="button"
                :disabled="r2Cancelling"
                @click="handleCancelR2Upload"
              >
                <span>{{ r2Cancelling ? '取消中...' : '🛑 取消' }}</span>
              </button>
            </div>
          </div>

          <!-- 实时上传进度与日志面板 -->
          <div v-if="r2UploadJob.job_id" class="inner-card r2-progress-card">
            <div class="r2-progress-head">
              <div class="r2-progress-title-wrap">
                <strong>
                  {{
                    r2UploadJob.status === 'running'
                      ? '⏳ 上传中'
                      : r2UploadJob.status === 'completed'
                        ? '✅ 上传完成'
                        : r2UploadJob.status === 'cancelled'
                          ? '🛑 已取消'
                          : '❌ 上传失败'
                  }}
                </strong>
                <span class="r2-progress-meta">
                  <code>{{ r2UploadJob.bucket_name }}/{{ r2UploadJob.batch_prefix }}</code>
                </span>
              </div>
              <span v-if="r2UploadJob.total_bytes > 0" class="r2-progress-bytes">
                {{ formatR2Bytes(r2UploadJob.uploaded_bytes) }} / {{ formatR2Bytes(r2UploadJob.total_bytes) }}
                <template v-if="r2UploadJob.percent !== null">（{{ r2UploadJob.percent }}%）</template>
                <template v-if="r2UploadJob.status === 'running' && r2UploadJob.speed_bps > 0">
                  · {{ formatR2Speed(r2UploadJob.speed_bps) }}
                </template>
              </span>
            </div>

            <div class="r2-progress-msg">{{ r2UploadJob.message }}</div>

            <div v-if="r2UploadJob.total_bytes > 0" class="r2-progress-bar-track">
              <div
                class="r2-progress-bar-fill"
                :class="`is-${r2UploadJob.status}`"
                :style="{ width: `${Math.min(100, r2UploadJob.percent || 0)}%` }"
              ></div>
            </div>

            <pre ref="r2LogBoxRef" class="dark-terminal-log-box r2-log-box">{{ (r2UploadJob.logs || []).join('\n') || '等待日志...' }}</pre>
          </div>

          <!-- R2 数据库备份拉取与校验进度面板 -->
          <div v-if="r2PullJob.job_id" class="inner-card r2-progress-card">
            <div class="r2-progress-head">
              <div class="r2-progress-title-wrap">
                <strong>
                  {{
                    r2PullJob.status === 'running'
                      ? '⏳ 正在拉取并校验云端数据库备份'
                      : r2PullJob.status === 'completed'
                        ? '✅ 拉取校验完成，可配置恢复'
                        : r2PullJob.status === 'cancelled'
                          ? '🛑 已取消拉取'
                          : '❌ 拉取或校验失败'
                  }}
                </strong>
                <span class="r2-progress-meta">
                  <code>{{ r2PullJob.bucket_name }}/{{ r2PullJob.object_key }}</code>
                </span>
              </div>
              <div style="display: flex; align-items: center; gap: 8px; flex-wrap: wrap;">
                <span v-if="r2PullJob.total_bytes > 0" class="r2-progress-bytes">
                  {{ formatR2Bytes(r2PullJob.downloaded_bytes) }} / {{ formatR2Bytes(r2PullJob.total_bytes) }}
                  <template v-if="r2PullJob.percent !== null">（{{ r2PullJob.percent }}%）</template>
                  <template v-if="r2PullJob.status === 'running' && r2PullJob.speed_bps > 0">
                    · {{ formatR2Speed(r2PullJob.speed_bps) }}
                  </template>
                </span>
                <button
                  v-if="r2Pulling && r2PullJob.job_id"
                  class="btn danger btn-sm"
                  type="button"
                  :disabled="r2PullCancelling"
                  @click="handleCancelR2PullRestore"
                >
                  <span>{{ r2PullCancelling ? '取消中...' : '🛑 取消' }}</span>
                </button>
                <button
                  v-if="r2PullJob.status === 'completed' && r2PullJob.result?.filename"
                  class="btn primary btn-sm"
                  type="button"
                  @click="openRestoreFromR2PullResult"
                >
                  🚀 配置并恢复数据库
                </button>
              </div>
            </div>

            <div class="r2-progress-msg">{{ r2PullJob.message }}</div>

            <div v-if="r2PullJob.total_bytes > 0" class="r2-progress-bar-track">
              <div
                class="r2-progress-bar-fill"
                :class="`is-${r2PullJob.status}`"
                :style="{ width: `${Math.min(100, r2PullJob.percent || 0)}%` }"
              ></div>
            </div>

            <pre ref="r2PullLogBoxRef" class="dark-terminal-log-box r2-log-box">{{ (r2PullJob.logs || []).join('\n') || '等待日志...' }}</pre>
          </div>

          <!-- R2 云端对象列表与管理 -->
          <div class="inner-card r2-objects-card">
            <div class="section-header r2-objects-toolbar">
              <div class="r2-objects-heading">
                <h4 style="margin: 0; font-size: 14px; color: #1e293b;">🗂️ 云端文件管理</h4>
                <span class="r2-objects-sub">
                  {{ r2Batches.length }} 批 · {{ r2Objects.length }} 文件 · {{ r2TotalSizeFormatted }}
                </span>
              </div>
              <div class="r2-objects-toolbar-actions">
                <input
                  v-model.trim="r2SearchQuery"
                  type="text"
                  placeholder="搜索批次或文件名"
                  class="remote-sync-input r2-search-input"
                />
                <div class="r2-objects-btns-row">
                  <div class="r2-view-switch">
                    <button
                      type="button"
                      class="btn btn-sm"
                      :class="r2ViewMode === 'batch' ? 'primary' : 'ghost'"
                      @click="r2ViewMode = 'batch'"
                    >
                      📦 批次
                    </button>
                    <button
                      type="button"
                      class="btn btn-sm"
                      :class="r2ViewMode === 'flat' ? 'primary' : 'ghost'"
                      @click="r2ViewMode = 'flat'"
                    >
                      📄 列表
                    </button>
                  </div>
                  <button
                    class="btn ghost btn-sm"
                    type="button"
                    :disabled="r2ObjectsLoading"
                    @click="loadR2Objects"
                  >
                    🔄 刷新
                  </button>
                </div>
              </div>
            </div>

            <div v-if="r2ObjectsLoading" class="panel-state">加载中…</div>
            <div v-else-if="r2ObjectsError" class="panel-state" style="color: #b91c1c;">
              {{ r2ObjectsError }}
            </div>
            <div v-else-if="!r2Objects.length" class="panel-state">
              暂无云端备份，请先配置 R2 并点击上方「🚀 立即上传备份」。
            </div>

            <!-- 按备份批次分组视图 -->
            <template v-else-if="r2ViewMode === 'batch'">
              <div v-if="!filteredR2Batches.length" class="panel-state">无匹配批次</div>
              <div v-else class="r2-batch-list">
                <div v-for="batch in filteredR2Batches" :key="batch.batch_id" class="r2-batch-card">
                  <div class="r2-batch-header">
                    <div class="r2-batch-title-wrap">
                      <span class="r2-batch-title">🕒 {{ batch.batch_label }}</span>
                      <span class="r2-batch-pill">{{ batch.file_count }} 文件 · {{ batch.total_size_h }}</span>
                      <span v-if="batch.has_database" class="r2-batch-pill is-db">数据库</span>
                      <span v-if="batch.has_backend_data" class="r2-batch-pill is-data">业务数据</span>
                    </div>
                    <div class="r2-batch-actions">
                      <button
                        v-if="batch.has_database"
                        class="btn primary btn-sm"
                        type="button"
                        :disabled="r2Pulling"
                        @click="handleRestoreFromR2Batch(batch)"
                      >
                        {{ r2Pulling && r2PullTargetKey === getBatchDatabaseFile(batch)?.key ? '拉取中...' : '🔄 恢复数据库' }}
                      </button>
                      <button
                        v-if="batch.manifest_key"
                        class="btn ghost btn-sm"
                        type="button"
                        @click="openR2ManifestModal(batch.manifest_key)"
                      >
                        📋 清单
                      </button>
                      <button
                        class="btn danger btn-sm"
                        type="button"
                        :disabled="r2DeletingBatchId === batch.batch_id"
                        @click="handleDeleteR2Batch(batch)"
                      >
                        {{ r2DeletingBatchId === batch.batch_id ? '删除中...' : '🗑️ 删除整批' }}
                      </button>
                    </div>
                  </div>

                  <div class="r2-batch-files">
                    <div v-for="f in batch.files" :key="f.key" class="r2-batch-file-row">
                      <div class="r2-batch-file-info">
                        <span class="r2-file-kind-tag" :class="`is-${f.kind}`">{{ formatR2FileKindLabel(f.kind) }}</span>
                        <span class="r2-batch-file-name" :title="f.key">{{ f.filename }}</span>
                      </div>
                      <div class="r2-batch-file-meta">
                        <div class="r2-batch-file-nums">
                          <span class="r2-batch-file-size">{{ f.size_h }}</span>
                          <span class="r2-batch-file-time" :title="f.last_modified_utc ? `UTC: ${f.last_modified_utc}` : ''">{{ f.last_modified }}</span>
                        </div>
                        <div class="r2-batch-file-btns">
                          <button
                            v-if="f.kind === 'database'"
                            class="btn primary btn-sm"
                            type="button"
                            style="padding: 2px 10px; height: 26px; font-size: 12px;"
                            :disabled="r2Pulling"
                            @click="handleStartR2PullRestore(f.key, batch.manifest_key)"
                          >
                            {{ r2Pulling && r2PullTargetKey === f.key ? '拉取中...' : '🔄 恢复' }}
                          </button>
                          <button
                            class="btn ghost btn-sm"
                            type="button"
                            style="padding: 2px 10px; height: 26px; font-size: 12px;"
                            @click="handleDownloadR2Object(f.key)"
                          >
                            💻 下载
                          </button>
                          <button
                            v-if="f.kind === 'manifest'"
                            class="btn ghost btn-sm"
                            type="button"
                            style="padding: 2px 8px; height: 26px; font-size: 12px;"
                            @click="openR2ManifestModal(f.key)"
                          >
                            👁️
                          </button>
                          <button
                            class="btn danger btn-sm"
                            type="button"
                            style="padding: 2px 8px; height: 26px; font-size: 12px;"
                            :disabled="r2DeletingKey === f.key"
                            @click="handleDeleteR2Object(f.key)"
                          >
                            {{ r2DeletingKey === f.key ? '...' : '🗑️' }}
                          </button>
                        </div>
                      </div>
                    </div>
                  </div>
                </div>
              </div>
            </template>

            <!-- 平铺文件列表视图 -->
            <template v-else>
              <div v-if="!filteredR2Objects.length" class="panel-state">无匹配文件</div>
              <template v-else>
                <div class="table-wrap desktop-only-table" style="max-height: 460px; overflow-y: auto; overflow-x: auto; border: 1px solid #cbd5e1; border-radius: 6px; background: #fff;">
                  <table class="db-backup-table" style="width: 100%; min-width: 640px; border-collapse: collapse; font-size: 13px;">
                    <thead>
                      <tr style="background: #f8fafc; border-bottom: 2px solid #cbd5e1; position: sticky; top: 0; z-index: 5;">
                        <th style="text-align: left; padding: 10px 14px; color: #475569; font-weight: 600;">对象 Key</th>
                        <th style="text-align: right; padding: 10px 14px; color: #475569; font-weight: 600; width: 100px;">大小</th>
                        <th style="text-align: left; padding: 10px 14px; color: #475569; font-weight: 600; width: 185px;">修改时间 (北京时间)</th>
                        <th style="text-align: center; padding: 10px 14px; color: #475569; font-weight: 600; width: 230px;">操作</th>
                      </tr>
                    </thead>
                    <tbody>
                      <tr v-for="obj in filteredR2Objects" :key="obj.key" style="border-bottom: 1px solid #e2e8f0;">
                        <td style="padding: 10px 14px; font-weight: 500; color: #0f172a; word-break: break-all;">
                          {{ obj.key }}
                        </td>
                        <td style="padding: 10px 14px; text-align: right; color: #334155; white-space: nowrap;">
                          {{ obj.size_h }}
                        </td>
                        <td style="padding: 10px 14px; color: #64748b; white-space: nowrap;" :title="obj.last_modified_utc ? `UTC: ${obj.last_modified_utc}` : ''">
                          {{ obj.last_modified }}
                        </td>
                        <td style="padding: 10px 14px; text-align: center;">
                          <div style="display: flex; gap: 6px; justify-content: center; align-items: center; white-space: nowrap;">
                            <button
                              v-if="isR2DatabaseObject(obj.key)"
                              class="btn primary btn-sm"
                              type="button"
                              style="padding: 2px 8px; height: 26px; font-size: 12px;"
                              :disabled="r2Pulling"
                              @click="handleStartR2PullRestore(obj.key)"
                            >
                              {{ r2Pulling && r2PullTargetKey === obj.key ? '拉取中...' : '🔄 恢复' }}
                            </button>
                            <button
                              class="btn ghost btn-sm"
                              type="button"
                              style="padding: 2px 8px; height: 26px; font-size: 12px;"
                              @click="handleDownloadR2Object(obj.key)"
                            >
                              💻 下载
                            </button>
                            <button
                              v-if="obj.key.endsWith('/manifest.json') || obj.key === 'manifest.json'"
                              class="btn ghost btn-sm"
                              type="button"
                              style="padding: 2px 8px; height: 26px; font-size: 12px;"
                              @click="openR2ManifestModal(obj.key)"
                            >
                              📋 清单
                            </button>
                            <button
                              class="btn danger btn-sm"
                              type="button"
                              style="padding: 2px 8px; height: 26px; font-size: 12px;"
                              :disabled="r2DeletingKey === obj.key"
                              @click="handleDeleteR2Object(obj.key)"
                            >
                              {{ r2DeletingKey === obj.key ? '...' : '🗑️' }}
                            </button>
                          </div>
                        </td>
                      </tr>
                    </tbody>
                  </table>
                </div>

                <!-- 手机窄屏平铺文件卡片流 -->
                <div class="r2-flat-mobile-cards mobile-only-cards">
                  <div v-for="obj in filteredR2Objects" :key="`m-r2-${obj.key}`" class="r2-flat-mobile-card">
                    <div class="r2-flat-mobile-key">{{ obj.key }}</div>
                    <div class="r2-flat-mobile-meta">
                      <span>📦 {{ obj.size_h }}</span>
                      <span>🕒 {{ obj.last_modified }}</span>
                    </div>
                    <div class="r2-flat-mobile-actions">
                      <button
                        v-if="isR2DatabaseObject(obj.key)"
                        class="btn primary btn-sm"
                        type="button"
                        :disabled="r2Pulling"
                        @click="handleStartR2PullRestore(obj.key)"
                      >
                        {{ r2Pulling && r2PullTargetKey === obj.key ? '拉取中...' : '🔄 恢复' }}
                      </button>
                      <button class="btn ghost btn-sm" type="button" @click="handleDownloadR2Object(obj.key)">💻 下载</button>
                      <button
                        v-if="obj.key.endsWith('/manifest.json') || obj.key === 'manifest.json'"
                        class="btn ghost btn-sm"
                        type="button"
                        @click="openR2ManifestModal(obj.key)"
                      >
                        📋 清单
                      </button>
                      <button
                        class="btn danger btn-sm"
                        type="button"
                        :disabled="r2DeletingKey === obj.key"
                        @click="handleDeleteR2Object(obj.key)"
                      >
                        {{ r2DeletingKey === obj.key ? '...' : '🗑️ 删除' }}
                      </button>
                    </div>
                  </div>
                </div>
              </template>
            </template>
          </div>
        </section>

        <!-- 数据库备份与恢复 Tab -->
        <section v-else-if="activeTab === 'db_backup'" class="content-block db-backup-block">
          <div class="db-backup-hero-card">
            <div class="db-backup-hero-head">
              <div class="db-backup-hero-info">
                <h3 class="db-backup-hero-title">
                  <span>💾 数据库全量备份与按选高级还原中心</span>
                  <span class="db-backup-badge">PostgreSQL Custom Dump</span>
                </h3>
                <p class="db-backup-dir-line">
                  默认备份目录：<code class="db-backup-dir-code">{{ backupDirInfo || 'phoenix\\backend_data\\shared\\db_backup' }}</code>
                </p>
              </div>
              <div class="db-backup-hero-actions">
                <button
                  class="btn primary db-backup-create-btn"
                  type="button"
                  :disabled="backupCreating || backupListLoading"
                  @click="handleCreateBackup"
                >
                  <span>{{ backupCreating ? '⏳ 正在全量导出中...' : '⚡ 立即创建备份 (.dump)' }}</span>
                </button>
                
                <button
                  class="btn ghost db-backup-upload-btn"
                  type="button"
                  :disabled="backupUploading"
                  @click="triggerBackupUpload"
                >
                  <span>{{ backupUploading ? '正在上传...' : '📤 上传本地备份包' }}</span>
                </button>
                <input
                  ref="backupUploadInputRef"
                  type="file"
                  accept=".dump,.sql,.gz,.tar"
                  style="display: none;"
                  @change="handleBackupFileUpload"
                />
                
                <button
                  class="btn ghost db-backup-refresh-btn"
                  type="button"
                  @click="loadBackupList"
                >
                  🔄 刷新
                </button>
              </div>
            </div>

            <div class="db-backup-stats-bar">
              <span>📦 备份存档数量：<strong>{{ backupList.length }} 个文件</strong></span>
              <span>💾 已占用存储：<strong>{{ totalBackupSizeFormatted }}</strong></span>
              <span>🛠️ 导出命令工具：<code>pg_dump -Fc (Custom Format)</code></span>
            </div>
          </div>

          <!-- 🌐 远程生产环境数据直连与一键同步专区 -->
          <div class="remote-sync-card">
            <div class="remote-sync-head">
              <div class="remote-sync-info">
                <h3 class="remote-sync-title">
                  <span>🌐 远程生产环境数据直连与一键同步中心</span>
                  <span class="db-backup-badge">Live Production Sync</span>
                </h3>
                <p class="remote-sync-desc">
                  直连生产服务器（<code class="remote-sync-url-code">{{ remoteSyncForm.remote_url }}</code>），一键秒级拉取最新生产数据库快照并支持快速全量同步至本地开发环境。
                </p>
              </div>

              <!-- 快捷主操作按钮组 -->
              <div class="remote-sync-actions">
                <button
                  class="btn primary remote-sync-hero-btn"
                  type="button"
                  :disabled="remotePulling || remoteTesting"
                  @click="handlePullLatestRemoteBackup(true)"
                  title="先命令生产环境立即执行一次 pg_dump 生成最新快照，然后拉取到本地"
                >
                  <span>{{ remotePulling ? '⏳ 正在执行快照并拉取...' : '⚡ 即时快照并拉取' }}</span>
                  <span v-if="!remotePulling" class="remote-sync-rec-tag">常用</span>
                </button>

                <button
                  class="btn ghost remote-sync-latest-btn"
                  type="button"
                  :disabled="remotePulling || remoteTesting"
                  @click="handlePullLatestRemoteBackup(false)"
                  title="自动从生产环境下载最新的 .dump 备份文件至本地"
                >
                  <span>{{ remotePulling ? '⏳ 拉取中...' : '🚀 一键拉取最新已有备份' }}</span>
                </button>

                <button
                  class="btn ghost remote-sync-secondary-btn"
                  type="button"
                  :disabled="remoteTesting || remotePulling"
                  @click="openRemoteBackupsListModal"
                  title="查看生产环境上的所有备份存档历史"
                >
                  <span>📋 浏览生产存档</span>
                </button>

                <button
                  class="btn ghost remote-sync-config-btn"
                  type="button"
                  @click="showRemoteConfigDrawer = !showRemoteConfigDrawer"
                  title="查看或修改生产环境连接配置与账号密码"
                >
                  <span>⚙️ 生产连接设置 {{ showRemoteConfigDrawer ? '▲' : '▼' }}</span>
                </button>
              </div>
            </div>

            <!-- 折叠配置面板 (点击“生产连接设置”展开) -->
            <div v-if="showRemoteConfigDrawer" class="remote-sync-drawer">
              <div class="remote-sync-drawer-head">
                <span>🛠️ 生产环境连接参数设定</span>
                <span class="remote-sync-drawer-hint">保存在本地开发环境 <code>backend_data/shared/remote_sync_config.json</code></span>
              </div>
              <div class="remote-sync-form-grid">
                <div>
                  <label class="remote-sync-label">生产服务器域名/IP地址:</label>
                  <input
                    v-model="remoteSyncForm.remote_url"
                    type="text"
                    placeholder="https://platform.smartview.top"
                    class="remote-sync-input"
                  />
                </div>
                <div>
                  <label class="remote-sync-label">生产管理员账号 (Username):</label>
                  <input
                    v-model="remoteSyncForm.username"
                    type="text"
                    placeholder="ww870411"
                    class="remote-sync-input"
                  />
                </div>
                <div>
                  <label class="remote-sync-label">生产管理员密码 (Password):</label>
                  <input
                    v-model="remoteSyncForm.password"
                    type="password"
                    :placeholder="remoteSyncForm.has_password ? '已保存密码（留空保持不变）' : '请输入密码'"
                    class="remote-sync-input"
                  />
                </div>
                <div>
                  <label class="remote-sync-label">或直接填入访问令牌 (Bearer Token, 可选):</label>
                  <input
                    v-model="remoteSyncForm.token"
                    type="password"
                    :placeholder="remoteSyncForm.token_masked || '可选填入已有的 JWT Token'"
                    class="remote-sync-input"
                  />
                </div>
              </div>

              <div class="remote-sync-drawer-footer">
                <div class="remote-sync-checks">
                  <label class="remote-sync-check-item">
                    <input type="checkbox" v-model="remoteSyncForm.auto_create_before_pull" />
                    <span>默认拉取前先命令生产环境生成最新即时备份</span>
                  </label>
                  <label class="remote-sync-check-item is-highlight" title="检测到经过 CloudFront 等 CDN 且响应头含 X-Served-By 源站时，自动切换直连源站绕开限速">
                    <input type="checkbox" v-model="remoteSyncForm.prefer_direct_origin" />
                    <span>⚡ 自动探测并直连源站加速（绕开 CDN 限速）</span>
                  </label>
                </div>

                <div class="remote-sync-drawer-btns">
                  <button
                    class="btn ghost btn-sm"
                    type="button"
                    :disabled="remoteTesting"
                    @click="handleTestRemoteConnection"
                  >
                    <span>{{ remoteTesting ? '⏳ 正在测试连通性...' : '📡 测试连通性' }}</span>
                  </button>
                  <button
                    class="btn primary btn-sm"
                    type="button"
                    :disabled="remoteSavingConfig"
                    @click="handleSaveRemoteSyncConfig"
                  >
                    <span>{{ remoteSavingConfig ? '正在保存...' : '💾 保存配置' }}</span>
                  </button>
                </div>
              </div>
            </div>

            <!-- 同步状态提示信息 -->
            <div v-if="remoteSyncStatusMsg" class="remote-sync-status-msg" :class="remoteSyncStatusType === 'error' ? 'is-error' : 'is-ok'">
              <span>{{ remoteSyncStatusMsg }}</span>
              <button type="button" class="remote-sync-status-close" @click="remoteSyncStatusMsg = ''">✕</button>
            </div>
          </div>

          <!-- 备份列表表格 -->
          <div class="inner-card db-backup-list-card">
            <div class="section-header" style="display: flex; justify-content: space-between; align-items: center; margin-bottom: 12px;">
              <h4 style="margin: 0; font-size: 14px; color: #1e293b;">📋 历史备份存档列表</h4>
            </div>

            <div v-if="backupListLoading" class="panel-state">正在加载备份列表…</div>
            <div v-else-if="!backupList.length" class="panel-state">备份目录中暂无任何备份文件。点击右上角“⚡ 立即创建备份”即可生成！</div>
            <template v-else>
              <div class="table-wrap db-backup-table-wrap desktop-only-table" style="max-height: 520px; overflow-y: auto; overflow-x: auto; border: 1px solid #cbd5e1; border-radius: 6px; background: #fff;">
                <table class="db-backup-table" style="width: 100%; min-width: 620px; border-collapse: collapse; font-size: 13px;">
                  <thead>
                    <tr style="background: #f8fafc; border-bottom: 2px solid #cbd5e1; position: sticky; top: 0; z-index: 5;">
                      <th style="text-align: left; padding: 12px 16px; color: #475569; font-weight: 600; min-width: 200px;">备份文件名</th>
                      <th style="text-align: left; padding: 12px 16px; color: #475569; font-weight: 600; min-width: 110px;">格式类型</th>
                      <th style="text-align: right; padding: 12px 16px; color: #475569; font-weight: 600; min-width: 80px;">文件大小</th>
                      <th style="text-align: left; padding: 12px 16px; color: #475569; font-weight: 600; min-width: 140px;">生成时间</th>
                      <th style="text-align: center; padding: 12px 16px; color: #475569; font-weight: 600; min-width: 160px;">操作选项</th>
                    </tr>
                  </thead>
                  <tbody>
                    <tr v-for="b in backupList" :key="b.filename" style="border-bottom: 1px solid #e2e8f0; transition: background 0.2s;" onmouseover="this.style.background='#f8fafc'" onmouseout="this.style.background='transparent'">
                      <td style="padding: 12px 16px; font-weight: 600; color: #0f172a; overflow: hidden; text-overflow: ellipsis; white-space: nowrap;" :title="b.filename">
                        <span style="margin-right: 6px;">📄</span>
                        <span>{{ b.filename }}</span>
                      </td>
                      <td style="padding: 12px 16px; vertical-align: middle;">
                        <span v-if="b.format === 'custom'" style="background: #0284c7; color: #fff; padding: 2px 8px; border-radius: 4px; font-size: 11px; font-weight: 600; display: inline-block;">Custom (.dump)</span>
                        <span v-else style="background: #64748b; color: #fff; padding: 2px 8px; border-radius: 4px; font-size: 11px; font-weight: 600; display: inline-block;">Plain (.sql)</span>
                      </td>
                      <td style="padding: 12px 16px; text-align: right; font-weight: 500; color: #334155; vertical-align: middle;">{{ b.file_size_h }}</td>
                      <td style="padding: 12px 16px; color: #64748b; vertical-align: middle; white-space: nowrap;">{{ b.created_at }}</td>
                      <td style="padding: 12px 16px; text-align: center; vertical-align: middle;">
                        <div style="display: flex; gap: 6px; justify-content: center; align-items: center; white-space: nowrap;">
                          <button class="btn ghost btn-sm" type="button" style="padding: 2px 8px; height: 26px; font-size: 12px;" title="下载到本地" @click="handleDownloadBackup(b.filename)">
                            📥 下载
                          </button>
                          <button class="btn primary btn-sm" type="button" style="padding: 2px 8px; height: 26px; font-size: 12px;" title="高级恢复控制" @click="openRestoreModal(b)">
                            🔄 恢复...
                          </button>
                          <button class="btn danger btn-sm" type="button" style="padding: 2px 6px; height: 26px; font-size: 12px;" title="删除备份" @click="handleDeleteBackup(b.filename)">
                            🗑️
                          </button>
                        </div>
                      </td>
                    </tr>
                  </tbody>
                </table>
              </div>

              <!-- 手机窄屏备份存档卡片流 -->
              <div class="db-backup-mobile-cards mobile-only-cards">
                <div v-for="b in backupList" :key="`m-bak-${b.filename}`" class="db-backup-mobile-card">
                  <div class="db-backup-mobile-top">
                    <span class="db-backup-mobile-name">📄 {{ b.filename }}</span>
                    <span class="db-backup-fmt-pill" :class="b.format === 'custom' ? 'is-custom' : 'is-plain'">
                      {{ b.format === 'custom' ? 'Custom (.dump)' : 'Plain (.sql)' }}
                    </span>
                  </div>
                  <div class="db-backup-mobile-meta">
                    <span>📦 {{ b.file_size_h }}</span>
                    <span>🕒 {{ b.created_at }}</span>
                  </div>
                  <div class="db-backup-mobile-actions">
                    <button class="btn ghost btn-sm" type="button" @click="handleDownloadBackup(b.filename)">📥 下载</button>
                    <button class="btn primary btn-sm" type="button" @click="openRestoreModal(b)">🔄 恢复</button>
                    <button class="btn danger btn-sm" type="button" @click="handleDeleteBackup(b.filename)">🗑️ 删除</button>
                  </div>
                </div>
              </div>
            </template>
          </div>
        </section>

        <!-- R2 批次清单预览弹窗 -->
        <Teleport to="body">
          <div v-if="r2ManifestModalVisible" class="dialog-mask" role="presentation" @click.self="r2ManifestModalVisible = false">
            <div class="dialog-card restore-config-modal" style="max-width: 640px; text-align: left;">
              <header class="dialog-header" style="background: #f8fafc; border-bottom: 1px solid #cbd5e1; padding: 14px 20px;">
                <div class="modal-header-text">
                  <h3 style="margin: 0; font-size: 15px; color: #0f172a;">📋 R2 云端备份批次清单</h3>
                  <p style="margin: 4px 0 0; font-size: 12px; color: #64748b; word-break: break-all;">{{ r2ManifestKey }}</p>
                </div>
                <button class="close-btn" type="button" @click="r2ManifestModalVisible = false">×</button>
              </header>
              <main class="dialog-body" style="padding: 16px 20px; max-height: 70vh; overflow-y: auto;">
                <div v-if="r2ManifestLoading" class="panel-state">正在读取清单内容…</div>
                <div v-else-if="r2ManifestError" class="panel-state" style="color: #b91c1c;">{{ r2ManifestError }}</div>
                <div v-else-if="r2ManifestData" class="r2-manifest-detail">
                  <div class="r2-manifest-grid">
                    <div><span>创建时间：</span><strong>{{ r2ManifestData.created_at || '-' }}</strong></div>
                    <div><span>操作账号：</span><strong>{{ r2ManifestData.operator || '-' }}</strong></div>
                    <div><span>服务器主机：</span><strong>{{ r2ManifestData.hostname || '-' }}</strong></div>
                    <div><span>备份总大小：</span><strong>{{ r2ManifestData.total_size_h || '-' }}</strong></div>
                    <div style="grid-column: 1 / -1;"><span>备注说明：</span><strong>{{ r2ManifestData.note || '无' }}</strong></div>
                  </div>
                  <div v-if="r2ManifestData.database" class="r2-manifest-block">
                    <div class="r2-manifest-block-title">🗄️ 数据库快照</div>
                    <div>文件名：<code>{{ r2ManifestData.database.filename }}</code>（{{ r2ManifestData.database.size_h }}）</div>
                    <div style="word-break: break-all; font-size: 12px; color: #64748b;">SHA-256：{{ r2ManifestData.database.sha256 }}</div>
                  </div>
                  <div v-if="r2ManifestData.backend_data" class="r2-manifest-block">
                    <div class="r2-manifest-block-title">📦 backend_data 业务目录压缩包</div>
                    <div>文件名：<code>{{ r2ManifestData.backend_data.filename }}</code>（共 {{ r2ManifestData.backend_data.file_count }} 个文件，压缩后 {{ r2ManifestData.backend_data.size_h }}）</div>
                    <div style="word-break: break-all; font-size: 12px; color: #64748b;">SHA-256：{{ r2ManifestData.backend_data.sha256 }}</div>
                  </div>
                </div>
              </main>
              <footer class="dialog-footer" style="padding: 12px 20px; border-top: 1px solid #e2e8f0; display: flex; justify-content: flex-end; gap: 8px;">
                <button class="btn ghost btn-sm" type="button" @click="handleDownloadR2Object(r2ManifestKey)">💻 下载 manifest.json</button>
                <button class="btn primary btn-sm" type="button" @click="r2ManifestModalVisible = false">关闭</button>
              </footer>
            </div>
          </div>
        </Teleport>

        <!-- 高级数据库恢复配置 Modal (使用 Teleport 脱离父节点全局置顶浮动) -->
        <Teleport to="body">
          <div v-if="restoreModalVisible" class="dialog-mask" role="presentation" @click.self="restoreModalVisible = false">
            <div class="dialog-card restore-config-modal" style="max-width: 680px; text-align: left;">
              <header class="dialog-header" style="background: #f8fafc; border-bottom: 1px solid #cbd5e1; padding: 14px 20px;">
                <div class="modal-header-text">
                  <h3 style="margin: 0; font-size: 15px; color: #0f172a;">🔄 高级数据库还原配置控制台</h3>
                  <p style="margin: 4px 0 0; font-size: 12px; color: #64748b; word-break: break-all;">
                    源备份文件：<strong style="color: #0284c7;">{{ restoreTargetFilename }}</strong>
                  </p>
                </div>
                <button class="close-btn" type="button" @click="restoreModalVisible = false">×</button>
              </header>

              <main class="dialog-body restore-config-body">
                <!-- 恢复模式 -->
                <div class="restore-section-block">
                  <label class="restore-section-label">1. 选择还原模式 (Restore Mode)</label>
                  <div class="restore-mode-group">
                    <label class="restore-radio-option">
                      <input type="radio" value="full" v-model="restoreForm.restore_mode" />
                      <span>🟢 全量还原 (结构与数据)</span>
                    </label>
                    <label class="restore-radio-option">
                      <input type="radio" value="schema_only" v-model="restoreForm.restore_mode" />
                      <span>🔵 仅恢复表结构 (Schema Only)</span>
                    </label>
                    <label class="restore-radio-option">
                      <input type="radio" value="data_only" v-model="restoreForm.restore_mode" />
                      <span>🟠 仅恢复数据记录 (Data Only)</span>
                    </label>
                  </div>
                </div>

                <!-- 清理选项 -->
                <div class="restore-clean-box">
                  <label class="restore-clean-label">
                    <input type="checkbox" v-model="restoreForm.clean_first" />
                    <span>还原前自动清理删除现有同名对象 (--clean --if-exists)</span>
                  </label>
                </div>

                <!-- Schema 与 表解析结果高级筛选 -->
                <div class="restore-section-block">
                  <div class="restore-section-top">
                    <label class="restore-section-label">2. 选择指定的模式 (Schema) 或表 (Table)</label>
                    <span v-if="inspectLoading" style="font-size: 12px; color: #0284c7;">正在深入解析备份包...</span>
                  </div>
                  <div class="restore-tip-banner">
                    💡 <strong>快捷勾选逻辑</strong>：勾选顶部的 Schema 将自动联动批量选中其下属的所有数据表；恢复范围<strong>100% 仅由下方的被勾选数据表列表决定</strong>。
                  </div>

                  <div v-if="inspectResult && inspectResult.is_custom_dump" class="restore-toc-box">
                    <div v-if="inspectResult.schemas && inspectResult.schemas.length > 0" style="margin-bottom: 12px;">
                      <span style="font-size: 12px; color: #64748b; font-weight: 600; display: block; margin-bottom: 6px;">按 Schema 快捷联动勾选：</span>
                      <div style="display: flex; gap: 12px; flex-wrap: wrap;">
                        <label v-for="sch in inspectResult.schemas" :key="sch" style="display: flex; align-items: center; gap: 4px; font-size: 12px; cursor: pointer;">
                          <input type="checkbox" :checked="isSchemaChecked(sch)" @change="handleToggleSchema(sch)" />
                          <code>{{ sch }}</code>
                        </label>
                      </div>
                    </div>

                    <div>
                      <div class="restore-tables-head">
                        <span style="font-size: 12px; color: #64748b; font-weight: 600;">
                          数据表恢复选择清单 (已默认全选，已勾选 <strong style="color: #0284c7;">{{ restoreForm.selected_tables.length }} / {{ (inspectResult.tables || []).length }}</strong> 张表)：
                        </span>
                        <div style="font-size: 11px; display: flex; gap: 8px; flex-shrink: 0;">
                          <button type="button" style="color: #0284c7; background: none; border: none; cursor: pointer;" @click="selectAllInspectTables">全选</button>
                          <button type="button" style="color: #64748b; background: none; border: none; cursor: pointer;" @click="restoreForm.selected_tables = []; restoreForm.selected_schemas = [];">清空</button>
                        </div>
                      </div>
                      
                      <div class="restore-tables-grid">
                        <label v-for="t in inspectResult.tables" :key="t.full_name" class="restore-table-item">
                          <input type="checkbox" :value="t.full_name" v-model="restoreForm.selected_tables" />
                          <span>{{ t.full_name }}</span>
                        </label>
                      </div>
                    </div>
                  </div>

                  <div v-else style="font-size: 12px; color: #64748b; background: #f8fafc; padding: 10px; border-radius: 4px; border: 1px solid #e2e8f0;">
                    该备份为纯文本 SQL 或未解析出定制 TOC，将默认执行全量 SQL 导入。
                  </div>
                </div>
              </main>

              <footer class="dialog-footer restore-modal-footer">
                <button class="btn ghost" type="button" @click="restoreModalVisible = false">取消</button>
                <button class="btn primary" type="button" :disabled="restoreStarting" @click="handleExecuteRestore">
                  🚀 开始数据库还原
                </button>
              </footer>
            </div>
          </div>

          <!-- 专业控制台日志打字机 Modal -->
          <div v-if="restoreJobModalVisible" class="dialog-mask" role="presentation" @click.self="closeRestoreJobModal">
            <div class="dialog-card restore-job-modal" style="max-width: 760px; background: #0f172a; color: #f8fafc; text-align: left; border: 1px solid #334155;">
              <header class="dialog-header dark-modal-header">
                <div class="modal-header-text">
                  <h3 class="dark-modal-title">
                    <span>💻 PostgreSQL 数据库还原实时控制台终端</span>
                    <span v-if="restoreJobStatus === 'running'" style="font-size: 11px; background: #eab308; color: #000; padding: 1px 6px; border-radius: 4px; font-weight: bold;">正在恢复中...</span>
                    <span v-else-if="restoreJobStatus === 'completed'" style="font-size: 11px; background: #22c55e; color: #fff; padding: 1px 6px; border-radius: 4px; font-weight: bold;">恢复已成功完成</span>
                    <span v-else style="font-size: 11px; background: #ef4444; color: #fff; padding: 1px 6px; border-radius: 4px; font-weight: bold;">异常失败</span>
                  </h3>
                </div>
                <button class="close-btn" type="button" style="color: #94a3b8;" @click="closeRestoreJobModal">×</button>
              </header>

              <main class="dark-modal-body">
                <div ref="terminalLogBoxRef" class="dark-terminal-log-box">
                  <div v-for="(log, idx) in restoreJobLogs" :key="idx" style="white-space: pre-wrap; word-break: break-all;">
                    {{ log }}
                  </div>
                  <div v-if="restoreJobStatus === 'running'" style="color: #eab308; font-weight: bold; margin-top: 8px;">
                    ⏳ 进度执行中，正在接收 pg_restore 标准数据流...
                  </div>
                </div>
              </main>

              <footer class="dark-modal-footer">
                <span style="font-size: 12px; color: #94a3b8;">如恢复全量表，推荐完成后刷新页面加载最新数据。</span>
                <button class="btn primary" type="button" style="height: 32px; font-size: 12px; padding: 0 16px; border-radius: 4px;" @click="closeRestoreJobModal">
                  完成并关闭
                </button>
              </footer>
            </div>
          </div>

          <!-- 🌐 浏览远程生产环境备份存档 Modal -->
          <div v-if="remoteBackupsModalVisible" class="dialog-mask" role="presentation" @click.self="remoteBackupsModalVisible = false">
            <div class="dialog-card remote-backups-modal" style="max-width: 760px; text-align: left;">
              <header class="dialog-header remote-backups-header">
                <div class="modal-header-text">
                  <h3 class="remote-backups-title">
                    <span>🌐 远程生产环境历史备份存档列表</span>
                    <span class="remote-url-pill">{{ remoteSyncForm.remote_url }}</span>
                  </h3>
                  <p style="margin: 4px 0 0; font-size: 12px; color: #075985;">
                    点击对应备份项右侧的“📥 拉取到本地”，即可直接将该历史备份流式下载至本地开发环境。
                  </p>
                </div>
                <button class="close-btn" type="button" @click="remoteBackupsModalVisible = false">×</button>
              </header>

              <main class="dialog-body remote-backups-body">
                <div v-if="remoteBackupsLoading" class="panel-state">正在连接远程生产服务器读取备份列表…</div>
                <div v-else-if="!remoteBackupsList.length" class="panel-state">远程生产环境当前无任何备份文件。</div>
                <template v-else>
                  <div class="desktop-only-table" style="border: 1px solid #cbd5e1; border-radius: 6px; overflow: hidden; background: #fff;">
                    <table style="width: 100%; border-collapse: collapse; font-size: 12.5px;">
                      <thead style="background: #f8fafc; border-bottom: 2px solid #cbd5e1;">
                        <tr>
                          <th style="padding: 10px 14px; text-align: left; color: #475569; font-weight: 600;">备份文件名</th>
                          <th style="padding: 10px 14px; text-align: right; color: #475569; font-weight: 600;">文件大小</th>
                          <th style="padding: 10px 14px; text-align: left; color: #475569; font-weight: 600;">生成时间</th>
                          <th style="padding: 10px 14px; text-align: center; color: #475569; font-weight: 600;">操作</th>
                        </tr>
                      </thead>
                      <tbody>
                        <tr v-for="rb in remoteBackupsList" :key="rb.filename" style="border-bottom: 1px solid #e2e8f0;" onmouseover="this.style.background='#f8fafc'" onmouseout="this.style.background='transparent'">
                          <td style="padding: 10px 14px; font-weight: 600; color: #0f172a;" :title="rb.filename">
                            <span style="margin-right: 4px;">📄</span>
                            <span>{{ rb.filename }}</span>
                          </td>
                          <td style="padding: 10px 14px; text-align: right; color: #334155; font-weight: 500;">{{ rb.file_size_h }}</td>
                          <td style="padding: 10px 14px; color: #64748b; white-space: nowrap;">{{ rb.created_at }}</td>
                          <td style="padding: 10px 14px; text-align: center; white-space: nowrap;">
                            <button
                              class="btn primary btn-sm"
                              type="button"
                              :disabled="remotePulling"
                              style="padding: 3px 12px; height: 26px; font-size: 12px; border-radius: 4px;"
                              @click="handlePullSpecificRemoteBackup(rb.filename)"
                            >
                              <span>{{ remotePullingTarget === rb.filename ? '⏳ 正在拉取...' : '📥 拉取到本地' }}</span>
                            </button>
                          </td>
                        </tr>
                      </tbody>
                    </table>
                  </div>

                  <!-- 手机窄屏远程存档卡片 -->
                  <div class="remote-backups-mobile-cards mobile-only-cards">
                    <div v-for="rb in remoteBackupsList" :key="`m-rb-${rb.filename}`" class="remote-backup-mobile-card">
                      <div class="remote-backup-mobile-name">📄 {{ rb.filename }}</div>
                      <div class="db-backup-mobile-meta">
                        <span>📦 {{ rb.file_size_h }}</span>
                        <span>🕒 {{ rb.created_at }}</span>
                      </div>
                      <button
                        class="btn primary btn-sm remote-backup-pull-btn"
                        type="button"
                        :disabled="remotePulling"
                        @click="handlePullSpecificRemoteBackup(rb.filename)"
                      >
                        <span>{{ remotePullingTarget === rb.filename ? '⏳ 正在拉取...' : '📥 拉取到本地' }}</span>
                      </button>
                    </div>
                  </div>
                </template>
              </main>

              <footer class="remote-backups-footer">
                <span style="font-size: 12px; color: #64748b;">共有 {{ remoteBackupsList.length }} 个远程备份存档</span>
                <button class="btn ghost btn-sm" type="button" style="height: 30px; padding: 0 16px;" @click="remoteBackupsModalVisible = false">关闭</button>
              </footer>
            </div>
          </div>

          <!-- 🚀 远程生产备份拉取实时进度与控制台日志 Modal -->
          <div v-if="remotePullJobModalVisible" class="dialog-mask" role="presentation" @click.self="remotePullJob.status !== 'running' && closeRemotePullJobModal()">
            <div class="dialog-card remote-pull-modal" style="max-width: 720px; background: #0f172a; color: #f8fafc; text-align: left; border: 1px solid #334155;">
              <header class="dialog-header dark-modal-header">
                <div class="modal-header-text">
                  <h3 class="dark-modal-title">
                    <span>⚡ 远程生产备份实时拉取监视器</span>
                    <span v-if="remotePullJob.status === 'running'" style="font-size: 11px; background: #0284c7; color: #fff; padding: 2px 8px; border-radius: 4px; font-weight: bold;">
                      {{ pullPhaseLabel(remotePullJob.phase) }}
                    </span>
                    <span v-else-if="remotePullJob.status === 'completed'" style="font-size: 11px; background: #22c55e; color: #fff; padding: 2px 8px; border-radius: 4px; font-weight: bold;">
                      ✅ 拉取并校验完成
                    </span>
                    <span v-else-if="remotePullJob.status === 'cancelled'" style="font-size: 11px; background: #64748b; color: #fff; padding: 2px 8px; border-radius: 4px; font-weight: bold;">
                      🛑 已取消
                    </span>
                    <span v-else style="font-size: 11px; background: #ef4444; color: #fff; padding: 2px 8px; border-radius: 4px; font-weight: bold;">
                      ❌ 异常失败
                    </span>
                  </h3>
                  <div style="margin-top: 4px; font-size: 12px; color: #94a3b8; word-break: break-all;">
                    目标文件：<code>{{ remotePullJob.remote_filename || '正在生成/解析...' }}</code>
                    <span v-if="remotePullJob.download_mode" style="margin-left: 10px; color: #38bdf8;">
                      {{ remotePullJob.download_mode === 'range_parallel' ? '🚀 Range 多路分片并发' : '📡 200 单流校验下载' }}
                    </span>
                  </div>
                </div>
                <button
                  class="close-btn"
                  type="button"
                  style="color: #94a3b8;"
                  :disabled="remotePullJob.status === 'running'"
                  @click="closeRemotePullJobModal"
                >×</button>
              </header>

              <main class="dark-modal-body">
                <!-- 进度条与速率指标 -->
                <div style="background: #1e293b; border: 1px solid #334155; border-radius: 8px; padding: 12px 14px; margin-bottom: 12px;">
                  <div style="display: flex; justify-content: space-between; align-items: baseline; flex-wrap: wrap; gap: 6px; margin-bottom: 6px; font-size: 12.5px;">
                    <span style="color: #e2e8f0; font-weight: 600;">{{ remotePullJob.message || '准备中...' }}</span>
                    <span style="color: #38bdf8; font-weight: 700; font-family: Consolas, monospace;">
                      {{ remotePullJob.percent !== null && remotePullJob.percent !== undefined ? `${remotePullJob.percent.toFixed(1)}%` : (remotePullJob.status === 'completed' ? '100%' : '准备中') }}
                    </span>
                  </div>
                  <div style="width: 100%; height: 10px; background: #020617; border-radius: 999px; overflow: hidden; border: 1px solid #334155;">
                    <div
                      :style="{
                        width: `${remotePullJob.status === 'completed' ? 100 : (remotePullJob.percent ?? 8)}%`,
                        height: '100%',
                        transition: 'width 0.25s ease',
                        background: remotePullJob.status === 'failed' ? '#ef4444' : (remotePullJob.status === 'completed' ? '#22c55e' : 'linear-gradient(90deg, #0284c7, #38bdf8)')
                      }"
                    ></div>
                  </div>
                  <div style="display: flex; justify-content: space-between; flex-wrap: wrap; gap: 8px; margin-top: 8px; font-size: 11.5px; color: #94a3b8; font-family: Consolas, monospace;">
                    <span>
                      已接收：{{ formatPullBytes(remotePullJob.downloaded_bytes) }}
                      <template v-if="remotePullJob.total_bytes"> / {{ formatPullBytes(remotePullJob.total_bytes) }}</template>
                    </span>
                    <span>速率：{{ formatPullSpeed(remotePullJob.speed_bps) }}</span>
                    <span>
                      尝试：第 {{ remotePullJob.attempt || 1 }}/{{ remotePullJob.max_attempts || 4 }} 次
                      <template v-if="remotePullJob.eta_seconds !== null && remotePullJob.eta_seconds !== undefined && remotePullJob.status === 'running'">
                        · 预计剩余 {{ formatPullEta(remotePullJob.eta_seconds) }}
                      </template>
                    </span>
                  </div>
                </div>

                <!-- 实时日志终端 -->
                <div ref="remotePullLogBoxRef" class="dark-terminal-log-box is-pull-log">
                  <div v-for="(log, idx) in (remotePullJob.logs || [])" :key="idx" style="white-space: pre-wrap; word-break: break-all;">
                    {{ log }}
                  </div>
                </div>
              </main>

              <footer class="dark-modal-footer">
                <span style="font-size: 12px; color: #94a3b8;">
                  {{ remotePullJob.status === 'running' ? '支持校验全部字节与 pg_restore 完整性，残缺文件绝不会落盘。' : (remotePullJob.finished_at ? `结束时间: ${remotePullJob.finished_at}` : '') }}
                </span>
                <div class="dark-modal-footer-btns">
                  <button
                    v-if="remotePullJob.status === 'running'"
                    class="btn ghost"
                    type="button"
                    style="height: 32px; font-size: 12px; padding: 0 14px; border-radius: 4px; color: #fca5a5; border-color: #7f1d1d;"
                    :disabled="remotePullCancelling"
                    @click="handleCancelRemotePullJob"
                  >
                    {{ remotePullCancelling ? '正在取消...' : '🛑 取消拉取' }}
                  </button>
                  <button
                    v-if="remotePullJob.status === 'completed' && remotePullJob.result?.filename"
                    class="btn primary"
                    type="button"
                    style="height: 32px; font-size: 12px; padding: 0 16px; border-radius: 4px; background: #16a34a; border-color: #16a34a;"
                    @click="openRestoreFromPullResult"
                  >
                    🚀 立即打开还原向导
                  </button>
                  <button
                    v-if="remotePullJob.status !== 'running'"
                    class="btn ghost"
                    type="button"
                    style="height: 32px; font-size: 12px; padding: 0 16px; border-radius: 4px; color: #e2e8f0; border-color: #475569;"
                    @click="closeRemotePullJobModal"
                  >
                    关闭
                  </button>
                </div>
              </footer>
            </div>
          </div>
        </Teleport>
      </section>
    </main>
    <AiChatWorkspace
      v-if="showChatBubble"
      title="管理助手"
      :query-mode-enabled="false"
      :send-chat="sendAdminFreeChat"
    />
    <AiAgentSettingsDialog
      v-model="aiSettingsDialogVisible"
      :can-manage="canManageAiSettings"
      :load-settings="loadAiSettingsPayload"
      :save-settings="saveAiSettingsPayload"
      :test-settings="testAiSettingsPayload"
    />
    <div
      v-if="dbCellEditor.visible"
      class="db-cell-editor-mask"
      role="presentation"
      @click.self="closeDbCellEditor"
    >
      <aside class="db-cell-editor-drawer" role="dialog" aria-modal="true" aria-labelledby="db-cell-editor-title">
        <header class="db-cell-editor-header">
          <div>
            <p class="db-cell-editor-kicker">第 {{ dbCellEditor.rowIndex + 1 }} 行</p>
            <h3 id="db-cell-editor-title">{{ dbCellEditor.columnName }}</h3>
            <div class="db-cell-editor-meta">
              <span>{{ dbCellEditor.dataType || 'unknown' }}</span>
              <span v-if="isDbPkColumn(dbCellEditor.columnName)" class="db-pk-tag">PK · 只读</span>
              <span v-if="isCurrentDbCellDirty" class="db-dirty-badge">已修改</span>
            </div>
          </div>
          <button class="close-btn" type="button" aria-label="关闭完整编辑" @click="closeDbCellEditor">×</button>
        </header>
        <main class="db-cell-editor-body">
          <label class="db-null-toggle" :class="{ disabled: isDbPkColumn(dbCellEditor.columnName) }">
            <input
              v-model="dbCellEditor.isNull"
              type="checkbox"
              :disabled="isDbPkColumn(dbCellEditor.columnName)"
            />
            <span>将该字段设为 NULL</span>
          </label>

          <label class="field db-full-editor-field">
            <span>修改值</span>
            <select
              v-if="isDbBooleanType(dbCellEditor.dataType) && !dbCellEditor.isNull"
              v-model="dbCellEditor.value"
              :disabled="isDbPkColumn(dbCellEditor.columnName)"
            >
              <option value="true">true</option>
              <option value="false">false</option>
            </select>
            <textarea
              v-else
              v-model="dbCellEditor.value"
              :disabled="dbCellEditor.isNull || isDbPkColumn(dbCellEditor.columnName)"
              :placeholder="dbCellEditor.isNull ? '保存后写入 NULL' : '输入完整字段值'"
              rows="14"
            />
          </label>

          <div v-if="isDbJsonType(dbCellEditor.dataType) && !dbCellEditor.isNull" class="db-json-actions">
            <button class="btn ghost db-compact-btn" type="button" @click="formatDbCellJson">格式化 JSON</button>
            <span>保存前会校验 JSON 语法。</span>
          </div>
          <p v-if="dbCellEditor.error" class="db-cell-editor-error">{{ dbCellEditor.error }}</p>

          <section class="db-original-value">
            <div class="db-original-value-head">
              <strong>数据库原值</strong>
              <span>{{ formatDbValueSummary(dbCellEditor.originalValue) }}</span>
            </div>
            <pre>{{ formatDbEditorValue(dbCellEditor.originalValue) }}</pre>
          </section>
        </main>
        <footer class="db-cell-editor-footer">
          <button
            class="btn ghost"
            type="button"
            :disabled="isDbPkColumn(dbCellEditor.columnName) || !isCurrentDbCellDirty"
            @click="resetCurrentDbCell"
          >
            恢复原值
          </button>
          <div class="inline-actions">
            <button class="btn ghost" type="button" @click="closeDbCellEditor">取消</button>
            <button
              class="btn primary"
              type="button"
              :disabled="isDbPkColumn(dbCellEditor.columnName)"
              @click="applyDbCellEditor"
            >
              应用到待保存修改
            </button>
          </div>
        </footer>
      </aside>
    </div>

    <!-- 生产环境历史日志迁移入库明细工作台弹窗 -->
    <div v-if="auditMigrationDialogVisible" class="audit-migration-modal">
      <div class="audit-migration-modal__mask" @click="!auditMigrating && (auditMigrationDialogVisible = false)"></div>
      <div class="audit-migration-modal__card">
        <header class="audit-migration-modal__header">
          <div class="modal-title-group">
            <h3 style="margin: 0; display: flex; align-items: center; gap: 8px;">
              <span>📥 生产环境历史日志一键迁移入库工作台</span>
            </h3>
            <p class="modal-subtext">
              自动扫描服务器磁盘上的所有历史 <code>audit-*.ndjson</code> 日志文件，并批量解析导入 PostgreSQL 数据库表 <code>logs.system_audit_logs</code>。
            </p>
          </div>
          <button
            class="audit-migration-modal__close"
            type="button"
            :disabled="auditMigrating"
            @click="auditMigrationDialogVisible = false"
          >×</button>
        </header>

        <!-- 顶部状态卡片概览 -->
        <div class="migration-overview-grid">
          <div class="mig-stat-card">
            <span class="stat-label">扫描到历史文件</span>
            <strong class="stat-val">{{ auditMigrationInspect.files_count ?? 0 }} <small>个</small></strong>
          </div>
          <div class="mig-stat-card">
            <span class="stat-label">估算待入库总行数</span>
            <strong class="stat-val text-primary">{{ auditMigrationInspect.total_estimated_lines ?? 0 }} <small>条</small></strong>
          </div>
          <div class="mig-stat-card">
            <span class="stat-label">数据库当前已有数据</span>
            <strong class="stat-val text-success">{{ auditMigrationInspect.db_current_count ?? 0 }} <small>条</small></strong>
          </div>
          <div class="mig-stat-card">
            <span class="stat-label">本次迁移成功写入</span>
            <strong class="stat-val text-accent">{{ auditMigrationResult.inserted_count ?? 0 }} <small>条</small></strong>
          </div>
        </div>

        <!-- 迁移中动态动画提示 -->
        <div v-if="auditMigrating" class="migration-running-box">
          <div class="running-spinner-row">
            <span class="running-spinner">⏳</span>
            <span>正在批量解析 ndjson 并写入 PostgreSQL 数据库表，请稍候（请勿刷新或关闭窗口）…</span>
          </div>
        </div>

        <!-- 历史文件明细列表 -->
        <div class="migration-files-section">
          <div class="section-title-row">
            <h4 style="margin: 0;">📋 待迁移文件明细列表（共 {{ (auditMigrationFiles || []).length }} 个文件）</h4>
            <button
              class="btn ghost btn-sm"
              type="button"
              :disabled="auditMigrating || auditInspectLoading"
              @click="runAuditMigrationInspect"
            >
              <span>{{ auditInspectLoading ? '正在扫描…' : '🔄 重新扫描文件' }}</span>
            </button>
          </div>
          <div class="migration-table-wrap">
            <table class="migration-table">
              <thead>
                <tr>
                  <th style="width: 45px; text-align: center;">#</th>
                  <th style="width: 220px;">文件名称</th>
                  <th>相对路径</th>
                  <th style="width: 95px;">文件大小</th>
                  <th style="width: 100px;">估算行数</th>
                  <th style="width: 130px; text-align: center;">入库状态</th>
                </tr>
              </thead>
              <tbody>
                <tr v-for="(f, idx) in auditMigrationFiles" :key="f.rel_path || f.file_name">
                  <td class="col-center" style="text-align: center; color: #64748b;">{{ idx + 1 }}</td>
                  <td><code class="file-name-code">{{ f.file_name }}</code></td>
                  <td class="col-path"><code>{{ f.rel_path }}</code></td>
                  <td>{{ f.size_kb }} KB</td>
                  <td><strong>{{ f.lines_count }}</strong> 条</td>
                  <td style="text-align: center;">
                    <span v-if="f.status === 'success'" class="status-badge success">🟢 已成功入库</span>
                    <span v-else-if="f.status === 'writing'" class="status-badge writing">⏳ 正在写入…</span>
                    <span v-else-if="f.status === 'error'" class="status-badge error" :title="f.error">🔴 写入失败</span>
                    <span v-else class="status-badge pending">⚪ 待迁移入库</span>
                  </td>
                </tr>
                <tr v-if="!auditMigrationFiles.length && !auditInspectLoading">
                  <td colspan="6" class="table-empty">未扫描到任何历史 audit-*.ndjson 文件</td>
                </tr>
              </tbody>
            </table>
          </div>
        </div>

        <!-- 底部操作按钮 -->
        <footer class="audit-migration-modal__footer">
          <div class="footer-tip">
            <span>💡 提示：迁移入库采用分批安全事务提交，支持重复执行，不会影响系统正常运行。</span>
          </div>
          <div class="footer-actions">
            <button
              class="btn ghost"
              type="button"
              :disabled="auditMigrating"
              @click="auditMigrationDialogVisible = false"
            >关闭</button>
            <button
              class="btn primary start-mig-btn"
              type="button"
              :disabled="auditMigrating || auditInspectLoading || !auditMigrationFiles.length"
              @click="startAuditMigrationExecution"
            >
              <span>{{ auditMigrating ? '⏳ 正在全量迁移数据中…' : '🚀 立即开始全量入库迁移' }}</span>
            </button>
          </div>
        </footer>
      </div>
    </div>

    <!-- 账号终端设备明细弹窗 -->
    <div v-if="accountDeviceModalVisible" class="audit-migration-modal">
      <div class="audit-migration-modal__mask" @click="accountDeviceModalVisible = false"></div>
      <div class="audit-migration-modal__card device-detail-modal-card">
        <header class="audit-migration-modal__header">
          <div class="modal-title-group">
            <h3 style="margin: 0; display: flex; align-items: center; gap: 8px;">
              <span>💻 账号「{{ selectedDeviceAccount.username }}」终端设备明细</span>
              <span class="device-count-badge">{{ accountDeviceList.length }} 台设备</span>
            </h3>
            <p class="modal-subtext">
              归属单位：{{ selectedDeviceAccount.unit || '未分配' }} ｜ 角色组：{{ selectedDeviceAccount.user_group || '-' }} ｜
              统计范围：北京时间 2026-12-09 起（按 操作系统 + 浏览器 + 显卡 + CPU核数 + 内存 判重）
            </p>
          </div>
          <button
            class="audit-migration-modal__close"
            type="button"
            @click="accountDeviceModalVisible = false"
          >×</button>
        </header>

        <div v-if="accountDeviceLoading" class="panel-state">正在查询该账号的设备明细…</div>
        <div v-else-if="accountDeviceError" class="panel-state error">{{ accountDeviceError }}</div>
        <div v-else class="migration-table-wrap">
          <table class="migration-table device-detail-table">
            <thead>
              <tr>
                <th style="width: 44px; text-align: center;">#</th>
                <th style="width: 115px;">操作系统</th>
                <th style="width: 110px;">浏览器</th>
                <th style="width: 220px;">显卡名称</th>
                <th style="width: 72px;">CPU</th>
                <th style="width: 72px;">内存</th>
                <th style="width: 130px;">分辨率(记录)</th>
                <th style="width: 155px;">使用过的 IP</th>
                <th style="width: 150px;">首次/最近活跃</th>
                <th style="width: 75px;">操作数</th>
              </tr>
            </thead>
            <tbody>
              <tr v-for="(dev, idx) in accountDeviceList" :key="dev.device_hash || idx">
                <td style="text-align: center; color: #64748b;">{{ idx + 1 }}</td>
                <td><strong>{{ dev.os_name || '-' }}</strong></td>
                <td>{{ dev.browser_info || '-' }}</td>
                <td class="gpu-wrap-cell">{{ dev.gpu_renderer || '-' }}</td>
                <td>{{ dev.cpu_cores != null ? `${dev.cpu_cores} 核` : '-' }}</td>
                <td>{{ dev.device_memory != null ? `${dev.device_memory} GB` : '-' }}</td>
                <td>
                  <div class="chip-stack">
                    <span
                      v-for="res in (dev.observed_resolutions?.length ? dev.observed_resolutions : (dev.screen_resolution ? [dev.screen_resolution] : []))"
                      :key="`res-${res}`"
                      class="mini-spec-chip"
                    >{{ res }}</span>
                    <span v-if="!dev.observed_resolutions?.length && !dev.screen_resolution">-</span>
                  </div>
                </td>
                <td>
                  <div class="chip-stack">
                    <span
                      v-for="ip in (dev.observed_ips?.length ? dev.observed_ips : (dev.last_ip ? [dev.last_ip] : []))"
                      :key="`ip-${ip}`"
                      class="ip-pill"
                    >{{ ip }}</span>
                    <span v-if="!dev.observed_ips?.length && !dev.last_ip">-</span>
                  </div>
                </td>
                <td class="col-time-cell">
                  <div>首: {{ dev.first_seen_east8 || '-' }}</div>
                  <div>近: {{ dev.last_seen_east8 || '-' }}</div>
                </td>
                <td><strong>{{ dev.event_count || 0 }}</strong></td>
              </tr>
              <tr v-if="!accountDeviceList.length">
                <td colspan="10" class="table-empty">该账号暂无设备明细记录</td>
              </tr>
            </tbody>
          </table>
        </div>

        <footer class="audit-migration-modal__footer">
          <div class="footer-tip">
            <span>💡 提示：同一台电脑若仅更换外接显示器导致分辨率变化，不会重复计算为新设备。</span>
          </div>
          <div class="footer-actions">
            <button class="btn primary" type="button" @click="accountDeviceModalVisible = false">关闭</button>
          </div>
        </footer>
      </div>
    </div>
  </div>
</template>

<script setup>
import { computed, nextTick, onBeforeUnmount, onMounted, reactive, ref, watch } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import RevoGrid from '@revolist/vue3-datagrid'
import AppHeader from '../components/AppHeader.vue'
import DashboardCacheManager from '../components/DashboardCacheManager.vue'
import AiAgentSettingsDialog from '../components/AiAgentSettingsDialog.vue'
import AiChatWorkspace from '../components/AiChatWorkspace.vue'
import Breadcrumbs from '../components/Breadcrumbs.vue'
import { useAuthStore } from '../store/auth'
import {
  batchUpdateAdminDbTable,
  cancelAdminCachePublishJob,
  deleteAdminDirectory,
  deleteAdminFile,
  deleteSuperPath,
  disableAdminCache,
  execSuperCommand,
  getProjectDashboardBizDate,
  getAdminAiSettings,
  testAdminAiSettings,
  getAdminAuditEvents,
  getAdminAuditStats,
  getAdminAuditDevicesOverview,
  getAdminAuditAccountDevices,
  inspectAdminAuditMigration,
  triggerAdminAuditMigration,
  getAdminSystemMetrics,
  getAdminOverview,
  getAdminValidationMasterSwitch,
  listAdminDbTables,
  listAdminFileDirectories,
  listAdminFiles,
  getAdminDatabaseBackups,
  createAdminDatabaseBackup,
  deleteAdminDatabaseBackup,
  uploadAdminDatabaseBackup,
  inspectAdminDatabaseBackup,
  startAdminDatabaseRestore,
  getAdminDatabaseRestoreJob,
  getAdminRemoteSyncConfig,
  saveAdminRemoteSyncConfig,
  testAdminRemoteSyncConnection,
  getAdminRemoteSyncBackups,
  pullAdminRemoteSyncBackup,
  startAdminRemoteSyncPull,
  getAdminRemoteSyncPullJob,
  cancelAdminRemoteSyncPullJob,
  getAdminR2BackupConfig,
  saveAdminR2BackupConfig,
  testAdminR2BackupConnection,
  getAdminR2BackupObjects,
  deleteAdminR2BackupObject,
  startAdminR2BackupUpload,
  getAdminR2BackupUploadJob,
  cancelAdminR2BackupUploadJob,
  getAdminR2BackupDownloadUrl,
  getAdminR2BackupManifest,
  deleteAdminR2BackupBatch,
  startAdminR2BackupPullRestore,
  getAdminR2BackupPullRestoreJob,
  cancelAdminR2BackupPullRestoreJob,
  listAdminProjects,
  listSuperFiles,
  makeSuperDirectory,
  moveSuperPath,
  queryAdminDbTable,
  readSuperFile,
  refreshAdminCache,
  importProjectTemperatureData,
  commitProjectTemperatureData,
  getAdminProjectSubmitPermissions,
  getAdminProjectPageAccessGroups,
  setAdminValidationMasterSwitch,
  setAdminProjectSubmitPermission,
  setAdminProjectPageAccessGroup,
  updateAdminAiSettings,
  uploadSuperFiles,
  uploadAdminFile,
  writeSuperFile,
  runDataAnalysisDialogChat,
  getAdminAccounts,
  saveAdminAccount,
  deleteAdminAccount,
  getAdminPermissionsMatrix,
  updateAdminPermissionMatrixItem,
} from '../services/api'

const TARGET_PROJECT_KEY = 'daily_report_25_26'

// --------------------------------------------------------------------------
// 数据库备份与高级还原响应式 State 与 Methods
// --------------------------------------------------------------------------
const backupList = ref([])
const backupListLoading = ref(false)
const backupCreating = ref(false)
const backupUploading = ref(false)
const backupDirInfo = ref('')
const backupUploadInputRef = ref(null)

const restoreModalVisible = ref(false)
const restoreTargetFilename = ref('')
const inspectLoading = ref(false)
const inspectResult = ref(null)
const restoreStarting = ref(false)

const restoreForm = reactive({
  restore_mode: 'full',
  clean_first: true,
  selected_schemas: [],
  selected_tables: [],
})

const restoreJobModalVisible = ref(false)
const restoreJobId = ref('')
const restoreJobStatus = ref('running')
const restoreJobLogs = ref([])
const terminalLogBoxRef = ref(null)
let restorePollTimer = null

const totalBackupSizeFormatted = computed(() => {
  const total = backupList.value.reduce((sum, item) => sum + (item.file_size || 0), 0)
  const sizeMb = total / (1024 * 1024)
  return sizeMb >= 1 ? `${sizeMb.toFixed(2)} MB` : `${(total / 1024).toFixed(1)} KB`
})

async function loadBackupList() {
  backupListLoading.value = true
  try {
    const res = await getAdminDatabaseBackups()
    if (res && res.ok) {
      backupList.value = res.backups || []
      backupDirInfo.value = res.backup_dir || ''
    }
  } catch (err) {
    console.error('加载备份列表失败:', err)
  } finally {
    backupListLoading.value = false
  }
}

async function handleCreateBackup() {
  backupCreating.value = true
  try {
    const res = await createAdminDatabaseBackup()
    if (res && res.ok) {
      alert(`🎉 数据库备份成功！已写入 ${res.filename} (${res.file_size_h})`)
      await loadBackupList()
    }
  } catch (err) {
    console.error('备份数据库失败:', err)
    alert(err?.message || '创建数据库备份失败')
  } finally {
    backupCreating.value = false
  }
}

function handleDownloadBackup(filename) {
  const authStore = useAuthStore()
  const token = authStore.token || ''
  const downloadUrl = `/api/v1/admin/database/backup/download/${encodeURIComponent(filename)}?token=${encodeURIComponent(token)}`
  window.open(downloadUrl, '_blank')
}

async function handleDeleteBackup(filename) {
  if (!confirm(`确定要删除备份文件 ${filename} 吗？`)) return
  try {
    const res = await deleteAdminDatabaseBackup(filename)
    if (res && res.ok) {
      await loadBackupList()
    }
  } catch (err) {
    alert(err?.message || '删除备份文件失败')
  }
}

function triggerBackupUpload() {
  if (backupUploadInputRef.value) {
    backupUploadInputRef.value.click()
  }
}

async function handleBackupFileUpload(e) {
  const files = e.target?.files
  if (!files || !files.length) return
  const file = files[0]
  backupUploading.value = true
  try {
    const res = await uploadAdminDatabaseBackup(file)
    if (res && res.ok) {
      alert(`🎉 成功上传备份包 ${res.filename}`)
      await loadBackupList()
    }
  } catch (err) {
    alert(err?.message || '上传备份包失败')
  } finally {
    backupUploading.value = false
    if (e.target) e.target.value = ''
  }
}

async function openRestoreModal(backupItem) {
  restoreTargetFilename.value = backupItem.filename
  restoreForm.restore_mode = 'full'
  restoreForm.clean_first = true
  restoreForm.selected_schemas = []
  restoreForm.selected_tables = []
  inspectResult.value = null
  restoreModalVisible.value = true

  inspectLoading.value = true
  try {
    const res = await inspectAdminDatabaseBackup(backupItem.filename)
    if (res && res.ok) {
      inspectResult.value = res
      // 默认全部选中所有 Schema 和数据表
      if (res.tables && Array.isArray(res.tables)) {
        restoreForm.selected_tables = res.tables.map(t => t.full_name)
      }
      if (res.schemas && Array.isArray(res.schemas)) {
        restoreForm.selected_schemas = [...res.schemas]
      }
    }
  } catch (err) {
    console.warn('解析备份内容提示:', err)
  } finally {
    inspectLoading.value = false
  }
}

function isSchemaChecked(sch) {
  if (!inspectResult.value || !inspectResult.value.tables) return false
  const schTables = inspectResult.value.tables.filter(t => t.schema === sch)
  if (!schTables.length) return false
  return schTables.every(t => restoreForm.selected_tables.includes(t.full_name))
}

function handleToggleSchema(sch) {
  if (!inspectResult.value || !inspectResult.value.tables) return
  const schTableNames = inspectResult.value.tables
    .filter(t => t.schema === sch)
    .map(t => t.full_name)
    
  const currentlyChecked = isSchemaChecked(sch)
  if (currentlyChecked) {
    restoreForm.selected_tables = restoreForm.selected_tables.filter(name => !schTableNames.includes(name))
    restoreForm.selected_schemas = restoreForm.selected_schemas.filter(s => s !== sch)
  } else {
    const newSet = new Set([...restoreForm.selected_tables, ...schTableNames])
    restoreForm.selected_tables = Array.from(newSet)
    if (!restoreForm.selected_schemas.includes(sch)) {
      restoreForm.selected_schemas.push(sch)
    }
  }
}

function selectAllInspectTables() {
  if (inspectResult.value && inspectResult.value.tables) {
    restoreForm.selected_tables = inspectResult.value.tables.map(t => t.full_name)
    if (inspectResult.value.schemas) {
      restoreForm.selected_schemas = [...inspectResult.value.schemas]
    }
  }
}

async function handleExecuteRestore() {
  restoreStarting.value = true
  try {
    const isAllTablesSelected = Boolean(
      inspectResult.value &&
      inspectResult.value.tables &&
      inspectResult.value.tables.length > 0 &&
      restoreForm.selected_tables.length >= inspectResult.value.tables.length
    )
    const payload = {
      filename: restoreTargetFilename.value,
      restore_mode: restoreForm.restore_mode,
      clean_first: restoreForm.clean_first,
      selected_schemas: isAllTablesSelected ? null : (restoreForm.selected_schemas.length ? restoreForm.selected_schemas : null),
      selected_tables: isAllTablesSelected ? null : (restoreForm.selected_tables.length ? restoreForm.selected_tables : null),
    }
    const res = await startAdminDatabaseRestore(payload)
    if (res && res.ok) {
      restoreModalVisible.value = false
      restoreJobId.value = res.job_id
      restoreJobStatus.value = 'running'
      restoreJobLogs.value = ['🚀 后台全量恢复进程已拉起，正在同步接收标准输出...']
      restoreJobModalVisible.value = true
      startRestoreJobPolling(res.job_id)
    }
  } catch (err) {
    alert(err?.message || '启动数据库还原任务失败')
  } finally {
    restoreStarting.value = false
  }
}

function startRestoreJobPolling(jobId) {
  if (restorePollTimer) clearInterval(restorePollTimer)
  restorePollTimer = setInterval(async () => {
    try {
      const res = await getAdminDatabaseRestoreJob(jobId)
      if (res && res.ok) {
        restoreJobLogs.value = res.logs || []
        restoreJobStatus.value = res.status
        nextTick(() => {
          if (terminalLogBoxRef.value) {
            terminalLogBoxRef.value.scrollTop = terminalLogBoxRef.value.scrollHeight
          }
        })
        if (res.status === 'completed' || res.status === 'failed') {
          clearInterval(restorePollTimer)
          restorePollTimer = null
          if (res.status === 'completed') {
            dbTables.value = []
            dbRowsDraft.value = []
            loadDbTables()
          }
        }
      }
    } catch (err) {
      console.error('轮询恢复状态失败:', err)
    }
  }, 600)
}

function closeRestoreJobModal() {
  if (restorePollTimer) {
    clearInterval(restorePollTimer)
    restorePollTimer = null
  }
  restoreJobModalVisible.value = false
}

// --------------------------------------------------------------------------
// 🌐 远程生产环境数据同步响应式 State 与 Methods
// --------------------------------------------------------------------------
const showRemoteConfigDrawer = ref(false)
const remoteSyncForm = reactive({
  remote_url: 'https://platform.smartview.top',
  username: 'ww870411',
  password: '',
  token: '',
  has_password: false,
  has_token: false,
  token_masked: '',
  auto_create_before_pull: false,
  prefer_direct_origin: true
})
const remoteTesting = ref(false)
const remoteSavingConfig = ref(false)
const remotePulling = ref(false)
const remotePullingTarget = ref('')
const remoteSyncStatusMsg = ref('')
const remoteSyncStatusType = ref('success')

const remoteBackupsModalVisible = ref(false)
const remoteBackupsLoading = ref(false)
const remoteBackupsList = ref([])

const remotePullJobModalVisible = ref(false)
const remotePullCancelling = ref(false)
const remotePullLogBoxRef = ref(null)
const remotePullJob = reactive({
  job_id: '',
  status: 'running',
  phase: 'init',
  message: '',
  remote_filename: '',
  local_filename: '',
  download_mode: '',
  downloaded_bytes: 0,
  total_bytes: null,
  percent: null,
  speed_bps: 0,
  eta_seconds: null,
  attempt: 1,
  max_attempts: 4,
  logs: [],
  result: null,
  error: null,
  finished_at: null
})
let remotePullPollTimer = null

function formatPullBytes(bytes) {
  const b = Number(bytes || 0)
  if (!Number.isFinite(b) || b <= 0) return '0 B'
  if (b >= 1024 * 1024) return `${(b / (1024 * 1024)).toFixed(2)} MB`
  if (b >= 1024) return `${(b / 1024).toFixed(1)} KB`
  return `${b} B`
}

function formatPullSpeed(bps) {
  const s = Number(bps || 0)
  if (!Number.isFinite(s) || s <= 0) return '--'
  if (s >= 1024 * 1024) return `${(s / (1024 * 1024)).toFixed(2)} MB/s`
  return `${(s / 1024).toFixed(1)} KB/s`
}

function formatPullEta(sec) {
  const s = Math.max(0, Math.round(Number(sec || 0)))
  if (s < 60) return `${s} 秒`
  const m = Math.floor(s / 60)
  const r = s % 60
  return `${m} 分 ${r} 秒`
}

function pullPhaseLabel(phase) {
  const map = {
    init: '初始化中',
    auth: '校验认证',
    creating_snapshot: '生成远程快照',
    resolving: '解析文件信息',
    downloading: '正在拉取下载',
    verifying: '校验归档完整性',
    done: '已完成',
    cancelled: '已取消',
    error: '失败'
  }
  return map[phase] || '执行中'
}

function resetRemotePullJobState() {
  Object.assign(remotePullJob, {
    job_id: '',
    status: 'running',
    phase: 'init',
    message: '正在启动远程拉取任务...',
    remote_filename: '',
    local_filename: '',
    download_mode: '',
    downloaded_bytes: 0,
    total_bytes: null,
    percent: null,
    speed_bps: 0,
    eta_seconds: null,
    attempt: 1,
    max_attempts: 4,
    logs: [],
    result: null,
    error: null,
    finished_at: null
  })
}

function closeRemotePullJobModal() {
  if (remotePullPollTimer) {
    clearInterval(remotePullPollTimer)
    remotePullPollTimer = null
  }
  remotePullJobModalVisible.value = false
}

async function handleCancelRemotePullJob() {
  if (!remotePullJob.job_id || remotePullCancelling.value) return
  remotePullCancelling.value = true
  try {
    await cancelAdminRemoteSyncPullJob(remotePullJob.job_id)
  } catch (err) {
    console.warn('取消拉取任务失败:', err)
  } finally {
    remotePullCancelling.value = false
  }
}

function openRestoreFromPullResult() {
  const fn = remotePullJob.result?.filename
  closeRemotePullJobModal()
  if (!fn) return
  const found = backupList.value.find(b => b.filename === fn) || { filename: fn }
  openRestoreModal(found)
}

function startRemotePullPolling(jobId) {
  if (remotePullPollTimer) clearInterval(remotePullPollTimer)
  remotePullPollTimer = setInterval(async () => {
    try {
      const res = await getAdminRemoteSyncPullJob(jobId)
      if (!res || !res.ok) return
      Object.assign(remotePullJob, res)
      nextTick(() => {
        if (remotePullLogBoxRef.value) {
          remotePullLogBoxRef.value.scrollTop = remotePullLogBoxRef.value.scrollHeight
        }
      })
      if (res.status !== 'running') {
        clearInterval(remotePullPollTimer)
        remotePullPollTimer = null
        remotePulling.value = false
        remotePullingTarget.value = ''
        if (res.status === 'completed') {
          remoteSyncStatusMsg.value = `🎉 ${res.result?.message || res.message}`
          remoteSyncStatusType.value = 'success'
          await loadBackupList()
        } else if (res.status === 'cancelled') {
          remoteSyncStatusMsg.value = '🛑 已取消远程备份拉取'
          remoteSyncStatusType.value = 'error'
        } else {
          remoteSyncStatusMsg.value = `❌ 拉取失败: ${res.error || res.message || '未知错误'}`
          remoteSyncStatusType.value = 'error'
        }
      }
    } catch (err) {
      console.error('轮询远程拉取进度失败:', err)
    }
  }, 600)
}

async function loadRemoteSyncConfig() {
  try {
    const res = await getAdminRemoteSyncConfig()
    if (res && res.ok && res.config) {
      remoteSyncForm.remote_url = res.config.remote_url || 'https://platform.smartview.top'
      remoteSyncForm.username = res.config.username || 'ww870411'
      remoteSyncForm.has_password = Boolean(res.config.has_password)
      remoteSyncForm.has_token = Boolean(res.config.has_token)
      remoteSyncForm.token_masked = res.config.token_masked || ''
      remoteSyncForm.auto_create_before_pull = Boolean(res.config.auto_create_before_pull)
      remoteSyncForm.prefer_direct_origin = res.config.prefer_direct_origin !== undefined ? Boolean(res.config.prefer_direct_origin) : true
    }
  } catch (err) {
    console.warn('读取远程同步配置失败:', err)
  }
}

async function handleSaveRemoteSyncConfig() {
  remoteSavingConfig.value = true
  try {
    const payload = {
      remote_url: remoteSyncForm.remote_url,
      username: remoteSyncForm.username,
      password: remoteSyncForm.password || undefined,
      token: remoteSyncForm.token || undefined,
      auto_create_before_pull: remoteSyncForm.auto_create_before_pull,
      prefer_direct_origin: remoteSyncForm.prefer_direct_origin
    }
    const res = await saveAdminRemoteSyncConfig(payload)
    if (res && res.ok) {
      remoteSyncStatusMsg.value = '✅ 远程同步配置保存成功！'
      remoteSyncStatusType.value = 'success'
      await loadRemoteSyncConfig()
      remoteSyncForm.password = ''
      remoteSyncForm.token = ''
    }
  } catch (err) {
    remoteSyncStatusMsg.value = '❌ 保存配置失败: ' + (err?.message || '未知错误')
    remoteSyncStatusType.value = 'error'
  } finally {
    remoteSavingConfig.value = false
  }
}

async function handleTestRemoteConnection() {
  remoteTesting.value = true
  remoteSyncStatusMsg.value = ''
  try {
    if (remoteSyncForm.password || remoteSyncForm.token) {
      await handleSaveRemoteSyncConfig()
    }
    const res = await testAdminRemoteSyncConnection()
    if (res && res.ok) {
      remoteSyncStatusMsg.value = `🎉 ${res.message}`
      remoteSyncStatusType.value = 'success'
    }
  } catch (err) {
    remoteSyncStatusMsg.value = '❌ 连接测试失败: ' + (err?.message || '未知错误')
    remoteSyncStatusType.value = 'error'
  } finally {
    remoteTesting.value = false
  }
}

async function openRemoteBackupsListModal() {
  remoteBackupsModalVisible.value = true
  remoteBackupsLoading.value = true
  try {
    const res = await getAdminRemoteSyncBackups()
    if (res && res.ok) {
      remoteBackupsList.value = res.backups || []
    }
  } catch (err) {
    alert('获取远程生产环境备份列表失败: ' + (err?.message || '网络异常'))
  } finally {
    remoteBackupsLoading.value = false
  }
}

async function handlePullSpecificRemoteBackup(filename) {
  remotePulling.value = true
  remotePullingTarget.value = filename
  remoteSyncStatusMsg.value = `⏳ 正在从生产环境拉取备份文件 ${filename} ...`
  remoteSyncStatusType.value = 'success'
  resetRemotePullJobState()
  remotePullJob.remote_filename = filename
  remotePullJobModalVisible.value = true
  try {
    const res = await startAdminRemoteSyncPull({
      filename,
      prefer_direct_origin: remoteSyncForm.prefer_direct_origin
    })
    if (res && res.ok && res.job_id) {
      remoteBackupsModalVisible.value = false
      remotePullJob.job_id = res.job_id
      startRemotePullPolling(res.job_id)
    } else {
      throw new Error('未能创建远程拉取任务')
    }
  } catch (err) {
    remotePulling.value = false
    remotePullingTarget.value = ''
    remotePullJob.status = 'failed'
    remotePullJob.error = err?.message || '未知错误'
    remotePullJob.message = remotePullJob.error
    remoteSyncStatusMsg.value = '❌ 拉取失败: ' + (err?.message || '未知错误')
    remoteSyncStatusType.value = 'error'
  }
}

async function handlePullLatestRemoteBackup(createFreshFirst = false) {
  remotePulling.value = true
  remoteSyncStatusMsg.value = createFreshFirst ? '⏳ 正在命令生产环境生成即时快照并准备下载...' : '⏳ 正在从生产环境拉取最新备份存档...'
  remoteSyncStatusType.value = 'success'
  resetRemotePullJobState()
  remotePullJob.message = remoteSyncStatusMsg.value
  remotePullJobModalVisible.value = true
  try {
    const res = await startAdminRemoteSyncPull({
      create_fresh_first: createFreshFirst,
      prefer_direct_origin: remoteSyncForm.prefer_direct_origin
    })
    if (res && res.ok && res.job_id) {
      remotePullJob.job_id = res.job_id
      startRemotePullPolling(res.job_id)
    } else {
      throw new Error('未能创建远程拉取任务')
    }
  } catch (err) {
    remotePulling.value = false
    remotePullJob.status = 'failed'
    remotePullJob.error = err?.message || '未知错误'
    remotePullJob.message = remotePullJob.error
    remoteSyncStatusMsg.value = '❌ 拉取失败: ' + (err?.message || '未知错误')
    remoteSyncStatusType.value = 'error'
  }
}

// --------------------------------------------------------------------------
// Cloudflare R2 云端备份状态与控制逻辑
// --------------------------------------------------------------------------
const showR2ConfigPanel = ref(false)
const r2ConfigDirty = ref(false)
const r2SecretDirty = ref(false)
const r2SecretReadonly = ref(true)
const r2ConfigLoading = ref(false)
const r2SavingConfig = ref(false)
const r2Testing = ref(false)
const r2ObjectsLoading = ref(false)
const r2ObjectsError = ref('')
const r2Objects = ref([])
const r2Batches = ref([])
const r2ViewMode = ref('batch')
const r2SearchQuery = ref('')
const r2DeletingKey = ref('')
const r2DeletingBatchId = ref('')
const r2ManifestModalVisible = ref(false)
const r2ManifestLoading = ref(false)
const r2ManifestKey = ref('')
const r2ManifestData = ref(null)
const r2ManifestError = ref('')
const r2Uploading = ref(false)
const r2Cancelling = ref(false)
const r2Pulling = ref(false)
const r2PullCancelling = ref(false)
const r2PullTargetKey = ref('')
const r2StatusMsg = ref('')
const r2StatusType = ref('success')
const r2LogBoxRef = ref(null)
const r2PullLogBoxRef = ref(null)
let r2PollTimer = null
let r2PullPollTimer = null

const r2PullJob = reactive({
  job_id: '',
  status: '',
  phase: '',
  message: '',
  bucket_name: '',
  object_key: '',
  filename: '',
  downloaded_bytes: 0,
  total_bytes: 0,
  percent: null,
  speed_bps: 0,
  logs: [],
  result: null,
  error: null,
})

const r2ConfigForm = reactive({
  account_id: '',
  endpoint_url: '',
  bucket_name: '',
  access_key_id: '',
  secret_access_key: '',
  has_secret_access_key: false,
  secret_access_key_masked: '',
  region: 'auto',
  prefix: 'phoenix-backups',
})

const r2LastStatus = reactive({
  at: '',
  status: '',
  message: '',
  prefix: '',
})

const r2UploadForm = reactive({
  db_mode: 'fresh',
  existing_db_filename: '',
  include_backend_data: true,
  verify_db_before_upload: true,
  note: '',
})

const r2UploadJob = reactive({
  job_id: '',
  status: '',
  phase: '',
  message: '',
  bucket_name: '',
  batch_prefix: '',
  current_file: '',
  uploaded_bytes: 0,
  total_bytes: 0,
  percent: null,
  speed_bps: 0,
  logs: [],
  result: null,
  error: null,
})

const r2TotalSizeFormatted = computed(() => {
  const total = r2Objects.value.reduce((acc, item) => acc + (Number(item?.size) || 0), 0)
  return formatR2Bytes(total)
})

function formatR2Bytes(bytes) {
  const n = Number(bytes) || 0
  if (n >= 1024 * 1024 * 1024) return `${(n / (1024 * 1024 * 1024)).toFixed(2)} GB`
  if (n >= 1024 * 1024) return `${(n / (1024 * 1024)).toFixed(2)} MB`
  if (n >= 1024) return `${(n / 1024).toFixed(1)} KB`
  return `${n} B`
}

function formatR2Speed(bps) {
  const n = Number(bps) || 0
  if (n >= 1024 * 1024) return `${(n / (1024 * 1024)).toFixed(2)} MB/s`
  if (n >= 1024) return `${(n / 1024).toFixed(1)} KB/s`
  return `${Math.round(n)} B/s`
}

function markR2ConfigDirty() {
  r2ConfigDirty.value = true
}

function unlockR2SecretInput() {
  r2SecretReadonly.value = false
}

function handleR2SecretInput() {
  if (r2SecretReadonly.value) {
    // 防止未主动聚焦时浏览器或扩展程序静默注入密码
    r2ConfigForm.secret_access_key = ''
    return
  }
  r2SecretDirty.value = true
  r2ConfigDirty.value = true
}

function toggleR2ConfigPanel() {
  showR2ConfigPanel.value = !showR2ConfigPanel.value
  r2SecretReadonly.value = true
  if (!showR2ConfigPanel.value && !r2SecretDirty.value) {
    r2ConfigForm.secret_access_key = ''
  }
}

function handleR2AccountIdInput() {
  markR2ConfigDirty()
  const acc = r2ConfigForm.account_id.trim()
  if (acc && (!r2ConfigForm.endpoint_url || /^https:\/\/[a-zA-Z0-9_-]*\.r2\.cloudflarestorage\.com\/?$/.test(r2ConfigForm.endpoint_url))) {
    r2ConfigForm.endpoint_url = `https://${acc}.r2.cloudflarestorage.com`
  }
}

function buildR2ConfigPayload() {
  const manualSecret = r2SecretDirty.value ? String(r2ConfigForm.secret_access_key || '').trim() : ''
  return {
    account_id: r2ConfigForm.account_id,
    endpoint_url: r2ConfigForm.endpoint_url,
    bucket_name: r2ConfigForm.bucket_name,
    access_key_id: r2ConfigForm.access_key_id,
    secret_access_key: manualSecret || undefined,
    region: r2ConfigForm.region || 'auto',
    prefix: r2ConfigForm.prefix || 'phoenix-backups',
  }
}

async function loadR2Config() {
  r2ConfigLoading.value = true
  try {
    const res = await getAdminR2BackupConfig()
    if (res && res.ok && res.config) {
      const cfg = res.config
      r2ConfigForm.account_id = cfg.account_id || ''
      r2ConfigForm.endpoint_url = cfg.endpoint_url || cfg.resolved_endpoint_url || ''
      r2ConfigForm.bucket_name = cfg.bucket_name || ''
      r2ConfigForm.access_key_id = cfg.access_key_id || ''
      r2ConfigForm.secret_access_key = ''
      r2ConfigForm.has_secret_access_key = Boolean(cfg.has_secret_access_key)
      r2ConfigForm.secret_access_key_masked = cfg.secret_access_key_masked || ''
      r2ConfigForm.region = cfg.region || 'auto'
      r2ConfigForm.prefix = cfg.prefix || 'phoenix-backups'

      r2ConfigDirty.value = false
      r2SecretDirty.value = false
      r2SecretReadonly.value = true

      r2LastStatus.at = cfg.last_backup_at || ''
      r2LastStatus.status = cfg.last_backup_status || ''
      r2LastStatus.message = cfg.last_backup_message || ''
      r2LastStatus.prefix = cfg.last_backup_prefix || ''

      // 已配置完整凭证时保持折叠；仅在尚未配置完整时展开引导填写
      showR2ConfigPanel.value = !(cfg.bucket_name && cfg.access_key_id && cfg.has_secret_access_key)
    }
  } catch (err) {
    console.warn('加载 R2 备份配置失败:', err)
  } finally {
    r2ConfigLoading.value = false
  }
}

async function handleSaveR2Config() {
  r2SavingConfig.value = true
  r2StatusMsg.value = ''
  try {
    const res = await saveAdminR2BackupConfig(buildR2ConfigPayload())
    if (res && res.ok) {
      r2StatusMsg.value = `✅ ${res.message || '已保存 R2 配置'}`
      r2StatusType.value = 'success'
      r2ConfigForm.secret_access_key = ''
      r2ConfigDirty.value = false
      r2SecretDirty.value = false
      r2SecretReadonly.value = true
      await loadR2Config()
      if (r2ConfigForm.bucket_name && r2ConfigForm.access_key_id && r2ConfigForm.has_secret_access_key) {
        await loadR2Objects()
      }
    }
  } catch (err) {
    r2StatusMsg.value = '❌ 保存 R2 配置失败: ' + (err?.message || '未知错误')
    r2StatusType.value = 'error'
  } finally {
    r2SavingConfig.value = false
  }
}

async function handleTestR2Connection() {
  r2Testing.value = true
  r2StatusMsg.value = ''
  try {
    const res = await testAdminR2BackupConnection(buildR2ConfigPayload())
    if (res && res.ok) {
      r2StatusMsg.value = `🎉 ${res.message}`
      r2StatusType.value = 'success'
    }
  } catch (err) {
    r2StatusMsg.value = '❌ 测试 R2 连接失败: ' + (err?.message || '未知错误')
    r2StatusType.value = 'error'
  } finally {
    r2Testing.value = false
  }
}

async function loadR2Objects() {
  if (!r2ConfigForm.bucket_name || !r2ConfigForm.access_key_id || !r2ConfigForm.has_secret_access_key) {
    r2Objects.value = []
    r2Batches.value = []
    r2ObjectsError.value = ''
    return
  }
  r2ObjectsLoading.value = true
  r2ObjectsError.value = ''
  try {
    const res = await getAdminR2BackupObjects(r2ConfigForm.prefix)
    if (res && res.ok) {
      r2Objects.value = res.objects || []
      r2Batches.value = res.batches || []
    }
  } catch (err) {
    r2ObjectsError.value = err?.message || '获取 R2 云端列表失败'
  } finally {
    r2ObjectsLoading.value = false
  }
}

const filteredR2Objects = computed(() => {
  const q = r2SearchQuery.value.trim().toLowerCase()
  if (!q) return r2Objects.value
  return r2Objects.value.filter((item) => String(item?.key || '').toLowerCase().includes(q))
})

const filteredR2Batches = computed(() => {
  const q = r2SearchQuery.value.trim().toLowerCase()
  if (!q) return r2Batches.value
  return r2Batches.value.filter((batch) => {
    if (String(batch?.batch_label || '').toLowerCase().includes(q)) return true
    return (batch?.files || []).some((f) => String(f?.key || '').toLowerCase().includes(q))
  })
})

function formatR2FileKindLabel(kind) {
  if (kind === 'database') return '数据库'
  if (kind === 'backend_data') return '业务数据'
  if (kind === 'manifest') return '清单'
  return '文件'
}

function isR2DatabaseObject(key) {
  const name = String(key || '').trim().split('/').pop().toLowerCase()
  return Boolean(name) && (name.endsWith('.dump') || name.endsWith('.sql') || name.endsWith('.bak') || name.endsWith('.custom'))
}

function getBatchDatabaseFile(batch) {
  const files = Array.isArray(batch?.files) ? batch.files : []
  const dbFiles = files.filter((f) => f && f.kind === 'database')
  if (!dbFiles.length) return null
  return dbFiles.find((f) => String(f.filename || '').toLowerCase().endsWith('.dump')) || dbFiles[0]
}

function handleRestoreFromR2Batch(batch) {
  const dbFile = getBatchDatabaseFile(batch)
  if (!dbFile) {
    r2StatusMsg.value = '❌ 该批次中未找到可恢复的数据库备份文件'
    r2StatusType.value = 'error'
    return
  }
  handleStartR2PullRestore(dbFile.key, batch?.manifest_key || '')
}

function openRestoreFromR2PullResult() {
  const fn = r2PullJob.result?.filename
  if (!fn) return
  const found = backupList.value.find((b) => b.filename === fn) || { filename: fn }
  openRestoreModal(found)
}

function startR2PullPolling(jobId) {
  if (r2PullPollTimer) clearInterval(r2PullPollTimer)
  r2PullPollTimer = setInterval(async () => {
    try {
      const res = await getAdminR2BackupPullRestoreJob(jobId)
      if (!res || !res.ok) return
      Object.assign(r2PullJob, res)
      nextTick(() => {
        if (r2PullLogBoxRef.value) {
          r2PullLogBoxRef.value.scrollTop = r2PullLogBoxRef.value.scrollHeight
        }
      })
      if (res.status !== 'running') {
        clearInterval(r2PullPollTimer)
        r2PullPollTimer = null
        r2Pulling.value = false
        r2PullCancelling.value = false
        r2PullTargetKey.value = ''
        if (res.status === 'completed') {
          r2StatusMsg.value = `✅ ${res.message}`
          r2StatusType.value = 'success'
          await loadBackupList()
          // 校验完成后自动打开高级恢复配置窗口，由管理员二次确认后再执行 pg_restore
          openRestoreFromR2PullResult()
        } else if (res.status === 'cancelled') {
          r2StatusMsg.value = '🛑 已取消拉取 R2 数据库备份'
          r2StatusType.value = 'error'
        } else {
          r2StatusMsg.value = `❌ 拉取或校验失败: ${res.error || res.message || '未知错误'}`
          r2StatusType.value = 'error'
        }
      }
    } catch (err) {
      console.error('轮询 R2 拉取校验进度失败:', err)
    }
  }, 600)
}

async function handleStartR2PullRestore(key, manifestKey = '') {
  if (!key || r2Pulling.value) return
  const filename = String(key).split('/').pop() || key
  if (
    !confirm(
      `确认从 Cloudflare R2 拉取以下数据库备份并准备恢复？\n\n${key}\n\n`
      + '说明：\n'
      + '1. 系统会先将文件完整下载到服务器备份目录，并执行 SHA-256 与 pg_restore 全量归档校验；\n'
      + '2. 校验通过后会自动打开「高级数据库还原配置窗口」（不会立即覆盖当前数据库），确认参数后才开始恢复；\n'
      + `3. 若服务器已存在同名文件（${filename}），仅在新文件全部校验通过后才会原子替换。`,
    )
  ) {
    return
  }

  r2StatusMsg.value = ''
  r2Pulling.value = true
  r2PullTargetKey.value = key
  Object.assign(r2PullJob, {
    job_id: '',
    status: 'running',
    phase: 'init',
    message: '正在向服务器提交 R2 数据库备份拉取与校验任务...',
    bucket_name: r2ConfigForm.bucket_name,
    object_key: key,
    filename,
    downloaded_bytes: 0,
    total_bytes: 0,
    percent: null,
    speed_bps: 0,
    logs: [],
    result: null,
    error: null,
  })

  try {
    const res = await startAdminR2BackupPullRestore({
      key,
      manifest_key: manifestKey || undefined,
      verify_archive: true,
    })
    if (res && res.ok && res.job_id) {
      r2PullJob.job_id = res.job_id
      startR2PullPolling(res.job_id)
    } else {
      throw new Error('未能创建 R2 拉取任务')
    }
  } catch (err) {
    r2Pulling.value = false
    r2PullTargetKey.value = ''
    r2PullJob.status = 'failed'
    r2PullJob.error = err?.message || '未知错误'
    r2PullJob.message = r2PullJob.error
    r2StatusMsg.value = '❌ 启动 R2 拉取恢复失败: ' + (err?.message || '未知错误')
    r2StatusType.value = 'error'
  }
}

async function handleCancelR2PullRestore() {
  if (!r2PullJob.job_id || r2PullCancelling.value) return
  r2PullCancelling.value = true
  try {
    await cancelAdminR2BackupPullRestoreJob(r2PullJob.job_id)
  } catch (err) {
    console.warn('取消 R2 拉取任务失败:', err)
  } finally {
    r2PullCancelling.value = false
  }
}

function handleDownloadR2Object(key) {
  if (!key) return
  const authStore = useAuthStore()
  const token = authStore.token || ''
  const downloadUrl = getAdminR2BackupDownloadUrl(key, token)
  window.open(downloadUrl, '_blank')
}

async function openR2ManifestModal(key) {
  if (!key) return
  r2ManifestKey.value = key
  r2ManifestData.value = null
  r2ManifestError.value = ''
  r2ManifestModalVisible.value = true
  r2ManifestLoading.value = true
  try {
    const res = await getAdminR2BackupManifest(key)
    if (res && res.ok) {
      r2ManifestData.value = res.manifest || null
    }
  } catch (err) {
    r2ManifestError.value = err?.message || '读取清单失败'
  } finally {
    r2ManifestLoading.value = false
  }
}

async function handleDeleteR2Batch(batch) {
  const keys = batch?.keys || []
  if (!keys.length || r2DeletingBatchId.value) return
  if (!confirm(`确认从 Cloudflare R2 永久删除批次「${batch.batch_label}」下的全部 ${keys.length} 个文件（${batch.total_size_h}）？\n\n${keys.join('\n')}`)) {
    return
  }
  r2DeletingBatchId.value = batch.batch_id
  try {
    const res = await deleteAdminR2BackupBatch(keys)
    if (res && res.ok) {
      r2StatusMsg.value = `🗑️ ${res.message}`
      r2StatusType.value = 'success'
      await loadR2Objects()
    }
  } catch (err) {
    r2StatusMsg.value = '❌ 批量删除云端批次失败: ' + (err?.message || '未知错误')
    r2StatusType.value = 'error'
  } finally {
    r2DeletingBatchId.value = ''
  }
}

async function handleDeleteR2Object(key) {
  if (!key || r2DeletingKey.value) return
  if (!confirm(`确认从 Cloudflare R2 中永久删除以下备份对象？\n\n${key}`)) return
  r2DeletingKey.value = key
  try {
    const res = await deleteAdminR2BackupObject(key)
    if (res && res.ok) {
      r2StatusMsg.value = `🗑️ ${res.message}`
      r2StatusType.value = 'success'
      await loadR2Objects()
    }
  } catch (err) {
    r2StatusMsg.value = '❌ 删除云端对象失败: ' + (err?.message || '未知错误')
    r2StatusType.value = 'error'
  } finally {
    r2DeletingKey.value = ''
  }
}

function startR2JobPolling(jobId) {
  if (r2PollTimer) clearInterval(r2PollTimer)
  r2PollTimer = setInterval(async () => {
    try {
      const res = await getAdminR2BackupUploadJob(jobId)
      if (!res || !res.ok) return
      Object.assign(r2UploadJob, res)
      nextTick(() => {
        if (r2LogBoxRef.value) {
          r2LogBoxRef.value.scrollTop = r2LogBoxRef.value.scrollHeight
        }
      })
      if (res.status !== 'running') {
        clearInterval(r2PollTimer)
        r2PollTimer = null
        r2Uploading.value = false
        r2Cancelling.value = false
        if (res.status === 'completed') {
          r2StatusMsg.value = `🎉 ${res.message}`
          r2StatusType.value = 'success'
          await loadR2Config()
          await loadR2Objects()
          if (r2UploadForm.db_mode === 'fresh') {
            await loadBackupList()
          }
        } else if (res.status === 'cancelled') {
          r2StatusMsg.value = '🛑 已取消本次 R2 上传'
          r2StatusType.value = 'error'
        } else {
          r2StatusMsg.value = `❌ 上传失败: ${res.error || res.message || '未知错误'}`
          r2StatusType.value = 'error'
        }
      }
    } catch (err) {
      console.error('轮询 R2 上传进度失败:', err)
    }
  }, 600)
}

async function handleStartR2Upload() {
  if (r2Uploading.value) return
  if (r2UploadForm.db_mode === 'none' && !r2UploadForm.include_backend_data) {
    r2StatusMsg.value = '❌ 请至少选择上传数据库快照或 backend_data 目录之一'
    r2StatusType.value = 'error'
    return
  }
  if (r2UploadForm.db_mode === 'existing' && !r2UploadForm.existing_db_filename) {
    r2StatusMsg.value = '❌ 请先选择一个服务器上已有的 .dump 备份文件'
    r2StatusType.value = 'error'
    return
  }

  r2StatusMsg.value = ''
  // 仅当用户本轮在界面手动修改过连接配置或刚输入了新密钥时，才先自动保存一次配置
  if (r2ConfigDirty.value || r2SecretDirty.value) {
    try {
      await saveAdminR2BackupConfig(buildR2ConfigPayload())
      r2ConfigForm.secret_access_key = ''
      r2ConfigDirty.value = false
      r2SecretDirty.value = false
      r2SecretReadonly.value = true
      await loadR2Config()
    } catch (err) {
      r2StatusMsg.value = '❌ 自动保存 R2 配置失败: ' + (err?.message || '未知错误')
      r2StatusType.value = 'error'
      return
    }
  }

  r2Uploading.value = true
  Object.assign(r2UploadJob, {
    job_id: '',
    status: 'running',
    phase: 'init',
    message: '正在向服务器提交 R2 上传任务...',
    bucket_name: r2ConfigForm.bucket_name,
    batch_prefix: '',
    current_file: '',
    uploaded_bytes: 0,
    total_bytes: 0,
    percent: null,
    speed_bps: 0,
    logs: [],
    result: null,
    error: null,
  })

  try {
    const res = await startAdminR2BackupUpload({
      db_mode: r2UploadForm.db_mode,
      existing_db_filename: r2UploadForm.db_mode === 'existing' ? r2UploadForm.existing_db_filename : undefined,
      include_backend_data: r2UploadForm.include_backend_data,
      verify_db_before_upload: r2UploadForm.verify_db_before_upload,
      note: r2UploadForm.note || undefined,
    })
    if (res && res.ok && res.job_id) {
      r2UploadJob.job_id = res.job_id
      r2UploadJob.batch_prefix = res.batch_prefix || ''
      startR2JobPolling(res.job_id)
    } else {
      throw new Error('未能创建 R2 上传任务')
    }
  } catch (err) {
    r2Uploading.value = false
    r2UploadJob.status = 'failed'
    r2UploadJob.error = err?.message || '未知错误'
    r2UploadJob.message = r2UploadJob.error
    r2StatusMsg.value = '❌ 启动 R2 上传失败: ' + (err?.message || '未知错误')
    r2StatusType.value = 'error'
  }
}

async function handleCancelR2Upload() {
  if (!r2UploadJob.job_id || r2Cancelling.value) return
  r2Cancelling.value = true
  try {
    await cancelAdminR2BackupUploadJob(r2UploadJob.job_id)
  } catch (err) {
    console.warn('取消 R2 上传任务失败:', err)
  } finally {
    r2Cancelling.value = false
  }
}

const MONTHLY_DATA_SHOW_PROJECT_KEY = 'monthly_data_show'
const MONTHLY_DATA_SHOW_QUERY_TOOL_PAGE_KEY = 'projects_monthly_data_show_query_tool'
const METRIC_HISTORY_LIMIT = 60
const ROOT_SUPER_PATH = '/'
const SUPER_COMMAND_PRESETS = [
  { label: 'cd /home/ww870411/25-26', command: 'cd /home/ww870411/25-26', cwd: '' },
  { label: 'docker compose down', command: 'docker compose -f lo1_new_server.yml down', cwd: '/home/ww870411/25-26' },
  { label: 'docker compose pull', command: 'docker compose -f lo1_new_server.yml pull', cwd: '/home/ww870411/25-26' },
  { label: 'docker compose up -d', command: 'docker compose -f lo1_new_server.yml up -d', cwd: '/home/ww870411/25-26' },
]
const router = useRouter()
const route = useRoute()
const auth = useAuthStore()

const VALID_TABS = ['files', 'database', 'project', 'system', 'audit', 'accounts', 'r2_backup', 'db_backup']
const VALID_SUB_TABS = ['accounts_list', 'matrix_control']

const initialTab = typeof route.query.tab === 'string' && VALID_TABS.includes(route.query.tab)
  ? route.query.tab
  : 'files'
const activeTab = ref(initialTab)

const initialSubTab = typeof route.query.sub === 'string' && VALID_SUB_TABS.includes(route.query.sub)
  ? route.query.sub
  : 'accounts_list'
const activeSubTab = ref(initialSubTab)

const returnTargetPath = computed(() => {
  const from = route.query.from
  if (typeof from === 'string' && from.startsWith('/') && !from.startsWith('/admin-console') && from !== '/login') {
    return from
  }
  return ''
})

const returnTargetLabel = computed(() => {
  const p = returnTargetPath.value
  if (!p) return ''
  if (p.includes('/spring-dashboard')) return '春节专刊大盘'
  if (p.includes('/import-workspace')) return '月度数据导入'
  if (p.includes('/query-tool')) return '月度数据查询'
  if (p.includes('/data-analysis')) return '数据分析看板'
  if (p.includes('/display')) return '动态展示看板'
  if (p.includes('/approval')) return '数据审核页'
  if (p.includes('/sheets/')) return '数据填报工作区'
  if (p.includes('/dashboard')) return '数据看板'
  if (p.includes('/global_management')) return '全局大盘配置'
  if (p.includes('/supply_management')) return '供给管理'
  if (p.includes('/demand_management')) return '需求管理'
  if (p.includes('/warehouse_management')) return '仓库到货管理'
  if (p.includes('/pages')) return '项目页面选择'
  if (p.includes('/projects')) return '项目选择大厅'
  return '业务页面'
})

function goBackToWork() {
  if (returnTargetPath.value) {
    router.push(returnTargetPath.value)
  }
}

function syncUrlQuery() {
  const currentQuery = { ...route.query }
  const targetTab = activeTab.value
  const targetSub = targetTab === 'accounts' ? activeSubTab.value : undefined

  let changed = false
  if (currentQuery.tab !== targetTab) {
    currentQuery.tab = targetTab
    changed = true
  }
  if (targetSub) {
    if (currentQuery.sub !== targetSub) {
      currentQuery.sub = targetSub
      changed = true
    }
  } else if (currentQuery.sub) {
    delete currentQuery.sub
    changed = true
  }

  if (changed) {
    router.replace({ query: currentQuery }).catch(() => {})
  }
}

function getProjectDisplayName(projKey) {
  if (!projKey) return ''
  if (projKey === 'global') return '🌐 全局基础权限 (global)'
  const found = projects.value?.find((p) => p.project_key === projKey)
  if (found?.project_name) return `${found.project_name} (${projKey})`
  const fallbackMap = {
    daily_report_25_26: '2025-2026供暖期生产日报',
    insulation_pipe_supply_2026: '2026年度保温管供需管理',
    monthly_data_show: '月度生产运行数据查询与展示',
    monthly_data_pull: '月度数据抓取与入库',
    daily_report_spring_festval_2026: '2026春节专刊日报大盘',
  }
  return fallbackMap[projKey] ? `${fallbackMap[projKey]} (${projKey})` : projKey
}

function jumpToMatrixForProject(projKey) {
  activeTab.value = 'accounts'
  activeSubTab.value = 'matrix_control'
  if (projKey) {
    selectedProjectForMatrix.value = projKey
  }
  syncUrlQuery()
  loadAccountsAndMatrix().catch((err) => console.error(err))
}

const chatBubbleOverride = ref(null)
const showChatBubble = computed(() => {
  if (typeof chatBubbleOverride.value === 'boolean') return chatBubbleOverride.value
  return false
})

const syncChatBubbleFromSettings = async () => {
  try {
    const payload = await getAdminAiSettings()
    if (payload && typeof payload.show_chat_bubble === 'boolean') {
      chatBubbleOverride.value = payload.show_chat_bubble
    }
  } catch (err) {
    console.error('Failed to sync AI bubble in admin console:', err)
  }
}

const sendAdminFreeChat = (payload) => {
  return runDataAnalysisDialogChat(TARGET_PROJECT_KEY, payload)
}

const loading = ref(false)
const errorMessage = ref('')
const overview = ref(null)
const validationMasterEnabled = ref(true)
const validationPending = ref(false)
const submitPermissionRows = ref([])
const submitPermissionLoading = ref(false)
const submitPermissionSavingGroup = ref('')
const submitPermissionMessage = ref('')
const submitPermissionCollapsed = ref(true)
const submitPermissionBulkPending = ref('')
const pageAccessGroupRows = ref([])
const pageAccessGroupLoading = ref(false)
const pageAccessGroupSavingName = ref('')
const pageAccessGroupMessage = ref('')
const pageAccessGroupCollapsed = ref(true)
const pageAccessGroupBulkPending = ref('')
const aiSettingsDialogVisible = ref(false)
const cachePending = ref(false)
const refreshDate = ref('')
const dashboardBizDate = ref('')
const bizDateLoading = ref(false)
const temperatureImportBusy = ref(false)
const temperatureImportDialogVisible = ref(false)
const temperatureImportCommitBusy = ref(false)
const temperatureImportPreview = ref(null)
const temperatureImportMessage = ref('')
const temperatureImportStatus = reactive({
  message: '',
  fetchedAt: '',
  dates: [],
  overlapRange: '',
  overlapHours: 0,
  diffCount: 0,
  overlapRecords: [],
  writeMessage: '',
})

const directories = ref([])
const files = ref([])
const selectedFilePath = ref('')
const fileSearch = ref('')
const fileListLoading = ref(false)
const fileMessage = ref('')
const expandedFolderKeys = ref(new Set())
const popupWindowRef = ref(null)
const selectedTreeType = ref('')
const selectedTreePath = ref('')
const fileUploading = ref(false)
const fileDeleting = ref(false)
const adminFileUploadInputRef = ref(null)
const dbTables = ref([])
const dbSchemas = ref([])
const dbSchemaTablesMap = ref({})
const dbSelectedSchema = ref('public')
const dbSelectedTableName = ref('')
const dbInfo = ref({ database_name: '', database_version: '', total_tables: 0 })
const dbTableMetaMap = ref({})

function getTableBadgeText(tableName) {
  const full = dbSelectedSchema.value === 'public'
    ? tableName
    : `${dbSelectedSchema.value}.${tableName}`
  const meta = dbTableMetaMap.value[full]
  if (meta && typeof meta.row_count === 'number') {
    return `(${meta.row_count.toLocaleString()}行)`
  }
  return ''
}

const currentSchemaTables = computed(() => {
  return dbSchemaTablesMap.value[dbSelectedSchema.value] || []
})

const dbSelectedTable = computed(() => {
  if (!dbSelectedSchema.value || !dbSelectedTableName.value) return ''
  return dbSelectedSchema.value === 'public'
    ? dbSelectedTableName.value
    : `${dbSelectedSchema.value}.${dbSelectedTableName.value}`
})
const dbColumns = ref([])
const dbPkColumns = ref([])
const dbRowsOriginal = ref([])
const dbRowsDraft = ref([])
const dbLimit = ref(200)
const dbOffset = ref(0)
const dbTotal = ref(0)
const dbLoading = ref(false)
const dbSaving = ref(false)
const dbMessage = ref('')
const dbSearchText = ref('')
const dbOrderBy = ref('')
const dbOrderDir = ref('asc')
const dbFilters = ref([])
dbFilters.value = [{ column: '', op: 'contains', value: '' }]
const dbGridColumns = ref([])
const dbGridSource = ref([])
const dbGridRenderKey = ref(0)
const dbFocusedCell = reactive({
  rowIndex: -1,
  columnName: '',
})
const dbCellEditor = reactive({
  visible: false,
  rowIndex: -1,
  columnName: '',
  dataType: '',
  originalValue: null,
  value: '',
  isNull: false,
  error: '',
})

const projects = ref([])
const selectedProjectKey = ref(TARGET_PROJECT_KEY)
const systemLoading = ref(false)
const systemError = ref('')
const systemMetrics = ref(null)
const systemAutoRefresh = ref(true)
const auditLoading = ref(false)
const auditError = ref('')
const auditEvents = ref([])
const auditStats = reactive({
  total: 0,
  by_category: {},
  by_action: {},
  by_user: {},
  by_page: {},
})
const auditFilters = reactive({
  days: 7,
  project_key: '',
  username: '',
  category: '',
  action: '',
  keyword: '',
  limit: 300,
})
const auditStatsCollapsed = ref(true)
const expandedAuditDetailKeys = ref(new Set())
const auditDevicesCollapsed = ref(true)
const auditDevicesLoading = ref(false)
const auditDevicesError = ref('')
const auditDeviceOverview = reactive({
  stats_since: '2026-12-09 00:00:00',
  total_accounts: 0,
  total_devices: 0,
  shared_alerts_count: 0,
  accounts: [],
  shared_devices: [],
})
const accountDeviceModalVisible = ref(false)
const accountDeviceLoading = ref(false)
const accountDeviceError = ref('')
const selectedDeviceAccount = reactive({
  username: '',
  unit: '',
  user_group: '',
})
const accountDeviceList = ref([])

function getAuditItemKey(item, index) {
  return item?.id || `${item?.ts || ''}-${index}`
}

function hasLongAuditDetail(item) {
  const text = item.target || (item.detail ? JSON.stringify(item.detail) : '')
  return text.length > 70
}

function isAuditDetailExpanded(key) {
  return expandedAuditDetailKeys.value.has(key)
}

function toggleExpandAuditDetail(key) {
  const nextSet = new Set(expandedAuditDetailKeys.value)
  if (nextSet.has(key)) {
    nextSet.delete(key)
  } else {
    nextSet.add(key)
  }
  expandedAuditDetailKeys.value = nextSet
}

function formatAuditDetail(item) {
  if (item.target) return item.target
  if (item.detail) {
    try {
      return typeof item.detail === 'string' ? item.detail : JSON.stringify(item.detail, null, 2)
    } catch (e) {
      return String(item.detail)
    }
  }
  return '-'
}

const auditMigrating = ref(false)
const auditMigrationDialogVisible = ref(false)
const auditInspectLoading = ref(false)
const auditMigrationInspect = reactive({
  files_count: 0,
  total_estimated_lines: 0,
  db_current_count: 0,
})
const auditMigrationFiles = ref([])
const auditMigrationResult = reactive({
  inserted_count: 0,
})

function resetAuditFilters() {
  auditFilters.days = 7
  auditFilters.project_key = ''
  auditFilters.username = ''
  auditFilters.category = ''
  auditFilters.action = ''
  auditFilters.keyword = ''
  reloadAuditData()
}

async function openAuditMigrationModal() {
  auditMigrationDialogVisible.value = true
  await runAuditMigrationInspect()
}

async function runAuditMigrationInspect() {
  if (auditInspectLoading.value) return
  auditInspectLoading.value = true
  try {
    const res = await inspectAdminAuditMigration()
    if (res?.ok) {
      auditMigrationInspect.files_count = res.files_count ?? 0
      auditMigrationInspect.total_estimated_lines = res.total_estimated_lines ?? 0
      auditMigrationInspect.db_current_count = res.db_current_count ?? 0
      auditMigrationFiles.value = Array.isArray(res.files) ? res.files : []
    }
  } catch (err) {
    console.error('Audit inspect error:', err)
    window.alert('预检历史日志文件失败: ' + (err.message || String(err)))
  } finally {
    auditInspectLoading.value = false
  }
}

async function startAuditMigrationExecution() {
  if (auditMigrating.value) return
  auditMigrating.value = true
  try {
    // 标记当前所有文件为写入中状态
    auditMigrationFiles.value.forEach((f) => {
      f.status = 'writing'
    })
    const res = await triggerAdminAuditMigration()
    if (res?.ok) {
      auditMigrationResult.inserted_count = res.inserted_count ?? 0
      if (Array.isArray(res.files) && res.files.length) {
        auditMigrationFiles.value = res.files
      } else {
        auditMigrationFiles.value.forEach((f) => {
          f.status = 'success'
        })
      }
      auditMigrationInspect.db_current_count = res.db_final_count ?? (auditMigrationInspect.db_current_count + (res.inserted_count ?? 0))
      window.alert(
        `🎉 历史日志数据全量迁移入库成功！\n\n` +
        `• 扫描历史文件数：${res.files_count ?? 0} 个\n` +
        `• 成功导入数据行：${res.inserted_count ?? 0} 条\n` +
        `• 数据库当前存量：${auditMigrationInspect.db_current_count} 条\n\n` +
        `${res.message || '历史数据已全部无损写入 PostgreSQL 数据库！'}`
      )
      await reloadAuditData()
    } else {
      auditMigrationFiles.value.forEach((f) => {
        f.status = 'error'
      })
      window.alert(`❌ 迁移失败：${res?.error || '未知错误'}`)
    }
  } catch (err) {
    console.error('Audit migration execution error:', err)
    auditMigrationFiles.value.forEach((f) => {
      f.status = 'error'
    })
    window.alert(`❌ 迁移请求失败：${err.message || String(err)}`)
  } finally {
    auditMigrating.value = false
  }
}

async function handleAuditMigration() {
  await openAuditMigrationModal()
}
const metricHistory = reactive({
  cpu: [],
  memory: [],
  disk: [],
  processCpu: [],
})
let systemTimer = null
const superMessage = ref('')
const terminalCommand = ref('')
const terminalCwd = ref('')
const terminalTimeout = ref(20)
const terminalResult = ref('')
const terminalRunning = ref(false)
const terminalOutputRef = ref(null)
const fileManagerPath = ref('/')
const fileManagerItems = ref([])
const fileManagerLoading = ref(false)
const fileManagerMessage = ref('')
const openedSuperFilePath = ref('')
const openedSuperFileContent = ref('')
const fileEditorDirty = ref(false)
const fileEditorLoading = ref(false)
const mkdirPath = ref('')
const moveSourcePath = ref('')
const moveDestinationPath = ref('')
const selectedCommandPreset = ref('')
const selectedSuperDirPath = ref(ROOT_SUPER_PATH)
const selectedSuperPaths = ref([])
const batchMoveDestination = ref('')
const uploadDragging = ref(false)
const uploadInputRef = ref(null)
const superContextMenu = reactive({
  visible: false,
  x: 0,
  y: 0,
  scope: '',
  item: null,
})
const superDirTreeRoots = ref([
  {
    key: ROOT_SUPER_PATH,
    path: ROOT_SUPER_PATH,
    name: ROOT_SUPER_PATH,
    expanded: false,
    loading: false,
    loaded: false,
    children: [],
  },
])
const superDirRows = computed(() => {
  const rows = []
  const visit = (nodes, depth) => {
    for (const node of nodes || []) {
      rows.push({ node, depth })
      if (node.expanded) {
        visit(node.children || [], depth + 1)
      }
    }
  }
  visit(superDirTreeRoots.value, 0)
  return rows
})
const superContextMenuItems = computed(() => {
  const item = superContextMenu.item
  if (!item) return []
  const isDir = Boolean(item?.is_dir)
  const rows = []
  rows.push({ key: 'open', label: isDir ? '进入目录' : '打开文件' })
  if (isDir) rows.push({ key: 'new_folder', label: '新建子目录' })
  rows.push({ key: 'rename', label: '重命名' })
  rows.push({ key: 'delete', label: '删除' })
  rows.push({ key: 'copy_path', label: '复制路径' })
  rows.push({ key: 'refresh', label: '刷新' })
  return rows
})
const selectedSuperPathSet = computed(() => new Set(selectedSuperPaths.value))
const selectedSuperCount = computed(() => selectedSuperPaths.value.length)
const isAllCurrentSelected = computed(() => {
  const items = fileManagerItems.value || []
  if (!items.length) return false
  return items.every((item) => selectedSuperPathSet.value.has(String(item?.path || '')))
})

const breadcrumbItems = computed(() => [
  { label: '项目选择', to: '/projects' },
  { label: '管理后台', to: null },
])

const canManageValidation = computed(() => auth.canManageValidationFor(TARGET_PROJECT_KEY))
const canManageAiSettings = computed(() => auth.canManageAiSettingsFor(TARGET_PROJECT_KEY))
const canManageCache = computed(() => auth.canPublishFor(TARGET_PROJECT_KEY))
const canManageSubmitPermissions = computed(() => Boolean(overview.value?.actions?.can_manage_submit_permissions))
const loadAiSettingsPayload = () => getAdminAiSettings()
const saveAiSettingsPayload = async (payload) => {
  const saved = await updateAdminAiSettings(payload)
  if (saved && typeof saved.show_chat_bubble === 'boolean') {
    chatBubbleOverride.value = saved.show_chat_bubble
  }
  return saved
}
const testAiSettingsPayload = (payload) => testAdminAiSettings(payload)

const filteredFiles = computed(() => {
  const keyword = fileSearch.value.trim().toLowerCase()
  if (!keyword) return files.value
  return files.value.filter((item) => String(item?.path || '').toLowerCase().includes(keyword))
})

const selectedDirectoryPath = computed(() => {
  const currentPath = String(selectedTreePath.value || '').trim()
  if (!currentPath) return ''
  if (selectedTreeType.value === 'folder') return currentPath
  const index = currentPath.lastIndexOf('/')
  return index >= 0 ? currentPath.slice(0, index) : ''
})

const canOpenSelectedFile = computed(() => {
  return selectedTreeType.value === 'file' && Boolean(selectedTreePath.value)
})

const fileTree = computed(() => {
  const roots = []
  const folderMap = new Map()

  const ensureFolder = (folderKey, folderName, parentChildren) => {
    const existing = folderMap.get(folderKey)
    if (existing) return existing
    const folderPath = String(folderKey || '').replace(/^folder:/, '')
    const node = { type: 'folder', key: folderKey, name: folderName, path: folderPath, children: [] }
    folderMap.set(folderKey, node)
    parentChildren.push(node)
    return node
  }

  const ensureFolderPath = (folderPath) => {
    const normalized = String(folderPath || '').trim()
    if (!normalized) return null
    const parts = normalized.split('/').filter(Boolean)
    if (!parts.length) return null
    let parentChildren = roots
    let accum = ''
    let currentNode = null
    for (const part of parts) {
      accum = accum ? `${accum}/${part}` : part
      currentNode = ensureFolder(`folder:${accum}`, part, parentChildren)
      parentChildren = currentNode.children
    }
    return currentNode
  }

  for (const dir of directories.value) {
    ensureFolderPath(dir)
  }

  for (const item of filteredFiles.value) {
    const fullPath = String(item?.path || '')
    if (!fullPath) continue
    const parts = fullPath.split('/').filter(Boolean)
    if (!parts.length) continue

    let parentChildren = roots
    let accum = ''
    for (let index = 0; index < parts.length; index += 1) {
      const part = parts[index]
      const isLast = index === parts.length - 1
      accum = accum ? `${accum}/${part}` : part
      if (isLast) {
        parentChildren.push({ type: 'file', key: `file:${fullPath}`, name: part, path: fullPath })
      } else {
        const folderNode = ensureFolderPath(accum) || ensureFolder(`folder:${accum}`, part, parentChildren)
        parentChildren = folderNode.children
      }
    }
  }

  const sortNodes = (nodes) => {
    nodes.sort((a, b) => {
      if (a.type !== b.type) return a.type === 'folder' ? -1 : 1
      return a.name.localeCompare(b.name, 'zh-CN')
    })
    for (const node of nodes) {
      if (node.type === 'folder') sortNodes(node.children)
    }
  }
  sortNodes(roots)
  return roots
})

const visibleTreeRows = computed(() => {
  const rows = []
  const visit = (nodes, depth) => {
    for (const node of nodes) {
      if (node.type === 'folder') {
        const expanded = expandedFolderKeys.value.has(node.key)
        rows.push({ type: 'folder', key: node.key, name: node.name, path: node.path, depth, expanded })
        if (expanded) visit(node.children, depth + 1)
      } else {
        rows.push({ type: 'file', key: node.key, name: node.name, path: node.path, depth })
      }
    }
  }
  visit(fileTree.value, 0)
  return rows
})

const cacheJobStatus = computed(() => {
  const job = overview.value?.cache_publish_job || {}
  const status = job.status
  if (!status) return '暂无任务'
  const total = Number(job.total || 0)
  const processed = Number(job.processed || 0)
  const label = job.current_label ? `，${job.current_label}` : ''
  return `${status}（${processed}/${total}${label}）`
})
const getCacheWorkerOrder = (status) => {
  if (status === 'running') return 0
  if (status === 'failed') return 1
  if (status === 'aborted') return 2
  if (status === 'pending') return 3
  if (status === 'completed') return 4
  return 5
}
const cacheWorkerGroups = computed(() => {
  const groups = overview.value?.cache_publish_job?.worker_groups
  if (!Array.isArray(groups)) return []
  return groups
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
})
const cacheJobLogs = computed(() => {
  const logs = overview.value?.cache_publish_job?.logs
  if (!Array.isArray(logs)) return []
  return logs.slice(-20)
})
const formatCacheWorkerStatus = (status) => {
  if (status === 'running') return '进行中'
  if (status === 'completed') return '已完成'
  if (status === 'failed') return '失败'
  if (status === 'aborted') return '已中止'
  return '待执行'
}
const dbPkSet = computed(() => new Set((dbPkColumns.value || []).map((x) => String(x || ''))))
const dbColumnTypeMap = computed(() => {
  const map = {}
  for (const col of dbColumns.value || []) {
    const name = String(col?.name || '')
    if (!name) continue
    map[name] = String(col?.data_type || '').toLowerCase()
  }
  return map
})
const dbDirtyStats = computed(() => {
  const updates = collectDbUpdates()
  const dirtyCells = updates.reduce((total, item) => total + Object.keys(item?.changes || {}).length, 0)
  return { dirtyRows: updates.length, dirtyCells, updates }
})
const isCurrentDbCellDirty = computed(() => {
  return isDbCellDirty(dbCellEditor.rowIndex, dbCellEditor.columnName)
})

function asTopList(record, limit = 5) {
  if (!record || typeof record !== 'object') return []
  return Object.entries(record)
    .map(([key, value]) => ({ key, value: Number(value) || 0 }))
    .sort((a, b) => b.value - a.value)
    .slice(0, limit)
}

const topCategoryStats = computed(() => asTopList(auditStats.by_category, 6))
const topActionStats = computed(() => asTopList(auditStats.by_action, 6))
const topUserStats = computed(() => asTopList(auditStats.by_user, 6))

function actionLabel(flag) {
  return flag ? '已授权' : '未授权'
}

function formatPercent(value) {
  const n = Number(value)
  if (!Number.isFinite(n)) return '—'
  return `${n.toFixed(2)}%`
}

function formatBytes(value) {
  const n = Number(value)
  if (!Number.isFinite(n) || n < 0) return '—'
  const units = ['B', 'KB', 'MB', 'GB', 'TB']
  let size = n
  let idx = 0
  while (size >= 1024 && idx < units.length - 1) {
    size /= 1024
    idx += 1
  }
  return `${size.toFixed(size >= 100 || idx === 0 ? 0 : 2)} ${units[idx]}`
}

function formatUptime(value) {
  const total = Number(value)
  if (!Number.isFinite(total) || total < 0) return '—'
  const day = Math.floor(total / 86400)
  const hour = Math.floor((total % 86400) / 3600)
  const minute = Math.floor((total % 3600) / 60)
  const second = Math.floor(total % 60)
  if (day > 0) return `${day}天 ${hour}时 ${minute}分`
  if (hour > 0) return `${hour}时 ${minute}分 ${second}秒`
  if (minute > 0) return `${minute}分 ${second}秒`
  return `${second}秒`
}

function formatEast8Time(value) {
  const raw = String(value || '').trim()
  if (!raw) return '—'
  const date = new Date(raw)
  if (Number.isNaN(date.getTime())) return raw
  const parts = new Intl.DateTimeFormat('zh-CN', {
    timeZone: 'Asia/Shanghai',
    year: 'numeric',
    month: '2-digit',
    day: '2-digit',
    hour: '2-digit',
    minute: '2-digit',
    second: '2-digit',
    hour12: false,
  }).formatToParts(date)
  const pick = (type) => parts.find((item) => item.type === type)?.value || ''
  return `${pick('year')}-${pick('month')}-${pick('day')} ${pick('hour')}:${pick('minute')}:${pick('second')}`
}

function pushHistory(arr, value) {
  const n = Number(value)
  if (!Number.isFinite(n)) return
  arr.push(Math.max(0, Math.min(100, n)))
  if (arr.length > METRIC_HISTORY_LIMIT) {
    arr.splice(0, arr.length - METRIC_HISTORY_LIMIT)
  }
}

function updateMetricHistory(metrics) {
  if (!metrics || typeof metrics !== 'object') return
  pushHistory(metricHistory.cpu, metrics?.cpu?.percent)
  pushHistory(metricHistory.memory, metrics?.memory?.percent)
  pushHistory(metricHistory.disk, metrics?.disk?.percent)
  pushHistory(metricHistory.processCpu, metrics?.process?.cpu_percent)
}

function sparkPoints(series) {
  if (!Array.isArray(series) || series.length === 0) return ''
  const width = 160
  const height = 44
  const xStep = series.length <= 1 ? 0 : width / (series.length - 1)
  return series
    .map((value, index) => {
      const x = index * xStep
      const y = height - (Math.max(0, Math.min(100, Number(value))) / 100) * height
      return `${x.toFixed(2)},${y.toFixed(2)}`
    })
    .join(' ')
}

function toggleFolder(folderKey) {
  const next = new Set(expandedFolderKeys.value)
  if (next.has(folderKey)) next.delete(folderKey)
  else next.add(folderKey)
  expandedFolderKeys.value = next
}

function onTreeRowClick(row) {
  selectedTreeType.value = String(row?.type || '')
  selectedTreePath.value = String(row?.path || '')
  if (row.type === 'folder') {
    toggleFolder(row.key)
    return
  }
}

function onTreeRowDblClick(row) {
  if (row?.type !== 'file') return
  openFileEditor(row.path)
}

function triggerFileUpload() {
  if (!selectedDirectoryPath.value || fileListLoading.value || fileUploading.value || fileDeleting.value) return
  adminFileUploadInputRef.value?.click()
}

async function handleAdminFileUpload(event) {
  const target = event?.target
  const selected = target?.files?.[0]
  if (target) target.value = ''
  if (!selected || !selectedDirectoryPath.value) return
  fileUploading.value = true
  fileMessage.value = ''
  try {
    const payload = await uploadAdminFile(selectedDirectoryPath.value, selected)
    const successMessage = payload?.overwritten
      ? `上传成功，已覆盖：${payload.path || ''}`
      : `上传成功：${payload.path || ''}`
    selectedTreeType.value = 'file'
    selectedTreePath.value = String(payload?.path || '')
    selectedFilePath.value = String(payload?.path || '')
    await loadDirectories()
    fileMessage.value = successMessage
  } catch (err) {
    console.error(err)
    fileMessage.value = err instanceof Error ? err.message : '上传文件失败'
  } finally {
    fileUploading.value = false
  }
}

function openSelectedFileEditor() {
  if (!canOpenSelectedFile.value) return
  openFileEditor(selectedTreePath.value)
}

async function deleteSelectedTreeNode() {
  const nodeType = String(selectedTreeType.value || '')
  const nodePath = String(selectedTreePath.value || '')
  if (!nodeType || !nodePath || fileUploading.value || fileDeleting.value || fileListLoading.value) return
  const label = nodeType === 'folder' ? '目录' : '文件'
  const ok = window.confirm(`确认删除所选${label}“${nodePath}”？${nodeType === 'folder' ? '仅支持删除空目录。' : '该操作不可撤销。'}`)
  if (!ok) return
  fileDeleting.value = true
  fileMessage.value = ''
  try {
    if (nodeType === 'folder') {
      await deleteAdminDirectory(nodePath)
    } else {
      await deleteAdminFile(nodePath)
      if (selectedFilePath.value === nodePath) {
        selectedFilePath.value = ''
      }
    }
    selectedTreeType.value = ''
    selectedTreePath.value = ''
    await loadDirectories()
    fileMessage.value = `删除成功：${nodePath}`
  } catch (err) {
    console.error(err)
    fileMessage.value = err instanceof Error ? err.message : `删除${label}失败`
  } finally {
    fileDeleting.value = false
  }
}

async function loadProjectSettings() {
  if (selectedProjectKey.value !== TARGET_PROJECT_KEY) return
  loading.value = true
  errorMessage.value = ''
  try {
    const payload = await getAdminOverview(TARGET_PROJECT_KEY)
    overview.value = payload
    validationMasterEnabled.value = Boolean(payload?.validation?.master_enabled)
    await syncDashboardBizDate({ silent: true })
  } catch (err) {
    console.error(err)
    errorMessage.value = err instanceof Error ? err.message : '加载管理后台失败'
  } finally {
    loading.value = false
  }
}

async function loadSubmitPermissions() {
  if (selectedProjectKey.value !== TARGET_PROJECT_KEY) return
  submitPermissionLoading.value = true
  submitPermissionMessage.value = ''
  try {
    const payload = await getAdminProjectSubmitPermissions(TARGET_PROJECT_KEY)
    submitPermissionRows.value = Array.isArray(payload?.groups) ? payload.groups : []
  } catch (err) {
    console.error(err)
    submitPermissionMessage.value =
      err instanceof Error ? err.message : '加载提交权限列表失败'
  } finally {
    submitPermissionLoading.value = false
  }
}

async function loadPageAccessGroups() {
  if (selectedProjectKey.value !== TARGET_PROJECT_KEY) return
  pageAccessGroupLoading.value = true
  pageAccessGroupMessage.value = ''
  try {
    const payload = await getAdminProjectPageAccessGroups(
      MONTHLY_DATA_SHOW_PROJECT_KEY,
      MONTHLY_DATA_SHOW_QUERY_TOOL_PAGE_KEY,
    )
    pageAccessGroupRows.value = Array.isArray(payload?.groups) ? payload.groups : []
  } catch (err) {
    console.error(err)
    pageAccessGroupMessage.value =
      err instanceof Error ? err.message : '加载页面访问用户组列表失败'
  } finally {
    pageAccessGroupLoading.value = false
  }
}

async function syncDashboardBizDate(options = {}) {
  if (!canManageCache.value) return
  const silent = Boolean(options?.silent)
  bizDateLoading.value = true
  if (!silent) temperatureImportMessage.value = ''
  try {
    const payload = await getProjectDashboardBizDate(TARGET_PROJECT_KEY)
    const next = typeof payload?.set_biz_date === 'string' ? payload.set_biz_date.trim() : ''
    dashboardBizDate.value = next
    refreshDate.value = next
    if (!silent && next) temperatureImportMessage.value = `业务日期已同步：${next}`
  } catch (err) {
    console.error(err)
    if (!silent) temperatureImportMessage.value = err instanceof Error ? err.message : '读取业务日期失败'
  } finally {
    bizDateLoading.value = false
  }
}

async function selectProject(projectKey) {
  selectedProjectKey.value = String(projectKey || '')
  if (selectedProjectKey.value === TARGET_PROJECT_KEY) {
    await loadProjectSettings()
    await loadSubmitPermissions()
    await loadPageAccessGroups()
    if (canManageValidation.value) {
      const payload = await getAdminValidationMasterSwitch()
      validationMasterEnabled.value = Boolean(payload?.validation_enabled)
    }
  }
}

async function toggleSubmitPermission(row) {
  const groupName = String(row?.group_name || '')
  if (!groupName) return
  submitPermissionSavingGroup.value = groupName
  submitPermissionMessage.value = ''
  try {
    const payload = await setAdminProjectSubmitPermission(
      TARGET_PROJECT_KEY,
      groupName,
      !Boolean(row?.can_submit),
    )
    const target = submitPermissionRows.value.find((item) => item.group_name === groupName)
    if (target) {
      target.can_submit = Boolean(payload?.can_submit)
    }
    submitPermissionMessage.value = `${groupName} 提交权限已${Boolean(payload?.can_submit) ? '开启' : '关闭'}`
  } catch (err) {
    console.error(err)
    submitPermissionMessage.value =
      err instanceof Error ? err.message : '更新提交权限失败'
  } finally {
    submitPermissionSavingGroup.value = ''
  }
}

async function setAllSubmitPermissions(nextValue) {
  const desired = Boolean(nextValue)
  const pendingType = desired ? 'enable' : 'disable'
  const targets = submitPermissionRows.value.filter((row) => Boolean(row?.can_submit) !== desired)
  if (!targets.length) {
    submitPermissionMessage.value = desired ? '所有用户组当前都已开启提交权限' : '所有用户组当前都已关闭提交权限'
    return
  }
  submitPermissionBulkPending.value = pendingType
  submitPermissionMessage.value = ''
  try {
    for (const row of targets) {
      const payload = await setAdminProjectSubmitPermission(
        TARGET_PROJECT_KEY,
        row.group_name,
        desired,
      )
      const target = submitPermissionRows.value.find((item) => item.group_name === row.group_name)
      if (target) {
        target.can_submit = Boolean(payload?.can_submit)
      }
    }
    submitPermissionMessage.value = `已${desired ? '开启' : '关闭'} ${targets.length} 个用户组的提交权限`
  } catch (err) {
    console.error(err)
    submitPermissionMessage.value =
      err instanceof Error ? err.message : `批量${desired ? '开启' : '关闭'}提交权限失败`
  } finally {
    submitPermissionBulkPending.value = ''
  }
}

async function togglePageAccessGroup(row) {
  const groupName = String(row?.group_name || '')
  if (!groupName) return
  pageAccessGroupSavingName.value = groupName
  pageAccessGroupMessage.value = ''
  try {
    const payload = await setAdminProjectPageAccessGroup(
      MONTHLY_DATA_SHOW_PROJECT_KEY,
      MONTHLY_DATA_SHOW_QUERY_TOOL_PAGE_KEY,
      groupName,
      !Boolean(row?.has_access),
    )
    const target = pageAccessGroupRows.value.find((item) => item.group_name === groupName)
    if (target) {
      target.has_access = Boolean(payload?.has_access)
    }
    pageAccessGroupMessage.value = `${groupName} 页面访问权限已${Boolean(payload?.has_access) ? '开启' : '关闭'}`
  } catch (err) {
    console.error(err)
    pageAccessGroupMessage.value =
      err instanceof Error ? err.message : '更新页面访问权限失败'
  } finally {
    pageAccessGroupSavingName.value = ''
  }
}

async function setAllPageAccessGroups(nextValue) {
  const desired = Boolean(nextValue)
  const pendingType = desired ? 'enable' : 'disable'
  const targets = pageAccessGroupRows.value.filter((row) => Boolean(row?.has_access) !== desired)
  if (!targets.length) {
    pageAccessGroupMessage.value = desired ? '所有用户组当前都已开启访问权限' : '所有用户组当前都已关闭访问权限'
    return
  }
  pageAccessGroupBulkPending.value = pendingType
  pageAccessGroupMessage.value = ''
  try {
    for (const row of targets) {
      const payload = await setAdminProjectPageAccessGroup(
        MONTHLY_DATA_SHOW_PROJECT_KEY,
        MONTHLY_DATA_SHOW_QUERY_TOOL_PAGE_KEY,
        row.group_name,
        desired,
      )
      const target = pageAccessGroupRows.value.find((item) => item.group_name === row.group_name)
      if (target) {
        target.has_access = Boolean(payload?.has_access)
      }
    }
    pageAccessGroupMessage.value = `已${desired ? '开启' : '关闭'} ${targets.length} 个用户组的页面访问权限`
  } catch (err) {
    console.error(err)
    pageAccessGroupMessage.value =
      err instanceof Error ? err.message : `批量${desired ? '开启' : '关闭'}页面访问权限失败`
  } finally {
    pageAccessGroupBulkPending.value = ''
  }
}

function openAiSettingsDialog() {
  if (!canManageAiSettings.value) return
  aiSettingsDialogVisible.value = true
}

async function loadProjects() {
  try {
    const payload = await listAdminProjects()
    projects.value = Array.isArray(payload?.projects) ? payload.projects : []
    const hasTarget = projects.value.some((item) => item.project_key === TARGET_PROJECT_KEY)
    if (!hasTarget) {
      projects.value.unshift({ project_key: TARGET_PROJECT_KEY, project_name: '2025-2026供暖期生产日报' })
    }
  } catch (err) {
    console.error(err)
    projects.value = [{ project_key: TARGET_PROJECT_KEY, project_name: '2025-2026供暖期生产日报' }]
  }
}

async function loadDirectories() {
  fileListLoading.value = true
  fileMessage.value = ''
  try {
    const payload = await listAdminFileDirectories()
    const allDirectories = Array.isArray(payload?.directories) ? payload.directories : []
    directories.value = allDirectories

    const merged = new Map()
    const failed = []
    const results = await Promise.allSettled(
      allDirectories.map(async (dir) => {
        const resp = await listAdminFiles(dir)
        const rows = Array.isArray(resp?.files) ? resp.files : []
        return { dir, rows }
      }),
    )
    for (const result of results) {
      if (result.status === 'fulfilled') {
        for (const row of result.value.rows) {
          const key = String(row?.path || '')
          if (!key) continue
          merged.set(key, row)
        }
      } else {
        failed.push(String(result.reason?.message || '未知错误'))
      }
    }
    files.value = Array.from(merged.values())
    expandedFolderKeys.value = new Set(
      allDirectories.map((dir) => `folder:${String(dir || '').trim()}`).filter(Boolean),
    )
    if (failed.length) {
      fileMessage.value = `部分目录读取失败：${failed[0]}`
    }
  } catch (err) {
    console.error(err)
    files.value = []
    fileMessage.value = err instanceof Error ? err.message : '目录读取失败'
  } finally {
    fileListLoading.value = false
  }
}

function isDbPkColumn(columnName) {
  return dbPkSet.value.has(String(columnName || ''))
}

function buildDbRowKey(row, fallbackIndex = 0) {
  const pkCols = dbPkColumns.value || []
  if (!pkCols.length) {
    return `row:${fallbackIndex}`
  }
  return pkCols.map((col) => `${col}=${JSON.stringify(row?.[col] ?? null)}`).join('|')
}

function isDbJsonType(dataType) {
  return String(dataType || '').toLowerCase().includes('json')
}

function isDbBooleanType(dataType) {
  return String(dataType || '').toLowerCase().includes('bool')
}

function isDbNumericType(dataType) {
  const type = String(dataType || '').toLowerCase()
  return ['int', 'numeric', 'double', 'real', 'decimal'].some((token) => type.includes(token))
}

function isDbDateType(dataType) {
  const type = String(dataType || '').toLowerCase()
  return type.includes('date') || type.includes('time')
}

function cloneDbValue(value) {
  if (value === null || value === undefined || typeof value !== 'object') return value
  try {
    return JSON.parse(JSON.stringify(value))
  } catch (_error) {
    return value
  }
}

function formatDbEditorValue(value) {
  if (value === null || value === undefined) return ''
  if (typeof value === 'object') {
    try {
      return JSON.stringify(value, null, 2)
    } catch (_error) {
      return String(value)
    }
  }
  return String(value)
}

function formatDbGridValue(value) {
  if (value === null || value === undefined) return ''
  if (typeof value === 'object') {
    try {
      return JSON.stringify(value)
    } catch (_error) {
      return String(value)
    }
  }
  return String(value)
}

function formatDbValueSummary(value) {
  if (value === null || value === undefined) return 'NULL'
  const text = formatDbGridValue(value)
  return `${text.length} 个字符`
}

function getDbColumnMeta(columnName) {
  return (dbColumns.value || []).find((item) => String(item?.name || '') === String(columnName || '')) || null
}

function isDbCellDirty(rowIndex, columnName) {
  if (rowIndex < 0 || !columnName || isDbPkColumn(columnName)) return false
  const original = dbRowsOriginal.value?.[rowIndex]
  const draft = dbRowsDraft.value?.[rowIndex]
  const meta = getDbColumnMeta(columnName)
  if (!original || !draft || !meta) return false
  const normalizedDraft = normalizeDbDraftValue(draft[columnName], meta.data_type)
  return JSON.stringify(original[columnName]) !== JSON.stringify(normalizedDraft)
}

function estimateDbColumnWidth(column) {
  const name = String(column?.name || '')
  const type = String(column?.data_type || '').toLowerCase()
  const sampleRows = (dbRowsDraft.value || []).slice(0, 40)
  let longest = Array.from(name).length + (isDbPkColumn(name) ? 5 : 0)
  for (const row of sampleRows) {
    const text = formatDbGridValue(row?.[name])
    longest = Math.max(longest, Math.min(Array.from(text).length, 46))
  }
  const measured = longest * 7.2 + 34
  if (isDbBooleanType(type)) return 100
  if (isDbDateType(type)) return Math.max(176, Math.min(220, measured))
  if (isDbNumericType(type)) return Math.max(120, Math.min(180, measured))
  if (isDbJsonType(type) || type.includes('text')) return Math.max(210, Math.min(320, measured))
  return Math.max(140, Math.min(280, measured))
}

function buildDbGridColumns() {
  return (dbColumns.value || []).map((column) => {
    const columnName = String(column?.name || '')
    const dataType = String(column?.data_type || '')
    const isPk = isDbPkColumn(columnName)
    return {
      prop: columnName,
      name: isPk ? `${columnName}  PK` : columnName,
      size: estimateDbColumnWidth(column),
      minSize: isPk ? 120 : 100,
      maxSize: 420,
      readonly: isPk,
      pin: isPk ? 'colPinStart' : undefined,
      columnProperties: () => ({
        title: `${columnName}（${dataType || 'unknown'}）`,
      }),
      cellProperties: ({ rowIndex, value }) => ({
        className: isDbCellDirty(rowIndex, columnName)
          ? 'db-grid-cell db-grid-cell--dirty'
          : 'db-grid-cell',
        title: value === '' ? '空值或 NULL；双击可打开完整编辑' : String(value),
      }),
    }
  })
}

function refreshDbGrid(options = {}) {
  const { rebuildColumns = true, forceRender = true } = options
  dbGridSource.value = (dbRowsDraft.value || []).map((row, rowIndex) => {
    const mapped = {
      __dbRowIndex: rowIndex,
      __dbRowKey: buildDbRowKey(row, rowIndex),
    }
    for (const column of dbColumns.value || []) {
      const columnName = String(column?.name || '')
      if (!columnName) continue
      mapped[columnName] = formatDbGridValue(row?.[columnName])
    }
    return mapped
  })
  if (rebuildColumns) {
    dbGridColumns.value = buildDbGridColumns()
  } else {
    dbGridColumns.value = [...buildDbGridColumns()]
  }
  if (forceRender) {
    dbGridRenderKey.value += 1
  }
}

function syncDbGridCell(rowIndex, columnName) {
  const source = [...(dbGridSource.value || [])]
  if (!source[rowIndex]) return
  source[rowIndex] = {
    ...source[rowIndex],
    [columnName]: formatDbGridValue(dbRowsDraft.value?.[rowIndex]?.[columnName]),
  }
  dbGridSource.value = source
  dbGridColumns.value = [...buildDbGridColumns()]
}

function applyDbGridEdit(rowIndex, columnName, value) {
  if (rowIndex < 0 || !columnName || isDbPkColumn(columnName)) return
  const row = dbRowsDraft.value?.[rowIndex]
  if (!row || !getDbColumnMeta(columnName)) return
  dbRowsDraft.value[rowIndex] = {
    ...row,
    [columnName]: value,
  }
  dbFocusedCell.rowIndex = rowIndex
  dbFocusedCell.columnName = columnName
}

function handleDbGridFocus(event) {
  const detail = event?.detail || {}
  const columnName = String(detail?.column?.prop || '')
  if (!columnName || !getDbColumnMeta(columnName)) return
  dbFocusedCell.rowIndex = Number(detail.rowIndex)
  dbFocusedCell.columnName = columnName
}

function handleDbGridAfterEdit(event) {
  const detail = event?.detail || {}
  if (Number.isInteger(detail.rowIndex) && detail.prop !== undefined) {
    applyDbGridEdit(Number(detail.rowIndex), String(detail.prop), detail.val)
    dbGridColumns.value = [...buildDbGridColumns()]
    return
  }
  if (detail.data && typeof detail.data === 'object') {
    for (const [rowKey, changes] of Object.entries(detail.data)) {
      const rowIndex = Number(rowKey)
      if (!Number.isInteger(rowIndex) || !changes || typeof changes !== 'object') continue
      for (const [columnName, value] of Object.entries(changes)) {
        applyDbGridEdit(rowIndex, columnName, value)
      }
    }
    dbGridColumns.value = [...buildDbGridColumns()]
  }
}

function openFocusedDbCellEditor() {
  const rowIndex = Number(dbFocusedCell.rowIndex)
  const columnName = String(dbFocusedCell.columnName || '')
  const draft = dbRowsDraft.value?.[rowIndex]
  const original = dbRowsOriginal.value?.[rowIndex]
  const meta = getDbColumnMeta(columnName)
  if (!draft || !original || !meta) return
  const currentValue = draft[columnName]
  dbCellEditor.visible = true
  dbCellEditor.rowIndex = rowIndex
  dbCellEditor.columnName = columnName
  dbCellEditor.dataType = String(meta.data_type || '')
  dbCellEditor.originalValue = cloneDbValue(original[columnName])
  dbCellEditor.value = formatDbEditorValue(currentValue)
  dbCellEditor.isNull = currentValue === null || currentValue === undefined
  dbCellEditor.error = ''
}

function closeDbCellEditor() {
  dbCellEditor.visible = false
  dbCellEditor.error = ''
}

function formatDbCellJson() {
  try {
    const parsed = JSON.parse(String(dbCellEditor.value || ''))
    dbCellEditor.value = JSON.stringify(parsed, null, 2)
    dbCellEditor.error = ''
  } catch (_error) {
    dbCellEditor.error = 'JSON 格式不正确，请修正后再应用。'
  }
}

function applyDbCellEditor() {
  const rowIndex = Number(dbCellEditor.rowIndex)
  const columnName = String(dbCellEditor.columnName || '')
  const row = dbRowsDraft.value?.[rowIndex]
  if (!row || !columnName || isDbPkColumn(columnName)) return
  let nextValue = dbCellEditor.isNull ? null : dbCellEditor.value
  if (!dbCellEditor.isNull && isDbJsonType(dbCellEditor.dataType)) {
    try {
      nextValue = JSON.parse(String(dbCellEditor.value || ''))
    } catch (_error) {
      dbCellEditor.error = 'JSON 格式不正确，请修正后再应用。'
      return
    }
  }
  dbRowsDraft.value[rowIndex] = {
    ...row,
    [columnName]: nextValue,
  }
  syncDbGridCell(rowIndex, columnName)
  closeDbCellEditor()
}

function resetCurrentDbCell() {
  const rowIndex = Number(dbCellEditor.rowIndex)
  const columnName = String(dbCellEditor.columnName || '')
  const row = dbRowsDraft.value?.[rowIndex]
  const original = dbRowsOriginal.value?.[rowIndex]
  if (!row || !original || !columnName || isDbPkColumn(columnName)) return
  dbRowsDraft.value[rowIndex] = {
    ...row,
    [columnName]: cloneDbValue(original[columnName]),
  }
  syncDbGridCell(rowIndex, columnName)
  openFocusedDbCellEditor()
}

function resetAllDbChanges() {
  if (!dbDirtyStats.value.dirtyCells) return
  if (typeof window !== 'undefined' && !window.confirm('确定撤销当前表格中的全部未保存修改吗？')) return
  dbRowsDraft.value = (dbRowsOriginal.value || []).map((row) => {
    const cloned = {}
    for (const [key, value] of Object.entries(row || {})) {
      cloned[key] = cloneDbValue(value)
    }
    return cloned
  })
  closeDbCellEditor()
  refreshDbGrid()
  dbMessage.value = '已撤销全部未保存修改'
}

function normalizeDbDraftValue(rawValue, dataType) {
  const type = String(dataType || '').toLowerCase()
  if (rawValue === null || rawValue === undefined) return null
  if (typeof rawValue !== 'string') return rawValue
  const text = rawValue.trim()
  if (!text) {
    if (type.includes('char') || type.includes('text')) return ''
    return null
  }
  if (type.includes('int') || type.includes('numeric') || type.includes('double') || type.includes('real') || type.includes('decimal')) {
    const value = Number(text)
    return Number.isFinite(value) ? value : rawValue
  }
  if (type.includes('bool')) {
    const lowered = text.toLowerCase()
    if (['true', 't', '1', 'yes', 'y'].includes(lowered)) return true
    if (['false', 'f', '0', 'no', 'n'].includes(lowered)) return false
    return rawValue
  }
  if (type.includes('json')) {
    try {
      return JSON.parse(text)
    } catch (_error) {
      return rawValue
    }
  }
  return rawValue
}

function createDbFilterItem() {
  return { column: '', op: 'contains', value: '' }
}

function normalizeDbQueryFilters() {
  const normalized = []
  for (const raw of dbFilters.value || []) {
    const column = String(raw?.column || '').trim()
    const op = String(raw?.op || '').trim()
    const value = raw?.value ?? ''
    if (!column || !op) continue
    if (op !== 'is_null' && op !== 'not_null' && String(value).trim() === '') continue
    normalized.push({ column, op, value })
  }
  return normalized
}

function addDbFilterRow() {
  dbFilters.value = [...(dbFilters.value || []), createDbFilterItem()]
}

function removeDbFilterRow(index) {
  const rows = [...(dbFilters.value || [])]
  if (index < 0 || index >= rows.length) return
  rows.splice(index, 1)
  dbFilters.value = rows.length ? rows : [createDbFilterItem()]
}

function resetDbFilters() {
  dbFilters.value = [createDbFilterItem()]
}

function collectDbUpdates() {
  const originalRows = dbRowsOriginal.value || []
  const draftRows = dbRowsDraft.value || []
  const updates = []
  const maxLen = Math.min(originalRows.length, draftRows.length)
  for (let idx = 0; idx < maxLen; idx += 1) {
    const original = originalRows[idx] || {}
    const draft = draftRows[idx] || {}
    const key = {}
    let keyValid = true
    for (const pk of dbPkColumns.value || []) {
      if (!(pk in original)) {
        keyValid = false
        break
      }
      key[pk] = original[pk]
    }
    if (!keyValid) continue
    const changes = {}
    for (const col of dbColumns.value || []) {
      const colName = String(col?.name || '')
      if (!colName || isDbPkColumn(colName)) continue
      const oldValue = original[colName]
      const newValue = normalizeDbDraftValue(draft[colName], col?.data_type)
      if (JSON.stringify(oldValue) === JSON.stringify(newValue)) continue
      changes[colName] = newValue
    }
    if (Object.keys(changes).length > 0) {
      updates.push({ key, changes })
    }
  }
  return updates
}

async function loadDbTables() {
  dbMessage.value = ''
  try {
    const payload = await listAdminDbTables()
    const tables = Array.isArray(payload?.tables) ? payload.tables : []
    dbTables.value = tables
    if (payload?.db_info) {
      dbInfo.value = payload.db_info
    }
    dbTableMetaMap.value = payload?.table_meta_map || {}
    const rawMap = payload?.schema_tables_map || {}
    const rawSchemas = Array.isArray(payload?.schemas) ? payload.schemas : Object.keys(rawMap)
    
    dbSchemaTablesMap.value = rawMap
    dbSchemas.value = rawSchemas

    if (rawSchemas.length === 0) {
      dbSelectedSchema.value = ''
      dbSelectedTableName.value = ''
      return
    }

    if (!dbSelectedSchema.value || !rawSchemas.includes(dbSelectedSchema.value)) {
      dbSelectedSchema.value = rawSchemas.includes('public') ? 'public' : rawSchemas[0]
    }

    const tablesInSchema = rawMap[dbSelectedSchema.value] || []
    if (!dbSelectedTableName.value || !tablesInSchema.includes(dbSelectedTableName.value)) {
      dbSelectedTableName.value = tablesInSchema[0] || ''
    }
  } catch (err) {
    console.error(err)
    dbMessage.value = err instanceof Error ? err.message : '加载数据库表失败'
  }
}

function onSchemaChange() {
  const tables = dbSchemaTablesMap.value[dbSelectedSchema.value] || []
  dbSelectedTableName.value = tables[0] || ''
  onTableNameChange()
}

function onTableNameChange() {
  dbOffset.value = 0
  dbOrderBy.value = ''
  dbFocusedCell.rowIndex = -1
  dbFocusedCell.columnName = ''
  closeDbCellEditor()
  resetDbFilters()
  if (dbSelectedTable.value) {
    loadDbRows()
  }
}

async function loadDbRows() {
  if (!dbSelectedTable.value) {
    dbMessage.value = '请先选择数据表'
    return
  }
  dbLoading.value = true
  dbMessage.value = ''
  try {
    const payload = await queryAdminDbTable({
      table: dbSelectedTable.value,
      limit: dbLimit.value,
      offset: dbOffset.value,
      search: dbSearchText.value,
      filters: normalizeDbQueryFilters(),
      order_by: dbOrderBy.value,
      order_dir: dbOrderDir.value,
    })
    dbColumns.value = Array.isArray(payload?.columns) ? payload.columns : []
    dbPkColumns.value = Array.isArray(payload?.pk_columns) ? payload.pk_columns : []
    const validColumns = new Set(dbColumns.value.map((x) => String(x?.name || '')))
    if (dbOrderBy.value && !validColumns.has(dbOrderBy.value)) {
      dbOrderBy.value = ''
    }
    const rows = Array.isArray(payload?.rows) ? payload.rows : []
    dbRowsOriginal.value = rows
    dbRowsDraft.value = rows.map((row) => ({ ...row }))
    dbTotal.value = Number(payload?.total || 0)
    dbFocusedCell.rowIndex = -1
    dbFocusedCell.columnName = ''
    closeDbCellEditor()
    refreshDbGrid()
    dbMessage.value = `已加载 ${rows.length} 行（总计 ${dbTotal.value}）`
  } catch (err) {
    console.error(err)
    dbRowsOriginal.value = []
    dbRowsDraft.value = []
    dbColumns.value = []
    dbPkColumns.value = []
    dbGridColumns.value = []
    dbGridSource.value = []
    dbGridRenderKey.value += 1
    dbTotal.value = 0
    dbMessage.value = err instanceof Error ? err.message : '读取表数据失败'
  } finally {
    dbLoading.value = false
  }
}

async function saveDbRows() {
  if (!dbSelectedTable.value) return
  const updates = collectDbUpdates()
  if (!updates.length) {
    dbMessage.value = '没有可保存的修改'
    return
  }
  dbSaving.value = true
  try {
    const payload = await batchUpdateAdminDbTable({
      table: dbSelectedTable.value,
      updates,
    })
    const failedCount = Array.isArray(payload?.failed) ? payload.failed.length : 0
    dbMessage.value = `保存完成：更新 ${Number(payload?.updated || 0)} 行，命中 ${Number(payload?.matched || 0)} 条记录${failedCount ? `，失败 ${failedCount} 项` : ''}`
    await loadDbRows()
  } catch (err) {
    console.error(err)
    dbMessage.value = err instanceof Error ? err.message : '保存表数据失败'
  } finally {
    dbSaving.value = false
  }
}

async function loadSystemMetrics() {
  if (systemLoading.value) return
  systemLoading.value = true
  systemError.value = ''
  try {
    const payload = await getAdminSystemMetrics()
    systemMetrics.value = payload?.metrics || null
    updateMetricHistory(systemMetrics.value)
  } catch (err) {
    console.error(err)
    systemError.value = err instanceof Error ? err.message : '获取系统指标失败'
  } finally {
    systemLoading.value = false
  }
}

async function runTerminalCommand() {
  const cmd = String(terminalCommand.value || '').trim()
  if (!cmd) {
    superMessage.value = '请输入要执行的命令'
    return
  }
  terminalRunning.value = true
  try {
    const payload = await execSuperCommand({
      command: cmd,
      cwd: terminalCwd.value,
      timeout_seconds: terminalTimeout.value,
    })
    const output = [
      `$ ${cmd}`,
      `returncode: ${payload?.returncode ?? 'null'}${payload?.timeout ? ' (timeout)' : ''}`,
      '',
      payload?.stdout ? `STDOUT:\n${payload.stdout}` : 'STDOUT:\n<empty>',
      '',
      payload?.stderr ? `STDERR:\n${payload.stderr}` : 'STDERR:\n<empty>',
    ].join('\n')
    appendTerminalOutput(output)
  } catch (err) {
    console.error(err)
    appendTerminalOutput(err instanceof Error ? err.message : '命令执行失败')
  } finally {
    terminalRunning.value = false
  }
}

function appendTerminalOutput(block) {
  const text = String(block || '').trim()
  if (!text) return
  terminalResult.value = terminalResult.value ? `${terminalResult.value}\n\n${text}` : text
  nextTick(() => {
    const el = terminalOutputRef.value
    if (el && typeof el.scrollTop === 'number') {
      el.scrollTop = el.scrollHeight
    }
  })
}

function clearTerminalOutput() {
  terminalResult.value = ''
}

function applySelectedCommandPreset() {
  const label = String(selectedCommandPreset.value || '')
  const preset = SUPER_COMMAND_PRESETS.find((item) => item.label === label)
  if (!preset) return
  terminalCommand.value = preset.command
  if (preset.cwd) {
    terminalCwd.value = preset.cwd
  }
}

function buildTreeNode(path, name) {
  return {
    key: path,
    path,
    name,
    expanded: false,
    loading: false,
    loaded: false,
    children: [],
  }
}

async function loadNodeChildren(node) {
  if (!node || node.loading || node.loaded) return
  node.loading = true
  try {
    const payload = await listSuperFiles(node.path)
    const items = Array.isArray(payload?.items) ? payload.items : []
    node.children = items
      .filter((item) => Boolean(item?.is_dir))
      .map((item) => buildTreeNode(String(item.path || ''), String(item.name || '')))
    node.loaded = true
  } catch (err) {
    console.error(err)
    fileManagerMessage.value = err instanceof Error ? err.message : '目录树加载失败'
    node.children = []
    node.loaded = false
  } finally {
    node.loading = false
  }
}

async function toggleSuperDirNode(node) {
  if (!node) return
  node.expanded = !node.expanded
  if (node.expanded) {
    await loadNodeChildren(node)
  }
}

function splitPathSegments(path) {
  const normalized = String(path || '').replace(/\\/g, '/')
  if (!normalized) return []
  if (/^[a-zA-Z]:\//.test(normalized)) {
    const drive = normalized.slice(0, 2)
    const rest = normalized.slice(2).split('/').filter(Boolean)
    return [drive, ...rest]
  }
  return normalized.split('/').filter(Boolean)
}

function isWindowsDrivePath(path) {
  return /^[a-zA-Z]:\\?$/.test(String(path || ''))
}

function joinPath(base, segment) {
  const b = String(base || '')
  if (!segment) return b
  if (b === '/') return `/${segment}`
  if (isWindowsDrivePath(b)) return `${b}\\${segment}`
  return `${b.replace(/[\\/]+$/, '')}/${segment}`
}

function findTreeNodeByPath(path) {
  const target = String(path || '')
  const stack = [...superDirTreeRoots.value]
  while (stack.length) {
    const node = stack.pop()
    if (!node) continue
    if (String(node.path || '') === target) return node
    if (Array.isArray(node.children) && node.children.length) {
      stack.push(...node.children)
    }
  }
  return null
}

function resetTreeLoadedState(nodes) {
  for (const node of nodes || []) {
    node.loaded = false
    node.loading = false
    node.children = []
  }
}

async function ensureTreePath(path) {
  const roots = superDirTreeRoots.value
  if (!roots.length) return
  const root = roots[0]
  const targetPath = String(path || ROOT_SUPER_PATH)
  root.expanded = true
  await loadNodeChildren(root)
  if (targetPath === ROOT_SUPER_PATH) return

  const segments = splitPathSegments(targetPath)
  if (!segments.length) return

  let cursor = root
  let currentPath = ROOT_SUPER_PATH
  for (const segment of segments) {
    currentPath = joinPath(currentPath, segment)
    await loadNodeChildren(cursor)
    const child = (cursor.children || []).find((item) => String(item.path || '') === currentPath)
    if (!child) break
    child.expanded = true
    cursor = child
  }
}

async function refreshSuperTree(targetPath = '') {
  const path = String(targetPath || selectedSuperDirPath.value || ROOT_SUPER_PATH)
  resetTreeLoadedState(superDirTreeRoots.value)
  await ensureTreePath(path)
}

async function selectSuperDir(node) {
  if (!node) return
  selectedSuperDirPath.value = String(node.path || ROOT_SUPER_PATH)
  fileManagerPath.value = selectedSuperDirPath.value
  await loadSuperFiles()
}

async function loadSuperFiles() {
  fileManagerLoading.value = true
  fileManagerMessage.value = ''
  try {
    const payload = await listSuperFiles(fileManagerPath.value)
    fileManagerPath.value = String(payload?.path || fileManagerPath.value)
    selectedSuperDirPath.value = fileManagerPath.value
    fileManagerItems.value = Array.isArray(payload?.items) ? payload.items : []
    selectedSuperPaths.value = []
    await ensureTreePath(fileManagerPath.value)
  } catch (err) {
    console.error(err)
    fileManagerMessage.value = err instanceof Error ? err.message : '目录读取失败'
    fileManagerItems.value = []
  } finally {
    fileManagerLoading.value = false
  }
}

async function openSuperPath(item) {
  if (!item) return
  if (item.is_dir) {
    const fakeNode = buildTreeNode(String(item.path || ''), String(item.name || ''))
    await selectSuperDir(fakeNode)
    return
  }
  fileEditorLoading.value = true
  fileManagerMessage.value = ''
  try {
    const payload = await readSuperFile(item.path)
    openedSuperFilePath.value = String(payload?.path || item.path || '')
    openedSuperFileContent.value = String(payload?.content || '')
    fileEditorDirty.value = false
  } catch (err) {
    console.error(err)
    fileManagerMessage.value = err instanceof Error ? err.message : '读取文件失败'
  } finally {
    fileEditorLoading.value = false
  }
}

async function saveOpenedSuperFile() {
  if (!openedSuperFilePath.value) return
  fileEditorLoading.value = true
  try {
    await writeSuperFile(openedSuperFilePath.value, openedSuperFileContent.value)
    fileEditorDirty.value = false
    fileManagerMessage.value = `保存成功：${openedSuperFilePath.value}`
    await loadSuperFiles()
  } catch (err) {
    console.error(err)
    fileManagerMessage.value = err instanceof Error ? err.message : '保存失败'
  } finally {
    fileEditorLoading.value = false
  }
}

async function createSuperDirectory() {
  const target = String(mkdirPath.value || '').trim()
  if (!target) return
  await createSuperDirectoryFromPath(target)
  mkdirPath.value = ''
}

async function moveSuperItem() {
  const source = String(moveSourcePath.value || '').trim()
  const destination = String(moveDestinationPath.value || '').trim()
  if (!source || !destination) return
  await moveSuperItemByPath(source, destination)
  moveSourcePath.value = ''
  moveDestinationPath.value = ''
}

async function deleteSuperItem(path) {
  const target = String(path || '').trim()
  if (!target) return
  try {
    await deleteSuperPath(target)
    fileManagerMessage.value = `已删除：${target}`
    if (openedSuperFilePath.value === target) {
      openedSuperFilePath.value = ''
      openedSuperFileContent.value = ''
      fileEditorDirty.value = false
    }
    await loadSuperFiles()
    await refreshSuperTree(fileManagerPath.value)
  } catch (err) {
    console.error(err)
    fileManagerMessage.value = err instanceof Error ? err.message : '删除失败'
  }
}

function onSuperFileEditorInput() {
  fileEditorDirty.value = true
}

function normalizePathForUi(path) {
  return String(path || '').replace(/\\/g, '/')
}

function getItemParentPath(path) {
  const normalized = normalizePathForUi(path).replace(/\/+$/, '')
  if (!normalized || normalized === '/') return ROOT_SUPER_PATH
  if (/^[a-zA-Z]:$/.test(normalized)) return normalized
  const index = normalized.lastIndexOf('/')
  if (index <= 0) {
    if (/^[a-zA-Z]:/.test(normalized)) return normalized.slice(0, 2)
    return ROOT_SUPER_PATH
  }
  return normalized.slice(0, index)
}

function getItemName(path) {
  const normalized = normalizePathForUi(path).replace(/\/+$/, '')
  if (!normalized || normalized === '/') return normalized || ROOT_SUPER_PATH
  const index = normalized.lastIndexOf('/')
  if (index < 0) return normalized
  return normalized.slice(index + 1)
}

function openSuperContextMenu(event, scope, item) {
  const payload = {
    path: String(item?.path || ''),
    name: String(item?.name || getItemName(item?.path)),
    is_dir: Boolean(item?.is_dir),
    scope: scope || '',
    raw: item || null,
  }
  if (!payload.path) return
  superContextMenu.visible = true
  superContextMenu.x = Number(event?.clientX || 0)
  superContextMenu.y = Number(event?.clientY || 0)
  superContextMenu.scope = scope || ''
  superContextMenu.item = payload
}

function closeSuperContextMenu() {
  superContextMenu.visible = false
  superContextMenu.x = 0
  superContextMenu.y = 0
  superContextMenu.scope = ''
  superContextMenu.item = null
}

function isSuperPathSelected(path) {
  return selectedSuperPathSet.value.has(String(path || ''))
}

function toggleSuperPathSelection(path, checked) {
  const target = String(path || '')
  if (!target) return
  const set = new Set(selectedSuperPaths.value)
  if (checked) set.add(target)
  else set.delete(target)
  selectedSuperPaths.value = Array.from(set)
}

function toggleSelectAllCurrentFiles(checked) {
  if (!checked) {
    selectedSuperPaths.value = []
    return
  }
  selectedSuperPaths.value = (fileManagerItems.value || [])
    .map((item) => String(item.path || ''))
    .filter(Boolean)
}

async function performSuperContextAction(actionKey) {
  const item = superContextMenu.item
  closeSuperContextMenu()
  if (!item || !actionKey) return
  const targetPath = String(item.path || '')
  if (!targetPath) return

  if (actionKey === 'open') {
    await openSuperPath({ path: targetPath, name: item.name, is_dir: item.is_dir })
    return
  }

  if (actionKey === 'refresh') {
    await refreshSuperTree(selectedSuperDirPath.value)
    await loadSuperFiles()
    return
  }

  if (actionKey === 'copy_path') {
    try {
      if (navigator?.clipboard?.writeText) {
        await navigator.clipboard.writeText(targetPath)
        fileManagerMessage.value = `已复制路径：${targetPath}`
      }
    } catch (err) {
      console.warn('复制路径失败', err)
      fileManagerMessage.value = '复制路径失败'
    }
    return
  }

  if (actionKey === 'new_folder') {
    const folderName = String(window.prompt('请输入新目录名称', 'new_folder') || '').trim()
    if (!folderName) return
    const parent = item.is_dir ? targetPath : getItemParentPath(targetPath)
    await createSuperDirectoryFromPath(joinPath(parent, folderName))
    return
  }

  if (actionKey === 'rename') {
    const currentName = item.name || getItemName(targetPath)
    const nextName = String(window.prompt('请输入新名称', currentName) || '').trim()
    if (!nextName || nextName === currentName) return
    const destination = joinPath(getItemParentPath(targetPath), nextName)
    await moveSuperItemByPath(targetPath, destination)
    return
  }

  if (actionKey === 'delete') {
    const confirmed = window.confirm(`确认删除：${targetPath} ?`)
    if (!confirmed) return
    await deleteSuperItem(targetPath)
  }
}

async function createSuperDirectoryFromPath(target) {
  const path = String(target || '').trim()
  if (!path) return
  try {
    await makeSuperDirectory(path)
    fileManagerMessage.value = `目录已创建：${path}`
    await loadSuperFiles()
    await refreshSuperTree(fileManagerPath.value)
  } catch (err) {
    console.error(err)
    fileManagerMessage.value = err instanceof Error ? err.message : '创建目录失败'
  }
}

async function moveSuperItemByPath(source, destination) {
  const src = String(source || '').trim()
  const dst = String(destination || '').trim()
  if (!src || !dst) return
  try {
    await moveSuperPath(src, dst)
    fileManagerMessage.value = `移动成功：${src} -> ${dst}`
    if (openedSuperFilePath.value === src) {
      openedSuperFilePath.value = dst
    }
    await loadSuperFiles()
    await refreshSuperTree(fileManagerPath.value)
  } catch (err) {
    console.error(err)
    fileManagerMessage.value = err instanceof Error ? err.message : '移动失败'
  }
}

async function batchDeleteSuperItems() {
  const targets = Array.from(new Set(selectedSuperPaths.value)).filter(Boolean)
  if (!targets.length) {
    fileManagerMessage.value = '请先选择要删除的项'
    return
  }
  const confirmed = window.confirm(`确认批量删除 ${targets.length} 项吗？`)
  if (!confirmed) return
  const failed = []
  for (const target of targets) {
    try {
      // eslint-disable-next-line no-await-in-loop
      await deleteSuperPath(target)
      if (openedSuperFilePath.value === target) {
        openedSuperFilePath.value = ''
        openedSuperFileContent.value = ''
        fileEditorDirty.value = false
      }
    } catch (err) {
      console.error(err)
      failed.push(target)
    }
  }
  selectedSuperPaths.value = []
  if (failed.length) {
    fileManagerMessage.value = `批量删除完成，失败 ${failed.length} 项`
  } else {
    fileManagerMessage.value = `批量删除成功：${targets.length} 项`
  }
  await loadSuperFiles()
  await refreshSuperTree(fileManagerPath.value)
}

async function batchMoveSuperItems() {
  const targets = Array.from(new Set(selectedSuperPaths.value)).filter(Boolean)
  const destinationDir = String(batchMoveDestination.value || '').trim()
  if (!targets.length) {
    fileManagerMessage.value = '请先选择要移动的项'
    return
  }
  if (!destinationDir) {
    fileManagerMessage.value = '请先填写批量移动目标目录'
    return
  }
  const failed = []
  for (const source of targets) {
    const destination = joinPath(destinationDir, getItemName(source))
    try {
      // eslint-disable-next-line no-await-in-loop
      await moveSuperPath(source, destination)
      if (openedSuperFilePath.value === source) {
        openedSuperFilePath.value = destination
      }
    } catch (err) {
      console.error(err)
      failed.push(source)
    }
  }
  selectedSuperPaths.value = []
  if (failed.length) {
    fileManagerMessage.value = `批量移动完成，失败 ${failed.length} 项`
  } else {
    fileManagerMessage.value = `批量移动成功：${targets.length} 项`
  }
  await loadSuperFiles()
  await refreshSuperTree(fileManagerPath.value)
}

function triggerUploadPicker() {
  if (!uploadInputRef.value) return
  uploadInputRef.value.value = ''
  uploadInputRef.value.click()
}

async function uploadSuperFileList(fileList) {
  const files = Array.from(fileList || [])
  if (!files.length) return
  try {
    const payload = await uploadSuperFiles(fileManagerPath.value, files)
    fileManagerMessage.value = `上传完成：${Number(payload?.count || 0)} 个文件`
    await loadSuperFiles()
    await refreshSuperTree(fileManagerPath.value)
  } catch (err) {
    console.error(err)
    fileManagerMessage.value = err instanceof Error ? err.message : '上传失败'
  }
}

async function onUploadInputChange(event) {
  await uploadSuperFileList(event?.target?.files || [])
}

function onUploadDragOver(event) {
  event.preventDefault()
  uploadDragging.value = true
}

function onUploadDragLeave(event) {
  event.preventDefault()
  uploadDragging.value = false
}

async function onUploadDrop(event) {
  event.preventDefault()
  uploadDragging.value = false
  const fileList = event?.dataTransfer?.files || []
  await uploadSuperFileList(fileList)
}

async function loadAuditEvents() {
  const payload = await getAdminAuditEvents({
    days: auditFilters.days,
    project_key: auditFilters.project_key,
    username: auditFilters.username,
    category: auditFilters.category,
    action: auditFilters.action,
    keyword: auditFilters.keyword,
    limit: auditFilters.limit,
  })
  auditEvents.value = Array.isArray(payload?.events) ? payload.events : []
}

async function loadAuditStats() {
  const payload = await getAdminAuditStats({ days: auditFilters.days })
  const stats = payload?.stats || {}
  auditStats.total = Number(stats.total || 0)
  auditStats.by_category = stats.by_category && typeof stats.by_category === 'object' ? stats.by_category : {}
  auditStats.by_action = stats.by_action && typeof stats.by_action === 'object' ? stats.by_action : {}
  auditStats.by_user = stats.by_user && typeof stats.by_user === 'object' ? stats.by_user : {}
  auditStats.by_page = stats.by_page && typeof stats.by_page === 'object' ? stats.by_page : {}
}

async function reloadAuditData() {
  if (auditLoading.value) return
  auditLoading.value = true
  auditError.value = ''
  try {
    await Promise.all([loadAuditEvents(), loadAuditStats(), loadAuditDevicesOverview()])
  } catch (err) {
    console.error(err)
    auditError.value = err instanceof Error ? err.message : '加载日志失败'
  } finally {
    auditLoading.value = false
  }
}

async function loadAuditDevicesOverview() {
  if (auditDevicesLoading.value) return
  auditDevicesLoading.value = true
  auditDevicesError.value = ''
  try {
    const payload = await getAdminAuditDevicesOverview()
    auditDeviceOverview.stats_since = payload?.stats_since || '2026-12-09 00:00:00'
    auditDeviceOverview.total_accounts = Number(payload?.total_accounts || 0)
    auditDeviceOverview.total_devices = Number(payload?.total_devices || 0)
    auditDeviceOverview.shared_alerts_count = Number(payload?.shared_alerts_count || 0)
    auditDeviceOverview.accounts = Array.isArray(payload?.accounts) ? payload.accounts : []
    auditDeviceOverview.shared_devices = Array.isArray(payload?.shared_devices) ? payload.shared_devices : []
  } catch (err) {
    console.error(err)
    auditDevicesError.value = err instanceof Error ? err.message : '加载账号设备统计失败'
  } finally {
    auditDevicesLoading.value = false
  }
}

async function toggleAuditDevicePanel() {
  auditDevicesCollapsed.value = !auditDevicesCollapsed.value
  if (!auditDevicesCollapsed.value) {
    await loadAuditDevicesOverview()
  }
}

async function openAccountDevicesModal(acc) {
  const uname = String(acc?.username || '').trim()
  if (!uname) return
  selectedDeviceAccount.username = uname
  selectedDeviceAccount.unit = acc?.unit || ''
  selectedDeviceAccount.user_group = acc?.user_group || ''
  accountDeviceModalVisible.value = true
  accountDeviceLoading.value = true
  accountDeviceError.value = ''
  accountDeviceList.value = []
  try {
    const payload = await getAdminAuditAccountDevices(uname)
    accountDeviceList.value = Array.isArray(payload?.devices) ? payload.devices : []
  } catch (err) {
    console.error(err)
    accountDeviceError.value = err instanceof Error ? err.message : '加载账号设备明细失败'
  } finally {
    accountDeviceLoading.value = false
  }
}

function stopSystemTimer() {
  if (systemTimer) {
    clearInterval(systemTimer)
    systemTimer = null
  }
}

function ensureSystemTimer() {
  stopSystemTimer()
  if (!systemAutoRefresh.value || activeTab.value !== 'system') return
  systemTimer = setInterval(() => {
    loadSystemMetrics()
  }, 5000)
}

async function openFileEditor(path) {
  const filePath = String(path || '')
  if (!filePath) return
  selectedFilePath.value = filePath
  selectedTreeType.value = 'file'
  selectedTreePath.value = filePath
  const popupUrl = `/admin-file-editor?path=${encodeURIComponent(filePath)}`
  const opened = window.open(
    popupUrl,
    'phoenix_admin_file_editor',
    'popup=yes,width=1200,height=820,resizable=yes,scrollbars=yes',
  )
  if (!opened) {
    fileMessage.value = '浏览器拦截了弹窗，请允许本网站弹窗后重试。'
    return
  }
  opened.focus()
  popupWindowRef.value = opened
  fileMessage.value = `已在新窗口打开：${filePath}`
}

async function toggleValidationMaster() {
  if (!canManageValidation.value) return
  validationPending.value = true
  try {
    const next = !validationMasterEnabled.value
    await setAdminValidationMasterSwitch(next)
    validationMasterEnabled.value = next
    await loadProjectSettings()
  } finally {
    validationPending.value = false
  }
}

async function refreshCache() {
  if (!canManageCache.value) return
  cachePending.value = true
  try {
    await refreshAdminCache({ showDate: refreshDate.value })
    await loadProjectSettings()
  } finally {
    cachePending.value = false
  }
}

async function cancelPublish() {
  if (!canManageCache.value) return
  cachePending.value = true
  try {
    await cancelAdminCachePublishJob()
    await loadProjectSettings()
  } finally {
    cachePending.value = false
  }
}

async function disableCache() {
  if (!canManageCache.value) return
  cachePending.value = true
  try {
    await disableAdminCache()
    await loadProjectSettings()
  } finally {
    cachePending.value = false
  }
}

async function importTemperature() {
  if (!canManageCache.value) return
  temperatureImportBusy.value = true
  temperatureImportMessage.value = '正在导入气温预览...'
  temperatureImportStatus.writeMessage = ''
  temperatureImportStatus.overlapRecords = []
  try {
    const payload = await importProjectTemperatureData(TARGET_PROJECT_KEY)
    temperatureImportPreview.value = payload
    const totalHours = Number(payload?.summary?.total_hours ?? 0)
    const overlapHours = Number(payload?.overlap?.hours ?? 0)
    const diffCount = Array.isArray(payload?.differences) ? payload.differences.length : 0
    const dateSpan = Array.isArray(payload?.dates) && payload.dates.length
      ? `${payload.dates[0]} ~ ${payload.dates[payload.dates.length - 1]}`
      : ''
    temperatureImportStatus.message = `气温预览完成：总计 ${totalHours} 条`
    temperatureImportStatus.fetchedAt = String(payload?.fetched_at || '')
    temperatureImportStatus.dates = Array.isArray(payload?.dates) ? payload.dates : []
    temperatureImportStatus.overlapRange = String(payload?.overlap?.start && payload?.overlap?.end ? `${payload.overlap.start} ~ ${payload.overlap.end}` : '')
    temperatureImportStatus.overlapHours = overlapHours
    temperatureImportStatus.diffCount = diffCount
    temperatureImportStatus.overlapRecords = Array.isArray(payload?.overlap_records)
      ? payload.overlap_records.map((item) => ({
          time: item?.time || '',
          apiValue: typeof item?.api_value === 'number' ? item.api_value : item?.apiValue,
          dbValue: typeof item?.db_value === 'number' ? item.db_value : item?.dbValue,
          different: Boolean(item?.different),
          inDb: Boolean(item?.in_db),
        }))
      : []
    temperatureImportStatus.writeMessage = ''
    temperatureImportDialogVisible.value = true
    temperatureImportMessage.value = [
      `气温预览完成：总计 ${totalHours} 条`,
      dateSpan ? `覆盖日期 ${dateSpan}` : '',
      `重叠小时 ${overlapHours} 条`,
      `差异小时 ${diffCount} 条`,
    ].filter(Boolean).join('；')
  } catch (err) {
    console.error(err)
    temperatureImportMessage.value = err instanceof Error ? err.message : '导入气温失败'
  } finally {
    temperatureImportBusy.value = false
  }
}

async function commitTemperature() {
  if (!canManageCache.value) return
  temperatureImportCommitBusy.value = true
  temperatureImportMessage.value = '正在提交气温入库...'
  temperatureImportStatus.writeMessage = ''
  try {
    const payload = await commitProjectTemperatureData(TARGET_PROJECT_KEY)
    temperatureImportPreview.value = payload
    const inserted = Number(payload?.write_result?.inserted ?? 0)
    const replaced = Number(payload?.write_result?.replaced ?? 0)
    const totalHours = Number(payload?.summary?.total_hours ?? 0)
    temperatureImportMessage.value = `气温入库完成：写入 ${inserted} 条，覆盖旧数据 ${replaced} 条（抓取 ${totalHours} 小时）`
    temperatureImportStatus.writeMessage = temperatureImportMessage.value
    await loadProjectSettings()
    temperatureImportDialogVisible.value = false
  } catch (err) {
    console.error(err)
    temperatureImportMessage.value = err instanceof Error ? err.message : '提交气温入库失败'
    temperatureImportStatus.writeMessage = temperatureImportMessage.value
  } finally {
    temperatureImportCommitBusy.value = false
  }
}

function closeTemperatureImportDialog() {
  if (temperatureImportCommitBusy.value) return
  temperatureImportDialogVisible.value = false
}

function onMessage(event) {
  if (event.origin !== window.location.origin) return
  const payload = event.data || {}
  if (payload.type === 'admin-file-saved') {
    const successMessage = `保存成功：${payload.path || ''}`
    if (payload.path) {
      selectedFilePath.value = String(payload.path)
      selectedTreeType.value = 'file'
      selectedTreePath.value = String(payload.path)
    }
    loadDirectories()
      .then(() => {
        fileMessage.value = successMessage
      })
      .catch((err) => console.error(err))
    return
  }
  if (payload.type === 'admin-file-uploaded') {
    const successMessage = `上传成功：${payload.path || ''}`
    if (payload.path) {
      selectedFilePath.value = String(payload.path)
      selectedTreeType.value = 'file'
      selectedTreePath.value = String(payload.path)
    }
    loadDirectories()
      .then(() => {
        fileMessage.value = successMessage
      })
      .catch((err) => console.error(err))
    return
  }
  if (payload.type === 'admin-file-deleted') {
    const successMessage = `删除成功：${payload.path || ''}`
    if (String(selectedFilePath.value || '') === String(payload.path || '')) {
      selectedFilePath.value = ''
    }
    if (String(selectedTreePath.value || '') === String(payload.path || '')) {
      selectedTreeType.value = ''
      selectedTreePath.value = ''
    }
    loadDirectories()
      .then(() => {
        fileMessage.value = successMessage
      })
      .catch((err) => console.error(err))
  }
}

async function loadDataForTab(tab) {
  if (tab === 'files') {
    stopSystemTimer()
    if (!directories.value.length) {
      await loadDirectories()
    }
    return
  }
  if (tab === 'database') {
    stopSystemTimer()
    if (!dbTables.value.length) {
      await loadDbTables()
    }
    if (dbSelectedTable.value && !dbRows.value.length) {
      await loadDbRows()
    }
    return
  }
  if (tab === 'project') {
    stopSystemTimer()
    if (!projects.value.length) {
      await loadProjects()
    }
    await selectProject(selectedProjectKey.value || TARGET_PROJECT_KEY)
    return
  }
  if (tab === 'system') {
    await loadSystemMetrics()
    ensureSystemTimer()
    if (!fileManagerItems.value.length) {
      await refreshSuperTree(fileManagerPath.value)
      await loadSuperFiles()
    }
    return
  }
  if (tab === 'audit') {
    stopSystemTimer()
    await reloadAuditData()
    return
  }
  if (tab === 'accounts') {
    stopSystemTimer()
    await loadAccountsAndMatrix()
    return
  }
  if (tab === 'r2_backup') {
    stopSystemTimer()
    await loadR2Config()
    await loadBackupList()
    if (!r2UploadForm.existing_db_filename && backupList.value.length > 0) {
      r2UploadForm.existing_db_filename = backupList.value[0].filename
    }
    await loadR2Objects()
    return
  }
  if (tab === 'db_backup') {
    stopSystemTimer()
    await loadBackupList()
    await loadRemoteSyncConfig()
    return
  }
  stopSystemTimer()
}

onMounted(async () => {
  if (!auth.canAccessAdminConsole) {
    router.replace('/projects')
    return
  }
  window.addEventListener('message', onMessage)
  // 同步 AI 气泡设置
  syncChatBubbleFromSettings()
  
  // 确保 URL 带有当前 tab
  syncUrlQuery()

  // 精准按需仅加载当前激活 Tab 的数据
  await loadDataForTab(activeTab.value)
})

watch(
  () => activeTab.value,
  async (tab) => {
    syncUrlQuery()
    await loadDataForTab(tab)
  },
)

watch(
  () => activeSubTab.value,
  () => {
    if (activeTab.value === 'accounts') {
      syncUrlQuery()
    }
  },
)

watch(
  () => [route.query.tab, route.query.sub].join('|'),
  () => {
    const qTab = route.query.tab
    const qSub = route.query.sub
    if (typeof qTab === 'string' && VALID_TABS.includes(qTab) && qTab !== activeTab.value) {
      activeTab.value = qTab
    }
    if (typeof qSub === 'string' && VALID_SUB_TABS.includes(qSub) && qSub !== activeSubTab.value) {
      activeSubTab.value = qSub
    }
  },
)

watch(
  () => [auditFilters.days, auditFilters.project_key, auditFilters.category].join('|'),
  () => {
    if (activeTab.value === 'audit') {
      reloadAuditData().catch((err) => console.error(err))
    }
  },
)

watch(
  () => dbSelectedTable.value,
  () => {
    dbOffset.value = 0
    dbOrderBy.value = ''
    resetDbFilters()
  },
)

watch(
  () => systemAutoRefresh.value,
  () => {
    ensureSystemTimer()
  },
)

onBeforeUnmount(() => {
  window.removeEventListener('message', onMessage)
  stopSystemTimer()
  if (restorePollTimer) {
    clearInterval(restorePollTimer)
    restorePollTimer = null
  }
  if (remotePullPollTimer) {
    clearInterval(remotePullPollTimer)
    remotePullPollTimer = null
  }
  if (r2PollTimer) {
    clearInterval(r2PollTimer)
    r2PollTimer = null
  }
  if (r2PullPollTimer) {
    clearInterval(r2PullPollTimer)
    r2PullPollTimer = null
  }
  try {
    if (popupWindowRef.value && !popupWindowRef.value.closed) {
      popupWindowRef.value.close()
    }
  } catch (err) {
    console.warn('关闭文件编辑窗口失败', err)
  }
})

// --- 账户与权限管理大盘 (2026-07-02 重构优化版) ---
const selectedRoleForMatrix = ref('Global_admin')
const accounts = ref([])
const availableGroups = ref([])
const availableUnits = ref([])
const availableProjects = ref([])
const accountsLoading = ref(false)

const permissionMatrix = ref({ roles: {}, project_metadata: {}, available_projects: [] })
const selectedProjectForMatrix = ref('global')
const matrixLoading = ref(false)

// 模态框及表单数据
const showAccountModal = ref(false)
const editingAccount = reactive({
  username: '',
  password: '',
  group: '', // 兼容兜底
  groups: [], // 新增多角色勾选数组
  unit: ''
})
const isCreateAccount = ref(false)

async function loadAccountsAndMatrix() {
  accountsLoading.value = true
  matrixLoading.value = true
  try {
    const [accData, permData] = await Promise.all([
      getAdminAccounts(),
      getAdminPermissionsMatrix()
    ])
    accounts.value = accData.accounts || []
    availableGroups.value = accData.available_groups || []
    availableUnits.value = accData.available_units || []
    
    availableProjects.value = permData.available_projects || accData.available_projects || []
    permissionMatrix.value = permData || { roles: {}, project_metadata: {}, available_projects: [] }
    
    if (availableProjects.value.length && !availableProjects.value.includes(selectedProjectForMatrix.value)) {
      selectedProjectForMatrix.value = availableProjects.value[0]
    }
    
    if (availableGroups.value.length && !availableGroups.value.includes(selectedRoleForMatrix.value)) {
      selectedRoleForMatrix.value = availableGroups.value[0]
    }
  } catch (err) {
    alert('加载账户与权限数据失败: ' + err.message)
  } finally {
    accountsLoading.value = false
    matrixLoading.value = false
  }
}

function openCreateAccountModal() {
  isCreateAccount.value = true
  editingAccount.username = ''
  editingAccount.password = ''
  editingAccount.group = availableGroups.value[0] || ''
  editingAccount.groups = [availableGroups.value[0] || '']
  editingAccount.unit = null
  showAccountModal.value = true
}

function openEditAccountModal(account) {
  isCreateAccount.value = false
  editingAccount.username = account.username
  editingAccount.password = account.password
  editingAccount.group = account.group
  editingAccount.groups = [account.group]
  editingAccount.unit = account.unit || null
  showAccountModal.value = true
}

async function saveAccount() {
  if (!editingAccount.username.trim() || !editingAccount.password.trim() || !editingAccount.group) {
    alert('用户名、密码和角色组为必选项')
    return
  }
  
  const payload = {
    username: editingAccount.username.trim(),
    password: editingAccount.password.trim(),
    group: editingAccount.group,
    groups: [editingAccount.group],
    unit: editingAccount.unit || null,
    project_roles: {}
  }
  
  accountsLoading.value = true
  try {
    await saveAdminAccount(payload)
    showAccountModal.value = false
    await loadAccountsAndMatrix()
    alert('账号保存成功')
  } catch (err) {
    alert('保存失败: ' + err.message)
  } finally {
    accountsLoading.value = false
  }
}

async function deleteAccount(username) {
  if (!confirm(`确认物理删除用户 ${username} 吗？此操作不可逆！`)) {
    return
  }
  accountsLoading.value = true
  try {
    await deleteAdminAccount(username)
    await loadAccountsAndMatrix()
    alert('账号已成功删除')
  } catch (err) {
    alert('删除失败: ' + err.message)
  } finally {
    accountsLoading.value = false
  }
}

async function togglePermission(group_name, project_key, type, key, current_val) {
  const targetEnabled = !current_val
  let rollbackFunc = () => {}
  
  try {
    const roleObj = permissionMatrix.value.roles[group_name]
    if (roleObj) {
      if (project_key === 'global') {
        if (type === 'page') {
          const oldPages = [...roleObj.global_pages]
          if (targetEnabled) {
            if (!roleObj.global_pages.includes(key)) roleObj.global_pages.push(key)
          } else {
            roleObj.global_pages = roleObj.global_pages.filter(x => x !== key)
          }
          rollbackFunc = () => { roleObj.global_pages = oldPages }
        } else {
          const oldVal = roleObj.global_actions[key]
          roleObj.global_actions[key] = targetEnabled
          rollbackFunc = () => { roleObj.global_actions[key] = oldVal }
        }
      } else {
        const projObj = roleObj.projects[project_key]
        if (projObj) {
          if (type === 'page') {
            const oldPages = [...projObj.page_access]
            if (targetEnabled) {
              if (!projObj.page_access.includes(key)) projObj.page_access.push(key)
            } else {
              projObj.page_access = projObj.page_access.filter(x => x !== key)
            }
            rollbackFunc = () => { projObj.page_access = oldPages }
          } else {
            const oldVal = projObj.actions[key]
            projObj.actions[key] = targetEnabled
            rollbackFunc = () => { projObj.actions[key] = oldVal }
          }
        }
      }
    }
  } catch (err) {
    console.error('乐观更新前置失败', err)
  }

  try {
    await updateAdminPermissionMatrixItem({
      group_name,
      project_key,
      type,
      key,
      enabled: targetEnabled
    })
  } catch (err) {
    rollbackFunc()
    alert('切换权限失败: ' + err.message)
  }
}
</script>

<style scoped>
.admin-console-main {
  width: 100%;
  min-width: 0;
  max-width: 1280px;
  margin: 0 auto;
  padding: 20px 24px;
  box-sizing: border-box;
  display: flex;
  flex-direction: column;
  gap: 14px;
}

.top-shell {
  width: 100%;
  min-width: 0;
  max-width: 100%;
  box-sizing: border-box;
  padding: 16px 20px 12px 20px;
  background: #ffffff;
  border: 1px solid #e2e8f0;
  border-radius: 12px;
  box-shadow: 0 1px 3px rgba(0, 0, 0, 0.05);
}

.top-header {
  display: flex;
  align-items: center;
  justify-content: space-between;
  flex-wrap: wrap;
  gap: 12px;
}

.tab-group {
  display: inline-flex;
  background: #f1f5f9;
  border: 1px solid #e2e8f0;
  border-radius: 8px;
  padding: 4px;
  gap: 4px;
  flex-wrap: wrap;
}

.tab-btn {
  border: none;
  background: transparent;
  color: #475569;
  padding: 7px 14px;
  border-radius: 6px;
  cursor: pointer;
  font-weight: 600;
  font-size: 13px;
  transition: all 0.2s ease;
}

.tab-btn:hover {
  color: #0f172a;
}

.tab-btn.active {
  background: #ffffff;
  color: #0284c7;
  box-shadow: 0 1px 3px rgba(0, 0, 0, 0.1);
}

.content-block {
  width: 100%;
  min-width: 0;
  max-width: 100%;
  padding: 8px 0;
  box-sizing: border-box;
}

.subtext {
  margin: 6px 0 0;
  font-size: 13px;
  color: var(--neutral-500);
}

.toolbar {
  display: flex;
  align-items: flex-end;
  gap: 10px;
  margin-bottom: 12px;
}

.field {
  display: grid;
  gap: 6px;
  min-width: 180px;
}

.field.grow { flex: 1; }

.tree-wrap {
  border: 1px solid #e5e7eb;
  border-radius: 10px;
  padding: 12px;
}

.tree-head {
  margin-bottom: 8px;
}

.tree-list {
  max-height: 560px;
  overflow: auto;
  border: 1px solid #e5e7eb;
  border-radius: 8px;
  padding: 6px;
}

.tree-row {
  width: 100%;
  border: none;
  background: transparent;
  text-align: left;
  border-radius: 6px;
  padding: 8px 10px;
  cursor: pointer;
  color: #1f2937;
  display: flex;
  align-items: center;
  gap: 6px;
  position: relative;
  border: 1px solid transparent;
}

.tree-row:hover {
  background: rgba(14, 116, 144, 0.08);
  border-color: rgba(14, 116, 144, 0.25);
}

.tree-row.active {
  background: rgba(37, 99, 235, 0.14);
  color: #1d4ed8;
  border-color: rgba(37, 99, 235, 0.35);
}

.tree-folder {
  font-weight: 600;
}

.tree-icon {
  width: 12px;
  text-align: center;
  opacity: 0.85;
}

.dirty-dot {
  color: #b45309;
  font-size: 12px;
  background: #fef3c7;
  border: 1px solid #fcd34d;
  border-radius: 999px;
  padding: 2px 8px;
}

.message {
  color: #047857;
  background: #ecfdf5;
  border: 1px solid #a7f3d0;
  border-radius: 8px;
  padding: 8px 10px;
  font-size: 12px;
}

.tree-label {
  position: relative;
}

.tree-row::before {
  content: '';
  position: absolute;
  left: 4px;
  top: 50%;
  width: 8px;
  height: 1px;
  background: rgba(100, 116, 139, 0.45);
}

.project-switch {
  display: flex;
  flex-wrap: wrap;
  gap: 8px;
  margin-bottom: 12px;
}

.inner-card {
  border: 1px solid #e5e7eb;
  border-radius: 10px;
  padding: 12px;
  margin-top: 10px;
}

.section-header {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 12px;
}

.submit-permission-table-wrap {
  overflow-x: auto;
}

.submit-permission-actions {
  display: flex;
  align-items: center;
  justify-content: flex-end;
  gap: 8px;
  flex-wrap: wrap;
}

.submit-permission-actions .subtext {
  margin-right: auto;
}

.submit-permission-table {
  width: 100%;
  border-collapse: collapse;
}

.submit-permission-table th,
.submit-permission-table td {
  padding: 10px 8px;
  border-bottom: 1px solid #e5e7eb;
  text-align: left;
  font-size: 13px;
}

.table-empty {
  color: #6b7280;
  text-align: center;
}

.system-actions {
  display: flex;
  align-items: center;
  gap: 10px;
}

.system-grid {
  display: grid;
  grid-template-columns: repeat(auto-fit, minmax(180px, 1fr));
  gap: 12px;
  margin-top: 12px;
}

.sparkline-box {
  margin-top: 8px;
  border: 1px solid #e2e8f0;
  border-radius: 8px;
  padding: 4px 6px;
  background: #f8fafc;
}

.sparkline-svg {
  width: 100%;
  height: 44px;
  display: block;
}

.sparkline-line {
  fill: none;
  stroke-width: 2.2;
  stroke-linecap: round;
  stroke-linejoin: round;
}

.sparkline-cpu {
  stroke: #ef4444;
}

.sparkline-memory {
  stroke: #3b82f6;
}

.sparkline-disk {
  stroke: #f59e0b;
}

.sparkline-proc {
  stroke: #10b981;
}

.overview-grid {
  display: grid;
  grid-template-columns: repeat(auto-fit, minmax(180px, 1fr));
  gap: 12px;
}

.overview-item {
  border: 1px solid #e5e7eb;
  border-radius: 10px;
  padding: 12px;
  display: grid;
  gap: 8px;
}

.overview-item .label {
  font-size: 12px;
  color: var(--neutral-500);
}

.form-grid {
  display: grid;
  grid-template-columns: repeat(2, minmax(0, 1fr));
  gap: 12px;
}

.form-grid label {
  display: grid;
  gap: 6px;
  font-size: 13px;
}

.span-2 { grid-column: span 2; }

.switch-row {
  display: flex !important;
  align-items: center;
  gap: 8px;
}

.cache-actions {
  display: flex;
  flex-wrap: wrap;
  align-items: flex-end;
  gap: 10px;
}

.temp-import-modal {
  position: fixed;
  inset: 0;
  z-index: 3000;
  display: flex;
  align-items: center;
  justify-content: center;
}

.temp-import-modal__mask {
  position: absolute;
  inset: 0;
  background: rgba(15, 23, 42, 0.45);
}

.temp-import-modal__card {
  position: relative;
  width: min(640px, calc(100vw - 32px));
  max-height: calc(100vh - 48px);
  overflow: auto;
  background: #fff;
  border-radius: 12px;
  border: 1px solid #dbeafe;
  box-shadow: 0 16px 40px rgba(15, 23, 42, 0.22);
  padding: 16px 18px;
}

.temp-import-modal__header {
  display: flex;
  align-items: center;
  justify-content: space-between;
  margin-bottom: 10px;
}

.temp-import-modal__header h3 {
  margin: 0;
  font-size: 16px;
}

.temp-import-modal__close {
  border: none;
  background: transparent;
  font-size: 22px;
  line-height: 1;
  cursor: pointer;
  color: #64748b;
}

.temp-import-modal__body p {
  margin: 6px 0;
  color: #334155;
}

.temp-import-modal__diffs-title {
  margin-top: 8px;
  color: #0f172a;
  font-weight: 600;
}

.temp-import-modal__diffs ul {
  margin: 6px 0 0;
  padding-left: 16px;
}

.temp-import-modal__diff-item--different {
  color: #b91c1c;
  font-weight: 600;
}

.temp-import-modal__hint {
  margin-top: 8px;
  color: #888;
}

.temp-import-modal__write {
  margin-top: 10px;
  color: #1d4ed8;
  font-weight: 600;
}

.temp-import-modal__footer {
  margin-top: 14px;
  display: flex;
  justify-content: flex-end;
  gap: 10px;
}

.cache-actions label {
  display: grid;
  gap: 6px;
  font-size: 13px;
}

.list-btn {
  border: 1px solid #d1d5db;
  background: #fff;
  color: #1f2937;
  border-radius: 8px;
  padding: 8px 10px;
  text-align: left;
  cursor: pointer;
}

.list-btn.active {
  border-color: var(--primary-400);
  background: rgba(59, 130, 246, 0.1);
}

.panel-state {
  padding: 16px 0;
  color: var(--neutral-600);
}

.panel-state.error {
  color: var(--danger);
}

.btn.ghost {
  border: 1px solid var(--primary-200);
  background: transparent;
  color: var(--primary-600);
}

.btn.danger {
  border: 1px solid #fda4af;
  background: #fff1f2;
  color: #be123c;
}

.hidden-upload {
  display: none;
}

.db-editor-card {
  width: 100%;
  min-width: 0;
  max-width: 100%;
  margin-top: 12px;
  box-sizing: border-box;
  overflow: hidden;
  background: #ffffff;
  border: 1px solid #e2e8f0;
  border-radius: 12px;
  box-shadow: 0 4px 16px -2px rgba(15, 23, 42, 0.04);
}

.db-header-row {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 16px;
  padding-bottom: 12px;
  border-bottom: 1px solid #f1f5f9;
}

.db-title-group h3 {
  margin: 0 0 4px 0;
  font-size: 16px;
  font-weight: 700;
  color: #0f172a;
}

.db-title-group .subtext {
  margin: 0;
  font-size: 12px;
  color: #64748b;
}

.db-header-actions {
  display: flex;
  align-items: center;
  gap: 10px;
  flex-shrink: 0;
}

.db-header-actions .btn {
  height: 34px;
  padding: 0 14px;
  font-size: 13px;
  font-weight: 500;
  border-radius: 8px;
  display: inline-flex;
  align-items: center;
  justify-content: center;
  white-space: nowrap;
  transition: all 0.2s ease;
}

.btn.success {
  background: #10b981;
  color: #ffffff;
  border: 1px solid #059669;
}

.btn.success:hover:not(:disabled) {
  background: #059669;
  box-shadow: 0 2px 8px rgba(16, 185, 129, 0.25);
}

.db-status-bar {
  display: flex;
  align-items: center;
  gap: 10px;
  flex-wrap: wrap;
  padding: 8px 12px;
  margin: 12px 0;
  background: #f8fafc;
  border: 1px solid #e2e8f0;
  border-radius: 8px;
  font-size: 12px;
}

.db-chip {
  display: inline-flex;
  align-items: center;
  gap: 4px;
  color: #475569;
  background: #ffffff;
  padding: 3px 8px;
  border-radius: 6px;
  border: 1px solid #cbd5e1;
}

.db-chip.highlight {
  background: #eff6ff;
  border-color: #bfdbfe;
  color: #1e40af;
}

.chip-label {
  color: #64748b;
}

.db-control-panel {
  display: flex;
  flex-direction: column;
  gap: 10px;
  padding: 12px;
  background: #f1f5f9;
  border-radius: 10px;
  margin-bottom: 12px;
}

.db-selector-group {
  display: flex;
  align-items: center;
  gap: 12px;
}

.db-field {
  display: flex;
  flex-direction: column;
  gap: 4px;
}

.table-grow {
  flex: 1;
}

.field-label {
  font-size: 11px;
  font-weight: 600;
  color: #475569;
  text-transform: uppercase;
  letter-spacing: 0.02em;
}

.db-select {
  height: 36px;
  padding: 0 10px;
  border-radius: 8px;
  border: 1px solid #cbd5e1;
  background-color: #ffffff;
  color: #1e293b;
  font-size: 13px;
  outline: none;
  transition: border-color 0.2s, box-shadow 0.2s;
}

.db-select:focus {
  border-color: #3b82f6;
  box-shadow: 0 0 0 3px rgba(59, 130, 246, 0.15);
}

.highlight-select {
  font-weight: 600;
  color: #0f172a;
  border-color: #93c5fd;
}

.db-filter-row {
  display: flex;
  align-items: flex-end;
  gap: 12px;
  flex-wrap: wrap;
}

.search-grow {
  flex: 1;
  min-width: 240px;
}

.input-with-icon {
  position: relative;
  display: flex;
  align-items: center;
}

.search-icon {
  position: absolute;
  left: 10px;
  font-size: 13px;
  pointer-events: none;
  opacity: 0.6;
}

.db-input.search-input {
  width: 100%;
  height: 36px;
  padding-left: 30px;
  padding-right: 10px;
  border-radius: 8px;
  border: 1px solid #cbd5e1;
  background: #ffffff;
  font-size: 13px;
  box-sizing: border-box;
}

.db-input.search-input:focus {
  border-color: #3b82f6;
  box-shadow: 0 0 0 3px rgba(59, 130, 246, 0.15);
}

.db-sub-controls {
  display: flex;
  align-items: center;
  gap: 8px;
}

.db-field-compact {
  display: flex;
  align-items: center;
  gap: 6px;
  font-size: 12px;
  color: #475569;
  white-space: nowrap;
}

.db-select-sm,
.db-input-sm {
  height: 34px;
  padding: 0 8px;
  border-radius: 6px;
  border: 1px solid #cbd5e1;
  background: #ffffff;
  font-size: 12px;
  box-sizing: border-box;
}

.db-input-sm {
  width: 64px;
  text-align: center;
}

.db-filter-wrap {
  border: 1px solid #e5e7eb;
  border-radius: 10px;
  padding: 10px;
  background: #f8fafc;
  margin-bottom: 10px;
}

.db-filter-head {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 10px;
  margin-bottom: 8px;
  font-size: 12px;
  font-weight: 600;
  color: #334155;
}

.db-filter-list {
  display: grid;
  gap: 8px;
}

.db-filter-item {
  display: grid;
  grid-template-columns: minmax(160px, 1fr) minmax(120px, 0.8fr) minmax(220px, 1.2fr) auto;
  gap: 8px;
  align-items: center;
}

.db-filter-item select,
.db-filter-item input {
  width: 100%;
}

.db-grid-help {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 12px;
  margin: 2px 0 10px;
}

.db-grid-help .subtext {
  margin: 0;
}

.db-grid-status {
  display: flex;
  align-items: center;
  justify-content: flex-end;
  gap: 8px;
  flex-wrap: wrap;
  color: #64748b;
  font-size: 12px;
}

.db-dirty-badge {
  display: inline-flex;
  align-items: center;
  padding: 3px 8px;
  border: 1px solid #f59e0b;
  border-radius: 999px;
  background: #fffbeb;
  color: #92400e;
  font-size: 11px;
  font-weight: 700;
}

.db-compact-btn {
  min-height: 30px;
  padding: 5px 9px;
  font-size: 12px;
}

.db-grid-wrap {
  width: 100%;
  min-width: 0;
  max-width: 100%;
  height: 750px !important;
  min-height: 700px !important;
  margin-top: 10px;
  border: 1px solid #dbe3ef;
  border-radius: 10px;
  box-sizing: border-box;
  overflow: hidden;
  background: #ffffff;
  box-shadow: inset 0 1px 0 rgba(255, 255, 255, 0.7);
}

.db-data-grid {
  display: block;
  width: 100%;
  min-width: 0;
  max-width: 100%;
  height: 100% !important;
  min-height: 700px !important;
  font-size: 12px;
}

.db-grid-wrap :deep(revo-grid),
.db-grid-wrap :deep(.revo-viewport),
.db-grid-wrap :deep(.main-viewport),
.db-grid-wrap :deep(.rg-view-wrap),
.db-grid-wrap :deep(revogr-viewport-template) {
  width: 100% !important;
  height: 100% !important;
  min-height: 700px !important;
  --rgRowBorderColor: #e5e7eb;
  --rgHeaderBackground: #f8fafc;
  --rgHeaderColor: #334155;
}

.db-grid-wrap :deep(.rg-header-cell) {
  white-space: nowrap;
  overflow: hidden;
  text-overflow: ellipsis;
  font-weight: 700;
}

.db-grid-wrap :deep(.db-grid-cell) {
  white-space: nowrap;
  overflow: hidden;
  text-overflow: ellipsis;
  line-height: 34px;
}

.db-grid-wrap :deep(.db-grid-cell--dirty) {
  background: #fff7ed !important;
  box-shadow: inset 3px 0 0 #f59e0b;
}

.db-pk-tag {
  display: inline-block;
  margin-left: 6px;
  font-size: 10px;
  line-height: 1;
  padding: 2px 4px;
  border-radius: 999px;
  background: #dbeafe;
  color: #1e40af;
  border: 1px solid #bfdbfe;
}

.db-cell-editor-mask {
  position: fixed;
  inset: 0;
  z-index: 10020;
  display: flex;
  justify-content: flex-end;
  background: rgba(15, 23, 42, 0.38);
  backdrop-filter: blur(2px);
}

.db-cell-editor-drawer {
  width: min(680px, 94vw);
  height: 100%;
  display: flex;
  flex-direction: column;
  background: #ffffff;
  border-left: 1px solid #cbd5e1;
  box-shadow: -18px 0 44px rgba(15, 23, 42, 0.2);
}

.db-cell-editor-header {
  display: flex;
  align-items: flex-start;
  justify-content: space-between;
  gap: 16px;
  padding: 20px 22px;
  border-bottom: 1px solid #e2e8f0;
  background: #f8fafc;
}

.db-cell-editor-header h3 {
  margin: 3px 0 0;
  color: #0f172a;
  overflow-wrap: anywhere;
}

.db-cell-editor-kicker {
  margin: 0;
  color: #64748b;
  font-size: 12px;
  font-weight: 700;
}

.db-cell-editor-meta {
  display: flex;
  align-items: center;
  gap: 7px;
  margin-top: 8px;
  color: #64748b;
  font-size: 12px;
  flex-wrap: wrap;
}

.db-cell-editor-body {
  flex: 1;
  min-height: 0;
  overflow: auto;
  display: grid;
  align-content: start;
  gap: 14px;
  padding: 20px 22px;
}

.db-null-toggle {
  display: inline-flex;
  align-items: center;
  gap: 8px;
  width: fit-content;
  color: #334155;
  font-size: 13px;
  font-weight: 600;
}

.db-null-toggle.disabled {
  color: #94a3b8;
}

.db-full-editor-field {
  min-width: 0;
}

.db-full-editor-field textarea {
  width: 100%;
  box-sizing: border-box;
  resize: vertical;
  min-height: 240px;
  padding: 10px 12px;
  border: 1px solid #cbd5e1;
  border-radius: 8px;
  background: #ffffff;
  color: #0f172a;
  font: 12px/1.55 ui-monospace, SFMono-Regular, Menlo, Consolas, monospace;
}

.db-full-editor-field textarea:focus {
  outline: none;
  border-color: #3b82f6;
  box-shadow: 0 0 0 3px rgba(59, 130, 246, 0.12);
}

.db-full-editor-field textarea:disabled {
  background: #f1f5f9;
  color: #64748b;
}

.db-json-actions {
  display: flex;
  align-items: center;
  gap: 10px;
  color: #64748b;
  font-size: 12px;
}

.db-cell-editor-error {
  margin: 0;
  padding: 9px 11px;
  border: 1px solid #fecaca;
  border-radius: 8px;
  background: #fef2f2;
  color: #b91c1c;
  font-size: 12px;
}

.db-original-value {
  min-width: 0;
  border: 1px solid #e2e8f0;
  border-radius: 9px;
  background: #f8fafc;
  overflow: hidden;
}

.db-original-value-head {
  display: flex;
  justify-content: space-between;
  gap: 12px;
  padding: 9px 11px;
  border-bottom: 1px solid #e2e8f0;
  color: #475569;
  font-size: 12px;
}

.db-original-value pre {
  max-height: 210px;
  margin: 0;
  padding: 11px;
  overflow: auto;
  white-space: pre-wrap;
  overflow-wrap: anywhere;
  color: #334155;
  font: 12px/1.5 ui-monospace, SFMono-Regular, Menlo, Consolas, monospace;
}

.db-cell-editor-footer {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 12px;
  padding: 14px 22px;
  border-top: 1px solid #e2e8f0;
  background: #ffffff;
}

.super-card {
  margin-top: 12px;
  border-color: #fca5a5;
  background: linear-gradient(180deg, #fff7f7 0%, #ffffff 100%);
}

.super-split {
  margin-top: 12px;
  display: grid;
  grid-template-columns: 1fr 1.4fr;
  gap: 12px;
}

.super-pane {
  border: 1px solid #e5e7eb;
  border-radius: 10px;
  padding: 10px;
  display: grid;
  gap: 10px;
  min-width: 0;
  max-width: 100%;
  box-sizing: border-box;
}

.super-pane h4 {
  margin: 0;
  font-size: 14px;
  color: #991b1b;
}

.super-preset-row {
  display: flex;
  align-items: flex-end;
  gap: 10px;
}

.terminal-output {
  min-height: 200px;
  max-height: 360px;
  overflow: auto;
  background: #0f172a;
  color: #e2e8f0;
  border-radius: 8px;
  padding: 10px;
  font-size: 12px;
  line-height: 1.5;
}

.super-terminal-actions {
  display: flex;
  align-items: center;
  gap: 8px;
  flex-wrap: wrap;
}

.super-files-wrap {
  border: 1px solid #e5e7eb;
  border-radius: 10px;
  overflow: auto;
  max-height: 280px;
}

.super-batch-toolbar {
  display: flex;
  align-items: flex-end;
  gap: 10px;
  flex-wrap: wrap;
}

.super-upload-dropzone {
  border: 1px dashed #93c5fd;
  border-radius: 10px;
  padding: 10px;
  background: #f8fbff;
  display: grid;
  gap: 8px;
  transition: all 0.15s ease;
}

.super-upload-dropzone.dragging {
  border-color: #2563eb;
  background: #eff6ff;
  box-shadow: inset 0 0 0 1px rgba(37, 99, 235, 0.25);
}

.super-upload-title {
  font-size: 13px;
  font-weight: 600;
  color: #1e3a8a;
}

.super-upload-actions {
  display: flex;
  align-items: center;
  gap: 10px;
  flex-wrap: wrap;
}

.super-upload-input {
  display: none;
}

.super-explorer {
  display: grid;
  grid-template-columns: 260px 1fr;
  gap: 10px;
}

.super-dir-tree {
  border: 1px solid #e5e7eb;
  border-radius: 10px;
  max-height: 280px;
  overflow: auto;
  background: #f8fafc;
}

.super-dir-tree-head {
  position: sticky;
  top: 0;
  z-index: 1;
  padding: 8px 10px;
  font-size: 12px;
  font-weight: 600;
  color: #334155;
  background: #eef2ff;
  border-bottom: 1px solid #e5e7eb;
}

.super-tree-node {
  display: grid;
}

.super-tree-row {
  width: 100%;
  border: none;
  background: transparent;
  text-align: left;
  cursor: pointer;
  padding: 7px 8px;
  display: flex;
  align-items: center;
  gap: 6px;
  color: #1f2937;
}

.super-tree-row:hover {
  background: rgba(59, 130, 246, 0.08);
}

.super-tree-row.active {
  background: rgba(37, 99, 235, 0.16);
  color: #1d4ed8;
  font-weight: 600;
}

.super-tree-row.child {
  padding-left: 18px;
}

.super-tree-row.child.grand {
  padding-left: 28px;
}

.super-tree-toggle {
  width: 14px;
  text-align: center;
  color: #475569;
}

.super-tree-label {
  word-break: break-all;
}

.super-context-mask {
  position: fixed;
  inset: 0;
  z-index: 1000;
}

.super-context-menu {
  position: fixed;
  min-width: 170px;
  background: #ffffff;
  border: 1px solid #d1d5db;
  border-radius: 8px;
  box-shadow: 0 12px 24px rgba(15, 23, 42, 0.18);
  padding: 6px;
  display: grid;
  gap: 4px;
}

.super-context-item {
  border: none;
  background: transparent;
  border-radius: 6px;
  text-align: left;
  padding: 8px 10px;
  cursor: pointer;
  font-size: 12px;
  color: #1f2937;
}

.super-context-item:hover {
  background: rgba(59, 130, 246, 0.12);
  color: #1d4ed8;
}

.super-files-table {
  table-layout: auto;
}

.super-files-table .super-select-col {
  width: 46px;
  text-align: center;
}

.super-files-table input[type='checkbox'] {
  width: 14px;
  height: 14px;
  cursor: pointer;
}

.super-row-selected td {
  background: rgba(37, 99, 235, 0.08);
}

.super-path-cell {
  max-width: 280px;
  word-break: break-all;
}

.super-file-actions {
  display: flex;
  gap: 8px;
  flex-wrap: wrap;
}

.super-editor-wrap {
  display: grid;
  gap: 8px;
}

.super-editor {
  width: 100%;
  border: 1px solid #d1d5db;
  border-radius: 8px;
  padding: 10px;
  font-family: ui-monospace, SFMono-Regular, Menlo, Consolas, monospace;
  font-size: 12px;
  line-height: 1.5;
  resize: vertical;
}

.super-editor-actions {
  display: flex;
  align-items: center;
  gap: 10px;
}

.audit-grid {
  margin-top: 12px;
  display: grid;
  grid-template-columns: repeat(auto-fit, minmax(220px, 1fr));
  gap: 12px;
}

.audit-list {
  margin: 0;
  padding-left: 16px;
  font-size: 12px;
  color: #334155;
  display: grid;
  gap: 4px;
}

/* ================= 操作审计日志双模样式系统 ================= */

.audit-main-card {
  overflow: visible;
  padding: 16px 20px;
}

.audit-total-badge {
  font-size: 11.5px;
  background: #0284c7;
  color: #ffffff;
  padding: 2px 8px;
  border-radius: 12px;
  font-weight: 600;
  display: inline-flex;
  align-items: center;
}

.header-title-box {
  display: flex;
  flex-direction: column;
  gap: 4px;
}

.header-actions-group {
  display: flex;
  gap: 8px;
  align-items: center;
  flex-shrink: 0;
}

.header-action-btn {
  height: 34px !important;
  padding: 0 14px !important;
  font-size: 12.5px !important;
  font-weight: 500 !important;
  display: inline-flex !important;
  align-items: center !important;
  justify-content: center !important;
  white-space: nowrap !important;
  border-radius: 6px !important;
}

.migrate-btn {
  border-color: #cbd5e1 !important;
  color: #0369a1 !important;
  background: #f0f9ff !important;
}

.migrate-btn:hover:not(:disabled) {
  background: #e0f2fe !important;
  border-color: #7dd3fc !important;
  color: #0284c7 !important;
}

/* 现代一体化流式筛选搜索条 (PC 宽屏与通用) */
.audit-search-filter-card {
  margin-top: 14px;
  background: #f8fafc;
  padding: 14px 16px;
  border-radius: 8px;
  border: 1px solid #e2e8f0;
  box-sizing: border-box;
  max-width: 100%;
}

.filter-inputs-grid {
  display: flex;
  flex-wrap: wrap;
  align-items: flex-end;
  gap: 12px;
  width: 100%;
  max-width: 100%;
  box-sizing: border-box;
}

.filter-inputs-grid .field {
  display: flex;
  flex-direction: column;
  gap: 4px;
  box-sizing: border-box;
  min-width: 0;
}

.filter-inputs-grid .field span {
  font-size: 11.5px;
  font-weight: 600;
  color: #475569;
  white-space: nowrap;
}

.filter-field-time {
  width: 125px;
}

.filter-field-project {
  width: 185px;
}

.filter-field-category {
  width: 165px;
}

.filter-field-user {
  width: 130px;
}

.filter-field-keyword {
  flex: 1 1 200px;
  min-width: 180px;
}

.filter-inputs-grid select,
.filter-inputs-grid input {
  height: 34px;
  padding: 0 10px;
  border: 1px solid #cbd5e1;
  border-radius: 6px;
  font-size: 12.5px;
  background: #ffffff;
  outline: none;
  width: 100%;
  min-width: 0;
  max-width: 100%;
  box-sizing: border-box;
  text-overflow: ellipsis;
  transition: border-color 0.2s ease, box-shadow 0.2s ease;
}

.filter-inputs-grid select:focus,
.filter-inputs-grid input:focus {
  border-color: #0284c7;
  box-shadow: 0 0 0 2px rgba(2, 132, 199, 0.15);
}

.filter-actions-inline {
  display: inline-flex;
  align-items: center;
  gap: 8px;
  height: 34px;
  flex-shrink: 0;
}

.filter-actions-inline .btn {
  height: 34px;
  padding: 0 14px;
  font-size: 12.5px;
  font-weight: 500;
  display: inline-flex;
  align-items: center;
  justify-content: center;
  gap: 4px;
  border-radius: 6px;
  white-space: nowrap;
  box-sizing: border-box;
}

/* 1. 桌面端表格样式 (>= 769px) */
.audit-table-wrap {
  margin-top: 14px;
  border: 1px solid #e2e8f0;
  border-radius: 8px;
  overflow: auto;
  -webkit-overflow-scrolling: touch;
  background: #ffffff;
  width: 100%;
  box-sizing: border-box;
}

.audit-table {
  width: 100%;
  min-width: 1740px;
  border-collapse: collapse;
  table-layout: fixed;
  font-size: 12px;
}

.audit-table th,
.audit-table td {
  border-bottom: 1px solid #e2e8f0;
  padding: 8px 10px;
  text-align: left;
  vertical-align: top;
  box-sizing: border-box;
}

.audit-table th {
  position: sticky;
  top: 0;
  z-index: 10;
  background: #f8fafc;
  color: #334155;
  font-weight: 600;
  border-bottom: 2px solid #cbd5e1;
  font-size: 12px;
}

.audit-table tbody tr:nth-child(even) {
  background-color: #fafbfc;
}

.audit-table tbody tr:hover {
  background-color: #f0f9ff;
}

.audit-table .col-time { width: 148px; }
.audit-table .col-user { width: 95px; }
.audit-table .col-ip { width: 112px; }
.audit-table .col-category { width: 88px; }
.audit-table .col-action { width: 98px; }
.audit-table .col-page { width: 230px; }
.audit-table .col-target { width: 250px; }
.audit-table .col-res { width: 102px; }
.audit-table .col-cpu { width: 68px; }
.audit-table .col-mem { width: 72px; }
.audit-table .col-os { width: 112px; }
.audit-table .col-browser { width: 106px; }
.audit-table .col-gpu { width: 250px; }

.col-env-cell {
  color: #334155;
  font-size: 11.5px;
  white-space: nowrap;
}

.col-gpu-cell {
  color: #475569;
  font-size: 11px;
  word-break: break-word;
  line-height: 1.35;
}

.device-alert-mini-badge {
  margin-left: 6px;
  background: #ef4444;
  color: #ffffff;
  border-radius: 999px;
  padding: 1px 6px;
  font-size: 10.5px;
  font-weight: 700;
}

.audit-device-panel {
  margin-top: 14px;
  padding: 14px 16px;
  background: #f8fafc;
  border: 1px solid #cbd5e1;
  border-radius: 10px;
  display: flex;
  flex-direction: column;
  gap: 14px;
}

.device-panel-header {
  display: flex;
  flex-wrap: wrap;
  justify-content: space-between;
  align-items: center;
  gap: 10px;
}

.device-panel-meta {
  display: flex;
  flex-direction: column;
  gap: 3px;
}

.device-panel-hint {
  font-size: 11.5px;
  color: #64748b;
}

.device-panel-actions {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 8px;
}

.device-kpi-pill {
  background: #ffffff;
  border: 1px solid #cbd5e1;
  color: #334155;
  padding: 3px 10px;
  border-radius: 999px;
  font-size: 11.5px;
  font-weight: 600;
}

.device-kpi-pill.is-warn {
  background: #fef2f2;
  border-color: #fca5a5;
  color: #b91c1c;
}

.device-panel-sections {
  display: grid;
  grid-template-columns: repeat(auto-fit, minmax(420px, 1fr));
  gap: 14px;
}

.device-subcard {
  background: #ffffff;
  border: 1px solid #e2e8f0;
  border-radius: 8px;
  padding: 12px 14px;
  display: flex;
  flex-direction: column;
  gap: 10px;
}

.device-subcard-title {
  font-size: 13px;
  font-weight: 600;
  color: #0f172a;
}

.device-subtable-wrap {
  max-height: 300px;
  overflow: auto;
  border: 1px solid #e2e8f0;
  border-radius: 6px;
}

.device-summary-table {
  width: 100%;
  border-collapse: collapse;
  font-size: 12px;
}

.device-summary-table th,
.device-summary-table td {
  padding: 7px 10px;
  border-bottom: 1px solid #e2e8f0;
  text-align: left;
  white-space: nowrap;
}

.device-summary-table th {
  position: sticky;
  top: 0;
  background: #f1f5f9;
  color: #334155;
  font-weight: 600;
}

.clickable-account-row {
  cursor: pointer;
}

.clickable-account-row:hover {
  background: #f0f9ff;
}

.account-link-btn {
  background: none;
  border: none;
  padding: 0;
  color: #0284c7;
  font-weight: 700;
  font-size: 12.5px;
  cursor: pointer;
  text-decoration: underline;
}

.device-count-badge {
  display: inline-block;
  padding: 2px 8px;
  border-radius: 999px;
  background: #e0f2fe;
  color: #0369a1;
  font-weight: 700;
  font-size: 11.5px;
}

.shared-alert-card {
  border-color: #fde68a;
  background: #fffbeb;
}

.shared-empty-ok {
  padding: 12px;
  border-radius: 6px;
  background: #ecfdf5;
  border: 1px solid #a7f3d0;
  color: #047857;
  font-size: 12px;
}

.shared-alert-list {
  display: flex;
  flex-direction: column;
  gap: 10px;
  max-height: 300px;
  overflow: auto;
}

.shared-alert-item {
  background: #ffffff;
  border: 1px solid #fcd34d;
  border-radius: 8px;
  padding: 10px 12px;
  display: flex;
  flex-direction: column;
  gap: 8px;
}

.shared-alert-top {
  display: flex;
  flex-wrap: wrap;
  justify-content: space-between;
  align-items: center;
  gap: 8px;
}

.shared-alert-badges {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 6px;
}

.shared-count-badge {
  background: #fef2f2;
  color: #b91c1c;
  border: 1px solid #fecaca;
  padding: 2px 8px;
  border-radius: 999px;
  font-size: 11px;
  font-weight: 700;
}

.shared-device-specs {
  display: flex;
  flex-wrap: wrap;
  gap: 10px;
  font-size: 11.5px;
  color: #475569;
  background: #f8fafc;
  padding: 6px 8px;
  border-radius: 6px;
}

.shared-accounts-chips {
  display: flex;
  flex-wrap: wrap;
  gap: 6px;
}

.shared-account-chip {
  background: #eff6ff;
  border: 1px solid #bfdbfe;
  color: #1e40af;
  border-radius: 6px;
  padding: 4px 8px;
  font-size: 11.5px;
  cursor: pointer;
  display: inline-flex;
  align-items: center;
  gap: 4px;
}

.shared-account-chip:hover {
  background: #dbeafe;
}

.shared-account-chip .chip-time {
  color: #64748b;
  font-size: 10.5px;
}

.device-detail-modal-card {
  width: min(1160px, 95vw) !important;
}

.device-detail-table th,
.device-detail-table td {
  vertical-align: top;
}

.gpu-wrap-cell {
  word-break: break-word;
  white-space: normal !important;
  font-size: 11px;
  color: #475569;
}

.chip-stack {
  display: flex;
  flex-wrap: wrap;
  gap: 4px;
}

.mini-spec-chip {
  background: #f1f5f9;
  border: 1px solid #cbd5e1;
  color: #0f172a;
  padding: 1px 6px;
  border-radius: 4px;
  font-size: 11px;
  font-family: monospace;
}

.card-env-row {
  display: flex;
  flex-wrap: wrap;
  gap: 5px;
}

.env-pill {
  background: #f1f5f9;
  border: 1px solid #cbd5e1;
  color: #334155;
  padding: 2px 6px;
  border-radius: 4px;
  font-size: 11px;
  word-break: break-all;
}

.col-time-cell {
  color: #64748b;
  font-size: 12px;
  white-space: nowrap;
  font-family: monospace;
}

.audit-user-chip {
  background: #f1f5f9;
  color: #0f172a;
  padding: 2px 8px;
  border-radius: 4px;
  font-weight: 600;
  font-size: 11.5px;
  display: inline-block;
}

.audit-cat-chip,
.cat-pill {
  display: inline-block;
  padding: 2px 6px;
  border-radius: 4px;
  font-size: 11px;
  font-weight: 600;
  background: #f1f5f9;
  color: #475569;
  border: 1px solid #cbd5e1;
}

.cat-navigation { background: #eff6ff !important; color: #1d4ed8 !important; border-color: #bfdbfe !important; }
.cat-click, .cat-action { background: #ecfdf5 !important; color: #047857 !important; border-color: #a7f3d0 !important; }
.cat-submit, .cat-api { background: #fdf4ff !important; color: #86198f !important; border-color: #f5d0fe !important; }
.cat-error { background: #fef2f2 !important; color: #b91c1c !important; border-color: #fecaca !important; }

.audit-act-chip,
.act-pill {
  display: inline-block;
  padding: 2px 6px;
  border-radius: 4px;
  font-size: 11px;
  font-weight: 600;
  background: #f8fafc;
  border: 1px solid #e2e8f0;
  color: #0f172a;
  font-family: monospace;
}

.col-page-cell .page-path-text {
  color: #0369a1;
  font-family: monospace;
  font-size: 11.5px;
  display: block;
  max-width: 100%;
  word-break: break-all;
  white-space: normal;
  line-height: 1.4;
}

.target-detail-wrapper {
  display: flex;
  flex-direction: column;
  gap: 4px;
  width: 100%;
}

.target-text-preview {
  max-height: 48px;
  overflow: hidden;
  font-size: 11.5px;
  background: #f8fafc;
  padding: 6px 8px;
  border-radius: 4px;
  border: 1px solid #e2e8f0;
  word-break: break-all;
  overflow-wrap: break-word;
  line-height: 1.45;
  color: #334155;
  font-family: monospace;
  transition: max-height 0.2s ease;
}

.target-text-preview.is-expanded {
  max-height: 450px;
  overflow-y: auto;
  background: #ffffff;
  border-color: #93c5fd;
  box-shadow: 0 1px 3px rgba(0,0,0,0.05);
}

.detail-expand-toggle-btn {
  background: none;
  border: none;
  color: #0284c7;
  font-size: 11.5px;
  cursor: pointer;
  text-align: left;
  padding: 0;
  font-weight: 600;
  align-self: flex-start;
}

.detail-expand-toggle-btn:hover {
  text-decoration: underline;
}

/* ================= 生产环境历史日志迁移工作台弹窗样式 ================= */

.audit-migration-modal {
  position: fixed;
  inset: 0;
  z-index: 3000;
  display: flex;
  align-items: center;
  justify-content: center;
  padding: 16px;
  box-sizing: border-box;
}

.audit-migration-modal__mask {
  position: absolute;
  inset: 0;
  background: rgba(15, 23, 42, 0.55);
  backdrop-filter: blur(2px);
}

.audit-migration-modal__card {
  position: relative;
  width: min(880px, calc(100vw - 32px));
  max-height: calc(100vh - 48px);
  overflow-y: auto;
  background: #ffffff;
  border-radius: 12px;
  border: 1px solid #cbd5e1;
  box-shadow: 0 20px 48px rgba(15, 23, 42, 0.28);
  padding: 20px 24px;
  display: flex;
  flex-direction: column;
  gap: 16px;
  box-sizing: border-box;
  animation: migModalFadeIn 0.2s ease-out;
}

@keyframes migModalFadeIn {
  from { opacity: 0; transform: scale(0.96) translateY(10px); }
  to { opacity: 1; transform: scale(1) translateY(0); }
}

.audit-migration-modal__header {
  display: flex;
  align-items: flex-start;
  justify-content: space-between;
  gap: 12px;
  border-bottom: 1px solid #f1f5f9;
  padding-bottom: 12px;
}

.modal-title-group h3 {
  font-size: 16px;
  font-weight: 700;
  color: #0f172a;
}

.modal-subtext {
  margin: 4px 0 0 0;
  font-size: 12.5px;
  color: #64748b;
  line-height: 1.45;
}

.modal-subtext code {
  background: #f1f5f9;
  padding: 1px 4px;
  border-radius: 4px;
  color: #0369a1;
  font-size: 11.5px;
}

.audit-migration-modal__close {
  border: none;
  background: transparent;
  font-size: 22px;
  line-height: 1;
  cursor: pointer;
  color: #64748b;
  padding: 2px 6px;
  border-radius: 4px;
  transition: all 0.2s ease;
}

.audit-migration-modal__close:hover:not(:disabled) {
  color: #0f172a;
  background: #f1f5f9;
}

/* 4 格状态大盘 */
.migration-overview-grid {
  display: grid;
  grid-template-columns: repeat(4, 1fr);
  gap: 10px;
}

.mig-stat-card {
  background: #f8fafc;
  border: 1px solid #e2e8f0;
  border-radius: 8px;
  padding: 10px 12px;
  display: flex;
  flex-direction: column;
  gap: 4px;
}

.stat-label {
  font-size: 11.5px;
  color: #64748b;
  font-weight: 500;
}

.stat-val {
  font-size: 18px;
  font-weight: 700;
  color: #0f172a;
}

.stat-val small {
  font-size: 11.5px;
  font-weight: 500;
  color: #64748b;
}

.text-primary { color: #0284c7 !important; }
.text-success { color: #059669 !important; }
.text-accent { color: #7c3aed !important; }

/* 运行动画框 */
.migration-running-box {
  background: #eff6ff;
  border: 1px solid #bfdbfe;
  border-radius: 8px;
  padding: 12px 16px;
}

.running-spinner-row {
  display: flex;
  align-items: center;
  gap: 8px;
  font-size: 13px;
  font-weight: 600;
  color: #1d4ed8;
}

.running-spinner {
  font-size: 18px;
  animation: spinSlow 1.5s infinite linear;
}

@keyframes spinSlow {
  from { transform: rotate(0deg); }
  to { transform: rotate(360deg); }
}

/* 文件明细列表 */
.migration-files-section {
  display: flex;
  flex-direction: column;
  gap: 8px;
}

.section-title-row {
  display: flex;
  align-items: center;
  justify-content: space-between;
}

.section-title-row h4 {
  font-size: 13.5px;
  font-weight: 600;
  color: #334155;
}

.migration-table-wrap {
  border: 1px solid #e2e8f0;
  border-radius: 8px;
  max-height: 280px;
  overflow-y: auto;
  background: #ffffff;
}

.migration-table {
  width: 100%;
  border-collapse: collapse;
  font-size: 12px;
}

.migration-table th,
.migration-table td {
  padding: 8px 10px;
  border-bottom: 1px solid #f1f5f9;
  text-align: left;
}

.migration-table th {
  background: #f8fafc;
  color: #475569;
  font-weight: 600;
  position: sticky;
  top: 0;
  z-index: 2;
  border-bottom: 1px solid #e2e8f0;
}

.file-name-code {
  color: #0369a1;
  font-weight: 600;
}

.col-path code {
  color: #64748b;
  font-size: 11px;
}

.status-badge {
  display: inline-block;
  padding: 2px 8px;
  border-radius: 12px;
  font-size: 11px;
  font-weight: 600;
  white-space: nowrap;
}

.status-badge.pending { background: #f1f5f9; color: #475569; border: 1px solid #cbd5e1; }
.status-badge.writing { background: #eff6ff; color: #1d4ed8; border: 1px solid #bfdbfe; }
.status-badge.success { background: #ecfdf5; color: #047857; border: 1px solid #a7f3d0; }
.status-badge.error { background: #fef2f2; color: #b91c1c; border: 1px solid #fecaca; }

/* 底部操作 */
.audit-migration-modal__footer {
  display: flex;
  align-items: center;
  justify-content: space-between;
  flex-wrap: wrap;
  gap: 12px;
  border-top: 1px solid #f1f5f9;
  padding-top: 14px;
}

.footer-tip {
  font-size: 12px;
  color: #64748b;
}

.footer-actions {
  display: flex;
  align-items: center;
  gap: 8px;
}

.start-mig-btn {
  font-weight: 600 !important;
  padding: 0 18px !important;
}

/* 2. 移动端时间线卡片流专属样式 (<= 768px) */
.mobile-only-cards {
  display: none;
}

.audit-cards-container {
  display: flex;
  flex-direction: column;
  gap: 10px;
  margin-top: 12px;
}

.audit-mobile-card {
  background: #ffffff;
  border: 1px solid #e2e8f0;
  border-radius: 8px;
  padding: 12px 14px;
  display: flex;
  flex-direction: column;
  gap: 8px;
  box-shadow: 0 1px 3px rgba(0, 0, 0, 0.04);
  border-left: 4px solid #0284c7;
  text-align: left;
}

.card-top-row {
  display: flex;
  justify-content: space-between;
  align-items: center;
  gap: 8px;
  padding-bottom: 6px;
  border-bottom: 1px dashed #e2e8f0;
}

.card-top-row .time-badge {
  font-size: 12px;
  color: #64748b;
  font-weight: 500;
}

.card-top-row .user-badge {
  background: #f0fdf4;
  color: #15803d;
  border: 1px solid #bbf7d0;
  padding: 2px 8px;
  border-radius: 12px;
  font-size: 11.5px;
  font-weight: 600;
}

.card-tags-row {
  display: flex;
  flex-wrap: wrap;
  gap: 6px;
  align-items: center;
}

.ip-pill {
  background: #faf5ff;
  color: #7e22ce;
  border: 1px solid #e9d5ff;
  font-size: 11px;
  padding: 2px 6px;
  border-radius: 4px;
  font-family: monospace;
}

.card-page-row {
  display: flex;
  gap: 6px;
  align-items: flex-start;
  font-size: 12px;
  background: #f8fafc;
  padding: 6px 8px;
  border-radius: 4px;
  word-break: break-all;
}

.card-page-row .field-title,
.card-detail-section .field-title {
  font-weight: 600;
  color: #475569;
  font-size: 11.5px;
  white-space: nowrap;
}

.card-page-row .page-link {
  color: #0369a1;
  font-family: monospace;
  font-size: 11.5px;
}

.card-detail-section {
  display: flex;
  flex-direction: column;
  gap: 4px;
}

.detail-sec-header {
  display: flex;
  justify-content: space-between;
  align-items: center;
}

.expand-btn {
  background: none;
  border: none;
  color: #0284c7;
  font-size: 11px;
  cursor: pointer;
  padding: 0;
  font-weight: 600;
}

.detail-code-box {
  background: #f8fafc;
  border: 1px solid #e2e8f0;
  border-radius: 6px;
  padding: 6px 8px;
  font-size: 11.5px;
  word-break: break-all;
  line-height: 1.45;
  color: #334155;
  font-family: monospace;
}

.detail-code-box.is-collapsed {
  max-height: 48px;
  overflow: hidden;
  position: relative;
}

/* ================= 全面移动端与多尺寸响应式排版适配系统 ================= */

@media (max-width: 1200px) {
  .top-header {
    flex-direction: column;
    align-items: flex-start;
  }

  .toolbar {
    flex-direction: column;
    align-items: stretch;
  }

  .system-actions {
    width: 100%;
    justify-content: space-between;
    flex-wrap: wrap;
  }

  .editor-modal {
    width: 95vw;
  }

  .super-split {
    grid-template-columns: 1fr;
  }

  .super-preset-row {
    flex-direction: column;
    align-items: stretch;
  }

  .super-explorer {
    grid-template-columns: 1fr;
  }

  .db-filter-item {
    grid-template-columns: 1fr;
  }

  .db-grid-help {
    align-items: flex-start;
    flex-direction: column;
  }

  .db-grid-status {
    justify-content: flex-start;
  }
}

/* 中等屏幕与平板适配 (<= 900px)：三栏权限矩阵自适应转换 */
@media (max-width: 900px) {
  .matrix-three-columns-layout {
    display: flex !important;
    flex-direction: column !important;
    min-height: auto !important;
    max-height: none !important;
  }

  .project-nav-column,
  .role-nav-column {
    border-right: none !important;
    border-bottom: 1px solid #e2e8f0 !important;
    background: #f8fafc !important;
  }

  .project-nav-column .column-header,
  .role-nav-column .column-header {
    padding: 8px 12px !important;
    background: #f1f5f9 !important;
  }

  .project-nav-column .column-header h4,
  .role-nav-column .column-header h4 {
    font-size: 13px !important;
  }

  .project-nav-column .column-list,
  .role-nav-column .column-list {
    display: flex !important;
    flex-direction: row !important;
    flex-wrap: nowrap !important;
    overflow-x: auto !important;
    -webkit-overflow-scrolling: touch !important;
    padding: 8px 10px !important;
    gap: 6px !important;
    scrollbar-width: none !important;
    max-height: none !important;
  }

  .project-nav-column .column-list::-webkit-scrollbar,
  .role-nav-column .column-list::-webkit-scrollbar {
    display: none !important;
  }

  .project-nav-column .nav-list-btn,
  .role-nav-column .nav-list-btn {
    flex-shrink: 0 !important;
    width: auto !important;
    white-space: nowrap !important;
    padding: 6px 12px !important;
    font-size: 12px !important;
    border-radius: 6px !important;
    border: 1px solid #cbd5e1 !important;
    background: #ffffff !important;
    border-left: 1px solid #cbd5e1 !important;
  }

  .project-nav-column .nav-list-btn.active,
  .role-nav-column .nav-list-btn.active {
    background: #0284c7 !important;
    color: #ffffff !important;
    border-color: #0284c7 !important;
  }

  .project-nav-column .nav-list-btn.active .btn-icon,
  .role-nav-column .nav-list-btn.active .btn-badge {
    background: rgba(255, 255, 255, 0.25) !important;
    color: #ffffff !important;
  }

  .settings-panel-column {
    width: 100% !important;
  }

  .permission-scroll-container {
    padding: 12px !important;
    max-height: none !important;
    overflow-y: visible !important;
  }

  .switches-grid-reborn {
    grid-template-columns: 1fr !important;
    gap: 8px !important;
  }
}

/* 桌面端辅助结构保持透明不改变既有 Flex 排版 */
.files-toolbar-actions {
  display: contents;
}

.permission-central-title {
  margin: 0;
  font-size: 15px;
  color: #0f172a;
  display: flex;
  align-items: center;
  flex-wrap: wrap;
  gap: 8px;
}

.permission-central-badge {
  font-size: 11px;
  background: #0284c7;
  color: #fff;
  padding: 2px 8px;
  border-radius: 12px;
  font-weight: 500;
}

.permission-central-btn {
  display: inline-flex;
  align-items: center;
  gap: 6px;
  white-space: nowrap;
  height: 34px;
}

.audit-title-heading {
  margin: 0;
  display: flex;
  align-items: center;
  flex-wrap: wrap;
  gap: 8px;
}

/* 数据库备份与恢复 Tab 桌面端基础样式 */
.db-backup-hero-card {
  background: #f8fafc;
  border: 1px solid #cbd5e1;
  border-radius: 8px;
  padding: 18px;
  margin-bottom: 20px;
}

.db-backup-hero-head {
  display: flex;
  justify-content: space-between;
  align-items: center;
  flex-wrap: wrap;
  gap: 15px;
  margin-bottom: 12px;
}

.db-backup-hero-info {
  min-width: 0;
  flex: 1 1 280px;
}

.db-backup-hero-title {
  margin: 0;
  font-size: 16px;
  color: #0f172a;
  display: flex;
  align-items: center;
  flex-wrap: wrap;
  gap: 8px;
}

.db-backup-badge {
  font-size: 11px;
  background: #0284c7;
  color: #fff;
  padding: 2px 8px;
  border-radius: 12px;
  font-weight: 500;
}

.db-backup-dir-line {
  margin: 6px 0 0;
  font-size: 13px;
  color: #64748b;
  line-height: 1.5;
  word-break: break-all;
}

.db-backup-dir-code {
  background: #e2e8f0;
  padding: 2px 6px;
  border-radius: 4px;
  color: #0f172a;
  word-break: break-all;
}

.db-backup-hero-actions {
  display: flex;
  gap: 10px;
  flex-wrap: wrap;
}

.db-backup-create-btn,
.db-backup-upload-btn,
.db-backup-refresh-btn {
  display: inline-flex;
  align-items: center;
  justify-content: center;
  gap: 6px;
  height: 36px;
  border-radius: 6px;
  cursor: pointer;
}

.db-backup-create-btn,
.db-backup-upload-btn {
  padding: 0 16px;
}

.db-backup-refresh-btn {
  padding: 0 12px;
}

.db-backup-upload-btn,
.db-backup-refresh-btn {
  background: #fff;
  border-color: #cbd5e1;
}

.db-backup-stats-bar {
  font-size: 12px;
  color: #475569;
  background: #fff;
  border: 1px solid #e2e8f0;
  padding: 10px 14px;
  border-radius: 6px;
  display: flex;
  gap: 10px 25px;
  flex-wrap: wrap;
}

.remote-sync-card {
  background: linear-gradient(135deg, #f0f9ff 0%, #e0f2fe 100%);
  border: 1px solid #7dd3fc;
  border-radius: 8px;
  padding: 18px;
  margin-bottom: 20px;
  box-shadow: 0 2px 8px rgba(2, 132, 199, 0.08);
}

.remote-sync-head {
  display: flex;
  justify-content: space-between;
  align-items: center;
  flex-wrap: wrap;
  gap: 12px;
  margin-bottom: 12px;
}

.remote-sync-info {
  min-width: 0;
  flex: 1 1 280px;
}

.remote-sync-title {
  margin: 0;
  font-size: 15px;
  color: #0369a1;
  display: flex;
  align-items: center;
  flex-wrap: wrap;
  gap: 8px;
}

.remote-sync-desc {
  margin: 5px 0 0;
  font-size: 12.5px;
  color: #075985;
  overflow-wrap: anywhere;
}

.remote-sync-url-code {
  word-break: break-all;
}

.remote-sync-actions {
  display: flex;
  gap: 8px;
  align-items: center;
  flex-wrap: wrap;
}

.remote-sync-hero-btn,
.remote-sync-latest-btn,
.remote-sync-secondary-btn,
.remote-sync-config-btn {
  display: inline-flex;
  align-items: center;
  justify-content: center;
  gap: 6px;
  height: 36px;
  border-radius: 6px;
  cursor: pointer;
  transition: all 0.2s ease;
}

.remote-sync-hero-btn {
  height: 38px;
  padding: 0 18px;
  font-size: 13.5px;
  font-weight: 700;
  color: #ffffff;
  background: linear-gradient(135deg, #0284c7 0%, #2563eb 100%);
  border: 1px solid #0369a1;
  box-shadow: 0 4px 12px rgba(2, 132, 199, 0.28);
}

.remote-sync-hero-btn:hover:not(:disabled) {
  background: linear-gradient(135deg, #0369a1 0%, #1d4ed8 100%);
  box-shadow: 0 6px 16px rgba(2, 132, 199, 0.36);
  transform: translateY(-1px);
}

.remote-sync-rec-tag {
  font-size: 10.5px;
  font-weight: 700;
  line-height: 1;
  padding: 3px 6px;
  border-radius: 999px;
  background: rgba(255, 255, 255, 0.22);
  color: #ffffff;
  border: 1px solid rgba(255, 255, 255, 0.35);
}

.remote-sync-latest-btn,
.remote-sync-secondary-btn,
.remote-sync-config-btn {
  padding: 0 12px;
  background: #fff;
  border-color: #7dd3fc;
  color: #0369a1;
}

.remote-sync-config-btn {
  padding: 0 10px;
}

.remote-sync-drawer {
  margin-top: 14px;
  padding: 14px 16px;
  background: #ffffff;
  border: 1px solid #bae6fd;
  border-radius: 6px;
}

.remote-sync-drawer-head {
  font-weight: 600;
  font-size: 13px;
  color: #0c4a6e;
  margin-bottom: 10px;
  display: flex;
  justify-content: space-between;
  align-items: center;
  flex-wrap: wrap;
  gap: 6px;
}

.remote-sync-drawer-hint {
  font-size: 11px;
  color: #64748b;
  font-weight: normal;
  word-break: break-all;
}

.remote-sync-form-grid {
  display: grid;
  grid-template-columns: repeat(auto-fit, minmax(220px, 1fr));
  gap: 12px;
  margin-bottom: 12px;
}

.remote-sync-label {
  display: block;
  font-size: 12px;
  color: #334155;
  font-weight: 600;
  margin-bottom: 4px;
}

.remote-sync-input {
  width: 100%;
  height: 34px;
  padding: 0 8px;
  border: 1px solid #cbd5e1;
  border-radius: 6px;
  font-size: 12.5px;
  box-sizing: border-box;
}

.remote-sync-drawer-footer {
  display: flex;
  justify-content: space-between;
  align-items: center;
  flex-wrap: wrap;
  gap: 10px;
  padding-top: 8px;
  border-top: 1px dashed #e2e8f0;
}

.remote-sync-checks {
  display: flex;
  flex-wrap: wrap;
  gap: 10px 14px;
  align-items: center;
}

.remote-sync-check-item {
  font-size: 12px;
  color: #475569;
  display: flex;
  align-items: center;
  gap: 6px;
  cursor: pointer;
}

.remote-sync-check-item.is-highlight {
  color: #0369a1;
  font-weight: 500;
}

.remote-sync-drawer-btns {
  display: flex;
  gap: 8px;
}

.remote-sync-drawer-btns .btn {
  height: 32px;
  font-size: 12px;
  padding: 0 12px;
  cursor: pointer;
}

.remote-sync-status-msg {
  margin-top: 10px;
  font-size: 12.5px;
  padding: 8px 12px;
  border-radius: 6px;
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 8px;
  word-break: break-word;
}

.remote-sync-status-msg.is-error {
  background: #fef2f2;
  color: #b91c1c;
  border: 1px solid #fca5a5;
}

.remote-sync-status-msg.is-ok {
  background: #f0fdf4;
  color: #15803d;
  border: 1px solid #86efac;
}

.remote-sync-status-close {
  background: none;
  border: none;
  cursor: pointer;
  color: inherit;
  font-size: 12px;
  flex-shrink: 0;
}

/* 弹窗辅助样式 */
.modal-header-text {
  min-width: 0;
  flex: 1;
}

.restore-config-body {
  padding: 20px !important;
  max-height: 70vh;
  overflow-y: auto;
  gap: 14px !important;
}

.restore-section-block {
  margin-bottom: 4px;
}

.restore-section-top {
  display: flex;
  justify-content: space-between;
  align-items: center;
  flex-wrap: wrap;
  gap: 6px;
  margin-bottom: 6px;
}

.restore-section-label {
  font-weight: 600;
  font-size: 13px;
  color: #334155;
  display: block;
  margin-bottom: 8px;
}

.restore-section-top .restore-section-label {
  margin-bottom: 0;
}

.restore-mode-group {
  display: flex;
  flex-wrap: wrap;
  gap: 10px 15px;
}

.restore-radio-option {
  display: flex;
  align-items: center;
  gap: 6px;
  cursor: pointer;
  font-size: 13px;
}

.restore-clean-box {
  background: #fffbe0;
  border: 1px solid #ffe58f;
  padding: 10px 12px;
  border-radius: 6px;
}

.restore-clean-label {
  display: flex;
  align-items: center;
  gap: 8px;
  cursor: pointer;
  font-size: 13px;
  color: #d46b08;
  font-weight: 500;
}

.restore-tip-banner {
  font-size: 12px;
  color: #64748b;
  margin-bottom: 8px;
  background: #f1f5f9;
  padding: 6px 10px;
  border-radius: 4px;
  line-height: 1.5;
}

.restore-toc-box {
  border: 1px solid #e2e8f0;
  border-radius: 6px;
  padding: 12px;
  background: #fafafa;
}

.restore-tables-head {
  display: flex;
  justify-content: space-between;
  align-items: center;
  flex-wrap: wrap;
  gap: 6px;
  margin-bottom: 6px;
}

.restore-tables-grid {
  max-height: 160px;
  overflow-y: auto;
  background: #fff;
  border: 1px solid #cbd5e1;
  border-radius: 4px;
  padding: 8px;
  font-size: 12px;
  display: grid;
  grid-template-columns: repeat(auto-fill, minmax(200px, 1fr));
  gap: 6px;
}

.restore-table-item {
  display: flex;
  align-items: center;
  gap: 5px;
  cursor: pointer;
  min-width: 0;
}

.restore-table-item span {
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.restore-modal-footer {
  background: #f8fafc !important;
  border-top: 1px solid #cbd5e1 !important;
  padding: 12px 20px !important;
  display: flex !important;
  justify-content: flex-end !important;
  gap: 10px !important;
}

.dark-modal-header {
  background: #1e293b !important;
  border-bottom: 1px solid #334155 !important;
  padding: 12px 20px !important;
}

.dark-modal-title {
  margin: 0 !important;
  font-size: 14px !important;
  color: #38bdf8 !important;
  display: flex !important;
  align-items: center !important;
  flex-wrap: wrap !important;
  gap: 8px !important;
}

.dark-modal-body {
  padding: 16px;
  overflow-y: auto;
}

.dark-terminal-log-box {
  height: 360px;
  overflow-y: auto;
  background: #020617;
  border: 1px solid #1e293b;
  border-radius: 6px;
  padding: 12px;
  font-family: Consolas, Monaco, monospace;
  font-size: 12px;
  line-height: 1.6;
  color: #4ade80;
}

.dark-terminal-log-box.is-pull-log {
  height: 220px;
  padding: 10px 12px;
  line-height: 1.55;
}

.dark-modal-footer {
  background: #1e293b;
  padding: 12px 20px;
  border-top: 1px solid #334155;
  display: flex;
  justify-content: space-between;
  align-items: center;
  flex-wrap: wrap;
  gap: 10px;
}

.dark-modal-footer-btns {
  display: flex;
  gap: 8px;
  flex-wrap: wrap;
}

.remote-backups-header {
  background: #f0f9ff !important;
  border-bottom: 1px solid #bae6fd !important;
  padding: 14px 20px !important;
}

.remote-backups-title {
  margin: 0 !important;
  font-size: 15px !important;
  color: #0369a1 !important;
  display: flex !important;
  align-items: center !important;
  flex-wrap: wrap !important;
  gap: 8px !important;
}

.remote-url-pill {
  font-size: 11px;
  background: #0284c7;
  color: #fff;
  padding: 1px 6px;
  border-radius: 4px;
  word-break: break-all;
}

.remote-backups-body {
  padding: 16px !important;
  max-height: 65vh;
  overflow-y: auto;
}

.remote-backups-footer {
  padding: 12px 20px;
  background: #f8fafc;
  border-top: 1px solid #e2e8f0;
  display: flex;
  justify-content: space-between;
  align-items: center;
  flex-wrap: wrap;
  gap: 10px;
}

/* 移动端专用卡片流默认隐藏（<=768px 显示） */
.super-mobile-files-list,
.accounts-mobile-cards,
.db-backup-mobile-cards,
.remote-backups-mobile-cards {
  display: none;
}

.super-mobile-select-bar {
  padding: 8px 10px;
  background: #f8fafc;
  border-bottom: 1px solid #e2e8f0;
}

.super-mobile-select-all {
  display: inline-flex;
  align-items: center;
  gap: 8px;
  font-size: 12.5px;
  font-weight: 600;
  color: #334155;
  cursor: pointer;
}

.super-mobile-file-card,
.account-mobile-card,
.db-backup-mobile-card,
.remote-backup-mobile-card {
  background: #ffffff;
  border: 1px solid #e2e8f0;
  border-radius: 10px;
  padding: 12px;
  display: flex;
  flex-direction: column;
  gap: 8px;
  box-shadow: 0 1px 3px rgba(15, 23, 42, 0.04);
  box-sizing: border-box;
  min-width: 0;
}

.super-mobile-file-card {
  border-radius: 8px;
  padding: 10px 12px;
}

.super-mobile-file-card.super-row-selected {
  background: #eff6ff;
  border-color: #93c5fd;
}

.super-mobile-file-top {
  display: flex;
  align-items: flex-start;
  gap: 8px;
}

.super-mobile-file-check {
  display: flex;
  align-items: flex-start;
  gap: 8px;
  cursor: pointer;
  min-width: 0;
  flex: 1;
}

.super-mobile-file-check input {
  margin-top: 3px;
  flex-shrink: 0;
}

.super-mobile-file-icon {
  flex-shrink: 0;
}

.super-mobile-file-name {
  font-size: 13px;
  font-weight: 600;
  color: #0f172a;
  word-break: break-all;
  line-height: 1.4;
}

.super-mobile-file-meta {
  display: flex;
  align-items: center;
  gap: 8px;
  font-size: 12px;
  color: #64748b;
}

.super-type-pill {
  background: #f1f5f9;
  color: #475569;
  border: 1px solid #cbd5e1;
  padding: 1px 6px;
  border-radius: 4px;
  font-size: 11px;
  font-weight: 600;
}

.super-type-pill.is-dir {
  background: #eff6ff;
  color: #1d4ed8;
  border-color: #bfdbfe;
}

.super-mobile-file-actions,
.account-mobile-actions {
  display: grid;
  grid-template-columns: 1fr 1fr;
  gap: 8px;
}

.account-mobile-top,
.db-backup-mobile-top {
  display: flex;
  justify-content: space-between;
  align-items: flex-start;
  gap: 8px;
  flex-wrap: wrap;
  padding-bottom: 6px;
  border-bottom: 1px dashed #e2e8f0;
}

.account-mobile-name {
  font-size: 14px;
  color: #0f172a;
  word-break: break-all;
}

.account-mobile-meta {
  display: grid;
  grid-template-columns: 1fr 1fr;
  gap: 8px;
}

.account-meta-row {
  display: flex;
  flex-direction: column;
  gap: 4px;
  min-width: 0;
}

.account-meta-row .meta-label {
  font-size: 11px;
  color: #64748b;
  font-weight: 600;
}

.account-pwd-code {
  background: #f1f5f9;
  padding: 3px 8px;
  border-radius: 4px;
  font-size: 12px;
  color: #334155;
  word-break: break-all;
  width: fit-content;
  max-width: 100%;
}

.db-backup-mobile-name,
.remote-backup-mobile-name {
  font-size: 13px;
  font-weight: 600;
  color: #0f172a;
  word-break: break-all;
  line-height: 1.4;
  flex: 1;
  min-width: 0;
}

.db-backup-fmt-pill {
  padding: 2px 8px;
  border-radius: 4px;
  font-size: 11px;
  font-weight: 600;
  color: #fff;
  flex-shrink: 0;
}

.db-backup-fmt-pill.is-custom {
  background: #0284c7;
}

.db-backup-fmt-pill.is-plain {
  background: #64748b;
}

.db-backup-mobile-meta {
  display: flex;
  flex-wrap: wrap;
  gap: 6px 14px;
  font-size: 12px;
  color: #64748b;
}

.db-backup-mobile-actions {
  display: grid;
  grid-template-columns: 1fr 1fr 1fr;
  gap: 6px;
}

.remote-backup-pull-btn {
  width: 100%;
  height: 34px;
  justify-content: center;
}

.cache-worker-grid {
  display: grid;
  grid-template-columns: repeat(auto-fit, minmax(220px, 1fr));
  gap: 12px;
  margin: 12px 0;
}
.cache-worker-card {
  border: 1px solid #d9e3f2;
  border-radius: 14px;
  background: #f8fbff;
  padding: 12px 14px;
  display: flex;
  flex-direction: column;
  gap: 8px;
}
.cache-worker-card.is-running {
  border-color: #93c5fd;
  background: #eff6ff;
}
.cache-worker-card.is-completed {
  border-color: #86efac;
  background: #f0fdf4;
}
.cache-worker-card.is-failed {
  border-color: #fca5a5;
  background: #fef2f2;
}
.cache-worker-card.is-aborted {
  border-color: #fcd34d;
  background: #fffbeb;
}
.cache-worker-card__header {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 10px;
}
.cache-worker-card__title {
  font-size: 14px;
  font-weight: 700;
  color: #0f172a;
}
.cache-worker-card__badge {
  border-radius: 999px;
  padding: 2px 9px;
  font-size: 12px;
  font-weight: 700;
  color: #334155;
  background: #e2e8f0;
}
.cache-worker-card__message {
  font-size: 13px;
  line-height: 1.6;
  color: #334155;
}
.cache-worker-card__meta {
  display: flex;
  flex-wrap: wrap;
  gap: 6px 12px;
  font-size: 12px;
  color: #64748b;
}
.cache-job-log-panel__title {
  margin-bottom: 8px;
  font-size: 12px;
  font-weight: 700;
  letter-spacing: 0.08em;
  color: #64748b;
  text-transform: uppercase;
}

/* ================================================================== */
/* 账户与权限管理大盘极致美学样式 (2026-07-02 重构优化版 - 浅色统一风格)
/* ================================================================== */
.accounts-management-block {
  display: flex;
  flex-direction: column;
  gap: 1.2rem;
  padding: 0.2rem;
  width: 100%;
}

/* 升级为 iOS 风格的 Segmented Control */
.sub-tab-segmented-container {
  display: flex;
  justify-content: center;
  margin-bottom: 0.8rem;
  width: 100%;
}

.segmented-control {
  display: inline-flex;
  background: #e2e8f0; 
  padding: 4px;
  border-radius: 8px;
  border: 1px solid #cbd5e1;
}

.segmented-btn {
  background: transparent;
  border: none;
  color: #475569; 
  padding: 0.5rem 1.5rem;
  font-size: 0.9rem;
  font-weight: 600;
  cursor: pointer;
  border-radius: 6px;
  transition: all 0.25s ease;
  display: flex;
  align-items: center;
  gap: 0.4rem;
}

.segmented-btn:hover {
  color: #0f172a;
}

.segmented-btn.active {
  color: #2563eb; 
  background: #ffffff; 
  box-shadow: 0 2px 6px rgba(0, 0, 0, 0.08), 
              0 1px 2px rgba(0, 0, 0, 0.04);
}

/* 账户列表相关 (支持多选角色并撑满宽度) */
.accounts-list-view {
  width: 100%;
}

.account-card {
  width: 100% !important;
  box-sizing: border-box;
}

.table-container {
  width: 100% !important;
  overflow-x: auto;
}

.admin-table {
  width: 100% !important;
  border-collapse: collapse;
  table-layout: auto; 
}

/* 合理规划列宽度，拥有系统用户组列自适应扩展撑满 */
.admin-table th:nth-child(1), .admin-table td:nth-child(1) { width: 15%; min-width: 120px; } /* 用户名 */
.admin-table th:nth-child(2), .admin-table td:nth-child(2) { width: 15%; min-width: 120px; } /* 密码 */
.admin-table th:nth-child(3), .admin-table td:nth-child(3) { width: 20%; min-width: 150px; } /* 归属单位 */
.admin-table th:nth-child(4), .admin-table td:nth-child(4) { width: 30%; min-width: 180px; } /* 系统角色组 */
.admin-table th:nth-child(5), .admin-table td:nth-child(5) { width: 20%; min-width: 150px; } /* 操作 */

.role-text-pure {
  color: #4b5563;
  font-weight: 600;
}

/* 精美颜色 Badge 样式 */
.role-badge {
  display: inline-flex;
  font-size: 0.8rem;
  font-weight: 600;
  padding: 2px 8px;
  border-radius: 4px;
}

.role-badge.global {
  background: rgba(59, 130, 246, 0.08);
  color: #2563eb;
  border: 1px solid rgba(59, 130, 246, 0.15);
}

.unit-badge {
  display: inline-flex;
  font-size: 0.8rem;
  font-weight: 600;
  padding: 2px 8px;
  border-radius: 4px;
  background: rgba(14, 116, 144, 0.08);
  color: #0e7490;
  border: 1px solid rgba(14, 116, 144, 0.15);
}

.unit-badge.empty {
  background: #f3f4f6;
  color: #9ca3af;
  border: 1px dashed #d1d5db;
}

.project-roles-wrap {
  display: flex;
  flex-wrap: wrap;
  gap: 0.4rem;
}

.empty-text {
  color: #9ca3af;
  font-size: 0.8rem;
  font-style: italic;
}

/* ================= 三栏式控制台大布局 (浅色统一版) ================= */
.matrix-card-reborn {
  background: #ffffff !important; 
  border: 1px solid #e5e7eb !important;
  border-radius: 12px;
  overflow: hidden;
  padding: 0 !important; 
  box-shadow: 0 1px 3px rgba(0, 0, 0, 0.05);
}

.matrix-three-columns-layout {
  display: grid;
  grid-template-columns: 240px 240px 1fr;
  min-height: 600px;
  max-height: 750px;
}

.matrix-column {
  display: flex;
  flex-direction: column;
  border-right: 1px solid #e5e7eb;
  background: #f8fafc; 
}

.matrix-column:last-child {
  border-right: none;
  background: transparent;
}

.matrix-column .column-header {
  padding: 1rem 1.2rem;
  border-bottom: 1px solid #e5e7eb;
  background: #f1f5f9; 
}

.matrix-column .column-header h4 {
  font-size: 0.9rem;
  font-weight: 700;
  color: #475569; 
  margin: 0;
  letter-spacing: 0.5px;
}

.matrix-column .column-list {
  padding: 0.8rem;
  display: flex;
  flex-direction: column;
  gap: 0.4rem;
  overflow-y: auto;
  flex: 1;
}

.nav-list-btn {
  display: flex;
  align-items: center;
  width: 100%;
  background: transparent;
  border: none;
  padding: 0.75rem 1rem;
  border-radius: 6px;
  cursor: pointer;
  text-align: left;
  transition: all 0.2s ease;
  font-size: 0.85rem;
  border-left: 3px solid transparent;
}

/* 第一栏：项目选择 */
.project-btn {
  color: #64748b;
}

.project-btn:hover {
  background: rgba(0, 0, 0, 0.02);
  color: #0f172a;
}

.project-btn.active {
  background: rgba(16, 185, 129, 0.08);
  border-left-color: #10b981;
  color: #059669;
  font-weight: 700;
}

.project-btn .btn-icon {
  margin-right: 0.6rem;
  font-size: 1rem;
}

/* 第二栏：角色选择 */
.role-btn {
  color: #475569;
  justify-content: space-between;
}

.role-btn:hover {
  background: rgba(0, 0, 0, 0.02);
  color: #0f172a;
}

.role-btn.active {
  background: rgba(59, 130, 246, 0.08);
  border-left-color: #3b82f6;
  color: #2563eb;
  font-weight: 700;
}

.role-btn .btn-badge {
  font-size: 0.7rem;
  padding: 0.05rem 0.35rem;
  border-radius: 3px;
  background: #e2e8f0;
  color: #64748b;
}

.role-btn.active .btn-badge {
  background: #3b82f6;
  color: #ffffff;
  font-weight: 700;
}

/* 第三栏：权限配置面板 */
.settings-panel-column {
  overflow: hidden;
}

.settings-panel-column .sticky-header {
  background: #f1f5f9;
  border-bottom: 1px solid #e5e7eb;
}

.panel-title-info h4 {
  font-size: 0.95rem;
  font-weight: 700;
  color: #0f172a;
}

.highlight-role {
  color: #7c3aed; 
  font-weight: 700;
}

.highlight-proj {
  color: #059669; 
  font-weight: 700;
}

.permission-scroll-container {
  padding: 1.2rem;
  overflow-y: auto;
  flex: 1;
  display: flex;
  flex-direction: column;
  gap: 1.5rem;
  background: #ffffff;
}

.permission-section-tile-group {
  display: flex;
  flex-direction: column;
  gap: 0.8rem;
}

.permission-section-tile-group .sec-title {
  font-size: 0.9rem;
  font-weight: 700;
  color: #1e293b;
  margin: 0;
  border-left: 3px solid #3b82f6;
  padding-left: 0.5rem;
}

.empty-section-tip {
  text-align: center;
  padding: 2rem;
  color: #94a3b8;
  font-size: 0.85rem;
  background: #f8fafc;
  border-radius: 8px;
  border: 1px dashed #e2e8f0;
}

/* 浅色网格卡片 */
.switches-grid-reborn {
  display: grid;
  grid-template-columns: repeat(auto-fill, minmax(280px, 1fr));
  gap: 0.8rem;
}

.switch-tile-reborn {
  display: flex;
  align-items: center;
  justify-content: space-between;
  background: #ffffff; 
  border: 1px solid #e2e8f0; 
  border-radius: 8px;
  padding: 0.75rem 1rem;
  transition: all 0.2s ease;
  gap: 1rem;
  min-width: 0;
  box-shadow: 0 1px 2px rgba(0, 0, 0, 0.02);
}

.switch-tile-reborn:hover {
  background: #f8fafc;
  border-color: #cbd5e1;
}

.switch-tile-reborn .tile-info {
  display: flex;
  flex-direction: column;
  gap: 0.15rem;
  flex: 1;
  min-width: 0;
}

.switch-tile-reborn .tile-name {
  font-size: 0.85rem;
  font-weight: 700;
  color: #1e3a8a; 
  word-break: break-all;
  white-space: normal;
}

.switch-tile-reborn .tile-name.action-name {
  color: #6b21a8; 
}

.switch-tile-reborn .tile-desc {
  font-size: 0.75rem;
  color: #475569; 
  font-weight: 500;
  word-break: break-word;
  white-space: normal;
}

/* Switch 浅色开关样式 */
.switch-container {
  position: relative;
  display: inline-block;
  width: 38px;
  height: 20px;
  flex-shrink: 0;
}

.switch-container input {
  opacity: 0;
  width: 0;
  height: 0;
}

.switch-slider {
  position: absolute;
  cursor: pointer;
  top: 0;
  left: 0;
  right: 0;
  bottom: 0;
  background-color: #cbd5e1; 
  transition: .3s;
  border-radius: 20px;
  border: 1px solid #cbd5e1;
}

.switch-slider:before {
  position: absolute;
  content: "";
  height: 14px;
  width: 14px;
  left: 2px;
  bottom: 2px;
  background-color: #ffffff;
  transition: .3s;
  border-radius: 50%;
  box-shadow: 0 1px 3px rgba(0, 0, 0, 0.15);
}

input:checked + .switch-slider {
  background-color: #10b981;
  border-color: #10b981;
}

input:checked + .switch-slider.slider-action {
  background-color: #8b5cf6;
  border-color: #8b5cf6;
}

input:checked + .switch-slider:before {
  transform: translateX(18px);
  background-color: #ffffff;
}

/* 遮罩层与模态对话框定位 */
.block-modal-overlay {
  position: fixed !important;
  top: 0 !important;
  left: 0 !important;
  width: 100vw !important;
  height: 100vh !important;
  background: rgba(15, 23, 42, 0.45) !important; 
  backdrop-filter: blur(4px) !important; 
  display: flex !important;
  align-items: center !important;
  justify-content: center !important;
  z-index: 9999 !important; 
}

.dialog {
  background: #ffffff !important;
  border-radius: 12px !important;
  box-shadow: 0 20px 25px -5px rgba(0, 0, 0, 0.1), 0 10px 10px -5px rgba(0, 0, 0, 0.04) !important;
  width: 90% !important;
  max-width: 580px !important; 
  overflow: hidden !important;
  border: 1px solid #cbd5e1 !important;
  animation: modal-slide-up 0.25s cubic-bezier(0.16, 1, 0.3, 1) !important;
}

.dialog-header {
  padding: 1.25rem 1.5rem !important;
  background: #f8fafc !important;
  border-bottom: 1px solid #e2e8f0 !important;
  display: flex !important;
  align-items: center !important;
  justify-content: space-between !important;
}

.dialog-header h3 {
  font-size: 1.1rem !important;
  font-weight: 700 !important;
  color: #0f172a !important;
  margin: 0 !important;
}

.close-btn {
  background: transparent !important;
  border: none !important;
  font-size: 1.5rem !important;
  color: #94a3b8 !important;
  cursor: pointer !important;
  width: 32px !important;
  height: 32px !important;
  border-radius: 50% !important;
  display: flex !important;
  align-items: center !important;
  justify-content: center !important;
  transition: all 0.2s ease !important;
}

.close-btn:hover {
  background: #f1f5f9 !important;
  color: #0f172a !important;
}

.dialog-body {
  padding: 1.5rem !important;
  display: flex !important;
  flex-direction: column !important;
  gap: 1.5rem !important;
  background: #ffffff !important;
}

/* 基本表单网格 */
.form-grid {
  display: grid !important;
  grid-template-columns: repeat(2, 1fr) !important;
  gap: 1rem !important;
}

.form-grid .field {
  display: flex !important;
  flex-direction: column !important;
  gap: 0.4rem !important;
}

.form-grid .field span {
  font-size: 0.8rem !important;
  font-weight: 700 !important;
  color: #475569 !important;
  letter-spacing: 0.5px !important;
}

/* 输入框与下拉选择框 */
.dialog-body input[type="text"],
.dialog-body select {
  width: 100% !important;
  padding: 0.6rem 0.8rem !important;
  font-size: 0.85rem !important;
  color: #1e293b !important;
  background: #ffffff !important;
  border: 1px solid #cbd5e1 !important;
  border-radius: 6px !important;
  outline: none !important;
  transition: all 0.2s ease !important;
  box-sizing: border-box !important;
}

.dialog-body input[type="text"]:focus,
.dialog-body select:focus {
  border-color: #3b82f6 !important;
  box-shadow: 0 0 0 3px rgba(59, 130, 246, 0.12) !important;
  background: #ffffff !important;
}

.dialog-body input[type="text"]:disabled {
  background: #f1f5f9 !important;
  color: #94a3b8 !important;
  cursor: not-allowed !important;
}

/* 提示卡片 */
.project-roles-editor {
  border: 1px solid #e2e8f0 !important;
  background: #f8fafc !important;
  border-radius: 8px !important;
  padding: 1.2rem !important;
  display: flex !important;
  flex-direction: column !important;
  gap: 0.8rem !important;
}

.editor-title {
  display: flex !important;
  flex-direction: column !important;
  gap: 0.25rem !important;
  border-bottom: 1px dashed #e2e8f0 !important;
  padding-bottom: 0.6rem !important;
}

.editor-title span {
  font-size: 0.85rem !important;
  font-weight: 700 !important;
  color: #334155 !important;
}

.subtext-pure {
  font-size: 0.75rem !important;
  color: #64748b !important;
  font-weight: 500 !important;
}

/* 弹窗底部操作区 */
.dialog-footer {
  padding: 1rem 1.5rem !important;
  background: #f8fafc !important;
  border-top: 1px solid #e2e8f0 !important;
  display: flex !important;
  justify-content: flex-end !important;
  gap: 0.8rem !important;
}

@keyframes modal-slide-up {
  from {
    opacity: 0;
    transform: translateY(24px) scale(0.97);
  }
  to {
    opacity: 1;
    transform: translateY(0) scale(1);
  }
}

/* 账户管理表格适配 (内容及操作强制在各列中正中央对齐) */
.admin-table th,
.admin-table td {
  text-align: center !important;
  vertical-align: middle !important;
  border-bottom: 1px solid #e5e7eb;
}

.admin-table th {
  background: #f1f5f9;
  color: #475569;
}

.admin-table tr:hover {
  background: #f8fafc;
}

.admin-table .action-buttons {
  display: flex !important;
  gap: 0.5rem !important;
  justify-content: center !important; /* 强制按钮居中对齐 */
}

/* 全局置顶磨砂玻璃 Modal 遮罩层 */
.dialog-mask {
  position: fixed !important;
  top: 0 !important;
  left: 0 !important;
  right: 0 !important;
  bottom: 0 !important;
  width: 100vw !important;
  height: 100vh !important;
  background: rgba(15, 23, 42, 0.65) !important;
  backdrop-filter: blur(4px) !important;
  -webkit-backdrop-filter: blur(4px) !important;
  z-index: 99999 !important;
  display: flex !important;
  align-items: center !important;
  justify-content: center !important;
  padding: 20px !important;
}

.dialog-card {
  position: relative !important;
  z-index: 100000 !important;
  width: 100% !important;
  background: #ffffff !important;
  border-radius: 12px !important;
  box-shadow: 0 25px 50px -12px rgba(0, 0, 0, 0.35) !important;
  overflow: hidden !important;
  display: flex !important;
  flex-direction: column !important;
  max-height: 90vh !important;
  animation: modalPopIn 0.25s cubic-bezier(0.16, 1, 0.3, 1) !important;
}

@keyframes modalPopIn {
  from {
    opacity: 0;
    transform: scale(0.93) translateY(14px);
  }
  to {
    opacity: 1;
    transform: scale(1) translateY(0);
  }
}

.admin-top-nav-row {
  display: flex !important;
  justify-content: space-between !important;
  align-items: center !important;
  margin-bottom: 6px !important;
  flex-wrap: wrap !important;
  gap: 10px !important;
}

.return-work-btn {
  font-size: 13px !important;
  font-weight: 500 !important;
  display: inline-flex !important;
  align-items: center !important;
  gap: 6px !important;
  background: #f8fafc !important;
  border: 1px solid #cbd5e1 !important;
  color: #0369a1 !important;
  padding: 4px 12px !important;
  border-radius: 6px !important;
  cursor: pointer !important;
  transition: all 0.2s ease !important;
}

.return-work-btn:hover {
  background: #e0f2fe !important;
  border-color: #7dd3fc !important;
  color: #0284c7 !important;
  box-shadow: 0 2px 4px rgba(2, 132, 199, 0.12) !important;
}

/* 权限统一收敛引导卡片 */
.permission-central-card {
  border-left: 4px solid #0284c7 !important;
  background: linear-gradient(180deg, #f0f9ff 0%, #ffffff 100%) !important;
  margin-bottom: 16px !important;
}

.permission-central-tip-box {
  display: flex !important;
  gap: 10px !important;
  align-items: flex-start !important;
  background: rgba(2, 132, 199, 0.06) !important;
  border: 1px dashed #bae6fd !important;
  border-radius: 6px !important;
  padding: 10px 14px !important;
  margin-top: 10px !important;
  font-size: 13px !important;
  color: #0369a1 !important;
}

.permission-central-tip-box .tip-icon {
  font-size: 16px !important;
}

.permission-central-tip-box .tip-content {
  line-height: 1.5 !important;
}

/* ================================================================== */
/* 手机窄屏模式全面深度适配（置于样式表末尾，确保完整覆盖层级）       */
/* ================================================================== */
@media (max-width: 768px) {
  /* 0. 全局容器与表单防溢出基线（覆盖 theme.css 的 min-width: 180px） */
  .admin-console-view {
    overflow-x: hidden;
  }

  .admin-console-main {
    padding: 10px !important;
    gap: 10px !important;
  }

  .admin-top-nav-row {
    flex-direction: column !important;
    align-items: stretch !important;
    gap: 6px !important;
    margin-bottom: 2px !important;
  }

  .return-work-btn {
    width: 100% !important;
    justify-content: center !important;
    padding: 7px 12px !important;
    font-size: 12.5px !important;
    box-sizing: border-box !important;
  }

  .top-shell {
    padding: 12px 10px !important;
    border-radius: 10px !important;
  }

  .top-header {
    flex-direction: column !important;
    align-items: stretch !important;
    gap: 10px !important;
  }

  .top-header h2 {
    margin: 0 !important;
    font-size: 18px !important;
  }

  .top-header .subtext {
    margin-top: 3px !important;
    font-size: 12px !important;
  }

  .content-block {
    padding: 10px 0 2px !important;
  }

  .field {
    min-width: 0 !important;
    width: 100% !important;
    box-sizing: border-box !important;
  }

  .admin-console-main input[type="text"],
  .admin-console-main input[type="password"],
  .admin-console-main input[type="date"],
  .admin-console-main input[type="number"],
  .admin-console-main select,
  .admin-console-main textarea {
    min-width: 0 !important;
    max-width: 100% !important;
    box-sizing: border-box !important;
  }

  .admin-console-main .field input,
  .admin-console-main .field select,
  .admin-console-main .field textarea {
    width: 100% !important;
  }

  .admin-console-main select {
    height: 36px;
    border: 1px solid #cbd5e1;
    border-radius: 8px;
    padding: 0 10px;
    background: #ffffff;
    font-size: 13px;
  }

  .section-header {
    flex-direction: column !important;
    align-items: stretch !important;
    gap: 8px !important;
  }

  .section-header h3 {
    margin: 0;
    font-size: 15px;
  }

  /* 1. 顶层 Tab 横向滑轨 */
  .tab-group {
    display: flex !important;
    width: 100% !important;
    max-width: 100% !important;
    overflow-x: auto !important;
    -webkit-overflow-scrolling: touch !important;
    scroll-snap-type: x proximity;
    flex-wrap: nowrap !important;
    padding: 4px !important;
    gap: 4px !important;
    scrollbar-width: none !important;
    box-sizing: border-box !important;
    border-radius: 8px !important;
  }

  .tab-group::-webkit-scrollbar {
    display: none !important;
  }

  .tab-btn {
    flex-shrink: 0 !important;
    white-space: nowrap !important;
    scroll-snap-align: start;
    padding: 7px 12px !important;
    font-size: 12.5px !important;
    border-radius: 6px !important;
  }

  /* 2. Tab 1：后台文件编辑 */
  .files-toolbar-actions {
    display: grid !important;
    grid-template-columns: 1fr 1fr !important;
    gap: 8px !important;
    width: 100% !important;
  }

  .files-toolbar-actions .btn {
    width: 100% !important;
    height: 36px !important;
    padding: 0 8px !important;
    font-size: 12.5px !important;
    justify-content: center !important;
    white-space: nowrap;
  }

  .tree-wrap {
    padding: 10px !important;
  }

  .tree-wrap .subtext {
    word-break: break-all;
    font-size: 12px;
  }

  .tree-list {
    max-height: 360px !important;
  }

  .tree-row {
    min-width: 0;
  }

  .tree-label {
    word-break: break-all;
    overflow-wrap: anywhere;
    line-height: 1.35;
  }

  /* 3. Tab 2：数据库表编辑 */
  .db-editor-card {
    padding: 10px !important;
  }

  .db-header-row {
    flex-direction: column !important;
    align-items: stretch !important;
    gap: 8px !important;
  }

  .db-header-actions {
    display: grid !important;
    grid-template-columns: 1fr 1fr !important;
    gap: 8px !important;
    width: 100% !important;
  }

  .db-header-actions .btn {
    width: 100% !important;
    height: 36px !important;
    padding: 0 8px !important;
    font-size: 12.5px !important;
  }

  .db-header-actions .btn.primary {
    grid-column: 1 / -1 !important;
  }

  .db-status-bar {
    flex-direction: row !important;
    flex-wrap: wrap !important;
    align-items: center !important;
    gap: 6px !important;
    padding: 8px !important;
    margin: 10px 0 !important;
  }

  .db-chip {
    font-size: 11.5px !important;
    max-width: 100% !important;
    word-break: break-all !important;
  }

  .db-control-panel {
    padding: 10px !important;
    gap: 8px !important;
  }

  .db-selector-group {
    flex-direction: column !important;
    align-items: stretch !important;
    gap: 8px !important;
  }

  .db-selector-group .db-field {
    width: 100% !important;
  }

  .db-filter-row {
    flex-direction: column !important;
    align-items: stretch !important;
    gap: 8px !important;
  }

  .search-grow {
    min-width: 0 !important;
    width: 100% !important;
  }

  .db-sub-controls {
    display: grid !important;
    grid-template-columns: 1fr 1fr !important;
    gap: 8px !important;
    width: 100% !important;
  }

  .db-field-compact {
    flex-direction: column !important;
    align-items: stretch !important;
    gap: 4px !important;
    min-width: 0 !important;
  }

  .db-select-sm,
  .db-input-sm {
    width: 100% !important;
    height: 34px !important;
    text-align: left !important;
  }

  .db-filter-wrap {
    padding: 10px !important;
  }

  .db-filter-head {
    flex-wrap: wrap !important;
    gap: 8px !important;
  }

  .db-filter-item {
    grid-template-columns: 1fr 1fr !important;
    gap: 6px !important;
    padding: 8px !important;
    background: #ffffff;
    border: 1px solid #e2e8f0;
    border-radius: 8px;
  }

  .db-filter-item select,
  .db-filter-item input {
    height: 34px !important;
    padding: 0 8px !important;
    border: 1px solid #cbd5e1 !important;
    border-radius: 6px !important;
    background: #ffffff !important;
    font-size: 12.5px !important;
  }

  .db-filter-item .btn {
    height: 34px !important;
    width: 100% !important;
  }

  .db-grid-status {
    width: 100% !important;
    display: grid !important;
    grid-template-columns: 1fr 1fr !important;
    gap: 6px !important;
  }

  .db-grid-status > span {
    grid-column: 1 / -1;
  }

  .db-compact-btn {
    width: 100% !important;
    justify-content: center !important;
    min-height: 34px !important;
  }

  .db-grid-wrap,
  .db-data-grid,
  .db-grid-wrap :deep(revo-grid),
  .db-grid-wrap :deep(.revo-viewport),
  .db-grid-wrap :deep(.main-viewport),
  .db-grid-wrap :deep(.rg-view-wrap),
  .db-grid-wrap :deep(revogr-viewport-template) {
    height: 440px !important;
    min-height: 320px !important;
  }

  .db-cell-editor-drawer {
    width: 100vw !important;
    max-width: 100vw !important;
    box-sizing: border-box !important;
  }

  .db-cell-editor-header,
  .db-cell-editor-body,
  .db-cell-editor-footer {
    padding: 12px 14px !important;
  }

  .db-full-editor-field textarea {
    min-height: 160px !important;
  }

  .db-cell-editor-footer {
    align-items: stretch !important;
    flex-direction: column !important;
    gap: 8px !important;
  }

  .db-cell-editor-footer > .btn {
    width: 100% !important;
    height: 36px !important;
  }

  .db-cell-editor-footer .inline-actions {
    display: grid !important;
    grid-template-columns: 1fr 1fr !important;
    gap: 8px !important;
  }

  .db-cell-editor-footer .inline-actions .btn {
    width: 100% !important;
    height: 36px !important;
  }

  /* 4. Tab 3：项目后台设定 */
  .project-switch {
    display: flex !important;
    overflow-x: auto !important;
    -webkit-overflow-scrolling: touch !important;
    scroll-snap-type: x proximity;
    flex-wrap: nowrap !important;
    gap: 6px !important;
    padding-bottom: 4px !important;
    scrollbar-width: none !important;
  }

  .project-switch::-webkit-scrollbar {
    display: none !important;
  }

  .project-switch .list-btn {
    flex-shrink: 0 !important;
    white-space: nowrap !important;
    scroll-snap-align: start;
    font-size: 12.5px !important;
    padding: 7px 12px !important;
  }

  .permission-central-btn {
    width: 100% !important;
    height: auto !important;
    min-height: 36px !important;
    padding: 7px 12px !important;
    white-space: normal !important;
    justify-content: center !important;
    text-align: center;
  }

  .overview-grid {
    grid-template-columns: repeat(2, minmax(0, 1fr)) !important;
    gap: 8px !important;
  }

  .overview-item {
    min-width: 0;
    padding: 10px !important;
    overflow-wrap: anywhere;
  }

  .cache-actions {
    display: grid !important;
    grid-template-columns: 1fr 1fr !important;
    align-items: stretch !important;
    gap: 8px !important;
  }

  .cache-actions label {
    grid-column: 1 / -1 !important;
    width: 100% !important;
  }

  .cache-actions button,
  .cache-actions :deep(.cache-manager-button) {
    width: 100% !important;
    min-height: 36px !important;
    padding: 0 8px !important;
    font-size: 12.5px !important;
    box-sizing: border-box !important;
  }

  .cache-job-log-panel {
    word-break: break-all;
    max-height: 220px;
    overflow-y: auto;
    font-size: 12px;
  }

  /* 5. Tab 4：服务器管理 */
  .system-grid {
    grid-template-columns: repeat(2, minmax(0, 1fr)) !important;
    gap: 8px !important;
  }

  .system-actions {
    width: 100%;
    justify-content: space-between;
    flex-wrap: wrap;
    gap: 8px;
  }

  .super-card {
    padding: 10px !important;
  }

  .super-pane {
    padding: 10px !important;
    gap: 8px !important;
  }

  .super-preset-row {
    display: grid !important;
    grid-template-columns: 1fr auto !important;
    align-items: end !important;
    gap: 8px !important;
  }

  .super-preset-row .btn {
    height: 36px !important;
    padding: 0 14px !important;
  }

  .super-terminal-actions {
    display: grid !important;
    grid-template-columns: 1fr 1fr !important;
    gap: 8px !important;
  }

  .super-terminal-actions .subtext {
    grid-column: 1 / -1;
    margin-top: 0;
  }

  .terminal-output {
    min-height: 160px !important;
    max-height: 260px !important;
    max-width: 100% !important;
    white-space: pre-wrap !important;
    word-break: break-all !important;
    box-sizing: border-box !important;
  }

  .super-pane .toolbar {
    gap: 8px !important;
    margin-bottom: 6px !important;
  }

  .super-pane .toolbar .btn {
    width: 100% !important;
    height: 36px !important;
  }

  .super-batch-toolbar {
    display: grid !important;
    grid-template-columns: 1fr 1fr !important;
    align-items: center !important;
    gap: 8px !important;
    padding: 8px;
    background: #f8fafc;
    border: 1px solid #e2e8f0;
    border-radius: 8px;
  }

  .super-batch-toolbar .field {
    grid-column: 1 / -1 !important;
  }

  .super-batch-toolbar .btn:last-child {
    grid-column: 1 / -1 !important;
    height: 36px !important;
  }

  .super-upload-actions {
    flex-direction: column !important;
    align-items: stretch !important;
    gap: 6px !important;
  }

  .super-upload-actions .subtext {
    word-break: break-all;
    margin-top: 0;
  }

  .super-dir-tree {
    max-height: 200px !important;
  }

  .super-files-wrap {
    max-height: 380px !important;
    padding: 8px;
    background: #f8fafc;
  }

  .super-editor {
    min-height: 180px !important;
    box-sizing: border-box !important;
  }

  .super-editor-actions {
    justify-content: space-between;
  }

  /* 6. Tab 5：操作日志 & 迁移弹窗 */
  .desktop-only-table {
    display: none !important;
  }

  .mobile-only-cards {
    display: flex !important;
    flex-direction: column !important;
    gap: 10px !important;
  }

  .audit-main-card {
    padding: 12px 10px !important;
    max-width: 100% !important;
    box-sizing: border-box !important;
    overflow-x: hidden !important;
  }

  .header-actions-group {
    display: grid !important;
    grid-template-columns: 1fr 1fr !important;
    gap: 8px !important;
    width: 100% !important;
  }

  .header-action-btn {
    width: 100% !important;
    height: auto !important;
    min-height: 38px !important;
    font-size: 12px !important;
    padding: 6px 8px !important;
    white-space: normal !important;
    line-height: 1.25 !important;
    text-align: center !important;
    box-sizing: border-box !important;
    min-width: 0 !important;
  }

  .audit-search-filter-card {
    padding: 10px !important;
    margin-top: 10px !important;
    max-width: 100% !important;
    box-sizing: border-box !important;
    overflow-x: hidden !important;
  }

  .filter-inputs-grid {
    display: grid !important;
    grid-template-columns: repeat(2, minmax(0, 1fr)) !important;
    gap: 8px !important;
    width: 100% !important;
    max-width: 100% !important;
    box-sizing: border-box !important;
  }

  .filter-inputs-grid .field,
  .filter-field-time,
  .filter-field-project,
  .filter-field-category,
  .filter-field-user {
    width: 100% !important;
    min-width: 0 !important;
    max-width: 100% !important;
  }

  .filter-field-keyword {
    grid-column: 1 / -1 !important;
    width: 100% !important;
    min-width: 0 !important;
    max-width: 100% !important;
    flex: none !important;
  }

  .filter-inputs-grid select,
  .filter-inputs-grid input {
    width: 100% !important;
    min-width: 0 !important;
    max-width: 100% !important;
    box-sizing: border-box !important;
    text-overflow: ellipsis !important;
  }

  .filter-actions-inline {
    grid-column: 1 / -1 !important;
    display: grid !important;
    grid-template-columns: 1fr 1fr !important;
    gap: 8px !important;
    width: 100% !important;
    height: auto !important;
  }

  .filter-actions-inline .btn {
    height: 36px !important;
    justify-content: center !important;
    font-size: 13px !important;
    width: 100% !important;
    min-width: 0 !important;
  }

  .audit-grid {
    grid-template-columns: repeat(2, minmax(0, 1fr)) !important;
    gap: 8px !important;
  }

  .audit-list li {
    word-break: break-all;
  }

  .card-top-row {
    flex-wrap: wrap;
  }

  .detail-code-box {
    overflow-x: auto;
  }

  .audit-migration-modal {
    padding: 8px !important;
  }

  .audit-migration-modal__card {
    width: 100% !important;
    max-height: 92vh !important;
    padding: 14px 12px !important;
    gap: 12px !important;
  }

  .migration-overview-grid {
    grid-template-columns: repeat(2, minmax(0, 1fr)) !important;
    gap: 8px !important;
  }

  .section-title-row {
    flex-wrap: wrap;
    gap: 8px;
  }

  .migration-table-wrap {
    overflow-x: auto;
    -webkit-overflow-scrolling: touch;
  }

  .migration-table {
    min-width: 580px;
  }

  .audit-migration-modal__footer {
    flex-direction: column;
    align-items: stretch;
  }

  .footer-actions {
    display: grid;
    grid-template-columns: 1fr 1fr;
    width: 100%;
  }

  .footer-actions .btn {
    width: 100%;
    justify-content: center;
    padding: 0 8px !important;
    font-size: 12.5px;
  }

  /* 7. Tab 6：账户与权限管理 */
  .accounts-management-block {
    padding: 0 !important;
    gap: 10px !important;
  }

  .sub-tab-segmented-container {
    margin-bottom: 4px !important;
  }

  .segmented-control {
    width: 100% !important;
    display: grid !important;
    grid-template-columns: 1fr 1fr !important;
    box-sizing: border-box !important;
  }

  .segmented-btn {
    padding: 8px 6px !important;
    font-size: 12.5px !important;
    justify-content: center !important;
    white-space: nowrap !important;
    overflow: hidden !important;
    text-overflow: ellipsis !important;
  }

  .account-card {
    padding: 12px 10px !important;
    margin-top: 0 !important;
  }

  .account-card .section-header .btn.primary {
    width: 100%;
    height: 38px;
    justify-content: center;
  }

  .settings-panel-column .column-header {
    padding: 10px 12px !important;
  }

  .panel-title-info h4 {
    font-size: 13.5px !important;
    line-height: 1.45 !important;
    word-break: break-word !important;
  }

  .switch-tile-reborn {
    padding: 10px 12px !important;
    gap: 10px !important;
  }

  /* 8. Tab 7：数据库备份与恢复 */
  .db-backup-hero-card,
  .remote-sync-card {
    padding: 12px 10px !important;
    margin-bottom: 12px !important;
  }

  .db-backup-hero-title,
  .remote-sync-title {
    font-size: 14.5px !important;
  }

  .db-backup-hero-actions {
    display: grid !important;
    grid-template-columns: 1fr 1fr !important;
    gap: 8px !important;
    width: 100% !important;
  }

  .db-backup-create-btn {
    grid-column: 1 / -1 !important;
    width: 100% !important;
  }

  .db-backup-upload-btn,
  .db-backup-refresh-btn {
    width: 100% !important;
    padding: 0 8px !important;
    font-size: 12.5px !important;
  }

  .db-backup-stats-bar {
    padding: 8px 10px !important;
    gap: 6px 14px !important;
  }

  .remote-sync-actions {
    display: grid !important;
    grid-template-columns: 1fr 1fr !important;
    gap: 8px !important;
    width: 100% !important;
  }

  .remote-sync-hero-btn {
    grid-column: 1 / -1 !important;
    width: 100% !important;
    height: 42px !important;
    font-size: 14px !important;
  }

  .remote-sync-latest-btn {
    grid-column: 1 / -1 !important;
    width: 100% !important;
    padding: 0 10px !important;
    font-size: 12.5px !important;
  }

  .remote-sync-secondary-btn,
  .remote-sync-config-btn {
    width: 100% !important;
    padding: 0 8px !important;
    font-size: 12.5px !important;
  }

  .remote-sync-drawer {
    padding: 10px !important;
  }

  .remote-sync-form-grid {
    grid-template-columns: 1fr !important;
    gap: 8px !important;
  }

  .remote-sync-drawer-btns {
    display: grid !important;
    grid-template-columns: 1fr 1fr !important;
    width: 100% !important;
  }

  .remote-sync-drawer-btns .btn {
    width: 100% !important;
    height: 36px !important;
  }

  .db-backup-list-card {
    padding: 12px 10px !important;
    margin-top: 0 !important;
  }

  /* 9. 全局所有弹窗 / Modal / 遮罩层移动端精细保护 */
  .block-modal-overlay,
  .dialog-mask {
    padding: 10px !important;
    box-sizing: border-box !important;
  }

  .dialog,
  .account-form-dialog,
  .dialog-card,
  .editor-modal,
  .super-modal-content,
  .restore-modal-card {
    width: 100% !important;
    max-width: calc(100vw - 20px) !important;
    max-height: 90vh !important;
    padding: 0 !important;
    margin: 0 auto !important;
    box-sizing: border-box !important;
    display: flex !important;
    flex-direction: column !important;
    border-radius: 12px !important;
  }

  .dialog-header,
  .remote-backups-header,
  .dark-modal-header {
    padding: 12px 14px !important;
    flex-shrink: 0 !important;
  }

  .dialog-body,
  .restore-config-body,
  .remote-backups-body,
  .dark-modal-body {
    padding: 14px !important;
    overflow-y: auto !important;
    flex: 1 !important;
    min-height: 0 !important;
  }

  .form-grid {
    grid-template-columns: 1fr !important;
    gap: 10px !important;
  }

  .dialog-footer,
  .restore-modal-footer,
  .remote-backups-footer,
  .dark-modal-footer {
    padding: 12px 14px !important;
    flex-shrink: 0 !important;
  }

  .dialog-footer,
  .restore-modal-footer {
    display: grid !important;
    grid-template-columns: 1fr 1fr !important;
    gap: 8px !important;
  }

  .dialog-footer .btn,
  .restore-modal-footer .btn {
    width: 100% !important;
    height: 38px !important;
    justify-content: center !important;
  }

  .restore-mode-group {
    flex-direction: column !important;
    gap: 8px !important;
  }

  .restore-tables-grid {
    grid-template-columns: 1fr !important;
  }

  .dark-terminal-log-box {
    height: 240px !important;
  }

  .dark-terminal-log-box.is-pull-log {
    height: 190px !important;
  }

  .dark-modal-footer-btns {
    width: 100%;
    display: grid !important;
    grid-template-columns: 1fr !important;
  }

  .dark-modal-footer-btns .btn,
  .remote-backups-footer .btn {
    width: 100% !important;
    height: 36px !important;
  }

  .temp-import-modal__card {
    width: calc(100vw - 16px) !important;
    padding: 14px !important;
  }
}

@media (max-width: 360px) {
  .files-toolbar-actions,
  .filter-inputs-grid,
  .audit-grid,
  .overview-grid,
  .system-grid,
  .account-mobile-meta {
    grid-template-columns: 1fr !important;
  }

  .header-actions-group {
    grid-template-columns: 1fr !important;
  }
}

/* Cloudflare R2 云端备份面板样式 */
.r2-hero-card {
  background: linear-gradient(135deg, #fff7ed 0%, #ffedd5 100%);
  border: 1px solid #fdba74;
  border-radius: 10px;
  padding: 18px 20px;
  margin-bottom: 16px;
}

.r2-hero-head {
  display: flex;
  justify-content: space-between;
  align-items: center;
  flex-wrap: wrap;
  gap: 12px;
}

.r2-hero-info {
  min-width: 0;
  flex: 1 1 300px;
}

.r2-hero-title {
  margin: 0;
  font-size: 16px;
  color: #9a3412;
  display: flex;
  align-items: center;
  flex-wrap: wrap;
  gap: 8px;
}

.r2-hero-desc {
  margin: 6px 0 0;
  font-size: 13px;
  color: #7c2d12;
}

.r2-hero-actions {
  display: flex;
  align-items: center;
  flex-wrap: wrap;
  gap: 8px;
}

.r2-upload-hero-btn {
  background: linear-gradient(135deg, #ea580c 0%, #d97706 100%);
  border-color: #c2410c;
  color: #fff;
  font-weight: 700;
}

.r2-upload-hero-btn:hover:not(:disabled) {
  background: linear-gradient(135deg, #c2410c 0%, #b45309 100%);
}

.r2-stats-bar {
  margin-top: 12px;
  padding-top: 10px;
  border-top: 1px dashed #fdba74;
  display: flex;
  flex-wrap: wrap;
  gap: 16px;
  font-size: 12.5px;
  color: #7c2d12;
}

.r2-config-card,
.r2-upload-options-card,
.r2-progress-card,
.r2-objects-card {
  margin-bottom: 16px;
  padding: 16px 18px;
}

.r2-section-title {
  margin: 0 0 10px;
  font-size: 14.5px;
  color: #0f172a;
}

.r2-form-grid {
  display: grid;
  grid-template-columns: repeat(auto-fit, minmax(min(100%, 240px), 1fr));
  gap: 12px;
}

.r2-config-footer {
  margin-top: 14px;
  display: flex;
  justify-content: flex-end;
  gap: 10px;
  flex-wrap: wrap;
}

.r2-options-layout {
  display: grid;
  grid-template-columns: repeat(auto-fit, minmax(min(100%, 280px), 1fr));
  gap: 14px;
}

.r2-option-group {
  background: #f8fafc;
  border: 1px solid #e2e8f0;
  border-radius: 8px;
  padding: 12px 14px;
}

.r2-option-label {
  font-size: 13px;
  font-weight: 600;
  color: #1e293b;
  margin-bottom: 10px;
}

.r2-radio-list {
  display: flex;
  flex-direction: column;
  gap: 8px;
}

.r2-choice-item,
.r2-sub-check {
  display: flex;
  align-items: flex-start;
  gap: 8px;
  font-size: 13px;
  color: #334155;
  cursor: pointer;
}

.r2-sub-check {
  margin-top: 10px;
  padding-top: 8px;
  border-top: 1px dashed #cbd5e1;
  font-size: 12.5px;
  color: #475569;
}

.r2-existing-select-wrap {
  padding-left: 22px;
}

.r2-note-field {
  margin-top: 12px;
}

.r2-upload-action-row {
  margin-top: 14px;
  display: flex;
  align-items: center;
  gap: 10px;
  flex-wrap: wrap;
}

.r2-progress-head {
  display: flex;
  justify-content: space-between;
  align-items: center;
  flex-wrap: wrap;
  gap: 8px;
  margin-bottom: 6px;
}

.r2-progress-meta {
  margin-left: 10px;
  font-size: 12.5px;
  color: #64748b;
}

.r2-progress-bytes {
  font-size: 12.5px;
  font-weight: 600;
  color: #0369a1;
}

.r2-progress-msg {
  font-size: 13px;
  color: #334155;
  margin-bottom: 8px;
}

.r2-progress-bar-track {
  height: 8px;
  background: #e2e8f0;
  border-radius: 999px;
  overflow: hidden;
  margin-bottom: 10px;
}

.r2-progress-bar-fill {
  height: 100%;
  background: linear-gradient(90deg, #f97316, #ea580c);
  transition: width 0.25s ease;
}

.r2-progress-bar-fill.is-completed {
  background: linear-gradient(90deg, #10b981, #059669);
}

.r2-progress-bar-fill.is-failed,
.r2-progress-bar-fill.is-cancelled {
  background: #ef4444;
}

.r2-log-box {
  height: 180px;
  margin: 0;
}

.r2-objects-toolbar {
  display: flex;
  justify-content: space-between;
  align-items: center;
  margin-bottom: 12px;
  gap: 10px;
  flex-wrap: wrap;
}

.r2-objects-heading {
  display: flex;
  align-items: baseline;
  flex-wrap: wrap;
  gap: 8px;
}

.r2-objects-sub {
  font-size: 12px;
  color: #64748b;
}

.r2-objects-toolbar-actions {
  display: flex;
  align-items: center;
  gap: 8px;
  flex-wrap: wrap;
}

.r2-objects-btns-row {
  display: flex;
  align-items: center;
  gap: 8px;
  flex-wrap: wrap;
}

.r2-search-input {
  width: 190px;
  height: 32px;
  padding: 4px 10px;
  font-size: 12.5px;
}

.r2-view-switch {
  display: inline-flex;
  gap: 4px;
}

.r2-batch-list {
  display: flex;
  flex-direction: column;
  gap: 12px;
}

.r2-batch-card {
  border: 1px solid #cbd5e1;
  border-radius: 8px;
  background: #ffffff;
  overflow: hidden;
}

.r2-batch-header {
  display: flex;
  justify-content: space-between;
  align-items: center;
  gap: 10px;
  flex-wrap: wrap;
  padding: 10px 14px;
  background: #f8fafc;
  border-bottom: 1px solid #e2e8f0;
}

.r2-batch-title-wrap {
  display: flex;
  align-items: center;
  flex-wrap: wrap;
  gap: 8px;
}

.r2-batch-title {
  font-weight: 700;
  font-size: 13.5px;
  color: #0f172a;
}

.r2-batch-pill {
  font-size: 11.5px;
  padding: 2px 8px;
  border-radius: 999px;
  background: #e2e8f0;
  color: #334155;
}

.r2-batch-pill.is-db {
  background: #dbeafe;
  color: #1d4ed8;
}

.r2-batch-pill.is-data {
  background: #ffedd5;
  color: #c2410c;
}

.r2-batch-actions {
  display: flex;
  align-items: center;
  gap: 6px;
  flex-wrap: wrap;
}

.r2-batch-files {
  display: flex;
  flex-direction: column;
}

.r2-batch-file-row {
  display: flex;
  justify-content: space-between;
  align-items: center;
  gap: 12px;
  flex-wrap: wrap;
  padding: 9px 14px;
  border-bottom: 1px solid #f1f5f9;
}

.r2-batch-file-row:last-child {
  border-bottom: none;
}

.r2-batch-file-info {
  display: flex;
  align-items: center;
  gap: 8px;
  min-width: 0;
  flex: 1 1 240px;
}

.r2-file-kind-tag {
  flex-shrink: 0;
  font-size: 11px;
  font-weight: 600;
  padding: 2px 7px;
  border-radius: 4px;
  background: #f1f5f9;
  color: #475569;
}

.r2-file-kind-tag.is-database {
  background: #eff6ff;
  color: #1d4ed8;
}

.r2-file-kind-tag.is-backend_data {
  background: #fff7ed;
  color: #c2410c;
}

.r2-file-kind-tag.is-manifest {
  background: #f0fdf4;
  color: #15803d;
}

.r2-batch-file-name {
  font-size: 13px;
  font-weight: 500;
  color: #0f172a;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.r2-batch-file-meta {
  display: flex;
  align-items: center;
  gap: 12px;
  flex-wrap: wrap;
}

.r2-batch-file-nums {
  display: flex;
  align-items: center;
  gap: 10px;
  flex-wrap: wrap;
}

.r2-batch-file-size {
  font-size: 12.5px;
  font-weight: 600;
  color: #334155;
}

.r2-batch-file-time {
  font-size: 12px;
  color: #64748b;
}

.r2-batch-file-btns {
  display: flex;
  align-items: center;
  gap: 6px;
}

.r2-flat-mobile-cards {
  display: flex;
  flex-direction: column;
  gap: 10px;
}

.r2-flat-mobile-card {
  border: 1px solid #cbd5e1;
  border-radius: 8px;
  background: #ffffff;
  padding: 10px 12px;
  display: flex;
  flex-direction: column;
  gap: 8px;
}

.r2-flat-mobile-key {
  font-size: 13px;
  font-weight: 600;
  color: #0f172a;
  word-break: break-all;
  line-height: 1.4;
}

.r2-flat-mobile-meta {
  display: flex;
  justify-content: space-between;
  flex-wrap: wrap;
  gap: 6px;
  font-size: 12px;
  color: #64748b;
}

.r2-flat-mobile-actions {
  display: flex;
  gap: 6px;
  flex-wrap: wrap;
}

.r2-flat-mobile-actions .btn {
  flex: 1 1 auto;
  justify-content: center;
  height: 30px;
  font-size: 12px;
}

.r2-manifest-grid {
  display: grid;
  grid-template-columns: repeat(auto-fit, minmax(220px, 1fr));
  gap: 8px 14px;
  font-size: 13px;
  color: #334155;
  margin-bottom: 12px;
}

.r2-manifest-block {
  background: #f8fafc;
  border: 1px solid #e2e8f0;
  border-radius: 8px;
  padding: 10px 12px;
  font-size: 13px;
  margin-top: 10px;
  display: flex;
  flex-direction: column;
  gap: 4px;
}

.r2-manifest-block-title {
  font-weight: 700;
  color: #0f172a;
}

@media (max-width: 768px) {
  .r2-hero-card {
    padding: 14px;
  }

  .r2-hero-head {
    flex-direction: column;
    align-items: stretch;
  }

  .r2-hero-info {
    flex: none;
  }

  .r2-hero-actions {
    display: grid;
    grid-template-columns: repeat(2, minmax(0, 1fr));
    gap: 8px;
    width: 100%;
  }

  .r2-hero-actions .r2-upload-hero-btn {
    grid-column: 1 / -1;
    height: 40px;
    justify-content: center;
  }

  .r2-hero-actions .r2-action-btn {
    height: 34px;
    justify-content: center;
    padding: 0 8px;
    font-size: 12.5px;
  }

  .r2-stats-bar {
    gap: 6px 12px;
    font-size: 12px;
  }

  .r2-stats-bar code {
    word-break: break-all;
  }

  .r2-config-card,
  .r2-upload-options-card,
  .r2-progress-card,
  .r2-objects-card {
    padding: 12px;
  }

  .r2-form-grid,
  .r2-options-layout {
    grid-template-columns: 1fr;
  }

  .r2-existing-select-wrap {
    padding-left: 0;
  }

  .r2-config-footer {
    display: grid;
    grid-template-columns: repeat(2, minmax(0, 1fr));
    gap: 8px;
  }

  .r2-config-footer .btn {
    width: 100%;
    height: 36px;
    justify-content: center;
  }

  .r2-upload-action-row {
    flex-direction: column;
    align-items: stretch;
  }

  .r2-upload-action-row .btn {
    width: 100%;
    height: 38px;
    justify-content: center;
  }

  .r2-progress-title-wrap {
    display: flex;
    flex-direction: column;
    gap: 2px;
  }

  .r2-progress-meta {
    margin-left: 0;
    word-break: break-all;
    font-size: 12px;
  }

  .r2-log-box {
    height: 140px !important;
  }

  .r2-objects-toolbar {
    flex-direction: column;
    align-items: stretch;
  }

  .r2-objects-toolbar-actions {
    width: 100%;
    flex-direction: column;
    align-items: stretch;
  }

  .r2-search-input {
    width: 100%;
  }

  .r2-objects-btns-row {
    width: 100%;
    justify-content: space-between;
  }

  .r2-view-switch {
    flex: 1 1 auto;
  }

  .r2-view-switch .btn {
    flex: 1 1 auto;
    justify-content: center;
  }

  .r2-batch-header {
    flex-direction: column;
    align-items: stretch;
    padding: 10px 12px;
  }

  .r2-batch-actions {
    display: grid;
    grid-template-columns: repeat(auto-fit, minmax(110px, 1fr));
    width: 100%;
  }

  .r2-batch-actions .btn {
    justify-content: center;
    height: 30px;
  }

  .r2-batch-file-row {
    flex-direction: column;
    align-items: stretch;
    gap: 8px;
    padding: 10px 12px;
  }

  .r2-batch-file-info {
    flex: none;
    width: 100%;
  }

  .r2-batch-file-name {
    white-space: normal;
    word-break: break-all;
    line-height: 1.35;
  }

  .r2-batch-file-meta {
    width: 100%;
    justify-content: space-between;
    gap: 8px;
  }

  .r2-batch-file-time {
    font-size: 11.5px;
  }
}

@media (max-width: 420px) {
  .r2-batch-file-meta {
    flex-direction: column;
    align-items: stretch;
  }

  .r2-batch-file-btns {
    width: 100%;
  }

  .r2-batch-file-btns .btn:first-child {
    flex: 1 1 auto;
    justify-content: center;
    height: 30px !important;
  }

  .r2-batch-file-btns .btn:not(:first-child) {
    height: 30px !important;
  }
}

</style>
