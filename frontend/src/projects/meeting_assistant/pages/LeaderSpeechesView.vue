<template>
  <div class="leader-speeches-page">
    <AppHeader />
    <main class="speeches-main">
      <Breadcrumbs :items="breadcrumbItems" />

      <!-- 顶部标题与核心操作 -->
      <section class="card elevated hero-card">
        <div class="hero-top">
          <div class="hero-info">
            <h2 class="hero-title">讲话记录</h2>
            <p class="hero-subtitle">会议原话存档 · 金句速览 · 短标签多维检索（仅限 Global_admin）</p>
          </div>
          <div class="hero-actions">
            <button type="button" class="btn ghost sm" @click="openImportModal">JSON 导入</button>
            <button type="button" class="btn primary sm" @click="openCreateModal">+ 新增语录</button>
          </div>
        </div>

        <div class="hero-stats">
          <span class="stat-pill">会议 <strong>{{ meta.total_sessions }}</strong> 场</span>
          <span class="stat-pill">语录 <strong>{{ meta.total_entries }}</strong> 条</span>
          <span class="stat-pill golden">金句 <strong>{{ meta.total_golden }}</strong> 条</span>
          <span class="stat-pill muted">当前显示 <strong>{{ total }}</strong> 条</span>
        </div>

        <!-- 视图切换 Tab：全部语录 / 金句速览 -->
        <div class="mode-tabs" role="tablist">
          <button
            type="button"
            role="tab"
            :aria-selected="viewMode === 'all'"
            :class="['mode-tab', { active: viewMode === 'all' }]"
            @click="switchMode('all')"
          >
            全部语录
            <span class="tab-count">{{ meta.total_entries }}</span>
          </button>
          <button
            type="button"
            role="tab"
            :aria-selected="viewMode === 'golden'"
            :class="['mode-tab golden-tab', { active: viewMode === 'golden' }]"
            @click="switchMode('golden')"
          >
            ★ 金句速览
            <span class="tab-count">{{ meta.total_golden }}</span>
          </button>
        </div>
      </section>

      <!-- 筛选面板 -->
      <section class="card filter-card">
        <div class="filter-row search-primary-row">
          <input
            v-model="filters.keyword"
            type="text"
            class="filter-input"
            placeholder="搜原话、金句、数字（如 125万 / 9月20日 / 破窗）…"
            @input="onKeywordInput"
          />
          <button
            type="button"
            :class="['btn ghost sm mobile-filter-toggle', { active: mobileFiltersExpanded || secondaryFilterCount > 0 }]"
            @click="mobileFiltersExpanded = !mobileFiltersExpanded"
          >
            筛选<span v-if="secondaryFilterCount > 0" class="filter-badge">{{ secondaryFilterCount }}</span>
          </button>
          <button
            v-if="hasActiveFilters"
            type="button"
            class="btn ghost sm clear-btn desktop-only-clear"
            @click="resetFilters"
          >
            清空筛选
          </button>
        </div>

        <div :class="['filter-collapsible', { 'is-open': mobileFiltersExpanded }]">
          <div class="filter-row secondary-filter-row">
            <!-- 多选会议下拉面板 -->
            <div ref="sessionPickerRef" class="session-multi-picker">
              <button
                type="button"
                :class="['multi-trigger', { active: filters.sessionIds.length > 0 }]"
                @click.stop="sessionPickerOpen = !sessionPickerOpen"
              >
                <span class="multi-trigger-text">{{ selectedSessionsLabel }}</span>
                <span class="multi-caret">{{ sessionPickerOpen ? '▲' : '▼' }}</span>
              </button>
              <div v-if="sessionPickerOpen" class="multi-panel" @click.stop>
                <div class="multi-panel-head">
                  <span>选择会议（可多选）</span>
                  <div class="multi-panel-actions">
                    <button type="button" class="mini-link" @click="selectAllSessions">全选</button>
                    <button type="button" class="mini-link" @click="clearSessionSelection">全部</button>
                  </div>
                </div>
                <div class="multi-panel-list">
                  <label
                    v-for="s in meta.sessions"
                    :key="s.id"
                    :class="['multi-option', { checked: filters.sessionIds.includes(s.id) }]"
                  >
                    <input
                      type="checkbox"
                      :checked="filters.sessionIds.includes(s.id)"
                      @change="toggleSessionFilter(s.id)"
                    />
                    <span class="multi-option-main">
                      <span class="multi-option-date">{{ s.meeting_date }}</span>
                      <span class="multi-option-title">{{ s.meeting_title }}</span>
                    </span>
                    <span class="multi-option-count">{{ viewMode === 'golden' ? s.golden_count : s.entry_count }}</span>
                  </label>
                </div>
              </div>
            </div>

            <select v-model="filters.speaker" class="filter-select narrow" @change="onDiscreteFilterChange">
              <option value="">全部发言人</option>
              <option v-for="sp in meta.speakers" :key="sp.name" :value="sp.name">
                {{ sp.name }}（{{ sp.count }}）
              </option>
            </select>

            <button
              v-if="hasActiveFilters"
              type="button"
              class="btn ghost sm clear-btn mobile-only-clear"
              @click="resetFilters"
            >
              清空筛选
            </button>
          </div>

          <div class="tag-filter-row">
            <span class="tag-label">主题</span>
            <div class="tag-pills">
              <button
                type="button"
                :class="['tag-pill', { active: !filters.topic }]"
                @click="selectTopic('')"
              >
                全部
              </button>
              <button
                v-for="t in meta.topics"
                :key="t.name"
                type="button"
                :class="['tag-pill', { active: filters.topic === t.name }]"
                @click="selectTopic(t.name)"
              >
                {{ t.name }}
                <span class="pill-count">{{ t.count }}</span>
              </button>
            </div>
          </div>

          <div v-if="meta.units.length" class="tag-filter-row">
            <span class="tag-label">单位</span>
            <div class="tag-pills">
              <button
                type="button"
                :class="['tag-pill unit-pill', { active: !filters.unit }]"
                @click="selectUnit('')"
              >
                全部
              </button>
              <button
                v-for="u in meta.units"
                :key="u.name"
                type="button"
                :class="['tag-pill unit-pill', { active: filters.unit === u.name }]"
                @click="selectUnit(u.name)"
              >
                {{ u.name }}
                <span class="pill-count">{{ u.count }}</span>
              </button>
            </div>
          </div>
        </div>
      </section>

      <!-- 状态与反馈提示 -->
      <div v-if="toastMessage" class="toast-bar" :class="toastType">
        {{ toastMessage }}
      </div>

      <!-- 独立滚动结果区（桌面端固定顶部筛选栏，仅此处纵向滚动） -->
      <div ref="scrollAreaRef" class="results-scroll-area">
        <div v-if="errorMessage" class="state-box error">{{ errorMessage }}</div>
        <div v-else-if="loading" class="state-box">正在读取讲话记录…</div>
        <div v-else-if="entries.length === 0" class="state-box empty">
          <div class="empty-title">
            {{ viewMode === 'golden' ? '当前筛选下暂无金句记录' : '当前筛选下暂无语录记录' }}
          </div>
          <button v-if="hasActiveFilters" type="button" class="btn ghost sm" @click="resetFilters">
            清空筛选查看全部
          </button>
        </div>

        <!-- 模式 A：金句速览（大字突出金句，点击展开原文与议题） -->
        <section v-else-if="viewMode === 'golden'" class="golden-list">
        <article
          v-for="item in entries"
          :key="item.id"
          :class="['golden-card', { expanded: expandedIds.has(item.id) }]"
        >
          <div class="golden-main" @click="toggleExpand(item.id)">
            <div class="golden-quote-mark" aria-hidden="true">“</div>
            <div class="golden-body">
              <div class="golden-text">{{ item.golden_line || item.quote }}</div>
              <div class="golden-meta">
                <span class="meta-date">{{ item.meeting_date }}</span>
                <span class="meta-dot">·</span>
                <span class="meta-meeting">{{ item.meeting_title }}</span>
                <span class="meta-dot">·</span>
                <span class="meta-speaker">{{ item.speaker }}</span>
                <span v-for="t in item.topics" :key="`gt-${t}`" class="mini-tag topic">{{ t }}</span>
                <span v-for="u in item.units" :key="`gu-${u}`" class="mini-tag unit">{{ u }}</span>
                <span class="expand-hint">{{ expandedIds.has(item.id) ? '收起原话 ▲' : '看原话 ▼' }}</span>
              </div>
            </div>
          </div>

          <div v-if="expandedIds.has(item.id)" class="golden-expanded">
            <div v-if="item.section_title" class="expanded-section">议题：{{ item.section_title }}</div>
            <p class="expanded-quote">{{ item.quote }}</p>
            <p v-if="item.note" class="expanded-note">备注：{{ item.note }}</p>
            <div class="card-actions">
              <button type="button" class="act-btn" @click="copyText(item.golden_line || item.quote, '已复制金句')">复制金句</button>
              <button type="button" class="act-btn" @click="copyText(item.quote, '已复制原话')">复制原话</button>
              <button type="button" class="act-btn" @click="openEditModal(item)">编辑</button>
              <button type="button" class="act-btn doc-link" @click="openDocModal(item.session_id)">📄 会议纪要</button>
              <button type="button" class="act-btn warn" @click="toggleGolden(item)">取消金句</button>
            </div>
          </div>
        </article>
      </section>

      <!-- 模式 B：全部语录（按会议分组时间线；点击标题行展开/折叠，默认仅展开最上方一场） -->
      <section v-else class="session-groups">
        <div
          v-for="group in groupedSessions"
          :key="group.session_id"
          :class="['session-group', { 'is-collapsed': isSessionCollapsed(group.session_id) }]"
        >
          <div
            class="session-header is-clickable"
            role="button"
            tabindex="0"
            :aria-expanded="!isSessionCollapsed(group.session_id)"
            @click="toggleSessionCollapse(group.session_id)"
            @keydown.enter.prevent="toggleSessionCollapse(group.session_id)"
            @keydown.space.prevent="toggleSessionCollapse(group.session_id)"
          >
            <div class="session-title-line">
              <span class="session-date-badge">{{ group.meeting_date }}</span>
              <h3 class="session-title">{{ group.meeting_title }}</h3>
              <span v-if="group.meeting_type" class="session-type">{{ group.meeting_type }}</span>
            </div>
            <div class="session-header-right">
              <button
                type="button"
                :class="['doc-btn', { 'has-doc': sessionMetaMap.get(group.session_id)?.has_doc }]"
                @click.stop="openDocModal(group.session_id)"
              >
                📄 {{ sessionMetaMap.get(group.session_id)?.has_doc ? `会议纪要（${formatDocLen(sessionMetaMap.get(group.session_id)?.doc_length)}）` : '补充纪要' }}
              </button>
              <span class="session-count">{{ group.items.length }} 条</span>
            </div>
          </div>

          <div v-show="!isSessionCollapsed(group.session_id)" class="entries-list">
            <article
              v-for="item in group.items"
              :key="item.id"
              :class="['entry-card', { 'is-golden': item.is_golden }]"
            >
              <div class="entry-head">
                <div class="entry-meta-left">
                  <span class="seq-badge">#{{ item.seq }}</span>
                  <span class="speaker-badge">{{ item.speaker }}</span>
                  <span v-if="item.section_title" class="section-label">{{ item.section_title }}</span>
                  <span v-if="item.is_golden" class="golden-badge">★ 金句</span>
                </div>
                <div class="entry-actions">
                  <button
                    type="button"
                    :class="['icon-btn', { active: item.is_golden }]"
                    :title="item.is_golden ? '取消金句标记' : '标记为金句'"
                    @click="toggleGolden(item)"
                  >
                    {{ item.is_golden ? '★' : '☆' }}
                  </button>
                  <button type="button" class="act-btn" @click="copyText(item.quote, '已复制原话')">复制</button>
                  <button type="button" class="act-btn" @click="openEditModal(item)">编辑</button>
                  <button type="button" class="act-btn danger" @click="removeEntry(item)">删除</button>
                </div>
              </div>

              <div v-if="item.is_golden && item.golden_line" class="entry-golden-highlight">
                金句：{{ item.golden_line }}
              </div>

              <p class="entry-quote">{{ item.quote }}</p>
              <p v-if="item.note" class="entry-note">备注：{{ item.note }}</p>

              <div v-if="item.topics.length || item.units.length" class="entry-tags">
                <button
                  v-for="t in item.topics"
                  :key="`t-${item.id}-${t}`"
                  type="button"
                  class="mini-tag topic clickable"
                  @click="selectTopic(t)"
                >
                  {{ t }}
                </button>
                <button
                  v-for="u in item.units"
                  :key="`u-${item.id}-${u}`"
                  type="button"
                  class="mini-tag unit clickable"
                  @click="selectUnit(u)"
                >
                  {{ u }}
                </button>
              </div>
            </article>
          </div>
        </div>
      </section>
      </div>
    </main>

    <!-- 新增 / 编辑语录弹窗 -->
    <div v-if="showEntryModal" class="modal-backdrop" @click.self="showEntryModal = false">
      <div class="modal-card">
        <div class="modal-header">
          <h3>{{ editingEntryId ? '编辑语录' : '新增语录' }}</h3>
          <button type="button" class="modal-close" @click="showEntryModal = false">✕</button>
        </div>
        <div class="modal-body">
          <template v-if="!editingEntryId">
            <div class="form-row">
              <label>所属会议</label>
              <select v-model="entryForm.sessionMode" class="form-control">
                <option value="existing">选择已有会议</option>
                <option value="new">创建新会议</option>
              </select>
            </div>
            <div v-if="entryForm.sessionMode === 'existing'" class="form-row">
              <label>选择会议 *</label>
              <select v-model="entryForm.session_id" class="form-control">
                <option value="">请选择…</option>
                <option v-for="s in meta.sessions" :key="s.id" :value="String(s.id)">
                  {{ s.meeting_date }} · {{ s.meeting_title }}
                </option>
              </select>
            </div>
            <template v-else>
              <div class="form-grid-2">
                <div class="form-row">
                  <label>会议日期 *</label>
                  <input v-model="entryForm.meeting_date" type="date" class="form-control" />
                </div>
                <div class="form-row">
                  <label>会议类型</label>
                  <input v-model="entryForm.meeting_type" type="text" class="form-control" placeholder="如 周生产调度会" />
                </div>
              </div>
              <div class="form-row">
                <label>会议名称 *</label>
                <input v-model="entryForm.meeting_title" type="text" class="form-control" placeholder="如 第八次周生产调度会" />
              </div>
            </template>
          </template>

          <div class="form-grid-2">
            <div class="form-row">
              <label>发言人</label>
              <input v-model="entryForm.speaker" type="text" class="form-control" placeholder="默认 王总" />
            </div>
            <div class="form-row">
              <label>序号（留空自动顺延）</label>
              <input v-model="entryForm.seq" type="number" min="1" class="form-control" placeholder="自动" />
            </div>
          </div>

          <div class="form-row">
            <label>所属议题小标题</label>
            <input v-model="entryForm.section_title" type="text" class="form-control" placeholder="如 谈查水攻坚与供热安全底线" />
          </div>

          <div class="form-row">
            <label>完整原话 *</label>
            <textarea v-model="entryForm.quote" rows="4" class="form-control" placeholder="粘贴会议原话…"></textarea>
          </div>

          <div class="form-row golden-form-box">
            <label class="checkbox-inline">
              <input v-model="entryForm.is_golden" type="checkbox" />
              <span>标记为 ★ 金句（出现在「金句速览」中）</span>
            </label>
            <div v-if="entryForm.is_golden" class="golden-input-wrap">
              <input
                v-model="entryForm.golden_line"
                type="text"
                class="form-control"
                placeholder="摘出那句最核心的短金句（可留空，默认显示原话）"
              />
              <button type="button" class="btn ghost sm" @click="entryForm.golden_line = entryForm.quote">
                带入原话
              </button>
            </div>
          </div>

          <div class="form-row">
            <label>主题标签（可点选或逗号分隔自由新增）</label>
            <div class="quick-tags">
              <button
                v-for="t in meta.topics"
                :key="`ft-${t.name}`"
                type="button"
                :class="['tag-pill', { active: isTagSelected(entryForm.topicsText, t.name) }]"
                @click="toggleTagInText('topicsText', t.name)"
              >
                {{ t.name }}
              </button>
            </div>
            <input v-model="entryForm.topicsText" type="text" class="form-control" placeholder="如 作风管理, 考核制度" />
          </div>

          <div class="form-row">
            <label>单位标签（可点选或逗号分隔自由新增）</label>
            <div v-if="meta.units.length" class="quick-tags">
              <button
                v-for="u in meta.units"
                :key="`fu-${u.name}`"
                type="button"
                :class="['tag-pill unit-pill', { active: isTagSelected(entryForm.unitsText, u.name) }]"
                @click="toggleTagInText('unitsText', u.name)"
              >
                {{ u.name }}
              </button>
            </div>
            <input v-model="entryForm.unitsText" type="text" class="form-control" placeholder="如 全集团, 工程公司" />
          </div>

          <div class="form-row">
            <label>备注</label>
            <input v-model="entryForm.note" type="text" class="form-control" placeholder="可选：补充背景或调研被考记录" />
          </div>

          <div v-if="formError" class="form-error">{{ formError }}</div>
        </div>
        <div class="modal-footer">
          <button type="button" class="btn ghost" @click="showEntryModal = false">取消</button>
          <button type="button" class="btn primary" :disabled="saving" @click="submitEntryForm">
            {{ saving ? '保存中…' : '保存' }}
          </button>
        </div>
      </div>
    </div>

    <!-- JSON 批量导入弹窗 -->
    <div v-if="showImportModal" class="modal-backdrop" @click.self="showImportModal = false">
      <div class="modal-card wide">
        <div class="modal-header">
          <h3>JSON 批量导入</h3>
          <button type="button" class="modal-close" @click="showImportModal = false">✕</button>
        </div>
        <div class="modal-body">
          <div class="import-toolbar">
            <input ref="jsonFileInput" type="file" accept=".json,application/json" class="hidden-file" @change="handleJsonFile" />
            <button type="button" class="btn ghost sm" @click="jsonFileInput?.click()">选择 .json 文件</button>
            <button type="button" class="btn ghost sm" @click="copyAiPrompt">复制 AI 提取提示词</button>
            <button type="button" class="btn ghost sm" @click="previewImport">解析预览</button>
          </div>
          <textarea
            v-model="importText"
            rows="10"
            class="form-control mono"
            placeholder='粘贴单个会议对象或会议数组 JSON，格式见「复制 AI 提取提示词」'
          ></textarea>
          <label class="checkbox-inline">
            <input v-model="importReplaceExisting" type="checkbox" />
            <span>同场会议已存在时，先清空该场旧条目再按本次 JSON 重写</span>
          </label>
          <div v-if="importError" class="form-error">{{ importError }}</div>
          <div v-if="importPreview" class="import-preview-box">
            <div class="preview-title">解析成功：共 {{ importPreview.length }} 场会议</div>
            <div v-for="(s, idx) in importPreview" :key="idx" class="preview-item">
              <strong>{{ s.meeting_date }} · {{ s.meeting_title }}</strong>
              <span>（{{ s.entries.length }} 条语录，含 {{ s.entries.filter(e => e.is_golden || e.golden_line).length }} 条金句）</span>
            </div>
          </div>
        </div>
        <div class="modal-footer">
          <button type="button" class="btn ghost" @click="showImportModal = false">取消</button>
          <button type="button" class="btn primary" :disabled="importing" @click="submitImport">
            {{ importing ? '导入中…' : '确认导入数据库' }}
          </button>
        </div>
      </div>
    </div>
    <!-- 会议纪要全文阅读与编辑弹窗 -->
    <div v-if="showDocModal" class="modal-backdrop" @click.self="closeDocModal">
      <div class="modal-card doc-modal">
        <div class="modal-header">
          <div class="doc-modal-title">
            <h3>{{ docData?.meeting_title || '会议纪要' }}</h3>
            <span v-if="docData?.meeting_date" class="doc-date-pill">{{ docData.meeting_date }}</span>
          </div>
          <button type="button" class="modal-close" @click="closeDocModal">✕</button>
        </div>

        <div class="doc-toolbar">
          <template v-if="!docEditing">
            <input
              v-model="docSearch"
              type="text"
              class="doc-search-input"
              placeholder="在纪要内搜索关键词（如 破窗 / 9月20日 / 18万）…"
              @keyup.enter="stepDocMatch(1)"
            />
            <span v-if="docSearch.trim()" class="doc-match-info">
              {{ docMatches.length ? `${docMatchIndex + 1}/${docMatches.length}` : '0 命中' }}
            </span>
            <button v-if="docMatches.length" type="button" class="btn ghost sm" @click="stepDocMatch(-1)">↑</button>
            <button v-if="docMatches.length" type="button" class="btn ghost sm" @click="stepDocMatch(1)">↓</button>
            <button type="button" class="btn ghost sm" :disabled="!docData?.raw_markdown" @click="copyText(docData?.raw_markdown || '', '已复制纪要全文')">复制全文</button>
            <button type="button" class="btn ghost sm" @click="startEditDoc">编辑</button>
          </template>
          <template v-else>
            <span class="doc-edit-hint">编辑会议纪要正文（支持 # / ## / ### 标题与 &gt; 说明）</span>
            <button type="button" class="btn ghost sm" @click="docEditing = false">取消</button>
            <button type="button" class="btn primary sm" :disabled="docSaving" @click="saveDocEdit">
              {{ docSaving ? '保存中…' : '保存纪要' }}
            </button>
          </template>
        </div>

        <div ref="docScrollRef" class="doc-body">
          <div v-if="docLoading" class="state-box">正在读取会议纪要…</div>
          <div v-else-if="docError" class="state-box error">{{ docError }}</div>
          <textarea
            v-else-if="docEditing"
            v-model="docDraft"
            class="doc-editor"
            placeholder="在此粘贴会议纪要或整理稿文本…"
          ></textarea>
          <div v-else-if="!docBlocks.length" class="state-box empty">
            暂无会议纪要正文，可点击右上角「编辑」粘贴补充。
          </div>
          <div v-else class="doc-reader">
            <template v-for="(block, bIdx) in docBlocks" :key="bIdx">
              <h2 v-if="block.type === 'h1'" :id="`doc-b-${bIdx}`" class="doc-h1">
                <template v-for="(seg, sIdx) in highlightSegments(block.text)" :key="sIdx">
                  <mark v-if="seg.hit" :class="['doc-hl', { current: isCurrentMatch(bIdx) }]">{{ seg.text }}</mark>
                  <template v-else>{{ seg.text }}</template>
                </template>
              </h2>
              <h3 v-else-if="block.type === 'h2'" :id="`doc-b-${bIdx}`" class="doc-h2">
                <template v-for="(seg, sIdx) in highlightSegments(block.text)" :key="sIdx">
                  <mark v-if="seg.hit" :class="['doc-hl', { current: isCurrentMatch(bIdx) }]">{{ seg.text }}</mark>
                  <template v-else>{{ seg.text }}</template>
                </template>
              </h3>
              <h4 v-else-if="block.type === 'h3'" :id="`doc-b-${bIdx}`" class="doc-h3">
                <template v-for="(seg, sIdx) in highlightSegments(block.text)" :key="sIdx">
                  <mark v-if="seg.hit" :class="['doc-hl', { current: isCurrentMatch(bIdx) }]">{{ seg.text }}</mark>
                  <template v-else>{{ seg.text }}</template>
                </template>
              </h4>
              <blockquote v-else-if="block.type === 'quote'" :id="`doc-b-${bIdx}`" class="doc-quote">
                <template v-for="(seg, sIdx) in highlightSegments(block.text)" :key="sIdx">
                  <mark v-if="seg.hit" :class="['doc-hl', { current: isCurrentMatch(bIdx) }]">{{ seg.text }}</mark>
                  <template v-else>{{ seg.text }}</template>
                </template>
              </blockquote>
              <p v-else :id="`doc-b-${bIdx}`" :class="['doc-p', { 'is-direction': block.direction, 'is-active-match': isCurrentMatch(bIdx) }]">
                <strong v-if="block.speaker" class="doc-speaker">{{ block.speaker }}：</strong>
                <template v-for="(seg, sIdx) in highlightSegments(block.text)" :key="sIdx">
                  <mark v-if="seg.hit" :class="['doc-hl', { current: isCurrentMatch(bIdx) }]">{{ seg.text }}</mark>
                  <template v-else>{{ seg.text }}</template>
                </template>
              </p>
            </template>
          </div>
        </div>
      </div>
    </div>
  </div>
</template>

<script setup>
import { computed, nextTick, onBeforeUnmount, onMounted, ref, watch } from 'vue'
import AppHeader from '../../daily_report_25_26/components/AppHeader.vue'
import Breadcrumbs from '../../daily_report_25_26/components/Breadcrumbs.vue'
import {
  createSpeechEntry,
  deleteSpeechEntry,
  fetchSpeechEntries,
  fetchSpeechMeta,
  fetchSpeechSessionDoc,
  importSpeechesJson,
  updateSpeechEntry,
  updateSpeechSession,
} from '../services/api'

const breadcrumbItems = [
  { label: '项目选择', to: '/projects' },
  { label: '会议助手', to: '/projects/meeting_assistant/pages' },
  { label: '讲话记录', to: null },
]

const viewMode = ref('all')
const loading = ref(false)
const errorMessage = ref('')
const meta = ref({
  total_sessions: 0,
  total_entries: 0,
  total_golden: 0,
  sessions: [],
  speakers: [],
  topics: [],
  units: [],
  default_topics: ['供热运行', '作风管理', '考核制度', '稽查廉洁', '降本算账', '战略市场', '企业文化'],
})

const entries = ref([])
const total = ref(0)
const expandedIds = ref(new Set())
const collapsedSessionIds = ref(new Set())
const scrollAreaRef = ref(null)
const sessionPickerRef = ref(null)
const sessionPickerOpen = ref(false)
const mobileFiltersExpanded = ref(false)

function scrollResultsToTop() {
  if (scrollAreaRef.value) {
    scrollAreaRef.value.scrollTop = 0
  }
}

const filters = ref({
  keyword: '',
  sessionIds: [],
  speaker: '',
  topic: '',
  unit: '',
})

const secondaryFilterCount = computed(() => {
  let count = 0
  if (filters.value.sessionIds.length) count += 1
  if (filters.value.speaker) count += 1
  if (filters.value.topic) count += 1
  if (filters.value.unit) count += 1
  return count
})

const hasActiveFilters = computed(() =>
  Boolean(filters.value.keyword.trim() || secondaryFilterCount.value > 0),
)

const selectedSessionsLabel = computed(() => {
  const ids = filters.value.sessionIds
  if (!ids.length) return '全部会议'
  if (ids.length === 1) {
    const target = sessionMetaMap.value.get(ids[0])
    return target ? `${target.meeting_date.slice(5)} ${target.meeting_title}` : '已选 1 场会议'
  }
  return `已选 ${ids.length} 场会议`
})

function isSessionCollapsed(sessionId) {
  return collapsedSessionIds.value.has(sessionId)
}

function toggleSessionCollapse(sessionId) {
  const next = new Set(collapsedSessionIds.value)
  if (next.has(sessionId)) next.delete(sessionId)
  else next.add(sessionId)
  collapsedSessionIds.value = next
}

function syncDefaultCollapsedSessions() {
  if (viewMode.value !== 'all') {
    collapsedSessionIds.value = new Set()
    return
  }
  const groups = groupedSessions.value
  // 有任意筛选条件（包括多选会议）时全部展开，避免命中结果被折叠隐藏
  if (hasActiveFilters.value || groups.length <= 1) {
    collapsedSessionIds.value = new Set()
    return
  }
  // 默认「全部会议」状态下仅展开最上方最新一场，其余折叠
  collapsedSessionIds.value = new Set(groups.slice(1).map((g) => g.session_id))
}

function toggleSessionFilter(sessionId) {
  const id = Number(sessionId)
  const list = [...filters.value.sessionIds]
  const idx = list.indexOf(id)
  if (idx >= 0) list.splice(idx, 1)
  else list.push(id)
  filters.value.sessionIds = list
  scrollResultsToTop()
  loadEntries()
}

function selectAllSessions() {
  filters.value.sessionIds = (meta.value.sessions || []).map((s) => Number(s.id))
  scrollResultsToTop()
  loadEntries()
}

function clearSessionSelection() {
  filters.value.sessionIds = []
  scrollResultsToTop()
  loadEntries()
}

function onDiscreteFilterChange() {
  scrollResultsToTop()
  loadEntries()
}

function handleDocumentClick(e) {
  if (sessionPickerOpen.value && sessionPickerRef.value && !sessionPickerRef.value.contains(e.target)) {
    sessionPickerOpen.value = false
  }
}

const groupedSessions = computed(() => {
  const map = new Map()
  for (const item of entries.value) {
    if (!map.has(item.session_id)) {
      map.set(item.session_id, {
        session_id: item.session_id,
        meeting_date: item.meeting_date,
        meeting_title: item.meeting_title,
        meeting_type: item.meeting_type,
        items: [],
      })
    }
    map.get(item.session_id).items.push(item)
  }
  return Array.from(map.values())
})

const sessionMetaMap = computed(() => {
  const map = new Map()
  for (const s of meta.value.sessions || []) {
    map.set(s.id, s)
  }
  return map
})

function formatDocLen(len) {
  const n = Number(len || 0)
  if (n >= 10000) return `${(n / 10000).toFixed(1)}万字`
  if (n >= 1000) return `${(n / 1000).toFixed(1)}k字`
  return `${n}字`
}

const toastMessage = ref('')
const toastType = ref('success')
let toastTimer = null
let keywordTimer = null

function showToast(msg, type = 'success') {
  toastMessage.value = msg
  toastType.value = type
  if (toastTimer) clearTimeout(toastTimer)
  toastTimer = setTimeout(() => {
    toastMessage.value = ''
  }, 2400)
}

onBeforeUnmount(() => {
  if (toastTimer) clearTimeout(toastTimer)
  if (keywordTimer) clearTimeout(keywordTimer)
  document.removeEventListener('click', handleDocumentClick)
})

onMounted(async () => {
  document.addEventListener('click', handleDocumentClick)
  await Promise.all([loadMeta(), loadEntries()])
})

async function loadMeta() {
  try {
    const res = await fetchSpeechMeta()
    meta.value = {
      total_sessions: res.total_sessions || 0,
      total_entries: res.total_entries || 0,
      total_golden: res.total_golden || 0,
      sessions: Array.isArray(res.sessions) ? res.sessions : [],
      speakers: Array.isArray(res.speakers) ? res.speakers : [],
      topics: Array.isArray(res.topics) ? res.topics : [],
      units: Array.isArray(res.units) ? res.units : [],
      default_topics: Array.isArray(res.default_topics) ? res.default_topics : [],
    }
  } catch (err) {
    errorMessage.value = err?.message || '读取会议统计失败'
  }
}

async function loadEntries() {
  loading.value = true
  errorMessage.value = ''
  try {
    const res = await fetchSpeechEntries({
      only_golden: viewMode.value === 'golden',
      session_ids: filters.value.sessionIds.length ? filters.value.sessionIds : undefined,
      speaker: filters.value.speaker || undefined,
      topic: filters.value.topic || undefined,
      unit: filters.value.unit || undefined,
      keyword: filters.value.keyword.trim() || undefined,
      limit: 500,
    })
    entries.value = Array.isArray(res.items) ? res.items : []
    total.value = Number(res.total || 0)
    syncDefaultCollapsedSessions()
  } catch (err) {
    errorMessage.value = err?.message || '读取讲话记录失败'
    entries.value = []
    total.value = 0
  } finally {
    loading.value = false
  }
}

function switchMode(mode) {
  if (viewMode.value === mode) return
  viewMode.value = mode
  scrollResultsToTop()
  loadEntries()
}

function onKeywordInput() {
  if (keywordTimer) clearTimeout(keywordTimer)
  keywordTimer = setTimeout(() => {
    scrollResultsToTop()
    loadEntries()
  }, 260)
}

function selectTopic(name) {
  filters.value.topic = filters.value.topic === name ? '' : name
  scrollResultsToTop()
  loadEntries()
}

function selectUnit(name) {
  filters.value.unit = filters.value.unit === name ? '' : name
  scrollResultsToTop()
  loadEntries()
}

function resetFilters() {
  filters.value = { keyword: '', sessionIds: [], speaker: '', topic: '', unit: '' }
  sessionPickerOpen.value = false
  scrollResultsToTop()
  loadEntries()
}

function toggleExpand(id) {
  const next = new Set(expandedIds.value)
  if (next.has(id)) next.delete(id)
  else next.add(id)
  expandedIds.value = next
}

async function copyText(text, successMsg) {
  try {
    await navigator.clipboard.writeText(String(text || ''))
    showToast(successMsg || '已复制')
  } catch {
    showToast('复制失败，请手动选中复制', 'error')
  }
}

async function toggleGolden(item) {
  try {
    const nextState = !item.is_golden
    await updateSpeechEntry(item.id, { is_golden: nextState })
    showToast(nextState ? '已标记为金句' : '已取消金句标记')
    await Promise.all([loadMeta(), loadEntries()])
  } catch (err) {
    showToast(err?.message || '更新失败', 'error')
  }
}

async function removeEntry(item) {
  if (!window.confirm(`确认删除这条语录？\n\n${item.quote.slice(0, 48)}…`)) return
  try {
    await deleteSpeechEntry(item.id)
    showToast('已删除语录')
    await Promise.all([loadMeta(), loadEntries()])
  } catch (err) {
    showToast(err?.message || '删除失败', 'error')
  }
}

// ---------- 新增 / 编辑弹窗 ----------
const showEntryModal = ref(false)
const editingEntryId = ref(null)
const saving = ref(false)
const formError = ref('')
const entryForm = ref(defaultEntryForm())

function defaultEntryForm() {
  return {
    sessionMode: meta.value.sessions.length ? 'existing' : 'new',
    session_id: meta.value.sessions[0] ? String(meta.value.sessions[0].id) : '',
    meeting_date: new Date().toISOString().slice(0, 10),
    meeting_title: '',
    meeting_type: '',
    speaker: '王总',
    seq: '',
    section_title: '',
    quote: '',
    is_golden: false,
    golden_line: '',
    topicsText: '',
    unitsText: '',
    note: '',
  }
}

function openCreateModal() {
  editingEntryId.value = null
  formError.value = ''
  entryForm.value = defaultEntryForm()
  showEntryModal.value = true
}

function openEditModal(item) {
  editingEntryId.value = item.id
  formError.value = ''
  entryForm.value = {
    sessionMode: 'existing',
    session_id: String(item.session_id),
    meeting_date: item.meeting_date,
    meeting_title: item.meeting_title,
    meeting_type: item.meeting_type || '',
    speaker: item.speaker || '王总',
    seq: String(item.seq || ''),
    section_title: item.section_title || '',
    quote: item.quote || '',
    is_golden: Boolean(item.is_golden),
    golden_line: item.golden_line || '',
    topicsText: (item.topics || []).join(', '),
    unitsText: (item.units || []).join(', '),
    note: item.note || '',
  }
  showEntryModal.value = true
}

function splitTags(text) {
  return String(text || '')
    .replace(/[，、;；]/g, ',')
    .split(',')
    .map((x) => x.trim())
    .filter((x, i, arr) => x && arr.indexOf(x) === i)
}

function isTagSelected(text, name) {
  return splitTags(text).includes(name)
}

function toggleTagInText(fieldKey, name) {
  const list = splitTags(entryForm.value[fieldKey])
  const idx = list.indexOf(name)
  if (idx >= 0) list.splice(idx, 1)
  else list.push(name)
  entryForm.value[fieldKey] = list.join(', ')
}

async function submitEntryForm() {
  formError.value = ''
  if (!entryForm.value.quote.trim()) {
    formError.value = '请填写完整原话'
    return
  }
  const common = {
    speaker: entryForm.value.speaker.trim() || '王总',
    section_title: entryForm.value.section_title.trim(),
    quote: entryForm.value.quote.trim(),
    is_golden: Boolean(entryForm.value.is_golden),
    golden_line: entryForm.value.is_golden ? entryForm.value.golden_line.trim() : '',
    topics: splitTags(entryForm.value.topicsText),
    units: splitTags(entryForm.value.unitsText),
    note: entryForm.value.note.trim(),
  }
  if (entryForm.value.seq) {
    common.seq = Number(entryForm.value.seq)
  }

  saving.value = true
  try {
    if (editingEntryId.value) {
      await updateSpeechEntry(editingEntryId.value, common)
      showToast('已更新语录')
    } else {
      const payload = { ...common }
      if (entryForm.value.sessionMode === 'existing') {
        if (!entryForm.value.session_id) {
          formError.value = '请选择所属会议'
          saving.value = false
          return
        }
        payload.session_id = Number(entryForm.value.session_id)
      } else {
        if (!entryForm.value.meeting_date || !entryForm.value.meeting_title.trim()) {
          formError.value = '请填写新会议日期与会议名称'
          saving.value = false
          return
        }
        payload.meeting_date = entryForm.value.meeting_date
        payload.meeting_title = entryForm.value.meeting_title.trim()
        payload.meeting_type = entryForm.value.meeting_type.trim()
      }
      await createSpeechEntry(payload)
      showToast('已新增语录')
    }
    showEntryModal.value = false
    await Promise.all([loadMeta(), loadEntries()])
  } catch (err) {
    formError.value = err?.message || '保存失败'
  } finally {
    saving.value = false
  }
}

// ---------- JSON 导入弹窗 ----------
const showImportModal = ref(false)
const jsonFileInput = ref(null)
const importText = ref('')
const importReplaceExisting = ref(false)
const importPreview = ref(null)
const importError = ref('')
const importing = ref(false)

function openImportModal() {
  importError.value = ''
  importPreview.value = null
  showImportModal.value = true
}

function handleJsonFile(e) {
  const file = e.target.files?.[0]
  if (!file) return
  const reader = new FileReader()
  reader.onload = () => {
    importText.value = String(reader.result || '')
    previewImport()
  }
  reader.readAsText(file, 'utf-8')
  e.target.value = ''
}

function previewImport() {
  importError.value = ''
  importPreview.value = null
  if (!importText.value.trim()) {
    importError.value = '请先粘贴 JSON 或选择 .json 文件'
    return
  }
  try {
    const parsed = JSON.parse(importText.value)
    const list = Array.isArray(parsed) ? parsed : [parsed]
    if (!list.length) throw new Error('JSON 数组为空')
    for (const s of list) {
      if (!s.meeting_date || !s.meeting_title || !Array.isArray(s.entries) || !s.entries.length) {
        throw new Error('每场会议必须包含 meeting_date、meeting_title 与非空 entries 数组')
      }
    }
    importPreview.value = list
  } catch (err) {
    importError.value = `JSON 解析失败：${err?.message || err}`
  }
}

async function submitImport() {
  previewImport()
  if (!importPreview.value) return
  importing.value = true
  try {
    const parsed = JSON.parse(importText.value)
    const res = await importSpeechesJson(parsed, importReplaceExisting.value)
    showImportModal.value = false
    importText.value = ''
    importPreview.value = null
    showToast(`已导入 ${res.sessions_count} 场会议，共 ${res.entries_count} 条语录`)
    await Promise.all([loadMeta(), loadEntries()])
  } catch (err) {
    importError.value = err?.message || '导入失败'
  } finally {
    importing.value = false
  }
}

async function copyAiPrompt() {
  const prompt = `请从以下会议记录中摘出重要讲话原话，输出纯 JSON（单个会议对象）。
要求：
1. 尽量保留忠实原话，不要臆造。
2. 发言人 speaker 如实填写（不限于王总）。
3. 主题短标签 topics 优先从 ["供热运行","作风管理","考核制度","稽查廉洁","降本算账","战略市场","企业文化"] 中选 1~2 个。
4. 单位简称 units 如 ["全集团","职能部门","北海","香海","北方","工程公司","售电"]，按实际提及填写。
5. 最核心、最易引用的话设 is_golden: true，并在 golden_line 摘出那句短金句。
6. 输出格式：
{
  "meeting_date": "YYYY-MM-DD",
  "meeting_title": "会议名称",
  "meeting_type": "周生产调度会 / 子公司调研 / 专题会",
  "target_unit": "全集团或具体单位",
  "entries": [
    {
      "seq": 1,
      "speaker": "王总",
      "section_title": "议题小标题",
      "quote": "完整原话",
      "is_golden": true,
      "golden_line": "短金句（非金句可留空）",
      "topics": ["作风管理"],
      "units": ["全集团"],
      "note": ""
    }
  ]
}`
  await copyText(prompt, '已复制 AI 提取提示词')
}

// ---------- 会议纪要全文阅读与编辑 ----------
const showDocModal = ref(false)
const docLoading = ref(false)
const docError = ref('')
const docData = ref(null)
const docSearch = ref('')
const docMatchIndex = ref(0)
const docScrollRef = ref(null)
const docEditing = ref(false)
const docDraft = ref('')
const docSaving = ref(false)

const docBlocks = computed(() => {
  const raw = String(docData.value?.raw_markdown || '')
  if (!raw.trim()) return []
  return raw
    .split(/\n{2,}/)
    .map((chunk) => chunk.trim())
    .filter(Boolean)
    .map((line) => {
      if (line.startsWith('# ')) return { type: 'h1', text: line.slice(2).trim() }
      if (line.startsWith('## ')) return { type: 'h2', text: line.slice(3).trim() }
      if (line.startsWith('### ')) return { type: 'h3', text: line.slice(4).trim() }
      if (line.startsWith('> ')) return { type: 'quote', text: line.slice(2).trim() }
      if (/^〔\d{2}:\d{2}〕［/.test(line)) return { type: 'p', direction: true, speaker: '', text: line }
      const spMatch = line.match(/^([^：\n]{1,28}(?:〔[^〕]+〕)?)：([\s\S]+)$/)
      if (spMatch) return { type: 'p', direction: false, speaker: spMatch[1].trim(), text: spMatch[2].trim() }
      return { type: 'p', direction: false, speaker: '', text: line }
    })
})

const docMatches = computed(() => {
  const kw = docSearch.value.trim().toLowerCase()
  if (!kw) return []
  const indices = []
  docBlocks.value.forEach((b, idx) => {
    const full = `${b.speaker || ''} ${b.text || ''}`.toLowerCase()
    if (full.includes(kw)) indices.push(idx)
  })
  return indices
})

watch(docSearch, () => {
  docMatchIndex.value = 0
  scrollToCurrentDocMatch()
})

function isCurrentMatch(blockIdx) {
  return docMatches.value.length > 0 && docMatches.value[docMatchIndex.value] === blockIdx
}

function highlightSegments(text) {
  const src = String(text || '')
  const kw = docSearch.value.trim()
  if (!kw) return [{ text: src, hit: false }]
  const lowerSrc = src.toLowerCase()
  const lowerKw = kw.toLowerCase()
  const segs = []
  let pos = 0
  while (pos < src.length) {
    const idx = lowerSrc.indexOf(lowerKw, pos)
    if (idx < 0) {
      segs.push({ text: src.slice(pos), hit: false })
      break
    }
    if (idx > pos) segs.push({ text: src.slice(pos, idx), hit: false })
    segs.push({ text: src.slice(idx, idx + kw.length), hit: true })
    pos = idx + kw.length
  }
  return segs
}

function scrollToCurrentDocMatch() {
  if (!docMatches.value.length) return
  nextTick(() => {
    const targetIdx = docMatches.value[docMatchIndex.value]
    const el = docScrollRef.value?.querySelector(`#doc-b-${targetIdx}`)
    if (el && typeof el.scrollIntoView === 'function') {
      el.scrollIntoView({ behavior: 'smooth', block: 'center' })
    }
  })
}

function stepDocMatch(delta) {
  if (!docMatches.value.length) return
  const totalMatches = docMatches.value.length
  docMatchIndex.value = (docMatchIndex.value + delta + totalMatches) % totalMatches
  scrollToCurrentDocMatch()
}

async function openDocModal(sessionId) {
  showDocModal.value = true
  docLoading.value = true
  docError.value = ''
  docData.value = null
  docSearch.value = ''
  docEditing.value = false
  try {
    const res = await fetchSpeechSessionDoc(sessionId)
    docData.value = res.doc || null
  } catch (err) {
    docError.value = err?.message || '读取会议纪要失败'
  } finally {
    docLoading.value = false
  }
}

function closeDocModal() {
  showDocModal.value = false
  docEditing.value = false
}

function startEditDoc() {
  docDraft.value = String(docData.value?.raw_markdown || '')
  docEditing.value = true
}

async function saveDocEdit() {
  if (!docData.value?.id) return
  docSaving.value = true
  try {
    const res = await updateSpeechSession(docData.value.id, { raw_markdown: docDraft.value })
    docData.value = { ...docData.value, ...res.session }
    docEditing.value = false
    showToast('已保存会议纪要')
    await loadMeta()
  } catch (err) {
    showToast(err?.message || '保存会议纪要失败', 'error')
  } finally {
    docSaving.value = false
  }
}
</script>

<style scoped>
.leader-speeches-page {
  height: 100vh;
  display: flex;
  flex-direction: column;
  overflow: hidden;
  background: #f5f7fb;
}
.speeches-main {
  flex: 1;
  min-height: 0;
  width: 100%;
  box-sizing: border-box;
  max-width: 1040px;
  margin: 0 auto;
  padding: 14px 18px 18px;
  display: flex;
  flex-direction: column;
  gap: 10px;
}

.results-scroll-area {
  flex: 1;
  min-height: 0;
  overflow-y: auto;
  padding-right: 8px;
  padding-bottom: 16px;
  scrollbar-width: thin;
  scrollbar-color: #cbd5e1 transparent;
}
.results-scroll-area::-webkit-scrollbar {
  width: 7px;
}
.results-scroll-area::-webkit-scrollbar-track {
  background: transparent;
}
.results-scroll-area::-webkit-scrollbar-thumb {
  background: #cbd5e1;
  border-radius: 999px;
}
.results-scroll-area::-webkit-scrollbar-thumb:hover {
  background: #94a3b8;
}

.hero-card {
  flex-shrink: 0;
  padding: 12px 16px;
  display: flex;
  flex-direction: column;
  gap: 8px;
}
.hero-top {
  display: flex;
  justify-content: space-between;
  align-items: flex-start;
  gap: 12px;
  flex-wrap: wrap;
}
.hero-title {
  margin: 0;
  font-size: 20px;
  font-weight: 700;
  color: #0f172a;
}
.hero-subtitle {
  margin: 4px 0 0;
  font-size: 13px;
  color: #64748b;
}
.hero-actions {
  display: flex;
  gap: 8px;
  flex-wrap: wrap;
}
.hero-stats {
  display: flex;
  flex-wrap: wrap;
  gap: 8px;
}
.stat-pill {
  background: #f1f5f9;
  color: #334155;
  padding: 3px 10px;
  border-radius: 999px;
  font-size: 12px;
}
.stat-pill.golden {
  background: #fef3c7;
  color: #92400e;
}
.stat-pill.muted {
  background: #eff6ff;
  color: #1d4ed8;
}

.mode-tabs {
  display: inline-flex;
  align-self: flex-start;
  background: #f1f5f9;
  padding: 4px;
  border-radius: 10px;
  gap: 4px;
}
.mode-tab {
  border: none;
  background: transparent;
  color: #475569;
  font-size: 13px;
  font-weight: 600;
  padding: 7px 14px;
  border-radius: 8px;
  cursor: pointer;
  display: inline-flex;
  align-items: center;
  gap: 6px;
  transition: all 0.16s ease;
}
.mode-tab.active {
  background: #ffffff;
  color: #1d4ed8;
  box-shadow: 0 1px 4px rgba(15, 23, 42, 0.1);
}
.mode-tab.golden-tab.active {
  color: #b45309;
  background: #fffbeb;
}
.tab-count {
  font-size: 11px;
  padding: 1px 6px;
  border-radius: 999px;
  background: rgba(100, 116, 139, 0.14);
}
.mode-tab.active .tab-count {
  background: rgba(37, 99, 235, 0.12);
}
.mode-tab.golden-tab.active .tab-count {
  background: rgba(217, 119, 6, 0.18);
}

.filter-card {
  flex-shrink: 0;
  display: flex;
  flex-direction: column;
  gap: 8px;
  padding: 10px 14px;
}
.filter-collapsible {
  display: flex;
  flex-direction: column;
  gap: 8px;
}
.mobile-filter-toggle,
.mobile-only-clear {
  display: none;
}
.filter-badge {
  display: inline-flex;
  align-items: center;
  justify-content: center;
  min-width: 16px;
  height: 16px;
  padding: 0 4px;
  margin-left: 4px;
  border-radius: 999px;
  background: #2563eb;
  color: #ffffff;
  font-size: 11px;
  line-height: 1;
}
.session-multi-picker {
  position: relative;
  min-width: 210px;
  max-width: 300px;
}
.multi-trigger {
  width: 100%;
  height: 36px;
  border: 1px solid #e2e8f0;
  border-radius: 8px;
  padding: 0 10px;
  font-size: 13px;
  background: #ffffff;
  color: #0f172a;
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 8px;
  cursor: pointer;
  text-align: left;
}
.multi-trigger.active {
  border-color: #60a5fa;
  background: #eff6ff;
  color: #1e40af;
}
.multi-trigger-text {
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}
.multi-caret {
  font-size: 10px;
  color: #64748b;
  flex-shrink: 0;
}
.multi-panel {
  position: absolute;
  top: calc(100% + 6px);
  left: 0;
  z-index: 60;
  width: min(360px, calc(100vw - 36px));
  background: #ffffff;
  border: 1px solid #cbd5e1;
  border-radius: 10px;
  box-shadow: 0 12px 32px rgba(15, 23, 42, 0.16);
  overflow: hidden;
}
.multi-panel-head {
  display: flex;
  align-items: center;
  justify-content: space-between;
  padding: 8px 12px;
  background: #f8fafc;
  border-bottom: 1px solid #e2e8f0;
  font-size: 12px;
  color: #475569;
  font-weight: 600;
}
.multi-panel-actions {
  display: flex;
  gap: 10px;
}
.mini-link {
  border: none;
  background: transparent;
  color: #2563eb;
  font-size: 12px;
  cursor: pointer;
  padding: 0;
}
.multi-panel-list {
  max-height: 260px;
  overflow-y: auto;
  padding: 4px 0;
}
.multi-option {
  display: flex;
  align-items: center;
  gap: 8px;
  padding: 8px 12px;
  cursor: pointer;
  font-size: 13px;
  color: #0f172a;
}
.multi-option:hover {
  background: #f1f5f9;
}
.multi-option.checked {
  background: #eff6ff;
}
.multi-option-main {
  flex: 1;
  min-width: 0;
  display: flex;
  align-items: center;
  gap: 6px;
}
.multi-option-date {
  font-size: 12px;
  color: #64748b;
  font-variant-numeric: tabular-nums;
  flex-shrink: 0;
}
.multi-option-title {
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}
.multi-option-count {
  font-size: 11px;
  color: #64748b;
  background: #f1f5f9;
  padding: 1px 6px;
  border-radius: 999px;
  flex-shrink: 0;
}
.filter-row {
  display: flex;
  gap: 8px;
  flex-wrap: wrap;
  align-items: center;
}
.filter-input {
  flex: 1;
  min-width: 220px;
  height: 36px;
  border: 1px solid #e2e8f0;
  border-radius: 8px;
  padding: 0 12px;
  font-size: 13px;
  outline: none;
  background: #ffffff;
}
.filter-input:focus {
  border-color: #60a5fa;
  box-shadow: 0 0 0 3px rgba(37, 99, 235, 0.1);
}
.filter-select {
  height: 36px;
  border: 1px solid #e2e8f0;
  border-radius: 8px;
  padding: 0 10px;
  font-size: 13px;
  background: #ffffff;
  color: #0f172a;
  max-width: 280px;
}
.filter-select.narrow {
  max-width: 150px;
}
.clear-btn {
  white-space: nowrap;
}

.tag-filter-row {
  display: flex;
  align-items: flex-start;
  gap: 8px;
}
.tag-label {
  font-size: 12px;
  font-weight: 600;
  color: #64748b;
  padding-top: 5px;
  flex-shrink: 0;
  width: 30px;
}
.tag-pills,
.quick-tags {
  display: flex;
  flex-wrap: wrap;
  gap: 6px;
}
.tag-pill {
  border: 1px solid #e2e8f0;
  background: #f8fafc;
  color: #334155;
  padding: 3px 10px;
  border-radius: 999px;
  font-size: 12px;
  cursor: pointer;
  display: inline-flex;
  align-items: center;
  gap: 4px;
  transition: all 0.14s ease;
}
.tag-pill:hover {
  border-color: #93c5fd;
  background: #eff6ff;
}
.tag-pill.active {
  background: #2563eb;
  border-color: #2563eb;
  color: #ffffff;
}
.tag-pill.unit-pill.active {
  background: #0f766e;
  border-color: #0f766e;
  color: #ffffff;
}
.pill-count {
  font-size: 11px;
  opacity: 0.72;
}

.toast-bar {
  position: fixed;
  bottom: 24px;
  left: 50%;
  transform: translateX(-50%);
  background: #0f172a;
  color: #ffffff;
  padding: 8px 18px;
  border-radius: 999px;
  font-size: 13px;
  z-index: 2000;
  box-shadow: 0 8px 24px rgba(15, 23, 42, 0.2);
}
.toast-bar.error {
  background: #b91c1c;
}

.state-box {
  background: #ffffff;
  border: 1px dashed #cbd5e1;
  border-radius: 12px;
  padding: 36px 16px;
  text-align: center;
  color: #64748b;
  font-size: 14px;
  display: flex;
  flex-direction: column;
  align-items: center;
  gap: 10px;
}
.state-box.error {
  color: #dc2626;
  border-color: #fecaca;
  background: #fef2f2;
}

/* 金句速览视图 */
.golden-list {
  display: flex;
  flex-direction: column;
  gap: 10px;
}
.golden-card {
  background: #fffdf7;
  border: 1px solid #fde68a;
  border-left: 4px solid #f59e0b;
  border-radius: 12px;
  overflow: hidden;
  transition: box-shadow 0.16s ease;
}
.golden-card:hover {
  box-shadow: 0 6px 16px rgba(180, 83, 9, 0.08);
}
.golden-main {
  display: flex;
  gap: 10px;
  padding: 14px 16px;
  cursor: pointer;
}
.golden-quote-mark {
  font-size: 30px;
  line-height: 1;
  color: #f59e0b;
  font-family: Georgia, serif;
  flex-shrink: 0;
  margin-top: -2px;
}
.golden-body {
  flex: 1;
  min-width: 0;
  display: flex;
  flex-direction: column;
  gap: 8px;
}
.golden-text {
  font-size: 16px;
  font-weight: 600;
  color: #1e293b;
  line-height: 1.5;
}
.golden-meta {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 6px;
  font-size: 12px;
  color: #64748b;
}
.meta-dot {
  color: #cbd5e1;
}
.expand-hint {
  margin-left: auto;
  color: #b45309;
  font-weight: 500;
}
.golden-expanded {
  border-top: 1px dashed #fde68a;
  padding: 12px 16px 14px 44px;
  background: #fffbeb;
  display: flex;
  flex-direction: column;
  gap: 8px;
}
.expanded-section {
  font-size: 12px;
  color: #92400e;
  font-weight: 600;
}
.expanded-quote {
  margin: 0;
  font-size: 14px;
  line-height: 1.65;
  color: #334155;
}
.expanded-note {
  margin: 0;
  font-size: 12px;
  color: #64748b;
}
.card-actions {
  display: flex;
  flex-wrap: wrap;
  gap: 8px;
  padding-top: 2px;
}

/* 全部语录视图 */
.session-groups {
  display: flex;
  flex-direction: column;
  gap: 18px;
}
.session-group {
  display: flex;
  flex-direction: column;
  gap: 10px;
}
.session-header {
  position: sticky;
  top: 0;
  z-index: 2;
  background: #f5f7fb;
  display: flex;
  justify-content: space-between;
  align-items: center;
  gap: 10px;
  padding: 7px 6px;
  border-bottom: 1px solid #e2e8f0;
  border-radius: 8px;
  transition: background-color 0.14s ease;
}
.session-header.is-clickable {
  cursor: pointer;
  user-select: none;
}
.session-header.is-clickable:hover {
  background: #e9eff8;
}
.session-group.is-collapsed .session-header {
  background: #ffffff;
  border: 1px solid #e2e8f0;
  padding: 10px 12px;
}
.session-group.is-collapsed .session-header:hover {
  background: #f8fafc;
  border-color: #cbd5e1;
}
.session-title-line {
  display: flex;
  align-items: center;
  flex-wrap: wrap;
  gap: 8px;
}
.session-date-badge {
  background: #1e40af;
  color: #ffffff;
  font-size: 12px;
  font-weight: 600;
  padding: 2px 8px;
  border-radius: 6px;
  font-variant-numeric: tabular-nums;
}
.session-title {
  margin: 0;
  font-size: 16px;
  font-weight: 700;
  color: #0f172a;
}
.session-type {
  font-size: 12px;
  color: #64748b;
  background: #f1f5f9;
  padding: 1px 8px;
  border-radius: 999px;
}
.session-count {
  font-size: 12px;
  color: #64748b;
  white-space: nowrap;
}

.entries-list {
  display: flex;
  flex-direction: column;
  gap: 10px;
}
.entry-card {
  background: #ffffff;
  border: 1px solid #e2e8f0;
  border-radius: 10px;
  padding: 12px 14px;
  display: flex;
  flex-direction: column;
  gap: 8px;
}
.entry-card.is-golden {
  border-color: #fcd34d;
  border-left: 4px solid #f59e0b;
  background: #fffefb;
}
.entry-head {
  display: flex;
  justify-content: space-between;
  align-items: flex-start;
  gap: 8px;
  flex-wrap: wrap;
}
.entry-meta-left {
  display: flex;
  align-items: center;
  flex-wrap: wrap;
  gap: 6px;
}
.seq-badge {
  font-size: 11px;
  font-weight: 600;
  color: #64748b;
  background: #f1f5f9;
  padding: 1px 6px;
  border-radius: 4px;
}
.speaker-badge {
  font-size: 12px;
  font-weight: 600;
  color: #1e40af;
  background: #eff6ff;
  padding: 1px 7px;
  border-radius: 4px;
}
.section-label {
  font-size: 12px;
  color: #475569;
  font-weight: 500;
}
.golden-badge {
  font-size: 11px;
  font-weight: 600;
  color: #b45309;
  background: #fef3c7;
  padding: 1px 7px;
  border-radius: 999px;
}
.entry-actions {
  display: flex;
  align-items: center;
  gap: 6px;
}
.icon-btn {
  border: 1px solid #e2e8f0;
  background: #ffffff;
  color: #94a3b8;
  width: 26px;
  height: 24px;
  border-radius: 6px;
  cursor: pointer;
  font-size: 13px;
  line-height: 1;
}
.icon-btn.active {
  color: #d97706;
  border-color: #fcd34d;
  background: #fef3c7;
}
.act-btn {
  border: 1px solid #e2e8f0;
  background: #f8fafc;
  color: #475569;
  font-size: 12px;
  padding: 2px 8px;
  border-radius: 6px;
  cursor: pointer;
}
.act-btn:hover {
  background: #eff6ff;
  border-color: #bfdbfe;
  color: #1d4ed8;
}
.act-btn.warn {
  color: #b45309;
}
.act-btn.danger:hover {
  background: #fef2f2;
  border-color: #fecaca;
  color: #dc2626;
}

.entry-golden-highlight {
  font-size: 13px;
  font-weight: 600;
  color: #92400e;
  background: #fef9c3;
  padding: 6px 10px;
  border-radius: 6px;
}
.entry-quote {
  margin: 0;
  font-size: 14px;
  line-height: 1.65;
  color: #0f172a;
}
.entry-note {
  margin: 0;
  font-size: 12px;
  color: #64748b;
}
.entry-tags {
  display: flex;
  flex-wrap: wrap;
  gap: 6px;
}
.mini-tag {
  border: none;
  font-size: 11px;
  padding: 2px 7px;
  border-radius: 999px;
}
.mini-tag.topic {
  background: #eff6ff;
  color: #1d4ed8;
}
.mini-tag.unit {
  background: #f0fdfa;
  color: #0f766e;
}
.mini-tag.clickable {
  cursor: pointer;
}

.btn.sm {
  height: 32px;
  padding: 0 12px;
  font-size: 13px;
}

/* 弹窗 */
.modal-backdrop {
  position: fixed;
  inset: 0;
  background: rgba(15, 23, 42, 0.55);
  backdrop-filter: blur(2px);
  display: flex;
  align-items: center;
  justify-content: center;
  padding: 16px;
  z-index: 1200;
}
.modal-card {
  background: #ffffff;
  border-radius: 14px;
  width: 100%;
  max-width: 620px;
  max-height: 90vh;
  display: flex;
  flex-direction: column;
  overflow: hidden;
  box-shadow: 0 20px 50px rgba(15, 23, 42, 0.25);
}
.modal-card.wide {
  max-width: 720px;
}
.modal-header {
  display: flex;
  justify-content: space-between;
  align-items: center;
  padding: 14px 18px;
  border-bottom: 1px solid #e2e8f0;
}
.modal-header h3 {
  margin: 0;
  font-size: 16px;
}
.modal-close {
  border: none;
  background: transparent;
  font-size: 18px;
  color: #64748b;
  cursor: pointer;
}
.modal-body {
  padding: 14px 18px;
  overflow-y: auto;
  display: flex;
  flex-direction: column;
  gap: 12px;
}
.modal-footer {
  padding: 12px 18px;
  border-top: 1px solid #e2e8f0;
  display: flex;
  justify-content: flex-end;
  gap: 8px;
}
.form-row {
  display: flex;
  flex-direction: column;
  gap: 6px;
}
.form-row label {
  font-size: 12px;
  font-weight: 600;
  color: #334155;
}
.form-grid-2 {
  display: grid;
  grid-template-columns: 1fr 1fr;
  gap: 10px;
}
.form-control {
  box-sizing: border-box;
  width: 100%;
  border: 1px solid #cbd5e1;
  border-radius: 8px;
  padding: 8px 10px;
  font-size: 13px;
  font-family: inherit;
  outline: none;
}
.form-control.mono {
  font-family: ui-monospace, SFMono-Regular, Menlo, Consolas, monospace;
  font-size: 12px;
}
.form-control:focus {
  border-color: #60a5fa;
  box-shadow: 0 0 0 3px rgba(37, 99, 235, 0.1);
}
.golden-form-box {
  background: #fffbeb;
  border: 1px solid #fde68a;
  border-radius: 8px;
  padding: 10px 12px;
}
.checkbox-inline {
  display: flex;
  align-items: center;
  gap: 6px;
  font-size: 13px;
  color: #334155;
  cursor: pointer;
}
.golden-input-wrap {
  display: flex;
  gap: 8px;
  align-items: center;
  margin-top: 4px;
}
.form-error {
  font-size: 12px;
  color: #dc2626;
  background: #fef2f2;
  border: 1px solid #fecaca;
  padding: 6px 10px;
  border-radius: 6px;
}
.import-toolbar {
  display: flex;
  flex-wrap: wrap;
  gap: 8px;
}
.hidden-file {
  display: none;
}
.import-preview-box {
  background: #f0fdf4;
  border: 1px solid #bbf7d0;
  border-radius: 8px;
  padding: 10px 12px;
  font-size: 12px;
  color: #166534;
  display: flex;
  flex-direction: column;
  gap: 4px;
}
.preview-title {
  font-weight: 700;
}

.session-header-right {
  display: flex;
  align-items: center;
  gap: 8px;
  flex-shrink: 0;
}
.doc-btn {
  border: 1px solid #cbd5e1;
  background: #ffffff;
  color: #475569;
  font-size: 12px;
  font-weight: 500;
  padding: 2px 9px;
  border-radius: 6px;
  cursor: pointer;
  white-space: nowrap;
}
.doc-btn:hover {
  border-color: #60a5fa;
  color: #1d4ed8;
  background: #eff6ff;
}
.doc-btn.has-doc {
  border-color: #93c5fd;
  background: #eff6ff;
  color: #1e40af;
}
.act-btn.doc-link {
  color: #1e40af;
  border-color: #bfdbfe;
  background: #eff6ff;
}

/* 会议纪要阅读器弹窗 */
.modal-card.doc-modal {
  max-width: 880px;
  height: 86vh;
}
.doc-modal-title {
  display: flex;
  align-items: center;
  gap: 8px;
  flex-wrap: wrap;
}
.doc-date-pill {
  font-size: 12px;
  font-weight: 600;
  color: #1e40af;
  background: #eff6ff;
  padding: 2px 8px;
  border-radius: 6px;
}
.doc-toolbar {
  display: flex;
  align-items: center;
  gap: 8px;
  flex-wrap: wrap;
  padding: 10px 18px;
  border-bottom: 1px solid #e2e8f0;
  background: #f8fafc;
}
.doc-search-input {
  flex: 1;
  min-width: 200px;
  height: 32px;
  border: 1px solid #cbd5e1;
  border-radius: 8px;
  padding: 0 10px;
  font-size: 13px;
  outline: none;
  background: #ffffff;
}
.doc-search-input:focus {
  border-color: #60a5fa;
  box-shadow: 0 0 0 3px rgba(37, 99, 235, 0.1);
}
.doc-match-info {
  font-size: 12px;
  color: #475569;
  white-space: nowrap;
}
.doc-edit-hint {
  flex: 1;
  font-size: 12px;
  color: #64748b;
}
.doc-body {
  flex: 1;
  min-height: 0;
  overflow-y: auto;
  padding: 16px 22px 24px;
  background: #ffffff;
}
.doc-editor {
  width: 100%;
  height: 100%;
  min-height: 380px;
  box-sizing: border-box;
  border: 1px solid #cbd5e1;
  border-radius: 8px;
  padding: 12px;
  font-size: 13px;
  line-height: 1.65;
  font-family: inherit;
  resize: none;
  outline: none;
}
.doc-reader {
  display: flex;
  flex-direction: column;
  gap: 10px;
  color: #1e293b;
}
.doc-h1 {
  margin: 0 0 4px;
  font-size: 19px;
  color: #0f172a;
}
.doc-h2 {
  margin: 14px 0 4px;
  padding-bottom: 4px;
  border-bottom: 1px solid #e2e8f0;
  font-size: 16px;
  color: #1e40af;
}
.doc-h3 {
  margin: 10px 0 2px;
  font-size: 14px;
  color: #334155;
}
.doc-quote {
  margin: 0;
  padding: 8px 12px;
  border-left: 3px solid #cbd5e1;
  background: #f8fafc;
  color: #475569;
  font-size: 13px;
  line-height: 1.6;
  border-radius: 0 6px 6px 0;
}
.doc-p {
  margin: 0;
  font-size: 14px;
  line-height: 1.75;
  color: #1e293b;
}
.doc-p.is-direction {
  font-size: 13px;
  color: #64748b;
  font-style: italic;
}
.doc-p.is-active-match {
  background: #fffbeb;
  border-radius: 4px;
  padding: 2px 4px;
}
.doc-speaker {
  color: #0f172a;
}
.doc-hl {
  background: #fef08a;
  color: #0f172a;
  padding: 0 2px;
  border-radius: 2px;
}
.doc-hl.current {
  background: #f59e0b;
  color: #ffffff;
}

@media (max-width: 640px) {
  .leader-speeches-page {
    height: auto;
    min-height: 100vh;
    overflow: visible;
  }
  .speeches-main {
    padding: 10px 10px calc(24px + env(safe-area-inset-bottom));
    gap: 8px;
  }
  .hero-card {
    padding: 10px 12px;
    gap: 8px;
  }
  .hero-top {
    align-items: center;
  }
  .hero-subtitle {
    display: none;
  }
  .hero-stats {
    gap: 6px;
  }
  .stat-pill {
    font-size: 11px;
    padding: 2px 8px;
  }
  .filter-card {
    padding: 10px 12px;
  }
  .search-primary-row {
    flex-wrap: nowrap;
  }
  .mobile-filter-toggle {
    display: inline-flex;
    align-items: center;
    flex-shrink: 0;
    height: 36px;
    white-space: nowrap;
  }
  .mobile-filter-toggle.active {
    border-color: #60a5fa;
    background: #eff6ff;
    color: #1e40af;
  }
  .desktop-only-clear {
    display: none;
  }
  .mobile-only-clear {
    display: inline-flex;
    align-items: center;
    justify-content: center;
  }
  .filter-collapsible {
    display: none;
    padding-top: 8px;
    border-top: 1px dashed #e2e8f0;
  }
  .filter-collapsible.is-open {
    display: flex;
  }
  .session-multi-picker {
    width: 100%;
    min-width: 0;
    max-width: none;
  }
  .multi-panel {
    width: 100%;
  }
  .multi-option {
    min-height: 40px;
    padding: 8px 12px;
  }
  .tag-filter-row {
    align-items: center;
  }
  .tag-label {
    padding-top: 0;
  }
  .tag-pills {
    flex: 1;
    min-width: 0;
    flex-wrap: nowrap;
    overflow-x: auto;
    -webkit-overflow-scrolling: touch;
    scrollbar-width: none;
    padding-bottom: 2px;
  }
  .tag-pills::-webkit-scrollbar {
    display: none;
  }
  .tag-pill {
    flex-shrink: 0;
    white-space: nowrap;
    padding: 5px 12px;
    font-size: 12.5px;
  }
  .results-scroll-area {
    overflow: visible;
    padding-right: 0;
  }
  .session-header {
    position: static;
    flex-direction: column;
    align-items: flex-start;
    gap: 6px;
    padding: 10px 10px;
  }
  .session-header-right {
    width: 100%;
    justify-content: space-between;
  }
  .doc-btn {
    padding: 4px 10px;
    font-size: 12px;
  }
  .entry-card {
    padding: 11px 12px;
  }
  .entry-actions {
    width: 100%;
    justify-content: flex-end;
    padding-top: 2px;
  }
  .icon-btn {
    width: 34px;
    height: 30px;
    font-size: 15px;
  }
  .act-btn {
    min-height: 30px;
    padding: 4px 10px;
    font-size: 12.5px;
  }
  .hero-title {
    font-size: 18px;
  }
  .mode-tabs {
    width: 100%;
    box-sizing: border-box;
  }
  .mode-tab {
    flex: 1;
    justify-content: center;
    padding: 8px 10px;
  }
  .filter-input,
  .filter-select,
  .filter-select.narrow {
    width: 100%;
    max-width: none;
    min-width: 0;
  }
  .modal-backdrop {
    align-items: flex-end;
    padding: 0;
  }
  .modal-card,
  .modal-card.wide,
  .modal-card.doc-modal {
    max-width: none;
    width: 100%;
    max-height: 92dvh;
    border-radius: 16px 16px 0 0;
  }
  .modal-card.doc-modal {
    height: 92dvh;
  }
  .doc-toolbar {
    padding: 8px 12px;
    gap: 6px;
  }
  .doc-search-input {
    min-width: 140px;
  }
  .doc-body {
    padding: 12px 14px calc(24px + env(safe-area-inset-bottom));
  }
  .modal-footer {
    padding-bottom: calc(12px + env(safe-area-inset-bottom));
  }
  .form-grid-2 {
    grid-template-columns: 1fr;
  }
  .golden-main {
    padding: 12px 12px;
  }
  .golden-expanded {
    padding: 10px 12px 12px;
  }
  .golden-text {
    font-size: 15px;
  }
  .golden-input-wrap {
    flex-direction: column;
    align-items: stretch;
  }
}
</style>
