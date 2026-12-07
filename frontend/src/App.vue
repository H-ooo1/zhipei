<template>
  <header class="nav">
    <span class="logo">适投</span>
    <nav>
      <RouterLink to="/">首页</RouterLink>
      <RouterLink to="/market">行情</RouterLink>
      <RouterLink to="/assessment">风险测评</RouterLink>
      <RouterLink to="/trade">模拟交易</RouterLink>
      <RouterLink to="/positions">我的持仓</RouterLink>
      <RouterLink to="/history">交易记录</RouterLink>
      <RouterLink to="/watchlist">自选</RouterLink>
      <RouterLink to="/daily">日报</RouterLink>
      <RouterLink to="/quant">风险画像</RouterLink>
      <RouterLink to="/ai">问AI</RouterLink>
      <RouterLink v-if="user?.is_reviewer" to="/admin">管理端</RouterLink>
    </nav>
    <span class="spacer"></span>
    <button class="theme-btn" :title="theme === 'dark' ? '切换浅色' : '切换深色'" @click="toggleTheme">
      {{ theme === 'dark' ? '☀️' : '🌙' }}
    </button>
    <span v-if="user" class="user">
      {{ user.nickname || user.username }}
      <a href="#" @click.prevent="logout">退出</a>
    </span>
    <RouterLink v-else to="/login" class="login-link">登录</RouterLink>
  </header>
  <main class="page">
    <div v-if="crashed" class="crash-fallback">
      <p class="crash-title">⚠ 页面模块加载失败</p>
      <p class="crash-msg">已阻止错误扩散，其他功能不受影响。可尝试刷新页面。</p>
      <p class="crash-detail" style="font-size:11px; color: var(--text-3); word-break: break-all">{{ errMsg }}</p>
      <button class="crash-btn" @click="reloadPage">刷新页面</button>
    </div>
    <template v-else>
      <RouterView />
    </template>
  </main>
</template>

<script setup>
import { ref, onErrorCaptured } from 'vue'

const crashed = ref(false)
const errMsg = ref('')
const reloadPage = () => {
  try { localStorage.removeItem('quant_period') } catch {}
  location.reload()
}

onErrorCaptured((err) => {
  console.error('[ErrorBoundary]', err)
  errMsg.value = String(err?.message || err).slice(0, 200)
  crashed.value = true
  return false
})
import { RouterLink, RouterView, useRouter } from 'vue-router'
import { clearSession, getStoredUser } from './api'
import { theme, toggleTheme } from './theme'

const router = useRouter()
const user = ref(getStoredUser())
// 监听登录成功后的跳转，刷新导航栏状态
router.afterEach(() => { user.value = getStoredUser() })

function logout() {
  clearSession()
  user.value = null
  router.push('/login')
}
</script>

<style>
* { margin: 0; box-sizing: border-box; }
body { font-family: 'Microsoft YaHei', system-ui, sans-serif; background: var(--bg-page); color: var(--text-1); line-height: 1.6; -webkit-font-smoothing: antialiased; }
.nav { display: flex; align-items: center; gap: 18px; padding: 12px 28px; background: var(--nav-bg); color: var(--nav-fg); border-bottom: 1px solid var(--border); }
.nav .logo { font-size: 20px; font-weight: 700; color: var(--c-blue); }
.nav nav { display: flex; gap: 14px; flex-wrap: wrap; }
.nav a { color: var(--nav-fg-muted); text-decoration: none; font-size: 13px; white-space: nowrap; }
.nav a:hover { color: var(--nav-fg); }
.nav a.router-link-active { color: var(--c-blue); font-weight: 600; }
.spacer { flex: 1; }
.user { font-size: 14px; }
.user a { color: var(--nav-fg-muted); margin-left: 8px; }
.user a:hover { color: var(--nav-fg); }
.login-link { font-size: 14px; color: var(--nav-fg); text-decoration: none; }
.theme-btn { background: var(--bg-subtle); border: 1px solid var(--border); border-radius: 8px; padding: 5px 10px; cursor: pointer; font-size: 14px; }
.page { max-width: 1360px; margin: 24px auto; padding: 0 20px; }
</style>

<style scoped>
.crash-fallback { margin: 60px auto; max-width: 520px; text-align: center;
  background: var(--bg-card); border-radius: 12px; padding: 32px; box-shadow: var(--shadow-card); }
.crash-title { font-size: 16px; font-weight: 700; margin-bottom: 8px; }
.crash-msg { font-size: 13px; color: var(--text-3); margin-bottom: 18px; }
.crash-btn { background: var(--btn-blue); color: #fff; border: 0; border-radius: 8px; padding: 10px 24px; cursor: pointer; }
</style>
