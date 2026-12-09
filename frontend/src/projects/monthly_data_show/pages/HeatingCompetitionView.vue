<template>
  <div class="competition-page">
    <AppHeader />
    <main class="competition-main">
      <Breadcrumbs :items="breadcrumbItems" />

      <!-- 顶部控制条与标题 Hero -->
      <header class="topbar-hero">
        <div class="hero-left">
          <div class="title-with-badge">
            <span class="trophy-icon">🏆</span>
            <div class="title-text-group">
              <div class="title-row">
                <h2>供暖期指标竞赛专题</h2>
                <span class="season-badge">2026-2027 供暖期</span>
                <span class="stage-tag">月度考评 · 动态激励</span>
              </div>
              <p class="hero-sub">
                生产经营核心指标月度横向竞赛、分层穿透考核与激励兑现全景工作台
              </p>
            </div>
          </div>
        </div>

        <div class="hero-right">
          <!-- 考核月份选择器 -->
          <div class="month-selector-card">
            <span class="calendar-icon">📅</span>
            <div class="month-select-inner">
              <label for="month-select" class="month-label">考核月份</label>
              <select
                id="month-select"
                v-model="selectedMonth"
                class="month-select"
                @change="onMonthChange"
              >
                <option
                  v-for="opt in availableMonths"
                  :key="opt.value"
                  :value="opt.value"
                >
                  {{ opt.label }}
                </option>
              </select>
            </div>
          </div>

          <!-- 操作按钮组 -->
          <div class="hero-actions">
            <button
              type="button"
              class="btn-hero btn-secondary"
              :title="isFinalLocked ? '本月已发布定稿锁定，请先解除定稿后再重置' : '重置当前月份为初始标准基准值'"
              :disabled="isFinalLocked || isFetchingAuto || isSavingRecord || isPublishingFinal || isUnlockingFinal || isExportingExcel"
              @click="resetToDefaultData"
            >
              🔄 重置基准
            </button>
            <button
              type="button"
              class="btn-hero btn-auto-fetch"
              :title="isFinalLocked ? '本月已发布定稿锁定，请先解除定稿后再自动取数' : '从系统数据库自动提取月报计划与完成值、日报服务投诉累计量'"
              :disabled="isFinalLocked || isFetchingAuto || isSavingRecord || isPublishingFinal || isUnlockingFinal || isExportingExcel"
              @click="handleAutoFetchData"
            >
              <span v-if="isFetchingAuto">⚡ 取数中...</span>
              <span v-else>⚡ 从系统自动取数</span>
              <span v-if="!isFetchingAuto" class="fetch-badge-live">月报+日报</span>
            </button>
            <button
              v-if="canExtractXlsx"
              type="button"
              class="btn-hero btn-export"
              title="导出含考评兑现汇总、指标得分矩阵、计算过程明细的 3-Sheet Excel 汇报文件"
              :disabled="isFetchingAuto || isSavingRecord || isPublishingFinal || isUnlockingFinal || isExportingExcel"
              @click="handleExportExcel"
            >
              <span v-if="isExportingExcel">📥 导出中...</span>
              <span v-else>📥 导出竞赛报表</span>
            </button>
            <button
              v-if="!isFinalLocked"
              type="button"
              class="btn-hero btn-primary"
              title="将当前 7 家参评单位测算明细与奖金暂存保存到数据库（状态：saved）"
              :disabled="isFetchingAuto || isSavingRecord || isPublishingFinal || isUnlockingFinal || isExportingExcel"
              @click="handleSaveRecord"
            >
              <span v-if="isSavingRecord">💾 保存中...</span>
              <span v-else>💾 保存至系统数据库</span>
            </button>
            <button
              v-if="!isFinalLocked"
              type="button"
              class="btn-hero btn-publish"
              title="保存当前全套数据并正式定稿锁定（状态：final），锁定后不可再修改；如需编辑须先解除定稿"
              :disabled="isFetchingAuto || isSavingRecord || isPublishingFinal || isUnlockingFinal || isExportingExcel"
              @click="handlePublishFinal"
            >
              <span v-if="isPublishingFinal">📢 发布中...</span>
              <span v-else>📢 发布结果</span>
            </button>
            <button
              v-else
              type="button"
              class="btn-hero btn-unlock"
              title="解除当前月份的正式定稿锁定，退回暂存状态（saved）并恢复可编辑"
              :disabled="isUnlockingFinal || isExportingExcel"
              @click="handleUnlockFinal"
            >
              <span v-if="isUnlockingFinal">🔓 解除中...</span>
              <span v-else>🔓 解除定稿</span>
            </button>
          </div>
        </div>
      </header>

      <!-- 数据状态提示条 -->
      <div v-if="recordStatusNote" class="status-ribbon-bar" :class="{ 'is-final': recordStatus === 'final' }">
        <div class="status-ribbon-inner">
          <span class="status-dot" :class="recordStatusClass">●</span>
          <span v-if="recordStatus === 'final'" class="ribbon-state-badge badge-final">FINAL · 已定稿锁定</span>
          <span v-else-if="recordStatus === 'saved'" class="ribbon-state-badge badge-saved">SAVED · 已保存</span>
          <span class="status-text">{{ recordStatusNote }}</span>
        </div>
        <div v-if="isFinalLocked" class="status-ribbon-lock">
          <span>🔒 本月数据已锁定只读（含额外嘉奖与台账）</span>
          <button
            type="button"
            class="btn-ribbon-unlock"
            :disabled="isUnlockingFinal"
            @click="handleUnlockFinal"
          >
            {{ isUnlockingFinal ? '解除中...' : '🔓 解除定稿恢复编辑' }}
          </button>
        </div>
      </div>

      <!-- 主导航标签页切换 -->
      <nav class="competition-tabs" aria-label="指标竞赛模块切换">
        <button
          type="button"
          :class="['tab-btn', { active: activeTab === 'rules' }]"
          @click="activeTab = 'rules'"
        >
          <span class="tab-icon">📋</span>
          <span class="tab-title">指标竞赛规则与方案全景</span>
        </button>
        <button
          type="button"
          :class="['tab-btn', { active: activeTab === 'season_records' }]"
          @click="openSeasonRecordsTab"
        >
          <span class="tab-icon">📜</span>
          <span class="tab-title">供暖期兑现记录</span>
        </button>
        <button
          type="button"
          :class="['tab-btn', 'tab-btn-important', { active: activeTab === 'calculation' }]"
          @click="activeTab = 'calculation'"
        >
          <span class="tab-icon">📊</span>
          <span class="tab-title">指标评分测算台</span>
        </button>
        <button
          type="button"
          :class="['tab-btn', { active: activeTab === 'safety_ledger' }]"
          @click="activeTab = 'safety_ledger'"
        >
          <span class="tab-icon">🛡️</span>
          <span class="tab-title">安全考核台账</span>
          <span v-if="totalSafetyRecordCount > 0" class="tab-safety-chip">{{ totalSafetyRecordCount }} 项</span>
        </button>
        <button
          type="button"
          :class="['tab-btn', { active: activeTab === 'complaints' }]"
          @click="activeTab = 'complaints'"
        >
          <span class="tab-icon">📢</span>
          <span class="tab-title">投诉率排名</span>
        </button>
        <button
          type="button"
          :class="['tab-btn', { active: activeTab === 'extra_rewards' }]"
          @click="activeTab = 'extra_rewards'"
        >
          <span class="tab-icon">🏅</span>
          <span class="tab-title">额外嘉奖</span>
        </button>
        <button
          type="button"
          :class="['tab-btn', { active: activeTab === 'overview' }]"
          @click="activeTab = 'overview'"
        >
          <span class="tab-icon">🏆</span>
          <span class="tab-title">结果总览</span>
          <span class="tab-amount-chip">拟兑现 ¥{{ Math.round(totalSimulatedReward).toLocaleString() }}</span>
        </button>
      </nav>

      <!-- ================= 标签页 1：指标竞赛规则 ================= -->
      <section v-if="activeTab === 'rules'" class="tab-content rules-section">
        <!-- 核心机制与组织原则 -->
        <div class="rules-overview-grid">
          <div class="rule-card highlight-card">
            <div class="card-title-bar">
              <span class="card-icon blue-icon">🎯</span>
              <div class="card-title-wrap">
                <h3>竞赛目标与工作原则</h3>
                <span class="card-subtitle">集团冬供核心考核导向</span>
              </div>
            </div>
            <ul class="rule-list">
              <li>
                <strong class="text-blue">核心目标</strong>：提升供暖期生产经营质量，加强生产能耗与供热服务核心指标全周期穿透管控，充分激发一线运维队伍的主动性与创造力。
              </li>
              <li>
                <strong class="text-blue">工作原则</strong>：坚持“奖优评先、激励为主”；专项奖励<strong>不占用竞赛单位工资总额</strong>，设立专项总奖金池，定向向生产一线和关键岗位倾斜。
              </li>
              <li>
                <strong class="text-blue">考评周期</strong>：2026年11月1日至2027年4月5日（11月~3月按月考评兑现，4月并入供暖期末综合总考评）。
              </li>
              <li>
                <strong class="text-blue">考评机构</strong>：成立冬供指标竞赛领导小组（组长：兰良生），考评办公室设在经济运行部，负责日常测算与复核。
              </li>
            </ul>
          </div>

          <div class="rule-card warning-card">
            <div class="card-title-bar">
              <span class="card-icon red-icon">🚨</span>
              <div class="card-title-wrap">
                <h3>红线一票否决与资格限制</h3>
                <span class="card-subtitle text-danger">出现下列情形取消当月兑现资格</span>
              </div>
            </div>
            <ul class="rule-list redline-list">
              <li>
                <span class="tag-red">末位淘汰</span>
                <span>当月竞赛考核总得分<strong>排在最后一名且得分低于 85 分</strong>，直接取消当月奖励兑现资格（奖金归零）。</span>
              </li>
              <li>
                <span class="tag-red">投诉黑榜</span>
                <span>民生供热服务投诉率若<strong>进入周度或月度黑榜</strong>，实行一票否决，取消当月考评资格不予兑现。</span>
              </li>
              <li>
                <span class="tag-red">重大事故</span>
                <span>生产运行中若发生<strong>较大及以上安全环保事故</strong>，实行一票否决，取消当月考评奖励兑现资格。</span>
              </li>
              <li>
                <span class="tag-gray">廉洁纪律</span>
                <span>竞赛奖励资金必须严格用于内部二次分配，全面面向一线人员，<strong>严禁私自截留、私设小金库或搞平均主义大锅饭</strong>。</span>
              </li>
            </ul>
          </div>
        </div>

        <!-- 7家参评单位月度奖励基数 -->
        <div class="content-block">
          <div class="block-header">
            <div class="bh-left">
              <h4>💰 各单位月度竞赛奖励基数（月度总额度 280,000 元）</h4>
              <span class="bh-sub">依据业务体量、保供面积、机炉规模与人员配比科学核定基数</span>
            </div>
            <span class="calc-formula">兑现公式：月度奖励 = 奖励基数 × 考核综合得分%</span>
          </div>

          <div class="base-reward-grid">
            <div
              v-for="unit in unitBaseRewardList"
              :key="unit.code"
              class="base-reward-card"
            >
              <div class="brc-top">
                <span class="unit-share-pill">{{ ((unit.baseAmount / 280000) * 100).toFixed(1) }}% 份额</span>
              </div>
              <div class="unit-name">{{ unit.name }}</div>
              <div class="reward-amount-box">
                <span class="currency">¥</span>
                <span class="reward-amount">{{ unit.baseAmount.toLocaleString() }}</span>
                <span class="amount-unit">元/月</span>
              </div>
              <div class="progress-bar-wrap">
                <div
                  class="progress-bar-fill"
                  :style="{ width: `${(unit.baseAmount / 70000) * 100}%` }"
                ></div>
              </div>
            </div>
          </div>
          <p class="section-hint">
            * 提示：研究院、能源工程公司、售电公司申报管理创新专项激励，不计入生产月度指标打分，由集团另行组织专项表彰。
          </p>
        </div>

        <!-- 各单位指标与分值分布对照表 -->
        <div class="content-block">
          <div class="block-header">
            <div class="bh-left">
              <h4>📐 各单位月度竞赛指标与分值分布对照表（满分 100 分）</h4>
              <span class="bh-sub">7 家单位分层分类指标设置矩阵一览</span>
            </div>
          </div>
          <div class="table-responsive">
            <table class="matrix-table modern-table">
              <thead>
                <tr class="thead-row-1">
                  <th rowspan="2" class="th-cat">指标类别</th>
                  <th colspan="2" class="th-unit-group">北海热电厂</th>
                  <th colspan="2" class="th-unit-group">香海热电厂</th>
                  <th colspan="2" class="th-unit-group">供热公司</th>
                  <th colspan="2" class="th-unit-group">金州热电</th>
                  <th colspan="2" class="th-unit-group">北方热电</th>
                  <th colspan="2" class="th-unit-group">金普公司</th>
                  <th colspan="2" class="th-unit-group">庄河环海</th>
                </tr>
                <tr class="thead-row-2">
                  <th>项目</th><th>分值</th>
                  <th>项目</th><th>分值</th>
                  <th>项目</th><th>分值</th>
                  <th>项目</th><th>分值</th>
                  <th>项目</th><th>分值</th>
                  <th>项目</th><th>分值</th>
                  <th>项目</th><th>分值</th>
                </tr>
              </thead>
              <tbody>
                <!-- 运营指标行 -->
                <tr>
                  <td rowspan="6" class="td-category td-cat-ops">运营指标</td>
                  <td>耗标煤总量</td><td class="font-bold">30</td>
                  <td>耗标煤总量</td><td class="font-bold">30</td>
                  <td>主城区耗标煤总量</td><td class="font-bold">15</td>
                  <td>耗标煤总量</td><td class="font-bold">30</td>
                  <td>耗标煤总量</td><td class="font-bold">30</td>
                  <td>耗标煤总量</td><td class="font-bold">30</td>
                  <td class="td-highlight">外购热量</td><td class="font-bold td-highlight">30</td>
                </tr>
                <tr>
                  <td>厂内水耗量</td><td class="font-bold">10</td>
                  <td>厂内水耗量</td><td class="font-bold">10</td>
                  <td>供暖热单耗</td><td class="font-bold">15</td>
                  <td>供暖电单耗</td><td class="font-bold">10</td>
                  <td>供暖电单耗</td><td class="font-bold">10</td>
                  <td>供暖电单耗</td><td class="font-bold">10</td>
                  <td>供暖电单耗</td><td class="font-bold">10</td>
                </tr>
                <tr>
                  <td>现货电价</td><td class="font-bold">20</td>
                  <td>现货电价</td><td class="font-bold">20</td>
                  <td>供暖电单耗</td><td class="font-bold">10</td>
                  <td>供暖水单耗</td><td class="font-bold">20</td>
                  <td>供暖水单耗</td><td class="font-bold">20</td>
                  <td>供暖水单耗</td><td class="font-bold">20</td>
                  <td>供暖水单耗</td><td class="font-bold">20</td>
                </tr>
                <tr>
                  <td>全厂热效率</td><td class="font-bold">20</td>
                  <td>全厂热效率</td><td class="font-bold">20</td>
                  <td>供暖水单耗</td><td class="font-bold">20</td>
                  <td>服务投诉率</td><td class="font-bold">20</td>
                  <td>服务投诉率</td><td class="font-bold">20</td>
                  <td>服务投诉率</td><td class="font-bold">20</td>
                  <td>服务投诉率</td><td class="font-bold">20</td>
                </tr>
                <tr>
                  <td>非计划停机停炉</td><td class="font-bold">10</td>
                  <td>非计划停机停炉</td><td class="font-bold">10</td>
                  <td>服务投诉率</td><td class="font-bold">20</td>
                  <td>停供断管率</td><td class="font-bold">10</td>
                  <td>停供断管率</td><td class="font-bold">10</td>
                  <td>停供断管率</td><td class="font-bold">10</td>
                  <td>停供断管率</td><td class="font-bold">10</td>
                </tr>
                <tr>
                  <td class="td-empty" colspan="2">-</td>
                  <td class="td-empty" colspan="2">-</td>
                  <td>停供断管率</td><td class="font-bold">10</td>
                  <td class="td-empty" colspan="2">-</td>
                  <td class="td-empty" colspan="2">-</td>
                  <td class="td-empty" colspan="2">-</td>
                  <td class="td-empty" colspan="2">-</td>
                </tr>
                <!-- 管理指标行 -->
                <tr class="tr-mgmt">
                  <td rowspan="2" class="td-category td-cat-mgmt">管理指标</td>
                  <td>安全文明生产</td><td class="font-bold text-purple">10</td>
                  <td>安全文明生产</td><td class="font-bold text-purple">10</td>
                  <td>安全文明生产</td><td class="font-bold text-purple">10</td>
                  <td>安全文明生产</td><td class="font-bold text-purple">10</td>
                  <td>安全文明生产</td><td class="font-bold text-purple">10</td>
                  <td>安全文明生产</td><td class="font-bold text-purple">10</td>
                  <td>安全文明生产</td><td class="font-bold text-purple">10</td>
                </tr>
                <tr class="tr-mgmt">
                  <td>安全环保事故</td><td class="text-danger font-bold">否决/扣分</td>
                  <td>安全环保事故</td><td class="text-danger font-bold">否决/扣分</td>
                  <td>安全环保事故</td><td class="text-danger font-bold">否决/扣分</td>
                  <td>安全环保事故</td><td class="text-danger font-bold">否决/扣分</td>
                  <td>安全环保事故</td><td class="text-danger font-bold">否决/扣分</td>
                  <td>安全环保事故</td><td class="text-danger font-bold">否决/扣分</td>
                  <td>安全环保事故</td><td class="text-danger font-bold">否决/扣分</td>
                </tr>
              </tbody>
              <tfoot>
                <tr class="tfoot-sum-row">
                  <th class="th-total">满分总计</th>
                  <th colspan="2">100 分</th>
                  <th colspan="2">100 分</th>
                  <th colspan="2">100 分</th>
                  <th colspan="2">100 分</th>
                  <th colspan="2">100 分</th>
                  <th colspan="2">100 分</th>
                  <th colspan="2">100 分</th>
                </tr>
              </tfoot>
            </table>
          </div>
        </div>

        <!-- 详细计分规则清单（三组分类） -->
        <div class="content-block">
          <div class="block-header">
            <div class="bh-left">
              <h4>📖 各指标计分算法与实施细则（9 大核心维度）</h4>
              <span class="bh-sub">依据集团竞赛方案正文公式统一封装</span>
            </div>
          </div>

          <div class="rules-category-section">
            <h5 class="rc-title text-blue">⚡ 一、生产能耗与电力效益指标</h5>
            <div class="rules-detail-grid">
              <div class="detail-rule-card">
                <div class="drc-head">
                  <span class="drc-badge badge-blue">能耗控制</span>
                  <h5>耗标煤总量 / 外购热量 / 供暖热单耗</h5>
                </div>
                <div class="drc-formula">完成率 = 1 + (目标值 - 完成值) / 目标值</div>
                <p class="drc-desc">
                  完成率 100% 得满分。超出或降低 1 个百分点加减 1 分（不足 1% 按比例计算）。不计负分，<strong>得分上限 120%</strong>。<br />
                  <em>* 特别约定：供热公司主城区耗标煤总量、供暖热单耗超出/降低 1 个百分点按 0.5 分加减。</em>
                </p>
              </div>

              <div class="detail-rule-card">
                <div class="drc-head">
                  <span class="drc-badge badge-blue">单耗水耗</span>
                  <h5>厂内水耗量 / 供暖电单耗 / 供暖水单耗</h5>
                </div>
                <div class="drc-formula">得分 = [1 + (目标值 - 完成值) / 目标值] × 权重分</div>
                <p class="drc-desc">
                  与月度生产计划目标比较，按完成率乘对应权重分值得出。不计负分，<strong>得分上限 120%</strong>。
                </p>
              </div>

              <div class="detail-rule-card">
                <div class="drc-head">
                  <span class="drc-badge badge-green">电力效益</span>
                  <h5>现货电价（20分）</h5>
                </div>
                <div class="drc-formula">完成率 = 每月平均现货电价 / (辽宁统一结算点均价 × 1.05)</div>
                <p class="drc-desc">
                  完成率 100% 得 20 分。超出或降低 3 个百分点加减 1 分（不足 3% 按比例加减）。不计负分，<strong>得分上限 120%（24分）</strong>。由售电公司提供基准值。
                </p>
              </div>

              <div class="detail-rule-card">
                <div class="drc-head">
                  <span class="drc-badge badge-green">综合能效</span>
                  <h5>全厂热效率（20分）</h5>
                </div>
                <div class="drc-formula">完成率 = 1 + (完成值 - 目标值) / 目标值</div>
                <p class="drc-desc">
                  完成率 100% 得 20 分。超出或降低 1 个百分点加减 2 分（不足 1% 按比例加减）。不计负分，<strong>得分上限 110%（22分）</strong>。
                </p>
              </div>
            </div>
          </div>

          <div class="rules-category-section">
            <h5 class="rc-title text-orange">🏢 二、供热运营与服务民生指标</h5>
            <div class="rules-detail-grid">
              <div class="detail-rule-card">
                <div class="drc-head">
                  <span class="drc-badge badge-orange">服务民生</span>
                  <h5>服务投诉率（20分）</h5>
                </div>
                <div class="drc-formula">万 m² 省市民心网投诉件数量，横向排名赋分</div>
                <p class="drc-desc">
                  第 1 名得 20 分，排名每下降 1 名扣 2 分。<br />
                  进入周/月红榜在排名基础分上<strong>额外加 5 分</strong>；若<strong>进入周/月黑榜，投诉率仍按排名基础分计入总分，但一票否决取消当月奖金兑现资格</strong>（在“投诉率排名”页统一认定）。
                </p>
              </div>

              <div class="detail-rule-card">
                <div class="drc-head">
                  <span class="drc-badge badge-orange">稽查停供</span>
                  <h5>停供断管率（10分）</h5>
                </div>
                <div class="drc-formula">分户停供断管抽检率 100% 得满分 10 分</div>
                <p class="drc-desc">
                  月度检查断管率，每低 1 个百分点扣 1 分（不足 1% 按比例计分），不计负分。<strong>断管率低于 95% 时，该项直接得 0 分</strong>。
                </p>
              </div>
            </div>
          </div>

          <div class="rules-category-section">
            <h5 class="rc-title text-purple">🛡️ 三、运行安全与现场文明规范</h5>
            <div class="rules-detail-grid">
              <div class="detail-rule-card">
                <div class="drc-head">
                  <span class="drc-badge badge-purple">安全运行</span>
                  <h5>非计划停机停炉（10分）</h5>
                </div>
                <div class="drc-formula">基准目标 0 次/月（得满分 10 分），由“安全考核台账”联动</div>
                <p class="drc-desc">
                  热源厂主设备发生一次非计划停运扣 5 分，发生两次及以上扣完 10 分为止，不计负分；在“安全考核台账”逐次登记后自动同步测算台。
                </p>
              </div>

              <div class="detail-rule-card">
                <div class="drc-head">
                  <span class="drc-badge badge-purple">现场规范</span>
                  <h5>安全文明生产（10分 · 台账扣减）</h5>
                </div>
                <div class="drc-formula">基准 10 分，在“安全考核台账”逐条登记问题，每条扣 1 分（最低 0 分）</div>
                <p class="drc-desc">
                  定置管理、两票三制、班组台账、“三违行为”等现场检查发现问题在“安全考核台账”逐项记录，系统自动汇总扣分并联动计入实际得分。
                </p>
              </div>

              <div class="detail-rule-card">
                <div class="drc-head">
                  <span class="drc-badge badge-red">安全底线</span>
                  <h5>安全环保事故（扣分 / 一票否决）</h5>
                </div>
                <div class="drc-formula">一般事故每起扣 10 分；较大及以上事故一票否决</div>
                <p class="drc-desc">
                  在“安全考核台账”登记后自动联动红线核查状态。发生较大及以上安全环保事故，取消当月奖金兑现资格；当月调查未定性的以认定月份补扣。
                </p>
              </div>
            </div>
          </div>
        </div>
      </section>

      <!-- ================= 标签页 2：评分测算工作台（按默认顺序展示各单位 · 不排名） ================= -->
      <section v-else-if="activeTab === 'calculation'" class="tab-content calculation-section">
        <!-- 统计核心卡片流 KPI -->
        <div class="calc-kpi-grid">
          <div class="calc-kpi-card kpi-month">
            <div class="kpi-icon">📅</div>
            <div class="kpi-content">
              <div class="kpi-label">考核测算月份</div>
              <div class="kpi-val text-brand">{{ selectedMonthLabel }}</div>
              <div class="kpi-sub">供暖期月度经营考评</div>
            </div>
          </div>

          <div class="calc-kpi-card kpi-units">
            <div class="kpi-icon">🏢</div>
            <div class="kpi-content">
              <div class="kpi-label">参评单位总数</div>
              <div class="kpi-val font-mono">7 <span class="unit-text">家</span></div>
              <div class="kpi-sub">热电厂 2 家 · 供热/分厂 5 家</div>
            </div>
          </div>

          <div class="calc-kpi-card kpi-budget">
            <div class="kpi-icon">💰</div>
            <div class="kpi-content">
              <div class="kpi-label">月度总奖金池基数</div>
              <div class="kpi-val text-blue font-mono">¥280,000</div>
              <div class="kpi-sub">固定专项预算池</div>
            </div>
          </div>

          <div class="calc-kpi-card kpi-reward">
            <div class="kpi-icon">🎁</div>
            <div class="kpi-content">
              <div class="kpi-label">当前拟兑现奖金总额</div>
              <div class="kpi-val text-green font-mono">¥{{ Math.round(totalSimulatedReward).toLocaleString() }}</div>
              <div class="kpi-progress-bar">
                <div
                  class="kpi-bar-fill"
                  :style="{ width: `${Math.min(100, (totalSimulatedReward / 280000) * 100)}%` }"
                ></div>
              </div>
              <div class="kpi-sub">
                <template v-if="totalExtraReward !== 0">
                  竞赛 ¥{{ Math.round(totalBaseReward).toLocaleString() }} + 嘉奖 ¥{{ Math.round(totalExtraReward).toLocaleString() }}<template v-if="extraRewardPendingCount > 0">（含待批）</template>
                </template>
                <template v-else>
                  全网兑现率 {{ ((totalSimulatedReward / 280000) * 100).toFixed(1) }}%
                </template>
              </div>
            </div>
          </div>

          <div class="calc-kpi-card kpi-status">
            <div class="kpi-icon" :class="disqualifiedCount > 0 ? 'red-icon' : 'green-icon'">
              {{ disqualifiedCount > 0 ? '⚠️' : '🛡️' }}
            </div>
            <div class="kpi-content">
              <div class="kpi-label">红线资格核查</div>
              <div :class="['kpi-val font-mono', disqualifiedCount > 0 ? 'text-red' : 'text-green']">
                {{ disqualifiedCount > 0 ? `${disqualifiedCount} 家取消` : '全员合格' }}
              </div>
              <div class="kpi-sub">{{ disqualifiedCount > 0 ? '末位<85分 / 事故 / 黑榜' : '无一票否决单位' }}</div>
            </div>
          </div>
        </div>

        <!-- 快速跳转锚点导航栏与批量展开收起工具条（按默认顺序展示） -->
        <div class="units-nav-toolbar">
          <div class="unt-left">
            <span class="unt-title">🧭 快速定位单位：</span>
            <div class="unt-pills">
              <button
                v-for="(unit, uIdx) in unitsData"
                :key="`jump-${unit.code}`"
                type="button"
                class="unt-pill-btn"
                @click="scrollToUnit(unit.code)"
              >
                <span class="unt-rank-num">{{ uIdx + 1 }}.</span>
                <span class="unt-name">{{ unit.name }}</span>
              </button>
            </div>
          </div>
          <div class="unt-right">
            <label
              class="toggle-source-opt toggle-switch-opt"
              :class="{ 'is-active': showSamePeriodActual }"
              :title="showSamePeriodActual ? '点击隐藏上年同期完成值列' : '默认关闭；打开后在“实际完成值”旁显示上年同期完成值'"
            >
              <input type="checkbox" v-model="showSamePeriodActual" class="toggle-switch-input" />
              <span class="toggle-switch-track" aria-hidden="true">
                <span class="toggle-switch-thumb"></span>
              </span>
              <span>显示同期完成值</span>
              <span v-if="showSamePeriodActual && isLoadingSamePeriod" class="toggle-loading-hint">加载中...</span>
            </label>
            <label class="toggle-source-opt" title="显示或隐藏各指标的数据取数来源">
              <input type="checkbox" v-model="showSourceTags" />
              <span>显示取数来源</span>
            </label>
            <button type="button" class="btn-tool-mini" @click="expandAllUnits">全部展开</button>
            <button type="button" class="btn-tool-mini" @click="collapseAllUnits">全部折叠</button>
          </div>
        </div>

        <!-- 7 家参评单位垂直卡片（从上到下按默认顺序逐一分列 · 无排名） -->
        <div class="vertical-units-container">
          <div
            v-for="(unit, unitIdx) in unitsData"
            :key="unit.code"
            :id="`unit-card-${unit.code}`"
            class="unit-vertical-card content-block"
            :class="{ 'card-collapsed': !unitExpandedMap[unit.code], 'card-disqualified': !unit.eligible }"
          >
            <!-- 头部摘要栏（点击可折叠/展开 · 按默认顺序不参与排名） -->
            <div class="uvc-header" @click="toggleUnitExpand(unit.code)">
              <div class="uvc-header-left">
                <span class="uvc-seq-badge">#{{ unitIdx + 1 }}</span>
                <h3 class="uvc-title">{{ unit.name }}</h3>
                <span class="uvc-count-tag">{{ getOperationalIndicators(unit).length + 2 }} 项考评指标</span>
              </div>

              <div class="uvc-header-right" @click.stop>
                <div class="uvc-stat-pill">
                  <span class="usp-label">月度基数</span>
                  <span class="usp-val font-mono">¥{{ (unit.baseAmount ?? 0).toLocaleString() }}</span>
                </div>

                <div class="uvc-stat-pill uvc-score-pill">
                  <span class="usp-label">综合得分</span>
                  <span
                    class="usp-val font-mono font-bold"
                    :class="(unit.score ?? 0) >= 100 ? 'text-green' : (unit.score ?? 0) >= 85 ? 'text-blue' : 'text-red'"
                  >
                    {{ (unit.score ?? 0).toFixed(2) }} 分
                  </span>
                </div>

                <div class="uvc-stat-pill uvc-status-pill">
                  <span v-if="unit.eligible && (unit.pendingCount || 0) === 0" class="status-badge status-ok">✓ 资格有效</span>
                  <span v-else-if="unit.eligible && (unit.pendingCount || 0) > 0" class="status-badge status-pending">
                    ⏳ 待月报({{ unit.pendingCount }}项)
                  </span>
                  <span v-else class="status-badge status-fail" :title="unit.disqualifyReason">
                    ✕ {{ unit.disqualifyReason }}
                  </span>
                </div>

                <div class="uvc-stat-pill uvc-reward-pill">
                  <span class="usp-label">拟兑现奖金</span>
                  <span
                    class="usp-reward-val font-mono font-bold"
                    :class="unit.eligible || (unit.extraRewardTotal || 0) > 0 ? 'text-green' : 'text-muted strike'"
                  >
                    ¥{{ Math.round(unit.calculatedReward || 0).toLocaleString() }}
                  </span>
                  <span v-if="unit.extraRewardTotal" class="usp-extra-hint font-mono">
                    含嘉奖 {{ unit.extraRewardTotal >= 0 ? '+' : '' }}¥{{ Math.round(unit.extraRewardTotal).toLocaleString() }}<template v-if="getUnitPendingExtraCount(unit) > 0">（待批准）</template>
                  </span>
                </div>

                <button
                  type="button"
                  class="btn-toggle-expand"
                  :title="unitExpandedMap[unit.code] ? '收起该单位' : '展开该单位'"
                  @click="toggleUnitExpand(unit.code)"
                >
                  <span class="toggle-text">{{ unitExpandedMap[unit.code] ? '收起' : '展开' }}</span>
                  <span class="toggle-arrow" :class="{ rotated: !unitExpandedMap[unit.code] }">▼</span>
                </button>
              </div>
            </div>

            <!-- 卡片主体内容（展开时显示） -->
            <div v-show="unitExpandedMap[unit.code]" class="uvc-body">
              <!-- 1. 运营指标打分表 -->
              <div class="uvc-sub-section">
                <div class="sub-section-title">
                  <div class="sst-left">
                    <span class="sst-icon">⚡</span>
                    <span class="sst-name">生产能耗与运营指标（权重合计 {{ getOperationalIndicators(unit).reduce((s, i) => s + (i.weight || 0), 0) }} 分）</span>
                  </div>
                  <div class="sst-hint-group">
                    <span class="sst-hint">悬停计划值、实际完成值或测算得分可浮现“修改”按钮（支持填写理由与随时还原；台账及投诉率指标请前往对应专项页维护）</span>
                    <span class="sst-manual-legend" title="通过“修改”按钮修正的计划值、完成值或得分将高亮着色，二次自动取数时自动保留">
                      <span class="manual-swatch"></span>
                      <span>琥珀色着色 = 已人工修正（可随时还原）</span>
                    </span>
                  </div>
                </div>

                <div class="table-responsive">
                  <table class="unit-ind-table modern-table">
                    <thead>
                      <tr>
                        <th class="th-num">序号</th>
                        <th class="th-ind-name">考核指标</th>
                        <th class="th-weight">权重分</th>
                        <th class="th-target">计划值</th>
                        <th class="th-actual">实际完成值</th>
                        <th v-if="showSamePeriodActual" class="th-yoy-actual">同期完成值</th>
                        <th class="th-unit">单位</th>
                        <th class="th-rate">达成率</th>
                        <th class="th-rule">计分规则</th>
                        <th class="th-score">测算得分</th>
                      </tr>
                    </thead>
                    <tbody>
                      <tr
                        v-for="(ind, indIdx) in getOperationalIndicators(unit)"
                        :key="`${unit.code}-ind-${indIdx}`"
                        :class="{ 'row-manual-actual': ind.isManualActual || ind.isManualTarget || ind.isManualScore }"
                      >
                        <td class="text-center font-mono">{{ indIdx + 1 }}</td>
                        <td>
                          <div class="ind-name-box">
                            <span class="ind-main-name font-bold">{{ ind.name }}</span>
                            <div class="ind-tag-row" v-if="showSourceTags">
                              <span class="ind-source-tag">{{ ind.sourceLabel }}</span>
                            </div>
                          </div>
                        </td>
                        <td class="text-center font-mono font-bold">{{ ind.weight }} 分</td>
                        <!-- 计划值（无上下箭头，悬浮浮现修改按钮） -->
                        <td>
                          <div
                            v-if="ind.hasTarget"
                            class="ind-display-cell ind-target-cell"
                            :class="{ 'ind-manual-cell': ind.isManualTarget, 'is-final-locked': isFinalLocked }"
                            :title="isFinalLocked ? '本月已发布定稿锁定，解除定稿后可修改' : (ind.isManualTarget ? getTargetManualTooltip(ind) : '点击或悬停右侧“修改”按钮修正计划值')"
                            @click="openIndicatorEditModal(unit, ind, 'target')"
                          >
                            <span
                              class="ind-val-text target-input font-mono"
                              :class="{ 'is-empty': isBlankMetric(ind.targetValue) }"
                            >
                              {{ isBlankMetric(ind.targetValue) ? '待设置' : formatMetricValue(ind.targetValue, ind) }}
                            </span>
                            <div v-if="!isFinalLocked" class="ind-hover-actions">
                              <button
                                type="button"
                                class="btn-float-edit"
                                @click.stop="openIndicatorEditModal(unit, ind, 'target')"
                              >修改</button>
                              <button
                                v-if="ind.isManualTarget"
                                type="button"
                                class="manual-reset-btn"
                                :title="getTargetRestoreTooltip(ind)"
                                @click.stop="restoreIndicatorField(ind, 'target')"
                              >↺</button>
                            </div>
                          </div>
                          <div v-else class="ind-fixed-target-box" :class="{ 'fixed-target-right': ind.calcType === 'shutdown' }">
                            <span class="ind-fixed-val font-mono">{{ ind.calcType === 'shutdown' ? '0' : '-' }}</span>
                            <span v-if="ind.calcType === 'complaint_rank'" class="ind-fixed-tag">横向排名</span>
                          </div>
                        </td>
                        <!-- 实际完成值（非停由安全考核台账只读联动、投诉率由投诉率排名页只读联动，其余悬浮浮现修改按钮） -->
                        <td>
                          <div
                            v-if="ind.calcType === 'shutdown'"
                            class="ind-locked-ledger-cell"
                            title="非计划停炉停机由“安全考核台账”自动统计，不允许在此直接修改"
                          >
                            <span class="locked-val font-mono font-bold">{{ Number(ind.actualValue || 0) }} 次</span>
                            <button
                              type="button"
                              class="btn-goto-ledger"
                              @click="goToSafetyLedger(unit.code)"
                            >台账 ✍️</button>
                          </div>
                          <div
                            v-else-if="ind.calcType === 'complaint_rank'"
                            class="ind-locked-ledger-cell ind-locked-complaint-cell"
                            :class="{ 'ind-manual-cell': ind.isManualActual }"
                            :title="ind.isManualActual ? `${getManualTooltip(ind)}；点击前往“投诉率排名”标签页修改或还原` : '服务投诉率由“投诉率排名”标签页统一核定，点击可跳转修改'"
                            @click="goToComplaintsTab"
                          >
                            <span
                              class="locked-val font-mono font-bold"
                              :class="{ 'is-empty': isBlankMetric(ind.actualValue) }"
                            >
                              {{ isBlankMetric(ind.actualValue) ? '待出数' : formatMetricValue(ind.actualValue, ind) }}
                            </span>
                            <div class="ind-hover-actions">
                              <button
                                type="button"
                                class="btn-goto-ledger btn-goto-ledger-complaint"
                                @click.stop="goToComplaintsTab"
                              >排名页 ✍️</button>
                            </div>
                          </div>
                          <div
                            v-else
                            class="ind-display-cell"
                            :class="{ 'ind-manual-cell': ind.isManualActual, 'is-final-locked': isFinalLocked }"
                            :title="isFinalLocked ? '本月已发布定稿锁定，解除定稿后可修改' : (ind.isManualActual ? getManualTooltip(ind) : '点击或悬停右侧“修改”按钮修正实际完成值')"
                            @click="openIndicatorEditModal(unit, ind, 'actual')"
                          >
                            <span
                              class="ind-val-text font-mono"
                              :class="{ 'is-empty': isBlankMetric(ind.actualValue) }"
                            >
                              {{ isBlankMetric(ind.actualValue) ? '待出数' : formatMetricValue(ind.actualValue, ind) }}
                            </span>
                            <div v-if="!isFinalLocked" class="ind-hover-actions">
                              <button
                                type="button"
                                class="btn-float-edit"
                                @click.stop="openIndicatorEditModal(unit, ind, 'actual')"
                              >修改</button>
                              <button
                                v-if="ind.isManualActual"
                                type="button"
                                class="manual-reset-btn"
                                :title="getRestoreTooltip(ind)"
                                @click.stop="restoreIndicatorField(ind, 'actual')"
                              >↺</button>
                            </div>
                          </div>
                        </td>
                        <td v-if="showSamePeriodActual" class="td-yoy-actual">
                          <div
                            class="ind-yoy-cell"
                            :title="ind.yoySource || '上年同期完成值（只读参考）'"
                          >
                            <span
                              v-if="!isBlankMetric(ind.yoyActualValue)"
                              class="ind-yoy-val font-mono"
                            >
                              {{ formatYoyMetricValue(ind.yoyActualValue, ind) }}
                            </span>
                            <span v-else class="ind-yoy-empty font-mono">
                              {{ isLoadingSamePeriod ? '加载中...' : '-' }}
                            </span>
                          </div>
                        </td>
                        <td class="text-center text-muted font-mono">{{ ind.unit }}</td>
                        <td class="text-center font-mono font-bold text-blue">
                          {{ getIndicatorRate(ind) }}
                        </td>
                        <td class="text-muted text-xs">
                          {{ getIndicatorRuleSummary(ind, unit) }}
                        </td>
                        <td class="text-center">
                          <template v-if="ind.calcType === 'shutdown' || ind.calcType === 'complaint_rank'">
                            <span
                              v-if="ind.score === null || ind.score === undefined"
                              class="ind-score-badge score-pending font-mono"
                              :title="ind.calcType === 'complaint_rank' ? '由“投诉率排名”标签页统一核定，不允许在此直接修改' : '由“安全考核台账”自动计算，不允许在此直接修改'"
                            >
                              待出数
                            </span>
                            <span
                              v-else
                              class="ind-score-badge font-mono"
                              :class="ind.isManualScore ? 'score-manual' : ((ind.score ?? 0) >= (ind.weight ?? 0) ? 'score-win' : 'score-loss')"
                              :title="ind.calcType === 'complaint_rank' ? (ind.isManualScore ? `${getScoreManualTooltip(ind)}；如需调整请前往“投诉率排名”标签页` : '由“投诉率排名”标签页统一核定，不允许在此直接修改') : '由“安全考核台账”自动计算，不允许在此直接修改'"
                            >
                              {{ (ind.score ?? 0).toFixed(2) }} 分
                            </span>
                          </template>
                          <div
                            v-else
                            class="ind-score-cell-wrap"
                            :class="{ 'is-manual-score': ind.isManualScore, 'is-final-locked': isFinalLocked }"
                            :title="isFinalLocked ? '本月已发布定稿锁定，解除定稿后可修改' : (ind.isManualScore ? getScoreManualTooltip(ind) : '点击或悬停“修改”可直接修正得分')"
                            @click="openIndicatorEditModal(unit, ind, 'score')"
                          >
                            <span
                              v-if="ind.score === null || ind.score === undefined"
                              class="ind-score-badge score-pending font-mono"
                            >
                              待出数
                            </span>
                            <span
                              v-else
                              class="ind-score-badge font-mono"
                              :class="ind.isManualScore ? 'score-manual' : (ind.score >= (ind.weight ?? 0) ? 'score-win' : 'score-loss')"
                            >
                              {{ ind.score.toFixed(2) }} 分
                            </span>
                            <div v-if="!isFinalLocked" class="ind-hover-actions ind-score-actions">
                              <button
                                type="button"
                                class="btn-float-edit"
                                @click.stop="openIndicatorEditModal(unit, ind, 'score')"
                              >修改</button>
                              <button
                                v-if="ind.isManualScore"
                                type="button"
                                class="manual-reset-btn"
                                :title="getScoreRestoreTooltip(ind)"
                                @click.stop="restoreIndicatorField(ind, 'score')"
                              >↺</button>
                            </div>
                          </div>
                        </td>
                      </tr>
                    </tbody>
                  </table>
                </div>
              </div>

              <!-- 2. 现场管理与红线核查区（双列排布） -->
              <div class="uvc-sub-section mgmt-section">
                <div class="mgmt-grid">
                  <!-- 左侧：安全文明生产评定（由安全考核台账只读联动） -->
                  <div class="mgmt-box civic-box">
                    <div class="mgmt-box-header">
                      <div class="mbh-title">
                        <span class="mbh-badge badge-purple">台账联动</span>
                        <h4>🛡️ 安全文明生产评定（满分 10 分）</h4>
                      </div>
                      <span class="mbh-score font-mono text-purple font-bold">
                        计入得分：{{ (getCivicIndicator(unit).score ?? 10).toFixed(1) }} 分
                      </span>
                    </div>
                    <p class="mgmt-desc">
                      定置管理、两票三制、台账与三违问题在“安全考核台账”逐条记录（<strong>每条 -1 分，最低 0 分</strong>），本页只读汇总展示。
                    </p>
                    <div class="civic-input-row civic-readonly-row">
                      <span class="cir-label">台账核定得分：</span>
                      <div class="cir-input-box cir-readonly-box">
                        <span
                          v-if="getUnitSafetySummary(unit).civicCount > 0"
                          class="ledger-deduct-badge"
                          title="已由安全考核台账扣减得分"
                        >扣{{ getUnitSafetySummary(unit).civicCount }}分</span>
                        <span class="civic-readonly-score font-mono">
                          {{ (getCivicIndicator(unit).score ?? 10).toFixed(1) }}
                        </span>
                        <span class="cir-unit">分</span>
                      </div>
                      <span class="cir-hint">
                        （已登记 {{ getUnitSafetySummary(unit).civicCount }} 条问题，合计扣 {{ getUnitSafetySummary(unit).civicCount }} 分）
                      </span>
                      <button
                        type="button"
                        class="btn-goto-ledger-pill"
                        @click="goToSafetyLedger(unit.code)"
                      >
                        前往台账维护 ✍️
                      </button>
                    </div>
                    <div
                      v-if="getUnitSafetySummary(unit).civicItems.length > 0"
                      class="civic-ledger-preview"
                    >
                      <div
                        v-for="(cItem, cIdx) in getUnitSafetySummary(unit).civicItems"
                        :key="`${unit.code}-cprev-${cIdx}`"
                        class="clp-item"
                      >
                        <span class="clp-idx font-mono">{{ cIdx + 1 }}.</span>
                        <span class="clp-desc">{{ cItem.description || '（未填写具体问题描述）' }}</span>
                        <span class="clp-deduct font-mono">-1分</span>
                      </div>
                    </div>
                  </div>

                  <!-- 右侧：安全事故与民生红线 -->
                  <div class="mgmt-box accident-box">
                    <div class="mgmt-box-header">
                      <div class="mbh-title">
                        <span class="mbh-badge badge-red">红线联动</span>
                        <h4>🚨 运行安全与民生一票否决核查</h4>
                      </div>
                      <div class="mbh-actions">
                        <button
                          type="button"
                          class="btn-goto-ledger-pill btn-goto-ledger-red"
                          @click="goToSafetyLedger(unit.code)"
                        >
                          安全台账 ✍️
                        </button>
                        <button
                          v-if="unit.indicators && unit.indicators.some((i) => i && i.calcType === 'complaint_rank')"
                          type="button"
                          class="btn-goto-ledger-pill btn-goto-ledger-orange"
                          @click="goToComplaintsTab"
                        >
                          红黑榜 ✍️
                        </button>
                      </div>
                    </div>
                    <p class="mgmt-desc">
                      安全环保事故由“安全考核台账”联动、民心网黑榜由“投诉率排名”联动（本页只读核查）：
                    </p>
                    <div class="redline-action-chips">
                      <span
                        class="redline-chip redline-readonly"
                        :class="{ active: unit.hasGeneralAccident, 'chip-warn': true }"
                        title="由安全考核台账中的“一般安全环保事故”自动联动，不可在此修改"
                      >
                        <span class="chip-dot"></span>
                        一般安全事故（-10分/起）
                      </span>
                      <span
                        class="redline-chip redline-readonly"
                        :class="{ active: unit.hasMajorAccident, 'chip-danger': true }"
                        title="由安全考核台账中的“较大及以上事故”自动联动，不可在此修改"
                      >
                        <span class="chip-dot"></span>
                        较大及以上事故（一票否决）
                      </span>

                      <template v-if="unit.indicators && unit.indicators.some((i) => i && i.calcType === 'complaint_rank')">
                        <span
                          class="redline-chip redline-readonly"
                          :class="{ active: unit.isBlackListed, 'chip-danger': true }"
                          title="由“投诉率排名”标签页统一认定，不可在此修改"
                        >
                          <span class="chip-dot"></span>
                          民心网投诉黑榜（一票否决）
                        </span>
                      </template>

                      <button
                        type="button"
                        class="redline-chip"
                        :class="{ active: unit.isManualDisqualified, 'chip-danger': true }"
                        :disabled="isFinalLocked"
                        :title="isFinalLocked ? '已定稿锁定，解除定稿后可调整' : '手动指定取消或恢复该单位当月考评奖励资格'"
                        @click="openManualDisqualifyModal(unit)"
                      >
                        <span class="chip-dot"></span>
                        {{ unit.isManualDisqualified ? '已手动取消资格（点击调整）' : '🚫 手动取消资格' }}
                      </button>
                    </div>

                    <!-- 当前状态反馈 -->
                    <div class="redline-status-callout">
                      <div
                        v-if="!unit.hasGeneralAccident && !unit.hasMajorAccident && !unit.isBlackListed && !unit.isManualDisqualified"
                        class="rsc-ok"
                      >
                        ✓ 运行安全与服务红线核查通过，无异常扣分
                      </div>
                      <div v-else class="rsc-warn">
                        <span v-if="unit.hasGeneralAccident" class="rsc-item warn">
                          ⚠️ 发生一般安全事故（{{ getUnitSafetySummary(unit).generalAccidentCount || 1 }} 起）：扣减 {{ (getUnitSafetySummary(unit).generalAccidentCount || 1) * 10 }} 分
                          <template v-if="getUnitSafetySummary(unit).generalAccidentText">（{{ getUnitSafetySummary(unit).generalAccidentText }}）</template>
                        </span>
                        <span v-if="unit.hasMajorAccident" class="rsc-item danger">
                          🚨 发生较大及以上事故：取消当月奖励资格
                          <template v-if="getUnitSafetySummary(unit).majorAccidentText">（{{ getUnitSafetySummary(unit).majorAccidentText }}）</template>
                        </span>
                        <span v-if="unit.isBlackListed" class="rsc-item danger">🚨 进入投诉通报黑榜：取消当月奖励资格</span>
                        <span v-if="unit.isManualDisqualified" class="rsc-item danger">
                          🚫 已手动指定取消当月奖励资格{{ unit.manualDisqualifyReason ? `（原因：${unit.manualDisqualifyReason}）` : '' }}
                        </span>
                      </div>
                    </div>
                  </div>
                </div>
              </div>
            </div>
          </div>
        </div>
      </section>

      <!-- ================= 标签页 2.5：安全考核台账（精简版：单头工具栏 + 录入/汇总双视图） ================= -->
      <section v-else-if="activeTab === 'safety_ledger'" class="tab-content safety-ledger-section">
        <!-- 顶部精简控制栏 -->
        <div class="content-block sl-toolbar">
          <div class="sl-toolbar-left">
            <div class="sl-title-row">
              <h4>🛡️ {{ selectedMonthLabel }} 安全考核台账</h4>
              <div class="sl-stats-inline font-mono">
                <span>安全文明 <strong>{{ safetyLedgerStats.civicCount }}</strong> 条（扣 {{ safetyLedgerStats.civicCount }} 分）</span>
                <span class="sl-sep">·</span>
                <span>非停 <strong>{{ safetyLedgerStats.shutdownCount }}</strong> 次</span>
                <span class="sl-sep">·</span>
                <span>事故：一般 <strong>{{ safetyLedgerStats.generalCount }}</strong> / 较大+ <strong>{{ safetyLedgerStats.majorCount }}</strong></span>
              </div>
            </div>
            <p class="sl-rule-line">
              口径：安全文明生产 <strong>-1分/条</strong> · 非计划停炉停机 <strong>-5分/次</strong>（仅热电厂） · 一般事故 <strong>-10分/起</strong> · 较大及以上事故 <strong>一票否决</strong>（测算台只读联动）
            </p>
          </div>
          <div class="sl-toolbar-right">
            <div class="sl-view-switch" role="tablist" aria-label="安全台账视图切换">
              <button
                type="button"
                class="sl-switch-btn"
                :class="{ active: safetyLedgerViewMode === 'entry' }"
                @click="safetyLedgerViewMode = 'entry'"
              >
                📝 台账录入
              </button>
              <button
                type="button"
                class="sl-switch-btn"
                :class="{ active: safetyLedgerViewMode === 'summary' }"
                @click="safetyLedgerViewMode = 'summary'"
              >
                📑 汇总对照表
              </button>
            </div>
          </div>
        </div>

        <!-- 视图一：简洁台账录入（单一面板内 7 家单位紧凑分段） -->
        <div v-if="safetyLedgerViewMode === 'entry'" class="content-block sl-panel">
          <div
            v-for="unit in unitsData"
            :key="`safety-${unit.code}`"
            :id="`safety-unit-card-${unit.code}`"
            class="sl-unit-block"
            :class="{ 'sl-unit-veto': unit.hasMajorAccident }"
          >
            <div class="sl-unit-head">
              <div class="sl-uh-left">
                <strong class="sl-unit-name">{{ unit.name }}</strong>
                <span v-if="getUnitSafetySummary(unit).totalRecordCount === 0" class="sl-status-text ok">
                  无扣分（安全文明 10.0 分）
                </span>
                <span v-else class="sl-status-text warn font-mono">
                  <template v-if="hasShutdownIndicator(unit) && getUnitSafetySummary(unit).shutdownCount > 0">
                    非停 {{ getUnitSafetySummary(unit).shutdownCount }} 次(-{{ getUnitSafetySummary(unit).shutdownActualDeduct }}分) ·
                  </template>
                  安全文明 {{ getUnitSafetySummary(unit).civicScore.toFixed(0) }}/10分
                  <template v-if="unit.hasGeneralAccident"> · 一般事故(-{{ getUnitSafetySummary(unit).generalAccidentCount * 10 }}分)</template>
                  <template v-if="unit.hasMajorAccident"> · <strong>一票否决</strong></template>
                </span>
              </div>
              <button
                v-if="!isFinalLocked"
                type="button"
                class="sl-btn-add"
                @click="addSafetyRecordItem(unit, 'civic')"
              >
                ＋ 新增记录
              </button>
            </div>

            <div v-if="!unit.safetyRecords || unit.safetyRecords.length === 0" class="sl-empty-line">
              暂无考核扣分或事故记录
            </div>

            <div v-else class="sl-records-wrap">
              <table class="sl-records-table">
                <tbody>
                  <tr v-for="(item, sIdx) in unit.safetyRecords" :key="`${unit.code}-sr-${sIdx}`">
                    <td class="sl-col-cat">
                      <select
                        v-model="item.category"
                        class="sl-input sl-select"
                        :disabled="isFinalLocked"
                        @change="onSafetyRecordChange"
                      >
                        <option value="civic">安全文明生产（-1分/条）</option>
                        <option v-if="hasShutdownIndicator(unit)" value="shutdown">非计划停炉停机（-5分/次）</option>
                        <option value="general_accident">一般安全环保事故（-10分）</option>
                        <option value="major_accident">较大及以上事故（一票否决）</option>
                      </select>
                    </td>
                    <td class="sl-col-desc">
                      <input
                        v-model.trim="item.description"
                        type="text"
                        class="sl-input"
                        :disabled="isFinalLocked"
                        :placeholder="getSafetyDescriptionPlaceholder(item.category)"
                        @input="onSafetyRecordChange"
                      />
                    </td>
                    <td class="sl-col-act">
                      <button
                        v-if="!isFinalLocked"
                        type="button"
                        class="sl-btn-del"
                        title="删除该条记录"
                        @click="removeSafetyRecordItem(unit, sIdx)"
                      >
                        删除
                      </button>
                      <span v-else class="text-muted text-xs">已锁定</span>
                    </td>
                  </tr>
                </tbody>
              </table>
            </div>
          </div>
        </div>

        <!-- 视图二：7 家单位横向汇总对照表（对齐安全环境部台账） -->
        <div v-else class="content-block sl-summary-panel">
          <div class="table-responsive">
            <table class="leaderboard-table modern-table safety-summary-table">
              <thead>
                <tr>
                  <th style="width: 56px;">序号</th>
                  <th style="width: 115px;">单位</th>
                  <th style="min-width: 180px;">非停</th>
                  <th style="min-width: 340px;">安全、文明生产</th>
                  <th style="min-width: 180px;">事故</th>
                  <th style="width: 120px;">扣分合计</th>
                </tr>
              </thead>
              <tbody>
                <tr v-for="(unit, idx) in unitsData" :key="`ssum-${unit.code}`">
                  <td class="text-center font-mono">{{ idx + 1 }}</td>
                  <td class="text-center font-bold">{{ unit.name }}</td>
                  <td class="safety-sum-cell">
                    <template v-if="!hasShutdownIndicator(unit)">
                      <span class="text-muted">/</span>
                    </template>
                    <template v-else-if="getUnitSafetySummary(unit).shutdownCount === 0">
                      <span class="text-muted">/</span>
                    </template>
                    <template v-else>
                      <div class="ssc-head text-red font-bold">
                        {{ getUnitSafetySummary(unit).shutdownCount }}次，-{{ getUnitSafetySummary(unit).shutdownActualDeduct }}分
                      </div>
                      <div
                        v-for="(sItem, si) in getUnitSafetySummary(unit).shutdownItems"
                        :key="`ss-sd-${unit.code}-${si}`"
                        class="ssc-line"
                      >
                        {{ si + 1 }}. {{ sItem.description || '未填原因说明' }}
                      </div>
                    </template>
                  </td>
                  <td class="safety-sum-cell">
                    <template v-if="getUnitSafetySummary(unit).civicCount === 0">
                      <span class="text-muted">/（满分 10 分）</span>
                    </template>
                    <template v-else>
                      <div
                        v-for="(cItem, ci) in getUnitSafetySummary(unit).civicItems"
                        :key="`ss-cv-${unit.code}-${ci}`"
                        class="ssc-line"
                      >
                        {{ ci + 1 }}. {{ cItem.description || '未填问题描述' }}（-1分）
                      </div>
                      <div v-if="getUnitSafetySummary(unit).civicCount > 10" class="ssc-cap-note">
                        注：累计 {{ getUnitSafetySummary(unit).civicCount }} 条，按指标满分 10 分扣完为止
                      </div>
                    </template>
                  </td>
                  <td class="safety-sum-cell">
                    <template v-if="getUnitSafetySummary(unit).generalAccidentCount === 0 && getUnitSafetySummary(unit).majorAccidentCount === 0">
                      <span class="text-muted">/</span>
                    </template>
                    <template v-else>
                      <div
                        v-for="(gItem, gi) in getUnitSafetySummary(unit).generalAccidentItems"
                        :key="`ss-ga-${unit.code}-${gi}`"
                        class="ssc-line text-amber-dark"
                      >
                        一般事故：{{ gItem.description || '未填事故说明' }}（-10分）
                      </div>
                      <div
                        v-for="(mItem, mi) in getUnitSafetySummary(unit).majorAccidentItems"
                        :key="`ss-ma-${unit.code}-${mi}`"
                        class="ssc-line text-red font-bold"
                      >
                        较大及以上事故：{{ mItem.description || '未填事故说明' }}（一票否决）
                      </div>
                    </template>
                  </td>
                  <td class="text-center font-mono font-bold">
                    <span v-if="unit.hasMajorAccident" class="text-red">
                      {{ getUnitSafetySummary(unit).totalEffectiveDeduct > 0 ? `-${getUnitSafetySummary(unit).totalEffectiveDeduct} / 否决` : '一票否决' }}
                    </span>
                    <span v-else-if="getUnitSafetySummary(unit).totalEffectiveDeduct > 0" class="text-red">
                      -{{ getUnitSafetySummary(unit).totalEffectiveDeduct }}
                    </span>
                    <span v-else class="text-green">0</span>
                  </td>
                </tr>
              </tbody>
            </table>
          </div>
        </div>
      </section>

      <!-- ================= 标签页 3：投诉率排名 ================= -->
      <section v-else-if="activeTab === 'complaints'" class="tab-content complaints-section">
        <!-- 统计核心卡片流 KPI -->
        <div class="calc-kpi-grid">
          <div class="calc-kpi-card kpi-month">
            <div class="kpi-icon">📅</div>
            <div class="kpi-content">
              <div class="kpi-label">考核测算月份</div>
              <div class="kpi-val text-brand">{{ selectedMonthLabel }}</div>
              <div class="kpi-sub">民生供热服务评价</div>
            </div>
          </div>

          <div class="calc-kpi-card kpi-units">
            <div class="kpi-icon">🏢</div>
            <div class="kpi-content">
              <div class="kpi-label">参评供热单位</div>
              <div class="kpi-val font-mono">5 <span class="unit-text">家</span></div>
              <div class="kpi-sub">直供管网单位横向比拼</div>
            </div>
          </div>

          <div class="calc-kpi-card kpi-budget">
            <div class="kpi-icon">🥇</div>
            <div class="kpi-content">
              <div class="kpi-label">全网最优投诉率</div>
              <div class="kpi-val text-green font-mono">
                {{ complaintRankingList.length > 0 ? complaintRankingList[0].actualValue.toFixed(2) : '0.00' }}
                <span class="unit-text">件/万㎡</span>
              </div>
              <div class="kpi-sub">
                {{ complaintRankingList.length > 0 ? complaintRankingList[0].unitName : '-' }}（当前位列第 1 名）
              </div>
            </div>
          </div>

          <div class="calc-kpi-card kpi-reward">
            <div class="kpi-icon">📊</div>
            <div class="kpi-content">
              <div class="kpi-label">全网平均投诉率</div>
              <div class="kpi-val text-blue font-mono">
                {{ averageComplaintRate }} <span class="unit-text">件/万㎡</span>
              </div>
              <div class="kpi-sub">5 家参评单位算术平均</div>
            </div>
          </div>

          <div class="calc-kpi-card kpi-status">
            <div class="kpi-icon" :class="complaintBlackListCount > 0 ? 'red-icon' : 'green-icon'">
              {{ complaintBlackListCount > 0 ? '🚨' : '🛡️' }}
            </div>
            <div class="kpi-content">
              <div class="kpi-label">民心网通报核查</div>
              <div :class="['kpi-val font-mono', complaintBlackListCount > 0 ? 'text-red' : 'text-green']">
                {{ complaintBlackListCount > 0 ? `${complaintBlackListCount} 家黑榜` : '全员合格' }}
              </div>
              <div class="kpi-sub">
                {{ complaintRedListCount > 0 ? `${complaintRedListCount} 家进入红榜(+5分)` : '无一票否决通报' }}
              </div>
            </div>
          </div>
        </div>

        <!-- 投诉率排名主表格卡片 -->
        <div class="content-block complaints-block">
          <div class="block-header table-control-header">
            <div class="tch-left">
              <h4>📢 各单位服务投诉率实际完成值与横向排名对照表</h4>
              <span class="sub-hint">
                * 考评规则：考核万平米民心网有效投诉件数量（件/万㎡），从小到大横向排名，第 1 名得满分 20 分，每降 1 名扣 2 分；<strong>本页作为服务投诉率数值、最终得分及民心网红、黑榜的唯一核定调整入口</strong>（测算台仅只读联动展示）
              </span>
              <div class="sst-hint-group" style="margin-top: 0.35rem;">
                <span class="sst-hint">悬停或点击“投诉率实际完成值”或“最终计入得分”可浮现“修改”按钮（支持填写理由、原值留痕与随时还原）</span>
                <span class="sst-manual-legend" title="通过“修改”按钮修正的投诉率或最终得分将高亮着色，二次自动取数时自动保留">
                  <span class="manual-swatch"></span>
                  <span>琥珀色着色 = 已人工修正（可随时还原）</span>
                </span>
              </div>
            </div>
            <div class="tch-right-controls">
              <span class="formula-chip">计分公式：第 1 名得 20 分，每降 1 名扣 2 分</span>
            </div>
          </div>

          <div class="table-responsive">
            <table class="complaints-table modern-table">
              <thead>
                <tr>
                  <th class="th-crank">排名</th>
                  <th class="th-cunit">参评供热单位</th>
                  <th class="th-cactual">投诉率实际完成值</th>
                  <th class="th-cunit-label">计量单位</th>
                  <th class="th-cweight">权重分</th>
                  <th class="th-cscore">排名得分</th>
                  <th class="th-clist">红黑榜通报</th>
                  <th class="th-cfinal">最终计入得分</th>
                  <th class="th-crule">计分明细</th>
                  <th class="th-caction">快速操作</th>
                </tr>
              </thead>
              <tbody>
                <tr
                  v-for="item in complaintRankingList"
                  :key="`c-rank-${item.unitCode}`"
                  :class="{
                    'tr-gold': item.rank === 1,
                    'tr-blacklisted': item.isBlackListed,
                    'tr-manual-actual': item.rawItem?.isManualActual || item.rawItem?.isManualScore,
                  }"
                >
                  <!-- 排名 -->
                  <td class="text-center">
                    <span v-if="item.rank === 1" class="rank-badge rank-1">🥇 1</span>
                    <span v-else-if="item.rank === 2" class="rank-badge rank-2">🥈 2</span>
                    <span v-else-if="item.rank === 3" class="rank-badge rank-3">🥉 3</span>
                    <span v-else class="rank-badge rank-normal">{{ item.rank }}</span>
                  </td>

                  <!-- 单位 -->
                  <td>
                    <div class="unit-name-cell">
                      <span class="unc-name font-bold">{{ item.unitName }}</span>
                      <span v-if="item.rank === 1" class="best-badge">全网最优</span>
                      <span
                        v-if="item.rawItem?.isManualActual || item.rawItem?.isManualScore"
                        class="ind-manual-tag"
                        :title="getIndicatorModifySummary(item.rawItem) || (item.rawItem?.isManualActual ? getManualTooltip(item.rawItem) : getScoreManualTooltip(item.rawItem))"
                      >人工调整</span>
                    </div>
                  </td>

                  <!-- 投诉率实际完成值（统一弹窗修改 + 原值留痕 + 随时还原） -->
                  <td>
                    <div
                      class="ind-display-cell c-display-cell"
                      :class="{ 'ind-manual-cell': item.rawItem?.isManualActual, 'is-final-locked': isFinalLocked }"
                      :title="isFinalLocked ? '本月已发布定稿锁定，解除定稿后可修改' : (item.rawItem?.isManualActual ? getManualTooltip(item.rawItem) : '点击或悬停右侧“修改”按钮修正投诉率')"
                      @click="openIndicatorEditModal(item.rawUnit, item.rawItem, 'actual')"
                    >
                      <span
                        class="ind-val-text font-mono"
                        :class="{ 'is-empty': isBlankMetric(item.rawItem?.actualValue) }"
                      >
                        {{ isBlankMetric(item.rawItem?.actualValue) ? '待出数' : formatMetricValue(item.rawItem?.actualValue, item.rawItem) }}
                      </span>
                      <div v-if="!isFinalLocked" class="ind-hover-actions">
                        <button
                          type="button"
                          class="btn-float-edit"
                          @click.stop="openIndicatorEditModal(item.rawUnit, item.rawItem, 'actual')"
                        >修改</button>
                        <button
                          v-if="item.rawItem?.isManualActual"
                          type="button"
                          class="manual-reset-btn"
                          :title="getRestoreTooltip(item.rawItem)"
                          @click.stop="restoreIndicatorField(item.rawItem, 'actual')"
                        >↺</button>
                      </div>
                    </div>
                  </td>

                  <!-- 计量单位 -->
                  <td class="text-center text-muted font-mono">{{ item.unit }}</td>

                  <!-- 权重 -->
                  <td class="text-center font-mono font-bold">{{ item.weight }} 分</td>

                  <!-- 排名得分 -->
                  <td class="text-center">
                    <span class="score-pill font-mono font-bold text-blue">
                      {{ item.score.toFixed(1) }} 分
                    </span>
                  </td>

                  <!-- 红黑榜通报开关 -->
                  <td class="text-center">
                    <div class="list-toggle-group">
                      <button
                        type="button"
                        class="mini-chip-btn"
                        :class="{ active: item.isRedListed, 'chip-redlist': true }"
                        :disabled="isFinalLocked"
                        :title="isFinalLocked ? '已定稿锁定，解除定稿后可修改' : (item.isRedListed ? '已标记为红榜(+5分)' : '点击标记为红榜')"
                        @click="toggleComplaintListFlag(item.rawUnit, 'isRedListed')"
                      >
                        🌟 红榜 (+5)
                      </button>
                      <button
                        type="button"
                        class="mini-chip-btn"
                        :class="{ active: item.isBlackListed, 'chip-blacklist': true }"
                        :disabled="isFinalLocked"
                        :title="isFinalLocked ? '已定稿锁定，解除定稿后可修改' : (item.isBlackListed ? '已标记为黑榜(一票否决)' : '点击标记为黑榜')"
                        @click="toggleComplaintListFlag(item.rawUnit, 'isBlackListed')"
                      >
                        🚨 黑榜 (否决)
                      </button>
                    </div>
                  </td>

                  <!-- 最终计入得分（支持弹窗直接修改 + 理由留痕 + 随时还原） -->
                  <td class="text-center">
                    <div
                      class="ind-score-cell-wrap"
                      :class="{ 'is-manual-score': item.rawItem?.isManualScore, 'is-final-locked': isFinalLocked }"
                      :title="isFinalLocked ? '本月已发布定稿锁定，解除定稿后可修改' : (item.rawItem?.isManualScore ? getScoreManualTooltip(item.rawItem) : '点击或悬停“修改”可直接修正最终得分')"
                      @click="openIndicatorEditModal(item.rawUnit, item.rawItem, 'score')"
                    >
                      <span
                        v-if="item.rawItem?.score === null || item.rawItem?.score === undefined"
                        class="ind-score-badge score-pending font-mono"
                      >
                        待出数
                      </span>
                      <span
                        v-else
                        class="ind-score-badge font-mono"
                        :class="item.rawItem?.isManualScore ? 'score-manual' : (item.finalScore >= 20 ? 'score-win' : 'score-loss')"
                      >
                        {{ Number(item.finalScore ?? 0).toFixed(2) }} 分
                      </span>
                      <div v-if="!isFinalLocked" class="ind-hover-actions ind-score-actions">
                        <button
                          type="button"
                          class="btn-float-edit"
                          @click.stop="openIndicatorEditModal(item.rawUnit, item.rawItem, 'score')"
                        >修改</button>
                        <button
                          v-if="item.rawItem?.isManualScore"
                          type="button"
                          class="manual-reset-btn"
                          :title="getScoreRestoreTooltip(item.rawItem)"
                          @click.stop="restoreIndicatorField(item.rawItem, 'score')"
                        >↺</button>
                      </div>
                    </div>
                  </td>

                  <!-- 计分明细 -->
                  <td class="text-xs text-muted">
                    <span v-if="item.isBlackListed && item.isRedListed" class="text-red font-bold">
                      第 {{ item.rank }} 名基础分 {{ item.score }} 分 + 红榜 5 分 = {{ Number(item.rawItem?.formulaScore ?? (item.score + 5)).toFixed(1) }} 分（黑榜取消当月奖金资格）
                    </span>
                    <span v-else-if="item.isBlackListed" class="text-red font-bold">
                      第 {{ item.rank }} 名基础分 {{ item.score }} 分（进入黑榜：仍计入总分，仅取消当月奖金资格）
                    </span>
                    <span v-else-if="item.isRedListed" class="text-green font-bold">
                      第 {{ item.rank }} 名基础分 {{ item.score }} 分 + 红榜奖励 5 分 = {{ Number(item.rawItem?.formulaScore ?? (item.score + 5)).toFixed(1) }} 分
                    </span>
                    <span v-else>第 {{ item.rank }} 名：基础分 {{ item.score }} 分</span>
                    <div v-if="item.rawItem?.isManualActual && item.rawItem?.actualModifyReason" class="c-reason-note">
                      投诉率调整理由：{{ item.rawItem.actualModifyReason }}
                    </div>
                    <div v-if="item.rawItem?.isManualScore" class="c-reason-note">
                      已人工锁定得分 {{ Number(item.finalScore ?? 0).toFixed(2) }} 分{{ item.rawItem?.scoreModifyReason ? `（理由：${item.rawItem.scoreModifyReason}）` : '' }}
                    </div>
                  </td>

                  <!-- 操作列 -->
                  <td class="text-center">
                    <button
                      type="button"
                      class="btn-action-goto"
                      @click="goToUnitScoring(item.unitCode)"
                    >
                      详细测算 ✍️
                    </button>
                  </td>
                </tr>
              </tbody>
            </table>
          </div>
        </div>

        <!-- 可视化横向比拼条形图 -->
        <div class="content-block">
          <div class="block-header">
            <div class="bh-left">
              <h4>📊 5 家参评供热单位投诉率横向对比直方图</h4>
              <span class="bh-sub">投诉率数值越低表示供暖服务质量越优异（单位：件/万㎡）</span>
            </div>
          </div>
          <div class="complaint-bars-container">
            <div
              v-for="item in complaintRankingList"
              :key="`bar-${item.unitCode}`"
              class="complaint-bar-row"
            >
              <div class="cbar-unit-info">
                <span class="cbar-rank font-mono font-bold">#{{ item.rank }}</span>
                <span class="cbar-name">{{ item.unitName }}</span>
              </div>
              <div class="cbar-track-wrap">
                <div
                  class="cbar-fill"
                  :class="item.rank === 1 ? 'bar-gold' : item.rank <= 3 ? 'bar-blue' : 'bar-orange'"
                  :style="{ width: `${Math.min(100, Math.max(15, (item.actualValue / Math.max(0.3, maxComplaintRate)) * 100))}%` }"
                >
                  <span class="cbar-val-text font-mono">{{ Number(item.actualValue || 0).toFixed(4) }} 件/万㎡</span>
                </div>
              </div>
              <div class="cbar-score-pill font-mono">
                得分：<strong :class="item.isBlackListed ? 'text-red' : 'text-blue'">{{ item.finalScore }} 分</strong>
              </div>
            </div>
          </div>
        </div>
      </section>

      <!-- ================= 标签页 3.5：额外嘉奖（按单位手动填报项目与金额） ================= -->
      <section v-else-if="activeTab === 'extra_rewards'" class="tab-content extra-rewards-section">
        <div class="calc-kpi-grid extra-kpi-grid">
          <div class="calc-kpi-card kpi-month">
            <div class="kpi-icon">📅</div>
            <div class="kpi-content">
              <div class="kpi-label">考核测算月份</div>
              <div class="kpi-val text-brand">{{ selectedMonthLabel }}</div>
              <div class="kpi-sub">额外嘉奖与月度绩效联动</div>
            </div>
          </div>

          <div class="calc-kpi-card kpi-units">
            <div class="kpi-icon">🏅</div>
            <div class="kpi-content">
              <div class="kpi-label">已申报嘉奖单位 / 项数</div>
              <div class="kpi-val font-mono">
                {{ extraRewardUnitCount }} <span class="unit-text">家 · {{ extraRewardItemCount }} 项</span>
              </div>
              <div class="kpi-sub">
                <template v-if="extraRewardItemCount > 0">
                  已批准 {{ extraRewardApprovedCount }} 项 · 待批准 {{ extraRewardPendingCount }} 项（计入讨论）<template v-if="extraRewardUnapprovedCount > 0"> · 未批准 {{ extraRewardUnapprovedCount }} 项（不计入）</template>
                </template>
                <template v-else>
                  支持每家单位配置多项嘉奖（默认为待批准并计入总额）
                </template>
              </div>
            </div>
          </div>

          <div class="calc-kpi-card kpi-budget">
            <div class="kpi-icon">🎁</div>
            <div class="kpi-content">
              <div class="kpi-label">额外嘉奖合计总额</div>
              <div class="kpi-val text-amber font-mono">
                {{ totalExtraReward >= 0 ? '+' : '' }}¥{{ Math.round(totalExtraReward).toLocaleString() }}
              </div>
              <div class="kpi-sub">同步写入“考评兑现汇总”F列（其他嘉奖）</div>
            </div>
          </div>

          <div class="calc-kpi-card kpi-reward">
            <div class="kpi-icon">💰</div>
            <div class="kpi-content">
              <div class="kpi-label">全网拟兑现总奖金</div>
              <div class="kpi-val text-green font-mono">¥{{ Math.round(totalSimulatedReward).toLocaleString() }}</div>
              <div class="kpi-sub">
                竞赛 ¥{{ Math.round(totalBaseReward).toLocaleString() }} + 嘉奖 ¥{{ Math.round(totalExtraReward).toLocaleString() }}<template v-if="extraRewardPendingCount > 0">（含待批）</template>
              </div>
            </div>
          </div>
        </div>

        <!-- 快捷单位定位栏（一眼查看各单位申报情况并点击直达） -->
        <div class="extra-quick-nav">
          <button
            v-for="(unit, uIdx) in unitsData"
            :key="`enav-${unit.code}`"
            type="button"
            class="extra-nav-pill"
            :class="{
              'has-items': unit.extraRewards && unit.extraRewards.length > 0,
              'has-amount': (unit.extraRewardTotal || 0) !== 0,
            }"
            @click="scrollToExtraUnit(unit.code)"
          >
            <span class="enp-seq font-mono">{{ String(uIdx + 1).padStart(2, '0') }}</span>
            <span class="enp-name">{{ unit.name }}</span>
            <span v-if="(unit.extraRewardTotal || 0) !== 0" class="enp-amt font-mono">
              +¥{{ Math.round(unit.extraRewardTotal || 0).toLocaleString() }}
            </span>
            <span v-else-if="unit.extraRewards && unit.extraRewards.length > 0" class="enp-cnt font-mono">
              {{ unit.extraRewards.length }}项
            </span>
          </button>
          <button
            type="button"
            class="extra-nav-pill extra-nav-pill-custom"
            :class="{
              'has-items': customExtraRewards.length > 0,
              'has-amount': customExtraRewardTotal !== 0,
            }"
            @click="scrollToExtraUnit('custom')"
          >
            <span class="enp-seq font-mono">08</span>
            <span class="enp-name">其他单位</span>
            <span v-if="customExtraRewardTotal !== 0" class="enp-amt font-mono">
              +¥{{ Math.round(customExtraRewardTotal).toLocaleString() }}
            </span>
            <span v-else-if="customExtraRewards.length > 0" class="enp-cnt font-mono">
              {{ customExtraRewards.length }}项
            </span>
          </button>
        </div>

        <div class="extra-units-grid">
          <div
            v-for="(unit, uIdx) in unitsData"
            :id="`extra-unit-card-${unit.code}`"
            :key="`extra-${unit.code}`"
            class="content-block extra-unit-card"
            :class="{ 'has-extra-items': unit.extraRewards && unit.extraRewards.length > 0 }"
          >
            <div class="extra-unit-head">
              <div class="euh-left">
                <span class="uvc-seq-badge">{{ String(uIdx + 1).padStart(2, '0') }}</span>
                <h4 class="euh-name">{{ unit.name }}</h4>
                <span class="extra-unit-type-tag">{{ unit.type }}</span>
                <span
                  v-if="unit.extraRewards && unit.extraRewards.length > 0"
                  class="extra-item-count-pill font-mono"
                >
                  已报 {{ unit.extraRewards.length }} 项
                </span>
                <span v-if="!unit.eligible" class="status-badge status-fail" :title="unit.disqualifyReason">
                  竞赛奖金否决(¥0)
                </span>
                <span
                  v-if="getUnitPendingExtraCount(unit) > 0"
                  class="extra-pending-pill"
                  title="存在待批准项目，当前申请额度已计入总额供讨论使用"
                >
                  待批 {{ getUnitPendingExtraCount(unit) }} 项
                </span>
                <span
                  v-if="getUnitUnapprovedExtraCount(unit) > 0"
                  class="extra-unapproved-pill"
                  title="存在未批准的申报记录，未批准项已保留原貌但不计入小计与总奖金"
                >
                  含 {{ getUnitUnapprovedExtraCount(unit) }} 项未批准
                </span>
              </div>
              <div class="euh-right">
                <div class="euh-stat">
                  <span class="euh-label">竞赛指标奖金</span>
                  <strong class="font-mono text-blue">¥{{ Math.round(unit.baseReward || 0).toLocaleString() }}</strong>
                </div>
                <div class="euh-stat">
                  <span class="euh-label">额外嘉奖小计</span>
                  <strong class="font-mono text-amber">
                    {{ (unit.extraRewardTotal || 0) >= 0 ? '+' : '' }}¥{{ Math.round(unit.extraRewardTotal || 0).toLocaleString() }}
                  </strong>
                </div>
                <div class="euh-stat euh-stat-total">
                  <span class="euh-label">单位最终奖金</span>
                  <strong class="font-mono text-green">¥{{ Math.round(unit.calculatedReward || 0).toLocaleString() }}</strong>
                </div>
                <button
                  v-if="!isFinalLocked"
                  type="button"
                  class="btn-add-extra"
                  @click="addExtraRewardItem(unit)"
                >
                  ＋ 添加嘉奖项目
                </button>
              </div>
            </div>

            <div class="extra-unit-body">
              <div v-if="!unit.extraRewards || unit.extraRewards.length === 0" class="extra-empty-row">
                <span class="extra-empty-text">暂无额外嘉奖项目（默认 ¥0）</span>
                <button
                  v-if="!isFinalLocked"
                  type="button"
                  class="btn-add-extra-inline"
                  @click="addExtraRewardItem(unit)"
                >
                  点击录入嘉奖项目与金额
                </button>
              </div>

              <div v-else class="extra-record-list">
                <div
                  v-for="(item, rIdx) in unit.extraRewards"
                  :key="`${unit.code}-er-${rIdx}`"
                  class="extra-record-card"
                  :class="{
                    'is-pending': getExtraRewardStatus(item) === 'pending',
                    'is-unapproved': getExtraRewardStatus(item) === 'rejected',
                  }"
                >
                  <div class="extra-record-top">
                    <span class="extra-row-idx font-mono">#{{ rIdx + 1 }}</span>
                    <div class="extra-field extra-field-title">
                      <label class="extra-field-label">嘉奖项目名称</label>
                      <input
                        v-model.trim="item.title"
                        type="text"
                        class="extra-input"
                        :disabled="isFinalLocked"
                        placeholder="例如：寒潮保供专项嘉奖 / 管理创新奖"
                        @input="onExtraRewardChange"
                      />
                    </div>
                    <div class="extra-field extra-field-amount">
                      <label class="extra-field-label">
                        嘉奖金额（元）
                        <span v-if="getExtraRewardStatus(item) === 'pending'" class="extra-amount-pending-tag">待批计入</span>
                        <span v-else-if="getExtraRewardStatus(item) === 'rejected'" class="extra-amount-skip-tag">不计入</span>
                      </label>
                      <div class="extra-amount-wrap" :class="{ 'is-unapproved-amt': getExtraRewardStatus(item) === 'rejected' }">
                        <span class="extra-currency">¥</span>
                        <input
                          v-model.number="item.amount"
                          type="number"
                          step="5"
                          class="extra-input extra-input-num font-mono"
                          :disabled="isFinalLocked"
                          placeholder="0"
                          @input="onExtraRewardChange"
                        />
                      </div>
                    </div>
                    <div class="extra-field extra-field-remark">
                      <label class="extra-field-label">备注 / 认定依据（选填）</label>
                      <input
                        v-model.trim="item.remark"
                        type="text"
                        class="extra-input"
                        :disabled="isFinalLocked"
                        placeholder="会议纪要号 / 审批说明"
                        @input="onExtraRewardChange"
                      />
                    </div>
                    <div class="extra-field extra-field-approve">
                      <label class="extra-field-label">审批状态</label>
                      <div
                        class="extra-status-segmented"
                        :class="{ 'is-disabled': isFinalLocked }"
                        role="group"
                        aria-label="额外嘉奖审批状态"
                      >
                        <button
                          v-for="opt in EXTRA_APPROVAL_STATUS_OPTIONS"
                          :key="opt.value"
                          type="button"
                          class="extra-status-btn"
                          :class="[
                            `status-${opt.value}`,
                            { active: getExtraRewardStatus(item) === opt.value },
                          ]"
                          :disabled="isFinalLocked"
                          :title="isFinalLocked ? '已定稿锁定' : opt.hint"
                          @click="setExtraRewardStatus(item, opt.value)"
                        >
                          {{ opt.label }}
                        </button>
                      </div>
                    </div>
                    <div class="extra-field extra-field-action">
                      <button
                        v-if="!isFinalLocked"
                        type="button"
                        class="btn-del-extra"
                        title="删除该条嘉奖"
                        @click="removeExtraRewardItem(unit, rIdx)"
                      >
                        删除
                      </button>
                      <span v-else class="text-muted text-xs">已锁定</span>
                    </div>
                  </div>
                  <div class="extra-record-reason-row">
                    <div class="extra-reason-head">
                      <label class="extra-field-label">📝 嘉奖申请理由及内容</label>
                      <span class="extra-reason-count font-mono">
                        {{ (item.reason || '').length }} 字
                      </span>
                    </div>
                    <div v-if="isFinalLocked" class="extra-reason-readonly">
                      {{ (item.reason || '').trim() || '（未填写嘉奖申请理由及内容）' }}
                    </div>
                    <textarea
                      v-else
                      v-model="item.reason"
                      v-auto-resize
                      rows="3"
                      class="extra-input extra-textarea"
                      placeholder="请填写该单位申报额外嘉奖的具体工作内容、亮点事迹、量化成效或审批理由（支持换行与大段文本）"
                      @input="onExtraRewardReasonInput"
                    ></textarea>
                  </div>
                </div>
              </div>
            </div>
          </div>
        </div>

        <!-- 第 8 张卡片：其他单位 / 手动输入单位名称额外嘉奖 -->
        <div
          id="extra-unit-card-custom"
          class="content-block extra-unit-card custom-extra-card"
          :class="{ 'has-extra-items': customExtraRewards.length > 0 }"
        >
          <div class="extra-unit-head">
            <div class="euh-left">
              <span class="uvc-seq-badge">08</span>
              <h4 class="euh-name">其他单位额外嘉奖（手动输入单位名称）</h4>
              <span class="ind-source-tag">不限于 7 家竞赛参评单位</span>
              <span
                v-if="customExtraRewards.length > 0"
                class="extra-item-count-pill font-mono"
              >
                已报 {{ customExtraRewards.length }} 项
              </span>
              <span
                v-if="customPendingExtraCount > 0"
                class="extra-pending-pill"
                title="存在待批准项目，当前申请额度已计入总额供讨论使用"
              >
                待批 {{ customPendingExtraCount }} 项
              </span>
              <span
                v-if="customUnapprovedExtraCount > 0"
                class="extra-unapproved-pill"
                title="存在未批准的申报记录，未批准项已保留原貌但不计入小计与总奖金"
              >
                含 {{ customUnapprovedExtraCount }} 项未批准
              </span>
            </div>
            <div class="euh-right">
              <div class="euh-stat">
                <span class="euh-label">其他单位嘉奖合计</span>
                <strong class="font-mono text-amber">
                  {{ customExtraRewardTotal >= 0 ? '+' : '' }}¥{{ Math.round(customExtraRewardTotal).toLocaleString() }}
                </strong>
              </div>
              <button
                v-if="!isFinalLocked"
                type="button"
                class="btn-add-extra"
                @click="addCustomExtraRewardItem"
              >
                ＋ 添加其他单位嘉奖
              </button>
            </div>
          </div>

          <div class="extra-unit-body">
            <div v-if="customExtraRewards.length === 0" class="extra-empty-row">
              <span class="extra-empty-text">暂无其他非竞赛单位的额外嘉奖项目（默认 ¥0）</span>
              <button
                v-if="!isFinalLocked"
                type="button"
                class="btn-add-extra-inline"
                @click="addCustomExtraRewardItem"
              >
                点击手动输入单位名称与嘉奖金额
              </button>
            </div>

            <div v-else class="extra-record-list">
              <div
                v-for="(cItem, cIdx) in customExtraRewards"
                :key="`custom-er-${cIdx}`"
                class="extra-record-card extra-record-card-custom"
                :class="{
                  'is-pending': getExtraRewardStatus(cItem) === 'pending',
                  'is-unapproved': getExtraRewardStatus(cItem) === 'rejected',
                }"
              >
                <div class="extra-record-top">
                  <span class="extra-row-idx font-mono">#{{ cIdx + 1 }}</span>
                  <div class="extra-field extra-field-unit">
                    <label class="extra-field-label">单位名称（手动输入）</label>
                    <input
                      v-model.trim="cItem.unitName"
                      type="text"
                      class="extra-input"
                      :disabled="isFinalLocked"
                      placeholder="如：调度中心 / 检修公司"
                      @input="onExtraRewardChange"
                    />
                  </div>
                  <div class="extra-field extra-field-title">
                    <label class="extra-field-label">嘉奖项目名称</label>
                    <input
                      v-model.trim="cItem.title"
                      type="text"
                      class="extra-input"
                      :disabled="isFinalLocked"
                      placeholder="例如：寒潮抢险专项嘉奖"
                      @input="onExtraRewardChange"
                    />
                  </div>
                  <div class="extra-field extra-field-amount">
                    <label class="extra-field-label">
                      嘉奖金额（元）
                      <span v-if="getExtraRewardStatus(cItem) === 'pending'" class="extra-amount-pending-tag">待批计入</span>
                      <span v-else-if="getExtraRewardStatus(cItem) === 'rejected'" class="extra-amount-skip-tag">不计入</span>
                    </label>
                    <div class="extra-amount-wrap" :class="{ 'is-unapproved-amt': getExtraRewardStatus(cItem) === 'rejected' }">
                      <span class="extra-currency">¥</span>
                      <input
                        v-model.number="cItem.amount"
                        type="number"
                        step="5"
                        class="extra-input extra-input-num font-mono"
                        :disabled="isFinalLocked"
                        placeholder="0"
                        @input="onExtraRewardChange"
                      />
                    </div>
                  </div>
                  <div class="extra-field extra-field-remark">
                    <label class="extra-field-label">备注 / 认定依据（选填）</label>
                    <input
                      v-model.trim="cItem.remark"
                      type="text"
                      class="extra-input"
                      :disabled="isFinalLocked"
                      placeholder="会议纪要号 / 审批说明"
                      @input="onExtraRewardChange"
                    />
                  </div>
                  <div class="extra-field extra-field-approve">
                    <label class="extra-field-label">审批状态</label>
                    <div
                      class="extra-status-segmented"
                      :class="{ 'is-disabled': isFinalLocked }"
                      role="group"
                      aria-label="其他单位额外嘉奖审批状态"
                    >
                      <button
                        v-for="opt in EXTRA_APPROVAL_STATUS_OPTIONS"
                        :key="opt.value"
                        type="button"
                        class="extra-status-btn"
                        :class="[
                          `status-${opt.value}`,
                          { active: getExtraRewardStatus(cItem) === opt.value },
                        ]"
                        :disabled="isFinalLocked"
                        :title="isFinalLocked ? '已定稿锁定' : opt.hint"
                        @click="setExtraRewardStatus(cItem, opt.value)"
                      >
                        {{ opt.label }}
                      </button>
                    </div>
                  </div>
                  <div class="extra-field extra-field-action">
                    <button
                      v-if="!isFinalLocked"
                      type="button"
                      class="btn-del-extra"
                      title="删除该条嘉奖"
                      @click="removeCustomExtraRewardItem(cIdx)"
                    >
                      删除
                    </button>
                    <span v-else class="text-muted text-xs">已锁定</span>
                  </div>
                </div>
                <div class="extra-record-reason-row">
                  <div class="extra-reason-head">
                    <label class="extra-field-label">📝 嘉奖申请理由及内容</label>
                    <span class="extra-reason-count font-mono">
                      {{ (cItem.reason || '').length }} 字
                    </span>
                  </div>
                  <div v-if="isFinalLocked" class="extra-reason-readonly">
                    {{ (cItem.reason || '').trim() || '（未填写嘉奖申请理由及内容）' }}
                  </div>
                  <textarea
                    v-else
                    v-model="cItem.reason"
                    v-auto-resize
                    rows="3"
                    class="extra-input extra-textarea"
                    placeholder="请填写申报额外嘉奖的具体工作内容、亮点事迹、量化成效或审批理由（支持换行与大段文本）"
                    @input="onExtraRewardReasonInput"
                  ></textarea>
                </div>
              </div>
            </div>
          </div>
        </div>
      </section>

      <!-- ================= 标签页 4：结果总览 ================= -->
      <section v-else-if="activeTab === 'overview'" class="tab-content overview-section">
        <!-- 统计核心卡片流 KPI -->
        <div class="calc-kpi-grid">
          <div class="calc-kpi-card kpi-month">
            <div class="kpi-icon">📅</div>
            <div class="kpi-content">
              <div class="kpi-label">考核测算月份</div>
              <div class="kpi-val text-brand">{{ selectedMonthLabel }}</div>
              <div class="kpi-sub">供暖期月度经营考评</div>
            </div>
          </div>

          <div class="calc-kpi-card kpi-units">
            <div class="kpi-icon">🏢</div>
            <div class="kpi-content">
              <div class="kpi-label">参评单位总数</div>
              <div class="kpi-val font-mono">7 <span class="unit-text">家</span></div>
              <div class="kpi-sub">热电厂 2 家 · 供热/分厂 5 家</div>
            </div>
          </div>

          <div class="calc-kpi-card kpi-budget">
            <div class="kpi-icon">💰</div>
            <div class="kpi-content">
              <div class="kpi-label">月度总奖金池基数</div>
              <div class="kpi-val text-blue font-mono">¥280,000</div>
              <div class="kpi-sub">固定专项预算池</div>
            </div>
          </div>

          <div class="calc-kpi-card kpi-reward">
            <div class="kpi-icon">🎁</div>
            <div class="kpi-content">
              <div class="kpi-label">当前拟兑现奖金总额</div>
              <div class="kpi-val text-green font-mono">¥{{ Math.round(totalSimulatedReward).toLocaleString() }}</div>
              <div class="kpi-progress-bar">
                <div
                  class="kpi-bar-fill"
                  :style="{ width: `${Math.min(100, (totalSimulatedReward / 280000) * 100)}%` }"
                ></div>
              </div>
              <div class="kpi-sub">
                <template v-if="totalExtraReward !== 0">
                  竞赛 ¥{{ Math.round(totalBaseReward).toLocaleString() }} + 嘉奖 ¥{{ Math.round(totalExtraReward).toLocaleString() }}<template v-if="extraRewardPendingCount > 0">（含待批）</template>
                </template>
                <template v-else>
                  全网兑现率 {{ ((totalSimulatedReward / 280000) * 100).toFixed(1) }}%
                </template>
              </div>
            </div>
          </div>

          <div class="calc-kpi-card kpi-status">
            <div class="kpi-icon" :class="disqualifiedCount > 0 ? 'red-icon' : 'green-icon'">
              {{ disqualifiedCount > 0 ? '⚠️' : '🛡️' }}
            </div>
            <div class="kpi-content">
              <div class="kpi-label">红线资格核查</div>
              <div :class="['kpi-val font-mono', disqualifiedCount > 0 ? 'text-red' : 'text-green']">
                {{ disqualifiedCount > 0 ? `${disqualifiedCount} 家取消` : '全员合格' }}
              </div>
              <div class="kpi-sub">{{ disqualifiedCount > 0 ? '末位<85分 / 事故 / 黑榜' : '无一票否决单位' }}</div>
            </div>
          </div>
        </div>

        <!-- 全网 7 家参评单位综合排名与奖金总览表 -->
        <div class="content-block overview-block">
          <div class="block-header table-control-header">
            <div class="tch-left">
              <h4>🏆 7 家参评单位综合排名与奖金总览表</h4>
              <span class="sub-hint">
                * 综合看板：按月度综合考评得分自动排名，呈现名次梯队、考核得分、兑现资格与测算拟兑现奖金，点击操作列即可跳转至测算台调整数值
              </span>
            </div>
            <div class="tch-right-controls">
              <div class="legend-pills">
                <span class="legend-pill"><span class="dot green"></span>得分达标</span>
                <span class="legend-pill"><span class="dot blue"></span>低于满分</span>
                <span class="legend-pill"><span class="dot red"></span>红线否决(¥0)</span>
              </div>
            </div>
          </div>

          <div class="table-responsive">
            <table class="leaderboard-table overview-leaderboard-table modern-table">
              <thead>
                <tr>
                  <th class="th-rank">排名</th>
                  <th class="th-unit-name">参评单位</th>
                  <th class="th-base">奖励基数</th>
                  <th class="th-score-bar">考核综合得分</th>
                  <th class="th-status">兑现资格</th>
                  <th class="th-extra">额外嘉奖</th>
                  <th class="th-reward">测算拟兑现奖金</th>
                  <th class="th-action">快速操作</th>
                </tr>
              </thead>
              <tbody>
                <tr
                  v-for="(unit, idx) in leaderboardUnits"
                  :key="`lb-${unit.code}`"
                  :class="{ 'tr-disqualified': !unit.eligible, 'tr-top-1': idx === 0 }"
                >
                  <td class="text-center font-mono">
                    <span
                      class="rank-chip"
                      :class="idx === 0 ? 'rank-1' : idx === 1 ? 'rank-2' : idx === 2 ? 'rank-3' : idx === 6 ? 'rank-last' : 'rank-normal'"
                    >
                      <span class="rank-medal" v-if="idx === 0">🥇</span>
                      <span class="rank-medal" v-else-if="idx === 1">🥈</span>
                      <span class="rank-medal" v-else-if="idx === 2">🥉</span>
                      第 {{ idx + 1 }} 名
                      <span v-if="idx === 6" class="chip-last-tag">末位</span>
                    </span>
                  </td>
                  <td>
                    <div class="lb-unit-box">
                      <strong class="lb-unit-name">{{ unit.name }}</strong>
                    </div>
                  </td>
                  <td class="text-center font-mono font-bold text-blue">
                    ¥{{ (unit.baseAmount ?? 0).toLocaleString() }}
                  </td>
                  <td>
                    <div class="lb-score-cell">
                      <div class="lb-score-num-row">
                        <strong
                          class="font-mono lb-score-val"
                          :class="(unit.score ?? 0) >= 100 ? 'text-green' : (unit.score ?? 0) >= 85 ? 'text-blue' : 'text-red'"
                        >
                          {{ (unit.score ?? 0).toFixed(2) }}
                        </strong>
                        <span class="lb-score-sub text-muted font-mono">/ 100分</span>
                      </div>
                      <div class="lb-progress-wrap">
                        <div
                          class="lb-progress-fill"
                          :class="(unit.score ?? 0) >= 100 ? 'fill-green' : (unit.score ?? 0) >= 85 ? 'fill-blue' : 'fill-red'"
                          :style="{ width: `${Math.min(100, Math.max(0, unit.score ?? 0))}%` }"
                        ></div>
                      </div>
                    </div>
                  </td>
                  <td class="text-center">
                    <span v-if="unit.eligible && (unit.pendingCount || 0) === 0" class="status-badge status-ok">
                      ✓ 正常兑现
                    </span>
                    <span v-else-if="unit.eligible && (unit.pendingCount || 0) > 0" class="status-badge status-pending">
                      ⏳ 待月报({{ unit.pendingCount }}项)
                    </span>
                    <span v-else class="status-badge status-fail" :title="unit.disqualifyReason">
                      ✕ {{ unit.disqualifyReason }}
                    </span>
                  </td>
                  <td class="text-center font-mono" :title="getUnitExtraRewardTooltip(unit)">
                    <div class="ov-extra-cell">
                      <span :class="(unit.extraRewardTotal || 0) !== 0 ? 'text-amber font-bold' : 'text-muted'">
                        ¥{{ Math.round(unit.extraRewardTotal || 0).toLocaleString() }}
                      </span>
                      <span v-if="getUnitPendingExtraCount(unit) > 0" class="ov-extra-pending-hint">
                        {{ getUnitPendingExtraCount(unit) > 1 ? `待批准(${getUnitPendingExtraCount(unit)}项)` : '待批准' }}
                      </span>
                    </div>
                  </td>
                  <td class="text-center">
                    <div class="calculated-reward-box">
                      <strong
                        class="reward-num font-mono"
                        :class="unit.eligible || (unit.extraRewardTotal || 0) > 0 ? 'text-green' : 'text-muted strike'"
                      >
                        ¥{{ Math.round(unit.calculatedReward || 0).toLocaleString() }}
                      </strong>
                      <span v-if="!unit.eligible && !unit.extraRewardTotal" class="text-disqualified-hint">取消资格(¥0)</span>
                      <span v-else-if="!unit.eligible && unit.extraRewardTotal" class="text-disqualified-hint">竞赛奖金归零，额外嘉奖正常兑现</span>
                    </div>
                  </td>
                  <td class="text-center">
                    <div class="lb-actions-group">
                      <button
                        type="button"
                        class="btn-lb-jump"
                        @click="goToUnitScoring(unit.code)"
                      >
                        {{ isFinalLocked ? '查看测算明细' : '去评分修改 ✍️' }}
                      </button>
                      <button
                        type="button"
                        class="btn-lb-disqualify"
                        :class="{ active: unit.isManualDisqualified }"
                        :disabled="isFinalLocked"
                        :title="isFinalLocked ? '本月已发布定稿锁定，解除定稿后可调整' : ''"
                        @click="openManualDisqualifyModal(unit)"
                      >
                        {{ unit.isManualDisqualified ? '已取消资格' : '取消资格' }}
                      </button>
                    </div>
                  </td>
                </tr>
              </tbody>
              <tfoot>
                <tr v-if="approvedCustomExtraGroupedUnits.length === 0" class="lb-tfoot-row">
                  <td colspan="2" class="text-center font-bold">全网 7 家参评单位总计</td>
                  <td class="text-center font-mono font-bold text-blue">¥280,000</td>
                  <td class="text-center text-muted font-mono">
                    全网平均 {{ (leaderboardUnits.reduce((s, u) => s + (u.score || 0), 0) / 7).toFixed(2) }} 分
                  </td>
                  <td class="text-center">
                    <span :class="disqualifiedCount > 0 ? 'text-red font-bold' : 'text-green font-bold'">
                      {{ disqualifiedCount > 0 ? `${disqualifiedCount} 家否决` : '全员合格' }}
                    </span>
                  </td>
                  <td class="text-center font-mono font-bold text-amber">
                    <div class="ov-extra-cell">
                      <span>¥{{ Math.round(totalExtraReward).toLocaleString() }}</span>
                      <span v-if="extraRewardPendingCount > 0" class="ov-extra-pending-hint">含待批准</span>
                    </div>
                  </td>
                  <td class="text-center font-mono font-bold text-green lb-sum-reward">
                    ¥{{ Math.round(totalSimulatedReward).toLocaleString() }}
                  </td>
                  <td></td>
                </tr>
                <template v-else>
                  <tr class="lb-tfoot-row">
                    <td colspan="2" class="text-center font-bold">7 家竞赛单位小计</td>
                    <td class="text-center font-mono font-bold text-blue">¥280,000</td>
                    <td class="text-center text-muted font-mono">
                      全网平均 {{ (leaderboardUnits.reduce((s, u) => s + (u.score || 0), 0) / 7).toFixed(2) }} 分
                    </td>
                    <td class="text-center">
                      <span :class="disqualifiedCount > 0 ? 'text-red font-bold' : 'text-green font-bold'">
                        {{ disqualifiedCount > 0 ? `${disqualifiedCount} 家否决` : '全员合格' }}
                      </span>
                    </td>
                    <td class="text-center font-mono font-bold text-amber">
                      <div class="ov-extra-cell">
                        <span>¥{{ Math.round(unitsExtraRewardTotal).toLocaleString() }}</span>
                        <span v-if="unitsPendingExtraCount > 0" class="ov-extra-pending-hint">含待批准</span>
                      </div>
                    </td>
                    <td class="text-center font-mono font-bold text-blue">
                      ¥{{ Math.round(totalBaseReward + unitsExtraRewardTotal).toLocaleString() }}
                    </td>
                    <td></td>
                  </tr>
                  <tr class="lb-tfoot-row">
                    <td colspan="2" class="text-center font-bold">其他单位额外嘉奖（{{ approvedCustomExtraGroupedUnits.length }} 家）</td>
                    <td class="text-center font-mono text-muted">-</td>
                    <td class="text-center text-muted">非竞赛单位（仅额外嘉奖）</td>
                    <td class="text-center text-muted">-</td>
                    <td class="text-center font-mono font-bold text-amber">
                      <div class="ov-extra-cell">
                        <span>¥{{ Math.round(customExtraRewardTotal).toLocaleString() }}</span>
                        <span v-if="customPendingExtraCount > 0" class="ov-extra-pending-hint">含待批准</span>
                      </div>
                    </td>
                    <td class="text-center font-mono font-bold text-amber">
                      ¥{{ Math.round(customExtraRewardTotal).toLocaleString() }}
                    </td>
                    <td class="text-center">
                      <button type="button" class="btn-lb-jump" @click="activeTab = 'extra_rewards'">编辑嘉奖 ✍️</button>
                    </td>
                  </tr>
                  <tr class="lb-tfoot-row">
                    <td colspan="2" class="text-center font-bold">全口径拟兑现总计</td>
                    <td class="text-center font-mono font-bold text-blue">¥280,000</td>
                    <td class="text-center text-muted font-mono">含全部竞赛与非竞赛单位嘉奖</td>
                    <td class="text-center text-muted">-</td>
                    <td class="text-center font-mono font-bold text-amber">
                      <div class="ov-extra-cell">
                        <span>¥{{ Math.round(totalExtraReward).toLocaleString() }}</span>
                        <span v-if="extraRewardPendingCount > 0" class="ov-extra-pending-hint">含待批准</span>
                      </div>
                    </td>
                    <td class="text-center font-mono font-bold text-green lb-sum-reward">
                      ¥{{ Math.round(totalSimulatedReward).toLocaleString() }}
                    </td>
                    <td></td>
                  </tr>
                </template>
              </tfoot>
            </table>
          </div>
        </div>

        <!-- 其他单位额外嘉奖明细卡片（仅存在时展示） -->
        <div v-if="customExtraGroupedUnits.length > 0" class="content-block overview-block">
          <div class="block-header">
            <div class="bh-left">
              <h4>🏅 其他单位额外嘉奖汇总（手动输入单位名称，不参与指标排名）</h4>
              <span class="bh-sub">合计 {{ approvedCustomExtraGroupedUnits.length }} 家计入总额（含待批准） · 额外嘉奖 ¥{{ Math.round(customExtraRewardTotal).toLocaleString() }}</span>
            </div>
            <button type="button" class="btn-lb-jump" @click="activeTab = 'extra_rewards'">前往额外嘉奖编辑 ✍️</button>
          </div>
          <div class="table-responsive">
            <table class="leaderboard-table custom-extra-ov-table modern-table">
              <thead>
                <tr>
                  <th style="width: 60px;">序号</th>
                  <th style="width: 180px;">单位名称</th>
                  <th style="min-width: 280px;">嘉奖项目与明细</th>
                  <th style="width: 150px;">核定嘉奖合计</th>
                </tr>
              </thead>
              <tbody>
                <tr v-for="(cg, cgIdx) in customExtraGroupedUnits" :key="`ov-cg-${cgIdx}`">
                  <td class="text-center font-mono">{{ cgIdx + 1 }}</td>
                  <td class="text-center font-bold">{{ cg.unitName }}</td>
                  <td>
                    <div class="custom-extra-ov-list">
                      <div
                        v-for="(it, iIdx) in cg.items"
                        :key="`ov-cgi-${cgIdx}-${iIdx}`"
                        class="custom-extra-ov-item"
                        :class="{ 'is-unapproved': it.approvalStatus === 'rejected' }"
                      >
                        <div class="custom-extra-ov-head">
                          <span
                            class="custom-extra-ov-tag"
                            :class="{
                              'tag-rejected': it.approvalStatus === 'rejected',
                              'tag-pending': it.approvalStatus === 'pending',
                            }"
                          >
                            <template v-if="it.approvalStatus === 'rejected'">【未批准 · 不计入】</template>
                            <template v-else-if="it.approvalStatus === 'pending'">【待批准】</template>
                            {{ it.title || '其他专项嘉奖' }}（¥{{ Math.round(Number(it.amount || 0)).toLocaleString() }}<template v-if="it.remark"> · {{ it.remark }}</template>）
                          </span>
                        </div>
                        <div v-if="it.reason" class="custom-extra-ov-reason">
                          {{ it.reason }}
                        </div>
                      </div>
                    </div>
                  </td>
                  <td class="text-center font-mono font-bold" :class="cg.approvedCount > 0 ? 'text-green' : 'text-muted'">
                    ¥{{ Math.round(cg.totalAmount).toLocaleString() }}
                  </td>
                </tr>
              </tbody>
            </table>
          </div>
        </div>

        <!-- 结果深度分析与红线合规看板 -->
        <div class="overview-analytics-grid">
          <div class="content-block oa-card">
            <div class="oa-header">
              <h4>💰 奖金池分配结构与兑现情况</h4>
              <span class="oa-sub">月度总奖金池基数 280,000 元</span>
            </div>
            <div class="oa-body">
              <div class="oa-stat-row">
                <div class="oa-stat-item">
                  <span class="oa-label">计划预算总额</span>
                  <span class="oa-val font-mono text-blue font-bold">¥280,000</span>
                </div>
                <div class="oa-stat-item">
                  <span class="oa-label">测算拟兑现总额</span>
                  <span class="oa-val font-mono text-green font-bold">¥{{ Math.round(totalSimulatedReward).toLocaleString() }}</span>
                </div>
                <div class="oa-stat-item">
                  <span class="oa-label">全网奖金达成率</span>
                  <span class="oa-val font-mono text-brand font-bold">{{ ((totalSimulatedReward / 280000) * 100).toFixed(1) }}%</span>
                </div>
                <div class="oa-stat-item">
                  <span class="oa-label">结余/沉淀奖金</span>
                  <span class="oa-val font-mono text-muted font-bold">¥{{ Math.max(0, 280000 - Math.round(totalSimulatedReward)).toLocaleString() }}</span>
                </div>
              </div>
            </div>
          </div>

          <div class="content-block oa-card">
            <div class="oa-header">
              <h4>🛡️ 竞赛红线与一票否决核验结论</h4>
              <span class="oa-sub">末位且&lt;85分 / 较大及以上事故 / 投诉通报黑榜 / 手动取消资格</span>
            </div>
            <div class="oa-body">
              <div v-if="disqualifiedCount === 0" class="oa-status-clean">
                <span class="oa-clean-icon">✓</span>
                <div class="oa-clean-info">
                  <strong>全网 7 家参评单位均具备奖金兑现资格</strong>
                  <p>未发生末位淘汰（最后一名得分 &ge; 85 分）、较大安全环保事故或民心网黑榜通报事件。</p>
                </div>
              </div>
              <div v-else class="oa-status-issues">
                <div
                  v-for="disUnit in leaderboardUnits.filter((u) => !u.eligible)"
                  :key="`dis-${disUnit.code}`"
                  class="oa-issue-item"
                >
                  <span class="oa-issue-tag">🚨 取消资格</span>
                  <strong class="oa-issue-name">{{ disUnit.name }}</strong>
                  <span class="oa-issue-reason">{{ disUnit.disqualifyReason }}</span>
                  <span class="oa-issue-reward font-mono">
                    竞赛奖金 ¥{{ (Math.round(((disUnit.baseAmount ?? 0) * ((disUnit.score ?? 0) / 100)) / 5) * 5).toLocaleString() }} → ¥0
                    <template v-if="disUnit.extraRewardTotal">（额外嘉奖 ¥{{ Math.round(disUnit.extraRewardTotal).toLocaleString() }} 照常兑现）</template>
                  </span>
                </div>
              </div>
            </div>
          </div>
        </div>
      </section>

      <!-- ================= 标签页 5：供暖期兑现记录（2026.11 - 2027.03 定稿与发放汇总） ================= -->
      <section v-else-if="activeTab === 'season_records'" class="tab-content season-records-section">
        <div class="calc-kpi-grid extra-kpi-grid">
          <div class="calc-kpi-card kpi-month">
            <div class="kpi-icon">📅</div>
            <div class="kpi-content">
              <div class="kpi-label">供暖期定稿进度（26.11 - 27.03）</div>
              <div class="kpi-val text-brand font-mono">
                {{ seasonFinalSummary.count }} <span class="unit-text">/ 5 个月已定稿</span>
              </div>
              <div class="kpi-sub">另有 {{ seasonSavedPendingCount }} 个月已保存待发布定稿</div>
            </div>
          </div>

          <div class="calc-kpi-card kpi-reward">
            <div class="kpi-icon">✅</div>
            <div class="kpi-content">
              <div class="kpi-label">已定稿累计发放总奖金</div>
              <div class="kpi-val text-green font-mono">¥{{ Math.round(seasonFinalSummary.total_reward || 0).toLocaleString() }}</div>
              <div class="kpi-sub">仅计入状态为 FINAL 的正式定稿月份</div>
            </div>
          </div>

          <div class="calc-kpi-card kpi-budget">
            <div class="kpi-icon">🏅</div>
            <div class="kpi-content">
              <div class="kpi-label">已定稿构成（竞赛奖 + 嘉奖）</div>
              <div class="kpi-val text-blue font-mono" style="font-size: 1.05rem;">
                ¥{{ Math.round(seasonFinalSummary.base_reward || 0).toLocaleString() }}
                <span class="text-amber">+ ¥{{ Math.round(seasonFinalSummary.extra_reward || 0).toLocaleString() }}</span>
              </div>
              <div class="kpi-sub">指标竞赛奖金 + 额外专项嘉奖</div>
            </div>
          </div>

          <div class="calc-kpi-card kpi-units">
            <div class="kpi-icon">🗂️</div>
            <div class="kpi-content">
              <div class="kpi-label">全口径存档参考（含未定稿）</div>
              <div class="kpi-val font-mono">¥{{ Math.round(seasonAllSavedSummary.total_reward || 0).toLocaleString() }}</div>
              <div class="kpi-sub">共 {{ seasonAllSavedSummary.count }} 个月已在数据库归档</div>
            </div>
          </div>
        </div>

        <!-- 表一：月度定稿与兑现总账 -->
        <div class="content-block">
          <div class="block-header table-control-header">
            <div class="tch-left">
              <h4>📜 2026.11–2027.03 月度指标竞赛定稿与奖金汇总台账</h4>
              <span class="sub-hint">
                * “保存至系统数据库”记录为 <strong>SAVED（暂存）</strong>，“发布结果”记录为 <strong>FINAL（正式定稿并锁定只读）</strong>；如需调整已定稿月份，请先点击「解除定稿」
              </span>
            </div>
            <div class="tch-right-controls">
              <button
                type="button"
                class="btn-tool-mini"
                :disabled="isLoadingSeasonRecords"
                @click="loadSeasonRecords"
              >
                {{ isLoadingSeasonRecords ? '刷新中...' : '🔄 刷新台账' }}
              </button>
            </div>
          </div>

          <div class="table-responsive">
            <table class="leaderboard-table modern-table season-table">
              <thead>
                <tr>
                  <th style="width: 140px;">考核月份</th>
                  <th style="width: 165px;">归档定稿状态</th>
                  <th style="width: 150px;">竞赛指标奖金</th>
                  <th style="width: 130px;">额外嘉奖</th>
                  <th style="width: 160px;">当月兑现总额</th>
                  <th style="width: 110px;">否决单位数</th>
                  <th style="width: 185px;">定稿 / 最近更新时间</th>
                  <th style="width: 130px;">快速跳转</th>
                </tr>
              </thead>
              <tbody>
                <tr
                  v-for="rec in seasonMonthRecords"
                  :key="`sr-${rec.month}`"
                  :class="{ 'tr-season-final': rec.status === 'final' }"
                >
                  <td class="text-center font-mono font-bold">{{ formatSeasonMonthName(rec.month) }}</td>
                  <td class="text-center">
                    <span v-if="rec.status === 'final'" class="season-status-pill pill-final">
                      ✅ 已发布定稿 (FINAL)
                    </span>
                    <span v-else-if="rec.status === 'saved'" class="season-status-pill pill-saved">
                      💾 已保存暂存 (SAVED)
                    </span>
                    <span v-else class="season-status-pill pill-empty">
                      ⏳ 尚未保存记录
                    </span>
                  </td>
                  <td class="text-center font-mono">
                    {{ rec.exists ? `¥${Math.round(rec.base_reward || 0).toLocaleString()}` : '-' }}
                  </td>
                  <td class="text-center font-mono" :class="rec.exists && (rec.extra_reward || 0) !== 0 ? 'text-amber font-bold' : ''">
                    {{ rec.exists ? `¥${Math.round(rec.extra_reward || 0).toLocaleString()}` : '-' }}
                  </td>
                  <td class="text-center font-mono font-bold" :class="rec.status === 'final' ? 'text-green' : 'text-blue'">
                    {{ rec.exists ? `¥${Math.round(rec.total_reward || 0).toLocaleString()}` : '-' }}
                  </td>
                  <td class="text-center font-mono">
                    <span v-if="!rec.exists">-</span>
                    <span v-else-if="rec.disqualified_count > 0" class="text-red font-bold">{{ rec.disqualified_count }} 家</span>
                    <span v-else class="text-green">0 家</span>
                  </td>
                  <td class="text-center font-mono text-muted" style="font-size: 0.78rem;">
                    <template v-if="rec.status === 'final' && rec.published_at">
                      定稿：{{ formatDateTimeShort(rec.published_at) }}
                    </template>
                    <template v-else-if="rec.updated_at">
                      更新：{{ formatDateTimeShort(rec.updated_at) }}
                    </template>
                    <template v-else>-</template>
                  </td>
                  <td class="text-center">
                    <button
                      type="button"
                      class="btn-lb-jump"
                      @click="jumpToSeasonMonth(rec.month)"
                    >
                      {{ rec.status === 'final' ? '查看定稿' : (rec.exists ? '查看 / 修改' : '去填报测算') }}
                    </button>
                  </td>
                </tr>
              </tbody>
              <tfoot>
                <tr class="lb-tfoot-row season-tfoot-final">
                  <td colspan="2" class="text-center font-bold">✅ 已定稿（FINAL）累计合计（{{ seasonFinalSummary.count }} 个月）</td>
                  <td class="text-center font-mono font-bold text-blue">¥{{ Math.round(seasonFinalSummary.base_reward || 0).toLocaleString() }}</td>
                  <td class="text-center font-mono font-bold text-amber">¥{{ Math.round(seasonFinalSummary.extra_reward || 0).toLocaleString() }}</td>
                  <td class="text-center font-mono font-bold text-green lb-sum-reward">¥{{ Math.round(seasonFinalSummary.total_reward || 0).toLocaleString() }}</td>
                  <td colspan="3" class="text-center text-muted" style="font-size: 0.8rem;">正式纳入供暖期兑现总账</td>
                </tr>
                <tr class="lb-tfoot-row">
                  <td colspan="2" class="text-center text-muted font-bold">全口径参考合计（含 SAVED 暂存，共 {{ seasonAllSavedSummary.count }} 个月）</td>
                  <td class="text-center font-mono text-muted">¥{{ Math.round(seasonAllSavedSummary.base_reward || 0).toLocaleString() }}</td>
                  <td class="text-center font-mono text-muted">¥{{ Math.round(seasonAllSavedSummary.extra_reward || 0).toLocaleString() }}</td>
                  <td class="text-center font-mono font-bold text-muted">¥{{ Math.round(seasonAllSavedSummary.total_reward || 0).toLocaleString() }}</td>
                  <td colspan="3" class="text-center text-muted" style="font-size: 0.8rem;">包含尚未正式定稿的暂存测算</td>
                </tr>
              </tfoot>
            </table>
          </div>
        </div>

        <!-- 表二：7 家参评单位分月兑现矩阵 -->
        <div class="content-block">
          <div class="block-header">
            <div class="bh-left">
              <h4>🏢 7 家参评单位 2026.11–2027.03 分月奖金发放明细（供暖期累计）</h4>
              <span class="bh-sub">绿色加粗表示该月已定稿（FINAL）；灰色标注“(未定稿)”表示已保存（SAVED）但尚未点击“发布结果”</span>
            </div>
          </div>

          <div class="table-responsive">
            <table class="leaderboard-table modern-table season-matrix-table">
              <thead>
                <tr>
                  <th style="width: 130px;">参评单位</th>
                  <th v-for="rec in seasonMonthRecords" :key="`smh-${rec.month}`">
                    {{ rec.month }}
                    <div class="smh-sub">
                      {{ rec.status === 'final' ? '已定稿' : rec.status === 'saved' ? '未定稿' : '未存档' }}
                    </div>
                  </th>
                  <th style="width: 150px;">已定稿累计 (元)</th>
                  <th style="width: 150px;">全口径参考累计</th>
                </tr>
              </thead>
              <tbody>
                <tr v-for="uRow in seasonUnitMatrix" :key="`smr-${uRow.code}`">
                  <td class="font-bold text-center">{{ uRow.name }}</td>
                  <td
                    v-for="cell in uRow.cells"
                    :key="`smc-${uRow.code}-${cell.month}`"
                    class="text-center font-mono"
                  >
                    <template v-if="!cell.exists">-</template>
                    <template v-else-if="cell.status === 'final'">
                      <strong class="text-green">¥{{ Math.round(cell.reward).toLocaleString() }}</strong>
                      <div v-if="cell.extraReward" class="smc-sub text-amber">含嘉奖 ¥{{ Math.round(cell.extraReward).toLocaleString() }}</div>
                    </template>
                    <template v-else>
                      <span class="text-muted">¥{{ Math.round(cell.reward).toLocaleString() }}</span>
                      <div class="smc-sub text-muted">(未定稿)</div>
                    </template>
                  </td>
                  <td class="text-center font-mono font-bold text-green">
                    ¥{{ Math.round(uRow.finalTotal).toLocaleString() }}
                  </td>
                  <td class="text-center font-mono text-muted">
                    ¥{{ Math.round(uRow.allSavedTotal).toLocaleString() }}
                  </td>
                </tr>
                <tr v-if="seasonHasCustomExtraRewards">
                  <td class="font-bold text-center text-amber">其他单位嘉奖</td>
                  <td
                    v-for="rec in seasonMonthRecords"
                    :key="`smc-custom-${rec.month}`"
                    class="text-center font-mono"
                  >
                    <template v-if="!rec.exists || !(rec.custom_extra_reward)">-</template>
                    <template v-else>
                      <span :class="rec.status === 'final' ? 'text-amber font-bold' : 'text-muted'">
                        ¥{{ Math.round(rec.custom_extra_reward || 0).toLocaleString() }}
                      </span>
                    </template>
                  </td>
                  <td class="text-center font-mono font-bold text-amber">
                    ¥{{ Math.round(seasonCustomExtraFinalTotal).toLocaleString() }}
                  </td>
                  <td class="text-center font-mono text-muted">
                    ¥{{ Math.round(seasonCustomExtraSavedTotal).toLocaleString() }}
                  </td>
                </tr>
              </tbody>
              <tfoot>
                <tr class="lb-tfoot-row season-tfoot-final">
                  <td class="text-center font-bold">各月合计</td>
                  <td v-for="rec in seasonMonthRecords" :key="`smf-${rec.month}`" class="text-center font-mono font-bold">
                    <span v-if="!rec.exists">-</span>
                    <span v-else :class="rec.status === 'final' ? 'text-green' : 'text-muted'">
                      ¥{{ Math.round(rec.total_reward || 0).toLocaleString() }}
                    </span>
                  </td>
                  <td class="text-center font-mono font-bold text-green lb-sum-reward">
                    ¥{{ Math.round(seasonFinalSummary.total_reward || 0).toLocaleString() }}
                  </td>
                  <td class="text-center font-mono font-bold text-muted">
                    ¥{{ Math.round(seasonAllSavedSummary.total_reward || 0).toLocaleString() }}
                  </td>
                </tr>
              </tfoot>
            </table>
          </div>
        </div>
      </section>
    </main>

    <!-- 指标数值 / 得分修正弹窗（仅通过关闭按钮退出，避免误点遮罩丢失输入） -->
    <div
      v-if="indicatorEditModal.visible"
      class="ind-edit-modal-backdrop"
    >
      <div class="ind-edit-modal" role="dialog" aria-modal="true" aria-labelledby="ind-edit-modal-title">
        <div class="iem-head">
          <div>
            <h4 id="ind-edit-modal-title">✏️ 指标修正与留痕</h4>
            <div class="iem-sub">
              {{ indicatorEditModal.unit?.name }} · <strong>{{ indicatorEditModal.ind?.name }}</strong>
            </div>
          </div>
          <button type="button" class="iem-close" aria-label="关闭" @click="closeIndicatorEditModal">✕</button>
        </div>

        <!-- 修改维度切换 -->
        <div class="iem-tabs">
          <button
            v-if="indicatorEditModal.ind?.hasTarget"
            type="button"
            class="iem-tab-btn"
            :class="{ active: indicatorEditModal.field === 'target' }"
            @click="switchIndicatorEditField('target')"
          >
            修改计划值
            <span v-if="indicatorEditModal.ind?.isManualTarget" class="iem-tab-dot"></span>
          </button>
          <button
            type="button"
            class="iem-tab-btn"
            :class="{ active: indicatorEditModal.field === 'actual' }"
            @click="switchIndicatorEditField('actual')"
          >
            修改实际完成值
            <span v-if="indicatorEditModal.ind?.isManualActual" class="iem-tab-dot"></span>
          </button>
          <button
            type="button"
            class="iem-tab-btn"
            :class="{ active: indicatorEditModal.field === 'score' }"
            @click="switchIndicatorEditField('score')"
          >
            直接修改得分
            <span v-if="indicatorEditModal.ind?.isManualScore" class="iem-tab-dot"></span>
          </button>
        </div>

        <div class="iem-body">
          <!-- 原值留痕显示 -->
          <div class="iem-original-box">
            <span class="iem-orig-label">记住的原值：</span>
            <span class="iem-orig-val font-mono">
              {{ getEditModalOriginalText(indicatorEditModal.ind, indicatorEditModal.field) }}
            </span>
          </div>

          <div class="iem-field">
            <label class="iem-label" for="iem-value-input">
              {{ indicatorEditModal.field === 'target' ? '修改后计划值' : indicatorEditModal.field === 'score' ? '修改后测算得分' : '修改后实际完成值' }}
              <span class="iem-req">*</span>
            </label>
            <div class="iem-input-wrap">
              <input
                id="iem-value-input"
                v-model.number="indicatorEditModal.value"
                type="number"
                step="any"
                class="iem-num-input font-mono"
                placeholder="请输入数值"
                @keyup.enter="confirmIndicatorEdit"
              />
              <span class="iem-unit">
                {{ indicatorEditModal.field === 'score' ? '分' : (indicatorEditModal.ind?.unit || '') }}
              </span>
            </div>
            <p v-if="indicatorEditModal.field === 'score'" class="iem-field-tip">
              直接修改得分后将锁定该指标得分，不再随计划值/完成值公式重算；点击还原可恢复按公式自动计算。
            </p>
          </div>

          <div class="iem-field">
            <label class="iem-label" for="iem-reason-input">
              修改理由 <span class="iem-req">*</span>
            </label>
            <textarea
              id="iem-reason-input"
              v-model.trim="indicatorEditModal.reason"
              rows="3"
              class="iem-textarea"
              placeholder="请填写修改原因或审批依据（如：月报统计口径核减 / 专题会议核定调整）"
            ></textarea>
          </div>

          <div v-if="indicatorEditModal.errorMsg" class="iem-error">
            {{ indicatorEditModal.errorMsg }}
          </div>
        </div>

        <div class="iem-foot">
          <button
            v-if="isModalFieldModified"
            type="button"
            class="iem-btn-restore"
            @click="restoreInModal"
          >
            ↺ 还原为原值
          </button>
          <div class="iem-foot-right">
            <button type="button" class="iem-btn-cancel" @click="closeIndicatorEditModal">关闭</button>
            <button type="button" class="iem-btn-confirm" @click="confirmIndicatorEdit">确认修改</button>
          </div>
        </div>
      </div>
    </div>

    <!-- 手动指定取消资格弹窗（仅通过关闭按钮退出） -->
    <div
      v-if="manualDisqualifyModal.visible"
      class="ind-edit-modal-backdrop"
    >
      <div class="ind-edit-modal" role="dialog" aria-modal="true" aria-labelledby="mdq-modal-title">
        <div class="iem-head">
          <div>
            <h4 id="mdq-modal-title">🚫 手动取消资格设置</h4>
            <div class="iem-sub">
              参评单位：<strong>{{ manualDisqualifyModal.unit?.name }}</strong>
            </div>
          </div>
          <button type="button" class="iem-close" aria-label="关闭" @click="closeManualDisqualifyModal">✕</button>
        </div>

        <div class="iem-body">
          <div class="iem-original-box">
            <span class="iem-orig-label">当前状态：</span>
            <span
              class="iem-orig-val"
              :class="manualDisqualifyModal.unit?.isManualDisqualified ? 'text-red' : 'text-green'"
            >
              {{ manualDisqualifyModal.unit?.isManualDisqualified ? '已手动取消当月奖励资格' : '未手动取消资格' }}
            </span>
          </div>

          <div class="iem-field">
            <label class="iem-label" for="mdq-reason-input">
              取消资格说明（选填）
            </label>
            <textarea
              id="mdq-reason-input"
              v-model.trim="manualDisqualifyModal.reason"
              rows="3"
              class="iem-textarea"
              placeholder="例如：专题会议研究取消当月竞赛奖励资格（留空将显示“手动取消资格”）"
            ></textarea>
            <p class="iem-field-tip">
              确认取消资格后，该单位当月“竞赛指标奖励金额”将归零（¥0），不影响其他已录入指标分值及“额外嘉奖”独立核算；可随时在此恢复资格。
            </p>
          </div>
        </div>

        <div class="iem-foot">
          <button
            v-if="manualDisqualifyModal.unit?.isManualDisqualified"
            type="button"
            class="iem-btn-restore"
            @click="restoreManualDisqualifyInModal"
          >
            ↺ 恢复当月资格
          </button>
          <div class="iem-foot-right">
            <button type="button" class="iem-btn-cancel" @click="closeManualDisqualifyModal">关闭</button>
            <button type="button" class="iem-btn-danger" @click="confirmManualDisqualify">
              {{ manualDisqualifyModal.unit?.isManualDisqualified ? '更新取消说明' : '确认取消资格' }}
            </button>
          </div>
        </div>
      </div>
    </div>
  </div>
</template>

<script setup>
import { ref, computed, watch, onMounted, onBeforeUnmount, nextTick } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import AppHeader from '../../daily_report_25_26/components/AppHeader.vue'
import Breadcrumbs from '../../daily_report_25_26/components/Breadcrumbs.vue'
import {
  exportCompetitionExcel,
  fetchCompetitionAutoData,
  fetchCompetitionSeasonRecords,
  getCompetitionRecord,
  saveCompetitionRecord,
  unlockCompetitionRecord,
} from '../../daily_report_25_26/services/api.js'
import { useAuthStore } from '../../daily_report_25_26/store/auth'

const auth = useAuthStore()
const canExtractXlsx = computed(() => auth.canExtractXlsxFor('monthly_data_show'))

// 1. 面包屑导航配置
const breadcrumbItems = computed(() => [
  { label: '项目选择', to: '/projects' },
  { label: '月报导入与查询', to: '/projects/monthly_data_show/pages' },
  { label: '供暖期指标竞赛专题', to: null },
])

// 2. 标签页控制（刷新后通过 URL query 与 localStorage 自动恢复所在标签页与月份）
const route = useRoute()
const router = useRouter()
const COMPETITION_TAB_STORAGE_KEY = 'competition_active_tab'
const COMPETITION_MONTH_STORAGE_KEY = 'competition_selected_month'
const VALID_COMPETITION_TABS = new Set([
  'rules',
  'season_records',
  'calculation',
  'safety_ledger',
  'complaints',
  'extra_rewards',
  'overview',
])

function resolveInitialTab() {
  const queryTab = typeof route.query.tab === 'string' ? route.query.tab : ''
  if (VALID_COMPETITION_TABS.has(queryTab)) {
    return queryTab
  }
  try {
    const savedTab = localStorage.getItem(COMPETITION_TAB_STORAGE_KEY) || ''
    if (VALID_COMPETITION_TABS.has(savedTab)) {
      return savedTab
    }
  } catch {
    // ignore localStorage error
  }
  return 'rules'
}

const activeTab = ref(resolveInitialTab())

// 3. 月份选择逻辑：默认为上个月，但不早于 2026-11
function computeDefaultMonth() {
  const now = new Date()
  let y = now.getFullYear()
  let m = now.getMonth() // 0~11 表示 1~12 月，当前月-1 恰好为上个月
  if (m === 0) {
    y -= 1
    m = 12
  }
  const candidate = `${y}-${String(m).padStart(2, '0')}`
  if (candidate < '2026-11') {
    return '2026-11'
  }
  return candidate
}

const showSourceTags = ref(true)
const showSamePeriodActual = ref(false)
const isLoadingSamePeriod = ref(false)
const loadedYoyMonth = ref('')

const availableMonths = [
  { value: '2026-11', label: '2026年11月' },
  { value: '2026-12', label: '2026年12月' },
  { value: '2027-01', label: '2027年01月' },
  { value: '2027-02', label: '2027年02月' },
  { value: '2027-03', label: '2027年03月' },
  { value: '2026-01', label: '2026年01月（历史库验证）' },
  { value: '2026-02', label: '2026年02月（历史库验证）' },
  { value: '2026-03', label: '2026年03月（历史库验证）' },
  { value: '2026-2027', label: '2026-2027供暖期（总评 · 暂未启用）' },
]

function resolveInitialMonth() {
  const validValues = new Set(availableMonths.map((m) => m.value))
  const queryMonth = typeof route.query.month === 'string' ? route.query.month : ''
  if (validValues.has(queryMonth)) {
    return queryMonth
  }
  try {
    const savedMonth = localStorage.getItem(COMPETITION_MONTH_STORAGE_KEY) || ''
    if (validValues.has(savedMonth)) {
      return savedMonth
    }
  } catch {
    // ignore localStorage error
  }
  return computeDefaultMonth()
}

const selectedMonth = ref(resolveInitialMonth())

const selectedMonthLabel = computed(() => {
  const found = availableMonths.find((m) => m.value === selectedMonth.value)
  return found ? found.label : selectedMonth.value
})

// 4. 7家参评单位基数定义
const unitBaseRewardList = [
  { code: 'BeiHai', name: '北海热电厂', type: '热电厂', baseAmount: 70000 },
  { code: 'XiangHai', name: '香海热电厂', type: '热电厂', baseAmount: 50000 },
  { code: 'GongRe', name: '供热公司', type: '供热管网', baseAmount: 60000 },
  { code: 'JinZhou', name: '金州热电', type: '热电分公司', baseAmount: 50000 },
  { code: 'BeiFang', name: '北方热电', type: '热电分公司', baseAmount: 30000 },
  { code: 'JinPu', name: '金普公司', type: '供热分公司', baseAmount: 10000 },
  { code: 'ZhuangHe', name: '庄河环海', type: '外购热供热', baseAmount: 10000 },
]

function getUnitTypeClass(type) {
  if (type.includes('热电厂')) return 'type-power'
  if (type.includes('管网') || type.includes('供热公司')) return 'type-network'
  if (type.includes('外购')) return 'type-outer'
  return 'type-branch'
}

// 5. 生成各单位默认指标模板工厂函数（系统自动取数项置空，手工认定项预置标准基准）
function buildInitialUnitData() {
  return [
    {
      code: 'BeiHai',
      name: '北海热电厂',
      type: '热电厂',
      baseAmount: 70000,
      score: 0,
      pendingCount: 0,
      eligible: true,
      disqualifyReason: '',
      isBlackListed: false,
      isRedListed: false,
      hasMajorAccident: false,
      hasGeneralAccident: false,
      isManualDisqualified: false,
      manualDisqualifyReason: '',
      extraRewards: [],
      safetyRecords: [],
      indicators: [
        { name: '耗标煤总量', weight: 30, unit: '吨', hasTarget: true, targetValue: null, actualValue: null, calcType: 'energy_saving', sourceLabel: '月报表', sourceType: 'src-month' },
        { name: '厂内水耗量', weight: 10, unit: '吨', hasTarget: true, targetValue: null, actualValue: null, calcType: 'consumption', sourceLabel: '月报表', sourceType: 'src-month' },
        { name: '现货电价', weight: 20, unit: '元/MWh', hasTarget: true, targetValue: null, actualValue: null, calcType: 'spot_price', sourceLabel: '电力现货市场', sourceType: 'src-spot' },
        { name: '全厂热效率', weight: 20, unit: '%', hasTarget: true, targetValue: null, actualValue: null, calcType: 'efficiency', sourceLabel: '月报表', sourceType: 'src-month' },
        { name: '非计划停炉停机', weight: 10, unit: '次', hasTarget: false, targetValue: 0, actualValue: 0, calcType: 'shutdown', sourceLabel: '安全考核台账 (默认0次)', sourceType: 'src-manual' },
        null, // 第 6 个插槽留空
        { name: '安全文明生产', weight: 10, unit: '分', hasTarget: false, targetValue: 10, actualValue: 10, calcType: 'civic', sourceLabel: '安全考核台账 (基准满分10分)', sourceType: 'src-manual' },
      ],
    },
    {
      code: 'XiangHai',
      name: '香海热电厂',
      type: '热电厂',
      baseAmount: 50000,
      score: 0,
      pendingCount: 0,
      eligible: true,
      disqualifyReason: '',
      isBlackListed: false,
      isRedListed: false,
      hasMajorAccident: false,
      hasGeneralAccident: false,
      isManualDisqualified: false,
      manualDisqualifyReason: '',
      extraRewards: [],
      safetyRecords: [],
      indicators: [
        { name: '耗标煤总量', weight: 30, unit: '吨', hasTarget: true, targetValue: null, actualValue: null, calcType: 'energy_saving', sourceLabel: '月报表', sourceType: 'src-month' },
        { name: '厂内水耗量', weight: 10, unit: '吨', hasTarget: true, targetValue: null, actualValue: null, calcType: 'consumption', sourceLabel: '月报表', sourceType: 'src-month' },
        { name: '现货电价', weight: 20, unit: '元/MWh', hasTarget: true, targetValue: null, actualValue: null, calcType: 'spot_price', sourceLabel: '电力现货市场', sourceType: 'src-spot' },
        { name: '全厂热效率', weight: 20, unit: '%', hasTarget: true, targetValue: null, actualValue: null, calcType: 'efficiency', sourceLabel: '月报表', sourceType: 'src-month' },
        { name: '非计划停炉停机', weight: 10, unit: '次', hasTarget: false, targetValue: 0, actualValue: 0, calcType: 'shutdown', sourceLabel: '安全考核台账 (默认0次)', sourceType: 'src-manual' },
        null,
        { name: '安全文明生产', weight: 10, unit: '分', hasTarget: false, targetValue: 10, actualValue: 10, calcType: 'civic', sourceLabel: '安全考核台账 (基准满分10分)', sourceType: 'src-manual' },
      ],
    },
    {
      code: 'GongRe',
      name: '供热公司',
      type: '供热管网',
      baseAmount: 60000,
      score: 0,
      pendingCount: 0,
      eligible: true,
      disqualifyReason: '',
      isBlackListed: false,
      isRedListed: false,
      hasMajorAccident: false,
      hasGeneralAccident: false,
      isManualDisqualified: false,
      manualDisqualifyReason: '',
      extraRewards: [],
      safetyRecords: [],
      indicators: [
        { name: '主城区耗标煤总量', weight: 15, unit: '吨', hasTarget: true, targetValue: null, actualValue: null, calcType: 'energy_saving_half', sourceLabel: '月报表', sourceType: 'src-month' },
        { name: '供暖热单耗', weight: 15, unit: 'GJ/万㎡', hasTarget: true, targetValue: null, actualValue: null, calcType: 'energy_saving_half', sourceLabel: '月报表', sourceType: 'src-month' },
        { name: '供暖电单耗', weight: 10, unit: 'kWh/万㎡', hasTarget: true, targetValue: null, actualValue: null, calcType: 'consumption', sourceLabel: '月报表', sourceType: 'src-month' },
        { name: '供暖水单耗', weight: 20, unit: 't/万㎡', hasTarget: true, targetValue: null, actualValue: null, calcType: 'consumption', sourceLabel: '月报表', sourceType: 'src-month' },
        { name: '服务投诉率', weight: 20, unit: '件/万㎡', hasTarget: false, targetValue: 0, actualValue: null, calcType: 'complaint_rank', sourceLabel: '日报表', sourceType: 'src-complaint' },
        { name: '停供断管率', weight: 10, unit: '%', hasTarget: true, targetValue: 100, actualValue: 100, calcType: 'pipe_cutoff', sourceLabel: '手动填报 (默认100%)', sourceType: 'src-manual' },
        { name: '安全文明生产', weight: 10, unit: '分', hasTarget: false, targetValue: 10, actualValue: 10, calcType: 'civic', sourceLabel: '安全考核台账 (基准满分10分)', sourceType: 'src-manual' },
      ],
    },
    {
      code: 'JinZhou',
      name: '金州热电',
      type: '热电分公司',
      baseAmount: 50000,
      score: 0,
      pendingCount: 0,
      eligible: true,
      disqualifyReason: '',
      isBlackListed: false,
      isRedListed: false,
      hasMajorAccident: false,
      hasGeneralAccident: false,
      isManualDisqualified: false,
      manualDisqualifyReason: '',
      extraRewards: [],
      safetyRecords: [],
      indicators: [
        { name: '耗标煤总量', weight: 30, unit: '吨', hasTarget: true, targetValue: null, actualValue: null, calcType: 'energy_saving', sourceLabel: '月报表', sourceType: 'src-month' },
        { name: '供暖电单耗', weight: 10, unit: 'kWh/万㎡', hasTarget: true, targetValue: null, actualValue: null, calcType: 'consumption', sourceLabel: '月报表', sourceType: 'src-month' },
        { name: '供暖水单耗', weight: 20, unit: 't/万㎡', hasTarget: true, targetValue: null, actualValue: null, calcType: 'consumption', sourceLabel: '月报表', sourceType: 'src-month' },
        { name: '服务投诉率', weight: 20, unit: '件/万㎡', hasTarget: false, targetValue: 0, actualValue: null, calcType: 'complaint_rank', sourceLabel: '日报表', sourceType: 'src-complaint' },
        { name: '停供断管率', weight: 10, unit: '%', hasTarget: true, targetValue: 100, actualValue: 100, calcType: 'pipe_cutoff', sourceLabel: '手动填报 (默认100%)', sourceType: 'src-manual' },
        null,
        { name: '安全文明生产', weight: 10, unit: '分', hasTarget: false, targetValue: 10, actualValue: 10, calcType: 'civic', sourceLabel: '安全考核台账 (基准满分10分)', sourceType: 'src-manual' },
      ],
    },
    {
      code: 'BeiFang',
      name: '北方热电',
      type: '热电分公司',
      baseAmount: 30000,
      score: 0,
      pendingCount: 0,
      eligible: true,
      disqualifyReason: '',
      isBlackListed: false,
      isRedListed: false,
      hasMajorAccident: false,
      hasGeneralAccident: false,
      isManualDisqualified: false,
      manualDisqualifyReason: '',
      extraRewards: [],
      safetyRecords: [],
      indicators: [
        { name: '耗标煤总量', weight: 30, unit: '吨', hasTarget: true, targetValue: null, actualValue: null, calcType: 'energy_saving', sourceLabel: '月报表', sourceType: 'src-month' },
        { name: '供暖电单耗', weight: 10, unit: 'kWh/万㎡', hasTarget: true, targetValue: null, actualValue: null, calcType: 'consumption', sourceLabel: '月报表', sourceType: 'src-month' },
        { name: '供暖水单耗', weight: 20, unit: 't/万㎡', hasTarget: true, targetValue: null, actualValue: null, calcType: 'consumption', sourceLabel: '月报表', sourceType: 'src-month' },
        { name: '服务投诉率', weight: 20, unit: '件/万㎡', hasTarget: false, targetValue: 0, actualValue: null, calcType: 'complaint_rank', sourceLabel: '日报表', sourceType: 'src-complaint' },
        { name: '停供断管率', weight: 10, unit: '%', hasTarget: true, targetValue: 100, actualValue: 100, calcType: 'pipe_cutoff', sourceLabel: '手动填报 (默认100%)', sourceType: 'src-manual' },
        null,
        { name: '安全文明生产', weight: 10, unit: '分', hasTarget: false, targetValue: 10, actualValue: 10, calcType: 'civic', sourceLabel: '安全考核台账 (基准满分10分)', sourceType: 'src-manual' },
      ],
    },
    {
      code: 'JinPu',
      name: '金普公司',
      type: '供热分公司',
      baseAmount: 10000,
      score: 0,
      pendingCount: 0,
      eligible: true,
      disqualifyReason: '',
      isBlackListed: false,
      isRedListed: false,
      hasMajorAccident: false,
      hasGeneralAccident: false,
      isManualDisqualified: false,
      manualDisqualifyReason: '',
      extraRewards: [],
      safetyRecords: [],
      indicators: [
        { name: '耗标煤总量', weight: 30, unit: '吨', hasTarget: true, targetValue: null, actualValue: null, calcType: 'energy_saving', sourceLabel: '月报表', sourceType: 'src-month' },
        { name: '供暖电单耗', weight: 10, unit: 'kWh/万㎡', hasTarget: true, targetValue: null, actualValue: null, calcType: 'consumption', sourceLabel: '月报表', sourceType: 'src-month' },
        { name: '供暖水单耗', weight: 20, unit: 't/万㎡', hasTarget: true, targetValue: null, actualValue: null, calcType: 'consumption', sourceLabel: '月报表', sourceType: 'src-month' },
        { name: '服务投诉率', weight: 20, unit: '件/万㎡', hasTarget: false, targetValue: 0, actualValue: null, calcType: 'complaint_rank', sourceLabel: '日报表', sourceType: 'src-complaint' },
        { name: '停供断管率', weight: 10, unit: '%', hasTarget: true, targetValue: 100, actualValue: 100, calcType: 'pipe_cutoff', sourceLabel: '手动填报 (默认100%)', sourceType: 'src-manual' },
        null,
        { name: '安全文明生产', weight: 10, unit: '分', hasTarget: false, targetValue: 10, actualValue: 10, calcType: 'civic', sourceLabel: '安全考核台账 (基准满分10分)', sourceType: 'src-manual' },
      ],
    },
    {
      code: 'ZhuangHe',
      name: '庄河环海',
      type: '外购热供热',
      baseAmount: 10000,
      score: 0,
      pendingCount: 0,
      eligible: true,
      disqualifyReason: '',
      isBlackListed: false,
      isRedListed: false,
      hasMajorAccident: false,
      hasGeneralAccident: false,
      isManualDisqualified: false,
      manualDisqualifyReason: '',
      extraRewards: [],
      safetyRecords: [],
      indicators: [
        { name: '外购热量', weight: 30, unit: 'GJ', hasTarget: true, targetValue: null, actualValue: null, calcType: 'energy_saving', sourceLabel: '月报表', sourceType: 'src-month' },
        { name: '供暖电单耗', weight: 10, unit: 'kWh/万㎡', hasTarget: true, targetValue: null, actualValue: null, calcType: 'consumption', sourceLabel: '月报表', sourceType: 'src-month' },
        { name: '供暖水单耗', weight: 20, unit: 't/万㎡', hasTarget: true, targetValue: null, actualValue: null, calcType: 'consumption', sourceLabel: '月报表', sourceType: 'src-month' },
        { name: '服务投诉率', weight: 20, unit: '件/万㎡', hasTarget: false, targetValue: 0, actualValue: null, calcType: 'complaint_rank', sourceLabel: '日报表', sourceType: 'src-complaint' },
        { name: '停供断管率', weight: 10, unit: '%', hasTarget: true, targetValue: 100, actualValue: 100, calcType: 'pipe_cutoff', sourceLabel: '手动填报 (默认100%)', sourceType: 'src-manual' },
        null,
        { name: '安全文明生产', weight: 10, unit: '分', hasTarget: false, targetValue: 10, actualValue: 10, calcType: 'civic', sourceLabel: '安全考核台账 (基准满分10分)', sourceType: 'src-manual' },
      ],
    },
  ]
}

// 6. 核心测算状态
const unitsData = ref(buildInitialUnitData())
const customExtraRewards = ref([])

const EXTRA_APPROVAL_STATUS_OPTIONS = [
  { value: 'pending', label: '待批准', hint: '待批准：计入总额，供讨论使用' },
  { value: 'approved', label: '已批准', hint: '已批准：正式计入奖金汇总' },
  { value: 'rejected', label: '未批准', hint: '未批准：保留申报记录但不计入总额' },
]

function getExtraRewardStatus(item) {
  if (!item) return 'pending'
  const raw = String(item.approvalStatus ?? item.approval_status ?? '').trim().toLowerCase()
  if (raw === 'pending' || raw === '待批准') return 'pending'
  if (raw === 'approved' || raw === '已批准') return 'approved'
  if (raw === 'rejected' || raw === 'unapproved' || raw === '未批准') return 'rejected'
  if (item.approved === false) return 'rejected'
  if (item.approved === true) return 'approved'
  return 'pending'
}

function isExtraRewardApproved(item) {
  return getExtraRewardStatus(item) !== 'rejected'
}

function normalizeCustomExtraRewards(list) {
  if (!Array.isArray(list)) return []
  return list
    .filter((item) => item && typeof item === 'object')
    .map((item) => {
      const approvalStatus = getExtraRewardStatus(item)
      return {
        unitName: String(item.unitName ?? item.unit_name ?? ''),
        title: String(item.title ?? ''),
        reason: String(item.reason ?? ''),
        amount:
          item.amount === '' || item.amount === null || item.amount === undefined || Number.isNaN(Number(item.amount))
            ? null
            : Number(item.amount),
        remark: String(item.remark ?? ''),
        approvalStatus,
        approved: approvalStatus !== 'rejected',
      }
    })
}

// 6.5 安全获取/补充各单位安全文明生产指标（兜底防越界）
function getCivicIndicator(unit) {
  if (!unit) return { actualValue: 10, score: 10, weight: 10 }
  if (!Array.isArray(unit.indicators)) unit.indicators = []
  let civic = unit.indicators.find((i) => i && (i.calcType === 'civic' || i.name === '安全文明生产'))
  if (!civic) {
    civic = {
      name: '安全文明生产',
      weight: 10,
      unit: '分',
      hasTarget: false,
      targetValue: 10,
      actualValue: 10,
      score: 10,
      calcType: 'civic',
      sourceLabel: '检查评定',
      sourceType: 'src-manual'
    }
    unit.indicators[6] = civic
  }
  return civic
}

function isBlankMetric(val) {
  return val === null || val === undefined || val === '' || Number.isNaN(Number(val))
}

const MANUAL_DEFAULT_CALC_TYPES = new Set(['shutdown', 'pipe_cutoff', 'civic'])

function getIndicatorDefaultValue(ind) {
  if (!ind) return null
  if (ind.calcType === 'shutdown') return 0
  if (ind.calcType === 'pipe_cutoff') return 100
  if (ind.calcType === 'civic') return 10
  return null
}

function formatMetricValue(val, ind) {
  if (isBlankMetric(val)) return ''
  const num = Number(val)
  if (ind && ind.calcType === 'complaint_rank') {
    return num.toLocaleString('zh-CN', { minimumFractionDigits: 0, maximumFractionDigits: 4 })
  }
  return num.toLocaleString('zh-CN', { minimumFractionDigits: 0, maximumFractionDigits: 2 })
}

function formatYoyMetricValue(val, ind) {
  if (isBlankMetric(val)) return ''
  if (ind && ind.calcType === 'shutdown') {
    return `${Number(val)} 次`
  }
  return formatMetricValue(val, ind)
}

function saveLocalCompetitionDraft(noteText) {
  if (!/^\d{4}-\d{2}$/.test(String(selectedMonth.value || ''))) return
  try {
    localStorage.setItem(
      `competition_draft_${selectedMonth.value}`,
      JSON.stringify({
        units: unitsData.value,
        customExtraRewards: customExtraRewards.value,
      }),
    )
    if (recordStatus.value !== 'saved') {
      recordStatus.value = 'draft'
      if (noteText) {
        recordStatusNote.value = noteText
      }
    }
  } catch {
    // ignore localStorage quota error
  }
}

function onActualValueInput(ind) {
  if (!ind || isFinalLocked.value) return
  if (MANUAL_DEFAULT_CALC_TYPES.has(ind.calcType)) {
    const defVal = getIndicatorDefaultValue(ind)
    ind.isManualActual = isBlankMetric(ind.actualValue) || Number(ind.actualValue) !== defVal
  } else {
    // 非原生手工项（月报、现货、投诉率）：清空且无系统原值时恢复待出数状态，否则标为人工调整
    if (isBlankMetric(ind.actualValue) && isBlankMetric(ind.autoActualValue)) {
      ind.isManualActual = false
    } else {
      ind.isManualActual = true
    }
  }
  recalculateAllScores()
  saveLocalCompetitionDraft('已更新指标数据并暂存本地草稿 (请记得点击保存至系统数据库)')
}

function restoreSystemActualValue(ind) {
  restoreIndicatorField(ind, 'actual')
}

function getManualTooltip(ind) {
  if (!ind) return '已完成人工调整'
  const reasonPart = ind.actualModifyReason ? `；修改理由：${ind.actualModifyReason}` : ''
  if (MANUAL_DEFAULT_CALC_TYPES.has(ind.calcType)) {
    const orig = ind.originalActualValue !== undefined && ind.originalActualValue !== null
      ? ind.originalActualValue
      : getIndicatorDefaultValue(ind)
    return `人工认定调整（原值：${orig}${ind.unit || ''}${reasonPart}）`
  }
  const origVal = ind.originalActualValue !== undefined ? ind.originalActualValue : ind.autoActualValue
  if (!isBlankMetric(origVal)) {
    return `人工调整覆盖（原值：${origVal}${ind.unit || ''}${reasonPart}）`
  }
  return `由人工手工填写实际完成值${reasonPart}`
}

function getRestoreTooltip(ind) {
  if (!ind) return '恢复原值'
  if (MANUAL_DEFAULT_CALC_TYPES.has(ind.calcType)) {
    const orig = ind.originalActualValue !== undefined && ind.originalActualValue !== null
      ? ind.originalActualValue
      : getIndicatorDefaultValue(ind)
    return `还原为原值（${orig}${ind.unit || ''}）`
  }
  const origVal = ind.originalActualValue !== undefined ? ind.originalActualValue : ind.autoActualValue
  if (!isBlankMetric(origVal)) {
    return `还原为原值（${origVal}${ind.unit || ''}）`
  }
  return '清除手工填报并恢复待出数状态'
}

function getTargetManualTooltip(ind) {
  if (!ind) return '已修改计划值'
  const origVal = ind.originalTargetValue !== undefined ? ind.originalTargetValue : ind.autoTargetValue
  const origText = !isBlankMetric(origVal) ? `原值：${origVal}${ind.unit || ''}` : '原值：空白'
  const reasonText = ind.targetModifyReason ? `；修改理由：${ind.targetModifyReason}` : ''
  return `计划值已调整（${origText}${reasonText}）`
}

function getTargetRestoreTooltip(ind) {
  if (!ind) return '还原计划值'
  const origVal = ind.originalTargetValue !== undefined ? ind.originalTargetValue : ind.autoTargetValue
  if (!isBlankMetric(origVal)) {
    return `还原计划原值（${origVal}${ind.unit || ''}）`
  }
  return '还原计划值'
}

function getScoreManualTooltip(ind) {
  if (!ind) return '已直接修改得分'
  const formulaVal = !isBlankMetric(ind.formulaScore)
    ? Number(ind.formulaScore).toFixed(2)
    : (!isBlankMetric(ind.originalScoreValue) ? Number(ind.originalScoreValue).toFixed(2) : '待出数')
  const reasonText = ind.scoreModifyReason ? `；修改理由：${ind.scoreModifyReason}` : ''
  return `得分已人工锁定（原公式得分：${formulaVal}${formulaVal !== '待出数' ? '分' : ''}${reasonText}）`
}

function getScoreRestoreTooltip(ind) {
  if (!ind) return '恢复按公式计算得分'
  if (!isBlankMetric(ind.formulaScore)) {
    return `还原为公式测算得分（${Number(ind.formulaScore).toFixed(2)}分）`
  }
  return '取消直接锁定得分，恢复按公式自动计算'
}

function getIndicatorModifySummary(ind) {
  if (!ind) return ''
  const parts = []
  if (ind.isManualTarget && ind.targetModifyReason) {
    parts.push(`计划理由：${ind.targetModifyReason}`)
  }
  if (ind.isManualActual && ind.actualModifyReason) {
    parts.push(`完成值理由：${ind.actualModifyReason}`)
  }
  if (ind.isManualScore && ind.scoreModifyReason) {
    parts.push(`得分理由：${ind.scoreModifyReason}`)
  }
  return parts.join(' | ')
}

// 6.8 指标修正弹窗状态与逻辑（支持计划值 / 实际完成值 / 直接修改得分，记住原值并可随时还原）
const indicatorEditModal = ref({
  visible: false,
  unit: null,
  ind: null,
  field: 'actual',
  value: null,
  reason: '',
  errorMsg: '',
})

const isModalFieldModified = computed(() => {
  const { ind, field } = indicatorEditModal.value
  if (!ind) return false
  if (field === 'target') return Boolean(ind.isManualTarget)
  if (field === 'score') return Boolean(ind.isManualScore)
  return Boolean(ind.isManualActual)
})

function loadModalFieldInputs(ind, field) {
  if (!ind) return
  if (field === 'target') {
    indicatorEditModal.value.value = !isBlankMetric(ind.targetValue) ? Number(ind.targetValue) : null
    indicatorEditModal.value.reason = ind.targetModifyReason || ''
  } else if (field === 'score') {
    const curScore = ind.isManualScore ? ind.manualScoreValue : ind.score
    indicatorEditModal.value.value = !isBlankMetric(curScore) ? Number(Number(curScore).toFixed(2)) : null
    indicatorEditModal.value.reason = ind.scoreModifyReason || ''
  } else {
    indicatorEditModal.value.value = !isBlankMetric(ind.actualValue) ? Number(ind.actualValue) : null
    indicatorEditModal.value.reason = ind.actualModifyReason || ''
  }
  indicatorEditModal.value.errorMsg = ''
}

function openIndicatorEditModal(unit, ind, preferredField = 'actual') {
  if (!ind || ind.calcType === 'shutdown' || isFinalLocked.value) return
  let field = preferredField
  if (field === 'target' && !ind.hasTarget) {
    field = 'actual'
  }
  indicatorEditModal.value.unit = unit
  indicatorEditModal.value.ind = ind
  indicatorEditModal.value.field = field
  loadModalFieldInputs(ind, field)
  indicatorEditModal.value.visible = true
}

function switchIndicatorEditField(newField) {
  const ind = indicatorEditModal.value.ind
  if (!ind) return
  if (newField === 'target' && !ind.hasTarget) return
  indicatorEditModal.value.field = newField
  loadModalFieldInputs(ind, newField)
}

function closeIndicatorEditModal() {
  indicatorEditModal.value.visible = false
  indicatorEditModal.value.errorMsg = ''
}

function getEditModalOriginalText(ind, field) {
  if (!ind) return '-'
  if (field === 'target') {
    const orig = ind.isManualTarget
      ? ind.originalTargetValue
      : (ind.autoTargetValue !== undefined ? ind.autoTargetValue : ind.targetValue)
    return !isBlankMetric(orig) ? `${formatMetricValue(orig, ind)} ${ind.unit || ''}` : '空白 / 未设置'
  }
  if (field === 'score') {
    const orig = !isBlankMetric(ind.formulaScore)
      ? ind.formulaScore
      : (ind.isManualScore ? ind.originalScoreValue : ind.score)
    return !isBlankMetric(orig) ? `${Number(orig).toFixed(2)} 分（公式测算）` : '待出数（暂无公式得分）'
  }
  if (MANUAL_DEFAULT_CALC_TYPES.has(ind.calcType)) {
    const orig = ind.isManualActual && ind.originalActualValue !== undefined
      ? ind.originalActualValue
      : getIndicatorDefaultValue(ind)
    return `${formatMetricValue(orig, ind)} ${ind.unit || ''}`
  }
  const orig = ind.isManualActual
    ? (ind.originalActualValue !== undefined ? ind.originalActualValue : ind.autoActualValue)
    : (ind.autoActualValue !== undefined ? ind.autoActualValue : ind.actualValue)
  return !isBlankMetric(orig) ? `${formatMetricValue(orig, ind)} ${ind.unit || ''}` : '待出数 / 空白'
}

function confirmIndicatorEdit() {
  const { ind, field, value, reason } = indicatorEditModal.value
  if (!ind) return
  if (isBlankMetric(value)) {
    indicatorEditModal.value.errorMsg = '请输入有效的数值'
    return
  }
  const cleanReason = String(reason || '').trim()
  if (!cleanReason) {
    indicatorEditModal.value.errorMsg = '请填写修改理由（必填）'
    return
  }

  const numVal = Number(value)
  if (field === 'target') {
    if (!ind.isManualTarget) {
      if (MANUAL_DEFAULT_CALC_TYPES.has(ind.calcType)) {
        ind.originalTargetValue = getIndicatorDefaultValue(ind)
      } else {
        ind.originalTargetValue = ind.autoTargetValue !== undefined
          ? ind.autoTargetValue
          : (isBlankMetric(ind.targetValue) ? null : Number(ind.targetValue))
      }
    }
    ind.targetValue = numVal
    ind.isManualTarget = true
    ind.targetModifyReason = cleanReason
  } else if (field === 'score') {
    if (!ind.isManualScore) {
      ind.originalScoreValue = !isBlankMetric(ind.formulaScore)
        ? Number(ind.formulaScore)
        : (isBlankMetric(ind.score) ? null : Number(ind.score))
    }
    ind.manualScoreValue = numVal
    ind.isManualScore = true
    ind.scoreModifyReason = cleanReason
  } else {
    if (!ind.isManualActual) {
      if (MANUAL_DEFAULT_CALC_TYPES.has(ind.calcType)) {
        ind.originalActualValue = getIndicatorDefaultValue(ind)
      } else {
        ind.originalActualValue = ind.autoActualValue !== undefined
          ? ind.autoActualValue
          : (isBlankMetric(ind.actualValue) ? null : Number(ind.actualValue))
      }
    }
    ind.actualValue = numVal
    ind.isManualActual = true
    ind.actualModifyReason = cleanReason
  }

  recalculateAllScores()
  saveLocalCompetitionDraft('已保存指标修正与理由并暂存本地草稿 (请记得点击保存至系统数据库)')
  closeIndicatorEditModal()
}

function restoreIndicatorField(ind, field) {
  if (!ind || isFinalLocked.value) return
  if (field === 'target') {
    if (ind.calcType === 'pipe_cutoff') {
      ind.targetValue = 100
    } else if (ind.autoTargetValue !== undefined) {
      ind.targetValue = ind.autoTargetValue
    } else if (ind.originalTargetValue !== undefined) {
      ind.targetValue = ind.originalTargetValue
    } else {
      ind.targetValue = null
    }
    ind.isManualTarget = false
    ind.targetModifyReason = ''
  } else if (field === 'score') {
    ind.isManualScore = false
    ind.manualScoreValue = null
    ind.scoreModifyReason = ''
    ind.originalScoreValue = null
  } else {
    if (MANUAL_DEFAULT_CALC_TYPES.has(ind.calcType)) {
      ind.actualValue = getIndicatorDefaultValue(ind)
    } else if (ind.autoActualValue !== undefined) {
      ind.actualValue = ind.autoActualValue
    } else if (ind.originalActualValue !== undefined) {
      ind.actualValue = ind.originalActualValue
    } else {
      ind.actualValue = null
    }
    ind.isManualActual = false
    ind.actualModifyReason = ''
  }
  recalculateAllScores()
  saveLocalCompetitionDraft('已还原指标原值并暂存本地草稿 (请记得点击保存至系统数据库)')
}

function restoreInModal() {
  const { ind, field } = indicatorEditModal.value
  if (!ind) return
  restoreIndicatorField(ind, field)
  closeIndicatorEditModal()
}

const manualDisqualifyModal = ref({
  visible: false,
  unit: null,
  reason: '',
})

function openManualDisqualifyModal(unit) {
  if (!unit || isFinalLocked.value) return
  manualDisqualifyModal.value = {
    visible: true,
    unit,
    reason: String(unit.manualDisqualifyReason || ''),
  }
}

function closeManualDisqualifyModal() {
  manualDisqualifyModal.value.visible = false
}

function confirmManualDisqualify() {
  if (isFinalLocked.value) return
  const unit = manualDisqualifyModal.value.unit
  if (!unit) return
  unit.isManualDisqualified = true
  unit.manualDisqualifyReason = String(manualDisqualifyModal.value.reason || '').trim()
  recalculateAllScores()
  saveLocalCompetitionDraft('已设置手动取消资格并暂存本地草稿 (请记得点击保存至系统数据库)')
  closeManualDisqualifyModal()
}

function restoreManualDisqualifyInModal() {
  if (isFinalLocked.value) return
  const unit = manualDisqualifyModal.value.unit
  if (!unit) return
  unit.isManualDisqualified = false
  unit.manualDisqualifyReason = ''
  recalculateAllScores()
  saveLocalCompetitionDraft('已恢复单位竞赛资格并暂存本地草稿 (请记得点击保存至系统数据库)')
  closeManualDisqualifyModal()
}

// 7. 严格按方案公式计算单个指标得分；若已直接锁定得分则优先返回人工锁定得分
function calculateSingleIndicatorScore(item) {
  if (!item) return null
  const weight = Number(item.weight)

  if (item.calcType === 'complaint_rank') {
    let formulaScore = null
    if (!isBlankMetric(item.actualValue)) {
      formulaScore = item.formulaScore != null
        ? Number(item.formulaScore)
        : (item.score != null && !item.isManualScore ? Number(item.score) : 20.0)
    }
    item.formulaScore = formulaScore
    if (item.isManualScore && !isBlankMetric(item.manualScoreValue)) {
      item.score = Number(item.manualScoreValue)
      return item.score
    }
    item.score = formulaScore
    return formulaScore
  }

  let formulaScore = null
  const hasBlankActual = isBlankMetric(item.actualValue)
  const hasInvalidTarget = item.hasTarget && (isBlankMetric(item.targetValue) || Number(item.targetValue) <= 0)

  if (!hasBlankActual && !hasInvalidTarget) {
    const target = Number(item.targetValue)
    const actual = Number(item.actualValue)
    let score = 0

    switch (item.calcType) {
      case 'energy_saving': {
        // 完成率 = 1 + (目标值 - 完成值) / 目标值；超出/降低 1 个百分点加减 1 分；上限 120%
        const rate = 1 + (target - actual) / target
        const diffPercent = (rate - 1.0) * 100
        score = Math.max(0, Math.min(weight * 1.2, weight + diffPercent * 1.0))
        break
      }
      case 'energy_saving_half': {
        // 供热公司主城区耗标煤总量、热单耗：完成率超出/降低 1 个百分点按 0.5 分加减；上限 120%
        const rate = 1 + (target - actual) / target
        const diffPercent = (rate - 1.0) * 100
        score = Math.max(0, Math.min(weight * 1.2, weight + diffPercent * 0.5))
        break
      }
      case 'consumption': {
        // 单耗/水耗：得分 = 完成率 × 权重分；完成率 = 1 + (目标 - 完成) / 目标；上限 120%
        const rate = 1 + (target - actual) / target
        score = Math.max(0, Math.min(weight * 1.2, rate * weight))
        break
      }
      case 'spot_price': {
        // 现货电价：完成率 = 现货均价 / (统一结算点 × 1.05)；每超减 3 个百分点加减 1 分；上限 120%
        const rate = actual / target
        const diffPercent = (rate - 1.0) * 100
        score = Math.max(0, Math.min(weight * 1.2, weight + (diffPercent / 3.0) * 1.0))
        break
      }
      case 'efficiency': {
        // 全厂热效率：完成率 = 1 + (完成 - 目标) / 目标；每超减 1 个百分点加减 2 分；上限 110%
        const rate = 1 + (actual - target) / target
        const diffPercent = (rate - 1.0) * 100
        score = Math.max(0, Math.min(weight * 1.1, weight + diffPercent * 2.0))
        break
      }
      case 'shutdown': {
        // 非计划停机停炉：目标 0 次得 10 分，发生 1 次扣 5 分
        const times = Math.max(0, actual)
        score = Math.max(0, weight - times * 5)
        break
      }
      case 'civic': {
        // 安全文明生产：完成值直接为“实际评定得分”，满分 10 分（0~10分）
        score = Math.max(0, Math.min(weight, actual))
        break
      }
      case 'pipe_cutoff': {
        // 停供断管率：计划值（默认100%）得满分，每低 1% 扣 1 分；低于 95% 得 0 分
        const baseTarget = target > 0 ? target : 100.0
        if (actual < 95.0) {
          score = 0
        } else {
          const gap = Math.max(0, baseTarget - actual)
          score = Math.max(0, weight - gap * 1.0)
        }
        break
      }
      default:
        score = weight
    }
    formulaScore = score
  }

  item.formulaScore = formulaScore
  if (item.isManualScore && !isBlankMetric(item.manualScoreValue)) {
    item.score = Number(item.manualScoreValue)
    return item.score
  }
  item.score = formulaScore
  return formulaScore
}

// 8.0 安全考核台账辅助函数
const VALID_SAFETY_CATEGORIES = new Set(['civic', 'shutdown', 'general_accident', 'major_accident'])

function hasShutdownIndicator(unit) {
  if (!unit || !Array.isArray(unit.indicators)) return false
  return unit.indicators.some((i) => i && i.calcType === 'shutdown')
}

function getUnitSafetyRecords(unit) {
  if (!unit || !Array.isArray(unit.safetyRecords)) return []
  return unit.safetyRecords
}

function getUnitSafetySummary(unit) {
  const records = getUnitSafetyRecords(unit)
  const allowShutdown = hasShutdownIndicator(unit)
  const shutdownItems = allowShutdown ? records.filter((r) => r && r.category === 'shutdown') : []
  const civicItems = records.filter((r) => r && r.category === 'civic')
  const generalAccidentItems = records.filter((r) => r && r.category === 'general_accident')
  const majorAccidentItems = records.filter((r) => r && r.category === 'major_accident')

  const shutdownCount = shutdownItems.length
  const shutdownDeduct = shutdownCount * 5
  const shutdownActualDeduct = Math.min(10, shutdownDeduct)
  const shutdownScore = Math.max(0, 10 - shutdownActualDeduct)

  const civicCount = civicItems.length
  const civicDeduct = civicCount * 1
  const civicActualDeduct = Math.min(10, civicDeduct)
  const civicScore = Math.max(0, 10 - civicActualDeduct)

  const generalAccidentCount = generalAccidentItems.length
  const generalAccidentDeduct = generalAccidentCount * 10
  const majorAccidentCount = majorAccidentItems.length

  const totalDeduct = shutdownDeduct + civicDeduct + generalAccidentDeduct
  const totalEffectiveDeduct = shutdownActualDeduct + civicActualDeduct + generalAccidentDeduct

  return {
    totalRecordCount: shutdownCount + civicCount + generalAccidentCount + majorAccidentCount,
    shutdownItems,
    shutdownCount,
    shutdownDeduct,
    shutdownActualDeduct,
    shutdownScore,
    civicItems,
    civicCount,
    civicDeduct,
    civicActualDeduct,
    civicScore,
    generalAccidentItems,
    generalAccidentCount,
    generalAccidentDeduct,
    generalAccidentText: generalAccidentItems.map((i) => i.description).filter(Boolean).join('；'),
    majorAccidentItems,
    majorAccidentCount,
    majorAccidentText: majorAccidentItems.map((i) => i.description).filter(Boolean).join('；'),
    totalDeduct,
    totalEffectiveDeduct,
  }
}

function syncUnitSafetyIndicators(unit) {
  if (!unit) return
  if (!Array.isArray(unit.safetyRecords)) {
    unit.safetyRecords = []
  }
  const summary = getUnitSafetySummary(unit)

  // 1) 同步非计划停炉停机（台账联动项不标记为“人工调整”）
  if (Array.isArray(unit.indicators)) {
    const shutdownInd = unit.indicators.find((i) => i && i.calcType === 'shutdown')
    if (shutdownInd) {
      shutdownInd.actualValue = summary.shutdownCount
      shutdownInd.isManualActual = false
      shutdownInd.sourceLabel = summary.shutdownCount > 0
        ? `安全考核台账 (${summary.shutdownCount}次)`
        : '安全考核台账 (默认0次)'
    }
  }

  // 2) 同步安全文明生产（台账联动项不标记为“人工调整”）
  const civic = getCivicIndicator(unit)
  if (civic) {
    civic.actualValue = summary.civicScore
    civic.isManualActual = false
    civic.sourceLabel = summary.civicCount > 0
      ? `安全考核台账 (扣${summary.civicCount}分)`
      : '安全考核台账 (基准满分10分)'
  }

  // 3) 同步安全环保事故状态（联动运行安全与民生一票否决核查）
  unit.generalAccidentCount = summary.generalAccidentCount
  unit.hasGeneralAccident = summary.generalAccidentCount > 0
  unit.hasMajorAccident = summary.majorAccidentCount > 0
}

function getSafetyCategoryImpactText(category) {
  switch (category) {
    case 'shutdown':
      return '-5 分/次'
    case 'civic':
      return '-1 分/条'
    case 'general_accident':
      return '-10 分'
    case 'major_accident':
      return '一票否决'
    default:
      return '-'
  }
}

function getSafetyCategoryBadgeClass(category) {
  switch (category) {
    case 'shutdown':
      return 'impact-amber'
    case 'civic':
      return 'impact-purple'
    case 'general_accident':
      return 'impact-orange'
    case 'major_accident':
      return 'impact-red'
    default:
      return ''
  }
}

function getSafetyDescriptionPlaceholder(category) {
  switch (category) {
    case 'shutdown':
      return '例如：启动#4汽炉，并汽后发现并汽门漏泄，#4炉停运消缺'
    case 'civic':
      return '例如：工作票措施执行不到位，现场未挂“禁止操作”牌'
    case 'general_accident':
      return '请简述一般安全环保事故经过与定性依据'
    case 'major_accident':
      return '请简述较大及以上安全环保事故情况（触发当月一票否决）'
    default:
      return '请输入具体情况说明'
  }
}

// 8. 重新核算各单位总分与红线资格
function recalculateAllScores() {
  if (!unitsData.value || !Array.isArray(unitsData.value)) return

  // 0) 先将各单位安全考核台账实时同步至测算台指标与事故红线状态
  unitsData.value.forEach((unit) => {
    syncUnitSafetyIndicators(unit)
  })

  // 1) 投诉率动态横向排名赋分：第1名20分，每降1名扣2分
  // 仅针对具备有效投诉率实际值的参评单位排序（排除北海、香海等纯热源电厂）
  const unitsWithComplaints = unitsData.value
    .filter((u) => {
      if (!u || !u.indicators) return false
      const cItem = u.indicators.find((i) => i && i.calcType === 'complaint_rank')
      return cItem && !isBlankMetric(cItem.actualValue)
    })
    .map((u) => {
      const cItem = u.indicators.find((i) => i && i.calcType === 'complaint_rank')
      return { code: u.code, val: Number(cItem.actualValue) }
    })
    .sort((a, b) => a.val - b.val)

  unitsWithComplaints.forEach((item, rIdx) => {
    const u = unitsData.value.find((x) => x.code === item.code)
    if (u && u.indicators) {
      const cItem = u.indicators.find((i) => i && i.calcType === 'complaint_rank')
      if (cItem) {
        // 投诉最终计分：基础排名分；进入红榜则 +5 分；进入黑榜仍按排名基础分计入总分（仅最终取消奖金资格）
        const baseRankScore = Math.max(0, 20.0 - rIdx * 2.0)
        const redBonus = u.isRedListed ? 5.0 : 0.0
        const finalComplaintScore = baseRankScore + redBonus
        cItem.baseRankScore = baseRankScore
        cItem.formulaScore = finalComplaintScore
        cItem.score = (cItem.isManualScore && !isBlankMetric(cItem.manualScoreValue))
          ? Number(cItem.manualScoreValue)
          : finalComplaintScore
      }
    }
  })

  // 2) 逐个单位汇总计算
  unitsData.value.forEach((unit) => {
    let total = 0
    let pendingCount = 0
    if (unit.indicators) {
      unit.indicators.forEach((ind) => {
        if (ind) {
          const indScore = calculateSingleIndicatorScore(ind)
          if (indScore === null) {
            pendingCount += 1
          } else {
            total += indScore
          }
        }
      })
    }

    // 联动同步安全文明生产实际得分
    const civic = getCivicIndicator(unit)
    if (civic) {
      if (isBlankMetric(civic.actualValue)) {
        civic.score = null
      } else {
        const val = Number(civic.actualValue)
        civic.score = Math.max(0, Math.min(10, val))
      }
    }

    // 仅扣减一般事故分数（每起一般事故扣10分）；红榜 +5 分已直接计入“服务投诉率”指标得分，不在此重复加分
    const generalCnt = Number(unit.generalAccidentCount || (unit.hasGeneralAccident ? 1 : 0))
    if (generalCnt > 0) {
      total -= generalCnt * 10.0
    }

    unit.pendingCount = pendingCount
    unit.score = Math.max(0, total)
  })

  // 3) 按照分数进行初步排名；仅当全网所有单位指标均已出数时，才判定“末位且低于85分”淘汰
  const allComplete = unitsData.value.every((u) => (u.pendingCount || 0) === 0)
  const sortedByScore = [...unitsData.value].sort((a, b) => (b.score ?? 0) - (a.score ?? 0))
  const lastUnit = sortedByScore[sortedByScore.length - 1]

  unitsData.value.forEach((unit) => {
    let isEligible = true
    let reason = ''

    if (unit.hasMajorAccident) {
      isEligible = false
      reason = '重大事故(一票否决)'
    } else if (unit.isBlackListed) {
      isEligible = false
      reason = '投诉黑榜(取消资格)'
    } else if (unit.isManualDisqualified) {
      isEligible = false
      const cleanReason = String(unit.manualDisqualifyReason || '').trim()
      reason = cleanReason ? `手动取消(${cleanReason})` : '手动取消资格'
    } else if (allComplete && lastUnit && unit.code === lastUnit.code && (unit.score ?? 0) < 85.0) {
      isEligible = false
      reason = '末位且<85分(淘汰)'
    }

    const baseReward = isEligible
      ? Math.round(((unit.baseAmount ?? 0) * ((unit.score ?? 0) / 100.0)) / 5) * 5
      : 0
    if (!Array.isArray(unit.extraRewards)) {
      unit.extraRewards = []
    }
    const extraRewardTotal = unit.extraRewards.reduce((sum, item) => {
      if (!item || !isExtraRewardApproved(item) || isBlankMetric(item.amount)) return sum
      return sum + Number(item.amount)
    }, 0)

    unit.eligible = isEligible
    unit.disqualifyReason = reason
    unit.baseReward = baseReward
    unit.extraRewardTotal = extraRewardTotal
    unit.calculatedReward = baseReward + extraRewardTotal
  })
}

function normalizeLoadedUnits(list) {
  if (!Array.isArray(list)) return
  list.forEach((u) => {
    if (!u) return
    if (!Array.isArray(u.extraRewards)) {
      u.extraRewards = []
    } else {
      u.extraRewards = u.extraRewards
        .filter((item) => item && typeof item === 'object')
        .map((item) => {
          const approvalStatus = getExtraRewardStatus(item)
          return {
            title: String(item.title ?? ''),
            reason: String(item.reason ?? ''),
            amount:
              item.amount === '' || item.amount === null || item.amount === undefined || Number.isNaN(Number(item.amount))
                ? null
                : Number(item.amount),
            remark: String(item.remark ?? ''),
            approvalStatus,
            approved: approvalStatus !== 'rejected',
          }
        })
    }
    u.isManualDisqualified = Boolean(u.isManualDisqualified)
    u.manualDisqualifyReason = String(u.manualDisqualifyReason || '')
    if (Array.isArray(u.indicators)) {
      u.indicators.forEach((ind) => {
        if (!ind) return
        if (ind.calcType === 'shutdown' || ind.calcType === 'civic') {
          ind.isManualActual = false
          ind.isManualTarget = false
          ind.isManualScore = false
          ind.manualScoreValue = null
        } else {
          ind.isManualActual = Boolean(ind.isManualActual)
          ind.isManualTarget = Boolean(ind.isManualTarget)
          ind.isManualScore = Boolean(ind.isManualScore)
          ind.actualModifyReason = String(ind.actualModifyReason || '')
          ind.targetModifyReason = String(ind.targetModifyReason || '')
          ind.scoreModifyReason = String(ind.scoreModifyReason || '')
        }
      })
    }

    const allowShutdown = hasShutdownIndicator(u)
    if (Array.isArray(u.safetyRecords)) {
      u.safetyRecords = u.safetyRecords
        .filter((r) => r && typeof r === 'object')
        .map((r) => {
          let cat = VALID_SAFETY_CATEGORIES.has(r.category) ? r.category : 'civic'
          if (cat === 'shutdown' && !allowShutdown) {
            cat = 'civic'
          }
          return {
            category: cat,
            description: String(r.description || ''),
          }
        })
    } else {
      // 兼容旧版归档：若历史记录尚无 safetyRecords 字段，将既有非停/安全文明/事故状态平滑迁移为台账条目
      const migrated = []
      if (allowShutdown) {
        const shutdownInd = (u.indicators || []).find((i) => i && i.calcType === 'shutdown')
        const shutdownTimes = shutdownInd && !isBlankMetric(shutdownInd.actualValue)
          ? Math.max(0, Math.round(Number(shutdownInd.actualValue)))
          : 0
        for (let k = 0; k < shutdownTimes; k++) {
          migrated.push({ category: 'shutdown', description: '历史归档：非计划停炉停机' })
        }
      }
      const civicInd = (u.indicators || []).find((i) => i && (i.calcType === 'civic' || i.name === '安全文明生产'))
      if (civicInd && !isBlankMetric(civicInd.actualValue) && Number(civicInd.actualValue) < 10) {
        const deductItems = Math.max(0, Math.round(10 - Number(civicInd.actualValue)))
        for (let k = 0; k < deductItems; k++) {
          migrated.push({ category: 'civic', description: '历史归档：安全文明生产扣分' })
        }
      }
      if (u.hasGeneralAccident) {
        migrated.push({ category: 'general_accident', description: '历史归档：一般安全环保事故' })
      }
      if (u.hasMajorAccident) {
        migrated.push({ category: 'major_accident', description: '历史归档：较大及以上安全环保事故' })
      }
      u.safetyRecords = migrated
    }
  })
}

function addSafetyRecordItem(unit, defaultCategory = 'civic') {
  if (!unit || isFinalLocked.value) return
  if (!Array.isArray(unit.safetyRecords)) {
    unit.safetyRecords = []
  }
  const cat = defaultCategory === 'shutdown' && !hasShutdownIndicator(unit)
    ? 'civic'
    : (VALID_SAFETY_CATEGORIES.has(defaultCategory) ? defaultCategory : 'civic')
  unit.safetyRecords.push({
    category: cat,
    description: '',
  })
  onSafetyRecordChange()
}

function removeSafetyRecordItem(unit, idx) {
  if (!unit || !Array.isArray(unit.safetyRecords) || isFinalLocked.value) return
  unit.safetyRecords.splice(idx, 1)
  onSafetyRecordChange()
}

function onSafetyRecordChange() {
  if (isFinalLocked.value) return
  recalculateAllScores()
  saveLocalCompetitionDraft('已更新安全考核台账并暂存本地草稿 (请记得点击保存至系统数据库)')
}

const safetyLedgerViewMode = ref('entry') // 'entry' | 'summary'

function scrollToSafetyUnit(code) {
  const el = document.getElementById(`safety-unit-card-${code}`)
  if (el) {
    el.scrollIntoView({ behavior: 'smooth', block: 'start' })
  }
}

function goToSafetyLedger(code) {
  activeTab.value = 'safety_ledger'
  safetyLedgerViewMode.value = 'entry'
  setTimeout(() => {
    scrollToSafetyUnit(code)
  }, 100)
}

function goToComplaintsTab() {
  activeTab.value = 'complaints'
}

function scrollToExtraUnit(code) {
  const targetId = code === 'custom' ? 'extra-unit-card-custom' : `extra-unit-card-${code}`
  const el = document.getElementById(targetId)
  if (el) {
    el.scrollIntoView({ behavior: 'smooth', block: 'start' })
  }
}

function toggleComplaintListFlag(unit, field) {
  if (!unit || isFinalLocked.value) return
  unit[field] = !unit[field]
  recalculateAllScores()
  saveLocalCompetitionDraft('已更新民心网红黑榜状态并暂存本地草稿 (请记得点击保存至系统数据库)')
}

function addExtraRewardItem(unit) {
  if (!unit || isFinalLocked.value) return
  if (!Array.isArray(unit.extraRewards)) {
    unit.extraRewards = []
  }
  unit.extraRewards.push({
    title: '',
    reason: '',
    amount: null,
    remark: '',
    approvalStatus: 'pending',
    approved: true,
  })
  onExtraRewardChange()
}

function removeExtraRewardItem(unit, idx) {
  if (!unit || !Array.isArray(unit.extraRewards) || isFinalLocked.value) return
  unit.extraRewards.splice(idx, 1)
  onExtraRewardChange()
}

function addCustomExtraRewardItem() {
  if (isFinalLocked.value) return
  customExtraRewards.value.push({
    unitName: '',
    title: '',
    reason: '',
    amount: null,
    remark: '',
    approvalStatus: 'pending',
    approved: true,
  })
  onExtraRewardChange()
}

function setExtraRewardStatus(item, nextStatus) {
  if (!item || isFinalLocked.value) return
  const normalized = nextStatus === 'approved' || nextStatus === 'rejected' ? nextStatus : 'pending'
  item.approvalStatus = normalized
  item.approved = normalized !== 'rejected'
  onExtraRewardChange()
}

function getUnitPendingExtraCount(unit) {
  if (!unit || !Array.isArray(unit.extraRewards)) return 0
  return unit.extraRewards.filter((item) => item && getExtraRewardStatus(item) === 'pending').length
}

function getUnitUnapprovedExtraCount(unit) {
  if (!unit || !Array.isArray(unit.extraRewards)) return 0
  return unit.extraRewards.filter((item) => item && getExtraRewardStatus(item) === 'rejected').length
}

function getUnitExtraRewardTooltip(unit) {
  if (!unit || !Array.isArray(unit.extraRewards) || unit.extraRewards.length === 0) {
    return ''
  }
  return unit.extraRewards
    .filter((it) => it && (it.title || it.reason || !isBlankMetric(it.amount) || it.remark))
    .map((it, idx) => {
      const status = getExtraRewardStatus(it)
      const statusTag = status === 'rejected' ? '[未批准·不计入] ' : (status === 'pending' ? '[待批准] ' : '')
      const title = String(it.title || '').trim() || '专项嘉奖'
      const amt = !isBlankMetric(it.amount) ? `¥${Math.round(Number(it.amount)).toLocaleString()}` : '¥0'
      const reason = String(it.reason || '').trim()
      const reasonPreview = reason ? `：${reason.length > 60 ? `${reason.slice(0, 60)}...` : reason}` : ''
      const remark = String(it.remark || '').trim()
      const remarkPart = remark ? `（${remark}）` : ''
      return `${idx + 1}. ${statusTag}${title} ${amt}${remarkPart}${reasonPreview}`
    })
    .join('\n')
}

function removeCustomExtraRewardItem(idx) {
  if (!Array.isArray(customExtraRewards.value) || isFinalLocked.value) return
  customExtraRewards.value.splice(idx, 1)
  onExtraRewardChange()
}

function resizeTextareaEl(el) {
  if (!el || typeof el.scrollHeight !== 'number') return
  el.style.height = 'auto'
  el.style.height = `${Math.max(76, el.scrollHeight + 2)}px`
}

function resizeAllExtraTextareas() {
  if (typeof document === 'undefined') return
  document.querySelectorAll('.extra-textarea').forEach((el) => resizeTextareaEl(el))
}

const vAutoResize = {
  mounted(el) {
    nextTick(() => resizeTextareaEl(el))
  },
  updated(el) {
    nextTick(() => resizeTextareaEl(el))
  },
}

function onExtraRewardReasonInput(event) {
  if (event && event.target) {
    resizeTextareaEl(event.target)
  }
  onExtraRewardChange()
}

function onExtraRewardChange() {
  if (isFinalLocked.value) return
  recalculateAllScores()
  saveLocalCompetitionDraft('已更新额外嘉奖项目并暂存本地草稿 (请记得点击保存至系统数据库)')
}

// 9. 获取特定单位当前名次
function getUnitRank(targetUnit) {
  if (!targetUnit || !unitsData.value) return 1
  const sorted = [...unitsData.value].sort((a, b) => (b.score ?? 0) - (a.score ?? 0))
  const idx = sorted.findIndex((u) => u.code === targetUnit.code)
  return idx >= 0 ? idx + 1 : 1
}

// 9.1 综合排名排行榜列表
const leaderboardUnits = computed(() => {
  return [...unitsData.value].sort((a, b) => (b.score ?? 0) - (a.score ?? 0))
})

// 9.2 各单位垂直卡片折叠/展开状态管理
const unitExpandedMap = ref({
  BeiHai: true,
  XiangHai: true,
  GongRe: true,
  JinZhou: true,
  BeiFang: true,
  JinPu: true,
  ZhuangHe: true,
})

function toggleUnitExpand(code) {
  unitExpandedMap.value[code] = !unitExpandedMap.value[code]
}

function expandAllUnits() {
  Object.keys(unitExpandedMap.value).forEach((k) => {
    unitExpandedMap.value[k] = true
  })
}

function collapseAllUnits() {
  Object.keys(unitExpandedMap.value).forEach((k) => {
    unitExpandedMap.value[k] = false
  })
}

function scrollToUnit(code) {
  unitExpandedMap.value[code] = true
  const el = document.getElementById(`unit-card-${code}`)
  if (el) {
    el.scrollIntoView({ behavior: 'smooth', block: 'start' })
  }
}

function goToUnitScoring(code) {
  activeTab.value = 'calculation'
  setTimeout(() => {
    scrollToUnit(code)
  }, 100)
}

// 9.3 获取运营指标列表（过滤掉空项与安全文明指标）
function getOperationalIndicators(unit) {
  if (!unit || !Array.isArray(unit.indicators)) return []
  return unit.indicators.filter((ind) => ind && ind.calcType !== 'civic')
}

// 9.4 计算运营指标达成率文本
function getIndicatorRate(item) {
  if (!item || !item.hasTarget || isBlankMetric(item.targetValue) || isBlankMetric(item.actualValue)) return '-'
  const target = Number(item.targetValue)
  const actual = Number(item.actualValue)
  if (target <= 0) return '-'
  if (item.calcType === 'energy_saving' || item.calcType === 'energy_saving_half' || item.calcType === 'consumption') {
    const rate = (1 + (target - actual) / target) * 100
    return `${rate.toFixed(1)}%`
  }
  if (item.calcType === 'spot_price') {
    const rate = (actual / target) * 100
    return `${rate.toFixed(1)}%`
  }
  if (item.calcType === 'efficiency') {
    const rate = (1 + (actual - target) / target) * 100
    return `${rate.toFixed(1)}%`
  }
  if (item.calcType === 'pipe_cutoff') {
    return target > 0 ? `${((actual / target) * 100).toFixed(1)}%` : `${actual.toFixed(1)}%`
  }
  return '-'
}

// 9.5 获取指标计分规则精炼描述
function getIndicatorRuleSummary(item, unit = null) {
  if (!item) return ''
  switch (item.calcType) {
    case 'energy_saving':
      return '超降1%加减1分，上限120%'
    case 'energy_saving_half':
      return '超降1%加减0.5分，上限120%'
    case 'consumption':
      return '完成率×权重分，上限120%'
    case 'spot_price':
      return '超降3%加减1分，上限120%'
    case 'efficiency':
      return '超降1%加减2分，上限110%'
    case 'shutdown':
      return '基准0次，非停一次扣5分'
    case 'pipe_cutoff':
      return '低1%扣1分，<95%得0分'
    case 'complaint_rank':
      return unit && unit.isRedListed
        ? '横向排名第1名20分，降1名扣2分（红榜+5）'
        : '横向排名第1名20分，降1名扣2分'
    default:
      return '依方案标准核算'
  }
}

const totalBaseReward = computed(() => {
  return unitsData.value.reduce((acc, u) => acc + (u.baseReward || 0), 0)
})

const unitsExtraRewardTotal = computed(() => {
  return unitsData.value.reduce((acc, u) => acc + (u.extraRewardTotal || 0), 0)
})

const customExtraRewardTotal = computed(() => {
  return customExtraRewards.value.reduce((acc, item) => {
    if (!item || !isExtraRewardApproved(item) || isBlankMetric(item.amount)) return acc
    return acc + Number(item.amount)
  }, 0)
})

const customExtraGroupedUnits = computed(() => {
  const groupMap = new Map()
  customExtraRewards.value.forEach((item) => {
    if (!item) return
    const unitName = String(item.unitName || '').trim()
    const title = String(item.title || '').trim()
    const reason = String(item.reason || '').trim()
    const hasAmount = !isBlankMetric(item.amount)
    if (!unitName && !title && !reason && !hasAmount) return
    const approvalStatus = getExtraRewardStatus(item)
    const approved = approvalStatus !== 'rejected'
    const resolvedName = unitName || '未命名其他单位'
    if (!groupMap.has(resolvedName)) {
      groupMap.set(resolvedName, {
        unitName: resolvedName,
        totalAmount: 0,
        approvedCount: 0,
        items: [],
      })
    }
    const grp = groupMap.get(resolvedName)
    const amt = hasAmount ? Number(item.amount) : 0
    if (approved) {
      grp.totalAmount += amt
      grp.approvedCount += 1
    }
    grp.items.push({
      title: title || '其他专项嘉奖',
      reason,
      amount: amt,
      remark: String(item.remark || '').trim(),
      approvalStatus,
      approved,
    })
  })
  return Array.from(groupMap.values())
})

const approvedCustomExtraGroupedUnits = computed(() => {
  return customExtraGroupedUnits.value.filter((g) => g.approvedCount > 0)
})

const customPendingExtraCount = computed(() => {
  return customExtraRewards.value.filter((r) => r && getExtraRewardStatus(r) === 'pending').length
})

const customUnapprovedExtraCount = computed(() => {
  return customExtraRewards.value.filter((r) => r && getExtraRewardStatus(r) === 'rejected').length
})

const totalExtraReward = computed(() => {
  return unitsExtraRewardTotal.value + customExtraRewardTotal.value
})

const extraRewardUnitCount = computed(() => {
  const standardCount = unitsData.value.filter(
    (u) => Array.isArray(u.extraRewards) && u.extraRewards.some((r) => r && ((r.title && r.title.trim()) || (r.reason && r.reason.trim()) || !isBlankMetric(r.amount))),
  ).length
  return standardCount + customExtraGroupedUnits.value.length
})

const unitsPendingExtraCount = computed(() => {
  return unitsData.value.reduce((acc, u) => acc + getUnitPendingExtraCount(u), 0)
})

const extraRewardPendingCount = computed(() => {
  return unitsPendingExtraCount.value + customPendingExtraCount.value
})

const extraRewardApprovedCount = computed(() => {
  const standardApproved = unitsData.value.reduce(
    (acc, u) => acc + (Array.isArray(u.extraRewards) ? u.extraRewards.filter((r) => r && getExtraRewardStatus(r) === 'approved').length : 0),
    0,
  )
  const customApproved = customExtraRewards.value.filter((r) => r && getExtraRewardStatus(r) === 'approved').length
  return standardApproved + customApproved
})

const extraRewardUnapprovedCount = computed(() => {
  const standardRejected = unitsData.value.reduce(
    (acc, u) => acc + (Array.isArray(u.extraRewards) ? u.extraRewards.filter((r) => r && getExtraRewardStatus(r) === 'rejected').length : 0),
    0,
  )
  return standardRejected + customUnapprovedExtraCount.value
})

const extraRewardItemCount = computed(() => {
  const standardItems = unitsData.value.reduce((acc, u) => acc + (Array.isArray(u.extraRewards) ? u.extraRewards.length : 0), 0)
  return standardItems + customExtraRewards.value.length
})

const totalSafetyRecordCount = computed(() => {
  return unitsData.value.reduce((acc, u) => acc + getUnitSafetySummary(u).totalRecordCount, 0)
})

const safetyLedgerStats = computed(() => {
  let civicUnitCount = 0
  let civicCount = 0
  let shutdownCount = 0
  let shutdownDeduct = 0
  let generalCount = 0
  let majorCount = 0
  unitsData.value.forEach((u) => {
    const s = getUnitSafetySummary(u)
    if (s.civicCount > 0) civicUnitCount += 1
    civicCount += s.civicCount
    shutdownCount += s.shutdownCount
    shutdownDeduct += s.shutdownActualDeduct
    generalCount += s.generalAccidentCount
    majorCount += s.majorAccidentCount
  })
  return {
    civicUnitCount,
    civicCount,
    shutdownCount,
    shutdownDeduct,
    generalCount,
    majorCount,
  }
})

const totalSimulatedReward = computed(() => {
  return unitsData.value.reduce((acc, u) => acc + (u.calculatedReward || 0), 0) + customExtraRewardTotal.value
})

const disqualifiedCount = computed(() => {
  return unitsData.value.filter((u) => !u.eligible).length
})

// 投诉率横向排名专用列表（5家参评供热单位）
const complaintRankingList = computed(() => {
  if (!unitsData.value || !Array.isArray(unitsData.value)) return []
  const list = []
  unitsData.value.forEach((unit) => {
    if (unit && unit.indicators) {
      const cItem = unit.indicators.find((i) => i && i.calcType === 'complaint_rank')
      if (cItem) {
        const baseScore =
          cItem.baseRankScore !== undefined && cItem.baseRankScore !== null
            ? Number(cItem.baseRankScore)
            : Math.max(0, Number(cItem.score || 0) - (unit.isRedListed ? 5 : 0))
        // 进入黑榜时仍保留排名基础分并计入总分（仅取消当月奖金资格）；进入红榜时在基础分基础上 +5 分
        const finalScore =
          cItem.score !== undefined && cItem.score !== null
            ? Number(cItem.score)
            : baseScore + (unit.isRedListed ? 5 : 0)
        list.push({
          unitCode: unit.code,
          unitName: unit.name,
          unitType: unit.type,
          actualValue: Number(cItem.actualValue || 0),
          unit: cItem.unit || '件/万㎡',
          score: baseScore,
          finalScore: finalScore,
          weight: cItem.weight || 20,
          isBlackListed: !!unit.isBlackListed,
          isRedListed: !!unit.isRedListed,
          eligible: unit.eligible,
          disqualifyReason: unit.disqualifyReason,
          rawItem: cItem,
          rawUnit: unit,
        })
      }
    }
  })
  // 从小到大升序排序（投诉率越低越好）
  list.sort((a, b) => a.actualValue - b.actualValue)
  return list.map((item, idx) => ({
    ...item,
    rank: idx + 1,
  }))
})

const averageComplaintRate = computed(() => {
  if (!complaintRankingList.value || complaintRankingList.value.length === 0) return '0.00'
  const sum = complaintRankingList.value.reduce((acc, i) => acc + (i.actualValue || 0), 0)
  return (sum / complaintRankingList.value.length).toFixed(3)
})

const maxComplaintRate = computed(() => {
  if (!complaintRankingList.value || complaintRankingList.value.length === 0) return 0.3
  return Math.max(...complaintRankingList.value.map((i) => i.actualValue || 0), 0.25)
})

const complaintBlackListCount = computed(() => {
  return complaintRankingList.value.filter((i) => i.isBlackListed).length
})

const complaintRedListCount = computed(() => {
  return complaintRankingList.value.filter((i) => i.isRedListed).length
})

// 10. 操作与持久化（系统数据库直连 + 本地兜底）
const isFetchingAuto = ref(false)
const isSavingRecord = ref(false)
const isPublishingFinal = ref(false)
const isUnlockingFinal = ref(false)
const isExportingExcel = ref(false)
const isLoadingSeasonRecords = ref(false)
const recordStatus = ref('default') // 'default' | 'fetched' | 'saved' | 'final' | 'draft'
const recordStatusNote = ref('')
const isFinalLocked = computed(() => recordStatus.value === 'final')

const SEASON_MONTHS = ['2026-11', '2026-12', '2027-01', '2027-02', '2027-03']
const seasonRecordsPayload = ref({
  months: SEASON_MONTHS,
  records: SEASON_MONTHS.map((m) => ({
    month: m,
    exists: false,
    status: 'unrecorded',
    base_reward: 0,
    extra_reward: 0,
    total_reward: 0,
    disqualified_count: 0,
    published_at: null,
    updated_at: null,
    units: [],
  })),
  final_summary: { count: 0, base_reward: 0, extra_reward: 0, total_reward: 0 },
  all_saved_summary: { count: 0, base_reward: 0, extra_reward: 0, total_reward: 0 },
})

const recordStatusClass = computed(() => {
  switch (recordStatus.value) {
    case 'final': return 'status-final'
    case 'saved': return 'status-saved'
    case 'fetched': return 'status-fetched'
    case 'draft': return 'status-draft'
    default: return 'status-default'
  }
})

function matchExtractedIndicator(ind, uExt) {
  if (!ind || !uExt) return null
  if (ind.name.includes('标煤')) return uExt.coal_consumption || null
  if (ind.name === '厂内水耗量') return uExt.water_consumption || null
  if (ind.name === '现货电价') return uExt.spot_price || null
  if (ind.name === '全厂热效率') return uExt.heat_efficiency || null
  if (ind.name === '外购热量') return uExt.purchased_heat || null
  if (ind.name === '供暖热单耗') return uExt.heat_unit_consumption || null
  if (ind.name === '供暖电单耗') return uExt.elec_unit_consumption || null
  if (ind.name === '供暖水单耗') return uExt.water_unit_consumption || null
  if (ind.name === '服务投诉率') return uExt.service_complaint_rate || null
  if (ind.name === '非计划停炉停机') return uExt.unplanned_outage || null
  if (ind.name === '停供断管率') return uExt.pipe_break_rate || null
  if (ind.name === '安全文明生产') return uExt.safety_production || null
  return null
}

function applyYoyFieldsFromFetched(fetchedUnits) {
  if (!fetchedUnits || typeof fetchedUnits !== 'object') return
  unitsData.value.forEach((unit) => {
    const uExt = fetchedUnits[unit.code]
    if (!uExt || !Array.isArray(unit.indicators)) return
    unit.indicators.forEach((ind) => {
      if (!ind) return
      const extItem = matchExtractedIndicator(ind, uExt)
      if (!extItem) return
      ind.yoyActualValue = extItem.yoyActualValue ?? null
      ind.yoySource = extItem.yoySource || ''
    })
  })
}

async function ensureSamePeriodActualLoaded(monthVal) {
  if (!showSamePeriodActual.value) return
  if (!/^\d{4}-\d{2}$/.test(String(monthVal || ''))) return
  if (loadedYoyMonth.value === monthVal) return

  const hasAllYoyFields = unitsData.value.every(
    (unit) =>
      !Array.isArray(unit.indicators) ||
      unit.indicators.every((ind) => !ind || Object.prototype.hasOwnProperty.call(ind, 'yoyActualValue')),
  )
  if (hasAllYoyFields) {
    loadedYoyMonth.value = monthVal
    return
  }

  isLoadingSamePeriod.value = true
  try {
    const res = await fetchCompetitionAutoData(monthVal)
    if (res && res.ok && selectedMonth.value === monthVal) {
      applyYoyFieldsFromFetched(res.units || {})
      loadedYoyMonth.value = monthVal
    }
  } catch (err) {
    console.warn('按需加载同期完成值异常:', err)
  } finally {
    isLoadingSamePeriod.value = false
  }
}

watch(showSamePeriodActual, (enabled) => {
  if (enabled) {
    ensureSamePeriodActualLoaded(selectedMonth.value)
  }
})

async function applyAutoFetchData(monthVal, showSummaryModal = true) {
  if (!/^\d{4}-\d{2}$/.test(String(monthVal || ''))) {
    if (showSummaryModal) {
      alert('供暖期总评暂未启用，请选择具体考核月份（YYYY-MM）进行取数。')
    }
    return
  }

  isFetchingAuto.value = true
  try {
    const res = await fetchCompetitionAutoData(monthVal)
    if (!res || !res.ok) {
      throw new Error(res?.detail || '取数失败')
    }

    const fetchedUnits = res.units || {}
    let matchedIndicatorCount = 0
    let preservedManualCount = 0

    // 更新 7 家单位的数据
    unitsData.value.forEach((unit) => {
      const uExt = fetchedUnits[unit.code]
      if (!uExt || !Array.isArray(unit.indicators)) return

      unit.indicators.forEach((ind) => {
        if (!ind) return
        const extItem = matchExtractedIndicator(ind, uExt)

        if (extItem) {
          if (MANUAL_DEFAULT_CALC_TYPES.has(ind.calcType)) {
            if (ind.hasTarget) {
              ind.autoTargetValue = extItem.targetValue ?? 100
              if (ind.isManualTarget && !isBlankMetric(ind.targetValue)) {
                preservedManualCount++
              } else if (isBlankMetric(ind.targetValue) && !isBlankMetric(extItem.targetValue)) {
                ind.targetValue = extItem.targetValue
                ind.isManualTarget = false
              }
            }
            // 手动认定项仅在当前为空时填充默认值，避免覆盖已录入或已归档的事实认定数据
            if (isBlankMetric(ind.actualValue) && !isBlankMetric(extItem.actualValue)) {
              ind.actualValue = extItem.actualValue
              ind.isManualActual = false
            }
          } else {
            if (ind.hasTarget) {
              ind.autoTargetValue = extItem.targetValue ?? null
              if (ind.isManualTarget && !isBlankMetric(ind.targetValue)) {
                preservedManualCount++
              } else {
                ind.targetValue = extItem.targetValue ?? null
                ind.isManualTarget = false
              }
            }
            ind.autoActualValue = extItem.actualValue ?? null
            // 已标记人工调整的完成值不被二次自动取数覆盖
            if (ind.isManualActual && !isBlankMetric(ind.actualValue)) {
              preservedManualCount++
            } else {
              ind.actualValue = extItem.actualValue ?? null
              ind.isManualActual = false
            }
          }
          if (extItem.source) {
            ind.sourceLabel = extItem.source
          }
          ind.yoyActualValue = extItem.yoyActualValue ?? null
          ind.yoySource = extItem.yoySource || ''
          if (extItem.complaintCount !== undefined) {
            ind.complaintCount = extItem.complaintCount
            ind.heatingArea = extItem.heatingArea
          }
          matchedIndicatorCount++
        }
      })
    })

    loadedYoyMonth.value = monthVal
    recalculateAllScores()
    recordStatus.value = 'fetched'

    const spotTip = res.spot_latest_date
      ? `现货基准至 ${res.spot_latest_date}${res.spot_bill_latest_date ? ` / 账单加权至 ${res.spot_bill_latest_date}` : ' / 账单待导入'}`
      : '现货数据暂无'
    const manualTip = preservedManualCount > 0 ? `；已保留 ${preservedManualCount} 项人工调整完成值` : ''

    if (res.is_historical) {
      recordStatusNote.value = `【月报全面对接】：${selectedMonthLabel.value} 月报计划与实际值来自 monthly_data_show；${spotTip}${manualTip}`
    } else {
      recordStatusNote.value = `【实时项已联动 · 月报实际值待出数】：月度计划取自月报表，未结账前月报实际值留空；${spotTip}${manualTip}`
    }

    if (showSummaryModal) {
      // 弹窗提示抽取摘要
      const summaryMsg = [
        `【系统数据自动提取完成】`,
        `考核月份：${selectedMonthLabel.value}`,
        `月报记录匹配：${res.monthly_rows_matched || 0} 条`,
        `电力现货口径：${spotTip}`,
        `供热投诉匹配：${res.complaint_units_matched || 0} 家单位`,
        `指标对照回填：${matchedIndicatorCount} 项`,
        preservedManualCount > 0 ? `人工调整保留：${preservedManualCount} 项（琥珀色着色项未覆盖，如需还原可点单元格内 ↺）` : '',
        ``,
        res.is_historical
          ? `数据口径说明：【已结账月】月报能耗与单耗指标已从 monthly_data_show 提取计划与实际值；现货电价已按电力现货市场口径计算。`
          : `数据口径说明：【进行中当月】月度计划值取自月报表，月报实际完成值在月末出数前保持留空（不以日报累计替代）；北海/香海现货电价及供热投诉率已实时动态更新；手工项保留已有录入不被覆盖。`,
        ``,
        `您可以直接补充或调整数据，随后点击【保存至系统数据库】。`,
      ].filter((line, idx, arr) => line !== '' || arr[idx - 1] !== '').join('\n')
      alert(summaryMsg)
    }
  } catch (err) {
    if (showSummaryModal) {
      alert(`自动取数失败: ${err.message || err}`)
    } else {
      console.warn('静默自动取数异常:', err)
      recordStatus.value = 'default'
      recordStatusNote.value = '当前月份未归档，可点击【⚡ 从系统自动取数】快速提取'
    }
  } finally {
    isFetchingAuto.value = false
  }
}

async function handleAutoFetchData() {
  if (isFinalLocked.value) return
  await applyAutoFetchData(selectedMonth.value, true)
}

async function resetToDefaultData() {
  if (isFinalLocked.value) return
  if (!confirm(`确定重置【${selectedMonthLabel.value}】的手工认定项、额外嘉奖及红黑榜状态，并重新从系统拉取最新数据吗？`)) {
    return
  }
  localStorage.removeItem(`competition_draft_${selectedMonth.value}`)
  loadedYoyMonth.value = ''
  unitsData.value = buildInitialUnitData()
  customExtraRewards.value = []
  recalculateAllScores()
  await applyAutoFetchData(selectedMonth.value, false)
}

async function onMonthChange() {
  loadedYoyMonth.value = ''
  recordStatus.value = 'default'
  recordStatusNote.value = '正在检索系统已存测算记录...'

  // 先载入基础数据结构
  unitsData.value = buildInitialUnitData()
  customExtraRewards.value = []

  if (!/^\d{4}-\d{2}$/.test(String(selectedMonth.value || ''))) {
    recordStatus.value = 'default'
    recordStatusNote.value = '供暖期结束总评暂未启用（涉及其他综合要素，后续另行规划），请选择具体考核月份'
    recalculateAllScores()
    return
  }

  try {
    const res = await getCompetitionRecord(selectedMonth.value)
    if (res && res.ok && res.found && Array.isArray(res.data_payload) && res.data_payload.length === 7) {
      normalizeLoadedUnits(res.data_payload)
      unitsData.value = res.data_payload
      customExtraRewards.value = normalizeCustomExtraRewards(
        res.summary_payload?.customExtraRewards || res.summary_payload?.custom_extra_rewards || [],
      )
      const dbStatus = String(res.status || 'saved').toLowerCase() === 'final' ? 'final' : 'saved'
      recordStatus.value = dbStatus
      const timeStr = dbStatus === 'final'
        ? (res.published_at || res.updated_at || '').slice(0, 19).replace('T', ' ')
        : (res.updated_at || '').slice(0, 19).replace('T', ' ')
      recordStatusNote.value = dbStatus === 'final'
        ? `已加载数据库正式定稿结果（已锁定只读，定稿时间：${timeStr}；如需修改请先解除定稿）`
        : `已加载数据库已保存记录 (更新时间：${timeStr}，尚未点击“发布结果”定稿)`
      recalculateAllScores()
      if (showSamePeriodActual.value) {
        ensureSamePeriodActualLoaded(selectedMonth.value)
      }
      return
    }
  } catch (err) {
    console.warn('获取数据库记录异常，尝试检查本地草稿或自动联动取数', err)
  }

  // 若数据库中无记录，检查本地草稿（兼容旧版数组格式与新版对象格式）
  const cached = localStorage.getItem(`competition_draft_${selectedMonth.value}`)
  if (cached) {
    try {
      const parsed = JSON.parse(cached)
      const draftUnits = Array.isArray(parsed) ? parsed : parsed?.units
      const draftCustomExtras = Array.isArray(parsed) ? [] : parsed?.customExtraRewards
      if (
        Array.isArray(draftUnits) &&
        draftUnits.length === 7 &&
        draftUnits.every((u) => u && Array.isArray(u.indicators) && u.indicators.length >= 6)
      ) {
        unitsData.value = draftUnits
        normalizeLoadedUnits(unitsData.value)
        customExtraRewards.value = normalizeCustomExtraRewards(draftCustomExtras)
        recordStatus.value = 'draft'
        recordStatusNote.value = '已加载本地暂存草稿 (尚未持久化至系统数据库)'
        recalculateAllScores()
        if (showSamePeriodActual.value) {
          ensureSamePeriodActualLoaded(selectedMonth.value)
        }
        return
      }
    } catch {
      // ignore
    }
  }

  // 若数据库无归档且无草稿，直接自动从系统真实数据库抽取月报、电力现货与投诉数据！
  await applyAutoFetchData(selectedMonth.value, false)
}

async function persistCompetitionWithStatus(targetStatus) {
  if (!/^\d{4}-\d{2}$/.test(String(selectedMonth.value || ''))) {
    alert('供暖期总评暂未启用，请选择具体考核月份后再操作。')
    return false
  }
  const isFinal = targetStatus === 'final'
  if (isFinal) {
    isPublishingFinal.value = true
  } else {
    isSavingRecord.value = true
  }
  try {
    recalculateAllScores()
    const payload = {
      status: targetStatus,
      baseReward: totalBaseReward.value,
      extraReward: totalExtraReward.value,
      totalReward: totalSimulatedReward.value,
      disqualifiedCount: disqualifiedCount.value,
      dataPayload: unitsData.value,
      summaryPayload: {
        month: selectedMonth.value,
        status: targetStatus,
        savedAt: new Date().toISOString(),
        leaderboard: leaderboardUnits.value.map((u, idx) => ({
          rank: idx + 1,
          code: u.code,
          name: u.name,
          score: u.score,
          pendingCount: u.pendingCount || 0,
          baseReward: u.baseReward || 0,
          extraReward: u.extraRewardTotal || 0,
          reward: u.calculatedReward,
          eligible: u.eligible,
          disqualifyReason: u.disqualifyReason,
        })),
        customExtraRewards: customExtraRewards.value,
        complaintRanking: complaintRankingList.value.map((c) => ({
          rank: c.rank,
          unitCode: c.unitCode,
          unitName: c.unitName,
          actualValue: c.actualValue,
          score: c.finalScore,
        })),
      },
    }

    const res = await saveCompetitionRecord(selectedMonth.value, payload)
    if (res && res.ok) {
      recordStatus.value = isFinal ? 'final' : 'saved'
      const nowLabel = new Date().toLocaleTimeString()
      recordStatusNote.value = isFinal
        ? `已正式发布结果并锁定只读 FINAL (${nowLabel}，如需调整请点击“🔓 解除定稿”)`
        : `已成功保存至系统数据库 SAVED (${nowLabel}，尚未发布定稿)`
      localStorage.setItem(
        `competition_draft_${selectedMonth.value}`,
        JSON.stringify({
          units: unitsData.value,
          customExtraRewards: customExtraRewards.value,
        }),
      )
      loadSeasonRecords()
      if (isFinal) {
        alert(`【发布定稿并锁定成功 (FINAL)】\n当前月份【${selectedMonthLabel.value}】的 7 家单位指标打分、安全台账、额外嘉奖与兑现奖金已正式定稿并锁定为只读！\n可在“供暖期兑现记录”查看定稿汇总；如后续确需订正，可先点击“🔓 解除定稿”恢复可编辑。`)
      } else {
        alert(`【数据库保存成功 (SAVED)】\n当前月份【${selectedMonthLabel.value}】的 7 家单位指标测算明细、额外嘉奖与综合排名已保存至系统数据库。\n后续确认无误后，可点击【📢 发布结果】正式定稿并锁定。`)
      }
      return true
    }
    throw new Error(res?.message || '保存返回异常')
  } catch (err) {
    alert(`${isFinal ? '发布定稿' : '保存至数据库'}失败: ${err.message || err}`)
    return false
  } finally {
    if (isFinal) {
      isPublishingFinal.value = false
    } else {
      isSavingRecord.value = false
    }
  }
}

async function handleSaveRecord() {
  if (isFinalLocked.value) {
    alert('当前月份已正式定稿锁定，请先点击【🔓 解除定稿】恢复可编辑后再保存。')
    return
  }
  await persistCompetitionWithStatus('saved')
}

async function handlePublishFinal() {
  if (isFinalLocked.value) return
  if (!/^\d{4}-\d{2}$/.test(String(selectedMonth.value || ''))) {
    alert('供暖期总评暂未启用，请选择具体考核月份后再发布。')
    return
  }
  const ok = confirm(
    `确认正式发布【${selectedMonthLabel.value}】考评结果并定稿锁定（FINAL）吗？\n\n` +
    `定稿后本月所有指标分值、安全台账、红黑榜与额外嘉奖均将锁定为只读（无法直接修改或新增嘉奖），并正式计入“供暖期兑现记录”已定稿统计。\n` +
    `如后续确需订正，可通过页面顶部【🔓 解除定稿】恢复编辑。`
  )
  if (!ok) return
  await persistCompetitionWithStatus('final')
}

async function handleUnlockFinal() {
  if (!isFinalLocked.value || !/^\d{4}-\d{2}$/.test(String(selectedMonth.value || ''))) return
  const ok = confirm(
    `确认解除【${selectedMonthLabel.value}】的正式定稿状态并恢复可编辑吗？\n\n` +
    `解除后本月记录将退回为【已保存暂存 (SAVED)】，所有指标、安全台账、红黑榜及额外嘉奖将恢复可修改；在重新点击【📢 发布结果】前，本月将暂不计入“供暖期兑现记录”已定稿总账。`
  )
  if (!ok) return
  isUnlockingFinal.value = true
  try {
    const res = await unlockCompetitionRecord(selectedMonth.value)
    if (res && res.ok) {
      recordStatus.value = 'saved'
      const nowLabel = new Date().toLocaleTimeString()
      recordStatusNote.value = `已解除定稿并恢复可编辑 SAVED (${nowLabel}，修改完成后请重新点击“📢 发布结果”定稿)`
      loadSeasonRecords()
      alert(`【已解除定稿】\n【${selectedMonthLabel.value}】已恢复为可编辑状态 (SAVED)。修改完成后请记得重新点击【📢 发布结果】完成定稿锁定。`)
      return
    }
    throw new Error(res?.message || '解除定稿返回异常')
  } catch (err) {
    alert(`解除定稿失败: ${err.message || err}`)
  } finally {
    isUnlockingFinal.value = false
  }
}

const seasonMonthRecords = computed(() => seasonRecordsPayload.value?.records || [])
const seasonFinalSummary = computed(
  () => seasonRecordsPayload.value?.final_summary || { count: 0, base_reward: 0, extra_reward: 0, total_reward: 0 },
)
const seasonAllSavedSummary = computed(
  () => seasonRecordsPayload.value?.all_saved_summary || { count: 0, base_reward: 0, extra_reward: 0, total_reward: 0 },
)
const seasonSavedPendingCount = computed(() => {
  return seasonMonthRecords.value.filter((r) => r.exists && r.status !== 'final').length
})

const seasonUnitMatrix = computed(() => {
  const recs = seasonMonthRecords.value
  return unitBaseRewardList.map((baseUnit) => {
    let finalTotal = 0
    let allSavedTotal = 0
    const cells = recs.map((rec) => {
      if (!rec.exists) {
        return { month: rec.month, exists: false, status: 'unrecorded', reward: 0, extraReward: 0 }
      }
      const matched = (rec.units || []).find((u) => u.code === baseUnit.code)
      const reward = Number(matched?.reward || 0)
      const extraReward = Number(matched?.extraReward || 0)
      allSavedTotal += reward
      if (rec.status === 'final') {
        finalTotal += reward
      }
      return {
        month: rec.month,
        exists: true,
        status: rec.status,
        reward,
        extraReward,
      }
    })
    return {
      code: baseUnit.code,
      name: baseUnit.name,
      cells,
      finalTotal,
      allSavedTotal,
    }
  })
})

const seasonHasCustomExtraRewards = computed(() => {
  return seasonMonthRecords.value.some((r) => r.exists && Number(r.custom_extra_reward || 0) !== 0)
})

const seasonCustomExtraFinalTotal = computed(() => {
  return seasonMonthRecords.value.reduce((acc, r) => {
    if (!r.exists || r.status !== 'final') return acc
    return acc + Number(r.custom_extra_reward || 0)
  }, 0)
})

const seasonCustomExtraSavedTotal = computed(() => {
  return seasonMonthRecords.value.reduce((acc, r) => {
    if (!r.exists) return acc
    return acc + Number(r.custom_extra_reward || 0)
  }, 0)
})

function formatSeasonMonthName(monthStr) {
  const [y, m] = String(monthStr || '').split('-')
  return y && m ? `${y}年${m}月` : monthStr
}

function formatDateTimeShort(isoStr) {
  if (!isoStr) return '-'
  return String(isoStr).slice(0, 16).replace('T', ' ')
}

async function loadSeasonRecords() {
  isLoadingSeasonRecords.value = true
  try {
    const res = await fetchCompetitionSeasonRecords(SEASON_MONTHS)
    if (res && res.ok) {
      seasonRecordsPayload.value = res
    }
  } catch (err) {
    console.warn('加载供暖期兑现记录失败:', err)
  } finally {
    isLoadingSeasonRecords.value = false
  }
}

function openSeasonRecordsTab() {
  activeTab.value = 'season_records'
  loadSeasonRecords()
}

async function jumpToSeasonMonth(monthStr) {
  if (!monthStr) return
  selectedMonth.value = monthStr
  activeTab.value = 'overview'
  await onMonthChange()
}

async function handleExportExcel() {
  if (!canExtractXlsx.value) return
  if (!/^\d{4}-\d{2}$/.test(String(selectedMonth.value || ''))) {
    alert('供暖期总评暂未启用，请选择具体考核月份后再导出报表。')
    return
  }
  if (!Array.isArray(unitsData.value) || unitsData.value.length === 0) {
    alert('当前没有可导出的竞赛测算数据。')
    return
  }

  recalculateAllScores()
  isExportingExcel.value = true
  let blobUrl = ''
  try {
    if (showSamePeriodActual.value) {
      await ensureSamePeriodActualLoaded(selectedMonth.value)
    }
    const { blob, filename } = await exportCompetitionExcel(selectedMonth.value, {
      monthLabel: selectedMonthLabel.value,
      statusNote: recordStatusNote.value,
      unitsData: unitsData.value,
      customExtraRewards: customExtraRewards.value,
      includeYoyActual: showSamePeriodActual.value,
    })
    blobUrl = window.URL.createObjectURL(blob)
    const link = document.createElement('a')
    link.href = blobUrl
    link.download = filename || `供暖期指标竞赛考评表_${selectedMonth.value}.xlsx`
    document.body.appendChild(link)
    link.click()
    document.body.removeChild(link)
  } catch (err) {
    alert(`导出竞赛报表失败: ${err.message || err}`)
  } finally {
    if (blobUrl) {
      window.URL.revokeObjectURL(blobUrl)
    }
    isExportingExcel.value = false
  }
}

// 同步当前标签页与月份到 localStorage 和 URL query，保证刷新/直链后留在原标签页
function syncTabAndMonthToLocation(tabVal, monthVal) {
  try {
    if (VALID_COMPETITION_TABS.has(tabVal)) {
      localStorage.setItem(COMPETITION_TAB_STORAGE_KEY, tabVal)
    }
    if (monthVal) {
      localStorage.setItem(COMPETITION_MONTH_STORAGE_KEY, monthVal)
    }
  } catch {
    // ignore localStorage error
  }
  if (route.query.tab !== tabVal || route.query.month !== monthVal) {
    router.replace({
      query: {
        ...route.query,
        tab: tabVal,
        month: monthVal,
      },
    }).catch(() => {})
  }
}

watch(activeTab, (newTab) => {
  syncTabAndMonthToLocation(newTab, selectedMonth.value)
})

watch(selectedMonth, (newMonth) => {
  syncTabAndMonthToLocation(activeTab.value, newMonth)
})

watch(
  () => route.query.tab,
  (queryTab) => {
    if (typeof queryTab === 'string' && VALID_COMPETITION_TABS.has(queryTab) && queryTab !== activeTab.value) {
      activeTab.value = queryTab
    }
  },
)

// 页面初始化即刻核算
recalculateAllScores()

// 初始化
onMounted(() => {
  syncTabAndMonthToLocation(activeTab.value, selectedMonth.value)
  onMonthChange()
  if (activeTab.value === 'season_records') {
    loadSeasonRecords()
  }
  window.addEventListener('resize', resizeAllExtraTextareas)
})

onBeforeUnmount(() => {
  window.removeEventListener('resize', resizeAllExtraTextareas)
})
</script>

<style scoped>
.competition-page {
  min-height: 100vh;
  background-color: #f1f5f9;
  color: #1e293b;
  display: flex;
  flex-direction: column;
}

.competition-main {
  flex: 1;
  max-width: 1600px;
  width: 100%;
  min-width: 0;
  margin: 0 auto;
  padding: 1rem 1.5rem 3rem;
  box-sizing: border-box;
}

/* 顶部 Hero 控制栏 */
.topbar-hero {
  display: flex;
  justify-content: space-between;
  align-items: center;
  background: linear-gradient(135deg, #0f172a 0%, #1e3a8a 60%, #2563eb 100%);
  color: #fff;
  padding: 1.25rem 1.75rem;
  border-radius: 14px;
  box-shadow: 0 4px 20px rgba(15, 23, 42, 0.15), 0 2px 6px rgba(37, 99, 235, 0.2);
  margin-bottom: 1.25rem;
  flex-wrap: wrap;
  gap: 1.25rem;
  border: 1px solid rgba(255, 255, 255, 0.1);
}

.hero-left {
  display: flex;
  align-items: center;
}

.title-with-badge {
  display: flex;
  align-items: center;
  gap: 1rem;
}

.trophy-icon {
  font-size: 2.2rem;
  background: rgba(255, 255, 255, 0.12);
  width: 52px;
  height: 52px;
  display: flex;
  align-items: center;
  justify-content: center;
  border-radius: 12px;
  border: 1px solid rgba(255, 255, 255, 0.2);
  box-shadow: 0 4px 10px rgba(0, 0, 0, 0.15);
}

.title-text-group {
  display: flex;
  flex-direction: column;
  gap: 0.25rem;
}

.title-row {
  display: flex;
  align-items: center;
  gap: 0.75rem;
  flex-wrap: wrap;
}

.title-row h2 {
  margin: 0;
  font-size: 1.45rem;
  font-weight: 800;
  color: #ffffff;
  letter-spacing: -0.02em;
}

.season-badge {
  background: rgba(255, 255, 255, 0.18);
  border: 1px solid rgba(255, 255, 255, 0.35);
  font-size: 0.75rem;
  padding: 0.15rem 0.55rem;
  border-radius: 999px;
  font-weight: 600;
  color: #f8fafc;
}

.stage-tag {
  background: #38bdf8;
  color: #0f172a;
  font-size: 0.72rem;
  font-weight: 700;
  padding: 0.15rem 0.5rem;
  border-radius: 4px;
}

.hero-sub {
  margin: 0;
  color: rgba(255, 255, 255, 0.85);
  font-size: 0.86rem;
}

/* 顶部操作与筛选 */
.hero-right {
  display: flex;
  align-items: center;
  gap: 0.85rem;
  flex-wrap: wrap;
}

.month-selector-card {
  display: flex;
  align-items: center;
  gap: 0.6rem;
  background: rgba(255, 255, 255, 0.14);
  backdrop-filter: blur(8px);
  padding: 0.4rem 0.85rem;
  border-radius: 10px;
  border: 1px solid rgba(255, 255, 255, 0.25);
  transition: all 0.2s ease;
}

.month-selector-card:hover {
  background: rgba(255, 255, 255, 0.2);
}

.calendar-icon {
  font-size: 1.25rem;
}

.month-select-inner {
  display: flex;
  flex-direction: column;
}

.month-label {
  font-size: 0.68rem;
  color: rgba(255, 255, 255, 0.75);
  font-weight: 500;
  margin-bottom: 2px;
}

.month-select {
  background: #ffffff;
  color: #0f172a;
  border: none;
  border-radius: 6px;
  padding: 0.35rem 0.65rem;
  font-size: 0.86rem;
  font-weight: 700;
  cursor: pointer;
  outline: none;
  box-shadow: 0 2px 4px rgba(0, 0, 0, 0.1);
}

.hero-actions {
  display: flex;
  gap: 0.5rem;
  align-items: center;
}

.btn-hero {
  border: none;
  padding: 0.55rem 0.95rem;
  border-radius: 8px;
  font-size: 0.84rem;
  font-weight: 600;
  cursor: pointer;
  transition: all 0.2s cubic-bezier(0.4, 0, 0.2, 1);
  display: inline-flex;
  align-items: center;
  gap: 0.4rem;
}

.btn-secondary {
  background: rgba(255, 255, 255, 0.15);
  color: #ffffff;
  border: 1px solid rgba(255, 255, 255, 0.25);
}

.btn-secondary:hover {
  background: rgba(255, 255, 255, 0.25);
  transform: translateY(-1px);
}

.btn-primary {
  background: #3b82f6;
  color: #ffffff;
  border: 1px solid #60a5fa;
  box-shadow: 0 2px 8px rgba(37, 99, 235, 0.35);
}

.btn-primary:hover {
  background: #2563eb;
  transform: translateY(-1px);
  box-shadow: 0 4px 12px rgba(37, 99, 235, 0.45);
}

.btn-hero:disabled {
  opacity: 0.6;
  cursor: not-allowed;
  transform: none !important;
}

.btn-auto-fetch {
  background: linear-gradient(135deg, rgba(245, 158, 11, 0.3) 0%, rgba(217, 119, 6, 0.4) 100%);
  color: #fef3c7;
  border: 1px solid rgba(251, 191, 36, 0.6);
  position: relative;
  box-shadow: 0 2px 8px rgba(245, 158, 11, 0.25);
}

.btn-auto-fetch:hover:not(:disabled) {
  background: linear-gradient(135deg, rgba(245, 158, 11, 0.45) 0%, rgba(217, 119, 6, 0.55) 100%);
  transform: translateY(-1px);
}

.btn-export {
  background: linear-gradient(135deg, rgba(16, 185, 129, 0.28) 0%, rgba(5, 150, 105, 0.42) 100%);
  color: #ecfdf5;
  border: 1px solid rgba(52, 211, 153, 0.55);
  box-shadow: 0 2px 8px rgba(16, 185, 129, 0.25);
}

.btn-export:hover:not(:disabled) {
  background: linear-gradient(135deg, rgba(16, 185, 129, 0.45) 0%, rgba(5, 150, 105, 0.6) 100%);
  transform: translateY(-1px);
}

.btn-publish {
  background: linear-gradient(135deg, #059669 0%, #047857 100%);
  color: #ffffff;
  border: 1px solid #34d399;
  box-shadow: 0 2px 10px rgba(5, 150, 105, 0.4);
}

.btn-publish:hover:not(:disabled) {
  background: linear-gradient(135deg, #10b981 0%, #059669 100%);
  transform: translateY(-1px);
  box-shadow: 0 4px 14px rgba(5, 150, 105, 0.5);
}

.btn-unlock {
  background: linear-gradient(135deg, #d97706 0%, #b45309 100%);
  color: #ffffff;
  border: 1px solid #fbbf24;
  box-shadow: 0 2px 10px rgba(217, 119, 6, 0.35);
}

.btn-unlock:hover:not(:disabled) {
  background: linear-gradient(135deg, #f59e0b 0%, #d97706 100%);
  transform: translateY(-1px);
  box-shadow: 0 4px 14px rgba(217, 119, 6, 0.45);
}

.status-ribbon-lock {
  display: inline-flex;
  align-items: center;
  gap: 0.65rem;
  font-size: 0.78rem;
  font-weight: 600;
  color: #065f46;
  background: #d1fae5;
  border: 1px solid #6ee7b7;
  padding: 0.28rem 0.65rem;
  border-radius: 999px;
}

.btn-ribbon-unlock {
  border: 1px solid #d97706;
  background: #fffbeb;
  color: #92400e;
  font-size: 0.74rem;
  font-weight: 700;
  padding: 0.14rem 0.55rem;
  border-radius: 999px;
  cursor: pointer;
  transition: all 0.15s ease;
}

.btn-ribbon-unlock:hover:not(:disabled) {
  background: #f59e0b;
  color: #ffffff;
}

.ind-display-cell.is-final-locked,
.ind-score-cell-wrap.is-final-locked {
  cursor: default;
}

.ind-display-cell.is-final-locked:hover {
  background: #f8fafc;
  border-color: #cbd5e1;
}

.ind-display-cell.ind-manual-cell.is-final-locked:hover {
  background: #fef3c7;
  border-color: #f59e0b;
}

.ind-score-cell-wrap.is-final-locked:hover {
  background: transparent;
}

.ind-score-cell-wrap.is-manual-score.is-final-locked:hover {
  background: #fef3c7;
}

.mini-chip-btn:disabled,
.redline-chip:disabled,
.btn-lb-disqualify:disabled {
  opacity: 0.72;
  cursor: not-allowed;
}

.ind-input:disabled,
.sl-input:disabled,
.extra-input:disabled {
  background: #f8fafc;
  color: #475569;
  cursor: not-allowed;
}

.fetch-badge-live {
  font-size: 0.65rem;
  background: #10b981;
  color: #ffffff;
  padding: 0.1rem 0.4rem;
  border-radius: 4px;
  font-weight: 700;
  box-shadow: 0 1px 3px rgba(0, 0, 0, 0.2);
}

/* 数据状态条 */
.status-ribbon-bar {
  display: flex;
  justify-content: space-between;
  align-items: center;
  background: #ffffff;
  border: 1px solid #e2e8f0;
  border-left: 4px solid #3b82f6;
  padding: 0.65rem 1rem;
  border-radius: 8px;
  margin-bottom: 1rem;
  font-size: 0.82rem;
  box-shadow: 0 1px 3px rgba(0, 0, 0, 0.04);
  flex-wrap: wrap;
  gap: 0.5rem;
}

.status-ribbon-inner {
  display: flex;
  align-items: center;
  gap: 0.5rem;
}

.status-dot {
  font-size: 0.75rem;
}

.status-dot.status-final {
  color: #059669;
}

.status-dot.status-saved {
  color: #2563eb;
}

.status-ribbon-bar.is-final {
  border-left-color: #059669;
  background: linear-gradient(90deg, #ecfdf5 0%, #ffffff 30%);
}

.ribbon-state-badge {
  font-size: 0.7rem;
  font-weight: 700;
  padding: 0.12rem 0.48rem;
  border-radius: 4px;
  letter-spacing: 0.03em;
}

.badge-final {
  background: #d1fae5;
  color: #065f46;
  border: 1px solid #6ee7b7;
}

.badge-saved {
  background: #dbeafe;
  color: #1e40af;
  border: 1px solid #93c5fd;
}

.status-dot.status-fetched {
  color: #f59e0b;
}

.status-dot.status-draft {
  color: #6366f1;
}

.status-dot.status-default {
  color: #94a3b8;
}

.status-text {
  font-weight: 600;
  color: #1e293b;
}

.status-ribbon-tip {
  color: #64748b;
  font-size: 0.76rem;
}

/* 导航 Tabs 现代化重构 */
.competition-tabs {
  display: flex;
  gap: 0.5rem;
  margin-bottom: 1.25rem;
  background: #ffffff;
  padding: 0.35rem;
  border-radius: 10px;
  border: 1px solid #e2e8f0;
  box-shadow: 0 1px 3px rgba(0, 0, 0, 0.03);
}

.tab-btn {
  background: transparent;
  border: none;
  padding: 0.65rem 1.25rem;
  font-size: 0.92rem;
  font-weight: 600;
  color: #64748b;
  cursor: pointer;
  border-radius: 8px;
  transition: all 0.2s ease;
  display: flex;
  align-items: center;
  gap: 0.5rem;
}

.tab-btn:hover {
  color: #1e293b;
  background: #f8fafc;
}

.tab-btn.active {
  background: #eff6ff;
  color: #1d4ed8;
  box-shadow: 0 1px 2px rgba(37, 99, 235, 0.1);
}

/* 重点页签高亮：指标评分测算台常驻浅蓝底色 */
.tab-btn-important {
  background: #e0f2fe;
  color: #0369a1;
  border: 1px solid #bae6fd;
}

.tab-btn-important:hover {
  background: #bae6fd;
  color: #0c4a6e;
  border-color: #7dd3fc;
}

.tab-btn-important.active {
  background: #dbeafe;
  color: #1d4ed8;
  border-color: #60a5fa;
  box-shadow: 0 2px 6px rgba(37, 99, 235, 0.18);
}

.tab-icon {
  font-size: 1.05rem;
}

.tab-title {
  letter-spacing: -0.01em;
}

.tab-pill {
  background: #dbeafe;
  color: #1e40af;
  font-size: 0.72rem;
  padding: 0.15rem 0.5rem;
  border-radius: 999px;
  font-weight: 700;
  pointer-events: none;
}

.tab-amount-chip {
  background: #dcfce7;
  color: #15803d;
  font-size: 0.72rem;
  padding: 0.15rem 0.5rem;
  border-radius: 999px;
  font-weight: 700;
  font-family: ui-monospace, monospace;
}

/* 内容板块通用卡片 */
.content-block {
  background: #ffffff;
  border-radius: 12px;
  padding: 1.25rem 1.5rem;
  border: 1px solid #e2e8f0;
  box-shadow: 0 1px 3px rgba(0, 0, 0, 0.04);
  margin-bottom: 1.25rem;
}

.block-header {
  display: flex;
  justify-content: space-between;
  align-items: center;
  margin-bottom: 1.15rem;
  padding-bottom: 0.75rem;
  border-bottom: 1px solid #f1f5f9;
  flex-wrap: wrap;
  gap: 0.75rem;
}

.bh-left {
  display: flex;
  flex-direction: column;
  gap: 0.2rem;
}

.bh-left h4 {
  margin: 0;
  font-size: 1.05rem;
  color: #0f172a;
  font-weight: 800;
}

.bh-sub {
  font-size: 0.78rem;
  color: #64748b;
}

.calc-formula {
  font-size: 0.8rem;
  color: #1d4ed8;
  font-weight: 700;
  background: #eff6ff;
  padding: 0.3rem 0.75rem;
  border-radius: 6px;
  border: 1px solid #bfdbfe;
}

.section-hint {
  font-size: 0.78rem;
  color: #64748b;
  margin: 0.85rem 0 0;
  line-height: 1.5;
}

/* 标签页 1：规则卡片流 */
.rules-overview-grid {
  display: grid;
  grid-template-columns: 1fr 1fr;
  gap: 1.25rem;
  margin-bottom: 1.25rem;
}

.rule-card {
  background: #ffffff;
  border-radius: 12px;
  padding: 1.25rem 1.5rem;
  border: 1px solid #e2e8f0;
  box-shadow: 0 1px 4px rgba(0, 0, 0, 0.04);
  position: relative;
}

.rule-card.highlight-card {
  border-top: 4px solid #2563eb;
}

.rule-card.warning-card {
  border-top: 4px solid #ef4444;
  background: linear-gradient(180deg, #fffafa 0%, #ffffff 100%);
}

.card-title-bar {
  display: flex;
  align-items: center;
  gap: 0.75rem;
  margin-bottom: 0.85rem;
}

.card-icon {
  font-size: 1.4rem;
  width: 36px;
  height: 36px;
  display: flex;
  align-items: center;
  justify-content: center;
  border-radius: 8px;
}

.blue-icon { background: #eff6ff; }
.red-icon { background: #fee2e2; }
.green-icon { background: #dcfce7; }

.card-title-wrap {
  display: flex;
  flex-direction: column;
}

.card-title-wrap h3 {
  margin: 0;
  font-size: 1.05rem;
  font-weight: 800;
  color: #0f172a;
}

.card-subtitle {
  font-size: 0.75rem;
  color: #64748b;
}

.rule-list {
  margin: 0;
  padding-left: 1.25rem;
  font-size: 0.86rem;
  line-height: 1.7;
  color: #334155;
}

.redline-list {
  list-style: none;
  padding-left: 0;
}

.redline-list li {
  margin-bottom: 0.65rem;
  display: flex;
  align-items: baseline;
  gap: 0.5rem;
  line-height: 1.6;
}

.tag-red {
  background: #fee2e2;
  color: #b91c1c;
  font-size: 0.72rem;
  font-weight: 800;
  padding: 0.1rem 0.45rem;
  border-radius: 4px;
  flex-shrink: 0;
  border: 1px solid #fecaca;
}

.tag-gray {
  background: #f1f5f9;
  color: #475569;
  font-size: 0.72rem;
  font-weight: 800;
  padding: 0.1rem 0.45rem;
  border-radius: 4px;
  flex-shrink: 0;
}

/* 7家单位基数卡片网格 */
.base-reward-grid {
  display: grid;
  grid-template-columns: repeat(7, 1fr);
  gap: 0.75rem;
}

.base-reward-card {
  background: #f8fafc;
  border: 1px solid #e2e8f0;
  border-radius: 10px;
  padding: 0.85rem 0.75rem;
  display: flex;
  flex-direction: column;
  transition: all 0.2s cubic-bezier(0.4, 0, 0.2, 1);
}

.base-reward-card:hover {
  transform: translateY(-2px);
  box-shadow: 0 4px 12px rgba(0, 0, 0, 0.06);
  border-color: #cbd5e1;
}

.brc-top {
  display: flex;
  justify-content: space-between;
  align-items: center;
  margin-bottom: 0.35rem;
}

.unit-type-tag {
  font-size: 0.68rem;
  padding: 0.08rem 0.35rem;
  border-radius: 4px;
  font-weight: 600;
}

.type-power { background: #dbeafe; color: #1e40af; }
.type-network { background: #ffedd5; color: #9a3412; }
.type-outer { background: #fef3c7; color: #92400e; }
.type-branch { background: #e2e8f0; color: #334155; }

.unit-share-pill {
  font-size: 0.68rem;
  color: #64748b;
  font-family: ui-monospace, monospace;
}

.unit-name {
  font-weight: 800;
  font-size: 0.95rem;
  color: #0f172a;
  margin-bottom: 0.4rem;
}

.reward-amount-box {
  display: flex;
  align-items: baseline;
  gap: 0.15rem;
  margin-bottom: 0.5rem;
}

.currency {
  font-size: 0.85rem;
  color: #1d4ed8;
  font-weight: 700;
}

.reward-amount {
  font-size: 1.25rem;
  font-weight: 800;
  color: #1d4ed8;
  font-family: ui-monospace, monospace;
}

.amount-unit {
  font-size: 0.72rem;
  color: #64748b;
}

.progress-bar-wrap {
  width: 100%;
  height: 4px;
  background: #e2e8f0;
  border-radius: 999px;
  overflow: hidden;
}

.progress-bar-fill {
  height: 100%;
  background: #2563eb;
  border-radius: 999px;
}

/* 规则对照矩阵表 */
.table-responsive {
  width: 100%;
  overflow-x: auto;
  -webkit-overflow-scrolling: touch;
}

.modern-table {
  width: 100%;
  border-collapse: separate;
  border-spacing: 0;
  font-size: 0.82rem;
  border: 1px solid #cbd5e1;
  border-radius: 8px;
  overflow: hidden;
}

.modern-table th,
.modern-table td {
  border-right: 1px solid #e2e8f0;
  border-bottom: 1px solid #e2e8f0;
  padding: 0.45rem 0.5rem;
  text-align: center;
}

.modern-table th:last-child,
.modern-table td:last-child {
  border-right: none;
}

.thead-row-1 th {
  background: #f1f5f9;
  color: #0f172a;
  font-weight: 800;
  padding: 0.55rem 0.4rem;
}

.thead-row-2 th {
  background: #f8fafc;
  color: #475569;
  font-size: 0.74rem;
  padding: 0.35rem 0.4rem;
}

.td-cat-ops {
  background: #eff6ff;
  color: #1e40af;
  font-weight: 800;
  writing-mode: vertical-lr;
  letter-spacing: 3px;
}

.td-cat-mgmt {
  background: #faf5ff;
  color: #7e22ce;
  font-weight: 800;
  writing-mode: vertical-lr;
  letter-spacing: 3px;
}

.td-highlight {
  background: #fef3c7;
  color: #92400e;
}

.td-empty {
  color: #cbd5e1;
  background: #f8fafc;
}

.tfoot-sum-row th {
  background: #f1f5f9;
  font-weight: 800;
  color: #0f172a;
  padding: 0.55rem;
}

/* 9大规则卡片分组 */
.rules-category-section {
  margin-bottom: 1.25rem;
}

.rules-category-section:last-child {
  margin-bottom: 0;
}

.rc-title {
  margin: 0 0 0.75rem 0;
  font-size: 0.95rem;
  font-weight: 800;
  display: flex;
  align-items: center;
  gap: 0.4rem;
}

.rules-detail-grid {
  display: grid;
  grid-template-columns: repeat(auto-fit, minmax(320px, 1fr));
  gap: 0.85rem;
}

.detail-rule-card {
  background: #f8fafc;
  border: 1px solid #e2e8f0;
  border-radius: 8px;
  padding: 0.85rem 1rem;
  display: flex;
  flex-direction: column;
}

.drc-head {
  display: flex;
  align-items: center;
  gap: 0.5rem;
  margin-bottom: 0.4rem;
}

.drc-badge {
  font-size: 0.7rem;
  font-weight: 700;
  padding: 0.1rem 0.45rem;
  border-radius: 4px;
}

.badge-blue { background: #dbeafe; color: #1e40af; }
.badge-green { background: #dcfce7; color: #166534; }
.badge-orange { background: #ffedd5; color: #9a3412; }
.badge-purple { background: #f3e8ff; color: #6b21a8; }
.badge-red { background: #fee2e2; color: #991b1b; }

.drc-head h5 {
  margin: 0;
  font-size: 0.92rem;
  font-weight: 700;
  color: #0f172a;
}

.drc-formula {
  background: #ffffff;
  border: 1px solid #cbd5e1;
  padding: 0.35rem 0.6rem;
  border-radius: 4px;
  font-size: 0.78rem;
  font-family: ui-monospace, monospace;
  color: #1e40af;
  margin: 0.35rem 0 0.5rem;
  line-height: 1.4;
}

.drc-desc {
  margin: 0;
  font-size: 0.8rem;
  color: #475569;
  line-height: 1.55;
}

/* ================= 标签页 2：评分测算工作台样式 ================= */
.calc-kpi-grid {
  display: grid;
  grid-template-columns: repeat(5, 1fr);
  gap: 1rem;
  margin-bottom: 1.25rem;
}

.calc-kpi-card {
  background: #ffffff;
  border: 1px solid #e2e8f0;
  border-radius: 12px;
  padding: 1rem 1.15rem;
  box-shadow: 0 1px 3px rgba(0, 0, 0, 0.03);
  display: flex;
  align-items: flex-start;
  gap: 0.85rem;
  transition: all 0.2s ease;
}

.calc-kpi-card:hover {
  transform: translateY(-2px);
  box-shadow: 0 4px 10px rgba(0, 0, 0, 0.05);
}

.kpi-icon {
  font-size: 1.5rem;
  width: 42px;
  height: 42px;
  display: flex;
  align-items: center;
  justify-content: center;
  border-radius: 10px;
  background: #f1f5f9;
  flex-shrink: 0;
}

.kpi-content {
  display: flex;
  flex-direction: column;
  flex: 1;
  min-width: 0;
}

.kpi-label {
  font-size: 0.76rem;
  color: #64748b;
  font-weight: 600;
  margin-bottom: 0.2rem;
}

.kpi-val {
  font-size: 1.35rem;
  font-weight: 800;
  color: #0f172a;
  line-height: 1.2;
  margin-bottom: 0.25rem;
}

.unit-text {
  font-size: 0.82rem;
  font-weight: 500;
  color: #64748b;
}

.kpi-sub {
  font-size: 0.72rem;
  color: #94a3b8;
}

.kpi-progress-bar {
  width: 100%;
  height: 4px;
  background: #e2e8f0;
  border-radius: 999px;
  margin-bottom: 0.25rem;
  overflow: hidden;
}

.kpi-bar-fill {
  height: 100%;
  background: #16a34a;
  border-radius: 999px;
}

.text-brand { color: #2563eb; }
.text-blue { color: #1d4ed8; }
.text-green { color: #16a34a; }
.text-red { color: #dc2626; }
.text-purple { color: #7e22ce; }
.text-orange { color: #ea580c; }
.text-danger { color: #b91c1c; }
.text-muted { color: #94a3b8; }
.font-bold { font-weight: 700; }
.font-mono { font-family: ui-monospace, monospace; }

/* ================= 1. 综合排名与奖金总览大表样式 ================= */
.overview-block {
  padding: 1.25rem 1.5rem;
  margin-bottom: 1.25rem;
  background: #ffffff;
  border-radius: 12px;
  border: 1px solid #e2e8f0;
  box-shadow: 0 1px 3px rgba(0, 0, 0, 0.04);
}

.table-control-header {
  align-items: center;
  margin-bottom: 0.85rem;
}

.tch-left {
  display: flex;
  align-items: center;
  gap: 0.75rem;
  flex-wrap: wrap;
}

.tch-left h4 {
  margin: 0;
  font-size: 1.05rem;
  font-weight: 800;
  color: #0f172a;
}

.sub-hint {
  font-size: 0.78rem;
  color: #64748b;
  font-weight: 400;
}

.tch-right-controls {
  display: flex;
  align-items: center;
  gap: 1rem;
  flex-wrap: wrap;
}

.legend-pills {
  display: flex;
  gap: 0.75rem;
  font-size: 0.74rem;
  color: #475569;
}

.legend-pill {
  display: flex;
  align-items: center;
  gap: 0.35rem;
}

.dot {
  width: 8px;
  height: 8px;
  border-radius: 50%;
}

.dot.green { background: #16a34a; }
.dot.blue { background: #2563eb; }
.dot.red { background: #dc2626; }

.leaderboard-table {
  width: 100%;
  border-collapse: separate;
  border-spacing: 0;
  font-size: 0.84rem;
  border: 1px solid #cbd5e1;
  border-radius: 8px;
  overflow: hidden;
}

.leaderboard-table th {
  background: #f1f5f9;
  color: #334155;
  font-weight: 700;
  padding: 0.65rem 0.5rem;
  border-bottom: 1px solid #cbd5e1;
  border-right: 1px solid #e2e8f0;
  font-size: 0.8rem;
  white-space: nowrap;
}

.leaderboard-table td {
  padding: 0.6rem 0.5rem;
  border-bottom: 1px solid #e2e8f0;
  border-right: 1px solid #e2e8f0;
  vertical-align: middle;
}

.leaderboard-table th:last-child,
.leaderboard-table td:last-child {
  border-right: none;
}

.leaderboard-table tbody tr:hover td {
  background-color: #f8fafc;
}

.tr-top-1 td {
  background: #fefce8;
}

.tr-disqualified td {
  background: #fff8f8;
}

.lb-unit-box {
  display: flex;
  align-items: center;
  gap: 0.5rem;
}

.lb-unit-name {
  font-size: 0.95rem;
  color: #0f172a;
  white-space: nowrap;
}

.lb-score-cell {
  display: flex;
  flex-direction: column;
  gap: 0.25rem;
  min-width: 130px;
}

.lb-score-num-row {
  display: flex;
  align-items: baseline;
  gap: 0.35rem;
  white-space: nowrap;
}

.lb-score-val {
  font-size: 1.1rem;
}

.lb-score-sub {
  font-size: 0.72rem;
}

.lb-progress-wrap {
  width: 100%;
  height: 5px;
  background: #e2e8f0;
  border-radius: 999px;
  overflow: hidden;
}

.lb-progress-fill {
  height: 100%;
  border-radius: 999px;
}

.fill-green { background: #16a34a; }
.fill-blue { background: #2563eb; }
.fill-red { background: #dc2626; }

.btn-lb-jump {
  background: #eff6ff;
  border: 1px solid #bfdbfe;
  color: #1d4ed8;
  font-size: 0.76rem;
  font-weight: 700;
  padding: 0.25rem 0.65rem;
  border-radius: 6px;
  cursor: pointer;
  transition: all 0.15s ease;
  white-space: nowrap;
}

.btn-lb-jump:hover {
  background: #2563eb;
  color: #ffffff;
  border-color: #2563eb;
  transform: translateY(-1px);
}

.lb-tfoot-row td {
  background: #f8fafc;
  padding: 0.75rem 0.5rem;
  border-top: 2px solid #cbd5e1;
}

.lb-sum-reward {
  font-size: 1.15rem;
}

/* ================= 2. 快速定位导航条与展开折叠工具栏 ================= */
.units-nav-toolbar {
  position: sticky;
  top: 0.75rem;
  z-index: 10;
  background: rgba(255, 255, 255, 0.96);
  backdrop-filter: blur(8px);
  border: 1px solid #cbd5e1;
  border-radius: 10px;
  padding: 0.65rem 1rem;
  margin-bottom: 1.25rem;
  display: flex;
  justify-content: space-between;
  align-items: center;
  flex-wrap: wrap;
  gap: 0.75rem;
  box-shadow: 0 4px 12px rgba(0, 0, 0, 0.05);
}

.unt-left {
  display: flex;
  align-items: center;
  gap: 0.65rem;
  flex-wrap: wrap;
}

.unt-title {
  font-size: 0.82rem;
  font-weight: 700;
  color: #334155;
  white-space: nowrap;
}

.unt-pills {
  display: flex;
  gap: 0.35rem;
  flex-wrap: wrap;
}

.unt-pill-btn {
  background: #f1f5f9;
  border: 1px solid #cbd5e1;
  color: #334155;
  font-size: 0.76rem;
  font-weight: 600;
  padding: 0.25rem 0.55rem;
  border-radius: 6px;
  cursor: pointer;
  display: inline-flex;
  align-items: center;
  gap: 0.25rem;
  transition: all 0.15s ease;
}

.unt-pill-btn:hover {
  background: #eff6ff;
  border-color: #3b82f6;
  color: #1d4ed8;
  transform: translateY(-1px);
}

.unt-rank-num {
  font-family: ui-monospace, monospace;
  font-weight: 800;
  color: #2563eb;
}

.unt-right {
  display: flex;
  align-items: center;
  gap: 0.65rem;
  flex-wrap: wrap;
}

.toggle-source-opt {
  display: flex;
  align-items: center;
  gap: 0.35rem;
  font-size: 0.76rem;
  color: #475569;
  cursor: pointer;
  user-select: none;
  background: #f8fafc;
  padding: 0.25rem 0.55rem;
  border-radius: 6px;
  border: 1px solid #e2e8f0;
  transition: all 0.15s ease;
}

.toggle-source-opt:hover {
  background: #f1f5f9;
  color: #0f172a;
}

.toggle-switch-opt.is-active {
  background: #eff6ff;
  border-color: #bfdbfe;
  color: #1d4ed8;
  font-weight: 600;
}

.toggle-switch-input {
  position: absolute;
  opacity: 0;
  width: 0;
  height: 0;
  pointer-events: none;
}

.toggle-switch-track {
  position: relative;
  display: inline-flex;
  align-items: center;
  width: 28px;
  height: 16px;
  border-radius: 999px;
  background: #cbd5e1;
  transition: background-color 0.18s ease;
  flex-shrink: 0;
}

.toggle-switch-thumb {
  width: 12px;
  height: 12px;
  border-radius: 50%;
  background: #ffffff;
  box-shadow: 0 1px 2px rgba(15, 23, 42, 0.25);
  transform: translateX(2px);
  transition: transform 0.18s ease;
}

.toggle-switch-input:checked + .toggle-switch-track {
  background: #2563eb;
}

.toggle-switch-input:checked + .toggle-switch-track .toggle-switch-thumb {
  transform: translateX(14px);
}

.toggle-loading-hint {
  font-size: 0.7rem;
  color: #3b82f6;
}

.btn-tool-mini {
  background: #f8fafc;
  border: 1px solid #cbd5e1;
  color: #475569;
  font-size: 0.76rem;
  font-weight: 600;
  padding: 0.25rem 0.55rem;
  border-radius: 6px;
  cursor: pointer;
  transition: all 0.15s ease;
}

.btn-tool-mini:hover {
  background: #e2e8f0;
  color: #0f172a;
}

/* ================= 3. 7 家参评单位垂直大卡片（从上到下排布） ================= */
.vertical-units-container {
  display: flex;
  flex-direction: column;
  gap: 1.25rem;
}

.unit-vertical-card {
  background: #ffffff;
  border: 1px solid #e2e8f0;
  border-radius: 12px;
  padding: 0;
  overflow: hidden;
  box-shadow: 0 1px 3px rgba(0, 0, 0, 0.04);
  transition: all 0.2s cubic-bezier(0.4, 0, 0.2, 1);
}

.unit-vertical-card:hover {
  box-shadow: 0 6px 16px rgba(0, 0, 0, 0.06);
  border-color: #cbd5e1;
}

.unit-vertical-card.card-disqualified {
  border-left: 4px solid #ef4444;
}

/* 卡片顶部横条 Header */
.uvc-header {
  background: #f8fafc;
  padding: 0.85rem 1.25rem;
  display: flex;
  justify-content: space-between;
  align-items: center;
  cursor: pointer;
  border-bottom: 1px solid #e2e8f0;
  user-select: none;
  flex-wrap: wrap;
  gap: 0.85rem;
  transition: background-color 0.15s ease;
}

.uvc-header:hover {
  background: #f1f5f9;
}

.uvc-header-left {
  display: flex;
  align-items: center;
  gap: 0.75rem;
  flex-wrap: wrap;
}

.uvc-seq-badge {
  display: inline-flex;
  align-items: center;
  justify-content: center;
  font-size: 0.8rem;
  font-weight: 800;
  padding: 0.18rem 0.55rem;
  border-radius: 6px;
  background: #f1f5f9;
  color: #475569;
  border: 1px solid #cbd5e1;
  font-family: ui-monospace, monospace;
}

.uvc-rank-badge {
  display: inline-flex;
  align-items: center;
  gap: 0.25rem;
  font-size: 0.84rem;
  font-weight: 800;
  padding: 0.2rem 0.65rem;
  border-radius: 999px;
  background: #e2e8f0;
  color: #334155;
}

.uvc-title {
  margin: 0;
  font-size: 1.15rem;
  font-weight: 800;
  color: #0f172a;
}

.uvc-count-tag {
  font-size: 0.72rem;
  background: #eff6ff;
  color: #2563eb;
  padding: 0.15rem 0.5rem;
  border-radius: 999px;
  font-weight: 600;
}

.uvc-header-right {
  display: flex;
  align-items: center;
  gap: 0.85rem;
  flex-wrap: wrap;
}

.uvc-stat-pill {
  display: flex;
  flex-direction: column;
  align-items: flex-end;
  background: #ffffff;
  padding: 0.25rem 0.65rem;
  border-radius: 6px;
  border: 1px solid #e2e8f0;
}

.usp-label {
  font-size: 0.65rem;
  color: #64748b;
  font-weight: 500;
}

.usp-val {
  font-size: 0.95rem;
  white-space: nowrap;
}

.usp-reward-val {
  font-size: 1.1rem;
}

.btn-toggle-expand {
  background: #ffffff;
  border: 1px solid #cbd5e1;
  color: #475569;
  font-size: 0.76rem;
  font-weight: 700;
  padding: 0.35rem 0.65rem;
  border-radius: 6px;
  cursor: pointer;
  display: inline-flex;
  align-items: center;
  gap: 0.3rem;
  transition: all 0.15s ease;
}

.btn-toggle-expand:hover {
  background: #eff6ff;
  border-color: #3b82f6;
  color: #1d4ed8;
}

.toggle-arrow {
  font-size: 0.65rem;
  transition: transform 0.2s ease;
}

.toggle-arrow.rotated {
  transform: rotate(-90deg);
}

/* 卡片主体 Body */
.uvc-body {
  padding: 1.25rem;
  display: flex;
  flex-direction: column;
  gap: 1.25rem;
  background: #ffffff;
}

.uvc-sub-section {
  display: flex;
  flex-direction: column;
  gap: 0.65rem;
}

.sub-section-title {
  display: flex;
  justify-content: space-between;
  align-items: center;
  padding-bottom: 0.4rem;
  border-bottom: 1px solid #f1f5f9;
}

.sst-left {
  display: flex;
  align-items: center;
  gap: 0.4rem;
}

.sst-icon {
  font-size: 1.1rem;
}

.sst-name {
  font-size: 0.92rem;
  font-weight: 700;
  color: #1e293b;
}

.sst-hint-group {
  display: flex;
  align-items: center;
  gap: 0.75rem;
  flex-wrap: wrap;
}

.sst-hint {
  font-size: 0.74rem;
  color: #94a3b8;
}

.sst-manual-legend {
  display: inline-flex;
  align-items: center;
  gap: 0.35rem;
  font-size: 0.72rem;
  font-weight: 600;
  color: #92400e;
  background: #fef3c7;
  border: 1px solid #fcd34d;
  border-radius: 999px;
  padding: 0.1rem 0.55rem;
}

.manual-swatch {
  width: 10px;
  height: 10px;
  border-radius: 3px;
  background: #f59e0b;
  display: inline-block;
}

/* 运营指标打分表 */
.unit-ind-table {
  width: 100%;
  border-collapse: separate;
  border-spacing: 0;
  border: 1px solid #e2e8f0;
  border-radius: 8px;
  overflow: hidden;
  font-size: 0.84rem;
}

.unit-ind-table th {
  background: #f8fafc;
  color: #475569;
  font-weight: 700;
  padding: 0.55rem 0.65rem;
  border-bottom: 1px solid #e2e8f0;
  border-right: 1px solid #f1f5f9;
  font-size: 0.78rem;
  white-space: nowrap;
}

.unit-ind-table td {
  padding: 0.55rem 0.65rem;
  border-bottom: 1px solid #f1f5f9;
  border-right: 1px solid #f1f5f9;
  vertical-align: middle;
}

.unit-ind-table th:last-child,
.unit-ind-table td:last-child {
  border-right: none;
}

.unit-ind-table tbody tr:hover td {
  background-color: #fcfdfe;
}

.th-num { width: 45px; }
.th-ind-name { min-width: 140px; }
.th-weight { width: 85px; white-space: nowrap; }
.th-target { width: 145px; min-width: 120px; }
.th-actual { width: 145px; min-width: 120px; }
.th-yoy-actual {
  width: 135px;
  min-width: 112px;
  color: #475569;
  background: #f8fafc;
}
.td-yoy-actual {
  background: #f8fafc;
}
.ind-yoy-cell {
  display: flex;
  align-items: center;
  justify-content: flex-end;
  min-height: 28px;
  padding: 0 0.45rem;
  border-radius: 6px;
  background: #f1f5f9;
  border: 1px dashed #cbd5e1;
  color: #334155;
  font-size: 0.84rem;
}
.ind-yoy-val {
  font-weight: 600;
  color: #334155;
}
.ind-yoy-empty {
  color: #94a3b8;
  font-size: 0.78rem;
}
.th-unit { width: 88px; white-space: nowrap; }
.th-rate { width: 85px; white-space: nowrap; }
.th-rule { min-width: 190px; }
.th-score { width: 126px; min-width: 118px; white-space: nowrap; }

.ind-name-box {
  display: flex;
  align-items: center;
  gap: 0.4rem;
  flex-wrap: wrap;
}

.ind-main-name {
  color: #0f172a;
}

.ind-tag-row {
  display: inline-flex;
  align-items: center;
  gap: 0.3rem;
  flex-wrap: wrap;
}

.ind-source-tag {
  font-size: 0.65rem;
  background: #f1f5f9;
  color: #64748b;
  padding: 0.05rem 0.35rem;
  border-radius: 4px;
}

.ind-manual-tag {
  font-size: 0.65rem;
  font-weight: 700;
  background: #fef3c7;
  color: #b45309;
  border: 1px solid #fcd34d;
  padding: 0.05rem 0.38rem;
  border-radius: 4px;
}

.row-manual-actual td {
  background-color: #fffbeb !important;
}

.ind-input-cell {
  display: flex;
  align-items: center;
  gap: 0.25rem;
  background: #f8fafc;
  border: 1px solid #cbd5e1;
  border-radius: 6px;
  padding: 0.2rem 0.5rem;
  transition: all 0.15s ease;
}

.ind-input-cell.ind-manual-cell {
  background: #fef3c7;
  border-color: #f59e0b;
  border-left: 3px solid #d97706;
  padding-left: 0.35rem;
}

.ind-input-cell.ind-manual-cell .ind-input {
  color: #92400e;
}

.ind-input-cell.ind-manual-cell:focus-within {
  background: #fffbeb;
  border-color: #d97706;
  box-shadow: 0 0 0 2px rgba(245, 158, 11, 0.22);
}

.manual-dot-badge {
  flex-shrink: 0;
  font-size: 0.62rem;
  font-weight: 700;
  line-height: 1.2;
  color: #92400e;
  background: #fde68a;
  border: 1px solid #f59e0b;
  border-radius: 4px;
  padding: 0.08rem 0.28rem;
  white-space: nowrap;
}

.manual-reset-btn {
  flex-shrink: 0;
  border: none;
  background: rgba(217, 119, 6, 0.14);
  color: #92400e;
  width: 18px;
  height: 18px;
  border-radius: 4px;
  font-size: 0.72rem;
  font-weight: 700;
  line-height: 1;
  display: inline-flex;
  align-items: center;
  justify-content: center;
  cursor: pointer;
  transition: all 0.15s ease;
  padding: 0;
}

.manual-reset-btn:hover {
  background: #f59e0b;
  color: #ffffff;
}

.ind-input-cell:focus-within {
  background: #ffffff;
  border-color: #2563eb;
  box-shadow: 0 0 0 2px rgba(37, 99, 235, 0.15);
}

.ind-target-cell:focus-within {
  border-color: #0284c7;
  box-shadow: 0 0 0 2px rgba(2, 132, 199, 0.15);
}

.target-input {
  color: #0369a1;
}

.ind-fixed-target-box {
  display: flex;
  align-items: center;
  justify-content: center;
  gap: 0.35rem;
  padding: 0.2rem 0.5rem;
  background: #f1f5f9;
  border-radius: 6px;
  border: 1px dashed #cbd5e1;
}

.ind-fixed-target-box.fixed-target-right {
  justify-content: flex-end;
  padding-right: 0.65rem;
}

.ind-fixed-val {
  font-weight: 700;
  color: #475569;
  font-size: 0.82rem;
}

.ind-fixed-tag {
  font-size: 0.68rem;
  color: #64748b;
  background: #e2e8f0;
  padding: 0.05rem 0.3rem;
  border-radius: 3px;
}

.ind-input {
  border: none;
  background: transparent;
  outline: none;
  width: 100%;
  font-family: ui-monospace, monospace;
  font-size: 0.88rem;
  font-weight: 700;
  color: #0f172a;
  text-align: right;
}

.ind-input-unit {
  font-size: 0.72rem;
  color: #94a3b8;
  white-space: nowrap;
}

.ind-score-badge {
  display: inline-block;
  padding: 0.2rem 0.55rem;
  border-radius: 6px;
  font-size: 0.84rem;
  font-weight: 800;
  white-space: nowrap;
  flex-shrink: 0;
}

.score-win {
  background: #dcfce7;
  color: #15803d;
  border: 1px solid #bbf7d0;
}

.score-loss {
  background: #eff6ff;
  color: #1d4ed8;
  border: 1px solid #bfdbfe;
}

.score-pending {
  background: #f1f5f9;
  color: #64748b;
  border: 1px solid #cbd5e1;
  font-weight: 600;
}

/* ================= 4. 管理指标与安全红线核验区 ================= */
.mgmt-grid {
  display: grid;
  grid-template-columns: 1fr 1fr;
  gap: 1rem;
}

.mgmt-box {
  border-radius: 10px;
  padding: 1rem 1.15rem;
  display: flex;
  flex-direction: column;
  gap: 0.55rem;
}

.civic-box {
  background: #fdfaff;
  border: 1px solid #e9d5ff;
}

.accident-box {
  background: #fff8f8;
  border: 1px solid #fecaca;
}

.mgmt-box-header {
  display: flex;
  justify-content: space-between;
  align-items: center;
  gap: 0.65rem;
  flex-wrap: wrap;
}

.mbh-title {
  display: flex;
  align-items: center;
  gap: 0.5rem;
}

.mbh-title h4 {
  margin: 0;
  font-size: 0.95rem;
  font-weight: 800;
  color: #0f172a;
}

.mbh-badge {
  font-size: 0.68rem;
  padding: 0.1rem 0.4rem;
  border-radius: 4px;
  font-weight: 700;
  white-space: nowrap;
  flex-shrink: 0;
}

.mbh-score {
  white-space: nowrap;
  flex-shrink: 0;
}

.badge-purple { background: #f3e8ff; color: #7e22ce; }
.badge-red { background: #fee2e2; color: #b91c1c; }

.mgmt-desc {
  margin: 0;
  font-size: 0.78rem;
  color: #64748b;
  line-height: 1.45;
}

.civic-input-row {
  display: flex;
  align-items: center;
  gap: 0.5rem;
  margin-top: 0.35rem;
  flex-wrap: wrap;
}

.cir-label {
  font-size: 0.82rem;
  font-weight: 700;
  color: #6b21a8;
}

.cir-input-box {
  display: inline-flex;
  align-items: center;
  gap: 0.35rem;
  background: #ffffff;
  border: 1px solid #c4b5fd;
  border-radius: 6px;
  padding: 0.25rem 0.5rem;
  transition: all 0.15s ease;
}

.cir-input-box.cir-manual-box {
  background: #fef3c7;
  border-color: #f59e0b;
  border-left: 3px solid #d97706;
}

.cir-input-box.cir-manual-box .civic-score-input,
.cir-input-box.cir-manual-box .cir-unit {
  color: #92400e;
}

.civic-score-input {
  border: none;
  background: transparent;
  outline: none;
  width: 65px;
  font-family: ui-monospace, monospace;
  font-size: 1rem;
  font-weight: 800;
  color: #6b21a8;
  text-align: right;
}

.cir-unit {
  font-size: 0.8rem;
  font-weight: 700;
  color: #6b21a8;
}

.cir-hint {
  font-size: 0.72rem;
  color: #94a3b8;
}

.redline-action-chips {
  display: flex;
  flex-wrap: wrap;
  gap: 0.45rem;
  margin-top: 0.35rem;
}

.redline-chip {
  background: #ffffff;
  border: 1px solid #cbd5e1;
  color: #475569;
  font-size: 0.76rem;
  font-weight: 600;
  padding: 0.3rem 0.65rem;
  border-radius: 6px;
  cursor: pointer;
  display: inline-flex;
  align-items: center;
  gap: 0.35rem;
  transition: all 0.15s ease;
}

.redline-chip:hover {
  background: #f8fafc;
  color: #0f172a;
}

.chip-dot {
  width: 7px;
  height: 7px;
  border-radius: 50%;
  background: #94a3b8;
}

.redline-chip.active.chip-warn {
  background: #fef3c7;
  color: #92400e;
  border-color: #f59e0b;
}

.redline-chip.active.chip-warn .chip-dot {
  background: #d97706;
}

.redline-chip.active.chip-danger {
  background: #fee2e2;
  color: #991b1b;
  border-color: #ef4444;
}

.redline-chip.active.chip-danger .chip-dot {
  background: #dc2626;
}

.redline-chip.active.chip-success {
  background: #dcfce7;
  color: #166534;
  border-color: #22c55e;
}

.redline-chip.active.chip-success .chip-dot {
  background: #16a34a;
}

.redline-status-callout {
  margin-top: 0.25rem;
  font-size: 0.76rem;
}

.rsc-ok {
  color: #16a34a;
  font-weight: 700;
}

.rsc-warn {
  display: flex;
  flex-direction: column;
  gap: 0.25rem;
}

.rsc-item {
  font-weight: 700;
  padding: 0.2rem 0.5rem;
  border-radius: 4px;
}

.rsc-item.warn { background: #fef3c7; color: #92400e; }
.rsc-item.danger { background: #fee2e2; color: #b91c1c; }
.rsc-item.success { background: #dcfce7; color: #166534; }

/* ================= 5. 通用徽章与文字辅助 ================= */
.rank-chip {
  display: inline-flex;
  align-items: center;
  gap: 0.25rem;
  padding: 0.2rem 0.65rem;
  border-radius: 999px;
  font-size: 0.8rem;
  font-weight: 800;
  background: #f1f5f9;
  color: #475569;
  white-space: nowrap;
}

.rank-chip.rank-1, .uvc-rank-badge.rank-1 {
  background: #fef9c3;
  color: #854d0e;
  border: 1px solid #fde047;
}

.rank-chip.rank-2, .uvc-rank-badge.rank-2 {
  background: #f1f5f9;
  color: #334155;
  border: 1px solid #cbd5e1;
}

.rank-chip.rank-3, .uvc-rank-badge.rank-3 {
  background: #ffedd5;
  color: #9a3412;
  border: 1px solid #fdba74;
}

.rank-chip.rank-last, .uvc-rank-badge.rank-last {
  background: #fee2e2;
  color: #991b1b;
  border: 1px solid #fca5a5;
}

.chip-last-tag, .uvc-last-tag {
  font-size: 0.65rem;
  background: #ef4444;
  color: #ffffff;
  padding: 0 0.3rem;
  border-radius: 3px;
  margin-left: 2px;
}

.rank-medal {
  font-size: 0.95rem;
}

.status-badge {
  display: inline-block;
  padding: 0.2rem 0.6rem;
  border-radius: 6px;
  font-size: 0.76rem;
  font-weight: 700;
  white-space: nowrap;
}

.status-ok {
  background: #dcfce7;
  color: #15803d;
  border: 1px solid #bbf7d0;
}

.status-fail {
  background: #fee2e2;
  color: #b91c1c;
  border: 1px solid #fecaca;
}

.status-pending {
  background: #fef3c7;
  color: #b45309;
  border: 1px solid #fde68a;
}

.calculated-reward-box {
  display: flex;
  flex-direction: column;
  align-items: center;
  white-space: nowrap;
}

.reward-num {
  font-size: 1.15rem;
  font-weight: 800;
}

.strike {
  text-decoration: line-through;
}

.text-disqualified-hint {
  font-size: 0.7rem;
  color: #dc2626;
  font-weight: 700;
  margin-top: 2px;
}

/* ================= 6. 结果总览深度看板与结构分析 ================= */
.overview-analytics-grid {
  display: grid;
  grid-template-columns: 1fr 1fr;
  gap: 1.25rem;
  margin-top: 1.25rem;
}

.oa-card {
  padding: 1.25rem 1.5rem;
  background: #ffffff;
  border: 1px solid #e2e8f0;
  border-radius: 12px;
  box-shadow: 0 1px 3px rgba(0, 0, 0, 0.04);
}

.oa-header {
  margin-bottom: 1rem;
}

.oa-header h4 {
  margin: 0;
  font-size: 1.02rem;
  font-weight: 800;
  color: #0f172a;
}

.oa-sub {
  font-size: 0.78rem;
  color: #64748b;
}

.oa-stat-row {
  display: grid;
  grid-template-columns: repeat(4, 1fr);
  gap: 0.75rem;
}

.oa-stat-item {
  display: flex;
  flex-direction: column;
  background: #f8fafc;
  padding: 0.65rem 0.75rem;
  border-radius: 8px;
  border: 1px solid #e2e8f0;
}

.oa-label {
  font-size: 0.72rem;
  color: #64748b;
  margin-bottom: 0.25rem;
}

.oa-val {
  font-size: 1.15rem;
}

.oa-status-clean {
  display: flex;
  align-items: center;
  gap: 0.85rem;
  background: #f0fdf4;
  border: 1px solid #bbf7d0;
  border-radius: 8px;
  padding: 1rem 1.25rem;
}

.oa-clean-icon {
  font-size: 1.4rem;
  color: #16a34a;
  background: #dcfce7;
  width: 38px;
  height: 38px;
  display: flex;
  align-items: center;
  justify-content: center;
  border-radius: 50%;
  flex-shrink: 0;
}

.oa-clean-info strong {
  color: #15803d;
  font-size: 0.95rem;
}

.oa-clean-info p {
  margin: 0.25rem 0 0;
  font-size: 0.8rem;
  color: #166534;
}

.oa-status-issues {
  display: flex;
  flex-direction: column;
  gap: 0.5rem;
}

.oa-issue-item {
  display: flex;
  align-items: center;
  gap: 0.6rem;
  background: #fef2f2;
  border: 1px solid #fecaca;
  border-radius: 6px;
  padding: 0.5rem 0.75rem;
  font-size: 0.82rem;
  flex-wrap: wrap;
}

.oa-issue-tag {
  background: #ef4444;
  color: #ffffff;
  font-size: 0.68rem;
  font-weight: 700;
  padding: 0.1rem 0.4rem;
  border-radius: 4px;
}

.oa-issue-name {
  color: #0f172a;
}

.oa-issue-reason {
  color: #dc2626;
  font-weight: 600;
}

.oa-issue-reward {
  margin-left: auto;
  color: #991b1b;
  font-weight: 700;
}

/* ================= 6. 投诉率排名专用样式 ================= */
.pill-complaints {
  background: #ffedd5;
  color: #c2410c;
  border: 1px solid #fed7aa;
}

.th-crank { width: 75px; }
.th-cunit { min-width: 130px; }
.th-ctype { width: 95px; }
.th-cactual { width: 150px; }
.th-cunit-label { width: 90px; }
.th-cweight { width: 85px; }
.th-cscore { width: 95px; }
.th-clist { width: 190px; }
.th-cfinal { width: 120px; }
.th-crule { min-width: 220px; }
.th-caction { width: 110px; }

.c-input-cell,
.c-display-cell {
  width: 135px;
  margin: 0 auto;
}

.c-reason-note {
  margin-top: 0.2rem;
  color: #b45309;
  font-weight: 600;
  line-height: 1.35;
}

.best-badge {
  font-size: 0.65rem;
  background: #fef08a;
  color: #854d0e;
  border: 1px solid #facc15;
  font-weight: 700;
  padding: 0.05rem 0.35rem;
  border-radius: 4px;
}

.list-toggle-group {
  display: flex;
  justify-content: center;
  align-items: center;
  gap: 0.35rem;
}

.mini-chip-btn {
  font-size: 0.7rem;
  font-weight: 600;
  padding: 0.2rem 0.45rem;
  border-radius: 4px;
  border: 1px solid #cbd5e1;
  background: #f8fafc;
  color: #64748b;
  cursor: pointer;
  transition: all 0.15s ease;
  white-space: nowrap;
}

.mini-chip-btn:hover {
  background: #ffffff;
  color: #1e293b;
}

.mini-chip-btn.chip-redlist.active {
  background: #dcfce7;
  color: #15803d;
  border-color: #86efac;
  font-weight: 700;
}

.mini-chip-btn.chip-blacklist.active {
  background: #fee2e2;
  color: #b91c1c;
  border-color: #fca5a5;
  font-weight: 700;
}

.score-zero {
  background: #fee2e2;
  color: #b91c1c;
  border: 1px solid #fecaca;
}

.tr-blacklisted td {
  background-color: #fff5f5 !important;
}

.tr-manual-actual td {
  background-color: #fffbeb !important;
}

.complaints-notice-bar {
  margin-top: 1rem;
  padding: 0.75rem 1rem;
  background: #f0fdf4;
  border: 1px solid #bbf7d0;
  border-radius: 8px;
  font-size: 0.8rem;
  color: #166534;
  display: flex;
  align-items: flex-start;
  gap: 0.5rem;
  line-height: 1.5;
}

.complaints-notice-bar .notice-icon {
  font-size: 1rem;
  flex-shrink: 0;
}

/* 投诉率直方对比图 */
.complaint-bars-container {
  display: flex;
  flex-direction: column;
  gap: 0.85rem;
  padding: 0.5rem 0;
}

.complaint-bar-row {
  display: flex;
  align-items: center;
  gap: 1rem;
}

.cbar-unit-info {
  width: 140px;
  display: flex;
  align-items: center;
  gap: 0.45rem;
  flex-shrink: 0;
}

.cbar-rank {
  font-size: 0.82rem;
  color: #64748b;
  width: 24px;
}

.cbar-name {
  font-size: 0.88rem;
  font-weight: 700;
  color: #1e293b;
}

.cbar-track-wrap {
  flex: 1;
  background: #f1f5f9;
  height: 28px;
  border-radius: 6px;
  overflow: hidden;
  position: relative;
}

.cbar-fill {
  height: 100%;
  border-radius: 6px;
  display: flex;
  align-items: center;
  padding: 0 0.65rem;
  transition: width 0.4s ease;
}

.cbar-fill.bar-gold {
  background: linear-gradient(90deg, #facc15, #eab308);
  color: #713f12;
}

.cbar-fill.bar-blue {
  background: linear-gradient(90deg, #38bdf8, #0284c7);
  color: #ffffff;
}

.cbar-fill.bar-orange {
  background: linear-gradient(90deg, #fb923c, #ea580c);
  color: #ffffff;
}

.cbar-val-text {
  font-size: 0.78rem;
  font-weight: 700;
  white-space: nowrap;
}

.cbar-score-pill {
  width: 130px;
  text-align: right;
  font-size: 0.84rem;
  color: #64748b;
  flex-shrink: 0;
}

/* 额外嘉奖标签页样式 */
.pill-extra {
  background: #fef3c7;
  color: #b45309;
  font-weight: 700;
}

.usp-extra-hint {
  display: inline-block;
  margin-top: 2px;
  font-size: 0.72rem;
  color: #b45309;
  background: #fffbeb;
  border: 1px solid #fde68a;
  padding: 0.05rem 0.4rem;
  border-radius: 4px;
}

.ov-extra-cell {
  display: inline-flex;
  flex-direction: column;
  align-items: center;
  gap: 2px;
}

.ov-extra-pending-hint {
  display: inline-block;
  font-family: inherit;
  font-size: 0.7rem;
  font-weight: 700;
  line-height: 1.25;
  color: #b45309;
  background: #fffbeb;
  border: 1px solid #fde68a;
  padding: 0.04rem 0.42rem;
  border-radius: 999px;
  white-space: nowrap;
}

.extra-kpi-grid {
  grid-template-columns: repeat(4, 1fr);
}

.text-amber {
  color: #d97706;
}

.extra-quick-nav {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 0.5rem;
  margin-bottom: 1rem;
  padding: 0.65rem 0.85rem;
  background: #ffffff;
  border: 1px solid #e2e8f0;
  border-radius: 10px;
}

.extra-nav-pill {
  display: inline-flex;
  align-items: center;
  gap: 0.4rem;
  padding: 0.34rem 0.68rem;
  border-radius: 999px;
  border: 1px solid #e2e8f0;
  background: #f8fafc;
  color: #475569;
  font-size: 0.8rem;
  font-weight: 600;
  cursor: pointer;
  transition: all 0.15s ease;
}

.extra-nav-pill:hover {
  border-color: #93c5fd;
  background: #eff6ff;
  color: #1d4ed8;
}

.extra-nav-pill.has-items {
  border-color: #fde68a;
  background: #fffbeb;
  color: #92400e;
}

.extra-nav-pill.has-amount {
  border-color: #f59e0b;
  background: #fef3c7;
  color: #78350f;
}

.enp-seq {
  font-size: 0.72rem;
  font-weight: 800;
  color: #64748b;
}

.extra-nav-pill.has-items .enp-seq {
  color: #b45309;
}

.enp-amt {
  font-size: 0.74rem;
  font-weight: 800;
  color: #b45309;
  background: rgba(255, 255, 255, 0.8);
  padding: 0.05rem 0.36rem;
  border-radius: 999px;
}

.enp-cnt {
  font-size: 0.72rem;
  color: #64748b;
}

.extra-units-grid {
  display: flex;
  flex-direction: column;
  gap: 1.25rem;
}

.extra-unit-card {
  padding: 0;
  overflow: hidden;
  border: 1px solid #cbd5e1;
  border-left: 5px solid #94a3b8;
  border-radius: 12px;
  background: #ffffff;
  box-shadow: 0 2px 6px rgba(15, 23, 42, 0.04);
  transition: box-shadow 0.18s ease, border-color 0.18s ease;
}

.extra-unit-card:hover {
  box-shadow: 0 6px 16px rgba(15, 23, 42, 0.07);
}

.extra-unit-card.has-extra-items {
  border-color: #fcd34d;
  border-left: 5px solid #f59e0b;
  box-shadow: 0 3px 10px rgba(245, 158, 11, 0.09);
}

.extra-unit-head {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 1rem;
  flex-wrap: wrap;
  padding: 0.85rem 1.2rem;
  background: #f1f5f9;
  border-bottom: 1px solid #e2e8f0;
}

.extra-unit-card.has-extra-items .extra-unit-head {
  background: linear-gradient(90deg, #fffbeb 0%, #f8fafc 65%);
  border-bottom-color: #fde68a;
}

.euh-left {
  display: flex;
  align-items: center;
  gap: 0.65rem;
  flex-wrap: wrap;
}

.euh-name {
  margin: 0;
  font-size: 1.12rem;
  font-weight: 800;
  color: #0f172a;
  letter-spacing: 0.01em;
}

.extra-unit-type-tag {
  font-size: 0.72rem;
  font-weight: 600;
  padding: 0.14rem 0.5rem;
  border-radius: 999px;
  background: #ffffff;
  color: #475569;
  border: 1px solid #cbd5e1;
}

.extra-item-count-pill {
  font-size: 0.72rem;
  font-weight: 700;
  padding: 0.14rem 0.52rem;
  border-radius: 999px;
  background: #fef3c7;
  color: #92400e;
  border: 1px solid #f59e0b;
}

.extra-unit-card.has-extra-items .uvc-seq-badge {
  background: #fef3c7;
  color: #92400e;
  border-color: #f59e0b;
}

.euh-right {
  display: flex;
  align-items: center;
  gap: 1.1rem;
  flex-wrap: wrap;
}

.euh-stat {
  display: flex;
  flex-direction: column;
  align-items: flex-end;
  font-size: 0.82rem;
}

.euh-label {
  font-size: 0.72rem;
  color: #64748b;
}

.euh-stat-total {
  padding-left: 0.9rem;
  border-left: 1px solid #cbd5e1;
}

.btn-add-extra {
  background: #eff6ff;
  color: #1d4ed8;
  border: 1px solid #bfdbfe;
  padding: 0.42rem 0.8rem;
  border-radius: 8px;
  font-size: 0.82rem;
  font-weight: 600;
  cursor: pointer;
  transition: all 0.15s ease;
}

.btn-add-extra:hover {
  background: #dbeafe;
  border-color: #93c5fd;
}

.extra-unit-body {
  padding: 0.95rem 1.2rem 1.05rem;
}

.extra-empty-row {
  display: flex;
  align-items: center;
  justify-content: space-between;
  background: #f8fafc;
  border: 1px dashed #cbd5e1;
  border-radius: 8px;
  padding: 0.65rem 0.9rem;
  font-size: 0.83rem;
  color: #64748b;
}

.btn-add-extra-inline {
  background: transparent;
  border: none;
  color: #2563eb;
  font-weight: 600;
  font-size: 0.82rem;
  cursor: pointer;
}

.btn-add-extra-inline:hover {
  text-decoration: underline;
}

.extra-items-table-wrap {
  overflow-x: auto;
}

.extra-items-table {
  width: 100%;
  border-collapse: collapse;
  font-size: 0.85rem;
}

.extra-items-table th {
  background: #f8fafc;
  color: #475569;
  font-weight: 600;
  text-align: left;
  padding: 0.5rem 0.65rem;
  border-bottom: 1px solid #e2e8f0;
}

.extra-items-table td {
  padding: 0.5rem 0.65rem;
  border-bottom: 1px solid #f1f5f9;
  vertical-align: middle;
}

.extra-record-list {
  display: flex;
  flex-direction: column;
  gap: 0.75rem;
}

.extra-record-card {
  background: #f8fafc;
  border: 1px solid #e2e8f0;
  border-radius: 10px;
  padding: 0.75rem 0.85rem;
  display: flex;
  flex-direction: column;
  gap: 0.65rem;
}

.extra-record-card-custom {
  background: #fffdf5;
  border-color: #fde68a;
}

.extra-record-card.is-pending {
  border-left: 3px solid #f59e0b;
}

.extra-record-card.is-unapproved {
  background: #f8fafc;
  border-style: dashed;
  border-color: #cbd5e1;
  opacity: 0.86;
}

.extra-pending-pill {
  font-size: 0.72rem;
  font-weight: 700;
  padding: 0.14rem 0.48rem;
  border-radius: 999px;
  background: #fffbeb;
  color: #b45309;
  border: 1px solid #fde68a;
}

.extra-unapproved-pill {
  font-size: 0.72rem;
  font-weight: 700;
  padding: 0.14rem 0.48rem;
  border-radius: 999px;
  background: #f1f5f9;
  color: #64748b;
  border: 1px solid #cbd5e1;
}

.extra-amount-pending-tag {
  margin-left: 0.25rem;
  font-size: 0.68rem;
  font-weight: 700;
  color: #b45309;
  background: #fef3c7;
  padding: 0.02rem 0.3rem;
  border-radius: 4px;
}

.extra-amount-skip-tag {
  margin-left: 0.25rem;
  font-size: 0.68rem;
  font-weight: 700;
  color: #dc2626;
  background: #fee2e2;
  padding: 0.02rem 0.3rem;
  border-radius: 4px;
}

.extra-amount-wrap.is-unapproved-amt .extra-input-num {
  text-decoration: line-through;
  color: #94a3b8;
}

.extra-field-approve {
  flex: 0 0 auto;
}

.extra-status-segmented {
  display: inline-flex;
  align-items: center;
  background: #f1f5f9;
  border: 1px solid #cbd5e1;
  border-radius: 7px;
  padding: 2px;
  gap: 2px;
}

.extra-status-segmented.is-disabled {
  opacity: 0.72;
}

.extra-status-btn {
  border: 1px solid transparent;
  background: transparent;
  color: #64748b;
  font-size: 0.78rem;
  font-weight: 600;
  padding: 0.28rem 0.55rem;
  border-radius: 5px;
  cursor: pointer;
  transition: all 0.15s ease;
  white-space: nowrap;
}

.extra-status-btn:hover:not(:disabled):not(.active) {
  background: #e2e8f0;
  color: #1e293b;
}

.extra-status-btn:disabled {
  cursor: not-allowed;
}

.extra-status-btn.status-pending.active {
  background: #fffbeb;
  color: #b45309;
  border-color: #fcd34d;
  font-weight: 700;
  box-shadow: 0 1px 2px rgba(245, 158, 11, 0.14);
}

.extra-status-btn.status-approved.active {
  background: #ecfdf5;
  color: #047857;
  border-color: #6ee7b7;
  font-weight: 700;
  box-shadow: 0 1px 2px rgba(16, 185, 129, 0.14);
}

.extra-status-btn.status-rejected.active {
  background: #fef2f2;
  color: #b91c1c;
  border-color: #fca5a5;
  font-weight: 700;
  box-shadow: 0 1px 2px rgba(239, 68, 68, 0.14);
}

.extra-record-top {
  display: flex;
  flex-wrap: wrap;
  align-items: flex-end;
  gap: 0.65rem;
}

.extra-row-idx {
  align-self: center;
  margin-top: 1.1rem;
  display: inline-flex;
  align-items: center;
  justify-content: center;
  min-width: 28px;
  height: 24px;
  padding: 0 0.35rem;
  border-radius: 6px;
  background: #e2e8f0;
  color: #475569;
  font-size: 0.75rem;
  font-weight: 700;
}

.extra-field {
  display: flex;
  flex-direction: column;
  gap: 0.25rem;
}

.extra-field-label {
  font-size: 0.74rem;
  font-weight: 600;
  color: #475569;
  line-height: 1.2;
}

.extra-field-unit {
  flex: 0 1 190px;
  min-width: 155px;
}

.extra-field-title {
  flex: 1.35 1 220px;
  min-width: 185px;
}

.extra-field-amount {
  flex: 0 0 155px;
}

.extra-field-remark {
  flex: 1 1 190px;
  min-width: 165px;
}

.extra-field-action {
  flex: 0 0 auto;
  justify-content: flex-end;
  padding-bottom: 0.1rem;
}

.extra-record-reason-row {
  display: flex;
  flex-direction: column;
  gap: 0.3rem;
  padding-top: 0.45rem;
  border-top: 1px dashed #e2e8f0;
}

.extra-reason-head {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 0.5rem;
}

.extra-reason-count {
  font-size: 0.72rem;
  color: #94a3b8;
}

.extra-textarea {
  resize: none;
  overflow: hidden;
  min-height: 76px;
  line-height: 1.6;
  font-family: inherit;
  white-space: pre-wrap;
  word-break: break-word;
}

.extra-reason-readonly {
  background: #f1f5f9;
  border: 1px solid #e2e8f0;
  border-radius: 6px;
  padding: 0.55rem 0.7rem;
  font-size: 0.85rem;
  line-height: 1.65;
  color: #1e293b;
  white-space: pre-wrap;
  word-break: break-word;
}

.extra-input {
  width: 100%;
  border: 1px solid #cbd5e1;
  border-radius: 6px;
  padding: 0.4rem 0.6rem;
  font-size: 0.85rem;
  color: #0f172a;
  background: #ffffff;
  outline: none;
  box-sizing: border-box;
}

.extra-input:focus {
  border-color: #3b82f6;
  box-shadow: 0 0 0 2px rgba(59, 130, 246, 0.15);
}

.extra-amount-wrap {
  display: flex;
  align-items: center;
  gap: 0.35rem;
}

.extra-currency {
  color: #64748b;
  font-weight: 600;
}

.extra-input-num {
  text-align: right;
}

.btn-del-extra {
  background: #fef2f2;
  color: #dc2626;
  border: 1px solid #fecaca;
  padding: 0.3rem 0.6rem;
  border-radius: 6px;
  font-size: 0.78rem;
  font-weight: 600;
  cursor: pointer;
}

.btn-del-extra:hover {
  background: #fee2e2;
}

/* 供暖期兑现记录标签页样式 */
.season-records-section .season-table th,
.season-records-section .season-matrix-table th {
  text-align: center;
}

.th-extra {
  width: 115px;
  text-align: center;
}

.season-status-pill {
  display: inline-block;
  font-size: 0.76rem;
  font-weight: 700;
  padding: 0.2rem 0.55rem;
  border-radius: 999px;
}

.pill-final {
  background: #d1fae5;
  color: #065f46;
  border: 1px solid #6ee7b7;
}

.pill-saved {
  background: #dbeafe;
  color: #1e40af;
  border: 1px solid #93c5fd;
}

.pill-empty {
  background: #f1f5f9;
  color: #64748b;
  border: 1px solid #cbd5e1;
}

.tr-season-final {
  background-color: #f0fdf4;
}

.season-tfoot-final td {
  background-color: #ecfdf5 !important;
  border-top: 2px solid #a7f3d0;
}

.smh-sub {
  font-size: 0.68rem;
  font-weight: 500;
  color: #64748b;
  margin-top: 2px;
}

.smc-sub {
  font-size: 0.68rem;
  margin-top: 2px;
}

/* ================= 7. 安全考核台账及只读联动样式 ================= */
.tab-safety-chip {
  font-size: 0.68rem;
  font-weight: 700;
  padding: 0.1rem 0.45rem;
  border-radius: 999px;
  background: #ede9fe;
  color: #6d28d9;
  border: 1px solid #ddd6fe;
}

.ind-locked-ledger-cell {
  position: relative;
  display: inline-flex;
  align-items: center;
  justify-content: space-between;
  gap: 0.35rem;
  width: 100%;
  min-height: 30px;
  background: #f8fafc;
  border: 1px dashed #cbd5e1;
  border-radius: 6px;
  padding: 0.2rem 0.45rem;
  box-sizing: border-box;
}

.ind-locked-complaint-cell {
  justify-content: flex-end;
  padding: 0.2rem 0.5rem;
  cursor: pointer;
  transition: all 0.15s ease;
}

.ind-locked-complaint-cell:hover {
  background: #fff7ed;
  border-color: #fb923c;
}

.ind-locked-complaint-cell:hover .ind-hover-actions,
.ind-locked-complaint-cell:focus-within .ind-hover-actions {
  opacity: 1;
  pointer-events: auto;
}

.ind-locked-ledger-cell.ind-manual-cell {
  background: #fef3c7;
  border-color: #f59e0b;
}

.ind-locked-complaint-cell.ind-manual-cell {
  border-left: 3px solid #d97706;
  padding-left: 0.35rem;
}

.ind-locked-complaint-cell.ind-manual-cell .locked-val {
  color: #92400e;
}

.locked-val {
  font-size: 0.85rem;
  color: #0f172a;
  white-space: nowrap;
}

.locked-val.is-empty {
  color: #94a3b8;
  font-weight: 500;
  font-size: 0.8rem;
}

.btn-goto-ledger {
  border: 1px solid #c4b5fd;
  background: #f5f3ff;
  color: #6d28d9;
  font-size: 0.68rem;
  font-weight: 700;
  padding: 0.12rem 0.38rem;
  border-radius: 4px;
  cursor: pointer;
  white-space: nowrap;
  transition: all 0.15s ease;
}

.btn-goto-ledger:hover {
  background: #ede9fe;
  border-color: #a78bfa;
}

.btn-goto-ledger-complaint {
  border-color: #fdba74;
  background: #fff7ed;
  color: #c2410c;
}

.btn-goto-ledger-complaint:hover {
  background: #ffedd5;
  border-color: #fb923c;
}

.civic-readonly-row {
  gap: 0.6rem;
}

.cir-readonly-box {
  background: #faf5ff;
  border-style: dashed;
}

.ledger-deduct-badge {
  flex-shrink: 0;
  font-size: 0.64rem;
  font-weight: 700;
  line-height: 1.2;
  color: #7e22ce;
  background: #f3e8ff;
  border: 1px solid #d8b4fe;
  border-radius: 4px;
  padding: 0.08rem 0.3rem;
  white-space: nowrap;
}

.civic-readonly-score {
  font-size: 1rem;
  font-weight: 800;
  color: #6b21a8;
  padding: 0 0.2rem;
}

.btn-goto-ledger-pill {
  margin-left: auto;
  border: 1px solid #c4b5fd;
  background: #ffffff;
  color: #6d28d9;
  font-size: 0.74rem;
  font-weight: 700;
  padding: 0.26rem 0.65rem;
  border-radius: 6px;
  cursor: pointer;
  transition: all 0.15s ease;
  white-space: nowrap;
}

.btn-goto-ledger-pill:hover {
  background: #f3e8ff;
  border-color: #a855f7;
}

.mbh-actions {
  display: flex;
  align-items: center;
  gap: 0.4rem;
  flex-wrap: wrap;
}

.btn-goto-ledger-red {
  border-color: #fca5a5;
  color: #b91c1c;
}

.btn-goto-ledger-red:hover {
  background: #fee2e2;
  border-color: #ef4444;
}

.btn-goto-ledger-orange {
  border-color: #fed7aa;
  color: #c2410c;
}

.btn-goto-ledger-orange:hover {
  background: #ffedd5;
  border-color: #fb923c;
}

.civic-ledger-preview {
  margin-top: 0.35rem;
  display: flex;
  flex-direction: column;
  gap: 0.25rem;
  background: #ffffff;
  border: 1px solid #e9d5ff;
  border-radius: 6px;
  padding: 0.45rem 0.65rem;
}

.clp-item {
  display: flex;
  align-items: baseline;
  gap: 0.4rem;
  font-size: 0.76rem;
  color: #475569;
}

.clp-idx {
  color: #7e22ce;
  font-weight: 700;
  flex-shrink: 0;
}

.clp-desc {
  flex: 1;
  line-height: 1.4;
}

.clp-deduct {
  color: #dc2626;
  font-weight: 700;
  flex-shrink: 0;
}

.redline-chip.redline-readonly {
  cursor: default;
  opacity: 0.88;
}

.redline-chip.redline-readonly:hover {
  background: #ffffff;
  color: #475569;
}

.redline-chip.redline-readonly.active.chip-warn:hover {
  background: #fef3c7;
  color: #92400e;
}

.redline-chip.redline-readonly.active.chip-danger:hover {
  background: #fee2e2;
  color: #991b1b;
}

.redline-chip.redline-readonly.active.chip-success:hover {
  background: #dcfce7;
  color: #166534;
}

/* 精简版安全考核台账排版 */
.sl-toolbar {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 1rem;
  flex-wrap: wrap;
  padding: 0.9rem 1.2rem;
  margin-bottom: 0.9rem;
}

.sl-toolbar-left {
  display: flex;
  flex-direction: column;
  gap: 0.25rem;
}

.sl-title-row {
  display: flex;
  align-items: center;
  gap: 0.9rem;
  flex-wrap: wrap;
}

.sl-title-row h4 {
  margin: 0;
  font-size: 1rem;
  font-weight: 700;
  color: #0f172a;
}

.sl-stats-inline {
  display: inline-flex;
  align-items: center;
  gap: 0.45rem;
  font-size: 0.8rem;
  color: #475569;
  background: #f8fafc;
  border: 1px solid #e2e8f0;
  border-radius: 6px;
  padding: 0.2rem 0.6rem;
}

.sl-sep {
  color: #cbd5e1;
}

.sl-rule-line {
  margin: 0;
  font-size: 0.78rem;
  color: #64748b;
}

.sl-view-switch {
  display: inline-flex;
  background: #f1f5f9;
  padding: 0.2rem;
  border-radius: 8px;
  border: 1px solid #e2e8f0;
}

.sl-switch-btn {
  border: none;
  background: transparent;
  color: #64748b;
  font-size: 0.8rem;
  font-weight: 600;
  padding: 0.35rem 0.75rem;
  border-radius: 6px;
  cursor: pointer;
  transition: all 0.15s ease;
}

.sl-switch-btn.active {
  background: #ffffff;
  color: #0f172a;
  box-shadow: 0 1px 2px rgba(15, 23, 42, 0.08);
}

.sl-panel {
  padding: 0;
  overflow: hidden;
}

.sl-unit-block {
  padding: 0.85rem 1.2rem;
  border-bottom: 1px solid #e2e8f0;
  transition: background-color 0.15s ease;
}

.sl-unit-block:last-child {
  border-bottom: none;
}

.sl-unit-block.sl-unit-veto {
  background: #fffafa;
}

.sl-unit-head {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 0.75rem;
  flex-wrap: wrap;
}

.sl-uh-left {
  display: flex;
  align-items: center;
  gap: 0.75rem;
  flex-wrap: wrap;
}

.sl-unit-name {
  font-size: 0.94rem;
  color: #0f172a;
  min-width: 78px;
}

.sl-status-text {
  font-size: 0.8rem;
}

.sl-status-text.ok {
  color: #16a34a;
}

.sl-status-text.warn {
  color: #b45309;
}

.sl-btn-add {
  background: #f8fafc;
  color: #334155;
  border: 1px solid #cbd5e1;
  padding: 0.3rem 0.7rem;
  border-radius: 6px;
  font-size: 0.78rem;
  font-weight: 600;
  cursor: pointer;
  transition: all 0.15s ease;
}

.sl-btn-add:hover {
  background: #eff6ff;
  border-color: #93c5fd;
  color: #1d4ed8;
}

.sl-empty-line {
  margin-top: 0.35rem;
  font-size: 0.78rem;
  color: #94a3b8;
}

.sl-records-wrap {
  margin-top: 0.55rem;
}

.sl-records-table {
  width: 100%;
  border-collapse: collapse;
}

.sl-records-table td {
  padding: 0.32rem 0;
  vertical-align: middle;
}

.sl-col-cat {
  width: 245px;
  padding-right: 0.5rem !important;
}

.sl-col-desc {
  padding-right: 0.5rem !important;
}

.sl-col-act {
  width: 64px;
  text-align: right;
}

.sl-input {
  width: 100%;
  border: 1px solid #cbd5e1;
  border-radius: 6px;
  padding: 0.38rem 0.6rem;
  font-size: 0.84rem;
  color: #0f172a;
  background: #ffffff;
  outline: none;
  box-sizing: border-box;
}

.sl-input:focus {
  border-color: #3b82f6;
  box-shadow: 0 0 0 2px rgba(59, 130, 246, 0.12);
}

.sl-select {
  font-weight: 600;
  color: #334155;
}

.sl-btn-del {
  background: transparent;
  color: #dc2626;
  border: 1px solid #fecaca;
  padding: 0.28rem 0.55rem;
  border-radius: 6px;
  font-size: 0.76rem;
  font-weight: 600;
  cursor: pointer;
}

.sl-btn-del:hover {
  background: #fef2f2;
}

.sl-summary-panel {
  padding: 0.9rem 1.1rem;
}

.safety-summary-table th {
  text-align: center;
}

.safety-sum-cell {
  font-size: 0.82rem;
  line-height: 1.5;
  vertical-align: top;
}

.ssc-head {
  margin-bottom: 0.2rem;
}

.ssc-line {
  color: #334155;
  margin-bottom: 0.15rem;
}

.ssc-cap-note {
  font-size: 0.74rem;
  color: #b45309;
  margin-top: 0.25rem;
}

.text-amber-dark {
  color: #b45309;
  font-weight: 600;
}

/* ================= 8. 去掉数字输入框上下箭头 + 悬浮修改按钮 & 修正弹窗 ================= */
.competition-page input[type='number']::-webkit-outer-spin-button,
.competition-page input[type='number']::-webkit-inner-spin-button {
  -webkit-appearance: none;
  margin: 0;
}

.competition-page input[type='number'] {
  -moz-appearance: textfield;
  appearance: textfield;
}

.ind-reason-note {
  font-size: 0.71rem;
  color: #b45309;
  line-height: 1.35;
  margin-top: 2px;
}

.ind-display-cell {
  position: relative;
  display: flex;
  align-items: center;
  justify-content: flex-end;
  gap: 0.3rem;
  min-height: 30px;
  background: #f8fafc;
  border: 1px solid #cbd5e1;
  border-radius: 6px;
  padding: 0.2rem 0.5rem;
  cursor: pointer;
  transition: all 0.15s ease;
}

.ind-display-cell:hover {
  background: #ffffff;
  border-color: #3b82f6;
}

.ind-display-cell.ind-manual-cell {
  background: #fef3c7;
  border-color: #f59e0b;
  border-left: 3px solid #d97706;
  padding-left: 0.35rem;
}

.ind-display-cell.ind-manual-cell:hover {
  background: #fffbeb;
  border-color: #d97706;
}

.ind-val-text {
  font-size: 0.88rem;
  font-weight: 700;
  color: #0f172a;
  white-space: nowrap;
}

.ind-display-cell.ind-manual-cell .ind-val-text {
  color: #92400e;
}

.ind-val-text.is-empty {
  color: #94a3b8;
  font-weight: 500;
  font-size: 0.8rem;
}

.ind-hover-actions {
  position: absolute;
  right: 4px;
  top: 50%;
  transform: translateY(-50%);
  display: inline-flex;
  align-items: center;
  gap: 0.2rem;
  padding: 2px 3px;
  border-radius: 5px;
  background: rgba(255, 255, 255, 0.96);
  box-shadow: 0 2px 8px rgba(15, 23, 42, 0.14);
  opacity: 0;
  pointer-events: none;
  transition: opacity 0.15s ease;
  z-index: 2;
}

.ind-display-cell:hover .ind-hover-actions,
.ind-display-cell:focus-within .ind-hover-actions,
.ind-score-cell-wrap:hover .ind-hover-actions,
.ind-score-cell-wrap:focus-within .ind-hover-actions {
  opacity: 1;
  pointer-events: auto;
}

.btn-float-edit {
  border: 1px solid #bfdbfe;
  background: #eff6ff;
  color: #1d4ed8;
  font-size: 0.68rem;
  font-weight: 700;
  padding: 0.1rem 0.36rem;
  border-radius: 4px;
  cursor: pointer;
  white-space: nowrap;
  line-height: 1.25;
  transition: all 0.15s ease;
}

.btn-float-edit:hover {
  background: #2563eb;
  border-color: #2563eb;
  color: #ffffff;
}

.ind-score-cell-wrap {
  position: relative;
  display: inline-flex;
  align-items: center;
  justify-content: center;
  padding: 0.15rem 0.25rem;
  border-radius: 6px;
  cursor: pointer;
  white-space: nowrap;
  transition: background-color 0.15s ease;
}

.ind-score-cell-wrap:hover {
  background: #f1f5f9;
}

.ind-score-cell-wrap.is-manual-score {
  background: #fef3c7;
  border: 1px solid #f59e0b;
  padding: 0.15rem 0.4rem;
}

.ind-score-badge.score-manual {
  background: #fde68a;
  color: #92400e;
  border: 1px solid #f59e0b;
}

/* 修正弹窗 */
.ind-edit-modal-backdrop {
  position: fixed;
  inset: 0;
  background: rgba(15, 23, 42, 0.48);
  display: flex;
  align-items: center;
  justify-content: center;
  padding: 1rem;
  z-index: 1200;
}

.ind-edit-modal {
  width: 100%;
  max-width: 480px;
  background: #ffffff;
  border-radius: 14px;
  box-shadow: 0 20px 50px rgba(15, 23, 42, 0.24);
  overflow: hidden;
  border: 1px solid #e2e8f0;
}

.iem-head {
  display: flex;
  align-items: flex-start;
  justify-content: space-between;
  padding: 1rem 1.25rem 0.85rem;
  border-bottom: 1px solid #e2e8f0;
  background: #f8fafc;
}

.iem-head h4 {
  margin: 0;
  font-size: 1rem;
  font-weight: 800;
  color: #0f172a;
}

.iem-sub {
  margin-top: 0.25rem;
  font-size: 0.82rem;
  color: #475569;
}

.iem-close {
  border: none;
  background: transparent;
  color: #64748b;
  font-size: 1rem;
  cursor: pointer;
  padding: 0.15rem 0.4rem;
  border-radius: 6px;
}

.iem-close:hover {
  background: #e2e8f0;
  color: #0f172a;
}

.iem-tabs {
  display: flex;
  gap: 0.35rem;
  padding: 0.75rem 1.25rem 0;
  background: #ffffff;
}

.iem-tab-btn {
  flex: 1;
  display: inline-flex;
  align-items: center;
  justify-content: center;
  gap: 0.35rem;
  padding: 0.48rem 0.6rem;
  border: 1px solid #e2e8f0;
  background: #f8fafc;
  color: #475569;
  font-size: 0.8rem;
  font-weight: 600;
  border-radius: 8px;
  cursor: pointer;
  transition: all 0.15s ease;
}

.iem-tab-btn.active {
  background: #eff6ff;
  border-color: #3b82f6;
  color: #1d4ed8;
  font-weight: 700;
}

.iem-tab-dot {
  width: 6px;
  height: 6px;
  border-radius: 50%;
  background: #d97706;
}

.iem-body {
  padding: 1rem 1.25rem;
  display: flex;
  flex-direction: column;
  gap: 0.9rem;
}

.iem-original-box {
  display: flex;
  align-items: center;
  justify-content: space-between;
  background: #f8fafc;
  border: 1px dashed #cbd5e1;
  border-radius: 8px;
  padding: 0.55rem 0.8rem;
  font-size: 0.84rem;
}

.iem-orig-label {
  color: #64748b;
  font-weight: 600;
}

.iem-orig-val {
  color: #0f172a;
  font-weight: 700;
}

.iem-field {
  display: flex;
  flex-direction: column;
  gap: 0.35rem;
}

.iem-label {
  font-size: 0.82rem;
  font-weight: 700;
  color: #334155;
}

.iem-req {
  color: #dc2626;
}

.iem-input-wrap {
  display: flex;
  align-items: center;
  gap: 0.5rem;
  border: 1px solid #cbd5e1;
  border-radius: 8px;
  padding: 0.45rem 0.75rem;
  background: #ffffff;
}

.iem-input-wrap:focus-within {
  border-color: #3b82f6;
  box-shadow: 0 0 0 2px rgba(59, 130, 246, 0.15);
}

.iem-num-input {
  flex: 1;
  border: none;
  outline: none;
  font-size: 1rem;
  font-weight: 700;
  color: #0f172a;
  background: transparent;
}

.iem-unit {
  font-size: 0.82rem;
  color: #64748b;
  font-weight: 600;
}

.iem-field-tip {
  margin: 0;
  font-size: 0.75rem;
  color: #64748b;
  line-height: 1.4;
}

.iem-textarea {
  width: 100%;
  border: 1px solid #cbd5e1;
  border-radius: 8px;
  padding: 0.55rem 0.75rem;
  font-size: 0.85rem;
  color: #0f172a;
  font-family: inherit;
  resize: vertical;
  box-sizing: border-box;
  outline: none;
}

.iem-textarea:focus {
  border-color: #3b82f6;
  box-shadow: 0 0 0 2px rgba(59, 130, 246, 0.15);
}

.iem-error {
  background: #fef2f2;
  border: 1px solid #fecaca;
  color: #dc2626;
  font-size: 0.8rem;
  font-weight: 600;
  padding: 0.45rem 0.7rem;
  border-radius: 6px;
}

.iem-foot {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 0.75rem;
  padding: 0.85rem 1.25rem;
  border-top: 1px solid #e2e8f0;
  background: #f8fafc;
}

.iem-foot-right {
  display: flex;
  align-items: center;
  gap: 0.55rem;
  margin-left: auto;
}

.iem-btn-restore {
  border: 1px solid #f59e0b;
  background: #fffbeb;
  color: #b45309;
  font-size: 0.82rem;
  font-weight: 700;
  padding: 0.45rem 0.8rem;
  border-radius: 8px;
  cursor: pointer;
}

.iem-btn-restore:hover {
  background: #fef3c7;
}

.iem-btn-cancel {
  border: 1px solid #cbd5e1;
  background: #ffffff;
  color: #475569;
  font-size: 0.84rem;
  font-weight: 600;
  padding: 0.45rem 0.9rem;
  border-radius: 8px;
  cursor: pointer;
}

.iem-btn-cancel:hover {
  background: #f1f5f9;
}

.iem-btn-confirm {
  border: none;
  background: #2563eb;
  color: #ffffff;
  font-size: 0.84rem;
  font-weight: 700;
  padding: 0.45rem 1rem;
  border-radius: 8px;
  cursor: pointer;
}

.iem-btn-confirm:hover {
  background: #1d4ed8;
}

.iem-btn-danger {
  border: none;
  background: #dc2626;
  color: #ffffff;
  font-size: 0.84rem;
  font-weight: 700;
  padding: 0.45rem 1rem;
  border-radius: 8px;
  cursor: pointer;
}

.iem-btn-danger:hover {
  background: #b91c1c;
}

.lb-actions-group {
  display: inline-flex;
  align-items: center;
  justify-content: center;
  gap: 0.35rem;
  flex-wrap: wrap;
}

.btn-lb-disqualify {
  border: 1px solid #fecaca;
  background: #fff5f5;
  color: #dc2626;
  font-size: 0.74rem;
  font-weight: 600;
  padding: 0.28rem 0.55rem;
  border-radius: 6px;
  cursor: pointer;
  white-space: nowrap;
  transition: all 0.15s ease;
}

.btn-lb-disqualify:hover {
  background: #fee2e2;
  border-color: #f87171;
}

.btn-lb-disqualify.active {
  background: #dc2626;
  border-color: #dc2626;
  color: #ffffff;
}

/* 其他单位额外嘉奖卡片与结果总览标签样式 */
.custom-extra-card {
  margin-top: 1.35rem;
  border-style: dashed;
}

.custom-extra-ov-list {
  display: flex;
  flex-direction: column;
  gap: 8px;
}

.custom-extra-ov-item {
  display: flex;
  flex-direction: column;
  gap: 4px;
}

.custom-extra-ov-head {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 6px;
}

.custom-extra-ov-tag {
  display: inline-flex;
  align-items: center;
  padding: 3px 10px;
  border-radius: 999px;
  background: #fef3c7;
  color: #92400e;
  border: 1px solid #fde68a;
  font-size: 0.78rem;
  font-weight: 600;
}

.custom-extra-ov-tag.tag-pending {
  background: #fffbeb;
  color: #b45309;
  border-color: #fcd34d;
}

.custom-extra-ov-tag.tag-rejected {
  background: #f1f5f9;
  color: #64748b;
  border-color: #cbd5e1;
  text-decoration: line-through;
}

.custom-extra-ov-item.is-unapproved .custom-extra-ov-reason {
  border-left-color: #cbd5e1;
  color: #64748b;
}

.custom-extra-ov-reason {
  background: #f8fafc;
  border-left: 3px solid #f59e0b;
  border-radius: 0 6px 6px 0;
  padding: 5px 10px;
  font-size: 0.78rem;
  line-height: 1.55;
  color: #334155;
  white-space: pre-wrap;
  word-break: break-word;
}

/* 响应式适配：平板过渡与手机窄屏全页面组深度排版优化 */
@media (max-width: 1200px) {
  .calc-kpi-grid {
    grid-template-columns: repeat(3, 1fr);
  }
  .base-reward-grid {
    grid-template-columns: repeat(4, 1fr);
  }
}

@media (max-width: 1024px) {
  .mgmt-grid,
  .overview-analytics-grid {
    grid-template-columns: 1fr;
  }
  .oa-stat-row {
    grid-template-columns: repeat(2, 1fr);
  }
  .competition-tabs {
    overflow-x: auto;
    -webkit-overflow-scrolling: touch;
    scrollbar-width: none;
  }
  .competition-tabs::-webkit-scrollbar {
    display: none;
  }
  .tab-btn {
    flex-shrink: 0;
    white-space: nowrap;
  }
}

@media (max-width: 900px) {
  .rules-overview-grid {
    grid-template-columns: 1fr;
  }
  .calc-kpi-grid {
    grid-template-columns: repeat(2, 1fr);
  }
  .base-reward-grid {
    grid-template-columns: repeat(2, 1fr);
  }
  .topbar-hero {
    flex-direction: column;
    align-items: flex-start;
  }
  .hero-right {
    width: 100%;
    justify-content: space-between;
  }

  /* 宽表在窄屏下保持最小列宽并在 .table-responsive 内部横向滚动，彻底消除内容串行折行 */
  .overview-leaderboard-table {
    min-width: 860px;
  }
  .overview-leaderboard-table th,
  .overview-leaderboard-table td,
  .overview-leaderboard-table .lb-actions-group {
    white-space: nowrap;
    flex-wrap: nowrap;
  }
  .custom-extra-ov-table {
    min-width: 580px;
  }
  .custom-extra-ov-table th,
  .custom-extra-ov-table td:nth-child(1),
  .custom-extra-ov-table td:nth-child(2),
  .custom-extra-ov-table td:nth-child(4) {
    white-space: nowrap;
  }
  .matrix-table {
    min-width: 880px;
  }
  .unit-ind-table {
    min-width: 780px;
  }
  .unit-ind-table th,
  .unit-ind-table td:not(:nth-child(8)) {
    white-space: nowrap;
  }
  .complaints-table {
    min-width: 900px;
  }
  .complaints-table th,
  .complaints-table td:not(:nth-child(9)) {
    white-space: nowrap;
  }
  .season-table {
    min-width: 820px;
  }
  .season-table th,
  .season-table td {
    white-space: nowrap;
  }
  .season-matrix-table {
    min-width: 680px;
  }
  .season-matrix-table th,
  .season-matrix-table td {
    white-space: nowrap;
  }
  .safety-summary-table {
    min-width: 720px;
  }
  .safety-summary-table th,
  .safety-summary-table td:nth-child(1),
  .safety-summary-table td:nth-child(2),
  .safety-summary-table td:nth-child(6) {
    white-space: nowrap;
  }
}

@media (max-width: 768px) {
  .competition-page {
    overflow-x: clip;
  }

  .competition-main {
    padding: 0.7rem 0.75rem 2.25rem;
  }

  /* 顶部 Hero 与操作按钮组 */
  .topbar-hero {
    padding: 0.95rem 1rem;
    border-radius: 12px;
    gap: 0.85rem;
    margin-bottom: 0.85rem;
  }

  .title-with-badge {
    gap: 0.75rem;
    align-items: flex-start;
  }

  .trophy-icon {
    width: 40px;
    height: 40px;
    font-size: 1.55rem;
    border-radius: 10px;
    flex-shrink: 0;
  }

  .title-row {
    gap: 0.45rem;
  }

  .title-row h2 {
    font-size: 1.15rem;
    line-height: 1.3;
  }

  .hero-sub {
    font-size: 0.76rem;
    line-height: 1.4;
  }

  .hero-right {
    flex-direction: column;
    align-items: stretch;
    gap: 0.65rem;
  }

  .month-selector-card {
    width: 100%;
    box-sizing: border-box;
    justify-content: space-between;
    padding: 0.45rem 0.75rem;
  }

  .month-select-inner {
    flex: 1;
    flex-direction: row;
    align-items: center;
    justify-content: space-between;
    gap: 0.5rem;
  }

  .month-label {
    margin-bottom: 0;
    font-size: 0.76rem;
    white-space: nowrap;
  }

  .month-select {
    flex: 1;
    max-width: 220px;
  }

  .hero-actions {
    display: grid;
    grid-template-columns: repeat(2, 1fr);
    gap: 0.48rem;
    width: 100%;
  }

  .btn-hero {
    width: 100%;
    justify-content: center;
    padding: 0.52rem 0.6rem;
    font-size: 0.78rem;
    white-space: nowrap;
  }

  .fetch-badge-live {
    display: none;
  }

  /* 状态条与锁定条 */
  .status-ribbon-bar {
    padding: 0.6rem 0.85rem;
    margin-bottom: 0.8rem;
    flex-direction: column;
    align-items: flex-start;
    gap: 0.5rem;
  }

  .status-ribbon-inner {
    flex-wrap: wrap;
    width: 100%;
    font-size: 0.78rem;
    line-height: 1.45;
  }

  .status-ribbon-lock {
    width: 100%;
    box-sizing: border-box;
    justify-content: space-between;
    flex-wrap: wrap;
    border-radius: 8px;
    padding: 0.4rem 0.65rem;
    gap: 0.45rem;
  }

  /* 主导航标签栏：横向流畅滑动 */
  .competition-tabs {
    padding: 0.3rem;
    gap: 0.35rem;
    margin-bottom: 0.9rem;
    border-radius: 10px;
  }

  .tab-btn {
    padding: 0.5rem 0.85rem;
    font-size: 0.82rem;
    gap: 0.35rem;
  }

  .tab-icon {
    font-size: 0.92rem;
  }

  .tab-amount-chip,
  .tab-safety-chip {
    font-size: 0.68rem;
    padding: 0.1rem 0.4rem;
  }

  /* 通用内容块与标题区 */
  .content-block,
  .overview-block,
  .oa-card,
  .unit-vertical-card {
    padding: 0.9rem 0.85rem;
    margin-bottom: 0.9rem;
    border-radius: 10px;
    min-width: 0;
    max-width: 100%;
    box-sizing: border-box;
  }

  .unit-vertical-card {
    padding: 0;
  }

  .block-header,
  .table-control-header,
  .sub-section-title {
    flex-direction: column;
    align-items: flex-start;
    gap: 0.5rem;
  }

  .tch-left {
    gap: 0.35rem;
  }

  .tch-left h4,
  .bh-left h4,
  .oa-header h4 {
    font-size: 0.96rem;
  }

  .sst-hint-group {
    flex-wrap: wrap;
    gap: 0.4rem;
  }

  /* 规则页与评分测算台卡片 */
  .rule-card {
    padding: 0.95rem 0.9rem;
  }

  .rules-detail-grid {
    grid-template-columns: 1fr;
  }

  .units-nav-toolbar {
    position: static;
    width: 100%;
    max-width: 100%;
    min-width: 0;
    box-sizing: border-box;
    padding: 0.75rem 0.85rem;
    flex-direction: column;
    align-items: stretch;
    gap: 0.65rem;
  }

  .unt-left {
    width: 100%;
    max-width: 100%;
    min-width: 0;
    flex-direction: column;
    align-items: flex-start;
    gap: 0.45rem;
  }

  .unt-pills {
    width: 100%;
    max-width: 100%;
    min-width: 0;
    display: flex;
    flex-wrap: wrap;
    gap: 0.4rem;
  }

  .unt-pill-btn {
    flex-shrink: 0;
    white-space: nowrap;
    padding: 0.3rem 0.58rem;
  }

  .unt-right {
    justify-content: space-between;
    flex-wrap: wrap;
  }

  /* 测算台单位卡片 Header */
  .uvc-header {
    padding: 0.75rem 0.85rem;
    gap: 0.65rem;
  }

  .uvc-title {
    font-size: 1.02rem;
  }

  .uvc-header-right {
    width: 100%;
    display: grid;
    grid-template-columns: repeat(2, minmax(0, 1fr));
    gap: 0.45rem;
  }

  .uvc-stat-pill {
    width: 100%;
    box-sizing: border-box;
    justify-content: space-between;
  }

  .btn-toggle-expand {
    grid-column: 1 / -1;
    justify-content: center;
    width: 100%;
  }

  .uvc-body {
    padding: 0.75rem 0.85rem;
  }

  .mgmt-box {
    padding: 0.85rem;
  }

  .civic-input-row {
    gap: 0.45rem;
  }

  .btn-goto-ledger-pill {
    margin-left: 0;
  }

  /* 弹窗移动端适配 */
  .ind-edit-modal-backdrop {
    padding: 0.65rem;
  }

  .ind-edit-modal {
    max-width: 100%;
    border-radius: 12px;
  }

  .iem-head,
  .iem-body,
  .iem-foot {
    padding-left: 0.95rem;
    padding-right: 0.95rem;
  }

  .iem-tabs {
    padding-left: 0.95rem;
    padding-right: 0.95rem;
    flex-wrap: wrap;
  }
}

/* 触屏或窄屏下避免悬停“修改”浮层遮挡数值，仅保留可直接点按的 ↺ 还原按钮 */
@media (max-width: 768px), (hover: none) {
  .ind-display-cell .btn-float-edit,
  .ind-score-cell-wrap .btn-float-edit,
  .ind-locked-complaint-cell .ind-hover-actions {
    display: none;
  }

  .ind-display-cell.ind-manual-cell .ind-hover-actions,
  .ind-score-cell-wrap.is-manual-score .ind-hover-actions {
    position: static;
    transform: none;
    opacity: 1;
    pointer-events: auto;
    background: transparent;
    box-shadow: none;
    padding: 0;
    margin-left: 0.15rem;
  }
}

@media (max-width: 640px) {
  /* 手机窄屏 KPI 双列紧凑网格 */
  .calc-kpi-grid,
  .extra-kpi-grid {
    grid-template-columns: repeat(2, 1fr);
    gap: 0.6rem;
    margin-bottom: 0.9rem;
  }

  .calc-kpi-grid:not(.extra-kpi-grid) .calc-kpi-card:last-child {
    grid-column: 1 / -1;
  }

  .calc-kpi-card {
    padding: 0.72rem 0.75rem;
    gap: 0.55rem;
    border-radius: 10px;
  }

  .kpi-icon {
    width: 32px;
    height: 32px;
    font-size: 1.05rem;
    border-radius: 8px;
  }

  .kpi-label {
    font-size: 0.7rem;
  }

  .kpi-val {
    font-size: 1.05rem;
  }

  .kpi-sub {
    font-size: 0.66rem;
    line-height: 1.3;
  }

  .base-reward-grid {
    grid-template-columns: repeat(2, 1fr);
    gap: 0.55rem;
  }

  .base-reward-grid > :last-child:nth-child(odd) {
    grid-column: 1 / -1;
  }

  /* 安全考核台账手机端卡片化重排 */
  .sl-toolbar {
    padding: 0.85rem;
    gap: 0.65rem;
  }

  .sl-stats-inline {
    flex-wrap: wrap;
    font-size: 0.74rem;
    gap: 0.3rem;
  }

  .sl-toolbar-right,
  .sl-view-switch {
    width: 100%;
    display: flex;
  }

  .sl-switch-btn {
    flex: 1;
    text-align: center;
    padding: 0.42rem 0.5rem;
  }

  .sl-unit-block {
    padding: 0.75rem 0.85rem;
  }

  .sl-records-table,
  .sl-records-table tbody {
    display: block;
    width: 100%;
  }

  .sl-records-table tr {
    display: flex;
    flex-wrap: wrap;
    align-items: center;
    gap: 0.45rem;
    padding: 0.55rem 0;
    border-bottom: 1px dashed #e2e8f0;
  }

  .sl-records-table tr:last-child {
    border-bottom: none;
  }

  .sl-records-table td {
    display: block;
    padding: 0;
  }

  .sl-col-cat {
    flex: 1 1 calc(100% - 68px);
    width: auto;
    padding-right: 0 !important;
  }

  .sl-col-act {
    width: auto;
    flex: 0 0 auto;
  }

  .sl-col-desc {
    flex: 1 1 100%;
    width: 100%;
    padding-right: 0 !important;
  }

  /* 投诉率排名直方图在手机端改为两行卡片 */
  .complaint-bar-row {
    flex-wrap: wrap;
    gap: 0.4rem;
    padding: 0.55rem 0.65rem;
    background: #f8fafc;
    border: 1px solid #e2e8f0;
    border-radius: 8px;
  }

  .cbar-unit-info {
    width: auto;
    flex: 1;
  }

  .cbar-score-pill {
    margin-left: auto;
    font-size: 0.8rem;
  }

  .cbar-track-wrap {
    order: 3;
    flex: 0 0 100%;
    width: 100%;
    height: 24px;
  }

  /* 额外嘉奖手机窄屏排版 */
  .extra-quick-nav {
    padding: 0.5rem 0.6rem;
    gap: 0.4rem;
    flex-wrap: nowrap;
    overflow-x: auto;
    -webkit-overflow-scrolling: touch;
    scrollbar-width: none;
  }

  .extra-quick-nav::-webkit-scrollbar {
    display: none;
  }

  .extra-nav-pill {
    flex-shrink: 0;
    white-space: nowrap;
    padding: 0.3rem 0.6rem;
    font-size: 0.76rem;
  }

  .extra-units-grid {
    gap: 0.9rem;
  }

  .extra-unit-head {
    padding: 0.75rem 0.85rem;
    gap: 0.65rem;
  }

  .euh-name {
    font-size: 1rem;
  }

  .euh-right {
    width: 100%;
    display: grid;
    grid-template-columns: repeat(3, minmax(0, 1fr));
    gap: 0.45rem;
  }

  .euh-stat {
    align-items: flex-start;
    background: rgba(255, 255, 255, 0.72);
    border: 1px solid #e2e8f0;
    border-radius: 6px;
    padding: 0.32rem 0.45rem;
  }

  .euh-stat-total {
    padding-left: 0.45rem;
    border-left: 1px solid #e2e8f0;
  }

  .euh-label {
    font-size: 0.66rem;
  }

  .btn-add-extra {
    grid-column: 1 / -1;
    width: 100%;
    text-align: center;
    padding: 0.48rem 0.75rem;
  }

  .extra-unit-body {
    padding: 0.75rem 0.85rem 0.9rem;
  }

  .extra-empty-row {
    flex-direction: column;
    align-items: flex-start;
    gap: 0.4rem;
  }

  .extra-record-card {
    padding: 0.68rem 0.72rem;
  }

  .extra-record-top {
    gap: 0.5rem;
  }

  .extra-row-idx {
    margin-top: 0;
  }

  .extra-field-unit,
  .extra-field-title,
  .extra-field-remark {
    flex: 1 1 100%;
    min-width: 0;
  }

  .extra-field-amount {
    flex: 1 1 120px;
    min-width: 110px;
  }

  .extra-field-approve,
  .extra-field-action {
    flex: 0 0 auto;
  }

  /* 结果总览与弹窗按钮 */
  .oa-stat-row {
    grid-template-columns: repeat(2, 1fr);
    gap: 0.5rem;
  }

  .oa-issue-reward {
    margin-left: 0;
    width: 100%;
  }

  .iem-foot {
    flex-direction: column;
    align-items: stretch;
    gap: 0.5rem;
  }

  .iem-foot-right {
    display: grid;
    grid-template-columns: 1fr 1fr;
    gap: 0.5rem;
  }

  .iem-btn-cancel,
  .iem-btn-confirm,
  .iem-btn-restore,
  .iem-btn-danger {
    width: 100%;
    text-align: center;
  }
}
</style>
