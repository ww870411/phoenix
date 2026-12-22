<template>
  <div>
    <AppHeader />
    <div class="container">
      <Breadcrumbs :items="breadcrumbItems" />
      <header class="topbar">
        <div>
          <h2>项目选择</h2>
          <div class="sub">请选择要进入的项目空间</div>
        </div>
      </header>

      <div class="card-grid">
        <div v-if="loading" class="placeholder">项目列表加载中…</div>
        <div v-else-if="error" class="placeholder error">{{ error }}</div>
        <div v-else-if="projectList.length === 0" class="placeholder">暂无项目，请联系管理员配置。</div>
        <template v-else>
          <div
            :class="[
              'card',
              'clickable',
              'elevated',
              { 'card-primary-daily-report': project.project_id === 'daily_report_25_26' },
            ]"
            v-for="project in projectList"
            :key="project.project_id"
            @click="enter(project)"
          >
            <div class="card-header">{{ project.project_name }}</div>
            <div class="name">{{ project.project_id === 'daily_report_25_26' ? 'daily_report_26_27' : project.project_id }}</div>
            <div class="desc">点击进入项目工作台</div>
          </div>
        </template>
      </div>
    </div>
  </div>
</template>

<script setup>
import '../projects/daily_report_25_26/styles/theme.css'
import AppHeader from '../projects/daily_report_25_26/components/AppHeader.vue'
import Breadcrumbs from '../projects/daily_report_25_26/components/Breadcrumbs.vue'
import { computed, onMounted } from 'vue'
import { useRouter } from 'vue-router'
import { useAuthStore } from '../projects/daily_report_25_26/store/auth'
import {
  projects,
  projectsLoading,
  projectsError,
  ensureProjectsLoaded,
  resetProjectsState,
} from '../projects/daily_report_25_26/composables/useProjects'
const router = useRouter()
const auth = useAuthStore()

const projectList = computed(() => {
  const list = Array.isArray(projects.value) ? projects.value : []
  // 会议排座助手已迁入“会议助手”项目下，顶层列表仅对 Global_admin 展示“会议助手”
  const filtered = list.filter((p) => {
    const id = p?.project_id
    if (id === 'meeting_seating') return false
    if (id === 'meeting_assistant') return auth.isGlobalAdmin
    return true
  })
  const assistantCard = filtered.find((p) => p?.project_id === 'meeting_assistant')
  if (!assistantCard) return filtered
  return [...filtered.filter((p) => p?.project_id !== 'meeting_assistant'), assistantCard]
})
const loading = computed(() => projectsLoading.value)
const error = computed(() => (projectsError.value ? '无法加载项目列表，请稍后重试。' : ''))
const DIRECT_ENTRY_PROJECTS = new Set([
  'daily_report_spring_festval_2026',
  'monthly_data_pull',
  'page_showcase',
  'meeting_seating',
])

function enter(project) {
  const projectId = String(project?.project_id || '')

  if (DIRECT_ENTRY_PROJECTS.has(projectId)) {
    router.push(`/projects/${encodeURIComponent(projectId)}`)
    return
  }
  router.push(`/projects/${encodeURIComponent(projectId)}/pages`)
}

const breadcrumbItems = computed(() => [
  { label: '项目选择', to: null },
])

onMounted(() => {
  resetProjectsState()
  ensureProjectsLoaded(true).catch(() => {
    /* 错误信息已在 projectsError 中记录 */
  })
})
</script>

<style scoped>
.topbar { margin-bottom: 16px; }
.card-grid { display: grid; grid-template-columns: repeat(auto-fill, minmax(280px, 1fr)); gap: 16px; }
.card {
  transition: transform 0.18s ease, box-shadow 0.18s ease;
}
.card:hover {
  transform: translateY(-2px);
}
/* 生产日报项目卡片：与“每日数据填报页面”卡片保持一致的轻快通透渐变蓝 */
.card.card-primary-daily-report {
  background: linear-gradient(135deg, #3b82f6 0%, #4f8ff7 45%, #60a5fa 100%);
  border: 1px solid #60a5fa;
  box-shadow: 0 3px 12px rgba(59, 130, 246, 0.18);
}
.card.card-primary-daily-report:hover {
  background: linear-gradient(135deg, #2563eb 0%, #3b82f6 45%, #60a5fa 100%);
  box-shadow: 0 6px 18px rgba(59, 130, 246, 0.28);
  border-color: #93c5fd;
}
.card.card-primary-daily-report .card-header,
.card.card-primary-daily-report .name {
  color: #ffffff;
}
.card.card-primary-daily-report .desc {
  color: rgba(255, 255, 255, 0.92);
}
.card-header {
  margin-bottom: 10px;
}
.name { font-size: 16px; font-weight: 600; margin-bottom: 6px; }
.desc { font-size: 13px; color: #666; }
.placeholder { padding: 32px; color: var(--muted); text-align: center; border: 1px dashed #e2e8f0; border-radius: 12px; }
.placeholder.error { color: var(--danger-600); border-color: var(--danger-200); }

@media (max-width: 768px) {
  .topbar {
    margin-bottom: 12px;
  }

  .card-grid {
    grid-template-columns: 1fr;
    gap: 12px;
  }

  .card {
    min-height: auto;
    padding: 16px 14px;
    border-radius: 14px;
  }

  .name {
    font-size: 15px;
    margin-bottom: 4px;
  }

  .desc {
    font-size: 12px;
    line-height: 1.5;
  }

  .placeholder {
    padding: 24px 18px;
  }
}
</style>
