import { createRouter, createWebHistory } from 'vue-router'
import { useAuthStore } from '../projects/daily_report_25_26/store/auth'
import { canAccessDailyBrief, canAccessPeriodReport } from '../projects/daily_report_25_26/composables/dailyBriefPresentation'

const routes = [
  {
    path: '/projects/daily_report_25_26/pages/data_corrections',
    component: () => import('../projects/daily_report_25_26/pages/DataCorrectionsView.vue'),
    meta: { title: '数据修正申请记录' },
  },
  {
    path: '/projects/daily_report_25_26/pages/period_report',
    component: () => import('../projects/daily_report_25_26/pages/PeriodReportView.vue'),
    meta: { title: '生产运行汇报' },
  },
  {
    path: '/',
    redirect: '/login',
  },
  {
    path: '/login',
    component: () => import('../pages/LoginView.vue'),
  },
  {
    path: '/projects',
    component: () => import('../pages/ProjectSelectView.vue'),
  },
  {
    path: '/projects/:projectKey',
    component: () => import('../pages/ProjectEntryView.vue'),
  },
  {
    path: '/projects/page_showcase/view/:fileName',
    component: () => import('../projects/page_showcase/pages/PageShowcaseViewerView.vue'),
  },
  {
    path: '/projects/monthly_data_show/import-workspace',
    component: () => import('../projects/monthly_data_show/pages/MonthlyDataShowEntryView.vue'),
  },
  {
    path: '/projects/monthly_data_show/query-tool',
    component: () => import('../projects/monthly_data_show/pages/MonthlyDataShowQueryToolView.vue'),
  },
  {
    path: '/projects/monthly_data_show/competition',
    component: () => import('../projects/monthly_data_show/pages/HeatingCompetitionView.vue'),
    meta: { title: '供暖期指标竞赛专题' },
  },
  {
    path: '/projects/:projectKey/spring-dashboard',
    component: () => import('../projects/daily_report_spring_festval_2026/pages/SpringFestivalDashboardView.vue'),
  },
  {
    path: '/projects/:projectKey/pages',
    component: () => import('../projects/daily_report_25_26/pages/PageSelectView.vue'),
  },
  {
    path: '/projects/daily_report_25_26/pages/daily_brief',
    component: () => import('../projects/daily_report_25_26/pages/DailyBriefView.vue'),
    meta: { title: '每日简报' },
  },
  {
    path: '/projects/daily_report_25_26/pages/joint_evaluation',
    component: () => import('../projects/daily_report_25_26/pages/JointEvaluationView.vue'),
    meta: { title: '主城区供热联合评价模型' },
  },
  {
    path: '/projects/insulation_pipe_supply_2026/pages/:pageKey',
    component: () => import('../projects/insulation_pipe_supply_2026/pages/TubeProjectPageRouterView.vue'),
  },
  {
    path: '/projects/smart_heating_platform/pages/dashboard',
    component: () => import('../projects/smart_heating_platform/pages/ExecutiveDashboardView.vue'),
    meta: { title: '智慧供热运行驾驶舱' },
  },
  {
    path: '/projects/smart_heating_platform/pages/dcs_workbench',
    component: () => import('../projects/smart_heating_platform/pages/DcsWorkbenchView.vue'),
    meta: { title: 'DCS工艺监控台（试验）' },
  },
  {
    path: '/projects/smart_heating_platform/pages/hourly_report',
    component: () => import('../projects/smart_heating_platform/pages/HourlyReportView.vue'),
    meta: { title: '逐小时精细化运行报告' },
  },
  {
    path: '/projects/smart_heating_platform/pages/daily_report',
    component: () => import('../projects/smart_heating_platform/pages/DailyReportView.vue'),
    meta: { title: '每日运行报告' },
  },
  {
    path: '/projects/smart_heating_platform/pages/fault_audit',
    component: () => import('../projects/smart_heating_platform/pages/FaultAuditView.vue'),
    meta: { title: '异常数据监测' },
  },
  {
    path: '/projects/smart_heating_platform/pages/dict_center',
    component: () => import('../projects/smart_heating_platform/pages/DictCenterView.vue'),
    meta: { title: '8类主体台账' },
  },
  {
    path: '/projects/smart_heating_platform/pages/algorithm_guide',
    component: () => import('../projects/smart_heating_platform/pages/AlgorithmGuideView.vue'),
    meta: { title: '算法说明' },
  },
  {
    path: '/projects/smart_heating_platform/pages/settings',
    component: () => import('../projects/smart_heating_platform/pages/SettingsView.vue'),
    meta: { title: '采集与计算选项' },
  },
  {
    path: '/projects/smart_heating_platform/pages/cleaning_pipeline',
    component: () => import('../projects/smart_heating_platform/pages/CleaningPipelineView.vue'),
    meta: { title: '数据清洗与过滤透视' },
  },
  {
    path: '/projects/:projectKey/pages/:pageKey/sheets',
    component: () => import('../projects/daily_report_25_26/pages/Sheets.vue'),
  },
  {
    path: '/projects/:projectKey/pages/:pageKey/dashboard',
    component: () => import('../projects/daily_report_25_26/pages/DashBoard.vue'),
  },
  {
    path: '/projects/:projectKey/pages/:pageKey/sheets/:sheetKey',
    component: () => import('../projects/daily_report_25_26/pages/DataEntryView.vue'),
  },
  {
    path: '/projects/:projectKey/pages/:pageKey/approval/:sheetKey',
    component: () => import('../projects/daily_report_25_26/pages/ApprovalView.vue'),
  },
  {
    path: '/projects/:projectKey/pages/:pageKey/display',
    component: () => import('../projects/daily_report_25_26/pages/DisplayView.vue'),
  },
  {
    path: '/projects/:projectKey/pages/:pageKey/data-analysis',
    component: () => import('../projects/daily_report_25_26/pages/DataAnalysisView.vue'),
  },
  {
    path: '/projects/:projectKey/pages/spot_electricity',
    component: () => import('../projects/daily_report_25_26/pages/SpotElectricityView.vue'),
    meta: { title: '电力现货市场' },
  },
  {
    path: '/projects/:projectKey/pages/dynamic_plan',
    component: () => import('../projects/daily_report_25_26/pages/DynamicPlanMetricsView.vue'),
    meta: { title: '计划情景分解模型（测试）' },
  },
  {
    path: '/projects/:projectKey/pages/global_management',
    component: () => import('../projects/daily_report_25_26/pages/GlobalManagementView.vue'),
    meta: { title: '全局管理中心' },
  },
  {
    path: '/projects/meeting_assistant/pages/leader_speeches',
    component: () => import('../projects/meeting_assistant/pages/LeaderSpeechesView.vue'),
    meta: { title: '讲话记录' },
  },
  {
    path: '/projects/meeting_assistant/pages/meeting_seating',
    component: () => import('../projects/meeting_seating/pages/MeetingSeatingEntryView.vue'),
    meta: { title: '会议排座助手' },
  },
  {
    path: '/projects/:projectKey/pages/dispatch_info',
    component: () => import('../projects/daily_report_25_26/pages/DispatchInfoView.vue'),
    meta: { title: '调度信息' },
  },
  {
    path: '/admin-console',
    component: () => import('../projects/daily_report_25_26/pages/AdminConsoleView.vue'),
  },
  {
    path: '/admin-file-editor',
    component: () => import('../projects/daily_report_25_26/pages/AdminFileEditorWindow.vue'),
  },
  {
    path: '/projects/:projectKey/pages/:pageKey/display/:sheetKey',
    component: () => import('../projects/daily_report_25_26/pages/DisplayRuntimeView.vue'),
  },
  {
    path: '/debug/runtime-eval',
    component: () => import('../projects/daily_report_25_26/pages/RuntimeEvalDebug.vue'),
  },
  {
    path: '/forbidden',
    component: () => import('../pages/ForbiddenView.vue'),
  },
]

const router = createRouter({
  history: createWebHistory(import.meta.env.BASE_URL),
  routes,
})

function makeForbiddenRedirect(to, projectKey = '', pageKey = '') {
  return {
    path: '/forbidden',
    query: {
      projectKey: projectKey || '',
      pageKey: pageKey || '',
      from: to.fullPath || to.path,
    },
  }
}

router.beforeEach(async (to) => {
  const auth = useAuthStore()
  await auth.bootstrap()

  // 1. 基础登录状态守卫
  if (to.path === '/') {
    return auth.isAuthenticated ? '/projects' : '/login'
  }
  if (to.path !== '/login' && to.path !== '/dashboard' && !auth.isAuthenticated) {
    return '/login'
  }
  if (to.path === '/login' && auth.isAuthenticated) {
    return '/projects'
  }
  if (to.path === '/projects' || to.path === '/login' || to.path === '/forbidden') {
    return true
  }

  // 使用路由元信息覆盖尾斜杠和大小写等匹配形式，仅允许精确的管理员组。
  if (to.meta.globalAdminOnly) {
    return auth.user?.group === 'Global_admin'
      ? true : makeForbiddenRedirect(to, 'daily_report_25_26', 'period_report')
  }

  // 每日简报独立校验，防止绕过入口直接输入地址，仅限 Global_admin
  if (to.path === '/projects/daily_report_25_26/pages/daily_brief') {
    return canAccessDailyBrief('daily_report_25_26', auth.user)
      ? true : makeForbiddenRedirect(to, 'daily_report_25_26', 'daily_brief')
  }

  // 主城区供热联合评价模型独立校验：凡是有权访问生产日报项目的用户组均可进入
  if (to.path === '/projects/daily_report_25_26/pages/joint_evaluation') {
    return auth.hasProjectAccess('daily_report_25_26')
      ? true : makeForbiddenRedirect(to, 'daily_report_25_26', 'joint_evaluation')
  }

  // 生产运行汇报独立校验，开放给 Global_admin 与 Group_admin
  if (to.path === '/projects/daily_report_25_26/pages/period_report') {
    return canAccessPeriodReport('daily_report_25_26', auth.user)
      ? true : makeForbiddenRedirect(to, 'daily_report_25_26', 'period_report')
  }

  // 2. 全局管理后台权限校验
  if (to.path === '/projects/daily_report_25_26/pages/data_corrections') {
    return auth.hasProjectAccess('daily_report_25_26') &&
      (auth.user?.group === 'Global_admin' || auth.hasPageAccess('daily_report_25_26', 'data_entry'))
      ? true : makeForbiddenRedirect(to, 'daily_report_25_26', 'data_entry')
  }

  // 2. 全局管理后台权限校验
  if (to.path === '/admin-console' || to.path === '/admin-file-editor') {
    if (!auth.canAccessAdminConsole) {
      return makeForbiddenRedirect(to, '', 'admin_console')
    }
    return true
  }

  // 3. 独立非参数化子项目页面权限校验
  if (to.path.startsWith('/projects/monthly_data_show/')) {
    const isImportWorkspace = to.path === '/projects/monthly_data_show/import-workspace'
    const isQueryTool = to.path === '/projects/monthly_data_show/query-tool'
    const isCompetition = to.path === '/projects/monthly_data_show/competition'

    if (isImportWorkspace) {
      if (!auth.hasPageAccess('monthly_data_show', 'projects_monthly_data_show_import_workspace')) {
        return makeForbiddenRedirect(to, 'monthly_data_show', 'projects_monthly_data_show_import_workspace')
      }
      return true
    }

    if (isQueryTool) {
      if (!auth.hasPageAccess('monthly_data_show', 'projects_monthly_data_show_query_tool')) {
        return makeForbiddenRedirect(to, 'monthly_data_show', 'projects_monthly_data_show_query_tool')
      }
      return true
    }

    if (isCompetition) {
      if (!auth.hasPageAccess('monthly_data_show', 'competition')) {
        return makeForbiddenRedirect(to, 'monthly_data_show', 'competition')
      }
      return true
    }
  }

  if (to.path.startsWith('/projects/page_showcase/')) {
    if (!auth.hasPageAccess('page_showcase', 'workspace')) {
      return makeForbiddenRedirect(to, 'page_showcase', 'workspace')
    }
    return true
  }

  if (to.path === '/debug/runtime-eval') {
    if (!auth.hasPageAccess('daily_report_25_26', 'debug_runtime_eval')) {
      return makeForbiddenRedirect(to, 'daily_report_25_26', 'debug_runtime_eval')
    }
    return true
  }

  // 4. 春节看板专属路由校验
  if (to.path.endsWith('/spring-dashboard')) {
    const projectKey = String(to.params.projectKey || 'daily_report_spring_festval_2026')
    if (!auth.hasPageAccess(projectKey, 'mini_entry')) {
      return makeForbiddenRedirect(to, projectKey, 'mini_entry')
    }
    return true
  }

  // 5. 保温管物流链专属子路由校验
  if (to.path.startsWith('/projects/insulation_pipe_supply_2026/pages/')) {
    const pageKey = String(to.params.pageKey || '').trim()
    if (!auth.hasPageAccess('insulation_pipe_supply_2026', pageKey)) {
      return makeForbiddenRedirect(to, 'insulation_pipe_supply_2026', pageKey)
    }
    return true
  }

  // 5.1 电力现货市场数据板块专属路由校验：凡是有权访问该项目的用户均可直接进入
  if (to.path.endsWith('/pages/spot_electricity')) {
    const pKey = String(to.params.projectKey || 'daily_report_25_26').trim()
    if (!auth.hasProjectAccess(pKey)) {
      return makeForbiddenRedirect(to, pKey, 'spot_electricity')
    }
    return true
  }

  // 5.1.1 计划动态分解模块专属路由校验：凡是有权访问该项目的用户均可直接进入
  if (to.path.endsWith('/pages/dynamic_plan')) {
    const pKey = String(to.params.projectKey || 'daily_report_25_26').trim()
    if (!auth.hasProjectAccess(pKey)) {
      return makeForbiddenRedirect(to, pKey, 'dynamic_plan')
    }
    return true
  }

  // 5.2 生产日报全局管理中心专属路由校验
  if (to.path.endsWith('/pages/global_management')) {
    const pKey = String(to.params.projectKey || 'daily_report_25_26').trim()
    if (!auth.hasProjectAccess(pKey)) {
      return makeForbiddenRedirect(to, pKey, 'global_management')
    }
    if (!auth.hasPageAccess(pKey, 'global_management')) {
      return makeForbiddenRedirect(to, pKey, 'global_management')
    }
    return true
  }

  // 5.3 智慧供热管理平台数智分析与辅助决策系统页面群：严格仅限 Global_admin 访问（直接以角色放行，不因本地旧缓存误拦）
  if (to.path.startsWith('/projects/smart_heating_platform/pages/')) {
    if (!auth.isGlobalAdmin) {
      return makeForbiddenRedirect(to, 'smart_heating_platform', String(to.path.split('/').pop() || ''))
    }
    return true
  }

  // 5.4 会议助手与会议排座助手：严格仅限 Global_admin 访问
  if (
    to.path === '/projects/meeting_assistant' ||
    to.path.startsWith('/projects/meeting_assistant/') ||
    to.path === '/projects/meeting_seating' ||
    to.path.startsWith('/projects/meeting_seating/')
  ) {
    if (!auth.isGlobalAdmin) {
      const targetProject = to.path.startsWith('/projects/meeting_assistant')
        ? 'meeting_assistant'
        : 'meeting_seating'
      const targetPage = to.path.split('/').pop() || 'workspace'
      return makeForbiddenRedirect(to, targetProject, targetPage)
    }
    return true
  }

  // 6. 通用项目子页面路由（含 sheets、dashboard、data-entry、approval、display、data-analysis 等）
  const projectKey = String(to.params.projectKey || '').trim()
  const pageKey = String(to.params.pageKey || '').trim()

  // 当访问的项目尚未出现在本地缓存权限矩阵中时，主动向后端同步一次最新会话权限，避免新增项目后未强刷被误拦
  if (
    projectKey &&
    auth.token &&
    !(projectKey in (auth.permissions?.projects || {}))
  ) {
    await auth.refreshSession()
  }

  if (projectKey && pageKey) {
    if (!auth.hasProjectAccess(projectKey)) {
      return makeForbiddenRedirect(to, projectKey, '')
    }
    if (!auth.hasPageAccess(projectKey, pageKey)) {
      return makeForbiddenRedirect(to, projectKey, pageKey)
    }
    return true
  }

  // 7. 项目二级页面选择大厅与单入口校验
  if (projectKey && (to.path === `/projects/${projectKey}/pages` || to.path === `/projects/${projectKey}`)) {
    if (!auth.hasProjectAccess(projectKey)) {
      return makeForbiddenRedirect(to, projectKey, '')
    }
    return true
  }

  return true
})

router.onError((error, to) => {
  const message = String(error?.message || error || '')
  const isDynamicImportError =
    message.includes('Failed to fetch dynamically imported module') ||
    (error?.name === 'TypeError' && message.includes('fetch'))

  if (isDynamicImportError && typeof window !== 'undefined') {
    console.warn('[Router] 检测到动态模块加载中断或过期，正在自动重试并同步最新模块...', error)
    const storageKey = 'phoenix_last_dynamic_import_retry'
    const lastRetry = sessionStorage.getItem(storageKey)
    const now = Date.now()
    if (!lastRetry || now - Number(lastRetry) > 6000) {
      sessionStorage.setItem(storageKey, String(now))
      const targetUrl = to?.fullPath || window.location.href
      window.location.href = targetUrl
    }
  }
})

export default router
